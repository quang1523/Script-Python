# 🔧 Smart Home Troubleshooting Guide

## 🚨 Processes Keep Crashing

Nếu bạn thấy messages như:
```
⚠️  Device Simulator has stopped
⚠️  Smart Home Bridge đã được loại bỏ  
⚠️  Cloud Controller has stopped
```

Đây là dấu hiệu các process bị crash liên tục. Hãy làm theo steps sau:

## 📋 Bước 1: Chạy Diagnostic Tool

```bash
python debug_smart_home.py
```

Script này sẽ:
- ✅ Kiểm tra Python version và dependencies
- ✅ Verify tất cả files cần thiết
- ✅ Test MQTT connections
- ✅ Check Mosquitto broker
- ✅ Kiểm tra syntax errors
- ✅ Tạo `safe_start.py` script

## 🔍 Bước 2: Kiểm tra Common Issues

### Issue 1: Mosquitto Broker không chạy
**Symptoms**: `Local MQTT broker not running on port 1883`

**Solutions**:
```bash
# Windows
choco install mosquitto
mosquitto -v

# Ubuntu/Linux  
sudo apt-get install mosquitto mosquitto-clients
sudo systemctl start mosquitto

# macOS
brew install mosquitto
mosquitto -v

# Docker (if other methods fail)
docker run -d -p 1883:1883 eclipse-mosquitto
```

**Verify**: 
```bash
# Check if port 1883 is listening
netstat -an | grep 1883

# Test connection
telnet localhost 1883
```

### Issue 2: paho-mqtt chưa được cài hoặc version conflict
**Symptoms**: 
- `ImportError: No module named 'paho'`
- `ValueError: Unsupported callback API version: version 2.0 added a callback_api_version`

**Solutions**:
```bash
# Install paho-mqtt nếu chưa có
pip install paho-mqtt

# Hoặc update nếu có version cũ
pip install --upgrade paho-mqtt
```

**Note**: Scripts đã được updated để support **paho-mqtt 2.0+** API. Nếu vẫn gặp issue với old version, có thể downgrade:
```bash
pip install paho-mqtt==1.6.1
```

**Quick Test**:
```bash
python quick_test.py
```

### Issue 3: Network/Firewall Issues
**Symptoms**: `Cannot reach HiveMQ broker`

**Solutions**:
- Kiểm tra internet connection
- Test connectivity:
```bash
ping 8.8.8.8
nslookup 5719ead78bbf4c12a926f2dfe8dcc0c3.s1.eu.hivemq.cloud
```
- Check Windows Defender/firewall settings
- Kiểm tra corporate proxy/VPN

### Issue 4: Config File Problems
**Symptoms**: `Invalid JSON in config file`

**Solution**:
- Verify JSON syntax tại [jsonlint.com](https://jsonlint.com)
- Hoặc recreate config file:

```bash
python -c "
import json
config = {
    'cloud': {
        'broker': '5719ead78bbf4c12a926f2dfe8dcc0c3.s1.eu.hivemq.cloud',
        'port': 8883,
        'username': 'ESP32', 
        'password': '123456aB'
    },
    'local': {
        'broker': 'localhost',
        'port': 1883,
        'username': None,
        'password': None
    },
    'home': {
        'id': 'home_001',
        'name': 'My Smart Home'
    }
}
with open('config/smart_home_config.json', 'w') as f:
    json.dump(config, f, indent=2)
print('Config recreated')
"
```

## 🛡️ Bước 3: Safe Start

Sau khi fix issues, sử dụng safe start script:

```bash
python safe_start.py
```

Script này có better error handling và sẽ show actual error messages.

## 🔍 Bước 4: Manual Testing

Nếu vẫn có issues, test từng component riêng:

### Test 1: Local MQTT Broker
```bash
# Terminal 1: Start mosquitto
mosquitto -v

# Terminal 2: Subscribe test
mosquitto_sub -h localhost -t test/topic

# Terminal 3: Publish test  
mosquitto_pub -h localhost -t test/topic -m "Hello World"
```

### Test 2: HiveMQ Connection
```bash
mosquitto_sub -h 5719ead78bbf4c12a926f2dfe8dcc0c3.s1.eu.hivemq.cloud -p 8883 -u ESP32 -P 123456aB --capath /etc/ssl/certs -t test/topic
```

### Test 3: Individual Scripts
```bash
# Test device simulator only
python smart_home_devices.py

# Bridge đã được loại bỏ - Dashboard kết nối trực tiếp đến MQTT
# Không cần test bridge nữa

# Check for error messages
```

## 🐛 Debug với Detailed Logs

Nếu cần xem detailed error messages:

```bash
# Run với verbose output
python smart_home_devices.py 2>&1 | tee device_log.txt
# Bridge đã được loại bỏ - sử dụng dashboard log thay thế
python smart_home_dashboard.py 2>&1 | tee dashboard_log.txt
```

## 📱 Platform-Specific Issues

### Windows Issues
- **Port blocking**: Windows Defender có thể block ports
  - Solution: Add exception cho Python và Mosquitto
- **Path issues**: Mosquitto có thể không trong PATH
  - Solution: Use full path hoặc reinstall

### Linux/WSL Issues  
- **Permission denied**: Mosquitto cần sudo để bind port 1883
  - Solution: `sudo mosquitto -v` hoặc run trên port khác
- **Service conflicts**: systemd mosquitto service đang chạy
  - Solution: `sudo systemctl stop mosquitto`

### macOS Issues
- **Homebrew permissions**: Mosquitto installed với wrong permissions
  - Solution: `brew uninstall mosquitto && brew install mosquitto`

## 🔧 Advanced Debugging

### Enable Debug Logging
Edit scripts để add debug logging:

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Check Process Details
```bash
# Windows
tasklist | findstr python
tasklist | findstr mosquitto

# Linux/macOS  
ps aux | grep python
ps aux | grep mosquitto

# Check port usage
netstat -tulpn | grep :1883
```

### Memory/CPU Issues
```bash
# Check if system has enough resources
# Windows: Task Manager
# Linux: htop hoặc top
# macOS: Activity Monitor
```

## 📞 Still Having Issues?

Nếu vẫn không work sau khi thử tất cả steps trên:

1. **Collect Debug Info**:
   ```bash
   python debug_smart_home.py > debug_output.txt 2>&1
   ```

2. **Try Minimal Setup**:
   - Chỉ chạy `smart_home_devices.py` trước
   - Verify nó connect được local broker
   - Dashboard kết nối trực tiếp đến MQTT

3. **Alternative: Docker Setup**:
   ```bash
   # Run complete MQTT setup in Docker
   docker run -d -p 1883:1883 -p 9001:9001 eclipse-mosquitto
   ```

4. **Check System Requirements**:
   - Python 3.6+
   - 100MB free RAM
   - Network access
   - No conflicting MQTT brokers

## 🎯 Quick Fixes Summary

| Problem | Quick Fix |
|---------|-----------|
| Processes crash immediately | `python debug_smart_home.py` |
| paho-mqtt API version error | `python quick_test.py` (already fixed) |
| Local MQTT errors | `mosquitto -v` |  
| Import errors | `pip install paho-mqtt` |
| Config errors | Recreate JSON file |
| Network errors | Check firewall/proxy |
| Permission errors | Run as admin/sudo |

Nhớ luôn chạy diagnostic script trước để identify root cause! 🔍 