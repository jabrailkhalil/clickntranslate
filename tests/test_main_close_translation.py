"""Closing to the tray and exiting have different translation lifetimes."""
import threading
from unittest import mock

import pytest
from PyQt5.QtTest import QTest

import main
from test_desktop_ux import app, window


@pytest.mark.parametrize('tray,backend_error', [(False, False), (False, True), (True, False)])
def test_close_only_cancels_main_translation_when_leaving_the_application(
        app, window, monkeypatch, tray, backend_error):
    entered, release = threading.Event(), threading.Event()
    cancelled = []

    def translate(*_args, cancel_callback, **_kwargs):
        entered.set()
        if not release.wait(4):
            raise TimeoutError('Test did not release its synthetic translator')
        cancelled.append(cancel_callback())
        if backend_error:
            raise TimeoutError('Synthetic translation timed out')
        return 'Synthetic translation'

    monkeypatch.setattr(main, '_resolve_translation_provider', lambda _owner, engine, *_: engine)
    monkeypatch.setattr(main.translater, 'translate_text', translate)
    monkeypatch.setattr(main, 'get_cached_config', lambda: dict(
        main.DEFAULT_CONFIG, translator_engine='Google', copy_translated_text=True))
    monkeypatch.setattr(window, 'has_tray', lambda: tray)
    window.text_input.setPlainText('Synthetic input')
    try:
        with (mock.patch('ocr_readiness.SERVICE.shutdown') as shutdown,
              mock.patch('mode_coordinator.stop_active_mode'),
              mock.patch.object(main, 'save_translation_history') as history,
              mock.patch.object(main, 'copy_result_text') as copy,
              mock.patch.object(main.QMessageBox, 'warning') as warning):
            window.translate_button.click()
            assert entered.wait(3)
            # Run the production close path, with only native teardown stubbed.
            with mock.patch.object(window, '_background_services', True):
                window.close_button.click()
            assert not window.isVisible()
            assert window.force_quit is not tray
            release.set()
            for _ in range(150):
                if not window._main_translation_running:
                    break
                QTest.qWait(20)
            assert not window._main_translation_running
            if tray:
                shutdown.assert_not_called()
                window.show()
                assert window.main_result_view.toPlainText() == 'Synthetic translation'
                history.assert_called_once()
                copy.assert_called_once()
            else:
                shutdown.assert_called_once()
                assert window.main_result_view.toPlainText() == ''
                history.assert_not_called()
                copy.assert_not_called()
            warning.assert_not_called()
            assert cancelled == [not tray]
    finally:
        release.set()
