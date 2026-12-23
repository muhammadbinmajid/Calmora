"""
chat_service.py - TheraBot: conversations, history, and the Landbot connection
==============================================================================

FEATURE: AI Therapist Chatbot / TheraBot   (Figma: "TheraBot - Here to listen")
A-LEVEL CONCEPTS: parameterised web-service API, JSON parsing, exceptions,
                  asynchronous events (worker thread + webhook thread + event queue)

THE ROUTE A MESSAGE TAKES (Landbot APIchat - handover section 4, Option B)

    GUI thread                    worker thread               webhook thread
    ----------                    -------------               --------------
    send_message():
      save the user's message
      start worker  ------------> client.send(token, text)
                                  (POST /send/{token}/)
                                                              Landbot POSTs the reply
                                                              -> parse_webhook()
                                                              -> events.put(ChatEvent)
    poll_events() every 300 ms
      <------------------------------------------------------- (thread-safe queue)
      find the chat by its token, save the reply (duplicates ignored), show it

    sqlite3 connections may only be used by the thread that created them, so
    ONLY the GUI thread touches the database. The other two threads just do
    HTTP and put ChatEvents on the queue.

EACH CHAT = ONE LANDBOT CUSTOMER
    new_thread() gives every thread a random customer token
    (chat_threads.external_conversation_id). Landbot creates a "customer" the
    first time it sees a token, and its replies carry the token back, which is
    how a reply finds the right thread. No names or other personal details are
    sent to Landbot - only the message text.

WHEN LANDBOT IS NOT SET UP (no LANDBOT_TOKEN)
    OfflineProvider is used. It NEVER invents therapeutic advice; it only says
    TheraBot isn't connected and points to human help.

SAFETY CHECK (FR09 / C3) - before anything is sent
    Every TYPED message goes through safety.assess() first (a clicked choice
    button is one of the bot's own options and goes to the guided flow). A concerning
    message is NOT sent to Landbot (the guided bot would treat it as ordinary
    chat). Instead a support message is saved in the chat (kind 'safety_urgent'
    or 'safety_concern') and the page shows Emergency help under it. An URGENT
    message also raises a SUPPORT FLAG: a priority request at the front of the
    staff follow-up queue (help_requests, source 'therabot'). Staff see that a
    flag was raised, never the words of the chat. See core/safety.py.

FAILURES (handover section 4, step 6) -> each gives a polite system message + help route
    no internet / timeout / Landbot 5xx  -> retried twice, then "couldn't be reached"
    invalid token (401/403)              -> "TheraBot isn't set up correctly"
    request refused (4xx)                -> "couldn't send that message"
    no reply within REPLY_WAIT_SECONDS   -> "TheraBot hasn't replied yet"
    malformed / empty webhook body       -> ignored (see landbot.parse_webhook)
    the same reply delivered twice       -> stored once (UNIQUE external_id)
"""

import json
import queue
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import timedelta

from calmora import config
from calmora.core.landbot import (LandbotAuthError, LandbotClient, LandbotError, LandbotRequestError,
                                  WebhookServer)
from calmora.core import safety
from calmora.core.permissions import NotFound, ValidationError, require
from calmora.core.services import BaseService

MESSAGE_MAX = 1000
STARTERS = ("I'd like to reflect on my day", "Share a calming tip", "I want to talk to someone")
HELP_TEXT = ("If you need to talk to a person, use 'Talk to a person' or open Emergency Assistance. "
             "If you are in immediate danger, contact your local emergency number now.")


@dataclass
class ChatEvent:
    """
    Something that happened on another thread, delivered to the GUI thread.
        thread_id      known for replies/errors from our own worker
        customer_token known for replies from the webhook (thread found later, on the GUI thread)
    """
    kind: str                      # 'reply' or 'error'
    body: str
    thread_id: int = None
    customer_token: str = None
    external_id: str = None        # dedupe key, stored in chat_messages.external_id
    buttons_json: str = None       # {"label": "payload", ...} for a reply that offers choices
    order: float = 0.0             # Landbot's timestamp - puts a burst of replies back in order


def new_customer_token():
    """A random, unguessable id for one chat's Landbot customer (32 hex characters)."""
    return secrets.token_hex(16)


# ---------------------------------------------------------------------------
# Providers - the "plug" where the chatbot connects
#     send(customer_token, text) -> list of (body, external_id) replies available
#     IMMEDIATELY (Landbot: none - its replies come through the webhook)
# ---------------------------------------------------------------------------
class OfflineProvider:
    """Used when Landbot is not configured. Gives an honest status message only."""
    name = "offline"
    connected = False

    def send(self, customer_token, text, payload=None):
        return [("TheraBot isn't connected yet, so I can't reply right now. " + HELP_TEXT, None)]


