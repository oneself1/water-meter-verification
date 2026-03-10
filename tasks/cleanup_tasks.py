import os
import time
from datetime import datetime
from tasks.celery import celery
from app.models import Notification, User, OldFile
from app.extensions import db
from flask import url_for

@celery.task
def check_old_files():
    """Проверяет файлы старше 6 лет и создаёт записи в OldFile и уведомления."""
    from app import create_app
    app = create_app()
    with app.app_context():
        upload_folder = app.config['UPLOAD_FOLDER']
        verifications_path = os.path.join(upload_folder, 'verifications')
        cutoff = time.time() - 6 * 365 * 24 * 3600  # 6 лет в секундах
        old_files = []
        for root, dirs, files in os.walk(verifications_path):
            for file in files:
                filepath = os.path.join(root, file)
                mtime = os.path.getmtime(filepath)
                if mtime < cutoff:
                    old_files.append({
                        'path': filepath,
                        'size': os.path.getsize(filepath),
                        'modified': datetime.fromtimestamp(mtime)
                    })

        if old_files:
            # Очищаем старые записи (или можно обновлять)
            OldFile.query.delete()
            for f in old_files:
                old_file = OldFile(
                    file_path=f['path'],
                    file_size=f['size'],
                    modified_date=f['modified'],
                    is_archived=False,
                    is_deleted=False
                )
                db.session.add(old_file)
            db.session.commit()

            # Уведомляем всех администраторов
            admins = User.query.filter_by(role='admin', is_active=True).all()
            for admin in admins:
                notif = Notification(
                    user_id=admin.id,
                    message=f"Найдено {len(old_files)} файлов старше 6 лет. Требуется действие.",
                    action_url=url_for('admin.old_files', _external=True)
                )
                db.session.add(notif)
            db.session.commit()