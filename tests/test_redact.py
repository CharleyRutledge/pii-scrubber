import json

import docx
import pytest

from pii_scrubber import redact_file


def test_redact_txt(tmp_path):
    src = tmp_path / "doc.txt"
    src.write_text("Email jane.doe@example.com now.", encoding="utf-8")

    out = redact_file(src, use_ner=False)

    assert out == tmp_path / "doc_redacted.txt"
    assert "[EMAIL]" in out.read_text(encoding="utf-8")
    assert "jane.doe@example.com" not in out.read_text(encoding="utf-8")


def test_redact_txt_custom_output(tmp_path):
    src = tmp_path / "doc.txt"
    src.write_text("Call 555-123-4567.", encoding="utf-8")
    dest = tmp_path / "custom.txt"

    out = redact_file(src, output_path=dest, use_ner=False)

    assert out == dest
    assert "[PHONE]" in dest.read_text(encoding="utf-8")


def test_redact_csv_preserves_structure(tmp_path):
    src = tmp_path / "doc.csv"
    src.write_text("name,email\nJane,jane@example.com\n", encoding="utf-8")

    out = redact_file(src, use_ner=False)
    content = out.read_text(encoding="utf-8")

    assert "name,email" in content
    assert "jane@example.com" not in content
    assert "[EMAIL]" in content


def test_redact_json_preserves_keys(tmp_path):
    src = tmp_path / "doc.json"
    src.write_text(
        json.dumps({"user": {"email": "jane@example.com", "age": 30}}),
        encoding="utf-8",
    )

    out = redact_file(src, use_ner=False)
    data = json.loads(out.read_text(encoding="utf-8"))

    assert data["user"]["age"] == 30
    assert data["user"]["email"] == "[EMAIL]"


def test_redact_docx_preserves_paragraph_structure(tmp_path):
    src = tmp_path / "doc.docx"
    document = docx.Document()
    document.add_paragraph("Contact jane.doe@example.com for details.")
    document.add_paragraph("This paragraph has no PII.")
    document.save(str(src))

    out = redact_file(src, use_ner=False)
    result = docx.Document(str(out))

    assert len(result.paragraphs) == 2
    assert "[EMAIL]" in result.paragraphs[0].text
    assert "jane.doe@example.com" not in result.paragraphs[0].text
    assert result.paragraphs[1].text == "This paragraph has no PII."


def test_redact_html_keeps_tags_and_redacts_only_text(tmp_path):
    src = tmp_path / "page.html"
    src.write_text(
        "<html><body>\n"
        "<h1>Contact</h1>\n"
        '<p class="lead">Reach jane@example.com or 555-123-4567.</p>\n'
        "</body></html>\n",
        encoding="utf-8",
    )

    out = redact_file(src, use_ner=False)
    content = out.read_text(encoding="utf-8")

    assert "<h1>Contact</h1>" in content
    assert 'class="lead"' in content
    assert "jane@example.com" not in content
    assert "555-123-4567" not in content
    assert "[EMAIL]" in content
    assert "[PHONE]" in content


def test_redact_docx_redacts_table_cells(tmp_path):
    src = tmp_path / "table.docx"
    document = docx.Document()
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Jane Doe"
    table.rows[0].cells[1].text = "jane@example.com"
    document.save(str(src))

    out = redact_file(src, use_ner=False)
    result = docx.Document(str(out))
    cell_texts = [c.text for row in result.tables[0].rows for c in row.cells]

    assert "jane@example.com" not in cell_texts
    assert any("[EMAIL]" in t for t in cell_texts)


