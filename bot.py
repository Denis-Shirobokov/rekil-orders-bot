import requests
from bs4 import BeautifulSoup
import time
import os
import re
import traceback
from config import *


BOT_MARKER = "[автоматическое сообщение]"


def get_state_file(topic_key):
    return "last_post_" + topic_key + ".txt"


def get_last_processed_id(topic_key):
    state_file = get_state_file(topic_key)
    if os.path.exists(state_file):
        with open(state_file, "r") as f:
            val = f.read().strip()
            if val:
                return val
    return None


def save_last_processed_id(topic_key, post_id):
    state_file = get_state_file(topic_key)
    with open(state_file, "w") as f:
        f.write(str(post_id))


def create_session():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
    })
    return session


def login_to_forum(session):
    BASE = FORUM_URL

    resp = session.get(BASE + "/ucp.php?mode=login")
    soup = BeautifulSoup(resp.text, "html.parser")

    form = soup.find("form", action=lambda x: x and "ucp.php" in str(x))
    sid = ""
    if form:
        sid_input = form.find("input", {"name": "sid"})
        if sid_input:
            sid = sid_input.get("value", "")

    login_data = {
        "username": FORUM_LOGIN,
        "password": FORUM_PASSWORD,
        "autologin": "on",
        "sid": sid,
        "redirect": "index.php",
        "login": "Вход",
    }

    resp = session.post(
        BASE + "/ucp.php?mode=login&sid=" + sid,
        data=login_data,
        allow_redirects=True,
    )

    if "logout" in resp.text.lower() or "выход" in resp.text.lower():
        print("✅ Авторизация успешна")
        return True
    else:
        print("❌ Ошибка авторизации!")
        return False


def get_last_page_url(session, topic_id):
    BASE = FORUM_URL
    current_page = 0

    resp = session.get(BASE + "/t" + topic_id + ".html")
    soup = BeautifulSoup(resp.text, "html.parser")

    pattern = re.compile(r"t" + topic_id + r"-(\d+)\.html")
    page_numbers = set()
    page_numbers.add(0)

    for link in soup.find_all("a", href=pattern):
        match = pattern.search(link.get("href", ""))
        if match:
            page_numbers.add(int(match.group(1)))

    current_page = max(page_numbers)

    while True:
        url = BASE + "/t" + topic_id + "-" + str(current_page) + ".html"
        resp = session.get(url)

        if resp.status_code != 200:
            current_page -= 20
            break

        soup = BeautifulSoup(resp.text, "html.parser")
        new_pages = set()
        for link in soup.find_all("a", href=pattern):
            match = pattern.search(link.get("href", ""))
            if match:
                new_pages.add(int(match.group(1)))

        max_found = max(new_pages) if new_pages else current_page

        if max_found <= current_page:
            break
        else:
            current_page = max_found

    if current_page == 0:
        return BASE + "/t" + topic_id + ".html"
    return BASE + "/t" + topic_id + "-" + str(current_page) + ".html"


def get_posts_from_page(session, url):
    resp = session.get(url)

    if resp.status_code != 200:
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    posts = []

    postbodies = soup.find_all("div", class_="postbody")

    for pb in postbodies:
        post_id = None
        author = ""

        table = pb.find_parent("table")
        if table:
            link = table.find("a", href=re.compile(r"p(\d+)\.html"))
            if link:
                match = re.search(r"p(\d+)", link.get("href", ""))
                if match:
                    post_id = match.group(1)

            for el in table.find_all(attrs={"onclick": True}):
                onclick = el.get("onclick", "")
                if "addquote" in onclick:
                    author_match = re.search(r"addquote\(\d+,\s*['\"]([^'\"]+)['\"]", onclick)
                    if author_match:
                        author = author_match.group(1)
                        break

        if not post_id and table:
            prev_anchor = table.find_previous("a", {"name": re.compile(r"p\d+")})
            if prev_anchor:
                post_id = prev_anchor.get("name", "").replace("p", "")

        if not post_id:
            continue

        text = pb.get_text(separator="\n").strip()

        email_link = pb.find("a", href=re.compile(r"mailto:"))
        email = ""
        if email_link:
            email = email_link.get("href", "").replace("mailto:", "")

        posts.append({
            "id": post_id,
            "text": text,
            "email": email,
            "author": author,
        })

    return posts


