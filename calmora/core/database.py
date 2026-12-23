"""
database.py - SQLite connection, schema (all tables) and first-run setup
=========================================================================

WHAT THIS FILE DOES
    1. Opens ONE connection to the SQLite database file.
    2. Creates every table the first time the app runs (CREATE TABLE IF NOT EXISTS,
       so running it again never deletes data).
    3. Fills the "reference" tables (survey questions, counsellors, articles,
       resources, emergency contacts, demo accounts) once, on first run.

WHY SQLITE?
    SQLite is a full SQL database stored in a single file. It needs no server,
    ships with Python (import sqlite3) and works the same on Windows and macOS.
    It is the "persistent truth" for the whole app: anything shown on screen is
    read from here, so data survives closing and reopening the program.

KEY A-LEVEL TECHNIQUES IN THIS FILE
    * Several linked tables using FOREIGN KEYs (e.g. mood_entries.user_id ->
      users.id). "ON DELETE CASCADE" means deleting a user also deletes their
      rows in child tables, so no orphan records are left behind.
    * CHECK constraints - the database itself rejects invalid values
      (e.g. a mood outside 1-5, or a role that is not user/professional/admin).
    * Indexes on user_id columns so "WHERE user_id = ?" lookups stay fast even
      with thousands of rows (non-functional target: 1,000 records < 2 seconds).
    * Parameterised queries ("?" placeholders) everywhere. Values are passed
      separately from the SQL text, so a user typing  ' OR 1=1 --  cannot change
      the meaning of a query (this prevents SQL injection).

TABLE MAP (how the tables link together)
    users ─┬─< profiles (1:1)            users ─< mood_entries
           ├─< survey_submissions ─< survey_answers >─ survey_questions
           ├─< journal_entries           users ─< tasks ─< task_queue
           ├─< appointments >─ professionals (professionals.user_id -> users)
           ├─< chat_threads ─< chat_messages
           ├─< trusted_contacts          users ─< help_requests
    articles, resources (self-referencing tree), emergency_contacts, app_settings
    ( ─< means "one ... to many" )
"""

import shutil
import sqlite3
from pathlib import Path

from calmora import config

