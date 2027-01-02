import contextlib
import io
import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cache_manager  # noqa: E402
import platform_support  # noqa: E402
import translater  # noqa: E402


def _model_files(package, tokenizer='sentencepiece.model'):
    (package / 'model').mkdir()
    (package / 'model' / 'model.bin').write_bytes(b'model')
    (package / tokenizer).write_bytes(b'tokenizer')


@contextlib.contextmanager
def no_translation_cache():
    """Keeps these tests away from the on-disk translation cache."""
    with mock.patch.object(cache_manager, "get_cached_translation", return_value=None):
        with mock.patch.object(cache_manager, "save_cached_translation"):
            yield


# Reproduces the packaged app: both native sentence-splitting stacks are excluded,
# so importing and using Argos must work through our self-contained splitter.
FROZEN_ENVIRONMENT_SCRIPT = """
import importlib.abc, sys

BLOCKED = ("torch", "stanza", "minisbd", "onnxruntime", "spacy", "thinc")


class BlockFrozenExcludes(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        root = name.split(".")[0]
        if root in BLOCKED and not getattr(sys.modules.get(root), "__argos_stub__", False):
            raise ModuleNotFoundError(f"No module named '{name}'", name=name)
        return None


sys.meta_path.insert(0, BlockFrozenExcludes())

sys.path.insert(0, r"__PROJECT_ROOT__")
import translater

assert translater._ensure_argos_available(), translater.argos_unavailable_reason()

import argostranslate.settings as argos_settings

print("CHUNK_TYPE=" + argos_settings.chunk_type.name)
print("REASON=" + translater.argos_unavailable_reason())
"""


