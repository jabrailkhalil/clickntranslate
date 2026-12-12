"""Asset routing, hostile archives and the actual detached update transaction."""
import io
import os
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import zipfile
from unittest import mock
import pytest
import posix_update as update


def asset(name):
    return dict(name=name, browser_download_url='https://example.test/' + name)


@pytest.mark.parametrize('kind,arch,expected', [
    ('macos', 'arm64', 'macos-arm64.zip'), ('macos', 'x86_64', 'macos-x86_64.zip'),
    ('appimage', 'AMD64', 'linux-x86_64.AppImage'),
    ('appimage', 'aarch64', 'linux-aarch64.AppImage'),
    ('linux-dir', 'x86_64', 'linux-x86_64.tar.gz'),
])
def test_asset_is_exact_for_platform_format_and_architecture(kind, arch, expected):
    assets = [asset('Click-n-Translate-9.0-' + suffix) for suffix in (
        'macos-arm64.zip', 'macos-x86_64.zip', 'linux-x86_64.AppImage',
        'linux-aarch64.AppImage', 'linux-x86_64.tar.gz', 'windows-x64.zip')]
    assert update.pick_asset(assets, kind, arch)['name'].endswith(expected)
    assert update.pick_asset(assets, kind, 'riscv64') is None


@pytest.mark.parametrize('kind,name', [
    ('macos', 'Click-n-Translate-9.0-macos-arm64-symbols.zip'),
    ('linux-dir', 'Click-n-Translate-9.0-linux-arm64-models.tar.gz'),
])
def test_auxiliary_archive_is_not_a_system_update(kind, name):
    assert update.pick_asset([asset(name)], kind, 'arm64') is None


@pytest.mark.parametrize('name', ['../outside', '/tmp/outside', 'ok/../../outside'])
def test_mac_zip_rejects_paths_before_ditto_runs(tmp_path, name):
    archive = tmp_path / 'app.zip'
    with zipfile.ZipFile(archive, 'w') as output:
        output.writestr(name, 'unsafe')
    with pytest.raises(ValueError):
        update._validate_zip(archive)


def test_mac_zip_rejects_external_symlinks_but_accepts_internal_frameworks(tmp_path):
    for link, allowed in (('../../../../escape', False), ('Versions/Current/QtCore', True)):
        archive = tmp_path / 'app.zip'
        with zipfile.ZipFile(archive, 'w') as output:
            entry = zipfile.ZipInfo('App.app/Contents/Frameworks/QtCore.framework/QtCore')
            entry.create_system = 3
            entry.external_attr = (stat.S_IFLNK | 0o777) << 16
            output.writestr(entry, link)
        if allowed:
            update._validate_zip(archive)
        else:
            with pytest.raises(ValueError):
                update._validate_zip(archive)


def test_tar_symlink_cannot_overwrite_a_file_outside_staging(tmp_path):
    archive = tmp_path / 'linux.tar.gz'
    with tarfile.open(archive, 'w:gz') as output:
        link = tarfile.TarInfo('clickntranslate/escape')
        link.type = tarfile.SYMTYPE
        link.linkname = '../../victim'
        output.addfile(link)
        entry = tarfile.TarInfo('clickntranslate/escape/file')
        entry.size = 3
        output.addfile(entry, io.BytesIO(b'bad'))
    with pytest.raises((ValueError, tarfile.FilterError)):
        update._extract_linux(archive, tmp_path / 'unpack')
    assert not (tmp_path / 'victim').exists()


def test_mac_symlink_chain_cannot_escape_bundle(tmp_path):
    archive = tmp_path / 'app.zip'
    with zipfile.ZipFile(archive, 'w') as output:
        for name, target in (('App.app/B', '.'), ('App.app/A', 'B/../outside')):
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFLNK | 0o777) << 16
            output.writestr(entry, target)
    with pytest.raises(ValueError):
        update._validate_zip(archive)


