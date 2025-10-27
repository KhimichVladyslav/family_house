from sqlmodel import SQLModel, Field, create_engine, Session, select, UniqueConstraint
from datetime import datetime, date
from typing import Optional, List, Literal
from .config import get_settings
settings = get_settings()
engine = create_engine(settings.DATABASE_URL, echo=False)
class Booking(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("source", "external_uid", name="uq_source_external"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    apartment: str
    days: int
    amount_uah: float = 0.0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    note: Optional[str] = None
    source: Optional[str] = None
    external_uid: Optional[str] = None
    checkin: Optional[date] = None
    checkout: Optional[date] = None
    guest_name: Optional[str] = None
    guest_phone: Optional[str] = None
    status: Optional[str] = None
class Income(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    apartment: str
    amount_uah: float
    note: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
class Expense(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    apartment: str
    amount_uah: float
    note: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
def init_db():
    SQLModel.metadata.create_all(engine)
def add_booking(**kwargs) -> Booking:
    with Session(engine) as session:
        b = Booking(**kwargs); session.add(b); session.commit(); session.refresh(b); return b
def upsert_external_booking(rec: dict):
    with Session(engine) as session:
        stmt = select(Booking).where(Booking.source == rec.get("source"), Booking.external_uid == rec.get("external_uid"))
        obj = session.exec(stmt).first()
        if obj is None:
            obj = Booking(**rec); session.add(obj); session.commit(); session.refresh(obj); return obj, True
        for k, v in rec.items(): setattr(obj, k, v)
        session.add(obj); session.commit(); session.refresh(obj); return obj, False
def add_income(apartment: str, amount_uah: float, note: str | None = None) -> Income:
    with Session(engine) as session:
        row = Income(apartment=apartment, amount_uah=amount_uah, note=note); session.add(row); session.commit(); session.refresh(row); return row
def add_expense(apartment: str, amount_uah: float, note: str | None = None) -> Expense:
    with Session(engine) as session:
        row = Expense(apartment=apartment, amount_uah=amount_uah, note=note); session.add(row); session.commit(); session.refresh(row); return row
def get_last_bookings(limit: int = 5) -> list[dict]:
    with Session(engine) as session:
        rows: List[Booking] = session.exec(select(Booking).order_by(Booking.created_at.desc()).limit(limit)).all()
    return [{
        "id": r.id, "apartment": r.apartment,
        "checkin": r.checkin.isoformat() if r.checkin else None,
        "checkout": r.checkout.isoformat() if r.checkout else None,
        "days": r.days, "amount_uah": r.amount_uah,
        "guest": r.guest_name, "status": r.status or "confirmed", "source": r.source or "manual"
    } for r in rows]
def stats_period(period: Literal["week","month"], apartment: str | None = None):
    from datetime import datetime, timedelta
    now = datetime.utcnow()
    since = now - timedelta(days=7) if period == "week" else now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    with Session(engine) as session:
        bq = select(Booking).where((Booking.created_at >= since) & ((Booking.status == None) | (Booking.status != "cancelled")))
        iq = select(Income).where(Income.created_at >= since)
        eq = select(Expense).where(Expense.created_at >= since)
        if apartment:
            bq = bq.where(Booking.apartment == apartment); iq = iq.where(Income.apartment == apartment); eq = eq.where(Expense.apartment == apartment)
        bookings = session.exec(bq).all(); incomes = session.exec(iq).all(); expenses = session.exec(eq).all()
    revenue = sum(b.amount_uah for b in bookings) + sum(i.amount_uah for i in incomes)
    costs = sum(e.amount_uah for e in expenses)
    profit = revenue - costs
    per_apartment = {}
    for b in bookings:
        a = per_apartment.setdefault(b.apartment, {"revenue":0.0,"costs":0.0,"profit":0.0}); a["revenue"] += b.amount_uah
    for i in incomes:
        a = per_apartment.setdefault(i.apartment, {"revenue":0.0,"costs":0.0,"profit":0.0}); a["revenue"] += i.amount_uah
    for e in expenses:
        a = per_apartment.setdefault(e.apartment, {"revenue":0.0,"costs":0.0,"profit":0.0}); a["costs"] += e.amount_uah
    for a in per_apartment.values(): a["profit"] = a["revenue"] - a["costs"]
    return {"since": since.isoformat(), "revenue_uah": revenue, "costs_uah": costs, "profit_uah": profit, "per_apartment": per_apartment}
