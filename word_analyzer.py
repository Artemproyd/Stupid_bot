import re
import math
from typing import List, Dict, Tuple
import string
import json

class WordComplexityAnalyzer:
    """
    Анализатор сложности слов на основе различных признаков.
    Использует простые эвристики, которые можно заменить на нейронную сеть.
    """
    
    def __init__(self):
        # Список часто используемых простых слов
        self.common_words = {
            'the', 'be', 'to', 'of', 'and', 'a', 'in', 'that', 'have', 'i', 'it', 'for', 'not', 'on', 'with',
            'he', 'as', 'you', 'do', 'at', 'this', 'but', 'his', 'by', 'from', 'they', 'she', 'or', 'an',
            'will', 'my', 'one', 'all', 'would', 'there', 'their', 'what', 'so', 'up', 'out', 'if', 'about',
            'who', 'get', 'which', 'go', 'me', 'when', 'make', 'can', 'like', 'time', 'no', 'just', 'him',
            'know', 'take', 'people', 'into', 'year', 'your', 'good', 'some', 'could', 'them', 'see', 'other',
            'than', 'then', 'now', 'look', 'only', 'come', 'its', 'over', 'think', 'also', 'back', 'after',
            'use', 'two', 'how', 'our', 'work', 'first', 'well', 'way', 'even', 'new', 'want', 'because',
            'any', 'these', 'give', 'day', 'most', 'us', 'is', 'was', 'are', 'been', 'has', 'had', 'were'
        }
        
        # Префиксы и суффиксы, увеличивающие сложность
        self.complex_prefixes = {
            'anti', 'auto', 'co', 'de', 'dis', 'en', 'em', 'fore', 'in', 'im', 'il', 'ir', 'inter', 'mid',
            'mis', 'non', 'over', 'pre', 're', 'semi', 'sub', 'super', 'trans', 'un', 'under', 'multi',
            'micro', 'mega', 'bio', 'geo', 'hydro', 'neo', 'pseudo', 'proto', 'ultra'
        }
        
        self.complex_suffixes = {
            'able', 'ible', 'al', 'ial', 'ed', 'en', 'er', 'est', 'ful', 'ic', 'ing', 'ion', 'tion',
            'ation', 'ition', 'ity', 'ty', 'ive', 'ative', 'itive', 'less', 'ly', 'ment', 'ness',
            'ous', 'eous', 'ious', 'ship', 'ward', 'wise', 'ology', 'graphy', 'phobia', 'cracy'
        }
    
    def analyze_word(self, word: str, user_level: int = 1) -> Dict[str, int]:
        """
        Анализирует сложность слова и возвращает оценки
        
        Args:
            word: слово для анализа
            user_level: уровень пользователя (1-5)
            
        Returns:
            Dict с оценками сложности и частоты
        """
        word = word.lower().strip(string.punctuation)
        
        if not word or len(word) < 2:
            return {'difficulty': 1, 'frequency': 1}
        
        # Базовые признаки
        length_score = self._calculate_length_score(word)
        frequency_score = self._calculate_frequency_score(word)
        morphology_score = self._calculate_morphology_score(word)
        syllable_score = self._calculate_syllable_score(word)
        
        # Итоговая сложность (1-10)
        difficulty = min(10, max(1, int(
            (length_score * 0.2 + 
             morphology_score * 0.3 + 
             syllable_score * 0.2 + 
             (10 - frequency_score) * 0.3)
        )))
        
        # Корректируем по уровню пользователя
        # Поддержка как числовых (1-5) так и строковых (A1-C1) уровней
        level_map = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5}
        level_num = level_map.get(user_level, user_level) if isinstance(user_level, str) else user_level
        
        if level_num <= 2:  # A1-A2
            difficulty = min(10, difficulty + 2)
        elif level_num >= 4:  # B2-C1
            difficulty = max(1, difficulty - 1)
        
        return {
            'difficulty': difficulty,
            'frequency': frequency_score
        }

    def _parse_ai_json(self, raw: str) -> List[Dict]:
        cleaned = (raw or "").strip()
        if not cleaned:
            return []
        cleaned = re.sub(r"^```json", "", cleaned, flags=re.IGNORECASE).strip()
        cleaned = re.sub(r"^```", "", cleaned).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()
        try:
            data = json.loads(cleaned)
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    def _ai_insights(self, words: List[str], user_level: int = 1) -> Dict[str, Dict]:
        if not words:
            return {}
        try:
            from ai_client import ask_ai
        except Exception:
            return {}

        prompt = (
            "Ты лингвист и преподаватель английского. "
            "Для каждого слова оцени:\n"
            "- difficulty: сложность для ученика (1-10)\n"
            "- frequency: частотность в живом современном английском (1-10)\n"
            "- popularity: very_common/common/uncommon/rare\n"
            "- translation: короткий перевод на русский\n"
            "- note: краткий комментарий на русском до 70 символов\n"
            "- example_ru: короткий русский пример для тренировки перевода, подходящий уровню\n"
            "Верни строго JSON-массив объектов с полями "
            "word,difficulty,frequency,popularity,translation,note,example_ru."
        )
        mapped: Dict[str, Dict] = {}
        # Ollama на слабом VPS часто отдаёт 500 на больших списках, поэтому просим маленькими пачками.
        for start in range(0, len(words), 8):
            chunk = words[start:start + 8]
            raw = ask_ai(prompt, f"Уровень ученика: {user_level}\nСлова: {', '.join(chunk)}", 0.2)
            data = self._parse_ai_json(raw or "")
            if not data:
                continue
            for item in data:
                if not isinstance(item, dict):
                    continue
                word = str(item.get("word", "")).lower().strip()
                if not word:
                    continue
                mapped[word] = item
        return mapped
    
    def _calculate_length_score(self, word: str) -> int:
        """Оценка сложности по длине слова"""
        length = len(word)
        if length <= 3:
            return 1
        elif length <= 5:
            return 2
        elif length <= 7:
            return 4
        elif length <= 10:
            return 6
        else:
            return 8
    
    def _calculate_frequency_score(self, word: str) -> int:
        """Оценка частоты использования слова"""
        if word in self.common_words:
            return 9  # Очень частое
        elif len(word) <= 4 and word.isalpha():
            return 7  # Скорее всего частое
        elif any(word.startswith(prefix) for prefix in ['ing', 'ed', 'er', 'ly']):
            return 5  # Средняя частота
        else:
            return 3  # Редкое
    
    def _calculate_morphology_score(self, word: str) -> int:
        """Оценка морфологической сложности"""
        score = 1
        
        # Проверяем префиксы
        for prefix in self.complex_prefixes:
            if word.startswith(prefix):
                score += 2
                break
        
        # Проверяем суффиксы
        for suffix in self.complex_suffixes:
            if word.endswith(suffix):
                score += 1
                break
        
        # Составные слова (содержат дефисы)
        if '-' in word:
            score += 2
        
        return min(8, score)
    
    def _calculate_syllable_score(self, word: str) -> int:
        """Оценка сложности по количеству слогов"""
        syllables = self._count_syllables(word)
        if syllables <= 1:
            return 1
        elif syllables <= 2:
            return 2
        elif syllables <= 3:
            return 4
        else:
            return 6
    
    def _count_syllables(self, word: str) -> int:
        """Подсчет количества слогов в слове"""
        word = word.lower()
        vowels = 'aeiouy'
        syllable_count = 0
        previous_char_was_vowel = False
        
        for char in word:
            if char in vowels:
                if not previous_char_was_vowel:
                    syllable_count += 1
                previous_char_was_vowel = True
            else:
                previous_char_was_vowel = False
        
        # Корректировки
        if word.endswith('e'):
            syllable_count -= 1
        if syllable_count == 0:
            syllable_count = 1
            
        return syllable_count
    
    def extract_words_from_text(self, text: str, min_length: int = 3) -> List[str]:
        """Извлекает слова из текста"""
        # Убираем знаки препинания и разбиваем на слова
        words = re.findall(r'\b[a-zA-Z]+\b', text.lower())
        
        # Фильтруем по длине и убираем дубликаты, сохраняя порядок появления в тексте.
        unique_words = list(dict.fromkeys(
            word for word in words
            if len(word) >= min_length and word.isalpha()
        ))
        
        return unique_words
    
    def analyze_text(self, text: str, user_level: int = 1, max_words: int = 20) -> List[Dict]:
        """
        Анализирует текст и возвращает самые подходящие слова для изучения
        
        Args:
            text: текст для анализа
            user_level: уровень пользователя (1-5)
            max_words: максимальное количество слов для возврата
            
        Returns:
            Список словарей с информацией о словах
        """
        words = self.extract_words_from_text(text)
        analyzed_words = []
        
        for word in words:
            if word not in self.common_words:  # Пропускаем слишком простые слова
                analysis = self.analyze_word(word, user_level)
                analyzed_words.append({
                    'word': word,
                    'difficulty': analysis['difficulty'],
                    'frequency': analysis['frequency'],
                    'score': analysis['difficulty'] + (10 - analysis['frequency'])  # Общий балл
                })
        
        # Сортируем по общему баллу и возвращаем топ слов
        analyzed_words.sort(key=lambda x: x['score'], reverse=True)
        return analyzed_words[:max_words]

    def analyze_text_with_ai(self, text: str, user_level: int = 1, max_words: int = 20) -> List[Dict]:
        """
        Гибридный анализ: эвристики + оценка от ИИ (если доступен).
        При недоступном ИИ возвращается обычный эвристический анализ.
        """
        base_words = self.analyze_text(text, user_level=user_level, max_words=max_words * 2)
        if not base_words:
            return []

        ai_data = self._ai_insights([w["word"] for w in base_words], user_level=user_level)
        try:
            from translation_client import translate_words_english_to_russian
            fallback_translations = translate_words_english_to_russian([w["word"] for w in base_words])
        except Exception:
            fallback_translations = {}
        result = []
        for item in base_words:
            word = item["word"]
            ai_item = ai_data.get(word, {})
            ai_diff = int(ai_item.get("difficulty", item["difficulty"])) if ai_item else item["difficulty"]
            ai_freq = int(ai_item.get("frequency", item["frequency"])) if ai_item else item["frequency"]

            difficulty = int(round(item["difficulty"] * 0.6 + ai_diff * 0.4))
            frequency = int(round(item["frequency"] * 0.5 + ai_freq * 0.5))
            difficulty = max(1, min(10, difficulty))
            frequency = max(1, min(10, frequency))

            enriched = {
                "word": word,
                "difficulty": difficulty,
                "frequency": frequency,
                "score": difficulty + (10 - frequency),
                "popularity": ai_item.get("popularity", "unknown"),
                "translation": ai_item.get("translation", "") or fallback_translations.get(word, ""),
                "ai_note": ai_item.get("note", ""),
                "example_ru": ai_item.get("example_ru", ""),
            }
            result.append(enriched)

        result.sort(key=lambda x: x["score"], reverse=True)
        return result[:max_words]

