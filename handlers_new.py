"""
Обновленный handlers.py с красивыми кнопками и улучшенным UI
"""

from aiogram import Router, types, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import WebAppInfo
from ai_client import ask_ai
import lesson_generator as lesson_generator_module
from repositories import user_repo, question_repo, lesson_repo, dictionary_repo, result_repo, chat_repo, user_error_repo
from learning_utils import (
    DIALOGUE_SCENARIOS,
    ERROR_TOPIC_TITLES,
    LEVEL_EMOJI,
    LEVEL_NAMES,
    build_recommendations,
    detect_error_topics,
    define_word,
    dialogue_feedback,
    dialogue_prompt,
    dialogue_scenario,
    estimate_level,
    evaluate_translation,
    grammar_exercises_for_level,
    normalize_level,
    sanitize_chat_message,
    translation_exercises_for_level,
    translate_word,
    visible_lesson_levels,
    xp_for_score,
)
from translation_client import translate_words_english_to_russian

# Импортируем URL из конфига
try:
    from config import WEBAPP_URL
    print(f"🌐 WEBAPP_URL загружен: {WEBAPP_URL}")
except ImportError:
    WEBAPP_URL = None
    print("⚠️ WEBAPP_URL не найден")
from word_analyzer import word_analyzer
import asyncio
import html
import re
import random
import json
import ast

router = Router()


def word_translation_from_analysis(word_data: dict) -> str:
    translation = str(word_data.get("translation") or "").strip()
    if translation and translation != "перевод уточните в словаре":
        return translation[:200]
    fallback = translate_word(word_data.get("word", ""))
    return "" if fallback == "перевод уточните в словаре" else fallback


def word_definition_from_analysis(word_data: dict) -> str:
    parts = []
    note = str(word_data.get("ai_note") or "").strip()
    example_ru = str(word_data.get("example_ru") or "").strip()
    if note:
        parts.append(note)
    if example_ru:
        parts.append(f"Пример для перевода: {example_ru}")
    if parts:
        return " ".join(parts)[:1000]
    return define_word(word_data.get("word", ""), word_data.get("difficulty", 1))


def enrich_missing_word_translations(words: list[dict], level: object) -> list[dict]:
    missing = [
        str(item.get("word", "")).strip().lower()
        for item in words
        if str(item.get("word", "")).strip()
        and not word_translation_from_analysis(item)
    ]
    if not missing:
        return words

    translations: dict[str, str] = translate_words_english_to_russian(missing)
    missing = [word for word in missing if word not in translations]

    for start in range(0, len(missing), 8):
        chunk = missing[start:start + 8]
        raw = ask_ai(
            "Ты преподаватель английского. Переведи слова на русский. "
            "Верни строго JSON-объект, где ключ — английское слово, значение — короткий русский перевод. "
            "Без markdown и пояснений.",
            f"Уровень ученика: {normalize_level(level)}\nСлова: {', '.join(chunk)}",
            0.1,
        )
        if not raw:
            continue
        cleaned = re.sub(r"```json\n?", "", raw, flags=re.IGNORECASE)
        cleaned = re.sub(r"```\n?", "", cleaned).strip()
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            for key, value in parsed.items():
                cleaned_key = str(key).strip().lower()
                cleaned_value = str(value).strip()
                if cleaned_key and cleaned_value:
                    translations[cleaned_key] = cleaned_value[:200]

    for item in words:
        word = str(item.get("word", "")).strip().lower()
        if word in translations:
            item["translation"] = translations[word]
    return words

# ==================== СОСТОЯНИЯ ====================

class TestStates(StatesGroup):
    TESTING = State()
    WORD_ANALYSIS = State()
    AI_GAME = State()
    GRAMMAR_CHECK = State()
    TRANSLATION = State()
    TRANSLATION_EXERCISE = State()
    CLIENT_CONVERSATION = State()
    DICTIONARY_UPLOAD = State()
    CHAT_MESSAGE = State()

# ==================== КЛАВИАТУРЫ ====================

def get_main_menu_keyboard(webapp_url: str = None):
    """Красивое главное меню с Mini App"""
    builder = InlineKeyboardBuilder()
    
    # Первый ряд - основные функции
    builder.button(text="📚 Уроки", callback_data="menu_lessons")
    builder.button(text="📝 Тест уровня", callback_data="menu_test")
    
    # Второй ряд - практика
    builder.button(text="🎮 Игры", callback_data="menu_games")
    builder.button(text="📖 Словарь", callback_data="menu_dictionary")
    
    # Третий ряд - статистика
    builder.button(text="👤 Профиль", callback_data="menu_profile")
    builder.button(text="📊 Прогресс", callback_data="menu_progress")
    builder.button(text="💬 Чат", callback_data="menu_chat")
    
    # Четвертый ряд - Mini App и помощь
    if webapp_url:
        builder.button(text="🌐 Открыть Mini App", web_app=WebAppInfo(url=webapp_url))
    builder.button(text="❓ Помощь", callback_data="menu_help")
    
    builder.adjust(2, 2, 2, 1, 2 if webapp_url else 1)
    return builder.as_markup()

def get_games_keyboard():
    """Меню игр и упражнений"""
    builder = InlineKeyboardBuilder()
    
    builder.button(text="🎭 Разговор с ИИ", callback_data="game_ai_talk")
    builder.button(text="📝 Грамматика", callback_data="game_grammar")
    builder.button(text="🔄 Перевод", callback_data="game_translate")
    builder.button(text="🔍 Анализ слов", callback_data="game_words")
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    
    builder.adjust(2, 2, 1)
    return builder.as_markup()

def get_lessons_keyboard(lessons):
    """Красивое меню уроков"""
    builder = InlineKeyboardBuilder()
    
    levels_emoji = {"A1": "🟢", "A2": "🔵", "B1": "🟡", "B2": "🟠", "C1": "🔴",
                    1: "🟢", 2: "🔵", 3: "🟡", 4: "🟠", 5: "🔴"}
    
    for lesson in lessons:
        emoji = levels_emoji.get(normalize_level(lesson.level), "📚")
        builder.button(
            text=f"{emoji} {normalize_level(lesson.level)} · {lesson.name}",
            callback_data=f"lesson_id_{lesson.id}"
        )
    
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    
    # По 1 уроку в ряд + кнопка меню
    builder.adjust(*([1] * len(lessons) + [1]))
    return builder.as_markup()

def get_lesson_actions_keyboard(lesson_id):
    """Кнопки действий в уроке"""
    builder = InlineKeyboardBuilder()
    
    builder.button(text="🎯 Пройти тест", callback_data=f"lesson_test_{lesson_id}")
    builder.button(text="🔊 Слушать", callback_data=f"lesson_audio_{lesson_id}")
    builder.button(text="📖 Назад к урокам", callback_data="back_to_lessons")
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    
    builder.adjust(2, 2)
    return builder.as_markup()

def get_dictionary_keyboard():
    """Меню словаря"""
    builder = InlineKeyboardBuilder()
    
    builder.button(text="📤 Загрузить текст", callback_data="dict_upload")
    builder.button(text="📖 Мои слова", callback_data="dict_words")
    builder.button(text="📊 По сложности", callback_data="dict_difficulty")
    builder.button(text="🎯 Для изучения", callback_data="dict_to_learn")
    builder.button(text="🎓 Создать урок", callback_data="generate_lesson")
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    
    builder.adjust(2, 2, 1, 1)
    return builder.as_markup()

