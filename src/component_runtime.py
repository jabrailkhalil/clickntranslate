"""Bridge between the trusted component store and existing OCR UI/workers."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import csv
import io
import time
from contextlib import contextmanager, nullcontext

from component_catalog import (ComponentError, choose_bundle, component_store_path,
                               trusted_catalog, safe_relative, materialize_bundle, runtime_command, native_data_path)
from component_store import ComponentStore


def managed_install_supported():
    from component_catalog import current_platform
    target = current_platform()
    return (target['os'] in ('windows','macos','linux')
            and target['arch'] in ('x86_64','arm64'))


def managed_runtime(engine='rapidocr'):
    components = {'rapidocr':'ocr.rapidocr', 'tesseract':'ocr.tesseract', 'argos':'translation.argos',
                  'hymt':'translation.hymt', 'easyocr':'ocr.easyocr'}
    if engine not in components:
        return None
    try:
        runtime = ComponentStore(component_store_path()).active(components[engine])
        if runtime:
            from component_catalog import current_platform
            target = current_platform()
            if any(runtime['receipt'].get(key) != target[key] for key in ('os', 'arch')):
                return None  # copied portable profile from another operating system
            if runtime['receipt'].get('contract',1) >= 3:
                from app_version import APP_VERSION
                receipt=runtime['receipt']
                choose_bundle({'bundles':[dict(receipt,id=receipt['bundle'])]},receipt['component'],APP_VERSION,
                              channel=receipt['channel'],target=target)
        return runtime
    except (ComponentError, KeyError, TypeError, ValueError):
        # Corrupt receipt fields and compatibility constraints are damaged
        # optional installs too; they must not prevent the settings UI opening.
        return None


def worker_environment(*, managed=True):
    """Scrub local children; managed runtimes use only their approved model tree."""
    import platform_support
    environment = platform_support.system_subprocess_env()
    for name in ('PYTHONPATH', 'PYTHONHOME', 'PYTHONSTARTUP', 'PYTHONUSERBASE', '__PYVENV_LAUNCHER__',
                 'LD_PRELOAD', 'LD_AUDIT', 'LD_LIBRARY_PATH', 'DYLD_INSERT_LIBRARIES',
                 'DYLD_LIBRARY_PATH', 'DYLD_FRAMEWORK_PATH',
                 'CLICKNTRANSLATE_UPDATE_TOKEN',
                 'GITHUB_TOKEN', 'GH_TOKEN', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY',
                 'GEMINI_API_KEY', 'DEEPL_API_KEY'):
        environment.pop(name, None)
    if managed:
        environment.pop('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR', None)
    environment.pop('CLICKNTRANSLATE_OCR_LEASE', None)
    environment['PYTHONNOUSERSITE'] = '1'
    environment['PYTHONDONTWRITEBYTECODE'] = '1'
    return environment


def source_ocr_adapter_command(runtime):
    """Use current source code without changing an installed approved runtime.

    Frozen apps keep their receipt's adapter contract. Source previews can
    exercise the new adapter with exactly the already-installed pinned SDK.
    Unknown SDK revisions retain their own adapter instead of guessing ABI.
    """
    import sys
    if getattr(sys, 'frozen', False) or sys.platform != 'win32':
        return None
    from rapidocr_models import RAPIDOCR_VERSION
    receipt = runtime.get('receipt', {})
    entry = Path(__file__).resolve().with_name('ocr_runtime_entry.py')
    if (receipt.get('component') != 'ocr.rapidocr' or receipt.get('upstream') != RAPIDOCR_VERSION
            or len(runtime.get('command', [])) != 2 or not entry.is_file()):
        return None
    return [runtime['command'][0], str(entry)]


def smart_ocr_adapter_command(runtime):
    """Match the local reader to the installed model generation, without a probe."""
    import sys
    if not getattr(sys, 'frozen', False):
        return source_ocr_adapter_command(runtime)
    if sys.platform != 'win32':
        return None
    from rapidocr_models import RAPIDOCR_VERSION
    receipt = runtime.get('receipt', {})
    if (receipt.get('component') != 'ocr.rapidocr' or receipt.get('upstream') != RAPIDOCR_VERSION
            or len(runtime.get('command', [])) != 2):
        return None
    # The packaged worker knows our line protocol. The older adapter and the
    # signed generation remain untouched. Only its leased model files are read.
    from ocr import _native_ocr_worker_command
    return _native_ocr_worker_command() or None


def communicate_cancellable(process, *, timeout, check_cancel):
    """Drain both pipes even on cancellation, before the caller removes input files."""
    completed = False
    try:
        deadline = time.monotonic() + timeout
        while True:
            check_cancel()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ComponentError('validation_failed', 'Native worker timeout')
            try:
                output = process.communicate(timeout=min(.05, remaining))
            except subprocess.TimeoutExpired:
                continue
            completed = True
            check_cancel()
            return output
    finally:
        if not completed:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=10)


def run_cancellable(command, *, timeout, check_cancel=lambda: None, **kwargs):
    kwargs.pop('capture_output', None)
    kwargs.setdefault('stdout', subprocess.PIPE)
    kwargs.setdefault('stderr', subprocess.PIPE)
    check_cancel()
    process = subprocess.Popen(command, **kwargs)
    stdout, stderr = communicate_cancellable(process, timeout=timeout, check_cancel=check_cancel)
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def validate_rapidocr(folder, receipt, check_cancel=lambda:None):
    folder = Path(folder)
    command = runtime_command(folder,receipt)
    with tempfile.TemporaryDirectory(prefix='clickntranslate_component_probe_') as temporary:
        request = Path(temporary) / 'request.json'
        request.write_text(json.dumps({'action': 'validate', 'engine': 'rapidocr',
            'root_dir': str(folder), 'allow_download': False}), encoding='utf-8')
        result = run_cancellable([*command, str(request)], check_cancel=check_cancel, capture_output=True, text=True,
            encoding='utf-8', errors='replace', timeout=180,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), env=worker_environment())
        try:
            payload = json.loads(result.stdout)
        except ValueError as exc:
            raise ComponentError('validation_failed', 'invalid worker response') from exc
        if not isinstance(payload, dict):
            raise ComponentError('validation_failed', 'invalid worker response')
        if result.returncode or payload.get('error'):
            raise ComponentError('validation_failed', str(payload.get('error') or 'worker exit')[:300])
        if payload.get('available') is not True:
            raise ComponentError('validation_failed', 'invalid worker response')
        return payload


def install_rapidocr(download, *, check_cancel=lambda: None, progress=lambda *_: None,
                     channel=None, root=None, catalog_loader=trusted_catalog):
    from app_version import APP_VERSION
    store = ComponentStore(root or component_store_path())
    with store.lock():
        check_cancel()
        catalog = catalog_loader(store.root)
        try:
            old = store.active('ocr.rapidocr')
        except ComponentError:
            old = store.describe('ocr.rapidocr')  # keep the saved selection while repairing a runtime
        bundle = choose_bundle(catalog, 'ocr.rapidocr', APP_VERSION,
            channel=channel or os.environ.get('CLICKNTRANSLATE_COMPONENT_CHANNEL', 'stable'),
            languages=old['receipt']['languages'] if old else ())
        return store.install(catalog, bundle, download,
            lambda folder,receipt:validate_rapidocr(folder,receipt,check_cancel),check_cancel,progress)


def tesseract_generation(command, root=None):
    """Identify an app-owned command, including a still-leased previous version."""
    store = ComponentStore(root or component_store_path())
    path = Path(command).resolve()
    parent = store.root / 'generations'
    if os.name == 'nt' and not path.is_relative_to(parent):
        # A regular Win32 spelling of the same installed command still needs
        # the store's extended-path lease and its signed model selection.
        ordinary = Path(native_data_path(parent))
        if path.is_relative_to(ordinary):
            path = parent / path.relative_to(ordinary)
    if not path.is_relative_to(parent):
        return None
    relative = path.relative_to(parent)
    if len(relative.parts) < 3:
        raise ComponentError('invalid_generation')
    folder = store.generation(relative.parts[0])
    try:
        receipt = json.loads((folder / 'receipt.json').read_text(encoding='utf-8'))
        if (receipt['component'] != 'ocr.tesseract' or receipt['generation'] != folder.name
                or Path(runtime_command(folder, receipt)[0]).resolve() != path):
            raise ComponentError('installed_component_damaged', 'Tesseract receipt')
    except (OSError, ValueError, KeyError) as error:
        raise ComponentError('installed_component_damaged', 'Tesseract receipt') from error
    return store, folder, receipt


@contextmanager
def tesseract_lease(command):
    generation = tesseract_generation(command)
    with generation[0].lease(generation[1].name) if generation else nullcontext():
        yield


def validate_tesseract(folder, receipt, check_cancel=lambda: None):
    """Actually initialize every installed recognizer before atomic activation."""
    from PIL import Image, ImageDraw
    folder = Path(folder)
    command = runtime_command(folder, receipt)
    data = folder / 'runtime/tessdata'
    if {path.stem for path in data.glob('*.traineddata')} != set(receipt['languages']):
        raise ComponentError('validation_failed', 'Tesseract model set')
    environment = worker_environment()
    environment.pop('TESSDATA_PREFIX', None)
    kwargs = dict(capture_output=True, text=True, encoding='utf-8', errors='replace',
                  timeout=45, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), env=environment)
    result = run_cancellable([*command, '--version'], check_cancel=check_cancel, **kwargs)
    prefix = receipt.get('version_prefix', 'tesseract ')
    if result.returncode or not result.stdout.startswith(prefix):
        raise ComponentError('validation_failed', 'Tesseract version')
    with tempfile.TemporaryDirectory(prefix='clickntranslate_tesseract_probe_') as temporary:
        image = Image.new('RGB', (500, 100), 'white')
        ImageDraw.Draw(image).text((20, 30), '12345 OCR test', fill='black')
        probe = Path(temporary) / 'probe.png'
        image.save(probe)
        for language in receipt['languages']:
            check_cancel()
            result = run_cancellable([*command, str(probe), 'stdout', '--tessdata-dir', native_data_path(data),
                '-l', language, '--oem', '1', '--psm', '6'], check_cancel=check_cancel, **kwargs)
            if result.returncode:
                raise ComponentError('validation_failed', f'Tesseract {language}')


def tesseract_row_options(language):
    """Keep Arabic diacritics from causing an entire short row to be rejected as noise."""
    return ('-c', 'textord_noise_rejrows=0') if language == 'ara' else ()


def recognize_tesseract(image, command, data_dir, language, psm, positions=False, *, cancel_check=None):
    """Pass model paths as argv entries, including Windows paths with spaces.

    pytesseract's Windows config-string splitting can retain literal quotes in
    --tessdata-dir. A direct native call also avoids its global command/env state.
    """
    runner, options = subprocess.run, {}
    if cancel_check is not None:
        from native_worker_client import check_cancel
        check_cancel(cancel_check)
        runner, options = run_cancellable, {'check_cancel': lambda: check_cancel(cancel_check)}
    with tempfile.TemporaryDirectory(prefix='clickntranslate_tesseract_') as temporary:
        source = Path(temporary) / 'input.png'
        image.save(source)
        environment = worker_environment()
        environment.pop('TESSDATA_PREFIX', None)
        result = runner([command, str(source), 'stdout', '--tessdata-dir', native_data_path(data_dir),
            '-l', language, '--oem', '1', '--psm', str(psm), *tesseract_row_options(language),
            'tsv' if positions else 'txt'],
            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=45,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), env=environment, **options)
        if result.returncode:
            raise ComponentError('ocr_failed', f'Tesseract exit {result.returncode}')
        if not positions:
            return result.stdout
        # Tesseract emits literal quotes. CSV quoting merges words (and all
        # intervening TSV coordinates) when a recognized line starts with ".
        rows = list(csv.DictReader(io.StringIO(result.stdout), delimiter='\t', quoting=csv.QUOTE_NONE))
        columns = ('text', 'left', 'top', 'width', 'height')
        if rows and not set(columns).issubset(rows[0]):
            raise ComponentError('ocr_failed', 'invalid TSV')
        columns += tuple(name for name in ('page_num', 'block_num', 'par_num', 'line_num', 'conf')
                         if rows and name in rows[0])
        return {name: [(int(row[name]) if name in ('left', 'top', 'width', 'height') else row[name])
                       for row in rows] for name in columns}


def _tesseract_batch_pages(output, count):
    """Split consecutive TSV pages, including the header row of a blank page."""
    reader = csv.DictReader(io.StringIO(output), delimiter='\t', quoting=csv.QUOTE_NONE)
    names = reader.fieldnames or ()
    coords = ('left', 'top', 'width', 'height')
    columns = ('text', *coords, 'page_num')
    if len(set(names)) != len(names) or (count > 1 and 'level' not in names) or not set(columns).issubset(names):
        raise ComponentError('ocr_failed', 'invalid batch TSV header')
    columns += tuple(name for name in ('block_num', 'par_num', 'line_num', 'conf') if name in names)
    pages = []
    try:
        for row in reader:
            if None in row or None in row.values():
                raise ValueError
            number = row['page_num']
            if number == str(len(pages) + 1) and len(pages) < count:
                # A word-only single result has no page boundary to lose.
                if count > 1 and row['level'] != '1':
                    raise ValueError
                pages.append({name: [] for name in columns})
            elif not pages or number != str(len(pages)) or row.get('level') == '1':
                raise ValueError
            # A standalone TSV contains page "1". Keep all other group IDs
            # as strings, and all coordinates as integers, just as above.
            row['page_num'] = '1'
            for name in columns:
                pages[-1][name].append(int(row[name]) if name in coords else row[name])
    except (csv.Error, ValueError):
        raise ComponentError('ocr_failed', 'invalid batch TSV page') from None
    if len(pages) != count:
        raise ComponentError('ocr_failed', 'missing batch TSV page')
    return pages


def recognize_tesseract_batch(images, command, tessdata, language, psm, *, cancel_check=None, line_text=False):
    """Read prepared variants in order using one leased managed Tesseract process."""
    from native_worker_client import check_cancel

    def check():
        check_cancel(cancel_check)

    check()
    with tempfile.TemporaryDirectory(prefix='clickntranslate_tesseract_') as temporary:
        folder = Path(temporary)
        names = []
        for index, image in enumerate(images):
            check()
            name = f'page-{index}.png'
            image.save(folder / name)
            names.append(name)
        if not names:
            return []
        # Relative ASCII names keep spaces and Unicode in the profile path
        # out of Tesseract's line-based input list. Only the child changes cwd.
        manifest = folder / 'pages.txt'
        manifest.write_bytes(('\n'.join(names) + '\n').encode('ascii'))
        environment = worker_environment()
        environment.pop('TESSDATA_PREFIX', None)
        # TSV word breaks alone add false spaces inside CJK words. Ask the same
        # invocation for Tesseract's native text and the matching confidence data.
        output = 'result' if line_text else 'stdout'
        formats = ('-c', 'tessedit_create_txt=1', '-c', 'tessedit_create_tsv=1') if line_text else ('tsv',)
        result = run_cancellable(
            [command, manifest.name, output, '--tessdata-dir', native_data_path(tessdata),
             '-l', language, '--oem', '1', '--psm', str(psm), *tesseract_row_options(language), *formats],
            cwd=temporary, check_cancel=check, timeout=45, capture_output=True, text=True,
            encoding='utf-8', errors='replace', env=environment,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode:
            raise ComponentError('ocr_failed', f'Tesseract exit {result.returncode}')
        if line_text:
            check()
            pages = _tesseract_batch_pages((folder/'result.tsv').read_text('utf-8'), len(names))
            raw = (folder/'result.txt').read_text('utf-8').split('\f')
            if len(raw) != len(pages):
                raise ComponentError('ocr_failed', 'unmatched native text pages')
            import unicodedata

            def compact(value):
                return unicodedata.normalize("NFC", "".join(value.split()))

            for item, text in zip(pages, raw):
                if compact(text) != compact("".join(item['text'])):
                    raise ComponentError('ocr_failed', 'native text and positions disagree')
                item['line_text'] = text.strip()
        else:
            pages = _tesseract_batch_pages(result.stdout, len(names))
        check()
        return pages


def install_tesseract(download, *, languages=(), remove_languages=(), legacy_data_dirs=(),
                      check_cancel=lambda: None, progress=lambda *_: None,
                      channel=None, root=None, catalog_loader=trusted_catalog):
    """Update engine/languages as one immutable generation; legacy data stays intact."""
    from app_version import APP_VERSION
    store = ComponentStore(root or component_store_path())
    with store.lock():
        check_cancel()
        try:
            old = store.active('ocr.tesseract')
        except ComponentError:
            old = store.describe('ocr.tesseract')
        if old and remove_languages and not languages:
            return store.remove_languages('ocr.tesseract', remove_languages,
                lambda folder, receipt: validate_tesseract(folder, receipt, check_cancel), check_cancel, progress)
        catalog = catalog_loader(store.root)
        installed = set(old['receipt']['languages']) if old else set()
        if not old:
            for data_dir in legacy_data_dirs:
                installed.update(path.stem for path in Path(data_dir).glob('*.traineddata')
                                 if path.stem != 'osd')
        base = installed if old or installed else ({'eng', 'rus'} if not languages else set())
        selected = (base | set(languages)) - set(remove_languages)
        bundle = choose_bundle(catalog, 'ocr.tesseract', APP_VERSION,
            channel=channel or os.environ.get('CLICKNTRANSLATE_COMPONENT_CHANNEL', 'stable'),
            languages=selected)
        return store.install(catalog, materialize_bundle(bundle, selected), download,
                             lambda folder, receipt: validate_tesseract(folder, receipt, check_cancel),
                             check_cancel, progress)
