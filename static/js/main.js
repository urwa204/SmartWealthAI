// Password visibility toggle
document.querySelectorAll('.toggle-password').forEach(icon => {
    icon.addEventListener('click', function() {
        const input = this.previousElementSibling;
        if (input.type === 'password') {
            input.type = 'text';
            this.classList.remove('fa-eye-slash');
            this.classList.add('fa-eye');
        } else {
            input.type = 'password';
            this.classList.remove('fa-eye');
            this.classList.add('fa-eye-slash');
        }
    });
});

// Request permission for browser notifications
function requestNotificationPermission() {
    if ('Notification' in window) {
        if (Notification.permission === 'default') {
            Notification.requestPermission().then(permission => {
                if (permission === 'granted') {
                    showNotification('🔔 Notifications enabled! You will receive AI alerts.', 'success');
                }
            });
        }
    }
}

// Send browser notification
function sendBrowserNotification(title, message, type = 'info') {
    if ('Notification' in window && Notification.permission === 'granted') {
        const icon = type === 'buy' ? '📈' : type === 'sell' ? '📉' : '🤖';
        const notification = new Notification(`AI InvestPro - ${title}`, {
            body: message,
            icon: 'https://img.icons8.com/color/48/bitcoin--v1.png',
            silent: false
        });
        
        // Auto-close after 5 seconds
        setTimeout(() => notification.close(), 5000);
        
        // Play sound for important alerts
        if (type === 'buy' || type === 'sell') {
            playAlertSound();
        }
    }
}

// Play alert sound
function playAlertSound() {
    try {
        const audio = new Audio('data:audio/wav;base64,U3RlYWx0aCBzb3VuZCBub3QgYXZhaWxhYmxl');
        // Silent fallback - sound is optional
    } catch(e) {
        console.log('Sound not supported');
    }
}

// Track last alerts to avoid spam
let lastAlerts = {};

// Check and send notification for AI suggestions
function checkAndSendNotification(asset, action, confidence, reason, currentPrice) {
    const alertKey = `${asset}-${action}`;
    const now = Date.now();
    const lastAlertTime = lastAlerts[alertKey] || 0;
    
    // Only send alert every 5 minutes (300000 ms) to avoid spam
    if (now - lastAlertTime > 300000) {
        lastAlerts[alertKey] = now;
        
        let title = '';
        let message = '';
        let type = 'info';
        
        if (action === 'BUY') {
            title = 'BUY Opportunity! 🚀';
            message = `${asset} at $${currentPrice}. Confidence: ${confidence}%. ${reason}`;
            type = 'buy';
        } else if (action === 'SELL') {
            title = 'SELL Signal! ⚠️';
            message = `${asset} at $${currentPrice}. Confidence: ${confidence}%. ${reason}`;
            type = 'sell';
        } else {
            // Don't send notifications for HOLD
            return;
        }
        
        sendBrowserNotification(title, message, type);
        
        // Also show in-page toast
        showInPageToast(asset, action, currentPrice, reason);
    }
}

// Show in-page toast notification
function showInPageToast(asset, action, price, reason) {
    const toast = document.createElement('div');
    toast.className = `toast-notification ${action.toLowerCase()}`;
    const icon = action === 'BUY' ? '🚀' : '⚠️';
    toast.innerHTML = `
        <div class="toast-icon">${icon}</div>
        <div class="toast-content">
            <div class="toast-title">${action} Alert: ${asset}</div>
            <div class="toast-message">Price: $${price} | ${reason.substring(0, 80)}</div>
        </div>
        <div class="toast-close" onclick="this.parentElement.remove()">×</div>
    `;
    document.body.appendChild(toast);
    
    // Auto-remove after 8 seconds
    setTimeout(() => {
        if (toast.parentElement) toast.remove();
    }, 8000);
}

