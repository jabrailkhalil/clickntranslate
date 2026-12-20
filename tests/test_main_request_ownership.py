"""Fresh typed requests own their UI, history and clipboard; no service traffic."""
import json
from queue import Queue
from threading import Event

import pytest
from PyQt5.QtTest import QTest

import main
from test_settings_profile_recovery import app, temporary_profile, write_profile
from test_ui_operations import wait_until


class _Reply:
    def __init__(self, source_text, source, target, engine, cancel, partial):
        self.route = (source_text, source, target, engine)
        self.cancel = cancel
        self.partial = partial
        self.instructions = Queue()
        self.returned = Event()

    def send(self, value):
        self.instructions.put(('return', value))

    def fail(self):
        self.instructions.put(('error', 'Synthetic provider timeout'))

    def stream(self, value):
        emitted = Event()
        self.instructions.put(('partial', (value, emitted)))
        assert emitted.wait(2), 'worker did not emit the test chunk'

    def run(self):
        try:
            while True:
                op, value = self.instructions.get(timeout=8)
                if op == 'return':
                    return value
                if op == 'error':
                    raise TimeoutError(value)
                chunk, emitted = value
                self.partial(chunk, 1, 2)
                emitted.set()
        finally:
            self.returned.set()


class _Provider:
    def __init__(self):
        self.jobs = Queue()
        self.active = []

    def translate(self, text, source, target, *, engine, cancel_callback, partial_callback=None, **options):
        job = _Reply(text, source, target, engine, cancel_callback, partial_callback)
        job.status = options.get('status_callback')
        self.active.append(job)
        self.jobs.put(job)
        return job.run()

    def next(self, route):
        job = self.jobs.get(timeout=2)
        assert job.route == route
        return job

    def stop(self):
        for job in self.active:
            if not job.returned.is_set():
                job.send('')
        for job in self.active:
            assert job.returned.wait(2)
        QTest.qWait(20)


@pytest.fixture
def editor(app, temporary_profile, monkeypatch):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config('en'), translator_engine='google',
                             main_translation_source_language='en', main_translation_target_language='fr',
                             copy_translated_text=True, copy_history=False, history=True))
    window = launch()
    window.show()
    provider = _Provider()
    history = []
    warnings = []
    original_save = main.save_translation_history

    def save(*args):
        history.append(args)
        original_save(*args)

    def clipboard(text):
        app.clipboard().setText(text)
        return True

    app.clipboard().setText('Unchanged clipboard')
    monkeypatch.setattr(main, 'save_translation_history', save)
    monkeypatch.setattr(main, '_resolve_translation_provider', lambda _window, engine, *_: engine)
    monkeypatch.setattr(main.platform_support, 'copy_text', clipboard)
    monkeypatch.setattr(main.QMessageBox, 'warning', lambda _parent, _title, text, *a, **k: warnings.append(text))
    monkeypatch.setattr(main.translater, 'translate_text', provider.translate)
    try:
        yield window, provider, history, warnings, path.with_name('translation_history.json')
    finally:
        provider.stop()
        app.clipboard().clear()


def _start(window, provider, text, target='fr', engine='google'):
    window.text_input.setPlainText(text)
    assert window.translate_button.isEnabled()
    window.translate_button.click()
    return provider.next((text, 'en', target, engine))


def _change_target(window, target):
    window.target_lang.setCurrentText(main.language_display_name(target, window.current_interface_language))
    assert window._configured_main_translation_pair() == ('en', target)


def _change_provider(window, engine):
    window.show_settings()
    settings = window.settings_window
    index = settings.translator_combo.findData(engine)
    assert index >= 0
    settings.translator_combo.setCurrentIndex(index)
    window.show_main_screen()
    assert main.get_cached_config()['translator_engine'].lower() == engine


def _finish(app, job, value):
    job.send(value)
    assert job.returned.wait(2)
    QTest.qWait(40)
    app.processEvents()


def _saved_records(path):
    if not path.exists():
        return []
    return [(v['original'], v['translated'], v['language'])
            for v in json.loads(path.read_text(encoding='utf-8'))]


def test_retry_after_a_provider_timeout_uses_the_same_valid_request(app, editor):
    window, provider, history, warnings, history_file = editor
    first = _start(window, provider, 'Ordinary sentence')
    first.fail()
    wait_until(app, window.translate_button.isEnabled)
    assert warnings == ['Synthetic provider timeout']
    assert history == [] and app.clipboard().text() == 'Unchanged clipboard'
    second = _start(window, provider, 'Ordinary sentence')
    _finish(app, second, 'Fresh French result')
    assert window.main_result_view.toPlainText() == 'Fresh French result'
    assert history == [('Ordinary sentence', 'Fresh French result', 'fr')]
    assert app.clipboard().text() == 'Fresh French result'
    wait_until(app, lambda: _saved_records(history_file) == history)


@pytest.mark.parametrize('change', ['target', 'source_language', 'provider', 'source_text', 'target_round_trip'])
def test_obsolete_reply_is_not_shown_saved_or_copied_after_the_composer_changes(app, editor, change):
    window, provider, history, warnings, history_file = editor
    first = _start(window, provider, 'Original sentence')
    first.stream('Shown while the draft is still current')
    wait_until(app, lambda: window.main_result_view.toPlainText() == 'Shown while the draft is still current')
    preview = window._open_main_result_window()
    try:
        if change in ('target', 'target_round_trip'):
            _change_target(window, 'de')
            if change == 'target_round_trip':
                _change_target(window, 'fr')
        elif change == 'source_language':
            window.source_lang.setCurrentText(main.language_display_name('es', window.current_interface_language))
            assert window._configured_main_translation_pair() == ('es', 'fr')
        elif change == 'provider':
            _change_provider(window, 'lingva')
        else:
            window.text_input.setPlainText('New draft')
        first.stream('Obsolete chunk')
        _finish(app, first, 'Obsolete final result')
        assert (window.main_result_view.toPlainText(), preview.text_edit.toPlainText(),
                history, app.clipboard().text(), _saved_records(history_file), warnings) == (
                    '', '', [], 'Unchanged clipboard', [], [])
        assert window.translate_button.isEnabled()
    finally:
        preview.close()


