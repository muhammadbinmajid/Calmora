import math
import tkinter as tk
import traceback
import webbrowser
from datetime import datetime

import customtkinter as ctk

from calmora import config
from calmora.core.database import Database
from calmora.core.permissions import NotFound, PermissionDenied
from calmora.core.services import Services
from calmora.gui import theme as T
from calmora.gui import widgets as W

STAFF_NAV_ITEMS = {
    "professional": [("professional", "My sessions"), ("news", "News/ Blogs"), ("resources", "Resources")],
    "admin": [("admin", "Admin"), ("content_admin", "Content"), ("news", "News/ Blogs"), ("resources", "Resources")],
}

NAV_ITEMS = [
    ("home", "Overview"),
    ("survey", "Mental health survey"),
    ("chat", "TheraBot"),
    ("booking", "Appointment Booking"),
    ("journal", "Journaling"),
    ("mood", "Mood Tracking"),
    ("goals", "Goal Tracking"),
    ("news", "News/ Blogs"),
    ("resources", "Resources"),
    ("focus", "Focus & calm"),
]


def build_routes():
    from calmora.gui.pages import (admin, auth_pages, booking, chatbot, content, content_admin, emergency,
                                   feelings, focus, goals, home, journal, mood, professional, settings, survey)
    return {
        "landing":         (auth_pages.LandingPage,          None,               False),
        "login":           (auth_pages.LoginPage,            None,               False),
        "signup":          (auth_pages.SignupPage,           None,               False),
        "home":            (home.HomePage,                   "wellbeing.use",    True),
        "feelings":        (feelings.FeelingsPage,           "wellbeing.use",    True),
        "settings":        (settings.SettingsPage,           "profile.edit",     True),
        "emergency":       (emergency.EmergencyPage,         "help.request",     True),
        "survey":          (survey.SurveyPage,               "survey.use",       True),
        "survey_questions": (survey.SurveyQuestionsPage,     "survey.use",       True),
        "survey_result":   (survey.SurveyResultPage,         "survey.use",       True),
        "chat":            (chatbot.ChatPage,                "chat.use",         True),
        "booking":         (booking.BookingHomePage,         "booking.create",   True),
        "booking_select":  (booking.SelectDoctorPage,        "booking.create",   True),
        "booking_form":    (booking.BookingFormPage,         "booking.create",   True),
        "booking_success": (booking.BookingSuccessPage,      "booking.own",      True),
        "booking_view":    (booking.ViewAppointmentsPage,    "booking.own",      True),
        "journal":         (journal.JournalPage,             "journal.use",      True),
        "mood":            (mood.MoodPage,                   "mood.use",         True),
        "goals":           (goals.GoalsPage,                 "goals.use",        True),
        "news":            (content.NewsPage,                "content.read",     True),
        "article":         (content.ArticlePage,             "content.read",     True),
        "resources":       (content.ResourcesPage,           "content.read",     True),
        "focus":           (focus.FocusPage,                 "wellbeing.use",    True),
        "professional":    (professional.ProfessionalPage,   "booking.assigned", True),
        "admin":           (admin.AdminPage,                 "admin.users",      True),
        "content_admin":   (content_admin.ContentAdminPage,  "content.manage",   True),
    }


