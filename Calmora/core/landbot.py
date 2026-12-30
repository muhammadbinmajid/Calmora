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

MAX_BODY_BYTES = 64_000
RETRY_DELAYS = (0.5, 1.5)


class LandbotError(ConnectionError):
    pass


class LandbotAuthError(LandbotError):
    pass


USER_AGENT = "Calmora/1.0 (desktop wellbeing app; TheraBot)"


def _error_text(error):
    try:
        return " ".join(error.read().decode("utf-8", "replace").split())[:500]
    except Exception:
        return ""


def _looks_like_firewall(text):
    lowered = text.lower()
    return any(sign in lowered for sign in ("cloudflare", "error code: 1010", "access denied", "<html"))


class LandbotRequestError(LandbotError):
    pass


class LandbotUnavailable(LandbotError):
    pass


class LandbotClient:
    def __init__(self, token, base_url="https://chat.landbot.io/v1", timeout=10, opener=None,
                 sleep=time.sleep, retry_delays=RETRY_DELAYS):
        if not token:
            raise ValueError("A Landbot channel token is required.")
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.opener = opener or urllib.request.build_opener()
        self.sleep = sleep
        self.retry_delays = retry_delays

    def build_request(self, customer_token, text, payload=None):
        url = f"{self.base_url}/send/{urllib.parse.quote(customer_token, safe='')}/"
        message = {"type": "text", "message": text}
        if payload:
            message["payload"] = payload
        body = json.dumps({"message": message}).encode("utf-8")
        return urllib.request.Request(url, data=body, method="POST", headers={
            "Authorization": f"Token {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        })

    def send(self, customer_token, text, payload=None):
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
                    return {}
            except urllib.error.HTTPError as error:
                detail = _error_text(error)
                if error.code == 403 and _looks_like_firewall(detail):
                    raise LandbotRequestError("Landbot's firewall blocked the request "
                                              f"(status 403): {detail[:160]}") from error
                if error.code in (401, 403):
                    raise LandbotAuthError(f"The Landbot token was rejected (status {error.code}): "
                                           f"{detail[:160]}") from error
                if 400 <= error.code < 500:
                    raise LandbotRequestError(f"Landbot refused the message (status {error.code}).") from error
                problem = f"Landbot had a problem (status {error.code})"
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                problem = f"Landbot could not be reached ({error.__class__.__name__})"
            if attempt >= len(self.retry_delays):
                raise LandbotUnavailable(problem + ".")
            self.sleep(self.retry_delays[attempt])
            attempt += 1


@dataclass(frozen=True)
class BotMessage:
    customer_token: str
    text: str
    timestamp: str
    buttons: tuple = field(default=())
    payloads: tuple = field(default=())

    def dedupe_key(self):
        raw = f"{self.customer_token}|{self.timestamp}|{self.text}".encode("utf-8")
        return "lb:" + hashlib.sha256(raw).hexdigest()[:32]


def _button_text(button):
    if isinstance(button, str):
        return button.strip()
    if isinstance(button, dict):
        for key in ("text", "title", "label", "message"):
            if isinstance(button.get(key), str) and button[key].strip():
                return button[key].strip()
    return ""


def parse_webhook(payload):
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
        return []
    token = str(customer["token"]).strip()
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return []
    parsed = []
    for message in messages:
        if not isinstance(message, dict) or message.get("type") not in ("text", "dialog"):
            continue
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
            continue
        parsed.append(BotMessage(token, text, str(message.get("timestamp", "")), tuple(buttons), tuple(payloads)))
    return parsed


class WebhookServer:
    def __init__(self, secret, on_message, host="127.0.0.1", port=8765):
        if not secret or len(secret) < 16:
            raise ValueError("The webhook secret must be at least 16 characters.")
        self.secret_path = f"/landbot/{secret}"
        self.on_message = on_message
        self.host, self.port = host, port
        self.httpd = None
        self.thread = None

    def _handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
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
                self._answer(200, b"ok")
                for message in parse_webhook(body):
                    try:
                        server.on_message(message)
                    except Exception:
                        pass

            def _answer(self, status, text):
                self.send_response(status)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(text)))
                self.end_headers()
                self.wfile.write(text)

            def log_message(self, *args):
                pass

        return Handler

    def start(self):
        self.httpd = ThreadingHTTPServer((self.host, self.port), self._handler())
        self.port = self.httpd.server_address[1]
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
