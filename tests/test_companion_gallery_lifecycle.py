"""Portable companion gallery across profile reloads, moves and failed writes."""
import json
from pathlib import Path
import shutil
from unittest import mock

import pytest
from PyQt5 import QtGui

import companion_images as gallery
import main
import portable_paths
from assistant_art import load_custom_art
from assistant_settings import assistant_preferences
from test_desktop_ux import app, window


_SAVE = main.DarkThemeApp.save_config


def _picture(path, color):
    image = QtGui.QImage(48, 36, QtGui.QImage.Format_ARGB32)
    image.fill(QtGui.QColor(color))
    assert image.save(str(path))
    return path


@pytest.mark.parametrize('saved_as', ['reference', 'absolute', 'other-drive'])
def test_restart_then_move_uses_only_the_copy_in_the_active_install(window, tmp_path, monkeypatch, saved_as):
    source = _picture(tmp_path / '山.png', 'blue')
    first = Path(gallery.import_image(source))
    reference = gallery.image_reference(first)
    stored = {'reference': reference, 'absolute': str(first),
              'other-drive': 'Y:\\previous\\' + reference.replace('/', '\\')}[saved_as]
    profile = tmp_path / 'test-settings.json'
    monkeypatch.setattr(main, 'get_data_file', lambda _name: str(profile))
    window.config.update(desktop_assistant_appearance='custom', desktop_assistant_image=stored)
    _SAVE(window)
    window.load_config()
    _SAVE(window)
    assert json.loads(profile.read_text(encoding='utf-8'))['desktop_assistant_image'] == reference

    moved = tmp_path / 'second-install'
    shutil.copytree(gallery.gallery_dir(), moved / 'data' / 'companion-images')
    monkeypatch.setattr(portable_paths, 'portable_base_dir', lambda: str(moved))
    window.load_config()
    current = Path(assistant_preferences(window.config)['desktop_assistant_image'])
    assert current == gallery.gallery_dir() / first.name
    assert current.read_bytes() == source.read_bytes()
    window.show_assistant_settings()
    page = window.settings_window.settings_assistant_page
    assert page.image_combo.count() == 1
    page.remove_image.click()
    assert not current.exists() and first.exists() and source.exists()


def test_external_legacy_image_stays_external(window, tmp_path):
    source = _picture(tmp_path / 'ordinary.png', 'blue')
    merged, _ = main.merge_config_defaults({'desktop_assistant_image': str(source)})
    assert merged['desktop_assistant_image'] == str(source)
    gallery.remove_image(str(source))
    assert source.is_file()


@pytest.mark.parametrize('cancel', [True, False])
def test_missing_old_reference_can_be_replaced_from_a_builtin_appearance(window, tmp_path, cancel):
    original = tmp_path / 'lost.png'
    replacement = _picture(tmp_path / 'replacement.png', 'blue')
    window.config.update(desktop_assistant_appearance='portrait', desktop_assistant_image=str(original))
    window.show_assistant_settings()
    page = window.settings_window.settings_assistant_page
    with (mock.patch.object(main.QFileDialog, 'getOpenFileName',
                            return_value=('' if cancel else str(replacement), '')) as choose,
          mock.patch('styled_dialogs.StyledMessageBox.warning')):
        page.mode_combo.setCurrentIndex(page.mode_combo.findData('custom'))
    choose.assert_called_once()
    assert page.mode_combo.currentData() == ('portrait' if cancel else 'custom')
    if not cancel:
        assert Path(page.image_combo.currentData()).read_bytes() == replacement.read_bytes()


def test_reimport_does_not_reuse_or_overwrite_a_damaged_copy(window, tmp_path):
    source = _picture(tmp_path / 'image.png', 'red')
    first = Path(gallery.import_image(source))
    first.write_bytes(b'changed after import')
    second = Path(gallery.import_image(source))
    assert second.read_bytes() == source.read_bytes()
    assert first.read_bytes() == b'changed after import'
    assert not load_custom_art(second).isNull()
    assert gallery.import_image(source) == str(second)


