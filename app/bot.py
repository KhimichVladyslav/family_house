"""Телеграм бот"""
import logging
from datetime import datetime, timedelta
from typing import Optional
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    filters,
    ContextTypes
)
from sqlalchemy.orm import Session
from app.config import settings
from app.db import SessionLocal, init_db
from app.models import (
    User, UserRole, Transaction, TransactionType, 
    Apartment, Message, ApartmentAssignment, Booking
)
from app.celery_app import celery
from app.utils import parse_date

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Стани для ConversationHandler
WAITING_FOR_AMOUNT, WAITING_FOR_DESCRIPTION, WAITING_FOR_CATEGORY = range(3)
WAITING_FOR_TENANT_MESSAGE = 10
WAITING_FOR_APARTMENT_SELECTION = 20
WAITING_FOR_USER_SELECTION = 21
WAITING_FOR_CHECK_IN_DATE = 30
WAITING_FOR_CHECK_OUT_DATE = 31
WAITING_FOR_DAILY_RATE = 32
WAITING_FOR_EDIT_CHECK_IN = 40
WAITING_FOR_EDIT_CHECK_OUT = 41
WAITING_FOR_ADMIN_ID = 50


def get_or_create_user(db: Session, telegram_id: int, username: str = None, 
                      first_name: str = None, last_name: str = None) -> User:
    """Отримати або створити користувача"""
    user = db.query(User).filter(User.telegram_id == telegram_id).first()
    if not user:
        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
            role=UserRole.GUEST
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def is_admin(user: User) -> bool:
    """Перевірка чи користувач адмін"""
    # Перевіряємо роль в БД
    if user.role == UserRole.ADMIN:
        return True
    
    # Перевіряємо головного адміна з .env
    if user.telegram_id == settings.TELEGRAM_ADMIN_ID:
        return True
    
    # Перевіряємо додаткових адмінів з .env
    if settings.TELEGRAM_ADMIN_IDS:
        try:
            admin_ids = [int(id_str.strip()) for id_str in settings.TELEGRAM_ADMIN_IDS.split(",") if id_str.strip()]
            if user.telegram_id in admin_ids:
                return True
        except (ValueError, AttributeError):
            pass
    
    return False


def get_all_admin_ids() -> list:
    """Отримати список всіх ID адміністраторів з .env"""
    admin_ids = []
    
    # Головний адмін
    if settings.TELEGRAM_ADMIN_ID:
        admin_ids.append(settings.TELEGRAM_ADMIN_ID)
    
    # Додаткові адміни
    if settings.TELEGRAM_ADMIN_IDS:
        try:
            additional_ids = [int(id_str.strip()) for id_str in settings.TELEGRAM_ADMIN_IDS.split(",") if id_str.strip()]
            admin_ids.extend(additional_ids)
        except (ValueError, AttributeError):
            pass
    
    return admin_ids


def check_date_overlap(db: Session, apartment_id: int, start_date, end_date=None, exclude_assignment_id=None):
    """
    Перевірка чи перетинаються дати з існуючими активними призначеннями
    
    Args:
        db: Сесія бази даних
        apartment_id: ID квартири
        start_date: Дата заїзду (datetime або date)
        end_date: Дата виїзду (datetime або date, опціонально)
        exclude_assignment_id: ID призначення, яке виключаємо з перевірки (для редагування)
    
    Returns:
        tuple: (has_overlap: bool, conflicting_assignment: ApartmentAssignment or None)
    """
    from datetime import datetime, date
    
    # Конвертуємо дати в datetime якщо потрібно
    if isinstance(start_date, date):
        start_dt = datetime.combine(start_date, datetime.min.time())
    else:
        start_dt = start_date
    
    if end_date:
        if isinstance(end_date, date):
            end_dt = datetime.combine(end_date, datetime.min.time())
        else:
            end_dt = end_date
    else:
        end_dt = None
    
    # Отримуємо всі активні призначення для цієї квартири
    query = db.query(ApartmentAssignment).filter(
        ApartmentAssignment.apartment_id == apartment_id,
        ApartmentAssignment.is_active == True
    )
    
    if exclude_assignment_id:
        query = query.filter(ApartmentAssignment.id != exclude_assignment_id)
    
    existing_assignments = query.all()
    
    for assignment in existing_assignments:
        existing_start = assignment.start_date
        existing_end = assignment.end_date
        
        # Якщо у існуючого призначення немає дати виїзду - воно займає квартиру на невизначений термін
        if not existing_end:
            # Будь-яке нове призначення перетинається
            return True, assignment
        
        # Якщо у нового призначення немає дати виїзду - воно займає квартиру на невизначений термін
        if not end_dt:
            # Перетинається з будь-яким існуючим призначенням
            return True, assignment
        
        # Перевіряємо перетин періодів
        # Перетин відбувається якщо:
        # - новий заїзд в межах існуючого періоду
        # - новий виїзд в межах існуючого періоду
        # - новий період повністю містить існуючий період
        if (start_dt <= existing_end and end_dt >= existing_start):
            return True, assignment
    
    return False, None


def send_message_to_admin_sync(text: str):
    """Синхронна версія відправки повідомлення адміну (для Celery)"""
    try:
        import asyncio
        from telegram import Bot
        
        async def _send():
            bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
            await bot.send_message(
                chat_id=settings.TELEGRAM_ADMIN_ID,
                text=text,
                parse_mode='HTML'
            )
        
        # Створюємо новий event loop для синхронного виклику
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        loop.run_until_complete(_send())
    except Exception as e:
        logger.error(f"Помилка відправки повідомлення адміну: {e}")


