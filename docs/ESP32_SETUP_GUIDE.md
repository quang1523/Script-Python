# 🚀 Hướng dẫn ESP32 đẩy dữ liệu lên Database

## 📋 Tổng quan

Hệ thống cho phép ESP32 gửi dữ liệu cảm biến lên Supabase database thông qua MQTT broker (HiveMQ Cloud).

### 🔄 Luồng dữ liệu
```
ESP32 → WiFi → HiveMQ Cloud → Python Bridge → Supabase Database
```

## 🛠️ Chuẩn bị phần cứng

### ESP32 & Cảm biến cần thiết:
- **ESP32** (bất kỳ board nào)
- **DHT22** - Cảm biến nhiệt độ & độ ẩm (pin 4)
- **LDR** - Cảm biến ánh sáng (pin A0) 
- **PIR** - Cảm biến chuyển động (pin 2)
- **Breadboard** và dây jumper

### 🔌 Sơ đồ kết nối:
```
ESP32          DHT22
-----          -----
3.3V    -----> VCC
GND     -----> GND  
GPIO4   -----> DATA

ESP32          LDR + 10kΩ Resistor
-----          ------------------
3.3V    -----> LDR ---- A0
GND     -----> 10kΩ ---- A0

ESP32          PIR
-----          ---
5V      -----> VCC
GND     -----> GND
GPIO2   -----> OUT
```

## 💻 Chuẩn bị phần mềm

### 1. Arduino IDE Setup
```bash
# Cài đặt ESP32 board trong Arduino IDE:
# File > Preferences > Additional Board Manager URLs:
https://dl.espressif.com/dl/package_esp32_index.json

# Tools > Board > ESP32 Arduino > ESP32 Dev Module
```

### 2. Thư viện cần thiết:
```arduino
// Cài đặt qua Library Manager:
- WiFi (built-in)
- PubSubClient by Nick O'Leary
- ArduinoJson by Benoit Blanchon  
- DHT sensor library by Adafruit
```

### 3. Cấu hình WiFi & MQTT trong code:
```cpp
// Trong file esp32_sensor_client.ino
const char* ssid = "TEN_WIFI_CUA_BAN";
const char* password = "MAT_KHAU_WIFI";

// MQTT đã được cấu hình sẵn với HiveMQ Cloud của bạn
```

## 🗄️ Cấu hình Database

### Supabase Tables (đã có sẵn):
- `devices` - Thông tin thiết bị  
- `sensor_data` - Dữ liệu cảm biến
- `device_status` - Trạng thái thiết bị

### Device Registration:
ESP32 sẽ tự động đăng ký vào database khi kết nối lần đầu với:
- **MAC Address** làm primary key
- **Device Type**: "sensor" 
- **Room ID**: "living_room" (có thể thay đổi)

## 🚀 Triển khai

### Bước 1: Upload code lên ESP32
1. Mở file `esp32_sensor_client.ino` trong Arduino IDE
2. Sửa WiFi credentials:
   ```cpp
   const char* ssid = "WiFi_Name_Cua_Ban";
   const char* password = "WiFi_Password_Cua_Ban";
   ```
3. Chọn board ESP32 và COM port
4. Upload code

### Bước 2: Chạy Python Bridge
```bash
# Từ thư mục project:
cd Script-Python
python src/mqtt_to_database_bridge.py
```

### Bước 3: Kiểm tra kết nối
1. Mở Serial Monitor (115200 baud) để xem ESP32 logs
2. Kiểm tra Python bridge logs
3. Vào Supabase dashboard để xem dữ liệu

## 📊 Dữ liệu được gửi

### Sensor Data (mỗi 30 giây):
```json
{
  "data": {
    "temperature": 25.5,
    "humidity": 65.0, 
    "light": 75.2,
    "motion": false
  },
  "mac_address": "AA:BB:CC:DD:EE:FF",
  "device_type": "sensor",
  "room_id": "living_room",
  "timestamp": "1234567890"
}
```

### Device Status (mỗi 60 giây):
```json
{
  "status": {
    "online": true,
    "wifi_signal": -45,
    "free_memory": 180000,
    "uptime": 3600,
    "ip_address": "192.168.1.100"
  },
  "mac_address": "AA:BB:CC:DD:EE:FF"
}
```

## 🔧 Troubleshooting

### ESP32 không kết nối WiFi:
- Kiểm tra tên WiFi và mật khẩu
- Đảm bảo WiFi là 2.4GHz (không phải 5GHz)
- Reset ESP32 và thử lại

### Không kết nối được MQTT:
- Kiểm tra internet connection
- Verify MQTT credentials (đã được set sẵn)
- Kiểm tra firewall

### Không thấy dữ liệu trong database:
- Đảm bảo Python bridge đang chạy
- Kiểm tra Supabase connection trong config
- Xem logs để debug

### Sensor đọc NaN:
- Kiểm tra kết nối DHT22
- Thêm delay giữa các lần đọc
- Thay cảm biến nếu cần

## 📈 Mở rộng

### Thêm cảm biến mới:
1. Kết nối phần cứng
2. Đọc giá trị trong `sendSensorData()`
3. Thêm vào JSON data
4. Update `get_sensor_unit()` trong Python bridge

### Thêm device type mới:
1. Thay đổi `DEVICE_TYPE` trong ESP32 code
2. Update topics và commands accordingly
3. Cấu hình trong `smart_home_config.json`

### Remote commands:
ESP32 đã subscribe to command topic và có thể nhận:
- `calibrate` - Hiệu chỉnh cảm biến
- `reset` - Khởi động lại
- `get_status` - Gửi status ngay lập tức

## 🎯 Tips & Best Practices

1. **Power Management**: Sử dụng deep sleep để tiết kiệm pin
2. **Error Handling**: Luôn check sensor errors  
3. **Data Validation**: Validate dữ liệu trước khi gửi
4. **Network Resilience**: Auto-reconnect WiFi và MQTT
5. **Security**: Sử dụng SSL/TLS cho MQTT connection

## 📱 Monitoring Dashboard

Sau khi ESP32 gửi dữ liệu, bạn có thể:
1. Chạy dashboard: `python src/start_dashboard.py`
2. Truy cập: `http://localhost:5000`
3. Xem real-time data từ ESP32

---

**🎉 Chúc mừng! ESP32 của bạn đã có thể đẩy dữ liệu lên database!** 