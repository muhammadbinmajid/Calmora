"""
admin.py - Administrator dashboard (role: admin)
================================================

* Accounts: every user with a role drop-down (COUNT ... GROUP BY role shown on top).
  AuthService.set_role checks 'admin.users' again, and stops an admin removing
  their own admin role.
* "+ Create account": the ONLY way to make professional and admin accounts
  (sign-up always makes a normal user). Same validation as sign-up; a new
  professional gets a bookable counsellor profile.
* "Edit profile" on a professional's row: correct the counsellor's title,
  qualifications, experience, focus, bio, working days and hours
  (BookingService.update_professional - admin only, validated).
* All appointments (newest first) and the help queue (support flags first).
* News articles and Resources are managed on the separate Content page
  (pages/content_admin.py).
Admins cannot open anyone's journal, mood notes or chats.
"""

import customtkinter as ctk

from calmora.core.permissions import PermissionDenied, ValidationError
from calmora.core.permissions import ROLES
from calmora.core.security import GENDERS
from calmora.core.services.booking_service import DAY_NAMES
from calmora.gui import theme as T
from calmora.gui import widgets as W
from calmora.gui.app import BasePage
from calmora.gui.pages.professional import QueuePanel, when


class AdminPage(BasePage):
    nav_key = "admin"

    def page_title(self):
        return "Admin"

    def build(self):
        users, counts = self.s.auth.list_users(self.session)
        stats = ctk.CTkFrame(self.body, fg_color="transparent")
        stats.pack(fill="x", pady=(0, T.GAP))
        for column, (role, tone) in enumerate(zip(ROLES, ("green", "lilac", "peach"))):
            stats.grid_columnconfigure(column, weight=1, uniform="a")
            card = W.Card(stats, tone)
            card.grid(row=0, column=column, sticky="nsew", padx=6)
            W.eyebrow(card, f"{role} accounts").pack(fill="x", padx=18, pady=(16, 2))
            W.heading(card, str(counts.get(role, 0)), 28).pack(fill="x", padx=18, pady=(0, 16))

        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="both", expand=True)
        row.grid_columnconfigure(0, weight=3, uniform="ad")
        row.grid_columnconfigure(1, weight=2, uniform="ad")
        table = W.Card(row)
        table.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 8))
        header = ctk.CTkFrame(table, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(18, 8))
        W.heading(header, "Accounts", 18).pack(side="left")
        W.link_button(header, "+  Create account", lambda: CreateAccountDialog(self), T.PRIMARY, 13).pack(
            side="right")
        for user in users:
            line = ctk.CTkFrame(table, fg_color=T.FIELD, corner_radius=10)
            line.pack(fill="x", padx=16, pady=2)
            W.text(line, f"{user['username']}  ·  {user['email']}", 12, T.TEXT, wraplength=360).pack(
                side="left", padx=12, pady=8)
            menu = W.Select(line, list(ROLES), user["role"], width=140, height=30, fg_color=T.SURFACE,
                            hover_color=T.GREEN, font_size=12,
                            command=lambda role, u=user: self.change_role(u, role))
            menu.pack(side="right", padx=8)
            if user["role"] == "professional":
                W.link_button(line, "Edit profile", lambda u=user: self.edit_profile(u), T.PRIMARY, 12).pack(
                    side="right", padx=(0, 4))
        ctk.CTkFrame(table, fg_color="transparent", height=10).pack()

        appointments = self.s.booking.list_assigned(self.session)
        summary = W.Card(row, "lilac")
        summary.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 8))
        W.heading(summary, f"{len(appointments)} appointment(s) in total", 17).pack(fill="x", padx=20, pady=(18, 4))
        booked = sum(1 for a in appointments if a["status"] == "booked")
        W.text(summary, f"{booked} currently booked.", 12).pack(fill="x", padx=20, pady=(0, 8))
        listing = W.ScrollFrame(summary)                       # every appointment, newest first
        listing.pack(fill="both", expand=True, padx=(16, 16 - W.ScrollFrame.GUTTER), pady=(0, 16))
        if not appointments:
            W.text(listing, "No appointments yet.", 12, T.MUTED).pack(fill="x", padx=4)
        for appointment in appointments:
            line = ctk.CTkFrame(listing, fg_color=T.SURFACE, corner_radius=10)
            line.pack(fill="x", pady=2)
            W.text(line, f"{when(appointment['start_at'])}  ·  {appointment['status']}", 12, T.TEXT,
                   weight="bold").pack(fill="x", padx=12, pady=(6, 0))
            W.text(line, f"{appointment['username']} with {appointment['professional_name']}", 11, T.MUTED,
                   wraplength=300).pack(fill="x", padx=12, pady=(0, 6))
        QueuePanel(row, self).grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=(8, 0))

    def edit_profile(self, user):
        profile = self.s.booking.profile_for_user(self.session, user["id"])
        if profile is None:
            W.error("No profile", f"{user['username']} has no counsellor profile yet.", self)
            return
        ProfessionalDialog(self, profile)

    def change_role(self, user, role):
        if not W.confirm("Change role", f"Make {user['username']} a {role}?", self):
            self.app.show("admin")
            return
        try:
            self.s.auth.set_role(self.session, user["id"], role)
        except (PermissionDenied, ValidationError) as problem:
            W.error("Not changed", str(problem), self)
        self.app.show("admin")


