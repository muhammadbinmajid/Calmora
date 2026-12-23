"""
emergency_service.py - Emergency contacts, trusted people, and the help-request queue
=====================================================================================

FEATURE: Emergency Assistance   (Figma: "You don't have to face this alone")
A-LEVEL CONCEPTS: Queue (FIFO), lookup by region, validation, safe branching

THREE PATHS - on purpose:
  1. SOS (urgent)  -> contacts_for_region() returns the emergency numbers
                      IMMEDIATELY. Nothing is queued, saved or delayed.
  2. Follow-up (non-urgent) -> request_follow_up() adds a request to the
                      help_requests table. Support professionals take requests
                      in First-In-First-Out order (next_request), so nobody who
                      asked earlier is skipped.
  3. Support flag (TheraBot's safety check, chat_service.py) -> a request with
                      source 'therabot' and priority 1. The queue is ordered by
                      priority FIRST and then oldest-first, so a flag is taken
                      before ordinary requests (a simple PRIORITY QUEUE: within
                      one priority level it is still first-in-first-out).

REGIONAL NUMBERS MUST BE VERIFIED
    Each contact has a 'verified' flag. Unverified numbers are shown with a
    warning (as in the Figma: "Regional guidance needs verification").
"""

from calmora import config
from calmora.core.permissions import NotFound, ValidationError, require
from calmora.core.security import Validator
from calmora.core.services import BaseService
from calmora.core.structures import Queue

REQUEST_MAX = 500