def get_profile_keyboard():
    """Меню профиля"""
    builder = InlineKeyboardBuilder()
    
    builder.button(text="📈 Детальная статистика", callback_data="profile_stats")
    builder.button(text="🏆 Достижения", callback_data="profile_achievements")
    builder.button(text="⚙️ Настройки", callback_data="profile_settings")
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    
    builder.adjust(1, 2, 1)
    return builder.as_markup()

# ==================== ГЛАВНОЕ МЕНЮ ====================

@router.message(F.text == "/start")
async def start_handler(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    user = user_repo.get_by_telegram_id(user_id)
    
    if not user:
        user_repo.create(user_id)
        welcome_text = """
🐝 <b>Добро пожаловать в BeeTeacher!</b>

Я - ваш персональный помощник в изучении английского языка.

✨ <b>Что я умею:</b>
• Определять ваш уровень английского
• Подбирать уроки под ваш уровень
• Анализировать тексты и выделять сложные слова
• Создавать персональные уроки
• Проводить игры для практики

🎯 <b>Начните с теста уровня!</b>
Нажмите кнопку ниже или используйте меню.
"""
    else:
        level = normalize_level(user.level)
        level_text = f"{level} {LEVEL_EMOJI[level]}" if user.level else "не определен ❓"
        lessons_passed = len(user_repo.get_lessons_passed(user_id))
        
        welcome_text = f"""
🐝 <b>С возвращением!</b>

📊 <b>Ваш профиль:</b>
├ 🎯 Уровень: <b>{level_text}</b>
├ 📚 Пройдено уроков: <b>{lessons_passed}</b>
└ 🔥 Streak: <b>0 дней</b>

<i>Выберите действие из меню ниже:</i>
"""

    await message.answer(welcome_text, reply_markup=get_main_menu_keyboard(WEBAPP_URL), parse_mode="HTML")

@router.callback_query(F.data == "back_main")
async def back_to_main_menu(callback_query: types.CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = callback_query.from_user.id
    user = user_repo.get_by_telegram_id(user_id)
    
    level = normalize_level(user.level) if user and user.level else None
    level_text = f"{level} {LEVEL_EMOJI[level]}" if level else "не определен ❓"
    
    text = f"""
🐝 <b>BeeTeacher</b>

📊 Ваш уровень: <b>{level_text}</b>

<i>Выберите действие:</i>
"""
    await callback_query.message.edit_text(text, reply_markup=get_main_menu_keyboard(WEBAPP_URL), parse_mode="HTML")

# ==================== МЕНЮ УРОКОВ ====================

@router.callback_query(F.data == "menu_lessons")
@router.message(F.text == "/lessons")
async def show_lessons_menu(event, state: FSMContext = None):
    if isinstance(event, types.CallbackQuery):
        message = event.message
        user_id = event.from_user.id
        is_callback = True
    else:
        message = event
        user_id = event.from_user.id
        is_callback = False
    
    user = user_repo.get_by_telegram_id(user_id)
    
    if not user or user.level is None:
        text = """
⚠️ <b>Уровень не определен</b>

Для доступа к урокам сначала пройдите тест!
Это займет всего 2-3 минуты.
"""
        builder = InlineKeyboardBuilder()
        builder.button(text="📝 Пройти тест", callback_data="menu_test")
        builder.button(text="🏠 Меню", callback_data="back_main")
        builder.adjust(1, 1)
        
        if is_callback:
            await message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        else:
            await message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        return
    
    level_str = normalize_level(user.level)
    allowed_levels = visible_lesson_levels(level_str)
    lessons = [
        lesson
        for lvl in allowed_levels
        for lesson in lesson_repo.get_by_level(lvl, telegram_id=user_id)
    ]
    
    passed_lessons = user_repo.get_lessons_passed(user_id)
    level_labels = ", ".join(f"{LEVEL_EMOJI[lvl]} {lvl}" for lvl in allowed_levels)
    
    text = f"""
📚 <b>Доступные уроки</b>

Ваш уровень: <b>{LEVEL_EMOJI[level_str]} {LEVEL_NAMES[level_str]}</b>
Показаны уровни: <b>{level_labels}</b>

Пройдено: {len([l for l in lessons if l.id in passed_lessons])}/{len(lessons)}

<i>Выберите урок:</i>
"""
    
    keyboard = get_lessons_keyboard(lessons)
    
    if is_callback:
        await message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    else:
        await message.answer(text, reply_markup=keyboard, parse_mode="HTML")

@router.callback_query(F.data == "back_to_lessons")
async def back_to_lessons_callback(callback_query: types.CallbackQuery, state: FSMContext):
    await show_lessons_menu(callback_query, state)

@router.callback_query(F.data.startswith("lesson_") & ~F.data.startswith("lesson_test_") & ~F.data.startswith("lesson_audio_") & ~F.data.startswith("lesson_answer_"))
async def show_lesson_content(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    lesson = None
    if callback_query.data.startswith("lesson_id_"):
        try:
            lesson_id = int(callback_query.data.split("_", 2)[2])
        except (ValueError, IndexError):
            await callback_query.answer("Ошибка!")
            return
        lesson = lesson_repo.get_by_id(lesson_id, telegram_id=user_id)
    else:
        try:
            parts = callback_query.data.split("_")
            level = parts[1]
            lesson_idx = int(parts[2])
        except (ValueError, IndexError):
            await callback_query.answer("Ошибка!")
            return

        lessons = lesson_repo.get_by_level(level, telegram_id=user_id)
        if lesson_idx < len(lessons):
            lesson = lessons[lesson_idx]

    if not lesson:
        await callback_query.answer("Урок не найден")
        return

    user = user_repo.get_by_telegram_id(user_id)
    if normalize_level(lesson.level) not in visible_lesson_levels(user.level if user else "A1"):
        await callback_query.answer("Этот уровень пока закрыт")
        return

    level = normalize_level(lesson.level)
    levels_emoji = {"A1": "🟢", "A2": "🔵", "B1": "🟡", "B2": "🟠", "C1": "🔴"}
    
    text = f"""
{levels_emoji[level]} <b>{lesson.name}</b>

{lesson.content}
"""
    
    await callback_query.message.edit_text(
        text, 
        reply_markup=get_lesson_actions_keyboard(lesson.id),
        parse_mode="HTML"
    )

# ==================== МЕНЮ ТЕСТОВ ====================

@router.callback_query(F.data == "menu_test")
@router.message(F.text == "/test")
async def start_test(event, state: FSMContext):
    if isinstance(event, types.CallbackQuery):
        message = event.message
        user_id = event.from_user.id
        is_callback = True
    else:
        message = event
        user_id = event.from_user.id
        is_callback = False
    
    # Инициализируем тест
    test_state = {
        "current_question": 0,
        "score": 0,
        "weighted_score": 0,
        "answers": []
    }
    user_repo.update_test_state(user_id, test_state)
    await state.set_state(TestStates.TESTING)
    
    questions = question_repo.get_all()
    if not questions:
        text = "❌ Вопросы теста не найдены"
        if is_callback:
            await message.edit_text(text)
        else:
            await message.answer(text)
        return
    
    question = questions[0]
    options = safe_parse_options(question.options)
    
    builder = InlineKeyboardBuilder()
    for opt in options:
        builder.button(text=opt, callback_data=f"answer_{opt}")
    builder.adjust(1)
    
    text = f"""
📝 <b>Тест определения уровня</b>

Вопрос <b>1</b> из <b>{len(questions)}</b>

{question.text}
"""
    
    if is_callback:
        await message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")

# ==================== МЕНЮ ИГР ====================

@router.callback_query(F.data == "menu_games")
async def show_games_menu(callback_query: types.CallbackQuery):
    text = """
🎮 <b>Игры и практика</b>

Выберите тип упражнения:

🎭 <b>Разговор с ИИ</b> - практика диалогов
📝 <b>Грамматика</b> - тесты по грамматике  
🔄 <b>Перевод</b> - упражнения на перевод
🔍 <b>Анализ слов</b> - разбор сложных слов
"""
    await callback_query.message.edit_text(text, reply_markup=get_games_keyboard(), parse_mode="HTML")

@router.callback_query(F.data == "game_grammar")
@router.message(F.text == "/grammar")
async def start_grammar_game(event, state: FSMContext):
    if isinstance(event, types.CallbackQuery):
        message = event.message
        user_id = event.from_user.id
        is_callback = True
    else:
        message = event
        user_id = event.from_user.id
        is_callback = False
    
    user = user_repo.get_by_telegram_id(user_id)
    level = normalize_level(user.level if user and user.level else "A1")
    suitable = grammar_exercises_for_level(level)
    
    exercise = random.choice(suitable)
    await state.set_state(TestStates.GRAMMAR_CHECK)
    await state.update_data(exercise=exercise)
    
    builder = InlineKeyboardBuilder()
    for opt in exercise["options"]:
        builder.button(text=opt, callback_data=f"grammar_{opt}")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1)
    
    text = f"""
📝 <b>Грамматика: {exercise['title']}</b>

{exercise['question']}

<i>Выберите правильный вариант:</i>
"""
    
    if is_callback:
        await message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")

# ==================== СЛОВАРЬ ====================

@router.callback_query(F.data == "menu_dictionary")
@router.message(F.text == "/dictionary")
async def show_dictionary(event, state: FSMContext = None):
    if isinstance(event, types.CallbackQuery):
        message = event.message
        user_id = event.from_user.id
        is_callback = True
    else:
        message = event
        user_id = event.from_user.id
        is_callback = False
    
    stats = dictionary_repo.get_stats(user_id)
    
    text = f"""
📚 <b>Персональный словарь</b>

📊 <b>Статистика:</b>
├ 📖 Всего слов: <b>{stats['total']}</b>
├ ✅ Изучено: <b>{stats['learned']}</b>
└ 🎯 К изучению: <b>{stats['to_learn']}</b>

<i>Выберите действие:</i>
"""
    
    if is_callback:
        await message.edit_text(text, reply_markup=get_dictionary_keyboard(), parse_mode="HTML")
    else:
        await message.answer(text, reply_markup=get_dictionary_keyboard(), parse_mode="HTML")

# ==================== ПРОФИЛЬ ====================

@router.callback_query(F.data == "menu_profile")
@router.message(F.text == "/profile")
async def show_profile(event, state: FSMContext = None):
    if isinstance(event, types.CallbackQuery):
        message = event.message
        user_id = event.from_user.id
        is_callback = True
    else:
        message = event
        user_id = event.from_user.id
        is_callback = False
    
    user = user_repo.get_by_telegram_id(user_id)
    
    if not user:
        text = "❌ Профиль не найден. Используйте /start"
        if is_callback:
            await message.edit_text(text)
        else:
            await message.answer(text)
        return
    
    level = normalize_level(user.level) if user.level else None
    level_text = f"{level} {LEVEL_EMOJI[level]}" if level else "Не определен ❓"
    
    lessons_passed = user_repo.get_lessons_passed(user_id)
    total_lessons = lesson_repo.get_all_count(telegram_id=user_id)
    dict_stats = dictionary_repo.get_stats(user_id)
    
    # Прогресс бар
    progress = int(len(lessons_passed) / max(total_lessons, 1) * 10)
    progress_bar = "▓" * progress + "░" * (10 - progress)
    
    text = f"""
👤 <b>Ваш профиль</b>

┌─────────────────────
│ 🎯 <b>Уровень:</b> {level_text}
│ 📚 <b>Уроков:</b> {len(lessons_passed)}/{total_lessons}
│ 📖 <b>Слов в словаре:</b> {dict_stats['total']}
│ 🔥 <b>Streak:</b> 0 дней
└─────────────────────

📊 <b>Прогресс обучения:</b>
[{progress_bar}] {int(len(lessons_passed) / max(total_lessons, 1) * 100)}%

🏆 <b>Достижения:</b>
{"🥇 Первые шаги - пройден первый урок!" if len(lessons_passed) > 0 else "🔒 Первые шаги"}
{"🥈 Прилежный ученик - 5 уроков!" if len(lessons_passed) >= 5 else "🔒 Прилежный ученик"}
{"🥉 Полиглот - 50 слов в словаре!" if dict_stats['total'] >= 50 else "🔒 Полиглот"}
"""
    
    if is_callback:
        await message.edit_text(text, reply_markup=get_profile_keyboard(), parse_mode="HTML")
    else:
        await message.answer(text, reply_markup=get_profile_keyboard(), parse_mode="HTML")

@router.callback_query(F.data == "profile_stats")
async def show_profile_stats(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    user = user_repo.get_by_telegram_id(user_id)
    dict_stats = dictionary_repo.get_stats(user_id)
    lessons_passed = user_repo.get_lessons_passed(user_id)
    total_lessons = lesson_repo.get_all_count(telegram_id=user_id)

    if not user:
        await callback_query.answer("Профиль не найден")
        return

    text = f"""
📈 <b>Детальная статистика</b>

🎯 Уровень: <b>{user.level or 'A1'}</b>
⭐ XP: <b>{user.total_xp or 0}</b>
🔥 Дней подряд: <b>{user.streak_days or 0}</b>
📚 Уроки: <b>{len(lessons_passed)}/{total_lessons}</b>
📖 Слова: <b>{dict_stats['total']}</b>
✅ Изучено слов: <b>{dict_stats['learned']}</b>
"""
    builder = InlineKeyboardBuilder()
    builder.button(text="👤 Профиль", callback_data="menu_profile")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1)
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

@router.callback_query(F.data == "profile_achievements")
async def show_profile_achievements(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    lessons_passed = user_repo.get_lessons_passed(user_id)
    dict_stats = dictionary_repo.get_stats(user_id)

    achievements = [
        ("🥇 Первые шаги", "пройден первый урок", len(lessons_passed) >= 1),
        ("🥈 Прилежный ученик", "пройдено 5 уроков", len(lessons_passed) >= 5),
        ("🥉 Полиглот", "добавлено 50 слов", dict_stats["total"] >= 50),
        ("🔥 Серия", "есть активный streak", bool(user_repo.get_by_telegram_id(user_id) and user_repo.get_by_telegram_id(user_id).streak_days)),
    ]

    text = "🏆 <b>Достижения</b>\n\n"
    for title, description, unlocked in achievements:
        status = "✅" if unlocked else "🔒"
        text += f"{status} <b>{title}</b> — {description}\n"

    builder = InlineKeyboardBuilder()
    builder.button(text="👤 Профиль", callback_data="menu_profile")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1)
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

@router.callback_query(F.data == "profile_settings")
async def show_profile_settings(callback_query: types.CallbackQuery):
    text = """
⚙️ <b>Настройки</b>

Пока доступны базовые настройки:
• уровень определяется тестом;
• прогресс сохраняется автоматически;
• Mini App включается, если задан WEBAPP_URL.

Для смены уровня можно заново пройти /test.
"""
    builder = InlineKeyboardBuilder()
    builder.button(text="📝 Пройти тест", callback_data="menu_test")
    builder.button(text="👤 Профиль", callback_data="menu_profile")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1)
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

# ==================== ПРОГРЕСС ====================

@router.callback_query(F.data == "menu_progress")
async def show_progress(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    user = user_repo.get_by_telegram_id(user_id)
    
    # Статистика по уровням
    progress_text = """
📊 <b>Ваш прогресс</b>

<b>Прогресс по уровням:</b>
"""
    
    levels_info = {"A1": "A1 Beginner", "A2": "A2 Elementary", "B1": "B1 Intermediate", "B2": "B2 Upper-Int", "C1": "C1 Advanced"}
    levels_emoji = {"A1": "🟢", "A2": "🔵", "B1": "🟡", "B2": "🟠", "C1": "🔴"}
    
    lessons_passed = user_repo.get_lessons_passed(user_id) if user else []
    
    for lvl in ["A1", "A2", "B1", "B2", "C1"]:
        total = lesson_repo.get_count_by_level(lvl, telegram_id=user_id)
        passed = len([l_id for l_id in lessons_passed if any(l.id == l_id for l in lesson_repo.get_by_level(lvl, telegram_id=user_id))])
        progress = int(passed / max(total, 1) * 5)
        bar = "█" * progress + "░" * (5 - progress)
        
        progress_text += f"\n{levels_emoji[lvl]} {levels_info[lvl]}\n"
        progress_text += f"   [{bar}] {passed}/{total}\n"

    dict_stats = dictionary_repo.get_stats(user_id)
    topic_counters = user_error_repo.get_topic_counters(user_id, only_unresolved=True)
    weak_notes = [
        f"{ERROR_TOPIC_TITLES.get(topic, topic.replace('_', ' ').title())} ({count})"
        for topic, count in sorted(topic_counters.items(), key=lambda x: x[1], reverse=True)[:3]
    ]
    recommendations = build_recommendations(
        user.level if user and user.level else "A1",
        len(lessons_passed),
        dict_stats["total"],
        weak_notes=weak_notes,
    )
    progress_text += "\n<b>Персональные рекомендации:</b>\n"
    for tip in recommendations[:3]:
        progress_text += f"• {tip}\n"
    
    builder = InlineKeyboardBuilder()
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    
    await callback_query.message.edit_text(progress_text, reply_markup=builder.as_markup(), parse_mode="HTML")

# ==================== WEB APP / MINI APP ====================

@router.callback_query(F.data == "menu_webapp")
async def show_webapp_info(callback_query: types.CallbackQuery):
    text = """
🌐 <b>Mini App</b>

Откройте полноценное приложение прямо в Telegram!

✨ <b>Возможности:</b>
• 📊 Красивые графики прогресса
• 🎧 Аудио-уроки с синтезом речи
• 💬 Чат с другими учениками
• 🎯 Персонализированные рекомендации

⚠️ <b>Для работы Mini App нужен HTTPS!</b>

<i>Для тестирования используйте ngrok:</i>
<code>ngrok http 5000</code>

<i>Затем добавьте URL в config.py</i>
"""
    
    builder = InlineKeyboardBuilder()
    # Если есть URL - добавляем кнопку Mini App
    if WEBAPP_URL:
        builder.button(text="🚀 Открыть Mini App", web_app=WebAppInfo(url=WEBAPP_URL))
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    builder.adjust(1)
    
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

# ==================== ЧАТ ====================

@router.callback_query(F.data == "menu_chat")
async def show_community_chat(callback_query: types.CallbackQuery, state: FSMContext):
    await state.clear()
    messages = chat_repo.get_messages(limit=8)
    text = "💬 <b>Чат учеников</b>\n\n"
    if messages:
        for msg in reversed(messages):
            username = msg.username or f"User_{msg.telegram_id}"
            text += f"<b>{username}:</b> {msg.message}\n"
    else:
        text += "Пока сообщений нет. Напишите первым.\n"

    builder = InlineKeyboardBuilder()
    builder.button(text="✍️ Написать", callback_data="chat_write")
    if WEBAPP_URL:
        builder.button(text="🌐 Чат в Mini App", web_app=WebAppInfo(url=WEBAPP_URL))
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    builder.adjust(1)
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data == "chat_write")
async def start_chat_message(callback_query: types.CallbackQuery, state: FSMContext):
    await state.set_state(TestStates.CHAT_MESSAGE)
    await callback_query.message.edit_text(
        "💬 Напишите сообщение для общего чата.\n\n<i>Для отмены: /cancel</i>",
        parse_mode="HTML",
    )


@router.message(TestStates.CHAT_MESSAGE)
async def save_chat_message(message: types.Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("Отправка отменена.", reply_markup=get_main_menu_keyboard(WEBAPP_URL))
        return

    ok, text = sanitize_chat_message(message.text or "")
    if not ok:
        await message.answer("Сообщение пустое или не прошло базовую модерацию. Попробуйте другое.")
        return

    username = message.from_user.username or message.from_user.full_name or f"User_{message.from_user.id}"
    chat_repo.add_message(message.from_user.id, username, text)
    user_repo.update_xp(message.from_user.id, 2)
    await state.clear()

    builder = InlineKeyboardBuilder()
    builder.button(text="💬 Открыть чат", callback_data="menu_chat")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1)
    await message.answer("✅ Сообщение отправлено в общий чат.", reply_markup=builder.as_markup())

# ==================== ПОМОЩЬ ====================

@router.callback_query(F.data == "menu_help")
@router.message(F.text == "/help")
async def show_help(event, state: FSMContext = None):
    if isinstance(event, types.CallbackQuery):
        message = event.message
        is_callback = True
    else:
        message = event
        is_callback = False
    
    text = """
❓ <b>Справка по боту</b>

🤖 <b>BeeTeacher</b> - бот для изучения английского

<b>📋 Команды:</b>
/start - Главное меню
/test - Тест уровня
/lessons - Список уроков
/dictionary - Словарь
/grammar - Грамматика
/translate - Проверка перевода
/profile - Профиль
/help - Эта справка

<b>🎯 Как начать:</b>
1. Пройдите тест уровня
2. Изучайте подходящие уроки
3. Добавляйте слова в словарь
4. Практикуйтесь в играх

<b>💡 Совет:</b>
Загружайте тексты в словарь - бот
выделит сложные слова и создаст
персональные уроки!
"""
    
    builder = InlineKeyboardBuilder()
    builder.button(text="🏠 Главное меню", callback_data="back_main")
    
    if is_callback:
        await message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")

# ==================== УТИЛИТЫ ====================

async def track_user_errors_and_maybe_create_lesson(
    user_id: int,
    source: str,
    topics: list[str],
    details: str,
):
    clean_topics: list[str] = []
    for topic in (topics or []):
        if topic and topic not in clean_topics:
            clean_topics.append(topic)
    if not clean_topics:
        return None

    for topic in clean_topics:
        user_error_repo.add_error(user_id, topic=topic, source=source, details=details)

    threshold_hit = user_error_repo.top_topic_for_threshold(user_id, threshold=5)
    if not threshold_hit:
        return None

    topic, count = threshold_hit
    generator = lesson_generator_module.lesson_generator
    if not generator:
        return None

    samples = user_error_repo.get_topic_samples(user_id, topic, limit=8)
    lesson_data = await asyncio.to_thread(generator.create_lesson_for_error_topic, user_id, topic, samples)
    if not lesson_data:
        return None

    user_error_repo.mark_topic_resolved(user_id, topic, lesson_id=lesson_data["id"])
    return {
        "topic": topic,
        "topic_title": ERROR_TOPIC_TITLES.get(topic, topic.replace("_", " ").title()),
        "count": count,
        "lesson": lesson_data,
    }

def safe_parse_options(options_str: str):
    """Парсинг опций"""
    if not options_str:
        return []
    try:
        return json.loads(options_str)
    except (json.JSONDecodeError, TypeError):
        try:
            result = ast.literal_eval(options_str)
            return result if isinstance(result, list) else []
        except (ValueError, SyntaxError, TypeError):
            return []

# ==================== ОБРАБОТЧИКИ ТЕСТОВ ====================

@router.callback_query(TestStates.TESTING)
async def handle_test_answer(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    test_state = user_repo.get_test_state(user_id)
    
    if not test_state or "current_question" not in test_state:
        await callback_query.answer("Ошибка теста")
        await state.clear()
        return
    
    # Определяем тип ответа
    if callback_query.data.startswith("answer_"):
        answer = callback_query.data.replace("answer_", "")
        await process_level_test(callback_query, state, test_state, answer, user_id)
    elif callback_query.data.startswith("lesson_answer_"):
        answer = callback_query.data.replace("lesson_answer_", "")
        await process_lesson_test(callback_query, state, test_state, answer, user_id)

async def process_level_test(callback_query, state, test_state, answer, user_id):
    """Обработка теста уровня"""
    current_q = test_state["current_question"]
    questions = question_repo.get_all()
    
    question = questions[current_q]
    if answer == question.correct_answer:
        test_state["score"] += 1
        test_state["weighted_score"] = test_state.get("weighted_score", 0) + (question.weight or 1)
    else:
        await track_user_errors_and_maybe_create_lesson(
            user_id=user_id,
            source="level_test",
            topics=detect_error_topics(answer, context=question.text),
            details=f"Q: {question.text} | user: {answer} | correct: {question.correct_answer}",
        )
    
    test_state["answers"].append(answer)
    test_state["current_question"] += 1
    user_repo.update_test_state(user_id, test_state)
    
    if test_state["current_question"] < len(questions):
        next_q = questions[test_state["current_question"]]
        options = safe_parse_options(next_q.options)
        
        builder = InlineKeyboardBuilder()
        for opt in options:
            builder.button(text=opt, callback_data=f"answer_{opt}")
        builder.adjust(1)
        
        text = f"""
📝 <b>Тест определения уровня</b>

Вопрос <b>{test_state['current_question'] + 1}</b> из <b>{len(questions)}</b>

{next_q.text}
"""
        await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        # Тест завершен
        correct = test_state["score"]
        total = len(questions)
        
        total_weight = sum((q.weight or 1) for q in questions)
        level = estimate_level(test_state.get("weighted_score", 0), total_weight)
        
        user_repo.update_level(user_id, level)
        user_repo.update_xp(user_id, xp_for_score(int(correct / max(total, 1) * 100), base=30))
        await state.clear()
        
        levels = {
            lvl: f"{lvl} {LEVEL_EMOJI[lvl]} {LEVEL_NAMES[lvl].split(' ', 1)[1]}"
            for lvl in LEVEL_NAMES
        }
        
        # Визуальный результат
        stars = "⭐" * correct + "☆" * (total - correct)
        
        text = f"""
🎉 <b>Тест завершен!</b>

📊 <b>Результаты:</b>
├ ✅ Правильно: {correct}/{total}
├ 📈 Точность: {int(correct/total*100)}%
└ {stars}

🎯 <b>Ваш уровень: {levels[level]}</b>

Рекомендация: начните с уроков уровня <b>{level}</b>, а затем закрепите результат в играх.
"""
        
        builder = InlineKeyboardBuilder()
        builder.button(text="📚 Перейти к урокам", callback_data="menu_lessons")
        builder.button(text="🏠 Главное меню", callback_data="back_main")
        builder.adjust(1)
        
        await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

async def process_lesson_test(callback_query, state, test_state, answer, user_id):
    """Обработка теста урока"""
    if "lesson_id" not in test_state:
        await callback_query.answer("Ошибка теста урока")
        await state.clear()
        return
    
    lesson_id = test_state["lesson_id"]
    current_q = test_state["current_question"]
    question_ids = test_state["questions"]
    
    question = question_repo.get_by_id(question_ids[current_q])
    
    if answer == question.correct_answer:
        test_state["score"] += 1
    else:
        maybe_lesson = await track_user_errors_and_maybe_create_lesson(
            user_id=user_id,
            source="lesson_test",
            topics=detect_error_topics(answer, context=question.text),
            details=f"Q: {question.text} | user: {answer} | correct: {question.correct_answer}",
        )
        if maybe_lesson:
            keyboard = InlineKeyboardBuilder()
            keyboard.button(text="📘 Открыть персональный урок", callback_data=f"study_lesson_{maybe_lesson['lesson']['id']}")
            keyboard.button(text="🏠 Меню", callback_data="back_main")
            keyboard.adjust(1)
            await callback_query.message.answer(
                f"🎯 Накопились ошибки по теме <b>{maybe_lesson['topic_title']}</b> ({maybe_lesson['count']}).\n"
                f"Я создал персональный урок специально для вас: <b>{maybe_lesson['lesson']['name']}</b>.",
                reply_markup=keyboard.as_markup(),
                parse_mode="HTML",
            )
    
    test_state["answers"].append(answer)
    test_state["current_question"] += 1
    user_repo.update_test_state(user_id, test_state)
    
    if test_state["current_question"] < len(question_ids):
        next_question = question_repo.get_by_id(question_ids[test_state["current_question"]])
        options = safe_parse_options(next_question.options)
        
        builder = InlineKeyboardBuilder()
        for opt in options:
            builder.button(text=opt, callback_data=f"lesson_answer_{opt}")
        builder.adjust(1)
        
        lesson = lesson_repo.get_by_id(lesson_id, telegram_id=user_id)
        text = f"""
🎯 <b>Тест: {lesson.name}</b>

Вопрос <b>{test_state['current_question'] + 1}</b> из <b>{len(question_ids)}</b>

{next_question.text}
"""
        await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        # Тест урока завершен
        correct = test_state["score"]
        total = len(question_ids)
        lesson = lesson_repo.get_by_id(lesson_id, telegram_id=user_id)
        
        passed = correct >= total / 2
        if passed:
            result_repo.record_lesson_completion(
                telegram_id=user_id,
                lesson_id=lesson_id,
                correct=correct,
                total=total,
                notes=f"lesson_test:{lesson.name}",
            )
        
        emoji = "🎉" if passed else "💪"
        result = "Урок пройден!" if passed else "Попробуйте ещё раз!"
        stars = "⭐" * correct + "☆" * (total - correct)
        
        text = f"""
{emoji} <b>{result}</b>

📚 Урок: {lesson.name}
📊 Результат: {correct}/{total}
{stars}
"""
        
        builder = InlineKeyboardBuilder()
        if not passed:
            builder.button(text="🔄 Повторить", callback_data=f"lesson_test_{lesson_id}")
        builder.button(text="📖 К урокам", callback_data="back_to_lessons")
        builder.button(text="🏠 Меню", callback_data="back_main")
        builder.adjust(1 if passed else 1, 2)
        
        await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        await state.clear()

# ==================== ОБРАБОТЧИК ТЕСТА УРОКА ====================

@router.callback_query(F.data.startswith("lesson_test_"))
async def start_lesson_test(callback_query: types.CallbackQuery, state: FSMContext):
    lesson_id = int(callback_query.data.split("_")[2])
    user_id = callback_query.from_user.id
    
    lesson = lesson_repo.get_by_id(lesson_id, telegram_id=user_id)
    if not lesson:
        await callback_query.answer("Урок не найден")
        return
    
    questions = question_repo.get_by_lesson_id(lesson_id)
    if not questions:
        questions = question_repo.get_by_level(lesson.level)
    
    if not questions:
        result_repo.record_lesson_completion(
            telegram_id=user_id,
            lesson_id=lesson_id,
            correct=1,
            total=1,
            notes=f"lesson_without_test:{lesson.name}",
        )
        text = f"""
✅ <b>Урок завершен!</b>

📚 {lesson.name}

<i>Для этого урока нет тестовых вопросов.
Урок отмечен как пройденный.</i>
"""
        builder = InlineKeyboardBuilder()
        builder.button(text="📖 К урокам", callback_data="back_to_lessons")
        builder.button(text="🏠 Меню", callback_data="back_main")
        builder.adjust(2)
        
        await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
        return
    
    selected_questions = questions[:10]
    
    test_state = {
        "lesson_id": lesson_id,
        "current_question": 0,
        "score": 0,
        "answers": [],
        "questions": [q.id for q in selected_questions]
    }
    user_repo.update_test_state(user_id, test_state)
    await state.set_state(TestStates.TESTING)
    
    question = selected_questions[0]
    options = safe_parse_options(question.options)
    
    builder = InlineKeyboardBuilder()
    for opt in options:
        builder.button(text=opt, callback_data=f"lesson_answer_{opt}")
    builder.adjust(1)
    
    text = f"""
🎯 <b>Тест: {lesson.name}</b>

Вопрос <b>1</b> из <b>{len(selected_questions)}</b>

{question.text}
"""
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

# ==================== ГРАММАТИКА ====================

@router.callback_query(F.data.startswith("grammar_"))
async def handle_grammar_answer(callback_query: types.CallbackQuery, state: FSMContext):
    answer = callback_query.data.replace("grammar_", "")
    data = await state.get_data()
    exercise = data.get("exercise")
    
    if not exercise:
        await state.clear()
        builder = InlineKeyboardBuilder()
        builder.button(text="🏠 Меню", callback_data="back_main")
        await callback_query.message.edit_text("Ошибка. Начните заново.", reply_markup=builder.as_markup())
        return
    
    is_correct = answer == exercise["correct"]
    emoji = "✅" if is_correct else "❌"
    result = "Правильно!" if is_correct else f"Неверно. Правильный ответ: {exercise['correct']}"
    user_repo.update_xp(callback_query.from_user.id, 10 if is_correct else 3)
    if not is_correct:
        maybe_lesson = await track_user_errors_and_maybe_create_lesson(
            user_id=callback_query.from_user.id,
            source="grammar",
            topics=detect_error_topics(answer, context=exercise.get("title", "")),
            details=f"{exercise.get('title', '')}: user={answer}; correct={exercise['correct']}",
        )
        if maybe_lesson:
            await callback_query.message.answer(
                f"📌 По теме <b>{maybe_lesson['topic_title']}</b> накопилось ошибок: {maybe_lesson['count']}.\n"
                f"Собрал персональный урок: <b>{maybe_lesson['lesson']['name']}</b>.",
                parse_mode="HTML",
            )
    
    text = f"""
📝 <b>{exercise['title']}</b>

{exercise['question']}

{emoji} <b>{result}</b>

💡 {exercise.get('explanation', 'Повторите правило и попробуйте ещё раз.')}
"""
    
    builder = InlineKeyboardBuilder()
    builder.button(text="📝 Ещё упражнение", callback_data="game_grammar")
    builder.button(text="🎮 Другие игры", callback_data="menu_games")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1, 2)
    
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await state.clear()

@router.callback_query(F.data == "game_ai_talk")
async def start_ai_talk(callback_query: types.CallbackQuery, state: FSMContext):
    """Ситуационный диалог: пользователь практикует короткие ответы."""
    scenario_key = random.choice(list(DIALOGUE_SCENARIOS.keys()))
    scenario = dialogue_scenario(scenario_key)
    first_prompt = dialogue_prompt(1, scenario_key)
    await state.set_state(TestStates.AI_GAME)
    await state.update_data(
        scenario=scenario_key,
        step=1,
        last_prompt=first_prompt,
        history=[],
    )

    text = f"""
🎭 <b>Разговорная практика: {scenario['title']}</b>

{scenario['intro']}

💬 <b>{scenario['role']}:</b> {first_prompt}

<i>Напишите ответ сообщением. Для выхода: /cancel</i>
"""
    builder = InlineKeyboardBuilder()
    builder.button(text="🎮 Другие игры", callback_data="menu_games")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1)
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

