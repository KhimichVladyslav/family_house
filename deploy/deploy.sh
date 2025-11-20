#!/bin/bash

# Скрипт для деплою Family House бота на сервер
# Використання: ./deploy/deploy.sh [production|development]

set -e

ENVIRONMENT=${1:-production}
PROJECT_DIR="/opt/family_house"
SERVICE_USER="www-data"

echo "🚀 Початок деплою для середовища: $ENVIRONMENT"

# Перевірка чи запущено від root
if [ "$EUID" -ne 0 ]; then 
    echo "❌ Будь ласка, запустіть скрипт від root (sudo ./deploy/deploy.sh)"
    exit 1
fi

# Створення директорії проекту
echo "📁 Створення директорії проекту..."
mkdir -p $PROJECT_DIR
cd $PROJECT_DIR

# Копіювання файлів проекту
echo "📋 Копіювання файлів..."
# Припускаємо що файли вже скопійовані через git або інший спосіб
# Якщо ні, розкоментуйте наступні рядки:
# git clone <repository_url> $PROJECT_DIR
# cd $PROJECT_DIR

# Створення віртуального середовища
if [ ! -d "venv" ]; then
    echo "🐍 Створення віртуального середовища..."
    python3 -m venv venv
fi

# Активація та встановлення залежностей
echo "📦 Встановлення залежностей..."
source venv/bin/activate
pip install --upgrade pip
pip install pdm
pdm install

# Налаштування прав доступу
echo "🔐 Налаштування прав доступу..."
chown -R $SERVICE_USER:$SERVICE_USER $PROJECT_DIR
chmod +x $PROJECT_DIR/deploy/*.sh

# Копіювання systemd сервісів
echo "⚙️ Налаштування systemd сервісів..."
cp deploy/systemd/*.service /etc/systemd/system/
systemctl daemon-reload

# Запуск сервісів
echo "🔄 Запуск сервісів..."
systemctl enable family-house-api.service
systemctl enable family-house-bot.service
systemctl enable family-house-celery-worker.service
systemctl enable family-house-celery-beat.service

systemctl restart family-house-api.service
systemctl restart family-house-bot.service
systemctl restart family-house-celery-worker.service
systemctl restart family-house-celery-beat.service

# Перевірка статусу
echo "✅ Перевірка статусу сервісів..."
sleep 5
systemctl status family-house-api.service --no-pager
systemctl status family-house-bot.service --no-pager
systemctl status family-house-celery-worker.service --no-pager
systemctl status family-house-celery-beat.service --no-pager

echo "🎉 Деплой завершено!"
echo ""
echo "📝 Корисні команди:"
echo "  Перегляд логів: journalctl -u family-house-bot.service -f"
echo "  Перезапуск: systemctl restart family-house-bot.service"
echo "  Статус: systemctl status family-house-bot.service"

