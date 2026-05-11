"""
Совместимая точка входа WebApp.

Основная реализация в app_simple.py (та же БД, что у бота).
Запуск: python app.py — выбор режима или флаги --local / --prod.
"""

from app_simple import run_webapp_from_cli

if __name__ == "__main__":
    run_webapp_from_cli()
