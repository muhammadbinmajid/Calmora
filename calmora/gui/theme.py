"""
theme.py - Colours, fonts and spacing taken from the Figma design
=================================================================

Every colour is a (light, dark) PAIR. CustomTkinter automatically uses the
first value in Light mode and the second in Dark mode, so switching the
appearance in Settings re-colours the whole app without extra code.

Light values were sampled directly from the Figma screens:
    sidebar  #214A41   background #F6F7F2   primary button #19665B
    pastel cards: green #DCEEE3, peach #F4E4D7, lilac #E8E5F3, sand #F2EAD5, rose #F9E4DF
Dark values are matching deeper tones chosen for readable contrast.

Plain tkinter widgets (tk.Canvas, used for charts/waves/rings) do NOT understand
colour pairs, so resolve() picks the right half for the current mode.
"""

import sys
import tkinter.font as tkfont
from pathlib import Path

import customtkinter as ctk

# ---------------------------------------------------------------- colours
BG = ("#F6F7F2", "#121916")
SURFACE = ("#FFFFFF", "#1B2421")            # white cards
FIELD = ("#F3F4EE", "#243029")              # input boxes
BACKDROP = ("#1E2E29", "#000000")           # dims the app behind an in-window dialog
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

TEXT = ("#193E3A", "#E4EEEA")               # headings
BODY = ("#4D5D59", "#B8C7C2")               # normal text
MUTED = ("#7D8C88", "#8B9B96")              # hints / captions
DANGER = ("#B4443A", "#E58176")
WARNING = ("#B7792A", "#E0A15E")            # amber accent on "Not available" style messages
ACCENT_PEACH = ("#B0603A", "#E59A72")       # "APPRECIATE" eyebrow colour

# Pastel card tones as (light, dark) pairs. Light = Figma's pastels. Dark = the SAME
# colour family (peach stays peach, lilac stays lilac...) made deep, all at the same
# brightness (HSL lightness ~21%) so the cards look like one matching set.
# Green keeps the deeper teal shade so it matches the dark sidebar.
GREEN = ("#DCEEE3", "#1E3A31")
PEACH = ("#F4E4D7", "#473526")
LILAC = ("#E8E5F3", "#2F2A44")
SAND = ("#F2EAD5", "#443D2A")
ROSE = ("#F9E4DF", "#462E28")
CREAM = ("#FFF8F3", "#302B27")

TONES = {"green": GREEN, "peach": PEACH, "lilac": LILAC, "sand": SAND, "rose": ROSE,
         "white": SURFACE, "cream": CREAM}

# Mood colours in Figma order: Low, Uneasy, Neutral, Good, Calm
MOOD_TONES = {1: PEACH, 2: SAND, 3: ("#EEF0EA", "#26302B"), 4: GREEN, 5: LILAC}
MOOD_FACES = {1: "☹", 2: "😟", 3: "😐", 4: "🙂", 5: "😌"}
MOOD_LINE = ("#19665B", "#5FC2AE")          # chart line colour

# The three layers of the Figma "deco/waves" component (sampled from the frame).
WAVE_LIGHT = ("#EAF5F2", "#1C302A")
WAVE_MID = ("#D4EAE3", "#22413A")
WAVE_DARK = ("#BFDFD5", "#2A5247")

# "Get started" bar gradient on the landing page (left -> right).
GRADIENT_START = ("#17403A", "#123631")
GRADIENT_END = ("#16836A", "#156D59")

# ---------------------------------------------------------------- fonts
# Figma fonts: Fraunces for serif headings, Inter for everything else.
# The font files are bundled in calmora/assets/fonts (free, SIL Open Font
# License) and loaded by load_fonts() when the app starts, so nothing needs
# installing on Windows. If a font can't be loaded, the fallback is used.
SERIF = "Fraunces"
SANS = "Inter"
SERIF_FALLBACK = "Georgia"              # on Windows and macOS
if sys.platform.startswith("win"):
    SANS_FALLBACK = "Segoe UI"