// Fetch real market data from APIs
async function fetchMarketData() {
    try {
        const response = await fetch('/api/market-data');
        const data = await response.json();
        
        const marketGrid = document.querySelector('#market-data');
        if (marketGrid) {
            let goldChangeClass = data.gold.change >= 0 ? 'positive' : 'negative';
            let goldChangeSymbol = data.gold.change >= 0 ? '+' : '';
            
            marketGrid.innerHTML = `
                <div class="stat-card glass-card">
                    <div class="stat-icon"><i class="fas fa-gold"></i></div>
                    <div class="stat-info">
                        <h3>Gold (XAU/USD) <span style="font-size: 10px;">Live</span></h3>
                        <div class="stat-value">$${data.gold.price.toLocaleString()}</div>
                        <div class="stat-change ${goldChangeClass}">
                            ${goldChangeSymbol}${data.gold.change}%
                        </div>
                    </div>
                </div>
                ${data.crypto.map(crypto => {
                    let changeClass = crypto.change >= 0 ? 'positive' : 'negative';
                    let changeSymbol = crypto.change >= 0 ? '+' : '';
                    let iconClass = 'fa-bitcoin';
                    if (crypto.symbol === 'ETH') iconClass = 'fa-ethereum';
                    if (crypto.symbol === 'BNB') iconClass = 'fa-chart-line';
                    return `
                        <div class="stat-card glass-card">
                            <div class="stat-icon"><i class="fab ${iconClass}"></i></div>
                            <div class="stat-info">
                                <h3>${crypto.name} (${crypto.symbol}) <span style="font-size: 10px;">Live</span></h3>
                                <div class="stat-value">$${crypto.price.toLocaleString()}</div>
                                <div class="stat-change ${changeClass}">
                                    ${changeSymbol}${crypto.change}%
                                </div>
                            </div>
                        </div>
                    `;
                }).join('')}
            `;
        }
    } catch (error) {
        console.error('Error fetching market data:', error);
        const marketGrid = document.querySelector('#market-data');
        if (marketGrid) {
            marketGrid.innerHTML = '<div class="loading"><i class="fas fa-exclamation-circle"></i> Unable to fetch live data. Please refresh.</div>';
        }
    }
}

