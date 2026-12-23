"""
mood.py - Mood Tracking page   (Figma: "How is your mood?")
===========================================================

LAYOUT (matches the Figma)
    [ Daily check-in: 5 mood tiles, short note, Continue ]   [ Your streak: Day N ]
                                                             [ All feelings are welcome ]
    [ Your mood over time: line chart, Mon..Sun ]            [ Your mood balance: bars ]

WHAT HAPPENS ON "Continue"
    MoodService.log_mood() validates and saves the entry, then PUSHES its id
    onto the undo stack. "Undo last check-in" POPs it (Last In, First Out).
"""

from tkinter import filedialog

import customtkinter as ctk

from calmora.core.permissions import ValidationError
from calmora.core.security import to_display_date
from calmora.core.services.mood_service import MOODS
from calmora.gui import theme as T
from calmora.gui import layout as L
from calmora.gui import widgets as W
from calmora.gui.app import BasePage


class MoodPage(BasePage):
    nav_key = "mood"
    DEFAULT_STATUS = "There is no right or wrong answer."

    def page_title(self):
        return "How is your mood?"

    def build(self):
        """
        Figma "How is your mood?" (body y=148):
            top row     check-in 672 x 402   |  streak 272 x 186 + welcome 272 x 192 (24 px apart)
            bottom row  mood over time 584 x 218 (waves)  |  mood balance 360 x 218 (lilac)
        The bottom row is at least 218 tall and grows when the chart / bars need room.
        """
        self.selected = None
        self.tiles = {}
        body = self.body

        top, (check, column) = L.card_row(body, (672, 272), 402, (T.SURFACE, None), "mood_top")
        top.pack(fill="x")

        # ---- daily check-in --------------------------------------------------------------
        L.label(check, "DAILY CHECK-IN", 11, T.PRIMARY, "bold", 15).pack(fill="x", padx=L.PAD, pady=(28, 0))
        self.feeling_label = L.label(check, "I am feeling ____", 28, T.TEXT, "bold", 36)
        self.feeling_label.pack(fill="x", padx=L.PAD, pady=(10, 0))
        # This line also shows "Saved..." / "Removed..." messages after Continue / Undo.
        self.status = L.label(check, self.DEFAULT_STATUS, 15, T.MUTED, height=20)
        self.status.pack(fill="x", padx=L.PAD, pady=(10, 0))

        # Five tiles 117 x 96, ~10 px apart, radius 20: face icon top-left, name under it.
        tiles = ctk.CTkFrame(check, fg_color="transparent")
        tiles.pack(fill="x", padx=L.PAD, pady=(10, 0))
        k = T.scale(check)
        for index, (value, name) in enumerate(MOODS.items()):
            if index:
                tiles.grid_columnconfigure(2 * index - 1, minsize=int(10 * k), weight=0)
            tiles.grid_columnconfigure(2 * index, weight=1, uniform="tile")
            tile = ctk.CTkFrame(tiles, fg_color=T.MOOD_TONES[value], corner_radius=20, height=96, width=10,
                                border_width=0, border_color=T.PRIMARY)
            tile.grid(row=0, column=2 * index, sticky="ew")
            tile.pack_propagate(False)
            ctk.CTkLabel(tile, text="", image=W.named_icon(f"face_{value}", 26, T.PRIMARY), width=26,
                         height=26).pack(anchor="w", padx=12, pady=(14, 0))
            L.label(tile, name, 13, T.TEXT, "bold", 17).pack(fill="x", padx=12, pady=(16, 0))
            W.make_clickable(tile, lambda v=value: self.select(v))
            self.tiles[value] = tile

        self.note = W.Field(check, "Short Note", "What's on your mind?")
        self.note.pack(fill="x", padx=L.PAD, pady=(15, 0))
        self.note.entry.bind("<Return>", lambda _e=None: self.submit())
        L.figma_button(check, "Continue  →", self.submit).pack(fill="x", padx=L.PAD, pady=(12, 0))

        # ---- streak + welcome (stacked in the right-hand column) ----------------------------
        streak = L.card(column, T.PEACH, 186)
        streak.pack(fill="x")
        L.label(streak, "YOUR STREAK", 11, T.MUTED, "bold", 15).pack(fill="x", padx=L.PAD, pady=(28, 0))
        self.streak_label = L.label(streak, "", 40, T.TEXT, "bold", 52)
        self.streak_label.pack(fill="x", padx=L.PAD, pady=(10, 0))
        L.label(streak, "A moment of reflection matters.", 14, T.MUTED, height=19).pack(fill="x", padx=L.PAD,
                                                                                        pady=(10, 0))
        welcome = L.card(column, T.GREEN)
        welcome.pack(fill="both", expand=True, pady=(L.GAP, 0))
        heading = L.label(welcome, "All feelings are welcome.", 22, T.TEXT, "bold")
        heading.pack(fill="x", padx=L.PAD, pady=(28, 0))
        W.auto_wrap(heading, welcome, minus=2 * L.PAD)
        line = L.label(welcome, "A check-in is about noticing, not judging.", 15, T.MUTED)
        line.pack(fill="x", padx=L.PAD, pady=(12, 0))
        W.auto_wrap(line, welcome, minus=2 * L.PAD)

        # ---- trend + balance ----------------------------------------------------------------
        bottom, (self.trend_card, self.balance_card) = L.card_row(
            body, (584, 360), 218, (T.SURFACE, T.LILAC), "mood_bottom", grow=True)
        bottom.pack(fill="x", pady=(L.GAP, 0))
        self.refresh()
        today = self.s.mood.today_entry(self.session)
        if today:
            self.select(today["mood"])
            self.status.configure(text="You've checked in today - you can add another.")

    # ------------------------------------------------------------------ actions
    def select(self, value):
        """Highlight the chosen tile and fill in 'I am feeling ___'."""
        self.selected = value
        for mood, tile in self.tiles.items():
            tile.configure(border_width=2 if mood == value else 0)
        self.feeling_label.configure(text=f"I am feeling {MOODS[value].lower()}")

    def submit(self):
        try:
            self.s.mood.log_mood(self.session, self.selected, self.note.get())
        except ValidationError as problem:
            W.show_validation(problem, {"note": self.note}, self)
            return
        self.note.set("")
        self.note.clear_error()
        self.status.configure(text=f"Saved: {MOODS[self.selected]}. Thank you for checking in.")
        self.refresh()

    def undo(self):
        removed = self.s.mood.undo_last(self.session)
        if removed is None:
            self.status.configure(text="Nothing to undo in this session.")
        else:
            self.status.configure(text=f"Removed your '{MOODS[removed['mood']]}' check-in.")
        self.refresh()

    # ------------------------------------------------------------------- redraw
    def refresh(self):
        streak = self.s.mood.streak(self.session)
        self.streak_label.configure(text=f"Day {streak}")

        # "Your mood over time": 20 px title (+ History / Undo links), 15 px line, chart or day names, waves
        card = self.trend_card
        W.clear(card)
        W.Wave(card, 44, rounded=True, radius=L.CARD_RADIUS).pack(side="bottom", fill="x")
        header = ctk.CTkFrame(card, fg_color="transparent")
        header.pack(fill="x", padx=L.PAD, pady=(28, 0))
        L.label(header, "Your mood over time", 20, T.TEXT, "bold", 26).pack(side="left")
        # Not in the Figma, moved here from the check-in card so that card keeps the Figma height:
        self.undo_button = W.link_button(header, "Undo last check-in", self.undo, T.MUTED, 13)
        self.undo_button.pack(side="right")
        W.link_button(header, "History", self.open_history, T.MUTED, 13).pack(side="right", padx=(0, 14))
        L.label(card, "Your check-ins will help you notice patterns.", 15, T.MUTED, height=20).pack(
            fill="x", padx=L.PAD, pady=(10, 0))
        trend = self.s.mood.week_trend(self.session)
        if any(value is not None for _day, value in trend):
            points = [(day.strftime("%a"), value) for day, value in trend]
            # The key sits at the bottom (above the waves) and the chart fills all the
            # height between: this card is as tall as "Your mood balance" beside it.
            L.label(card, "1 = Low  ·  5 = Calm", 12, T.MUTED).pack(side="bottom", fill="x", padx=L.PAD, pady=(2, 4))
            W.LineChart(card, points, height=110).pack(fill="both", expand=True, padx=L.PAD - 8, pady=(6, 0))
        else:
            L.label(card, "Mon     Tues     Wed     Thurs     Fri     Sat     Sun", 14, T.MUTED, height=19).pack(
                fill="x", padx=L.PAD, pady=(12, 0))
            L.label(card, "No mood history to display yet.", 13, T.MUTED, height=17).pack(
                fill="x", padx=L.PAD, pady=(12, 0))

        # "Your mood balance": 20 px title, 15 px line, one bar per mood + the average
        card = self.balance_card
        W.clear(card)
        L.label(card, "Your mood balance", 20, T.TEXT, "bold", 26).pack(fill="x", padx=L.PAD, pady=(28, 0))
        L.label(card, "Make room for every feeling. (last 30 days)", 15, T.MUTED, height=20).pack(
            fill="x", padx=L.PAD, pady=(10, 0))
        counts, average = self.s.mood.balance(self.session)
        total = sum(counts.values())
        if not total:
            L.label(card, "Your mood summary will appear here.", 13, T.MUTED, height=17).pack(
                fill="x", padx=L.PAD, pady=(12, 0))
            return
        for mood, count in counts.items():
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=L.PAD, pady=(8, 0))
            L.label(row, MOODS[mood], 13, T.BODY).pack(side="left")
            L.label(row, str(count), 13, T.TEXT, "bold").pack(side="right")
            bar = ctk.CTkProgressBar(card, height=8, corner_radius=4, fg_color=T.SURFACE, progress_color=T.PRIMARY)
            bar.set(count / total)
            bar.pack(fill="x", padx=L.PAD)
        L.label(card, f"Average mood: {average:.1f} / 5", 13, T.TEXT, "bold").pack(
            fill="x", padx=L.PAD, pady=(12, L.PAD))

    def open_history(self):
        MoodHistory(self)


