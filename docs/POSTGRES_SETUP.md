# 🗄️ Налаштування PostgreSQL для Family House

## Варіант 1: Автоматично через Docker Compose (Найпростіше)

Якщо ви використовуєте Docker Compose, база даних створиться автоматично!

Просто запустіть:
```bash
docker-compose up -d postgres
```

База даних `family_house` буде створена автоматично з налаштуваннями:
- **Користувач:** `postgres`
- **Пароль:** `postgres`
- **База даних:** `family_house`
- **Порт:** `5432`

---

## Варіант 2: Вручну (якщо PostgreSQL встановлений локально)

### Крок 1: Підключіться до PostgreSQL

```bash
sudo -u postgres psql
```

Або якщо у вас є пароль:
```bash
psql -U postgres -h localhost
```

### Крок 2: Створіть базу даних

Введіть команду (без ```sql, просто SQL):
```sql
CREATE DATABASE family_house;
```

**Важливо:** Після команди натисніть Enter. Не копіюйте markdown форматування (```sql)!

### Крок 3: Створіть користувача (опціонально, для безпеки)

Введіть команди по одній (без ```sql):
```sql
CREATE USER family_house_user WITH PASSWORD 'your_secure_password';
```

Потім:
```sql
GRANT ALL PRIVILEGES ON DATABASE family_house TO family_house_user;
```

**Або виконайте все одразу через командний рядок (без входу в psql):**
```bash
sudo -u postgres psql << EOF
CREATE DATABASE family_house;
CREATE USER family_house_user WITH PASSWORD 'your_secure_password';
GRANT ALL PRIVILEGES ON DATABASE family_house TO family_house_user;
EOF
```

### Крок 4: Вихід

```sql
\q
```

### Крок 5: Оновіть `.env` файл

Якщо ви створили окремого користувача, оновіть `DATABASE_URL` в `.env`:

```env
DATABASE_URL=postgresql://family_house_user:your_secure_password@localhost:5432/family_house
```

Якщо використовуєте стандартного користувача `postgres`:

```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/family_house
```

---

## Варіант 3: Через командний рядок (одна команда)

```bash
sudo -u postgres createdb family_house
```

Або з паролем:
```bash
createdb -U postgres -h localhost family_house
```

---

## Перевірка створення БД

### Спосіб 1: Перегляд списку всіх баз даних (Найпростіше)

```bash
sudo -u postgres psql -l
```

Або якщо ви вже в psql:
```sql
\l
```

Ви повинні побачити `family_house` в списку баз даних.

**Приклад виводу:**
```
                                  List of databases
   Name    |  Owner   | Encoding |   Collate   |    Ctype    | ICU Locale | Locale Provider |   Access privileges   
-----------+----------+----------+-------------+-------------+------------+-----------------+-----------------------
 family_house | postgres | UTF8     | en_US.UTF-8 | en_US.UTF-8 |            | libc            | 
 postgres  | postgres | UTF8     | en_US.UTF-8 | en_US.UTF-8 |            | libc            | 
 template0 | postgres | UTF8     | en_US.UTF-8 | en_US.UTF-8 |            | libc            | =c/postgres          +
           |          |          |             |             |            |                 | postgres=CTc/postgres
 template1 | postgres | UTF8     | en_US.UTF-8 | en_US.UTF-8 |            | libc            | =c/postgres          +
           |          |          |             |             |            |                 | postgres=CTc/postgres
```

### Спосіб 2: Підключення до бази даних

```bash
sudo -u postgres psql -d family_house
```

Якщо підключення успішне, ви побачите:
```
psql (16.10)
Type "help" for help.

family_house=#
```

### Спосіб 3: Виконання команди в БД

```bash
psql -U postgres -d family_house -c "SELECT current_database();"
```

Або перевірка версії PostgreSQL:
```bash
psql -U postgres -d family_house -c "SELECT version();"
```

### Спосіб 4: Перевірка через Python/SQLAlchemy

```bash
python3 -c "from sqlalchemy import create_engine; engine = create_engine('postgresql://postgres:postgres@localhost:5432/family_house'); print('✅ Підключення успішне!' if engine.connect() else '❌ Помилка')"
```

### Спосіб 5: Перевірка через наш додаток

```bash
# Якщо використовуєте Docker
docker-compose exec api pdm run python -c "from app.db import engine; print('✅ БД доступна!' if engine.connect() else '❌ Помилка')"

# Якщо локально
pdm run python -c "from app.db import engine; print('✅ БД доступна!' if engine.connect() else '❌ Помилка')"
```

---

## Структура DATABASE_URL

Формат URL для підключення:
```
postgresql://[користувач]:[пароль]@[хост]:[порт]/[назва_бази]
```

**Приклади:**

```env
# Локальна БД з користувачем postgres
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/family_house

# Локальна БД з окремим користувачем
DATABASE_URL=postgresql://family_house_user:password123@localhost:5432/family_house

# Docker контейнер
DATABASE_URL=postgresql://postgres:postgres@postgres:5432/family_house

# Віддалена БД
DATABASE_URL=postgresql://user:password@example.com:5432/family_house
```

---

## Після створення БД

Після створення бази даних, запустіть ініціалізацію:

### Якщо використовуєте Docker:

```bash
docker-compose exec api pdm run python -m app.init_db
```

### Якщо локально:

```bash
pdm run python -m app.init_db
```

Це створить:
- ✅ Всі необхідні таблиці
- ✅ Адміністратора з вашим Telegram ID
- ✅ 4 квартири за замовчуванням

---

## Вирішення проблем

### Помилка: "database does not exist"
- Перевірте що база даних створена: `psql -U postgres -l`
- Перевірте правильність назви в `DATABASE_URL`

### Помилка: "password authentication failed"
- Перевірте пароль в `DATABASE_URL`
- Перевірте налаштування `pg_hba.conf`

### Помилка: "could not connect to server"
- Перевірте що PostgreSQL запущений: `sudo systemctl status postgresql`
- Перевірте хост та порт в `DATABASE_URL`
- Для Docker: перевірте що контейнер запущений: `docker-compose ps`

---

## Додаткові корисні команди

### Перегляд всіх баз даних:
```sql
\l
```

### Підключення до конкретної БД:
```sql
\c family_house
```

### Перегляд таблиць:
```sql
\dt
```

### Видалення БД (обережно!):
```sql
DROP DATABASE family_house;
```

