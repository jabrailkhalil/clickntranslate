import requests
import json
import os
import sys
import subprocess
import re
import shutil
import tempfile
import time
import types
import zipfile
import zlib
import hashlib
import threading
from contextlib import nullcontext
from atomic_storage import read_cached_settings
from provider_catalog import API_TRANSLATORS
from copy import deepcopy
from languages import language_english_name, translator_api_code
from translation_chunks import (
    ARGOS_CHAR_LIMIT, PROVIDER_BYTE_LIMITS, split_text, restore_boundary_whitespace, valid_provider_text,
)
from translation_availability import OfflineProviderUnavailable
import platform_support
import portable_paths

# Optional Argos Translate (offline). GUI/source imports stay lightweight;
# native libraries and model initialization belong to demand-started workers.
HAS_ARGOS = True
arg_pkg = None
arg_tr = None
_argos_import_error = None

# argostranslate.sbd imports stanza and minisbd unconditionally to split text into
# sentences. stanza pulls in torch (~2 GB, excluded from the build) and minisbd
# pulls in onnxruntime. Neither native stack is needed here: both imports are
# stubbed and every Argos sentencizer is replaced by _SentenceSplitter below.
ARGOS_DEFAULT_CHUNK_TYPE = "MINISBD"

# Match only the start of a punctuation run, even in long, noisy OCR text.
# The trailing whitespace is the delimiter; punctuation remains in the sentence.
_SENTENCE_END_RE = re.compile(r"(?<![.!?؟…。！？])[.!?؟…。！？]+[\"'”’»)\]]*(?:\s+|$)")
_MAX_SENTENCE_CHARS = 250
_MODULE_NOT_LOADED = object()


class ArgosInstallCancelledError(RuntimeError):
    """Raised when the user cancels an Argos language-package download."""


def split_sentences(text):
    """Splits a paragraph into sentences without any native dependency."""
    text = str(text or "")
    if not text.strip():
        return []
    sentences = []
    parts = []
    start = 0
    for match in _SENTENCE_END_RE.finditer(text):
        # Keep terminal punctuation/quotes, but not the whitespace after them.
        end = match.end()
        while end > match.start() and text[end - 1].isspace():
            end -= 1
        parts.append(text[start:end])
        start = match.end()
    if start < len(text):
        parts.append(text[start:])

    for part in parts or [text]:
        part = part.strip()
        if len(part) > _MAX_SENTENCE_CHARS:
            # The model's shorter sentence limit needs the same protection
            # against splitting a letter from its marks as the request limit.
            for piece in split_text(part, max_chars=_MAX_SENTENCE_CHARS):
                piece = piece.strip()
                if piece:
                    sentences.append(piece)
        elif part:
            sentences.append(part)
    return sentences or [text.strip()]


class _SentenceSplitter:
    """Drop-in replacement for the argostranslate sentencizers."""

    def __init__(self, pkg=None):
        self.pkg = pkg

    def split_sentences(self, text):
        return split_sentences(text)

    def __str__(self):
        return "Click'n'Translate sentence splitter"


def _make_module_stub(name, attributes):
    stub = types.ModuleType(name)
    for attribute, value in attributes.items():
        setattr(stub, attribute, value)
    stub.__argos_stub__ = True
    return stub


def _unavailable_sentencizer(*args, **kwargs):
    raise RuntimeError(
        "This sentence splitter is not bundled; Click'n'Translate splits sentences itself."
    )


def _prepare_argos_environment():
    """Makes argostranslate importable without torch/stanza/onnxruntime."""
    if portable_paths.is_windows_packaged() or platform_support.IS_MAC:
        # Keep native Mac data in Application Support and MSIX data in its
        # writable LocalState. Never write inside the signed application.
        argos_root = os.path.join(portable_paths.portable_base_dir(), "argos")
        os.environ.setdefault("XDG_DATA_HOME", os.path.join(argos_root, "data"))
        os.environ.setdefault("XDG_CONFIG_HOME", os.path.join(argos_root, "config"))
        os.environ.setdefault("XDG_CACHE_HOME", os.path.join(argos_root, "cache"))
    os.environ["ARGOS_CHUNK_TYPE"] = ARGOS_DEFAULT_CHUNK_TYPE
    if "stanza" not in sys.modules:
        sys.modules["stanza"] = _make_module_stub("stanza", {"Pipeline": _unavailable_sentencizer})
    if "minisbd" not in sys.modules:
        models = _make_module_stub(
            "minisbd.models",
            {
                "cache_dir": "",
                "list_models": lambda: [],
                "get_model_file": lambda *args, **kwargs: "",
            },
        )
        sys.modules["minisbd"] = _make_module_stub(
            "minisbd", {"SBDetect": _unavailable_sentencizer, "models": models}
        )
        sys.modules["minisbd.models"] = models


def _install_sentence_splitter(loaded_tr):
    """Points every argostranslate sentencizer at our dependency-free splitter."""
    for attribute in ("MiniSBDSentencizer", "StanzaSentencizer", "SpacySentencizerSmall"):
        if hasattr(loaded_tr, attribute):
            setattr(loaded_tr, attribute, _SentenceSplitter)


def _argos_model_files_present(folder):
    """Cheap structural check for interrupted legacy or manual extractions."""
    import stat

    def has_data(path):
        info = os.stat(path)
        return stat.S_ISREG(info.st_mode) and info.st_size > 0

    try:
        # Match Argos' tokenizer preference, including a broken SentencePiece
        # file next to a valid BPE model, which the SDK would never select.
        tokenizer = os.path.join(folder, 'sentencepiece.model')
        if not os.path.exists(tokenizer):
            tokenizer = os.path.join(folder, 'bpe.model')
        return has_data(os.path.join(folder, 'model', 'model.bin')) and has_data(tokenizer)
    except OSError:
        return False


def _legacy_argos_package_reader(sdk):
    """Keep unpacked legacy models independent if an adjacent package is damaged."""
    from pathlib import Path

    def get_installed_packages(path=None):
        packages = []
        with sdk.package_lock:
            for root in sdk.settings.package_dirs if path is None else path:
                try:
                    candidates = list(Path(root).iterdir())
                except OSError:
                    continue
                for candidate in candidates:
                    try:
                        if not candidate.is_dir():
                            continue
                        model = sdk.Package(candidate)
                        if model.type == 'translate':
                            if not (isinstance(model.from_code, str) and isinstance(model.to_code, str)
                                    and _argos_model_files_present(candidate)):
                                continue
                            model.from_code = model.from_code.strip().lower()
                            model.to_code = model.to_code.strip().lower()
                            if not model.from_code or not model.to_code or model.from_code == model.to_code:
                                continue
                            # The SDK sorts all languages by name. One malformed
                            # display name must not suppress unrelated languages.
                            if not isinstance(model.from_name, str):
                                model.from_name = model.from_code
                            if not isinstance(model.to_name, str):
                                model.to_name = model.to_code
                        packages.append(model)
                    except (AttributeError, OSError, TypeError, ValueError):
                        # An incomplete extraction or unreadable metadata file
                        # must not suppress all other directories in this profile.
                        continue
        return packages

    return get_installed_packages


def _ensure_argos_available(*, strict_installed_packages=False):
    global HAS_ARGOS, arg_pkg, arg_tr, _argos_import_error
    if not HAS_ARGOS:
        return False
    if arg_pkg is not None and arg_tr is not None:
        return True
    _prepare_argos_environment()
    # Argos is explicitly offline in this app. A user-wide SDK configuration
    # can otherwise route local text to LibreTranslate or OpenAI.
    previous_provider = os.environ.get('ARGOS_MODEL_PROVIDER')
    os.environ['ARGOS_MODEL_PROVIDER'] = 'OPENNMT'
    # CTranslate2 imports torch only for model conversion helpers. Translation
    # does not need it, and loading torch after Qt on Windows can crash the
    # process. Make that optional import behave exactly like the frozen build,
    # where torch is excluded, then restore the import table afterwards.
    previous_torch = sys.modules.get("torch", _MODULE_NOT_LOADED)
    previous_spacy = sys.modules.get("spacy", _MODULE_NOT_LOADED)
    if previous_torch is _MODULE_NOT_LOADED:
        sys.modules["torch"] = None
    if previous_spacy is _MODULE_NOT_LOADED:
        # argostranslate.sbd imports SpaCy even when the configured splitter is
        # MiniSBD.  Click'n'Translate replaces every sentencizer below, so
        # loading SpaCy here only adds hundreds of milliseconds to source/Linux
        # startup and cannot affect translation quality.
        sys.modules["spacy"] = None
    try:
        import argostranslate.package as loaded_pkg
        import argostranslate.translate as loaded_tr
        loaded_pkg.settings.model_provider = loaded_pkg.settings.ModelProvider.OPENNMT
        if not strict_installed_packages:
            from pathlib import Path
            loaded_pkg.settings.package_dirs = [
                Path(root) for root in _legacy_argos_package_dirs(loaded_pkg)
            ]
    except Exception as exc:
        HAS_ARGOS = False
        _argos_import_error = exc
        print(f"Argos Translate недоступен: {exc}")
        return False
    finally:
        if previous_provider is None:
            os.environ.pop('ARGOS_MODEL_PROVIDER', None)
        else:
            os.environ['ARGOS_MODEL_PROVIDER'] = previous_provider
        if previous_torch is _MODULE_NOT_LOADED:
            sys.modules.pop("torch", None)
        if previous_spacy is _MODULE_NOT_LOADED:
            sys.modules.pop("spacy", None)
    _install_sentence_splitter(loaded_tr)
    if not strict_installed_packages:
        loaded_pkg.get_installed_packages = _legacy_argos_package_reader(loaded_pkg)
    arg_pkg = loaded_pkg
    arg_tr = loaded_tr
    return True


def preload_argos_runtime():
    """Native models stay in demand-started workers, including source runs."""
    return bool(_argos_worker_path())


def argos_unavailable_reason():
    """Returns why the offline Argos runtime cannot be used, or '' when it can."""
    if _argos_worker_path():
        return ''
    if getattr(sys, "frozen", False) and not os.environ.get("CLICKNTRANSLATE_ARGOS_WORKER"):
        return "Argos offline worker is missing from this build."
    if _ensure_argos_available():
        return ""
    if _argos_import_error is None:
        return "Argos offline runtime is unavailable in this build."
    return f"Argos offline runtime is unavailable in this build: {_argos_import_error}"

def get_app_dir():
    if hasattr(sys, '_MEIPASS'):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(sys.argv[0]))

def get_portable_dir():
    return portable_paths.portable_base_dir()


def _managed_argos_runtime():
    if os.environ.get('CLICKNTRANSLATE_ARGOS_WORKER'):
        return None
    from component_runtime import managed_runtime
    return managed_runtime('argos')


def _argos_cache_identity(runtime):
    # Reinstall UUIDs may change while the approved runtime/model bytes do not.
    if not runtime:
        return 'argos'
    plan = json.dumps(runtime['receipt']['files'], sort_keys=True, separators=(',', ':'))
    return 'argos:models-v1:' + hashlib.sha256(plan.encode('utf-8')).hexdigest()[:20]


def _argos_worker_path():
    """Returns the packaged non-Qt Argos worker, or an empty string."""
    if os.environ.get('CLICKNTRANSLATE_ARGOS_WORKER'):
        return ''
    runtime = _managed_argos_runtime()
    if runtime:
        return runtime['command'][0]
    return _legacy_argos_worker_path()


