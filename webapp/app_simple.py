"""
Веб-приложение BeeTeacher
Работает на одной БД с Telegram ботом
БЕЗ SocketIO (стабильно на Windows)
"""

import sqlite3
import json
import os
import sys
import re
from datetime import datetime, timedelta

# Путь к базе данных — ТОТ ЖЕ файл, что использует бот
_current_dir = os.path.dirname(os.path.abspath(__file__))
_parent_dir = os.path.dirname(_current_dir)
if _parent_dir not in sys.path:
    sys.path.insert(0, _parent_dir)
_deps_dir = os.path.join(_parent_dir, ".deps")
if os.path.isdir(_deps_dir) and _deps_dir not in sys.path:
    sys.path.insert(0, _deps_dir)

from flask import Flask, render_template, request, jsonify, session  # noqa: E402
from ai_client import ask_ai, ai_client  # noqa: E402
from config import FLASK_SECRET_KEY  # noqa: E402
from learning_utils import build_recommendations, sanitize_chat_message  # noqa: E402
import lesson_generator as lesson_generator_module  # noqa: E402

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY
_db_from_env = os.environ.get("DB_PATH", "").strip()
if not _db_from_env or _db_from_env in {"/absolute/path/to/bot_database.db", "/bot_database.db"}:
    DB_PATH = os.path.join(_parent_dir, "bot_database.db")
else:
    DB_PATH = _db_from_env if os.path.isabs(_db_from_env) else os.path.join(_parent_dir, _db_from_env)
print(f"📂 WebApp БД: {DB_PATH}")


def webapp_debug_enabled() -> bool:
    """Локальная отладка: форма ввода Telegram ID на главной странице."""
    return os.environ.get("WEBAPP_DEBUG", "").strip().lower() in ("1", "true", "yes", "on")


@app.after_request
def _mini_app_headers(response):
    """Telegram Mini App открывает сайт во встроенном WebView: убираем типичные блокировки."""
    response.headers.pop("X-Frame-Options", None)
    # fetch() с тем же origin, что и страница — CORS не нужен; на всякий случай для отладки вне TG:
    if request.path.startswith("/api/"):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response


@app.route("/health")
def health():
    """Лёгкий endpoint для проверки туннеля (без тяжёлого шаблона)."""
    return "ok\n", 200, {"Content-Type": "text/plain; charset=utf-8"}


def get_db():
    """Получение соединения с общей БД"""
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_webapp_schema():
    """Мини-migration для колонок, которые нужны Mini App."""
    conn = sqlite3.connect(DB_PATH, timeout=30)
    try:
        cursor = conn.cursor()
        existing = {
            row[1] for row in cursor.execute("PRAGMA table_info(questions)").fetchall()
        }
        if existing and "exercise_type" not in existing:
            cursor.execute("ALTER TABLE questions ADD COLUMN exercise_type VARCHAR(40) DEFAULT 'choose'")
            conn.commit()
    finally:
        conn.close()


def build_lesson_audio_text(content):
    """Текст без разметки для браузерного TTS."""
    raw = str(content or "")
    audio_match = re.search(
        r"🔊\s*\*\*АУДИО-ПРАКТИКА\*\*(.*?)(?:\n\s*🎮|\n\s*Задание:|$)",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    text = audio_match.group(1) if audio_match else raw
    text = re.sub(r"[*_`#>•🎯🎮📚🔊🌟🔢📅🛍🌤📋👔🎭]", " ", text)
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"\s+", " ", text.replace("\n", ". ")).strip()
    return text


ensure_webapp_schema()


# ==================== СТРАНИЦЫ ====================

@app.route('/')
def index():
    return render_template('index.html', webapp_debug=webapp_debug_enabled())


# ==================== АВТОРИЗАЦИЯ ====================

@app.route('/api/auth/telegram', methods=['POST'])
def auth_telegram():
    """Авторизация — ищем пользователя в общей БД бота"""
    data = request.json or {}
    telegram_id = data.get('telegram_id')
    username = data.get('username', '')

    if not telegram_id:
        return jsonify({'success': False, 'error': 'telegram_id не указан'})

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM users WHERE telegram_id = ?', (telegram_id,))
    user = cursor.fetchone()

    if not user:
        cursor.execute('''
            INSERT INTO users (telegram_id, username, level, total_xp, streak_days, lessons_passed, test_state)
            VALUES (?, ?, 'A1', 0, 0, '[]', '{}')
        ''', (telegram_id, username or f'User_{telegram_id}'))
        conn.commit()
        cursor.execute('SELECT * FROM users WHERE telegram_id = ?', (telegram_id,))
        user = cursor.fetchone()

    conn.close()

    session['user_id'] = telegram_id
    session['username'] = user['username'] or username

    return jsonify({
        'success': True,
        'user': _format_user(user)
    })