def test_failed_preparation_leaves_installed_program_unchanged(tmp_path):
    image = tmp_path / 'app.AppImage'
    image.write_bytes(b'original')
    package = tmp_path / 'download.AppImage'
    package.write_bytes(b'not an AppImage')
    with pytest.raises(ValueError):
        update.prepare(package, '9.0.0', ('appimage', image))
    assert image.read_bytes() == b'original'
    assert not list(tmp_path.glob('.cnt-stage-*'))


@pytest.mark.parametrize('name', ['previous', 'apply.sh', 'ready', 'updater.log'])
def test_renamed_appimage_does_not_collide_with_runner_files(tmp_path, name):
    current = tmp_path / name
    current.write_bytes(b'old')
    download = tmp_path / 'new.AppImage'
    download.write_bytes(b'\x7fELF\x02\x01\x01\0AI\x02\0demo')
    plan = update.prepare(download, '1.8.4', ('appimage', current))
    with mock.patch.object(update.subprocess, 'Popen'):
        update.launch(plan, tmp_path / 'failure.txt')
    payload = Path(plan['payload'])
    assert payload.read_bytes() == download.read_bytes()
    assert payload.name not in {'previous', 'ready', 'apply.sh', 'updater.log', 'launch.log', 'failed'}
    assert Path(plan['target']) == current.resolve()
    assert current.read_bytes() == b'old'


def test_mac_verification_pins_the_installed_certificate_without_a_team_id():
    requirement = 'identifier "example.app" and certificate root = H"1234"'
    with mock.patch.object(update, '_command') as command:
        command.return_value.stdout = 'designated => ' + requirement + '\n'
        update._verify_mac_replacement(Path('/old.app'), Path('/new.app'), {})
        assert command.call_args.args[0] == [
            '/usr/bin/codesign', '--verify', '--strict',
            '-R', '=' + requirement, str(Path('/new.app'))]
        assert command.call_args_list[-2].args[0] == [
            '/usr/bin/codesign', '--verify', '--deep', '--strict', str(Path('/new.app'))]


def test_mac_verification_refuses_to_continue_without_an_installed_identity():
    with mock.patch.object(update, '_command') as command:
        command.return_value.stdout = 'no designated requirement\n'
        with pytest.raises(ValueError, match='signing requirement'):
            update._verify_mac_replacement(Path('/old.app'), Path('/new.app'), {})
        assert command.call_count == 1


def _shell():
    if sys.platform != 'win32':
        return '/bin/sh'
    git = shutil.which('git')
    if git:
        candidate = Path(git).parents[1] / 'usr/bin/sh.exe'
        if candidate.is_file():
            return str(candidate)
    pytest.skip('A POSIX shell is required for the real update transaction')


