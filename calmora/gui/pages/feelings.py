"""
feelings.py - "Explore your feelings" page
==========================================

Handover, HomePage: "Main sidebar; positive/negative feelings and quick routes."
The two feelings cards on the Overview open this page (inside the normal
sidebar/router - no separate window):
    "Explore your feelings"  -> kind="negative"
    "Capture a moment"       -> kind="positive"

There is no Figma frame for it, so it is built from the same Figma pieces as
the other pages (layout.py):

    "← Back to overview"   (at the top of the page header - BasePage.back_link)
    hero      green, 32 px padding: eyebrow, 28 px title, 16 px line
    row       left 584 wide: "How are you feeling?" + Negative/Positive switch,
                             9 feeling tiles (3 x 3, 80 tall, radius 20)
              right 360 wide: the chosen feeling - what it can feel like,
                             things to try, "Write about it" / "Log my mood",
                             and the emergency route for difficult feelings

The words and tips come from home_service.py (feeling_guide), which keeps the
lists and self-care tips from the original homepage.py prototype.
"""

import customtkinter as ctk

from calmora.core.services.home_service import NEGATIVE_FEELINGS, POSITIVE_FEELINGS, feeling_guide
from calmora.gui import layout as L
from calmora.gui import theme as T
from calmora.gui import widgets as W
from calmora.gui.app import BasePage

TILE_HEIGHT = 80
TILE_GAP = 12
ROW_HEIGHT = 462           # the two cards: hero 152 + gap 24 + 462 = 638 of the 644 available

TEXT = {
    "negative": dict(title="Explore your feelings", eyebrow="01  /  Understand",
                     hero="It's okay to have these feelings. You're not alone.",
                     line="Naming a feeling is a first step. Pick the word that fits best - there's no wrong answer.",
                     tone=T.ROSE),         # soft red for difficult feelings
    "positive": dict(title="Capture a good moment", eyebrow="02  /  Appreciate",
                     hero="Celebrate the moments that feel good.",
                     line="Noticing good feelings helps you find them again. What would you like to carry into tomorrow?",
                     tone=T.GREEN),        # green for good feelings
}


