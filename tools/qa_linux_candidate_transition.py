"""Verify the old Linux update helpers with real, isolated AppImages in Xvfb."""
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time

from qa_published_update import download, release
from qa_update_transition import digest, migration_choices, seed_histories, verify_profile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/linux-migrations'
BASELINES = {
    '1.8.2': ('6482232b43e031c82415eef5c7b74362cd080cd0',
              'fa0ecdd3823377aaa1265412ff6bedcf4f09ff7d6d81016fefe5a89cd501058b'),
    '1.8.3': ('d9e4953156633462b2ae99beb96ab146c872f252',
              '1c181e20ea48e7695528bed7ae27e8a9bc2e32e9ced6f2b67e5b077f78eb1081'),
}


def revision(path):
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=path, text=True).strip()


def apply_update(source, image, package, version, report):
    # The unmodified helper waits until its parent exits. Give it its own
    # short-lived Python host with the environment of the isolated GUI.
    sys.path.insert(0, str(Path(source) / 'src'))
    import posix_update
    plan = posix_update.prepare(package, version, ('appimage', Path(image)))
    posix_update.launch(plan, report)
    print(plan['stage'], flush=True)


def wait_until(predicate, label, timeout=100):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError(label)
        time.sleep(.15)


def stop_gui(channel):
    import single_instance as ipc
    wait_until(channel.is_socket, 'missing private GUI socket', 45)
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(channel))
        pid, _, _ = struct.unpack('3i', client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if ipc.send_command_status('show', str(channel)) is not ipc.CommandStatus.ACCEPTED:
        raise RuntimeError('GUI did not respond to Show')
    time.sleep(1)
    if ipc.send_command_status('quit', str(channel), target_pid=pid) is not ipc.CommandStatus.ACCEPTED:
        raise RuntimeError('GUI rejected the quit command')
    wait_until(lambda: not channel.exists(), 'GUI did not release its socket', 20)
    return pid


def check_case(version, candidate, new_version, runtime):
    source = ROOT / 'build/legacy' / version
    commit, checksum = BASELINES[version]
    if revision(source) != commit:
        raise RuntimeError('The updater source is not from the baseline release')
    case = OUT / version
    case.mkdir()
    report = dict(source=commit, baseline=version, candidate=new_version,
                  candidate_sha256=digest(candidate), candidate_commit=revision(ROOT), status='running')
    env = dict(os.environ, APPIMAGE_EXTRACT_AND_RUN='1', QT_QPA_PLATFORM='xcb', XDG_RUNTIME_DIR=runtime)
    # Only the parent requests release metadata, never the applications.
    env.pop('GH_TOKEN', None)
    env.pop('GITHUB_TOKEN', None)
    for name in ('XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME'):
        folder = case / name
        folder.mkdir(mode=0o700)
        env[name] = str(folder)
    channel = Path(runtime) / 'clickntranslate.sock'
    data_root = Path(env['XDG_DATA_HOME']) / 'clickntranslate'
    data = data_root / 'data'
    data.mkdir(parents=True)
    config = dict(interface_language='ru', ui_scale_percent=100, theme='Светлая', autostart=False,
                  start_minimized=False, audit_marker=version, desktop_assistant_enabled=False,
                  first_run_guide_completed=True, first_run_guide_pending=False,
                  update_check_on_launch=False, show_update_info=False,
                  last_seen_startup_news_id='community-1000-downloads-gaming', **migration_choices())
    (data / 'config.json').write_text(json.dumps(config), encoding='utf-8')
    histories = seed_histories(data)
    sentinel = data_root / 'ocr' / 'модель.bin'
    sentinel.parent.mkdir()
    sentinel.write_bytes(b'preserve this model')

    def check_data():
        verify_profile(data, config, histories)
        report['additional_preferences_verified'] = migration_choices()
        if sentinel.read_bytes() != b'preserve this model':
            raise RuntimeError('Lost user model')

    def start(image, expected, label):
        ack = case / f'{label}.ack'
        with (case / f'{label}.log').open('wb') as log:
            proc = subprocess.Popen([str(image), '--appimage-extract-and-run', '--show-after-update',
                                     '--update-ack=' + str(ack)], cwd=case, env=env, stdout=log, stderr=log)
            try:
                wait_until(lambda: ack.exists() or proc.poll() is not None, label)
                if ack.read_text().strip() != expected:
                    raise RuntimeError('Incorrect version acknowledgement')
                report[label] = stop_gui(channel)
                if proc.wait(timeout=20):
                    raise RuntimeError('Unclean shutdown')
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=15)
        check_data()

    try:
        info = release(version)
        if info.get('prerelease') or info.get('draft'):
            raise RuntimeError('Not a published baseline')
        old, report['baseline_sha256'] = download(info, f'Click-n-Translate-{version}-linux-x86_64.AppImage', case)
        if report['baseline_sha256'] != checksum:
            raise RuntimeError('The public AppImage changed')
        image = case / 'Переводчик экрана.AppImage'
        old.rename(image)
        image.chmod(0o755)
        start(image, version, 'baseline_pid')

        # Use the release helper to upgrade. Then let the candidate handle
        # an executable which fails immediately and recover the real GUI.
        broken = case / 'will-not-launch.AppImage'
        with candidate.open('rb') as binary:
            broken.write_bytes(binary.read(12))
        for mode, package, helper in [('upgrade', candidate, source), ('rollback', broken, ROOT)]:
            result = case / (mode + '.txt')
            args = [sys.executable, __file__, '--apply', str(helper), str(image), str(package),
                    new_version, str(result)]
            stage = Path(subprocess.check_output(args, cwd=case, env=env, timeout=60, text=True).strip())
            wait_until(lambda: result.exists() or not stage.exists(), mode, 150)
            if mode == 'rollback':
                if 'restored' not in result.read_text():
                    raise RuntimeError('Recovery not confirmed')
            elif result.exists():
                raise RuntimeError(result.read_text())
            report[mode + '_pid'] = stop_gui(channel)
            if digest(image) != report['candidate_sha256']:
                raise RuntimeError('Unexpected installed executable')
            check_data()
        start(image, new_version, 'restart_pid')
        report.update(status='passed', preferences_preserved=True, model_preserved=True,
                      history_entries_preserved={k: len(v) for k, v in histories.items()})
    except Exception as exc:
        report.update(status='failed', reason=repr(exc))
        raise
    finally:
        (case / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report), flush=True)


def main():
    if (sys.platform != 'linux' or os.environ.get('GITHUB_ACTIONS') != 'true'
            or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted'):
        raise SystemExit('Requires a disposable GitHub-hosted Linux runner')
    if sys.argv[1:2] == ['--apply']:
        apply_update(*sys.argv[2:])
        return
    sys.path.insert(0, str(ROOT / 'src'))
    from app_version import APP_VERSION
    if revision(ROOT) != os.environ['GITHUB_SHA']:
        raise RuntimeError('The staged application is not from this commit')
    candidate, = (ROOT / 'releases').glob('*linux-x86_64.AppImage')
    OUT.mkdir(parents=True)
    for version in BASELINES:
        # Keep the Unix socket path below the kernel's fixed length limit.
        with tempfile.TemporaryDirectory(prefix='cnt-mig-') as runtime:
            check_case(version, candidate.resolve(), APP_VERSION, runtime)


if __name__ == '__main__':
    main()
