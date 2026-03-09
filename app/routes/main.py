from flask import Blueprint, render_template
from flask_login import login_required, current_user
from app.models import Verification

bp = Blueprint('main', __name__)

@bp.route('/')
def index():
    last_verif = None
    if current_user.is_authenticated:
        last_verif = Verification.query.filter_by(user_id=current_user.id).order_by(Verification.id.desc()).first()
    return render_template('index.html', last_verification=last_verif)