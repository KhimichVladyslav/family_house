"""Скрипт для оновлення назв квартир"""
from app.db import SessionLocal
from app.models import Apartment


def update_apartment_names():
    """Оновити назви квартир з 1,2,3,4 на 146,147,148,149"""
    db = SessionLocal()
    try:
        # Оновлюємо назви квартир
        apartments = db.query(Apartment).filter(
            Apartment.name.in_(["Квартира 1", "Квартира 2", "Квартира 3", "Квартира 4"])
        ).all()
        
        name_mapping = {
            "Квартира 1": "Квартира 146",
            "Квартира 2": "Квартира 147",
            "Квартира 3": "Квартира 148",
            "Квартира 4": "Квартира 149",
        }
        
        updated_count = 0
        for apt in apartments:
            if apt.name in name_mapping:
                old_name = apt.name
                apt.name = name_mapping[old_name]
                updated_count += 1
                print(f"✅ Оновлено: {old_name} -> {apt.name}")
        
        if updated_count > 0:
            db.commit()
            print(f"✅ Оновлено {updated_count} квартир")
        else:
            print("ℹ️ Немає квартир для оновлення")
            
    except Exception as e:
        print(f"❌ Помилка при оновленні: {e}")
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    print("🔧 Оновлення назв квартир...")
    update_apartment_names()

