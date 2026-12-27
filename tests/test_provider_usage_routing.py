"""Usage selection is independent for text/OCR and never reads real credentials."""
from pathlib import Path
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

import api_providers
import main
import platform_support
import provider_secrets
import settings_window
from provider_settings import show_provider_settings, routing_text
from test_desktop_ux import app, window
from test_window_appearance import appearance


@pytest.fixture
def page(window, app, monkeypatch):
    monkeypatch.setattr(settings_window.SettingsWindow, '_find_available_tesseract_exe',
                        lambda _settings: 'qa-tesseract')
    window.config.update(translator_engine='Google', ocr_engine=platform_support.default_ocr_engine(), api_providers={})
    window.show_settings()
    with (mock.patch.object(provider_secrets, 'get_key', return_value='qa-only-key'),
          mock.patch.object(provider_secrets, 'set_key', return_value=True) as store,
          mock.patch.object(settings_window.OcrLanguageManagerDialog, '_start_runtime_probe'),
          mock.patch.object(settings_window.OcrLanguageManagerDialog, '_start_argos_catalog_refresh')):
        editor = show_provider_settings(window.settings_window, 'gemini')
        editor.model.setText('qa-model')
        yield editor, window, store
        window.settings_window._language_manager_dialog.close()
        app.processEvents()


@pytest.mark.parametrize('usage,translator,ocr', [('text', 'gemini', platform_support.default_ocr_engine()),
                                               ('ocr', 'Google', 'Gemini API'),
                                               ('direct', 'gemini', 'Gemini API')])
def test_save_and_select_changes_only_the_requested_engines(page, usage, translator, ocr):
    editor, owner, store = page
    editor.usage.setCurrentIndex(editor.usage.findData(usage))
    editor.use.click()
    assert owner.config['translator_engine'] == translator
    assert owner.config['ocr_engine'] == ocr
    assert editor.settings.translator_combo.currentData() == translator.lower()
    assert editor.settings.ocr_engine_combo.currentData() == ocr
    assert owner.config['api_providers']['gemini']['vision'] == (usage != 'text')
    assert owner.config['api_providers']['gemini']['direct'] == (usage == 'direct')
    if usage == 'ocr':
        assert routing_text(editor.lang, 4) in editor.status.text()


@pytest.mark.parametrize('usage', ('text', 'ocr', 'direct'))
def test_save_without_selection_keeps_both_engine_choices(page, usage):
    editor, owner, store = page
    before = (owner.config['translator_engine'], owner.config['ocr_engine'])
    editor.usage.setCurrentIndex(editor.usage.findData(usage))
    editor.key.setText('qa-draft-key')
    assert editor.save_profile()
    assert (owner.config['translator_engine'], owner.config['ocr_engine']) == before
    assert 'qa-draft-key' not in repr(owner.config)
    store.assert_called_once_with('gemini', api_providers.BY_KEY['gemini'].url, 'qa-draft-key')


def test_disabling_images_for_the_active_ocr_service_is_blocked_before_any_write(page):
    editor, owner, store = page
    owner.config['ocr_engine'] = 'Gemini API'
    owner.config['api_providers'] = {'gemini': {'url': api_providers.BY_KEY['gemini'].url,
                                               'model': 'old-vision-model', 'vision': True, 'direct': False}}
    original = dict(owner.config['api_providers']['gemini'])
    editor.usage.setCurrentIndex(editor.usage.findData('ocr'))
    editor.usage.setCurrentIndex(editor.usage.findData('text'))
    editor.key.setText('must-not-store')
    assert routing_text(editor.lang, 6) in editor.routing_label.text()
    assert not editor.save_profile()
    assert editor.status.text() == routing_text(editor.lang, 6)
    assert owner.config['api_providers']['gemini'] == original
    assert owner.config['ocr_engine'] == 'Gemini API'
    assert owner.config['translator_engine'] == 'Google'
    store.assert_not_called()


def test_invalid_connection_does_not_change_the_active_engines(page):
    editor, owner, store = page
    editor.usage.setCurrentIndex(editor.usage.findData('ocr'))
    with mock.patch.object(api_providers, 'validate', side_effect=api_providers.ProviderError('Add an API key')):
        editor.use.click()
    assert owner.config['translator_engine'] == 'Google'
    assert owner.config['ocr_engine'] == platform_support.default_ocr_engine()


@pytest.mark.parametrize('locale', tuple(main.INTERFACE_LANGUAGE_BY_CODE))
def test_connection_errors_name_the_current_engine_center_and_api_tab(locale):
    from engine_center import text as center_text

    direction = '←' if locale == 'ar' else '→'
    destination = f"{center_text(locale, 'title')} {direction} API"
    for error in ('unavailable service', 'Add an API key', 'Set the model', 'Enable image input'):
        assert destination in api_providers.display_error(api_providers.ProviderError(error), locale)


