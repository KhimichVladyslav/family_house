from config import get_settings
from booking.adapters import ics_to_records
from db import upsert_external_booking, add_income, add_expense, stats_period
from sheets import append_row
import requests
from celery_app import celery

settings = get_settings()


def _send_telegram_message(text: str):
    if not settings.REPORT_CHAT_IDS: return 0
    token = settings.TELEGRAM_BOT_TOKEN;
    base = f"https://api.telegram.org/bot{token}/sendMessage";
    sent = 0
    for cid in [c.strip() for c in settings.REPORT_CHAT_IDS.split(',') if c.strip()]:
        try:
            r = requests.post(base, json={"chat_id": int(cid), "text": text, "parse_mode": "Markdown"})
            if r.ok: sent += 1
        except Exception:
            pass
    return sent


@celery.task
def sync_booking_ics():
    urls = []
    for i in range(1, 10):
        u = getattr(settings, f"BOOKING_ICS_URL_{i}", None);
        a = getattr(settings, f"BOOKING_ICS_APT_{i}", None)
        if u and a: urls.append((u, a))
    synced = new = updated = 0
    for url, apt in urls:
        try:
            for rec in ics_to_records(url, apt):
                obj, is_new = upsert_external_booking(rec);
                synced += 1
                if is_new:
                    new += 1
                    try:
                        _send_telegram_message(
                            f"🆕 *Нове бронювання (Booking)*\n• {obj.apartment}: {obj.checkin} → {obj.checkout}, {obj.days} дн., {obj.guest_name or '-'}")
                    except Exception:
                        pass
                else:
                    updated += 1
        except Exception:
            pass
    return {"synced": synced, "new": new, "updated": updated}


@celery.task
def record_income(apartment: str, amount_uah: float, note: str | None = None):
    row = add_income(apartment, amount_uah, note)
    try:
        append_row("Income", [row.created_at.isoformat(timespec="seconds"), apartment, amount_uah, note or ""])
    except Exception:
        pass
    return {"ok": True}


@celery.task
def record_expense(apartment: str, amount_uah: float, note: str | None = None):
    row = add_expense(apartment, amount_uah, note)
    try:
        append_row("Expense", [row.created_at.isoformat(timespec="seconds"), apartment, amount_uah, note or ""])
    except Exception:
        pass
    return {"ok": True}


@celery.task
def report_period(period: str, apartment: str | None = None):
    s = stats_period(period=period, apartment=apartment)
    lines = [f"*Звіт за {period}:*", f"Дохід: *{s['revenue_uah']:.2f} грн*", f"Витрати: *{s['costs_uah']:.2f} грн*",
             f"Прибуток: *{s['profit_uah']:.2f} грн*", "", "*По квартирах:*"]
    for apt, d in s["per_apartment"].items():
        lines.append(f"• *{apt}*: {d['revenue']:.2f} - {d['costs']:.2f} = *{d['profit']:.2f}* грн")
    return {"text": "\n".join(lines)}