// Fetch AI suggestions with notifications
async function fetchAISuggestions() {
    try {
        const response = await fetch('/api/ai-suggestions');
        const suggestions = await response.json();
        
        const suggestionsGrid = document.querySelector('#ai-suggestions');
        
        if (suggestionsGrid) {
            if (suggestions.length === 0) {
                suggestionsGrid.innerHTML = '<div class="loading"><i class="fas fa-spinner fa-spin"></i> Loading AI predictions...</div>';
                return;
            }
            
            suggestionsGrid.innerHTML = suggestions.map(suggestion => {
                let actionColor = '';
                let actionIcon = '';
                let actionBg = '';
                
                if (suggestion.action === 'BUY') {
                    actionColor = '#00ff88';
                    actionIcon = 'fa-arrow-trend-up';
                    actionBg = 'rgba(0, 255, 136, 0.1)';
                    
                    // Send notification for BUY
                    if (suggestion.current_price > 0) {
                        checkAndSendNotification(
                            suggestion.asset, 
                            suggestion.action, 
                            suggestion.confidence, 
                            suggestion.reason,
                            suggestion.current_price
                        );
                    }
                } else if (suggestion.action === 'SELL') {
                    actionColor = '#ff4444';
                    actionIcon = 'fa-arrow-trend-down';
                    actionBg = 'rgba(255, 68, 68, 0.1)';
                    
                    // Send notification for SELL
                    if (suggestion.current_price > 0) {
                        checkAndSendNotification(
                            suggestion.asset, 
                            suggestion.action, 
                            suggestion.confidence, 
                            suggestion.reason,
                            suggestion.current_price
                        );
                    }
                } else {
                    actionColor = '#ffaa00';
                    actionIcon = 'fa-minus-circle';
                    actionBg = 'rgba(255, 170, 0, 0.1)';
                }
                
                let priceDisplay = suggestion.current_price > 0 ? 
                    `$${suggestion.current_price.toLocaleString()}` : 'Loading...';
                
                let changeDisplay = suggestion.price_change !== 0 ? 
                    `<span class="price-change ${suggestion.price_change >= 0 ? 'positive' : 'negative'}">
                        ${suggestion.price_change >= 0 ? '+' : ''}${suggestion.price_change}%
                    </span>` : '';
                
                let confidenceWidth = suggestion.confidence || 50;
                let rsiValue = suggestion.rsi || 50;
                let volatilityValue = suggestion.volatility || 0;
                
                return `
                    <div class="suggestion-card glass-card">
                        <div class="suggestion-header">
                            <h3><i class="fas fa-chart-line"></i> ${suggestion.asset}</h3>
                            <span class="suggestion-action" style="color: ${actionColor}; background: ${actionBg};">
                                <i class="fas ${actionIcon}"></i> ${suggestion.action}
                            </span>
                        </div>
                        <div class="suggestion-price">
                            <span class="price-label"><i class="fas fa-dollar-sign"></i> Current Price (Live)</span>
                            <span class="price-value">${priceDisplay}</span>
                            ${changeDisplay}
                        </div>
                        <div class="suggestion-metrics">
                            <div class="metric">
                                <span class="metric-label"><i class="fas fa-chart-simple"></i> AI Confidence</span>
                                <span class="metric-value">${confidenceWidth}%</span>
                                <div class="confidence-bar">
                                    <div class="confidence-fill" style="width: ${confidenceWidth}%;"></div>
                                </div>
                            </div>
                            <div class="metric">
                                <span class="metric-label"><i class="fas fa-waveform"></i> RSI</span>
                                <span class="metric-value">${rsiValue}</span>
                            </div>
                            <div class="metric">
                                <span class="metric-label"><i class="fas fa-chart-line"></i> Volatility</span>
                                <span class="metric-value">${volatilityValue}%</span>
                            </div>
                        </div>
                        <div class="suggestion-reason">
                            <i class="fas fa-lightbulb"></i>
                            <span>${suggestion.reason}</span>
                        </div>
                    </div>
                `;
            }).join('');
        }
    } catch (error) {
        console.error('Error fetching AI suggestions:', error);
        const suggestionsGrid = document.querySelector('#ai-suggestions');
        if (suggestionsGrid) {
            suggestionsGrid.innerHTML = '<div class="loading"><i class="fas fa-exclamation-triangle"></i> AI suggestions temporarily unavailable. Please refresh.</div>';
        }
    }
}

// Retrain AI model
async function retrainModel() {
    const button = event.target.closest('button');
    const originalText = button.innerHTML;
    button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Updating AI...';
    button.disabled = true;
    
    try {
        const response = await fetch('/api/train-model', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            }
        });
        
        const result = await response.json();
        
        if (result.status === 'success') {
            showNotification('AI Model updated with latest market data!', 'success');
            setTimeout(() => {
                fetchAISuggestions();
            }, 2000);
        } else {
            showNotification('Update failed: ' + result.message, 'error');
        }
    } catch (error) {
        console.error('Error updating model:', error);
        showNotification('Error updating AI model', 'error');
    } finally {
        button.innerHTML = originalText;
        button.disabled = false;
    }
}

// Show notification
function showNotification(message, type) {
    const oldNotifications = document.querySelectorAll('.flash-message');
    oldNotifications.forEach(notif => notif.remove());
    
    const notification = document.createElement('div');
    notification.className = `flash-message flash-${type}`;
    const icon = type === 'success' ? 'fa-check-circle' : 'fa-exclamation-circle';
    notification.innerHTML = `<i class="fas ${icon}"></i> ${message}`;
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.style.animation = 'slideOut 0.3s ease';
        setTimeout(() => {
            notification.remove();
        }, 300);
    }, 4000);
}

// Modal functions
function openAddModal() {
    const modal = document.getElementById('addModal');
    if (modal) {
        modal.style.display = 'flex';
    }
}