# ==================== СТАТИСТИКА ====================

@app.route('/api/user/stats')
def get_user_stats():
    """Статистика пользователя — из общей БД с ботом"""
    user_id = request.args.get('telegram_id') or session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'error': 'Не авторизован'})

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM users WHERE telegram_id = ?', (user_id,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return jsonify({'success': False, 'error': 'Пользователь не найден'})

    # Статистика из таблицы results (бот записывает сюда)
    cursor.execute('''
        SELECT COUNT(*) as total, COALESCE(SUM(score), 0) as total_score, 
               COALESCE(SUM(time_spent), 0) as total_time
        FROM results WHERE telegram_id = ?
    ''', (user_id,))
    stats = cursor.fetchone()

    # Количество слов в словаре
    cursor.execute('SELECT COUNT(*) as cnt FROM dictionary_words WHERE telegram_id = ?', (user_id,))
    dict_count = cursor.fetchone()['cnt']

    conn.close()

    return jsonify({
        'success': True,
        'user': _format_user(user),
        'total_stats': {
            'lessons': stats['total'] or 0,
            'score': stats['total_score'] or 0,
            'time': stats['total_time'] or 0,
            'words': dict_count
        }
    })


# ==================== УРОКИ ====================

@app.route('/api/lessons')
def get_lessons():
    """Список уроков — те же, что показывает бот"""
    raw_uid = request.args.get('telegram_id') or session.get('user_id')
    try:
        user_id = int(raw_uid) if raw_uid is not None and str(raw_uid).strip() != '' else None
    except (TypeError, ValueError):
        user_id = None

    conn = get_db()
    cursor = conn.cursor()

    if user_id is None:
        cursor.execute(
            '''
            SELECT id, level, name, content, lesson_order
            FROM lessons
            WHERE created_for_telegram_id IS NULL
            ORDER BY level, lesson_order
            '''
        )
    else:
        cursor.execute(
            '''
            SELECT id, level, name, content, lesson_order
            FROM lessons
            WHERE created_for_telegram_id IS NULL OR created_for_telegram_id = ?
            ORDER BY level, lesson_order
            ''',
            (user_id,),
        )
    lessons = cursor.fetchall()
    conn.close()

    levels = {}
    level_names = {
        'A1': 'A1 - Beginner', 'A2': 'A2 - Elementary',
        'B1': 'B1 - Intermediate', 'B2': 'B2 - Upper-Intermediate',
        'C1': 'C1 - Advanced'
    }

    for lesson in lessons:
        lvl = str(lesson['level'])
        if lvl not in levels:
            levels[lvl] = {'name': level_names.get(lvl, f'Level {lvl}'), 'lessons': []}
        levels[lvl]['lessons'].append({
            'id': lesson['id'],
            'name': lesson['name'],
            'content': lesson['content'],
            'order': lesson['lesson_order']
        })

    return jsonify({'success': True, 'levels': levels})


@app.route('/api/lessons/generate', methods=['POST'])
def generate_personal_lesson():
    """Генерация персонального урока по словам пользователя."""
    data = request.json or {}
    telegram_id = data.get("telegram_id") or session.get("user_id")
    if not telegram_id:
        return jsonify({"success": False, "error": "Не авторизован"})
    try:
        telegram_id = int(telegram_id)
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Некорректный telegram_id"})

    generator = lesson_generator_module.lesson_generator
    if not generator:
        generator = lesson_generator_module.initialize_lesson_generator(None)

    lesson_data = generator.create_lesson_for_user(telegram_id)
    if not lesson_data:
        return jsonify(
            {
                "success": False,
                "error": "Не удалось создать урок. Добавьте больше слов через словарь в боте.",
            }
        )

    return jsonify(
        {
            "success": True,
            "lesson": {
                "id": lesson_data["id"],
                "name": lesson_data["name"],
                "level": lesson_data["level"],
                "words_count": len(lesson_data.get("words", [])),
                "questions_count": len(lesson_data.get("questions", [])),
            },
        }
    )


