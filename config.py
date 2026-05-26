import os

class Config:
    SECRET_KEY = 'your-secret-key-change-in-production'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///investment.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # API Keys (placeholders for now)
    YAHOO_FINANCE_API_KEY = 'placeholder'
    COINGECKO_API_URL = 'https://api.coingecko.com/api/v3'