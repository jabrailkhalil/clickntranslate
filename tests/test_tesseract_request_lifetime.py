"""Ensure that a canceled Tesseract cannot hold the next request or its input."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import threading
import time

from PIL import Image
import pytest

import component_runtime as runtime
import ocr


# A Windows venv launcher can leave its interpreter running when the launcher
# is killed. Own the actual child and skip unrelated site initialization.
_CHILD_PYTHON = (getattr(sys, '_base_executable', None) or sys.executable, '-I', '-S')


TSV = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    '5\t1\t1\t1\t1\t1\t10\t20\t40\t22\t95\t"Hello\n'
    '5\t1\t1\t1\t1\t2\t55\t20\t52\t22\t95\tworld"\n'
    '5\t1\t1\t1\t2\t1\t10\t55\t65\t22\t95\tNext\n'
)


@pytest.fixture(params=['managed', 'standalone'])
def engine(tmp_path, monkeypatch, request):
    store = runtime.ComponentStore(tmp_path / 'installed components')
    monkeypatch.setenv('CLICKNTRANSLATE_COMPONENTS_DIR', str(store.root))
    folder = store.generation('test-ocr') if request.param == 'managed' else tmp_path / 'external'
    command = folder / 'runtime' / 'tesseract'
    data = command.parent / 'tessdata'
    data.mkdir(parents=True)
    (data / 'eng.traineddata').write_bytes(b'model')
    command.touch()
    if request.param == 'managed':
        (folder / 'receipt.json').write_text(json.dumps({
            'component': 'ocr.tesseract', 'generation': folder.name,
            'runtime': 'native', 'executable': 'runtime/tesseract', 'languages': ['eng'],
        }), encoding='utf-8')
    else:
        import pytesseract
        module = pytesseract.pytesseract
        for name in ('subprocess', 'subprocess_args', 'tesseract_cmd'):
            monkeypatch.setattr(module, name, getattr(module, name))
        monkeypatch.setattr(module.get_tesseract_version, '_result', module.get_tesseract_version)
        monkeypatch.setenv('TESSDATA_PREFIX', str(data))
        monkeypatch.setattr(ocr, '_tesseract_data_directories', lambda _cmd: [str(data)])
    monkeypatch.setattr(ocr.ScreenCaptureOverlay, 'get_tesseract_cmd', lambda: str(command))
    return str(command)


def read(engine, mode, cancel):
    image = Image.new("RGB", (380, 190), "white")
    if mode == 'fullscreen':
        return ocr._recognize_image_layout(image, 'tesseract', 'en', cancel_check=cancel)
    return ocr._recognize_tesseract_variants_with_cmd(
        [('raw', image)], engine, 'eng', 'fixture', 'fixture',
        cancel_check=cancel, join_paragraphs=mode == 'paragraphs',
    )


@pytest.mark.parametrize('mode', ['plain', 'paragraphs', 'fullscreen'])
def test_cancel_reaps_busy_child_and_leaves_next_request_intact(tmp_path, monkeypatch, engine, mode):
    # Both pipes exceed the OS buffer. Waiting for process exit before draining
    # either pipe would prevent the signal from ever becoming visible.
    ready = tmp_path / 'ready'
    script = tmp_path / 'synthetic tesseract.py'
    script.write_text(
        "from pathlib import Path\nimport sys, time\n"
        "if sys.argv[1] == '--version': print('tesseract 5.3.0'); sys.exit(0)\n"
        "if sys.argv[1] == 'first':\n"
        "    for pipe in (sys.stderr,sys.stdout): pipe.buffer.write(b'X'*131072); pipe.flush()\n"
        f"    Path({str(ready)!r}).touch()\n"
        "    time.sleep(3)\n"
        "    sys.exit(7)\n"
        f"answer = {TSV!r} if sys.argv[2] == 'tsv' else 'second request'\n"
        "if sys.argv[3] == 'stdout': sys.stdout.write(answer)\n"
        "else: Path(sys.argv[3]+'.'+sys.argv[2]).write_bytes(answer.encode('utf-8'))\n",
        encoding='utf-8',
    )
    children = []
    spawn = subprocess.Popen

    def redirected(command, *args, **kwargs):
        assert command[0] == engine
        kwargs['creationflags'] = kwargs.get('creationflags', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        if command[1] == '--version':
            return spawn([*_CHILD_PYTHON, str(script), '--version'], *args, **kwargs)
        source = Path(command[1])
        assert source.is_file()
        child = spawn([*_CHILD_PYTHON, str(script), 'second' if children else 'first',
                       'txt' if mode == 'plain' else 'tsv', command[2]], *args, **kwargs)
        children.append((child, source))
        return child

    monkeypatch.setattr(subprocess, 'Popen', redirected)
    stop = threading.Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(read, engine, mode, stop.is_set)
        deadline = time.monotonic() + 5
        while not ready.exists() and not first.done() and time.monotonic() < deadline:
            time.sleep(.01)
        assert ready.exists()
        stop.set()
        second = read(engine, mode, lambda: False)
        assert not first.result(timeout=1.5)
    assert len(children) == 2
    assert children[0][0].returncode not in (0, 7, None)
    assert children[1][0].returncode == 0
    for child, source in children:
        assert not source.exists()
        assert child.stdout.closed and child.stderr.closed
    if mode == 'plain':
        assert second == 'second request'
    elif mode == 'fullscreen':
        assert second == [(10, 20, 97, 22, '"Hello world"'), (10, 55, 65, 22, 'Next')]
    else:
        assert '"Hello world"' in second and 'Next' in second


@pytest.mark.parametrize('mode', ['plain', 'paragraphs', 'fullscreen'])
def test_already_canceled_skips_language_probe_and_native_start(monkeypatch, engine, mode):
    monkeypatch.setattr(ocr, '_configure_installed_tesseract_data',
                        lambda *_: pytest.fail('Canceled request probed languages'))
    assert not read(engine, mode, lambda: True)


def test_native_tsv_does_not_treat_recognized_quotes_as_csv(monkeypatch, tmp_path):
    monkeypatch.setattr(subprocess, 'run', lambda *args, **kwargs:
                        subprocess.CompletedProcess(args, 0, stdout=TSV))
    values = runtime.recognize_tesseract(Image.new('RGB', (30, 30)), 'tesseract',
                                         tmp_path, 'eng', 6, positions=True)
    assert values['text'] == ['"Hello', 'world"', 'Next']
    assert values['left'] == [10, 55, 10]


@pytest.mark.parametrize("language,expected", [("ar", True), ("en", False)])
def test_short_vowelled_rows_survive_fullscreen_and_region_ocr(engine, monkeypatch, language, expected):
    """Simulate Tesseract discarding a whole line as noise before word recognition."""
    data = Path(engine).parent / 'tessdata'
    (data / 'ara.traineddata').write_bytes(b'model')
    monkeypatch.setattr(ocr, '_configure_installed_tesseract_data', lambda *_: str(data))
    sample = 'مَلِك' if expected else 'King'
    saw_options = []

    def recognized(arguments):
        preserve = 'textord_noise_rejrows=0' in arguments
        saw_options.append(preserve)
        return sample if preserve == expected else ''

    if runtime.tesseract_generation(engine):
        def run(arguments, **kwargs):
            word = recognized(arguments)
            if arguments[-1] == 'tsv':
                word = TSV.splitlines()[0] + '\n5\t1\t1\t1\t1\t1\t10\t20\t40\t22\t95\t' + word + '\n'
            return subprocess.CompletedProcess(arguments, 0, stdout=word)
        monkeypatch.setattr(subprocess, 'run', run)
    else:
        import pytesseract

        def positions(*args, **kwargs):
            return dict(text=[recognized(kwargs.get('config', '').split())], left=[10], top=[20],
                        width=[40], height=[22], block_num=[1], par_num=[1], line_num=[1])

        monkeypatch.setattr(pytesseract, 'image_to_data', positions)
        monkeypatch.setattr(pytesseract, 'image_to_string',
                            lambda *args, **kwargs: recognized(kwargs.get('config', '').split()))

    image = Image.new("RGB", (380, 190), "white")
    assert ocr._recognize_image_layout(image, 'tesseract', language) == [(10, 20, 40, 22, sample)]
    for paragraphs in (False, True):
        result = ocr._run_tesseract_ocr_image_with_cmd(
            image, engine, 'ara' if expected else 'eng', 'fixture', 'fixture', join_paragraphs=paragraphs)
        assert result.strip() == sample
    assert saw_options == [expected] * 3


def test_timeout_reaps_hung_worker_and_closes_pipes(monkeypatch):
    children = []
    spawn = subprocess.Popen

    def observed(*args, **kwargs):
        process = spawn(*args, **kwargs)
        children.append(process)
        return process

    monkeypatch.setattr(subprocess, 'Popen', observed)
    with pytest.raises(runtime.ComponentError, match='timeout'):
        runtime.run_cancellable(
            [*_CHILD_PYTHON, '-c', 'import time; time.sleep(20)'],
            timeout=.1, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    child, = children
    assert child.poll() not in (0, None)
    assert child.stdout.closed and child.stderr.closed


@pytest.mark.parametrize('engine', ['standalone'], indirect=True)
def test_invalid_system_version_is_a_recoverable_error(engine, monkeypatch):
    # pytesseract raises SystemExit for an unsupported binary.
    monkeypatch.setattr(subprocess, 'check_output', lambda *_args, **_kwargs: b'tesseract 2.0\n')
    with pytest.raises(RuntimeError, match='version'):
        read(engine, 'fullscreen', None)
    assert not read(engine, 'paragraphs', None)


@pytest.mark.parametrize('engine', ['standalone'], indirect=True)
def test_initial_version_probe_can_be_canceled(engine, monkeypatch):
    children = []
    spawn = subprocess.Popen

    def version(command, **kwargs):
        assert command == [engine, '--version']
        process = spawn([*_CHILD_PYTHON, '-c', 'import time; time.sleep(20)'], **kwargs)
        children.append(process)
        return process

    monkeypatch.setattr(subprocess, 'Popen', version)
    assert not read(engine, 'fullscreen', lambda: bool(children))
    child, = children
    assert child.poll() not in (0, None)
    assert child.stdout.closed


@pytest.mark.parametrize('engine', ['standalone'], indirect=True)
def test_overlapping_external_binaries_are_scoped_to_the_request(tmp_path, engine, monkeypatch):
    from io import BytesIO
    from types import SimpleNamespace
    import pytesseract

    previous = pytesseract.pytesseract.tesseract_cmd
    ocr._configure_pytesseract_system_environment(pytesseract)
    recognize = pytesseract.image_to_string
    barrier = threading.Barrier(2, timeout=3)

    def synchronized(*args, **kwargs):
        barrier.wait()
        return recognize(*args, **kwargs)

    def child(command, **kwargs):
        Path(command[2] + '.txt').write_text(Path(command[0]).name, encoding='utf-8')
        return SimpleNamespace(
            communicate=lambda **_kwargs: (b'', b''), returncode=0,
            stdin=BytesIO(), stdout=BytesIO(), stderr=BytesIO(),
        )

    monkeypatch.setattr(pytesseract, 'image_to_string', synchronized)
    monkeypatch.setattr(subprocess, 'Popen', child)
    other = tmp_path / 'replacement'
    other.touch()
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(read, engine, 'plain', None)
        assert read(str(other), 'plain', None) == other.name
        assert first.result(timeout=3) == Path(engine).name
    assert pytesseract.pytesseract.tesseract_cmd == previous


@pytest.mark.parametrize('engine', ['managed'], indirect=True)
def test_win32_path_alias_keeps_the_managed_generation_and_lease(engine):
    ordinary_path = runtime.native_data_path(engine)
    generation = runtime.tesseract_generation(ordinary_path)
    assert generation and generation[1] == Path(engine).parent.parent
    with runtime.tesseract_lease(ordinary_path):
        assert (generation[0].root / 'leases' / 'test-ocr.lock').exists()


@pytest.mark.parametrize('engine', ['standalone'], indirect=True)
@pytest.mark.parametrize('empty', [True, False])
def test_system_tsv_empty_page_and_windows_line_endings(engine, monkeypatch, empty):
    import pytesseract
    text = TSV.splitlines()[0] + '\n' if empty else TSV
    monkeypatch.setattr(subprocess, 'check_output', lambda *_args, **_kwargs: b'tesseract 5.3.0\n')
    monkeypatch.setattr(pytesseract.pytesseract, 'run_and_get_output',
                        lambda *_args, **_kwargs: text.replace('\n', '\r\n'))
    expected = [] if empty else [(10, 20, 97, 22, '"Hello world"'), (10, 55, 65, 22, 'Next')]
    assert read(engine, 'fullscreen', None) == expected
    paragraphs = read(engine, 'paragraphs', None)
    if empty:
        assert not paragraphs
    else:
        assert '"Hello world"' in paragraphs and 'Next' in paragraphs
