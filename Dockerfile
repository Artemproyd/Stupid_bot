# Dockerfile для Telegram бота
FROM python:3.11-slim

WORKDIR /app

# Устанавливаем зависимости
RUN pip install --no-cache-dir \
    aiogram>=3.4.0 \
    sqlalchemy>=2.0.25 \
    aiohttp>=3.9.0 \
    aiofiles>=23.2.1

# Копируем код бота
COPY . .

# Инициализация БД и запуск бота
CMD ["sh", "-c", "python models.py && python bot.py"]
