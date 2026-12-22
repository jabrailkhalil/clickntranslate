"""The same desktop dialog offers a safe exit to the browser or a verified local package."""
import json
import threading
import time
from unittest import mock

import pytest
from PyQt5 import QtCore, QtWidgets
from PyQt5.QtTest import QTest

import main
import settings_window as settings_module
from test_desktop_ux import app, window
from update_dialog import UpdateProgressDialog
from window_appearance import install_window_appearance


@pytest.fixture
def offer(monkeypatch):
    s = settings_module
    name = 'Click-n-Translate-1.8.3-windows-portable-x64.zip'
    public = s.GITHUB_RELEASES_PAGE + 'download/v1.8.3/' + name
    asset = dict(name=name, browser_download_url=public, digest='sha256:' + 'a' * 64)
    checksum = dict(name=name + '.sha256', browser_download_url=public + '.sha256')
    monkeypatch.setattr(s.platform_support, 'supports_in_app_update', lambda: True)
    return s._desktop_release_offer(dict(tag_name='v1.8.3', assets=[asset, checksum]), '1.8.2',
                                    pick_asset=lambda items: items[0] if items else None)


@pytest.fixture
def appearance(app, theme):
    previous = getattr(app, '_dialog_appearance', None)
    if previous is not None:
        original = (previous.percent, previous.theme)
    manager = install_window_appearance(app, 100, theme)
    yield manager
    if previous is None:
        app.removeEventFilter(manager)
        del app._dialog_appearance
        manager.deleteLater()
    else:
        manager.refresh(*original)


def wait_until(predicate):
    deadline = time.monotonic() + 5
    while not predicate() and time.monotonic() < deadline:
        QTest.qWait(10)
    assert predicate()


@pytest.mark.parametrize('route', ['browser', 'file'])
def test_change_method_during_blocked_download(window, app, offer, monkeypatch, route):
    window.show_settings()
    host = window.settings_window
    host._on_update_check_result(json.dumps(offer))
    panel = host._update_progress
    assert isinstance(panel, UpdateProgressDialog) and panel.isWindow()
    opened = mock.Mock(return_value=True)
    monkeypatch.setattr('update_dialog.QtGui.QDesktopServices.openUrl', opened)
    choose = mock.Mock(return_value=('', ''))
    monkeypatch.setattr(QtWidgets.QFileDialog, 'getOpenFileName', choose)
    apply = mock.Mock(side_effect=AssertionError('unexpected installer'))
    monkeypatch.setattr(host, '_launch_apply_updater', apply)
    started, release = threading.Event(), threading.Event()

    def stalled_download(*args, **kwargs):
        started.set()
        assert release.wait(5)
        host._check_update_cancel_requested()

    monkeypatch.setattr(host, '_download_file', stalled_download)
    panel.primary.click()
    try:
        wait_until(started.is_set)
        assert host._update_in_progress
        (panel.browser_button if route == 'browser' else panel.file_button).click()
        assert host._update_cancel_requested.is_set()
        assert not panel.browser_button.isEnabled() and not panel.file_button.isEnabled()
        choose.assert_not_called()
        if route == 'browser':
            assert opened.call_args.args[0].toString() == offer['browser_url']
        else:
            opened.assert_not_called()
        host._on_update_download_progress('stage_download', 5, 10)
        assert panel.message_label.text() == settings_module.update_text(host.parent.current_interface_language, 'canceling_clean')
    finally:
        release.set()
        wait_until(lambda: not host._update_in_progress)
    assert panel is host._update_progress and panel.file_button.isEnabled() and panel.primary.isEnabled()
    apply.assert_not_called()
    if route == 'browser':
        assert opened.call_count == 1
        assert offer['asset_name'] in panel.message_label.text()
    else:
        assert choose.call_count == 1 and choose.call_args.args[0] is panel
    assert not host._update_temp_dir
    start = mock.Mock()
    monkeypatch.setattr(host, '_start_update_download', start)
    choose.return_value = ('/chosen/updated.zip', '')
    panel.file_button.click()
    start.assert_called_once_with(offer['asset_url'], offer['asset_name'], offer['latest_version'],
                                 offer['checksum_url'], '/chosen/updated.zip', offer['sha256'])


def test_update_check_failure_keeps_private_feed_details_out_of_localized_retry(window, app):
    window.show_settings()
    host = window.settings_window
    details = 'HTTPSConnectionPool: https://example.invalid/release-feed?key=' + 'private' * 40
    host._on_update_check_result(json.dumps({'status': 'error', 'error': details}))
    panel = host._update_progress
    messages = set()
    for lang in main.INTERFACE_LANGUAGE_BY_CODE:
        window.set_interface_language(lang)
        app.processEvents()
        label = panel.message_label
        message = label.text()
        assert message.strip() and 'GitHub' in message
        assert 'private' not in message and 'example.invalid' not in message
        assert label.heightForWidth(label.width()) <= label.height() + 1
        assert all(b.isEnabled() and b.isVisible() for b in (panel.primary, panel.browser_button, panel.secondary))
        messages.add(message)
    assert len(messages) == len(main.INTERFACE_LANGUAGE_BY_CODE)


