from flask import Blueprint, render_template
from flask_login import login_required, current_user
from app.models import Verification
from datetime import datetime, timedelta
from app.models import User, MeterModel, MeterProfile

bp = Blueprint('main', __name__)

@bp.route('/')
def index():
    last_verif = None
    stats = {}
    if current_user.is_authenticated:
        last_verif = Verification.query.filter_by(user_id=current_user.id).order_by(Verification.id.desc()).first()
        stats['total_verifications'] = Verification.query.filter_by(user_id=current_user.id).count()
        stats['passed'] = Verification.query.filter_by(user_id=current_user.id, is_passed=True).count()
        stats['failed'] = Verification.query.filter_by(user_id=current_user.id, is_passed=False).count()
        month_ago = datetime.utcnow() - timedelta(days=30)
        stats['month_verifications'] = Verification.query.filter(Verification.user_id == current_user.id, Verification.created_at >= month_ago).count()
        stats['month_passed'] = Verification.query.filter(Verification.user_id == current_user.id, Verification.created_at >= month_ago, Verification.is_passed == True).count()

        if current_user.is_admin():
            stats['admin_total'] = Verification.query.count()
            stats['admin_passed'] = Verification.query.filter_by(is_passed=True).count()
            stats['admin_failed'] = Verification.query.filter_by(is_passed=False).count()
            stats['admin_users'] = User.query.count()
            stats['admin_models'] = MeterModel.query.count()
            stats['admin_profiles'] = MeterProfile.query.count()
    return render_template('index.html', last_verification=last_verif, stats=stats)