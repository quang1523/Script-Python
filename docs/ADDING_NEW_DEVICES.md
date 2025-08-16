# 📱 Hướng dẫn thêm thiết bị mới

Hướng dẫn từng bước để thêm device type mới vào Smart Home System.

## 🎯 Tổng quan quy trình

```
1. Define Device Type     →  2. Implement Logic    →  3. Add Control Interface
   (config JSON)             (smart_home_devices)     (cloud_controller)
         ↓                           ↓                         ↓
4. Update Database        →  5. Test Integration   →  6. Update UI (optional)
   (if needed)               (verify functionality)    (dashboard/web)
```

---

## 🚀 Bước 1: Define Device Type trong Config

### 📝 Edit `config/smart_home_config.json`

Thêm device type mới vào section `device_types`:

```json
{
  "device_types": {
    // ... existing devices ...
    
    "thermostat": {
      "commands": ["set_temp", "set_mode", "schedule", "reset"],
      "data_fields": ["current_temp", "target_temp", "mode", "humidity", "energy_usage"]
    },
    
    "smart_plug": {
      "commands": ["on", "off", "toggle", "timer"],
      "data_fields": ["state", "power_consumption", "voltage", "current"]
    },
    
    "motion_sensor": {
      "commands": ["calibrate", "set_sensitivity", "reset"],
      "data_fields": ["motion_detected", "last_motion", "battery_level", "sensitivity"]
    }
  }
}
```

### 🔧 Command Types phổ biến:
- **Control**: `on`, `off`, `toggle`, `set_value`
- **Configuration**: `calibrate`, `reset`, `set_mode`
- **Scheduling**: `timer`, `schedule`, `auto`
- **Advanced**: `update_firmware`, `factory_reset`

### 📊 Data Fields phổ biến:
- **Status**: `state`, `online`, `battery_level`
- **Sensor**: `temperature`, `humidity`, `motion_detected`
- **Consumption**: `power_consumption`, `energy_usage`
- **Timing**: `last_update`, `uptime`, `next_schedule`

---

## 🔧 Bước 2: Implement Device Logic

### 📝 Edit `src/smart_home_devices.py`

#### A. Thêm Device Initializer

Tìm method `_init_device_states()` và thêm:

```python
def _init_device_states(self):
    """Initialize device-specific states based on device type"""
    device_initializers = {
        "light": self._init_light,
        "sensor": self._init_sensor,
        "switch": self._init_switch,
        "camera": self._init_camera,
        "door": self._init_door,
        "alarm": self._init_alarm,
        # 🆕 Thêm device types mới
        "thermostat": self._init_thermostat,
        "smart_plug": self._init_smart_plug,
        "motion_sensor": self._init_motion_sensor
    }
    
    initializer = device_initializers.get(self.device_type)
    if initializer:
        initializer()
    else:
        print(f"⚠️  Unknown device type: {self.device_type}")
```

#### B. Implement Device Initializers

Thêm methods khởi tạo cho device mới:

```python
def _init_thermostat(self):
    """Initialize thermostat device"""
    self.status = {
        "mode": "auto",  # auto, heat, cool, off
        "target_temp": 22.0,
        "power": True,
        "schedule_enabled": False
    }
    self.data = {
        "current_temp": 20.0,
        "humidity": 45.0,
        "energy_usage": 0.0
    }

def _init_smart_plug(self):
    """Initialize smart plug device"""
    self.status = {
        "state": "off",
        "timer_enabled": False,
        "timer_remaining": 0
    }
    self.data = {
        "power_consumption": 0.0,
        "voltage": 220.0,
        "current": 0.0,
        "total_energy": 0.0
    }

def _init_motion_sensor(self):
    """Initialize motion sensor device"""
    self.status = {
        "armed": True,
        "sensitivity": "medium"  # low, medium, high
    }
    self.data = {
        "motion_detected": False,
        "last_motion": None,
        "battery_level": 85.0,
        "detection_count": 0
    }
```

#### C. Implement Command Handlers

Tìm method `_execute_command()` và thêm handlers:

