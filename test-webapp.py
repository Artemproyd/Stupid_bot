"""
Простой тест веб-приложения
Проверяет, что Flask запускается корректно
"""

import sys
import os

# Добавляем текущую папку в путь
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_imports():
    """Тест импортов"""
    print("🔍 Проверка импортов...")
    
    try:
        import flask
        print(f"   ✅ Flask {flask.__version__}")
    except ImportError as e:
        print(f"   ❌ Flask: {e}")
        return False
    
    try:
        import flask_socketio
        print(f"   ✅ Flask-SocketIO {flask_socketio.__version__}")
    except ImportError as e:
        print(f"   ❌ Flask-SocketIO: {e}")
        return False
    
    try:
        import sqlite3
        print(f"   ✅ SQLite3 {sqlite3.sqlite_version}")
    except ImportError as e:
        print(f"   ❌ SQLite3: {e}")
        return False
    
    return True


def test_database():
    """Тест базы данных"""
    print("\n🗄️  Проверка базы данных...")
    
    try:
        # Импортируем модели
        from models import init_db, get_session, get_all_lessons
        
        print("   ✅ Модели импортированы")
        
        # Инициализируем БД
        init_db()
        print("   ✅ База данных инициализирована")
        
        # Проверяем уроки
        lessons = get_all_lessons()
        print(f"   ✅ Найдено уроков: {len(lessons)}")
        
        return True
        
    except Exception as e:
        print(f"   ❌ Ошибка БД: {e}")
        return False


def test_webapp_import():
    """Тест импорта веб-приложения"""
    print("\n🌐 Проверка веб-приложения...")
    
    try:
        # Меняем рабочую папку на webapp
        webapp_dir = os.path.join(os.path.dirname(__file__), 'webapp')
        os.chdir(webapp_dir)
        
        # Импортируем приложение
        from app import app
        print("   ✅ Веб-приложение импортировано")
        
        # Проверяем конфигурацию
        print(f"   📋 Debug: {app.debug}")
        print(f"   📋 Secret key: {'установлен' if app.secret_key else 'не установлен'}")
        
        return True
        
    except Exception as e:
        print(f"   ❌ Ошибка веб-приложения: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    print("=" * 50)
    print("   🧪 Тест компонентов BeeTeacher")
    print("=" * 50)
    
    success = True
    
    success &= test_imports()
    success &= test_database()
    success &= test_webapp_import()
    
    print("\n" + "=" * 50)
    if success:
        print("   ✅ Все тесты пройдены!")
        print("   🚀 Можно запускать start-local.bat")
    else:
        print("   ❌ Есть проблемы!")
        print("   💡 Установите недостающие зависимости:")
        print("      pip install flask flask-socketio")
    print("=" * 50)


if __name__ == "__main__":
    main()
    input("\nНажмите Enter для выхода...")