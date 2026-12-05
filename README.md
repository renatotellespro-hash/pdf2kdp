# pdf2kdp

[![CI](https://github.com/renatotellespro-hash/pdf2kdp/actions/workflows/ci.yml/badge.svg)](https://github.com/renatotellespro-hash/pdf2kdp/actions/workflows/ci.yml)

pdf2kdp turns a text-based PDF ebook into the two files Amazon KDP asks for: a reflowable EPUB 3 and a cover JPEG. It is aimed at books whose first page is the cover, including books in Portuguese (`pt-BR` is the default language).

```bash
pdf2kdp convert livro.pdf -o dist/ --skip-first-page-in-body
```

That writes:

```text
dist/
  livro.epub
  livro-cover.jpg
```

The EPUB carries the title, author, and language, splits the book into chapters, and keeps embedded images. The JPEG is the first PDF page, fitted to KDP's ebook cover size.

## Install

Python 3.10 or newer.

From a checkout, or from GitHub:

```bash
pipx install git+https://github.com/renatotellespro-hash/pdf2kdp.git
```

`pip install` of the same URL works too. Inside a clone:

```bash
pip install .
```

Either install puts a `pdf2kdp` command on your `PATH`. After a release is published on PyPI, `pipx install pdf2kdp` is enough.

## Convert one book

```bash
pdf2kdp convert livro.pdf -o dist/ \
  --title "O coração e a ação" \
  --author "Ana Sousa" \
  --lang pt-BR \
  --skip-first-page-in-body
```

| Option | Meaning |
| --- | --- |
| `-o`, `--output` | Directory to write. Created if needed. |
| `--title` | Title stored in the EPUB. Default: the PDF's title, then the file name. |
| `--author` | Author stored in the EPUB. Default: the PDF's author, then `Unknown`. |
| `--lang` | BCP 47 language tag. Default: `pt-BR`. |
| `--skip-first-page-in-body` | Use page 1 only as the cover image, and leave its text out of the chapters. |
| `--cover-only` | Write the JPEG and skip the EPUB. |

File names come from the PDF name: `Meu Livro.pdf` becomes `Meu-Livro.epub` and `Meu-Livro-cover.jpg`.

Without `--title` or `--author`, pdf2kdp reads the PDF info dictionary. A file named `ensaio.pdf` with no metadata becomes a book titled `ensaio` by `Unknown`.

`--skip-first-page-in-body` is the right flag when page 1 is only the cover. Without it, that page is still the cover image and its text is also a chapter.

## Batch

```bash
pdf2kdp batch manuscritos/ -o dist/ --author "Ana Sousa" --skip-first-page-in-body
```

Every `.pdf` sitting directly in `manuscritos/` is converted. Subfolders are left alone. A `.txt` file in the same folder is ignored. If you omit `-o`, the EPUB and cover are written next to each PDF.

`--title` and `--author`, when you pass them, are applied to every file. Leave `--title` unset if each PDF should keep its own title.

If one file fails, the others are still converted. The command exits with status 1 when any file failed.

## Check an EPUB

```bash
pdf2kdp check dist/livro.epub
```

When [epubcheck](https://github.com/w3c/epubcheck) is on `PATH`, pdf2kdp runs it. You can also point `EPUBCHECK_JAR` at the jar and have `java` available. Otherwise pdf2kdp checks the EPUB structure itself: the uncompressed `mimetype` entry, `container.xml`, the EPUB 3 package metadata, the manifest and spine, the navigation document, the cover image, and that every XHTML part is well-formed XML.

```text
OK dist/livro.epub (structural)
```

The exit status is 0 when the file passes and 1 when it does not.

## What the EPUB contains

The package is a reflowable EPUB 3:

- `dc:title`, `dc:creator`, `dc:language`, and `dcterms:modified`
- a navigation document and an NCX table of contents, so older KDP tooling can still see the chapters
- the first page as `cover.jpg`, marked with the `cover-image` property
- one XHTML chapter per detected chapter, plus a simple stylesheet

Chapters are chosen from the text, not from a fixed outline:

1. Lines that are clearly titles become headings. A title is a short line in a larger size, a short bold title, a line such as `Capítulo 1` or `Chapter 2`, or a front-matter line such as `Introdução`.
2. The book is split at the top-level headings. Text before the first heading becomes an opening chapter (`Início` in Portuguese, `Opening` otherwise).
3. If the PDF has no headings, each page becomes a chapter (`Página 3`, or `Page 3` when the language is not Portuguese).

Lines are joined into paragraphs. A hyphen at the end of a line is removed when the next line continues the word in lowercase (`pala-` / `vra` becomes `palavra`). Headers and footers that repeat on most pages, and page numbers in the margin, are dropped.

Images embedded in the PDF are copied into the chapter at the position they occupied on the page. Very small images (under 24 pixels, or drawn smaller than 24 points) are skipped as rules and icons.

## KDP cover

The JPEG is the ebook cover you upload in KDP. pdf2kdp writes the size Amazon recommends:

| Requirement | What pdf2kdp writes |
| --- | --- |
| Format | JPEG |
| Color | RGB |
| Recommended size | 1600 × 2560 pixels |
| Ratio | height = 1.6 × width |
| File size | under 50 MB |
| KDP's own minimum | 625 × 1000 pixels, same ratio |

The first page is rendered, then padded if it is not already 1:1.6. Padding uses the color of the page corners when those corners agree, and white when they do not. The result is scaled to exactly 1600×2560. The same JPEG is embedded in the EPUB and written next to it, which is the file you upload as the KDP cover.

KDP still shows the cover upload as a separate step from the manuscript. Upload `*-cover.jpg` as the cover and the `.epub` as the manuscript.

## Libraries

The tool stays MIT by avoiding AGPL libraries.

| Use | Library | License |
| --- | --- | --- |
| Text and positions | [pdfplumber](https://github.com/jsvine/pdfplumber) (and pdfminer.six) | MIT |
| PDF metadata and embedded images | [pypdf](https://github.com/py-pdf/pypdf) | BSD-3-Clause |
| Render the cover page | [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) | Apache-2.0 or BSD-3-Clause |
| JPEG and PNG | [Pillow](https://github.com/python-pillow/Pillow) | MIT-CMU |
| EPUB package | Python standard library | — |

PyMuPDF is AGPL-3.0 (or a commercial license). ebooklib is AGPL-3.0. Either one would pull a distributed copy of pdf2kdp under the AGPL, so the cover is rendered with PDFium and the EPUB is written as ZIP plus XHTML directly.

## Limitations

- pdf2kdp reads a text layer. A scanned page contributes its image, and that page has no reflowable text.
- Reading order is a single column, top to bottom. Multi-column pages can come out interleaved.
- Heading detection is a heuristic. A book with no larger titles and no words like "Capítulo" is split on page breaks instead.
- Hyphenation repair only joins a trailing hyphen to a following lowercase letter.
- Encrypted PDFs are rejected.

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE).

## Português

pdf2kdp converte um PDF de ebook, com texto selecionável, nos dois arquivos que o KDP pede: um EPUB 3 refluível e um JPEG de capa. A primeira página do PDF vira a capa. O idioma padrão é `pt-BR`.

### Instalação

É preciso Python 3.10 ou mais novo.

```bash
pipx install git+https://github.com/renatotellespro-hash/pdf2kdp.git
```

Num clone do repositório: `pip install .`

### Uso

```bash
pdf2kdp convert livro.pdf -o dist/ \
  --title "O coração e a ação" \
  --author "Ana Sousa" \
  --lang pt-BR \
  --skip-first-page-in-body
```

A saída é `dist/livro.epub` e `dist/livro-cover.jpg`.

Use `--skip-first-page-in-body` quando a página 1 for só a capa. Sem essa opção, a página 1 continua sendo a imagem de capa e o texto dela também entra no miolo.

Para vários arquivos na mesma pasta (sem entrar em subpastas):

```bash
pdf2kdp batch manuscritos/ -o dist/ --author "Ana Sousa" --skip-first-page-in-body
```

Para conferir o EPUB:

```bash
pdf2kdp check dist/livro.epub
```

Se o epubcheck estiver instalado, ele é usado. Se não estiver, o pdf2kdp confere a estrutura do EPUB 3.

### Capítulos

O programa procura títulos: linha curta em corpo maior, título em negrito, ou uma linha como `Capítulo 1`, `Parte II` ou `Introdução`. O livro é dividido nesses títulos. Se não houver títulos, cada página vira um capítulo (`Página 1`, `Página 2`, …). Cabeçalhos repetidos e números de página são removidos. Imagens do PDF entram no capítulo, no lugar em que apareciam.

### Capa para o KDP

O JPEG da capa fica em RGB, com 1600×2560 pixels (altura = 1,6 × largura) e menos de 50 MB. Esse é o tamanho recomendado pela Amazon para capa de ebook. O mínimo aceito pelo KDP é 625×1000, na mesma proporção. Se a primeira página não tiver essa proporção, ela é centralizada com uma borda e depois redimensionada. Envie o `.epub` como manuscrito e o `*-cover.jpg` como capa.

### Limitações

Funciona com PDF de texto, não com página escaneada. A leitura é de uma coluna só. A detecção de títulos é uma heurística. PDF com senha não é convertido.

Relatos de erro e melhorias em português são bem-vindos. Veja [CONTRIBUTING.md](CONTRIBUTING.md).
