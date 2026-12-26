"""New installs, reset and language selection share the 1.8 defaults."""
import copy
import os

import pytest

import main
from capture_regions import memory_control_modes


@pytest.mark.parametrize('name', ['config.json', 'settings.json', 'copy_history.json', 'translation_history.json'])
def test_first_launch_preserves_a_file_published_by_another_writer(tmp_path, monkeypatch, name):
    monkeypatch.setattr(main, 'get_portable_dir', lambda: str(tmp_path))
    data = tmp_path / 'data'
    data.mkdir()
    target = data / name
    published = (b'[{"text":"first saved record"}]' if 'history' in name
                 else b'{"interface_language":"ar","theme":"custom"}')
    exists = os.path.exists

    def concurrent_publication(path):
        if os.fspath(path) == str(target) and not exists(path):
            target.write_bytes(published)
            return False
        return exists(path)

    monkeypatch.setattr(os.path, 'exists', concurrent_publication)
    if 'history' in name:
        main.ensure_data_dir_and_files()
    else:
        assert main.get_data_file(name) == str(target)
    assert target.read_bytes() == published
    assert not any(p.name.startswith('.cnt-save-') or p.stem.endswith('_2') for p in data.iterdir())


def test_failed_default_serialization_leaves_the_file_available_for_a_retry(tmp_path):
    target = tmp_path / 'settings.json'
    with pytest.raises(TypeError):
        main.ensure_json_file(target, {'valid': 1, 'unsupported': object()})
    assert not list(tmp_path.iterdir())
    main.ensure_json_file(target, {'saved': True})
    assert main.json.loads(target.read_bytes()) == {'saved': True}


FACTORY_FLAGS = {
    'history': True, 'copy_history': True,
    'autostart': False, 'start_minimized': False,
    'button_tooltips_enabled': True, 'update_check_on_launch': True,
    'copy_translated_text': False, 'replace_selection_select_all': False,
    'restore_clipboard_after_selection': False,
    'close_result_window_on_outside_click': True, 'ocr_join_paragraphs': True,
    'keep_visible_on_ocr': False, 'freeze_screen_on_ocr': False,
    'dim_screen_during_ocr': False, 'notifications': False,
    'remember_copy_area': False, 'remember_translate_area': False,
    'game_pause_when_inactive': True, 'game_show_toolbar': True,
    'game_manual_output': False, 'game_remember_template': False,
    'desktop_assistant_enabled': False, 'main_assistant_visible': True,
    'desktop_assistant_reactions': True, 'desktop_assistant_topmost': True,
}


@pytest.mark.parametrize('language', main.INTERFACE_LANGUAGE_BY_CODE)
def test_fresh_settings_translate_into_interface_language(language):
    config = main.fresh_config(language)
    assert config['theme'] == 'Светлая'
    assert config['main_assistant_visible'] is True
    assert config['desktop_assistant_enabled'] is False
    assert config['button_tooltips_enabled'] is True
    for key, expected in FACTORY_FLAGS.items():
        assert config[key] is expected, (language, key)
    assert not memory_control_modes(config)
    assert config['game_capture_interval_ms'] == 850
    assert config['auto_translate_enabled'] is False
    assert config['auto_translate_delay_ms'] == 600
    assert config['game_overlay_opacity'] == 88
    assert config['update_check_on_launch'] is True
    for source, target in main.TRANSLATION_PAIR_KEYS:
        assert config[target] == language
        assert config[source] != language
    for key in ('copy_hotkey', 'translate_hotkey', 'fullscreen_translate_hotkey',
                'translate_selection_hotkey', 'translate_replace_selection_hotkey',
                'game_translate_hotkey', 'toggle_window_hotkey'):
        assert config[key] == main.DEFAULT_CONFIG[key] and config[key]