def test_removing_an_image_skips_a_damaged_fallback(window, tmp_path):
    damaged, usable, active = sorted(
        Path(gallery.import_image(_picture(tmp_path / f'{color}.png', color)))
        for color in ('orange', 'red', 'green')
    )
    damaged.write_bytes(b'bad image')
    window.config.update(desktop_assistant_appearance='custom', desktop_assistant_image=gallery.image_reference(active))
    window.show_assistant_settings()
    page = window.settings_window.settings_assistant_page
    page.remove_image.click()
    assert page.image_combo.currentData() == str(usable)
    assert not active.exists() and damaged.exists()


def test_locked_file_keeps_the_current_selection(window, tmp_path):
    first = Path(gallery.import_image(_picture(tmp_path / 'first.png', 'blue')))
    gallery.import_image(_picture(tmp_path / 'second.png', 'red'))
    reference = gallery.image_reference(first)
    window.config.update(desktop_assistant_appearance='custom', desktop_assistant_image=reference)
    window.show_assistant_settings()
    page = window.settings_window.settings_assistant_page
    with (mock.patch('styled_dialogs.StyledMessageBox.warning') as warning,
          mock.patch.object(gallery, 'remove_image', side_effect=PermissionError('Locked in test'))):
        page.remove_image.click()
    warning.assert_called_once()
    assert page.image_combo.currentData() == str(first)
    assert window.config['desktop_assistant_image'] == reference
    assert first.is_file()


@pytest.mark.parametrize('action', ['add', 'remove'])
def test_failed_settings_write_keeps_previous_selection_and_files(window, tmp_path, action):
    source = _picture(tmp_path / 'first.png', 'red')
    other = _picture(tmp_path / 'second.png', 'blue')
    first = Path(gallery.import_image(source))
    reference = gallery.image_reference(first)
    window.config.update(desktop_assistant_appearance='custom', desktop_assistant_image=reference)
    window.show_assistant_settings()
    page = window.settings_window.settings_assistant_page
    with (mock.patch.object(window, 'save_config', side_effect=PermissionError("read-only profile")),
          mock.patch.object(main.QFileDialog, 'getOpenFileName', return_value=(str(other), '')),
          mock.patch('styled_dialogs.StyledMessageBox.warning') as warning):
        if action == 'add':
            page._choose_custom_image()
        else:
            page._remove_saved_image()
    warning.assert_called_once()
    assert first.read_bytes() == source.read_bytes()
    assert window.config['desktop_assistant_image'] == reference
    assert window.config['desktop_assistant_appearance'] == 'custom'
    assert page.image_combo.currentData() == str(first)


def test_gallery_enumeration_failure_does_not_break_settings(window, tmp_path, monkeypatch):
    first = Path(gallery.import_image(_picture(tmp_path / 'first.png', 'blue')))
    window.config.update(desktop_assistant_appearance='custom', desktop_assistant_image=gallery.image_reference(first))
    window.show_assistant_settings()
    page = window.settings_window.settings_assistant_page
    directory = gallery.gallery_dir()
    iterdir = Path.iterdir

    def blocked(path):
        if path == directory:
            raise PermissionError("test volume unavailable")
        return iterdir(path)

    monkeypatch.setattr(Path, 'iterdir', blocked)
    page.refresh()
    assert page.image_combo.currentData() == str(first)


def test_deletion_never_removes_unrelated_files_inside_the_gallery(window):
    directory = gallery.gallery_dir()
    directory.mkdir(parents=True, exist_ok=True)
    notes = directory / 'notes.txt'
    notes.write_text('keep', encoding='utf-8')
    gallery.remove_image('data/companion-images/notes.txt')
    assert notes.read_text(encoding='utf-8') == 'keep'
