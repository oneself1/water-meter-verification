from flask import Flask
from config import Config
from app.extensions import db, migrate, socketio, login_manager
from flask_socketio import join_room

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    migrate.init_app(app, db)
    socketio.init_app(app, cors_allowed_origins="*", message_queue=app.config['CELERY_BROKER_URL'])
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Пожалуйста, войдите для доступа.'

    # Регистрация обработчиков SocketIO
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

    # Импорт моделей не требуется – они загрузятся при первом обращении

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

    return app

@login_manager.user_loader
def load_user(user_id):
    from app.models import User
    return User.query.get(int(user_id))