class FeelingsPage(BasePage):
    nav_key = "home"                       # keeps "Overview" highlighted in the sidebar

    def page_title(self):
        return TEXT[self.route_kwargs.get("kind", "negative")]["title"]

    def back_link(self):
        return "Back to overview", lambda: self.app.show("home")

    def build(self, kind="negative", feeling=None):
        self.kind = kind if kind in TEXT else "negative"
        words = TEXT[self.kind]
        self.tiles = {}

        L.hero(self.body, words["eyebrow"], words["hero"], words["line"], height=152).pack(fill="x")

        row, (picker, self.detail) = L.card_row(self.body, (584, 360), ROW_HEIGHT, (T.SURFACE, T.SURFACE),
                                                "feelings", grow=True)
        row.pack(fill="x", pady=(L.GAP, 0))

        # ---- left: title + switch, then the 3 x 3 tiles ---------------------------------
        header = ctk.CTkFrame(picker, fg_color="transparent")
        header.pack(fill="x", padx=L.PAD, pady=(28, 0))
        L.label(header, "How are you feeling?", 20, T.TEXT, "bold", 26).pack(side="left")
        for other, name in (("positive", "Positive"), ("negative", "Negative")):     # packed right-to-left
            active = other == self.kind
            ctk.CTkButton(header, text=name, width=92, height=32, corner_radius=16,
                          fg_color=T.PRIMARY if active else T.FIELD, hover_color=T.PRIMARY_HOVER if active else T.BORDER,
                          text_color=T.ON_PRIMARY if active else T.TEXT, font=T.font(13, "bold"),
                          command=lambda o=other: self.app.show("feelings", kind=o)).pack(side="right", padx=(8, 0))

        grid = ctk.CTkFrame(picker, fg_color="transparent")
        grid.pack(fill="x", padx=L.PAD, pady=(20, 0))
        k = T.scale(picker)
        for column in range(3):
            if column:
                grid.grid_columnconfigure(2 * column - 1, minsize=int(TILE_GAP * k), weight=0)
            grid.grid_columnconfigure(2 * column, weight=1, uniform="feeling")
        feelings = NEGATIVE_FEELINGS if self.kind == "negative" else POSITIVE_FEELINGS
        for index, name in enumerate(feelings):
            row_number, column = divmod(index, 3)
            tile = ctk.CTkFrame(grid, fg_color=words["tone"], corner_radius=20, height=TILE_HEIGHT, width=10,
                                border_width=0, border_color=T.PRIMARY)
            tile.grid(row=row_number, column=2 * column, sticky="ew", pady=(0 if row_number == 0 else TILE_GAP, 0))
            tile.pack_propagate(False)
            text = L.label(tile, name, 15, T.TEXT, "bold", 20)
            text.pack(fill="x", padx=18, pady=(30, 0))
            W.make_clickable(tile, lambda n=name: self.choose(n))
            self.tiles[name] = (tile, text)
        L.label(picker, "Feelings change. Coming back to this later can show you how far you've come.", 13,
                T.MUTED, height=17).pack(fill="x", padx=L.PAD, pady=(18, L.PAD))

        self.choose(feeling if feeling in feelings else None)

    # ------------------------------------------------------------------ right card
    def choose(self, name):
        """Highlight the chosen tile and show its guide on the right."""
        for feeling, (tile, text) in self.tiles.items():
            chosen = feeling == name
            tile.configure(border_width=2 if chosen else 0)
            text.configure(font=T.font(15, "bold" if chosen else "normal"))
        self.route_kwargs["feeling"] = name          # so a refresh (zoom, theme) keeps the choice
        card = self.detail
        W.clear(card)
        if name is None:
            L.label(card, "YOUR FEELING", 11, T.PRIMARY, "bold", 15).pack(fill="x", padx=L.PAD, pady=(28, 0))
            L.label(card, "Choose a feeling", 28, T.TEXT, "bold", 36).pack(fill="x", padx=L.PAD, pady=(10, 0))
            self._wrapped(card, "Pick one on the left to see what it can feel like and a few gentle "
                                "things to try.", 15, T.MUTED, 12)
            self._emergency(card, urgent=False)
            return

        guide = feeling_guide(name)
        L.label(card, "WHAT IT CAN FEEL LIKE" if guide.negative else "HOLD ON TO IT", 11, T.PRIMARY, "bold",
                15).pack(fill="x", padx=L.PAD, pady=(28, 0))
        L.label(card, name, 28, T.TEXT, "bold", 36).pack(fill="x", padx=L.PAD, pady=(10, 0))
        self._wrapped(card, guide.feels_like, 15, T.MUTED, 12)
        L.label(card, "Things to try", 14, T.TEXT, "bold", 19).pack(fill="x", padx=L.PAD, pady=(16, 0))
        self._wrapped(card, guide.things_to_try, 14, T.BODY, 6)

        # Bottom of the card (packed bottom-up): emergency route, then the two buttons
        self._emergency(card, guide.urgent)
        buttons = L.two_columns(card)
        buttons.pack(side="bottom", fill="x", padx=L.PAD, pady=(16, 0))
        title = f"Feeling {name.lower()}" if guide.negative else f"A good moment - {name.lower()}"
        L.figma_button(buttons, "Write about it", lambda: self.app.show("journal", new_title=title),
                       primary=False, align="center").grid(row=0, column=0, sticky="ew")
        L.figma_button(buttons, "Log my mood", lambda: self.app.show("mood"), align="center").grid(
            row=0, column=2, sticky="ew")

    def _wrapped(self, card, value, size, colour, gap):
        line = L.label(card, value, size, colour)
        line.pack(fill="x", padx=L.PAD, pady=(gap, 0))
        W.auto_wrap(line, card, minus=2 * L.PAD)

    def _emergency(self, card, urgent):
        """The route to human help. For 'Hopeless' it is a highlighted box, otherwise a small link."""
        if urgent:
            box = ctk.CTkFrame(card, fg_color=T.ROSE, corner_radius=12)
            box.pack(side="bottom", fill="x", padx=L.PAD, pady=(12, L.PAD))
            line = L.label(box, "If you feel hopeless or unsafe, please reach out to someone now.", 13, T.TEXT)
            line.pack(fill="x", padx=14, pady=(12, 0))
            W.auto_wrap(line, box, minus=28)
            W.link_button(box, "Emergency assistance  →", lambda: self.app.show("emergency"), T.DANGER, 13).pack(
                anchor="w", padx=12, pady=(2, 10))
        else:
            W.link_button(card, "If feelings become too much: Emergency assistance  →",
                          lambda: self.app.show("emergency"), T.DANGER, 12).pack(
                side="bottom", anchor="w", padx=L.PAD - 2, pady=(10, L.PAD))
