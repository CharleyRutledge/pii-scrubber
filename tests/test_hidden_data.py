"""Personal data outside the visible text must not survive in the redacted copy."""

import io
import json
import warnings
import zipfile

import docx
import pymupdf
import pytest
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image

from pii_scrubber import redact_file


def mail(name):
    return f"{name}@example.com"


def everything_in(path):
    """All objects and streams of a PDF, decoded, as one byte string."""
    doc = pymupdf.open(path)
    parts = [repr(doc.metadata), repr(doc.get_toc()), repr([p.get_text() for p in doc])]
    for xref in range(1, doc.xref_length()):
        parts.append(doc.xref_object(xref))
        if doc.xref_is_stream(xref):
            parts.append((doc.xref_stream(xref) or b"").decode("latin-1"))
    return "\n".join(parts)


def word(text, box):
    x0, y0, x1, y1 = box
    return {"text": text, "left": x0, "top": y0, "width": x1 - x0, "height": y1 - y0, "block_num": 1, "line_num": 1}


def test_pdf_details_links_comments_forms_and_attachments_are_removed(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), "Body " + mail("body"))
    doc.set_metadata({"author": mail("author")})
    doc.set_xml_metadata(f"<x>{mail('xmp')}</x>")
    page.add_text_annot((300, 50), mail("comment"))
    page.add_freetext_annot(pymupdf.Rect(50, 200, 400, 230), mail("freetext"))
    page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(50, 300, 200, 320), "uri": "mailto:" + mail("link")})
    field = pymupdf.Widget()
    field.field_type, field.field_name, field.field_value = pymupdf.PDF_WIDGET_TYPE_TEXT, "f", mail("field")
    field.rect = pymupdf.Rect(50, 350, 300, 370)
    page.add_widget(field)
    doc.set_toc([[1, mail("bookmark"), 1]])
    doc.embfile_add("a.txt", mail("attachment").encode())
    contents = page.get_contents()[0]
    spoken = b"/Span <</ActualText (" + mail("spoken").encode() + b")>> BDC\n" + doc.xref_stream(contents) + b"\nEMC"
    doc.update_stream(contents, spoken)
    doc.save(tmp_path / "a.pdf")

    out = redact_file(tmp_path / "a.pdf", use_ner=False)

    assert "example.com" not in everything_in(out)
    assert "Body" in pymupdf.open(out)[0].get_text()


def test_pdf_text_in_a_hidden_layer_or_outside_the_crop_is_removed(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), mail("layer"), oc=doc.add_ocg("Layer", on=False))
    page.insert_text((50, 700), mail("cropped"))
    page.set_cropbox(pymupdf.Rect(0, 0, 500, 300))
    doc.save(tmp_path / "a.pdf")

    out = pymupdf.open(redact_file(tmp_path / "a.pdf", use_ner=False))

    assert out[0].rect.height == 300
    out[0].set_cropbox(out[0].mediabox)
    for layer in out.layer_ui_configs():
        out.set_layer_ui_config(layer["number"], 1)
    assert "example.com" not in out.reload_page(out[0]).get_text()


def picture(fmt="PNG", **options):
    image = Image.new("RGB", (400, 100), "white")
    image.paste("red", (100, 40, 300, 60))
    data = io.BytesIO()
    image.save(data, fmt, **options)
    return data.getvalue()


def red_pixels(path):
    pixmap = pymupdf.open(path)[0].get_pixmap()
    return pixmap.pil_image().getcolors(1 << 24) and sum(
        n for n, (r, g, b) in pixmap.pil_image().getcolors(1 << 24) if r > 200 and g < 80 and b < 80
    )


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_scan_on_a_turned_page_is_covered_in_the_right_place(tmp_path, monkeypatch, rotation):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(50, 50, 450, 150), stream=picture(), rotate=rotation if rotation == 180 else 0)
    page.set_rotation(rotation)
    doc.save(tmp_path / "a.pdf")

    def read(data):
        image = Image.open(io.BytesIO(data)).convert("RGB")
        mask = image.getchannel("G").point(lambda v: 255 if v < 100 else 0)
        return [word(mail("scan"), mask.getbbox())]

    monkeypatch.setattr("pii_scrubber.ocr.ocr_words_with_boxes", read)
    assert red_pixels(tmp_path / "a.pdf") > 1000
    assert not red_pixels(redact_file(tmp_path / "a.pdf", use_ner=False))


