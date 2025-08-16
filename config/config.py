#!/usr/bin/env python3
"""
Smart Home System Configuration
Cấu hình cho Supabase database và system settings
"""

import os
from dotenv import load_dotenv

# Load environment variables from root directory
dotenv_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
load_dotenv(dotenv_path)

class Config:
    """Configuration class for Smart Home System"""
    
    # ============================================================================
    # SUPABASE CONFIGURATION
    # ============================================================================
    SUPABASE_URL = os.getenv('SUPABASE_URL', 'https://your-project-id.supabase.co')
    SUPABASE_KEY = os.getenv('SUPABASE_KEY', 'your-anon-key-here')
    SUPABASE_SECRET = os.getenv('SUPABASE_SECRET', 'your-service-role-key-here')
    
    # ============================================================================
    # HOME CONFIGURATION
    # ============================================================================
    HOME_ID = os.getenv('HOME_ID', 'home_001')
    HOME_NAME = os.getenv('HOME_NAME', 'Smart Home Demo')
    
    # ============================================================================
    # MQTT CONFIGURATION - HARD CODED
    # ============================================================================
    LOCAL_MQTT_HOST = 'localhost'  # Local MQTT broker
    LOCAL_MQTT_PORT = 1883
    
    CLOUD_MQTT_HOST = '5719ead78bbf4c12a926f2dfe8dcc0c3.s1.eu.hivemq.cloud'  # HiveMQ Cloud
    CLOUD_MQTT_PORT = 8883
    CLOUD_MQTT_USERNAME = 'ESP32'
    CLOUD_MQTT_PASSWORD = '123456aB'
    CLOUD_MQTT_USE_SSL = True
    CLOUD_MQTT_CLIENT_ID = 'mqtts_smart_home'
    
    # ============================================================================
    # DASHBOARD CONFIGURATION
    # ============================================================================
    DASHBOARD_PORT = int(os.getenv('DASHBOARD_PORT', '5000'))
    DASHBOARD_HOST = os.getenv('DASHBOARD_HOST', '0.0.0.0')
    DEBUG_MODE = os.getenv('DEBUG_MODE', 'False').lower() == 'true'
    SECRET_KEY = os.getenv('SECRET_KEY', 'smart_home_secret_2024')
    
    # ============================================================================
    # DATABASE CONFIGURATION
    # ============================================================================
    DATABASE_RETENTION_DAYS = int(os.getenv('DATABASE_RETENTION_DAYS', '30'))
    MAX_SENSOR_RECORDS = int(os.getenv('MAX_SENSOR_RECORDS', '10000'))
    
    # ============================================================================
    # LOGGING CONFIGURATION
    # ============================================================================
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
    LOG_FILE = os.getenv('LOG_FILE', 'smart_home.log')
    
    @classmethod
    def validate_config(cls):
        """Validate configuration values"""
        errors = []
        
        # Check required Supabase config
        if cls.SUPABASE_URL == 'https://your-project-id.supabase.co':
            errors.append("SUPABASE_URL not configured")
        
        if cls.SUPABASE_KEY == 'your-anon-key-here':
            errors.append("SUPABASE_KEY not configured")
        
        # Check MQTT config
        if not cls.LOCAL_MQTT_HOST:
            errors.append("LOCAL_MQTT_HOST not configured")
        
        if errors:
            raise ValueError(f"Configuration errors: {', '.join(errors)}")
        
        return True
    
    @classmethod
    def get_supabase_config(cls):
        """Get Supabase configuration dict"""
        return {
            'url': cls.SUPABASE_URL,
            'key': cls.SUPABASE_KEY,
            'secret': cls.SUPABASE_SECRET
        }
    
    @classmethod
    def get_mqtt_config(cls):
        """Get MQTT configuration dict"""
        return {
            'local': {
                'host': cls.LOCAL_MQTT_HOST,
                'port': cls.LOCAL_MQTT_PORT
            },
            'cloud': {
                'host': cls.CLOUD_MQTT_HOST,
                'port': cls.CLOUD_MQTT_PORT,
                'username': cls.CLOUD_MQTT_USERNAME,
                'password': cls.CLOUD_MQTT_PASSWORD,
                'use_ssl': cls.CLOUD_MQTT_USE_SSL,
                'client_id': cls.CLOUD_MQTT_CLIENT_ID
            }
        }
    
    @classmethod
    def print_config(cls):
        """Print configuration summary (hide sensitive data)"""
        print("🔧 Smart Home System Configuration:")
        print(f"   📊 Supabase URL: {cls.SUPABASE_URL}")
        print(f"   🏠 Home ID: {cls.HOME_ID}")
        print(f"   🏠 Home Name: {cls.HOME_NAME}")
        print(f"   📡 Local MQTT: {cls.LOCAL_MQTT_HOST}:{cls.LOCAL_MQTT_PORT}")
        print(f"   ☁️  Cloud MQTT: {cls.CLOUD_MQTT_HOST}:{cls.CLOUD_MQTT_PORT}")
        print(f"   🌐 Dashboard: {cls.DASHBOARD_HOST}:{cls.DASHBOARD_PORT}")
        print(f"   🛠️  Debug Mode: {cls.DEBUG_MODE}")
        print(f"   📝 Log Level: {cls.LOG_LEVEL}")

# Create global config instance
config = Config() 