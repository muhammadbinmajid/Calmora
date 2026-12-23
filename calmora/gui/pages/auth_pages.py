"""
auth_pages.py - Landing, Login and Sign Up screens (full window, no sidebar)
===========================================================================

Figma: "Landing Page", "Login Page", "Sign Up Page".
These pages only COLLECT input and SHOW results. All the real work -
validation, uniqueness checks, hashing, lockout - happens in
core/services/auth_service.py, which raises ValidationError with a message
for each field. show_validation() puts each message under the right box.
"""

import tkinter as tk
from pathlib import Path

import customtkinter as ctk

from calmora import config
from calmora.core.permissions import ValidationError
from calmora.core.security import GENDERS
from calmora.gui import theme as T
from calmora.gui import widgets as W


# =============================================================================
# Landing page
# =============================================================================
class LandingPage(ctk.CTkFrame):
    """
    Welcome screen with the exact Figma "Landing Page" measurements
    (config.FIGMA_PIXELS makes 1 Figma px = 1 screen px):

        element           Figma y   size
        brand             35        20 px text
        headline          125       40 px serif
        subtitle          206       16 px
        feelings cards    283       564 x 212 each, 24 px apart, 28 px padding,
                                    11 px eyebrow, 26 px title, 15 px body
        symptoms card     519       1152 x 204, 20 px title, 14 px text, 76 px waves
        get-started bar   761       1152 x 83, 20 px text, 180 x 45 button
        side margins      64 px

    RESPONSIVE RULES (text and card sizes never change)
      1. Taller window than the design: no scrolling; the two card rows
         (weight=1) share the extra height.
      2. Shorter window: the vertical GAPS shrink first, in proportion, down to
         MIN_GAP_FACTOR of their Figma size (see adapt()).
      3. Narrower window: side margins go 64 -> 40 -> 24 px.
      4. Only if it still doesn't fit does the page scroll (ScrollFrame with
         fill_height=True) - cards are never squeezed and text is never cut.
      Text re-wraps to the real card width (W.auto_wrap).

    Extra (not in the Figma, on purpose): a small SOS link under the bar, so
    emergency help is reachable before anyone logs in.
    """

    # Figma vertical gaps (px):  (name,       space above)
    GAPS = {"brand": 35, "headline": 50, "subtitle": 16, "cards": 52, "symptoms": 24, "bar": 38}
    # Heights of everything that is NOT a gap (text lines, cards, bar, SOS link) - about 640 px.
    CONTENT_HEIGHT = 35 + 50 + 25 + 212 + 204 + 83 + 32
    MIN_GAP_FACTOR = 0.35            # gaps never shrink below 35 % of the Figma value

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=T.BG, corner_radius=0)
        self.app = app
        self.k = T.scale(self)                  # 1.0 with FIGMA_PIXELS; used for the tk.Canvas bar
        self.layout = None                      # last (gap factor, margin) applied
        page = W.ScrollFrame(self, fg_color=T.BG, fill_height=True)
        page.pack(fill="both", expand=True)
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(3, weight=1)
        page.grid_rowconfigure(4, weight=1)
        self.page = page

        self.brand = W.heading(page, config.APP_NAME, 20)
        self.brand.grid(row=0, column=0, sticky="w")
        self.headline = W.heading(page, "Understanding yourself is a good place to start.", 40, serif=True,
                                  wraplength=1120)
        self.headline.grid(row=1, column=0, sticky="w")
        self.subtitle = W.text(page, "A thoughtful space to check in, find support, and care for your mind.",
                               16, T.MUTED, wraplength=1000)
        self.subtitle.grid(row=2, column=0, sticky="w")

        # --- the two feelings cards (Figma: 212 px tall, 24 px gap) ----------------
        self.cards = ctk.CTkFrame(page, fg_color="transparent")
        self.cards.grid(row=3, column=0, sticky="nsew")
        self.cards.grid_columnconfigure((0, 1), weight=1, uniform="cols")
        self.cards.grid_rowconfigure(0, weight=1)
        for column, (tone, small, title, body) in enumerate((
                ("green", "Make space for all of you", "Negative feelings",
                 "You don't have to have everything figured out. Start by noticing how you feel."),
                ("peach", "Hold on to the good", "Positive feelings",
                 "Reflect on the little moments that bring comfort, connection, or joy."))):
            card = W.Card(self.cards, tone, height=212)
            card.pack_propagate(False)              # Figma height = the minimum height
            card.grid(row=0, column=column, sticky="nsew", padx=(0, 12) if column == 0 else (12, 0))
            W.eyebrow(card, small, T.TEXT, 11).pack(fill="x", padx=28, pady=(28, 0))
            W.heading(card, title, 26).pack(fill="x", padx=28, pady=(10, 0))
            body_label = W.text(card, body, 15, T.MUTED, wraplength=508)
            body_label.pack(fill="x", padx=28, pady=(10, 0))
            W.auto_wrap(body_label, card, 56)

        # --- symptoms card (Figma: 204 px tall, waves 76 px) ------------------------
        self.symptoms = W.Card(page, height=204)
        self.symptoms.pack_propagate(False)
        self.symptoms.grid(row=4, column=0, sticky="nsew")
        W.Wave(self.symptoms, 76, rounded=True).pack(side="bottom", fill="x")
        W.heading(self.symptoms, "Symptoms", 20).pack(fill="x", padx=24, pady=(22, 0))
        columns = ctk.CTkFrame(self.symptoms, fg_color="transparent")
        columns.pack(fill="x", padx=24, pady=(10, 0))
        columns.grid_columnconfigure((0, 1), weight=1, uniform="cols")
        for column, value in enumerate(("Understand your patterns\nExplore your mood and daily reflections.",
                                        "Find support that fits\nDiscover tools and professional care.")):
            label = W.text(columns, value, 14, T.MUTED)
            label.grid(row=0, column=column, sticky="w", padx=(0, 0) if column == 0 else (32, 0))
            # each column gets half the card, minus half the 48 px padding (and the 32 px gap)
            W.auto_wrap(label, self.symptoms, minus=24 + (32 if column else 0), fraction=0.5)

        # --- gradient "Get started" bar (Figma: 83 px tall) -------------------------
        self.bar = W.GradientBar(page, "To know more, take the first step.", "Login  →",
                                 lambda: app.show("login"), height=83)
        self.bar.grid(row=5, column=0, sticky="ew")
        self.sos = W.link_button(page, "Need urgent help? SOS", app.sos, T.DANGER)
        self.sos.grid(row=6, column=0, sticky="e")

        self.adapt(config.WINDOW_WIDTH, config.WINDOW_HEIGHT)      # start with the Figma layout
        self.bind("<Configure>", self._on_resize)

    # ------------------------------------------------------------- responsive
    def _on_resize(self, event=None):
        if event is None or not getattr(event, "width", None):
            return                                     # no size details: nothing to adapt to
        self.adapt(event.width / self.k, event.height / self.k)

    def measured_content_height(self):
        """
        Real height of everything except the gaps: the page's natural height
        minus the gaps currently applied. More accurate than CONTENT_HEIGHT,
        because fonts can render a few px differently on each computer.
        Falls back to CONTENT_HEIGHT before the page has been laid out.
        """
        if self.layout is None:
            return self.CONTENT_HEIGHT
        factor = self.layout[0]
        gaps_now = sum(int(v * factor) for v in self.GAPS.values())
        natural = self.page.winfo_reqheight() / self.k
        measured = natural - gaps_now
        return measured if measured > 300 else self.CONTENT_HEIGHT

    @classmethod
    def gap_factor(cls, height, content_height=None):
        """
        How much of each Figma gap fits: 1.0 = full gaps. Example: in a 754 px
        window, (754 - 640) / 215 = 0.53, so every gap becomes 53 % of its size.
        """
        content_height = content_height or cls.CONTENT_HEIGHT
        total_gaps = sum(cls.GAPS.values())
        factor = (height - content_height) / total_gaps
        return max(cls.MIN_GAP_FACTOR, min(1.0, factor))

    @staticmethod
    def margin_for(width):
        """Figma side margin is 64 px; narrower windows get 40 px, then 24 px."""
        if width >= 1180:
            return 64
        if width >= 940:
            return 40
        return 24

    def adapt(self, width, height):
        """Re-apply the gaps and margins for this window size (only when they change)."""
        factor = round(self.gap_factor(height, self.measured_content_height()), 2)
        m = self.margin_for(width)
        if (factor, m) == self.layout:
            return
        self.layout = (factor, m)
        gap = {name: int(value * factor) for name, value in self.GAPS.items()}
        k = self.k
        self.brand.grid(padx=m, pady=(gap["brand"], 0))
        self.headline.grid(padx=m, pady=(gap["headline"], 0))
        self.subtitle.grid(padx=m, pady=(gap["subtitle"], gap["cards"]))
        self.cards.grid(padx=m)
        self.symptoms.grid(padx=m, pady=(gap["symptoms"], 0))
        # tk.Canvas padding is not scaled by CustomTkinter, hence * k.
        self.bar.grid(padx=int(m * k), pady=(int(gap["bar"] * k), 0))
        self.sos.grid(padx=max(m - 6, 0), pady=(6, max(int(12 * factor), 6)))
        wrap = max(300, int(width - 2 * m))
        self.headline.configure(wraplength=wrap)
        self.subtitle.configure(wraplength=wrap)


