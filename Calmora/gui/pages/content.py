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

IMAGE_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "images"
NEWS_PHOTOS = [
    ("news_1_forest.jpg", 0.55),
    ("news_2_tea.jpg", 0.60),
    ("news_3_sunset.jpg", 0.55),
    ("news_4_hills.jpg", 0.50),
]
_PHOTO_CACHE = {}


def load_upload(path):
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
    if name not in _PHOTO_CACHE:
        try:
            from PIL import Image
            with Image.open(IMAGE_DIR / name) as picture:
                _PHOTO_CACHE[name] = picture.convert("RGB")
        except (ImportError, OSError):
            _PHOTO_CACHE[name] = None
    return _PHOTO_CACHE[name]


def cover_crop(picture, width, height, focus=0.5):
    from PIL import Image
    target = width / height
    if picture.width / picture.height > target:
        crop_w, crop_h = round(picture.height * target), picture.height
    else:
        crop_w, crop_h = picture.width, round(picture.width / target)
    left = (picture.width - crop_w) // 2
    top = round(focus * picture.height - crop_h / 2)
    top = max(0, min(picture.height - crop_h, top))
    return picture.crop((left, top, left + crop_w, top + crop_h)).resize((width, height), Image.LANCZOS)


BANNER_STYLES = [
    ("#CFE3C9", "#EEF5E4", "#9CC39A", "#5E9A6B", "#2F6B4E"),
    ("#F3E3D3", "#FBF3EA", "#E2C3A5", "#C49A78", "#8C6A52"),
    ("#F6C9A8", "#FBE7D6", "#E7A98C", "#B9877A", "#6E5A63"),
]


class Banner(tk.Canvas):
    HEIGHT = 62
    RADIUS = 8

    def __init__(self, parent, index, height=HEIGHT, radius=RADIUS, behind=T.SURFACE, image_name=""):
        self.upload = config.article_image_path(image_name)
        self.k = T.scale(parent)
        self.radius, self.behind = radius, behind
        super().__init__(parent, height=int(height * self.k), highlightthickness=0, bd=0,
                         bg=T.resolve(behind))
        self.photo_name, self.focus = NEWS_PHOTOS[index % len(NEWS_PHOTOS)]
        self.style = BANNER_STYLES[index % len(BANNER_STYLES)]
        self.picture = None
        self.bind("<Configure>", lambda _e=None: self._draw())

    def _draw(self):
        width, height = self.winfo_width(), self.winfo_height()
        if width < 20 or height < 10:
            return
        self.delete("all")
        try:
            from PIL import Image, ImageDraw, ImageTk
        except ImportError:
            self.create_rectangle(0, 0, width, height, fill=self.style[1], outline="")
            return
        photo = (load_upload(self.upload) if self.upload else None) or load_photo(self.photo_name)
        image = cover_crop(photo, width, height, self.focus) if photo else self._drawing(width, height)
        if ctk.get_appearance_mode() == "Dark":
            image = Image.blend(image, Image.new("RGB", image.size, T.resolve(T.SURFACE)), 0.25)
        mask = Image.new("L", image.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1),
                                               radius=int(self.radius * self.k), fill=255)
        card = Image.new("RGB", image.size, T.resolve(self.behind))
        card.paste(image, (0, 0), mask)
        self.picture = ImageTk.PhotoImage(card)
        self.create_image(0, 0, image=self.picture, anchor="nw")

    def set_image(self, image_name):
        self.upload = config.article_image_path(image_name)
        self.after(1, self._draw)

    def _drawing(self, width, height):
        from PIL import Image, ImageDraw
        sky_top, sky_bottom, *hills = self.style
        image = Image.new("RGB", (width, height))
        draw = ImageDraw.Draw(image)
        top, bottom = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (sky_top, sky_bottom))
        for y in range(height):
            t = y / max(1, height - 1)
            draw.line([(0, y), (width, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
        for layer, colour in enumerate(hills):
            base = height * (0.55 + 0.15 * layer)
            points = [(0, height)]
            for step in range(0, 11):
                wobble = ((step * (layer + 3)) % 5 - 2) * height * 0.06
                points.append((width * step / 10, base + wobble))
            points.append((width, height))
            draw.polygon(points, fill=colour)
        return image


class NewsPage(BasePage):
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
            card = ctk.CTkFrame(self.cards, fg_color=T.SURFACE, corner_radius=16, width=10)
            card.grid(row=row, column=2 * column, sticky="nsew", pady=(0 if row == 0 else self.CARD_GAP, 0))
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
        sort = self.route_kwargs.get("back_sort", "Newest first")
        return "Back to News / Blogs", lambda: self.app.show("news", sort=sort)

    def build(self, article_id, back_sort="Newest first"):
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
        ctk.CTkFrame(card, fg_color="transparent", height=12).pack()


class ResourcesPage(BasePage):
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
        if term:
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
        for column in range(min(len(categories), self.PER_ROW)):
            if column:
                self.area.grid_columnconfigure(2 * column - 1, minsize=int(self.COLUMN_GAP * k), weight=0)
            self.area.grid_columnconfigure(2 * column, weight=1, uniform="res")
        if len(categories) <= self.PER_ROW:
            self.area.grid_rowconfigure(0, weight=1)
        for index, category in enumerate(categories):
            row, column = divmod(index, self.PER_ROW)
            card = ctk.CTkFrame(self.area, fg_color=T.SURFACE, corner_radius=L.CARD_RADIUS, width=10)
            card.grid(row=row, column=2 * column, sticky="nsew", pady=(int(self.COLUMN_GAP * k) if row else 0, 0))
            L.label(card, category.name, 22, T.TEXT, "bold", 29).pack(fill="x", padx=L.PAD, pady=(28, 0))
            links = [leaf for leaf in category.leaves() if leaf.url]
            if not links:
                L.label(card, "Nothing here yet.", 13, T.MUTED).pack(fill="x", padx=L.PAD, pady=(14, 0))
            for number, leaf in enumerate(links):
                self.leaf_button(card, leaf, self.TONES[index % len(self.TONES)]).pack(
                    fill="x", padx=L.PAD, pady=(12 if number else 14, 0))
            ctk.CTkFrame(card, fg_color="transparent", height=L.PAD).pack()