def test_offline_import_explains_verification_and_never_uses_an_unverified_file(window, app, monkeypatch, tmp_path):
    window.show_settings()
    host = window.settings_window
    monkeypatch.setattr(host, '_start_update_download', install := mock.Mock())
    monkeypatch.setattr(host, '_check_latest_release_worker', lambda *args: None)
    host._start_update_check(local_file='/private/downloads/selected.zip')
    host._expire_update_check(host._check_generation)
    panel = host._update_progress
    assert not host._pending_update_file and not host._update_in_progress
    messages = set()
    for lang in main.INTERFACE_LANGUAGE_BY_CODE:
        window.set_interface_language(lang)
        app.processEvents()
        message = panel.message_label.text()
        assert message == settings_module.update_text(lang, 'verify_unavailable')
        assert 'private' not in message and 'SHA-256' in message
        assert panel.message_label.heightForWidth(panel.message_label.width()) <= panel.message_label.height() + 1
        assert all(b.isEnabled() and b.isVisible() for b in (panel.primary, panel.browser_button, panel.file_button))
        invalid = host._friendly_update_error('The downloaded file is not a valid Windows executable.', lang)
        assert invalid == host._friendly_update_error('checksum mismatch', lang)
        interrupted = host._friendly_update_error('connection timeout', lang)
        kept = host._friendly_update_error('launch failed', lang)
        assert len({message, invalid, interrupted, kept}) == 4
        messages.add(message)
        if lang in ('ru', 'ar'):
            assert panel.grab().save(str(tmp_path / f'{lang}-offline-file.png'))
    assert len(messages) == len(main.INTERFACE_LANGUAGE_BY_CODE)
    panel.primary.click()
    assert host._update_phase == 'checking' and not host._pending_update_file
    panel.secondary.click()
    install.assert_not_called()


def test_full_dialog_keeps_fallback_on_error_and_does_not_repeat_checks(window, offer, monkeypatch):
    window.show_settings()
    host = window.settings_window
    monkeypatch.setattr(host, '_check_latest_release_worker', lambda *args: None)
    with mock.patch.object(settings_module.sys, 'frozen', True, create=True):
        host.update_btn.click()
    panel = host._update_progress
    assert panel.isVisible() and panel.secondary.isVisible() and panel.secondary.isEnabled()
    check = mock.Mock()
    monkeypatch.setattr(host, '_start_update_check', check)
    panel.showMinimized()
    host._on_update_progress_text('checking')
    assert panel.isMinimized()
    host.update_btn.click()
    assert not panel.isMinimized() and host._update_progress is panel
    check.assert_not_called()
    with mock.patch('update_dialog.QtGui.QDesktopServices.openUrl', return_value=False) as browser:
        panel.browser_button.click()
        assert browser.call_args.args[0].toString().endswith('/releases/latest')
        assert '/releases/latest' in panel.message_label.text()
    host._on_update_check_result(json.dumps(offer))
    host._on_update_failed('checksum mismatch')
    assert panel.browser_button.isEnabled() and panel.file_button.isEnabled()
    with mock.patch.object(host, '_start_update_download') as download:
        panel.primary.click()
        assert download.call_args.args[-1] == offer['sha256']
    host._update_in_progress = True
    host._update_phase = 'restarting'
    host._show_update_progress('apply_wait')
    assert not panel.browser_button.isEnabled() and not panel.file_button.isEnabled()
    panel.reject()
    assert panel.isVisible() and not host._update_cancel_requested.is_set()
    host._update_in_progress = False
    panel.close()


def test_stalled_check_releases_ui_and_late_result_cannot_replace_local_install(window, offer, monkeypatch):
    window.show_settings()
    host = window.settings_window
    monkeypatch.setattr(host, '_check_latest_release_worker', lambda *args: None)
    monkeypatch.setattr(host, '_start_update_download', start := mock.Mock())
    host._start_update_check()
    panel = host._update_progress
    assert panel.isVisible() and panel.file_button.isVisible() and panel.browser_button.isEnabled()
    old = host._check_generation
    stop = host._check_stop
    panel.secondary.click()
    assert stop.is_set() and not host._update_in_progress
    panel.primary.click()
    check = host._check_generation
    assert check != old and host._update_phase == 'checking'
    host._on_update_check_result(json.dumps(dict(offer, generation=old)))
    assert host._update_phase == 'checking' and not host._update_offer
    host._expire_update_check(check)
    assert not host._update_in_progress and panel.file_button.isVisible()
    assert panel.primary.isEnabled() and panel.browser_button.isEnabled()
    package = '/downloads/' + offer['asset_name']
    monkeypatch.setattr(QtWidgets.QFileDialog, 'getOpenFileName', lambda *args: (package, ''))
    panel.file_button.click()
    assert host._pending_update_file == package
    host._on_update_check_result(json.dumps(dict(offer, generation=check)))
    start.assert_not_called()
    host._on_update_check_result(json.dumps(dict(offer, generation=host._check_generation)))
    start.assert_called_once_with(offer['asset_url'], offer['asset_name'], offer['latest_version'],
                                  offer['checksum_url'], package, offer['sha256'])
    assert host._pending_update_file is None


