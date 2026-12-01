import asyncio
import logging
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

TOKEN = "9036430802:AAGKCu2zZiR6iRik3cuOr_xTNj8Zyj3oKnw"
ADMIN_ID = 874647725

logging.basicConfig(level=logging.INFO)
router = Router()

# База объектов (пока в памяти; при перезапуске обнуляется)
objects_db = {}


class AddObjectState(StatesGroup):
  waiting_for_name = State()


def get_main_kb(is_admin: bool):
  buttons = [
      [InlineKeyboardButton(text="🏢 Список объектов", callback_data="list_objects")],
      [InlineKeyboardButton(text="➕ Добавить объект", callback_data="add_object")],
  ]
  if is_admin:
    buttons.append(
        [
            InlineKeyboardButton(
                text="⚙️ Панель администратора", callback_data="admin_panel"
            )
        ]
    )
  return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(Command("start"))
async def cmd_start(message: Message):
  is_admin = message.from_user.id == ADMIN_ID
  role_text = "👑 Вы вошли как Администратор." if is_admin else "👤 Вы вошли как Сотрудник."
  await message.answer(
      f"Привет! Это бот учета объектов ТО.\n{role_text}\n\nВыберите действие:",
      reply_markup=get_main_kb(is_admin),
  )


@router.callback_query(F.data == "add_object")
async def start_add_object(callback: CallbackQuery, state: FSMContext):
  await callback.message.answer(
      "Введите название объекта (например: *36 поликлиника*):"
  )
  await state.set_state(AddObjectState.waiting_for_name)
  await callback.answer()


@router.message(AddObjectState.waiting_for_name)
async def process_object_name(message: Message, state: FSMContext):
  obj_name = message.text.strip()
  objects_db[obj_name] = {
      "status": "❌ Не сделано",
      "user": message.from_user.full_name,
  }
  await state.clear()
  await message.answer(
      f"✅ Объект *{obj_name}* успешно добавлен и ожидает выполнения!",
      reply_markup=get_main_kb(message.from_user.id == ADMIN_ID),
  )


@router.callback_query(F.data == "list_objects")
async def show_objects(callback: CallbackQuery):
  if not objects_db:
    await callback.message.answer("📭 Список объектов пока пуст.")
    await callback.answer()
    return

  text = "<b>Список объектов ТО:</b>\n\n"
  for name, data in objects_db.items():
    text += f"• <b>{name}</b> — Статус: {data['status']} <i>(добавил: {data['user']})</i>\n"

  is_admin = callback.from_user.id == ADMIN_ID
  await callback.message.answer(text, reply_markup=get_main_kb(is_admin))
  await callback.answer()


@router.callback_query(F.data == "admin_panel")
async def admin_panel(callback: CallbackQuery):
  if callback.from_user.id != ADMIN_ID:
    await callback.answer("У вас нет прав администратора!", show_alert=True)
    return

  if not objects_db:
    await callback.message.answer("📭 Нет объектов для управления.")
    await callback.answer()
    return

  buttons = []
  for name in objects_db.keys():
    status_icon = (
        "❌" if "Не сделано" in objects_db[name]["status"] else "🔄"
    )
    buttons.append(
        [
            InlineKeyboardButton(
                text=f"{status_icon} {name}", callback_data=f"admin_obj_{name}"
            )
        ]
    )
  buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_home")])

  await callback.message.answer(
      "⚙️ **Панель управления:**\nВыберите объект, чтобы изменить его статус:",
      reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
  )
  await callback.answer()


@router.callback_query(F.data.startswith("admin_obj_"))
async def manage_object(callback: CallbackQuery):
  if callback.from_user.id != ADMIN_ID:
    return

  obj_name = callback.data.replace("admin_obj_", "")
  current_status = objects_db[obj_name]["status"]

  buttons = [
      [
          InlineKeyboardButton(
              text="⏳ В работе", callback_data=f"set_status_{obj_name}_progress"
          ),
          InlineKeyboardButton(
              text="✅ Сделано", callback_data=f"set_status_{obj_name}_done"
          ),
      ],
      [
          InlineKeyboardButton(
              text="❌ Сбросить (Не сделано)",
              callback_data=f"set_status_{obj_name}_todo",
          )
      ],
      [InlineKeyboardButton(text="⬅️ К списку объектов", callback_data="admin_panel")],
  ]

  await callback.message.edit_text(
      f"Объект: <b>{obj_name}</b>\nТекущий статус: {current_status}\n\nВыберите новый статус:",
      reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
  )
  await callback.answer()


@router.callback_query(F.data.startswith("set_status_"))
async def update_status(callback: CallbackQuery):
  if callback.from_user.id != ADMIN_ID:
    return

  parts = callback.data.split("_")
  status_code = parts[-1]
  obj_name = "_".join(parts[2:-1])

  if status_code == "done":
    objects_db[obj_name]["status"] = "✅ Сделано"
  elif status_code == "progress":
    objects_db[obj_name]["status"] = "🔄 В работе"
  elif status_code == "todo":
    objects_db[obj_name]["status"] = "❌ Не сделано"

  await callback.message.answer(
      f"Статус объекта *{obj_name}* изменен на: {objects_db[obj_name]['status']}"
  )
  await admin_panel(callback)


@router.callback_query(F.data == "back_home")
async def back_home(callback: CallbackQuery):
  is_admin = callback.from_user.id == ADMIN_ID
  await callback.message.answer(
      "Главное меню:", reply_markup=get_main_kb(is_admin)
  )
  await callback.answer()


async def main():
  bot = Bot(token=TOKEN)
  dp = Dispatcher()
  dp.include_router(router)
  await bot.delete_webhook(drop_pending_updates=True)
  print("Бот запущен!")
  await dp.start_polling(bot)


if __name__ == "__main__":
  asyncio.run(main())
