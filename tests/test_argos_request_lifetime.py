"""Late Argos results and cancellation must stay with their own request."""
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import translater as tr


@pytest.fixture
def worker(monkeypatch, tmp_path):
    script = tmp_path / 'fixture.py'
    script.write_text(
        "import json,sys,time\nfrom pathlib import Path\n"
        "request=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))\n"
        "if request.get('ready'): Path(request['ready']).touch()\n"
        "if request.get('cooperate'):\n"
        "    deadline=time.monotonic()+3\n"
        "    while not Path(request['cancel_path']).exists() and time.monotonic()<deadline: time.sleep(.01)\n"
        "    Path(request['cooperate']).touch()\n"
        "time.sleep(request.get('delay',0))\n"
        "Path(request['event_path']).write_text(json.dumps({'type':'status','message':'finished'})+'\\n')\n"
        "print(json.dumps({'error':'','result':request.get('text','ok')}))\n",
        encoding='utf-8',
    )
    children = []
    spawn = subprocess.Popen

    def observed(command, **kwargs):
        process = spawn(command, **kwargs)
        children.append((process, Path(command[-1])))
        return process

    monkeypatch.setattr(tr, 'get_portable_dir', lambda: str(tmp_path))
    monkeypatch.setattr(subprocess, 'Popen', observed)
    yield SimpleNamespace(script=str(script), children=children)
    for process, path in children:
        assert process.poll() is not None
        assert not path.parent.exists()


@pytest.mark.parametrize('action', ['translate', 'translate_chunks', 'probe', 'install_packages'])
def test_cancel_before_start_never_spawns(worker, action):
    error = tr.ArgosInstallCancelledError if action == 'install_packages' else tr.TranslationCancelledError
    with pytest.raises(error):
        tr._run_argos_worker_request_inner({'action': action}, _worker_path=worker.script,
                                          cancel_callback=lambda: True)
    assert not worker.children


@pytest.mark.parametrize('managed', [False, True])
def test_python_worker_is_the_owned_process_and_keeps_its_environment(worker, tmp_path, managed):
    Path(worker.script).write_text(
        "import json,os,sys\n"
        "print(json.dumps({'error':'','result':json.dumps([os.getpid(),sys.prefix,sys.executable])}))\n",
        encoding='utf-8',
    )
    runtime = {'command': [sys.executable, worker.script], 'folder': tmp_path} if managed else None
    result = tr._run_argos_worker_request_inner(
        {'action': 'translate'}, _worker_path=worker.script, runtime=runtime)
    pid, prefix, executable = json.loads(result['result'])
    assert pid == worker.children[0][0].pid
    assert Path(prefix).samefile(sys.prefix)
    assert Path(executable).samefile(sys.executable)


@pytest.mark.parametrize('managed', [False, True])
def test_read_only_request_stops_before_late_success_and_next_still_works(worker, tmp_path, managed):
    ready = tmp_path / 'reading'
    status = Mock()
    runtime = {'command': [sys.executable, worker.script], 'folder': tmp_path} if managed else None
    with pytest.raises(tr.TranslationCancelledError):
        tr._run_argos_worker_request_inner(
            {'action': 'translate', 'allow_install': managed, 'ready': str(ready), 'delay': .6, 'text': 'stale'},
            _worker_path=worker.script, runtime=runtime, cancel_callback=ready.exists, status_callback=status,
        )
    status.assert_not_called()
    result = tr._run_argos_worker_request_inner(
        {'action': 'translate', 'text': 'current'}, _worker_path=worker.script, runtime=runtime)
    assert result['result'] == 'current'
    assert len(worker.children) == 2
    assert worker.children[0][0].returncode not in (0, None)
    assert worker.children[1][0].returncode == 0


@pytest.mark.parametrize('action', ['translate', 'install_packages'])
def test_legacy_install_keeps_cooperative_cleanup_before_reporting_cancel(worker, tmp_path, action):
    ready = tmp_path / 'installing'
    cleaned = tmp_path / 'cleaned'
    with pytest.raises(tr.ArgosInstallCancelledError):
        tr._run_argos_worker_request_inner(
            {'action': action, 'allow_install': True, 'ready': str(ready), 'cooperate': str(cleaned)},
            _worker_path=worker.script, cancel_callback=ready.exists,
        )
    assert cleaned.exists()
    assert worker.children[0][0].returncode == 0