class ArgosRuntimeTest(unittest.TestCase):
    def test_argos_startup_does_not_import_installed_spacy(self):
        script = "\n".join(
            [
                f"import sys; sys.path.insert(0, {str(ROOT / 'src')!r})",
                "import translater",
                "assert translater._ensure_argos_available(), translater.argos_unavailable_reason()",
                "print('SPACY_LOADED=' + str('spacy' in sys.modules))",
            ]
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SPACY_LOADED=False", result.stdout)

    def test_argos_imports_without_torch_stanza_or_spacy(self):
        script = FROZEN_ENVIRONMENT_SCRIPT.replace("__PROJECT_ROOT__", str(ROOT / "src"))
        env = dict(os.environ)
        env.pop("ARGOS_CHUNK_TYPE", None)

        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
            env=env,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("CHUNK_TYPE=MINISBD", result.stdout)
        self.assertIn("REASON=\n", result.stdout + "\n")

    def test_packaged_environment_overrides_unsupported_chunk_type(self):
        with mock.patch.dict(os.environ, {"ARGOS_CHUNK_TYPE": "STANZA"}, clear=False):
            with mock.patch.dict(sys.modules):
                sys.modules.pop("stanza", None)
                translater._prepare_argos_environment()
                self.assertEqual(os.environ["ARGOS_CHUNK_TYPE"], "MINISBD")
                self.assertTrue(getattr(sys.modules["stanza"], "__argos_stub__", False))

    def test_prepare_environment_defaults_to_minisbd_and_stubs_stanza(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("ARGOS_CHUNK_TYPE", None)
            with mock.patch.dict(sys.modules):
                sys.modules.pop("stanza", None)
                translater._prepare_argos_environment()
                self.assertEqual(os.environ["ARGOS_CHUNK_TYPE"], "MINISBD")
                self.assertTrue(getattr(sys.modules["stanza"], "__argos_stub__", False))

    def test_sentence_splitter_preserves_terminal_quotes_and_punctuation(self):
        self.assertEqual(
            translater.split_sentences('He said "Hello!" Then left. Next?'),
            ['He said "Hello!"', "Then left.", "Next?"],
        )

    def test_sentence_splitter_chunks_long_unpunctuated_text(self):
        chunks = translater.split_sentences("word " * 120)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= translater._MAX_SENTENCE_CHARS for chunk in chunks))

    def test_packaged_dispatch_passes_worker_request_and_callbacks(self):
        captured = {}

        def fake_worker(request, **kwargs):
            captured["request"] = request
            kwargs["status_callback"]("Ready")
            kwargs["progress_callback"]("RU→EN", 50, 100)
            return {"result": "Hello", "statuses": ["Ready"], "error": ""}

        statuses = []
        progress = []
        with mock.patch.object(translater, "_argos_worker_path", return_value="ArgosWorker.exe"):
            with mock.patch.object(translater, "_run_argos_worker_request", side_effect=fake_worker):
                result = translater._try_argos_translate(
                    "Привет",
                    "ru",
                    "en",
                    status_callback=statuses.append,
                    progress_callback=lambda message, done, total: progress.append((message, done, total)),
                    allow_install=False,
                )

        self.assertEqual(result, "Hello")
        self.assertEqual(captured["request"]["text"], "Привет")
        self.assertEqual(captured["request"]["action"], "translate")
        self.assertFalse(captured["request"]["allow_install"])
        self.assertIn("Ready", statuses)
        self.assertEqual(progress, [("RU→EN", 50, 100)])

    def test_packaged_translation_retries_once_after_installed_route_probe(self):
        requests = []

        def fake_worker(request, **_kwargs):
            requests.append(dict(request))
            if request["action"] == "probe":
                return {"pair_installed": True, "error": ""}
            if sum(item["action"] == "translate" for item in requests) == 1:
                return {"result": None, "error": "RuntimeError: model files are temporarily busy"}
            return {"result": "Coreano", "error": ""}

        statuses = []
        with mock.patch.object(translater, "_argos_worker_path", return_value="ArgosWorker.exe"):
            with mock.patch.object(translater, "_run_argos_worker_request", side_effect=fake_worker):
                result = translater._try_argos_translate_worker(
                    "кореец", "ru", "pt", status_callback=statuses.append
                )

        self.assertEqual(result, "Coreano")
        self.assertEqual([request["action"] for request in requests], ["translate", "probe", "translate"])
        self.assertFalse(requests[-1]["allow_install"])
        self.assertIn("Retrying Argos translation…", statuses)

    def test_packaged_translation_does_not_retry_when_route_is_missing(self):
        requests = []

        def fake_worker(request, **_kwargs):
            requests.append(dict(request))
            if request["action"] == "probe":
                return {"pair_installed": False, "error": ""}
            return {"result": None, "error": "RuntimeError: package is missing"}

        with mock.patch.object(translater, "_argos_worker_path", return_value="ArgosWorker.exe"):
            with mock.patch.object(translater, "_run_argos_worker_request", side_effect=fake_worker):
                with self.assertRaisesRegex(RuntimeError, "package is missing"):
                    translater._try_argos_translate_worker("hello", "en", "pt")

        self.assertEqual([request["action"] for request in requests], ["translate", "probe"])

    def test_worker_runs_local_argos_path_without_redispatch(self):
        with mock.patch.dict(os.environ, {"CLICKNTRANSLATE_ARGOS_WORKER": "1"}, clear=False):
            argos_worker = importlib.import_module("argos_worker")
        request = {"text": "Привет", "source_code": "ru", "target_code": "en", "allow_install": False}
        with mock.patch.object(argos_worker.translater, "_try_argos_translate_local", return_value="Hello"):
            with mock.patch.object(argos_worker.translater, "_ensure_argos_available", return_value=True):
                payload = argos_worker.run_request(request)

        self.assertEqual(payload["result"], "Hello")
        self.assertFalse(payload["error"])

    def test_worker_probe_reports_installed_pair(self):
        with mock.patch.dict(os.environ, {"CLICKNTRANSLATE_ARGOS_WORKER": "1"}, clear=False):
            argos_worker = importlib.import_module("argos_worker")
        request = {"action": "probe", "source_code": "ru", "target_code": "en"}
        with mock.patch.object(argos_worker.translater, "_ensure_argos_available", return_value=True):
            with mock.patch.object(argos_worker.translater, "_get_translation_object", return_value=object()):
                payload = argos_worker.run_request(request)

        self.assertTrue(payload["pair_installed"])
        self.assertFalse(payload["error"])

    def test_pair_probe_uses_packaged_worker(self):
        with mock.patch.object(translater, "_argos_worker_path", return_value="ArgosWorker.exe"):
            with mock.patch.object(
                translater,
                "_run_argos_worker_request",
                return_value={"pair_installed": True, "error": ""},
            ) as worker:
                self.assertTrue(translater.argos_pair_installed("ru", "en"))

        self.assertEqual(worker.call_args.args[0]["action"], "probe")