class AppController(ctk.CTk):
    def __init__(self, db=None):
        super().__init__(fg_color=T.BG)
        if config.FIGMA_PIXELS:
            self.use_figma_pixels()
        T.load_fonts()
        self.db = db or Database()
        self.services = Services(self.db)
        self.services.chat.start_webhook()
        self.session = None
        self.routes = build_routes()
        self.current_route = None
        self.page = None
        self.shell = None

        self.title(config.APP_NAME)
        self.fit_to_screen()
        ctk.set_appearance_mode(self.db.get_setting("appearance", "Light"))
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        W.install_safe_click_focus(self)
        W.install_mac_label_fix()
        self.show("landing")

    ERROR_LOG = config.DATA_DIR / "error.log"

    def report_callback_exception(self, exc_type, exc_value, exc_traceback):
        try:
            details = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback, limit=40))
        except RecursionError:
            details = "".join(traceback.format_exception_only(exc_type, exc_value)) + \
                "(the traceback was too deep to write out)\n"
        try:
            config.DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(self.ERROR_LOG, "a", encoding="utf-8") as log:
                log.write(f"\n[{datetime.now():%d-%m-%Y %H:%M:%S}] {details}")
        except OSError:
            pass
        print(details)
        if issubclass(exc_type, tk.TclError) and "invalid command name" in str(exc_value):
            return
        try:
            W.error("Something went wrong",
                    f"That didn't work: {exc_value or exc_type.__name__}\n\n"
                    f"Nothing else was changed. Details were saved to {self.ERROR_LOG}.", self)
        except Exception:
            pass

    def use_figma_pixels(self):
        try:
            dpi = ctk.ScalingTracker.get_window_dpi_scaling(self)
        except Exception:
            return
        self._figma_dpi = None
        self._apply_figma_dpi(dpi)
        self.after(1000, self._watch_dpi)
        if config.ZOOM_TO_FIT:
            self._zoom_job = None
            self.bind("<Configure>", self._on_window_resize, add="+")
            self.bind("<Map>", self._on_window_shown, add="+")

    def _apply_figma_dpi(self, dpi, force=False):
        if dpi and (force or dpi != self._figma_dpi):
            self._figma_dpi = dpi
            ctk.set_widget_scaling(self.zoom / dpi)
            ctk.set_window_scaling(1 / dpi)

    def _set_scaling(self, new_widget_scaling, new_window_scaling):
        try:
            unchanged = abs(new_window_scaling - self._get_window_scaling()) < 1e-9
        except AttributeError:
            unchanged = False
        if unchanged:
            super(ctk.CTk, self)._set_scaling(new_widget_scaling, new_window_scaling)
        else:
            super()._set_scaling(new_widget_scaling, new_window_scaling)

    zoom = 1.0

    _last_window_size = None

    def _on_window_resize(self, event=None):
        if getattr(event, "widget", self) is not self:
            return
        size = (getattr(event, "width", None), getattr(event, "height", None))
        if event is not None and size == self._last_window_size:
            return
        self._last_window_size = size
        if self._zoom_job:
            self.after_cancel(self._zoom_job)
        self._zoom_job = self.after(300, self._update_zoom)

    def _on_window_shown(self, event=None):
        if getattr(event, "widget", self) is self:
            self.after(150, W.repaint_scroll_areas)

    def _is_minimised(self):
        try:
            return self.state() == "iconic" or self.winfo_width() < 200 or self.winfo_height() < 200
        except Exception:
            return False

    def _update_zoom(self):
        self._zoom_job = None
        if self._is_minimised():
            return
        width, height = self.winfo_width(), self.winfo_height()
        target = min(width / config.WINDOW_WIDTH, height / config.WINDOW_HEIGHT)
        target = max(1.0, min(config.MAX_ZOOM, math.floor(target * 20 + 1e-6) / 20))
        if abs(target - self.zoom) < 0.01 or not self._figma_dpi:
            W.repaint_scroll_areas()
            return
        self.zoom = target
        route = self.current_route
        kwargs = dict(getattr(self.page, "route_kwargs", {}) or {})
        self._keep_inputs()
        W.close_popups()
        for part in (self.page, self.shell):
            if part is not None:
                W.disarm_click_animations(part)
                part.destroy()
        self.page = self.shell = None
        ctk.set_widget_scaling(self.zoom / self._figma_dpi)
        if route:
            self.show(route, **kwargs)
        self.after(200, W.repaint_scroll_areas)

    def _watch_dpi(self):
        try:
            dpi = ctk.ScalingTracker.window_dpi_scaling_dict.get(self)
            if dpi:
                self._apply_figma_dpi(dpi)
            self.after(1000, self._watch_dpi)
        except Exception:
            pass

    def fit_to_screen(self):
        try:
            scaling = ctk.ScalingTracker.get_window_scaling(self)
        except Exception:
            scaling = 1.0
        screen_w = self.winfo_screenwidth() / scaling
        screen_h = self.winfo_screenheight() / scaling
        width = int(min(config.WINDOW_WIDTH, screen_w - 40))
        height = int(min(config.WINDOW_HEIGHT, screen_h - 110))
        x = int(max(0, (screen_w - width) / 2) * scaling)
        y = int(max(0, (screen_h - height - 70) / 2) * scaling)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(min(config.WINDOW_MIN_WIDTH, width), min(config.WINDOW_MIN_HEIGHT, height))

    def show(self, route, **kwargs):
        self._pending_page = (route, kwargs)
        if not getattr(self, "_show_queued", False):
            self._show_queued = True
            self.after_idle(self._run_pending)

    def _run_pending(self):
        if getattr(self, "_building_page", False):
            return
        while self._show_queued:
            self._show_queued = False
            route, kwargs = self._pending_page
            self._building_page = True
            try:
                self._show_now(route, kwargs)
            finally:
                self._building_page = False

    def _show_now(self, route, kwargs):
        if route not in self.routes:
            route = "home" if self.session else "landing"
        page_class, permission, uses_shell = self.routes[route]
        W.close_popups()

        if permission and self.session is None:
            route, page_class, uses_shell, kwargs = "login", self.routes["login"][0], False, {}
        elif permission and not self.session.can(permission):
            W.warning("Not available", "Your account does not have access to that page.",
                                   parent=self)
            return

        if self.page is not None:
            W.disarm_click_animations(self.page)
            self.page.destroy()
            self.page = None

        try:
            if uses_shell:
                if self.shell is not None and self.shell.session is not self.session:
                    W.disarm_click_animations(self.shell)
                    self.shell.destroy()
                    self.shell = None
                if self.shell is None:
                    self.shell = Shell(self)
                    self.shell.pack(fill="both", expand=True)
                self.shell.sidebar.highlight(getattr(page_class, "nav_key", route))
                self.page = page_class(self.shell.content, self, **kwargs)
            else:
                if self.shell is not None:
                    W.disarm_click_animations(self.shell)
                    self.shell.destroy()
                    self.shell = None
                self.page = page_class(self, self, **kwargs)
        except (NotFound, PermissionDenied) as problem:
            W.warning("Not available", str(problem), parent=self)
            if self.session and route != self.home_route():
                self.show(self.home_route())
            return
        self.page.pack(fill="both", expand=True)
        self.current_route = route
        self._restore_inputs(route)
        self.after(120, W.repaint_scroll_areas)

    def refresh(self):
        if self.current_route:
            self._keep_inputs()
            self.show(self.current_route, **getattr(self.page, "route_kwargs", {}))

    _saved_inputs = None

    @staticmethod
    def _inputs(page):
        found, stack = [], [page]
        while stack:
            widget = stack.pop(0)
            if isinstance(widget, (ctk.CTkEntry, ctk.CTkTextbox, ctk.CTkCheckBox, ctk.CTkRadioButton, W.Select)):
                found.append(widget)
                continue
            try:
                stack[0:0] = widget.winfo_children()
            except Exception:
                pass
        return found

    @staticmethod
    def _read(widget):
        if isinstance(widget, ctk.CTkEntry):
            return widget.get()
        if isinstance(widget, ctk.CTkTextbox):
            try:
                if widget.tag_ranges("hint"):
                    return None
            except Exception:
                pass
            return widget.get("1.0", "end-1c")
        if isinstance(widget, ctk.CTkRadioButton):
            try:
                return widget.cget("variable").get() == widget.cget("value")
            except Exception:
                return None
        return widget.get()

    def _keep_inputs(self):
        if self.page is None:
            return
        keep = getattr(self.page, "keep_state", None)
        try:
            extra = keep() if keep else None
        except Exception:
            extra = None
        self._saved_inputs = (self.current_route,
                              [(type(w).__name__, self._read(w)) for w in self._inputs(self.page)], extra)

    def _restore_inputs(self, route):
        saved, self._saved_inputs = self._saved_inputs, None
        if not saved or saved[0] != route:
            return
        widgets = self._inputs(self.page)
        if [type(w).__name__ for w in widgets] != [kind for kind, _ in saved[1]]:
            return
        extra = saved[2] if len(saved) > 2 else None
        for widget, (_kind, value) in zip(widgets, saved[1]):
            if value is None:
                continue
            try:
                if isinstance(widget, ctk.CTkEntry):
                    if value != widget.get():
                        W.reset_entry(widget, value)
                elif isinstance(widget, ctk.CTkTextbox):
                    widget.delete("1.0", "end")
                    widget.insert("1.0", value)
                elif isinstance(widget, ctk.CTkRadioButton):
                    if value:
                        widget.select()
                elif isinstance(widget, ctk.CTkCheckBox):
                    if value != widget.get():
                        widget.select() if value else widget.deselect()
                        if widget.cget("command"):
                            widget.cget("command")()
                elif isinstance(widget, W.Select):
                    widget.set(value)
            except Exception:
                continue
        restore = getattr(self.page, "restore_state", None)
        if restore and extra is not None:
            try:
                restore(extra)
            except Exception:
                pass
        hook = getattr(self.page, "after_inputs_restored", None)
        if hook:
            hook()

    def home_route(self):
        if self.session is None:
            return "landing"
        if self.session.can("wellbeing.use"):
            return "home"
        return "admin" if self.session.can("admin.users") else "professional"

    def emergency(self):
        if self.session is not None and self.session.can("help.request"):
            self.show("emergency")
        else:
            self.sos()

    def login(self, session):
        self.session = session
        self.use_saved_appearance()
        self.show(self.home_route())

    def use_saved_appearance(self):
        mode = self.services.auth.get_profile(self.session)["appearance"]
        self.db.set_setting("appearance", mode)
        if ctk.get_appearance_mode() != mode:
            ctk.set_appearance_mode(mode)

    def logout(self):
        if not W.confirm("Log out", "Do you want to log out?", parent=self):
            return
        self.session = None
        self.show("landing")

    def update_session(self, session):
        self.session = session
        if self.shell:
            self.shell.session = session
            self.shell.sidebar.refresh_name()

    def set_appearance(self, mode):
        if self.session is not None:
            self.services.auth.set_appearance(self.session, mode)
        else:
            self.db.set_setting("appearance", mode)
        self.focus_set()
        self.after(10, lambda: self._apply_appearance(mode))

    def _apply_appearance(self, mode):
        ctk.set_appearance_mode(mode)
        self.after(120, self.refresh)

    def open_url(self, url):
        if self.services.content.is_safe_url(url):
            webbrowser.open(url)
        else:
            W.warning("Link", "This link can't be opened.", parent=self)

    def sos(self):
        SOSDialog(self)

    def on_close(self):
        self.services.chat.stop_webhook()
        self.db.close()
        self.destroy()


