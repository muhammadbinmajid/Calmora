"""
booking.py - Appointment booking flow (5 Figma screens)
=======================================================

    BookingHomePage       "Find the right support"   -> Find a doctor / View All Appointments
    SelectDoctorPage      "Select your doctor"        -> counsellor cards with BOOK NOW
    BookingFormPage       "Book an appointment"       -> confidential booking form
    BookingSuccessPage    "You're one step closer"    -> confirmation + details
    ViewAppointmentsPage  "Your appointments"         -> upcoming/past, reschedule, cancel, notes

The time drop-down only lists FREE slots (BookingService.available_slots), so
clashes are avoided up front - but BookingService.book() checks again with
the interval-overlap rule, because the GUI must never be the only guard.
"""

from datetime import date

import customtkinter as ctk

from calmora.core.permissions import ValidationError
from calmora.core.security import to_display_date
from calmora.gui import theme as T
from calmora.gui import layout as L
from calmora.gui import widgets as W
from calmora.gui.app import BasePage

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
NO_TIMES = "Pick a date first"


def working_days(professional):
    return ", ".join(DAY_NAMES[int(d)] for d in professional["work_days"].split(","))


class BookingHomePage(BasePage):
    nav_key = "booking"

    def page_title(self):
        return "Find the right support"

    def build(self):
        """
        Figma "Find the right support":
            hero    y=148  968 x 208  green (32 px padding)
            cards   y=380  472 x 300  each: eyebrow, 24 px title, 15 px text, 46 px button
            note    y=704  968 x 88   peach, 17 px text
        """
        L.hero(self.body, "Appointment booking", "Support starts with a conversation.",
               "Explore your options and book time with a counselor. You can review your appointments "
               "in one place.", height=208).pack(fill="x")

        upcoming, _past = self.s.booking.list_own(self.session)
        row, (book, view) = L.card_row(self.body, (472, 472), 300, (T.SURFACE, T.LILAC), "booking", grow=True)
        row.pack(fill="x", pady=(L.GAP, 0))
        for card, eyebrow, title, blurb, button in (
                (book, "01  /  Find support", "Book New Appointment",
                 "Choose a doctor, find a time, and share what you'd like them to know.",
                 L.figma_button(book, "Find a doctor  →", lambda: self.app.show("booking_select"))),
                (view, "02  /  Stay connected", "View All Appointments",
                 f"Review your sessions, notes, recommendations, and next steps. You have {len(upcoming)} upcoming.",
                 L.figma_button(view, "View All Appointments  →", lambda: self.app.show("booking_view"),
                                primary=False, tone=T.SURFACE))):
            L.label(card, eyebrow.upper(), 11, T.PRIMARY, "bold", 15).pack(fill="x", padx=L.PAD, pady=(26, 0))
            L.label(card, title, 24, T.TEXT, "bold", 31).pack(fill="x", padx=L.PAD, pady=(12, 0))
            text = L.label(card, blurb, 15, T.MUTED)
            text.pack(fill="x", padx=L.PAD, pady=(12, 0))
            W.auto_wrap(text, card, minus=2 * L.PAD)
            button.pack(fill="x", padx=L.PAD, pady=(14, L.PAD))     # pack order (not creation order) = screen order

        note = L.card(self.body, T.PEACH, 88)
        note.pack(fill="x", pady=(L.GAP, 0))
        L.label(note, "Take the next step at your own pace. Asking for support is a meaningful start.", 17,
                T.TEXT, height=22).pack(fill="x", padx=20, pady=(22, 0))


