# 🗄️ Варіанти розгортання бази даних

## 📊 Порівняння варіантів

| Варіант | Доступність | Надійність | Вартість | Складність |
|--------|-------------|-----------|----------|------------|
| **Локальна БД** | Тільки коли ПК включений | Низька | Безкоштовно | Легко |
| **БД на VPS сервері** | 24/7 (якщо сервер працює) | Середня | $5-20/міс | Середня |
| **Managed Database** | 24/7 з гарантією | Висока | $15-50/міс | Легко |
| **Docker на сервері** | 24/7 (якщо сервер працює) | Середня | $5-20/міс | Легко |

---

## 🏠 Варіант 1: Локальна БД (для розробки)

**Коли використовувати:** Для тестування та розробки на вашому комп'ютері.

**Переваги:**
- ✅ Безкоштовно
- ✅ Швидкий доступ
- ✅ Повний контроль

**Недоліки:**
- ❌ БД недоступна коли комп'ютер вимкнений
- ❌ Немає резервного копіювання
- ❌ Неможливо підключитися з інших місць

**Налаштування:**
```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/family_house
```

---

## 🖥️ Варіант 2: БД на VPS сервері (Рекомендовано)

**Коли використовувати:** Для production середовища з постійною доступністю.

**Переваги:**
- ✅ Доступна 24/7
- ✅ Можна підключитися з будь-якого місця
- ✅ Можна налаштувати автоматичні бекапи
- ✅ Відносно недорого ($5-20/міс)

**Недоліки:**
- ❌ Потрібен сервер
- ❌ Потрібно налаштовувати безпеку

### Налаштування на VPS:

#### Крок 1: Встановіть PostgreSQL на сервері

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install -y postgresql postgresql-contrib

# Запустіть сервіс
sudo systemctl enable postgresql
sudo systemctl start postgresql
```

#### Крок 2: Створіть базу даних

```bash
sudo -u postgres psql << EOF
CREATE DATABASE family_house;
CREATE USER family_house_user WITH PASSWORD 'secure_password_here';
GRANT ALL PRIVILEGES ON DATABASE family_house TO family_house_user;
EOF
```

#### Крок 3: Налаштуйте доступ (якщо потрібен віддалений доступ)

Відредагуйте `/etc/postgresql/*/main/pg_hba.conf`:
```
host    family_house    family_house_user    0.0.0.0/0    md5
```

Відредагуйте `/etc/postgresql/*/main/postgresql.conf`:
```
listen_addresses = '*'
```

Перезапустіть PostgreSQL:
```bash
sudo systemctl restart postgresql
```

#### Крок 4: Оновіть `.env` на сервері

```env
DATABASE_URL=postgresql://family_house_user:secure_password_here@localhost:5432/family_house
```

#### Крок 5: Налаштуйте firewall

```bash
sudo ufw allow from your_ip to any port 5432
# АБО (небезпечно, тільки для тестування)
sudo ufw allow 5432/tcp
```

---

## 🐳 Варіант 3: Docker на сервері (Найпростіше)

**Коли використовувати:** Якщо вже використовуєте Docker Compose.

**Переваги:**
- ✅ Найпростіше налаштування
- ✅ Автоматичне створення БД
- ✅ Легко оновлювати
- ✅ Ізольоване середовище

**Недоліки:**
- ❌ Потрібен сервер з Docker

### Налаштування:

Просто використовуйте `docker-compose.prod.yml`:

```bash
# На сервері
git clone <repository_url> /opt/family_house
cd /opt/family_house
cp .env.example .env
# Заповніть .env
./deploy/docker-deploy.sh
```

База даних створиться автоматично в Docker контейнері і буде доступна 24/7.

---

## ☁️ Варіант 4: Managed Database (Найнадійніше)

**Коли використовувати:** Для критично важливих проектів з високими вимогами до надійності.

**Переваги:**
- ✅ Автоматичні бекапи
- ✅ Висока надійність (99.9% uptime)
- ✅ Автоматичні оновлення
- ✅ Масштабування
- ✅ Техпідтримка

**Недоліки:**
- ❌ Дорожче ($15-50/міс)
- ❌ Менше контролю

### Популярні провайдери:

#### DigitalOcean Managed Database
```bash
# Створіть через веб-інтерфейс або CLI
doctl databases create family_house --engine pg --region nyc1 --size db-s-1vcpu-1gb

# Отримайте connection string
doctl databases connection family_house
```

#### AWS RDS
```bash
# Створіть через AWS Console або CLI
aws rds create-db-instance \
  --db-instance-identifier family-house \
  --db-instance-class db.t3.micro \
  --engine postgres \
  --master-username postgres \
  --master-user-password your_password \
  --allocated-storage 20
```

#### Heroku Postgres
```bash
heroku addons:create heroku-postgresql:hobby-dev
heroku config:get DATABASE_URL
```

### Оновіть `.env`:

```env
DATABASE_URL=postgresql://user:password@managed-db-host:5432/family_house
```

---

## 🔒 Безпека для віддаленої БД

### 1. Використовуйте сильні паролі

```bash
# Генеруйте випадковий пароль
openssl rand -base64 32
```

### 2. Обмежте доступ по IP

В `pg_hba.conf`:
```
host    family_house    family_house_user    YOUR_IP/32    md5
```

### 3. Використовуйте SSL з'єднання

```env
DATABASE_URL=postgresql://user:pass@host:5432/db?sslmode=require
```

### 4. Регулярні бекапи

```bash
# Додайте в crontab
0 2 * * * pg_dump -U family_house_user family_house > /backups/db_$(date +\%Y\%m\%d).sql
```

---

## 📋 Рекомендації

### Для початку:
1. **Docker на VPS** - найпростіше та достатньо надійне
2. Використовуйте `docker-compose.prod.yml`
3. Налаштуйте автоматичні бекапи

### Для production:
1. **Managed Database** - якщо бюджет дозволяє
2. Або **PostgreSQL на VPS** з правильним налаштуванням
3. Обов'язково налаштуйте бекапи
4. Використовуйте SSL з'єднання

---

## 🚀 Швидкий старт (Docker на сервері)

```bash
# 1. На сервері
git clone <repository_url> /opt/family_house
cd /opt/family_house

# 2. Налаштуйте .env
cp .env.example .env
nano .env  # Заповніть TELEGRAM_BOT_TOKEN та TELEGRAM_ADMIN_ID

# 3. Запустіть все (включаючи БД)
./deploy/docker-deploy.sh

# 4. Ініціалізуйте БД
docker-compose -f docker-compose.prod.yml exec api pdm run python -m app.init_db
```

**Готово!** БД працює 24/7 на сервері.

---

## 🔄 Міграція з локальної БД на серверну

### Експорт з локальної БД:

```bash
pg_dump -U postgres family_house > backup.sql
```

### Імпорт на сервер:

```bash
# На сервері
psql -U family_house_user -d family_house < backup.sql
```

---

## ❓ Часті питання

**Q: Чи можна використовувати SQLite замість PostgreSQL?**
A: Технічно можна, але не рекомендується для production. SQLite не підтримує одночасні запити та менш надійний.

**Q: Скільки коштує VPS для БД?**
A: Від $5/міс (DigitalOcean, Hetzner) до $20/міс для більш потужних серверів.

**Q: Чи потрібен окремий сервер для БД?**
A: Ні, БД може бути на тому ж сервері що і бот, але для великих навантажень краще окремий сервер.

**Q: Як часто робити бекапи?**
A: Щодня для production, щотижня для development.