class MoodHistory(W.Popup):
    """Recent check-ins with Export CSV and Clear all (kept from the original prototype)."""

    def __init__(self, page):
        super().__init__(page, "Mood history", 460, 480)
        self.page = page
        W.heading(self, "Recent check-ins", 18).pack(fill="x", padx=20, pady=(18, 8))
        listing = W.ScrollFrame(self, fg_color=T.FIELD, corner_radius=12)
        listing.pack(fill="both", expand=True, padx=20)
        entries = page.s.mood.history(page.session, 100)
        if not entries:
            W.text(listing, "No check-ins yet.", 12, T.MUTED).pack(fill="x", padx=10, pady=10)
        for entry in entries:
            when = f"{to_display_date(entry['created_at'][:10])} {entry['created_at'][11:16]}"    # DD-MM-YYYY HH:MM
            W.text(listing, f"{when}   {MOODS[entry['mood']]}"
                            + (f"\n      {entry['note']}" if entry["note"] else ""), 12, wraplength=380).pack(
                fill="x", padx=10, pady=4)
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(fill="x", padx=20, pady=14)
        W.soft_button(buttons, "Export CSV", self.export).pack(side="left", expand=True, fill="x", padx=(0, 4))
        W.soft_button(buttons, "Clear all", self.clear_all, tone=T.ROSE).pack(side="left", expand=True,
                                                                             fill="x", padx=(4, 0))

    def export(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                            initialfile="calmora_mood_history.csv",
                                            filetypes=[("CSV files", "*.csv")])
        if path:
            count = self.page.s.mood.export_csv(self.page.session, path)
            W.info("Exported", f"Saved {count} check-in(s).", self)

    def clear_all(self):
        if W.confirm("Clear history", "Delete ALL mood entries? This cannot be undone.", self):
            self.page.s.mood.clear_all(self.page.session)
            self.destroy()
            self.page.refresh()
