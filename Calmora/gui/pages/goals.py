from datetime import date

import customtkinter as ctk

from calmora.core.permissions import NotFound, ValidationError
from calmora.core.security import to_display_date
from calmora.gui import theme as T
from calmora.gui import widgets as W
from calmora.gui.layout import card_row, label, two_columns
from calmora.gui.layout import figma_button as _button
from calmora.gui.app import BasePage

RECURRENCE_LABELS = {"none": "Does not repeat", "daily": "Every day", "weekly": "Every week",
                     "monthly": "Every month"}
LABEL_TO_RECURRENCE = {label: key for key, label in RECURRENCE_LABELS.items()}

CARD_RADIUS = 20
PAD = 24
GAP = 24
TOP_HEIGHT = 180
BOTTOM_HEIGHT = 440
TOP_WIDTHS = (300, 220, 400)
BOTTOM_WIDTHS = (364, 580)
TASK_ROW_HEIGHT = 58
TASK_ROW_GAP = 12
TASK_ROW_RADIUS = 16
DAY_HEIGHT = 290
DAY_GAP = 6
DAY_RADIUS = 8
BUTTON_HEIGHT = 46
DAY_NAMES = ("Mon", "Tues", "Wed", "Thurs", "Fri", "Sat", "Sun")


class RecurrenceField(ctk.CTkFrame):
    OPTIONS = ("Every day", "Every week", "Every month")

    def __init__(self, parent, recurrence="none"):
        super().__init__(parent, fg_color="transparent", height=34)
        self.pack_propagate(False)
        self.check = ctk.CTkCheckBox(self, text="Recurring Task", command=self._toggled,
                                     font=T.font(14, "bold"), text_color=T.TEXT, fg_color=T.PRIMARY,
                                     hover_color=T.PRIMARY_HOVER, border_color=T.PRIMARY,
                                     checkbox_width=18, checkbox_height=18, corner_radius=5, border_width=2)
        self.check.pack(side="left")
        start = RECURRENCE_LABELS.get(recurrence, "Does not repeat")
        self.how_often = W.Select(self, list(self.OPTIONS), start if start in self.OPTIONS else "Every week",
                                  width=150, height=34, font_size=13)
        if recurrence in ("daily", "weekly", "monthly"):
            self.check.select()
            self.how_often.pack(side="left", padx=(16, 0))

    def _toggled(self):
        if self.check.get():
            self.how_often.pack(side="left", padx=(16, 0))
        else:
            self.how_often.pack_forget()

    def get(self):
        return self.how_often.get() if self.check.get() else RECURRENCE_LABELS["none"]

    def set_error(self, message):
        self.how_often.show_error(True)

    def clear_error(self):
        self.how_often.show_error(False)