@pytest.mark.parametrize("reason", ["deadline", "cancel"])
def test_request_stopped_while_preparing_environment_never_starts_worker(worker, monkeypatch, reason):
    import component_runtime

    stopped = threading.Event()
    environment = component_runtime.worker_environment

    def prepare(**options):
        result = environment(**options)
        stopped.set()
        return result

    monkeypatch.setattr(component_runtime, 'worker_environment', prepare)
    monkeypatch.setattr(tr, 'time', Mock(wraps=time, monotonic=lambda: .13 if stopped.is_set() else 0))
    with pytest.raises(TimeoutError if reason == 'deadline' else tr.TranslationCancelledError):
        tr._run_argos_worker_request_inner(
            {'action': 'translate'}, _worker_path=worker.script, timeout=.12,
            cancel_callback=stopped.is_set if reason == 'cancel' else None,
        )
    assert stopped.is_set()
    assert not worker.children


def test_timeout_honors_fractional_budget_and_reaps_process(worker, monkeypatch):
    # Temp-file creation alone can exceed 120 ms on a cold Windows runner.
    # Isolate the running-process case from the pre-launch deadlines above.
    started = None

    def running_time():
        nonlocal started
        if not worker.children:
            return 0.
        if started is None:
            started = time.monotonic()
        return time.monotonic() - started

    monkeypatch.setattr(tr, 'time', Mock(wraps=time, monotonic=running_time))
    with pytest.raises(TimeoutError):
        tr._run_argos_worker_request_inner(
            {'action': 'translate', 'delay': 4}, _worker_path=worker.script, timeout=.12,
        )
    assert len(worker.children) == 1
    assert .12 <= running_time() < 1
    assert worker.children[0][0].returncode not in (0, None)


@pytest.mark.parametrize('stage', ['timeout', 'failure', 'probe', 'retry_status', 'late_success'])
def test_cancel_or_timeout_cannot_begin_another_worker(monkeypatch, stage):
    stopped = threading.Event()
    calls = []

    def request(payload, **options):
        calls.append(payload['action'])
        if payload['action'] == 'probe':
            if stage == 'probe':
                stopped.set()
            return {'pair_installed': True, 'error': ''}
        if stage == 'timeout':
            raise TimeoutError('request expired')
        if stage == 'failure':
            stopped.set()
        if stage == 'late_success':
            stopped.set()
            return {'result': 'stale', 'error': ''}
        return {'result': None, 'error': 'file unavailable'}

    monkeypatch.setattr(tr, '_managed_argos_runtime', lambda: None)
    monkeypatch.setattr(tr, '_argos_worker_path', lambda: 'worker')
    monkeypatch.setattr(tr, '_run_argos_worker_request', request)
    with pytest.raises(TimeoutError if stage == 'timeout' else tr.TranslationCancelledError):
        tr._try_argos_translate_worker(
            'Hello', 'en', 'fr', allow_install=False, cancel_callback=stopped.is_set,
            status_callback=lambda _: stopped.set() if stage == 'retry_status' else None,
        )
    assert calls == (['translate', 'probe'] if stage in ('probe', 'retry_status') else ['translate'])


def test_managed_retry_checks_original_models_after_switch(monkeypatch, tmp_path):
    selected, replacement = tmp_path / 'selected', tmp_path / 'replacement'
    models = selected / 'models' / 'en-fr' / 'pkg'
    (models / 'model').mkdir(parents=True)
    (models / 'model/model.bin').write_bytes(b'model')
    (models / 'sentencepiece.model').write_bytes(b'tokenizer')
    (models / 'metadata.json').write_text(json.dumps({'from_code': 'en', 'to_code': 'fr'}))
    cache = object.__new__(tr._TranslationCache)
    cache._bound_identities = {'argos': 'first model'}
    cache._argos_runtime = {'command': ['selected'], 'folder': selected}
    monkeypatch.setattr(tr, '_managed_argos_runtime', lambda: {'folder': replacement, 'command': ['other']})
    worker = Mock(side_effect=[{'error': 'transient failure'}, {'result': 'Bonjour'}])
    monkeypatch.setattr(tr, '_run_argos_worker_request', worker)
    assert tr._try_argos_translate_worker('Hello', 'en', 'fr', _cache=cache) == 'Bonjour'
    assert worker.call_count == 2
    assert all(call.kwargs['_cache'] is cache for call in worker.call_args_list)


@pytest.mark.parametrize('stage', ['before', 'after'])
@pytest.mark.parametrize('partial', [False, True])
def test_local_runtime_rejects_late_translation(monkeypatch, stage, partial):
    stopped = threading.Event()
    if stage == 'before':
        stopped.set()
    translate = Mock(side_effect=lambda _: stopped.set() or 'late')
    monkeypatch.setattr(tr, '_ensure_argos_available', lambda: True)
    monkeypatch.setattr(tr, '_get_translation_object', lambda *_: SimpleNamespace(translate=translate))
    with pytest.raises(tr.TranslationCancelledError):
        tr._try_argos_translate_local('Hello', 'en', 'fr', allow_install=False, cancel_callback=stopped.is_set,
                                      partial_callback=Mock() if partial else None)
    assert translate.call_count == (0 if stage == 'before' else 1)


