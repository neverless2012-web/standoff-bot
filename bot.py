import asyncio
import aiosqlite
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

TOKEN = "9166674295:AAF7nYQu0wtLcTQQrut-m1NEKcOS1mnDKck"
ADMIN_ID = 454905989  # твой Telegram ID

bot = Bot(token=TOKEN)
dp = Dispatcher()

# ---------- БАЗА ----------
async def init_db():
    async with aiosqlite.connect("accounts.db") as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT,
            description TEXT,
            photo_id TEXT,
            status TEXT DEFAULT 'pending'
        )""")
        await db.commit()

# ---------- СОСТОЯНИЯ ----------
class SellForm(StatesGroup):
    waiting_desc = State()
    waiting_photo = State()

# ---------- СТАРТ ----------
@dp.message(Command("start"))
async def start(message: types.Message):
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📤 Сдать аккаунт")]],
        resize_keyboard=True
    )
    await message.answer(
        "Привет! Здесь можно сдать аккаунт Standoff 2 на скупку.\n"
        "Нажми кнопку ниже и следуй инструкциям.\n\n"
        "⚠️ Передача аккаунтов нарушает правила игры — риск блокировки.",
        reply_markup=kb
    )

# ---------- ПРИЁМ ЗАЯВКИ ----------
@dp.message(F.text == "📤 Сдать аккаунт")
async def start_sell(message: types.Message, state: FSMContext):
    await state.set_state(SellForm.waiting_desc)
    await message.answer("Опиши аккаунт: ранг, золото, ключевые скины, привязка (почта/соцсеть).")

@dp.message(SellForm.waiting_desc)
async def get_desc(message: types.Message, state: FSMContext):
    await state.update_data(description=message.text)
    await state.set_state(SellForm.waiting_photo)
    await message.answer("Теперь отправь скриншот инвентаря (одно фото).")

@dp.message(SellForm.waiting_photo, F.photo)
async def get_photo(message: types.Message, state: FSMContext):
    data = await state.get_data()
    desc = data["description"]
    photo_id = message.photo[-1].file_id

    async with aiosqlite.connect("accounts.db") as db:
        cur = await db.execute(
            "INSERT INTO requests (user_id, username, description, photo_id) VALUES (?, ?, ?, ?)",
            (message.from_user.id, message.from_user.username or "нет", desc, photo_id)
        )
        await db.commit()
        req_id = cur.lastrowid

    # пересылаем админу
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Принять", callback_data=f"accept_{req_id}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject_{req_id}")
    ]])
    await bot.send_photo(
        ADMIN_ID,
        photo=photo_id,
        caption=f"Заявка #{req_id}\nОт: @{message.from_user.username or message.from_user.id}\n\n{desc}",
        reply_markup=kb
    )

    await state.clear()
    await message.answer("Заявка отправлена на проверку. Мы свяжемся с тобой.")

@dp.message(SellForm.waiting_photo)
async def wrong_photo(message: types.Message):
    await message.answer("Нужно именно фото (скриншот). Отправь изображение.")

# ---------- РЕШЕНИЕ АДМИНА ----------
@dp.callback_query(F.data.startswith("accept_"))
async def accept(callback: types.CallbackQuery):
    req_id = int(callback.data.split("_")[1])
    async with aiosqlite.connect("accounts.db") as db:
        cur = await db.execute("SELECT user_id FROM requests WHERE id = ?", (req_id,))
        row = await cur.fetchone()
        await db.execute("UPDATE requests SET status='accepted' WHERE id=?", (req_id,))
        await db.commit()

    if row:
        await bot.send_message(row[0], f"✅ Заявка #{req_id} принята! Свяжемся для оплаты.")
    await callback.message.edit_caption(caption=callback.message.caption + "\n\n✅ ПРИНЯТО")
    await callback.answer()

@dp.callback_query(F.data.startswith("reject_"))
async def reject(callback: types.CallbackQuery):
    req_id = int(callback.data.split("_")[1])
    async with aiosqlite.connect("accounts.db") as db:
        cur = await db.execute("SELECT user_id FROM requests WHERE id = ?", (req_id,))
        row = await cur.fetchone()
        await db.execute("UPDATE requests SET status='rejected' WHERE id=?", (req_id,))
        await db.commit()

    if row:
        await bot.send_message(row[0], f"❌ Заявка #{req_id} отклонена.")
    await callback.message.edit_caption(caption=callback.message.caption + "\n\n❌ ОТКЛОНЕНО")
    await callback.answer()

# ---------- ЗАПУСК ----------
async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
