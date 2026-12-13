"""A failed API call must not force a download or trust an unrelated release."""
import io
from unittest import mock

import pytest
import requests

import posix_update
import settings_window as settings


ROOT = settings.GITHUB_RELEASES_PAGE
CHECKSUM = ROOT + 'download/v1.8.3/SHA256SUMS.txt'
CDN = 'https://release-assets.githubusercontent.com/github-production-release-asset/example'
ZIP = 'Click-n-Translate-1.8.3-macos-arm64.zip'
LINE = 'a' * 64 + '  ' + ZIP + '\n'


def response(location=None, data=''):
    reply = requests.Response()
    reply.raw = io.BytesIO(data.encode())
    reply.status_code = 302 if location else 200
    if location:
        reply.headers['Location'] = location
    return reply


@pytest.fixture
def github(monkeypatch):
    monkeypatch.delenv(settings.UPDATE_API_ENV, raising=False)
    monkeypatch.setenv(settings.UPDATE_TOKEN_ENV, 'private')
    get = mock.Mock()
    monkeypatch.setattr(requests, 'get', get)
    return get


@pytest.mark.parametrize('failure', [requests.Timeout, requests.ConnectionError, requests.HTTPError])
def test_api_failure_uses_only_the_official_small_manifest_and_normal_asset_picker(github, failure):
    data = LINE.replace('arm64', 'x86_64') + LINE + LINE.replace('zip', 'dmg')
    github.side_effect = [failure(), response(CHECKSUM), response(CDN), response(data=data)]
    offer = settings._check_desktop_update('1.8.2', pick_asset=lambda rows: posix_update.pick_asset(rows, 'macos', 'arm64'))
    assert offer['asset_name'] == ZIP and offer['latest_version'] == '1.8.3'
    assert offer['sha256'] == 'a' * 64 and offer['checksum_url'] == CHECKSUM
    assert offer['browser_url'] == offer['asset_url'] == ROOT + 'download/v1.8.3/' + ZIP
    assert [c.args[0] for c in github.call_args_list] == [
        settings.GITHUB_LATEST_RELEASE_API, ROOT + 'latest/download/SHA256SUMS.txt', CHECKSUM, CDN]
    for call in github.call_args_list[1:]:
        assert not call.kwargs['allow_redirects'] and 'Authorization' not in call.kwargs.get('headers', {})


@pytest.mark.parametrize('first,second', [
    (CHECKSUM.replace('v1.8.3', 'beta'), None),
    (CHECKSUM.replace('/jabrailkhalil/', '/other/'), None),
    (CHECKSUM, 'http://release-assets.githubusercontent.com/file'),
    (CHECKSUM, CDN.replace('.com/', '.com.example.org/')),
    (CHECKSUM, 'https://user@objects.githubusercontent.com/'),
])
def test_rejects_unexpected_redirect_before_following_it(github, first, second):
    github.side_effect = [requests.Timeout(), response(first), response(second)]
    with pytest.raises(ValueError):
        settings._check_desktop_update('1.8.2')
    assert github.call_count == (3 if second else 2)


@pytest.mark.parametrize('data', [
    LINE * 2, LINE.replace('1.8.3', '1.8.4'), LINE.replace(ZIP, '../' + ZIP), LINE[1:],
    LINE + '\n' * 65536, '<html>Sign in</html>',
], ids=['duplicate', 'wrong-tag', 'path', 'short-digest', 'oversized', 'login-page'])
def test_bad_manifest_never_offers_an_update(github, data):
    github.side_effect = [requests.Timeout(), response(CHECKSUM), response(data=data)]
    with pytest.raises(ValueError):
        settings._check_desktop_update('1.8.2')


def test_local_file_avoids_api_and_requires_fresh_published_digest(github):
    github.side_effect = [response(CHECKSUM), response(data=LINE)]
    offer = settings._check_desktop_update('1.8.2', manifest_only=True, pick_asset=lambda rows: rows[0])
    assert offer['sha256'] == 'a' * 64
    assert [c.args[0] for c in github.call_args_list] == [ROOT + 'latest/download/SHA256SUMS.txt', CHECKSUM]


def test_cancel_before_fallback_and_private_feeds_make_no_extra_requests(github, monkeypatch):
    github.side_effect = requests.Timeout()
    with pytest.raises(settings.UpdateCancelledError):
        settings._check_desktop_update('1.8.2', cancelled=lambda: github.called)
    assert github.call_count == 1
    monkeypatch.setenv(settings.UPDATE_API_ENV, 'https://example.invalid/qa')
    with pytest.raises(requests.Timeout):
        settings._check_desktop_update('1.8.2')
    assert github.call_count == 2
