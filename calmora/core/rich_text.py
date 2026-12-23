"""
rich_text.py - Bold / italic / underline for journal notes
==========================================================

REQUIREMENT: Section 1.5 Journaling "simple formatting tools", objective H3
"supported formatting/history behaviour without losing saved text".

HOW FORMATTING IS STORED
    The note's TEXT stays plain in journal_entries.body, exactly as before, so
    searching, previews and the word count are not affected by formatting.
    The formatting is stored separately in journal_entries.formatting as JSON:

        {"b": [[0, 5]], "i": [[6, 11]], "u": []}

    Each pair is [start, end) - CHARACTER OFFSETS into the body, the end not
    included. So for the body "Hello world", [0, 5] covers "Hello".

    b = bold, i = italic, u = underline. Bold and italic may overlap.

WHY OFFSETS (not Tk's "line.column" indexes)
    Offsets are just numbers, so this module has no Tk in it and can be tested
    on its own. The Journal page converts Tk's text tags to offsets when saving
    and back when opening a note.

THE ALGORITHMS (A-level: interval manipulation, like the booking clash check)
    normalise()  sort the ranges and MERGE any that touch or overlap:
                 [[0,3],[2,6],[8,9]] -> [[0,6],[8,9]]
    toggle()     the B / I / U buttons. If the whole selection already has the
                 style, REMOVE it from that part (splitting a range if needed);
                 otherwise ADD it. Like word processors do.
    overlap()    where two styles meet (bold AND italic) - the page needs a
                 separate "bold italic" font for those characters.
"""

import json

STYLES = ("b", "i", "u")
MAX_RANGES = 2000              # per style - far more than a real note needs, stops silly data


def empty():
    return {style: [] for style in STYLES}


def normalise(ranges, length=None):
    """
    Sort, drop empty/invalid pairs, clip to `length` (if given) and merge pairs
    that overlap or touch. Returns a new list of [start, end] pairs.
    """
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
        if merged and start <= merged[-1][1]:          # touches or overlaps the previous one
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def covers(ranges, start, end):
    """True if [start, end) is entirely inside the (normalised) ranges."""
    for a, b in normalise(ranges):
        if a <= start and end <= b:
            return True
    return False


def remove(ranges, start, end):
    """Take [start, end) out of the ranges, splitting a range that spans it."""
    result = []
    for a, b in normalise(ranges):
        if b <= start or a >= end:                     # no overlap: keep as it is
            result.append([a, b])
            continue
        if a < start:
            result.append([a, start])                  # the part before the selection
        if b > end:
            result.append([end, b])                    # the part after it
    return result


def toggle(ranges, start, end):
    """B / I / U button: remove the style if the whole selection has it, otherwise add it."""
    if end <= start:
        return normalise(ranges)
    if covers(ranges, start, end):
        return remove(ranges, start, end)
    return normalise(list(ranges or []) + [[start, end]])


def overlap(first, second):
    """The parts covered by BOTH range lists (e.g. bold AND italic)."""
    result = []
    for a, b in normalise(first):
        for c, d in normalise(second):
            start, end = max(a, c), min(b, d)
            if end > start:
                result.append([start, end])
    return normalise(result)


def clean(formatting, length):
    """
    Check formatting from the page (or the database) against the body length.
    Unknown styles are dropped and ranges are clipped and merged. Raises
    ValueError for something that isn't formatting data at all.
    """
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
    """'' when there is no formatting at all (keeps the column empty for plain notes)."""
    if not any(formatting.get(style) for style in STYLES):
        return ""
    return json.dumps({style: formatting[style] for style in STYLES if formatting.get(style)},
                      separators=(",", ":"))


def from_json(text):
    """Read the stored column back; broken data gives plain text rather than a crash."""
    try:
        return clean(text, None)
    except (ValueError, TypeError):
        return empty()