class ArgosPackageDownloadTest(unittest.TestCase):
    @staticmethod
    def _archive_bytes():
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("model/model.bin", b"model")
        return buffer.getvalue()

    @staticmethod
    def _response(data):
        class Response:
            headers = {"Content-Length": str(len(data))}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def raise_for_status(self):
                return None

            def iter_content(self, chunk_size):
                for offset in range(0, len(data), max(1, chunk_size)):
                    yield data[offset:offset + chunk_size]

        return Response()

    def test_download_reports_bytes_and_applies_atomically(self):
        data = self._archive_bytes()
        progress = []
        package = SimpleNamespace(links=["https://example.test/model.argosmodel"])
        with tempfile.TemporaryDirectory() as temp_dir:
            fake_arg_pkg = SimpleNamespace(
                settings=SimpleNamespace(downloads_dir=Path(temp_dir)),
                argospm_package_name=lambda _package: "translate-ru_en",
            )
            with mock.patch.object(translater, "arg_pkg", fake_arg_pkg):
                with mock.patch.object(translater.requests, "get", return_value=self._response(data)):
                    path = translater._download_argos_package(
                        package,
                        "RU→EN",
                        progress_callback=lambda message, done, total: progress.append((message, done, total)),
                    )

            self.assertTrue(zipfile.is_zipfile(path))
            self.assertFalse(Path(str(path) + ".part").exists())
            self.assertEqual(progress[-1], ("RU→EN", len(data), len(data)))

    def test_cancel_removes_partial_download(self):
        data = self._archive_bytes()
        package = SimpleNamespace(links=["https://example.test/model.argosmodel"])
        cancel_checks = iter((False, True))
        with tempfile.TemporaryDirectory() as temp_dir:
            fake_arg_pkg = SimpleNamespace(
                settings=SimpleNamespace(downloads_dir=Path(temp_dir)),
                argospm_package_name=lambda _package: "translate-ru_en",
            )
            with mock.patch.object(translater, "arg_pkg", fake_arg_pkg):
                with mock.patch.object(translater.requests, "get", return_value=self._response(data)):
                    with self.assertRaises(translater.ArgosInstallCancelledError):
                        translater._download_argos_package(
                            package,
                            "RU→EN",
                            cancel_callback=lambda: next(cancel_checks, True),
                        )

            self.assertFalse(any(Path(temp_dir).iterdir()))