# =============================================================================
# Shared left panel for Login and Sign Up
# =============================================================================
IMAGE_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "images"

# Left-panel pictures exported from Figma (in calmora/assets/images).
# Change the file names here if you rename the pictures.
LOGIN_IMAGE = "Login_page.png"
SIGNUP_IMAGE = "Signup_page.png"


class BrandPanel(tk.Canvas):
    """
    The left "Welcome message" panel of the Login / Sign Up screens, drawn on a
    tk.Canvas because CustomTkinter labels can't sit transparently on a picture.

    Figma "Welcome message" frame (Login Page): 444 x 768, 36 px padding.
        brand "Calmora"          y=36    22 px Inter SemiBold, white
        eyebrow                  y=87    11 px Inter Bold, pale green
        headline (2 lines)       y=134   28 px Fraunces SemiBold, 30 px line height
        body text                y=226   14 px Inter, 372 px wide
        "Go gently." card        y=294   372 x 174, radius 20, 24 px padding,
                                          solid fill #2A5347
            title                y=318   24 px Inter SemiBold, #E1EDBD
            text                 y=368   15 px Inter, 324 px wide

    BACKGROUND: the picture exported from Figma (photo + gradient), saved as
    calmora/assets/images/<image_name>. It is scaled to COVER the panel (like
    CSS background-size: cover). If the file is missing, a green gradient is
    drawn instead. Export it WITHOUT the text layers, or the text appears twice.
    """

    WIDTH = 444
    RADIUS = 24
    PAD = 36

    def __init__(self, parent, headline, image_name=LOGIN_IMAGE):
        self.k = T.scale(parent)
        super().__init__(parent, width=int(self.WIDTH * self.k), highlightthickness=0, bd=0,
                         bg=T.resolve(T.BG))
        self.headline = headline
        self.image_path = IMAGE_DIR / image_name
        if not self.image_path.exists():
            self.image_path = IMAGE_DIR / LOGIN_IMAGE           # missing picture -> use the Login one
        self._photo = None                     # keep a reference or Tk throws the image away
        self._pending = None
        self.bind("<Configure>", self._schedule)

    def _schedule(self, _event=None):
        """Redraw shortly after resizing stops (drawing the picture on every pixel of a drag is slow)."""
        if self._pending:
            self.after_cancel(self._pending)
        self._pending = self.after(40, self._draw)

    # ------------------------------------------------------------------ drawing
    def _background(self, width, height):
        """Picture (cover-fit) or gradient, plus the translucent card, with rounded corners."""
        from PIL import Image, ImageDraw
        k = self.k
        try:
            picture = Image.open(self.image_path).convert("RGB")
            scale = max(width / picture.width, height / picture.height)     # cover: fill, then crop
            picture = picture.resize((max(1, round(picture.width * scale)), max(1, round(picture.height * scale))),
                                     Image.LANCZOS)
            left = (picture.width - width) // 2
            image = picture.crop((left, 0, left + width, height)).convert("RGBA")   # keep the top
        except (OSError, ValueError):
            image = Image.new("RGBA", (width, height))
            top, bottom = T.resolve(T.SIDEBAR), T.resolve(T.PRIMARY)
            pen = ImageDraw.Draw(image)
            for y in range(height):
                t = y / max(height - 1, 1)
                rgb = tuple(round(int(top[i:i + 2], 16) * (1 - t) + int(bottom[i:i + 2], 16) * t) for i in (1, 3, 5))
                pen.line((0, y, width, y), fill=rgb)
        # "Go gently." card (Figma "Gentle reminder"): solid #2A5347 at 100 %, corner radius 20
        overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
        ImageDraw.Draw(overlay).rounded_rectangle(
            (self.PAD * k, 294 * k, (self.PAD + 372) * k, (294 + 174) * k), radius=20 * k,
            fill=(0x2A, 0x53, 0x47, 255))
        image = Image.alpha_composite(image, overlay)
        # rounded panel corners: paint outside the corners in the page colour
        mask = Image.new("L", image.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius=self.RADIUS * k, fill=255)
        page = Image.new("RGBA", image.size, T.resolve(T.BG))
        page.paste(image, (0, 0), mask)
        return page

    def _draw(self):
        self._pending = None
        width, height = self.winfo_width(), self.winfo_height()
        if width < 50 or height < 50:
            return
        self.delete("all")
        k = self.k
        try:
            from PIL import ImageTk
            self._photo = ImageTk.PhotoImage(self._background(width, height))
            self.create_image(0, 0, image=self._photo, anchor="nw")
        except Exception:                   # no Pillow: plain rounded rectangle instead
            self.create_rectangle(0, 0, width, height, fill=T.resolve(T.SIDEBAR), outline="")
        white, pale, soft = "#FFFFFF", "#C9E3D9", "#E1EDBD"       # soft = "Go gently." (Figma E1EDBD)
        x = self.PAD * k
        self.create_text(x, 36 * k, text=config.APP_NAME, anchor="nw", fill=white,
                         font=T.canvas_font(22, "bold", k=k))
        self.create_text(x, 87 * k, text="YOUR SPACE TO FEEL BETTER", anchor="nw", fill=pale,
                         font=T.canvas_font(11, "bold", k=k))
        for line_number, line in enumerate(self.headline.split("\n")):      # 30 px line height
            self.create_text(x, (134 + 30 * line_number) * k, text=line, anchor="nw", fill=white,
                             font=T.canvas_font(28, "bold", serif=True, k=k))
        self.create_text(x, 226 * k, width=372 * k, anchor="nw", fill=white, font=T.canvas_font(14, k=k),
                         text="Check in with yourself. Build small habits. Find support at your own pace.")
        self.create_text(x + 24 * k, 318 * k, text="Go gently.", anchor="nw", fill=soft,
                         font=T.canvas_font(24, "bold", k=k))
        self.create_text(x + 24 * k, 368 * k, width=324 * k, anchor="nw", fill=white, font=T.canvas_font(15, k=k),
                         text="You don't need to do it all today. Start wherever you are.")