def _legacy_argos_worker_path():
    if os.environ.get('CLICKNTRANSLATE_ARGOS_WORKER'):
        return ''
    if not getattr(sys, "frozen", False):
        from importlib.util import find_spec
        if find_spec('argostranslate') is None:
            return ''
        worker = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'argos_worker.py')
        return worker if os.path.isfile(worker) else ''
    executable_dir = os.path.dirname(sys.executable)
    worker_name = platform_support.executable_name("ArgosWorker")
    for path in (
        os.path.join(executable_dir, "_internal", worker_name),
        os.path.join(executable_dir, worker_name),
    ):
        if os.path.isfile(path):
            return path
    return ""


def _argos_context_worker_path(cache):
    if 'argos' in getattr(cache, '_bound_identities', {}):
        runtime = cache._argos_runtime
        return runtime['command'][0] if runtime else cache._argos_legacy_worker_path
    return _argos_worker_path()


def argos_runtime_available():
    return bool(_argos_worker_path()) or _ensure_argos_available()

def get_data_file(filename):
    data_dir = os.path.join(get_portable_dir(), "data")
    if not os.path.isdir(data_dir):
        os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, filename)

# --- Кэширование конфигурации ---
_translator_config_cache = None
_translator_config_revision = None

HYMT_MODEL_FILE = "HY-MT1.5-1.8B-Q4_K_M.gguf"
HYMT_ENGINE_KEY = "hymt"
HYMT_DISPLAY_NAME = "Hy-MT"
_hymt_runtime_cache = None

def get_cached_translator_config():
    """Возвращает закэшированную конфигурацию переводчика."""
    global _translator_config_cache, _translator_config_revision
    _translator_config_cache, _translator_config_revision = read_cached_settings(
        get_data_file("config.json"), _translator_config_cache, _translator_config_revision, default=dict)
    return _translator_config_cache

# --- Кэширование языков и объектов перевода Argos ---
_argos_languages_cache = None
_argos_translations_cache = {}

def _get_argos_languages():
    """Возвращает закэшированные языки Argos."""
    global _argos_languages_cache
    if _argos_languages_cache is None and _ensure_argos_available():
        _argos_languages_cache = {lang.code: lang for lang in arg_tr.get_installed_languages()}
    return _argos_languages_cache or {}

def _invalidate_argos_cache():
    """Сбрасывает кэш языков Argos после установки новых моделей."""
    global _argos_languages_cache, _argos_translations_cache
    _argos_languages_cache = None
    _argos_translations_cache = {}
    # Argos 1.11 holds native models both in the memoized language graph and
    # in a process-global list keyed only by direction. Drop both on changes.
    clear_languages = getattr(getattr(arg_tr, 'get_installed_languages', None), 'cache_clear', None)
    if callable(clear_languages):
        clear_languages()
    cached = getattr(arg_tr, 'installed_translates', None)
    if isinstance(cached, list):
        cached.clear()

def _get_translation_object(source_code, target_code):
    """Возвращает закэшированный объект перевода."""
    key = (source_code, target_code)
    if key not in _argos_translations_cache:
        langs = _get_argos_languages()
        source_lang = langs.get(source_code)
        target_lang = langs.get(target_code)
        if source_lang and target_lang:
            _argos_translations_cache[key] = source_lang.get_translation(target_lang)
        else:
            _argos_translations_cache[key] = None
    return _argos_translations_cache[key]


def _local_hymt_dir():
    return os.path.join(get_portable_dir(), "translators", "hymt")


def _find_hymt_model_under(root_dir):
    if not root_dir or not os.path.isdir(root_dir):
        return ""
    direct_path = os.path.join(root_dir, HYMT_MODEL_FILE)
    if os.path.isfile(direct_path):
        return direct_path
    for current_root, _dirs, files in os.walk(root_dir):
        for name in files:
            lower = name.lower()
            if lower == HYMT_MODEL_FILE.lower() or (lower.endswith(".gguf") and "hy-mt" in lower):
                return os.path.join(current_root, name)
    return ""


def hymt_runner_names():
    """llama.cpp runner file names for this platform."""
    stems = ("hymt", "llama-cli", "llama-run", "main")
    return tuple(platform_support.executable_name(stem).lower() for stem in stems)


def _find_hymt_runner_under(root_dir):
    if not root_dir or not os.path.isdir(root_dir):
        return ""
    candidates = hymt_runner_names()
    for name in candidates:
        direct_path = os.path.join(root_dir, name)
        if os.path.isfile(direct_path):
            return direct_path
    for current_root, _dirs, files in os.walk(root_dir):
        lower_files = {name.lower(): name for name in files}
        for candidate in candidates:
            if candidate in lower_files:
                return os.path.join(current_root, lower_files[candidate])
    return ""


def _get_hymt_runtime():
    global _hymt_runtime_cache
    from component_runtime import managed_runtime
    managed = managed_runtime('hymt')
    if managed:
        from component_hymt import runtime_info
        from component_catalog import ComponentError
        try:
            return runtime_info(managed['folder'], managed['receipt'])
        except ComponentError:
            return {'root':str(managed['folder']), 'model':'', 'runner':''}
    from component_hymt import legacy_disabled
    if legacy_disabled():
        return {'root':_local_hymt_dir(), 'model':'', 'runner':''}
    if _hymt_runtime_cache is not None:
        return _hymt_runtime_cache
    root_dir = _local_hymt_dir()
    runtime = {
        "root": root_dir,
        "model": _find_hymt_model_under(root_dir),
        "runner": _find_hymt_runner_under(root_dir),
    }
    _hymt_runtime_cache = runtime
    return runtime


def hymt_installed():
    runtime = _get_hymt_runtime()
    return bool(runtime.get('model') and runtime.get('runner')
                and os.path.isfile(runtime['model']) and os.path.isfile(runtime['runner']))


_HYMT_CHINESE_LANGUAGE_NAMES = {
    "en": "英语", "ru": "俄语", "de": "德语", "fr": "法语",
    "es": "西班牙语", "it": "意大利语", "pt": "葡萄牙语", "pl": "波兰语",
    "uk": "乌克兰语", "tr": "土耳其语", "nl": "荷兰语", "zh": "中文",
    "ja": "日语", "ko": "韩语", "ar": "阿拉伯语", "hi": "印地语",

    'id': '印尼语',
}


def _build_hymt_prompt(text, source_code, target_code):
    target_name = language_english_name(target_code)
    if source_code == "zh" or target_code == "zh":
        target_name = _HYMT_CHINESE_LANGUAGE_NAMES.get(target_code, target_name)
        user_text = f"将以下文本翻译为{target_name}，注意只需要输出翻译后的结果，不要额外解释：\n\n{text}"
    else:
        user_text = (
            f"Translate the following segment into {target_name}, "
            f"without additional explanation.\n\n{text}"
        )
    # llama-cli applies the model's chat template itself. Supplying Tencent's
    # special tokens here nests two conversations and can produce token-only
    # output instead of a translation, especially for longer input.
    return user_text


def _clean_hymt_output(output, prompt):
    text = (output or "").strip()
    if not text:
        return ""
    if prompt and prompt in text:
        text = text.rsplit(prompt, 1)[-1].strip()
    elif prompt:
        # Recent llama-cli versions echo only the first 500 characters even
        # with --no-display-prompt. Remove only an echo matching our own input.
        echo = re.search(r"(?m)^> ([\s\S]*?) \.\.\. \(truncated\)\r?\n\r?\n", text)
        if echo and prompt.startswith(echo.group(1)):
            text = text[echo.end():].strip()
    markers = [
        "<｜hy_Assistant｜>",
        "<|assistant|>",
        "Assistant:",
    ]
    for marker in markers:
        if marker in text:
            text = text.split(marker)[-1].strip()
    text = re.sub(r"^\s*>\s*", "", text).strip()
    stop_markers = [
        "<｜hy_place▁holder▁no▁2｜>",
        "<｜hy_place▁holder▁no▁8｜>",
        "<｜hy_User｜>",
        "<|end|>",
        "</s>",
        "Exiting...",
        "llama_perf_",
    ]
    for marker in stop_markers:
        if marker in text:
            text = text.split(marker)[0].strip()
    service_lines = (
        "Loading model...",
        "available commands:",
        "/exit",
        "/regen",
        "/clear",
        "/read",
        "/glob",
        "build      :",
        "model      :",
        "modalities :",
    )
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if lines:
                lines.append("")
            continue
        if any(stripped.startswith(prefix) for prefix in service_lines):
            continue
        if set(stripped) <= {"▄", "▀", "█", " ", "\t"}:
            continue
        lines.append(line)
    text = "\n".join(lines).strip()
    text = re.sub(r"^translation\s*:\s*", "", text, flags=re.IGNORECASE).strip()
    if re.search(r"<｜hy_[^>]*｜>", text):
        raise RuntimeError("Hy-MT returned model control tokens instead of a translation.")
    return text.strip("\"' \r\n")


def hymt_translate(text, source_code, target_code, status_callback=None, *, cancel_callback=None, _cache=None, partial_callback=None):
    from component_runtime import managed_runtime
    managed = managed_runtime('hymt')
    if managed:
        from component_hymt import translate, cache_identity
        from component_catalog import component_store_path
        from component_store import ComponentStore
        if _cache is not None:
            _cache._bound_identities['hymt'] = cache_identity(managed['receipt'])
        def check_cancel():
            _check_translation_cancelled(cancel_callback)
        with ComponentStore(component_store_path()).lease(managed['receipt']['generation']):
            _emit_status(status_callback, HYMT_DISPLAY_NAME)
            return _translate_chunks(text, PROVIDER_BYTE_LIMITS['hymt'], lambda chunk: translate(
                managed['folder'], managed['receipt'], chunk, source_code, target_code,
                check_cancel=check_cancel), cache=_cache, engine='hymt',
                cancel_callback=cancel_callback, partial_callback=partial_callback)
    # Bound each generation as well as its prompt; otherwise a long input can
    # silently hit the output-token cap and return an incomplete translation.
    return _translate_chunks(text, PROVIDER_BYTE_LIMITS['hymt'], lambda chunk: _hymt_translate_chunk(
        chunk, source_code, target_code, status_callback=status_callback,
    ), cache=_cache, engine='hymt', cancel_callback=cancel_callback, partial_callback=partial_callback)


def _hymt_translate_chunk(text, source_code, target_code, status_callback=None):
    runtime = _get_hymt_runtime()
    model_path = runtime.get("model")
    runner_path = runtime.get("runner")
    if not model_path or not runner_path or not os.path.isfile(model_path) or not os.path.isfile(runner_path):
        raise OfflineProviderUnavailable('hymt', source_code, target_code,
            "Hy-MT не установлен. Установите пакет Hy-MT в настройках переводчика."
        )

    if status_callback:
        try:
            status_callback("Запуск Hy-MT…")
        except Exception:
            pass

    prompt = _build_hymt_prompt(text, source_code, target_code)
    max_tokens = max(96, min(2048, int(len(text) * 1.6) + 64))
    runner_dir = os.path.dirname(runner_path)
    env = platform_support.system_subprocess_env()
    env["PATH"] = runner_dir + os.pathsep + env.get("PATH", "")
    startupinfo = None
    creationflags = 0
    if sys.platform == "win32":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    def _run(cmd):
        return subprocess.run(
            cmd,
            cwd=runner_dir,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
            startupinfo=startupinfo,
            creationflags=creationflags,
        )

    # llama.cpp on Windows does not reliably decode non-ASCII prompt text from
    # argv. A UTF-8 prompt file keeps Cyrillic/CJK input intact end to end.
    prompt_path = ""
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".txt", prefix="clickntranslate_hymt_", delete=False
        ) as prompt_file:
            prompt_file.write(prompt)
            prompt_path = prompt_file.name

        base_cmd = [
            runner_path,
            "-m", model_path,
            "-f", prompt_path,
            "-n", str(max_tokens),
            "-c", "4096",
            "--temp", "0",
            "--top-p", "1",
            "--no-display-prompt",
            "--single-turn",
            "--no-warmup",
            "--no-perf",
            "--no-show-timings",
            "--log-disable",
            "--simple-io",
            "--no-escape",
        ]

        result = _run(base_cmd)
        if result.returncode != 0:
            err_text = (result.stderr or result.stdout or "").lower()
            if "unknown argument" in err_text or "invalid argument" in err_text:
                result = _run([
                    runner_path,
                    "-m", model_path,
                    "-f", prompt_path,
                    "-n", str(max_tokens),
                    "-c", "4096",
                    "--temp", "0",
                    "--top-p", "1",
                    "--no-display-prompt",
                    "--single-turn",
                ])
    finally:
        if prompt_path:
            try:
                os.unlink(prompt_path)
            except OSError:
                pass

    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"Hy-MT failed: {err[:1200]}")

    translated = _clean_hymt_output(result.stdout, prompt)
    if not translated:
        err = (result.stderr or "").strip()
        raise RuntimeError(f"Hy-MT returned empty translation. {err[:500]}")
    return translated

