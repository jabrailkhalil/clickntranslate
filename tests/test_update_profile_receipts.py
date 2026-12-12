"""Migration evidence must fail when an actual history entry or preference is lost."""
import json
from pathlib import Path

import pytest


@pytest.mark.parametrize('damage', ('reordered', 'empty', 'changed', 'preference'))
def test_transition_receipt_checks_contents_including_order_and_unicode(tmp_path, monkeypatch, damage):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'tools'))
    import qa_update_transition as transition
    data = tmp_path / 'Профиль'
    data.mkdir()
    histories = transition.seed_histories(data)
    prefs = dict(interface_language='ru', ui_scale_percent=160, theme='Светлая', autostart=False,
                 audit_marker='Обновление')
    config = data / 'config.json'
    config.write_text(json.dumps(prefs), encoding='utf-8')
    transition.verify_profile(data, prefs, histories)
    translation = data / 'translation_history.json'
    if damage == 'reordered':
        translation.write_text(json.dumps(list(reversed(histories[translation.name]))), encoding='utf-8')
    elif damage == 'empty':
        (data / 'copy_history.json').write_text('[]', encoding='utf-8')
    elif damage == 'changed':
        rows = json.loads(translation.read_text(encoding='utf-8'))
        rows[0]['original'] = rows[0]['original'].replace('لَ', 'لِ')
        translation.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    else:
        config.write_text(json.dumps(dict(prefs, ui_scale_percent=100)), encoding='utf-8')
    with pytest.raises(RuntimeError, match='Preference changed|History contents'):
        transition.verify_profile(data, prefs, histories)


@pytest.mark.parametrize('broken', (None, '1.8.2', '1.8.3'))
def test_each_public_baseline_is_independently_pinned(tmp_path, monkeypatch, broken):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'tools'))
    import qa_windows_candidate_transition as windows
    monkeypatch.setattr(windows, 'release', lambda version: {'version': version})

    def receive(info, name, directory):
        version = info['version']
        assert name == f'Click-n-Translate-{version}-windows-portable-x64.zip'
        return directory / name, 'wrong' if version == broken else windows.BASELINES[version]

    monkeypatch.setattr(windows, 'download', receive)
    if broken:
        with pytest.raises(RuntimeError, match='baseline changed'):
            windows._baselines(tmp_path)
    else:
        archives = windows._baselines(tmp_path)
        assert archives.keys() >= {'1.8.2', '1.8.3'}
        assert len(set(archives.values())) == len(archives)


def test_all_update_cases_have_distinct_filesystem_slugs(monkeypatch):
    import re
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'tools'))
    import qa_windows_candidate_transition as windows
    cases = {windows._case_name(version, scenario) for version in windows.BASELINES
             for scenario in ('upgrade', 'rollback')}
    assert len(cases) == 2 * len(windows.BASELINES)
    assert all(re.fullmatch('[a-z0-9-]+', slug) for slug in cases)
