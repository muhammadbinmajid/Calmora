"""
professional.py - Counsellor dashboard (role: professional)
===========================================================

Only visible to accounts with the 'professional' role (sidebar item 11).
    * "Your sessions": appointments booked WITH this counsellor. Selecting one
      lets them write therapist notes, a recommendation, a treatment plan,
      suggest a resource (one of the Resources links) and set the status.
      BookingService.save_notes re-checks they are assigned.
    * "Follow-up queue": non-urgent help requests, taken oldest-first (FIFO).
Journals, moods and chats are NOT visible here - they stay private to each user.
"""

import customtkinter as ctk

from calmora.core.permissions import NotFound, PermissionDenied, ValidationError
from calmora.core.security import to_display_date
from calmora.gui import theme as T
from calmora.gui import widgets as W
from calmora.gui.app import BasePage

STATUSES = ["booked", "completed", "cancelled"]
NO_RESOURCE = "No resource suggested"


def when(stamp):
    """'2026-12-18 14:00[:ss]' -> '18-12-2026 14:00' (dates are shown as DD-MM-YYYY everywhere)."""
    return f"{to_display_date(stamp[:10])} {stamp[11:16]}".strip()


class QueuePanel(W.Card):
    """
    Shared by the professional and admin pages.
      * the FIFO help queue: how many are waiting, who is next, "Take next request"
      * the follow-ups taken (in progress), with the person's contact details and
        "Mark as done" once they have been contacted. Professionals see only the
        ones they took; admins see everyone's (EmergencyService.my_follow_ups).
    """

    def __init__(self, parent, page):
        super().__init__(parent, "peach")
        self.page = page
        self.draw()

    def draw(self):
        W.clear(self)
        waiting = self.page.s.emergency.pending_queue(self.page.session)
        W.eyebrow(self, "Follow-up queue (support flags first, then oldest first)", T.ACCENT_PEACH).pack(
            fill="x", padx=20, pady=(18, 4))
        flags = sum(1 for request in waiting if request.get("priority"))
        W.heading(self, f"{len(waiting)} waiting" + (f"  ·  ⚑ {flags} support flag{'s' if flags != 1 else ''}"
                                                     if flags else ""), 22).pack(fill="x", padx=20)
        if not waiting.is_empty():
            front = waiting.peek()
            marker = "⚑ Support flag from TheraBot - " if front.get("priority") else ""
            W.text(self, f"Next: {marker}{front['username']} · {when(front['created_at'])}", 12,
                   T.DANGER if marker else T.BODY, wraplength=320).pack(fill="x", padx=20, pady=(4, 0))
        W.primary_button(self, "Take next request", self.take_next).pack(fill="x", padx=20, pady=(10, 14))

        admin = self.page.session.can("admin.users")
        follow_ups = self.page.s.emergency.my_follow_ups(self.page.session)
        W.eyebrow(self, "All follow-ups in progress" if admin else "Your follow-ups (in progress)",
                  T.ACCENT_PEACH).pack(fill="x", padx=20, pady=(6, 4))
        if not follow_ups:
            W.text(self, "Nothing in progress. Requests you take appear here until you mark them done.", 11,
                   T.MUTED, wraplength=320).pack(fill="x", padx=20, pady=(0, 18))
        for item in follow_ups:
            tile = ctk.CTkFrame(self, fg_color=T.SURFACE, corner_radius=12)
            tile.pack(fill="x", padx=16, pady=3)
            flag = "⚑ " if item.get("priority") else ""
            W.text(tile, f"{flag}{item['first_name']} {item['last_name']} ({item['username']})", 12,
                   T.DANGER if flag else T.TEXT, weight="bold").pack(fill="x", padx=12, pady=(8, 0))
            W.text(tile, contact_line(item), 11, T.PRIMARY, wraplength=300).pack(fill="x", padx=12)
            W.text(tile, item["message"], 11, T.MUTED, wraplength=300).pack(fill="x", padx=12, pady=(2, 0))
            taken = f"Taken {when(item['handled_at'])}" + (f" by {item['handled_by_name']}" if admin else "")
            bottom = ctk.CTkFrame(tile, fg_color="transparent")
            bottom.pack(fill="x", padx=12, pady=(2, 8))
            W.text(bottom, taken, 10, T.MUTED).pack(side="left")
            W.link_button(bottom, "Mark as done  ✓", lambda i=item: self.mark_done(i), T.PRIMARY, 12).pack(
                side="right")
        if follow_ups:
            ctk.CTkFrame(self, fg_color="transparent", height=10).pack()

    def take_next(self):
        request = self.page.s.emergency.next_request(self.page.session)     # DEQUEUE
        if request is None:
            W.info("Queue empty", "There are no requests waiting.", self)
        else:
            W.info(f"Request from {request['first_name']} {request['last_name']}",
                   f"Received {when(request['created_at'])}\n\n{request['message']}\n\n"
                   f"Contact: {contact_line(request)}\n\n"
                   "It is now in your follow-ups. Mark it as done once you have contacted them.", self)
        self.draw()

    def mark_done(self, item):
        if not W.confirm("Mark as done", f"Have you contacted {item['first_name']}? "
                                         "They will see this request as done.", self):
            return
        try:
            self.page.s.emergency.mark_done(self.page.session, item["id"])
        except (NotFound, PermissionDenied) as problem:
            W.error("Not changed", str(problem), self)
        self.draw()


