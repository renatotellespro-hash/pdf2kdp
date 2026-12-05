"""Render a PDF's first page as an Amazon KDP ebook cover.

KDP's recommended ebook cover is a 1600×2560 RGB JPEG (height/width = 1.6)
under 50 MB. Pages with another shape are padded, then scaled to that size.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from pdf2kdp.errors import Pdf2KdpError

KDP_COVER_WIDTH = 1600
KDP_COVER_HEIGHT = 2560
KDP_COVER_MAX_BYTES = 50 * 1024 * 1024
_TARGET_RATIO = KDP_COVER_HEIGHT / KDP_COVER_WIDTH


def render_cover(pdf_path: Path) -> bytes:
    """Render the first page of ``pdf_path`` to KDP JPEG bytes."""

    image = _render_first_page(Path(pdf_path))
    fitted = fit_kdp_cover(image)
    return jpeg_bytes(fitted)


def fit_kdp_cover(
    image: Image.Image,
    pad_color: tuple[int, int, int] | None = None,
) -> Image.Image:
    """Pad ``image`` to the 1:1.6 ratio and scale it to 1600×2560 RGB."""

    rgb = _to_rgb(image)
    if rgb.width < 1 or rgb.height < 1:
        raise Pdf2KdpError("Cover page rendered to an empty image")
    color = pad_color if pad_color is not None else _sample_pad_color(rgb)
    rgb = _pad_to_ratio(rgb, color)
    if rgb.size != (KDP_COVER_WIDTH, KDP_COVER_HEIGHT):
        rgb = rgb.resize((KDP_COVER_WIDTH, KDP_COVER_HEIGHT), Image.Resampling.LANCZOS)
    return rgb


def jpeg_bytes(image: Image.Image, limit: int = KDP_COVER_MAX_BYTES) -> bytes:
    """Encode ``image`` as an RGB JPEG at or under ``limit`` bytes."""

    rgb = _to_rgb(image)
    quality = 90
    data = b""
    while quality >= 40:
        buffer = io.BytesIO()
        rgb.save(buffer, format="JPEG", quality=quality, optimize=True)
        data = buffer.getvalue()
        if len(data) <= limit:
            return data
        quality -= 8
    raise Pdf2KdpError("Cover JPEG exceeds the 50 MB KDP limit")


def _render_first_page(pdf_path: Path) -> Image.Image:
    import pypdfium2 as pdfium

    try:
        document = pdfium.PdfDocument(str(pdf_path))
    except Exception as exc:
        raise Pdf2KdpError(f"Could not open PDF for cover render: {pdf_path.name}") from exc
    try:
        if len(document) < 1:
            raise Pdf2KdpError(f"PDF has no pages to render as a cover: {pdf_path.name}")
        page = document[0]
        try:
            long_side = max(float(page.get_width()), float(page.get_height())) or 1.0
            scale = min(8.0, max(2.0, KDP_COVER_HEIGHT / long_side))
            bitmap = page.render(scale=scale)
            try:
                return bitmap.to_pil()
            finally:
                bitmap.close()
        finally:
            page.close()
    finally:
        document.close()


def _to_rgb(image: Image.Image) -> Image.Image:
    if image.mode == "RGB":
        return image
    if image.mode in {"RGBA", "LA"} or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def _sample_pad_color(image: Image.Image) -> tuple[int, int, int]:
    width, height = image.size
    corners = [
        image.getpixel((0, 0)),
        image.getpixel((width - 1, 0)),
        image.getpixel((0, height - 1)),
        image.getpixel((width - 1, height - 1)),
    ]
    pixels = [pixel[:3] if isinstance(pixel, tuple) else (pixel, pixel, pixel) for pixel in corners]

    def distance(left: tuple[int, int, int], right: tuple[int, int, int]) -> int:
        return sum(abs(left[channel] - right[channel]) for channel in range(3))

    if max(distance(pixels[0], pixel) for pixel in pixels[1:]) <= 36:
        averaged = tuple(
            round(sum(pixel[channel] for pixel in pixels) / len(pixels)) for channel in range(3)
        )
        return (averaged[0], averaged[1], averaged[2])
    return (255, 255, 255)


def _pad_to_ratio(image: Image.Image, color: tuple[int, int, int]) -> Image.Image:
    width, height = image.size
    ratio = height / width
    if abs(ratio - _TARGET_RATIO) < 1e-6:
        return image
    if ratio < _TARGET_RATIO:
        new_height = int(round(width * _TARGET_RATIO))
        canvas = Image.new("RGB", (width, new_height), color)
        canvas.paste(image, (0, (new_height - height) // 2))
        return canvas
    new_width = int(round(height / _TARGET_RATIO))
    canvas = Image.new("RGB", (new_width, height), color)
    canvas.paste(image, ((new_width - width) // 2, 0))
    return canvas
