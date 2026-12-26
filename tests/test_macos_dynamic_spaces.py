"""Cocoa Spaces and focus contracts, including repeat presentation after hiding."""
import os
import json
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui

import game_mode
import macos_desktop as desktop
import main


@pytest.fixture
def cocoa(monkeypatch):
    framework = SimpleNamespace(
        NSWindowCollectionBehaviorCanJoinAllSpaces=1,
        NSWindowCollectionBehaviorMoveToActiveSpace=2,
        NSWindowCollectionBehaviorFullScreenPrimary=1 << 7,
        NSWindowCollectionBehaviorFullScreenAuxiliary=1 << 8,
        NSWindowCollectionBehaviorFullScreenNone=1 << 9,
        NSWindowCollectionBehaviorPrimary=1 << 16,
        NSWindowCollectionBehaviorAuxiliary=1 << 17,
        NSWindowCollectionBehaviorCanJoinAllApplications=1 << 18,
        NSModalPanelWindowLevel=8,
        NSPanel=object(),
        NSWindowStyleMaskNonactivatingPanel=1 << 7,
        NSApplicationPresentationFullScreen=1 << 10,
        NSApplication=mock.Mock(),
    )
    application = framework.NSApplication.sharedApplication.return_value
    framework.NSWorkspace = mock.Mock()
    framework.NSWorkspace.sharedWorkspace.return_value.frontmostApplication.return_value = None
    application.isActive.return_value = False
    application.currentSystemPresentationOptions.return_value = framework.NSApplicationPresentationFullScreen
    monkeypatch.setitem(sys.modules, 'AppKit', framework)
    return framework


@pytest.mark.parametrize('stage_manager', [False, True])
def test_dynamic_panels_join_fullscreen_without_discarding_unrelated_flags(monkeypatch, cocoa, stage_manager):
    native = mock.Mock()
    native.isKindOfClass_.return_value = True
    native.styleMask.return_value = 0
    native.level.return_value = 40
    unrelated = 1 << 4
    native.collectionBehavior.return_value = (
        unrelated | cocoa.NSWindowCollectionBehaviorMoveToActiveSpace |
        cocoa.NSWindowCollectionBehaviorFullScreenPrimary | cocoa.NSWindowCollectionBehaviorFullScreenNone |
        (cocoa.NSWindowCollectionBehaviorPrimary if stage_manager else 0))
    if not stage_manager:
        monkeypatch.delattr(cocoa, 'NSWindowCollectionBehaviorCanJoinAllApplications')
    monkeypatch.setattr(desktop, '_native_window', lambda widget: native)
    widget = mock.Mock()
    widget.testAttribute.return_value = True
    assert desktop.prepare_dynamic_window(widget) is native
    widget.setAttribute.assert_called_once_with(QtCore.Qt.WA_MacAlwaysShowToolWindow, True)
    native.setFloatingPanel_.assert_called_once_with(True)
    native.setHidesOnDeactivate_.assert_called_once_with(False)
    native.setStyleMask_.assert_called_once_with(cocoa.NSWindowStyleMaskNonactivatingPanel)
    expected = unrelated | cocoa.NSWindowCollectionBehaviorCanJoinAllSpaces | cocoa.NSWindowCollectionBehaviorFullScreenAuxiliary
    if stage_manager:
        expected |= cocoa.NSWindowCollectionBehaviorCanJoinAllApplications
    native.setCollectionBehavior_.assert_called_once_with(expected)
    native.setLevel_.assert_not_called()


def test_repeated_output_presentation_preserves_focus_but_selector_accepts_input(monkeypatch):
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(QtGui.QGuiApplication, 'platformName', lambda: 'cocoa')
    monkeypatch.setattr(desktop, '_other_application_is_fullscreen', lambda: False)
    native = mock.Mock()
    actions = mock.Mock()
    actions.attach_mock(native, 'native')
    widget = actions.widget
    setup = mock.Mock(return_value=native)
    actions.attach_mock(setup, 'prepare')
    monkeypatch.setattr(desktop, 'prepare_dynamic_window', setup)
    for _ in range(2):
        game_mode._show_dynamic_window(widget)
        assert actions.mock_calls == [mock.call.prepare(widget), mock.call.widget.show(), mock.call.prepare(widget),
                                      mock.call.native.orderFrontRegardless()]
        actions.reset_mock()
    game_mode._show_dynamic_window(widget, activate=True)
    assert actions.mock_calls == [mock.call.prepare(widget), mock.call.widget.show(),
                                  mock.call.widget.raise_(), mock.call.widget.activateWindow()]


