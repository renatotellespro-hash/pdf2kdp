"""Read text, embedded images, and metadata from a text-based PDF.

Layout is recovered as a single column: characters become lines from top to
bottom. Scanned pages without a text layer contribute their images only.
"""

from __future__ import annotations

import io
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from pdf2kdp.errors import Pdf2KdpError
from pdf2kdp.models import Line, Page, RawImage, SourceDocument
from pdf2kdp.textutil import clean_text

_MIN_IMAGE_PX = 24
_MIN_IMAGE_PT = 24.0


@dataclass
class _ExtractedImage:
    key: str
    data: bytes
    media_type: str


def ensure_pdf(path: Path) -> Path:
    """Return ``path`` when it is an existing PDF file."""

    path = Path(path)
    if not path.is_file():
        raise Pdf2KdpError(f"PDF not found: {path}")
    with path.open("rb") as handle:
        magic = handle.read(5)
    if magic != b"%PDF-":
        raise Pdf2KdpError(f"Not a PDF file: {path}")
    return path


def read_pdf(path: Path) -> SourceDocument:
    """Open ``path`` and return its text, images, and metadata."""

    path = ensure_pdf(path)
    try:
        reader = PdfReader(str(path))
    except PdfReadError as exc:
        raise Pdf2KdpError(f"Could not read PDF: {path.name}") from exc
    if reader.is_encrypted:
        raise Pdf2KdpError(f"PDF is encrypted and cannot be converted: {path.name}")

    images = _images_by_page(reader)
    try:
        with pdfplumber.open(str(path)) as pdf:
            title, author = _metadata(reader, pdf.metadata)
            if not pdf.pages:
                raise Pdf2KdpError(f"PDF has no pages: {path.name}")
            pages = [
                _read_page(index, plumber_page, images.get(index, []))
                for index, plumber_page in enumerate(pdf.pages)
            ]
    except Pdf2KdpError:
        raise
    except Exception as exc:
        raise Pdf2KdpError(f"Could not extract text from {path.name}: {exc}") from exc

    return SourceDocument(
        title=title,
        author=author,
        pages=pages,
        source_name=path.name,
    )


def _metadata(reader: PdfReader, plumber_meta: dict | None) -> tuple[str | None, str | None]:
    title = None
    author = None
    info = reader.metadata
    if info is not None:
        title = clean_text(getattr(info, "title", None)) or None
        author = clean_text(getattr(info, "author", None)) or None
    if plumber_meta:
        title = title or clean_text(plumber_meta.get("Title")) or None
        author = author or clean_text(plumber_meta.get("Author")) or None
    return title, author


def _images_by_page(reader: PdfReader) -> dict[int, list[_ExtractedImage]]:
    found: dict[int, list[_ExtractedImage]] = defaultdict(list)
    for index, page in enumerate(reader.pages):
        try:
            images = list(page.images)
        except Exception:
            continue
        for image in images:
            data = getattr(image, "data", None) or b""
            normalized = _normalize_image(data)
            if normalized is None:
                continue
            blob, media_type = normalized
            found[index].append(
                _ExtractedImage(
                    key=_image_key(str(getattr(image, "name", "") or "")),
                    data=blob,
                    media_type=media_type,
                )
            )
    return found


def _image_key(name: str) -> str:
    name = name.strip().lstrip("/")
    name = re.sub(r"\.(?:jpe?g|png|tif|tiff|jp2)$", "", name, flags=re.IGNORECASE)
    return name.casefold()


def _normalize_image(data: bytes) -> tuple[bytes, str] | None:
    if not data:
        return None
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            if image.width < _MIN_IMAGE_PX or image.height < _MIN_IMAGE_PX:
                return None
            has_alpha = image.mode in {"RGBA", "LA"} or (
                image.mode == "P" and "transparency" in image.info
            )
            buffer = io.BytesIO()
            if has_alpha:
                image.convert("RGBA").save(buffer, format="PNG", optimize=True)
                return buffer.getvalue(), "image/png"
            image.convert("RGB").save(buffer, format="JPEG", quality=90, optimize=True)
            return buffer.getvalue(), "image/jpeg"
    except Exception:
        return None


def _read_page(index: int, plumber_page, extracted: list[_ExtractedImage]) -> Page:
    width = float(plumber_page.width or 0)
    height = float(plumber_page.height or 0)
    lines = _group_lines(list(plumber_page.chars or []), index)
    images = _place_images(list(plumber_page.images or []), extracted)
    return Page(index=index, width=width, height=height, lines=lines, images=images)


