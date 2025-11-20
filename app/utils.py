"""Допоміжні функції"""
from datetime import datetime, date
from typing import Optional


def format_date(dt: Optional[datetime]) -> str:
    """Форматування дати для відображення"""
    if not dt:
        return "Не вказано"
    return dt.strftime("%d.%m.%Y %H:%M")


def format_currency(amount: float) -> str:
    """Форматування валюти"""
    return f"{amount:.2f} грн"


def parse_date(date_str: str) -> Optional[date]:
    """Парсинг дати з рядка"""
    try:
        return datetime.strptime(date_str, "%d.%m.%Y").date()
    except ValueError:
        try:
            return datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return None

