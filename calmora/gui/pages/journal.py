"""
journal.py - Journaling page   (Figma: "Your journal")
======================================================

LEFT  : "Search note..." box, "+ New note", and "My Notes" (newest first)
RIGHT : title, toolbar (Bookmark / Delete / Save), the writing area, word count

THE LINKED LIST IN ACTION
    self.notes is a JournalLinkedList loaded once from SQLite.
        Save new note  -> service.create()  then self.notes.insert_sorted(entry)
        Save edit      -> service.update()  then self.notes.replace(entry)   (moves to top)
        Delete         -> service.delete()  then self.notes.delete(id)
        Search box     -> self.notes.search(text)  (walks every node)
    The list on screen is redrawn from the linked list, not from a new SQL query.

FORMATTING TOOLBAR (Section 1.5 "simple formatting tools", objective H3)
    B / I / U make the SELECTED text bold, italic or underlined (Ctrl+B / Ctrl+I /
    Ctrl+U too); pressing again removes it. ↶ / ↷ are undo / redo (Ctrl+Z / Ctrl+Y)
    for typing. In the text box each style is a Tk text TAG. When saving, the
    tags are turned into character ranges and stored beside the plain text
    (core/rich_text.py); opening a note turns the ranges back into tags. Bold
    AND italic together use a third tag ("bi") with a bold-italic font.
    The Figma's "Font" and "Link" items are left out: one calm font is used
    everywhere, and links are kept to the checked Resources page.
"""

import customtkinter as ctk

from calmora.core import rich_text
from calmora.core.permissions import ValidationError
from calmora.core.security import to_display_date
from calmora.gui import theme as T
from calmora.gui import layout as L
from calmora.gui import widgets as W
from calmora.gui.app import BasePage


