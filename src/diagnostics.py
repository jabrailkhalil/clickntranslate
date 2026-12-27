"""Privacy-safe diagnostics for user initiated bug reports.

The report intentionally excludes clipboard contents, translation/copy history,
document text, API keys and the full configuration file.  A user can inspect
the generated ZIP before attaching it to GitHub or Telegram.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import re
import shutil
import struct
import sys
import tempfile
import time
import zipfile
from pathlib import Path


MAX_LOG_BYTES = 2 * 1024 * 1024
SAFE_CONFIG_KEYS = (
    "interface_language",
    "theme",
    "ui_scale_percent",
    "button_tooltips_enabled",
    "replace_selection_select_all",
    "selection_quick_translate_enabled",
    "selection_quick_translate_mode",
    "ocr_engine",
    "translator_engine",
    "autostart",
    "autostart_backend",
    "start_minimized",
    "update_check_on_launch",
    "allow_online_provider_fallback",
    "copy_history",
    "history",
    "copy_translated_text",
    "restore_clipboard_after_selection",
    "notifications",
    "keep_visible_on_ocr",
    "freeze_screen_on_ocr",
    "dim_screen_during_ocr",
    "ocr_dim_strength",
    "game_capture_interval_ms",
    "game_text_similarity",
    "game_pause_when_inactive",
    "game_show_original_text",
    "game_overlay_opacity",
    "game_translate_source_language",
    "game_translate_target_language",
    "ocr_translate_source_language",
    "ocr_translate_target_language",
    "fullscreen_translate_from",
    "fullscreen_translate_to",
    "selection_translate_source_language",
    "selection_translate_target_language",
    "replace_selection_source_language",
    "replace_selection_target_language",
    "result_window_hidden_modes",
    "close_result_window_on_outside_click",
    "ocr_join_paragraphs",
    "translation_result_font_size",
    "copy_hotkey",
    "translate_hotkey",
    "fullscreen_translate_hotkey",
    "translate_selection_hotkey",
    "translate_replace_selection_hotkey",
    "game_translate_hotkey",
    "radial_menu_hotkey",
    "repeat_area_hotkey",
    "toggle_window_hotkey",
)


def _portable_root() -> Path:
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).resolve()
        # Installed/portable builds run from <root>/app/ClicknTranslateApp.exe.
        if executable.parent.name.lower() == "app":
            return executable.parent.parent
        return executable.parent
    from project_paths import repository_root
    return repository_root()


def _redactor() -> tuple[tuple[str, str], ...]:
    replacements: list[tuple[str, str]] = []
    values = {
        os.path.expanduser("~"),
        os.environ.get("USERPROFILE", ""),
        os.environ.get("APPDATA", ""),
        os.environ.get("LOCALAPPDATA", ""),
        tempfile.gettempdir(),
    }
    for value in sorted((item for item in values if item), key=len, reverse=True):
        replacements.append((os.path.normpath(value), "<user-path>"))
        replacements.append((os.path.normpath(value).replace("\\", "/"), "<user-path>"))
    username = os.environ.get("USERNAME") or os.environ.get("USER")
    if username:
        replacements.append((username, "<user>"))
    return tuple(replacements)


def _redact_quoted_credentials(text: str) -> str:
    fields = r'''(?ix)["']?(?:authorization|x-api-key|x-goog-api-key|api[_-]?key|auth[_-]?key|access_token|refresh_token|password)\\*["']?\s*[:=]\s*(?:bearer\s+)?(?P<quote>\\*["'])'''
    parts, cursor = [], 0
    for match in re.finditer(fields, text):
        if match.start() < cursor:
            continue
        delimiter = match.group('quote')
        escaped = len(delimiter) - 1
        slashes, end = 0, len(text)
        for index in range(match.end(), len(text)):
            char = text[index]
            if char == '\\':
                slashes += 1
                continue
            # Nested JSON adds escape slashes to both delimiters. A closing
            # quote has this depth's delimiter plus encoded backslash pairs;
            # an escaped quote inside the value lies between those positions.
            if (char == delimiter[-1] and slashes >= escaped
                    and (slashes - escaped) % (2 * (escaped + 1)) == 0):
                end = index - escaped
                break
            slashes = 0
        if end > match.end():
            parts.extend((text[cursor:match.end()], '<redacted>'))
            cursor = end
        if end == len(text):
            break  # A truncated quoted field must not disclose its tail.
    parts.append(text[cursor:])
    return ''.join(parts)


def _redact_credentials(text: str, depth: int = 0) -> str:
    def redact_literal(match):
        raw = match.group()
        try:
            decoded = json.loads(raw)
        except json.JSONDecodeError:
            return raw
        if not re.search(r'''(?ix)(?:authorization|x-api-key|x-goog-api-key|api[_-]?key|auth[_-]?key|access_token|refresh_token|password)\\*["']?\s*[:=]''', decoded):
            return raw
        # Decode individual JSON strings, never the entire log's escaping.
        # Nonoverlapping literals cannot grow on decoding. The depth limit
        # bounds total work and fails closed while retaining the outer JSON.
        cleaned = '<redacted>' if depth >= 32 else _redact_credentials(decoded, depth + 1)
        return json.dumps(cleaned, ensure_ascii=True) if cleaned != decoded else raw

    # An escaped quote cannot start a new literal after an unterminated one.
    text = re.sub(r'(?<!\\)"(?:[^"\\\x00-\x1f]|\\.)*"', redact_literal, text)
    text = _redact_quoted_credentials(text)
    # Leave quoted values (also after Bearer) to the scanner. Keep the original
    # unquoted token class, including backslashes in ordinary header values.
    return re.sub(r'''(?ix)(["']?(?:authorization|x-api-key|x-goog-api-key|api[_-]?key|auth[_-]?key|access_token|refresh_token|password)["']?\s*[:=]\s*(?!(?:bearer\s+)?\\*["'])(?:bearer\s+)?)[^\s,"';}&]+''', r'\1<redacted>', text)


def _redact(value: object) -> str:
    text = str(value)
    for source, replacement in _redactor():
        text = re.sub(re.escape(source), replacement, text, flags=re.IGNORECASE)
    # Redact obvious bearer/API tokens that may have reached a third-party log.
    text = _redact_credentials(text)
    text = re.sub(r'(?i)([?&](?:key|api_key|access_token)=)[^&\s]+', r'\1<redacted>', text)
    text = re.sub(r'(?i)(https?://)[^/\s@]+@', r'\1<redacted>@', text)
    text = re.sub(r'\bsk-(?:proj-)?[A-Za-z0-9_-]{12,}', '<redacted>', text)
    from provider_secrets import _SESSION
    for secret in tuple(_SESSION.values()):
        if isinstance(secret, str) and len(secret) >= 4:
            text = text.replace(secret, '<redacted>')
    return text


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _file_line(label: str, path: Path) -> str:
    if not path.is_file():
        return f"{label}: missing ({_redact(path)})"
    try:
        stat = path.stat()
        return (
            f"{label}: present, bytes={stat.st_size}, "
            f"sha256={_sha256(path)}, path={_redact(path)}"
        )
    except OSError as error:
        return f"{label}: unreadable, path={_redact(path)}, error={_redact(error)}"


def _worker_line(label: str, root: Path, stem: str) -> str:
    from platform_support import executable_name
    name = executable_name(stem)
    candidates = (root / 'app' / '_internal' / name, root / '_internal' / name, root / name)
    # Windows uses app/_internal, Linux _internal, Cocoa Contents/MacOS itself.
    path = next((candidate for candidate in candidates if candidate.is_file()), candidates[0])
    return _file_line(label, path)


def _safe_config(data_root: Path) -> dict[str, object]:
    path = data_root / "config.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as error:
        return {"config_status": f"unreadable: {_redact(error)}"}
    if not isinstance(payload, dict):
        return {"config_status": "not an object"}
    return {key: payload.get(key) for key in SAFE_CONFIG_KEYS if key in payload}


def _tail(path: Path, limit: int = MAX_LOG_BYTES) -> bytes:
    with path.open("rb") as source:
        source.seek(0, os.SEEK_END)
        size = source.tell()
        source.seek(max(0, size - limit))
        return source.read(limit)


def _default_output_dir() -> Path:
    # OneDrive often redirects Desktop on Windows. A report placed in Temp is
    # easy to lose immediately after the Explorer window closes, so prefer all
    # common user-visible locations before falling back to Documents.
    candidates = [
        Path(value) / "Desktop"
        for value in (
            os.environ.get("OneDrive", ""),
            os.environ.get("OneDriveConsumer", ""),
            os.environ.get("USERPROFILE", ""),
            str(Path.home()),
        )
        if value
    ]
    root = next((candidate for candidate in candidates if candidate.is_dir()), None)
    if root is None:
        root = Path.home() / "Documents"
    return root / "ClicknTranslate Bug Reports"


def _package_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for distribution in (
        "PyQt5",
        "requests",
        "Pillow",
        "pytesseract",
        "easyocr",
        "rapidocr-onnxruntime",
        "argostranslate",
        "psutil",
        "keyring",
        "onnxruntime",
    ):
        try:
            versions[distribution] = importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            # Optional SDKs can live in separate frozen/private workers. Missing
            # GUI metadata does not establish that an engine is uninstalled.
            versions[distribution] = ("metadata unavailable in this process"
                                      if getattr(sys, "frozen", False) else "not installed")
        except Exception as error:
            versions[distribution] = f"unknown: {_redact(error)}"
    return versions


def _platform_details() -> dict[str, str]:
    if sys.platform == "win32":
        # platform.win32_ver() can fall back to spawning cmd.exe when WMI
        # is busy. Keep report generation in-process even on a loaded PC.
        version = ".".join(map(str, sys.getwindowsversion().platform_version))
        machine = os.environ.get("PROCESSOR_ARCHITEW6432") or os.environ.get("PROCESSOR_ARCHITECTURE", "")
        if machine.lower() not in {"amd64", "arm64", "arm", "x86", "ia64"}:
            machine = ""
        return {
            "platform": f"Windows-{version}",
            "windows_version": version,
            "machine": machine,
            "processor": _redact(os.environ.get("PROCESSOR_IDENTIFIER") or machine),
        }
    return {
        "platform": _redact(platform.platform()),
        "windows_version": _redact(platform.win32_ver()),
        "machine": platform.machine(),
        "processor": _redact(platform.processor()),
    }


def _environment_report(root: Path, app_version: str) -> dict[str, object]:
    try:
        disk = shutil.disk_usage(root)
        disk_info = {
            "total_bytes": disk.total,
            "free_bytes": disk.free,
        }
    except OSError as error:
        disk_info = {"error": _redact(error)}
    return {
        "generated_local": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "app_version": app_version,
        **_platform_details(),
        "cpu_count": os.cpu_count(),
        "process_bits": struct.calcsize("P") * 8,
        "python": platform.python_version(),
        "frozen": bool(getattr(sys, "frozen", False)),
        "executable": _redact(sys.executable),
        "root": _redact(root),
        "display_environment": {
            key: _redact(os.environ.get(key, ""))
            for key in ("LANG", "QT_QPA_PLATFORM", "XDG_SESSION_TYPE", "WAYLAND_DISPLAY", "DISPLAY")
            if os.environ.get(key)
        },
        "disk": disk_info,
        "packages": _package_versions(),
        "packages_scope": "Current process metadata; optional engines may run in separate workers.",
    }


def _send_instructions(report_name: str) -> str:
    return f"""Click'n'Translate bug report