@router.message(TestStates.AI_GAME)
async def handle_ai_talk_message(message: types.Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("Диалог завершён.", reply_markup=get_main_menu_keyboard(WEBAPP_URL))
        return

    data = await state.get_data()
    step = data.get("step", 1)
    scenario_key = data.get("scenario", "cafe")
    scenario = dialogue_scenario(scenario_key)
    answer = (message.text or "").strip()
    if re.search(r"[А-Яа-яЁё]", answer):
        await track_user_errors_and_maybe_create_lesson(
            user_id=message.from_user.id,
            source="dialogue",
            topics=["dialogue_politeness"],
            details=f"Диалог не на английском: {answer[:200]}",
        )
        await message.answer(
            "Попробуйте ответить на английском. Пример: <b>I would like coffee, please.</b>",
            parse_mode="HTML",
        )
        return

    accepted, feedback = dialogue_feedback(answer)
    if not accepted:
        await track_user_errors_and_maybe_create_lesson(
            user_id=message.from_user.id,
            source="dialogue",
            topics=detect_error_topics(answer, context="dialogue"),
            details=f"Диалоговый ответ отклонен: {answer[:250]}",
        )
        await message.answer(
            f"{feedback} Например: <b>I would like tea, please.</b>",
            parse_mode="HTML"
        )
        return

    history = list(data.get("history", []))
    history.append(
        {
            "step": step,
            "waiter": data.get("last_prompt", ""),
            "student": answer,
        }
    )

    if step >= 4:
        await state.clear()
        user_repo.update_xp(message.from_user.id, 15)
        builder = InlineKeyboardBuilder()
        builder.button(text="🔄 Ещё диалог", callback_data="game_ai_talk")
        builder.button(text="🎮 Игры", callback_data="menu_games")
        builder.button(text="🏠 Меню", callback_data="back_main")
        builder.adjust(1, 2)

        ai_review = await asyncio.to_thread(
            ask_ai,
            f"Ты преподаватель английского. Проанализируй ответы ученика в диалоге: {scenario['title']}. "
            "Дай подробную, но понятную обратную связь на русском: "
            "1) что получилось хорошо, 2) 3-5 конкретных ошибок или неточностей, "
            "3) исправленные варианты фраз ученика, 4) мини-задание на закрепление. "
            "Без Markdown-таблиц, до 1800 символов.",
            "История диалога:\n"
            + "\n".join(
                [
                    f"{item['step']}) {scenario['role']}: {item['waiter']} | Student: {item['student']}"
                    for item in history
                ]
            ),
            0.3,
        )
        final_feedback = html.escape(ai_review) if ai_review else (
            "✅ Диалог принят. Старайтесь добавлять вежливые конструкции: "
            "<b>Could I..., I would like..., please</b>.\n\n"
            "Что улучшить: добавляйте полный ответ, называйте предмет/услугу и завершайте просьбу словом <b>please</b>. "
            "Мини-задание: перепишите 2 свои реплики более вежливо."
        )
        await message.answer(
            f"{final_feedback}\n\n🎉 <b>Диалог завершён!</b>\nВы потренировали ситуацию «{scenario['title']}» и получили XP.",
            reply_markup=builder.as_markup(),
            parse_mode="HTML"
        )
        return

    ai_next_prompt = await asyncio.to_thread(
        ask_ai,
        f"Ты играешь роль {scenario['role']} в учебном диалоге по ситуации: {scenario['title']}. "
        "Сгенерируй ТОЛЬКО следующую реплику собеседника на английском языке, "
        "одна короткая фраза-вопрос без объяснений, до 120 символов.",
        f"Шаг: {step}. Предыдущая реплика собеседника: {data.get('last_prompt', '')}. "
        f"Ответ ученика: {answer}. Следующий шаг диалога: {step + 1}.",
        0.5,
    )
    next_prompt = (ai_next_prompt or "").strip() or dialogue_prompt(step + 1, scenario_key)
    next_prompt = re.sub(r"[\r\n]+", " ", next_prompt).strip()
    await state.update_data(step=step + 1, last_prompt=next_prompt, history=history)

    await message.answer(
        f"💬 <b>{scenario['role']}:</b> {next_prompt}",
        parse_mode="HTML"
    )

@router.callback_query(F.data == "game_translate")
@router.message(F.text == "/translate")
async def start_translation_exercise(event, state: FSMContext):
    user_id = event.from_user.id
    user = user_repo.get_by_telegram_id(user_id)
    level = normalize_level(user.level if user and user.level else "A1")
    exercise = None
    raw_exercise = await asyncio.to_thread(
        ask_ai,
        "Ты преподаватель английского. Создай упражнение на перевод с русского на английский "
        "под уровень ученика. Текст должен быть 2-3 связных предложения, не одно короткое предложение. "
        "Верни строго JSON-объект: source, reference, keywords. "
        "source — русский текст, reference — естественный английский перевод, "
        "keywords — массив 8-14 ключевых английских слов из reference.",
        f"Уровень ученика: {level}",
        0.45,
    )
    if raw_exercise:
        cleaned = re.sub(r"```json\n?", "", raw_exercise, flags=re.IGNORECASE)
        cleaned = re.sub(r"```\n?", "", cleaned).strip()
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict) and parsed.get("source") and parsed.get("reference"):
                keywords = parsed.get("keywords") or []
                if isinstance(keywords, str):
                    keywords = re.findall(r"[a-zA-Z']+", keywords.lower())
                exercise = {
                    "source": str(parsed["source"])[:1000],
                    "reference": str(parsed["reference"])[:1000],
                    "keywords": set(str(item).lower() for item in keywords if str(item).strip()) or set(
                        re.findall(r"[a-zA-Z']+", str(parsed["reference"]).lower())[:12]
                    ),
                    "level": level,
                }
        except (json.JSONDecodeError, TypeError, ValueError):
            exercise = None
    if not exercise:
        exercises = translation_exercises_for_level(level)
        exercise = random.choice(exercises)
    await state.set_state(TestStates.TRANSLATION_EXERCISE)
    await state.update_data(translation_exercise=exercise)

    text = f"""
🔄 <b>Проверка перевода</b>

Переведите на английский:
<b>{html.escape(exercise['source'])}</b>

<i>Напишите перевод сообщением. Для выхода: /cancel</i>
"""
    builder = InlineKeyboardBuilder()
    builder.button(text="🎮 Другие игры", callback_data="menu_games")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1)

    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    else:
        await event.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")