@app.route('/api/lesson/<int:lesson_id>')
def get_lesson(lesson_id):
    """Конкретный урок + вопросы к нему"""
    raw_uid = request.args.get('telegram_id') or session.get('user_id')
    try:
        user_id = int(raw_uid) if raw_uid is not None and str(raw_uid).strip() != '' else None
    except (TypeError, ValueError):
        user_id = None
    conn = get_db()
    cursor = conn.cursor()

    if user_id is None:
        cursor.execute(
            '''
            SELECT * FROM lessons
            WHERE id = ? AND created_for_telegram_id IS NULL
            ''',
            (lesson_id,),
        )
    else:
        cursor.execute(
            '''
            SELECT * FROM lessons
            WHERE id = ? AND (created_for_telegram_id IS NULL OR created_for_telegram_id = ?)
            ''',
            (lesson_id, user_id),
        )
    lesson = cursor.fetchone()
    if not lesson:
        conn.close()
        return jsonify({'success': False, 'error': 'Урок не найден'})

    # Сначала вопросы к уроку, потом по уровню
    cursor.execute('SELECT * FROM questions WHERE lesson_id = ?', (lesson_id,))
    questions = cursor.fetchall()

    if not questions:
        cursor.execute('SELECT * FROM questions WHERE level = ? LIMIT 5', (lesson['level'],))
        questions = cursor.fetchall()

    conn.close()

    return jsonify({
        'success': True,
        'lesson': {
            'id': lesson['id'],
            'level': lesson['level'],
            'name': lesson['name'],
            'content': lesson['content'],
            'audio_text': build_lesson_audio_text(lesson['content']),
        },
        'questions': [{
            'id': q['id'],
            'text': q['text'],
            'options': json.loads(q['options']) if q['options'] else [],
            'correct_answer': q['correct_answer'],
            'exercise_type': q['exercise_type'] or 'choose',
        } for q in questions]
    })


@app.route('/api/lesson/complete', methods=['POST'])
def complete_lesson():
    """Завершение урока — запись в ту же таблицу results, что читает бот"""
    data = request.json or {}
    telegram_id = data.get('telegram_id') or session.get('user_id')
    lesson_id = data.get('lesson_id')
    score = data.get('score', 0)
    time_spent = data.get('time_spent', 0)

    if not telegram_id or not lesson_id:
        return jsonify({'success': False, 'error': 'Не хватает данных'})
    try:
        telegram_id = int(telegram_id)
        lesson_id = int(lesson_id)
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'Некорректные данные'})

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        '''
        SELECT id FROM lessons
        WHERE id = ? AND (created_for_telegram_id IS NULL OR created_for_telegram_id = ?)
        ''',
        (lesson_id, telegram_id),
    )
    if not cursor.fetchone():
        conn.close()
        return jsonify({'success': False, 'error': 'Урок не найден'})

    # Записываем результат (бот увидит его)
    cursor.execute('''
        INSERT INTO results (telegram_id, lesson_id, score, time_spent, completed_at)
        VALUES (?, ?, ?, ?, ?)
    ''', (telegram_id, lesson_id, score, time_spent, datetime.now().isoformat()))

    # Начисляем XP (бот тоже читает total_xp). score приходит как процент.
    xp_earned = max(5, min(100, int(score or 0)))
    cursor.execute(
        'UPDATE users SET total_xp = COALESCE(total_xp, 0) + ? WHERE telegram_id = ?',
        (xp_earned, telegram_id)
    )

    # Обновляем streak
    cursor.execute('SELECT last_activity FROM users WHERE telegram_id = ?', (telegram_id,))
    row = cursor.fetchone()
    now = datetime.now()
    if row and row['last_activity']:
        try:
            last = datetime.fromisoformat(row['last_activity'])
            days_diff = (now.date() - last.date()).days
            if days_diff == 1:
                cursor.execute(
                    'UPDATE users SET streak_days = streak_days + 1, last_activity = ? WHERE telegram_id = ?',
                    (now.isoformat(), telegram_id)
                )
            elif days_diff > 1:
                cursor.execute(
                    'UPDATE users SET streak_days = 1, last_activity = ? WHERE telegram_id = ?',
                    (now.isoformat(), telegram_id)
                )
            else:
                cursor.execute(
                    'UPDATE users SET last_activity = ? WHERE telegram_id = ?',
                    (now.isoformat(), telegram_id)
                )
        except Exception:
            cursor.execute(
                'UPDATE users SET streak_days = 1, last_activity = ? WHERE telegram_id = ?',
                (now.isoformat(), telegram_id)
            )
    else:
        cursor.execute(
            'UPDATE users SET streak_days = 1, last_activity = ? WHERE telegram_id = ?',
            (now.isoformat(), telegram_id)
        )

    # Обновляем lessons_passed (бот читает это поле)
    cursor.execute('SELECT lessons_passed FROM users WHERE telegram_id = ?', (telegram_id,))
    row = cursor.fetchone()
    try:
        passed = json.loads(row['lessons_passed']) if row and row['lessons_passed'] else []
    except (json.JSONDecodeError, TypeError):
        passed = []

    if lesson_id not in passed:
        passed.append(lesson_id)
        cursor.execute(
            'UPDATE users SET lessons_passed = ? WHERE telegram_id = ?',
            (json.dumps(passed), telegram_id)
        )

    conn.commit()
    conn.close()

    return jsonify({'success': True, 'xp_earned': xp_earned})


