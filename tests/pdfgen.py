"""Minimal PDF builder for tests.

Produces text-based PDFs with standard fonts (WinAnsi / cp1252, which covers
Portuguese) and optional JPEG XObjects. The builder is intentionally small so
the test suite does not depend on another PDF library.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

from PIL import Image


@dataclass
class TextRun:
    """One line of text, positioned by PDF baseline coordinates (origin bottom-left)."""

    text: str
    x: float
    y: float
    size: float = 12
    bold: bool = False


@dataclass
class JpegImage:
    """A JPEG painted into a rectangle in PDF user space."""

    data: bytes
    pixel_width: int
    pixel_height: int
    x: float
    y: float
    width: float
    height: float


@dataclass
class PageSpec:
    width: float = 612
    height: float = 792
    runs: list[TextRun] = field(default_factory=list)
    images: list[JpegImage] = field(default_factory=list)
    fill: tuple[float, float, float] | None = None


def solid_jpeg(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    """Return a small RGB JPEG, used to embed an image in a sample PDF."""

    image = Image.new("RGB", (width, height), color)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


def build_pdf(
    pages: list[PageSpec],
    title: str | None = None,
    author: str | None = None,
) -> bytes:
    """Serialize ``pages`` to a PDF 1.4 byte string."""

    if not pages:
        raise ValueError("PDF needs at least one page")

    objects: list[bytes] = [b""]  # index 0 unused; object numbers are 1-based

    def add(data: bytes) -> int:
        objects.append(data)
        return len(objects) - 1

    catalog_id = add(b"")
    info_id = add(b"")
    pages_id = add(b"")
    font_regular = add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    font_bold = add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )

    page_ids: list[int] = []
    for spec in pages:
        content = _content_stream(spec)
        content_id = add(_stream(content))
        image_refs: list[tuple[str, int]] = []
        for index, image in enumerate(spec.images, start=1):
            image_id = add(_image_object(image))
            image_refs.append((f"Im{index}", image_id))
        resources = _resources(font_regular, font_bold, image_refs)
        page_id = add(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R "
                f"/MediaBox [0 0 {spec.width:.2f} {spec.height:.2f}] "
                f"/Contents {content_id} 0 R /Resources {resources} >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[pages_id] = (
        f"<< /Type /Pages /Count {len(page_ids)} /Kids [{kids}] >>".encode("ascii")
    )
    objects[catalog_id] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    objects[info_id] = _info_object(title, author)

    return _serialize(objects)


def _content_stream(spec: PageSpec) -> bytes:
    parts: list[str] = []
    if spec.fill is not None:
        red, green, blue = spec.fill
        parts.append(f"{red:.3f} {green:.3f} {blue:.3f} rg")
        parts.append(f"0 0 {spec.width:.2f} {spec.height:.2f} re f")
    for image_index, image in enumerate(spec.images, start=1):
        parts.append("q")
        parts.append(
            f"{image.width:.2f} 0 0 {image.height:.2f} {image.x:.2f} {image.y:.2f} cm"
        )
        parts.append(f"/Im{image_index} Do")
        parts.append("Q")
    if spec.runs:
        parts.append("BT")
        for run in spec.runs:
            font = "/F2" if run.bold else "/F1"
            parts.append(f"{font} {run.size:.2f} Tf")
            parts.append(f"1 0 0 1 {run.x:.2f} {run.y:.2f} Tm")
            parts.append(f"{_hex_text(run.text)} Tj")
        parts.append("ET")
    return ("\n".join(parts) + "\n").encode("ascii")


def _hex_text(text: str) -> str:
    try:
        encoded = text.encode("cp1252")
    except UnicodeEncodeError as exc:
        raise ValueError(f"Test PDF text is not cp1252-encodable: {text!r}") from exc
    return "<" + encoded.hex() + ">"


def _pdf_utf16(text: str) -> str:
    raw = b"\xfe\xff" + text.encode("utf-16-be")
    return "<" + raw.hex() + ">"


def _info_object(title: str | None, author: str | None) -> bytes:
    fields = []
    if title:
        fields.append(f"/Title {_pdf_utf16(title)}")
    if author:
        fields.append(f"/Author {_pdf_utf16(author)}")
    return ("<< " + " ".join(fields) + " >>").encode("ascii")


def _resources(
    font_regular: int,
    font_bold: int,
    images: list[tuple[str, int]],
) -> str:
    font = f"/Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >>"
    if not images:
        return f"<< {font} >>"
    xobjects = " ".join(f"/{name} {object_id} 0 R" for name, object_id in images)
    return f"<< {font} /XObject << {xobjects} >> >>"


def _image_object(image: JpegImage) -> bytes:
    header = (
        f"<< /Type /XObject /Subtype /Image /Width {image.pixel_width} "
        f"/Height {image.pixel_height} /ColorSpace /DeviceRGB /BitsPerComponent 8 "
        f"/Filter /DCTDecode /Length {len(image.data)} >>\nstream\n"
    ).encode("ascii")
    return header + image.data + b"\nendstream"


def _stream(data: bytes) -> bytes:
    header = f"<< /Length {len(data)} >>\nstream\n".encode("ascii")
    return header + data + b"\nendstream"


def headed_book_pdf() -> bytes:
    """A short Portuguese book: cover, two chapters, a repeated header, and an image."""

    jpeg = solid_jpeg(80, 60, (200, 20, 30))
    pages = [
        PageSpec(runs=[TextRun("A Capa do Livro", 72, 480, 36, bold=True)]),
        PageSpec(
            runs=[
                TextRun("CABECALHO-REPETIDO", 72, 770, 9),
                TextRun("Capítulo 1", 72, 700, 22, bold=True),
                TextRun("O coração não cabe numa ação.", 72, 660, 12),
                TextRun("A lição começa aqui.", 72, 644, 12),
                TextRun("14", 300, 36, 9),
            ],
            images=[JpegImage(jpeg, 80, 60, 72, 480, 160, 120)],
        ),
        PageSpec(
            runs=[
                TextRun("CABECALHO-REPETIDO", 72, 770, 9),
                TextRun("Continuação do primeiro capítulo com mais texto.", 72, 680, 12),
                TextRun("15", 300, 36, 9),
            ]
        ),
        PageSpec(
            runs=[
                TextRun("CABECALHO-REPETIDO", 72, 770, 9),
                TextRun("Capítulo 2", 72, 700, 22, bold=True),
                TextRun("Uma pala-", 72, 660, 12),
                TextRun("vra quebrada no fim.", 72, 644, 12),
                TextRun("16", 300, 36, 9),
            ]
        ),
    ]
    return build_pdf(pages, title="Metadado Título", author="Ana Sousa")


def plain_book_pdf() -> bytes:
    """Three pages of same-size text and no headings, so chapters follow page breaks."""

    sentences = [
        "Texto simples da primeira página deste arquivo.",
        "Texto simples da segunda página deste arquivo.",
        "Texto simples da terceira página deste arquivo.",
    ]
    pages = [PageSpec(runs=[TextRun(sentence, 72, 700, 12)]) for sentence in sentences]
    return build_pdf(pages, title="Livro Simples", author="Autor Simples")


def landscape_pdf() -> bytes:
    """A wide first page, used to check that the cover is padded to the KDP ratio."""

    return build_pdf(
        [
            PageSpec(
                width=800,
                height=400,
                runs=[TextRun("Capa larga", 48, 180, 32, bold=True)],
                fill=(0.1, 0.25, 0.55),
            )
        ],
        title="Largo",
    )


def _serialize(objects: list[bytes]) -> bytes:
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0] * len(objects)
    for number in range(1, len(objects)):
        offsets[number] = len(out)
        out.extend(f"{number} 0 obj\n".encode("ascii"))
        out.extend(objects[number])
        if not objects[number].endswith(b"\n"):
            out.extend(b"\n")
        out.extend(b"endobj\n")
    xref_at = len(out)
    total = len(objects)
    out.extend(f"xref\n0 {total}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for number in range(1, total):
        out.extend(f"{offsets[number]:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer << /Size {total} /Root 1 0 R /Info 2 0 R >>\n"
            f"startxref\n{xref_at}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)
