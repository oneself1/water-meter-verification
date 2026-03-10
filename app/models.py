from app.extensions import db
from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    badge_number = db.Column(db.String(20), unique=True, nullable=False)
    full_name = db.Column(db.String(100))
    password_hash = db.Column(db.String(200))
    password_created_at = db.Column(db.DateTime, default=datetime.utcnow)
    force_password_change = db.Column(db.Boolean, default=True)
    role = db.Column(db.String(20), default='basic')  # admin, advanced, basic
    is_active = db.Column(db.Boolean, default=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        self.password_created_at = datetime.utcnow()

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_admin(self):
        return self.role == 'admin'

    def is_advanced(self):
        return self.role in ['advanced', 'admin']

class MeterModel(db.Model):
    __tablename__ = 'meter_models'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True)

class MeterProfile(db.Model):
    __tablename__ = 'meter_profiles'
    id = db.Column(db.Integer, primary_key=True)
    meter_model_id = db.Column(db.Integer, db.ForeignKey('meter_models.id'))
    profile_name = db.Column(db.String(100), nullable=False)
    dn = db.Column(db.Integer)
    qmin = db.Column(db.Float)
    qt = db.Column(db.Float)
    qmax = db.Column(db.Float)
    impulse_coefficient = db.Column(db.Float, nullable=True)
    allowable_error_low = db.Column(db.Float)
    allowable_error_high = db.Column(db.Float)
    is_active = db.Column(db.Boolean, default=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    model = db.relationship('MeterModel')
    creator = db.relationship('User', foreign_keys=[created_by])

class Verification(db.Model):
    __tablename__ = 'verifications'
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    meter_profile_id = db.Column(db.Integer, db.ForeignKey('meter_profiles.id'))
    meter_serial = db.Column(db.String(100), index=True)
    start_value = db.Column(db.Float)
    end_value = db.Column(db.Float)
    etalon_value = db.Column(db.Float)
    error_percent = db.Column(db.Float)
    is_passed = db.Column(db.Boolean)
    photo_start = db.Column(db.String(200))
    photo_end = db.Column(db.String(200))
    act_file_path = db.Column(db.String(200))
    status = db.Column(db.String(20), default='in_progress')
    comment = db.Column(db.Text, nullable=True)
    extra_data = db.Column(db.JSON)

    user = db.relationship('User')
    meter_profile = db.relationship('MeterProfile')

class AuditLog(db.Model):
    __tablename__ = 'audit_logs'
    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    action = db.Column(db.String(50))
    details = db.Column(db.JSON)

class OCRCorrection(db.Model):
    __tablename__ = 'ocr_corrections'
    id = db.Column(db.Integer, primary_key=True)
    image_path = db.Column(db.String(200))
    recognized_text = db.Column(db.String(50))
    corrected_text = db.Column(db.String(50))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    message = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_read = db.Column(db.Boolean, default=False)
    action_url = db.Column(db.String(200))

class OldFile(db.Model):
    __tablename__ = 'old_files'
    id = db.Column(db.Integer, primary_key=True)
    file_path = db.Column(db.String(500), unique=True)
    file_size = db.Column(db.Integer)
    modified_date = db.Column(db.DateTime)
    is_archived = db.Column(db.Boolean, default=False)
    is_deleted = db.Column(db.Boolean, default=False)
    notification_id = db.Column(db.Integer, db.ForeignKey('notifications.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)