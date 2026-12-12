"""Provider completion can overlap a newer OCR frame and its finished signal."""
from types import SimpleNamespace
from unittest import mock

import pytest

import background_tasks
import game_mode
import ocr
from api_providers import VisionLayout
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays, start_ocr


@pytest.fixture
def pipeline(live_overlays, monkeypatch):
    overlay = live_overlays(fullscreen=True)
    overlay.config.update(history=True, ocr_join_paragraphs=False)
    clock = [0.]
    jobs = []
    provider = mock.Mock()
    history = mock.Mock()
    monkeypatch.setattr(game_mode.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(background_tasks.TRANSLATION_EXECUTOR, "submit", lambda task: jobs.append(task) or True)
    monkeypatch.setattr(ocr, "_translate_screen_with_engine", provider)
    monkeypatch.setattr(ocr, "save_translation_history", history)

    def observe(now, *words, defer=False, direct=None, error=""):
        clock[0] = now
        worker = start_ocr(overlay, True)
        worker.error_message = error
        rows = VisionLayout((12, 12 + i * 70, 120, 25, word) for i, word in enumerate(words))
        rows.translations = direct
        worker.result_ready.emit(rows)
        if not defer:
            worker.finished.emit()
        return worker

    return SimpleNamespace(overlay=overlay, observe=observe, jobs=jobs, provider=provider, history=history)


@pytest.mark.parametrize("defer", [False, True])
@pytest.mark.parametrize("second_failure", [False, True])
def test_old_failure_cannot_drop_an_already_confirmed_new_label(pipeline, defer, second_failure):
    overlay, jobs = pipeline.overlay, pipeline.jobs
    expected = ["MENU", "CURRENT"]
    pipeline.provider.side_effect = [
        RuntimeError("interrupted"), RuntimeError("still offline") if second_failure else expected]
    pipeline.observe(0, "Menu", "Previous")
    pipeline.observe(.2, "Menu", "Previous")
    pipeline.observe(.5, "Menu", "Current")
    current = pipeline.observe(.7, "Menu", "Current", defer=defer)
    assert len(jobs) == 1
    jobs.pop()()
    if defer:
        assert overlay._deferred_translation and not jobs
        current.finished.emit()
    assert len(jobs) == 1 and overlay._translation_busy
    jobs.pop()()
    assert not jobs and not overlay._translation_busy
    assert [call.args[0] for call in pipeline.provider.call_args_list] == [
        ["Menu", "Previous"], ["Menu", "Current"]]
    if second_failure:
        assert overlay._status_is_error and not overlay._blocks
        pipeline.history.assert_not_called()
    else:
        assert [item[5] for item in overlay._blocks] == expected
        pipeline.history.assert_called_once_with("Menu\nCurrent", "MENU\nCURRENT", overlay.target_language)


def test_error_on_reordered_existing_labels_does_not_create_a_retry_loop(pipeline):
    pipeline.provider.side_effect = RuntimeError("offline")
    pipeline.observe(0, "Menu", "Previous")
    pipeline.observe(.2, "Menu", "Previous")
    pipeline.observe(.5, "Previous", "Menu")
    pipeline.jobs.pop()()
    assert not pipeline.jobs and not pipeline.overlay._translation_busy
    assert pipeline.overlay._status_is_error
    pipeline.provider.assert_called_once()


@pytest.mark.parametrize("final_screen", [("Menu",), ("Menu", "Loading")])
def test_vanished_pending_batch_is_not_submitted_after_a_failure(pipeline, final_screen):
    pipeline.provider.side_effect = RuntimeError("offline")
    pipeline.observe(0, "Menu", "Previous")
    pipeline.observe(.2, "Menu", "Previous")
    pipeline.observe(.5, "Menu", "Current")
    pipeline.observe(.7, "Menu", "Current")
    pipeline.observe(.8, *final_screen)
    pipeline.jobs.pop()()
    assert not pipeline.jobs and not pipeline.overlay._translation_busy
    pipeline.provider.assert_called_once()


@pytest.mark.parametrize("replacement", [False, True])
def test_executor_rejection_cannot_recurse_or_hide_the_failure(pipeline, monkeypatch, replacement):
    rejected = mock.Mock(return_value=False)
    if not replacement:
        monkeypatch.setattr(background_tasks.TRANSLATION_EXECUTOR, "submit", rejected)
    pipeline.observe(0, "Menu", "Previous")
    pipeline.observe(.2, "Menu", "Previous")
    if replacement:
        pipeline.provider.side_effect = RuntimeError("offline")
        pipeline.observe(.5, "Menu", "Current")
        pipeline.observe(.7, "Menu", "Current")
        monkeypatch.setattr(background_tasks.TRANSLATION_EXECUTOR, "submit", rejected)
        pipeline.jobs.pop()()
    assert not pipeline.jobs and not pipeline.overlay._translation_busy
    assert pipeline.overlay._status_is_error
    rejected.assert_called_once()


@pytest.mark.parametrize("provider_error", [False, True])
def test_a_complete_direct_result_supersedes_an_older_text_request(pipeline, provider_error):
    if provider_error:
        pipeline.provider.side_effect = RuntimeError("offline")
    else:
        pipeline.provider.return_value = ["OLD MENU", "PREVIOUS"]
    pipeline.observe(0, "Menu", "Previous")
    pipeline.observe(.2, "Menu", "Previous")
    worker = start_ocr(pipeline.overlay, True)
    pipeline.jobs.pop()()
    rows = VisionLayout([(12, 12, 120, 25, "Menu")])
    rows.translations = ["DIRECT"]
    worker.result_ready.emit(rows)
    worker.finished.emit()
    assert not pipeline.overlay._status_is_error
    assert [item[5] for item in pipeline.overlay._blocks] == ["DIRECT"]
    pipeline.history.assert_called_once_with("Menu", "DIRECT", pipeline.overlay.target_language)


def test_cancelled_translation_cannot_overwrite_the_current_ocr_error(pipeline):
    pipeline.observe(0, "Menu", "Previous")
    pipeline.observe(.2, "Menu", "Previous")
    pipeline.observe(.5, error="temporary")
    pipeline.jobs.pop()()
    assert pipeline.overlay._status_is_error
    assert not pipeline.jobs and not pipeline.overlay._translation_busy


@pytest.mark.parametrize("route", ["common_label", "partial_vision"])
def test_history_receives_one_complete_screen_while_known_words_remain_visible(pipeline, route):
    overlay, jobs = pipeline.overlay, pipeline.jobs
    latest = ("Menu", "Current")
    if route == "common_label":
        pipeline.provider.side_effect = [["MENU", "PREVIOUS"], ["CURRENT"]]
        pipeline.observe(0, "Menu", "Previous")
        pipeline.observe(.2, "Menu", "Previous")
        pipeline.observe(.5, *latest)
        pipeline.observe(.7, *latest)
        jobs.pop()()
    else:
        pipeline.provider.return_value = ["CURRENT"]
        pipeline.observe(0, *latest, direct=["MENU", ""])
        pipeline.observe(.2, *latest, direct=["MENU", ""])
    assert [item[5] for item in overlay._blocks] == ["MENU"]
    pipeline.history.assert_not_called()
    assert len(jobs) == 1
    jobs.pop()()
    assert [item[5] for item in overlay._blocks] == ["MENU", "CURRENT"]
    pipeline.history.assert_called_once_with("Menu\nCurrent", "MENU\nCURRENT", overlay.target_language)


@pytest.mark.parametrize("completion", ["queued", "deferred"])
def test_cancelled_translation_respects_the_two_blank_confirmation(pipeline, completion):
    overlay, jobs = pipeline.overlay, pipeline.jobs
    overlay._live.remember([("Menu", "MENU")])
    pipeline.provider.return_value = ["PREVIOUS"]
    pipeline.observe(0, "Menu", "Previous")
    pipeline.observe(.2, "Menu", "Previous")
    assert len(jobs) == 1 and [item[5] for item in overlay._blocks] == ["MENU"]
    if completion == "deferred":
        worker = start_ocr(overlay, True)
        jobs.pop()()
        assert overlay._deferred_translation
        worker.result_ready.emit([])
        worker.finished.emit()
    else:
        pipeline.observe(.5)
        jobs.pop()()
    assert not overlay._translation_busy
    assert [item[5] for item in overlay._blocks] == ["MENU"]
    pipeline.observe(.7)
    assert not overlay._blocks and not jobs
    pipeline.history.assert_not_called()
