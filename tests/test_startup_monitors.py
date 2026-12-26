"""The OS primary display starts the session; moving the welcome card chooses the next one."""
import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtTest import QTest

import main
from ui_scaling import centered_window_geometry, maximum_ui_scale
from window_appearance import install_window_appearance


@pytest.fixture
def main_window(tmp_path):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    previous = getattr(app, '_dialog_appearance', None)
    saved = (app.property('ui_scale_percent'), app.property('ui_theme'))
    manager = install_window_appearance(app, 100, 'Темная')
    with (patch.object(main, 'get_cached_config', return_value=dict(main.DEFAULT_CONFIG)),
          patch.object(main.DarkThemeApp, 'save_config'),
          patch.object(main, 'get_data_file', side_effect=lambda name: str(tmp_path / name))):
        window = main.DarkThemeApp(background_services=False)
        yield app, window
        window.force_quit = True
        window.close()
        window.deleteLater()
        if previous is None:
            app.removeEventFilter(manager)
            del app._dialog_appearance
            manager.deleteLater()
            app.setProperty('ui_scale_percent', saved[0])
            app.setProperty('ui_theme', saved[1])
        else:
            manager.refresh(*saved)
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        app.processEvents()


def other_monitor(app):
    secondary = next((s for s in app.screens() if s != app.primaryScreen()), None)
    if secondary is None:
        if os.environ.get("CNT_QA_NEEDS_SECOND_DISPLAY") == "1":
            pytest.fail("The dedicated test desktop lost its second display")
        pytest.skip('A second connected monitor is required')
    return secondary


def frame_at_target(window, target, screen):
    expected = centered_window_geometry(window.frameGeometry(), target, screen.availableGeometry())
    assert window.screen() == screen
    assert (window.pos() - expected.topLeft()).manhattanLength() <= 2
    assert screen.availableGeometry().contains(window.frameGeometry())


@pytest.mark.parametrize("first_show", [False, True])
def test_hidden_window_refits_missed_work_area_changes_before_reappearing(main_window, first_show):
    app, window = main_window
    scale = window._ui_scale_controller
    # Keep both simulated work areas below the real menu bar. Cocoa will
    # move an NSWindow out from under it after showEvent has already run.
    origin = app.primaryScreen().availableGeometry().topLeft()
    large = QtCore.QRect(origin, QtCore.QSize(2560, 1400))
    small = QtCore.QRect(origin + QtCore.QPoint(24, 16), QtCore.QSize(968, 508))
    with patch.object(scale, "available_geometry", return_value=large) as work_area:
        window.set_ui_scale_percent(200)
        if not first_show:
            window.show()
            app.processEvents()
            window.hide()
        app.processEvents()
        assert scale.effective_percent == 200
        # A platform can keep the same QWindow and send no screenChanged
        # while it is in the tray. Check the first mapped size, not a timer.
        work_area.return_value = small
        window.show()
        assert scale.effective_percent == maximum_ui_scale(small, scale.content_size())
        assert small.contains(window.frameGeometry())
        assert scale.requested_percent == window.config["ui_scale_percent"] == 200
        window.hide()
        work_area.return_value = large
        window.show()
        assert scale.effective_percent == 200
        assert large.contains(window.frameGeometry())


def test_tray_restore_respects_native_menu_bar_and_work_area(main_window):
    app, window = main_window
    available = app.primaryScreen().availableGeometry()
    window.set_ui_scale_percent(200)
    window.show()
    app.processEvents()
    assert available.contains(window.frameGeometry())
    window.hide()
    # Position the hidden title where an operating system bar would cover it.
    window.move(available.topLeft() - QtCore.QPoint(0, 40))
    window.show()
    app.processEvents()
    assert window.screen() == app.primaryScreen()
    assert available.contains(window.frameGeometry())
    assert window._ui_scale_controller.requested_percent == 200


