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
    kind: str
    body: str
    thread_id: int = None
    customer_token: str = None
    external_id: str = None
    buttons_json: str = None
    order: float = 0.0


def new_customer_token():
    return secrets.token_hex(16)


class OfflineProvider:
    name = "offline"
    connected = False

    def send(self, customer_token, text, payload=None):
        return [("TheraBot isn't connected yet, so I can't reply right now. " + HELP_TEXT, None)]


class LandbotProvider:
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


class ChatService(BaseService):

    def __init__(self, db, clock=None, provider=None):
        super().__init__(db, clock)
        self.provider = provider or default_provider()
        self.events = queue.Queue()
        self.webhook = None
        self.webhook_problem = None
        self.waiting = {}
        self.held = []
        self.settle_seconds = config.LANDBOT_SETTLE_SECONDS
        self.monotonic = time.monotonic

    @property
    def share_url(self):
        return config.LANDBOT_SHARE_URL

    def start_webhook(self, secret=None, host=None, port=None):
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
        except ValueError as problem:
            self.webhook_problem = str(problem)
        except OSError as problem:
            self.webhook_problem = f"The webhook could not start ({problem.strerror or problem})."
        self.webhook = None
        return False

    def stop_webhook(self):
        if self.webhook:
            self.webhook.stop()
            self.webhook = None

    def _webhook_message(self, message):
        body = message.text
        buttons_json = None
        if message.buttons:
            body = (body + "\n" if body else "") + "Options: " + "  ·  ".join(message.buttons)
            buttons_json = json.dumps(dict(zip(message.buttons, message.payloads or [""] * len(message.buttons))))
        try:
            order = float(message.timestamp)
        except (TypeError, ValueError):
            order = 0.0
        self.events.put(ChatEvent("reply", body, customer_token=message.customer_token,
                                  external_id=message.dedupe_key(), buttons_json=buttons_json, order=order))

    @property
    def status(self):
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

    def new_thread(self, session):
        require(session, "chat.use")
        return self.db.execute(
            "INSERT INTO chat_threads (user_id, title, external_conversation_id, created_at) "
            "VALUES (?, 'New chat', ?, ?)",
            (session.user_id, new_customer_token(), self.now_text())).lastrowid

    def list_threads(self, session, search=""):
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

    def send_message(self, session, thread_id, text, background=True):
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
            if thread["title"] == "New chat":
                self.db.conn.execute("UPDATE chat_threads SET title = ? WHERE id = ?",
                                     (text[:40] + ("..." if len(text) > 40 else ""), thread_id))
            if not token:
                token = new_customer_token()
                self.db.conn.execute("UPDATE chat_threads SET external_conversation_id = ? WHERE id = ?",
                                     (token, thread_id))
        payload = self.button_payload(thread_id, text)
        check = safety.assess(text) if payload is None else safety.SafetyCheck()
        if check.flagged:
            self._support_flow(session, thread_id, check)
            return check
        if getattr(self.provider, "name", "") == "landbot":
            self.waiting[thread_id] = self.clock()
        if background:
            threading.Thread(target=self._worker, args=(thread_id, token, text, payload), daemon=True).start()
        else:
            self._worker(thread_id, token, text, payload)
        return check

    def _support_flow(self, session, thread_id, check):
        with self.db.conn:
            self.db.conn.execute(
                "INSERT INTO chat_messages (thread_id, sender, body, kind, sent_at) VALUES (?, 'system', ?, ?, ?)",
                (thread_id, check.reply, f"safety_{check.level}", self.now_text()))
            if check.level == safety.URGENT:
                self._raise_flag(session.user_id, safety.FLAG_MESSAGE, priority=1)

    def _raise_flag(self, user_id, message, priority):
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
        require(session, "chat.use")
        require(session, "help.request")
        self._own_thread(session, thread_id)
        with self.db.conn:
            return self._raise_flag(session.user_id, safety.CONSENT_MESSAGE, priority=0)

    def button_payload(self, thread_id, text):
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
        try:
            replies = self.provider.send(token, text, payload) if payload else self.provider.send(token, text)
            for body, external_id in replies:
                self.events.put(ChatEvent("reply", body, thread_id=thread_id, external_id=external_id))
        except LandbotAuthError as error:
            print(f"[TheraBot] {error}")
            self._fail(thread_id, "TheraBot isn't set up correctly (its Landbot token was rejected). ")
        except LandbotRequestError as error:
            print(f"[TheraBot] {error}")
            self._fail(thread_id, "TheraBot couldn't accept that message. ")
        except (LandbotError, ConnectionError, TimeoutError, OSError) as error:
            self._fail(thread_id, f"TheraBot couldn't be reached ({error.__class__.__name__}). ")
        except Exception:
            self._fail(thread_id, "Something went wrong with TheraBot. ")

    def _fail(self, thread_id, reason):
        self.events.put(ChatEvent("error", reason + HELP_TEXT, thread_id=thread_id))

    def poll_events(self):
        delivered = []
        ready = []
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event.customer_token is not None and self.settle_seconds > 0:
                self.held.append((self.monotonic(), event))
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
            except Exception:
                continue
            delivered.append({"id": message_id, "thread_id": thread_id, "sender": sender, "body": event.body})

        limit = timedelta(seconds=config.LANDBOT_REPLY_WAIT_SECONDS)
        for thread_id, since in list(self.waiting.items()):
            if self.clock() - since >= limit:
                del self.waiting[thread_id]
                self._fail(thread_id, "TheraBot hasn't replied yet. ")
                delivered += self.poll_events()
        return delivered

    def _release_held(self):
        if not self.held:
            return []
        now = self.monotonic()
        latest = {}
        for arrived, event in self.held:
            latest[event.customer_token] = max(arrived, latest.get(event.customer_token, arrived))
        settled = lambda event: now - latest[event.customer_token] >= self.settle_seconds
        released = [event for _arrived, event in self.held if settled(event)]
        self.held = [(arrived, event) for arrived, event in self.held if not settled(event)]
        return sorted(released, key=lambda event: event.order)
