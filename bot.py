from datetime import datetime
import json
import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

TOKEN = "9036430802:AAGKCu2zZiR6iRik3cuOr_xTNj8Zyj3oKnw"
ADMIN_ID = 874647725
URL = f"https://api.telegram.org/bot{TOKEN}/"

# База данных объектов
objects_db = {}


# --- ФЕЙКОВЫЙ ВЕБ-СЕРВЕР ДЛЯ RENDER ---
class DummyHandler(BaseHTTPRequestHandler):

  def do_GET(self):
    self.send_response(200)
    self.end_headers()
    self.wfile.write(b"Bot is alive!")

  def log_message(self, format, *args):
    pass


def run_web_server():
  port = int(os.environ.get("PORT", 10000))
  server = HTTPServer(("0.0.0.0", port), DummyHandler)
  server.serve_forever()


threading.Thread(target=run_web_server, daemon=True).start()


# --- ФУНКЦИИ TELEGRAM API ---
def send_message(chat_id, text, reply_markup=None):
  data = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
  if reply_markup:
    data["reply_markup"] = json.dumps(reply_markup)
  req = urllib.request.Request(
      URL + "sendMessage",
      data=json.dumps(data).encode("utf-8"),
      headers={"Content-Type": "application/json"},
  )
  try:
    urllib.request.urlopen(req)
  except Exception as e:
    print(f"Error sending message: {e}")


def edit_message(chat_id, message_id, text, reply_markup=None):
  data = {
      "chat_id": chat_id,
      "message_id": message_id,
      "text": text,
      "parse_mode": "HTML",
  }
  if reply_markup:
    data["reply_markup"] = json.dumps(reply_markup)
  req = urllib.request.Request(
      URL + "editMessageText",
      data=json.dumps(data).encode("utf-8"),
      headers={"Content-Type": "application/json"},
  )
  try:
    urllib.request.urlopen(req)
  except Exception as e:
    print(f"Error editing message: {e}")


def get_main_keyboard(is_admin):
  keyboard = [
      [{"text": "🏢 Список объектов", "callback_data": "list_objects"}],
      [{"text": "➕ Добавить объект", "callback_data": "add_object"}],
  ]
  if is_admin:
    keyboard.append(
        [{"text": "⚙️ Панель администратора", "callback_data": "admin_panel"}]
    )
  return {"inline_keyboard": keyboard}


user_states = {}