class ArgosErrorReportingTest(unittest.TestCase):
    @mock.patch.object(translater, '_argos_worker_path', return_value='')
    def test_unavailable_runtime_is_not_reported_as_missing_package(self, _legacy_path):
        error = ModuleNotFoundError("No module named 'torch'")
        with no_translation_cache():
            with mock.patch.object(translater, "get_cached_translator_config", return_value={"translator_engine": "argos"}):
                with mock.patch.object(translater, "_ensure_argos_available", return_value=False):
                    with mock.patch.object(translater, "_argos_import_error", error):
                        with self.assertRaises(Exception) as ctx:
                            translater.translate_text("hello", "en", "ru")

        message = str(ctx.exception)
        self.assertIn("runtime is unavailable", message)
        self.assertIn("torch", message)
        self.assertNotIn("package is not installed", message)

    def test_missing_package_error_explains_how_to_install(self):
        with no_translation_cache():
            with mock.patch.object(translater, "get_cached_translator_config", return_value={"translator_engine": "argos"}):
                with mock.patch.object(translater, "_ensure_argos_available", return_value=True):
                    with mock.patch.object(translater, "_try_argos_translate", return_value=None):
                        with self.assertRaises(Exception) as ctx:
                            translater.translate_text("hello", "en", "ru")

        message = str(ctx.exception)
        self.assertIn("Argos offline translation package is not installed", message)
        self.assertIn("en->ru", message)

    def test_packages_are_only_downloaded_when_progress_can_be_shown(self):
        with no_translation_cache():
            with mock.patch.object(translater, "get_cached_translator_config", return_value={"translator_engine": "argos"}):
                with mock.patch.object(translater, "_ensure_argos_available", return_value=True):
                    with mock.patch.object(translater, "_try_argos_translate", return_value="ok") as argos_mock:
                        translater.translate_text("hello", "en", "ru")
                        self.assertFalse(argos_mock.call_args.kwargs["allow_install"])

                        argos_mock.reset_mock()
                        translater.translate_text("hello", "en", "ru", status_callback=lambda _message: None)
                        self.assertFalse(argos_mock.call_args.kwargs["allow_install"])

                        translater.translate_text(
                            "hello",
                            "en",
                            "ru",
                            progress_callback=lambda _message, _done, _total: None,
                        )
                        self.assertTrue(argos_mock.call_args.kwargs["allow_install"])


class ArgosOnlineFallbackTest(unittest.TestCase):
    def test_failed_online_engine_does_not_reach_another_online_provider(self):
        config = {"translator_engine": "mymemory"}
        with no_translation_cache():
            with mock.patch.object(translater, "get_cached_translator_config", return_value=config):
                with mock.patch.object(translater, "mymemory_translate", side_effect=RuntimeError("mymemory down")):
                    with mock.patch.object(translater, "_try_argos_translate", return_value=None):
                        with mock.patch.object(translater, "google_translate") as google_mock:
                            with self.assertRaises(RuntimeError):
                                translater.translate_text("hello", "en", "ru")

        google_mock.assert_not_called()

    def test_failed_online_engine_does_not_switch_to_installed_argos_package(self):
        config = {"translator_engine": "google"}
        with no_translation_cache():
            with mock.patch.object(translater, "get_cached_translator_config", return_value=config):
                with mock.patch.object(translater, "google_translate", side_effect=RuntimeError("google down")):
                    with mock.patch.object(translater, "_try_argos_translate", return_value="привет") as argos_mock:
                        with self.assertRaisesRegex(RuntimeError, "google down"):
                            translater.translate_text("hello", "en", "ru")

        argos_mock.assert_not_called()


