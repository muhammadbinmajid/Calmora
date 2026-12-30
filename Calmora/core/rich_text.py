import json

STYLES = ("b", "i", "u")
MAX_RANGES = 2000


def empty():
    return {style: [] for style in STYLES}


def normalise(ranges, length=None):
    cleaned = []
    for pair in ranges or []:
        try:
            start, end = int(pair[0]), int(pair[1])
        except (TypeError, ValueError, IndexError):
            continue
        start = max(0, start)
        if length is not None:
            end = min(end, length)
        if end > start:
            cleaned.append([start, end])
    cleaned.sort()
    merged = []
    for start, end in cleaned:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def covers(ranges, start, end):
    for a, b in normalise(ranges):
        if a <= start and end <= b:
            return True
    return False


def remove(ranges, start, end):
    result = []
    for a, b in normalise(ranges):
        if b <= start or a >= end:
            result.append([a, b])
            continue
        if a < start:
            result.append([a, start])
        if b > end:
            result.append([end, b])
    return result


def toggle(ranges, start, end):
    if end <= start:
        return normalise(ranges)
    if covers(ranges, start, end):
        return remove(ranges, start, end)
    return normalise(list(ranges or []) + [[start, end]])


def overlap(first, second):
    result = []
    for a, b in normalise(first):
        for c, d in normalise(second):
            start, end = max(a, c), min(b, d)
            if end > start:
                result.append([start, end])
    return normalise(result)


def clean(formatting, length):
    if formatting in (None, ""):
        return empty()
    if isinstance(formatting, str):
        formatting = json.loads(formatting)
    if not isinstance(formatting, dict):
        raise ValueError("formatting must be a dictionary")
    result = empty()
    for style in STYLES:
        ranges = formatting.get(style) or []
        if not isinstance(ranges, list) or len(ranges) > MAX_RANGES:
            raise ValueError("bad formatting ranges")
        result[style] = normalise(ranges, length)
    return result


def to_json(formatting):
    if not any(formatting.get(style) for style in STYLES):
        return ""
    return json.dumps({style: formatting[style] for style in STYLES if formatting.get(style)},
                      separators=(",", ":"))


def from_json(text):
    try:
        return clean(text, None)
    except (ValueError, TypeError):
        return empty()
