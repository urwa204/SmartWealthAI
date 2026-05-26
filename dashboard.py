from flask import Blueprint, render_template, jsonify
from flask_login import login_required, current_user
import requests
import random

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/')
@login_required
def dashboard_home():
    return render_template('dashboard.html', username=current_user.username)

@dashboard_bp.route('/api/market-data')
@login_required
def market_data():
    # Placeholder data - will integrate real APIs later
    gold_data = {
        'price': round(random.uniform(1900, 2100), 2),
        'change': round(random.uniform(-2, 2), 2),
        'trend': 'up' if random.random() > 0.5 else 'down'
    }
    
    crypto_data = [
        {'symbol': 'BTC', 'name': 'Bitcoin', 'price': round(random.uniform(35000, 45000), 2), 'change': round(random.uniform(-5, 5), 2)},
        {'symbol': 'ETH', 'name': 'Ethereum', 'price': round(random.uniform(2000, 3000), 2), 'change': round(random.uniform(-5, 5), 2)},
        {'symbol': 'BNB', 'name': 'Binance Coin', 'price': round(random.uniform(200, 400), 2), 'change': round(random.uniform(-5, 5), 2)},
    ]
    
    return jsonify({
        'gold': gold_data,
        'crypto': crypto_data
    })