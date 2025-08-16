# 🧪 Hướng dẫn Test hệ thống ESP32 Smart Home

## 📋 Tổng quan các bước test

Chúng ta sẽ test từng thành phần một cách có hệ thống:

1. **Test Database** - Kiểm tra Supabase có hoạt động không
2. **Test MQTT** - Kiểm tra kết nối MQTT broker 
3. **Test ESP32 Simulation** - Giả lập ESP32 gửi dữ liệu
4. **Test Real ESP32** - Test với ESP32 thật

---

## 🗄️ Bước 1: Test Database (Supabase)

### Test cơ bản:
```bash
# Chạy từ thư mục Script-Python
python test_esp32_connection.py
```

**Điều gì sẽ xảy ra:**
- Script sẽ kiểm tra kết nối Supabase
- Tạo một device test với MAC "AA:BB:CC:DD:EE:99"
- Lưu dữ liệu cảm biến mẫu (nhiệt độ, độ ẩm, ánh sáng)
- Lưu trạng thái device (online, WiFi signal, memory)
- Xóa dữ liệu test sau khi hoàn thành

### Kết quả mong đợi:
```
✅ Database connection: OK
📱 Found X devices in database
✅ ESP32 device registered: AA:BB:CC:DD:EE:99
✅ Saved temperature: 25.5°C
✅ Saved humidity: 65.0%
✅ All tests passed! ESP32 setup is ready!
```

### Nếu có lỗi:
- **"Database connection: FAILED"** → Kiểm tra file `.env` có đúng Supabase URL/Key không
- **"Configuration error"** → Chạy: `python -c "from config.config import config; config.print_config()"`

---

## 📡 Bước 2: Test MQTT Connection

### Test manual MQTT:
```bash
# Terminal 1: Chạy MQTT Bridge
python src/mqtt_to_database_bridge.py

# Terminal 2: Test gửi message
python -c "
import paho.mqtt.client as mqtt
import json
import ssl

# Setup client
client = mqtt.Client(client_id='test_client')
context = ssl.create_default_context()
context.check_hostname = False
context.verify_mode = ssl.CERT_NONE
client.tls_set_context(context)
client.username_pw_set('ESP32', '123456aB')

# Connect
client.connect('5719ead78bbf4c12a926f2dfe8dcc0c3.s1.eu.hivemq.cloud', 8883, 60)

# Send test data
test_data = {
    'data': {'temperature': 25.0, 'humidity': 60.0},
    'mac_address': 'FF:FF:FF:FF:FF:FF',
    'device_type': 'sensor',
    'room_id': 'test_room'
}

client.publish('smarthome/home_001/data/sensor/test_device', json.dumps(test_data))
print('Test message sent!')
"
```

### Kết quả mong đợi:
- Terminal 1 sẽ hiện: `📊 Processing sensor data from sensor/test_device`
- Database sẽ có dữ liệu mới

---

## 🤖 Bước 3: Simulation Test (Không cần ESP32 thật)

### Chạy simulation script:
```bash
python -c "
import sys
sys.path.append('.')
from test_esp32_connection import test_esp32_simulation
test_esp32_simulation()
"
```

**Script này sẽ:**
1. Giả lập ESP32 gửi JSON data
2. Xử lý data như MQTT bridge thật
3. Lưu vào database
4. Verify dữ liệu đã được lưu

### Xem kết quả trong dashboard:
```bash
# Chạy dashboard
python src/start_dashboard.py

# Mở browser: http://localhost:5000
# Bạn sẽ thấy dữ liệu test device
```

---

## 📱 Bước 4: Test với ESP32 thật

### 4.1. Chuẩn bị ESP32:

**Hardware cần thiết:**
- ESP32 board
- DHT22 sensor (nhiệt độ + độ ẩm)
- LDR + resistor 10kΩ (ánh sáng)
- PIR sensor (chuyển động) - optional

**Wiring:**
```
ESP32    →    DHT22
-----         -----
3.3V     →    VCC
GND      →    GND
GPIO4    →    DATA

ESP32    →    LDR + 10kΩ
-----         -----------
3.3V     →    LDR một đầu
GND      →    Resistor một đầu
A0       →    LDR + Resistor nối nhau
```

### 4.2. Upload Code:

1. **Mở Arduino IDE**
2. **Install ESP32 board:**
   - File → Preferences → Additional Board Manager URLs
   - Thêm: `https://dl.espressif.com/dl/package_esp32_index.json`
   - Tools → Board → Boards Manager → Search "ESP32" → Install

3. **Install Libraries:**
   - Sketch → Include Library → Manage Libraries
   - Install: `PubSubClient`, `ArduinoJson`, `DHT sensor library`

4. **Mở file `esp32_sensor_client.ino`**

5. **Sửa WiFi credentials:**
   ```cpp
   const char* ssid = "TEN_WIFI_CUA_BAN";
   const char* password = "MAT_KHAU_WIFI_CUA_BAN";
   ```