class SelectDoctorPage(BasePage):
    nav_key = "booking"

    def back_link(self):
        return "Back to appointment booking", lambda: self.app.show("booking")

    def page_title(self):
        return "Select your doctor"

    def build(self):
        """
        Figma "Select your doctor":
            strip   y=148  968 x 76  green: "Select Doctor  ·  Find support that feels right for you."
            cards   2 columns 472 x 234, 24 px apart: 88 px photo (radius 8), 20 px name,
                    13 px details, sample-profile note, "BOOK NOW ->" (46 tall)
        The Figma uses photos; sample counsellors have none, so each gets a pale
        square with their initials in the same place.
        """
        strip = L.card(self.body, T.GREEN, 76)
        strip.pack(fill="x")
        L.label(strip, "Select Doctor    ·    Find support that feels right for you.", 18, T.TEXT, "bold",
                24).pack(fill="x", padx=16, pady=(20, 0))

        professionals = self.s.booking.list_professionals(self.session)
        for start in range(0, len(professionals), 2):
            pair = professionals[start:start + 2]
            row, cards = L.card_row(self.body, (472, 472), 234, None, f"doc{start}", grow=True)
            row.pack(fill="x", pady=(L.GAP, 0))
            if len(pair) == 1:                                    # odd number: keep the empty slot invisible
                cards[1].configure(fg_color="transparent")
            for card, professional in zip(cards, pair):
                self.doctor_card(card, professional)

    def doctor_card(self, card, professional):
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=L.PAD, pady=(L.PAD, 0))
        initials = "".join(part[0] for part in professional["name"].replace("Dr ", "").split()[:2])
        ctk.CTkLabel(top, text=initials, width=88, height=88, corner_radius=8, fg_color=T.GREEN,
                     text_color=T.PRIMARY, font=T.font(26, "bold")).pack(side="left", anchor="n")
        names = ctk.CTkFrame(top, fg_color="transparent")
        names.pack(side="left", fill="x", expand=True, padx=(16, 0))
        L.label(names, professional["name"], 20, T.TEXT, "bold", 26).pack(fill="x", pady=(2, 0))
        for line in (f"{professional['title']}  ·  {professional['experience_years']} yrs experience",
                     professional["qualification"], self.s.booking.rating_text(professional)):
            text = L.label(names, line, 13, T.MUTED)
            text.pack(fill="x", pady=(4, 0))
            W.auto_wrap(text, names)
        details = L.label(card, f"Focus: {professional['specialty']}  ·  Available {working_days(professional)}, "
                                f"{professional['work_start']}-{professional['work_end']}", 13, T.BODY)
        details.pack(fill="x", padx=L.PAD, pady=(14, 0))
        W.auto_wrap(details, card, minus=2 * L.PAD)
        L.label(card, "Sample profile  ·  Add verified details before launch.", 13, T.MUTED, height=17).pack(
            fill="x", padx=L.PAD, pady=(6, 0))
        L.figma_button(card, "BOOK NOW  →", lambda: self.app.show("booking_form", professional_id=professional["id"])
                       ).pack(fill="x", padx=L.PAD, pady=(14, L.PAD))


