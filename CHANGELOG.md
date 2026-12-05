# Changelog

All notable changes to pdf2kdp are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-05

### Added

- `pdf2kdp convert` builds a reflowable EPUB 3 and a KDP ebook cover JPEG from a text-based PDF.
- Cover output is RGB, 1600×2560 (height/width 1.6), padded when the first page has another shape, and kept under 50 MB.
- Chapter breaks come from headings (size, bold titles, and labels such as "Capítulo") and fall back to page breaks.
- Embedded images are kept in the EPUB. The first page is the cover image.
- Options: `--title`, `--author`, `--lang` (default `pt-BR`), `--skip-first-page-in-body`, and `--cover-only`.
- `pdf2kdp batch` converts every PDF in a folder.
- `pdf2kdp check` runs epubcheck when it is installed, otherwise structural EPUB 3 checks.
- Pytest suite that generates its own sample PDFs, and GitHub Actions for Python 3.10–3.12.

[0.1.0]: https://github.com/renatotellespro-hash/pdf2kdp/releases/tag/v0.1.0