@pytest.mark.parametrize('boundary,can_report,can_log', [
    ('before', True, True), ('after', True, True), ('before', False, True), ('occupied', True, True),
    ('after', True, False), ('before', False, False),
])
def test_rollback_at_rename_boundary_relaunches_the_old_program(tmp_path, boundary, can_report, can_log):
    current = tmp_path / "my folder"
    stage = tmp_path / '.cnt-stage-test'
    payload = stage / 'payload'
    current.mkdir()
    payload.mkdir(parents=True)
    if not can_log:
        # Force open() to fail even under privileged CI users, without filling a disk.
        (stage / 'recovery.log').mkdir()
    original = current / 'clickntranslate'
    original.write_text('#!/bin/sh\nprintf restored > "$0.restored"\n', newline='\n')
    original.chmod(0o755)
    (current / '.my-data').write_bytes(b'notes')
    (current / 'data').mkdir()
    (current / 'data' / 'history').write_bytes(b'old history')
    (payload / 'clickntranslate').write_text('new version')
    # Simulate the shell handling a termination directly before/after mv,
    # before it can run any assignment following the rename.
    runner = stage / 'apply.sh'
    script = """
mv() {
    if [ "$1" = "$payload" ] && [ "$2" = "$target" ]; then
        printf hit > "$stage/at-boundary"
        if [ "$boundary" = after ]; then command mv "$@"; fi
        if [ "$boundary" = occupied ]; then
            mkdir "$target"
            printf external > "$target/other.txt"
        fi
        exit 1
    fi
    command mv "$@"
}
"""
    runner.write_text('boundary=' + boundary + '\n' + script + update.RUNNER, newline='\n')
    report = tmp_path / 'failure.txt' if can_report else tmp_path / 'unavailable' / 'failure.txt'
    args = [str(runner), str(current), str(payload), str(stage), 'clickntranslate',
            '9.0.0', '2147483647', 'linux-dir', str(report)]
    shell = _shell()
    env = os.environ.copy()
    if sys.platform == 'win32':
        args = [arg.replace('\\', '/') for arg in args]
        env['PATH'] = str(Path(shell).parent) + os.pathsep + env['PATH']
    completed = subprocess.run([shell, *args], capture_output=True, text=True, timeout=15, env=env)
    assert (stage / 'at-boundary').is_file(), completed.stderr
    assert completed.returncode == 1, completed.stderr
    if boundary == 'occupied':
        assert [p.name for p in current.iterdir()] == ['other.txt']
        assert (current / 'other.txt').read_text() == 'external'
        backup = stage / 'previous'
        assert 'printf restored' in (backup / 'clickntranslate').read_text()
        assert (backup / 'data' / 'history').read_bytes() == b'old history'
        assert (backup / '.my-data').read_bytes() == b'notes'
        assert 'previous' in report.read_text()
        return
    assert 'printf restored' in original.read_text()
    assert not (current / 'previous').exists()
    assert (current / '.my-data').read_bytes() == b'notes'
    assert (current / 'data' / 'history').read_bytes() == b'old history'
    if can_report:
        assert 'restored' in report.read_text()
    marker = original.with_suffix('.restored')
    deadline = time.monotonic() + 2
    while not marker.is_file() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert marker.is_file(), completed.stderr


@pytest.mark.parametrize('confirm', [True, False, 'crash'])
def test_real_runner_updates_or_rolls_back_and_preserves_user_data(tmp_path, confirm):
    shell = _shell()
    # Use spaces and apostrophes to exercise the actual shell argument boundary.
    current = tmp_path / "my app's folder"
    stage = tmp_path / '.cnt-stage-test'
    payload = stage / 'payload'
    current.mkdir()
    (current / "personal notes.txt").write_text('personal file')
    (current / '.private').write_text('hidden file')
    payload.mkdir(parents=True)
    for item in ('data', 'ocr', 'translators'):
        (current / item).mkdir()
        (current / item / 'marker').write_text('keep me')
    old = current / 'clickntranslate'
    old.write_text('#!/bin/sh\nprintf restored > "$0.restored"\n', newline='\n')
    old.chmod(0o755)
    new = payload / 'clickntranslate'
    # The executable confirms GUI-ready through exactly the production argument.
    script = '#!/bin/sh\n'
    if confirm:
        script += 'for arg in "$@"; do case "$arg" in --update-ack=*) printf 9.0.0 > "${arg#*=}";; esac; done\n'
        script += 'sleep 1\nexit 1\n' if confirm == 'crash' else 'sleep 15\n'
    else:
        script += 'exit 1\n'
    new.write_text(script, newline='\n')
    new.chmod(0o755)
    runner = stage / 'apply.sh'
    runner.write_text(update.RUNNER, newline='\n')
    result = tmp_path / 'result.txt'
    args = [shell, str(runner), str(current), str(payload), str(stage), 'clickntranslate',
            '9.0.0', '2147483647', 'linux-dir', str(result)]
    # MSYS converts Windows absolute positional arguments for POSIX commands.
    if sys.platform == 'win32':
        args = [args[0], *[a.replace('\\', '/') for a in args[1:]]]
    env = os.environ.copy()
    if sys.platform == 'win32':
        # The bundled Git runtime has coreutils but no sleep. Supply a tiny
        # test-only sleep command; production runs system /bin utilities.
        utility = tmp_path / 'test-utils'
        utility.mkdir()
        (utility / 'sleep').write_text('#!/bin/sh\n"' + sys.executable.replace('\\', '/') +
            '" -c "import sys,time;time.sleep(float(sys.argv[1]))" "$1"\n', newline='\n')
        env['PATH'] = str(utility) + os.pathsep + str(Path(shell).parent) + os.pathsep + env['PATH']
    completed = subprocess.run(args, capture_output=True, text=True, timeout=30, env=env)
    assert completed.returncode == (0 if confirm is True else 1), completed.stderr
    for item in ('data', 'ocr', 'translators'):
        assert (current / item / 'marker').read_text() == 'keep me'
    assert (current / "personal notes.txt").read_text() == 'personal file'
    assert (current / '.private').read_text() == 'hidden file'
    if confirm is True:
        assert old.read_text() == script
        assert not result.exists()
        assert not stage.exists()
    else:
        assert 'restored' in result.read_text()
        assert 'printf restored' in old.read_text()