@router.message(TestStates.TRANSLATION_EXERCISE)
async def handle_translation_answer(message: types.Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("Упражнение отменено.", reply_markup=get_main_menu_keyboard(WEBAPP_URL))
        return

    data = await state.get_data()
    exercise = data.get("translation_exercise")
    if not exercise:
        await state.clear()
        await message.answer("Упражнение не найдено. Начните заново: /translate")
        return

    result_data = evaluate_translation(message.text or "", exercise["reference"], exercise["keywords"])
    score = result_data["score"]
    maybe_lesson = None
    if score < 80:
        maybe_lesson = await track_user_errors_and_maybe_create_lesson(
            user_id=message.from_user.id,
            source="translation",
            topics=detect_error_topics(
                message.text or "",
                context=exercise["reference"],
                missing_keywords=result_data.get("missing", []),
            ) + ["translation_accuracy"],
            details=(
                f"source={exercise['source']}; user={message.text or ''}; "
                f"reference={exercise['reference']}; score={score}; "
                f"missing={','.join(result_data.get('missing', []))}"
            )[:1000],
        )

    if score >= 80:
        verdict = "✅ Отлично, смысл передан хорошо."
    elif score >= 50:
        verdict = "👍 Частично верно, но можно точнее."
    else:
        verdict = "💪 Пока далеко от эталона, попробуйте разобрать пример."
    user_repo.update_xp(message.from_user.id, xp_for_score(score, base=15))
    missing_text = ""
    if result_data["missing"]:
        missing_text = "\n🔎 Не хватило ключевых слов: <b>" + ", ".join(result_data["missing"]) + "</b>"

    ai_feedback = await asyncio.to_thread(
        ask_ai,
        "Ты проверяешь перевод с русского на английский. Дай короткую обратную связь на русском: "
        "что хорошо, что исправить, и один улучшенный вариант. Без Markdown, до 500 символов.",
        f"Русский текст: {exercise['source']}\n"
        f"Ответ ученика: {message.text or ''}\n"
        f"Эталон: {exercise['reference']}\n"
        f"Автооценка: {score}%",
        0.3,
    )
    ai_feedback_text = f"\n\n🤖 Комментарий нейронки:\n{html.escape(ai_feedback)}" if ai_feedback else ""

    builder = InlineKeyboardBuilder()
    builder.button(text="🔄 Ещё перевод", callback_data="game_translate")
    builder.button(text="🎮 Игры", callback_data="menu_games")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1, 2)

    await message.answer(
        f"""
🔄 <b>Результат перевода</b>

{verdict}

📊 Близость: <b>{score}%</b>
✅ Эталон: <b>{exercise['reference']}</b>
{missing_text}
{ai_feedback_text}
""",
        reply_markup=builder.as_markup(),
        parse_mode="HTML"
    )
    if maybe_lesson:
        await message.answer(
            f"🎯 Я заметил повторяющиеся ошибки по теме <b>{maybe_lesson['topic_title']}</b>.\n"
            f"Создан персональный урок: <b>{maybe_lesson['lesson']['name']}</b>.",
            parse_mode="HTML",
        )
    await state.clear()