def test_redact_pdf_removes_pii_from_text_layer(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    src = tmp_path / "doc.pdf"
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Email jane@example.com or call 555-123-4567.")
    pdf.save(str(src))
    pdf.close()

    out = redact_file(src, use_ner=False)

    with pymupdf.open(str(out)) as result:
        text = "".join(p.get_text() for p in result)
    assert "jane@example.com" not in text
    assert "555-123-4567" not in text


def test_redact_unsupported_extension_raises(tmp_path):
    src = tmp_path / "data.xyz"
    src.write_text("Email jane@example.com", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported file type"):
        redact_file(src, use_ner=False)


def test_redact_open_after_launches_the_output_file(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("pii_scrubber.redact.open_with_default_app", opened.append)

    src = tmp_path / "doc.txt"
    src.write_text("Email jane.doe@example.com now.", encoding="utf-8")

    out = redact_file(src, use_ner=False, open_after=True)

    assert opened == [out]


def test_redact_does_not_open_by_default(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("pii_scrubber.redact.open_with_default_app", opened.append)

    src = tmp_path / "doc.txt"
    src.write_text("Email jane.doe@example.com now.", encoding="utf-8")

    redact_file(src, use_ner=False)

    assert opened == []


def test_pdf_phone_wrapped_across_lines_is_removed(tmp_path):
    import pymupdf

    src = tmp_path / "wrapped.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), ["Ring +353 85 555", "0142 about 85 items"])
        doc.save(src)
    dest = redact_file(src, use_ner=False)
    with pymupdf.open(dest) as doc:
        text = doc[0].get_text()
    assert "353" not in text and "555" not in text and "0142" not in text
    assert "about 85 items" in text


def _pdf_with_image(path, pages=1):
    from io import BytesIO

    import pymupdf
    from PIL import Image

    buf = BytesIO()
    Image.effect_noise((400, 100), 90).convert("RGB").save(buf, "PNG")
    with pymupdf.open() as doc:
        xref = 0
        for _ in range(pages):
            xref = doc.new_page().insert_image((50, 50, 450, 150), stream=buf.getvalue(), xref=xref)
        doc.save(path)


def _fake_words(*_):
    return [{"text": "a@example.com", "left": 10, "top": 10, "width": 300, "height": 60,
             "block_num": 1, "line_num": 1}]


def test_pdf_does_not_keep_the_original_image(tmp_path, monkeypatch):
    import pymupdf

    monkeypatch.setattr("pii_scrubber.ocr.ocr_words_with_boxes", _fake_words)
    src = tmp_path / "scan.pdf"
    _pdf_with_image(src)
    dest = redact_file(src, use_ner=False)
    with pymupdf.open(dest) as doc:
        images = [x for x in range(1, doc.xref_length()) if doc.xref_get_key(x, "Subtype")[1] == "/Image"]
        used = [i[0] for i in doc[0].get_images()]
        assert images == used
        pix = pymupdf.Pixmap(doc, used[0])
        assert {pix.pixel(x, y) for x in range(12, 308) for y in range(12, 68)} == {(255, 255, 255)}


def test_image_repeated_on_every_page_is_read_once_and_redacted_everywhere(tmp_path, monkeypatch):
    import pymupdf

    calls = []
    monkeypatch.setattr("pii_scrubber.ocr.ocr_words_with_boxes", lambda b: calls.append(1) or _fake_words())
    src = tmp_path / "logo.pdf"
    _pdf_with_image(src, pages=3)
    dest = redact_file(src, use_ner=False)
    assert len(calls) == 1
    with pymupdf.open(dest) as doc:
        for page in doc:
            assert page.get_pixmap().pixel(150, 90) == (0, 0, 0)


def test_pdf_images_are_never_skipped_when_the_reader_is_missing(tmp_path, monkeypatch):
    from pii_scrubber.ocr import OcrUnavailable

    def missing(_):
        raise OcrUnavailable("missing")

    monkeypatch.setattr("pii_scrubber.ocr.ocr_words_with_boxes", missing)
    src = tmp_path / "scan.pdf"
    _pdf_with_image(src)
    with pytest.raises(OcrUnavailable):
        redact_file(src, use_ner=False)
    assert not (tmp_path / "scan_redacted.pdf").exists()
    redact_file(src, use_ner=False, ocr=False)


def _pdf(path, *pages):
    import pymupdf

    with pymupdf.open() as doc:
        for lines in pages:
            doc.new_page().insert_text((72, 72), lines)
        doc.save(path)


def _entity_scrub(*entities):
    from pii_scrubber.core import ScrubResult
    from pii_scrubber.entities import EntityMatch

    def fake(text, **_):
        found = [EntityMatch(label, t, text.index(t), text.index(t) + len(t), source="ner")
                 for label, t in entities if t in text]
        return ScrubResult(text=text, entities=found)

    return fake


def test_pdf_short_match_leaves_longer_words_alone(tmp_path, monkeypatch):
    import pymupdf

    monkeypatch.setattr("pii_scrubber.redact.scrub", _entity_scrub(("LOCATION", "US")))
    src = tmp_path / "us.pdf"
    _pdf(src, ["Data usage in the US, and customer use.", "Contact us (US)"])
    with pymupdf.open(redact_file(src)) as doc:
        text = doc[0].get_text()
    assert "US" not in text
    assert "usage" in text and "customer use" in text and "Contact us" in text


def test_pdf_name_found_once_is_removed_everywhere(tmp_path, monkeypatch):
    import pymupdf

    monkeypatch.setattr("pii_scrubber.redact.scrub", _entity_scrub(("PERSON", "LAURA BENNETT\nNov 2")))
    src = tmp_path / "names.pdf"
    _pdf(src, ["Transfer to LAURA BENNETT", "To: LAURA BENNETT", "Nov 2"], ["Transfer from Laura Bennett"])
    with pymupdf.open(redact_file(src)) as doc:
        assert not any("bennett" in page.get_text().lower() for page in doc)


def test_pdf_removes_every_line_of_an_address_block(tmp_path, monkeypatch):
    import pymupdf

    block = "Cork\nCork\nT12AB34\n"
    monkeypatch.setattr("pii_scrubber.redact.scrub", _entity_scrub(("PERSON", block)))
    src = tmp_path / "block.pdf"
    _pdf(src, ["9 Mill Lane", "Cork", "Cork", "T12AB34"])
    with pymupdf.open(redact_file(src)) as doc:
        text = doc[0].get_text()
    assert "Cork" not in text and "T12AB34" not in text


def test_pdf_heading_caught_with_a_name_is_not_removed_everywhere(tmp_path, monkeypatch):
    import pymupdf

    monkeypatch.setattr("pii_scrubber.redact.scrub", _entity_scrub(("PERSON", "LAURA BENNETT\nBalance")))
    src = tmp_path / "heading.pdf"
    _pdf(src, ["LAURA BENNETT", "Balance", "Closing balance"])
    with pymupdf.open(redact_file(src)) as doc:
        text = doc[0].get_text()
    assert "BENNETT" not in text and "Closing balance" in text
