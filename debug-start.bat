@echo off
chcp 65001 >nul
title BeeTeacher - Отладочный запуск
color 0E

cd /d "%~dp0"

echo ============================================
echo    🐝 BeeTeacher - Пошаговая диагностика
echo ============================================
echo.

:: ==================== ШАГ 1: ПРОВЕРКА PYTHON ====================
echo [Шаг 1] Проверка Python...
python --version
if errorlevel 1 (
    echo ❌ Python не найден!
    pause
    exit /b 1
)
echo ✅ Python найден
echo.

:: ==================== ШАГ 2: ВИРТУАЛЬНОЕ ОКРУЖЕНИЕ ====================
echo [Шаг 2] Активация виртуального окружения...
if not exist "venv\Scripts\activate.bat" (
    echo Создание venv...
    python -m venv venv
)
call venv\Scripts\activate.bat
echo ✅ venv активирован
echo.

:: ==================== ШАГ 3: УСТАНОВКА ЗАВИСИМОСТЕЙ ====================
echo [Шаг 3] Установка зависимостей...
echo Устанавливаю зависимости для бота...
pip install -q aiogram sqlalchemy aiohttp aiofiles
echo Устанавливаю зависимости для веб-приложения...
pip install -q flask flask-socketio python-socketio gevent eventlet
echo ✅ Зависимости установлены
echo.

:: ==================== ШАГ 4: ТЕСТ КОМПОНЕНТОВ ====================
echo [Шаг 4] Тест компонентов...
python test-webapp.py
echo.
pause
echo.

:: ==================== ШАГ 5: ЗАПУСК ВЕБ-ПРИЛОЖЕНИЯ ====================
echo [Шаг 5] Запуск веб-приложения...
echo.
echo 📝 Сейчас откроется окно с веб-приложением.
echo 💡 Проверьте, что нет ошибок и есть строка:
echo    "Running on http://0.0.0.0:5000"
echo.
echo После проверки НЕ ЗАКРЫВАЙТЕ это окно!
echo Нажмите Enter здесь для продолжения...
pause

start "BeeTeacher-WebApp" cmd /c "cd /d "%~dp0" && call venv\Scripts\activate.bat && python webapp\app.py && pause"

timeout /t 5 /nobreak

:: ==================== ШАГ 6: ПРОВЕРКА LOCALHOST ====================
echo.
echo [Шаг 6] Проверка localhost:5000...
echo Открываю браузер с http://localhost:5000
start http://localhost:5000
echo.
echo ❓ Открылась ли страница в браузере?
echo    1 - Да, страница работает (продолжить)
echo    2 - Нет, ошибка (остановить)
echo.
set /p BROWSER_WORKS="Ваш выбор: "

if "%BROWSER_WORKS%"=="2" (
    echo.
    echo ❌ Веб-приложение не работает!
    echo 💡 Проверьте окно "BeeTeacher-WebApp" на наличие ошибок.
    echo.
    pause
    exit /b 1
)

echo ✅ localhost:5000 работает!
echo.

:: ==================== ШАГ 7: ТУННЕЛЬ ====================
echo [Шаг 7] Создание туннеля...
echo.
echo 📝 Сейчас откроется окно с cloudflared туннелем.
echo 💡 В нём появится HTTPS URL вида:
echo    https://xxxxx-xx-xxx.trycloudflare.com
echo.
echo Скопируйте этот URL и вставьте сюда!
echo.
pause

:: Скачиваем cloudflared если его нет
if not exist "cloudflared.exe" (
    echo ⬇️  Скачивание cloudflared.exe...
    powershell -Command "Invoke-WebRequest -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile 'cloudflared.exe'"
    echo ✅ cloudflared.exe скачан
)

start "BeeTeacher-Tunnel" cmd /k "cloudflared.exe tunnel --url http://localhost:5000"

timeout /t 8 /nobreak

echo.
set /p TUNNEL_URL="📋 Вставьте URL туннеля: "

if "%TUNNEL_URL%"=="" (
    echo ⚠️  URL не введён - бот запустится без Mini App
    set "TUNNEL_URL="
) else (
    echo ✅ URL туннеля: %TUNNEL_URL%
    echo.
    echo 🔍 Открываю туннель в браузере для проверки...
    start %TUNNEL_URL%
    echo.
    echo ❓ Открылась ли страница через туннель?
    echo    1 - Да (продолжить)
    echo    2 - Нет (всё равно продолжить)
    echo.
    set /p TUNNEL_WORKS="Ваш выбор: "
)

:: ==================== ШАГ 8: ЗАПУСК БОТА ====================
echo.
echo [Шаг 8] Запуск бота...
echo.

if not "%TUNNEL_URL%"=="" (
    echo ✅ WEBAPP_URL = %TUNNEL_URL%
    set "WEBAPP_URL=%TUNNEL_URL%"
) else (
    echo ⚠️  Туннель не настроен
)

echo.
echo 📝 Бот запускается...
echo 💡 Для остановки нажмите Ctrl+C
echo.
echo ⚠️  НЕ ЗАКРЫВАЙТЕ окна WebApp и Tunnel!
echo.
pause

python bot.py

echo.
echo ============================================
echo Бот остановлен
echo ============================================
pause
