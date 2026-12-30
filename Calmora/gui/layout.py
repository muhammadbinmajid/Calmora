import customtkinter as ctk

from calmora.gui import theme as T
from calmora.gui import widgets as W

CARD_RADIUS = 20
PAD = 24
HERO_PAD = 32
GAP = 24
BUTTON_HEIGHT = 46
BUTTON_RADIUS = 10


def label(parent, value, size, colour=T.TEXT, weight="normal", height=None, wraplength=0, serif=False):
    options = {"height": height} if height else {}
    return ctk.CTkLabel(parent, text=value, font=T.font(size, weight, serif=serif), text_color=colour,
                        anchor="w", justify="left", wraplength=wraplength, **options)


def card(parent, tone=T.SURFACE, height=None):
    frame = ctk.CTkFrame(parent, fg_color=tone, corner_radius=CARD_RADIUS, height=height or 200)
    if height:
        frame.pack_propagate(False)
    return frame


def card_row(parent, widths, height=None, tones=None, name="row", grow=False):
    tones = tones or [T.SURFACE] * len(widths)
    row = ctk.CTkFrame(parent, fg_color="transparent")
    k = T.scale(parent)
    if height is None:
        row.grid_rowconfigure(0, weight=1)
    elif grow:
        row.grid_rowconfigure(0, minsize=int(height * k))
    cards = []
    for index, (width, tone) in enumerate(zip(widths, tones)):
        if index:
            row.grid_columnconfigure(2 * index - 1, minsize=int(GAP * k), weight=0)
        row.grid_columnconfigure(2 * index, weight=width, uniform=name)
        if tone is None:
            box = ctk.CTkFrame(row, fg_color="transparent", corner_radius=0, width=10, height=height or 200)
        else:
            box = ctk.CTkFrame(row, fg_color=tone, corner_radius=CARD_RADIUS, width=10, height=height or 200)
        box.grid(row=0, column=2 * index, sticky="nsew")
        if height is None or not grow:
            box.pack_propagate(False)
        cards.append(box)
    return row, cards


def figma_button(parent, text, command, primary=True, align="left", tone=None, width=None, height=BUTTON_HEIGHT):
    options = {"width": width} if width else {}
    if align == "left":
        options.update(anchor="w", border_spacing=8)
    if primary:
        colours = dict(fg_color=T.PRIMARY, hover_color=T.PRIMARY_HOVER, text_color=T.ON_PRIMARY)
    else:
        colours = dict(fg_color=tone or T.GREEN, hover_color=T.BORDER, text_color=T.TEXT)
    return ctk.CTkButton(parent, text=text, command=command, height=height, corner_radius=BUTTON_RADIUS,
                         font=T.font(14, "bold"), **colours, **options)


def two_columns(parent, gap=12):
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.grid_columnconfigure(0, weight=1, uniform="half")
    frame.grid_columnconfigure(1, minsize=int(gap * T.scale(parent)), weight=0)
    frame.grid_columnconfigure(2, weight=1, uniform="half")
    return frame


def hero(parent, eyebrow, title, body=None, height=None):
    box = card(parent, T.GREEN, height)
    if eyebrow:
        label(box, eyebrow.upper(), 11, T.PRIMARY, "bold", 15).pack(fill="x", padx=HERO_PAD, pady=(HERO_PAD, 0))
    label(box, title, 28, T.TEXT, "bold", 36).pack(fill="x", padx=HERO_PAD, pady=(12 if eyebrow else HERO_PAD, 0))
    if body:
        text = label(box, body, 16, T.MUTED, height=22)
        text.pack(fill="x", padx=HERO_PAD, pady=(10, 0))
        W.auto_wrap(text, box, minus=2 * HERO_PAD)
    return box
