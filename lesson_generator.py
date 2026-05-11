"""
Модуль автоматической генерации уроков через ChatGPT API
Создает персонализированные уроки на основе словаря пользователя
"""

import json
import re
import sqlite3
from typing import List, Dict, Optional
from datetime import datetime
from ai_client import ask_ai
from learning_utils import define_word, normalize_level, translate_word

# OpenAI опциональный - если не установлен, генерация уроков недоступна
try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    openai = None
    print("⚠️ OpenAI не установлен. Генерация уроков через ChatGPT недоступна.")


class LessonGenerator:
    """Генератор уроков через ChatGPT API"""
    
    def __init__(self, api_key: str = None, db_path: str = "bot_database.db"):
        """
        Инициализация генератора уроков
        
        Args:
            api_key: OpenAI API ключ
            db_path: Путь к базе данных
        """
        self.client = None
        if OPENAI_AVAILABLE and api_key:
            self.client = openai.OpenAI(api_key=api_key)
        self.db_path = db_path
        
        # Промпт для генерации урока
        self.lesson_prompt = """
Создай простой и интересный урок английского языка на основе предоставленных слов.

СЛОВА ДЛЯ УРОКА: {words}
УРОВЕНЬ ПОЛЬЗОВАТЕЛЯ: {level_name}

СТРУКТУРА УРОКА:
📚 **ТЕОРИЯ**

[Объясни слова простым языком с переводом и примерами]

🎯 **ПРИМЕРЫ ИСПОЛЬЗОВАНИЯ**

[2-3 простых предложения с переводом]

🔊 **АУДИО-ПРАКТИКА**
[Короткий английский текст из 4-6 фраз для прослушивания и повторения вслух]

🎮 **МИНИ-УПРАЖНЕНИЯ**
[Сделай 3 простых формата:
1) вставить пропуск,
2) выбрать вариант,
3) собрать фразу из слов]

ВАЖНО: Пиши просто и понятно, без лишних эмодзи и сложностей, до 1800 символов.
        """
        
        # Промпт для генерации вопросов
        self.questions_prompt = """
Создай 5 простых упражнений в формате multiple choice для урока английского языка.

СЛОВА ИЗ УРОКА: {words}
УРОВЕНЬ: {level_name}

ФОРМАТ ОТВЕТА (строго JSON):
[
  {
    "text": "Короткий вопрос",
    "options": ["вариант1", "вариант2", "вариант3", "вариант4"],
    "correct_answer": "правильный_вариант",
    "weight": 1,
    "exercise_type": "fill_gap|choose|word_order|meaning"
  }
]

ТРЕБОВАНИЯ:
- 5 вопросов
- Простые формулировки
- 4 варианта ответа
- Один правильный ответ
- weight от 1 до 2
- Только JSON без комментариев!
        """
        
    def create_default_lessons(self):
        """Создание 3 дефолтных уроков для всех пользователей"""
        
        default_lessons = [
            {
                "level": "A1",
                "name": "Знакомство",
                "lesson_order": 1,
                "content": """📚 **ТЕОРИЯ**

Изучаем основные фразы для знакомства:

• Hello - Привет
• My name is... - Меня зовут...
• Nice to meet you - Приятно познакомиться
• How are you? - Как дела?
• I'm fine - У меня все хорошо

🎯 **ПРИМЕРЫ ИСПОЛЬЗОВАНИЯ**

• Hello! My name is Anna - Привет! Меня зовут Анна
• Nice to meet you, John - Приятно познакомиться, Джон  
• How are you today? - Как у тебя дела сегодня?""",
                "words": ["hello", "name", "nice", "meet", "fine"]
            },
            
            {
                "level": "A1",
                "name": "Числа 1-10", 
                "lesson_order": 2,
                "content": """📚 **ТЕОРИЯ**

Изучаем числа от 1 до 10:

• One - Один
• Two - Два  
• Three - Три
• Four - Четыре
• Five - Пять
• Six - Шесть
• Seven - Семь
• Eight - Восемь
• Nine - Девять
• Ten - Десять

🎯 **ПРИМЕРЫ ИСПОЛЬЗОВАНИЯ**

• I have two cats - У меня есть две кошки
• She is five years old - Ей пять лет
• Count from one to ten - Считай от одного до десяти""",
                "words": ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
            },
            
            {
                "level": "A2",
                "name": "Цвета",
                "lesson_order": 1, 
                "content": """📚 **ТЕОРИЯ**

Изучаем основные цвета:

• Red - Красный
• Blue - Синий
• Green - Зеленый  
• Yellow - Желтый
• Black - Черный
• White - Белый
• Pink - Розовый
• Orange - Оранжевый

🎯 **ПРИМЕРЫ ИСПОЛЬЗОВАНИЯ**

• My car is red - Моя машина красная
• The sky is blue - Небо синее
• I like green apples - Мне нравятся зеленые яблоки""",
                "words": ["red", "blue", "green", "yellow", "black", "white", "pink", "orange"]
            }
        ]
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            for lesson_data in default_lessons:
                # Проверяем, есть ли уже такой урок
                cursor.execute(
                    "SELECT id FROM lessons WHERE name = ? AND level = ?",
                    (lesson_data["name"], lesson_data["level"])
                )
                
                if not cursor.fetchone():
                    # Добавляем урок
                    cursor.execute("""
                        INSERT INTO lessons (level, name, content, lesson_order)
                        VALUES (?, ?, ?, ?)
                    """, (
                        lesson_data["level"],
                        lesson_data["name"], 
                        lesson_data["content"],
                        lesson_data["lesson_order"]
                    ))
                    
                    lesson_id = cursor.lastrowid
                    
                    # Создаем вопросы для урока
                    self._create_default_questions(cursor, lesson_id, lesson_data["words"], lesson_data["level"])
                    
                    print(f"✅ Создан дефолтный урок: {lesson_data['name']}")
                else:
                    print(f"ℹ️ Урок '{lesson_data['name']}' уже существует")
            
            conn.commit()
    
    def _create_default_questions(self, cursor, lesson_id: int, words: List[str], level: int):
        """Создание дефолтных вопросов для урока"""
        
        # Создаем вопросы для каждого урока
        default_questions = {
            "Знакомство": [
                {
                    "text": "Choose the correct form: 'I ___ a student.'",
                    "options": ["am", "is", "are", "be"],
                    "correct_answer": "am",
                    "weight": 1
                },
                {
                    "text": "Select the correct article: '___ apple is red.'",
                    "options": ["A", "An", "The", "-"],
                    "correct_answer": "An", 
                    "weight": 1
                },
                {
                    "text": "Choose the correct pronoun: '___ name is John.'",
                    "options": ["His", "Her", "My", "Their"],
                    "correct_answer": "His",
                    "weight": 1
                }
            ],
            
            "Числа 1-10": [
                {
                    "text": "Choose the correct plural form: 'There are three ___.'",
                    "options": ["book", "books", "bookes", "book's"],
                    "correct_answer": "books",
                    "weight": 1
                },
                {
                    "text": "Select the correct form: 'She has ___ cats.'",
                    "options": ["two", "to", "too", "tow"],
                    "correct_answer": "two",
                    "weight": 1
                },
                {
                    "text": "Choose the correct question: '___?'",
                    "options": ["How old are you", "How old you are", "How you are old", "Old how are you"],
                    "correct_answer": "How old are you",
                    "weight": 1
                }
            ],
            
            "Цвета": [
                {
                    "text": "Choose the correct adjective order: 'I have a ___ car.'",
                    "options": ["red beautiful", "beautiful red", "red beauty", "beauty red"],
                    "correct_answer": "beautiful red",
                    "weight": 1
                },
                {
                    "text": "Select the correct form: 'The sky ___ blue.'",
                    "options": ["am", "is", "are", "be"],
                    "correct_answer": "is",
                    "weight": 1
                },
                {
                    "text": "Choose the correct preposition: 'The book is ___ the table.'",
                    "options": ["in", "on", "at", "by"],
                    "correct_answer": "on",
                    "weight": 1
                }
            ]
        }
        
        # Получаем название урока
        cursor.execute("SELECT name FROM lessons WHERE id = ?", (lesson_id,))
        result = cursor.fetchone()
        if not result:
            return
            
        lesson_name = result[0]
        questions_for_lesson = default_questions.get(lesson_name, [])
        
        # Добавляем вопросы с lesson_id
        for question_data in questions_for_lesson:
            cursor.execute("""
                INSERT INTO questions (text, options, correct_answer, weight, level, lesson_id)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                question_data["text"],
                json.dumps(question_data["options"]),
                question_data["correct_answer"],
                question_data["weight"],
                level,
                lesson_id
            ))
    
    def generate_lesson_from_words(self, user_words: List[str], user_level: str, user_id: int) -> Optional[Dict]:
        """
        Генерация урока на основе слов пользователя через ChatGPT
        
        Args:
            user_words: Список слов пользователя
            user_level: Уровень пользователя (0-4)
            user_id: ID пользователя
            
        Returns:
            Словарь с данными урока или None при ошибке
        """
        
        if not user_words:
            return None
        
        # Ограничиваем количество слов для урока
        lesson_words = user_words[:8]  # Максимум 8 слов на урок
        
        user_level = normalize_level(user_level)
        level_names = {
            "A1": "Beginner (A1)",
            "A2": "Elementary (A2)",
            "B1": "Intermediate (B1)",
            "B2": "Upper-Intermediate (B2)",
            "C1": "Advanced (C1)",
        }
        level_name = level_names.get(user_level, "Beginner (A1)")

        if not self.client:
            lesson_name = f"Персональный словарь {datetime.now().strftime('%d.%m')}"
            lesson_content = ask_ai(
                "Ты преподаватель английского языка. Создай понятный короткий урок на русском "
                "для Telegram-бота. Структура: теория, слова с переводом, примеры, аудио-практика, мини-упражнения "
                "(вставить пропуск, выбрать вариант, собрать фразу). "
                "Без таблиц, без Markdown-таблиц, до 1800 символов.",
                f"Слова: {', '.join(lesson_words)}\nУровень: {level_name}",
                0.5,
            ) or self._create_local_lesson_content(lesson_words, level_name)
            if "АУДИО" not in lesson_content.upper():
                lesson_content += "\n\n" + self._create_audio_practice(lesson_words)
            if "МИНИ-УПРАЖНЕНИЯ" not in lesson_content:
                lesson_content += "\n\n" + self._create_exercise_formats(lesson_words)
            questions = self._generate_questions_via_ai(lesson_words, level_name)
            lesson_id = self._save_lesson_to_db(
                name=lesson_name,
                content=lesson_content,
                level=user_level,
                user_id=user_id,
                questions=questions,
            )
            return {
                "id": lesson_id,
                "name": lesson_name,
                "content": lesson_content,
                "level": user_level,
                "questions": questions,
                "words": lesson_words,
            }
        
        try:
            # Генерируем урок
            lesson_response = self.client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "Ты опытный преподаватель английского языка. Создавай структурированные и понятные уроки."},
                    {"role": "user", "content": self.lesson_prompt.format(
                        words=", ".join(lesson_words),
                        level_name=level_name
                    )}
                ],
                max_tokens=1000,
                temperature=0.7
            )
            
            lesson_content = lesson_response.choices[0].message.content.strip()
            
            # Извлекаем название урока из контента
            lesson_name = self._extract_lesson_name(lesson_content)
            
            # Генерируем вопросы
            questions = self._normalize_questions(
                self._generate_questions(lesson_words, level_name),
                lesson_words,
            )
            if "МИНИ-УПРАЖНЕНИЯ" not in lesson_content:
                lesson_content += "\n\n" + self._create_exercise_formats(lesson_words)
            if "АУДИО" not in lesson_content.upper():
                lesson_content += "\n\n" + self._create_audio_practice(lesson_words)
            
            # Сохраняем урок в базу данных
            lesson_id = self._save_lesson_to_db(
                name=lesson_name,
                content=lesson_content,
                level=user_level,
                user_id=user_id,
                questions=questions
            )
            
            return {
                "id": lesson_id,
                "name": lesson_name,
                "content": lesson_content,
                "level": user_level,
                "questions": questions,
                "words": lesson_words
            }
            
        except Exception as e:
            print(f"❌ Ошибка генерации урока: {e}")
            return None
    
    def _generate_questions(self, words: List[str], level_name: str) -> List[Dict]:
        """Генерация вопросов через ChatGPT"""
        if not self.client:
            return []
        try:
            questions_response = self.client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "Ты создаешь тестовые вопросы для изучения английского языка. Отвечай только в формате JSON."},
                    {"role": "user", "content": self.questions_prompt.format(
                        words=", ".join(words),
                        level_name=level_name
                    )}
                ],
                max_tokens=800,
                temperature=0.5
            )
            
            questions_text = questions_response.choices[0].message.content.strip()
            
            # Очищаем от markdown форматирования
            questions_text = re.sub(r'```json\n?', '', questions_text)
            questions_text = re.sub(r'```\n?', '', questions_text)
            
            questions = json.loads(questions_text)
            
            return questions if isinstance(questions, list) else []
            
        except Exception as e:
            print(f"❌ Ошибка генерации вопросов: {e}")
            return []

    def _normalize_questions(self, raw_questions: List[Dict], fallback_words: List[str]) -> List[Dict]:
        normalized: List[Dict] = []
        for item in raw_questions or []:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text", "")).strip()
            options = item.get("options", [])
            correct = str(item.get("correct_answer", "")).strip()
            if not text or not isinstance(options, list):
                continue
            cleaned_options = [str(opt).strip() for opt in options if str(opt).strip()]
            if len(cleaned_options) < 2:
                continue
            if correct not in cleaned_options:
                correct = cleaned_options[0]
            try:
                weight = int(item.get("weight", 1))
            except (TypeError, ValueError):
                weight = 1
            normalized.append(
                {
                    "text": text,
                    "options": cleaned_options[:4],
                    "correct_answer": correct,
                    "weight": min(2, max(1, weight)),
                    "exercise_type": str(item.get("exercise_type", "choose")),
                }
            )
            if len(normalized) >= 5:
                break

        if normalized:
            return normalized
        return self._create_local_questions(fallback_words)

    def _generate_questions_via_ai(self, words: List[str], level_name: str) -> List[Dict]:
        raw = ask_ai(
            "Ты создаешь короткие упражнения по английскому. Верни только JSON-массив."
            "Нужно 5 упражнений multiple choice с 4 вариантами ответа. "
            "Форматы: fill_gap, choose, word_order, meaning. Без markdown.",
            self.questions_prompt.format(words=", ".join(words), level_name=level_name),
            0.3,
        )
        if not raw:
            return self._create_local_questions(words)
        cleaned = re.sub(r"```json\n?", "", raw, flags=re.IGNORECASE)
        cleaned = re.sub(r"```\n?", "", cleaned)
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            return self._create_local_questions(words)
        return self._normalize_questions(parsed if isinstance(parsed, list) else [], words)

    def _create_exercise_formats(self, words: List[str]) -> str:
        if not words:
            return ""
        picked = words[:4]
        block = [
            "🎮 **МИНИ-УПРАЖНЕНИЯ ДЛЯ ЗАПОМИНАНИЯ**",
            "",
            "1) Вставьте слово:",
            f"   I want to ___ this word today. ({picked[0]})",
            "",
            "2) Выберите перевод:",
            f"   {picked[1]} = ?",
            "   a) случай  b) " + translate_word(picked[1]) + "  c) быстро  d) забывать",
            "",
            "3) Соберите фразу:",
            f"   to / I / want / {picked[2]} / learn",
            "",
            "4) Найдите лишнее:",
            f"   {picked[3]}, table, orange, city  (какое слово не по теме?)",
        ]
        return "\n".join(block)

    def _create_audio_practice(self, words: List[str]) -> str:
        picked = [word for word in words[:5] if word]
        if not picked:
            return ""
        sentences = [
            "🔊 **АУДИО-ПРАКТИКА**",
            "",
            "Прослушайте текст в Mini App и повторите вслух:",
            "",
            f"I am learning {picked[0]} today.",
        ]
        if len(picked) > 1:
            sentences.append(f"The word {picked[1]} is useful for my English practice.")
        if len(picked) > 2:
            sentences.append(f"I can use {picked[2]} in a short sentence.")
        if len(picked) > 3:
            sentences.append(f"Please help me remember {picked[3]}.")
        if len(picked) > 4:
            sentences.append(f"Tomorrow I will practice {picked[4]} again.")
        sentences.extend(["", "Задание: нажмите «Прослушать урок», затем повторите текст 2 раза."])
        return "\n".join(sentences)
    
    def _extract_lesson_name(self, content: str) -> str:
        """Извлечение названия урока из контента"""
        # Ищем название в формате **УРОК: НАЗВАНИЕ**
        match = re.search(r'\*\*УРОК:\s*([^*]+)\*\*', content)
        if match:
            return match.group(1).strip()
        
        # Если не найдено, генерируем простое название
        return f"Персональный урок {datetime.now().strftime('%d.%m')}"
    
    def _create_local_lesson_content(self, words: List[str], level_name: str) -> str:
        lines = [
            "📚 **ПЕРСОНАЛЬНЫЙ УРОК**",
            "",
            f"Уровень: {level_name}",
            "",
            "Слова для повторения:",
        ]
        for word in words:
            lines.append(f"• {word} — {translate_word(word)}")
        lines.extend(["", "Примеры:"])
        for word in words[:4]:
            lines.append(f"• I want to practice the word '{word}' today.")
        lines.extend(["", self._create_audio_practice(words)])
        lines.extend(["", "Задание: составьте 3 своих предложения с любыми словами из списка."])
        lines.extend(["", self._create_exercise_formats(words)])
        return "\n".join(lines)

    def _create_local_questions(self, words: List[str]) -> List[Dict]:
        words = words[:8]
        if not words:
            return []
        w1 = words[0]
        w2 = words[1] if len(words) > 1 else words[0]
        w3 = words[2] if len(words) > 2 else words[0]
        w4 = words[3] if len(words) > 3 else words[0]
        w5 = words[4] if len(words) > 4 else words[0]

        questions: List[Dict] = [
            {
                "text": "Вставьте слово: I want to ___ this topic today.",
                "options": [w1, "table", "yellow", "city"],
                "correct_answer": w1,
                "weight": 1,
                "exercise_type": "fill_gap",
            },
            {
                "text": f"Выберите правильный перевод слова '{w2}'.",
                "options": [translate_word(w2), "случай", "потеря", "вчера"],
                "correct_answer": translate_word(w2),
                "weight": 1,
                "exercise_type": "meaning",
            },
            {
                "text": f"Выберите фразу, где слово '{w3}' использовано корректно.",
                "options": [
                    f"I use {w3} in my sentence.",
                    f"I am {w3} to school yesterday.",
                    f"{w3} are beautiful quickly.",
                    f"We {w3}ing the table nowly.",
                ],
                "correct_answer": f"I use {w3} in my sentence.",
                "weight": 2,
                "exercise_type": "choose",
            },
            {
                "text": f"Соберите правильный порядок слов с '{w4}'.",
                "options": [
                    f"I want to learn {w4} today.",
                    f"learn I {w4} to want today.",
                    f"today {w4} I to want learn.",
                    f"I today want learn to {w4}.",
                ],
                "correct_answer": f"I want to learn {w4} today.",
                "weight": 2,
                "exercise_type": "word_order",
            },
            {
                "text": f"Какое слово ближе по смыслу к '{w5}' в учебном контексте?",
                "options": [w5, "random", "banana", "winter"],
                "correct_answer": w5,
                "weight": 1,
                "exercise_type": "choose",
            },
        ]
        return questions

    def _save_lesson_to_db(self, name: str, content: str, level: str, user_id: int, questions: List[Dict]) -> int:
        """Сохранение урока в базу данных"""
        if user_id is None:
            raise ValueError("Персональный урок требует telegram_id (created_for_telegram_id)")
        owner_id = int(user_id)

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Получаем следующий порядковый номер для уровня
            cursor.execute(
                "SELECT MAX(lesson_order) FROM lessons WHERE level = ?",
                (level,)
            )
            result = cursor.fetchone()
            next_order = (result[0] or 0) + 1
            
            # Добавляем урок
            cursor.execute("""
                INSERT INTO lessons (level, name, content, lesson_order, created_for_telegram_id)
                VALUES (?, ?, ?, ?, ?)
            """, (level, name, content, next_order, owner_id))
            
            lesson_id = cursor.lastrowid
            
            # Добавляем вопросы
            for question in questions:
                cursor.execute("""
                    INSERT INTO questions (text, options, correct_answer, weight, level, lesson_id, exercise_type)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    question.get("text", ""),
                    json.dumps(question.get("options", []), ensure_ascii=False),
                    question.get("correct_answer", ""),
                    question.get("weight", 1),
                    level,
                    lesson_id,
                    question.get("exercise_type", "choose") or "choose",
                ))
            
            conn.commit()
            return lesson_id
    
    def get_user_words_for_lesson(self, user_id: int, limit: int = 8) -> List[str]:
        """Получение слов пользователя для создания урока"""
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Получаем неизученные слова пользователя
            cursor.execute("""
                SELECT word FROM dictionary_words 
                WHERE (telegram_id = ? OR user_id = ?) AND learned = 0
                ORDER BY difficulty_score DESC, added_date ASC
                LIMIT ?
            """, (user_id, user_id, limit))
            
            words = [row[0] for row in cursor.fetchall()]
            return words
    
    def create_lesson_for_user(self, user_id: int) -> Optional[Dict]:
        """Создание персонального урока для пользователя"""
        
        # Получаем информацию о пользователе
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT level FROM users WHERE telegram_id = ?", (user_id,))
            result = cursor.fetchone()
            
            if not result:
                return None
            
            user_level = normalize_level(result[0] or "A1")
        
        # Получаем слова пользователя
        user_words = self.get_user_words_for_lesson(user_id)
        
        if not user_words:
            return None
        
        # Генерируем урок
        return self.generate_lesson_from_words(user_words, user_level, user_id)

    def create_lesson_for_error_topic(self, user_id: int, topic: str, examples: List[str]) -> Optional[Dict]:
        """Создание персонального урока по накопленным ошибкам пользователя."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT level FROM users WHERE telegram_id = ?", (user_id,))
            row = cursor.fetchone()
            if not row:
                return None
            user_level = normalize_level(row[0] or "A1")

        topic_label = (topic or "grammar").strip().replace("_", " ")
        examples = [str(item).strip() for item in (examples or []) if str(item).strip()][:8]
        examples_block = "\n".join(f"- {item}" for item in examples) if examples else "- Нет примеров"
        lesson_name = f"Персональный разбор: {topic_label.title()}"

        content = ask_ai(
            "Ты преподаватель английского языка. Сделай персональный урок по типичным ошибкам ученика. "
            "Структура: краткое правило, частые ошибки и исправления, 5 мини-упражнений, мини-домашка. "
            "Пиши по-русски, без таблиц, до 2200 символов.",
            f"Тема: {topic_label}\nУровень: {user_level}\nПримеры ошибок:\n{examples_block}",
            0.35,
        )
        if not content:
            content = (
                f"📚 Персональный урок по теме: {topic_label}\n\n"
                "1) Разберите правило.\n"
                "2) Сравните свои ошибки с правильными вариантами.\n"
                "3) Выполните 5 упражнений.\n"
                "4) Напишите 5 предложений без этой ошибки."
            )

        seed_words = [topic_label.split()[0]] if topic_label else ["grammar"]
        questions = self._generate_questions_via_ai(seed_words, user_level)
        lesson_id = self._save_lesson_to_db(
            name=lesson_name,
            content=content,
            level=user_level,
            user_id=user_id,
            questions=questions,
        )
        return {
            "id": lesson_id,
            "name": lesson_name,
            "content": content,
            "level": user_level,
            "questions": questions,
            "words": seed_words,
        }


# Глобальный экземпляр (будет инициализирован с API ключом)
lesson_generator = None


def initialize_lesson_generator(api_key: str = None):
    """Инициализация генератора уроков с API ключом"""
    global lesson_generator
    
    # Импортируем путь к БД из models, чтобы использовать тот же файл
    from models import DB_PATH
    
    if not OPENAI_AVAILABLE:
        print("⚠️ OpenAI не установлен. Генерация уроков через ChatGPT недоступна.")
        print("💡 Для установки выполните: pip install openai")
        # Всё равно создаём генератор для дефолтных уроков
        lesson_generator = LessonGenerator(api_key=None, db_path=DB_PATH)
    else:
        lesson_generator = LessonGenerator(api_key, db_path=DB_PATH)
    
    # Создаем дефолтные уроки (работает без OpenAI)
    lesson_generator.create_default_lessons()
    
    print("✅ Генератор уроков инициализирован!")
    return lesson_generator 