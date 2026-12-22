from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_bcrypt import Bcrypt
from datetime import datetime, timedelta
import yfinance as yf
import requests
import pandas as pd
import random
import os
import io
import time
from werkzeug.utils import secure_filename

# Import the REAL AI engine
from ai_engine import ai_engine

# ==================== PDF REPORT IMPORTS ====================
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

# ==================== EXCEL REPORT IMPORTS ====================
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

app = Flask(__name__, template_folder='templates', static_folder='static')
app.config['SECRET_KEY'] = 'your-secret-key-here-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///investment.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Profile picture upload configuration
app.config['UPLOAD_FOLDER'] = 'static/profile_pics'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

# ==================== EMAIL VALIDATION FUNCTION ====================
def is_gmail_only(email):
    return email.endswith('@gmail.com')

# ==================== DATABASE MODELS ====================
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    profile_picture = db.Column(db.String(200), default='default.png')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    ai_notifications_enabled = db.Column(db.Boolean, default=True)
    price_alerts_enabled = db.Column(db.Boolean, default=True)
    last_notification_sent = db.Column(db.DateTime, default=None)

class Portfolio(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    asset_type = db.Column(db.String(50), nullable=False)
    asset_symbol = db.Column(db.String(20), nullable=False)
    quantity = db.Column(db.Float, nullable=False)
    purchase_price = db.Column(db.Float, nullable=False)
    purchase_date = db.Column(db.DateTime, default=datetime.utcnow)

class NotificationHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    asset_name = db.Column(db.String(50), nullable=False)
    action = db.Column(db.String(10), nullable=False)
    confidence = db.Column(db.Integer, nullable=False)
    message = db.Column(db.String(500), nullable=False)
    sent_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref='notifications')

class BacktestResult(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    asset = db.Column(db.String(20), nullable=False)
    period = db.Column(db.Integer, nullable=False)
    total_return = db.Column(db.Float, nullable=False)
    buy_hold_return = db.Column(db.Float, nullable=False)
    win_rate = db.Column(db.Float, nullable=False)
    total_trades = db.Column(db.Integer, nullable=False)
    correct_predictions = db.Column(db.Integer, nullable=False)
    max_drawdown = db.Column(db.Float, nullable=False)
    strategy_used = db.Column(db.String(50), default='RSI + Moving Average')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref='backtest_results')

class Feedback(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    rating = db.Column(db.Integer, nullable=True)
    subject = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='pending')
    user = db.relationship('User', backref='feedback_submissions')

# ==================== NEW: REPORT HISTORY MODEL ====================
class ReportHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    report_type = db.Column(db.String(50), nullable=False)
    generated_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref='reports')

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

with app.app_context():
    db.create_all()

# ==================== MARKET DATA CACHE (SPEED FIX) ====================
_market_cache = {'data': None, 'timestamp': 0}
CACHE_TTL = 120  # 2 minutes

# ==================== API FUNCTIONS ====================
def get_gold_price():
    try:
        ticker = yf.Ticker("GLD")
        data = ticker.history(period="2d", timeout=3)
        if not data.empty:
            price = data['Close'].iloc[-1]
            return {'price': round(price, 2), 'change': 0}
    except Exception as e:
        print(f"Gold fetch failed: {e}")
    return {'price': 2650.00, 'change': 0}

def get_crypto_price(symbol):
    try:
        ticker = yf.Ticker(f"{symbol}-USD")
        data = ticker.history(period="2d", timeout=3)
        if not data.empty:
            price = data['Close'].iloc[-1]
            return {'price': round(price, 2), 'change': 0}
    except Exception as e:
        print(f"{symbol} fetch failed: {e}")
    fallback = {'BTC': 65000, 'ETH': 3500, 'BNB': 600}
    return {'price': fallback.get(symbol, 100), 'change': 0}

def get_live_market_data():
    now = time.time()
    if _market_cache['data'] and (now - _market_cache['timestamp'] < CACHE_TTL):
        return _market_cache['data']

    gold = get_gold_price()
    crypto_data = []
    for symbol in ['BTC', 'ETH', 'BNB']:
        crypto = get_crypto_price(symbol)
        crypto_data.append({
            'symbol': symbol,
            'name': 'Bitcoin' if symbol == 'BTC' else 'Ethereum' if symbol == 'ETH' else 'Binance Coin',
            'price': crypto['price'],
            'change': 0
        })
    result = {'gold': gold, 'crypto': crypto_data}
    _market_cache['data'] = result
    _market_cache['timestamp'] = now
    return result

def generate_sample_data(asset, period):
    base_prices = {'GOLD': 2650, 'BTC': 65000, 'ETH': 3500, 'BNB': 600}
    base_price = base_prices.get(asset, 1000)
    dates = []
    prices = []
    current_date = datetime.now() - timedelta(days=period)
    price = base_price
    for i in range(period):
        dates.append(current_date.strftime('%Y-%m-%d'))
        change = random.uniform(-0.02, 0.02)
        price = price * (1 + change)
        prices.append(round(price, 2))
        current_date += timedelta(days=1)
    start_price = prices[0]
    end_price = prices[-1]
    change_percent = ((end_price - start_price) / start_price) * 100
    highest_price = max(prices)
    lowest_price = min(prices)
    volatility = random.uniform(10, 30)
    if change_percent > 5:
        trend = f"Strong upward trend of +{change_percent:.1f}% over {period} days"
    elif change_percent > 0:
        trend = f"Moderate upward trend of +{change_percent:.1f}% over {period} days"
    elif change_percent > -5:
        trend = f"Moderate downward trend of {change_percent:.1f}% over {period} days"
    else:
        trend = f"Strong downward trend of {change_percent:.1f}% over {period} days"
    historical_list = []
    for i in range(min(15, period)):
        idx = len(prices) - 1 - i
        if idx >= 0:
            historical_list.append({
                'date': dates[idx],
                'open': round(prices[idx] * random.uniform(0.98, 1.02), 2),
                'high': round(prices[idx] * random.uniform(1.01, 1.03), 2),
                'low': round(prices[idx] * random.uniform(0.97, 0.99), 2),
                'close': prices[idx],
                'volume': random.randint(1000000, 10000000)
            })
    return jsonify({
        'status': 'success',
        'dates': dates,
        'prices': prices,
        'performance': {
            'start_price': round(start_price, 2),
            'end_price': round(end_price, 2),
            'change_percent': round(change_percent, 2),
            'highest_price': round(highest_price, 2),
            'lowest_price': round(lowest_price, 2),
            'volatility': round(volatility, 2),
            'trend_analysis': trend
        },
        'historical_data': historical_list
    })

