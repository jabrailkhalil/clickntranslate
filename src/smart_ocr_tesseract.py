"""Run all area segmentation modes in one disposable process, using local Tesseract.

The parent owns a lease on the installed generation. The child uses only the
standard library and does not import Qt, any user site packages or app state.
"""
import json
import os
from pathlib import Path
import sys

_HEADER = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'
_DLL = 'libtesseract-5.dll'
# Only the component for which this binding was evaluated. Unknown SDKs use
# their signed CLI as before. No system or PATH-based library discovery.
_DIGEST = '54d54528b453ce3a5ba79487687f8df43e7b194b9ea97beba74200453fe1fb46'
_MAX_BYTES = 16 * 1024 * 1024


def _check_library(folder, language):
    import hashlib
    if language not in ('eng', 'rus'):
        raise ValueError('unsupported local language')
    lib = folder / _DLL
    if lib.is_symlink() or lib.stat().st_size != 3501048:
        raise ValueError('unsupported local library')
    if hashlib.sha256(lib.read_bytes()).hexdigest() != _DIGEST:
        raise ValueError('unsupported OCR runtime')
    return lib


def _native(folder, language, manifest):
    import ctypes as c
    lib = _check_library(folder, language)
    # Search dependencies only beside the approved DLL and in System32.
    sdk = c.CDLL(str(lib), winmode=0x100 | 0x800)
    ptr, integer, string = c.c_void_p, c.c_int, c.c_char_p
    def function(name, result, *args):
        method = getattr(sdk, name)
        method.argtypes, method.restype = args, result
        return method
    create = function('TessBaseAPICreate', ptr)
    start = function('TessBaseAPIInit2', integer, ptr, string, string, integer)
    psm = function('TessBaseAPISetPageSegMode', None, ptr, integer)
    image = function('TessBaseAPISetImage', None, ptr, string, integer, integer, integer, integer)
    tsv = function('TessBaseAPIGetTsvText', ptr, ptr, integer)
    release = function('TessDeleteText', None, ptr)
    clear = function('TessBaseAPIClear', None, ptr)
    reset = function('TessBaseAPIClearAdaptiveClassifier', None, ptr)
    destroy = function('TessBaseAPIDelete', None, ptr)
    handle = create()
    if not handle:
        raise RuntimeError('Tesseract allocation failed')
    try:
        if start(handle, str(folder / 'tessdata').encode(), language.encode('ascii'), 1):
            raise RuntimeError('Tesseract initialization failed')
        output = []
        with open('frames.bin', 'rb') as stream:
            for w, h, modes in manifest:
                raw = stream.read(w*h)
                if len(raw) != w*h:
                    raise ValueError('truncated crop')
                rows = {}
                for mode in modes:
                    psm(handle, mode)
                    image(handle, raw, w, h, 1, w)
                    result = tsv(handle, 0)
                    if not result:
                        raise ValueError('no TSV result')
                    try:
                        rows[mode] = c.string_at(result).decode('utf8')
                    finally:
                        release(result)
                        clear(handle)
                        reset(handle)
                output.append(rows)
        return output
    finally:
        destroy(handle)


def _parse(payload, manifest):
    from component_runtime import _tesseract_batch_pages
    result = json.loads(payload)
    if not isinstance(result, list) or len(result) != len(manifest):
        raise ValueError('missing Tesseract variants')
    pages = []
    for row, (_, _, modes) in zip(result, manifest):
        if not isinstance(row, dict) or set(row) != {str(x) for x in modes}:
            raise ValueError('missing Tesseract layouts')
        pages.append({m: _tesseract_batch_pages(_HEADER + row[str(m)], 1)[0] for m in modes})
    return pages


def grouped(variants, command, directory, language, order, cancel):
    """Called under tesseract_lease. Return None to use conventional batches."""
    if sys.platform != 'win32' or getattr(sys, 'frozen', False) or language not in ('eng', 'rus'):
        return None
    import tempfile
    import subprocess
    from component_catalog import native_data_path
    from component_runtime import run_cancellable, tesseract_generation, worker_environment
    from native_worker_client import check_cancel
    active = tesseract_generation(command)
    if not active or active[2].get('upstream') != '5.5.3.20260724':
        return None
    home = Path(native_data_path(active[1])) / 'runtime'
    if Path(native_data_path(directory)) != home / 'tessdata' or not (home / _DLL).is_file():
        return None
    manifest = [(im.width, im.height, order(im.width, im.height)) for _, im in variants]
    if (not 1 <= len(manifest) <= 4 or sum(w*h for w, h, _ in manifest) > _MAX_BYTES
            or not any(len(modes) > 1 for _, _, modes in manifest)):
        return None
    check_cancel(cancel)
    env = worker_environment()
    env.pop('TESSDATA_PREFIX', None)
    env['OMP_THREAD_LIMIT'] = '1'
    with tempfile.TemporaryDirectory(prefix='clickn_area_') as work:
        with (Path(work) / 'frames.bin').open('wb') as stream:
            for _, im in variants:
                check_cancel(cancel)
                stream.write((im if im.mode == 'L' else im.convert('L')).tobytes())
        result = run_cancellable(
            [sys.executable, '-I', '-S', '-B', str(Path(__file__).resolve()),
             str(home), language, json.dumps(manifest)], timeout=45, cwd=work, env=env,
            check_cancel=lambda: check_cancel(cancel), capture_output=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        check_cancel(cancel)
        if result.returncode:
            raise RuntimeError('Tesseract single-process mode unavailable')
        return _parse(result.stdout, manifest)


if __name__ == '__main__':
    if sys.platform != 'win32':
        raise SystemExit(2)
    import ctypes
    ctypes.windll.kernel32.SetErrorMode(0x8003)
    response = _native(Path(sys.argv[1]), sys.argv[2], json.loads(sys.argv[3]))
    sys.stdout.buffer.write(json.dumps(response, ensure_ascii=True).encode('ascii'))
