import os

# Telegram
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")
GROUP_CHAT_ID = os.environ.get("GROUP_CHAT_ID", "")

# Форум
FORUM_URL = os.environ.get("FORUM_URL", "https://rekil.ru/forum")
FORUM_LOGIN = os.environ.get("FORUM_LOGIN", "")
FORUM_PASSWORD = os.environ.get("FORUM_PASSWORD", "")
FORUM_ID = os.environ.get("FORUM_ID", "4")

# Темы
TOPICS = {
    "individual": {
        "topic_id": "4206",
        "name": "Индивидуальные заявки",
        "emoji": "🛼",
        "label": "ИНДИВИДУАЛЬНАЯ ЗАЯВКА",
    },
    "group": {
        "topic_id": "7806",
        "name": "Групповые заявки",
        "emoji": "👥",
        "label": "ГРУППОВАЯ ЗАЯВКА",
    },
}

TOPIC_ID = "4206"
CHECK_INTERVAL = int(os.environ.get("CHECK_INTERVAL", "120"))