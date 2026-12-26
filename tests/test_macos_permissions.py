from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtWidgets, sip

import macos_desktop
import macos_permissions as permissions


@pytest.fixture
def app():
    instance = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    yield instance
    for window in instance.topLevelWidgets():
        if isinstance(window, (Owner, permissions.MacPermissionsDialog)):
            window.close()
            window.deleteLater()
    instance.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    instance.processEvents()


@pytest.fixture
def grants(monkeypatch):
    states = {'screen': False, 'accessibility': False}
    monkeypatch.setattr(macos_desktop, 'permission_granted', lambda kind: states[kind])
    return states


class Owner(QtWidgets.QWidget):
    def __init__(self, language='ru', theme='Светлая'):
        super().__init__()
        self.current_interface_language = language
        self.current_theme = theme
        self.guide_checks = 0

    def _maybe_start_first_run_guide(self):
        self.guide_checks += 1


@pytest.mark.parametrize('language', list(permissions.TEXT))
@pytest.mark.parametrize('theme', ['Светлая', 'Темная'])
def test_guide_fits_and_does_not_request_access_without_a_click(app, grants, monkeypatch, language, theme):
    request = mock.Mock()
    monkeypatch.setattr(macos_desktop, 'request_permission', request)
    owner = Owner(language, theme)
    dialog = permissions.MacPermissionsDialog(owner, language)
    dialog.show()
    app.processEvents()
    assert dialog.isVisible()
    scroll = dialog.findChild(QtWidgets.QScrollArea, 'permissionScroll')
    assert scroll is not None
    assert scroll.verticalScrollBarPolicy() == QtCore.Qt.ScrollBarAsNeeded
    assert scroll.horizontalScrollBarPolicy() == QtCore.Qt.ScrollBarAlwaysOff
    for button in dialog.findChildren(QtWidgets.QPushButton):
        assert button.isVisible()
        assert dialog.rect().contains(QtCore.QRect(button.mapTo(dialog, QtCore.QPoint()), button.size()))
        assert button.fontMetrics().horizontalAdvance(button.text()) <= button.width()
    request.assert_not_called()
    dialog.buttons['screen'].click()
    request.assert_called_once_with('screen')
    assert dialog.isVisible()
    grants['screen'] = grants['accessibility'] = True
    dialog.refresh()
    assert all(not button.isEnabled() for button in dialog.buttons.values())
    assert dialog.continue_button.text() == permissions.TEXT[language][8]
    dialog.accept()
    assert not dialog.timer.isActive()
    owner.close()


def test_startup_shows_once_per_session_and_defers_when_hidden(app, grants, monkeypatch):
    monkeypatch.setattr(permissions.platform_support, 'IS_MAC', True)
    owner = Owner()
    assert permissions.maybe_show_permissions(owner) is False
    owner.show()
    assert permissions.maybe_show_permissions(owner) is True
    dialog = owner._macos_permissions_dialog
    assert permissions.maybe_show_permissions(owner) is True
    assert owner._macos_permissions_dialog is dialog
    dialog.reject()
    app.processEvents()
    assert permissions.maybe_show_permissions(owner) is False
    assert owner._macos_permissions_dialog is None
    owner.close()


def test_granted_permissions_skip_the_startup_guide(app, grants, monkeypatch):
    monkeypatch.setattr(permissions.platform_support, 'IS_MAC', True)
    grants.update(screen=True, accessibility=True)
    owner = Owner()
    owner.show()
    assert permissions.maybe_show_permissions(owner) is False
    assert getattr(owner, '_macos_permissions_dialog', None) is None
    owner.close()


def test_other_platforms_never_probe_permissions(app, monkeypatch):
    monkeypatch.setattr(permissions.platform_support, 'IS_MAC', False)
    probe = mock.Mock(side_effect=AssertionError('unexpected Mac probe'))
    monkeypatch.setattr(macos_desktop, 'permission_granted', probe)
    owner = Owner()
    owner.show()
    assert permissions.maybe_show_permissions(owner) is False
    probe.assert_not_called()
    owner.close()


