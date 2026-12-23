"""
booking_service.py - Appointment scheduling with clash detection
================================================================

FEATURE: Appointment Booking   (Figma: Booking, Select Doctor, Form, Success, View)
A-LEVEL CONCEPTS: complex user-defined scheduling algorithm, interval overlap,
                  iteration, parameterised SQL, role-based access

THE CLASH RULE (interval overlap)
    Two time intervals [start1, end1) and [start2, end2) overlap when
            start1 < end2   AND   end1 > start2
    Worked examples (60-minute sessions):
        10:00-11:00 vs 10:30-11:30  -> 10:00 < 11:30 and 11:00 > 10:30  -> CLASH
        10:00-11:00 vs 11:00-12:00  -> 10:00 < 12:00 but 11:00 > 11:00 is False -> OK
    So a booking that starts exactly when another ends is NOT a clash (boundary case).

FULL SCHEDULING ALGORITHM (validate_slot)
    1. the professional exists
    2. the date/time text is valid
    3. the start is in the future and within BOOKING_DAYS_AHEAD days
    4. the day is one of the professional's working days
    5. the session fits inside working hours (start >= work_start, end <= work_end)
    6. FOR EACH existing 'booked' appointment with the same professional that day:
           IF intervals overlap -> reject (professional busy)
    7. FOR EACH of the user's own 'booked' appointments that day:
           IF intervals overlap -> reject (you are already booked then)
    (When RESCHEDULING, the appointment being moved is skipped in steps 6 and 7.)

available_slots() runs the same rules for every slot of the day so the form only
offers free times - but book() still re-checks, because the GUI must never be
trusted to enforce rules on its own.

PRIVATE PROFESSIONAL NOTES (handover: "professional notes are restricted to
permitted roles")
    therapist_notes are the counsellor's own working notes. The user's queries
    (get_own, list_own) never SELECT that column - it is left out in the SQL,
    not just hidden on screen. The user still sees the recommendation and the
    treatment plan, which are written FOR them. Professionals read the notes for
    their own appointments through list_assigned(); admins for all.

FOLLOW-UP INFORMATION (FR13 / F4)
    After a session the professional can write a recommendation and treatment
    plan and SUGGEST A RESOURCE (one of the Resources links). The user sees all
    three in "Your appointments", with a button that opens the resource.

RATINGS (Section 1.5: "view rating/qualifications")
    After a COMPLETED session the user can give it 1-5 stars (rate()). Select
    Doctor shows each counsellor's average and how many ratings it is based on -
    worked out by SQL aggregates (AVG and COUNT ... GROUP BY), so it is always
    up to date. A counsellor with no ratings shows "No ratings yet" rather than
    an invented score.

COUNSELLOR PROFILES (admin - Section 1.3 "professional management")
    update_professional() lets an admin correct a counsellor's title,
    qualifications, experience, focus, bio, working days and hours. The working
    hours feed straight into the clash-checking algorithm above.
"""

from datetime import datetime, timedelta

from calmora import config
from calmora.core.permissions import NotFound, PermissionDenied, ValidationError, require
from calmora.core.security import Validator, to_storage_date
from calmora.core.services import BaseService

# Every appointment column a USER may read about their own booking. therapist_notes
# is deliberately missing (see "PRIVATE PROFESSIONAL NOTES" above).
USER_COLUMNS = ("a.id, a.user_id, a.professional_id, a.full_name, a.contact, a.start_at, a.end_at, "
                "a.user_note, a.status, a.recommendation, a.treatment_plan, a.created_at, a.rating, "
                "a.resource_id, r.name AS resource_name, r.url AS resource_url")
# The suggested resource (if any) is joined in by every user query.
USER_JOINS = ("FROM appointments a JOIN professionals p ON p.id = a.professional_id "
              "LEFT JOIN resources r ON r.id = a.resource_id ")

# Every professional with their average rating and number of ratings (aggregates).
PROFESSIONAL_SQL = ("SELECT p.*, ROUND(AVG(a.rating), 1) AS rating, COUNT(a.rating) AS rating_count "
                    "FROM professionals p LEFT JOIN appointments a ON a.professional_id = p.id ")

