"""
layout.py - shared Figma building blocks for the pages
======================================================

Every page in the Figma uses the same few patterns, so they live here once:

    label(...)         plain Inter text with an exact Figma line height
    card(...)          one rounded card (fixed height or as tall as its content)
    hero(...)          the big pale-green card at the top of most pages
    card_row(...)      cards side by side with exact 24 px gaps, widths as proportions
    figma_button(...)  the 46 px buttons (dark green or pale green, text left or centred)
    two_columns(...)   a 2-column row with a 12 px gap (Figma "Aligned row")

FIGMA NUMBERS USED EVERYWHERE (px in the 1280 x 832 frame)
    page body starts at y=148, 40 px from the sidebar, 968 px wide, ends at y=792
    cards: radius 20, padding 24 (hero cards 32), gap 24
    buttons: 46 tall, radius 10, 14 px bold text; Figma puts the text on the LEFT
    (12 px in) for "Start New", "Find a doctor ->", "Continue ->", "Send message"...

HOW THE WIDTHS WORK
    card_row() turns the Figma widths into grid WEIGHTS (e.g. 616 : 328), and puts
    an empty column exactly GAP px wide between cards. So the cards have the
    Figma proportions at any window width and the gaps never change.
    Note: grid "minsize" is NOT scaled by CustomTkinter, so it is multiplied by
    T.scale() here; pack/grid padding of CTk widgets IS scaled automatically.
"""

import customtkinter as ctk

from calmora.gui import theme as T
from calmora.gui import widgets as W

CARD_RADIUS = 20
PAD = 24                 # padding inside a normal card
HERO_PAD = 32            # padding inside the big green "hero" cards
GAP = 24                 # space between cards
BUTTON_HEIGHT = 46
BUTTON_RADIUS = 10


def label(parent, value, size, colour=T.TEXT, weight="normal", height=None, wraplength=0, serif=False):
    """
    Left-aligned text. height = the Figma text-box height so spacing matches the
    design (CustomTkinter otherwise makes every label at least 28 px tall).
    The height is a minimum: a label never cuts its text off.
    """
    options = {"height": height} if height else {}
    return ctk.CTkLabel(parent, text=value, font=T.font(size, weight, serif=serif), text_color=colour,
                        anchor="w", justify="left", wraplength=wraplength, **options)


def card(parent, tone=T.SURFACE, height=None):
    """
    One rounded card.
        height=None -> as tall as its content
        height=N    -> exactly N px tall (content that doesn't fit is hidden)
    """
    frame = ctk.CTkFrame(parent, fg_color=tone, corner_radius=CARD_RADIUS, height=height or 200)
    if height:
        frame.pack_propagate(False)
    return frame


def card_row(parent, widths, height=None, tones=None, name="row", grow=False):
    """
    Cards side by side like a Figma row.
        widths : the Figma widths, used as proportions
        height : None -> the row fills the space it is packed into (use with fill="both", expand=True)
                 N    -> cards exactly N px tall, or at least N px with grow=True
        tones  : card colours; None in the list = a transparent holder (e.g. for two stacked cards)
    Returns (row_frame, [card, ...]).
    """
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
        if tone is None:                                   # invisible holder
            box = ctk.CTkFrame(row, fg_color="transparent", corner_radius=0, width=10, height=height or 200)
        else:
            # width=10 = a tiny "wish" width, so only the weights decide the real width
            box = ctk.CTkFrame(row, fg_color=tone, corner_radius=CARD_RADIUS, width=10, height=height or 200)
        box.grid(row=0, column=2 * index, sticky="nsew")
        if height is None or not grow:
            box.pack_propagate(False)                      # size comes from the row, not the content
        cards.append(box)
    return row, cards


def figma_button(parent, text, command, primary=True, align="left", tone=None, width=None, height=BUTTON_HEIGHT):
    """
    The Figma 46 px button.
        primary=True  -> dark green, white text      ("Start New", "Continue ->")
        primary=False -> pale fill (tone, default green), dark text   ("+ New chat")
        align="left"  -> text 12 px in from the left, as in most Figma buttons
    """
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
    """A frame with two equal columns and a fixed gap (Figma 'Aligned row': 260 + 12 + 260)."""
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.grid_columnconfigure(0, weight=1, uniform="half")
    frame.grid_columnconfigure(1, minsize=int(gap * T.scale(parent)), weight=0)
    frame.grid_columnconfigure(2, weight=1, uniform="half")
    return frame


def hero(parent, eyebrow, title, body=None, height=None):
    """
    The big pale-green card at the top of most pages (Survey, Booking, Resources...):
        eyebrow 11 px bold green, title 28 px semibold, body 16 px muted, 32 px padding.
    Returns the card so a page can add a button underneath.
    """
    box = card(parent, T.GREEN, height)
    if eyebrow:
        label(box, eyebrow.upper(), 11, T.PRIMARY, "bold", 15).pack(fill="x", padx=HERO_PAD, pady=(HERO_PAD, 0))
    label(box, title, 28, T.TEXT, "bold", 36).pack(fill="x", padx=HERO_PAD, pady=(12 if eyebrow else HERO_PAD, 0))
    if body:
        text = label(box, body, 16, T.MUTED, height=22)
        text.pack(fill="x", padx=HERO_PAD, pady=(10, 0))
        W.auto_wrap(text, box, minus=2 * HERO_PAD)        # re-wrap to the card's real width
    return box
