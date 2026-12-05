# Contributing to pdf2kdp

Thanks for helping. Reports and pull requests in English or Portuguese are both welcome.

## Setup

pdf2kdp needs Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

## Tests

Tests build small PDFs in memory, then convert and check them. They do not need a network connection or epubcheck.

```bash
python -m pytest
```

GitHub Actions runs that suite on Python 3.10, 3.11, and 3.12.

If you have [epubcheck](https://github.com/w3c/epubcheck) on `PATH` (or set `EPUBCHECK_JAR` to its jar and have Java), `pdf2kdp check` uses it. The test suite covers the structural fallback either way. A useful extra check before a conversion change:

```bash
pdf2kdp convert sample.pdf -o /tmp/kdp --skip-first-page-in-body
pdf2kdp check /tmp/kdp/sample.epub
```

## Pull requests

- Keep the license MIT. Do not add AGPL dependencies such as PyMuPDF or ebooklib. See the README for the libraries this project uses instead.
- Add or update a test when you change conversion, cover geometry, or validation.
- Describe user-visible changes in `CHANGELOG.md` under the next version.

## Bugs

Open a GitHub issue with the command you ran, the pdf2kdp and Python versions, and what you expected. Do not attach manuscripts you do not have the rights to share. A tiny PDF that reproduces the problem is ideal.

By submitting a contribution you agree that it is licensed under the MIT License in `LICENSE`.
