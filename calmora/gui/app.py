"""
app.py - AppController: the ONE window, the router, the sidebar, and SOS
========================================================================

A-LEVEL CONCEPTS: OOP (encapsulation, inheritance), dictionary lookup routing

ONE WINDOW ONLY
    The original prototype opened a new ctk.CTk() window for every screen.
    Tkinter is designed for exactly ONE root window per program, so here the
    AppController IS the only root (it inherits from ctk.CTk). Screens are
    CTkFrame classes that are swapped in and out of it.

ROUTING (dictionary lookup)
    ROUTES maps a route name to (PageClass, permission_needed, uses_shell):
        "mood": (MoodPage, "mood.use", True)
    show("mood") looks the name up (O(1)), checks the user is logged in and
    allowed, destroys the old page and creates the new one. Pages call
    app.show("booking_form", professional_id=2) to navigate - they never create
    other pages themselves (low coupling).

SHELL
    Logged-in pages sit inside a "shell": the green Sidebar on the left and the
    content area on the right. Landing/Login/Sign-up are full-window instead.

STATE THE CONTROLLER OWNS (encapsulation - pages ask the controller)
    self.db        the Database
    self.services  all business-logic services
    self.session   who is logged in (None when logged out)
"""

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

# (route, label) for the 10 numbered sidebar items, in Figma order.
# Staff accounts get their own short sidebar: their work page + reading content.
# (Their personal-feature permissions are removed in permissions.py as well.)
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
    """Import the page classes and return the route table (kept in a function to avoid import cycles)."""
    from calmora.gui.pages import (admin, auth_pages, booking, chatbot, content, content_admin, emergency,
                                   feelings, focus, goals, home, journal, mood, professional, settings, survey)
    return {
        # route            (page class,                     permission,         shell?)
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
    """The application window and the object every page talks to."""

    def __init__(self, db=None):
        super().__init__(fg_color=T.BG)
        if config.FIGMA_PIXELS:
            self.use_figma_pixels()
        T.load_fonts()                       # Fraunces + Inter from calmora/assets/fonts
        self.db = db or Database()
        self.services = Services(self.db)
        # TheraBot: if Landbot is configured, start listening for its replies
        # (does nothing when LANDBOT_TOKEN isn't set; problems are shown on the TheraBot page)
        self.services.chat.start_webhook()
        self.session = None
        self.routes = build_routes()
        self.current_route = None
        self.page = None
        self.shell = None

        self.title(config.APP_NAME)
        self.fit_to_screen()
        ctk.set_appearance_mode(self.db.get_setting("appearance", "Light"))   # remembered preference
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        W.install_safe_click_focus(self)
        W.install_mac_label_fix()              # macOS: room for g / p / y in every label
        self.show("landing")

    # ------------------------------------------------------------ error safety net
    ERROR_LOG = config.DATA_DIR / "error.log"

    def report_callback_exception(self, exc_type, exc_value, exc_traceback):
        """
        Tk calls this when a button/key handler raises an error it didn't expect.
        By default Tk only prints the error in the command window - so a failed
        Save looked like "nothing happened". Here every such error is:
          1. written in full to Calmora/data/error.log (date, time, traceback), and
          2. shown in the window in plain words, so the user knows it didn't work.
        Tk's own "invalid command name" noise (an animation finishing on a widget
        that was already destroyed) is only logged - it never affects the user.
        """
        try:
            details = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback, limit=40))
        except RecursionError:                         # the stack is too deep even to describe
            details = "".join(traceback.format_exception_only(exc_type, exc_value)) + \
                "(the traceback was too deep to write out)\n"
        try:
            config.DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(self.ERROR_LOG, "a", encoding="utf-8") as log:
                log.write(f"\n[{datetime.now():%d-%m-%Y %H:%M:%S}] {details}")
        except OSError:
            pass                                       # never let logging itself crash the app
        print(details)                                 # still visible in the command window
        if issubclass(exc_type, tk.TclError) and "invalid command name" in str(exc_value):
            return
        try:
            W.error("Something went wrong",
                    f"That didn't work: {exc_value or exc_type.__name__}\n\n"
                    f"Nothing else was changed. Details were saved to {self.ERROR_LOG}.", self)
        except Exception:                              # the dialog itself failed - the log still has it
            pass

    def use_figma_pixels(self):
        """
        Undo Windows display scaling so Figma sizes are drawn 1:1.

        CustomTkinter's real scale = (display scaling, e.g. 1.25) x (its own
        widget/window scaling, normally 1.0). Setting its own scaling to
        1 / 1.25 makes the product exactly 1.0. Must run before any page is built.
        """
        try:
            dpi = ctk.ScalingTracker.get_window_dpi_scaling(self)
        except Exception:                 # older CustomTkinter / test stub
            return
        self._figma_dpi = None
        self._apply_figma_dpi(dpi)
        self.after(1000, self._watch_dpi)
        if config.ZOOM_TO_FIT:
            self._zoom_job = None
            self.bind("<Configure>", self._on_window_resize, add="+")
            # Restored from the taskbar (un-minimised): repaint the scrolling lists,
            # which Windows sometimes leaves blank when the window reappears.
            self.bind("<Map>", self._on_window_shown, add="+")

    def _apply_figma_dpi(self, dpi, force=False):
        """
        CustomTkinter's real size = display scaling (dpi) x its own widget scaling.
        Widgets:  dpi x (zoom / dpi) = zoom   (1.0 = exact Figma pixels)
        Window:   dpi x (1 / dpi)    = 1.0    (window sizes stay in real pixels, so
                                                zooming never resizes the window itself)
        """
        if dpi and (force or dpi != self._figma_dpi):
            self._figma_dpi = dpi
            ctk.set_widget_scaling(self.zoom / dpi)
            ctk.set_window_scaling(1 / dpi)

    def _set_scaling(self, new_widget_scaling, new_window_scaling):
        """
        CustomTkinter calls this on the main window EVERY time any scaling is set -
        including our zoom, which changes only the size of the widgets. Its version
        then forces the window to its current size (minsize = maxsize = size for one
        second, then geometry). On a MAXIMISED window that made the whole window jump
        and repaint, and could leave parts (like the "My Notes" list) unpainted.
        So: when the WINDOW scaling hasn't changed, only record the new values and
        leave the window alone. A real change (moving to another screen) still
        goes through CustomTkinter's normal code.
        """
        try:
            unchanged = abs(new_window_scaling - self._get_window_scaling()) < 1e-9
        except AttributeError:
            unchanged = False
        if unchanged:
            super(ctk.CTk, self)._set_scaling(new_widget_scaling, new_window_scaling)   # values only
        else:
            super()._set_scaling(new_widget_scaling, new_window_scaling)

    # ------------------------------------------------------------- zoom to fit
    zoom = 1.0

    _last_window_size = None

    def _on_window_resize(self, event=None):
        """Window resized or maximised: work out the zoom once the resizing stops."""
        if getattr(event, "widget", self) is not self:
            return
        # Windows also sends <Configure> when nothing changed size (e.g. a page asked
        # for a different height). Re-checking the zoom then repainted the lists,
        # which made another such event - a repaint every 300 ms that never stopped.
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
        """True while the window is minimised to the taskbar (it then reports a tiny size)."""
        try:
            return self.state() == "iconic" or self.winfo_width() < 200 or self.winfo_height() < 200
        except Exception:                          # noqa: BLE001 - window closing / test stand-in
            return False

    def _update_zoom(self):
        """
        zoom = how much bigger than the 1280 x 832 Figma frame the window is,
        rounded DOWN to 0.05 so tiny resizes don't trigger a re-zoom. Re-zooming
        rebuilds the current page (canvas drawings need the new size).

        It is done in ONE pass: the page and sidebar are taken down FIRST, then the
        zoom is changed, then they are built again at the new size. (Before, the zoom
        was changed with everything still on screen - CustomTkinter resized every
        widget one by one - and then the page was rebuilt anyway, so you could see
        the screen being drawn twice.)
        """
        self._zoom_job = None
        if self._is_minimised():
            # Minimised: Windows reports a tiny size. Zooming to that and back on
            # restore rebuilt the page while it was hidden - sometimes it then wasn't
            # painted. Leave everything as it is; the restore is handled by <Map>.
            return
        width, height = self.winfo_width(), self.winfo_height()       # real pixels
        target = min(width / config.WINDOW_WIDTH, height / config.WINDOW_HEIGHT)
        # Round DOWN to the 0.05 step (never up): rounding up made the page a few
        # pixels taller than the window, so a scrollbar appeared and the bottom
        # was cut off. The tiny 1e-6 stops 1.2 becoming 1.15 through float error.
        target = max(1.0, min(config.MAX_ZOOM, math.floor(target * 20 + 1e-6) / 20))
        if abs(target - self.zoom) < 0.01 or not self._figma_dpi:
            W.repaint_scroll_areas()               # same zoom: just make sure the lists are painted
            return
        self.zoom = target
        route = self.current_route
        kwargs = dict(getattr(self.page, "route_kwargs", {}) or {})
        self._keep_inputs()                         # what was typed survives the rebuild
        W.close_popups()
        for part in (self.page, self.shell):       # take the screen down first...
            if part is not None:
                W.disarm_click_animations(part)
                part.destroy()
        self.page = self.shell = None
        ctk.set_widget_scaling(self.zoom / self._figma_dpi)     # ...change only the widget zoom...
        if route:
            self.show(route, **kwargs)                          # ...and build it once at the new size
        self.after(200, W.repaint_scroll_areas)

    def _watch_dpi(self):
        """
        Every second: has the window moved to a screen with different Windows
        scaling (e.g. laptop 125% -> monitor 100%)? If so, re-apply 1:1 Figma
        pixels, otherwise everything except the canvas drawings would shrink.
        """
        try:
            dpi = ctk.ScalingTracker.window_dpi_scaling_dict.get(self)
            if dpi:
                self._apply_figma_dpi(dpi)
            self.after(1000, self._watch_dpi)
        except Exception:                 # window closing
            pass

    def fit_to_screen(self):
        """
        Use the Figma size (1280 x 832) when it fits, otherwise shrink to the screen.

        CustomTkinter multiplies window sizes by the Windows display scaling
        (e.g. 125%), so 1280 x 832 becomes 1600 x 1040 real pixels - taller than
        a 1080p screen with a taskbar. winfo_screenwidth/height give REAL pixels,
        so we divide by the scaling to compare like with like, leave room for the
        title bar and taskbar, and centre the window.
        """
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

    # ------------------------------------------------------------- routing
    def show(self, route, **kwargs):
        """
        Switch to another page. kwargs are passed to the page (e.g. article_id=3).

        The switch is DEFERRED with after_idle: most calls come from a button on
        the current page, and destroying that button while Tk is still handling
        its click causes "invalid command name" errors (seen on Windows). Waiting
        until Tk is idle means the click has fully finished first.

        Only the LATEST request counts: if show() is called twice before Tk is
        idle (e.g. the start-up "landing" and then --dev's "home"), the first one
        is skipped. And a page is never built while another page is still being
        built (see _run_pending) - that used to stack two pages on top of each other.
        """
        self._pending_page = (route, kwargs)
        if not getattr(self, "_show_queued", False):
            self._show_queued = True
            self.after_idle(self._run_pending)

    def _run_pending(self):
        """Build the most recently requested page."""
        if getattr(self, "_building_page", False):
            # We were called from INSIDE a page's constructor: some pages measure
            # themselves with update_idletasks(), which makes Tk run waiting idle
            # jobs (like this one) right there. Do nothing now - the loop below
            # picks the request up as soon as the current page is finished.
            return
        while self._show_queued:                  # loops again only if a page asked for another page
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
        W.close_popups()                       # a dialog belongs to the page it was opened on

        if permission and self.session is None:                    # must be logged in
            route, page_class, uses_shell, kwargs = "login", self.routes["login"][0], False, {}
        elif permission and not self.session.can(permission):
            W.warning("Not available", "Your account does not have access to that page.",
                                   parent=self)
            return

        if self.page is not None:
            W.disarm_click_animations(self.page)   # avoids "invalid command name" errors
            self.page.destroy()
            self.page = None

        try:
            if uses_shell:
                if self.shell is not None and self.shell.session is not self.session:
                    W.disarm_click_animations(self.shell)
                    self.shell.destroy()             # a different account logged in -> new sidebar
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
        except (NotFound, PermissionDenied) as problem:            # e.g. a deleted article id
            W.warning("Not available", str(problem), parent=self)
            if self.session and route != self.home_route():
                self.show(self.home_route())
            return
        self.page.pack(fill="both", expand=True)
        self.current_route = route
        self._restore_inputs(route)
        # Once the new page is on screen, paint its scrolling lists again. On Windows
        # a list could stay blank after switching pages (seen on "My Notes").
        self.after(120, W.repaint_scroll_areas)

    def refresh(self):
        """Rebuild the current page (used after switching light/dark)."""
        if self.current_route:
            self._keep_inputs()
            self.show(self.current_route, **getattr(self.page, "route_kwargs", {}))

    # ------------------------------------------------- keep typed input on rebuild
    # Maximising changes the zoom and switching light/dark changes every colour;
    # both REBUILD the page, which used to empty a half-filled form (e.g. Sign Up).
    # Before the rebuild, every input on the page is read in order (boxes, text
    # areas, dropdowns, tick boxes, survey answers); after it, the new page - the
    # same screen, so the same inputs in the same order - gets them back.
    _saved_inputs = None

    @staticmethod
    def _inputs(page):
        """Every input widget on a page, in the order they were created."""
        found, stack = [], [page]
        while stack:
            widget = stack.pop(0)
            if isinstance(widget, (ctk.CTkEntry, ctk.CTkTextbox, ctk.CTkCheckBox, ctk.CTkRadioButton, W.Select)):
                found.append(widget)
                continue                            # don't look inside the input's own parts
            try:
                stack[0:0] = widget.winfo_children()
            except Exception:                       # noqa: BLE001 - a widget being destroyed
                pass
        return found

    @staticmethod
    def _read(widget):
        if isinstance(widget, ctk.CTkEntry):
            return widget.get()
        if isinstance(widget, ctk.CTkTextbox):
            try:
                if widget.tag_ranges("hint"):       # only the grey hint (Journal): nothing typed
                    return None
            except Exception:                       # noqa: BLE001
                pass
            return widget.get("1.0", "end-1c")
        if isinstance(widget, ctk.CTkRadioButton):
            try:
                return widget.cget("variable").get() == widget.cget("value")
            except Exception:                       # noqa: BLE001
                return None
        return widget.get()                         # CTkCheckBox (0/1) and Select (the value)

    def _keep_inputs(self):
        if self.page is None:
            return
        # keep_state(): a page can also hand over things that aren't in input boxes
        # (Journal: which note is open and its bold / italic / underline).
        keep = getattr(self.page, "keep_state", None)
        try:
            extra = keep() if keep else None
        except Exception:                           # noqa: BLE001 - never block a rebuild
            extra = None
        self._saved_inputs = (self.current_route,
                              [(type(w).__name__, self._read(w)) for w in self._inputs(self.page)], extra)

    def _restore_inputs(self, route):
        saved, self._saved_inputs = self._saved_inputs, None
        if not saved or saved[0] != route:
            return
        widgets = self._inputs(self.page)
        if [type(w).__name__ for w in widgets] != [kind for kind, _ in saved[1]]:
            return                                  # the screen changed shape - don't guess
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
                            widget.cget("command")()    # e.g. "Recurring Task" shows its options
                elif isinstance(widget, W.Select):
                    widget.set(value)
            except Exception:                       # noqa: BLE001 - never let this break a page
                continue
        restore = getattr(self.page, "restore_state", None)
        if restore and extra is not None:
            try:
                restore(extra)
            except Exception:                       # noqa: BLE001 - the plain text is already back
                pass
        hook = getattr(self.page, "after_inputs_restored", None)
        if hook:
            hook()

    # -------------------------------------------------------------- session
    def home_route(self):
        """Each role's own start page: Overview for users, Admin / My sessions for staff."""
        if self.session is None:
            return "landing"
        if self.session.can("wellbeing.use"):
            return "home"
        return "admin" if self.session.can("admin.users") else "professional"

    def emergency(self):
        """Emergency button / menu: users get the Emergency page, staff the SOS numbers."""
        if self.session is not None and self.session.can("help.request"):
            self.show("emergency")
        else:
            self.sos()

    def login(self, session):
        self.session = session
        self.use_saved_appearance()
        self.show(self.home_route())

    def use_saved_appearance(self):
        """
        THEME RULES (each user keeps their own choice, even after closing the app):
          * logged in   -> the user's saved choice (profiles.appearance)
          * logged out  -> the last theme used on this computer (app_settings), so
                           Landing / Login look like the app did when it was closed
        On log in the user's choice is also stored as the last-used one, so the
        next start-up opens in their theme rather than someone else's.
        """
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
        """Called after Settings saves (the first name may have changed)."""
        self.session = session
        if self.shell:
            self.shell.session = session
            self.shell.sidebar.refresh_name()

    def set_appearance(self, mode):
        """
        Switch Light/Dark. On Windows CustomTkinter hides and re-shows the window
        to recolour the title bar, then re-focuses the previously focused widget
        1 ms later. So: focus the main window first (it is never destroyed),
        change the mode, and only rebuild the page (tk.Canvas drawings need the
        new colours) once that has finished.
        """
        if self.session is not None:
            self.services.auth.set_appearance(self.session, mode)    # saved in their profile straight away
        else:
            self.db.set_setting("appearance", mode)                  # logged out: this computer's last theme
        self.focus_set()
        self.after(10, lambda: self._apply_appearance(mode))

    def _apply_appearance(self, mode):
        ctk.set_appearance_mode(mode)
        self.after(120, self.refresh)

    # ---------------------------------------------------------------- utils
    def open_url(self, url):
        """Open an approved http(s) link in the default browser."""
        if self.services.content.is_safe_url(url):
            webbrowser.open(url)
        else:
            W.warning("Link", "This link can't be opened.", parent=self)

    def sos(self):
        """Open emergency contacts IMMEDIATELY - nothing is queued or saved."""
        SOSDialog(self)

    def on_close(self):
        self.services.chat.stop_webhook()
        self.db.close()
        self.destroy()


