#!/usr/bin/env python3
"""
Импорт объёмной лексики по уровням CEFR в таблицы lessons/questions бота.

Источник (скачивается автоматически): CEFR-J English Vocabulary Profile
https://github.com/openlanguageprofiles/olp-en-cefrj
Файл: cefrj-vocabulary-profile-1.5.csv — используйте в коммерческих/учебных
проектах с указанием источника (см. README репозитория).

Из каждого пакета из 8 слов формируется один «мини-урок» + до 5 вопросов
(часть речи). Это не замена готовым длинным грамматическим курсам, но даёт
сотни учебных карточек по уровням без OpenAI.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sqlite3
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

CEFRJ_CSV_URL = (
    "https://raw.githubusercontent.com/openlanguageprofiles/olp-en-cefrj/"
    "master/cefrj-vocabulary-profile-1.5.csv"
)

LEVELS = ("A1", "A2", "B1", "B2")
POS_FALLBACK = [
    "noun",
    "verb",
    "adjective",
    "adverb",
    "preposition",
    "determiner",
    "conjunction",
    "pronoun",
    "interjection",
    "numeral",
    "auxiliary",
    "particle",
]

_ROOT = Path(__file__).resolve().parent
_DEFAULT_DB = _ROOT / "bot_database.db"


def _db_path() -> Path:
    raw = os.environ.get("DB_PATH", "").strip()
    if raw and raw not in {"/absolute/path/to/bot_database.db", "/bot_database.db"}:
        p = Path(os.path.expanduser(raw))
        return p if p.is_absolute() else (_ROOT / p).resolve()
    return _DEFAULT_DB


def download_csv(dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"⬇️  Скачивание: {CEFRJ_CSV_URL}")
    with urllib.request.urlopen(CEFRJ_CSV_URL, timeout=120) as resp:
        dest.write_bytes(resp.read())
    print(f"✅ Сохранено: {dest}")


def load_rows(csv_path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    with csv_path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            level = (r.get("CEFR") or "").strip().upper()
            head = (r.get("headword") or "").strip()
            pos = (r.get("pos") or "").strip().lower()
            if not head or level not in LEVELS:
                continue
            rows.append({"headword": head, "pos": pos or "unknown", "CEFR": level})
    return rows


def build_question_for_word(word: str, pos: str) -> dict[str, Any]:
    wrong: list[str] = []
    for p in POS_FALLBACK:
        if p != pos and p not in wrong:
            wrong.append(p)
        if len(wrong) >= 3:
            break
    if pos not in POS_FALLBACK:
        wrong = (wrong + [p for p in POS_FALLBACK if p != pos])[:3]
    opts = [pos] + wrong[:3]
    random.shuffle(opts)
    # уникальные варианты
    seen: list[str] = []
    for o in opts:
        if o not in seen:
            seen.append(o)
    while len(seen) < 4:
        for p in POS_FALLBACK:
            if p not in seen:
                seen.append(p)
            if len(seen) >= 4:
                break
    return {
        "text": f'Часть речи слова «{word}» (грамматический тип)?',
        "options": seen[:4],
        "correct_answer": pos,
        "weight": 1,
    }


def lesson_content(level: str, chunk: list[dict[str, str]], index: int) -> str:
    lines = [
        f"📚 **Лексика {level}** — набор {index}",
        "",
        "Изучите слова и их грамматический тип (часть речи). "
        "Составьте с каждым короткое предложение вслух или письменно.",
        "",
    ]
    for r in chunk:
        w = r["headword"]
        p = r["pos"]
        lines.append(f"• **{w}** — _{p}_")
    lines.append("")
    lines.append("🎯 После списка пройдите тест ниже в приложении.")
    return "\n".join(lines)


def wipe_imported(conn: sqlite3.Connection, prefix: str) -> None:
    cur = conn.cursor()
    cur.execute(
        """
        DELETE FROM questions WHERE lesson_id IN (
            SELECT id FROM lessons
            WHERE name LIKE ? AND created_for_telegram_id IS NULL
        )
        """,
        (prefix + "%",),
    )
    cur.execute(
        """
        DELETE FROM lessons
        WHERE name LIKE ? AND created_for_telegram_id IS NULL
        """,
        (prefix + "%",),
    )
    conn.commit()
    print(f"🧹 Удалены старые импортированные уроки ({prefix}*)")


def next_orders(conn: sqlite3.Connection) -> dict[str, int]:
    cur = conn.cursor()
    out: dict[str, int] = {}
    for lvl in LEVELS:
        cur.execute(
            """
 SELECT COALESCE(MAX(lesson_order), 0) FROM lessons
 WHERE level = ? AND created_for_telegram_id IS NULL
 """,
            (lvl,),
        )
        out[lvl] = int(cur.fetchone()[0] or 0)
    return out


def run_import(
    db: Path,
    csv_path: Path,
    per_level: int,
    chunk_size: int,
    seed: int,
    wipe: bool,
    name_prefix: str,
) -> None:
    random.seed(seed)
    rows = load_rows(csv_path)
    by_level: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_level[r["CEFR"]].append(r)
    for lvl in LEVELS:
        random.shuffle(by_level[lvl])

    conn = sqlite3.connect(db, timeout=60)
    try:
        if wipe:
            wipe_imported(conn, name_prefix)
        orders = next_orders(conn)
        cur = conn.cursor()
        total_lessons = 0
        for lvl in LEVELS:
            bucket = by_level[lvl]
            made = 0
            i = 0
            while i + chunk_size <= len(bucket) and made < per_level:
                chunk = bucket[i : i + chunk_size]
                i += chunk_size
                made += 1
                orders[lvl] += 1
                title = f"{name_prefix} {lvl} — пакет {made}"
                content = lesson_content(lvl, chunk, made)
                cur.execute(
                    """
 INSERT INTO lessons (level, name, content, lesson_order, created_for_telegram_id)
 VALUES (?, ?, ?, ?, NULL)
 """,
                    (lvl, title, content, orders[lvl]),
                )
                lid = cur.lastrowid
                for r in chunk[:5]:
                    q = build_question_for_word(r["headword"], r["pos"])
                    cur.execute(
                        """
 INSERT INTO questions (text, options, correct_answer, weight, level, lesson_id)
 VALUES (?, ?, ?, ?, ?, ?)
 """,
                        (
                            q["text"],
                            json.dumps(q["options"], ensure_ascii=False),
                            q["correct_answer"],
                            q["weight"],
                            lvl,
                            lid,
                        ),
                    )
                total_lessons += 1
        conn.commit()
        print(f"✅ Импортировано уроков: {total_lessons} (в БД {db})")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Импорт CEFR-J лексики как уроков BeeTeacher")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=_ROOT / "data",
        help="Каталог для CSV",
    )
    parser.add_argument(
        "--per-level",
        type=int,
        default=40,
        help="Сколько уроков создать на каждый уровень (по 8 слов в уроке)",
    )
    parser.add_argument("--chunk-size", type=int, default=8)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="Не скачивать: ожидается готовый CSV в data/",
    )
    parser.add_argument(
        "--wipe",
        action="store_true",
        help="Удалить ранее импортированные уроки с тем же префиксом имён",
    )
    parser.add_argument(
        "--prefix",
        default="[CEFR-J]",
        help="Префикс названия урока (для повторного импорта используйте --wipe)",
    )
    args = parser.parse_args()

    db = _db_path()
    if not db.is_file():
        print(f"❌ Нет файла БД: {db}", file=sys.stderr)
        sys.exit(1)

    csv_path = args.data_dir / "cefrj-vocabulary-profile-1.5.csv"
    if not csv_path.is_file() and not args.no_download:
        download_csv(csv_path)
    if not csv_path.is_file():
        print(f"❌ Нет CSV: {csv_path}", file=sys.stderr)
        sys.exit(1)

    run_import(
        db=db,
        csv_path=csv_path,
        per_level=args.per_level,
        chunk_size=args.chunk_size,
        seed=args.seed,
        wipe=args.wipe,
        name_prefix=args.prefix,
    )


if __name__ == "__main__":
    main()
