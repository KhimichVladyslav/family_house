"""FastAPI додаток"""
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
from datetime import date, datetime
from pydantic import BaseModel
from app.db import get_db, init_db
from app.models import (
    User, Transaction, TransactionType, Apartment, 
    Booking, Message, ApartmentAssignment
)
from app.config import settings

app = FastAPI(title="Family House API", version="1.0.0")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Pydantic моделі для API
class TransactionCreate(BaseModel):
    apartment_id: Optional[int] = None
    type: TransactionType
    amount: float
    description: Optional[str] = None
    category: Optional[str] = None


class TransactionResponse(BaseModel):
    id: int
    apartment_id: Optional[int]
    type: TransactionType
    amount: float
    description: Optional[str]
    category: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


class ApartmentResponse(BaseModel):
    id: int
    name: str
    address: Optional[str]
    description: Optional[str]
    is_active: bool
    
    class Config:
        from_attributes = True


class BookingResponse(BaseModel):
    id: int
    apartment_id: int
    booking_reference: str
    guest_name: Optional[str]
    check_in: datetime
    check_out: datetime
    total_amount: Optional[float]
    status: Optional[str]
    
    class Config:
        from_attributes = True


class StatisticsResponse(BaseModel):
    total_income: float
    total_expenses: float
    profit: float
    period_start: date
    period_end: date


@app.on_event("startup")
async def startup_event():
    """Ініціалізація при запуску"""
    init_db()


@app.get("/")
async def root():
    """Кореневий endpoint"""
    return {"message": "Family House API", "version": "1.0.0"}


@app.get("/health")
async def health_check():
    """Перевірка здоров'я сервісу"""
    return {"status": "healthy"}


@app.post("/transactions", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    transaction: TransactionCreate,
    db: Session = Depends(get_db)
):
    """Створити транзакцію"""
    db_transaction = Transaction(
        user_id=1,  # Системний користувач для API
        apartment_id=transaction.apartment_id,
        type=transaction.type,
        amount=transaction.amount,
        description=transaction.description,
        category=transaction.category
    )
    db.add(db_transaction)
    db.commit()
    db.refresh(db_transaction)
    return db_transaction


@app.get("/transactions", response_model=List[TransactionResponse])
async def get_transactions(
    apartment_id: Optional[int] = None,
    transaction_type: Optional[TransactionType] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Отримати список транзакцій"""
    query = db.query(Transaction)
    
    if apartment_id:
        query = query.filter(Transaction.apartment_id == apartment_id)
    if transaction_type:
        query = query.filter(Transaction.type == transaction_type)
    if start_date:
        query = query.filter(func.date(Transaction.created_at) >= start_date)
    if end_date:
        query = query.filter(func.date(Transaction.created_at) <= end_date)
    
    transactions = query.order_by(Transaction.created_at.desc()).limit(limit).all()
    return transactions


@app.get("/apartments", response_model=List[ApartmentResponse])
async def get_apartments(
    is_active: Optional[bool] = True,
    db: Session = Depends(get_db)
):
    """Отримати список квартир"""
    query = db.query(Apartment)
    if is_active is not None:
        query = query.filter(Apartment.is_active == is_active)
    return query.all()


@app.get("/apartments/{apartment_id}", response_model=ApartmentResponse)
async def get_apartment(apartment_id: int, db: Session = Depends(get_db)):
    """Отримати квартиру за ID"""
    apartment = db.query(Apartment).filter(Apartment.id == apartment_id).first()
    if not apartment:
        raise HTTPException(status_code=404, detail="Apartment not found")
    return apartment


@app.get("/bookings", response_model=List[BookingResponse])
async def get_bookings(
    apartment_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Отримати список бронювань"""
    query = db.query(Booking)
    
    if apartment_id:
        query = query.filter(Booking.apartment_id == apartment_id)
    if start_date:
        query = query.filter(Booking.check_in >= start_date)
    if end_date:
        query = query.filter(Booking.check_out <= end_date)
    if status:
        query = query.filter(Booking.status == status)
    
    return query.order_by(Booking.check_in).all()


@app.get("/statistics", response_model=StatisticsResponse)
async def get_statistics(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    apartment_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """Отримати статистику"""
    if not start_date:
        start_date = date.today().replace(day=1)  # Початок місяця
    if not end_date:
        end_date = date.today()
    
    query_income = db.query(func.sum(Transaction.amount)).filter(
        Transaction.type == TransactionType.INCOME,
        func.date(Transaction.created_at) >= start_date,
        func.date(Transaction.created_at) <= end_date
    )
    
    query_expenses = db.query(func.sum(Transaction.amount)).filter(
        Transaction.type == TransactionType.EXPENSE,
        func.date(Transaction.created_at) >= start_date,
        func.date(Transaction.created_at) <= end_date
    )
    
    if apartment_id:
        query_income = query_income.filter(Transaction.apartment_id == apartment_id)
        query_expenses = query_expenses.filter(Transaction.apartment_id == apartment_id)
    
    total_income = query_income.scalar() or 0.0
    total_expenses = query_expenses.scalar() or 0.0
    profit = total_income - total_expenses
    
    return StatisticsResponse(
        total_income=total_income,
        total_expenses=total_expenses,
        profit=profit,
        period_start=start_date,
        period_end=end_date
    )


@app.post("/bookings/webhook")
async def booking_webhook(
    webhook_data: dict,
    db: Session = Depends(get_db)
):
    """Webhook для отримання подій від системи букінгу"""
    from app.tasks import process_booking_webhook
    
    # Асинхронна обробка webhook
    process_booking_webhook.delay(webhook_data)
    
    return {"status": "received"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.API_HOST, port=settings.API_PORT)