def process_updates():
  offset = 0
  print("Бот запущен и слушает сообщения...")
  while True:
    try:
      req = urllib.request.urlopen(
          f"{URL}getUpdates?offset={offset}&timeout=30"
      )
      result = json.loads(req.read().decode("utf-8"))

      for update in result.get("result", []):
        offset = update["update_id"] + 1

        if "message" in update:
          msg = update["message"]
          chat_id = msg["chat"]["id"]
          user_id = msg["from"]["id"]
          text = msg.get("text", "").strip()
          user_name = msg["from"].get("first_name", "Сотрудник")
          is_admin = user_id == ADMIN_ID

          if user_states.get(user_id) == "waiting_name":
            if text:
              objects_db[text] = {
                  "status": "❌ Не сделано",
                  "user": user_name,
                  "time": "—",
              }
              user_states[user_id] = None
              send_message(
                  chat_id,
                  f"✅ Объект <b>{text}</b> успешно добавлен и ожидает выполнения!",
                  reply_markup=get_main_keyboard(is_admin),
              )
            continue

          if text == "/start":
            role_text = (
                "👑 Вы вошли как Администратор."
                if is_admin
                else "👤 Вы вошли как Сотрудник."
            )
            send_message(
                chat_id,
                f"Привет! Это бот учета объектов ТО.\n{role_text}\n\nВыберите действие:",
                reply_markup=get_main_keyboard(is_admin),
            )

        elif "callback_query" in update:
          callback = update["callback_query"]
          callback_id = callback["id"]
          data = callback["data"]
          chat_id = callback["message"]["chat"]["id"]
          message_id = callback["message"]["message_id"]
          user_id = callback["from"]["id"]
          is_admin = user_id == ADMIN_ID

          try:
            urllib.request.urlopen(
                URL
                + f"answerCallbackQuery?callback_query_id={callback_id}"
            )
          except:
            pass

          if data == "add_object":
            user_states[user_id] = "waiting_name"
            send_message(
                chat_id,
                "Введите название объекта (например: <i>36 поликлиника</i>):",
            )

          elif data == "list_objects":
            if not objects_db:
              send_message(
                  chat_id,
                  "📭 Список объектов пока пуст.",
                  reply_markup=get_main_keyboard(is_admin),
              )
            else:
              text_msg = "<b>Список объектов ТО:</b>\n\n"
              for name, info in objects_db.items():
                time_info = (
                    f" <i>({info['time']})</i>" if info["time"] != "—" else ""
                )
                text_msg += f"• <b>{name}</b> — Статус: {info['status']}{time_info}\n  ┗ <i>Добавил: {info['user']}</i>\n\n"
              send_message(
                  chat_id, text_msg, reply_markup=get_main_keyboard(is_admin)
              )

          elif data == "admin_panel":
            if not is_admin:
              continue
            if not objects_db:
              send_message(chat_id, "📭 Нет объектов для управления.")
              continue

            buttons = []
            for name in objects_db.keys():
              icon = (
                  "❌"
                  if "Не сделано" in objects_db[name]["status"]
                  else "🔄"
              )
              buttons.append(
                  [
                      {
                          "text": f"{icon} {name}",
                          "callback_data": f"adm_obj_{name}",
                      }
                  ]
              )
            buttons.append(
                [{"text": "⬅️ Назад", "callback_data": "back_home"}]
            )
            edit_message(
                chat_id,
                message_id,
                "⚙️ <b>Панель управления:</b>\nВыберите объект, чтобы изменить статус или удалить его:",
                reply_markup={"inline_keyboard": buttons},
            )

          elif data.startswith("adm_obj_"):
            if not is_admin:
              continue
            obj_name = data.replace("adm_obj_", "")
            current_status = objects_db.get(obj_name, {}).get(
                "status", "❌ Не сделано"
            )

            buttons = [
                [
                    {
                        "text": "⏳ В работе",
                        "callback_data": f"set_{obj_name}_progress",
                    },
                    {
                        "text": "✅ Сделано",
                        "callback_data": f"set_{obj_name}_done",
                    },
                ],
                [
                    {
                        "text": "❌ Сбросить",
                        "callback_data": f"set_{obj_name}_todo",
                    },
                    {
                        "text": "🗑 Удалить объект",
                        "callback_data": f"del_{obj_name}",
                    },
                ],
                [
                    {
                        "text": "⬅️ К списку объектов",
                        "callback_data": "admin_panel",
                    }
                ],
            ]
            edit_message(
                chat_id,
                message_id,
                f"Объект: <b>{obj_name}</b>\nТекущий статус: {current_status}\n\nВыберите действие:",
                reply_markup={"inline_keyboard": buttons},
            )

          elif data.startswith("set_"):
            if not is_admin:
              continue
            parts = data.split("_")
            action = parts[-1]
            obj_name = "_".join(parts[1:-1])

            current_time = datetime.now().strftime("%d.%m.%Y в %H:%M")

            if action == "done":
              objects_db[obj_name]["status"] = "✅ Сделано"
              objects_db[obj_name]["time"] = current_time
            elif action == "progress":
              objects_db[obj_name]["status"] = "🔄 В работе"
              objects_db[obj_name]["time"] = "—"
            elif action == "todo":
              objects_db[obj_name]["status"] = "❌ Не сделано"
              objects_db[obj_name]["time"] = "—"

            send_message(
                chat_id,
                f"Статус объекта <b>{obj_name}</b> изменен на: {objects_db[obj_name]['status']}",
            )
            # Возвращаем админ-панель
            buttons = []
            for name in objects_db.keys():
              icon = (
                  "❌"
                  if "Не сделано" in objects_db[name]["status"]
                  else "🔄"
              )
              buttons.append(
                  [
                      {
                          "text": f"{icon} {name}",
                          "callback_data": f"adm_obj_{name}",
                      }
                  ]
              )
            buttons.append(
                [{"text": "⬅️ Назад", "callback_data": "back_home"}]
            )
            send_message(
                chat_id,
                "⚙️ <b>Панель управления:</b>",
                reply_markup={"inline_keyboard": buttons},
            )

          elif data.startswith("del_"):
            if not is_admin:
              continue
            obj_name = data.replace("del_", "")
            if obj_name in objects_db:
              del objects_db[obj_name]

            send_message(chat_id, f"🗑 Объект <b>{obj_name}</b> успешно удален.")
            
            # Возвращаем в панель управления
            if not objects_db:
              send_message(chat_id, "📭 Список объектов пуст.")
              continue
            buttons = []
            for name in objects_db.keys():
              icon = (
                  "❌"
                  if "Не сделано" in objects_db[name]["status"]
                  else "🔄"
              )
              buttons.append(
                  [
                      {
                          "text": f"{icon} {name}",
                          "callback_data": f"adm_obj_{name}",
                      }
                  ]
              )
            buttons.append(
                [{"text": "⬅️ Назад", "callback_data": "back_home"}]
            )
            send_message(
                chat_id,
                "⚙️ <b>Панель управления:</b>",
                reply_markup={"inline_keyboard": buttons},
            )

          elif data == "back_home":
            send_message(
                chat_id,
                "Главное меню:",
                reply_markup=get_main_keyboard(is_admin),
            )

    except Exception as e:
      print(f"Error in polling: {e}")
      time.sleep(3)


if __name__ == "__main__":
  process_updates()
