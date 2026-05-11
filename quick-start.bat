@echo off
chcp 65001 >nul
title BeeTeacher - Быстрый запуск
color 0A

cd /d "%~dp0"

echo ============================================
echo    🐝 BeeTeacher - Быстрый запуск
echo ============================================
echo.

:: Активируем venv
if not exist "venv\Scripts\activate.bat" (
    echo Создание venv...
    python -m venv venv
)
call venv\Scripts\activate.bat

:: Ставим зависимости
pip install -q flask aiogram sqlalchemy 2>nul

:: Запускаем всё
echo.
echo 🚀 Запуск компонентов...
echo.

:: Запуск упрощённого веб-приложения (БЕЗ socketio)
start "WebApp" cmd /c "cd /d "%~dp0" && call venv\Scripts\activate.bat && python webapp\app_simple.py"

:: Ждём 3 секунды
timeout /t 3 /nobreak >nul

:: Скачиваем cloudflared если нужно
if not exist "cloudflared.exe" (
    echo ⬇️  Скачивание cloudflared...
    powershell -Command "Invoke-WebRequest -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile 'cloudflared.exe'" 2>nul
)

:: Запуск туннеля
start "Tunnel" cmd /c "cloudflared.exe tunnel --url http://localhost:5000"

:: Ждём 5 секунд для создания туннеля
echo ⏳ Ожидание туннеля...
timeout /t 5 /nobreak >nul

:: Ищем URL в процессах
echo 🔍 Поиск URL туннеля...
for /f "tokens=*" %%a in ('tasklist /v /fi "imagename eq cloudflared.exe"') do set TUNNEL_INFO=%%a

echo.
echo ============================================
echo ✅ Всё запущено!
echo.
echo 🌐 Локально: http://localhost:5000  
echo 🔗 Туннель: проверьте окно "Tunnel"
echo.
echo 💡 Скопируйте URL из окна Tunnel (https://...)
echo    и установите его в переменную окружения:
echo.
echo    set WEBAPP_URL=https://your-url.trycloudflare.com
echo.
echo ============================================
echo.

:: Запуск бота
set /p WEBAPP_URL="📋 Вставьте URL туннеля (или Enter для пропуска): "

echo.
echo 🤖 Запуск бота...
python bot.py

pause
