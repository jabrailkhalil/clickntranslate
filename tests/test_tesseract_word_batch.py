"""Batching prepared views must preserve each standalone TSV response."""
from pathlib import Path
import subprocess

from PIL import Image
import pytest

import component_runtime as runtime
from native_worker_client import WorkerCancelled


HEADER = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'


def page(number, text=''):
    row = f'1\t{number}\t0\t0\t0\t0\t0\t0\t80\t30\t-1\t\n'
    if text:
        row += f'5\t{number}\t2\t3\t4\t1\t11\t7\t45\t15\t98\t{text}\n'
    return row


def images():
    return [Image.new('L', (80, 30), gray) for gray in (10, 120, 250)]


def test_one_child_and_three_independent_positioned_results(tmp_path, monkeypatch):
    command = str(tmp_path / 'OCR tools' / 'tesseract.exe')
    data = str(tmp_path / 'مجلد models')
    folders = []
    texts = ['"مرحباً', '', 'نص"']
    monkeypatch.setenv('TESSDATA_PREFIX', 'another model')

    def run(argv, **options):
        assert argv[0] == command
        assert argv[2:] == ['stdout', '--tessdata-dir', data, '-l', 'ara', '--oem', '1',
                            '--psm', '6', '-c', 'textord_noise_rejrows=0', 'tsv']
        assert options['timeout'] == 45
        assert options['creationflags'] == getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        assert 'TESSDATA_PREFIX' not in options['env']
        folder = Path(options['cwd'])
        folders.append(folder)
        names = (folder / argv[1]).read_text(encoding='ascii').splitlines()
        assert len(names) == len(set(names)) == 3
        for name, value in zip(names, (10, 120, 250)):
            assert Path(name).name == name
            with Image.open(folder / name) as frame:
                assert frame.getpixel((0, 0)) == value
        tsv = HEADER + ''.join(page(i, text) for i, text in enumerate(texts, 1))
        return subprocess.CompletedProcess(argv, 0, stdout=tsv)

    monkeypatch.setattr(runtime, 'run_cancellable', run)
    pages = runtime.recognize_tesseract_batch(images(), command, data, 'ara', 6)
    assert len(folders) == 1 and not folders[0].exists()
    assert len(pages) == 3
    for result, text in zip(pages, texts):
        monkeypatch.setattr(subprocess, 'run', lambda *args, **kw:
                            subprocess.CompletedProcess(args, 0, stdout=HEADER + page(1, text)))
        single = runtime.recognize_tesseract(images()[0], command, data, 'ara', 6, positions=True)
        assert result == single


@pytest.mark.parametrize('bad', [
    '', HEADER, HEADER + page(1) + page(3), HEADER + page(1) + page(2),
    HEADER + page(1) + page(1) + page(2) + page(3),
    HEADER + page(1) + page(2) + page(3) + page(4),
    HEADER + page(1) + page(2) + page(1) + page(3),
    HEADER + page(0) + page(1) + page(2) + page(3),
    HEADER + page(1) + page('unknown') + page(3),
    HEADER + page(1) + page(2) + '5\t3\n',
    HEADER + page(1) + page(2) + page(3).replace('80', 'unknown'),
    HEADER.replace('page_num', 'unknown') + page(1) + page(2) + page(3),
])
def test_bad_pages_fail_the_entire_batch(tmp_path, monkeypatch, bad):
    folders = []

    def run(argv, **options):
        folders.append(Path(options['cwd']))
        return subprocess.CompletedProcess(argv, 0, stdout=bad)

    monkeypatch.setattr(runtime, 'run_cancellable', run)
    with pytest.raises(runtime.ComponentError) as error:
        runtime.recognize_tesseract_batch(images(), 'tesseract', tmp_path, 'ara', 6)
    assert error.value.code == 'ocr_failed'
    assert not folders[0].exists()


def test_cancel_before_writing_does_not_start_ocr(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, 'run_cancellable', lambda *a, **k: pytest.fail('unexpected child'))
    with pytest.raises(WorkerCancelled):
        runtime.recognize_tesseract_batch(images(), 'tesseract', tmp_path, 'ara', 6,
                                          cancel_check=lambda: True)


def test_cancellation_reaps_process_before_deleting_files(tmp_path, monkeypatch):
    events = []

    class Child:
        def __init__(self, argv, **kwargs):
            self.folder = Path(kwargs['cwd'])
            self.manifest = self.folder / argv[1]
            events.append(self.folder)

        def poll(self):
            return None

        def kill(self):
            assert self.manifest.exists()
            events.append('killed')

        def communicate(self, timeout):
            assert self.manifest.exists()
            events.append('drained')
            return '', ''

    monkeypatch.setattr(subprocess, 'Popen', Child)
    with pytest.raises(WorkerCancelled):
        runtime.recognize_tesseract_batch(images(), 'tesseract', tmp_path, 'ara', 6,
                                          cancel_check=lambda: bool(events))
    assert events[1:] == ['killed', 'drained']
    assert not events[0].exists()


def test_unsuccessful_child_does_not_return_partial_output(tmp_path, monkeypatch):
    def run(argv, **options):
        return subprocess.CompletedProcess(argv, 2, stdout=HEADER + page(1), stderr='private')

    monkeypatch.setattr(runtime, 'run_cancellable', run)
    with pytest.raises(runtime.ComponentError, match='Tesseract exit 2') as error:
        runtime.recognize_tesseract_batch(images(), 'tesseract', tmp_path, 'ara', 6)
    assert 'private' not in str(error.value)
