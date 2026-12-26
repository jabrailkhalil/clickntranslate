"""Use real offscreen Qt controls with synthetic monitor geometry."""
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

import background_tasks
import dynamic_workspace as workspace
import game_mode
import ocr
from dynamic_templates import TemplateStore
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays, start_ocr


@pytest.fixture
def displays(app, live_overlays, tmp_path, monkeypatch):
    def monitor(x, width, scale):
        bounds = QtCore.QRect(x, 0, width, 640)
        return SimpleNamespace(geometry=lambda: QtCore.QRect(bounds),
                               availableGeometry=lambda: QtCore.QRect(bounds),
                               devicePixelRatio=lambda: scale)

    left = monitor(-1400, 1000, 1.5)
    right = monitor(1000, 960, 1.25)
    primary = app.primaryScreen()

    def screen_at(point):
        return next((screen for screen in (left, right, primary)
                     if screen.geometry().contains(point)), None)

    monkeypatch.setattr(QtWidgets.QApplication, 'screenAt', screen_at)
    monkeypatch.setattr('ui_scaling.desktop_control_scale', lambda *_: 1.)
    monkeypatch.setattr(workspace, 'TemplateStore', lambda: TemplateStore(tmp_path / 'templates.json'))
    monkeypatch.setattr(game_mode, '_game_overlay_refs', [])
    monkeypatch.setattr(game_mode, '_schedule_game_focus_handoff', lambda *_: None)
    grab = mock.Mock(return_value=QtGui.QPixmap(120, 40))
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', grab)
    items = []

    def create(source=-1300, target=50):
        item = workspace.PairedTranslationOverlay(QtCore.QRect(source, 20, 120, 40), 'en', 'ru',
                                                  output_region=QtCore.QRect(target, 80, 120, 40))
        item._timer.stop()
        item._target_is_active = lambda: True
        game_mode._game_overlay_refs.append(item)
        items.append(item)
        return item

    yield SimpleNamespace(left=left, right=right, primary=primary, create=create, grab=grab)
    for item in items:
        if not item._closed:
            item.close()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def test_removing_the_output_monitor_stops_only_its_pair_and_retires_ocr(app, displays):
    removed = displays.create()
    remaining = displays.create(target=-900)
    controls = workspace.OutputControls([removed, remaining])
    controls.set_error('Only on the removed display', removed)
    worker = start_ocr(removed, False)
    try:
        app.screenRemoved.emit(displays.primary)
        assert removed._closed and not remaining._closed
        assert worker.cancel.called or worker.requestInterruption.called
        assert controls.overlays == [remaining] and controls.overlay is remaining
        assert controls.error_label.isHidden() and not controls._closing
        assert controls.output_combo.isHidden()
    finally:
        worker.finished.emit()


@pytest.mark.parametrize("how", ["drag", "native", "hidden"])
def test_moving_a_result_rebinds_its_display_without_losing_its_source(displays, how):
    item = displays.create()
    destination = QtCore.QRect(1100, 74, 120, 40)
    if how == "native":
        item.move(destination.topLeft())
    else:
        if how == "hidden":
            item.hide()
        item.set_output_geometry(destination)
    item._screen_removed(displays.primary)
    assert not item._closed
    item._screen_removed(displays.right)
    assert item._closed


def test_mixed_dpi_gap_keeps_the_result_on_its_current_screen(displays):
    item = displays.create(source=10, target=-800)
    item.set_output_geometry(QtCore.QRect(-270, 80, 120, 40))
    assert displays.left.geometry().contains(item.output_rect)
    assert item.output_rect.right() == displays.left.geometry().right()
    item.set_output_geometry(QtCore.QRect(45, 80, 120, 40))
    assert displays.primary.geometry().contains(item.output_rect)
    item._screen_removed(displays.left)
    assert not item._closed


def test_keyboard_resize_cannot_move_a_missing_result_to_primary(displays):
    item = displays.create(source=10, target=-800)
    controls = workspace.OutputControls([item])
    item.change_style(locked=False)
    item.move(-260, 80)
    before = QtCore.QRect(item.output_rect)
    event = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Right, QtCore.Qt.NoModifier)
    assert controls.eventFilter(controls.resize_button, event)
    assert item.output_rect == before


def test_moving_a_bound_window_rebinds_both_regions(displays, monkeypatch):
    item = displays.create(source=30, target=30)
    item.set_output_geometry(item.region)
    item.target_window = 1
    item._bound_window_rect = QtCore.QRect(0, 0, 640, 480)
    item._bound_offset = item.region.topLeft()
    monkeypatch.setattr(game_mode, '_window_rect', lambda _: QtCore.QRect(1130, 0, 640, 480))
    item._update_bound_region()
    assert item.output_rect == item.region and displays.right.geometry().contains(item.output_rect)
    item._screen_removed(displays.primary)
    assert not item._closed
    item._screen_removed(displays.right)
    assert item._closed


def test_output_removal_with_a_queued_translation_releases_its_slot(displays, monkeypatch):
    item = displays.create()
    provider = mock.Mock()
    pool = mock.Mock()
    monkeypatch.setattr(background_tasks, 'TRANSLATION_EXECUTOR', pool)
    monkeypatch.setattr('translater.translate_text', provider)
    item._consume_ocr_result('Pending')
    job = pool.submit.call_args.args[0]
    cancelled = item._translation_cancel
    item._screen_removed(displays.primary)
    assert item._closed and cancelled.is_set()
    pool.cancel_pending.assert_called_once_with(job)
    job()
    provider.assert_not_called()


def test_output_removal_during_a_compositor_read_discards_the_whole_pair(displays, monkeypatch):
    item = displays.create()
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', True)
    item._start_ocr = mock.Mock()
    image = QtGui.QImage(120, 40, QtGui.QImage.Format_RGB32)
    image.fill(QtCore.Qt.black)

    def remove(*_):
        item._screen_removed(displays.primary)
        return QtGui.QPixmap.fromImage(image)

    displays.grab.side_effect = remove
    item._process_frame(image)
    assert item._closed and not item._capture_busy and item._output_frame.isNull()
    item._start_ocr.assert_not_called()
    displays.grab.assert_called_once()