class ArgosLanguagePairPlanTest(unittest.TestCase):
    AVAILABLE = {
        ("ru", "en"), ("en", "ru"), ("en", "de"), ("de", "en"),
        ("en", "ja"), ("ja", "en"), ("en", "hi"), ("hi", "en"),
    }

    def test_direct_package_is_preferred(self):
        plan = translater._plan_language_pair("en", "de", self.AVAILABLE, set())
        self.assertEqual(plan, [("en", "de")])

    def test_pair_without_direct_package_pivots_through_english(self):
        plan = translater._plan_language_pair("ru", "de", self.AVAILABLE, set())
        self.assertEqual(plan, [("ru", "en"), ("en", "de")])

    def test_already_installed_packages_are_skipped(self):
        plan = translater._plan_language_pair("ru", "de", self.AVAILABLE, {("ru", "en")})
        self.assertEqual(plan, [("en", "de")])

        plan = translater._plan_language_pair("en", "de", self.AVAILABLE, {("en", "de")})
        self.assertEqual(plan, [])

    def test_unsupported_pair_returns_empty_plan(self):
        plan = translater._plan_language_pair("ja", "xx", self.AVAILABLE, set())
        self.assertEqual(plan, [])

    def test_identical_languages_need_no_package(self):
        self.assertEqual(translater._plan_language_pair("en", "en", self.AVAILABLE, set()), [])

    def test_fast_installed_pair_scan_includes_english_pivot_routes(self):
        with tempfile.TemporaryDirectory() as package_root:
            for folder, source, target in (
                ("translate-ru_en", "ru", "en"),
                ("translate-en_de", "en", "de"),
            ):
                path = Path(package_root, folder)
                path.mkdir()
                _model_files(path)
                path.joinpath("metadata.json").write_text(
                    json.dumps({"from_code": source, "to_code": target}),
                    encoding="utf-8",
                )
            direct = translater.argos_installed_direct_pairs_fast([package_root])
            usable = translater.argos_installed_translation_pairs_fast([package_root])

        self.assertEqual(direct, {("ru", "en"), ("en", "de")})
        self.assertIn(("ru", "de"), usable)
        self.assertNotIn(("de", "ru"), usable)


class ArgosPackagingTest(unittest.TestCase):
    def test_frozen_worker_is_loaded_from_internal_folder(self):
        # The helper carries a .exe suffix on Windows and none elsewhere.
        app_dir = os.path.abspath(os.sep + "Apps")
        expected = os.path.join(app_dir, "_internal", platform_support.executable_name("ArgosWorker"))
        app_executable = os.path.join(app_dir, platform_support.executable_name("ClicknTranslate"))

        with mock.patch.dict(os.environ, {"CLICKNTRANSLATE_ARGOS_WORKER": ""}, clear=False):
            with mock.patch.object(translater.sys, "frozen", True, create=True):
                with mock.patch.object(translater.sys, "executable", app_executable):
                    with mock.patch.object(
                        translater.os.path,
                        "isfile",
                        side_effect=lambda path: path == expected,
                    ):
                        self.assertEqual(translater._argos_worker_path(), expected)

    def test_spec_excludes_stanza_stack_and_keeps_argos_runtime(self):
        spec_text = (ROOT / "tools/packaging/ClicknTranslate.spec").read_text(encoding="utf-8")

        for excluded in ("'torch'", "'stanza'", "'minisbd'", "'onnxruntime'", "'spacy'", "'thinc'"):
            self.assertIn(excluded, spec_text)
        for required in ("argostranslate.package", "argostranslate.translate", "filelock"):
            self.assertIn(required, spec_text)
        self.assertIn("ArgosWorker", spec_text)
        self.assertIn("'_internal/ArgosWorker.exe'", spec_text)
        self.assertIn("'src/argos_worker.py'", spec_text)
        for optional_ocr in ("'easyocr'", "'rapidocr'", "'rapidocr_onnxruntime'"):
            self.assertIn(optional_ocr, spec_text)

    def test_main_preloads_argos_before_qt(self):
        main_source = (ROOT / "src/main.py").read_text(encoding="utf-8")
        preload_at = main_source.index("translater.preload_argos_runtime()")
        qt_at = main_source.index("from PyQt5 import QtCore")
        self.assertLess(preload_at, qt_at)

if __name__ == "__main__":
    unittest.main()


def test_invalid_metadata_does_not_hide_other_installed_directions(tmp_path):
    for name, metadata in [('non-object', []), ('invalid-code', {'from_code': [], 'to_code': 'en'}),
                           ('invalid-target', {'from_code': 'sv', 'to_code': ['en']}),
                           ('valid', {'from_code': ' EN ', 'to_code': 'de'})]:
        package = tmp_path / name
        package.mkdir()
        _model_files(package)
        (package / 'metadata.json').write_text(json.dumps(metadata), encoding='utf-8')
    assert translater.argos_installed_direct_pairs_fast([tmp_path]) == {('en', 'de')}


