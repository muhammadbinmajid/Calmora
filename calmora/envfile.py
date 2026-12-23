"""
envfile.py - Read private settings from Calmora/.env
====================================================

WHY
    The Landbot token and webhook secret must never be in the code or on GitHub.
    Instead of typing `setx` commands, they can be kept in a file called `.env`
    in the project folder:

        LANDBOT_TOKEN=paste-the-auth-token
        LANDBOT_WEBHOOK_SECRET=paste-the-secret

    `.env` is listed in .gitignore (never uploaded) and tools/make_review_zip.py
    leaves it out, so it stays on this computer. `.env.example` shows the format.

RULES
    * one KEY=VALUE per line; blank lines and lines starting with # are ignored;
      "export KEY=VALUE" (macOS style) also works; quotes around the value are removed
    * a value already set in the real environment (setx / export) WINS - the
      file never overrides it
    * only main.py loads it (before calmora.config is imported). The automated
      tests never do, so a developer's real token can't leak into a test run.

No extra package is needed (python-dotenv does the same; this is 20 lines of stdlib).
"""

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def parse(text):
    """'KEY=VALUE' lines -> {KEY: VALUE}. Bad lines are skipped, never fatal."""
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


def load(path=ENV_FILE, environ=None):
    """
    Put the file's values into the environment (without replacing ones already set).
    Returns the names that were loaded - never the values, so nothing secret is printed.
    """
    environ = os.environ if environ is None else environ
    try:
        text = Path(path).read_text(encoding="utf-8-sig")       # -sig: Notepad's BOM is fine too
    except OSError:
        return []                                                # no .env file: nothing to do
    loaded = []
    for key, value in parse(text).items():
        if value and not environ.get(key):
            environ[key] = value
            loaded.append(key)
    return loaded
