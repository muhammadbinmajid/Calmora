"""
survey.py - Well-being survey: overview, questions, result
==========================================================
Figma: "Your well-being survey" and "Your well-being check-in".

SurveyPage          hero "Start New" + Progress card (aggregate history) + "Go at your pace"
SurveyQuestionsPage every question with a 1-4 scale; Submit is rejected until all are answered
SurveyResultPage    percentage + gentle reflection + "not a diagnosis" + routes to support
"""

import customtkinter as ctk

from calmora.core.permissions import ValidationError
from calmora.core.security import to_display_date
from calmora.core.services.survey_service import SCALE
from calmora.gui import theme as T
from calmora.gui import layout as L
from calmora.gui import widgets as W
from calmora.gui.app import BasePage


class SurveyPage(BasePage):
    """
    Figma "Your well-being survey" (body starts y=148, 968 wide):
        hero      y=148  968 x 232  green, 32 px padding: eyebrow, 28 px title, 16 px text, Start New (46 tall)
        progress  y=404  616 x 388  white, waves along the bottom
        pace      y=404  328 x 388  lilac
    The bottom row is AT LEAST 388 tall; it grows if your results need more room.
    """
    nav_key = "survey"

    def page_title(self):
        return "Your well-being survey"

    def build(self):
        body = self.body
        hero = L.hero(body, "Well-being survey", "A moment to understand how you're doing.",
                      "Answer honestly and at your own pace. This survey is a starting point, not a diagnosis.",
                      height=232)
        hero.pack(fill="x")
        L.figma_button(hero, "Start New", lambda: self.app.show("survey_questions")).pack(
            fill="x", padx=L.HERO_PAD, pady=(14, 0))

        row, (progress, pace) = L.card_row(body, (616, 328), 388, (T.SURFACE, T.LILAC), "survey", grow=True)
        row.pack(fill="x", pady=(L.GAP, 0))
        self.draw_progress(progress)

        # "Go at your pace." - 22 px title, 16 px text, 14 px note (+ a safety link, not in the Figma)
        L.label(pace, "Go at your pace.", 22, T.TEXT, "bold", 29).pack(fill="x", padx=L.PAD, pady=(28, 0))
        for text_value, size, colour, gap in (
                ("Choose the answer that feels closest to your experience.", 16, T.MUTED, 12),
                ("If something brings up difficult feelings, pause and reach out for support.", 14, T.MUTED, 12)):
            line = L.label(pace, text_value, size, colour)
            line.pack(fill="x", padx=L.PAD, pady=(gap, 0))
            W.auto_wrap(line, pace, minus=2 * L.PAD)
        W.link_button(pace, "Emergency assistance  →", lambda: self.app.show("emergency"), T.DANGER, 13).pack(
            anchor="w", padx=L.PAD - 2, pady=(12, 0))

    def draw_progress(self, card):
        """
        Figma "Progress:" card: 20 px "Progress:", 28 px headline, 15 px text, then a
        pale box. With results it shows the SQL aggregates (average / highest /
        lowest), the lowest-scoring areas and links to recent results.
        """
        W.Wave(card, 50, rounded=True, radius=L.CARD_RADIUS).pack(side="bottom", fill="x")
        summary = self.s.survey.history_summary(self.session)
        L.label(card, "Progress:", 20, T.TEXT, "bold", 26).pack(fill="x", padx=L.PAD, pady=(26, 0))
        if not summary["taken"]:
            L.label(card, "Your story is still unfolding.", 28, T.TEXT, "bold", 36).pack(
                fill="x", padx=L.PAD, pady=(10, 0))
            line = L.label(card, "Complete a survey to begin building a picture of your well-being over time.",
                           15, T.MUTED)
            line.pack(fill="x", padx=L.PAD, pady=(8, 0))
            W.auto_wrap(line, card, minus=2 * L.PAD)
            empty = L.card(card, T.BG, 140)
            empty.pack(fill="x", padx=L.PAD, pady=(12, 0))
            L.label(empty, "No survey results yet", 18, T.TEXT, "bold", 24).pack(fill="x", padx=L.PAD, pady=(26, 0))
            L.label(empty, "Your completed check-ins will appear here.", 14, T.MUTED, height=19).pack(
                fill="x", padx=L.PAD, pady=(10, 0))
            return

        # HEIGHT BUDGET - everything must fit the Figma card (388 tall) so the page
        # doesn't scroll. Every label gets an explicit height (otherwise
        # CustomTkinter makes it at least 28 px). Running total in Figma px:
        #   "Progress:" 52 | headline 44 -> 96 | tiles 80 -> 176 | areas title 31 -> 207
        #   2 area lines 44 -> 251 | "Recent results" 31 -> 282 | links 34 -> 316 | waves 50 -> 366
        taken = summary["taken"]
        L.label(card, f"{taken} check-in{'s' if taken != 1 else ''} so far", 28, T.TEXT, "bold", 36).pack(
            fill="x", padx=L.PAD, pady=(8, 0))
        stats = ctk.CTkFrame(card, fg_color="transparent")
        stats.pack(fill="x", padx=L.PAD, pady=(12, 0))
        k = T.scale(card)
        for column, (name, value) in enumerate((("Average", summary["average"]), ("Highest", summary["best"]),
                                                ("Lowest", summary["lowest"]))):
            if column:
                stats.grid_columnconfigure(2 * column - 1, minsize=int(12 * k), weight=0)
            stats.grid_columnconfigure(2 * column, weight=1, uniform="stat")
            tile = L.card(stats, T.BG, 68)
            tile.grid(row=0, column=2 * column, sticky="ew")
            L.label(tile, name, 13, T.MUTED, height=17).pack(fill="x", padx=16, pady=(10, 0))
            L.label(tile, f"{value}%", 24, T.TEXT, "bold", 31).pack(fill="x", padx=16, pady=(2, 0))
        area_lines = 2
        if len(summary["by_month"]) > 1:                     # GROUP BY month aggregate
            months = "   ".join(f"{m}: {avg}% ({n})" for m, n, avg in summary["by_month"][-4:])
            L.label(card, "By month:  " + months, 13, T.MUTED, height=18).pack(fill="x", padx=L.PAD, pady=(10, 0))
            area_lines = 1                                   # keep within the height budget
        if summary["lowest_questions"]:
            L.label(card, "Areas that scored lowest on average", 14, T.TEXT, "bold", 19).pack(
                fill="x", padx=L.PAD, pady=(12, 0))
            for text_value, average in summary["lowest_questions"][:area_lines]:
                line = L.label(card, f"•  {text_value}  ({average} / 4)", 13, T.BODY, height=18)
                line.pack(fill="x", padx=L.PAD, pady=(4, 0))
                W.auto_wrap(line, card, minus=2 * L.PAD)
        L.label(card, "Recent results", 14, T.TEXT, "bold", 19).pack(fill="x", padx=L.PAD, pady=(12, 0))
        links = ctk.CTkFrame(card, fg_color="transparent")
        links.pack(fill="x", padx=L.PAD - 2, pady=(2, 8))
        for item in summary["recent"][:3]:
            when = to_display_date(item["submitted_at"][:10])          # DD-MM-YYYY
            W.link_button(links, f"{when}  ·  {item['percent']}%  →",
                          lambda i=item: self.app.show("survey_result", submission_id=i["id"]), size=13).pack(
                side="left", padx=(0, 18))