def brand_panel(parent, headline, image_name=LOGIN_IMAGE):
    """Kept so the Sign Up page code stays the same."""
    return BrandPanel(parent, headline, image_name)


# =============================================================================
# Login
# =============================================================================
class LoginPage(ctk.CTkFrame):
    """
    Figma "Login Page" (1280 x 832):
        left panel   x=32,  y=32, 444 x 768 (BrandPanel)
        form card    x=516, y=32, 732 x 768, white, 40 px padding  (40 px gap after the panel)
        inside the form, every element is 24 px below the previous one:
            "Welcome Back"            32 px Fraunces SemiBold
            "Don't have an account? Sign up"   14 px
            Email field group         13 px label, 8 px gap, 44 px box
            Password field group      (eye icon inside the box)
            "Your space is here..."   14 px muted
            LOGIN ->                  45 px button, 14 px text
            "Small steps count..."    14 px muted
        (extra, not in Figma: "<- Back" at the top of the card, the SOS link under the form)
    """

    GAP = 24

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=T.BG, corner_radius=0)
        self.app = app
        brand_panel(self, "Welcome back\nto your space.", image_name=LOGIN_IMAGE).pack(
            side="left", fill="y", padx=(32, 0), pady=32)

        card = W.Card(self)
        card.pack(side="left", fill="both", expand=True, padx=(40, 32), pady=32)
        # "<- Back" at the TOP of the card, like the other sub-pages.
        # 12 + 24 (link) + 4 = 40 px, so "Welcome Back" stays 40 px from the top as in Figma.
        W.link_button(card, "←  Back", lambda: app.show("landing"), T.PRIMARY, 12).pack(
            anchor="w", padx=38, pady=(12, 0))
        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=40, pady=(4, 0))
        g = self.GAP

        W.heading(form, "Welcome Back", 32, serif=True).pack(fill="x")
        switch = ctk.CTkFrame(form, fg_color="transparent")
        switch.pack(fill="x", pady=(g, 0))
        W.text(switch, "Don't have an account?", 14, T.MUTED).pack(side="left")
        W.link_button(switch, "Sign up", lambda: app.show("signup"), size=14).pack(side="left", padx=6)

        self.email = W.Field(form, "Email Address", "Enter your email address")
        self.email.pack(fill="x", pady=(g, 0))
        self.password = W.PasswordField(form, "Password", "Enter your password")
        self.password.pack(fill="x", pady=(g, 0))
        self.password.entry.bind("<Return>", lambda _e=None: self.submit())
        self.email.entry.bind("<Return>", lambda _e=None: self.password.entry.focus())

        W.text(form, "Your space is here whenever you need it.", 14, T.MUTED).pack(fill="x", pady=(g, 0))
        ctk.CTkButton(form, text="LOGIN  →", command=self.submit, height=52, corner_radius=T.FIELD_RADIUS,
                      fg_color=T.PRIMARY, hover_color=T.PRIMARY_HOVER, text_color=T.ON_PRIMARY,
                      font=T.font(14, "bold")).pack(fill="x", pady=(g, 0))
        W.text(form, "Small steps count. Including this one.", 14, T.MUTED).pack(fill="x", pady=(g, 0))

        bottom = ctk.CTkFrame(form, fg_color="transparent")
        bottom.pack(fill="x", pady=(g, 0))
        W.link_button(bottom, "Need urgent help? SOS", app.sos, T.DANGER, 13).pack(side="right")
        self.after(150, self.email.entry.focus)

    def submit(self):
        try:
            session = self.app.services.auth.login(self.email.get(), self.password.get())
        except ValidationError as problem:
            W.show_validation(problem, {"email": self.email, "password": self.password}, self)
            return
        self.app.login(session)