class Shell(ctk.CTkFrame):
    def __init__(self, app):
        super().__init__(app, fg_color=T.BG, corner_radius=0)
        self.session = app.session
        self.sidebar = Sidebar(self, app)
        self.sidebar.pack(side="left", fill="y")
        self.content = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0)
        self.content.pack(side="left", fill="both", expand=True)


class NavItem(ctk.CTkFrame):
    BORDER = ("#3D6E60", "#2C5348")

    def __init__(self, parent, number, label, command):
        super().__init__(parent, height=36, corner_radius=10, fg_color="transparent", border_width=1,
                         border_color=T.SIDEBAR)
        self.pack_propagate(False)
        self.active = False
        self.number = ctk.CTkLabel(self, text=f"{number:02d}", width=22, height=32, anchor="w", font=T.font(10),
                                   text_color=T.SIDEBAR_MUTED, fg_color="transparent")
        self.number.pack(side="left", padx=(12, 8))
        self.label = ctk.CTkLabel(self, text=label, anchor="w", height=32, font=T.font(13),
                                  text_color=T.SIDEBAR_TEXT, fg_color="transparent")
        self.label.pack(side="left", fill="x", expand=True, padx=(0, 10), pady=1)
        W.make_clickable(self, command)
        for part in (self, self.number, self.label):
            part.bind("<Enter>", lambda _e=None: self.active or self.configure(fg_color=T.SIDEBAR_HOVER), add="+")
            part.bind("<Leave>", lambda _e=None: self.active or self.configure(fg_color="transparent"), add="+")

    def set_active(self, active):
        self.active = active
        self.configure(fg_color=T.SIDEBAR_ACTIVE if active else "transparent",
                       border_color=self.BORDER if active else T.SIDEBAR)
        self.label.configure(font=T.font(13, "bold" if active else "normal"))
        self.number.configure(text_color=T.SIDEBAR_TEXT if active else T.SIDEBAR_MUTED)


