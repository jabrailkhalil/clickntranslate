"""R6 routes on isolated pixel fixtures, with a simulated OCR backend and no screen I/O."""
from contextlib import nullcontext
from pathlib import Path
import subprocess
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw, ImageOps

import arabic_pixel_check
import arabic_screen as screen
import arabic_word
import component_runtime as runtime
import ocr


def crop(*, dark=False, gap=False):
    # The border and outline have opposite brightness to the solid centre.
    image = Image.new("L", (144, 48), 240)
    draw = ImageDraw.Draw(image)
    draw.rectangle((42, 12, 100, 35), fill=23, outline=255, width=2)
    if gap:
        draw.rectangle((66, 10, 78, 40), fill=240)
    if dark:
        image = ImageOps.invert(image)
    return image.convert("RGBA")


def triplet(text="العربية", score=.98):
    return [dict(label=name, text=text, confidence=score, line_mode=True, boxes_count=1, error="")
            for name in ("colour", "wide", "pad")]


def test_contours_keep_the_colour_frame_and_normalize_opposite_polarities():
    light, dark = crop(), crop(dark=True)
    pixels = dark.tobytes()
    gray = screen.screen_line(dark)
    assert gray.mode == "L" and gray.size == dark.size
    assert gray.tobytes() == screen.screen_line(light).tobytes()
    assert gray.getpixel((58, 20)) < 30 and gray.getpixel((0, 0)) > 210
    assert gray.getpixel((42, 20)) >= gray.getpixel((0, 0))
    views = dict(screen.line_views(dark, gray))
    assert views["colour"].tobytes() == dark.convert("RGB").tobytes()
    assert views["wide"].size == (194, 48)
    assert views["pad"].size == (160, 58) and views["pad"].getpixel((0, 0)) == (255,)*3
    assert all(v.mode == "RGB" for v in views.values())
    assert dark.tobytes() == pixels