# ---------------------------------------------------------------------------
# SCHEMA - one string per table so each can be read and revised on its own.
# ---------------------------------------------------------------------------
SCHEMA = [
    # users: one row per account. The password is NEVER stored - only the
    # PBKDF2 hash string produced by core/security.py (it contains the salt).
    # failed_logins / locked_until support the "lock after 5 bad attempts" rule.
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
    # profiles: the Settings page data. Kept separate from users so the login
    # table stays small and personal/optional details live in their own table.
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
    # mood_entries: every daily check-in (mood 1 = Low ... 5 = Calm).
    """
    CREATE TABLE IF NOT EXISTS mood_entries (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        mood            INTEGER NOT NULL CHECK (mood BETWEEN 1 AND 5),
        note            TEXT NOT NULL DEFAULT '',
        created_at      TEXT NOT NULL
    )
    """,
    # survey_questions: the questions shown on the survey page, in order.
    """
    CREATE TABLE IF NOT EXISTS survey_questions (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        position        INTEGER NOT NULL,
        text            TEXT NOT NULL,
        active          INTEGER NOT NULL DEFAULT 1
    )
    """,
    # survey_submissions: one row each time a user finishes the survey.
    """
    CREATE TABLE IF NOT EXISTS survey_submissions (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        submitted_at    TEXT NOT NULL,
        total_score     INTEGER NOT NULL,
        max_score       INTEGER NOT NULL
    )
    """,
    # survey_answers: the individual answer to each question in a submission.
    """
    CREATE TABLE IF NOT EXISTS survey_answers (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        submission_id   INTEGER NOT NULL REFERENCES survey_submissions(id) ON DELETE CASCADE,
        question_id     INTEGER NOT NULL REFERENCES survey_questions(id),
        value           INTEGER NOT NULL CHECK (value BETWEEN 1 AND 4)
    )
    """,
    # journal_entries: private notes. Only ever queried WITH user_id = ? so
    # nobody (not even an admin) can read another person's journal.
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
    # tasks: goal-tracking tasks. recurrence = none/daily/weekly/monthly.
    # previous_task_id links a generated repeat back to the task it came from;
    # it is UNIQUE so the same repeat can never be generated twice.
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
    # task_queue: the FIFO "Up next" queue from the original goal tracker.
    # enqueued_at + id give the order, so the queue survives a restart.
    """
    CREATE TABLE IF NOT EXISTS task_queue (
        task_id         INTEGER PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
        user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        enqueued_at     TEXT NOT NULL
    )
    """,
    # professionals: counsellors that can be booked. user_id links the
    # counsellor to their own login (role = 'professional').
    # work_days uses Python weekday numbers: 0 = Monday ... 6 = Sunday.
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
    # appointments: bookings. start_at/end_at are 'YYYY-MM-DD HH:MM' strings,
    # which sort and compare correctly as text (used by the clash check).
    # therapist_notes / recommendation / treatment_plan may only be WRITTEN by
    # the assigned professional or an admin (enforced in booking_service.py).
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
    # chat_threads / chat_messages: TheraBot conversations, owned by one user.
    # external_conversation_id = the random Landbot customer token of the chat.
    # external_id = a hash of (token, timestamp, text) for Landbot replies;
    # UNIQUE stops a webhook that Landbot delivers twice from being saved twice.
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
    # articles: News/Blogs content.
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
    # resources: a TREE stored in one table. Each row points at its parent
    # (parent_id). Rows with parent_id NULL are top-level categories; rows with
    # a url are leaves (links). core/structures.py rebuilds the tree in memory.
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
    # emergency_contacts: helplines per region. verified = 0 means "check this
    # number before launch" and the GUI shows a warning (as in the Figma).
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
    # trusted_contacts: the people a user wants to reach ("Call your people").
    """
    CREATE TABLE IF NOT EXISTS trusted_contacts (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        name            TEXT NOT NULL,
        phone           TEXT NOT NULL,
        relationship    TEXT NOT NULL DEFAULT ''
    )
    """,
    # help_requests: follow-up requests for the support team.
    # Life of a request:  queued (waiting)  ->  handled (taken: "in progress",
    # handled_by/handled_at set)  ->  done (done_at set, after the professional
    # has contacted the person).
    # source = 'user' (the person asked on the Emergency page) or 'therabot' (a
    # SUPPORT FLAG raised by TheraBot's safety check). priority = 1 for support
    # flags, so they are taken before ordinary requests; requests with the same
    # priority are taken first-in-first-out. The SOS button never waits in this queue.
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
    # app_settings: small key/value store for app-wide preferences that are
    # needed BEFORE anyone logs in (e.g. the last light/dark choice).
    """
    CREATE TABLE IF NOT EXISTS app_settings (
        key             TEXT PRIMARY KEY,
        value           TEXT NOT NULL
    )
    """,
]