def test_shortcut_summons_visible_main_window_into_foreign_fullscreen_and_restores_policy(monkeypatch, cocoa):
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(main.QApplication, 'platformName', lambda: 'cocoa')
    native = mock.Mock()
    native.isVisible.return_value = True
    native.isOnActiveSpace.return_value = False
    native.collectionBehavior.return_value = cocoa.NSWindowCollectionBehaviorFullScreenPrimary
    native.level.return_value = 0
    monkeypatch.setattr(desktop, '_native_window', lambda widget: native)
    owner = mock.Mock(_window_hide_destination='tray')
    owner._mac_fullscreen_panel = None
    owner.isVisible.return_value = True
    owner.windowState.return_value = QtCore.Qt.WindowNoState
    main.DarkThemeApp.toggle_window_visibility(owner)
    owner.show_window_from_tray.assert_called_once_with(force_show=True)
    owner.minimize_to_tray.assert_not_called()
    owner._mac_summoned_window = desktop.prepare_summoned_window(owner)
    expected = (cocoa.NSWindowCollectionBehaviorMoveToActiveSpace | cocoa.NSWindowCollectionBehaviorFullScreenAuxiliary |
                cocoa.NSWindowCollectionBehaviorCanJoinAllApplications)
    native.setCollectionBehavior_.assert_called_once_with(expected)
    native.setLevel_.assert_not_called()
    main.DarkThemeApp._restore_mac_space_if_inactive(owner, QtCore.Qt.ApplicationActive)
    assert owner._mac_summoned_window is not None
    main.DarkThemeApp._restore_mac_space_if_inactive(owner, QtCore.Qt.ApplicationInactive)
    assert owner._mac_summoned_window is None
    assert native.setLevel_.call_args == mock.call(0)
    assert native.setCollectionBehavior_.call_args == mock.call(cocoa.NSWindowCollectionBehaviorFullScreenPrimary)
    native.isOnActiveSpace.return_value = True
    cocoa.NSApplication.sharedApplication.return_value.isActive.return_value = True
    main.DarkThemeApp.toggle_window_visibility(owner)
    owner.minimize_to_tray.assert_called_once()


def test_normal_desktop_restore_keeps_main_window_level(monkeypatch, cocoa):
    native = mock.Mock()
    native.isOnActiveSpace.return_value = True
    monkeypatch.setattr(desktop, '_native_window', lambda widget: native)
    cocoa.NSApplication.sharedApplication.return_value.currentSystemPresentationOptions.return_value = 0
    assert desktop.prepare_summoned_window(object()) is None
    native.setLevel_.assert_not_called()
    native.setCollectionBehavior_.assert_not_called()


def test_fullscreen_main_panel_preserves_widget_and_original_window_options(monkeypatch):
    from PyQt5.QtWidgets import QApplication, QLineEdit, QMainWindow
    if QApplication.instance() is None and not os.environ.get('QT_QPA_PLATFORM'):
        monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    application = QApplication.instance() or QApplication([])
    window = QMainWindow()
    editor = QLineEdit('A draft', window)
    window.setCentralWidget(editor)
    window._mac_fullscreen_panel = None
    original = window.windowFlags()
    panel = mock.Mock()
    monkeypatch.setattr(desktop, 'prepare_dynamic_window', lambda widget: panel)
    try:
        for _ in range(2):
            desktop.show_main_panel_over_fullscreen(window, QtCore.QPoint(20, 40))
            assert window.windowType() == QtCore.Qt.Tool
            assert window.testAttribute(QtCore.Qt.WA_ShowWithoutActivating)
            assert window.centralWidget() is editor
        assert panel.orderFrontRegardless.call_count == 2
        desktop.restore_main_window_flags(window)
        assert window.windowFlags() == original
        assert not window.testAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        assert not window.testAttribute(QtCore.Qt.WA_MacAlwaysShowToolWindow)
        assert window._mac_fullscreen_panel is None and editor.text() == 'A draft'
    finally:
        window.close()
        application.processEvents()