@pytest.mark.parametrize('theme', ('Темная', 'Светлая'))
def test_key_placeholder_keeps_its_readable_colour_when_the_dialog_rescales(appearance, page, app, theme):
    from PyQt5.QtGui import QColor, QPalette
    from classic_style import classic_palette

    editor, owner, _ = page
    owner.current_theme = theme
    editor.apply_theme()
    appearance.refresh(160, theme)
    appearance.apply(owner.settings_window._language_manager_dialog)
    app.processEvents()

    def luminance(colour):
        rgb = colour.getRgbF()[:3]
        channels = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
        return sum(v * weight for v, weight in zip(channels, (.2126, .7152, .0722)))

    background = QColor(classic_palette(theme != 'Светлая')['field'])
    for field in (editor.address, editor.key, editor.model):
        foreground = field.palette().color(QPalette.PlaceholderText)
        assert foreground.alpha() == 255
        lo, hi = sorted((luminance(background), luminance(foreground)))
        assert (hi + .05) / (lo + .05) >= 4.5


def test_preview_updates_from_model_and_usage_without_saving_or_using_the_key(page):
    editor, owner, store = page
    before = dict(owner.config)
    editor.key.setText('never-display-this')
    editor.model.setText('<model & test>')
    editor.usage.setCurrentIndex(editor.usage.findData('ocr'))
    assert '<model & test>' in editor.routing_label.text()
    assert 'Google' in editor.routing_label.text()
    assert editor.routing_label.textFormat() == QtCore.Qt.PlainText
    assert 'never-display-this' not in editor.routing_label.text()
    assert 'never-display-this' not in editor.routing_label.toolTip()
    assert '&lt;model' in editor.routing_label.toolTip()
    assert owner.config == before
    store.assert_not_called()


def test_opencode_import_is_a_masked_draft_until_saved(page, app, monkeypatch):
    import yandex_cloud
    editor, owner, store = page
    fake_key = 'AQVN' + 'x' * 36
    fake_uri = 'gpt://' + 'b' * 20 + '/qwen3.6-35b-a3b/latest'
    load = mock.Mock(return_value=(fake_key, fake_uri))
    monkeypatch.setattr(yandex_cloud, 'import_opencode', load)
    provider_secrets.get_key.side_effect = lambda name, url: fake_key if store.called else ''
    assert editor.import_opencode.isHidden()
    editor.service.setCurrentIndex(editor.service.findData('yandex-cloud'))
    app.processEvents()
    assert editor.import_opencode.isVisible()
    assert editor.address.isReadOnly()
    load.assert_not_called()
    editor.import_opencode.click()
    assert editor.key.echoMode() == QtWidgets.QLineEdit.Password
    assert editor.key.text() == fake_key and editor.model.text() == fake_uri
    assert fake_key not in editor.status.text()
    assert owner.config['api_providers'] == {}
    store.assert_not_called()
    editor.service.setCurrentIndex(editor.service.findData('openai'))
    assert editor.import_opencode.isHidden() and not editor.key.text()
    editor.service.setCurrentIndex(editor.service.findData('yandex-cloud'))
    load.assert_called_once()
    editor.usage.setCurrentIndex(editor.usage.findData('direct'))
    editor.use.click()
    store.assert_called_once_with('yandex-cloud', yandex_cloud.ENDPOINT, fake_key)
    assert editor.key.text() == ''
    assert fake_key not in str(owner.config)
    assert owner.config['translator_engine'] == 'yandex-cloud'
    assert owner.config['ocr_engine'] == 'Yandex Cloud API'
    assert editor.settings.translator_combo.currentData() == 'yandex-cloud'
    assert editor.settings.ocr_engine_combo.currentText() == 'Yandex Cloud API'


def test_opencode_missing_or_bad_key_does_not_change_connection(page, monkeypatch):
    import yandex_cloud
    editor, owner, store = page
    editor.service.setCurrentIndex(editor.service.findData('yandex-cloud'))
    editor.model.setText('a' * 20)
    editor.key.setText('bad')
    monkeypatch.setattr(yandex_cloud, 'import_opencode', lambda: None)
    editor.import_opencode.click()
    assert 'OpenCode' in editor.status.text()
    assert editor.model.text() == 'a' * 20 and editor.key.text() == 'bad'
    assert not editor.save_profile()
    assert owner.config['api_providers'] == {}
    store.assert_not_called()


