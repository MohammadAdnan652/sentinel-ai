"""Uploads: accepted types, hostile files, and semantic search."""

import io
import zipfile

import pytest
from reportlab.pdfgen import canvas

from sentinel.errors import Invalid
from sentinel.ingest.extract import clean_filename, extract

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def pdf(*pages, password=None):
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, encrypt=password)
    for text in pages:
        c.drawString(72, 720, text)
        c.showPage()
    c.save()
    return buffer.getvalue()


def docx(body, name="word/document.xml", prolog=""):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            name, f'{prolog}<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'
        )
    return buffer.getvalue()


def test_reads_each_supported_type():
    assert extract("a.txt", "Café opens at nine.".encode()).pages == [(None, "Café opens at nine.")]
    assert extract("a.md", b"\xef\xbb\xbf# Hi").pages == [(None, "# Hi")]
    found = extract("a.pdf", pdf("Page one text.", "Page two text."))
    assert [p for p, _ in found.pages] == [1, 2] and "two" in found.pages[1][1]
    text = "<w:p><w:r><w:t>First</w:t><w:tab/><w:t>part</w:t></w:r></w:p><w:p><w:r><w:t>Second</w:t></w:r></w:p>"
    assert extract("a.docx", docx(text)).pages == [(None, "First part\nSecond")]


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("a.exe", b"MZ", "Upload a PDF"),
        ("noextension", b"hello", "Upload a PDF"),
        ("a.txt", b"", "empty"),
        ("a.pdf", b"not a pdf", "do not match"),
        ("a.docx", b"%PDF-1.4", "do not match"),
        ("a.pdf", b"%PDF-1.4 broken", "damaged"),
        ("a.docx", b"PK\x03\x04broken", "damaged"),
        ("a.txt", b"abc\x00def", "binary"),
        ("a.txt", b"\xff\xfe\xfa", "UTF-8"),
        ("a.txt", b"   \n ", "No text"),
        ("a.docx", docx("", name="other.xml"), "not a Word"),
        ("a.pdf", pdf(""), "scan"),
        ("a.pdf", pdf("Secret", password="x"), "password"),
    ],
)
def test_bad_files_are_rejected_with_a_reason(name, data, message):
    with pytest.raises(Invalid, match=message):
        extract(name, data)


def test_xml_entity_attack_is_blocked():
    attack = '<!DOCTYPE d [<!ENTITY a "boom"><!ENTITY b "&a;&a;&a;">]>'
    with pytest.raises(Invalid, match="damaged"):
        extract("a.docx", docx("<w:p><w:r><w:t>&b;</w:t></w:r></w:p>", prolog=attack))


def test_zip_bomb_is_stopped_by_the_unpacked_size_limit():
    bomb = docx("<w:p/>" + " " * 51_000_000)
    assert len(bomb) < 100_000
    with pytest.raises(Invalid, match="too large once unpacked"):
        extract("a.docx", bomb)


def test_size_and_length_limits(settings):
    settings(SENTINEL_MAX_UPLOAD_MB="1", SENTINEL_MAX_DOCUMENT_CHARS="1000")
    with pytest.raises(Invalid, match="larger than 1 MB"):
        extract("a.txt", b"a" * 1_000_001)
    with pytest.raises(Invalid, match="more than 1,000 characters"):
        extract("a.txt", b"a" * 1_001)


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("../../etc/passwd.txt", "passwd.txt"),
        ("C:\\Windows\\win.txt", "win.txt"),
        ("a\r\nb\x00.txt", "ab.txt"),
        ("", "document"),
    ],
)
def test_filenames_are_labels_only(raw, clean):
    assert clean_filename(raw) == clean


def test_long_filenames_keep_their_type():
    assert len(clean_filename("x" * 400 + ".pdf")) == 200
    assert clean_filename("x" * 400 + ".pdf").endswith(".pdf")


@pytest.mark.models
def test_search_finds_the_right_passage_and_stays_in_the_project(db, make_user, make_project):
    from sentinel.services import documents

    user = make_user()
    first, second = make_project(user, "One"), make_project(user, "Two")
    documents.add(
        db, user, first, "refunds.txt", b"Refunds reach your bank card within seven working days."
    )
    documents.add(
        db, user, first, "parking.txt", b"Visitors can park behind the building at weekends."
    )
    documents.add(db, user, second, "other.txt", b"Refunds are never given by this other shop.")
    found = documents.search(db, user, first, "When do I get my money back?", top_k=5)
    assert [p.filename for p in found] == ["refunds.txt", "parking.txt"]
    assert found[0].similarity > found[1].similarity and found[0].relevance > found[1].relevance
    with pytest.raises(Invalid, match="already in the project"):
        documents.add(
            db, user, first, "copy.txt", b"Refunds reach your bank card within seven working days."
        )