def test_opening_settings_failure_stays_recoverable(app, grants, monkeypatch):
    monkeypatch.setattr(macos_desktop, 'request_permission', mock.Mock(side_effect=OSError('test')))
    dialog = permissions.MacPermissionsDialog(language='ru')
    dialog.show()
    dialog.buttons['accessibility'].click()
    assert dialog.error_label.isVisible()
    assert dialog.buttons['accessibility'].isEnabled()
    grants['accessibility'] = True
    dialog.refresh()
    assert not dialog.error_label.isVisible()
    dialog.reject()


def test_hidden_permissions_window_stops_polling_and_refreshes_when_reopened(app, grants):
    dialog = permissions.MacPermissionsDialog(language='en')
    dialog.show()
    assert dialog.timer.isActive()
    dialog.hide()
    assert not dialog.timer.isActive()
    grants.update(screen=True, accessibility=True)
    dialog.show()
    assert not dialog.timer.isActive()
    assert all(not button.isEnabled() for button in dialog.buttons.values())
    assert all(status.text() == permissions.TEXT['en'][5] for status in dialog.status_labels.values())
    grants['screen'] = False
    dialog.refresh()
    assert dialog.timer.isActive() and dialog.buttons['screen'].isEnabled()


@pytest.mark.parametrize('state', [QtCore.Qt.ApplicationHidden, QtCore.Qt.ApplicationSuspended])
def test_native_hide_and_sleep_resume_only_visible_pending_permissions(app, grants, state):
    dialog = permissions.MacPermissionsDialog(language='en')
    dialog.show()
    dialog._application_state_changed(state)
    assert not dialog.timer.isActive()
    grants['screen'] = True
    dialog._application_state_changed(QtCore.Qt.ApplicationActive)
    assert dialog.timer.isActive() and not dialog.buttons['screen'].isEnabled()
    dialog.hide()
    dialog._application_state_changed(QtCore.Qt.ApplicationActive)
    assert not dialog.timer.isActive()


def test_nested_hotkey_during_a_prompt_cannot_stack_a_second_prompt(app, grants, monkeypatch):
    import mode_coordinator
    import styled_dialogs

    pending = mode_coordinator.defer_mode_request('fullscreen')
    shown = []
    owner = Owner()

    def show(box):
        assert not mode_coordinator.mode_request_is_current(pending)
        shown.append(box)
        if len(shown) == 1:
            assert not macos_desktop.ensure_permission('screen', owner, 'en')

    monkeypatch.setattr(styled_dialogs.StyledMessageBox, 'exec_', show)
    monkeypatch.setattr(macos_desktop, 'request_permission', mock.Mock())
    try:
        assert not macos_desktop.ensure_permission('screen', owner, 'en')
        assert len(shown) == 1
        assert not macos_desktop.ensure_permission('screen', owner, 'en')
        assert len(shown) == 2
        macos_desktop.request_permission.assert_not_called()
    finally:
        mode_coordinator._reset_for_tests()


@pytest.mark.parametrize('failed', [False, True])
def test_window_deleted_during_native_prompt_is_never_refreshed(app, grants, monkeypatch, failed):
    dialog = permissions.MacPermissionsDialog(language='en')
    dialog.show()

    def close(_kind):
        sip.delete(dialog)
        if failed:
            raise OSError('Settings did not open')

    monkeypatch.setattr(macos_desktop, 'request_permission', close)
    dialog.request('screen')
    assert sip.isdeleted(dialog)


@pytest.mark.parametrize('kind', ['screen', 'accessibility'])
def test_permission_granted_by_native_prompt_does_not_hide_the_app(grants, monkeypatch, kind):
    import sys

    def allow(*_):
        grants[kind] = True
        return True

    monkeypatch.setitem(sys.modules, 'Quartz', SimpleNamespace(CGRequestScreenCaptureAccess=allow))
    monkeypatch.setitem(sys.modules, 'ApplicationServices', SimpleNamespace(
        AXIsProcessTrustedWithOptions=allow, kAXTrustedCheckOptionPrompt='prompt'))
    opened, native = mock.Mock(), mock.Mock()
    monkeypatch.setitem(sys.modules, 'AppKit', SimpleNamespace(
        NSApplication=SimpleNamespace(sharedApplication=lambda: native)))
    monkeypatch.setattr(macos_desktop.subprocess, 'Popen', opened)
    assert macos_desktop.request_permission(kind) is True
    opened.assert_not_called()
    native.hide_.assert_not_called()