def contact_line(person):
    """'sara@example.com  ·  +44 7700900123' (phone left out if they didn't give one)."""
    phone = f"{person['phone_code']} {person['phone']}" if person.get("phone") else ""
    return "  ·  ".join(part for part in (person["email"], phone) if part)


class ProfessionalPage(BasePage):
    nav_key = "professional"

    def page_title(self):
        return "Your sessions"

    def build(self):
        professional = self.s.booking.professional_for(self.session)
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="both", expand=True)
        row.grid_columnconfigure(0, weight=3, uniform="p")
        row.grid_columnconfigure(1, weight=2, uniform="p")

        listing = W.Card(row)
        listing.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 8))
        W.heading(listing, professional["name"] if professional else "No counsellor profile linked", 18).pack(
            fill="x", padx=20, pady=(18, 8))
        self.appointments = self.s.booking.list_assigned(self.session)
        if not self.appointments:
            W.text(listing, "No appointments booked with you yet.", 12, T.MUTED).pack(fill="x", padx=20, pady=(0, 18))
        for appointment in self.appointments:
            tile = ctk.CTkFrame(listing, fg_color=T.FIELD, corner_radius=12)
            tile.pack(fill="x", padx=16, pady=3)
            W.text(tile, f"{when(appointment['start_at'])}  ·  {appointment['username']}  ·  {appointment['status']}", 12,
                   T.TEXT, weight="bold").pack(fill="x", padx=12, pady=(8, 0))
            W.text(tile, appointment["user_note"] or "No note from the client.", 11, T.MUTED, wraplength=440).pack(
                fill="x", padx=12, pady=(0, 8))
            W.make_clickable(tile, lambda a=appointment: self.edit(a))
        ctk.CTkFrame(listing, fg_color="transparent", height=10).pack()

        self.editor = W.Card(row)
        self.editor.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 8))
        W.text(self.editor, "Select an appointment to add notes.", 12, T.MUTED).pack(fill="x", padx=20, pady=20)
        QueuePanel(row, self).grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=(8, 0))

    def edit(self, appointment):
        W.clear(self.editor)
        W.heading(self.editor, f"{appointment['full_name']} · {when(appointment['start_at'])}", 15, wraplength=320).pack(
            fill="x", padx=20, pady=(18, 6))
        fields = {
            "therapist_notes": W.TextArea(self.editor, "Therapist Notes", 70, appointment["therapist_notes"]),
            "recommendation": W.TextArea(self.editor, "Recommendation", 50, appointment["recommendation"]),
            "treatment_plan": W.TextArea(self.editor, "Treatment Plan", 50, appointment["treatment_plan"]),
        }
        # "Suggested resource": label -> resources.id (the user gets a button that opens it)
        choices = dict(self.s.content.link_choices(self.session))
        current = next((label for label, rid in choices.items() if rid == appointment["resource_id"]), NO_RESOURCE)
        fields["resource"] = W.OptionField(self.editor, "Suggested resource", [NO_RESOURCE, *choices], current)
        fields["status"] = W.OptionField(self.editor, "Status", STATUSES, appointment["status"])
        for field in fields.values():
            field.pack(fill="x", padx=20, pady=3)

        def save():
            try:
                self.s.booking.save_notes(self.session, appointment["id"], fields["therapist_notes"].get(),
                                          fields["recommendation"].get(), fields["treatment_plan"].get(),
                                          fields["status"].get(), resource_id=choices.get(fields["resource"].get()))
            except (ValidationError, PermissionDenied) as problem:
                W.error("Not saved", str(problem), self)
                return
            W.info("Saved", "Saved. The client sees the recommendation, treatment plan and suggested "
                            "resource under 'Your appointments' - your therapist notes stay private.", self)
            self.app.show(self.app.current_route)

        W.primary_button(self.editor, "Save notes", save).pack(fill="x", padx=20, pady=(8, 18))
