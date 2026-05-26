from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    profile_picture = db.Column(db.String(200), default='default.png')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    portfolios = db.relationship('Portfolio', backref='user', lazy=True)
    alert_settings = db.relationship('AlertSettings', backref='user', uselist=False, lazy=True)
    
class Portfolio(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    asset_type = db.Column(db.String(50), nullable=False)
    asset_symbol = db.Column(db.String(20), nullable=False)
    quantity = db.Column(db.Float, nullable=False)
    purchase_price = db.Column(db.Float, nullable=False)
    purchase_date = db.Column(db.DateTime, default=datetime.utcnow)

class AlertSettings(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, unique=True)
    
    # Email alerts
    email_alerts_enabled = db.Column(db.Boolean, default=True)
    alert_email = db.Column(db.String(120), nullable=False)
    
    # Alert types
    ai_suggestion_alerts = db.Column(db.Boolean, default=True)
    price_threshold_alerts = db.Column(db.Boolean, default=True)
    daily_summary = db.Column(db.Boolean, default=False)
    
    # Price thresholds for different assets
    gold_threshold = db.Column(db.Float, default=2000)
    btc_threshold = db.Column(db.Float, default=50000)
    eth_threshold = db.Column(db.Float, default=3000)
    bnb_threshold = db.Column(db.Float, default=400)
    
    # Last alert sent tracking
    last_ai_alert_sent = db.Column(db.DateTime, default=None)
    last_daily_summary_sent = db.Column(db.DateTime, default=None)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class AlertHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    alert_type = db.Column(db.String(50), nullable=False)
    asset = db.Column(db.String(50), nullable=True)
    message = db.Column(db.Text, nullable=False)
    sent_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User', backref='alert_history')