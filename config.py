import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_USERNAMES = ["gmbtwqq", "sxzxtsv"]  # Замените на реальные юзернеймы

# Настройки
MAX_AGE_DIFFERENCE = 3
MIN_AGE = 16
MAX_AGE = 50

# Пути для сохранения медиа
MEDIA_DIR = "media"
LOGS_DIR = "logs"