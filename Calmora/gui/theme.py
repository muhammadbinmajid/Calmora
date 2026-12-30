import sys
import tkinter.font as tkfont
from pathlib import Path

import customtkinter as ctk

BG = ("#F6F7F2", "#121916")
SURFACE = ("#FFFFFF", "#1B2421")
FIELD = ("#F3F4EE", "#243029")
BACKDROP = ("#1E2E29", "#000000")
BORDER = ("#E3E7E1", "#2E3A35")

SIDEBAR = ("#214A41", "#0E2520")
SIDEBAR_ACTIVE = ("#2F5E51", "#1D3F36")
SIDEBAR_HOVER = ("#2A5549", "#183630")
SIDEBAR_CARD = ("#2A5449", "#163430")
SIDEBAR_TEXT = ("#E8F0EC", "#DCE7E2")
SIDEBAR_MUTED = ("#A7C0B7", "#86A199")

PRIMARY = ("#19665B", "#2A8C7B")
PRIMARY_HOVER = ("#13514A", "#22766A")
ON_PRIMARY = ("#FFFFFF", "#FFFFFF")

TEXT = ("#193E3A", "#E4EEEA")
BODY = ("#4D5D59", "#B8C7C2")
MUTED = ("#7D8C88", "#8B9B96")
DANGER = ("#B4443A", "#E58176")
WARNING = ("#B7792A", "#E0A15E")
ACCENT_PEACH = ("#B0603A", "#E59A72")

GREEN = ("#DCEEE3", "#1E3A31")
PEACH = ("#F4E4D7", "#473526")
LILAC = ("#E8E5F3", "#2F2A44")
SAND = ("#F2EAD5", "#443D2A")
ROSE = ("#F9E4DF", "#462E28")
CREAM = ("#FFF8F3", "#302B27")

TONES = {"green": GREEN, "peach": PEACH, "lilac": LILAC, "sand": SAND, "rose": ROSE,
         "white": SURFACE, "cream": CREAM}

MOOD_TONES = {1: PEACH, 2: SAND, 3: ("#EEF0EA", "#26302B"), 4: GREEN, 5: LILAC}
MOOD_FACES = {1: "☹", 2: "😟", 3: "😐", 4: "🙂", 5: "😌"}
MOOD_LINE = ("#19665B", "#5FC2AE")

WAVE_LIGHT = ("#EAF5F2", "#1C302A")
WAVE_MID = ("#D4EAE3", "#22413A")
WAVE_DARK = ("#BFDFD5", "#2A5247")

GRADIENT_START = ("#17403A", "#123631")
GRADIENT_END = ("#16836A", "#156D59")

SERIF = "Fraunces"
SANS = "Inter"
SERIF_FALLBACK = "Georgia"
if sys.platform.startswith("win"):
    SANS_FALLBACK = "Segoe UI"
elif sys.platform == "darwin":
    SANS_FALLBACK = "Helvetica Neue"
else:
    SANS_FALLBACK = "DejaVu Sans"

BOLD_MEANS = "SemiBold"

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_font_cache = {}
_face_cache = {}


def load_fonts():
    loaded = []
    for path in sorted(FONT_DIR.glob("*.ttf")):
        try:
            if ctk.FontManager.load_font(str(path)):
                loaded.append(path.name)
        except Exception:
            pass
    return loaded


def _available(family):
    try:
        return tkfont.Font(family=family, size=12).actual("family").lower() == family.lower()
    except Exception:
        return False


def face(serif=False, weight="normal"):
    key = (serif, weight)
    if key not in _face_cache:
        base, fallback = (SERIF, SERIF_FALLBACK) if serif else (SANS, SANS_FALLBACK)
        if weight == "bold" and BOLD_MEANS != "Bold" and _available(f"{base} {BOLD_MEANS}"):
            result = (f"{base} {BOLD_MEANS}", "normal")
        elif _available(base):
            result = (base, weight)
        else:
            result = (fallback, weight)
        _face_cache[key] = result
    return _face_cache[key]


HEADING_FROM = 18


def readable(size):
    if size >= HEADING_FROM:
        return size
    return size + (2 if size <= 11 else 1)


def font(size=13, weight="normal", serif=False, underline=False):
    size = readable(size)
    key = (size, weight, serif, underline)
    if key not in _font_cache:
        family, tk_weight = face(serif, weight)
        _font_cache[key] = ctk.CTkFont(family=family, size=size, weight=tk_weight, underline=underline)
    return _font_cache[key]


def canvas_font(size, weight="normal", serif=False, k=1.0):
    family, tk_weight = face(serif, weight)
    return (family, -int(readable(size) * k), tk_weight)


def scale(widget):
    try:
        return ctk.ScalingTracker.get_widget_scaling(widget)
    except Exception:
        return 1.0


def resolve(colour):
    if isinstance(colour, (tuple, list)):
        return colour[1] if ctk.get_appearance_mode() == "Dark" else colour[0]
    return colour


PAD = 24
GAP = 16
RADIUS = 18
FIELD_RADIUS = 10
SIDEBAR_WIDTH = 264