@router.callback_query(F.data.startswith("lesson_audio_"))
async def show_lesson_audio_hint(callback_query: types.CallbackQuery):
    lesson_id = int(callback_query.data.split("_")[2])
    lesson = lesson_repo.get_by_id(lesson_id, telegram_id=callback_query.from_user.id)

    if not lesson:
        await callback_query.answer("Урок не найден")
        return

    builder = InlineKeyboardBuilder()
    if WEBAPP_URL:
        builder.button(text="🌐 Открыть Mini App", web_app=WebAppInfo(url=WEBAPP_URL))
    builder.button(text="📖 К списку уроков", callback_data="back_to_lessons")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1)

    await callback_query.message.edit_text(
        f"""
🔊 <b>Аудио урока</b>

В Telegram-боте аудио пока доступно как подсказка, а полноценное озвучивание работает в Mini App через кнопку <b>Прослушать урок</b>.

📚 Урок: <b>{lesson.name}</b>
""",
        reply_markup=builder.as_markup(),
        parse_mode="HTML"
    )

# ==================== ЗАГРУЗКА СЛОВАРЯ ====================

@router.callback_query(F.data == "dict_upload")
async def dictionary_upload_start(callback_query: types.CallbackQuery, state: FSMContext):
    await state.set_state(TestStates.DICTIONARY_UPLOAD)
    
    text = """
📤 <b>Загрузка в словарь</b>

Отправьте мне:
• 📄 Текстовый файл (.txt)
• 💬 Или просто текст сообщением

<i>ИИ проанализирует текст и выделит
самые полезные слова для изучения: перевод, сложность и примеры.</i>

Для отмены: /cancel
"""
    
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="menu_dictionary")
    
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

