"""Text extraction, run as a separate short-lived process.

Parsing files from strangers is risky, so a crash, hang or memory spike here cannot take the
web server down. Reads the file from stdin and writes JSON to stdout:
`{"pages": [[page_number_or_null, text], ...]}` or `{"error": "..."}`.
"""

from __future__ import annotations

import io
import json
import sys
import zipfile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_XML_BYTES = 50_000_000
MAX_PAGES = 2_000


class Unreadable(Exception):
    pass


def read_text(data: bytes) -> list[tuple[int | None, str]]:
    if b"\x00" in data:
        raise Unreadable("This file contains binary data, not text.")
    try:
        return [(None, data.decode("utf-8-sig"))]
    except UnicodeDecodeError:
        raise Unreadable("This file is not UTF-8 text. Save it as UTF-8 and try again.") from None


def read_pdf(data: bytes) -> list[tuple[int | None, str]]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise Unreadable("This PDF is password protected.")
    if len(reader.pages) > MAX_PAGES:
        raise Unreadable(f"This PDF has more than {MAX_PAGES} pages.")
    return [(number, page.extract_text() or "") for number, page in enumerate(reader.pages, 1)]


def read_docx(data: bytes) -> list[tuple[int | None, str]]:
    from defusedxml.ElementTree import iterparse

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        try:
            info = archive.getinfo("word/document.xml")
        except KeyError:
            raise Unreadable("This is not a Word document.") from None
        # The declared size can lie, so the read itself is capped as well.
        if info.file_size > MAX_XML_BYTES:
            raise Unreadable("This document is too large once unpacked.")
        with archive.open(info) as stream:
            xml = stream.read(MAX_XML_BYTES + 1)
    if len(xml) > MAX_XML_BYTES:
        raise Unreadable("This document is too large once unpacked.")
    paragraphs, current = [], []
    for _, node in iterparse(io.BytesIO(xml), events=("end",)):
        if node.tag == f"{W}t":
            current.append(node.text or "")
        elif node.tag in (f"{W}tab", f"{W}br"):
            current.append(" ")
        elif node.tag == f"{W}p":
            paragraphs.append("".join(current))
            current = []
            node.clear()
    return [(None, "\n".join(paragraphs))]


READERS = {"txt": read_text, "md": read_text, "pdf": read_pdf, "docx": read_docx}


def main() -> None:
    try:
        result: dict[str, object] = {"pages": READERS[sys.argv[1]](sys.stdin.buffer.read())}
    except Unreadable as exc:
        result = {"error": str(exc)}
    except Exception as exc:  # the parent shows a fixed message; the type helps the log
        result = {"error": "This file is damaged or not a supported document.",
                  "type": type(exc).__name__}  # fmt: skip
    sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main()
