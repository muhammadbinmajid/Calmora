"""
journal_service.py - Private journal: create, edit, delete, search
==================================================================

FEATURE: Journaling   (Figma: "Your journal")
A-LEVEL CONCEPTS: linked list (traversal, insertion, deletion), owner-filtered CRUD

PRIVACY RULE
    EVERY query includes  WHERE user_id = ?  with the logged-in user's id.
    There is no method that reads journal entries by id alone, so no role -
    not even admin - can open somebody else's journal.

HOW THE LINKED LIST IS USED
    load_list() reads the user's entries ONCE from SQLite and builds a
    JournalLinkedList (newest first). After that the Journaling page:
      * adds a saved note with list.insert_sorted()       (node insertion)
      * moves an edited note to the top with list.replace()
      * removes a deleted note with list.delete()           (node deletion)
      * filters "Search note..." with list.search()         (traversal)
    The database is still written on every save/delete, so nothing is lost if
    the app closes - SQLite is the permanent store, the list is the working copy.

FORMATTING (bold / italic / underline)
    The text is saved plain in `body`; the formatting is saved beside it in
    `formatting` as character ranges (see core/rich_text.py). Every entry dict
    returned here has 'formatting' as a dictionary {"b": [...], "i": [...], "u": [...]}.
"""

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
        """Check the formatting against the saved text; returns the JSON to store."""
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
        """Read all of the user's notes and return them as a JournalLinkedList."""
        require(session, "journal.use")
        notes = JournalLinkedList()
        for row in self.db.query(
                "SELECT id, title, body, formatting, bookmarked, created_at, updated_at "
                "FROM journal_entries WHERE user_id = ?", (session.user_id,)):
            notes.insert_sorted(self._entry(row))
        return notes

    def create(self, session, title, body="", bookmarked=False, formatting=None):
        """Save a new note (one INSERT, bookmark and formatting included). Returns it as a dict for the list."""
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
        """
        Edit an existing note (owner only). Returns the updated entry dict.
        formatting=None keeps the note's current formatting (clipped to the new text).
        """
        require(session, "journal.use")
        title, body = self._validate(title, body)
        current = self.get(session, entry_id)                  # raises NotFound if not yours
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
        """Read one note - only if it belongs to the logged-in user."""
        require(session, "journal.use")
        row = self.db.query_one(
            "SELECT id, title, body, formatting, bookmarked, created_at, updated_at FROM journal_entries "
            "WHERE id = ? AND user_id = ?", (entry_id, session.user_id))
        if row is None:
            raise NotFound("Note not found.")
        return self._entry(row)
