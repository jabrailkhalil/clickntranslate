"""Exercise the real pytesseract entry points used by frozen Linux builds."""

import os
import subprocess
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import pytest
from PIL import Image

import ocr
import platform_support


@pytest.fixture
def frozen_tesseract(monkeypatch, tmp_path):
    import pytesseract

    module = pytesseract.pytesseract
    # Restore every library object that the app's configuration may replace.
    monkeypatch.setattr(module, "subprocess", module.subprocess)
    monkeypatch.setattr(module, "subprocess_args", module.subprocess_args)
    monkeypatch.setattr(module, "tesseract_cmd", "/usr/bin/tesseract")
    monkeypatch.setattr(module.get_tesseract_version, "_result", module.get_tesseract_version)
    appdir = str(tmp_path / "runtime.AppDir")
    private_libraries = os.path.join(appdir, "usr", "bin", "_internal")
    user_libraries = str(tmp_path / "user-libraries")
    inherited = os.pathsep.join((private_libraries, user_libraries))
    monkeypatch.setenv("APPDIR", appdir)
    monkeypatch.setenv("LD_LIBRARY_PATH", inherited)
    monkeypatch.setenv("DISPLAY", ":77")
    monkeypatch.setattr(platform_support, "IS_LINUX", True)
    monkeypatch.setattr(platform_support, "IS_WINDOWS", False)
    monkeypatch.setattr(platform_support, "IS_MAC", False)
    return pytesseract, user_libraries, inherited


@pytest.mark.skipif(
    not platform_support.IS_LINUX or os.environ.get("CNT_QA_PRIVATE_X11") != "1",
    reason="requires the Ubuntu native test runner with system Tesseract and eng",
)
def test_system_tesseract_recognizes_positions_with_incompatible_appimage_libs(
    frozen_tesseract, monkeypatch,
):
    """Recreate #8 in a temporary AppDir, including the failing version probe."""
    from PIL import ImageDraw, ImageFont

    _pytesseract, _user_libs, inherited = frozen_tesseract
    internal = Path(inherited.split(os.pathsep)[0])
    internal.mkdir(parents=True)
    # An empty file deterministically simulates the dynamic linker rejecting
    # a library from the frozen application, without shipping a second runtime.
    (internal / "libstdc++.so.6").touch()
    command = "/usr/bin/tesseract"
    monkeypatch.delenv("TESSDATA_PREFIX", raising=False)
    monkeypatch.setattr(ocr.ScreenCaptureOverlay, "get_tesseract_cmd", lambda: command)
    probe = subprocess.run([command, "--version"], capture_output=True, timeout=10)
    assert probe.returncode and b"libstdc++.so.6" in probe.stderr

    image = Image.new("RGB", (880, 150), "white")
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 52)
    ImageDraw.Draw(image).text((65, 34), "Translate this sentence", font=font, fill="black")
    positioned = ocr._recognize_image_layout(image, "tesseract", "en")
    assert "Translate this sentence" in " ".join(row[4] for row in positioned)
    assert all(0 <= x < x + w <= image.width and 0 <= y < y + h <= image.height
               for x, y, w, h, _ in positioned)
    assert "en" in ocr._tesseract_installed_language_codes()
    assert os.environ["LD_LIBRARY_PATH"] == inherited


@pytest.mark.parametrize("entry_point", ["version", "fullscreen", "paragraphs"])
def test_real_pytesseract_version_probe_uses_system_environment(
    frozen_tesseract, monkeypatch, entry_point,
):
    pytesseract, user_libraries, inherited = frozen_tesseract
    module = pytesseract.pytesseract
    seen = []

    def version_output(_command, **kwargs):
        seen.append(dict(kwargs["env"]))
        return b"tesseract 5.3.4\n"

    tsv = (
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        "5\t1\t1\t1\t1\t1\t10\t20\t30\t15\t95\tHello\n"
    )
    monkeypatch.setattr(subprocess, "check_output", version_output)
    monkeypatch.setattr(module, "run_and_get_output", lambda *_args, **_kwargs: tsv)
    monkeypatch.setattr(ocr, "_configure_installed_tesseract_data", lambda *_args: "tessdata")
    monkeypatch.setattr(ocr.ScreenCaptureOverlay, "get_tesseract_cmd", lambda: "/usr/bin/tesseract")
    image = Image.new("RGB", (400, 200), "white")
    if entry_point == "version":
        ocr._configure_pytesseract_system_environment(pytesseract)
        assert str(module.get_tesseract_version(cached=True)) == "5.3.4"
        assert str(module.get_tesseract_version(cached=True)) == "5.3.4"
    elif entry_point == "fullscreen":
        assert ocr._recognize_image_layout(image, "tesseract", "en") == [(10, 20, 30, 15, "Hello")]
    else:
        assert "Hello" in ocr._run_tesseract_ocr_image_with_cmd(
            image, "/usr/bin/tesseract", "eng", "qa", "qa", join_paragraphs=True,
        )

    assert len(seen) == 1  # The library's cached version probe retains its semantics.
    assert seen[0].get("LD_LIBRARY_PATH") == user_libraries
    assert seen[0]["DISPLAY"] == ":77"
    assert os.environ["LD_LIBRARY_PATH"] == inherited