def test_borderless_front_application_with_no_presentation_flag(monkeypatch, cocoa):
    cocoa.NSApplication.sharedApplication.return_value.currentSystemPresentationOptions.return_value = 0
    front = mock.Mock()
    front.processIdentifier.return_value = 57
    cocoa.NSWorkspace.sharedWorkspace.return_value.frontmostApplication.return_value = front
    screen = mock.Mock()
    screen.deviceDescription.return_value = {'NSScreenNumber': 2}
    cocoa.NSScreen = mock.Mock()
    cocoa.NSScreen.screens.return_value = [screen]
    quartz = mock.Mock(kCGWindowListOptionOnScreenOnly=1, kCGWindowListExcludeDesktopElements=16)
    quartz.CGDisplayBounds.return_value = SimpleNamespace(
        origin=SimpleNamespace(x=-1920, y=12), size=SimpleNamespace(width=1920, height=1080))
    bounds = {'X': -1920, 'Y': 12, 'Width': 1920, 'Height': 1080}
    quartz.CGWindowListCopyWindowInfo.return_value = [
        {'kCGWindowOwnerPID': 42, 'kCGWindowLayer': 0, 'kCGWindowBounds': bounds.copy()},
        {'kCGWindowOwnerPID': 57, 'kCGWindowLayer': 0, 'kCGWindowBounds': bounds}]
    monkeypatch.setitem(sys.modules, 'Quartz', quartz)
    assert desktop._other_application_is_fullscreen()
    bounds['Height'] -= 48
    assert not desktop._other_application_is_fullscreen()


@pytest.mark.skipif(sys.platform != 'darwin' or os.environ.get('CNT_QA_MAC_FULLSCREEN') != '1',
                    reason='requires a dedicated macOS desktop for switching Spaces')
