"""
content_admin.py - Content management (role: admin)
===================================================

REQUIREMENTS: FR21 / objective J2 "account/content management", Section 1.3
("the administrator needs controlled access to ... content management") and
NFR10 (content can be changed without changing the program).

TWO TABS
    Articles   left: every News/Blogs article (newest first, merge sort) and
               "+ New article". right: the article form - title, category,
               publish date, picture (optional, with a preview), summary, text.
               Save / Delete.
    Resources  left: the categories with their links underneath (the same tree
               the Resources page shows), "+ New category", "+ New link".
               right: the form for the chosen category or link. Save / Delete.

SECURITY
    The route needs 'content.manage' (admins only), and EVERY ContentService
    method checks it again - a user or professional is refused even if they
    found a way to call it. All validation happens in the service; this page
    only shows the messages under the right boxes.
"""

from tkinter import filedialog

import customtkinter as ctk

from calmora.core.permissions import NotFound, PermissionDenied, ValidationError
from calmora.core.security import to_display_date
from calmora.gui import layout as L
from calmora.gui import theme as T
from calmora.gui import widgets as W
from calmora.gui.app import BasePage
from calmora.gui.pages.content import Banner

TABS = ("Articles", "Resources")


class ContentAdminPage(BasePage):
    nav_key = "content_admin"
    subtitle = "Add and edit the News articles and Resources everyone sees."

    def page_title(self):
        return "Content"

    def build(self, tab="Articles", selected=None):
        """selected: ("article", id) / ("category", id) / ("link", id) / ("new_article",) ... or None."""
        self.tab, self.selected = tab, selected
        bar = ctk.CTkFrame(self.body, fg_color="transparent")
        bar.pack(fill="x")
        self.tabs = W.Segmented(bar, list(TABS), command=self.switch, value=tab, tone=T.SURFACE, height=38)
        self.tabs.pack(side="left")
        self.note = L.label(bar, "", 13, T.MUTED)
        self.note.pack(side="right")
        row, (self.left, self.right) = L.card_row(self.body, (380, 564), 600, None, "content_admin", grow=True)
        row.pack(fill="x", pady=(L.GAP, 0))
        self.draw()

    # ------------------------------------------------------------------ navigation
    def switch(self, tab):
        self.tab, self.selected = tab, None
        self.draw()

    def choose(self, selected):
        self.selected = selected
        self.draw()

    def draw(self):
        self.route_kwargs = {"tab": self.tab, "selected": self.selected}   # kept if the window is rebuilt
        W.clear(self.left)
        W.clear(self.right)
        if self.tab == "Resources":
            self.draw_resource_list()
            self.draw_resource_form()
        else:
            self.draw_article_list()
            self.draw_article_form()

    def _list_header(self, card, title, actions):
        header = ctk.CTkFrame(card, fg_color="transparent")
        header.pack(fill="x", padx=L.PAD, pady=(L.PAD, 8))
        L.label(header, title, 20, T.TEXT, "bold", 27).pack(side="left")
        for text, command in reversed(actions):
            W.link_button(header, text, command, T.PRIMARY, 13).pack(side="right", padx=(10, 0))

    def _tile(self, card, title, detail, selected, command, indent=0, tone=T.BG):
        tile = ctk.CTkFrame(card, fg_color=T.GREEN if selected else tone, corner_radius=12)
        tile.pack(fill="x", padx=(L.PAD - 8 + indent, L.PAD - 8), pady=(0, 6))
        title_label = L.label(tile, title, 13, T.TEXT, "bold")
        title_label.pack(fill="x", padx=12, pady=(8, 0))
        W.auto_wrap(title_label, tile, minus=24)
        L.label(tile, detail, 11, T.MUTED, height=15).pack(fill="x", padx=12, pady=(2, 8))
        W.make_clickable(tile, command)

    def _buttons(self, card, save, delete=None, extra=None):
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=L.PAD, pady=(14, L.PAD))
        L.figma_button(row, "Save", save, align="center", width=140).pack(side="left")
        if delete:
            L.figma_button(row, "Delete", delete, primary=False, tone=T.ROSE, align="center", width=120).pack(
                side="left", padx=(10, 0))
        if extra:
            W.link_button(row, extra[0], extra[1], T.PRIMARY, 13).pack(side="right")

    # ==================================================================== articles
    def draw_article_list(self):
        articles = self.s.content.list_articles(self.session)              # merge sort, newest first
        self.note.configure(text=f"{len(articles)} article{'s' if len(articles) != 1 else ''} on News / Blogs")
        self._list_header(self.left, "Articles", [("+  New article", lambda: self.choose(("new_article",)))])
        if not articles:
            L.label(self.left, "No articles yet.", 13, T.MUTED).pack(fill="x", padx=L.PAD)
        for article in articles:
            self._tile(self.left, article["title"],
                       f"{to_display_date(article['published_on'])}  ·  {article['category']}",
                       self.selected == ("article", article["id"]),
                       lambda a=article["id"]: self.choose(("article", a)))
        ctk.CTkFrame(self.left, fg_color="transparent", height=L.PAD - 6).pack()

    def draw_article_form(self):
        card = self.right
        article = None
        if self.selected and self.selected[0] == "article":
            try:
                article = self.s.content.get_article(self.session, self.selected[1])
            except NotFound:
                self.selected = None
        if self.selected is None:
            L.label(card, "Choose an article to edit, or add a new one.", 14, T.MUTED).pack(
                fill="x", padx=L.PAD, pady=L.PAD)
            return
        L.label(card, "Edit article" if article else "New article", 20, T.TEXT, "bold", 27).pack(
            fill="x", padx=L.PAD, pady=(L.PAD, 6))
        article = article or {}
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=L.PAD - 6)
        grid.grid_columnconfigure((0, 1), weight=1, uniform="article")
        fields = {
            "title": W.Field(grid, "Title", "e.g. Small steps after a long week", value=article.get("title", "")),
            "category": W.Field(grid, "Category", "e.g. Well-being", value=article.get("category", "")),
            "published_on": W.DateField(grid, "Publish date", value=article.get("published_on")
                                        or self.s.content.today().isoformat()),
        }
        fields["title"].grid(row=0, column=0, columnspan=2, sticky="ew", padx=6, pady=5)
        fields["category"].grid(row=1, column=0, sticky="ew", padx=6, pady=5)
        fields["published_on"].grid(row=1, column=1, sticky="ew", padx=6, pady=5)
        fields["image"] = PictureField(card, self, article.get("image", ""), (article.get("id") or 1) - 1)
        fields["image"].pack(fill="x", padx=L.PAD, pady=(8, 0))
        fields["summary"] = W.TextArea(card, "Summary (shown under the title)", 60, article.get("summary", ""))
        fields["summary"].pack(fill="x", padx=L.PAD, pady=(6, 0))
        fields["body"] = W.TextArea(card, "Article text (leave a blank line between paragraphs)", 240,
                                    article.get("body", ""))
        fields["body"].pack(fill="x", padx=L.PAD, pady=(8, 0))
        L.label(card, "The reading time is worked out from the length of the text.", 12, T.MUTED).pack(
            fill="x", padx=L.PAD, pady=(6, 0))
        self._buttons(card, lambda: self.save_article(article.get("id"), fields),
                      (lambda: self.delete_article(article)) if article else None,
                      ("View on News  →", lambda: self.app.show("article", article_id=article["id"]))
                      if article else None)

    def save_article(self, article_id, fields):
        data = {name: field.get() for name, field in fields.items()}
        try:
            if article_id is None:
                saved = self.s.content.create_article(self.session, data)
            else:
                saved = self.s.content.update_article(self.session, article_id, data)
        except ValidationError as problem:
            W.show_validation(problem, fields, self)
            return
        except (NotFound, PermissionDenied) as problem:
            W.error("Not saved", str(problem), self)
            return
        self.selected = ("article", saved["id"])
        self.draw()
        W.info("Saved", f"'{saved['title']}' is on News / Blogs.", self)

    def delete_article(self, article):
        if not W.confirm("Delete article", f"Delete '{article['title']}'? Readers will no longer see it.", self):
            return
        try:
            self.s.content.delete_article(self.session, article["id"])
        except (NotFound, PermissionDenied) as problem:
            W.error("Not deleted", str(problem), self)
        self.selected = None
        self.draw()

    # =================================================================== resources
    def draw_resource_list(self):
        categories = self.s.content.resource_categories(self.session)
        links = sum(c["items"] for c in categories)
        self.note.configure(text=f"{len(categories)} categories  ·  {links} links on Resources")
        self._list_header(self.left, "Resources", [("+  New category", lambda: self.choose(("new_category",))),
                                              ("+  New link", lambda: self.choose(("new_link",)))])
        if not categories:
            L.label(self.left, "No categories yet - add one first.", 13, T.MUTED).pack(fill="x", padx=L.PAD)
        for category in categories:
            self._tile(self.left, category["name"],
                       f"Category  ·  {category['items']} link{'s' if category['items'] != 1 else ''}",
                       self.selected == ("category", category["id"]),
                       lambda c=category["id"]: self.choose(("category", c)), tone=T.LILAC)
            for link in self.s.content.resource_links(self.session, category["id"]):
                self._tile(self.left, link["name"], link["url"] or "No address",
                           self.selected == ("link", link["id"]),
                           lambda r=link["id"]: self.choose(("link", r)), indent=18)
        ctk.CTkFrame(self.left, fg_color="transparent", height=L.PAD - 6).pack()

    def _selected_resource(self):
        if self.selected and self.selected[0] in ("category", "link"):
            try:
                return self.s.content.get_resource(self.session, self.selected[1])
            except NotFound:
                self.selected = None
        return None

    def draw_resource_form(self):
        card = self.right
        resource = self._selected_resource()
        kind = self.selected[0] if self.selected else None
        if kind in ("category", "new_category"):
            self.draw_category_form(card, resource)
        elif kind in ("link", "new_link"):
            self.draw_link_form(card, resource)
        else:
            L.label(card, "Choose a category or link to edit, or add a new one.", 14, T.MUTED).pack(
                fill="x", padx=L.PAD, pady=L.PAD)

    def draw_category_form(self, card, category):
        L.label(card, "Edit category" if category else "New category", 20, T.TEXT, "bold", 27).pack(
            fill="x", padx=L.PAD, pady=(L.PAD, 6))
        category = category or {}
        fields = {"name": W.Field(card, "Category name", "e.g. Sleep", value=category.get("name", "")),
                  "description": W.TextArea(card, "Description (optional)", 60, category.get("description", ""))}
        fields["name"].pack(fill="x", padx=L.PAD, pady=5)
        fields["description"].pack(fill="x", padx=L.PAD, pady=5)
        L.label(card, "Each category is a column on the Resources page.", 12, T.MUTED).pack(
            fill="x", padx=L.PAD, pady=(4, 0))
        self._buttons(card, lambda: self.save_category(category.get("id"), fields),
                      (lambda: self.delete_resource(category, is_category=True)) if category else None)

    def save_category(self, category_id, fields):
        try:
            saved_id = self.s.content.save_category(self.session, fields["name"].get(),
                                                    fields["description"].get(), category_id)
        except ValidationError as problem:
            W.show_validation(problem, fields, self)
            return
        except (NotFound, PermissionDenied) as problem:
            W.error("Not saved", str(problem), self)
            return
        self.selected = ("category", saved_id)
        self.draw()

    def draw_link_form(self, card, link):
        categories = self.s.content.resource_categories(self.session)
        if not categories:
            L.label(card, "Add a category first - every link belongs to one.", 14, T.MUTED).pack(
                fill="x", padx=L.PAD, pady=L.PAD)
            return
        L.label(card, "Edit link" if link else "New link", 20, T.TEXT, "bold", 27).pack(
            fill="x", padx=L.PAD, pady=(L.PAD, 6))
        link = link or {}
        names = {c["name"]: c["id"] for c in categories}
        current = next((c["name"] for c in categories if c["id"] == link.get("parent_id")), categories[0]["name"])
        fields = {
            "category": W.OptionField(card, "Category", list(names), current),
            "name": W.Field(card, "Name", "e.g. Breathing for sleep", value=link.get("name", "")),
            "url": W.Field(card, "Web address", "https://...", value=link.get("url") or ""),
            "description": W.TextArea(card, "Description (optional)", 56, link.get("description", "")),
        }
        for field in fields.values():
            field.pack(fill="x", padx=L.PAD, pady=5)
        L.label(card, "Only web links (https://) can be saved, and they open in the web browser.", 12,
                T.MUTED).pack(fill="x", padx=L.PAD, pady=(4, 0))
        self._buttons(card, lambda: self.save_link(link.get("id"), names, fields),
                      (lambda: self.delete_resource(link, is_category=False)) if link else None,
                      ("Test link  ↗", lambda: self.app.open_url(fields["url"].get().strip())))

    def save_link(self, link_id, names, fields):
        try:
            saved_id = self.s.content.save_link(self.session, names.get(fields["category"].get()),
                                                fields["name"].get(), fields["description"].get(),
                                                fields["url"].get(), link_id)
        except ValidationError as problem:
            W.show_validation(problem, fields, self)
            return
        except (NotFound, PermissionDenied) as problem:
            W.error("Not saved", str(problem), self)
            return
        self.selected = ("link", saved_id)
        self.draw()

    def delete_resource(self, resource, is_category):
        if is_category:
            count = len(self.s.content.resource_links(self.session, resource["id"]))
            message = (f"Delete the category '{resource['name']}'"
                       + (f" and its {count} link{'s' if count != 1 else ''}?" if count else "?"))
        else:
            message = f"Delete the link '{resource['name']}'?"
        if not W.confirm("Delete", message, self):
            return
        try:
            self.s.content.delete_resource(self.session, resource["id"])
        except (NotFound, PermissionDenied) as problem:
            W.error("Not deleted", str(problem), self)
        self.selected = None
        self.draw()


