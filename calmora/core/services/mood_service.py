"""
mood_service.py - Mood tracking: check-ins, undo stack, streak, trends
======================================================================

FEATURE: Mood Tracking   (Figma: "How is your mood?")
A-LEVEL CONCEPTS: Stack (LIFO), SQL aggregate functions (AVG, COUNT, GROUP BY),
                  date arithmetic for the streak

HOW THE PIECES FIT
    * SQLite (mood_entries) is the permanent record of every check-in.
    * A Stack remembers the ids of check-ins made in THIS session. "Undo"
      pops the most recent id and deletes that row - Last In, First Out is
      exactly the right behaviour for undo (you undo the newest action first).
    * Streak = number of consecutive days with at least one check-in
      (structures.consecutive_day_streak).
    * "Your mood over time" = AVG(mood) per day for the last 7 days (GROUP BY date).
    * "Your mood balance"   = COUNT(*) per mood for the last 30 days (GROUP BY mood).
"""

import csv
from datetime import datetime, timedelta

from calmora import config
from calmora.core.permissions import NotFound, ValidationError, require
from calmora.core.services import BaseService
from calmora.core.structures import Stack, consecutive_day_streak

# The five moods from the Figma, scored 1-5 so they can be averaged.
MOODS = {
    1: "Low",
    2: "Uneasy",
    3: "Neutral",
    4: "Good",
    5: "Calm",
}
NOTE_MAX = 280


class MoodService(BaseService):

    def __init__(self, db, clock=None):
        super().__init__(db, clock)
        # One undo stack per user id, so two people using the same computer
        # one after the other can never undo each other's check-ins.
        self._undo_stacks = {}

    def _stack(self, session):
        if session.user_id not in self._undo_stacks:
            self._undo_stacks[session.user_id] = Stack(max_size=config.MOOD_UNDO_LIMIT)
        return self._undo_stacks[session.user_id]

    # --------------------------------------------------------------- check-in
    def log_mood(self, session, mood, note=""):
        """
        Save a check-in and PUSH its id onto the undo stack.
        mood must be 1-5; note is optional (max 280 characters).
        Returns the new entry id.
        """
        require(session, "mood.use")
        if mood not in MOODS:                                    # range check
            raise ValidationError({"mood": "Please choose how you are feeling."})
        note = (note or "").strip()
        if len(note) > NOTE_MAX:
            raise ValidationError({"note": f"Short note must be {NOTE_MAX} characters or fewer."})
        entry_id = self.db.execute(
            "INSERT INTO mood_entries (user_id, mood, note, created_at) VALUES (?, ?, ?, ?)",
            (session.user_id, mood, note, self.now_text()),
        ).lastrowid
        self._stack(session).push(entry_id)                      # PUSH - O(1)
        return entry_id

    def can_undo(self, session):
        return not self._stack(session).is_empty()

    def undo_last(self, session):
        """
        POP the newest check-in id and delete that entry (owner-checked).
        Returns the deleted entry as a dict, or None when there is nothing to undo.
        """
        require(session, "mood.use")
        stack = self._stack(session)
        while not stack.is_empty():
            entry_id = stack.pop()                               # POP - O(1)
            row = self.db.query_one(
                "SELECT * FROM mood_entries WHERE id = ? AND user_id = ?",
                (entry_id, session.user_id))
            if row:                                              # may already be gone (e.g. cleared)
                self.db.execute("DELETE FROM mood_entries WHERE id = ? AND user_id = ?",
                                (entry_id, session.user_id))
                return dict(row)
        return None

    # ------------------------------------------------------------------ reads
    def today_entry(self, session):
        """The latest check-in made today, or None."""
        require(session, "mood.use")
        row = self.db.query_one(
            "SELECT * FROM mood_entries WHERE user_id = ? AND date(created_at) = ? "
            "ORDER BY created_at DESC, id DESC LIMIT 1",
            (session.user_id, self.today().isoformat()))
        return dict(row) if row else None

    def streak(self, session):
        """Consecutive days (ending today or yesterday) with at least one check-in."""
        require(session, "mood.use")
        rows = self.db.query(
            "SELECT DISTINCT date(created_at) AS day FROM mood_entries WHERE user_id = ?",
            (session.user_id,))
        days = {datetime.strptime(r["day"], "%Y-%m-%d").date() for r in rows}
        return consecutive_day_streak(days, self.today())

    def week_trend(self, session):
        """
        Average mood for each of the last 7 days (oldest first).
        Returns a list of (date, average or None) - None means no check-in that day.

        SQL:  SELECT date(created_at), AVG(mood) ... GROUP BY date(created_at)
        """
        require(session, "mood.use")
        start = self.today() - timedelta(days=6)
        rows = self.db.query(
            """SELECT date(created_at) AS day, AVG(mood) AS average
               FROM mood_entries
               WHERE user_id = ? AND date(created_at) >= ?
               GROUP BY date(created_at)""",
            (session.user_id, start.isoformat()))
        averages = {r["day"]: r["average"] for r in rows}
        return [(start + timedelta(days=i), averages.get((start + timedelta(days=i)).isoformat()))
                for i in range(7)]

    def balance(self, session, days=30):
        """
        How often each mood was chosen in the last `days` days.
        Returns {1: count, 2: count, ...} including zeros, plus the overall average.

        SQL:  SELECT mood, COUNT(*) ... GROUP BY mood   and   SELECT AVG(mood) ...
        """
        require(session, "mood.use")
        since = (self.today() - timedelta(days=days - 1)).isoformat()
        counts = {mood: 0 for mood in MOODS}
        for row in self.db.query(
                "SELECT mood, COUNT(*) AS total FROM mood_entries "
                "WHERE user_id = ? AND date(created_at) >= ? GROUP BY mood",
                (session.user_id, since)):
            counts[row["mood"]] = row["total"]
        average = self.db.scalar(
            "SELECT AVG(mood) FROM mood_entries WHERE user_id = ? AND date(created_at) >= ?",
            (session.user_id, since))
        return counts, average

    def history(self, session, limit=50):
        """Most recent check-ins first."""
        require(session, "mood.use")
        return [dict(r) for r in self.db.query(
            "SELECT * FROM mood_entries WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (session.user_id, limit))]

    # ----------------------------------------------------------------- manage
    def export_csv(self, session, path):
        """Write the user's check-ins to a CSV file (kept from the original mood tracker)."""
        require(session, "mood.use")
        entries = self.history(session, limit=100_000)
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["date_time", "mood", "mood_name", "note"])
            for entry in reversed(entries):
                writer.writerow([entry["created_at"], entry["mood"], MOODS[entry["mood"]], entry["note"]])
        return len(entries)

    def delete_entry(self, session, entry_id):
        require(session, "mood.use")
        if not self.db.execute("DELETE FROM mood_entries WHERE id = ? AND user_id = ?",
                               (entry_id, session.user_id)).rowcount:
            raise NotFound("Check-in not found.")

    def clear_all(self, session):
        """Delete every check-in for this user (asks for confirmation in the GUI)."""
        require(session, "mood.use")
        self._undo_stacks.pop(session.user_id, None)
        return self.db.execute("DELETE FROM mood_entries WHERE user_id = ?", (session.user_id,)).rowcount