def test_welcome_language_choice_updates_untouched_pairs_only():
    config = main.fresh_config()
    config.update(main_translation_source_language='de', main_translation_target_language='fr')
    main.follow_default_translation_language(config, 'ru')
    assert (config['main_translation_source_language'], config['main_translation_target_language']) == ('de', 'fr')
    for source, target in main.TRANSLATION_PAIR_KEYS[1:]:
        assert (config[source], config[target]) == ('en', 'ru')
    main.follow_default_translation_language(config, 'zh')
    assert config['main_translation_target_language'] == 'fr'
    assert config['ocr_translate_target_language'] == 'zh'


def test_existing_choices_survive_upgrade_and_interface_switch():
    old = dict(main.DEFAULT_CONFIG, theme='Темная', notifications=True,
               main_assistant_visible=False, button_tooltips_enabled=False,
               update_check_on_launch=False)
    old.pop('translation_defaults_language')
    migrated, _ = main.merge_config_defaults(old)
    main.follow_default_translation_language(migrated, 'de')
    for key, value in old.items():
        assert migrated[key] == value


@pytest.mark.parametrize('value', [False, True])
def test_explicit_flags_survive_upgrade_and_language_switch(value):
    # Test both choices, especially old explicit OFF values for newly ON defaults.
    saved = {key: value for key in FACTORY_FLAGS}
    saved['interface_language'] = 'ar'
    migrated, _ = main.merge_config_defaults(saved)
    main.follow_default_translation_language(migrated, 'pt')
    for key in FACTORY_FLAGS:
        assert migrated[key] is value, key


def test_missing_flags_and_reset_use_factory_defaults_without_area_opt_in():
    upgraded, _ = main.merge_config_defaults({'interface_language': 'it'})
    reset = main.fresh_config('it')
    for config in (upgraded, reset):
        for key, expected in FACTORY_FLAGS.items():
            assert config[key] is expected, key
        assert not memory_control_modes(config)
    # Legacy opt-in must not be lost when the new per-mode key is absent.
    upgraded, _ = main.merge_config_defaults({'remember_translate_area': True})
    assert memory_control_modes(upgraded) == ('translate',)


@pytest.mark.parametrize('language', main.INTERFACE_LANGUAGE_BY_CODE)
def test_missing_pairs_use_saved_interface_language(language):
    config, _ = main.merge_config_defaults({'interface_language': language})
    for source, target in main.TRANSLATION_PAIR_KEYS:
        assert config[target] == language
        assert config[source] != language


def test_fresh_config_does_not_mutate_shared_defaults():
    original = dict(main.DEFAULT_CONFIG)
    config, _ = main.merge_config_defaults({})
    main.follow_default_translation_language(config, 'ru')
    assert main.DEFAULT_CONFIG == original


@pytest.mark.parametrize('factory', ['fresh', 'merge'])
@pytest.mark.parametrize('setting', ['api_providers', 'desktop_assistant_actions'])
def test_factory_config_keeps_mutable_settings_independent(monkeypatch, factory, setting):
    # Keep a failing regression from poisoning the constants used by later
    # tests. Exercise the factory with the application's actual default values.
    defaults = copy.deepcopy(main.DEFAULT_CONFIG)
    monkeypatch.setattr(main, 'DEFAULT_CONFIG', copy.deepcopy(defaults))
    config = main.fresh_config('ru') if factory == 'fresh' else main.merge_config_defaults({})[0]
    other = main.fresh_config('ar')

    if setting == 'api_providers':
        config[setting]['openai'] = {'model': 'local test preference'}
    else:
        config[setting].clear()

    assert config[setting] != defaults[setting]
    assert main.DEFAULT_CONFIG == defaults
    assert other[setting] == defaults[setting]
    reset = main.fresh_config('de')
    assert reset[setting] == defaults[setting]


@pytest.mark.parametrize('language', main.INTERFACE_LANGUAGE_BY_CODE)
def test_intro_lists_localized_features_without_a_version_label(language):
    text = main.welcome_text(language)
    assert main.APP_VERSION not in str(text)
    assert '000' not in str(text)
    assert len(text['features']) == 5
    assert all(point.strip() and len(point) < 100 for point in text['features'])
    assert len(text['body']) < 190
    assert set(main.startup_news_text(language)) == {'window', 'title', 'intro', 'continue'}
