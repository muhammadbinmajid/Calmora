import os
from pathlib import Path, PureWindowsPath

APP_NAME = "Calmora"
BUILD = "2026-12-23 #56 (macOS: room for g / p / y in every label)"
APP_TAGLINE = "A little better, together."

FIGMA_PIXELS = True

ZOOM_TO_FIT = True
MAX_ZOOM = 1.5

WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 832
WINDOW_MIN_WIDTH = 1100
WINDOW_MIN_HEIGHT = 700

PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("CALMORA_DATA_DIR", PROJECT_DIR / "data"))
DATABASE_PATH = Path(os.environ.get("CALMORA_DB", DATA_DIR / "calmora.db"))
AVATAR_DIR = DATA_DIR / "avatars"
ARTICLE_IMAGE_DIR = DATA_DIR / "article_images"
OLD_DATA_DIR = Path.home() / ".calmora"


def avatar_path(saved):
    if not saved:
        return None
    path = Path(saved)
    if path.is_absolute() and path.exists():
        return path
    return AVATAR_DIR / PureWindowsPath(saved).name


def article_image_path(name):
    if not name:
        return None
    return ARTICLE_IMAGE_DIR / PureWindowsPath(name).name

PBKDF2_ITERATIONS = 200_000
SALT_BYTES = 16
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64
MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 5
MINIMUM_AGE = 13

SESSION_MINUTES = 60
BOOKING_DAYS_AHEAD = 90
MOOD_UNDO_LIMIT = 10

DEFAULT_REGION = "UK"

def _clean_secret(value):
    return (value or "").strip().strip("\"'“”‘’").strip()


LANDBOT_TOKEN = _clean_secret(os.environ.get("LANDBOT_TOKEN", ""))
LANDBOT_API_URL = os.environ.get("LANDBOT_API_URL", "https://chat.landbot.io/v1")
LANDBOT_SHARE_URL = os.environ.get("LANDBOT_SHARE_URL", "")
HTTP_TIMEOUT_SECONDS = 10
LANDBOT_WEBHOOK_SECRET = _clean_secret(os.environ.get("LANDBOT_WEBHOOK_SECRET", ""))
LANDBOT_WEBHOOK_HOST = os.environ.get("LANDBOT_WEBHOOK_HOST", "127.0.0.1")
LANDBOT_WEBHOOK_PORT = int(os.environ.get("LANDBOT_WEBHOOK_PORT", "8765"))
LANDBOT_REPLY_WAIT_SECONDS = 30
LANDBOT_SETTLE_SECONDS = 0.8
