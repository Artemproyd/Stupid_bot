"""
Общие учебные правила для бота и WebApp.
Здесь нет внешних API: функции дают рабочий базовый режим, который позже можно
заменить на OpenAI/TTS-провайдера без переписывания хендлеров.
"""

from __future__ import annotations

from difflib import SequenceMatcher
import re
from typing import Iterable


LEVELS = ["A1", "A2", "B1", "B2", "C1"]
LEVEL_NAMES = {
    "A1": "A1 Beginner",
    "A2": "A2 Elementary",
    "B1": "B1 Intermediate",
    "B2": "B2 Upper-Intermediate",
    "C1": "C1 Advanced",
}
LEVEL_EMOJI = {"A1": "🟢", "A2": "🔵", "B1": "🟡", "B2": "🟠", "C1": "🔴"}
LEVEL_TO_NUM = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5}
NUM_TO_LEVEL = {1: "A1", 2: "A2", 3: "B1", 4: "B2", 5: "C1"}


SIMPLE_TRANSLATIONS = {
    "ability": "способность",
    "accept": "принимать",
    "achieve": "достигать",
    "appointment": "встреча",
    "available": "доступный",
    "beautiful": "красивый",
    "because": "потому что",
    "believe": "верить",
    "comfortable": "удобный",
    "communication": "общение",
    "condition": "условие",
    "conversation": "разговор",
    "decision": "решение",
    "different": "разный",
    "education": "образование",
    "environment": "окружение",
    "experience": "опыт",
    "important": "важный",
    "information": "информация",
    "knowledge": "знание",
    "language": "язык",
    "necessary": "необходимый",
    "opportunity": "возможность",
    "practice": "практика",
    "recommendation": "рекомендация",
    "responsibility": "ответственность",
    "situation": "ситуация",
    "successful": "успешный",
    "understand": "понимать",
    "vocabulary": "словарь",
}


BAD_CHAT_WORDS = {
    "spam",
    "scam",
    "casino",
    "казино",
    "скам",
}


def normalize_level(level: object, default: str = "A1") -> str:
    if level is None:
        return default
    if isinstance(level, int):
        return NUM_TO_LEVEL.get(level, default)
    value = str(level).strip().upper()
    if value in LEVELS:
        return value
    if value in {"1", "2", "3", "4", "5"}:
        return NUM_TO_LEVEL[int(value)]
    return default


def level_rank(level: object) -> int:
    return LEVEL_TO_NUM.get(normalize_level(level), 1)


def visible_lesson_levels(level: object) -> list[str]:
    """Уроки доступны: все уровни ниже текущего, текущий и один следующий."""
    current = normalize_level(level)
    current_index = LEVELS.index(current)
    max_index = min(len(LEVELS) - 1, current_index + 1)
    return LEVELS[: max_index + 1]


def estimate_level(correct_weight: int, total_weight: int) -> str:
    if total_weight <= 0:
        return "A1"
    ratio = correct_weight / total_weight
    if ratio >= 0.86:
        return "C1"
    if ratio >= 0.72:
        return "B2"
    if ratio >= 0.56:
        return "B1"
    if ratio >= 0.36:
        return "A2"
    return "A1"


def xp_for_score(score_percent: int, base: int = 20) -> int:
    return max(5, int(base * max(score_percent, 0) / 100))


