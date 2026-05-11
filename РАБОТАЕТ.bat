@echo off
chcp 65001 >nul
title BeeTeacher - Запуск с туннелем
color 0A

cd /d "%~dp0"

echo.
echo ╔════════════════════════════════════════════════════════╗
echo ║         🐝 BeeTeacher - Запуск с Mini App            ║
echo ╚════════════════════════════════════════════════════════╝
echo.

:: Активация venv
if not exist "venv\Scripts\activate.bat" (
    echo [1/6] Создание виртуального окружения...
    python -m venv venv
) else (
    echo [1/6] ✅ Виртуальное окружение найдено
)
call venv\Scripts\activate.bat
echo.

:: Установка зависимостей
echo [2/6] Установка зависимостей...
pip install -q flask aiogram sqlalchemy 2>nul
echo      ✅ Зависимости установлены
echo.

:: Запуск веб-приложения
echo [3/6] 🌐 Запуск веб-приложения (упрощённая версия)...
start "WebApp" cmd /k "title BeeTeacher-WebApp && cd /d "%~dp0" && call venv\Scripts\activate.bat && python webapp\app_simple.py"
echo      ✅ Веб-приложение запущено в отдельном окне
timeout /t 3 /nobreak >nul
echo.

:: Проверка localhost
echo [4/6] 🔍 Проверка localhost:5000...
start http://localhost:5000
timeout /t 2 /nobreak >nul
echo      💡 Откройте страницу в браузере
echo      💡 Если видите страницу - всё работает!
echo.

:: Скачивание cloudflared
if not exist "cloudflared.exe" (
    echo [5/6] ⬇️  Скачивание cloudflared...
    powershell -Command "try { Invoke-WebRequest -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile 'cloudflared.exe' } catch { Write-Host 'Ошибка скачивания' }" 2>nul
    if exist "cloudflared.exe" (
        echo      ✅ cloudflared скачан
    ) else (
        echo      ❌ Не удалось скачать cloudflared
        echo      💡 Скачайте вручную или используйте без Mini App
        goto :skip_tunnel
    )
) else (
    echo [5/6] ✅ cloudflared найден
)
echo.

:: Запуск туннеля
echo ╔════════════════════════════════════════════════════════╗
echo ║   🚇 ЗАПУСК ТУННЕЛЯ - ВНИМАНИЕ!                       ║
echo ╚════════════════════════════════════════════════════════╝
echo.
echo   Сейчас откроется окно "Tunnel".
echo   В нём появится HTTPS URL вида:
echo.
echo   ┌──────────────────────────────────────────────────┐
echo   │  https://xxxxx-xxx-xxx.trycloudflare.com         │
echo   └──────────────────────────────────────────────────┘
echo.
echo   📋 СКОПИРУЙТЕ этот URL и вставьте сюда!
echo.
pause

start "Tunnel" cmd /k "title BeeTeacher-Tunnel && cloudflared.exe tunnel --url http://localhost:5000"
timeout /t 8 /nobreak >nul

echo.
set /p TUNNEL_URL="   Вставьте URL туннеля: "

if "%TUNNEL_URL%"=="" (
    echo.
    echo   ⚠️  URL не введён
    goto :skip_tunnel
)

:: Проверка туннеля
echo.
echo   ✅ URL получен: %TUNNEL_URL%
echo   🔍 Проверка туннеля...
start %TUNNEL_URL%
echo   💡 Откройте страницу в браузере
timeout /t 3 /nobreak >nul
goto :start_bot

:skip_tunnel
echo.
echo   ⚠️  Туннель пропущен - Mini App не будет работать
set "TUNNEL_URL="

:start_bot
echo.
echo [6/6] 🤖 Запуск Telegram бота...
echo.

if not "%TUNNEL_URL%"=="" (
    echo ╔════════════════════════════════════════════════════════╗
    echo ║   ✅ WEBAPP_URL установлен!                           ║
    echo ║   %TUNNEL_URL%
    echo ╚════════════════════════════════════════════════════════╝
    set "WEBAPP_URL=%TUNNEL_URL%"
) else (
    echo ╔════════════════════════════════════════════════════════╗
    echo ║   ⚠️  WEBAPP_URL не установлен                        ║
    echo ║   Mini App кнопка НЕ появится в боте                 ║
    echo ╚════════════════════════════════════════════════════════╝
)

echo.
echo   Бот запускается...
echo   Нажмите Ctrl+C для остановки
echo.
echo ╔════════════════════════════════════════════════════════╗
echo ║   ⚠️  НЕ ЗАКРЫВАЙТЕ окна WebApp и Tunnel!            ║
echo ╚════════════════════════════════════════════════════════╝
echo.

python bot.py

echo.
echo ╔════════════════════════════════════════════════════════╗
echo ║   Бот остановлен                                      ║
echo ║   Закройте окна WebApp и Tunnel вручную               ║
echo ╚════════════════════════════════════════════════════════╝
pause
