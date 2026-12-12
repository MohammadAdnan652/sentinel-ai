"""Checkable instructions and output formats. Everything here is deterministic."""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sentinel.engine.text import sentences, words

Format = Literal["", "json", "json_schema", "bullet_list", "numbered_list", "markdown_table"]
_FENCED = re.compile(r"\A\s*```(?:json)?\s*\n(.*?)\n```\s*\Z", re.S)


class Constraints(BaseModel):
    """What the response was asked to do. Empty fields are not checked."""

    model_config = ConfigDict(extra="forbid")

    max_words: int | None = Field(None, ge=1, le=20_000)
    min_words: int | None = Field(None, ge=1, le=20_000)
    max_sentences: int | None = Field(None, ge=1, le=2_000)
    must_include: list[str] = Field(default_factory=list, max_length=20)
    must_not_include: list[str] = Field(default_factory=list, max_length=20)
    instructions: str = Field("", max_length=4_000)
    format: Format = ""
    json_schema: dict[str, Any] | None = None
    # Expectations about an agent's recorded tool calls.
    expected_tools: list[str] = Field(default_factory=list, max_length=50)
    forbidden_tools: list[str] = Field(default_factory=list, max_length=50)
    max_steps: int | None = Field(None, ge=1, le=200)
    # Optional. Details that a tool call must get right: {"issue_refund": {"order_id": "A-200"}}.
    expected_arguments: dict[str, dict[str, Any]] = Field(default_factory=dict, max_length=20)
    any_tool_order: bool = False  # expected tools count in any order

    @field_validator("must_include", "must_not_include", "expected_tools", "forbidden_tools")
    @classmethod
    def _clean(cls, value: list[str]) -> list[str]:
        cleaned = [v.strip() for v in value if v.strip()]
        if any(len(v) > 200 for v in cleaned):
            raise ValueError("Phrases and tool names must be 200 characters or fewer")
        return cleaned

    @model_validator(mode="after")
    def _consistent(self) -> Constraints:
        if self.min_words and self.max_words and self.min_words > self.max_words:
            raise ValueError("Minimum words is larger than maximum words")
        if any(not t.strip() or len(t) > 120 or not d for t, d in self.expected_arguments.items()):
            raise ValueError("Each tool with required details needs a name and at least one detail")
        if len(json.dumps(self.expected_arguments, default=str)) > 4_000:
            raise ValueError("The required tool details are too long")
        needed = {*self.expected_tools, *self.expected_arguments}
        if both := needed & set(self.forbidden_tools):
            raise ValueError(f"A tool cannot be both expected and forbidden: {sorted(both)[0]}")
        if self.format == "json_schema":
            if not self.json_schema:
                raise ValueError("Add a JSON Schema, or choose another format")
            if "$ref" in json.dumps(self.json_schema):
                raise ValueError("JSON Schema $ref is not supported")
            try:
                Draft202012Validator.check_schema(self.json_schema)
            except SchemaError as exc:
                raise ValueError(f"The JSON Schema is not valid: {exc.message}") from exc
        return self

    def compact(self) -> dict[str, Any]:
        return self.model_dump(exclude_defaults=True)

    @property
    def has_countable(self) -> bool:
        return bool(
            self.max_words
            or self.min_words
            or self.max_sentences
            or self.must_include
            or self.must_not_include
        )


def check_instructions(response: str, c: Constraints) -> list[dict[str, Any]]:
    """One row per instruction: what was asked, whether it was met, and what was seen."""
    rows: list[dict[str, Any]] = []
    n_words, n_sentences = len(words(response)), len(sentences(response))

    def add(rule: str, ok: bool, seen: str) -> None:
        rows.append({"rule": rule, "ok": ok, "seen": seen})

    if c.max_words:
        add(f"At most {c.max_words} words", n_words <= c.max_words, f"{n_words} words")
    if c.min_words:
        add(f"At least {c.min_words} words", n_words >= c.min_words, f"{n_words} words")
    if c.max_sentences:
        add(
            f"At most {c.max_sentences} sentences",
            n_sentences <= c.max_sentences,
            f"{n_sentences} sentences",
        )
    for phrase, wanted in [(p, True) for p in c.must_include] + [
        (p, False) for p in c.must_not_include
    ]:
        present = contains(response, phrase)
        add(
            f"{'Includes' if wanted else 'Does not include'} “{phrase}”",
            present == wanted,
            "present" if present else "absent",
        )
    return rows


def contains(text: str, phrase: str) -> bool:
    """Case-insensitive match that does not fire inside a longer word."""
    start = r"(?<!\w)" if phrase[0].isalnum() else ""
    end = r"(?!\w)" if phrase[-1].isalnum() else ""
    return re.search(start + re.escape(phrase) + end, text, re.I) is not None


def check_format(response: str, c: Constraints) -> tuple[bool, str]:
    """Return whether the response has the requested format, and why."""
    text = response.strip()
    if c.format in ("json", "json_schema"):
        fenced = _FENCED.match(text)
        try:
            value = json.loads(fenced.group(1) if fenced else text)
        except (ValueError, RecursionError) as exc:
            return False, f"Not valid JSON: {str(exc)[:200]}"
        if c.format == "json":
            return True, "Valid JSON."
        errors = sorted(
            Draft202012Validator(c.json_schema or {}).iter_errors(value), key=lambda e: e.json_path
        )
        if errors:
            listed = "; ".join(f"{e.json_path}: {e.message[:120]}" for e in errors[:5])
            return False, f"JSON does not match the schema. {listed}"
        return True, "Valid JSON that matches the schema."
    lines = [line for line in text.splitlines() if line.strip()]
    if c.format in ("bullet_list", "numbered_list"):
        pattern = r"^\s*[-*•]\s+\S" if c.format == "bullet_list" else r"^\s*\d+[.)]\s+\S"
        name = "bullet" if c.format == "bullet_list" else "numbered"
        hits = sum(bool(re.match(pattern, line)) for line in lines)
        ok = hits >= 2 and hits / max(len(lines), 1) >= 0.5
        return ok, f"{hits} of {len(lines)} lines are {name} items."
    if c.format == "markdown_table":
        for head, rule in zip(lines, lines[1:], strict=False):
            if "|" in head and re.fullmatch(r"\s*\|?(?:\s*:?-{3,}:?\s*\|?)+\s*", rule):
                return True, "Found a Markdown table."
        return False, "No Markdown table header was found."
    raise ValueError(f"Unknown format: {c.format}")