def translate_word(word: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z'-]", "", word).lower()
    if not cleaned:
        return ""
    return SIMPLE_TRANSLATIONS.get(cleaned, "перевод уточните в словаре")


def define_word(word: str, difficulty: float | int = 1) -> str:
    cleaned = re.sub(r"[^a-zA-Z'-]", "", word).lower()
    translation = translate_word(cleaned)
    if difficulty >= 7:
        hint = "слово повышенной сложности, его стоит повторять в примерах"
    elif difficulty >= 4:
        hint = "полезное слово среднего уровня"
    else:
        hint = "базовое слово для активного словаря"
    return f"{translation}; {hint}"


def grammar_exercises_for_level(level: object) -> list[dict]:
    rank = level_rank(level)
    exercises = [
        {
            "title": "Present Simple",
            "question": "She ___ coffee every morning.",
            "options": ["drink", "drinks", "is drinking", "drank"],
            "correct": "drinks",
            "explanation": "В Present Simple для he/she/it добавляем -s: she drinks.",
            "level": 1,
        },
        {
            "title": "Present Continuous",
            "question": "They ___ English right now.",
            "options": ["study", "studies", "are studying", "studied"],
            "correct": "are studying",
            "explanation": "Right now указывает на действие сейчас: are studying.",
            "level": 1,
        },
        {
            "title": "Past Simple",
            "question": "Yesterday I ___ a new word.",
            "options": ["learn", "learned", "am learning", "will learn"],
            "correct": "learned",
            "explanation": "Yesterday требует Past Simple: learned.",
            "level": 2,
        },
        {
            "title": "Present Perfect",
            "question": "I ___ already finished the lesson.",
            "options": ["am", "have", "was", "will"],
            "correct": "have",
            "explanation": "Already часто используется с Present Perfect: have finished.",
            "level": 3,
        },
        {
            "title": "Second Conditional",
            "question": "If I had more time, I ___ more books.",
            "options": ["read", "will read", "would read", "am reading"],
            "correct": "would read",
            "explanation": "Во втором условном: If + Past Simple, would + verb.",
            "level": 4,
        },
        {
            "title": "Inversion",
            "question": "Hardly ___ arrived when it started raining.",
            "options": ["I had", "had I", "I have", "have I"],
            "correct": "had I",
            "explanation": "После hardly в начале предложения используется инверсия: had I.",
            "level": 5,
        },
    ]
    return [item for item in exercises if item["level"] <= rank] or exercises[:1]


def translation_exercises_for_level(level: object) -> list[dict]:
    rank = level_rank(level)
    exercises = [
        {
            "source": "Я обычно пью кофе утром.",
            "reference": "I usually drink coffee in the morning.",
            "keywords": {"i", "usually", "drink", "coffee", "morning"},
            "level": 1,
        },
        {
            "source": "Она сейчас читает интересную книгу.",
            "reference": "She is reading an interesting book now.",
            "keywords": {"she", "is", "reading", "interesting", "book", "now"},
            "level": 2,
        },
        {
            "source": "Мы уже закончили этот урок.",
            "reference": "We have already finished this lesson.",
            "keywords": {"we", "have", "already", "finished", "lesson"},
            "level": 3,
        },
        {
            "source": "Если бы у меня было больше времени, я бы практиковался каждый день.",
            "reference": "If I had more time, I would practice every day.",
            "keywords": {"if", "had", "more", "time", "would", "practice", "every", "day"},
            "level": 4,
        },
        {
            "source": "Едва я начал говорить, как понял свою ошибку.",
            "reference": "Hardly had I started speaking when I realized my mistake.",
            "keywords": {"hardly", "had", "started", "speaking", "realized", "mistake"},
            "level": 5,
        },
    ]
    return [item for item in exercises if item["level"] <= rank] or exercises[:1]


def evaluate_translation(user_text: str, reference: str, keywords: Iterable[str]) -> dict:
    normalized_user = " ".join(re.findall(r"[a-zA-Z']+", user_text.lower()))
    normalized_reference = " ".join(re.findall(r"[a-zA-Z']+", reference.lower()))
    user_words = set(normalized_user.split())
    keyword_set = set(keywords)
    keyword_score = len(user_words & keyword_set) / max(len(keyword_set), 1)
    similarity = SequenceMatcher(None, normalized_user, normalized_reference).ratio()
    score = round((keyword_score * 0.7 + similarity * 0.3) * 100)
    missing = sorted(keyword_set - user_words)
    return {
        "score": max(0, min(100, score)),
        "missing": missing[:5],
        "similarity": round(similarity * 100),
    }


DIALOGUE_SCENARIOS = {
    "cafe": {
        "title": "кафе",
        "role": "Waiter",
        "intro": "Представьте, что вы в кафе. Отвечайте на английском короткими фразами.",
        "prompts": {
            1: "Good afternoon! What would you like to order?",
            2: "Great choice! Would you like anything to eat?",
            3: "Perfect. For here or to go?",
            4: "How would you like to pay?",
        },
    },
    "hotel": {
        "title": "отель",
        "role": "Receptionist",
        "intro": "Представьте, что вы заселяетесь в отель и говорите с администратором.",
        "prompts": {
            1: "Good evening! Do you have a reservation?",
            2: "Could I have your name, please?",
            3: "Would you like a room with breakfast included?",
            4: "How many nights are you staying?",
        },
    },
    "shop": {
        "title": "магазин",
        "role": "Shop assistant",
        "intro": "Представьте, что вы покупаете одежду и говорите с консультантом.",
        "prompts": {
            1: "Hello! Can I help you find something?",
            2: "What size are you looking for?",
            3: "Would you like to try it on?",
            4: "How would you like to pay?",
        },
    },
    "airport": {
        "title": "аэропорт",
        "role": "Agent",
        "intro": "Представьте, что вы регистрируетесь на рейс в аэропорту.",
        "prompts": {
            1: "Good morning! May I see your passport, please?",
            2: "Do you have any bags to check in?",
            3: "Would you prefer a window or an aisle seat?",
            4: "Do you have any questions about your gate?",
        },
    },
}


def dialogue_scenario(scenario: str | None = None) -> dict:
    return DIALOGUE_SCENARIOS.get(scenario or "cafe", DIALOGUE_SCENARIOS["cafe"])


def dialogue_prompt(step: int, scenario: str | None = None) -> str:
    prompts = dialogue_scenario(scenario)["prompts"]
    return prompts.get(step, "Thank you! Have a nice day.")


def dialogue_feedback(answer: str) -> tuple[bool, str]:
    english_words = re.findall(r"[a-zA-Z']+", answer or "")
    if len(english_words) < 2:
        return False, "Попробуйте ответить на английском чуть подробнее."
    return True, ""


def build_recommendations(level: object, lessons_done: int, words_count: int, weak_notes: list[str] | None = None) -> list[str]:
    level = normalize_level(level)
    tips = []
    if lessons_done == 0:
        tips.append(f"Начните с первого урока уровня {level}: так бот быстрее подберёт практику.")
    elif lessons_done < 5:
        tips.append(f"Вы прошли {lessons_done} уроков. Следующая цель: 5 уроков и регулярный streak.")
    else:
        tips.append(f"Уже {lessons_done} уроков. Добавьте повторение старых тем, чтобы закрепить результат.")

    if words_count == 0:
        tips.append("Загрузите любой английский текст в словарь, чтобы получить персональные слова.")
    elif words_count < 20:
        tips.append(f"В словаре {words_count} слов. Создайте урок по ним и повторите сложные.")
    else:
        tips.append(f"В словаре {words_count} слов. Отметьте изученные и сфокусируйтесь на сложных.")

    if weak_notes:
        tips.append("Повторите темы из последних ошибок: " + ", ".join(weak_notes[:3]) + ".")
    else:
        tips.append("Чередуйте уроки, перевод и разговорную практику: так прогресс будет ровнее.")
    return tips


def sanitize_chat_message(text: str, max_len: int = 500) -> tuple[bool, str]:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return False, ""
    lowered = cleaned.lower()
    if any(word in lowered for word in BAD_CHAT_WORDS):
        return False, ""
    return True, cleaned[:max_len]


ERROR_TOPIC_TITLES = {
    "present_simple": "Present Simple",
    "present_continuous": "Present Continuous",
    "past_simple": "Past Simple",
    "present_perfect": "Present Perfect",
    "articles": "Articles",
    "prepositions": "Prepositions",
    "word_order": "Word Order",
    "translation_accuracy": "Translation Accuracy",
    "vocabulary_gap": "Vocabulary Gaps",
    "dialogue_politeness": "Dialogue Politeness",
    "general_grammar": "General Grammar",
}


def detect_error_topics(user_text: str, context: str = "", missing_keywords: Iterable[str] | None = None) -> list[str]:
    """Простая эвристика для классификации ошибок по темам."""
    text = (user_text or "").strip().lower()
    ctx = (context or "").strip().lower()
    merged = f"{ctx} {text}"
    topics: list[str] = []

    if re.search(r"\b(a|an|the)\b", merged):
        topics.append("articles")
    if re.search(r"\b(in|on|at|to|for|from|with)\b", merged):
        topics.append("prepositions")
    if re.search(r"\b(already|yet|just|ever|never)\b", merged):
        topics.append("present_perfect")
    if re.search(r"\b(yesterday|last|ago)\b", merged):
        topics.append("past_simple")
    if re.search(r"\b(now|right now|currently)\b", merged):
        topics.append("present_continuous")
    if re.search(r"\b(he|she|it)\b", merged) and re.search(r"\b\w+s\b", merged) is None:
        topics.append("present_simple")

    if missing_keywords:
        topics.append("vocabulary_gap")
        if any(word in {"is", "are", "was", "were", "have", "has", "had"} for word in missing_keywords):
            topics.append("general_grammar")

    if len(text.split()) >= 3 and re.search(r"[а-яё]", text):
        topics.append("dialogue_politeness")

    if not topics:
        topics.append("general_grammar")

    unique: list[str] = []
    for topic in topics:
        if topic not in unique:
            unique.append(topic)
    return unique
