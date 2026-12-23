"""
home.py - Overview / HomePage   (Figma: "A little space for your mind")
=======================================================================

Matches the Figma frame: hero card, two feelings cards, symptoms card.
(The user-specific summary cards built by HomeService.summary_cards() are not
shown here, because the Figma has no place for them; the service and its
tests remain, so they can be shown elsewhere if wanted.)

The two feelings cards open the Feelings page (pages/feelings.py), which keeps
the feelings lists and self-care tips from the original homepage.py prototype.
"""

import customtkinter as ctk

from calmora.gui import theme as T
from calmora.gui import widgets as W
from calmora.gui.app import BasePage


class HomePage(BasePage):
    """
    Figma "HomePage" (content area starts 40 px right of the sidebar, 968 px wide):
        hero card            y=148   968 x 168  (W.HeroCard: gradient, rings, sprout)
        feelings cards       y=340   472 x 188 each, 24 px apart (W.FeatureCard)
        symptoms card        y=558   968 x 232, two columns + divider, waves
    The cards are canvases (gradients/blobs can't sit behind CTk widgets), so
    their padding is multiplied by k (zoom): Tk doesn't scale canvas padding itself.
    """
    nav_key = "home"

    def page_title(self):
        return "A little space for your mind"

    def build(self):
        k = T.scale(self)
        body = self.body
        app = self.app

        W.HeroCard(body, "Mental health", "Your feelings deserve a little attention.",
                   "Notice how you're doing, find support, and take one small step for yourself.",
                   ("Start with a mood check-in", lambda: app.show("mood")),
                   ("Explore your toolkit  →", lambda: app.show("resources"))).pack(fill="x", pady=(0, int(24 * k)))

        # --- feelings cards ----------------------------------------------------------
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", pady=(0, 24))
        row.grid_columnconfigure((0, 1), weight=1, uniform="feel")
        # Soft red for difficult feelings, green for good ones (same as the Feelings page)
        W.FeatureCard(row, "rose", "cloud", "01  /  Understand", "Negative feelings",
                      "Some days feel heavier than others. Give yourself space to notice what's coming up.",
                      "Explore your feelings  ↗", lambda: app.show("feelings", kind="negative")).grid(
            row=0, column=0, sticky="ew", padx=(0, int(12 * k)))
        W.FeatureCard(row, "green", "sun", "02  /  Appreciate", "Positive feelings",
                      "Pause with the moments that feel good. What would you like to carry into tomorrow?",
                      "Capture a moment  ↗", lambda: app.show("feelings", kind="positive")).grid(
            row=0, column=1, sticky="ew", padx=(int(12 * k), 0))

        # --- symptoms card (Figma 968 x 232) -------------------------------------------
        symptoms = W.Card(body, height=232)
        symptoms.pack_propagate(False)
        symptoms.pack(fill="x")
        W.Wave(symptoms, 76, rounded=True).pack(side="bottom", fill="x")
        W.heading(symptoms, "Symptoms", 22, serif=True).pack(fill="x", padx=24, pady=(22, 0))
        columns = ctk.CTkFrame(symptoms, fg_color="transparent")
        columns.pack(fill="x", padx=24, pady=(10, 0))
        columns.grid_columnconfigure((0, 2), weight=1, uniform="symptoms")
        ctk.CTkFrame(columns, fg_color=T.BORDER, width=1, height=78).grid(row=0, column=1, padx=12, sticky="ns")
        for column, (title, blurb, route) in zip((0, 2), (
                ("Notice the patterns", "Use your journal and mood tracker to reflect on changes over time.", "mood"),
                ("Find your next step", "A well-being survey can be a starting point for a conversation.", "survey"))):
            cell = ctk.CTkFrame(columns, fg_color="transparent")
            cell.grid(row=0, column=column, sticky="nsew")
            W.text(cell, title, 16, T.TEXT, weight="bold").pack(fill="x")
            blurb_label = W.text(cell, blurb, 14, T.BODY, wraplength=440)
            blurb_label.pack(fill="x", pady=(6, 6))
            W.auto_wrap(blurb_label, symptoms, minus=24 + 13, fraction=0.5)
            W.link_button(cell, "Learn more  →", lambda r=route: app.show(r), size=14).pack(anchor="w")
