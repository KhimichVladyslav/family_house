# Інструкції з деплою

Цей документ описує способи деплою Family House бота на сервер.

## 🐳 Варіант 1: Docker Compose (Рекомендовано)

Найпростіший спосіб для production деплою.

### Вимоги:
- Docker
- Docker Compose
- Сервер з мінімум 2GB RAM

### Кроки:

1. **Підключіться до сервера:**
```bash
ssh user@your-server.com
```

2. **Клонуйте репозиторій:**
```bash
git clone <repository_url> /opt/family_house
cd /opt/family_house
```

3. **Створіть .env файл:**
```bash
cp .env.example .env
nano .env  # Заповніть необхідні значення
```

4. **Запустіть деплой:**
```bash
chmod +x deploy/docker-deploy.sh
./deploy/docker-deploy.sh
```

5. **Перевірте статус:**
```bash
docker-compose -f docker-compose.prod.yml ps
docker-compose -f docker-compose.prod.yml logs -f bot
```

### Оновлення:

```bash
cd /opt/family_house
git pull
docker-compose -f docker-compose.prod.yml build
docker-compose -f docker-compose.prod.yml up -d
```

---

## ⚙️ Варіант 2: Systemd сервіси (Без Docker)

Для серверів без Docker або для більшого контролю.

### Вимоги:
- Ubuntu/Debian сервер
- Python 3.13
- PostgreSQL
- Redis
- Root доступ

### Кроки:

1. **Встановіть залежності:**
```bash
sudo apt update
sudo apt install -y python3.13 python3.13-venv postgresql redis-server
```

2. **Налаштуйте PostgreSQL:**
```bash
sudo -u postgres psql
CREATE DATABASE family_house;
CREATE USER family_house_user WITH PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE family_house TO family_house_user;
\q
```

3. **Налаштуйте Redis:**
```bash
sudo systemctl enable redis-server
sudo systemctl start redis-server
```

4. **Клонуйте репозиторій:**
```bash
sudo git clone <repository_url> /opt/family_house
sudo chown -R www-data:www-data /opt/family_house
```

5. **Створіть .env файл:**
```bash
sudo nano /opt/family_house/.env
# Заповніть необхідні значення
```

6. **Запустіть деплой скрипт:**
```bash
sudo chmod +x /opt/family_house/deploy/deploy.sh
sudo /opt/family_house/deploy/deploy.sh
```

### Управління сервісами:

```bash
# Перегляд статусу
sudo systemctl status family-house-bot.service

# Перезапуск
sudo systemctl restart family-house-bot.service

# Перегляд логів
sudo journalctl -u family-house-bot.service -f

# Зупинка
sudo systemctl stop family-house-bot.service
```

### Оновлення:

```bash
cd /opt/family_house
sudo -u www-data git pull
sudo systemctl restart family-house-api.service
sudo systemctl restart family-house-bot.service
sudo systemctl restart family-house-celery-worker.service
sudo systemctl restart family-house-celery-beat.service
```

---

## 🌐 Варіант 3: VPS з популярними провайдерами

### DigitalOcean / Hetzner / AWS EC2

1. Створіть VPS (мінімум 2GB RAM, 1 CPU)
2. Встановіть Docker:
```bash
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER
```

3. Встановіть Docker Compose:
```bash
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose
```

4. Дотримуйтесь інструкцій з Варіанту 1

---

## 🔒 Безпека

### Firewall (UFW):
```bash
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 8000/tcp   # API (якщо потрібен зовнішній доступ)
sudo ufw enable
```

### Nginx Reverse Proxy (опціонально):
```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

### SSL сертифікат (Let's Encrypt):
```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.com
```

---

## 📊 Моніторинг

### Перевірка здоров'я сервісів:

```bash
# Docker
docker-compose -f docker-compose.prod.yml ps

# Systemd
sudo systemctl status family-house-*.service
```

### Логи:

```bash
# Docker
docker-compose -f docker-compose.prod.yml logs -f

# Systemd
sudo journalctl -u family-house-bot.service -f
```

### Автоматичний перезапуск:

Обидва варіанти (Docker та Systemd) налаштовані на автоматичний перезапуск при падінні.

---

## 🆘 Вирішення проблем

### Бот не відповідає:
1. Перевірте логи: `docker-compose logs bot` або `journalctl -u family-house-bot`
2. Перевірте токен в `.env`
3. Перевірте підключення до БД

### Помилки підключення до БД:
1. Перевірте що PostgreSQL запущений
2. Перевірте `DATABASE_URL` в `.env`
3. Перевірте права доступу користувача БД

### Контейнери падають:
1. Перевірте логи: `docker-compose logs`
2. Перевірте ресурси: `docker stats`
3. Перевірте `.env` файл

---

## 📝 Checklist перед деплоєм

- [ ] Створено Telegram бота через @BotFather
- [ ] Отримано Telegram User ID через @userinfobot
- [ ] Налаштовано `.env` файл з усіма необхідними значеннями
- [ ] Перевірено підключення до сервера
- [ ] Встановлено всі залежності (Docker або системні)
- [ ] Налаштовано firewall
- [ ] Протестовано локально перед деплоєм

---

## 🔄 Автоматичний деплой через CI/CD

Можна налаштувати автоматичний деплой через GitHub Actions або GitLab CI. Приклад:

```yaml
# .github/workflows/deploy.yml
name: Deploy
on:
  push:
    branches: [main]
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: Deploy to server
        uses: appleboy/ssh-action@master
        with:
          host: ${{ secrets.HOST }}
          username: ${{ secrets.USERNAME }}
          key: ${{ secrets.SSH_KEY }}
          script: |
            cd /opt/family_house
            git pull
            docker-compose -f docker-compose.prod.yml up -d --build
```