def test_scan_cut_into_strips_is_read_as_one_page(tmp_path, monkeypatch):
    doc = pymupdf.open()
    page = doc.new_page()
    whole = Image.open(io.BytesIO(picture()))
    for top in range(0, 100, 10):
        strip = io.BytesIO()
        whole.crop((0, top, 400, top + 10)).save(strip, "PNG")
        page.insert_image(pymupdf.Rect(50, 50 + top, 450, 60 + top), stream=strip.getvalue())
    doc.save(tmp_path / "a.pdf")
    monkeypatch.setattr(
        "pii_scrubber.ocr.ocr_words_with_boxes", lambda data: [word(mail("scan"), (445, 265, 1055, 335))]
    )
    assert not red_pixels(redact_file(tmp_path / "a.pdf", use_ner=False))


def test_pdf_image_that_cannot_be_read_is_covered_with_a_warning(tmp_path, monkeypatch):
    doc = pymupdf.open()
    doc.new_page().insert_image(pymupdf.Rect(50, 50, 450, 150), stream=picture())
    doc.save(tmp_path / "a.pdf")

    def fail(data):
        raise ValueError("cannot read")

    monkeypatch.setattr("pii_scrubber.ocr.ocr_words_with_boxes", fail)
    stats = {}
    with pytest.warns(UserWarning, match="could not be read"):
        out = redact_file(tmp_path / "a.pdf", use_ner=False, stats=stats)
    assert stats == {"UNREADABLE_IMAGE": 1}
    assert not red_pixels(out)


def test_photo_details_inside_a_pdf_are_removed_and_the_picture_kept(tmp_path, monkeypatch):
    exif = Image.Exif()
    exif[0x013B] = mail("camera")
    doc = pymupdf.open()
    doc.new_page().insert_image(
        pymupdf.Rect(50, 50, 450, 150), stream=picture("JPEG", exif=exif, comment=mail("note").encode())
    )
    doc.save(tmp_path / "a.pdf")
    assert b"example.com" in (tmp_path / "a.pdf").read_bytes()
    monkeypatch.setattr("pii_scrubber.ocr.ocr_words_with_boxes", lambda data: [])
    out = redact_file(tmp_path / "a.pdf", use_ner=False)
    assert b"example.com" not in out.read_bytes()
    assert red_pixels(out) > 1000


def test_pdf_with_a_password_is_refused_clearly(tmp_path):
    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "a.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o")
    with pytest.raises(ValueError, match="password"):
        redact_file(tmp_path / "a.pdf", use_ner=False)


def run(kind, text):
    element, content = OxmlElement("w:r"), OxmlElement(kind)
    content.text = text
    element.append(content)
    return element


def wrapped(tag, child):
    element = OxmlElement(tag)
    element.append(child)
    return element


