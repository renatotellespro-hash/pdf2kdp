"""Turn extracted PDF lines into reflowable chapters.

Headings come from larger or bold title lines and from lines that start with
words such as "Capítulo" or "Chapter". When a book has no headings, each page
becomes its own chapter.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import replace

from pdf2kdp.models import Block, Book, Chapter, Line, Page, RawImage, SourceDocument
from pdf2kdp.textutil import clean_text, is_portuguese

_CHAPTER_RE = re.compile(
    r"(?:cap[ií]tulos?|chapters?|chapitres?|partes?|parts?|livros?|books?|"
    r"se[cç][aã]o|sec[cç][aã]o|sections?|unidades?|units?|aulas?|"
    r"li[cç][aã]o|lessons?)\b",
    re.IGNORECASE,
)
_FRONT_MATTER_RE = re.compile(
    r"(?:introdu[cç][aã]o|pref[aá]cio|pr[oó]logo|ep[ií]logo|conclus[aã]o|"
    r"agradecimentos|sum[aá]rio|introduction|preface|prologue|epilogue|"
    r"conclusion|acknowledgements?|contents)",
    re.IGNORECASE,
)
_PAGE_NUMBER_RE = re.compile(
    r"^(?:\d{1,4}|[ivxlcdm]{1,8}|(?:p[aá]gina|page)\s+\d{1,4})$",
    re.IGNORECASE,
)
_SENTENCE_END = set(".!?:;…\"”»)]}")


class _ImageStore:
    def __init__(self) -> None:
        self.items: list[tuple[bytes, str]] = []
        self._index: dict[str, int] = {}

    def add(self, data: bytes, media_type: str) -> int:
        digest = hashlib.sha256(data).hexdigest()
        found = self._index.get(digest)
        if found is not None:
            return found
        self._index[digest] = len(self.items)
        self.items.append((data, media_type))
        return self._index[digest]


def build_book(
    document: SourceDocument,
    *,
    title: str,
    author: str,
    language: str,
    skip_first_page_in_body: bool,
) -> Book:
    """Build chapters from ``document`` using the resolved metadata."""

    pages = _clone_pages(document.pages, skip_first=skip_first_page_in_body)
    _mark_furniture(pages)
    _classify_lines(pages)
    store = _ImageStore()
    if _should_use_headings(pages):
        chapters = _chapters_from_headings(pages, language, store)
    else:
        chapters = _chapters_from_pages(pages, language, store)
    return Book(
        title=clean_text(title) or "Untitled",
        author=clean_text(author) or "Unknown",
        language=language,
        chapters=chapters,
        images=store.items,
    )


def _clone_pages(pages: list[Page], *, skip_first: bool) -> list[Page]:
    cloned: list[Page] = []
    for page in pages:
        if skip_first and page.index == 0:
            continue
        lines = [replace(line, role="text") for line in page.lines]
        cloned.append(
            Page(
                index=page.index,
                width=page.width,
                height=page.height,
                lines=lines,
                images=list(page.images),
            )
        )
    return cloned


def _mark_furniture(pages: list[Page]) -> None:
    """Drop running headers, footers, and page numbers."""

    top_counts: dict[str, int] = {}
    bottom_counts: dict[str, int] = {}
    for page in pages:
        if page.height <= 0:
            continue
        seen_top: set[str] = set()
        seen_bottom: set[str] = set()
        for line in page.lines:
            key = line.text.casefold()
            if len(key) < 2:
                continue
            if line.top <= page.height * 0.08 and key not in seen_top:
                top_counts[key] = top_counts.get(key, 0) + 1
                seen_top.add(key)
            if line.bottom >= page.height * 0.92 and key not in seen_bottom:
                bottom_counts[key] = bottom_counts.get(key, 0) + 1
                seen_bottom.add(key)

    repeated: set[str] = set()
    if len(pages) >= 3:
        threshold = max(3, math.ceil(len(pages) * 0.6))
        repeated = {
            key for key, count in top_counts.items() if count >= threshold
        } | {key for key, count in bottom_counts.items() if count >= threshold}

    for page in pages:
        if page.height <= 0:
            continue
        for line in page.lines:
            in_top = line.top <= page.height * 0.08
            in_bottom = line.bottom >= page.height * 0.92
            if (in_top or in_bottom) and _PAGE_NUMBER_RE.match(line.text):
                line.role = "furniture"
            elif line.text.casefold() in repeated and (in_top or in_bottom):
                line.role = "furniture"


def _classify_lines(pages: list[Page]) -> None:
    body_size = _body_size(pages)
    for page in pages:
        for line in page.lines:
            if line.role != "text":
                continue
            text = line.text.strip()
            if not text:
                line.role = "blank"
                continue
            words = text.split()
            ratio = line.size / body_size if body_size else 1.0
            short = len(text) <= 140 and len(words) <= 18
            if short and _is_chapter_line(text, words, ratio, line.bold):
                line.role = "h1"
            elif short and _FRONT_MATTER_RE.fullmatch(text):
                line.role = "h1"
            elif short and ratio >= 1.28:
                line.role = "h1"
            elif short and (
                ratio >= 1.15
                or (line.bold and len(words) <= 12 and _looks_like_title(text))
            ):
                line.role = "h2"
            else:
                line.role = "body"


def _is_chapter_line(text: str, words: list[str], ratio: float, bold: bool) -> bool:
    if not _CHAPTER_RE.match(text):
        return False
    if len(text) > 120 or len(words) > 14:
        return False
    if text.endswith(".") and len(words) > 3 and ratio < 1.2 and not bold:
        return False
    return True


def _looks_like_title(text: str) -> bool:
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return False
    upper = sum(1 for char in letters if char.isupper()) / len(letters)
    if text.endswith(".") and upper < 0.8:
        return False
    return upper > 0.7 or text.istitle()


def _body_size(pages: list[Page]) -> float:
    buckets: dict[float, int] = {}
    for page in pages:
        for line in page.lines:
            if line.role != "text" or len(line.text) < 2:
                continue
            key = round(line.size, 1)
            buckets[key] = buckets.get(key, 0) + len(line.text)
    if not buckets:
        return 12.0
    return max(buckets.items(), key=lambda item: item[1])[0]


def _should_use_headings(pages: list[Page]) -> bool:
    headings = [line for page in pages for line in page.lines if line.role == "h1"]
    if not headings:
        return False
    heading_chars = sum(len(line.text) for line in headings)
    body_chars = sum(len(line.text) for page in pages for line in page.lines if line.role == "body")
    if body_chars == 0:
        return True
    if heading_chars > body_chars and len(headings) > 3:
        return False
    return True


def _chapters_from_headings(pages: list[Page], language: str, store: _ImageStore) -> list[Chapter]:
    chapters: list[Chapter] = []
    title: str | None = None
    stream: list[tuple[str, object]] = []
    started = False

    def flush() -> None:
        nonlocal title, stream, started
        if not started:
            return
        blocks = _blocks_from_stream(stream, store)
        if blocks or title:
            chapters.append(Chapter(title=title or _opening_title(language), blocks=blocks))
        title = None
        stream = []
        started = False

    for page in pages:
        for kind, payload in _events(page):
            if kind == "h1":
                flush()
                title = str(payload)
                started = True
            else:
                if not started:
                    started = True
                    title = None
                stream.append((kind, payload))
    flush()
    return chapters


def _chapters_from_pages(pages: list[Page], language: str, store: _ImageStore) -> list[Chapter]:
    chapters: list[Chapter] = []
    for page in pages:
        events = []
        for kind, payload in _events(page):
            if kind == "h1":
                events.append(("h2", payload))
            else:
                events.append((kind, payload))
        blocks = _blocks_from_stream(events, store)
        if not blocks:
            continue
        chapters.append(Chapter(title=_page_title(language, page.index + 1), blocks=blocks))
    return chapters


def _events(page: Page) -> list[tuple[str, object]]:
    events: list[tuple[float, int, str, object]] = []
    for line in page.lines:
        if line.role == "h1":
            events.append((line.top, 0, "h1", clean_text(line.text)))
        elif line.role == "h2":
            events.append((line.top, 0, "h2", clean_text(line.text)))
        elif line.role == "body":
            events.append((line.top, 1, "line", line))
    for image in page.images:
        events.append((image.top, 2, "img", image))
    events.sort(key=lambda item: (item[0], item[1]))
    return [(kind, payload) for _, _, kind, payload in events]


def _blocks_from_stream(events: list[tuple[str, object]], store: _ImageStore) -> list[Block]:
    blocks: list[Block] = []
    buffer: list[Line] = []

    def flush() -> None:
        if not buffer:
            return
        text = _join_lines(buffer)
        if text:
            blocks.append(
                Block(
                    kind="p",
                    text=text,
                    bold=all(line.bold for line in buffer),
                    italic=all(line.italic for line in buffer),
                )
            )
        buffer.clear()

    for kind, payload in events:
        if kind == "img":
            flush()
            image = payload if isinstance(payload, RawImage) else None
            if image is not None:
                blocks.append(
                    Block(
                        kind="img",
                        image_index=store.add(image.data, image.media_type),
                    )
                )
        elif kind == "h2":
            flush()
            text = clean_text(str(payload))
            if text:
                blocks.append(Block(kind="h2", text=text))
        elif kind == "line" and isinstance(payload, Line):
            if buffer and not _same_paragraph(buffer[-1], payload):
                flush()
            buffer.append(payload)
    flush()
    return blocks


def _same_paragraph(previous: Line, line: Line) -> bool:
    if line.page_index != previous.page_index:
        return _continues_sentence(previous.text, line.text)
    gap = line.top - previous.bottom
    line_height = max(1.0, previous.bottom - previous.top)
    return gap <= line_height * 0.85


def _continues_sentence(previous: str, following: str) -> bool:
    previous = previous.rstrip()
    following = following.lstrip()
    if not previous or not following:
        return False
    if previous.endswith("-") and following[0].isalpha():
        return True
    if previous[-1] in _SENTENCE_END:
        return False
    return following[0].islower()


def _join_lines(lines: list[Line]) -> str:
    result = ""
    for line in lines:
        text = clean_text(line.text)
        if not text:
            continue
        if not result:
            result = text
            continue
        if result.endswith("-") and text[0].islower():
            result = result[:-1] + text
        else:
            result = f"{result} {text}"
    return result


def _opening_title(language: str) -> str:
    return "Início" if is_portuguese(language) else "Opening"


def _page_title(language: str, number: int) -> str:
    if is_portuguese(language):
        return f"Página {number}"
    return f"Page {number}"
