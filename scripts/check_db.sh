#!/bin/bash

# Скрипт для перевірки підключення до бази даних

echo "🔍 Перевірка бази даних..."

# Читаємо DATABASE_URL з .env
if [ -f .env ]; then
    source .env
    DB_URL="${DATABASE_URL:-postgresql://postgres:postgres@localhost:5432/family_house}"
else
    DB_URL="postgresql://postgres:postgres@localhost:5432/family_house"
    echo "⚠️ Файл .env не знайдено, використовую значення за замовчуванням"
fi

echo "📊 DATABASE_URL: $DB_URL"
echo ""

# Парсимо URL
# Формат: postgresql://user:password@host:port/database
if [[ $DB_URL =~ postgresql://([^:]+):([^@]+)@([^:]+):([^/]+)/(.+) ]]; then
    DB_USER="${BASH_REMATCH[1]}"
    DB_PASS="${BASH_REMATCH[2]}"
    DB_HOST="${BASH_REMATCH[3]}"
    DB_PORT="${BASH_REMATCH[4]}"
    DB_NAME="${BASH_REMATCH[5]}"
    
    echo "👤 Користувач: $DB_USER"
    echo "🖥️  Хост: $DB_HOST"
    echo "🔌 Порт: $DB_PORT"
    echo "🗄️  База даних: $DB_NAME"
    echo ""
    
    # Перевірка через psql
    echo "1️⃣ Перевірка через psql..."
    if PGPASSWORD="$DB_PASS" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c "SELECT current_database(), version();" > /dev/null 2>&1; then
        echo "✅ Підключення успішне!"
        PGPASSWORD="$DB_PASS" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c "SELECT current_database() as database, version() as pg_version;"
    else
        echo "❌ Помилка підключення"
        echo "Перевірте:"
        echo "  - Чи запущений PostgreSQL?"
        echo "  - Чи правильні дані в DATABASE_URL?"
        echo "  - Чи існує база даних $DB_NAME?"
    fi
    
    echo ""
    echo "2️⃣ Перевірка списку баз даних..."
    PGPASSWORD="$DB_PASS" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -l | grep "$DB_NAME" && echo "✅ База даних $DB_NAME знайдена!" || echo "❌ База даних $DB_NAME не знайдена"
    
else
    echo "❌ Не вдалося розпарсити DATABASE_URL"
    echo "Очікуваний формат: postgresql://user:password@host:port/database"
fi

