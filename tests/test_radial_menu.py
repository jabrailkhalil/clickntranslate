import ctypes
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets, sip
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QSignalSpy, QTest

from radial_gesture import RadialGesture
from radial_menu import ActionWheel, DEFAULT_ACTIONS, RadialMenuController, available_actions, preferences
from radial_text import _COPY, _KEYS, _WAYLAND_SHORTCUT_HINT, radial_text, wayland_shortcut_hint
from test_desktop_ux import app, window
from test_ui_operations import wait_until


def test_normal_clicks_drags_and_reverse_chord_are_not_claimed():
    events = []
    gesture = RadialGesture(lambda *event: events.append(event))
    for kind in ('ldown', 'rdown', 'rup', 'lup', 'rdown', 'rup'):
        assert not gesture.feed(kind, 25, 30)
    assert not gesture.feed('rdown', 20, 20)
    assert not gesture.feed('move', 26, 20)
    assert not gesture.feed('ldown', 26, 20)
    assert not gesture.feed('lup', 26, 20)
    assert not gesture.feed('rup', 26, 20)
    assert not events


@pytest.mark.parametrize('first,last', [('lup', 'rup'), ('rup', 'lup')])
def test_chord_releases_only_once_and_cancel_drains_buttons(first, last):
    seen = []
    gesture = RadialGesture(lambda op, x, y: seen.append(op))
    gesture.feed('rdown')
    assert gesture.feed('ldown')
    gesture.feed('move', 10, 4)
    assert gesture.feed(first)
    assert gesture.feed(last)
    assert seen == ['open', 'move', 'release']
    assert gesture.feed('ldown')
    assert gesture.feed('lup')
    assert seen[-1] == 'click'
    assert gesture.feed('escape') and seen[-1] == 'cancel'
    assert not gesture.feed('escape')
    gesture.feed('rdown')
    gesture.feed('ldown')
    gesture.close()
    assert gesture.feed('rup') and gesture.feed('lup')
    assert seen[-1] == 'open'


class Owner(QtWidgets.QWidget):
    def __init__(self, language='en', dark=True):
        super().__init__()
        self.current_interface_language = language
        self.current_theme = 'Темная' if dark else 'Светлая'
        self.config = {'interface_language': language}
        self.calls = []
        self.controller = RadialMenuController(self)

    def _ensure_radial_menu(self):
        return self.controller

    def save_config(self, **kwargs):
        self.calls.append('save')

    def _sync_radial_menu(self):
        self.calls.append('sync')

    def launch_translate_selection(self, **kw):
        self.calls.append(('selection', kw))

    def launch_translate(self):
        self.calls.append('area')


def _image(widget, name):
    image = widget.grab().toImage()
    folder = os.environ.get('CNT_RADIAL_QA_IMAGES')
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        assert image.save(str(Path(folder) / (name + '.png')))
    return image


@pytest.mark.parametrize('language,dark,scale', [('en', True, 100), ('ar', False, 160),
                                                  ('de', False, 105), ('ru', True, 200)])
