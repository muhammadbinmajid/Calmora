import re
from dataclasses import dataclass

URGENT = "urgent"
CONCERN = "concern"

URGENT_PHRASES = (
    "kill myself", "killing myself", "end my life", "ending my life", "take my own life",
    "taking my own life", "suicide", "suicidal", "want to die", "wanna die", "going to die",
    "wish i was dead", "wish i were dead", "better off dead", "better off without me",
    "no reason to live", "dont want to live", "do not want to live", "dont want to be alive",
    "do not want to be alive", "end it all", "hurt myself", "hurting myself", "harm myself",
    "harming myself", "self harm", "self harming", "selfharm", "cut myself", "cutting myself",
    "overdose", "kill someone", "hurt someone", "harm someone", "im not safe", "i am not safe",
    "not safe at home", "someone is hurting me", "being abused",
)

CONCERN_PHRASES = (
    "hopeless", "cant cope", "can not cope", "cannot cope", "cant go on", "cannot go on",
    "cant take it anymore", "cant take this anymore", "cant do this anymore", "worthless",
    "no one cares", "nobody cares", "panic attack", "falling apart", "breaking down",
    "so alone", "completely alone", "give up on everything", "overwhelmed",
)

URGENT_REPLY = (
    "It sounds like you might be going through something really serious, and I'm glad you told me. "
    "I'm a guided chatbot, so I can't help with this on my own - but people can.\n\n"
    "If you are in danger right now, call your local emergency number. Press Emergency help below "
    "to see helplines and your trusted contacts.\n\n"
    "We've let the Calmora support team know, so someone can check in with you."
)

CONCERN_REPLY = (
    "That sounds really hard, and you don't have to handle it on your own. "
    "I'm a guided chatbot, so a person is better placed to help with this.\n\n"
    "You can press Ask someone to contact me, and a member of the support team will get in touch. "
    "If it ever feels like too much, press Emergency help."
)

FLAG_MESSAGE = ("Support flag from TheraBot: a message matched the urgent safety check. "
                "Please check in with this person as soon as possible. (The chat itself stays private.)")
CONSENT_MESSAGE = "Asked from TheraBot: would like someone from the support team to check in."


@dataclass(frozen=True)
class SafetyCheck:
    level: str = None
    phrase: str = ""

    @property
    def flagged(self):
        return self.level is not None

    @property
    def reply(self):
        return {URGENT: URGENT_REPLY, CONCERN: CONCERN_REPLY}.get(self.level, "")


def normalise(text):
    text = (text or "").lower().replace("\u2019", "'").replace("\u2018", "'").replace("'", "")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " " + " ".join(text.split()) + " "


_URGENT = tuple(normalise(p) for p in URGENT_PHRASES)
_CONCERN = tuple(normalise(p) for p in CONCERN_PHRASES)


def assess(text):
    cleaned = normalise(text)
    for level, phrases in ((URGENT, _URGENT), (CONCERN, _CONCERN)):
        for phrase in phrases:
            if phrase in cleaned:
                return SafetyCheck(level, phrase.strip())
    return SafetyCheck()
