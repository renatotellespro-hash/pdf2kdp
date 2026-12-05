"""Chapter detection without opening a PDF."""

from pdf2kdp.models import Line, Page, SourceDocument
from pdf2kdp.structure import build_book


def _line(text, size, top, bottom, page, bold=False):
    return Line(text, size, bold, False, top, bottom, page)


def _book(pages, **kwargs):
    document = SourceDocument("Título", "Ana", pages, "livro.pdf")
    return build_book(
        document,
        title=kwargs.get("title", "Título"),
        author="Ana",
        language=kwargs.get("language", "pt-BR"),
        skip_first_page_in_body=kwargs.get("skip", False),
    )


def test_headings_become_chapters_and_running_headers_drop():
    pages = [
        Page(0, 612, 792, [_line("A Capa", 28, 200, 230, 0, bold=True)]),
        Page(
            1,
            612,
            792,
            [
                _line("CABECALHO", 9, 10, 20, 1),
                _line("Capítulo 1", 22, 80, 104, 1, bold=True),
                _line("Primeira linha do texto", 12, 120, 132, 1),
                _line("continua na mesma frase.", 12, 134, 146, 1),
                _line("12", 9, 760, 772, 1),
            ],
        ),
        Page(
            2,
            612,
            792,
            [
                _line("CABECALHO", 9, 10, 20, 2),
                _line("Capítulo 2", 22, 80, 104, 2, bold=True),
                _line("Outro capítulo.", 12, 120, 132, 2),
                _line("13", 9, 760, 772, 2),
            ],
        ),
        Page(
            3,
            612,
            792,
            [
                _line("CABECALHO", 9, 10, 20, 3),
                _line("mais texto do segundo", 12, 120, 132, 3),
                _line("14", 9, 760, 772, 3),
            ],
        ),
    ]
    book = _book(pages, skip=True)
    assert [chapter.title for chapter in book.chapters] == ["Capítulo 1", "Capítulo 2"]
    first = book.chapters[0]
    assert first.blocks[0].text == "Primeira linha do texto continua na mesma frase."
    blob = " ".join(block.text for chapter in book.chapters for block in chapter.blocks)
    assert "CABECALHO" not in blob
    assert blob.strip().split()[-1] not in {"12", "13", "14"}
    assert "mais texto do segundo" in book.chapters[1].blocks[-1].text


def test_page_breaks_when_there_are_no_headings():
    pages = [
        Page(0, 612, 792, [_line("Texto simples da primeira página.", 12, 100, 112, 0)]),
        Page(1, 612, 792, [_line("Texto simples da segunda página.", 12, 100, 112, 1)]),
    ]
    book = _book(pages)
    assert [chapter.title for chapter in book.chapters] == ["Página 1", "Página 2"]

    english = _book(pages, language="en")
    assert [chapter.title for chapter in english.chapters] == ["Page 1", "Page 2"]


def test_sentence_starting_with_parte_stays_body_text():
    pages = [
        Page(
            0,
            612,
            792,
            [
                _line("Parte da equipe chegou cedo.", 12, 100, 112, 0),
                _line("O resto do parágrafo segue aqui.", 12, 130, 142, 0),
            ],
        )
    ]
    book = _book(pages)
    assert book.chapters[0].title == "Página 1"
    assert "Parte da equipe chegou cedo." in book.chapters[0].blocks[0].text


def test_hyphenation_and_front_matter():
    pages = [
        Page(0, 612, 792, [_line("Introdução", 12, 80, 94, 0, bold=True)]),
        Page(
            1,
            612,
            792,
            [
                _line("Uma pala-", 12, 100, 112, 1),
                _line("vra longa no parágrafo.", 12, 114, 126, 1),
            ],
        ),
    ]
    book = _book(pages)
    assert book.chapters[0].title == "Introdução"
    assert book.chapters[0].blocks[0].text == "Uma palavra longa no parágrafo."


def test_skip_first_page_drops_only_the_cover_text():
    pages = [
        Page(0, 612, 792, [_line("Só a capa", 28, 200, 230, 0, bold=True)]),
        Page(
            1,
            612,
            792,
            [
                _line("Capítulo 1", 22, 80, 104, 1, bold=True),
                _line("Miolo do capítulo com texto suficiente para definir o corpo.", 12, 120, 132, 1),
            ],
        ),
    ]
    kept = _book(pages, skip=False)
    skipped = _book(pages, skip=True)
    assert kept.chapters[0].title == "Só a capa"
    assert [chapter.title for chapter in skipped.chapters] == ["Capítulo 1"]