def test_real_pytesseract_language_probe_uses_system_environment(frozen_tesseract, monkeypatch):
    pytesseract, user_libraries, inherited = frozen_tesseract
    module = pytesseract.pytesseract
    monkeypatch.setattr(module.get_languages, "_result", module.get_languages)
    seen = []

    def languages_output(command, **kwargs):
        seen.append(dict(kwargs.get("env", os.environ)))
        output = module.linesep.join(("List of available languages (1):", "eng", ""))
        return subprocess.CompletedProcess(command, 0, output.encode("utf-8"))

    monkeypatch.setattr(subprocess, "run", languages_output)
    ocr._configure_pytesseract_system_environment(pytesseract)
    assert module.get_languages() == ["eng"]
    assert seen[0].get("LD_LIBRARY_PATH") == user_libraries
    assert os.environ["LD_LIBRARY_PATH"] == inherited


def test_pytesseract_environment_adapter_is_local_and_idempotent(frozen_tesseract):
    pytesseract, user_libraries, inherited = frozen_tesseract
    module = pytesseract.pytesseract
    original_run = subprocess.run
    original_check_output = subprocess.check_output
    original_popen = subprocess.Popen
    ocr._configure_pytesseract_system_environment(pytesseract)
    configured = module.subprocess
    ocr._configure_pytesseract_system_environment(pytesseract)
    assert module.subprocess is configured
    assert subprocess.run is original_run
    assert subprocess.check_output is original_check_output
    assert subprocess.Popen is original_popen
    assert module.subprocess.PIPE == subprocess.PIPE
    assert module.subprocess.TimeoutExpired is subprocess.TimeoutExpired
    assert module.subprocess_args()["env"]["LD_LIBRARY_PATH"] == user_libraries
    assert os.environ["LD_LIBRARY_PATH"] == inherited


def test_real_pytesseract_ocr_child_reads_current_environment(frozen_tesseract, monkeypatch):
    pytesseract, user_libraries, inherited = frozen_tesseract
    seen = []

    def recognize(command, **kwargs):
        seen.append(dict(kwargs["env"]))
        Path(command[2] + ".txt").write_text("Recognized text", encoding="utf-8")
        return SimpleNamespace(
            communicate=lambda **_kwargs: (b"", b""), returncode=0,
            stdin=BytesIO(), stdout=BytesIO(), stderr=BytesIO(),
        )

    monkeypatch.setattr(subprocess, "Popen", recognize)
    ocr._configure_pytesseract_system_environment(pytesseract)
    image = Image.new("RGB", (400, 200), "white")
    assert pytesseract.image_to_string(image, lang="eng") == "Recognized text"
    updated_libraries = user_libraries + "-updated"
    monkeypatch.setenv("LD_LIBRARY_PATH", inherited + os.pathsep + updated_libraries)
    assert pytesseract.image_to_string(image, lang="eng") == "Recognized text"
    assert [env["LD_LIBRARY_PATH"] for env in seen] == [
        user_libraries, os.pathsep.join((user_libraries, updated_libraries)),
    ]


def test_real_pytesseract_version_failure_can_be_retried(frozen_tesseract, monkeypatch):
    pytesseract, user_libraries, _inherited = frozen_tesseract
    module = pytesseract.pytesseract
    failure = subprocess.CalledProcessError(1, ["tesseract", "--version"])
    calls = []

    def version_output(_command, **kwargs):
        calls.append(dict(kwargs["env"]))
        if len(calls) == 1:
            raise failure
        return b"tesseract 5.3.4\n"

    monkeypatch.setattr(subprocess, "check_output", version_output)
    ocr._configure_pytesseract_system_environment(pytesseract)
    with pytest.raises(subprocess.CalledProcessError) as result:
        module.get_tesseract_version(cached=True)
    assert result.value is failure
    assert str(module.get_tesseract_version(cached=True)) == "5.3.4"
    assert str(module.get_tesseract_version(cached=False)) == "5.3.4"
    assert len(calls) == 3
    assert all(env["LD_LIBRARY_PATH"] == user_libraries for env in calls)


