"""
Репозитории для работы с базой данных
Обновлено для новой схемы БД
"""

from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_
from models import User, Question, Lesson, DictionaryWord, Result, ChatMessage, UserError, Session as DBSession
import json
from datetime import datetime, timedelta


class BaseRepository:
    """Базовый репозиторий"""
    def __init__(self):
        pass
    
    def get_session(self):
        return DBSession()


class UserRepository(BaseRepository):
    """Репозиторий для работы с пользователями"""
    
    def get_by_telegram_id(self, telegram_id: int) -> Optional[User]:
        """Получение пользователя по telegram_id"""
        session = self.get_session()
        try:
            return session.query(User).filter(User.telegram_id == telegram_id).first()
        finally:
            session.close()
    
    def create(self, telegram_id: int, username: str = None, level: str = 'A1') -> User:
        """Создание нового пользователя"""
        session = self.get_session()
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
            session.refresh(user)
            return user
        finally:
            session.close()
    
    def get_or_create(self, telegram_id: int, username: str = None) -> User:
        """Получить или создать пользователя"""
        user = self.get_by_telegram_id(telegram_id)
        if not user:
            user = self.create(telegram_id, username)
        return user
    
    def update_level(self, telegram_id: int, level: str) -> bool:
        """Обновление уровня пользователя (A1, A2, B1, B2, C1)"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.telegram_id == telegram_id).first()
            if user:
                user.level = level
                session.commit()
                return True
            return False
        finally:
            session.close()
    
    def update_xp(self, telegram_id: int, xp_earned: int) -> bool:
        """Добавить XP пользователю и обновить streak"""
        session = self.get_session()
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
                return True
            return False
        finally:
            session.close()
    
    def get_test_state(self, telegram_id: int) -> Dict[str, Any]:
        """Получение состояния теста пользователя"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.telegram_id == telegram_id).first()
            if user and user.test_state:
                return json.loads(user.test_state)
            return {}
        finally:
            session.close()
    
    def update_test_state(self, telegram_id: int, state: Dict[str, Any]) -> bool:
        """Обновление состояния теста пользователя"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.telegram_id == telegram_id).first()
            if user:
                user.test_state = json.dumps(state)
                session.commit()
                return True
            return False
        finally:
            session.close()
    
    def get_lessons_passed(self, telegram_id: int) -> List[int]:
        """Получение списка пройденных уроков из results и legacy-поля."""
        session = self.get_session()
        try:
            completed = {
                row[0] for row in session.query(Result.lesson_id).filter(
                    Result.telegram_id == telegram_id
                ).distinct().all()
            }
            user = session.query(User).filter(User.telegram_id == telegram_id).first()
            if user and user.lessons_passed:
                try:
                    completed.update(json.loads(user.lessons_passed))
                except (json.JSONDecodeError, TypeError):
                    pass
            return sorted(completed)
        finally:
            session.close()
    
    def add_lesson_passed(self, telegram_id: int, lesson_id: int) -> bool:
        """Добавление урока в список пройденных (deprecated)"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.telegram_id == telegram_id).first()
            if user:
                lessons = json.loads(user.lessons_passed) if user.lessons_passed else []
                if lesson_id not in lessons:
                    lessons.append(lesson_id)
                    user.lessons_passed = json.dumps(lessons)
                    session.commit()
                return True
            return False
        finally:
            session.close()
    
    def get_stats(self, telegram_id: int) -> Dict[str, Any]:
        """Получение полной статистики пользователя"""
        session = self.get_session()
        try:
            user = session.query(User).filter(User.telegram_id == telegram_id).first()
            if not user:
                return {}
            
            return {
                'telegram_id': user.telegram_id,
                'username': user.username,
                'level': user.level,
                'total_xp': user.total_xp,
                'streak_days': user.streak_days,
                'last_activity': user.last_activity.isoformat() if user.last_activity else None,
                'created_at': user.created_at.isoformat() if user.created_at else None
            }
        finally:
            session.close()


