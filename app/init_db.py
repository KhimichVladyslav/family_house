"""Скрипт для ініціалізації бази даних та створення початкових даних"""
from app.db import init_db, SessionLocal
from app.models import Apartment, User, UserRole
from app.config import settings


def create_initial_data():
    """Створення початкових даних"""
    db = SessionLocal()
    try:
        # Створюємо адміністраторів з .env якщо їх немає
        from app.bot import get_all_admin_ids
        admin_ids = get_all_admin_ids()
        
        for admin_id in admin_ids:
            admin = db.query(User).filter(
                User.telegram_id == admin_id
            ).first()
            
            if not admin:
                admin = User(
                    telegram_id=admin_id,
                    role=UserRole.ADMIN,
                    is_active=True
                )
                db.add(admin)
                print(f"✅ Створено адміністратора з ID: {admin_id}")
        
        if admin_ids:
            db.commit()
            print(f"✅ Створено {len(admin_ids)} адміністраторів з .env")
        
        # Створюємо 4 квартири якщо їх немає
        apartments_count = db.query(Apartment).count()
        if apartments_count == 0:
            apartments = [
                Apartment(name="Квартира 146", address="", is_active=True),
                Apartment(name="Квартира 147", address="", is_active=True),
                Apartment(name="Квартира 148", address="", is_active=True),
                Apartment(name="Квартира 149", address="", is_active=True),
            ]
            for apt in apartments:
                db.add(apt)
            db.commit()
            print("✅ Створено 4 квартири (146, 147, 148, 149)")
        
        print("✅ Ініціалізація завершена")
        
    except Exception as e:
        print(f"❌ Помилка при ініціалізації: {e}")
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    print("🔧 Ініціалізація бази даних...")
    init_db()
    print("✅ База даних створена")
    create_initial_data()

