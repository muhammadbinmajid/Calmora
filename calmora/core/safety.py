"""
safety.py - TheraBot's safety check for concerning messages
===========================================================

REQUIREMENTS: FR09 / objective C3 - "activate the defined support flow for
concerning input rather than treating it as an ordinary chat", and FR21 / J2
"support flags".

WHY THIS RUNS INSIDE CALMORA (not in Landbot)
    TheraBot is a GUIDED chatbot: it follows buttons and cannot understand
    typed sentences. So Calmora reads every typed message itself BEFORE it is
    sent. A concerning message is never passed to the bot as ordinary chat.

THE DEFINED SUPPORT FLOW (two levels)
    URGENT  - words about suicide, self-harm, wanting to die, harming someone
              else, or not being safe.
              -> the message is NOT sent to Landbot
              -> TheraBot shows a support message with the Emergency help button
              -> a SUPPORT FLAG is put at the FRONT of the staff follow-up queue
                 (priority 1), so a professional checks in with the person.
                 The person is told this has happened (honesty).
    CONCERN - words about being overwhelmed, hopeless, panicking...
              -> the message is NOT sent to Landbot
              -> TheraBot shows a gentler support message with Emergency help and
                 "Ask someone to contact me" (the person CHOOSES whether staff
                 are told - no automatic flag, because nothing suggests danger).
    NONE    - an ordinary message: sent to Landbot as usual.

HOW THE MATCHING WORKS (A-level: string handling / linear search)
    1. normalise(): lower case, curly quotes -> straight, apostrophes removed
       ("can't" -> "cant", "I'm" -> "im"), every other symbol -> a space,
       repeated spaces -> one. "Self-harm!!" becomes "self harm".
    2. Each phrase is normalised the same way, then looked for as WHOLE WORDS:
       " kill myself " in " i want to kill myself today "  (the spaces around
       both stop "skill myself" or "overdosed" partial matches being missed or
       mixed up - e.g. "therapist" does not contain the word "rapist").
    3. Urgent phrases are checked first; the first match decides the level.

LIMITS (stated honestly for the evaluation)
    Keyword matching can't understand context: "my essay on suicide prevention"
    is treated as urgent. That is deliberate - for safety it is better to show
    support to someone who didn't need it than to miss someone who did.
    The phrase lists are data (below), so they can be reviewed by a
    professional and extended without changing the program logic (NFR10).
"""

import re
from dataclasses import dataclass

URGENT = "urgent"
CONCERN = "concern"

# Risk to life or safety. Reviewed list - add phrases here, not in the code below.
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

# Distress without a clear risk to life.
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

# Shown to staff in the follow-up queue. It names the level, NOT the person's
# words: the chat itself stays private to its owner (NFR06).
FLAG_MESSAGE = ("Support flag from TheraBot: a message matched the urgent safety check. "
                "Please check in with this person as soon as possible. (The chat itself stays private.)")
CONSENT_MESSAGE = "Asked from TheraBot: would like someone from the support team to check in."


@dataclass(frozen=True)
class SafetyCheck:
    level: str = None          # URGENT, CONCERN or None
    phrase: str = ""           # the phrase that matched (for tests and the developer, never shown to staff)

    @property
    def flagged(self):
        return self.level is not None

    @property
    def reply(self):
        return {URGENT: URGENT_REPLY, CONCERN: CONCERN_REPLY}.get(self.level, "")


def normalise(text):
    """Lower case, apostrophes removed, other symbols -> spaces, single spaces."""
    text = (text or "").lower().replace("\u2019", "'").replace("\u2018", "'").replace("'", "")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " " + " ".join(text.split()) + " "        # padded, so every phrase can be matched as whole words


_URGENT = tuple(normalise(p) for p in URGENT_PHRASES)
_CONCERN = tuple(normalise(p) for p in CONCERN_PHRASES)


def assess(text):
    """Return a SafetyCheck for one message (urgent phrases are checked first)."""
    cleaned = normalise(text)
    for level, phrases in ((URGENT, _URGENT), (CONCERN, _CONCERN)):
        for phrase in phrases:                       # linear search through the phrase list
            if phrase in cleaned:
                return SafetyCheck(level, phrase.strip())
    return SafetyCheck()