def test_reopen_recovers_an_offscreen_title_but_keeps_user_position(main_window):
    app, window = main_window
    scale = window._ui_scale_controller
    available = QtCore.QRect(20, 24, 1580, 910)
    with patch.object(scale, "available_geometry", return_value=available):
        window.set_ui_scale_percent(120)
        window.show()
        app.processEvents()
        window.move(1140, -180)
        window.hide()
        window.show()
        assert available.contains(window.frameGeometry())
        chosen = available.topLeft() + QtCore.QPoint(41, 52)
        window.move(chosen)
        window.hide()
        window.show()
        assert window.pos() == chosen


@pytest.fixture
def displays(main_window):
    primary = QtCore.QRect(-1200, 0, 1200, 950)
    secondary = QtCore.QRect(0, 0, 1800, 1080)
    left = SimpleNamespace(geometry=lambda: primary, availableGeometry=lambda: primary)
    right = SimpleNamespace(geometry=lambda: secondary, availableGeometry=lambda: secondary)
    screens = [left, right]

    def at(point):
        return next((s for s in screens if s.geometry().contains(point)), None)

    def shift():
        primary.setRight(1151)
        secondary.moveLeft(1152)

    with (patch.object(QtWidgets.QApplication, "primaryScreen", return_value=left),
          patch.object(QtWidgets.QApplication, "screens", return_value=screens),
          patch.object(QtWidgets.QApplication, "screenAt", side_effect=at)):
        yield SimpleNamespace(primary=left, secondary=right, at=at, shift=shift, screens=screens)


def test_scale_uses_the_moved_frame_when_the_native_screen_signal_is_late(main_window, displays):
    app, window = main_window
    scale = window._ui_scale_controller
    chosen = QtCore.QRect(40, 90, 600, 400)
    welcome = SimpleNamespace(frameGeometry=lambda: chosen, screen=lambda: displays.secondary)
    scale.continue_from_welcome(welcome)
    window.show()
    window.move(80, 145)
    app.processEvents()
    assert displays.at(window.frameGeometry().center()) is displays.secondary
    # XCB may still report the QScreen on which the handle was first created.
    with patch.object(window, "screen", return_value=displays.primary):
        scale.refresh()
        assert scale.available_geometry() == displays.secondary.availableGeometry()
        assert window.pos() == QtCore.QPoint(80, 145)
        window.hide()
        assert scale._hidden_screen is displays.secondary


def test_welcome_keeps_display_identity_if_dpi_changes_before_first_show(main_window, displays):
    _, window = main_window
    scale = window._ui_scale_controller
    chosen = QtCore.QRect(40, 90, 600, 400)
    welcome = SimpleNamespace(frameGeometry=lambda: chosen, screen=lambda: displays.secondary)
    scale.continue_from_welcome(welcome)
    assert scale.available_geometry() == displays.secondary.availableGeometry()
    displays.shift()
    assert displays.at(chosen.center()) is displays.primary
    assert scale.available_geometry() == displays.secondary.availableGeometry()
    displays.screens.remove(displays.secondary)
    assert scale.available_geometry() == displays.primary.availableGeometry()


@pytest.mark.parametrize("event", ["reopen", "geometry", "disconnect", "intentional_move"])
def test_tray_restore_respects_live_display_identity(main_window, displays, event):
    app, window = main_window
    scale = window._ui_scale_controller
    chosen = QtCore.QRect(40, 90, 600, 400)
    welcome = SimpleNamespace(frameGeometry=lambda: chosen, screen=lambda: displays.secondary)
    with patch.object(window, "screen", side_effect=lambda: displays.at(window.frameGeometry().center())):
        scale.continue_from_welcome(welcome)
        window.show()
        window.move(76, 80)
        app.processEvents()
        assert window.screen() is displays.secondary
        window.hide()
        displays.shift()
        assert window.screen() is displays.primary
        if event == "geometry":
            scale._screen_geometry_changed(displays.secondary.availableGeometry())
        elif event == "disconnect":
            displays.screens.remove(displays.secondary)
        elif event == "intentional_move":
            window.move(112, 149)
        expected = displays.primary if event in {"disconnect", "intentional_move"} else displays.secondary
        assert scale.available_geometry() == expected.availableGeometry()
        window.show()
        assert expected.availableGeometry().contains(window.frameGeometry())
        if event in {"reopen", "geometry"}:
            assert window.pos() == expected.availableGeometry().topLeft() + QtCore.QPoint(76, 80)
        if event == "intentional_move":
            assert window.pos() == QtCore.QPoint(112, 149)


