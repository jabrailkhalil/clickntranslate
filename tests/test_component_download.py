from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import random
import threading

import pytest

import component_store
from component_catalog import ComponentError
from component_download import ComponentDownloader
from component_store import ComponentStore


@contextmanager
def artifact_server(data, mode='normal', *, etag='"component-v1"'):
    calls = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass
        def do_GET(self):
            range_value = self.headers.get('Range')
            calls.append((range_value, self.headers.get('If-Range')))
            if self.path == '/missing':
                self.send_error(404)
                return
            if range_value and mode == 'reject-range':
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{len(data)}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            start = int(range_value.removeprefix('bytes=').removesuffix('-')) if range_value else 0
            resumed = bool(range_value and mode != 'ignore-range')
            if not resumed:
                start = 0
            payload = data[start:]
            self.send_response(206 if resumed else 200)
            if not (mode == 'disconnect-twice' and len(calls) == 2):
                self.send_header('ETag', etag)
            self.send_header('Content-Length', str(len(payload)))
            if resumed:
                offset = start + 1 if mode == 'bad-range' else start
                unit = 'ByTeS' if mode == 'mixed-range-unit' else 'bytes'
                self.send_header('Content-Range', f'{unit} {offset}-{len(data)-1}/{len(data)}')
                if mode == 'mixed-content-coding':
                    self.send_header('Content-Encoding', 'Identity')
            self.end_headers()
            if ((mode == 'disconnect-first' and len(calls) == 1)
                    or (mode == 'disconnect-twice' and len(calls) <= 2)):
                payload = payload[:16384]
                self.close_connection = True
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}/artifact', calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def specification(data, *urls):
    return hashlib.sha256(data).hexdigest(), {'size':len(data), 'urls':list(urls)}


