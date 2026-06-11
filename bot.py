import os
import json
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes, ConversationHandler

logging.basicConfig(level=logging.INFO)

TOKEN = os.environ.get("BOT_TOKEN")

# Storage file
DATA_FILE = "wardrobe.json"

def load_data(user_id):
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get(str(user_id), [])
    except:
        return []

def save_data(user_id, items):
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except:
        data = {}
    data[str(user_id)] = items
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

CATS = [
    "Толстовки/Зипки", "Свитера и кофты", "Футболки",
    "Топы и корсеты", "Лонгсливы", "Рубашки",
    "Пиджаки/Жилеты", "Юбки", "Платья", "Шорты",
    "Лосины", "Джинсы", "Штаны", "Верхняя одежда",
    "Обувь", "Аксессуары", "Спорт/Танцы/Катание",
    "Пляж/Купальники", "Другое"
]

STATS = {
    "wear":    ("✅", "Ношу"),
    "pause":   ("⏸️", "Пауза"),
    "archive": ("📦", "В архив"),
    "sell":    ("💸", "Продать"),
    "trash":   ("🗑️", "Выбросить"),
    "maybe":   ("❓", "Под вопросом"),
}

CTXS = ["Работа", "Город", "Пляж/ЛА", "Природа/Спорт", "Танцы/Катание", "Вечер/Клуб"]

# States
WAIT_PHOTO, WAIT_NAME, WAIT_CAT, WAIT_STAT, WAIT_CTX, WAIT_NOTE = range(6)

pending = {}  # user_id -> item dict

def main_keyboard():
    return ReplyKeyboardMarkup([
        ["➕ Добавить вещь"],
        ["📋 Мой список", "📊 Итог"],
        ["💸 На продажу"]
    ], resize_keyboard=True)

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👗 *Разбор гардероба*\n\nПривет! Я помогу тебе разобрать гардероб.\nВыбери действие:",
        parse_mode="Markdown",
        reply_markup=main_keyboard()
    )

