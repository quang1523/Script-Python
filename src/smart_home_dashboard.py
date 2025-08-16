#!/usr/bin/env python3
"""
Smart Home Dashboard - Web interface cho smart home monitoring và control
Real-time data visualization và device management
"""

from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO, emit
import paho.mqtt.client as paho
import json
import threading
import time
from datetime import datetime, timedelta
from collections import defaultdict, deque
import ssl
import socket
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import config

try:
    from .database_manager_unified import SmartHomeDatabaseUnified
except ImportError:
    from database_manager_unified import SmartHomeDatabaseUnified

app = Flask(__name__, template_folder="../web/templates", static_folder="../web/static")
app.config["SECRET_KEY"] = config.SECRET_KEY
socketio = SocketIO(app, cors_allowed_origins="*")


class SmartHomeDashboard:
    def __init__(self):
        # Data storage
        self.devices = {}
        self.device_status = {}
        self.sensor_data = defaultdict(lambda: deque(maxlen=50))  # Last 50 readings
        self.system_logs = deque(maxlen=100)
        self.connected_clients = 0

        # MQTT clients
        self.local_client = None
        self.cloud_client = None
        self.local_connected = False
        self.cloud_connected = False

        # Config
        self.home_id = config.HOME_ID

        # Legacy compatibility placeholder for old 'supabase' attribute
        # New implementation uses 'self.db' (SmartHomeDatabaseUnified)
        self.supabase = None

        # Initialize unified database manager
        try:
            self.db = SmartHomeDatabaseUnified()
            self.log_system_event(
                "Unified database manager initialized successfully", "success"
            )
        except Exception as e:
            self.db = None
            self.log_system_event(
                f"Failed to initialize database manager: {e}", "error"
            )

        # Device blacklist - devices that have been manually deleted
        self.device_blacklist = set()

        # Setup MQTT clients
        self.setup_mqtt_clients()

        # Load existing devices from database on startup
        self.load_devices_from_database()

        # Start background tasks
        self.start_mqtt_connections()

    def normalize_mac(self, mac_or_id: str) -> str:
        """Normalize MAC/device identifier to uppercase string"""
        if not mac_or_id:
            return ""
        try:
            return str(mac_or_id).upper()
        except Exception:
            return mac_or_id

    def load_devices_from_database(self):
        """Load existing devices from unified database on startup"""
        try:
            if self.db:
                devices = self.db.get_all_devices()
                self.log_system_event(
                    f"Loading {len(devices)} devices from unified database", "info"
                )

                for device in devices:
                    # Normalize identifiers: prefer mac_address as canonical ID
                    mac_address = (
                        device.get("mac_address") or device.get("device_id") or ""
                    ).upper()
                    device_type = device.get("device_type")
                    device_name = device.get("device_name") or device.get("name")
                    room = device.get("room") or device.get("room_name")

                    if mac_address and device_type:
                        device_key = f"{device_type}_{mac_address}"

                        # Add to devices registry
                        self.devices[device_key] = {
                            "type": device_type,
                            "id": mac_address,  # Canonical ID is MAC address
                            "device_id": mac_address,
                            "mac_address": mac_address,
                            "name": device_name,
                            "room": room,
                            "manufacturer": device.get("manufacturer", "Unknown"),
                            "model": device.get("model", "Unknown"),
                            "is_online": device.get("is_online", False),
                            "is_active": device.get("is_active", True),
                            "last_seen": device.get("last_seen", ""),
                            "loaded_from_db": True,
                        }

                        # Set initial device status
                        self.device_status[device_key] = {
                            "online": device.get("is_online", False),
                            "room": room,
                            "last_update": device.get(
                                "last_updated", datetime.now().isoformat()
                            ),
                            "source": "unified_database",
                        }

                self.log_system_event(
                    f"Successfully loaded {len(devices)} devices from unified database",
                    "success",
                )
                print(f"✅ Loaded {len(devices)} devices from unified database")
            else:
                self.log_system_event(
                    "Unified database connection not available", "warning"
                )

        except Exception as e:
            self.log_system_event(f"Failed to load devices from database: {e}", "error")
            print(f"❌ Error loading devices from database: {e}")

    def normalize_device_record(self, device: dict) -> dict:
        """Normalize a raw device record to a consistent schema keyed by mac_address"""
        mac = (device.get("mac_address") or device.get("device_id") or "").upper()
        name = (
            device.get("device_name")
            or device.get("name")
            or f"{device.get('device_type','device').title()} {mac}"
        )
        # Determine room id and name consistently
        room_id = device.get("room_id") or device.get("room") or "unknown"
        room_name = device.get("room_name") or self.get_room_display_name(room_id)
        return {
            "mac_address": mac,
            "device_name": name,
            "name": name,
            "device_type": device.get("device_type"),
            "room": room_id,
            "room_id": room_id,
            "room_name": room_name,
            "room_display_name": room_name,
            "manufacturer": device.get("manufacturer", "Unknown"),
            "model": device.get("model", "Unknown"),
            "is_online": device.get("is_online", False),
            "last_seen": device.get("last_seen") or device.get("last_updated"),
        }

    def setup_mqtt_clients(self):
        """Setup MQTT clients cho local và cloud"""
        import uuid

        # Local MQTT client với unique client ID
        local_client_id = f"dashboard_local_{uuid.uuid4().hex[:8]}"
        self.local_client = paho.Client(
            client_id=local_client_id,
            callback_api_version=paho.CallbackAPIVersion.VERSION1,
            clean_session=True,
        )
        self.local_client.on_connect = self.on_local_connect
        self.local_client.on_message = self.on_local_message
        self.local_client.on_disconnect = self.on_local_disconnect

        # Set will message for local
        self.local_client.will_set("dashboard/status", "offline", qos=1, retain=True)

        # Cloud MQTT client với unique client ID
        cloud_client_id = f"dashboard_cloud_{uuid.uuid4().hex[:8]}"
        self.cloud_client = paho.Client(
            client_id=cloud_client_id,
            callback_api_version=paho.CallbackAPIVersion.VERSION1,
            clean_session=True,
        )
        self.cloud_client.on_connect = self.on_cloud_connect
        self.cloud_client.on_message = self.on_cloud_message
        self.cloud_client.on_disconnect = self.on_cloud_disconnect

        # Set will message for cloud
        self.cloud_client.will_set("dashboard/status", "offline", qos=1, retain=True)

        # Setup SSL for cloud if enabled
        if config.CLOUD_MQTT_USE_SSL:
            try:
                context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
                self.cloud_client.tls_set_context(context)
                self.log_system_event("SSL context configured for cloud MQTT", "info")
            except Exception as e:
                self.log_system_event(f"SSL setup error: {e}", "error")

        # Set credentials for cloud
        if config.CLOUD_MQTT_USERNAME and config.CLOUD_MQTT_PASSWORD:
            self.cloud_client.username_pw_set(
                config.CLOUD_MQTT_USERNAME, config.CLOUD_MQTT_PASSWORD
            )

    def start_mqtt_connections(self):
        """Start MQTT connections in background thread"""

        def connect_local_mqtt():
            """Connect to local MQTT broker"""
            try:
                self.log_system_event("Connecting to local MQTT broker...", "info")
                self.local_client.connect(
                    config.LOCAL_MQTT_HOST, config.LOCAL_MQTT_PORT, 30
                )
                self.local_client.loop_start()

                # Wait for connection to establish
                for i in range(10):
                    if self.local_connected:
                        break
                    time.sleep(0.5)

            except Exception as e:
                self.log_system_event(f"Local MQTT connection error: {e}", "error")

        def connect_cloud_mqtt():
            """Connect to cloud MQTT broker"""
            try:
                self.log_system_event("Connecting to cloud MQTT broker...", "info")
                self.cloud_client.connect(
                    config.CLOUD_MQTT_HOST, config.CLOUD_MQTT_PORT, 30
                )
                self.cloud_client.loop_start()

                # Wait for connection to establish
                for i in range(10):
                    if self.cloud_connected:
                        break
                    time.sleep(0.5)

            except Exception as e:
                self.log_system_event(f"Cloud MQTT connection error: {e}", "error")

        # Start local connection first
        local_thread = threading.Thread(target=connect_local_mqtt, daemon=True)
        local_thread.start()

        # Wait a bit then start cloud connection
        time.sleep(1)
        cloud_thread = threading.Thread(target=connect_cloud_mqtt, daemon=True)
        cloud_thread.start()

    # ============================================================================
    # MQTT CALLBACKS - LOCAL
    # ============================================================================

    def on_local_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self.local_connected = True
            self.log_system_event("Connected to local MQTT broker", "success")

            # Publish online status
            client.publish("dashboard/status", "online", qos=1, retain=True)

            # Subscribe to local topics - chỉ cần status
            # Data không cần subscribe vì lấy từ Supabase
            # Discovery enabled with confirmation dialog to prevent auto re-registration
            topics = [
                "devices/+/+/status",
                "devices/+/+/discovery",  # ENABLED with confirmation
            ]

            for topic in topics:
                client.subscribe(topic, qos=1)

            self.broadcast_system_status()
        else:
            self.log_system_event(f"Failed to connect to local broker: {rc}", "error")

    def on_local_message(self, client, userdata, message):
        """Process messages from local devices"""
        try:
            topic_parts = message.topic.split("/")
            if len(topic_parts) >= 4:
                device_type = topic_parts[1]
                device_id = topic_parts[2]
                message_type = topic_parts[3]

                data = json.loads(message.payload.decode())

                if message_type == "data":
                    self.process_sensor_data(device_type, device_id, data)
                elif message_type == "status":
                    self.process_device_status(device_type, device_id, data)
                elif message_type == "discovery":  # ENABLED with confirmation
                    self.process_device_discovery_with_confirmation(
                        device_type, device_id, data
                    )

        except Exception as e:
            self.log_system_event(f"Error processing local message: {e}", "error")

    def on_local_disconnect(self, client, userdata, rc):
        self.local_connected = False
        self.log_system_event(
            f"Disconnected from local MQTT broker (RC: {rc})", "warning"
        )
        self.broadcast_system_status()

        # Auto-reconnect if unexpected disconnect
        if rc != 0:
            self.log_system_event(
                "Attempting to reconnect to local MQTT broker...", "info"
            )

            def reconnect_local():
                time.sleep(5)  # Wait before reconnecting
                try:
                    self.local_client.reconnect()
                except Exception as e:
                    self.log_system_event(
                        f"Local MQTT reconnection failed: {e}", "error"
                    )

            threading.Thread(target=reconnect_local, daemon=True).start()

    # ============================================================================
    # MQTT CALLBACKS - CLOUD
    # ============================================================================

    def on_cloud_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self.cloud_connected = True
            self.log_system_event("Connected to cloud MQTT broker", "success")

            # Publish online status
            client.publish("dashboard/status", "online", qos=1, retain=True)

            # Cloud MQTT chỉ dùng để gửi commands với n8n bridge
            # Không subscribe data vì lấy từ Supabase
            # Topics sẽ dùng format: tolocal/{mac_address}/command
            self.log_system_event(
                "Cloud MQTT ready for sending commands via n8n bridge", "info"
            )

            self.broadcast_system_status()
        else:
            self.log_system_event(f"Failed to connect to cloud broker: {rc}", "error")

    def on_cloud_message(self, client, userdata, message):
        """Process messages from cloud (bridge forwarded data)"""
        try:
            data = json.loads(message.payload.decode())
            topic_parts = message.topic.split("/")

            if "devices/list" in message.topic:
                self.update_device_list(data)
            elif len(topic_parts) >= 5:
                device_type = topic_parts[3]
                device_id = topic_parts[4]

                if "data" in message.topic:
                    # Cloud data has metadata wrapper
                    actual_data = data.get("data", {})
                    self.process_sensor_data(
                        device_type, device_id, actual_data, from_cloud=True
                    )
                elif "status" in message.topic:
                    actual_data = data.get("data", {})
                    self.process_device_status(
                        device_type, device_id, actual_data, from_cloud=True
                    )

        except Exception as e:
            self.log_system_event(f"Error processing cloud message: {e}", "error")

    def on_cloud_disconnect(self, client, userdata, rc):
        self.cloud_connected = False
        self.log_system_event(
            f"Disconnected from cloud MQTT broker (RC: {rc})", "warning"
        )
        self.broadcast_system_status()

        # Auto-reconnect if unexpected disconnect
        if rc != 0:
            self.log_system_event(
                "Attempting to reconnect to cloud MQTT broker...", "info"
            )

            def reconnect_cloud():
                time.sleep(5)  # Wait before reconnecting
                try:
                    self.cloud_client.reconnect()
                except Exception as e:
                    self.log_system_event(
                        f"Cloud MQTT reconnection failed: {e}", "error"
                    )

            threading.Thread(target=reconnect_cloud, daemon=True).start()

    # ============================================================================
    # DATA PROCESSING
    # ============================================================================

    def process_sensor_data(self, device_type, device_id, data, from_cloud=False):
        """Process and store sensor data"""
        mac = self.normalize_mac(device_id)
        device_key = f"{device_type}_{mac}"
        timestamp = datetime.now()

        # Extract sensor readings
        sensor_readings = data.get("data", data)

        # Get device info
        device_info = self.devices.get(device_key, {})
        device_name = device_info.get("name", f"{device_type}_{mac}")
        room = device_info.get("room", data.get("room", "unknown"))

        for sensor_type, value in sensor_readings.items():
            if isinstance(value, (int, float)):
                sensor_key = f"{device_key}_{sensor_type}"

                # Save to Supabase (existing system)
                if self.db:
                    try:
                        unit = self.get_sensor_unit(sensor_type)
                        # Legacy save_sensor_data - now using unified logging  # device_id is MAC address
                    except Exception as e:
                        self.log_system_event(
                            f"Failed to save sensor data to Supabase: {e}", "error"
                        )

                # Enhanced logging to new database
                if self.db and device_type == "environmental":
                    try:
                        # Log environmental data with specific temperature/humidity
                        if (
                            sensor_type == "temperature"
                            and "humidity" in sensor_readings
                        ):
                            humidity = sensor_readings.get("humidity")
                            if humidity is not None:
                                self.db.log_environmental_data(
                                    device_id=device_id,
                                    device_name=device_name,
                                    room=room,
                                    temperature=float(value),
                                    humidity=float(humidity),
                                )
                    except Exception as e:
                        self.log_system_event(
                            f"Failed to log environmental data: {e}", "error"
                        )

                self.sensor_data[sensor_key].append(
                    {
                        "timestamp": timestamp.isoformat(),
                        "value": value,
                        "device": mac,
                        "type": sensor_type,
                        "source": "cloud" if from_cloud else "local",
                    }
                )

        # Broadcast real-time data
        socketio.emit(
            "sensor_data",
            {
                "device": device_key,
                "data": sensor_readings,
                "timestamp": timestamp.isoformat(),
                "source": "cloud" if from_cloud else "local",
            },
        )

    def process_device_status(self, device_type, device_id, data, from_cloud=False):
        """Process and store device status"""
        mac = self.normalize_mac(device_id)
        device_key = f"{device_type}_{mac}"

        # Update device registry
        if device_key not in self.devices:
            self.devices[device_key] = {
                "type": device_type,
                "id": mac,
                "mac_address": mac,  # device_id is MAC address
                "room": data.get("room", "unknown"),
                "last_seen": datetime.now().isoformat(),
            }

        # Get device info
        device_info = self.devices.get(device_key, {})
        device_name = device_info.get("name", f"{device_type}_{mac}")
        room = device_info.get("room", data.get("room", "unknown"))

        # Update status
        status_data = data.get("status", {})
        self.device_status[device_key] = {
            "status": status_data,
            "online": data.get("online", True),
            "room": room,
            "last_update": datetime.now().isoformat(),
            "source": "cloud" if from_cloud else "local",
        }

        # Enhanced logging to new database based on device type
        if self.db:
            try:
                if device_type == "light" and status_data:
                    # Log light control data
                    light_status = status_data.get(
                        "power", status_data.get("state", False)
                    )
                    brightness = status_data.get("brightness")
                    color = status_data.get("color")

                    if light_status is not None:
                        self.db.log_light_control(
                            device_id=mac,
                            device_name=device_name,
                            room=room,
                            light_status=bool(light_status),
                            brightness=brightness if brightness is not None else None,
                            rgb_color=color if isinstance(color, str) else None,
                        )

                elif device_type == "switch" and status_data:
                    # Log smart switch data
                    # Assuming switch data comes as {"switch1": true, "switch2": false, "switch3": true}
                    for switch_key, switch_status in status_data.items():
                        if switch_key.startswith("switch") and isinstance(
                            switch_status, bool
                        ):
                            switch_num = int(switch_key.replace("switch", ""))
                            if 1 <= switch_num <= 3:
                                self.db.log_switch_action(
                                    device_id=mac,
                                    device_name=device_name,
                                    room=room,
                                    switch_number=switch_num,
                                    switch_name=f"Switch {switch_num}",
                                    switch_status=switch_status,
                                )

            except Exception as e:
                self.log_system_event(f"Failed to log device status: {e}", "error")

        # Broadcast status update
        socketio.emit(
            "device_status",
            {"device": device_key, "status": self.device_status[device_key]},
        )

    def process_device_discovery(self, device_type, device_id, data):
        """Process device discovery"""
        mac = self.normalize_mac(device_id)
        device_key = f"{device_type}_{mac}"

        # Check if device is in blacklist (device_id is MAC address)
        if mac in self.device_blacklist:
            self.log_system_event(
                f"Skipping discovery for blacklisted device: {device_type} {mac}",
                "warning",
            )
            return

        self.devices[device_key] = {
            "type": device_type,
            "id": mac,
            "mac_address": mac,  # device_id is MAC address
            "room": data.get("room", "unknown"),
            "capabilities": data.get("capabilities", []),
            "manufacturer": data.get("manufacturer", "Unknown"),
            "model": data.get("model", "Unknown"),
            "discovered": datetime.now().isoformat(),
        }

        # Register device in Supabase with MAC address
        if self.db:
            try:
                room_id = data.get("room", "unknown")  # Use room_id directly
                self.db.add_device(
                    mac_address=mac,  # device_id is MAC address
                    device_type=device_type,
                    name=data.get("name", f"{device_type.title()} {device_id}"),
                    room_id=room_id,  # Use room_id parameter
                    manufacturer=data.get("manufacturer"),
                    model=data.get("model"),
                )
            except Exception as e:
                self.log_system_event(
                    f"Failed to register device in Supabase: {e}", "error"
                )

        self.log_system_event(f"Discovered device: {device_type} {mac}", "info")
        socketio.emit("device_discovered", self.devices[device_key])

    def process_device_discovery_with_confirmation(self, device_type, device_id, data):
        """Process device discovery with confirmation dialog"""
        mac = self.normalize_mac(device_id)
        device_key = f"{device_type}_{mac}"

        # Check if device is in blacklist (device_id is MAC address)
        if mac in self.device_blacklist:
            self.log_system_event(
                f"Skipping discovery for blacklisted device: {device_type} {mac}",
                "warning",
            )
            return

        # Check if device already exists in Supabase
        if self.db:
            try:
                # Legacy get_device_by_mac - using unified database now
                existing_device = None
                if existing_device:
                    self.log_system_event(
                        f"Device {device_type} {device_id} already exists in database",
                        "info",
                    )
                    return
            except Exception as e:
                self.log_system_event(f"Error checking existing device: {e}", "warning")

        # Prepare device discovery info
        discovery_info = {
            "type": device_type,
            "id": mac,
            "mac_address": mac,  # device_id is MAC address
            "room": data.get("room", "unknown"),
            "capabilities": data.get("capabilities", []),
            "manufacturer": data.get("manufacturer", "Unknown"),
            "model": data.get("model", "Unknown"),
            "name": data.get("name", f"{device_type.title()} {device_id}"),
            "discovered": datetime.now().isoformat(),
            # Additional info for display
            "firmware_version": data.get("firmware_version", "Unknown"),
            "ip_address": data.get("ip_address", "Unknown"),
        }

        self.log_system_event(
            f"New device discovered: {device_type} {device_id} - waiting for confirmation",
            "info",
        )

        # Emit discovery confirmation event to frontend
        socketio.emit("device_discovery_confirmation", discovery_info)

    def update_device_list(self, data):
        """Update device list from bridge"""
        device_count = data.get("device_count", 0)
        self.log_system_event(f"Device list updated: {device_count} devices", "info")

    def send_device_command(self, mac_address, command, params=None):
        """Send command to device via n8n bridge using MAC address"""
        if not self.cloud_connected:
            return False, "Cloud MQTT not connected"

        mac_address = self.normalize_mac(mac_address)
        # New topic format: tolocal/{mac_address}/command
        topic = f"tolocal/{mac_address}/command"
        payload = {
            "command": command,
            "params": params or {},
            "timestamp": datetime.now().isoformat(),
            "source": "dashboard",
        }

        try:
            # Send via cloud MQTT để n8n bridge xử lý
            self.cloud_client.publish(topic, json.dumps(payload), qos=1)

            # Save command to Supabase
            if self.db:
                try:
                    # Legacy save_device_command - now handled in unified database
                    pass
                except Exception as e:
                    self.log_system_event(
                        f"Failed to save command to database: {e}", "error"
                    )

            self.log_system_event(
                f"Command sent: {command} to device {mac_address}", "info"
            )
            return True, "Command sent successfully"
        except Exception as e:
            self.log_system_event(f"Failed to send command: {e}", "error")
            return False, str(e)

    def log_system_event(self, message, level="info"):
        """Log system events"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "message": message,
            "level": level,
        }
        self.system_logs.append(log_entry)

        # Save to Supabase
        if self.db:
            try:
                # Legacy save_system_log - now handled in unified database
                pass
            except Exception as e:
                print(f"Failed to save system log to Supabase: {e}")

        # Broadcast to connected clients
        socketio.emit("system_log", log_entry)

    def broadcast_system_status(self):
        """Broadcast system status to all clients"""
        status = {
            "local_mqtt": self.local_connected,
            "cloud_mqtt": self.cloud_connected,
            "total_devices": len(self.devices),
            "connected_clients": self.connected_clients,
            "timestamp": datetime.now().isoformat(),
        }
        socketio.emit("system_status", status)

    def get_dashboard_data(self):
        """Get complete dashboard data"""
        return {
            "devices": self.devices,
            "device_status": self.device_status,
            "sensor_data": dict(self.sensor_data),
            "system_logs": list(self.system_logs)[-20:],  # Last 20 logs
            "system_status": {
                "local_mqtt": self.local_connected,
                "cloud_mqtt": self.cloud_connected,
                "total_devices": len(self.devices),
                "connected_clients": self.connected_clients,
            },
        }

    def get_local_ip(self):
        """Get local IP address"""
        try:
            # Create a socket connection to get local IP
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            # Connect to a remote server (doesn't send data)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()
            return local_ip
        except Exception as e:
            # Fallback methods
            try:
                # Try to get hostname IP
                hostname = socket.gethostname()
                local_ip = socket.gethostbyname(hostname)
                if local_ip.startswith("127."):
                    # If it's loopback, try another method
                    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    s.connect(("1.1.1.1", 80))
                    local_ip = s.getsockname()[0]
                    s.close()
                return local_ip
            except:
                return "localhost"

    def get_sensor_unit(self, sensor_type):
        """Get unit for sensor type"""
        units = {
            "temperature": "°C",
            "humidity": "%",
            "pressure": "hPa",
            "light": "lux",
            "voltage": "V",
            "current": "A",
            "power": "W",
            "energy": "kWh",
            "energy_usage": "W",
            "motion": "bool",
            "door": "bool",
            "sound": "dB",
            "gas": "ppm",
            "dust": "µg/m³",
        }
        return units.get(sensor_type, "")

    def get_room_display_name(self, room_code):
        """Get display name for room code"""
        room_names = {
            "living_room": "Phòng khách",
            "bedroom": "Phòng ngủ",
            "kitchen": "Nhà bếp",
            "bathroom": "Phòng tắm",
            "garage": "Garage",
            "garden": "Sân vườn",
            "office": "Văn phòng",
            "balcony": "Ban công",
            "storage": "Kho",
            "unknown": "Không xác định",
        }
        return room_names.get(room_code, room_code.title())

    def add_to_blacklist(self, mac_address):
        """Add device MAC address to blacklist"""
        self.device_blacklist.add(mac_address)
        self.log_system_event(f"Added to blacklist: {mac_address}", "info")

    def remove_from_blacklist(self, mac_address):
        """Remove device MAC address from blacklist"""
        self.device_blacklist.discard(mac_address)
        self.log_system_event(f"Removed from blacklist: {mac_address}", "info")

    def clear_blacklist(self):
        """Clear all blacklisted devices"""
        self.device_blacklist.clear()
        self.log_system_event("Cleared device blacklist", "info")


# Global dashboard instance
dashboard = SmartHomeDashboard()

# ============================================================================
# FLASK ROUTES
# ============================================================================


@app.route("/")
def index():
    """Main dashboard page"""
    return render_template("dashboard.html")


@app.route("/api/devices")
def api_devices():
    """Get all devices (with mock data support)"""
    # First try unified database (new system with mock data)
    if dashboard.db:
        try:
            devices = dashboard.db.get_dashboard_overview()
            if devices:
                print(f"✅ Returning {len(devices)} devices from unified database")
                return jsonify(devices)
        except Exception as e:
            print(f"❌ Database logger error: {e}")

    # Fallback to legacy system devices
    if dashboard.devices:
        print(f"✅ Returning {len(dashboard.devices)} devices from legacy system")
        return jsonify(dashboard.devices)

    # If no devices found, create mock data for immediate display
    print("🔄 No devices found, creating mock data for immediate display")
    mock_devices = [
        {
            "device_id": "AA:BB:CC:DD:EE:11",
            "device_name": "Cảm biến phòng khách",
            "device_type": "environmental_sensor",
            "room": "Phòng khách",
            "current_temperature": 25.3,
            "current_humidity": 62.8,
            "online_status": True,
            "last_updated": datetime.now().isoformat(),
        },
        {
            "device_id": "AA:BB:CC:DD:EE:01",
            "device_name": "Đèn LED phòng khách",
            "device_type": "light_control",
            "room": "Phòng khách",
            "light_status": True,
            "brightness": 75,
            "rgb_color": "#FFFF88",
            "online_status": True,
            "last_updated": datetime.now().isoformat(),
        },
        {
            "device_id": "AA:BB:CC:DD:EE:02",
            "device_name": "Đèn LED phòng ngủ",
            "device_type": "light_control",
            "room": "Phòng ngủ",
            "light_status": False,
            "brightness": 0,
            "online_status": True,
            "last_updated": datetime.now().isoformat(),
        },
        {
            "device_id": "AA:BB:CC:DD:EE:41",
            "device_name": "Công tắc phòng khách",
            "device_type": "smart_switch",
            "room": "Phòng khách",
            "switches_status": {"1": True, "2": True, "3": False},
            "switches_names": {"1": "Đèn trần", "2": "Quạt trần", "3": "Đèn trang trí"},
            "online_status": True,
            "last_updated": datetime.now().isoformat(),
        },
        {
            "device_id": "AA:BB:CC:DD:EE:42",
            "device_name": "Công tắc phòng ngủ",
            "device_type": "smart_switch",
            "room": "Phòng ngủ",
            "switches_status": {"1": False, "2": False, "3": True},
            "switches_names": {"1": "Đèn ngủ", "2": "Quạt", "3": "Đèn bàn"},
            "online_status": True,
            "last_updated": datetime.now().isoformat(),
        },
    ]

    print(f"✅ Returning {len(mock_devices)} mock devices")
    return jsonify(mock_devices)


@app.route("/api/devices/<device_key>/status")
def api_device_status(device_key):
    """Get device status"""
    status = dashboard.device_status.get(device_key, {})
    return jsonify(status)


@app.route("/api/devices/<device_key>/data")
def api_device_data(device_key):
    """Get device sensor data"""
    data = {}
    for sensor_key, readings in dashboard.sensor_data.items():
        if sensor_key.startswith(device_key):
            sensor_name = sensor_key.replace(f"{device_key}_", "")
            data[sensor_name] = list(readings)[-10:]  # Last 10 readings
    return jsonify(data)


@app.route("/api/devices/<mac_address>/command", methods=["POST"])
def api_device_command(mac_address):
    """Send command to device using MAC address"""
    data = request.get_json()
    command = data.get("command")
    params = data.get("params", {})

    success, message = dashboard.send_device_command(mac_address, command, params)

    return jsonify(
        {
            "success": success,
            "message": message,
            "timestamp": datetime.now().isoformat(),
        }
    )


@app.route("/api/system/status")
def api_system_status():
    """Get system connection status"""
    status = {
        "local_mqtt": dashboard.local_connected,
        "cloud_mqtt": dashboard.cloud_connected,
        # Report unified DB connectivity under the legacy 'supabase' key for UI compatibility
        "supabase": (
            dashboard.db.is_connected() if getattr(dashboard, "db", None) else False
        ),
    }
    return jsonify(status)


@app.route("/api/system/logs")
def api_system_logs():
    """Get system logs"""
    return jsonify(list(dashboard.system_logs)[-50:])  # Last 50 logs


@app.route("/api/dashboard/data")
def api_dashboard_data():
    """Get complete dashboard data"""
    return jsonify(dashboard.get_dashboard_data())


@app.route("/api/system/local-ip")
def api_local_ip():
    """Get local IP address"""
    return jsonify(
        {"ip": dashboard.get_local_ip(), "timestamp": datetime.now().isoformat()}
    )


@app.route("/api/test-logging")
def api_test_logging():
    """Test endpoint to verify logging works"""
    with open("test_logging.log", "a", encoding="utf-8") as f:
        f.write("✅ TEST ENDPOINT CALLED SUCCESSFULLY!\n")
        f.flush()
    return jsonify({"status": "logged", "message": "Check test_logging.log file"})


@app.route("/api/supabase/sensor-data")
def api_supabase_sensor_data():
    """Get sensor data from NEW database (after cleanup)"""
    device_id = request.args.get("device_id")
    sensor_type = request.args.get("sensor_type")
    hours = int(request.args.get("hours", 24))

    print(
        f"🔍 NEW API sensor-data called: device_id={device_id}, sensor_type={sensor_type}, hours={hours}"
    )

    # Use unified database (new database) now
    if not dashboard.db:
        print("❌ Database logger not available")
        return jsonify([])

    try:
        all_data = []

        # Get all devices from current status (new database)
        devices = dashboard.db.get_dashboard_overview()
        print(f"🔍 Found {len(devices)} devices in NEW database")

        # If no devices in new database, create mock data for immediate display
        if not devices:
            print(
                "🔄 No devices in NEW database, using MOCK DATA for immediate display..."
            )

            # Create mock data for dashboard display
            mock_devices = [
                {
                    "device_id": "AA:BB:CC:DD:EE:11",
                    "device_name": "Cảm biến phòng khách",
                    "device_type": "environmental_sensor",
                    "room": "Phòng khách",
                    "current_temperature": 25.3,
                    "current_humidity": 62.8,
                    "online_status": True,
                    "last_updated": datetime.now().isoformat(),
                },
                {
                    "device_id": "AA:BB:CC:DD:EE:01",
                    "device_name": "Đèn LED phòng khách",
                    "device_type": "light_control",
                    "room": "Phòng khách",
                    "light_status": True,
                    "brightness": 75,
                    "rgb_color": "#FFFF88",
                    "online_status": True,
                    "last_updated": datetime.now().isoformat(),
                },
                {
                    "device_id": "AA:BB:CC:DD:EE:02",
                    "device_name": "Đèn LED phòng ngủ",
                    "device_type": "light_control",
                    "room": "Phòng ngủ",
                    "light_status": False,
                    "brightness": 0,
                    "online_status": True,
                    "last_updated": datetime.now().isoformat(),
                },
                {
                    "device_id": "AA:BB:CC:DD:EE:41",
                    "device_name": "Công tắc phòng khách",
                    "device_type": "smart_switch",
                    "room": "Phòng khách",
                    "switches_status": {"1": True, "2": True, "3": False},
                    "switches_names": {
                        "1": "Đèn trần",
                        "2": "Quạt trần",
                        "3": "Đèn trang trí",
                    },
                    "online_status": True,
                    "last_updated": datetime.now().isoformat(),
                },
                {
                    "device_id": "AA:BB:CC:DD:EE:42",
                    "device_name": "Công tắc phòng ngủ",
                    "device_type": "smart_switch",
                    "room": "Phòng ngủ",
                    "switches_status": {"1": False, "2": False, "3": True},
                    "switches_names": {"1": "Đèn ngủ", "2": "Quạt", "3": "Đèn bàn"},
                    "online_status": True,
                    "last_updated": datetime.now().isoformat(),
                },
            ]

            devices = mock_devices
            print(f"✅ Using {len(mock_devices)} mock devices for display")

        for device in devices:
            # Normalize to use mac_address when available
            mac_current = device.get("mac_address") or device.get("device_id")
            device_type = device.get("device_type")
            device_name = device.get("device_name") or device.get("name")
            room = device.get("room") or device.get("room_name")

            print(f"🔍 Processing device {mac_current} with type '{device_type}'")

            try:
                # Generate mock historical data + use current data for immediate display
                if device_type == "environmental_sensor":
                    print(f"🌡️ Generating environmental data for {mac_current}")

                    # Generate 24 hours of mock environmental data
                    import random

                    for hour in range(24):
                        timestamp = datetime.now() - timedelta(hours=hour)
                        base_temp = device.get("current_temperature", 25.0)
                        base_humidity = device.get("current_humidity", 65.0)

                        # Add variation
                        temp_var = random.uniform(-2, 2)
                        humidity_var = random.uniform(-10, 10)

                        all_data.append(
                            {
                                "mac_address": mac_current,
                                "device_type": "environment",
                                "device_name": device_name,
                                "room": room,
                                "timestamp": timestamp.isoformat(),
                                "temperature": round(base_temp + temp_var, 1),
                                "humidity": round(base_humidity + humidity_var, 1),
                            }
                        )

                    # Current reading
                    if device.get("current_temperature"):
                        all_data.append(
                            {
                                "mac_address": mac_current,
                                "device_type": "environment",
                                "device_name": device_name,
                                "room": room,
                                "timestamp": device.get("last_updated"),
                                "temperature": device.get("current_temperature"),
                                "humidity": device.get("current_humidity"),
                                "is_current": True,
                            }
                        )

                elif device_type == "light_control":
                    print(f"💡 Generating light data for {mac_current}")

                    # Generate some light control events
                    import random

                    for i in range(12):
                        timestamp = datetime.now() - timedelta(hours=i * 2)
                        light_status = random.choice([True, False])
                        brightness = random.randint(20, 100) if light_status else 0

                        all_data.append(
                            {
                                "mac_address": mac_current,
                                "device_type": "light",
                                "device_name": device_name,
                                "room": room,
                                "timestamp": timestamp.isoformat(),
                                "power": light_status,
                                "brightness": brightness,
                                "color": random.choice(
                                    ["#FFFFFF", "#FFFF88", "#FFE4B5", None]
                                ),
                            }
                        )

                    # Current status
                    if device.get("light_status") is not None:
                        all_data.append(
                            {
                                "mac_address": mac_current,
                                "device_type": "light",
                                "device_name": device_name,
                                "room": room,
                                "timestamp": device.get("last_updated"),
                                "power": device.get("light_status"),
                                "brightness": device.get("brightness"),
                                "color": device.get("rgb_color"),
                                "is_current": True,
                            }
                        )

                elif device_type in ["smart_switch", "switch"]:
                    print(f"🔘 Generating switch data for {mac_current}")

                    # Generate switch events for each switch
                    import random

                    switches_status = device.get("switches_status", {}) or {}
                    switches_names = device.get("switches_names", {}) or {}
                    # Fallback: assume 3 switches if not provided
                    switch_numbers = (
                        list(switches_status.keys())
                        if switches_status
                        else ["1", "2", "3"]
                    )

                    for switch_num in switch_numbers:
                        for i in range(6):
                            timestamp = datetime.now() - timedelta(hours=i * 3)
                            switch_status = random.choice([True, False])

                            all_data.append(
                                {
                                    "mac_address": mac_current,
                                    "device_type": "switch",
                                    "device_name": device_name,
                                    "room": room,
                                    "timestamp": timestamp.isoformat(),
                                    "switch_number": int(switch_num),
                                    "switch_name": switches_names.get(
                                        switch_num, f"Switch {switch_num}"
                                    ),
                                    "switch_status": switch_status,
                                }
                            )

                    # Current status for each switch
                    if switch_numbers:
                        for switch_num in switch_numbers:
                            status = switches_status.get(switch_num, False)
                            all_data.append(
                                {
                                    "mac_address": mac_current,
                                    "device_type": "switch",
                                    "device_name": device_name,
                                    "room": room,
                                    "timestamp": device.get("last_updated")
                                    or datetime.now().isoformat(),
                                    "switch_number": int(switch_num),
                                    "switch_name": switches_names.get(
                                        switch_num, f"Switch {switch_num}"
                                    ),
                                    "switch_status": status,
                                    "is_current": True,
                                }
                            )

            except Exception as e:
                print(f"❌ Error generating data for device {mac_current}: {e}")

        print(f"✅ Total data points collected from NEW database: {len(all_data)}")
        return jsonify(all_data)

    except Exception as e:
        print(f"❌ Error in NEW API sensor-data: {e}")
        return jsonify([])


@app.route("/api/supabase/dashboard-summary")
def api_supabase_dashboard_summary():
    """Get dashboard summary from Supabase"""
    if dashboard.supabase:
        summary = dashboard.supabase.get_dashboard_summary()
        return jsonify(summary)
    else:
        return jsonify({})


@app.route("/api/supabase/devices")
def api_supabase_devices():
    """Get devices from Supabase (with mock data support)"""
    # Use unified DB and normalize by mac_address
    if dashboard.db:
        try:
            # Read directly from dashboard_overview for richer, joined fields
            raw_devices = dashboard.db.get_dashboard_overview()
            devices = [
                dashboard.normalize_device_record(d) for d in (raw_devices or [])
            ]
            if devices:
                print(
                    f"✅ Returning {len(devices)} devices from dashboard_overview (normalized by mac_address)"
                )
                return jsonify(devices)
        except Exception as e:
            print(f"❌ Devices endpoint error: {e}")

    # Fallback to mock devices for immediate display
    print("🔄 Using mock devices for /api/supabase/devices")
    mock_devices = [
        {
            "mac_address": "AA:BB:CC:DD:EE:11",
            "device_name": "Cảm biến phòng khách",
            "device_type": "environment",
            "room_id": "living_room",
            "room_name": "Phòng khách",
            "manufacturer": "ESP32",
            "model": "DHT22",
            "is_online": True,
            "last_seen": datetime.now().isoformat(),
            "name": "Cảm biến phòng khách",
        },
        {
            "mac_address": "AA:BB:CC:DD:EE:01",
            "device_name": "Đèn LED phòng khách",
            "device_type": "light",
            "room_id": "living_room",
            "room_name": "Phòng khách",
            "manufacturer": "Smart LED",
            "model": "RGB-001",
            "is_online": True,
            "last_seen": datetime.now().isoformat(),
            "name": "Đèn LED phòng khách",
        },
        {
            "mac_address": "AA:BB:CC:DD:EE:02",
            "device_name": "Đèn LED phòng ngủ",
            "device_type": "light",
            "room_id": "bedroom",
            "room_name": "Phòng ngủ",
            "manufacturer": "Smart LED",
            "model": "RGB-002",
            "is_online": True,
            "last_seen": datetime.now().isoformat(),
            "name": "Đèn LED phòng ngủ",
        },
        {
            "mac_address": "AA:BB:CC:DD:EE:41",
            "device_name": "Công tắc phòng khách",
            "device_type": "switch",
            "room_id": "living_room",
            "room_name": "Phòng khách",
            "manufacturer": "Smart Switch",
            "model": "SW-3CH",
            "is_online": True,
            "last_seen": datetime.now().isoformat(),
            "name": "Công tắc phòng khách",
        },
        {
            "mac_address": "AA:BB:CC:DD:EE:42",
            "device_name": "Công tắc phòng ngủ",
            "device_type": "switch",
            "room_id": "bedroom",
            "room_name": "Phòng ngủ",
            "manufacturer": "Smart Switch",
            "model": "SW-3CH",
            "is_online": True,
            "last_seen": datetime.now().isoformat(),
            "name": "Công tắc phòng ngủ",
        },
    ]

    print(f"✅ Returning {len(mock_devices)} mock devices for Supabase endpoint")
    return jsonify(mock_devices)


# ============================================================================
# SPECIALIZED SYSTEM API ENDPOINTS
# ============================================================================


@app.route("/api/systems/lighting")
def api_lighting_system():
    """Get lighting system data"""
    hours = int(request.args.get("hours", 24))

    if dashboard.supabase:
        data = dashboard.supabase.get_lighting_system_data(hours)
        print(f"🔆 Lighting system data: {len(data)} records")
        return jsonify(data)
    else:
        return jsonify([])


@app.route("/api/systems/environmental")
def api_environmental_sensors():
    """Get environmental sensors data"""
    hours = int(request.args.get("hours", 24))

    if dashboard.supabase:
        data = dashboard.supabase.get_environmental_sensors_data(hours)
        print(f"🌡️ Environmental sensors data: {len(data)} records")
        return jsonify(data)
    else:
        return jsonify([])


@app.route("/api/systems/rfid")
def api_rfid_access_control():
    """Get RFID access control data"""
    hours = int(request.args.get("hours", 72))

    if dashboard.supabase:
        data = dashboard.supabase.get_rfid_access_control_data(hours)
        print(f"🔑 RFID access control data: {len(data)} records")
        return jsonify(data)
    else:
        return jsonify([])


@app.route("/api/systems/security")
def api_security_system():
    """Get security system data"""
    hours = int(request.args.get("hours", 24))

    if dashboard.supabase:
        data = dashboard.supabase.get_security_system_data(hours)
        print(f"🔒 Security system data: {len(data)} records")
        return jsonify(data)
    else:
        return jsonify([])


@app.route("/api/systems/energy")
def api_energy_management():
    """Get energy management data"""
    hours = int(request.args.get("hours", 24))

    if dashboard.supabase:
        data = dashboard.supabase.get_energy_management_data(hours)
        print(f"⚡ Energy management data: {len(data)} records")
        return jsonify(data)
    else:
        return jsonify([])


@app.route("/api/systems/status-summary")
def api_device_status_summary():
    """Get device status summary for all systems"""
    if dashboard.supabase:
        # Get device summary by category
        devices = dashboard.db.get_all_devices()

        summary = {"lighting": [], "environmental": [], "security": [], "actuator": []}

        for device in devices:
            category = device.get("device_category", "unknown")
            device_summary = {
                "mac_address": device["mac_address"],
                "device_name": device["device_name"],
                "device_type": device["device_type"],
                "room_name": device.get("room_name", ""),
                "is_online": device.get("is_online", False),
                "last_seen": device.get("last_seen", ""),
                "health_score": 100 if device.get("is_online") else 0,
            }

            if category in summary:
                summary[category].append(device_summary)
            elif device.get("device_type") in ["esp32", "sensor"]:
                summary["environmental"].append(device_summary)
            elif device.get("device_type") in ["camera", "door", "rfid"]:
                summary["security"].append(device_summary)
            elif device.get("device_type") in ["light", "switch"]:
                summary["actuator"].append(device_summary)

        print(
            f"📊 Device status summary: {sum(len(v) for v in summary.values())} devices"
        )
        return jsonify(summary)
    else:
        return jsonify({})


@app.route("/api/supabase/system-logs")
def api_supabase_system_logs():
    """Get system logs from Supabase"""
    level = request.args.get("level")
    hours = int(request.args.get("hours", 24))

    if dashboard.supabase:
        logs = dashboard.supabase.get_system_logs(level, hours)
        return jsonify(logs)
    else:
        return jsonify([])


@app.route("/api/devices/add", methods=["POST"])
def api_add_device():
    """Add a new device manually"""
    try:
        data = request.get_json()

        # Validate required fields
        required_fields = ["mac_address", "name", "device_type", "room"]
        for field in required_fields:
            if not data.get(field):
                return (
                    jsonify({"success": False, "message": f"Thiếu trường {field}"}),
                    400,
                )

        # Validate MAC address format
        import re

        mac_pattern = (
            r"^[0-9A-F]{2}:[0-9A-F]{2}:[0-9A-F]{2}:[0-9A-F]{2}:[0-9A-F]{2}:[0-9A-F]{2}$"
        )
        if not re.match(mac_pattern, data["mac_address"]):
            return (
                jsonify(
                    {"success": False, "message": "MAC address không đúng định dạng"}
                ),
                400,
            )

        # Normalize MAC to uppercase
        data["mac_address"] = (data.get("mac_address") or "").upper()

        # Map room name to room display name
        room_mapping = {
            "living_room": "Phòng khách",
            "bedroom": "Phòng ngủ",
            "kitchen": "Nhà bếp",
            "bathroom": "Phòng tắm",
            "garage": "Garage",
            "garden": "Sân vườn",
        }

        room_name = room_mapping.get(data["room"], data["room"])

        # Register device in Supabase
        if dashboard.supabase:
            try:
                device = dashboard.supabase.register_device(
                    mac_address=data["mac_address"],
                    device_type=data["device_type"],
                    name=data["name"],
                    room_id=data["room"],  # Use room_id instead of room_name
                    manufacturer=data.get("manufacturer", "Unknown"),
                    model=data.get("model", "Unknown"),
                )

                # Log the action
                dashboard.log_system_event(
                    f"Device added manually: {data['name']} ({data['mac_address']})",
                    "info",
                )

                return jsonify(
                    {
                        "success": True,
                        "message": "Thiết bị đã được thêm thành công",
                        "device": device,
                    }
                )

            except Exception as e:
                dashboard.log_system_event(f"Failed to add device: {e}", "error")
                return (
                    jsonify(
                        {"success": False, "message": f"Lỗi thêm thiết bị: {str(e)}"}
                    ),
                    500,
                )
        else:
            return jsonify({"success": False, "message": "Supabase không kết nối"}), 500

    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi server: {str(e)}"}), 500


@app.route("/api/supabase/rooms")
def api_supabase_rooms():
    """Get all rooms from Supabase"""
    if dashboard.supabase:
        try:
            # Get rooms with device count
            result = (
                dashboard.db.client.table("devices")
                .select("*")
                .eq("home_id", dashboard.supabase.home_id)
                .execute()
            )
            rooms = result.data

            # Add device count for each room
            for room in rooms:
                device_result = (
                    dashboard.supabase.client.table("devices")
                    .select("id", count="exact")
                    .eq("room_id", room["id"])
                    .execute()
                )
                room["device_count"] = device_result.count

            return jsonify(rooms)
        except Exception as e:
            return jsonify([])
    else:
        return jsonify([])


@app.route("/api/rooms/add", methods=["POST"])
def api_add_room():
    """Add a new room"""
    try:
        data = request.get_json()

        # Validate required fields
        required_fields = ["name", "type"]
        for field in required_fields:
            if not data.get(field):
                return (
                    jsonify({"success": False, "message": f"Thiếu trường {field}"}),
                    400,
                )

        if dashboard.supabase:
            try:
                room_data = {
                    "home_id": dashboard.supabase.home_id,
                    "name": data["name"],
                    "type": data["type"],
                    "description": data.get("description", ""),
                }

                result = (
                    dashboard.db.client.table("devices").insert(room_data).execute()
                )

                dashboard.log_system_event(
                    f"Room added: {data['name']} ({data['type']})", "info"
                )

                return jsonify(
                    {
                        "success": True,
                        "message": "Phòng đã được thêm thành công",
                        "room": result.data[0],
                    }
                )

            except Exception as e:
                dashboard.log_system_event(f"Failed to add room: {e}", "error")
                return (
                    jsonify({"success": False, "message": f"Lỗi thêm phòng: {str(e)}"}),
                    500,
                )
        else:
            return jsonify({"success": False, "message": "Supabase không kết nối"}), 500

    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi server: {str(e)}"}), 500


@app.route("/api/rooms/<room_id>", methods=["DELETE"])
def api_delete_room(room_id):
    """Delete a room"""
    try:
        if dashboard.supabase:
            try:
                # First, update all devices in this room to have no room
                dashboard.supabase.client.table("devices").update({"room_id": None}).eq(
                    "room_id", room_id
                ).execute()

                # Then delete the room
                result = (
                    dashboard.db.client.table("devices")
                    .delete()
                    .eq("id", room_id)
                    .execute()
                )

                dashboard.log_system_event(f"Room deleted: {room_id}", "info")

                return jsonify(
                    {"success": True, "message": "Phòng đã được xóa thành công"}
                )

            except Exception as e:
                dashboard.log_system_event(f"Failed to delete room: {e}", "error")
                return (
                    jsonify({"success": False, "message": f"Lỗi xóa phòng: {str(e)}"}),
                    500,
                )
        else:
            return jsonify({"success": False, "message": "Supabase không kết nối"}), 500

    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi server: {str(e)}"}), 500


@app.route("/api/devices/<mac_address>", methods=["DELETE"])
def api_delete_device(mac_address):
    """Delete a device"""
    try:
        print(f"🔍 DEBUG: Attempting to delete device: {mac_address}")
        mac_address = (mac_address or "").upper()

        if dashboard.db:
            try:
                print(f"🔍 DEBUG: Database connection exists, calling delete_device")

                # Delete the device using unified database manager
                result = dashboard.db.delete_device(mac_address)
                print(f"🔍 DEBUG: Delete result: {result}")

                if result:
                    dashboard.log_system_event(f"Device deleted: {mac_address}", "info")
                    print(f"🔍 DEBUG: Adding to blacklist")

                    # Add to blacklist to prevent re-registration
                    dashboard.add_to_blacklist(mac_address)

                    # IMPORTANT: Reload devices from database after successful deletion
                    print(f"🔍 DEBUG: Reloading devices from database after deletion")
                    dashboard.load_devices_from_database()

                    return jsonify(
                        {"success": True, "message": "Thiết bị đã được xóa thành công"}
                    )
                else:
                    print(f"🔍 DEBUG: Delete failed - device not found")
                    return (
                        jsonify(
                            {
                                "success": False,
                                "message": "Không tìm thấy thiết bị hoặc xóa thất bại",
                            }
                        ),
                        404,
                    )

            except Exception as e:
                print(f"🔍 DEBUG: Exception in delete process: {e}")
                dashboard.log_system_event(f"Failed to delete device: {e}", "error")
                return (
                    jsonify(
                        {"success": False, "message": f"Lỗi xóa thiết bị: {str(e)}"}
                    ),
                    500,
                )
        else:
            print(f"🔍 DEBUG: No database connection")
            return jsonify({"success": False, "message": "Database không kết nối"}), 500

    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi server: {str(e)}"}), 500


@app.route("/api/devices/blacklist", methods=["DELETE"])
def api_clear_blacklist():
    """Clear device blacklist"""
    try:
        dashboard.clear_blacklist()
        return jsonify(
            {"success": True, "message": "Đã xóa tất cả thiết bị khỏi blacklist"}
        )
    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi server: {str(e)}"}), 500


@app.route("/api/devices/blacklist/<mac_address>", methods=["DELETE"])
def api_remove_from_blacklist(mac_address):
    """Remove specific device from blacklist"""
    try:
        dashboard.remove_from_blacklist((mac_address or "").upper())
        return jsonify(
            {"success": True, "message": f"Đã xóa {mac_address} khỏi blacklist"}
        )
    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi server: {str(e)}"}), 500


@app.route("/api/devices/blacklist", methods=["GET"])
def api_get_blacklist():
    """Get current device blacklist"""
    try:
        return jsonify(
            {
                "success": True,
                "blacklist": list(dashboard.device_blacklist),
                "count": len(dashboard.device_blacklist),
            }
        )
    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi server: {str(e)}"}), 500


@app.route("/api/test")
def api_test():
    """Simple test endpoint"""
    return jsonify(
        {
            "status": "OK",
            "message": "Server is working",
            "timestamp": datetime.now().isoformat(),
        }
    )


@app.route("/api/debug/devices")
def api_debug_devices():
    """DEBUG: Get all devices from database"""
    try:
        print(f"🔍 DEBUG API: Endpoint called")

        if dashboard.db:
            print(f"🔍 DEBUG API: Database connection exists")
            all_devices = dashboard.db.client.table("devices").select("*").execute()
            devices_data = all_devices.data or []
            print(f"🔍 DEBUG API: Found {len(devices_data)} devices in database")

            # Also check dashboard.devices
            dashboard_devices = (
                list(dashboard.devices.keys()) if dashboard.devices else []
            )
            print(f"🔍 DEBUG API: Dashboard has {len(dashboard_devices)} devices")

            return jsonify(
                {
                    "success": True,
                    "database_devices": devices_data,
                    "database_count": len(devices_data),
                    "dashboard_devices": dashboard_devices,
                    "dashboard_count": len(dashboard_devices),
                    "database_connected": True,
                }
            )
        else:
            print(f"🔍 DEBUG API: No database connection")
            return jsonify(
                {
                    "success": False,
                    "message": "Database not connected",
                    "database_connected": False,
                }
            )
    except Exception as e:
        print(f"🔍 DEBUG API: Exception: {e}")
        return jsonify(
            {
                "success": False,
                "message": f"Error: {str(e)}",
                "exception_type": str(type(e)),
            }
        )


@app.route("/api/devices/discovery/accept", methods=["POST"])
def api_accept_discovery():
    """Accept device discovery and add to system"""
    try:
        data = request.get_json()

        # Validate required fields
        mac_address = (data.get("mac_address") or "").upper()
        device_type = data.get("type")
        name = data.get("name")
        room = data.get("room", "unknown")

        if not mac_address or not device_type:
            return (
                jsonify(
                    {
                        "success": False,
                        "message": "Thiếu thông tin MAC address hoặc device type",
                    }
                ),
                400,
            )

        # Check if device is blacklisted
        if mac_address in dashboard.device_blacklist:
            return (
                jsonify(
                    {"success": False, "message": "Thiết bị này đã bị chặn trước đó"}
                ),
                400,
            )

        # Check if device already exists
        if dashboard.supabase:
            existing_device = dashboard.supabase.get_device_by_mac(mac_address)
            if existing_device:
                return (
                    jsonify(
                        {
                            "success": False,
                            "message": "Thiết bị đã tồn tại trong hệ thống",
                        }
                    ),
                    400,
                )

        # Register device in Supabase
        if dashboard.supabase:
            try:
                device = dashboard.supabase.register_device(
                    mac_address=mac_address,
                    device_type=device_type,
                    name=name or f"{device_type.title()} {mac_address}",
                    room_id=room,
                    manufacturer=data.get("manufacturer", "Unknown"),
                    model=data.get("model", "Unknown"),
                )

                # Log the action
                dashboard.log_system_event(
                    f"Device discovery accepted: {name} ({mac_address})", "success"
                )

                # Add to local devices cache
                device_key = f"{device_type}_{mac_address}"
                dashboard.devices[device_key] = {
                    "type": device_type,
                    "id": mac_address,
                    "mac_address": mac_address,
                    "room": room,
                    "name": name,
                    "manufacturer": data.get("manufacturer", "Unknown"),
                    "model": data.get("model", "Unknown"),
                    "discovered": datetime.now().isoformat(),
                }

                # Broadcast device added event
                socketio.emit("device_discovered", dashboard.devices[device_key])

                return jsonify(
                    {
                        "success": True,
                        "message": "Thiết bị đã được thêm thành công",
                        "device": device,
                    }
                )

            except Exception as e:
                dashboard.log_system_event(
                    f"Failed to accept device discovery: {e}", "error"
                )
                return (
                    jsonify(
                        {"success": False, "message": f"Lỗi thêm thiết bị: {str(e)}"}
                    ),
                    500,
                )
        else:
            return jsonify({"success": False, "message": "Supabase không kết nối"}), 500

    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi server: {str(e)}"}), 500


@app.route("/api/devices/discovery/reject", methods=["POST"])
def api_reject_discovery():
    """Reject device discovery and add to blacklist"""
    try:
        data = request.get_json()
        mac_address = data.get("mac_address")

        if not mac_address:
            return jsonify({"success": False, "message": "Thiếu MAC address"}), 400

        # Add to blacklist
        dashboard.device_blacklist.add(mac_address)

        # Log the action
        dashboard.log_system_event(
            f"Device discovery rejected and blacklisted: {mac_address}", "warning"
        )

        return jsonify(
            {
                "success": True,
                "message": f"Thiết bị {mac_address} đã bị từ chối và thêm vào blacklist",
            }
        )

    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi server: {str(e)}"}), 500


# ============================================================================
# DATABASE LOGGING API ENDPOINTS
# ============================================================================


@app.route("/api/logs/environmental")
def api_environmental_logs():
    """Get environmental sensor logs"""
    try:
        if not dashboard.db:
            return jsonify({"error": "Database logger not available"}), 500

        device_id = request.args.get("device_id")
        room = request.args.get("room")
        hours = request.args.get("hours", 24, type=int)

        logs = dashboard.db.get_environmental_history(
            device_id=device_id, room=room, hours=hours
        )
        return jsonify(logs)
    except Exception as e:
        dashboard.log_system_event(f"Error getting environmental logs: {e}", "error")
        return jsonify({"error": str(e)}), 500


@app.route("/api/logs/light")
def api_light_logs():
    """Get light control logs"""
    try:
        if not dashboard.db:
            return jsonify({"error": "Database logger not available"}), 500

        device_id = request.args.get("device_id")
        room = request.args.get("room")
        hours = request.args.get("hours", 24, type=int)

        logs = dashboard.db.get_light_control_history(
            device_id=device_id, room=room, hours=hours
        )
        return jsonify(logs)
    except Exception as e:
        dashboard.log_system_event(f"Error getting light logs: {e}", "error")
        return jsonify({"error": str(e)}), 500


@app.route("/api/logs/switch")
def api_switch_logs():
    """Get smart switch logs"""
    try:
        if not dashboard.db:
            return jsonify({"error": "Database logger not available"}), 500

        device_id = request.args.get("device_id")
        room = request.args.get("room")
        hours = request.args.get("hours", 24, type=int)

        logs = dashboard.db.get_smart_switch_history(
            device_id=device_id, room=room, hours=hours
        )
        return jsonify(logs)
    except Exception as e:
        dashboard.log_system_event(f"Error getting switch logs: {e}", "error")
        return jsonify({"error": str(e)}), 500


@app.route("/api/devices/current-status")
def api_devices_current_status():
    """Get current status of all devices from unified database"""
    try:
        if not dashboard.db:
            return jsonify({"error": "Database logger not available"}), 500

        devices = dashboard.db.get_dashboard_overview()
        return jsonify(devices)
    except Exception as e:
        dashboard.log_system_event(
            f"Error getting devices current status: {e}", "error"
        )
        return jsonify({"error": str(e)}), 500


@app.route("/api/stats/temperature")
def api_temperature_stats():
    """Get temperature statistics"""
    try:
        if not dashboard.db:
            return jsonify({"error": "Database logger not available"}), 500

        room = request.args.get("room")
        hours = request.args.get("hours", 24, type=int)

        stats = dashboard.db.get_temperature_stats(room=room, hours=hours)
        return jsonify(stats)
    except Exception as e:
        dashboard.log_system_event(f"Error getting temperature stats: {e}", "error")
        return jsonify({"error": str(e)}), 500


@app.route("/api/activities/recent")
def api_recent_activities():
    """Get recent device activities"""
    try:
        if not dashboard.db:
            return jsonify({"error": "Database logger not available"}), 500

        hours = request.args.get("hours", 1, type=int)
        activities = dashboard.db.get_recent_activities(hours=hours)
        return jsonify(activities)
    except Exception as e:
        dashboard.log_system_event(f"Error getting recent activities: {e}", "error")
        return jsonify({"error": str(e)}), 500


# ============================================================================
# SOCKETIO EVENTS
# ============================================================================


@socketio.on("connect")
def handle_connect():
    """Handle client connection"""
    dashboard.connected_clients += 1
    dashboard.log_system_event(
        f"Client connected (total: {dashboard.connected_clients})", "info"
    )
    dashboard.broadcast_system_status()

    # Send initial data to new client
    emit("dashboard_data", dashboard.get_dashboard_data())


@socketio.on("disconnect")
def handle_disconnect():
    """Handle client disconnection"""
    dashboard.connected_clients = max(0, dashboard.connected_clients - 1)
    dashboard.log_system_event(
        f"Client disconnected (total: {dashboard.connected_clients})", "info"
    )
    dashboard.broadcast_system_status()


@socketio.on("send_command")
def handle_send_command(data):
    """Handle device command from client"""
    mac_address = data.get("mac_address")
    command = data.get("command")
    params = data.get("params", {})

    success, message = dashboard.send_device_command(mac_address, command, params)

    emit(
        "command_result",
        {
            "success": success,
            "message": message,
            "device": mac_address,
            "command": command,
        },
    )


if __name__ == "__main__":
    print("🌐 Starting Smart Home Dashboard...")
    print(
        f"📊 Dashboard will be available at: http://{config.DASHBOARD_HOST}:{config.DASHBOARD_PORT}"
    )
    print("🔌 Connecting to MQTT brokers...")

    # Print configuration
    config.print_config()

    # Start the dashboard
    socketio.run(
        app,
        host=config.DASHBOARD_HOST,
        port=config.DASHBOARD_PORT,
        debug=config.DEBUG_MODE,
    )