class ResultRepository(BaseRepository):
    """Репозиторий для работы с результатами (прогресс пользователей)"""
    
    def add(self, telegram_id: int, lesson_id: int, score: int, 
            time_spent: int = 0, notes: str = None) -> Result:
        """Добавление результата прохождения урока и обновление прогресса."""
        session = self.get_session()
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
            user = session.query(User).filter(User.telegram_id == telegram_id).first()
            if user:
                user.total_xp = (user.total_xp or 0) + max(5, min(100, int(score or 0)))
                now = datetime.now()
                if user.last_activity:
                    days_diff = (now.date() - user.last_activity.date()).days
                    if days_diff == 1:
                        user.streak_days = (user.streak_days or 0) + 1
                    elif days_diff > 1:
                        user.streak_days = 1
                else:
                    user.streak_days = 1
                user.last_activity = now

                lessons = json.loads(user.lessons_passed) if user.lessons_passed else []
                if lesson_id not in lessons:
                    lessons.append(lesson_id)
                    user.lessons_passed = json.dumps(lessons)
            session.commit()
            session.refresh(result)
            return result
        finally:
            session.close()

    def record_lesson_completion(
        self,
        telegram_id: int,
        lesson_id: int,
        correct: int,
        total: int,
        time_spent: int = 0,
        notes: str = None,
    ) -> Result:
        score_percent = int(correct / max(total, 1) * 100)
        return self.add(
            telegram_id=telegram_id,
            lesson_id=lesson_id,
            score=score_percent,
            time_spent=time_spent,
            notes=notes,
        )
    
    def get_by_user(self, telegram_id: int) -> List[Result]:
        """Получение всех результатов пользователя"""
        session = self.get_session()
        try:
            return session.query(Result).filter(
                Result.telegram_id == telegram_id
            ).order_by(Result.completed_at.desc()).all()
        finally:
            session.close()
    
    def get_by_lesson(self, lesson_id: int) -> List[Result]:
        """Получение всех результатов по уроку"""
        session = self.get_session()
        try:
            return session.query(Result).filter(
                Result.lesson_id == lesson_id
            ).order_by(Result.completed_at.desc()).all()
        finally:
            session.close()
    
    def get_user_completed_lessons(self, telegram_id: int) -> List[int]:
        """Получение ID пройденных уроков"""
        session = self.get_session()
        try:
            results = session.query(Result.lesson_id).filter(
                Result.telegram_id == telegram_id
            ).distinct().all()
            return [r[0] for r in results]
        finally:
            session.close()
    
    def get_weekly_stats(self, telegram_id: int) -> Dict[str, Any]:
        """Получение статистики за неделю"""
        session = self.get_session()
        try:
            week_ago = datetime.now() - timedelta(days=7)
            results = session.query(Result).filter(
                Result.telegram_id == telegram_id,
                Result.completed_at >= week_ago
            ).all()
            
            # Группируем по дням
            daily = {}
            for r in results:
                date_str = r.completed_at.strftime('%Y-%m-%d')
                if date_str not in daily:
                    daily[date_str] = {'lessons': 0, 'xp': 0, 'time': 0}
                daily[date_str]['lessons'] += 1
                daily[date_str]['xp'] += r.score * 10
                daily[date_str]['time'] += r.time_spent
            
            return {
                'total_lessons': len(results),
                'total_xp': sum(r.score * 10 for r in results),
                'total_time': sum(r.time_spent for r in results),
                'daily': daily
            }
        finally:
            session.close()


class QuestionRepository(BaseRepository):
    """Репозиторий для работы с вопросами"""
    
    def get_all(self) -> List[Question]:
        """Получение всех вопросов"""
        session = self.get_session()
        try:
            return session.query(Question).order_by(Question.level, Question.id).all()
        finally:
            session.close()
    
    def get_by_level(self, level: str) -> List[Question]:
        """Получение вопросов по уровню (A1, A2, B1, B2, C1)"""
        session = self.get_session()
        try:
            return session.query(Question).filter(Question.level == level).all()
        finally:
            session.close()

    def get_by_id(self, question_id: int) -> Optional[Question]:
        """Получение вопроса по ID"""
        session = self.get_session()
        try:
            return session.query(Question).filter(Question.id == question_id).first()
        finally:
            session.close()
    
    def get_by_lesson_id(self, lesson_id: int) -> List[Question]:
        """Получение вопросов по ID урока"""
        session = self.get_session()
        try:
            return session.query(Question).filter(Question.lesson_id == lesson_id).all()
        finally:
            session.close()
    
    def get_by_word_id(self, word_id: int) -> List[Question]:
        """Получение вопросов по ID слова (персональные вопросы)"""
        session = self.get_session()
        try:
            return session.query(Question).filter(Question.word_id == word_id).all()
        finally:
            session.close()
    
    def create(self, text: str, options: List[str], correct_answer: str, level: str,
               lesson_id: int = None, word_id: int = None, weight: int = 1,
               exercise_type: str = "choose") -> Question:
        """Создание нового вопроса"""
        session = self.get_session()
        try:
            question = Question(
                text=text,
                options=json.dumps(options, ensure_ascii=False),
                correct_answer=correct_answer,
                level=level,
                lesson_id=lesson_id,
                word_id=word_id,
                weight=weight,
                exercise_type=exercise_type or "choose",
            )
            session.add(question)
            session.commit()
            session.refresh(question)
            return question
        finally:
            session.close()


