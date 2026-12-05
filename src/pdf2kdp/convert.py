"""Convert one PDF, or every PDF in a folder, into KDP files."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pdf2kdp.cover import render_cover
from pdf2kdp.epub import write_epub
from pdf2kdp.errors import Pdf2KdpError
from pdf2kdp.extract import ensure_pdf, read_pdf
from pdf2kdp.structure import build_book

_LANG_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")


@dataclass
class ConvertResult:
    cover_path: Path
    epub_path: Path | None
    chapters: int


def convert_pdf(
    pdf_path: Path,
    output_dir: Path,
    *,
    title: str | None = None,
    author: str | None = None,
    language: str = "pt-BR",
    skip_first_page_in_body: bool = False,
    cover_only: bool = False,
) -> ConvertResult:
    """Write a KDP cover, and an EPUB unless ``cover_only`` is set."""

    pdf_path = ensure_pdf(pdf_path)
    output_dir = Path(output_dir)
    _validate_language(language)
    if output_dir.exists() and not output_dir.is_dir():
        raise Pdf2KdpError(f"Output path is not a directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    epub_path, cover_path = output_paths(pdf_path, output_dir)
    cover = render_cover(pdf_path)
    cover_path.write_bytes(cover)
    if cover_only:
        return ConvertResult(cover_path=cover_path, epub_path=None, chapters=0)

    document = read_pdf(pdf_path)
    book = build_book(
        document,
        title=title or document.title or pdf_path.stem,
        author=author or document.author or "Unknown",
        language=language,
        skip_first_page_in_body=skip_first_page_in_body,
    )
    write_epub(epub_path, book, cover)
    return ConvertResult(cover_path=cover_path, epub_path=epub_path, chapters=len(book.chapters))


def convert_folder(
    folder: Path,
    output_dir: Path | None,
    *,
    title: str | None = None,
    author: str | None = None,
    language: str = "pt-BR",
    skip_first_page_in_body: bool = False,
    cover_only: bool = False,
) -> tuple[list[ConvertResult], list[tuple[Path, str]]]:
    """Convert every PDF directly inside ``folder``.

    Returns successes and a list of ``(pdf, error message)`` failures.
    ``title`` and ``author``, when set, apply to every file. Subfolders are
    not searched.
    """

    folder = Path(folder)
    if not folder.is_dir():
        raise Pdf2KdpError(f"Not a directory: {folder}")
    pdfs = sorted(path for path in folder.iterdir() if path.is_file() and path.suffix.lower() == ".pdf")
    if not pdfs:
        raise Pdf2KdpError(f"No PDF files in {folder}")
    destination = Path(output_dir) if output_dir is not None else folder
    results: list[ConvertResult] = []
    failures: list[tuple[Path, str]] = []
    for pdf in pdfs:
        try:
            results.append(
                convert_pdf(
                    pdf,
                    destination,
                    title=title,
                    author=author,
                    language=language,
                    skip_first_page_in_body=skip_first_page_in_body,
                    cover_only=cover_only,
                )
            )
        except Pdf2KdpError as exc:
            failures.append((pdf, str(exc)))
        except Exception as exc:
            failures.append((pdf, f"{type(exc).__name__}: {exc}"))
    return results, failures


def output_paths(pdf_path: Path, output_dir: Path) -> tuple[Path, Path]:
    stem = safe_stem(pdf_path.stem)
    return output_dir / f"{stem}.epub", output_dir / f"{stem}-cover.jpg"


def safe_stem(stem: str) -> str:
    """Make a file stem that is safe as a single path component."""

    cleaned = stem.strip()
    cleaned = re.sub(r"\s+", "-", cleaned)
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", cleaned)
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip(".-")
    return cleaned[:120] or "book"


def _validate_language(language: str) -> None:
    if not _LANG_RE.match(language):
        raise Pdf2KdpError(
            f"Language must be a BCP 47 tag such as pt-BR or en (got {language!r})"
        )
