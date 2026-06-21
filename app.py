

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_bcrypt import Bcrypt
from datetime import datetime, timedelta
import yfinance as yf
import requests
import pandas as pd
import random
import os
from werkzeug.utils import secure_filename

# Import the REAL AI engine
from ai_engine import ai_engine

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
    """Sirf @gmail.com wali emails allow karega"""
    return email.endswith('@gmail.com')

# ==================== DATABASE MODELS ====================
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    profile_picture = db.Column(db.String(200), default='default.png')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # ========== NOTIFICATION SETTINGS ==========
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

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

with app.app_context():
    db.create_all()

# ==================== API FUNCTIONS ====================
def get_gold_price():
    try:
        ticker = yf.Ticker("GLD")
        data = ticker.history(period="2d")
        if not data.empty:
            price = data['Close'].iloc[-1]
            return {'price': round(price, 2), 'change': 0}
    except:
        pass
    return {'price': 2650.00, 'change': 0}

def get_crypto_price(symbol):
    try:
        ticker = yf.Ticker(f"{symbol}-USD")
        data = ticker.history(period="2d")
        if not data.empty:
            price = data['Close'].iloc[-1]
            return {'price': round(price, 2), 'change': 0}
    except:
        pass
    fallback = {'BTC': 65000, 'ETH': 3500, 'BNB': 600}
    return {'price': fallback.get(symbol, 100), 'change': 0}

def get_live_market_data():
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
    return {'gold': gold, 'crypto': crypto_data}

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

# Store last AI action in session (not database)
def send_ai_notification_if_changed(user, asset, action, confidence, reason):
    """Send notification ONLY if action has changed since last time"""
    if not user.ai_notifications_enabled:
        return False
    
    # Get last action from session (not database)
    last_action = session.get(f'last_ai_action_{user.id}', None)
    
    # Only send notification if action changed AND last_action exists
    if last_action is not None and last_action != action:
        # Check if last notification was sent less than 5 minutes ago (avoid spam)
        if user.last_notification_sent:
            time_diff = datetime.utcnow() - user.last_notification_sent
            if time_diff.seconds < 300:  # 5 minutes
                return False
        
        # Update last notification time
        user.last_notification_sent = datetime.utcnow()
        db.session.commit()
        
        # Create notification message
        action_icon = "🟢" if action == "BUY" else "🔴" if action == "SELL" else "🟡"
        message = f"{action_icon} AI Alert: {action} signal for {asset}! (Confidence: {confidence}%) - {reason}"
        
        # Save to notification history
        notification = NotificationHistory(
            user_id=user.id,
            asset_name=asset,
            action=action,
            confidence=confidence,
            message=message
        )
        db.session.add(notification)
        db.session.commit()
        
        # Store in session for flash message (ONLY FOR DASHBOARD)
        session['notification_message'] = message
        session['notification_type'] = 'info'
        
        # Update last action in session
        session[f'last_ai_action_{user.id}'] = action
        
        return True
    
    # Store current action in session for future comparison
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
        
        # ✅ GMAIL CHECK - Sirf @gmail.com allow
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
        
        # ✅ GMAIL CHECK - Sirf @gmail.com allow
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
    # Clear session notification after showing
    notification_message = session.pop('notification_message', None)
    notification_type = session.pop('notification_type', None)
    if notification_message:
        flash(notification_message, notification_type)
    return render_template('dashboard.html', username=current_user.username, user=current_user)

@app.route('/portfolio')
@login_required
def portfolio():
    # Clear any AI notifications from session (so they don't show on portfolio)
    session.pop('notification_message', None)
    session.pop('notification_type', None)
    holdings = Portfolio.query.filter_by(user_id=current_user.id).all()
    return render_template('portfolio.html', holdings=holdings)

@app.route('/historical')
@login_required
def historical():
    return render_template('historical.html', username=current_user.username)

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
    
    # Store in session instead of flash (to control where it appears)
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
    
    # ✅ GMAIL CHECK - Profile update mein bhi check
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

# ==================== REMOVE PROFILE PICTURE ROUTE (NEW) ====================
@app.route('/remove-profile-pic', methods=['POST'])
@login_required
def remove_profile_pic():
    try:
        # Delete old file if not default
        if current_user.profile_picture != 'default.png':
            old_path = os.path.join(app.config['UPLOAD_FOLDER'], current_user.profile_picture)
            if os.path.exists(old_path):
                os.remove(old_path)
        
        # Set to default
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
    
    # Get AI prediction for Gold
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
    
    # Get AI predictions for Cryptocurrencies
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
    
    # ✅ FIND BEST SUGGESTION
    buy_suggestions = [s for s in suggestions if s['action'] == 'BUY']
    if buy_suggestions:
        best = max(buy_suggestions, key=lambda x: x['confidence'])
    else:
        sell_suggestions = [s for s in suggestions if s['action'] == 'SELL']
        if sell_suggestions:
            best = max(sell_suggestions, key=lambda x: x['confidence'])
        else:
            best = max(suggestions, key=lambda x: x['confidence'])
    
    # ✅ Send notification ONLY if action changed (using session)
    send_ai_notification_if_changed(current_user, best['asset'], best['action'], 
                                     best['confidence'], best['reason'])
    
    return jsonify(suggestions)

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
        data = ticker.history(start=start_date, end=end_date, interval="1d")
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
