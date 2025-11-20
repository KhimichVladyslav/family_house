#!/bin/bash

# Скрипт для перевірки здоров'я всіх сервісів
# Використання: ./deploy/health-check.sh [docker|systemd]

set -e

METHOD=${1:-docker}
PROJECT_DIR="/opt/family_house"

echo "🏥 Перевірка здоров'я сервісів (метод: $METHOD)..."
echo ""

if [ "$METHOD" = "docker" ]; then
    cd $PROJECT_DIR
    
    echo "📊 Статус контейнерів:"
    docker-compose -f docker-compose.prod.yml ps
    echo ""
    
    echo "🔍 Перевірка API:"
    if curl -f http://localhost:8000/health > /dev/null 2>&1; then
        echo "✅ API працює"
    else
        echo "❌ API не відповідає"
    fi
    echo ""
    
    echo "📝 Останні логи бота (10 рядків):"
    docker-compose -f docker-compose.prod.yml logs --tail=10 bot
    echo ""
    
    echo "💾 Використання диску:"
    docker system df
    echo ""
    
    echo "📈 Використання ресурсів:"
    docker stats --no-stream
    
elif [ "$METHOD" = "systemd" ]; then
    echo "📊 Статус сервісів:"
    systemctl status family-house-api.service --no-pager -l || true
    echo ""
    systemctl status family-house-bot.service --no-pager -l || true
    echo ""
    systemctl status family-house-celery-worker.service --no-pager -l || true
    echo ""
    systemctl status family-house-celery-beat.service --no-pager -l || true
    echo ""
    
    echo "🔍 Перевірка API:"
    if curl -f http://localhost:8000/health > /dev/null 2>&1; then
        echo "✅ API працює"
    else
        echo "❌ API не відповідає"
    fi
    echo ""
    
    echo "📝 Останні логи бота (20 рядків):"
    journalctl -u family-house-bot.service -n 20 --no-pager || true
    
else
    echo "❌ Невідомий метод: $METHOD"
    echo "Використання: ./deploy/health-check.sh [docker|systemd]"
    exit 1
fi

echo ""
echo "✅ Перевірка завершена"

