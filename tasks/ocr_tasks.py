import os
import requests
import json
from tasks.celery import celery
from flask_socketio import SocketIO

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

@celery.task(bind=True)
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
            payload = {
                "image_source": image_path,
                "regions_source": json.dumps(REGIONS),
                "model_type": "class100-0180"
            }
            response = requests.post(METER_READER_URL, json=payload, timeout=30)
            if response.status_code == 200:
                data = response.json()
                print(f"Ответ от meter-reader: {data}")
                if data.get('success'):
                    processed = data.get('processed_readings')
                    if processed and isinstance(processed, list):
                        # Преобразуем каждую цифру в строку и объединяем
                        reading_str = ''.join(str(digit) for digit in processed)
                        result = {'result': reading_str, 'error': None}
                    else:
                        result = {'error': 'Нет распознанных цифр', 'result': None}
                else:
                    result = {'error': data.get('error', 'Неизвестная ошибка'), 'result': None}
            else:
                result = {'error': f'Ошибка сервиса: {response.status_code}', 'result': None}
    except Exception as e:
        print(f"Ошибка при обращении к meter-reader: {e}")
        result = {'error': str(e), 'result': None}

    socketio.emit('ocr_result', {
        'task_id': self.request.id,
        'result': result.get('result'),
        'error': result.get('error')
    }, room=self.request.id)
    return result