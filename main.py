
import os
import sqlite3
import logging
import time

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

logging.basicConfig(level=logging.INFO)
TOKEN = os.getenv("BOT_TOKEN")

db = sqlite3.connect("players.db", check_same_thread=False)
db.execute("""
CREATE TABLE IF NOT EXISTS players (
    user_id INTEGER PRIMARY KEY,
    name TEXT,
    points INTEGER DEFAULT 0,
    started_at INTEGER DEFAULT 0
)
""")
db.commit()

GAME_SECONDS = 30 * 60

def register(user):
    db.execute(
        "INSERT OR IGNORE INTO players (user_id, name, points, started_at) VALUES (?, ?, 0, ?)",
        (user.id, user.first_name, int(time.time()))
    )
    db.commit()

def get_player(user_id):
    return db.execute(
        "SELECT points, started_at FROM players WHERE user_id=?",
        (user_id,)
    ).fetchone()

def remaining(user_id):
    player = get_player(user_id)
    if not player:
        return 0
    return max(0, GAME_SECONDS - (int(time.time()) - player[1]))

def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎮 الألعاب", callback_data="games")],
        [InlineKeyboardButton("🪙 رصيدي", callback_data="points")],
        [InlineKeyboardButton("⏱️ وقت اللعب", callback_data="time")],
        [InlineKeyboardButton("❓ مسابقة المعلومات", callback_data="quiz")]
    ])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    register(user)
    await update.message.reply_text(
        f"أهلاً {user.first_name} في بوت عدنان حجك للألعاب! 🎉\n"
        "لديك 30 دقيقة لعب مجانية، ونقاطك افتراضية داخل البوت.",
        reply_markup=main_menu()
    )

async def points(update: Update, context: ContextTypes.DEFAULT_TYPE):
    register(update.effective_user)
    player = get_player(update.effective_user.id)
    await update.message.reply_text(f"🪙 رصيدك: {player[0]} نقطة")

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    register(user)
    user_id = user.id

    if query.data == "home":
        await query.edit_message_text("القائمة الرئيسية:", reply_markup=main_menu())

    elif query.data == "points":
        player = get_player(user_id)
        await query.edit_message_text(f"🪙 رصيدك: {player[0]} نقطة")

    elif query.data == "time":
        seconds = remaining(user_id)
        if seconds:
            await query.edit_message_text(
                f"⏱️ الوقت المتبقي: {seconds // 60} دقيقة و{seconds % 60} ثانية",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 القائمة", callback_data="home")]
                ])
            )
        else:
            await query.edit_message_text(
                "انتهى وقت اللعب المجاني. يمكنك العودة لاحقاً.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 القائمة", callback_data="home")]
                ])
            )

    elif query.data == "games":
        if remaining(user_id) <= 0:
            await query.edit_message_text("انتهى وقت اللعب المجاني.")
            return
        await query.edit_message_text(
            "🎮 اختر لعبة:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❓ سؤال عام", callback_data="quiz")],
                [InlineKeyboardButton("🔙 القائمة", callback_data="home")]
            ])
        )

    elif query.data == "quiz":
        if remaining(user_id) <= 0:
            await query.edit_message_text("انتهى وقت اللعب المجاني.")
            return
        context.user_data["quiz_answered"] = False
        await query.edit_message_text(
            "❓ ما عاصمة فرنسا؟",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("باريس", callback_data="answer_paris")],
                [InlineKeyboardButton("لندن", callback_data="answer_london")],
                [InlineKeyboardButton("روما", callback_data="answer_rome")]
            ])
        )

    elif query.data.startswith("answer_"):
        if remaining(user_id) <= 0:
            await query.edit_message_text("انتهى وقت اللعب.")
            return

        if context.user_data.get("quiz_answered"):
            await query.edit_message_text("لقد أجبت عن هذا السؤال سابقاً.")
            return

        context.user_data["quiz_answered"] = True

        if query.data == "answer_paris":
            db.execute(
                "UPDATE players SET points = points + 10 WHERE user_id=?",
                (user_id,)
            )
            db.commit()
            result = "✅ إجابة صحيحة! ربحت 10 نقاط."
        else:
            result = "❌ إجابة غير صحيحة."

        await query.edit_message_text(
            result,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 القائمة", callback_data="home")]
            ])
        )

async def main():
    if not TOKEN:
        raise ValueError("BOT_TOKEN is missing")

    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("points", points))
    app.add_handler(CallbackQueryHandler(buttons))

    logging.info("Adnan Hajjak Bot is running!")
    await app.initialize()
    await app.start()
    await app.updater.start_polling()
    await app.updater.wait_for_stop()

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
