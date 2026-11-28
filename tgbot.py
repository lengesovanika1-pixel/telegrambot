import asyncio
import logging
import random
import sqlite3
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

# ============ НАСТРОЙКИ ============
BOT_TOKEN = "9052298765:AAE6n1L883sYq1XkYruQGzvLLwDeMy3OYJ8"  
DB_PATH = "studymate.db"

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ============ БАЗА ДАННЫХ ============
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            text TEXT,
            done INTEGER DEFAULT 0,
            created TEXT
        );
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            text TEXT,
            created TEXT
        );
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            text TEXT,
            remind_at TEXT,
            sent INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS stats (
            user_id INTEGER PRIMARY KEY,
            commands_used INTEGER DEFAULT 0
        );
        """)

def bump_stat(user_id: int):
    with db() as conn:
        conn.execute(
            "INSERT INTO stats(user_id, commands_used) VALUES(?, 1) "
            "ON CONFLICT(user_id) DO UPDATE SET commands_used = commands_used + 1",
            (user_id,),
        )

# ============ СОСТОЯНИЯ (FSM) ============
class TaskForm(StatesGroup):
    waiting_text = State()

class NoteForm(StatesGroup):
    waiting_text = State()

class RemindForm(StatesGroup):
    waiting_text = State()
    waiting_time = State()

# ============ ВСПОМОГАТЕЛЬНЫЕ ============
QUOTES = [
    "Учись, пока молодой — потом будет некогда.",
    "Тяжело в учении — легко в бою.",
    "Корень учения горек, да плод его сладок.",
    "Не стыдно не знать, стыдно не учиться.",
    "Повторение — мать учения.",
    "Терпение и труд всё перетрут.",
    "Делу время — потехе час.",
]

def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# ============ КОМАНДА /start ============
@dp.message(Command("start"))
async def cmd_start(message: Message):
    bump_stat(message.from_user.id)
    await message.answer(
        f"Привет, {message.from_user.full_name}! 👋\n"
        "Я StudyMate — твой учебный помощник.\n\n"
        "Напиши /help, чтобы увидеть все команды."
    )

# ============ КОМАНДА /help ============
@dp.message(Command("help"))
async def cmd_help(message: Message):
    bump_stat(message.from_user.id)
    text = (
        "📚 <b>Доступные команды StudyMate:</b>\n\n"
        "/start — запустить бота\n"
        "/help — эта справка\n"
        "/menu — главное меню (кнопки)\n"
        "/schedule — расписание пар\n"
        "/deadlines — список дедлайнов\n"
        "/addtask — добавить задачу\n"
        "/deltask — удалить задачу по номеру\n"
        "/done — отметить задачу выполненной\n"
        "/notes — список заметок\n"
        "/addnote — добавить заметку\n"
        "/delnote — удалить заметку по номеру\n"
        "/remind — установить напоминание\n"
        "/reminders — список напоминаний\n"
        "/quote — случайная цитата\n"
        "/stats — твоя статистика\n"
        "/settings — настройки (упрощённо)\n"
        "/feedback — обратная связь\n"
        "/about — о боте"
    )
    await message.answer(text, parse_mode="HTML")

# ============ КОМАНДА /menu ============
@dp.message(Command("menu"))
async def cmd_menu(message: Message):
    bump_stat(message.from_user.id)
    await message.answer(
        "📋 <b>Главное меню</b>\n\n"
        "Выбирай нужную команду из списка слева от поля ввода "
        "или набери её вручную.\n\n"
        "Быстрые подсказки:\n"
        "/schedule — расписание\n"
        "/deadlines — дедлайны\n"
        "/addtask — новая задача\n"
        "/quote — цитата дня",
        parse_mode="HTML",
    )

# ============ КОМАНДА /schedule ============
@dp.message(Command("schedule"))
async def cmd_schedule(message: Message):
    bump_stat(message.from_user.id)
    await message.answer(
        "🗓 <b>Расписание на сегодня:</b>\n"
        "1. Экономика отрасли — 08:30, ауд. 3\n"
        "2. Английский язык — 10:10, ауд. 3\n"
        "3. Менеджмент в профессиональной деятельности — 12:20, ауд. 5\n\n",
        parse_mode="HTML",
    )

# ============ КОМАНДА /deadlines ============
@dp.message(Command("deadlines"))
async def cmd_deadlines(message: Message):
    bump_stat(message.from_user.id)
    with db() as conn:
        rows = conn.execute(
            "SELECT id, text FROM tasks WHERE user_id=? AND done=0 ORDER BY id",
            (message.from_user.id,),
        ).fetchall()
    if not rows:
        await message.answer("🎉 Активных дедлайнов нет. Добавь через /addtask.")
        return
    lines = [f"{r['id']}. {r['text']}" for r in rows]
    await message.answer("📌 <b>Твои дедлайны:</b>\n" + "\n".join(lines), parse_mode="HTML")

# ============ КОМАНДА /addtask ============
@dp.message(Command("addtask"))
async def cmd_addtask(message: Message, state: FSMContext):
    bump_stat(message.from_user.id)
    await state.set_state(TaskForm.waiting_text)
    await message.answer("✏️ Напиши задачу или дедлайн одним сообщением.\nНапример: «Сдать лабу по физике до пятницы»")

@dp.message(TaskForm.waiting_text)
async def task_text(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Пожалуйста, отправь текст.")
        return
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO tasks(user_id, text, created) VALUES(?, ?, ?)",
            (message.from_user.id, message.text.strip(), now_str()),
        )
        task_id = cur.lastrowid
    await state.clear()
    await message.answer(f"✅ Задача #{task_id} добавлена.")

# ============ КОМАНДА /deltask ============
@dp.message(Command("deltask"))
async def cmd_deltask(message: Message):
    bump_stat(message.from_user.id)
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        await message.answer("Использование: /deltask НОМЕР\nНапример: /deltask 3")
        return
    task_id = int(parts[1].strip())
    with db() as conn:
        cur = conn.execute(
            "DELETE FROM tasks WHERE id=? AND user_id=?",
            (task_id, message.from_user.id),
        )
    if cur.rowcount == 0:
        await message.answer(f"Задача #{task_id} не найдена.")
    else:
        await message.answer(f"🗑 Задача #{task_id} удалена.")

# ============ КОМАНДА /done ============
@dp.message(Command("done"))
async def cmd_done(message: Message):
    bump_stat(message.from_user.id)
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        await message.answer("Использование: /done НОМЕР\nНапример: /done 2")
        return
    task_id = int(parts[1].strip())
    with db() as conn:
        cur = conn.execute(
            "UPDATE tasks SET done=1 WHERE id=? AND user_id=?",
            (task_id, message.from_user.id),
        )
    if cur.rowcount == 0:
        await message.answer(f"Задача #{task_id} не найдена.")
    else:
        await message.answer(f"✅ Задача #{task_id} отмечена выполненной.")

# ============ КОМАНДА /notes ============
@dp.message(Command("notes"))
async def cmd_notes(message: Message):
    bump_stat(message.from_user.id)
    with db() as conn:
        rows = conn.execute(
            "SELECT id, text FROM notes WHERE user_id=? ORDER BY id",
            (message.from_user.id,),
        ).fetchall()
    if not rows:
        await message.answer("Заметок пока нет. Добавь через /addnote.")
        return
    lines = [f"{r['id']}. {r['text']}" for r in rows]
    await message.answer("📝 <b>Твои заметки:</b>\n" + "\n".join(lines), parse_mode="HTML")

# ============ КОМАНДА /addnote ============
@dp.message(Command("addnote"))
async def cmd_addnote(message: Message, state: FSMContext):
    bump_stat(message.from_user.id)
    await state.set_state(NoteForm.waiting_text)
    await message.answer("📝 Напиши текст заметки одним сообщением.")

@dp.message(NoteForm.waiting_text)
async def note_text(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Пожалуйста, отправь текст.")
        return
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO notes(user_id, text, created) VALUES(?, ?, ?)",
            (message.from_user.id, message.text.strip(), now_str()),
        )
        note_id = cur.lastrowid
    await state.clear()
    await message.answer(f"✅ Заметка #{note_id} сохранена.")

# ============ КОМАНДА /delnote ============
@dp.message(Command("delnote"))
async def cmd_delnote(message: Message):
    bump_stat(message.from_user.id)
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        await message.answer("Использование: /delnote НОМЕР\nНапример: /delnote 1")
        return
    note_id = int(parts[1].strip())
    with db() as conn:
        cur = conn.execute(
            "DELETE FROM notes WHERE id=? AND user_id=?",
            (note_id, message.from_user.id),
        )
    if cur.rowcount == 0:
        await message.answer(f"Заметка #{note_id} не найдена.")
    else:
        await message.answer(f"🗑 Заметка #{note_id} удалена.")

# ============ КОМАНДА /remind ============
@dp.message(Command("remind"))
async def cmd_remind(message: Message, state: FSMContext):
    bump_stat(message.from_user.id)
    await state.set_state(RemindForm.waiting_text)
    await message.answer("⏰ Что напомнить? Напиши текст напоминания.")

@dp.message(RemindForm.waiting_text)
async def remind_text(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Пожалуйста, отправь текст.")
        return
    await state.update_data(remind_text=message.text.strip())
    await state.set_state(RemindForm.waiting_time)
    await message.answer(
        "Когда напомнить? Формат: <code>ГГГГ-ММ-ДД ЧЧ:ММ</code>\n"
        "Например: <code>2026-12-01 09:30</code>",
        parse_mode="HTML",
    )

@dp.message(RemindForm.waiting_time)
async def remind_time(message: Message, state: FSMContext):
    raw = (message.text or "").strip()
    try:
        dt = datetime.strptime(raw, "%Y-%m-%d %H:%M")
    except ValueError:
        await message.answer("Неверный формат. Пример: 2026-12-01 09:30")
        return
    if dt <= datetime.now():
        await message.answer("Это время уже прошло. Укажи будущее время.")
        return
    data = await state.get_data()
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO reminders(user_id, text, remind_at) VALUES(?, ?, ?)",
            (message.from_user.id, data["remind_text"], dt.strftime("%Y-%m-%d %H:%M:%S")),
        )
        rid = cur.lastrowid
    await state.clear()
    await message.answer(f"✅ Напоминание #{rid} установлено на {dt.strftime('%d.%m.%Y %H:%M')}.")

# ============ КОМАНДА /reminders ============
@dp.message(Command("reminders"))
async def cmd_reminders(message: Message):
    bump_stat(message.from_user.id)
    with db() as conn:
        rows = conn.execute(
            "SELECT id, text, remind_at FROM reminders "
            "WHERE user_id=? AND sent=0 ORDER BY remind_at",
            (message.from_user.id,),
        ).fetchall()
    if not rows:
        await message.answer("Активных напоминаний нет. Добавь через /remind.")
        return
    lines = [f"{r['id']}. {r['text']} — {r['remind_at']}" for r in rows]
    await message.answer("⏰ <b>Твои напоминания:</b>\n" + "\n".join(lines), parse_mode="HTML")

# ============ КОМАНДА /quote ============
@dp.message(Command("quote"))
async def cmd_quote(message: Message):
    bump_stat(message.from_user.id)
    await message.answer("💡 " + random.choice(QUOTES))

# ============ КОМАНДА /stats ============
@dp.message(Command("stats"))
async def cmd_stats(message: Message):
    uid = message.from_user.id
    with db() as conn:
        row = conn.execute(
            "SELECT commands_used FROM stats WHERE user_id=?", (uid,)
        ).fetchone()
        tasks_total = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE user_id=?", (uid,)
        ).fetchone()[0]
        tasks_done = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE user_id=? AND done=1", (uid,)
        ).fetchone()[0]
        notes_total = conn.execute(
            "SELECT COUNT(*) FROM notes WHERE user_id=?", (uid,)
        ).fetchone()[0]
        reminders_total = conn.execute(
            "SELECT COUNT(*) FROM reminders WHERE user_id=?", (uid,)
        ).fetchone()[0]
    used = row["commands_used"] if row else 0
    await message.answer(
        "📊 <b>Твоя статистика:</b>\n"
        f"Команд использовано: {used}\n"
        f"Задач всего: {tasks_total} (выполнено: {tasks_done})\n"
        f"Заметок: {notes_total}\n"
        f"Напоминаний: {reminders_total}",
        parse_mode="HTML",
    )

# ============ КОМАНДА /settings ============
@dp.message(Command("settings"))
async def cmd_settings(message: Message):
    bump_stat(message.from_user.id)
    await message.answer(
        "⚙️ <b>Настройки</b>\n\n"
        "В учебной версии бота настройки упрощены.\n"
        "Язык: русский\n"
        "Часовой пояс: локальный сервера\n\n"
        "Чтобы изменить расписание — отредактируй функцию <code>cmd_schedule</code> в коде.",
        parse_mode="HTML",
    )

# ============ КОМАНДА /feedback ============
@dp.message(Command("feedback"))
async def cmd_feedback(message: Message):
    bump_stat(message.from_user.id)
    await message.answer(
        "✉️ <b>Обратная связь</b>\n\n"
        "Напиши разработчику: @your_username",
        parse_mode="HTML",
    )

# ============ КОМАНДА /about ============
@dp.message(Command("about"))
async def cmd_about(message: Message):
    bump_stat(message.from_user.id)
    await message.answer(
        "🤖 <b>StudyMate</b>\n\n"
        "Учебный Telegram-бот для студентов: расписание, дедлайны, заметки, напоминания.\n"
        "Авторы: Ленгесова Вероника, Гельметдинов Александр.",
        parse_mode="HTML",
    )

# ============ ФОНОВАЯ ПРОВЕРКА НАПОМИНАНИЙ ============
async def reminder_worker():
    while True:
        try:
            with db() as conn:
                rows = conn.execute(
                    "SELECT id, user_id, text, remind_at FROM reminders "
                    "WHERE sent=0 AND remind_at <= ?",
                    (now_str(),),
                ).fetchall()
                for r in rows:
                    try:
                        await bot.send_message(
                            r["user_id"],
                            f"⏰ <b>Напоминание:</b> {r['text']}",
                            parse_mode="HTML",
                        )
                    except Exception as e:
                        logging.warning(f"Не удалось отправить напоминание {r['id']}: {e}")
                    conn.execute("UPDATE reminders SET sent=1 WHERE id=?", (r["id"],))
        except Exception as e:
            logging.exception(f"Ошибка в reminder_worker: {e}")
        await asyncio.sleep(30)

# ============ ЗАПУСК ============
async def main():
    init_db()
    asyncio.create_task(reminder_worker())
    logging.info("StudyMate запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())