@pytest.mark.skipif(sys.platform == 'win32', reason='requires the real POSIX launcher')
def test_macos_rollback_relaunches_the_old_executable_if_the_update_renamed_it(tmp_path, monkeypatch):
    """The restored application must be started by its own name, not the failed update's."""
    def bundle(root, filename, version, script):
        executable = root / 'Contents' / 'MacOS' / filename
        executable.parent.mkdir(parents=True)
        (root / 'Contents' / 'Info.plist').write_bytes(plistlib.dumps({
            'CFBundleIdentifier': 'io.github.clickntranslate.qa',
            'CFBundleShortVersionString': version, 'CFBundleExecutable': filename,
        }))
        executable.write_text(script)
        executable.chmod(0o755)
        return executable

    current = tmp_path / 'ClicknTranslate.app'
    old = bundle(current, 'ClicknTranslate', '1.8.3',
                 '#!/bin/sh\nprintf "%s" "$1" > "$0.restarted"\n')
    candidate = tmp_path / 'fixture' / current.name
    new = bundle(candidate, 'ClicknTranslateNew', '1.8.4',
                 '#!/bin/sh\nprintf started > "$0.started"\nexit 1\n')
    archive = tmp_path / 'candidate.zip'
    with zipfile.ZipFile(archive, 'w') as package:
        for file in candidate.rglob('*'):
            if file.is_file():
                package.write(file, file.relative_to(candidate.parent))

    def extract(command, _env):
        assert command[:4] == ['/usr/bin/ditto', '-x', '-k', str(archive)]
        shutil.copytree(candidate, Path(command[4]) / candidate.name)

    with mock.patch.object(update, '_command', side_effect=extract), \
            mock.patch.object(update, '_verify_mac_replacement') as verify:
        plan = update.prepare(archive, '1.8.4', ('macos', current))
        verify.assert_called_once()

    # Await the real subprocess (normally detached); the original parent is
    # represented by a PID beyond the host range so the transaction can start.
    workers = []
    original_popen = subprocess.Popen
    def remember(*args, **kwargs):
        process = original_popen(*args, **kwargs)
        workers.append(process)
        return process

    result = tmp_path / 'transaction-result.txt'
    with mock.patch.object(update.os, 'getpid', return_value=2147483647), \
            mock.patch.object(update.subprocess, 'Popen', side_effect=remember):
        update.launch(plan, result)
    assert workers[0].wait(timeout=12) == 1
    assert 'restored' in result.read_text()
    assert old.is_file() and not (current / new.relative_to(candidate)).exists()
    assert (Path(plan['stage']) / 'failed' / new.relative_to(candidate)).with_suffix('.started').read_text() == 'started'
    marker = old.with_suffix('.restarted')
    deadline = time.monotonic() + 2
    while not marker.is_file() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert marker.read_text() == '--show-after-update'


def test_no_replacement_for_source_or_distro_binary(tmp_path):
    with mock.patch.object(sys, 'frozen', False, create=True):
        assert update.update_target('darwin') is None
    with mock.patch.object(sys, 'frozen', True, create=True), \
         mock.patch.object(sys, 'executable', '/usr/bin/clickntranslate'), \
         mock.patch('platform_support.appimage_path', return_value=''):
        assert update.update_target('linux') is None