def test_superseding_main_request_does_not_cancel_an_independent_window(app, editor):
    window, provider, history, warnings, history_file = editor
    obsolete = _start(window, provider, 'Main original')
    manual = window.open_text_translation()
    manual.auto_copy = False
    manual.source_edit.setPlainText('Independent sentence')
    manual.translate_button.click()
    independent = provider.next(('Independent sentence', 'en', 'fr', 'google'))
    try:
        _change_target(window, 'de')
        revised = _start(window, provider, 'Main revised', target='de')
        assert obsolete.cancel() and not independent.cancel() and not revised.cancel()
        obsolete.fail()
        assert obsolete.returned.wait(2)
        QTest.qWait(40)
        assert warnings == [] and not window.translate_button.isEnabled()
        _finish(app, revised, 'Fresh German result')
        assert window.main_result_view.toPlainText() == 'Fresh German result'
        assert app.clipboard().text() == 'Fresh German result'
        _finish(app, independent, 'Independent French result')
        assert manual.text_edit.toPlainText() == 'Independent French result'
        assert app.clipboard().text() == 'Fresh German result'
        assert history == [('Main revised', 'Fresh German result', 'de'),
                           ('Independent sentence', 'Independent French result', 'fr')]
        wait_until(app, lambda: _saved_records(history_file) == history)
    finally:
        manual.close()


def test_completed_translation_remains_a_previous_result_after_language_change(app, editor):
    window, provider, history, warnings, _ = editor
    first = _start(window, provider, 'Previously completed')
    _finish(app, first, 'Earlier valid result')
    _change_target(window, 'de')
    assert window.main_result_view.toPlainText() == 'Earlier valid result'
    assert history == [('Previously completed', 'Earlier valid result', 'fr')]
    assert app.clipboard().text() == 'Earlier valid result' and warnings == []


def test_late_old_success_cannot_replace_the_newly_accepted_result(app, editor):
    window, provider, history, warnings, history_file = editor
    obsolete = _start(window, provider, 'Old input')
    _change_provider(window, 'lingva')
    current = _start(window, provider, 'New input', engine='lingva')
    _finish(app, current, 'Replacement provider result')
    obsolete.stream('Late chunk from previous provider')
    _finish(app, obsolete, 'Late success from previous provider')
    assert window.main_result_view.toPlainText() == 'Replacement provider result'
    assert app.clipboard().text() == 'Replacement provider result'
    assert history == [('New input', 'Replacement provider result', 'fr')]
    assert warnings == [] and window.translate_button.isEnabled()
    wait_until(app, lambda: _saved_records(history_file) == history)


def test_discarding_an_in_progress_preview_restores_the_prior_accepted_result(app, editor):
    window, provider, history, warnings, _ = editor
    accepted = _start(window, provider, 'Saved before the next request')
    _finish(app, accepted, 'Original accepted translation')
    ongoing = _start(window, provider, 'Draft still in flight')
    ongoing.stream('New preview only')
    wait_until(app, lambda: window.main_result_view.toPlainText() == 'New preview only')
    _change_target(window, 'de')
    assert window.main_result_view.toPlainText() == 'Original accepted translation'
    _finish(app, ongoing, 'Late completed result')
    assert window.main_result_view.toPlainText() == 'Original accepted translation'
    assert app.clipboard().text() == 'Original accepted translation'
    assert history == [('Saved before the next request', 'Original accepted translation', 'fr')]
    assert warnings == []


def test_opening_settings_does_not_cancel_an_unchanged_request(app, editor):
    window, provider, history, warnings, _ = editor
    response = _start(window, provider, 'Same draft')
    window.show_settings()
    assert not response.cancel()
    _finish(app, response, 'Valid translation received in settings')
    window.show_main_screen()
    assert window.main_result_view.toPlainText() == 'Valid translation received in settings'
    assert app.clipboard().text() == 'Valid translation received in settings'
    assert history == [('Same draft', 'Valid translation received in settings', 'fr')]
    assert warnings == []


def test_approved_package_work_can_finish_without_publishing_its_obsolete_text(app, editor, monkeypatch):
    window, provider, history, warnings, _ = editor
    window._set_translation_provider('argos')
    monkeypatch.setattr(main.translater, 'argos_installed_translation_pairs_fast', lambda: set())
    monkeypatch.setattr(window, '_confirm_argos_package_install', lambda _pair: True)
    job = _start(window, provider, 'Input attached to an approved install', engine='argos')
    assert window._argos_install_required and callable(job.status)
    job.status('Installing')
    wait_until(app, lambda: not window._argos_cancel_enabled)
    _change_target(window, 'de')
    assert window._main_translation_running and not job.cancel()
    _finish(app, job, 'Reply for the previous pair')
    assert not window._main_translation_running and window.translate_button.isEnabled()
    assert window.main_result_view.toPlainText() == ''
    assert history == [] and app.clipboard().text() == 'Unchanged clipboard'
    assert warnings == []