def is_application(post):
    """Проверяет что пост — заявка от ReKiL"""
    if post.get("author", "").lower() != "rekil":
        return False

    text = post.get("text", "")
    if "Фамилия:" in text and ("Имя:" in text or "Телефон:" in text):
        return True

    return False


def is_bot_message(post):
    """Проверяет что пост написан нашим ботом"""
    text = post.get("text", "")
    if BOT_MARKER in text:
        return True
    return False


def parse_application(text, email_from_link="", topic_type="individual"):
    fields = {}

    lines = text.replace("\r", "").split("\n")

    if topic_type == "group":
        field_map = {
            "Уровень обучения": "level",
            "Фамилия": "surname",
            "Имя": "name",
            "Отчество": "patronymic",
            "Псевдоним": "nickname",
            "Дата рождения": "birthday",
            "Пол": "gender",
            "Телефон": "phone",
            "Электронная почта": "email",
            "Профиль вконтакте": "vk",
            "Фирма роликов": "skate_brand",
            "С какого года на роликах?": "experience",
            "Дополнительно": "comment",
        }
    else:
        field_map = {
            "Инструктор": "instructor",
            "Направление обучения": "direction",
            "Площадка": "location",
            "Желаемые дни и время": "schedule",
            "Фамилия": "surname",
            "Имя": "name",
            "Отчество": "patronymic",
            "Псевдоним": "nickname",
            "Дата рождения": "birthday",
            "Пол": "gender",
            "Телефон": "phone",
            "Электронная почта": "email",
            "Профиль вконтакте": "vk",
            "С какого года на роликах?": "experience",
            "Откуда узнали о нас?": "source",
            "Фирма роликов": "skate_brand",
            "Дополнительно": "comment",
        }

    for line in lines:
        line = line.strip()
        if not line:
            continue

        for field_name, key in field_map.items():
            if line.startswith(field_name + ":"):
                value = line[len(field_name) + 1:].strip()
                if value and value != ":" and value != "-":
                    fields[key] = value
                break

    if email_from_link and not fields.get("email"):
        fields["email"] = email_from_link

    return fields


def format_telegram_message(fields, topic_config):
    fio_parts = []
    for key in ["surname", "name", "patronymic"]:
        if key in fields:
            fio_parts.append(fields[key])
    fio = " ".join(fio_parts) if fio_parts else "Не указано"

    emoji = topic_config.get("emoji", "📋")
    label = topic_config.get("label", "НОВАЯ ЗАЯВКА")

    msg = emoji + " <b>" + label + "</b>\n\n"
    msg += "👤 <b>" + fio + "</b>\n"

    if "phone" in fields:
        msg += "📞 " + fields["phone"] + "\n"
    if "email" in fields:
        msg += "📧 " + fields["email"] + "\n"
    if "birthday" in fields:
        msg += "🎂 " + fields["birthday"]
        if "gender" in fields:
            msg += " | " + fields["gender"]
        msg += "\n"
    elif "gender" in fields:
        msg += "👫 " + fields["gender"] + "\n"

    msg += "\n"

    # Групповая заявка
    if "level" in fields:
        msg += "📋 " + fields["level"] + "\n"

    # Индивидуальная заявка
    if "location" in fields:
        msg += "📍 " + fields["location"] + "\n"
    if "direction" in fields:
        msg += "🎓 " + fields["direction"] + "\n"
    if "instructor" in fields:
        msg += "👨‍🏫 " + fields["instructor"] + "\n"
    if "schedule" in fields:
        msg += "🕐 " + fields["schedule"] + "\n"

    # Общие допполя
    if "vk" in fields:
        msg += "🔗 " + fields["vk"] + "\n"
    if "experience" in fields:
        msg += "⏳ На роликах с " + fields["experience"] + "\n"
    if "source" in fields:
        msg += "📢 " + fields["source"] + "\n"
    if "skate_brand" in fields:
        msg += "🛼 " + fields["skate_brand"] + "\n"

    if "comment" in fields:
        msg += "\n💬 <i>" + fields["comment"] + "</i>\n"

    return msg


