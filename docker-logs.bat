@echo off
chcp 65001 >nul
echo Логи контейнеров (Ctrl+C для выхода):
docker-compose logs -f