# Indexes make "WHERE user_id = ?" fast without scanning the whole table.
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
    """
    One-time move to the new data folder.
    Builds up to #29 kept the data in the user's home folder (~/.calmora). Now it
    lives in Calmora/data/. If the new folder has no database yet but the old one
    does, COPY the database and the profile pictures across, so nobody loses their
    accounts, notes or moods. The old folder is left untouched as a backup.
    Returns True if something was copied.
    """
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
    """
    Wraps one sqlite3 connection and offers small helper methods.

    Usage:
        db = Database()                 # opens (or creates) Calmora/data/calmora.db
        db = Database(":memory:")       # throw-away database used by the tests
        rows = db.query("SELECT * FROM users WHERE id = ?", (5,))

    Every helper takes SQL with "?" placeholders plus a tuple of parameters,
    which is what makes the queries parameterised (safe from SQL injection).
    """

    def __init__(self, path=None, seed=True):
        # Decide which file to use: explicit path > config default.
        self.path = str(path) if path is not None else str(config.DATABASE_PATH)
        if self.path != ":memory:":
            # Make sure the folder exists (first run on a new computer).
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)

        # sqlite3.Row lets us read columns by name: row["email"] instead of row[2].
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        # Foreign keys are OFF by default in SQLite - switch them on so the
        # links between tables are actually enforced.
        self.conn.execute("PRAGMA foreign_keys = ON")

        self.create_schema()
        if seed:
            # Imported here (not at the top) to avoid a circular import:
            # seed_data needs security.py, which does not need this file.
            from calmora.core import seed_data
            seed_data.seed_if_empty(self)

    # ---------------------------------------------------------------- schema
    def create_schema(self):
        """Create all tables and indexes. Safe to call every time the app starts."""
        with self.conn:                      # 'with' = one transaction (all or nothing)
            for statement in SCHEMA + INDEXES:
                self.conn.execute(statement)
            self._add_missing_columns()

    # Columns added after the first release. CREATE TABLE IF NOT EXISTS does not
    # change a table that is already in someone's calmora.db, so each one is
    # added with ALTER TABLE if it is missing (nobody loses their data).
    ADDED_COLUMNS = [
        ("help_requests", "done_at", "TEXT"),
        ("chat_messages", "buttons_json", "TEXT"),      # TheraBot's choice buttons and their payloads
        ("chat_messages", "kind", "TEXT"),              # 'safety_urgent' / 'safety_concern' support messages
        ("help_requests", "source", "TEXT NOT NULL DEFAULT 'user'"),   # 'user' or 'therabot' (safety flag)
        ("help_requests", "priority", "INTEGER NOT NULL DEFAULT 0"),   # 1 = safety flag, goes to the front
        ("appointments", "rating", "INTEGER CHECK (rating BETWEEN 1 AND 5)"),   # the user's 1-5 stars
        ("appointments", "resource_id", "INTEGER REFERENCES resources(id) ON DELETE SET NULL"),
        ("journal_entries", "formatting", "TEXT NOT NULL DEFAULT ''"),  # bold/italic/underline ranges (JSON)
        ("articles", "image", "TEXT NOT NULL DEFAULT ''"),              # uploaded picture's file name (or '')
    ]

    def _add_missing_columns(self):
        for table, column, kind in self.ADDED_COLUMNS:
            existing = {row["name"] for row in self.conn.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")

    # --------------------------------------------------------------- helpers
    def query(self, sql, params=()):
        """Run a SELECT and return ALL rows as a list of sqlite3.Row objects."""
        return self.conn.execute(sql, params).fetchall()

    def query_one(self, sql, params=()):
        """Run a SELECT and return the FIRST row, or None if there are no rows."""
        return self.conn.execute(sql, params).fetchone()

    def scalar(self, sql, params=(), default=None):
        """Run a SELECT that returns a single value (e.g. COUNT(*)) and return it."""
        row = self.conn.execute(sql, params).fetchone()
        if row is None or row[0] is None:
            return default
        return row[0]

    def execute(self, sql, params=()):
        """
        Run an INSERT / UPDATE / DELETE inside its own transaction.

        Returns the cursor so callers can read:
          cursor.lastrowid -> id of the row just inserted
          cursor.rowcount  -> how many rows were changed (0 = nothing matched)
        """
        with self.conn:
            return self.conn.execute(sql, params)

    def executemany(self, sql, rows):
        """Insert many rows in ONE transaction (much faster than one at a time)."""
        with self.conn:
            return self.conn.executemany(sql, rows)

    # ------------------------------------------------------ app-wide settings
    def get_setting(self, key, default=None):
        """Read a value from app_settings (e.g. the last appearance mode)."""
        return self.scalar("SELECT value FROM app_settings WHERE key = ?", (key,), default)

    def set_setting(self, key, value):
        """Insert or update a value in app_settings (UPSERT)."""
        self.execute(
            "INSERT INTO app_settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )

    def close(self):
        """Close the connection (called when the window closes)."""
        self.conn.close()
