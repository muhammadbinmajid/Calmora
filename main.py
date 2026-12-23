"""
main.py - Start Calmora
=======================

Run from the project folder:
    python main.py              (Windows)
    python3 main.py             (macOS)

It creates the database on first run (Calmora/data/calmora.db), then opens the
single application window. See README.md for setup and demo logins.

DEVELOPER OPTIONS (see calmora/devmode.py - not part of the release copy)
    python main.py --dev                  log in as the demo user + reopen the last page
    python main.py --dev --as admin       ... as the admin   (or --as pro for Dr Amara)
    python main.py --dev --page goals     ... and open a particular page
    python dev.py                         --dev, AND restart by itself every time you save a .py file

    python main.py --info                 print the build, data folder and Landbot settings
                                          at start-up (the app is otherwise quiet)

Ctrl+C in the command window closes the app quietly (no traceback).

PRIVATE SETTINGS (.env)
    The Landbot token and webhook secret can be kept in a file called .env in
    this folder, one setting per line:
        LANDBOT_TOKEN=paste-the-auth-token
        LANDBOT_WEBHOOK_SECRET=paste-the-secret
    .env is never uploaded (.gitignore). load_env_file() below reads it BEFORE
    calmora.config is imported, because config reads these settings. A value
    already set with setx / export wins over the file. Only main.py reads .env,
    never the automated tests, so a real token can't get into a test run.
"""

import argparse
import os
import sys
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent / ".env"


def parse_env(text):
    """'KEY=VALUE' lines -> {KEY: VALUE}. Blank lines, # comments and bad lines are skipped;
    'export KEY=VALUE' works too; quotes around a value are removed."""
    values = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'\u201c\u201d\u2018\u2019").strip()
        if key.replace("_", "").isalnum():
            values[key] = value
    return values


def load_env_file(path=ENV_FILE, environ=None):
    """Put .env's settings into the environment (never replacing ones already set).
    Returns the NAMES loaded - never the values, so nothing secret is printed."""
    environ = os.environ if environ is None else environ
    try:
        text = Path(path).read_text(encoding="utf-8-sig")       # -sig: a Notepad BOM is fine too
    except OSError:
        return []                                                # no .env: nothing to do
    loaded = []
    for key, value in parse_env(text).items():
        if value and not environ.get(key):
            environ[key] = value
            loaded.append(key)
    return loaded


def parse_args():
    parser = argparse.ArgumentParser(description="Start Calmora.")
    parser.add_argument("--dev", action="store_true",
                        help="developer mode: log in automatically and reopen the last page")
    parser.add_argument("--as", dest="account", default="demo", choices=["demo", "admin", "pro"],
                        help="which demo account --dev logs in with (default: demo)")
    parser.add_argument("--page", help="with --dev: open this page, e.g. goals, mood, survey, news")
    parser.add_argument("--info", action="store_true",
                        help="print the build, data folder and Landbot settings at start-up (for troubleshooting)")
    return parser.parse_args()


def main():
    args = parse_args()
    try:
        import customtkinter  # noqa: F401  (check the dependency before anything else)
    except ImportError:
        print("CustomTkinter is not installed. Run:  pip install -r requirements.txt")
        sys.exit(1)
    # Private settings (Landbot token, webhook secret) from Calmora/.env, if there is
    # one. Must happen BEFORE calmora.config is imported, because config reads them.
    from_file = load_env_file()
    from calmora import config
    from calmora.core.database import adopt_old_data_folder
    from calmora.gui.app import AppController
    # The app starts quietly. "python main.py --info" (or --dev) prints these
    # details, for checking a TheraBot / Landbot set-up.
    show_info = args.info or args.dev
    if show_info:
        print(f"Calmora build {config.BUILD}  -  running from {__file__}")
        if from_file:
            print(f"Settings from .env: {', '.join(from_file)}")       # names only, never the values
    if "CALMORA_DATA_DIR" not in os.environ and "CALMORA_DB" not in os.environ and adopt_old_data_folder():
        print(f"Copied your existing data from {config.OLD_DATA_DIR} into {config.DATA_DIR}")
    if show_info:
        print(f"Data folder: {config.DATA_DIR}")
        # Only the last 4 characters, so the token itself never appears on screen:
        # compare them with the Auth Token in Landbot (Channels -> your API channel).
        if config.LANDBOT_TOKEN:
            print(f"Landbot token: ...{config.LANDBOT_TOKEN[-4:]} ({len(config.LANDBOT_TOKEN)} characters)")
        else:
            print("Landbot token: not set (TheraBot will show 'Offline')")
    app = AppController()

    if args.dev:
        try:
            from calmora import devmode
        except ImportError:                    # the release copy leaves the developer tools out
            print("Developer mode isn't included in this copy - starting normally.")
            args.dev = False
    if args.dev:
        print("[dev] Developer mode - not for real users")
        if devmode.auto_login(app, args.account):
            devmode.open_start_page(app, args.page)
        devmode.remember_pages(app)
        devmode.install_debug_keys(app)
        print("[dev] F12 = print the scrolling lists on this page (for layout bugs)")

    watch_for_freezes(app, config.DATA_DIR / "freeze.log")
    try:
        app.mainloop()
    except KeyboardInterrupt:
        # Ctrl+C in the command window: Python stops wherever it is inside Tk's
        # event loop and would print that as a long "traceback". It isn't an
        # error, so close the window and the database properly and say so.
        print("\nCalmora closed (Ctrl+C).")
        try:
            app.on_close()
        except Exception:            # the window may already be half closed - nothing more to do
            pass


def watch_for_freezes(app, log_path, limit=6.0):
    """
    Freeze detector (diagnostics only - changes nothing in the app).
    The window "ticks" every half second. A background thread checks the ticks;
    if none came for `limit` seconds the window is frozen, so it writes where
    Python is stuck (every thread's call stack, via faulthandler) to
    data/freeze.log and prints a line. That file shows exactly which code froze.
    """
    import faulthandler
    import threading
    import time
    last_tick = [time.monotonic()]

    def tick():
        last_tick[0] = time.monotonic()
        try:
            app.after(500, tick)
        except Exception:            # window closed
            pass

    def watch():
        reported = False
        while True:
            time.sleep(1.0)
            frozen = time.monotonic() - last_tick[0] > limit
            if frozen and not reported:
                reported = True
                try:
                    log_path.parent.mkdir(parents=True, exist_ok=True)
                    with open(log_path, "a", encoding="utf-8") as log:
                        log.write(f"\n==== window frozen for {limit:.0f}+ seconds at {time.ctime()} ====\n")
                        log.flush()
                        faulthandler.dump_traceback(file=log, all_threads=True)
                    print(f"[freeze] The window stopped responding - details saved to {log_path}")
                except OSError:
                    pass
            elif not frozen:
                reported = False

    app.after(500, tick)
    threading.Thread(target=watch, daemon=True, name="freeze-watch").start()


if __name__ == "__main__":
    main()
