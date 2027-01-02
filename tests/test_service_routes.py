import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import component_catalog
import component_trust
import service_routes as routes
import translater
from test_translation_chunks import isolated_translation
from test_translation_reconnection import _reply
from test_translation_transport_details import transport


@pytest.fixture(autouse=True)
def reset(monkeypatch):
    monkeypatch.setattr(routes, '_routes', routes._BUILTIN)


def config(**extra):
    return dict({'schema': 1, 'expires': int(routes.time.time())+600,
                 'google': 'dictionary', 'lingva': ['plausibility']}, **extra)


@pytest.mark.parametrize('bad', [
    None, {}, 'https://other.invalid', [], config(schema=True), config(schema=2),
    config(headers={}), config(google='other'), config(google=['gtx']), config(expires=2**80),
    config(expires=1), config(expires='2099-12-01'), config(lingva=[]), config(lingva=[{}]),
    config(lingva=['vercel', 'vercel']), config(lingva=['https://other.invalid']),
])
def test_bad_parameters_cannot_change_network_destination(bad):
    routes.apply_verified(config())
    routes.apply_verified(bad)
    assert routes.current() == routes._BUILTIN


def test_policy_is_short_lived_on_clock_changes(monkeypatch):
    routes.apply_verified(config(expires=int(routes.time.time())+2*86400))
    assert routes.current().google == 'dictionary'
    now = routes.time.monotonic()
    monkeypatch.setattr(routes, 'time', SimpleNamespace(time=lambda: 0, monotonic=lambda: now+86401))
    assert routes.current() == routes._BUILTIN


def test_catalog_is_only_installed_after_the_official_verified_refresh(tmp_path, monkeypatch):
    target = tmp_path / 'catalog.json'
    target.write_text(json.dumps(dict(schema=1, revision=10, artifacts={}, bundles=[],
                                      public_services=config())), 'utf8')
    reader = Mock()
    reader.get_targetinfo.return_value = SimpleNamespace(length=target.stat().st_size)
    reader.find_cached_target.return_value = target
    monkeypatch.setattr(component_trust, 'PortableUpdater', lambda *args, **kw: reader)
    component_catalog.parse_catalog(target.read_bytes())
    component_catalog.trusted_catalog(tmp_path, bootstrap=b'other')
    component_catalog.trusted_catalog(tmp_path, metadata_url='https://other.invalid')
    assert routes.current() is routes._BUILTIN
    reader.refresh.side_effect = ValueError('bad signature')
    with pytest.raises(component_catalog.ComponentError):
        component_catalog.trusted_catalog(tmp_path)
    assert routes.current() is routes._BUILTIN
    reader.refresh.side_effect = None
    component_catalog.trusted_catalog(tmp_path)
    assert reader.get_targetinfo.call_args.args == ('catalog.json',)
    assert routes.current().google == 'dictionary'
    assert translater._lingva_public_instances() == ('https://translate.plausibility.cloud',)
    reader.download_target.assert_not_called()


def test_dictionary_uses_only_existing_google_route(transport):
    routes.apply_verified(config())
    transport.respond = lambda req: _reply(200, ['Привет'])
    rejected = {}
    assert translater._google_translate_chunk('Hello','en','ru', rejected=rejected) == 'Привет'
    assert not rejected
    assert len(transport.sent) == 1
    assert transport.sent[0].url.startswith('https://clients5.google.com/translate_a/t?')