def test_worker_protocol_survives_native_diagnostic(tmp_path):
    worker = tmp_path / 'fixture.py'
    worker.write_text('import os\nos.write(1, b"native runtime: optional service unavailable\\n")\n'
                      'print(\'{"result":null,"pair_installed":false,"statuses":[],"error":""}\')\n', encoding='utf-8')
    result = translater._run_argos_worker_request_inner({'action': 'probe'}, timeout=10, _worker_path=str(worker))
    assert result['error'] == '' and result['pair_installed'] is False


def test_worker_events_may_be_split_inside_utf8(tmp_path):
    worker = tmp_path / 'fixture.py'
    worker.write_text(r'''
import json, sys, time
with open(sys.argv[1], encoding='utf-8') as stream:
    event_path = json.load(stream)['event_path']
with open(event_path, 'ab', buffering=0) as output:
    output.write(b'{"type":"status","message":"\xd0')
    time.sleep(.35)
    output.write(b'\x94\xd0\xb0"}\r\nnull\n')
print('{"result":"ok","error":""}')
''', encoding='utf-8')
    statuses = []
    result = translater._run_argos_worker_request_inner(
        {'action': 'probe'}, status_callback=statuses.append, timeout=10, _worker_path=str(worker))
    assert statuses == ['Да']
    assert result['result'] == 'ok'


def test_argos_discovery_follows_sdk_profile_without_loading_native_code(tmp_path, monkeypatch):
    from translation_availability import missing_provider

    monkeypatch.setattr(translater, '_managed_argos_runtime', lambda: None)
    monkeypatch.setattr(translater, 'arg_pkg', None)
    monkeypatch.setattr(translater, 'get_portable_dir', lambda: str(tmp_path / 'portable'))
    for key in ('HOME', 'USERPROFILE', 'XDG_DATA_HOME', 'XDG_CONFIG_HOME'):
        monkeypatch.setenv(key, str(tmp_path / key))
    monkeypatch.delenv('ARGOS_PACKAGES_DIR', raising=False)
    config = tmp_path / 'XDG_CONFIG_HOME' / 'argos-translate' / 'settings.json'
    config.parent.mkdir(parents=True)
    for name, lang in [('profile', 'es'), ('custom', 'de')]:
        package = tmp_path / name / (lang + '_en')
        package.mkdir(parents=True)
        _model_files(package, 'bpe.model')
        (package / 'metadata.json').write_text(json.dumps({'from_code': lang, 'to_code': 'en'}))
    config.write_text(json.dumps({'ARGOS_PACKAGES_DIR': str(tmp_path / 'profile')}))
    assert missing_provider('argos', 'es', 'en') is None
    assert missing_provider('argos', 'auto', 'en') is None
    monkeypatch.setenv('ARGOS_PACKAGES_DIR', str(tmp_path / 'custom'))
    assert translater.argos_installed_direct_pairs_fast() == {('de', 'en')}
    monkeypatch.delenv('ARGOS_PACKAGES_DIR')
    config.write_text('[]')
    assert translater.argos_installed_direct_pairs_fast() == set()
    assert translater.arg_pkg is None


def test_incomplete_models_and_non_translation_packages_do_not_offer_routes(tmp_path):
    for lang in ('de', 'it', 'es', 'fr', 'ru'):
        package = tmp_path / ('en_' + lang)
        package.mkdir()
        metadata = {'from_code': 'en', 'to_code': lang}
        if lang == 'ru':
            metadata['type'] = 'sbd'
        (package / 'metadata.json').write_text(json.dumps(metadata))
        if lang != 'de':
            _model_files(package)
        if lang == 'it':
            (package / 'model' / 'model.bin').write_bytes(b'')
        if lang == 'fr':
            (package / 'sentencepiece.model').unlink()
    assert translater.argos_installed_direct_pairs_fast([tmp_path]) == {('en', 'es')}


