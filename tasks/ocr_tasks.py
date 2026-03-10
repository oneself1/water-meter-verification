import os
import requests
from tasks.celery import celery
from flask_socketio import SocketIO
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

redis_url = os.environ.get('CELERY_BROKER_URL', 'redis://redis:6379/0')
socketio = SocketIO(message_queue=redis_url)

# Адрес meter-reader внутри Docker-сети
METER_READER_URL = "http://meter-reader:5000/api/json_response"

# Координаты регионов, полученные из regions.json для вашего счётчика
REGIONS = [
    [54, 65, 66, 82],
    [69, 64, 81, 82],
    [83, 65, 96, 83],
    [98, 64, 109, 85],
    [110, 63, 122, 86],
    [124, 61, 136, 86],
    [138, 62, 150, 85],
    [153, 63, 166, 85]
]

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout))
)
def call_meter_reader(image_path):
    """Вызов API meter-reader с повторными попытками при сетевых ошибках."""
    with open(image_path, 'rb') as f:
        files = {'image': f}
        response = requests.post(METER_READER_URL, files=files, timeout=30)
        response.raise_for_status()
        return response.json()

@celery.task(bind=True, soft_time_limit=60, time_limit=70)
def recognize_image(self, image_path):
    """
    Отправляет изображение в meter-reader для распознавания цифр.
    Возвращает строку из всех распознанных цифр (включая ведущие нули).
    """
    print(f"Задача {self.request.id}: отправка в meter-reader. Путь: {image_path}")
    try:
        if not os.path.exists(image_path):
            result = {'error': 'Файл не найден', 'result': None}
        else:
            data = call_meter_reader(image_path)
            if data.get('success'):
                processed = data.get('processed_readings')
                if processed and isinstance(processed, list):
                    reading_str = ''.join(str(digit) for digit in processed)
                    result = {'result': reading_str, 'error': None}
                else:
                    result = {'error': 'Нет распознанных цифр', 'result': None}
            else:
                result = {'error': data.get('error', 'Неизвестная ошибка'), 'result': None}
    except requests.RequestException as e:
        print(f"Ошибка соединения с meter-reader после повторных попыток: {e}")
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