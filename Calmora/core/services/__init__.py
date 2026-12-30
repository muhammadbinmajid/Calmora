from datetime import datetime


class BaseService:
    def __init__(self, db, clock=None):
        self.db = db
        self.clock = clock or datetime.now

    def now_text(self):
        return self.clock().strftime("%Y-%m-%d %H:%M:%S")

    def today(self):
        return self.clock().date()


class Services:
    def __init__(self, db, clock=None):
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
