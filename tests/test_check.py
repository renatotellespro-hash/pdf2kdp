"""Validator: structural fallback, and epubcheck when it is on PATH."""

import zipfile

from pdf2kdp.check import check_epub
from pdf2kdp.convert import convert_pdf


def test_rejects_a_file_that_is_not_an_epub(tmp_path):
    missing = tmp_path / "nope.epub"
    assert check_epub(missing).ok is False

    text = tmp_path / "notes.epub"
    text.write_text("hello", encoding="utf-8")
    result = check_epub(text)
    assert result.ok is False
    assert result.engine == "structural"
    assert result.messages


def test_mimetype_must_be_the_first_entry(tmp_path):
    path = tmp_path / "bad.epub"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("META-INF/container.xml", "<container/>")
        archive.writestr("mimetype", "application/epub+zip")
    result = check_epub(path)
    assert result.ok is False
    assert any("mimetype" in message.lower() for message in result.messages)


def test_generated_epub_passes_and_broken_xhtml_fails(tmp_path, plain_pdf):
    result = convert_pdf(plain_pdf, tmp_path / "out")
    assert check_epub(result.epub_path).ok

    broken = tmp_path / "broken.epub"
    with zipfile.ZipFile(result.epub_path) as source, zipfile.ZipFile(broken, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename.endswith("chapter-01.xhtml"):
                data = b"<html><p>unclosed"
            target.writestr(info, data)
    failure = check_epub(broken)
    assert failure.ok is False
    assert any("well-formed" in message for message in failure.messages)


def test_epubcheck_is_used_when_installed(tmp_path, monkeypatch):
    epub = tmp_path / "book.epub"
    epub.write_bytes(b"not really checked")

    monkeypatch.setattr("pdf2kdp.check.shutil.which", lambda name: "/usr/bin/epubcheck" if name == "epubcheck" else None)

    class Completed:
        returncode = 0
        stdout = "OK"
        stderr = ""

    monkeypatch.setattr("pdf2kdp.check.subprocess.run", lambda *args, **kwargs: Completed())
    result = check_epub(epub)
    assert result.ok is True
    assert result.engine == "epubcheck"


def test_epubcheck_failure_is_reported(tmp_path, monkeypatch):
    epub = tmp_path / "book.epub"
    epub.write_bytes(b"x")
    monkeypatch.setattr("pdf2kdp.check.shutil.which", lambda name: "/usr/bin/epubcheck" if name == "epubcheck" else None)

    class Completed:
        returncode = 1
        stdout = ""
        stderr = "ERROR: bad nav"

    monkeypatch.setattr("pdf2kdp.check.subprocess.run", lambda *args, **kwargs: Completed())
    result = check_epub(epub)
    assert result.ok is False
    assert result.engine == "epubcheck"
    assert any("bad nav" in message for message in result.messages)
