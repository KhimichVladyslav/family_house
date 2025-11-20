"""Celery задачі"""
from datetime import datetime, date
from typing import List, Dict, Any
from app.celery_app import celery
from app.db import SessionLocal
from app.models import Booking, Apartment, Transaction, TransactionType, ApartmentAssignment, User
from app.config import settings
import requests
import json


@celery.task(name="sync_booking_data")
def sync_booking_data():
    """Синхронізація даних з API букінгу"""
    # Спочатку перевіряємо ICS календарі (найпростіший варіант)
    from app.ics_parser import sync_ics_bookings
    
    ics_results = sync_ics_bookings()
    if ics_results:
        return {"status": "success", "source": "ics", "results": ics_results}
    
    # Якщо ICS не налаштовано, використовуємо REST API
    if not settings.BOOKING_API_KEY or not settings.BOOKING_API_URL:
        return {"status": "skipped", "reason": "Booking API not configured"}
    
    db = SessionLocal()
    try:
        # Приклад інтеграції з API букінгу
        # Тут потрібно буде адаптувати під конкретний API
        headers = {
            "Authorization": f"Bearer {settings.BOOKING_API_KEY}",
            "Content-Type": "application/json"
        }
        
        # Отримуємо всі активні квартири
        apartments = db.query(Apartment).filter(Apartment.is_active == True).all()
        
        for apartment in apartments:
            if not apartment.booking_id:
                continue
                
            try:
                # Приклад запиту до API (потрібно адаптувати)
                response = requests.get(
                    f"{settings.BOOKING_API_URL}/bookings",
                    headers=headers,
                    params={"property_id": apartment.booking_id},
                    timeout=30
                )
                
                if response.status_code == 200:
                    bookings_data = response.json()
                    
                    # Обробка отриманих бронювань
                    for booking_data in bookings_data.get("bookings", []):
                        booking_ref = booking_data.get("reference")
                        
                        # Перевіряємо чи існує вже таке бронювання
                        existing = db.query(Booking).filter(
                            Booking.booking_reference == booking_ref
                        ).first()
                        
                        if not existing:
                            # Створюємо нове бронювання
                            booking = Booking(
                                apartment_id=apartment.id,
                                booking_reference=booking_ref,
                                guest_name=booking_data.get("guest_name"),
                                check_in=datetime.fromisoformat(booking_data.get("check_in")),
                                check_out=datetime.fromisoformat(booking_data.get("check_out")),
                                total_amount=booking_data.get("total_amount"),
                                status=booking_data.get("status", "confirmed"),
                                booking_data=json.dumps(booking_data)
                            )
                            db.add(booking)
                            
                            # Створюємо транзакцію доходу
                            if booking_data.get("total_amount"):
                                transaction = Transaction(
                                    user_id=1,  # Системний користувач
                                    apartment_id=apartment.id,
                                    type=TransactionType.INCOME,
                                    amount=booking_data.get("total_amount"),
                                    description=f"Бронювання {booking_ref}",
                                    category="Бронювання"
                                )
                                db.add(transaction)
            except Exception as apt_error:
                # Логуємо помилку для конкретної квартири, але продовжуємо з іншими
                print(f"Помилка синхронізації для квартири {apartment.id}: {apt_error}")
                        
        db.commit()
        return {"status": "success", "synced_apartments": len(apartments)}
        
    except Exception as e:
        db.rollback()
        return {"status": "error", "error": str(e)}
    finally:
        db.close()