async def handle_message(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "➕ Добавить вещь":
        await add_start(update, ctx)
    elif text == "📋 Мой список":
        await show_list(update, ctx)
    elif text == "📊 Итог":
        await show_summary(update, ctx)
    elif text == "💸 На продажу":
        await show_sell(update, ctx)

async def add_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    pending[uid] = {}
    await update.message.reply_text(
        "📷 Отправь фото вещи (или напиши /skip чтобы пропустить):",
        reply_markup=ReplyKeyboardMarkup([["/skip"]], resize_keyboard=True)
    )
    return WAIT_PHOTO

async def got_photo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    photo = update.message.photo[-1]
    pending[uid]["photo_id"] = photo.file_id
    await update.message.reply_text("✏️ Введи название вещи (или /skip):")
    return WAIT_NAME

async def skip_photo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    pending[uid]["photo_id"] = None
    await update.message.reply_text("✏️ Введи название вещи (или /skip):")
    return WAIT_NAME

async def got_name(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text
    pending[uid]["name"] = "" if text == "/skip" else text
    
    keyboard = []
    row = []
    for i, cat in enumerate(CATS):
        row.append(InlineKeyboardButton(cat, callback_data=f"cat:{cat}"))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    
    await update.message.reply_text("📁 Выбери категорию:", reply_markup=InlineKeyboardMarkup(keyboard))
    return WAIT_CAT

async def got_cat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    cat = query.data.split(":", 1)[1]
    pending[uid]["category"] = cat
    
    keyboard = [[InlineKeyboardButton(f"{e} {l}", callback_data=f"stat:{sid}")] 
                for sid, (e, l) in STATS.items()]
    
    await query.edit_message_text("🏷️ Выбери статус:", reply_markup=InlineKeyboardMarkup(keyboard))
    return WAIT_STAT

async def got_stat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    stat = query.data.split(":", 1)[1]
    pending[uid]["status"] = stat
    pending[uid]["contexts"] = []
    
    keyboard = [[InlineKeyboardButton(c, callback_data=f"ctx:{c}")] for c in CTXS]
    keyboard.append([InlineKeyboardButton("✅ Готово", callback_data="ctx:done")])
    
    await query.edit_message_text("🎯 Для чего эта вещь? (можно несколько, потом нажми Готово):", 
                                   reply_markup=InlineKeyboardMarkup(keyboard))
    return WAIT_CTX

async def got_ctx(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    val = query.data.split(":", 1)[1]
    
    if val == "done":
        await query.edit_message_text("📝 Напиши заметку (или /skip):")
        return WAIT_NOTE
    
    ctxs = pending[uid].get("contexts", [])
    if val in ctxs:
        ctxs.remove(val)
    else:
        ctxs.append(val)
    pending[uid]["contexts"] = ctxs
    
    keyboard = []
    for c in CTXS:
        label = f"✓ {c}" if c in ctxs else c
        keyboard.append([InlineKeyboardButton(label, callback_data=f"ctx:{c}")])
    keyboard.append([InlineKeyboardButton("✅ Готово", callback_data="ctx:done")])
    
    await query.edit_message_text(
        f"🎯 Выбрано: {', '.join(ctxs) if ctxs else 'ничего'}\nДобавь ещё или нажми Готово:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return WAIT_CTX

async def got_note(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text
    pending[uid]["note"] = "" if text == "/skip" else text
    pending[uid]["id"] = int(__import__("time").time() * 1000)
    
    items = load_data(uid)
    items.append(pending[uid].copy())
    save_data(uid, items)
    
    item = pending[uid]
    stat = STATS.get(item["status"], ("", ""))
    
    await update.message.reply_text(
        f"✅ Сохранено!\n\n"
        f"{'📷 Фото: есть' if item.get('photo_id') else ''}\n"
        f"{'📌 ' + item['name'] if item.get('name') else ''}\n"
        f"📁 {item['category']}\n"
        f"{stat[0]} {stat[1]}\n"
        f"{'🎯 ' + ', '.join(item['contexts']) if item.get('contexts') else ''}",
        reply_markup=main_keyboard()
    )
    del pending[uid]
    return ConversationHandler.END

async def cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in pending:
        del pending[uid]
    await update.message.reply_text("Отменено.", reply_markup=main_keyboard())
    return ConversationHandler.END

async def show_list(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    items = load_data(uid)
    if not items:
        await update.message.reply_text("Список пуст. Добавь первую вещь!", reply_markup=main_keyboard())
        return
    
    text = f"👗 *Твой гардероб* ({len(items)} вещей)\n\n"
    for it in items[-20:]:  # last 20
        stat = STATS.get(it.get("status", ""), ("", ""))
        name = it.get("name") or it.get("category", "")
        text += f"{stat[0]} {name} — _{it.get('category', '')}_\n"
    
    if len(items) > 20:
        text += f"\n_...и ещё {len(items)-20} вещей_"
    
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=main_keyboard())

async def show_summary(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    items = load_data(uid)
    if not items:
        await update.message.reply_text("Список пуст!", reply_markup=main_keyboard())
        return
    
    text = f"📊 *Итог: {len(items)} вещей*\n\n"
    for sid, (emoji, label) in STATS.items():
        these = [it for it in items if it.get("status") == sid]
        if these:
            text += f"{emoji} *{label}*: {len(these)}\n"
            names = ", ".join([it.get("name") or it.get("category","") for it in these[:5]])
            text += f"_{names}_\n\n"
    
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=main_keyboard())

async def show_sell(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    items = load_data(uid)
    to_sell = [it for it in items if it.get("status") == "sell"]
    
    if not to_sell:
        await update.message.reply_text("Вещей на продажу пока нет.", reply_markup=main_keyboard())
        return
    
    text = f"💸 *На продажу* ({len(to_sell)} вещей):\n\n"
    for it in to_sell:
        name = it.get("name") or it.get("category", "")
        note = it.get("note", "")
        text += f"• {name}"
        if note:
            text += f" — _{note}_"
        text += "\n"
    
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=main_keyboard())

def main():
    app = Application.builder().token(TOKEN).build()
    
    conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("➕ Добавить вещь"), add_start)],
        states={
            WAIT_PHOTO: [
                MessageHandler(filters.PHOTO, got_photo),
                CommandHandler("skip", skip_photo),
            ],
            WAIT_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_name),
                        CommandHandler("skip", got_name)],
            WAIT_CAT:  [CallbackQueryHandler(got_cat, pattern="^cat:")],
            WAIT_STAT: [CallbackQueryHandler(got_stat, pattern="^stat:")],
            WAIT_CTX:  [CallbackQueryHandler(got_ctx, pattern="^ctx:")],
            WAIT_NOTE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_note),
                        CommandHandler("skip", got_note)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    print("Bot started!")
    app.run_polling()

if __name__ == "__main__":
    main()