def send_telegram(message, chat_id=None):
    if chat_id is None:
        chat_id = CHAT_ID

    url = "https://api.telegram.org/bot" + BOT_TOKEN + "/sendMessage"
    data = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    try:
        resp = requests.post(url, data=data, timeout=10)
        if resp.status_code == 200:
            return True
        else:
            print("❌ Telegram " + str(chat_id) + ": " + str(resp.status_code))
            return False
    except Exception as e:
        print("❌ Ошибка: " + str(e))
        return False


def send_to_all(message):
    ok1 = send_telegram(message, CHAT_ID)
    if ok1:
        print("  ✅ Личка")

    ok2 = send_telegram(message, GROUP_CHAT_ID)
    if ok2:
        print("  ✅ Группа")

    return ok1 or ok2


def notify_crash(error_text):
    msg = "🚨 <b>БОТ REKIL — ОШИБКА</b>\n\n"
    msg += "<pre>" + error_text[:1000] + "</pre>\n\n"
    msg += "Бот попробует перезапуститься..."
    send_telegram(msg, CHAT_ID)


def post_reply_on_forum(session, topic_id, fields):
    """Оставляет отбивку на форуме"""
    BASE = FORUM_URL

    reply_url = BASE + "/posting.php?mode=reply&f=" + FORUM_ID + "&t=" + topic_id
    resp = session.get(reply_url)

    if resp.status_code != 200:
        print("  ⚠️ Форма ответа: " + str(resp.status_code))
        return False

    soup = BeautifulSoup(resp.text, "html.parser")

    form = soup.find("form", id="postform")
    if not form:
        form = soup.find("form", action=lambda x: x and "posting.php" in str(x))

    if not form:
        print("  ⚠️ Форма не найдена")
        return False

    form_data = {}
    for inp in form.find_all("input", {"type": "hidden"}):
        name = inp.get("name")
        value = inp.get("value", "")
        if name:
            form_data[name] = value

    fio_parts = []
    for key in ["surname", "name"]:
        if key in fields:
            fio_parts.append(fields[key])
    fio = " ".join(fio_parts) if fio_parts else "ученика"

    form_data["subject"] = "Re:"
    form_data["message"] = (fio + " — заявка отправлена в Telegram-чат инструкторов. "
                            + BOT_MARKER)
    form_data["post"] = "Отправить"

    time.sleep(3)

    action = form.get("action", "")
    if action.startswith("./"):
        action = BASE + action[1:]
    elif not action.startswith("http"):
        action = BASE + "/" + action

    resp = session.post(action, data=form_data, allow_redirects=True)

    if "успешно" in resp.text.lower():
        print("  ✅ Отбивка на форуме")
        return True
    else:
        print("  ⚠️ Отбивка: неизвестный ответ")
        return False


def check_bot():
    url = "https://api.telegram.org/bot" + BOT_TOKEN + "/getMe"
    try:
        resp = requests.get(url, timeout=10)
        data = resp.json()
        if data.get("ok"):
            print("🤖 Бот: @" + data["result"]["username"])
            return True
        else:
            print("❌ Бот не работает")
            return False
    except Exception as e:
        print("❌ Ошибка: " + str(e))
        return False