@pytest.mark.parametrize('locale', tuple(main.INTERFACE_LANGUAGE_BY_CODE))
@pytest.mark.parametrize('dark', (True, False))
def test_routing_preview_is_localized_and_fits_the_existing_api_page(window, app, locale, dark):
    window.set_interface_language(locale)
    window.current_theme = 'Темная' if dark else 'Светлая'
    window.show_settings()
    with (mock.patch.object(provider_secrets, 'get_key', return_value=''),
          mock.patch.object(settings_window.OcrLanguageManagerDialog, '_start_runtime_probe'),
          mock.patch.object(settings_window.OcrLanguageManagerDialog, '_start_argos_catalog_refresh')):
        editor = show_provider_settings(window.settings_window, 'gemini')
        editor.model.setText('qa-vision-model')
        editor.usage.setCurrentIndex(editor.usage.findData('ocr'))
        for _ in range(3):
            app.processEvents()
        assert routing_text(locale, 0) in editor.routing_label.text()
        if locale != 'en':
            assert routing_text(locale, 0) != routing_text('en', 0)
        assert editor.routing_label.isVisible()
        assert editor.routing_label.height() >= editor.routing_label.heightForWidth(editor.routing_label.width())
        assert editor.scroll.horizontalScrollBar().maximum() == 0
        for control in (editor.service, editor.address, editor.model, editor.usage, editor.save, editor.use):
            assert control.isVisible()
            assert editor.rect().contains(QtCore.QRect(control.mapTo(editor, QtCore.QPoint()), control.size()))
        if locale in ('ru', 'ar'):
            folder = Path('.tmp/provider-routing-images')
            folder.mkdir(parents=True, exist_ok=True)
            assert window.settings_window._language_manager_dialog.grab().save(str(folder/f'{locale}-{dark}.png'))
        window.settings_window._language_manager_dialog.close()


def test_cloud_model_choice_keeps_folder_and_only_saves_on_explicit_selection(page, app, monkeypatch):
    from PyQt5.QtTest import QTest
    import yandex_cloud
    editor, owner, store = page
    prefix = 'gpt://' + 'b' * 20 + '/'
    key = 'AQVN' + 'x' * 36
    monkeypatch.setattr(yandex_cloud, 'import_opencode', lambda: (key, prefix + 'deepseek-v4.1-flash/latest'))
    assert editor.cloud_model.isHidden()
    editor.service.setCurrentIndex(editor.service.findData('yandex-cloud'))
    app.processEvents()
    presets = editor.cloud_model
    assert presets.isVisible() and not presets.isEnabled()
    editor.import_opencode.click()
    assert presets.isEnabled() and presets.currentText() == 'DeepSeek V4.1 Flash'
    editor.usage.setCurrentIndex(editor.usage.findData('direct'))
    presets.showPopup()
    app.processEvents()
    assert presets.view().isVisible()
    QTest.keyClick(presets.view(), QtCore.Qt.Key_Down)
    QTest.keyClick(presets.view(), QtCore.Qt.Key_Return)
    app.processEvents()
    assert not presets.view().isVisible()
    assert editor.model.text() == prefix + 'qwen4-35b-a3b/latest'
    assert 'qwen4-35b-a3b' in editor.routing_label.text()
    assert editor.key.text() == key
    assert owner.config['api_providers'] == {}
    store.assert_not_called()
    editor.model.setText(prefix + 'custom/rc')
    assert presets.currentIndex() == -1
    editor.service.setCurrentIndex(editor.service.findData('openai'))
    assert presets.isHidden() and not editor.key.text()
    editor.service.setCurrentIndex(editor.service.findData('yandex-cloud'))
    assert editor.model.text() == prefix + 'custom/rc'
    presets.setCurrentIndex(presets.findData('glm-5.4/latest'))
    editor.use.click()
    assert owner.config['api_providers']['yandex-cloud']['model'] == prefix + 'glm-5.4/latest'
    store.assert_called_once_with('yandex-cloud', yandex_cloud.ENDPOINT, key)


