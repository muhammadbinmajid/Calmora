"""
content_service.py - News/Blogs (merge sort + search) and Resources (tree)
==========================================================================

FEATURES: News / Blogs, Article page, Resources   (Figma: "A little perspective",
          "A moment to read", "Your well-being toolkit")
A-LEVEL CONCEPTS: merge sort O(n log n), linear search, tree traversal (recursion)

NEWS
    Articles are read from SQLite in no particular order (no ORDER BY), then
    sorted IN PYTHON by our own merge_sort() - by date (newest/oldest) or by
    title (A-Z / Z-A). Ties keep their original order because merge sort is
    stable. Search is a linear scan over title, summary and category.

RESOURCES
    The resources table stores a tree using parent_id. build_tree() turns the
    rows into ResourceNode objects; the GUI shows the top-level categories as
    columns, and search uses the recursive depth-first search.
    Only http(s) links stored in the database are ever opened.

CONTENT MANAGEMENT (FR21 / J2 / NFR10 - admin only, permission 'content.manage')
    Admins add, edit and delete articles, resource categories and resource
    links from the Content page. Every method checks the permission here, in
    the service, so a user or professional is refused even if they reach the
    method another way. Everything is validated before it is saved:
        article   title, category, summary and body required (with maximum
                  lengths); the date must be a real date (DD-MM-YYYY); the
                  reading time is worked out from the word count (200 words a minute)
        category  name required and unique
        link      name required, must belong to a category, and the address
                  must be a web link (https:// or http://) with no spaces -
                  is_safe_url() is checked again when a link is opened.
    Changes appear straight away: News re-reads the table and merge-sorts it;
    Resources rebuilds its tree.

ARTICLE PICTURES
    store_article_image() checks the chosen file really is a picture (Pillow
    opens it), shrinks it to at most 1600 px wide and saves it as a JPEG in
    data/article_images/ under a new random name. The article row keeps only
    that FILE NAME (articles.image), like profile pictures, so the data folder
    can be moved to another computer. An article without a picture shows one of
    the standard News photos. A picture that no article uses any more (replaced,
    removed, deleted, or chosen but never saved) is deleted when an article is
    saved or deleted, so the folder doesn't fill up.
"""

import math
import secrets
from pathlib import Path, PureWindowsPath

from calmora import config

from calmora.core.permissions import NotFound, ValidationError, require
from calmora.core.security import Validator, parse_date
from calmora.core.services import BaseService
from calmora.core.structures import build_tree, merge_sort

ARTICLE_LIMITS = {"title": 120, "category": 40, "summary": 300, "body": 20_000}
RESOURCE_NAME_MAX = 60
RESOURCE_DESCRIPTION_MAX = 200
URL_MAX = 300
WORDS_PER_MINUTE = 200
IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
IMAGE_MAX_WIDTH = 1600
IMAGE_MAX_BYTES = 20_000_000        # 20 MB - anything bigger is almost certainly not a photo for a card


def reading_minutes(body):
    """Reading time shown on an article: words / 200, rounded up, at least 1 minute."""
    return max(1, math.ceil(len((body or "").split()) / WORDS_PER_MINUTE))

SORT_OPTIONS = {
    # label shown in the GUI : (key function, reverse?)
    "Newest first": (lambda a: a["published_on"], True),
    "Oldest first": (lambda a: a["published_on"], False),
    "Title A-Z": (lambda a: a["title"].lower(), False),
    "Title Z-A": (lambda a: a["title"].lower(), True),
}


