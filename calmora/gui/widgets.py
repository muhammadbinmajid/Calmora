"""
widgets.py - Reusable building blocks that match the Figma components
=====================================================================

Instead of repeating the same colours, fonts and sizes on every page, each
screen builds itself from these small classes and functions. Changing a button
style here changes it everywhere (one source of truth).

CONTENTS
    Text helpers ....... eyebrow(), heading(), text()
    Containers ......... Card
    Buttons ............ primary_button(), soft_button(), link_button()
    Form fields ........ Field, PasswordField, TextArea, OptionField, DateField, PhoneField
    Dropdowns .......... Select, CountrySelect, CalendarDropdown (open below their field)
    Pop-ups ............ Popup, show_validation(), confirm(), info()
    Drawing (tk.Canvas)  Wave, ProgressRing, LineChart
    Pictures ........... ImageCache
    Misc ............... make_clickable(), clear()
"""

import calendar
import re
import sys
import time
import tkinter as tk
from datetime import date
from pathlib import Path

import customtkinter as ctk

from calmora.core.countries import filter_countries, iso_for_code
from calmora.core.security import to_display_date, to_storage_date
from calmora.gui import theme as T

try:                                   # Pillow is optional - only needed for profile pictures
    from PIL import Image
except ImportError:                    # pragma: no cover
    Image = None


# =========================================================================
# Text helpers
# =========================================================================
def eyebrow(parent, text, color=T.PRIMARY, size=10):
    """Small uppercase label above a heading (e.g. 'DAILY CHECK-IN')."""
    return ctk.CTkLabel(parent, text=text.upper(), font=T.font(size, "bold"), text_color=color, anchor="w")


def heading(parent, text, size=22, serif=False, color=T.TEXT, wraplength=0):
    return ctk.CTkLabel(parent, text=text, font=T.font(size, "bold", serif=serif), text_color=color,
                        anchor="w", justify="left", wraplength=wraplength)


def auto_wrap(label, reference, minus=0, fraction=1.0):
    """
    Wrap a label's text to the CURRENT width of `reference` (minus padding),
    re-wrapping whenever the window is resized - so text never runs past the
    edge of a narrow card. `reference` must be a container whose width does
    NOT depend on the label (e.g. a card stretched by its grid column).
    fraction: share of the reference width the label gets (0.5 for one of two columns).
    """
    def rewrap(event=None):
        if event is None or not getattr(event, "width", None):
            return                                     # called without size details (see safe_event_handlers)
        width = event.width / T.scale(label) * fraction - minus
        try:
            label.configure(wraplength=max(60, int(width)))
        except tk.TclError:
            pass
    reference.bind("<Configure>", rewrap, add="+")
    return label


def reset_entry(entry, value=""):
    """
    Empty a CTkEntry and optionally put `value` in it - WITHOUT losing the grey
    placeholder text.
    Why this exists: a new CTkEntry believes it has keyboard focus until it is
    first clicked (CustomTkinter sets _is_focused = True at the start). So
    entry.delete(0, "end") on a fresh entry removes the placeholder ("Title",
    "What's on your mind?") and never puts it back. Here we tell the entry it is
    NOT focused (when that's true) and ask it to show the placeholder again.
    """
    entry.delete(0, "end")
    if value:
        entry.insert(0, value)
        return
    try:
        focused = entry.focus_get() is getattr(entry, "_entry", entry)
    except (KeyError, AttributeError, tk.TclError):   # focus in a closed pop-up, or a test stand-in
        focused = False
    if not focused and hasattr(entry, "_activate_placeholder"):
        entry._is_focused = False
        entry._activate_placeholder()


def text(parent, value, size=13, color=T.BODY, wraplength=420, weight="normal"):
    return ctk.CTkLabel(parent, text=value, font=T.font(size, weight), text_color=color,
                        anchor="w", justify="left", wraplength=wraplength)


# =========================================================================
# Containers
# =========================================================================
class Card(ctk.CTkFrame):
    """A rounded card. tone = white / green / peach / lilac / sand / rose / cream."""

    def __init__(self, parent, tone="white", **kwargs):
        super().__init__(parent, fg_color=T.TONES.get(tone, T.SURFACE), corner_radius=T.RADIUS, **kwargs)


# =========================================================================
# Buttons
# =========================================================================
def primary_button(parent, label, command, height=42, **kwargs):
    """Dark-green filled button (Figma: 'Continue ->', 'LOGIN ->', 'Save')."""
    return ctk.CTkButton(parent, text=label, command=command, height=height, corner_radius=T.FIELD_RADIUS,
                         fg_color=T.PRIMARY, hover_color=T.PRIMARY_HOVER, text_color=T.ON_PRIMARY,
                         font=T.font(13, "bold"), **kwargs)


def soft_button(parent, label, command, height=40, tone=T.GREEN, **kwargs):
    """Pale-green button (Figma: '+ New note', 'Cancel', 'Edit task')."""
    return ctk.CTkButton(parent, text=label, command=command, height=height, corner_radius=T.FIELD_RADIUS,
                         fg_color=tone, hover_color=T.BORDER, text_color=T.TEXT,
                         font=T.font(13, "bold"), **kwargs)


def link_button(parent, label, command, color=T.PRIMARY, size=12):
    """
    Text link with no box or underline (Figma: 'Explore your feelings ->', 'Learn more ->').
    Hovering changes the text colour so it feels clickable:
        grey / other links  -> PRIMARY (the green of the LOGIN button)
        green links         -> PRIMARY_HOVER (a darker green)
        red (SOS) links     -> a darker red
    """
    if color == T.PRIMARY:
        hover = T.PRIMARY_HOVER
    elif color == T.DANGER:
        hover = ("#8E3028", "#F0A097")
    else:
        hover = T.PRIMARY
    link = ctk.CTkButton(parent, text=label, command=command, fg_color="transparent", hover=False,
                         text_color=color, font=T.font(size, "bold", underline=False), height=24,
                         width=10, anchor="w", cursor="hand2")
    link.bind("<Enter>", lambda _e=None: link.configure(text_color=hover))
    link.bind("<Leave>", lambda _e=None: link.configure(text_color=color))
    return link


def make_clickable(widget, command):
    """Bind a left-click on a widget AND all its children (so a whole card is clickable)."""
    widget.bind("<Button-1>", lambda _event=None: command())
    try:
        widget.configure(cursor="hand2")
    except (ValueError, tk.TclError):
        pass
    for child in widget.winfo_children():
        make_clickable(child, command)


def clear(frame):
    """Destroy every widget inside a frame (used to redraw lists).
    Buttons are disarmed first because the button that was just clicked is
    often inside the list being redrawn (see disarm_click_animations)."""
    for child in frame.winfo_children():
        disarm_click_animations(child)
        child.destroy()


# =========================================================================
# Form fields
# =========================================================================
OUTLINE = 1.5          # thickness of a field's red error outline in Figma px (1-2 real px)
ERROR_GAP = 6          # space between a field and its red error message


def _backdrop(widget):
    """The colour behind `widget`: the first parent with a real (not "transparent") colour."""
    while widget is not None:
        try:
            colour = widget.cget("fg_color")
        except (ValueError, tk.TclError, AttributeError):        # a plain tkinter widget
            try:
                return widget.cget("bg")
            except (tk.TclError, AttributeError):
                return T.SURFACE
        if colour not in (None, "transparent"):
            return colour
        widget = getattr(widget, "master", None)
    return T.SURFACE


class InputBox(tk.Canvas):
    """
    The rounded grey box of an input, with ONE outline that turns red on error.

    WHY A CANVAS?
    CustomTkinter draws borders and rounded corners on its own canvases, and at
    in-between zoom levels (1.2x on a maximised window) they come out a pixel
    off: the entry / eye button covered parts of a red border, and a frame
    inside a frame gave a doubled red edge. So this box is drawn in one go:

        * Pillow draws the rounded rectangle + outline (smooth, anti-aliased),
          sized in REAL screen pixels, so the line is always whole.
        * self.inner (a plain frame, same grey) sits INSIDE the outline, inset by
          exact pixel amounts - the entry and the eye button go in there and can
          never touch the outline.

    show_error(True/False) just redraws the outline red or grey.
    """

    HEIGHT = 44            # Figma px

    def __init__(self, parent):
        self.k = T.scale(parent)
        self.behind = _backdrop(parent)
        self.real_height = round(self.HEIGHT * self.k)
        super().__init__(parent, height=self.real_height, highlightthickness=0, bd=0,
                         bg=T.resolve(self.behind))
        self.error = False
        self.picture = None                                   # keep a reference or Tk drops the image
        self.line = max(1, round(OUTLINE * self.k))           # outline thickness in real px
        self.inset_y = self.line + max(1, round(2 * self.k))  # gap between outline and contents
        self.inset_x = self.line + round(6 * self.k)
        self.inner = tk.Frame(self, bg=T.resolve(T.FIELD), bd=0, highlightthickness=0)
        # tk.Frame.place (not CTk's): exact real pixels, not rescaled
        self.inner.place_configure(x=self.inset_x, y=self.inset_y, relwidth=1, width=-2 * self.inset_x,
                                   relheight=1, height=-2 * self.inset_y)
        self.bind("<Configure>", lambda _e=None: self._draw())

    @property
    def inner_height(self):
        """Height available inside the outline, in Figma px (for the entry / button inside)."""
        return (self.real_height - 2 * self.inset_y) / self.k

    def show_error(self, on):
        self.error = bool(on)
        self._draw()

    def _draw(self):
        width, height = self.winfo_width(), self.winfo_height()
        if width < 10 or height < 10:
            return
        self.delete("all")
        fill, edge = T.resolve(T.FIELD), T.resolve(T.DANGER if self.error else T.FIELD)
        radius = round(T.FIELD_RADIUS * self.k)
        try:
            from PIL import ImageDraw, ImageTk
            big = 4                                           # draw 4x bigger, then shrink = smooth edges
            image = Image.new("RGB", (width * big, height * big), T.resolve(self.behind))
            ImageDraw.Draw(image).rounded_rectangle(
                (0, 0, width * big - 1, height * big - 1), radius=radius * big,
                fill=fill, outline=edge, width=self.line * big)
            self.picture = ImageTk.PhotoImage(image.resize((width, height), Image.LANCZOS))
            self.create_image(0, 0, image=self.picture, anchor="nw")
        except Exception:                                     # no Pillow: square box
            self.create_rectangle(0, 0, width - 1, height - 1, fill=fill, outline=edge, width=self.line)


def error_label(parent):
    """The small red message under a field (hidden until set_error is called)."""
    return ctk.CTkLabel(parent, text="", font=T.font(12), text_color=T.DANGER, anchor="w",
                        justify="left", wraplength=360, height=16)


class Field(ctk.CTkFrame):
    """
    Label + entry box + (hidden) error message, as one unit.
        field = Field(form, "Email Address", "Enter your email address")
        field.get() / field.set("x") / field.set_error("Bad email") / field.clear_error()

    Figma field group: 13 px label, 8 px gap, 44 px box, 14 px text.
    On error: the box gets a red outline and the message appears 6 px below it.

    self.row  - a row that holds the box (DateField adds its calendar button here)
    self.box  - the InputBox (outline + grey background)
    """

    def __init__(self, parent, label, placeholder="", show=None, width=200, value=""):
        super().__init__(parent, fg_color="transparent")
        ctk.CTkLabel(self, text=label, font=T.font(13, "bold"), text_color=T.TEXT, anchor="w",
                     height=17).pack(fill="x")
        self.row = ctk.CTkFrame(self, fg_color="transparent")
        self.row.pack(fill="x", pady=(8, 0))
        self.box = InputBox(self.row)
        self.box.pack(side="left", fill="x", expand=True)
        options = {"show": show} if show else {}
        # The entry fills the space inside the outline; no corners or border of its own
        self.entry = ctk.CTkEntry(self.box.inner, placeholder_text=placeholder, height=self.box.inner_height,
                                  width=width, corner_radius=0, border_width=0, fg_color=T.FIELD,
                                  bg_color=T.FIELD, text_color=T.TEXT, placeholder_text_color=T.MUTED,
                                  font=T.font(14), **options)
        self.entry.pack(side="left", fill="x", expand=True)
        self.error = error_label(self)
        if value:
            self.set(value)

    def get(self):
        return self.entry.get()

    def set(self, value):
        reset_entry(self.entry, value)

    def set_error(self, message):
        self.box.show_error(True)
        self.error.configure(text=message)
        self.error.pack(fill="x", pady=(ERROR_GAP, 0))

    def clear_error(self):
        self.box.show_error(False)
        self.error.pack_forget()


_ICON_CACHE = {}