KEEP = object()                # "leave this field as it is" (save_notes' resource_id default)
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
PROFILE_LIMITS = {"title": 60, "qualification": 120, "specialty": 80, "bio": 400}

STAMP = "%Y-%m-%d %H:%M"
NOTE_MAX = 500


def intervals_overlap(start_a, end_a, start_b, end_b):
    """
    True if [start_a, end_a) and [start_b, end_b) overlap.
    Works with datetime objects (or any values that can be compared with <, >).
    """
    return start_a < end_b and end_a > start_b


def find_conflicts(start, end, bookings):
    """
    Iterate over existing bookings and return those that overlap [start, end).
    bookings : iterable of dicts with 'start_at' and 'end_at' as 'YYYY-MM-DD HH:MM'
    O(n) where n = bookings on that day.
    """
    conflicts = []
    for booking in bookings:
        booked_start = datetime.strptime(booking["start_at"], STAMP)
        booked_end = datetime.strptime(booking["end_at"], STAMP)
        if intervals_overlap(start, end, booked_start, booked_end):
            conflicts.append(booking)
    return conflicts


class BookingService(BaseService):

    # --------------------------------------------------------- professionals
    def list_professionals(self, session):
        """Counsellors for Select Doctor, each with 'rating' (average, or None) and 'rating_count'."""
        require(session, "booking.create")
        return [dict(r) for r in self.db.query(PROFESSIONAL_SQL + "GROUP BY p.id ORDER BY p.name")]

    def get_professional(self, professional_id):
        row = self.db.query_one(PROFESSIONAL_SQL + "WHERE p.id = ? GROUP BY p.id", (professional_id,))
        if row is None:
            raise NotFound("Counsellor not found.")
        return dict(row)

    @staticmethod
    def rating_text(professional):
        """'Rating: 4.5 / 5 (3 ratings)' or 'Rating: No ratings yet'."""
        count = professional.get("rating_count") or 0
        if not count:
            return "Rating: No ratings yet"
        return f"Rating: {professional['rating']:.1f} / 5 ({count} rating{'s' if count != 1 else ''})"

    # ------------------------------------------------------- the algorithm
    def _booked_for(self, column, value, day, exclude_id):
        """Booked appointments on `day` for a professional or a user (skipping one id)."""
        return [dict(r) for r in self.db.query(
            f"SELECT * FROM appointments WHERE {column} = ? AND status = 'booked' "
            "AND date(start_at) = ? AND id <> ?",
            (value, day.isoformat(), exclude_id or -1))]

    def validate_slot(self, session, professional_id, date_text, time_text, exclude_id=None):
        """
        Run every scheduling rule. Returns (start, end) datetimes when the slot
        is free, otherwise raises ValidationError explaining the first problem.
        """
        professional = self.get_professional(professional_id)                       # rule 1
        try:                                                                        # rule 2
            date_text = to_storage_date(date_text.strip())       # accepts DD-MM-YYYY or YYYY-MM-DD
            start = datetime.strptime(f"{date_text} {time_text.strip()}", STAMP)
        except (ValueError, AttributeError):
            raise ValidationError({"date": "Choose a valid date (DD-MM-YYYY) and time (HH:MM)."})
        end = start + timedelta(minutes=config.SESSION_MINUTES)

        now = self.clock()
        if start <= now:                                                            # rule 3
            raise ValidationError({"date": "Please choose a time in the future."})
        if start.date() > now.date() + timedelta(days=config.BOOKING_DAYS_AHEAD):
            raise ValidationError({"date": f"Bookings can be made up to {config.BOOKING_DAYS_AHEAD} days ahead."})

        work_days = {int(d) for d in professional["work_days"].split(",") if d.strip()}
        if start.weekday() not in work_days:                                        # rule 4
            raise ValidationError({"date": f"{professional['name']} does not work on that day."})

        day_start = datetime.combine(start.date(), datetime.strptime(professional["work_start"], "%H:%M").time())
        day_end = datetime.combine(start.date(), datetime.strptime(professional["work_end"], "%H:%M").time())
        if start < day_start or end > day_end:                                      # rule 5
            raise ValidationError({"time": f"Sessions run between {professional['work_start']} "
                                           f"and {professional['work_end']}."})

        if find_conflicts(start, end, self._booked_for(
                "professional_id", professional_id, start.date(), exclude_id)):     # rule 6
            raise ValidationError({"time": "That time is already booked. Please pick another slot."})
        if find_conflicts(start, end, self._booked_for(
                "user_id", session.user_id, start.date(), exclude_id)):             # rule 7
            raise ValidationError({"time": "You already have an appointment at that time."})
        return start, end

    def available_slots(self, session, professional_id, date_text, exclude_id=None):
        """
        Every free start time ('HH:MM') for this professional on this date.
        Steps through the working day in SESSION_MINUTES blocks and keeps the
        slots that pass validate_slot(). Returns [] for invalid/non-working days.
        """
        require(session, "booking.create")
        professional = self.get_professional(professional_id)
        try:
            day = datetime.strptime(to_storage_date(date_text.strip()), "%Y-%m-%d").date()
        except (ValueError, AttributeError):
            return []
        slot = datetime.combine(day, datetime.strptime(professional["work_start"], "%H:%M").time())
        last = datetime.combine(day, datetime.strptime(professional["work_end"], "%H:%M").time())
        free = []
        while slot + timedelta(minutes=config.SESSION_MINUTES) <= last:
            try:
                self.validate_slot(session, professional_id, day.isoformat(),
                                   slot.strftime("%H:%M"), exclude_id)
                free.append(slot.strftime("%H:%M"))
            except ValidationError:
                pass
            slot += timedelta(minutes=config.SESSION_MINUTES)
        return free

    # --------------------------------------------------------------- actions
    def book(self, session, professional_id, date_text, time_text, full_name, contact, note=""):
        """Validate the form + the slot, then save. Returns the appointment dict."""
        require(session, "booking.create")
        errors = {}
        name_error = Validator.required_text(full_name, "your name", 80)
        if name_error:
            errors["full_name"] = name_error
        contact = (contact or "").strip()
        if not contact:
            errors["contact"] = "Please enter an email or phone number."
        elif "@" in contact and Validator.email(contact):
            errors["contact"] = Validator.email(contact)
        elif "@" not in contact and Validator.phone(contact, required=True):
            errors["contact"] = "Enter a valid email address or a phone number of 6-15 digits."
        if len(note or "") > NOTE_MAX:
            errors["note"] = f"Message must be {NOTE_MAX} characters or fewer."
        if errors:
            raise ValidationError(errors)

        start, end = self.validate_slot(session, professional_id, date_text, time_text)
        appointment_id = self.db.execute(
            "INSERT INTO appointments (user_id, professional_id, full_name, contact, start_at, "
            "end_at, user_note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (session.user_id, professional_id, full_name.strip(), contact,
             start.strftime(STAMP), end.strftime(STAMP), (note or "").strip(), self.now_text())).lastrowid
        return self.get_own(session, appointment_id)

    def _own_row(self, session, appointment_id):
        row = self.db.query_one("SELECT * FROM appointments WHERE id = ? AND user_id = ?",
                                (appointment_id, session.user_id))
        if row is None:
            raise NotFound("Appointment not found.")
        return dict(row)

    def get_own(self, session, appointment_id):
        """One of the user's own appointments, joined with the counsellor's name."""
        require(session, "booking.own")
        self._own_row(session, appointment_id)
        return dict(self.db.query_one(
            f"SELECT {USER_COLUMNS}, p.name AS professional_name, p.title AS professional_title "
            + USER_JOINS + "WHERE a.id = ? AND a.user_id = ?", (appointment_id, session.user_id)))

    def list_own(self, session):
        """The user's appointments: upcoming first (soonest first), then past."""
        require(session, "booking.own")
        rows = [dict(r) for r in self.db.query(
            f"SELECT {USER_COLUMNS}, p.name AS professional_name, p.title AS professional_title "
            + USER_JOINS + "WHERE a.user_id = ? ORDER BY a.start_at", (session.user_id,))]
        now = self.clock().strftime(STAMP)
        upcoming = [r for r in rows if r["start_at"] >= now and r["status"] == "booked"]
        past = [r for r in rows if r not in upcoming]
        past.reverse()                                  # most recent past first
        return upcoming, past

    def cancel(self, session, appointment_id):
        require(session, "booking.own")
        row = self._own_row(session, appointment_id)
        if row["status"] != "booked":
            raise ValidationError({"form": "Only upcoming appointments can be cancelled."})
        if row["start_at"] <= self.clock().strftime(STAMP):
            raise ValidationError({"form": "This appointment has already started."})
        self.db.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ? AND user_id = ?",
                        (appointment_id, session.user_id))

    def reschedule(self, session, appointment_id, date_text, time_text):
        """Move a booking. The clash check ignores the booking being moved."""
        require(session, "booking.own")
        row = self._own_row(session, appointment_id)
        if row["status"] != "booked":
            raise ValidationError({"form": "Only upcoming appointments can be rescheduled."})
        start, end = self.validate_slot(session, row["professional_id"], date_text, time_text,
                                        exclude_id=appointment_id)
        self.db.execute("UPDATE appointments SET start_at = ?, end_at = ? WHERE id = ? AND user_id = ?",
                        (start.strftime(STAMP), end.strftime(STAMP), appointment_id, session.user_id))
        return self.get_own(session, appointment_id)

    def rate(self, session, appointment_id, stars):
        """
        The user rates one of their own COMPLETED sessions, 1-5 stars.
        Rating again replaces the earlier rating (one rating per session).
        """
        require(session, "booking.own")
        row = self._own_row(session, appointment_id)
        if row["status"] != "completed":
            raise ValidationError({"rating": "You can rate a session once it has been completed."})
        if not isinstance(stars, int) or isinstance(stars, bool) or not 1 <= stars <= 5:
            raise ValidationError({"rating": "Choose between 1 and 5 stars."})
        self.db.execute("UPDATE appointments SET rating = ? WHERE id = ? AND user_id = ?",
                        (stars, appointment_id, session.user_id))
        return self.get_own(session, appointment_id)

    # ------------------------------------------------ professional / admin side
    def professional_for(self, session):
        """The professionals row linked to this login, or None."""
        row = self.db.query_one("SELECT * FROM professionals WHERE user_id = ?", (session.user_id,))
        return dict(row) if row else None

    def list_assigned(self, session):
        """
        Professionals: appointments booked WITH them. Admins: all appointments.
        Users get PermissionDenied (they use list_own instead).
        """
        if session.can("booking.all"):
            where, params = "", ()
        else:
            require(session, "booking.assigned")
            professional = self.professional_for(session)
            if professional is None:
                return []
            where, params = "WHERE a.professional_id = ?", (professional["id"],)
        return [dict(r) for r in self.db.query(
            "SELECT a.*, p.name AS professional_name, u.username, r.name AS resource_name "
            "FROM appointments a JOIN professionals p ON p.id = a.professional_id "
            "LEFT JOIN resources r ON r.id = a.resource_id "
            f"JOIN users u ON u.id = a.user_id {where} ORDER BY a.start_at DESC", params)]

    def save_notes(self, session, appointment_id, therapist_notes, recommendation,
                   treatment_plan, status=None, resource_id=KEEP):
        """
        Write the professional fields of an appointment.
        Allowed: the professional the appointment is WITH, or an admin.
        resource_id: a Resources link to suggest to the user, None to remove the
        suggestion, or leave it out to keep the current one.
        """
        require(session, "booking.notes.write")
        row = self.db.query_one("SELECT * FROM appointments WHERE id = ?", (appointment_id,))
        if row is None:
            raise NotFound("Appointment not found.")
        if not session.can("booking.all"):                       # not admin -> must be assigned
            professional = self.professional_for(session)
            if professional is None or professional["id"] != row["professional_id"]:
                raise PermissionDenied("You can only add notes to your own appointments.")
        if status not in (None, "booked", "completed", "cancelled"):
            raise ValidationError({"status": "Unknown status."})
        for label, text in (("Therapist notes", therapist_notes), ("Recommendation", recommendation),
                            ("Treatment plan", treatment_plan)):
            if len(text or "") > 2000:
                raise ValidationError({"notes": f"{label} must be 2000 characters or fewer."})
        if resource_id is KEEP:
            resource_id = row["resource_id"]
        elif resource_id is not None and not self.db.scalar(
                "SELECT COUNT(*) FROM resources WHERE id = ? AND url IS NOT NULL", (resource_id,), 0):
            raise ValidationError({"resource": "Choose one of the Resources links."})
        self.db.execute(
            "UPDATE appointments SET therapist_notes = ?, recommendation = ?, treatment_plan = ?, "
            "status = COALESCE(?, status), resource_id = ? WHERE id = ?",
            ((therapist_notes or "").strip(), (recommendation or "").strip(),
             (treatment_plan or "").strip(), status, resource_id, appointment_id))

    # ------------------------------------------------ admin: counsellor profiles
    def professional_profiles(self, session):
        """Admin: every counsellor profile, with the username it is linked to."""
        require(session, "admin.users")
        return [dict(r) for r in self.db.query(
            "SELECT p.*, u.username FROM professionals p LEFT JOIN users u ON u.id = p.user_id ORDER BY p.name")]

    def profile_for_user(self, session, user_id):
        """Admin: the counsellor profile linked to an account, or None."""
        require(session, "admin.users")
        row = self.db.query_one("SELECT * FROM professionals WHERE user_id = ?", (user_id,))
        return dict(row) if row else None

    def update_professional(self, session, professional_id, data):
        """
        Admin: correct a counsellor's details and working pattern.
        data: title, qualification, experience_years, specialty, bio,
              work_start / work_end ('HH:MM'), work_days (list of 0-6, Monday = 0).
        """
        require(session, "admin.users")
        if not self.db.scalar("SELECT COUNT(*) FROM professionals WHERE id = ?", (professional_id,), 0):
            raise NotFound("Counsellor not found.")
        errors, clean = {}, {}
        labels = {"title": "a job title", "qualification": "the qualifications", "specialty": "a focus area",
                  "bio": "a short bio"}
        for name, label in labels.items():
            message = Validator.required_text(data.get(name), label, PROFILE_LIMITS[name])
            if message:
                errors[name] = message
            clean[name] = (data.get(name) or "").strip()
        years = str(data.get("experience_years", "")).strip()
        if not years.isdigit() or not 0 <= int(years) <= 60:
            errors["experience_years"] = "Enter the years of experience as a whole number (0 to 60)."
        times = {}
        for name in ("work_start", "work_end"):
            try:
                times[name] = datetime.strptime(str(data.get(name, "")).strip(), "%H:%M").time()
            except ValueError:
                errors[name] = "Choose a time."
        if len(times) == 2 and times["work_start"] >= times["work_end"]:
            errors["work_end"] = "The working day must end after it starts."
        days = sorted(set(data.get("work_days") or []))
        if not days or any(not isinstance(d, int) or not 0 <= d <= 6 for d in days):
            errors["work_days"] = "Choose at least one working day."
        if errors:
            raise ValidationError(errors)
        self.db.execute(
            "UPDATE professionals SET title = ?, qualification = ?, experience_years = ?, specialty = ?, "
            "bio = ?, work_start = ?, work_end = ?, work_days = ? WHERE id = ?",
            (clean["title"], clean["qualification"], int(years), clean["specialty"], clean["bio"],
             times["work_start"].strftime("%H:%M"), times["work_end"].strftime("%H:%M"),
             ",".join(str(d) for d in days), professional_id))
        return self.get_professional(professional_id)
