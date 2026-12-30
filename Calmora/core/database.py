import shutil
import sqlite3
from pathlib import Path

from calmora import config

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        username        TEXT NOT NULL UNIQUE COLLATE NOCASE,
        email           TEXT NOT NULL UNIQUE COLLATE NOCASE,
        first_name      TEXT NOT NULL,
        last_name       TEXT NOT NULL,
        phone_code      TEXT NOT NULL DEFAULT '+44',
        phone           TEXT NOT NULL DEFAULT '',
        date_of_birth   TEXT NOT NULL,
        gender          TEXT NOT NULL DEFAULT 'Prefer not to say',
        password_hash   TEXT NOT NULL,
        role            TEXT NOT NULL DEFAULT 'user'
                        CHECK (role IN ('user', 'professional', 'admin')),
        failed_logins   INTEGER NOT NULL DEFAULT 0,
        locked_until    TEXT,
        created_at      TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS profiles (
        user_id         INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        pronouns        TEXT NOT NULL DEFAULT '',
        bio             TEXT NOT NULL DEFAULT '',
        pet_avatar      TEXT NOT NULL DEFAULT '',
        picture_path    TEXT NOT NULL DEFAULT '',
        appearance      TEXT NOT NULL DEFAULT 'Light' CHECK (appearance IN ('Light', 'Dark')),
        address         TEXT NOT NULL DEFAULT '',
        country         TEXT NOT NULL DEFAULT '',
        city            TEXT NOT NULL DEFAULT '',
        region          TEXT NOT NULL DEFAULT 'UK'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS mood_entries (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        mood            INTEGER NOT NULL CHECK (mood BETWEEN 1 AND 5),
        note            TEXT NOT NULL DEFAULT '',
        created_at      TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS survey_questions (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        position        INTEGER NOT NULL,
        text            TEXT NOT NULL,
        active          INTEGER NOT NULL DEFAULT 1
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS survey_submissions (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        submitted_at    TEXT NOT NULL,
        total_score     INTEGER NOT NULL,
        max_score       INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS survey_answers (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        submission_id   INTEGER NOT NULL REFERENCES survey_submissions(id) ON DELETE CASCADE,
        question_id     INTEGER NOT NULL REFERENCES survey_questions(id),
        value           INTEGER NOT NULL CHECK (value BETWEEN 1 AND 4)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS journal_entries (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title           TEXT NOT NULL,
        body            TEXT NOT NULL DEFAULT '',
        formatting      TEXT NOT NULL DEFAULT '',
        bookmarked      INTEGER NOT NULL DEFAULT 0,
        created_at      TEXT NOT NULL,
        updated_at      TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tasks (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name             TEXT NOT NULL,
        notes            TEXT NOT NULL DEFAULT '',
        deadline         TEXT NOT NULL,
        recurrence       TEXT NOT NULL DEFAULT 'none'
                         CHECK (recurrence IN ('none', 'daily', 'weekly', 'monthly')),
        completed        INTEGER NOT NULL DEFAULT 0,
        completed_at     TEXT,
        previous_task_id INTEGER UNIQUE REFERENCES tasks(id) ON DELETE SET NULL,
        created_at       TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS task_queue (
        task_id         INTEGER PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
        user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        enqueued_at     TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS professionals (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id          INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,
        name             TEXT NOT NULL,
        title            TEXT NOT NULL,
        qualification    TEXT NOT NULL,
        experience_years INTEGER NOT NULL,
        specialty        TEXT NOT NULL,
        bio              TEXT NOT NULL,
        work_start       TEXT NOT NULL DEFAULT '09:00',
        work_end         TEXT NOT NULL DEFAULT '17:00',
        work_days        TEXT NOT NULL DEFAULT '0,1,2,3,4'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS appointments (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        professional_id  INTEGER NOT NULL REFERENCES professionals(id),
        full_name        TEXT NOT NULL,
        contact          TEXT NOT NULL,
        start_at         TEXT NOT NULL,
        end_at           TEXT NOT NULL,
        user_note        TEXT NOT NULL DEFAULT '',
        status           TEXT NOT NULL DEFAULT 'booked'
                         CHECK (status IN ('booked', 'cancelled', 'completed')),
        therapist_notes  TEXT NOT NULL DEFAULT '',
        recommendation   TEXT NOT NULL DEFAULT '',
        treatment_plan   TEXT NOT NULL DEFAULT '',
        created_at       TEXT NOT NULL,
        rating           INTEGER CHECK (rating BETWEEN 1 AND 5),
        resource_id      INTEGER REFERENCES resources(id) ON DELETE SET NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS chat_threads (
        id                       INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id                  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title                    TEXT NOT NULL DEFAULT 'New chat',
        external_conversation_id TEXT,
        created_at               TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS chat_messages (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        thread_id       INTEGER NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
        sender          TEXT NOT NULL CHECK (sender IN ('user', 'bot', 'system')),
        body            TEXT NOT NULL,
        external_id     TEXT UNIQUE,
        buttons_json    TEXT,
        kind            TEXT,
        sent_at         TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS articles (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        title           TEXT NOT NULL,
        category        TEXT NOT NULL,
        summary         TEXT NOT NULL,
        body            TEXT NOT NULL,
        published_on    TEXT NOT NULL,
        read_minutes    INTEGER NOT NULL DEFAULT 3,
        image           TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS resources (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        parent_id       INTEGER REFERENCES resources(id) ON DELETE CASCADE,
        name            TEXT NOT NULL,
        description     TEXT NOT NULL DEFAULT '',
        url             TEXT,
        position        INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS emergency_contacts (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        region          TEXT NOT NULL,
        label           TEXT NOT NULL,
        number          TEXT NOT NULL,
        description     TEXT NOT NULL,
        kind            TEXT NOT NULL CHECK (kind IN ('emergency', 'helpline', 'text')),
        url             TEXT NOT NULL DEFAULT '',
        verified        INTEGER NOT NULL DEFAULT 0,
        position        INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS trusted_contacts (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name            TEXT NOT NULL,
        phone           TEXT NOT NULL,
        relationship    TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS help_requests (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        message         TEXT NOT NULL,
        status          TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'handled')),
        created_at      TEXT NOT NULL,
        handled_by      INTEGER REFERENCES users(id),
        handled_at      TEXT,
        done_at         TEXT,
        source          TEXT NOT NULL DEFAULT 'user',
        priority        INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS app_settings (
        key             TEXT PRIMARY KEY,
        value           TEXT NOT NULL
    )
    """,
]

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_mood_user ON mood_entries(user_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_survey_user ON survey_submissions(user_id, submitted_at)",
    "CREATE INDEX IF NOT EXISTS idx_journal_user ON journal_entries(user_id, updated_at)",
    "CREATE INDEX IF NOT EXISTS idx_tasks_user ON tasks(user_id, deadline)",
    "CREATE INDEX IF NOT EXISTS idx_appt_prof ON appointments(professional_id, start_at)",
    "CREATE INDEX IF NOT EXISTS idx_appt_user ON appointments(user_id, start_at)",
    "CREATE INDEX IF NOT EXISTS idx_chat_thread_user ON chat_threads(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_chat_msg_thread ON chat_messages(thread_id, sent_at)",
    "CREATE INDEX IF NOT EXISTS idx_help_status ON help_requests(status, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_resources_parent ON resources(parent_id, position)",
]


def adopt_old_data_folder(old_dir=None, new_dir=None, database=None):
    old_dir = Path(old_dir or config.OLD_DATA_DIR)
    new_dir = Path(new_dir or config.DATA_DIR)
    database = Path(database or config.DATABASE_PATH)
    old_database = old_dir / "calmora.db"
    if database.exists() or not old_database.exists() or old_dir.resolve() == new_dir.resolve():
        return False
    database.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(old_database, database)
    if (old_dir / "avatars").is_dir():
        shutil.copytree(old_dir / "avatars", new_dir / "avatars", dirs_exist_ok=True)
    return True


class Database:
    def __init__(self, path=None, seed=True):
        self.path = str(path) if path is not None else str(config.DATABASE_PATH)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")

        self.create_schema()
        if seed:
            from calmora.core import seed_data
            seed_data.seed_if_empty(self)

    def create_schema(self):
        with self.conn:
            for statement in SCHEMA + INDEXES:
                self.conn.execute(statement)
            self._add_missing_columns()

    ADDED_COLUMNS = [
        ("help_requests", "done_at", "TEXT"),
        ("chat_messages", "buttons_json", "TEXT"),
        ("chat_messages", "kind", "TEXT"),
        ("help_requests", "source", "TEXT NOT NULL DEFAULT 'user'"),
        ("help_requests", "priority", "INTEGER NOT NULL DEFAULT 0"),
        ("appointments", "rating", "INTEGER CHECK (rating BETWEEN 1 AND 5)"),
        ("appointments", "resource_id", "INTEGER REFERENCES resources(id) ON DELETE SET NULL"),
        ("journal_entries", "formatting", "TEXT NOT NULL DEFAULT ''"),
        ("articles", "image", "TEXT NOT NULL DEFAULT ''"),
    ]

    def _add_missing_columns(self):
        for table, column, kind in self.ADDED_COLUMNS:
            existing = {row["name"] for row in self.conn.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")

    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def query_one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    def scalar(self, sql, params=(), default=None):
        row = self.conn.execute(sql, params).fetchone()
        if row is None or row[0] is None:
            return default
        return row[0]

    def execute(self, sql, params=()):
        with self.conn:
            return self.conn.execute(sql, params)

    def executemany(self, sql, rows):
        with self.conn:
            return self.conn.executemany(sql, rows)

    def get_setting(self, key, default=None):
        return self.scalar("SELECT value FROM app_settings WHERE key = ?", (key,), default)

    def set_setting(self, key, value):
        self.execute(
            "INSERT INTO app_settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )

    def close(self):
        self.conn.close()
