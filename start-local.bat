@echo off
chcp 65001 >nul
title BeeTeacher - Локальный запуск
color 0A

cd /d "%~dp0"

:: Проверка Python
python --version >nul 2>&1
if errorlevel 1 (
    echo Python не найден! Установите Python 3.10+
    echo https://www.python.org/downloads/
    pause
    exit /b 1
)

:: Активация виртуального окружения
if not exist "venv\Scripts\activate.bat" (
    echo Создание виртуального окружения...
    python -m venv venv
)
call venv\Scripts\activate.bat

:: Установка зависимостей
echo Установка зависимостей...
pip install -r requirements.txt --quiet 2>nul
pip install -r webapp\requirements.txt --quiet 2>nul

:: Запуск лаунчера
echo.
python launcher.py

pause
