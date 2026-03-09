import os
import time
from tasks.celery import celery
from app.models import Notification, User
from app.extensions import db
from flask import url_for

@celery.task
def check_old_files():
    """Проверяет файлы старше 6 лет и создаёт уведомления для админов."""
    from app import create_app
    app = create_app()
    with app.app_context():
        upload_folder = app.config['UPLOAD_FOLDER']
        verifications_path = os.path.join(upload_folder, 'verifications')
        cutoff = time.time() - 6 * 365 * 24 * 3600  # 6 лет назад
        old_files = []
        for root, dirs, files in os.walk(verifications_path):
            for file in files:
                filepath = os.path.join(root, file)
                if os.path.getmtime(filepath) < cutoff:
                    old_files.append(filepath)

        if old_files:
            # Найти всех администраторов
            admins = User.query.filter_by(role='admin', is_active=True).all()
            # Ссылка на страницу уведомлений (позже можно создать отдельную страницу для управления файлами)
            action_url = url_for('admin.notifications', _external=True)
            for admin in admins:
                notif = Notification(
                    user_id=admin.id,
                    message=f"Найдено {len(old_files)} файлов старше 6 лет. Требуется архивация или удаление.",
                    action_url=action_url
                )
                db.session.add(notif)
            db.session.commit()