class LessonRepository(BaseRepository):
    """Репозиторий для работы с уроками"""
    
    def get_all(self, telegram_id: int = None) -> List[Lesson]:
        """Получение всех уроков"""
        session = self.get_session()
        try:
            query = session.query(Lesson)
            if telegram_id is not None:
                query = query.filter(
                    or_(
                        Lesson.created_for_telegram_id.is_(None),
                        Lesson.created_for_telegram_id == telegram_id,
                    )
                )
            return query.order_by(Lesson.level, Lesson.lesson_order).all()
        finally:
            session.close()
    
    def get_by_level(self, level: str, telegram_id: int = None) -> List[Lesson]:
        """Получение уроков по уровню (A1, A2, B1, B2, C1)"""
        session = self.get_session()
        try:
            query = session.query(Lesson).filter(Lesson.level == level)
            if telegram_id is not None:
                query = query.filter(
                    or_(
                        Lesson.created_for_telegram_id.is_(None),
                        Lesson.created_for_telegram_id == telegram_id,
                    )
                )
            return query.order_by(Lesson.lesson_order).all()
        finally:
            session.close()
    
    def get_by_id(self, lesson_id: int, telegram_id: int = None) -> Optional[Lesson]:
        """Получение урока по ID"""
        session = self.get_session()
        try:
            query = session.query(Lesson).filter(Lesson.id == lesson_id)
            if telegram_id is not None:
                query = query.filter(
                    or_(
                        Lesson.created_for_telegram_id.is_(None),
                        Lesson.created_for_telegram_id == telegram_id,
                    )
                )
            return query.first()
        finally:
            session.close()
    
    def create(self, name: str, content: str, level: str, order: int = None, created_for_telegram_id: int = None) -> Lesson:
        """Создание нового урока"""
        session = self.get_session()
        try:
            # Автоматически определяем order если не указан
            if order is None:
                max_order_query = session.query(Lesson).filter(Lesson.level == level)
                if created_for_telegram_id is not None:
                    max_order_query = max_order_query.filter(Lesson.created_for_telegram_id == created_for_telegram_id)
                max_order = max_order_query.count()
                order = max_order + 1
            
            lesson = Lesson(
                name=name,
                content=content,
                level=level,
                lesson_order=order,
                created_for_telegram_id=created_for_telegram_id,
            )
            session.add(lesson)
            session.commit()
            session.refresh(lesson)
            return lesson
        finally:
            session.close()
    
    def update(self, lesson_id: int, name: str = None, content: str = None, 
               level: str = None, order: int = None) -> bool:
        """Обновление урока"""
        session = self.get_session()
        try:
            lesson = session.query(Lesson).filter(Lesson.id == lesson_id).first()
            if lesson:
                if name: lesson.name = name
                if content: lesson.content = content
                if level: lesson.level = level
                if order: lesson.lesson_order = order
                session.commit()
                return True
            return False
        finally:
            session.close()
    
    def delete(self, lesson_id: int) -> bool:
        """Удаление урока"""
        session = self.get_session()
        try:
            lesson = session.query(Lesson).filter(Lesson.id == lesson_id).first()
            if lesson:
                session.delete(lesson)
                session.commit()
                return True
            return False
        finally:
            session.close()
    
    def get_max_order_by_level(self, level: str, telegram_id: int = None) -> int:
        """Получение максимального порядка урока для уровня"""
        session = self.get_session()
        try:
            query = session.query(Lesson).filter(Lesson.level == level)
            if telegram_id is not None:
                query = query.filter(
                    or_(
                        Lesson.created_for_telegram_id.is_(None),
                        Lesson.created_for_telegram_id == telegram_id,
                    )
                )
            return query.count()
        finally:
            session.close()
    
    def get_all_count(self, telegram_id: int = None) -> int:
        """Получение общего количества уроков"""
        session = self.get_session()
        try:
            query = session.query(Lesson)
            if telegram_id is not None:
                query = query.filter(
                    or_(
                        Lesson.created_for_telegram_id.is_(None),
                        Lesson.created_for_telegram_id == telegram_id,
                    )
                )
            return query.count()
        finally:
            session.close()
    
    def get_count_by_level(self, level: str, telegram_id: int = None) -> int:
        """Получение количества уроков по уровню"""
        session = self.get_session()
        try:
            query = session.query(Lesson).filter(Lesson.level == level)
            if telegram_id is not None:
                query = query.filter(
                    or_(
                        Lesson.created_for_telegram_id.is_(None),
                        Lesson.created_for_telegram_id == telegram_id,
                    )
                )
            return query.count()
        finally:
            session.close()