# --- helpers to install language packages on demand ---

def _emit_status(status_callback, message):
    if not status_callback:
        return
    try:
        status_callback(message)
    except Exception:
        pass


def _emit_argos_progress(progress_callback, message, downloaded_bytes, total_bytes):
    if not progress_callback:
        return
    try:
        progress_callback(str(message), int(downloaded_bytes), int(total_bytes))
    except Exception:
        pass


def _check_argos_install_cancelled(cancel_callback):
    if cancel_callback and cancel_callback():
        raise ArgosInstallCancelledError("Argos language-package installation was canceled.")


def _argos_archive_valid(path):
    try:
        with zipfile.ZipFile(path) as archive:
            return bool(archive.namelist()) and archive.testzip() is None
    except (OSError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error, ValueError, NotImplementedError):
        return False


def _download_argos_package(
    available_package,
    label,
    progress_callback=None,
    cancel_callback=None,
):
    """Download an Argos model atomically while reporting byte progress."""
    downloads_dir = os.fspath(arg_pkg.settings.downloads_dir)
    os.makedirs(downloads_dir, exist_ok=True)
    filename = f"{arg_pkg.argospm_package_name(available_package)}.argosmodel"
    destination = os.path.join(downloads_dir, filename)

    if os.path.isfile(destination) and _argos_archive_valid(destination):
        size = os.path.getsize(destination)
        _emit_argos_progress(progress_callback, label, size, size)
        return destination
    if os.path.exists(destination):
        try:
            os.remove(destination)
        except OSError:
            pass

    links = list(getattr(available_package, "links", None) or [])
    if not links:
        _check_argos_install_cancelled(cancel_callback)
        downloaded_path = os.fspath(available_package.download())
        _check_argos_install_cancelled(cancel_callback)
        if not _argos_archive_valid(downloaded_path):
            raise RuntimeError(f"Downloaded Argos package {label} is not a valid archive.")
        return downloaded_path

    # Two translation requests may prepare the same missing direction at once.
    # Never let them truncate or remove each other's in-progress download.
    descriptor, partial_path = tempfile.mkstemp(prefix=filename + '.', suffix='.part', dir=downloads_dir)
    os.close(descriptor)
    last_error = None
    download_attempts = [url for url in links for _attempt in range(3)]
    for url in download_attempts:
        try:
            _check_argos_install_cancelled(cancel_callback)
            try:
                os.remove(partial_path)
            except OSError:
                pass
            with requests.get(
                url,
                stream=True,
                timeout=(20, 180),
                headers={"User-Agent": "ClicknTranslate Argos package installer", "Accept-Encoding": "identity"},
            ) as response:
                response.raise_for_status()
                try:
                    total_bytes = int((response.headers.get("Content-Length") or "0").strip() or "0")
                except Exception:
                    total_bytes = 0
                downloaded_bytes = 0
                _emit_argos_progress(progress_callback, label, downloaded_bytes, total_bytes)
                with open(partial_path, "wb") as package_file:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        _check_argos_install_cancelled(cancel_callback)
                        if not chunk:
                            continue
                        package_file.write(chunk)
                        downloaded_bytes += len(chunk)
                        _emit_argos_progress(progress_callback, label, downloaded_bytes, total_bytes)
            _check_argos_install_cancelled(cancel_callback)
            if total_bytes and downloaded_bytes != total_bytes:
                raise RuntimeError(
                    f"Incomplete Argos package download for {label}: "
                    f"received {downloaded_bytes} of {total_bytes} bytes."
                )
            if not _argos_archive_valid(partial_path):
                raise RuntimeError(f"Downloaded Argos package {label} is not a valid archive.")
            os.replace(partial_path, destination)
            return destination
        except ArgosInstallCancelledError:
            try:
                os.remove(partial_path)
            except OSError:
                pass
            raise
        except Exception as exc:
            last_error = exc
            try:
                os.remove(partial_path)
            except OSError:
                pass

    raise RuntimeError(f"Failed to download Argos package {label}: {last_error}")


def models_installed_ru_en():
    """Return True if both RU and EN language models are installed in Argos."""
    if _managed_argos_runtime():
        return {('ru','en'), ('en','ru')}.issubset(argos_installed_direct_pairs_fast())
    if not _ensure_argos_available():
        return False
    try:
        return {("ru", "en"), ("en", "ru")}.issubset(_installed_pairs())
    except Exception:
        return False


def _installed_pairs():
    try:
        return {(pkg.from_code, pkg.to_code) for pkg in arg_pkg.get_installed_packages()}
    except Exception:
        return set()


def _managed_argos_package_dirs(runtime):
    return [str(path) for path in (runtime['folder'] / 'models').glob('*') if path.is_dir()]


def _argos_package_data_dirs():
    """Return plausible Argos package roots without importing its native runtime."""
    runtime = _managed_argos_runtime()
    if runtime:
        return _managed_argos_package_dirs(runtime)
    _prepare_argos_environment()
    return _legacy_argos_package_dirs(arg_pkg)


def _legacy_argos_package_dirs(sdk):
    """Match the worker's package roots without importing Argos on the UI thread."""
    home = os.path.expanduser('~')
    if sdk is not None:
        candidates = list(sdk.settings.package_dirs)
    else:
        # Argos' get_setting gives environment variables precedence over JSON.
        configured = os.environ.get('ARGOS_PACKAGES_DIR')
        config_dir = os.environ.get('XDG_CONFIG_HOME') or os.path.join(home, '.config')
        try:
            if configured is None:
                with open(os.path.join(config_dir, 'argos-translate', 'settings.json'),
                          encoding='utf-8') as stream:
                    settings = json.load(stream)
                if isinstance(settings, dict):
                    configured = settings.get('ARGOS_PACKAGES_DIR')
        except (OSError, ValueError):
            pass
        data_dir = os.environ.get('XDG_DATA_HOME') or os.path.join(home, '.local', 'share')
        candidates = [configured if isinstance(configured, str) and configured and '\0' not in configured
                      else os.path.join(data_dir, 'argos-translate', 'packages')]
    # Upgrades may change XDG_DATA_HOME or move the portable app. Keep the
    # current SDK roots first. Managed workers never call this helper.
    candidates.extend([
        os.path.join(home, ".local", "share", "argos-translate", "packages"),
        os.path.join(get_portable_dir(), "argos", "data", "argos-translate", "packages"),
    ])
    result = []
    seen = set()
    for path in candidates:
        normalized = os.path.normcase(os.path.realpath(path))
        if normalized in seen:
            continue
        seen.add(normalized)
        result.append(os.path.abspath(path))
    return result


def argos_installed_direct_pairs_fast(package_dirs=None):
    """Read installed Argos directions from metadata without loading CTranslate2."""
    pairs = set()
    roots = _argos_package_data_dirs() if package_dirs is None else package_dirs
    for root in roots:
        if not os.path.isdir(root):
            continue
        try:
            package_names = os.listdir(root)
        except OSError:
            continue
        for package_name in package_names:
            metadata_path = os.path.join(root, package_name, "metadata.json")
            if not os.path.isfile(metadata_path):
                continue
            try:
                with open(metadata_path, "r", encoding="utf-8") as metadata_file:
                    metadata = json.load(metadata_file)
                if not isinstance(metadata, dict) or metadata.get('type', 'translate') != 'translate':
                    continue
                source, target = metadata.get("from_code"), metadata.get("to_code")
                if not isinstance(source, str) or not isinstance(target, str):
                    continue
                source, target = source.strip().lower(), target.strip().lower()
                if source and target and source != target and _argos_model_files_present(os.path.dirname(metadata_path)):
                    pairs.add((source, target))
            except (OSError, ValueError, TypeError):
                continue
    return pairs


def argos_installed_translation_pairs_fast(package_dirs=None):
    """Return usable direct and English-pivot routes from installed packages."""
    direct = argos_installed_direct_pairs_fast(package_dirs=package_dirs)
    codes = {code for pair in direct for code in pair}
    usable = set(direct)
    for source in codes:
        for target in codes:
            if source == target:
                continue
            if (source, "en") in direct and ("en", target) in direct:
                usable.add((source, target))
    return usable


def _normalize_argos_pairs(pairs):
    """Return unique, valid direct Argos package pairs in input order."""
    normalized = []
    seen = set()
    for pair in pairs or []:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        source_code = str(pair[0] or "").strip().lower()
        target_code = str(pair[1] or "").strip().lower()
        value = (source_code, target_code)
        if not source_code or not target_code or source_code == target_code or value in seen:
            continue
        seen.add(value)
        normalized.append(value)
    return normalized


def _argos_package_catalog_local(refresh=False):
    """Return serializable direct-package metadata for the package manager."""
    if not _ensure_argos_available():
        raise RuntimeError(argos_unavailable_reason())
    if refresh:
        arg_pkg.update_package_index()

    installed_packages = {
        (pkg.from_code, pkg.to_code): pkg
        for pkg in arg_pkg.get_installed_packages()
        if getattr(pkg, "from_code", "") and getattr(pkg, "to_code", "")
    }
    available_packages = {
        (pkg.from_code, pkg.to_code): pkg
        for pkg in arg_pkg.get_available_packages()
        if getattr(pkg, "from_code", "") and getattr(pkg, "to_code", "")
    }
    rows = []
    for pair in sorted(set(installed_packages) | set(available_packages)):
        installed = installed_packages.get(pair)
        available = available_packages.get(pair)
        package = available or installed
        rows.append(
            {
                "source_code": pair[0],
                "target_code": pair[1],
                "version": str(
                    getattr(installed, "package_version", "")
                    or getattr(available, "package_version", "")
                    or ""
                ),
                "installed": installed is not None,
                "available": available is not None,
                "package_name": (
                    arg_pkg.argospm_package_name(package) if package is not None else ""
                ),
            }
        )
    return rows


