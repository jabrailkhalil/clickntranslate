"""Live QA must not label an untranslated provider response as a success."""
import pytest

from tools.functional_check import _translated_sample


@pytest.mark.parametrize('value', ['', 'Hello world, how are you today?', 'HTTP 200 OK'])
def test_live_translation_probe_rejects_an_empty_or_untranslated_result(value):
    with pytest.raises(AssertionError):
        _translated_sample(value)


def test_live_translation_probe_accepts_the_translated_sentence():
    assert _translated_sample('Привет, мир! Как твои дела?') == 'Привет, мир! Как твои дела?'


@pytest.mark.parametrize("mac", [False, True])
def test_offline_checks_use_the_current_document_and_update_routes(monkeypatch, mac):
    import posix_update
    import translater
    from tools import functional_check as checks

    monkeypatch.setattr(checks, "RESULTS", [])
    monkeypatch.setattr(checks.platform_support, "IS_WINDOWS", False)
    monkeypatch.setattr(checks.platform_support, "IS_MAC", mac)
    monkeypatch.setattr(checks.platform_support, "IS_LINUX", not mac)
    monkeypatch.setattr(posix_update, "update_target", lambda: None)
    monkeypatch.setattr(translater, "argos_runtime_available", lambda: False)
    checks.check_documents()
    checks.check_updates()
    assert not [row for row in checks.RESULTS if row[2] == checks.FAIL]
    passed = {name for _, name, status, _ in checks.RESULTS if status == checks.PASS}
    assert {"document translation pipeline", "POSIX update controls respect install ownership"} <= passed
