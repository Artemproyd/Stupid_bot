@echo off
chcp 65001 >nul
title BeeTeacher Docker

echo ============================================
echo    🐝 BeeTeacher - Запуск через Docker
echo ============================================
echo.

:: Проверка Docker
echo 🔍 Проверка Docker...
docker --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Docker не найден! Установите Docker Desktop
    pause
    exit /b 1
)

echo 🔍 Проверка Docker daemon...
docker info >nul 2>&1
if errorlevel 1 (
    echo ❌ Docker daemon не запущен!
    echo 💡 Запустите Docker Desktop и попробуйте снова
    echo 🔧 Или запустите fix-docker.bat для автоматического исправления
    pause
    exit /b 1
)

echo 🔨 Сборка и запуск контейнеров...
docker-compose up --build -d

echo.
echo ============================================
echo ✅ Контейнеры запущены!
echo.
echo 🌐 Web App: http://localhost:5000
echo 🤖 Telegram Bot: работает в контейнере
echo.
echo Команды:
echo   docker-compose logs -f      - логи
echo   docker-compose down         - остановить
echo   docker-compose restart      - перезапустить
echo ============================================

pause
