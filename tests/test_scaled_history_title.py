"""Theme changes on a rescaled history screen keep its heading legible."""
import pytest
from PyQt5 import QtGui
from test_history_paging import luminance, settle
from test_settings_profile_recovery import app, temporary_profile, write_profile
import main
import json
from PyQt5 import QtCore
import settings_window
from ui_scaling import MainWindowScaleController


@pytest.mark.parametrize('kind', ['copy_history', 'history'])
def test_scaled_history_title_matches_new_theme(app, temporary_profile, kind, monkeypatch):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config('en'), theme='Светлая', main_assistant_visible=False))
    monkeypatch.setattr(MainWindowScaleController, 'available_geometry', lambda *_: QtCore.QRect(0, 0, 2560, 1440))
    owner = launch()
    owner.show()
    owner.show_settings()
    settings = owner.settings_window
    data = path.with_name('test-history.json')
    data.write_text(json.dumps([dict(text='Sample', original='Sample', translated='Exemple')]), encoding='utf8')
    reader = settings_window.get_data_file
    monkeypatch.setattr(settings_window, 'get_data_file',
                        lambda name: str(data) if name.endswith('_history.json') else reader(name))
    getattr(settings, 'show_' + kind + '_view')()
    settle(app)
    owner.set_ui_scale_percent(103)
    owner.set_interface_language('ru')
    for _ in range(2):
        owner.toggle_theme()
        settle(app)
        title = settings.secondary_title_label
        assert title.isVisible() and title.text()
        ink = title.palette().color(QtGui.QPalette.WindowText)
        surface = settings.secondary_view_shell.grab().toImage().pixelColor(5, 5)
        low, high = sorted((luminance(ink), luminance(surface)))
        assert (high + .05) / (low + .05) >= 4.5
