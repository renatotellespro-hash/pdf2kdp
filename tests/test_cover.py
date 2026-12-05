"""KDP cover geometry: 1600×2560 RGB JPEG, padded to the 1:1.6 ratio."""

import io

from PIL import Image

from pdf2kdp.cover import KDP_COVER_HEIGHT, KDP_COVER_MAX_BYTES, KDP_COVER_WIDTH, fit_kdp_cover, jpeg_bytes, render_cover


def test_pad_wide_image_without_stretching_content():
    source = Image.new("RGB", (300, 100), (0, 180, 0))
    fitted = fit_kdp_cover(source, pad_color=(255, 0, 0))
    assert fitted.size == (KDP_COVER_WIDTH, KDP_COVER_HEIGHT)
    assert fitted.mode == "RGB"
    assert fitted.getpixel((0, 0)) == (255, 0, 0)
    assert fitted.getpixel((KDP_COVER_WIDTH // 2, KDP_COVER_HEIGHT // 2)) == (0, 180, 0)
    assert KDP_COVER_HEIGHT / KDP_COVER_WIDTH == 1.6


def test_pad_tall_image_on_the_sides():
    source = Image.new("RGB", (100, 400), (0, 0, 200))
    fitted = fit_kdp_cover(source, pad_color=(255, 255, 0))
    assert fitted.size == (1600, 2560)
    assert fitted.getpixel((0, 1280)) == (255, 255, 0)
    assert fitted.getpixel((800, 1280)) == (0, 0, 200)


def test_jpeg_is_rgb_and_under_the_kdp_limit():
    image = fit_kdp_cover(Image.new("RGB", (50, 80), (20, 40, 60)))
    data = jpeg_bytes(image)
    assert data[:3] == b"\xff\xd8\xff"
    assert len(data) < KDP_COVER_MAX_BYTES
    opened = Image.open(io.BytesIO(data))
    assert opened.mode == "RGB"
    assert opened.size == (1600, 2560)


def test_rendered_pdf_cover_meets_kdp_minimums(headed_pdf, landscape_pdf_path):
    for path in (headed_pdf, landscape_pdf_path):
        data = render_cover(path)
        assert len(data) < KDP_COVER_MAX_BYTES
        image = Image.open(__import__("io").BytesIO(data))
        assert image.format == "JPEG"
        assert image.mode == "RGB"
        assert image.size == (1600, 2560)
        assert image.getextrema() != ((255, 255), (255, 255), (255, 255))
