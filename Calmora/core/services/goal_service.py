import calendar
from datetime import date, datetime, timedelta

from calmora.core.permissions import NotFound, ValidationError, require
from calmora.core.security import parse_date
from calmora.core.services import BaseService
from calmora.core.structures import Queue, consecutive_day_streak

RECURRENCES = ("none", "daily", "weekly", "monthly")
NAME_MAX = 80
NOTES_MAX = 500


def next_deadline(deadline, recurrence):
    if recurrence == "daily":
        return deadline + timedelta(days=1)
    if recurrence == "weekly":
        return deadline + timedelta(days=7)
    if recurrence == "monthly":
        year = deadline.year + (1 if deadline.month == 12 else 0)
        month = 1 if deadline.month == 12 else deadline.month + 1
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, min(deadline.day, last_day))
    raise ValueError("Task does not repeat")


def progress_percent(completed, total):
    if total == 0:
        return 0
    return round(completed / total * 100)


class GoalService(BaseService):

    def _validate(self, name, deadline_text, notes, recurrence, allow_past=False):
        errors = {}
        name = (name or "").strip()
        if not name:
            errors["name"] = "Please give the task a name."
        elif len(name) > NAME_MAX:
            errors["name"] = f"Task name must be {NAME_MAX} characters or fewer."
        deadline, error = parse_date(deadline_text, "deadline")
        if error:
            errors["deadline"] = error
        elif not allow_past and deadline < self.today():
            errors["deadline"] = "The deadline cannot be in the past."
        if len(notes or "") > NOTES_MAX:
            errors["notes"] = f"Notes must be {NOTES_MAX} characters or fewer."
        if recurrence not in RECURRENCES:
            errors["recurrence"] = "Choose how often the task repeats."
        if errors:
            raise ValidationError(errors)
        return name, deadline

    def _owned(self, session, task_id):
        row = self.db.query_one("SELECT * FROM tasks WHERE id = ? AND user_id = ?",
                                (task_id, session.user_id))
        if row is None:
            raise NotFound("Task not found.")
        return dict(row)

    def create_task(self, session, name, deadline, notes="", recurrence="none"):
        require(session, "goals.use")
        name, deadline_date = self._validate(name, deadline, notes, recurrence)
        return self.db.execute(
            "INSERT INTO tasks (user_id, name, notes, deadline, recurrence, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (session.user_id, name, (notes or "").strip(), deadline_date.isoformat(),
             recurrence, self.now_text())).lastrowid

    def update_task(self, session, task_id, name, deadline, notes="", recurrence="none"):
        require(session, "goals.use")
        task = self._owned(session, task_id)
        allow_past = deadline == task["deadline"]
        name, deadline_date = self._validate(name, deadline, notes, recurrence, allow_past)
        self.db.execute(
            "UPDATE tasks SET name = ?, notes = ?, deadline = ?, recurrence = ? "
            "WHERE id = ? AND user_id = ?",
            (name, (notes or "").strip(), deadline_date.isoformat(), recurrence,
             task_id, session.user_id))

    def delete_task(self, session, task_id):
        require(session, "goals.use")
        self._owned(session, task_id)
        self.db.execute("DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, session.user_id))

    def get_task(self, session, task_id):
        require(session, "goals.use")
        return self._owned(session, task_id)

    def list_tasks(self, session, include_completed=True):
        require(session, "goals.use")
        sql = "SELECT * FROM tasks WHERE user_id = ?"
        if not include_completed:
            sql += " AND completed = 0"
        sql += " ORDER BY completed ASC, deadline ASC, id ASC"
        return [dict(r) for r in self.db.query(sql, (session.user_id,))]

    def complete_task(self, session, task_id):
        require(session, "goals.use")
        task = self._owned(session, task_id)
        if task["completed"]:
            return None
        with self.db.conn:
            self.db.conn.execute(
                "UPDATE tasks SET completed = 1, completed_at = ? WHERE id = ? AND user_id = ?",
                (self.now_text(), task_id, session.user_id))
            self.db.conn.execute("DELETE FROM task_queue WHERE task_id = ?", (task_id,))
            if task["recurrence"] == "none":
                return None
            if self.db.conn.execute("SELECT 1 FROM tasks WHERE previous_task_id = ?",
                                    (task_id,)).fetchone():
                return None
            new_deadline = next_deadline(date.fromisoformat(task["deadline"]), task["recurrence"])
            return self.db.conn.execute(
                "INSERT INTO tasks (user_id, name, notes, deadline, recurrence, previous_task_id, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (session.user_id, task["name"], task["notes"], new_deadline.isoformat(),
                 task["recurrence"], task_id, self.now_text())).lastrowid

    def reopen_task(self, session, task_id):
        require(session, "goals.use")
        self._owned(session, task_id)
        self.db.execute("UPDATE tasks SET completed = 0, completed_at = NULL WHERE id = ? AND user_id = ?",
                        (task_id, session.user_id))

    def progress(self, session):
        require(session, "goals.use")
        row = self.db.query_one(
            "SELECT COUNT(*) AS total, COALESCE(SUM(completed), 0) AS done FROM tasks WHERE user_id = ?",
            (session.user_id,))
        return progress_percent(row["done"], row["total"]), row["done"], row["total"]

    def streak(self, session):
        require(session, "goals.use")
        rows = self.db.query(
            "SELECT DISTINCT date(completed_at) AS day FROM tasks "
            "WHERE user_id = ? AND completed = 1 AND completed_at IS NOT NULL",
            (session.user_id,))
        days = {datetime.strptime(r["day"], "%Y-%m-%d").date() for r in rows}
        return consecutive_day_streak(days, self.today())

    def completed_by_day(self, session, days=7):
        require(session, "goals.use")
        today = self.today()
        first = today - timedelta(days=days - 1)
        rows = self.db.query(
            "SELECT date(completed_at) AS day, COUNT(*) AS done FROM tasks "
            "WHERE user_id = ? AND completed = 1 AND completed_at IS NOT NULL "
            "AND date(completed_at) BETWEEN ? AND ? GROUP BY date(completed_at)",
            (session.user_id, first.isoformat(), today.isoformat()))
        counts = {r["day"]: r["done"] for r in rows}
        return [(first + timedelta(days=i), counts.get((first + timedelta(days=i)).isoformat(), 0))
                for i in range(days)]

    def week(self, session, any_day=None):
        require(session, "goals.use")
        any_day = any_day or self.today()
        monday = any_day - timedelta(days=any_day.weekday())
        sunday = monday + timedelta(days=6)
        rows = self.db.query(
            "SELECT * FROM tasks WHERE user_id = ? AND deadline BETWEEN ? AND ? "
            "ORDER BY deadline, id",
            (session.user_id, monday.isoformat(), sunday.isoformat()))
        by_day = {monday + timedelta(days=i): [] for i in range(7)}
        for row in rows:
            by_day[date.fromisoformat(row["deadline"])].append(dict(row))
        return list(by_day.items())

    def load_queue(self, session):
        require(session, "goals.use")
        rows = self.db.query(
            "SELECT q.task_id FROM task_queue q JOIN tasks t ON t.id = q.task_id "
            "WHERE q.user_id = ? AND t.completed = 0 ORDER BY q.enqueued_at, q.rowid",
            (session.user_id,))
        return Queue(r["task_id"] for r in rows)

    def enqueue(self, session, task_id):
        require(session, "goals.use")
        task = self._owned(session, task_id)
        if task["completed"]:
            raise ValidationError({"queue": "Completed tasks cannot be queued."})
        self.db.execute(
            "INSERT OR IGNORE INTO task_queue (task_id, user_id, enqueued_at) VALUES (?, ?, ?)",
            (task_id, session.user_id, self.now_text()))
        return self.load_queue(session)

    def dequeue_next(self, session):
        require(session, "goals.use")
        queue = self.load_queue(session)
        if queue.is_empty():
            return None
        task_id = queue.dequeue()
        self.db.execute("DELETE FROM task_queue WHERE task_id = ? AND user_id = ?",
                        (task_id, session.user_id))
        return self._owned(session, task_id)

    def clear_queue(self, session):
        require(session, "goals.use")
        self.db.execute("DELETE FROM task_queue WHERE user_id = ?", (session.user_id,))