# ==================== BACKTESTING ENGINE ====================
def calculate_rsi_simple(prices, period=14):
    if len(prices) < period + 1:
        return 50
    deltas = [prices[i] - prices[i-1] for i in range(1, len(prices))]
    gains = [d if d > 0 else 0 for d in deltas]
    losses = [-d if d < 0 else 0 for d in deltas]
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def calculate_ma(prices, period):
    if len(prices) < period:
        return prices[-1] if prices else 0
    return sum(prices[-period:]) / period

# ==================== FALLBACK DATA FOR BACKTESTING ====================
def generate_fallback_historical_data(asset, period):
    """Generate sample historical data if Yahoo Finance fails"""
    base_prices = {'GOLD': 2650, 'BTC': 65000, 'ETH': 3500, 'BNB': 600}
    base_price = base_prices.get(asset, 1000)

    dates = []
    opens = []
    highs = []
    lows = []
    closes = []
    volumes = []

    current_date = datetime.now() - timedelta(days=period)
    price = base_price

    for i in range(period):
        dates.append(current_date)
        change = random.uniform(-0.025, 0.025)
        price = price * (1 + change)

        open_price = price * random.uniform(0.99, 1.01)
        high_price = max(open_price, price) * random.uniform(1.00, 1.02)
        low_price = min(open_price, price) * random.uniform(0.98, 1.00)
        close_price = price

        opens.append(round(open_price, 2))
        highs.append(round(high_price, 2))
        lows.append(round(low_price, 2))
        closes.append(round(close_price, 2))
        volumes.append(random.randint(1000000, 10000000))

        current_date += timedelta(days=1)

    df = pd.DataFrame({
        'Open': opens,
        'High': highs,
        'Low': lows,
        'Close': closes,
        'Volume': volumes
    }, index=pd.DatetimeIndex(dates))

    return df

def run_backtesting_engine(asset, period):
    symbol_map = {'GOLD': 'GLD', 'BTC': 'BTC-USD', 'ETH': 'ETH-USD', 'BNB': 'BNB-USD'}
    symbol = symbol_map.get(asset, 'GLD')
    end_date = datetime.now()
    start_date = end_date - timedelta(days=period + 30)

    data = None
    try:
        ticker = yf.Ticker(symbol)
        data = ticker.history(start=start_date, end=end_date, interval="1d", timeout=5)
        if data is None or data.empty or len(data) < 20:
            print(f"Yahoo Finance returned insufficient data for {symbol}, using fallback...")
            data = generate_fallback_historical_data(asset, period + 30)
    except Exception as e:
        print(f"Yahoo Finance fetch failed for {symbol}: {e}")
        data = generate_fallback_historical_data(asset, period + 30)

    if data is None or data.empty or len(data) < 20:
        print(f"Backtest aborted: not enough data for {asset}")
        return None

    try:
        closes = data['Close'].tolist()
        dates = data.index.strftime('%Y-%m-%d').tolist()

        initial_capital = 10000.0
        cash = initial_capital
        holdings = 0.0
        position = False
        total_trades = 0
        correct_predictions = 0
        portfolio_values = [initial_capital]
        trade_history = []

        buy_hold_start = closes[-period] if len(closes) > period else closes[0]
        start_idx = max(14, len(closes) - period)

        for i in range(start_idx, len(closes)):
            current_price = closes[i]
            historical_prices = closes[:i + 1]

            rsi = calculate_rsi_simple(historical_prices)
            ma_20 = calculate_ma(historical_prices, 20)
            ma_50 = calculate_ma(historical_prices, 50)

            action = 'HOLD'
            if rsi < 30 and current_price < ma_20:
                action = 'BUY'
            elif rsi > 70 and current_price > ma_20:
                action = 'SELL'
            elif current_price > ma_20 and ma_20 > ma_50:
                action = 'BUY'
            elif current_price < ma_20 and ma_20 < ma_50:
                action = 'SELL'

            if action == 'BUY' and not position and cash > 0:
                holdings = cash / current_price
                cash = 0
                position = True
                total_trades += 1
                trade_history.append({
                    'date': dates[i],
                    'action': 'BUY',
                    'price': round(current_price, 2),
                    'quantity': round(holdings, 4)
                })
            elif action == 'SELL' and position and holdings > 0:
                cash = holdings * current_price
                holdings = 0
                position = False
                total_trades += 1
                trade_history.append({
                    'date': dates[i],
                    'action': 'SELL',
                    'price': round(current_price, 2),
                    'quantity': round(holdings, 4)
                })

            current_value = cash + (holdings * current_price)
            portfolio_values.append(current_value)

            if i < len(closes) - 1 and action in ['BUY', 'SELL']:
                next_price = closes[i + 1]
                if action == 'BUY' and next_price > current_price:
                    correct_predictions += 1
                elif action == 'SELL' and next_price < current_price:
                    correct_predictions += 1

        final_value = cash + (holdings * closes[-1])
        total_return = ((final_value - initial_capital) / initial_capital) * 100
        buy_hold_return = ((closes[-1] - buy_hold_start) / buy_hold_start) * 100
        win_rate = (correct_predictions / total_trades * 100) if total_trades > 0 else 0

        peak = portfolio_values[0]
        max_drawdown = 0
        for value in portfolio_values:
            if value > peak:
                peak = value
            drawdown = ((peak - value) / peak) * 100
            if drawdown > max_drawdown:
                max_drawdown = drawdown

        return {
            'asset': asset,
            'period': period,
            'initial_capital': initial_capital,
            'final_value': round(final_value, 2),
            'total_return': round(total_return, 2),
            'buy_hold_return': round(buy_hold_return, 2),
            'win_rate': round(win_rate, 2),
            'total_trades': total_trades,
            'correct_predictions': correct_predictions,
            'max_drawdown': round(max_drawdown, 2),
            'dates': dates[start_idx:],
            'portfolio_values': [round(v, 2) for v in portfolio_values[1:]],
            'buy_hold_values': [round(buy_hold_start * (closes[i] / buy_hold_start), 2) for i in range(start_idx, len(closes))],
            'trade_history': trade_history[-10:]
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"Backtest error: {e}")
        return None