class UserErrorRepository(BaseRepository):
    """Репозиторий ошибок пользователя для персонализации."""

    def add_error(self, telegram_id: int, topic: str, source: str, details: str = None) -> UserError:
        session = self.get_session()
        try:
            entry = UserError(
                telegram_id=telegram_id,
                topic=(topic or "unknown").strip().lower(),
                source=(source or "unknown").strip().lower(),
                details=(details or "")[:1000],
            )
            session.add(entry)
            session.commit()
            session.refresh(entry)
            return entry
        finally:
            session.close()

    def get_topic_counters(self, telegram_id: int, only_unresolved: bool = True) -> Dict[str, int]:
        session = self.get_session()
        try:
            query = session.query(UserError).filter(UserError.telegram_id == telegram_id)
            if only_unresolved:
                query = query.filter(UserError.resolved == False)
            rows = query.all()
            counters: Dict[str, int] = {}
            for row in rows:
                counters[row.topic] = counters.get(row.topic, 0) + 1
            return counters
        finally:
            session.close()

    def top_topic_for_threshold(self, telegram_id: int, threshold: int = 5) -> Optional[tuple[str, int]]:
        counters = self.get_topic_counters(telegram_id, only_unresolved=True)
        if not counters:
            return None
        topic, count = max(counters.items(), key=lambda item: item[1])
        if count < threshold:
            return None
        return topic, count

    def get_topic_samples(self, telegram_id: int, topic: str, limit: int = 8) -> List[str]:
        session = self.get_session()
        try:
            rows = session.query(UserError).filter(
                UserError.telegram_id == telegram_id,
                UserError.topic == topic,
                UserError.resolved == False,
            ).order_by(UserError.created_at.desc()).limit(limit).all()
            return [r.details for r in rows if r.details]
        finally:
            session.close()

    def mark_topic_resolved(self, telegram_id: int, topic: str, lesson_id: int = None) -> int:
        session = self.get_session()
        try:
            rows = session.query(UserError).filter(
                UserError.telegram_id == telegram_id,
                UserError.topic == topic,
                UserError.resolved == False,
            ).all()
            for row in rows:
                row.resolved = True
                row.triggered_lesson_id = lesson_id
            session.commit()
            return len(rows)
        finally:
            session.close()