def test_document_cancel_while_inspecting_cache_skips_remaining_reads(monkeypatch):
    stopped = threading.Event()
    cache = SimpleNamespace(get=Mock(side_effect=lambda *_: stopped.set()), save=Mock())
    worker = Mock()
    monkeypatch.setattr(tr, '_run_argos_worker_request', worker)
    with pytest.raises(tr.TranslationCancelledError):
        list(tr._iter_argos_document(['entry'] * 1000, 'en', 'ru', cache, None, stopped.is_set))
    assert cache.get.call_count == 1
    worker.assert_not_called()
    cache.save.assert_not_called()


@pytest.mark.parametrize('bad_index', [False, 0.0, '0', None])
def test_document_mapping_requires_an_integer_index(monkeypatch, bad_index):
    cache = SimpleNamespace(get=lambda *_: None, save=Mock())

    def request(payload, *, chunk_callback, **options):
        chunk_callback({'index': bad_index, 'text': 'misplaced response'})
        return {'completed': 1, 'error': ''}

    monkeypatch.setattr(tr, '_run_argos_worker_request', request)
    result, = tr._iter_argos_document(['entry'], 'en', 'fr', cache, None, None)
    assert result[1] == '' and result[2]
    cache.save.assert_not_called()


def test_cancel_after_status_drops_queued_events_and_success(worker):
    script = Path(worker.script)
    script.write_text(
        "from pathlib import Path\nimport sys,json\n"
        "request=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))\n"
        "Path(request['event_path']).write_text(''.join(json.dumps({'type':'status','message': str(i)})"
        "+'\\n' for i in range(3)))\n"
        "print(json.dumps({'error':'','result':'late'}))\n",
        encoding='utf-8',
    )
    messages = []
    with pytest.raises(tr.TranslationCancelledError):
        tr._run_argos_worker_request_inner(
            {'action': 'translate'}, _worker_path=worker.script,
            status_callback=messages.append, cancel_callback=lambda: bool(messages),
        )
    assert messages == ['0']


def test_document_last_chunk_can_arrive_between_queue_timeout_and_worker_exit(monkeypatch):
    import queue
    delivered = threading.Event()
    sender = []

    class TimeoutAtCompletion(queue.Queue):
        timed_out = False

        def get(self, *args, **kwargs):
            if not self.timed_out:
                self.timed_out = True
                # Simulate the consumer being descheduled after a timed-out
                # read. Both chunk and end marker arrive before it wakes up.
                assert delivered.wait(2)
                sender[0].join(timeout=2)
                assert not sender[0].is_alive()
                raise queue.Empty
            return super().get(*args, **kwargs)

    def request(payload, *, chunk_callback, **options):
        sender.append(threading.current_thread())
        chunk_callback({'index': 0, 'text': 'Bonjour'})
        delivered.set()
        return {'completed': 1, 'error': ''}

    cache = SimpleNamespace(get=lambda *_: None, save=Mock())
    monkeypatch.setattr(queue, 'Queue', TimeoutAtCompletion)
    monkeypatch.setattr(tr, '_run_argos_worker_request', request)
    result = list(tr._iter_argos_document(['Hello'], 'en', 'fr', cache, None, None))
    assert result == [(0, 'Bonjour', '')]
    cache.save.assert_called_once_with('Hello', 'Bonjour', 'argos')


@pytest.mark.parametrize('metadata', [[], None, {'argos_document_protocol': True},
                                      {'argos_document_protocol': 1.0}])
def test_malformed_manifest_uses_single_requests_instead_of_document_stream(tmp_path, monkeypatch, metadata):
    runtime = tmp_path / 'runtime'
    runtime.mkdir()
    (runtime / 'COMPONENT.json').write_text(json.dumps(metadata), encoding='utf-8')
    monkeypatch.setattr(tr, '_managed_argos_runtime', lambda: {'folder': tmp_path})
    assert not tr._argos_document_worker_supported()


def test_worker_temp_directory_is_retried_after_late_windows_pipe_close(worker, monkeypatch):
    remove = tr.shutil.rmtree
    attempts = []

    def delayed_release(path, *args, **kwargs):
        if Path(path).name.startswith('clickntranslate_argos_'):
            attempts.append(path)
            if len(attempts) < 3:
                if kwargs.get('ignore_errors'):
                    return
                error = PermissionError('synthetic file sharing conflict')
                error.winerror = 32
                raise error
        return remove(path, *args, **kwargs)

    monkeypatch.setattr(tr.shutil, 'rmtree', delayed_release)
    reply = tr._run_argos_worker_request_inner({'action': 'translate'}, _worker_path=worker.script)
    assert reply['result'] == 'ok'
    assert len(attempts) == 3 and not Path(attempts[0]).exists()
