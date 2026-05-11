@echo off
chcp 65001 >nul
title Переустановка Docker Desktop

echo ============================================
echo    🔄 Переустановка Docker Desktop
echo ============================================
echo.

echo ⚠️  ВНИМАНИЕ: Этот скрипт удалит Docker Desktop
echo    и все контейнеры/образы будут потеряны!
echo.
set /p confirm="Продолжить? (y/N): "
if /i not "%confirm%"=="y" (
    echo Отменено пользователем
    pause
    exit /b 0
)

echo.
echo 1️⃣ Остановка всех Docker процессов...
taskkill /f /im "Docker Desktop.exe" 2>nul
taskkill /f /im "dockerd.exe" 2>nul
taskkill /f /im "docker.exe" 2>nul
wsl --shutdown

echo 2️⃣ Удаление Docker Desktop...
echo 💡 Откроется окно удаления программ
echo    Найдите "Docker Desktop" и удалите его
start ms-settings:appsfeatures

echo.
echo 3️⃣ После удаления Docker Desktop:
echo    1. Скачайте новую версию с https://docker.com/products/docker-desktop
echo    2. Установите с настройками по умолчанию
echo    3. При первом запуске выберите WSL2 backend
echo    4. Запустите docker-start.bat снова
echo.

pause