class DictionaryRepository(BaseRepository):
    """Репозиторий для работы с персональными словарями"""
    
    def add_word(self, telegram_id: int, word: str, translation: str = None, 
                 definition: str = None, difficulty_score: float = 1.0, 
                 frequency_score: float = 1.0, source_file: str = None) -> DictionaryWord:
        """Добавление слова в словарь пользователя"""
        session = self.get_session()
        try:
            # Проверяем, нет ли уже такого слова у пользователя
            existing = session.query(DictionaryWord).filter(
                or_(
                    DictionaryWord.telegram_id == telegram_id,
                    DictionaryWord.user_id == telegram_id  # Для совместимости
                ),
                DictionaryWord.word.ilike(word)
            ).first()
            
            if existing:
                bad_translation = (
                    not existing.translation
                    or existing.translation.strip() == ""
                    or existing.translation.strip().lower() == "перевод уточните в словаре"
                )
                if translation and bad_translation:
                    existing.translation = translation
                if definition and (not existing.definition or "Mini App" in existing.definition):
                    existing.definition = definition
                if difficulty_score:
                    existing.difficulty_score = max(existing.difficulty_score or 1.0, difficulty_score)
                if frequency_score:
                    existing.frequency_score = max(existing.frequency_score or 1.0, frequency_score)
                if source_file and not existing.source_file:
                    existing.source_file = source_file
                session.commit()
                session.refresh(existing)
                return existing
            
            dictionary_word = DictionaryWord(
                telegram_id=telegram_id,
                user_id=telegram_id,  # Для совместимости со старым кодом
                word=word.lower(),
                translation=translation,
                definition=definition,
                difficulty_score=difficulty_score,
                frequency_score=frequency_score,
                added_date=datetime.now(),
                source_file=source_file
            )
            session.add(dictionary_word)
            session.commit()
            session.refresh(dictionary_word)
            return dictionary_word
        finally:
            session.close()
    
    def get_user_words(self, telegram_id: int, limit: int = None) -> List[DictionaryWord]:
        """Получение слов пользователя"""
        session = self.get_session()
        try:
            query = session.query(DictionaryWord).filter(
                or_(
                    DictionaryWord.telegram_id == telegram_id,
                    DictionaryWord.user_id == telegram_id
                )
            )
            query = query.order_by(DictionaryWord.difficulty_score.desc())
            if limit:
                query = query.limit(limit)
            return query.all()
        finally:
            session.close()
    
    def get_words_by_difficulty(self, telegram_id: int, min_difficulty: float, 
                                max_difficulty: float) -> List[DictionaryWord]:
        """Получение слов по уровню сложности"""
        session = self.get_session()
        try:
            return session.query(DictionaryWord).filter(
                or_(
                    DictionaryWord.telegram_id == telegram_id,
                    DictionaryWord.user_id == telegram_id
                ),
                DictionaryWord.difficulty_score >= min_difficulty,
                DictionaryWord.difficulty_score <= max_difficulty
            ).order_by(DictionaryWord.difficulty_score.desc()).all()
        finally:
            session.close()
    
    def mark_as_learned(self, telegram_id: int, word_id: int) -> bool:
        """Отметить слово как изученное"""
        session = self.get_session()
        try:
            word = session.query(DictionaryWord).filter(
                DictionaryWord.id == word_id,
                or_(
                    DictionaryWord.telegram_id == telegram_id,
                    DictionaryWord.user_id == telegram_id
                )
            ).first()
            if word:
                word.learned = True
                session.commit()
                return True
            return False
        finally:
            session.close()
    
    def link_to_question(self, word_id: int, question_id: int) -> bool:
        """Связать слово с вопросом"""
        session = self.get_session()
        try:
            word = session.query(DictionaryWord).filter(DictionaryWord.id == word_id).first()
            if word:
                word.question_id = question_id
                session.commit()
                return True
            return False
        finally:
            session.close()
    
    def get_stats(self, telegram_id: int) -> Dict[str, int]:
        """Получение статистики словаря пользователя"""
        session = self.get_session()
        try:
            total = session.query(DictionaryWord).filter(
                or_(
                    DictionaryWord.telegram_id == telegram_id,
                    DictionaryWord.user_id == telegram_id
                )
            ).count()
            
            learned = session.query(DictionaryWord).filter(
                or_(
                    DictionaryWord.telegram_id == telegram_id,
                    DictionaryWord.user_id == telegram_id
                ),
                DictionaryWord.learned == True
            ).count()
            
            return {
                'total': total,
                'learned': learned,
                'to_learn': total - learned
            }
        finally:
            session.close()


class ChatRepository(BaseRepository):
    """Репозиторий для работы с чатом"""
    
    def add_message(self, telegram_id: int, username: str, message: str) -> ChatMessage:
        """Добавление сообщения"""
        session = self.get_session()
        try:
            msg = ChatMessage(
                telegram_id=telegram_id,
                username=username,
                message=message,
                created_at=datetime.now()
            )
            session.add(msg)
            session.commit()
            session.refresh(msg)
            return msg
        finally:
            session.close()
    
    def get_messages(self, limit: int = 50) -> List[ChatMessage]:
        """Получение последних сообщений"""
        session = self.get_session()
        try:
            return session.query(ChatMessage).order_by(
                ChatMessage.created_at.desc()
            ).limit(limit).all()
        finally:
            session.close()
    
    def get_user_messages(self, telegram_id: int, limit: int = 50) -> List[ChatMessage]:
        """Получение сообщений пользователя"""
        session = self.get_session()
        try:
            return session.query(ChatMessage).filter(
                ChatMessage.telegram_id == telegram_id
            ).order_by(ChatMessage.created_at.desc()).limit(limit).all()
        finally:
            session.close()


# Синглтоны репозиториев
user_repo = UserRepository()
result_repo = ResultRepository()
question_repo = QuestionRepository()
lesson_repo = LessonRepository()
dictionary_repo = DictionaryRepository()
chat_repo = ChatRepository()
user_error_repo = UserErrorRepository()