@pytest.mark.parametrize("reason", [
    "transparent", "blank", "dim", "busy_edge", "touches_edge", "two_rows", "short",
    "very_wide", "too_tall", "too_narrow", "unsupported",
])
def test_unsuitable_selection_is_not_a_line(reason):
    image = crop()
    if reason == "transparent":
        image.putpixel((1, 1), (255, 255, 255, 254))
    elif reason == "blank":
        image = Image.new("L", image.size, 255)
    elif reason == "dim":
        image = image.convert("L").point(lambda v: 150 + v//10)
    elif reason == "busy_edge":
        ImageDraw.Draw(image).line((0, 0, 100, 0), fill="black")
    elif reason == "touches_edge":
        ImageDraw.Draw(image).rectangle((0, 20, 52, 23), fill="black")
    elif reason == "two_rows":
        ImageDraw.Draw(image).rectangle((0, 21, 143, 26), fill=(240, 240, 240, 255))
    elif reason == "unsupported":
        image = image.convert("P")
    else:
        size = dict(short=(80, 11), very_wide=(801, 80), too_tall=(250, 171), too_narrow=(20, 80))
        image = image.resize(size[reason])
    assert screen.screen_line(image) is None


@pytest.fixture
def route(monkeypatch):
    monkeypatch.setattr(ocr, "_ARABIC_SCREEN_CHECK", True)
    monkeypatch.setattr(ocr, "_isolated_rapidocr_enabled", lambda: True)
    monkeypatch.setattr(ocr, "_rapidocr_local_root", lambda: "offline")
    monkeypatch.setattr(runtime, "managed_runtime", lambda *_: None)
    # Isolate the route reached after the earlier word gate abstains.
    monkeypatch.setattr(arabic_word, "word_crop", lambda *a, **kw: None)
    native = Mock(return_value={"results": triplet()})
    ordinary = Mock(return_value=("النص الأصلي", ""))
    monkeypatch.setattr(ocr, "_call_native_ocr_worker", native)
    monkeypatch.setattr(ocr, "_recognize_rapidocr_variants", ordinary)
    worker = ocr.RapidOCRWorker([("raw", crop().convert("L"))], "primary", "screen")
    worker.language_code = "ar"
    worker.word_image = crop(dark=True)
    worker.join_paragraphs = True
    return worker, native, ordinary


def emitted(worker):
    replies = []
    worker.result_ready.connect(replies.append)
    worker.run()
    return replies


@pytest.mark.parametrize("case", ["flag_off", "no_image", "auto", "en", "copy", "cancelled",
                                 "not_isolated", "old_adapter", "long_line", "blank"])
def test_rapid_line_gate_avoids_unrelated_requests(route, monkeypatch, case):
    worker, native, ordinary = route
    if case == "flag_off":
        monkeypatch.setattr(ocr, "_ARABIC_SCREEN_CHECK", False)
    elif case == "no_image":
        del worker.word_image
    elif case in ("auto", "en"):
        worker.language_code = case
    elif case == "copy":
        worker.join_paragraphs = False
    elif case == "cancelled":
        worker.cancel()
    elif case == "not_isolated":
        monkeypatch.setattr(ocr, "_isolated_rapidocr_enabled", lambda: False)
    elif case == "old_adapter":
        monkeypatch.setattr(runtime, "managed_runtime", lambda *_: {"command": ["unused"]})
        monkeypatch.setattr(runtime, "source_ocr_adapter_command", lambda _: None)
    elif case == "long_line":
        worker.word_image = crop().resize((300, 48))
        assert screen.screen_line(worker.word_image) is not None
    else:
        worker.word_image = Image.new("L", (90, 30), 255)
    assert emitted(worker) == ([] if case == "cancelled" else ["النص الأصلي"])
    assert ordinary.call_count == int(case != "cancelled")
    native.assert_not_called()


def test_confirmed_word_still_precedes_all_line_reads(route, monkeypatch):
    worker, native, ordinary = route
    monkeypatch.setattr(arabic_word, "word_crop", lambda image, **kw: image)
    monkeypatch.setattr(ocr, "_rapid_word_text", lambda *_: "علم")
    monkeypatch.setattr(arabic_pixel_check, "confirmed_word", lambda *_: "عَلَم")
    assert emitted(worker) == ["عَلَم"]
    native.assert_not_called()
    ordinary.assert_not_called()
    assert worker.word_image is None


def test_three_views_share_one_offline_request_and_skip_page_ocr(route, monkeypatch, tmp_path):
    import ocr_worker

    worker, native, ordinary = route
    model = Mock()
    monkeypatch.setattr(ocr_worker, "_rapidocr_engine", lambda _: model)
    read = Mock(return_value=[([[1, 1], [70, 1], [70, 21], [1, 21]], "العربية", .98)])
    monkeypatch.setattr(arabic_word, "rapid_word_items", read)

    def send(payload, *, pil_variants, cancel_check):
        images = []
        for label, pic in pil_variants:
            path = tmp_path / (label + ".png")
            pic.save(path)
            images.append(dict(path=str(path), label=label))
        return {"results": ocr_worker._recognize_rapidocr(dict(payload, images=images))}

    native.side_effect = send
    assert emitted(worker) == ["العربية"]
    native.assert_called_once()
    request = native.call_args.args[0]
    assert request["arabic_line"] is True and request["allow_download"] is False
    assert request["language_code"] == "ar" and request["engine"] == "rapidocr"
    assert [v[0] for v in native.call_args.kwargs["pil_variants"]] == ["colour", "wide", "pad"]
    assert native.call_args.kwargs["cancel_check"].__self__ is worker
    assert read.call_count == 3 and all(c.args[0] is model for c in read.call_args_list)
    model.assert_not_called()
    ordinary.assert_not_called()
    assert worker.word_image is None and worker.failure_reason is None


@pytest.mark.parametrize("bad", [
    "missing", "duplicate", "unknown", "failure", "response", "transport", "bad_text",
    "false_ack", "string_ack", "missing_ack", "boxes", "bool_boxes", "bool_score",
    "nan", "inf", "negative", "too_high", "below_floor", "garbage",
])
def test_malformed_or_weak_triplet_cannot_even_rescue_empty_text(route, bad):
    worker, native, ordinary = route
    rows = triplet()
    native.return_value = {"results": rows}
    ordinary.return_value = ("", "rapidocr_empty")
    if bad == "missing":
        rows.pop()
    elif bad == "missing_ack":
        rows[0].pop("line_mode")
    elif bad == "response":
        native.return_value = None
    elif bad == "transport":
        native.side_effect = RuntimeError("unavailable")
    else:
        changes = dict(duplicate={"label": "wide"}, unknown={"label": "other"}, failure={"error": "failed"},
                       false_ack={"line_mode": False}, string_ack={"line_mode": "false"},
                       boxes={"boxes_count": 2}, bool_boxes={"boxes_count": True}, bad_text={"text": ["wrong"]},
                       bool_score={"confidence": True}, nan={"confidence": float("nan")},
                       inf={"confidence": float("inf")}, negative={"confidence": -.1},
                       too_high={"confidence": 1.01}, below_floor={"confidence": .59},
                       garbage={"confidence": "unknown"})
        rows[0].update(changes[bad])
    assert emitted(worker) == [""]
    ordinary.assert_called_once()
    assert worker.failure_reason == "rapidocr_empty"


def test_cancel_after_line_request_never_emits_or_falls_back(route):
    worker, native, ordinary = route
    native.side_effect = lambda *a, **kw: worker.cancel() or {"results": triplet()}
    assert emitted(worker) == []
    native.assert_called_once()
    ordinary.assert_not_called()


def test_medium_confidence_agreement_can_rescue_empty_page(route):
    worker, native, ordinary = route
    rows = triplet(score=.82)
    rows[2]["text"] = "اقتراح"
    native.return_value = {"results": rows}
    ordinary.return_value = ("", "rapidocr_empty")
    assert emitted(worker) == ["العربية"]
    ordinary.assert_called_once()
    assert worker.failure_reason is None


def test_large_gap_prevents_losing_word_boundaries(route):
    worker, _, ordinary = route
    worker.word_image = crop(gap=True)
    ordinary.return_value = ("كلمتان هنا", "")
    assert emitted(worker) == ["كلمتان هنا"]
    ordinary.assert_called_once()


@pytest.mark.parametrize("dark", [False, True])
def test_gray_background_between_outlined_words_is_not_a_connecting_stroke(route, dark):
    worker, _, ordinary = route
    image = Image.new("L", (144, 48), 135)
    for x in (20, 90):
        ImageDraw.Draw(image).rectangle((x, 12, x+30, 35), fill=0, outline=255, width=2)
    worker.word_image = (ImageOps.invert(image) if dark else image).convert("RGBA")
    ordinary.return_value = ("كلمتان هنا", "")
    assert emitted(worker) == ["كلمتان هنا"]
    ordinary.assert_called_once()


@pytest.mark.parametrize("changes", [
    {"language_code": "en"}, {"arabic_line": False}, {"count": 1}, {"count": 2}, {"count": 4},
])
def test_rapid_adapter_needs_explicit_arabic_line_request_with_three_images(monkeypatch, tmp_path, changes):
    import ocr_worker

    image = tmp_path / "frame.png"
    crop().save(image)
    labels = ["colour", "wide", "pad", "colour"][:changes.get("count", 3)]
    request = dict(language_code=changes.get("language_code", "ar"), arabic_line=changes.get("arabic_line", True),
                   images=[dict(path=str(image), label=label) for label in labels])
    model = Mock(return_value=[])
    probe = Mock(return_value=[])
    monkeypatch.setattr(ocr_worker, "_rapidocr_engine", lambda _: model)
    monkeypatch.setattr(ocr_worker, "_parse_rapidocr_output", lambda *a, **k: [])
    monkeypatch.setattr(arabic_word, "rapid_word_items", probe)
    rows = ocr_worker._recognize_rapidocr(request)
    assert len(rows) == len(labels) and all("line_mode" not in row and not row["error"] for row in rows)
    assert model.call_count == len(labels)
    probe.assert_not_called()


@pytest.mark.parametrize("old", ["OK", "HP", "F1", "X5", "12px", "٢A", "ééé", "123", "١٢٣",
                                 "Exit", "السعر 42", "  وَقْتٌ  "])
def test_proposal_preserves_numbers_latin_ui_and_existing_arabic(route, old):
    worker, native, ordinary = route
    native.return_value = {"results": triplet(score=.8)}
    ordinary.return_value = (old, "")
    assert emitted(worker) == [old]
    ordinary.assert_called_once()


@pytest.mark.parametrize("foreign", ["OK", "X5", "123", "١٢٣", "بدء A", "سنة ٢٠٢٦"])
def test_non_arabic_triplet_never_short_circuits_or_proposes(foreign):
    assert screen.rapid_consensus(triplet(foreign), screen.screen_line(crop())) == (None, None)


def tsv_page(words, confidence="94.7500"):
    return dict(text=words, left=[80 - i*40 for i in range(len(words))], top=[4]*len(words),
                width=[36]*len(words), height=[14]*len(words), conf=[confidence]*len(words))


@pytest.mark.parametrize("old", ["OK", "X5", "١٢", "سنة 3", "سَلام", "سلام!", "في بيت",
                                 "ÉØ", "äöü", "ＡＢ", "ДА"])
def test_tesseract_does_not_remove_latin_digits_marks_punctuation_or_boundaries(old):
    page = tsv_page(["سلام"])
    assert screen.choose_tesseract(old, page, {("raw", 6): page, ("enhanced", 7): page}) == old


def test_tesseract_requires_independent_views_and_ignores_irrelevant_modes():
    page = tsv_page(["سلام"], "80")
    options = {("raw", 6): page, ("raw", 7): page, ("enhanced", 8): page, ("binary", 13): page}
    assert screen.choose_tesseract("سللم", page, options) == "سللم"
    options["enhanced", 7] = page
    assert screen.choose_tesseract("سللم", page, options) == "سلام"
    options["enhanced", 6] = options["binary", 6] = tsv_page(["سللم"])
    assert screen.choose_tesseract("سللم", page, options) == "سللم"


@pytest.mark.parametrize("values", [[], ["93"], ["93", "nan"], ["101", "99"], ["92", "57.99"]])
def test_each_tesseract_word_needs_valid_confidence(values):
    page = tsv_page(["صباح", "الخير"])
    other = dict(page, conf=values)
    assert screen.choose_tesseract("", other, {("raw", 6): page, ("binary", 7): page}) == ""


@pytest.mark.parametrize("case", ["select", "disabled", "bad_conf", "cancel", "confirmed"])
def test_tesseract_worker_uses_the_extra_tsv_page_only_after_word_abstention(monkeypatch, tmp_path, case):
    # Three ordinary mode-6 reads. The first wins ordinary ties. Two other
    # views can independently support the last page in the screen route.
    variants = [(label, Image.new("L", (320, 190), 255)) for label in ("raw", "enhanced", "binary")]
    worker = ocr.TesseractOCRWorker(variants, "ar", "offline", "primary", "tess")
    worker.join_paragraphs = True
    worker.word_image = crop(dark=True)
    monkeypatch.setattr(ocr, "_ARABIC_SCREEN_CHECK", case != "disabled")
    monkeypatch.setattr(ocr, "_configure_installed_tesseract_data", lambda *_: str(tmp_path))
    monkeypatch.setattr(ocr, "_score_recognized_text", lambda _: 1)
    monkeypatch.setattr(runtime, "tesseract_generation", lambda _: (None, tmp_path, {}))
    monkeypatch.setattr(runtime, "tesseract_lease", lambda _: nullcontext())
    monkeypatch.setattr(runtime, "recognize_tesseract", lambda *a, **k: pytest.fail("unexpected single read"))
    monkeypatch.setattr(arabic_word, "word_crop", lambda image, **k: image if case == "confirmed" else None)
    if case == "confirmed":
        monkeypatch.setattr(ocr, "_run_tesseract_ocr_image_with_cmd", lambda *_a, **_kw: "علم")
        monkeypatch.setattr(arabic_pixel_check, "confirmed_word", lambda *_: "عَلَم")
    batches = []

    def native(argv, **kwargs):
        folder = Path(kwargs["cwd"])
        paths = (folder / argv[1]).read_text(encoding="ascii").splitlines()
        batches.append((argv[argv.index("--psm")+1], len(paths)))
        if len(paths) == 4:
            with Image.open(folder / paths[3]) as img:
                assert img.mode == "L" and img.tobytes() == screen.screen_line(crop(dark=True)).tobytes()
        data = "level\tpage_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        for idx in range(1, len(paths)+1):
            text = "سللم" if idx == 1 else "سلام"
            conf = "bad" if case == "bad_conf" and idx == 4 else "94.7500"
            data += f"1\t{idx}\t0\t0\t120\t40\t-1\t\n5\t{idx}\t4\t3\t64\t21\t{conf}\t{text}\n"
        if case == "cancel":
            worker.cancel()
        return subprocess.CompletedProcess(argv, 0, stdout=data)

    monkeypatch.setattr(runtime, "run_cancellable", native)
    expected = dict(select=["سلام"], disabled=["سللم"], bad_conf=["سللم"], cancel=[], confirmed=["عَلَم"])
    assert emitted(worker) == expected[case]
    assert batches == ([] if case == "confirmed" else [("6", 3 if case == "disabled" else 4)])
    assert worker.word_image is None
