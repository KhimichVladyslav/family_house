"""Міграція для додавання полів до apartment_assignments"""
from sqlalchemy import text
from app.db import engine, SessionLocal


def migrate_apartment_assignments():
    """Додати нові поля до таблиці apartment_assignments"""
    db = SessionLocal()
    try:
        # Перевіряємо чи потрібно додати колонки
        daily_rate_exists = db.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='apartment_assignments' 
            AND column_name='daily_rate'
        """)).fetchone()
        
        income_created_exists = db.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='apartment_assignments' 
            AND column_name='income_created'
        """)).fetchone()
        
        if not daily_rate_exists:
            print("🔧 Додаємо нові колонки до apartment_assignments...")
            
            # Додаємо нові колонки
            db.execute(text("""
                ALTER TABLE apartment_assignments 
                ADD COLUMN IF NOT EXISTS daily_rate FLOAT
            """))
            
            db.execute(text("""
                ALTER TABLE apartment_assignments 
                ADD COLUMN IF NOT EXISTS total_amount FLOAT
            """))
            
            db.execute(text("""
                ALTER TABLE apartment_assignments 
                ADD COLUMN IF NOT EXISTS notes TEXT
            """))
            
            db.execute(text("""
                ALTER TABLE apartment_assignments 
                ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            """))
            
            db.commit()
            print("✅ Додано колонки: daily_rate, total_amount, notes, updated_at")
        
        if not income_created_exists:
            print("🔧 Додаємо колонку income_created...")
            db.execute(text("""
                ALTER TABLE apartment_assignments 
                ADD COLUMN IF NOT EXISTS income_created BOOLEAN DEFAULT FALSE
            """))
            db.commit()
            print("✅ Додано колонку: income_created")
        
        if daily_rate_exists and income_created_exists:
            print("✅ Всі колонки вже існують, міграція не потрібна")
            
    except Exception as e:
        print(f"❌ Помилка при міграції: {e}")
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    print("🔧 Запуск міграції apartment_assignments...")
    migrate_apartment_assignments()