class JournalPage(BasePage):
    nav_key = "journal"
    scrollable = False

    def page_title(self):
        return "Your journal"

    def build(self, new_title=""):
        """
        Figma "Your journal" (body y=148..792):
            left card   272 wide: "Search note" + box (48), "+ New note" (46), "My Notes" (18 px),
                        note cards 68 tall, radius 16, 12 px apart (selected = green)
            right card  672 wide: "YOUR JOURNAL", Title (28 px), toolbar pill (48 tall),
                        "Text" (16 px) + hint, the writing area, footer line (12 px)
        """
        self.notes = self.s.journal.load_list(self.session)       # JournalLinkedList
        self.current = None                                      # entry being edited (None = new)
        row, (left, editor) = L.card_row(self.body, (272, 672), None, None, "journal")
        row.pack(fill="both", expand=True)

        # ---- left: search, new note, list ------------------------------------------------
        L.label(left, "Search note", 13, T.TEXT, "bold", 17).pack(fill="x", padx=L.PAD, pady=(28, 0))
        self.search = ctk.CTkEntry(left, placeholder_text="Search note...", height=48, corner_radius=12,
                                   fg_color=T.FIELD, border_width=0, text_color=T.TEXT, font=T.font(14))
        self.search.pack(fill="x", padx=L.PAD, pady=(8, 0))
        self.search.bind("<KeyRelease>", lambda _e=None: self.draw_list())
        L.figma_button(left, "+  New note", self.new_note, primary=False).pack(fill="x", padx=L.PAD, pady=(12, 0))
        L.label(left, "My Notes", 18, T.TEXT, "bold", 25).pack(fill="x", padx=L.PAD, pady=(14, 0))
        self.listing = W.ScrollFrame(left, fg_color=T.SURFACE)
        self.listing.pack(fill="both", expand=True, padx=(L.PAD, L.PAD - W.ScrollFrame.GUTTER), pady=(12, L.PAD))

        # ---- right: editor ------------------------------------------------------------------
        L.label(editor, "YOUR JOURNAL", 11, T.PRIMARY, "bold", 15).pack(fill="x", padx=L.PAD, pady=(28, 0))
        self.title = ctk.CTkEntry(editor, placeholder_text="Title", height=44, border_width=0,
                                  fg_color=T.SURFACE, text_color=T.TEXT, placeholder_text_color=T.TEXT,
                                  font=T.font(28, "bold"))
        self.title.pack(fill="x", padx=L.PAD - 6, pady=(8, 0))       # -6: the entry has its own inner padding

        # Toolbar pill (Figma: Font / B / I / U / Link): B / I / U, undo / redo,
        # Bookmark, and Delete + Save on the right.
        toolbar = ctk.CTkFrame(editor, fg_color=T.FIELD, corner_radius=24, height=48)
        toolbar.pack(fill="x", padx=L.PAD, pady=(8, 0))
        toolbar.pack_propagate(False)
        # Save / Delete are packed FIRST, so on a narrow window Tk squeezes the
        # Bookmark box rather than cutting the Save button off.
        L.figma_button(toolbar, "Save", self.save, align="center", width=84, height=36).pack(side="right", padx=(0, 6))
        self.delete_button = L.figma_button(toolbar, "Delete", self.delete, primary=False, align="center",
                                            tone=T.ROSE, width=84, height=36)
        self.delete_button.pack(side="right", padx=(0, 8))
        for index, (style, letter, weight, slant, underline) in enumerate((
                ("b", "B", "bold", "roman", False),            # Ctrl+B
                ("i", "I", "normal", "italic", False),         # Ctrl+I
                ("u", "U", "normal", "roman", True))):         # Ctrl+U
            ctk.CTkButton(toolbar, text=letter, width=34, height=34, corner_radius=17, fg_color="transparent",
                          hover_color=T.BORDER, text_color=T.TEXT,
                          font=ctk.CTkFont(family=T.face(False, "normal")[0], size=T.readable(15), weight=weight,
                                           slant=slant, underline=underline),
                          command=lambda st=style: self.toggle_style(st)).pack(
                side="left", padx=(8 if index == 0 else 0, 0))
        ctk.CTkFrame(toolbar, fg_color=T.BORDER, width=1, height=22).pack(side="left", padx=6)
        for symbol, command in (("↶", self.undo), ("↷", self.redo)):      # also Ctrl+Z / Ctrl+Y
            ctk.CTkButton(toolbar, text=symbol, width=34, height=34, corner_radius=17, fg_color="transparent",
                          hover_color=T.BORDER, text_color=T.TEXT, font=T.font(16),
                          command=command).pack(side="left")
        self.bookmark = ctk.CTkCheckBox(toolbar, text="Bookmark", fg_color=T.PRIMARY, hover_color=T.PRIMARY_HOVER,
                                        border_color=T.MUTED, text_color=T.BODY, font=T.font(14),
                                        checkbox_width=18, checkbox_height=18, corner_radius=5, border_width=2)
        self.bookmark.pack(side="left", padx=(10, 0))

        L.label(editor, "Text", 16, T.MUTED, height=21).pack(fill="x", padx=L.PAD, pady=(16, 0))
        # undo=True: Tk keeps an undo history of the typing (Ctrl+Z / Ctrl+Y, or ↶ / ↷)
        self.text = ctk.CTkTextbox(editor, fg_color=T.SURFACE, border_width=0, text_color=T.TEXT,
                                   font=T.font(15), wrap="word", undo=True, autoseparators=True, maxundo=-1)
        footer = ctk.CTkFrame(editor, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=L.PAD, pady=(8, L.PAD))
        self.words = L.label(footer, "", 12, T.MUTED, height=16)         # packed first: never squeezed out
        self.words.pack(side="right")
        L.label(footer, "A space for your thoughts, just as they are. Only you can read your notes.", 12,
                T.MUTED, height=16).pack(side="left")
        self.text.pack(fill="both", expand=True, padx=L.PAD - 6, pady=(8, 0))
        self._style_tags()
        for key, style in (("b", "b"), ("i", "i"), ("u", "u")):          # Ctrl+B / Ctrl+I / Ctrl+U
            for variant in (key, key.upper()):                            # also with Caps Lock on
                self.text.bind(f"<Control-{variant}>", lambda _e=None, st=style: self.toggle_style(st))

        # Grey hint INSIDE the writing area (a Tk text box has no placeholder of its own).
        # It used to be a separate label above the box, so clicking on it put the cursor a
        # line lower. Now it is grey text tagged "hint" inside the box: clicking anywhere in
        # the box removes it and the cursor starts at the top, where the hint was.
        self.hint_showing = False
        self.text.tag_config("hint", foreground=T.resolve(T.MUTED))
        self.text.bind("<FocusIn>", lambda _e=None: self.hide_hint())
        self.text.bind("<FocusOut>", lambda _e=None: self.show_hint())
        self.text.bind("<KeyRelease>", lambda _e=None: self.count_words())

        self.new_note(new_title)                   # also draws "My Notes" (once)

    # ------------------------------------------------------------------ list
    def draw_list(self):
        """Figma note cards: 68 tall, radius 16, 14 px bold title, 11 px line under it."""
        W.clear(self.listing)
        results = self.notes.search(self.search.get())            # linked-list traversal
        if not results:
            L.label(self.listing, "No notes found." if self.search.get() else "Your notes will appear here.",
                    13, T.MUTED).pack(fill="x", pady=(2, 0))
        for entry in results:
            selected = self.current is not None and entry["id"] == self.current["id"]
            tile = ctk.CTkFrame(self.listing, fg_color=T.GREEN if selected else T.BG, corner_radius=16, height=68)
            tile.pack(fill="x", pady=(0, 12))
            tile.pack_propagate(False)
            title = ("★ " if entry["bookmarked"] else "") + entry["title"]
            L.label(tile, title if len(title) <= 26 else title[:25] + "…", 14, T.TEXT, "bold", 19).pack(
                fill="x", padx=14, pady=(14, 0))
            preview = entry["body"].replace("\n", " ").strip()
            preview = (preview[:20] + "…") if len(preview) > 20 else (preview or "Empty note")
            L.label(tile, f"{to_display_date(entry['updated_at'][:10])} · {preview}", 11, T.MUTED, height=15).pack(
                fill="x", padx=14, pady=(6, 0))
            W.make_clickable(tile, lambda e=entry: self.open(e))

    # ---------------------------------------------------------------- editor
    HINT = "Start wherever your mind takes you…"

    def note_text(self):
        """The note's text as typed (never the grey hint)."""
        return "" if self.hint_showing else self.text.get("1.0", "end")

    def set_note_text(self, value, formatting=None):
        self.hint_showing = False
        self.text.delete("1.0", "end")
        if value:
            self.text.insert("1.0", value)
            self.apply_formatting(formatting or rich_text.empty())
        self.show_hint()
        self.count_words()
        self._reset_undo()                     # undo can't go back into the previous note

    def show_hint(self):
        """Put the grey hint in the box - only if it is empty and the user isn't typing in it."""
        if self.hint_showing or self.text.get("1.0", "end").strip():
            return
        try:
            typing_here = self.focus_get() is getattr(self.text, "_textbox", self.text)
        except (KeyError, AttributeError):          # focus is in a closed pop-up
            typing_here = False
        if not typing_here:
            self.text.insert("1.0", self.HINT, "hint")
            self.hint_showing = True
            self._reset_undo()                 # the hint is not something to undo

    def hide_hint(self):
        """The user clicked into the box: remove the hint, cursor at the very start."""
        if self.hint_showing:
            self.hint_showing = False
            self.text.delete("1.0", "end")
            self.text.mark_set("insert", "1.0")
            self._reset_undo()

    # ------------------------------------------------------------ formatting
    STYLES = ("b", "i", "u")

    def _tk(self):
        """The real tk.Text inside the CTkTextbox (None in the test stub)."""
        return getattr(self.text, "_textbox", None)

    def _style_tags(self):
        """
        Fonts for the b / i / bi tags. CTkTextbox refuses font= on tag_config
        (it rescales its own font), so the tags are set on the inner tk.Text with
        the same pixel size CustomTkinter uses for the box (negative = pixels).
        """
        text = self._tk()
        if text is None:
            return
        size = -round(T.readable(15) * T.scale(self))
        regular, _ = T.face(False, "normal")
        bold, bold_weight = T.face(False, "bold")
        text.tag_configure("b", font=(bold, size, bold_weight))
        text.tag_configure("i", font=(regular, size, "normal", "italic"))
        text.tag_configure("bi", font=(bold, size, bold_weight, "italic"))
        text.tag_configure("u", underline=True)
        text.tag_raise("bi")                    # where bold and italic overlap, bold-italic wins

    def _offset(self, index):
        """Tk index ('3.12') -> number of characters from the start of the text."""
        count = self._tk().count("1.0", index, "chars")
        if not count:
            return 0
        return int(count[0]) if isinstance(count, tuple) else int(count)

    def read_formatting(self):
        """The tags in the box as character ranges {"b": [[start, end], ...], ...}."""
        text = self._tk()
        if text is None or self.hint_showing:
            return rich_text.empty()
        result = {}
        for style in self.STYLES:
            marks = text.tag_ranges(style)            # (start1, end1, start2, end2, ...)
            result[style] = rich_text.normalise(
                [[self._offset(str(marks[i])), self._offset(str(marks[i + 1]))] for i in range(0, len(marks), 2)])
        return result

    def apply_formatting(self, formatting):
        """Character ranges -> tags (and the extra 'bi' tag where bold and italic overlap)."""
        text = self._tk()
        if text is None:
            return
        for tag in (*self.STYLES, "bi"):
            text.tag_remove(tag, "1.0", "end")
        for style in self.STYLES:
            for start, end in formatting.get(style) or []:
                text.tag_add(style, f"1.0 + {start} chars", f"1.0 + {end} chars")
        for start, end in rich_text.overlap(formatting.get("b"), formatting.get("i")):
            text.tag_add("bi", f"1.0 + {start} chars", f"1.0 + {end} chars")

    def toggle_style(self, style):
        """B / I / U: add the style to the selected text, or remove it if it is all styled already."""
        text = self._tk()
        if text is None or self.hint_showing:
            return "break"
        selection = text.tag_ranges("sel")
        if not selection:
            W.info("Formatting", "Select some text first, then press B, I or U.", self)
            return "break"
        start, end = self._offset(str(selection[0])), self._offset(str(selection[1]))
        formatting = self.read_formatting()
        formatting[style] = rich_text.toggle(formatting[style], start, end)
        self.apply_formatting(formatting)
        self.text.focus_set()
        return "break"                           # stop Tk's own Ctrl+B / Ctrl+I key actions

    # ------------------------------------------------------------ undo / redo
    def _reset_undo(self):
        text = self._tk()
        if text is not None:
            text.edit_reset()

    def undo(self):
        self._undo_redo("edit_undo")

    def redo(self):
        self._undo_redo("edit_redo")

    def _undo_redo(self, action):
        text = self._tk()
        if text is None or self.hint_showing:
            return
        try:
            getattr(text, action)()
        except Exception:                        # noqa: BLE001 - Tk: "nothing to undo"
            return
        self.count_words()

    def keep_state(self):
        """Before a rebuild (maximise / light-dark): which note is open and its formatting."""
        return {"current_id": self.current["id"] if self.current else None,
                "formatting": self.read_formatting()}

    def restore_state(self, state):
        """
        After the rebuild: the same note stays open (so Save updates it rather than
        creating a copy) and the bold / italic / underline come back.
        """
        if state.get("current_id") is not None:
            entry = self.notes.find(state["current_id"])
            if entry is not None:
                self.current = entry
                self.delete_button.configure(state="normal")
                self.draw_list()
        self.apply_formatting(state.get("formatting") or rich_text.empty())

    def after_inputs_restored(self):
        """After a rebuild (maximise / light-dark) put back the typed text without the hint."""
        self.hint_showing = False
        if not self.text.get("1.0", "end").strip():
            self.show_hint()
        self.count_words()

    def new_note(self, title=""):
        self.current = None
        W.reset_entry(self.title, title)            # keeps the grey "Title" placeholder
        self.set_note_text("")
        self.bookmark.deselect()
        self.delete_button.configure(state="disabled")
        if hasattr(self, "listing"):
            self.draw_list()

    def open(self, entry):
        self.current = entry
        W.reset_entry(self.title, entry["title"])
        self.set_note_text(entry["body"], entry.get("formatting"))
        if entry["bookmarked"]:
            self.bookmark.select()
        else:
            self.bookmark.deselect()
        self.delete_button.configure(state="normal")
        self.draw_list()

    def count_words(self):
        words = len(self.note_text().split())
        self.words.configure(text=f"{words} word{'s' if words != 1 else ''}")

    def save(self):
        title, body = self.title.get(), self.note_text()
        bookmarked = bool(self.bookmark.get())
        formatting = self.read_formatting()
        try:
            if self.current is None:
                entry = self.s.journal.create(self.session, title, body, bookmarked, formatting)
                self.notes.insert_sorted(entry)                    # linked-list insertion
            else:
                entry = self.s.journal.update(self.session, self.current["id"], title, body, bookmarked,
                                              formatting)
                self.notes.replace(entry)                          # delete + insert -> moves to top
        except ValidationError as problem:
            W.error("Can't save yet", problem.first_message, self)
            return
        self.open(entry)                                           # shows it as selected in "My Notes"

    def delete(self):
        if self.current is None:
            return
        if W.confirm("Delete note", f"Delete '{self.current['title']}'? This cannot be undone.", self):
            self.s.journal.delete(self.session, self.current["id"])
            self.notes.delete(self.current["id"])                   # linked-list deletion
            self.new_note()
