"""Read-only live translation under the isolated Windows Argos runtime."""
import contextlib
import json
import os
from pathlib import Path
import queue
import sys
import threading

IDLE_SECONDS = 10
MAX_RESIDENT = 384 * 1024**2


def _receive(inbox):
    while True:
        line = sys.stdin.buffer.readline(16385)
        if not line or len(line) > 16384:
            os._exit(0)
        inbox.put(json.loads(line))


def _send(value):
    sys.stdout.buffer.write(json.dumps(value).encode('ascii') + b'\n')
    sys.stdout.buffer.flush()


def serve():
    # Use the component's SDK and translation implementation, never the GUI's.
    from runtime_bootstrap import activate
    activate()
    scratch = Path(os.environ['CNT_ARGOS_SCRATCH'])
    root = Path(os.environ['CNT_ARGOS_ROOT'])
    os.environ.update(CLICKNTRANSLATE_ARGOS_WORKER='1', ARGOS_DEVICE_TYPE='cpu',
                      ARGOS_MODEL_PROVIDER='OPENNMT', ARGOS_EXPERIMENTAL_ENABLED='0',
                      ARGOS_DEBUG='0', ARGOS_INTER_THREADS='1',
                      ARGOS_INTRA_THREADS=str(min(4, os.cpu_count() or 1)),
                      ARGOS_PACKAGES_DIR=str(scratch / 'empty-packages'))
    for key in ('XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME'):
        os.environ[key] = str(scratch / key.lower())
    os.environ.pop('ARGOS_TRANSLATE_PACKAGE_DIR', None)
    # Embedded Python uses an explicit ._pth. Expose only the app's stdlib
    # lease helper, leaving the approved adapter first in import order.
    sys.path.append(str(Path(__file__).resolve().parent))
    from worker_lease import shared_lease, resident_bytes, memory_pressure_high

    with shared_lease(os.environ['CNT_ARGOS_LEASE']):
        inbox = queue.Queue(maxsize=1)
        threading.Thread(target=_receive, args=(inbox,), daemon=True).start()
        _send({'protocol': 2})
        pair = None
        while True:
            try:
                message = inbox.get(timeout=IDLE_SECONDS)
            except queue.Empty:
                os._exit(0)
            request = json.loads(Path(message['path']).read_bytes())
            codes = (request['source_code'], request['target_code'])
            if (request['action'] != 'translate' or request.get('allow_install')
                    or request.get('stream_translation') or (pair and pair != codes)):
                os._exit(2)
            with contextlib.redirect_stdout(sys.stderr):
                if pair is None:
                    import portable_paths
                    portable_paths.portable_base_dir = lambda: str(scratch)
                    import translater
                    if not translater._ensure_argos_available():
                        os._exit(2)
                    translater.arg_pkg.settings.package_dirs = sorted(
                        folder for folder in (root / 'models').iterdir() if folder.is_dir())
                    translater._invalidate_argos_cache()
                    import argos_worker
                    translator = translater._get_translation_object(*codes)
                    if not isinstance(translator, translater.arg_tr.CachedTranslation):
                        os._exit(2)
                    pair = codes
                # Retain model weights only. The application's own cache decides
                # whether translation text may survive a request.
                try:
                    result = argos_worker.run_request(request)
                finally:
                    translator.cache.clear()
            rss = resident_bytes()
            retain = bool(result.get('result') and not result.get('error')
                          and rss and rss <= MAX_RESIDENT and not memory_pressure_high())
            _send(dict(id=message['id'], result=result, retain=retain, resident_bytes=rss))
            del request, message, result
            if not retain:
                os._exit(0)


if __name__ == '__main__' and sys.argv[1:] == ['--serve']:
    try:
        serve()
    finally:
        os._exit(1)
