"""
config.py - Central settings for Calmora
=========================================

WHAT THIS FILE DOES
    Keeps every "magic number" and file path in one place so the rest of the
    code never hard-codes them. If you want to change where the database lives,
    how strong password hashing is, or how long an appointment lasts, change it
    here and every other file picks it up.

WHO USES IT
    core/database.py      -> DATABASE_PATH, DATA_DIR
    core/security.py      -> PBKDF2_ITERATIONS, SALT_BYTES, password rules
    core/services/*.py    -> SESSION_MINUTES, LOCKOUT settings, etc.
    gui/*                 -> APP_NAME, WINDOW sizes

WHY ENVIRONMENT VARIABLES?
    Secrets (the Landbot token and webhook secret) must NEVER be written into the
    code or pushed to GitHub. Reading them from environment variables keeps them
    out of the repository. They can be set with setx / export, or kept in the
    project's .env file, which main.py loads into the environment before this
    file is imported (load_env_file in main.py; .env is in .gitignore). The same trick lets the tests point the app at a temporary
    database instead of your real one.
"""

import os
from pathlib import Path, PureWindowsPath

# ---------------------------------------------------------------------------
# Application identity
# ---------------------------------------------------------------------------
APP_NAME = "Calmora"
BUILD = "2026-12-23 #56 (macOS: room for g / p / y in every label)"   # printed at start-up
APP_TAGLINE = "A little better, together."

# FIGMA_PIXELS = True draws every size exactly as in Figma: 1 Figma px = 1 screen
# pixel, even when Windows display scaling is 125% / 150%. (Without this,
# CustomTkinter multiplies everything by the display scaling, so a 40 px Figma
# headline would be drawn 50 px tall and the screens no longer fit.)
# Set it to False if you prefer the app to follow Windows scaling instead.
FIGMA_PIXELS = True

# ZOOM_TO_FIT: on a big window (e.g. maximised on a 1920 x 1080 monitor) the
# whole design is enlarged so it fills the window like the 1280 x 832 Figma
# frame does, instead of looking tiny. zoom = min(width / 1280, height / 832),
# never below 1.0 (small windows use the responsive spacing instead) and never
# above MAX_ZOOM.
ZOOM_TO_FIT = True
MAX_ZOOM = 1.5

# Window size taken from the Figma frames (1280 x 832).
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 832
WINDOW_MIN_WIDTH = 1100
WINDOW_MIN_HEIGHT = 700

# ---------------------------------------------------------------------------
# File locations
# ---------------------------------------------------------------------------
# Everything the app saves lives in ONE folder inside the project: Calmora/data/
#     data/calmora.db            the SQLite database
#     data/avatars/              copies of uploaded profile pictures
#     data/error.log             unexpected errors (date, time, traceback)
#     data/dev_last_page.json    which page --dev reopens
# The path is worked out from where this file is, so it is the same on Windows
# and macOS and on any computer the project is copied or cloned to (no fixed
# drive letter or user name).
# CALMORA_DATA_DIR / CALMORA_DB can override it (the tests use a temporary folder).
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("CALMORA_DATA_DIR", PROJECT_DIR / "data"))
DATABASE_PATH = Path(os.environ.get("CALMORA_DB", DATA_DIR / "calmora.db"))
AVATAR_DIR = DATA_DIR / "avatars"          # copies of uploaded profile pictures
ARTICLE_IMAGE_DIR = DATA_DIR / "article_images"   # pictures the admin uploads for News articles
OLD_DATA_DIR = Path.home() / ".calmora"    # where builds up to #29 kept the data (copied over once)


def avatar_path(saved):
    """
    Where a saved profile picture really is. The database stores only the FILE NAME
    (e.g. "user_2.png"), so the project folder can be moved or shared with another
    developer without breaking pictures. Older rows hold a full path: that path is
    used if the file is still there, otherwise the same name is looked for in AVATAR_DIR.
    """
    if not saved:
        return None
    path = Path(saved)
    if path.is_absolute() and path.exists():
        return path
    # PureWindowsPath understands both "\\" and "/" separators, so a Windows path
    # saved on one PC still gives the right file name on a Mac, and vice versa.
    return AVATAR_DIR / PureWindowsPath(saved).name


def article_image_path(name):
    """Where an article's uploaded picture is (the database stores only its file name)."""
    if not name:
        return None
    return ARTICLE_IMAGE_DIR / PureWindowsPath(name).name

# ---------------------------------------------------------------------------
# Security settings (see core/security.py for the full explanation)
# ---------------------------------------------------------------------------
PBKDF2_ITERATIONS = 200_000   # how many times the hash is repeated (slows attackers)
SALT_BYTES = 16               # 16 random bytes = 128-bit salt per password
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64
MAX_FAILED_LOGINS = 5         # after this many wrong passwords in a row...
LOCKOUT_MINUTES = 5           # ...the account is locked for this many minutes
MINIMUM_AGE = 13              # youngest age allowed to register

# ---------------------------------------------------------------------------
# Feature settings
# ---------------------------------------------------------------------------
SESSION_MINUTES = 60          # length of one counselling appointment
BOOKING_DAYS_AHEAD = 90       # furthest date a user may book
MOOD_UNDO_LIMIT = 10          # how many mood check-ins the undo stack remembers

# Default emergency region. The NEA is for AQA (UK), so UK contacts are the
# default; users can change their region on the Emergency page.
DEFAULT_REGION = "UK"

# ---------------------------------------------------------------------------
# TheraBot / Landbot (see core/landbot.py and core/services/chat_service.py)
# ---------------------------------------------------------------------------
# These are read from the environment so the token is never committed to Git.
def _clean_secret(value):
    """
    Tidy a token copied into an environment variable: spaces, line breaks and
    quotes around it (including curly quotes copied from a chat or document)
    would make Landbot reject it.
    """
    return (value or "").strip().strip("\"'“”‘’").strip()


LANDBOT_TOKEN = _clean_secret(os.environ.get("LANDBOT_TOKEN", ""))
LANDBOT_API_URL = os.environ.get("LANDBOT_API_URL", "https://chat.landbot.io/v1")
LANDBOT_SHARE_URL = os.environ.get("LANDBOT_SHARE_URL", "")   # Option A browser link
HTTP_TIMEOUT_SECONDS = 10
# Webhook that receives TheraBot's replies (Option B). The secret is part of the
# Hook URL you give Landbot: https://<tunnel address>/landbot/<LANDBOT_WEBHOOK_SECRET>
LANDBOT_WEBHOOK_SECRET = _clean_secret(os.environ.get("LANDBOT_WEBHOOK_SECRET", ""))
LANDBOT_WEBHOOK_HOST = os.environ.get("LANDBOT_WEBHOOK_HOST", "127.0.0.1")    # only this computer
LANDBOT_WEBHOOK_PORT = int(os.environ.get("LANDBOT_WEBHOOK_PORT", "8765"))
LANDBOT_REPLY_WAIT_SECONDS = 30      # after this, the chat says "TheraBot hasn't replied yet"
# Landbot posts each bubble of a reply as its own webhook call, at almost the same
# moment, so they can arrive out of order. Replies are held until none has come
# for this long, then put back in Landbot's order (by its timestamp).
LANDBOT_SETTLE_SECONDS = 0.8
