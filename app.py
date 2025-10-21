from flask import Flask, request, jsonify
import vk_api
import requests
import os
import logging
from threading import Thread
import time

app = Flask(__name__)

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Конфигурация из переменных окружения
VK_TOKEN = os.getenv('VK_TOKEN')
GIGACHAT_TOKEN = os.getenv('GIGACHAT_TOKEN')
CONFIRMATION_TOKEN = os.getenv('CONFIRMATION_TOKEN')

# Инициализация VK
vk_session = vk_api.VkApi(token=VK_TOKEN)
vk = vk_session.get_api()

class GigaChatManager:
    def __init__(self):
        self.access_token = None
        self.token_expires = 0
        
    def get_token(self):
        """Получение и кеширование токена GigaChat"""
        if self.access_token and time.time() < self.token_expires:
            return self.access_token
            
        try:
            url = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
            headers = {
                'Content-Type': 'application/x-www-form-urlencoded',
                'Authorization': f'Bearer {GIGACHAT_TOKEN}',
                'RqUID': str(int(time.time())),
                'Accept': 'application/json'
            }
            data = {'scope': 'GIGACHAT_API_PERS'}
            
            response = requests.post(url, headers=headers, data=data, verify=False)
            if response.status_code == 200:
                token_data = response.json()
                self.access_token = token_data['access_token']
                self.token_expires = time.time() + token_data['expires_in'] - 60
                return self.access_token
        except Exception as e:
            logging.error(f"Token error: {e}")
        return None

    def send_message(self, text):
        """Отправка сообщения в GigaChat"""
        token = self.get_token()
        if not token:
            return "Ошибка авторизации в GigaChat"
            
        try:
            url = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {token}'
            }
            data = {
                "model": "GigaChat",
                "messages": [{"role": "user", "content": text}],
                "temperature": 0.7,
                "max_tokens": 1000
            }
            
            response = requests.post(url, json=data, headers=headers, verify=False)
            if response.status_code == 200:
                return response.json()['choices'][0]['message']['content']
            else:
                return "Ошибка при обработке запроса"
                
        except Exception as e:
            logging.error(f"GigaChat error: {e}")
            return "Произошла ошибка, попробуйте позже"

# Глобальный экземпляр
giga_manager = GigaChatManager()

def async_send_message(user_id, text):
    """Асинхронная отправка сообщения"""
    try:
        response = giga_manager.send_message(text)
        vk.messages.send(
            user_id=user_id,
            message=response[:4000],  # Ограничение VK
            random_id=int(time.time())
        )
    except Exception as e:
        logging.error(f"Async send error: {e}")

@app.route('/callback', methods=['POST'])
def callback():
    """Обработчик Callback API"""
    data = request.get_json()
    
    # Подтверждение сервера
    if data.get('type') == 'confirmation':
        return CONFIRMATION_TOKEN
    
    # Новое сообщение
    if data.get('type') == 'message_new':
        message = data['object']['message']
        user_id = message['from_id']
        text = message['text']
        
        # Игнорируем служебные сообщения
        if user_id < 0 or not text.strip():
            return 'ok'
        
        # Отправляем быстрый ответ
        vk.messages.send(
            user_id=user_id,
            message="🤖 Обрабатываю ваш запрос...",
            random_id=int(time.time())
        )
        
        # Запускаем асинхронную обработку
        thread = Thread(target=async_send_message, args=(user_id, text))
        thread.start()
    
    return 'ok'

@app.route('/')
def home():
    return "🚀 VK GigaChat Bot работает!"

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)