def test_every_part_of_a_word_file_is_redacted(tmp_path):
    document = docx.Document()
    paragraph = document.add_paragraph("Write to ")
    link = wrapped("w:hyperlink", run("w:t", mail("shown")))
    target = paragraph.part.relate_to("mailto:" + mail("target"), RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    link.set(qn("r:id"), target)
    paragraph._p.append(link)
    split = document.add_paragraph("Keep this bold: ")
    split.add_run("split").bold = True
    split.add_run("@example.com, and this")
    document.sections[0].header.paragraphs[0].text = mail("header")
    document.sections[0].footer.paragraphs[0].text = mail("footer")
    document.core_properties.author = mail("author")
    cell = document.add_table(1, 1).cell(0, 0)
    cell.add_table(1, 1).cell(0, 0).text = mail("nested")
    tracked = document.add_paragraph("x")._p
    tracked.append(wrapped("w:ins", run("w:t", mail("added"))))
    tracked.append(wrapped("w:del", run("w:delText", mail("deleted"))))
    if hasattr(document, "add_comment"):
        document.add_comment(split.runs, text=mail("comment"), author=mail("reviewer"))
    document.save(tmp_path / "a.docx")

    out = redact_file(tmp_path / "a.docx", use_ner=False)

    with zipfile.ZipFile(out) as parts:
        content = b"\n".join(parts.read(name) for name in parts.namelist())
    assert b"@example.com" not in content
    result = [p for p in docx.Document(out).paragraphs if p.text.startswith("Keep")][0]
    assert result.text == "Keep this bold: [EMAIL], and this"
    assert [r.text for r in result.runs if r.bold] == ["[EMAIL]"]


def test_pictures_in_a_word_file_are_redacted(tmp_path, monkeypatch):
    document = docx.Document()
    document.add_picture(io.BytesIO(picture()))
    document.save(tmp_path / "a.docx")
    monkeypatch.setattr(
        "pii_scrubber.ocr.ocr_words_with_boxes", lambda data: [word(mail("scan"), (100, 40, 300, 60))]
    )
    with zipfile.ZipFile(redact_file(tmp_path / "a.docx", use_ner=False)) as parts:
        name = next(n for n in parts.namelist() if n.startswith("word/media/"))
        image = Image.open(io.BytesIO(parts.read(name))).convert("RGB")
    assert image.getpixel((200, 50)) == (0, 0, 0)
    assert image.getpixel((10, 10)) == (255, 255, 255)


def test_html_hidden_and_split_text_is_redacted(tmp_path):
    (tmp_path / "a.html").write_text(
        f"<!-- a > b {mail('comment')} --><meta name='author' content='{mail('meta')}'>"
        f"<a href='mailto:{mail('link')}'>x</a><a href='#top'>up</a><img src='logo.png' alt='{mail('alt')}'>"
        f"<p>bo<b>ld</b>@example.com and en&#64;example.com &amp; more</p><script>'{mail('script')}'</script>",
        encoding="utf-8",
    )
    text = redact_file(tmp_path / "a.html", use_ner=False).read_text(encoding="utf-8")
    assert "example.com" not in text
    assert "<p>[EMAIL]<b></b> and [EMAIL] &amp; more</p>" in text
    assert "href='#top'" in text and "src='logo.png'" in text


def test_field_names_and_headings_say_what_a_bare_number_is(tmp_path):
    record = {"phone": 353855550142, "socialSecurityNumber": "219099999", "total": 353855550142, mail("key"): 1, "n": 5}
    (tmp_path / "a.json").write_text(json.dumps(record), encoding="utf-8")
    done = json.loads(redact_file(tmp_path / "a.json", use_ner=False).read_text(encoding="utf-8"))
    assert done == {"phone": "[PHONE]", "socialSecurityNumber": "[SSN]", "total": 353855550142, "[EMAIL]": 1, "n": 5}

    (tmp_path / "a.csv").write_text("Mobile,Total\n0871234567,1234567\n", encoding="utf-8")
    assert redact_file(tmp_path / "a.csv", use_ner=False).read_text(encoding="utf-8").split() == [
        "Mobile,Total", "[PHONE],1234567",
    ]


def test_every_page_of_a_tiff_is_kept(tmp_path, monkeypatch):
    pages = [Image.new("RGB", (400, 100), c) for c in ("white", "blue")]
    pages[0].save(tmp_path / "a.tif", save_all=True, append_images=pages[1:])
    monkeypatch.setattr("pii_scrubber.ocr.ocr_words_with_boxes", lambda data: [])
    with Image.open(redact_file(tmp_path / "a.tif", use_ner=False)) as out:
        assert out.n_frames == 2


def test_the_original_is_never_overwritten(tmp_path):
    source = tmp_path / "a.txt"
    source.write_text(mail("a"), encoding="utf-8")
    with pytest.raises(ValueError, match="can't replace the original"):
        redact_file(source, output_path=source, use_ner=False)
    assert source.read_text(encoding="utf-8") == mail("a")


def test_no_warnings_for_an_ordinary_pdf(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 50), mail("a"))
    doc.save(tmp_path / "a.pdf")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        redact_file(tmp_path / "a.pdf", use_ner=False)