def test_lost_display_recovers_only_the_stranded_visible_dialog(main_window, tmp_path):
    app, window = main_window
    if app.platformName().startswith("wayland"):
        pytest.skip("Wayland controls top-level dialog positions")
    manager = app._dialog_appearance
    bounds = app.primaryScreen().availableGeometry()
    dialog = main.WelcomeDialog(window)
    dialog.show()
    QTest.qWait(40)
    try:
        # Keep a manual choice on a display that is still connected.
        dialog.move(bounds.topLeft() + QtCore.QPoint(25, 30))
        previous = dialog.pos()
        manager._display_removed()
        QTest.qWait(50)
        assert dialog.pos() == previous
        # The second removal leaves the dialog fully outside every screen.
        right_edge = max(screen.geometry().right() for screen in app.screens())
        dialog.move(right_edge + 30, bounds.top() + 40)
        manager._display_removed()
        QTest.qWait(60)
        assert dialog.isVisible() and bounds.contains(dialog.frameGeometry())
        assert dialog.grab().save(str(tmp_path / 'recovered-welcome.png'))
        dialog.hide()
        manager._display_removed()
        QTest.qWait(30)
        assert not dialog.isVisible()
    finally:
        dialog.close()
        dialog.deleteLater()


def test_main_follows_the_moved_welcome_on_one_monitor(main_window):
    app, window = main_window
    primary = app.primaryScreen()
    welcome = main.WelcomeDialog(window)
    welcome.open()
    QTest.qWait(40)
    assert welcome.windowFlags() & QtCore.Qt.FramelessWindowHint
    frame_at_target(welcome, primary.availableGeometry(), primary)
    welcome.move(primary.availableGeometry().topLeft() + QtCore.QPoint(12, 18))
    QTest.qWait(30)
    target = welcome.frameGeometry()
    welcome.close()
    window.show()
    QTest.qWait(40)
    frame_at_target(window, target, primary)
    welcome.deleteLater()


@pytest.mark.parametrize("event", ["late_signal", "burst"])
def test_replacing_a_native_handle_only_tracks_its_latest_screen(main_window, event):
    class Display(QtCore.QObject):
        availableGeometryChanged = QtCore.pyqtSignal(QtCore.QRect)

    class Handle(QtCore.QObject):
        screenChanged = QtCore.pyqtSignal(object)

        def screen(self):
            return self.display

    app, window = main_window
    scale = window._ui_scale_controller
    window.show()
    QTest.qWait(30)
    old, current = Handle(), Handle()
    old.display, current.display = Display(), Display()
    with patch.object(window, "windowHandle", side_effect=[old, current]):
        scale._bind_window_screen()
        scale._bind_window_screen()
    app.processEvents()
    changes = []
    scale.changed.connect(lambda *_: changes.append(scale._screen))
    if event == "late_signal":
        old.screenChanged.emit(old.display)
        old.display.availableGeometryChanged.emit(QtCore.QRect(0, 0, 800, 600))
        app.processEvents()
        assert not changes
        current.display.availableGeometryChanged.emit(QtCore.QRect(0, 0, 1024, 720))
    else:
        for _ in range(6):
            current.screenChanged.emit(old.display)
            current.screenChanged.emit(current.display)
    app.processEvents()
    assert changes == [current.display]


def test_modal_first_run_hands_off_its_frame(main_window):
    app, window = main_window
    primary = app.primaryScreen()
    welcome = main.WelcomeDialog(window)
    frames = []

    def move_and_accept():
        frames.append(welcome.frameGeometry())
        welcome.move(primary.availableGeometry().topLeft() + QtCore.QPoint(40, 65))
        frames.append(welcome.frameGeometry())
        welcome.skip_btn.click()

    QtCore.QTimer.singleShot(40, move_and_accept)
    assert welcome.exec_() == QtWidgets.QDialog.Accepted
    bounds = primary.availableGeometry()
    assert frames[0] == centered_window_geometry(frames[0], bounds, bounds)
    window.show()
    QTest.qWait(40)
    frame_at_target(window, frames[1], primary)
    welcome.deleteLater()