def _place_images(metas: list[dict], extracted: list[_ExtractedImage]) -> list[RawImage]:
    usable = []
    for meta in metas:
        width = float(meta.get("width") or 0)
        height = float(meta.get("height") or 0)
        if width < _MIN_IMAGE_PT or height < _MIN_IMAGE_PT:
            continue
        usable.append(meta)
    usable.sort(key=lambda meta: (float(meta.get("top") or 0), float(meta.get("x0") or 0)))

    pools: dict[str, list[_ExtractedImage]] = defaultdict(list)
    for item in extracted:
        pools[item.key].append(item)
    used: set[int] = set()

    def take(name: str) -> _ExtractedImage | None:
        bucket = pools.get(_image_key(name), [])
        while bucket:
            item = bucket.pop(0)
            if id(item) not in used:
                used.add(id(item))
                return item
        for item in extracted:
            if id(item) not in used:
                used.add(id(item))
                return item
        return None

    placed: list[RawImage] = []
    if usable:
        for meta in usable:
            item = take(str(meta.get("name") or ""))
            if item is None:
                break
            placed.append(
                RawImage(
                    top=float(meta.get("top") or 0),
                    data=item.data,
                    media_type=item.media_type,
                )
            )
        return placed

    for item in extracted:
        placed.append(RawImage(top=1e9, data=item.data, media_type=item.media_type))
    return placed


def _group_lines(chars: list[dict], page_index: int) -> list[Line]:
    usable = []
    for char in chars:
        text = char.get("text")
        if not text:
            continue
        try:
            size = float(char.get("size") or 0)
        except (TypeError, ValueError):
            continue
        if size <= 0:
            continue
        usable.append(char)
    if not usable:
        return []

    usable.sort(key=lambda char: (float(char.get("top") or 0), float(char.get("x0") or 0)))
    groups: list[list[dict]] = []
    current: list[dict] = []
    anchor_top = 0.0
    anchor_size = 12.0
    for char in usable:
        top = float(char.get("top") or 0)
        size = float(char.get("size") or anchor_size)
        if not current:
            current = [char]
            anchor_top = top
            anchor_size = size
            continue
        tolerance = max(2.5, min(anchor_size, size, 20.0) * 0.45)
        if abs(top - anchor_top) <= tolerance:
            current.append(char)
        else:
            groups.append(current)
            current = [char]
            anchor_top = top
            anchor_size = size
    if current:
        groups.append(current)

    lines: list[Line] = []
    for group in groups:
        line = _line_from_chars(group, page_index)
        if line is not None:
            lines.append(line)
    return lines


def _line_from_chars(chars: list[dict], page_index: int) -> Line | None:
    ordered = sorted(chars, key=lambda char: float(char.get("x0") or 0))
    parts: list[str] = []
    previous_x1: float | None = None
    sizes: list[float] = []
    tops: list[float] = []
    bottoms: list[float] = []
    bold_count = 0
    italic_count = 0

    for char in ordered:
        text = str(char.get("text") or "")
        size = float(char.get("size") or 12)
        x0 = float(char.get("x0") or 0)
        x1 = float(char.get("x1") or x0)
        if previous_x1 is not None and text != " ":
            gap = x0 - previous_x1
            if gap > max(1.15, size * 0.22) and (not parts or not parts[-1].endswith(" ")):
                parts.append(" ")
        parts.append(text)
        previous_x1 = x1
        sizes.append(size)
        tops.append(float(char.get("top") or 0))
        bottoms.append(float(char.get("bottom") or 0))
        bold, italic = _font_style(str(char.get("fontname") or ""))
        bold_count += int(bold)
        italic_count += int(italic)

    text = clean_text("".join(parts))
    if not text:
        return None
    count = max(1, len(ordered))
    return Line(
        text=text,
        size=float(statistics.median(sizes)),
        bold=bold_count > count * 0.6,
        italic=italic_count > count * 0.6,
        top=min(tops) if tops else 0.0,
        bottom=max(bottoms) if bottoms else 0.0,
        page_index=page_index,
    )


def _font_style(font_name: str) -> tuple[bool, bool]:
    name = font_name.casefold()
    bold = any(token in name for token in ("bold", "black", "heavy", "semibold", "demi"))
    italic = any(token in name for token in ("italic", "oblique", "slant"))
    return bold, italic
