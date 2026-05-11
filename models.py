"""
Модели базы данных для бота изучения английского языка
Схема соответствует диаграмме БД из отчёта
"""

from sqlalchemy import create_engine, Column, Integer, BigInteger, String, Text, Float, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from typing import Optional, Dict, Any, List
from datetime import datetime
from pathlib import Path
import json
import os

# Создаем базовый класс для моделей
Base = declarative_base()


# ==================== МОДЕЛИ ====================

class User(Base):
    """
    Пользователь системы (Telegram пользователь)
    Расширенная таблица с полями статистики
    """
    __tablename__ = 'users'
    
    telegram_id = Column(BigInteger, primary_key=True)
    username = Column(String(100), nullable=True)  # Имя пользователя
    level = Column(String(10), default='A1')  # A1, A2, B1, B2, C1
    total_xp = Column(Integer, default=0)  # Накопленный опыт
    streak_days = Column(Integer, default=0)  # Дни подряд
    last_activity = Column(DateTime, nullable=True)  # Для расчёта streak
    created_at = Column(DateTime, default=datetime.now)
    
    # Старые поля для совместимости (можно убрать позже)
    lessons_passed = Column(Text, default='[]')
    test_state = Column(Text, default='{}')
    
    # Связи
    results = relationship("Result", back_populates="user", cascade="all, delete-orphan")
    chat_messages = relationship("ChatMessage", back_populates="user", cascade="all, delete-orphan")
    dictionary_words = relationship("DictionaryWord", back_populates="user", cascade="all, delete-orphan")
    errors = relationship("UserError", back_populates="user", cascade="all, delete-orphan")


class Result(Base):
    """
    Результат прохождения урока
    Связывает User и Lesson (многие-ко-многим)
    """
    __tablename__ = 'results'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, ForeignKey('users.telegram_id'), nullable=False)
    lesson_id = Column(Integer, ForeignKey('lessons.id'), nullable=False)
    score = Column(Integer, default=0)
    time_spent = Column(Integer, default=0)  # В секундах
    notes = Column(Text, nullable=True)  # Заметки, ошибки и т.д.
    completed_at = Column(DateTime, default=datetime.now)
    
    # Связи
    user = relationship("User", back_populates="results")
    lesson = relationship("Lesson", back_populates="results")


class ChatMessage(Base):
    """
    Сообщение в общем чате
    """
    __tablename__ = 'chat_messages'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, ForeignKey('users.telegram_id'), nullable=False)
    username = Column(String(100), nullable=False)
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.now)
    
    # Связи
    user = relationship("User", back_populates="chat_messages")


class Lesson(Base):
    """
    Урок английского языка
    Уроки общие для всех пользователей
    """
    __tablename__ = 'lessons'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    level = Column(String(10), nullable=False)  # A1, A2, B1, B2, C1
    lesson_order = Column(Integer, nullable=False, default=1)  # Порядок урока в уровне
    created_for_telegram_id = Column(BigInteger, ForeignKey('users.telegram_id'), nullable=True)  # NULL = общий урок
    
    # Связи
    results = relationship("Result", back_populates="lesson")
    questions = relationship("Question", back_populates="lesson", cascade="all, delete-orphan")


class Question(Base):
    """
    Вопрос теста
    Может быть связан с уроком и/или словом из словаря
    """
    __tablename__ = 'questions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    word_id = Column(Integer, ForeignKey('dictionary_words.id'), nullable=True)  # Для персональных вопросов
    lesson_id = Column(Integer, ForeignKey('lessons.id'), nullable=True)
    text = Column(Text, nullable=False)
    options = Column(Text, nullable=False)  # JSON строка с вариантами ответов
    correct_answer = Column(String(255), nullable=False)
    weight = Column(Integer, default=1)  # Вес вопроса для определения уровня
    level = Column(String(10), nullable=False)  # A1, A2, B1, B2, C1
    exercise_type = Column(String(40), default='choose')  # fill_gap, choose, word_order, meaning
    
    # Связи
    lesson = relationship("Lesson", back_populates="questions")
    word = relationship("DictionaryWord", back_populates="questions", foreign_keys=[word_id])
    
    def get_options(self) -> List[str]:
        """Получить варианты ответов как список"""
        return json.loads(self.options) if self.options else []
    
    def set_options(self, options_list: List[str]):
        """Установить варианты ответов из списка"""
        self.options = json.dumps(options_list, ensure_ascii=False)


