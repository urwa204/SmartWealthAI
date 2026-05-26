from flask_mail import Mail, Message
from datetime import datetime
import threading

mail = Mail()

class AlertSystem:
    def __init__(self, app=None):
        if app:
            self.init_app(app)
    
    def init_app(self, app):
        # Configure email settings
        app.config['MAIL_SERVER'] = 'smtp.gmail.com'
        app.config['MAIL_PORT'] = 587
        app.config['MAIL_USE_TLS'] = True
        app.config['MAIL_USE_SSL'] = False
        app.config['MAIL_USERNAME'] = 'your_email@gmail.com'  # Replace with your email
        app.config['MAIL_PASSWORD'] = 'your_app_password'  # Replace with your app password
        app.config['MAIL_DEFAULT_SENDER'] = 'your_email@gmail.com'
        
        mail.init_app(app)
        self.app = app
    
    def send_email_alert(self, to_email, subject, body):
        """Send email alert"""
        try:
            msg = Message(subject, recipients=[to_email])
            msg.body = body
            msg.html = self._create_html_email(body)
            
            # Send in background thread
            thread = threading.Thread(target=self._send_async, args=(msg,))
            thread.start()
            return True
        except Exception as e:
            print(f"Email error: {e}")
            return False
    
    def _send_async(self, msg):
        """Send email asynchronously"""
        with self.app.app_context():
            mail.send(msg)
    
    def _create_html_email(self, body):
        """Create HTML email template"""
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; background: linear-gradient(135deg, #0a0e27 0%, #1a1f3a 100%); padding: 20px; }}
                .container {{ max-width: 600px; margin: 0 auto; background: rgba(255,255,255,0.1); border-radius: 20px; padding: 30px; }}
                .header {{ text-align: center; border-bottom: 2px solid #00d4ff; padding-bottom: 20px; margin-bottom: 20px; }}
                .logo {{ font-size: 28px; font-weight: bold; color: #00d4ff; }}
                .content {{ color: white; line-height: 1.6; }}
                .button {{ background: linear-gradient(135deg, #00d4ff, #0099ff); color: white; padding: 10px 20px; border-radius: 10px; text-decoration: none; display: inline-block; margin-top: 20px; }}
                .footer {{ text-align: center; margin-top: 30px; padding-top: 20px; border-top: 1px solid rgba(255,255,255,0.2); font-size: 12px; color: rgba(255,255,255,0.5); }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <div class="logo">🤖 AI InvestPro</div>
                    <p style="color: #00d4ff;">AI-Powered Investment Alerts</p>
                </div>
                <div class="content">
                    {body}
                </div>
                <div class="footer">
                    <p>This is an automated alert from AI InvestPro.</p>
                    <p>To change your alert settings, log in to your dashboard.</p>
                </div>
            </div>
        </body>
        </html>
        """
    
    def send_ai_suggestion_alert(self, user, suggestion):
        """Send alert for AI suggestion"""
        subject = f"🤖 AI InvestPro: {suggestion['action']} Alert for {suggestion['asset']}"
        
        body = f"""
        <h2>AI Investment Suggestion Alert</h2>
        <p>Dear {user.username},</p>
        
        <div style="background: rgba(0,212,255,0.1); padding: 15px; border-radius: 10px; margin: 20px 0;">
            <h3 style="color: #00d4ff;">🎯 {suggestion['action']} Recommendation</h3>
            <p><strong>Asset:</strong> {suggestion['asset']}</p>
            <p><strong>Current Price:</strong> ${suggestion['current_price']}</p>
            <p><strong>AI Confidence:</strong> {suggestion['confidence']}%</p>
            <p><strong>RSI:</strong> {suggestion['rsi']}</p>
            <p><strong>Reason:</strong> {suggestion['reason']}</p>
        </div>
        
        <p>Log in to your dashboard to see more details and manage your portfolio.</p>
        
        <a href="http://localhost:5000/dashboard" class="button">View Dashboard</a>
        """
        
        return self.send_email_alert(user.alert_settings.alert_email, subject, body)
    
    def send_price_alert(self, user, asset, current_price, threshold):
        """Send alert for price threshold crossing"""
        subject = f"📊 AI InvestPro: Price Alert for {asset}"
        
        body = f"""
        <h2>Price Threshold Alert</h2>
        <p>Dear {user.username},</p>
        
        <div style="background: rgba(255,68,68,0.1); padding: 15px; border-radius: 10px; margin: 20px 0;">
            <h3 style="color: #ff4444;">⚠️ Price Alert Triggered</h3>
            <p><strong>Asset:</strong> {asset}</p>
            <p><strong>Current Price:</strong> ${current_price}</p>
            <p><strong>Your Threshold:</strong> ${threshold}</p>
        </div>
        
        <p>You may want to review your investment strategy for this asset.</p>
        
        <a href="http://localhost:5000/dashboard" class="button">View Dashboard</a>
        """
        
        return self.send_email_alert(user.alert_settings.alert_email, subject, body)
    
    def send_daily_summary(self, user, portfolio_value, total_return, suggestions):
        """Send daily portfolio summary"""
        subject = f"📈 AI InvestPro: Daily Portfolio Summary"
        
        suggestions_html = ""
        for s in suggestions[:3]:
            suggestions_html += f"""
            <div style="background: rgba(0,212,255,0.05); padding: 10px; margin: 10px 0; border-radius: 8px;">
                <strong>{s['asset']}:</strong> {s['action']} (Confidence: {s['confidence']}%)
            </div>
            """
        
        body = f"""
        <h2>Your Daily Portfolio Summary</h2>
        <p>Dear {user.username},</p>
        
        <div style="background: rgba(0,255,136,0.1); padding: 15px; border-radius: 10px; margin: 20px 0;">
            <h3 style="color: #00ff88;">📊 Portfolio Overview</h3>
            <p><strong>Total Portfolio Value:</strong> ${portfolio_value}</p>
            <p><strong>Total Return:</strong> ${total_return}</p>
        </div>
        
        <h3>🤖 Today's AI Suggestions:</h3>
        {suggestions_html}
        
        <p>Log in to your dashboard for detailed analytics and to adjust your alert settings.</p>
        
        <a href="http://localhost:5000/dashboard" class="button">View Full Dashboard</a>
        """
        
        return self.send_email_alert(user.alert_settings.alert_email, subject, body)

alert_system = AlertSystem()