class BookingFormPage(BasePage):
    nav_key = "booking"

    def back_link(self):
        return "Back to counsellors", lambda: self.app.show("booking_select")

    def page_title(self):
        return "Book an appointment"

    def build(self, professional_id=None):
        self.professionals = self.s.booking.list_professionals(self.session)
        self.by_label = {f"{p['name']} - {p['specialty']}": p for p in self.professionals}
        chosen = next((label for label, p in self.by_label.items() if p["id"] == professional_id),
                      next(iter(self.by_label)))
        profile = self.s.auth.get_profile(self.session)

        # Figma "Book an appointment": form 624 wide | "A little guidance" 320 wide.
        # The page scrolls, so "fill the window" (height=None) gave the cards no height at
        # all and they were cut off at 200 px. grow=True lets the form's own content set
        # the height (at least 600 px) and the guidance card stretches to match it.
        row, (form, guide) = L.card_row(self.body, (624, 320), 600, (T.SURFACE, T.GREEN), "bookform", grow=True)
        row.pack(fill="x")
        L.label(form, "Confidential Booking", 22, T.TEXT, "bold", 29).pack(fill="x", padx=L.PAD, pady=(28, 0))
        L.label(form, "A few details to help you connect.", 13, T.MUTED, height=17).pack(
            fill="x", padx=L.PAD, pady=(8, 4))

        self.fields = {
            "full_name": W.Field(form, "Full Name", "Your name",
                                 value=f"{profile['first_name']} {profile['last_name']}"),
            "contact": W.Field(form, "Email / Phone", "Your email or phone", value=profile["email"]),
            "professional": W.OptionField(form, "Choose Counselor/Helpline", list(self.by_label), chosen,
                                          command=lambda _v: self.refresh_times()),
        }
        for name in ("full_name", "contact", "professional"):
            self.fields[name].pack(fill="x", padx=L.PAD, pady=(10, 0))
        when = L.two_columns(form, gap=16)
        when.pack(fill="x", padx=L.PAD, pady=(10, 0))
        self.fields["date"] = W.DateField(when, "Preferred Date", "DD-MM-YYYY", min_date=date.today(),
                                          on_pick=lambda _d: self.refresh_times())
        self.fields["date"].grid(row=0, column=0, sticky="new")
        self.fields["date"].entry.bind("<FocusOut>", lambda _e=None: self.refresh_times())
        self.fields["time"] = W.OptionField(when, "Preferred Time", [NO_TIMES])
        self.fields["time"].grid(row=0, column=2, sticky="new")
        self.fields["note"] = W.TextArea(form, "Anything you'd like us to know (optional)", 96)
        self.fields["note"].pack(fill="x", padx=L.PAD, pady=(10, 0))
        L.figma_button(form, "Book Appointment", self.submit).pack(fill="x", padx=L.PAD, pady=(12, L.PAD))

        L.label(guide, "A little guidance", 22, T.TEXT, "bold", 29).pack(fill="x", padx=L.PAD, pady=(28, 4))
        for number, step in (("01", "Choose your support"), ("02", "Pick a date and time"),
                             ("03", "Share your details")):
            L.label(guide, f"{number}     {step}", 16, T.TEXT, height=22).pack(fill="x", padx=L.PAD, pady=(14, 0))
        self.availability = L.label(guide, "", 14, T.MUTED)
        self.availability.pack(fill="x", padx=L.PAD, pady=(18, 0))
        W.auto_wrap(self.availability, guide, minus=2 * L.PAD)
        note = L.label(guide, "Sessions last 60 minutes. For urgent help, use Emergency Assistance rather than "
                              "an appointment request.", 14, T.MUTED)
        note.pack(fill="x", padx=L.PAD, pady=(10, 0))
        W.auto_wrap(note, guide, minus=2 * L.PAD)
        W.link_button(guide, "Emergency assistance  →", lambda: self.app.show("emergency"), T.DANGER, 13).pack(
            anchor="w", padx=L.PAD - 2, pady=(8, 0))
        self.refresh_times()

    def selected_professional(self):
        return self.by_label[self.fields["professional"].get()]

    def refresh_times(self):
        """Ask the service for the FREE slots on the chosen date and fill the time drop-down."""
        professional = self.selected_professional()
        self.availability.configure(text=f"{professional['name']} works {working_days(professional)}, "
                                         f"{professional['work_start']}-{professional['work_end']}.")
        day = self.fields["date"].get().strip()
        if not day:
            self.fields["time"].set_values([NO_TIMES])
            return
        slots = self.s.booking.available_slots(self.session, professional["id"], day)
        self.fields["time"].set_values(slots or ["No free times that day"])

    def submit(self):
        time_value = self.fields["time"].get()
        try:
            appointment = self.s.booking.book(
                self.session, self.selected_professional()["id"], self.fields["date"].get(),
                time_value if ":" in time_value else "", self.fields["full_name"].get(),
                self.fields["contact"].get(), self.fields["note"].get())
        except ValidationError as problem:
            W.show_validation(problem, self.fields, self)
            self.refresh_times()
            return
        self.app.show("booking_success", appointment_id=appointment["id"])