class DictionaryWord(Base):
    """
    Слово в персональном словаре пользователя
    """
    __tablename__ = 'dictionary_words'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, ForeignKey('users.telegram_id'), nullable=False)
    question_id = Column(Integer, ForeignKey('questions.id'), nullable=True)  # Связь с вопросом
    word = Column(String(100), nullable=False)
    translation = Column(String(200), nullable=True)
    definition = Column(Text, nullable=True)
    difficulty_score = Column(Float, default=1.0)  # Оценка сложности (1-10)
    frequency_score = Column(Float, default=1.0)  # Частота использования (1-10)
    added_date = Column(DateTime, default=datetime.now)
    learned = Column(Boolean, default=False)
    source_file = Column(String(200), nullable=True)
    
    # Для совместимости со старым кодом
    user_id = Column(Integer, nullable=True)  # Deprecated, use telegram_id
    
    # Связи
    user = relationship("User", back_populates="dictionary_words")
    questions = relationship("Question", back_populates="word", foreign_keys=[Question.word_id])


class UserError(Base):
    """
    Зафиксированная ошибка пользователя по теме (грамматика/лексика/перевод и т.д.)
    Используется для персонализированных рекомендаций и автогенерации уроков.
    """
    __tablename__ = 'user_errors'

    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, ForeignKey('users.telegram_id'), nullable=False)
    topic = Column(String(120), nullable=False)  # стабильный код темы ошибки
    source = Column(String(40), nullable=False, default="unknown")  # grammar|translation|dialog|test...
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    resolved = Column(Boolean, default=False)
    triggered_lesson_id = Column(Integer, ForeignKey('lessons.id'), nullable=True)

    user = relationship("User", back_populates="errors")


# ==================== НАСТРОЙКА БАЗЫ ДАННЫХ ====================

# Путь к базе данных (из переменной окружения или рядом с кодом).
# Если в .env попал плейсхолдер/пустое значение или путь в корень,
# переключаемся на безопасный локальный файл.
_BASE_DIR = Path(__file__).resolve().parent
_db_path_from_env = os.environ.get("DB_PATH", "").strip()
if not _db_path_from_env or _db_path_from_env in {"/absolute/path/to/bot_database.db", "/bot_database.db"}:
    DB_PATH = str(_BASE_DIR / "bot_database.db")
else:
    DB_PATH = os.path.expanduser(_db_path_from_env)
    if not os.path.isabs(DB_PATH):
        DB_PATH = str((_BASE_DIR / DB_PATH).resolve())
DATABASE_URL = f"sqlite:///{DB_PATH}"
print(f"📂 База данных: {DB_PATH}")

# Создаём движок. check_same_thread нужен для безопасной работы Flask/бота
# с одним SQLite-файлом из разных потоков.
engine = create_engine(
    DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False},
)

# Создаём фабрику сессий
Session = sessionmaker(bind=engine, expire_on_commit=False)


def init_db():
    """Инициализация базы данных - создание всех таблиц и начальных данных"""
    Base.metadata.create_all(engine)
    print("✅ База данных инициализирована")
    
    # Миграция старых данных если есть
    migrate_old_data()
    
    # Заполняем начальными данными если БД пустая
    populate_initial_data()


def get_session():
    """Получить новую сессию БД"""
    return Session()


# ==================== ФУНКЦИИ ДЛЯ РАБОТЫ С ПОЛЬЗОВАТЕЛЯМИ ====================

