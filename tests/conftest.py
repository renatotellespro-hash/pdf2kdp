"""Shared fixtures: small text PDFs generated in the test process."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.pdfgen import headed_book_pdf, landscape_pdf, plain_book_pdf


@pytest.fixture
def headed_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "meu livro.pdf"
    path.write_bytes(headed_book_pdf())
    return path


@pytest.fixture
def plain_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "simples.pdf"
    path.write_bytes(plain_book_pdf())
    return path


@pytest.fixture
def landscape_pdf_path(tmp_path: Path) -> Path:
    path = tmp_path / "largo.pdf"
    path.write_bytes(landscape_pdf())
    return path