def _install_argos_packages_local(
    pairs,
    status_callback=None,
    progress_callback=None,
    cancel_callback=None,
):
    """Install the selected direct Argos packages with one index refresh."""
    if not _ensure_argos_available():
        raise RuntimeError(argos_unavailable_reason())
    requested = _normalize_argos_pairs(pairs)
    if not requested:
        return []

    _check_argos_install_cancelled(cancel_callback)
    _emit_status(status_callback, "Обновление индекса пакетов…")
    arg_pkg.update_package_index()
    _check_argos_install_cancelled(cancel_callback)
    available = {
        (pkg.from_code, pkg.to_code): pkg
        for pkg in arg_pkg.get_available_packages()
    }
    installed = _installed_pairs()
    completed = []
    for pair in requested:
        if pair in installed:
            continue
        package = available.get(pair)
        label = f"{pair[0].upper()}→{pair[1].upper()}"
        if package is None:
            raise RuntimeError(f"Argos package {label} is not available.")
        _check_argos_install_cancelled(cancel_callback)
        _emit_status(status_callback, f"Загрузка {label}…")
        download_path = _download_argos_package(
            package,
            label,
            progress_callback=progress_callback,
            cancel_callback=cancel_callback,
        )
        _check_argos_install_cancelled(cancel_callback)
        _emit_status(status_callback, f"Установка {label}…")
        try:
            arg_pkg.install_from_path(download_path)
        finally:
            # Even a failed batch can have changed files on disk.
            _invalidate_argos_cache()
        installed.add(pair)
        completed.append(pair)
        _emit_status(status_callback, f"Пакет {label} установлен")
    return completed


def _uninstall_argos_packages_local(pairs, status_callback=None):
    """Uninstall selected direct Argos packages through the upstream API."""
    if not _ensure_argos_available():
        raise RuntimeError(argos_unavailable_reason())
    requested = set(_normalize_argos_pairs(pairs))
    if not requested:
        return []
    installed = list(arg_pkg.get_installed_packages())
    removed = []
    for pair in sorted(requested):
        matching = [pkg for pkg in installed if (pkg.from_code, pkg.to_code) == pair]
        if not matching:
            continue
        label = f"{pair[0].upper()}→{pair[1].upper()}"
        _emit_status(status_callback, f"Удаление {label}…")
        for package in matching:
            try:
                arg_pkg.uninstall(package)
            finally:
                _invalidate_argos_cache()
        removed.append(pair)
    return removed


def _plan_language_pair(source_code, target_code, available_pairs, installed_pairs):
    """Packages needed for source->target, pivoting through English when needed.

    Argos ships direct packages only for a subset of pairs; everything else goes
    through English, which Argos then chains automatically.
    """
    if not source_code or not target_code or source_code == target_code:
        return []
    direct = (source_code, target_code)
    if direct in installed_pairs:
        return []
    if direct in available_pairs:
        return [direct]
    pivot = [pair for pair in ((source_code, "en"), ("en", target_code)) if pair[0] != pair[1]]
    if all(pair in installed_pairs or pair in available_pairs for pair in pivot):
        return [pair for pair in pivot if pair not in installed_pairs]
    return []


def ensure_language_pair(
    source_code,
    target_code,
    status_callback=None,
    progress_callback=None,
    cancel_callback=None,
):
    """Downloads and installs the Argos packages needed for source->target.

    Returns True when something was installed.
    """
    if _managed_argos_runtime():
        direct = argos_installed_direct_pairs_fast()
        available = {(row['source_code'], row['target_code']) for row in argos_package_catalog()
                     if row['available']}
        plan = _plan_language_pair(source_code, target_code, available, direct)
        if not plan:
            return False
        install_argos_packages(plan, status_callback, progress_callback, cancel_callback)
        return True
    if not _ensure_argos_available():
        return False
    if _get_translation_object(source_code, target_code) is not None:
        return False
    try:
        _check_argos_install_cancelled(cancel_callback)
        _emit_status(status_callback, "Обновление индекса пакетов…")
        print("Обновление индекса пакетов...")
        arg_pkg.update_package_index()
        _check_argos_install_cancelled(cancel_callback)
        available = {(pkg.from_code, pkg.to_code): pkg for pkg in arg_pkg.get_available_packages()}
        plan = _plan_language_pair(source_code, target_code, set(available), _installed_pairs())
        if not plan:
            print(f"Пакет перевода для {source_code}->{target_code} не найден.")
            _emit_status(status_callback, f"Пакет {source_code.upper()}→{target_code.upper()} не найден")
            return False
        for pair in plan:
            label = f"{pair[0].upper()}→{pair[1].upper()}"
            _emit_status(status_callback, f"Загрузка {label}…")
            download_path = _download_argos_package(
                available[pair],
                label,
                progress_callback=progress_callback,
                cancel_callback=cancel_callback,
            )
            _check_argos_install_cancelled(cancel_callback)
            _emit_status(status_callback, f"Установка {label}…")
            try:
                arg_pkg.install_from_path(download_path)
            finally:
                _invalidate_argos_cache()
            print(f"Пакет {pair[0]}->{pair[1]} установлен.")
            _emit_status(status_callback, f"Пакет {label} установлен")
        return True
    except ArgosInstallCancelledError:
        _emit_status(status_callback, "Установка языкового пакета Argos отменена")
        raise
    except Exception as e:
        _emit_status(status_callback, f"Ошибка установки моделей: {e}")
        print(f"Не удалось автоматически установить модели Argos Translate: {e}")
        raise RuntimeError(f"Failed to install Argos language package: {e}") from e


def install_models(status_callback=None, progress_callback=None, cancel_callback=None):
    """Installs the RU<->EN packages (used by the module CLI and first run)."""
    ensure_language_pair(
        "ru", "en", status_callback=status_callback,
        progress_callback=progress_callback, cancel_callback=cancel_callback,
    )
    ensure_language_pair(
        "en", "ru", status_callback=status_callback,
        progress_callback=progress_callback, cancel_callback=cancel_callback,
    )


def ensure_models(status_callback=None, progress_callback=None, cancel_callback=None):
    if models_installed_ru_en():
        return  # обе модели уже есть
    install_models(
        status_callback=status_callback,
        progress_callback=progress_callback,
        cancel_callback=cancel_callback,
    )


def _try_argos_translate_local(
    text,
    source_code,
    target_code,
    status_callback=None,
    allow_install=True,
    progress_callback=None,
    cancel_callback=None,
    partial_callback=None,
):
    _check_translation_cancelled(cancel_callback)
    if not _ensure_argos_available():
        return None
    translation_obj = _get_translation_object(source_code, target_code)
    _check_translation_cancelled(cancel_callback)
    if translation_obj is None and allow_install:
        if ensure_language_pair(
            source_code,
            target_code,
            status_callback=status_callback,
            progress_callback=progress_callback,
            cancel_callback=cancel_callback,
        ):
            translation_obj = _get_translation_object(source_code, target_code)
    if translation_obj is None:
        return None
    if partial_callback:
        # Keep one loaded Argos model/worker for the entire request.
        result = _translate_chunks(text, None, translation_obj.translate, engine='argos',
                                 max_chars=ARGOS_CHAR_LIMIT, cancel_callback=cancel_callback,
                                 partial_callback=partial_callback)
    else:
        result = translation_obj.translate(text)
    _check_translation_cancelled(cancel_callback)
    return result


def _run_argos_worker_request(
    request,
    status_callback=None,
    progress_callback=None,
    cancel_callback=None,
    timeout=1800,
    partial_callback=None,
    chunk_callback=None,
    _cache=None,
):
    # Use the same generation selected for cache lookup, even during an update.
    bound = isinstance(_cache, _TranslationCache) and 'argos' in _cache._bound_identities
    runtime = _cache._argos_runtime if bound else _managed_argos_runtime()
    legacy_path = _cache._argos_legacy_worker_path if bound and runtime is None else None
    if isinstance(_cache, _TranslationCache):
        _cache._argos_runtime = runtime
        if runtime is None and not bound:
            legacy_path = _cache._argos_legacy_worker_path = _legacy_argos_worker_path()
        _cache._bound_identities['argos'] = _argos_cache_identity(runtime)
    from component_catalog import component_store_path
    from component_store import ComponentStore
    store = ComponentStore(component_store_path()) if runtime else None
    with (store.lease(runtime['receipt']['generation']) if runtime else nullcontext()):
        if (runtime and getattr(_cache, 'live_region', False) is True
                and request.get('action') == 'translate' and not request.get('allow_install')
                and not (status_callback or partial_callback or progress_callback or chunk_callback)):
            from argos_live import translate
            from native_worker_client import WorkerCancelled
            try:
                reply = translate(runtime, store, request, cancel_callback, timeout)
            except WorkerCancelled as exc:
                raise TranslationCancelledError('Translation canceled') from exc
            _check_translation_cancelled(cancel_callback)
            if reply is not None:
                return reply
        return _run_argos_worker_request_inner(request, status_callback, progress_callback,
            cancel_callback, timeout, partial_callback, runtime,
            **({'_worker_path': legacy_path} if legacy_path is not None else {}),
            **({'chunk_callback':chunk_callback} if chunk_callback is not None else {}))


def _cleanup_argos_request(directory):
    # Windows can keep stdout/stderr handles busy for several milliseconds
    # after a killed process has already signaled exit. Only retry that race.
    for delay in (.01, .03, .08, None):
        try:
            shutil.rmtree(directory)
            return
        except OSError as error:
            if delay is None or getattr(error, 'winerror', None) not in (5, 32, 33, 145):
                return
            time.sleep(delay)