def get_user(telegram_id: int) -> Optional[User]:
    """Получение пользователя по telegram_id"""
    session = Session()
    try:
        user = session.query(User).filter(User.telegram_id == telegram_id).first()
        return user
    finally:
        session.close()


def create_user(telegram_id: int, username: str = None, level: str = 'A1') -> User:
    """Создание нового пользователя"""
    session = Session()
    try:
        user = User(
            telegram_id=telegram_id,
            username=username or f"User_{telegram_id}",
            level=level,
            total_xp=0,
            streak_days=0,
            lessons_passed='[]',
            test_state='{}',
            created_at=datetime.now()
        )
        session.add(user)
        session.commit()
        return user
    finally:
        session.close()


def get_or_create_user(telegram_id: int, username: str = None) -> User:
    """Получить или создать пользователя"""
    user = get_user(telegram_id)
    if not user:
        user = create_user(telegram_id, username)
    return user


def update_level(telegram_id: int, level: str):
    """Обновление уровня пользователя"""
    session = Session()
    try:
        user = session.query(User).filter(User.telegram_id == telegram_id).first()
        if user:
            user.level = level
            session.commit()
    finally:
        session.close()


def update_user_xp(telegram_id: int, xp_earned: int):
    """Добавить XP пользователю"""
    session = Session()
    try:
        user = session.query(User).filter(User.telegram_id == telegram_id).first()
        if user:
            user.total_xp += xp_earned
            
            # Обновляем streak
            now = datetime.now()
            if user.last_activity:
                days_diff = (now.date() - user.last_activity.date()).days
                if days_diff == 1:
                    user.streak_days += 1
                elif days_diff > 1:
                    user.streak_days = 1
            else:
                user.streak_days = 1
            
            user.last_activity = now
            session.commit()
    finally:
        session.close()


def get_test_state(telegram_id: int) -> Dict[str, Any]:
    """Получение состояния теста пользователя"""
    session = Session()
    try:
        user = session.query(User).filter(User.telegram_id == telegram_id).first()
        if user and user.test_state:
            return json.loads(user.test_state)
        return {}
    finally:
        session.close()


def update_test_state(telegram_id: int, state: Dict[str, Any]):
    """Обновление состояния теста пользователя"""
    session = Session()
    try:
        user = session.query(User).filter(User.telegram_id == telegram_id).first()
        if user:
            user.test_state = json.dumps(state)
            session.commit()
    finally:
        session.close()


# ==================== ФУНКЦИИ ДЛЯ РАБОТЫ С УРОКАМИ ====================

def get_all_lessons() -> List[Lesson]:
    """Получение всех уроков"""
    session = Session()
    try:
        lessons = session.query(Lesson).order_by(Lesson.level, Lesson.lesson_order).all()
        return lessons
    finally:
        session.close()


def get_lessons_by_level(level: str) -> List[Lesson]:
    """Получение уроков по уровню (A1, A2, B1, B2, C1)"""
    session = Session()
    try:
        lessons = session.query(Lesson).filter(Lesson.level == level).order_by(Lesson.lesson_order).all()
        return lessons
    finally:
        session.close()


def get_lesson_by_id(lesson_id: int) -> Optional[Lesson]:
    """Получение урока по ID"""
    session = Session()
    try:
        return session.query(Lesson).filter(Lesson.id == lesson_id).first()
    finally:
        session.close()


def add_lesson(name: str, content: str, level: str, order: int = None) -> Lesson:
    """
    Добавление нового урока
    
    Пример использования:
        add_lesson(
            name="Present Simple",
            content="Текст урока...",
            level="A1",
            lesson_order=3  # Если не указать, будет добавлен в конец
        )
    """
    session = Session()
    try:
        # Если order не указан, ставим в конец
        if order is None:
            max_order = session.query(Lesson).filter(Lesson.level == level).count()
            order = max_order + 1
        
        lesson = Lesson(
            name=name,
            content=content,
            level=level,
            lesson_order=order
        )
        session.add(lesson)
        session.commit()
        session.refresh(lesson)
        print(f"✅ Урок '{name}' добавлен (ID: {lesson.id}, уровень: {level})")
        return lesson
    finally:
        session.close()


