
import os
import random
import sqlite3
import logging
import time

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import InvalidToken, TelegramError
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

logging.basicConfig(level=logging.INFO)
# httpx يطبع رابط الطلب كاملاً، وفيه التوكن
logging.getLogger("httpx").setLevel(logging.WARNING)
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = os.getenv("ADMIN_ID", "").strip()
RENEW_PRICE = "500 ليرة جديدة"

DB_PATH = os.path.join(os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "."), "players.db")
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute("""
CREATE TABLE IF NOT EXISTS players (
    user_id INTEGER PRIMARY KEY,
    name TEXT,
    points INTEGER DEFAULT 0,
    started_at INTEGER DEFAULT 0
)
""")
db.execute("""
CREATE TABLE IF NOT EXISTS renewals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    status TEXT DEFAULT 'pending'
)
""")
db.execute("""
CREATE TABLE IF NOT EXISTS solved (
    user_id INTEGER,
    question INTEGER,
    PRIMARY KEY (user_id, question)
)
""")
db.commit()

GAME_SECONDS = 30 * 60

# (السؤال، الخيارات، رقم الإجابة الصحيحة). أضف الأسئلة الجديدة في آخر القائمة.
QUESTIONS = [
    ("ما عاصمة فرنسا؟", ["باريس", "لندن", "روما"], 0),
    ("كم عدد قارات العالم؟", ["خمس", "سبع", "تسع"], 1),
    ("ما أكبر كوكب في المجموعة الشمسية؟", ["المريخ", "الأرض", "المشتري"], 2),
    ("ما عاصمة اليابان؟", ["طوكيو", "بكين", "سيول"], 0),
    ("كم ضلعاً للمسدس؟", ["خمسة", "ستة", "ثمانية"], 1),
]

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

def add_time(user_id):
    # يضيف 30 دقيقة فوق الوقت المتبقي
    db.execute(
        "UPDATE players SET started_at=? WHERE user_id=?",
        (int(time.time()) + remaining(user_id), user_id)
    )

def time_over_text():
    return f"⌛ انتهى وقت اللعب. لتجديد 30 دقيقة ادفع {RENEW_PRICE}، ثم اضغط «دفعت»."

def renew_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💳 دفعت، جدد وقتي", callback_data="renew")],
        [InlineKeyboardButton("🔙 القائمة", callback_data="home")]
    ])

async def request_renewal(query, context):
    user = query.from_user
    if not ADMIN_ID:
        await query.edit_message_text("التجديد غير متاح حالياً. تواصل مع صاحب البوت.")
        return

    pending = db.execute(
        "SELECT id FROM renewals WHERE user_id=? AND status='pending'",
        (user.id,)
    ).fetchone()
    if pending:
        request_id = pending[0]
    else:
        request_id = db.execute(
            "INSERT INTO renewals (user_id) VALUES (?)", (user.id,)
        ).lastrowid
        db.commit()

    username = f"@{user.username}" if user.username else "بدون معرف"
    try:
        await context.bot.send_message(
            int(ADMIN_ID),
            f"💳 طلب تجديد #{request_id}\n"
            f"الزبون: {user.first_name} ({username})\n"
            f"الرقم: {user.id}\n"
            f"المبلغ: {RENEW_PRICE}\n"
            "وافق فقط بعد ما يوصلك المبلغ.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ وصل المبلغ", callback_data=f"approve_{request_id}"),
                InlineKeyboardButton("❌ رفض", callback_data=f"reject_{request_id}")
            ]])
        )
    except (TelegramError, ValueError):
        logging.warning("Could not send the renewal request to ADMIN_ID")
        await query.edit_message_text(
            "تعذر إرسال الطلب. تواصل مع صاحب البوت.", reply_markup=renew_menu()
        )
        return

    await query.edit_message_text("⏳ وصل طلبك. سيتجدد وقتك بعد تأكيد الدفع.")

