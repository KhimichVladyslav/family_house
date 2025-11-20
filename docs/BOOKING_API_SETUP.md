# 🔌 Налаштування інтеграції з API букінгу

Цей документ описує як підключити різні API букінгу для автоматичного відстеження бронювань.

## 📋 Загальна інформація

Система підтримує:
- ✅ Автоматичну синхронізацію бронювань (кожні 6 годин)
- ✅ Webhook для миттєвих оновлень
- ✅ Створення транзакцій доходів автоматично
- ✅ Збереження деталей бронювань в БД

---

## 🏨 Booking.com API

**⚠️ Важливо:** Booking.com не надає публічного API для власників помешкань. 

**Рекомендовано використовувати ICS календар** (див. розділ нижче) - це найпростіший та найнадійніший спосіб.

### Альтернатива: XML інтеграція (тільки для партнерів)

Якщо ви технічний партнер Booking.com:

1. Увійдіть в [Booking.com Extranet](https://admin.booking.com/)
2. Перейдіть в **Помешкання** → **Налаштування** → **Інтеграції**
3. Оберіть **"XML інтеграція"**
4. Отримайте:
   - **Username**
   - **Password**
   - **Property ID**

**Детальний гайд:** Дивіться [BOOKING_COM_ICS_GUIDE.md](BOOKING_COM_ICS_GUIDE.md)

### Крок 2: Налаштування `.env`

```env
BOOKING_API_KEY=your_booking_api_key_here
BOOKING_API_URL=https://distribution-xml.booking.com/2.0/json
```

### Крок 3: Оновлення коду

Оновіть функцію `sync_booking_data` в `app/tasks.py`:

```python
@celery.task(name="sync_booking_data")
def sync_booking_data():
    """Синхронізація даних з Booking.com API"""
    if not settings.BOOKING_API_KEY or not settings.BOOKING_API_URL:
        return {"status": "skipped", "reason": "Booking API not configured"}
    
    db = SessionLocal()
    try:
        headers = {
            "Authorization": f"Bearer {settings.BOOKING_API_KEY}",
            "Content-Type": "application/json"
        }
        
        apartments = db.query(Apartment).filter(Apartment.is_active == True).all()
        
        for apartment in apartments:
            if not apartment.booking_id:
                continue
                
            try:
                # Booking.com API запит
                response = requests.get(
                    f"{settings.BOOKING_API_URL}/hotelBookings",
                    headers=headers,
                    params={
                        "hotel_ids": apartment.booking_id,
                        "checkin": datetime.now().strftime("%Y-%m-%d"),
                        "checkout": (datetime.now() + timedelta(days=365)).strftime("%Y-%m-%d")
                    },
                    timeout=30
                )
                
                if response.status_code == 200:
                    data = response.json()
                    bookings = data.get("result", [])
                    
                    for booking_data in bookings:
                        booking_ref = booking_data.get("reservation_id")
                        
                        existing = db.query(Booking).filter(
                            Booking.booking_reference == booking_ref
                        ).first()
                        
                        if not existing:
                            booking = Booking(
                                apartment_id=apartment.id,
                                booking_reference=booking_ref,
                                guest_name=booking_data.get("guest_name"),
                                check_in=datetime.fromisoformat(booking_data.get("checkin")),
                                check_out=datetime.fromisoformat(booking_data.get("checkout")),
                                total_amount=float(booking_data.get("price", 0)),
                                status=booking_data.get("status", "confirmed"),
                                booking_data=json.dumps(booking_data)
                            )
                            db.add(booking)
                            
                            # Створюємо транзакцію доходу
                            if booking_data.get("price"):
                                transaction = Transaction(
                                    user_id=1,
                                    apartment_id=apartment.id,
                                    type=TransactionType.INCOME,
                                    amount=float(booking_data.get("price")),
                                    description=f"Бронювання Booking.com {booking_ref}",
                                    category="Бронювання"
                                )
                                db.add(transaction)
            except Exception as apt_error:
                print(f"Помилка синхронізації для квартири {apartment.id}: {apt_error}")
                        
        db.commit()
        return {"status": "success", "synced_apartments": len(apartments)}
        
    except Exception as e:
        db.rollback()
        return {"status": "error", "error": str(e)}
    finally:
        db.close()
```

### Крок 4: Налаштування Webhook

1. В Booking.com Extranet перейдіть в **Settings** → **Webhooks**
2. Додайте URL: `https://your-domain.com/bookings/webhook`
3. Оберіть події: `booking.created`, `booking.updated`, `booking.cancelled`

---

## 🏡 Airbnb API

### Крок 1: Отримання доступу

1. Перейдіть на [Airbnb Partner Portal](https://partners.airbnb.com/)
2. Створіть додаток в розділі **API**
3. Отримайте:
   - **Client ID**
   - **Client Secret**

### Крок 2: Налаштування `.env`

```env
BOOKING_API_KEY=your_airbnb_client_id:your_airbnb_client_secret
BOOKING_API_URL=https://api.airbnb.com/v2
```

### Крок 3: Оновлення коду

```python
# Для Airbnb потрібна OAuth автентифікація
# Додайте в tasks.py:

def get_airbnb_token():
    """Отримання OAuth токену для Airbnb"""
    client_id, client_secret = settings.BOOKING_API_KEY.split(":")
    response = requests.post(
        "https://api.airbnb.com/v1/authorize",
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret
        }
    )
    return response.json().get("access_token")

@celery.task(name="sync_booking_data")
def sync_booking_data():
    """Синхронізація даних з Airbnb API"""
    token = get_airbnb_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Airbnb-API-Key": settings.BOOKING_API_KEY.split(":")[0]
    }
    
    # Далі аналогічно до Booking.com
    # ...
```

---

## 📅 ICS/iCal файли (найпростіший варіант)

Якщо ваш сервіс букінгу надає ICS файли (календар), це найпростіший спосіб.

### Крок 1: Отримайте URL ICS файлу

Більшість сервісів надають URL типу:
- `https://example.com/calendar.ics?apartment=1`
- `https://booking.com/ical/your-property-id.ics`

### Крок 2: Налаштування `.env`

```env
BOOKING_ICS_URL_1=https://example.com/calendar/apartment1.ics
BOOKING_ICS_APT_1=1
BOOKING_ICS_URL_2=https://example.com/calendar/apartment2.ics
BOOKING_ICS_APT_2=2
# і так далі для всіх квартир
```

### Крок 3: Додайте парсер ICS

Створіть `app/ics_parser.py`:

```python
"""Парсер ICS файлів для бронювань"""
from icalendar import Calendar
from datetime import datetime
import requests
from app.db import SessionLocal
from app.models import Booking, Apartment
from app.config import settings


def parse_ics_calendar(url: str, apartment_id: int):
    """Парсинг ICS календаря та створення бронювань"""
    db = SessionLocal()
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        
        cal = Calendar.from_ical(response.text)
        
        for component in cal.walk('VEVENT'):
            summary = str(component.get('summary', ''))
            dtstart = component.get('dtstart')
            dtend = component.get('dtend')
            uid = str(component.get('uid', ''))
            
            if dtstart and dtend:
                check_in = dtstart.dt if hasattr(dtstart.dt, 'date') else dtstart.dt
                check_out = dtend.dt if hasattr(dtend.dt, 'date') else dtend.dt
                
                # Перевіряємо чи існує бронювання
                existing = db.query(Booking).filter(
                    Booking.booking_reference == uid
                ).first()
                
                if not existing:
                    booking = Booking(
                        apartment_id=apartment_id,
                        booking_reference=uid,
                        guest_name=summary,
                        check_in=check_in,
                        check_out=check_out,
                        status="confirmed",
                        booking_data=json.dumps({
                            "source": "ics",
                            "summary": summary
                        })
                    )
                    db.add(booking)
        
        db.commit()
        return True
    except Exception as e:
        db.rollback()
        print(f"Помилка парсингу ICS: {e}")
        return False
    finally:
        db.close()


def sync_ics_bookings():
    """Синхронізація всіх ICS календарів"""
    # Отримуємо налаштування з .env
    for i in range(1, 5):  # Для 4 квартир
        url = getattr(settings, f"BOOKING_ICS_URL_{i}", None)
        apt_id = getattr(settings, f"BOOKING_ICS_APT_{i}", None)
        
        if url and apt_id:
            parse_ics_calendar(url, apt_id)
```

Додайте в `pyproject.toml`:
```toml
icalendar>=5.0.0
```

---

## 🔔 Налаштування Webhook endpoint

Webhook endpoint вже налаштований в `app/main.py`:

```python
@app.post("/bookings/webhook")
async def booking_webhook(webhook_data: dict, db: Session = Depends(get_db)):
    """Webhook для отримання подій від системи букінгу"""
    from app.tasks import process_booking_webhook
    
    process_booking_webhook.delay(webhook_data)
    return {"status": "received"}
```

### Формат webhook даних

Очікуваний формат:
```json
{
  "event_type": "booking_created",
  "reference": "BK123456",
  "apartment_id": 1,
  "guest_name": "John Doe",
  "check_in": "2025-12-01",
  "check_out": "2025-12-05",
  "total_amount": 5000.00,
  "status": "confirmed"
}
```

---

## 🧪 Тестування

### Тест синхронізації вручну:

```bash
docker-compose exec -T api pdm run python -c "
from app.tasks import sync_booking_data
result = sync_booking_data()
print(result)
"
```

### Тест webhook:

```bash
curl -X POST http://localhost:8001/bookings/webhook \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "booking_created",
    "reference": "TEST123",
    "apartment_id": 1,
    "guest_name": "Test Guest",
    "check_in": "2025-12-01",
    "check_out": "2025-12-05",
    "total_amount": 5000.00
  }'
```

---

## 📝 Приклад для власного API

Якщо у вас власний сервіс букінгу:

```python
@celery.task(name="sync_booking_data")
def sync_booking_data():
    """Синхронізація з власним API"""
    db = SessionLocal()
    try:
        headers = {
            "Authorization": f"Bearer {settings.BOOKING_API_KEY}",
            "Content-Type": "application/json"
        }
        
        # Запит до вашого API
        response = requests.get(
            f"{settings.BOOKING_API_URL}/bookings",
            headers=headers,
            params={"status": "active"},
            timeout=30
        )
        
        if response.status_code == 200:
            bookings_data = response.json()
            
            for booking_data in bookings_data:
                # Адаптуйте під формат вашого API
                booking_ref = booking_data.get("id")  # або інше поле
                
                existing = db.query(Booking).filter(
                    Booking.booking_reference == str(booking_ref)
                ).first()
                
                if not existing:
                    booking = Booking(
                        apartment_id=booking_data.get("apartment_id"),
                        booking_reference=str(booking_ref),
                        guest_name=booking_data.get("guest", {}).get("name"),
                        check_in=datetime.fromisoformat(booking_data.get("check_in")),
                        check_out=datetime.fromisoformat(booking_data.get("check_out")),
                        total_amount=float(booking_data.get("price", 0)),
                        status=booking_data.get("status", "confirmed"),
                        booking_data=json.dumps(booking_data)
                    )
                    db.add(booking)
                    
                    # Транзакція доходу
                    if booking_data.get("price"):
                        transaction = Transaction(
                            user_id=1,
                            apartment_id=booking_data.get("apartment_id"),
                            type=TransactionType.INCOME,
                            amount=float(booking_data.get("price")),
                            description=f"Бронювання {booking_ref}",
                            category="Бронювання"
                        )
                        db.add(transaction)
        
        db.commit()
        return {"status": "success"}
        
    except Exception as e:
        db.rollback()
        return {"status": "error", "error": str(e)}
    finally:
        db.close()
```

---

## ⚙️ Автоматична синхронізація

Синхронізація налаштована на автоматичний запуск кожні 6 годин через Celery Beat.

Щоб змінити частоту, оновіть `app/celery_beat.py`:

```python
celery.conf.beat_schedule = {
    'sync-booking-data': {
        'task': 'sync_booking_data',
        'schedule': crontab(hour='*/6', minute=0),  # Кожні 6 годин
        # Або кожну годину:
        # 'schedule': crontab(minute=0),
    },
}
```

---

## 🔒 Безпека

1. **Ніколи не комітьте API ключі** в Git
2. Використовуйте `.env` файл (він в `.gitignore`)
3. Для production використовуйте секрети в Docker/Kubernetes
4. Обмежте доступ до webhook endpoint (додайте автентифікацію)

---

## ❓ Підтримка

Якщо потрібна допомога з інтеграцією конкретного API, надайте:
- Документацію API
- Приклад запиту/відповіді
- Формат webhook (якщо є)