def delete_lesson(lesson_id: int) -> bool:
    """Удаление урока по ID"""
    session = Session()
    try:
        lesson = session.query(Lesson).filter(Lesson.id == lesson_id).first()
        if lesson:
            session.delete(lesson)
            session.commit()
            print(f"✅ Урок ID={lesson_id} удалён")
            return True
        return False
    finally:
        session.close()


# ==================== ФУНКЦИИ ДЛЯ РАБОТЫ С ВОПРОСАМИ ====================

def get_all_questions() -> List[Question]:
    """Получение всех вопросов теста"""
    session = Session()
    try:
        questions = session.query(Question).order_by(Question.level, Question.id).all()
        return questions
    finally:
        session.close()


def get_questions_by_level(level: str) -> List[Question]:
    """Получение вопросов по уровню"""
    session = Session()
    try:
        return session.query(Question).filter(Question.level == level).all()
    finally:
        session.close()


def get_questions_by_lesson(lesson_id: int) -> List[Question]:
    """Получение вопросов по ID урока"""
    session = Session()
    try:
        return session.query(Question).filter(Question.lesson_id == lesson_id).all()
    finally:
        session.close()


def add_question(text: str, options: List[str], correct_answer: str, level: str, 
                 lesson_id: int = None, word_id: int = None, weight: int = 1) -> Question:
    """
    Добавление нового вопроса
    
    Пример использования:
        add_question(
            text="Choose the correct answer: 'She ___ to school.'",
            options=["go", "goes", "going", "went"],
            correct_answer="goes",
            level="A1",
            lesson_id=1  # Привязка к уроку (опционально)
        )
    """
    session = Session()
    try:
        question = Question(
            text=text,
            options=json.dumps(options, ensure_ascii=False),
            correct_answer=correct_answer,
            level=level,
            lesson_id=lesson_id,
            word_id=word_id,
            weight=weight
        )
        session.add(question)
        session.commit()
        session.refresh(question)
        print(f"✅ Вопрос добавлен (ID: {question.id})")
        return question
    finally:
        session.close()


# ==================== ФУНКЦИИ ДЛЯ РАБОТЫ С РЕЗУЛЬТАТАМИ ====================

def add_result(telegram_id: int, lesson_id: int, score: int, time_spent: int = 0, notes: str = None) -> Result:
    """Добавление результата прохождения урока"""
    session = Session()
    try:
        result = Result(
            telegram_id=telegram_id,
            lesson_id=lesson_id,
            score=score,
            time_spent=time_spent,
            notes=notes,
            completed_at=datetime.now()
        )
        session.add(result)
        session.commit()
        
        # Начисляем XP
        xp_earned = score * 10
        update_user_xp(telegram_id, xp_earned)
        
        return result
    finally:
        session.close()


def get_user_results(telegram_id: int) -> List[Result]:
    """Получение всех результатов пользователя"""
    session = Session()
    try:
        return session.query(Result).filter(Result.telegram_id == telegram_id).order_by(Result.completed_at.desc()).all()
    finally:
        session.close()


# ==================== ФУНКЦИИ ДЛЯ РАБОТЫ С ЧАТОМ ====================

def add_chat_message(telegram_id: int, username: str, message: str) -> ChatMessage:
    """Добавление сообщения в чат"""
    session = Session()
    try:
        msg = ChatMessage(
            telegram_id=telegram_id,
            username=username,
            message=message,
            created_at=datetime.now()
        )
        session.add(msg)
        session.commit()
        return msg
    finally:
        session.close()


