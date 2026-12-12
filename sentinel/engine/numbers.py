"""Finds a number in a claim that disagrees with the source.

The language model sometimes accepts "within seven days" as supported by "within 24 hours". This
is a plain comparison that catches it. It only speaks up when the source has another number of
the same kind, so "there are two plans" is left alone when the source simply lists both.
"""

from __future__ import annotations

import re

_UNITS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_WORDS = {w: i for i, w in enumerate(_UNITS)} | {w: 20 + 10 * i for i, w in enumerate(_TENS)}
_SCALES = {"hundred": 100, "thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
_WORD = "|".join(sorted(_WORDS, key=len, reverse=True))
_NUMBER = re.compile(
    rf"(?<![\w.])(?P<value>\d[\d,]*(?:\.\d+)?|(?:{_WORD})(?:[ -](?:{_WORD}))?)"
    rf"(?P<scales>(?:[ -](?:{'|'.join(_SCALES)}))*)"
    r"(?:st|nd|rd|th)?"
    r"(?:(?::\d\d)?\s?(?P<half>[ap])\.?m\b"
    r"|[ -](?:(?:working|business|calendar|full|consecutive)[ -])?"
    r"(?P<unit>minute|hour|day|week|month|year)s?\b)?(?!\w)",
    re.I,
)
_HOURS = {"minute": 1 / 60, "hour": 1, "day": 24, "week": 168}
_MONTHS = {"month": 1, "year": 12}


def _value(text: str) -> float:
    if text[0].isdigit():
        return float(text.replace(",", ""))
    return float(sum(_WORDS[w] for w in re.split(r"[ -]", text.lower())))


def quantities(text: str) -> list[tuple[str, float, str]]:
    """Each number as (kind, value, how it was written). Time is converted to one unit."""
    found = []
    for match in _NUMBER.finditer(text.replace("24/7", "")):
        value = _value(match["value"])
        for scale in re.findall(r"[a-z]+", match["scales"].lower()):
            value *= _SCALES[scale]
        unit, half = (match["unit"] or "").lower(), (match["half"] or "").lower()
        kind = "number"
        if unit in _HOURS:
            kind, value = "time", value * _HOURS[unit]
        elif unit:
            kind, value = "months", value * _MONTHS[unit]
        elif half:
            kind, value = "clock", value % 12 + (12 if half == "p" else 0)
        found.append((kind, round(value, 4), match.group().strip()))
    return found


def mismatch(claim: str, source: str) -> str:
    """The first number in the claim that the source contradicts by giving another, or ""."""
    known = quantities(source)
    bare = {_value(m["value"]) for m in _NUMBER.finditer(source)}
    for kind, value, written in quantities(claim):
        if kind == "number" and value in (0, 1):  # "no fee", "one of them"
            continue
        if any(value == v for k, v, _ in known if k == kind) or (
            kind == "number" and value in bare
        ):
            continue
        if any(k == kind for k, _, _ in known):
            return written
    return ""