6. **Upload:**
   - Tools → Board → ESP32 Dev Module
   - Tools → Port → Chọn COM port của ESP32
   - Click Upload

### 4.3. Test ESP32 Real-time:

**Terminal 1: Start MQTT Bridge**
```bash
python src/mqtt_to_database_bridge.py
```

**Terminal 2: Start Dashboard**
```bash
python src/start_dashboard.py
```

**Terminal 3: Monitor ESP32**
- Mở Serial Monitor trong Arduino IDE (115200 baud)

### 4.4. Kết quả mong đợi:

**ESP32 Serial Monitor:**
```
🔧 Device MAC: AA:BB:CC:DD:EE:01
📶 Connecting to WiFi: YOUR_WIFI_NAME....
✅ WiFi Connected!
📡 IP Address: 192.168.1.100
🌐 Connecting to MQTT broker... Connected!
📡 Subscribed to: smarthome/home_001/commands/sensor/living_room_01
📱 Device registered!
📊 Reading sensors...
✅ Sensor data sent successfully!
🌡️ Temperature: 25.5°C
💧 Humidity: 65.0%
💡 Light: 75.2%
🚶 Motion: No
```

**MQTT Bridge Console:**
```
📊 Processing sensor data from sensor/living_room_01 (AA:BB:CC:DD:EE:01)
💾 Saved temperature: 25.5°C for AA:BB:CC:DD:EE:01
💾 Saved humidity: 65.0% for AA:BB:CC:DD:EE:01
💾 Saved light: 75.2% for AA:BB:CC:DD:EE:01
📱 Registered new device: ESP32 Sensor living_room_01
```

**Dashboard (http://localhost:5000):**
- Device sẽ xuất hiện trong danh sách
- Real-time data charts
- Device status: Online

---

## 🔧 Troubleshooting thường gặp

### ESP32 không kết nối WiFi:
```
❌ Lỗi: Connecting to WiFi: ........(không bao giờ kết nối)

✅ Giải pháp:
- Kiểm tra tên WiFi và password
- Đảm bảo WiFi là 2.4GHz (không phải 5GHz)  
- Thử reset ESP32 (nút EN)
- Kiểm tra signal WiFi đủ mạnh
```

### MQTT không kết nối:
```
❌ Lỗi: Connecting to MQTT broker... Failed, rc=5

✅ Giải pháp:
- Kiểm tra internet connection
- Verify MQTT credentials (username/password)
- Kiểm tra firewall blocking port 8883
- Thử restart ESP32
```

### Sensor đọc NaN:
```
❌ Lỗi: Failed to read DHT sensor!

✅ Giải pháp:
- Kiểm tra wiring DHT22
- Đảm bảo power supply đủ (3.3V)
- Thử thay DHT22 khác
- Thêm delay 2 giây giữa các lần đọc
```

### Database không nhận dữ liệu:
```
❌ Lỗi: ESP32 gửi OK nhưng database không có data

✅ Giải pháp:
- Kiểm tra MQTT Bridge có chạy không
- Xem logs của bridge có error không
- Verify Supabase credentials
- Check network connectivity
```

---

## 🎯 Quick Test Commands

### Test nhanh toàn bộ hệ thống:
```bash
# 1. Test database + config
python test_esp32_connection.py

# 2. Start full system
python start_esp32_system.py

# 3. Trong Arduino IDE: Upload code và monitor Serial
```

### Test từng component riêng:
```bash
# Test database only
python -c "from database.supabase_manager_simple import supabase_manager_simple; print('DB OK' if supabase_manager_simple.is_connected() else 'DB FAIL')"

# Test MQTT config
python -c "from config.config import config; config.print_config()"

# Test bridge manually  
python src/mqtt_to_database_bridge.py
```

---

## 📊 Monitoring Dashboard

Sau khi mọi thứ hoạt động, bạn có thể monitor qua:

**Web Dashboard:**
- URL: http://localhost:5000
- Real-time sensor data
- Device status
- Historical charts

**Database Dashboard:**
- Supabase URL từ config của bạn
- Tables: devices, sensor_data, device_status

**MQTT Monitor:** 
- Sử dụng MQTT Explorer app
- Connect to HiveMQ broker với credentials của bạn
- Monitor topics: `smarthome/home_001/+/+/+`

---

## ✅ Checklist cuối cùng

Trước khi ESP32 thật:
- [ ] `python test_esp32_connection.py` → All tests passed
- [ ] MQTT bridge chạy không lỗi
- [ ] Dashboard hiển thị OK
- [ ] ESP32 code đã sửa WiFi credentials
- [ ] Hardware wiring đúng
- [ ] Arduino libraries đã install

**Thành công khi:**
- ESP32 Serial Monitor hiện "Sensor data sent successfully"
- MQTT bridge hiện "Saved temperature/humidity/light"  
- Dashboard hiện device mới và real-time data
- Supabase database có records mới

**🎉 Chúc mừng! Hệ thống ESP32 Smart Home hoạt động hoàn hảo!** 