def get_chat_messages(limit: int = 50) -> List[ChatMessage]:
    """Получение последних сообщений чата"""
    session = Session()
    try:
        return session.query(ChatMessage).order_by(ChatMessage.created_at.desc()).limit(limit).all()
    finally:
        session.close()


# ==================== НАЧАЛЬНЫЕ ДАННЫЕ ====================

def populate_initial_data():
    """Заполнение базы данных начальными уроками и вопросами"""
    session = Session()
    try:
        if session.query(Lesson).count() > 0:
            print("ℹ️ Уроки уже существуют, проверяю недостающие базовые данные")
        
        # Уроки
        lessons_data = [
            # A1
            {"level": "A1", "name": "Basic Greetings", "lesson_order": 1, "content": """🌟 Урок 1: Приветствия

1️⃣ Hello! - Привет!
2️⃣ Hi! - Привет! (неформально)
3️⃣ Good morning! - Доброе утро!
4️⃣ Good afternoon! - Добрый день!
5️⃣ Good evening! - Добрый вечер!
6️⃣ Goodbye! - До свидания!

🎯 Попрактикуйтесь в произношении!"""},
            
            {"level": "A1", "name": "Numbers 1-10", "lesson_order": 2, "content": """🔢 Урок 2: Числа от 1 до 10

one - один
two - два
three - три
four - четыре
five - пять
six - шесть
seven - семь
eight - восемь
nine - девять
ten - десять"""},
            
            # A2
            {"level": "A2", "name": "Daily Routine", "lesson_order": 1, "content": """📅 Распорядок дня

I wake up - Я просыпаюсь
I have breakfast - Я завтракаю
I go to work - Я иду на работу
I have lunch - Я обедаю
I come home - Я прихожу домой
I go to bed - Я иду спать"""},
            
            {"level": "A2", "name": "Shopping", "lesson_order": 2, "content": """🛍 Покупки

How much is it? - Сколько это стоит?
Can I help you? - Могу я вам помочь?
I'm just looking - Я просто смотрю
It's too expensive - Это слишком дорого
I'll take it - Я возьму это"""},
            
            # B1
            {"level": "B1", "name": "Weather Talk", "lesson_order": 1, "content": """🌤 Разговор о погоде

It's going to rain - Будет дождь
The weather forecast says... - Прогноз погоды говорит...
It's quite mild - Довольно тепло
I'm not used to this heat - Я не привык к такой жаре"""},
            
            {"level": "B1", "name": "Making Plans", "lesson_order": 2, "content": """📋 Планирование

Would you like to...? - Не хотели бы вы...?
I'm afraid I can't - К сожалению, я не могу
How about next week? - Как насчет следующей недели?
That works for me - Мне подходит"""},
            
            # B2
            {"level": "B2", "name": "Job Interview", "lesson_order": 1, "content": """👔 Собеседование

Tell me about yourself - Расскажите о себе
What are your strengths? - Каковы ваши сильные стороны?
Where do you see yourself in five years? - Где вы видите себя через 5 лет?"""},
            
            {"level": "B2", "name": "Giving Presentations", "lesson_order": 2, "content": """🎯 Презентации

Today I'll be talking about... - Сегодня я расскажу о...
To illustrate this point... - Чтобы проиллюстрировать...
In conclusion... - В заключение...
Are there any questions? - Есть ли вопросы?"""},
            
            # C1
            {"level": "C1", "name": "Idioms & Expressions", "lesson_order": 1, "content": """🎭 Идиомы

It's raining cats and dogs - Льет как из ведра
To bite off more than you can chew - Взять слишком много
To kill two birds with one stone - Убить двух зайцев
To be in the same boat - Быть в одной лодке"""},
            
            {"level": "C1", "name": "Academic Writing", "lesson_order": 2, "content": """📚 Академическое письмо

Furthermore... - Более того...
Nevertheless... - Тем не менее...
It can be argued that... - Можно утверждать, что...
Research suggests that... - Исследования показывают..."""}
        ]
        
        for l_data in lessons_data:
            exists = session.query(Lesson).filter(
                Lesson.name == l_data["name"],
                Lesson.level == l_data["level"],
            ).first()
            if not exists:
                lesson = Lesson(**l_data)
                session.add(lesson)
        
        # Вопросы
        questions_data = [
            {"text": "Choose: 'I ___ a student.'", "options": ["am", "is", "are", "be"], 
             "correct_answer": "am", "weight": 1, "level": "A1"},
            {"text": "Choose: 'She ___ apples.'", "options": ["like", "likes", "liking", "liked"],
             "correct_answer": "likes", "weight": 1, "level": "A1"},
            {"text": "Choose the plural: 'one book, two ___.'", "options": ["book", "books", "bookes", "book's"],
             "correct_answer": "books", "weight": 1, "level": "A1"},
            {"text": "Past tense: 'Yesterday, I ___ to the store.'", "options": ["go", "went", "gone", "going"],
             "correct_answer": "went", "weight": 2, "level": "A2"},
            {"text": "Choose: 'I am interested ___ music.'", "options": ["on", "in", "at", "for"],
             "correct_answer": "in", "weight": 2, "level": "A2"},
            {"text": "Choose: 'There isn't ___ milk left.'", "options": ["some", "many", "any", "few"],
             "correct_answer": "any", "weight": 2, "level": "A2"},
            {"text": "Conditional: 'If I ___ rich, I would buy a house.'", "options": ["am", "were", "was", "be"],
             "correct_answer": "were", "weight": 3, "level": "B1"},
            {"text": "Choose: 'I have ___ finished my homework.'", "options": ["yet", "already", "still", "soon"],
             "correct_answer": "already", "weight": 3, "level": "B1"},
            {"text": "Choose: 'The book ___ by millions of people.'", "options": ["reads", "is read", "read", "is reading"],
             "correct_answer": "is read", "weight": 3, "level": "B1"},
            {"text": "Choose: 'I used to ___ early when I was a student.'", "options": ["wake up", "woke up", "waking up", "to wake up"],
             "correct_answer": "wake up", "weight": 3, "level": "B1"},
            {"text": "Choose: 'This is the best film I ___ seen.'", "options": ["never", "ever", "already", "yet"],
             "correct_answer": "ever", "weight": 3, "level": "B1"},
            {"text": "'She insisted ___ the truth.'", "options": ["to tell", "telling", "on telling", "to telling"],
             "correct_answer": "on telling", "weight": 4, "level": "B2"},
            {"text": "Choose: 'Had I known, I ___ earlier.'", "options": ["will come", "would have come", "came", "come"],
             "correct_answer": "would have come", "weight": 4, "level": "B2"},
            {"text": "Choose: 'The proposal was turned ___ by the committee.'", "options": ["up", "down", "in", "off"],
             "correct_answer": "down", "weight": 4, "level": "B2"},
            {"text": "Choose: 'Despite ___ tired, he kept studying.'", "options": ["be", "being", "to be", "was"],
             "correct_answer": "being", "weight": 4, "level": "B2"},
            {"text": "Choose: 'I wish I ___ more attention in class.'", "options": ["pay", "paid", "had paid", "would pay"],
             "correct_answer": "had paid", "weight": 4, "level": "B2"},
            {"text": "Response to 'I'm having second thoughts':", 
             "options": ["Me too", "Having what?", "I'm getting cold feet as well", "I don't like second places"],
             "correct_answer": "I'm getting cold feet as well", "weight": 5, "level": "C1"},
            {"text": "Choose: 'No sooner ___ than the phone rang.'", "options": ["I sat down", "had I sat down", "I had sat down", "did I sat"],
             "correct_answer": "had I sat down", "weight": 5, "level": "C1"},
            {"text": "Choose the closest meaning of 'to mitigate'.", "options": ["to worsen", "to reduce", "to ignore", "to repeat"],
             "correct_answer": "to reduce", "weight": 5, "level": "C1"},
            {"text": "Choose: 'Seldom ___ such a convincing argument.'", "options": ["I have heard", "have I heard", "I heard", "did I heard"],
             "correct_answer": "have I heard", "weight": 5, "level": "C1"},
            {"text": "Choose the closest meaning of 'ubiquitous'.", "options": ["rare", "everywhere", "temporary", "unclear"],
             "correct_answer": "everywhere", "weight": 5, "level": "C1"}
        ]
        
        for q_data in questions_data:
            exists = session.query(Question).filter(Question.text == q_data["text"]).first()
            if not exists:
                question = Question(
                    text=q_data["text"],
                    options=json.dumps(q_data["options"], ensure_ascii=False),
                    correct_answer=q_data["correct_answer"],
                    weight=q_data["weight"],
                    level=q_data["level"]
                )
                session.add(question)
        
        session.commit()
        print("✅ Начальные данные добавлены")
        
    finally:
        session.close()


