import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def parse(text):
    values = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'\u201c\u201d\u2018\u2019").strip()
        if key.replace("_", "").isalnum():
            values[key] = value
    return values


def load(path=ENV_FILE, environ=None):
    environ = os.environ if environ is None else environ
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError:
        return []
    loaded = []
    for key, value in parse(text).items():
        if value and not environ.get(key):
            environ[key] = value
            loaded.append(key)
    return loaded