class ContentService(BaseService):

    # ------------------------------------------------------------------ news
    def list_articles(self, session, sort="Newest first", search=""):
        """Return articles filtered by `search` and sorted with merge_sort."""
        require(session, "content.read")
        articles = [dict(r) for r in self.db.query("SELECT * FROM articles")]
        term = (search or "").strip().lower()
        if term:                                                   # linear search O(n)
            articles = [a for a in articles
                        if term in a["title"].lower() or term in a["summary"].lower()
                        or term in a["category"].lower()]
        key, reverse = SORT_OPTIONS.get(sort, SORT_OPTIONS["Newest first"])
        return merge_sort(articles, key=key, reverse=reverse)

    def get_article(self, session, article_id):
        require(session, "content.read")
        row = self.db.query_one("SELECT * FROM articles WHERE id = ?", (article_id,))
        if row is None:
            raise NotFound("Article not found.")
        return dict(row)

    # -------------------------------------------------------------- resources
    def resource_tree(self, session):
        """Build and return the root ResourceNode of the resources tree."""
        require(session, "content.read")
        rows = self.db.query("SELECT * FROM resources ORDER BY position, id")
        return build_tree(rows)

    def search_resources(self, session, term):
        """Depth-first search of the whole tree; returns [(path list, node), ...]."""
        return self.resource_tree(session).depth_first_search(term)

    @staticmethod
    def is_safe_url(url):
        """Only open web links (never file:// or other schemes), with no spaces and a real host."""
        if not isinstance(url, str) or any(ch.isspace() for ch in url):
            return False
        for scheme in ("https://", "http://"):
            if url.startswith(scheme):
                host = url[len(scheme):].split("/", 1)[0]
                return "." in host and not host.startswith(".") and not host.endswith(".")
        return False

    # =================================================== content management
    # ---- articles ----------------------------------------------------------
    def _article_fields(self, data):
        """Validate an article form. Returns the cleaned values or raises ValidationError."""
        errors, clean = {}, {}
        labels = {"title": "a title", "category": "a category", "summary": "a short summary",
                  "body": "the article text"}
        for name, label in labels.items():
            message = Validator.required_text(data.get(name), label, ARTICLE_LIMITS[name])
            if message:
                errors[name] = message
            clean[name] = (data.get(name) or "").strip()
        published, date_error = parse_date(data.get("published_on"), "publish date")
        if date_error:
            errors["published_on"] = date_error
        image = (data.get("image") or "").strip()
        if image and (PureWindowsPath(image).name != image or not config.article_image_path(image).is_file()):
            errors["image"] = "That picture is missing - please choose it again."
        if errors:
            raise ValidationError(errors)
        clean["image"] = image
        clean["published_on"] = published.isoformat()
        clean["read_minutes"] = reading_minutes(clean["body"])
        return clean

    def create_article(self, session, data):
        """Admin: add an article. Returns it (as get_article would)."""
        require(session, "content.manage")
        a = self._article_fields(data)
        article_id = self.db.execute(
            "INSERT INTO articles (title, category, summary, body, published_on, read_minutes, image) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (a["title"], a["category"], a["summary"], a["body"], a["published_on"], a["read_minutes"],
             a["image"])).lastrowid
        self._remove_unused_images()
        return self.get_article(session, article_id)

    def update_article(self, session, article_id, data):
        require(session, "content.manage")
        a = self._article_fields(data)
        changed = self.db.execute(
            "UPDATE articles SET title = ?, category = ?, summary = ?, body = ?, published_on = ?, "
            "read_minutes = ?, image = ? WHERE id = ?",
            (a["title"], a["category"], a["summary"], a["body"], a["published_on"], a["read_minutes"],
             a["image"], article_id)).rowcount
        if not changed:
            raise NotFound("Article not found.")
        self._remove_unused_images()
        return self.get_article(session, article_id)

    def delete_article(self, session, article_id):
        require(session, "content.manage")
        if not self.db.execute("DELETE FROM articles WHERE id = ?", (article_id,)).rowcount:
            raise NotFound("Article not found.")
        self._remove_unused_images()

    # ---- article pictures ---------------------------------------------------
    def store_article_image(self, session, source_path):
        """
        Admin chose a picture for an article: check it, shrink it, save a copy in
        data/article_images/ and return the new FILE NAME (saved with the article on Save).
        """
        require(session, "content.manage")
        source = Path(source_path or "")
        if source.suffix.lower() not in IMAGE_TYPES:
            raise ValidationError({"image": "Choose a picture file (PNG, JPG, GIF, BMP or WEBP)."})
        try:
            if source.stat().st_size > IMAGE_MAX_BYTES:
                raise ValidationError({"image": "That picture is too large (20 MB at most)."})
        except OSError:
            raise ValidationError({"image": "That file couldn't be found."})
        try:
            from PIL import Image
        except ImportError:
            raise ValidationError({"image": "Pictures need Pillow: pip install -r requirements.txt"})
        try:
            with Image.open(source) as picture:
                picture.load()
                picture = picture.convert("RGB")             # JPEG has no transparency; GIF -> first frame
        except (OSError, ValueError, Image.DecompressionBombError):
            raise ValidationError({"image": "That file couldn't be opened as a picture."})
        if picture.width > IMAGE_MAX_WIDTH:                  # keep the data folder small
            picture = picture.resize((IMAGE_MAX_WIDTH, round(picture.height * IMAGE_MAX_WIDTH / picture.width)),
                                     Image.LANCZOS)
        folder = config.ARTICLE_IMAGE_DIR
        folder.mkdir(parents=True, exist_ok=True)
        name = f"article_{secrets.token_hex(8)}.jpg"
        picture.save(folder / name, "JPEG", quality=88)
        return name

    def _remove_unused_images(self):
        """Delete pictures in data/article_images/ that no article uses (replaced, removed or never saved)."""
        folder = config.ARTICLE_IMAGE_DIR
        if not folder.is_dir():
            return
        used = {row["image"] for row in self.db.query("SELECT image FROM articles WHERE image <> ''")}
        for file in folder.glob("article_*.jpg"):
            if file.name not in used:
                try:
                    file.unlink()
                except OSError:                              # open in another program - try next time
                    pass

    # ---- resources: categories (top level) and links (their children) ------
    def resource_categories(self, session):
        """Top-level categories in display order, each with how many links it holds."""
        require(session, "content.read")
        return [dict(r) for r in self.db.query(
            "SELECT c.*, (SELECT COUNT(*) FROM resources r WHERE r.parent_id = c.id) AS items "
            "FROM resources c WHERE c.parent_id IS NULL ORDER BY c.position, c.id")]

    def resource_links(self, session, category_id):
        require(session, "content.read")
        return [dict(r) for r in self.db.query(
            "SELECT * FROM resources WHERE parent_id = ? ORDER BY position, id", (category_id,))]

    def get_resource(self, session, resource_id):
        require(session, "content.read")
        row = self.db.query_one("SELECT * FROM resources WHERE id = ?", (resource_id,))
        if row is None:
            raise NotFound("Resource not found.")
        return dict(row)

    def _next_position(self, parent_id):
        """New items go at the end of their list."""
        if parent_id is None:
            sql, params = "SELECT MAX(position) FROM resources WHERE parent_id IS NULL", ()
        else:
            sql, params = "SELECT MAX(position) FROM resources WHERE parent_id = ?", (parent_id,)
        return self.db.scalar(sql, params, -1) + 1

    def _category_fields(self, name, description, category_id):
        errors = {}
        message = Validator.required_text(name, "a category name", RESOURCE_NAME_MAX)
        if message:
            errors["name"] = message
        elif self.db.scalar("SELECT COUNT(*) FROM resources WHERE parent_id IS NULL AND name = ? "
                            "COLLATE NOCASE AND id <> ?", (name.strip(), category_id or -1), 0):
            errors["name"] = "There is already a category with that name."
        if len((description or "").strip()) > RESOURCE_DESCRIPTION_MAX:
            errors["description"] = f"Description must be {RESOURCE_DESCRIPTION_MAX} characters or fewer."
        if errors:
            raise ValidationError(errors)
        return name.strip(), (description or "").strip()

    def save_category(self, session, name, description="", category_id=None):
        """Admin: add a category (category_id=None) or rename / re-describe one. Returns its id."""
        require(session, "content.manage")
        name, description = self._category_fields(name, description, category_id)
        if category_id is None:
            return self.db.execute(
                "INSERT INTO resources (parent_id, name, description, url, position) VALUES (NULL, ?, ?, NULL, ?)",
                (name, description, self._next_position(None))).lastrowid
        if not self.db.execute("UPDATE resources SET name = ?, description = ? WHERE id = ? AND parent_id IS NULL",
                               (name, description, category_id)).rowcount:
            raise NotFound("Category not found.")
        return category_id

    def _link_fields(self, category_id, name, description, url):
        errors = {}
        if not self.db.scalar("SELECT COUNT(*) FROM resources WHERE id = ? AND parent_id IS NULL",
                              (category_id,), 0):
            errors["category"] = "Please choose a category."
        message = Validator.required_text(name, "a name", RESOURCE_NAME_MAX)
        if message:
            errors["name"] = message
        if len((description or "").strip()) > RESOURCE_DESCRIPTION_MAX:
            errors["description"] = f"Description must be {RESOURCE_DESCRIPTION_MAX} characters or fewer."
        url = (url or "").strip()
        if not url:
            errors["url"] = "Please enter the web address (starting https://)."
        elif len(url) > URL_MAX:
            errors["url"] = f"The address must be {URL_MAX} characters or fewer."
        elif not self.is_safe_url(url):
            errors["url"] = "Enter a full web address starting with https:// (no spaces)."
        if errors:
            raise ValidationError(errors)
        return name.strip(), (description or "").strip(), url

    def save_link(self, session, category_id, name, description, url, link_id=None):
        """Admin: add a resource link to a category, or edit one (moving it if the category changed)."""
        require(session, "content.manage")
        name, description, url = self._link_fields(category_id, name, description, url)
        if link_id is None:
            return self.db.execute(
                "INSERT INTO resources (parent_id, name, description, url, position) VALUES (?, ?, ?, ?, ?)",
                (category_id, name, description, url, self._next_position(category_id))).lastrowid
        current = self.db.query_one("SELECT parent_id FROM resources WHERE id = ? AND parent_id IS NOT NULL",
                                    (link_id,))
        if current is None:
            raise NotFound("Resource not found.")
        position_sql, params = "", [category_id, name, description, url]
        if current["parent_id"] != category_id:                    # moved: goes to the end of the new list
            position_sql = ", position = ?"
            params.append(self._next_position(category_id))
        self.db.execute(f"UPDATE resources SET parent_id = ?, name = ?, description = ?, url = ?{position_sql} "
                        "WHERE id = ?", (*params, link_id))
        return link_id

    def delete_resource(self, session, resource_id):
        """
        Admin: delete a link, or a category AND its links (ON DELETE CASCADE).
        Appointments that suggested a deleted link keep working (resource_id -> NULL).
        """
        require(session, "content.manage")
        if not self.db.execute("DELETE FROM resources WHERE id = ?", (resource_id,)).rowcount:
            raise NotFound("Resource not found.")

    def link_choices(self, session):
        """Every link as ('Category › Name', id), for 'Suggested resource' drop-downs."""
        require(session, "content.read")
        return [(f"{r['category']} › {r['name']}", r["id"]) for r in self.db.query(
            "SELECT r.id, r.name, c.name AS category FROM resources r JOIN resources c ON c.id = r.parent_id "
            "WHERE r.url IS NOT NULL ORDER BY c.position, c.id, r.position, r.id")]