# =============================================================================
# Shell = sidebar + content area
# =============================================================================
class Shell(ctk.CTkFrame):
    def __init__(self, app):
        super().__init__(app, fg_color=T.BG, corner_radius=0)
        self.session = app.session          # the account this sidebar was built for
        self.sidebar = Sidebar(self, app)
        self.sidebar.pack(side="left", fill="y")
        self.content = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0)
        self.content.pack(side="left", fill="both", expand=True)


class NavItem(ctk.CTkFrame):
    """
    One sidebar row as in the Figma: a small muted number + the label.
    Active row: lighter background with a thin border and bold label.
    """
    BORDER = ("#3D6E60", "#2C5348")

    def __init__(self, parent, number, label, command):
        super().__init__(parent, height=36, corner_radius=10, fg_color="transparent", border_width=1,
                         border_color=T.SIDEBAR)
        self.pack_propagate(False)
        self.active = False
        # height=32 on both labels (the row is 36 with a 1 px border): enough room for
        # letters that hang below the line (g, p, y). With the default label height
        # macOS cut the bottom off "g" in Booking / Journaling / Tracking / Blogs.
        self.number = ctk.CTkLabel(self, text=f"{number:02d}", width=22, height=32, anchor="w", font=T.font(10),
                                   text_color=T.SIDEBAR_MUTED, fg_color="transparent")
        self.number.pack(side="left", padx=(12, 8))
        self.label = ctk.CTkLabel(self, text=label, anchor="w", height=32, font=T.font(13),
                                  text_color=T.SIDEBAR_TEXT, fg_color="transparent")
        # padx right = 10: the label is a rectangle; reaching the row's edge it painted
        # over the rounded corner and border (a little block sticking out when active)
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
    """The dark-green navigation column from the Figma (232 px wide)."""

    def __init__(self, parent, app):
        # bg_color=T.SIDEBAR as well as fg_color: CustomTkinter paints the green
        # panel onto a canvas, and at in-between zoom levels (e.g. 1.2x when the
        # window is maximised) that painted rectangle can come out 1 px shorter
        # than the frame. The canvas background (bg_color) then shows through as
        # a thin light line along the bottom. Making the background green too
        # means any rounding gap is the same colour and can't be seen.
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

        items = STAFF_NAV_ITEMS.get(app.session.role, NAV_ITEMS)      # role-based sidebar
        for number, (route, label) in enumerate(items, start=1):
            item = NavItem(self, number, label, lambda r=route: app.show(r))
            item.pack(fill="x", padx=12, pady=1)
            self.buttons[route] = item

        # Bottom: encouragement card + Home / Settings / Emergency buttons.
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=12, pady=12)
        # No border: CustomTkinter's thin border line gets small gaps at in-between zoom levels
        # The card shows the user's COMFORT ANIMAL (Settings -> Choose Pet Avatar),
        # so it keeps them company on every page (portfolio: "comfort animal shown
        # throughout interface"). Without one it shows the Figma text.
        card = ctk.CTkFrame(bottom, fg_color=T.SIDEBAR_CARD, corner_radius=14)
        card.pack(fill="x", pady=(0, 10))
        self.companion = ctk.CTkLabel(card, text="", font=T.font(26), text_color=T.SIDEBAR_TEXT, width=40)
        self.card_title = ctk.CTkLabel(card, text="", font=T.font(13, "bold"), text_color=T.SIDEBAR_TEXT,
                                       anchor="w")
        self.card_title.pack(fill="x", padx=14, pady=(12, 2))
        ctk.CTkLabel(card, text="Go gently. Progress takes time.", font=T.font(11),
                     text_color=T.SIDEBAR_MUTED, anchor="w").pack(fill="x", padx=14, pady=(0, 12))
        self.refresh_companion()
        # Icon + label buttons (the Figma has icons only; labels make them clearer).
        # Row 1: Home | Settings | Log out (log out is easy to find for a first-time
        # user, not only inside the "Your space" menu).
        # Row 2: Emergency, full width (icon beside the text, so the whole word fits
        # and it stands out as the urgent option).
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
        """Show the chosen comfort animal (e.g. '🐱 Cat') in the sidebar card."""
        pet = ""
        try:
            pet = self.app.services.auth.get_profile(self.app.session)["pet_avatar"]
        except Exception:                      # noqa: BLE001 - logged out / no profile: plain card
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


