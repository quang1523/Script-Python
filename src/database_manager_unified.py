#!/usr/bin/env python3
"""
Smart Home Database Manager - Unified Version
Module quản lý database theo thiết kế phân tán device type
"""

import os
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import logging
from supabase import create_client, Client

# Cấu hình logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SmartHomeDatabaseUnified:
    """Class quản lý database thống nhất cho smart home system"""

    def __init__(self, supabase_url: str = None, supabase_key: str = None):
        """
        Khởi tạo kết nối Supabase
        """
        # Hardcoded Supabase credentials
        self.url = supabase_url or "https://vmdyijtnvvrqctitijbw.supabase.co"
        self.key = (
            supabase_key
            or "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InZtZHlpanRudnZycWN0aXRpamJ3Iiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc1MDgzMjMyNywiZXhwIjoyMDY2NDA4MzI3fQ.lBTyItJoHNdyk8QmurUVYaASF0yblNVQL0g1RcpmaF0"
        )

        if not self.url or not self.key:
            raise ValueError("Cần cung cấp SUPABASE_URL và SUPABASE_KEY")

        try:
            self.client: Client = create_client(self.url, self.key)
            logger.info("✅ Kết nối Supabase thành công - Unified Schema")
        except Exception as e:
            logger.error(f"❌ Lỗi kết nối Supabase: {e}")
            raise

    # =====================================================
    # DEVICE MANAGEMENT
    # =====================================================

    def add_device(
        self,
        device_id: str,
        device_name: str,
        device_type: str,
        room: str,
        mac_address: str = None,
        manufacturer: str = None,
        model: str = None,
    ) -> bool:
        """
        Thêm thiết bị mới vào master table

        Args:
            device_id: ID duy nhất của thiết bị
            device_name: Tên thiết bị
            device_type: Loại thiết bị (environmental, light, switch, rfid, power, rain, fire)
            room: Phòng
            mac_address: MAC address (optional)
            manufacturer: Nhà sản xuất (optional)
            model: Model (optional)

        Returns:
            bool: True nếu thành công
        """
        try:
            device_data = {
                "device_id": device_id,
                "device_name": device_name,
                "device_type": device_type,
                "room": room,
                "mac_address": mac_address,
                "manufacturer": manufacturer,
                "model": model,
                "is_active": True,
                "is_online": True,
                "last_seen": datetime.now().isoformat(),
            }

            result = self.client.table("devices").insert(device_data).execute()

            # Tạo current_status entry tương ứng
            if device_type == "environmental":
                self.client.table("environmental_current_status").insert(
                    {
                        "device_id": device_id,
                        "current_temperature": 0.0,
                        "current_humidity": 0.0,
                    }
                ).execute()
            elif device_type == "light":
                self.client.table("light_current_status").insert(
                    {
                        "device_id": device_id,
                        "current_power_state": False,
                        "current_brightness": 0,
                    }
                ).execute()
            elif device_type == "switch":
                self.client.table("switch_current_status").insert(
                    {
                        "device_id": device_id,
                        "switches_state": '{"1": false, "2": false, "3": false}',
                        "switches_names": '{"1": "Switch 1", "2": "Switch 2", "3": "Switch 3"}',
                        "switch_count": 3,
                    }
                ).execute()
            elif device_type == "rfid":
                self.client.table("rfid_current_status").insert(
                    {"device_id": device_id, "reader_status": "active"}
                ).execute()
            elif device_type == "power":
                self.client.table("power_current_status").insert(
                    {
                        "device_id": device_id,
                        "current_voltage": 0.0,
                        "current_power": 0.0,
                        "total_energy": 0.0,
                    }
                ).execute()
            elif device_type == "rain":
                self.client.table("rain_current_status").insert(
                    {
                        "device_id": device_id,
                        "current_rain_detected": False,
                        "sensor_status": "normal",
                    }
                ).execute()
            elif device_type == "fire":
                self.client.table("fire_current_status").insert(
                    {
                        "device_id": device_id,
                        "current_fire_detected": False,
                        "current_alert_level": "normal",
                        "sensor_status": "normal",
                    }
                ).execute()

            logger.info(f"✅ Thêm thiết bị thành công: {device_name} ({device_id})")
            return True

        except Exception as e:
            logger.error(f"❌ Lỗi thêm thiết bị: {e}")
            return False

    def get_all_devices(self) -> List[Dict]:
        """Lấy tất cả thiết bị từ master table"""
        try:
            result = (
                self.client.table("devices")
                .select("*")
                .eq("is_active", True)
                .order("room, device_name")
                .execute()
            )
            return result.data
        except Exception as e:
            logger.error(f"❌ Lỗi get all devices: {e}")
            return []

    def get_dashboard_overview(self) -> List[Dict]:
        """Lấy tổng quan dashboard từ view"""
        try:
            result = self.client.table("dashboard_overview").select("*").execute()
            return result.data
        except Exception as e:
            logger.error(f"❌ Lỗi get dashboard overview: {e}")
            return []

    def get_devices_by_type(self, device_type: str) -> List[Dict]:
        """Lấy thiết bị theo loại"""
        try:
            result = (
                self.client.table("devices")
                .select("*")
                .eq("device_type", device_type)
                .eq("is_active", True)
                .execute()
            )
            return result.data
        except Exception as e:
            logger.error(f"❌ Lỗi get devices by type: {e}")
            return []

    def get_devices_by_room(self, room: str) -> List[Dict]:
        """Lấy thiết bị theo phòng"""
        try:
            result = (
                self.client.table("devices")
                .select("*")
                .eq("room", room)
                .eq("is_active", True)
                .execute()
            )
            return result.data
        except Exception as e:
            logger.error(f"❌ Lỗi get devices by room: {e}")
            return []

    def update_device_online_status(self, device_id: str, is_online: bool) -> bool:
        """Cập nhật trạng thái online của thiết bị"""
        try:
            result = (
                self.client.table("devices")
                .update(
                    {"is_online": is_online, "last_seen": datetime.now().isoformat()}
                )
                .eq("device_id", device_id)
                .execute()
            )
            return True
        except Exception as e:
            logger.error(f"❌ Lỗi update device online status: {e}")
            return False

    def delete_device(self, mac_address: str) -> bool:
        """Xóa thiết bị (hard delete - simple approach)"""
        try:
            print(f"🔍 DEBUG: Starting delete_device for {mac_address}")

            # First, let's check what devices exist and their mac_addresses
            print(f"🔍 DEBUG: Checking existing devices in database...")
            all_devices = (
                self.client.table("devices")
                .select("device_id, device_name, mac_address")
                .execute()
            )
            print(f"🔍 DEBUG: Found {len(all_devices.data)} devices in database:")
            for device in all_devices.data:
                print(
                    f"   - {device['device_id']}: {device['device_name']} | MAC: {device['mac_address']}"
                )

            # SIMPLIFIED DELETE: Try both mac_address and device_id
            print(f"🔍 DEBUG: Attempting multiple delete strategies...")

            # Strategy 1: Delete by mac_address
            result1 = (
                self.client.table("devices")
                .delete()
                .eq("mac_address", mac_address)
                .execute()
            )
            print(f"🔍 DEBUG: Delete by mac_address result: {result1.data}")

            # Strategy 2: Delete by device_id (in case mac_address = device_id)
            result2 = (
                self.client.table("devices")
                .delete()
                .eq("device_id", mac_address)
                .execute()
            )
            print(f"🔍 DEBUG: Delete by device_id result: {result2.data}")

            # Success if either strategy worked
            if result1.data or result2.data:
                logger.info(f"✅ Xóa thiết bị thành công: {mac_address}")
                print(
                    f"🔍 DEBUG: Delete successful - Strategy 1: {len(result1.data or [])} | Strategy 2: {len(result2.data or [])}"
                )
                return True
            else:
                logger.warning(f"⚠️ Không tìm thấy thiết bị để xóa: {mac_address}")
                print(f"🔍 DEBUG: No device found to delete")
                return False

        except Exception as e:
            print(f"🔍 DEBUG: Exception in delete_device: {e}")
            print(f"🔍 DEBUG: Exception type: {type(e)}")
            logger.error(f"❌ Lỗi xóa thiết bị: {e}")
            return False

    # =====================================================
    # ENVIRONMENTAL SENSOR OPERATIONS
    # =====================================================

    def log_environmental_data(
        self,
        device_id: str,
        temperature: float,
        humidity: float,
        pressure: float = None,
    ) -> bool:
        """
        Ghi log dữ liệu cảm biến môi trường và cập nhật current status
        """
        try:
            # Insert vào logs table
            result = (
                self.client.table("environmental_logs")
                .insert(
                    {
                        "device_id": device_id,
                        "temperature": temperature,
                        "humidity": humidity,
                        "pressure": pressure,
                        "timestamp": datetime.now().isoformat(),
                    }
                )
                .execute()
            )

            # Update current status
            self.client.table("environmental_current_status").update(
                {
                    "current_temperature": temperature,
                    "current_humidity": humidity,
                    "current_pressure": pressure,
                    "last_updated": datetime.now().isoformat(),
                }
            ).eq("device_id", device_id).execute()

            # Update device last_seen
            self.update_device_online_status(device_id, True)

            logger.info(
                f"✅ Logged environmental data: {device_id} - {temperature}°C, {humidity}%"
            )
            return True

        except Exception as e:
            logger.error(f"❌ Lỗi log environmental data: {e}")
            return False

    def get_environmental_history(self, device_id: str, hours: int = 24) -> List[Dict]:
        """Lấy lịch sử dữ liệu cảm biến môi trường"""
        try:
            since = datetime.now() - timedelta(hours=hours)
            result = (
                self.client.table("environmental_logs")
                .select("*")
                .eq("device_id", device_id)
                .gte("timestamp", since.isoformat())
                .order("timestamp", desc=True)
                .execute()
            )
            return result.data
        except Exception as e:
            logger.error(f"❌ Lỗi get environmental history: {e}")
            return []

    # =====================================================
    # LIGHT CONTROL OPERATIONS
    # =====================================================

    def log_light_control(
        self,
        device_id: str,
        power_state: bool,
        brightness: int = None,
        color_rgb: str = None,
        color_temperature: int = None,
    ) -> bool:
        """
        Ghi log điều khiển đèn và cập nhật current status
        """
        try:
            # Insert vào logs table
            result = (
                self.client.table("light_logs")
                .insert(
                    {
                        "device_id": device_id,
                        "power_state": power_state,
                        "brightness": brightness,
                        "color_rgb": color_rgb,
                        "color_temperature": color_temperature,
                        "timestamp": datetime.now().isoformat(),
                    }
                )
                .execute()
            )

            # Update current status
            update_data = {
                "current_power_state": power_state,
                "last_updated": datetime.now().isoformat(),
            }
            if brightness is not None:
                update_data["current_brightness"] = brightness
            if color_rgb is not None:
                update_data["current_color_rgb"] = color_rgb
            if color_temperature is not None:
                update_data["current_color_temperature"] = color_temperature

            self.client.table("light_current_status").update(update_data).eq(
                "device_id", device_id
            ).execute()

            # Update device last_seen
            self.update_device_online_status(device_id, True)

            logger.info(
                f"✅ Logged light control: {device_id} - Power: {power_state}, Brightness: {brightness}"
            )
            return True

        except Exception as e:
            logger.error(f"❌ Lỗi log light control: {e}")
            return False

    def get_light_history(self, device_id: str, hours: int = 24) -> List[Dict]:
        """Lấy lịch sử điều khiển đèn"""
        try:
            since = datetime.now() - timedelta(hours=hours)
            result = (
                self.client.table("light_logs")
                .select("*")
                .eq("device_id", device_id)
                .gte("timestamp", since.isoformat())
                .order("timestamp", desc=True)
                .execute()
            )
            return result.data
        except Exception as e:
            logger.error(f"❌ Lỗi get light history: {e}")
            return []

    # =====================================================
    # SWITCH OPERATIONS
    # =====================================================

    def log_switch_action(
        self, device_id: str, switch_number: int, switch_name: str, switch_state: bool
    ) -> bool:
        """
        Ghi log hoạt động công tắc và cập nhật current status
        """
        try:
            # Insert vào logs table
            result = (
                self.client.table("switch_logs")
                .insert(
                    {
                        "device_id": device_id,
                        "switch_number": switch_number,
                        "switch_name": switch_name,
                        "switch_state": switch_state,
                        "timestamp": datetime.now().isoformat(),
                    }
                )
                .execute()
            )

            # Lấy current status để update
            current = (
                self.client.table("switch_current_status")
                .select("*")
                .eq("device_id", device_id)
                .execute()
            )
            if current.data:
                switches_state = current.data[0].get("switches_state", {})
                switches_names = current.data[0].get("switches_names", {})

                # Update switches state và names
                switches_state[str(switch_number)] = switch_state
                switches_names[str(switch_number)] = switch_name

                self.client.table("switch_current_status").update(
                    {
                        "switches_state": switches_state,
                        "switches_names": switches_names,
                        "last_updated": datetime.now().isoformat(),
                    }
                ).eq("device_id", device_id).execute()

            # Update device last_seen
            self.update_device_online_status(device_id, True)

            logger.info(
                f"✅ Logged switch action: {device_id} - Switch {switch_number}: {switch_state}"
            )
            return True

        except Exception as e:
            logger.error(f"❌ Lỗi log switch action: {e}")
            return False

    def get_switch_history(self, device_id: str, hours: int = 24) -> List[Dict]:
        """Lấy lịch sử hoạt động công tắc"""
        try:
            since = datetime.now() - timedelta(hours=hours)
            result = (
                self.client.table("switch_logs")
                .select("*")
                .eq("device_id", device_id)
                .gte("timestamp", since.isoformat())
                .order("timestamp", desc=True)
                .execute()
            )
            return result.data
        except Exception as e:
            logger.error(f"❌ Lỗi get switch history: {e}")
            return []

    # =====================================================
    # RFID OPERATIONS
    # =====================================================

    def log_rfid_access(
        self,
        device_id: str,
        card_id: str,
        card_name: str,
        access_granted: bool,
        access_reason: str = None,
    ) -> bool:
        """
        Ghi log truy cập RFID và cập nhật current status
        """
        try:
            # Insert vào logs table
            result = (
                self.client.table("rfid_logs")
                .insert(
                    {
                        "device_id": device_id,
                        "card_id": card_id,
                        "card_name": card_name,
                        "access_granted": access_granted,
                        "access_reason": access_reason,
                        "timestamp": datetime.now().isoformat(),
                    }
                )
                .execute()
            )

            # Update current status
            self.client.table("rfid_current_status").update(
                {
                    "last_card_id": card_id,
                    "last_card_name": card_name,
                    "last_access_granted": access_granted,
                    "last_access_time": datetime.now().isoformat(),
                    "last_updated": datetime.now().isoformat(),
                }
            ).eq("device_id", device_id).execute()

            # Update device last_seen
            self.update_device_online_status(device_id, True)

            logger.info(
                f"✅ Logged RFID access: {device_id} - Card: {card_id}, Access: {access_granted}"
            )
            return True

        except Exception as e:
            logger.error(f"❌ Lỗi log RFID access: {e}")
            return False

    # =====================================================
    # POWER MONITORING OPERATIONS
    # =====================================================

    def log_power_data(
        self,
        device_id: str,
        voltage: float,
        current: float,
        power: float,
        energy: float,
        power_factor: float = None,
        frequency: float = None,
    ) -> bool:
        """
        Ghi log dữ liệu điện năng và cập nhật current status
        """
        try:
            # Insert vào logs table
            result = (
                self.client.table("power_logs")
                .insert(
                    {
                        "device_id": device_id,
                        "voltage": voltage,
                        "current": current,
                        "power": power,
                        "energy": energy,
                        "power_factor": power_factor,
                        "frequency": frequency,
                        "timestamp": datetime.now().isoformat(),
                    }
                )
                .execute()
            )

            # Update current status
            update_data = {
                "current_voltage": voltage,
                "current_current": current,
                "current_power": power,
                "total_energy": energy,
                "last_updated": datetime.now().isoformat(),
            }
            if power_factor is not None:
                update_data["current_power_factor"] = power_factor
            if frequency is not None:
                update_data["current_frequency"] = frequency

            self.client.table("power_current_status").update(update_data).eq(
                "device_id", device_id
            ).execute()

            # Update device last_seen
            self.update_device_online_status(device_id, True)

            logger.info(
                f"✅ Logged power data: {device_id} - Power: {power}W, Energy: {energy}kWh"
            )
            return True

        except Exception as e:
            logger.error(f"❌ Lỗi log power data: {e}")
            return False

    # =====================================================
    # RAIN SENSOR OPERATIONS
    # =====================================================

    def log_rain_detection(
        self,
        device_id: str,
        rain_detected: bool,
        rain_intensity: str = None,
        rain_duration_minutes: int = None,
    ) -> bool:
        """
        Ghi log phát hiện mưa và cập nhật current status
        """
        try:
            # Insert vào logs table
            result = (
                self.client.table("rain_logs")
                .insert(
                    {
                        "device_id": device_id,
                        "rain_detected": rain_detected,
                        "rain_intensity": rain_intensity,
                        "rain_duration_minutes": rain_duration_minutes,
                        "timestamp": datetime.now().isoformat(),
                    }
                )
                .execute()
            )

            # Update current status
            update_data = {
                "current_rain_detected": rain_detected,
                "last_updated": datetime.now().isoformat(),
            }
            if rain_intensity is not None:
                update_data["current_rain_intensity"] = rain_intensity
            if rain_detected:
                update_data["rain_start_time"] = datetime.now().isoformat()

            self.client.table("rain_current_status").update(update_data).eq(
                "device_id", device_id
            ).execute()

            # Update device last_seen
            self.update_device_online_status(device_id, True)

            logger.info(
                f"✅ Logged rain detection: {device_id} - Rain: {rain_detected}, Intensity: {rain_intensity}"
            )
            return True

        except Exception as e:
            logger.error(f"❌ Lỗi log rain detection: {e}")
            return False

    # =====================================================
    # FIRE SENSOR OPERATIONS
    # =====================================================

    def log_fire_detection(
        self,
        device_id: str,
        fire_detected: bool,
        smoke_level: int,
        temperature: float,
        alert_level: str,
    ) -> bool:
        """
        Ghi log phát hiện lửa/khói và cập nhật current status
        """
        try:
            # Insert vào logs table
            result = (
                self.client.table("fire_logs")
                .insert(
                    {
                        "device_id": device_id,
                        "fire_detected": fire_detected,
                        "smoke_level": smoke_level,
                        "temperature": temperature,
                        "alert_level": alert_level,
                        "timestamp": datetime.now().isoformat(),
                    }
                )
                .execute()
            )

            # Update current status
            self.client.table("fire_current_status").update(
                {
                    "current_fire_detected": fire_detected,
                    "current_smoke_level": smoke_level,
                    "current_temperature": temperature,
                    "current_alert_level": alert_level,
                    "alarm_active": fire_detected
                    and alert_level in ["high", "critical"],
                    "last_updated": datetime.now().isoformat(),
                }
            ).eq("device_id", device_id).execute()

            # Update device last_seen
            self.update_device_online_status(device_id, True)

            logger.info(
                f"✅ Logged fire detection: {device_id} - Fire: {fire_detected}, Alert: {alert_level}"
            )
            return True

        except Exception as e:
            logger.error(f"❌ Lỗi log fire detection: {e}")
            return False

    # =====================================================
    # ANALYTICS & REPORTING
    # =====================================================

    def get_room_summary(self) -> List[Dict]:
        """Lấy tổng quan thiết bị theo phòng từ view"""
        try:
            result = self.client.table("room_summary").select("*").execute()
            return result.data
        except Exception as e:
            logger.error(f"❌ Lỗi get room summary: {e}")
            return []

    def get_recent_alerts(self, hours: int = 24) -> List[Dict]:
        """Lấy cảnh báo gần đây từ view"""
        try:
            result = self.client.table("recent_alerts").select("*").limit(50).execute()
            return result.data
        except Exception as e:
            logger.error(f"❌ Lỗi get recent alerts: {e}")
            return []

    def get_device_activities(self, hours: int = 2) -> List[Dict]:
        """Lấy hoạt động gần đây của thiết bị từ view"""
        try:
            result = (
                self.client.table("device_activities").select("*").limit(100).execute()
            )
            return result.data
        except Exception as e:
            logger.error(f"❌ Lỗi get device activities: {e}")
            return []

    def get_device_current_status(self, device_id: str) -> Dict:
        """Lấy trạng thái hiện tại của thiết bị từ dashboard overview"""
        try:
            result = (
                self.client.table("dashboard_overview")
                .select("*")
                .eq("device_id", device_id)
                .execute()
            )
            return result.data[0] if result.data else {}
        except Exception as e:
            logger.error(f"❌ Lỗi get device current status: {e}")
            return {}

    # =====================================================
    # UTILITY METHODS
    # =====================================================

    def is_connected(self) -> bool:
        """Kiểm tra kết nối database"""
        try:
            result = self.client.table("devices").select("device_id").limit(1).execute()
            return True
        except Exception as e:
            logger.error(f"❌ Database connection failed: {e}")
            return False

    def cleanup_old_logs(self, days: int = 30) -> bool:
        """Dọn dẹp logs cũ hơn X ngày"""
        try:
            cutoff = datetime.now() - timedelta(days=days)
            cutoff_iso = cutoff.isoformat()

            # Cleanup các bảng logs
            log_tables = [
                "environmental_logs",
                "light_logs",
                "switch_logs",
                "rfid_logs",
                "power_logs",
                "rain_logs",
                "fire_logs",
            ]

            total_deleted = 0
            for table in log_tables:
                try:
                    # Count before delete
                    before_count = (
                        self.client.table(table)
                        .select("id", count="exact")
                        .lt("timestamp", cutoff_iso)
                        .execute()
                    )

                    # Delete old records
                    result = (
                        self.client.table(table)
                        .delete()
                        .lt("timestamp", cutoff_iso)
                        .execute()
                    )

                    deleted_count = before_count.count if before_count.count else 0
                    total_deleted += deleted_count

                    if deleted_count > 0:
                        logger.info(
                            f"🗑️ Cleaned {deleted_count} old records from {table}"
                        )

                except Exception as e:
                    logger.error(f"❌ Error cleaning {table}: {e}")

            logger.info(f"✅ Cleanup completed: {total_deleted} total records deleted")
            return True

        except Exception as e:
            logger.error(f"❌ Lỗi cleanup old logs: {e}")
            return False


# Global instance
database_unified = SmartHomeDatabaseUnified()

# Test connection
if __name__ == "__main__":
    print("🔌 Testing database connection...")
    if database_unified.is_connected():
        print("✅ Database connection successful!")

        # Test getting devices
        devices = database_unified.get_all_devices()
        print(f"📱 Found {len(devices)} devices in database")

        # Test dashboard overview
        overview = database_unified.get_dashboard_overview()
        print(f"📊 Dashboard overview: {len(overview)} devices")

    else:
        print("❌ Database connection failed!")
