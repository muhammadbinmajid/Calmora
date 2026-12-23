"""
emergency.py - Emergency Assistance page   (Figma: "You don't have to face this alone")
======================================================================================

[ rose card: "In a crisis right now?" + regional numbers + SOS button ]  [ green: "Call your people" ]
[ white card: "While you reach out" + non-urgent follow-up request (FIFO queue) ]

SAFETY DESIGN
    * SOS opens the numbers immediately (app.sos) - it never waits in any queue.
    * The follow-up request is clearly labelled NON-urgent and joins a FIFO
      queue that support professionals work through oldest-first.
    * Numbers are marked "needs verification" until checked (as in the Figma).
"""

import customtkinter as ctk

from calmora.core.permissions import ValidationError
from calmora.core.security import to_display_date
from calmora.gui import layout as L
from calmora.gui import theme as T
from calmora.gui import widgets as W
from calmora.gui.app import BasePage


class EmergencyPage(BasePage):
    nav_key = None

    def page_title(self):
        return "You don't have to face this alone"

    def build(self):
        """
        Figma "You don't have to face this alone":
            rose   576 x 416  "IMMEDIATE SUPPORT" (+ region), 28 px title, 18 px line,
                              cream box with the numbers, "SOS · Emergency assistance"
            green  368 x 416  "YOU ARE NOT ALONE", "Call your people.", "HELP · Reach a trusted person"
                              (+ your trusted people and "+ Add a trusted person")
            white  968 wide   "While you reach out" + the NON-urgent follow-up request, waves
        """
        e = self.s.emergency
        region = e.user_region(self.session)
        contacts = e.contacts_for_region(region)
        row, (crisis, people) = L.card_row(self.body, (576, 368), 416, (T.ROSE, T.GREEN), "emergency", grow=True)
        row.pack(fill="x")

        # ---- rose: crisis --------------------------------------------------------------
        top = ctk.CTkFrame(crisis, fg_color="transparent")
        top.pack(fill="x", padx=32, pady=(32, 0))
        L.label(top, "IMMEDIATE SUPPORT", 11, T.DANGER, "bold", 15).pack(side="left")
        region_menu = W.Select(top, e.regions(), region, command=self.change_region, width=140, height=30,
                               fg_color=T.SURFACE, hover_color=T.PEACH, font_size=12)
        region_menu.pack(side="right")
        L.label(top, "Region", 12, T.MUTED).pack(side="right", padx=8)
        L.label(crisis, "In a crisis right now?", 28, T.TEXT, "bold", 36).pack(fill="x", padx=32, pady=(14, 0))
        line = L.label(crisis, "If you're in immediate danger, contact your local emergency services.", 18, T.TEXT)
        line.pack(fill="x", padx=32, pady=(10, 0))
        W.auto_wrap(line, crisis, minus=64)
        numbers = ctk.CTkFrame(crisis, fg_color=T.CREAM, corner_radius=20)
        numbers.pack(fill="x", padx=32, pady=(16, 0))
        if any(not c["verified"] for c in contacts):
            L.label(numbers, "Regional guidance needs verification", 13, T.DANGER, "bold", 17).pack(
                fill="x", padx=16, pady=(16, 4))
        for contact in contacts:
            text = L.label(numbers, f"{contact['label']}:  {contact['number']}  —  {contact['description']}", 12,
                           T.TEXT)
            text.pack(fill="x", padx=16, pady=(2, 0))
            W.auto_wrap(text, numbers, minus=32)
        note = L.label(numbers, "Confirm the correct service, region, hours and availability before launch.", 12,
                       T.MUTED)
        note.pack(fill="x", padx=16, pady=(6, 16))
        W.auto_wrap(note, numbers, minus=32)
        L.figma_button(crisis, "SOS  ·  Emergency assistance", self.app.sos).pack(fill="x", padx=32, pady=(12, 32))

        # ---- green: your people ------------------------------------------------------------
        L.label(people, "YOU ARE NOT ALONE", 11, T.PRIMARY, "bold", 15).pack(fill="x", padx=28, pady=(32, 0))
        L.label(people, "Call your people.", 28, T.TEXT, "bold", 36).pack(fill="x", padx=28, pady=(12, 0))
        intro = L.label(people, "Feeling unwell or discomforted right now? Call your people right now.", 16,
                        T.MUTED)
        intro.pack(fill="x", padx=28, pady=(10, 0))
        W.auto_wrap(intro, people, minus=56)
        L.figma_button(people, "HELP  ·  Reach a trusted person", self.show_people).pack(fill="x", padx=28,
                                                                                    pady=(16, 0))
        self.people_list = ctk.CTkFrame(people, fg_color="transparent")
        self.people_list.pack(fill="x", padx=28, pady=(10, 0))
        W.link_button(people, "+  Add a trusted person", lambda: TrustedContactDialog(self), T.PRIMARY, 13).pack(
            anchor="w", padx=26, pady=(4, 28))
        self.draw_people()

        # ---- white: while you reach out ------------------------------------------------------
        reach = L.card(self.body)
        reach.pack(fill="x", pady=(L.GAP, 0))
        W.Wave(reach, 52, rounded=True, radius=L.CARD_RADIUS).pack(side="bottom", fill="x")
        L.label(reach, "While you reach out", 20, T.TEXT, "bold", 26).pack(fill="x", padx=L.PAD, pady=(28, 0))
        L.label(reach, "If you can, move to a safer place and stay with someone you trust.", 16, T.MUTED,
                height=22).pack(fill="x", padx=L.PAD, pady=(12, 0))
        L.label(reach, "These tools are not a substitute for emergency or professional care.", 13, T.MUTED,
                height=17).pack(fill="x", padx=L.PAD, pady=(10, 0))
        # Not in the Figma: the non-urgent follow-up request (FIFO queue for support staff)
        L.label(reach, "Not urgent? Ask our support team to follow up with you (answered in the order received):",
                13, T.TEXT, "bold", 17).pack(fill="x", padx=L.PAD, pady=(18, 0))
        self.request = W.TextArea(reach, "", 60)
        self.request.pack(fill="x", padx=L.PAD, pady=(6, 0))
        L.figma_button(reach, "Request a follow-up", self.send_request, primary=False, align="center",
                       width=200).pack(anchor="w", padx=L.PAD, pady=(10, 0))
        mine = e.my_requests(self.session)
        if mine:
            L.label(reach, "Your requests: " + ", ".join(f"{to_display_date(r['created_at'][:10])} ({r['stage']}"
                                                         f"{', via TheraBot' if r.get('source') == 'therabot' else ''})"
                                                         for r in mine[:4]), 12, T.MUTED).pack(
                fill="x", padx=L.PAD, pady=(8, 0))
        ctk.CTkFrame(reach, fg_color="transparent", height=12).pack()

    def change_region(self, region):
        self.s.emergency.set_region(self.session, region)
        self.app.show("emergency")

    def draw_people(self):
        W.clear(self.people_list)
        for person in self.s.emergency.trusted_contacts(self.session):
            line = ctk.CTkFrame(self.people_list, fg_color="transparent")
            line.pack(fill="x", pady=1)
            L.label(line, f"{person['name']} ({person['relationship'] or 'trusted'}):  {person['phone']}", 13,
                    T.TEXT, wraplength=230).pack(side="left")
            W.link_button(line, "remove", lambda p=person["id"]: self.remove_person(p), T.MUTED, 10).pack(side="right")

    def show_people(self):
        people = self.s.emergency.trusted_contacts(self.session)
        if not people:
            TrustedContactDialog(self)
            return
        W.info("Your trusted people", "\n".join(f"{p['name']}: {p['phone']}" for p in people) +
               "\n\nCall or message one of them now. You don't have to explain everything.", self)

    def remove_person(self, contact_id):
        self.s.emergency.remove_trusted_contact(self.session, contact_id)
        self.draw_people()

    def send_request(self):
        try:
            self.s.emergency.request_follow_up(self.session, self.request.get())
        except ValidationError as problem:
            self.request.set_error(problem.first_message)
            return
        W.info("Request sent", "A support professional will follow up. If things get worse, use SOS.", self)
        self.app.show("emergency")


class TrustedContactDialog(W.Popup):
    def __init__(self, page):
        super().__init__(page, "Add a trusted person", 380, 360)
        self.page = page
        self.fields = {"name": W.Field(self, "Name", "e.g. Mum, Sara"),
                       "phone": W.Field(self, "Phone", "Their number"),
                       "relationship": W.Field(self, "Relationship (optional)", "e.g. Parent, friend")}
        for field in self.fields.values():
            field.pack(fill="x", padx=20, pady=5)
        W.primary_button(self, "Save", self.save).pack(fill="x", padx=20, pady=14)

    def save(self):
        try:
            self.page.s.emergency.add_trusted_contact(self.page.session, self.fields["name"].get(),
                                                      self.fields["phone"].get(), self.fields["relationship"].get())
        except ValidationError as problem:
            W.show_validation(problem, self.fields, self)
            return
        self.destroy()
        self.page.draw_people()