def process_topic(session, topic_key, topic_config, first_run_flags):
    """Обрабатывает одну тему"""
    topic_id = topic_config["topic_id"]
    topic_name = topic_config["name"]
    is_first_run = first_run_flags.get(topic_key, True)
    last_id = get_last_processed_id(topic_key)

    last_page_url = get_last_page_url(session, topic_id)
    posts = get_posts_from_page(session, last_page_url)

    if not posts:
        return

    if is_first_run or last_id is None:
        last_post = posts[-1]
        save_last_processed_id(topic_key, last_post["id"])
        first_run_flags[topic_key] = False

        print("  🔰 [" + topic_name + "] Первый запуск. Пост #" + last_post["id"])

        # Тестовое — последняя заявка
        for p in reversed(posts):
            if is_application(p):
                topic_type = topic_key
                fields = parse_application(p["text"], p.get("email", ""), topic_type)
                if fields:
                    msg = "🔰 <b>ТЕСТ — " + topic_name + ":</b>\n\n"
                    msg += format_telegram_message(fields, topic_config)
                    send_to_all(msg)
                    break
        return

    # Ищем новые посты
    new_posts = []
    found_last = False

    for post in posts:
        if post["id"] == last_id:
            found_last = True
            continue
        if found_last:
            new_posts.append(post)

    if not found_last:
        last_num = int(last_id) if last_id.isdigit() else 0
        for post in posts:
            post_num = int(post["id"]) if post["id"].isdigit() else 0
            if post_num > last_num:
                new_posts.append(post)

    if not new_posts:
        return

    for post in new_posts:
        author = post.get("author", "?")

        if is_bot_message(post):
            print("  🤖 [" + topic_name + "] Пропуск отбивки #" + post["id"])
            save_last_processed_id(topic_key, post["id"])
            continue

        if is_application(post):
            print("  🆕 [" + topic_name + "] Заявка #" + post["id"] + " от " + author)
            topic_type = topic_key
            fields = parse_application(post["text"], post.get("email", ""), topic_type)

            if fields:
                msg = format_telegram_message(fields, topic_config)
                sent = send_to_all(msg)

                if sent:
                    post_reply_on_forum(session, topic_id, fields)
        else:
            print("  ⏭️ [" + topic_name + "] Пропуск #" + post["id"]
                  + " от " + author + " (не заявка)")

        save_last_processed_id(topic_key, post["id"])
        time.sleep(1)


def main():
    print("=" * 50)
    print("🛼 Rekil — Бот уведомлений о заявках")
    print("=" * 50)

    if not check_bot():
        return

    session = create_session()

    if not login_to_forum(session):
        return

    print("📨 Личка: " + CHAT_ID)
    print("👥 Группа: " + GROUP_CHAT_ID)
    print("⏱ Каждые " + str(CHECK_INTERVAL) + " сек.")
    print()

    # Инициализация тем
    first_run_flags = {}
    for key, config in TOPICS.items():
        last_id = get_last_processed_id(key)
        first_run_flags[key] = (last_id is None)
        status = last_id if last_id else "первый запуск"
        print("📋 " + config["name"] + " (t" + config["topic_id"] + "): " + status)

    print("-" * 50)

    check_count = 0
    consecutive_errors = 0
    MAX_ERRORS = 5

    send_telegram("🟢 Бот Rekil запущен!\n"
                  + "📋 Индивидуальные: t" + TOPICS["individual"]["topic_id"] + "\n"
                  + "👥 Групповые: t" + TOPICS["group"]["topic_id"], CHAT_ID)

    while True:
        try:
            check_count += 1

            if check_count % 30 == 0:
                print("🔄 Переавторизация...")
                session = create_session()
                login_to_forum(session)

            for topic_key, topic_config in TOPICS.items():
                process_topic(session, topic_key, topic_config, first_run_flags)
                time.sleep(2)

            if check_count % 5 == 0:
                print("😴 Проверка #" + str(check_count) + " [" + time.strftime("%H:%M:%S") + "]")

            consecutive_errors = 0

        except Exception as e:
            consecutive_errors += 1
            error_text = traceback.format_exc()
            print("❌ Ошибка #" + str(consecutive_errors) + ": " + str(e))

            if consecutive_errors == 1:
                notify_crash(error_text)
            elif consecutive_errors >= MAX_ERRORS:
                notify_crash("⚠️ " + str(consecutive_errors)
                             + " ошибок подряд!\n\n" + error_text)

            try:
                session = create_session()
                login_to_forum(session)
            except:
                pass

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()