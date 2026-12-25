"""Assemble SignPath inputs and validate returned test binaries without changing trust stores."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from release_manifest import MANIFEST, verify_manifest, write_manifest

PROGRAM = (
    'ClicknTranslate.exe', 'app/ClicknTranslateApp.exe', 'app/_internal/ArgosWorker.exe',
    'app/_internal/OcrWorker.exe', 'app/_internal/ClicknTranslateUpdater.exe',
)
STAGE = ROOT / 'releases/windows-ci/ClicknTranslate'
BUILD = ROOT / 'build/signpath'


def uninstaller(directory):
    # Inno 6.7 uses .e32 for the unsigned PE stub and .exe after installation.
    files = [*directory.glob('uninst-*.e32'), *directory.glob('unins*.exe')]
    if len(files) != 1:
        raise ValueError(f'Expected one Inno uninstaller in {directory}, found {files}')
    return files[0]


def check_set(directory, expected):
    paths = list(directory.rglob('*'))
    if any(p.is_symlink() or getattr(p.lstat(), 'st_file_attributes', 0) &
           stat.FILE_ATTRIBUTE_REPARSE_POINT for p in paths):
        raise ValueError('Links are not allowed in signing artifacts')
    actual = {p.relative_to(directory).as_posix() for p in paths if p.is_file()}
    if actual != set(expected):
        raise ValueError(f'Unexpected signing files: {actual ^ set(expected)}')


def prepare(files, directory, configuration):
    ns = '{http://signpath.io/artifact-configuration/v1}'
    config = ET.parse(Path(__file__).with_name(configuration + '.xml')).getroot()
    archive, = config
    if (archive.tag != ns + 'zip-file' or [item.get('path') for item in archive] != list(files)
            or any(item.tag != ns + 'pe-file' or len(item) != 1 or
                   item[0].tag != ns + 'authenticode-sign' for item in archive)):
        raise ValueError('SignPath configuration does not match the executable list')
    directory.mkdir(parents=True, exist_ok=False)
    for name, file in files.items():
        dest = directory / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, dest)
    check_set(directory, files)


def verify_signed(file, expected_sha256, original=None):
    import lief

    if not re.fullmatch('[a-fA-F0-9]{64}', expected_sha256):
        raise ValueError('Missing test certificate SHA-256 fingerprint')
    binary = lief.PE.parse(str(file))
    if binary is None or len(binary.signatures) != 1:
        raise ValueError(f'Expected one Authenticode signature on {file}')
    signature = binary.signatures[0]
    if (len(signature.signers) != 1 or signature.digest_algorithm != lief.PE.ALGORITHMS.SHA_256
            or binary.verify_signature() != lief.PE.Signature.VERIFICATION_FLAGS.OK):
        raise ValueError(f'Invalid Authenticode signature on {file}')
    signer = signature.signers[0].cert
    if signer is None or hashlib.sha256(bytes(signer.raw)).hexdigest() != expected_sha256.lower():
        raise ValueError(f'Wrong SignPath test certificate on {file}')
    if original is not None:
        # Authenticode adds alignment padding before the certificate table.
        raw = original.read_bytes()
        unsigned = lief.PE.parse(raw + bytes(-len(raw) % 8))
        if (unsigned is None or unsigned.has_signatures or
                unsigned.authentihash_sha256 != binary.authentihash_sha256):
            raise ValueError(f'Signed payload differs from the submitted file: {file}')
    print(f'Verified test signature: {file.name}')


def apply(files, unsigned, signed, fingerprint):
    check_set(unsigned, files)
    check_set(signed, files)
    for name in files:
        verify_signed(signed / name, fingerprint, unsigned / name)
    # Never copy a partial response or replace a third-party file.
    for name, dest in files.items():
        shutil.copyfile(signed / name, dest)


def refresh_manifest(stage, version):
    # Windows refuses to truncate the hidden manifest created by stage_release.
    path = stage / MANIFEST
    hidden = getattr(path.stat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_HIDDEN
    if hidden:
        subprocess.run(['attrib.exe', '-H', str(path)], check=True)
    try:
        write_manifest(stage, version)
    finally:
        if hidden:
            subprocess.run(['attrib.exe', '+H', str(path)], check=True)
    verify_manifest(stage, version)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare-program', 'apply-program', 'prepare-installer',
                                           'apply-installer', 'verify-install'])
    args = parser.parse_args()
    version = os.environ['APP_VERSION']
    fingerprint = os.environ.get('SIGNPATH_TEST_CERT_SHA256', '')
    if args.action == 'verify-install':
        target = Path(os.environ['RUNNER_TEMP']) / 'ClicknTranslate'
        verify_manifest(target, version)
        for file in [*(target / name for name in PROGRAM), uninstaller(target)]:
            verify_signed(file, fingerprint)
        return
    if args.action.endswith('-program'):
        kind = 'program'
        files = {name: STAGE / name for name in PROGRAM}
        files['Uninstaller.exe'] = uninstaller(BUILD / 'inno')
    else:
        kind = 'installer'
        out = ROOT / 'releases' / os.environ['OUTPUT_NAME']
        files = {'Installer.exe': out / f'Click-n-Translate-{version}-windows-x64-installer.exe'}
    unsigned = BUILD / (kind + '-input')
    if args.action.startswith('prepare-'):
        verify_manifest(STAGE, version)
        prepare(files, unsigned, 'windows-' + kind)
    else:
        apply(files, unsigned, BUILD / (kind + '-signed'), fingerprint)
        if kind == 'program':
            refresh_manifest(STAGE, version)


if __name__ == '__main__':
    main()