async def decide_renewal(query, context):
    if str(query.from_user.id) != ADMIN_ID:
        return

    action, request_id = query.data.split("_")
    row = db.execute(
        "SELECT user_id FROM renewals WHERE id=? AND status='pending'",
        (int(request_id),)
    ).fetchone()
    if not row:
        await query.edit_message_text("تمت معالجة هذا الطلب سابقاً.")
        return

    customer_id = row[0]
    approved = action == "approve"
    db.execute(
        "UPDATE renewals SET status=? WHERE id=?",
        ("approved" if approved else "rejected", int(request_id))
    )
    if approved:
        add_time(customer_id)
    db.commit()

    await query.edit_message_text(
        f"{'✅ تم تجديد' if approved else '❌ تم رفض'} الطلب #{request_id}"
    )
    try:
        if approved:
            await context.bot.send_message(
                customer_id, "✅ تم تأكيد الدفع وأضيفت 30 دقيقة.",
                reply_markup=main_menu()
            )
        else:
            await context.bot.send_message(
                customer_id, "❌ لم يتم تأكيد الدفع. تواصل مع صاحب البوت."
            )
    except TelegramError:
        logging.warning("Could not notify the customer about the renewal")

async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(f"رقمك: {update.effective_user.id}")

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
    seconds = remaining(user.id)
    if seconds:
        status = f"المتبقي من وقت لعبك: {-(-seconds // 60)} دقيقة."
    else:
        status = time_over_text()
    await update.effective_message.reply_text(
        f"أهلاً {user.first_name} في بوت عدنان حجك للألعاب! 🎉\n"
        f"{status}\nنقاطك افتراضية داخل البوت.",
        reply_markup=main_menu() if seconds else renew_menu()
    )

async def points(update: Update, context: ContextTypes.DEFAULT_TYPE):
    register(update.effective_user)
    player = get_player(update.effective_user.id)
    await update.effective_message.reply_text(f"🪙 رصيدك: {player[0]} نقطة")

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    register(user)
    user_id = user.id

    if query.data == "renew":
        await request_renewal(query, context)

    elif query.data.startswith(("approve_", "reject_")):
        await decide_renewal(query, context)

    elif query.data == "home":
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
            await query.edit_message_text(time_over_text(), reply_markup=renew_menu())

    elif query.data == "games":
        if remaining(user_id) <= 0:
            await query.edit_message_text(time_over_text(), reply_markup=renew_menu())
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
            await query.edit_message_text(time_over_text(), reply_markup=renew_menu())
            return
        solved = {row[0] for row in db.execute(
            "SELECT question FROM solved WHERE user_id=?", (user_id,)
        )}
        unsolved = [i for i in range(len(QUESTIONS)) if i not in solved]
        if not unsolved:
            await query.edit_message_text(
                "🏆 أجبت عن كل الأسئلة!",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 القائمة", callback_data="home")]
                ])
            )
            return

        number = random.choice(unsolved)
        text, options, _ = QUESTIONS[number]
        await query.edit_message_text(
            f"❓ {text}",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(option, callback_data=f"answer_{number}_{i}")]
                for i, option in enumerate(options)
            ])
        )

    elif query.data.startswith("answer_"):
        if remaining(user_id) <= 0:
            await query.edit_message_text(time_over_text(), reply_markup=renew_menu())
            return

        _, number, choice = query.data.split("_")
        number = int(number)

        if int(choice) != QUESTIONS[number][2]:
            result = "❌ إجابة غير صحيحة."
        else:
            # النقاط تُمنح مرة واحدة لكل سؤال
            first_time = db.execute(
                "INSERT OR IGNORE INTO solved (user_id, question) VALUES (?, ?)",
                (user_id, number)
            ).rowcount
            if first_time:
                db.execute(
                    "UPDATE players SET points = points + 10 WHERE user_id=?",
                    (user_id,)
                )
                result = "✅ إجابة صحيحة! ربحت 10 نقاط."
            else:
                result = "لقد أجبت عن هذا السؤال سابقاً."
            db.commit()

        await query.edit_message_text(
            result,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❓ سؤال آخر", callback_data="quiz")],
                [InlineKeyboardButton("🔙 القائمة", callback_data="home")]
            ])
        )

def main():
    if not TOKEN:
        raise SystemExit("BOT_TOKEN is missing")

    try:
        app = Application.builder().token(TOKEN).build()
        app.add_handler(CommandHandler("start", start))
        app.add_handler(CommandHandler("points", points))
        app.add_handler(CommandHandler("myid", myid))
        app.add_handler(CallbackQueryHandler(buttons))
        logging.info("Adnan Hajjak Bot is starting (BOT_TOKEN is set)")
        app.run_polling()
    except InvalidToken:
        # رسالة الخطأ الأصلية تتضمن التوكن
        raise SystemExit("BOT_TOKEN was rejected by Telegram") from None

if __name__ == "__main__":
    main()
