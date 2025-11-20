# 🏨 Booking.com API - Детальний гайд

## 📍 Де знайти API доступ в Booking.com Extranet

### Крок 1: Вхід в Extranet

1. Відкрийте [Booking.com Extranet](https://admin.booking.com/)
2. Увійдіть зі своїми обліковими даними

### Крок 2: Навігація до API

**Варіант А: Через меню Account**
1. Натисніть на ваш профіль (правый верхній кут)
2. Оберіть **"Account"** або **"Акаунт"**
3. Знайдіть розділ **"API Access"** або **"Доступ до API"**
4. Якщо розділу немає - перейдіть до Варіанту Б

**Варіант Б: Через URL напряму**
1. Перейдіть за адресою: `https://admin.booking.com/hotels/admin/extranet_ng/manage/account/api_access`
2. Або: `https://admin.booking.com/hotels/admin/extranet_ng/manage/account`

**Варіант В: Через меню Property (Помешкання)**
1. В меню виберіть **"Помешкання"** (Property)
2. Оберіть **"Налаштування"** (Settings)
3. Шукайте **"API"** або **"Інтеграції"** (Integrations)

### Крок 3: Запит на API доступ

Якщо API Access ще не активований:

1. Натисніть **"Request API Access"** або **"Запросити доступ до API"**
2. Заповніть форму:
   - **Причина використання**: "Автоматизація управління бронюваннями"
   - **Опис проекту**: "Інтеграція з власною системою управління"
3. Підтвердіть запит

**Примітка:** Booking.com може зайняти кілька днів для схвалення запиту.

---

## 🔑 Альтернативні способи отримання даних

### Варіант 1: ICS календар (найпростіше) ⭐

Booking.com надає ICS календар для кожного помешкання:

1. В Extranet перейдіть в **"Тарифи і наявність номерів"** (Rates and availability)
2. Оберіть **"Календар"** (Calendar)
3. Знайдіть кнопку **"Експорт календаря"** або **"iCal"**
4. Скопіюйте URL календаря (виглядає як: `https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/...`)

**Або через налаштування:**
1. **Помешкання** → **Налаштування** → **Календар**
2. Знайдіть розділ **"Експорт календаря"**
3. Скопіюйте **iCal URL**

**Використання:**
Додайте в `.env`:
```env
BOOKING_ICS_URL_1=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/YOUR_PROPERTY_ID
BOOKING_ICS_APT_1=1
```

### Варіант 2: XML інтеграція (для партнерів)

Якщо ви партнер Booking.com:

1. **Помешкання** → **Налаштування** → **Інтеграції**
2. Оберіть **"XML інтеграція"**
3. Отримайте:
   - **Username**
   - **Password**
   - **Property ID**

**Використання:**
```env
BOOKING_API_KEY=username:password
BOOKING_API_URL=https://distribution-xml.booking.com/2.0/json
```

### Варіант 3: Booking.com Connectivity API

Для технічних партнерів:

1. Перейдіть на [Booking.com Connectivity Solutions](https://www.booking.com/connectivity/)
2. Зареєструйтеся як технічний партнер
3. Після схвалення отримаєте:
   - **API Key**
   - **API Secret**
   - **Property IDs**

---

## 🔍 Як знайти Property ID

Ваш Property ID видно на скріншоті: **1893059**

Також можна знайти:
1. В URL сторінки: `.../property/1893059/...`
2. В шапці Extranet (біля назви помешкання)
3. В налаштуваннях помешкання

---

## 📋 Покрокова інструкція для ICS (рекомендовано)

### Крок 1: Отримайте ICS URL

1. Відкрийте Booking.com Extranet
2. Перейдіть: **Помешкання** → **Налаштування** → **Календар**
3. Знайдіть **"Експорт календаря"** або **"iCal"**
4. Скопіюйте URL (виглядає приблизно так):
   ```
   https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/1893059?token=XXXXX
   ```

### Крок 2: Додайте в .env

```env
# Для квартири 1
BOOKING_ICS_URL_1=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/1893059?token=YOUR_TOKEN
BOOKING_ICS_APT_1=1

# Для квартири 2 (якщо є окреме помешкання)
BOOKING_ICS_URL_2=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/ANOTHER_ID?token=YOUR_TOKEN
BOOKING_ICS_APT_2=2
```

### Крок 3: Перезапустіть сервіси

```bash
docker-compose restart worker beat
```

### Крок 4: Тестування

```bash
# Тест синхронізації
docker-compose exec -T api pdm run python -c "
from app.tasks import sync_booking_data
result = sync_booking_data()
print(result)
"
```

---

## 🔐 Безпека ICS URL

**Важливо:** ICS URL містить токен доступу. Не публікуйте його публічно!

- ✅ Додайте в `.env` (він в `.gitignore`)
- ✅ Не комітьте в Git
- ✅ Не діліться в чатах/форумах

---

## 📞 Якщо не можете знайти API доступ

### Варіант 1: Зверніться до підтримки

1. В Extranet: **Допомога** (Help) → **Зв'язатися з нами**
2. Запит: "Як отримати доступ до API або ICS календаря для автоматизації?"

### Варіант 2: Використайте ICS календар

ICS календар доступний завжди і не потребує спеціального доступу.

### Варіант 3: Ручний експорт

1. **Бронювання** → **Експорт**
2. Експортуйте в CSV/Excel
3. Імпортуйте вручну (можна автоматизувати через скрипт)

---

## 🧪 Перевірка ICS URL

Перевірте чи працює ваш ICS URL:

```bash
curl "YOUR_ICS_URL" | head -20
```

Має показати щось на кшталт:
```
BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Booking.com//...
BEGIN:VEVENT
...
```

---

## 📝 Приклад налаштування для вашого випадку

Базуючись на вашому скріншоті (Property ID: 1893059):

```env
# .env файл
BOOKING_ICS_URL_1=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/1893059?token=YOUR_TOKEN_HERE
BOOKING_ICS_APT_1=1

# Якщо у вас 4 окремі помешкання в Booking.com:
BOOKING_ICS_URL_2=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/ANOTHER_ID?token=TOKEN
BOOKING_ICS_APT_2=2
# і так далі...
```

---

## ❓ Часті питання

**Q: Чи потрібен спеціальний доступ для ICS?**
A: Ні, ICS календар доступний всім власникам помешкань.

**Q: Як часто оновлюється ICS?**
A: Booking.com оновлює календар автоматично. Наша система синхронізується кожні 6 годин.

**Q: Чи можна синхронізувати частіше?**
A: Так, змініть розклад в `app/celery_beat.py`:
```python
'schedule': crontab(minute=0),  # Кожну годину
```

**Q: Якщо у мене 4 квартири в одному помешканні?**
A: Якщо всі квартири в одному помешканні Booking.com, використовуйте один ICS URL для всіх. Система розподілить бронювання по квартирах автоматично (потрібно буде додати логіку розподілу).

---

## 🚀 Швидкий старт

1. Знайдіть ICS URL в Extranet (див. вище)
2. Додайте в `.env`
3. Перезапустіть: `docker-compose restart worker beat`
4. Перевірте в боті: **Бронювання**

Готово! 🎉

