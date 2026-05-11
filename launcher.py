"""
Локальный лаунчер BeeTeacher
Автоматически запускает webapp, cloudflared туннель и бота
"""

import subprocess
import sys
import os
import time
import re
import urllib.request
import zipfile
import signal
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CLOUDFLARED_PATH = os.path.join(BASE_DIR, "cloudflared.exe")
CLOUDFLARED_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"

# Все запущенные процессы для корректного завершения
processes = []


def print_header():
    print("=" * 50)
    print("   🐝 BeeTeacher — Локальный запуск")
    print("=" * 50)
    print()


def download_cloudflared():
    """Скачивание cloudflared.exe если его нет"""
    if os.path.exists(CLOUDFLARED_PATH):
        print("   ✅ cloudflared.exe уже есть")
        return True

    print("   ⬇️  Скачивание cloudflared.exe (~30 МБ)...")
    print(f"   Из: {CLOUDFLARED_URL}")
    
    try:
        # Показываем прогресс скачивания
        def reporthook(block_num, block_size, total_size):
            downloaded = block_num * block_size
            if total_size > 0:
                percent = min(100, downloaded * 100 // total_size)
                mb_done = downloaded / (1024 * 1024)
                mb_total = total_size / (1024 * 1024)
                print(f"\r   📥 {mb_done:.1f} / {mb_total:.1f} МБ ({percent}%)", end="", flush=True)
        
        urllib.request.urlretrieve(CLOUDFLARED_URL, CLOUDFLARED_PATH, reporthook)
        print()
        print("   ✅ cloudflared.exe скачан!")
        return True
    except Exception as e:
        print(f"\n   ❌ Ошибка скачивания: {e}")
        print("   💡 Скачайте вручную:")
        print(f"      {CLOUDFLARED_URL}")
        print(f"   и поместите в: {BASE_DIR}")
        return False


def start_webapp():
    """Запуск Flask веб-приложения"""
    print("[3/5] 🌐 Запуск веб-приложения...")
    
    # Сначала пробуем упрощённую версию
    webapp_path = os.path.join(BASE_DIR, "webapp", "app_simple.py")
    
    if not os.path.exists(webapp_path):
        # Если нет упрощённой - используем обычную
        webapp_path = os.path.join(BASE_DIR, "webapp", "app.py")
    
    proc = subprocess.Popen(
        [sys.executable, webapp_path],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace"
    )
    processes.append(proc)
    
    # Проверяем, что порт 5000 доступен
    print("   ⏳ Ожидание запуска веб-приложения...")
    
    import socket
    for attempt in range(10):  # 10 секунд максимум
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            result = sock.connect_ex(('localhost', 5000))
            sock.close()
            
            if result == 0:  # Порт открыт
                print("   ✅ Веб-приложение запущено: http://localhost:5000")
                return proc
        except:
            pass
        
        time.sleep(1)
        print(f"   ⏳ Попытка {attempt + 1}/10...")
    
    print("   ⚠️  Веб-приложение не отвечает на порту 5000")
    print("   Проверьте вывод приложения:")
    
    # Показываем последние строки вывода webapp
    try:
        proc.poll()  # Обновляем статус процесса
        if proc.returncode is not None:
            print(f"   ❌ Процесс завершился с кодом: {proc.returncode}")
    except:
        pass
    
    return proc


def start_tunnel():
    """Запуск cloudflared туннеля и получение URL"""
    print("[4/5] 🚇 Запуск HTTPS туннеля (cloudflared)...")
    
    proc = subprocess.Popen(
        [CLOUDFLARED_PATH, "tunnel", "--url", "http://localhost:5000"],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace"
    )
    processes.append(proc)
    
    # Ищем URL в выводе cloudflared
    tunnel_url = None
    start_time = time.time()
    timeout = 30  # секунд
    
    print("   ⏳ Ожидание создания туннеля...")
    
    # Читаем вывод в отдельном потоке
    output_lines = []
    
    def read_output():
        try:
            for line in proc.stdout:
                output_lines.append(line.strip())
        except:
            pass
    
    reader_thread = threading.Thread(target=read_output, daemon=True)
    reader_thread.start()
    
    while time.time() - start_time < timeout:
        time.sleep(1)
        
        for line in output_lines:
            # cloudflared выводит URL в формате: https://xxxxx.trycloudflare.com
            match = re.search(r'(https://[a-zA-Z0-9\-]+\.trycloudflare\.com)', line)
            if match:
                tunnel_url = match.group(1)
                break
        
        if tunnel_url:
            break
    
    if tunnel_url:
        print(f"   ✅ Туннель создан!")
        print(f"   🔗 URL: {tunnel_url}")
        
        # Проверяем доступность туннеля
        print("   🔍 Проверка доступности туннеля...")
        try:
            import urllib.request
            urllib.request.urlopen(tunnel_url, timeout=10)
            print("   ✅ Туннель работает!")
        except Exception as e:
            print(f"   ⚠️  Туннель недоступен: {e}")
    else:
        print("   ⚠️  Не удалось получить URL автоматически.")
        print("   Полный вывод cloudflared:")
        for line in output_lines:
            if line.strip():
                print(f"      {line}")
        print()
        
        # Проверяем, работает ли localhost:5000
        print("   🔍 Проверка localhost:5000...")
        try:
            import urllib.request
            urllib.request.urlopen("http://localhost:5000", timeout=5)
            print("   ✅ localhost:5000 работает")
        except Exception as e:
            print(f"   ❌ localhost:5000 недоступен: {e}")
            print("   💡 Веб-приложение не запустилось корректно")
        
        tunnel_url = input("   📋 Введите URL туннеля вручную (или Enter для пропуска): ").strip()
        if not tunnel_url:
            tunnel_url = None
    
    return proc, tunnel_url


def start_bot(webapp_url=None):
    """Запуск Telegram бота"""
    print("[5/5] 🤖 Запуск Telegram бота...")
    
    env = os.environ.copy()
    if webapp_url:
        env["WEBAPP_URL"] = webapp_url
    else:
        env["WEBAPP_URL"] = ""
    
    bot_path = os.path.join(BASE_DIR, "bot.py")
    
    proc = subprocess.Popen(
        [sys.executable, bot_path],
        cwd=BASE_DIR,
        env=env
    )
    processes.append(proc)
    return proc


def cleanup():
    """Завершение всех процессов"""
    print("\n🛑 Завершение работы...")
    for proc in processes:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except:
            try:
                proc.kill()
            except:
                pass
    print("✅ Все процессы остановлены.")


def check_dependencies():
    """Проверка зависимостей"""
    print("[1/5] 📋 Проверка зависимостей...")
    
    missing = []
    
    try:
        import flask
        print("   ✅ Flask найден")
    except ImportError:
        missing.append("flask")
        print("   ❌ Flask не найден")
    
    try:
        import flask_socketio
        print("   ✅ Flask-SocketIO найден")
    except ImportError:
        missing.append("flask-socketio")
        print("   ❌ Flask-SocketIO не найден")
    
    if missing:
        print(f"   ⚠️  Отсутствуют зависимости: {', '.join(missing)}")
        print("   💡 Установка зависимостей...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install"] + missing, 
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print("   ✅ Зависимости установлены")
        except Exception as e:
            print(f"   ❌ Ошибка установки: {e}")
            return False
    
    return True


def main():
    print_header()
    
    # 1. Проверяем зависимости
    if not check_dependencies():
        print("❌ Не удалось установить зависимости.")
        input("Нажмите Enter для выхода...")
        return
    print()
    
    # 2. Скачиваем cloudflared
    print("[2/5] 📦 Подготовка cloudflared...")
    if not download_cloudflared():
        print()
        print("❌ Не удалось подготовить cloudflared.")
        print("   Бот будет запущен без Mini App.")
        print()
        input("   Нажмите Enter для продолжения...")
    print()
    
    # 3. Запуск webapp
    webapp_proc = start_webapp()
    print()
    
    # 4. Запуск туннеля
    tunnel_url = None
    if os.path.exists(CLOUDFLARED_PATH):
        tunnel_proc, tunnel_url = start_tunnel()
    else:
        print("[4/5] ⚠️  cloudflared не найден — туннель пропущен")
    print()
    
    # 5. Запуск бота
    bot_proc = start_bot(tunnel_url)
    print()
    
    # Итоговая информация
    print("=" * 50)
    print("   ✅ Всё запущено!")
    print()
    print(f"   🌐 WebApp:  http://localhost:5000")
    if tunnel_url:
        print(f"   🔗 Туннель: {tunnel_url}")
        print(f"   📱 Mini App работает через туннель")
    else:
        print(f"   ⚠️  Туннель не создан — Mini App отключен")
    print(f"   🤖 Бот работает")
    print()
    print("   Нажмите Ctrl+C для остановки всего")
    print("=" * 50)
    
    # Ожидаем завершения бота
    try:
        bot_proc.wait()
    except KeyboardInterrupt:
        pass
    finally:
        cleanup()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        cleanup()
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")
        cleanup()
        input("\nНажмите Enter для выхода...")