def _run_argos_worker_request_inner(request, status_callback=None, progress_callback=None,
                                    cancel_callback=None, timeout=1800, partial_callback=None, runtime=None,
                                    chunk_callback=None, _worker_path=None):
    request = dict(request or {})
    action = str(request.get('action') or 'translate').lower()
    # Only legacy workers can modify packages. Give those the opportunity to
    # finish cleanup. Read-only model processes can be reaped immediately.
    installing = not runtime and (action in {'install_packages', 'uninstall_packages'} or
                                  (action == 'translate' and request.get('allow_install', False)))
    check_cancel = _check_argos_install_cancelled if installing else _check_translation_cancelled
    check_cancel(cancel_callback)
    deadline = time.monotonic() + float(timeout)

    def time_left():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Argos offline worker timed out.")
        return remaining

    time_left()
    worker_path = (runtime['command'][0] if runtime else
                   _argos_worker_path() if _worker_path is None else _worker_path)
    if not worker_path:
        raise RuntimeError("Argos offline worker is missing from this build.")

    request_dir = tempfile.mkdtemp(prefix="clickntranslate_argos_")
    request_path = os.path.join(request_dir, "request.json")
    event_path = os.path.join(request_dir, "events.jsonl")
    cancel_path = os.path.join(request_dir, "cancel")
    stdout_path = os.path.join(request_dir, "stdout.json")
    stderr_path = os.path.join(request_dir, "stderr.txt")
    process = None
    status_events_seen = 0
    event_offset = 0
    event_buffer = b""
    cancel_sent_at = None

    def drain_events():
        nonlocal status_events_seen, event_offset, event_buffer
        if not os.path.isfile(event_path):
            return
        try:
            # A poll may land in the middle of a multibyte character. Keep the
            # unfinished record as bytes until its newline has been written.
            with open(event_path, "rb") as event_file:
                event_file.seek(event_offset)
                event_buffer += event_file.read()
                event_offset = event_file.tell()
        except OSError:
            return
        lines = event_buffer.split(b"\n")
        event_buffer = lines.pop()
        for line in lines:
            if cancel_callback and cancel_callback():
                return
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") == "status":
                status_events_seen += 1
                _emit_status(status_callback, event.get("message", ""))
            elif event.get("type") == "progress":
                _emit_argos_progress(
                    progress_callback,
                    event.get("message", ""),
                    event.get("downloaded_bytes", 0),
                    event.get("total_bytes", 0),
                )
            elif event.get("type") == "translation" and partial_callback:
                partial_callback(str(event.get("text", "")),
                                 int(event.get("done", 0)), int(event.get("total", 0)))
            elif event.get('type') == 'chunk' and chunk_callback:
                chunk_callback(event)

    try:
        request['portable_root'] = get_portable_dir()
        if runtime:
            from component_catalog import native_data_path
            request['root_dir'] = native_data_path(runtime['folder'])
            request['work_dir'] = request_dir
        request["event_path"] = event_path
        request["cancel_path"] = cancel_path
        with open(request_path, "w", encoding="utf-8") as request_file:
            json.dump(request, request_file, ensure_ascii=False)

        startupinfo = None
        creationflags = 0
        if sys.platform == "win32":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        with open(stdout_path, "w", encoding="utf-8") as stdout_file, open(
            stderr_path, "w", encoding="utf-8", errors="replace"
        ) as stderr_file:
            command = ([*runtime['command'], request_path] if runtime else
                       [sys.executable, worker_path, request_path] if worker_path.endswith('.py') else
                       [worker_path, request_path])
            from component_runtime import worker_environment
            check_cancel(cancel_callback)
            time_left()
            environment = worker_environment(managed=runtime is not None)
            command, environment = platform_support.owned_worker_command(command, environment)
            # Environment preparation can outlive a short deadline or a closed window.
            check_cancel(cancel_callback)
            time_left()
            process = subprocess.Popen(
                command,
                stdout=stdout_file,
                stderr=stderr_file,
                text=True,
                encoding="utf-8",
                errors="replace",
                startupinfo=startupinfo,
                creationflags=creationflags,
                env=environment,
            )
            while process.poll() is None:
                if cancel_sent_at is None and cancel_callback and cancel_callback():
                    if not installing:
                        raise TranslationCancelledError('Translation canceled')
                    with open(cancel_path, "w", encoding="utf-8") as cancel_file:
                        cancel_file.write("cancel\n")
                    cancel_sent_at = time.monotonic()
                if cancel_sent_at is None:
                    drain_events()
                elif time.monotonic() - cancel_sent_at > 1:
                    raise ArgosInstallCancelledError("Argos language-package installation was canceled.")
                try:
                    process.wait(timeout=min(.1, time_left()))
                except subprocess.TimeoutExpired:
                    pass
            return_code = process.wait()
            if cancel_sent_at is not None:
                raise ArgosInstallCancelledError("Argos language-package installation was canceled.")
            check_cancel(cancel_callback)
            time_left()
            drain_events()
            check_cancel(cancel_callback)

        try:
            with open(stdout_path, "r", encoding="utf-8", errors="replace") as stdout_file:
                output = stdout_file.read().strip()
        except OSError:
            output = ""
        try:
            with open(stderr_path, "r", encoding="utf-8", errors="replace") as stderr_file:
                stderr_output = stderr_file.read().strip()
        except OSError:
            stderr_output = ""
        if return_code != 0:
            detail = stderr_output or output or f"exit code {return_code}"
            raise RuntimeError(f"Argos offline worker failed: {detail[:1200]}")
        try:
            from argos_protocol import decode_worker_reply
            payload = decode_worker_reply(output)
        except ValueError as exc:
            detail = stderr_output or output or "empty output"
            raise RuntimeError(f"Argos offline worker returned invalid output: {detail[:1200]}") from exc
        if not status_events_seen:
            for message in payload.get("statuses") or []:
                check_cancel(cancel_callback)
                _emit_status(status_callback, str(message))
        check_cancel(cancel_callback)
        return payload
    finally:
        if process is not None and process.poll() is None:
            try:
                process.kill()
            except OSError:
                pass  # The worker may have exited between poll and kill.
            try:
                process.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                pass
        _cleanup_argos_request(request_dir)


def argos_package_catalog(refresh=False):
    """Return Argos direct packages without loading its native runtime in Qt."""
    if _managed_argos_runtime():
        from component_argos import catalog_rows
        return catalog_rows(refresh=refresh)
    if _argos_worker_path():
        payload = _run_argos_worker_request(
            {"action": "catalog", "refresh": bool(refresh)},
            timeout=180,
        )
        if payload.get("error"):
            raise RuntimeError(str(payload["error"]))
        return list(payload.get("packages") or [])
    return _argos_package_catalog_local(refresh=refresh)


def install_argos_packages(
    pairs,
    status_callback=None,
    progress_callback=None,
    cancel_callback=None,
):
    """Install selected direct Argos packages in-process or via ArgosWorker."""
    pairs = _normalize_argos_pairs(pairs)
    if not pairs:
        return []
    from component_runtime import managed_install_supported
    if _managed_argos_runtime() or (not os.environ.get('CLICKNTRANSLATE_ARGOS_WORKER') and managed_install_supported()):
        _change_managed_argos(pairs, status_callback, progress_callback, cancel_callback)
        return pairs
    if _argos_worker_path():
        payload = _run_argos_worker_request(
            {"action": "install_packages", "pairs": pairs},
            status_callback=status_callback,
            progress_callback=progress_callback,
            cancel_callback=cancel_callback,
        )
        if payload.get("error"):
            error = str(payload["error"])
            if "ArgosInstallCancelledError" in error:
                raise ArgosInstallCancelledError(error)
            raise RuntimeError(error)
        return [tuple(pair) for pair in payload.get("installed") or []]
    return _install_argos_packages_local(
        pairs,
        status_callback=status_callback,
        progress_callback=progress_callback,
        cancel_callback=cancel_callback,
    )


def uninstall_argos_packages(pairs, status_callback=None):
    """Uninstall selected direct Argos packages in-process or via ArgosWorker."""
    pairs = _normalize_argos_pairs(pairs)
    if not pairs:
        return []
    if _managed_argos_runtime():
        _change_managed_argos(pairs, status_callback, remove=True)
        return pairs
    if _argos_worker_path():
        payload = _run_argos_worker_request(
            {"action": "uninstall_packages", "pairs": pairs},
            status_callback=status_callback,
            timeout=180,
        )
        if payload.get("error"):
            raise RuntimeError(str(payload["error"]))
        return [tuple(pair) for pair in payload.get("removed") or []]
    return _uninstall_argos_packages_local(pairs, status_callback=status_callback)


def _change_managed_argos(pairs=(), status_callback=None, progress_callback=None,
                           cancel_callback=None, *, remove=False):
    from component_argos import install
    from component_download import ComponentDownloader
    def check_cancel():
        _check_argos_install_cancelled(cancel_callback)
    def progress(url, done, total):
        match = re.search(r'translate-([a-z]{2,3})_([a-z]{2,3})-', url)
        label = f'{match[1].upper()}→{match[2].upper()}' if match else 'Argos'
        _emit_argos_progress(progress_callback, label, done, total)
    result = install(ComponentDownloader(check_cancel, progress), pairs=() if remove else pairs,
        remove_pairs=pairs if remove else (), legacy_pairs=argos_installed_direct_pairs_fast(),
        check_cancel=check_cancel,
        progress=lambda index, total: _emit_status(status_callback, f'Argos: {index + 1}/{total}'))
    _invalidate_argos_cache()
    return result


def argos_pair_installed(source_code, target_code, *, cancel_callback=None, _cache=None):
    """Return whether Argos can translate this pair without a download."""
    _check_translation_cancelled(cancel_callback)
    bound = isinstance(_cache, _TranslationCache) and 'argos' in _cache._bound_identities
    runtime = _cache._argos_runtime if bound else _managed_argos_runtime()
    if runtime:
        roots = _managed_argos_package_dirs(runtime)
        return source_code == target_code or (source_code, target_code) in argos_installed_translation_pairs_fast(roots)
    if _argos_context_worker_path(_cache):
        payload = _run_argos_worker_request(
            {
                "action": "probe",
                "source_code": source_code,
                "target_code": target_code,
            },
            timeout=60,
            cancel_callback=cancel_callback,
            _cache=_cache,
        )
        if payload.get("error"):
            raise RuntimeError(str(payload["error"]))
        return bool(payload.get("pair_installed"))
    if not _ensure_argos_available():
        return False
    return _get_translation_object(source_code, target_code) is not None


def _try_argos_translate_worker(
    text,
    source_code,
    target_code,
    status_callback=None,
    allow_install=True,
    progress_callback=None,
    cancel_callback=None,
    partial_callback=None,
    _cache=None,
):
    worker_path = _argos_context_worker_path(_cache)
    if not worker_path:
        return _try_argos_translate_local(
            text,
            source_code,
            target_code,
            status_callback=status_callback,
            allow_install=allow_install,
            progress_callback=progress_callback,
            cancel_callback=cancel_callback,
            partial_callback=partial_callback,
        )

    partial_delivered = False

    def report_partial(text, done, total):
        nonlocal partial_delivered
        partial_delivered = True
        partial_callback(text, done, total)

    def request_translation(install_allowed):
        _check_translation_cancelled(cancel_callback)
        payload = _run_argos_worker_request(
            {
                "action": "translate",
                "text": str(text or ""),
                "source_code": source_code,
                "target_code": target_code,
                "allow_install": bool(install_allowed),
                "stream_translation": bool(partial_callback),
            },
            status_callback=status_callback,
            progress_callback=progress_callback,
            cancel_callback=cancel_callback,
            partial_callback=report_partial if partial_callback else None,
            **({'_cache': _cache} if _cache is not None else {}),
        )
        _check_translation_cancelled(cancel_callback)
        if payload.get("error"):
            error = str(payload["error"])
            if "ArgosInstallCancelledError" in error:
                raise ArgosInstallCancelledError(error)
            if error.startswith("TranslationCancelledError:"):
                raise TranslationCancelledError('Translation canceled')
            raise RuntimeError(error)
        return payload.get("result")

    try:
        return request_translation(allow_install)
    except (ArgosInstallCancelledError, TranslationCancelledError, TimeoutError):
        raise
    except Exception as first_error:
        _check_translation_cancelled(cancel_callback)
        if partial_delivered:
            # Keep the displayed prefix and report the error; restarting the
            # model here would replay already delivered text into the UI.
            raise
        # Each packaged translation runs in a fresh worker. Directly after a
        # package install Windows may still be releasing model files, so retry
        # once only when a fresh probe confirms the complete route is installed.
        try:
            installed = argos_pair_installed(source_code, target_code, cancel_callback=cancel_callback, _cache=_cache)
            _check_translation_cancelled(cancel_callback)
            if not installed:
                raise first_error
            _emit_status(status_callback, "Retrying Argos translation…")
            return request_translation(False)
        except (ArgosInstallCancelledError, TranslationCancelledError, TimeoutError):
            raise
        except Exception as retry_error:
            if retry_error is first_error:
                raise
            raise RuntimeError(str(retry_error) or str(first_error)) from retry_error


def _try_argos_translate(
    text,
    source_code,
    target_code,
    status_callback=None,
    allow_install=True,
    progress_callback=None,
    cancel_callback=None,
    partial_callback=None,
    _cache=None,
):
    if _argos_context_worker_path(_cache):
        return _try_argos_translate_worker(
            text,
            source_code,
            target_code,
            status_callback=status_callback,
            allow_install=allow_install,
            progress_callback=progress_callback,
            cancel_callback=cancel_callback,
            partial_callback=partial_callback,
            **({'_cache': _cache} if _cache is not None else {}),
        )
    return _try_argos_translate_local(
        text,
        source_code,
        target_code,
        status_callback=status_callback,
        allow_install=allow_install,
        progress_callback=progress_callback,
        cancel_callback=cancel_callback,
        partial_callback=partial_callback,
    )

