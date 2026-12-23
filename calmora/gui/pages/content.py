"""
content.py - News/Blogs, Article, and Resources pages
=====================================================

NewsPage      "A little perspective": sort drop-down (merge sort) + search box
ArticlePage   "A moment to read": full article and "Back to News / Blogs"
ResourcesPage "Your well-being toolkit": one column per top-level tree node,
              a button per leaf link; searching uses recursive depth-first search
"""

import tkinter as tk
from pathlib import Path

import customtkinter as ctk

from calmora import config
from calmora.core.security import to_display_date
from calmora.core.services.content_service import SORT_OPTIONS
from calmora.gui import theme as T
from calmora.gui import layout as L
from calmora.gui import widgets as W
from calmora.gui.app import BasePage

CARD_TONES = ["green", "peach", "lilac", "sand"]

# ---- News card pictures --------------------------------------------------------
# The Figma photos, saved in calmora/assets/images/. Card 1 gets photo 1, card 2
# photo 2 ... and then round again. To change a picture, replace the file (keep
# the name) or edit this list.
#   (file name, focus) - focus = how far down the photo the strip is centred
#   (0 = top, 0.5 = middle, 1 = bottom), so the cup / horizon stays in view.
IMAGE_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "images"
NEWS_PHOTOS = [
    ("news_1_forest.jpg", 0.55),
    ("news_2_tea.jpg", 0.60),
    ("news_3_sunset.jpg", 0.55),
    ("news_4_hills.jpg", 0.50),
]
_PHOTO_CACHE = {}          # file name -> opened Pillow image (each file is read only once)


def load_upload(path):
    """
    Open an article picture the admin uploaded (data/article_images/). Cached by
    path AND modified time, so a replaced picture is read again. None if missing.
    """
    try:
        key = (str(path), path.stat().st_mtime)
    except OSError:
        return None
    if key not in _PHOTO_CACHE:
        try:
            from PIL import Image
            with Image.open(path) as picture:
                _PHOTO_CACHE[key] = picture.convert("RGB")
        except (ImportError, OSError):
            _PHOTO_CACHE[key] = None
    return _PHOTO_CACHE[key]


def load_photo(name):
    """Open a News photo once and keep it. Returns None if the file (or Pillow) is missing."""
    if name not in _PHOTO_CACHE:
        try:
            from PIL import Image
            with Image.open(IMAGE_DIR / name) as picture:
                _PHOTO_CACHE[name] = picture.convert("RGB")
        except (ImportError, OSError):
            _PHOTO_CACHE[name] = None
    return _PHOTO_CACHE[name]


def cover_crop(picture, width, height, focus=0.5):
    """
    Cut the part of `picture` that fills width x height without stretching
    ("cover" fit), centred horizontally and at `focus` vertically, then resize it.
    """
    from PIL import Image
    target = width / height
    if picture.width / picture.height > target:          # photo is wider -> trim the sides
        crop_w, crop_h = round(picture.height * target), picture.height
    else:                                                # photo is taller -> trim top/bottom
        crop_w, crop_h = picture.width, round(picture.width / target)
    left = (picture.width - crop_w) // 2
    top = round(focus * picture.height - crop_h / 2)
    top = max(0, min(picture.height - crop_h, top))      # keep the box inside the photo
    return picture.crop((left, top, left + crop_w, top + crop_h)).resize((width, height), Image.LANCZOS)


# Fallback drawings when a photo file is missing (light mode; dark mode dims them).
# Each: sky top, sky bottom, then three hill layers back -> front.
BANNER_STYLES = [
    ("#CFE3C9", "#EEF5E4", "#9CC39A", "#5E9A6B", "#2F6B4E"),      # forest
    ("#F3E3D3", "#FBF3EA", "#E2C3A5", "#C49A78", "#8C6A52"),      # tea / warm
    ("#F6C9A8", "#FBE7D6", "#E7A98C", "#B9877A", "#6E5A63"),      # sunset
]