@pytest.mark.parametrize('local', [False, True])
@pytest.mark.parametrize('first_fails', [False, True])
def test_slow_public_check_uses_each_host_once_and_keeps_the_first_valid_offer(
        window, offer, monkeypatch, local, first_fails):
    window.show_settings()
    host = window.settings_window
    monkeypatch.delenv(settings_module.UPDATE_API_ENV, raising=False)
    calls = []
    monkeypatch.setattr(host, '_check_latest_release_worker', lambda *args: calls.append(args))
    monkeypatch.setattr(host, '_start_update_download', install := mock.Mock())
    host._start_update_check(local_file='verified.zip' if local else None)
    generation = host._check_generation
    wait_until(lambda: len(calls) == 1)
    failure = json.dumps(dict(status='error', generation=generation))
    if first_fails:
        host._on_update_check_result(failure)
        wait_until(lambda: len(calls) == 2)
    host._try_alternate_check(generation)
    wait_until(lambda: len(calls) == 2)
    if not first_fails:
        host._on_update_check_result(failure)
    assert host._update_in_progress and not host._check_stop.is_set()
    host._on_update_check_result(json.dumps(dict(offer, generation=generation)))
    assert host._check_stop.is_set() and host._update_offer == offer
    host._on_update_check_result(failure)
    host._try_alternate_check(generation)
    assert host._update_offer == offer and install.call_count == int(local)
    assert calls == [(generation, host._check_stop, local), (generation, host._check_stop, not local)]


@pytest.mark.parametrize('private', [True, False])
def test_only_public_check_retries_and_failure_releases_the_dialog(window, monkeypatch, private):
    window.show_settings()
    host = window.settings_window
    if private:
        monkeypatch.setenv(settings_module.UPDATE_API_ENV, 'https://updates.example.invalid/latest')
    else:
        monkeypatch.delenv(settings_module.UPDATE_API_ENV, raising=False)
    check = mock.Mock(side_effect=settings_module.requests.ConnectTimeout())
    monkeypatch.setattr(settings_module, '_check_desktop_update', check)
    host._start_update_check()
    wait_until(lambda: not host._update_in_progress)
    assert host._update_progress._state == 'check_failed'
    assert host._update_progress.primary.isEnabled()
    assert [call.kwargs['manifest_only'] for call in check.call_args_list] == ([False] if private else [False, True])
    assert all(not call.kwargs['fallback_on_error'] for call in check.call_args_list)


def test_cancelling_file_picker_during_check_cannot_start_an_install(window, monkeypatch):
    window.show_settings()
    host = window.settings_window
    monkeypatch.setattr(host, '_check_latest_release_worker', lambda *args: None)
    host._start_update_check()
    panel = host._update_progress
    def pick(*args):
        assert not host._update_in_progress and host._check_stop.is_set()
        return '', ''
    monkeypatch.setattr(QtWidgets.QFileDialog, 'getOpenFileName', pick)
    panel.file_button.click()
    assert not host._update_in_progress and panel.primary.isEnabled()
    assert not host._pending_update_file and panel.isVisible()


def test_automatic_offer_keeps_home_open_and_can_be_skipped(window, app, offer):
    window.show_main_screen()
    window._launch_update_offer = offer
    version = offer['latest_version']
    window._on_launch_update_found(version)
    app.processEvents()
    assert window.settings_window is None
    controller = window._cached_settings_window
    panel = controller._update_progress
    assert panel.isVisible() and panel.extra.isVisible()
    assert window._settings_for_update() is controller
    panel.extra.click()
    assert window.config['skipped_update_version'] == version
    window._on_launch_update_found(version)
    assert not panel.isVisible() and window.settings_window is None