def test_native_output_and_shortcut_above_another_apps_fullscreen_space(tmp_path, monkeypatch):
    import AppKit
    import Quartz
    from PyQt5 import sip
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    import dynamic_workspace
    import ocr
    import translater
    from radial_menu import ActionWheel

    app = QApplication.instance()
    assert app.platformName() == 'cocoa'
    config = dict(main.DEFAULT_CONFIG, game_show_toolbar=True, game_pause_when_inactive=True,
                  ocr_engine='Apple Vision', translator_engine='Google')
    monkeypatch.setattr(main, 'LAYOUT_EDITOR_MODE', True)
    monkeypatch.setattr(main, 'get_cached_config', lambda: config.copy())
    monkeypatch.setattr(main.DarkThemeApp, 'save_config', lambda self: None)
    monkeypatch.setattr(main.DarkThemeApp, 'sync_autostart_state', lambda self, **kwargs: False)
    monkeypatch.setattr(main.DarkThemeApp, '_maybe_start_first_run_guide', lambda self: None)
    monkeypatch.setattr(ocr, 'get_cached_ocr_config', lambda: config.copy())
    monkeypatch.setattr(ocr, 'installed_ocr_language_codes', lambda **kwargs: ['en', 'ru'])
    monkeypatch.setattr(ocr, 'save_translation_history', lambda *args: None)
    monkeypatch.setattr(translater, 'get_cached_translator_config', lambda: config.copy())
    # Keep the source, native Vision worker, translation queue and provider parser
    # real. A fixed network response makes the test independent of Google.
    http = mock.Mock()
    http.get.return_value.status_code = 200
    http.get.return_value.json.return_value = [[['Ворота открыты.']]]
    monkeypatch.setattr(translater, '_get_http_session', lambda: http)
    monkeypatch.setattr(game_mode.GameTranslationOverlay, '_start_scanning', lambda self: None)
    owner = main.DarkThemeApp()
    owner.show()
    owner.activateWindow()
    normal_type = owner.windowType()
    window_id_file = tmp_path / 'fullscreen-window'
    # A separate process is essential: fullScreenAuxiliary alone can work in
    # an application's own full-screen Space and still fail in another app's.
    helper = """
import json
import sys
from pathlib import Path
import AppKit as A
from PyObjCTools import AppHelper
app = A.NSApplication.sharedApplication()
app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular)
style = A.NSWindowStyleMaskTitled | A.NSWindowStyleMaskResizable | A.NSWindowStyleMaskClosable
window = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
    A.NSMakeRect(100, 100, 640, 480), style, A.NSBackingStoreBuffered, False)
window.setCollectionBehavior_(A.NSWindowCollectionBehaviorFullScreenPrimary)
def report(phase):
    frame = window.frame()
    info = dict(phase=phase, number=int(window.windowNumber()), native_fullscreen=bool(window.styleMask() & A.NSWindowStyleMaskFullScreen),
                front=bool(app.isActive()), frame=[frame.origin.x, frame.origin.y, frame.size.width, frame.size.height],
                presentation=int(app.currentSystemPresentationOptions()))
    dest=Path(sys.argv[3])
    tmp=dest.with_suffix('.tmp')
    tmp.write_text(json.dumps(info))
    tmp.replace(dest)
center = A.NSNotificationCenter.defaultCenter()
def exit_when_requested():
    if not Path(sys.argv[4]).exists():
        AppHelper.callLater(0.1, exit_when_requested)
        return
    window.toggleFullScreen_(None)
def entered(_note):
    report('entered')
    AppHelper.callLater(0.1, exit_when_requested)
transition = center.addObserverForName_object_queue_usingBlock_(
    A.NSWindowWillEnterFullScreenNotification, window, None, lambda note: report('entering'))
observer = center.addObserverForName_object_queue_usingBlock_(
    A.NSWindowDidEnterFullScreenNotification, window, None, entered)
exit_observer = center.addObserverForName_object_queue_usingBlock_(
    A.NSWindowDidExitFullScreenNotification, window, None, lambda note: report('exited'))
def enter_when_requested():
    if not Path(sys.argv[2]).exists():
        AppHelper.callLater(0.1, enter_when_requested)
        return
    report('requested')
    window.toggleFullScreen_(None)
def open_window():
    app.activateIgnoringOtherApps_(True)
    window.makeKeyAndOrderFront_(None)
    Path(sys.argv[1]).write_text(str(window.windowNumber()))
    report('windowed')
    # Allow the initial window animation to finish. AppKit can otherwise
    # reject toggleFullScreen_ while the source window is still opening.
    AppHelper.callLater(0.5, enter_when_requested)
AppHelper.callAfter(open_window)
app.run()
"""
    overlay = controls = wheel = selector = None
    enter_fullscreen = tmp_path / 'enter-fullscreen'
    exit_fullscreen = tmp_path / 'exit-fullscreen'
    state_file = tmp_path / 'source-state.json'
    fullscreen = subprocess.Popen([sys.executable, '-c', helper, str(window_id_file),
                                  str(enter_fullscreen), str(state_file), str(exit_fullscreen)])
    try:
        def eventually(predicate, timeout=10):
            deadline = time.monotonic() + timeout
            while not predicate():
                assert fullscreen.poll() is None, 'the fullscreen test application exited'
                if time.monotonic() >= deadline:
                    state = state_file.read_text() if state_file.exists() else 'not started'
                    ours = {}
                    for label, widget in (('main', owner), ('output', overlay), ('controls', controls),
                                          ('wheel', wheel), ('selector', selector)):
                        if widget is not None:
                            # Diagnostics should keep the original timeout even after
                            # the selector has been disposed by Qt on Escape.
                            if sip.isdeleted(widget):
                                ours[label] = 'deleted'
                                continue
                            native = desktop._native_window(widget)
                            if native is None:
                                ours[label] = 'no native surface'
                                continue
                            ours[label] = dict(number=int(native.windowNumber()), level=int(native.level()),
                                               qt_visible=widget.isVisible(), qt_minimized=widget.isMinimized(),
                                               miniaturized=bool(native.isMiniaturized()),
                                               collection=int(native.collectionBehavior()), style=int(native.styleMask()),
                                               visible=bool(native.isVisible()), active_space=bool(native.isOnActiveSpace()),
                                               key=bool(native.isKeyWindow()), can_key=bool(native.canBecomeKeyWindow()),
                                               hides_in_background=bool(native.hidesOnDeactivate()))
                    stack = [(int(e['kCGWindowOwnerPID']), int(e['kCGWindowNumber']), int(e['kCGWindowLayer']))
                             for e in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0)
                             if e['kCGWindowOwnerPID'] in (fullscreen.pid, os.getpid())]
                    pytest.fail(f'WindowServer timed out; source {state}, our windows {ours}, visible front-to-back {stack}')
                QTest.qWait(50)

        def source_is_active():
            return AppKit.NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier() == fullscreen.pid

        eventually(lambda: window_id_file.is_file() and source_is_active())
        source_id = int(window_id_file.read_text())

        def source_is_drawn():
            # makeKeyAndOrderFront_ and the PID can be ready before WindowServer
            # exposes the source on the active Space. The app deliberately
            # rejects OCR for a target that is not yet on screen.
            stack = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0)
            return source_is_active() and any(
                int(entry['kCGWindowOwnerPID']) == fullscreen.pid
                and int(entry['kCGWindowNumber']) == source_id
                and entry.get('kCGWindowIsOnscreen') and float(entry.get('kCGWindowAlpha', 1)) > 0
                for entry in stack)

        eventually(source_is_drawn)

        def above_fullscreen(widget):
            windows = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0)
            numbers = [int(entry['kCGWindowNumber']) for entry in windows]
            native = desktop._native_window(widget)
            number = int(native.windowNumber())
            return (native.isOnActiveSpace() and number in numbers and source_id in numbers
                    and numbers.index(number) < numbers.index(source_id))

        rect = QtCore.QRect(app.primaryScreen().geometry().center(), QtCore.QSize(220, 90))
        overlay = dynamic_workspace.PairedTranslationOverlay(rect, 'en', 'ru', source_id,
                                                             output_region=rect.translated(0, 100))
        overlay._apply_translation(overlay._revision, 'Hello', 'Привет', '')
        assert overlay.card.isVisible() and overlay.translation_label.text() == 'Привет', {
            'target': source_id, 'active': source_is_active(), 'drawn': source_is_drawn(),
            'suspended': overlay._target_suspended, 'status': getattr(overlay, '_diagnostic_status', None)}
        controls = dynamic_workspace.OutputControls([overlay])
        eventually(lambda: above_fullscreen(overlay) and above_fullscreen(controls))
        assert source_is_active()
        enter_fullscreen.touch()
        # A virtual Intel display may animate a Space for over ten seconds.
        # Still require the real did-enter/did-exit notifications before
        # checking the visibility and stacking of the application's panels.
        eventually(lambda: json.loads(state_file.read_text())['phase'] == 'entered', timeout=30)
        source_id = json.loads(state_file.read_text())['number']
        assert desktop._other_application_is_fullscreen(), state_file.read_text()
        for _ in range(2):
            eventually(lambda: above_fullscreen(overlay) and above_fullscreen(controls))
            assert source_is_active()
            controls.set_toolbar_visible(False)
            controls.set_toolbar_visible(True)
        frame = QtGui.QImage(620, 110, QtGui.QImage.Format_RGB32)
        frame.fill(QtCore.Qt.white)
        painter = QtGui.QPainter(frame)
        font = QtGui.QFont('Helvetica')
        font.setPixelSize(43)
        painter.setFont(font)
        painter.drawText(frame.rect(), QtCore.Qt.AlignCenter, 'The garden gate is open.')
        painter.end()
        overlay._start_ocr(frame)
        eventually(lambda: overlay.translation_label.text() == 'Ворота открыты.', timeout=30)
        params = http.get.call_args.kwargs['params']
        assert (params['sl'], params['tl'], params['q']) == ('en', 'ru', 'The garden gate is open.')
        assert above_fullscreen(overlay) and source_is_active()
        assert overlay.grab().save(str(tmp_path / 'translated-region.png'))
        assert controls.grab().save(str(tmp_path / 'session-controls.png'))
        wheel = ActionWheel()
        try:
            assert wheel.present(rect.center(), config, 'en', True)
            eventually(lambda: above_fullscreen(wheel))
            assert source_is_active()
        finally:
            wheel.close()
        selector = dynamic_workspace.PairedRegionSelector(source_id)
        try:
            eventually(lambda: above_fullscreen(selector) and desktop._native_window(selector).isKeyWindow())
            assert source_is_active()
            assert selector.toolbar.grab().save(str(tmp_path / 'region-selector-tools.png'))
            QTest.keyClick(selector, QtCore.Qt.Key_Escape)
            eventually(lambda: not selector.isVisible() and source_is_active())
        finally:
            selector.close()
        owner.toggle_window_visibility()
        eventually(lambda: above_fullscreen(owner))
        assert source_is_active(), 'showing the translator interrupted the game'
        native_main = desktop._native_window(owner)
        assert native_main.isKindOfClass_(AppKit.NSPanel) and native_main.canBecomeKeyWindow()
        native_main.makeKeyWindow()
        eventually(lambda: native_main.isKeyWindow() and above_fullscreen(owner))
        owner.toggle_window_visibility()
        eventually(lambda: (not owner.isVisible() or owner.isMinimized()) and owner._mac_fullscreen_panel is None)
        assert owner.windowType() == normal_type
        exit_fullscreen.touch()
        eventually(lambda: json.loads(state_file.read_text())['phase'] == 'exited', timeout=30)
        source_id = json.loads(state_file.read_text())['number']
        eventually(lambda: not desktop._other_application_is_fullscreen())
        owner.toggle_window_visibility()
        eventually(lambda: owner.isVisible() and not owner.isMinimized()
                   and desktop._native_window(owner).isOnActiveSpace())
        assert owner._mac_fullscreen_panel is None and owner.windowType() == normal_type
        assert owner.grab().save(str(tmp_path / 'restored-after-fullscreen.png'))
    finally:
        if overlay is not None:
            overlay.close()
        owner.force_quit = True
        owner.close()
        fullscreen.terminate()
        try:
            fullscreen.wait(timeout=5)
        except subprocess.TimeoutExpired:
            fullscreen.kill()
            fullscreen.wait(timeout=5)