function closeAddModal() {
    const modal = document.getElementById('addModal');
    if (modal) {
        modal.style.display = 'none';
    }
}

// Update timestamp
function updateTimestamp() {
    const timestamp = new Date().toLocaleTimeString();
    let timestampElement = document.querySelector('.timestamp');
    
    if (!timestampElement) {
        const footer = document.querySelector('.dashboard-header p');
        if (footer && footer.parentNode) {
            timestampElement = document.createElement('small');
            timestampElement.className = 'timestamp';
            timestampElement.style.display = 'block';
            timestampElement.style.marginTop = '10px';
            timestampElement.style.fontSize = '11px';
            timestampElement.style.color = 'rgba(255,255,255,0.5)';
            footer.parentNode.appendChild(timestampElement);
        }
    }
    
    if (timestampElement) {
        timestampElement.innerHTML = `<i class="fas fa-clock"></i> Last updated: ${timestamp}`;
    }
}


        
 

// Initialize dashboard with real-time updates
if (document.querySelector('#market-data')) {
    // Request notification permission on page load
    if ('Notification' in window && Notification.permission === 'default') {
        setTimeout(() => {
            requestNotificationPermission();
        }, 2000);
    }
    
    // Initial load
    fetchMarketData();
    fetchAISuggestions();
    addNotificationButton();
    updateTimestamp();
    
    // Update every 30 seconds (real-time)
    setInterval(() => {
        fetchMarketData();
        fetchAISuggestions();
        updateTimestamp();
    }, 30000);
}

// Close modal when clicking outside
window.onclick = function(event) {
    const modal = document.getElementById('addModal');
    if (event.target === modal) {
        modal.style.display = 'none';
    }
}

// Add slideOut animation to CSS
const style = document.createElement('style');
style.textContent = `
    @keyframes slideOut {
        from {
            transform: translateX(0);
            opacity: 1;
        }
        to {
            transform: translateX(100%);
            opacity: 0;
        }
    }
    
    /* Toast Notifications */
    .toast-notification {
        position: fixed;
        bottom: 20px;
        right: 20px;
        background: rgba(10, 14, 39, 0.95);
        backdrop-filter: blur(10px);
        border-radius: 12px;
        padding: 15px 20px;
        display: flex;
        align-items: center;
        gap: 15px;
        min-width: 300px;
        max-width: 400px;
        z-index: 10000;
        animation: slideInRight 0.3s ease;
        border-left: 4px solid;
        box-shadow: 0 10px 30px rgba(0,0,0,0.3);
    }
    
    .toast-notification.buy {
        border-left-color: #00ff88;
    }
    
    .toast-notification.sell {
        border-left-color: #ff4444;
    }
    
    @keyframes slideInRight {
        from {
            transform: translateX(100%);
            opacity: 0;
        }
        to {
            transform: translateX(0);
            opacity: 1;
        }
    }
    
    .toast-icon {
        font-size: 24px;
    }
    
    .toast-content {
        flex: 1;
    }
    
    .toast-title {
        font-weight: bold;
        margin-bottom: 5px;
    }
    
    .toast-message {
        font-size: 12px;
        color: rgba(255,255,255,0.7);
    }
    
    .toast-close {
        cursor: pointer;
        font-size: 20px;
        color: rgba(255,255,255,0.5);
    }
    
    .toast-close:hover {
        color: white;
    }
    
    .notification-btn {
        background: linear-gradient(135deg, #00d4ff, #0099ff);
        color: white;
        border: none;
        padding: 8px 16px;
        border-radius: 10px;
        cursor: pointer;
        margin-top: 10px;
        font-size: 14px;
        transition: all 0.3s ease;
    }
    
    .notification-btn:hover {
        transform: translateY(-2px);
        box-shadow: 0 5px 15px rgba(0,212,255,0.3);
    }
    
    .notification-btn:disabled {
        opacity: 0.6;
        cursor: not-allowed;
    }
`;
document.head.appendChild(style);