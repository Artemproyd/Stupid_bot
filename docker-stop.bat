@echo off
chcp 65001 >nul
echo Остановка контейнеров...
docker-compose down
echo ✅ Контейнеры остановлены
pause
