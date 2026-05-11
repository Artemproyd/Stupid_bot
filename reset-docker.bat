@echo off
chcp 65001 >nul
title Сброс Docker Desktop

echo ============================================
echo    🔄 Сброс Docker Desktop к заводским настройкам
echo ============================================
echo.

echo ⚠️  ВНИМАНИЕ: Все контейнеры и образы будут удалены!
echo.
set /p confirm="Продолжить? (y/N): "
if /i not "%confirm%"=="y" (
    echo Отменено пользователем
    pause
    exit /b 0
)

echo.
echo 1️⃣ Остановка Docker Desktop...
taskkill /f /im "Docker Desktop.exe" 2>nul
wsl --shutdown
timeout /t 5 >nul

echo 2️⃣ Удаление данных Docker...
rmdir /s /q "%APPDATA%\Docker" 2>nul
rmdir /s /q "%APPDATA%\Docker Desktop" 2>nul
rmdir /s /q "%LOCALAPPDATA%\Docker" 2>nul

echo 3️⃣ Сброс WSL...
wsl --unregister docker-desktop 2>nul
wsl --unregister docker-desktop-data 2>nul

echo 4️⃣ Запуск Docker Desktop...
start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"

echo.
echo ⏳ Ожидание инициализации Docker Desktop...
echo    Это может занять несколько минут
timeout /t 60 >nul

echo.
echo 5️⃣ Проверка Docker...
docker version

echo.
echo ============================================
echo ✅ Сброс завершен!
echo    Если проблема осталась, используйте reinstall-docker.bat
echo ============================================

pause