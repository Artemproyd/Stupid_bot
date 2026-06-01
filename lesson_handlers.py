"""
Обработчики для автоматической генерации уроков
Интеграция с Telegram ботом
"""

from aiogram import types, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import html

import lesson_generator as lesson_generator_module
from config import DATABASE_PATH
from repositories import result_repo, lesson_repo


class LessonGenerationStates(StatesGroup):
    """Состояния для генерации уроков"""
    WAITING_API_KEY = State()
    GENERATING_LESSON = State()


class LessonGenerationHandlers:
    """Обработчики для генерации уроков"""
    
    @staticmethod
    async def generate_lesson_command(message: types.Message):
        """Команда для генерации персонального урока"""
        user_id = message.from_user.id
        
        generator = lesson_generator_module.lesson_generator
        if not generator:
            await message.answer(
                "❌ Генератор уроков не инициализирован.\n"
                "Обратитесь к администратору для настройки ChatGPT API."
            )
            return
        
        # Проверяем, есть ли у пользователя слова для урока
        user_words = generator.get_user_words_for_lesson(user_id)
        
        if not user_words:
            await message.answer(
                "📚 У вас пока нет слов для создания персонального урока!\n\n"
                "💡 Что делать:\n"
                "1. Используйте команду /dictionary для добавления слов\n"
                "2. Загрузите текст или файл через /dictionary\n"
                "3. После добавления слов повторите команду /generate_lesson\n\n"
                "📖 Пока что изучайте базовые уроки через /lessons"
            )
            return
        
        await message.answer(
            f"🎯 **ГЕНЕРАЦИЯ ПЕРСОНАЛЬНОГО УРОКА**\n\n"
            f"📝 Найдено слов для урока: {len(user_words)}\n"
            f"📚 Слова: {', '.join(user_words[:5])}{'...' if len(user_words) > 5 else ''}\n\n"
            f"⏳ Генерирую урок через ChatGPT...\n"
            f"Это может занять 10-30 секунд.",
            parse_mode="Markdown"
        )
        
        # Генерируем урок
        lesson_data = generator.create_lesson_for_user(user_id)
        
        if lesson_data:
            # Урок успешно создан
            keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
                [types.InlineKeyboardButton(
                    text="📖 Изучить урок", 
                    callback_data=f"study_lesson_{lesson_data['id']}"
                )],
                [types.InlineKeyboardButton(
                    text="❓ Пройти тест", 
                    callback_data=f"test_lesson_{lesson_data['id']}"
                )],
                [types.InlineKeyboardButton(
                    text="📚 Все уроки", 
                    callback_data="menu_lessons"
                )]
            ])
            
            await message.answer(
                f"🎉 **УРОК СОЗДАН!**\n\n"
                f"📚 **Название:** {lesson_data['name']}\n"
                f"🎚️ **Уровень:** {lesson_data['level']}\n"
                f"📝 **Слов в уроке:** {len(lesson_data['words'])}\n"
                f"❓ **Вопросов:** {len(lesson_data['questions'])}\n\n"
                f"✨ Урок создан специально для вас на основе ваших слов!",
                reply_markup=keyboard,
                parse_mode="Markdown"
            )
        else:
            await message.answer(
                "❌ **Ошибка при создании урока**\n\n"
                "Возможные причины:\n"
                "• Проблемы с ChatGPT API\n"
                "• Недостаточно слов в словаре\n"
                "• Технические неполадки\n\n"
                "💡 Попробуйте:\n"
                "1. Добавить больше слов в словарь\n"
                "2. Повторить попытку через несколько минут\n"
                "3. Изучить базовые уроки: /lessons",
                parse_mode="Markdown"
            )

    @staticmethod
    async def generate_lesson_callback(callback_query: types.CallbackQuery):
        """Создание персонального урока из inline-меню словаря."""
        user_id = callback_query.from_user.id

        generator = lesson_generator_module.lesson_generator
        if not generator:
            await callback_query.message.answer("❌ Генератор уроков не инициализирован.")
            return

        user_words = generator.get_user_words_for_lesson(user_id)
        if not user_words:
            await callback_query.message.answer(
                "📚 У вас пока нет слов для персонального урока.\n"
                "Загрузите текст через словарь, а затем повторите создание урока."
            )
            return

        await callback_query.message.answer(
            f"🎯 Создаю персональный урок по словам: {', '.join(user_words[:5])}..."
        )
        lesson_data = generator.create_lesson_for_user(user_id)

        if not lesson_data:
            await callback_query.message.answer("❌ Не удалось создать урок. Попробуйте позже.")
            return

        keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="📖 Изучить урок", callback_data=f"study_lesson_{lesson_data['id']}")],
            [types.InlineKeyboardButton(text="❓ Пройти тест", callback_data=f"test_lesson_{lesson_data['id']}")],
            [types.InlineKeyboardButton(text="📚 Все уроки", callback_data="menu_lessons")],
        ])
        await callback_query.message.answer(
            f"🎉 <b>Урок создан!</b>\n\n"
            f"📚 <b>{lesson_data['name']}</b>\n"
            f"🎚️ Уровень: <b>{lesson_data['level']}</b>\n"
            f"📝 Слов: <b>{len(lesson_data['words'])}</b>",
            reply_markup=keyboard,
            parse_mode="HTML",
        )
    
    @staticmethod
    async def study_generated_lesson(callback_query: types.CallbackQuery):
        """Изучение сгенерированного урока"""
        lesson_id = int(callback_query.data.split('_')[-1])
        user_id = callback_query.from_user.id
        lesson = lesson_repo.get_by_id(lesson_id, telegram_id=user_id)
        if not lesson:
            await callback_query.answer("❌ Урок недоступен")
            return
        
        if lesson:
            lesson_name, lesson_content = lesson.name, lesson.content
            result_repo.record_lesson_completion(
                telegram_id=user_id,
                lesson_id=lesson_id,
                correct=1,
                total=1,
                notes=f"generated_lesson_studied:{lesson_name}",
            )
            
            keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
                [types.InlineKeyboardButton(
                    text="❓ Пройти тест", 
                    callback_data=f"test_lesson_{lesson_id}"
                )],
                [types.InlineKeyboardButton(
                    text="🔄 Создать новый урок", 
                    callback_data="generate_new_lesson"
                )],
                [types.InlineKeyboardButton(
                    text="🏠 Главное меню", 
                    callback_data="back_main"
                )]
            ])
            
            await callback_query.message.edit_text(
                f"📚 **{lesson_name}**\n\n{lesson_content}\n\n✅ Урок отмечен как пройденный!",
                reply_markup=keyboard,
                parse_mode="Markdown"
            )
        else:
            await callback_query.answer("❌ Урок не найден")
    
    @staticmethod
    async def test_generated_lesson(callback_query: types.CallbackQuery, state: FSMContext):
        """Тестирование по сгенерированному уроку"""
        lesson_id = int(callback_query.data.split('_')[-1])
        user_id = callback_query.from_user.id
        lesson = lesson_repo.get_by_id(lesson_id, telegram_id=user_id)
        if not lesson:
            await callback_query.answer("❌ Урок недоступен")
            return
        
        # Получаем вопросы для урока
        import sqlite3
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, text, options, correct_answer, weight 
                FROM questions 
                WHERE lesson_id = ?
                ORDER BY id
                LIMIT 10
            """, (lesson_id,))
            questions = cursor.fetchall()
        
        if not questions:
            await callback_query.answer("❌ Вопросы для урока не найдены")
            return
        
        # Сохраняем данные теста в состоянии
        await state.update_data(
            lesson_test_questions=questions,
            lesson_test_current=0,
            lesson_test_score=0,
            lesson_test_lesson_id=lesson_id
        )
        
        # Показываем первый вопрос
        await LessonGenerationHandlers._show_lesson_question(callback_query, state, 0)
    
    @staticmethod
    async def _show_lesson_question(callback_query: types.CallbackQuery, state: FSMContext, question_index: int):
        """Показ вопроса из теста урока"""
        data = await state.get_data()
        questions = data.get('lesson_test_questions', [])
        
        if question_index >= len(questions):
            # Тест завершен
            await LessonGenerationHandlers._finish_lesson_test(callback_query, state)
            return
        
        question = questions[question_index]
        question_id, text, options, correct_answer, weight = question
        
        # Парсим опции
        from handlers_new import safe_parse_options
        options_list = safe_parse_options(options)
        
        safe_question = html.escape(str(text or ""))
        message = f"❓ <b>Вопрос {question_index + 1}/{len(questions)}</b>\n\n{safe_question}"
        
        # Создаем кнопки с вариантами ответов
        keyboard = []
        for i, option in enumerate(options_list):
            safe_option = str(option).strip()
            option_label = html.escape(safe_option)
            keyboard.append([types.InlineKeyboardButton(
                text=f"{chr(65 + i)}. {option_label}",
                callback_data=f"lesson_answer_{question_index}_{i}"
            )])
        
        reply_markup = types.InlineKeyboardMarkup(inline_keyboard=keyboard)
        
        await callback_query.message.edit_text(
            message,
            reply_markup=reply_markup,
            parse_mode="HTML"
        )
    
    @staticmethod
    async def handle_lesson_test_answer(callback_query: types.CallbackQuery, state: FSMContext):
        """Обработка ответа в тесте урока"""
        # Парсим callback_data: lesson_answer_{question_index}_{option_index}
        parts = callback_query.data.split('_')
        question_index = int(parts[2])
        option_index = int(parts[3]) if len(parts) > 3 else -1
        
        data = await state.get_data()
        questions = data.get('lesson_test_questions', [])
        current_score = data.get('lesson_test_score', 0)
        
        if question_index < len(questions):
            question = questions[question_index]
            correct_answer = question[3]  # correct_answer
            weight = question[4]  # weight
            from handlers_new import safe_parse_options
            options_list = safe_parse_options(question[2])
            selected_answer = options_list[option_index] if 0 <= option_index < len(options_list) else ""
            
            # Проверяем ответ
            if selected_answer == correct_answer:
                current_score += weight
                await callback_query.answer("✅ Правильно!", show_alert=True)
            else:
                await callback_query.answer(f"❌ Неправильно. Правильный ответ: {correct_answer}", show_alert=True)
        
        # Обновляем данные и переходим к следующему вопросу
        await state.update_data(lesson_test_score=current_score)
        await LessonGenerationHandlers._show_lesson_question(callback_query, state, question_index + 1)
    
    @staticmethod
    async def _finish_lesson_test(callback_query: types.CallbackQuery, state: FSMContext):
        """Завершение теста урока"""
        data = await state.get_data()
        questions = data.get('lesson_test_questions', [])
        score = data.get('lesson_test_score', 0)
        lesson_id = data.get('lesson_test_lesson_id')
        
        # Рассчитываем процент правильных ответов
        max_score = sum(q[4] for q in questions)  # Сумма всех весов
        percentage = int((score / max_score) * 100) if max_score > 0 else 0
        
        user_id = callback_query.from_user.id
        result_repo.add(
            telegram_id=user_id,
            lesson_id=lesson_id,
            score=percentage,
            notes="generated_lesson_test",
        )
        
        # Формируем сообщение с результатами
        if percentage >= 80:
            result_emoji = "🎉"
            result_text = "Отлично!"
        elif percentage >= 60:
            result_emoji = "👍"
            result_text = "Хорошо!"
        else:
            result_emoji = "💪"
            result_text = "Нужно повторить"
        
        keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(
                text="🔄 Создать новый урок",
                callback_data="generate_new_lesson"
            )],
            [types.InlineKeyboardButton(
                text="📚 Все уроки",
                callback_data="menu_lessons"
            )],
            [types.InlineKeyboardButton(
                text="🏠 Главное меню",
                callback_data="back_main"
            )]
        ])
        
        await callback_query.message.edit_text(
            f"{result_emoji} **ТЕСТ ЗАВЕРШЕН!**\n\n"
            f"📊 **Результат:** {score}/{max_score} ({percentage}%)\n"
            f"🎯 **Оценка:** {result_text}\n\n"
            f"✅ Урок отмечен как пройденный!\n"
            f"Продолжайте изучение английского языка!",
            reply_markup=keyboard,
            parse_mode="Markdown"
        )
        
        # Очищаем данные теста
        await state.clear()
    
    @staticmethod
    async def generate_new_lesson_callback(callback_query: types.CallbackQuery):
        """Callback для создания нового урока"""
        await callback_query.answer()
        await LessonGenerationHandlers.generate_lesson_command(callback_query.message)
    
    @staticmethod
    async def show_lesson_stats(message: types.Message):
        """Показ статистики уроков"""
        user_id = message.from_user.id
        
        import sqlite3
        with sqlite3.connect(DATABASE_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # Получаем информацию о пользователе
            cursor.execute("SELECT level FROM users WHERE telegram_id = ?", (user_id,))
            user_data = cursor.fetchone()
            
            if not user_data:
                await message.answer("❌ Пользователь не найден. Начните с команды /start")
                return
            
            level = user_data["level"] or "A1"
            
            # Получаем статистику уроков
            cursor.execute(
                "SELECT COUNT(*) FROM lessons WHERE level = ? AND (created_for_telegram_id IS NULL OR created_for_telegram_id = ?)",
                (level, user_id),
            )
            available_lessons = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(DISTINCT lesson_id) FROM results WHERE telegram_id = ?", (user_id,))
            passed_count = cursor.fetchone()[0]
            
            cursor.execute(
                "SELECT COUNT(*) FROM lessons WHERE created_for_telegram_id IS NULL OR created_for_telegram_id = ?",
                (user_id,),
            )
            total_lessons = cursor.fetchone()[0]
            
            # Получаем количество слов в словаре
            cursor.execute("SELECT COUNT(*) FROM dictionary_words WHERE telegram_id = ? OR user_id = ?", (user_id, user_id))
            total_words = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM dictionary_words WHERE (telegram_id = ? OR user_id = ?) AND learned = 1", (user_id, user_id))
            learned_words = cursor.fetchone()[0]
        
        level_name = level
        
        message_text = f"""📊 **СТАТИСТИКА ОБУЧЕНИЯ**