class Sidebar(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, width=T.SIDEBAR_WIDTH, fg_color=T.SIDEBAR, bg_color=T.SIDEBAR,
                         corner_radius=0)
        self.pack_propagate(False)
        self.app = app
        self.buttons = {}

        ctk.CTkLabel(self, text=config.APP_NAME, font=T.font(24, "bold", serif=True),
                     text_color=T.SIDEBAR_TEXT, anchor="w").pack(fill="x", padx=22, pady=(26, 0))
        self.tagline = ctk.CTkLabel(self, text="", font=T.font(11), text_color=T.SIDEBAR_MUTED, anchor="w")
        self.tagline.pack(fill="x", padx=22)
        self.refresh_name()
        W.eyebrow(self, "Your space", T.SIDEBAR_MUTED).pack(fill="x", padx=22, pady=(26, 8))

        items = STAFF_NAV_ITEMS.get(app.session.role, NAV_ITEMS)
        for number, (route, label) in enumerate(items, start=1):
            item = NavItem(self, number, label, lambda r=route: app.show(r))
            item.pack(fill="x", padx=12, pady=1)
            self.buttons[route] = item

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=12, pady=12)
        card = ctk.CTkFrame(bottom, fg_color=T.SIDEBAR_CARD, corner_radius=14)
        card.pack(fill="x", pady=(0, 10))
        self.companion = ctk.CTkLabel(card, text="", font=T.font(26), text_color=T.SIDEBAR_TEXT, width=40)
        self.card_title = ctk.CTkLabel(card, text="", font=T.font(13, "bold"), text_color=T.SIDEBAR_TEXT,
                                       anchor="w")
        self.card_title.pack(fill="x", padx=14, pady=(12, 2))
        ctk.CTkLabel(card, text="Go gently. Progress takes time.", font=T.font(11),
                     text_color=T.SIDEBAR_MUTED, anchor="w").pack(fill="x", padx=14, pady=(0, 12))
        self.refresh_companion()
        icons = ctk.CTkFrame(bottom, fg_color="transparent")
        icons.pack(fill="x")
        icons.grid_columnconfigure((0, 1, 2), weight=1, uniform="icon")
        light, peach = ("#E8F0EC", "#E8F0EC"), ("#F2B48C", "#F2B48C")
        for column, (name, label, command) in enumerate((("home", "Home", lambda: app.show(app.home_route())),
                                                         ("gear", "Settings", lambda: app.show("settings")),
                                                         ("logout", "Log out", app.logout))):
            ctk.CTkButton(icons, text=label, image=W.named_icon(name, 20, light), compound="top", height=52,
                          width=60, corner_radius=12, fg_color=T.SIDEBAR_CARD, hover_color=T.SIDEBAR_ACTIVE,
                          text_color=light, font=T.font(11, "bold"), command=command).grid(
                row=0, column=column, padx=3, sticky="ew")
        ctk.CTkButton(icons, text="  Emergency", image=W.named_icon("alert", 20, peach), compound="left",
                      height=40, corner_radius=12, fg_color=T.SIDEBAR_CARD, hover_color=T.SIDEBAR_ACTIVE,
                      text_color=peach, font=T.font(12, "bold"), command=app.sos).grid(
            row=1, column=0, columnspan=3, padx=3, pady=(6, 0), sticky="ew")

    def refresh_name(self):
        session = self.app.session
        self.tagline.configure(text=f"Hi {session.first_name} · {config.APP_TAGLINE}" if session
                               else config.APP_TAGLINE)
        if hasattr(self, "companion"):
            self.refresh_companion()

    def refresh_companion(self):
        pet = ""
        try:
            pet = self.app.services.auth.get_profile(self.app.session)["pet_avatar"]
        except Exception:
            pet = ""
        emoji, _, animal = pet.partition(" ")
        if emoji:
            self.companion.configure(text=emoji)
            self.companion.pack(side="left", padx=(12, 0), before=self.card_title)
            self.card_title.configure(text=f"Your {animal.lower() or 'companion'} is with you.")
        else:
            self.companion.pack_forget()
            self.card_title.configure(text="A moment for yourself.")

    def highlight(self, route):
        for name, item in self.buttons.items():
            item.set_active(name == route)