# =============================================================================
# Base class for every logged-in page
# =============================================================================
class BasePage(ctk.CTkFrame):
    """
    Common parent for shell pages. Gives each page:
        self.app      - the controller (navigation, services, session)
        self.s        - shortcut to app.services
        self.session  - who is logged in
        self.body     - a scrollable area under the page header
    Subclasses set nav_key (which sidebar item to highlight) and implement build().
    Sub-pages (Select Doctor, Article, Survey questions...) also override back_link()
    so a "<- Back" link sits at the top of the page.
    """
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
        # 40 px margins as in Figma: sides, and the bottom (Figma cards end at y=792 of 832).
        # The scroll area adds its own 14 px gutter on the right.
        self.body.pack(fill="both", expand=True, padx=(40, 40 - W.ScrollFrame.GUTTER if self.scrollable else 40),
                       pady=(0, 40))
        self.build(**kwargs)

    def page_title(self):
        return "Calmora"

    def back_link(self):
        """
        Sub-pages return (text, function), e.g. ("Back to survey", lambda: self.app.show("survey")).
        The link replaces the small eyebrow line at the top of the header, so it is always
        visible - the header never scrolls - and the header keeps exactly the same height.
        Top-level pages (the ones in the sidebar) return None.
        """
        return None

    def _header(self):
        """
        Figma page header (all pages): content starts 40 px right of the sidebar.
            eyebrow  y=27  11 px    title  y=53  32 px serif    subtitle  y=98  14 px
            "Your space" pill  144 x 40 at the top right
        The page body starts at y=148 (31 px below the subtitle).
        """
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=(40, 40), pady=(27, 31))
        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        back = self.back_link()
        if back:
            text, command = back
            link = W.link_button(left, f"←  {text}", command, T.PRIMARY, 12)
            link.configure(height=28)                      # same height as the eyebrow it replaces
            link.pack(anchor="w", padx=(0, 0))
        else:
            W.eyebrow(left, self.eyebrow_text, T.MUTED, 11).pack(fill="x")
        W.heading(left, self.page_title(), 32, serif=True).pack(fill="x", pady=(8, 0))
        W.text(left, self.subtitle, 14, T.MUTED).pack(fill="x", pady=(2, 0))
        SpaceMenu(bar, self.app).pack(side="right", anchor="n", pady=(8, 0))

    def build(self, **kwargs):
        raise NotImplementedError


class SpaceMenu(W.Select):
    """The white 'Your space' pill in the top-right corner: a themed dropdown of actions."""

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
                         # the list that drops down: smaller text + shorter rows than the
                         # form dropdowns, and wide enough for "Switch to dark mode"
                         list_width=200, list_font_size=12, row_height=32)


# =============================================================================
# SOS dialog
# =============================================================================
class SOSDialog(W.Popup):
    """
    Emergency assistance, shown INSIDE the window over the current page.
    Shows the region's numbers straight away and works even when logged out.
    Nothing is saved or queued (the handover: SOS must never wait in a queue).
    """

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
        listing = W.ScrollFrame(self, fg_color=T.SURFACE)              # scrolls if a region has many numbers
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
