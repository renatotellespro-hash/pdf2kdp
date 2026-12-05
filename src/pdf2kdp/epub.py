"""Write a reflowable EPUB 3, including an NCX for older KDP tooling.

EPUB is a ZIP archive. The ``mimetype`` entry is written first and stored
uncompressed, which the EPUB Open Container Format requires. ebooklib is
AGPL-3.0, so the package is built with the standard library and stays MIT.
"""

from __future__ import annotations

import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

from pdf2kdp.models import Block, Book, Chapter
from pdf2kdp.textutil import is_portuguese

_OPF = "http://www.idpf.org/2007/opf"
_DC = "http://purl.org/dc/elements/1.1/"
_XHTML = "http://www.w3.org/1999/xhtml"
_EPUB = "http://www.idpf.org/2007/ops"
_CONTAINER = "urn:oasis:names:tc:opendocument:xmlns:container"
_NCX = "http://www.daisy.org/z3986/2005/ncx/"
_XML = "http://www.w3.org/XML/1998/namespace"

_CSS = """\
body {
  font-family: Georgia, "Times New Roman", serif;
  line-height: 1.45;
  margin: 0;
  padding: 0 0.4em;
}
h1, h2 {
  font-family: Palatino, "Palatino Linotype", serif;
  line-height: 1.25;
  text-align: left;
}
h1 { font-size: 1.6em; margin: 1.4em 0 0.6em; }
h2 { font-size: 1.25em; margin: 1.2em 0 0.4em; }
p { margin: 0 0 0.7em; }
img { max-width: 100%; height: auto; }
section.cover { margin: 0; padding: 0; text-align: center; }
section.cover img { width: 100%; }
"""


def write_epub(path: Path, book: Book, cover_jpeg: bytes) -> None:
    """Pack ``book`` and its cover JPEG into an EPUB 3 file at ``path``."""

    identifier = f"urn:uuid:{uuid.uuid4()}"
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    chapters = list(book.chapters)
    names = _chapter_names(chapters)
    image_names = [_image_name(index, media) for index, (_, media) in enumerate(book.images)]
    toc = _toc_entries(book, names)

    files: list[tuple[str, bytes]] = [
        ("META-INF/container.xml", _container_xml()),
        ("OEBPS/content.opf", _opf(book, identifier, modified, names, image_names)),
        ("OEBPS/toc.ncx", _ncx(book, identifier, toc)),
        ("OEBPS/nav.xhtml", _nav_xhtml(book, toc)),
        ("OEBPS/style.css", _CSS.encode("utf-8")),
        ("OEBPS/cover.xhtml", _cover_xhtml(book)),
        ("OEBPS/cover.jpg", cover_jpeg),
    ]
    for name, chapter in zip(names, chapters):
        files.append((f"OEBPS/{name}", _chapter_xhtml(book, chapter, image_names)))
    for name, (data, _media) in zip(image_names, book.images):
        files.append((f"OEBPS/{name}", data))

    path.parent.mkdir(parents=True, exist_ok=True)
    _write_zip(path, files)


def _chapter_names(chapters: list[Chapter]) -> list[str]:
    width = max(2, len(str(len(chapters))))
    return [f"chapter-{index:0{width}d}.xhtml" for index in range(1, len(chapters) + 1)]


def _image_name(index: int, media_type: str) -> str:
    extension = ".png" if media_type == "image/png" else ".jpg"
    return f"images/img-{index + 1:03d}{extension}"


def _toc_entries(book: Book, names: list[str]) -> list[tuple[str, str]]:
    entries = list(zip(names, [chapter.title for chapter in book.chapters]))
    if entries:
        return entries
    label = "Capa" if is_portuguese(book.language) else "Cover"
    return [("cover.xhtml", label)]


