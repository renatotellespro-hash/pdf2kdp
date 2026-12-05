"""Data passed between extraction, chapter building, and EPUB writing."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Line:
    """One visual line of text on a PDF page."""

    text: str
    size: float
    bold: bool
    italic: bool
    top: float
    bottom: float
    page_index: int
    role: str = "text"


@dataclass
class RawImage:
    """An embedded image, with its distance from the top of the page."""

    top: float
    data: bytes
    media_type: str


@dataclass
class Page:
    index: int
    width: float
    height: float
    lines: list[Line] = field(default_factory=list)
    images: list[RawImage] = field(default_factory=list)


@dataclass
class SourceDocument:
    """Text, images, and document info read from one PDF."""

    title: str | None
    author: str | None
    pages: list[Page]
    source_name: str


@dataclass
class Block:
    """A paragraph, heading, or image inside a chapter."""

    kind: str
    text: str = ""
    bold: bool = False
    italic: bool = False
    image_index: int | None = None


@dataclass
class Chapter:
    title: str
    blocks: list[Block] = field(default_factory=list)


@dataclass
class Book:
    """Reflowable book ready to be packed as EPUB 3."""

    title: str
    author: str
    language: str
    chapters: list[Chapter]
    images: list[tuple[bytes, str]]