class CreateAccountDialog(W.Popup):
    """
    Admin: create a user, professional or admin account (in the window, like every pop-up).
    AuthService.create_account checks 'admin.users' again and runs the full sign-up
    validation, so a wrong email or weak password is shown on its own field.
    """

    def __init__(self, page):
        super().__init__(page, "Create account", 620, 650)
        self.page = page
        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=20, pady=(4, 0))
        grid.grid_columnconfigure((0, 1), weight=1, uniform="new")
        self.fields = {
            "first_name": W.Field(grid, "First name", "First name"),
            "last_name": W.Field(grid, "Last name", "Last name"),
            "username": W.Field(grid, "Username", "e.g. sara.khan"),
            "email": W.Field(grid, "Email address", "name@example.com"),
            "date_of_birth": W.DateField(grid, "Date of birth"),
            "gender": W.OptionField(grid, "Gender", list(GENDERS), GENDERS[-1]),
            "password": W.PasswordField(grid, "Password", "8+ chars, Aa, 1, #"),
            "confirm_password": W.PasswordField(grid, "Confirm password", "Type it again"),
            "role": W.OptionField(grid, "Role", list(ROLES), "professional"),
            "title": W.Field(grid, "Job title (professionals)", "e.g. Counsellor"),
        }
        for index, field in enumerate(self.fields.values()):
            field.grid(row=index // 2, column=index % 2, sticky="ew", padx=6, pady=5)
        W.text(self, "A professional appears in Select Doctor straight away (Mon to Fri, 09:00 to 17:00).",
               11, T.MUTED, wraplength=560).pack(fill="x", padx=26, pady=(4, 0))
        W.primary_button(self, "Create account", self.save).pack(fill="x", padx=26, pady=(10, 18))

    def save(self):
        data = {name: field.get() for name, field in self.fields.items()}
        role = data.pop("role")
        title = data.pop("title") or "Counsellor"
        try:
            self.page.s.auth.create_account(self.page.session, data, role, title=title)
        except ValidationError as problem:
            W.show_validation(problem, self.fields, self)
            return
        except PermissionDenied as problem:
            W.error("Not allowed", str(problem), self)
            return
        self.destroy()
        W.info("Account created", f"{data['username']} can now log in as a {role}.", self.page)
        self.page.app.show("admin")


class ProfessionalDialog(W.Popup):
    """
    Admin: edit a counsellor's profile (what users see on Select Doctor) and
    their working pattern (what the booking clash-check uses).
    BookingService.update_professional checks 'admin.users' again and validates
    every field, so mistakes are shown under the right box.
    """

    TIMES = [f"{hour:02d}:{minute:02d}" for hour in range(6, 23) for minute in (0, 30)]

    def __init__(self, page, profile):
        super().__init__(page, f"Edit profile - {profile['name']}", 640, 640)
        self.page, self.profile = page, profile
        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(fill="x", padx=20, pady=(4, 0))
        grid.grid_columnconfigure((0, 1), weight=1, uniform="pro")
        self.fields = {
            "title": W.Field(grid, "Job title", "e.g. Counsellor", value=profile["title"]),
            "qualification": W.Field(grid, "Qualifications", "e.g. MSc Counselling", value=profile["qualification"]),
            "experience_years": W.Field(grid, "Years of experience", "e.g. 5", value=str(profile["experience_years"])),
            "specialty": W.Field(grid, "Focus", "e.g. Exam stress", value=profile["specialty"]),
            "work_start": W.OptionField(grid, "Day starts", self.TIMES, profile["work_start"]),
            "work_end": W.OptionField(grid, "Day ends", self.TIMES, profile["work_end"]),
        }
        for index, field in enumerate(self.fields.values()):
            field.grid(row=index // 2, column=index % 2, sticky="ew", padx=6, pady=5)
        self.fields["bio"] = W.TextArea(self, "Short bio", 64, profile["bio"])
        self.fields["bio"].pack(fill="x", padx=26, pady=(6, 0))

        ctk.CTkLabel(self, text="Working days", font=T.font(13, "bold"), text_color=T.TEXT, anchor="w").pack(
            fill="x", padx=26, pady=(10, 4))
        days_row = ctk.CTkFrame(self, fg_color="transparent")
        days_row.pack(fill="x", padx=22)
        working = {int(d) for d in profile["work_days"].split(",") if d.strip()}
        self.days = []
        for number, name in enumerate(DAY_NAMES):
            box = ctk.CTkCheckBox(days_row, text=name, width=70, fg_color=T.PRIMARY, hover_color=T.PRIMARY_HOVER,
                                  border_color=T.MUTED, text_color=T.BODY, font=T.font(13),
                                  checkbox_width=18, checkbox_height=18, corner_radius=5, border_width=2)
            box.pack(side="left", padx=4)
            if number in working:
                box.select()
            self.days.append(box)
        self.days_error = W.error_label(self)
        self.save_button = W.primary_button(self, "Save profile", self.save)
        self.save_button.pack(fill="x", padx=26, pady=(14, 18))

    # show_validation() needs set_error / clear_error for every key it may get;
    # the working-day tick boxes share one message line.
    def set_error(self, message):
        self.days_error.configure(text=message)
        self.days_error.pack(fill="x", padx=26, before=self.save_button)

    def clear_error(self):
        self.days_error.pack_forget()

    def save(self):
        data = {name: field.get() for name, field in self.fields.items()}
        data["work_days"] = [number for number, box in enumerate(self.days) if box.get()]
        try:
            self.page.s.booking.update_professional(self.page.session, self.profile["id"], data)
        except ValidationError as problem:
            W.show_validation(problem, {**self.fields, "work_days": self}, self)
            return
        except PermissionDenied as problem:
            W.error("Not allowed", str(problem), self)
            return
        self.destroy()
        W.info("Profile saved", "The changes show on Select Doctor straight away.", self.page)
        self.page.app.show("admin")
