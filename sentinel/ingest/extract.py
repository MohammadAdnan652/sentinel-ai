"""Validates uploads and extracts their text. Original files are never written to disk."""

from __future__ import annotations

import json
import logging
import re
import subprocess  # nosec B404 - runs our own module with a fixed argument list
import sys
import unicodedata
from dataclasses import dataclass

from sentinel.config import BASE_DIR, get_settings
from sentinel.errors import Invalid

logger = logging.getLogger(__name__)

SIGNATURES: dict[str, bytes] = {"pdf": b"%PDF-", "docx": b"PK\x03\x04", "txt": b"", "md": b""}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class Extracted:
    filename: str
    kind: str
    pages: list[tuple[int | None, str]]

    @property
    def char_count(self) -> int:
        return sum(len(text) for _, text in self.pages)


def clean_filename(name: str) -> str:
    """A label for display only. It is never used to build a path."""
    name = unicodedata.normalize("NFC", name).replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if c.isprintable()).strip()
    if len(name) > 200:
        stem, _, suffix = name.rpartition(".")
        name = f"{stem[: 199 - len(suffix)]}.{suffix}"
    return name or "document"


def extract(filename: str, data: bytes) -> Extracted:
    settings = get_settings()
    filename = clean_filename(filename)
    kind = filename.rpartition(".")[2].lower()
    if kind not in SIGNATURES:
        raise Invalid("Upload a PDF, Word (.docx), text or Markdown file.")
    if not data:
        raise Invalid("This file is empty.")
    if len(data) > settings.max_upload_mb * 1_000_000:
        raise Invalid(f"This file is larger than {settings.max_upload_mb} MB.")
    if not data.startswith(SIGNATURES[kind]):
        raise Invalid(f"The contents do not match the .{kind} file type.")
    try:
        done = subprocess.run(  # noqa: S603  # nosec B603
            [sys.executable, "-m", "sentinel.ingest.worker", kind],
            input=data,
            capture_output=True,
            timeout=settings.extract_timeout_s,
            cwd=BASE_DIR,
            check=False,
        )
        reply = json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        raise Invalid("Reading this file took too long.") from None
    except ValueError:
        logger.warning("extract_crashed", extra={"kind": kind, "exit_code": done.returncode})
        raise Invalid("This file is damaged or not a supported document.") from None
    if "error" in reply:
        logger.info("extract_rejected", extra={"kind": kind, "reason": reply.get("type", "")})
        raise Invalid(reply["error"])
    result = Extracted(filename, kind, [(p, _CONTROL.sub(" ", t)) for p, t in reply["pages"]])
    if not any(text.strip() for _, text in result.pages):
        hint = " It may be a scan; text in images is not read." if kind == "pdf" else ""
        raise Invalid(f"No text was found in this file.{hint}")
    if result.char_count > settings.max_document_chars:
        raise Invalid(f"This file has more than {settings.max_document_chars:,} characters.")
    return result