def test_native_wheel_sectors_edges_and_rendering(language, dark, scale):
    app = QtWidgets.QApplication.instance()
    bounds = app.primaryScreen().availableGeometry()
    wheel = ActionWheel()
    config = {'ui_scale_percent': scale, 'radial_menu_actions': list(available_actions())}
    try:
        for point in (bounds.topLeft(), bounds.topRight(), bounds.bottomLeft(), bounds.bottomRight(), bounds.center()):
            assert wheel.present(point, config, language, dark)
            app.processEvents()
            assert bounds.contains(wheel.frameGeometry())
            centre = wheel.mapToGlobal(QtCore.QPoint(wheel.width()//2, wheel.height()//2))
            assert wheel.index_at(centre) == -1
            assert wheel.index_at(centre - QtCore.QPoint(0, round(wheel.width()*.35))) == 0
        wheel.highlight(1)
        image = _image(wheel, 'wheel-' + language)
        assert image.pixelColor(0, 0).alpha() == 0
        assert image.pixelColor(image.width()//2, image.height()//2).alpha() == 255
        assert wheel.windowFlags() & Qt.WindowDoesNotAcceptFocus
    finally:
        wheel.close()
        wheel.deleteLater()


def test_saved_settings_language_coverage_and_no_action_is_not_saved():
    from assistant_text import assistant_action_text
    from dialog_text import LANGUAGES
    from radial_settings import RadialSettingsDialog
    assert set(_COPY) == set(_WAYLAND_SHORTCUT_HINT) == set(LANGUAGES)
    for lang in LANGUAGES:
        assert all(radial_text(lang, key).strip() for key in _KEYS)
        assert 'Wayland' in wayland_shortcut_hint(lang)
        assert all(assistant_action_text(lang, action)[0] != action for action in available_actions())
    assert preferences({'radial_menu_actions': ['unknown'], 'radial_menu_seconds': 'bad'}) == (DEFAULT_ACTIONS, 5)
    owner = Owner('ar', False)
    form = RadialSettingsDialog(owner)
    try:
        form.show()
        QtWidgets.QApplication.processEvents()
        assert form.layoutDirection() == Qt.RightToLeft
        assert not form.enabled.isChecked()
        for box in form.checks.values():
            box.setChecked(False)
        assert not form.save.isEnabled()
        form.accept()
        assert not owner.calls
        form.checks['area'].setChecked(True)
        form.enabled.setChecked(True)
        form.time.setValue(8)
        _image(form, 'settings-ar')
        form.accept()
        assert owner.config['radial_menu_actions'] == ['area']
        assert owner.config['radial_menu_seconds'] == 8
        assert owner.config['radial_menu_enabled'] is True
        assert owner.calls == ['save', 'sync']
    finally:
        form.close()
        form.deleteLater()
        owner.controller.dispose()
        owner.deleteLater()


@pytest.mark.parametrize('error', [False, UnicodeError('encoding'), PermissionError('read-only')])
def test_refused_radial_update_does_not_activate_and_can_be_retried(app, monkeypatch, error):
    from radial_settings import RadialSettingsDialog
    from styled_dialogs import StyledMessageBox
    owner = Owner()
    owner.config.update(radial_menu_enabled=False, radial_menu_seconds=9)
    original = owner.config.copy()
    form = RadialSettingsDialog(owner)
    warnings = []
    monkeypatch.setattr(StyledMessageBox, 'warning', lambda *args: warnings.append(args))

    def fail(**options):
        assert options == {'capture_languages': False}
        if error is False:
            return False
        raise error

    try:
        form.show()
        form.enabled.setChecked(True)
        form.time.setValue(11)
        saved = owner.save_config
        owner.save_config = fail
        form.accept()
        assert owner.config == original and owner.calls == []
        assert form.isVisible() and len(warnings) == 1
        owner.save_config = saved
        form.accept()
        assert owner.config['radial_menu_enabled'] and owner.config['radial_menu_seconds'] == 11
        assert owner.calls == ['save', 'sync']
    finally:
        form.close()
        form.deleteLater()
        owner.controller.dispose()
        owner.deleteLater()


@pytest.mark.parametrize('stored,edit,expected', [
    (['area', 'replace'], False, ['area', 'replace']),
    (['area', 'replace'], True, ['dynamic', 'replace']),
    (['replace'], False, ['replace']),
    (['replace'], True, ['dynamic', 'replace']),
])
def test_linux_wheel_preserves_unavailable_replace_for_portable_profile(
        app, monkeypatch, stored, edit, expected):
    import radial_menu
    from radial_settings import RadialSettingsDialog
    owner = Owner()
    owner.controller.reason = 'app-only'
    owner.config['radial_menu_actions'] = stored
    monkeypatch.setattr(radial_menu, 'sys', SimpleNamespace(platform='linux'))
    form = RadialSettingsDialog(owner)
    try:
        assert 'replace' not in form.checks
        form.time.setValue(6)
        if edit:
            for key, check in form.checks.items():
                check.setChecked(key == 'dynamic')
        form.accept()
        assert 'replace' not in preferences(owner.config)[0]
        assert owner.config['radial_menu_actions'] == expected
        assert owner.config['radial_menu_seconds'] == 6
        monkeypatch.setattr(radial_menu, 'sys', SimpleNamespace(platform='win32'))
        assert list(preferences(owner.config)[0]) == expected
    finally:
        form.close()
        form.deleteLater()
        owner.controller.dispose()
        owner.deleteLater()


@pytest.mark.parametrize('language', ['ru', 'de', 'ar'])
def test_radial_setup_expands_at_the_screen_edge_when_permission_help_appears(app, monkeypatch, language):
    from radial_settings import RadialSettingsDialog
    import platform_support

    owner = Owner(language, dark=language != 'ar')
    owner.controller.reason = 'app-only'
    command = '"/home/user/تطبيقات/Programs & Tools/ClicknTranslate-linux-x86_64.AppImage" --radial-menu'
    monkeypatch.setattr(platform_support, 'shortcut_command', lambda *_: command)
    form = RadialSettingsDialog(owner)
    try:
        form.show()
        QTest.qWait(20)
        available = form.screen().availableGeometry()
        initial = form.height()
        assert form.command.isVisible() == platform_support.IS_LINUX
        form.move(available.left(), available.bottom() - initial + 1)
        form.enabled.click()
        for reason in ('app-only', 'mac-accessibility', 'unavailable'):
            owner.controller.reason = reason
            owner.controller.availability_changed.emit(reason)
            app.processEvents()
            assert form.status.isVisible()
            assert form.status.height() >= form.status.heightForWidth(form.status.width())
            assert form.command.isVisible() == (reason == 'app-only')
            if reason == 'app-only':
                assert command not in form.status.text()
                assert form.command.layoutDirection() == Qt.LeftToRight
                assert form.command.isReadOnly()
                assert form.command.horizontalScrollBar().maximum() == 0
                form.command.selectAll()
                assert form.command.textCursor().selectedText() == command
                cursor = form.command.textCursor()
                cursor.setPosition(0)
                form.command.setTextCursor(cursor)
            assert all(box.height() >= box.minimumSizeHint().height() for box in form.checks.values())
            assert available.contains(form.frameGeometry())
            _image(form, f'radial-{language}-{reason}')
        form.enabled.click()
        owner.controller.reason = 'app-only'
        owner.controller.availability_changed.emit('app-only')
        app.processEvents()
        assert form.status.isVisible() == platform_support.IS_LINUX and form.height() == initial
    finally:
        form.close()
        form.deleteLater()
        owner.controller.dispose()
        owner.deleteLater()


def test_radial_wayland_long_path_is_selectable_without_widening_the_dialog(app, monkeypatch):
    from radial_settings import RadialSettingsDialog
    import platform_support

    owner = Owner('ar')
    owner.config['radial_menu_enabled'] = True
    owner.controller.reason = 'app-only'
    command = '"/home/علي/' + 'W' * 180 + '/ClicknTranslate.AppImage" --radial-menu'
    monkeypatch.setattr(platform_support, 'shortcut_command', lambda *_: command)
    monkeypatch.setattr(QtWidgets.QApplication, 'platformName', staticmethod(lambda: 'wayland'))
    form = RadialSettingsDialog(owner)
    try:
        form.show()
        QTest.qWait(20)
        assert form.screen().availableGeometry().contains(form.frameGeometry())
        assert form.command.isVisible() and 'Wayland' in form.status.text()
        assert form.command.horizontalScrollBar().maximum() == 0
        assert form.command.verticalScrollBar().maximum() > 0
        form.command.selectAll()
        assert form.command.textCursor().selectedText() == command
        assert all(box.height() >= box.minimumSizeHint().height() for box in form.checks.values())
    finally:
        form.close()
        form.deleteLater()
        owner.controller.dispose()
        owner.deleteLater()


def _onscreen_control(form, control):
    origin = control.mapToGlobal(QtCore.QPoint())
    bounds = QtCore.QRect(origin, control.size())
    usable = form.screen().availableGeometry()
    assert usable.contains(bounds), (control.text(), bounds, usable)
    hit = form.childAt(form.mapFromGlobal(bounds.center()))
    assert hit is control or hit is not None and control.isAncestorOf(hit)


@pytest.mark.parametrize('submit', [True, False], ids=['save', 'cancel'])
def test_permission_help_leaves_dialog_actions_mouse_reachable(app, monkeypatch, submit):
    from dialog_text import dialog_action_text
    from radial_settings import RadialSettingsDialog

    owner = Owner('ar')
    owner.controller.reason = 'app-only'
    command = '"/home/user/تطبيقات/Programs & Tools/ClicknTranslate-linux-x86_64.AppImage" --radial-menu'
    monkeypatch.setattr('platform_support.shortcut_command', lambda *_: command)
    form = RadialSettingsDialog(owner)
    try:
        form.open()
        QTest.qWait(20)
        available = form.screen().availableGeometry()
        form.move(available.left(), max(available.top(), available.bottom() - form.height() + 1))
        form.enabled.click()
        form.time.setValue(12)
        app.processEvents()
        cancel = next(button for button in form.findChildren(QtWidgets.QPushButton)
                      if button.text() == dialog_action_text(owner, 'Cancel'))
        for control in (form.save, cancel):
            _onscreen_control(form, control)
        QTest.mouseClick(form.save if submit else cancel, Qt.LeftButton)
        assert not form.isVisible()
        assert form.result() == (form.Accepted if submit else form.Rejected)
        assert owner.calls == (['save', 'sync'] if submit else [])
        assert owner.config.get('radial_menu_enabled', False) == submit
        assert owner.config.get('radial_menu_seconds') == (12 if submit else None)
    finally:
        form.close()
        form.deleteLater()
        owner.controller.dispose()
        owner.deleteLater()


def test_long_radial_help_keeps_body_reachable_by_tab_and_footer_by_enter(app, monkeypatch):
    from dialog_text import dialog_action_text
    from keyboard_navigation import install_keyboard_navigation
    from radial_settings import RadialSettingsDialog

    owner = Owner('ar')
    owner.config['radial_menu_enabled'] = True
    owner.controller.reason = 'app-only'
    command = '"/home/علي/' + 'W' * 180 + '/ClicknTranslate.AppImage" --radial-menu'
    monkeypatch.setattr('platform_support.shortcut_command', lambda *_: command)
    monkeypatch.setattr(QtWidgets.QApplication, 'platformName', staticmethod(lambda: 'wayland'))
    had_navigation = hasattr(app, '_keyboard_navigation')
    install_keyboard_navigation(app)
    form = RadialSettingsDialog(owner)
    try:
        form.open()
        QTest.qWait(20)
        _onscreen_control(form, form.save)
        scroll = form.findChild(QtWidgets.QScrollArea)
        bar = scroll.verticalScrollBar() if scroll is not None else None
        if scroll is not None:
            assert scroll.horizontalScrollBar().maximum() == 0
            bar.setValue(0)
        cancel = next(button for button in form.findChildren(QtWidgets.QPushButton)
                      if button.text() == dialog_action_text(owner, 'Cancel'))
        form.enabled.setFocus(Qt.TabFocusReason)
        visited = set()
        scrolled = False
        for _ in range(len(form.checks) + 10):
            focus = form.focusWidget()
            if focus in form.checks.values():
                visited.add(focus)
                _onscreen_control(form, focus)
                scrolled |= bar is not None and bar.value() > 0
            if focus in (cancel, form.save):
                # Scrolling must not jump to the footer and skip lower rows.
                assert visited == set(form.checks.values())
            if focus is form.save:
                break
            QTest.keyClick(focus or form, Qt.Key_Tab)
            app.processEvents()
        if bar is not None and bar.maximum():
            assert scrolled
        assert form.focusWidget() is form.save
        QTest.keyClick(form.save, Qt.Key_Backtab, Qt.ShiftModifier)
        assert form.focusWidget() is cancel
        QTest.keyClick(cancel, Qt.Key_Tab)
        assert form.focusWidget() is form.save
        QTest.keyClick(form.save, Qt.Key_Return)
        assert form.result() == form.Accepted and owner.calls == ['save', 'sync']
        form.open()
        QTest.qWait(20)
        QTest.keyClick(form.focusWidget() or form, Qt.Key_Escape)
        assert not form.isVisible() and form.result() == form.Rejected
        assert owner.calls == ['save', 'sync']
    finally:
        form.close()
        form.deleteLater()
        owner.controller.dispose()
        owner.deleteLater()
        if not had_navigation:
            app.removeEventFilter(app._keyboard_navigation)
            app._keyboard_navigation.deleteLater()
            del app._keyboard_navigation


def _radial_foreground(monkeypatch, platform):
    from macos_desktop import ForegroundTarget

    state = SimpleNamespace(target=ForegroundTarget(123, 'source-window', None), reads=[])
    if platform in ('win32', 'darwin'):
        def read_pid():
            if platform == 'win32':
                state.reads.append(state.target.pid)
            return state.target.pid

        monkeypatch.setattr('selection_platform.foreground_token', read_pid)
    if platform == 'darwin':
        def read_target():
            state.reads.append(state.target)
            return state.target

        monkeypatch.setattr('macos_desktop.foreground_target', read_target)
        # Compare synthetic window identities without an AX session. The real
        # macOS target validation (application/window checks) is still called.
        if sys.platform == 'darwin':
            import CoreFoundation
            monkeypatch.setattr(CoreFoundation, 'CFEqual', lambda lhs, rhs: lhs == rhs)
        else:
            monkeypatch.setitem(sys.modules, 'CoreFoundation',
                                SimpleNamespace(CFEqual=lambda lhs, rhs: lhs == rhs))
    return state


@pytest.fixture
def radial_pointer(app, monkeypatch):
    owner = Owner()
    controller = owner.controller
    point = app.primaryScreen().availableGeometry().center()
    monkeypatch.setattr(controller, '_point', QtCore.QPoint)

    def send(kind, pos=point):
        return controller.gesture.feed(kind, pos.x(), pos.y())

    def open_wheel(*, holding=False):
        assert not send('rdown')
        assert send('ldown')
        if not holding:
            assert send('lup')
            assert send('rup')
        wait_until(app, lambda: controller.wheel is not None and controller.wheel.isVisible())
        wheel = controller.wheel
        assert wheel.hover == -1
        return wheel

    try:
        yield owner, controller, open_wheel, send
    finally:
        controller.dispose()
        owner.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def _selection_sector(wheel):
    point = wheel.mapToGlobal(QtCore.QPoint(round(wheel.width() * .85), wheel.height() // 2))
    index = wheel.index_at(point)
    assert index >= 0 and wheel.actions[index] == 'selection'
    return point


def test_ui_dispatch_preserves_source(app, monkeypatch, radial_pointer):
    owner, controller, open_wheel, send = radial_pointer
    state = _radial_foreground(monkeypatch, sys.platform)
    expected = {'darwin': state.target, 'win32': state.target.pid}.get(sys.platform)
    wheel = open_wheel(holding=True)
    assert controller.target == expected
    point = _selection_sector(wheel)
    send('move', point)
    assert send('lup', point)
    assert send('rup', point)
    wait_until(app, lambda: bool(owner.calls))
    assert owner.calls == [('selection', {'expected_target': expected})]
    assert not wheel.isVisible()


@pytest.mark.parametrize('dismiss', ['escape', 'outside', 'timeout'])
def test_cancelled_radial_gesture_never_runs_action(app, radial_pointer, monkeypatch, dismiss):
    owner, controller, open_wheel, send = radial_pointer
    _radial_foreground(monkeypatch, sys.platform)
    seconds = 1 if dismiss == 'timeout' else 5
    owner.config['radial_menu_seconds'] = seconds
    wheel = open_wheel()
    hidden = QSignalSpy(wheel.dismissed)
    expired = QSignalSpy(controller.timeout.timeout)
    assert controller.monitor is None
    assert controller.timeout.isActive() and controller.timeout.interval() == seconds * 1000
    if dismiss == 'escape':
        assert send('escape')
    elif dismiss == 'outside':
        outside = wheel.mapToGlobal(QtCore.QPoint(wheel.width() + 8, wheel.height() // 2))
        assert not wheel.rect().contains(wheel.mapFromGlobal(outside))
        assert send('ldown', outside)
        assert send('lup', outside)
    # Run the real Qt timer/event queue. A fixed sleep can end before a due
    # timer's event reaches a busy runner and produce a false failure.
    assert len(hidden) or hidden.wait(3000)
    app.processEvents()
    assert len(hidden) == 1 and not wheel.isVisible()
    assert len(expired) == int(dismiss == 'timeout')
    assert not controller.timeout.isActive() and not controller.gesture.showing
    assert not owner.calls


@pytest.mark.parametrize('platform,change', [
    pytest.param('darwin', {'pid': 321}, id='mac-different-application'),
    pytest.param('darwin', {'window': 'different-window'}, id='mac-different-window'),
    pytest.param('win32', {'pid': 321}, id='windows-different-window'),
])
def test_radial_discards_selection_if_foreground_changed(app, monkeypatch, radial_pointer, platform, change):
    import radial_menu

    owner, controller, open_wheel, send = radial_pointer
    monkeypatch.setattr(radial_menu, 'sys', SimpleNamespace(platform=platform))
    state = _radial_foreground(monkeypatch, platform)
    wheel = open_wheel()
    original = state.target
    assert controller.target == (original if platform == 'darwin' else original.pid)
    state.target = original._replace(**change)
    old_target, new_target = ((original, state.target) if platform == 'darwin'
                              else (original.pid, state.target.pid))

    def choose_selection():
        point = _selection_sector(wheel)
        assert send('ldown', point) and send('lup', point)
        wait_until(app, lambda: not wheel.isVisible())

    choose_selection()
    wait_until(app, lambda: len(state.reads) >= 2)
    assert state.reads == [old_target, new_target]
    assert not owner.calls
    # Opening again should use the current target exactly once.
    wheel = open_wheel()
    assert controller.target == new_target
    choose_selection()
    wait_until(app, lambda: bool(owner.calls))
    assert owner.calls == [('selection', {'expected_target': new_target})]


def _mock_foreground_api(platform, monkeypatch):
    import radial_menu
    import selection_platform
    state = SimpleNamespace(pid=None, ax_failure=False)

    def foreground():
        if state.pid is None:
            raise OSError('Application closed during gesture')
        return state.pid

    def application(pid):
        if state.ax_failure:
            raise OSError('Cannot inspect focused window')
        return pid

    monkeypatch.setattr(radial_menu, 'sys', SimpleNamespace(platform=platform))
    monkeypatch.setattr(selection_platform, 'platform_support',
                        SimpleNamespace(IS_WINDOWS=platform == 'win32', IS_MAC=platform == 'darwin'))
    user32 = SimpleNamespace(GetForegroundWindow=foreground)
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(user32=user32), raising=False)
    app = SimpleNamespace(processIdentifier=foreground)
    workspace = SimpleNamespace(frontmostApplication=lambda: app)
    # Keep the actual NSPanel classes when this test presents a Cocoa window.
    workspace_class = SimpleNamespace(sharedWorkspace=lambda: workspace)
    if sys.platform == 'darwin':
        import AppKit
        monkeypatch.setattr(AppKit, 'NSWorkspace', workspace_class)
    else:
        monkeypatch.setitem(sys.modules, 'AppKit', SimpleNamespace(NSWorkspace=workspace_class))
    monkeypatch.setitem(sys.modules, 'ApplicationServices', SimpleNamespace(
        AXUIElementCreateApplication=application, kAXFocusedWindowAttribute=1, kAXFocusedUIElementAttribute=2,
        AXUIElementCopyAttributeValue=lambda _element, key, _value: (0, key)))
    return state


@pytest.mark.parametrize('platform', ['win32', 'darwin'])
def test_missing_foreground_during_gesture_cannot_adopt_the_next_app(app, platform, monkeypatch):
    from selection_platform import is_foreign_foreground
    owner = Owner()
    controller = owner.controller
    point = app.primaryScreen().availableGeometry().center()
    state = _mock_foreground_api(platform, monkeypatch)
    monkeypatch.setattr(controller, '_point', QtCore.QPoint)
    monkeypatch.setattr('macos_desktop.same_foreground_target', lambda obj, **kwargs: obj and obj.pid == 42)
    try:
        assert not is_foreign_foreground()
        controller.gesture.feed('rdown', point.x(), point.y())
        assert controller.gesture.feed('ldown', point.x(), point.y())
        # A different app is already focused when Qt handles the queued command.
        state.pid = 42
        QTest.qWait(30)
        assert controller.wheel.isVisible()
        assert not controller.target
        controller._finish('selection')
        QTest.qWait(30)
        assert not owner.calls
    finally:
        controller.dispose()
        owner.deleteLater()


@pytest.mark.parametrize('platform', ['win32', 'darwin'])
def test_explicit_menu_keeps_capture_available_if_target_api_fails(app, platform, monkeypatch):
    owner = Owner()
    controller = owner.controller
    point = app.primaryScreen().availableGeometry().center()
    state = _mock_foreground_api(platform, monkeypatch)
    if platform == 'darwin':
        state.pid = 42
        state.ax_failure = True
    monkeypatch.setattr(QtGui.QCursor, 'pos', lambda: point)
    try:
        controller.open_at_cursor()
        assert controller.wheel.isVisible() and not controller.target
        controller._finish('area')
        QTest.qWait(30)
        assert owner.calls == ['area']
    finally:
        controller.dispose()
        owner.deleteLater()


@pytest.fixture
def pending_wheel(app, monkeypatch):
    """A local wheel with simulated coordinates and no global hooks."""
    owner = Owner()
    controller = owner.controller
    point = app.primaryScreen().availableGeometry().center()
    monkeypatch.setattr(controller, '_point', QtCore.QPoint)
    if sys.platform == 'darwin':
        monkeypatch.setattr('macos_desktop.foreground_target', lambda: None)
    controller.gesture.manual()
    controller._present(point, source=123, local_popup=True)
    wheel = controller.wheel
    try:
        assert wheel.isVisible()
        top = wheel.mapToGlobal(QtCore.QPoint(wheel.width() // 2, round(wheel.height() * .15)))
        yield owner, controller, top
    finally:
        if not sip.isdeleted(controller):
            controller.dispose()
        if not sip.isdeleted(owner):
            owner.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


@pytest.mark.parametrize('cancel', ['escape', 'rdown'])
def test_native_cancel_overtakes_unprocessed_action(pending_wheel, cancel):
    owner, controller, top = pending_wheel
    for kind in ('ldown', 'lup', cancel):
        assert controller.gesture.feed(kind, top.x(), top.y())
    assert not controller.gesture.showing and controller.wheel.isVisible()
    QTest.qWait(30)
    assert not controller.wheel.isVisible()
    assert not owner.calls


@pytest.mark.parametrize('interrupt', ['destroy', 'popup'])
def test_pending_action_requires_a_live_unobstructed_owner(pending_wheel, app, interrupt):
    owner, controller, top = pending_wheel
    controller._choose(top)
    assert not owner.calls
    if interrupt == 'destroy':
        sip.delete(owner)
    else:
        other = QtWidgets.QDialog(owner, Qt.Popup)
        other.show()
        assert app.activePopupWidget() is other
    QTest.qWait(30)
    assert not owner.calls


def test_destroying_visible_wheel_releases_the_application_filter(pending_wheel, app, monkeypatch):
    owner, controller, _ = pending_wheel
    original = controller.eventFilter
    marker = QtCore.QEvent.registerEventType()
    seen = []

    def trace(receiver, event):
        if event.type() == marker:
            seen.append(receiver)
        return original(receiver, event)

    monkeypatch.setattr(controller, 'eventFilter', trace)
    app.sendEvent(owner, QtCore.QEvent(marker))
    assert seen == [owner]
    sip.delete(controller.wheel)
    assert controller.wheel is None and not controller.timeout.isActive()
    app.sendEvent(owner, QtCore.QEvent(marker))
    assert seen == [owner]


def test_queued_input_from_closed_gesture_cannot_choose_in_new_wheel(monkeypatch):
    owner = Owner()
    controller = owner.controller
    point = QtWidgets.QApplication.primaryScreen().availableGeometry().center()
    if sys.platform == 'darwin':
        monkeypatch.setattr('macos_desktop.foreground_target', lambda: None)
        monkeypatch.setattr('selection_platform.foreground_token', lambda: 10)
    monkeypatch.setattr(controller, '_point', QtCore.QPoint)
    x, y = point.x(), point.y()
    try:
        controller.gesture.feed('rdown', x, y)
        controller.gesture.feed('ldown', x, y)
        QTest.qWait(20)
        rx = x + round(controller.wheel.width() * .35)
        controller.gesture.feed('move', rx, y)
        controller.gesture.feed('lup', rx, y)
        controller.gesture.feed('rup', rx, y)
        controller.close()
        controller.gesture.manual()
        controller._present(point)
        QTest.qWait(30)
        assert controller.wheel.isVisible() and controller.wheel.hover == -1
        assert not owner.calls
    finally:
        controller.dispose()
        owner.deleteLater()


def test_release_at_anchor_then_click_sector_dispatches_exactly_once(app, monkeypatch):
    owner = Owner()
    controller = owner.controller
    point = QtWidgets.QApplication.primaryScreen().availableGeometry().center()
    monkeypatch.setattr(controller, '_point', QtCore.QPoint)
    if sys.platform == 'darwin':
        monkeypatch.setattr('macos_desktop.foreground_target', lambda: None)
        monkeypatch.setattr('selection_platform.foreground_token', lambda: 10)
    x, y = point.x(), point.y()
    try:
        for op in ('rdown', 'ldown', 'rup', 'lup'):
            controller.gesture.feed(op, x, y)
        wait_until(app, controller._wheel_visible)
        assert controller.wheel.isVisible() and not owner.calls
        top = y - round(controller.wheel.width() * .35)
        controller.gesture.feed('ldown', x, top)
        controller.gesture.feed('lup', x, top)
        # Release, hide and dispatch are separate queued events on Cocoa.
        wait_until(app, lambda: bool(owner.calls))
        controller._choose(QtCore.QPoint(x, top))  # A late platform release.
        app.processEvents()
        assert not controller.wheel.isVisible() and owner.calls == ['area']
    finally:
        controller.dispose()
        owner.deleteLater()


def test_x11_shape_handles_partial_bindings_and_compositor_changes(app, monkeypatch):
    info = SimpleNamespace()
    monkeypatch.setitem(sys.modules, 'PyQt5.QtX11Extras', SimpleNamespace(QX11Info=info))
    wheel = ActionWheel()
    try:
        for side in (173, 216, 297):
            wheel.setFixedSize(side, side)
            for available in (None, False, True):
                if available is None:
                    vars(info).pop('isCompositingManagerRunning', None)
                else:
                    info.isCompositingManagerRunning = lambda: available
                wheel._update_x11_shape(side)
                region = wheel.mask()
                assert region.isEmpty() is (available is True)
                if not available:
                    assert region.contains(wheel.rect().center())
                    assert not region.contains(wheel.rect().topLeft())
                    assert region.contains(QtCore.QPoint(side // 2, round(side * .03)))
    finally:
        wheel.deleteLater()


def test_shortcut_toggles_the_wheel_without_enabling_the_mouse_gesture(window, app, monkeypatch):
    import main
    point = app.primaryScreen().availableGeometry().center()
    monkeypatch.setattr(QtGui.QCursor, 'pos', lambda: point)
    if sys.platform == 'darwin':
        monkeypatch.setattr('macos_desktop.foreground_target', lambda: None)
    assert not window.config['radial_menu_enabled']
    assert not window.config['radial_menu_hotkey']
    shortcut = main.HotkeyListenerThread('Ctrl+Alt+R', window.show_radial_menu, hotkey_id=8)
    monkeypatch.setattr(main, '_windows_foreground_window', lambda: 10)
    assert shortcut.callback._capture_hotkey_window
    for stale in (0, 11):
        shortcut._invoke(_hotkey_window=stale)
        assert getattr(window, '_radial_menu', None) is None
    shortcut._invoke(_hotkey_window=10)
    controller = window._radial_menu
    assert controller.wheel.isVisible() and controller.monitor is None
    shortcut._invoke()
    assert not controller.wheel.isVisible() and not controller.timeout.isActive()
    shortcut.stop()
    shortcut._invoke()
    assert not controller.wheel.isVisible()


def test_explicit_menu_uses_popup_escape_without_monitor_or_selection_loss(monkeypatch):
    owner = Owner()
    controller = owner.controller
    edit = QtWidgets.QLineEdit(owner)
    edit.setText('existing selection')
    edit.selectAll()
    point = QtWidgets.QApplication.primaryScreen().availableGeometry().center()
    monkeypatch.setattr(QtGui.QCursor, 'pos', lambda: point)
    if sys.platform == 'darwin':
        monkeypatch.setattr('macos_desktop.foreground_target', lambda: None)
    try:
        controller.open_at_cursor()
        assert controller.wheel.isVisible() and controller.wheel.local_popup
        assert controller.monitor is None
        QTest.keyClick(controller.wheel, Qt.Key_Escape)
        assert not controller.wheel.isVisible()
        assert edit.selectedText() == 'existing selection'
        assert not owner.calls
    finally:
        controller.dispose()
        owner.deleteLater()


@pytest.mark.parametrize('key,modifiers', [
    (Qt.Key_Left, Qt.NoModifier), (Qt.Key_Up, Qt.NoModifier),
    (Qt.Key_Backtab, Qt.ShiftModifier), (Qt.Key_Tab, Qt.ShiftModifier),
])
def test_keyboard_reverse_from_center_starts_at_last_action(monkeypatch, key, modifiers):
    owner = Owner()
    controller = owner.controller
    point = QtWidgets.QApplication.primaryScreen().availableGeometry().center()
    monkeypatch.setattr(QtGui.QCursor, 'pos', lambda: point)
    if sys.platform == 'darwin':
        monkeypatch.setattr('macos_desktop.foreground_target', lambda: None)
    try:
        controller.open_at_cursor()
        wheel = controller.wheel
        assert wheel.hover == -1
        QTest.keyClick(wheel, key, modifiers)
        assert wheel.hover == len(wheel.actions) - 1
        QTest.keyClick(wheel, Qt.Key_Tab)
        assert wheel.hover == 0
        QTest.keyClick(wheel, Qt.Key_Return)
        QTest.qWait(20)
        assert not wheel.isVisible() and owner.calls == ['area']
    finally:
        controller.dispose()
        owner.deleteLater()


def test_saving_an_enabled_gesture_retries_after_system_permission_is_granted(monkeypatch):
    owner = Owner()
    controller = owner.controller
    monitors = []

    class Monitor:
        def __init__(self, gesture, ready):
            self.stopped = False
            monitors.append(self)
            ok = len(monitors) > 1
            ready(ok, '' if ok else 'mac-accessibility')

        def stop(self):
            self.stopped = True

    if sys.platform == 'win32':
        monkeypatch.setattr('radial_windows.WindowsMonitor', Monitor)
    else:
        monkeypatch.setattr('radial_posix.start_monitor', Monitor)
    try:
        controller.configure(True)
        QtWidgets.QApplication.processEvents()
        assert controller.reason == 'mac-accessibility'
        controller.configure(True)
        QtWidgets.QApplication.processEvents()
        assert monitors[0].stopped
        assert controller.monitor is monitors[1] and not controller.reason
        controller.configure(False)
        assert monitors[1].stopped and controller.monitor is None
    finally:
        controller.dispose()
        owner.deleteLater()


@pytest.mark.parametrize('language', ['en', 'ru', 'de', 'ar', 'hi', 'zh', 'it', 'es', 'fr', 'id', 'tr', 'pt'])
def test_hotkey_footer_keeps_all_buttons_in_the_fixed_window(window, app, language):
    window.set_interface_language(language)
    window.show_main_screen()
    app.processEvents()
    row = window.main_hotkey_references['radial']
    assert row.isVisible()
    assert row.caption_label.width() >= row.caption_label.fontMetrics().horizontalAdvance(row.caption_label.text())
    assert window.assistant_preview.isVisible()
    if language in ('ru', 'ar', 'de', 'en'):
        _image(window, 'home-' + language)
    window.settings_button.click()
    settings = window.settings_window
    settings._set_settings_page(0)
    app.processEvents()
    radial = settings.radial_settings_button
    assert radial.isVisible() and radial.text() == radial_text(language, 'title')
    assert radial.accessibleDescription() == radial_text(language, 'configure')
    assert radial.width() >= radial.fontMetrics().horizontalAdvance(radial.text()) + 6
    settings._set_settings_page(1)
    app.processEvents()
    mode = settings.selection_mode_button
    assert mode.isVisible() and mode.width() >= mode.fontMetrics().horizontalAdvance(mode.text()) + 6
    settings._set_settings_page(0)
    settings.hotkeys_button.click()
    app.processEvents()
    settings = window.settings_window
    shell = settings.secondary_view_shell
    controls = (settings.hotkey_hint_label, settings.hotkey_back_button)
    assert shell.findChildren(QtWidgets.QPushButton) == [settings.hotkey_back_button]
    rectangles = [QtCore.QRect(control.mapTo(shell, QtCore.QPoint()), control.size()) for control in controls]
    assert all(shell.rect().contains(rect) for rect in rectangles)
    assert all(not rect.intersects(other) for i, rect in enumerate(rectangles) for other in rectangles[:i])
    assert all(control.fontMetrics().horizontalAdvance(control.text()) + 6 <= control.width()
               for control in controls[1:])
    field = settings.radial_menu_hotkey_input
    bounds = QtCore.QRect(field.mapTo(shell, QtCore.QPoint()), field.size())
    assert shell.rect().contains(bounds) and field.isVisible()
    assert bounds.bottom() < min(rect.top() for rect in rectangles)
    assert settings.hotkey_labels[-1].buddy() is field
    if language in ('ru', 'ar', 'de', 'en'):
        _image(window, 'hotkeys-' + language)


@pytest.mark.skipif(sys.platform != 'win32', reason='Win32 private desktop integration')
def test_windows_hook_lifecycle_on_an_inactive_private_desktop():
    # Never install a real global observer on an interactive developer desktop.
    from ctypes import wintypes as W
    import threading
    from radial_windows import WindowsMonitor
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.GetThreadDesktop.argtypes = [W.DWORD]
    user.GetThreadDesktop.restype = W.HANDLE
    user.GetUserObjectInformationW.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD, ctypes.POINTER(W.DWORD)]
    buf, size = ctypes.create_unicode_buffer(256), W.DWORD()
    user.GetUserObjectInformationW(user.GetThreadDesktop(ctypes.windll.kernel32.GetCurrentThreadId()),
                                   2, buf, ctypes.sizeof(buf), ctypes.byref(size))
    if not buf.value.startswith('CNTUpdateQA-'):
        pytest.skip('Requires the non-interactive Win32 desktop harness')
    event, status = threading.Event(), []

    def ready(ok, reason):
        status.append((ok, reason))
        event.set()

    monitor = WindowsMonitor(RadialGesture(lambda *args: None), ready)
    try:
        assert event.wait(3) and status == [(True, '')]
        monitor.set_open(True)
        monitor.set_open(False)
    finally:
        monitor.stop()
        monitor._thread.join(3)
    assert not monitor._thread.is_alive()


@pytest.mark.parametrize('scale', [1.25, 1.5, 2, 2.5, 3])
def test_last_physical_pixel_keeps_the_wheel_on_its_own_monitor(monkeypatch, scale):
    from ctypes import wintypes
    from types import SimpleNamespace
    import radial_windows

    left = QtCore.QRect(-1280, -720, 1280, 720)
    physical = wintypes.RECT(-round(1280 * scale), -round(720 * scale), 0, 0)

    def monitor_info(handle, pointer):
        info = ctypes.cast(pointer, ctypes.POINTER(radial_windows.MonitorInfo)).contents
        info.name = r'\\.\DISPLAY2'
        info.bounds = physical
        return True

    api = SimpleNamespace(MonitorFromPoint=lambda *_: 2, GetMonitorInfoW=monitor_info)
    monkeypatch.setattr(radial_windows, '_monitor_api', lambda: api)
    screens = [SimpleNamespace(name=lambda: 'DISPLAY1'),
               SimpleNamespace(name=lambda: 'display2', geometry=lambda: left)]
    for x, y, expected in ((-1, -1, left.bottomRight()), (physical.left, -1, left.bottomLeft()),
                           (-1, physical.top, left.topRight()), (physical.left, physical.top, left.topLeft()),
                           (physical.left // 2, physical.top // 2, QtCore.QPoint(-640, -360))):
        assert radial_windows.logical_point(x, y, screens) == expected


@pytest.mark.skipif(sys.platform != 'win32', reason='Win32 message structures')
def test_native_windows_callback_replays_only_unrelated_physical_clicks(monkeypatch):
    """Deliver messages to the production callback without synthesizing system input."""
    import threading
    from types import SimpleNamespace
    from ctypes import wintypes as W
    from radial_windows import EVENTS, MouseInfo, TAG, WindowsMonitor, WM_HOTKEY, WM_TIMER

    def stub(fn=lambda *_: 1):
        return lambda *args: fn(*args)

    tag_replays, results, notices, shortcuts = [], [], [], []
    user = SimpleNamespace()
    user.SetWindowsHookExW = stub(lambda kind, callback, mod, tid: setattr(user, 'callback', callback) or 11)
    user.CallNextHookEx = stub(lambda *_: 0)
    user.UnhookWindowsHookEx = user.KillTimer = user.PeekMessageW = stub()
    user.TranslateMessage = user.DispatchMessageW = stub()
    user.SetTimer = stub(lambda *_: 17)
    user.mouse_event = stub(lambda flags, dx, dy, data, tag: tag_replays.append((flags, tag)))
    user.RegisterHotKey = stub(lambda *_: shortcuts.append('on') or 1)
    user.UnregisterHotKey = stub(lambda *_: shortcuts.append('off') or 1)
    kernel = SimpleNamespace(GetModuleHandleW=stub(), GetCurrentThreadId=stub())
    monkeypatch.setattr(ctypes, 'WinDLL', lambda name, **_: user if name == 'user32' else kernel)
    message_ids = {name: key for key, name in EVENTS.items()}
    script = iter([
        ('rdown', 1), ('rup', 1),  # Ordinary context click.
        ('rdown', 1), ('move', 10), ('rup', 10),  # Drag yields the original right down.
        ('rdown', 1), ('timer', 0), ('rup', 1),  # Long hold.
        ('rdown', 1), ('ldown', 1), ('move', 30), ('escape', 0), ('lup', 30), ('rup', 30),
    ])

    def get_message(raw_msg, *_):
        message = ctypes.cast(raw_msg, ctypes.POINTER(W.MSG)).contents
        try:
            kind, x = next(script)
        except StopIteration:
            return 0
        if kind == 'timer':
            message.message, message.wParam = WM_TIMER, 17
        elif kind == 'escape':
            message.message, message.wParam = WM_HOTKEY, 1
        else:
            message.message, message.wParam = 0, 0
            info = MouseInfo(W.POINT(x, 0), 0, 0, 0, 0)
            results.append((kind, user.callback(0, message_ids[kind], ctypes.addressof(info))))
        return 1

    user.GetMessageW = get_message
    instance = WindowsMonitor.__new__(WindowsMonitor)
    instance.gesture = RadialGesture(lambda op, x, y: notices.append(op))
    instance.ready = lambda ok, why: None
    instance._stop = threading.Event()
    instance._run()
    assert tag_replays == [(0x8, TAG), (0x10, TAG), (0x8, TAG), (0x8, TAG)]
    assert notices == ['open', 'move', 'cancel']
    assert shortcuts == ['on', 'off']
    assert results == [('rdown', 1), ('rup', 1), ('rdown', 1), ('move', 0), ('rup', 0),
                       ('rdown', 1), ('rup', 0), ('rdown', 1), ('ldown', 1), ('move', 0),
                       ('lup', 1), ('rup', 1)]