def test_translation():
    if not _ensure_argos_available():
        print("Argos недоступен в этой сборке.")
        return
    installed_languages = arg_tr.get_installed_languages()
    ru_language = None
    en_language = None
    for language in installed_languages:
        if language.code == "ru":
            ru_language = language
        elif language.code == "en":
            en_language = language
    if ru_language is None or en_language is None:
        print("Модели перевода для ru<->en не установлены.")
        print("Пожалуйста, установите языковые модели через Argos Translate.")
        return
    # Пробуем RU->EN
    translation_ru_en = ru_language.get_translation(en_language)
    # Пробуем EN->RU
    translation_en_ru = en_language.get_translation(ru_language)
    text_ru = "Привет, мир!"
    text_en = "Hello, world!"
    if translation_ru_en is not None:
        print("RU->EN:", translation_ru_en.translate(text_ru))
    else:
        print("Нет модели для RU->EN")
    if translation_en_ru is not None:
        print("EN->RU:", translation_en_ru.translate(text_en))
    else:
        print("Нет модели для EN->RU")

class TranslationCancelledError(RuntimeError):
    """Cancellation is not a provider failure and must never trigger fallback."""


class ProviderRateLimitError(RuntimeError):
    pass


def _provider_status_code(error):
    return getattr(error, 'status_code', None) or getattr(getattr(error, 'response', None), 'status_code', None)


def _is_provider_rate_limit(error, engine=None):
    status = _provider_status_code(error)
    return (isinstance(error, ProviderRateLimitError) or status == 429
            or (engine == 'deepl' and status in {456, 529}))


def _blocks_remaining_requests(error, engine=None):
    # A missing runtime, rejected key or exhausted quota cannot be repaired
    # by sending the next document paragraph through the same connection.
    return (isinstance(error, OfflineProviderUnavailable) or _is_provider_rate_limit(error, engine)
            or _provider_status_code(error) in {401, 403})


def _check_translation_cancelled(callback):
    if callback is not None and callback():
        raise TranslationCancelledError('Translation canceled')


def _libretranslate_setup_message(lang):
    from engine_center import text as center_text
    from settings_sections import PAGE_APPLICATION, page_caption

    messages = {
        'en': 'Open {path} in Settings and save your server address or API key.',
        'ru': 'Откройте в настройках «{path}» и сохраните адрес своего сервера или API-ключ.',
        'es': 'Abre {path} en Ajustes y guarda la dirección de tu servidor o la clave API.',
        'de': 'Öffne in den Einstellungen „{path}“ und speichere deine Serveradresse oder deinen API-Schlüssel.',
        'fr': 'Dans les paramètres, ouvrez « {path} » et enregistrez l’adresse de votre serveur ou votre clé API.',
        'zh': '请在设置中打开“{path}”，保存自己的服务器地址或 API 密钥。',
        'pt': 'Nas configurações, abra {path} e salve o endereço do seu servidor ou a chave de API.',
        'it': 'Nelle impostazioni, apri {path} e salva l’indirizzo del tuo server o la chiave API.',
        'ar': 'افتح «{path}» في الإعدادات واحفظ عنوان خادمك أو مفتاح API.',
        'tr': 'Ayarlarda {path} bölümünü açıp kendi sunucunuzun adresini veya API anahtarınızı kaydedin.',
        'hi': 'सेटिंग में {path} खोलें और अपने सर्वर का पता या API कुंजी सहेजें।',
        'id': 'Buka {path} di pengaturan dan simpan alamat server Anda atau kunci API.',
    }
    arrow = ' ← ' if lang == 'ar' else ' → '
    path = arrow.join((page_caption(lang, PAGE_APPLICATION), center_text(lang, 'title'), 'API', 'LibreTranslate'))
    return messages.get(lang, messages['en']).format(path=path)


def _libretranslate_server(config=None):
    from api_providers import BY_KEY, profile, credential
    key = os.environ.get('CLICKNTRANSLATE_LIBRETRANSLATE_API_KEY', '').strip()
    url = os.environ.get('CLICKNTRANSLATE_LIBRETRANSLATE_URL', '').strip().rstrip('/')
    config = get_cached_translator_config() if config is None else config
    profiles = config.get('api_providers')
    if not url and isinstance(profiles, dict) and profiles.get('libretranslate'):
        url = profile('libretranslate', config)['url']
        key = key or credential('libretranslate', config)
    # Disroot retired its service. Never pick a new recipient for the user's text.
    # A user-selected server can allow keyless access. The managed one cannot.
    managed = BY_KEY['libretranslate'].url
    if not key and url in ('', managed):
        raise RuntimeError(_libretranslate_setup_message(config.get('interface_language', 'en')))
    return url or managed, key


def _translation_history_enabled(config):
    # Match the profile loader, including the legacy integer checkbox value.
    value = config.get('history', True)
    return isinstance(value, int) and value == 1


class _TranslationCache:
    def __init__(self, source, target, *, config=None):
        self.source, self.target = source, target
        self.config = deepcopy(config if config is not None else get_cached_translator_config())
        self._api_keys = {}
        self._bound_identities = {}
        self._argos_runtime = None
        self._argos_legacy_worker_path = None
        self._libre_connection = None
        # A quota rejection affects the remaining chunks of this operation.
        # A new translation always gets a fresh chance at the primary host.
        self.rejected_endpoints = {}
        self._private = not _translation_history_enabled(self.config)
        try:
            from cache_manager import translation_cache_session
            from main import get_data_file
            self.data_dir = os.path.dirname(get_data_file('config.json'))
            self._session = translation_cache_session(self.data_dir)
        except Exception:
            self.data_dir = None

    @staticmethod
    def _engine_key(engine, segment=False, *, config=None, api_key=None, libre_connection=None):
        if engine == 'argos':
            engine = _argos_cache_identity(_managed_argos_runtime())
        if engine in API_TRANSLATORS:
            from api_providers import cache_identity
            engine = cache_identity(engine, get_cached_translator_config() if config is None else config,
                                    api_key=api_key)
        if engine == 'hymt':
            # Ignore translations produced with the old, duplicated template.
            from component_runtime import managed_runtime
            managed = managed_runtime('hymt')
            if managed:
                from component_hymt import cache_identity
                engine = cache_identity(managed['receipt'])
            else:
                engine = 'hymt:prompt-v2'
        if engine == 'libretranslate':
            # A custom LibreTranslate server may use different models.
            url, key = libre_connection or _libretranslate_server(config)
            engine += ':' + hashlib.sha256((url + '\0' + key).encode('utf-8')).hexdigest()[:16]
        return ('segment-v2:' if segment else '') + engine

    def connection_key(self, engine):
        if engine not in self._api_keys:
            from api_providers import credential
            self._api_keys[engine] = credential(engine, self.config)
        return self._api_keys[engine]

    def _bound_engine_key(self, engine, segment=False):
        if engine == 'argos':
            if engine not in self._bound_identities:
                self._argos_runtime = _managed_argos_runtime()
                if self._argos_runtime is None:
                    self._argos_legacy_worker_path = _legacy_argos_worker_path()
                self._bound_identities[engine] = _argos_cache_identity(self._argos_runtime)
            return ('segment-v2:' if segment else '') + self._bound_identities[engine]
        if engine == 'libretranslate':
            return self._engine_key(engine, segment, libre_connection=self.libre_connection())
        if engine == 'hymt':
            if engine not in self._bound_identities:
                self._bound_identities[engine] = self._engine_key(engine)
            return ('segment-v2:' if segment else '') + self._bound_identities[engine]
        if engine not in API_TRANSLATORS:
            return self._engine_key(engine, segment)
        if engine not in self._bound_identities:
            self._bound_identities[engine] = self._engine_key(engine, config=self.config,
                                                            api_key=self.connection_key(engine))
        return ('segment-v2:' if segment else '') + self._bound_identities[engine]

    def libre_connection(self):
        if self._libre_connection is None:
            self._libre_connection = _libretranslate_server(self.config)
        return self._libre_connection

    def get(self, text, engine, segment=False):
        if self.data_dir:
            try:
                from cache_manager import get_cached_translation
                result = get_cached_translation(self.data_dir, text, self.source, self.target,
                    engine=self._bound_engine_key(engine, segment), strict_engine=True, private=self._private)
                return result if valid_provider_text(result) and result.strip() else None
            except Exception:
                pass
        return None

    def save(self, text, result, engine, segment=False, *, resume_only=False):
        if self.data_dir and result:
            try:
                from cache_manager import save_cached_translation
                # A profile change while the provider was busy can only
                # restrict retention, never opt a private request back in.
                private = self._private or not _translation_history_enabled(get_cached_translator_config())
                save_cached_translation(self.data_dir, text, self.source, self.target, result,
                    engine=self._bound_engine_key(engine, segment), session=self._session,
                    private=private, resume_only=resume_only)
            except Exception:
                pass


def translate_text(
    text,
    source_code,
    target_code,
    status_callback=None,
    engine=None,
    progress_callback=None,
    cancel_callback=None,
    partial_callback=None,
    _context=None,
    *,
    request_config=None,
    live_region=False,
):
    """Translate with the selected engine; failures never change providers."""
    config = _context.config if _context is not None else request_config
    if config is None:
        config = get_cached_translator_config()
    from provider_catalog import provider_id
    engine = provider_id(engine or config.get("translator_engine", "Google"))
    _check_translation_cancelled(cancel_callback)
    if not text.strip():
        return text
    print(f"Using translator: {engine.upper()}")

    # Check translation cache first
    cache = _context or _TranslationCache(source_code, target_code, config=config)
    if live_region and engine == 'argos' and _context is None:
        cache.live_region = True
    cached = cache.get(text, engine)
    if cached:
        print(f"Using cached translation ({len(text)} chars)")
        # Older cache entries can contain a provider's trimmed reply.
        return restore_boundary_whitespace(text, cached)

    online_engines = ['google', 'lingva', 'mymemory', 'libretranslate']

    def _call_online(name, txt, src, tgt):
        if name == 'google':
            return google_translate(txt, src, tgt, cancel_callback=cancel_callback, _cache=cache, partial_callback=partial_callback)
        elif name == 'mymemory':
            return mymemory_translate(txt, src, tgt, cancel_callback=cancel_callback, _cache=cache, partial_callback=partial_callback)
        elif name == 'lingva':
            return lingva_translate(txt, src, tgt, cancel_callback=cancel_callback, _cache=cache, partial_callback=partial_callback)
        elif name == 'libretranslate':
            return libretranslate(txt, src, tgt, cancel_callback=cancel_callback, _cache=cache, partial_callback=partial_callback)
        raise ValueError(f"Unknown engine: {name}")

    def _cache_and_return(result, actual_engine=None):
        """Save translation to cache and return."""
        result = _validated_translation(result, actual_engine or engine)
        result = restore_boundary_whitespace(text, result)
        if cancel_callback is None or not cancel_callback():
            cache.save(text, result, actual_engine or engine)
        return result

    if engine == HYMT_ENGINE_KEY:
        return _cache_and_return(hymt_translate(text, source_code, target_code, status_callback=status_callback,
            cancel_callback=cancel_callback, _cache=cache, partial_callback=partial_callback))

    if engine in API_TRANSLATORS:
        from api_providers import translate, ProviderError, LocalizedProviderError
        try:
            result = translate(engine, text, source_code, target_code, cache.config, cancel_callback,
                               api_key=cache.connection_key(engine))
        except ProviderError as error:
            raise LocalizedProviderError(error, config.get('interface_language', 'en')) from None
        return _cache_and_return(result)

    if engine in online_engines:
        _check_translation_cancelled(cancel_callback)
        result = _call_online(engine, text, source_code, target_code)
        if not result:
            raise RuntimeError(f"{engine} returned an empty translation")
        return _cache_and_return(result, engine)

    if engine == "argos":
        if not getattr(cache, '_argos_runtime', None) and not argos_runtime_available():
            raise OfflineProviderUnavailable('argos', source_code, target_code,
                                             argos_unavailable_reason(), component='runtime')
        # Packages are large, so only download them when the caller provides the
        # dedicated byte-progress flow. A status-only callback (used by document
        # translation) must never trigger an unconfirmed background download.
        argos_result = _try_argos_translate(
            text,
            source_code,
            target_code,
            status_callback=status_callback,
            allow_install=bool(progress_callback),
            progress_callback=progress_callback,
            cancel_callback=cancel_callback,
            partial_callback=partial_callback,
            _cache=cache,
        )
        if argos_result:
            return _cache_and_return(argos_result)
        raise OfflineProviderUnavailable('argos', source_code, target_code,
            f"Argos offline translation package is not installed for {source_code}->{target_code}. "
            "Install the required direction in Settings > Language packages > Argos."
        )

    raise ValueError(f"Unknown translation engine: {engine}")

