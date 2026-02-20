from flask import Blueprint

bp = Blueprint('history', __name__, url_prefix='/history')

@bp.route('/')
def index():
    return "History blueprint is working"