# ==================== ПРОГРЕСС ====================

@app.route('/api/progress/chart')
def get_progress_chart():
    """Данные для графика — реальные из общей БД"""
    user_id = request.args.get('telegram_id') or session.get('user_id')
    labels = [(datetime.now() - timedelta(days=i)).strftime('%d.%m') for i in range(6, -1, -1)]

    if not user_id:
        return jsonify({
            'success': True,
            'data': {'labels': labels, 'xp': [0]*7, 'lessons': [0]*7, 'accuracy': [0]*7}
        })

    conn = get_db()
    cursor = conn.cursor()

    xp_data = []
    lessons_data = []
    accuracy_data = []

    for i in range(6, -1, -1):
        date = (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
        cursor.execute('''
            SELECT COUNT(*) as cnt, COALESCE(SUM(score), 0) as total_score
            FROM results WHERE telegram_id = ? AND date(completed_at) = ?
        ''', (user_id, date))
        result = cursor.fetchone()
        lessons_data.append(result['cnt'] or 0)
        xp_data.append(result['total_score'] or 0)
        accuracy_data.append(round((result['total_score'] or 0) / max(result['cnt'] or 0, 1)))

    conn.close()

    return jsonify({
        'success': True,
        'data': {
            'labels': labels,
            'xp': xp_data,
            'lessons': lessons_data,
            'accuracy': accuracy_data
        }
    })


# ==================== РЕКОМЕНДАЦИИ ====================

@app.route('/api/recommendations')
def get_recommendations():
    """Рекомендации на основе реальных данных"""
    user_id = request.args.get('telegram_id') or session.get('user_id')

    tips = build_recommendations("A1", 0, 0)

    if user_id:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute('SELECT level FROM users WHERE telegram_id = ?', (user_id,))
        user = cursor.fetchone()

        cursor.execute('SELECT COUNT(DISTINCT lesson_id) as cnt FROM results WHERE telegram_id = ?', (user_id,))
        result = cursor.fetchone()
        lessons_done = result['cnt'] if result else 0

        cursor.execute('SELECT COUNT(*) as cnt FROM dictionary_words WHERE telegram_id = ?', (user_id,))
        words_count = cursor.fetchone()['cnt']

        cursor.execute('''
            SELECT topic, COUNT(*) as cnt
            FROM user_errors
            WHERE telegram_id = ? AND resolved = 0
            GROUP BY topic
            ORDER BY cnt DESC
            LIMIT 3
        ''', (user_id,))
        weak_rows = cursor.fetchall()
        weak_notes = [f"{row['topic']} ({row['cnt']})" for row in weak_rows]

        conn.close()

        tips = build_recommendations(user['level'] if user else "A1", lessons_done, words_count, weak_notes=weak_notes)
        ai_tip = None
        if ai_client.is_enabled() and ai_client.is_available():
            ai_tip = ask_ai(
                "Ты наставник по английскому. Дай одну короткую персональную рекомендацию на русском, до 180 символов.",
                f"Уровень: {user['level'] if user else 'A1'}, уроков пройдено: {lessons_done}, слов в словаре: {words_count}",
                0.4,
            )
        if ai_tip:
            tips = [ai_tip] + tips

    return jsonify({
        'success': True,
        'recommendations': {'tips': tips}
    })


# ==================== СЛОВАРЬ ====================

@app.route('/api/dictionary')
def get_dictionary():
    """Словарь пользователя — те же слова, что в боте"""
    user_id = request.args.get('telegram_id') or session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'error': 'Не авторизован'})

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT word, translation, difficulty_score, learned, added_date 
        FROM dictionary_words 
        WHERE telegram_id = ? OR user_id = ?
        ORDER BY learned ASC, difficulty_score DESC, added_date DESC 
        LIMIT 50
    ''', (user_id, user_id))
    words = cursor.fetchall()
    conn.close()

    return jsonify({
        'success': True,
        'words': [{
            'word': w['word'],
            'translation': w['translation'],
            'difficulty': w['difficulty_score'],
            'learned': bool(w['learned'])
        } for w in words]
    })


# ==================== ЧАТ (упрощённый, без WebSocket) ====================

@app.route('/api/chat/messages')
def get_chat_messages():
    """Последние сообщения чата"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT telegram_id, username, message, created_at 
        FROM chat_messages ORDER BY created_at DESC LIMIT 50
    ''')
    messages = cursor.fetchall()
    conn.close()

    return jsonify({
        'success': True,
        'messages': [{
            'username': m['username'],
            'user_id': m['telegram_id'],
            'text': m['message'],
            'timestamp': (m['created_at'] or '')[:16]
        } for m in reversed(messages)]
    })


