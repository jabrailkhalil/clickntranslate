"""Selection activity recovers from slow or refused probes without OS input."""
import ctypes
from types import SimpleNamespace

import pytest
from PyQt5 import QtCore, QtWidgets

import mode_coordinator
import platform_support
import selection_quick_translate as quick


@pytest.fixture
def selection_probe(monkeypatch):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    assert app.platformName().split(':')[0] == 'offscreen'
    # Disable native pollers before the controller can construct or start one.
    start_monitor = quick.SelectionQuickTranslateController._start_monitor
    monkeypatch.setattr(quick.SelectionQuickTranslateController, '_start_monitor', lambda _self: None)
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', True)
    monkeypatch.setattr(platform_support, 'IS_MAC', False)
    monkeypatch.setattr(platform_support, 'IS_LINUX', False)
    monkeypatch.setattr(quick, 'is_foreign_foreground', lambda: True)
    monkeypatch.setattr(mode_coordinator, 'active_mode', lambda: None)
    monkeypatch.setattr(quick.QtGui.QCursor, 'pos', staticmethod(lambda: QtCore.QPoint()))
    state = SimpleNamespace(target=101, tasks=[], emitted=[], presented=[], start_monitor=start_monitor)
    monkeypatch.setattr(quick, 'foreground_token', lambda: state.target)
    monkeypatch.setattr(quick, 'read_selected_text', lambda **_kwargs: f'Selection {state.target}')
    pool = SimpleNamespace(start=state.tasks.append)
    monkeypatch.setattr(quick.QtCore.QThreadPool, 'globalInstance', staticmethod(lambda: pool))
    owner = QtCore.QObject()
    controller = quick.SelectionQuickTranslateController(owner)
    monkeypatch.setattr(controller._button, 'show_near',
                        lambda _anchor: state.presented.append(controller._pending_text))
    controller.translate_requested.connect(state.emitted.append)
    state.controller, state.pool = controller, pool
    try:
        yield state
    finally:
        controller.dispose()
        owner.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        app.processEvents()


@pytest.mark.parametrize('mode', ['automatic', 'button'])
@pytest.mark.parametrize('stage', ['construct', 'start'])
@pytest.mark.parametrize('error_type', [OSError, RuntimeError])
def test_refused_probe_is_contained_and_the_next_selection_can_retry(selection_probe, monkeypatch, mode, stage, error_type):
    state = selection_probe
    controller = state.controller
    controller.configure(True, mode)
    with monkeypatch.context() as fault:
        def refuse(*_args, **_kwargs):
            raise error_type('injected selection worker admission failure')
        if stage == 'construct':
            fault.setattr(quick, '_SelectionProbe', refuse)
        else:
            fault.setattr(state.pool, 'start', refuse)
        controller._complete_probe()
    assert controller._inflight is None
    assert not controller._probe_again and not controller._queued_click
    assert not state.emitted and not state.presented
    controller._complete_probe()
    assert controller._inflight is state.tasks[-1]
    state.tasks[-1].run()
    assert controller._inflight is None
    if mode == 'automatic':
        assert state.emitted == ['Selection 101']
    else:
        assert state.presented == ['Selection 101']
        assert controller._pending_text == 'Selection 101'
        assert controller._pending_target == 101


@pytest.mark.parametrize('mode', ['automatic', 'button'])
def test_window_gone_between_foreground_check_and_probe_cannot_start_a_read(selection_probe, mode):
    state = selection_probe
    controller = state.controller
    controller.configure(True, mode)
    state.target = 0
    controller._complete_probe()
    assert not state.tasks and controller._inflight is None
    state.target = 202
    controller._complete_probe()
    state.tasks[-1].run()
    assert (state.emitted if mode == 'automatic' else state.presented) == ['Selection 202']


def test_button_selection_can_reappear_after_a_failed_refresh(selection_probe, monkeypatch):
    state = selection_probe
    controller = state.controller
    controller.configure(True, 'button')
    controller._complete_probe()
    state.tasks[-1].run()
    assert state.presented == ['Selection 101']
    with monkeypatch.context() as fault:
        fault.setattr(state.pool, 'start', lambda _task: (_ for _ in ()).throw(OSError('no worker slot')))
        controller._complete_probe()
    assert not controller._pending_text
    controller._complete_probe()
    state.tasks[-1].run()
    assert state.presented == ['Selection 101', 'Selection 101']
    assert controller._pending_text == 'Selection 101'