def _draw_eye(size, colour, crossed):
    """
    Draw an eye icon with Pillow. It is drawn 4x bigger and shrunk down
    (supersampling), which gives smooth anti-aliased edges.
    crossed=True adds a diagonal line ("hide password").
    """
    from PIL import ImageDraw
    big = size * 4
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    line = max(4, big // 11)
    # Almond outline: an upper and a lower curve meeting in points at each side.
    cx, cy, half_w, half_h = big / 2, big / 2, big * 0.43, big * 0.27
    steps = 24
    top = [(cx - half_w + 2 * half_w * i / steps,
            cy - half_h * (1 - ((2 * i / steps) - 1) ** 2)) for i in range(steps + 1)]
    bottom = [(x, 2 * cy - y) for x, y in reversed(top)]
    pen.line(top + bottom + [top[0]], fill=colour, width=line, joint="curve")
    pen.ellipse((big * 0.37, big * 0.37, big * 0.63, big * 0.63), fill=colour)                  # pupil
    if crossed:
        pen.line((big * 0.16, big * 0.84, big * 0.84, big * 0.16), fill=colour, width=line)
    return image.resize((size, size), Image.LANCZOS)


def eye_icon(crossed=False, size=18):
    """
    CTkImage of an eye (light + dark versions). Returns None if Pillow isn't
    installed, so callers can fall back to text. Cached: drawn once per style.
    """
    if Image is None:
        return None
    key = (crossed, size)
    if key not in _ICON_CACHE:
        light, dark = T.PRIMARY            # same dark green as the LOGIN button and chevrons
        _ICON_CACHE[key] = ctk.CTkImage(light_image=_draw_eye(size, light, crossed),
                                        dark_image=_draw_eye(size, dark, crossed), size=(size, size))
    return _ICON_CACHE[key]


class PasswordField(Field):
    """
    Password field with the eye button INSIDE the box (one 44 px field, as in Figma):
        eye          -> password hidden (••••), click to show it
        crossed eye  -> password visible, click to hide it again
    The eye sits in the same InputBox as the entry, so the red error outline
    goes round both of them.
    The eye is packed BEFORE the entry (side="right"), so pack gives it its space
    first and the entry may shrink: on a narrow window the eye used to be pushed
    out of the box and disappear (the same problem the calendar button had).
    """

    def __init__(self, parent, label, placeholder="", width=60):
        super().__init__(parent, label, placeholder, show="•", width=width)
        self.visible = False
        icon = eye_icon(crossed=False)
        self.toggle = ctk.CTkButton(self.box.inner, text="" if icon else "Show", image=icon, width=34,
                                    height=self.box.inner_height, corner_radius=6, fg_color=T.FIELD,
                                    bg_color=T.FIELD, hover_color=T.BORDER, text_color=T.PRIMARY,
                                    font=T.font(11, "bold"), command=self._toggle)
        self.toggle.pack(side="right", before=self.entry)

    def _toggle(self):
        self.visible = not self.visible
        self.entry.configure(show="" if self.visible else "•")
        icon = eye_icon(crossed=self.visible)
        if icon:
            self.toggle.configure(image=icon)
        else:
            self.toggle.configure(text="Hide" if self.visible else "Show")


class TextArea(ctk.CTkFrame):
    """Label + multi-line text box."""

    def __init__(self, parent, label, height=110, value=""):
        super().__init__(parent, fg_color="transparent")
        if label:
            ctk.CTkLabel(self, text=label, font=T.font(12, "bold"), text_color=T.TEXT, anchor="w").pack(fill="x")
        self.box = ctk.CTkTextbox(self, height=height, corner_radius=T.FIELD_RADIUS, fg_color=T.FIELD,
                                  border_width=0, text_color=T.TEXT, font=T.font(13), wrap="word")
        self.box.pack(fill="both", expand=True, pady=(4, 0))
        self.error = error_label(self)
        if value:
            self.set(value)

    def get(self):
        return self.box.get("1.0", "end").strip()

    def set(self, value):
        self.box.delete("1.0", "end")
        self.box.insert("1.0", value or "")

    def set_error(self, message):
        self.error.configure(text=message)
        self.error.pack(fill="x", pady=(ERROR_GAP, 0))

    def clear_error(self):
        self.error.pack_forget()


# =========================================================================
# Icons (drawn with Pillow, so they are crisp and use the theme colours)
# =========================================================================
FLAG_DIR = Path(__file__).resolve().parent.parent / "assets" / "flags"

# Chevron shapes as (x, y) fractions of the icon box: a simple open "V".
_CHEVRONS = {
    "down": [(0.26, 0.38), (0.50, 0.62), (0.74, 0.38)],
    "up": [(0.26, 0.62), (0.50, 0.38), (0.74, 0.62)],
    "left": [(0.62, 0.26), (0.38, 0.50), (0.62, 0.74)],
    "right": [(0.38, 0.26), (0.62, 0.50), (0.38, 0.74)],
}


def _draw_chevron(size, colour, direction):
    from PIL import ImageDraw
    big = size * 4                                   # draw 4x bigger, then shrink = smooth edges
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    points = [(x * big, y * big) for x, y in _CHEVRONS[direction]]
    ImageDraw.Draw(image).line(points, fill=colour, width=max(4, big // 9), joint="curve")
    return image.resize((size, size), Image.LANCZOS)


def _draw_calendar(size, colour):
    from PIL import ImageDraw
    big = size * 4
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    line = max(4, big // 12)
    pen.rounded_rectangle((big * .14, big * .22, big * .86, big * .86), radius=big * .12, outline=colour, width=line)
    pen.line((big * .14, big * .42, big * .86, big * .42), fill=colour, width=line)       # header line
    for x in (.34, .66):                                                                  # binder rings
        pen.line((big * x, big * .12, big * x, big * .30), fill=colour, width=line)
    for x in (.34, .5, .66):                                                              # date dots
        pen.ellipse((big * x - line, big * .62 - line, big * x + line, big * .62 + line), fill=colour)
    return image.resize((size, size), Image.LANCZOS)


def paint_icon(name, size, colour):
    """
    Outline icons used in the Figma (sprout, cloud, sun, home, gear, logout, alert,
    circle / circle_check / menu for the goal to-do rows, face_1..face_5 for mood),
    drawn with Pillow 4x bigger and shrunk for smooth edges. Returns an RGBA image.
    """
    import math
    from PIL import ImageDraw
    big = size * 4
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    w = max(4, big // 11)                                   # line width
    B = lambda *v: [c * big for c in v]                     # fractions -> pixels
    if name == "sprout":
        pen.line(B(.5, .88, .5, .46), fill=colour, width=w)                 # stem
        pen.line(B(.3, .88, .7, .88), fill=colour, width=w)                 # ground
        for angle, cx in ((35, .32), (-35, .68)):                           # two leaves, tilted
            leaf = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(leaf).ellipse(B(.42, .22, .58, .62), outline=colour, width=w)    # tall oval = leaf
            leaf = leaf.rotate(angle, center=(big * .5, big * .44), resample=Image.BICUBIC)
            image.alpha_composite(leaf, (int(big * (cx - .5)), -int(big * .08)))
    elif name == "cloud":
        pen.arc(B(.12, .40, .44, .76), 90, 270, fill=colour, width=w)
        pen.arc(B(.26, .22, .70, .66), 180, 340, fill=colour, width=w)
        pen.arc(B(.54, .38, .88, .76), 270, 90, fill=colour, width=w)
        pen.line(B(.28, .76, .71, .76), fill=colour, width=w)
    elif name == "sun":
        pen.ellipse(B(.34, .34, .66, .66), outline=colour, width=w)
        for i in range(8):
            a = math.radians(i * 45)
            pen.line([big * (.5 + .26 * math.cos(a)), big * (.5 + .26 * math.sin(a)),
                      big * (.5 + .4 * math.cos(a)), big * (.5 + .4 * math.sin(a))], fill=colour, width=w)
    elif name == "home":
        pen.line(B(.16, .48, .5, .18, .84, .48), fill=colour, width=w, joint="curve")
        pen.line(B(.26, .42, .26, .84, .74, .84, .74, .42), fill=colour, width=w, joint="curve")
        pen.line(B(.42, .84, .42, .62, .58, .62, .58, .84), fill=colour, width=w)
    elif name == "logout":                                  # door frame with an arrow leaving it
        pen.line(B(.46, .16, .18, .16, .18, .84, .46, .84), fill=colour, width=w, joint="curve")
        pen.line(B(.38, .5, .86, .5), fill=colour, width=w)
        pen.line(B(.70, .34, .86, .5, .70, .66), fill=colour, width=w, joint="curve")
    elif name == "gear":                                    # settings cog: 8 square teeth + centre hole
        teeth, inner, outer = 8, .33, .45
        step = 2 * math.pi / teeth
        points = []
        for i in range(teeth):
            a = i * step - math.pi / 2
            for angle, radius in ((a - step * .27, inner), (a - step * .17, outer),
                                  (a + step * .17, outer), (a + step * .27, inner)):
                points.append((big * (.5 + radius * math.cos(angle)), big * (.5 + radius * math.sin(angle))))
        pen.line(points + points[:1], fill=colour, width=w, joint="curve")
        pen.ellipse(B(.38, .38, .62, .62), outline=colour, width=w)
    elif name == "alert":                                   # emergency siren (Figma: Material "e911 emergency")
        pen.rounded_rectangle(B(.18, .72, .82, .86), radius=big * .03, outline=colour, width=w)        # base
        pen.line(B(.30, .72, .30, .52), fill=colour, width=w)                                         # dome sides
        pen.line(B(.70, .72, .70, .52), fill=colour, width=w)
        pen.arc(B(.30, .32, .70, .72), 180, 360, fill=colour, width=w)                                # dome top
        pen.line(B(.50, .48, .50, .62), fill=colour, width=w)                                         # light inside
        for x1, y1, x2, y2 in ((.50, .06, .50, .18), (.16, .20, .24, .28), (.84, .20, .76, .28)):     # light rays
            pen.line(B(x1, y1, x2, y2), fill=colour, width=w)
    elif name == "circle":                                  # to-do row: task not done yet
        pen.ellipse(B(.18, .18, .82, .82), outline=colour, width=w)
    elif name == "circle_check":                            # to-do row: task done (filled circle + tick)
        pen.ellipse(B(.12, .12, .88, .88), fill=colour)
        pen.line(B(.3, .52, .45, .66, .71, .38), fill=(255, 255, 255, 255), width=w, joint="curve")
    elif name.startswith("face_"):                          # mood tiles: face_1 (Low) ... face_5 (Calm)
        mood = int(name[-1])
        pen.ellipse(B(.08, .08, .92, .92), outline=colour, width=w)                # head
        if mood == 5:                                                              # calm: closed eyes
            pen.arc(B(.28, .34, .44, .48), 200, 340, fill=colour, width=w)
            pen.arc(B(.56, .34, .72, .48), 200, 340, fill=colour, width=w)
        else:                                                                      # open eyes (dots)
            for x in (.36, .64):
                pen.ellipse(B(x - .055, .37, x + .055, .48), fill=colour)
        if mood == 1:                                                              # low: frown + worried brows
            pen.arc(B(.30, .60, .70, .86), 200, 340, fill=colour, width=w)
            pen.line(B(.26, .30, .40, .25), fill=colour, width=w)
            pen.line(B(.60, .25, .74, .30), fill=colour, width=w)
        elif mood == 2:                                                            # uneasy: filled frown
            pen.chord(B(.32, .60, .68, .84), 180, 360, fill=colour)
        elif mood == 3:                                                            # neutral: straight mouth
            pen.line(B(.34, .68, .66, .68), fill=colour, width=w)
        else:                                                                      # good / calm: smile
            pen.arc(B(.30, .44, .70, .76), 20, 160, fill=colour, width=w)
    elif name == "menu":                                    # to-do row: the "≡" queue button
        for y in (.25, .5, .75):
            pen.line(B(.12, y, .88, y), fill=colour, width=w)
    return image.resize((size, size), Image.LANCZOS)


def named_icon(name, size=20, colour=T.PRIMARY):
    """CTkImage version of paint_icon (light + dark), cached."""
    return _icon(("named", name, size, colour), lambda c: paint_icon(name, size, c), size, colour)


def _icon(key, painter, size, colour=T.PRIMARY):
    """Cached CTkImage with a light and a dark version. None if Pillow is missing."""
    if Image is None:
        return None
    if key not in _ICON_CACHE:
        light, dark = colour
        _ICON_CACHE[key] = ctk.CTkImage(light_image=painter(light), dark_image=painter(dark), size=(size, size))
    return _ICON_CACHE[key]


def chevron_icon(direction="down", size=14, colour=T.PRIMARY):
    """Simple dark-green chevron used on every dropdown (and the calendar arrows)."""
    return _icon(("chevron", direction, size, colour), lambda c: _draw_chevron(size, c, direction), size, colour)


def calendar_icon(size=18):
    return _icon(("calendar", size), lambda c: _draw_calendar(size, c), size)


def flag_image(iso, size=(20, 14)):
    """Small country flag from calmora/assets/flags/<ISO>.png, or None if missing."""
    if Image is None or not iso:
        return None
    key = ("flag", iso, size)
    if key not in _ICON_CACHE:
        try:
            picture = Image.open(FLAG_DIR / f"{iso}.png")
            picture.load()
            _ICON_CACHE[key] = ctk.CTkImage(light_image=picture, dark_image=picture, size=size)
        except (OSError, ValueError):
            _ICON_CACHE[key] = None
    return _ICON_CACHE[key]


# =========================================================================
# Dropdowns that open BELOW their field, in the app's own style
# =========================================================================
_OPEN_DROPDOWNS = []           # the dropdown currently open (at most one)
_WATCHED_WINDOWS = set()       # windows that already close dropdowns on outside clicks


def close_dropdowns():
    """Close any open dropdown (called before opening another one, or on outside click)."""
    while _OPEN_DROPDOWNS:
        _OPEN_DROPDOWNS.pop().close()


def _watch_window(window):
    """
    Once per window: a click anywhere in that window (outside the field that
    opened the dropdown) closes it, and so does moving/resizing the window.
    Bound on the window itself (bind, not bind_all), so clicks INSIDE the
    dropdown - which is its own small window - are not affected.
    """
    key = str(window)
    if key in _WATCHED_WINDOWS:
        return
    _WATCHED_WINDOWS.add(key)

    def on_click(event=None):
        for popup in list(_OPEN_DROPDOWNS):
            if not str(getattr(event, "widget", "")).startswith(str(popup.anchor_widget)):
                popup.close()             # clicks on the field itself are handled by the field (toggle)

    last_geometry = [None]

    def on_move(event=None):
        # Only a REAL move or resize closes the list. macOS also sends <Configure>
        # to the window when nothing changed (e.g. as the list appears), which
        # used to close every dropdown and the calendar the moment they opened.
        if getattr(event, "widget", None) is not window:
            return
        geometry = (getattr(event, "x", None), getattr(event, "y", None),
                    getattr(event, "width", None), getattr(event, "height", None))
        if geometry != last_geometry[0]:
            if last_geometry[0] is not None:
                close_dropdowns()
            last_geometry[0] = geometry

    window.bind("<Button-1>", on_click, add="+")
    window.bind("<Configure>", on_move, add="+")
    window.bind("<Escape>", lambda _e=None: close_dropdowns(), add="+")     # Esc works on macOS too


class DropdownPopup(tk.Toplevel):
    """
    A borderless little window placed directly under `anchor` (opens upwards if
    there is no room below). Subclasses / callers put widgets into self.body,
    then call show(content_height). Closes on: outside click, Esc, window
    moved, choosing an item, or opening another dropdown.

    ROUNDED CORNERS
    A real window is always a rectangle, so the rounded look is done like this:
      1. The window's own background is painted in a "key" colour.
      2. self.body is a CTkFrame with rounded corners + a 1 px themed border,
         drawn on top of that key colour.
      3. The OS is told "make the key colour see-through":
            Windows -> attributes("-transparentcolor", key)
            macOS   -> attributes("-transparent", True) + "systemTransparent"
         so only the rounded card is left on screen.
    The key is the page background nudged by one shade. It is close to what
    sits behind the list, so the smoothed (anti-aliased) corner pixels blend in,
    and no colour used INSIDE the list ever matches it, so nothing inside goes
    see-through by accident.
    If the OS can't do transparency (e.g. Linux), we fall back to the old
    square box: the 1 px border is the window's background showing around body.

    macOS
    A borderless (overrideredirect) window on macOS often gets no clicks and
    takes the app's keyboard focus away, so lists and the calendar didn't open
    or didn't respond, and text boxes stopped accepting typing afterwards. On
    macOS the list is instead a "help" window (Tk's MacWindowStyle): it floats
    above the app, takes clicks, and with "noActivates" never steals focus from
    the main window. Only a list with its own search box (country codes) is
    allowed to take focus, so you can type in it. The square box is used on
    macOS (its see-through windows were part of the trouble).
    Clicking inside such a list never moves Tk's focus into it (see
    _focus_clicked_widget), and when ANY list closes on macOS the main window is
    made active again and the focus goes back where it was - otherwise a text
    box could ignore clicks until the window was activated again.
    """

    RADIUS = 12          # corner roundness in Figma px (same feel as the cards/fields)
    INSET = 6            # keep list contents this far from the edge so they clear the curve

    def __init__(self, anchor, width=None, takes_typing=False):
        """takes_typing=True for a list with its own text box (it must be able to get keyboard focus)."""
        close_dropdowns()
        window = anchor.winfo_toplevel()
        super().__init__(window)
        self.withdraw()                                  # stay hidden until positioned
        self.main_window = window
        try:
            self.return_focus = window.focus_get()       # given back on macOS when the list closes
        except (tk.TclError, KeyError, AttributeError):
            self.return_focus = None
        self.takes_typing = takes_typing
        self.mac_style = self._mac_help_window(takes_typing)
        if not self.mac_style:
            self.overrideredirect(True)                  # no title bar - looks like part of the app
            try:
                self.attributes("-topmost", True)
            except tk.TclError:
                pass
        self.anchor_widget = anchor
        self.width_px = width

        key = self._make_corners_transparent()
        if key:                                          # rounded card on a see-through window
            self.configure(bg=key)
            self.body = ctk.CTkFrame(self, fg_color=T.SURFACE, bg_color=key, corner_radius=self.RADIUS,
                                     border_width=1, border_color=T.BORDER)
            self.body.pack(fill="both", expand=True)
        else:                                            # fallback: square box with a 1 px border
            self.configure(bg=T.resolve(T.BORDER))
            self.body = ctk.CTkFrame(self, fg_color=T.SURFACE, corner_radius=0)
            self.body.pack(fill="both", expand=True, padx=1, pady=1)
        self.bind("<Escape>", lambda _e=None: self.close())
        _OPEN_DROPDOWNS.append(self)
        _watch_window(window)
        install_safe_click_focus(self)

    def _mac_help_window(self, takes_typing):
        """macOS only: make this a floating 'help' window (see the class notes). True if done."""
        if sys.platform != "darwin":
            return False
        try:
            self.tk.call("::tk::unsupported::MacWindowStyle", "style", self._w, "help",
                         "none" if takes_typing else "noActivates")
            return True
        except (tk.TclError, AttributeError):
            return False

    def _make_corners_transparent(self):
        """
        Ask the OS to make one colour see-through (see the class notes).
        Returns that key colour, or None if this OS can't do it (macOS: the
        square box is used - see the class notes).
        """
        try:
            if sys.platform.startswith("win"):
                page = T.resolve(T.BG)                   # e.g. "#F6F7F2"
                red, green, blue = (int(page[i:i + 2], 16) for i in (1, 3, 5))
                blue = blue + 1 if blue < 255 else blue - 1          # one shade off the page colour
                key = f"#{red:02x}{green:02x}{blue:02x}"
                self.attributes("-transparentcolor", key)
                return key
        except (tk.TclError, ValueError):
            pass
        return None

    def show(self, content_height):
        """Position under the anchor and display. content_height is in Figma px."""
        anchor = self.anchor_widget
        k = T.scale(anchor)
        width = int(self.width_px * k) if self.width_px else anchor.winfo_width()
        height = int(content_height * k) + 2
        x = anchor.winfo_rootx()
        y = anchor.winfo_rooty() + anchor.winfo_height() + int(4 * k)
        # Keep the list inside the window: if it would stick out on the right
        # (e.g. the "Your space" menu in the top-right corner), line its RIGHT
        # edge up with the box instead.
        window = anchor.winfo_toplevel()
        window_right = window.winfo_rootx() + window.winfo_width()
        if x + width > window_right - int(8 * k):
            x = anchor.winfo_rootx() + anchor.winfo_width() - width
        x = max(x, window.winfo_rootx())
        if y + height > self.winfo_screenheight() - int(48 * k):      # no room below -> open upwards
            y = anchor.winfo_rooty() - height - int(4 * k)
        self.geometry(f"{max(width, 120)}x{height}+{x}+{max(y, 0)}")
        self.deiconify()
        self.lift()
        if self.mac_style and not self.takes_typing:
            return                                       # macOS: never take the main window's focus
        try:
            self.focus_force()
        except tk.TclError:
            pass

    def close(self):
        if self in _OPEN_DROPDOWNS:
            _OPEN_DROPDOWNS.remove(self)
        disarm_click_animations(self)
        try:
            self.destroy()
        except tk.TclError:
            pass
        if self.mac_style:
            self._give_focus_back()

    def _give_focus_back(self):
        """
        macOS: make the main window active again and focus what had focus before
        the list opened. Done now AND again 60 ms later: macOS finishes removing
        the list window after this method returns (e.g. when the list was closed
        by clicking its own box), and can leave the main window inactive then.
        """
        def restore():
            try:
                self.main_window.focus_force()
                target = self.return_focus
                if target is not None and target.winfo_exists() and target.winfo_toplevel() is self.main_window:
                    target.focus_set()
            except (tk.TclError, AttributeError, KeyError):
                pass
        restore()
        try:
            self.main_window.after(60, restore)
        except (tk.TclError, AttributeError):
            pass


def _is_open_for(anchor):
    return any(popup.anchor_widget is anchor for popup in _OPEN_DROPDOWNS)


class Select(ctk.CTkFrame):
    """
    Themed replacement for ctk.CTkOptionMenu.

        Select(parent, ["Female", "Male"], value="Female", command=on_change)
        .get() / .set(value) / .set_values(values, value)

    The closed box shows the value and a dark-green chevron. Clicking opens a
    list directly BELOW the box: hover highlight, the current value marked in
    green, scrolls if long. static_text="Your space" keeps a fixed label
    (used as a menu of actions). image_for(value) can return a picture (flags).
    """

    ROW_HEIGHT = 36
    MAX_ROWS = 8

    def __init__(self, parent, values, value=None, command=None, width=200, height=44,
                 fg_color=T.FIELD, hover_color=T.BORDER, corner_radius=T.FIELD_RADIUS, font_size=14,
                 static_text=None, bold=False, image_for=None, list_width=None,
                 list_font_size=None, row_height=None):
        super().__init__(parent, fg_color=fg_color, corner_radius=corner_radius, width=width, height=height,
                         border_width=0, border_color=T.DANGER)
        self.pack_propagate(False)                       # keep the given height
        self.choices = list(values) or [""]
        self.current = value if value is not None else self.choices[0]
        self.command = command
        self.static_text = static_text
        self.font_size = font_size                       # text size in the closed box
        # Text size / row height in the list that drops down. Default to the same
        # as the box; the "Your space" menu passes smaller values.
        self.list_font_size = list_font_size or font_size
        self.row_height = row_height or self.ROW_HEIGHT
        self.bold = bold
        self.image_for = image_for
        self.list_width = list_width
        self.normal_colour, self.hover_colour = fg_color, hover_color
        self.label = ctk.CTkLabel(self, text="", anchor="w", fg_color="transparent", text_color=T.TEXT,
                                  font=T.font(font_size, "bold" if bold else "normal"), compound="left")
        # pady=2: keep the text 2 px away from the top/bottom edge so it can't cover
        # the red error outline (show_error), which is drawn just inside the box
        self.label.pack(side="left", fill="both", expand=True, padx=(12, 4), pady=2)
        arrow = chevron_icon()
        self.arrow = ctk.CTkLabel(self, text="" if arrow else "⌄", image=arrow, width=18, fg_color="transparent",
                                  text_color=T.PRIMARY)
        self.arrow.pack(side="right", padx=(0, 12), pady=2)
        for part in (self, self.label, self.arrow):
            # _e=None: Tk sometimes calls these with no event (e.g. while a page is being
            # closed), which used to print "missing 1 required positional argument: '_e'"
            part.bind("<Button-1>", lambda _e=None: self.toggle())
            part.bind("<Enter>", lambda _e=None: self._hover())
            part.bind("<Leave>", self._maybe_leave)
            try:
                part.configure(cursor="hand2")
            except (ValueError, tk.TclError):
                pass
        self._refresh_label()

    def _hover(self):
        """Mouse over the box: use the hover colour (skipped if the box is already closing)."""
        try:
            self.configure(fg_color=self.hover_colour)
        except (tk.TclError, AttributeError):
            pass

    # ------------------------------------------------------------ value
    def get(self):
        return self.current

    def set(self, value):
        self.current = value
        self._refresh_label()

    def set_values(self, values, value=None):
        self.choices = list(values) or [""]
        self.set(value if value is not None else self.choices[0])

    def _refresh_label(self):
        image = self.image_for(self.current) if self.image_for else None
        self.label.configure(text=self.static_text or str(self.current), image=image,
                             compound="left")

    def _maybe_leave(self, _event=None):
        """Only un-highlight when the pointer has really left the whole box (not just moved onto the text)."""
        try:
            inside = self.winfo_containing(*self.winfo_pointerxy())
        except (tk.TclError, KeyError):
            inside = None
        if inside is None or not str(inside).startswith(str(self)):
            self.configure(fg_color=self.normal_colour)

    # ------------------------------------------------------------ list
    def toggle(self):
        if _is_open_for(self):
            close_dropdowns()
        else:
            self.open()

    def open(self):
        popup = DropdownPopup(self, self.list_width)
        rows = len(self.choices)
        # Only long lists get a scroll area. A short list (e.g. the 4 items in
        # "Your space") is a plain frame, so a scrollbar can never appear in it
        # because of a 1 px rounding difference.
        if rows > self.MAX_ROWS:
            listing = ScrollFrame(popup.body, fg_color=T.SURFACE)
        else:
            listing = ctk.CTkFrame(popup.body, fg_color=T.SURFACE, corner_radius=0)
        # INSET keeps the rows inside the rounded corners
        listing.pack(fill="both", expand=True, padx=DropdownPopup.INSET, pady=DropdownPopup.INSET)
        for value in self.choices:
            chosen = value == self.current and not self.static_text
            ctk.CTkButton(listing, text=str(value), anchor="w", height=self.row_height, corner_radius=8,
                          fg_color=T.GREEN if chosen else "transparent", hover_color=T.FIELD,
                          text_color=T.PRIMARY if chosen else T.TEXT, image=self.image_for(value) if self.image_for else None,
                          compound="left", font=T.font(self.list_font_size, "bold" if chosen else "normal"),
                          command=lambda v=value: self._choose(v)).pack(fill="x")
        popup.show(min(rows, self.MAX_ROWS) * self.row_height + 2 * DropdownPopup.INSET)

    def _choose(self, value):
        close_dropdowns()
        if not self.static_text:
            self.set(value)
        self.configure(fg_color=self.normal_colour)
        if self.command:
            self.command(value)

    # ------------------------------------------------------------ errors
    def show_error(self, on):
        self.configure(border_width=OUTLINE if on else 0)


class CountrySelect(Select):
    """Country dialling code box: flag + code. The list has a live search box at the top."""

    def __init__(self, parent, code="+44", iso=None, width=96, height=44):
        self.iso = iso or iso_for_code(code) or "GB"
        super().__init__(parent, [code], code, width=width, height=height,
                         image_for=lambda _v: flag_image(self.iso))

    def open(self):
        popup = DropdownPopup(self, width=300, takes_typing=True)           # it has a search box
        search = ctk.CTkEntry(popup.body, placeholder_text="Search country or code...", height=36,
                              corner_radius=8, fg_color=T.FIELD, border_width=0, text_color=T.TEXT,
                              placeholder_text_color=T.MUTED, font=T.font(13))
        search.pack(fill="x", padx=8, pady=(8, 4))
        listing = ScrollFrame(popup.body, fg_color=T.SURFACE)
        # INSET keeps the rows inside the rounded corners
        listing.pack(fill="both", expand=True, padx=DropdownPopup.INSET, pady=(0, DropdownPopup.INSET))

        def fill():
            clear(listing)
            for name, code, iso in filter_countries(search.get()):       # live search on every key
                chosen = iso == self.iso
                ctk.CTkButton(listing, text=f"  {name}   {code}", anchor="w", height=self.ROW_HEIGHT,
                              corner_radius=8, fg_color=T.GREEN if chosen else "transparent",
                              hover_color=T.FIELD, text_color=T.PRIMARY if chosen else T.TEXT,
                              image=flag_image(iso), compound="left", font=T.font(13, "bold" if chosen else "normal"),
                              command=lambda c=code, i=iso: self._pick(c, i)).pack(fill="x")

        search.bind("<KeyRelease>", lambda _e=None: fill())
        fill()
        popup.show(44 + self.MAX_ROWS * self.ROW_HEIGHT + 2 * DropdownPopup.INSET)
        popup.after(60, search.focus_set)

    def _pick(self, code, iso):
        self.iso = iso
        self._choose(code)


class CalendarDropdown(DropdownPopup):
    """
    Calendar that opens under a date field. Days before min_date are greyed out.

    Like most apps, the header has two buttons, so far-away dates are quick:
        [<]   December v   2026 v   [>]
      * click the MONTH -> a 3 x 4 grid of months: pick one
      * click the YEAR  -> a grid of 12 years (e.g. 1992-2003); the arrows then
                           jump 12 years at a time, so 2000 is two clicks away
      * picking a month or year goes back to the days of that month
    The three views share one area of the same size, so the pop-up never jumps.
    """

    YEARS_PER_PAGE = 12

    def __init__(self, anchor, start, on_pick, min_date=None, selected=None):
        super().__init__(anchor, width=300)
        self.on_pick, self.min_date, self.selected = on_pick, min_date, selected
        self.year, self.month = start.year, start.month
        self.mode = "days"                                   # "days" | "months" | "years"
        self.page_start = self.year - self.year % self.YEARS_PER_PAGE
        header = ctk.CTkFrame(self.body, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(10, 4))
        for side, step, direction in (("left", -1, "left"), ("right", 1, "right")):
            icon = chevron_icon(direction)
            ctk.CTkButton(header, text="" if icon else ("‹" if step < 0 else "›"), image=icon, width=32, height=32,
                          corner_radius=8, fg_color="transparent", hover_color=T.GREEN, text_color=T.PRIMARY,
                          command=lambda s=step: self._move(s)).pack(side=side)
        titles = ctk.CTkFrame(header, fg_color="transparent")
        titles.pack(side="left", expand=True)
        self.month_button = ctk.CTkButton(titles, text="", width=10, height=32, corner_radius=8,
                                          fg_color="transparent", hover_color=T.GREEN, text_color=T.TEXT,
                                          font=T.font(14, "bold"), command=lambda: self._switch("months"))
        self.month_button.pack(side="left", padx=2)
        self.year_button = ctk.CTkButton(titles, text="", width=10, height=32, corner_radius=8,
                                         fg_color="transparent", hover_color=T.GREEN, text_color=T.TEXT,
                                         font=T.font(14, "bold"), command=lambda: self._switch("years"))
        self.year_button.pack(side="left", padx=2)
        self.days = ctk.CTkFrame(self.body, fg_color="transparent", width=280, height=24 + 6 * 34)
        self.days.pack(padx=10, pady=(0, 10))
        self.days.grid_propagate(False)                      # same size in every view
        self._draw()
        self.show(10 + 32 + 4 + 24 + 6 * 34 + 10)

    # ------------------------------------------------------------- navigation
    def _switch(self, mode):
        """Header clicked: show the months or years (click again to go back to the days)."""
        self.mode = "days" if self.mode == mode else mode
        if self.mode == "years":
            self.page_start = self.year - self.year % self.YEARS_PER_PAGE
        self._draw()

    def _move(self, step):
        """Arrows: a month (days view), a year (months view) or 12 years (years view)."""
        if self.mode == "years":
            self.page_start += step * self.YEARS_PER_PAGE
        elif self.mode == "months":
            self.year += step
        else:
            self.month += step
            if self.month == 0:
                self.month, self.year = 12, self.year - 1
            elif self.month == 13:
                self.month, self.year = 1, self.year + 1
        self._draw()

    def _pick_month(self, month):
        self.month, self.mode = month, "days"
        self._draw()

    def _pick_year(self, year):
        self.year, self.mode = year, "months"                # then choose the month
        self._draw()

    # ---------------------------------------------------------------- drawing
    def _draw(self):
        clear(self.days)
        for column in range(7):                              # reset the grid between views
            self.days.grid_columnconfigure(column, weight=0, minsize=0, uniform="")
        arrow = " ▾"
        self.month_button.configure(text=calendar.month_name[self.month] + arrow)
        self.year_button.configure(text=str(self.year) + arrow)
        if self.mode == "months":
            self._draw_grid([(calendar.month_abbr[m], m, self._month_allowed(m), m == self.month)
                             for m in range(1, 13)], self._pick_month)
        elif self.mode == "years":
            years = range(self.page_start, self.page_start + self.YEARS_PER_PAGE)
            self.year_button.configure(text=f"{years[0]}-{years[-1]}")
            self._draw_grid([(str(y), y, self.min_date is None or y >= self.min_date.year, y == self.year)
                             for y in years], self._pick_year)
        else:
            self._draw_days()

    def _month_allowed(self, month):
        if self.min_date is None:
            return True
        last_day = calendar.monthrange(self.year, month)[1]
        return date(self.year, month, last_day) >= self.min_date

    def _draw_grid(self, items, command):
        """Months or years: 4 rows x 3 columns of big buttons."""
        for column in range(3):
            self.days.grid_columnconfigure(column, weight=1, uniform="pick")
        for index, (text, value, allowed, current) in enumerate(items):
            ctk.CTkButton(self.days, text=text, height=50, corner_radius=10,
                          fg_color=T.PRIMARY if current else "transparent", hover_color=T.FIELD,
                          text_color=T.ON_PRIMARY if current else T.TEXT, text_color_disabled=T.BORDER,
                          font=T.font(13, "bold" if current else "normal"),
                          state="normal" if allowed else "disabled",
                          command=lambda v=value: command(v)).grid(
                row=index // 3, column=index % 3, padx=3, pady=3, sticky="ew")

    def _draw_days(self):
        for col, name in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")):
            ctk.CTkLabel(self.days, text=name, width=38, height=24, font=T.font(11, "bold"),
                         text_color=T.MUTED).grid(row=0, column=col)
        today = date.today()
        for row, week in enumerate(calendar.Calendar().monthdayscalendar(self.year, self.month), start=1):
            for col, day in enumerate(week):
                if day == 0:
                    continue
                this = date(self.year, self.month, day)
                disabled = self.min_date is not None and this < self.min_date
                chosen = this == self.selected
                ctk.CTkButton(self.days, text=str(day), width=38, height=32, corner_radius=8,
                              fg_color=T.PRIMARY if chosen else (T.GREEN if this == today else "transparent"),
                              hover_color=T.FIELD, font=T.font(12, "bold" if chosen or this == today else "normal"),
                              text_color=T.ON_PRIMARY if chosen else T.TEXT, text_color_disabled=T.BORDER,
                              state="disabled" if disabled else "normal",
                              command=lambda d=this: self._choose(d)).grid(row=row, column=col, padx=1, pady=1)

    def _choose(self, chosen):
        self.close()
        self.on_pick(chosen)


# =========================================================================
# Labelled form fields built on the dropdowns
# =========================================================================
class OptionField(ctk.CTkFrame):
    """Label + themed dropdown (Select)."""

    def __init__(self, parent, label, values, value=None, command=None, width=200):
        super().__init__(parent, fg_color="transparent")
        ctk.CTkLabel(self, text=label, font=T.font(13, "bold"), text_color=T.TEXT, anchor="w",
                     height=17).pack(fill="x")
        self.menu = Select(self, values, value, command=command, width=width)
        self.menu.pack(fill="x", pady=(8, 0))
        self.error = error_label(self)

    def get(self):
        return self.menu.get()

    def set(self, value):
        self.menu.set(value)

    def set_values(self, values, value=None):
        self.menu.set_values(values, value)

    def set_error(self, message):
        self.menu.show_error(True)
        self.error.configure(text=message)
        self.error.pack(fill="x", pady=(ERROR_GAP, 0))

    def clear_error(self):
        self.menu.show_error(False)
        self.error.pack_forget()


class DateField(Field):
    """
    Date box: type DD-MM-YYYY, or click the calendar icon to pick a day from a
    calendar that opens right under the box. get() gives the STORAGE format
    (YYYY-MM-DD) when the text is a valid date, so services can save it as is.

    * The calendar button is packed BEFORE the box (side="right"), so pack gives
      it its 44 px first. Before, the box was packed first and took all the width,
      so on a narrow window the icon was pushed off the edge and disappeared.
    * Typing digits adds the dashes: 2 -> 21 -> 21-0 -> 21-04-2 ... -> 21-04-2008.
    """

    def __init__(self, parent, label, placeholder="DD-MM-YYYY", width=60, value="", on_pick=None,
                 min_date=None):
        super().__init__(parent, label, placeholder, width=width)
        self.on_pick = on_pick
        self.min_date = min_date
        icon = calendar_icon()
        self.picker_button = ctk.CTkButton(self.row, text="" if icon else "📅", image=icon, width=44, height=44,
                                           corner_radius=T.FIELD_RADIUS, fg_color=T.FIELD, hover_color=T.BORDER,
                                           text_color=T.PRIMARY, command=self._toggle)
        self.picker_button.pack(side="right", padx=(6, 0), before=self.box)
        self.entry.bind("<KeyRelease>", self._add_dashes)
        if value:
            self.set(value)

    @staticmethod
    def dashed(text):
        """
        '21042008' -> '21-04-2008'. Keeps only the digits (8 at most) and puts the
        dashes in. Text already typed as YYYY-MM-DD (or with / or .) is left alone.
        """
        if re.fullmatch(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}", text.strip()):
            return text
        digits = "".join(ch for ch in text if ch.isdigit())[:8]
        parts = [digits[:2], digits[2:4], digits[4:]]
        return "-".join(part for part in parts if part)

    def _add_dashes(self, event=None):
        if getattr(event, "keysym", "") in ("Left", "Right", "Home", "End", "Tab", "Shift_L", "Shift_R"):
            return
        text = self.entry.get()
        if getattr(event, "keysym", "") == "BackSpace" and text.endswith("-"):
            new = text[:-1]                       # deleting just after a dash removes the dash too
        else:
            new = self.dashed(text)
        if new != text:
            self.entry.delete(0, "end")
            self.entry.insert(0, new)
            self.entry.icursor("end")

    def get(self):
        return to_storage_date(self.entry.get().strip())

    def set(self, value):
        Field.set(self, to_display_date(value) if value else "")

    def _toggle(self):
        if _is_open_for(self.row):
            close_dropdowns()
            return
        try:
            selected = date.fromisoformat(self.get())
        except ValueError:
            selected = None
        CalendarDropdown(self.row, selected or date.today(), self._picked, self.min_date, selected)

    def _picked(self, chosen):
        self.set(chosen.isoformat())
        self.clear_error()
        if self.on_pick:
            self.on_pick(chosen)


class PhoneField(ctk.CTkFrame):
    """Country code (flag + code, searchable dropdown) + phone number entry."""

    def __init__(self, parent, label, code="+44", number=""):
        super().__init__(parent, fg_color="transparent")
        ctk.CTkLabel(self, text=label, font=T.font(13, "bold"), text_color=T.TEXT, anchor="w",
                     height=17).pack(fill="x")
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", pady=(8, 0))
        self.country = CountrySelect(row, code)
        self.country.pack(side="left", padx=(0, 6))
        self.box = InputBox(row)                       # outline that turns red on error
        self.box.pack(side="left", fill="x", expand=True)
        self.entry = ctk.CTkEntry(self.box.inner, placeholder_text="Phone number", height=self.box.inner_height,
                                  corner_radius=0, border_width=0, fg_color=T.FIELD, bg_color=T.FIELD,
                                  text_color=T.TEXT, placeholder_text_color=T.MUTED, font=T.font(14))
        self.entry.pack(side="left", fill="x", expand=True)
        if number:
            self.entry.insert(0, number)
        self.error = error_label(self)

    @property
    def code(self):
        return self.country.get()

    def get(self):
        return self.entry.get()

    def set_error(self, message):
        self.box.show_error(True)
        self.error.configure(text=message)
        self.error.pack(fill="x", pady=(ERROR_GAP, 0))

    def clear_error(self):
        self.box.show_error(False)
        self.error.pack_forget()


# =========================================================================
# ScrollFrame - our own scrollable area (replaces ctk.CTkScrollableFrame)
# =========================================================================
_SCROLL_AREAS = set()          # every live ScrollFrame, used by the wheel handler
_WHEEL_ROOT = []               # the window the global wheel handler was installed on


def _background_of(widget):
    """The solid colour behind a widget (walks up past 'transparent' frames)."""
    while widget is not None:
        try:
            colour = widget.cget("fg_color")
        except Exception:
            colour = None
        if colour and colour != "transparent":
            return colour
        widget = getattr(widget, "master", None)
    return T.BG


class _ScrollOuter(ctk.CTkFrame):
    """The visible box holding the viewport + scrollbar. Tells the inner frame when it dies."""
    inner = None

    def destroy(self):
        if self.inner is not None:
            self.inner._sf_outer_dying = True
        super().destroy()


class ScrollFrame(ctk.CTkFrame):
    """
    A frame that scrolls vertically. Use it like a normal frame: put widgets in
    it, and pack/grid it in its parent (those calls are passed to the outer box).

    Why not ctk.CTkScrollableFrame?
      * its scrollbar is ALWAYS visible, even when everything fits;
      * its wheel handling misses touchpad scrolling on Tk 9 (Python 3.13+/3.14
        on Windows), so pages could only be scrolled by dragging the bar.

    NOTE: every attribute here starts with _sf_ on purpose. CustomTkinter's own
    frames already use names like self._canvas internally; re-using one of those
    names silently breaks the frame (this happened once: the page went blank).
    tests/test_name_clashes.py guards against it.

    HOW IT WORKS (no canvas, so no width "jump" when a page opens)
        outer box ─┬─ column 0: viewport (plain tk.Frame - it clips whatever sticks out)
                   │     └─ this frame, PLACED at x=0, y=-offset, relwidth=1
                   └─ column 1: fixed 14 px gutter holding the scrollbar (only shown
                      when at least OVERFLOW_MIN px of content is hidden)
      * relwidth=1 makes this frame exactly as wide as the viewport straight
        away, handled by Tk's geometry manager - nothing is resized later.
      * Scrolling = changing the offset and re-placing the frame higher up.
      * The gutter is always reserved, so showing/hiding the bar never changes
        the width of the page (that was the "stretching from the right"), and
        the bar can never sit on top of the content.
      * One global handler sends mouse-wheel / touchpad events to the innermost
        ScrollFrame under the pointer.
    """

    WHEEL_PIXELS = 60          # how far one mouse-wheel notch scrolls
    GUTTER = 14                # width reserved for the scrollbar (Figma px)
    OVERFLOW_MIN = 8           # only show the bar if at least this much is hidden (px)
    MIN_HEIGHT = 200           # the height a scroll area asks for (it grows with expand=True)

    def __init__(self, master, fg_color="transparent", corner_radius=0, fill_height=False):
        """
        fill_height=True: when the content is SHORTER than the visible area,
        stretch it to fill the area (so grid rows with weight can grow), and
        only scroll when the window is too small for the content.
        """
        colour = _background_of(master) if fg_color == "transparent" else fg_color
        self._sf_fill_height = fill_height
        self._sf_outer = _ScrollOuter(master, fg_color=colour, corner_radius=corner_radius)
        inset = corner_radius // 2
        # Layout of the outer box: column 0 = viewport, column 1 = a FIXED 14 px
        # gutter for the scrollbar. The gutter is always reserved, so the bar
        # never covers content and the page never changes width when it appears.
        self._sf_outer.grid_columnconfigure(0, weight=1)
        self._sf_outer.grid_columnconfigure(1, minsize=self.GUTTER)
        self._sf_outer.grid_rowconfigure(0, weight=1)
        # The viewport asks for a FIXED height (the old scrollbar's 200 px). The box's
        # requested size must not depend on whether the scrollbar is showing:
        #   * if it did, showing the bar could give the box more room, which hid the
        #     bar, which took the room away again... (the RecursionError loop), and
        #   * lists such as Admin's appointments rely on this height to get space.
        self._sf_viewport = tk.Frame(self._sf_outer, bg=T.resolve(colour), bd=0, highlightthickness=0,
                                     height=int(self.MIN_HEIGHT * T.scale(master)))
        self._sf_viewport.grid(row=0, column=0, sticky="nsew", padx=(inset, 0), pady=inset)
        super().__init__(self._sf_viewport, fg_color=colour, corner_radius=0)
        # height=20: the bar is stretched to the full height by sticky="ns" anyway, and
        # a small requested height means it never changes the size the box asks for
        # (that comes from the viewport above).
        self._sf_bar = ctk.CTkScrollbar(self._sf_outer, command=self._sf_on_bar, width=12, height=20,
                                        fg_color="transparent", button_color=T.BORDER,
                                        button_hover_color=T.MUTED)
        self._sf_outer.inner = self
        self._sf_outer_dying = False
        self._sf_done = False
        self._sf_offset = 0.0
        self._sf_bar_shown = False
        self._sf_busy = False                  # True while _sf_refresh runs (re-entry guard)
        self._sf_again = False                 # a refresh is already scheduled (see _sf_schedule)
        self._sf_recent = []                   # times of scheduled refreshes (throttle)
        self._sf_warned = False
        self._sf_placed = None                 # last (y, height) given to place - skip repeats
        self._sf_bar_range = None              # last values given to the scrollbar
        self._sf_toggles = []                  # when the bar was last shown/hidden (loop breaker)
        self._sf_bar_locked = False            # True = the bar stays as it is (it was flickering)
        tk.Frame.place_configure(self, x=0, y=0, relwidth=1)      # tk's own place: no CTk scaling
        # Size changes are handled a moment LATER (a timer), never inside Tk's own
        # layout pass - see _sf_schedule.
        self._sf_viewport.bind("<Configure>", lambda _e=None: self._sf_schedule(), add="+")
        self.bind("<Configure>", lambda _e=None: self._sf_schedule())   # content grew or shrank
        self._sf_last_sizes = None
        self._sf_poll_id = None
        self._sf_watch()
        _SCROLL_AREAS.add(self)
        _install_wheel(self.winfo_toplevel())

    def _sf_watch(self):
        """
        Re-check the content size 4 times a second. Tk sends no event when a
        frame's REQUESTED size changes (e.g. cards added after the page opened,
        or a list redrawn), and with fill_height the placed height would stay
        stale - squeezing the content. This tiny check keeps it correct.
        """
        try:
            sizes = self._sf_sizes()
            if sizes != self._sf_last_sizes:
                self._sf_last_sizes = sizes
                self._sf_refresh()
            self._sf_poll_id = self.after(250, self._sf_watch)
        except tk.TclError:
            pass                                  # window closing

    # --- geometry calls go to the outer box ---------------------------------
    def pack(self, **kwargs): return self._sf_outer.pack(**kwargs)
    def grid(self, **kwargs): return self._sf_outer.grid(**kwargs)
    def place(self, **kwargs): return self._sf_outer.place(**kwargs)
    def pack_forget(self): return self._sf_outer.pack_forget()
    def grid_forget(self): return self._sf_outer.grid_forget()

    # --- scrolling ------------------------------------------------------------
    def _sf_sizes(self):
        """(content height, visible height) in real pixels."""
        return max(self.winfo_reqheight(), 1), max(self._sf_viewport.winfo_height(), 1)

    def _sf_refresh(self):
        """
        Keep the offset in range, move the content, and show/hide the scrollbar.

        RE-ENTRY GUARD: on Windows, moving a widget makes Tk send <Configure>
        straight away (inside this method), which calls this method again. If
        each call changed something, that chain never ended -> RecursionError.
        Now a call that arrives while one is running is only remembered and done
        ONCE afterwards (after_idle), and nothing is re-placed or re-drawn unless
        its value actually changed.
        """
        if self._sf_busy:
            self._sf_schedule()
            return
        self._sf_busy = True
        try:
            content, view = self._sf_sizes()
            self._sf_offset = min(max(self._sf_offset, 0.0), max(content - view, 0))
            y = -int(self._sf_offset)
            # fill_height: at least as tall as the window, so weighted grid rows can grow;
            # otherwise natural height (no height= given, Tk follows the content by itself)
            height = max(content, view) if self._sf_fill_height else None
            if (y, height) != self._sf_placed:
                self._sf_placed = (y, height)
                if height is None:
                    tk.Frame.place_configure(self, y=y)
                else:
                    tk.Frame.place_configure(self, y=y, height=height)
            # Hysteresis: the bar appears when more than OVERFLOW_MIN px is hidden, but
            # only goes again when nothing is hidden - so it can't flicker on and off.
            want_bar = self.can_scroll() or (self._sf_bar_shown and content > view)
            if self._sf_bar_locked:
                want_bar = self._sf_bar_shown              # flickering was detected: leave it alone
            if want_bar:
                bar_range = (self._sf_offset / content, min((self._sf_offset + view) / content, 1.0))
                if bar_range != self._sf_bar_range:
                    self._sf_bar_range = bar_range
                    self._sf_bar.set(*bar_range)
                if not self._sf_bar_shown:
                    self._sf_bar_shown = True
                    self._sf_bar.grid(row=0, column=1, sticky="ns", pady=4)
                    self._sf_note_toggle(content, view)
            elif self._sf_bar_shown:
                self._sf_bar_shown = False
                self._sf_bar.grid_remove()               # the 14 px gutter stays, so nothing moves
                self._sf_note_toggle(content, view)
        except tk.TclError:
            pass                                  # window closing
        finally:
            self._sf_busy = False

    def _sf_note_toggle(self, content, view):
        """
        LOOP BREAKER. If the bar has been shown/hidden more than 6 times in one
        second, something in the layout is fighting it (showing the bar changes the
        space, which hides it, which changes the space back...). Then the bar is
        locked as it is, so the box stops repainting and the window stays responsive.
        A note is printed so the cause can be found.
        """
        now = time.monotonic()
        self._sf_toggles = [t for t in self._sf_toggles if now - t < 1.0] + [now]
        if len(self._sf_toggles) > 6 and not self._sf_bar_locked:
            self._sf_bar_locked = True
            print(f"[scroll] {self._sf_outer}: scrollbar kept flickering "
                  f"(content {content} px, visible {view} px) - locked it")

    def _sf_schedule(self):
        """
        Ask for ONE refresh a few milliseconds from now.

        Why a timer and not straight away: Tk lays widgets out in its "idle" pass
        and sends <Configure> from inside it. Refreshing right there could move the
        content, which made Tk lay out again in the same pass, and so on - on
        Windows that froze the window when it was maximised. A timer runs only after
        Tk has finished laying out and painting, so the window always stays alive.

        Throttle: if more than 40 refreshes were needed in one second, the layout
        is fighting itself; the next ones wait 250 ms (and a note is printed once),
        so even then it can only flicker slowly, never freeze.
        """
        if self._sf_again or self._sf_done:
            return
        self._sf_again = True
        now = time.monotonic()
        self._sf_recent = [t for t in self._sf_recent if now - t < 1.0] + [now]
        delay = 10
        if len(self._sf_recent) > 40:
            delay = 250
            if not self._sf_warned:
                self._sf_warned = True
                content, view = self._sf_sizes()
                print(f"[scroll] {self._sf_outer}: layout keeps changing "
                      f"(content {content} px, visible {view} px, bar {'on' if self._sf_bar_shown else 'off'})")
        try:
            self.after(delay, self._sf_refresh_later)
        except tk.TclError:
            self._sf_again = False

    def _sf_refresh_later(self):
        """The one refresh that was asked for while another was running."""
        self._sf_again = False
        if not self._sf_done:
            self._sf_refresh()

    def _sf_on_bar(self, action, value, unit=None):
        """Called when the scrollbar is dragged ('moveto', fraction) or clicked ('scroll', n, unit)."""
        content, view = self._sf_sizes()
        if action == "moveto":
            self._sf_offset = float(value) * content
        elif action == "scroll":
            step = view * 0.9 if unit == "pages" else self.WHEEL_PIXELS
            self._sf_offset += int(value) * step
        self._sf_refresh()

    def _sf_repaint(self):
        """
        Put the content back in its place and make Tk paint it again. Used after the
        window is resized or zoomed: on Windows a placed frame could keep showing an
        old (blank) picture - the "My Notes" list vanished after resizing.
          * place_forget + place again   -> Tk unmaps and re-maps it = a fresh paint
          * pack_propagate off and on    -> Tk re-measures the content (zooming sets a
                                            frame's size directly, which could leave a
                                            stale height behind)
        """
        try:
            tk.Frame.place_forget(self)
            tk.Frame.place_configure(self, x=0, y=-int(self._sf_offset), relwidth=1)
            self._sf_placed = None                 # placed afresh - let _sf_refresh set it again
            self.pack_propagate(False)
            self.pack_propagate(True)
            self._sf_last_sizes = None             # the 250 ms check re-measures next time
            self._sf_refresh()
        except tk.TclError:
            pass                                   # the area is being closed

    def can_scroll(self):
        """True only when a real amount is hidden (ignores 1-2 px rounding while a page lays out)."""
        content, view = self._sf_sizes()
        return content > view + self.OVERFLOW_MIN * T.scale(self)

    def scroll_pixels(self, pixels):
        self._sf_offset += pixels
        self._sf_refresh()

    def scroll_to_bottom(self):
        self.update_idletasks()
        self._sf_offset = float("inf")
        self._sf_refresh()

    # --- clean-up -----------------------------------------------------------------
    def destroy(self):
        if self._sf_done:
            return
        self._sf_done = True
        _SCROLL_AREAS.discard(self)
        if self._sf_poll_id:
            try:
                self.after_cancel(self._sf_poll_id)
            except (tk.TclError, ValueError):
                pass
        ctk.CTkFrame.destroy(self)
        if not self._sf_outer_dying:
            self._sf_outer.destroy()


def repaint_scroll_areas():
    """
    Repaint every scrolling area that is on screen (called after a resize or zoom).
    This works around a WINDOWS paint glitch. It is skipped on macOS: taking the
    content off screen and back moved the keyboard focus away, so a text box you
    were typing in stopped responding. Wherever it runs, the focus is put back.
    """
    if sys.platform == "darwin":
        return
    focused = None
    for area in list(_SCROLL_AREAS):
        try:
            focused = focused or area.focus_get()
        except (tk.TclError, KeyError, AttributeError):
            pass
        area._sf_repaint()
    try:
        if focused is not None and focused.winfo_exists():
            focused.focus_set()                          # typing carries on where it was
    except (tk.TclError, AttributeError):
        pass


def _area_under_pointer(root, event):
    """Innermost scrollable ScrollFrame whose viewport contains the mouse pointer."""
    try:
        widget = root.winfo_containing(event.x_root, event.y_root)
    except (tk.TclError, KeyError):
        return None
    if widget is None:
        return None
    path = str(widget)
    try:
        if widget.winfo_class() == "Text" and widget.yview() != (0.0, 1.0):
            return None                             # a long text box scrolls itself
    except (tk.TclError, AttributeError):
        pass
    best = None
    for area in list(_SCROLL_AREAS):
        view_path = str(area._sf_viewport)
        if path == view_path or path.startswith(view_path + "."):
            if area.can_scroll() and (best is None or len(view_path) > len(str(best._sf_viewport))):
                best = area
    return best


def _install_wheel(root):
    """
    Bind mouse wheel + touchpad ONCE for the whole app. bind_all() covers every
    window (main window and pop-ups), so installing it twice would scroll twice.
    It is re-installed only if the window it was installed on has been closed.
    """
    if _WHEEL_ROOT:
        try:
            if _WHEEL_ROOT[0].winfo_exists():
                return
        except tk.TclError:
            pass
        _WHEEL_ROOT.clear()
    _WHEEL_ROOT.append(root)

    def on_wheel(event=None):
        if event is None:
            return
        area = _area_under_pointer(root, event)
        if area is None:
            return
        if getattr(event, "num", None) in (4, 5):                  # Linux buttons
            area.scroll_pixels(-ScrollFrame.WHEEL_PIXELS if event.num == 4 else ScrollFrame.WHEEL_PIXELS)
        elif sys.platform == "darwin":                              # macOS: small deltas
            area.scroll_pixels(-event.delta * 4)
        else:                                                       # Windows: 120 per notch
            area.scroll_pixels(-event.delta / 120 * ScrollFrame.WHEEL_PIXELS)

    def on_touchpad(event=None):
        """Tk 9 touchpad: delta packs dx (high 16 bits) and dy (low 16 bits)."""
        if event is None:
            return
        area = _area_under_pointer(root, event)
        if area is None:
            return
        dy = event.delta & 0xFFFF
        if dy >= 0x8000:
            dy -= 0x10000
        area.scroll_pixels(-dy)

    root.bind_all("<MouseWheel>", on_wheel, add="+")
    root.bind_all("<Button-4>", on_wheel, add="+")
    root.bind_all("<Button-5>", on_wheel, add="+")
    try:
        root.bind_all("<TouchpadScroll>", on_touchpad, add="+")     # exists only in Tk 9
    except tk.TclError:
        pass


# =========================================================================
# Safe click focus (Windows fix)
# =========================================================================
def _focus_clicked_widget(event=None):
    if event is None:
        return
    """
    CustomTkinter gives focus to whatever was clicked (so entries can lose focus).
    Its own version crashes with "bad window path name" when the click itself
    closed that widget - e.g. a button that switches page or closes a pop-up.
    This version checks the widget still exists first.
    """
    widget = event.widget
    try:
        if not hasattr(widget, "focus_set") or not widget.winfo_exists():
            return
        # macOS: a list that must not take focus (a 'noActivates' help window) -
        # moving Tk's focus into it left text boxes unable to focus after it closed
        for popup in _OPEN_DROPDOWNS:
            if popup.mac_style and not popup.takes_typing and str(widget).startswith(str(popup)):
                return
        if sys.platform == "darwin" and widget.focus_displayof() is None:
            # macOS: the app's window isn't the active one (e.g. just after a list
            # closed) - make it active first, or the text box ignores the click
            widget.winfo_toplevel().focus_force()
        widget.focus_set()
    except (tk.TclError, AttributeError, KeyError):
        pass


def disarm_click_animations(widget):
    """
    Call just BEFORE destroying a page or pop-up.

    Every CTkButton, when released, schedules a colour "click animation" 100 ms
    later (self.after(100, ...)). If the click closed the page, that timer fires
    on a button that no longer exists and Tk prints "invalid command name ...".
    Setting the button's _click_animation_running flag to False makes the
    pending animation do nothing. (_click_animation_running is a CustomTkinter
    internal attribute - checked with hasattr so a future version can't crash us.)
    """
    for child in widget.winfo_children():
        disarm_click_animations(child)
    if hasattr(widget, "_click_animation_running"):
        widget._click_animation_running = False


def install_mac_label_fix():
    """
    macOS only. Tk on macOS makes each text label exactly as tall as the font
    SAYS it is, and for some fonts that is too short for letters that hang below
    the line - the bottom of "g", "p", "y" was cut off (e.g. "Goal Tracking" in
    the sidebar), however tall the label itself was made.
    Fix: every CTkLabel's inner text gets 2 px of room above and below (Tk's
    "pady"). Done once, by wrapping CTkLabel's set-up; Windows is not touched.
    """
    if sys.platform != "darwin" or getattr(ctk.CTkLabel, "_calmora_mac_fix", False):
        return
    original_init = ctk.CTkLabel.__init__

    def init_with_room(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        try:
            inner = self._label                     # CustomTkinter's inner tk.Label (internal name)
            if int(inner.cget("pady")) < 2:
                inner.configure(pady=2)
        except (AttributeError, tk.TclError, ValueError):
            pass                                    # a future CustomTkinter may name it differently

    ctk.CTkLabel.__init__ = init_with_room
    ctk.CTkLabel._calmora_mac_fix = True


def install_safe_click_focus(window):
    """Replace CustomTkinter's global <Button-1> focus handler with the safe one.
    Must be called after the main window and after every pop-up is created,
    because each CTkToplevel adds CustomTkinter's handler again."""
    window.bind_all("<Button-1>", _focus_clicked_widget)


# =========================================================================
# Pop-up windows
# =========================================================================
OPEN_POPUPS = []           # dialogs currently showing (closed when the page changes; used by tests)
BACKDROP_DIM = 0.45       # how much the app behind a dialog is darkened (0 = not at all, 1 = black)


def _window_snapshot(window):
    """
    A picture of the app window as it looks right now (Pillow ImageGrab), used
    as the dimmed background behind a dialog. Returns None where that isn't
    possible (e.g. macOS without screen-recording permission) - then a plain
    dark colour is used instead.
    """
    try:
        from PIL import ImageGrab
        window.update_idletasks()
        x, y = window.winfo_rootx(), window.winfo_rooty()
        width, height = window.winfo_width(), window.winfo_height()
        if width < 50 or height < 50:
            return None
        return ImageGrab.grab(bbox=(x, y, x + width, y + height), all_screens=True).convert("RGB")
    except Exception:                   # any platform / permission problem -> plain backdrop
        return None


def close_popups():
    """Close every open dialog (called when the app moves to another page)."""
    for popup in list(OPEN_POPUPS):
        popup.destroy()


class Popup(ctk.CTkFrame):
    """
    A dialog INSIDE the main window - not a separate window.

        +---------------------------------------------+
        |  the app, dimmed (a snapshot of the window) |
        |        +---------------------------+        |
        |        | TITLE                   ✕ |        |
        |        | ...dialog content...      |        |
        |        +---------------------------+        |
        +---------------------------------------------+

    HOW
        self.backdrop  a canvas placed over the whole window. It shows a
                       darkened picture of the app and draws the white rounded
                       card (with a soft shadow) in the middle - drawn with
                       Pillow so the corners are smooth at any zoom.
        self           (this frame) sits on the card, MARGIN px inside its
                       rounded edge, and holds the content. Subclasses pack
                       their widgets into self exactly as before.
    The backdrop covers the app, so clicks can't reach the page behind.
    Close with the ✕, or by calling self.destroy().

    width / height: size of the content area in Figma px (a 44 px title row is added).
    """

    RADIUS = 20          # card corner roundness
    MARGIN = 8           # rounded edge drawn this far outside the content frame
    HEADER = 44          # the title + ✕ row

    def __init__(self, parent, title, width, height):
        close_dropdowns()
        root = parent.winfo_toplevel()
        self.snapshot = _window_snapshot(root)          # taken BEFORE the backdrop covers the app
        self.picture = None
        self.card_size = (width, height + self.HEADER)
        self.backdrop = tk.Canvas(root, highlightthickness=0, bd=0, bg=T.resolve(T.BACKDROP))
        self.backdrop.place_configure(x=0, y=0, relwidth=1, relheight=1)    # tk place: whole window
        super().__init__(self.backdrop, fg_color=T.SURFACE, bg_color=T.SURFACE, corner_radius=0,
                         width=width, height=height + self.HEADER)
        self.pack_propagate(False)
        self.place(relx=0.5, rely=0.5, anchor="center")
        header = ctk.CTkFrame(self, fg_color="transparent", height=self.HEADER)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text=title.upper(), font=T.font(11, "bold"), text_color=T.MUTED,
                     anchor="w").pack(side="left", padx=(16, 0))
        ctk.CTkButton(header, text="✕", width=32, height=32, corner_radius=16, fg_color="transparent",
                      hover_color=T.FIELD, text_color=T.TEXT, font=T.font(14), command=self.destroy).pack(
            side="right", padx=(0, 6))
        # NOTE: no install_safe_click_focus(self) here. That calls bind_all, which
        # CustomTkinter forbids on ordinary widgets (it raises AttributeError) - it is
        # only for windows, and the main window already has it.
        self.backdrop.bind("<Configure>", lambda _e=None: self._draw_backdrop())
        OPEN_POPUPS.append(self)

    def _draw_backdrop(self):
        width, height = self.backdrop.winfo_width(), self.backdrop.winfo_height()
        if width < 20 or height < 20:
            return
        k = T.scale(self)
        card_w, card_h = round(self.card_size[0] * k), round(self.card_size[1] * k)
        margin, radius = round(self.MARGIN * k), round(self.RADIUS * k)
        left, top = (width - card_w) // 2 - margin, (height - card_h) // 2 - margin
        box = (left, top, left + card_w + 2 * margin, top + card_h + 2 * margin)
        self.backdrop.delete("all")
        try:
            from PIL import Image, ImageDraw, ImageFilter, ImageTk
            dim = Image.new("RGB", (width, height), T.resolve(T.BACKDROP))
            if self.snapshot is not None:
                image = Image.blend(self.snapshot.resize((width, height)), dim, BACKDROP_DIM)
            else:
                image = dim
            shadow = Image.new("L", (width, height), 0)                  # soft shadow under the card
            ImageDraw.Draw(shadow).rounded_rectangle((box[0], box[1] + 6, box[2], box[3] + 6), radius, fill=90)
            image.paste(Image.new("RGB", (width, height), (0, 0, 0)), (0, 0), shadow.filter(ImageFilter.GaussianBlur(14)))
            big = 4                                                       # the card: drawn 4x, shrunk = smooth corners
            card_w2, card_h2 = box[2] - box[0], box[3] - box[1]
            mask = Image.new("L", (card_w2 * big, card_h2 * big), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, card_w2 * big - 1, card_h2 * big - 1), radius * big, fill=255)
            image.paste(Image.new("RGB", (card_w2, card_h2), T.resolve(T.SURFACE)), box[:2],
                        mask.resize((card_w2, card_h2), Image.LANCZOS))
            self.picture = ImageTk.PhotoImage(image)
            self.backdrop.create_image(0, 0, image=self.picture, anchor="nw")
        except Exception:                                                 # no Pillow: plain shapes
            self.backdrop.create_rectangle(0, 0, width, height, fill=T.resolve(T.BACKDROP), outline="")
            self.backdrop.create_rectangle(*box, fill=T.resolve(T.SURFACE), outline="")

    def destroy(self):
        if self in OPEN_POPUPS:
            OPEN_POPUPS.remove(self)
        disarm_click_animations(self)      # see disarm_click_animations()
        backdrop = self.backdrop
        super().destroy()
        try:
            backdrop.destroy()
        except tk.TclError:                # already gone with the window
            pass


class Segmented(ctk.CTkFrame):
    """
    Pill-shaped tabs ("Light | Dark", "Upcoming | Past & cancelled | All").
    Replaces CTkSegmentedButton, which can only have ONE text colour - so the
    selected tab came out dark green text on a dark green background. Here each
    tab is a separate pill: the selected one is dark green with WHITE text, the
    others use the pale `tone` with normal text.

        tabs = Segmented(parent, ["Light", "Dark"], command=on_change, value="Light")
        tabs.get() / tabs.set("Dark")       (set() does not call the command)

    EQUAL WIDTHS: the pills sit in grid columns of one "uniform" group with the
    same weight, so they are always exactly the same width. (They used to be
    packed side by side; in a narrow window pack squeezes the LAST one first, so
    "Dark" came out smaller than "Light".)
    """

    def __init__(self, parent, values, command=None, value=None, height=36, font_size=13, tone=T.FIELD, gap=8):
        # The holder is transparent: no box is drawn behind the pills. (A rounded
        # CTkFrame behind them showed as a rectangle at the corners on Windows.)
        super().__init__(parent, fg_color="transparent", height=height)
        self.command = command
        self.value = value if value in values else values[0]
        self.tone = tone
        self.buttons = {}
        group = f"segmented{id(self)}"                    # this widget's own uniform group
        for column, name in enumerate(values):
            self.grid_columnconfigure(column, weight=1, uniform=group)
            # each tab is its own rounded pill; the chosen one turns dark green
            button = ctk.CTkButton(self, text=name, height=height, corner_radius=height // 2,
                                   font=T.font(font_size, "bold"), command=lambda n=name: self._click(n))
            button.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else gap, 0))
            self.buttons[name] = button
        self._paint()

    def _paint(self):
        for name, button in self.buttons.items():
            chosen = name == self.value
            button.configure(fg_color=T.PRIMARY if chosen else self.tone,
                             hover_color=T.PRIMARY_HOVER if chosen else T.BORDER,
                             text_color=T.ON_PRIMARY if chosen else T.TEXT)

    def _click(self, name):
        if name == self.value:
            return
        self.value = name
        self._paint()
        if self.command:
            self.command(name)

    def get(self):
        return self.value

    def set(self, name):
        if name in self.buttons:
            self.value = name
            self._paint()


def show_validation(error, fields, parent=None):
    """
    Show a ValidationError: messages go under the matching field; anything
    without a field (key 'form') appears in a message dialog.
    fields : dict {field_name: Field-like object}
    """
    for field in fields.values():
        field.clear_error()
    leftovers = []
    for name, message in error.errors.items():
        if name in fields:
            fields[name].set_error(message)
        else:
            leftovers.append(message)
    if leftovers:
        _message("showerror", "Please check", "\n".join(leftovers), parent)


# ---------------------------------------------------------------------------
# Message dialogs (info / error / warning / yes-no) - INSIDE the window
# ---------------------------------------------------------------------------
# Tests set DIALOG_HOOK to a function(kind, title, message) -> answer, so no
# real window is needed: it records the message and answers "yes".
DIALOG_HOOK = None

MESSAGE_STYLES = {           # kind -> (small label colour, main button text, has a Cancel button)
    "showinfo": (T.PRIMARY, "OK", False),
    "showwarning": (T.WARNING, "OK", False),
    "showerror": (T.DANGER, "OK", False),
    "ask": (T.PRIMARY, "Yes", True),
}


class MessageDialog(Popup):
    """
    A short message with OK (or Cancel / Yes) - the in-window replacement for
    Windows' message boxes. Enter = the main button, Esc = Cancel / close.
    After it closes, self.answer is True (OK / Yes) or False (Cancel / ✕ / Esc).
    """

    WIDTH = 440

    def __init__(self, parent, kind, title, message):
        colour, main_text, can_cancel = MESSAGE_STYLES[kind]
        # Height from the text: about 52 characters per line at 14 px in a 440 px card
        lines = sum(max(1, -(-len(part) // 52)) for part in str(message).split("\n"))
        super().__init__(parent, title, self.WIDTH, 118 + 21 * lines)
        self.answer = False
        text = ctk.CTkLabel(self, text=message, font=T.font(14), text_color=T.BODY, anchor="nw",
                            justify="left", wraplength=self.WIDTH - 48)
        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", padx=24, pady=(0, 22))
        ctk.CTkFrame(self, fg_color=colour, width=36, height=4, corner_radius=2).pack(anchor="w", padx=24)
        text.pack(fill="both", expand=True, padx=24, pady=(12, 12))
        main = primary_button(buttons, main_text, lambda: self.close(True), width=110)
        main.pack(side="right")
        if can_cancel:
            soft_button(buttons, "Cancel", lambda: self.close(False), width=110).pack(side="right", padx=(0, 10))
        # Keys: the backdrop takes the keyboard focus while the dialog is open
        self.backdrop.bind("<Return>", lambda _e=None: self.close(True))
        self.backdrop.bind("<KP_Enter>", lambda _e=None: self.close(True))
        self.backdrop.bind("<Escape>", lambda _e=None: self.close(False))
        try:
            self.backdrop.focus_set()
        except (tk.TclError, AttributeError):
            pass

    def close(self, answer):
        self.answer = answer
        self.destroy()


def _message(kind, title, message, parent=None):
    """
    Show a message dialog and WAIT until it is closed (like messagebox did).
    wait_window keeps the app responsive (it runs Tk's event loop) while waiting.
    """
    if DIALOG_HOOK is not None:
        return DIALOG_HOOK(kind, title, message)
    root = parent.winfo_toplevel() if parent is not None else tk._default_root
    if root is None:                              # no window at all (should not happen)
        return False
    dialog = MessageDialog(root, kind, title, message)
    root.wait_window(dialog)
    return dialog.answer


def confirm(title, message, parent=None):
    """Yes / Cancel question. Returns True for Yes."""
    return bool(_message("ask", title, message, parent))


def info(title, message, parent=None):
    _message("showinfo", title, message, parent)


def warning(title, message, parent=None):
    _message("showwarning", title, message, parent)


def error(title, message, parent=None):
    _message("showerror", title, message, parent)


# =========================================================================
# Drawing with tk.Canvas
# =========================================================================
# Wave outline traced from the Figma "deco/waves" vectors (1152 x 76 px).
# Each list is (x as fraction of width, y as fraction of height) for the TOP edge
# of one layer, lightest first. The shape is one broad dip in the middle.
WAVE_LAYERS = [
    (T.WAVE_LIGHT, [(0, .53), (.06, .38), (.11, .29), (.17, .26), (.22, .26), (.28, .33), (.33, .45),
                    (.39, .57), (.44, .66), (.50, .71), (.56, .71), (.61, .64), (.67, .53), (.72, .41),
                    (.78, .33), (.83, .29), (.89, .29), (.94, .36), (1, .36)]),
    (T.WAVE_MID, [(0, .74), (.06, .62), (.11, .57), (.17, .53), (.22, .53), (.28, .54), (.33, .62),
                  (.39, .71), (.44, .78), (.50, .83), (.56, .86), (.61, .83), (.67, .80), (.72, .74),
                  (.78, .66), (.83, .59), (.89, .57), (.94, .57), (1, .57)]),
    (T.WAVE_DARK, [(0, .84), (.06, .80), (.11, .78), (.17, .75), (.22, .74), (.28, .75), (.33, .78),
                   (.39, .80), (.44, .86), (.50, .89), (.56, .92), (.61, .95), (.67, .92), (.72, .89),
                   (.78, .87), (.83, .86), (.89, .80), (.94, .78), (1, .78)]),
]


def corner_masks(canvas, width, height, radius, colour, top=False, bottom=True):
    """
    tk.Canvas is always rectangular. To make a canvas sit flush in the rounded
    corner of a card, paint the bits OUTSIDE a quarter-circle in the colour
    behind the card (so the corner looks rounded).
    """
    import math
    corners = []
    if bottom:
        corners += [(radius, height - radius, 90, 180, 0, height), (width - radius, height - radius, 0, 90, width, height)]
    if top:
        corners += [(radius, radius, 180, 270, 0, 0), (width - radius, radius, 270, 360, width, 0)]
    for cx, cy, a_start, a_end, corner_x, corner_y in corners:
        points = [corner_x, corner_y]
        for step in range(13):
            angle = math.radians(a_start + (a_end - a_start) * step / 12)
            points += [cx + radius * math.cos(angle), cy + radius * math.sin(angle)]
        canvas.create_polygon(points, fill=T.resolve(colour), outline="")


class Wave(tk.Canvas):
    """
    The soft three-layer green waves along the bottom of Figma cards.
    rounded=True paints the card's rounded bottom corners (outside colour =
    `behind`) so the waves can run edge-to-edge like the Figma.
    """

    def __init__(self, parent, height=76, card_tone=T.SURFACE, rounded=False, behind=T.BG, radius=T.RADIUS):
        self.k = T.scale(parent)
        super().__init__(parent, height=int(height * self.k), highlightthickness=0, bd=0,
                         bg=T.resolve(card_tone))
        self.rounded, self.behind, self.radius = rounded, behind, radius
        self.bind("<Configure>", lambda _e=None: self._draw())

    def _draw(self):
        self.delete("all")
        width, height = max(self.winfo_width(), 50), int(self["height"])
        for colour, outline in WAVE_LAYERS:
            # smooth=True rounds off every corner of the polygon, which used to pull
            # the wave in a few px before the right edge (a white sliver showed).
            # So: start/end 6 px OUTSIDE the canvas, and list each bottom corner
            # twice - a repeated point stays a sharp corner in a smooth polygon.
            first_y, last_y = outline[0][1] * height, outline[-1][1] * height
            points = [-6, first_y]
            for fx, fy in outline:
                points += [fx * width, fy * height]
            points += [width + 6, last_y,
                       width + 6, height + 2, width + 6, height + 2,
                       -6, height + 2, -6, height + 2]
            self.create_polygon(points, fill=T.resolve(colour), outline="", smooth=True)
        if self.rounded:
            corner_masks(self, width, height, self.radius * self.k, self.behind)


class GradientBar(tk.Canvas):
    """
    The landing page "Get started" bar: rounded rectangle with a left-to-right
    dark-green -> teal gradient, white text on the left and a button on the right.
    Gradient = one thin vertical line per 2 px, colour blended between the ends.
    """

    def __init__(self, parent, label, button_text, command, height=83, behind=T.BG):
        self.k = T.scale(parent)
        super().__init__(parent, height=int(height * self.k), highlightthickness=0, bd=0, bg=T.resolve(behind))
        self.label, self.behind = label, behind
        self.button = ctk.CTkButton(self, text=button_text, command=command, width=180, height=45,
                                    corner_radius=T.FIELD_RADIUS, fg_color=T.GREEN, hover_color=T.SURFACE,
                                    text_color=T.TEXT, font=T.font(13, "bold"),
                                    bg_color=T.resolve(T.GRADIENT_END))
        self.bind("<Configure>", lambda _e=None: self._draw())

    @staticmethod
    def _blend(start, end, t):
        a, b = start.lstrip("#"), end.lstrip("#")
        rgb = [round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t) for i in (0, 2, 4)]
        return "#%02X%02X%02X" % tuple(rgb)

    def _draw(self):
        self.delete("all")
        width, height = max(self.winfo_width(), 100), int(self["height"])
        start, end = T.resolve(T.GRADIENT_START), T.resolve(T.GRADIENT_END)
        for x in range(0, width, 2):
            self.create_line(x, 0, x, height, fill=self._blend(start, end, x / width), width=2)
        corner_masks(self, width, height, T.RADIUS * self.k, self.behind, top=True, bottom=True)
        self.create_text(20 * self.k, height / 2, text=self.label, anchor="w", fill="#FFFFFF",
                         font=T.canvas_font(20, "bold", k=self.k))
        self.create_window(width - 20 * self.k, height / 2, window=self.button, anchor="e")


def _hex_to_rgb(colour):
    colour = colour.lstrip("#")
    return tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))


class _DecoratedCanvas(tk.Canvas):
    """
    Shared base for cards drawn on a canvas (background art + text + clickable
    links). CustomTkinter widgets can't sit transparently on top of gradients or
    decorative shapes, so the whole card is one canvas:
      * _art(width, height) returns a Pillow image for the background,
      * _texts() draws the text items on top,
      * add_link() makes a text item clickable with a hover colour.
    Everything is laid out in Figma px and multiplied by self.k (the zoom).
    """

    HEIGHT = 168
    RADIUS = 20

    def __init__(self, parent, behind=T.BG):
        self.k = T.scale(parent)
        super().__init__(parent, height=int(self.HEIGHT * self.k), highlightthickness=0, bd=0,
                         bg=T.resolve(behind))
        self.behind = behind
        self.picture = None                  # keep a reference or Tk drops the image
        self.redraw_job = None
        self.bind("<Configure>", self._schedule)

    def _schedule(self, _event=None):
        if self.redraw_job:
            self.after_cancel(self.redraw_job)
        self.redraw_job = self.after(30, self._redraw)

    def _rounded(self, image):
        """Clip the card art to a rounded rectangle on the page colour."""
        from PIL import ImageDraw
        mask = Image.new("L", image.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, image.width - 1, image.height - 1),
                                               radius=int(self.RADIUS * self.k), fill=255)
        page = Image.new("RGBA", image.size, T.resolve(self.behind))
        page.paste(image, (0, 0), mask)
        return page

    def _redraw(self):
        self.redraw_job = None
        width, height = self.winfo_width(), self.winfo_height()
        if width < 50 or height < 20:
            return
        self.delete("all")
        try:
            from PIL import ImageTk
            self.picture = ImageTk.PhotoImage(self._rounded(self._art(width, height)))
            self.create_image(0, 0, image=self.picture, anchor="nw")
        except Exception:                           # no Pillow: flat card
            self.create_rectangle(0, 0, width, height, fill=T.resolve(T.SURFACE), outline="")
        self._texts(width, height)

    def add_link(self, x, y, label, command, colour, hover, size=14, anchor="nw"):
        """A text item that behaves like a link: hand cursor, hover colour, click."""
        item = self.create_text(x, y, text=label, anchor=anchor, fill=colour,
                                font=T.canvas_font(size, "bold", k=self.k))
        self.tag_bind(item, "<Enter>", lambda _e=None: (self.itemconfigure(item, fill=hover), self.configure(cursor="hand2")))
        self.tag_bind(item, "<Leave>", lambda _e=None: (self.itemconfigure(item, fill=colour), self.configure(cursor="")))
        self.tag_bind(item, "<Button-1>", lambda _e=None: command())
        return item


class HeroCard(_DecoratedCanvas):
    """
    Figma "Welcome and daily check-in" card (968 x 168):
        diagonal gradient #16403A -> #168268, soft glow + two faint rings top-right,
        48 px frosted icon box with a sprout (x=892, y=28),
        eyebrow y=28 (11 px), title y=55 (30 px serif), text y=106 (15 px),
        links y=138: "Start with a mood check-in" (left) and "Explore your toolkit ->" (right).
    """

    HEIGHT = 168

    def __init__(self, parent, eyebrow_text, title, body, left_link, right_link):
        super().__init__(parent)
        self.content = (eyebrow_text, title, body, left_link, right_link)

    def _art(self, width, height):
        from PIL import ImageDraw, ImageFilter
        k = self.k
        start, end = _hex_to_rgb("#16403A"), _hex_to_rgb("#168268")
        # left -> right gradient (Pillow's built-in gradient runs top -> bottom, so turn it 90 degrees)
        gradient = Image.linear_gradient("L").rotate(90).resize((width, height))    # dark left -> teal right
        image = Image.composite(Image.new("RGBA", (width, height), end + (255,)),
                                Image.new("RGBA", (width, height), start + (255,)), gradient)
        # decorations are positioned from the card's RIGHT edge (Figma card is 968 wide)
        glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
        gx = width - (968 - 700) * k
        ImageDraw.Draw(glow).ellipse((gx, -110 * k, gx + 280 * k, 90 * k), fill=(80, 190, 160, 120))
        image = Image.alpha_composite(image, glow.filter(ImageFilter.GaussianBlur(40 * k)))
        # faint rings: drawn on their own layer and BLENDED in (drawing a see-through
        # colour straight onto the image would cut holes that show the page behind)
        ring_layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
        rings = ImageDraw.Draw(ring_layer)
        for left_x, top_y, size in ((650, -230, 340), (710, -170, 220)):
            x0 = width - (968 - left_x) * k
            rings.ellipse((x0, top_y * k, x0 + size * k, top_y * k + size * k),
                          outline=(255, 255, 255, 34), width=max(1, int(k)))
        image = Image.alpha_composite(image, ring_layer)
        # frosted icon box + sprout
        box = Image.new("RGBA", image.size, (0, 0, 0, 0))
        bx, by, bs = width - (968 - 892) * k, 28 * k, 48 * k
        ImageDraw.Draw(box).rounded_rectangle((bx, by, bx + bs, by + bs), radius=14 * k,
                                              fill=(255, 255, 255, 40), outline=(255, 255, 255, 70),
                                              width=max(1, int(k)))
        image = Image.alpha_composite(image, box)
        icon = paint_icon("sprout", int(26 * k), "#FFFFFF")
        image.alpha_composite(icon, (int(bx + 11 * k), int(by + 11 * k)))
        return image

    def _texts(self, width, height):
        k = self.k
        eyebrow_text, title, body, left_link, right_link = self.content
        x = 28 * k
        self.create_text(x, 28 * k, text=eyebrow_text.upper(), anchor="nw", fill="#CFE5DC",
                         font=T.canvas_font(11, "bold", k=k))
        self.create_text(x, 55 * k, text=title, anchor="nw", fill="#FFFFFF", width=width - 120 * k,
                         font=T.canvas_font(30, "bold", serif=True, k=k))
        self.create_text(x, 106 * k, text=body, anchor="nw", fill="#E3F0EA", width=width - 120 * k,
                         font=T.canvas_font(15, k=k))
        self.add_link(x, 138 * k, left_link[0], left_link[1], "#FFFFFF", "#CFE5DC")
        self.add_link(width - 28 * k, 138 * k, right_link[0], right_link[1], "#FFFFFF", "#CFE5DC", anchor="ne")


class FeatureCard(_DecoratedCanvas):
    """
    Figma "Negative feelings" / "Positive feelings" cards (472 x 188, 24 px padding):
        big pastel circle tucked into the top-right corner (200 px, at x=372, y=-90),
        44 px icon box (x=404, y=24) with a cloud / sun,
        eyebrow y=24 (11 px), title y=51 (22 px serif), text y=93 (14 px, 424 wide),
        link y=145 (14 px).
    tone = "rose" (negative feelings), "green" (positive feelings) or "peach".
    """

    HEIGHT = 188
    # Each colour is a (light, dark) pair, picked with T.resolve() when drawing.
    # Dark mode needs its own set: the Figma pastels glow on a dark card and the dark
    # title colours disappear into it (the old "Negative feelings" title was unreadable).
    # The dark blobs use the same deep shades as theme.py's dark card tones.
    TONES = {
        #          blob                    icon box                box border              icon
        #          eyebrow                 title                   link                    link hover
        "green": (("#E2F2EC", "#1F3A32"), ("#EDF7F3", "#25443B"), ("#CFE5DD", "#30594D"), ("#19665B", "#5FC2AE"),
                  ("#19665B", "#5FC2AE"), ("#193E3A", "#E4EEEA"), ("#19665B", "#5FC2AE"), ("#13514A", "#86D9C7")),
        "peach": (("#F7E4D5", "#473526"), ("#FBEEE4", "#523D2C"), ("#EFD3BF", "#664C37"), ("#B0603A", "#E59A72"),
                  ("#A8552F", "#E59A72"), ("#2D221C", "#E4EEEA"), ("#A8552F", "#E59A72"), ("#7E3F22", "#F0B593")),
        "rose": (("#F8E0DB", "#462E28"), ("#FCEEEB", "#523630"), ("#F0CEC7", "#68453D"), ("#B4443A", "#E58176"),
                 ("#B4443A", "#E58176"), ("#3A2320", "#E4EEEA"), ("#B4443A", "#E58176"), ("#8E342C", "#F09B91")),
    }

    def colours(self):
        """The 8 colours for this card's tone, for the current light/dark mode."""
        return [T.resolve(pair) for pair in self.TONES[self.tone]]

    def __init__(self, parent, tone, icon, eyebrow_text, title, body, link_text, command):
        super().__init__(parent)
        self.tone, self.icon_name = tone, icon
        self.content = (eyebrow_text, title, body, link_text, command)

    def _art(self, width, height):
        from PIL import ImageDraw
        k = self.k
        blob, box_fill, box_line, icon_colour = self.colours()[:4]
        image = Image.new("RGBA", (width, height), _hex_to_rgb(T.resolve(T.SURFACE)) + (255,))
        pen = ImageDraw.Draw(image)
        bx0 = width - (472 - 372) * k                       # circle hangs off the top-right corner
        pen.ellipse((bx0, -90 * k, bx0 + 200 * k, 110 * k), fill=blob)
        ix, iy, size = width - (472 - 404) * k, 24 * k, 44 * k
        pen.rounded_rectangle((ix, iy, ix + size, iy + size), radius=12 * k, fill=box_fill, outline=box_line,
                              width=max(1, int(k)))
        image.alpha_composite(paint_icon(self.icon_name, int(22 * k), icon_colour),
                              (int(ix + 11 * k), int(iy + 11 * k)))
        return image

    def _texts(self, width, height):
        k = self.k
        eyebrow_text, title, body, link_text, command = self.content
        eyebrow_colour, title_colour, link, hover = self.colours()[4:]
        x = 24 * k
        self.create_text(x, 24 * k, text=eyebrow_text.upper(), anchor="nw", fill=eyebrow_colour,
                         font=T.canvas_font(11, "bold", k=k))
        self.create_text(x, 51 * k, text=title, anchor="nw", fill=title_colour,
                         font=T.canvas_font(22, "bold", serif=True, k=k))
        body_item = self.create_text(x, 93 * k, text=body, anchor="nw", fill=T.resolve(T.BODY),
                                     width=min(424 * k, width - 110 * k), font=T.canvas_font(14, k=k))
        # The link goes UNDER the text, wherever the text really ends. On a narrow
        # window the text wraps onto a third line, and a link at a fixed y=145 sat
        # on top of it. If the card is then too short, it grows (and shrinks back
        # to the Figma 188 px when there is room again).
        box = self.bbox(body_item)
        text_bottom = box[3] if box else 93 * k + 40 * k
        link_y = max(145 * k, text_bottom + 10 * k)
        self.add_link(x, link_y, link_text, command, link, hover)
        needed = int(max(self.HEIGHT * k, link_y + 20 * k + 22 * k))
        if abs(needed - height) > 1:
            self.configure(height=needed)                    # <Configure> -> drawn again at the new height


class ProgressRing(tk.Canvas):
    """
    Circular progress indicator (Goal Tracking 'Your progress').
    The arc starts at the top (90 degrees) and goes clockwise (negative extent):
    360 x percent / 100 degrees. show_text=True writes the percentage in the middle.
    """

    def __init__(self, parent, percent, size=64, card_tone=T.GREEN, show_text=False):
        k = T.scale(parent)                      # match CustomTkinter's display scaling
        size, pad, line = int(size * k), int(6 * k), max(2, int(7 * k))
        super().__init__(parent, width=size, height=size, highlightthickness=0, bd=0, bg=T.resolve(card_tone))
        self.create_oval(pad, pad, size - pad, size - pad, outline=T.resolve(T.SURFACE), width=line)
        extent = -359.9 * max(0, min(percent, 100)) / 100
        if percent > 0:
            self.create_arc(pad, pad, size - pad, size - pad, start=90, extent=extent,
                            style="arc", outline=T.resolve(T.PRIMARY), width=line)
        if show_text:
            self.create_text(size / 2, size / 2, text=f"{percent}%", fill=T.resolve(T.TEXT),
                             font=T.canvas_font(max(12, int(size / k * 0.24)), "bold", k=k))


class BarChart(tk.Canvas):
    """
    Small bar chart (Goal Tracking: tasks completed on each of the last 7 days).
    bars : list of (label, value). Bar heights are value / the biggest value;
    the number is written above each bar that isn't zero.
    """

    def __init__(self, parent, bars, height=70, card_tone=T.PEACH, colour=T.PRIMARY):
        self.k = T.scale(parent)
        super().__init__(parent, height=int(height * self.k), highlightthickness=0, bd=0,
                         bg=T.resolve(card_tone))
        self.bars, self.colour = bars, colour
        self.bind("<Configure>", lambda _e=None: self._draw())

    def _draw(self):
        self.delete("all")
        k = self.k
        width, height = max(self.winfo_width(), 60), int(self["height"])
        label_h, number_h = 14 * k, 13 * k
        usable = height - label_h - number_h
        top_value = max([value for _label, value in self.bars] + [1])
        slot = width / max(len(self.bars), 1)
        bar_w = min(slot * 0.55, 16 * k)
        muted, colour = T.resolve(T.MUTED), T.resolve(self.colour)
        base = height - label_h
        for index, (label, value) in enumerate(self.bars):
            x = slot * index + slot / 2
            self.create_text(x, height - label_h / 2, text=label, fill=muted, font=T.canvas_font(9, k=k))
            bar_h = max(2 * k, usable * value / top_value) if value else 2 * k     # a stub for 0
            self.create_rectangle(x - bar_w / 2, base - bar_h, x + bar_w / 2, base,
                                  fill=colour if value else T.resolve(T.BORDER), outline="")
            if value:
                self.create_text(x, base - bar_h - number_h / 2, text=str(value), fill=muted,
                                 font=T.canvas_font(9, "bold", k=k))


class LineChart(tk.Canvas):
    """
    Line chart for 'Your mood over time'.
    points : list of (label, value or None) - None leaves a gap in the line.
    height : the SMALLEST height. Packed with fill="both", expand=True the chart
             grows to fill its card, and is drawn again at the real size
             (winfo_height) every time the card changes size.
    The levels (1 to 5) are numbered down the left edge.
    """

    def __init__(self, parent, points, low=1, high=5, height=150, card_tone=T.SURFACE):
        self.k = T.scale(parent)                 # match CustomTkinter's display scaling
        super().__init__(parent, height=int(height * self.k), highlightthickness=0, bd=0,
                         bg=T.resolve(card_tone))
        self.points, self.low, self.high = points, low, high
        self.bind("<Configure>", lambda _e=None: self._draw())

    def _draw(self):
        self.delete("all")
        width = max(self.winfo_width(), 100)
        height = max(self.winfo_height(), int(self["height"]))     # the real size once it has grown
        left, right, top, bottom = (int(v * self.k) for v in (34, 18, 12, 26))
        usable_w, usable_h = width - left - right, height - top - bottom
        grid, muted = T.resolve(T.BORDER), T.resolve(T.MUTED)
        for level in range(self.low, self.high + 1):                  # horizontal guide lines + level number
            y = top + usable_h * (self.high - level) / (self.high - self.low)
            self.create_line(left, y, width - right, y, fill=grid)
            self.create_text(left - 14 * self.k, y, text=str(level), fill=muted, font=T.canvas_font(10, k=self.k))
        step = usable_w / max(len(self.points) - 1, 1)
        previous = None
        for index, (label, value) in enumerate(self.points):
            x = left + step * index
            self.create_text(x, height - 10 * self.k, text=label, fill=muted, font=T.canvas_font(11, k=self.k))
            if value is None:
                previous = None                                        # gap in the line
                continue
            y = top + usable_h * (self.high - value) / (self.high - self.low)
            if previous:
                self.create_line(previous[0], previous[1], x, y, fill=T.resolve(T.MOOD_LINE),
                                 width=max(2, int(3 * self.k)), capstyle="round")
            r = 5 * self.k
            self.create_oval(x - r, y - r, x + r, y + r, fill=T.resolve(T.MOOD_LINE), outline="")
            previous = (x, y)


# =========================================================================
# Pictures
# =========================================================================
class ImageCache:
    """
    Loads each profile picture from disk ONCE and reuses it ("image/asset
    caching" from the handover). Key = (path, size). Missing or broken files
    return None instead of crashing.
    """
    _cache = {}

    @classmethod
    def get(cls, path, size=(72, 72)):
        if not path or Image is None:
            return None
        key = (str(path), size)
        if key not in cls._cache:
            try:
                picture = Image.open(path)
                picture.load()
                cls._cache[key] = ctk.CTkImage(light_image=picture, dark_image=picture, size=size)
            except (OSError, ValueError):
                return None
        return cls._cache[key]

    @classmethod
    def forget(cls, path):
        for key in [k for k in cls._cache if k[0] == str(path)]:
            del cls._cache[key]
