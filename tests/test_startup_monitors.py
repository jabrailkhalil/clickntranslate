"""The OS primary display starts the session; moving the welcome card chooses the next one."""
import os
from unittest.mock import patch

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtTest import QTest

import main
from ui_scaling import centered_window_geometry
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
