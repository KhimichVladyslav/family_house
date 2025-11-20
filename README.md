# Family House - Телеграм бот для управління орендним житлом

Повноцінний телеграм бот для ведення бізнесу з оренди житла з підтримкою доходів/витрат, комунікації з мешканцями та інтеграцією з API букінгу.

> 🚀 **Швидкий деплой?** Дивіться [DEPLOY_QUICKSTART.md](DEPLOY_QUICKSTART.md)

## 🚀 Функціонал

### Для адміністраторів:
- 💰 **Ведення доходів та витрат** - додавання транзакцій по квартирах
- 📊 **Статистика** - детальна статистика по доходах, витратах та прибутку
- 🏠 **Управління квартирами** - 4 квартири з окремим обліком
- 📨 **Повідомлення від мешканців** - отримання та відповіді на повідомлення
- 📋 **Бронювання** - перегляд майбутніх бронювань
- 🔄 **Синхронізація з API букінгу** - автоматична синхронізація бронювань

### Для мешканців:
- 💬 **Зв'язок з адміністратором** - можливість написати адміну
- 📊 **Особиста статистика** - перегляд інформації про свою квартиру

## 🛠 Технології

- **FastAPI** - REST API для інтеграцій
- **PostgreSQL** - основна база даних
- **SQLAlchemy** - ORM для роботи з БД
- **Redis** - кешування та черги
- **Celery** - фонові задачі та періодичні синхронізації
- **python-telegram-bot** - телеграм бот
- **Docker & Docker Compose** - контейнеризація

## 📋 Встановлення

### 1. Клонування репозиторію

```bash
git clone <repository_url>
cd family_house
```

### 2. Налаштування змінних оточення

Створіть файл `.env` на основі `.env.example`:

```bash
cp .env.example .env
```

Заповніть необхідні значення:

```env
# Telegram Bot
TELEGRAM_BOT_TOKEN=your_bot_token_here  # Отримайте у @BotFather
TELEGRAM_ADMIN_ID=469336729  # Головний адміністратор (замініть на свій ID)
TELEGRAM_ADMIN_IDS=123456789,987654321  # Додаткові адміністратори через кому (опціонально)

# Database (за замовчуванням)
DATABASE_URL=postgresql://postgres:postgres@postgres:5432/family_house

# Redis (за замовчуванням)
REDIS_URL=redis://redis:6379/0

# Booking API (опціонально)
BOOKING_API_KEY=your_booking_api_key
BOOKING_API_URL=https://api.booking.com/v1

# Celery
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0
```

### 3. Отримання Telegram Bot Token

