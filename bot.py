from datetime import datetime, timedelta
import json
import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
import psycopg2

TOKEN = "9036430802:AAGKCu2zZiR6iRik3cuOr_xTNj8Zyj3oKnw"
ADMIN_ID = 874647725
URL = f"https://api.telegram.org/bot{TOKEN}/"

# ВСТАВЬ СЮДА СВОЙ ПАРОЛЬ ВМЕСТО СЛОВА ТВОЙ_ПАРОЛЬ (кавычки оставь!)
DATABASE_URL = "postgresql://postgres:ТВОЙ_ПАРОЛЬ@db.xcsecmxghcxfkhawnhmr.supabase.co:5432/postgres"


# --- ПОДКЛЮЧЕНИЕ К ОБЛАЧНОЙ БАЗЕ ДАННЫХ SUPABASE ---
def get_db_connection():
    return psycopg2.connect(DATABASE_URL, sslmode="require")


def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS objects (
            id SERIAL PRIMARY KEY,
            name TEXT,
            status TEXT,
            user_name TEXT,
            time TEXT,
            note TEXT
        )
    """)
    conn.commit()
    cursor.close()
    conn.close()


try:
    init_db()
    print("✅ Успешное подключение к Supabase!")
except Exception as e:
    print(f"❌ Ошибка подключения к базе: {e}")


def db_add_object(name, user_name, note=""):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO objects (name, status, user_name, time, note) VALUES (%s, %s, %s, %s, %s)",
        (name, "❌ Не сделано", user_name, "—", note),
    )
    conn.commit()
    cursor.close()
    conn.close()


def db_update_status(obj_id, status, time_str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE objects SET status = %s, time = %s WHERE id = %s",
        (status, time_str, obj_id),
    )
    conn.commit()
    cursor.close()
    conn.close()


def db_update_note(obj_id, note):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE objects SET note = %s WHERE id = %s", (note, obj_id)
    )
    conn.commit()
    cursor.close()
    conn.close()


def db_delete_object(obj_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM objects WHERE id = %s", (obj_id,))
    conn.commit()
    cursor.close()
    conn.close()


def db_get_all():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, status, user_name, time, note FROM objects ORDER BY id ASC")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    result = {}
    for row in rows:
        obj_id = row[0]
        result[obj_id] = {
            "name": row[1],
            "status": row[2],
            "user": row[3],
            "time": row[4],
            "note": row[5] if row[5] else "—",
        }
    return result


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
        [{"text": "🏢 Все объекты", "callback_data": "list_objects"}],
        [{"text": "⏳ Только не сделанные", "callback_data": "list_todo"}],
        [{"text": "➕ Добавить объект", "callback_data": "add_object"}],
    ]
    if is_admin:
        keyboard.append(
            [{"text": "⚙️ Панель администратора", "callback_data": "admin_panel"}]
        )
    return {"inline_keyboard": keyboard}


user_states = {}
user_temp_data = {}


def process_updates():
    offset = 0
    print("Бот запущен...")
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

                    if text.startswith("/"):
                        if text == "/start":
                            user_states[user_id] = None
                            user_temp_data.pop(user_id, None)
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
                        continue

                    state = user_states.get(user_id)

                    if state == "waiting_name":
                        if text:
                            user_temp_data[user_id] = {"name": text, "user": user_name}
                            user_states[user_id] = "waiting_note"
                            send_message(
                                chat_id,
                                f"Объект: <b>{text}</b>.\nТеперь введите <b>заметку/примечание</b> (например: <i>ключ у вахтера</i>) или отправьте знак <b>-</b> если заметка не нужна:",
                            )
                        continue

                    elif state == "waiting_note":
                        if text:
                            note = "" if text == "-" else text
                            obj_data = user_temp_data.get(user_id, {})
                            obj_name = obj_data.get("name", "Объект")

                            db_add_object(obj_name, user_name, note)
                            user_states[user_id] = None
                            user_temp_data.pop(user_id, None)

                            send_message(
                                chat_id,
                                f"✅ Объект <b>{obj_name}</b> успешно добавлен в облачную базу!",
                                reply_markup=get_main_keyboard(is_admin),
                            )
                        continue

                    elif state and state.startswith("editing_note_"):
                        obj_id = int(state.replace("editing_note_", ""))
                        note = "" if text == "-" else text
                        db_update_note(obj_id, note)
                        user_states[user_id] = None
                        send_message(
                            chat_id,
                            "✅ Заметка успешно обновлена в облаке!",
                            reply_markup=get_main_keyboard(is_admin),
                        )
                        continue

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
                            URL + f"answerCallbackQuery?callback_query_id={callback_id}"
                        )
                    except:
                        pass

                    objects_db = db_get_all()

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
                            for obj_id, info in objects_db.items():
                                time_info = (
                                    f" <i>({info['time']})</i>" if info["time"] != "—" else ""
                                )
                                note_info = (
                                    f"\n  📝 <i>Заметка: {info['note']}</i>"
                                    if info["note"] != "—"
                                    else ""
                                )
                                text_msg += f"<b>{obj_id}.</b> <b>{info['name']}</b> — Статус: {info['status']}{time_info}{note_info}\n  ┗ <i>Добавил: {info['user']}</i>\n\n"
                            send_message(
                                chat_id, text_msg, reply_markup=get_main_keyboard(is_admin)
                            )

                    elif data == "list_todo":
                        todo_objects = {
                            k: v
                            for k, v in objects_db.items()
                            if "Не сделано" in v["status"] or "В работе" in v["status"]
                        }
                        if not todo_objects:
                            send_message(
                                chat_id,
                                "🎉 Отлично! Все объекты выполнены!",
                                reply_markup=get_main_keyboard(is_admin),
                            )
                        else:
                            text_msg = "<b>⏳ Объекты в работе и не сделанные:</b>\n\n"
                            for obj_id, info in todo_objects.items():
                                note_info = (
                                    f"\n  📝 <i>Заметка: {info['note']}</i>"
                                    if info["note"] != "—"
                                    else ""
                                )
                                text_msg += f"<b>{obj_id}.</b> <b>{info['name']}</b> — Статус: {info['status']}{note_info}\n  ┗ <i>Добавил: {info['user']}</i>\n\n"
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
                        for obj_id, info in objects_db.items():
                            icon = (
                                "❌"
                                if "Не сделано" in info["status"]
                                else ("🔄" if "В работе" in info["status"] else "✅")
                            )
                            buttons.append(
                                [
                                    {
                                        "text": f"{icon} №{obj_id}: {info['name']}",
                                        "callback_data": f"adm_obj_{obj_id}",
                                    }
                                ]
                            )
                        buttons.append(
                            [{"text": "⬅️ Назад", "callback_data": "back_home"}]
                        )
                        edit_message(
                            chat_id,
                            message_id,
                            "⚙️ <b>Панель управления:</b>\nВыберите объект по номеру:",
                            reply_markup={"inline_keyboard": buttons},
                        )

                    elif data.startswith("adm_obj_"):
                        if not is_admin:
                            continue
                        obj_id = int(data.replace("adm_obj_", ""))
                        info = objects_db.get(obj_id, {})
                        if not info:
                            continue

                        buttons = [
                            [
                                {
                                    "text": "⏳ В работе",
                                    "callback_data": f"set_{obj_id}_progress",
                                },
                                {
                                    "text": "✅ Сделано",
                                    "callback_data": f"set_{obj_id}_done",
                                },
                            ],
                            [
                                {
                                    "text": "❌ Сбросить",
                                    "callback_data": f"set_{obj_id}_todo",
                                },
                                {
                                    "text": "✏️ Изменить заметку",
                                    "callback_data": f"note_{obj_id}",
                                },
                            ],
                            [{"text": "🗑 Удалить объект", "callback_data": f"del_{obj_id}"}],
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
                            f"Объект №{obj_id}: <b>{info.get('name')}</b>\nСтатус: {info.get('status')}\nЗаметка: <i>{info.get('note')}</i>\n\nВыберите действие:",
                            reply_markup={"inline_keyboard": buttons},
                        )

                    elif data.startswith("set_"):
                        if not is_admin:
                            continue
                        parts = data.split("_")
                        action = parts[-1]
                        obj_id = int(parts[1])

                        msk_time = datetime.utcnow() + timedelta(hours=3)
                        current_time = msk_time.strftime("%d.%m.%Y в %H:%M")

                        if action == "done":
                            db_update_status(obj_id, "✅ Сделано", current_time)
                        elif action == "progress":
                            db_update_status(obj_id, "🔄 В работе", "—")
                        elif action == "todo":
                            db_update_status(obj_id, "❌ Не сделано", "—")

                        updated_db = db_get_all()
                        info = updated_db.get(obj_id, {})
                        send_message(
                            chat_id,
                            f"Статус объекта №{obj_id} (<b>{info.get('name')}</b>) изменен на: {info.get('status')}",
                        )

                        buttons = []
                        for oid, inf in updated_db.items():
                            icon = (
                                "❌"
                                if "Не сделано" in inf["status"]
                                else ("🔄" if "В работе" in inf["status"] else "✅")
                            )
                            buttons.append(
                                [
                                    {
                                        "text": f"{icon} №{oid}: {inf['name']}",
                                        "callback_data": f"adm_obj_{oid}",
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

                    elif data.startswith("note_"):
                        if not is_admin:
                            continue
                        obj_id = int(data.replace("note_", ""))
                        user_states[user_id] = f"editing_note_{obj_id}"
                        send_message(
                            chat_id,
                            f"Введите новую заметку для объекта №{obj_id} (или отправьте `-`, чтобы удалить заметку):",
                        )

                    elif data.startswith("del_"):
                        if not is_admin:
                            continue
                        obj_id = int(data.replace("del_", ""))
                        db_delete_object(obj_id)

                        send_message(
                            chat_id, f"🗑 Объект №{obj_id} успешно удален из облака."
                        )

                        updated_db = db_get_all()
                        if not updated_db:
                            send_message(chat_id, "📭 Список объектов пуст.")
                            continue
                        buttons = []
                        for oid, inf in updated_db.items():
                            icon = (
                                "❌"
                                if "Не сделано" in inf["status"]
                                else ("🔄" if "В работе" in inf["status"] else "✅")
                            )
                            buttons.append(
                                [
                                    {
                                        "text": f"{icon} №{oid}: {inf['name']}",
                                        "callback_data": f"adm_obj_{oid}",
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