def test_changed_target_discards_canceled_probe_and_delivers_only_the_current_selection(selection_probe):
    state = selection_probe
    controller = state.controller
    controller.configure(True, 'automatic')
    controller._complete_probe()
    first = state.tasks[-1]
    state.target = 202
    controller._schedule_probe()
    controller._complete_probe()
    first.run()
    assert state.emitted == []
    controller._debounce.stop()
    controller._complete_probe()
    current = state.tasks[-1]
    assert current is not first
    current.run()
    assert state.emitted == ['Selection 202']
    assert controller._inflight is None


def test_disposing_a_pending_probe_discards_its_result_and_queued_rerun(selection_probe):
    state = selection_probe
    controller = state.controller
    controller.configure(True, 'automatic')
    controller._complete_probe()
    first = state.tasks[-1]
    controller._complete_probe()
    controller.dispose()
    first.run()
    assert not state.emitted and not state.presented
    assert len(state.tasks) == 1
    assert controller._inflight is None


@pytest.mark.parametrize('mode', ['automatic', 'button'])
def test_consecutive_slow_reads_keep_coalescing_without_a_button_click(selection_probe, mode):
    state = selection_probe
    controller = state.controller
    controller.configure(True, mode)
    controller._complete_probe()
    for cycle in range(3):
        # A periodic timer fires twice before each read completes. There should
        # be just one pending refresh, with no synthetic click in that queue.
        current = state.tasks[-1]
        controller._complete_probe()
        controller._complete_probe()
        controller._probe_finished(dict(current.request, text='Selection 101'))
        assert len(state.tasks) == cycle + 2
    state.tasks[-1].run()
    assert controller._inflight is None
    assert state.emitted == (['Selection 101'] if mode == 'automatic' else [])
    assert state.presented == (['Selection 101'] if mode == 'button' else [])


def test_new_selection_supersedes_a_click_waiting_on_an_older_read(selection_probe):
    state = selection_probe
    controller = state.controller
    controller.configure(True, 'button')
    controller._complete_probe()
    state.tasks[-1].run()
    controller._complete_probe()
    slow = state.tasks[-1]
    controller._on_button_clicked()
    assert controller._queued_click
    state.target = 202
    controller._schedule_probe()
    controller._debounce.stop()
    controller._complete_probe()
    slow.run()
    assert state.tasks[-1] is not slow
    state.tasks[-1].run()
    assert state.emitted == []
    assert state.presented == ['Selection 101', 'Selection 202']


@pytest.mark.parametrize('release_before_qt', [True, False])
def test_windows_poller_does_not_cancel_translation_on_the_buttons_own_release(
        selection_probe, monkeypatch, release_before_qt):
    state = selection_probe
    controller = state.controller
    controller.configure(True, 'button')
    controller._complete_probe()
    state.tasks[-1].run()
    # The button is non-activating. Windows still reports the source app
    # in the foreground while a click spans one or more sampling ticks.
    mouse = SimpleNamespace(pressed=True)
    user32 = SimpleNamespace(GetAsyncKeyState=lambda _vk: 0x8000 if mouse.pressed else 0)
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(user32=user32), raising=False)
    monkeypatch.setattr(quick._WindowsMouseReleasePoller, 'start', lambda _self: None)
    state.start_monitor(controller)
    monitor, = controller._activity_monitors
    controller._button.setDown(True)
    monitor._poll()
    mouse.pressed = False
    if release_before_qt:
        monitor._poll()
    controller._button.click()
    monitor._poll()
    state.tasks[-1].run()
    assert state.emitted == ['Selection 101']
    assert not controller._debounce.isActive()
    # A subsequent external press and release should still trigger a read.
    mouse.pressed = True
    monitor._poll()
    mouse.pressed = False
    monitor._poll()
    assert controller._debounce.isActive()