1. Відкрийте Telegram та знайдіть [@BotFather](https://t.me/BotFather)
2. Відправте команду `/newbot`
3. Дотримуйтесь інструкцій для створення бота
4. Скопіюйте отриманий токен в `.env`

### 4. Отримання Telegram User ID

1. Відкрийте Telegram та знайдіть [@userinfobot](https://t.me/userinfobot)
2. Відправте команду `/start`
3. Скопіюйте ваш ID в `.env` файл у рядок `TELEGRAM_ADMIN_ID=`

**Приклад:**
```env
TELEGRAM_ADMIN_ID=469336729
```

**Додавання кількох адміністраторів:**

Ви можете додати кілька адміністраторів через `.env` файл:

```env
# Головний адміністратор
TELEGRAM_ADMIN_ID=469336729

# Додаткові адміністратори (через кому, без пробілів)
TELEGRAM_ADMIN_IDS=123456789,987654321,555666777
```

Або додати адміністраторів через бота:
1. Відкрийте бота
2. Натисніть "⚙️ Налаштування"
3. Натисніть "👥 Адміністратори"
4. Натисніть "➕ Додати адміністратора"
5. Введіть Telegram ID користувача

**Всі адміністратори мають повний доступ до всього функціоналу!**

### 5. Запуск через Docker Compose

```bash
docker-compose up --build
```

Це запустить:
- PostgreSQL базу даних
- Redis
- FastAPI сервер (порт 8000)
- Телеграм бота
- Celery worker
- Celery beat (для періодичних задач)

### 6. Ініціалізація бази даних

Після запуску контейнерів, виконайте ініціалізацію БД:

```bash
docker-compose exec api pdm run python -m app.init_db
```

**Примітка:** Якщо ви використовуєте Docker Compose, база даних `family_house` створюється автоматично. Якщо PostgreSQL встановлений локально, дивіться [docs/POSTGRES_SETUP.md](docs/POSTGRES_SETUP.md) для інструкцій.

Це створить:
- Таблиці в базі даних
- Адміністратора з вашим Telegram ID
- 4 квартири за замовчуванням

## 📱 Використання

### Запуск бота

Після запуску всіх сервісів, бот автоматично почне працювати. Знайдіть вашого бота в Telegram та відправте `/start`.

### Команди для адміністратора:

- **💰 Додати дохід** - додати дохід від оренди
- **💸 Додати витрату** - додати витрату (ремонт, комунальні тощо)
- **📊 Статистика** - перегляд статистики за місяць
- **🏠 Квартири** - список квартир
- **📨 Повідомлення** - непрочитані повідомлення від мешканців
- **📋 Бронювання** - майбутні бронювання

### Для мешканців:

- **💬 Написати адміну** - відправити повідомлення адміністратору
- **📊 Моя статистика** - інформація про свою квартиру

## 🔌 API Endpoints

FastAPI надає REST API на порту 8000:

- `GET /` - інформація про API
- `GET /health` - перевірка здоров'я сервісу
- `POST /transactions` - створити транзакцію
- `GET /transactions` - отримати список транзакцій
- `GET /apartments` - список квартир
- `GET /apartments/{id}` - інформація про квартиру
- `GET /bookings` - список бронювань
- `GET /statistics` - статистика доходів/витрат
- `POST /bookings/webhook` - webhook для подій від системи букінгу

Документація API доступна за адресою: `http://localhost:8000/docs`

## 🔄 Періодичні задачі

Celery Beat автоматично виконує:

- **Синхронізація з API букінгу** - кожні 6 годин
- **Щоденний звіт** - о 9:00 ранку адміну відправляється звіт за попередній день

## 🏗 Структура проекту

```
family_house/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI додаток
│   ├── bot.py               # Телеграм бот
│   ├── config.py            # Конфігурація
│   ├── db.py                # Підключення до БД
│   ├── models.py            # Моделі SQLAlchemy
│   ├── tasks.py             # Celery задачі
│   ├── celery_app.py        # Celery конфігурація
│   ├── celery_beat.py       # Розклад періодичних задач
│   ├── utils.py             # Допоміжні функції
│   └── init_db.py           # Ініціалізація БД
├── docker-compose.yml       # Docker Compose конфігурація
├── Dockerfile               # Docker образ
├── pyproject.toml           # Залежності проекту
├── .env.example             # Приклад змінних оточення
└── README.md                # Документація
```

## 🔧 Розробка

### Локальний запуск без Docker

1. Встановіть залежності:
```bash
pdm install
```

2. Запустіть PostgreSQL та Redis локально або через Docker:
```bash
docker-compose up postgres redis -d
```

3. Запустіть сервіси:
```bash
# FastAPI
pdm run uvicorn app.main:app --reload

# Бот (в окремому терміналі)
pdm run python -m app.bot

# Celery Worker (в окремому терміналі)
pdm run celery -A app.celery_app worker --loglevel=INFO

# Celery Beat (в окремому терміналі)
pdm run celery -A app.celery_app beat --loglevel=INFO
```

## 📝 Налаштування інтеграції з API букінгу

Для інтеграції з API букінгу є кілька варіантів:

### Варіант 1: ICS/iCal календарі (найпростіше)

Якщо ваш сервіс надає ICS файли:

1. Додайте в `.env`:
```env
BOOKING_ICS_URL_1=https://example.com/calendar/apartment1.ics
BOOKING_ICS_APT_1=1
```

2. Синхронізація працює автоматично кожні 6 годин

### Варіант 2: REST API

1. Додайте в `.env`:
```env
BOOKING_API_KEY=your_api_key
BOOKING_API_URL=https://api.example.com/v1
```

2. Оновіть функцію `sync_booking_data` в `app/tasks.py` під ваш API

**Детальні інструкції:** Дивіться [docs/BOOKING_API_SETUP.md](docs/BOOKING_API_SETUP.md)

## 🚀 Деплой на сервер

**Важливо:** Для постійної доступності бази даних її також потрібно розгорнути на сервері. Дивіться [docs/DATABASE_DEPLOYMENT.md](docs/DATABASE_DEPLOYMENT.md) для деталей.

Для постійної роботи бота на сервері є кілька варіантів:

### Варіант 1: Docker Compose (Рекомендовано)

```bash
# На сервері
git clone <repository_url> /opt/family_house
cd /opt/family_house
cp .env.example .env
# Заповніть .env файл
chmod +x deploy/docker-deploy.sh
./deploy/docker-deploy.sh
```

### Варіант 2: Systemd сервіси

```bash
# На сервері
sudo chmod +x deploy/deploy.sh
sudo ./deploy/deploy.sh
```

**Детальні інструкції:** Дивіться [deploy/README.md](deploy/README.md)

### Перевірка роботи після деплою:

```bash
# Docker
docker-compose -f docker-compose.prod.yml logs -f bot

# Systemd
sudo journalctl -u family-house-bot.service -f
```

## 🐛 Вирішення проблем

### Бот не відповідає
- Перевірте правильність `TELEGRAM_BOT_TOKEN` в `.env`
- Перевірте логи контейнера: `docker-compose logs bot`

### Помилки підключення до БД
- Переконайтесь що PostgreSQL запущений: `docker-compose ps`
- Перевірте `DATABASE_URL` в `.env`

### Celery задачі не виконуються
- Перевірте що Redis запущений
- Перевірте логи worker: `docker-compose logs worker`

## 📄 Ліцензія

MIT

## 👨‍💻 Автор

Vladyslav Khimich
