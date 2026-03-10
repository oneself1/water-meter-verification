from flask import Flask, render_template
from flask_admin import Admin
from config import Config
from app.extensions import db, migrate, socketio, login_manager
from flask_socketio import join_room
import logging
from logging.handlers import RotatingFileHandler
import os

# Импортируем все модели, используемые в админке
from app.models import User, MeterModel, MeterProfile, Verification, AuditLog, Notification, OldFile

# Импортируем кастомные view для Admin
from app.admin.views import (
    UserView, MeterModelView, MeterProfileView,
    VerificationView, AuditLogView, NotificationView, OldFileView,
    StatsView
)

def setup_logging(app):
    if not os.path.exists('logs'):
        os.mkdir('logs')
    file_handler = RotatingFileHandler('logs/app.log', maxBytes=10240, backupCount=10)
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
    ))
    file_handler.setLevel(logging.INFO)
    app.logger.addHandler(file_handler)
    app.logger.setLevel(logging.INFO)
    app.logger.info('App started')

def register_error_handlers(app):
    @app.errorhandler(404)
    def not_found_error(error):
        app.logger.error(f'404 error: {error}')
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        app.logger.error(f'500 error: {error}', exc_info=True)
        return render_template('errors/500.html'), 500

    @app.errorhandler(403)
    def forbidden_error(error):
        app.logger.error(f'403 error: {error}')
        return render_template('errors/403.html'), 403

    @app.errorhandler(Exception)
    def unhandled_exception(error):
        app.logger.error(f'Unhandled exception: {error}', exc_info=True)
        db.session.rollback()
        return render_template('errors/500.html'), 500

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    migrate.init_app(app, db)
    socketio.init_app(app, cors_allowed_origins="*", message_queue=app.config['CELERY_BROKER_URL'])
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Пожалуйста, войдите для доступа.'

    @socketio.on('join')
    def handle_join(data):
        try:
            task_id = data.get('task_id')
            if task_id:
                join_room(task_id)
        except Exception as e:
            app.logger.error(f"SocketIO join error: {e}")

    # Регистрация blueprint'ов
    from app.routes.main import bp as main_bp
    from app.routes.auth import bp as auth_bp
    from app.routes.admin import bp as admin_bp
    from app.routes.profiles import bp as profiles_bp
    from app.routes.verification import bp as verification_bp
    from app.routes.history import bp as history_bp
    from app.routes.api import bp as api_bp
    from app.routes.profile import bp as profile_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(profiles_bp)
    app.register_blueprint(verification_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(profile_bp)

    # Настройка Celery
    from tasks.celery import celery
    celery.conf.update(
        broker_url=app.config['CELERY_BROKER_URL'],
        result_backend=app.config['CELERY_RESULT_BACKEND'],
        task_always_eager=False
    )

    class ContextTask(celery.Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)
    celery.Task = ContextTask

    # Настройка логирования
    setup_logging(app)

    # Регистрация обработчиков ошибок
    register_error_handlers(app)

    # Контекстный процессор для уведомлений
    @app.context_processor
    def inject_unread_count():
        from flask_login import current_user
        if current_user.is_authenticated and current_user.is_admin():
            unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
            return dict(unread_count=unread_count)
        return dict(unread_count=0)

    # Инициализация Flask-Admin (без кастомного индекса)
    admin = Admin(app, name='Панель управления', url='/admin-panel')

    # Добавляем представления для всех моделей
    admin.add_view(UserView(User, db.session, name='Пользователи', endpoint='admin_users'))
    admin.add_view(MeterModelView(MeterModel, db.session, name='Модели', endpoint='admin_models'))
    admin.add_view(MeterProfileView(MeterProfile, db.session, name='Профили', endpoint='admin_profiles'))
    admin.add_view(VerificationView(Verification, db.session, name='Поверки', endpoint='admin_verifications'))
    admin.add_view(AuditLogView(AuditLog, db.session, name='Аудит', endpoint='admin_audit'))
    admin.add_view(NotificationView(Notification, db.session, name='Уведомления', endpoint='admin_notifications'))
    admin.add_view(OldFileView(OldFile, db.session, name='Старые файлы', endpoint='admin_oldfiles'))

    # Добавляем отдельное представление для статистики
    admin.add_view(StatsView(name='Статистика БД', endpoint='admin_stats'))

    return app

@login_manager.user_loader
def load_user(user_id):
    from app.models import User
    return User.query.get(int(user_id))