class LandbotProvider:
    """Landbot APIchat: sends with LandbotClient; replies arrive at the WebhookServer."""
    name = "landbot"
    connected = True

    def __init__(self, client):
        self.client = client

    def send(self, customer_token, text, payload=None):
        self.client.send(customer_token, text, payload)
        return []


def default_provider():
    if config.LANDBOT_TOKEN:
        return LandbotProvider(LandbotClient(config.LANDBOT_TOKEN, config.LANDBOT_API_URL,
                                             timeout=config.HTTP_TIMEOUT_SECONDS))
    return OfflineProvider()


# ---------------------------------------------------------------------------
# The service
# ---------------------------------------------------------------------------
class ChatService(BaseService):

    def __init__(self, db, clock=None, provider=None):
        super().__init__(db, clock)
        self.provider = provider or default_provider()
        self.events = queue.Queue()          # thread-safe FIFO between the other threads and the GUI
        self.webhook = None
        self.webhook_problem = None          # why the webhook isn't running (shown on the page)
        self.waiting = {}                    # thread_id -> time we started waiting for a Landbot reply
        # Webhook replies held back briefly so a burst can be sorted (see poll_events).
        self.held = []                       # list of (arrival time, ChatEvent)
        self.settle_seconds = config.LANDBOT_SETTLE_SECONDS
        self.monotonic = time.monotonic      # a clock that never jumps (replaceable in tests)

    @property
    def share_url(self):
        return config.LANDBOT_SHARE_URL

    # ----------------------------------------------------------- webhook
    def start_webhook(self, secret=None, host=None, port=None):
        """
        Start receiving Landbot replies (only when Landbot is the provider).
        Returns True if the webhook is running. Problems are kept in
        self.webhook_problem instead of crashing the app.
        """
        if getattr(self.provider, "name", "") != "landbot" or self.webhook is not None:
            return self.webhook is not None
        secret = secret or config.LANDBOT_WEBHOOK_SECRET
        try:
            self.webhook = WebhookServer(secret, self._webhook_message,
                                         host or config.LANDBOT_WEBHOOK_HOST,
                                         config.LANDBOT_WEBHOOK_PORT if port is None else port)
            self.webhook.start()
            self.webhook_problem = None
            return True
        except ValueError as problem:               # missing / too short secret
            self.webhook_problem = str(problem)
        except OSError as problem:                  # e.g. the port is already in use
            self.webhook_problem = f"The webhook could not start ({problem.strerror or problem})."
        self.webhook = None
        return False

    def stop_webhook(self):
        if self.webhook:
            self.webhook.stop()
            self.webhook = None

    def _webhook_message(self, message):
        """Runs on the WEBHOOK thread: queue only, no database."""
        body = message.text
        buttons_json = None
        if message.buttons:                          # a Landbot "dialog": show its choices too
            body = (body + "\n" if body else "") + "Options: " + "  ·  ".join(message.buttons)
            # remember which payload belongs to which label, to send back on a click
            buttons_json = json.dumps(dict(zip(message.buttons, message.payloads or [""] * len(message.buttons))))
        try:
            order = float(message.timestamp)
        except (TypeError, ValueError):
            order = 0.0
        self.events.put(ChatEvent("reply", body, customer_token=message.customer_token,
                                  external_id=message.dedupe_key(), buttons_json=buttons_json, order=order))

    @property
    def status(self):
        """(text, ok) for the TheraBot page header."""
        if getattr(self.provider, "name", "") != "landbot":
            return "Offline · Landbot not connected yet", False
        if self.webhook is None:
            return f"Landbot set up, but replies can't arrive: {self.webhook_problem or 'webhook not started'}", False
        return "Connected to Landbot", True

    def _own_thread(self, session, thread_id):
        row = self.db.query_one("SELECT * FROM chat_threads WHERE id = ? AND user_id = ?",
                                (thread_id, session.user_id))
        if row is None:
            raise NotFound("Conversation not found.")
        return dict(row)

    # ----------------------------------------------------------- threads
    def new_thread(self, session):
        require(session, "chat.use")
        return self.db.execute(
            "INSERT INTO chat_threads (user_id, title, external_conversation_id, created_at) "
            "VALUES (?, 'New chat', ?, ?)",
            (session.user_id, new_customer_token(), self.now_text())).lastrowid

    def list_threads(self, session, search=""):
        """The user's conversations, newest first; search matches the title or any message."""
        require(session, "chat.use")
        term = f"%{(search or '').strip()}%"
        return [dict(r) for r in self.db.query(
            """SELECT t.id, t.title, t.created_at, COUNT(m.id) AS messages
               FROM chat_threads t LEFT JOIN chat_messages m ON m.thread_id = t.id
               WHERE t.user_id = ? AND (t.title LIKE ? OR t.id IN (
                     SELECT thread_id FROM chat_messages WHERE body LIKE ?))
               GROUP BY t.id ORDER BY t.created_at DESC, t.id DESC""",
            (session.user_id, term, term))]

    def messages(self, session, thread_id):
        require(session, "chat.use")
        self._own_thread(session, thread_id)
        return [dict(r) for r in self.db.query(
            "SELECT * FROM chat_messages WHERE thread_id = ? ORDER BY sent_at, id", (thread_id,))]

    def delete_thread(self, session, thread_id):
        require(session, "chat.use")
        self._own_thread(session, thread_id)
        self.db.execute("DELETE FROM chat_threads WHERE id = ? AND user_id = ?", (thread_id, session.user_id))

    # ----------------------------------------------------------- messages
    def send_message(self, session, thread_id, text, background=True):
        """
        Save the user's message, run the safety check, then (if it is an ordinary
        message) send it to the chatbot on a worker thread. background=False runs
        the worker immediately (used by tests).
        Returns the SafetyCheck, so the page knows whether support was shown.
        """
        require(session, "chat.use")
        thread = self._own_thread(session, thread_id)
        text = (text or "").strip()
        if not text:
            raise ValidationError({"message": "Please write a message first."})
        if len(text) > MESSAGE_MAX:
            raise ValidationError({"message": f"Messages must be {MESSAGE_MAX} characters or fewer."})
        token = thread["external_conversation_id"]
        with self.db.conn:
            self.db.conn.execute(
                "INSERT INTO chat_messages (thread_id, sender, body, sent_at) VALUES (?, 'user', ?, ?)",
                (thread_id, text, self.now_text()))
            if thread["title"] == "New chat":                     # name the chat after its first message
                self.db.conn.execute("UPDATE chat_threads SET title = ? WHERE id = ?",
                                     (text[:40] + ("..." if len(text) > 40 else ""), thread_id))
            if not token:                                         # a chat saved before tokens existed
                token = new_customer_token()
                self.db.conn.execute("UPDATE chat_threads SET external_conversation_id = ? WHERE id = ?",
                                     (token, thread_id))
        # A CLICKED choice (it has a Landbot payload) is one of TheraBot's own options,
        # e.g. "Overwhelmed" under "How are you feeling?" - the guided flow handles it,
        # with its own help route. Only TYPED text goes through the safety check.
        payload = self.button_payload(thread_id, text)
        check = safety.assess(text) if payload is None else safety.SafetyCheck()
        if check.flagged:
            self._support_flow(session, thread_id, check)
            return check                                          # NOT sent to Landbot
        if getattr(self.provider, "name", "") == "landbot":
            self.waiting[thread_id] = self.clock()                # a reply should arrive via the webhook
        if background:
            threading.Thread(target=self._worker, args=(thread_id, token, text, payload), daemon=True).start()
        else:
            self._worker(thread_id, token, text, payload)
        return check

    # ------------------------------------------------------ safety support flow
    def _support_flow(self, session, thread_id, check):
        """
        The defined support flow (see safety.py): save TheraBot's support message
        in the chat and, for an URGENT message, raise a support flag for staff.
        Runs on the GUI thread, so it may use the database.
        """
        with self.db.conn:
            self.db.conn.execute(
                "INSERT INTO chat_messages (thread_id, sender, body, kind, sent_at) VALUES (?, 'system', ?, ?, ?)",
                (thread_id, check.reply, f"safety_{check.level}", self.now_text()))
            if check.level == safety.URGENT:
                self._raise_flag(session.user_id, safety.FLAG_MESSAGE, priority=1)

    def _raise_flag(self, user_id, message, priority):
        """
        Put a TheraBot request in the staff follow-up queue - unless this person
        already has one that nobody has finished yet (one open flag is enough;
        twenty identical ones would bury everyone else's requests).
        """
        open_flag = self.db.conn.execute(
            "SELECT 1 FROM help_requests WHERE user_id = ? AND source = 'therabot' AND done_at IS NULL "
            "AND priority >= ?", (user_id, priority)).fetchone()
        if open_flag:
            return False
        self.db.conn.execute(
            "INSERT INTO help_requests (user_id, message, created_at, source, priority) "
            "VALUES (?, ?, ?, 'therabot', ?)", (user_id, message, self.now_text(), priority))
        return True

    def ask_for_contact(self, session, thread_id):
        """
        'Ask someone to contact me' under a support message: the person CHOOSES to
        let the support team know. Returns False if they already have an open request.
        """
        require(session, "chat.use")
        require(session, "help.request")
        self._own_thread(session, thread_id)
        with self.db.conn:
            return self._raise_flag(session.user_id, safety.CONSENT_MESSAGE, priority=0)

    def button_payload(self, thread_id, text):
        """
        If the text is one of the choices TheraBot offered last, the payload of that
        button (read on the GUI thread, from the saved message), else None.
        """
        row = self.db.query_one(
            "SELECT buttons_json FROM chat_messages WHERE thread_id = ? AND sender = 'bot' "
            "AND buttons_json IS NOT NULL ORDER BY id DESC LIMIT 1", (thread_id,))
        if row is None:
            return None
        try:
            return json.loads(row["buttons_json"]).get(text) or None
        except (ValueError, AttributeError):
            return None

    def _worker(self, thread_id, token, text, payload=None):
        """Runs on the WORKER thread: call the provider and post events. No database access here."""
        try:
            # the payload is only passed when there is one (a clicked choice)
            replies = self.provider.send(token, text, payload) if payload else self.provider.send(token, text)
            for body, external_id in replies:
                self.events.put(ChatEvent("reply", body, thread_id=thread_id, external_id=external_id))
        except LandbotAuthError as error:
            print(f"[TheraBot] {error}")       # full detail for the developer, in the terminal
            self._fail(thread_id, "TheraBot isn't set up correctly (its Landbot token was rejected). ")
        except LandbotRequestError as error:
            print(f"[TheraBot] {error}")
            self._fail(thread_id, "TheraBot couldn't accept that message. ")
        except (LandbotError, ConnectionError, TimeoutError, OSError) as error:
            self._fail(thread_id, f"TheraBot couldn't be reached ({error.__class__.__name__}). ")
        except Exception:                      # never let a provider bug crash the app
            self._fail(thread_id, "Something went wrong with TheraBot. ")

    def _fail(self, thread_id, reason):
        self.events.put(ChatEvent("error", reason + HELP_TEXT, thread_id=thread_id))

    def poll_events(self):
        """
        Called on the GUI thread (via window.after). Saves waiting replies and
        returns them as message dicts.
            * a webhook reply is matched to its thread by the customer token
              (unknown tokens are dropped - they don't belong to any chat here)
            * a duplicate delivery hits the UNIQUE external_id and is skipped
            * a chat still waiting after REPLY_WAIT_SECONDS gets one polite notice
        """
        delivered = []
        ready = []
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event.customer_token is not None and self.settle_seconds > 0:
                self.held.append((self.monotonic(), event))     # a webhook reply: hold it for a moment
            else:
                ready.append(event)
        ready += self._release_held()

        for event in ready:
            thread_id = event.thread_id
            if thread_id is None:
                row = self.db.query_one("SELECT id FROM chat_threads WHERE external_conversation_id = ?",
                                        (event.customer_token,))
                if row is None:
                    continue
                thread_id = row["id"]
            self.waiting.pop(thread_id, None)
            sender = "bot" if event.kind == "reply" else "system"
            try:
                message_id = self.db.execute(
                    "INSERT INTO chat_messages (thread_id, sender, body, external_id, buttons_json, sent_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (thread_id, sender, event.body, event.external_id or None, event.buttons_json,
                     self.now_text())).lastrowid
            except Exception:                   # duplicate delivery, or the thread was deleted meanwhile
                continue
            delivered.append({"id": message_id, "thread_id": thread_id, "sender": sender, "body": event.body})

        limit = timedelta(seconds=config.LANDBOT_REPLY_WAIT_SECONDS)
        for thread_id, since in list(self.waiting.items()):
            if self.clock() - since >= limit:
                del self.waiting[thread_id]
                self._fail(thread_id, "TheraBot hasn't replied yet. ")
                delivered += self.poll_events()          # deliver that notice now
        return delivered

    def _release_held(self):
        """
        Landbot sends the bubbles of one reply (welcome, disclaimer, question with
        buttons) as separate webhook calls, handled on separate threads, so they
        can reach the queue in the wrong order. A chat's held replies are released
        only once no new one has arrived for settle_seconds, then sorted by
        Landbot's own timestamp (sorted() is stable, so ties keep arrival order).
        """
        if not self.held:
            return []
        now = self.monotonic()
        latest = {}                                       # customer token -> newest arrival
        for arrived, event in self.held:
            latest[event.customer_token] = max(arrived, latest.get(event.customer_token, arrived))
        settled = lambda event: now - latest[event.customer_token] >= self.settle_seconds
        released = [event for _arrived, event in self.held if settled(event)]
        self.held = [(arrived, event) for arrived, event in self.held if not settled(event)]
        return sorted(released, key=lambda event: event.order)
