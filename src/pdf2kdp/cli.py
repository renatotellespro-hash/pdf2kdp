"""Command-line interface for pdf2kdp."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pdf2kdp import __version__
from pdf2kdp.check import check_epub
from pdf2kdp.convert import convert_folder, convert_pdf
from pdf2kdp.errors import Pdf2KdpError


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Returns a process exit code."""

    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "convert":
            return _cmd_convert(args)
        if args.command == "batch":
            return _cmd_batch(args)
        if args.command == "check":
            return _cmd_check(args)
    except Pdf2KdpError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"error: unknown command {args.command}", file=sys.stderr)
    return 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pdf2kdp",
        description="Convert PDF ebooks into Amazon KDP-ready EPUB 3 files and covers.",
    )
    parser.add_argument("--version", action="version", version=f"pdf2kdp {__version__}")
    subcommands = parser.add_subparsers(dest="command", required=True)

    convert = subcommands.add_parser(
        "convert",
        help="Convert one PDF into an EPUB and a KDP cover",
    )
    convert.add_argument("pdf", type=Path, help="Input PDF")
    convert.add_argument("-o", "--output", type=Path, required=True, help="Output directory")
    _add_book_options(convert)

    batch = subcommands.add_parser("batch", help="Convert every PDF in a folder")
    batch.add_argument("folder", type=Path, help="Folder of PDF files")
    batch.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output directory (default: the input folder)",
    )
    _add_book_options(batch)

    check = subcommands.add_parser(
        "check",
        help="Validate an EPUB with epubcheck, or structural checks if it is not installed",
    )
    check.add_argument("epub", type=Path, help="EPUB file to validate")
    return parser


def _add_book_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--title", help="Book title (default: PDF metadata, then the file name)")
    parser.add_argument("--author", help="Author (default: PDF metadata, then Unknown)")
    parser.add_argument(
        "--lang",
        default="pt-BR",
        help="BCP 47 language tag (default: %(default)s)",
    )
    parser.add_argument(
        "--skip-first-page-in-body",
        action="store_true",
        help="Use page 1 as the cover only and omit its text from the EPUB",
    )
    parser.add_argument(
        "--cover-only",
        action="store_true",
        help="Write the KDP cover JPEG and skip the EPUB",
    )


def _book_options(args: argparse.Namespace) -> dict:
    return {
        "title": args.title,
        "author": args.author,
        "language": args.lang,
        "skip_first_page_in_body": args.skip_first_page_in_body,
        "cover_only": args.cover_only,
    }


def _cmd_convert(args: argparse.Namespace) -> int:
    result = convert_pdf(args.pdf, args.output, **_book_options(args))
    print(f"cover: {result.cover_path}")
    if result.epub_path is not None:
        print(f"epub:  {result.epub_path} ({result.chapters} chapters)")
    return 0


def _cmd_batch(args: argparse.Namespace) -> int:
    results, failures = convert_folder(args.folder, args.output, **_book_options(args))
    for result in results:
        print(f"cover: {result.cover_path}")
        if result.epub_path is not None:
            print(f"epub:  {result.epub_path} ({result.chapters} chapters)")
    for pdf, message in failures:
        print(f"error: {pdf.name}: {message}", file=sys.stderr)
    print(f"batch: {len(results)} converted, {len(failures)} failed")
    return 1 if failures else 0


def _cmd_check(args: argparse.Namespace) -> int:
    result = check_epub(args.epub)
    if result.ok:
        print(f"OK {args.epub} ({result.engine})")
        return 0
    print(f"FAIL {args.epub}", file=sys.stderr)
    for message in result.messages:
        print(f"- {message}", file=sys.stderr)
    return 1