@pytest.mark.parametrize("mac", [False, True])
def test_stale_empty_tesseract_data_cannot_hide_working_system_model_or_offer_phantom_language(
    tmp_path, monkeypatch, mac,
):
    from settings_window import OcrLanguageManagerDialog

    monkeypatch.setattr(platform_support, "IS_LINUX", not mac)
    monkeypatch.setattr(platform_support, "IS_MAC", mac)
    monkeypatch.setattr(platform_support, "IS_WINDOWS", False)
    monkeypatch.setattr(ocr, "get_portable_dir", lambda: str(tmp_path / 'app'))
    command = tmp_path / 'opt' / 'bin' / 'tesseract'
    command.parent.mkdir(parents=True)
    command.touch()
    monkeypatch.setattr(ocr.ScreenCaptureOverlay, "get_tesseract_cmd", lambda: str(command))
    stale = tmp_path / 'old data'
    stale.mkdir()
    for code in ('eng', 'fra'):
        (stale / f'{code}.traineddata').touch()
    (stale / 'rus.traineddata').write_bytes(b'custom model')
    monkeypatch.setenv("TESSDATA_PREFIX", str(stale))
    system = tmp_path / 'system'
    system.mkdir()
    (system / 'eng.traineddata').write_bytes(b'working model')
    monkeypatch.setattr(ocr, '_system_tessdata_dirs', lambda: [str(system)])
    # --list-langs enumerates filenames and even includes empty models.
    output = f'List of available languages in "{stale}" (3):\neng\nfra\nrus\n'
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a, 0, output))
    assert set(ocr._tesseract_installed_language_codes()) == {'en', 'ru'}
    data_dirs = ocr._tesseract_data_directories(str(command))
    assert OcrLanguageManagerDialog._tesseract_language_installed(None, 'rus', data_dirs)
    assert not OcrLanguageManagerDialog._tesseract_language_installed(None, 'fra', data_dirs)
    assert ocr._configure_installed_tesseract_data(str(command), 'fra') == ''
    assert ocr._configure_installed_tesseract_data(str(command), 'eng') == str(system)
    assert ocr._configure_installed_tesseract_data(str(command), 'rus') == str(stale)
    assert os.environ["TESSDATA_PREFIX"] == str(stale)


def test_overlapping_tesseract_jobs_keep_their_own_model_directory(
    tmp_path, frozen_tesseract, monkeypatch,
):
    from concurrent.futures import ThreadPoolExecutor
    import threading

    pytesseract, _libs, _inherited = frozen_tesseract
    data_dirs = {}
    for code in ('eng', 'rus'):
        directory = tmp_path / code
        directory.mkdir()
        (directory / (code + '.traineddata')).write_bytes(b'model')
        data_dirs[code] = str(directory)
    monkeypatch.setattr(ocr, '_tesseract_data_directories', lambda _cmd: list(data_dirs.values()))
    monkeypatch.setenv('TESSDATA_PREFIX', str(tmp_path / 'original'))
    ocr._configure_pytesseract_system_environment(pytesseract)
    barrier = threading.Barrier(2, timeout=5)
    observed = {}

    def recognize(_image, lang, **_kwargs):
        barrier.wait()
        observed[lang] = pytesseract.pytesseract.subprocess_args()['env']['TESSDATA_PREFIX']
        return 'hello'

    monkeypatch.setattr(pytesseract, 'image_to_string', recognize)
    image = Image.new("RGB", (400, 200), "white")
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(ocr._recognize_tesseract_variants_with_cmd, [('raw', image)],
                            '/usr/bin/tesseract', code, 'test', 'test') for code in data_dirs]
        assert all(job.result(timeout=10) == 'hello' for job in jobs)
    assert observed == data_dirs
    assert os.environ['TESSDATA_PREFIX'] == str(tmp_path / 'original')


@pytest.mark.parametrize("mac", [False, True])
def test_system_tesseract_sibling_language_data_is_never_owned_by_app(tmp_path, monkeypatch, mac):
    from settings_window import OcrLanguageManagerDialog
    from unittest.mock import Mock

    monkeypatch.setattr(platform_support, 'IS_LINUX', not mac)
    monkeypatch.setattr(platform_support, 'IS_MAC', mac)
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(ocr, 'get_portable_dir', lambda: str(tmp_path / 'app'))
    command = tmp_path / 'system' / 'bin' / 'tesseract'
    command.parent.mkdir(parents=True)
    command.touch()
    monkeypatch.setattr(platform_support, 'system_tesseract_command', lambda: str(command))
    monkeypatch.setattr(ocr, '_system_tessdata_dirs', lambda: [])
    model = command.parent / 'tessdata' / 'eng.traineddata'
    model.parent.mkdir()
    model.write_bytes(b'custom system model')
    dialog = SimpleNamespace(
        _tesseract_data_dirs=lambda: (str(command), ocr._tesseract_data_directories(str(command))),
        _tesseract_language_installed=Mock(return_value=False), _emit_language_progress=Mock(),
        _cancel_requested=SimpleNamespace(is_set=lambda: False), _finish_language_task=Mock(),
    )
    OcrLanguageManagerDialog._remove_tesseract_worker(dialog, ['en'])
    assert model.is_file()
    assert 'system Tesseract' in dialog._finish_language_task.call_args.args[1]


def test_disappeared_local_tesseract_command_allows_system_fallback(tmp_path, monkeypatch):
    fallback = tmp_path / 'system' / 'tesseract'
    fallback.parent.mkdir()
    fallback.touch()
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    monkeypatch.setattr(platform_support, 'IS_MAC', False)
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(platform_support, 'system_tesseract_command', lambda: str(fallback))
    monkeypatch.setattr(ocr.ScreenCaptureOverlay, '_tesseract_cmd_cache', str(tmp_path / 'removed'))
    assert ocr.ScreenCaptureOverlay.get_tesseract_cmd() == str(fallback)
