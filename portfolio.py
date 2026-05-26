from flask import Blueprint, render_template, request, jsonify, flash, redirect, url_for
from flask_login import login_required, current_user
from models import db, Portfolio
from datetime import datetime

portfolio_bp = Blueprint('portfolio', __name__)

@portfolio_bp.route('/')
@login_required
def portfolio_home():
    holdings = Portfolio.query.filter_by(user_id=current_user.id).all()
    return render_template('portfolio.html', holdings=holdings)

@portfolio_bp.route('/api/holdings')
@login_required
def get_holdings():
    holdings = Portfolio.query.filter_by(user_id=current_user.id).all()
    return jsonify([{
        'id': h.id,
        'asset_type': h.asset_type,
        'asset_symbol': h.asset_symbol,
        'quantity': h.quantity,
        'purchase_price': h.purchase_price
    } for h in holdings])

@portfolio_bp.route('/add', methods=['POST'])
@login_required
def add_holding():
    data = request.form
    new_holding = Portfolio(
        user_id=current_user.id,
        asset_type=data.get('asset_type'),
        asset_symbol=data.get('asset_symbol').upper(),
        quantity=float(data.get('quantity')),
        purchase_price=float(data.get('purchase_price'))
    )
    db.session.add(new_holding)
    db.session.commit()
    flash('Holding added successfully!', 'success')
    return redirect(url_for('portfolio.portfolio_home'))

@portfolio_bp.route('/delete/<int:id>')
@login_required
def delete_holding(id):
    holding = Portfolio.query.get_or_404(id)
    if holding.user_id == current_user.id:
        db.session.delete(holding)
        db.session.commit()
        flash('Holding removed', 'success')
    return redirect(url_for('portfolio.portfolio_home'))