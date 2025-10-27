import asyncio, re
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters, CallbackQueryHandler, \
    ConversationHandler
from config import get_settings
from tasks import record_income, record_expense, report_period
from db import get_last_bookings
from qr import make_qr_png_bytes

settings = get_settings()
(CHOOSING, ADD_INCOME_APT, ADD_INCOME_AMOUNT, ADD_INCOME_NOTE, ADD_EXP_APT, ADD_EXP_AMOUNT, ADD_EXP_NOTE) = range(7)


def is_allowed(chat_id: int) -> bool:
    if not settings.BOT_ALLOWED_CHAT_IDS: return True
    return chat_id in {int(x.strip()) for x in settings.BOT_ALLOWED_CHAT_IDS.split(',') if x.strip()}


def main_menu():
    kb = [[InlineKeyboardButton("📊 Статистика", callback_data="stats_menu"),
           InlineKeyboardButton("🗂 Останні бронювання", callback_data="last_bookings")],
          [InlineKeyboardButton("💰 Дохід", callback_data="income_menu"),
           InlineKeyboardButton("💸 Витрати", callback_data="expense_menu")],
          [InlineKeyboardButton("🏠 Чати гостей (QR)", callback_data="guest_chats")]]
    return InlineKeyboardMarkup(kb)


def stats_menu_kb():
    return InlineKeyboardMarkup([[InlineKeyboardButton("Тиждень", callback_data="stats_week"),
                                  InlineKeyboardButton("Місяць", callback_data="stats_month")],
                                 [InlineKeyboardButton("⬅️ Назад", callback_data="back_home")]])


def income_menu_kb():
    return InlineKeyboardMarkup([[InlineKeyboardButton("Додати дохід", callback_data="income_add"),
                                  InlineKeyboardButton("Звіт місяць", callback_data="income_month")],
                                 [InlineKeyboardButton("⬅️ Назад", callback_data="back_home")]])


def expense_menu_kb():
    return InlineKeyboardMarkup([[InlineKeyboardButton("Додати витрату", callback_data="expense_add"),
                                  InlineKeyboardButton("Звіт місяць", callback_data="expense_month")],
                                 [InlineKeyboardButton("⬅️ Назад", callback_data="back_home")]])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message and not is_allowed(update.effective_chat.id): return
    await (update.message or update.callback_query).reply_text("Вітаю! Оберіть дію:", reply_markup=main_menu())


async def button_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query;
    await q.answer()
    if not is_allowed(q.message.chat_id): return
    data = q.data
    if data == "stats_menu":
        await q.edit_message_text("Статистика:", reply_markup=stats_menu_kb())
    elif data == "income_menu":
        await q.edit_message_text("Дохід:", reply_markup=income_menu_kb())
    elif data == "expense_menu":
        await q.edit_message_text("Витрати:", reply_markup=expense_menu_kb())
    elif data == "last_bookings":
        items = get_last_bookings(5)
        if not items:
            await q.edit_message_text("Немає бронювань.", reply_markup=main_menu())
        else:
            lines = ["Останні бронювання:"] + [
                f"• {b['apartment']}: {b['checkin']} → {b['checkout']}, {b['days']} дн., {b.get('guest') or '-'}" for b
                in items]
            await q.edit_message_text("\n".join(lines), reply_markup=main_menu())
    elif data == "stats_week":
        res = await asyncio.get_running_loop().run_in_executor(None,
                                                               lambda: report_period.delay("week").get(timeout=20))
        await q.edit_message_text(res["text"], reply_markup=stats_menu_kb(), parse_mode="Markdown")
    elif data == "stats_month":
        res = await asyncio.get_running_loop().run_in_executor(None,
                                                               lambda: report_period.delay("month").get(timeout=20))
        await q.edit_message_text(res["text"], reply_markup=stats_menu_kb(), parse_mode="Markdown")
    elif data == "income_add":
        await q.edit_message_text("Вкажіть квартиру (наприклад: Apartment-1):")
        return ADD_INCOME_APT
    elif data == "expense_add":
        await q.edit_message_text("Вкажіть квартиру (наприклад: Apartment-1):")
        return ADD_EXP_APT
    elif data == "income_month":
        res = await asyncio.get_running_loop().run_in_executor(None,
                                                               lambda: report_period.delay("month").get(timeout=20))
        await q.edit_message_text(res["text"], reply_markup=income_menu_kb(), parse_mode="Markdown")
    elif data == "expense_month":
        res = await asyncio.get_running_loop().run_in_executor(None,
                                                               lambda: report_period.delay("month").get(timeout=20))
        await q.edit_message_text(res["text"], reply_markup=expense_menu_kb(), parse_mode="Markdown")
    elif data == "guest_chats":
        rows = []
        for i in range(1, 5):
            url = getattr(settings, f"APT{i}_INVITE_LINK", None)
            if url: rows.append((i, url))
        if not rows:
            await q.edit_message_text("Немає налаштованих посилань. Додайте APT*_INVITE_LINK у .env",
                                      reply_markup=main_menu())
        else:
            await q.edit_message_text("Надсилаю QR-коди в окремих повідомленнях…", reply_markup=main_menu())
            for i, url in rows:
                png = make_qr_png_bytes(url)
                await q.message.reply_photo(InputFile(bytes(png), filename=f"apt{i}.png"),
                                            caption=f"Apartment {i} — чат гостей\n{url}")
    elif data == "back_home":
        await q.edit_message_text("Головне меню:", reply_markup=main_menu())
    return ConversationHandler.END