def send_ai_notification_if_changed(user, asset, action, confidence, reason):
    if not user.ai_notifications_enabled:
        return False
    last_action = session.get(f'last_ai_action_{user.id}', None)
    if last_action is not None and last_action != action:
        if user.last_notification_sent:
            time_diff = datetime.utcnow() - user.last_notification_sent
            if time_diff.seconds < 300:
                return False
        user.last_notification_sent = datetime.utcnow()
        db.session.commit()
        action_icon = "🟢" if action == "BUY" else "🔴" if action == "SELL" else "🟡"
        message = f"{action_icon} AI Alert: {action} signal for {asset}! (Confidence: {confidence}%) - {reason}"
        notification = NotificationHistory(
            user_id=user.id,
            asset_name=asset,
            action=action,
            confidence=confidence,
            message=message
        )
        db.session.add(notification)
        db.session.commit()
        session['notification_message'] = message
        session['notification_type'] = 'info'
        session[f'last_ai_action_{user.id}'] = action
        return True
    session[f'last_ai_action_{user.id}'] = action
    return False

# ==================== AUTHENTICATION ROUTES ====================
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        if not is_gmail_only(email):
            flash('Only @gmail.com email addresses are allowed to login!', 'danger')
            return redirect(url_for('login'))
        user = User.query.filter_by(email=email).first()
        if user and bcrypt.check_password_hash(user.password_hash, password):
            login_user(user, remember=True)
            flash('Login successful!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        if not is_gmail_only(email):
            flash('Only @gmail.com email addresses are allowed to register!', 'danger')
            return redirect(url_for('register'))
        if password != confirm_password:
            flash('Passwords do not match!', 'danger')
            return redirect(url_for('register'))
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('Email already registered!', 'danger')
            return redirect(url_for('register'))
        existing_username = User.query.filter_by(username=username).first()
        if existing_username:
            flash('Username already taken!', 'danger')
            return redirect(url_for('register'))
        if len(password) < 6:
            flash('Password must be at least 6 characters!', 'danger')
            return redirect(url_for('register'))
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        new_user = User(username=username, email=email, password_hash=hashed_password)
        db.session.add(new_user)
        db.session.commit()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

# ==================== MAIN ROUTES ====================
@app.route('/dashboard')
@login_required
def dashboard():
    notification_message = session.pop('notification_message', None)
    notification_type = session.pop('notification_type', None)
    if notification_message:
        flash(notification_message, notification_type)
    return render_template('dashboard.html', username=current_user.username, user=current_user)

@app.route('/portfolio')
@login_required
def portfolio():
    session.pop('notification_message', None)
    session.pop('notification_type', None)
    holdings = Portfolio.query.filter_by(user_id=current_user.id).all()
    return render_template('portfolio.html', holdings=holdings)

@app.route('/historical')
@login_required
def historical():
    return render_template('historical.html', username=current_user.username)

@app.route('/backtest')
@login_required
def backtest():
    past_results = BacktestResult.query.filter_by(user_id=current_user.id).order_by(BacktestResult.created_at.desc()).limit(10).all()
    return render_template('backtest.html', username=current_user.username, past_results=past_results)

@app.route('/feedback')
@login_required
def feedback():
    past_feedback = Feedback.query.filter_by(user_id=current_user.id).order_by(Feedback.submitted_at.desc()).all()
    return render_template('feedback.html', username=current_user.username, past_feedback=past_feedback)

# ==================== REPORTS ROUTE ====================
@app.route('/reports')
@login_required
def reports():
    past_reports = ReportHistory.query.filter_by(user_id=current_user.id).order_by(ReportHistory.generated_at.desc()).limit(10).all()
    return render_template('reports.html', username=current_user.username, past_reports=past_reports)

@app.route('/help')
@login_required
def help():
    return render_template('help.html', username=current_user.username)

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html', user=current_user)

# ==================== NOTIFICATION SETTINGS ROUTE ====================
@app.route('/update-notification-settings', methods=['POST'])
@login_required
def update_notification_settings():
    data = request.get_json()
    ai_enabled = data.get('ai_notifications_enabled', True)
    price_enabled = data.get('price_alerts_enabled', True)
    current_user.ai_notifications_enabled = ai_enabled
    current_user.price_alerts_enabled = price_enabled
    db.session.commit()
    status = "ON" if ai_enabled else "OFF"
    session['notification_message'] = f'AI Notifications turned {status}!'
    session['notification_type'] = 'success'
    return jsonify({'status': 'success', 'message': f'Notifications {status}'})

@app.route('/get-notification-status')
@login_required
def get_notification_status():
    return jsonify({
        'ai_notifications_enabled': current_user.ai_notifications_enabled,
        'price_alerts_enabled': current_user.price_alerts_enabled
    })

@app.route('/get-notification-history')
@login_required
def get_notification_history():
    notifications = NotificationHistory.query.filter_by(user_id=current_user.id).order_by(NotificationHistory.sent_at.desc()).limit(20).all()
    return jsonify([{
        'asset': n.asset_name,
        'action': n.action,
        'confidence': n.confidence,
        'message': n.message,
        'time': n.sent_at.strftime('%Y-%m-%d %H:%M:%S')
    } for n in notifications])

# ==================== PROFILE ROUTES ====================
@app.route('/update-profile', methods=['POST'])
@login_required
def update_profile():
    username = request.form.get('username')
    email = request.form.get('email')
    if not is_gmail_only(email):
        flash('Only @gmail.com email addresses are allowed!', 'danger')
        return redirect(url_for('profile'))
    existing_user = User.query.filter_by(email=email).first()
    if existing_user and existing_user.id != current_user.id:
        flash('Email already in use!', 'danger')
        return redirect(url_for('profile'))
    current_user.username = username
    current_user.email = email
    db.session.commit()
    flash('Profile updated successfully!', 'success')
    return redirect(url_for('profile'))

@app.route('/update-password', methods=['POST'])
@login_required
def update_password():
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    if not bcrypt.check_password_hash(current_user.password_hash, current_password):
        flash('Current password is incorrect!', 'danger')
        return redirect(url_for('profile'))
    if new_password != confirm_password:
        flash('New passwords do not match!', 'danger')
        return redirect(url_for('profile'))
    if len(new_password) < 6:
        flash('Password must be at least 6 characters!', 'danger')
        return redirect(url_for('profile'))
    current_user.password_hash = bcrypt.generate_password_hash(new_password).decode('utf-8')
    db.session.commit()
    flash('Password updated successfully!', 'success')
    return redirect(url_for('profile'))

@app.route('/upload-profile-pic', methods=['POST'])
@login_required
def upload_profile_pic():
    if 'profile_pic' not in request.files:
        flash('No file selected', 'danger')
        return redirect(url_for('profile'))
    file = request.files['profile_pic']
    if file.filename == '':
        flash('No file selected', 'danger')
        return redirect(url_for('profile'))
    if file and allowed_file(file.filename):
        filename = secure_filename(f"user_{current_user.id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.{file.filename.rsplit('.', 1)[1].lower()}")
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        if current_user.profile_picture != 'default.png':
            old_path = os.path.join(app.config['UPLOAD_FOLDER'], current_user.profile_picture)
            if os.path.exists(old_path):
                os.remove(old_path)
        current_user.profile_picture = filename
        db.session.commit()
        flash('Profile picture updated!', 'success')
    else:
        flash('Invalid file type. Use PNG, JPG, JPEG, or GIF', 'danger')
    return redirect(url_for('profile'))

@app.route('/remove-profile-pic', methods=['POST'])
@login_required
def remove_profile_pic():
    try:
        if current_user.profile_picture != 'default.png':
            old_path = os.path.join(app.config['UPLOAD_FOLDER'], current_user.profile_picture)
            if os.path.exists(old_path):
                os.remove(old_path)
        current_user.profile_picture = 'default.png'
        db.session.commit()
        return jsonify({'success': True, 'message': 'Profile picture removed successfully'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/get-stats')
@login_required
def get_stats():
    holdings = Portfolio.query.filter_by(user_id=current_user.id).all()
    total_investment = sum(h.quantity * h.purchase_price for h in holdings)
    notification_count = NotificationHistory.query.filter_by(user_id=current_user.id).count()
    return jsonify({
        'total_investment': round(total_investment, 2),
        'ai_suggestions': notification_count,
        'alerts': notification_count
    })

# ==================== API ROUTES ====================
@app.route('/api/market-data')
@login_required
def market_data():
    return jsonify(get_live_market_data())

@app.route('/api/portfolio-holdings')
@login_required
def portfolio_holdings():
    holdings = Portfolio.query.filter_by(user_id=current_user.id).all()
    return jsonify([{
        'id': h.id,
        'asset_type': h.asset_type,
        'asset_symbol': h.asset_symbol,
        'quantity': h.quantity,
        'purchase_price': h.purchase_price
    } for h in holdings])

@app.route('/api/ai-suggestions')
@login_required
def ai_suggestions():
    suggestions = []
    market_data = get_live_market_data()
    gold_pred = ai_engine.get_prediction('GOLD')
    gold_pred['current_price'] = market_data['gold']['price']
    suggestions.append({
        'asset': 'Gold',
        'action': gold_pred['action'],
        'confidence': gold_pred['confidence'],
        'reason': gold_pred['reason'],
        'current_price': gold_pred['current_price'],
        'price_change': gold_pred['price_change'],
        'rsi': gold_pred['rsi'],
        'volatility': gold_pred['volatility']
    })
    crypto_symbols = ['BTC-USD', 'ETH-USD', 'BNB-USD']
    asset_names = ['Bitcoin', 'Ethereum', 'BNB']
    for idx, symbol in enumerate(crypto_symbols):
        name = asset_names[idx]
        pred = ai_engine.get_prediction(symbol)
        if idx < len(market_data['crypto']):
            pred['current_price'] = market_data['crypto'][idx]['price']
        suggestions.append({
            'asset': name,
            'action': pred['action'],
            'confidence': pred['confidence'],
            'reason': pred['reason'],
            'current_price': pred['current_price'],
            'price_change': pred['price_change'],
            'rsi': pred['rsi'],
            'volatility': pred['volatility']
        })
    buy_suggestions = [s for s in suggestions if s['action'] == 'BUY']
    if buy_suggestions:
        best = max(buy_suggestions, key=lambda x: x['confidence'])
    else:
        sell_suggestions = [s for s in suggestions if s['action'] == 'SELL']
        if sell_suggestions:
            best = max(sell_suggestions, key=lambda x: x['confidence'])
        else:
            best = max(suggestions, key=lambda x: x['confidence'])
    send_ai_notification_if_changed(current_user, best['asset'], best['action'], best['confidence'], best['reason'])
    return jsonify(suggestions)

@app.route('/api/run-backtest', methods=['POST'])
@login_required
def run_backtest_api():
    try:
        data = request.get_json()
        asset = data.get('asset', 'GOLD')
        period = int(data.get('period', 30))
        if period not in [30, 60, 90]:
            period = 30
        if asset not in ['GOLD', 'BTC', 'ETH', 'BNB']:
            asset = 'GOLD'
        result = run_backtesting_engine(asset, period)
        if result is None:
            return jsonify({'status': 'error', 'message': 'Could not fetch sufficient historical data. Please try again later.'}), 400
        backtest_record = BacktestResult(
            user_id=current_user.id,
            asset=asset,
            period=period,
            total_return=result['total_return'],
            buy_hold_return=result['buy_hold_return'],
            win_rate=result['win_rate'],
            total_trades=result['total_trades'],
            correct_predictions=result['correct_predictions'],
            max_drawdown=result['max_drawdown']
        )
        db.session.add(backtest_record)
        db.session.commit()
        return jsonify({'status': 'success', 'data': result})
    except Exception as e:
        print(f"Backtest API error: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/submit-feedback', methods=['POST'])
@login_required
def submit_feedback():
    try:
        data = request.get_json()
        category = data.get('category', 'other')
        rating = data.get('rating', None)
        subject = data.get('subject', '').strip()
        message = data.get('message', '').strip()
        if not subject:
            return jsonify({'status': 'error', 'message': 'Subject is required'}), 400
        if not message:
            return jsonify({'status': 'error', 'message': 'Message is required'}), 400
        if len(subject) > 200:
            return jsonify({'status': 'error', 'message': 'Subject too long (max 200 characters)'}), 400
        if len(message) > 2000:
            return jsonify({'status': 'error', 'message': 'Message too long (max 2000 characters)'}), 400
        feedback_record = Feedback(
            user_id=current_user.id,
            category=category,
            rating=int(rating) if rating else None,
            subject=subject,
            message=message
        )
        db.session.add(feedback_record)
        db.session.commit()
        return jsonify({'status': 'success', 'message': 'Thank you! Your feedback has been submitted successfully.', 'feedback_id': feedback_record.id})
    except Exception as e:
        print(f"Feedback API error: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/get-feedback')
@login_required
def get_feedback():
    feedbacks = Feedback.query.filter_by(user_id=current_user.id).order_by(Feedback.submitted_at.desc()).all()
    return jsonify([{
        'id': f.id,
        'category': f.category,
        'rating': f.rating,
        'subject': f.subject,
        'message': f.message,
        'status': f.status,
        'submitted_at': f.submitted_at.strftime('%Y-%m-%d %H:%M')
    } for f in feedbacks])

@app.route('/api/historical-data')
@login_required
def historical_data():
    asset = request.args.get('asset', 'GOLD')
    period = int(request.args.get('period', 30))
    symbol_map = {'GOLD': 'GLD', 'BTC': 'BTC-USD', 'ETH': 'ETH-USD', 'BNB': 'BNB-USD'}
    symbol = symbol_map.get(asset, 'GLD')
    end_date = datetime.now()
    start_date = end_date - timedelta(days=period)
    try:
        ticker = yf.Ticker(symbol)
        data = ticker.history(start=start_date, end=end_date, interval="1d", timeout=5)
        if data.empty:
            return generate_sample_data(asset, period)
        dates = data.index.strftime('%Y-%m-%d').tolist()
        prices = data['Close'].round(2).tolist()
        if len(prices) < 2:
            return generate_sample_data(asset, period)
        start_price = prices[0]
        end_price = prices[-1]
        change_percent = ((end_price - start_price) / start_price) * 100
        highest_price = max(prices)
        lowest_price = min(prices)
        price_series = pd.Series(prices)
        returns = price_series.pct_change().dropna()
        volatility = returns.std() * (252 ** 0.5) * 100 if len(returns) > 0 else 15
        if change_percent > 5:
            trend = f"Strong upward trend of +{change_percent:.1f}% over {period} days"
        elif change_percent > 0:
            trend = f"Moderate upward trend of +{change_percent:.1f}% over {period} days"
        elif change_percent > -5:
            trend = f"Moderate downward trend of {change_percent:.1f}% over {period} days"
        else:
            trend = f"Strong downward trend of {change_percent:.1f}% over {period} days"
        historical_list = []
        for i in range(min(15, len(data))):
            idx = len(data) - 1 - i
            if idx >= 0:
                row = data.iloc[idx]
                historical_list.append({
                    'date': data.index[idx].strftime('%Y-%m-%d'),
                    'open': round(row['Open'], 2),
                    'high': round(row['High'], 2),
                    'low': round(row['Low'], 2),
                    'close': round(row['Close'], 2),
                    'volume': int(row['Volume']) if row['Volume'] else 0
                })
        return jsonify({
            'status': 'success',
            'dates': dates,
            'prices': prices,
            'performance': {
                'start_price': round(start_price, 2),
                'end_price': round(end_price, 2),
                'change_percent': round(change_percent, 2),
                'highest_price': round(highest_price, 2),
                'lowest_price': round(lowest_price, 2),
                'volatility': round(volatility, 2),
                'trend_analysis': trend
            },
            'historical_data': historical_list
        })
    except Exception as e:
        return generate_sample_data(asset, period)

@app.route('/api/train-model', methods=['POST'])
@login_required
def train_model():
    success = ai_engine.train_model()
    if success:
        return jsonify({'status': 'success', 'message': 'AI Model trained successfully!'})
    else:
        return jsonify({'status': 'error', 'message': 'Failed to train model'}), 500

# ==================== REPORTING FUNCTIONS ====================
def get_portfolio_data():
    """Fetch user portfolio with current prices and calculations"""
    holdings = Portfolio.query.filter_by(user_id=current_user.id).all()
    market_data = get_live_market_data()

    prices = {}
    prices['XAU'] = market_data['gold']['price']
    prices['GOLD'] = market_data['gold']['price']
    for crypto in market_data['crypto']:
        prices[crypto['symbol']] = crypto['price']

    portfolio_items = []
    total_investment = 0
    total_current_value = 0

    for h in holdings:
        current_price = prices.get(h.asset_symbol, 0)
        invested = h.quantity * h.purchase_price
        current_val = h.quantity * current_price
        pnl = current_val - invested
        pnl_pct = (pnl / invested * 100) if invested > 0 else 0

        total_investment += invested
        total_current_value += current_val

        portfolio_items.append({
            'asset_type': h.asset_type,
            'symbol': h.asset_symbol,
            'quantity': h.quantity,
            'purchase_price': h.purchase_price,
            'current_price': current_price,
            'invested': invested,
            'current_value': current_val,
            'pnl': pnl,
            'pnl_percent': pnl_pct
        })

    total_return = total_current_value - total_investment
    total_return_pct = (total_return / total_investment * 100) if total_investment > 0 else 0

    return {
        'items': portfolio_items,
        'total_investment': total_investment,
        'total_current_value': total_current_value,
        'total_return': total_return,
        'total_return_pct': total_return_pct
    }

# ==================== PDF REPORT GENERATION ====================
@app.route('/download/portfolio-pdf')
@login_required
def download_portfolio_pdf():
    try:
        portfolio = get_portfolio_data()

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.5*inch, bottomMargin=0.5*inch)
        story = []
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#0a1628'),
            spaceAfter=10,
            alignment=TA_CENTER
        )

        subtitle_style = ParagraphStyle(
            'CustomSubtitle',
            parent=styles['Normal'],
            fontSize=12,
            textColor=colors.HexColor('#666666'),
            spaceAfter=20,
            alignment=TA_CENTER
        )

        heading_style = ParagraphStyle(
            'CustomHeading',
            parent=styles['Heading2'],
            fontSize=14,
            textColor=colors.HexColor('#0a1628'),
            spaceBefore=15,
            spaceAfter=10
        )

        story.append(Paragraph("SmartWealth AI", title_style))
        story.append(Paragraph("Portfolio Performance Report", subtitle_style))
        story.append(Spacer(1, 10))

        user_info = f"""
        <b>User:</b> {current_user.username}<br/>
        <b>Email:</b> {current_user.email}<br/>
        <b>Report Date:</b> {datetime.now().strftime('%B %d, %Y at %I:%M %p')}
        """
        story.append(Paragraph(user_info, styles['Normal']))
        story.append(Spacer(1, 20))

        story.append(Paragraph("Portfolio Summary", heading_style))

        summary_data = [
            ['Metric', 'Value'],
            ['Total Investment', f"${portfolio['total_investment']:,.2f}"],
            ['Current Value', f"${portfolio['total_current_value']:,.2f}"],
            ['Total Return', f"${portfolio['total_return']:,.2f}"],
            ['Return %', f"{portfolio['total_return_pct']:+.2f}%"],
            ['Number of Holdings', str(len(portfolio['items']))]
        ]

        summary_table = Table(summary_data, colWidths=[3*inch, 3*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#00d4ff')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f5f5f5')),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#dddddd')),
            ('FONTSIZE', (0, 1), (-1, -1), 11),
            ('TOPPADDING', (0, 1), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 8),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 20))

        story.append(Paragraph("Holdings Details", heading_style))

        if portfolio['items']:
            holdings_data = [['Asset', 'Symbol', 'Qty', 'Buy Price', 'Curr Price', 'Value', 'P&L', 'P&L %']]

            for item in portfolio['items']:
                holdings_data.append([
                    item['asset_type'].capitalize(),
                    item['symbol'],
                    f"{item['quantity']:.4f}",
                    f"${item['purchase_price']:,.2f}",
                    f"${item['current_price']:,.2f}",
                    f"${item['current_value']:,.2f}",
                    f"${item['pnl']:+,.2f}",
                    f"{item['pnl_percent']:+.2f}%"
                ])

            holdings_table = Table(holdings_data, colWidths=[0.8*inch, 0.7*inch, 0.8*inch, 1*inch, 1*inch, 1.1*inch, 0.9*inch, 0.7*inch])
            holdings_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0a1628')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#dddddd')),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('TOPPADDING', (0, 1), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f9f9f9')]),
            ]))
            story.append(holdings_table)
        else:
            story.append(Paragraph("No holdings found. Add investments to generate a detailed report.", styles['Normal']))

        story.append(Spacer(1, 20))

        footer = f"""
        <b>Disclaimer:</b> This report is generated by SmartWealth AI for informational purposes only.
        It does not constitute financial advice. Please consult with a financial advisor before making investment decisions.
        """
        story.append(Paragraph(footer, styles['Normal']))

        doc.build(story)
        buffer.seek(0)

        report_record = ReportHistory(user_id=current_user.id, report_type='portfolio_pdf')
        db.session.add(report_record)
        db.session.commit()

        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"portfolio_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
            mimetype='application/pdf'
        )
    except Exception as e:
        print(f"PDF generation error: {e}")
        flash(f'Error generating PDF: {str(e)}', 'danger')
        return redirect(url_for('reports'))

