#!/bin/bash

# Скрипт для оновлення вже задеплоєного бота
# Використання: ./deploy/update.sh [docker|systemd]

set -e

METHOD=${1:-docker}
PROJECT_DIR="/opt/family_house"

echo "🔄 Оновлення проекту (метод: $METHOD)..."

if [ "$METHOD" = "docker" ]; then
    cd $PROJECT_DIR
    
    echo "📥 Оновлення коду..."
    git pull
    
    echo "🔨 Перебудова контейнерів..."
    docker-compose -f docker-compose.prod.yml build
    
    echo "🔄 Перезапуск сервісів..."
    docker-compose -f docker-compose.prod.yml up -d
    
    echo "✅ Оновлення завершено!"
    docker-compose -f docker-compose.prod.yml ps
    
elif [ "$METHOD" = "systemd" ]; then
    if [ "$EUID" -ne 0 ]; then 
        echo "❌ Будь ласка, запустіть скрипт від root (sudo ./deploy/update.sh systemd)"
        exit 1
    fi
    
    cd $PROJECT_DIR
    
    echo "📥 Оновлення коду..."
    sudo -u www-data git pull
    
    echo "📦 Оновлення залежностей..."
    cd $PROJECT_DIR
    source venv/bin/activate
    pdm install
    
    echo "🔄 Перезапуск сервісів..."
    systemctl restart family-house-api.service
    systemctl restart family-house-bot.service
    systemctl restart family-house-celery-worker.service
    systemctl restart family-house-celery-beat.service
    
    echo "✅ Оновлення завершено!"
    systemctl status family-house-bot.service --no-pager
    
else
    echo "❌ Невідомий метод: $METHOD"
    echo "Використання: ./deploy/update.sh [docker|systemd]"
    exit 1
fi

