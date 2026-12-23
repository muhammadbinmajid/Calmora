"""
services package - the "business logic" of Calmora.

Each service is a class that:
  * receives the shared Database object (and a clock, so tests can fake "now"),
  * checks permissions FIRST (permissions.require) on every public method,
  * validates input and raises ValidationError with friendly messages,
  * runs parameterised SQL and returns plain dicts/lists to the GUI.

The GUI never writes SQL itself - it only calls these methods. This is the
"low coupling" the AQA mark scheme rewards: the screens and the rules can be
changed independently.

The Services class at the bottom builds every service once so the
AppController can hold them all in one object (app.services.mood, ...).
"""

from datetime import datetime


class BaseService:
    """Shared constructor: every service gets the database and a clock."""

    def __init__(self, db, clock=None):
        self.db = db
        # clock() returns the current datetime. Tests pass a fake clock so
        # results that depend on "today" (streaks, past dates) are predictable.
        self.clock = clock or datetime.now

    def now_text(self):
        """Current time as 'YYYY-MM-DD HH:MM:SS' (the format stored in the DB)."""
        return self.clock().strftime("%Y-%m-%d %H:%M:%S")

    def today(self):
        return self.clock().date()


class Services:
    """Container that creates one instance of each service (dependency injection)."""

    def __init__(self, db, clock=None):
        # Imports are inside __init__ to keep this package's import order simple.
        from calmora.core.services.auth_service import AuthService
        from calmora.core.services.mood_service import MoodService
        from calmora.core.services.goal_service import GoalService
        from calmora.core.services.survey_service import SurveyService
        from calmora.core.services.journal_service import JournalService
        from calmora.core.services.booking_service import BookingService
        from calmora.core.services.chat_service import ChatService
        from calmora.core.services.content_service import ContentService
        from calmora.core.services.emergency_service import EmergencyService
        from calmora.core.services.home_service import HomeService

        self.db = db
        self.auth = AuthService(db, clock)
        self.mood = MoodService(db, clock)
        self.goals = GoalService(db, clock)
        self.survey = SurveyService(db, clock)
        self.journal = JournalService(db, clock)
        self.booking = BookingService(db, clock)
        self.chat = ChatService(db, clock)
        self.content = ContentService(db, clock)
        self.emergency = EmergencyService(db, clock)
        self.home = HomeService(self)