# ==================== EXCEL REPORT GENERATION ====================
@app.route('/download/portfolio-excel')
@login_required
def download_portfolio_excel():
    try:
        portfolio = get_portfolio_data()

        wb = Workbook()
        ws = wb.active
        ws.title = "Portfolio Report"

        header_fill = PatternFill(start_color="0A1628", end_color="0A1628", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, size=12)
        title_font = Font(bold=True, size=16, color="0A1628")
        subtitle_font = Font(bold=True, size=12, color="0A1628")
        border = Border(
            left=Side(style='thin', color='DDDDDD'),
            right=Side(style='thin', color='DDDDDD'),
            top=Side(style='thin', color='DDDDDD'),
            bottom=Side(style='thin', color='DDDDDD')
        )
        center_align = Alignment(horizontal='center', vertical='center')

        ws.merge_cells('A1:H1')
        ws['A1'] = "SmartWealth AI - Portfolio Report"
        ws['A1'].font = title_font
        ws['A1'].alignment = center_align
        ws.row_dimensions[1].height = 30

        ws['A3'] = "User:"
        ws['B3'] = current_user.username
        ws['A3'].font = subtitle_font
        ws['A4'] = "Email:"
        ws['B4'] = current_user.email
        ws['A4'].font = subtitle_font
        ws['A5'] = "Report Date:"
        ws['B5'] = datetime.now().strftime('%B %d, %Y at %I:%M %p')
        ws['A5'].font = subtitle_font

        ws['A7'] = "Portfolio Summary"
        ws['A7'].font = subtitle_font
        ws.merge_cells('A7:H7')

        summary_data = [
            ['Metric', 'Value'],
            ['Total Investment', portfolio['total_investment']],
            ['Current Value', portfolio['total_current_value']],
            ['Total Return', portfolio['total_return']],
            ['Return %', portfolio['total_return_pct']],
            ['Number of Holdings', len(portfolio['items'])]
        ]

        for row_idx, row_data in enumerate(summary_data, start=8):
            for col_idx, value in enumerate(row_data, start=1):
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                cell.border = border
                if row_idx == 8:
                    cell.fill = header_fill
                    cell.font = header_font
                    cell.alignment = center_align

        start_row = 16
        ws.cell(row=start_row, column=1, value="Holdings Details").font = subtitle_font
        ws.merge_cells(f'A{start_row}:H{start_row}')

        headers = ['Asset', 'Symbol', 'Quantity', 'Buy Price', 'Current Price', 'Value', 'P&L', 'P&L %']
        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=start_row+1, column=col_idx, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center_align
            cell.border = border

        for row_idx, item in enumerate(portfolio['items'], start=start_row+2):
            data = [
                item['asset_type'].capitalize(),
                item['symbol'],
                item['quantity'],
                item['purchase_price'],
                item['current_price'],
                item['current_value'],
                item['pnl'],
                item['pnl_percent']
            ]
            for col_idx, value in enumerate(data, start=1):
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                cell.border = border
                cell.alignment = center_align
                if col_idx in [4, 5, 6, 7]:
                    cell.number_format = '$#,##0.00'
                elif col_idx == 8:
                    cell.number_format = '0.00"%"'

        column_widths = [12, 12, 12, 14, 14, 14, 14, 12]
        for i, width in enumerate(column_widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = width

        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)

        report_record = ReportHistory(user_id=current_user.id, report_type='portfolio_excel')
        db.session.add(report_record)
        db.session.commit()

        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"portfolio_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
    except Exception as e:
        print(f"Excel generation error: {e}")
        flash(f'Error generating Excel: {str(e)}', 'danger')
        return redirect(url_for('reports'))