def _write_zip(path: Path, files: list[tuple[str, bytes]]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        mimetype = zipfile.ZipInfo("mimetype", date_time=(2020, 1, 1, 0, 0, 0))
        mimetype.compress_type = zipfile.ZIP_STORED
        mimetype.extra = b""
        archive.writestr(mimetype, b"application/epub+zip")
        for name, data in files:
            archive.writestr(name, data)


def _container_xml() -> bytes:
    root = ET.Element(_q(_CONTAINER, "container"), {"version": "1.0"})
    rootfiles = ET.SubElement(root, _q(_CONTAINER, "rootfiles"))
    ET.SubElement(
        rootfiles,
        _q(_CONTAINER, "rootfile"),
        {
            "full-path": "OEBPS/content.opf",
            "media-type": "application/oebps-package+xml",
        },
    )
    return _xml_bytes(root, _CONTAINER)


def _opf(
    book: Book,
    identifier: str,
    modified: str,
    names: list[str],
    image_names: list[str],
) -> bytes:
    package = ET.Element(
        _q(_OPF, "package"),
        {"version": "3.0", "unique-identifier": "pub-id"},
    )
    package.set(_q(_XML, "lang"), book.language)
    metadata = ET.SubElement(package, _q(_OPF, "metadata"))
    _dc(metadata, "identifier", identifier).set("id", "pub-id")
    _dc(metadata, "title", book.title)
    _dc(metadata, "creator", book.author)
    _dc(metadata, "language", book.language)
    modified_meta = ET.SubElement(metadata, _q(_OPF, "meta"), {"property": "dcterms:modified"})
    modified_meta.text = modified
    ET.SubElement(metadata, _q(_OPF, "meta"), {"name": "cover", "content": "cover-image"})

    manifest = ET.SubElement(package, _q(_OPF, "manifest"))
    _item(manifest, "nav", "nav.xhtml", "application/xhtml+xml", "nav")
    _item(manifest, "ncx", "toc.ncx", "application/x-dtbncx+xml")
    _item(manifest, "css", "style.css", "text/css")
    _item(manifest, "cover", "cover.xhtml", "application/xhtml+xml")
    _item(manifest, "cover-image", "cover.jpg", "image/jpeg", "cover-image")
    for index, name in enumerate(names, start=1):
        _item(manifest, f"chap-{index}", name, "application/xhtml+xml")
    for index, name in enumerate(image_names, start=1):
        media = "image/png" if name.endswith(".png") else "image/jpeg"
        _item(manifest, f"img-{index}", name, media)

    spine = ET.SubElement(package, _q(_OPF, "spine"), {"toc": "ncx"})
    ET.SubElement(spine, _q(_OPF, "itemref"), {"idref": "cover"})
    for index in range(1, len(names) + 1):
        ET.SubElement(spine, _q(_OPF, "itemref"), {"idref": f"chap-{index}"})
    return _xml_bytes(package, _OPF, {"dc": _DC})


def _dc(parent: ET.Element, name: str, text: str) -> ET.Element:
    element = ET.SubElement(parent, _q(_DC, name))
    element.text = text
    return element


def _item(
    manifest: ET.Element,
    item_id: str,
    href: str,
    media_type: str,
    properties: str | None = None,
) -> None:
    attributes = {"id": item_id, "href": href, "media-type": media_type}
    if properties:
        attributes["properties"] = properties
    ET.SubElement(manifest, _q(_OPF, "item"), attributes)


def _ncx(book: Book, identifier: str, toc: list[tuple[str, str]]) -> bytes:
    root = ET.Element(_q(_NCX, "ncx"), {"version": "2005-1"})
    head = ET.SubElement(root, _q(_NCX, "head"))
    for name, content in (
        ("dtb:uid", identifier),
        ("dtb:depth", "1"),
        ("dtb:totalPageCount", "0"),
        ("dtb:maxPageNumber", "0"),
    ):
        ET.SubElement(head, _q(_NCX, "meta"), {"name": name, "content": content})
    title = ET.SubElement(ET.SubElement(root, _q(_NCX, "docTitle")), _q(_NCX, "text"))
    title.text = book.title
    nav_map = ET.SubElement(root, _q(_NCX, "navMap"))
    for index, (href, label) in enumerate(toc, start=1):
        point = ET.SubElement(
            nav_map,
            _q(_NCX, "navPoint"),
            {"id": f"navpoint-{index}", "playOrder": str(index)},
        )
        text = ET.SubElement(ET.SubElement(point, _q(_NCX, "navLabel")), _q(_NCX, "text"))
        text.text = label
        ET.SubElement(point, _q(_NCX, "content"), {"src": href})
    return _xml_bytes(root, _NCX)


def _nav_xhtml(book: Book, toc: list[tuple[str, str]]) -> bytes:
    html = _html_root(book.language)
    head = ET.SubElement(html, _q(_XHTML, "head"))
    _head_common(head, _toc_heading(book.language))
    body = ET.SubElement(html, _q(_XHTML, "body"))
    nav = ET.SubElement(
        body,
        _q(_XHTML, "nav"),
        {_q(_EPUB, "type"): "toc", "id": "toc"},
    )
    heading = ET.SubElement(nav, _q(_XHTML, "h1"))
    heading.text = _toc_heading(book.language)
    ordered = ET.SubElement(nav, _q(_XHTML, "ol"))
    for href, label in toc:
        item = ET.SubElement(ordered, _q(_XHTML, "li"))
        link = ET.SubElement(item, _q(_XHTML, "a"), {"href": href})
        link.text = label

    landmarks = ET.SubElement(
        body,
        _q(_XHTML, "nav"),
        {_q(_EPUB, "type"): "landmarks", "id": "landmarks"},
    )
    landmark_list = ET.SubElement(landmarks, _q(_XHTML, "ol"))
    _landmark(landmark_list, "cover", "cover.xhtml", "Capa" if is_portuguese(book.language) else "Cover")
    if book.chapters:
        _landmark(
            landmark_list,
            "bodymatter",
            toc[0][0],
            book.chapters[0].title,
        )
    return _xml_bytes(html, _XHTML, {"epub": _EPUB}, doctype="<!DOCTYPE html>")


def _landmark(parent: ET.Element, epub_type: str, href: str, label: str) -> None:
    item = ET.SubElement(parent, _q(_XHTML, "li"))
    link = ET.SubElement(
        item,
        _q(_XHTML, "a"),
        {"href": href, _q(_EPUB, "type"): epub_type},
    )
    link.text = label


def _cover_xhtml(book: Book) -> bytes:
    label = "Capa" if is_portuguese(book.language) else "Cover"
    html = _html_root(book.language)
    head = ET.SubElement(html, _q(_XHTML, "head"))
    _head_common(head, label)
    body = ET.SubElement(html, _q(_XHTML, "body"))
    section = ET.SubElement(
        body,
        _q(_XHTML, "section"),
        {"class": "cover", _q(_EPUB, "type"): "cover"},
    )
    ET.SubElement(
        section,
        _q(_XHTML, "img"),
        {"src": "cover.jpg", "alt": label},
    )
    return _xml_bytes(html, _XHTML, {"epub": _EPUB}, doctype="<!DOCTYPE html>")


def _chapter_xhtml(book: Book, chapter: Chapter, image_names: list[str]) -> bytes:
    html = _html_root(book.language)
    head = ET.SubElement(html, _q(_XHTML, "head"))
    _head_common(head, chapter.title)
    body = ET.SubElement(html, _q(_XHTML, "body"), {_q(_EPUB, "type"): "bodymatter"})
    section = ET.SubElement(body, _q(_XHTML, "section"), {_q(_EPUB, "type"): "chapter"})
    heading = ET.SubElement(section, _q(_XHTML, "h1"))
    heading.text = chapter.title
    for block in chapter.blocks:
        _append_block(section, block, image_names, book.language)
    return _xml_bytes(html, _XHTML, {"epub": _EPUB}, doctype="<!DOCTYPE html>")


def _append_block(parent: ET.Element, block: Block, image_names: list[str], language: str) -> None:
    if block.kind == "h2":
        heading = ET.SubElement(parent, _q(_XHTML, "h2"))
        heading.text = block.text
        return
    if block.kind == "img" and block.image_index is not None:
        paragraph = ET.SubElement(parent, _q(_XHTML, "p"))
        alt = _image_alt(language, block.image_index + 1)
        ET.SubElement(
            paragraph,
            _q(_XHTML, "img"),
            {"src": image_names[block.image_index], "alt": alt},
        )
        return
    if block.kind == "p" and block.text:
        paragraph = ET.SubElement(parent, _q(_XHTML, "p"))
        node: ET.Element = paragraph
        if block.bold:
            node = ET.SubElement(node, _q(_XHTML, "strong"))
        if block.italic:
            node = ET.SubElement(node, _q(_XHTML, "em"))
        node.text = block.text


def _html_root(language: str) -> ET.Element:
    html = ET.Element(_q(_XHTML, "html"))
    html.set(_q(_XML, "lang"), language)
    html.set("lang", language)
    return html


def _head_common(head: ET.Element, title: str) -> None:
    ET.SubElement(head, _q(_XHTML, "meta"), {"charset": "utf-8"})
    title_el = ET.SubElement(head, _q(_XHTML, "title"))
    title_el.text = title
    ET.SubElement(
        head,
        _q(_XHTML, "link"),
        {"rel": "stylesheet", "type": "text/css", "href": "style.css"},
    )


def _toc_heading(language: str) -> str:
    return "Sumário" if is_portuguese(language) else "Contents"


def _image_alt(language: str, number: int) -> str:
    if is_portuguese(language):
        return f"Imagem {number}"
    return f"Image {number}"


def _q(namespace: str, tag: str) -> str:
    return f"{{{namespace}}}{tag}"


def _xml_bytes(
    element: ET.Element,
    default_ns: str,
    extra_ns: dict[str, str] | None = None,
    doctype: str | None = None,
) -> bytes:
    ET.register_namespace("", default_ns)
    for prefix, uri in (extra_ns or {}).items():
        ET.register_namespace(prefix, uri)
    ET.indent(element, space="  ")
    payload = ET.tostring(element, encoding="utf-8", xml_declaration=True)
    if doctype:
        declaration, _, rest = payload.partition(b"?>")
        payload = declaration + b"?>\n" + doctype.encode("ascii") + b"\n" + rest.lstrip(b"\n")
    if not payload.endswith(b"\n"):
        payload += b"\n"
    return payload