elif sys.platform == "darwin":
    SANS_FALLBACK = "Helvetica Neue"
else:
    SANS_FALLBACK = "DejaVu Sans"

# What weight="bold" means in this app. Figma designs normally use SemiBold
# (600) for titles and buttons; change to "Bold" for heavier text everywhere.
BOLD_MEANS = "SemiBold"

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_font_cache = {}
_face_cache = {}


def load_fonts():
    """
    Register the bundled .ttf files with the operating system for THIS app only.
    Windows: private font (no install, gone when the app closes).
    Linux:   copied to ~/.fonts.
    macOS:   CustomTkinter can't load fonts on macOS - install the files in
             calmora/assets/fonts by double-clicking them, otherwise the
             fallback fonts are used.
    """
    loaded = []
    for path in sorted(FONT_DIR.glob("*.ttf")):
        try:
            if ctk.FontManager.load_font(str(path)):
                loaded.append(path.name)
        except Exception:                 # never stop the app because of a font
            pass
    return loaded


def _available(family):
    """True if Tk really uses this family (Tk silently substitutes missing fonts)."""
    try:
        return tkfont.Font(family=family, size=12).actual("family").lower() == family.lower()
    except Exception:
        return False


def face(serif=False, weight="normal"):
    """
    Return (family, tk_weight) for a style, e.g. face(False, "bold") ->
    ("Inter SemiBold", "normal"). The SemiBold cut is its own family name,
    because Tk only knows "normal" and "bold".
    """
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


# Body text is drawn a little bigger than the Figma sizes, so it stays readable
# in a half-width or small window. Headings (18 px and up) keep the Figma size.
#     10-11 px  -> +2      (the smallest labels, captions, hints)
#     12-17 px  -> +1      (body text, buttons, fields)
#     18+  px   -> as designed (page and card headings)
# Kept small on purpose: most Figma cards have a fixed height, so a bigger jump
# could push a card's last line out of it.
HEADING_FROM = 18


def readable(size):
    """The size actually used for a Figma size (see the table above)."""
    if size >= HEADING_FROM:
        return size
    return size + (2 if size <= 11 else 1)


def font(size=13, weight="normal", serif=False, underline=False):
    """
    Return a cached CTkFont. Caching means the same font object is reused
    instead of creating hundreds of identical ones (faster, less memory).
    size is the Figma size in pixels; readable() makes body text slightly larger.
    """
    size = readable(size)
    key = (size, weight, serif, underline)
    if key not in _font_cache:
        family, tk_weight = face(serif, weight)
        _font_cache[key] = ctk.CTkFont(family=family, size=size, weight=tk_weight, underline=underline)
    return _font_cache[key]


def canvas_font(size, weight="normal", serif=False, k=1.0):
    """Font tuple for text drawn on a tk.Canvas (negative size = pixels)."""
    family, tk_weight = face(serif, weight)
    return (family, -int(readable(size) * k), tk_weight)


def scale(widget):
    """
    CustomTkinter enlarges its widgets for Windows display scaling (e.g. 125%),
    but plain tk.Canvas drawings are NOT scaled automatically. Canvas widgets
    multiply their sizes by this factor so they match the CTk widgets around them.
    """
    try:
        return ctk.ScalingTracker.get_widget_scaling(widget)
    except Exception:            # older CustomTkinter or the test stub
        return 1.0


def resolve(colour):
    """Pick the light or dark half of a colour pair (for plain tkinter widgets)."""
    if isinstance(colour, (tuple, list)):
        return colour[1] if ctk.get_appearance_mode() == "Dark" else colour[0]
    return colour


# ---------------------------------------------------------------- spacing
PAD = 24            # outer padding of the content area
GAP = 16            # space between cards
RADIUS = 18         # card corner radius (Figma uses ~16-20)
FIELD_RADIUS = 10
SIDEBAR_WIDTH = 264          # Figma: 232 - widened so the labels and buttons have room to breathe