@app.route('/api/chat/send', methods=['POST'])
def send_chat_message():
    """Отправка сообщения в чат"""
    data = request.json or {}
    telegram_id = data.get('telegram_id') or session.get('user_id')
    ok, text = sanitize_chat_message(data.get('text', ''))
    username = data.get('username') or session.get('username', 'Аноним')

    if not telegram_id or not ok:
        return jsonify({'success': False, 'error': 'Сообщение пустое или не прошло модерацию'})

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO chat_messages (telegram_id, username, message, created_at)
        VALUES (?, ?, ?, ?)
    ''', (telegram_id, username, text, datetime.now().isoformat()))
    conn.commit()
    conn.close()

    return jsonify({'success': True})


# ==================== УТИЛИТЫ ====================

def _format_user(user):
    """Формат пользователя для JSON — уровень всегда строка"""
    level = user['level'] or 'A1'
    # Если в БД числовой уровень — конвертируем
    num_to_str = {'1': 'A1', '2': 'A2', '3': 'B1', '4': 'B2', '5': 'C1'}
    if str(level) in num_to_str:
        level = num_to_str[str(level)]

    return {
        'telegram_id': user['telegram_id'],
        'username': user['username'],
        'level': level,
        'xp': user['total_xp'] or 0,
        'streak': user['streak_days'] or 0
    }


# ==================== ЗАПУСК ====================

def run_webapp_from_cli() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="BeeTeacher WebApp")
    parser.add_argument(
        "--local",
        action="store_true",
        help="Локально: 127.0.0.1, Flask debug, форма ввода Telegram ID в браузере",
    )
    parser.add_argument(
        "--prod",
        action="store_true",
        help="Сеть: 0.0.0.0, как для туннеля Mini App / VPS (без отладочной формы)",
    )
    parser.add_argument("--port", type=int, default=int(os.environ.get("WEBAPP_PORT", "5000")))
    parser.add_argument("--host", type=str, default=None, help="Переопределить хост (редко нужно)")
    args = parser.parse_args()

    if args.local and args.prod:
        print("Укажите только один режим: --local или --prod")
        sys.exit(1)

    if not args.local and not args.prod:
        if sys.stdin.isatty():
            print("Режим запуска WebApp:")
            print("  [1] Локально — http://127.0.0.1 (отладка, ввод Telegram ID)")
            print("  [2] Сеть — 0.0.0.0 (Telegram Mini App, ngrok, VPS)")
            choice = input("Введите 1 или 2 (по умолчанию 1): ").strip()
            if choice == "2":
                args.prod = True
            else:
                args.local = True
        else:
            args.prod = True

    if args.local:
        os.environ["WEBAPP_DEBUG"] = "1"
        host = args.host or "127.0.0.1"
        flask_debug = True
        mode_label = "локальная отладка"
    else:
        os.environ.pop("WEBAPP_DEBUG", None)
        host = args.host or os.environ.get("WEBAPP_HOST", "0.0.0.0")
        flask_debug = False
        mode_label = "сеть / продакшен"

    print("=" * 50)
    print("   BeeTeacher — Web App")
    print("=" * 50)
    print(f"   БД: {DB_PATH}")
    print(f"   Режим: {mode_label}")
    print(f"   Адрес: http://{host if host != '0.0.0.0' else 'localhost'}:{args.port}")
    if args.local:
        print("   В браузере откройте страницу и введите свой Telegram ID.")
    print("   Ctrl+C — остановка")
    print("=" * 50)

    app.run(host=host, port=args.port, debug=flask_debug, use_reloader=False)


if __name__ == '__main__':
    run_webapp_from_cli()
