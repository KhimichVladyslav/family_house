# 🚀 Швидкий старт деплою

## Варіант 1: Docker Compose (5 хвилин)

### На сервері виконайте:

```bash
# 1. Клонуйте репозиторій
git clone <repository_url> /opt/family_house
cd /opt/family_house

# 2. Створіть .env файл
cp .env.example .env
nano .env  # Заповніть TELEGRAM_BOT_TOKEN та TELEGRAM_ADMIN_ID

# 3. Запустіть деплой
chmod +x deploy/docker-deploy.sh
./deploy/docker-deploy.sh

# 4. Перевірте статус
docker-compose -f docker-compose.prod.yml ps
docker-compose -f docker-compose.prod.yml logs -f bot
```

**Готово!** Бот працює і автоматично перезапускається при падінні.

---

## Варіант 2: Systemd (10 хвилин)

### На сервері виконайте:

```bash
# 1. Встановіть залежності
sudo apt update
sudo apt install -y python3.13 python3.13-venv postgresql redis-server

# 2. Налаштуйте PostgreSQL
sudo -u postgres psql
CREATE DATABASE family_house;
\q

# 3. Клонуйте репозиторій
sudo git clone <repository_url> /opt/family_house
sudo chown -R www-data:www-data /opt/family_house

# 4. Створіть .env файл
sudo nano /opt/family_house/.env  # Заповніть необхідні значення

# 5. Запустіть деплой
sudo chmod +x /opt/family_house/deploy/deploy.sh
sudo /opt/family_house/deploy/deploy.sh
```

**Готово!** Бот працює як systemd сервіс.

---

## 📝 Що потрібно перед деплоєм:

1. ✅ **Telegram Bot Token** - отримайте у [@BotFather](https://t.me/BotFather)
   - Відправте `/newbot` та дотримуйтесь інструкцій

2. ✅ **Telegram User ID** - отримайте у [@userinfobot](https://t.me/userinfobot)
   - Відправте `/start` та скопіюйте ваш ID

3. ✅ **Сервер** з:
   - Мінімум 2GB RAM
   - Docker (для Варіанту 1) або Python 3.13 (для Варіанту 2)
   - Доступ до інтернету

---

## 🔄 Оновлення після деплою:

```bash
# Docker
cd /opt/family_house
./deploy/update.sh docker

# Systemd
sudo /opt/family_house/deploy/update.sh systemd
```

---

## 🏥 Перевірка здоров'я:

```bash
# Docker
./deploy/health-check.sh docker

# Systemd
sudo /opt/family_house/deploy/health-check.sh systemd
```

---

## 📚 Детальні інструкції:

Дивіться [deploy/README.md](deploy/README.md) для повної документації.

---

## ❓ Проблеми?

1. **Бот не відповідає:**
   - Перевірте `.env` файл
   - Перевірте логи: `docker-compose logs bot` або `journalctl -u family-house-bot`

2. **Помилки БД:**
   - Перевірте що PostgreSQL запущений
   - Перевірте `DATABASE_URL` в `.env`

3. **Контейнери падають:**
   - Перевірте ресурси: `docker stats`
   - Перевірте логи: `docker-compose logs`

