from flask import Blueprint, render_template, request, url_for, redirect
from flask_login import login_required, current_user
from app.models import Verification, MeterModel, MeterProfile
from app.extensions import db
from datetime import datetime

bp = Blueprint('history', __name__, url_prefix='/history')

@bp.route('/')
@login_required
def index():
    page = request.args.get('page', 1, type=int)
    per_page = 20

    # Базовый запрос
    query = Verification.query
    if not current_user.is_admin():
        query = query.filter_by(user_id=current_user.id)

    # Фильтры
    model_id = request.args.get('model_id', type=int)
    if model_id:
        query = query.join(Verification.meter_profile).filter(MeterProfile.meter_model_id == model_id)

    serial = request.args.get('serial', '').strip()
    if serial:
        query = query.filter(Verification.meter_serial.ilike(f'%{serial}%'))

    status = request.args.get('status')
    if status == 'passed':
        query = query.filter_by(is_passed=True)
    elif status == 'failed':
        query = query.filter_by(is_passed=False)

    date_from = request.args.get('date_from')
    if date_from:
        try:
            date_from = datetime.strptime(date_from, '%Y-%m-%d')
            query = query.filter(Verification.created_at >= date_from)
        except:
            pass
    date_to = request.args.get('date_to')
    if date_to:
        try:
            date_to = datetime.strptime(date_to, '%Y-%m-%d')
            query = query.filter(Verification.created_at <= date_to)
        except:
            pass

    # Пагинация
    verifications = query.order_by(Verification.created_at.desc()).paginate(page=page, per_page=per_page)

    # Для фильтра по моделям
    models = MeterModel.query.filter_by(is_active=True).all()

    return render_template('history/index.html', verifications=verifications, models=models)