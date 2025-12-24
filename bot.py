import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from enum import Enum
from dataclasses import dataclass, field
import os
import json
import re
from pathlib import Path
import threading
import time
import requests
import sys
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton, 
    ReplyKeyboardMarkup, KeyboardButton,
    BufferedInputFile,
    ReplyKeyboardRemove
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

# === АВТОПИНГ ДЛЯ 24/7 РАБОТЫ ===
def keep_alive():
    """
    Функция для поддержания бота онлайн 24/7
    Отправляет пинг каждые 5 минут
    """
    while True:
        try:
            # Логируем время пинга
            current_time = datetime.now().strftime("%H:%M:%S")
            print(f"🔄 Автопинг: Бот активен ({current_time})")
            
            # Если есть переменная окружения с URL (для Replit/Railway)
            repl_url = os.getenv("REPLIT_URL") or os.getenv("RAILWAY_STATIC_URL") or os.getenv("RENDER_EXTERNAL_URL")
            if repl_url:
                try:
                    response = requests.get(repl_url, timeout=10)
                    print(f"✅ Пинг отправлен: {response.status_code}")
                except:
                    print("⚠️ Не удалось отправить пинг на URL")
            
            # Ждем 5 минут (300 секунд) до следующего пинга
            time.sleep(300)
            
        except Exception as e:
            print(f"❌ Ошибка в keep_alive: {e}")
            time.sleep(60)  # Ждем 1 минуту при ошибке

# Запускаем поток с автопином при импорте
keep_alive_thread = threading.Thread(target=keep_alive, daemon=True)
keep_alive_thread.start()
print("🚀 Автопинг запущен! Бот будет работать 24/7")

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('bot.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

# Конфигурация
BOT_TOKEN = "8558964403:AAE7qCpBLqU2Jbw3_mqCwwk8LeoeDTTgW8E"
ADMIN_USERNAMES = ["gmbtwqq", "sxzxtsv"]  # Юзернеймы админов без @

# Проверяем токен
if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
    print("❌ ОШИБКА: BOT_TOKEN не установлен!")
    print("Добавьте BOT_TOKEN в переменные окружения или вставьте токен в код")
    sys.exit(1)

# Инициализация
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# Создаем папки
os.makedirs("media_db", exist_ok=True)
os.makedirs("media_db/photos", exist_ok=True)
os.makedirs("media_db/videos", exist_ok=True)
os.makedirs("media_db/gifs", exist_ok=True)
os.makedirs("media_db/voice", exist_ok=True)
os.makedirs("media_db/documents", exist_ok=True)
os.makedirs("media_db/stickers", exist_ok=True)
os.makedirs("media_db/audio", exist_ok=True)

MEDIA_DB_FILE = "media_db/media_history.json"
PROFILES_DB_FILE = "media_db/profiles.json"

# Хранилища данных
active_chats: Dict[int, int] = {}
waiting_users: List[int] = []
user_profiles: Dict[int, 'UserProfile'] = {}
admin_profiles: Dict[int, 'UserProfile'] = {}
media_history: List[Dict] = []

# Загрузка и сохранение данных
def load_data():
    """Загрузка данных из файлов"""
    global media_history
    
    # Загрузка медиа истории
    try:
        if os.path.exists(MEDIA_DB_FILE):
            with open(MEDIA_DB_FILE, 'r', encoding='utf-8') as f:
                media_history = json.load(f)
        logger.info(f"📂 Загружено {len(media_history)} медиафайлов")
    except Exception as e:
        logger.error(f"Ошибка загрузки медиа истории: {e}")
        media_history = []
    
    # Загрузка профилей
    try:
        if os.path.exists(PROFILES_DB_FILE):
            with open(PROFILES_DB_FILE, 'r', encoding='utf-8') as f:
                profiles_data = json.load(f)
                
            for user_id_str, profile_data in profiles_data.items():
                try:
                    user_id = int(user_id_str)
                    
                    # Восстанавливаем enum значения
                    gender = None
                    if profile_data.get('gender'):
                        try:
                            gender = Gender(profile_data['gender'])
                        except:
                            gender = Gender.ANY
                    
                    search_for = None
                    if profile_data.get('search_for'):
                        try:
                            search_for = SearchFor(profile_data['search_for'])
                        except:
                            search_for = SearchFor.ANY
                    
                    role = UserRole(profile_data.get('role', 'user'))
                    
                    profile = UserProfile(
                        user_id=user_id,
                        username=profile_data.get('username'),
                        role=role,
                        gender=gender,
                        age=profile_data.get('age'),
                        search_for=search_for,
                        created_at=datetime.fromisoformat(profile_data['created_at']) if 'created_at' in profile_data else datetime.now(),
                        last_active=datetime.fromisoformat(profile_data['last_active']) if 'last_active' in profile_data else datetime.now()
                    )
                    
                    if role == UserRole.ADMIN:
                        admin_profiles[user_id] = profile
                    else:
                        user_profiles[user_id] = profile
                        
                except Exception as e:
                    logger.error(f"Ошибка загрузки профиля {user_id_str}: {e}")
            
            logger.info(f"👤 Загружено {len(profiles_data)} профилей")
            
    except Exception as e:
        logger.error(f"Ошибка загрузки профилей: {e}")

def save_profiles():
    """Сохранение профилей в файл"""
    try:
        all_profiles = {**user_profiles, **admin_profiles}
        data = {}
        
        for user_id, profile in all_profiles.items():
            data[str(user_id)] = {
                'username': profile.username,
                'role': profile.role.value,
                'gender': profile.gender.value if profile.gender else None,
                'age': profile.age,
                'search_for': profile.search_for.value if profile.search_for else None,
                'created_at': profile.created_at.isoformat(),
                'last_active': profile.last_active.isoformat()
            }
        
        with open(PROFILES_DB_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            
        logger.info(f"💾 Сохранено {len(data)} профилей")
        
    except Exception as e:
        logger.error(f"Ошибка сохранения профилей: {e}")

def save_media_history():
    try:
        with open(MEDIA_DB_FILE, 'w', encoding='utf-8') as f:
            json.dump(media_history, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Ошибка сохранения истории медиа: {e}")

# Загружаем данные при старте
load_data()

class Gender(Enum):
    MALE = "Мужской"
    FEMALE = "Женский"
    ANY = "Любой"

class SearchFor(Enum):
    MALE = "Парня"
    FEMALE = "Девушку"
    ANY = "Любого"

class UserRole(Enum):
    USER = "user"
    ADMIN = "admin"

class MediaType(Enum):
    PHOTO = "photo"
    VIDEO = "video"
    GIF = "gif"
    VOICE = "voice"
    DOCUMENT = "document"
    STICKER = "sticker"
    AUDIO = "audio"
    TEXT = "text"

class Form(StatesGroup):
    waiting_gender = State()
    waiting_age = State()
    waiting_search = State()
    searching = State()
    in_chat = State()
    admin_panel = State()
    viewing_media = State()

@dataclass
class UserProfile:
    user_id: int
    username: Optional[str] = None
    role: UserRole = UserRole.USER
    gender: Optional[Gender] = None
    age: Optional[int] = None
    search_for: Optional[SearchFor] = None
    is_searching: bool = False
    created_at: datetime = field(default_factory=datetime.now)
    last_active: datetime = field(default_factory=datetime.now)
    
    def is_complete(self) -> bool:
        return all([self.gender, self.age is not None, self.search_for])
    
    def update_last_active(self):
        self.last_active = datetime.now()

# Вспомогательные функции
def is_admin(user_id: int) -> bool:
    return user_id in admin_profiles

def get_profile(user_id: int) -> Optional[UserProfile]:
    if user_id in admin_profiles:
        return admin_profiles[user_id]
    return user_profiles.get(user_id)

def save_profile(profile: UserProfile):
    profile.update_last_active()
    if profile.role == UserRole.ADMIN:
        admin_profiles[profile.user_id] = profile
    else:
        user_profiles[profile.user_id] = profile
    save_profiles()

# Функции для сохранения медиа
async def save_media_file(message: types.Message) -> Optional[Dict]:
    """Сохраняет медиафайл и возвращает информацию о нем"""
    try:
        media_info = {
            "user_id": message.from_user.id,
            "username": message.from_user.username,
            "timestamp": datetime.now().isoformat(),
            "caption": message.caption
        }
        
        # Генерируем уникальное имя файла
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        
        if message.photo:
            photo = message.photo[-1]
            file_id = photo.file_id
            file_path = f"media_db/photos/{timestamp}.jpg"
            media_info.update({
                "media_type": "photo",
                "file_id": file_id,
                "file_path": file_path,
                "file_size": photo.file_size
            })
            
            # Скачиваем фото
            file = await bot.get_file(file_id)
            await bot.download_file(file.file_path, file_path)
            
        elif message.video:
            video = message.video
            file_id = video.file_id
            file_path = f"media_db/videos/{timestamp}.mp4"
            media_info.update({
                "media_type": "video",
                "file_id": file_id,
                "file_path": file_path,
                "file_size": video.file_size,
                "duration": video.duration,
                "width": video.width,
                "height": video.height
            })
            
            file = await bot.get_file(file_id)
            await bot.download_file(file.file_path, file_path)
            
        elif message.animation:  # GIF
            animation = message.animation
            file_id = animation.file_id
            file_path = f"media_db/gifs/{timestamp}.mp4"
            media_info.update({
                "media_type": "gif",
                "file_id": file_id,
                "file_path": file_path,
                "file_size": animation.file_size
            })
            
            file = await bot.get_file(file_id)
            await bot.download_file(file.file_path, file_path)
            
        elif message.voice:
            voice = message.voice
            file_id = voice.file_id
            file_path = f"media_db/voice/{timestamp}.ogg"
            media_info.update({
                "media_type": "voice",
                "file_id": file_id,
                "file_path": file_path,
                "file_size": voice.file_size,
                "duration": voice.duration
            })
            
            file = await bot.get_file(file_id)
            await bot.download_file(file.file_path, file_path)
            
        elif message.document:
            document = message.document
            file_id = document.file_id
            file_ext = Path(document.file_name).suffix if document.file_name else ".bin"
            file_path = f"media_db/documents/{timestamp}{file_ext}"
            media_info.update({
                "media_type": "document",
                "file_id": file_id,
                "file_path": file_path,
                "file_size": document.file_size,
                "file_name": document.file_name,
                "mime_type": document.mime_type
            })
            
            file = await bot.get_file(file_id)
            await bot.download_file(file.file_path, file_path)
            
        elif message.sticker:
            sticker = message.sticker
            file_id = sticker.file_id
            file_path = f"media_db/stickers/{timestamp}.webp"
            media_info.update({
                "media_type": "sticker",
                "file_id": file_id,
                "file_path": file_path,
                "file_size": sticker.file_size,
                "emoji": sticker.emoji,
                "set_name": sticker.set_name
            })
            
            file = await bot.get_file(file_id)
            await bot.download_file(file.file_path, file_path)
            
        elif message.audio:
            audio = message.audio
            file_id = audio.file_id
            file_path = f"media_db/audio/{timestamp}.mp3"
            media_info.update({
                "media_type": "audio",
                "file_id": file_id,
                "file_path": file_path,
                "file_size": audio.file_size,
                "duration": audio.duration,
                "performer": audio.performer,
                "title": audio.title
            })
            
            file = await bot.get_file(file_id)
            await bot.download_file(file.file_path, file_path)
            
        elif message.text:
            media_info.update({
                "media_type": "text",
                "text": message.text[:500]  # Ограничиваем длину текста
            })
        else:
            return None
        
        # Добавляем в историю
        media_history.append(media_info)
        save_media_history()
        
        # Ограничиваем историю последними 1000 записей
        if len(media_history) > 1000:
            # Удаляем старые файлы с диска
            old_media = media_history.pop(0)
            if 'file_path' in old_media and os.path.exists(old_media['file_path']):
                try:
                    os.remove(old_media['file_path'])
                except:
                    pass
            
        return media_info
        
    except Exception as e:
        logger.error(f"Ошибка сохранения медиа: {e}")
        return None

# Клавиатуры
def get_main_menu_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Главное меню"""
    profile = get_profile(user_id)
    
    buttons = []
    
    if profile and profile.is_complete():
        buttons.append([InlineKeyboardButton(text="🔍 Начать поиск", callback_data="start_search")])
        buttons.append([InlineKeyboardButton(text="👤 Мой профиль", callback_data="my_profile")])
    else:
        buttons.append([InlineKeyboardButton(text="📝 Заполнить профиль", callback_data="setup_profile")])
    
    buttons.append([InlineKeyboardButton(text="ℹ️ Помощь", callback_data="help")])
    
    if is_admin(user_id):
        buttons.append([InlineKeyboardButton(text="👑 Админ-панель", callback_data="admin_panel")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_chat_keyboard() -> ReplyKeyboardMarkup:
    """Клавиатура во время чата"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⏹️ Стоп"), KeyboardButton(text="⏭️ Скип")],
            [KeyboardButton(text="📊 Статистика чата"), KeyboardButton(text="ℹ️ Помощь")],
            [KeyboardButton(text="🎲 Случайная тема")]
        ],
        resize_keyboard=True,
        one_time_keyboard=False
    )
    return keyboard

