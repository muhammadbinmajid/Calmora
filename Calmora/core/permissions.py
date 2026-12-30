from dataclasses import dataclass

BASIC = {
    "profile.edit",
    "content.read",
}

PERSONAL = BASIC | {
    "wellbeing.use",
    "mood.use",
    "survey.use",
    "journal.use",
    "goals.use",
    "chat.use",
    "booking.create",
    "booking.own",
    "help.request",
}

ROLE_PERMISSIONS = {
    "user": set(PERSONAL),
    "professional": BASIC | {
        "booking.assigned",
        "booking.notes.write",
        "help.queue.process",
    },
    "admin": BASIC | {
        "booking.all",
        "booking.notes.write",
        "help.queue.process",
        "admin.users",
        "content.manage",
    },
}

ROLES = tuple(ROLE_PERMISSIONS)


class PermissionDenied(Exception):
    pass


class NotFound(Exception):
    pass


class ValidationError(Exception):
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
    user_id: int
    username: str
    first_name: str
    role: str

    def can(self, action):
        return action in ROLE_PERMISSIONS.get(self.role, set())


def require(session, action):
    if session is None:
        raise PermissionDenied("Please log in first.")
    if not session.can(action):
        raise PermissionDenied("Your account does not have permission to do that.")
