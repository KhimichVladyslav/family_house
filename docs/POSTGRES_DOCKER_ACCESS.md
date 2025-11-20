# Налаштування PostgreSQL для доступу з Docker

Якщо ви використовуєте локальний PostgreSQL з Docker контейнерами, потрібно налаштувати PostgreSQL для прийняття з'єднань.

## Крок 1: Налаштуйте PostgreSQL для прийняття з'єднань

### 1.1. Відредагуйте `postgresql.conf`:

```bash
sudo nano /etc/postgresql/*/main/postgresql.conf
```

Знайдіть рядок:
```
#listen_addresses = 'localhost'
```

Змініть на:
```
listen_addresses = '*'  # або '0.0.0.0'
```

### 1.2. Відредагуйте `pg_hba.conf`:

```bash
sudo nano /etc/postgresql/*/main/pg_hba.conf
```

Додайте в кінець файлу:
```
# Дозволити з'єднання з Docker мережі
host    all             all             172.17.0.0/16           md5
host    all             all             172.18.0.0/16           md5
host    all             all             172.19.0.0/16           md5
```

Або для всіх IP (менш безпечно, але простіше):
```
host    all             all             0.0.0.0/0               md5
```

### 1.3. Перезапустіть PostgreSQL:

```bash
sudo systemctl restart postgresql
```

## Крок 2: Перевірте що PostgreSQL слухає на правильному порту

```bash
sudo netstat -tulpn | grep 5432
```

Має показати щось на кшталт:
```
tcp  0  0 0.0.0.0:5432  0.0.0.0:*  LISTEN  ...
```

## Альтернатива: Використати network_mode: "host"

Якщо не хочете налаштовувати PostgreSQL, можна використати `network_mode: "host"` в docker-compose.yml:

```yaml
api:
  network_mode: "host"
  # ... інші налаштування
```

Тоді в `.env` використовуйте:
```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/family_house
```