class PictureField(ctk.CTkFrame):
    """
    "Picture (optional)" on the article form: a preview of how the News card /
    article banner will look, "Choose picture..." and "Remove picture".
    Choosing a file stores a checked, resized copy straight away
    (ContentService.store_article_image); the article keeps it when Save is pressed.
    get() gives the stored file name ('' = no picture: a standard photo is shown).
    """

    def __init__(self, parent, page, image_name, index):
        super().__init__(parent, fg_color="transparent")
        self.page, self.image_name = page, image_name or ""
        ctk.CTkLabel(self, text="Picture (optional)", font=T.font(13, "bold"), text_color=T.TEXT,
                     anchor="w", height=17).pack(fill="x")
        self.preview = Banner(self, index, height=120, radius=12, behind=T.SURFACE, image_name=self.image_name)
        self.preview.pack(fill="x", pady=(8, 0))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", pady=(8, 0))
        L.figma_button(row, "Choose picture...", self.choose, primary=False, align="center", width=170,
                       height=38).pack(side="left")
        self.remove_link = W.link_button(row, "Remove picture", self.remove, T.MUTED, 13)
        self.note = L.label(row, "", 12, T.MUTED)
        self.note.pack(side="left", padx=(12, 0))
        self.error = W.error_label(self)
        self._show_state()

    def _show_state(self):
        if self.image_name:
            self.note.configure(text="")
            self.remove_link.pack(side="right")
        else:
            self.note.configure(text="No picture: a standard photo is used.")
            self.remove_link.pack_forget()

    def choose(self):
        path = filedialog.askopenfilename(parent=self, title="Choose a picture for this article",
                                          filetypes=[("Pictures", "*.png *.jpg *.jpeg *.gif *.bmp *.webp")])
        if not path:
            return
        try:
            self.image_name = self.page.s.content.store_article_image(self.page.session, path)
        except ValidationError as problem:
            self.set_error(problem.first_message)
            return
        except PermissionDenied as problem:
            W.error("Picture", str(problem), self.page)
            return
        self.clear_error()
        self.preview.set_image(self.image_name)
        self._show_state()

    def remove(self):
        self.image_name = ""
        self.preview.set_image("")
        self._show_state()

    # the same interface as the other form fields (get / set_error / clear_error)
    def get(self):
        return self.image_name

    def set_error(self, message):
        self.error.configure(text=message)
        self.error.pack(fill="x", pady=(4, 0))

    def clear_error(self):
        self.error.pack_forget()
