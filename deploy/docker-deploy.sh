#!/bin/bash

# Скрипт для деплою через Docker Compose
# Використання: ./deploy/docker-deploy.sh

set -e

echo "🐳 Деплой через Docker Compose..."

# Перевірка наявності Docker
if ! command -v docker &> /dev/null; then
    echo "❌ Docker не встановлено. Встановіть Docker спочатку."
    exit 1
fi

if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose не встановлено. Встановіть Docker Compose спочатку."
    exit 1
fi

# Перевірка наявності .env файлу
if [ ! -f .env ]; then
    echo "❌ Файл .env не знайдено. Створіть його на основі .env.example"
    exit 1
fi

# Зупинка старих контейнерів
echo "🛑 Зупинка старих контейнерів..."
docker-compose -f docker-compose.prod.yml down || true

# Побудова образів
echo "🔨 Побудова Docker образів..."
docker-compose -f docker-compose.prod.yml build --no-cache

# Запуск сервісів
echo "🚀 Запуск сервісів..."
docker-compose -f docker-compose.prod.yml up -d

# Очікування готовності
echo "⏳ Очікування готовності сервісів..."
sleep 10

# Ініціалізація БД
echo "🗄️ Ініціалізація бази даних..."
docker-compose -f docker-compose.prod.yml exec -T api pdm run python -m app.init_db || echo "⚠️ Помилка ініціалізації БД (можливо вже ініціалізована)"

# Перевірка статусу
echo "✅ Перевірка статусу контейнерів..."
docker-compose -f docker-compose.prod.yml ps

echo ""
echo "🎉 Деплой завершено!"
echo ""
echo "📝 Корисні команди:"
echo "  Перегляд логів: docker-compose -f docker-compose.prod.yml logs -f bot"
echo "  Перезапуск: docker-compose -f docker-compose.prod.yml restart bot"
echo "  Зупинка: docker-compose -f docker-compose.prod.yml down"
echo "  Статус: docker-compose -f docker-compose.prod.yml ps"

