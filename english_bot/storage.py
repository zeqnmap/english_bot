import sqlite3
from pathlib import Path
from secrets import token_hex


class Storage:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS screens (
                chat INTEGER PRIMARY KEY, message INTEGER NOT NULL, photo INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                username TEXT NOT NULL, book TEXT
            );
            CREATE TABLE IF NOT EXISTS access (
                student INTEGER, book TEXT, unit TEXT,
                PRIMARY KEY (student, book, unit)
            );
            CREATE TABLE IF NOT EXISTS marks (
                student INTEGER, book TEXT, unit TEXT, kind TEXT, item INTEGER,
                PRIMARY KEY (student, book, unit, kind, item)
            );
            CREATE TABLE IF NOT EXISTS quiz_attempts (
                student INTEGER NOT NULL, token TEXT NOT NULL,
                book TEXT NOT NULL, unit TEXT NOT NULL,
                step INTEGER NOT NULL, score INTEGER NOT NULL,
                PRIMARY KEY (student, book, unit)
            );
            CREATE TABLE IF NOT EXISTS phrase_rounds (
                student INTEGER NOT NULL, book TEXT NOT NULL, unit TEXT NOT NULL,
                token TEXT NOT NULL, step INTEGER NOT NULL, placed INTEGER NOT NULL,
                hinted INTEGER NOT NULL, score INTEGER NOT NULL, revision INTEGER NOT NULL,
                PRIMARY KEY (student, book, unit)
            );
            CREATE TABLE IF NOT EXISTS phrase_progress (
                student INTEGER NOT NULL, book TEXT NOT NULL, unit TEXT NOT NULL,
                assembled INTEGER NOT NULL,
                PRIMARY KEY (student, book, unit)
            );
            INSERT OR IGNORE INTO phrase_progress(student, book, unit, assembled)
            SELECT student, book, unit, step FROM phrase_rounds WHERE step > 0;
            CREATE TABLE IF NOT EXISTS results (
                student INTEGER, book TEXT, unit TEXT, best INTEGER NOT NULL,
                attempts INTEGER NOT NULL,
                PRIMARY KEY (student, book, unit)
            );
            CREATE TABLE IF NOT EXISTS images (
                book TEXT, unit TEXT, kind TEXT, item INTEGER, file_id TEXT NOT NULL,
                PRIMARY KEY (book, unit, kind, item)
            );
            CREATE TABLE IF NOT EXISTS image_targets (
                admin INTEGER PRIMARY KEY, book TEXT NOT NULL, unit TEXT NOT NULL,
                kind TEXT NOT NULL, item INTEGER NOT NULL
            );
        """)
        if self.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='quizzes'"):
            with self.db:
                self.db.execute("""
                    INSERT OR IGNORE INTO quiz_attempts(student, token, book, unit, step, score)
                    SELECT student, token, book, unit, step, score FROM quizzes
                """)
                self.db.execute("DROP TABLE quizzes")

    def one(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def all(self, sql, *args):
        return self.db.execute(sql, args).fetchall()

    def screen(self, chat):
        return self.one("SELECT message, photo FROM screens WHERE chat=?", chat)

    def save_screen(self, chat, message, photo):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO screens VALUES (?, ?, ?)",
                            (chat, message, bool(photo)))

    def register(self, student, name, username):
        with self.db:
            self.db.execute("""
                INSERT INTO students(id, name, username) VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, username=excluded.username
            """, (student, name, username))

    def student(self, student):
        return self.one("SELECT * FROM students WHERE id=?", student)

    def students(self, page, size):
        return self.all("SELECT * FROM students ORDER BY name COLLATE NOCASE, id LIMIT ? OFFSET ?",
                        size + 1, page * size)

    def assign(self, student, book):
        with self.db:
            self.db.execute("UPDATE students SET book=? WHERE id=?", (book, student))

    def allowed(self, student, book, unit):
        return bool(self.one("""
            SELECT 1 FROM access JOIN students ON students.id=access.student
            WHERE access.student=? AND access.book=? AND unit=? AND students.book=access.book
        """, student, book, unit))

    def opened(self, student, book):
        return {row["unit"] for row in self.all(
            "SELECT unit FROM access WHERE student=? AND book=?", student, book)}

    def set_access(self, student, book, unit, enabled):
        args = (student, book, unit)
        with self.db:
            if enabled:
                self.db.execute("INSERT OR IGNORE INTO access VALUES (?, ?, ?)", args)
            else:
                self.db.execute("DELETE FROM access WHERE student=? AND book=? AND unit=?", args)

    def marked(self, student, book, unit, kind):
        return {row["item"] for row in self.all("""
            SELECT item FROM marks WHERE student=? AND book=? AND unit=? AND kind=?
        """, student, book, unit, kind)}

    def set_mark(self, student, book, unit, kind, item, enabled):
        args = (student, book, unit, kind, item)
        with self.db:
            if enabled:
                self.db.execute("INSERT OR IGNORE INTO marks VALUES (?, ?, ?, ?, ?)", args)
            else:
                self.db.execute("DELETE FROM marks WHERE student=? AND book=? AND unit=? AND kind=? AND item=?", args)

    def quiz(self, student, book, unit):
        return self.one("SELECT * FROM quiz_attempts WHERE student=? AND book=? AND unit=?",
                        student, book, unit)

    def start_quiz(self, student, book, unit):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO quiz_attempts VALUES (?, ?, ?, ?, 0, 0)",
                            (student, token_hex(5), book, unit))
        return self.quiz(student, book, unit)

    def answer(self, quiz, correct, total):
        student, book, unit = quiz["student"], quiz["book"], quiz["unit"]
        step = quiz["step"] + 1
        score = quiz["score"] + int(correct)
        key = (student, book, unit, quiz["token"], quiz["step"])
        with self.db:
            if step < total:
                saved = self.db.execute("""
                    UPDATE quiz_attempts SET step=?, score=?
                    WHERE student=? AND book=? AND unit=? AND token=? AND step=?
                """, (step, score, *key))
            else:
                saved = self.db.execute("""
                    DELETE FROM quiz_attempts WHERE student=? AND book=? AND unit=? AND token=? AND step=?
                """, key)
                if saved.rowcount:
                    self.db.execute("""
                        INSERT INTO results VALUES (?, ?, ?, ?, 1)
                        ON CONFLICT(student, book, unit) DO UPDATE
                        SET best=max(best, excluded.best), attempts=attempts+1
                    """, (student, book, unit, score))
        return (step, score) if saved.rowcount else None

    def phrase_round(self, student, book, unit):
        return self.one("SELECT * FROM phrase_rounds WHERE student=? AND book=? AND unit=?",
                        student, book, unit)

    def start_phrase_round(self, student, book, unit):
        with self.db:
            self.db.execute("""
                INSERT OR REPLACE INTO phrase_rounds VALUES (?, ?, ?, ?, 0, 0, 0, 0, 0)
            """, (student, book, unit, token_hex(5)))
        return self.phrase_round(student, book, unit)

    def advance_phrase(self, round_, length, hint):
        step, placed = round_["step"], round_["placed"] + 1
        hinted, score = bool(round_["hinted"] or hint), round_["score"]
        if placed == length:
            step, placed = step + 1, 0
            score += int(not hinted)
            hinted = False
        key = tuple(round_[field] for field in ("student", "book", "unit"))
        with self.db:
            saved = self.db.execute("""
                UPDATE phrase_rounds SET step=?, placed=?, hinted=?, score=?, revision=revision+1
                WHERE student=? AND book=? AND unit=? AND token=? AND revision=?
            """, (step, placed, hinted, score, *key, round_["token"], round_["revision"]))
            if saved.rowcount and step > round_["step"]:
                self.db.execute("""
                    INSERT INTO phrase_progress VALUES (?, ?, ?, ?)
                    ON CONFLICT(student, book, unit) DO UPDATE
                    SET assembled=max(assembled, excluded.assembled)
                """, (*key, step))
        return self.phrase_round(*key) if saved.rowcount else None

    def phrases_assembled(self, student, book):
        return {row["unit"]: row["assembled"] for row in self.all("""
            SELECT unit, assembled FROM phrase_progress WHERE student=? AND book=?
        """, student, book)}

    def result(self, student, book, unit):
        return self.one("SELECT * FROM results WHERE student=? AND book=? AND unit=?", student, book, unit)

    def image(self, book, unit, kind, item):
        row = self.one("SELECT file_id FROM images WHERE book=? AND unit=? AND kind=? AND item=?",
                       book, unit, kind, item)
        return row["file_id"] if row else None

    def set_target(self, admin, book, unit, kind, item):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO image_targets VALUES (?, ?, ?, ?, ?)",
                            (admin, book, unit, kind, item))

    def target(self, admin):
        return self.one("SELECT book, unit, kind, item FROM image_targets WHERE admin=?", admin)

    def cancel_target(self, admin):
        with self.db:
            self.db.execute("DELETE FROM image_targets WHERE admin=?", (admin,))

    def save_image(self, admin, file_id):
        target = self.target(admin)
        if target is None:
            return False
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO images VALUES (?, ?, ?, ?, ?)", (*target, file_id))
            self.db.execute("DELETE FROM image_targets WHERE admin=?", (admin,))
        return True

    def remove_image(self, book, unit, kind, item):
        with self.db:
            self.db.execute("DELETE FROM images WHERE book=? AND unit=? AND kind=? AND item=?",
                            (book, unit, kind, item))
