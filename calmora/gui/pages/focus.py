"""
focus.py - "Focus & calm" hub
=============================
The Figma includes optional tools (Pomodoro, Music, Games, Worry Time, Sprint
Tool, Exposure Hierarchy). The handover marks these as STRETCH goals to build
only after the core features, so for now each one has a card marked
"Coming soon".

There is no Figma frame for this hub itself, so it uses the card style of the
Figma hub "Relax and play" (Games Home Page):
    2 columns of 472 x 196 cards, 24 px apart, pastel fills (green / peach / lilac)
    eyebrow "01 / WORD · WORD" 11 px green, title 24 px, line 15 px, link 13 px
Three rows of 196 + two 24 px gaps fill the body from y=148 to y=784.
"""

from calmora.gui import layout as L
from calmora.gui import theme as T
from calmora.gui.app import BasePage

# (name, eyebrow words, one-line description, card colour) - order follows the Figma colour pattern
OPTIONAL_TOOLS = [
    ("Pomodoro", "Focus · break", "A focus timer with short breaks.", T.GREEN),
    ("Music", "Listen · settle", "Calming tracks and background sound.", T.PEACH),
    ("Games", "Play · unwind", "Bubble breathing, mandala colouring, memory match and more.", T.LILAC),
    ("Worry Time", "Pause · plan", "Schedule a short, set time to think about worries.", T.GREEN),
    ("Sprint Tool", "Plan · do", "Plan focused work sprints.", T.PEACH),
    ("Exposure Hierarchy", "Step · by step", "Needs suitable professional review before release.", T.LILAC),
]
CARD_HEIGHT = 196


class FocusPage(BasePage):
    nav_key = "focus"

    def page_title(self):
        return "Focus & calm"

    def build(self):
        for start in range(0, len(OPTIONAL_TOOLS), 2):
            pair = OPTIONAL_TOOLS[start:start + 2]
            row, cards = L.card_row(self.body, (472,) * len(pair), CARD_HEIGHT, [tone for *_, tone in pair],
                                    f"focus{start}")
            row.pack(fill="x", pady=(0 if start == 0 else L.GAP, 0))
            for offset, (card, (name, words, blurb, _tone)) in enumerate(zip(cards, pair)):
                number = start + offset + 1
                L.label(card, f"{number:02d}  /  {words.upper()}", 11, T.PRIMARY, "bold", 15).pack(
                    fill="x", padx=L.PAD, pady=(28, 0))
                L.label(card, name, 24, T.TEXT, "bold", 31).pack(fill="x", padx=L.PAD, pady=(10, 0))
                L.label(card, blurb, 15, T.MUTED, height=20).pack(fill="x", padx=L.PAD, pady=(12, 0))
                # Figma has "Start activity ->" here; these tools are not built yet.
                L.label(card, "Coming soon", 13, T.PRIMARY, "bold", 17).pack(fill="x", padx=L.PAD, pady=(14, 0))
