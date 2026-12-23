"""
landbot.py - Landbot APIchat connection for TheraBot (no GUI, no database)
==========================================================================

FEATURE: TheraBot (handover section 4, Option B - native chat through APIchat)
A-LEVEL CONCEPTS: parameterised web-service requests, JSON parsing,
                  exceptions + retry logic, a threaded HTTP server, hashing
                  (secret comparison), asynchronous events

HOW APICHAT WORKS (from Landbot's developer docs, dev.landbot.io)
    You build TheraBot's conversation in Landbot. This code is the "middleware":

        Calmora --POST /send/{customer_token}/-->  Landbot  (user's message)
        Calmora <--POST to our webhook URL--------  Landbot  (TheraBot's reply)

    * customer_token: WE choose it. Sending to a new token creates a new Landbot
      "customer", so each Calmora chat thread gets its own random token and its
      own Landbot conversation.
    * The send request returns 201 + the customer - NOT the bot's reply. The
      reply arrives later at the webhook (the handover warns about this too).
    * Webhook body (one message per delivery, never batched):
          {"messages": [{"type": "text", "timestamp": 1718000000, "message": "Hi!"}],
           "customer": {"id": 42, "token": "<our customer_token>", ...},
           "channel": {...}, "agent": {"id": 1, "type": "bot"}}
    * Landbot sends NO authentication header, so the webhook URL contains a
      long random secret:  https://<public address>/landbot/<secret>
    * Any non-2xx answer is retried by Landbot (about 5, 10, 15, 20, 25 s later)
      and there is no message id, so a retry is recognised by
      customer token + timestamp (+ text) -> dedupe_key().

WHAT IS IN THIS FILE
    LandbotClient        send a message (timeouts, retries, clear error types)
    parse_webhook()      JSON body -> list of BotMessage (bad input is skipped, never crashes)
    WebhookServer        tiny HTTP server (standard library) that receives the replies
"""

import hashlib
import hmac
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY_BYTES = 64_000          # a webhook body bigger than this is refused (413)
RETRY_DELAYS = (0.5, 1.5)        # seconds to wait before the 2nd and 3rd attempt


# ---------------------------------------------------------------------------
# Errors - each one leads to a different, honest message in the chat
# ---------------------------------------------------------------------------
class LandbotError(ConnectionError):
    """Base class: TheraBot could not be reached or used."""


class LandbotAuthError(LandbotError):
    """401/403: the channel token is wrong. Retrying would not help."""


USER_AGENT = "Calmora/1.0 (desktop wellbeing app; TheraBot)"


def _error_text(error):
    """The body of an HTTP error answer, as short plain text (for the error log)."""
    try:
        return " ".join(error.read().decode("utf-8", "replace").split())[:500]
    except Exception:                                   # noqa: BLE001 - only for a message
        return ""


def _looks_like_firewall(text):
    """A Cloudflare block page rather than Landbot's own answer about the token."""
    lowered = text.lower()
    return any(sign in lowered for sign in ("cloudflare", "error code: 1010", "access denied", "<html"))


class LandbotRequestError(LandbotError):
    """422 or another 4xx: Landbot refused this request (e.g. invalid body). Not retried."""


