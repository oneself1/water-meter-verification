from flask import Flask
from config import Config
from app.extensions import db, migrate, socketio, login_manager
from flask_socketio import join_room
import logging
from logging.handlers import RotatingFileHandler
import os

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
        task_id = data.get('task_id')
        if task_id:
            join_room(task_id)

    # Регистрация blueprint'ов
    from app.routes.main import bp as main_bp
    from app.routes.auth import bp as auth_bp
    from app.routes.admin import bp as admin_bp
    from app.routes.profiles import bp as profiles_bp
    from app.routes.verification import bp as verification_bp
    from app.routes.history import bp as history_bp
    from app.routes.api import bp as api_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(profiles_bp)
    app.register_blueprint(verification_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(api_bp)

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

    # Контекстный процессор для уведомлений
    @app.context_processor
    def inject_unread_count():
        from flask_login import current_user
        if current_user.is_authenticated and current_user.is_admin():
            from app.models import Notification
            unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
            return dict(unread_count=unread_count)
        return dict(unread_count=0)

    return app

@login_manager.user_loader
def load_user(user_id):
    from app.models import User
    return User.query.get(int(user_id))