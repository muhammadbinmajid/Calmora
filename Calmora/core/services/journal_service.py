from calmora.core import rich_text
from calmora.core.permissions import NotFound, ValidationError, require
from calmora.core.services import BaseService
from calmora.core.structures import JournalLinkedList

TITLE_MAX = 100
BODY_MAX = 20_000


class JournalService(BaseService):

    def _validate(self, title, body):
        title = (title or "").strip()
        body = body or ""
        errors = {}
        if not title:
            errors["title"] = "Please give your note a title."
        elif len(title) > TITLE_MAX:
            errors["title"] = f"Title must be {TITLE_MAX} characters or fewer."
        if len(body) > BODY_MAX:
            errors["body"] = "This note is too long to save."
        if errors:
            raise ValidationError(errors)
        return title, body.rstrip()

    @staticmethod
    def _formatting(formatting, body):
        try:
            return rich_text.to_json(rich_text.clean(formatting, len(body)))
        except (ValueError, TypeError):
            raise ValidationError({"body": "The note's formatting couldn't be read - please try again."})

    @staticmethod
    def _entry(row):
        entry = dict(row)
        entry["formatting"] = rich_text.from_json(entry.get("formatting"))
        return entry

    def load_list(self, session):
        require(session, "journal.use")
        notes = JournalLinkedList()
        for row in self.db.query(
                "SELECT id, title, body, formatting, bookmarked, created_at, updated_at "
                "FROM journal_entries WHERE user_id = ?", (session.user_id,)):
            notes.insert_sorted(self._entry(row))
        return notes

    def create(self, session, title, body="", bookmarked=False, formatting=None):
        require(session, "journal.use")
        title, body = self._validate(title, body)
        stored = self._formatting(formatting, body)
        now = self.now_text()
        entry_id = self.db.execute(
            "INSERT INTO journal_entries (user_id, title, body, formatting, bookmarked, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session.user_id, title, body, stored, int(bool(bookmarked)), now, now)).lastrowid
        return self.get(session, entry_id)

    def update(self, session, entry_id, title, body, bookmarked=None, formatting=None):
        require(session, "journal.use")
        title, body = self._validate(title, body)
        current = self.get(session, entry_id)
        flag = current["bookmarked"] if bookmarked is None else int(bool(bookmarked))
        stored = self._formatting(current["formatting"] if formatting is None else formatting, body)
        self.db.execute(
            "UPDATE journal_entries SET title = ?, body = ?, formatting = ?, bookmarked = ?, updated_at = ? "
            "WHERE id = ? AND user_id = ?",
            (title, body, stored, flag, self.now_text(), entry_id, session.user_id))
        return self.get(session, entry_id)

    def delete(self, session, entry_id):
        require(session, "journal.use")
        if not self.db.execute("DELETE FROM journal_entries WHERE id = ? AND user_id = ?",
                               (entry_id, session.user_id)).rowcount:
            raise NotFound("Note not found.")

    def get(self, session, entry_id):
        require(session, "journal.use")
        row = self.db.query_one(
            "SELECT id, title, body, formatting, bookmarked, created_at, updated_at FROM journal_entries "
            "WHERE id = ? AND user_id = ?", (entry_id, session.user_id))
        if row is None:
            raise NotFound("Note not found.")
        return self._entry(row)