class SurveyQuestionsPage(BasePage):
    nav_key = "survey"

    def back_link(self):
        return "Back to survey", lambda: self.app.show("survey")

    def page_title(self):
        return "Your well-being check-in"

    def build(self):
        """
        Figma "Your well-being check-in": one white card, 24 px padding:
            "Answer Every Question" 22 px, 13 px line,
            one pale box per question (radius 20): 14 px bold question, small radio
            buttons in a row (13 px), then "Submit" (46 tall).
        """
        card = L.card(self.body)
        card.pack(fill="x")
        L.label(card, "Answer Every Question", 22, T.TEXT, "bold", 29).pack(fill="x", padx=L.PAD, pady=(28, 0))
        L.label(card, "Choose the response that fits your experience over the last two weeks.", 13, T.MUTED,
                height=17).pack(fill="x", padx=L.PAD, pady=(12, 8))
        self.questions = self.s.survey.get_questions()
        self.answers = {}
        self.blocks = {}
        for number, question in enumerate(self.questions, start=1):
            block = ctk.CTkFrame(card, fg_color=T.BG, corner_radius=20, border_color=T.DANGER)
            block.pack(fill="x", padx=L.PAD, pady=(8, 8))
            text = L.label(block, f"{number}.  {question['text']} *", 14, T.TEXT, "bold")
            text.pack(fill="x", padx=18, pady=(18, 8))
            W.auto_wrap(text, block, minus=36)
            options = ctk.CTkFrame(block, fg_color="transparent")
            options.pack(fill="x", padx=16, pady=(0, 18))
            variable = ctk.IntVar(value=0)
            self.answers[question["id"]] = variable
            for value, label in SCALE.items():
                ctk.CTkRadioButton(options, text=f"{value}  {label}", value=value, variable=variable,
                                   radiobutton_width=14, radiobutton_height=14, border_width_unchecked=2,
                                   border_width_checked=4, fg_color=T.PRIMARY, hover_color=T.PRIMARY_HOVER,
                                   border_color=T.MUTED, text_color=T.MUTED, font=T.font(13),
                                   command=lambda q=question["id"]: self._answered(q)).pack(
                    side="left", padx=(2, 22))
            self.blocks[question["id"]] = block
        L.figma_button(card, "Submit", self.submit).pack(fill="x", padx=L.PAD, pady=(8, L.PAD))

    def _answered(self, question_id):
        self.blocks[question_id].configure(border_width=0)

    def submit(self):
        answers = {qid: var.get() for qid, var in self.answers.items() if var.get()}
        try:
            submission_id, _percent = self.s.survey.submit(self.session, answers)
        except ValidationError as problem:
            for qid, block in self.blocks.items():              # outline every unanswered question
                block.configure(border_width=0 if qid in answers else 2, border_color=T.DANGER)
            W.error("Almost there", problem.first_message, self)
            return
        self.app.show("survey_result", submission_id=submission_id)