class Banner(tk.Canvas):
    """
    The picture strip at the top of a News card (Figma: 288 x 62, radius 8).
    Shows the article's own uploaded picture if it has one (image_name), else
    the Figma photo for this card (NEWS_PHOTOS), cropped to fit with rounded corners. If the photo file is missing it draws a soft landscape
    instead, so the page never breaks. Redrawn at the real width whenever the
    card is resized.
    """

    HEIGHT = 62
    RADIUS = 8

    def __init__(self, parent, index, height=HEIGHT, radius=RADIUS, behind=T.SURFACE, image_name=""):
        """index picks the standard photo; image_name = the article's uploaded picture (if any);
        height / radius in Figma px (the Article page uses 236 / 20);
        behind = the colour around the rounded corners."""
        self.upload = config.article_image_path(image_name)
        self.k = T.scale(parent)
        self.radius, self.behind = radius, behind
        super().__init__(parent, height=int(height * self.k), highlightthickness=0, bd=0,
                         bg=T.resolve(behind))
        self.photo_name, self.focus = NEWS_PHOTOS[index % len(NEWS_PHOTOS)]
        self.style = BANNER_STYLES[index % len(BANNER_STYLES)]
        self.picture = None                    # keep a reference or Tk drops the image
        self.bind("<Configure>", lambda _e=None: self._draw())

    def _draw(self):
        width, height = self.winfo_width(), self.winfo_height()
        if width < 20 or height < 10:
            return
        self.delete("all")
        try:
            from PIL import Image, ImageDraw, ImageTk
        except ImportError:                    # no Pillow: plain pale strip
            self.create_rectangle(0, 0, width, height, fill=self.style[1], outline="")
            return
        photo = (load_upload(self.upload) if self.upload else None) or load_photo(self.photo_name)
        image = cover_crop(photo, width, height, self.focus) if photo else self._drawing(width, height)
        if ctk.get_appearance_mode() == "Dark":                     # soften for dark mode
            image = Image.blend(image, Image.new("RGB", image.size, T.resolve(T.SURFACE)), 0.25)
        mask = Image.new("L", image.size, 0)                        # rounded corners
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1),
                                               radius=int(self.radius * self.k), fill=255)
        card = Image.new("RGB", image.size, T.resolve(self.behind))
        card.paste(image, (0, 0), mask)
        self.picture = ImageTk.PhotoImage(card)
        self.create_image(0, 0, image=self.picture, anchor="nw")

    def set_image(self, image_name):
        """Show another uploaded picture ('' = back to the standard photo) - the Content page preview."""
        self.upload = config.article_image_path(image_name)
        self.after(1, self._draw)              # redraw on the next tick (the window is idle then)

    def _drawing(self, width, height):
        """Fallback art: sky gradient + three layers of hills in this card's colours."""
        from PIL import Image, ImageDraw
        sky_top, sky_bottom, *hills = self.style
        image = Image.new("RGB", (width, height))
        draw = ImageDraw.Draw(image)
        top, bottom = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (sky_top, sky_bottom))
        for y in range(height):                                     # vertical sky gradient
            t = y / max(1, height - 1)
            draw.line([(0, y), (width, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
        for layer, colour in enumerate(hills):                      # hills: back (light) to front (dark)
            base = height * (0.55 + 0.15 * layer)
            points = [(0, height)]
            for step in range(0, 11):
                wobble = ((step * (layer + 3)) % 5 - 2) * height * 0.06
                points.append((width * step / 10, base + wobble))
            points.append((width, height))
            draw.polygon(points, fill=colour)
        return image


class NewsPage(BasePage):
    """
    Figma "A little perspective":
        hero   y=148  968 x 104  green: 24 px title, 14 px line
        cards  3 columns, 312 x 158, 16 px apart: photo strip (62 tall), 15 px title,
               "CATEGORY · Read more ->" in 10 px
    Not in the Figma, kept for the NEA: the search box and the "Sort by" drop-down
    (articles are ordered with the recursive merge sort in content_service.py).
    """
    nav_key = "news"
    COLUMNS = 3
    CARD_GAP = 16

    def page_title(self):
        return "A little perspective"

    def build(self, sort="Newest first", search=""):
        hero = L.card(self.body, T.GREEN, 104)
        hero.pack(fill="x")
        L.label(hero, "Keep up with the latest Health updates", 24, T.TEXT, "bold", 31).pack(
            fill="x", padx=L.PAD, pady=(26, 0))
        L.label(hero, "A little reading. A fresh perspective.", 14, T.MUTED, height=19).pack(
            fill="x", padx=L.PAD, pady=(10, 0))

        tools = ctk.CTkFrame(self.body, fg_color="transparent")
        tools.pack(fill="x", pady=(self.CARD_GAP, 0))
        self.search = ctk.CTkEntry(tools, placeholder_text="Search articles...", width=300, height=40,
                                   corner_radius=12, fg_color=T.SURFACE, border_width=0, text_color=T.TEXT,
                                   font=T.font(14))
        self.search.pack(side="left")
        if search:
            self.search.insert(0, search)
        self.search.bind("<KeyRelease>", lambda _e=None: self.draw())
        self.sort = W.Select(tools, list(SORT_OPTIONS), sort, command=lambda _v: self.draw(), width=180, height=40,
                             fg_color=T.SURFACE, hover_color=T.GREEN, font_size=14)
        self.sort.pack(side="right")
        L.label(tools, "Sort by", 13, T.MUTED).pack(side="right", padx=10)

        self.cards = ctk.CTkFrame(self.body, fg_color="transparent")
        self.cards.pack(fill="both", expand=True, pady=(self.CARD_GAP, 0))
        k = T.scale(self.body)
        for column in range(self.COLUMNS):
            if column:
                self.cards.grid_columnconfigure(2 * column - 1, minsize=int(self.CARD_GAP * k), weight=0)
            self.cards.grid_columnconfigure(2 * column, weight=1, uniform="news")
        self.draw()

    def draw(self):
        W.clear(self.cards)
        articles = self.s.content.list_articles(self.session, self.sort.get(), self.search.get())
        if not articles:
            L.label(self.cards, "No articles match your search.", 14, T.MUTED).grid(row=0, column=0, sticky="w")
            return
        for index, article in enumerate(articles):
            row, column = divmod(index, self.COLUMNS)
            # No fixed height: about 158 px (the Figma size) with a one-line title,
            # taller if the title wraps on a narrow window. Cards in a row match heights (sticky="nsew").
            card = ctk.CTkFrame(self.cards, fg_color=T.SURFACE, corner_radius=16, width=10)
            card.grid(row=row, column=2 * column, sticky="nsew", pady=(0 if row == 0 else self.CARD_GAP, 0))
            # photo chosen by the ARTICLE (not its place in the list), so the Article page shows the same one
            Banner(card, article["id"] - 1, image_name=article.get("image")).pack(fill="x", padx=12, pady=(12, 0))
            title = L.label(card, article["title"], 15, T.TEXT, "bold", 20)
            title.pack(fill="x", padx=12, pady=(10, 0))
            W.auto_wrap(title, card, minus=24)
            meta = ctk.CTkFrame(card, fg_color="transparent")
            meta.pack(fill="x", padx=12, pady=(6, 16))
            L.label(meta, f"{article['category'].upper()}   ·", 10, T.PRIMARY, "bold").pack(side="left")
            W.link_button(meta, "Read more  →", lambda a=article["id"]: self.open(a), size=10).pack(side="left", padx=4)
            W.make_clickable(title, lambda a=article["id"]: self.open(a))

    def open(self, article_id):
        self.app.show("article", article_id=article_id, back_sort=self.sort.get())


class ArticlePage(BasePage):
    nav_key = "news"

    def page_title(self):
        return "A moment to read"

    def back_link(self):
        # return to News with the same sort order the reader had chosen
        sort = self.route_kwargs.get("back_sort", "Newest first")
        return "Back to News / Blogs", lambda: self.app.show("news", sort=sort)

    def build(self, article_id, back_sort="Newest first"):
        """
        Figma "A moment to read":
            photo   y=148  968 x 236, radius 20 (the same photo as on the article's News card)
            card    y=408  968 wide, white: eyebrow 10 px, 28 px title, "Article" + date,
                    16 px paragraphs, waves along the bottom
        "Back to News / Blogs" is at the top (back_link), so it is never off-screen.
        """
        article = self.s.content.get_article(self.session, article_id)
        Banner(self.body, article["id"] - 1, height=236, radius=L.CARD_RADIUS, behind=T.BG,
               image_name=article.get("image")).pack(fill="x")
        card = L.card(self.body)
        card.pack(fill="x", pady=(L.GAP, 0))
        W.Wave(card, 56, rounded=True, radius=L.CARD_RADIUS).pack(side="bottom", fill="x")
        L.label(card, f"{article['category'].upper()}  /  A MOMENT TO REFLECT", 10, T.PRIMARY, "bold", 14).pack(
            fill="x", padx=28, pady=(30, 0))
        title = L.label(card, article["title"], 28, T.TEXT, "bold")
        title.pack(fill="x", padx=28, pady=(12, 0))
        W.auto_wrap(title, card, minus=56)
        L.label(card, f"Article  ·  {to_display_date(article['published_on'])}  ·  {article['read_minutes']} min read",
                12, T.MUTED, "bold", 16).pack(fill="x", padx=28, pady=(10, 4))
        for paragraph in article["body"].split("\n\n"):
            text = L.label(card, paragraph, 16, T.MUTED)
            text.pack(fill="x", padx=28, pady=(8, 0))
            W.auto_wrap(text, card, minus=56)
        ctk.CTkFrame(card, fg_color="transparent", height=12).pack()   # space above the waves


class ResourcesPage(BasePage):
    """
    Figma "Your well-being toolkit":
        hero     y=148  968 x 168  green: eyebrow, 28 px title, 16 px line
                 (+ the search box on the right - not in the Figma, kept for the recursive DFS search)
        columns  3 x 312 wide, 16 px apart, from y=340 to the bottom: 22 px title,
                 link tiles 59 tall, 12 px apart, radius 8, 13 px bold text + ↗
    """
    nav_key = "resources"
    TONES = ["peach", "lilac", "green"]
    COLUMN_GAP = 16
    PER_ROW = 3

    def page_title(self):
        return "Your well-being toolkit"

    def build(self):
        hero = L.hero(self.body, "A tool for the moment you're in", "Build your own little toolkit.",
                      "Explore practical ideas, calming guides, and resources for your day.", height=168)
        hero.pack(fill="x")
        side = ctk.CTkFrame(hero, fg_color="transparent")
        side.place(relx=1, rely=0.5, x=-L.HERO_PAD, anchor="e")
        self.search = ctk.CTkEntry(side, placeholder_text="Search resources...", height=44, width=280,
                                   corner_radius=12, fg_color=T.SURFACE, border_width=0, text_color=T.TEXT,
                                   font=T.font(14))
        self.search.pack()
        self.search.bind("<KeyRelease>", lambda _e=None: self.draw())
        L.label(side, "Links open in your web browser.", 12, T.MUTED).pack(anchor="e", pady=(6, 0))

        self.tree = self.s.content.resource_tree(self.session)
        self.area = ctk.CTkFrame(self.body, fg_color="transparent")
        self.area.pack(fill="both", expand=True, pady=(L.GAP, 0))
        self.draw()

    def leaf_button(self, parent, node, tone):
        return ctk.CTkButton(parent, text=f"{node.name}   ↗", anchor="w", height=59, corner_radius=8,
                             border_spacing=8, fg_color=T.TONES[tone], hover_color=T.BORDER, text_color=T.TEXT,
                             font=T.font(13, "bold"), command=lambda: self.app.open_url(node.url))

    def draw(self):
        W.clear(self.area)
        term = self.search.get().strip()
        if term:                                                  # recursive DFS search
            results = [(path, node) for path, node in self.tree.depth_first_search(term) if node.url]
            card = L.card(self.area)
            card.pack(fill="x")
            L.label(card, f"{len(results)} result(s) for '{term}'", 22, T.TEXT, "bold", 29).pack(
                fill="x", padx=L.PAD, pady=(28, 12))
            for path, node in results:
                L.label(card, "  ›  ".join(path[1:-1]), 12, T.MUTED).pack(fill="x", padx=L.PAD)
                self.leaf_button(card, node, "green").pack(fill="x", padx=L.PAD, pady=(2, 12))
            ctk.CTkFrame(card, fg_color="transparent", height=12).pack()
            return
        k = T.scale(self.area)
        categories = self.tree.children
        if not categories:
            L.label(self.area, "No resources yet.", 14, T.MUTED).grid(row=0, column=0, sticky="w")
            return
        # One column per category node, three to a row (admins can add more categories
        # on the Content page, so a 4th one starts a new row instead of squeezing).
        for column in range(min(len(categories), self.PER_ROW)):
            if column:
                self.area.grid_columnconfigure(2 * column - 1, minsize=int(self.COLUMN_GAP * k), weight=0)
            self.area.grid_columnconfigure(2 * column, weight=1, uniform="res")
        if len(categories) <= self.PER_ROW:
            self.area.grid_rowconfigure(0, weight=1)              # one row: fill to the bottom, as in the Figma
        for index, category in enumerate(categories):
            row, column = divmod(index, self.PER_ROW)
            card = ctk.CTkFrame(self.area, fg_color=T.SURFACE, corner_radius=L.CARD_RADIUS, width=10)
            card.grid(row=row, column=2 * column, sticky="nsew", pady=(int(self.COLUMN_GAP * k) if row else 0, 0))
            L.label(card, category.name, 22, T.TEXT, "bold", 29).pack(fill="x", padx=L.PAD, pady=(28, 0))
            links = [leaf for leaf in category.leaves() if leaf.url]      # a new, empty category has none yet
            if not links:
                L.label(card, "Nothing here yet.", 13, T.MUTED).pack(fill="x", padx=L.PAD, pady=(14, 0))
            for number, leaf in enumerate(links):
                self.leaf_button(card, leaf, self.TONES[index % len(self.TONES)]).pack(
                    fill="x", padx=L.PAD, pady=(12 if number else 14, 0))
            ctk.CTkFrame(card, fg_color="transparent", height=L.PAD).pack()
