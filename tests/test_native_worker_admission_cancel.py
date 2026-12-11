"""A canceled admission cannot retire a different request's retained model."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from native_worker_client import NativeWorkerClient, WorkerCancelled
import native_worker_client as native


@pytest.fixture
def model(tmp_path, monkeypatch):
    script = tmp_path / 'synthetic worker.py'
    script.write_text(
        'import json,os,sys,time\nfrom pathlib import Path\n'
        'print(json.dumps({"protocol":2}),flush=True)\ncount=0\n'
        'for line in sys.stdin:\n'
        ' message=json.loads(line)\n'
        ' if message.get("control"):continue\n'
        ' data=json.loads(Path(message["path"]).read_text(encoding="utf-8"))\n'
        ' if data.get("entered"):Path(data["entered"]).touch()\n'
        ' if data.get("hold"):time.sleep(30)\n'
        ' if data.get("exit"):sys.exit(5)\n'
        ' once=data.get("exit_once")\n'
        ' if once and not Path(once).exists():Path(once).touch();sys.exit(5)\n'
        ' count+=1\n'
        ' result={"pid":os.getpid(),"parent":os.getppid(),"count":count,"text":data.get("text","")}\n'
        ' print(json.dumps({"id":message["id"],"retain":True,"result":result}),flush=True)\n',
        encoding='utf-8')
    request_path = tmp_path / 'request.json'
    request_path.write_text('{"text":"first"}', encoding='utf-8')
    environment = {name: os.environ[name] for name in ('SYSTEMROOT', 'SystemRoot', 'WINDIR') if name in os.environ}
    environment.update(PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1',
                       TEMP=str(tmp_path), TMP=str(tmp_path))
    for name in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS',
                 'VECLIB_MAXIMUM_THREADS', 'BLIS_NUM_THREADS', 'NUMBA_NUM_THREADS'):
        environment[name] = '1'
    original_spawn = subprocess.Popen

    def hidden_low_priority(*args, **kwargs):
        kwargs['creationflags'] = kwargs.get('creationflags', 0) | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)
        return original_spawn(*args, **kwargs)

    monkeypatch.setattr(native.subprocess, 'Popen', hidden_low_priority)
    client = NativeWorkerClient()
    def request(*, timeout=5, **kwargs):
        result = client.request([sys.executable, str(script)], ('synthetic-model',), request_path,
                                environment=environment, engine='rapidocr', timeout=timeout,
                                fallback_for_other_model=True, **kwargs)
        # A Windows venv can launch the real Python interpreter as a child
        # of its redirector. Verify every response against the live process.
        parent = result.pop('parent')
        pid = client._process.pid
        assert result['pid'] == pid or (os.name == 'nt' and parent == pid)
        return result
    try:
        yield client, request, request_path, tmp_path
    finally:
        client.close()


@pytest.mark.parametrize('pinned', [False, True], ids=['idle-model', 'active-session'])
def test_pre_cancelled_request_preserves_existing_model_and_sends_nothing(model, pinned):
    client, request, path, _root = model
    first = request()
    process = client._process
    if pinned:
        client.activity('another-session', 'rapidocr')
    with pytest.raises(WorkerCancelled):
        request(cancel=lambda: True)
    assert client._process is process and process.poll() is None
    path.write_text('{"text":"next"}', encoding='utf-8')
    following = request()
    assert following == {'pid': first['pid'], 'count': 2, 'text': 'next'}


def test_cancellation_at_lock_admission_keeps_the_preexisting_worker(model):
    client, request, _path, _root = model
    first = request()
    process = client._process
    granted, continue_admission, canceled = threading.Event(), threading.Event(), threading.Event()
    owner = threading.get_ident()
    underlying = client._lock

    class AdmissionGate:
        def acquire(self, *args, **kwargs):
            result = underlying.acquire(*args, **kwargs)
            if result and threading.get_ident() != owner:
                granted.set()
                assert continue_admission.wait(5)
            return result
        def release(self):
            underlying.release()
        def locked(self):
            return underlying.locked()
        def __enter__(self):
            self.acquire()
            return self
        def __exit__(self, *_args):
            self.release()

    client._lock = AdmissionGate()
    errors = []
    def waiting():
        try:
            request(cancel=canceled.is_set)
        except BaseException as error:
            errors.append(error)
    thread = threading.Thread(target=waiting)
    thread.start()
    try:
        assert granted.wait(5)
        canceled.set()
    finally:
        continue_admission.set()
        thread.join(6)
    assert not thread.is_alive() and len(errors) == 1 and isinstance(errors[0], WorkerCancelled)
    assert client._process is process and process.poll() is None
    following = request()
    assert following['pid'] == first['pid'] and following['count'] == 2


def test_cancellation_after_request_dispatch_still_retires_reaps_and_can_retry(model):
    client, request, path, root = model
    first = request()
    process = client._process
    entered, canceled = root / 'entered', threading.Event()
    path.write_text(json.dumps({'hold': True, 'entered': str(entered)}), encoding='utf-8')
    errors = []
    def busy():
        try:
            request(cancel=canceled.is_set)
        except BaseException as error:
            errors.append(error)
    thread = threading.Thread(target=busy)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while not entered.exists() and time.monotonic() < deadline:
            threading.Event().wait(.01)
        assert entered.exists()
    finally:
        canceled.set()
        thread.join(6)
    assert not thread.is_alive() and len(errors) == 1 and isinstance(errors[0], WorkerCancelled)
    assert client._process is None and process.poll() is not None
    path.write_text('{"text":"fresh"}', encoding='utf-8')
    fresh = request()
    assert fresh['pid'] != first['pid'] and fresh['count'] == 1 and fresh['text'] == 'fresh'


def test_queued_capture_past_deadline_keeps_the_existing_model(model, monkeypatch):
    client, request, path, _root = model
    first = request()
    process = client._process
    underlying = client._lock
    attempting, acquired, proceed = threading.Event(), threading.Event(), threading.Event()
    waiter_clock = [0.0]
    waiter = None

    def monotonic():
        return waiter_clock[0] if threading.current_thread() is waiter else time.monotonic()

    monkeypatch.setattr(native, 'time', SimpleNamespace(monotonic=monotonic))

    class AdmissionGate:
        def acquire(self, *args, **kwargs):
            attempting.set()
            granted = underlying.acquire(*args, **kwargs)
            if granted:
                acquired.set()
                assert proceed.wait(5)
            return granted

        def release(self):
            underlying.release()

        def locked(self):
            return underlying.locked()

    errors = []

    def queued_request():
        try:
            request(timeout=1)
        except Exception as error:
            errors.append(error)

    # Keep a reusable real helper alive, hold its admission lock, then model
    # a waiter scheduled after its deadline as the lock becomes free.
    client._lock = AdmissionGate()
    waiter = threading.Thread(target=queued_request)
    try:
        with underlying:
            waiter.start()
            assert attempting.wait(5)
        assert acquired.wait(5)
        waiter_clock[0] = 2.0
    finally:
        proceed.set()
        waiter.join(6)
        client._lock = underlying
    assert not waiter.is_alive() and len(errors) == 1 and isinstance(errors[0], TimeoutError)
    assert client._process is process and process.poll() is None
    path.write_text('{"text":"recapture"}', encoding='utf-8')
    assert request() == {'pid': first['pid'], 'count': 2, 'text': 'recapture'}


@pytest.mark.parametrize('expires', ['cancel', 'deadline'])
def test_dead_worker_does_not_restart_a_retired_capture(model, monkeypatch, expires):
    client, request, path, _root = model
    request()
    process = client._process
    canceled = threading.Event()
    offset = [0.0]
    original_stop = client._stop
    original_spawn = native.subprocess.Popen
    spawned = []

    def monitored_spawn(*args, **kwargs):
        new = original_spawn(*args, **kwargs)
        spawned.append(new)
        return new

    def reap_then_expire():
        was_active = client._process is process
        original_stop()
        if was_active:
            if expires == 'cancel':
                canceled.set()
            else:
                offset[0] = 6.0

    monkeypatch.setattr(client, '_stop', reap_then_expire)
    monkeypatch.setattr(native.subprocess, 'Popen', monitored_spawn)
    monkeypatch.setattr(native, 'time', SimpleNamespace(monotonic=lambda: time.monotonic() + offset[0]))
    path.write_text('{"exit":true}', encoding='utf-8')
    with pytest.raises(WorkerCancelled if expires == 'cancel' else TimeoutError):
        request(cancel=canceled.is_set)
    assert client._process is None and process.poll() is not None
    assert not spawned  # A new process must belong to a live request only.
    canceled.clear()
    path.write_text('{"text":"next frame"}', encoding='utf-8')
    fresh = request(cancel=canceled.is_set)
    assert spawned == [client._process]
    assert fresh['count'] == 1 and fresh['text'] == 'next frame'


def test_live_capture_retries_after_one_worker_exit(model):
    client, request, path, root = model
    initial = request()
    old = client._process
    path.write_text(json.dumps({'exit_once': str(root / 'exited'), 'text': 'same frame'}), encoding='utf-8')
    recovered = request()
    assert (root / 'exited').is_file() and old.poll() is not None
    assert client._process is not old and recovered['pid'] != initial['pid']
    assert recovered['count'] == 1 and recovered['text'] == 'same frame'


def test_timed_out_inflight_capture_reaps_worker_and_next_capture_succeeds(model):
    client, request, path, root = model
    initial = request()
    old = client._process
    entered = root / 'entered-timeout'
    path.write_text(json.dumps({'hold': True, 'entered': str(entered)}), encoding='utf-8')
    with pytest.raises(TimeoutError, match='OCR worker timed out'):
        request(timeout=1)
    assert entered.exists() and old.poll() is not None and client._process is None
    path.write_text('{"text":"new capture"}', encoding='utf-8')
    fresh = request()
    assert fresh['pid'] != initial['pid']
    assert fresh['count'] == 1 and fresh['text'] == 'new capture'