👤 **Ваш уровень:** {level_name}
📚 **Пройдено уроков:** {passed_count}/{available_lessons}
📖 **Всего уроков в системе:** {total_lessons}
📝 **Слов в словаре:** {total_words}
✅ **Изучено слов:** {learned_words}

🎯 **Прогресс:**
{'█' * (passed_count * 10 // max(available_lessons, 1))}{'░' * (10 - passed_count * 10 // max(available_lessons, 1))} {passed_count * 100 // max(available_lessons, 1)}%

💡 **Рекомендации:**
• Создайте персональный урок: /generate_lesson
• Добавьте новые слова: /dictionary  
• Повторите пройденный материал: /lessons"""
        
        keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="🎯 Создать урок", callback_data="generate_new_lesson")],
            [types.InlineKeyboardButton(text="📚 Все уроки", callback_data="menu_lessons")],
            [types.InlineKeyboardButton(text="📝 Словарь", callback_data="menu_dictionary")]
        ])
        
        await message.answer(message_text, reply_markup=keyboard, parse_mode="Markdown")


# Функции для регистрации обработчиков
def setup_lesson_generation_handlers(router):
    """Регистрация обработчиков генерации уроков"""
    
    # Команды
    router.message.register(
        LessonGenerationHandlers.generate_lesson_command,
        F.text == "/generate_lesson"
    )
    
    router.message.register(
        LessonGenerationHandlers.show_lesson_stats,
        F.text == "/lesson_stats"
    )
    
    # Callback обработчики
    router.callback_query.register(
        LessonGenerationHandlers.generate_lesson_callback,
        F.data == "generate_lesson"
    )

    router.callback_query.register(
        LessonGenerationHandlers.study_generated_lesson,
        F.data.startswith("study_lesson_")
    )
    
    router.callback_query.register(
        LessonGenerationHandlers.test_generated_lesson,
        F.data.startswith("test_lesson_")
    )
    
    router.callback_query.register(
        LessonGenerationHandlers.handle_lesson_test_answer,
        F.data.startswith("lesson_answer_")
    )
    
    router.callback_query.register(
        LessonGenerationHandlers.generate_new_lesson_callback,
        F.data == "generate_new_lesson"
    )
    
    print("✅ Обработчики генерации уроков зарегистрированы!") 