SEND / ОТПРАВКА
1. Attach {report_name} to one of these places:
   GitHub: https://github.com/jabrailkhalil/clickntranslate/issues
   Telegram: https://t.me/jabrail_digital
2. In the message describe what you did, what you expected, and what happened.
3. Add a screenshot or video separately if it helps. Check it for private text first.

1. Прикрепите {report_name} в GitHub Issues или Telegram по ссылкам выше.
2. Опишите: что делали, что ожидали и что произошло.
3. Скриншот или видео прикрепляйте отдельно, предварительно проверив личный текст.

The ZIP excludes clipboard contents, translation/copy history, document text,
OCR images, recognized text and API keys.
"""


def application_snapshot(owner):
    """Capture Qt data on its own thread before report I/O moves to a worker."""
    from PyQt5.QtCore import QT_VERSION_STR, PYQT_VERSION_STR
    from PyQt5.QtWidgets import QApplication
    from runtime_metrics import snapshot
    from api_providers import BY_KEY, profile
    from urllib.parse import urlsplit
    screens = []
    app = QApplication.instance()
    for screen in app.screens() if app else ():
        geometry, available = screen.geometry(), screen.availableGeometry()
        rect = lambda r: [r.x(), r.y(), r.width(), r.height()]
        screens.append(dict(geometry=rect(geometry), available=rect(available),
            dpr=screen.devicePixelRatio(), logical_dpi=round(screen.logicalDotsPerInch(), 2)))
    connections = {}
    for key in BY_KEY:
        item = profile(key, owner.config)
        try:
            host = urlsplit(item['url']).hostname
        except ValueError:
            host = None
        connections[key] = dict(has_model=bool(item['model']), vision=item['vision'], direct=item['direct'],
            endpoint='local' if host in {'localhost','127.0.0.1','::1'} else
                'official' if item['url'] == BY_KEY[key].url else 'custom')
    process = {}
    try:
        import psutil
        p = psutil.Process()
        process = dict(rss_bytes=p.memory_info().rss, threads=p.num_threads())
    except Exception:
        pass
    return dict(qt=QT_VERSION_STR, pyqt=PYQT_VERSION_STR, screens=screens,
                timings=snapshot(), process=process, api_connections=connections)


def _exceeds_windows_path_limit(path: Path) -> bool:
    if os.name != "nt":
        return False
    absolute = os.path.abspath(path)
    # MAX_PATH includes the terminating UTF-16 NUL. Extended paths opt out.
    return not absolute.startswith("\\\\?\\") and len(absolute.encode("utf-16-le", "surrogatepass")) >= 260 * 2


def create_bug_report(output_dir: str | os.PathLike[str] | None = None, *, app_version: str = "unknown", data_dir=None, runtime=None) -> Path:
    """Create and return a local ZIP that is safe to share with maintainers."""

    root = _portable_root()
    data_root = Path(data_dir) if data_dir is not None else root / "data"
    destination = Path(output_dir) if output_dir is not None else _default_output_dir()
    destination.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    report_name = f"ClicknTranslate-bug-report-{stamp}"
    counter = 1
    while True:
        suffix = "" if counter == 1 else f"-{counter}"
        report_dir = destination / (report_name + suffix)
        report_path = report_dir / (report_name + ".zip")
        if _exceeds_windows_path_limit(report_path):
            report_dir = destination / (stamp + suffix)
            report_path = report_dir / (report_name + ".zip")
            if _exceeds_windows_path_limit(report_path):
                report_path = report_dir / "report.zip"
        try:
            # Reserve the name atomically across independent report jobs.
            report_dir.mkdir(parents=True)
        except FileExistsError:
            counter += 1
        else:
            break
    instructions = _send_instructions(report_path.name)
    (report_dir / "HOW_TO_SEND.txt").write_text(instructions, encoding="utf-8")

    launcher = root / "ClicknTranslate.exe"
    inner = root / "app" / "ClicknTranslateApp.exe"
    updater = root / "app" / "_internal" / "ClicknTranslateUpdater.exe"
    environment = _environment_report(root, app_version)
    safe_config = _safe_config(data_root)
    lines = [
        "Click'n'Translate diagnostics",
        "Generated by an explicit user action; private text and histories are excluded.",
        "",
        f"generated_local: {environment.get('generated_local', '')}",
        f"app_version: {app_version}",
        f"platform: {environment.get('platform', '')}",
        f"windows_release: {environment.get('windows_version', '')}",
        f"machine: {environment.get('machine', '')}",
        f"python: {environment.get('python', '')}",
        f"frozen: {bool(getattr(sys, 'frozen', False))}",
        f"root: {_redact(root)}",
        "",
        _file_line("public_launcher", launcher),
        _file_line("application", inner),
        _file_line("updater", updater),
        _worker_line("argos_worker", root, "ArgosWorker"),
        _worker_line("ocr_worker", root, "OcrWorker"),
        "",
        "safe_config:",
        json.dumps(safe_config, ensure_ascii=False, indent=2, sort_keys=True),
        "",
        "When reporting the issue, describe:",
        "- steps that caused it",
        "- expected result",
        "- actual result",
        "- whether it happens every time.",
    ]
    runtime_log = data_root / "logs" / "ocr_debug.log"
    if runtime_log.is_file():
        try:
            runtime_stat = runtime_log.stat()
            lines.extend([
                "",
                "runtime_log: present but intentionally excluded because OCR logs may contain recognized text",
                f"runtime_log_bytes: {runtime_stat.st_size}",
                f"runtime_log_modified_local: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(runtime_stat.st_mtime))}",
            ])
        except OSError:
            lines.extend(["", "runtime_log: present but unreadable and excluded"])

    log_candidates = [
        Path(tempfile.gettempdir()) / "clickntranslate_launcher.log",
        Path(tempfile.gettempdir()) / "clickntranslate_update.log",
        Path(tempfile.gettempdir()) / "clickntranslate_setup_update.log",
    ]
    with zipfile.ZipFile(report_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("report.txt", "\n".join(lines) + "\n")
        archive.writestr("HOW_TO_SEND.txt", instructions)
        archive.writestr(
            "environment.json",
            json.dumps(environment, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        )
        archive.writestr(
            "safe-config.json",
            json.dumps(safe_config, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        )
        archive.writestr('runtime.json', _redact(json.dumps(runtime or {}, ensure_ascii=False, indent=2)) + '\n')
        used_names: set[str] = set()
        for candidate in log_candidates:
            if not candidate.is_file():
                continue
            try:
                text = _tail(candidate).decode("utf-8", errors="replace")
                safe_text = _redact(text)
            except OSError as error:
                safe_text = f"Could not read log: {_redact(error)}\n"
            name = candidate.name
            if name in used_names:
                name = f"{candidate.parent.name}-{name}"
            used_names.add(name)
            archive.writestr(f"logs/{name}", safe_text)
    return report_path