# ==================== AI SUGGESTIONS PDF ====================
@app.route('/download/ai-suggestions-pdf')
@login_required
def download_ai_suggestions_pdf():
    try:
        market_data = get_live_market_data()
        suggestions = []

        gold_pred = ai_engine.get_prediction('GOLD')
        gold_pred['current_price'] = market_data['gold']['price']
        suggestions.append({'asset': 'Gold', **gold_pred})

        for idx, symbol in enumerate(['BTC-USD', 'ETH-USD', 'BNB-USD']):
            name = ['Bitcoin', 'Ethereum', 'BNB'][idx]
            pred = ai_engine.get_prediction(symbol)
            if idx < len(market_data['crypto']):
                pred['current_price'] = market_data['crypto'][idx]['price']
            suggestions.append({'asset': name, **pred})

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.5*inch, bottomMargin=0.5*inch)
        story = []
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'], fontSize=24, textColor=colors.HexColor('#0a1628'), spaceAfter=10, alignment=TA_CENTER)
        subtitle_style = ParagraphStyle('CustomSubtitle', parent=styles['Normal'], fontSize=12, textColor=colors.HexColor('#666666'), spaceAfter=20, alignment=TA_CENTER)
        heading_style = ParagraphStyle('CustomHeading', parent=styles['Heading2'], fontSize=14, textColor=colors.HexColor('#0a1628'), spaceBefore=15, spaceAfter=10)

        story.append(Paragraph("SmartWealth AI", title_style))
        story.append(Paragraph("AI Investment Suggestions Report", subtitle_style))
        story.append(Spacer(1, 10))

        user_info = f"""
        <b>User:</b> {current_user.username}<br/>
        <b>Report Date:</b> {datetime.now().strftime('%B %d, %Y at %I:%M %p')}
        """
        story.append(Paragraph(user_info, styles['Normal']))
        story.append(Spacer(1, 20))

        story.append(Paragraph("Current AI Recommendations", heading_style))

        for s in suggestions:
            action_color = '#00cc66' if s['action'] == 'BUY' else '#ff4444' if s['action'] == 'SELL' else '#ffaa00'

            suggestion_html = f"""
            <b>Asset:</b> {s['asset']}<br/>
            <b>Action:</b> <font color="{action_color}"><b>{s['action']}</b></font><br/>
            <b>Confidence:</b> {s['confidence']}%<br/>
            <b>Current Price:</b> ${s['current_price']:,.2f}<br/>
            <b>RSI:</b> {s['rsi']}<br/>
            <b>Volatility:</b> {s['volatility']}%<br/>
            <b>Reason:</b> {s['reason']}
            """
            story.append(Paragraph(suggestion_html, styles['Normal']))
            story.append(Spacer(1, 15))

        story.append(Spacer(1, 20))

        footer = """
        <b>Disclaimer:</b> AI suggestions are for informational purposes only and not financial advice.
        """
        story.append(Paragraph(footer, styles['Normal']))

        doc.build(story)
        buffer.seek(0)

        report_record = ReportHistory(user_id=current_user.id, report_type='ai_pdf')
        db.session.add(report_record)
        db.session.commit()

        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"ai_suggestions_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
            mimetype='application/pdf'
        )
    except Exception as e:
        print(f"AI PDF generation error: {e}")
        flash(f'Error generating PDF: {str(e)}', 'danger')
        return redirect(url_for('reports'))

