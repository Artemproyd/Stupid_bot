@echo off
chcp 65001 >nul
title Диагностика виртуализации

echo ============================================
echo    🔍 Диагностика поддержки виртуализации
echo ============================================
echo.

echo 📋 Информация о системе:
systeminfo | findstr /C:"System Type" /C:"Total Physical Memory"
echo.

echo 🔧 Проверка поддержки виртуализации:
systeminfo | findstr /i hyper
echo.

echo 💻 Проверка процессора:
wmic cpu get Name,VirtualizationFirmwareEnabled /format:list
echo.

echo 🐳 Проверка Docker:
docker --version 2>nul
if errorlevel 1 (
    echo ❌ Docker не установлен или не запущен
) else (
    echo ✅ Docker найден
)
echo.

echo 🪟 Проверка WSL:
wsl --status 2>nul
if errorlevel 1 (
    echo ❌ WSL не настроен
) else (
    echo ✅ WSL настроен
)
echo.

echo 🔍 Проверка Hyper-V:
powershell -Command "Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V | Select-Object State"
echo.

echo ============================================
echo 📝 Рекомендации:
echo.
echo 1. Включите виртуализацию в BIOS/UEFI
echo 2. Включите Hyper-V в Windows
echo 3. Или используйте WSL2 backend для Docker
echo ============================================

pause