@pytest.mark.parametrize('kind', ['screen', 'accessibility'])
def test_declined_hotkey_handles_failed_settings_launch_and_keeps_stale_frames_closed(
        app, grants, monkeypatch, kind):
    import mode_coordinator
    import styled_dialogs

    owner = Owner()
    stopped = mock.Mock()
    mode_coordinator._reset_for_tests()
    mode_coordinator.request_mode('capture:copy', stopped)
    opening = mock.Mock(side_effect=OSError('Settings did not open'))
    warning = mock.Mock()
    monkeypatch.setattr(macos_desktop, 'request_permission', opening)
    box_type = styled_dialogs.StyledMessageBox
    monkeypatch.setattr(box_type, 'exec_', lambda self: next(
        button for button in self.findChildren(QtWidgets.QPushButton)
        if self.buttonRole(button) == self.AcceptRole).click())
    monkeypatch.setattr(box_type, 'warning', warning)
    try:
        assert not macos_desktop.ensure_permission(kind, owner, 'ru')
        opening.assert_called_once_with(kind)
        warning.assert_called_once()
        assert permissions.TEXT['ru'][9] in warning.call_args.args[2]
        assert stopped.call_count == int(kind == 'screen')
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        assert not owner.findChildren(box_type)
    finally:
        mode_coordinator._reset_for_tests()


@pytest.mark.parametrize('kind', ['screen', 'accessibility'])
def test_request_uses_os_prompt_for_current_process_and_correct_pane(grants, monkeypatch, kind):
    import sys
    screen_prompt, accessibility_prompt = mock.Mock(), mock.Mock()
    monkeypatch.setitem(sys.modules, 'Quartz', SimpleNamespace(CGRequestScreenCaptureAccess=screen_prompt))
    monkeypatch.setitem(sys.modules, 'ApplicationServices', SimpleNamespace(
        AXIsProcessTrustedWithOptions=accessibility_prompt, kAXTrustedCheckOptionPrompt='prompt'))
    opened = mock.Mock()
    native_app = mock.Mock()
    monkeypatch.setitem(sys.modules, 'AppKit', SimpleNamespace(
        NSApplication=SimpleNamespace(sharedApplication=lambda: native_app)))
    monkeypatch.setattr(macos_desktop.subprocess, 'Popen', opened)
    assert macos_desktop.request_permission(kind) is False
    if kind == 'screen':
        screen_prompt.assert_called_once_with()
        accessibility_prompt.assert_not_called()
    else:
        accessibility_prompt.assert_called_once_with({'prompt': True})
        screen_prompt.assert_not_called()
    pane = 'Privacy_ScreenCapture' if kind == 'screen' else 'Privacy_Accessibility'
    assert opened.call_args.args[0][-1].endswith('?' + pane)
    native_app.hide_.assert_called_once_with(None)
    grants[kind] = True
    opened.reset_mock()
    native_app.hide_.reset_mock()
    assert macos_desktop.request_permission(kind) is True
    opened.assert_not_called()
    native_app.hide_.assert_not_called()


def test_request_rejects_unknown_permission():
    with pytest.raises(ValueError):
        macos_desktop.request_permission('unknown')


def test_startup_checks_permissions_even_after_tutorial_was_completed(app, grants, monkeypatch):
    import main
    monkeypatch.setattr(main.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(main, 'LAYOUT_EDITOR_MODE', False)
    owner = Owner()
    owner.config = {'first_run_guide_completed': True, 'first_run_guide_pending': False}
    owner.show()
    main.DarkThemeApp._maybe_start_first_run_guide(owner)
    assert owner._macos_permissions_dialog.isVisible()
    owner._macos_permissions_dialog.reject()
    owner.close()
