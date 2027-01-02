"""Selection-only OCR preview. These tests require no network or installed models."""

import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw, ImageOps, ImageFont

import component_runtime
import ocr
import ocr_line_config
import ocr_line_geometry as geometry
import ocr_line_mode as lines
import ocr_line_spacing as spacing
import ocr_line_tesseract as tess
import rapidocr_models


def caption(text="Click to continue", size=20, count=1):
    font = ImageFont.load_default(size=size)
    lft, top, r, b = font.getbbox(text)
    slot = b - top + 12
    im = Image.new("L", (r - lft + 20, slot * count), 255)
    pen = ImageDraw.Draw(im)
    for n in range(count):
        pen.text((10 - lft, slot * n + 6 - top), text, fill=0, font=font)
    return im


@pytest.fixture
def worker(monkeypatch):
    monkeypatch.setattr(ocr, "_BAND_READER", True)
    return SimpleNamespace(language_code="en", join_paragraphs=True, _is_cancelled=lambda: False)


def answer(**updates):
    return dict(
        dict(
            label="band-0",
            band_version=2,
            screen_line=True,
            error="",
            boxes_count=1,
            confidence=0.96,
            text="Click to continue",
        ),
        **updates,
    )


@pytest.mark.parametrize(
    "enabled,platform,frozen,conflict,want",
    [
        ("0", "win32", False, "", False),
        ("1", "win32", False, "", True),
        ("1", "linux", False, "", False),
        ("1", "darwin", False, "", False),
        ("1", "win32", True, "", False),
        ("1", "win32", False, "ARABIC_SCREEN_CHECK", False),
        ("1", "win32", False, "MULTISCRIPT_OCR", False),
        ("1", "win32", False, "ARABIC_PIXEL_CHECK", False),
    ],
)
def test_preview_is_explicit(monkeypatch, enabled, platform, frozen, conflict, want):
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setenv("CLICKNTRANSLATE_OCR_BANDS", enabled)
    for key in ["ARABIC_SCREEN_CHECK", "MULTISCRIPT_OCR", "ARABIC_PIXEL_CHECK"]:
        monkeypatch.setenv("CLICKNTRANSLATE_" + key, "1" if conflict == key else "0")
    assert runpy.run_path(ocr_line_config.__file__)["ENABLED"] is want


def test_optional_model_not_added_to_installation(monkeypatch):
    assets = dict(rapidocr_models.MODEL_ASSETS)
    codes = dict(rapidocr_models.LANGUAGE_MODELS)
    monkeypatch.setattr(rapidocr_models, "_BAND_READER", True)
    assert rapidocr_models._languages()["ko"] == "korean"
    assert rapidocr_models._asset("korean")[1] == 13488748
    assert assets == rapidocr_models.MODEL_ASSETS
    assert codes == rapidocr_models.LANGUAGE_MODELS


@pytest.mark.parametrize("count", [1, 2, 3])
@pytest.mark.parametrize("invert", [True, False])
def test_all_ink_in_correct_row(count, invert):
    im = caption(count=count)
    original = im.tobytes()
    rects = geometry.bands(ImageOps.invert(im) if invert else im)
    assert len(rects) == count
    remaining = im.copy()
    for x, y, r, b in rects:
        assert 0 <= x < r <= im.width and 0 <= y < b <= im.height
        remaining.paste(255, (x, y, r, b))
    assert remaining.getextrema()[0] >= 248
    assert im.tobytes() == original


@pytest.mark.parametrize("mode", ["RGBA", "RGB", "L", "P"])
def test_empty_and_transparent_are_not_lines(mode):
    assert not geometry.bands(Image.new(mode, (120, 45)))
    alpha = caption().convert("RGBA")
    alpha.putpixel((0, 0), (255, 255, 255, 254))
    assert not geometry.bands(alpha)


@pytest.mark.parametrize(
    "language,join,cancel",
    [
        ("en", False, False),
        ("auto", True, False),
        ("universal", True, False),
        ("en", True, True),
        ("xx", True, False),
    ],
)
def test_no_positional_auto_or_cancelled_calls(monkeypatch, worker, language, join, cancel):
    worker.language_code = language
    worker.join_paragraphs = join
    worker._is_cancelled = lambda: cancel
    invoke = Mock()
    monkeypatch.setattr(ocr, "_call_native_ocr_worker", invoke)
    assert ocr._try_band(worker, "rapidocr", caption()) is None
    invoke.assert_not_called()


