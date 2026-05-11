# Dockerfile для Web App
FROM python:3.11-slim

WORKDIR /app

# Устанавливаем зависимости
RUN pip install --no-cache-dir \
    flask>=2.3.0 \
    flask-socketio>=5.3.0 \
    gevent>=23.0.0 \
    gevent-websocket>=0.10.1 \
    eventlet>=0.33.0

# Копируем код
COPY . .

# Порт
EXPOSE 5000

# Запуск
CMD ["python", "app.py"]
