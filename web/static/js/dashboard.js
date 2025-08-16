/* ============================================================================
   Smart Home Dashboard JavaScript
   Real-time monitoring và control interface
============================================================================ */

class SmartHomeDashboard {
    constructor() {
        this.devices = {};
        this.sensorData = {};
        this.historicalSensorData = {};
        this.selectedRoom = 'all';
        this.selectedSensor = null; // Track which sensor is selected for temp/humidity display
        this.autoRefreshInterval = null;
        this.charts = {};
        this.socket = null;
        this.isSocketConnected = false;
        this.debugMode = false;
        this.connectionRetryCount = 0;
        this.maxRetries = 5;
        this.retryDelay = 2000;
        this.pendingRequests = new Set(); // Track pending API requests to prevent duplicates
        
        // Emergency loading screen timeout
        setTimeout(() => {
            console.log('🚨 Emergency: Force hiding loading screen after 10 seconds');
            this.forceHideLoading();
        }, 10000);
        
        // Allow user to force hide loading screen by pressing ESC or clicking loading screen
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' || e.key === 'Enter') {
                const loading = document.getElementById('loading');
                if (loading && loading.style.display !== 'none') {
                    console.log('🔧 User triggered force hide loading screen');
                    this.forceHideLoading();
                }
            }
        });
        
        // Click loading screen to hide it
        document.addEventListener('click', (e) => {
            const loading = document.getElementById('loading');
            if (e.target === loading || loading?.contains(e.target)) {
                console.log('🔧 User clicked loading screen to hide it');
                this.forceHideLoading();
            }
        });
        
        // Initialize dashboard
        this.init();
    }
    
    // ========================================================================
    // INITIALIZATION
    // ========================================================================
    
    async initWithRetry() {
        while (this.initRetryCount < this.maxInitRetries) {
            try {
                await this.init();
                return; // Success, exit retry loop
            } catch (error) {
                this.initRetryCount++;
                console.error(`Init attempt ${this.initRetryCount} failed:`, error);
                
                if (this.initRetryCount < this.maxInitRetries) {
                    // Show retry notification
                    this.showNotification(`Đang thử kết nối lại... (${this.initRetryCount}/${this.maxInitRetries})`, 'warning');
                    // Wait before retrying (exponential backoff)
                    await new Promise(resolve => setTimeout(resolve, 2000 * Math.pow(2, this.initRetryCount - 1)));
                }
            }
        }
        
        // All retries failed
        throw new Error('Failed to initialize after maximum retries');
    }
    
    async init() {
        console.log('🚀 Initializing Smart Home Dashboard...');
        
        try {
            // Setup Socket.IO connection first
            this.setupSocket();
            
            // Wait for socket connection with timeout
            const socketPromise = new Promise((resolve, reject) => {
                if (this.socket.connected) {
                    resolve(); // Already connected
                    return;
                }
                
                const connectHandler = () => {
                    this.socket.off('connect_error', errorHandler);
                    resolve();
                };
                
                const errorHandler = (error) => {
                    this.socket.off('connect', connectHandler);
                    reject(error);
                };
                
                // Listen for connection events
                this.socket.on('connect', connectHandler);
                this.socket.on('connect_error', errorHandler);
                
                // Timeout after 5 seconds (reduced from 10)
                setTimeout(() => {
                    this.socket.off('connect', connectHandler);
                    this.socket.off('connect_error', errorHandler);
                    reject(new Error('Socket.IO connection timeout'));
                }, 5000);
            });
            
            // Try to connect but don't block initialization
            try {
                await socketPromise;
                console.log('✅ Socket.IO connected');
            } catch (error) {
                console.warn('⚠️ Socket.IO connection failed, continuing with basic functionality:', error);
            }
            
            // Setup event listeners
            this.setupEventListeners();
            
            // Initialize charts
            this.initializeCharts();
            
            // Load initial data with reduced timeout
            const loadPromise = this.loadInitialData();
            const timeoutPromise = new Promise((_, reject) => 
                setTimeout(() => reject(new Error('Loading timeout after 8 seconds')), 8000)
            );
            
            try {
                await Promise.race([loadPromise, timeoutPromise]);
            } catch (error) {
                console.warn('⚠️ Initial data loading timeout, continuing with basic functionality:', error);
            }
            
            // Always hide loading screen
            this.hideLoading();
            
            console.log('✅ Dashboard initialized successfully');
            
            // Setup periodic reconnection check (reduced frequency)
            setInterval(() => this.checkConnections(), 300000); // Changed to 5 minutes
            
        } catch (error) {
            console.error('❌ Failed to initialize dashboard:', error);
            this.hideLoading(); // Ensure loading is hidden even on error
            throw error; // Propagate error for retry logic
        }
    }
    
    checkConnections() {
        // Only check socket connection, don't auto-refresh
        if (!this.socket.connected) {
            console.log('🔄 Detected disconnected state, attempting reconnection...');
            this.socket.connect();
        }
        
        // Silent status check - don't auto-refresh to avoid annoying users
        fetch('/api/system/status')
            .then(response => response.json())
            .then(status => {
                // Just log status, don't auto-refresh
                console.log('📊 System status check:', status);
                
                // Only show notification if user is performing actions
                if (this.userInitiatedAction && (!status.local_mqtt || !status.cloud_mqtt)) {
                    this.showNotification('Phát hiện vấn đề kết nối MQTT', 'warning');
                }
            })
            .catch(error => {
                console.warn('Status check failed (this is normal):', error);
            });
    }
    
    setupSocket() {
        this.socket = io();
        
        // Connection events
        this.socket.on('connect', () => {
            console.log('🔌 Connected to server');
            this.isConnected = true;
            this.hideLoading();
            this.showNotification('Đã kết nối đến server', 'success');
        });
        
        this.socket.on('disconnect', () => {
            console.log('🔌 Disconnected from server');
            this.isConnected = false;
            this.showNotification('Mất kết nối đến server', 'error');
        });
        
        // Fallback: Hide loading after 5 seconds regardless
        setTimeout(() => {
            if (!this.isConnected) {
                console.log('⏰ Timeout: Force hiding loading screen');
                this.hideLoading();
                this.showNotification('Kết nối chậm. Dashboard sẽ hoạt động khi có kết nối.', 'warning');
            }
        }, 5000);
        
        // Data events
        this.socket.on('dashboard_data', (data) => {
            console.log('📊 Received dashboard data:', data);
            this.updateDashboardData(data);
        });
        
        this.socket.on('sensor_data', (data) => {
            this.updateSensorData(data);
        });
        
        this.socket.on('device_status', (data) => {
            this.updateDeviceStatus(data);
        });
        
        this.socket.on('device_discovered', (device) => {
            this.addNewDevice(device);
        });
        
        this.socket.on('device_discovery_confirmation', (deviceInfo) => {
            this.showDiscoveryDialog(deviceInfo);
        });
        
        this.socket.on('system_status', (status) => {
            this.updateSystemStatus(status);
        });
        
        this.socket.on('system_log', (log) => {
            this.addSystemLog(log);
        });
        
        this.socket.on('command_result', (result) => {
            this.handleCommandResult(result);
        });
    }
    
    setupEventListeners() {
        try {
            // Room filter buttons
            document.querySelectorAll('.filter-btn').forEach(btn => {
                btn.addEventListener('click', (e) => {
                    const room = e.target.dataset.room;
                    this.filterDevicesByRoom(room);
                });
            });
            
            // Refresh Supabase button
            const refreshBtn = document.getElementById('refresh-supabase');
            if (refreshBtn) {
                refreshBtn.addEventListener('click', () => {
                    this.refreshSupabaseData();
                });
            }
            
            // Debug Supabase button
            const debugBtn = document.getElementById('debug-supabase');
            if (debugBtn) {
                debugBtn.addEventListener('click', () => {
                    this.debugSupabaseData();
                });
            }
            
            // Debug Devices button
            const debugDevicesBtn = document.getElementById('debug-devices');
            if (debugDevicesBtn) {
                debugDevicesBtn.addEventListener('click', () => {
                    this.debugDevices();
                });
            }
            
            // Device modal close
            const modalClose = document.getElementById('modal-close');
            if (modalClose) {
                modalClose.addEventListener('click', () => {
                    document.getElementById('deviceModal').style.display = 'none';
                });
            }
            
            // Notification close
            const notificationClose = document.getElementById('notification-close');
            if (notificationClose) {
                notificationClose.addEventListener('click', () => {
                    this.hideNotification();
                });
            }
            
            // Click outside modal to close
            window.addEventListener('click', (e) => {
                const deviceModal = document.getElementById('deviceModal');
                const addDeviceModal = document.getElementById('addDeviceModal');
                const manageRoomsModal = document.getElementById('manageRoomsModal');
                const confirmModal = document.getElementById('confirmModal');
                const discoveryModal = document.getElementById('discoveryModal');
                
                if (e.target === deviceModal) {
                    deviceModal.style.display = 'none';
                }
                if (e.target === addDeviceModal) {
                    addDeviceModal.style.display = 'none';
                }
                if (e.target === manageRoomsModal) {
                    manageRoomsModal.style.display = 'none';
                }
                if (e.target === confirmModal) {
                    confirmModal.style.display = 'none';
                }
                if (e.target === discoveryModal) {
                    this.hideDiscoveryDialog();
                }
            });
            
            // Add Device button
            const addDeviceBtn = document.getElementById('add-device-btn');
            if (addDeviceBtn) {
                addDeviceBtn.addEventListener('click', () => {
                    this.openAddDeviceModal();
                });
            }
            
            // Add Device modal close
            const addDeviceClose = document.getElementById('add-device-close');
            if (addDeviceClose) {
                addDeviceClose.addEventListener('click', () => {
                    this.closeAddDeviceModal();
                });
            }
            
            // Cancel add device
            const cancelAddDevice = document.getElementById('cancel-add-device');
            if (cancelAddDevice) {
                cancelAddDevice.addEventListener('click', () => {
                    this.closeAddDeviceModal();
                });
            }
            
            // Add Device form submit
            const addDeviceForm = document.getElementById('add-device-form');
            if (addDeviceForm) {
                addDeviceForm.addEventListener('submit', (e) => {
                    e.preventDefault();
                    this.handleAddDevice(e);
                });
            }
            
            // Manage Rooms button - with better error handling
            const manageRoomsBtn = document.getElementById('manage-rooms-btn');
            if (manageRoomsBtn) {
                console.log('✅ Found manage-rooms-btn, adding event listener');
                manageRoomsBtn.addEventListener('click', () => {
                    console.log('🔄 Manage rooms button clicked');
                    try {
                        this.openManageRoomsModal();
                    } catch (error) {
                        console.error('❌ Error opening manage rooms modal:', error);
                        this.showNotification('Lỗi mở modal quản lý phòng', 'error');
                    }
                });
            } else {
                console.error('❌ manage-rooms-btn not found in DOM');
            }
            
            // Manage Rooms modal close
            const manageRoomsClose = document.getElementById('manage-rooms-close');
            if (manageRoomsClose) {
                manageRoomsClose.addEventListener('click', () => {
                    this.closeManageRoomsModal();
                });
            }
            
            // Add Room form submit
            const addRoomForm = document.getElementById('add-room-form');
            if (addRoomForm) {
                addRoomForm.addEventListener('submit', (e) => {
                    e.preventDefault();
                    this.handleAddRoom(e);
                });
            }
            
            // Blacklist management buttons
            const refreshBlacklistBtn = document.getElementById('refresh-blacklist');
            if (refreshBlacklistBtn) {
                refreshBlacklistBtn.addEventListener('click', () => {
                    this.loadBlacklist();
                });
            }
            
            const clearBlacklistBtn = document.getElementById('clear-blacklist');
            if (clearBlacklistBtn) {
                clearBlacklistBtn.addEventListener('click', () => {
                    this.clearBlacklist();
                });
            }
            
            // Confirmation modal events
            const confirmClose = document.getElementById('confirm-close');
            if (confirmClose) {
                confirmClose.addEventListener('click', () => {
                    this.hideConfirmModal();
                });
            }
            
            const confirmCancel = document.getElementById('confirm-cancel');
            if (confirmCancel) {
                confirmCancel.addEventListener('click', () => {
                    this.hideConfirmModal();
                });
            }
            
            // Discovery modal events
            const discoveryClose = document.getElementById('discovery-close');
            if (discoveryClose) {
                discoveryClose.addEventListener('click', () => {
                    this.hideDiscoveryDialog();
                });
            }
            
            const discoveryReject = document.getElementById('discovery-reject');
            if (discoveryReject) {
                discoveryReject.addEventListener('click', () => {
                    this.rejectDiscovery();
                });
            }
            
            const discoveryAccept = document.getElementById('discovery-accept');
            if (discoveryAccept) {
                discoveryAccept.addEventListener('click', () => {
                    this.acceptDiscovery();
                });
            }
            
            // Local MQTT tooltip
            this.setupLocalMqttTooltip();
            
        } catch (error) {
            console.error('❌ Error setting up event listeners:', error);
            this.showNotification('Lỗi khởi tạo giao diện', 'error');
        }
    }
    
    async refreshSupabaseData() {
        const refreshBtn = document.getElementById('refresh-supabase');
        const refreshIcon = refreshBtn.querySelector('i');
        
        // Mark as user-triggered refresh
        this.userTriggeredRefresh = true;
        
        // Show loading state
        refreshBtn.classList.add('loading');
        refreshBtn.disabled = true;
        refreshIcon.classList.add('fa-spin');
        
        try {
            await this.loadSupabaseData();
            // Note: Success notification is handled in loadSupabaseData now
        } catch (error) {
            this.showNotification('Lỗi khi tải dữ liệu từ Supabase', 'error');
        } finally {
            // Hide loading state
            refreshBtn.classList.remove('loading');
            refreshBtn.disabled = false;
            refreshIcon.classList.remove('fa-spin');
        }
    }
    
    async debugSupabaseData() {
        console.log('🐛 ===== DEBUG SUPABASE DATA =====');
        console.log('Current devices:', this.devices);
        console.log('Supabase devices:', this.supabaseDevices);
        console.log('Selected room:', this.selectedRoom);
        
        // Test API endpoints
        try {
            console.log('🔍 Testing API endpoints...');
            
            const summaryResponse = await fetch('/api/supabase/dashboard-summary');
            const summaryData = await summaryResponse.json();
            console.log('📊 Dashboard summary:', summaryData);
            
            const devicesResponse = await fetch('/api/supabase/devices');
            const devicesData = await devicesResponse.json();
            console.log('📱 Devices data:', devicesData);
            
            const sensorResponse = await fetch('/api/supabase/sensor-data?hours=72');
            const sensorData = await sensorResponse.json();
            console.log('📊 Sensor data:', sensorData);
            
            // Check room data specifically (Simple Schema)
            console.log('🏠 Room data analysis:');
            devicesData.forEach(device => {
                console.log(`Device ${device.mac_address}:`, {
                    device_type: device.device_type,
                    name: device.name,
                    room_id: device.room_id,
                    room_name: device.room_name
                });
            });
            
            // Check current device room mapping
            console.log('🏠 Current device room mapping:');
            Object.keys(this.devices).forEach(deviceKey => {
                const device = this.devices[deviceKey];
                console.log(`${deviceKey}:`, {
                    room: device.room,
                    room_display_name: device.room_display_name,
                    type: device.type,
                    name: device.name
                });
            });
            
            // Check historical sensor data processing
            console.log('📊 Historical sensor data keys:', Object.keys(this.historicalSensorData || {}));
            
        } catch (error) {
            console.error('❌ Debug failed:', error);
        }
    }
    
    async forceRefreshData() {
        console.log('🔄 Force refreshing all data...');
        
        // Clear cache
        this.sensorDataCache = null;
        this.sensorDataCacheTime = 0;
        this.isLoadingSupabaseData = false;
        
        // Set user triggered flag
        this.userTriggeredRefresh = true;
        
        // Reload all data
        try {
            await this.loadSupabaseData();
            await this.loadInitialData();
            this.showNotification('Đã refresh dữ liệu thành công!', 'success');
        } catch (error) {
            console.error('❌ Force refresh failed:', error);
            this.showNotification('Lỗi khi refresh dữ liệu', 'error');
        }
    }
    
    debugDevices() {
        console.log('🐛 ===== DEBUG DEVICES =====');
        console.log('📱 Current devices object:', this.devices);
        console.log('📱 Supabase devices:', this.supabaseDevices);
        console.log('📱 Devices count:', Object.keys(this.devices).length);
        console.log('📱 Selected room:', this.selectedRoom);
        
        // Check devices grid
        const grid = document.getElementById('devices-grid');
        console.log('📱 Devices grid element:', grid);
        console.log('📱 Grid children count:', grid?.children.length);
        console.log('📱 Grid innerHTML:', grid?.innerHTML);
        
        // Check each device
        console.log('📱 Device details:');
        Object.keys(this.devices).forEach(deviceKey => {
            const device = this.devices[deviceKey];
            console.log(`  ${deviceKey}:`, {
                type: device.type,
                mac_address: device.mac_address,
                room_id: device.room,
                room_display_name: device.room_display_name,
                name: device.name
            });
        });
        
        // Force refresh
        console.log('🔄 Force refreshing devices grid...');
        this.updateDevicesGrid();
        this.updateRoomFilterButtons();
        
        console.log('🐛 ===== END DEBUG DEVICES =====');
        this.showNotification(`Debug: ${Object.keys(this.devices).length} devices found - check console`, 'info');
    }
    
    setupLocalMqttTooltip() {
        const localStatus = document.getElementById('local-status');
        const localIpSpan = document.getElementById('local-ip');
        
        if (localStatus && localIpSpan) {
            // Fetch local IP when dashboard loads
            this.fetchLocalIp();
            
            // Setup hover events
            localStatus.addEventListener('mouseenter', () => {
                // Refresh IP on hover (in case it changed)
                this.fetchLocalIp();
            });
        }
    }
    
    async fetchLocalIp() {
        try {
            const response = await fetch('/api/system/local-ip');
            const data = await response.json();
            
            const localIpSpan = document.getElementById('local-ip');
            if (localIpSpan) {
                localIpSpan.textContent = data.ip;
            }
        } catch (error) {
            console.error('Failed to fetch local IP:', error);
            const localIpSpan = document.getElementById('local-ip');
            if (localIpSpan) {
                localIpSpan.textContent = 'localhost';
            }
        }
    }
    
    initializeCharts() {
        // Temperature & Humidity Chart
        const tempHumidityCtx = document.getElementById('tempHumidityChart').getContext('2d');
        this.charts.tempHumidity = new Chart(tempHumidityCtx, {
            type: 'line',
            data: {
                labels: [],
                datasets: [
                    {
                        label: 'Nhiệt độ (°C)',
                        data: [],
                        borderColor: '#3b82f6',
                        backgroundColor: 'rgba(59, 130, 246, 0.1)',
                        tension: 0.4,
                        yAxisID: 'y'
                    },
                    {
                        label: 'Độ ẩm (%)',
                        data: [],
                        borderColor: '#10b981',
                        backgroundColor: 'rgba(16, 185, 129, 0.1)',
                        tension: 0.4,
                        yAxisID: 'y1'
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        labels: {
                            color: '#ffffff'
                        }
                    }
                },
                scales: {
                    x: {
                        ticks: { color: '#b0b8d4' },
                        grid: { color: 'rgba(255, 255, 255, 0.1)' }
                    },
                    y: {
                        type: 'linear',
                        display: true,
                        position: 'left',
                        ticks: { color: '#3b82f6' },
                        grid: { color: 'rgba(255, 255, 255, 0.1)' }
                    },
                    y1: {
                        type: 'linear',
                        display: true,
                        position: 'right',
                        ticks: { color: '#10b981' },
                        grid: { drawOnChartArea: false }
                    }
                }
            }
        });
        
        // Room Distribution Chart
        const roomCtx = document.getElementById('roomDistributionChart').getContext('2d');
        this.charts.roomDistribution = new Chart(roomCtx, {
            type: 'doughnut',
            data: {
                labels: [],
                datasets: [{
                    data: [],
                    backgroundColor: [
                        '#3b82f6', '#10b981', '#f59e0b', 
                        '#ef4444', '#8b5cf6', '#06b6d4'
                    ],
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: {
                            color: '#ffffff',
                            padding: 20
                        }
                    }
                }
            }
        });
    }
    
    // ========================================================================
    // DATA LOADING
    // ========================================================================
    
    async loadInitialData() {
        try {
            console.log('📊 Loading initial data...');
            
            // Load both data sources in parallel but with shorter timeouts
            const loadPromises = [];
            
            // Load MQTT real-time data with timeout
            const mqttDataPromise = Promise.race([
                fetch('/api/dashboard/data').then(response => response.json()),
                new Promise((_, reject) => 
                    setTimeout(() => reject(new Error('MQTT data timeout')), 3000)
                )
            ]).catch(error => {
                console.warn('⚠️ MQTT data load failed:', error);
                return { devices: {}, device_status: {}, sensor_data: {} };
            });
            
            // Load Supabase data with timeout
            const supabaseDataPromise = Promise.race([
                this.loadSupabaseData(),
                new Promise((_, reject) => 
                    setTimeout(() => reject(new Error('Supabase data timeout')), 5000)
                )
            ]).catch(error => {
                console.warn('⚠️ Supabase data load failed:', error);
                return {};
            });
            
            // Wait for both with overall timeout
            const [mqttData, supabaseData] = await Promise.allSettled([
                mqttDataPromise,
                supabaseDataPromise
            ]);
            
            // Process MQTT data if available (but don't overwrite Supabase devices)
            if (mqttData.status === 'fulfilled' && mqttData.value) {
                const mqttDevices = mqttData.value.devices || {};
                if (Object.keys(mqttDevices).length > 0) {
                    // Merge MQTT devices with existing Supabase devices
                    this.devices = { ...this.devices, ...mqttDevices };
                    console.log('✅ MQTT data loaded and merged');
                }
                
                // Update other dashboard data (excluding devices)
                const { devices, ...otherData } = mqttData.value;
                this.updateOverviewStats(otherData);
                if (otherData.system_status) {
                    this.updateSystemStatus(otherData.system_status);
                }
                if (otherData.system_logs) {
                    this.updateSystemLogs(otherData.system_logs);
                }
            }
            
            // Process Supabase data result
            if (supabaseData.status === 'fulfilled') {
                console.log('✅ Supabase data loaded');
            } else {
                console.warn('⚠️ Supabase data failed:', supabaseData.reason);
            }
            
            // Update UI components
            this.updateDevicesGrid();
            this.updateRoomFilterButtons();
            this.updateChartsData();
            
            console.log('✅ Initial data loading completed');
            
        } catch (error) {
            console.error('❌ Error loading initial data:', error);
            // Don't throw error, continue with basic functionality
            this.showNotification('Một số dữ liệu chưa được tải. Dashboard sẽ tiếp tục hoạt động.', 'warning');
        }
    }
    
    async loadSupabaseData() {
        // Prevent multiple simultaneous requests
        if (this.isLoadingSupabaseData) {
            console.log('⏳ Supabase data loading already in progress');
            return;
        }
        
        this.isLoadingSupabaseData = true;
        
        try {
            console.log('📊 Loading Supabase data...');
            
            // Reset Supabase status
            document.getElementById('supabase-status').classList.remove('online');
            document.getElementById('supabase-status').classList.add('offline');
            
            let hasData = false;
            
            // Load dashboard summary from Supabase
            try {
                const summaryResponse = await fetch('/api/supabase/dashboard-summary');
                if (summaryResponse.ok) {
                    const summaryData = await summaryResponse.json();
                    this.updateSupabaseSummary(summaryData);
                    if (summaryData && Object.keys(summaryData).length > 0) {
                        hasData = true;
                    }
                }
            } catch (error) {
                console.error('Error loading Supabase summary:', error);
            }
            
            // Load device list from Supabase
            try {
                const devicesResponse = await fetch('/api/supabase/devices');
                if (devicesResponse.ok) {
                    const devicesData = await devicesResponse.json();
                    this.updateSupabaseDevices(devicesData);
                    if (devicesData && devicesData.length > 0) {
                        hasData = true;
                    }
                }
            } catch (error) {
                console.error('Error loading Supabase devices:', error);
            }
            
            // Load sensor data from Supabase (last 24 hours) - only if needed
            if (!this.sensorDataCache || Date.now() - this.sensorDataCacheTime > 300000) { // 5 minutes cache
                try {
                    const sensorResponse = await fetch('/api/supabase/sensor-data?hours=72'); // Increase to 72 hours
                    if (sensorResponse.ok) {
                        const sensorData = await sensorResponse.json();
                        console.log(`📊 Loaded ${sensorData.length} sensor readings from Supabase`);
                        this.updateSupabaseSensorData(sensorData);
                        if (sensorData && sensorData.length > 0) {
                            hasData = true;
                        }
                        // Cache the sensor data
                        this.sensorDataCache = sensorData;
                        this.sensorDataCacheTime = Date.now();
                    } else {
                        console.error('Failed to load sensor data from Supabase:', sensorResponse.status);
                    }
                } catch (error) {
                    console.error('Error loading Supabase sensor data:', error);
                }
            } else {
                console.log('📊 Using cached sensor data');
                this.updateSupabaseSensorData(this.sensorDataCache);
                hasData = true;
            }
            
            if (hasData) {
                console.log('✅ Supabase data loaded successfully');
                // Only show notification if user manually triggered refresh
                if (this.userTriggeredRefresh) {
                    this.showNotification('Đã tải dữ liệu từ Supabase', 'success');
                    this.userTriggeredRefresh = false;
                }
            } else {
                console.log('⚠️ No Supabase data available');
                // Don't show warning notification to avoid spam
            }
            
        } catch (error) {
            console.error('❌ Error loading Supabase data:', error);
            this.showNotification('Lỗi tải dữ liệu từ Supabase', 'error');
        } finally {
            this.isLoadingSupabaseData = false;
        }
    }
    
    updateSupabaseSummary(data) {
        if (!data || Object.keys(data).length === 0) {
            console.log('📊 No Supabase summary data available');
            // Update status indicator
            document.getElementById('supabase-status').classList.remove('online');
            document.getElementById('supabase-status').classList.add('offline');
            return;
        }
        
        console.log('📊 Updating dashboard with Supabase summary:', data);
        
        // Update status indicator
        document.getElementById('supabase-status').classList.remove('offline');
        document.getElementById('supabase-status').classList.add('online');
        
        // Update power consumption stats with Supabase data
        if (data.current_power !== undefined) {
            document.getElementById('current-power').textContent = `${data.current_power} W`;
            document.getElementById('current-power-source').textContent = 'Từ Supabase (real-time)';
            document.getElementById('current-power-source').className = 'data-source supabase';
        }
        
        if (data.avg_power !== undefined) {
            document.getElementById('avg-power').textContent = `${data.avg_power} W`;
            document.getElementById('avg-power-source').textContent = 'Từ Supabase (trung bình)';
            document.getElementById('avg-power-source').className = 'data-source supabase';
        }
        
        if (data.total_energy !== undefined) {
            document.getElementById('total-energy').textContent = `${data.total_energy} kWh`;
            document.getElementById('total-energy-source').textContent = 'Từ Supabase (24h qua)';
            document.getElementById('total-energy-source').className = 'data-source supabase';
        }
        
        // Update device counts
        const deviceCountElement = document.getElementById('device-count-value');
        if (data.total_devices !== undefined) {
            deviceCountElement.textContent = data.total_devices;
        }
        
        // Update device status information
        if (data.online_devices !== undefined && data.total_devices !== undefined) {
            const statusText = `${data.online_devices}/${data.total_devices} Online`;
            
            // Update device count display with online/offline info
            deviceCountElement.setAttribute('title', statusText);
            
            // Note: Removed annoying notification that showed every time Supabase data loaded
            // this.showNotification(`Dữ liệu từ Supabase: ${statusText}`, 'info');
        }
    }
    
    updateSupabaseDevices(devices) {
        if (!devices || devices.length === 0) {
            console.log('📱 No Supabase devices data available');
            return;
        }
        
        console.log('📱 Updating devices with Supabase data:', devices);
        
        // Store Supabase devices data
        this.supabaseDevices = devices;
        
        // Update device info with Supabase data
        devices.forEach(device => {
            // Create proper device key format: deviceType_macAddress
            const deviceKey = `${device.device_type}_${device.mac_address}`;
            
            // Room info from database
            const roomId = device.room_id || 'unknown';
            const roomName = device.room_name || device.room_id || 'Không rõ';
            
            console.log(`📱 Processing device ${deviceKey}: type=${device.device_type}, room=${roomName}, name=${device.device_name || device.name}`);
            
            // Create or update device entry
            this.devices[deviceKey] = {
                type: device.device_type,
                id: device.mac_address,
                mac_address: device.mac_address,
                name: device.device_name || device.name || `${device.device_type}_${device.mac_address}`,
                room: roomId,
                room_display_name: roomName,
                manufacturer: device.manufacturer || 'Unknown',
                model: device.model || 'Unknown',
                is_online: device.is_online || false,
                last_seen: device.last_seen || '',
                source: 'supabase'
            };
        });
        
        console.log(`✅ Updated ${devices.length} devices from Supabase`);
        console.log('🔍 Current devices:', Object.keys(this.devices));
        
        // Force update UI immediately
        this.updateDevicesGrid();
        this.updateRoomFilterButtons();
        
        // Show success notification
        this.showNotification(`✅ Đã tải ${devices.length} thiết bị từ database`, 'success'); 
    }
    
    updateSupabaseSensorData(sensorData) {
        console.log('📊 Raw sensor data received from API:', sensorData);
        console.log('📊 Sensor data type:', typeof sensorData, 'isArray:', Array.isArray(sensorData));
        
        if (!sensorData || sensorData.length === 0) {
            console.log('📊 No Supabase sensor data available - empty or null data');
            return;
        }
        
        console.log('📊 Updating sensor data with Supabase historical data:', sensorData);
        console.log('📊 Total sensor readings received:', sensorData.length);
        
        // Process and store historical sensor data
        this.historicalSensorData = {};
        
        sensorData.forEach(reading => {
            const deviceMac = reading.mac_address || 'unknown';
            const deviceType = reading.device_type || 'unknown';
            const deviceKey = deviceMac;
            
            console.log(`📊 Processing reading: deviceMac=${deviceMac}, deviceType=${deviceType}, data:`, reading);
            
            // Handle environmental sensor data (temperature, humidity)
            if (deviceType === 'environment' && reading.temperature !== undefined) {
                const tempSensorKey = `${deviceKey}_temperature`;
                if (!this.historicalSensorData[tempSensorKey]) {
                    this.historicalSensorData[tempSensorKey] = [];
                }
                this.historicalSensorData[tempSensorKey].push({
                    timestamp: reading.timestamp,
                    value: reading.temperature,
                    device: deviceMac,
                    type: 'temperature',
                    source: 'supabase'
                });
                console.log(`📊 Added temperature: ${reading.temperature}°C to ${tempSensorKey}`);
            }
            
            if (deviceType === 'environment' && reading.humidity !== undefined) {
                const humiditySensorKey = `${deviceKey}_humidity`;
                if (!this.historicalSensorData[humiditySensorKey]) {
                    this.historicalSensorData[humiditySensorKey] = [];
                }
                this.historicalSensorData[humiditySensorKey].push({
                    timestamp: reading.timestamp,
                    value: reading.humidity,
                    device: deviceMac,
                    type: 'humidity',
                    source: 'supabase'
                });
                console.log(`📊 Added humidity: ${reading.humidity}% to ${humiditySensorKey}`);
            }
            
            // Handle light control data
            if (deviceType === 'light' && reading.brightness !== undefined) {
                const lightSensorKey = `${deviceKey}_brightness`;
                if (!this.historicalSensorData[lightSensorKey]) {
                    this.historicalSensorData[lightSensorKey] = [];
                }
                this.historicalSensorData[lightSensorKey].push({
                    timestamp: reading.timestamp,
                    value: reading.brightness,
                    device: deviceMac,
                    type: 'brightness',
                    source: 'supabase'
                });
                console.log(`📊 Added brightness: ${reading.brightness}% to ${lightSensorKey}`);
            }
            
            // Handle switch data
            if (deviceType === 'switch' && reading.switch_status !== undefined) {
                const switchSensorKey = `${deviceKey}_switch_${reading.switch_number}`;
                if (!this.historicalSensorData[switchSensorKey]) {
                    this.historicalSensorData[switchSensorKey] = [];
                }
                this.historicalSensorData[switchSensorKey].push({
                    timestamp: reading.timestamp,
                    value: reading.switch_status ? 1 : 0,
                    device: deviceMac,
                    type: 'switch',
                    switch_number: reading.switch_number,
                    source: 'supabase'
                });
                console.log(`📊 Added switch ${reading.switch_number}: ${reading.switch_status} to ${switchSensorKey}`);
            }
        });
        
        // Debug log the processed data
        console.log('📊 Processed historical sensor data keys:', Object.keys(this.historicalSensorData));
        console.log('📊 Historical sensor data structure:', this.historicalSensorData);
        
        // Update charts with historical data
        this.updateChartsWithHistoricalData();
        
        // Update overview with historical averages
        this.updateOverviewWithHistoricalData();
        
        // Update device cards to show sensor data
        this.updateDevicesGrid();
    }
    
    updateChartsWithHistoricalData() {
        if (!this.historicalSensorData) return;
        
        // Prepare data grouped by device and sensor type
        const deviceData = {};
        
        // Get last 24 hours of data
        const now = new Date();
        const last24Hours = new Date(now - 24 * 60 * 60 * 1000);
        
        // Group data by device
        Object.keys(this.historicalSensorData).forEach(sensorKey => {
            const readings = this.historicalSensorData[sensorKey];
            
            readings.forEach(reading => {
                const timestamp = new Date(reading.timestamp);
                if (timestamp >= last24Hours) {
                    const deviceId = reading.device;
                    const sensorType = reading.type;
                    
                    if (!deviceData[deviceId]) {
                        deviceData[deviceId] = { temperature: [], humidity: [] };
                    }
                    
                    if (sensorType === 'temperature' || sensorType === 'humidity') {
                        deviceData[deviceId][sensorType].push({
                            timestamp: timestamp,
                            timeLabel: timestamp.toLocaleTimeString('vi-VN', { 
                                hour: '2-digit', 
                                minute: '2-digit' 
                            }),
                            value: reading.value
                        });
                    }
                }
            });
        });
        
        // Sort data by timestamp for each device
        Object.keys(deviceData).forEach(deviceId => {
            deviceData[deviceId].temperature.sort((a, b) => a.timestamp - b.timestamp);
            deviceData[deviceId].humidity.sort((a, b) => a.timestamp - b.timestamp);
        });
        
        console.log('📊 Processed device data for charts:', deviceData);
        
        // Update temperature/humidity chart with device-specific datasets
        if (this.charts.tempHumidity) {
            const datasets = [];
            const deviceColors = {
                'ENV_001': { temp: '#3b82f6', humidity: '#10b981' },
                'TEST_ENV_001': { temp: '#f59e0b', humidity: '#ef4444' },
                'default': { temp: '#6366f1', humidity: '#8b5cf6' }
            };
            
            Object.keys(deviceData).forEach(deviceId => {
                const colors = deviceColors[deviceId] || deviceColors.default;
                const deviceName = this.getDeviceNameById(deviceId) || deviceId;
                
                // Temperature dataset
                if (deviceData[deviceId].temperature.length > 0) {
                    const tempData = deviceData[deviceId].temperature.slice(-20).map(item => ({
                        x: item.timeLabel,
                        y: item.value
                    }));
                    
                    datasets.push({
                        label: `${deviceName} - Nhiệt độ (°C)`,
                        data: tempData,
                        borderColor: colors.temp,
                        backgroundColor: colors.temp + '20',
                        tension: 0.3,
                        yAxisID: 'y'
                    });
                }
                
                // Humidity dataset  
                if (deviceData[deviceId].humidity.length > 0) {
                    const humidityData = deviceData[deviceId].humidity.slice(-20).map(item => ({
                        x: item.timeLabel,
                        y: item.value
                    }));
                    
                    datasets.push({
                        label: `${deviceName} - Độ ẩm (%)`,
                        data: humidityData,
                        borderColor: colors.humidity,
                        backgroundColor: colors.humidity + '20',
                        tension: 0.3,
                        yAxisID: 'y1'
                    });
                }
            });
            
            this.charts.tempHumidity.data.datasets = datasets;
            console.log(`📊 Updated chart with ${datasets.length} datasets from ${Object.keys(deviceData).length} devices`);
            this.charts.tempHumidity.update();
        }
    }
    
    getDeviceNameById(deviceId) {
        // First try to find in supabaseDevices (direct lookup by mac_address)
        if (this.supabaseDevices) {
            const device = this.supabaseDevices.find(d => d.mac_address === deviceId || d.device_id === deviceId);
            if (device) {
                return device.device_name || device.name || deviceId;
            }
        }
        
        // Then try to find in this.devices (device key format)
        if (this.devices) {
            // First try direct key lookup
            if (this.devices[deviceId]) {
                return this.devices[deviceId].name;
            }
            
            // Then try to find by mac_address
            const deviceEntry = Object.values(this.devices).find(d => d.mac_address === deviceId);
            if (deviceEntry) {
                return deviceEntry.name;
            }
        }
        
        // Fallback to deviceId with better formatting
        const deviceNames = {
            'ENV_001': 'Cảm biến phòng khách',
            'TEST_ENV_001': 'Cảm biến test', 
            'LIGHT_001': 'Đèn LED test',
            'SWITCH_001': 'Công tắc test'
        };
        
        return deviceNames[deviceId] || deviceId;
    }
    
    updateOverviewWithHistoricalData() {
        if (!this.historicalSensorData) return;
        
        // Calculate power consumption from historical data
        let totalPower = 0, powerReadingCount = 0;
        let recentPower = [];
        let hasFireAlert = false, hasRainAlert = false;
        
        Object.keys(this.historicalSensorData).forEach(sensorKey => {
            const readings = this.historicalSensorData[sensorKey];
            
            // Process all readings for power data
            if (readings && readings.length > 0) {
                readings.forEach(reading => {
                    if (reading.type === 'energy_usage') {
                        totalPower += reading.value;
                        powerReadingCount++;
                        
                        // Keep recent readings for current power calculation
                        if (recentPower.length < 10) {
                            recentPower.push(reading.value);
                        }
                    } else if (reading.type === 'fire' && reading.value > 0) {
                        hasFireAlert = true;
                    } else if (reading.type === 'rain' && reading.value > 0) {
                        hasRainAlert = true;
                    }
                });
            }
        });
        
        // Update UI with historical power data (only if we have data)
        if (powerReadingCount > 0) {
            // Current power - average of most recent readings
            const currentPower = recentPower.length > 0 
                ? (recentPower.reduce((sum, val) => sum + val, 0) / recentPower.length).toFixed(1)
                : (totalPower / powerReadingCount).toFixed(1);
            
            // Average power - overall average
            const avgPower = (totalPower / powerReadingCount).toFixed(1);
            
            // Total energy estimate (kWh) - assume 24h period
            const totalEnergy = ((totalPower / powerReadingCount) * 24 / 1000).toFixed(2);
            
            document.getElementById('current-power').textContent = `${currentPower} W`;
            document.getElementById('current-power-source').textContent = `Từ Supabase (real-time)`;
            document.getElementById('current-power-source').className = 'data-source supabase';
            
            document.getElementById('avg-power').textContent = `${avgPower} W`;
            document.getElementById('avg-power-source').textContent = `Từ Supabase (${powerReadingCount} readings)`;
            document.getElementById('avg-power-source').className = 'data-source supabase';
            
            document.getElementById('total-energy').textContent = `${totalEnergy} kWh`;
            document.getElementById('total-energy-source').textContent = 'Từ Supabase (24h estimate)';
            document.getElementById('total-energy-source').className = 'data-source supabase';
        }
        
        // Update security status
        const securityElement = document.getElementById('security-status');
        if (hasFireAlert || hasRainAlert) {
            securityElement.textContent = hasFireAlert ? 'CHÁY!' : 'MƯA!';
            securityElement.className = 'text-error';
        } else {
            securityElement.textContent = 'AN TOÀN';
            securityElement.className = 'text-success';
        }
    }
    
    updateDashboardData(data) {
        // Only update devices if we have actual device data, don't overwrite with empty
        const incomingDevices = data.devices || {};
        if (Object.keys(incomingDevices).length > 0) {
            // Merge with existing devices instead of replacing
            this.devices = { ...this.devices, ...incomingDevices };
            console.log(`📱 Updated devices: ${Object.keys(this.devices).length} total`);
        } else {
            console.log('📱 No new devices to update, keeping existing devices');
        }
        
        // Update overview stats
        this.updateOverviewStats(data);
        
        // Update devices grid
        this.updateDevicesGrid();
        
        // Update room filter buttons
        this.updateRoomFilterButtons();
        
        // Update charts
        this.updateChartsData();
        
        // Update system status
        if (data.system_status) {
            this.updateSystemStatus(data.system_status);
        }
        
        // Update logs
        if (data.system_logs) {
            this.updateSystemLogs(data.system_logs);
        }
    }
    
    updateOverviewStats(data) {
        const deviceStatus = data.device_status || {};
        const sensorData = data.sensor_data || {};
        
        // Update real-time status indicator
        document.getElementById('realtime-status').classList.remove('offline');
        document.getElementById('realtime-status').classList.add('online');
        
        // Calculate power consumption and security alerts
        let totalPower = 0, powerDeviceCount = 0;
        let hasFireAlert = false, hasRainAlert = false;
        
        // Process sensor data for energy usage and alerts
        Object.keys(sensorData).forEach(sensorKey => {
            const readings = sensorData[sensorKey];
            if (readings && readings.length > 0) {
                const latest = readings[readings.length - 1];
                
                if (sensorKey.includes('_energy_usage')) {
                    totalPower += latest.value;
                    powerDeviceCount++;
                } else if (sensorKey.includes('_fire') && latest.value > 0) {
                    hasFireAlert = true;
                } else if (sensorKey.includes('_rain') && latest.value > 0) {
                    hasRainAlert = true;
                }
            }
        });
        
        // Process device status for power consumption
        Object.keys(deviceStatus).forEach(deviceKey => {
            const status = deviceStatus[deviceKey];
            if (status && status.status) {
                // Calculate power consumption based on device status
                if (deviceKey.includes('light') && status.status.power === 'on') {
                    const brightness = status.status.brightness || 100;
                    totalPower += brightness * 0.1; // Watts
                    powerDeviceCount++;
                } else if (deviceKey.includes('switch') && status.status.state === 'on') {
                    totalPower += 5.0; // 5W for switch
                    powerDeviceCount++;
                }
            }
        });
        
        // Update power consumption UI (only if we don't have Supabase data)
        const currentPowerElement = document.getElementById('current-power');
        const avgPowerElement = document.getElementById('avg-power');
        
        if (powerDeviceCount > 0 && (!currentPowerElement.textContent.includes('W') || currentPowerElement.textContent === '-- W')) {
            currentPowerElement.textContent = `${totalPower.toFixed(1)} W`;
            document.getElementById('current-power-source').textContent = 'Real-time MQTT';
            document.getElementById('current-power-source').className = 'data-source realtime';
            
            // Average power is the same as current for real-time data
            avgPowerElement.textContent = `${totalPower.toFixed(1)} W`;
            document.getElementById('avg-power-source').textContent = 'Real-time MQTT';
            document.getElementById('avg-power-source').className = 'data-source realtime';
        }
        
        // Update security status
        const securityElement = document.getElementById('security-status');
        if (hasFireAlert || hasRainAlert) {
            securityElement.textContent = hasFireAlert ? 'CHÁY!' : 'MƯA!';
            securityElement.className = 'text-error';
        } else {
            securityElement.textContent = 'AN TOÀN';
            securityElement.className = 'text-success';
        }
    }
    
    // ========================================================================
    // DEVICE MANAGEMENT
    // ========================================================================
    
    updateDevicesGrid() {
        const grid = document.getElementById('devices-grid');
        if (!grid) {
            console.error('❌ devices-grid element not found!');
            return;
        }
        
        const totalDevices = Object.keys(this.devices).length;
        console.log(`📊 Updating devices grid. Selected room: ${this.selectedRoom}, Total devices: ${totalDevices}`);
        
        // Clear grid
        grid.innerHTML = '';
        
        if (totalDevices === 0) {
            grid.innerHTML = `
                <div class="no-devices">
                    <i class="fas fa-home" style="font-size: 3rem; color: #666; margin-bottom: 1rem;"></i>
                    <h3>Không có thiết bị nào</h3>
                    <p>Dashboard đang tải thiết bị từ database...</p>
                    <p>Hoặc thêm thiết bị mới bằng nút "Thêm thiết bị"</p>
                </div>
            `;
            console.log('📊 No devices to display');
            return;
        }
        
        let shownDevices = 0;
        
        Object.keys(this.devices).forEach(deviceKey => {
            const device = this.devices[deviceKey];
            
            // Check if device should be shown based on room filter
            let shouldShow = false;
            
            if (this.selectedRoom === 'all') {
                shouldShow = true;
            } else {
                // Check both room type and room name
                if (device.room === this.selectedRoom || 
                    device.room_display_name === this.selectedRoom ||
                    this.getRoomDisplayName(device.room) === this.selectedRoom) {
                    shouldShow = true;
                }
            }
            
            console.log(`📊 Device ${deviceKey}: room=${device.room}, shouldShow=${shouldShow}`);
            
            if (shouldShow) {
                const deviceCard = this.createDeviceCard(deviceKey, device);
                grid.appendChild(deviceCard);
                shownDevices++;
            }
        });
        
        console.log(`📊 Showing ${shownDevices} devices in grid`);
        
        // Update sensor selection indicator after grid update
        this.updateSensorSelectionIndicator();
    }
    
    createDeviceCard(deviceKey, device) {
        const card = document.createElement('div');
        card.className = 'device-card';
        card.dataset.device = deviceKey;
        
        const isOnline = this.getDeviceOnlineStatus(deviceKey);
        const deviceStatus = this.getDeviceStatus(deviceKey);
        // Use device.mac_address for sensor data lookup instead of deviceKey
        const deviceId = device.mac_address || device.id || deviceKey;
        const sensorData = this.getDeviceSensorData(deviceId);
        
        console.log(`📊 Creating card for device: ${deviceKey}, using sensor lookup ID: ${deviceId}, sensor data:`, sensorData);
        
        // Get room display name
        const roomDisplayName = device.room_display_name || this.getRoomDisplayName(device.room);
        
        card.innerHTML = `
            <div class="device-header">
                <div class="device-info">
                    <h4>${this.getDeviceDisplayName(device)}</h4>
                    <p>${roomDisplayName} • ${device.type}</p>
                </div>
                <div class="device-status ${isOnline ? 'online' : 'offline'}">
                    <i class="fas fa-circle"></i>
                    ${isOnline ? 'Online' : 'Offline'}
                </div>
            </div>
            
            <div class="device-data">
                ${this.generateSensorDataHTML(sensorData, device)}
            </div>
            
            <div class="device-controls">
                ${this.generateControlsHTML(device, deviceStatus)}
            </div>
        `;
        
        // Add click event to open modal
        card.addEventListener('click', (e) => {
            if (!e.target.closest('.device-controls')) {
                this.openDeviceModal(deviceKey, device);
            }
        });
        
        return card;
    }
    
    generateSensorDataHTML(sensorData, device) {
        if (!sensorData || Object.keys(sensorData).length === 0) {
            return '<div class="data-item"><div class="data-value">--</div><div class="data-label">No data</div></div>';
        }
        
        const deviceType = device.type;
        console.log(`📊 Generating sensor HTML for device type: ${deviceType}, data:`, sensorData);
        
        // Environmental sensor: show temperature + humidity
        if (deviceType === 'environmental_sensor' || deviceType === 'environment') {
            const tempData = sensorData.temperature;
            const humidityData = sensorData.humidity;
            
            let html = '';
            
            // Temperature
            if (tempData && tempData.length > 0) {
                const latest = tempData[tempData.length - 1];
                html += `
                    <div class="data-item">
                        <div class="data-value">${latest.value}°C</div>
                        <div class="data-label">Nhiệt độ</div>
                    </div>
                `;
            }
            
            // Humidity
            if (humidityData && humidityData.length > 0) {
                const latest = humidityData[humidityData.length - 1];
                html += `
                    <div class="data-item">
                        <div class="data-value">${latest.value}%</div>
                        <div class="data-label">Độ ẩm</div>
                    </div>
                `;
            }
            
            return html || '<div class="data-item"><div class="data-value">--</div><div class="data-label">No data</div></div>';
        }
        
        // Light control: show brightness + power status
        else if (deviceType === 'light_control' || deviceType === 'light') {
            const brightnessData = sensorData.brightness;
            
            if (brightnessData && brightnessData.length > 0) {
                const latest = brightnessData[brightnessData.length - 1];
                const powerStatus = latest.value > 0 ? 'Bật' : 'Tắt';
                
                return `
                    <div class="data-item">
                        <div class="data-value">${latest.value}%</div>
                        <div class="data-label">Độ sáng</div>
                    </div>
                    <div class="data-item">
                        <div class="data-value">${powerStatus}</div>
                        <div class="data-label">Trạng thái</div>
                    </div>
                `;
            }
            
            return '<div class="data-item"><div class="data-value">--</div><div class="data-label">No data</div></div>';
        }
        
        // Smart switch: show status of 3 switches
        else if (deviceType === 'smart_switch' || deviceType === 'switch') {
            let html = '';
            const deviceId = device.mac_address || device.id;
            
            console.log(`🔌 Processing switch device: ${deviceId}, available data keys:`, Object.keys(sensorData));
            
            // Look for switch data 
            for (let i = 1; i <= 3; i++) {
                const switchKey = `switch_${i}`;
                let switchData = sensorData[switchKey];
                
                console.log(`🔌 Looking for switch ${i} with key "${switchKey}", found:`, switchData ? switchData.length + ' readings' : 'null');
                
                if (switchData && switchData.length > 0) {
                    console.log(`🔌 Switch ${i} data sample:`, switchData[0]);
                } else {
                    console.log(`🔌 No data for switch ${i}, checking historical data...`);
                    const fullSwitchKey = `${deviceId}_switch_${i}`;
                    if (this.historicalSensorData && this.historicalSensorData[fullSwitchKey]) {
                        switchData = this.historicalSensorData[fullSwitchKey];
                        console.log(`🔌 Found historical switch data for switch ${i}:`, switchData.length, 'readings');
                    }
                }
                
                if (switchData && switchData.length > 0) {
                    const latest = switchData[switchData.length - 1];
                    const status = latest.value === 1 ? 'Bật' : 'Tắt';
                    
                    html += `
                        <div class="data-item">
                            <div class="data-value">${status}</div>
                            <div class="data-label">Công tắc ${i}</div>
                        </div>
                    `;
                    console.log(`🔌 Switch ${i} status: ${status} (value: ${latest.value})`);
                } else {
                    console.log(`🔌 No data found for switch ${i}`);
                }
            }
            
            return html || '<div class="data-item"><div class="data-value">--</div><div class="data-label">No data</div></div>';
        }
        
        // Generic fallback for other device types
        else {
            return Object.keys(sensorData).map(sensorType => {
                const readings = sensorData[sensorType];
                if (readings && readings.length > 0) {
                    const latest = readings[readings.length - 1];
                    return `
                        <div class="data-item">
                            <div class="data-value">${this.formatSensorValue(sensorType, latest.value)}</div>
                            <div class="data-label">${this.getSensorDisplayName(sensorType)}</div>
                        </div>
                    `;
                }
                return '';
            }).join('');
        }
    }
    
    generateControlsHTML(device, deviceStatus) {
    const controls = [];
    const macAddress = device.mac_address;

    if (device.type === 'light' || device.type === 'light_control') {
        const isOn = deviceStatus === 'on';
        controls.push(`
            <label class="switch">
                <input type="checkbox" ${isOn ? 'checked' : ''} onchange="dashboard.sendDeviceCommand('${macAddress}', this.checked ? 'on' : 'off')">
                <span class="slider round"></span>
            </label>
        `);
    } else if (device.type === 'curtain') {
        controls.push(`
            <button class="control-btn" 
                    onclick="dashboard.sendDeviceCommand('${macAddress}', 'open')">
                <i class="fas fa-arrow-up"></i>
                Mở
            </button>
            <button class="control-btn" 
                    onclick="dashboard.sendDeviceCommand('${macAddress}', 'close')">
                <i class="fas fa-arrow-down"></i>
                Đóng
            </button>
        `);
    } else if (device.type === 'switch') {
        for (let i = 1; i <= 3; i++) {
            const isOn = deviceStatus?.[`switch_${i}`] === 'on';
            controls.push(`
                <div class="switch-item">
                    <label class="switch">
                        <input type="checkbox" ${isOn ? 'checked' : ''} onchange="dashboard.sendDeviceCommand('${macAddress}', 'switch_${i}', { state: this.checked ? 'on' : 'off' })">
                        <span class="slider round"></span>
                    </label>
                    <div class="switch-label">Công tắc ${i}</div>
                </div>
            `);
        }
    }

    // Common control
    controls.push(`
        <button class="control-btn" 
                onclick="dashboard.openDeviceModal('${macAddress}', ${JSON.stringify(device).replace(/"/g, '&quot;')})">
            <i class="fas fa-cog"></i>
            Chi tiết
        </button>
    `);

    return controls.join('');
}

    
    // ========================================================================
    // DEVICE CONTROL
    // ========================================================================
    
    sendDeviceCommand(macAddress, command, params = {}) {
        if (!this.isConnected) {
            this.showNotification('Không có kết nối đến server', 'error');
            return;
        }
        
        console.log(`🎮 Sending command: ${command} to device ${macAddress}`);
        
        this.socket.emit('send_command', {
            mac_address: macAddress,
            command: command,
            params: params
        });
        
        this.showNotification(`Đã gửi lệnh ${command} đến thiết bị ${macAddress}`, 'info');
    }
    
    handleCommandResult(result) {
        console.log('📨 Command result:', result);
        
        if (result.success) {
            this.showNotification(`✅ ${result.message}`, 'success');
        } else {
            this.showNotification(`❌ ${result.message}`, 'error');
        }
    }
    
    // ========================================================================
    // ADD DEVICE MODAL
    // ========================================================================
    
    openAddDeviceModal() {
        const modal = document.getElementById('addDeviceModal');
        const form = document.getElementById('add-device-form');
        
        // Reset form
        form.reset();
        
        // Show modal
        modal.style.display = 'block';
        
        // Focus on MAC address input
        document.getElementById('device-mac').focus();
    }
    
    closeAddDeviceModal() {
        const modal = document.getElementById('addDeviceModal');
        const form = document.getElementById('add-device-form');
        
        // Reset form
        form.reset();
        
        // Hide modal
        modal.style.display = 'none';
    }
    
    async handleAddDevice(event) {
        const form = event.target;
        const formData = new FormData(form);
        const submitBtn = form.querySelector('.btn-submit');
        
        // Get form data
        const deviceData = {
            mac_address: formData.get('mac_address').toUpperCase(),
            name: formData.get('name'),
            device_type: formData.get('device_type'),
            room: formData.get('room'),
            manufacturer: formData.get('manufacturer') || 'Unknown',
            model: formData.get('model') || 'Unknown'
        };
        
        // Validate MAC address format
        const macPattern = /^[0-9A-F]{2}:[0-9A-F]{2}:[0-9A-F]{2}:[0-9A-F]{2}:[0-9A-F]{2}:[0-9A-F]{2}$/;
        if (!macPattern.test(deviceData.mac_address)) {
            this.showNotification('MAC address không đúng định dạng AA:BB:CC:DD:EE:FF', 'error');
            return;
        }
        
        // Show loading state
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Đang thêm...';
        
        try {
            // Send request to backend
            const response = await fetch('/api/devices/add', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify(deviceData)
            });
            
            const result = await response.json();
            
            if (response.ok && result.success) {
                this.showNotification(`✅ Đã thêm thiết bị ${deviceData.name}`, 'success');
                this.closeAddDeviceModal();
                
                // Refresh devices grid
                await this.loadSupabaseData();
                
                // Log success
                console.log('📱 Device added successfully:', result.device);
                
            } else {
                this.showNotification(`❌ ${result.message || 'Lỗi thêm thiết bị'}`, 'error');
            }
            
        } catch (error) {
            console.error('❌ Error adding device:', error);
            this.showNotification('❌ Lỗi kết nối đến server', 'error');
        } finally {
            // Reset button state
            submitBtn.disabled = false;
            submitBtn.innerHTML = '<i class="fas fa-plus"></i> Thêm thiết bị';
        }
    }
    
    // ========================================================================
    // MANAGE ROOMS & DEVICES
    // ========================================================================
    
    openManageRoomsModal() {
        console.log('🔄 Opening manage rooms modal...');
        
        try {
            const modal = document.getElementById('manageRoomsModal');
            
            if (!modal) {
                console.error('❌ manageRoomsModal not found in DOM');
                this.showNotification('Lỗi: Không tìm thấy modal quản lý phòng', 'error');
                return;
            }
            
            // Note: Removed loading notification to reduce spam
            
            // Load current rooms and devices
            this.loadRoomsAndDevices()
                .then(() => {
                    console.log('✅ Rooms and devices loaded successfully');
                    // Show modal
                    modal.style.display = 'block';
                })
                .catch(error => {
                    console.error('❌ Error loading rooms and devices:', error);
                    this.showNotification('Lỗi tải dữ liệu phòng và thiết bị', 'error');
                });
            
        } catch (error) {
            console.error('❌ Error in openManageRoomsModal:', error);
            this.showNotification('Lỗi mở modal quản lý phòng', 'error');
        }
    }
    
    closeManageRoomsModal() {
        const modal = document.getElementById('manageRoomsModal');
        const form = document.getElementById('add-room-form');
        
        // Reset form
        form.reset();
        
        // Hide modal
        modal.style.display = 'none';
    }
    
    async loadRoomsAndDevices() {
        try {
            // Load rooms from Supabase
            const roomsResponse = await fetch('/api/supabase/rooms');
            const rooms = await roomsResponse.json();
            
            // Load devices from Supabase
            const devicesResponse = await fetch('/api/supabase/devices');
            const devices = await devicesResponse.json();
            
            // Update UI
            this.updateRoomsList(rooms);
            this.updateDevicesManagement(devices);
            
            // Load blacklist
            this.loadBlacklist();
            
        } catch (error) {
            console.error('Error loading rooms and devices:', error);
            this.showNotification('Lỗi tải dữ liệu phòng và thiết bị', 'error');
        }
    }
    
    updateRoomsList(rooms) {
        const container = document.getElementById('rooms-list');
        
        if (!rooms || rooms.length === 0) {
            container.innerHTML = '<p>Chưa có phòng nào được tạo.</p>';
            return;
        }
        
        container.innerHTML = rooms.map(room => `
            <div class="room-item">
                <div class="room-info">
                    <h5>${room.name}</h5>
                    <p>Loại: ${this.getRoomDisplayName(room.type)} • ${room.device_count || 0} thiết bị</p>
                </div>
                <div class="room-actions">
                    <button class="btn-danger" onclick="dashboard.confirmDeleteRoom('${room.id}', '${room.name}')">
                        <i class="fas fa-trash"></i>
                        Xóa
                    </button>
                </div>
            </div>
        `).join('');
    }
    
    updateDevicesManagement(devices) {
        const container = document.getElementById('devices-management');
        
        if (!devices || devices.length === 0) {
            container.innerHTML = '<p>Chưa có thiết bị nào.</p>';
            return;
        }
        
        container.innerHTML = devices.map(device => `
            <div class="device-manage-item">
                <div class="device-manage-info">
                    <h6>${device.name}</h6>
                    <p>MAC: ${device.mac_address} • ${device.device_type} • ${device.room_name || 'Không có phòng'}</p>
                </div>
                <div class="device-manage-actions">
                    <button class="btn-danger" onclick="dashboard.confirmDeleteDevice('${device.mac_address}', '${device.name}')">
                        <i class="fas fa-trash"></i>
                        Xóa
                    </button>
                </div>
            </div>
        `).join('');
    }
    
    async handleAddRoom(event) {
        const form = event.target;
        const formData = new FormData(form);
        const submitBtn = form.querySelector('.btn-submit');
        
        const roomData = {
            name: formData.get('name'),
            type: formData.get('type'),
            description: `${formData.get('name')} - ${this.getRoomDisplayName(formData.get('type'))}`
        };
        
        // Show loading state
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Đang thêm...';
        
        try {
            const response = await fetch('/api/rooms/add', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify(roomData)
            });
            
            const result = await response.json();
            
            if (response.ok && result.success) {
                this.showNotification(`✅ Đã thêm phòng ${roomData.name}`, 'success');
                
                // Reset form
                form.reset();
                
                // Reload rooms list
                this.loadRoomsAndDevices();
                
                // Update room filter buttons
                this.updateRoomFilterButtons();
                
            } else {
                this.showNotification(`❌ ${result.message || 'Lỗi thêm phòng'}`, 'error');
            }
            
        } catch (error) {
            console.error('❌ Error adding room:', error);
            this.showNotification('❌ Lỗi kết nối đến server', 'error');
        } finally {
            // Reset button state
            submitBtn.disabled = false;
            submitBtn.innerHTML = '<i class="fas fa-plus"></i> Thêm';
        }
    }
    
    // ========================================================================
    // CONFIRMATION DIALOGS
    // ========================================================================
    
    showConfirmModal(title, message, onConfirm) {
        const modal = document.getElementById('confirmModal');
        const titleEl = document.getElementById('confirm-title');
        const messageEl = document.getElementById('confirm-message');
        const okBtn = document.getElementById('confirm-ok');
        
        titleEl.textContent = title;
        messageEl.textContent = message;
        
        // Remove old listeners and add new one
        okBtn.replaceWith(okBtn.cloneNode(true));
        document.getElementById('confirm-ok').addEventListener('click', () => {
            this.hideConfirmModal();
            onConfirm();
        });
        
        modal.style.display = 'block';
    }
    
    hideConfirmModal() {
        document.getElementById('confirmModal').style.display = 'none';
    }
    
    confirmDeleteRoom(roomId, roomName) {
        this.showConfirmModal(
            'Xóa phòng',
            `Bạn có chắc chắn muốn xóa phòng "${roomName}"? Tất cả thiết bị trong phòng sẽ được chuyển về "Không có phòng".`,
            () => this.deleteRoom(roomId)
        );
    }
    
    confirmDeleteDevice(macAddress, deviceName) {
        this.showConfirmModal(
            'Xóa thiết bị',
            `Bạn có chắc chắn muốn xóa thiết bị "${deviceName}" (${macAddress})? Hành động này không thể hoàn tác.`,
            () => this.deleteDevice(macAddress)
        );
    }
    
    async deleteRoom(roomId) {
        const requestKey = `delete_room_${roomId}`;
        
        // Prevent duplicate requests
        if (this.pendingRequests.has(requestKey)) {
            console.log('Delete room request already pending');
            return;
        }
        
        this.pendingRequests.add(requestKey);
        
        try {
            this.showNotification('Đang xóa phòng...', 'info');
            
            const response = await fetch(`/api/rooms/${roomId}`, {
                method: 'DELETE'
            });
            
            const result = await response.json();
            
            if (response.ok && result.success) {
                this.showNotification('✅ Đã xóa phòng thành công', 'success');
                
                // Reload data efficiently
                await this.loadRoomsAndDevices();
                this.updateRoomFilterButtons();
                // Don't call loadSupabaseData here as loadRoomsAndDevices already updates the data
                
            } else {
                this.showNotification(`❌ ${result.message || 'Lỗi xóa phòng'}`, 'error');
            }
            
        } catch (error) {
            console.error('❌ Error deleting room:', error);
            this.showNotification('❌ Lỗi kết nối đến server', 'error');
        } finally {
            this.pendingRequests.delete(requestKey);
        }
    }
    
    async deleteDevice(macAddress) {
        const requestKey = `delete_device_${macAddress}`;
        
        // Prevent duplicate requests
        if (this.pendingRequests.has(requestKey)) {
            console.log('Delete device request already pending');
            return;
        }
        
        this.pendingRequests.add(requestKey);
        
        try {
            this.showNotification('Đang xóa thiết bị...', 'info');
            
            const response = await fetch(`/api/devices/${macAddress}`, {
                method: 'DELETE'
            });
            
            const result = await response.json();
            
            if (response.ok && result.success) {
                this.showNotification('✅ Đã xóa thiết bị thành công', 'success');
                
                // Close device modal if open
                document.getElementById('deviceModal').style.display = 'none';
                
                // Remove device from ALL local caches immediately
                const deviceKeysToRemove = [];
                Object.keys(this.devices).forEach(key => {
                    const device = this.devices[key];
                    if (device.mac_address === macAddress) {
                        deviceKeysToRemove.push(key);
                    }
                });
                
                deviceKeysToRemove.forEach(key => {
                    console.log(`🗑️ Removing device from cache: ${key}`);
                    delete this.devices[key];
                });
                
                // Also remove from Supabase devices cache if exists
                if (this.supabaseDevices) {
                    this.supabaseDevices = this.supabaseDevices.filter(device => 
                        device.mac_address !== macAddress
                    );
                    console.log(`🗑️ Removed from Supabase cache: ${macAddress}`);
                }
                
                // Clear sensor data cache to force reload
                this.sensorDataCache = null;
                this.sensorDataCacheTime = 0;
                
                // IMPORTANT: Reload data from database after successful deletion
                console.log('✅ Device deleted successfully - reloading from database...');
                
                // Force reload all data from database to ensure consistency
                this.loadSupabaseData();  // Reload devices from database
                this.loadInitialData();   // Reload dashboard data
                
                // Update UI after reloading data
                setTimeout(() => {
                    this.updateDevicesGrid();
                    this.updateRoomFilterButtons(); 
                    this.updateChartsData();
                    console.log('🔄 Dashboard refreshed from database');
                }, 500);
                
            } else {
                this.showNotification(`❌ ${result.message || 'Lỗi xóa thiết bị'}`, 'error');
            }
            
        } catch (error) {
            console.error('❌ Error deleting device:', error);
            this.showNotification('❌ Lỗi kết nối đến server', 'error');
        } finally {
            this.pendingRequests.delete(requestKey);
        }
    }
    
    // Add debounced function for loading Supabase data
    debouncedLoadSupabaseData() {
        if (this.loadSupabaseTimeout) {
            clearTimeout(this.loadSupabaseTimeout);
        }
        
        this.loadSupabaseTimeout = setTimeout(() => {
            this.loadSupabaseData();
        }, 1000); // Wait 1 second before loading
    }
    
    // ========================================================================
    // MODAL
    // ========================================================================
    
    openDeviceModal(deviceKey, deviceData = null) {
        const modal = document.getElementById('deviceModal');
        const title = document.getElementById('modal-device-title');
        const controls = document.getElementById('device-controls');
        const data = document.getElementById('device-data');
        
        // Get device data from parameter or from this.devices
        const device = deviceData || this.devices[deviceKey];
        if (!device) {
            this.showNotification('Không tìm thấy thông tin thiết bị', 'error');
            return;
        }
        
        // Simple Schema - get room display name
        const roomDisplayName = device.room_display_name || 'Không rõ';
        
        title.textContent = `${this.getDeviceDisplayName(device)} - ${roomDisplayName}`;
        
        // Generate detailed controls
        controls.innerHTML = this.generateDetailedControlsHTML(device);
        
        // Generate real-time data display
        data.innerHTML = this.generateDetailedDataHTML(deviceKey);
        
        // Add delete device button
        controls.innerHTML += `
            <div style="border-top: 1px solid var(--border-color); margin-top: 2rem; padding-top: 1rem;">
                <button class="device-delete-btn" onclick="dashboard.confirmDeleteDevice('${device.mac_address}', '${this.getDeviceDisplayName(device)}')">
                    <i class="fas fa-trash"></i>
                    Xóa thiết bị
                </button>
            </div>
        `;
        
        modal.style.display = 'block';
    }
    
    generateDetailedControlsHTML(device) {
        const macAddress = device.mac_address;
        const controls = [];
        
        controls.push(`<h4><i class="fas fa-gamepad"></i> Điều khiển thiết bị</h4>`);
        
        if (device.type === 'light') {
            controls.push(`
                <div class="control-group">
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'on')">
                        <i class="fas fa-lightbulb"></i>
                        Bật đèn
                    </button>
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'off')">
                        <i class="fas fa-lightbulb"></i>
                        Tắt đèn
                    </button>
                </div>
                <div class="control-group">
                    <label>Độ sáng:</label>
                    <input type="range" id="brightness-${macAddress}" min="0" max="100" value="50" 
                           onchange="dashboard.sendDeviceCommand('${macAddress}', 'dim', {level: this.value})">
                    <span id="brightness-value-${macAddress}">50%</span>
                </div>
            `);
        } else if (device.type === 'switch') {
            controls.push(`
                <div class="control-group">
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'on')">
                        <i class="fas fa-power-off"></i>
                        Bật
                    </button>
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'off')">
                        <i class="fas fa-power-off"></i>
                        Tắt
                    </button>
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'toggle')">
                        <i class="fas fa-exchange-alt"></i>
                        Chuyển đổi
                    </button>
                </div>
            `);
        } else if (device.type === 'sensor') {
            controls.push(`
                <div class="control-group">
                    <button class="control-btn large" onclick="dashboard.selectSensorAsDataSource('${macAddress}', '${device.name}')">
                        <i class="fas fa-chart-line"></i>
                        Chọn làm nguồn dữ liệu
                    </button>
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'calibrate')">
                        <i class="fas fa-tools"></i>
                        Hiệu chỉnh
                    </button>
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'reset')">
                        <i class="fas fa-redo"></i>
                        Đặt lại
                    </button>
                </div>
            `);
        } else if (device.type === 'door') {
            controls.push(`
                <div class="control-group">
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'lock')">
                        <i class="fas fa-lock"></i>
                        Khóa
                    </button>
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'unlock')">
                        <i class="fas fa-unlock"></i>
                        Mở khóa
                    </button>
                </div>
            `);
        } else if (device.type === 'alarm') {
            controls.push(`
                <div class="control-group">
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'arm')">
                        <i class="fas fa-shield-alt"></i>
                        Bật báo động
                    </button>
                    <button class="control-btn large" onclick="dashboard.sendDeviceCommand('${macAddress}', 'disarm')">
                        <i class="fas fa-shield-alt"></i>
                        Tắt báo động
                    </button>
                </div>
            `);
        } else {
            controls.push(`
                <div class="control-group">
                    <p>Không có điều khiển đặc biệt cho loại thiết bị này.</p>
                </div>
            `);
        }
        
        return `
            <div class="detailed-controls">
                ${controls.join('')}
            </div>
        `;
    }
    
    generateDetailedDataHTML(deviceKey) {
        const device = this.devices[deviceKey];
        if (!device) return '<p>Không tìm thấy thông tin thiết bị</p>';
        
        // Simple Schema properties
        const macAddress = device.mac_address || deviceKey;
        const deviceName = device.name || this.getDeviceDisplayName(device);
        const roomName = device.room_display_name || 'Không rõ';
        
        // Get sensor data
        const deviceId = device.mac_address || device.id || deviceKey;
        const sensorData = this.getDeviceSensorData(deviceId);
        const sensorDataHTML = this.generateSensorDataHTML(sensorData, device);
        
        return `
            <div class="detailed-data">
                <div class="device-info-section">
                    <h4><i class="fas fa-info-circle"></i> Thông tin thiết bị</h4>
                    <div class="info-grid">
                        <div class="info-item">
                            <label>Tên thiết bị:</label>
                            <span>${deviceName}</span>
                        </div>
                        <div class="info-item">
                            <label>MAC Address:</label>
                            <span class="mac-address">${macAddress}</span>
                        </div>
                        <div class="info-item">
                            <label>Loại thiết bị:</label>
                            <span>${device.type}</span>
                        </div>
                        <div class="info-item">
                            <label>Phòng:</label>
                            <span>${roomName}</span>
                        </div>
                        <div class="info-item">
                            <label>Trạng thái:</label>
                            <span class="status-indicator ${this.getDeviceOnlineStatus(deviceKey) ? 'online' : 'offline'}">
                                ${this.getDeviceOnlineStatus(deviceKey) ? 'Trực tuyến' : 'Ngoại tuyến'}
                            </span>
                        </div>
                    </div>
                </div>
                
                <div class="sensor-data-section">
                    <h4><i class="fas fa-chart-line"></i> Dữ liệu sensor</h4>
                    <div class="sensor-data-grid">
                        ${sensorDataHTML || '<p>Không có dữ liệu sensor</p>'}
                    </div>
                </div>
            </div>
        `;
    }
    
    // ========================================================================
    // CHARTS UPDATE
    // ========================================================================
    
    updateChartsData() {
        this.updateTemperatureHumidityChart();
        this.updateRoomDistributionChart();
    }
    
    updateTemperatureHumidityChart() {
        // Implementation for updating temperature/humidity chart
        // This would collect recent sensor data and update the chart
    }

    updateRoomDistributionChart() {
        try {
            if (!this.charts.roomDistribution) {
                console.log('⚠️ Room distribution chart not initialized');
                return;
            }
            
            const roomCounts = {};
            
            // Count devices by room from Simple Schema
            if (this.supabaseDevices && this.supabaseDevices.length > 0) {
                this.supabaseDevices.forEach(device => {
                    const roomName = device.room_name || 'Không có phòng';  // Simple Schema
                    roomCounts[roomName] = (roomCounts[roomName] || 0) + 1;
                });
            } else {
                // Fallback to local devices
                Object.values(this.devices).forEach(device => {
                    const roomName = device.room_display_name || this.getRoomDisplayName(device.room) || 'Không có phòng';
                    roomCounts[roomName] = (roomCounts[roomName] || 0) + 1;
                });
            }
            
            const labels = Object.keys(roomCounts);
            const data = Object.values(roomCounts);
            
            console.log('📊 Updating room distribution chart:', { labels, data });
            
            if (labels.length === 0) {
                // Show "No data" state
                this.charts.roomDistribution.data.labels = ['Không có dữ liệu'];
                this.charts.roomDistribution.data.datasets[0].data = [1];
                this.charts.roomDistribution.data.datasets[0].backgroundColor = ['#6b7280'];
            } else {
                this.charts.roomDistribution.data.labels = labels;
                this.charts.roomDistribution.data.datasets[0].data = data;
                // Reset colors for actual data
                this.charts.roomDistribution.data.datasets[0].backgroundColor = [
                    '#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4'
                ];
            }
            
            this.charts.roomDistribution.update();
            
        } catch (error) {
            console.error('❌ Error updating room distribution chart:', error);
        }
    }

    // ========================================================================
    // REAL-TIME UPDATES
    // ========================================================================
    
    updateSensorData(data) {
        console.log('📊 Sensor data update:', data);
        
        // Update device card if visible
        const deviceCard = document.querySelector(`[data-device="${data.device}"]`);
        if (deviceCard) {
            // Update sensor values in the card
            this.updateCardSensorData(deviceCard, data);
        }
        
        // Update charts
        this.updateChartsWithNewData(data);
        
        // Update overview stats
        this.updateOverviewStats({ sensor_data: { [data.device]: [data] } });
    }
    
    updateDeviceStatus(data) {
        console.log('🔌 Device status update:', data);
        
        const deviceCard = document.querySelector(`[data-device="${data.device}"]`);
        if (deviceCard) {
            this.updateCardStatus(deviceCard, data);
        }
    }
    
    addNewDevice(device) {
        console.log('🆕 New device discovered:', device);
        this.showNotification(`Phát hiện thiết bị mới: ${device.type} ${device.mac_address}`, 'info');
        
        // Add to devices list and refresh grid - Simple Schema uses MAC address as key
        const deviceKey = device.mac_address;
        this.devices[deviceKey] = device;
        this.updateDevicesGrid();
        this.updateRoomFilterButtons();
        this.updateChartsData();
    }

    // ========================================================================
    // SYSTEM STATUS & LOGS
    // ========================================================================
    
    updateSystemStatus(status) {
        // Update MQTT status indicators
        const localStatus = document.getElementById('local-status');
        const cloudStatus = document.getElementById('cloud-status');
        const deviceCount = document.getElementById('device-count-value');
        
        if (localStatus && cloudStatus && deviceCount) {
            const localIndicator = localStatus.querySelector('.status-indicator');
            const cloudIndicator = cloudStatus.querySelector('.status-indicator');
            
            if (localIndicator) localIndicator.className = `status-indicator ${status.local_mqtt ? 'online' : 'offline'}`;
            if (cloudIndicator) cloudIndicator.className = `status-indicator ${status.cloud_mqtt ? 'online' : 'offline'}`;
            
            // Only update device count if not already set by Supabase data
            console.log(`🔧 updateSystemStatus: status.total_devices=${status.total_devices}, current count="${deviceCount.textContent}"`);
            if (status.total_devices !== undefined && deviceCount.textContent === '0') {
                deviceCount.textContent = status.total_devices;
                console.log(`🔧 Updated device count to: ${status.total_devices}`);
            }
        }
    }
    
    updateSystemLogs(logs) {
        const container = document.getElementById('logs-container');
        if (container) {
            container.innerHTML = '';
            logs.forEach(log => {
                this.addSystemLog(log);
            });
        }
    }
    
    addSystemLog(log) {
        const container = document.getElementById('logs-container');
        if (!container) return;
        
        const logElement = document.createElement('div');
        logElement.className = 'log-entry';
        
        const timestamp = new Date(log.timestamp).toLocaleTimeString('vi-VN');
        
        logElement.innerHTML = `
            <div class="log-timestamp">${timestamp}</div>
            <div class="log-level ${log.level}">${log.level}</div>
            <div class="log-message">${log.message}</div>
        `;
        
        container.insertBefore(logElement, container.firstChild);
        
        // Keep only last 50 logs
        while (container.children.length > 50) {
            container.removeChild(container.lastChild);
        }
    }

    // ========================================================================
    // FILTERING & NAVIGATION
    // ========================================================================
    
    filterDevicesByRoom(room) {
        console.log('🔍 Filtering devices by room:', room);
        
        this.selectedRoom = room;
        
        // Update filter buttons
        document.querySelectorAll('.filter-btn').forEach(btn => {
            btn.classList.remove('active');
        });
        
        // Find the button by room type or display name
        const roomButton = document.querySelector(`[data-room="${room}"]`);
        if (roomButton) {
            roomButton.classList.add('active');
        }
        
        // Update devices grid
        this.updateDevicesGrid();
        
        // Log how many devices are shown
        const visibleDevices = document.querySelectorAll('.device-card').length;
        console.log(`🔍 Showing ${visibleDevices} devices for room: ${room}`);
    }
    
    updateRoomFilterButtons() {
        console.log('🏠 updateRoomFilterButtons called');
        
        const roomFilter = document.querySelector('.room-filter');
        if (!roomFilter) {
            console.log('❌ Room filter element not found');
            return;
        }
        
        // Collect all unique rooms from devices
        const roomsSet = new Set();
        Object.values(this.devices).forEach(device => {
            if (device.room_display_name) {
                roomsSet.add(device.room_display_name);
            } else if (device.room) {
                roomsSet.add(this.getRoomDisplayName(device.room));
            }
        });
        
        // Convert to array and sort
        const roomNames = Array.from(roomsSet).sort();
        
        console.log('🏠 Available rooms from devices:', roomNames);
        
        // Clear existing buttons except "Tất cả"
        const allButton = roomFilter.querySelector('[data-room="all"]');
        if (!allButton) {
            console.log('❌ All button not found');
            return;
        }
        
        roomFilter.innerHTML = '';
        roomFilter.appendChild(allButton);
        
        // Add dynamic room buttons
        roomNames.forEach(roomName => {
            const button = document.createElement('button');
            button.className = 'filter-btn';
            button.setAttribute('data-room', roomName);
            button.textContent = roomName;
            button.addEventListener('click', (e) => {
                this.filterDevicesByRoom(roomName);
            });
            roomFilter.appendChild(button);
        });
        
        console.log('🏠 Room filter buttons updated with', roomNames.length, 'rooms');
    }

    // ========================================================================
    // UTILITY FUNCTIONS
    // ========================================================================
    
    getDeviceOnlineStatus(deviceKey) {
        // Implementation to check if device is online
        return true; // Placeholder
    }
    
    getDeviceStatus(deviceKey) {
        // Get device status from devices object
        if (this.devices && this.devices[deviceKey]) {
            const device = this.devices[deviceKey];
            return {
                is_online: device.is_online,
                last_seen: device.last_seen,
                power: device.power || 'unknown',
                brightness: device.brightness || null,
                mode: device.mode || null
            };
        }
        
        console.log(`📊 No status data available for device ${deviceKey}`);
        return {
            is_online: false,
            last_seen: null,
            power: 'unknown'
        };
    }
    
    getDeviceSensorData(deviceKey) {
        // Get sensor data for specific device using MAC address
        const deviceSensorData = {};
        
        if (!this.historicalSensorData || Object.keys(this.historicalSensorData).length === 0) {
            console.log(`📊 No historical sensor data available for device ${deviceKey}`);
            return deviceSensorData;
        }
        
        // Look for sensor data keys that match this device's MAC address
        Object.keys(this.historicalSensorData).forEach(sensorKey => {
            // Sensor key format: "{mac_address}_{sensor_type}"
            // Handle device IDs that may contain underscores like "ENV_001"
            if (sensorKey.startsWith(deviceKey + '_')) {
                const sensorType = sensorKey.substring(deviceKey.length + 1);
                const readings = this.historicalSensorData[sensorKey];
                
                if (readings && readings.length > 0 && sensorType) {
                    if (!deviceSensorData[sensorType]) {
                        deviceSensorData[sensorType] = [];
                    }
                    deviceSensorData[sensorType] = readings;
                    console.log(`📊 Found sensor data: ${sensorKey} -> ${sensorType} (${readings.length} readings)`);
                }
            }
        });
        
        console.log(`📊 Sensor data for device ${deviceKey}:`, deviceSensorData);
        return deviceSensorData;
    }
    
    getDeviceDisplayName(device) {
        // Simple Schema: Devices already have clean names from database
        if (device.name && device.name.trim()) {
            return device.name;
        }
        
        // Fallback: create name from type and room (shouldn't happen with simple schema)
        const typeNames = {
            'light': 'Đèn',
            'fan': 'Quạt', 
            'sensor': 'Cảm biến',
            'curtain': 'Rèm cửa',
            'camera': 'Camera',
            'lock': 'Khóa cửa',
            'switch': 'Công tắc'
        };
        
        const typeName = typeNames[device.type] || device.type;
        const roomName = device.room_display_name || this.getRoomDisplayName(device.room);
        
        if (roomName && roomName !== 'Không rõ') {
            return `${typeName} ${roomName}`;
        }
        
        return typeName;
    }
    
    getRoomDisplayName(room) {
        // If room is a device object, get room from it
        if (typeof room === 'object' && room.room_display_name) {
            return room.room_display_name;
        }
        
        // Simple Schema room mapping
        const roomNames = {
            'living_room': 'Phòng khách',
            'kitchen': 'Nhà bếp', 
            'bedroom': 'Phòng ngủ',
            'bathroom': 'Phòng tắm',
            'study': 'Phòng làm việc',
            'garden': 'Sân vườn',
            'unknown': 'Không rõ'
        };
        return roomNames[room] || room || 'Không rõ';
    }
    
    getSensorDisplayName(sensorType) {
        const sensorNames = {
            'temperature': 'Nhiệt độ',
            'humidity': 'Độ ẩm',
            'light': 'Ánh sáng',
            'energy_usage': 'Điện năng tiêu thụ',
            'power': 'Công suất',
            'energy': 'Năng lượng',
            'motion': 'Chuyển động',
            'fire': 'Cháy',
            'rain': 'Mưa'
        };
        return sensorNames[sensorType] || sensorType;
    }
    
    formatSensorValue(sensorType, value) {
        switch (sensorType) {
            case 'temperature':
                return `${value.toFixed(1)}°C`;
            case 'humidity':
                return `${value.toFixed(1)}%`;
            case 'light':
                return `${value.toFixed(0)} lux`;
            case 'energy_usage':
                return `${value.toFixed(1)} W`;
            case 'power':
                return `${value.toFixed(1)} W`;
            case 'energy':
                return `${value.toFixed(2)} kWh`;
            case 'motion':
            case 'fire':
            case 'rain':
                return value > 0 ? 'Có' : 'Không';
            default:
                return value.toString();
        }
    }

    // ========================================================================
    // UI HELPERS
    // ========================================================================
    
    showLoading() {
        const loading = document.getElementById('loading');
        if (loading) {
            loading.style.display = 'flex';
        }
    }
    
    hideLoading() {
        console.log('🔄 Attempting to hide loading screen...');
        const loading = document.getElementById('loading');
        
        if (loading) {
            console.log('✅ Loading element found, hiding...');
            loading.style.display = 'none';
            loading.style.visibility = 'hidden';
            console.log('✅ Loading screen hidden successfully');
        } else {
            console.error('❌ Loading element not found!');
        }
        
        // Ensure main content is visible
        const mainContent = document.querySelector('.main-content');
        if (mainContent) {
            mainContent.style.display = 'block';
            mainContent.style.visibility = 'visible';
            console.log('✅ Main content made visible');
        } else {
            console.error('❌ Main content not found!');
        }
    }
    
    forceHideLoading() {
        console.log('🚨 FORCE HIDING loading screen...');
        
        // Try multiple methods to hide loading
        const loading = document.getElementById('loading');
        if (loading) {
            loading.style.display = 'none !important';
            loading.style.visibility = 'hidden !important';
            loading.style.opacity = '0';
            loading.style.zIndex = '-1';
            loading.classList.add('hidden');
            loading.remove(); // Remove completely as last resort
            console.log('🚨 Loading screen forcefully removed');
        }
        
        // Show main content aggressively  
        const mainContent = document.querySelector('.main-content');
        if (mainContent) {
            mainContent.style.display = 'block !important';
            mainContent.style.visibility = 'visible !important';
            mainContent.style.opacity = '1';
        }
        
        // Show notification
        this.showNotification('Dashboard đã sẵn sàng sử dụng', 'success');
    }
    
    showNotification(message, type = 'info') {
        const notification = document.getElementById('notification');
        const notificationText = document.getElementById('notification-text');
        const notificationIcon = notification ? notification.querySelector('i') : null;
        
        if (!notification || !notificationText) return;
        
        notificationText.textContent = message;
        
        // Reset classes
        notification.className = 'notification';
        
        // Set icon and style based on type
        if (notificationIcon) {
            switch (type) {
                case 'success':
                    notification.classList.add('success');
                    notificationIcon.className = 'fas fa-check-circle';
                    break;
                case 'error':
                    notification.classList.add('error');
                    notificationIcon.className = 'fas fa-exclamation-circle';
                    break;
                case 'warning':
                    notification.classList.add('warning');
                    notificationIcon.className = 'fas fa-exclamation-triangle';
                    break;
                default:
                    notification.classList.add('info');
                    notificationIcon.className = 'fas fa-info-circle';
            }
        }
        
        notification.classList.add('show');
        
        // Auto hide after 5 seconds
        setTimeout(() => {
            this.hideNotification();
        }, 5000);
    }
    
    hideNotification() {
        const notification = document.getElementById('notification');
        if (notification) {
            notification.classList.remove('show');
            
            // Hide completely after transition
            setTimeout(() => {
                notification.style.display = 'none';
            }, 300);
        }
    }
    
    updateCardSensorData(card, data) {
        // Implementation for updating sensor data in device card
    }
    
    updateCardStatus(card, statusData) {
        // Implementation for updating device status in card
    }
    
    updateChartsWithNewData(data) {
        // Implementation for updating charts with new sensor data
    }

    // ========================================================================
    // BLACKLIST MANAGEMENT
    // ========================================================================
    
    async loadBlacklist() {
        try {
            const response = await fetch('/api/devices/blacklist');
            const result = await response.json();
            
            if (result.success) {
                this.updateBlacklistDisplay(result.blacklist);
            } else {
                console.error('Failed to load blacklist:', result.message);
            }
        } catch (error) {
            console.error('Error loading blacklist:', error);
        }
    }
    
    updateBlacklistDisplay(blacklist) {
        const container = document.getElementById('blacklist-devices');
        
        if (!blacklist || blacklist.length === 0) {
            container.innerHTML = '<div class="blacklist-empty">Không có thiết bị nào bị chặn</div>';
            return;
        }
        
        container.innerHTML = blacklist.map(macAddress => `
            <div class="blacklist-item">
                <div class="blacklist-info">
                    <h6>${macAddress}</h6>
                    <p>Thiết bị đã bị xóa và không thể tự động đăng ký lại</p>
                </div>
                <div class="blacklist-actions-item">
                    <button class="btn-warning compact" onclick="dashboard.removeFromBlacklist('${macAddress}')">
                        <i class="fas fa-undo"></i>
                        Khôi phục
                    </button>
                </div>
            </div>
        `).join('');
    }
    
    async removeFromBlacklist(macAddress) {
        try {
            this.showNotification('Đang xóa khỏi blacklist...', 'info');
            
            const response = await fetch(`/api/devices/blacklist/${macAddress}`, {
                method: 'DELETE'
            });
            
            const result = await response.json();
            
            if (response.ok && result.success) {
                this.showNotification('✅ Đã xóa khỏi blacklist', 'success');
                this.loadBlacklist(); // Refresh blacklist
            } else {
                this.showNotification(`❌ ${result.message || 'Lỗi xóa khỏi blacklist'}`, 'error');
            }
        } catch (error) {
            console.error('Error removing from blacklist:', error);
            this.showNotification('❌ Lỗi kết nối đến server', 'error');
        }
    }
    
    async clearBlacklist() {
        this.showConfirmModal(
            'Xóa tất cả thiết bị khỏi blacklist',
            'Bạn có chắc chắn muốn cho phép tất cả thiết bị tự động đăng ký lại?',
            async () => {
                try {
                    this.showNotification('Đang xóa blacklist...', 'info');
                    
                    const response = await fetch('/api/devices/blacklist', {
                        method: 'DELETE'
                    });
                    
                    const result = await response.json();
                    
                    if (response.ok && result.success) {
                        this.showNotification('✅ Đã xóa tất cả thiết bị khỏi blacklist', 'success');
                        this.loadBlacklist(); // Refresh blacklist
                    } else {
                        this.showNotification(`❌ ${result.message || 'Lỗi xóa blacklist'}`, 'error');
                    }
                } catch (error) {
                    console.error('Error clearing blacklist:', error);
                    this.showNotification('❌ Lỗi kết nối đến server', 'error');
                }
            }
        );
    }

    // ============================================================================
    // SENSOR DATA SOURCE SELECTION
    // ============================================================================

    selectSensorAsDataSource(macAddress, deviceName) {
        console.log(`📊 Selecting sensor ${deviceName} (${macAddress}) as data source`);
        
        this.selectedSensor = {
            macAddress: macAddress,
            name: deviceName
        };
        
        // Update the summary cards with sensor-specific data
        this.updateSummaryCardsWithSelectedSensor();
        
        // Show notification
        this.showNotification(`Đã chọn "${deviceName}" làm nguồn dữ liệu nhiệt độ/độ ẩm`, 'success');
        
        // Update UI to show selected sensor
        this.updateSensorSelectionUI();
        
        // Close device modal if open
        const modal = document.getElementById('device-modal');
        if (modal) {
            modal.style.display = 'none';
        }
        
        // Force refresh of device grid to update visual indicators
        setTimeout(() => {
            this.updateDevicesGrid();
        }, 100);
    }

    resetToAverageDataSource() {
        console.log('📊 Resetting to average data source');
        
        this.selectedSensor = null;
        
        // Update with existing Supabase data instead of re-fetching
        if (this.supabaseDevices && this.historicalSensorData) {
            this.updateOverviewWithHistoricalData();
        }
        
        // Show notification
        this.showNotification('Đã chuyển về hiển thị dữ liệu trung bình', 'info');
        
        // Update UI
        this.updateSensorSelectionUI();
    }

    updateSummaryCardsWithSelectedSensor() {
        if (!this.selectedSensor) {
            return;
        }
        
        const macAddress = this.selectedSensor.macAddress;
        const deviceName = this.selectedSensor.name;
        
        // Get sensor data for the selected device
        const deviceSensorData = this.getDeviceSensorData(macAddress);
        
        if (deviceSensorData) {
            // Update temperature card
            if (deviceSensorData.temperature && deviceSensorData.temperature.length > 0) {
                const latestTemp = deviceSensorData.temperature[deviceSensorData.temperature.length - 1];
                const tempElement = document.getElementById('avg-temperature');
                const tempSourceElement = document.getElementById('temp-source');
                
                if (tempElement && tempSourceElement) {
                    tempElement.textContent = `${latestTemp.value}°C`;
                    tempSourceElement.textContent = `Từ ${deviceName}`;
                    tempSourceElement.className = 'data-source selected-sensor';
                }
            }
            
            // Update humidity card
            if (deviceSensorData.humidity && deviceSensorData.humidity.length > 0) {
                const latestHumidity = deviceSensorData.humidity[deviceSensorData.humidity.length - 1];
                const humidityElement = document.getElementById('avg-humidity');
                const humiditySourceElement = document.getElementById('humidity-source');
                
                if (humidityElement && humiditySourceElement) {
                    humidityElement.textContent = `${latestHumidity.value}%`;
                    humiditySourceElement.textContent = `Từ ${deviceName}`;
                    humiditySourceElement.className = 'data-source selected-sensor';
                }
            }
        }
    }

    updateSensorSelectionUI() {
        // Add or remove the reset button
        const existingResetBtn = document.getElementById('reset-sensor-selection');
        
        if (this.selectedSensor && !existingResetBtn) {
            // Add reset button
            const resetButton = document.createElement('button');
            resetButton.id = 'reset-sensor-selection';
            resetButton.className = 'btn btn-secondary';
            resetButton.innerHTML = '<i class="fas fa-undo"></i> Về dữ liệu trung bình';
            resetButton.onclick = () => this.resetToAverageDataSource();
            
            // Insert after the refresh button
            const refreshButton = document.querySelector('[onclick*="refreshSupabase"]');
            if (refreshButton && refreshButton.parentNode) {
                refreshButton.parentNode.insertBefore(resetButton, refreshButton.nextSibling);
            }
        } else if (!this.selectedSensor && existingResetBtn) {
            // Remove reset button
            existingResetBtn.remove();
        }
        
        // Update sensor selection indicator
        this.updateSensorSelectionIndicator();
    }

    updateSensorSelectionIndicator() {
        // Update all device cards to show which one is selected
        const deviceCards = document.querySelectorAll('.device-card');
        
        deviceCards.forEach(card => {
            const deviceMac = card.dataset.device;
            
            if (this.selectedSensor && deviceMac === this.selectedSensor.macAddress) {
                card.classList.add('selected-sensor');
            } else {
                card.classList.remove('selected-sensor');
            }
        });
    }
    
    // ========================================================================
    // DEVICE DISCOVERY CONFIRMATION
    // ========================================================================
    
    showDiscoveryDialog(deviceInfo) {
        console.log('🔍 Showing discovery dialog for device:', deviceInfo);
        
        // Store device info for later use
        this.pendingDiscoveryDevice = deviceInfo;
        
        // Get modal elements
        const modal = document.getElementById('discoveryModal');
        const deviceName = document.getElementById('discovery-device-name');
        const deviceType = document.getElementById('discovery-device-type');
        const macAddress = document.getElementById('discovery-mac-address');
        const room = document.getElementById('discovery-room');
        const manufacturer = document.getElementById('discovery-manufacturer');
        const model = document.getElementById('discovery-model');
        const firmware = document.getElementById('discovery-firmware');
        const ip = document.getElementById('discovery-ip');
        const deviceIcon = document.getElementById('discovery-device-icon');
        
        // Populate device information
        if (deviceName) deviceName.textContent = deviceInfo.name || `${deviceInfo.type} ${deviceInfo.mac_address}`;
        if (deviceType) deviceType.textContent = deviceInfo.type || 'Unknown';
        if (macAddress) macAddress.textContent = deviceInfo.mac_address || 'Unknown';
        if (room) room.textContent = this.getRoomDisplayName(deviceInfo.room) || 'Unknown';
        if (manufacturer) manufacturer.textContent = deviceInfo.manufacturer || 'Unknown';
        if (model) model.textContent = deviceInfo.model || 'Unknown';
        if (firmware) firmware.textContent = deviceInfo.firmware_version || 'Unknown';
        if (ip) ip.textContent = deviceInfo.ip_address || 'Unknown';
        
        // Set device icon based on type
        if (deviceIcon) {
            const iconMap = {
                'light': 'fa-lightbulb',
                'sensor': 'fa-thermometer-half',
                'switch': 'fa-toggle-on',
                'camera': 'fa-video',
                'door': 'fa-door-open',
                'alarm': 'fa-shield-alt'
            };
            
            const iconClass = iconMap[deviceInfo.type] || 'fa-microchip';
            deviceIcon.className = `fas ${iconClass}`;
            
            // Set icon background color
            const iconContainer = deviceIcon.parentElement;
            if (iconContainer) {
                iconContainer.setAttribute('data-device-type', deviceInfo.type);
            }
        }
        
        // Show modal
        modal.style.display = 'block';
        
        // Play notification sound (if available)
        this.playNotificationSound();
        
        // Show notification
        this.showNotification(`🔍 Phát hiện thiết bị mới: ${deviceInfo.type} ${deviceInfo.mac_address}`, 'info');
    }
    
    hideDiscoveryDialog() {
        const modal = document.getElementById('discoveryModal');
        modal.style.display = 'none';
        this.pendingDiscoveryDevice = null;
    }
    
    async acceptDiscovery() {
        if (!this.pendingDiscoveryDevice) {
            this.showNotification('Không có thiết bị để thêm', 'error');
            return;
        }
        
        const deviceInfo = this.pendingDiscoveryDevice;
        
        // Disable accept button
        const acceptBtn = document.getElementById('discovery-accept');
        const originalText = acceptBtn.innerHTML;
        acceptBtn.disabled = true;
        acceptBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Đang thêm...';
        
        try {
            // Send request to add device
            const response = await fetch('/api/devices/discovery/accept', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify(deviceInfo)
            });
            
            const result = await response.json();
            
            if (response.ok && result.success) {
                this.showNotification(`✅ Đã thêm thiết bị ${deviceInfo.name}`, 'success');
                this.hideDiscoveryDialog();
                
                // Refresh devices grid
                await this.loadSupabaseData();
                
                console.log('✅ Device discovery accepted:', result.device);
                
            } else {
                this.showNotification(`❌ ${result.message || 'Lỗi thêm thiết bị'}`, 'error');
            }
            
        } catch (error) {
            console.error('❌ Error accepting discovery:', error);
            this.showNotification('❌ Lỗi kết nối đến server', 'error');
        } finally {
            // Reset button state
            acceptBtn.disabled = false;
            acceptBtn.innerHTML = originalText;
        }
    }
    
    async rejectDiscovery() {
        if (!this.pendingDiscoveryDevice) {
            this.showNotification('Không có thiết bị để từ chối', 'error');
            return;
        }
        
        const deviceInfo = this.pendingDiscoveryDevice;
        
        try {
            // Send request to reject device (add to blacklist)
            const response = await fetch('/api/devices/discovery/reject', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ mac_address: deviceInfo.mac_address })
            });
            
            const result = await response.json();
            
            if (response.ok && result.success) {
                this.showNotification(`🚫 Đã từ chối thiết bị ${deviceInfo.mac_address}`, 'warning');
                this.hideDiscoveryDialog();
                
                console.log('🚫 Device discovery rejected:', deviceInfo.mac_address);
                
            } else {
                this.showNotification(`❌ ${result.message || 'Lỗi từ chối thiết bị'}`, 'error');
            }
            
        } catch (error) {
            console.error('❌ Error rejecting discovery:', error);
            this.showNotification('❌ Lỗi kết nối đến server', 'error');
        }
    }
    
    playNotificationSound() {
        // Try to play notification sound if browser supports it
        try {
            const audio = new Audio('data:audio/wav;base64,UklGRnoGAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQoGAACBhYqFbF1fdJivrJBhNjVgodDbq2EcBj+a2/LDciUFLIHO8tiJNwgZaLvt559NEAxQp+PwtmMcBjiR1/LMeSwFJHfH8N2QQAoUXrTp66hVFApGn9jquHApAC');
            audio.volume = 0.1;
            audio.play().catch(() => {}); // Ignore errors if sound fails
        } catch (error) {
            // Ignore audio errors
        }
    }
}

// ============================================================================
// GLOBAL FUNCTIONS
// ============================================================================

// Make dashboard accessible globally for onclick handlers
let dashboard;

// Initialize dashboard when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    dashboard = new SmartHomeDashboard();
});

// Export for module use
if (typeof module !== 'undefined' && module.exports) {
    module.exports = SmartHomeDashboard;
}