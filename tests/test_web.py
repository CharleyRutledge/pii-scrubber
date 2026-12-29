import json
import threading
import urllib.error
import urllib.request

import pytest
from PIL import Image, ImageDraw

from pii_scrubber import image_redact
from pii_scrubber.web import make_server, safe_name


@pytest.fixture()
def server():
    srv, workdir = make_server(0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", srv
    srv.shutdown()
    srv.server_close()


def post(base, name, data, headers=None):
    h = {"X-Filename": name, "X-Use-Ner": "0"}
    h.update(headers or {})
    req = urllib.request.Request(base + "/api/redact", data=data, headers=h, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_safe_name_strips_paths():
    assert safe_name("../../etc/passwd") == "passwd"
    assert safe_name("a%2Fb.txt") == "b.txt"
    assert safe_name("") == "upload"


def test_index_served(server):
    base, _ = server
    html = urllib.request.urlopen(base + "/").read().decode()
    assert "Drop files here" in html


def test_redact_text_and_download(server):
    base, _ = server
    code, res = post(base, "note.txt", b"Mail me at jane.doe@example.com please")
    assert code == 200 and res["counts"] == {"EMAIL": 1}
    body = urllib.request.urlopen(f"{base}/files/{res['id']}").read().decode()
    assert "jane.doe@example.com" not in body and "[EMAIL]" in body
    assert "jane.doe" not in res["preview"]


def test_unsupported_type_rejected(server):
    base, _ = server
    code, res = post(base, "evil.exe", b"MZ")
    assert code == 422 and "supported" in res["error"]


def test_empty_and_missing_header(server):
    base, _ = server
    assert post(base, "a.txt", b"")[0] in (400, 422)
    req = urllib.request.Request(base + "/api/redact", data=b"x", method="POST")
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    assert e.value.code == 400


def test_foreign_host_and_origin_blocked(server):
    base, _ = server
    for hdr in ({"Host": "evil.example.com"}, {"Origin": "https://evil.example.com"}):
        req = urllib.request.Request(base + "/", headers=hdr)
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        assert e.value.code == 403


def test_bad_job_id_404(server):
    base, _ = server
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(base + "/files/../../etc/passwd")
    assert e.value.code in (403, 404)


def test_image_redaction_boxes_pii(tmp_path, monkeypatch):
    """OCR is mocked (box logic only; see test_ocr_e2e for real OCR)."""
    img = Image.new("RGB", (300, 60), "white")
    ImageDraw.Draw(img).rectangle([10, 10, 140, 40], fill="red")
    src, out = tmp_path / "s.png", tmp_path / "o.png"
    img.save(src)

    def fake(_bytes):
        return [
            {"text": "Mail", "left": 150, "top": 10, "width": 30, "height": 30, "block_num": 1, "line_num": 1},
            {"text": "jane.doe@example.com", "left": 10, "top": 10, "width": 130, "height": 30, "block_num": 1, "line_num": 2},
        ]

    monkeypatch.setattr("pii_scrubber.ocr.ocr_words_with_boxes", fake)
    n = image_redact.redact_image(src, out, use_ner=False)
    assert n == 1
    res = Image.open(out).convert("RGB")
    assert res.getpixel((70, 25)) == (0, 0, 0)
    assert res.getpixel((290, 55)) == (255, 255, 255)


def test_image_redaction_respects_exif_rotation(tmp_path, monkeypatch):
    """OCR must see the same upright frame the boxes are drawn on."""
    import io

    img = Image.new("RGB", (400, 100), "white")
    exif = img.getexif()
    exif[0x0112] = 6
    src, out = tmp_path / "r.jpg", tmp_path / "o.jpg"
    img.save(src, "JPEG", exif=exif)
    seen = {}

    def fake(b):
        seen["size"] = Image.open(io.BytesIO(b)).size
        return [{"text": "jane.doe@example.com", "left": 10, "top": 300, "width": 80, "height": 20,
                 "block_num": 1, "line_num": 1}]

    monkeypatch.setattr("pii_scrubber.ocr.ocr_words_with_boxes", fake)
    assert image_redact.redact_image(src, out, use_ner=False) == 1
    assert seen["size"] == (100, 400)
    res = Image.open(out).convert("L")
    assert res.size == (100, 400) and res.getpixel((50, 310)) < 40


def test_falls_back_to_rules_when_ner_unavailable(server, monkeypatch):
    from pii_scrubber import web

    monkeypatch.setitem(web._ner, "ok", False)
    base, _ = server
    code, res = post(base, "n.txt", b"mail jane.doe@example.com", {"X-Use-Ner": "1"})
    assert code == 200 and res["counts"] == {"EMAIL": 1}
    assert "isn't available" in res["note"]


def test_status_endpoint(server):
    base, _ = server
    s = json.loads(urllib.request.urlopen(base + "/api/status").read())
    assert s["ner_ready"] is True and s["max_mb"] >= 1


def test_oversize_upload_rejected_with_message(server, monkeypatch):
    from pii_scrubber import web

    monkeypatch.setattr(web, "MAX_UPLOAD_BYTES", 10)
    base, _ = server
    code, res = post(base, "a.txt", b"x" * 100)
    assert code == 413 and "larger than" in res["error"]


def test_starting_twice_opens_the_first_one(server, monkeypatch, capsys):
    from pii_scrubber import web

    _, srv = server
    opened = []
    monkeypatch.setattr(web.webbrowser, "open", opened.append)
    monkeypatch.setattr(web, "make_server", lambda *a, **k: pytest.fail("started a second copy"))
    port = srv.server_address[1]
    web.serve(port=port)
    assert opened == [f"http://127.0.0.1:{port}/"]
    assert "already running" in capsys.readouterr().out


def test_another_program_on_the_port_is_not_mistaken_for_us():
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from pii_scrubber.web import already_running

    other = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        assert not already_running(other.server_address[1])
    finally:
        other.shutdown()
        other.server_close()
    assert not already_running(other.server_address[1])


def test_failed_upload_leaves_nothing_behind_and_hides_the_temporary_path(tmp_path):
    from pii_scrubber.web import _plain_error, process_upload

    workdir = tmp_path / "pii-scrubber-web-x"
    workdir.mkdir()
    with pytest.raises(Exception) as failure:
        process_upload(workdir, "secret.pdf", b"not a pdf", use_ner=False, scan_images=False)
    assert list(workdir.iterdir()) == []
    assert str(tmp_path) not in _plain_error(failure.value)


def test_page_on_another_local_port_is_blocked(server):
    base, _ = server
    request = urllib.request.Request(base + "/api/status", headers={"Origin": "http://localhost:3000"})
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request)
    assert error.value.code == 403