# Кэшированная сессия для HTTP запросов
_http_session = None

def _get_http_session():
    """Возвращает переиспользуемую HTTP сессию."""
    global _http_session
    if _http_session is None:
        _http_session = requests.Session()
        # Оптимизация: keep-alive и пул соединений
        _http_session.headers.update({'Connection': 'keep-alive'})
    return _http_session

def _translation_http(provider, send, *args, **kwargs):
    """Keep the request URL (which can contain the entire source text) out of errors."""
    try:
        return send(*args, **kwargs)
    except requests.RequestException as exc:
        status = _provider_status_code(exc)
        if type(status) is int:
            error = RuntimeError(f'{provider}: HTTP {status}')
            error.status_code = status
        else:
            error = RuntimeError(f'{provider}: connection failed or timed out.')
        raise error from None


def _translation_json(response):
    """Prefer JSON's Unicode detection to Requests' lossy text decoding."""
    raw = getattr(response, 'content', None)
    try:
        if not isinstance(raw, (bytes, bytearray)):
            return response.json()
        try:
            return json.loads(raw)
        except UnicodeDecodeError:
            # Some self-hosted services explicitly supply a legacy charset.
            # Never guess from text/plain or silently insert replacement glyphs.
            header = response.headers.get('Content-Type', '')
            if not re.search(r'(?:^|;)\s*charset\s*=', header, re.I):
                raise
            encoding = requests.utils.get_encoding_from_headers(response.headers)
            return json.loads(raw.decode(encoding or 'utf-8', errors='strict'))
    except (ValueError, TypeError, LookupError, RecursionError):
        raise ValueError('The provider returned invalid JSON.') from None


def _google_json(response):
    _translation_http('Google', response.raise_for_status)
    # Requests considers redirects and partial content successful. Neither
    # represents a complete translation from the selected endpoint.
    if response.status_code != 200:
        error = RuntimeError(f'Google: HTTP {response.status_code}')
        error.status_code = response.status_code
        raise error
    return _translation_json(response)


def _google_translate_chunk(text, source_code, target_code, *, cancel_callback=None, rejected=None):
    """Translate one chunk using Google's unofficial public endpoints."""
    url = 'https://translate.googleapis.com/translate_a/single'
    source_api = translator_api_code(source_code, "google")
    target_api = translator_api_code(target_code, "google")
    params = {
        'client': 'gtx',
        'sl': source_api,
        'tl': target_api,
        'dt': 't',
        'q': text,
    }
    session = _get_http_session()
    from service_routes import current
    dictionary_only = current().google == 'dictionary'
    r = (None if dictionary_only or (rejected and url in rejected) else
         _translation_http('Google', session.get, url, params=params, timeout=10, allow_redirects=False))

    # Google occasionally rate-limits the public ``gtx`` endpoint by IP even
    # for a single short request.  Keep the selected provider as Google and
    # retry through the endpoint used by Google's dictionary extension.  This
    # retry is deliberately limited to 429. A signed incident policy can also
    # select the dictionary endpoint directly, within the same provider.
    if r is None or r.status_code == 429:
        _check_translation_cancelled(cancel_callback)
        if not dictionary_only and rejected is not None:
            rejected[url] = 429
        fallback_url = 'https://clients5.google.com/translate_a/t'
        fallback_params = {
            'client': 'dict-chrome-ex',
            'sl': source_api,
            'tl': target_api,
            'q': text,
        }
        fallback = _translation_http('Google', session.get, fallback_url, params=fallback_params,
                                     timeout=10, allow_redirects=False)
        fallback_data = _google_json(fallback)
        # With sl=auto this endpoint returns [[translation, detected_language]]
        # rather than [translation]. Keep detection on Google's side and never
        # accidentally display the detected-language metadata as translated text.
        if (
            source_api == 'auto'
            and isinstance(fallback_data, list)
            and len(fallback_data) == 1
            and isinstance(fallback_data[0], list)
            and len(fallback_data[0]) == 2
            and all(isinstance(value, str) for value in fallback_data[0])
        ):
            return _validated_translation(fallback_data[0][0], 'Google')
        if (
            isinstance(fallback_data, list)
            and len(fallback_data) == 1
            and isinstance(fallback_data[0], str)
            and fallback_data[0]
        ):
            return _validated_translation(fallback_data[0], 'Google')
        raise ValueError("Google fallback returned an unexpected response")

    data = _google_json(r)
    if not isinstance(data, list) or not data or not isinstance(data[0], list):
        raise ValueError("Google returned an unexpected response")
    segments = [seg[0] for seg in data[0] if isinstance(seg, list) and seg and isinstance(seg[0], str)]
    if len(segments) != len(data[0]):
        raise ValueError('Google returned an incomplete translation')
    return _validated_translation(''.join(segments), 'Google')


def google_translate(text, source_code, target_code, *, cancel_callback=None, _cache=None, partial_callback=None):
    """Google Translate через публичный endpoint с разбивкой длинного текста."""
    rejected = getattr(_cache, 'rejected_endpoints', {})
    return _translate_chunks(text, PROVIDER_BYTE_LIMITS['google'], lambda chunk: _google_translate_chunk(
        chunk, source_code, target_code, cancel_callback=cancel_callback, rejected=rejected),
        cache=_cache, engine='google', cancel_callback=cancel_callback, partial_callback=partial_callback)


def _validated_translation(value, provider):
    if not valid_provider_text(value) or not value.strip():
        raise ValueError(f"{provider} returned an empty or invalid translation")
    return value


def _translate_chunks(text, byte_limit, translate_chunk, *, cache=None, engine='', cancel_callback=None,
                      max_chars=None, partial_callback=None):
    """Translate the common request plan; retain completed parts after failure."""
    translated = []
    chunks = split_text(text, max_bytes=byte_limit, max_chars=max_chars,
                        check_cancel=(lambda: _check_translation_cancelled(cancel_callback)) if cancel_callback else None)
    for index, chunk in enumerate(chunks):
        _check_translation_cancelled(cancel_callback)
        content = chunk.strip()
        if not content:
            translated.append(chunk)
            continue
        result = cache.get(content, engine, segment=True) if cache is not None else None
        if not result:
            result = _validated_translation(translate_chunk(content), 'Provider')
            if cache is not None and len(chunks) > 1:
                _check_translation_cancelled(cancel_callback)
                cache.save(content, result, engine, segment=True)
        translated.append(restore_boundary_whitespace(chunk, result))
        if partial_callback and len(chunks) > 1:
            _check_translation_cancelled(cancel_callback)
            partial_callback(''.join(translated), index + 1, len(chunks))
    return ''.join(translated)

def mymemory_translate(text, source_code, target_code, *, cancel_callback=None, _cache=None, partial_callback=None):
    """Respect MyMemory's 500-byte UTF-8 limit without losing chunk separators."""
    # https://mymemory.translated.net/doc/spec.php specifies bytes, not characters.
    return _translate_chunks(text, PROVIDER_BYTE_LIMITS['mymemory'], lambda chunk: _mymemory_translate_chunk(chunk, source_code, target_code),
        cache=_cache, engine='mymemory', cancel_callback=cancel_callback, partial_callback=partial_callback)


def _mymemory_translate_chunk(text, source_code, target_code):
    url = 'https://api.mymemory.translated.net/get'
    source_api = translator_api_code(source_code, "mymemory")
    target_api = translator_api_code(target_code, "mymemory")
    params = {
        'q': text,
        'langpair': f'{source_api}|{target_api}',
    }
    session = _get_http_session()
    r = _translation_http('MyMemory', session.get, url, params=params, timeout=10)
    _translation_http('MyMemory', r.raise_for_status)
    data = _translation_json(r)
    if not isinstance(data, dict):
        raise RuntimeError('MyMemory returned an invalid response')
    raw_status = data.get('responseStatus')
    status = raw_status if type(raw_status) is int else None
    if type(raw_status) is float and raw_status.is_integer():
        status = int(raw_status)
    if isinstance(raw_status, str) and re.fullmatch(r'[0-9]{3}', raw_status.strip()):
        status = int(raw_status)
    if status == 200:
        result = data.get('responseData')
        return _validated_translation(result.get('translatedText') if isinstance(result, dict) else None, 'MyMemory')
    detail = _provider_error_category(data.get('responseDetails')) or 'Translation failed'
    error = RuntimeError(f"MyMemory error: {detail}" + (f' ({status})' if status else ''))
    error.status_code = status
    raise error


def _provider_error_category(detail):
    """Server errors may echo a full source URL, submitted text or an API key."""
    if not isinstance(detail, str):
        return None
    normalized = detail[:512].casefold()
    if 'api key' in normalized or 'api_key' in normalized:
        return 'API key rejected'
    if 'too many requests' in normalized:
        return 'Too many requests'
    if 'daily quota' in normalized:
        return 'Daily quota exceeded'
    if 'an error occurred while retrieving the translation' in normalized:
        return 'An error occurred while retrieving the translation'
    return None


def _server_error_detail(response):
    """Describe common server failures without passing through untrusted data."""
    try:
        payload = _translation_json(response)
        if isinstance(payload, dict):
            detail = _provider_error_category(payload.get('error') or payload.get('message'))
            if detail:
                return detail
    except ValueError:
        pass
    return f"HTTP {response.status_code}"


def _server_error_message(response):
    status = f'HTTP {response.status_code}'
    detail = _server_error_detail(response)
    return status if detail == status else f'{status} ({detail})'


def lingva_translate(text, source_code, target_code, *, cancel_callback=None, _cache=None, partial_callback=None):
    rejected = getattr(_cache, 'rejected_endpoints', {})
    return _translate_chunks(text, PROVIDER_BYTE_LIMITS['lingva'], lambda chunk: _lingva_translate_chunk(
        chunk, source_code, target_code, cancel_callback=cancel_callback, rejected=rejected),
        cache=_cache, engine='lingva', cancel_callback=cancel_callback, partial_callback=partial_callback)


def _lingva_public_instances():
    from service_routes import current
    # Only existing keyless instances are eligible for a preference update.
    addresses = {'vercel': 'https://lingva.vercel.app',
                 'plausibility': 'https://translate.plausibility.cloud'}
    return tuple(addresses[k] for k in current().lingva)