class BasePage(ctk.CTkFrame):
    nav_key = None
    eyebrow_text = "Your well-being, at your pace"
    subtitle = "Take a moment. You're in the right place."
    scrollable = True

    def __init__(self, parent, app, **kwargs):
        super().__init__(parent, fg_color=T.BG, corner_radius=0)
        self.app = app
        self.s = app.services
        self.session = app.session
        self.route_kwargs = kwargs
        self._header()
        if self.scrollable:
            self.body = W.ScrollFrame(self, fg_color=T.BG)
        else:
            self.body = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0)
        self.body.pack(fill="both", expand=True, padx=(40, 40 - W.ScrollFrame.GUTTER if self.scrollable else 40),
                       pady=(0, 40))
        self.build(**kwargs)

    def page_title(self):
        return "Calmora"

    def back_link(self):
        return None

    def _header(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=(40, 40), pady=(27, 31))
        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        back = self.back_link()
        if back:
            text, command = back
            link = W.link_button(left, f"←  {text}", command, T.PRIMARY, 12)
            link.configure(height=28)
            link.pack(anchor="w", padx=(0, 0))
        else:
            W.eyebrow(left, self.eyebrow_text, T.MUTED, 11).pack(fill="x")
        W.heading(left, self.page_title(), 32, serif=True).pack(fill="x", pady=(8, 0))
        W.text(left, self.subtitle, 14, T.MUTED).pack(fill="x", pady=(2, 0))
        SpaceMenu(bar, self.app).pack(side="right", anchor="n", pady=(8, 0))

    def build(self, **kwargs):
        raise NotImplementedError


