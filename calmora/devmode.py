"""
devmode.py - shortcuts for developing Calmora (NOT for real users)
==================================================================

Used when you start the app with  python main.py --dev  (or  python dev.py).

    auto_login(app, "demo")      logs in with one of the seeded demo accounts,
                                 so you don't type the email + password every time
    remember_pages(app)          every second, saves which page is open to
                                 Calmora/data/dev_last_page.json
    open_start_page(app, page)   opens --page if given, otherwise the page you
                                 were on last time
    install_debug_keys(app)      F12 prints the state of every scrolling list on the
                                 current page (then repaints them and prints again) -
                                 for chasing "the list is there but I can't see it"

SAFETY
    * Nothing here runs unless --dev is on the command line.
    * It logs in through the normal AuthService.login() with the demo passwords
      from seed_data.py - there is no "skip the password" back door.
    * The README's pre-launch checklist says to delete/change the demo accounts;
      once they are gone, --dev simply prints a message and shows the login page.
"""

import json
import sys

from calmora import config
from calmora.core.permissions import ValidationError

# --as <name>  ->  (email, password) of the seeded demo accounts (see seed_data.py)
DEV_ACCOUNTS = {
    "demo": ("demo@calmora.app", "Calmora#Demo1"),       # normal user
    "admin": ("admin@calmora.app", "Calmora#Admin1"),    # admin console
    "pro": ("amara@calmora.app", "Calmora#Pro1"),        # professional (Dr Amara Okafor)
}
LAST_PAGE_FILE = config.DATA_DIR / "dev_last_page.json"
NO_RESTORE = {"landing", "login", "signup"}              # pages not worth reopening


def auto_login(app, account):
    """Log in as a demo account. Returns True on success."""
    email, password = DEV_ACCOUNTS[account]
    try:
        session = app.services.auth.login(email, password)
    except ValidationError as problem:                    # account deleted / password changed / locked out
        print(f"[dev] Could not log in as {email}: {problem.first_message}")
        return False
    app.session = session
    # same as AppController.login(), minus its jump to Home (open_start_page decides the page)
    app.use_saved_appearance()
    print(f"[dev] Logged in as {email}")
    return True


def _simple(kwargs):
    """Keep only page options that can be saved as JSON (ids, modes, sort names)."""
    return {key: value for key, value in kwargs.items() if isinstance(value, (int, str))}


def remember_pages(app, every_ms=1000):
    """Save the open page (route + its options) whenever it changes."""
    last = {"saved": None}

    def check():
        route = app.current_route
        if route and route not in NO_RESTORE:
            current = {"route": route, "kwargs": _simple(getattr(app.page, "route_kwargs", {}) or {})}
            if current != last["saved"]:
                try:
                    LAST_PAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
                    LAST_PAGE_FILE.write_text(json.dumps(current), encoding="utf-8")
                    last["saved"] = current
                except OSError:
                    pass                                  # not important enough to stop the app
        app.after(every_ms, check)

    app.after(every_ms, check)


def open_start_page(app, page=None):
    """Open --page if given, otherwise the last page from the previous run, otherwise Home."""
    if page:
        app.show(page)
        return
    try:
        saved = json.loads(LAST_PAGE_FILE.read_text(encoding="utf-8"))
        app.show(saved["route"], **saved.get("kwargs", {}))
        print(f"[dev] Reopened '{saved['route']}' (use --page home to start somewhere else)")
    except (OSError, ValueError, KeyError, TypeError):
        app.show(app.home_route())


# ---------------------------------------------------------------------------
# F12: what are the scrolling lists really doing right now?
# ---------------------------------------------------------------------------
def _geometry(widget):
    """'mapped=1 viewable=1 x=.. y=.. 224x160 req=200x160' for one widget."""
    try:
        return (f"mapped={widget.winfo_ismapped()} viewable={widget.winfo_viewable()} "
                f"x={widget.winfo_x()} y={widget.winfo_y()} {widget.winfo_width()}x{widget.winfo_height()} "
                f"req={widget.winfo_reqwidth()}x{widget.winfo_reqheight()}")
    except Exception as problem:                                    # noqa: BLE001 - a diagnostic
        return f"ERROR {problem!r}"


def dump_scroll_areas(app, title="F12"):
    """Print every scrolling list on screen: where it is, how big, what is inside."""
    from calmora import config as _config
    from calmora.gui import widgets as W
    print(f"\n===== {title}: page '{app.current_route}', build {_config.BUILD} =====")
    for area in list(W._SCROLL_AREAS):
        try:
            owner = type(area._sf_outer.master.master).__name__
        except Exception:                                           # noqa: BLE001
            owner = "?"
        children = area.winfo_children()
        print(f"- list in {owner}: offset={area._sf_offset} (content, view)={area._sf_sizes()} "
              f"children={len(children)} place={area.place_info() if hasattr(area, 'place_info') else '?'}")
        print(f"    outer    {_geometry(area._sf_outer)}")
        print(f"    viewport {_geometry(area._sf_viewport)}")
        print(f"    inner    {_geometry(area)}")
        for child in children[:3]:
            print(f"      item {type(child).__name__:<10} {_geometry(child)}")
    sys.stdout.flush()


def install_debug_keys(app):
    """F12: print the lists, repaint them, print again 300 ms later."""
    from calmora.gui import widgets as W

    def on_f12(_event=None):
        dump_scroll_areas(app, "F12 before repaint")
        W.repaint_scroll_areas()
        app.after(300, lambda: dump_scroll_areas(app, "F12 after repaint"))

    app.bind_all("<F12>", on_f12, add="+")
