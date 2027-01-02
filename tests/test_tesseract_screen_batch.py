"""The optional screen reader must preserve the older selection and cancellation rules."""
from contextlib import nullcontext
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

from PIL import Image
import pytest

import component_runtime as runtime
import ocr


def page(label, psm):
    return dict(text=[f"{label}{psm}"], left=[5], top=[6], width=[30], height=[20], conf=["93.25"])


@pytest.fixture
def local(monkeypatch, tmp_path):
    images = [Image.new("L", size) for size in [(120, 45), (200, 150), (200, 150), (100, 25)]]
    labels = {id(im): label for im, label in zip(images, ("raw", "enhanced", "binary", "line"))}
    variants = [(labels[id(im)], im) for im in images[:3]]
    batches, singles, scores = [], [], []
    choose = Mock(return_value="confirmed")

    def batch(frames, cmd, path, lang, psm, **kwargs):
        names = [labels[id(im)] for im in frames]
        batches.append((psm, names))
        return [page(name, psm) for name in names]

    def recognize(im, cmd, path, lang, psm, positions=False, **kwargs):
        name = labels[id(im)]
        singles.append((name, psm))
        return page(name, psm) if positions else f"{name}{psm}"

    def read(*, frames=variants, language="ara", joined=True, enabled=True, line=images[3], cancel=None):
        return ocr._recognize_tesseract_variants_with_cmd(
            frames, "cmd", language, "primary", "session", join_paragraphs=joined,
            batch_word=enabled, screen_line=line, cancel_check=cancel)

    monkeypatch.setattr(ocr, "_ARABIC_SCREEN_CHECK", True)
    monkeypatch.setattr(ocr, "_configure_installed_tesseract_data", lambda *_: str(tmp_path))
    monkeypatch.setattr(ocr, "_score_recognized_text", lambda text: scores.append(text) or 1)
    monkeypatch.setattr(runtime, "tesseract_generation", lambda _: (None, tmp_path, {}))
    monkeypatch.setattr(runtime, "tesseract_lease", lambda _: nullcontext())
    monkeypatch.setattr(runtime, "recognize_tesseract_batch", batch)
    monkeypatch.setattr(runtime, "recognize_tesseract", recognize)
    monkeypatch.setitem(sys.modules, "arabic_screen", SimpleNamespace(choose_tesseract=choose))
    return SimpleNamespace(read=read, batches=batches, singles=singles, scores=scores,
                           choose=choose, variants=variants, labels=labels)


def test_all_shared_modes_are_batched_but_ranking_order_and_ties_are_unchanged(local):
    assert local.read() == "confirmed"
    assert not local.singles
    labels = ["raw", "enhanced", "binary"]
    assert local.batches == [(6, labels + ["line"])] + [(n, labels) for n in (7, 8, 11, 13)]
    # First score each page, then the winner of the variant. The extra line is excluded.
    assert local.scores == (["raw7", "raw8", "raw13", "raw6", "raw11", "raw7"] +
                            [f"{label}{n}" for label in labels[1:] for n in (6, 7, 8, 13, 11, 6)])
    options = {(key, n): page(key, n) for key in labels for n in (6, 7, 8, 13, 11)}
    local.choose.assert_called_once_with("raw7", page("line", 6), options)


def test_partial_overlap_collects_single_reads_as_well(local):
    image = Image.new("L", (320, 220))
    local.labels[id(image)] = "enhanced"
    frames = [local.variants[0], ("enhanced", image)]
    assert local.read(frames=frames) == "confirmed"
    assert local.batches == [(6, ["raw", "enhanced", "line"])]
    assert local.singles == [("raw", n) for n in (7, 8, 13, 11)]
    assert local.choose.call_args.args[2] == {
        (label, n): page(label, n) for label, n in local.singles + [("raw", 6), ("enhanced", 6)]}


def test_no_extra_frame_still_batches_shared_modes(local):
    assert local.read(frames=local.variants[:2], line=None) == "raw7"
    assert local.batches == [(n, ["raw", "enhanced"]) for n in (6, 7, 8, 11, 13)]
    assert not local.singles
    local.choose.assert_not_called()


def test_old_flag_alone_retains_the_original_mode_six_batch(local, monkeypatch):
    monkeypatch.setattr(ocr, "_ARABIC_SCREEN_CHECK", False)
    assert local.read() == "raw7"
    assert local.batches == [(6, ["raw", "enhanced", "binary"])]
    assert len(local.singles) == 12
    local.choose.assert_not_called()


@pytest.mark.parametrize("args", [{"joined": False}, {"enabled": False}, {"language": "eng"}])
def test_other_paths_are_unchanged(local, args):
    assert local.read(**args) == "raw7"
    assert not local.batches and len(local.singles) == 15
    local.choose.assert_not_called()


def test_unmanaged_executable_never_batches(local, monkeypatch):
    monkeypatch.setattr(runtime, "tesseract_generation", lambda _: None)
    monkeypatch.setattr(ocr, "_run_tesseract_ocr_image_with_cmd", lambda *_a, **_kw: "single")
    assert local.read() == "single"
    assert not local.batches
    local.choose.assert_not_called()


@pytest.mark.parametrize("error", ["exception", "short", "malformed"])
def test_failed_batch_restores_the_original_reads(local, monkeypatch, error):
    original = runtime.recognize_tesseract_batch

    def broken(*args, **kwargs):
        if args[4] != 7:
            return original(*args, **kwargs)
        if error == "exception":
            raise ValueError("unavailable")
        return [page("bad", 7)] if error == "short" else [{}, {}, {}]

    monkeypatch.setattr(runtime, "recognize_tesseract_batch", broken)
    assert local.read() == "raw7"
    assert len(local.singles) == 15
    local.choose.assert_not_called()


@pytest.mark.parametrize("answer", [None, "", "   ", 15, RuntimeError("error")])
def test_selector_failure_keeps_the_ordinary_result(local, answer):
    local.choose.side_effect = [answer]
    assert local.read() == "raw7"
    assert len(local.batches) == 5 and not local.singles


def test_cancel_before_second_batch_does_not_fall_back(local):
    assert local.read(cancel=lambda: bool(local.batches)) == ""
    assert len(local.batches) == 1 and not local.singles
    local.choose.assert_not_called()


def test_cancel_on_selection_suppresses_result(local):
    assert local.read(cancel=lambda: local.choose.called) == ""
    local.choose.assert_called_once()


@pytest.mark.parametrize("confidence", [True, False])
def test_optional_confidence_keeps_its_original_spelling(monkeypatch, tmp_path, confidence):
    extra = "\tconf" if confidence else ""
    header = f"level\tpage_num\tleft\ttop\twidth\theight{extra}\ttext\n"
    row = "5\t1\t3\t5\t20\t10" + ("\t93.25000" if confidence else "") + "\tOCR\n"
    batch, = runtime._tesseract_batch_pages(header + row, 1)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, stdout=header + row))
    single = runtime.recognize_tesseract(Image.new("L", (30, 20)), "cmd", tmp_path, "ara", 6, positions=True)
    assert batch == single
    assert batch.get("conf") == (["93.25000"] if confidence else None)