@pytest.mark.parametrize('locale', tuple(main.INTERFACE_LANGUAGE_BY_CODE))
@pytest.mark.parametrize('dark', [False, True])
def test_cloud_model_row_fits_in_translated_dialog(window, app, locale, dark):
    window.set_interface_language(locale)
    window.current_theme = 'Темная' if dark else 'Светлая'
    window.show_settings()
    with (mock.patch.object(provider_secrets, 'get_key', return_value=''),
          mock.patch.object(settings_window.OcrLanguageManagerDialog, '_start_runtime_probe'),
          mock.patch.object(settings_window.OcrLanguageManagerDialog, '_start_argos_catalog_refresh')):
        editor = show_provider_settings(window.settings_window, 'yandex-cloud')
        editor.model.setText('gpt://' + 'a' * 20 + '/deepseek-v4.1-flash/latest')
        editor.usage.setCurrentIndex(editor.usage.findData('direct'))
        dialog = window.settings_window._language_manager_dialog
        try:
            for _ in range(3):
                app.processEvents()
            choice = editor.cloud_model
            assert choice.isVisible() and choice.isEnabled()
            assert choice.toolTip() and choice.accessibleName()
            assert choice.currentText() == 'DeepSeek V4.1 Flash'
            assert editor.model.width() >= 160
            assert editor.scroll.horizontalScrollBar().maximum() == 0
            assert choice.width() == editor.model.width() == editor.usage.width()
            assert editor.model.geometry().bottom() < choice.geometry().top() < editor.usage.geometry().top()
            assert not editor.model.geometry().intersects(choice.geometry())
            assert editor.routing_label.height() >= editor.routing_label.heightForWidth(editor.routing_label.width())
            for field in (editor.model, choice, editor.import_opencode, editor.usage, editor.save, editor.use):
                assert editor.rect().contains(QtCore.QRect(field.mapTo(editor, QtCore.QPoint()), field.size()))
            if locale in ('ru', 'ar', 'en'):
                folder = Path('.tmp/provider-routing-images')
                folder.mkdir(parents=True, exist_ok=True)
                assert dialog.grab().save(str(folder/f'model-{locale}-{dark}.png'))
                choice.showPopup()
                app.processEvents()
                assert choice.view().isVisible()
                assert choice.view().window().grab().save(str(folder/f'model-menu-{locale}-{dark}.png'))
                choice.hidePopup()
            assert not choice.elided_value_tooltip()
        finally:
            dialog.close()


def test_cloud_model_draft_survives_language_scale_and_mouse_selection(appearance, page, app):
    from PyQt5.QtTest import QTest
    editor, owner, store = page
    editor.service.setCurrentIndex(editor.service.findData('yandex-cloud'))
    prefix = 'gpt://' + 'b' * 20 + '/'
    editor.model.setText(prefix + 'deepseek-v4.1-flash/latest')
    editor.usage.setCurrentIndex(editor.usage.findData('ocr'))
    editor.key.setText('test-only-draft')
    for locale, percent in [('ru', 137), ('ar', 81), ('en', 160)]:
        owner.set_interface_language(locale)
        app.processEvents()
        dialog = owner.settings_window._language_manager_dialog
        appearance.refresh(percent)
        appearance.apply(dialog)
        for _ in range(3):
            app.processEvents()
        editor = dialog.api_page
        choice = editor.cloud_model
        assert editor.lang == locale and choice.isVisible() and choice.isEnabled()
        assert editor.model.text() == prefix + 'deepseek-v4.1-flash/latest'
        assert editor.key.text() == 'test-only-draft' and editor.key.echoMode() == QtWidgets.QLineEdit.Password
        assert editor.usage.currentData() == 'ocr'
        assert not choice.elided_value_tooltip()
        assert editor.scroll.horizontalScrollBar().maximum() == 0
        assert editor.scroll.verticalScrollBar().maximum() == 0
        assert choice.geometry().bottom() < editor.usage.geometry().top()
        assert 'URI' in choice.toolTip() and 'URI' in choice.accessibleDescription()
        assert abs(choice.height() - editor.model.height()) <= 1
        folder = Path('.tmp/provider-routing-images')
        folder.mkdir(parents=True, exist_ok=True)
        assert dialog.grab().save(str(folder/f'model-scale-{locale}.png'))
    QTest.mouseClick(choice, QtCore.Qt.LeftButton)
    app.processEvents()
    view = choice.view()
    assert view.isVisible()
    index = view.model().index(choice.findData('glm-5.4/latest'), 0)
    view.scrollTo(index)
    app.processEvents()
    row = view.visualRect(index)
    assert view.viewport().rect().contains(row.center()), (view.viewport().rect(), row, view.window().geometry())
    assert view.indexAt(row.center()).row() == index.row()
    point = row.center()
    # Send the real hover transition from field to row without moving the system cursor.
    move = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(point),
                             QtCore.QPointF(view.viewport().mapToGlobal(point)), QtCore.Qt.NoButton,
                             QtCore.Qt.NoButton, QtCore.Qt.NoModifier)
    app.sendEvent(view.viewport(), move)
    QTest.mouseClick(view.viewport(), QtCore.Qt.LeftButton, pos=point)
    app.processEvents()
    assert not view.isVisible() and editor.model.text() == prefix + 'glm-5.4/latest'
    assert owner.config['api_providers'] == {}
    store.assert_not_called()
