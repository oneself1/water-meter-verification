from app.models import AuditLog
from app.extensions import db
from flask_login import current_user
import json

def log_action(action, details=None):
    """Запись действия в аудит-лог."""
    if current_user.is_authenticated:
        log = AuditLog(
            user_id=current_user.id,
            action=action,
            details=details
        )
        db.session.add(log)
        db.session.commit()