import customtkinter as ctk

from calmora.core.permissions import ValidationError
from calmora.core.security import to_display_date
from calmora.core.services.chat_service import STARTERS
from calmora.gui import theme as T
from calmora.gui import layout as L
from calmora.gui import widgets as W
from calmora.gui.app import BasePage

POLL_MS = 300


class ChatPage(BasePage):
    nav_key = "chat"
    scrollable = False

    def page_title(self):
        return "TheraBot"

    def build(self, thread_id=None):
        self.thread_id = thread_id
        chat = self.s.chat
        row, (left, right) = L.card_row(self.body, (240, 704), None, None, "chat")
        row.pack(fill="both", expand=True)

        L.figma_button(left, "+  New chat", self.new_chat, primary=False).pack(fill="x", padx=L.PAD, pady=(L.PAD, 0))
        L.label(left, "Search chats", 13, T.TEXT, "bold", 17).pack(fill="x", padx=L.PAD, pady=(16, 0))
        self.search = ctk.CTkEntry(left, placeholder_text="Search chats...", height=48, corner_radius=12,
                                   fg_color=T.FIELD, border_width=0, text_color=T.TEXT, font=T.font(14))
        self.search.pack(fill="x", padx=L.PAD, pady=(8, 0))
        self.search.bind("<KeyRelease>", lambda _e=None: self.draw_history())
        L.label(left, "History...", 14, T.MUTED, "bold", 19).pack(fill="x", padx=L.PAD, pady=(16, 0))
        self.history = W.ScrollFrame(left)
        self.history.pack(fill="both", expand=True, padx=(L.PAD, L.PAD - W.ScrollFrame.GUTTER), pady=(10, L.PAD))

        header = ctk.CTkFrame(right, fg_color="transparent")
        header.pack(fill="x", padx=L.PAD, pady=(L.PAD, 0))
        L.label(header, "TheraBot  ·  Here to listen", 20, T.TEXT, "bold", 26).pack(side="left")
        status, ok = chat.status
        L.label(header, status, 12, T.PRIMARY if ok else T.MUTED, wraplength=320).pack(side="right")
        L.label(right, "A guided chatbot, not a therapist or emergency service.", 13, T.MUTED, height=17).pack(
            fill="x", padx=L.PAD, pady=(6, 0))

        buttons = ctk.CTkFrame(right, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", padx=L.PAD, pady=(10, L.PAD))
        self.message = ctk.CTkTextbox(right, height=52, corner_radius=12, fg_color=T.FIELD, border_width=0,
                                      text_color=T.TEXT, font=T.font(14), wrap="word")
        self.message.pack(side="bottom", fill="x", padx=L.PAD, pady=(6, 0))
        self.message.bind("<Return>", self._enter)
        label_row = ctk.CTkFrame(right, fg_color="transparent")
        label_row.pack(side="bottom", fill="x", padx=L.PAD, pady=(10, 0))
        L.label(label_row, "Your message", 13, T.TEXT, "bold", 17).pack(side="left")
        L.label(label_row, "You can pause or start a new conversation at any time.", 12, T.MUTED,
                height=17).pack(side="right")
        self.conversation = W.ScrollFrame(right, fg_color=T.GREEN, corner_radius=24)
        self.conversation.pack(fill="both", expand=True, padx=L.PAD, pady=(10, 0))

        L.figma_button(buttons, "Send message  ↑", self.send).pack(side="left", fill="x", expand=True)
        L.figma_button(buttons, "Talk to a person", lambda: self.app.show("emergency"), primary=False,
                       align="center", tone=T.ROSE, width=170).pack(side="left", padx=(12, 0))
        if chat.share_url:
            L.figma_button(buttons, "Open in browser", lambda: self.app.open_url(chat.share_url), primary=False,
                           align="center", width=160).pack(side="left", padx=(12, 0))

        self.draw_history()
        self.draw_conversation()
        self._poll_id = self.after(POLL_MS, self.poll)

    def draw_history(self):
        W.clear(self.history)
        threads = self.s.chat.list_threads(self.session, self.search.get())
        if not threads:
            L.label(self.history, "Your conversations will appear here.", 14, T.MUTED, wraplength=180).pack(fill="x")
        for thread in threads:
            active = thread["id"] == self.thread_id
            tile = ctk.CTkFrame(self.history, fg_color=T.GREEN if active else T.BG, corner_radius=12)
            tile.pack(fill="x", pady=(0, 8))
            L.label(tile, thread["title"], 13, T.TEXT, "bold", wraplength=150).pack(fill="x", padx=12, pady=(10, 0))
            when = to_display_date(thread["created_at"][:10])
            L.label(tile, f"{when} · {thread['messages']} msg", 11, T.MUTED).pack(fill="x", padx=12, pady=(0, 10))
            W.make_clickable(tile, lambda t=thread["id"]: self.open_thread(t))

    def open_thread(self, thread_id):
        self.thread_id = thread_id
        self.route_kwargs = {"thread_id": thread_id}
        self.draw_history()
        self.draw_conversation()

    def new_chat(self):
        self.open_thread(None)

    def draw_conversation(self):
        W.clear(self.conversation)
        messages = self.s.chat.messages(self.session, self.thread_id) if self.thread_id else []
        if not messages:
            L.label(self.conversation, "Let's start with you.", 28, T.TEXT, "bold", 36).pack(
                fill="x", padx=28, pady=(28, 0))
            L.label(self.conversation, "You don't need the perfect words. What would you like to talk about today?",
                    18, T.TEXT, wraplength=560).pack(fill="x", padx=28, pady=(12, 0))
            L.label(self.conversation, "Try a starting point", 12, T.PRIMARY, "bold", 16).pack(
                fill="x", padx=28, pady=(14, 6))
            for starter in STARTERS:
                W.link_button(self.conversation, starter, lambda s=starter: self.send(s), T.TEXT, 14).pack(
                    anchor="w", padx=34, pady=2)
            return
        for message in messages:
            self.add_bubble(message)
        options = latest_options(messages)
        if options:
            row = ctk.CTkFrame(self.conversation, fg_color="transparent")
            row.pack(anchor="w", padx=10, pady=(0, 6))
            for option in options:
                L.figma_button(row, option, lambda o=option: self.send(o), primary=False, align="center",
                               tone=T.SURFACE, height=38).pack(side="left", padx=(0, 8))

    def add_bubble(self, message):
        mine = message["sender"] == "user"
        tone = T.SURFACE if mine else (T.ROSE if message["sender"] == "system" else T.CREAM)
        text, options = split_options(message["body"]) if message["sender"] == "bot" else (message["body"], [])
        bubble = ctk.CTkFrame(self.conversation, fg_color=tone, corner_radius=14)
        bubble.pack(anchor="e" if mine else "w", padx=10, pady=4)
        W.text(bubble, text or "Choose an option below.", 13, T.TEXT, wraplength=420).pack(padx=14, pady=10)
        kind = message.get("kind") or ""
        if kind.startswith("safety_"):
            row = ctk.CTkFrame(self.conversation, fg_color="transparent")
            row.pack(anchor="w", padx=10, pady=(0, 6))
            L.figma_button(row, "Emergency help", self.app.emergency, align="center", height=38,
                           width=170).pack(side="left", padx=(0, 8))
            if kind == "safety_concern":
                L.figma_button(row, "Ask someone to contact me", self.ask_for_contact, primary=False,
                               align="center", tone=T.SURFACE, height=38, width=230).pack(side="left")
        self.after(50, self._scroll_bottom)

    def ask_for_contact(self):
        if self.thread_id is None:
            return
        added = self.s.chat.ask_for_contact(self.session, self.thread_id)
        W.info("Support team told" if added else "Already on its way",
               "Thank you. Someone from the support team will get in touch with you. "
               "If you feel unsafe before then, press Emergency help." if added else
               "You already have a request with the support team - someone will be in touch. "
               "If you feel unsafe before then, press Emergency help.", self)

    def _scroll_bottom(self):
        try:
            self.conversation.scroll_to_bottom()
        except Exception:
            pass

    def _enter(self, event=None):
        if not (getattr(event, "state", 0) & 0x0001):
            self.send()
            return "break"
        return None

    def send(self, text=None):
        text = text if text is not None else self.message.get("1.0", "end")
        if not text.strip():
            W.error("TheraBot", "Type a message first, or pick a starting point.", self)
            return
        if self.thread_id is None:
            self.thread_id = self.s.chat.new_thread(self.session)
            self.route_kwargs = {"thread_id": self.thread_id}
        try:
            self.s.chat.send_message(self.session, self.thread_id, text)
        except ValidationError as problem:
            W.error("TheraBot", problem.first_message, self)
            return
        self.message.delete("1.0", "end")
        self.draw_conversation()
        self.draw_history()

    def poll(self):
        delivered = self.s.chat.poll_events()
        if any(m["thread_id"] == self.thread_id for m in delivered):
            self.draw_conversation()
            self.draw_history()
        self._poll_id = self.after(POLL_MS, self.poll)

    def destroy(self):
        try:
            self.after_cancel(self._poll_id)
        except (AttributeError, ValueError):
            pass
        super().destroy()


def latest_options(messages):
    for message in reversed(messages):
        if message["sender"] == "user":
            return []
        if message["sender"] == "bot":
            _text, options = split_options(message["body"])
            if options:
                return options
    return []


def split_options(body):
    lines = (body or "").split("\n")
    if lines and lines[-1].startswith("Options: "):
        options = [o.strip() for o in lines[-1][len("Options: "):].split("·") if o.strip()]
        return "\n".join(lines[:-1]).strip(), options
    return body, []