def test_legacy_offline_worker_cannot_inherit_an_online_argos_provider(tmp_path, monkeypatch):
    import pytest

    if importlib.util.find_spec('argostranslate') is None:
        pytest.skip('Argos runtime is not installed')
    for key in ('HOME', 'USERPROFILE', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'ARGOS_PACKAGES_DIR'):
        monkeypatch.setenv(key, str(tmp_path / key))
    monkeypatch.setenv('ARGOS_MODEL_PROVIDER', 'LIBRETRANSLATE')
    script = """
import sys
sys.path.insert(0, sys.argv[1])
import translater
assert translater._ensure_argos_available()
assert translater.arg_pkg.settings.model_provider.name == 'OPENNMT'
"""
    proc = subprocess.run([sys.executable, '-c', script, str(ROOT / 'src')],
                          capture_output=True, timeout=25, text=True, check=False)
    assert proc.returncode == 0, proc.stderr


def test_argos_model_change_releases_the_sdk_cache_too(monkeypatch):
    sdk = SimpleNamespace(installed_translates=[object()], get_installed_languages=mock.Mock())
    monkeypatch.setattr(translater, 'arg_tr', sdk)
    monkeypatch.setattr(translater, '_argos_languages_cache', {'de': object()})
    monkeypatch.setattr(translater, '_argos_translations_cache', {('de', 'en'): object()})
    translater._invalidate_argos_cache()
    assert sdk.installed_translates == []
    sdk.get_installed_languages.cache_clear.assert_called_once_with()
    assert translater._argos_languages_cache is None and not translater._argos_translations_cache


def test_worker_protocol_rejects_multiple_responses(tmp_path):
    worker = tmp_path / 'fixture.py'
    worker.write_text('print(\'{"result":"one","error":""}\')\nprint(\'{"result":"two","error":""}\')\n', encoding='utf-8')
    with unittest.TestCase().assertRaisesRegex(RuntimeError, 'invalid output'):
        translater._run_argos_worker_request_inner({'action': 'probe'}, timeout=10, _worker_path=str(worker))