async def income_apt(update, context):
    context.user_data["income_apartment"] = update.message.text.strip();
    await update.message.reply_text("Сума, грн:");
    return ADD_INCOME_AMOUNT


async def income_amount(update, context):
    try:
        amt = float(update.message.text.replace(',', '.'))
    except ValueError:
        await update.message.reply_text("Введіть число, напр. 1500");
        return ADD_INCOME_AMOUNT
    context.user_data["income_amount"] = amt;
    await update.message.reply_text("Коментар (опціонально) або -");
    return ADD_INCOME_NOTE


async def income_note(update, context):
    apt = context.user_data.get("income_apartment");
    amt = context.user_data.get("income_amount");
    note = None if update.message.text.strip() == "-" else update.message.text.strip()
    await asyncio.get_running_loop().run_in_executor(None, lambda: record_income.delay(apt, amt, note).get(timeout=20))
    await update.message.reply_text("Збережено ✅", reply_markup=main_menu());
    context.user_data.clear();
    return ConversationHandler.END


async def exp_apt(update, context):
    context.user_data["expense_apartment"] = update.message.text.strip();
    await update.message.reply_text("Сума, грн:");
    return ADD_EXP_AMOUNT


async def exp_amount(update, context):
    try:
        amt = float(update.message.text.replace(',', '.'))
    except ValueError:
        await update.message.reply_text("Введіть число, напр. 400");
        return ADD_EXP_AMOUNT
    context.user_data["expense_amount"] = amt;
    await update.message.reply_text("Коментар (опціонально) або -");
    return ADD_EXP_NOTE


async def exp_note(update, context):
    apt = context.user_data.get("expense_apartment");
    amt = context.user_data.get("expense_amount");
    note = None if update.message.text.strip() == "-" else update.message.text.strip()
    await asyncio.get_running_loop().run_in_executor(None, lambda: record_expense.delay(apt, amt, note).get(timeout=20))
    await update.message.reply_text("Збережено ✅", reply_markup=main_menu());
    context.user_data.clear();
    return ConversationHandler.END


async def start_cmd(update, context): await start(update, context)


def build_app():
    app = Application.builder().token(settings.TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CallbackQueryHandler(button_router))
    app.add_handler(ConversationHandler(entry_points=[CallbackQueryHandler(button_router, pattern="^income_add$")],
                                        states={1: [MessageHandler(filters.TEXT & ~filters.COMMAND, income_apt)],
                                                2: [MessageHandler(filters.TEXT & ~filters.COMMAND, income_amount)],
                                                3: [MessageHandler(filters.TEXT & ~filters.COMMAND, income_note)]},
                                        fallbacks=[CommandHandler("start", start_cmd)],
                                        map_to_parent={ConversationHandler.END: ConversationHandler.END}))
    app.add_handler(ConversationHandler(entry_points=[CallbackQueryHandler(button_router, pattern="^expense_add$")],
                                        states={4: [MessageHandler(filters.TEXT & ~filters.COMMAND, exp_apt)],
                                                5: [MessageHandler(filters.TEXT & ~filters.COMMAND, exp_amount)],
                                                6: [MessageHandler(filters.TEXT & ~filters.COMMAND, exp_note)]},
                                        fallbacks=[CommandHandler("start", start_cmd)],
                                        map_to_parent={ConversationHandler.END: ConversationHandler.END}))
    return app


async def run_bot():
    app = build_app()
    await app.initialize()
    await app.start()
    print("Telegram bot started (polling).")
    try:
        await app.updater.start_polling()
        await asyncio.Event().wait()
    finally:
        await app.stop();
        await app.shutdown()


if __name__ == "__main__":
    import asyncio

    asyncio.run(run_bot())
