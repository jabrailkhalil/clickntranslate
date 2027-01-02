"""Default managed batching must keep the original hypotheses and page ownership."""

from types import SimpleNamespace
import pytest
import component_runtime as runtime
import ocr


@pytest.fixture
def eligible(monkeypatch):
    monkeypatch.setattr(ocr, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(ocr, "_SCREEN_READER", False)
    monkeypatch.setattr(ocr, "_ARABIC_SCREEN_CHECK", False)
    for name in ("CLICKNTRANSLATE_OCR_BANDS", "CLICKNTRANSLATE_ARABIC_PIXEL_CHECK"):
        monkeypatch.delenv(name, raising=False)

    def check(mode="translate", diagnostics=False, code="zh", w=800, h=220):
        return ocr._batch_area_enabled(mode, diagnostics, code, SimpleNamespace(width=w, height=h))

    return check


def test_default_scope(eligible, monkeypatch):
    assert eligible()
    for lang in ("de", "ar", "ru", "ko", "fa"):
        assert eligible(code=lang)
    for opts in (
        dict(code="auto"),
        dict(code="universal"),
        dict(mode="copy"),
        dict(diagnostics=True),
        dict(w=801),
        dict(h=221),
        dict(w=0),
    ):
        assert not eligible(**opts)
    for platform in ("linux", "darwin"):
        monkeypatch.setattr(ocr.sys, "platform", platform)
        assert not eligible()


@pytest.mark.parametrize("value", ["0", "1"])
def test_explicit_mode_takes_precedence(eligible, monkeypatch, value):
    monkeypatch.setenv("CLICKNTRANSLATE_OCR_BANDS", value)
    assert not eligible()


def test_no_managed_command_no_batch(monkeypatch):
    monkeypatch.setattr(runtime, "tesseract_generation", lambda _: None)
    monkeypatch.setattr(
        runtime, "recognize_tesseract_batch", lambda *_a, **_kw: pytest.fail("must not launch")
    )
    assert ocr._tesseract_screen_pages([("x", object())], "unknown", "data", None, None) == (None, None, None)


@pytest.mark.parametrize(
    "result",
    [
        "level\tpage_num\tleft\ttop\twidth\theight\ttext\n5\t1\t0\t0\t20\t20\twrong\n1\t2\t0\t0\t20\t20\t\n",
        "level\tpage_num\tleft\ttop\twidth\theight\ttext\n1\t1\t0\t0\t20\t20\t\n5\t2\t0\t0\t20\t20\twrong\n",
        "page_num\tleft\ttop\twidth\theight\ttext\n1\t0\t0\t20\t20\twrong\n2\t0\t0\t20\t20\twrong\n",
    ],
)
def test_reject_tsv_without_page_start(result):
    with pytest.raises(runtime.ComponentError):
        runtime._tesseract_batch_pages(result, 2)