# =============================================================================
# Sign up
# =============================================================================
class SignupPage(ctk.CTkFrame):

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=T.BG, corner_radius=0)
        self.app = app
        brand_panel(self, "A small step.\nA fresh beginning.", image_name=SIGNUP_IMAGE).pack(
            side="left", fill="y", padx=(32, 16), pady=32)

        card = W.Card(self)
        card.pack(side="left", fill="both", expand=True, padx=(16, 32), pady=32)
        # "<- Back" at the TOP of the card - outside the scrolling form, so it never scrolls away.
        W.link_button(card, "←  Back", lambda: app.show("landing"), T.PRIMARY, 12).pack(
            anchor="w", padx=38, pady=(10, 0))
        form = W.ScrollFrame(card)
        form.pack(fill="both", expand=True, padx=30, pady=(0, 24))

        W.heading(form, "Create Your Account", 32, serif=True).pack(fill="x", padx=10)
        W.text(form, "Create your account to get started", 14, T.MUTED).pack(fill="x", padx=10, pady=(8, 14))

        grid = ctk.CTkFrame(form, fg_color="transparent")
        grid.pack(fill="x", padx=10)
        grid.grid_columnconfigure((0, 1), weight=1, uniform="cols")

        self.fields = {
            "username": W.Field(grid, "Username", "Enter username"),
            "first_name": W.Field(grid, "First Name", "Enter first name"),
            "last_name": W.Field(grid, "Last Name", "Enter last name"),
            "email": W.Field(grid, "Email address", "example@gmail.com"),
            "phone": W.PhoneField(grid, "Phone Number"),
            "date_of_birth": W.DateField(grid, "Date of Birth"),
            "gender": W.OptionField(grid, "Gender", ["Select gender", *GENDERS]),
            "password": W.PasswordField(grid, "Enter Password", "Minimum 8 characters"),
            "confirm_password": W.PasswordField(grid, "Confirm Password", "Confirm password"),
        }
        layout = [("username", 0, 0, 2), ("first_name", 1, 0, 1), ("last_name", 1, 1, 1),
                  ("email", 2, 0, 1), ("phone", 2, 1, 1), ("date_of_birth", 3, 0, 1), ("gender", 3, 1, 1),
                  ("password", 4, 0, 1), ("confirm_password", 4, 1, 1)]
        for name, row, column, span in layout:
            self.fields[name].grid(row=row, column=column, columnspan=span, sticky="ew",
                                   padx=(0 if column == 0 else 8, 8 if span == 1 and column == 0 else 0), pady=6)

        W.text(form, "Passwords need 8+ characters with upper and lower case letters, a number and a symbol.",
               12, T.MUTED, wraplength=560).pack(fill="x", padx=10, pady=(4, 0))

        # "Already have an account? Log in" - centred, just above the SIGN UP button.
        # (No fill="x", so pack centres the row horizontally.)
        switch = ctk.CTkFrame(form, fg_color="transparent")
        switch.pack(pady=(16, 8))
        W.text(switch, "Already have an account?", 14, T.MUTED).pack(side="left")
        W.link_button(switch, "Log in", lambda: app.show("login"), size=14).pack(side="left", padx=4)

        ctk.CTkButton(form, text="SIGN UP  →", command=self.submit, height=52, corner_radius=T.FIELD_RADIUS,
                      fg_color=T.PRIMARY, hover_color=T.PRIMARY_HOVER, text_color=T.ON_PRIMARY,
                      font=T.font(14, "bold")).pack(fill="x", padx=10, pady=(0, 10))

    def submit(self):
        data = {name: field.get() for name, field in self.fields.items()}
        data["phone_code"] = self.fields["phone"].code
        try:
            self.app.services.auth.register(data)
        except ValidationError as problem:
            W.show_validation(problem, self.fields, self)
            return
        W.info("Welcome to Calmora", "Your account has been created. Please log in.", self)
        self.app.show("login")
