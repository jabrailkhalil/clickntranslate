"""Synthetic frame timing and cooperative cancellation under queue pressure."""
import threading
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtTest

import background_tasks
import game_mode
import translater
from test_background_executor_failures import wait_idle
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays
from test_dynamic_worker_lifetime import _feed


@pytest.mark.parametrize('previous', [[0], [0, .05], [0, .14]])
def test_due_confirmation_still_translates_when_the_next_tick_crosses_a_deadline(
        live_overlays, monkeypatch, previous):
    overlay = live_overlays(fullscreen=True)
    clock = [0.0]
    monkeypatch.setattr(game_mode.time, 'monotonic', lambda: clock[0])
    jobs = []
    monkeypatch.setattr(background_tasks.TRANSLATION_EXECUTOR, 'submit', lambda task: jobs.append(task) or True)
    provider = mock.Mock(return_value='Fresh caption')
    monkeypatch.setattr(translater, 'translate_text', provider)
    frame = QtGui.QImage(overlay.size(), QtGui.QImage.Format_RGB32)
    frame.fill(QtGui.QColor('#404040'))

    def tick(now):
        clock[0] = now
        overlay._process_frame(frame)
        worker = overlay._active_ocr_worker
        if worker is not None:
            worker.result_ready.emit([(12, 12, 105, 22, 'Caption')])
            worker.finished.emit()
        return worker

    for now in previous:
        assert tick(now) is not None
        assert not jobs and not overlay._blocks
    # One observation becomes eligible at 1.2 s. Two observations become
    # eligible at 160 ms, even if they arrived closer together than that.
    clock[0] = 1.25 if len(previous) == 1 else .35
    assert overlay._live.pending(clock[0]) == ['Caption']
    tick(clock[0])
    assert len(jobs) == 1
    jobs.pop()()
    assert [item[5] for item in overlay._blocks] == ['Fresh caption']
    assert all(tick(clock[0] + .85) is None for _ in range(5))
    provider.assert_called_once()


@pytest.mark.parametrize('fullscreen', [False, True])
@pytest.mark.parametrize('stop', ['pause', 'focus', 'close'])
def test_before_dispatch_cancel_returns_capacity_immediately(
        app, live_overlays, monkeypatch, fullscreen, stop):
    executor = background_tasks.IdleExecutor(workers=1, pending=1, idle_seconds=.03)
    monkeypatch.setattr(background_tasks, 'TRANSLATION_EXECUTOR', executor)
    entered, release = threading.Event(), threading.Event()
    provider = mock.Mock(return_value='Fresh caption')
    monkeypatch.setattr(translater, 'translate_text', provider)
    assert executor.submit(lambda: (entered.set(), release.wait(5)))
    assert entered.wait(1)
    overlay = live_overlays(fullscreen)
    try:
        for i in range(6):
            _feed(overlay, fullscreen, source=f'Old scene {i}')
            assert overlay._translation_busy
            cancel = overlay._translation_cancel
            if stop == 'pause':
                overlay._toggle_pause()
                overlay._toggle_pause()
            elif stop == 'focus':
                overlay._target_is_active = lambda: False
                assert not game_mode._game_target_available(overlay)
                overlay._target_is_active = lambda: True
                assert game_mode._game_target_available(overlay)
            else:
                overlay.close()
                app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
                overlay = live_overlays(fullscreen)
            assert cancel.is_set()
            assert executor._outstanding == 1 and not executor._jobs
        _feed(overlay, fullscreen, source='Latest scene')
        assert overlay._translation_busy
        assert len(executor._jobs) == 1
    finally:
        release.set()
        wait_idle(executor)
    for _ in range(50):
        if not overlay._translation_busy:
            break
        QtTest.QTest.qWait(4)
    assert not overlay._translation_busy
    provider.assert_called_once()
    assert provider.call_args.args[0] == 'Latest scene'
    assert (overlay._blocks[0][5] if fullscreen else overlay.translation_label.text()) == 'Fresh caption'


def test_queued_cancel_is_identity_scoped_and_never_steals_a_running_task():
    executor = background_tasks.IdleExecutor(workers=1, pending=3, idle_seconds=.03)
    entered, release = threading.Event(), threading.Event()
    log = []

    def running():
        entered.set()
        release.wait(4)

    def task():
        log.append('repeated')

    assert executor.submit(running)
    assert entered.wait(1)
    try:
        assert executor.submit(task)
        assert executor.submit(lambda: log.append('other'))
        assert executor.submit(task)
        assert not executor.cancel_pending(running)
        assert executor.cancel_pending(task)
        assert not executor.cancel_pending(lambda: None)
        assert executor.submit(lambda: log.append('fresh'))
        assert not executor.submit(lambda: log.append('overflow'))
    finally:
        release.set()
        wait_idle(executor)
    assert log == ['other', 'repeated', 'fresh']
