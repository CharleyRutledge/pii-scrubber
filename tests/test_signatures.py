"""Signatures are drawn as a scribble next to a label (made-up documents)."""

import math

import pytest
from PIL import Image, ImageDraw

from pii_scrubber.redact import redact_file
from pii_scrubber.signatures import find_signatures


def _word(text, left, top, line, height=24):
    return {"text": text, "left": left, "top": top, "width": 12 * len(text), "height": height,
            "block_num": 1, "line_num": line}


def _page(scribble_at=None, rule_y=None):
    image = Image.new("RGB", (1000, 600), "white")
    draw = ImageDraw.Draw(image)
    if rule_y:
        draw.line((80, rule_y, 700, rule_y), fill="black", width=2)
    if scribble_at:
        x, y = scribble_at
        draw.line([(x + i, y + 28 * math.sin(i / 9)) for i in range(160)], fill="black", width=4)
    return image


def _covers(box, x, y):
    return box[0] <= x and box[1] <= y - 26 and box[2] >= x + 159 and box[3] >= y + 26


@pytest.mark.parametrize(
    "at, label",
    [((120, 240), (100, 290)), ((120, 370), (100, 290)), ((320, 300), (100, 290))],
    ids=["above", "below", "beside"],
)
def test_finds_a_signature_near_its_label(at, label):
    words = [_word("Signature", *label, line=1)]
    boxes = find_signatures(_page(at, rule_y=at[1] + 10), words)
    assert len(boxes) == 1 and _covers(boxes[0], *at)


def test_an_unsigned_line_is_left_alone():
    assert find_signatures(_page(rule_y=270), [_word("Signature", 100, 290, 1)]) == []


def test_no_label_means_no_signature():
    assert find_signatures(_page((120, 240)), [_word("Drawing", 100, 290, 1)]) == []


def test_signed_in_the_middle_of_a_sentence_is_not_a_label():
    words = [_word("Forms", 100, 290, 1), _word("signed", 180, 290, 1)]
    assert find_signatures(_page((120, 240)), words) == []


def test_printed_text_above_is_not_covered():
    words = [_word("Agreement", 100, 180, 1), _word("Signature", 100, 290, 2)]
    image = _page((120, 245))
    ImageDraw.Draw(image).rectangle((100, 182, 206, 202), fill="black")
    boxes = find_signatures(image, words)
    assert len(boxes) == 1 and boxes[0][1] > 204


def test_signature_pasted_into_a_text_pdf_is_removed(tmp_path):
    from io import BytesIO

    import pymupdf

    buf = BytesIO()
    _page((20, 40)).crop((0, 0, 200, 80)).save(buf, "PNG")
    src, stats = tmp_path / "signed.pdf", {}
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_image((72, 150, 172, 190), stream=buf.getvalue())
        page.insert_text((72, 205), "Signature")
        page.insert_text((72, 400), "Page 1 of 1")
        doc.save(src)
    dest = redact_file(src, use_ner=False, ocr=False, stats=stats)
    assert stats == {"SIGNATURE": 1}
    with pymupdf.open(dest) as doc:
        assert "Page 1 of 1" in doc[0].get_text()
        for image in doc[0].get_images():
            pix = pymupdf.Pixmap(doc, image[0])
            assert min(pix.samples) == 255


def _line(text, left, top, line):
    words, x = [], left
    for part in text.split():
        words.append(_word(part, x, top, line))
        x += 12 * len(part) + 12
    return words


@pytest.mark.parametrize("closing", ["Sincerely,", "Very truly yours,", "Yours faithfully", "Kind regards,"])
def test_finds_a_signature_under_a_letter_closing(closing):
    boxes = find_signatures(_page((120, 370)), _line(closing, 100, 290, 1))
    assert len(boxes) == 1 and _covers(boxes[0], 120, 370)


def test_finds_a_signature_above_a_printed_name():
    words = _line("Please call me with any questions.", 100, 60, 1) + _line("Laura M. Bennett", 100, 420, 2)
    boxes = find_signatures(_page((120, 370)), words)
    assert len(boxes) == 1 and _covers(boxes[0], 120, 370)


def test_a_drawing_above_ordinary_text_is_left_alone():
    words = _line("Please call me", 100, 60, 1) + _line("Figure of the sales trend", 100, 420, 2)
    assert find_signatures(_page((120, 370)), words) == []


def test_closing_words_inside_a_sentence_are_not_a_cue():
    words = _line("She regards this as yours", 100, 290, 1)
    assert find_signatures(_page((120, 370)), words) == []
