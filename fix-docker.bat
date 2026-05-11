@echo off
chcp 65001 >nul
title Исправление Docker Desktop

echo ============================================
echo    🔧 Исправление Docker Desktop
echo ============================================
echo.

echo 1️⃣ Остановка Docker Desktop...
taskkill /f /im "Docker Desktop.exe" 2>nul
timeout /t 3 >nul

echo 2️⃣ Очистка Docker процессов...
docker system prune -f 2>nul
timeout /t 2 >nul

echo 3️⃣ Перезапуск WSL...
wsl --shutdown
timeout /t 5 >nul

echo 4️⃣ Запуск Docker Desktop...
start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"

echo.
echo ⏳ Ожидание запуска Docker Desktop (30 сек)...
timeout /t 30 >nul

echo.
echo 5️⃣ Проверка статуса Docker...
docker info 2>nul
if errorlevel 1 (
    echo ❌ Docker все еще не работает
    echo.
    echo 💡 Попробуйте:
    echo    1. Открыть Docker Desktop вручную
    echo    2. В настройках выбрать WSL2 backend
    echo    3. Перезапустить компьютер
) else (
    echo ✅ Docker работает!
    echo.
    echo 🚀 Теперь можно запускать docker-compose...
)

echo.
pause