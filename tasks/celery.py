from celery import Celery
from celery.schedules import crontab

celery = Celery('tasks')

# Импортируем задачи, чтобы они зарегистрировались
import tasks.ocr_tasks  # noqa
import tasks.cleanup_tasks  # noqa

# Настройка расписания для периодических задач
celery.conf.beat_schedule = {
    'check-old-files-weekly': {
        'task': 'tasks.cleanup_tasks.check_old_files',
        'schedule': crontab(day_of_week='mon', hour=2, minute=0),  # каждый понедельник в 2:00
    },
}