"""Моделі бази даних"""
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, ForeignKey, Text, Enum as SQLEnum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from app.db import Base


class UserRole(str, enum.Enum):
    """Ролі користувачів"""
    ADMIN = "admin"
    TENANT = "tenant"  # Мешканець
    GUEST = "guest"  # Гість (не зареєстрований)


class TransactionType(str, enum.Enum):
    """Типи транзакцій"""
    INCOME = "income"  # Дохід
    EXPENSE = "expense"  # Витрата


class User(Base):
    """Користувачі бота"""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(Integer, unique=True, nullable=False, index=True)
    username = Column(String(255), nullable=True)
    first_name = Column(String(255), nullable=True)
    last_name = Column(String(255), nullable=True)
    role = Column(SQLEnum(UserRole), default=UserRole.GUEST, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Зв'язки
    transactions = relationship("Transaction", back_populates="user")
    messages = relationship("Message", back_populates="user")
    apartment_assignments = relationship("ApartmentAssignment", back_populates="user")


class Apartment(Base):
    """Квартири"""
    __tablename__ = "apartments"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)  # Назва квартири (напр. "Квартира 1")
    address = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    booking_id = Column(String(255), nullable=True)  # ID в системі букінгу
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Зв'язки
    transactions = relationship("Transaction", back_populates="apartment")
    assignments = relationship("ApartmentAssignment", back_populates="apartment")
    bookings = relationship("Booking", back_populates="apartment")


class Transaction(Base):
    """Транзакції (доходи та витрати)"""
    __tablename__ = "transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    apartment_id = Column(Integer, ForeignKey("apartments.id"), nullable=True)
    type = Column(SQLEnum(TransactionType), nullable=False)
    amount = Column(Float, nullable=False)
    description = Column(Text, nullable=True)
    category = Column(String(255), nullable=True)  # Категорія витрати/доходу
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Зв'язки
    user = relationship("User", back_populates="transactions")
    apartment = relationship("Apartment", back_populates="transactions")


class ApartmentAssignment(Base):
    """Призначення мешканців до квартир"""
    __tablename__ = "apartment_assignments"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    apartment_id = Column(Integer, ForeignKey("apartments.id"), nullable=False)
    start_date = Column(DateTime, nullable=True)  # Дата заїзду
    end_date = Column(DateTime, nullable=True)  # Дата виїзду
    daily_rate = Column(Float, nullable=True)  # Вартість проживання за день
    total_amount = Column(Float, nullable=True)  # Загальна вартість (розраховується автоматично)
    is_active = Column(Boolean, default=True, nullable=False)
    income_created = Column(Boolean, default=False, nullable=False)  # Чи створено дохід після завершення проживання
    notes = Column(Text, nullable=True)  # Додаткові примітки
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Зв'язки
    user = relationship("User", back_populates="apartment_assignments")
    apartment = relationship("Apartment", back_populates="assignments")


class Message(Base):
    """Повідомлення від мешканців"""
    __tablename__ = "messages"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    text = Column(Text, nullable=False)
    is_from_tenant = Column(Boolean, default=True, nullable=False)  # Чи від мешканця
    is_answered = Column(Boolean, default=False, nullable=False)
    reply_to_message_id = Column(Integer, nullable=True)  # ID повідомлення на яке відповідають
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Зв'язки
    user = relationship("User", back_populates="messages")


class Booking(Base):
    """Бронювання з системи букінгу"""
    __tablename__ = "bookings"
    
    id = Column(Integer, primary_key=True, index=True)
    apartment_id = Column(Integer, ForeignKey("apartments.id"), nullable=False)
    booking_reference = Column(String(255), unique=True, nullable=False)  # Референс з API букінгу
    guest_name = Column(String(255), nullable=True)
    check_in = Column(DateTime, nullable=False)
    check_out = Column(DateTime, nullable=False)
    total_amount = Column(Float, nullable=True)
    status = Column(String(50), nullable=True)  # confirmed, cancelled, etc.
    booking_data = Column(Text, nullable=True)  # JSON з додатковими даними
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Зв'язки
    apartment = relationship("Apartment", back_populates="bookings")