class LandbotUnavailable(LandbotError):
    """Timeout, no internet, or a 5xx from Landbot - still failing after the retries."""


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------
class LandbotClient:
    """
    Sends the user's messages to Landbot APIchat.

        client = LandbotClient(token, "https://chat.landbot.io/v1")
        client.send("a1b2c3...", "I'd like to reflect on my day")

    The request is PARAMETERISED: the customer token goes into the URL (escaped
    with urllib.parse.quote), the token into the Authorization header, and the
    text into a JSON body built with json.dumps - never by gluing strings.

    RETRY LOGIC
        attempt = 1
        LOOP
            send the request
            IF status 200/201            -> return the JSON reply
            IF status 401/403            -> raise LandbotAuthError     (wrong token: stop)
            IF other 4xx                 -> raise LandbotRequestError  (bad request: stop)
            IF 5xx / timeout / no network:
                IF attempt <= len(RETRY_DELAYS): wait, attempt += 1, try again
                ELSE raise LandbotUnavailable
    """

    def __init__(self, token, base_url="https://chat.landbot.io/v1", timeout=10, opener=None,
                 sleep=time.sleep, retry_delays=RETRY_DELAYS):
        if not token:
            raise ValueError("A Landbot channel token is required.")
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.opener = opener or urllib.request.build_opener()      # tests pass a no-proxy opener
        self.sleep = sleep
        self.retry_delays = retry_delays

    def build_request(self, customer_token, text, payload=None):
        """
        The parameterised POST request (split out so it can be inspected in tests).
        payload: when the user clicked one of TheraBot's choice buttons, the
        button's payload (e.g. "$0") goes with the text, so Landbot follows that
        button's arrow. Without it Landbot treats the label as typed text and
        takes the "Any of the above" exit.
        """
        url = f"{self.base_url}/send/{urllib.parse.quote(customer_token, safe='')}/"
        # No name or other personal details are sent - only the message itself.
        message = {"type": "text", "message": text}
        if payload:
            message["payload"] = payload
        body = json.dumps({"message": message}).encode("utf-8")
        return urllib.request.Request(url, data=body, method="POST", headers={
            "Authorization": f"Token {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            # Python's default "Python-urllib/3.x" is blocked by the firewall in
            # front of Landbot (it answered 403, which looked like a bad token,
            # while the same request from curl worked). Name the app instead.
            "User-Agent": USER_AGENT,
        })

    def send(self, customer_token, text, payload=None):
        """POST the message. Returns Landbot's JSON answer (the customer record)."""
        if not customer_token:
            raise ValueError("Every chat needs a customer token.")
        attempt = 0
        while True:
            try:
                with self.opener.open(self.build_request(customer_token, text, payload),
                                      timeout=self.timeout) as response:
                    raw = response.read()
                try:
                    return json.loads(raw or b"{}")
                except json.JSONDecodeError:
                    return {}                               # accepted, but no readable body - fine
            except urllib.error.HTTPError as error:         # Landbot answered with an error status
                detail = _error_text(error)
                if error.code == 403 and _looks_like_firewall(detail):
                    # Blocked before Landbot even read the token - not a token problem.
                    raise LandbotRequestError("Landbot's firewall blocked the request "
                                              f"(status 403): {detail[:160]}") from error
                if error.code in (401, 403):
                    raise LandbotAuthError(f"The Landbot token was rejected (status {error.code}): "
                                           f"{detail[:160]}") from error
                if 400 <= error.code < 500:
                    raise LandbotRequestError(f"Landbot refused the message (status {error.code}).") from error
                problem = f"Landbot had a problem (status {error.code})"
            except (urllib.error.URLError, TimeoutError, OSError) as error:   # no answer at all
                problem = f"Landbot could not be reached ({error.__class__.__name__})"
            if attempt >= len(self.retry_delays):
                raise LandbotUnavailable(problem + ".")
            self.sleep(self.retry_delays[attempt])
            attempt += 1


# ---------------------------------------------------------------------------
# Receiving: JSON parsing
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class BotMessage:
    """One message from TheraBot, taken out of a webhook body."""
    customer_token: str          # which Calmora chat thread it belongs to
    text: str
    timestamp: str
    buttons: tuple = field(default=())      # quick replies offered by a "dialog" block
    payloads: tuple = field(default=())     # one per button, e.g. ("$0", "$1") - sent back on a click

    def dedupe_key(self):
        """
        Landbot retries failed deliveries and gives no message id, so a retry is
        recognised by token + timestamp + text. Hashed (SHA-256) to a fixed-length
        key that is stored in chat_messages.external_id (a UNIQUE column).
        """
        raw = f"{self.customer_token}|{self.timestamp}|{self.text}".encode("utf-8")
        return "lb:" + hashlib.sha256(raw).hexdigest()[:32]


def _button_text(button):
    """A dialog button may be a plain string or an object - take its label either way."""
    if isinstance(button, str):
        return button.strip()
    if isinstance(button, dict):
        for key in ("text", "title", "label", "message"):
            if isinstance(button.get(key), str) and button[key].strip():
                return button[key].strip()
    return ""


