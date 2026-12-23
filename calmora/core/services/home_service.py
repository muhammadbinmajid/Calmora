"""
home_service.py - Data for the Home / Overview page
===================================================

FEATURE: HomePage   (Figma: "A little space for your mind")
A-LEVEL CONCEPT: dynamic generation of objects from user-specific data (OOP)

summary_cards() builds a list of SummaryCard objects from the user's OWN data
(today's mood, task progress, next appointment, latest survey). The Home page
loops over this list and creates one card widget per object - so what appears
depends on the user, rather than being a fixed, hard-coded screen.

The feelings lists and self-care tips are kept from the original homepage.py.
"""

from dataclasses import dataclass

from calmora.core.services.mood_service import MOODS


@dataclass
class SummaryCard:
    """One dynamically generated card on the Home page."""
    eyebrow: str        # small label, e.g. "TODAY"
    title: str          # big text, e.g. "Feeling Good"
    detail: str         # one-line explanation
    route: str          # page to open when the card is clicked
    tone: str           # colour family: green / peach / lilac / sand


# Kept from the original homepage.py (with its self-care tips).
NEGATIVE_FEELINGS = ["Scared", "Numb", "Sad", "Low", "Anxious", "Overwhelmed", "Lonely", "Angry", "Hopeless"]
POSITIVE_FEELINGS = ["Happy", "Relieved", "Calm", "Hopeful", "Grateful", "Content", "Excited", "Proud", "Motivated"]
SELF_CARE = {
    "Anxious": "Persistent worry, restlessness, rapid heartbeat, difficulty concentrating.\n"
               "Try: deep breathing, less caffeine, grounding (5-4-3-2-1).",
    "Stress": "Overwhelm, irritability, headaches, difficulty focusing.\n"
              "Try: progressive muscle relaxation, time management, mindfulness.",
    "Burnout": "Emotional exhaustion, detachment, reduced sense of accomplishment.\n"
               "Try: firm boundaries, regular breaks, reconnecting with meaningful activities.",
    "Low mood": "Persistent sadness, loss of interest, tiredness, changes in sleep or appetite.\n"
                "Try: gentle activity, social connection, a consistent sleep routine.",
    "Loneliness": "Feeling disconnected or unsupported even around other people.\n"
                  "Try: reaching out to someone you trust, joining shared activities.",
    "Anger": "Strong frustration, tension, difficulty calming down.\n"
             "Try: stepping away briefly, slow breathing, expressing feelings calmly.",
}


# Which self-care topic above fits each negative feeling (from the original prototype's dialog).
FEELING_TOPIC = {"Scared": "Anxious", "Anxious": "Anxious", "Overwhelmed": "Stress", "Numb": "Burnout",
                 "Sad": "Low mood", "Low": "Low mood", "Hopeless": "Low mood", "Lonely": "Loneliness",
                 "Angry": "Anger"}

# A short, non-clinical line for each positive feeling (what it can feel like).
POSITIVE_NOTES = {
    "Happy": "A lightness or warmth - things feel a little easier today.",
    "Relieved": "Tension letting go after something you were worried about has passed.",
    "Calm": "A settled, steady feeling - your thoughts have room to slow down.",
    "Hopeful": "A sense that things can get better, even if they are not there yet.",
    "Grateful": "Noticing something or someone that made your day better.",
    "Content": "Feeling that right now is enough, without needing more.",
    "Excited": "Energy and anticipation about something coming up.",
    "Proud": "Recognising something you did, big or small, and that it mattered.",
    "Motivated": "Wanting to start, move forward, or take the next step.",
}
POSITIVE_TRY = ("Notice it, name it, and let yourself enjoy it. Write down what helped - "
                "it is something you can come back to on harder days.")


@dataclass
class FeelingGuide:
    """What the Feelings page shows for one feeling."""
    feeling: str
    negative: bool
    feels_like: str     # what it can feel like
    things_to_try: str  # gentle suggestions
    urgent: bool        # True -> show the emergency route prominently (e.g. "Hopeless")


def feeling_guide(feeling):
    """
    Look up the guide for a feeling from NEGATIVE_FEELINGS or POSITIVE_FEELINGS.
    Negative feelings use the self-care topic texts ("signs\nTry: ideas"), split
    into the two parts. Raises KeyError for an unknown feeling.
    """
    if feeling in POSITIVE_FEELINGS:
        return FeelingGuide(feeling, False, POSITIVE_NOTES[feeling], POSITIVE_TRY, False)
    if feeling not in NEGATIVE_FEELINGS:
        raise KeyError(feeling)
    signs, _, tries = SELF_CARE[FEELING_TOPIC[feeling]].partition("\nTry: ")
    return FeelingGuide(feeling, True, signs, tries[:1].upper() + tries[1:], feeling == "Hopeless")


class HomeService:
    """Uses the other services (it holds no database code of its own)."""

    def __init__(self, services):
        self.services = services

    def summary_cards(self, session):
        """Create SummaryCard objects from the logged-in user's data."""
        s = self.services
        cards = []

        today = s.mood.today_entry(session)
        streak = s.mood.streak(session)
        if today:
            cards.append(SummaryCard("TODAY", f"Feeling {MOODS[today['mood']].lower()}",
                                     f"Check-in streak: {streak} day(s)", "mood", "green"))
        else:
            cards.append(SummaryCard("TODAY", "How are you?", "You haven't checked in yet today.",
                                     "mood", "green"))

        percent, done, total = s.goals.progress(session)
        cards.append(SummaryCard("GOALS", f"{percent}% complete",
                                 f"{done} of {total} task(s) done" if total else "Add your first small goal.",
                                 "goals", "peach"))

        upcoming, _past = s.booking.list_own(session)
        if upcoming:
            nxt = upcoming[0]
            cards.append(SummaryCard("NEXT SESSION", nxt["professional_name"],
                                     nxt["start_at"].replace(" ", " at "), "booking_view", "lilac"))
        else:
            cards.append(SummaryCard("SUPPORT", "No sessions booked",
                                     "Talking to someone can help.", "booking", "lilac"))

        survey = s.survey.history_summary(session)
        if survey["taken"]:
            cards.append(SummaryCard("SURVEY", f"{survey['taken']} check-in(s)",
                                     f"Average reflection score {survey['average']}%", "survey", "sand"))
        else:
            cards.append(SummaryCard("SURVEY", "Not started", "A starting point, not a diagnosis.",
                                     "survey", "sand"))
        return cards
