from celery import Celery

celery = Celery('tasks')

# Импортируем задачи, чтобы они зарегистрировались
import tasks.ocr_tasks  # noqa