@pytest.mark.parametrize('action', ['close', 'skip', 'guide'])
def test_drag_welcome_to_second_screen_before_main_first_show(main_window, action):
    app, window = main_window
    primary = app.primaryScreen()
    secondary = other_monitor(app)
    with patch.object(QtGui.QCursor, 'pos', return_value=secondary.geometry().center()):
        welcome = main.WelcomeDialog(window)
        welcome.open()
        QTest.qWait(40)
        frame_at_target(welcome, primary.availableGeometry(), primary)
        welcome.move(secondary.availableGeometry().topLeft() + QtCore.QPoint(35, 55))
        QTest.qWait(40)
        target = welcome.frameGeometry()
        if action == 'close':
            welcome.close()
        else:
            (welcome.skip_btn if action == 'skip' else welcome.guide_btn).click()
        window._ui_scale_controller.refresh()
        window.show()
        QTest.qWait(60)
        frame_at_target(window, target, secondary)
        welcome.deleteLater()


@pytest.mark.parametrize("location", ["home", "inline", "settings"])
@pytest.mark.parametrize("language", ["en", "ar"])
def test_open_search_follows_window_to_second_screen(main_window, tmp_path, location, language):
    from test_hotkey_language_picker import _open_language_search
    from ui_scaling import widget_global_rect

    app, window = main_window
    secondary = other_monitor(app)
    primary = app.primaryScreen()
    window.set_interface_language(language)
    window.set_ui_scale_percent(100)
    window.show()
    QTest.qWait(60)
    combo = _open_language_search(window, location)
    try:
        popup = combo.view().window()
        for step, screen in enumerate((secondary, primary)):
            window.move(screen.availableGeometry().center() - window.rect().center())
            QTest.qWait(120)
            assert window.screen() == screen
            assert popup.isVisible() and combo._language_search.text() == 'ja'
            anchor = widget_global_rect(combo)
            geometry = widget_global_rect(popup)
            assert screen.availableGeometry().contains(geometry)
            assert geometry.left() <= anchor.center().x() <= geometry.right()
            assert popup.grab().save(str(tmp_path / f"{location}-{language}-{step}.png"))
    finally:
        combo.hidePopup()
        dialog = getattr(window, '_hotkey_language_dialog', None)
        if dialog is not None:
            dialog.close()


def test_no_welcome_uses_primary_and_manual_move_survives_reopen(main_window):
    app, window = main_window
    primary = app.primaryScreen()
    secondary = other_monitor(app)
    with patch.object(QtGui.QCursor, 'pos', return_value=secondary.geometry().center()):
        window.show()
        QTest.qWait(40)
        frame_at_target(window, primary.availableGeometry(), primary)
        where = secondary.availableGeometry().topLeft() + QtCore.QPoint(130, 90)
        window.move(where)
        QTest.qWait(30)
        window.hide()
        window.show()
        QTest.qWait(50)
        assert window.pos() == where
        assert window.screen() == secondary


def test_startup_news_follows_visible_main_and_moves_it_only_if_monitor_changes(main_window):
    app, window = main_window
    primary = app.primaryScreen()
    secondary = other_monitor(app)
    window.show()
    window.move(primary.availableGeometry().topLeft() + QtCore.QPoint(75, 90))
    QTest.qWait(30)
    original = window.pos()
    for move_to in (None, secondary):
        window.config.pop('last_seen_startup_news_id', None)
        window._maybe_show_startup_news()
        welcome = window._startup_news_dialog
        QTest.qWait(40)
        frame_at_target(welcome, window.frameGeometry(), primary)
        if move_to:
            welcome.move(move_to.availableGeometry().center() - welcome.rect().center())
            QTest.qWait(30)
        target = welcome.frameGeometry()
        welcome.reject()
        QTest.qWait(50)
        if move_to:
            frame_at_target(window, target, move_to)
        else:
            assert window.pos() == original