@celery.task(name="send_daily_report")
def send_daily_report():
    """Відправка щоденного звіту адміну"""
    from app.bot import send_message_to_admin_sync
    
    db = SessionLocal()
    try:
        from datetime import date, timedelta
        from sqlalchemy import func
        
        today = date.today()
        yesterday = today - timedelta(days=1)
        
        # Підрахунок доходів за вчора
        income = db.query(func.sum(Transaction.amount)).filter(
            Transaction.type == TransactionType.INCOME,
            func.date(Transaction.created_at) == yesterday
        ).scalar() or 0
        
        # Підрахунок витрат за вчора
        expenses = db.query(func.sum(Transaction.amount)).filter(
            Transaction.type == TransactionType.EXPENSE,
            func.date(Transaction.created_at) == yesterday
        ).scalar() or 0
        
        # Підрахунок нових бронювань
        new_bookings = db.query(Booking).filter(
            func.date(Booking.created_at) == yesterday
        ).count()
        
        report = f"""
📊 Щоденний звіт за {yesterday.strftime('%d.%m.%Y')}

💰 Доходи: {income:.2f} грн
💸 Витрати: {expenses:.2f} грн
📈 Прибуток: {income - expenses:.2f} грн
🏠 Нові бронювання: {new_bookings}
"""
        
        send_message_to_admin_sync(report)
        return {"status": "success"}
        
    except Exception as e:
        return {"status": "error", "error": str(e)}
    finally:
        db.close()


@celery.task(name="process_booking_webhook")
def process_booking_webhook(webhook_data: Dict[str, Any]):
    """Обробка webhook від системи букінгу"""
    db = SessionLocal()
    try:
        # Обробка webhook даних
        # Це залежить від формату даних конкретного API букінгу
        booking_ref = webhook_data.get("reference")
        event_type = webhook_data.get("event_type")  # booking_created, booking_cancelled, etc.
        
        if event_type == "booking_created":
            # Створюємо бронювання
            pass
        elif event_type == "booking_cancelled":
            # Оновлюємо статус
            booking = db.query(Booking).filter(
                Booking.booking_reference == booking_ref
            ).first()
            if booking:
                booking.status = "cancelled"
                db.commit()
        
        return {"status": "success"}
        
    except Exception as e:
        db.rollback()
        return {"status": "error", "error": str(e)}
    finally:
        db.close()


@celery.task(name="process_completed_stays")
def process_completed_stays():
    """Обробка завершених проживань та створення доходів"""
    db = SessionLocal()
    try:
        today = date.today()
        processed_count = 0
        
        # Отримуємо всі активні призначення з минулою датою виїзду
        # які ще не мають створеного доходу
        completed_assignments = db.query(ApartmentAssignment).filter(
            ApartmentAssignment.is_active == True,
            ApartmentAssignment.end_date.isnot(None),
            ApartmentAssignment.end_date < datetime.combine(today, datetime.min.time()),
            ApartmentAssignment.total_amount.isnot(None),
            ApartmentAssignment.total_amount > 0,
            ApartmentAssignment.income_created == False
        ).all()
        
        # Отримуємо системного користувача (адміна) для транзакцій
        admin = db.query(User).filter(
            User.telegram_id == settings.TELEGRAM_ADMIN_ID
        ).first()
        
        if not admin:
            return {"status": "error", "error": "Admin user not found"}
        
        for assignment in completed_assignments:
            try:
                # Створюємо транзакцію доходу
                transaction = Transaction(
                    user_id=admin.id,
                    apartment_id=assignment.apartment_id,
                    type=TransactionType.INCOME,
                    amount=assignment.total_amount,
                    description=f"Проживання: {assignment.user.first_name or 'Мешканець'} "
                               f"({assignment.start_date.strftime('%d.%m.%Y') if assignment.start_date else 'N/A'} - "
                               f"{assignment.end_date.strftime('%d.%m.%Y') if assignment.end_date else 'N/A'})"
                )
                db.add(transaction)
                
                # Позначаємо що дохід створено
                assignment.income_created = True
                processed_count += 1
                
            except Exception as e:
                print(f"Помилка обробки призначення {assignment.id}: {e}")
                continue
        
        db.commit()
        return {
            "status": "success",
            "processed": processed_count,
            "message": f"Оброблено {processed_count} завершених проживань"
        }
        
    except Exception as e:
        db.rollback()
        return {"status": "error", "error": str(e)}
    finally:
        db.close()