class SurveyResultPage(BasePage):
    nav_key = "survey"

    def back_link(self):
        return "Back to survey", lambda: self.app.show("survey")

    def page_title(self):
        return "Your reflection"

    def build(self, submission_id):
        result = self.s.survey.get_result(self.session, submission_id)
        top = W.Card(self.body, "green")
        top.pack(fill="x", pady=(0, T.GAP))
        when = f"{to_display_date(result['submitted_at'][:10])} {result['submitted_at'][11:16]}"   # DD-MM-YYYY
        W.eyebrow(top, f"Check-in · {when}").pack(fill="x", padx=24, pady=(22, 4))
        W.heading(top, f"{result['percent']}%", 40).pack(fill="x", padx=24)
        W.text(top, result["reflection"], 14, T.TEXT, wraplength=820).pack(fill="x", padx=24, pady=(4, 6))
        W.text(top, result["disclaimer"], 12, T.MUTED, wraplength=820).pack(fill="x", padx=24, pady=(0, 20))

        actions = ctk.CTkFrame(self.body, fg_color="transparent")
        actions.pack(fill="x", pady=(0, T.GAP))
        W.soft_button(actions, "Talk to a counsellor", lambda: self.app.show("booking")).pack(
            side="left", expand=True, fill="x", padx=(0, 6))
        W.primary_button(actions, "Need help now?", lambda: self.app.show("emergency")).pack(
            side="left", expand=True, fill="x", padx=(6, 0))

        answers = W.Card(self.body)
        answers.pack(fill="x")
        W.heading(answers, "Your answers", 18).pack(fill="x", padx=24, pady=(20, 8))
        for item in result["answers"]:
            W.text(answers, f"{item['position']}. {item['text']}  —  {SCALE[item['value']]}", 12,
                   wraplength=820).pack(fill="x", padx=24, pady=2)
        ctk.CTkFrame(answers, fg_color="transparent", height=16).pack()
