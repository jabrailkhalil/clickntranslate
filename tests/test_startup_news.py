import os
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5 import QtCore, QtWidgets

import main


_APP = None


def _app():
    global _APP
    _APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return _APP


@pytest.fixture(autouse=True)
def cleanup_news_windows():
    yield
    app = QtWidgets.QApplication.instance()
    if app is not None:
        for window in app.topLevelWidgets():
            if isinstance(window, _NewsOwner):
                window.close()
                window.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        app.processEvents()


class _NewsOwner(QtWidgets.QWidget):
    _maybe_show_startup_news = main.DarkThemeApp._maybe_show_startup_news

    def __init__(self, seen_id="", seen_version="", language="ru"):
        super().__init__()
        self.current_interface_language = language
        self.current_theme = "Темная"
        self.config = {
            "last_seen_startup_news_id": seen_id,
            "last_seen_startup_news_version": seen_version,
        }
        self._startup_news_dialog = None
        self.saved = 0
        self.guide_checks = 0

    def save_config(self):
        self.saved += 1

    def _maybe_start_first_run_guide(self):
        self.guide_checks += 1


def test_startup_news_is_localized_and_explains_user_benefits():
    from html import escape
    for language in main.INTERFACE_LANGUAGE_BY_CODE:
        text = main.startup_news_text(language)
        assert 'changes' not in text and 'promise' not in text
        assert main.APP_VERSION not in str(text)
        assert len(text['intro']) < 190
        assert text["continue"]
        assert '000' not in str(text)
        html = main.startup_news_html(language)
        assert main.APP_VERSION not in html
        assert escape(text["title"]) in html
        assert escape(text['intro']) in html
        assert html.count('<li>') == 5
        assert all(escape(point) in html for point in main.welcome_text(language)['features'])


def test_news_describes_current_controls_in_every_language():
    import radial_text
    for language in main.INTERFACE_LANGUAGE_BY_CODE:
        features = main.welcome_text(language)['features']
        assert radial_text.radial_text(language, 'title').casefold() in features[0].casefold()
        assert 'GitHub' in features[-1]


def test_an_updated_welcome_honours_a_previous_opt_out():
    app = _app()
    owner = _NewsOwner(seen_id='past-announcement')
    owner.config['show_update_info'] = False
    owner._maybe_show_startup_news()
    app.processEvents()
    assert owner._startup_news_dialog is None
    assert owner.saved == 0
    owner.close()


def test_startup_news_escapes_localized_content(monkeypatch):
    monkeypatch.setitem(main.STARTUP_NEWS_TEXT['en'], 'intro', '<img src=x>')
    html = main.startup_news_html('en')
    assert '<img' not in html
    assert '&lt;img src=x&gt;' in html


def test_legacy_news_callers_cannot_add_a_version_to_the_ui():
    assert main.startup_news_text('en', version='9.9.9') == main.startup_news_text('en')
    assert main.startup_news_html('ru', '9.9.9') == main.startup_news_html('ru')


def test_startup_news_is_shown_once_per_announcement_and_remembered():
    app = _app()
    owner = _NewsOwner()
    owner.show()

    owner._maybe_show_startup_news()
    app.processEvents()

    dialog = owner._startup_news_dialog
    assert dialog is not None
    assert dialog.isVisible()
    assert isinstance(dialog, main.WelcomeDialog)
    assert dialog.windowTitle() == main.welcome_text('ru')['window']
    assert all(main.APP_VERSION not in label.text() for label in dialog.findChildren(QtWidgets.QLabel))
    assert dialog.findChild(QtWidgets.QLabel, 'welcomeBody').text() == main.welcome_text('ru')['body']
    assert not dialog.telegram_btn.icon().isNull()
    assert not dialog.github_btn.icon().isNull()

    dialog.accept()
    app.processEvents()
    assert owner.config["last_seen_startup_news_id"] == main.STARTUP_NEWS_ID
    assert owner.config["last_seen_startup_news_version"] == main.APP_VERSION
    assert owner.saved == 1
    assert owner._startup_news_dialog is None

    owner._maybe_show_startup_news()
    app.processEvents()
    assert owner._startup_news_dialog is None
    assert owner.saved == 1
    owner.close()


def test_acknowledged_announcement_never_opens_again():
    _app()
    owner = _NewsOwner(seen_id=main.STARTUP_NEWS_ID, seen_version="old-version")
    owner._maybe_show_startup_news()
    assert owner._startup_news_dialog is None
    assert owner.saved == 0
    owner.close()


def test_same_version_does_not_hide_a_new_announcement_id():
    app = _app()
    owner = _NewsOwner(seen_id="previous-announcement", seen_version=main.APP_VERSION)

    owner._maybe_show_startup_news()
    app.processEvents()

    assert owner._startup_news_dialog is not None
    owner._startup_news_dialog.reject()
    app.processEvents()
    owner.close()


def test_dialog_uses_the_current_application_interface_language():
    app = _app()
    for language in ("en", "ru", "es", "de", "fr", "zh"):
        owner = _NewsOwner(language=language)
        owner._maybe_show_startup_news()
        app.processEvents()
        dialog = owner._startup_news_dialog
        text = main.welcome_text(language)
        assert dialog.findChild(QtWidgets.QLabel, 'welcomeTitle').text() == text['title']
        assert dialog.windowTitle() == text['window']
        dialog.reject()
        app.processEvents()
        owner.close()


def test_announcement_preserves_hidden_welcome_and_can_start_setup(monkeypatch):
    app = _app()
    owner = _NewsOwner()
    owner.config.update(show_update_info=False, first_run_guide_completed=True,
                        first_run_guide_pending=False)
    owner._maybe_show_startup_news()
    app.processEvents()
    dialog = owner._startup_news_dialog
    assert dialog.checkbox.isChecked()
    urls = []
    monkeypatch.setattr(main.webbrowser, 'open', urls.append)
    dialog.github_btn.click()
    assert urls == ['https://github.com/jabrailkhalil/clickntranslate']
    dialog.guide_btn.click()
    app.processEvents()
    assert owner.config['show_update_info'] is False
    assert owner.config['first_run_guide_completed'] is False
    assert owner.config['first_run_guide_pending'] is True
    assert owner._startup_news_dialog is None
    owner.close()


def test_skipping_announcement_keeps_completed_setup():
    app = _app()
    owner = _NewsOwner()
    owner.config.update(show_update_info=False, first_run_guide_completed=True,
                        first_run_guide_pending=False)
    owner._maybe_show_startup_news()
    app.processEvents()
    owner._startup_news_dialog.skip_btn.click()
    app.processEvents()
    assert owner.config['show_update_info'] is False
    assert owner.config['first_run_guide_completed'] is True
    assert owner.config['first_run_guide_pending'] is False
    owner.close()