@router.message(TestStates.DICTIONARY_UPLOAD)
async def handle_dictionary_input(message: types.Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("Отменено", reply_markup=get_main_menu_keyboard())
        return
    
    user_id = message.from_user.id
    user = user_repo.get_by_telegram_id(user_id)
    level = user.level if user and user.level else 1
    
    if message.document:
        if not message.document.file_name.endswith('.txt'):
            await message.answer("❌ Отправьте файл .txt")
            return
        
        try:
            file = await message.bot.get_file(message.document.file_id)
            file_content = await message.bot.download_file(file.file_path)
            text = file_content.read().decode('utf-8')
            source = message.document.file_name
        except Exception as e:
            await message.answer(f"❌ Ошибка: {e}")
            await state.clear()
            return
    else:
        text = message.text
        source = "сообщение"
    
    # Анализируем текст
    analyzed_words = await asyncio.to_thread(
        word_analyzer.analyze_text_with_ai,
        text,
        level,
        60,
    )
    
    if not analyzed_words:
        await message.answer("❌ В тексте не найдено подходящих слов")
        await state.clear()
        return
    analyzed_words = await asyncio.to_thread(enrich_missing_word_translations, analyzed_words, level)
    
    # Добавляем слова
    added = 0
    for word_data in analyzed_words:
        dictionary_repo.add_word(
            telegram_id=user_id,
            word=word_data['word'],
            translation=word_translation_from_analysis(word_data),
            definition=word_definition_from_analysis(word_data),
            difficulty_score=word_data['difficulty'],
            frequency_score=word_data['frequency'],
            source_file=source
        )
        added += 1
    
    response = f"""
✅ <b>Анализ завершен!</b>

📊 <b>Результаты:</b>
├ 📄 Источник: {source}
├ 🔍 Найдено слов: {len(analyzed_words)}
└ ➕ Добавлено: {added}

🎯 <b>Топ слова для изучения:</b>
"""
    
    for i, w in enumerate(analyzed_words[:20], 1):
        stars = "⭐" * min(w['difficulty'], 5)
        translation = word_translation_from_analysis(w) or "перевод добавится после повторения"
        response += f"{i}. <b>{w['word']}</b> — {translation} {stars}\n"
    
    builder = InlineKeyboardBuilder()
    builder.button(text="🎓 Создать урок", callback_data="generate_lesson")
    builder.button(text="📚 Словарь", callback_data="menu_dictionary")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1, 2)
    
    await message.answer(response, reply_markup=builder.as_markup(), parse_mode="HTML")
    await state.clear()

