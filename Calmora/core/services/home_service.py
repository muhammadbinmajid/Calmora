from dataclasses import dataclass

from calmora.core.services.mood_service import MOODS


@dataclass
class SummaryCard:
    eyebrow: str
    title: str
    detail: str
    route: str
    tone: str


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


FEELING_TOPIC = {"Scared": "Anxious", "Anxious": "Anxious", "Overwhelmed": "Stress", "Numb": "Burnout",
                 "Sad": "Low mood", "Low": "Low mood", "Hopeless": "Low mood", "Lonely": "Loneliness",
                 "Angry": "Anger"}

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
    feeling: str
    negative: bool
    feels_like: str
    things_to_try: str
    urgent: bool


def feeling_guide(feeling):
    if feeling in POSITIVE_FEELINGS:
        return FeelingGuide(feeling, False, POSITIVE_NOTES[feeling], POSITIVE_TRY, False)
    if feeling not in NEGATIVE_FEELINGS:
        raise KeyError(feeling)
    signs, _, tries = SELF_CARE[FEELING_TOPIC[feeling]].partition("\nTry: ")
    return FeelingGuide(feeling, True, signs, tries[:1].upper() + tries[1:], feeling == "Hopeless")


class HomeService:
    def __init__(self, services):
        self.services = services

    def summary_cards(self, session):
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
