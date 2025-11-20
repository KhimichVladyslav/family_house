# 🏨 Швидке налаштування Booking.com

## 📋 Що потрібно зробити

### Крок 1: Отримати ICS календарі з Booking.com

1. **Відкрийте Booking.com Extranet:**
   - Перейдіть на [admin.booking.com](https://admin.booking.com/)
   - Увійдіть в свій акаунт

2. **Знайдіть ICS календар:**
   
   **Варіант А (найпростіший):**
   - В меню: **"Тарифи і наявність номерів"** → **"Календар"**
   - У правому верхньому куті: **"Експорт"** або **"iCal"**
   - Скопіюйте URL календаря
   
   **Варіант Б:**
   - **"Помешкання"** → **"Налаштування"** → **"Календар"**
   - Знайдіть **"Експорт календаря"** або **"iCal feed"**
   - Скопіюйте URL

3. **Якщо у вас 4 окремі помешкання:**
   - Отримайте окремий ICS URL для кожної квартири
   - Кожна квартира має свій Property ID в Booking.com

4. **Якщо у вас одне помешкання з 4 номерами:**
   - Можна використати один ICS URL для всіх квартир
   - Або створити окремі календарі для кожного номера (якщо можливо)

### Крок 2: Налаштуйте .env файл

Відкрийте файл `.env` та додайте:

```env
# Для квартири 146
BOOKING_ICS_URL_1=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/YOUR_PROPERTY_ID?token=YOUR_TOKEN
BOOKING_ICS_APT_1=1

# Для квартири 147
BOOKING_ICS_URL_2=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/YOUR_PROPERTY_ID_2?token=YOUR_TOKEN_2
BOOKING_ICS_APT_2=2

# Для квартири 148
BOOKING_ICS_URL_3=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/YOUR_PROPERTY_ID_3?token=YOUR_TOKEN_3
BOOKING_ICS_APT_3=3

# Для квартири 149
BOOKING_ICS_URL_4=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/YOUR_PROPERTY_ID_4?token=YOUR_TOKEN_4
BOOKING_ICS_APT_4=4
```

**Важливо:**
- `BOOKING_ICS_APT_X` - це ID квартири в вашій БД (1, 2, 3, 4 відповідають квартирам 146, 147, 148, 149)
- Замініть `YOUR_PROPERTY_ID` та `YOUR_TOKEN` на реальні значення з Booking.com
- Не діліться цими URL публічно - вони містять токени доступу!

### Крок 3: Перезапустіть сервіси

```bash
docker-compose restart worker beat
```

### Крок 4: Перевірте синхронізацію

1. **Автоматична синхронізація:**
   - Відбувається кожні 6 годин автоматично
   - Перевірте логи: `docker-compose logs worker`

2. **Ручна синхронізація (для тесту):**
   ```bash
   docker-compose exec worker pdm run python -c "
   from app.tasks import sync_booking_data
   result = sync_booking_data()
   print(result)
   "
   ```

3. **Перевірте в боті:**
   - Відкрийте бота
   - Натисніть **"📋 Бронювання"**
   - Мають з'явитися синхронізовані бронювання

## 🔍 Як знайти Property ID

1. В Extranet перейдіть в **"Помешкання"** → **"Налаштування"**
2. В URL браузера побачите щось типу:
   ```
   https://admin.booking.com/hotels/admin/extranet_ng/manage/hotel/1893059
   ```
   Число `1893059` - це ваш Property ID

## 📊 Що синхронізується

- ✅ Дати заїзду та виїзду
- ✅ Ім'я гостя
- ✅ Референс бронювання
- ✅ Статус бронювання
- ✅ Деталі з ICS календаря

## ⚠️ Важливі примітки

1. **ICS календар оновлюється автоматично** Booking.com при зміні бронювань
2. **Синхронізація відбувається кожні 6 годин** автоматично
3. **Не потрібен спеціальний доступ** - ICS доступний всім власникам
4. **Не діліться ICS URL публічно** - вони містять токени доступу

## 🆘 Якщо не можете знайти ICS URL

1. **Зверніться до підтримки Booking.com:**
   - В Extranet: **"Допомога"** → **"Зв'язатися з нами"**
   - Запит: "Як отримати iCal календар для мого помешкання?"

2. **Перевірте email:**
   - Booking.com іноді надсилає посилання на календар в email-листах

3. **Альтернатива - експорт CSV:**
   - **Бронювання** → **Експорт** → CSV
   - Можна створити скрипт для імпорту (якщо потрібно)

## 📝 Приклад налаштування

Якщо у вас:
- Квартира 146 → Property ID: 1893059
- Квартира 147 → Property ID: 1893060
- Квартира 148 → Property ID: 1893061
- Квартира 149 → Property ID: 1893062

То в `.env`:
```env
BOOKING_ICS_URL_1=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/1893059?token=abc123...
BOOKING_ICS_APT_1=1

BOOKING_ICS_URL_2=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/1893060?token=def456...
BOOKING_ICS_APT_2=2

BOOKING_ICS_URL_3=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/1893061?token=ghi789...
BOOKING_ICS_APT_3=3

BOOKING_ICS_URL_4=https://admin.booking.com/hotels/admin/extranet_ng/manage/ical/1893062?token=jkl012...
BOOKING_ICS_APT_4=4
```

**Готово!** 🎉 Після налаштування бронювання будуть синхронізуватися автоматично.

