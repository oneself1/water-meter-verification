import os
import time
from flask_admin import BaseView, expose
from flask_admin.contrib.sqla import ModelView
from flask_login import current_user
from flask import redirect, url_for, flash, current_app
from sqlalchemy import text
from app.extensions import db
from app.models import User, MeterModel, MeterProfile, Verification, AuditLog, Notification, OldFile

class AdminModelView(ModelView):
    def is_accessible(self):
        return current_user.is_authenticated and current_user.is_admin()

    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('main.index'))

class UserView(AdminModelView):
    column_list = ['id', 'badge_number', 'full_name', 'role', 'is_active']
    column_searchable_list = ['badge_number', 'full_name']
    column_filters = ['role', 'is_active']
    form_columns = ['badge_number', 'full_name', 'role', 'is_active']
    form_excluded_columns = ['password_hash', 'force_password_change']

class MeterModelView(AdminModelView):
    column_list = ['id', 'name', 'is_active']
    column_searchable_list = ['name']
    column_filters = ['is_active']

class MeterProfileView(AdminModelView):
    column_list = ['id', 'profile_name', 'model', 'dn', 'created_by', 'is_active']
    column_searchable_list = ['profile_name']
    column_filters = ['is_active']
    form_columns = ['meter_model_id', 'profile_name', 'dn', 'qmin', 'qt', 'qmax',
                    'impulse_coefficient', 'allowable_error_low', 'allowable_error_high', 'is_active']

class VerificationView(AdminModelView):
    column_list = ['id', 'created_at', 'user', 'meter_profile', 'meter_serial',
                   'start_value', 'end_value', 'etalon_value', 'is_passed']
    column_searchable_list = ['meter_serial']
    column_filters = ['is_passed', 'created_at']
    can_create = False
    can_edit = False
    can_delete = True

    def delete_model(self, model):
        try:
            if model.photo_start and os.path.exists(model.photo_start):
                os.remove(model.photo_start)
            if model.photo_end and os.path.exists(model.photo_end):
                os.remove(model.photo_end)
            if model.act_file_path and os.path.exists(model.act_file_path):
                os.remove(model.act_file_path)
            db.session.delete(model)
            db.session.commit()
            return True
        except Exception as e:
            db.session.rollback()
            flash(f'Ошибка при удалении поверки: {e}', 'error')
            return False

class AuditLogView(AdminModelView):
    column_list = ['id', 'timestamp', 'user', 'action', 'details']
    column_filters = ['action', 'timestamp']
    can_create = False
    can_edit = False
    can_delete = False

class NotificationView(AdminModelView):
    column_list = ['id', 'user', 'message', 'created_at', 'is_read']
    column_filters = ['is_read']
    can_create = False
    can_edit = False

class OldFileView(AdminModelView):
    column_list = ['id', 'file_path', 'file_size', 'modified_date', 'is_archived', 'is_deleted']
    column_filters = ['is_archived', 'is_deleted']
    can_create = False
    can_edit = False

class StatsView(BaseView):
    @expose('/')
    def index(self):
        try:
            models = [User, MeterModel, MeterProfile, Verification, AuditLog, Notification, OldFile]
            table_stats = {}
            for model in models:
                name = model.__tablename__
                table_stats[name] = model.query.count()

            db_size = None
            db_type = db.engine.url.drivername
            if 'postgresql' in db_type:
                result = db.session.execute(text("SELECT pg_database_size(current_database())")).scalar()
                if result:
                    db_size = result / (1024 * 1024)
            elif 'sqlite' in db_type:
                db_path = db.engine.url.database
                if os.path.exists(db_path):
                    db_size = os.path.getsize(db_path) / (1024 * 1024)

            start = time.time()
            User.query.first()
            query_time = (time.time() - start) * 1000

            db_stats = {
                'table_stats': table_stats,
                'db_size': db_size,
                'query_time': query_time,
                'db_type': db_type
            }
        except Exception as e:
            db_stats = {'error': str(e)}
            current_app.logger.error(f"Error collecting DB stats: {e}", exc_info=True)

        return self.render('admin/stats.html', db_stats=db_stats)

    def is_accessible(self):
        return current_user.is_authenticated and current_user.is_admin()

    def inaccessible_callback(self, name, **kwargs):
        return redirect(url_for('main.index'))