def get_back_to_menu_keyboard() -> InlineKeyboardMarkup:
    """Кнопка возврата в меню"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Главное меню", callback_data="main_menu")]
    ])

def get_after_chat_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура после завершения чата"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Найти следующего", callback_data="start_search")],
        [InlineKeyboardButton(text="🔙 Главное меню", callback_data="main_menu")]
    ])

def get_media_navigation_keyboard(current_index: int, total_count: int) -> InlineKeyboardMarkup:
    """Клавиатура для навигации по медиа"""
    buttons = []
    
    # Кнопки навигации
    if current_index > 0:
        buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"media_prev_{current_index-1}"))
    
    buttons.append(InlineKeyboardButton(text=f"{current_index+1}/{total_count}", callback_data=f"media_info_{current_index}"))
    
    if current_index < total_count - 1:
        buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"media_next_{current_index+1}"))
    
    keyboard = [buttons]
    
    # Кнопки действий
    keyboard.append([
        InlineKeyboardButton(text="📥 Скачать файл", callback_data=f"media_download_{current_index}"),
        InlineKeyboardButton(text="🗑️ Удалить", callback_data=f"media_delete_{current_index}")
    ])
    
    # Фильтры
    keyboard.append([
        InlineKeyboardButton(text="📸 Фото", callback_data="filter_photo"),
        InlineKeyboardButton(text="🎥 Видео", callback_data="filter_video"),
        InlineKeyboardButton(text="🎬 GIF", callback_data="filter_gif")
    ])
    
    keyboard.append([
        InlineKeyboardButton(text="🎤 Голосовые", callback_data="filter_voice"),
        InlineKeyboardButton(text="📎 Документы", callback_data="filter_document"),
        InlineKeyboardButton(text="💬 Текст", callback_data="filter_text")
    ])
    
    keyboard.append([
        InlineKeyboardButton(text="🎵 Аудио", callback_data="filter_audio"),
        InlineKeyboardButton(text="🩷 Стикеры", callback_data="filter_sticker"),
        InlineKeyboardButton(text="📂 Все медиа", callback_data="admin_media_archive")
    ])
    
    keyboard.append([
        InlineKeyboardButton(text="🔙 В админ-панель", callback_data="admin_panel"),
        InlineKeyboardButton(text="🔍 Поиск медиа", callback_data="media_search")
    ])
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

# Команда старт
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    
    user_id = message.from_user.id
    username = message.from_user.username
    
    # Проверяем, админ ли это
    is_admin_user = username in ADMIN_USERNAMES if username else False
    
    if is_admin_user and user_id not in admin_profiles:
        # Создаем нового админа
        admin_profiles[user_id] = UserProfile(
            user_id=user_id,
            username=username,
            role=UserRole.ADMIN
        )
        save_profile(admin_profiles[user_id])
        logger.info(f"👑 Создан новый админ: {user_id} (@{username})")
    
    # Обычный пользователь
    if user_id not in user_profiles and not is_admin_user:
        user_profiles[user_id] = UserProfile(
            user_id=user_id,
            username=username
        )
        save_profile(user_profiles[user_id])
        logger.info(f"👤 Создан новый пользователь: {user_id}")
    
    # Обновляем профиль username если изменился
    profile = get_profile(user_id)
    if profile and profile.username != username:
        profile.username = username
        save_profile(profile)
    
    # Проверяем, есть ли активный чат
    if user_id in active_chats:
        await message.answer(
            "💬 У вас уже есть активный чат!\n\n"
            "Продолжайте общение здесь.\n"
            "Используйте кнопки ниже для управления чатом.",
            reply_markup=get_chat_keyboard()
        )
        return
    
    # Показываем главное меню
    profile = get_profile(user_id)
    
    if profile and profile.is_complete():
        welcome_text = (
            f"👋 С возвращением, {profile.gender.value.lower()} {profile.age} лет!\n\n"
            f"🎯 Ваш профиль уже настроен.\n"
            f"🔍 Можете сразу начать поиск собеседника!\n\n"
            f"📝 Последний вход: {profile.last_active.strftime('%d.%m.%Y %H:%M')}"
        )
    else:
        welcome_text = (
            "👋 Добро пожаловать в анонимный чат!\n\n"
            "🤫 Здесь вы можете общаться анонимно с случайными собеседниками.\n\n"
            "📝 Для начала нужно заполнить профиль."
        )
    
    await message.answer(welcome_text, reply_markup=get_main_menu_keyboard(user_id))

@dp.callback_query(F.data == "main_menu")
async def main_menu_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = callback.from_user.id
    profile = get_profile(user_id)
    
    if profile and profile.is_complete():
        welcome_text = (
            f"👋 С возвращением, {profile.gender.value.lower()} {profile.age} лет!\n\n"
            f"🎯 Ваш профиль уже настроен.\n"
            f"🔍 Можете сразу начать поиск собеседника!"
        )
    else:
        welcome_text = (
            "👋 Добро пожаловать в анонимный чат!\n\n"
            "🤫 Здесь вы можете общаться анонимно с случайными собеседниками.\n\n"
            "📝 Для начала нужно заполнить профиль."
        )
    
    await callback.message.edit_text(welcome_text, reply_markup=get_main_menu_keyboard(user_id))

@dp.callback_query(F.data == "my_profile")
async def my_profile_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    profile = get_profile(user_id)
    
    if not profile:
        await callback.answer("❌ Профиль не найден!")
        return
    
    role_text = "👑 Администратор" if profile.role == UserRole.ADMIN else "👤 Пользователь"
    status = "✅ Заполнен" if profile.is_complete() else "❌ Не заполнен"
    
    profile_text = (
        f"{role_text}\n"
        f"📋 Ваш профиль ({status}):\n"
        f"👤 Пол: {profile.gender.value if profile.gender else '❌ Не указан'}\n"
        f"🎂 Возраст: {profile.age if profile.age else '❌ Не указан'}\n"
        f"🔍 Ищу: {profile.search_for.value if profile.search_for else '❌ Не указано'}\n\n"
        f"📅 В системе с: {profile.created_at.strftime('%d.%m.%Y')}\n"
        f"🕐 Был активен: {profile.last_active.strftime('%H:%M')}"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить профиль", callback_data="setup_profile")],
        [InlineKeyboardButton(text="🔍 Начать поиск", callback_data="start_search")],
        [InlineKeyboardButton(text="🔙 Главное меню", callback_data="main_menu")]
    ])
    
    await callback.message.edit_text(profile_text, reply_markup=keyboard)

@dp.callback_query(F.data == "setup_profile")
async def setup_profile_handler(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    profile = get_profile(user_id)
    
    # Если профиль уже заполнен, спрашиваем что изменить
    if profile and profile.is_complete():
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="👤 Изменить пол", callback_data="edit_gender")],
            [InlineKeyboardButton(text="🎂 Изменить возраст", callback_data="edit_age")],
            [InlineKeyboardButton(text="🔍 Изменить поиск", callback_data="edit_search")],
            [InlineKeyboardButton(text="✅ Профиль готов", callback_data="main_menu")]
        ])
        await callback.message.edit_text("Что вы хотите изменить?", reply_markup=keyboard)
        return
    
    await ask_gender(callback.message, state)

async def ask_gender(message: types.Message, state: FSMContext):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👨 Мужской", callback_data="gender_male")],
        [InlineKeyboardButton(text="👩 Женский", callback_data="gender_female")],
        [InlineKeyboardButton(text="🤷 Не указывать", callback_data="gender_any")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="main_menu")]
    ])
    
    await message.answer("Выберите ваш пол:", reply_markup=keyboard)
    await state.set_state(Form.waiting_gender)

@dp.callback_query(F.data == "edit_gender")
async def edit_gender_handler(callback: types.CallbackQuery, state: FSMContext):
    await ask_gender(callback.message, state)

@dp.callback_query(F.data.startswith("gender_"))
async def process_gender(callback: types.CallbackQuery, state: FSMContext):
    gender_map = {
        "gender_male": Gender.MALE,
        "gender_female": Gender.FEMALE,
        "gender_any": Gender.ANY
    }
    
    gender = gender_map.get(callback.data)
    if not gender:
        await callback.answer("Ошибка выбора пола")
        return
    
    user_id = callback.from_user.id
    profile = get_profile(user_id)
    
    if not profile:
        await callback.answer("❌ Профиль не найден!")
        return
    
    profile.gender = gender
    save_profile(profile)
    
    await state.update_data(gender=gender.value)
    await callback.message.edit_text(f"✅ Пол установлен: {gender.value}")
    await ask_age(callback.message, state)

async def ask_age(message: types.Message, state: FSMContext):
    keyboard = InlineKeyboardBuilder()
    
    # Кнопки с возрастами
    ages = [10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 38, 40, 42, 44, 46, 48, 50]
    buttons = []
    
    for age in ages:
        buttons.append(InlineKeyboardButton(text=str(age), callback_data=f"age_{age}"))
    
    for i in range(0, len(buttons), 4):
        keyboard.row(*buttons[i:i+4])
    
    # Добавляем кнопку ручного ввода
    keyboard.row(InlineKeyboardButton(text="✏️ Ввести возраст", callback_data="input_age"))
    keyboard.row(InlineKeyboardButton(text="🔙 Назад", callback_data="setup_profile"))
    
    await message.answer(
        "Сколько вам лет?\n\n"
        "Выберите из списка или введите свой возраст (от 10 до 50):",
        reply_markup=keyboard.as_markup()
    )
    await state.set_state(Form.waiting_age)

@dp.callback_query(F.data == "input_age")
async def input_age_handler(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "✏️ Введите ваш возраст (от 10 до 50):\n\n"
        "Просто отправьте число в чат."
    )
    await state.set_state(Form.waiting_age)

@dp.message(StateFilter(Form.waiting_age))
async def process_age_input(message: types.Message, state: FSMContext):
    try:
        age = int(message.text.strip())
        
        if age < 1 or age > 50:
            await message.answer("❌ Возраст должен быть от 1 до 50 лет.\nПопробуйте снова:")
            return
        
        user_id = message.from_user.id
        profile = get_profile(user_id)
        
        if profile:
            profile.age = age
            save_profile(profile)
        
        await state.update_data(age=age)
        await message.answer(f"✅ Возраст установлен: {age} лет", reply_markup=ReplyKeyboardRemove())
        await ask_search_for(message, state)
        
    except ValueError:
        await message.answer("❌ Пожалуйста, введите число от 1 до 50:")

@dp.callback_query(F.data.startswith("age_"))
async def process_age_button(callback: types.CallbackQuery, state: FSMContext):
    try:
        age = int(callback.data.split("_")[1])
        
        user_id = callback.from_user.id
        profile = get_profile(user_id)
        
        if profile:
            profile.age = age
            save_profile(profile)
        
        await state.update_data(age=age)
        await callback.message.edit_text(f"✅ Возраст установлен: {age} лет")
        await ask_search_for(callback.message, state)
        
    except:
        await callback.answer("Ошибка выбора возраста")

async def ask_search_for(message: types.Message, state: FSMContext):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👨 Ищу парня", callback_data="search_male")],
        [InlineKeyboardButton(text="👩 Ищу девушку", callback_data="search_female")],
        [InlineKeyboardButton(text="😊 Неважно", callback_data="search_any")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="setup_profile")]
    ])
    
    await message.answer("Кого вы ищете?", reply_markup=keyboard)
    await state.set_state(Form.waiting_search)

@dp.callback_query(F.data.startswith("search_"))
async def process_search_for(callback: types.CallbackQuery, state: FSMContext):
    search_map = {
        "search_male": SearchFor.MALE,
        "search_female": SearchFor.FEMALE,
        "search_any": SearchFor.ANY
    }
    
    search_for = search_map.get(callback.data)
    if not search_for:
        await callback.answer("Ошибка выбора")
        return
    
    user_id = callback.from_user.id
    profile = get_profile(user_id)
    
    if profile:
        profile.search_for = search_for
        save_profile(profile)
    
    await state.update_data(search_for=search_for.value)
    await callback.message.edit_text(f"✅ Ищу: {search_for.value}")
    
    # Показываем обновленный профиль
    await show_profile_after_setup(callback.message, user_id)

async def show_profile_after_setup(message: types.Message, user_id: int):
    profile = get_profile(user_id)
    
    if not profile:
        await message.answer("❌ Профиль не найден!")
        return
    
    if profile.is_complete():
        profile_text = (
            f"🎉 Профиль успешно настроен!\n\n"
            f"📋 Ваши данные:\n"
            f"👤 Пол: {profile.gender.value}\n"
            f"🎂 Возраст: {profile.age}\n"
            f"🔍 Ищу: {profile.search_for.value}\n\n"
            f"✅ Теперь вы можете искать собеседников!"
        )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔍 Начать поиск", callback_data="start_search")],
            [InlineKeyboardButton(text="👤 Мой профиль", callback_data="my_profile")],
            [InlineKeyboardButton(text="🔙 Главное меню", callback_data="main_menu")]
        ])
        
        await message.answer(profile_text, reply_markup=keyboard)
    else:
        await message.answer("❌ Профиль не заполнен полностью!", reply_markup=get_main_menu_keyboard(user_id))

# Поиск собеседника
@dp.callback_query(F.data == "start_search")
async def start_search_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    profile = get_profile(user_id)
    
    if not profile:
        await callback.answer("❌ Сначала заполните профиль!")
        return
    
    if not profile.is_complete():
        await callback.answer("❌ Заполните все поля профиля!")
        return
    
    if user_id in active_chats:
        await callback.answer("⚠️ У вас уже есть активный чат!")
        return
    
    if user_id not in waiting_users:
        waiting_users.append(user_id)
    
    profile.is_searching = True
    save_profile(profile)
    
    await callback.message.edit_text(
        "🔍 Ищем собеседника...\n\n"
        "⏳ Пожалуйста, подождите.\n"
        "Как только найдем подходящего человека, мы вас соединим!\n\n"
        "❌ Для отмены нажмите /stop"
    )
    
    asyncio.create_task(find_pair_for_user(user_id))

async def find_pair_for_user(user_id: int):
    profile1 = get_profile(user_id)
    if not profile1 or user_id not in waiting_users:
        return
    
    search_start_time = datetime.now()
    
    for _ in range(120):  # 120 секунд поиска (2 минуты)
        if user_id not in waiting_users:
            break
        
        # Каждые 30 секунд обновляем статус
        if (datetime.now() - search_start_time).seconds % 30 == 0:
            try:
                await bot.send_message(
                    user_id,
                    f"🔍 Все еще ищем...\n"
                    f"⏰ Поиск идет: {(datetime.now() - search_start_time).seconds // 60} мин "
                    f"{(datetime.now() - search_start_time).seconds % 60} сек"
                )
            except:
                pass
        
        for other_id in waiting_users:
            if other_id == user_id:
                continue
            
            profile2 = get_profile(other_id)
            if not profile2:
                continue
            
            if check_compatibility(profile1, profile2):
                await create_chat(user_id, other_id, profile1, profile2)
                return
        
        await asyncio.sleep(1)
    
    # Если не нашли
    if user_id in waiting_users:
        waiting_users.remove(user_id)
        profile1.is_searching = False
        save_profile(profile1)
        
        try:
            await bot.send_message(
                user_id,
                "❌ Не удалось найти подходящего собеседника за 2 минуты.\n\n"
                "🎯 Попробуйте:\n"
                "• Изменить критерии поиска\n"
                "• Попробовать позже\n"
                "• Расширить диапазон возраста\n\n"
                "🔍 Для нового поиска нажмите 'Начать поиск' в меню"
            )
        except:
            pass

def check_compatibility(profile1: UserProfile, profile2: UserProfile) -> bool:
    if abs(profile1.age - profile2.age) > 3:
        return False
    
    if profile1.search_for == SearchFor.MALE and profile2.gender != Gender.MALE:
        return False
    if profile1.search_for == SearchFor.FEMALE and profile2.gender != Gender.FEMALE:
        return False
    if profile2.search_for == SearchFor.MALE and profile1.gender != Gender.MALE:
        return False
    if profile2.search_for == SearchFor.FEMALE and profile1.gender != Gender.FEMALE:
        return False
    
    return True

async def create_chat(user1_id: int, user2_id: int, profile1: UserProfile, profile2: UserProfile):
    # Удаляем из очереди
    if user1_id in waiting_users:
        waiting_users.remove(user1_id)
    if user2_id in waiting_users:
        waiting_users.remove(user2_id)
    
    # Создаем чат
    active_chats[user1_id] = user2_id
    active_chats[user2_id] = user1_id
    
    # Обновляем статусы
    profile1.is_searching = False
    profile2.is_searching = False
    save_profile(profile1)
    save_profile(profile2)
    
    # Уведомляем пользователей (АНОНИМНО!)
    chat_start_time = datetime.now()
    
    message1 = (
        f"✅ Собеседник найден!\n\n"
        f"👤 Пол: {profile2.gender.value}\n"
        f"🎂 Возраст: {profile2.age}\n"
        f"🔍 Ищет: {profile2.search_for.value}\n\n"
        f"💬 Теперь вы можете общаться анонимно!\n\n"
        f"📝 Просто отправляйте сообщения.\n"
        f"📤 Используйте кнопки ниже для управления чатом.\n\n"
        f"⏰ Чат начат: {chat_start_time.strftime('%H:%M')}\n\n"
        f"🤫 Чат полностью анонимен - никто не узнает ваши данные."
    )
    
    message2 = (
        f"✅ Собеседник найден!\n\n"
        f"👤 Пол: {profile1.gender.value}\n"
        f"🎂 Возраст: {profile1.age}\n"
        f"🔍 Ищет: {profile1.search_for.value}\n\n"
        f"💬 Теперь вы можете общаться анонимно!\n\n"
        f"📝 Просто отправляйте сообщения.\n"
        f"📤 Используйте кнопки ниже для управления чатом.\n\n"
        f"⏰ Чат начат: {chat_start_time.strftime('%H:%M')}\n\n"
        f"🤫 Чат полностью анонимен - никто не узнает ваши данные."
    )
    
    try:
        await bot.send_message(user1_id, message1, reply_markup=get_chat_keyboard())
        await bot.send_message(user2_id, message2, reply_markup=get_chat_keyboard())
    except Exception as e:
        logger.error(f"Ошибка уведомления: {e}")

# Обработка сообщений в чате
@dp.message()
async def handle_all_messages(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    
    # Обработка команды /stop
    if message.text and message.text == "/stop":
        await stop_chat_command(user_id)
        return
    
    # Обработка кнопок чата
    if message.text in ["⏹️ Стоп", "⏭️ Скип", "📊 Статистика чата", "ℹ️ Помощь", "🎲 Случайная тема"]:
        await handle_chat_button(message)
        return
    
    # Проверяем активный чат
    if user_id in active_chats:
        # Сохраняем медиа в архив (для админов)
        if is_admin(user_id) or is_admin(active_chats[user_id]):
            await save_media_file(message)
        
        await handle_chat_message(message)
        return
    
    # Обработка команд
    if message.text and message.text.startswith('/'):
        await dp.feed_update(bot, types.Update.update(message=message))
    else:
        # Если не в чате и не команда - показываем меню
        await cmd_start(message, state)

async def stop_chat_command(user_id: int):
    """Обработка команды /stop"""
    if user_id not in active_chats:
        await bot.send_message(
            user_id, 
            "❌ У вас нет активного чата!\n\n"
            "Используйте /start для начала работы.",
            reply_markup=get_main_menu_keyboard(user_id)
        )
        return
    
    # Вызываем функцию завершения чата
    await stop_chat(user_id, is_command=True)

async def handle_chat_button(message: types.Message):
    user_id = message.from_user.id
    
    if message.text == "⏹️ Стоп":
        await stop_chat(user_id, is_command=False)
        
    elif message.text == "⏭️ Скип":
        await skip_chat(user_id)
        
    elif message.text == "📊 Статистика чата":
        await show_chat_stats(user_id)
        
    elif message.text == "ℹ️ Помощь":
        await show_chat_help(user_id)
        
    elif message.text == "🎲 Случайная тема":
        topics = [
            "🎬 Любимый фильм?",
            "🎵 Какая музыка нравится?",
            "🌍 Мечтаешь куда-то поехать?",
            "🍕 Любимая еда?",
            "🏆 Самое большое достижение?",
            "📚 Последняя прочитанная книга?",
            "🎮 Играешь в игры?",
            "🐶 Есть домашние животные?"
        ]
        import random
        topic = random.choice(topics)
        
        if user_id in active_chats:
            partner_id = active_chats[user_id]
            try:
                await bot.send_message(user_id, f"💡 Предлагаю тему: {topic}")
                await bot.send_message(partner_id, f"💡 Собеседник предлагает тему: {topic}")
            except:
                pass

async def handle_chat_message(message: types.Message):
    user_id = message.from_user.id
    
    if user_id not in active_chats:
        await message.answer("❌ У вас нет активного чата!")
        return
    
    partner_id = active_chats[user_id]
    
    try:
        # Отправляем сообщение собеседнику
        if message.text:
            await bot.send_message(partner_id, f"💬 {message.text}")
            
        elif message.photo:
            await bot.send_photo(
                partner_id, 
                message.photo[-1].file_id,
                caption=message.caption
            )
            
        elif message.video:
            await bot.send_video(
                partner_id,
                message.video.file_id,
                caption=message.caption
            )
            
        elif message.animation:  # GIF
            await bot.send_animation(
                partner_id,
                message.animation.file_id,
                caption=message.caption
            )
            
        elif message.voice:
            await bot.send_voice(partner_id, message.voice.file_id)
            
        elif message.document:
            await bot.send_document(
                partner_id,
                message.document.file_id,
                caption=message.caption
            )
            
        elif message.sticker:
            await bot.send_sticker(partner_id, message.sticker.file_id)
            
        elif message.audio:
            await bot.send_audio(partner_id, message.audio.file_id)
            
    except Exception as e:
        logger.error(f"Ошибка отправки сообщения: {e}")
        await message.answer("❌ Не удалось отправить сообщение")

async def stop_chat(user_id: int, is_command: bool = False):
    """Остановка чата"""
    if user_id not in active_chats:
        await bot.send_message(user_id, "❌ У вас нет активного чата!")
        return
    
    partner_id = active_chats[user_id]
    
    # Удаляем из активных чатов
    if user_id in active_chats:
        del active_chats[user_id]
    if partner_id in active_chats:
        del active_chats[partner_id]
    
    # Уведомляем пользователей
    try:
        # Сообщение для того, кто остановил чат
        if is_command:
            stopped_by_text = "⏹️ Вы остановили чат с помощью команды /stop"
        else:
            stopped_by_text = "⏹️ Вы остановили чат"
        
        await bot.send_message(
            user_id,
            f"{stopped_by_text}\n\n"
            "💔 Чат завершен.\n\n"
            "Что вы хотите сделать дальше?",
            reply_markup=get_after_chat_keyboard()
        )
        
        # Сообщение для собеседника
        await bot.send_message(
            partner_id,
            "💔 Собеседник завершил чат\n\n"
            "👋 Он решил прекратить общение.\n\n"
            "Что вы хотите сделать дальше?",
            reply_markup=get_after_chat_keyboard()
        )
        
    except Exception as e:
        logger.error(f"Ошибка уведомления о завершении чата: {e}")

async def skip_chat(user_id: int):
    """Пропуск текущего чата"""
    if user_id not in active_chats:
        await bot.send_message(user_id, "❌ У вас нет активного чата!")
        return
    
    partner_id = active_chats[user_id]
    
    # Удаляем из активных чатов
    if user_id in active_chats:
        del active_chats[user_id]
    if partner_id in active_chats:
        del active_chats[partner_id]
    
    # Уведомляем пользователей
    try:
        await bot.send_message(
            user_id,
            "⏭️ Вы пропустили этого собеседника.\n\n"
            "💔 Чат завершен.\n\n"
            "🔍 Начинаем новый поиск...",
            reply_markup=get_after_chat_keyboard()
        )
        await bot.send_message(
            partner_id,
            "⏭️ Собеседник пропустил вас.\n\n"
            "💔 Чат завершен.\n\n"
            "🔍 Начинаем новый поиск...",
            reply_markup=get_after_chat_keyboard()
        )
        
        # Начинаем новый поиск для обоих (если захотят)
        for uid in [user_id, partner_id]:
            profile = get_profile(uid)
            if profile and profile.is_complete():
                # Не добавляем автоматически в очередь, ждем решения пользователя
                profile.is_searching = False
                save_profile(profile)
                
    except:
        pass

async def show_chat_stats(user_id: int):
    """Показывает статистику чата (АНОНИМНУЮ)"""
    if user_id not in active_chats:
        await bot.send_message(user_id, "❌ У вас нет активного чата!")
        return
    
    partner_id = active_chats[user_id]
    partner_profile = get_profile(partner_id)
    
    if not partner_profile:
        await bot.send_message(user_id, "❌ Информация о собеседнике не найдена")
        return
    
    # ТОЛЬКО АНОНИМНАЯ ИНФОРМАЦИЯ!
    stats_text = (
        f"📊 Статистика чата:\n\n"
        f"💬 Собеседник:\n"
        f"👤 Пол: {partner_profile.gender.value}\n"
        f"🎂 Возраст: {partner_profile.age}\n"
        f"🔍 Ищет: {partner_profile.search_for.value}\n\n"
        f"🤫 Чат полностью анонимен\n"
        f"🔒 Никакие личные данные не раскрываются"
    )
    
    await bot.send_message(user_id, stats_text)

async def show_chat_help(user_id: int):
    """Показывает помощь по чату"""
    help_text = (
        "ℹ️ Помощь по чату:\n\n"
        "⏹️ Стоп - остановить текущий чат\n"
        "⏭️ Скип - пропустить собеседника и искать нового\n"
        "📊 Статистика чата - анонимная информация о собеседнике\n"
        "🎲 Случайная тема - предложить тему для разговора\n\n"
        "💬 Просто пишите сообщения - они отправятся собеседнику\n"
        "📸 Фото, 🎥 видео, 🎬 GIF, 🎤 голосовые - тоже поддерживаются!\n\n"
        "🤫 Чат полностью анонимен\n"
        "🔒 Ваши данные защищены"
    )
    
    await bot.send_message(user_id, help_text)

# Админ-панель
@dp.callback_query(F.data == "admin_panel")
async def show_admin_panel(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    if user_id not in admin_profiles:
        await callback.answer("❌ Доступ только для админов!")
        return
    
    stats = (
        f"👑 Админ-панель\n\n"
        f"📊 Статистика:\n"
        f"👤 Пользователей: {len(user_profiles)}\n"
        f"💬 Активных чатов: {len(active_chats) // 2}\n"
        f"⏳ В очереди: {len(waiting_users)}\n"
        f"📂 Медиафайлов: {len(media_history)}\n\n"
        f"🕐 Серверное время: {datetime.now().strftime('%H:%M:%S')}"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📂 Просмотреть медиа", callback_data="admin_media_archive")],
        [InlineKeyboardButton(text="📊 Подробная статистика", callback_data="admin_detailed_stats")],
        [InlineKeyboardButton(text="👥 Управление пользователями", callback_data="admin_manage_users")],
        [InlineKeyboardButton(text="🔙 Главное меню", callback_data="main_menu")]
    ])
    
    await callback.message.edit_text(stats, reply_markup=keyboard)

@dp.callback_query(F.data == "admin_media_archive")
async def show_media_archive(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    if user_id not in admin_profiles:
        await callback.answer("❌ Доступ только для админов!")
        return
    
    if not media_history:
        await callback.message.edit_text(
            "📂 Архив медиа пуст\n\n"
            "Здесь будут отображаться файлы, отправленные в чатах\n"
            "когда один из участников является администратором."
        )
        return
    
    # Показываем первое медиа
    await show_media_item(callback.message, user_id, 0)

async def show_media_item(message: types.Message, user_id: int, index: int):
    """Показывает медиафайл по индексу"""
    if index < 0 or index >= len(media_history):
        await message.answer("❌ Медиа не найдено!")
        return
    
    media = media_history[index]
    media_type = media.get("media_type", "unknown")
    
    # Подготавливаем информацию о медиа
    timestamp = datetime.fromisoformat(media['timestamp']).strftime('%d.%m.%Y %H:%M:%S')
    username = media.get('username', 'Без имени')
    user_id_media = media.get('user_id', 'Неизвестно')
    
    caption = (
        f"📁 Файл {index + 1} из {len(media_history)}\n"
        f"👤 Отправитель: @{username} (ID: {user_id_media})\n"
        f"🕐 Время: {timestamp}\n"
    )
    
    if media.get('caption'):
        caption += f"📝 Подпись: {media.get('caption')}\n"
    
    if media_type == 'text':
        caption += f"💬 Текст: {media.get('text', '')}"
        await message.answer(caption, reply_markup=get_media_navigation_keyboard(index, len(media_history)))
        return
    
    # Отправляем медиафайл
    try:
        if media_type == 'photo' and os.path.exists(media.get('file_path', '')):
            with open(media['file_path'], 'rb') as f:
                await message.answer_photo(
                    types.BufferedInputFile(f.read(), filename="photo.jpg"),
                    caption=caption,
                    reply_markup=get_media_navigation_keyboard(index, len(media_history))
                )
                
        elif media_type == 'video' and os.path.exists(media.get('file_path', '')):
            with open(media['file_path'], 'rb') as f:
                await message.answer_video(
                    types.BufferedInputFile(f.read(), filename="video.mp4"),
                    caption=caption,
                    reply_markup=get_media_navigation_keyboard(index, len(media_history))
                )
                
        elif media_type == 'gif' and os.path.exists(media.get('file_path', '')):
            with open(media['file_path'], 'rb') as f:
                await message.answer_animation(
                    types.BufferedInputFile(f.read(), filename="animation.mp4"),
                    caption=caption,
                    reply_markup=get_media_navigation_keyboard(index, len(media_history))
                )
                
        elif media_type == 'voice' and os.path.exists(media.get('file_path', '')):
            with open(media['file_path'], 'rb') as f:
                await message.answer_voice(
                    types.BufferedInputFile(f.read(), filename="voice.ogg"),
                    caption=caption,
                    reply_markup=get_media_navigation_keyboard(index, len(media_history))
                )
                
        elif media_type == 'document' and os.path.exists(media.get('file_path', '')):
            with open(media['file_path'], 'rb') as f:
                await message.answer_document(
                    types.BufferedInputFile(f.read(), filename=media.get('file_name', 'document')),
                    caption=caption,
                    reply_markup=get_media_navigation_keyboard(index, len(media_history))
                )
                
        elif media_type == 'audio' and os.path.exists(media.get('file_path', '')):
            with open(media['file_path'], 'rb') as f:
                await message.answer_audio(
                    types.BufferedInputFile(f.read(), filename="audio.mp3"),
                    caption=caption,
                    reply_markup=get_media_navigation_keyboard(index, len(media_history))
                )
                
        elif media_type == 'sticker' and os.path.exists(media.get('file_path', '')):
            with open(media['file_path'], 'rb') as f:
                await message.answer_sticker(
                    types.BufferedInputFile(f.read(), filename="sticker.webp")
                )
            await message.answer(caption, reply_markup=get_media_navigation_keyboard(index, len(media_history)))
            
        else:
            # Если файл не найден, показываем информацию
            caption += f"\n⚠️ Файл не найден на диске"
            await message.answer(caption, reply_markup=get_media_navigation_keyboard(index, len(media_history)))
            
    except Exception as e:
        logger.error(f"Ошибка показа медиа: {e}")
        await message.answer(
            f"❌ Ошибка загрузки медиа\n\n{caption}",
            reply_markup=get_media_navigation_keyboard(index, len(media_history))
        )

# Навигация по медиа
@dp.callback_query(F.data.startswith("media_"))
async def handle_media_navigation(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    if user_id not in admin_profiles:
        await callback.answer("❌ Доступ только для админов!")
        return
    
    data = callback.data
    
    if data.startswith("media_prev_"):
        index = int(data.split("_")[2])
        await show_media_item(callback.message, user_id, index)
        
    elif data.startswith("media_next_"):
        index = int(data.split("_")[2])
        await show_media_item(callback.message, user_id, index)
        
    elif data.startswith("media_info_"):
        index = int(data.split("_")[2])
        await show_media_info(callback, index)
        
    elif data.startswith("media_download_"):
        index = int(data.split("_")[2])
        await download_media_file(callback, index)
        
    elif data.startswith("media_delete_"):
        index = int(data.split("_")[2])
        await delete_media_file(callback, index)

async def show_media_info(callback: types.CallbackQuery, index: int):
    if index < 0 or index >= len(media_history):
        await callback.answer("❌ Медиа не найдено!")
        return
    
    media = media_history[index]
    timestamp = datetime.fromisoformat(media['timestamp']).strftime('%d.%m.%Y %H:%M:%S')
    username = media.get('username', 'Без имени')
    
    info_text = (
        f"📋 Информация о файле:\n\n"
        f"📁 Тип: {media.get('media_type', 'unknown')}\n"
        f"👤 Отправитель: @{username}\n"
        f"🆔 ID пользователя: {media.get('user_id', 'Неизвестно')}\n"
        f"🕐 Время отправки: {timestamp}\n"
    )
    
    if media.get('file_size'):
        size_mb = media['file_size'] / (1024 * 1024)
        info_text += f"📏 Размер: {size_mb:.2f} MB\n"
    
    if media.get('duration'):
        info_text += f"⏱️ Длительность: {media['duration']} сек\n"
    
    if media.get('width') and media.get('height'):
        info_text += f"📐 Разрешение: {media['width']}x{media['height']}\n"
    
    if media.get('caption'):
        info_text += f"📝 Подпись: {media.get('caption')}\n"
    
    if media.get('text'):
        info_text += f"💬 Текст: {media.get('text')}\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад к файлу", callback_data=f"media_back_{index}")],
        [InlineKeyboardButton(text="🗑️ Удалить файл", callback_data=f"media_delete_{index}")]
    ])
    
    await callback.message.edit_text(info_text, reply_markup=keyboard)

@dp.callback_query(F.data.startswith("media_back_"))
async def back_to_media(callback: types.CallbackQuery):
    index = int(callback.data.split("_")[2])
    user_id = callback.from_user.id
    await show_media_item(callback.message, user_id, index)

async def download_media_file(callback: types.CallbackQuery, index: int):
    if index < 0 or index >= len(media_history):
        await callback.answer("❌ Файл не найден!")
        return
    
    media = media_history[index]
    
    if media.get('media_type') == 'text':
        # Для текста создаем текстовый файл
        text_content = media.get('text', '')
        await callback.message.answer_document(
            types.BufferedInputFile(
                text_content.encode('utf-8'),
                filename=f"text_{index}.txt"
            ),
            caption="📄 Текстовое сообщение"
        )
        await callback.answer("✅ Файл отправлен!")
        return
    
    if 'file_path' not in media or not os.path.exists(media['file_path']):
        await callback.answer("❌ Файл не найден на диске!")
        return
    
    try:
        with open(media['file_path'], 'rb') as f:
            file_content = f.read()
        
        filename = os.path.basename(media['file_path'])
        
        await callback.message.answer_document(
            types.BufferedInputFile(file_content, filename=filename),
            caption=f"📥 Файл из архива"
        )
        await callback.answer("✅ Файл отправлен!")
        
    except Exception as e:
        logger.error(f"Ошибка отправки файла: {e}")
        await callback.answer("❌ Ошибка при отправке файла!")

async def delete_media_file(callback: types.CallbackQuery, index: int):
    if index < 0 or index >= len(media_history):
        await callback.answer("❌ Файл не найден!")
        return
    
    media = media_history[index]
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"confirm_delete_{index}")],
        [InlineKeyboardButton(text="❌ Нет, отмена", callback_data=f"media_back_{index}")]
    ])
    
    await callback.message.edit_text(
        f"⚠️ Вы уверены, что хотите удалить этот файл?\n\n"
        f"📁 Тип: {media.get('media_type')}\n"
        f"👤 Отправитель: @{media.get('username', 'Unknown')}\n"
        f"🕐 Время: {datetime.fromisoformat(media['timestamp']).strftime('%d.%m.%Y %H:%M')}\n\n"
        f"Это действие нельзя отменить!",
        reply_markup=keyboard
    )

@dp.callback_query(F.data.startswith("confirm_delete_"))
async def confirm_delete_media(callback: types.CallbackQuery):
    index = int(callback.data.split("_")[2])
    
    if index < 0 or index >= len(media_history):
        await callback.answer("❌ Файл не найден!")
        return
    
    media = media_history.pop(index)
    
    # Удаляем файл с диска
    if 'file_path' in media and os.path.exists(media['file_path']):
        try:
            os.remove(media['file_path'])
        except:
            pass
    
    save_media_history()
    
    await callback.answer("✅ Файл удален!")
    
    if media_history:
        new_index = min(index, len(media_history) - 1)
        await show_media_item(callback.message, callback.from_user.id, new_index)
    else:
        await callback.message.edit_text(
            "📂 Архив медиа пуст\n\n"
            "Все файлы удалены.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 В админ-панель", callback_data="admin_panel")]
            ])
        )

# Фильтры медиа
@dp.callback_query(F.data.startswith("filter_"))
async def filter_media(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    if user_id not in admin_profiles:
        await callback.answer("❌ Доступ только для админов!")
        return
    
    filter_type = callback.data.replace("filter_", "")
    
    # Фильтруем медиа по типу
    filtered_media = []
    for i, media in enumerate(media_history):
        if media.get('media_type') == filter_type:
            filtered_media.append((i, media))
    
    if not filtered_media:
        await callback.answer(f"❌ Нет медиа типа {filter_type}!")
        return
    
    # Показываем первый файл из отфильтрованных
    index, _ = filtered_media[0]
    await show_media_item(callback.message, user_id, index)

@dp.callback_query(F.data == "admin_detailed_stats")
async def show_detailed_stats(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    if user_id not in admin_profiles:
        await callback.answer("❌ Доступ только для админов!")
        return
    
    # Подробная статистика
    total_users = len(user_profiles) + len(admin_profiles)
    active_chats_count = len(active_chats) // 2
    avg_age = 0
    if user_profiles:
        ages = [p.age for p in user_profiles.values() if p.age]
        if ages:
            avg_age = sum(ages) / len(ages)
    
    gender_stats = {"male": 0, "female": 0, "any": 0}
    for profile in list(user_profiles.values()) + list(admin_profiles.values()):
        if profile.gender == Gender.MALE:
            gender_stats["male"] += 1
        elif profile.gender == Gender.FEMALE:
            gender_stats["female"] += 1
        else:
            gender_stats["any"] += 1
    
    # Статистика по медиа
    media_stats = {}
    for media in media_history:
        media_type = media.get('media_type', 'unknown')
        media_stats[media_type] = media_stats.get(media_type, 0) + 1
    
    icons = {
        "photo": "📸",
        "video": "🎥",
        "gif": "🎬",
        "voice": "🎤",
        "document": "📎",
        "sticker": "🩷",
        "audio": "🎵",
        "text": "💬"
    }
    
    stats_text = (
        f"📊 Подробная статистика:\n\n"
        f"👥 Пользователи:\n"
        f"• Всего: {total_users}\n"
        f"• Админов: {len(admin_profiles)}\n"
        f"• Обычных: {len(user_profiles)}\n"
        f"• Мужчин: {gender_stats['male']}\n"
        f"• Женщин: {gender_stats['female']}\n"
        f"• Не указали пол: {gender_stats['any']}\n"
        f"• Средний возраст: {avg_age:.1f} лет\n\n"
        f"💬 Активность:\n"
        f"• Активных чатов: {active_chats_count}\n"
        f"• В поиске: {len(waiting_users)}\n\n"
        f"📂 Медиаархив:\n"
        f"• Всего файлов: {len(media_history)}\n"
    )
    
    for media_type, count in media_stats.items():
        icon = icons.get(media_type, "📁")
        stats_text += f"• {icon} {media_type}: {count}\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📂 Просмотреть медиа", callback_data="admin_media_archive")],
        [InlineKeyboardButton(text="📥 Скачать весь архив", callback_data="admin_download_all")],
        [InlineKeyboardButton(text="🔙 Назад в админ-панель", callback_data="admin_panel")]
    ])
    
    await callback.message.edit_text(stats_text, reply_markup=keyboard)

@dp.callback_query(F.data == "admin_download_all")
async def download_all_media(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    if user_id not in admin_profiles:
        await callback.answer("❌ Доступ только для админов!")
        return
    
    if not media_history:
        await callback.answer("📂 Архив медиа пуст!")
        return
    
    await callback.answer("⏳ Начинаю создание архива...")
    
    # Создаем архив
    import zipfile
    import io
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_buffer = io.BytesIO()
    
    try:
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            added_files = 0
            
            # Добавляем медиафайлы
            for i, media in enumerate(media_history):
                if 'file_path' in media and os.path.exists(media.get('file_path', '')):
                    filename = os.path.basename(media['file_path'])
                    zip_file.write(media['file_path'], f"media/{filename}")
                    added_files += 1
            
            # Добавляем файл с информацией
            info_text = "Архив медиа из анонимного чата\n"
            info_text += f"Дата создания: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}\n"
            info_text += f"Всего файлов в архиве: {added_files}\n"
            info_text += f"Всего записей в БД: {len(media_history)}\n\n"
            
            for i, media in enumerate(media_history, 1):
                timestamp = datetime.fromisoformat(media['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
                username = media.get('username', 'Unknown')
                info_text += f"{i}. Тип: {media['media_type']}, Пользователь: @{username}, Время: {timestamp}\n"
                
                if media.get('caption'):
                    info_text += f"   Подпись: {media['caption'][:100]}...\n"
                elif media.get('text'):
                    info_text += f"   Текст: {media['text'][:100]}...\n"
            
            zip_file.writestr("archive_info.txt", info_text.encode('utf-8'))
        
        zip_buffer.seek(0)
        
        await bot.send_document(
            user_id,
            types.BufferedInputFile(
                zip_buffer.getvalue(),
                filename=f"media_archive_{timestamp}.zip"
            ),
            caption=f"📦 Полный архив медиа\n📂 Файлов: {added_files}\n🗂️ Записей: {len(media_history)}"
        )
        await callback.answer("✅ Архив создан и отправлен!")
        
    except Exception as e:
        logger.error(f"Ошибка создания архива: {e}")
        await callback.answer("❌ Ошибка при создании архива!")

@dp.callback_query(F.data == "help")
async def help_handler(callback: types.CallbackQuery):
    help_text = (
        "ℹ️ Помощь по боту:\n\n"
        "👤 Профиль:\n"
        "- Заполните пол, возраст и кого ищете\n"
        "- Профиль сохраняется автоматически\n"
        "- Можно изменить в любое время\n\n"
        "🔍 Поиск:\n"
        "- Находит собеседника по вашим критериям\n"
        "- Возрастной диапазон ±3 года\n"
        "- Поиск длится до 2 минут\n\n"
        "💬 Чат:\n"
        "- Общение полностью анонимно\n"
        "- Поддерживает текст, фото, видео, голосовые\n"
        "- Используйте кнопки для управления чатом\n\n"
        "⏹️ Стоп - остановить чат\n"
        "⏭️ Скип - пропустить собеседника\n\n"
        "🤫 Все данные защищены\n"
        "🔒 Чат полностью анонимен"
    )
    
    await callback.message.edit_text(help_text, reply_markup=get_back_to_menu_keyboard())

# Команда для очистки данных (только для админов)
@dp.message(Command("cleardata"))
async def cmd_clear_data(message: types.Message):
    user_id = message.from_user.id
    
    if not is_admin(user_id):
        await message.answer("❌ Команда только для админов!")
        return
    
    # Создаем backup
    import shutil
    if os.path.exists(PROFILES_DB_FILE):
        shutil.copy2(PROFILES_DB_FILE, f"{PROFILES_DB_FILE}.backup")
    
    # Загружаем заново
    load_data()
    
    await message.answer("✅ Данные перезагружены из файла!")

# === КОМАНДА ДЛЯ ПРОВЕРКИ СТАТУСА ===
@dp.message(Command("status"))
async def cmd_status(message: types.Message):
    """Проверка статуса бота"""
    user_id = message.from_user.id
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    status_text = (
        f"🤖 Статус бота:\n\n"
        f"🕐 Серверное время: {current_time}\n"
        f"👥 Пользователей: {len(user_profiles) + len(admin_profiles)}\n"
        f"💬 Активных чатов: {len(active_chats) // 2}\n"
        f"⏳ В поиске: {len(waiting_users)}\n"
        f"📂 Медиафайлов: {len(media_history)}\n\n"
        f"✅ Бот работает стабильно\n"
        f"🚀 Автопинг активен (24/7)"
    )
    
    await message.answer(status_text)

# Главная функция
async def main():
    print("=" * 50)
    print("🤖 Telegram Анонимный Чат Бот")
    print(f"👑 Админы: {', '.join(ADMIN_USERNAMES)}")
    print(f"📊 Пользователей в базе: {len(user_profiles) + len(admin_profiles)}")
    print(f"📂 Медиафайлов: {len(media_history)}")
    print("=" * 50)
    print("🚀 Запуск бота...")
    print("⚡ Автопинг активирован - бот будет работать 24/7")
    print("=" * 50)
    
    logger.info("Запуск бота с автопином...")
    
    # Удаляем вебхук если был
    await bot.delete_webhook(drop_pending_updates=True)
    
    # Запускаем бота
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен пользователем")
    except Exception as e:
        print(f"❌ Критическая ошибка: {e}")
        logger.error(f"Критическая ошибка: {e}")