```python
def _execute_command(self, command_type, params=None):
    """Execute command based on device type"""
    if params is None:
        params = {}
    
    # Existing command handlers...
    
    # 🆕 Thermostat Commands
    elif self.device_type == "thermostat":
        if command_type == "set_temp":
            temp = params.get("temperature", 22.0)
            self.status["target_temp"] = max(16.0, min(30.0, temp))
            self.data["energy_usage"] = abs(self.data["current_temp"] - temp) * 0.1
            
        elif command_type == "set_mode":
            mode = params.get("mode", "auto")
            if mode in ["auto", "heat", "cool", "off"]:
                self.status["mode"] = mode
                self.status["power"] = (mode != "off")
                
        elif command_type == "schedule":
            self.status["schedule_enabled"] = params.get("enabled", True)
            
        elif command_type == "reset":
            self._init_thermostat()
    
    # 🆕 Smart Plug Commands
    elif self.device_type == "smart_plug":
        if command_type in ["on", "off"]:
            self.status["state"] = command_type
            self.data["power_consumption"] = 15.5 if command_type == "on" else 0.0
            self.data["current"] = 0.07 if command_type == "on" else 0.0
            
        elif command_type == "toggle":
            new_state = "off" if self.status["state"] == "on" else "on"
            self._execute_command(new_state)
            
        elif command_type == "timer":
            minutes = params.get("minutes", 60)
            self.status["timer_enabled"] = True
            self.status["timer_remaining"] = minutes
    
    # 🆕 Motion Sensor Commands
    elif self.device_type == "motion_sensor":
        if command_type == "calibrate":
            self.status["sensitivity"] = params.get("sensitivity", "medium")
            
        elif command_type == "set_sensitivity":
            sensitivity = params.get("level", "medium")
            if sensitivity in ["low", "medium", "high"]:
                self.status["sensitivity"] = sensitivity
                
        elif command_type == "reset":
            self._init_motion_sensor()
```

#### D. Update Data Simulation

Tìm method `_simulate_data()` và thêm:

```python
def _simulate_data(self):
    """Simulate realistic data based on device type and room"""
    
    # Existing simulation logic...
    
    # 🆕 Thermostat Simulation
    elif self.device_type == "thermostat":
        if self.status["power"] and self.status["mode"] != "off":
            target = self.status["target_temp"]
            current = self.data["current_temp"]
            
            # Simulate temperature adjustment
            if abs(target - current) > 0.5:
                adjustment = 0.1 if target > current else -0.1
                self.data["current_temp"] = round(current + adjustment, 1)
            
            # Simulate energy usage
            if abs(target - current) > 1.0:
                self.data["energy_usage"] = round(random.uniform(0.5, 2.0), 2)
            else:
                self.data["energy_usage"] = round(random.uniform(0.1, 0.3), 2)
    
    # 🆕 Smart Plug Simulation
    elif self.device_type == "smart_plug":
        if self.status["state"] == "on":
            # Simulate power consumption fluctuation
            base_power = 15.5
            self.data["power_consumption"] = round(base_power + random.uniform(-2, 3), 1)
            self.data["current"] = round(self.data["power_consumption"] / 220, 3)
            self.data["total_energy"] += self.data["power_consumption"] / 3600  # Wh
        
        # Timer countdown
        if self.status["timer_enabled"] and self.status["timer_remaining"] > 0:
            self.status["timer_remaining"] -= 1
            if self.status["timer_remaining"] <= 0:
                self._execute_command("off")
                self.status["timer_enabled"] = False
    
    # 🆕 Motion Sensor Simulation
    elif self.device_type == "motion_sensor":
        if self.status["armed"]:
            # Simulate motion detection
            detection_probability = {
                "living_room": 0.15,
                "bedroom": 0.05,
                "kitchen": 0.12,
                "bathroom": 0.08,
                "garden": 0.20
            }
            
            prob = detection_probability.get(self.room, 0.10)
            if self.status["sensitivity"] == "high":
                prob *= 1.5
            elif self.status["sensitivity"] == "low":
                prob *= 0.5
            
            if random.random() < prob:
                self.data["motion_detected"] = True
                self.data["last_motion"] = datetime.now().isoformat()
                self.data["detection_count"] += 1
            else:
                self.data["motion_detected"] = False
        
        # Battery drain simulation
        self.data["battery_level"] = max(0, self.data["battery_level"] - 0.001)
```

---

## 🎮 Bước 3: Add Control Interface

### 📝 Edit `src/cloud_controller.py`

#### A. Update Device Capabilities

Tìm method `get_device_capabilities()` và thêm:

```python
def get_device_capabilities(self, device_type):
    """Get available commands for device type"""
    capabilities = {
        # ... existing capabilities ...
        
        "thermostat": {
            "commands": ["set_temp", "set_mode", "schedule", "reset"],
            "modes": ["auto", "heat", "cool", "off"],
            "temp_range": {"min": 16, "max": 30}
        },
        
        "smart_plug": {
            "commands": ["on", "off", "toggle", "timer"],
            "timer_range": {"min": 1, "max": 1440}  # 1 minute to 24 hours
        },
        
        "motion_sensor": {
            "commands": ["calibrate", "set_sensitivity", "reset"],
            "sensitivity_levels": ["low", "medium", "high"]
        }
    }
    
    return capabilities.get(device_type, {"commands": []})
```

#### B. Add Interactive Examples

Tìm method `show_examples()` và thêm:

```python
def show_examples(self):
    """Show example commands"""
    examples = [
        # ... existing examples ...
        
        # 🆕 Thermostat Examples
        "\n🌡️ Thermostat Control:",
        "control thermostat living_main set_temp {\"temperature\": 24}",
        "control thermostat bedroom_main set_mode {\"mode\": \"heat\"}",
        "control thermostat kitchen_main schedule {\"enabled\": true}",
        
        # 🆕 Smart Plug Examples  
        "\n🔌 Smart Plug Control:",
        "control smart_plug living_tv on",
        "control smart_plug bedroom_fan timer {\"minutes\": 120}",
        "control smart_plug kitchen_coffee toggle",
        
        # 🆕 Motion Sensor Examples
        "\n🚶 Motion Sensor Control:",
        "control motion_sensor living_security set_sensitivity {\"level\": \"high\"}",
        "control motion_sensor garden_motion calibrate",
        "control motion_sensor bathroom_motion reset"
    ]
    
    for example in examples:
        print(example)
```

---

## 🗄️ Bước 4: Add Devices vào Simulator

### 📝 Edit `src/smart_home_devices.py`

Tìm method `_get_device_configurations()` và thêm device instances:

```python
def _get_device_configurations(self):
    """Get device configuration list"""
    return [
        # ... existing devices ...
        
        # 🆕 Thermostats
        ("thermostat", "living_main", "living_room"),
        ("thermostat", "bedroom_main", "bedroom"), 
        ("thermostat", "office_main", "office"),
        
        # 🆕 Smart Plugs
        ("smart_plug", "living_tv", "living_room"),
        ("smart_plug", "bedroom_fan", "bedroom"),
        ("smart_plug", "kitchen_coffee", "kitchen"),
        ("smart_plug", "office_computer", "office"),
        
        # 🆕 Motion Sensors
        ("motion_sensor", "living_security", "living_room"),
        ("motion_sensor", "garden_motion", "garden"),
        ("motion_sensor", "garage_motion", "garage")
    ]
```

---

## 🧪 Bước 5: Test Integration

### A. Basic Testing

```bash
# 1. Test device creation
python src/smart_home_devices.py

# 2. Test control commands
python src/cloud_controller.py
# Choose option 1 (Interactive mode)
```

### B. Interactive Testing Commands

```bash
# Test thermostat
controller> list
controller> control thermostat living_main set_temp {"temperature": 25}
controller> control thermostat living_main set_mode {"mode": "heat"}

# Test smart plug  
controller> control smart_plug living_tv on
controller> control smart_plug living_tv timer {"minutes": 30}

# Test motion sensor
controller> control motion_sensor living_security set_sensitivity {"level": "high"}
```

### C. Verify Data Flow

```bash
# Monitor real-time data
python src/smart_home_dashboard.py
# Open http://localhost:5000
# Check if new devices appear and data updates
```

---

## 🎨 Bước 6: Update Web UI (Optional)

### A. Add Device Icons

Edit `web/static/css/dashboard.css`:

```css
/* 🆕 Device Icons */
.device-icon.thermostat::before { content: "🌡️"; }
.device-icon.smart_plug::before { content: "🔌"; }  
.device-icon.motion_sensor::before { content: "🚶"; }
```

### B. Add Device Controls

Edit `web/static/js/dashboard.js` method `generateDeviceControls()`:

```javascript
// 🆕 Thermostat Controls
if (device.type === 'thermostat') {
    controls = `
        <div class="control-group">
            <label>Target Temperature: ${device.status?.target_temp || 22}°C</label>
            <input type="range" min="16" max="30" value="${device.status?.target_temp || 22}" 
                   onchange="sendDeviceCommand('${device.mac_address}', 'set_temp', {temperature: this.value})">
        </div>
        <div class="control-group">
            <label>Mode:</label>
            <select onchange="sendDeviceCommand('${device.mac_address}', 'set_mode', {mode: this.value})">
                <option value="auto" ${device.status?.mode === 'auto' ? 'selected' : ''}>Auto</option>
                <option value="heat" ${device.status?.mode === 'heat' ? 'selected' : ''}>Heat</option>
                <option value="cool" ${device.status?.mode === 'cool' ? 'selected' : ''}>Cool</option>
                <option value="off" ${device.status?.mode === 'off' ? 'selected' : ''}>Off</option>
            </select>
        </div>
    `;
}

// 🆕 Smart Plug Controls
else if (device.type === 'smart_plug') {
    controls = `
        <div class="control-group">
            <button onclick="sendDeviceCommand('${device.mac_address}', 'toggle')" 
                    class="btn ${device.status?.state === 'on' ? 'btn-danger' : 'btn-success'}">
                ${device.status?.state === 'on' ? 'Turn OFF' : 'Turn ON'}
            </button>
        </div>
        <div class="control-group">
            <label>Timer (minutes):</label>
            <input type="number" min="1" max="1440" value="60" id="timer_${device.mac_address}">
            <button onclick="sendDeviceCommand('${device.mac_address}', 'timer', 
                           {minutes: parseInt(document.getElementById('timer_${device.mac_address}').value)})">
                Set Timer
            </button>
        </div>
    `;
}
```

---

## 📋 Checklist hoàn thành

- [ ] ✅ **Config**: Thêm device type vào `config/smart_home_config.json`
- [ ] ✅ **Logic**: Implement initializer và command handler trong `src/smart_home_devices.py`
- [ ] ✅ **Control**: Add capabilities và examples trong `src/cloud_controller.py`  
- [ ] ✅ **Instance**: Thêm device instances vào device configurations
- [ ] ✅ **Test**: Verify devices xuất hiện và commands hoạt động
- [ ] 🔄 **UI**: Add icons và controls (optional)
- [ ] 📊 **Database**: Extend schema nếu cần (optional)

---

## 🎯 Tips và Best Practices

### 💡 Naming Conventions
- **Device Types**: `snake_case` (vd: `smart_plug`, `motion_sensor`)
- **Commands**: Descriptive verbs (`set_temp`, `toggle`, `calibrate`)
- **Status Fields**: Current state (`mode`, `state`, `armed`)
- **Data Fields**: Measured values (`current_temp`, `power_consumption`)

### 🔧 Command Design
- **Keep simple**: Mỗi command làm 1 việc cụ thể
- **Validate input**: Check parameters trước khi execute
- **Provide feedback**: Update status/data sau command
- **Handle errors**: Graceful fallback cho invalid commands

### 📊 Data Simulation
- **Realistic ranges**: Data phải hợp lý cho device type
- **Room context**: Sensor data khác nhau theo room
- **Time dependency**: Some data thay đổi theo time
- **Battery simulation**: Cho wireless devices

### 🧪 Testing Strategy
1. **Unit test**: Test individual commands
2. **Integration**: Test với MQTT và dashboard
3. **Load test**: Multiple devices cùng lúc
4. **Edge cases**: Invalid commands, extreme values

---

## 🚀 Advanced Features

### 🔄 Automation Rules
```python
# Example: Auto turn off smart plug when power < threshold
if device.type == "smart_plug" and device.data["power_consumption"] < 0.5:
    device._execute_command("off")
```

### 📱 Push Notifications
```python
# Example: Alert when motion detected
if device.type == "motion_sensor" and device.data["motion_detected"]:
    self.send_notification(f"Motion detected in {device.room}")
```

### 📊 Data Analytics  
```python
# Example: Energy usage tracking
if device.type in ["smart_plug", "thermostat"]:
    self.log_energy_usage(device.mac_address, device.data["energy_usage"])
```

---

**🎉 Chúc mừng! Bạn đã biết cách thêm device mới vào Smart Home System!**

*Để biết thêm chi tiết, xem các file example trong `/src/` và test với `python src/cloud_controller.py`* 