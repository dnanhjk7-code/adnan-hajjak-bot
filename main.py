

import os
import sqlite3
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ContextTypes
)

logging.basicConfig(level=logging.INFO)

TOKEN = os.getenv("BOT_TOKEN")

db = sqlite3.connect("players.db", check_same_thread=False)
db.execute("""
CREATE TABLE IF NOT EXISTS players (
    user_id INTEGER PRIMARY KEY,
    name TEXT,
    points INTEGER DEFAULT 0
)
""")
db.commit()

def get_points(user_id):
    row = db.execute(
        "SELECT points FROM players WHERE user_id=?",
        (user_id,)
    ).fetchone()
    return row[0] if row else 0

def register(user):
    db.execute(
        "INSERT OR IGNORE INTO players (user_id, name) VALUES (?, ?)",
        (user.id, user.first_name)
    )
    db.commit()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    register(user)

    keyboard = [
        [InlineKeyboardButton("🎮 الألعاب", callback_data="games")],
        [InlineKeyboardButton("🪙 رصيدي من النقاط", callback_data="points")],
        [InlineKeyboardButton("❓ مسابقة المعلومات", callback_data="quiz")]
    ]

    await update.message.reply_text(
        f"أهلاً {user.first_name} في بوت عدنان حجك للألعاب! 🎉\n\n"
        "العب واجمع النقاط الافتراضية واستمتع بالمسابقات.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    register(query.from_user)

    if query.data == "points":
        await query.edit_message_text(
            f"🪙 رصيدك الحالي: {get_points(user_id)} نقطة"
        )

    elif query.data == "games":
        keyboard = [
            [InlineKeyboardButton("❓ أسئلة عامة", callback_data="quiz")],
            [InlineKeyboardButton("🔙 القائمة", callback_data="home")]
        ]
        await query.edit_message_text(
            "🎮 اختر لعبتك:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif query.data == "quiz":
        context.user_data["answer"] = "paris"
        keyboard = [
            [InlineKeyboardButton("باريس", callback_data="answer_paris")],
            [InlineKeyboardButton("لندن", callback_data="answer_london")],
            [InlineKeyboardButton("روما", callback_data="answer_rome")]
        ]
        await query.edit_message_text(
            "❓ ما عاصمة فرنسا؟",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif query.data.startswith("answer_"):
        if query.data == "answer_paris":
            db.execute(
                "UPDATE players SET points = points + 10 WHERE user_id=?",
                (user_id,)
            )
            db.commit()
            result = "✅ إجابة صحيحة! ربحت 10 نقاط."
        else:
            result = "❌ إجابة غير صحيحة. حاول مرة ثانية."

        await query.edit_message_text(result)

    elif query.data == "home":
        await query.edit_message_text(
            "أرسل /start لفتح القائمة الرئيسية."
        )

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    register(update.effective_user)
    await update.message.reply_text(
        f"🪙 نقاطك: {get_points(update.effective_user.id)}"
    )

def main():
    if not TOKEN:
        raise ValueError("BOT_TOKEN is missing")

    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("points", balance))
    app.add_handler(CallbackQueryHandler(buttons))
    print("Adnan Hajjak Bot is running!")
    app.run_polling()

if __name__ == "__main__":
    main()