# ==================== МИГРАЦИЯ СТАРЫХ ДАННЫХ ====================

def migrate_old_data():
    """Миграция старых данных (уровни 1-5 → A1-C1)"""
    ensure_sqlite_schema()
    session = Session()
    try:
        level_map = {'1': 'A1', '2': 'A2', '3': 'B1', '4': 'B2', '5': 'C1',
                     1: 'A1', 2: 'A2', 3: 'B1', 4: 'B2', 5: 'C1'}
        
        # Миграция уровней пользователей
        users = session.query(User).all()
        for user in users:
            if user.level in level_map:
                user.level = level_map[user.level]
        
        # Миграция уровней уроков
        lessons = session.query(Lesson).all()
        for lesson in lessons:
            if lesson.level in level_map:
                lesson.level = level_map[lesson.level]
        
        # Миграция уровней вопросов
        questions = session.query(Question).all()
        for q in questions:
            if q.level in level_map:
                q.level = level_map[q.level]
        
        # Миграция DictionaryWord.user_id → telegram_id
        words = session.query(DictionaryWord).all()
        for word in words:
            if word.user_id and not word.telegram_id:
                word.telegram_id = word.user_id
        
        session.commit()
        print("✅ Данные мигрированы")
    finally:
        session.close()


def ensure_sqlite_schema():
    """Мини-мigrations для уже созданной SQLite-БД без Alembic."""
    additions = {
        "users": {
            "username": "VARCHAR(100)",
            "total_xp": "INTEGER DEFAULT 0",
            "streak_days": "INTEGER DEFAULT 0",
            "last_activity": "DATETIME",
            "created_at": "DATETIME",
            "lessons_passed": "TEXT DEFAULT '[]'",
            "test_state": "TEXT DEFAULT '{}'",
        },
        "results": {
            "time_spent": "INTEGER DEFAULT 0",
            "notes": "TEXT",
            "completed_at": "DATETIME",
        },
        "dictionary_words": {
            "translation": "VARCHAR(200)",
            "definition": "TEXT",
            "difficulty_score": "FLOAT DEFAULT 1.0",
            "frequency_score": "FLOAT DEFAULT 1.0",
            "added_date": "DATETIME",
            "learned": "BOOLEAN DEFAULT 0",
            "source_file": "VARCHAR(200)",
            "user_id": "INTEGER",
        },
        "lessons": {
            "lesson_order": "INTEGER DEFAULT 1",
            "created_for_telegram_id": "BIGINT",
        },
        "questions": {
            "exercise_type": "VARCHAR(40) DEFAULT 'choose'",
        },
    }

    with engine.begin() as conn:
        for table, columns in additions.items():
            existing = {
                row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            }
            if not existing:
                continue
            for column, ddl in columns.items():
                if column not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


if __name__ == "__main__":
    print("=" * 50)
    print("Инициализация базы данных")
    print("=" * 50)
    init_db()