class SpaceMenu(W.Select):
    def __init__(self, parent, app):
        dark = ctk.get_appearance_mode() == "Dark"
        self.actions = {
            "Profile & settings": lambda: app.show("settings"),
            "Emergency help": app.emergency,
            "Switch to light mode" if dark else "Switch to dark mode":
                lambda: app.set_appearance("Light" if dark else "Dark"),
            "Log out": app.logout,
        }
        super().__init__(parent, list(self.actions), command=lambda choice: self.actions[choice](),
                         width=144, height=40, fg_color=T.SURFACE, hover_color=T.GREEN, corner_radius=20,
                         font_size=13, bold=True, static_text="Your space",
                         list_width=200, list_font_size=12, row_height=32)


class SOSDialog(W.Popup):
    def __init__(self, app):
        super().__init__(app, "Emergency assistance", 520, 560)
        region = app.services.emergency.user_region(app.session)
        contacts = app.services.emergency.contacts_for_region(region)
        ctk.CTkLabel(self, text="IMMEDIATE SUPPORT", font=T.font(11, "bold"), text_color=T.DANGER,
                     anchor="w").pack(fill="x", padx=24)
        ctk.CTkLabel(self, text="If you are in danger, call now.", font=T.font(22, "bold"), text_color=T.TEXT,
                     anchor="w").pack(fill="x", padx=24, pady=(6, 0))
        intro = ctk.CTkLabel(self, text=f"Region: {region}. These numbers are free. If someone is hurt or at "
                                        "risk, call your local emergency number straight away.",
                             font=T.font(13), text_color=T.MUTED, anchor="w", justify="left")
        intro.pack(fill="x", padx=24, pady=(6, 12))
        W.auto_wrap(intro, self, minus=48)
        W.primary_button(self, "Close", self.destroy).pack(side="bottom", fill="x", padx=24, pady=(10, 20))
        if any(not c["verified"] for c in contacts):
            ctk.CTkLabel(self, text="Regional guidance needs verification before launch.", font=T.font(11),
                         text_color=T.DANGER, anchor="w").pack(side="bottom", fill="x", padx=24)
        listing = W.ScrollFrame(self, fg_color=T.SURFACE)
        listing.pack(fill="both", expand=True, padx=(24, 24 - W.ScrollFrame.GUTTER))
        for contact in contacts:
            row = ctk.CTkFrame(listing, fg_color=T.ROSE if contact["kind"] == "emergency" else T.GREEN,
                               corner_radius=14)
            row.pack(fill="x", pady=(0, 8))
            ctk.CTkLabel(row, text=contact["label"], font=T.font(14, "bold"), text_color=T.TEXT,
                         anchor="w").pack(fill="x", padx=16, pady=(10, 0))
            line = ctk.CTkLabel(row, text=f"{contact['number']}  ·  {contact['description']}", font=T.font(13),
                                text_color=T.BODY, anchor="w", justify="left")
            line.pack(fill="x", padx=16, pady=(0, 10))
            W.auto_wrap(line, row, minus=32)
