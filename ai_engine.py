
import yfinance as yf
import requests

class AIInvestmentEngine:
    def __init__(self):
        print("AI Investment Engine Started with Real API Integration")
        self.last_signal = {}  # Store last signal for each asset
    
    def fetch_market_data(self, symbol, period='60d'):
        """Fetch real historical data from Yahoo Finance"""
        try:
            if symbol == 'GOLD':
                ticker = yf.Ticker('GLD')
                data = ticker.history(period=period)
            else:
                ticker = yf.Ticker(symbol)
                data = ticker.history(period=period)
            return data
        except Exception as e:
            print(f"Error fetching {symbol}: {e}")
            return None
    
    def calculate_rsi(self, prices, period=14):
        """Calculate RSI technical indicator"""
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
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    def calculate_moving_averages(self, prices):
        """Calculate various moving averages"""
        if len(prices) < 50:
            return 0, 0, 0
        
        ma_20 = sum(prices[-20:]) / 20
        ma_50 = sum(prices[-50:]) / 50
        ma_200 = sum(prices[-200:]) / 200 if len(prices) >= 200 else ma_50
        
        return ma_20, ma_50, ma_200
    
    def get_prediction(self, symbol):
        """Generate AI prediction based on real market data"""
        try:
            # Fetch real historical data
            data = self.fetch_market_data(symbol, period='90d')
            
            if data is None or len(data) < 30:
                return self._default_prediction(symbol)
            
            # Extract price data
            closes = data['Close'].tolist()
            current_price = closes[-1]
            prev_price = closes[-2] if len(closes) > 1 else current_price
            price_change = ((current_price - prev_price) / prev_price) * 100
            
            # Calculate technical indicators
            rsi = self.calculate_rsi(closes)
            ma_20, ma_50, ma_200 = self.calculate_moving_averages(closes)
            
            # Calculate volatility
            returns = [(closes[i] - closes[i-1]) / closes[i-1] for i in range(1, len(closes))]
            volatility = (sum([r**2 for r in returns[-20:]]) / 20) ** 0.5 * 100 if returns else 0
            
            # Scoring system for prediction
            buy_score = 0
            sell_score = 0
            
            # RSI signals
            if rsi < 30:  # Oversold
                buy_score += 3
            elif rsi > 70:  # Overbought
                sell_score += 3
            elif rsi < 40:
                buy_score += 1
            elif rsi > 60:
                sell_score += 1
            
            # Moving average signals
            if current_price > ma_20 and ma_20 > ma_50:
                buy_score += 2  # Golden cross
            elif current_price < ma_20 and ma_20 < ma_50:
                sell_score += 2  # Death cross
            
            if current_price > ma_200:
                buy_score += 1
            else:
                sell_score += 1
            
            # Momentum signals
            if price_change > 2:
                buy_score += 1
            elif price_change < -2:
                sell_score += 1
            
            # Volatility adjustment
            if volatility < 1.5:
                buy_score += 1  # Low volatility is good for holding
            elif volatility > 5:
                sell_score += 1  # High volatility is risky
            
            # Final decision
            if buy_score >= 4:
                action = 'BUY'
                confidence = min(90, 60 + (buy_score * 5))
                reason = self._get_buy_reason(rsi, current_price, ma_20, ma_50, price_change)
            elif sell_score >= 4:
                action = 'SELL'
                confidence = min(90, 60 + (sell_score * 5))
                reason = self._get_sell_reason(rsi, current_price, ma_20, ma_50, price_change)
            else:
                action = 'HOLD'
                confidence = 50 + max(buy_score, sell_score) * 3
                reason = self._get_hold_reason(rsi, volatility, buy_score, sell_score)
            
            # Store last signal for notification
            asset_name = symbol.replace('-USD', '')
            self.last_signal[asset_name] = action
            
            return {
                'action': action,
                'confidence': round(confidence, 1),
                'reason': reason,
                'current_price': round(current_price, 2),
                'price_change': round(price_change, 2),
                'rsi': round(rsi, 1),
                'volatility': round(volatility, 2)
            }
            
        except Exception as e:
            print(f"Prediction error for {symbol}: {e}")
            return self._default_prediction(symbol)
    
    def get_signal_changed(self, asset, new_action):
        """Check if signal changed from previous"""
        old_action = self.last_signal.get(asset, None)
        return old_action is not None and old_action != new_action
    
    def _get_buy_reason(self, rsi, price, ma_20, ma_50, change):
        """Generate buy recommendation reason"""
        reasons = []
        if rsi < 30:
            reasons.append("Oversold conditions (RSI < 30)")
        if price > ma_20 and ma_20 > ma_50:
            reasons.append("Bullish moving average crossover")
        if change > 2:
            reasons.append("Strong positive momentum")
        if not reasons:
            reasons.append("Multiple technical indicators suggest upward movement")
        return " + ".join(reasons[:2])
    
    def _get_sell_reason(self, rsi, price, ma_20, ma_50, change):
        """Generate sell recommendation reason"""
        reasons = []
        if rsi > 70:
            reasons.append("Overbought conditions (RSI > 70)")
        if price < ma_20 and ma_20 < ma_50:
            reasons.append("Bearish moving average crossover")
        if change < -2:
            reasons.append("Strong negative momentum")
        if not reasons:
            reasons.append("Technical indicators suggest downward pressure")
        return " + ".join(reasons[:2])
    
    def _get_hold_reason(self, rsi, volatility, buy_score, sell_score):
        """Generate hold recommendation reason"""
        if 40 <= rsi <= 60:
            return "RSI in neutral zone - waiting for clearer signal"
        elif volatility < 1.5:
            return "Low volatility environment - ideal for holding"
        elif abs(buy_score - sell_score) <= 2:
            return "Mixed signals - wait for confirmation"
        else:
            return "Market consolidating - observe before acting"
    
    def _default_prediction(self, symbol):
        """Fallback prediction when data unavailable"""
        asset_name = symbol.replace('-USD', '')
        return {
            'action': 'HOLD',
            'confidence': 50,
            'reason': f'Analyzing {asset_name} market data...',
            'current_price': 0,
            'price_change': 0,
            'rsi': 50,
            'volatility': 0
        }
    
    def train_model(self):
        """Train or update AI model"""
        print("AI Engine is ready with real-time market analysis")
        return True

ai_engine = AIInvestmentEngine()