class BookingSuccessPage(BasePage):
    nav_key = "booking"

    def back_link(self):
        return "Back to appointment booking", lambda: self.app.show("booking")

    def page_title(self):
        return "You're one step closer"

    def build(self, appointment_id):
        """
        Figma "You're one step closer": one green card (968 x 644, 48 px padding):
        "✓ BOOKING CONFIRMATION", 36 px title on two lines, 16 px line, a white
        "Your appointment details" card, "View All appointments ->", 14 px footer.
        """
        appointment = self.s.booking.get_own(self.session, appointment_id)
        card = L.card(self.body, T.GREEN)
        card.pack(fill="both", expand=True)
        L.label(card, "✓   BOOKING CONFIRMATION", 12, T.PRIMARY, "bold", 16).pack(fill="x", padx=48, pady=(52, 0))
        L.label(card, "Appointment Booking\nSuccessful", 36, T.TEXT, "bold").pack(fill="x", padx=48, pady=(12, 0))
        L.label(card, f"You have booked an appointment with {appointment['professional_name']}.", 16, T.MUTED,
                height=22).pack(fill="x", padx=48, pady=(12, 0))

        details = L.card(card, T.SURFACE)
        details.pack(fill="x", padx=48, pady=(16, 0))
        L.label(details, "Your appointment details", 18, T.TEXT, "bold", 24).pack(fill="x", padx=L.PAD, pady=(22, 6))
        start = appointment["start_at"]
        for label, value in (("Counselor", f"{appointment['professional_name']} ({appointment['professional_title']})"),
                             ("Date", to_display_date(start[:10])),
                             ("Time", f"{start[11:]} - {appointment['end_at'][11:]}"),
                             ("Name", appointment["full_name"]), ("Contact", appointment["contact"]),
                             ("Your note", appointment["user_note"] or "—")):
            line = ctk.CTkFrame(details, fg_color="transparent")
            line.pack(fill="x", padx=L.PAD, pady=(4, 0))
            L.label(line, label, 14, T.MUTED).pack(side="left")
            L.label(line, value, 14, T.TEXT, "bold", wraplength=560).pack(side="right")
        ctk.CTkFrame(details, fg_color="transparent", height=18).pack()
        L.figma_button(card, "View All appointments  →", lambda: self.app.show("booking_view")).pack(
            fill="x", padx=48, pady=(12, 0))
        L.label(card, "You've taken a meaningful step toward support.", 14, T.MUTED, height=19).pack(
            fill="x", padx=48, pady=(14, 0))


def when_text(appointment):
    """'21-12-2026  ·  10:00-11:00' (DD-MM-YYYY, as everywhere in the app)."""
    start = appointment["start_at"]
    return f"{to_display_date(start[:10])}  ·  {start[11:]}-{appointment['end_at'][11:]}"