def test_legacy_worker_probes_a_valid_direction_beside_damaged_package_metadata(tmp_path, monkeypatch):
    from importlib.util import find_spec
    import pytest

    if find_spec('argostranslate') is None:
        pytest.skip('Argos runtime is not installed')
    root = tmp_path / 'packages'
    for name, metadata in (
        ('broken', []),
        ('invalid-language', {'from_code': ['en'], 'to_code': 'de'}),
        ('unfinished', None),
        ('missing-model', {'from_code': 'en', 'to_code': 'de'}),
        ('bad-display-name', {'from_code': 'it', 'from_name': [], 'to_code': 'ar'}),
        ('en_es', {'from_code': 'en', 'to_code': 'es', 'from_name': 'English', 'to_name': 'Spanish'}),
    ):
        folder = root / name
        folder.mkdir(parents=True)
        if name not in ('missing-model', 'unfinished'):
            _model_files(folder)
        if metadata is not None:
            (folder / 'metadata.json').write_text(json.dumps(metadata), encoding='utf-8')
    monkeypatch.delenv('CLICKNTRANSLATE_ARGOS_WORKER', raising=False)
    monkeypatch.delenv('ARGOS_TRANSLATE_PACKAGE_DIR', raising=False)
    monkeypatch.setenv('ARGOS_PACKAGES_DIR', str(root))
    monkeypatch.setattr(translater, 'get_portable_dir', lambda: str(tmp_path / 'portable'))
    for variable in ('HOME', 'USERPROFILE', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME'):
        monkeypatch.setenv(variable, str(tmp_path / variable))
    reply = translater._run_argos_worker_request_inner(
        {'action': 'probe', 'source_code': 'en', 'target_code': 'es'},
        timeout=30, _worker_path=str(ROOT / 'src' / 'argos_worker.py'),
    )
    assert reply['error'] == '' and reply['pair_installed'] is True
    reply = translater._run_argos_worker_request_inner(
        {'action': 'probe', 'source_code': 'en', 'target_code': 'de'},
        timeout=30, _worker_path=str(ROOT / 'src' / 'argos_worker.py'),
    )
    assert reply['error'] == '' and reply['pair_installed'] is False
    assert (root / 'broken' / 'metadata.json').read_text(encoding='utf-8') == '[]'


def _legacy_argos_profile(tmp_path, monkeypatch):
    import pytest

    if importlib.util.find_spec('argostranslate') is None:
        pytest.skip('Argos runtime is required')
    home = tmp_path / 'home'
    legacy = home / '.local' / 'share' / 'argos-translate' / 'packages'
    model = legacy / 'en_es'
    model.mkdir(parents=True)
    _model_files(model)
    (model / 'metadata.json').write_text(json.dumps({
        'from_code': 'en', 'to_code': 'es', 'from_name': 'English', 'to_name': 'Spanish',
    }), encoding='utf-8')
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setattr(translater, 'get_portable_dir', lambda: str(tmp_path / 'portable'))
    for variable in ('XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_CONFIG_HOME'):
        monkeypatch.setenv(variable, str(tmp_path / variable))
    for variable in ('CLICKNTRANSLATE_ARGOS_WORKER', 'ARGOS_PACKAGES_DIR', 'ARGOS_TRANSLATE_PACKAGE_DIR'):
        monkeypatch.delenv(variable, raising=False)
    return legacy


def test_worker_finds_legacy_argos_package_after_xdg_data_home_changes(tmp_path, monkeypatch):
    legacy = _legacy_argos_profile(tmp_path, monkeypatch)
    assert translater.argos_installed_direct_pairs_fast([legacy]) == {('en', 'es')}
    reply = translater._run_argos_worker_request_inner(
        {'action': 'probe', 'source_code': 'en', 'target_code': 'es'},
        timeout=25, _worker_path=str(ROOT / 'src' / 'argos_worker.py'),
    )
    assert reply['error'] == '' and reply['pair_installed'] is True


def test_worker_recognizes_portable_model_outside_sdk_roots(tmp_path, monkeypatch):
    legacy = _legacy_argos_profile(tmp_path, monkeypatch)
    portable = tmp_path / 'portable' / 'argos' / 'data' / 'argos-translate' / 'packages'
    portable.parent.mkdir(parents=True)
    legacy.rename(portable)
    monkeypatch.setenv('ARGOS_PACKAGES_DIR', str(tmp_path / 'empty-packages'))
    assert translater.argos_installed_direct_pairs_fast() == {('en', 'es')}
    reply = translater._run_argos_worker_request_inner(
        {'action': 'probe', 'source_code': 'en', 'target_code': 'es'},
        timeout=25, _worker_path=str(ROOT / 'src' / 'argos_worker.py'),
    )
    assert reply['error'] == '' and reply['pair_installed'] is True


def test_strict_argos_runtime_keeps_its_package_directory_isolated(tmp_path, monkeypatch):
    legacy = _legacy_argos_profile(tmp_path, monkeypatch)
    packages = tmp_path / 'managed-packages'
    packages.mkdir()
    monkeypatch.setenv('ARGOS_PACKAGES_DIR', str(packages))
    script = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import translater
assert translater._ensure_argos_available(strict_installed_packages=True)
assert Path(sys.argv[2]) not in translater.arg_pkg.settings.package_dirs
assert Path(sys.argv[3]) in translater.arg_pkg.settings.package_dirs
"""
    result = subprocess.run(
        [sys.executable, '-c', script, str(ROOT / 'src'), str(legacy), str(packages)],
        timeout=25, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
