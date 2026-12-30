import json
import sys

from calmora import config
from calmora.core.permissions import ValidationError

DEV_ACCOUNTS = {
    "demo": ("demo@calmora.app", "Calmora#Demo1"),
    "admin": ("admin@calmora.app", "Calmora#Admin1"),
    "pro": ("amara@calmora.app", "Calmora#Pro1"),
}
LAST_PAGE_FILE = config.DATA_DIR / "dev_last_page.json"
NO_RESTORE = {"landing", "login", "signup"}


def auto_login(app, account):
    email, password = DEV_ACCOUNTS[account]
    try:
        session = app.services.auth.login(email, password)
    except ValidationError as problem:
        print(f"[dev] Could not log in as {email}: {problem.first_message}")
        return False
    app.session = session
    app.use_saved_appearance()
    print(f"[dev] Logged in as {email}")
    return True


def _simple(kwargs):
    return {key: value for key, value in kwargs.items() if isinstance(value, (int, str))}


def remember_pages(app, every_ms=1000):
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
                    pass
        app.after(every_ms, check)

    app.after(every_ms, check)


def open_start_page(app, page=None):
    if page:
        app.show(page)
        return
    try:
        saved = json.loads(LAST_PAGE_FILE.read_text(encoding="utf-8"))
        app.show(saved["route"], **saved.get("kwargs", {}))
        print(f"[dev] Reopened '{saved['route']}' (use --page home to start somewhere else)")
    except (OSError, ValueError, KeyError, TypeError):
        app.show(app.home_route())


def _geometry(widget):
    try:
        return (f"mapped={widget.winfo_ismapped()} viewable={widget.winfo_viewable()} "
                f"x={widget.winfo_x()} y={widget.winfo_y()} {widget.winfo_width()}x{widget.winfo_height()} "
                f"req={widget.winfo_reqwidth()}x{widget.winfo_reqheight()}")
    except Exception as problem:
        return f"ERROR {problem!r}"


def dump_scroll_areas(app, title="F12"):
    from calmora import config as _config
    from calmora.gui import widgets as W
    print(f"\n===== {title}: page '{app.current_route}', build {_config.BUILD} =====")
    for area in list(W._SCROLL_AREAS):
        try:
            owner = type(area._sf_outer.master.master).__name__
        except Exception:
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
    from calmora.gui import widgets as W

    def on_f12(_event=None):
        dump_scroll_areas(app, "F12 before repaint")
        W.repaint_scroll_areas()
        app.after(300, lambda: dump_scroll_areas(app, "F12 after repaint"))

    app.bind_all("<F12>", on_f12, add="+")
