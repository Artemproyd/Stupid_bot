"""
Конфигурация бота и API ключей
"""

import os
from pathlib import Path
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent


def _load_local_env() -> None:
    """Простая загрузка .env без внешних зависимостей."""
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _read_secret_file(name: str) -> Optional[str]:
    path = BASE_DIR / name
    try:
        value = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    return value or None


_load_local_env()

# Telegram Bot Token
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip() or _read_secret_file("bot_token.txt")

# Прокси для доступа к Telegram Bot API, если Telegram заблокирован.
# Поддерживаются socks5://user:pass@host:port, socks5://host:port,
# http://host:port и https://host:port.
TELEGRAM_PROXY_URL = os.getenv("TELEGRAM_PROXY_URL", "").strip() or None

# OpenAI API Key для генерации уроков и резервного AI-клиента
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "YOUR_OPENAI_API_KEY_HERE")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

# Локальная нейронка через Ollama
AI_PROVIDER = os.getenv("AI_PROVIDER", "ollama").strip().lower()
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b").strip()
AI_TIMEOUT_SECONDS = int(os.getenv("AI_TIMEOUT_SECONDS", "120"))

# Путь к базе данных. Если в .env остался пример из .env.example,
# игнорируем его и используем базу рядом с кодом.
_db_path_from_env = os.getenv("DB_PATH", "").strip()
if not _db_path_from_env or _db_path_from_env == "/absolute/path/to/bot_database.db":
    DATABASE_PATH = str(BASE_DIR / "bot_database.db")
else:
    DATABASE_PATH = _db_path_from_env

# Настройки генерации уроков
LESSON_GENERATION_CONFIG = {
    "max_words_per_lesson": 8,
    "max_questions_per_lesson": 5,
    "chatgpt_model": "gpt-3.5-turbo",
    "max_tokens_lesson": 1000,
    "max_tokens_questions": 800,
    "temperature": 0.7
}

# Настройки персонализации
PERSONALIZATION_CONFIG = {
    "max_review_words": 10,
    "adaptive_questions_count": 10,
    "lesson_criteria_weights": {
        'level_match': 0.4,
        'weak_area_focus': 0.3,
        'progression_logic': 0.2,
        'user_interest': 0.1
    }
}

# Админские настройки
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "").strip() or _read_secret_file("admin_password.txt")
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "").strip() or _read_secret_file("flask_secret_key.txt") or "dev-only-change-me"

# ==================== MINI APP (Web App) ====================
# URL для Telegram Mini App
# ВАЖНО: Telegram требует HTTPS!
# 
# Для локальной разработки:
# 1. Запустите webapp: python 111/webapp/app.py
# 2. Используйте ngrok: ngrok http 5000
# 3. Скопируйте HTTPS URL от ngrok сюда
#
# Пример: "https://abc123.ngrok.io"
# Укажи сюда URL из LocalTunnel/ngrok/Cloudflare!HTTPS://91E03E5A630CB3.LHR.LIFE
# Например: "https://beeteacher.loca.lt"
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
if not WEBAPP_URL:
    WEBAPP_URL = None
    print("⚠️ WEBAPP_URL не задан. Mini App не будет работать.")
    print("💡 Используйте ./start_with_proxy.sh для автоматической настройки туннеля.")
else:
    print(f"🌐 WEBAPP_URL: {WEBAPP_URL}")

def get_openai_api_key() -> Optional[str]:
    """Получение OpenAI API ключа из переменных окружения или конфига"""
    api_key = os.getenv("OPENAI_API_KEY")
    
    if not api_key or api_key == "YOUR_OPENAI_API_KEY_HERE":
        # Попробуем прочитать из файла
        try:
            api_key = _read_secret_file("openai_key.txt")
        except OSError:
            return None
    
    return api_key if api_key and api_key != "YOUR_OPENAI_API_KEY_HERE" else None

def set_openai_api_key(api_key: str) -> bool:
    """Сохранение OpenAI API ключа в файл"""
    try:
        with open(BASE_DIR / "openai_key.txt", "w", encoding="utf-8") as f:
            f.write(api_key.strip())
        
        # Обновляем переменную окружения
        os.environ["OPENAI_API_KEY"] = api_key
        return True
    except Exception as e:
        print(f"Ошибка сохранения API ключа: {e}")
        return False

def is_openai_configured() -> bool:
    """Проверка, настроен ли OpenAI API ключ"""
    api_key = get_openai_api_key()
    return api_key is not None and len(api_key) > 20  # Минимальная длина API ключа
