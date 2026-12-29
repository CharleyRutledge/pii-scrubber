"""The image reader is downloaded when first needed (the download itself is faked)."""

import subprocess

import pytest

from pii_scrubber import ocr


@pytest.fixture
def no_engine(monkeypatch):
    state = {"engine": None, "installs": 0}

    def engine():
        return state["engine"]

    engine.cache_clear = lambda: None
    monkeypatch.setattr(ocr, "_rapidocr_engine", engine)
    monkeypatch.setattr(ocr, "_tesseract", lambda: None)
    monkeypatch.setattr(ocr, "_download", {"enabled": False, "notify": None, "running": False})
    return state


def test_library_use_never_installs_anything(no_engine, monkeypatch):
    monkeypatch.setattr(ocr, "_pip_install", lambda: pytest.fail("should not install"))
    with pytest.raises(ocr.OcrUnavailable, match=r"pii-scrubber\[ocr\]"):
        ocr._backend()


def test_downloads_once_and_says_so(no_engine, monkeypatch):
    said = []

    def install():
        assert ocr.downloading()
        no_engine["installs"] += 1
        no_engine["engine"] = object()

    monkeypatch.setattr(ocr, "_pip_install", install)
    ocr.enable_download(lambda: said.append(1))
    assert ocr._backend() == ocr._backend() == "rapidocr"
    assert no_engine["installs"] == len(said) == 1
    assert not ocr.downloading()


def test_failed_download_is_an_error(no_engine, monkeypatch):
    def install():
        raise subprocess.CalledProcessError(1, "pip")

    monkeypatch.setattr(ocr, "_pip_install", install)
    ocr.enable_download()
    with pytest.raises(ocr.OcrUnavailable, match="Nothing was redacted"):
        ocr._backend()
    assert not ocr.downloading()


def test_download_that_does_not_start_is_an_error(no_engine, monkeypatch):
    monkeypatch.setattr(ocr, "_pip_install", lambda: None)
    ocr.enable_download()
    with pytest.raises(ocr.OcrUnavailable, match="does not start"):
        ocr._backend()
