"""Verify when the explicit Windows area worker may omit the binary pass."""
from types import SimpleNamespace

import pytest

import ocr


LABELS = ("raw", "raw", "enhanced", "binary")


def run_worker(monkeypatch, responses, *, language="en", labels=LABELS, join=False, cancel_at=None):
    calls = []
    emitted = []
    attempts = [(label, i) for i, label in enumerate(labels)]
    worker = ocr.OCRWorker(0, language, attempts=attempts)
    worker.join_paragraphs = join
    worker.result_ready.connect(emitted.append)

    async def recognize(index, engine):
        calls.append(index)
        if index == cancel_at:
            worker.cancel()
        text = responses[index]
        if isinstance(text, Exception):
            raise text
        if text is None:
            return None
        return SimpleNamespace(lines=[SimpleNamespace(text=line, words=[]) for line in text.splitlines()])

    monkeypatch.setattr(ocr, "_get_windows_ocr_engine", lambda tag: object())
    monkeypatch.setattr(ocr, "_get_universal_ocr_engine", lambda: None)
    monkeypatch.setattr(ocr, "run_ocr_with_engine", recognize)
    worker.run()
    return calls, emitted


@pytest.mark.parametrize("language,text", [
    ("en", "Open folder"), ("ru", "Ещё раз"), ("en", "Done"), ("ru", "А" * 64),
])
@pytest.mark.parametrize("blank_first", [False, True])
def test_only_final_binary_pass_is_skipped(monkeypatch, language, text, blank_first):
    calls, results = run_worker(monkeypatch, ["" if blank_first else text, text, text, "unexpected"],
                                language=language)
    assert calls == [0, 1, 2]
    assert results == [text]


@pytest.mark.parametrize("language,text", [
    ("en", "OK"), ("en", "A" * 65), ("en", "Two\nlines"), ("en", "Open  file"),
    ("en", "File Иван"), ("ru", "Открыть README.txt"), ("ru", "Скидка 35%"),
    ("en", "File “Notes”"), ("ru", "Далее?"), ("en", "Don't close"),
    ("ru", "Settings"), ("en", "Закрыть"), ("ar", "Settings"), ("fr", "Continuer"),
])
def test_keep_all_passes_outside_short_single_script_labels(monkeypatch, language, text):
    calls, results = run_worker(monkeypatch, ["", text, text, text], language=language)
    assert calls == [0, 1, 2, 3]
    assert results == [text]


@pytest.mark.parametrize("previous", [
    ["Open", "Open", "Open file"], ["Open", "Open file", "Open file"],
    ["", "Open file", "open file"], ["", "", ""],
    [None, "Open", "Open"], [RuntimeError("WinRT failed"), "Open", "Open"],
    ["Open", None, "Open"], ["Open", "Open", None],
])
def test_disagreement_failed_or_empty_attempts_leave_binary_eligible(monkeypatch, previous):
    calls, results = run_worker(monkeypatch, [*previous, "Open file with editor"])
    assert calls == [0, 1, 2, 3]
    assert results == ["Open file with editor"]


@pytest.mark.parametrize("labels,join", [
    (LABELS, True), (("raw", "enhanced", "raw", "binary"), False),
    (("raw", "raw", "enhanced", "binary", "extra"), False),
])
def test_nonstandard_attempts_and_paragraph_joining_are_unchanged(monkeypatch, labels, join):
    calls, _ = run_worker(monkeypatch, ["Ready"] * len(labels), labels=labels, join=join)
    assert calls == list(range(len(labels)))


def test_cancel_after_enhanced_attempt_suppresses_result(monkeypatch):
    calls, results = run_worker(monkeypatch, ["Ready"] * 4, cancel_at=2)
    assert calls == [0, 1, 2]
    assert results == []


def test_auto_keeps_all_candidates(monkeypatch):
    attempts = [(label, i) for i, label in enumerate(LABELS)]
    worker = ocr.OCRWorker(0, "en", use_universal=True, attempts=attempts)
    received = []
    emitted = []

    def auto(items, **kwargs):
        received.extend(items)
        return "Automatic"

    monkeypatch.setattr(ocr, "_recognize_with_windows_auto", auto)
    worker.result_ready.connect(emitted.append)
    worker.run()
    assert received == attempts
    assert emitted == ["Automatic"]
