"""End-to-end conversion of generated PDFs."""

import io
import zipfile
from xml.etree import ElementTree as ET

from PIL import Image

from pdf2kdp.check import check_epub
from pdf2kdp.convert import convert_pdf

_DC = "http://purl.org/dc/elements/1.1/"


def _read(epub, name):
    with zipfile.ZipFile(epub) as archive:
        return archive.read(name)


def _xhtml_text(epub):
    texts = {}
    with zipfile.ZipFile(epub) as archive:
        for name in archive.namelist():
            if name.endswith(".xhtml"):
                root = ET.fromstring(archive.read(name))
                texts[name] = "".join(root.itertext())
    return texts


def _opf(epub):
    return ET.fromstring(_read(epub, "OEBPS/content.opf"))


def test_headed_book_metadata_chapters_image_and_cover(tmp_path, headed_pdf):
    out = tmp_path / "out"
    result = convert_pdf(headed_pdf, out, skip_first_page_in_body=True)
    assert result.epub_path == out / "meu-livro.epub"
    assert result.cover_path == out / "meu-livro-cover.jpg"
    assert result.chapters == 2
    assert _read(result.epub_path, "OEBPS/cover.jpg") == result.cover_path.read_bytes()

    package = _opf(result.epub_path)
    texts = {element.text for element in package.findall(f".//{{{_DC}}}title")}
    assert texts == {"Metadado Título"}
    authors = {element.text for element in package.findall(f".//{{{_DC}}}creator")}
    assert authors == {"Ana Sousa"}
    languages = {element.text for element in package.findall(f".//{{{_DC}}}language")}
    assert languages == {"pt-BR"}

    chapters = _xhtml_text(result.epub_path)
    body = "\n".join(chapters.values())
    assert "A Capa do Livro" not in body
    assert "CABECALHO-REPETIDO" not in body
    assert "Sumário" in chapters["OEBPS/nav.xhtml"]
    heart = next(text for text in chapters.values() if "coração" in text)
    assert "Continuação do primeiro capítulo com mais texto." in heart
    assert "Capítulo 2" in body
    assert "Uma palavra quebrada no fim." in body
    assert 'src="images/img-001.jpg"' in _read(result.epub_path, "OEBPS/chapter-01.xhtml").decode("utf-8")

    image = Image.open(io.BytesIO(_read(result.epub_path, "OEBPS/images/img-001.jpg")))
    red, green, blue = image.getpixel((image.width // 2, image.height // 2))
    assert red > 150 and green < 80 and blue < 80

    report = check_epub(result.epub_path)
    assert report.ok, report.messages
    assert report.engine == "structural"


def test_title_and_author_flags_override_pdf_metadata(tmp_path, headed_pdf):
    result = convert_pdf(headed_pdf, tmp_path / "out", title="Título Manual", author="João <Autor>")
    package = _opf(result.epub_path)
    assert package.find(f".//{{{_DC}}}title").text == "Título Manual"
    assert package.find(f".//{{{_DC}}}creator").text == "João <Autor>"
    titles = [chapter for chapter in _xhtml_text(result.epub_path).values() if "A Capa do Livro" in chapter]
    assert titles


def test_plain_pdf_splits_on_page_breaks_and_respects_language(tmp_path, plain_pdf):
    portuguese = convert_pdf(plain_pdf, tmp_path / "pt")
    nav = _xhtml_text(portuguese.epub_path)["OEBPS/nav.xhtml"]
    assert "Página 1" in nav and "Página 2" in nav and "Página 3" in nav
    assert "Capítulo" not in nav

    english = convert_pdf(plain_pdf, tmp_path / "en", language="en-US")
    package = _opf(english.epub_path)
    assert package.find(f".//{{{_DC}}}language").text == "en-US"
    nav_en = _xhtml_text(english.epub_path)["OEBPS/nav.xhtml"]
    assert "Page 1" in nav_en and "Contents" in nav_en


def test_mimetype_is_first_and_uncompressed(tmp_path, plain_pdf):
    result = convert_pdf(plain_pdf, tmp_path / "out")
    raw = result.epub_path.read_bytes()
    assert raw[:4] == b"PK\x03\x04"
    assert int.from_bytes(raw[8:10], "little") == 0
    assert int.from_bytes(raw[28:30], "little") == 0
    assert raw[30:38] == b"mimetype"
    assert raw[38:58] == b"application/epub+zip"
    with zipfile.ZipFile(result.epub_path) as archive:
        assert archive.namelist()[0] == "mimetype"
        assert archive.getinfo("mimetype").compress_type == zipfile.ZIP_STORED


def test_cover_only_skips_the_epub(tmp_path, headed_pdf):
    result = convert_pdf(headed_pdf, tmp_path / "out", cover_only=True)
    assert result.epub_path is None
    assert result.cover_path.is_file()
    assert list((tmp_path / "out").glob("*.epub")) == []


def test_single_page_skip_still_builds_a_valid_epub(tmp_path, landscape_pdf_path):
    result = convert_pdf(landscape_pdf_path, tmp_path / "out", skip_first_page_in_body=True)
    report = check_epub(result.epub_path)
    assert report.ok, report.messages
    assert result.chapters == 0