async def send_message_to_admin(text: str, reply_markup: Optional[InlineKeyboardMarkup] = None):
    """Відправити повідомлення адміну (асинхронна версія)"""
    try:
        from telegram import Bot
        bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
        await bot.send_message(
            chat_id=settings.TELEGRAM_ADMIN_ID,
            text=text,
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    except Exception as e:
        logger.error(f"Помилка відправки повідомлення адміну: {e}")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обробник команди /start"""
    db = SessionLocal()
    try:
        user = get_or_create_user(
            db,
            update.effective_user.id,
            update.effective_user.username,
            update.effective_user.first_name,
            update.effective_user.last_name
        )
        
        # Перевіряємо чи є параметр квартири в команді (для QR-кодів)
        args = context.args
        if args and len(args) > 0:
            param = args[0]
            if param.startswith("apt_"):
                # Формат: /start apt_146
                try:
                    apartment_id = int(param.split("_")[1])
                    await handle_qr_code_assignment(update, context, user, apartment_id, db)
                    return
                except (ValueError, IndexError):
                    logger.warning(f"Невірний формат параметра квартири: {param}")
        
        welcome_text = f"""
👋 Вітаю, {update.effective_user.first_name}!

Я бот для управління орендним житлом.

📊 Можливості:
• Ведення доходів та витрат
• Зв'язок з адміністратором
• Перегляд статистики
• Управління квартирами

Використовуйте меню для навігації.
"""
        
        keyboard = get_main_keyboard(user)
        await update.message.reply_text(welcome_text, reply_markup=keyboard)
        
    except Exception as e:
        logger.error(f"Помилка в start: {e}")
        await update.message.reply_text("Виникла помилка. Спробуйте пізніше.")
    finally:
        db.close()


async def handle_qr_code_assignment(update: Update, context: ContextTypes.DEFAULT_TYPE, user: User, apartment_id: int, db: Session):
    """Обробка автоматичного призначення через QR-код"""
    try:
        apartment = db.query(Apartment).filter(
            Apartment.id == apartment_id,
            Apartment.is_active == True
        ).first()
        
        if not apartment:
            await update.message.reply_text(
                "❌ Квартира не знайдена або неактивна.\n\n"
                "Зверніться до адміністратора для отримання допомоги."
            )
            return
        
        # Перевіряємо чи вже є активне призначення для цього користувача
        existing_assignment = db.query(ApartmentAssignment).filter(
            ApartmentAssignment.user_id == user.id,
            ApartmentAssignment.is_active == True
        ).first()
        
        if existing_assignment:
            if existing_assignment.apartment_id == apartment_id:
                await update.message.reply_text(
                    f"✅ Ви вже призначені до цієї квартири!\n\n"
                    f"🏠 {apartment.name}\n\n"
                    f"Використовуйте меню для навігації."
                )
            else:
                await update.message.reply_text(
                    f"⚠️ У вас вже є активне призначення до іншої квартири.\n\n"
                    f"Зверніться до адміністратора для зміни призначення."
                )
            keyboard = get_main_keyboard(user)
            await update.message.reply_text("📋 Меню:", reply_markup=keyboard)
            return
        
        # Перевіряємо чи немає перетину дат з існуючими призначеннями
        from datetime import datetime
        current_date = datetime.now()
        has_overlap, conflicting = check_date_overlap(db, apartment_id, current_date, None)
        
        if has_overlap:
            conflicting_user = conflicting.user
            conflicting_info = f"{conflicting_user.first_name or ''} {conflicting_user.last_name or ''}".strip()
            if conflicting_user.username:
                conflicting_info += f" (@{conflicting_user.username})"
            
            await update.message.reply_text(
                f"❌ Квартира вже зайнята!\n\n"
                f"🏠 {apartment.name}\n\n"
                f"У квартирі вже є активне призначення:\n"
                f"👤 {conflicting_info}\n"
                f"📅 Заїзд: {conflicting.start_date.strftime('%d.%m.%Y') if conflicting.start_date else 'не вказано'}\n"
                f"📅 Виїзд: {conflicting.end_date.strftime('%d.%m.%Y') if conflicting.end_date else 'не вказано'}\n\n"
                f"Зверніться до адміністратора для отримання допомоги."
            )
            keyboard = get_main_keyboard(user)
            await update.message.reply_text("📋 Меню:", reply_markup=keyboard)
            return
        
        # Створюємо нове призначення з поточною датою заїзду
        assignment = ApartmentAssignment(
            user_id=user.id,
            apartment_id=apartment_id,
            start_date=current_date,
            is_active=True
        )
        db.add(assignment)
        db.commit()
        
        # Повідомляємо користувача
        await update.message.reply_text(
            f"✅ Ви успішно зареєстровані!\n\n"
            f"🏠 Квартира: {apartment.name}\n"
            f"📅 Дата заїзду: {assignment.start_date.strftime('%d.%m.%Y %H:%M')}\n\n"
            f"Адміністратор додасть дату виїзду та вартість проживання.\n\n"
            f"Ласкаво просимо! 🎉"
        )
        
        # Повідомляємо адміна
        admin_text = (
            f"🔔 Новий мешканець зареєстрований через QR-код!\n\n"
            f"👤 {user.first_name or ''} {user.last_name or ''}".strip()
        )
        if user.username:
            admin_text += f" (@{user.username})"
        admin_text += (
            f"\n🏠 Квартира: {apartment.name}\n"
            f"📅 Дата заїзду: {assignment.start_date.strftime('%d.%m.%Y %H:%M')}\n\n"
            f"Не забудьте додати дату виїзду та вартість проживання!"
        )
        
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "✏️ Редагувати призначення",
                callback_data=f"edit_assignment_{assignment.id}"
            )
        ]])
        
        await send_message_to_admin(admin_text, keyboard)
        
        # Показуємо меню користувачу
        keyboard_user = get_main_keyboard(user)
        await update.message.reply_text("📋 Меню:", reply_markup=keyboard_user)
        
    except Exception as e:
        logger.error(f"Помилка в handle_qr_code_assignment: {e}")
        await update.message.reply_text("❌ Виникла помилка при реєстрації. Зверніться до адміністратора.")
        db.rollback()


def get_main_keyboard(user: User) -> ReplyKeyboardMarkup:
    """Отримати головну клавіатуру"""
    if is_admin(user):
        keyboard = [
            [KeyboardButton("💰 Додати дохід"), KeyboardButton("💸 Додати витрату")],
            [KeyboardButton("📊 Статистика"), KeyboardButton("🏠 Квартири")],
            [KeyboardButton("📨 Повідомлення"), KeyboardButton("📋 Бронювання")],
            [KeyboardButton("👥 Мешканці"), KeyboardButton("⚙️ Налаштування")]
        ]
    else:
        keyboard = [
            [KeyboardButton("💬 Написати адміну"), KeyboardButton("🏠 Моє помешкання")],
            [KeyboardButton("💬 Історія переписки")]
        ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


async def handle_income(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обробник додавання доходу"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        if not is_admin(user):
            await update.message.reply_text("❌ У вас немає доступу до цієї функції.")
            return
        
        apartments = db.query(Apartment).filter(Apartment.is_active == True).all()
        if not apartments:
            await update.message.reply_text("❌ Немає активних квартир. Спочатку додайте квартири.")
            return
        
        keyboard = []
        for apt in apartments:
            keyboard.append([InlineKeyboardButton(
                apt.name,
                callback_data=f"income_apt_{apt.id}"
            )])
        keyboard.append([InlineKeyboardButton("❌ Скасувати", callback_data="cancel")])
        
        await update.message.reply_text(
            "💰 Оберіть квартиру для доходу:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
    except Exception as e:
        logger.error(f"Помилка в handle_income: {e}")
    finally:
        db.close()


async def handle_expense(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обробник додавання витрати"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        if not is_admin(user):
            await update.message.reply_text("❌ У вас немає доступу до цієї функції.")
            return
        
        apartments = db.query(Apartment).filter(Apartment.is_active == True).all()
        
        keyboard = []
        for apt in apartments:
            keyboard.append([InlineKeyboardButton(
                apt.name,
                callback_data=f"expense_apt_{apt.id}"
            )])
        keyboard.append([InlineKeyboardButton("Загальна витрата", callback_data="expense_apt_0")])
        keyboard.append([InlineKeyboardButton("❌ Скасувати", callback_data="cancel")])
        
        await update.message.reply_text(
            "💸 Оберіть квартиру для витрати (або загальну):",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
    except Exception as e:
        logger.error(f"Помилка в handle_expense: {e}")
    finally:
        db.close()


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обробник натискань на кнопки"""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data == "cancel":
        await query.edit_message_text("❌ Скасовано")
        return
    
    db = SessionLocal()
    try:
        if data.startswith("income_apt_"):
            apartment_id = int(data.split("_")[-1])
            context.user_data["transaction_type"] = "income"
            context.user_data["apartment_id"] = apartment_id if apartment_id > 0 else None
            
            # Додаємо кнопку скасування
            from telegram import ReplyKeyboardMarkup, KeyboardButton
            cancel_keyboard = ReplyKeyboardMarkup(
                [[KeyboardButton("❌ Скасувати")]],
                resize_keyboard=True,
                one_time_keyboard=True
            )
            await query.edit_message_text("💰 Введіть суму доходу:")
            await query.message.reply_text(
                "💡 Ви можете скасувати операцію, натиснувши кнопку 'Скасувати' або команду /cancel",
                reply_markup=cancel_keyboard
            )
            return WAITING_FOR_AMOUNT
            
        elif data.startswith("expense_apt_"):
            apartment_id = int(data.split("_")[-1])
            context.user_data["transaction_type"] = "expense"
            context.user_data["apartment_id"] = apartment_id if apartment_id > 0 else None
            
            # Додаємо кнопку скасування
            from telegram import ReplyKeyboardMarkup, KeyboardButton
            cancel_keyboard = ReplyKeyboardMarkup(
                [[KeyboardButton("❌ Скасувати")]],
                resize_keyboard=True,
                one_time_keyboard=True
            )
            await query.edit_message_text("💸 Введіть суму витрати:")
            await query.message.reply_text(
                "💡 Ви можете скасувати операцію, натиснувши кнопку 'Скасувати' або команду /cancel",
                reply_markup=cancel_keyboard
            )
            return WAITING_FOR_AMOUNT
            
        elif data.startswith("reply_msg_"):
            message_id = int(data.split("_")[-1])
            context.user_data["reply_to_message_id"] = message_id
            
            # Отримуємо інформацію про користувача
            original_message = db.query(Message).filter(Message.id == message_id).first()
            if original_message:
                user_info = f"{original_message.user.first_name or ''} {original_message.user.last_name or ''}".strip()
                if original_message.user.username:
                    user_info += f" (@{original_message.user.username})"
                elif not user_info:
                    user_info = f"ID: {original_message.user.telegram_id}"
                
                await query.edit_message_text(
                    f"✍️ Введіть відповідь для {user_info}:\n\n"
                    f"💬 Останнє повідомлення: {original_message.text[:100]}{'...' if len(original_message.text) > 100 else ''}"
                )
            else:
                await query.edit_message_text("✍️ Введіть відповідь:")
            return WAITING_FOR_TENANT_MESSAGE
            
        elif data.startswith("history_user_"):
            user_id = int(data.split("_")[-1])
            await show_message_history(update, context, user_id)
            return ConversationHandler.END
            
        elif data.startswith("assign_apt_user_"):
            user_id = int(data.split("_")[-1])
            await assign_apartment_to_user(update, context, user_id)
            return WAITING_FOR_APARTMENT_SELECTION
            
        elif data.startswith("assign_apt_") and "_to_" in data:
            # Формат: assign_apt_1_to_5
            parts = data.split("_")
            apartment_id = int(parts[2])
            user_id = int(parts[4])
            context.user_data["assignment_apartment_id"] = apartment_id
            context.user_data["assignment_user_id"] = user_id
            await query.edit_message_text("📅 Введіть дату заїзду (формат: ДД.ММ.РРРР):")
            return WAITING_FOR_CHECK_IN_DATE
            
        elif data == "back_to_messages":
            # Повертаємось до списку повідомлень
            await query.answer()
            await query.edit_message_text("📨 Завантаження повідомлень...")
            # Викликаємо функцію показу повідомлень через нове повідомлення
            try:
                await query.message.reply_text("📨 Повідомлення:")
                # Використовуємо context для виклику show_messages
                # Створюємо тимчасовий update з повідомленням
                class FakeUpdate:
                    def __init__(self, msg):
                        self.message = msg
                        self.effective_user = msg.from_user
                        self.update_id = 0
                
                fake_update = FakeUpdate(query.message)
                await show_messages(fake_update, context)
            except Exception as e:
                logger.error(f"Помилка повернення до повідомлень: {e}")
                await query.edit_message_text("❌ Помилка. Натисніть '📨 Повідомлення' в меню.")
            return ConversationHandler.END
            
        elif data.startswith("edit_assignment_"):
            assignment_id = int(data.split("_")[-1])
            await edit_assignment(update, context, assignment_id)
            return ConversationHandler.END
            
        elif data.startswith("edit_checkin_"):
            assignment_id = int(data.split("_")[-1])
            context.user_data["edit_assignment_id"] = assignment_id
            
            # Додаємо кнопку скасування
            from telegram import ReplyKeyboardMarkup, KeyboardButton
            cancel_keyboard = ReplyKeyboardMarkup(
                [[KeyboardButton("❌ Скасувати")]],
                resize_keyboard=True,
                one_time_keyboard=True
            )
            
            await query.edit_message_text("📅 Введіть нову дату заїзду (формат: ДД.ММ.РРРР):")
            await query.message.reply_text(
                "💡 Ви можете скасувати операцію, натиснувши кнопку 'Скасувати' або команду /cancel",
                reply_markup=cancel_keyboard
            )
            return WAITING_FOR_EDIT_CHECK_IN
            
        elif data.startswith("edit_checkout_"):
            assignment_id = int(data.split("_")[-1])
            context.user_data["edit_assignment_id"] = assignment_id
            
            # Додаємо кнопку скасування
            from telegram import ReplyKeyboardMarkup, KeyboardButton
            cancel_keyboard = ReplyKeyboardMarkup(
                [[KeyboardButton("❌ Скасувати")]],
                resize_keyboard=True,
                one_time_keyboard=True
            )
            
            await query.edit_message_text("📅 Введіть нову дату виїзду (формат: ДД.ММ.РРРР):")
            await query.message.reply_text(
                "💡 Ви можете скасувати операцію, натиснувши кнопку 'Скасувати' або команду /cancel",
                reply_markup=cancel_keyboard
            )
            return WAITING_FOR_EDIT_CHECK_OUT
            
        elif data.startswith("delete_assignment_"):
            assignment_id = int(data.split("_")[-1])
            await confirm_delete_assignment(update, context, assignment_id)
            return ConversationHandler.END
            
        elif data.startswith("delete_user_"):
            user_id = int(data.split("_")[-1])
            await confirm_delete_user(update, context, user_id)
            return ConversationHandler.END
            
        elif data.startswith("confirm_delete_user_"):
            # Це має бути ПЕРЕД confirm_delete_, бо інакше confirm_delete_ перехопить цей callback
            try:
                user_id = int(data.split("_")[-1])
                logger.info(f"Підтвердження видалення користувача з ID: {user_id}")
                await delete_user(update, context, user_id)
            except Exception as e:
                logger.error(f"Помилка при підтвердженні видалення користувача: {e}")
                await query.answer("❌ Помилка при видаленні")
            return ConversationHandler.END
            
        elif data.startswith("confirm_delete_"):
            # Обробка для видалення призначення квартири
            assignment_id = int(data.split("_")[-1])
            await delete_assignment(update, context, assignment_id)
            return ConversationHandler.END
            
        elif data == "show_qr_codes":
            await show_qr_codes(update, context)
            return ConversationHandler.END
            
        elif data == "clear_statistics_confirm":
            await confirm_clear_statistics(update, context)
            return ConversationHandler.END
            
        elif data == "clear_statistics":
            await clear_statistics(update, context)
            return ConversationHandler.END
            
        elif data == "show_admins":
            await show_admins(update, context)
            return ConversationHandler.END
            
        elif data.startswith("remove_admin_"):
            admin_id = int(data.split("_")[-1])
            await remove_admin(update, context, admin_id)
            return ConversationHandler.END
            
        elif data == "stats_month":
            await show_month_statistics(update, context)
            return ConversationHandler.END
            
        elif data == "stats_year":
            await show_year_statistics(update, context)
            return ConversationHandler.END
            
        elif data == "stats_by_months":
            await show_by_months_statistics(update, context)
            return ConversationHandler.END
            
    except Exception as e:
        logger.error(f"Помилка в button_callback: {e}")
        await query.edit_message_text("❌ Виникла помилка")
    finally:
        db.close()
    
    return ConversationHandler.END


async def receive_check_in_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отримання дати заїзду"""
    try:
        date_str = update.message.text.strip()
        
        # Перевірка на скасування
        text_lower = date_str.lower().replace("❌", "").replace("🚫", "").strip()
        if text_lower in ["скасувати", "відмінити", "назад", "/cancel", "cancel"] or date_str == "❌ Скасувати":
            return await cancel_transaction(update, context)
        
        check_in = parse_date(date_str)
        
        if not check_in:
            await update.message.reply_text("❌ Неправильний формат дати. Введіть дату у форматі ДД.ММ.РРРР (наприклад: 01.12.2025):")
            return WAITING_FOR_CHECK_IN_DATE
        
        context.user_data["check_in_date"] = check_in
        
        # Додаємо кнопку скасування
        from telegram import ReplyKeyboardMarkup, KeyboardButton
        cancel_keyboard = ReplyKeyboardMarkup(
            [[KeyboardButton("❌ Скасувати")]],
            resize_keyboard=True,
            one_time_keyboard=True
        )
        
        await update.message.reply_text(
            "📅 Введіть дату виїзду (формат: ДД.ММ.РРРР):",
            reply_markup=cancel_keyboard
        )
        return WAITING_FOR_CHECK_OUT_DATE
        
    except Exception as e:
        logger.error(f"Помилка в receive_check_in_date: {e}")
        await update.message.reply_text("❌ Помилка. Спробуйте ще раз:")
        return WAITING_FOR_CHECK_IN_DATE


async def receive_check_out_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отримання дати виїзду"""
    try:
        date_str = update.message.text.strip()
        
        # Перевірка на скасування
        text_lower = date_str.lower().replace("❌", "").replace("🚫", "").strip()
        if text_lower in ["скасувати", "відмінити", "назад", "/cancel", "cancel"] or date_str == "❌ Скасувати":
            return await cancel_transaction(update, context)
        
        check_out = parse_date(date_str)
        
        if not check_out:
            await update.message.reply_text("❌ Неправильний формат дати. Введіть дату у форматі ДД.ММ.РРРР:")
            return WAITING_FOR_CHECK_OUT_DATE
        
        check_in = context.user_data.get("check_in_date")
        if check_in and check_out <= check_in:
            await update.message.reply_text("❌ Дата виїзду повинна бути пізніше за дату заїзду. Введіть ще раз:")
            return WAITING_FOR_CHECK_OUT_DATE
        
        context.user_data["check_out_date"] = check_out
        
        # Додаємо кнопку скасування
        from telegram import ReplyKeyboardMarkup, KeyboardButton
        cancel_keyboard = ReplyKeyboardMarkup(
            [[KeyboardButton("❌ Скасувати")]],
            resize_keyboard=True,
            one_time_keyboard=True
        )
        
        await update.message.reply_text(
            "💰 Введіть вартість проживання за день (грн):",
            reply_markup=cancel_keyboard
        )
        return WAITING_FOR_DAILY_RATE
        
    except Exception as e:
        logger.error(f"Помилка в receive_check_out_date: {e}")
        await update.message.reply_text("❌ Помилка. Спробуйте ще раз:")
        return WAITING_FOR_CHECK_OUT_DATE


async def receive_daily_rate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отримання вартості за день та завершення призначення"""
    try:
        text = update.message.text.strip()
        
        # Перевірка на скасування
        text_lower = text.lower().replace("❌", "").replace("🚫", "").strip()
        if text_lower in ["скасувати", "відмінити", "назад", "/cancel", "cancel"] or text == "❌ Скасувати":
            return await cancel_transaction(update, context)
        
        daily_rate = float(text.replace(",", "."))
        
        if daily_rate <= 0:
            await update.message.reply_text("❌ Вартість повинна бути більше 0. Введіть ще раз:")
            return WAITING_FOR_DAILY_RATE
        
        context.user_data["daily_rate"] = daily_rate
        
        # Розраховуємо загальну вартість
        check_in = context.user_data.get("check_in_date")
        check_out = context.user_data.get("check_out_date")
        
        if check_in and check_out:
            days = (check_out - check_in).days
            total_amount = daily_rate * days
            context.user_data["total_amount"] = total_amount
            context.user_data["days"] = days
        
        # Створюємо призначення
        db = SessionLocal()
        try:
            admin = get_or_create_user(db, update.effective_user.id)
            if not is_admin(admin):
                await update.message.reply_text("❌ У вас немає доступу")
                return ConversationHandler.END
            
            apartment_id = context.user_data.get("assignment_apartment_id")
            user_id = context.user_data.get("assignment_user_id")
            
            apartment = db.query(Apartment).filter(Apartment.id == apartment_id).first()
            tenant = db.query(User).filter(User.id == user_id).first()
            
            if not apartment or not tenant:
                await update.message.reply_text("❌ Помилка: не знайдено")
                return ConversationHandler.END
            
            # Перевіряємо чи немає перетину дат з існуючими призначеннями
            check_in_dt = datetime.combine(check_in, datetime.min.time())
            check_out_dt = datetime.combine(check_out, datetime.min.time())
            
            has_overlap, conflicting = check_date_overlap(db, apartment_id, check_in_dt, check_out_dt)
            
            if has_overlap:
                conflicting_user = conflicting.user
                conflicting_info = f"{conflicting_user.first_name or ''} {conflicting_user.last_name or ''}".strip()
                if conflicting_user.username:
                    conflicting_info += f" (@{conflicting_user.username})"
                
                await update.message.reply_text(
                    f"❌ Квартира вже зайнята на ці дати!\n\n"
                    f"🏠 {apartment.name}\n"
                    f"📅 Запитаний період: {check_in.strftime('%d.%m.%Y')} - {check_out.strftime('%d.%m.%Y')}\n\n"
                    f"У квартирі вже є активне призначення:\n"
                    f"👤 {conflicting_info}\n"
                    f"📅 Заїзд: {conflicting.start_date.strftime('%d.%m.%Y') if conflicting.start_date else 'не вказано'}\n"
                    f"📅 Виїзд: {conflicting.end_date.strftime('%d.%m.%Y') if conflicting.end_date else 'не вказано'}\n\n"
                    f"Оберіть інші дати або іншу квартиру."
                )
                return ConversationHandler.END
            
            # Деактивуємо попередні призначення користувача
            old_assignments = db.query(ApartmentAssignment).filter(
                ApartmentAssignment.user_id == user_id,
                ApartmentAssignment.is_active == True
            ).all()
            
            for old_assignment in old_assignments:
                old_assignment.is_active = False
            
            # Створюємо нове призначення
            assignment = ApartmentAssignment(
                user_id=user_id,
                apartment_id=apartment_id,
                is_active=True,
                start_date=check_in_dt,
                end_date=check_out_dt,
                daily_rate=daily_rate,
                total_amount=total_amount
            )
            db.add(assignment)
            db.commit()
            
            user_info = f"{tenant.first_name or ''} {tenant.last_name or ''}".strip()
            if tenant.username:
                user_info += f" (@{tenant.username})"
            
            await update.message.reply_text(
                f"✅ Квартиру {apartment.name} успішно призначено {user_info}!\n\n"
                f"📅 Заїзд: {check_in.strftime('%d.%m.%Y')}\n"
                f"📅 Виїзд: {check_out.strftime('%d.%m.%Y')}\n"
                f"💰 Вартість за день: {daily_rate:.2f} грн\n"
                f"📊 Кількість днів: {days}\n"
                f"💵 Загальна вартість: {total_amount:.2f} грн"
            )
            
            # Повідомляємо мешканця
            try:
                from telegram import Bot
                bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
                await bot.send_message(
                    chat_id=tenant.telegram_id,
                    text=f"🏠 Вам призначено квартиру: {apartment.name}\n\n"
                         f"📅 Заїзд: {check_in.strftime('%d.%m.%Y')}\n"
                         f"📅 Виїзд: {check_out.strftime('%d.%m.%Y')}\n"
                         f"💰 Вартість за день: {daily_rate:.2f} грн\n"
                         f"📊 Кількість днів: {days}\n"
                         f"💵 Загальна вартість: {total_amount:.2f} грн"
                )
            except Exception as e:
                logger.error(f"Помилка відправки повідомлення мешканцю: {e}")
            
            # Очищаємо дані
            context.user_data.clear()
            
            # Повертаємо головне меню
            keyboard = get_main_keyboard(admin)
            await update.message.reply_text("📋 Меню:", reply_markup=keyboard)
            
        except Exception as e:
            logger.error(f"Помилка в receive_daily_rate: {e}")
            db.rollback()
            await update.message.reply_text("❌ Помилка при збереженні")
        finally:
            db.close()
        
        return ConversationHandler.END
        
    except ValueError:
        await update.message.reply_text("❌ Неправильний формат суми. Введіть число:")
        return WAITING_FOR_DAILY_RATE


async def cancel_transaction(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Скасувати введення транзакції"""
    context.user_data.clear()
    
    # Повертаємо нормальну клавіатуру
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        keyboard = get_main_keyboard(user)
        await update.message.reply_text(
            "❌ Операцію скасовано.",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Помилка в cancel_transaction: {e}")
        await update.message.reply_text("❌ Операцію скасовано.")
    finally:
        db.close()
    
    return ConversationHandler.END


async def receive_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отримання суми транзакції"""
    text = update.message.text.strip()
    
    # Перевірка на команди скасування (з урахуванням емодзі)
    text_lower = text.lower().replace("❌", "").replace("🚫", "").strip()
    if text_lower in ["скасувати", "відмінити", "назад", "/cancel", "cancel"] or text == "❌ Скасувати":
        return await cancel_transaction(update, context)
    
    try:
        amount = float(text.replace(",", "."))
        context.user_data["amount"] = amount
        
        transaction_type = context.user_data.get("transaction_type")
        text_emoji = "💰" if transaction_type == "income" else "💸"
        
        # Додаємо кнопку скасування
        from telegram import ReplyKeyboardMarkup, KeyboardButton
        cancel_keyboard = ReplyKeyboardMarkup(
            [[KeyboardButton("❌ Скасувати")]],
            resize_keyboard=True,
            one_time_keyboard=True
        )
        
        await update.message.reply_text(
            f"{text_emoji} Введіть опис:",
            reply_markup=cancel_keyboard
        )
        
        return WAITING_FOR_DESCRIPTION
    except ValueError:
        await update.message.reply_text(
            "❌ Неправильний формат суми. Введіть число або натисніть 'Скасувати':"
        )
        return WAITING_FOR_AMOUNT


async def receive_description(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отримання опису транзакції"""
    text = update.message.text.strip()
    
    # Перевірка на команди скасування (з урахуванням емодзі)
    text_lower = text.lower().replace("❌", "").replace("🚫", "").strip()
    if text_lower in ["скасувати", "відмінити", "назад", "/cancel", "cancel"] or text == "❌ Скасувати":
        return await cancel_transaction(update, context)
    
    context.user_data["description"] = text
    
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        
        transaction = Transaction(
            user_id=user.id,
            apartment_id=context.user_data.get("apartment_id"),
            type=TransactionType.INCOME if context.user_data.get("transaction_type") == "income" else TransactionType.EXPENSE,
            amount=context.user_data["amount"],
            description=context.user_data["description"]
        )
        db.add(transaction)
        db.commit()
        
        transaction_type = "дохід" if context.user_data.get("transaction_type") == "income" else "витрату"
        apartment_text = ""
        if context.user_data.get("apartment_id"):
            apartment = db.query(Apartment).filter(Apartment.id == context.user_data["apartment_id"]).first()
            apartment_text = f" для {apartment.name}" if apartment else ""
        
        # Повертаємо нормальну клавіатуру
        keyboard = get_main_keyboard(user)
        
        # Формуємо повідомлення: для доходів без опису, для витрат з описом
        if context.user_data.get("transaction_type") == "income":
            message_text = (
                f"✅ {transaction_type.capitalize()}{apartment_text} успішно додано!\n\n"
                f"Сума: {context.user_data['amount']:.2f} грн"
            )
        else:
            message_text = (
                f"✅ {transaction_type.capitalize()}{apartment_text} успішно додано!\n\n"
                f"Сума: {context.user_data['amount']:.2f} грн\n"
                f"Опис: {context.user_data['description']}"
            )
        
        await update.message.reply_text(
            message_text,
            reply_markup=keyboard
        )
        
        # Очищаємо дані
        context.user_data.clear()
        
    except Exception as e:
        logger.error(f"Помилка в receive_description: {e}")
        await update.message.reply_text("❌ Виникла помилка при збереженні")
        db.rollback()
    finally:
        db.close()
    
    return ConversationHandler.END


async def show_statistics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати меню вибору статистики"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        
        if is_admin(user):
            # Показуємо меню вибору періоду для адміна
            keyboard = [
                [InlineKeyboardButton("📅 Цей місяць", callback_data="stats_month")],
                [InlineKeyboardButton("📆 Цей рік", callback_data="stats_year")],
                [InlineKeyboardButton("📊 По місяцях", callback_data="stats_by_months")],
                [InlineKeyboardButton("❌ Скасувати", callback_data="cancel")]
            ]
            
            await update.message.reply_text(
                "📊 Оберіть період для статистики:",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        else:
            # Статистика для мешканця (без змін)
            assignment = db.query(ApartmentAssignment).filter(
                ApartmentAssignment.user_id == user.id,
                ApartmentAssignment.is_active == True
            ).first()
            
            if assignment:
                stats_text = f"🏠 Ваша квартира: {assignment.apartment.name}\n"
            else:
                stats_text = "❌ Вам не призначено квартиру.\n"
            
            await update.message.reply_text(stats_text)
        
    except Exception as e:
        logger.error(f"Помилка в show_statistics: {e}")
        await update.message.reply_text("❌ Виникла помилка при отриманні статистики")
    finally:
        db.close()


async def show_month_statistics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати статистику за поточний місяць"""
    db = SessionLocal()
    try:
        from sqlalchemy import func
        from datetime import date
        
        user = get_or_create_user(db, update.effective_user.id)
        if not is_admin(user):
            await update.callback_query.answer("❌ У вас немає доступу")
            return ConversationHandler.END
        
        today = date.today()
        month_start = today.replace(day=1)
        
        # Загальна статистика
        total_income = db.query(func.sum(Transaction.amount)).filter(
            Transaction.type == TransactionType.INCOME,
            func.date(Transaction.created_at) >= month_start
        ).scalar() or 0
        
        total_expenses = db.query(func.sum(Transaction.amount)).filter(
            Transaction.type == TransactionType.EXPENSE,
            func.date(Transaction.created_at) >= month_start
        ).scalar() or 0
        
        profit = total_income - total_expenses
        
        # Формуємо назву місяця українською
        month_names = {
            1: "січень", 2: "лютий", 3: "березень", 4: "квітень",
            5: "травень", 6: "червень", 7: "липень", 8: "серпень",
            9: "вересень", 10: "жовтень", 11: "листопад", 12: "грудень"
        }
        month_name = month_names.get(month_start.month, month_start.strftime('%B'))
        
        stats_text = f"📊 Статистика за {month_name} {month_start.year}:\n\n"
        stats_text += f"💰 Доходи: {total_income:.2f} грн\n"
        stats_text += f"💸 Витрати: {total_expenses:.2f} грн\n"
        stats_text += f"📈 Прибуток: {profit:.2f} грн\n"
        
        # Статистика по квартирах
        apartments = db.query(Apartment).filter(Apartment.is_active == True).all()
        for apt in apartments:
            apt_income = db.query(func.sum(Transaction.amount)).filter(
                Transaction.apartment_id == apt.id,
                Transaction.type == TransactionType.INCOME,
                func.date(Transaction.created_at) >= month_start
            ).scalar() or 0
            
            apt_expenses = db.query(func.sum(Transaction.amount)).filter(
                Transaction.apartment_id == apt.id,
                Transaction.type == TransactionType.EXPENSE,
                func.date(Transaction.created_at) >= month_start
            ).scalar() or 0
            
            stats_text += f"\n🏠 {apt.name}:\n"
            stats_text += f"   Доходи: {apt_income:.2f} грн\n"
            stats_text += f"   Витрати: {apt_expenses:.2f} грн\n"
            stats_text += f"   Прибуток: {apt_income - apt_expenses:.2f} грн\n"
        
        keyboard = [[InlineKeyboardButton("❌ Закрити", callback_data="cancel")]]
        await update.callback_query.edit_message_text(
            stats_text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в show_month_statistics: {e}")
        await update.callback_query.answer("❌ Помилка")
        return ConversationHandler.END
    finally:
        db.close()


async def show_year_statistics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати статистику за поточний рік"""
    db = SessionLocal()
    try:
        from sqlalchemy import func
        from datetime import date
        
        user = get_or_create_user(db, update.effective_user.id)
        if not is_admin(user):
            await update.callback_query.answer("❌ У вас немає доступу")
            return ConversationHandler.END
        
        today = date.today()
        year_start = date(today.year, 1, 1)
        
        # Загальна статистика за рік
        total_income = db.query(func.sum(Transaction.amount)).filter(
            Transaction.type == TransactionType.INCOME,
            func.date(Transaction.created_at) >= year_start
        ).scalar() or 0
        
        total_expenses = db.query(func.sum(Transaction.amount)).filter(
            Transaction.type == TransactionType.EXPENSE,
            func.date(Transaction.created_at) >= year_start
        ).scalar() or 0
        
        profit = total_income - total_expenses
        
        stats_text = f"📊 Статистика за {today.year} рік:\n\n"
        stats_text += f"💰 Доходи: {total_income:.2f} грн\n"
        stats_text += f"💸 Витрати: {total_expenses:.2f} грн\n"
        stats_text += f"📈 Прибуток: {profit:.2f} грн\n"
        
        # Статистика по квартирах за рік
        apartments = db.query(Apartment).filter(Apartment.is_active == True).all()
        for apt in apartments:
            apt_income = db.query(func.sum(Transaction.amount)).filter(
                Transaction.apartment_id == apt.id,
                Transaction.type == TransactionType.INCOME,
                func.date(Transaction.created_at) >= year_start
            ).scalar() or 0
            
            apt_expenses = db.query(func.sum(Transaction.amount)).filter(
                Transaction.apartment_id == apt.id,
                Transaction.type == TransactionType.EXPENSE,
                func.date(Transaction.created_at) >= year_start
            ).scalar() or 0
            
            stats_text += f"\n🏠 {apt.name}:\n"
            stats_text += f"   Доходи: {apt_income:.2f} грн\n"
            stats_text += f"   Витрати: {apt_expenses:.2f} грн\n"
            stats_text += f"   Прибуток: {apt_income - apt_expenses:.2f} грн\n"
        
        keyboard = [[InlineKeyboardButton("❌ Закрити", callback_data="cancel")]]
        await update.callback_query.edit_message_text(
            stats_text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в show_year_statistics: {e}")
        await update.callback_query.answer("❌ Помилка")
        return ConversationHandler.END
    finally:
        db.close()


async def show_by_months_statistics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати статистику по місяцях за поточний рік"""
    db = SessionLocal()
    try:
        from sqlalchemy import func, extract
        from datetime import date
        
        user = get_or_create_user(db, update.effective_user.id)
        if not is_admin(user):
            await update.callback_query.answer("❌ У вас немає доступу")
            return ConversationHandler.END
        
        today = date.today()
        year_start = date(today.year, 1, 1)
        
        # Назви місяців українською
        month_names = {
            1: "Січень", 2: "Лютий", 3: "Березень", 4: "Квітень",
            5: "Травень", 6: "Червень", 7: "Липень", 8: "Серпень",
            9: "Вересень", 10: "Жовтень", 11: "Листопад", 12: "Грудень"
        }
        
        stats_text = f"📊 Статистика по місяцях за {today.year} рік:\n\n"
        
        # Статистика по кожному місяцю
        for month in range(1, 13):
            month_start = date(today.year, month, 1)
            if month == 12:
                month_end = date(today.year + 1, 1, 1)
            else:
                month_end = date(today.year, month + 1, 1)
            
            month_income = db.query(func.sum(Transaction.amount)).filter(
                Transaction.type == TransactionType.INCOME,
                func.date(Transaction.created_at) >= month_start,
                func.date(Transaction.created_at) < month_end
            ).scalar() or 0
            
            month_expenses = db.query(func.sum(Transaction.amount)).filter(
                Transaction.type == TransactionType.EXPENSE,
                func.date(Transaction.created_at) >= month_start,
                func.date(Transaction.created_at) < month_end
            ).scalar() or 0
            
            month_profit = month_income - month_expenses
            
            stats_text += f"📅 {month_names[month]}:\n"
            stats_text += f"   💰 {month_income:.2f} грн | 💸 {month_expenses:.2f} грн | 📈 {month_profit:.2f} грн\n\n"
        
        # Загальна статистика за рік
        total_income = db.query(func.sum(Transaction.amount)).filter(
            Transaction.type == TransactionType.INCOME,
            func.date(Transaction.created_at) >= year_start
        ).scalar() or 0
        
        total_expenses = db.query(func.sum(Transaction.amount)).filter(
            Transaction.type == TransactionType.EXPENSE,
            func.date(Transaction.created_at) >= year_start
        ).scalar() or 0
        
        total_profit = total_income - total_expenses
        
        stats_text += f"━━━━━━━━━━━━━━━━━━━━\n"
        stats_text += f"📊 Загалом за {today.year}:\n"
        stats_text += f"💰 Доходи: {total_income:.2f} грн\n"
        stats_text += f"💸 Витрати: {total_expenses:.2f} грн\n"
        stats_text += f"📈 Прибуток: {total_profit:.2f} грн\n"
        
        keyboard = [[InlineKeyboardButton("❌ Закрити", callback_data="cancel")]]
        await update.callback_query.edit_message_text(
            stats_text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в show_by_months_statistics: {e}")
        await update.callback_query.answer("❌ Помилка")
        return ConversationHandler.END
    finally:
        db.close()


async def show_tenant_apartment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати інформацію про помешкання мешканця"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        
        assignment = db.query(ApartmentAssignment).filter(
            ApartmentAssignment.user_id == user.id,
            ApartmentAssignment.is_active == True
        ).first()
        
        if not assignment:
            await update.message.reply_text(
                "❌ Вам не призначено квартиру.\n\n"
                "Зверніться до адміністратора для призначення квартири."
            )
            return
        
        text = f"🏠 Моє помешкання\n\n"
        text += f"📍 Квартира: {assignment.apartment.name}\n"
        
        if assignment.apartment.address:
            text += f"📍 Адреса: {assignment.apartment.address}\n"
        
        if assignment.start_date:
            text += f"📅 Дата заїзду: {assignment.start_date.strftime('%d.%m.%Y')}\n"
        
        if assignment.end_date:
            text += f"📅 Дата виїзду: {assignment.end_date.strftime('%d.%m.%Y')}\n"
            
            # Розраховуємо кількість днів
            if assignment.start_date:
                days = (assignment.end_date.date() - assignment.start_date.date()).days
                text += f"📊 Кількість днів: {days}\n"
        
        if assignment.daily_rate:
            text += f"💰 Вартість за день: {assignment.daily_rate:.2f} грн\n"
        
        if assignment.total_amount:
            text += f"💵 Загальна вартість: {assignment.total_amount:.2f} грн\n"
        
        if assignment.notes:
            text += f"\n📝 Примітки: {assignment.notes}\n"
        
        await update.message.reply_text(text)
        
    except Exception as e:
        logger.error(f"Помилка в show_tenant_apartment: {e}")
        await update.message.reply_text("❌ Виникла помилка")
    finally:
        db.close()


async def handle_tenant_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обробник повідомлень від мешканців"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        
        # Зберігаємо повідомлення
        message = Message(
            user_id=user.id,
            text=update.message.text,
            is_from_tenant=True
        )
        db.add(message)
        db.commit()
        
        # Відправляємо адміну
        user_info = f"{user.first_name or ''} {user.last_name or ''}".strip()
        if user.username:
            user_info += f" (@{user.username})"
        
        admin_text = f"""
📨 Нове повідомлення від мешканця:

👤 Користувач: {user_info}
💬 Повідомлення: {update.message.text}
"""
        
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "✍️ Відповісти",
                callback_data=f"reply_msg_{message.id}"
            )
        ]])
        
        await send_message_to_admin(admin_text, keyboard)
        await update.message.reply_text("✅ Ваше повідомлення відправлено адміністратору!")
        
    except Exception as e:
        logger.error(f"Помилка в handle_tenant_message: {e}")
        await update.message.reply_text("❌ Виникла помилка при відправці повідомлення")
    finally:
        db.close()


async def reply_to_tenant(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Відповідь адміна мешканцю"""
    db = SessionLocal()
    try:
        message_id = context.user_data.get("reply_to_message_id")
        if not message_id:
            await update.message.reply_text("❌ Помилка: не знайдено повідомлення")
            return ConversationHandler.END
        
        original_message = db.query(Message).filter(Message.id == message_id).first()
        if not original_message:
            await update.message.reply_text("❌ Повідомлення не знайдено")
            return ConversationHandler.END
        
        # Відправляємо відповідь мешканцю
        from telegram import Bot
        bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
        
        reply_text = f"""
📨 Відповідь від адміністратора:

{update.message.text}
"""
        
        await bot.send_message(
            chat_id=original_message.user.telegram_id,
            text=reply_text
        )
        
        # Зберігаємо відповідь
        reply_message = Message(
            user_id=original_message.user_id,
            text=update.message.text,
            is_from_tenant=False,
            reply_to_message_id=message_id
        )
        db.add(reply_message)
        original_message.is_answered = True
        db.commit()
        
        # Показуємо кому відправлена відповідь
        user_info = f"{original_message.user.first_name or ''} {original_message.user.last_name or ''}".strip()
        if original_message.user.username:
            user_info += f" (@{original_message.user.username})"
        elif not user_info:
            user_info = f"ID: {original_message.user.telegram_id}"
        
        # Повертаємо нормальну клавіатуру меню
        admin = get_or_create_user(db, update.effective_user.id)
        keyboard = get_main_keyboard(admin)
        
        await update.message.reply_text(
            f"✅ Відповідь відправлено {user_info}!",
            reply_markup=keyboard
        )
        context.user_data.clear()
        
    except Exception as e:
        logger.error(f"Помилка в reply_to_tenant: {e}")
        await update.message.reply_text("❌ Виникла помилка при відправці відповіді")
    finally:
        db.close()
    
    return ConversationHandler.END


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обробник текстових повідомлень"""
    text = update.message.text
    
    # Перевіряємо чи користувач в стані очікування введення транзакції
    # Якщо так і натиснута кнопка меню - скасовуємо операцію
    if context.user_data.get("transaction_type") or context.user_data.get("amount"):
        menu_buttons = [
            "💰 Додати дохід", "💸 Додати витрату", "📊 Статистика",
            "🏠 Квартири", "🏠 Моя квартира", "📨 Повідомлення",
            "📋 Бронювання", "👥 Мешканці", "💬 Історія переписки",
            "⚙️ Налаштування", "💬 Написати адміну", "🏠 Моє помешкання"
        ]
        if text in menu_buttons:
            context.user_data.clear()
            await update.message.reply_text("❌ Попередня операцію скасовано.")
    
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        
        if text == "💰 Додати дохід":
            await handle_income(update, context)
        elif text == "💸 Додати витрату":
            await handle_expense(update, context)
        elif text == "📊 Статистика":
            await show_statistics(update, context)
        elif text == "🏠 Моє помешкання":
            await show_tenant_apartment(update, context)
        elif text == "💬 Написати адміну":
            await update.message.reply_text("✍️ Напишіть ваше повідомлення:")
        elif text == "🏠 Квартири" or text == "🏠 Моя квартира":
            await show_apartments(update, context)
        elif text == "📨 Повідомлення":
            await show_messages(update, context)
        elif text == "📋 Бронювання":
            await show_bookings(update, context)
        elif text == "👥 Мешканці":
            await show_tenants(update, context)
        elif text == "💬 Історія переписки":
            await show_tenant_history(update, context)
        elif text == "⚙️ Налаштування":
            await show_settings(update, context)
        else:
            # Якщо не адмін і не команда - це повідомлення мешканця
            if not is_admin(user):
                await handle_tenant_message(update, context)
            else:
                await update.message.reply_text("Використовуйте меню для навігації.")
                
    except Exception as e:
        logger.error(f"Помилка в handle_text: {e}")
    finally:
        db.close()


async def show_apartments(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати квартири"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        
        if is_admin(user):
            apartments = db.query(Apartment).filter(Apartment.is_active == True).all()
            if not apartments:
                await update.message.reply_text("❌ Немає активних квартир")
                return
            
            text = "Перелік квартир:\n"
            
            for idx, apt in enumerate(apartments, 1):
                # Заголовок квартири (жирний текст)
                text += f"\n<b>{apt.name}</b>"
                if apt.address:
                    text += f"\n📍 {apt.address}"
                
                # Отримуємо активні призначення для цієї квартири
                assignments = db.query(ApartmentAssignment).filter(
                    ApartmentAssignment.apartment_id == apt.id,
                    ApartmentAssignment.is_active == True
                ).all()
                
                if assignments:
                    text += "\n👥 Мешканці:"
                    for assignment in assignments:
                        user_info = f"{assignment.user.first_name or ''} {assignment.user.last_name or ''}".strip()
                        if assignment.user.username:
                            user_info += f" (@{assignment.user.username})"
                        elif not user_info:
                            user_info = f"ID: {assignment.user.telegram_id}"
                        
                        text += f"\n👤 {user_info}"
                        
                        # Дати заїзду/виїзду
                        if assignment.start_date:
                            text += f"\n📅 Заїзд: {assignment.start_date.strftime('%d.%m.%Y')}"
                        if assignment.end_date:
                            text += f"\n📅 Виїзд: {assignment.end_date.strftime('%d.%m.%Y')}"
                            if assignment.start_date:
                                days = (assignment.end_date.date() - assignment.start_date.date()).days
                                text += f" ({days} дн.)"
                        
                        # Вартість
                        if assignment.daily_rate:
                            text += f"\n💰 {assignment.daily_rate:.2f} грн/день"
                        if assignment.total_amount:
                            text += f"\n💵 Всього: {assignment.total_amount:.2f} грн"
                        elif assignment.start_date and assignment.end_date and assignment.daily_rate:
                            # Розраховуємо якщо є всі дані
                            days = (assignment.end_date.date() - assignment.start_date.date()).days
                            total = assignment.daily_rate * days
                            text += f"\n💵 Всього: {total:.2f} грн"
                else:
                    text += "\n✅ Вільна"
                
                # Додаємо порожній рядок після кожної квартири (крім останньої)
                if idx < len(apartments):
                    text += "\n"
        else:
            assignment = db.query(ApartmentAssignment).filter(
                ApartmentAssignment.user_id == user.id,
                ApartmentAssignment.is_active == True
            ).first()
            
            if assignment:
                text = f"🏠 Ваша квартира: {assignment.apartment.name}\n"
                if assignment.apartment.address:
                    text += f"📍 {assignment.apartment.address}\n"
            else:
                text = "❌ Вам не призначено квартиру"
        
        await update.message.reply_text(text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Помилка в show_apartments: {e}")
        await update.message.reply_text("❌ Виникла помилка при отриманні інформації")
    finally:
        db.close()


async def show_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати повідомлення (тільки для адміна)"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        if not is_admin(user):
            await update.message.reply_text("❌ У вас немає доступу")
            return
        
        # Отримуємо непрочитані повідомлення
        messages = db.query(Message).filter(
            Message.is_from_tenant == True,
            Message.is_answered == False
        ).order_by(Message.created_at.desc()).all()
        
        if not messages:
            await update.message.reply_text("✅ Немає нових повідомлень")
            return
        
        # Групуємо повідомлення по користувачах
        users_messages = {}
        for msg in messages:
            user_id = msg.user_id
            if user_id not in users_messages:
                users_messages[user_id] = []
            users_messages[user_id].append(msg)
        
        text = "📨 Неопрацьовані повідомлення:\n\n"
        keyboard = []
        
        # Показуємо по одному повідомленню від кожного користувача
        for user_id, user_msgs in users_messages.items():
            # Беремо останнє повідомлення від цього користувача
            latest_msg = user_msgs[0]
            unread_count = len(user_msgs)
            
            user_info = f"{latest_msg.user.first_name or ''} {latest_msg.user.last_name or ''}".strip()
            if latest_msg.user.username:
                user_info += f" (@{latest_msg.user.username})"
            elif not user_info:
                user_info = f"ID: {latest_msg.user.telegram_id}"
            
            text += f"👤 {user_info}\n"
            if unread_count > 1:
                text += f"📬 Непрочитаних: {unread_count}\n"
            text += f"💬 {latest_msg.text[:100]}{'...' if len(latest_msg.text) > 100 else ''}\n"
            text += f"📅 {latest_msg.created_at.strftime('%d.%m.%Y %H:%M')}\n\n"
            text += "─" * 30 + "\n\n"
            
            # Кнопка для перегляду історії та відповіді
            keyboard.append([InlineKeyboardButton(
                f"📜 Історія з {latest_msg.user.first_name or 'користувачем'}",
                callback_data=f"history_user_{user_id}"
            )])
            keyboard.append([InlineKeyboardButton(
                "✍️ Відповісти",
                callback_data=f"reply_msg_{latest_msg.id}"
            )])
        
        await update.message.reply_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else None
        )
        
    except Exception as e:
        logger.error(f"Помилка в show_messages: {e}")
    finally:
        db.close()


async def show_message_history(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int):
    """Показати повну історію переписки з користувачем"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return
        
        tenant = db.query(User).filter(User.id == user_id).first()
        if not tenant:
            await update.callback_query.answer("❌ Користувач не знайдений")
            return
        
        # Отримуємо всі повідомлення з цим користувачем
        messages = db.query(Message).filter(
            Message.user_id == user_id
        ).order_by(Message.created_at.asc()).all()
        
        if not messages:
            await update.callback_query.answer("Немає повідомлень")
            await update.callback_query.edit_message_text("💬 Немає повідомлень з цим користувачем")
            return
        
        user_info = f"{tenant.first_name or ''} {tenant.last_name or ''}".strip()
        if tenant.username:
            user_info += f" (@{tenant.username})"
        
        text = f"💬 Історія переписки з {user_info}\n\n"
        text += "─" * 30 + "\n\n"
        
        # Показуємо повідомлення в хронологічному порядку
        displayed_count = 0
        for msg in messages:
            if msg.is_from_tenant:
                text += f"👤 {user_info}:\n"
            else:
                text += f"👨‍💼 Ви:\n"
            
            text += f"💬 {msg.text}\n"
            text += f"📅 {msg.created_at.strftime('%d.%m.%Y %H:%M')}\n"
            text += "─" * 30 + "\n\n"
            
            displayed_count += 1
            # Обмежуємо довжину повідомлення (максимум 20 повідомлень)
            if len(text) > 3500 or displayed_count >= 20:
                if displayed_count < len(messages):
                    text += f"\n... (показано останні {displayed_count} повідомлень з {len(messages)})\n\n"
                break
        
        # Знаходимо останнє непрочитане повідомлення від мешканця для кнопки відповіді
        last_unread = None
        for msg in reversed(messages):
            if msg.is_from_tenant and not msg.is_answered:
                last_unread = msg
                break
        
        # Якщо немає непрочитаних, беремо останнє повідомлення від мешканця
        if not last_unread:
            for msg in reversed(messages):
                if msg.is_from_tenant:
                    last_unread = msg
                    break
        
        keyboard = []
        if last_unread:
            keyboard.append([InlineKeyboardButton(
                "✍️ Відповісти",
                callback_data=f"reply_msg_{last_unread.id}"
            )])
        keyboard.append([InlineKeyboardButton("🔙 Назад до повідомлень", callback_data="back_to_messages")])
        
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
        
    except Exception as e:
        logger.error(f"Помилка в show_message_history: {e}")
        await update.callback_query.answer("❌ Помилка при завантаженні історії")
    finally:
        db.close()


async def show_tenants(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати список мешканців (тільки для адміна)"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        if not is_admin(user):
            await update.message.reply_text("❌ У вас немає доступу")
            return
        
        # Отримуємо всіх користувачів з призначеними квартирами
        assignments = db.query(ApartmentAssignment).filter(
            ApartmentAssignment.is_active == True
        ).all()
        
        # Також показуємо користувачів без квартир (тільки активних)
        all_users = db.query(User).filter(
            User.role != UserRole.ADMIN,
            User.is_active == True
        ).all()
        users_with_apartments = {a.user_id for a in assignments}
        users_without_apartments = [u for u in all_users if u.id not in users_with_apartments]
        
        text = "👥 Список мешканців:\n\n"
        
        if assignments:
            text += "🏠 З призначеними квартирами:\n\n"
            keyboard = []
            for assignment in assignments:
                user_info = f"{assignment.user.first_name or ''} {assignment.user.last_name or ''}".strip()
                if assignment.user.username:
                    user_info += f" (@{assignment.user.username})"
                
                text += f"👤 {user_info}\n"
                text += f"🏠 Квартира: {assignment.apartment.name}\n"
                
                if assignment.start_date:
                    text += f"📅 Заїзд: {assignment.start_date.strftime('%d.%m.%Y')}\n"
                else:
                    text += f"📅 Заїзд: не вказано\n"
                
                if assignment.end_date:
                    text += f"📅 Виїзд: {assignment.end_date.strftime('%d.%m.%Y')}\n"
                    if assignment.start_date:
                        days = (assignment.end_date.date() - assignment.start_date.date()).days
                        text += f"📊 Кількість днів: {days}\n"
                else:
                    text += f"📅 Виїзд: не вказано\n"
                
                if assignment.daily_rate:
                    text += f"💰 Вартість за день: {assignment.daily_rate:.2f} грн\n"
                else:
                    text += f"💰 Вартість за день: не вказано\n"
                
                if assignment.total_amount:
                    text += f"💵 Загальна вартість: {assignment.total_amount:.2f} грн\n"
                elif assignment.start_date and assignment.end_date and assignment.daily_rate:
                    # Розраховуємо якщо є всі дані
                    days = (assignment.end_date.date() - assignment.start_date.date()).days
                    total = assignment.daily_rate * days
                    text += f"💵 Загальна вартість: {total:.2f} грн (розраховано)\n"
                else:
                    text += f"💵 Загальна вартість: не вказано\n"
                
                if assignment.notes:
                    text += f"📝 Примітки: {assignment.notes}\n"
                
                # Додаємо кнопки редагування
                keyboard.append([
                    InlineKeyboardButton(
                        f"✏️ Редагувати {user_info[:20]}",
                        callback_data=f"edit_assignment_{assignment.id}"
                    )
                ])
                
                text += "\n" + "─" * 30 + "\n\n"
            
            # Додаємо кнопки для користувачів без квартир до існуючої клавіатури
            if users_without_apartments:
                text += "\n👤 Без квартири:\n"
                for u in users_without_apartments:
                    user_info = f"{u.first_name or ''} {u.last_name or ''}".strip()
                    if u.username:
                        user_info += f" (@{u.username})"
                    elif not user_info:
                        user_info = f"ID: {u.telegram_id}"
                    text += f"• {user_info}\n"
                    
                    # Додаємо кнопки для призначення квартири та видалення з ім'ям користувача
                    short_name = user_info[:15] if len(user_info) > 15 else user_info
                    keyboard.append([
                        InlineKeyboardButton(
                            f"🏠 {short_name}",
                            callback_data=f"assign_apt_user_{u.id}"
                        ),
                        InlineKeyboardButton(
                            f"🗑️ {short_name}",
                            callback_data=f"delete_user_{u.id}"
                        )
                    ])
            
            if keyboard:
                reply_markup = InlineKeyboardMarkup(keyboard)
                await update.message.reply_text(text, reply_markup=reply_markup)
            else:
                await update.message.reply_text(text)
        elif users_without_apartments:
            # Якщо немає призначень, але є користувачі без квартир
            text += "\n👤 Без квартири:\n"
            keyboard = []
            for u in users_without_apartments:
                user_info = f"{u.first_name or ''} {u.last_name or ''}".strip()
                if u.username:
                    user_info += f" (@{u.username})"
                elif not user_info:
                    user_info = f"ID: {u.telegram_id}"
                text += f"• {user_info}\n"
                
                # Додаємо кнопки для призначення квартири та видалення з ім'ям користувача
                short_name = user_info[:15] if len(user_info) > 15 else user_info
                keyboard.append([
                    InlineKeyboardButton(
                        f"🏠 {short_name}",
                        callback_data=f"assign_apt_user_{u.id}"
                    ),
                    InlineKeyboardButton(
                        f"🗑️ {short_name}",
                        callback_data=f"delete_user_{u.id}"
                    )
                ])
            
            reply_markup = InlineKeyboardMarkup(keyboard) if keyboard else None
            await update.message.reply_text(text, reply_markup=reply_markup)
        else:
            # Якщо немає ні призначень, ні користувачів без квартир
            text += "✅ Всі квартири вільні"
            await update.message.reply_text(text)
        
    except Exception as e:
        logger.error(f"Помилка в show_tenants: {e}")
        await update.message.reply_text("❌ Виникла помилка")
    finally:
        db.close()


async def assign_apartment_to_user(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int):
    """Призначити квартиру користувачу"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return
        
        tenant = db.query(User).filter(User.id == user_id).first()
        if not tenant:
            await update.callback_query.answer("❌ Користувач не знайдений")
            return
        
        # Отримуємо всі активні квартири
        apartments = db.query(Apartment).filter(Apartment.is_active == True).all()
        
        if not apartments:
            await update.callback_query.answer("❌ Немає активних квартир")
            return
        
        user_info = f"{tenant.first_name or ''} {tenant.last_name or ''}".strip()
        if tenant.username:
            user_info += f" (@{tenant.username})"
        
        keyboard = []
        for apt in apartments:
            keyboard.append([InlineKeyboardButton(
                apt.name,
                callback_data=f"assign_apt_{apt.id}_to_{user_id}"
            )])
        keyboard.append([InlineKeyboardButton("❌ Скасувати", callback_data="cancel")])
        
        await update.callback_query.edit_message_text(
            f"🏠 Оберіть квартиру для {user_info}:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
    except Exception as e:
        logger.error(f"Помилка в assign_apartment_to_user: {e}")
        await update.callback_query.answer("❌ Помилка")
    finally:
        db.close()


async def edit_assignment(update: Update, context: ContextTypes.DEFAULT_TYPE, assignment_id: int):
    """Показати меню редагування призначення"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return
        
        assignment = db.query(ApartmentAssignment).filter(
            ApartmentAssignment.id == assignment_id
        ).first()
        
        if not assignment:
            await update.callback_query.answer("❌ Призначення не знайдено")
            return
        
        user_info = f"{assignment.user.first_name or ''} {assignment.user.last_name or ''}".strip()
        if assignment.user.username:
            user_info += f" (@{assignment.user.username})"
        
        text = f"✏️ Редагування призначення:\n\n"
        text += f"👤 {user_info}\n"
        text += f"🏠 Квартира: {assignment.apartment.name}\n"
        
        if assignment.start_date:
            text += f"📅 Заїзд: {assignment.start_date.strftime('%d.%m.%Y')}\n"
        else:
            text += f"📅 Заїзд: не вказано\n"
        
        if assignment.end_date:
            text += f"📅 Виїзд: {assignment.end_date.strftime('%d.%m.%Y')}\n"
        else:
            text += f"📅 Виїзд: не вказано\n"
        
        keyboard = [
            [InlineKeyboardButton("📅 Змінити дату заїзду", callback_data=f"edit_checkin_{assignment_id}")],
            [InlineKeyboardButton("📅 Змінити дату виїзду", callback_data=f"edit_checkout_{assignment_id}")],
            [InlineKeyboardButton("🗑️ Скасувати проживання", callback_data=f"delete_assignment_{assignment_id}")],
            [InlineKeyboardButton("❌ Закрити", callback_data="cancel")]
        ]
        
        await update.callback_query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
    except Exception as e:
        logger.error(f"Помилка в edit_assignment: {e}")
        await update.callback_query.answer("❌ Помилка")
    finally:
        db.close()


async def receive_edit_check_in(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отримання нової дати заїзду"""
    try:
        date_str = update.message.text.strip()
        
        # Перевірка на скасування
        text_lower = date_str.lower().replace("❌", "").replace("🚫", "").strip()
        if text_lower in ["скасувати", "відмінити", "назад", "/cancel", "cancel"] or date_str == "❌ Скасувати":
            return await cancel_transaction(update, context)
        
        check_in = parse_date(date_str)
        
        if not check_in:
            await update.message.reply_text("❌ Неправильний формат дати. Введіть дату у форматі ДД.ММ.РРРР:")
            return WAITING_FOR_EDIT_CHECK_IN
        
        assignment_id = context.user_data.get("edit_assignment_id")
        if not assignment_id:
            await update.message.reply_text("❌ Помилка: не знайдено призначення")
            return ConversationHandler.END
        
        db = SessionLocal()
        try:
            assignment = db.query(ApartmentAssignment).filter(
                ApartmentAssignment.id == assignment_id
            ).first()
            
            if not assignment:
                await update.message.reply_text("❌ Призначення не знайдено")
                return ConversationHandler.END
            
            # Перевіряємо чи дата заїзду не пізніше за дату виїзду
            if assignment.end_date and check_in > assignment.end_date.date():
                await update.message.reply_text(
                    "❌ Дата заїзду не може бути пізніше за дату виїзду. Введіть ще раз:"
                )
                return WAITING_FOR_EDIT_CHECK_IN
            
            # Перевіряємо чи немає перетину дат з іншими призначеннями
            check_in_dt = datetime.combine(check_in, datetime.min.time())
            has_overlap, conflicting = check_date_overlap(
                db, 
                assignment.apartment_id, 
                check_in_dt, 
                assignment.end_date,
                exclude_assignment_id=assignment_id
            )
            
            if has_overlap:
                conflicting_user = conflicting.user
                conflicting_info = f"{conflicting_user.first_name or ''} {conflicting_user.last_name or ''}".strip()
                if conflicting_user.username:
                    conflicting_info += f" (@{conflicting_user.username})"
                
                await update.message.reply_text(
                    f"❌ Квартира вже зайнята на ці дати!\n\n"
                    f"У квартирі вже є активне призначення:\n"
                    f"👤 {conflicting_info}\n"
                    f"📅 Заїзд: {conflicting.start_date.strftime('%d.%m.%Y') if conflicting.start_date else 'не вказано'}\n"
                    f"📅 Виїзд: {conflicting.end_date.strftime('%d.%m.%Y') if conflicting.end_date else 'не вказано'}\n\n"
                    f"Введіть іншу дату заїзду:"
                )
                return WAITING_FOR_EDIT_CHECK_IN
            
            # Оновлюємо дату заїзду
            assignment.start_date = check_in_dt
            
            # Перераховуємо загальну вартість якщо є всі дані
            if assignment.end_date and assignment.daily_rate:
                days = (assignment.end_date.date() - check_in).days
                assignment.total_amount = assignment.daily_rate * days
            
            db.commit()
            
            user_info = f"{assignment.user.first_name or ''} {assignment.user.last_name or ''}".strip()
            if assignment.user.username:
                user_info += f" (@{assignment.user.username})"
            
            # Повертаємо нормальну клавіатуру меню
            admin = get_or_create_user(db, update.effective_user.id)
            keyboard = get_main_keyboard(admin)
            
            await update.message.reply_text(
                f"✅ Дата заїзду оновлена для {user_info}!\n\n"
                f"📅 Нова дата заїзду: {check_in.strftime('%d.%m.%Y')}\n"
                f"📅 Дата виїзду: {assignment.end_date.strftime('%d.%m.%Y') if assignment.end_date else 'не вказано'}\n"
                + (f"💵 Оновлена загальна вартість: {assignment.total_amount:.2f} грн\n" 
                   if assignment.total_amount else ""),
                reply_markup=keyboard
            )
            
            # Повідомляємо мешканця
            try:
                from telegram import Bot
                bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
                await bot.send_message(
                    chat_id=assignment.user.telegram_id,
                    text=f"📅 Дата заїзду оновлена:\n\n"
                         f"📅 Нова дата заїзду: {check_in.strftime('%d.%m.%Y')}\n"
                         f"🏠 Квартира: {assignment.apartment.name}"
                )
            except Exception as e:
                logger.error(f"Помилка відправки повідомлення мешканцю: {e}")
            
            context.user_data.clear()
            
        except Exception as e:
            logger.error(f"Помилка в receive_edit_check_in: {e}")
            db.rollback()
            await update.message.reply_text("❌ Помилка при оновленні")
        finally:
            db.close()
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в receive_edit_check_in: {e}")
        await update.message.reply_text("❌ Помилка. Спробуйте ще раз:")
        return WAITING_FOR_EDIT_CHECK_IN


async def receive_edit_check_out(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отримання нової дати виїзду"""
    try:
        date_str = update.message.text.strip()
        
        # Перевірка на скасування
        text_lower = date_str.lower().replace("❌", "").replace("🚫", "").strip()
        if text_lower in ["скасувати", "відмінити", "назад", "/cancel", "cancel"] or date_str == "❌ Скасувати":
            return await cancel_transaction(update, context)
        
        check_out = parse_date(date_str)
        
        if not check_out:
            await update.message.reply_text("❌ Неправильний формат дати. Введіть дату у форматі ДД.ММ.РРРР:")
            return WAITING_FOR_EDIT_CHECK_OUT
        
        assignment_id = context.user_data.get("edit_assignment_id")
        if not assignment_id:
            await update.message.reply_text("❌ Помилка: не знайдено призначення")
            return ConversationHandler.END
        
        db = SessionLocal()
        try:
            assignment = db.query(ApartmentAssignment).filter(
                ApartmentAssignment.id == assignment_id
            ).first()
            
            if not assignment:
                await update.message.reply_text("❌ Призначення не знайдено")
                return ConversationHandler.END
            
            # Перевіряємо чи дата виїзду не раніше за дату заїзду
            if assignment.start_date and check_out <= assignment.start_date.date():
                await update.message.reply_text(
                    "❌ Дата виїзду повинна бути пізніше за дату заїзду. Введіть ще раз:"
                )
                return WAITING_FOR_EDIT_CHECK_OUT
            
            # Перевіряємо чи немає перетину дат з іншими призначеннями
            check_out_dt = datetime.combine(check_out, datetime.min.time())
            has_overlap, conflicting = check_date_overlap(
                db, 
                assignment.apartment_id, 
                assignment.start_date,
                check_out_dt,
                exclude_assignment_id=assignment_id
            )
            
            if has_overlap:
                conflicting_user = conflicting.user
                conflicting_info = f"{conflicting_user.first_name or ''} {conflicting_user.last_name or ''}".strip()
                if conflicting_user.username:
                    conflicting_info += f" (@{conflicting_user.username})"
                
                await update.message.reply_text(
                    f"❌ Квартира вже зайнята на ці дати!\n\n"
                    f"У квартирі вже є активне призначення:\n"
                    f"👤 {conflicting_info}\n"
                    f"📅 Заїзд: {conflicting.start_date.strftime('%d.%m.%Y') if conflicting.start_date else 'не вказано'}\n"
                    f"📅 Виїзд: {conflicting.end_date.strftime('%d.%m.%Y') if conflicting.end_date else 'не вказано'}\n\n"
                    f"Введіть іншу дату виїзду:"
                )
                return WAITING_FOR_EDIT_CHECK_OUT
            
            # Оновлюємо дату виїзду
            assignment.end_date = check_out_dt
            
            # Перераховуємо загальну вартість якщо є всі дані
            if assignment.start_date and assignment.daily_rate:
                days = (check_out - assignment.start_date.date()).days
                assignment.total_amount = assignment.daily_rate * days
            
            db.commit()
            
            user_info = f"{assignment.user.first_name or ''} {assignment.user.last_name or ''}".strip()
            if assignment.user.username:
                user_info += f" (@{assignment.user.username})"
            
            # Повертаємо нормальну клавіатуру меню
            admin = get_or_create_user(db, update.effective_user.id)
            keyboard = get_main_keyboard(admin)
            
            await update.message.reply_text(
                f"✅ Дата виїзду оновлена для {user_info}!\n\n"
                f"📅 Дата заїзду: {assignment.start_date.strftime('%d.%m.%Y') if assignment.start_date else 'не вказано'}\n"
                f"📅 Нова дата виїзду: {check_out.strftime('%d.%m.%Y')}\n"
                + (f"💵 Оновлена загальна вартість: {assignment.total_amount:.2f} грн\n" 
                   if assignment.total_amount else ""),
                reply_markup=keyboard
            )
            
            # Повідомляємо мешканця
            try:
                from telegram import Bot
                bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
                await bot.send_message(
                    chat_id=assignment.user.telegram_id,
                    text=f"📅 Дата виїзду оновлена:\n\n"
                         f"📅 Нова дата виїзду: {check_out.strftime('%d.%m.%Y')}\n"
                         f"🏠 Квартира: {assignment.apartment.name}"
                )
            except Exception as e:
                logger.error(f"Помилка відправки повідомлення мешканцю: {e}")
            
            context.user_data.clear()
            
        except Exception as e:
            logger.error(f"Помилка в receive_edit_check_out: {e}")
            db.rollback()
            await update.message.reply_text("❌ Помилка при оновленні")
        finally:
            db.close()
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в receive_edit_check_out: {e}")
        await update.message.reply_text("❌ Помилка. Спробуйте ще раз:")
        return WAITING_FOR_EDIT_CHECK_OUT


async def confirm_delete_assignment(update: Update, context: ContextTypes.DEFAULT_TYPE, assignment_id: int):
    """Підтвердження видалення призначення"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return
        
        assignment = db.query(ApartmentAssignment).filter(
            ApartmentAssignment.id == assignment_id
        ).first()
        
        if not assignment:
            await update.callback_query.answer("❌ Призначення не знайдено")
            return
        
        user_info = f"{assignment.user.first_name or ''} {assignment.user.last_name or ''}".strip()
        if assignment.user.username:
            user_info += f" (@{assignment.user.username})"
        elif not user_info:
            user_info = f"ID: {assignment.user.telegram_id}"
        
        text = f"🗑️ Скасувати проживання?\n\n"
        text += f"👤 {user_info}\n"
        text += f"🏠 Квартира: {assignment.apartment.name}\n"
        
        if assignment.start_date:
            text += f"📅 Заїзд: {assignment.start_date.strftime('%d.%m.%Y')}\n"
        if assignment.end_date:
            text += f"📅 Виїзд: {assignment.end_date.strftime('%d.%m.%Y')}\n"
        
        text += f"\n⚠️ Це видалить призначення квартири з бази даних."
        
        keyboard = [
            [InlineKeyboardButton("✅ Так, видалити", callback_data=f"confirm_delete_{assignment_id}")],
            [InlineKeyboardButton("❌ Ні, скасувати", callback_data="cancel")]
        ]
        
        await update.callback_query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
    except Exception as e:
        logger.error(f"Помилка в confirm_delete_assignment: {e}")
        await update.callback_query.answer("❌ Помилка")
    finally:
        db.close()


async def delete_assignment(update: Update, context: ContextTypes.DEFAULT_TYPE, assignment_id: int):
    """Видалити призначення квартири"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return
        
        assignment = db.query(ApartmentAssignment).filter(
            ApartmentAssignment.id == assignment_id
        ).first()
        
        if not assignment:
            await update.callback_query.answer("❌ Призначення не знайдено")
            return
        
        user_info = f"{assignment.user.first_name or ''} {assignment.user.last_name or ''}".strip()
        if assignment.user.username:
            user_info += f" (@{assignment.user.username})"
        elif not user_info:
            user_info = f"ID: {assignment.user.telegram_id}"
        
        apartment_name = assignment.apartment.name
        
        # Деактивуємо призначення (замість повного видалення для збереження історії)
        assignment.is_active = False
        db.commit()
        
        # Повертаємо нормальну клавіатуру меню
        keyboard = get_main_keyboard(admin)
        
        await update.callback_query.edit_message_text(
            f"✅ Проживання скасовано!\n\n"
            f"👤 {user_info}\n"
            f"🏠 Квартира: {apartment_name}\n\n"
            f"Призначення видалено з бази даних."
        )
        
        # Відправляємо нове повідомлення з меню
        await update.callback_query.message.reply_text(
            "📋 Повернутися до меню:",
            reply_markup=keyboard
        )
        
        # Повідомляємо мешканця
        try:
            from telegram import Bot
            bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
            await bot.send_message(
                chat_id=assignment.user.telegram_id,
                text=f"📋 Ваше призначення квартири скасовано:\n\n"
                     f"🏠 Квартира: {apartment_name}\n\n"
                     f"Якщо у вас є питання, зверніться до адміністратора."
            )
        except Exception as e:
            logger.error(f"Помилка відправки повідомлення мешканцю: {e}")
        
    except Exception as e:
        logger.error(f"Помилка в delete_assignment: {e}")
        db.rollback()
        await update.callback_query.answer("❌ Помилка при видаленні")
    finally:
        db.close()


async def confirm_delete_user(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int):
    """Підтвердження видалення користувача"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return ConversationHandler.END
        
        user_to_delete = db.query(User).filter(User.id == user_id).first()
        
        if not user_to_delete:
            await update.callback_query.answer("❌ Користувач не знайдений")
            return ConversationHandler.END
        
        # Перевіряємо чи це не адмін
        # Перевіряємо чи це адмін
        if user_to_delete.role == UserRole.ADMIN or is_admin(user_to_delete):
            await update.callback_query.answer("❌ Неможливо видалити адміністратора")
            return ConversationHandler.END
        
        user_info = f"{user_to_delete.first_name or ''} {user_to_delete.last_name or ''}".strip()
        if user_to_delete.username:
            user_info += f" (@{user_to_delete.username})"
        elif not user_info:
            user_info = f"ID: {user_to_delete.telegram_id}"
        
        # Перевіряємо чи є активні призначення
        active_assignments = db.query(ApartmentAssignment).filter(
            ApartmentAssignment.user_id == user_id,
            ApartmentAssignment.is_active == True
        ).count()
        
        text = f"🗑️ Видалити користувача?\n\n"
        text += f"👤 {user_info}\n"
        
        if active_assignments > 0:
            text += f"⚠️ У користувача є {active_assignments} активне(их) призначення квартир.\n"
            text += f"Спочатку скасуйте призначення, а потім видаліть користувача.\n"
            keyboard = [
                [InlineKeyboardButton("❌ Скасувати", callback_data="cancel")]
            ]
        else:
            text += f"\n⚠️ Це деактивує користувача в системі."
            keyboard = [
                [InlineKeyboardButton("✅ Так, видалити", callback_data=f"confirm_delete_user_{user_id}")],
                [InlineKeyboardButton("❌ Ні, скасувати", callback_data="cancel")]
            ]
        
        await update.callback_query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в confirm_delete_user: {e}")
        await update.callback_query.answer("❌ Помилка")
        return ConversationHandler.END
    finally:
        db.close()


async def delete_user(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int):
    """Видалити (деактивувати) користувача"""
    db = SessionLocal()
    try:
        logger.info(f"Початок видалення користувача з ID: {user_id}")
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return ConversationHandler.END
        
        user_to_delete = db.query(User).filter(User.id == user_id).first()
        
        if not user_to_delete:
            logger.warning(f"Користувач з ID {user_id} не знайдений")
            await update.callback_query.answer("❌ Користувач не знайдений")
            return ConversationHandler.END
        
        # Перевіряємо чи це не адмін
        # Перевіряємо чи це адмін
        if user_to_delete.role == UserRole.ADMIN or is_admin(user_to_delete):
            await update.callback_query.answer("❌ Неможливо видалити адміністратора")
            return ConversationHandler.END
        
        user_info = f"{user_to_delete.first_name or ''} {user_to_delete.last_name or ''}".strip()
        if user_to_delete.username:
            user_info += f" (@{user_to_delete.username})"
        elif not user_info:
            user_info = f"ID: {user_to_delete.telegram_id}"
        
        logger.info(f"Деактивація користувача: {user_info} (ID: {user_id}, is_active до: {user_to_delete.is_active})")
        
        # Деактивуємо користувача (замість повного видалення для збереження історії)
        user_to_delete.is_active = False
        db.commit()
        db.refresh(user_to_delete)  # Оновлюємо об'єкт після commit
        
        logger.info(f"Користувач деактивовано: {user_info} (ID: {user_id}, is_active після: {user_to_delete.is_active})")
        
        # Повертаємо нормальну клавіатуру меню
        keyboard = get_main_keyboard(admin)
        
        await update.callback_query.answer("✅ Користувач видалений!")
        await update.callback_query.edit_message_text(
            f"✅ Користувач видалений!\n\n"
            f"👤 {user_info}\n\n"
            f"Користувач деактивований і більше не відображатиметься в списку.",
            reply_markup=keyboard
        )
        
        # Повідомляємо користувача (якщо він ще використовує бота)
        try:
            from telegram import Bot
            bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
            await bot.send_message(
                chat_id=user_to_delete.telegram_id,
                text=f"📋 Ваш обліковий запис деактивовано адміністратором.\n\n"
                     f"Якщо у вас є питання, зверніться до адміністратора."
            )
        except Exception as e:
            logger.error(f"Помилка відправки повідомлення користувачу: {e}")
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в delete_user: {e}")
        db.rollback()
        await update.callback_query.answer("❌ Помилка при видаленні")
        return ConversationHandler.END
    finally:
        db.close()


async def show_tenant_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати історію переписки для мешканця"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        
        # Отримуємо всі повідомлення користувача
        messages = db.query(Message).filter(
            Message.user_id == user.id
        ).order_by(Message.created_at.asc()).all()
        
        if not messages:
            await update.message.reply_text("💬 У вас ще немає повідомлень")
            return
        
        text = "💬 Історія переписки:\n\n"
        text += "─" * 30 + "\n\n"
        
        for msg in messages:
            if msg.is_from_tenant:
                text += f"👤 Ви:\n"
            else:
                text += f"👨‍💼 Адміністратор:\n"
            
            text += f"💬 {msg.text}\n"
            text += f"📅 {msg.created_at.strftime('%d.%m.%Y %H:%M')}\n"
            text += "─" * 30 + "\n\n"
            
            # Обмежуємо довжину
            if len(text) > 4000:
                text += "\n... (показано останні повідомлення)"
                # Показуємо останні повідомлення
                messages = messages[-10:]
                text = "💬 Останні повідомлення:\n\n" + "─" * 30 + "\n\n"
                for msg in messages:
                    if msg.is_from_tenant:
                        text += f"👤 Ви:\n"
                    else:
                        text += f"👨‍💼 Адміністратор:\n"
                    text += f"💬 {msg.text}\n"
                    text += f"📅 {msg.created_at.strftime('%d.%m.%Y %H:%M')}\n"
                    text += "─" * 30 + "\n\n"
                break
        
        await update.message.reply_text(text)
        
    except Exception as e:
        logger.error(f"Помилка в show_tenant_history: {e}")
        await update.message.reply_text("❌ Виникла помилка")
    finally:
        db.close()


async def show_settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати налаштування"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        
        if is_admin(user):
            from sqlalchemy import func
            # Підраховуємо кількість транзакцій
            total_transactions = db.query(func.count(Transaction.id)).scalar() or 0
            
            text = f"""
⚙️ Налаштування адміністратора:

📊 Доступні функції:
• Ведення доходів та витрат
• Управління квартирами
• Управління мешканцями
• Перегляд повідомлень
• Статистика

📈 Загальна кількість транзакцій: {total_transactions}

🔄 Оновити меню: /start або /menu
"""
            
            # Додаємо кнопки для налаштувань
            keyboard = [
                [InlineKeyboardButton("👥 Адміністратори", callback_data="show_admins")],
                [InlineKeyboardButton("📱 QR-коди для квартир", callback_data="show_qr_codes")],
                [InlineKeyboardButton("🗑️ Очистити статистику", callback_data="clear_statistics_confirm")],
                [InlineKeyboardButton("❌ Скасувати", callback_data="cancel")]
            ]
            
            await update.message.reply_text(
                text,
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            return
        else:
            assignment = db.query(ApartmentAssignment).filter(
                ApartmentAssignment.user_id == user.id,
                ApartmentAssignment.is_active == True
            ).first()
            
            text = """
⚙️ Ваші налаштування:

"""
            if assignment:
                text += f"🏠 Квартира: {assignment.apartment.name}\n"
            else:
                text += "🏠 Квартира: не призначена\n"
            
            text += f"""
👤 Ваш ID: {user.telegram_id}
📅 Дата реєстрації: {user.created_at.strftime('%d.%m.%Y')}

🔄 Оновити меню: /start або /menu
"""
        
            await update.message.reply_text(text)
        
    except Exception as e:
        logger.error(f"Помилка в show_settings: {e}")
        await update.message.reply_text("❌ Виникла помилка")
    finally:
        db.close()


async def show_qr_codes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати QR-коди (посилання) для квартир"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return ConversationHandler.END
        
        # Отримуємо username бота
        from telegram import Bot
        bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
        bot_info = await bot.get_me()
        bot_username = bot_info.username
        
        apartments = db.query(Apartment).filter(Apartment.is_active == True).all()
        
        if not apartments:
            await update.callback_query.answer("❌ Немає активних квартир")
            return ConversationHandler.END
        
        text = "📱 QR-коди для квартир:\n\n"
        text += "📋 Інструкція:\n"
        text += "1. Створіть QR-код з посиланням для кожної квартири\n"
        text += "2. Роздрукуйте та розмістіть в квартирі\n"
        text += "3. Мешканці сканують код і автоматично реєструються\n\n"
        text += "─" * 35 + "\n\n"
        
        for apt in apartments:
            # Формуємо deep link для квартири
            deep_link = f"https://t.me/{bot_username}?start=apt_{apt.id}"
            
            text += f"🏠 {apt.name}\n"
            text += f"🔗 Посилання:\n"
            text += f"{deep_link}\n\n"
            text += "─" * 35 + "\n\n"
        
        text += "\n💡 Для створення QR-коду використовуйте:\n"
        text += "• Онлайн сервіси (qr-code-generator.com, qrcode.tec-it.com)\n"
        text += "• Мобільні додатки для генерації QR-кодів\n"
        text += "• Або надішліть посилання на будь-який сервіс генерації QR-кодів\n"
        
        keyboard = [[InlineKeyboardButton("❌ Закрити", callback_data="cancel")]]
        
        await update.callback_query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в show_qr_codes: {e}")
        await update.callback_query.answer("❌ Помилка")
        return ConversationHandler.END
    finally:
        db.close()


async def confirm_clear_statistics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Підтвердження очищення статистики"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return ConversationHandler.END
        
        from sqlalchemy import func
        # Підраховуємо кількість транзакцій
        total_transactions = db.query(func.count(Transaction.id)).scalar() or 0
        total_income = db.query(func.sum(Transaction.amount)).filter(
            Transaction.type == TransactionType.INCOME
        ).scalar() or 0
        total_expenses = db.query(func.sum(Transaction.amount)).filter(
            Transaction.type == TransactionType.EXPENSE
        ).scalar() or 0
        
        text = f"🗑️ Очистити всю статистику?\n\n"
        text += f"📊 Загальна кількість транзакцій: {total_transactions}\n"
        text += f"💰 Загальний дохід: {total_income:.2f} грн\n"
        text += f"💸 Загальні витрати: {total_expenses:.2f} грн\n\n"
        text += f"⚠️ Це видалить ВСІ транзакції (доходи та витрати) з бази даних.\n"
        text += f"Цю дію неможливо скасувати!"
        
        keyboard = [
            [InlineKeyboardButton("✅ Так, очистити все", callback_data="clear_statistics")],
            [InlineKeyboardButton("❌ Ні, скасувати", callback_data="cancel")]
        ]
        
        await update.callback_query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в confirm_clear_statistics: {e}")
        await update.callback_query.answer("❌ Помилка")
        return ConversationHandler.END
    finally:
        db.close()


async def clear_statistics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Очистити всю статистику (видалити всі транзакції)"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return ConversationHandler.END
        
        from sqlalchemy import func
        # Підраховуємо кількість транзакцій перед видаленням
        total_transactions = db.query(func.count(Transaction.id)).scalar() or 0
        
        # Видаляємо всі транзакції
        deleted_count = db.query(Transaction).delete()
        db.commit()
        
        logger.info(f"Видалено {deleted_count} транзакцій адміністратором {admin.telegram_id}")
        
        # Оновлюємо повідомлення з успішним результатом
        await update.callback_query.answer("✅ Статистика очищена!")
        await update.callback_query.edit_message_text(
            f"✅ Вся статистика успішно видалена!\n\n"
            f"🗑️ Видалено транзакцій: {deleted_count}\n\n"
            f"Всі доходи та витрати видалені з бази даних.\n\n"
            f"Тепер ви можете почати вести статистику заново."
        )
        
        # Відправляємо нове повідомлення з меню
        keyboard = get_main_keyboard(admin)
        await update.callback_query.message.reply_text(
            "📋 Повернутися до меню:",
            reply_markup=keyboard
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в clear_statistics: {e}")
        db.rollback()
        await update.callback_query.answer("❌ Помилка при очищенні")
        return ConversationHandler.END
    finally:
        db.close()


async def show_admins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати список адміністраторів"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return ConversationHandler.END
        
        # Отримуємо всіх адміністраторів з БД
        admins = db.query(User).filter(
            User.role == UserRole.ADMIN,
            User.is_active == True
        ).all()
        
        # Отримуємо всі ID адмінів з .env
        env_admin_ids = get_all_admin_ids()
        
        text = "👥 Адміністратори:\n\n"
        
        # Показуємо адмінів з .env
        if env_admin_ids:
            text += f"👑 Адміністратори з .env ({len(env_admin_ids)}):\n"
            for admin_id in env_admin_ids:
                admin_in_db = next((a for a in admins if a.telegram_id == admin_id), None)
                text += f"   ID: {admin_id}\n"
                if admin_in_db:
                    name = f"{admin_in_db.first_name or ''} {admin_in_db.last_name or ''}".strip()
                    if admin_in_db.username:
                        name += f" (@{admin_in_db.username})"
                    text += f"   Ім'я: {name or 'Не вказано'}\n"
                text += f"   (Неможливо видалити)\n\n"
        
        # Показуємо інших адміністраторів (додані через бота)
        other_admins = [a for a in admins if a.telegram_id not in env_admin_ids]
        if other_admins:
            text += f"👤 Інші адміністратори ({len(other_admins)}):\n\n"
            keyboard = []
            for admin_user in other_admins:
                name = f"{admin_user.first_name or ''} {admin_user.last_name or ''}".strip()
                if admin_user.username:
                    name += f" (@{admin_user.username})"
                if not name:
                    name = f"ID: {admin_user.telegram_id}"
                
                text += f"• {name}\n"
                text += f"  ID: {admin_user.telegram_id}\n\n"
                
                keyboard.append([
                    InlineKeyboardButton(
                        f"🗑️ Видалити {name[:20]}",
                        callback_data=f"remove_admin_{admin_user.id}"
                    )
                ])
        else:
            text += "👤 Інших адміністраторів немає\n\n"
            keyboard = []
        
        keyboard.append([InlineKeyboardButton("➕ Додати адміністратора", callback_data="add_admin")])
        keyboard.append([InlineKeyboardButton("❌ Закрити", callback_data="cancel")])
        
        await update.callback_query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в show_admins: {e}")
        await update.callback_query.answer("❌ Помилка")
        return ConversationHandler.END
    finally:
        db.close()


async def receive_admin_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отримати Telegram ID для додавання адміністратора"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.message.reply_text("❌ У вас немає доступу")
            return ConversationHandler.END
        
        text = update.message.text.strip()
        
        # Перевіряємо чи це число
        try:
            telegram_id = int(text)
        except ValueError:
            await update.message.reply_text(
                "❌ Неправильний формат ID.\n\n"
                "ID має бути числом (наприклад: 123456789)\n"
                "Спробуйте ще раз:"
            )
            return WAITING_FOR_ADMIN_ID
        
        # Перевіряємо чи користувач вже адміністратор
        user = db.query(User).filter(User.telegram_id == telegram_id).first()
        
        if user:
            if user.role == UserRole.ADMIN:
                await update.message.reply_text(
                    f"ℹ️ Користувач з ID {telegram_id} вже є адміністратором."
                )
                keyboard = get_main_keyboard(admin)
                await update.message.reply_text("📋 Меню:", reply_markup=keyboard)
                return ConversationHandler.END
            
            # Оновлюємо роль
            user.role = UserRole.ADMIN
            db.commit()
            
            name = f"{user.first_name or ''} {user.last_name or ''}".strip()
            if user.username:
                name += f" (@{user.username})"
            if not name:
                name = f"ID: {user.telegram_id}"
            
            await update.message.reply_text(
                f"✅ Користувач {name} (ID: {telegram_id}) тепер адміністратор!\n\n"
                f"Він має доступ до всіх функцій адміністратора."
            )
        else:
            # Створюємо нового користувача як адміністратора
            # Спочатку потрібно отримати інформацію про користувача з Telegram
            try:
                from telegram import Bot
                bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
                tg_user = await bot.get_chat(telegram_id)
                
                new_admin = User(
                    telegram_id=telegram_id,
                    username=tg_user.username,
                    first_name=tg_user.first_name,
                    last_name=tg_user.last_name,
                    role=UserRole.ADMIN,
                    is_active=True
                )
                db.add(new_admin)
                db.commit()
                
                name = f"{tg_user.first_name or ''} {tg_user.last_name or ''}".strip()
                if tg_user.username:
                    name += f" (@{tg_user.username})"
                if not name:
                    name = f"ID: {telegram_id}"
                
                await update.message.reply_text(
                    f"✅ Користувач {name} (ID: {telegram_id}) додано як адміністратора!\n\n"
                    f"Він має доступ до всіх функцій адміністратора."
                )
                
                # Повідомляємо нового адміністратора
                try:
                    await bot.send_message(
                        chat_id=telegram_id,
                        text="🎉 Вас призначено адміністратором!\n\n"
                             "Тепер ви маєте доступ до всіх функцій адміністратора.\n"
                             "Натисніть /start для оновлення меню."
                    )
                except Exception:
                    pass  # Якщо не вдалося надіслати повідомлення
                    
            except Exception as e:
                logger.error(f"Помилка отримання інформації про користувача: {e}")
                await update.message.reply_text(
                    f"⚠️ Не вдалося отримати інформацію про користувача з ID {telegram_id}.\n\n"
                    f"Переконайтеся, що:\n"
                    f"1. Користувач вже писав боту хоча б раз\n"
                    f"2. ID правильний\n\n"
                    f"Спробуйте ще раз:"
                )
                return WAITING_FOR_ADMIN_ID
        
        keyboard = get_main_keyboard(admin)
        await update.message.reply_text("📋 Меню:", reply_markup=keyboard)
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в receive_admin_id: {e}")
        await update.message.reply_text("❌ Виникла помилка. Спробуйте ще раз:")
        return WAITING_FOR_ADMIN_ID
    finally:
        db.close()


async def remove_admin(update: Update, context: ContextTypes.DEFAULT_TYPE, admin_user_id: int):
    """Видалити адміністратора"""
    db = SessionLocal()
    try:
        admin = get_or_create_user(db, update.effective_user.id)
        if not is_admin(admin):
            await update.callback_query.answer("❌ У вас немає доступу")
            return ConversationHandler.END
        
        admin_to_remove = db.query(User).filter(User.id == admin_user_id).first()
        
        if not admin_to_remove:
            await update.callback_query.answer("❌ Адміністратор не знайдений")
            return ConversationHandler.END
        
        # Не можна видалити адмінів з .env
        env_admin_ids = get_all_admin_ids()
        if admin_to_remove.telegram_id in env_admin_ids:
            await update.callback_query.answer("❌ Неможливо видалити адміністратора з .env файлу")
            return ConversationHandler.END
        
        # Не можна видалити себе
        if admin_to_remove.id == admin.id:
            await update.callback_query.answer("❌ Ви не можете видалити себе")
            return ConversationHandler.END
        
        name = f"{admin_to_remove.first_name or ''} {admin_to_remove.last_name or ''}".strip()
        if admin_to_remove.username:
            name += f" (@{admin_to_remove.username})"
        if not name:
            name = f"ID: {admin_to_remove.telegram_id}"
        
        # Змінюємо роль на TENANT
        admin_to_remove.role = UserRole.TENANT
        db.commit()
        
        await update.callback_query.answer(f"✅ {name} більше не адміністратор")
        
        # Оновлюємо список адміністраторів
        await show_admins(update, context)
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Помилка в remove_admin: {e}")
        db.rollback()
        await update.callback_query.answer("❌ Помилка")
        return ConversationHandler.END
    finally:
        db.close()


async def show_bookings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показати бронювання"""
    db = SessionLocal()
    try:
        user = get_or_create_user(db, update.effective_user.id)
        if not is_admin(user):
            await update.message.reply_text("❌ У вас немає доступу")
            return
        
        from datetime import date
        from collections import defaultdict
        
        # Отримуємо всі активні квартири
        apartments = db.query(Apartment).filter(Apartment.is_active == True).order_by(Apartment.name).all()
        
        # Отримуємо всі бронювання (майбутні та поточні)
        all_bookings = db.query(Booking).filter(
            Booking.check_out >= date.today()
        ).order_by(Booking.check_in).all()
        
        # Групуємо бронювання по квартирах
        bookings_by_apartment = defaultdict(list)
        for booking in all_bookings:
            bookings_by_apartment[booking.apartment_id].append(booking)
        
        text = "📋 Бронювання:\n"
        has_any_bookings = False
        
        # Показуємо бронювання по кожній квартирі окремо
        for apartment in apartments:
            apartment_bookings = bookings_by_apartment.get(apartment.id, [])
            if not apartment_bookings:
                continue
            
            has_any_bookings = True
            text += f"\n<b>{apartment.name}</b>\n"
            
            for booking in apartment_bookings:
                # Визначаємо статус бронювання
                today = date.today()
                check_in_date = booking.check_in.date() if isinstance(booking.check_in, datetime) else booking.check_in
                check_out_date = booking.check_out.date() if isinstance(booking.check_out, datetime) else booking.check_out
                
                if check_in_date <= today < check_out_date:
                    # Поточне бронювання
                    days_left = (check_out_date - today).days
                    status = f"🟢 Поточне (залишилось: {days_left} дн.)"
                elif check_in_date > today:
                    # Майбутнє бронювання
                    days_until = (check_in_date - today).days
                    status = f"📅 Через: {days_until} дн."
                else:
                    status = "📅 Майбутнє"
                
                text += f"\n{status}\n"
                text += f"👤 {booking.guest_name or 'Не вказано'}\n"
                text += f"📅 {check_in_date.strftime('%d.%m.%Y')} - {check_out_date.strftime('%d.%m.%Y')}\n"
                if booking.total_amount:
                    text += f"💰 {booking.total_amount:.2f} грн\n"
        
        if not has_any_bookings:
            text += "\n✅ Немає активних бронювань\n\n"
            text += "💡 Для синхронізації з Booking.com:\n"
            text += "1. Отримайте ICS календар з Extranet\n"
            text += "2. Додайте URL в .env файл\n"
            text += "3. Перезапустіть worker та beat\n"
            text += "4. Синхронізація відбувається автоматично кожні 6 годин"
        
        await update.message.reply_text(text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Помилка в show_bookings: {e}")
        await update.message.reply_text("❌ Виникла помилка при отриманні бронювань")
    finally:
        db.close()


def main():
    """Головна функція для запуску бота"""
    # Ініціалізуємо БД
    init_db()
    
    # Створюємо додаток
    application = Application.builder().token(settings.TELEGRAM_BOT_TOKEN).build()
    
    # Додаємо обробники команд
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("menu", start))  # Оновлення меню
    application.add_handler(CommandHandler("cancel", cancel_transaction))  # Скасування операції
    
    # Conversation handler для транзакцій
    transaction_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(button_callback, pattern="^(income_apt_|expense_apt_)")
        ],
        states={
            WAITING_FOR_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_amount),
                CommandHandler("cancel", cancel_transaction)
            ],
            WAITING_FOR_DESCRIPTION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_description),
                CommandHandler("cancel", cancel_transaction)
            ],
        },
        fallbacks=[
            CallbackQueryHandler(button_callback, pattern="^cancel$"),
            CommandHandler("cancel", cancel_transaction)
        ],
    )
    
    # Conversation handler для відповідей мешканцям
    reply_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(button_callback, pattern="^reply_msg_")
        ],
        states={
            WAITING_FOR_TENANT_MESSAGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, reply_to_tenant)],
        },
        fallbacks=[],
    )
    
    # Conversation handler для призначення квартир з датами
    assignment_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(button_callback, pattern="^assign_apt_.*_to_")
        ],
        states={
            WAITING_FOR_CHECK_IN_DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_check_in_date)],
            WAITING_FOR_CHECK_OUT_DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_check_out_date)],
            WAITING_FOR_DAILY_RATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_daily_rate)],
        },
        fallbacks=[CallbackQueryHandler(button_callback, pattern="^cancel$")],
    )
    
    # Conversation handler для редагування дат призначень
    edit_assignment_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(button_callback, pattern="^(edit_checkin_|edit_checkout_)")
        ],
        states={
            WAITING_FOR_EDIT_CHECK_IN: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_edit_check_in),
                CommandHandler("cancel", cancel_transaction)
            ],
            WAITING_FOR_EDIT_CHECK_OUT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_edit_check_out),
                CommandHandler("cancel", cancel_transaction)
            ],
        },
        fallbacks=[
            CallbackQueryHandler(button_callback, pattern="^cancel$"),
            CommandHandler("cancel", cancel_transaction)
        ],
    )
    
    # Conversation handler для додавання адміністраторів
    async def add_admin_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Вхід в процес додавання адміністратора"""
        query = update.callback_query
        await query.answer()
        await query.edit_message_text(
            "👤 Введіть Telegram ID користувача, якого хочете зробити адміністратором:\n\n"
            "💡 Щоб дізнатися ID користувача:\n"
            "1. Попросіть користувача написати боту @userinfobot\n"
            "2. Або використайте @getidsbot\n"
            "3. ID - це число (наприклад: 123456789)\n\n"
            "Або натисніть /cancel для скасування"
        )
        return WAITING_FOR_ADMIN_ID
    
    admin_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(add_admin_entry, pattern="^add_admin$")
        ],
        states={
            WAITING_FOR_ADMIN_ID: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_admin_id),
                CommandHandler("cancel", cancel_transaction)
            ],
        },
        fallbacks=[
            CallbackQueryHandler(button_callback, pattern="^cancel$"),
            CommandHandler("cancel", cancel_transaction)
        ],
    )
    
    application.add_handler(transaction_conv)
    application.add_handler(reply_conv)
    application.add_handler(assignment_conv)
    application.add_handler(edit_assignment_conv)
    application.add_handler(admin_conv)
    application.add_handler(CallbackQueryHandler(button_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    
    # Запускаємо бота
    logger.info("Бот запущено!")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