class ViewAppointmentsPage(BasePage):
    """
    Figma "Your appointments":
        bar    y=148  968 x 80   green: search pill (+ Upcoming / Past / All tabs) ... Clear, + Book new
        left   y=252  624 wide   white: "Appointment details" of the chosen appointment,
                                 then Reschedule / Cancel (Figma: "Update Status")
        right         320 wide   lilac: "Your care, in one place." + the list of your
                                 appointments (click one to show it on the left)
    Searching is a linear search over the counsellor names.
    """
    nav_key = "booking"

    def back_link(self):
        return "Back to appointment booking", lambda: self.app.show("booking")
    FILTERS = ("Upcoming", "Past & cancelled", "All")
    STATUS_COLOUR = {"booked": T.PRIMARY, "completed": T.PRIMARY, "cancelled": T.DANGER}

    def page_title(self):
        return "Your appointments"

    def build(self, show="Upcoming", appointment_id=None):
        self.selected_id = appointment_id
        bar = L.card(self.body, T.GREEN, 80)
        bar.pack(fill="x")
        self.search = ctk.CTkEntry(bar, placeholder_text="Search appointment...", width=242, height=38,
                                   corner_radius=19, fg_color=T.SURFACE, border_width=0, text_color=T.TEXT,
                                   font=T.font(14))
        self.search.pack(side="left", padx=(40, 16), pady=21)
        self.search.bind("<KeyRelease>", lambda _e=None: self.draw())
        self.filter = W.Segmented(bar, list(self.FILTERS), command=lambda _v: self.draw(), value=show,
                                  tone=T.SURFACE, height=38)
        self.filter.pack(side="left")
        L.figma_button(bar, "+  Book new", lambda: self.app.show("booking_select"), align="center", width=130,
                       height=38).pack(side="right", padx=(0, 24))
        W.link_button(bar, "✕  Clear", self.clear, T.TEXT, 13).pack(side="right", padx=(0, 16))

        row, (self.details, self.side) = L.card_row(self.body, (624, 320), 540, (T.SURFACE, T.LILAC),
                                                    "appointments", grow=True)
        row.pack(fill="x", pady=(L.GAP, 0))
        self.draw()

    def clear(self):
        W.reset_entry(self.search)
        self.filter.set("All")
        self.draw()

    def draw(self):
        upcoming, past = self.s.booking.list_own(self.session)
        choice = self.filter.get()
        rows = upcoming if choice == "Upcoming" else past if choice == "Past & cancelled" else upcoming + past
        term = self.search.get().strip().lower()
        rows = [r for r in rows if term in r["professional_name"].lower()]          # linear search
        if rows and not any(r["id"] == self.selected_id for r in rows):
            self.selected_id = rows[0]["id"]
        chosen = next((r for r in rows if r["id"] == self.selected_id), None)
        self.draw_list(rows)
        self.draw_details(chosen, chosen is not None and chosen in upcoming)

    # ---- right: the list ------------------------------------------------------------
    def draw_list(self, rows):
        card = self.side
        W.clear(card)
        L.label(card, "Your care, in one place.", 22, T.TEXT, "bold", 29).pack(fill="x", padx=L.PAD, pady=(28, 0))
        intro = L.label(card, "Appointment information and recommendations will appear here after they're "
                              "provided.", 15, T.MUTED, "bold")
        intro.pack(fill="x", padx=L.PAD, pady=(10, 0))
        W.auto_wrap(intro, card, minus=2 * L.PAD)
        if not rows:
            L.label(card, "No appointments to display.", 13, T.MUTED, "bold", 17).pack(fill="x", padx=L.PAD,
                                                                                    pady=(14, L.PAD))
            return
        for appointment in rows:
            chosen = appointment["id"] == self.selected_id
            tile = ctk.CTkFrame(card, fg_color=T.SURFACE if chosen else T.LILAC, corner_radius=12,
                                border_width=1, border_color=T.SURFACE)
            tile.pack(fill="x", padx=L.PAD - 8, pady=(10, 0))
            L.label(tile, when_text(appointment), 13, T.TEXT, "bold", 17).pack(fill="x", padx=12, pady=(10, 0))
            L.label(tile, f"{appointment['professional_name']}  ·  {appointment['status'].title()}", 12,
                    self.STATUS_COLOUR[appointment["status"]], height=16).pack(fill="x", padx=12, pady=(2, 10))
            W.make_clickable(tile, lambda a=appointment: self.choose(a["id"]))
        ctk.CTkFrame(card, fg_color="transparent", height=L.PAD).pack()

    def choose(self, appointment_id):
        self.selected_id = appointment_id
        self.draw()

    # ---- left: details of the chosen appointment ----------------------------------------
    def draw_details(self, a, is_upcoming):
        card = self.details
        W.clear(card)
        L.label(card, "Appointment details", 22, T.TEXT, "bold", 29).pack(fill="x", padx=L.PAD, pady=(28, 6))
        if a is None:
            L.label(card, "Choose an appointment on the right, or book a new one.", 14, T.MUTED, height=19).pack(
                fill="x", padx=L.PAD, pady=(4, L.PAD))
            return
        start = a["start_at"]
        lines = [
            (f"Name:  {a['full_name']}      Username:  {self.session.username}", T.MUTED),
            (f"Counselor:  {a['professional_name']} ({a['professional_title']})", T.TEXT),
            (f"Date:  {to_display_date(start[:10])}      Time:  {start[11:]}-{a['end_at'][11:]}", T.MUTED),
            (f"Note (optional):  {a['user_note'] or '—'}", T.MUTED),
            (f"Status:  {a['status'].title()}", self.STATUS_COLOUR[a["status"]]),
            (f"Recommendation:  {a['recommendation'] or 'Not added yet'}", T.MUTED),
            (f"Treatment Plan:  {a['treatment_plan'] or 'Not added yet'}", T.MUTED),
        ]
        for text_value, colour in lines:
            line = L.label(card, text_value, 14, colour, "bold")
            line.pack(fill="x", padx=L.PAD, pady=(8, 0))
            W.auto_wrap(line, card, minus=2 * L.PAD)
        # Suggested resource (F4 "linked resources"): opens in the web browser
        resource = ctk.CTkFrame(card, fg_color="transparent")
        resource.pack(fill="x", padx=L.PAD, pady=(8, 0))
        L.label(resource, f"Suggested resource:  {a['resource_name'] or 'None yet'}", 14, T.MUTED, "bold").pack(
            side="left")
        if a["resource_url"]:
            W.link_button(resource, "Open  ↗", lambda: self.app.open_url(a["resource_url"]), T.PRIMARY, 14).pack(
                side="left", padx=(10, 0))
        if a["status"] == "completed":
            self.draw_rating(card, a)
        if is_upcoming:
            buttons = L.two_columns(card)
            buttons.pack(fill="x", padx=L.PAD, pady=(18, L.PAD))
            L.figma_button(buttons, "Reschedule", lambda: RescheduleDialog(self, a)).grid(row=0, column=0, sticky="ew")
            L.figma_button(buttons, "Cancel appointment", lambda: self.cancel(a), primary=False,
                           tone=T.ROSE).grid(row=0, column=2, sticky="ew")
        else:
            ctk.CTkFrame(card, fg_color="transparent", height=L.PAD).pack()

    def draw_rating(self, card, appointment):
        """
        'Rate this session': five star buttons. Clicking the 4th gives 4 stars;
        the counsellor's average on Select Doctor updates straight away.
        """
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=L.PAD, pady=(10, 0))
        rated = appointment["rating"] or 0
        L.label(row, "Your rating:" if rated else "Rate this session:", 14, T.TEXT, "bold").pack(side="left")
        for stars in range(1, 6):
            ctk.CTkButton(row, text="★" if stars <= rated else "☆", width=34, height=34, corner_radius=8,
                          fg_color="transparent", hover_color=T.GREEN, text_color=T.ACCENT_PEACH if stars <= rated
                          else T.MUTED, font=T.font(20), command=lambda n=stars: self.rate(appointment, n)).pack(
                side="left", padx=(6 if stars == 1 else 0, 0))

    def rate(self, appointment, stars):
        try:
            self.s.booking.rate(self.session, appointment["id"], stars)
        except ValidationError as problem:
            W.error("Not rated", problem.first_message, self)
            return
        self.draw()

    def cancel(self, appointment):
        if not W.confirm("Cancel appointment",
                         f"Cancel your session on {when_text(appointment)} with {appointment['professional_name']}?",
                         self):
            return
        try:
            self.s.booking.cancel(self.session, appointment["id"])
        except ValidationError as problem:
            W.error("Can't cancel", problem.first_message, self)
        self.draw()