def test_old_adapter_not_sent_fragments(monkeypatch, worker):
    import native_worker_client

    invoke = Mock()
    monkeypatch.setattr(native_worker_client.OCR_CLIENT, "request", invoke)
    monkeypatch.setattr(ocr, "_isolated_rapidocr_enabled", lambda: True)
    probe = Mock(return_value={"receipt": {}, "command": ["legacy"]})
    monkeypatch.setattr(component_runtime, "managed_runtime", probe)
    monkeypatch.setattr(component_runtime, "source_ocr_adapter_command", lambda _: None)
    assert ocr._try_band(worker, "rapidocr", caption()) is None
    probe.assert_called_once_with("rapidocr")
    invoke.assert_not_called()
    with pytest.raises(RuntimeError, match="cannot accept line crops"):
        ocr._call_native_ocr_worker({"engine": "rapidocr", "band_version": 2})


@pytest.mark.parametrize(
    "change",
    [
        {"text": ""},
        {"text": "AB^^^^^^"},
        {"text": "A"},
        {"text": "1"},
        {"confidence": float("nan")},
        {"confidence": True},
        {"confidence": 0.2},
        {"label": "band-1"},
        {"band_version": 1},
        {"error": "stale"},
        {"screen_line": False},
        {"boxes_count": True},
        {"text": "first\nsecond"},
        {"text": "A B"},
    ],
)
def test_incomplete_band_falls_back(worker, monkeypatch, change):
    monkeypatch.setattr(ocr, "_isolated_rapidocr_enabled", lambda: True)
    monkeypatch.setattr(component_runtime, "managed_runtime", lambda _: None)
    monkeypatch.setattr(ocr, "_rapidocr_local_root", lambda: "")
    invoke = Mock(return_value={"results": [answer(**change)]})
    monkeypatch.setattr(ocr, "_call_native_ocr_worker", invoke)
    assert ocr._try_band(worker, "rapidocr", caption()) is None
    invoke.assert_called_once()
    assert invoke.call_args.args[0]["allow_download"] is False
    assert not hasattr(worker, "screen_route")


def test_mixed_success_cannot_drop_one_row():
    im = caption(count=2)
    boxes = geometry.bands(im)
    assert len(boxes) == 2
    pieces = [(f"band-{i}", im.crop(box)) for i, box in enumerate(boxes)]
    rows = [answer(), answer(label="band-1")]
    assert lines.accept_rows(rows, pieces, boxes).count("Click to continue") == 2
    assert lines.accept_rows(rows[:1], pieces, boxes) is None
    assert lines.accept_rows(rows[::-1], pieces, boxes) is None
    rows[1]["confidence"] = 0.33
    assert lines.accept_rows(rows, pieces, boxes) is None


def test_scoring_does_not_change_returned_marks(worker, monkeypatch):
    original = "مَلَكٌ في السماء"
    worker.language_code = "ar"
    monkeypatch.setattr(ocr, "_isolated_rapidocr_enabled", lambda: True)
    monkeypatch.setattr(component_runtime, "managed_runtime", lambda _: None)
    monkeypatch.setattr(ocr, "_rapidocr_local_root", lambda: "")
    monkeypatch.setattr(
        ocr, "_call_native_ocr_worker", Mock(return_value={"results": [answer(text=original)]})
    )
    assert lines.validation_text(original, "ar") == "ملك في السماء"
    assert ocr._try_band(worker, "rapidocr", caption()) == original


def test_cancel_after_reply_discards_reading(worker, monkeypatch):
    worker.cancel_requested = False
    worker._is_cancelled = lambda: worker.cancel_requested

    def invoke(*args, **kwargs):
        worker.cancel_requested = True
        return {"results": [answer()]}

    monkeypatch.setattr(ocr, "_isolated_rapidocr_enabled", lambda: True)
    monkeypatch.setattr(component_runtime, "managed_runtime", lambda _: None)
    monkeypatch.setattr(ocr, "_rapidocr_local_root", lambda: "")
    monkeypatch.setattr(ocr, "_call_native_ocr_worker", invoke)
    assert ocr._try_band(worker, "rapidocr", caption()) is None
    assert worker._is_cancelled()


@pytest.mark.parametrize(
    "code,text", [("ko", "작업 12개"), ("zh", "第12章 任务"), ("ko", "설정·기록 관리")]
)
def test_spacing_preserves_symbols(code, text):
    im = caption()
    new = spacing.reinforce(lines.gaps(text, im, code), im, code)
    assert new.replace(" ", "") == text.replace(" ", "")
    assert new.count(" ") >= text.count(" ")