class GoalsPage(BasePage):
    nav_key = "goals"
    TITLES = {"week": "Small steps, meaningful progress", "create": "Create a new task",
              "current": "Your current task"}

    def page_title(self):
        return self.TITLES.get(self.route_kwargs.get("mode", "week"), self.TITLES["week"])

    def build(self, mode="week", task_id=None):
        self.mode, self.task_id = mode, task_id

        top, (progress, streak, self.queue_card) = card_row(
            self.body, TOP_WIDTHS, TOP_HEIGHT, (T.GREEN, T.PEACH, T.SURFACE), "goal_top")
        top.pack(fill="x")
        self.draw_progress(progress)
        self.draw_streak(streak)
        self.draw_queue()

        bottom, (todo, self.panel) = card_row(
            self.body, BOTTOM_WIDTHS, BOTTOM_HEIGHT, (T.SURFACE, T.SURFACE), "goal_bottom")
        bottom.pack(fill="x", pady=(GAP, 0))
        label(todo, "TO DO LIST", 11, T.MUTED, "bold", 16).pack(fill="x", padx=PAD, pady=(PAD, 0))
        self.todo_list = W.ScrollFrame(todo, fg_color=T.SURFACE)
        self.todo_list.pack(fill="both", expand=True, padx=(PAD, PAD - W.ScrollFrame.GUTTER), pady=(12, PAD))
        self.draw_todo()

        {"week": self.draw_week, "create": self.draw_form, "current": self.draw_current}.get(
            mode, self.draw_week)()

    def draw_progress(self, card):
        percent, done, total = self.s.goals.progress(self.session)
        caption = "Every small step counts." if total == 0 else f"{done} of {total} done.\nKeep going."
        label(card, "YOUR PROGRESS", 11, T.PRIMARY, "bold", 15).pack(fill="x", padx=PAD, pady=(PAD, 0))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=PAD, pady=(12, 0))
        W.ProgressRing(row, percent, size=92, card_tone=T.GREEN).pack(side="left")
        beside = ctk.CTkFrame(row, fg_color="transparent")
        beside.pack(side="left", fill="x", expand=True, padx=(16, 0))
        label(beside, f"{percent}%", 40, T.TEXT, "bold", 52).pack(fill="x")
        label(beside, caption, 13, T.MUTED).pack(fill="x")

    def draw_streak(self, card):
        label(card, "STREAK", 11, T.MUTED, "bold", 15).pack(fill="x", padx=PAD, pady=(PAD, 0))
        label(card, f"Day {self.s.goals.streak(self.session)}", 30, T.TEXT, "bold", 40).pack(
            fill="x", padx=PAD, pady=(6, 0))
        days = self.s.goals.completed_by_day(self.session)
        bars = [(day.strftime("%a")[0], count) for day, count in days]
        W.BarChart(card, bars, height=66, card_tone=T.PEACH).pack(fill="x", padx=PAD - 6, pady=(4, 0))

    def draw_queue(self):
        card = self.queue_card
        W.clear(card)
        W.Wave(card, TOP_HEIGHT - 127, card_tone=T.SURFACE, rounded=True, behind=T.BG,
               radius=CARD_RADIUS).place(relx=0, rely=1, anchor="sw", relwidth=1)
        label(card, "A little progress, every day.", 20, T.TEXT, "bold", 29).pack(fill="x", padx=PAD, pady=(PAD, 0))
        queue = self.s.goals.load_queue(self.session)
        if queue.is_empty():
            label(card, "Focus on consistency, not perfection.", 15, T.MUTED, height=20).pack(
                fill="x", padx=PAD, pady=(12, 0))
            label(card, "Press ≡ on a task to add it to Up next.", 13, T.PRIMARY, "bold", 17).pack(
                fill="x", padx=PAD, pady=(12, 0))
            return
        front = self.s.goals.get_task(self.session, queue.peek())
        name = front["name"] if len(front["name"]) <= 28 else front["name"][:27] + "…"
        label(card, f"Up next: {name}  ·  {len(queue)} queued", 15, T.MUTED, height=20).pack(
            fill="x", padx=PAD, pady=(12, 0))
        links = ctk.CTkFrame(card, fg_color="transparent", height=20)
        links.pack(fill="x", padx=PAD - 2, pady=(9, 0))
        W.link_button(links, "Start next task  →", self.start_next, size=13).pack(side="left")
        W.link_button(links, "Clear queue", self.clear_queue, T.MUTED, size=13).pack(side="right")

    def start_next(self):
        task = self.s.goals.dequeue_next(self.session)
        if task:
            self.app.show("goals", mode="current", task_id=task["id"])

    def clear_queue(self):
        self.s.goals.clear_queue(self.session)
        self.draw_queue()
        self.draw_todo()

    def draw_todo(self):
        W.clear(self.todo_list)
        tasks = self.s.goals.list_tasks(self.session)
        if not tasks:
            label(self.todo_list, "No tasks yet. Use “+ Create New Task” to add your first one.", 14, T.MUTED,
                  wraplength=290).pack(fill="x", pady=(4, 0))
            return
        queued = set(self.s.goals.load_queue(self.session))
        for task in tasks:
            selected = task["id"] == self.task_id
            row = ctk.CTkFrame(self.todo_list, fg_color=T.GREEN if selected else T.BG,
                               corner_radius=TASK_ROW_RADIUS, height=TASK_ROW_HEIGHT)
            row.pack(fill="x", pady=(0, TASK_ROW_GAP))
            row.pack_propagate(False)
            done = bool(task["completed"])
            ctk.CTkButton(row, text="", image=W.named_icon("circle_check" if done else "circle", 16, T.PRIMARY),
                          width=24, height=24, corner_radius=12, fg_color="transparent", hover_color=T.BORDER,
                          command=lambda t=task: self.toggle(t)).pack(side="left", padx=(12, 0))
            if not done:
                in_queue = task["id"] in queued
                ctk.CTkButton(row, text="", image=W.named_icon("menu", 16, T.PRIMARY if in_queue else T.TEXT),
                              width=24, height=24, corner_radius=6, fg_color="transparent", hover_color=T.BORDER,
                              command=lambda t=task: self.enqueue(t)).pack(side="right", padx=(0, 12))
                if in_queue:
                    label(row, "Up next", 11, T.PRIMARY, "bold").pack(side="right", padx=(0, 6))
            name = label(row, task["name"], 15, T.MUTED if done else T.TEXT, "bold" if selected else "normal")
            name.pack(side="left", fill="x", expand=True, padx=(4, 6))
            W.make_clickable(name, lambda t=task: self.app.show("goals", mode="current", task_id=t["id"]))

    def toggle(self, task):
        if task["completed"]:
            self.s.goals.reopen_task(self.session, task["id"])
        else:
            repeat = self.s.goals.complete_task(self.session, task["id"])
            if repeat:
                W.info("Nice work", "Done! The next repeat of this task has been added.", self)
        self.app.show("goals", mode=self.mode, task_id=self.task_id)

    def enqueue(self, task):
        self.s.goals.enqueue(self.session, task["id"])
        self.draw_queue()
        self.draw_todo()

    def draw_week(self):
        panel = self.panel
        header = ctk.CTkFrame(panel, fg_color="transparent", height=BUTTON_HEIGHT)
        header.pack(fill="x", padx=PAD, pady=(PAD, 0))
        header.pack_propagate(False)
        label(header, "Your week", 20, T.TEXT, "bold").pack(side="left")
        figma_button(header, "+  Create New Task", lambda: self.app.show("goals", mode="create"),
                     width=272).pack(side="right")

        days = ctk.CTkFrame(panel, fg_color="transparent")
        days.pack(fill="x", padx=PAD, pady=(12, 0))
        k = T.scale(panel)
        today = date.today()
        for index, (day, tasks) in enumerate(self.s.goals.week(self.session)):
            if index:
                days.grid_columnconfigure(2 * index - 1, minsize=int(DAY_GAP * k), weight=0)
            days.grid_columnconfigure(2 * index, weight=1, uniform="day")
            cell = ctk.CTkFrame(days, fg_color=T.GREEN if day == today else T.BG, corner_radius=DAY_RADIUS,
                                width=10, height=DAY_HEIGHT)
            cell.grid(row=0, column=2 * index, sticky="nsew")
            cell.pack_propagate(False)
            label(cell, DAY_NAMES[day.weekday()], 12, T.TEXT, "bold", 16).pack(fill="x", padx=8, pady=(8, 0))
            if not tasks:
                label(cell, "—", 20, T.MUTED, height=26).pack(fill="x", padx=8, pady=(12, 0))
            for task in tasks[:7]:
                item = label(cell, ("✓ " if task["completed"] else "") + task["name"], 11,
                             T.MUTED if task["completed"] else T.TEXT, wraplength=56)
                item.pack(fill="x", padx=8, pady=(8, 0))
                W.make_clickable(item, lambda t=task: self.app.show("goals", mode="current", task_id=t["id"]))
            if len(tasks) > 7:
                label(cell, f"+{len(tasks) - 7} more", 11, T.MUTED).pack(fill="x", padx=8, pady=(6, 0))
        label(panel, "A clear week starts with one achievable task.", 13, T.MUTED, height=17).pack(
            fill="x", padx=PAD, pady=(12, 0))

    def draw_form(self, task=None):
        panel = self.panel
        W.clear(panel)
        label(panel, "Edit Task" if task else "New Task", 20, T.TEXT, "bold", 29).pack(
            fill="x", padx=PAD, pady=(PAD, 0))
        row = two_columns(panel)
        row.pack(fill="x", padx=PAD, pady=(12, 0))
        self.fields = {
            "name": W.Field(row, "Task Name", "Task name", value=task["name"] if task else ""),
            "deadline": W.DateField(row, "Deadline", "Select a date", value=task["deadline"] if task else "",
                                    min_date=None if task else date.today()),
        }
        self.fields["name"].grid(row=0, column=0, sticky="new")
        self.fields["deadline"].grid(row=0, column=2, sticky="new")
        label(panel, "Notes", 13, T.TEXT, "bold", 17).pack(fill="x", padx=PAD, pady=(12, 0))
        self.fields["notes"] = W.TextArea(panel, "", 130, value=task["notes"] if task else "")
        self.fields["notes"].pack(fill="x", padx=PAD, pady=(4, 0))
        self.fields["recurrence"] = RecurrenceField(panel, task["recurrence"] if task else "none")
        self.fields["recurrence"].pack(fill="x", padx=PAD, pady=(12, 0))
        buttons = two_columns(panel)
        buttons.pack(fill="x", padx=PAD, pady=(12, 0))
        figma_button(buttons, "Cancel", lambda: self.app.show(
            "goals", mode="current" if task else "week", task_id=task["id"] if task else None)).grid(
            row=0, column=0, sticky="ew")
        figma_button(buttons, "Save" if task else "Add", lambda: self.save(task), primary=True).grid(
            row=0, column=2, sticky="ew")

    def save(self, task):
        values = {
            "name": self.fields["name"].get(),
            "deadline": self.fields["deadline"].get(),
            "notes": self.fields["notes"].get(),
            "recurrence": LABEL_TO_RECURRENCE[self.fields["recurrence"].get()],
        }
        try:
            if task:
                self.s.goals.update_task(self.session, task["id"], **values)
                task_id = task["id"]
            else:
                task_id = self.s.goals.create_task(self.session, **values)
        except ValidationError as problem:
            W.show_validation(problem, self.fields, self)
            return
        self.app.show("goals", mode="current", task_id=task_id)

    def draw_current(self):
        panel = self.panel
        try:
            task = self.s.goals.get_task(self.session, self.task_id)
        except NotFound:
            self.mode = "week"
            self.draw_week()
            return
        header = ctk.CTkFrame(panel, fg_color="transparent")
        header.pack(fill="x", padx=PAD, pady=(PAD, 0))
        label(header, "Current Task", 20, T.TEXT, "bold", 29).pack(side="left")
        W.link_button(header, "+  New task", lambda: self.app.show("goals", mode="create"),
                      T.PRIMARY, 13).pack(side="right")
        W.link_button(header, "Your week", lambda: self.app.show("goals"), T.MUTED, 13).pack(
            side="right", padx=(0, 16))
        row = two_columns(panel)
        row.pack(fill="x", padx=PAD, pady=(12, 0))
        for column, (title, value) in enumerate((("Task Name", task["name"]),
                                                 ("Deadline", to_display_date(task["deadline"])))):
            cell = ctk.CTkFrame(row, fg_color="transparent")
            cell.grid(row=0, column=column * 2, sticky="ew")
            label(cell, title, 13, T.TEXT, "bold", 17).pack(fill="x")
            box = ctk.CTkFrame(cell, fg_color=T.FIELD, corner_radius=T.FIELD_RADIUS, height=48)
            box.pack(fill="x", pady=(8, 0))
            box.pack_propagate(False)
            label(box, value, 14).pack(fill="both", expand=True, padx=14)
        label(panel, "Notes", 13, T.TEXT, "bold", 17).pack(fill="x", padx=PAD, pady=(12, 0))
        notes = ctk.CTkTextbox(panel, height=138, corner_radius=T.FIELD_RADIUS, fg_color=T.FIELD, border_width=0,
                               text_color=T.TEXT if task["notes"] else T.MUTED, font=T.font(14), wrap="word")
        notes.insert("1.0", task["notes"] or "No notes.")
        notes.configure(state="disabled")
        notes.pack(fill="x", padx=PAD, pady=(8, 0))
        buttons = two_columns(panel)
        buttons.pack(fill="x", padx=PAD, pady=(12, 0))
        figma_button(buttons, "Edit task", lambda: self.draw_form(task)).grid(row=0, column=0, sticky="ew")
        figma_button(buttons, "Delete task", lambda: self.delete(task)).grid(row=0, column=2, sticky="ew")
        status = ctk.CTkFrame(panel, fg_color="transparent", height=24)
        status.pack(fill="x", padx=PAD, pady=(10, 0))
        state = "Completed ✓" if task["completed"] else "Not done yet"
        label(status, f"{state}  ·  {RECURRENCE_LABELS[task['recurrence']]}", 13, T.MUTED).pack(side="left")
        if not task["completed"]:
            W.link_button(status, "Mark as done  →", lambda: self.toggle(task), size=13).pack(side="right")

    def delete(self, task):
        if W.confirm("Delete task", f"Delete '{task['name']}'?", self):
            self.s.goals.delete_task(self.session, task["id"])
            self.app.show("goals")


def figma_button(parent, text, command, primary=False, width=None):
    return _button(parent, text, command, primary=primary, align="center", width=width)
