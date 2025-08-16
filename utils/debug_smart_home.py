#!/usr/bin/env python3
"""
Smart Home System Debugger
Comprehensive system diagnostics for smart home MQTT setup
"""

import subprocess
import sys
import os
import time
import json
import socket
import platform

class SmartHomeDebugger:
    def __init__(self):
        self.issues = []
        self.warnings = []
        
    def log_issue(self, issue):
        """Log a critical issue"""
        self.issues.append(issue)
        print(f"❌ {issue}")
    
    def log_warning(self, warning):
        """Log a warning"""
        self.warnings.append(warning)
        print(f"⚠️  {warning}")
    
    def log_success(self, message):
        """Log a success"""
        print(f"✅ {message}")
    
    def check_python_version(self):
        """Check Python version"""
        print("\n🐍 Checking Python version...")
        version = sys.version_info
        if version.major >= 3 and version.minor >= 6:
            self.log_success(f"Python {version.major}.{version.minor}.{version.micro}")
        else:
            self.log_issue(f"Python version {version.major}.{version.minor} is too old. Need Python 3.6+")
    
    def check_dependencies(self):
        """Check required Python packages"""
        print("\n📦 Checking Python dependencies...")
        
        required_packages = [
            ('paho-mqtt', 'paho.mqtt.client'),
            ('json', 'json'),
            ('ssl', 'ssl'),
            ('threading', 'threading'),
            ('subprocess', 'subprocess')
        ]
        
        for package_name, import_name in required_packages:
            try:
                __import__(import_name)
                self.log_success(f"{package_name} available")
            except ImportError:
                self.log_issue(f"{package_name} not found. Install with: pip install {package_name}")
    
    def check_files(self):
        """Check if all required files exist"""
        print("\n📁 Checking required files...")
        
        # Updated list with new folder structure
        required_files = [
            'src/smart_home_devices.py',
            'config/smart_home_config.json',
            'src/cloud_controller.py',
            'docs/TROUBLESHOOTING.md',
            'README.md'
        ]
        
        for file in required_files:
            if os.path.exists(file):
                size = os.path.getsize(file)
                self.log_success(f"{file} ({size} bytes)")
            else:
                self.log_issue(f"{file} not found")
    
    def check_config_file(self):
        """Check configuration file"""
        print("\n⚙️ Checking configuration...")
        
        config_file = 'config/smart_home_config.json'
        if not os.path.exists(config_file):
            self.log_issue("Configuration file missing")
            return
        
        try:
            with open(config_file, 'r') as f:
                config = json.load(f)
            
            # Check required sections
            required_sections = ['cloud', 'local', 'home', 'topics']
            for section in required_sections:
                if section in config:
                    self.log_success(f"Config section '{section}' found")
                else:
                    self.log_issue(f"Config section '{section}' missing")
            
            # Check cloud broker config
            if 'cloud' in config:
                cloud = config['cloud']
                if all(key in cloud for key in ['broker', 'port', 'username', 'password']):
                    self.log_success("Cloud broker configuration complete")
                else:
                    self.log_issue("Incomplete cloud broker configuration")
            
        except json.JSONDecodeError as e:
            self.log_issue(f"Invalid JSON in config file: {e}")
        except Exception as e:
            self.log_issue(f"Error reading config file: {e}")
    
    def check_network(self):
        """Check network connectivity"""
        print("\n🌐 Checking network connectivity...")
        
        # Check internet connection
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=5)
            self.log_success("Internet connection available")
        except Exception:
            self.log_issue("No internet connection")
        
        # Check HiveMQ broker
        try:
            socket.create_connection(("5719ead78bbf4c12a926f2dfe8dcc0c3.s1.eu.hivemq.cloud", 8883), timeout=10)
            self.log_success("HiveMQ broker reachable")
        except Exception as e:
            self.log_issue(f"Cannot reach HiveMQ broker: {e}")
        
        # Check local MQTT port
        try:
            socket.create_connection(("localhost", 1883), timeout=3)  # HARD CODED LOCAL MQTT
            self.log_success("Local MQTT broker is running")
        except Exception:
            self.log_issue("Local MQTT broker not running on port 1883")
    
    def check_mosquitto(self):
        """Check if Mosquitto is installed and running"""
        print("\n🦟 Checking Mosquitto MQTT broker...")
        
        # Check if mosquitto is installed
        try:
            result = subprocess.run(['mosquitto', '--help'], 
                                  capture_output=True, timeout=5)
            if result.returncode == 0:
                self.log_success("Mosquitto is installed")
            else:
                self.log_warning("Mosquitto may not be installed properly")
        except FileNotFoundError:
            self.log_issue("Mosquitto not found. Install with:")
            print("  Windows: choco install mosquitto")
            print("  Ubuntu: sudo apt-get install mosquitto")
            print("  macOS: brew install mosquitto")
            print("  Docker: docker run -d -p 1883:1883 eclipse-mosquitto")
        except Exception as e:
            self.log_warning(f"Cannot check mosquitto: {e}")
        
        # Check if mosquitto process is running
        try:
            if platform.system() == "Windows":
                result = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq mosquitto.exe'], 
                                      capture_output=True, text=True, timeout=5)
                if 'mosquitto.exe' in result.stdout:
                    self.log_success("Mosquitto process is running")
                else:
                    self.log_issue("Mosquitto process not running")
            else:
                result = subprocess.run(['pgrep', 'mosquitto'], 
                                      capture_output=True, timeout=5)
                if result.returncode == 0:
                    self.log_success("Mosquitto process is running")
                else:
                    self.log_issue("Mosquitto process not running")
        except Exception as e:
            self.log_warning(f"Cannot check mosquitto process: {e}")
    
    def test_mqtt_connection(self):
        """Test MQTT connections"""
        print("\n📡 Testing MQTT connections...")
        
        try:
            import paho.mqtt.client as paho
            
            # Test local connection
            def on_connect_local(client, userdata, flags, rc):
                if rc == 0:
                    self.log_success("Local MQTT connection successful")
                else:
                    self.log_issue(f"Local MQTT connection failed with code {rc}")
            
            client_local = paho.Client(
                client_id="debug_local",
                callback_api_version=paho.CallbackAPIVersion.VERSION1
            )
            client_local.on_connect = on_connect_local
            
            try:
                client_local.connect("localhost", 1883, 10)  # HARD CODED LOCAL MQTT
                client_local.loop_start()
                time.sleep(2)
            except Exception as e:
                self.log_warning(f"Local MQTT test failed: {e}")
            finally:
                try:
                    client_local.loop_stop()
                    client_local.disconnect()
                except:
                    pass
            
            # Test cloud connection
            def on_connect_cloud(client, userdata, flags, rc):
                if rc == 0:
                    self.log_success("Cloud MQTT connection successful")
                else:
                    self.log_issue(f"Cloud MQTT connection failed with code {rc}")
            
            client_cloud = paho.Client(
                client_id="debug_cloud",
                callback_api_version=paho.CallbackAPIVersion.VERSION1
            )
            client_cloud.on_connect = on_connect_cloud
            
            # SSL setup for cloud
            import ssl
            context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            client_cloud.tls_set_context(context)
            client_cloud.username_pw_set('ESP32', '123456aB')
            
            try:
                client_cloud.connect('5719ead78bbf4c12a926f2dfe8dcc0c3.s1.eu.hivemq.cloud', 8883, 10)
                client_cloud.loop_start()
                time.sleep(3)
            except Exception as e:
                self.log_warning(f"Cloud MQTT test failed: {e}")
            finally:
                try:
                    client_cloud.loop_stop()
                    client_cloud.disconnect()
                except:
                    pass
                
        except ImportError:
            self.log_issue("Cannot test MQTT - paho-mqtt not installed")
    
    def test_script_syntax(self):
        """Test if main scripts have valid syntax"""
        print("\n🔍 Testing script syntax...")
        
        scripts_to_test = [
            'smart_home_devices.py', 
            'cloud_controller.py'
        ]
        
        for script in scripts_to_test:
            if os.path.exists(script):
                try:
                    with open(script, 'r', encoding='utf-8') as f:
                        content = f.read()
                    compile(content, script, 'exec')
                    self.log_success(f"{script} syntax OK")
                except SyntaxError as e:
                    self.log_issue(f"{script} has syntax error: {e}")
                except UnicodeDecodeError:
                    # Try with different encodings
                    try:
                        with open(script, 'r', encoding='latin-1') as f:
                            content = f.read()
                        compile(content, script, 'exec')
                        self.log_success(f"{script} syntax OK")
                    except Exception as e:
                        self.log_warning(f"Cannot check {script}: encoding issues")
                except Exception as e:
                    self.log_warning(f"Cannot check {script}: {e}")
            else:
                self.log_warning(f"{script} not found")
    
    def provide_solutions(self):
        """Provide solutions for common issues"""
        if not self.issues:
            print("\n🎉 No critical issues found!")
            return
        
        print(f"\n🔧 Found {len(self.issues)} issues. Suggested solutions:")
        print("=" * 60)
        
        for i, issue in enumerate(self.issues, 1):
            print(f"\n{i}. {issue}")
            
            # Provide specific solutions
            if "paho-mqtt" in issue:
                print("   💊 Solution: pip install paho-mqtt")
            elif "Mosquitto" in issue:
                print("   💊 Solution: Install Mosquitto broker")
                print("      Windows: choco install mosquitto")
                print("      Ubuntu: sudo apt-get install mosquitto")
                print("      macOS: brew install mosquitto")
            elif "Configuration file missing" in issue:
                print("   💊 Solution: Create config file from template")
            elif "broker not running" in issue:
                print("   💊 Solution: Start Mosquitto broker")
                print("      Command: mosquitto -v")
            elif "Python version" in issue:
                print("   💊 Solution: Update Python to 3.6+")
            elif "syntax error" in issue:
                print("   💊 Solution: Check Python code for errors")
    
    def create_start_script(self):
        """Create a safe start script"""
        print("\n📝 Creating safe start script...")
        
        script_content = '''#!/usr/bin/env python3
"""
Safe Smart Home Starter
Auto-generated by debug_smart_home.py
"""

import subprocess
import sys
import time
import os

def check_file_exists(filename):
    if not os.path.exists(filename):
        print(f"ERROR: {filename} not found")
        return False
    return True

def start_component(script_name, title):
    """Start a component safely"""
    if not check_file_exists(script_name):
        return None
    
    try:
        print(f"Starting {title}...")
        process = subprocess.Popen([sys.executable, script_name])
        print(f"SUCCESS: {title} started (PID: {process.pid})")
        return process
    except Exception as e:
        print(f"ERROR: Failed to start {title}: {e}")
        return None

def main():
    print("Smart Home Safe Starter")
    print("=" * 30)
    
    # Check required files
    required_files = [
        'smart_home_devices.py',
        'smart_home_bridge.py',
        'cloud_controller.py'
    ]
    
    missing_files = [f for f in required_files if not os.path.exists(f)]
    if missing_files:
        print(f"ERROR: Missing files: {missing_files}")
        return
    
    processes = []
    
    try:
        # Start devices simulator
        print("\\n1. Starting device simulator...")
        device_process = start_component('smart_home_devices.py', 'Device Simulator')
        if device_process:
            processes.append(device_process)
            time.sleep(3)
        
        # Start bridge
        print("\\n2. Starting smart home bridge...")
        bridge_process = start_component('smart_home_bridge.py', 'Smart Home Bridge')
        if bridge_process:
            processes.append(bridge_process)
            time.sleep(3)
        
        # Ask about cloud controller
        controller_choice = input("\\nStart cloud controller? (y/n): ").lower()
        if controller_choice in ['y', 'yes']:
            controller_process = start_component('cloud_controller.py', 'Cloud Controller')
            if controller_process:
                processes.append(controller_process)
        
        if processes:
            print(f"\\nSUCCESS: Started {len(processes)} components successfully")
            print("Press Ctrl+C to stop all components")
            
            # Wait for user interrupt
            while True:
                time.sleep(1)
        
    except KeyboardInterrupt:
        print("\\nStopping all components...")
        for process in processes:
            try:
                process.terminate()
                process.wait(timeout=5)
            except:
                process.kill()
        print("All components stopped")

if __name__ == "__main__":
    main()
'''
        
        try:
            with open('safe_start.py', 'w', encoding='utf-8') as f:
                f.write(script_content)
            self.log_success("Created safe_start.py")
            print("   Usage: python safe_start.py")
        except UnicodeEncodeError:
            # Fallback: create ASCII-only version
            try:
                ascii_script = script_content.encode('ascii', 'ignore').decode('ascii')
                with open('safe_start.py', 'w', encoding='ascii') as f:
                    f.write(ascii_script)
                self.log_success("Created safe_start.py (ASCII version)")
                print("   Usage: python safe_start.py")
            except Exception as e2:
                self.log_warning(f"Could not create safe_start.py: {e2}")
        except Exception as e:
            self.log_warning(f"Could not create safe_start.py: {e}")
    
    def get_system_info(self):
        """Get system information"""
        print("\n💻 System Information:")
        print(f"   OS: {platform.system()} {platform.release()}")
        print(f"   Python: {sys.version}")
        print(f"   Working Directory: {os.getcwd()}")
        
        # Check Python path
        python_path = sys.executable
        print(f"   Python Path: {python_path}")
        
        # Check if running in virtual environment
        if hasattr(sys, 'real_prefix') or (hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix):
            print("   Virtual Environment: Yes")
        else:
            print("   Virtual Environment: No")
    
    def run_full_diagnosis(self):
        """Run complete system diagnosis"""
        print("🩺 Smart Home System Diagnosis")
        print("=" * 50)
        
        self.get_system_info()
        self.check_python_version()
        self.check_dependencies()
        self.check_files()
        self.check_config_file()
        self.check_mosquitto()
        self.check_network()
        self.test_mqtt_connection()
        self.test_script_syntax()
        
        # Summary
        print(f"\n📊 Diagnosis Summary:")
        print(f"   Issues: {len(self.issues)}")
        print(f"   Warnings: {len(self.warnings)}")
        
        if self.issues:
            self.provide_solutions()
        else:
            print("\n🎉 System looks healthy!")
            print("💡 You can start the system with these commands:")
            print("   Terminal 1: python smart_home_devices.py")
            print("   Terminal 2: python smart_home_bridge.py")
            print("   Terminal 3: python cloud_controller.py")
        
        # Always create safe start script
        self.create_start_script()

def main():
    """Main function"""
    debugger = SmartHomeDebugger()
    debugger.run_full_diagnosis()

if __name__ == "__main__":
    main() 