class EmergencyService(BaseService):

    # --------------------------------------------------------- SOS contacts
    def regions(self):
        return [r["region"] for r in self.db.query(
            "SELECT DISTINCT region FROM emergency_contacts ORDER BY region")]

    def contacts_for_region(self, region):
        """
        Emergency + helpline contacts for a region. Deliberately needs NO login and
        NO permission check: SOS must always work, even from the login screen.
        Falls back to the default region if the region is unknown.
        """
        rows = self.db.query("SELECT * FROM emergency_contacts WHERE region = ? ORDER BY position",
                             (region,))
        if not rows:
            rows = self.db.query("SELECT * FROM emergency_contacts WHERE region = ? ORDER BY position",
                                 (config.DEFAULT_REGION,))
        return [dict(r) for r in rows]

    def user_region(self, session):
        if session is None:
            return config.DEFAULT_REGION
        return self.db.scalar("SELECT region FROM profiles WHERE user_id = ?",
                              (session.user_id,), config.DEFAULT_REGION)

    def set_region(self, session, region):
        require(session, "profile.edit")
        if region not in self.regions():
            raise ValidationError({"region": "Unknown region."})
        self.db.execute("UPDATE profiles SET region = ? WHERE user_id = ?", (region, session.user_id))

    # ------------------------------------------------------ trusted contacts
    def trusted_contacts(self, session):
        require(session, "help.request")
        return [dict(r) for r in self.db.query(
            "SELECT * FROM trusted_contacts WHERE user_id = ? ORDER BY name", (session.user_id,))]

    def add_trusted_contact(self, session, name, phone, relationship=""):
        require(session, "help.request")
        errors = {}
        name_error = Validator.required_text(name, "a name", 60)
        if name_error:
            errors["name"] = name_error
        phone_error = Validator.phone(phone, required=True)
        if phone_error:
            errors["phone"] = phone_error
        if errors:
            raise ValidationError(errors)
        return self.db.execute(
            "INSERT INTO trusted_contacts (user_id, name, phone, relationship) VALUES (?, ?, ?, ?)",
            (session.user_id, name.strip(), phone.strip(), (relationship or "").strip()[:40])).lastrowid

    def remove_trusted_contact(self, session, contact_id):
        require(session, "help.request")
        if not self.db.execute("DELETE FROM trusted_contacts WHERE id = ? AND user_id = ?",
                               (contact_id, session.user_id)).rowcount:
            raise NotFound("Contact not found.")

    # ----------------------------------------------- follow-up queue (FIFO)
    def request_follow_up(self, session, message):
        """ENQUEUE: add a non-urgent request to the back of the queue."""
        require(session, "help.request")
        message = (message or "").strip()
        if not message:
            raise ValidationError({"message": "Tell us briefly what you'd like help with."})
        if len(message) > REQUEST_MAX:
            raise ValidationError({"message": f"Please keep it under {REQUEST_MAX} characters."})
        return self.db.execute(
            "INSERT INTO help_requests (user_id, message, created_at) VALUES (?, ?, ?)",
            (session.user_id, message, self.now_text())).lastrowid

    @staticmethod
    def stage(request):
        """'waiting' / 'in progress' / 'done' - what a request's columns mean, in plain words."""
        if request.get("done_at"):
            return "done"
        return "in progress" if request["status"] == "handled" else "waiting"

    def my_requests(self, session):
        require(session, "help.request")
        rows = [dict(r) for r in self.db.query(
            "SELECT * FROM help_requests WHERE user_id = ? ORDER BY created_at DESC, id DESC",
            (session.user_id,))]
        for row in rows:
            row["stage"] = self.stage(row)
        return rows

    def pending_queue(self, session):
        """
        Professionals/admins: the waiting requests as a Queue. Support flags
        (priority 1) are at the front, then everything else oldest-first.
        """
        require(session, "help.queue.process")
        rows = self.db.query(
            "SELECT h.*, u.username FROM help_requests h JOIN users u ON u.id = h.user_id "
            "WHERE h.status = 'queued' ORDER BY h.priority DESC, h.created_at, h.id")
        return Queue(dict(r) for r in rows)

    def next_request(self, session):
        """
        DEQUEUE: take the request at the front (the one waiting longest), mark it
        handled by this professional and return it. Returns None if the queue is empty.
        """
        require(session, "help.queue.process")
        waiting = self.pending_queue(session)
        if waiting.is_empty():
            return None
        request = waiting.dequeue()
        self.db.execute(
            "UPDATE help_requests SET status = 'handled', handled_by = ?, handled_at = ? WHERE id = ?",
            (session.user_id, self.now_text(), request["id"]))
        return self._follow_up(request["id"])

    # ----------------------------------------------- after a request is taken
    # Taking a request makes it "in progress" and it moves to the taker's
    # follow-up list, with the person's contact details so they can be reached.
    # Contact details are shown ONLY to the professional who took the request
    # and to admins - enforced here in the SQL, not just on screen.
    FOLLOW_UP_SQL = ("SELECT h.*, u.username, u.first_name, u.last_name, u.email, u.phone_code, u.phone, "
                     "s.username AS handled_by_name "
                     "FROM help_requests h JOIN users u ON u.id = h.user_id "
                     "LEFT JOIN users s ON s.id = h.handled_by ")

    def _follow_up(self, request_id):
        row = dict(self.db.query_one(self.FOLLOW_UP_SQL + "WHERE h.id = ?", (request_id,)))
        row["stage"] = self.stage(row)
        return row

    def my_follow_ups(self, session, include_done=False):
        """
        Requests this professional has taken (admins: everyone's), newest first.
        Each one carries the person's name, email and phone.
        """
        require(session, "help.queue.process")
        where = "WHERE h.status = 'handled'"
        params = []
        if not session.can("admin.users"):                 # professionals: only their own
            where += " AND h.handled_by = ?"
            params.append(session.user_id)
        if not include_done:
            where += " AND h.done_at IS NULL"
        rows = [dict(r) for r in self.db.query(
            self.FOLLOW_UP_SQL + where + " ORDER BY h.handled_at DESC, h.id DESC", params)]
        for row in rows:
            row["stage"] = self.stage(row)
        return rows

    def mark_done(self, session, request_id):
        """The person has been contacted: close the follow-up (the taker, or an admin)."""
        require(session, "help.queue.process")
        owner_check = "" if session.can("admin.users") else " AND handled_by = ?"
        params = [self.now_text(), request_id] + ([] if session.can("admin.users") else [session.user_id])
        changed = self.db.execute(
            "UPDATE help_requests SET done_at = ? WHERE id = ? AND status = 'handled' AND done_at IS NULL"
            + owner_check, params).rowcount
        if not changed:
            raise NotFound("Follow-up not found (it may be someone else's or already done).")