# ==================== PERFORMANCE PDF ====================
@app.route('/download/performance-pdf')
@login_required
def download_performance_pdf():
    try:
        backtests = BacktestResult.query.filter_by(user_id=current_user.id).order_by(BacktestResult.created_at.desc()).limit(10).all()

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.5*inch, bottomMargin=0.5*inch)
        story = []
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'], fontSize=24, textColor=colors.HexColor('#0a1628'), spaceAfter=10, alignment=TA_CENTER)
        subtitle_style = ParagraphStyle('CustomSubtitle', parent=styles['Normal'], fontSize=12, textColor=colors.HexColor('#666666'), spaceAfter=20, alignment=TA_CENTER)
        heading_style = ParagraphStyle('CustomHeading', parent=styles['Heading2'], fontSize=14, textColor=colors.HexColor('#0a1628'), spaceBefore=15, spaceAfter=10)

        story.append(Paragraph("SmartWealth AI", title_style))
        story.append(Paragraph("Strategy Performance Report", subtitle_style))
        story.append(Spacer(1, 10))

        story.append(Paragraph(f"<b>User:</b> {current_user.username}", styles['Normal']))
        story.append(Paragraph(f"<b>Report Date:</b> {datetime.now().strftime('%B %d, %Y')}", styles['Normal']))
        story.append(Spacer(1, 20))

        story.append(Paragraph("Backtest Results History", heading_style))

        if backtests:
            data = [['Date', 'Asset', 'Period', 'AI Return', 'B&H Return', 'Win Rate', 'Trades']]
            for b in backtests:
                data.append([
                    b.created_at.strftime('%Y-%m-%d'),
                    b.asset,
                    f"{b.period}d",
                    f"{b.total_return:+.2f}%",
                    f"{b.buy_hold_return:+.2f}%",
                    f"{b.win_rate:.1f}%",
                    str(b.total_trades)
                ])

            table = Table(data, colWidths=[1.2*inch, 0.8*inch, 0.8*inch, 1*inch, 1*inch, 0.9*inch, 0.8*inch])
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0a1628')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#dddddd')),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f9f9f9')]),
            ]))
            story.append(table)
        else:
            story.append(Paragraph("No backtest results found. Run a backtest to generate performance data.", styles['Normal']))

        doc.build(story)
        buffer.seek(0)

        report_record = ReportHistory(user_id=current_user.id, report_type='performance_pdf')
        db.session.add(report_record)
        db.session.commit()

        return send_file(
            buffer,
            as_attachment=True,
            download_name=f"performance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf",
            mimetype='application/pdf'
        )
    except Exception as e:
        print(f"Performance PDF error: {e}")
        flash(f'Error generating PDF: {str(e)}', 'danger')
        return redirect(url_for('reports'))

# ==================== PORTFOLIO ROUTES ====================
@app.route('/add-holding', methods=['POST'])
@login_required
def add_holding():
    new_holding = Portfolio(
        user_id=current_user.id,
        asset_type=request.form.get('asset_type'),
        asset_symbol=request.form.get('asset_symbol').upper(),
        quantity=float(request.form.get('quantity')),
        purchase_price=float(request.form.get('purchase_price'))
    )
    db.session.add(new_holding)
    db.session.commit()
    flash('Holding added successfully!', 'success')
    return redirect(url_for('portfolio'))

@app.route('/delete-holding/<int:id>')
@login_required
def delete_holding(id):
    holding = Portfolio.query.get_or_404(id)
    if holding.user_id == current_user.id:
        db.session.delete(holding)
        db.session.commit()
        flash('Holding removed', 'success')
    return redirect(url_for('portfolio'))

# ==================== RUN APP ====================
if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5000)