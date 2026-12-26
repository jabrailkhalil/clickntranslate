"""Exercise production scheduling with synthetic frames on the offscreen backend."""
import threading
import time
from unittest import mock

import pytest
from PyQt5 import QtCore, QtTest, sip

import background_tasks
import game_mode
import ocr
import translater
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays, start_ocr


def _feed(overlay, fullscreen, source='New scene'):
    if fullscreen:
        lines = [(10, 10, 120, 26, source)]
        overlay._live.observe(lines, time.monotonic() - 1)
        overlay._live.observe(lines, time.monotonic())
        overlay._start_block_translation(lines)
    else:
        overlay._start_translation = game_mode.GameTranslationOverlay._start_translation.__get__(overlay)
        overlay._consume_ocr_result(source)


@pytest.mark.parametrize('fullscreen', [False, True])
def test_saturated_real_executor_retries_identical_text_and_clears_busy_state(
        app, live_overlays, monkeypatch, fullscreen):
    overlay = live_overlays(fullscreen)
    queue = background_tasks.IdleExecutor(workers=1, pending=1, idle_seconds=.05)
    monkeypatch.setattr(background_tasks, 'TRANSLATION_EXECUTOR', queue)
    provider = mock.Mock(return_value='Fresh translation')
    monkeypatch.setattr(translater, 'translate_text', provider)
    activity = mock.Mock()
    monkeypatch.setattr(game_mode, 'notify_current_activity', activity)
    busy, release, drained = threading.Event(), threading.Event(), threading.Event()
    try:
        assert queue.submit(lambda: (busy.set(), release.wait(5)))
        assert busy.wait(2)
        assert queue.submit(drained.set)
        _feed(overlay, fullscreen)
        assert not overlay._translation_busy
        assert overlay._translation_cancel is None
        assert activity.call_args.args[0] != 'busy'
        provider.assert_not_called()
    finally:
        release.set()
        assert drained.wait(2)
    _feed(overlay, fullscreen)
    deadline = time.monotonic() + 3
    while overlay._translation_busy and time.monotonic() < deadline:
        QtTest.QTest.qWait(5)
    assert not overlay._translation_busy
    provider.assert_called_once()
    actual = overlay._blocks[0][-1] if fullscreen else overlay.translation_label.text()
    assert actual == 'Fresh translation'


@pytest.mark.parametrize('fullscreen', [False, True])
def test_finished_qthread_before_queued_delivery_is_not_retained_on_close(
        app, live_overlays, monkeypatch, fullscreen):
    class Instant(QtCore.QThread):
        result_ready = QtCore.pyqtSignal(object)
        def run(self):
            pass

    overlay = live_overlays(fullscreen)
    monkeypatch.setattr(ocr, 'create_position_ocr_worker' if fullscreen else 'RapidOCRWorker',
                        lambda *_args, **_kwargs: Instant())
    worker = start_ocr(overlay, fullscreen)
    assert worker.wait(2000)
    assert worker in overlay._workers  # finished delivery still queued on the GUI thread
    overlay.close()
    app.processEvents()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    try:
        assert worker not in game_mode._lingering_workers
    finally:
        game_mode._lingering_workers.discard(worker)


@pytest.mark.parametrize('fullscreen', [False, True])
def test_close_can_finish_a_worker_synchronously_without_retaining_its_image(
        app, live_overlays, fullscreen):
    overlay = live_overlays(fullscreen)
    worker = start_ocr(overlay, fullscreen)
    worker.cancel.side_effect = worker.requestInterruption.side_effect = worker.finished.emit
    overlay.close()
    try:
        assert worker not in game_mode._lingering_workers
    finally:
        game_mode._lingering_workers.discard(worker)


@pytest.mark.parametrize('fullscreen', [False, True])
def test_stop_before_dispatch_does_not_send_stale_text(
        app, live_overlays, monkeypatch, fullscreen):
    overlay = live_overlays(fullscreen)
    jobs = []
    monkeypatch.setattr(background_tasks.TRANSLATION_EXECUTOR, 'submit', lambda work: jobs.append(work) or True)
    provider = mock.Mock(return_value='old translation')
    monkeypatch.setattr(translater, 'translate_text', provider)
    _feed(overlay, fullscreen)
    overlay.close()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    assert sip.isdeleted(overlay)
    jobs.pop()()
    provider.assert_not_called()


@pytest.mark.parametrize('fullscreen', [False, True])
@pytest.mark.parametrize('fails', [False, True])
def test_inflight_provider_finishing_after_qt_window_deletion_never_signals_a_dead_object(
        app, live_overlays, monkeypatch, fullscreen, fails):
    overlay = live_overlays(fullscreen)
    entered, release = threading.Event(), threading.Event()
    jobs, failures = [], []
    monkeypatch.setattr(background_tasks.TRANSLATION_EXECUTOR, 'submit', lambda work: jobs.append(work) or True)

    def provider(*_args, **_kwargs):
        entered.set()
        release.wait(5)
        if fails:
            raise RuntimeError('fixture connection error')
        return 'stale result'

    def run():
        try:
            jobs.pop()()
        except Exception as exc:
            failures.append(exc)

    monkeypatch.setattr(translater, 'translate_text', provider)
    _feed(overlay, fullscreen)
    thread = threading.Thread(target=run)
    thread.start()
    try:
        assert entered.wait(2)
        overlay.close()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        assert sip.isdeleted(overlay)
    finally:
        release.set()
        thread.join(2)
    assert not thread.is_alive()
    assert failures == []