def test_tsv_and_native_cjk_output_must_match(monkeypatch):
    header = "level\tpage_num\tleft\ttop\twidth\theight\ttext\tconf\n"
    captured = []

    def run(argv, **opts):
        captured.append(argv)
        root = Path(opts["cwd"])
        (root / "result.tsv").write_text(header + "1\t1\t0\t0\t80\t40\t\t-1\n", encoding="utf8")
        (root / "result.txt").write_text("第1章\f第2章", encoding="utf8")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(component_runtime, "run_cancellable", run)
    monkeypatch.setattr(component_runtime, "native_data_path", str)
    with pytest.raises(component_runtime.ComponentError):
        component_runtime.recognize_tesseract_batch([caption()], "ocr", "data", "jpn", 7, line_text=True)
    assert "tessedit_create_txt=1" in captured[0]
    assert "tessedit_create_tsv=1" in captured[0]


def test_empty_cjk_page_does_not_shortcut(monkeypatch):
    monkeypatch.setattr(component_runtime, "recognize_tesseract_batch", lambda *a, **k: [])
    im = caption()
    assert tess.east_asian_rows(im, "ko", "cmd", "dir", "kor", lambda: False, [(0, 0, *im.size)]) is None


@pytest.mark.parametrize(
    "code,expected", [("en", True), ("universal", False), ("auto", False), ("xx", False)]
)
def test_tesseract_batch_is_limited_to_explicit_codes(monkeypatch, code, expected):
    monkeypatch.setattr(ocr, "_BAND_READER", True)
    im = caption()
    w = ocr.TesseractOCRWorker([("raw", im)], code, "tesseract", "primary", 1)
    w.join_paragraphs = True
    w.band_image = im
    monkeypatch.setattr(ocr, "_try_band", lambda *args: None)
    normal = Mock(return_value="")
    monkeypatch.setattr(ocr, "_recognize_tesseract_variants_with_cmd", normal)
    w.run()
    normal.assert_called_once()
    assert normal.call_args.kwargs.get("batch_area", False) is expected


def test_width_check_precedes_chinese_spacing(monkeypatch):
    import screen_reader

    im = caption()
    raw = "一二三四五六七八九十"
    monkeypatch.setattr(lines, "choose", lambda *a: dict(text=raw, policy="raw"))
    monkeypatch.setattr(screen_reader, "analyze", lambda _: ("mock", 16))
    widths = []

    def check(row, *args):
        widths.append(row["text"])
        return dict(row, text=raw + "百")

    monkeypatch.setattr(lines, "gaps", lambda text, *args: text[:4] + " " + text[4:])
    result = lines.recognize(None, im, "zh", None, check)
    assert widths == [raw]
    assert result["text"] == raw[:4] + " " + raw[4:] + "百"


@pytest.mark.parametrize("native,ok", [("第 1 章", True), ("第2章", False)])
def test_tesseract_cjk_pairs_same_nonspace_symbols(monkeypatch, native, ok):
    def run(argv, **opts):
        root = Path(opts["cwd"])
        (root / "result.tsv").write_text(
            "level\tpage_num\tleft\ttop\twidth\theight\ttext\tconf\n"
            "1\t1\t0\t0\t80\t40\t\t-1\n5\t1\t0\t0\t80\t40\t第1章\t97\n",
            encoding="utf8",
        )
        (root / "result.txt").write_text(native, encoding="utf8")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(component_runtime, "run_cancellable", run)
    monkeypatch.setattr(component_runtime, "native_data_path", str)

    def batch():
        return component_runtime.recognize_tesseract_batch(
            [caption()], "ocr", "data", "jpn", 7, line_text=True
        )

    if ok:
        assert batch()[0]["line_text"] == native
    else:
        with pytest.raises(component_runtime.ComponentError):
            batch()


def test_source_worker_and_one_shot_share_local_models(monkeypatch, tmp_path):
    from native_worker_client import OCR_CLIENT

    key = "CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR"
    monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.setattr(ocr, "_BAND_READER", True)
    monkeypatch.setattr(ocr.platform_support, "IS_WINDOWS", True)
    monkeypatch.setattr(ocr, "_native_ocr_worker_command", lambda: ["test"])
    monkeypatch.setattr(component_runtime, "managed_runtime", lambda _: None)
    capture = Mock(return_value={"prepared": True})
    monkeypatch.setattr(OCR_CLIENT, "request", capture)
    ocr._call_native_ocr_worker({"engine": "rapidocr", "action": "prepare", "allow_download": False})
    assert capture.call_args.kwargs["environment"][key] == str(tmp_path)
    assert key not in component_runtime.worker_environment(managed=True)
