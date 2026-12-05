"""CLI commands: convert, batch, and check."""

import os
import subprocess
import sys

import pytest

from pdf2kdp.cli import main
from tests.pdfgen import plain_book_pdf


def test_help_and_version():
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    with pytest.raises(SystemExit) as exc:
        main(["convert", "book.pdf"])
    assert exc.value.code == 2


def test_module_entry_point():
    env = dict(os.environ)
    env["PYTHONPATH"] = "src" + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    completed = subprocess.run(
        [sys.executable, "-m", "pdf2kdp", "--help"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode == 0
    assert "batch" in completed.stdout
    assert "check" in completed.stdout


def test_convert_command_prints_outputs(tmp_path, headed_pdf, capsys):
    code = main(["convert", str(headed_pdf), "-o", str(tmp_path / "out"), "--skip-first-page-in-body"])
    assert code == 0
    captured = capsys.readouterr()
    assert "meu-livro.epub" in captured.out
    assert "meu-livro-cover.jpg" in captured.out
    assert "2 chapters" in captured.out


def test_invalid_language_is_an_error(tmp_path, plain_pdf, capsys):
    code = main(["convert", str(plain_pdf), "-o", str(tmp_path), "--lang", "pt_BR"])
    assert code == 1
    assert "BCP 47" in capsys.readouterr().err


def test_batch_converts_every_pdf_and_reports_failures(tmp_path, capsys):
    folder = tmp_path / "books"
    folder.mkdir()
    (folder / "one.pdf").write_bytes(plain_book_pdf())
    (folder / "two.pdf").write_bytes(plain_book_pdf())
    (folder / "notes.txt").write_text("ignore me", encoding="utf-8")
    (folder / "bad.pdf").write_bytes(b"not a pdf")
    out = tmp_path / "kdp"
    code = main(["batch", str(folder), "-o", str(out), "--author", "Ana Sousa"])
    assert code == 1
    names = sorted(path.name for path in out.iterdir())
    assert names == ["one-cover.jpg", "one.epub", "two-cover.jpg", "two.epub"]
    captured = capsys.readouterr()
    assert "2 converted, 1 failed" in captured.out
    assert "bad.pdf" in captured.err


def test_batch_requires_a_folder_of_pdfs(tmp_path, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main(["batch", str(empty)]) == 1
    assert "No PDF" in capsys.readouterr().err
    assert main(["batch", str(tmp_path / "missing")]) == 1


def test_check_command_exit_codes(tmp_path, plain_pdf, capsys):
    out = tmp_path / "out"
    assert main(["convert", str(plain_pdf), "-o", str(out)]) == 0
    capsys.readouterr()
    epub = next(out.glob("*.epub"))
    assert main(["check", str(epub)]) == 0
    ok = capsys.readouterr().out
    assert "OK" in ok
    assert "structural" in ok

    junk = tmp_path / "nope.epub"
    junk.write_text("nope", encoding="utf-8")
    assert main(["check", str(junk)]) == 1
    assert "FAIL" in capsys.readouterr().err


def test_missing_pdf(tmp_path, capsys):
    assert main(["convert", str(tmp_path / "absent.pdf"), "-o", str(tmp_path)]) == 1
    assert "PDF not found" in capsys.readouterr().err
