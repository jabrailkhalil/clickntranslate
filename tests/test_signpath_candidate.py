from pathlib import Path
import hashlib
import shutil
import stat
import subprocess
import sys

import pytest

from tools.signpath import candidate as sp


def inputs(tmp_path):
    files = {name: tmp_path / 'stage' / name for name in sp.PROGRAM}
    files['Uninstaller.exe'] = tmp_path / 'inno/uninst-6.7.1-419e692798.e32'
    for name, file in files.items():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(name.encode())
    (tmp_path / 'stage/app/_internal/third-party.dll').write_bytes(b'upstream')
    sp.prepare(files, tmp_path / 'input', 'windows-program')
    return files


def test_separate_matching_artifact_configurations(tmp_path):
    files = inputs(tmp_path)
    assert sp.uninstaller(tmp_path / 'inno') == files['Uninstaller.exe']
    assert len(files) == 6
    assert not (tmp_path / 'input/app/_internal/third-party.dll').exists()
    sp.prepare({'Installer.exe': files['ClicknTranslate.exe']}, tmp_path / 'setup', 'windows-installer')
    assert [p.name for p in (tmp_path / 'setup').iterdir()] == ['Installer.exe']


@pytest.mark.parametrize('bad', ['extra', 'missing', 'invalid'])
def test_invalid_response_cannot_partially_replace_stage(tmp_path, monkeypatch, bad):
    files = inputs(tmp_path)
    new = tmp_path / 'new'
    shutil.copytree(tmp_path / 'input', new)
    (new / 'ClicknTranslate.exe').write_bytes(b'new')
    if bad == 'extra':
        (new / 'unexpected.dll').write_bytes(b'upstream')
    elif bad == 'missing':
        (new / 'Uninstaller.exe').unlink()

    def verify(file, fingerprint, original):
        if file.name == 'Uninstaller.exe':
            raise ValueError('bad signature')

    monkeypatch.setattr(sp, 'verify_signed', verify)
    with pytest.raises(ValueError):
        sp.apply(files, tmp_path / 'input', new, 'test')
    assert all(file.read_bytes() == name.encode() for name, file in files.items())


def test_refresh_updates_checksums_and_preserves_manifest_attributes(tmp_path):
    files = inputs(tmp_path)
    stage = tmp_path / 'stage'
    (stage / 'app/_internal/base_library.zip').write_bytes(b'base')
    sp.write_manifest(stage, '1.8.3')
    manifest = stage / sp.MANIFEST
    if sys.platform == 'win32':
        subprocess.run(['attrib.exe', '+H', str(manifest)], check=True)
    files['ClicknTranslate.exe'].write_bytes(b'changed by signing')
    with pytest.raises(ValueError):
        sp.verify_manifest(stage, '1.8.3')
    sp.refresh_manifest(stage, '1.8.3')
    assert sp.verify_manifest(stage, '1.8.3') == 7
    if sys.platform == 'win32':
        assert manifest.stat().st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN


def test_authenticode_verification_checks_signer_and_content(tmp_path):
    if sys.platform != 'win32':
        pytest.skip('Uses the signed Windows Python launcher as a fixture')
    lief = pytest.importorskip('lief')
    python = Path(sys.executable)
    pe = lief.PE.parse(str(python))
    if pe is None or len(pe.signatures) != 1:
        pytest.skip('This Python distribution does not provide a single signed executable')
    pin = hashlib.sha256(bytes(pe.signatures[0].signers[0].cert.raw)).hexdigest()
    sp.verify_signed(python, pin)
    with pytest.raises(ValueError, match='Wrong SignPath'):
        sp.verify_signed(python, '0' * 64)
    changed = bytearray(python.read_bytes())
    changed[pe.sections[0].offset] ^= 1
    damaged = tmp_path / 'changed.exe'
    damaged.write_bytes(changed)
    with pytest.raises(ValueError, match='Invalid Authenticode'):
        sp.verify_signed(damaged, pin)
