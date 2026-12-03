"""Stress matrix: many image sizes/modes/formats, document types and edge
cases, run through real OCR (no mocks)."""

import io

import pytest
from PIL import Image, ImageDraw, ImageFont

pytest.importorskip("rapidocr")
pymupdf = pytest.importorskip("pymupdf")

from pii_scrubber.core import scrub  # noqa: E402
from pii_scrubber.ocr import ocr_image_bytes  # noqa: E402
from pii_scrubber.redact import redact_file  # noqa: E402

EMAIL, PHONE = "jane.doe@example.com", "555-123-4567"


def card(w, h, fs, mode="RGB"):
    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    f = ImageFont.load_default(size=fs)
    d.text((w * 0.03, h * 0.1), "Quarterly report attachment", font=f, fill="black")
    d.text((w * 0.03, h * 0.4), f"Email {EMAIL}", font=f, fill="black")
    d.text((w * 0.03, h * 0.7), f"Phone {PHONE}", font=f, fill="black")
    return im.convert(mode)


def leaks(path):
    text = ocr_image_bytes(path.read_bytes())
    return "jane.doe" in text or "555-123" in text, text


@pytest.mark.parametrize(
    "w,h,fs",
    [(200, 60, 12), (600, 200, 24), (1920, 1080, 60), (4000, 3000, 130), (4000, 3000, 22)],
    ids=["tiny", "small", "hd", "12mp-big-text", "12mp-small-text"],
)
def test_image_sizes_keep_resolution_and_remove_pii(tmp_path, w, h, fs):
    src, out = tmp_path / "a.png", tmp_path / "b.png"
    card(w, h, fs).save(src)
    stats = {}
    redact_file(src, output_path=out, use_ner=False, stats=stats)
    assert Image.open(out).size == (w, h)  # never downscaled
    assert stats == {"EMAIL": 1, "PHONE": 1}
    assert not leaks(out)[0]


@pytest.mark.parametrize("mode", ["RGBA", "P", "L", "1", "LA"])
def test_image_modes(tmp_path, mode):
    src, out = tmp_path / "a.png", tmp_path / "b.png"
    card(900, 300, 40, mode).save(src)
    redact_file(src, output_path=out, use_ner=False)
    assert not leaks(out)[0]


@pytest.mark.parametrize("ext", ["jpg", "webp", "bmp", "tiff", "gif"])
def test_image_formats(tmp_path, ext):
    src, out = tmp_path / f"a.{ext}", tmp_path / f"b.{ext}"
    card(1200, 400, 48).save(src)
    redact_file(src, output_path=out, use_ner=False)
    assert Image.open(out).size == (1200, 400)
    assert not leaks(out)[0]


def test_tiff_output_is_compressed(tmp_path):
    src, out = tmp_path / "a.tiff", tmp_path / "b.tiff"
    card(1200, 400, 48).save(src)
    redact_file(src, output_path=out, use_ner=False)
    assert out.stat().st_size < src.stat().st_size


@pytest.mark.parametrize("data", [b"", b"not an image"], ids=["empty", "corrupt"])
def test_unreadable_image_gives_friendly_error(tmp_path, data):
    src = tmp_path / "bad.png"
    src.write_bytes(data)
    with pytest.raises(ValueError, match="Couldn't read this image"):
        redact_file(src, output_path=tmp_path / "o.png", use_ner=False)


def test_image_without_text_is_fine(tmp_path):
    src, out = tmp_path / "blank.png", tmp_path / "o.png"
    Image.new("RGB", (500, 200), "white").save(src)
    stats = {}
    redact_file(src, output_path=out, use_ner=False, stats=stats)
    assert stats == {} and out.exists()


def _scan_pdf(path):
    buf = io.BytesIO()
    im = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(im).text((30, 100), f"Email {EMAIL}  Tel {PHONE}", font=ImageFont.load_default(size=44), fill="black")
    im.save(buf, "PNG")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, stream=buf.getvalue())
    doc.save(path)


def test_scanned_pdf_boxes_only_the_pii(tmp_path):
    src, out = tmp_path / "scan.pdf", tmp_path / "out.pdf"
    _scan_pdf(src)
    stats = {}
    redact_file(src, output_path=out, use_ner=False, stats=stats)
    assert stats == {"EMAIL": 1, "PHONE": 1}
    png = pymupdf.open(out)[0].get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")
    text = ocr_image_bytes(png)
    assert "jane.doe" not in text and "555-123" not in text
    assert "Email" in text  # surrounding text survives: not a blanket blackout


def test_multipage_pdf(tmp_path):
    src, out = tmp_path / "long.pdf", tmp_path / "out.pdf"
    doc = pymupdf.open()
    for i in range(25):
        doc.new_page().insert_text((72, 72), f"Page {i} {EMAIL} {PHONE}")
    doc.save(src)
    stats = {}
    redact_file(src, output_path=out, use_ner=False, stats=stats)
    assert stats == {"EMAIL": 25, "PHONE": 25}
    text = "".join(p.get_text() for p in pymupdf.open(out))
    assert "jane.doe" not in text


def test_large_text_is_chunked_with_correct_results():
    line = f"line {EMAIL} {PHONE} hello\n"
    n = 6000  # well over the chunk size
    res = scrub(line * n, use_ner=False)
    assert res.counts == {"EMAIL": n, "PHONE": n}
    assert EMAIL not in res.text and res.text.count("[EMAIL]") == n
    original = line * n
    assert all(original[e.start:e.end] == e.text for e in res.entities)  # offsets stay absolute


def test_binary_file_with_text_extension_gives_friendly_error(tmp_path):
    src = tmp_path / "x.txt"
    src.write_bytes(bytes(range(256)) * 10)
    with pytest.raises(ValueError, match="UTF-8"):
        redact_file(src, output_path=tmp_path / "o.txt", use_ner=False)