def test_automatic_offer_in_shadow_shows_only_the_update_dialog(window, app, offer):
    window.minimize_to_tray(tray_available=True)
    window._launch_update_offer = offer
    with mock.patch.object(window, "show_window_from_tray", wraps=window.show_window_from_tray) as restore:
        window._on_launch_update_found(offer["latest_version"])
        app.processEvents()
        panel = window._cached_settings_window._update_progress
        assert panel.isVisible() and panel.extra.isVisible()
        assert not window.isVisible()
        restore.assert_not_called()
        panel.reject()
        app.processEvents()
        assert not window.isVisible()


def test_keyboard_browser_choice_opens_public_tag_for_a_custom_feed(window, offer, monkeypatch):
    name = offer['asset_name']
    asset = dict(name=name, browser_download_url='https://packages.example.invalid/' + name)
    checksum = dict(name=name + '.sha256', browser_download_url=asset['browser_download_url'] + '.sha256')
    offer = settings_module._desktop_release_offer(dict(tag_name='1.8.3', assets=[asset, checksum]),
        '1.8.2', pick_asset=lambda items: items[0] if items else None)
    window.show_settings()
    host = window.settings_window
    host._on_update_check_result(json.dumps(offer))
    panel = host._update_progress
    opened = mock.Mock(return_value=True)
    monkeypatch.setattr('update_dialog.QtGui.QDesktopServices.openUrl', opened)
    panel.browser_button.setFocus(QtCore.Qt.TabFocusReason)
    QTest.keyClick(panel.browser_button, QtCore.Qt.Key_Space)
    assert opened.call_args.args[0].toString() == settings_module.GITHUB_RELEASES_PAGE + 'tag/1.8.3'
    assert panel.file_button.isVisible() and not host._update_in_progress
    QTest.keyClick(panel, QtCore.Qt.Key_Escape)
    assert not panel.isVisible()


def test_large_download_progress_uses_64_bit_signals_without_repositioning(window, app, offer):
    window.show_settings()
    host = window.settings_window
    host._on_update_check_result(json.dumps(offer))
    panel = host._update_progress
    panel.move(panel.pos() + QtCore.QPoint(25, 16))
    QTest.qWait(20)
    position = panel.pos()
    host._update_in_progress = True
    host._update_phase = 'downloading'
    QtCore.QMetaObject.invokeMethod(host, '_on_update_download_progress', QtCore.Qt.QueuedConnection,
        QtCore.Q_ARG(str, 'stage_download'), QtCore.Q_ARG('qint64', 3 << 30), QtCore.Q_ARG('qint64', 5 << 30))
    app.processEvents()
    assert panel.progress_bar.isVisible() and panel.progress_bar.value() == 60
    assert '3072.0/5120.0 MiB (60%)' in panel.message_label.text()
    assert panel.pos() == position
    host._on_update_download_progress('stage_download', 1024, 0)
    assert panel.progress_bar.maximum() == 0 and '%' not in panel.message_label.text()
    host._update_in_progress = False


@pytest.mark.parametrize('theme', ['Темная', 'Светлая'])
def test_dialog_content_fits_in_both_themes_at_different_scales(window, app, offer, theme, appearance, tmp_path):
    if window.current_theme != theme:
        window.toggle_theme()
    window.show_settings()
    host = window.settings_window
    host._on_update_check_result(json.dumps(offer))
    panel = host._update_progress
    panel.set_skip(lambda: None)
    for lang in main.INTERFACE_LANGUAGE_BY_CODE:
        window.set_interface_language(lang)
        for percent in (80, 125, 200):
            appearance.set_window_percent(panel, percent)
            app.processEvents()
            assert panel.layoutDirection() == (QtCore.Qt.RightToLeft if lang == 'ar' else QtCore.Qt.LeftToRight)
            assert panel.primary.text() == settings_module.update_text(lang, 'in_app')
            controls = (panel.primary, panel.browser_button, panel.file_button, panel.extra, panel.secondary)
            visible = []
            for button in controls:
                assert button.isVisible() and button.isEnabled()
                rect = QtCore.QRect(button.mapTo(panel, QtCore.QPoint()), button.size())
                assert panel.rect().contains(rect), (lang, percent, rect, panel.size())
                assert button.fontMetrics().horizontalAdvance(button.text()) <= button.contentsRect().width(), (lang, percent, button.text())
                assert all(not rect.intersects(other) for other in visible), (lang, percent)
                visible.append(rect)
            assert panel.message_label.heightForWidth(panel.message_label.width()) <= panel.message_label.height() + 1
            if lang in ('ru', 'ar') and percent == 125:
                assert panel.grab().save(str(tmp_path / f'{lang}-offer.png'))
    host._update_in_progress = True
    host._update_phase = 'downloading'
    window.set_interface_language('ru')
    appearance.set_window_percent(panel, 100)
    host._on_update_download_progress('stage_download', 15 << 20, (209 << 20) + (1 << 19))
    app.processEvents()
    assert panel.grab().save(str(tmp_path / 'progress.png'))
    host._update_in_progress = False
