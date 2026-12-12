"""Text splitting used by retrieval and claim checking."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

_ABBREVIATIONS = r"(?:Mr|Mrs|Ms|Dr|Prof|St|No|vs|etc|e\.g|i\.e|approx|Inc|Ltd|Fig|Rs)"
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])")
_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
_BULLET = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+")
_WORD = re.compile(r"\w+(?:['’-]\w+)*")
_ABSTAIN = re.compile(
    r"\b(?:(?:i|we)\s+(?:do not|don't|cannot|can't|am not able to|could not|couldn't)\s+"
    r"(?:know|find|answer|determine|confirm|see|have)"
    r"|(?:context|document|documents|text|passage|information provided|sources?)"
    r"(?:\s+[\w']+){0,4}?\s+"
    r"(?:does not|doesn't|do not|don't)\s+(?:say|mention|specify|state|contain|include|provide)"
    r"|not enough information|no information (?:about|on))",
    re.I,
)


_CONTRAST = re.compile(r"[,;]?\s+(?:but|however|though|although|yet)\b,?\s+", re.I)
_CONCEDES = re.compile(r"^(?:although|though|while|even though)\s+", re.I)
_ADVICE = re.compile(
    r"^(?:please\s+)?(?:(?:you|i|we)\s+(?:can|could|may|might|should|would)\s+)?(?:please\s+)?"
    r"(?:ask|contact|check|call|email|reach|try|visit|see|help|look|suggest|recommend)\b",
    re.I,
)


_COURTESY = re.compile(
    r"^(?:(?:please\s+)?(?:let (?:me|us) know|feel free|don't hesitate|do not hesitate)\b"
    r"|(?:i|we)(?:'m| am|'re| are)\s+(?:happy|glad|here|sorry)\b"
    r"|(?:i|we)\s+hope\b|hope (?:this|that)\b|thank(?:s| you)\b|happy to help\b"
    r"|have a (?:great|nice|good|lovely)\b|here (?:is|are) (?:the|a|your)\b.{0,60}$)",
    re.I,
)


def is_courtesy(text: str) -> bool:
    """Polite phrases and "contact support" advice. They state no fact that needs a source."""
    return bool(_COURTESY.match(text) or _ADVICE.match(text))


def words(text: str) -> list[str]:
    return _WORD.findall(text)


def sentences(text: str) -> list[str]:
    """Split into sentences. Line breaks also end a sentence, which suits lists."""
    out: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        pieces = _SENTENCE_END.split(line)
        merged: list[str] = []
        for piece in pieces:
            if merged and re.search(rf"\b{_ABBREVIATIONS}\.$", merged[-1]):
                merged[-1] += " " + piece
            else:
                merged.append(piece)
        out += [p.strip() for p in merged if p.strip()]
    return out


def _strip_markdown(line: str) -> str:
    line = _BULLET.sub("", line)
    line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
    return re.sub(r"(\*\*|__|`)", "", line).strip()


def _besides_unknown(sentence: str) -> list[str]:
    """What a sentence asserts next to saying that the answer is unknown.

    "The document does not say, but the fee is 12 pounds" still claims a fee. Advice such as
    "but you can ask support" claims nothing.
    """
    if _CONCEDES.match(sentence):
        parts = sentence.split(", ", 1)
    else:
        parts = _CONTRAST.split(sentence)
    return [
        part[0].upper() + part[1:]
        for part in (p.strip() for p in parts)
        if len(words(part)) >= 3 and not _ABSTAIN.search(part) and not _ADVICE.match(part)
    ]


def claims(text: str) -> list[str]:
    """Sentences in a response that can be checked against a source.

    Headings, questions, code blocks, fragments under three words and statements that the
    answer is unknown are left out, because most of them assert nothing. `asides` finds the ones
    that do.
    """
    found: list[str] = []
    for sentence in sentences(_FENCE.sub("\n", text)):
        if sentence.startswith("#") or sentence.startswith("|"):
            continue
        cleaned = _strip_markdown(sentence)
        if cleaned.endswith(("?", ":")) or len(words(cleaned)) < 3:
            continue
        if _ABSTAIN.search(cleaned):
            found += _besides_unknown(cleaned)
            continue
        found.append(cleaned)
    return found


_QUIZ = re.compile(r"^(?:did|do) you know (?!how|why|what|when|where|who|which|if)(?:that )?", re.I)
_PLAIN_FENCE = re.compile(r"```(?:text|txt|plain|markdown|md)?[ \t]*\n(.*?)(?:```|\Z)", re.S)
_CODE = re.compile(r"[{}<>=;|$\\]|\(\)|^\s*(?://|#)")
_LABEL = re.compile(r"^(?:how|why|what|when|where|who|which|\w+ing)\b", re.I)
_LEAD_IN = re.compile(r"\b(?:following|follows?|below|here|these)\b|^there (?:is|are)\b", re.I)
_STATES = re.compile(
    r"\d|\b(?:is|are|was|were|am|be|can|cannot|can't|could|will|won't|would|must|should|may|might"
    r"|has|have|had|do|does|did|don't|doesn't|never|always)\b"
    r"|(?<!^)(?<!to )\b(?:takes?|gets?|gives?|pays?|receives?|includes?|comes?|goes|provides?"
    r"|requires?|applies|expires?|arrives?|makes?|keeps?|brings?|earns?|loses?|allows?|contains?"
    r"|becomes?|lasts|opens|closes|starts|ends|begins|covers)\b",
    re.I,
)


def asides(text: str) -> list[tuple[str, bool]]:
    """Lines that `claims` leaves out but that can still state something.

    These are headings, lines that end in a colon, "Did you know that ...?" and plain text in a
    code block. The flag says whether the line reads as a full statement. "Refund times" does
    not, so it matters only if a source contradicts it. "Refunds take 90 days" does, so it needs
    support as well. This is a word rule and it can be wrong in both directions.
    """
    found: list[tuple[str, bool]] = []
    for sentence in sentences(_FENCE.sub("\n", text)):
        cleaned = _strip_markdown(re.sub(r"^#+\s*|\s*#+$", "", sentence))
        if _QUIZ.match(cleaned) and cleaned.endswith("?"):
            stated = _QUIZ.sub("", cleaned).rstrip("?").strip()
            found.append((stated[:1].upper() + stated[1:], True))
        elif cleaned.endswith("?") or not (sentence.startswith("#") or cleaned.endswith(":")):
            continue
        else:
            found.append((cleaned.rstrip(":"), _states(cleaned)))
    for body in _PLAIN_FENCE.findall(text):
        if not is_json(body):
            lines = [s for s in sentences(body) if not _CODE.search(s) and not s.endswith("?")]
            found += [(_strip_markdown(s).rstrip(":"), _states(s)) for s in lines]
    return [
        (line, states)
        for line, states in dict.fromkeys(found)
        if len(words(line)) >= 3 and not _ABSTAIN.search(line) and not is_courtesy(line)
    ]


def _states(line: str) -> bool:
    return bool(_STATES.search(line)) and not _LABEL.match(line) and not _LEAD_IN.search(line)


def is_abstention(text: str) -> bool:
    return bool(_ABSTAIN.search(text)) and not claims(text)


def is_json(text: str) -> bool:
    """True for a JSON object or list, with or without a code fence around it."""
    body = re.sub(r"\A\s*```\w*\s*|\s*```\s*\Z", "", text)
    try:
        return isinstance(json.loads(body), dict | list)
    except (ValueError, RecursionError):
        return False


@dataclass(frozen=True)
class Piece:
    text: str
    page: int | None = None


def chunk(text: str, *, target_words: int = 160, page: int | None = None) -> list[Piece]:
    """Group whole sentences into passages of about `target_words`, overlapping by one sentence."""
    units: list[str] = []
    for sentence in sentences(text):
        tokens = sentence.split()
        if len(tokens) <= target_words:
            units.append(sentence)
        else:  # text without punctuation, such as a table dump
            units += [
                " ".join(tokens[i : i + target_words]) for i in range(0, len(tokens), target_words)
            ]
    pieces: list[Piece] = []
    current: list[str] = []
    count = 0
    for unit in units:
        size = len(unit.split())
        if current and count + size > target_words:
            pieces.append(Piece(" ".join(current), page))
            last = current[-1]
            current = [last] if len(last.split()) + size <= target_words else []
            count = sum(len(u.split()) for u in current)
        current.append(unit)
        count += size
    if current:
        pieces.append(Piece(" ".join(current), page))
    return pieces