def _lingva_translate_chunk(text, source_code, target_code, *, cancel_callback=None, rejected=None):
    """Translate through the public Lingva APIs."""
    instances = _lingva_public_instances()
    if not instances:
        from engine_center import text as center_text
        lang = get_cached_translator_config().get('interface_language', 'en')
        raise RuntimeError('Lingva — ' + center_text(lang, 'failed'))
    session = _get_http_session()
    last_error = None
    source_api = translator_api_code(source_code, "lingva")
    target_api = translator_api_code(target_code, "lingva")
    if rejected is None:
        rejected = {}
    for base_url in instances:
        _check_translation_cancelled(cancel_callback)
        if base_url in rejected:
            continue
        try:
            if '/' in text or text in {'.', '..'}:
                # Clients and servers may normalize dot segments or decode
                # %2F before routing. Send these as JSON variables instead.
                query = ('query ($source: String, $target: String, $text: String!) '
                         '{ translation(source: $source, target: $target, query: $text) '
                         '{ target { text } } }')
                r = _translation_http('Lingva', session.post, base_url + '/api/graphql', json={
                    'query': query,
                    'variables': {'source': source_api, 'target': target_api, 'text': text},
                }, timeout=8, allow_redirects=False)
                if r.status_code == 200:
                    data = _translation_json(r)
                    if data.get('errors'):
                        last_error = 'GraphQL service rejected the translation.'
                        continue
                    return _validated_translation(data['data']['translation']['target']['text'], 'Lingva')
            else:
                encoded_text = requests.utils.quote(text, safe='')
                url = f'{base_url}/api/v1/{source_api}/{target_api}/{encoded_text}'
                r = _translation_http('Lingva', session.get, url, timeout=8, allow_redirects=False)
            if r.status_code == 200:
                data = _translation_json(r)
                return _validated_translation(data.get('translation'), 'Lingva')
            last_error = _server_error_message(r)
            if r.status_code in {401, 403, 429}:
                rejected[base_url] = r.status_code
        except TranslationCancelledError:
            raise
        except Exception as e:
            last_error = str(e)
            continue
    status = None
    if all(host in rejected for host in instances):
        status = 429 if any(rejected[host] == 429 for host in instances) else rejected[instances[-1]]
        if not last_error or not last_error.startswith(f'HTTP {status}'):
            last_error = f'HTTP {status}'
    error = RuntimeError(f"Lingva translate failed: {last_error}")
    if status is not None:
        error.status_code = status
    raise error

def libretranslate(text, source_code, target_code, *, cancel_callback=None, _cache=None, partial_callback=None):
    _check_translation_cancelled(cancel_callback)
    if not text.strip():
        return text
    connection = _cache.libre_connection() if _cache is not None else _libretranslate_server()
    return _translate_chunks(text, PROVIDER_BYTE_LIMITS['libretranslate'], lambda chunk: _libretranslate_chunk(chunk, source_code, target_code, connection=connection),
        cache=_cache, engine='libretranslate', cancel_callback=cancel_callback, partial_callback=partial_callback)


class _BatchNotSupportedError(RuntimeError):
    pass


def _libretranslate_chunk(text, source_code, target_code, *, connection=None):
    return _libretranslate_request(text, source_code, target_code, connection=connection)


def _libretranslate_batch(texts, source_code, target_code, *, connection=None):
    return _libretranslate_request(list(texts), source_code, target_code, connection=connection)


def _libretranslate_request(text, source_code, target_code, *, connection=None):
    """LibreTranslate - открытый переводчик (публичные серверы)."""
    # The managed service requires a key; retrying it anonymously only masks
    # the public server's actual error. A configured key goes to one selected
    # server, never to a different public instance during a fallback.
    server, api_key = connection or _libretranslate_server()
    session = _get_http_session()
    payload = {
        'q': text,
        'source': translator_api_code(source_code, 'libretranslate'),
        'target': translator_api_code(target_code, 'libretranslate'),
        'format': 'text',
    }
    if api_key:
        payload['api_key'] = api_key
    response = _translation_http('LibreTranslate', session.post, server + '/translate',
                                 json=payload, timeout=10, allow_redirects=False)
    if response.status_code != 200:
        message = f'LibreTranslate: {_server_error_message(response)}'
        if isinstance(text, list) and response.status_code in (400, 413, 422):
            raise _BatchNotSupportedError(message)
        error = ProviderRateLimitError(message) if response.status_code == 429 else RuntimeError(message)
        error.status_code = response.status_code
        raise error
    data = _translation_json(response)
    result = data.get('translatedText') if isinstance(data, dict) else None
    if isinstance(text, list):
        if not isinstance(result, list) or len(result) != len(text):
            raise ValueError('LibreTranslate returned an invalid batch response')
        return [_validated_translation(item, 'LibreTranslate') for item in result]
    return _validated_translation(result, 'LibreTranslate')

def _argos_document_worker_supported():
    runtime = _managed_argos_runtime()
    if runtime:
        try:
            with open(os.path.join(str(runtime['folder']), 'runtime', 'COMPONENT.json'), encoding='utf-8') as source:
                metadata = json.load(source)
            protocol = metadata.get('argos_document_protocol') if isinstance(metadata, dict) else None
            return type(protocol) is int and protocol == 1
        except (OSError, ValueError):
            return False
    return bool(_argos_worker_path())


def _iter_argos_document(texts, source, target, cache, status_callback, cancel_callback):
    """One model lifetime per document; bounded delivery, no resident idle model."""
    import queue
    cached = []
    pending = []
    for i, text in enumerate(texts):
        _check_translation_cancelled(cancel_callback)
        cached.append(cache.get(text, 'argos') if text.strip() else text)
        if cached[-1] is None:
            pending.append(dict(index=i, text=text))
    if not pending:
        for i in range(len(texts)):
            _check_translation_cancelled(cancel_callback)
            yield i, cached[i], ''
        return
    delivery = queue.Queue(maxsize=2)
    stopped = threading.Event()

    def cancelled():
        return stopped.is_set() or bool(cancel_callback and cancel_callback())

    def put(value):
        while True:
            _check_translation_cancelled(cancelled)
            try:
                delivery.put(value, timeout=.05)
                return
            except queue.Full:
                pass

    def work():
        try:
            payload = _run_argos_worker_request({'action':'translate_chunks', 'pieces':pending,
                'source_code':source, 'target_code':target, 'allow_install':False},
                status_callback=status_callback, cancel_callback=cancelled, chunk_callback=put,
                _cache=cache)
            error = payload.get('error', '')
            if not error and payload.get('completed') != len(pending):
                error = 'Incomplete Argos document response'
            put(RuntimeError(error or 'Unexpected end of Argos document'))
        except Exception as error:
            if not cancelled():
                put(error)

    _check_translation_cancelled(cancel_callback)
    producer = threading.Thread(target=work, name='Argos-document', daemon=True)
    producer.start()
    error = None
    try:
        for i, original in enumerate(texts):
            _check_translation_cancelled(cancelled)
            if cached[i] is not None:
                yield i, cached[i], ''
                continue
            if error is None:
                while True:
                    _check_translation_cancelled(cancelled)
                    try:
                        result = delivery.get(timeout=.05)
                        break
                    except queue.Empty:
                        # The producer may have filled the queue and exited
                        # after get() timed out, before this thread resumed.
                        if not producer.is_alive() and delivery.empty():
                            result = RuntimeError('Argos document worker exited')
                            break
                _check_translation_cancelled(cancelled)
                if isinstance(result, Exception):
                    error = str(result).strip() or 'Argos translation failed'
                elif (not isinstance(result, dict) or type(result.get('index')) is not int
                      or result['index'] != i or not valid_provider_text(result.get('text')) or not result['text'].strip()):
                    error = 'Invalid Argos document chunk mapping'
            if error is not None:
                yield i, '', error
            else:
                translated = restore_boundary_whitespace(original, result['text'])
                cache.save(original, translated, 'argos')
                yield i, translated, ''
    finally:
        stopped.set()
        producer.join(timeout=3)


def iter_translate_texts(texts, source_code, target_code, *, engine=None,
                         status_callback=None, cancel_callback=None):
    """Yield (index, translation, error) in source order, retaining partial work.

    Documents pass the shared provider plan here. LibreTranslate can send up
    to four planned pieces in one request. Every request and cache lookup stays
    with the selected engine, including after a provider failure.
    """
    _check_translation_cancelled(cancel_callback)
    config = get_cached_translator_config()
    from provider_catalog import provider_id
    engine = provider_id(engine or config.get('translator_engine', 'Google'))
    texts = list(texts)
    cache = _TranslationCache(source_code, target_code, config=config)
    if engine == 'argos' and _argos_document_worker_supported():
        yield from _iter_argos_document(texts, source_code, target_code, cache, status_callback, cancel_callback)
        return
    batch_size = 4 if engine == 'libretranslate' else 1
    offset = 0
    blocked_error = ''
    while offset < len(texts):
        _check_translation_cancelled(cancel_callback)
        if blocked_error:
            cached = cache.get(texts[offset], engine) if texts[offset].strip() else texts[offset]
            yield offset, cached or '', '' if cached is not None else blocked_error
            offset += 1
            continue
        group = texts[offset:offset + batch_size]
        if len(group) == 1 or any(len(text.encode('utf-8')) > PROVIDER_BYTE_LIMITS['libretranslate'] for text in group):
            text = group[0]
            try:
                result = translate_text(text, source_code, target_code, engine=engine,
                    status_callback=status_callback, cancel_callback=cancel_callback, _context=cache)
                error = ''
            except TranslationCancelledError:
                raise
            except Exception as exc:
                _check_translation_cancelled(cancel_callback)
                result, error = '', str(exc).strip() or 'Translation failed'
                if _blocks_remaining_requests(exc, engine):
                    blocked_error = error
            yield offset, result, error
            offset += 1
            continue

        results = {}
        pending = []
        for index, text in enumerate(group):
            cached = cache.get(text, engine) if text.strip() else text
            if cached is not None:
                results[index] = (cached, '')
            else:
                pending.append(index)
        try:
            _check_translation_cancelled(cancel_callback)
            if len(pending) > 1:
                values = _libretranslate_batch([group[i].strip() for i in pending], source_code, target_code,
                                              connection=cache.libre_connection())
            elif pending:
                values = [_libretranslate_chunk(group[pending[0]].strip(), source_code, target_code,
                                               connection=cache.libre_connection())]
            else:
                values = []
            for index, value in zip(pending, values):
                translated = restore_boundary_whitespace(group[index], value)
                # Deliver the completed batch for document resume, but a
                # response arriving after cancellation must stay off disk.
                if cancel_callback is not None and cancel_callback():
                    cache.save(group[index], translated, engine, resume_only=True)
                else:
                    cache.save(group[index], translated, engine)
                results[index] = (translated, '')
        except _BatchNotSupportedError:
            # Instance owners can disable arrays or set a smaller batch limit.
            # Remember it for this operation; never switch servers or leak keys.
            batch_size = 1
            continue
        except TranslationCancelledError:
            raise
        except Exception as exc:
            error = str(exc).strip() or 'Translation failed'
            if _blocks_remaining_requests(exc, engine):
                blocked_error = error
            for index in pending:
                _check_translation_cancelled(cancel_callback)
                results[index] = ('', error)
        for index in range(len(group)):
            result, error = results[index]
            yield offset + index, result, error
        offset += len(group)


if __name__ == '__main__':
    if _ensure_argos_available():
        install_models()
        _invalidate_argos_cache()  # Сбрасываем кэш после установки
        print("Попытка тестового перевода:")
        test_translation()
    else:
        print("Argos недоступен; используется онлайн-переводчик Google.")