# ==================== ОТОБРАЖЕНИЕ СЛОВ ====================

@router.callback_query(F.data == "dict_words")
async def show_dict_words(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    words = dictionary_repo.get_user_words(user_id, limit=40)
    
    if not words:
        text = """
📖 <b>Ваш словарь пуст</b>

Загрузите текст, чтобы добавить слова!
"""
    else:
        text = "📖 <b>Ваши слова:</b>\n\n"
        for w in words:
            emoji = "✅" if w.learned else "📝"
            stars = "⭐" * min(int(w.difficulty_score or 1), 3)
            translation = f" — {w.translation}" if w.translation else ""
            text += f"{emoji} <b>{w.word}</b>{translation} {stars}\n"
    
    builder = InlineKeyboardBuilder()
    builder.button(text="📤 Добавить слова", callback_data="dict_upload")
    builder.button(text="🏠 Меню", callback_data="back_main")
    builder.adjust(1)
    
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

@router.callback_query(F.data == "dict_to_learn")
async def show_words_to_learn(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    words = [w for w in dictionary_repo.get_user_words(user_id) if not w.learned]
    
    if not words:
        text = "🎉 <b>Все слова изучены!</b>\n\nДобавьте новые через загрузку текста."
    else:
        text = "🎯 <b>Слова для изучения:</b>\n\n"
        for i, w in enumerate(words[:10], 1):
            stars = "⭐" * min(int(w.difficulty_score or 1), 3)
            translation = f" — {w.translation}" if w.translation else ""
            text += f"{i}. <b>{w.word}</b>{translation} {stars}\n"
    
    builder = InlineKeyboardBuilder()
    if words:
        builder.button(text="🎓 Создать урок", callback_data="generate_lesson")
    builder.button(text="📚 Словарь", callback_data="menu_dictionary")
    builder.adjust(1)
    
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

@router.callback_query(F.data == "dict_difficulty")
async def show_by_difficulty(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    
    text = "📊 <b>Слова по сложности:</b>\n\n"
    
    levels = [(1, 3, "🟢 Легкие"), (4, 6, "🟡 Средние"), (7, 10, "🔴 Сложные")]
    
    for min_d, max_d, label in levels:
        words = dictionary_repo.get_words_by_difficulty(user_id, min_d, max_d)
        text += f"{label}: <b>{len(words)}</b> слов\n"
        for w in words[:3]:
            text += f"   • {w.word}\n"
        if len(words) > 3:
            text += f"   ... ещё {len(words)-3}\n"
        text += "\n"
    
    builder = InlineKeyboardBuilder()
    builder.button(text="📚 Словарь", callback_data="menu_dictionary")
    
    await callback_query.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

@router.callback_query(F.data == "dict_back")
async def dict_back(callback_query: types.CallbackQuery):
    await show_dictionary(callback_query)

# ==================== CANCEL ====================

@router.message(F.text == "/cancel")
async def cancel_handler(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Действие отменено", reply_markup=get_main_menu_keyboard())

def setup_routers() -> Router:
    return router

