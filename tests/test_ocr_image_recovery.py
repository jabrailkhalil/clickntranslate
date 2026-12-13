"""Exercise image OCR remediation in the same main window, offline."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from PyQt5 import QtCore, QtGui
from PyQt5.QtTest import QTest

import image_input
import main
import ocr
from settings_window import OcrLanguageManagerDialog
from test_desktop_ux import window, app
from test_image_input import finish


@pytest.fixture(scope='module')
def local_tesseract():
    if not sys.platform.startswith('linux'):
        pytest.skip('local Linux Tesseract integration')
    command = shutil.which('tesseract')
    if command is None:
        pytest.skip('system Tesseract unavailable')
    env = os.environ.copy()
    env.pop('TESSDATA_PREFIX', None)
    answer = subprocess.run([command, '--list-langs'], env=env, text=True, capture_output=True,
                            check=True, timeout=10).stdout.splitlines()
    data = Path(answer[0].split('"')[1]) if answer and '"' in answer[0] else None
    if data is None or 'eng' not in answer[1:] or not (data / 'eng.traineddata').is_file():
        pytest.skip('local English Tesseract training data unavailable')
    return command, data


@pytest.fixture
def missing_english(tmp_path, monkeypatch, local_tesseract):
    command, valid = local_tesseract
    # Model installation lives in the test profile; prevent normal distro
    # discovery from rescuing the intentionally language-less test machine.
    portable = tmp_path / 'ocr' / 'tessdata'
    portable.mkdir(parents=True)
    (portable / 'configs').mkdir()
    if (valid / 'configs' / 'tsv').is_file():
        shutil.copyfile(valid / 'configs' / 'tsv', portable / 'configs' / 'tsv')
    else:
        (portable / 'configs' / 'tsv').write_text('tessedit_create_tsv 1\n', encoding='ascii')
    monkeypatch.setenv('TESSDATA_PREFIX', str(portable))
    monkeypatch.setenv('CLICKNTRANSLATE_COMPONENTS_DIR', str(tmp_path / 'components'))
    monkeypatch.setattr(ocr, '_system_tessdata_dirs', lambda: [])
    monkeypatch.setattr(ocr.ScreenCaptureOverlay, '_tesseract_cmd_cache', command)
    return portable, valid


def make_image(tmp_path):
    picture = QtGui.QImage(800, 230, QtGui.QImage.Format_RGB32)
    picture.fill(QtCore.Qt.white)
    painter = QtGui.QPainter(picture)
    try:
        font = QtGui.QFont('DejaVu Sans')
        font.setPixelSize(54)
        painter.setFont(font)
        painter.setPen(QtCore.Qt.black)
        painter.drawText(55, 100, 'LOCAL OCR TEST')
    finally:
        painter.end()
    path = tmp_path / 'ordinary image.png'
    assert picture.save(str(path))
    return path


def submit(window, app, monkeypatch, tmp_path, locale, source):
    if window.current_interface_language != locale:
        window.set_interface_language(locale)
    window.config['ocr_engine'] = 'Tesseract'
    assert window.config['interface_language'] == locale
    window.source_lang.setCurrentText(main.language_display_name(source, locale))
    window.target_lang.setCurrentText(main.language_display_name('es', locale))
    assert main.language_code_from_name(window.source_lang.currentText(), locale) == source
    assert main.language_code_from_name(window.target_lang.currentText(), locale) == 'es'
    path = make_image(tmp_path)
    monkeypatch.setattr(main.QFileDialog, 'getOpenFileName', lambda *_args, **_kwargs: (str(path), ''))
    notices, translated = [], []
    original_exec = main.QMessageBox.exec_

    def observe_dialog(dialog):
        def close_warning():
            button = dialog.button(main.QMessageBox.Ok)
            visible = dialog.isVisible() and button is not None and button.isVisible() and button.isEnabled()
            notices.append((dialog.windowTitle(), dialog.text(), visible))
            if visible:
                QTest.mouseClick(button, QtCore.Qt.LeftButton)
            if dialog.isVisible():
                dialog.done(main.QMessageBox.Ok)

        QtCore.QTimer.singleShot(0, close_warning)
        return original_exec(dialog)

    monkeypatch.setattr(main.QMessageBox, 'exec_', observe_dialog)
    monkeypatch.setattr(window, '_start_main_translation', lambda text, *codes: translated.append((text, *codes)))

    def click():
        app.processEvents()
        assert window.main_image_button.isVisible() and window.main_image_button.isEnabled()
        previous_notices, previous_success = len(notices), len(translated)
        QTest.mouseClick(window.main_image_button, QtCore.Qt.LeftButton)
        finish(app, lambda: len(notices) > previous_notices or len(translated) > previous_success)
        assert not window._image_importer.busy
        assert not window.text_input.isReadOnly()
        assert window.source_lang.isEnabled() and window.target_lang.isEnabled()

    return click, notices, translated


@pytest.mark.parametrize('locale', ['en', 'ru'])
@pytest.mark.parametrize('damage', ['missing', 'empty'])
def test_explicit_ocr_language_failure_explains_how_to_retry(window, app, tmp_path, monkeypatch,
                                                           missing_english, damage, locale):
    portable, valid = missing_english
    model = portable / 'eng.traineddata'
    if damage == 'empty':
        model.touch()
    window.text_input.setPlainText('A draft not created by this image')
    click, notices, translated = submit(window, app, monkeypatch, tmp_path, locale, 'en')
    click()
    (title, body, can_dismiss), = notices
    assert can_dismiss
    print(f'explicit {locale} {damage}: {title}: {body}')
    assert window.text_input.toPlainText() == 'A draft not created by this image'
    assert not translated
    shutil.copyfile(valid / model.name, model)
    click()
    print(f'retry {locale} {damage}: {translated!r}')
    assert window.text_input.toPlainText() == 'LOCAL OCR TEST'
    assert [entry[:3] for entry in translated] == [('LOCAL OCR TEST', 'en', 'es')]
    assert len(notices) == 1
    assert ocr.ocr_ui_text(locale, 'install_languages_first') in body
    assert main.language_display_name('en', locale) in body


@pytest.mark.parametrize('damage', ['missing', 'empty'])
def test_auto_ocr_can_recover_after_adding_the_local_model(window, app, tmp_path, monkeypatch,
                                                        missing_english, damage):
    portable, valid = missing_english
    model = portable / 'eng.traineddata'
    if damage == 'empty':
        model.touch()
    click, notices, translated = submit(window, app, monkeypatch, tmp_path, 'en', 'auto')
    click()
    (_, body, can_dismiss), = notices
    assert can_dismiss
    print(f'auto {damage}: {body}')
    assert not translated
    shutil.copyfile(valid / model.name, model)
    click()
    assert [entry[:3] for entry in translated] == [('LOCAL OCR TEST', 'auto', 'es')]
    assert len(notices) == 1
    assert ocr.ocr_ui_text('en', 'install_languages_first') in body


def test_empty_local_file_does_not_shadow_the_valid_distro_model(window, app, tmp_path, monkeypatch,
                                                                 missing_english):
    portable, valid = missing_english
    empty = portable / 'eng.traineddata'
    empty.touch()
    monkeypatch.setattr(ocr, '_system_tessdata_dirs', lambda: [str(valid)])
    click, notices, translated = submit(window, app, monkeypatch, tmp_path, 'en', 'en')
    click()
    print(f'fallback: notices={notices!r}, recognized={translated!r}')
    assert [entry[:3] for entry in translated] == [('LOCAL OCR TEST', 'en', 'es')]
    assert not notices
    assert empty.stat().st_size == 0


def test_no_phantom_installed_language_before_same_session_repair(window, app, monkeypatch, missing_english):
    portable, valid = missing_english
    model = portable / 'eng.traineddata'
    model.touch()
    # Inspect the real package sheet and prevent unrelated background probes.
    monkeypatch.setattr(OcrLanguageManagerDialog, '_start_runtime_probe', lambda *_args: None)
    monkeypatch.setattr(OcrLanguageManagerDialog, '_start_argos_catalog_refresh', lambda *_args: None)
    window.show_settings()
    settings = window.settings_window

    def snapshot():
        settings.show_ocr_language_manager()
        dialog = settings._language_manager_dialog
        table = dialog.tesseract_table
        dialog.tabs.setCurrentWidget(dialog.ocr_section_page)
        dialog.ocr_tabs.setCurrentWidget(table.parentWidget())
        app.processEvents()
        assert dialog.isVisible() and table.isVisible()
        row = next(row for row in range(table.rowCount())
                   if table.item(row, 0).data(QtCore.Qt.UserRole) == 'en')
        checkbox = table.item(row, 0)
        result = checkbox.checkState() == QtCore.Qt.Checked, bool(checkbox.flags() & QtCore.Qt.ItemIsUserCheckable)
        dialog.close()
        return result

    availability_before = ocr.installed_ocr_language_codes(engine='Tesseract', config=window.config)
    status_before = snapshot()
    shutil.copyfile(valid / model.name, model)
    availability_after = ocr.installed_ocr_language_codes(engine='Tesseract', config=window.config)
    status_after = snapshot()
    print(f'package across repair: {availability_before!r}/{status_before} -> {availability_after!r}/{status_after}')
    assert 'en' not in availability_before and status_before == (False, True)
    assert 'en' in availability_after and status_after == (True, False)


@pytest.mark.parametrize('locale', sorted(image_input.TEXT))
def test_positioned_missing_tesseract_language_has_a_localized_message(app, monkeypatch, locale):
    monkeypatch.setattr(ocr.ScreenCaptureOverlay, 'get_tesseract_cmd', lambda: 'tesseract')
    monkeypatch.setattr(ocr, '_configure_installed_tesseract_data', lambda *_args: '')
    picture = QtGui.QImage(20, 20, QtGui.QImage.Format_RGB32)
    picture.fill(QtCore.Qt.white)
    config = {'interface_language': locale, 'ocr_engine': 'Tesseract'}
    with pytest.raises(RuntimeError) as error:
        image_input.recognize_image(picture, config, 'en', 'es', lambda: False)
    summary, guidance = str(error.value).split('\n\n')
    assert 'Tesseract' in summary and main.language_display_name('en', locale) in summary
    assert guidance == ocr.ocr_ui_text(locale, 'install_languages_first')


def test_positioned_unrelated_tesseract_error_is_not_treated_as_missing_language(app, monkeypatch):
    def raise_ocr_error(*_args, **_kwargs):
        raise RuntimeError('The local worker stopped unexpectedly')

    monkeypatch.setattr(ocr, '_recognize_image_layout', raise_ocr_error)
    picture = QtGui.QImage(20, 20, QtGui.QImage.Format_RGB32)
    picture.fill(QtCore.Qt.white)
    with pytest.raises(RuntimeError, match='^The local worker stopped unexpectedly$'):
        image_input.recognize_image(picture, {'ocr_engine': 'Tesseract'}, 'en', 'es', lambda: False)
