"""Short-lived model reuse for explicit, local live-region translations only."""
import atexit
import hashlib
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

from native_worker_client import NativeWorkerClient, WorkerCancelled, check_cancel
from worker_lease import memory_pressure_high

# The existing standalone entry point remains the compatibility path. Reuse
# only the adapter revisions exercised with the live request contract.
_ADAPTER = {
    'component_argos_worker.py': '494122957f0a7cb0ed60958d0d230f329214b7030982ecf224976e2f7e944791',
    'argos_worker.py': 'f57aa1e058ef963eebf05598f977a10bb98960c459196c6e1e35444c12b17225',
    'translater.py': '908f1c6e07332bcbf683dd76572133279be7cb55f20adee0d6aa09c9fa6da39c',
}


def _entry():
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS) / 'live_argos' / 'argos_live_worker.py'
    return Path(__file__).with_name('argos_live_worker.py')


def _compatible(runtime, request):
    if (sys.platform != 'win32' or request.get('action') != 'translate'
            or request.get('allow_install') or request.get('stream_translation')
            or len(runtime['command']) != 2 or not _entry().is_file()):
        return False
    source, target = request.get('source_code'), request.get('target_code')
    if (source, target) not in (('en', 'ru'), ('ru', 'en')):
        return False
    if not (Path(runtime['folder']) / 'models' / f'{source}__{target}').is_dir():
        return False
    entry = Path(runtime['command'][-1])
    return entry.name == 'component_argos_worker.py' and all(
        hashlib.sha256(entry.with_name(name).read_bytes()).hexdigest() == digest
        for name, digest in _ADAPTER.items())


class _LiveClient(NativeWorkerClient):
    def _start(self, command, identity, environment, deadline, cancel, on_exit, engine):
        scratch = tempfile.TemporaryDirectory(prefix='clickntranslate_live_', ignore_cleanup_errors=True)
        env = dict(environment, CNT_ARGOS_SCRATCH=scratch.name)
        for key in ('TEMP', 'TMP', 'APPDATA', 'LOCALAPPDATA', 'HOME', 'USERPROFILE'):
            env[key] = scratch.name

        def cleanup():
            scratch.cleanup()
            on_exit()

        try:
            super()._start(command, identity, env, deadline, cancel, cleanup, engine)
        except BaseException:
            self._stop()
            scratch.cleanup()
            raise


_client = _LiveClient()
atexit.register(_client.shutdown)
_retry_at = 0


def release():
    """Never wait for model teardown in the overlay's GUI thread."""
    process = _client._process
    if process is None:
        return

    def stop_idle():
        if _client._lock.acquire(blocking=False):
            try:
                if _client._process is process:
                    _client._stop()
            finally:
                _client._lock.release()

    threading.Thread(target=stop_idle, name='Argos-retire', daemon=True).start()


def translate(runtime, store, request, cancel, timeout):
    """Called under the parent generation lease. None requests normal dispatch."""
    global _retry_at
    if time.monotonic() < _retry_at:
        return None
    try:
        check_cancel(cancel)
        if not _compatible(runtime, request):
            return None
        if memory_pressure_high():
            _client.close()
            return None
        from component_catalog import native_data_path
        from component_runtime import worker_environment
        generation = runtime['receipt']['generation']
        env = worker_environment(managed=True)
        env['CNT_ARGOS_LEASE'] = str(store.root / 'leases' / (generation + '.lock'))
        env['CNT_ARGOS_ROOT'] = native_data_path(runtime['folder'])
        command = [runtime['command'][0], '-I', '-B', str(_entry())]
        identity = (tuple(command), generation, env['CNT_ARGOS_ROOT'],
                    request['source_code'], request['target_code'])

        def retired():
            if (store.root / 'gc-pending').exists():
                from component_store import _schedule_collection
                _schedule_collection(store.root)

        with tempfile.TemporaryDirectory(prefix='clickntranslate_argos_input_') as folder:
            path = Path(folder) / 'request.json'
            path.write_bytes(json.dumps(request).encode('ascii'))
            reply = _client.request(command, identity, path, engine='argos',
                                    timeout=timeout, cancel=cancel, environment=env, on_exit=retired)
        check_cancel(cancel)
        return reply
    except (WorkerCancelled, TimeoutError):
        raise
    except Exception:
        # Never repeatedly pay for an unsupported embedded interpreter or
        # a host that cannot isolate the process. Do not log request content.
        _retry_at = time.monotonic() + 60
        logging.getLogger(__name__).debug('Using standalone Argos worker')
        return None