# Глобальный экземпляр анализатора
word_analyzer = WordComplexityAnalyzer()

# Для будущего обучения нейронной сети
class NeuralWordAnalyzer:
    """
    Заготовка для нейронной сети.
    Можно обучить на датасете слов с их сложностью.
    """
    
    def __init__(self):
        self.model = None
        self.is_trained = False
    
    def prepare_features(self, word: str) -> List[float]:
        """Подготавливает признаки слова для нейронной сети"""
        features = []
        
        # Длина слова (нормализованная)
        features.append(len(word) / 20.0)
        
        # Количество слогов (нормализованное)
        syllables = word_analyzer._count_syllables(word)
        features.append(syllables / 10.0)
        
        # Есть ли сложные префиксы/суффиксы
        has_complex_prefix = any(word.startswith(p) for p in word_analyzer.complex_prefixes)
        has_complex_suffix = any(word.endswith(s) for s in word_analyzer.complex_suffixes)
        features.append(1.0 if has_complex_prefix else 0.0)
        features.append(1.0 if has_complex_suffix else 0.0)
        
        # Частота гласных
        vowel_ratio = sum(1 for c in word if c in 'aeiouy') / len(word)
        features.append(vowel_ratio)
        
        return features
    
    def train_model(self, training_data: List[Tuple[str, int]]):
        """
        Обучает модель на данных
        
        Args:
            training_data: список кортежей (слово, сложность)
        """
        # Здесь можно добавить TensorFlow/Keras модель
        # Пример структуры:
        # 
        # import tensorflow as tf
        # from tensorflow.keras.models import Sequential
        # from tensorflow.keras.layers import Dense
        # 
        # model = Sequential([
        #     Dense(10, activation='relu', input_shape=(5,)),
        #     Dense(8, activation='relu'),
        #     Dense(1, activation='sigmoid')
        # ])
        # 
        # model.compile(optimizer='adam', loss='mse')
        # 
        # X = [self.prepare_features(word) for word, _ in training_data]
        # y = [difficulty/10.0 for _, difficulty in training_data]
        # 
        # model.fit(X, y, epochs=100, batch_size=32)
        # self.model = model
        # self.is_trained = True
        
        print("Для обучения нейронной сети нужно установить TensorFlow:")
        print("pip install tensorflow")
        print("И подготовить датасет слов с их сложностью")
    
    def predict_difficulty(self, word: str) -> int:
        """Предсказывает сложность слова"""
        if not self.is_trained:
            # Возвращаем результат эвристического анализатора
            return word_analyzer.analyze_word(word)['difficulty']
        
        # features = self.prepare_features(word)
        # prediction = self.model.predict([features])[0][0]
        # return int(prediction * 10)
        
        return word_analyzer.analyze_word(word)['difficulty']

# Экземпляр нейронного анализатора
neural_analyzer = NeuralWordAnalyzer() 