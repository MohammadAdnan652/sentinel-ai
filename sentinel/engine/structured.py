"""Tables and JSON, turned into plain statements so that their values can be checked.

A value in a table is as much a claim as a sentence is. "Thermostat | 90 days" under the heading
"Return window" becomes "The return window for Thermostat is 90 days."
"""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

_RULE = re.compile(r"\s*\|?(?:\s*:?-{3,}:?\s*\|?)+\s*")
_FENCE = re.compile(r"```(\w*)[ \t]*\n(.*?)(?:```|\Z)", re.S)
_NAMES = ("name", "title", "id")
_EMPTY = {"", "-", "–", "—", "n/a"}
MAX_VALUES = 500


def _cells(line: str) -> list[str]:
    return [re.sub(r"(\*\*|__|`)", "", c).strip() for c in line.strip().strip("|").split("|")]


def tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    """Each table as its headings and rows. Rows without a heading line get no headings."""
    found: list[tuple[list[str], list[list[str]]]] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if i + 1 < len(lines) and "|" in lines[i] and _is_rule(lines[i + 1]):
            heads, i = _cells(lines[i]), i + 2
        elif lines[i].strip().startswith("|"):
            heads = []
        else:
            i += 1
            continue
        rows = []
        while i < len(lines) and "|" in lines[i]:
            if not _is_rule(lines[i]):
                rows.append(_cells(lines[i]))
            i += 1
        found.append((heads, rows))
    return found


def _is_rule(line: str) -> bool:
    return "|" in line and _RULE.fullmatch(line) is not None


def _table_values(text: str) -> dict[tuple[str, str], str]:
    """Each cell by its row name and heading, for tables that have headings."""
    return {
        (_plain(row[0]), _plain(head)): cell
        for heads, rows in tables(text)
        for row in rows
        for head, cell in list(zip(heads, row, strict=False))[1:]
        if cell.lower() not in _EMPTY
    }


def table_statements(text: str) -> list[str]:
    out = []
    for heads, rows in tables(text):
        for row in rows:
            if not heads or len(row) < 2:
                if filled := [c for c in row if c.lower() not in _EMPTY]:
                    out.append(": ".join(filled) + ".")
                continue
            for head, cell in list(zip(heads, row, strict=False))[1:]:
                if cell.lower() not in _EMPTY:
                    out.append(f"The {head.lower()} for {row[0]} is {cell}.")
    return out


def documents(text: str) -> list[Any]:
    """JSON objects and lists in the text: the whole of it, or inside code fences."""
    found = []
    for body in [text, *(m[1] for m in _FENCE.findall(text))]:
        try:
            value = json.loads(body)
        except (ValueError, RecursionError):
            continue
        if isinstance(value, dict | list):
            found.append(value)
    return found


def _words(key: str) -> str:
    return re.sub(r"[_\-\s]+", " ", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", key)).strip().lower()


def leaves(value: Any, path: tuple[str, ...] = ()) -> list[tuple[tuple[str, ...], Any]]:
    """Every single value with the path to it. A list item is named by its own name or id."""
    if isinstance(value, dict):
        return [leaf for k, v in value.items() for leaf in leaves(v, (*path, str(k)))]
    if isinstance(value, list):
        out = []
        for i, item in enumerate(value):
            named = next((str(item[n]) for n in _NAMES if n in item), "") if _is_map(item) else ""
            out += leaves(item, (*path, named or str(i + 1)))
        return out
    return [(path, value)]


def _is_map(value: Any) -> bool:
    return isinstance(value, dict)


def json_statements(text: str) -> list[str]:
    out = []
    for document in documents(text):
        for path, value in leaves(document):
            if value is None or str(value).strip().lower() in _EMPTY:
                continue
            if isinstance(value, str) and len(value.split()) > 5:  # already a sentence
                out.append(value.strip())
                continue
            if len(path) > 1 and path[-1] in _NAMES and str(value) == path[-2]:
                continue  # it only names the item that the other values describe
            # The list name adds nothing: "premium storage is 200", not "plans premium storage".
            shown = str(value).lower() if isinstance(value, bool) else str(value)
            subject = " ".join(_words(p) for p in path[-2:] if not p.isdigit()) or "value"
            out.append(f"{subject[0].upper()}{subject[1:]} is {shown}.")
    return out


def statements(text: str) -> list[str]:
    """What the tables and JSON in a text say, as sentences. Empty for ordinary prose."""
    return [*json_statements(text), *table_statements(text)][:MAX_VALUES]


def _plain(value: Any) -> str:
    return " ".join(str(value).split()).casefold().rstrip(".")


def same(a: Any, b: Any) -> bool:
    """Equal values, however they are written: 89, "89" and 89.00 match. True is not 1."""
    if isinstance(a, bool) or isinstance(b, bool):
        return _plain(a) == _plain(b)
    if isinstance(a, dict | list) or isinstance(b, dict | list):
        if isinstance(a, dict) and isinstance(b, dict):
            return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
        if isinstance(a, list) and isinstance(b, list):
            return len(a) == len(b) and all(map(same, a, b))
        return False
    if _plain(a) == _plain(b):
        return True
    try:
        return Decimal(str(a).strip()) == Decimal(str(b).strip())
    except InvalidOperation:
        return False


def differences(response: str, reference: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Values the response gives differently from the reference, and values only it has.

    Values are compared when both have them under the same name. One that is missing from the
    response is not a contradiction; it lowers completeness instead.
    """
    out: list[tuple[str, str]] = []
    extra: list[str] = []
    given, wanted = documents(response), documents(reference)
    if given and wanted:
        said = {tuple(map(_plain, p)): (p, v) for p, v in leaves(given[0])}
        expected = leaves(wanted[0])
        known = {tuple(map(_plain, p)) for p, _ in expected}
        extra = [f"{' '.join(map(_words, p))}: {v}" for k, (p, v) in said.items() if k not in known]
        for path, value in expected:
            key = tuple(map(_plain, path))
            if key in said and not same(said[key][1], value):
                name = " ".join(_words(p) for p in path)
                out.append((f"{name}: {said[key][1]}", f"{name}: {value}"))
    here, there = _table_values(response), _table_values(reference)
    for (row, head), cell in there.items():
        if (row, head) in here and not same(here[row, head], cell):
            out.append((f"{row}, {head}: {here[row, head]}", f"{row}, {head}: {cell}"))
    return out, extra