class RescheduleDialog(W.Popup):
    """Pick a new date and one of the free times for the same counsellor."""

    def __init__(self, page, appointment):
        super().__init__(page, "Reschedule", 420, 340)
        self.page, self.appointment = page, appointment
        W.heading(self, f"Move your session with {appointment['professional_name']}", 16, wraplength=380).pack(
            fill="x", padx=20, pady=(18, 10))
        self.date = W.DateField(self, "New date", min_date=date.today(), on_pick=lambda _d: self.refresh(),
                                value=appointment["start_at"][:10])
        self.date.pack(fill="x", padx=20, pady=4)
        self.time = W.OptionField(self, "New time", [NO_TIMES])
        self.time.pack(fill="x", padx=20, pady=4)
        W.primary_button(self, "Confirm new time", self.save).pack(fill="x", padx=20, pady=16)
        self.refresh()

    def refresh(self):
        slots = self.page.s.booking.available_slots(self.page.session, self.appointment["professional_id"],
                                                    self.date.get(), exclude_id=self.appointment["id"])
        self.time.set_values(slots or ["No free times that day"])

    def save(self):
        value = self.time.get()
        try:
            self.page.s.booking.reschedule(self.page.session, self.appointment["id"], self.date.get(),
                                           value if ":" in value else "")
        except ValidationError as problem:
            W.error("Can't reschedule", problem.first_message, self)
            return
        self.destroy()
        self.page.draw()
