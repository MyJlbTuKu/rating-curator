import sqlite3
from datetime import date


CRITERIA = ("Работа с группой", "Учебное сопровождение", "Организация мероприятий")


def connect(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS curator (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            cohort TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS evaluation (
            id INTEGER PRIMARY KEY,
            curator_id INTEGER NOT NULL REFERENCES curator(id),
            day TEXT NOT NULL,
            criterion TEXT NOT NULL,
            score INTEGER NOT NULL CHECK(score BETWEEN 1 AND 5),
            note TEXT NOT NULL DEFAULT '',
            UNIQUE(curator_id, day, criterion)
        );
    """)
    return db


def add_curator(db, name, cohort):
    name = " ".join(name.split())
    cohort = " ".join(cohort.upper().split())
    if not name or not cohort:
        raise ValueError("Введите имя куратора и обозначение группы.")
    with db:
        try:
            return db.execute("INSERT INTO curator(name, cohort) VALUES (?, ?)",
                              (name, cohort)).lastrowid
        except sqlite3.IntegrityError as exc:
            raise ValueError("Эта группа уже закреплена за куратором.") from exc


def delete_curator(db, curator_id):
    with db:
        db.execute("DELETE FROM evaluation WHERE curator_id = ?", (curator_id,))
        db.execute("DELETE FROM curator WHERE id = ?", (curator_id,))


def valid_day(value):
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise ValueError("Введите существующую дату в формате ГГГГ-ММ-ДД.")


def add_score(db, curator_id, day, criterion, score, note=""):
    valid_day(day)
    if criterion not in CRITERIA or str(score) not in ("1", "2", "3", "4", "5"):
        raise ValueError("Выберите критерий и балл от 1 до 5.")
    with db:
        try:
            db.execute("""INSERT INTO evaluation(curator_id, day, criterion, score, note)
                          VALUES (?, ?, ?, ?, ?)""",
                       (curator_id, day, criterion, int(score), note.strip()))
        except sqlite3.IntegrityError as exc:
            raise ValueError("Проверьте куратора. За день разрешена одна оценка по каждому критерию.") from exc


def ranking(db, start="", end=""):
    for boundary in (start, end):
        if boundary:
            valid_day(boundary)
    if start and end and start > end:
        raise ValueError("Начало периода должно предшествовать концу или совпадать с ним.")
    rows = db.execute("""
        SELECT c.name, c.cohort, COUNT(e.id), ROUND(AVG(e.score), 2) AS mean
        FROM curator c LEFT JOIN evaluation e ON e.curator_id = c.id
          AND (? = '' OR e.day >= ?) AND (? = '' OR e.day <= ?)
        GROUP BY c.id ORDER BY mean DESC, c.name, c.cohort
    """, (start, start, end, end))
    result = []
    previous, place = None, None
    for index, (name, cohort, count, mean) in enumerate(rows, 1):
        if mean is not None and mean != previous:
            place = index
        result.append((place if count else None, name, cohort, count, mean))
        previous = mean
    return result


def demo(db):
    if db.execute("SELECT COUNT(*) FROM curator").fetchone()[0]:
        raise ValueError("Демопример доступен при пустом справочнике.")
    with db:
        db.executemany("INSERT INTO curator(id, name, cohort) VALUES (?, ?, ?)", [
            (1, "Анна Белова", "ИС-21"), (2, "Олег Миронов", "ИС-22"),
            (3, "Мария Соколова", "ИС-23")])
        db.executemany("INSERT INTO evaluation(curator_id, day, criterion, score, note) VALUES (?,?,?,?,?)",
                       [(1, date.today().isoformat(), CRITERIA[0], 5, "Проведён кураторский час"),
                        (1, date.today().isoformat(), CRITERIA[1], 4, "Консультации по итогам месяца"),
                        (2, date.today().isoformat(), CRITERIA[0], 4, "Встреча с группой")])
