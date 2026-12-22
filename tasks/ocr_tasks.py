import os
import requests
import json
from tasks.celery import celery
from flask_socketio import SocketIO
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

redis_url = os.environ.get('CELERY_BROKER_URL', 'redis://redis:6379/0')
socketio = SocketIO(message_queue=redis_url)

# Адрес meter-reader внутри Docker-сети
METER_READER_URL = "http://meter-reader:5000/api/json_response"

# Словарь регионов для разных моделей (ваши координаты)
REGIONS_DB = {
    1: [
        [237, 138, 263, 180],
        [265, 142, 290, 184],
        [292, 141, 316, 185],
        [317, 139, 343, 187],
        [346, 139, 370, 187],
        [373, 139, 399, 185],
        [402, 139, 423, 186],
        [424, 141, 454, 188]
    ],
    # можно добавить другие модели
}

def get_regions(model_id):
    return REGIONS_DB.get(model_id, [])

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout))
)
def call_meter_reader(image_path, regions):
    payload = {
        "image_source": image_path,
        "regions_source": json.dumps(regions),
        "model_type": "class100-0180"
    }
    headers = {'Content-Type': 'application/json'}
    # Явно передаём data и headers, чтобы гарантировать Content-Type
    response = requests.post(METER_READER_URL, data=json.dumps(payload), headers=headers, timeout=30)
    response.raise_for_status()
    return response.json()

@celery.task(bind=True, soft_time_limit=60, time_limit=70)
def recognize_image(self, image_path, model_id):
    print(f"Задача {self.request.id}: реальное распознавание. Путь: {image_path}, модель: {model_id}")

    # Проверяем, существует ли файл
    if not os.path.exists(image_path):
        result = {'error': 'Файл не найден', 'result': None}
    else:
        regions = get_regions(model_id)
        if not regions:
            result = {'error': f'Регионы для модели {model_id} не заданы', 'result': None}
        else:
            try:
                data = call_meter_reader(image_path, regions)
                print(f"Ответ от meter-reader: {data}")
                if data.get('success'):
                    processed = data.get('processed_readings')
                    confs = data.get('confidence_scores')
                    if processed and isinstance(processed, list) and confs:
                        if min(confs) < 30:
                            result = {'error': 'Низкая уверенность распознавания. Введите вручную.', 'result': None}
                        else:
                            reading_str = ''.join(str(d) for d in processed)
                            result = {'result': reading_str, 'error': None}
                    else:
                        result = {'error': 'Нет распознанных цифр', 'result': None}
                else:
                    result = {'error': data.get('error', 'Неизвестная ошибка'), 'result': None}
            except requests.RequestException as e:
                print(f"Ошибка соединения с meter-reader: {e}")
                result = {'error': 'Сервис распознавания временно недоступен', 'result': None}
            except Exception as e:
                print(f"Неожиданная ошибка: {e}")
                result = {'error': str(e), 'result': None}

    socketio.emit('ocr_result', {
        'task_id': self.request.id,
        'result': result.get('result'),
        'error': result.get('error')
    }, room=self.request.id)
    return result