def parse_webhook(payload):
    """
    Turn a webhook body (bytes, text or an already-decoded dict) into a list of
    BotMessage. Anything unexpected is SKIPPED, never raised, because a crash
    here would make Landbot keep retrying the same bad delivery.

    Accepted message types: "text", and "dialog" (text + quick-reply buttons).
    Images and other types are ignored.
    """
    if isinstance(payload, (bytes, bytearray)):
        try:
            payload = payload.decode("utf-8")
        except UnicodeDecodeError:
            return []
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return []
    if not isinstance(payload, dict):
        return []
    customer = payload.get("customer")
    if not isinstance(customer, dict) or not str(customer.get("token") or "").strip():
        return []                                      # can't tell which chat it belongs to
    token = str(customer["token"]).strip()
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return []
    parsed = []
    for message in messages:
        if not isinstance(message, dict) or message.get("type") not in ("text", "dialog"):
            continue
        # A "dialog" (Landbot Buttons block) has its question in "title";
        # a plain "text" message has it in "message".
        text = str(message.get("message") or message.get("title") or "").strip()
        raw_buttons = message.get("buttons") or []
        raw_payloads = message.get("payloads") or []
        buttons, payloads = [], []
        for index, raw in enumerate(raw_buttons if isinstance(raw_buttons, list) else []):
            label = _button_text(raw)
            if not label:
                continue
            payload = raw_payloads[index] if isinstance(raw_payloads, list) and index < len(raw_payloads) else ""
            if not payload and isinstance(raw, dict):
                payload = raw.get("payload", "")
            buttons.append(label)
            payloads.append(str(payload or ""))
        if not text and not buttons:
            continue                                   # empty reply - nothing to show
        parsed.append(BotMessage(token, text, str(message.get("timestamp", "")), tuple(buttons), tuple(payloads)))
    return parsed


# ---------------------------------------------------------------------------
# Receiving: the webhook server
# ---------------------------------------------------------------------------
class WebhookServer:
    """
    A small HTTP server (Python standard library) that Landbot posts replies to.

        server = WebhookServer(secret, on_message=callback, port=8765)
        server.start()      # runs on its own background thread
        ...
        server.stop()

    Landbot needs a PUBLIC https address, so on a home computer you run a tunnel
    (e.g. cloudflared or ngrok) that forwards to  http://127.0.0.1:<port>  and give
    Landbot  https://<tunnel address>/landbot/<secret>  as the channel's Hook URL.
    The server only listens on this computer (127.0.0.1) by default.

    on_message(BotMessage) is called on the SERVER thread, so it must only queue
    the message (ChatService puts it on its thread-safe event queue); the GUI
    thread saves it to SQLite later.

    REQUEST RULES (do_POST)
        path != /landbot/<secret>       -> 404 (compared in constant time with hmac)
        body larger than MAX_BODY_BYTES -> 413
        otherwise                       -> 200, then parse; unreadable bodies are ignored
                                           (answering 200 stops Landbot retrying junk)
    """

    def __init__(self, secret, on_message, host="127.0.0.1", port=8765):
        if not secret or len(secret) < 16:
            raise ValueError("The webhook secret must be at least 16 characters.")
        self.secret_path = f"/landbot/{secret}"
        self.on_message = on_message
        self.host, self.port = host, port
        self.httpd = None
        self.thread = None

    def _handler(self):
        server = self                                   # captured by the handler class below

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):                           # health check: "is the webhook running?"
                if self.path.rstrip("/") == "/health":
                    self._answer(200, b"Calmora webhook is running")
                else:
                    self._answer(404, b"Not found")

            def do_POST(self):
                if not hmac.compare_digest(self.path.rstrip("/").encode(), server.secret_path.encode()):
                    self._answer(404, b"Not found")
                    return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = -1
                if length < 0 or length > MAX_BODY_BYTES:
                    self._answer(413, b"Too large")
                    return
                body = self.rfile.read(length)
                self._answer(200, b"ok")                # answer first: Landbot waits at most 60 s
                for message in parse_webhook(body):
                    try:
                        server.on_message(message)
                    except Exception:                   # a callback bug must not kill the server
                        pass

            def _answer(self, status, text):
                self.send_response(status)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(text)))
                self.end_headers()
                self.wfile.write(text)

            def log_message(self, *args):               # keep the command window quiet
                pass

        return Handler

    def start(self):
        """Start listening on a background thread. Returns the port (useful when port=0)."""
        self.httpd = ThreadingHTTPServer((self.host, self.port), self._handler())
        self.port = self.httpd.server_address[1]
        # poll_interval 0.1 s: stop() (on closing the app) returns quickly
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.1},
                                       daemon=True)
        self.thread.start()
        return self.port

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

    @property
    def running(self):
        return self.httpd is not None
