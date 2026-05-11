@echo off
chcp 65001 >nul
title Установка Docker в WSL

echo ============================================
echo    🐧 Установка Docker в WSL Ubuntu
echo ============================================
echo.

echo 1️⃣ Запуск WSL и установка Docker...
wsl bash -c "
echo '🔄 Обновление пакетов...'
sudo apt update

echo '📦 Установка зависимостей...'
sudo apt install -y ca-certificates curl gnupg lsb-release

echo '🔑 Добавление GPG ключа Docker...'
sudo mkdir -p /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg

echo '📋 Добавление репозитория Docker...'
echo \"deb [arch=\$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \$(lsb_release -cs) stable\" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

echo '🔄 Обновление списка пакетов...'
sudo apt update

echo '🐳 Установка Docker...'
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin

echo '👤 Добавление пользователя в группу docker...'
sudo usermod -aG docker \$USER

echo '🚀 Запуск Docker daemon...'
sudo service docker start

echo '✅ Docker установлен! Проверка версии:'
docker --version
docker-compose --version || docker compose version
"

echo.
echo ============================================
echo ✅ Docker установлен в WSL!
echo.
echo 🚀 Теперь используйте docker-start-wsl.bat
echo    для запуска проектов через WSL
echo ============================================

pause