@pytest.mark.parametrize('location', ['verified-object', 'complete-partial', 'fresh-download'])
def test_cancellation_while_hashing_stops_reading_and_reuses_complete_bytes(tmp_path, monkeypatch, location):
    from pathlib import Path

    store = ComponentStore(tmp_path)
    chunk = 1024 * 1024
    data = b'01234567' * (3 * chunk // 8)
    digest, item = specification(data, 'https://example.org/one', 'https://example.org/two')
    cached = store.object_path(digest)
    partial = store.root / 'downloads' / digest
    target = cached if location == 'verified-object' else partial
    if location != 'fresh-download':
        target.parent.mkdir(parents=True)
        target.write_bytes(data)
    reads, downloads = [], []

    @contextmanager
    def observe_open(path, mode):
        with open(path, mode) as stream:
            if Path(path) != target or mode != 'rb':
                yield stream
                return
            class Reader:
                def read(self, count):
                    block = stream.read(count)
                    if block:
                        reads.append(len(block))
                    return block
            yield Reader()

    def download(url, destination):
        downloads.append(url)
        Path(destination).write_bytes(data)

    def check_cancel():
        if reads:
            raise InterruptedError('stop verifying this model')

    with store.lock():
        monkeypatch.setattr(component_store, 'open', observe_open, raising=False)
        with pytest.raises(InterruptedError, match='stop verifying'):
            store.obtain(digest, item, download, check_cancel)
        assert sum(reads) <= chunk and reads
        assert target.is_file()
        assert cached.exists() == (location == 'verified-object')
        result = store.obtain(digest, item, download, lambda: None)
    assert result.read_bytes() == data
    assert downloads == (item['urls'][:1] if location == 'fresh-download' else [])


def test_canceled_download_resumes_exact_prefix_and_checks_full_digest(tmp_path):
    data = bytes(range(256)) * 1024
    canceled = []
    class Canceled(RuntimeError):
        pass
    def cancel():
        if canceled:
            raise Canceled()
    def progress(_url, done, _total):
        if done >= 8192:
            canceled.append(True)
    store = ComponentStore(tmp_path)
    with artifact_server(data) as (url, calls), store.lock():
        digest, item = specification(data, url)
        with pytest.raises(Canceled):
            store.obtain(digest, item, ComponentDownloader(cancel, progress), cancel)
        partial = store.root / 'downloads' / digest
        prefix = partial.stat().st_size
        assert 0 < prefix < len(data)
        canceled.clear()
        result = store.obtain(digest, item, ComponentDownloader(), lambda: None)
        assert result.read_bytes() == data
        assert calls[1] == (f'bytes={prefix}-', '"component-v1"')
        assert not partial.exists()
        assert not ComponentDownloader.metadata_path(partial).exists()


def test_repair_reclaims_a_damaged_cache_object_before_downloading_another_copy(tmp_path):
    store = ComponentStore(tmp_path)
    data = b'approved runtime' * 128
    digest, artifact = specification(data, 'https://example.org/runtime')
    cached = store.object_path(digest)
    cached.parent.mkdir(parents=True)
    cached.write_bytes(b'x' * len(data))
    def replace(_url, destination):
        assert not cached.exists()
        from pathlib import Path
        Path(destination).write_bytes(data)
    with store.lock():
        assert store.obtain(digest, artifact, replace, lambda: None).read_bytes() == data


@pytest.mark.parametrize('mode', ['normal', 'ignore-range', 'bad-range', 'reject-range'])
def test_resume_handles_standard_and_nonresuming_servers_without_mixing_bytes(tmp_path, mode):
    data = b'approved component bytes' * 4096
    store = ComponentStore(tmp_path)
    with artifact_server(data, mode) as (url, calls), store.lock():
        digest, item = specification(data, url)
        partial = store.root / 'downloads' / digest
        partial.parent.mkdir()
        partial.write_bytes(data[:100])
        ComponentDownloader.metadata_path(partial).write_text(
            json.dumps({'url': url, 'etag': '"component-v1"'}), encoding='utf-8')
        result = store.obtain(digest, item, ComponentDownloader(), lambda: None)
        assert result.read_bytes() == data
        assert calls[0][0] == 'bytes=100-'
        if mode in ('bad-range', 'reject-range'):
            assert calls[1][0] is None


@pytest.mark.parametrize('mode', ['mixed-range-unit', 'mixed-content-coding'])
def test_resumable_component_download_preserves_prefix_with_case_insensitive_http_tokens(tmp_path, mode):
    data = b'approved component bytes' * 4096
    store = ComponentStore(tmp_path)
    with artifact_server(data, mode) as (url, calls), store.lock():
        digest, item = specification(data, url)
        partial = store.root / 'downloads' / digest
        partial.parent.mkdir()
        partial.write_bytes(data[:4096])
        ComponentDownloader.metadata_path(partial).write_text(
            json.dumps({'url': url, 'etag': '"component-v1"'}), encoding='utf-8')
        result = store.obtain(digest, item, ComponentDownloader(), lambda: None)
        assert result.read_bytes() == data
        assert calls == [('bytes=4096-', '"component-v1"')]


def test_network_interruption_is_retried_with_range(tmp_path):
    data = b'approved component bytes' * 4096
    store = ComponentStore(tmp_path)
    with artifact_server(data, 'disconnect-first') as (url, calls), store.lock():
        digest, item = specification(data, url)
        result = store.obtain(digest, item, ComponentDownloader(), lambda: None)
        assert result.read_bytes() == data
        assert len(calls) == 2 and calls[1][0] == 'bytes=16384-'


def test_second_interruption_keeps_the_original_component_validator(tmp_path):
    data = bytes(range(256)) * 512
    store = ComponentStore(tmp_path)
    with artifact_server(data, 'disconnect-twice') as (url, calls), store.lock():
        digest, item = specification(data, url)
        result = store.obtain(digest, item, ComponentDownloader(), lambda: None)
        assert result.read_bytes() == data
        assert calls == [(None, None), ('bytes=16384-', '"component-v1"'), ('bytes=32768-', '"component-v1"')]


def test_changed_component_etag_discards_a_stale_partial_before_retry(tmp_path):
    data = b'approved component bytes' * 4096
    store = ComponentStore(tmp_path)
    with artifact_server(data, 'normal') as (url, calls), store.lock():
        digest, item = specification(data, url)
        partial = store.root / 'downloads' / digest
        partial.parent.mkdir()
        partial.write_bytes(b'old revision')
        ComponentDownloader.metadata_path(partial).write_text(
            json.dumps({'url': url, 'etag': '"component-v0"'}), encoding='utf-8')
        result = store.obtain(digest, item, ComponentDownloader(), lambda: None)
        assert result.read_bytes() == data
        assert calls == [('bytes=12-', '"component-v0"'), (None, None)]


def test_completed_interrupted_transfer_is_reused_without_network(tmp_path):
    data = b'complete artifact'
    digest, item = specification(data, 'https://example.org/not-contacted')
    store = ComponentStore(tmp_path)
    partial = store.root / 'downloads' / digest
    partial.parent.mkdir(parents=True)
    partial.write_bytes(data)
    def unavailable(*_):
        pytest.fail('A complete verified partial must not be downloaded again')
    with store.lock():
        result = store.obtain(digest, item, unavailable, lambda: None)
    assert result.read_bytes() == data


def test_oversized_response_cannot_fill_disk_or_become_a_verified_object(tmp_path):
    approved = b'x' * 16384
    store = ComponentStore(tmp_path)
    with artifact_server(approved + b'extra bytes') as (url, _), store.lock():
        digest, item = specification(approved, url)
        with pytest.raises(ComponentError, match='exceeds approved size'):
            store.obtain(digest, item, ComponentDownloader(), lambda: None)
        assert not store.object_path(digest).exists()
        assert (store.root / 'downloads' / digest).stat().st_size <= len(approved)


def test_approved_mirror_is_tried_after_network_failure(tmp_path):
    data = b'approved mirrored bytes'
    store = ComponentStore(tmp_path)
    with artifact_server(data) as (url, calls), store.lock():
        missing = url.rsplit('/', 1)[0] + '/missing'
        digest, item = specification(data, missing, url)
        result = store.obtain(digest, item, ComponentDownloader(), lambda: None)
        assert result.read_bytes() == data
        assert len(calls) == 4


@pytest.mark.parametrize('etag,expected_if_range', [
    ('"component-v1"', '"component-v1"'),
    ('"component-\xff"', '"component-\xff"'),
    ('"component-\u2603"', None),
    (' "component-v1"', None),
    ('\t"component-v1"', None),
    ('"component-\x00v1"', None),
    ('"component-\x7fv1"', None),
])
def test_unusable_cached_etag_cannot_poison_a_verified_resume(tmp_path, etag, expected_if_range):
    data = bytes(range(256)) * 256
    prefix = random.Random(20261106).randrange(1, len(data) // 2)
    store = ComponentStore(tmp_path / 'store')
    with artifact_server(data, etag=expected_if_range or '"component-v1"') as (url, calls), store.lock():
        digest, item = specification(data, url)
        partial = store.root / 'downloads' / digest
        partial.parent.mkdir()
        partial.write_bytes(data[:prefix])
        ComponentDownloader.metadata_path(partial).write_text(
            json.dumps({'url': url, 'etag': etag}), encoding='utf-8')
        result = store.obtain(digest, item, ComponentDownloader(), lambda: None)
        assert result.read_bytes() == data
        assert calls == [(f'bytes={prefix}-', expected_if_range)]
        assert not partial.exists()
        assert not ComponentDownloader.metadata_path(partial).exists()
