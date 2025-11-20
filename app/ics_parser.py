"""Парсер ICS файлів для бронювань"""
from icalendar import Calendar
from datetime import datetime
import requests
from app.db import SessionLocal
from app.models import Booking, Apartment
from app.config import settings
import json
import logging
import re

logger = logging.getLogger(__name__)


def parse_ics_calendar(url: str, apartment_id: int) -> dict:
    """Парсинг ICS календаря та створення бронювань"""
    db = SessionLocal()
    created = 0
    updated = 0
    
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        
        cal = Calendar.from_ical(response.text)
        
        for component in cal.walk('VEVENT'):
            summary = str(component.get('summary', ''))
            description = str(component.get('description', ''))
            dtstart = component.get('dtstart')
            dtend = component.get('dtend')
            uid = str(component.get('uid', ''))
            
            if not dtstart or not dtend:
                continue
                
            # Обробка дат
            check_in = dtstart.dt
            check_out = dtend.dt
            
            # Якщо це datetime, конвертуємо в date
            if isinstance(check_in, datetime):
                check_in = check_in.date()
            if isinstance(check_out, datetime):
                check_out = check_out.date()
            
            # Створюємо datetime для збереження в БД
            check_in_dt = datetime.combine(check_in, datetime.min.time())
            check_out_dt = datetime.combine(check_out, datetime.min.time())
            
            # Використовуємо UID як reference, якщо немає - генеруємо
            booking_ref = uid or f"ICS_{apartment_id}_{check_in_dt.strftime('%Y%m%d')}"
            
            # Спробуємо витягти суму з опису (якщо вона там є)
            # Booking.com використовує гривні, тому пріоритет на гривнях
            total_amount = None
            # Шукаємо суми в різних форматах, пріоритет на гривнях
            amount_patterns = [
                # Гривні (пріоритет)
                r'([\d,]+\.?\d*)\s*грн',  # 100 грн, 1,000.50 грн
                r'([\d,]+\.?\d*)\s*UAH',  # 100 UAH
                r'([\d,]+\.?\d*)\s*₴',  # 100 ₴
                r'₴\s*([\d,]+\.?\d*)',  # ₴100
                r'UAH\s*([\d,]+\.?\d*)',  # UAH 100
                r'грн[:\s]+([\d,]+\.?\d*)',  # грн: 100
                # Інші валюти
                r'€\s*([\d,]+\.?\d*)',  # €100, €1,000.50
                r'([\d,]+\.?\d*)\s*€',  # 100 €, 1,000.50 €
                r'([\d,]+\.?\d*)\s*EUR',  # 100 EUR
                r'USD\s*([\d,]+\.?\d*)',  # USD 100
                r'([\d,]+\.?\d*)\s*USD',  # 100 USD
                # Загальні патерни
                r'Price[:\s]+([\d,]+\.?\d*)',  # Price: 100
                r'Total[:\s]+([\d,]+\.?\d*)',  # Total: 100
                r'Amount[:\s]+([\d,]+\.?\d*)',  # Amount: 100
                r'Сума[:\s]+([\d,]+\.?\d*)',  # Сума: 100
            ]
            
            # Перевіряємо summary та description на наявність суми
            text_to_search = f"{summary} {description}"
            for pattern in amount_patterns:
                match = re.search(pattern, text_to_search, re.IGNORECASE)
                if match:
                    try:
                        # Видаляємо коми та конвертуємо в float
                        amount_str = match.group(1).replace(',', '').replace(' ', '')
                        total_amount = float(amount_str)
                        logger.info(f"Знайдено суму {total_amount} для бронювання {booking_ref}")
                        break
                    except (ValueError, IndexError):
                        continue
            
            # Перевіряємо чи існує бронювання
            existing = db.query(Booking).filter(
                Booking.booking_reference == booking_ref
            ).first()
            
            if not existing:
                # Створюємо нове бронювання
                booking = Booking(
                    apartment_id=apartment_id,
                    booking_reference=booking_ref,
                    guest_name=summary or "Гість",
                    check_in=check_in_dt,
                    check_out=check_out_dt,
                    total_amount=total_amount,
                    status="confirmed",
                    booking_data=json.dumps({
                        "source": "ics",
                        "summary": summary,
                        "description": description,
                        "url": url
                    })
                )
                db.add(booking)
                created += 1
                
                logger.info(f"Створено бронювання {booking_ref} для квартири {apartment_id}, сума: {total_amount}")
            else:
                existing.guest_name = summary or existing.guest_name
                existing.check_in = check_in_dt
                existing.check_out = check_out_dt
                # Оновлюємо суму тільки якщо вона не була встановлена раніше або знайдена нова
                if total_amount and (not existing.total_amount or existing.total_amount == 0):
                    existing.total_amount = total_amount
                updated += 1
        
        db.commit()
        return {"created": created, "updated": updated, "status": "success"}
        
    except Exception as e:
        db.rollback()
        logger.error(f"Помилка парсингу ICS для квартири {apartment_id}: {e}")
        return {"status": "error", "error": str(e)}
    finally:
        db.close()


def sync_ics_bookings():
    """Синхронізація всіх ICS календарів"""
    results = []
    db = SessionLocal()
    
    try:
        # Перевіряємо налаштування для 4 квартир
        for i in range(1, 5):
            url_key = f"BOOKING_ICS_URL_{i}"
            apt_key = f"BOOKING_ICS_APT_{i}"
            
            # Отримуємо значення з .env через settings
            url = getattr(settings, url_key, None)
            apt_id_str = getattr(settings, apt_key, None)
            
            # Видаляємо лапки якщо вони є
            if url:
                url = str(url).strip().strip("'\"")
            if apt_id_str:
                apt_id_str = str(apt_id_str).strip().strip("'\"")
            
            if url and apt_id_str:
                try:
                    # Спробуємо знайти квартиру за ID або за назвою
                    apartment = None
                    
                    # Спочатку пробуємо як числовий ID
                    apartment = None
                    try:
                        apt_id = int(apt_id_str)
                        apartment = db.query(Apartment).filter(Apartment.id == apt_id).first()
                    except ValueError:
                        pass
                    
                    # Якщо не знайдено за ID, шукаємо за назвою
                    if not apartment:
                        apt_id_str_clean = str(apt_id_str).strip()
                        
                        # Спробуємо знайти за точним співпадінням назви
                        apartment = db.query(Apartment).filter(
                            Apartment.name == apt_id_str_clean
                        ).first()
                        
                        # Якщо не знайдено, спробуємо знайти за номером в назві
                        # Наприклад, "149" знайде "Квартира 149"
                        if not apartment:
                            # Шукаємо квартири, які містять цей номер
                            apartments = db.query(Apartment).filter(
                                Apartment.name.like(f"%{apt_id_str_clean}%")
                            ).all()
                            if apartments:
                                apartment = apartments[0]  # Беремо першу знайдену
                    
                    if not apartment:
                        logger.error(f"Квартиру не знайдено для {apt_key}: {apt_id_str}")
                        results.append({"apartment_id": None, "apartment_name": apt_id_str, "status": "error", "error": f"Квартиру не знайдено: {apt_id_str}"})
                        continue
                    
                    result = parse_ics_calendar(url, apartment.id)
                    result["apartment_id"] = apartment.id
                    result["apartment_name"] = apartment.name
                    results.append(result)
                    
                except Exception as e:
                    logger.error(f"Помилка синхронізації ICS для квартири {i} ({apt_id_str}): {e}")
                    results.append({"apartment_id": None, "apartment_name": apt_id_str, "status": "error", "error": str(e)})
    finally:
        db.close()
    
    return results

