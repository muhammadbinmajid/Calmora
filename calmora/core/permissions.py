"""
permissions.py - Roles, the logged-in Session, and access checks
=================================================================

A-LEVEL CONCEPT: conditional access control

THE RULE: every service method checks permission BEFORE touching the database.
Hiding a button in the GUI is NOT security - someone could still call the
function. So the check lives in the service layer, where the data is.

Two kinds of check are used:

1. ROLE check  - "is this kind of user allowed to do this action at all?"
       require(session, "booking.notes.write")
   looks the action up in ROLE_PERMISSIONS (a dictionary of sets - O(1) lookup).

2. OWNERSHIP check - "is this particular record yours?"
   Done in the SQL itself:  ... WHERE id = ? AND user_id = ?
   If the row belongs to someone else, the query finds nothing and the service
   raises NotFound. (We say "not found" rather than "forbidden" so we don't even
   reveal that the record exists.)

THE THREE ROLES
    user          - everyone who signs up. Uses all personal features.
    professional  - a counsellor's WORK account: appointments booked with them,
                    therapist notes on those, the help queue, plus settings and
                    news/resources. No personal tracking (mood, journal, survey,
                    goals, chat, booking for themselves) - those are for users.
    admin         - a WORK account for running the service: accounts and roles
                    (including creating professional/admin accounts and editing
                    counsellor profiles), News/Blogs articles and Resources
                    (content management), all appointments and the help queue.
                    Admins cannot read anyone's journal, mood notes or chats -
                    those are owner-only.
    The limits are in ROLE_PERMISSIONS below, so the services refuse a blocked
    action even if a screen were opened some other way (handover: "test blocked
    access, not just hidden buttons").
"""

from dataclasses import dataclass

# What every account can do, staff included: their own settings and reading content.
BASIC = {
    "profile.edit",
    "content.read",         # news + resources
}

# The personal well-being features - for USERS only.
PERSONAL = BASIC | {
    "wellbeing.use",        # Overview, Feelings, Focus & calm
    "mood.use",
    "survey.use",
    "journal.use",
    "goals.use",
    "chat.use",
    "booking.create",
    "booking.own",          # view / cancel / reschedule your own bookings
    "help.request",         # add a non-urgent follow-up request to the queue
}

ROLE_PERMISSIONS = {
    "user": set(PERSONAL),
    "professional": BASIC | {
        "booking.assigned",       # see appointments booked with you
        "booking.notes.write",    # write therapist notes / recommendation / plan
        "help.queue.process",     # take the next request from the help queue
    },
    "admin": BASIC | {
        "booking.all",            # see every appointment (no notes editing of others' private data)
        "booking.notes.write",
        "help.queue.process",
        "admin.users",            # list users, change roles, create accounts, edit counsellor profiles
        "content.manage",         # add / edit / delete News articles and Resources (FR21, J2)
    },
}

ROLES = tuple(ROLE_PERMISSIONS)


class PermissionDenied(Exception):
    """Raised when the current role is not allowed to perform an action."""


class NotFound(Exception):
    """Raised when a record does not exist OR does not belong to the current user."""


class ValidationError(Exception):
    """
    Raised when input is invalid. `errors` is a dict {field: message} so the
    GUI can show the message next to the right box.
    """

    def __init__(self, errors):
        if isinstance(errors, str):
            errors = {"form": errors}
        self.errors = errors
        super().__init__("; ".join(errors.values()))

    @property
    def first_message(self):
        return next(iter(self.errors.values()))


@dataclass(frozen=True)
class Session:
    """
    Who is logged in. Created by AuthService.login() and passed into every
    service call. frozen=True means it cannot be changed after creation, so the
    role cannot be "upgraded" by accident halfway through the program.
    """
    user_id: int
    username: str
    first_name: str
    role: str

    def can(self, action):
        """True if this session's role includes the action."""
        return action in ROLE_PERMISSIONS.get(self.role, set())


def require(session, action):
    """
    Guard used at the top of every service method.

    Pseudocode
        IF session is null THEN deny ("please log in")
        IF action NOT IN permissions[session.role] THEN deny
    """
    if session is None:
        raise PermissionDenied("Please log in first.")
    if not session.can(action):
        raise PermissionDenied("Your account does not have permission to do that.")
