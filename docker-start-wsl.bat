@echo off
chcp 65001 >nul
title BeeTeacher Docker (WSL)

echo ============================================
echo    🐝 BeeTeacher - Запуск через WSL Docker
echo ============================================
echo.

echo 🔍 Проверка WSL...
wsl --status >nul 2>&1
if errorlevel 1 (
    echo ❌ WSL не настроен!
    echo 💡 Запустите: wsl --install
    pause
    exit /b 1
)

echo 🔍 Проверка Docker в WSL...
wsl docker --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Docker не установлен в WSL!
    echo 💡 Установите Docker в Ubuntu:
    echo    wsl
    echo    curl -fsSL https://get.docker.com -o get-docker.sh
    echo    sudo sh get-docker.sh
    pause
    exit /b 1
)

echo 🔨 Сборка и запуск через WSL...
wsl cd /mnt/c/Users/PC-ACER/Desktop/"Новая папка (9)"/111 ^&^& docker-compose up --build -d

echo.
echo ============================================
echo ✅ Контейнеры запущены через WSL!
echo.
echo 🌐 Web App: http://localhost:5000
echo 🤖 Telegram Bot: работает в контейнере
echo.
echo Команды для WSL:
echo   wsl docker-compose logs -f      - логи
echo   wsl docker-compose down         - остановить
echo   wsl docker-compose restart      - перезапустить
echo ============================================

pause