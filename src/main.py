import os
import sys
from pathlib import Path

# Run directly from src/; frozen builds use the same implementation modules.
# Frozen builds discover these modules through the explicit PyInstaller search path.
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if "--candidate-smoke-test" in sys.argv:
    from candidate_smoke import prepare_profile
    prepare_profile()

from button_styles import button_qss, standard_buttons
from theme_presets import (
    DEFAULT_THEME, chrome_tokens, is_dark_theme, normalize_theme, paired_theme,
)
import json
import getpass
import math
import warnings  # suppress noisy third-party warnings
# гасим предупреждение pkg_resources ДО первых сторонних импортов
warnings.filterwarnings(
    "ignore",
    message=r"pkg_resources is deprecated as an API",
    category=UserWarning,
)
warnings.filterwarnings("ignore", category=UserWarning, module=r"pkg_resources")
import subprocess
import shutil
import ctypes
import asyncio
import threading
import time
import logging
import translater
import diagnostics
from runtime_metrics import measure
from translation_chunks import completion_percent

# CTranslate2 can crash when its native runtime is first loaded after Qt on
# Windows. Load it while startup is still single-threaded; online translation
# remains available if the optional offline runtime cannot be imported.
translater.preload_argos_runtime()


def _show_dependency_error():
    message = (
        "Click'n'Translate не запускается: не найдена библиотека PyQt5.\n\n"
        "Запустите в консоли:\n"
        "  python -m pip install -r tools/requirements/windows.txt\n\n"
        "Или только Qt:\n"
        "  python -m pip install PyQt5"
    )
    print(message)
    raise SystemExit(1)

try:
    import pyperclip
except Exception:
    class _PyperclipFallback:
        @staticmethod
        def _clipboard():
            try:
                app = QApplication.instance()
                if app is None:
                    return None
                return app.clipboard()
            except Exception:
                return None

        @staticmethod
        def copy(text):
            clipboard = _PyperclipFallback._clipboard()
            if clipboard is None:
                return
            try:
                clipboard.setText(str(text))
            except Exception:
                pass

        @staticmethod
        def paste():
            clipboard = _PyperclipFallback._clipboard()
            if clipboard is None:
                return ""
            try:
                return clipboard.text()
            except Exception:
                return ""

    pyperclip = _PyperclipFallback
from ctypes import wintypes
import psutil
import datetime
import urllib.parse
import webbrowser

try:
    from PyQt5 import QtCore, QtGui, QtWidgets
    from PyQt5.QtWidgets import (QApplication, QMainWindow, QLabel, QVBoxLayout, QGridLayout, QComboBox,
                                 QWidget, QPushButton, QSystemTrayIcon, QMenu, QMessageBox, QLineEdit, QTextEdit, QTextBrowser, QDialog, QHBoxLayout, QCheckBox, QSpacerItem, QSizePolicy, QFrame, QGraphicsDropShadowEffect, QFileDialog, QProgressBar, QSplitter, QToolButton)
    from PyQt5.QtCore import Qt, QTimer, QSize
    from PyQt5.QtGui import QIcon, QColor, QPixmap, QPainter, QPainterPath, QPen, QBrush, QFontMetrics
except Exception:
    _show_dependency_error()
from ui_scaling import (BASE_SCALE, DEFAULT_SCALE, MIN_SCALE, MAX_SCALE, ScaledIconButton, ScaledIconToolButton,
                        configure_qt_platform, paint_centered_glyph, widget_global_point, widget_global_rect,
                        widget_popup_geometry, prepare_native_popup)
from settings_sections import PAGE_APPLICATION, PAGE_TRANSLATION, PAGE_OCR, PAGE_DYNAMIC, PAGE_COMPANION
from header_icons import header_icon
from icon_rendering import load_icon
from control_hints import control_hint
configure_qt_platform()

from guide_setup import (
    GUIDE_SETTING_STEPS, GUIDE_SETUP_ORDER, GUIDE_CHAPTER_BY_ACTION, GUIDE_SETUP_INTRO,
    GUIDE_LINUX_BODIES,
    SetupGuideCard, setup_labels, setting_body,
)
from guide_scenarios import ORDER as ONBOARDING_ORDER, CHAT_STEPS, copy as onboarding_copy, steps as onboarding_steps
from styled_dialogs import (
    CenteredFramelessDialog,
    NativeDialogFrameFilter,
    StyledMessageBox,
    StatusPopup,
    tooltip_stylesheet,
    install_qt_exception_guard,
    install_tooltip_style,
    tooltip_text,
)

QMessageBox = StyledMessageBox
from settings_window import (
    DropDownCombo,
    OCR_DETAIL_TEXT,
    OcrSourceCombo,
    GITHUB_RELEASES_PAGE,
    LanguageSwapButton,
    SettingsWindow,
    TesseractInstallProgressDialog,
    modern_combo_style,
    settings_text,
    window_header_color,
)
from app_version import APP_VERSION
import platform_support
import portable_paths
from project_paths import resource_root
from document_parser import DocumentParseError, parse_document
from document_parser import SUPPORTED_EXTENSIONS
from document_storage import default_output_paths, load_session, save_session, save_text, translations_dir
from atomic_storage import ensure_json_file, read_cached_settings, write_json
from document_translation import TranslationChunkResult, translate_document_text
from languages import (
    LANGUAGES as APP_LANGUAGES,
    available_translation_pair,
    default_target_for_source,
    get_language,
    language_code_from_name,
    language_display_name,
    language_icon_path,
    language_names,
    supports_auto_source,
    valid_translation_source,
)

AUTOSTART_SHORTCUT_NAME = "ClicknTranslate.lnk"
LEGACY_AUTOSTART_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
LEGACY_AUTOSTART_RUN_VALUE = "ClicknTranslate"
_AUTOSTART_LOCK = threading.RLock()
STORE_STARTUP_TASK_ID = "ClicknTranslateStartup"
AUTOSTART_BACKEND = (
    "macos_launchagent" if platform_support.IS_MAC else
    "xdg_autostart" if platform_support.IS_LINUX else
    "store_startup_task" if portable_paths.is_windows_packaged() else "startup_shortcut"
)

INTERFACE_LANGUAGE_OPTIONS = [
    {"code": "en", "name": "English", "icon": "icons/flags/us.svg"},
    {"code": "ru", "name": "Русский", "icon": "icons/flags/ru.svg"},
    {"code": "es", "name": "Español", "icon": "icons/flags/es.svg"},
    {"code": "de", "name": "Deutsch", "icon": "icons/flags/de.svg"},
    {"code": "fr", "name": "Français", "icon": "icons/flags/fr.svg"},
    {"code": "zh", "name": "中文", "icon": "icons/flags/cn.svg"},
    {"code": "pt", "name": "Português", "icon": "icons/flags/pt.svg"},
    {"code": "it", "name": "Italiano", "icon": "icons/flags/it.svg"},
    {"code": "ar", "name": "العربية", "icon": "icons/flags/sa.svg"},
    {"code": "tr", "name": "Türkçe", "icon": "icons/flags/tr.svg"},
    {"code": "hi", "name": "हिन्दी", "icon": "icons/flags/in.svg"},
    {"code": "id", "name": "Indonesia", "icon": "icons/flags/id.svg"},
]
INTERFACE_LANGUAGE_BY_CODE = {item["code"]: item for item in INTERFACE_LANGUAGE_OPTIONS}

LEGACY_TOGGLE_WINDOW_HOTKEY = "Ctrl+Alt+M"
PREVIOUS_DEFAULT_HOTKEYS = {
    "translate_selection_hotkey": "Ctrl+Alt+Q",
    "translate_replace_selection_hotkey": "Ctrl+Shift+Q",
    "game_translate_hotkey": "Ctrl+Shift+T",
    "toggle_window_hotkey": "Ctrl+Shift+Space",
}
DEFAULT_SELECTION_HOTKEY = "Ctrl+Alt+Q"
DEFAULT_REPLACE_SELECTION_HOTKEY = "Ctrl+Shift+Q"
DEFAULT_TOGGLE_WINDOW_HOTKEY = "Ctrl+Shift+Space"
DEFAULT_GAME_HOTKEY = "Ctrl+Alt+G"
HOTKEY_DEFAULTS_REVISION = 5
STARTUP_NEWS_ID = "desktop-radial-shortcuts"
LAYOUT_EDITOR_MODE = "--layout-editor" in sys.argv

# Defaults used by the normal application and by the developer-only visual
# layout editor.  A draft created by the editor is deliberately not loaded by
# ordinary launches; once a layout is approved, these small values can be
# copied here without shipping a per-machine designer file.
MAIN_HOTKEY_DEFAULT_ORDER = (
    "ocr",
    "copy",
    "fullscreen",
    "toggle",
    "selection",
    "game",
    "replace",
    "radial",
)
MAIN_HOTKEY_HORIZONTAL_SPACING = 28
MAIN_ENGINE_STATUS_WIDTH = 672
SETTINGS_ACTIONS_FOOTER_GAP = 6

# --- Единственная константа с дефолтной конфигурацией ---
from assistant_settings import ASSISTANT_DEFAULTS, assistant_preferences
from assistant_motion import notify_activity
from settings_persistence import try_save_preferences

DEFAULT_CONFIG = {
    **ASSISTANT_DEFAULTS,
    "theme": "Светлая",
    "ui_scale_percent": DEFAULT_SCALE,
    "desktop_assistant_enabled": False,
    "desktop_assistant_position": None,
    "interface_language": "en",
    "translation_defaults_language": "en",
    "autostart": False,
    "autostart_backend": AUTOSTART_BACKEND,
    "translation_mode": "English",
    "main_translation_source_language": "ru",
    "main_translation_target_language": "en",
    "selection_translate_source_language": "ru",
    "selection_translate_target_language": "en",
    "replace_selection_source_language": "ru",
    "replace_selection_target_language": "en",
    "hotkey_language_editor_mode": "selection",
    "copy_hotkey": "Ctrl+Alt+C",
    "translate_hotkey": "Ctrl+Alt+T",
    "notifications": False,
    "button_tooltips_enabled": True,
    "history": True,
    "start_minimized": False,
    "show_update_info": True,  # Показывать Welcome окно при первом запуске
    "first_run_guide_completed": False,
    "first_run_guide_pending": False,
    "ocr_engine": platform_support.default_ocr_engine(),
    "translator_engine": "Google",
    "api_providers": {},
    "allow_online_provider_fallback": False,
    "copy_history": True,
    "copy_translated_text": False,
    # Restoring the previous clipboard after selected-text workflows is opt-in.
    "restore_clipboard_after_selection": False,
    "keep_visible_on_ocr": False,
    "freeze_screen_on_ocr": False,
    "dim_screen_during_ocr": False,
    "ocr_dim_strength": 60,
    "debug_ocr_artifacts": False,
    "last_ocr_language": "ru",
    "ocr_translate_source_language": "ru",
    "ocr_translate_target_language": "en",
    "fullscreen_translate_from": "ru",
    "fullscreen_translate_to": "en",
    "game_translate_source_language": "ru",
    "game_translate_target_language": "en",
    # Dynamic translation continuously replaces text inside selected areas.
    "game_capture_mode": "region",
    "game_capture_interval_ms": 850,
    "game_text_similarity": 0.90,
    "game_pause_when_inactive": True,
    "game_manual_output": False,
    "game_show_toolbar": True,
    "game_remember_template": False,
    "game_last_template": "",
    "remember_copy_area": False,
    "remember_translate_area": False,
    "area_result_compact": False,
    "repeat_area_hotkey": "",
    # None keeps earlier opt-ins; an explicit list controls which capture modes
    # expose the contextual memory switch, independently of its current value.
    "capture_area_memory_modes": None,
    "last_copy_area": None,
    "last_translate_area": None,
    "game_show_original_text": False,
    "game_overlay_opacity": 88,
    "no_screen_dimming": False,
    "fullscreen_translate_hotkey": "Ctrl+Alt+F",
    "translate_selection_hotkey": DEFAULT_SELECTION_HOTKEY,
    "translate_replace_selection_hotkey": DEFAULT_REPLACE_SELECTION_HOTKEY,
    "replace_selection_select_all": False,
    "selection_quick_translate_enabled": False,
    "selection_quick_translate_mode": "button",
    "radial_menu_enabled": False,
    "radial_menu_hotkey": "",
    "radial_menu_actions": ("area", "selection", "copy", "screen"),
    "radial_menu_seconds": 5,
    "close_result_window_on_outside_click": True,
    "ocr_join_paragraphs": True,
    "smart_ocr_enabled": False,
    "translation_result_font_size": "medium",
    # Pause after a source edit before translating automatically. Offline
    # providers use this delay directly; online/API providers are clamped to
    # at most one automatic request per second.
    "auto_translate_enabled": False,
    "auto_translate_delay_ms": 600,
    "game_translate_hotkey": DEFAULT_GAME_HOTKEY,
    "toggle_window_hotkey": DEFAULT_TOGGLE_WINDOW_HOTKEY,
    "hotkey_defaults_revision": HOTKEY_DEFAULTS_REVISION,
    # Modes whose result window is suppressed; the translation is copied instead.
    # Empty by default: every action shows the window until the user turns one
    # off. A tuple, not a list: DEFAULT_CONFIG is shallow-copied in several
    # places, so a mutable default could be edited in place and poison every
    # later config.
    "result_window_hidden_modes": (),
    # A quiet look at the releases feed on start-up. Nothing is shown when the
    # app is current, and a version the user skipped is never offered again.
    "update_check_on_launch": True,
    "skipped_update_version": "",
    # Each announcement has a stable id. Closing it acknowledges that exact
    # announcement permanently, even when settings are reset.
    "last_seen_startup_news_id": "",
    "last_seen_startup_news_version": "",
}

# The three modes that actually open the result window.  Screen-area OCR and
# plain copy never open it, so they are deliberately absent.
RESULT_WINDOW_MODES = ("selection", "area", "main")
AUTO_TRANSLATE_DELAY_MIN_MS = 200
AUTO_TRANSLATE_DELAY_MAX_MS = 5000
AUTO_TRANSLATE_ONLINE_INTERVAL_MS = 1000


def normalize_auto_translate_delay(value):
    """Use one delay for the profile, the stepper and the editor timer."""
    try:
        if isinstance(value, bool):
            raise ValueError
        delay = round(float(value))
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_CONFIG["auto_translate_delay_ms"]
    return max(AUTO_TRANSLATE_DELAY_MIN_MS, min(AUTO_TRANSLATE_DELAY_MAX_MS, delay))


def result_window_hidden_modes(config):
    """Return the configured modes as a clean tuple, ignoring unknown entries."""
    raw = config.get("result_window_hidden_modes", ()) if config else ()
    if isinstance(raw, str):
        raw = [raw]
    try:
        chosen = {str(mode).strip().lower() for mode in raw}
    except TypeError:
        return ()
    return tuple(mode for mode in RESULT_WINDOW_MODES if mode in chosen)


def result_window_hidden_for(config, mode):
    """True when `mode` should copy the translation instead of showing a window."""
    return mode in result_window_hidden_modes(config)


TRANSLATION_RESULT_FONT_SIZE_KEYS = ("xsmall", "small", "medium", "large", "xlarge")
TRANSLATION_RESULT_FONT_SIZE_PX = {
    "xsmall": 11,
    "small": 13,
    "medium": 16,
    "large": 20,
    "xlarge": 24,
}


def normalize_translation_result_font_size(value):
    key = str(value or "medium").strip().lower()
    return key if key in TRANSLATION_RESULT_FONT_SIZE_PX else "medium"


def _refresh_area_card(owner):
    card = getattr(QApplication.instance(), "_area_result_card", None)
    if card is not None:
        from PyQt5 import sip
        if not sip.isdeleted(card) and card.isVisible():
            card.refresh_preferences(owner.config)


def translation_result_font_px(config):
    key = normalize_translation_result_font_size(
        (config or {}).get("translation_result_font_size")
    )
    return TRANSLATION_RESULT_FONT_SIZE_PX[key]


TRANSLATION_PAIR_KEYS = (
    ('main_translation_source_language', 'main_translation_target_language'),
    ('selection_translate_source_language', 'selection_translate_target_language'),
    ('replace_selection_source_language', 'replace_selection_target_language'),
    ('ocr_translate_source_language', 'ocr_translate_target_language'),
    ('fullscreen_translate_from', 'fullscreen_translate_to'),
    ('game_translate_source_language', 'game_translate_target_language'),
)


def fresh_config(interface_language='en'):
    """First-run/reset defaults; every mode translates into the UI language."""
    from copy import deepcopy
    language = normalize_interface_language(interface_language)
    config = deepcopy(DEFAULT_CONFIG)
    config.update(interface_language=language, translation_defaults_language=language)
    source = 'ru' if language == 'en' else 'en'
    for source_key, target_key in TRANSLATION_PAIR_KEYS:
        config[source_key], config[target_key] = source, language
    return config


def follow_default_translation_language(config, language):
    """Follow the initial language choice only for pairs still at their defaults."""
    previous = config.get('translation_defaults_language')
    if not isinstance(previous, str) or previous not in INTERFACE_LANGUAGE_BY_CODE:
        return  # Older installations keep their saved translation directions.
    old, new = fresh_config(previous), fresh_config(language)
    for source_key, target_key in TRANSLATION_PAIR_KEYS:
        if (config.get(source_key), config.get(target_key)) == (old[source_key], old[target_key]):
            config[source_key], config[target_key] = new[source_key], new[target_key]
    config['translation_defaults_language'] = new['interface_language']


def merge_config_defaults(config):
    """Add newly introduced defaults without restoring intentionally empty values."""
    source = config if isinstance(config, dict) else {}
    missing_keys = tuple(key for key in DEFAULT_CONFIG if key not in source)
    merged = fresh_config(source.get('interface_language', DEFAULT_CONFIG['interface_language']))
    if source and 'translation_defaults_language' not in source:
        merged['translation_defaults_language'] = ''
    merged.update(source)
    if not isinstance(merged["translation_defaults_language"], str):
        merged["translation_defaults_language"] = ""
        missing_keys += ("translation_defaults_language",)
    for key in ("translator_engine", "ocr_engine"):
        if not isinstance(merged[key], str):
            merged[key] = DEFAULT_CONFIG[key]
            missing_keys += (key,)
    # Smart OCR has no legacy 0/1 format. Only an explicit boolean opts in.
    if not isinstance(merged["smart_ocr_enabled"], bool):
        merged["smart_ocr_enabled"] = DEFAULT_CONFIG["smart_ocr_enabled"]
        missing_keys += ("smart_ocr_enabled",)
    # Older checkboxes can carry 0/1. Neither a malformed value nor the
    # string "false" should opt a user into copying or retaining text.
    for key in ("autostart", "start_minimized", "copy_translated_text", "copy_history",
                "history", "keep_visible_on_ocr", "freeze_screen_on_ocr", "area_result_compact"):
        value = merged[key]
        if not isinstance(value, bool):
            merged[key] = isinstance(value, int) and value == 1
            missing_keys += (key,)
    # json.load can return infinity for a valid exponent such as 1e309.
    # Repair the individual field before a Qt stepper or OCR worker reads it.
    for key in ("game_capture_interval_ms", "game_overlay_opacity", "game_text_similarity",
                "ocr_dim_strength"):
        value, default = merged[key], DEFAULT_CONFIG[key]
        try:
            valid = not isinstance(value, bool) and math.isfinite(type(default)(value))
        except (TypeError, ValueError, OverflowError):
            valid = False
        if not valid:
            merged[key] = default
            missing_keys += (key,)
    delay = normalize_auto_translate_delay(merged["auto_translate_delay_ms"])
    if merged["auto_translate_delay_ms"] != delay:
        merged["auto_translate_delay_ms"] = delay
        missing_keys += ("auto_translate_delay_ms",)
    theme = merged["theme"]
    if not isinstance(theme, str) or theme not in THEMES:
        merged["theme"] = DEFAULT_CONFIG["theme"]
        missing_keys += ("theme",)
    if platform_support.IS_MAC and str(merged.get("ocr_engine", "")).lower() not in platform_support.available_ocr_engines():
        # The platform inventory lists local engines only. Retain cloud OCR
        # across restarts without probing the key vault during startup.
        from api_providers import VISION_ENGINES
        current = str(merged.get("ocr_engine", "")).strip().lower()
        choice = next((name for name in VISION_ENGINES if name.lower() == current),
                      platform_support.default_ocr_engine())
        if merged.get("ocr_engine") != choice:
            merged["ocr_engine"] = choice
            if "ocr_engine" not in missing_keys:
                missing_keys += ("ocr_engine",)
    from ui_scaling import normalize_ui_scale
    merged["ui_scale_percent"] = normalize_ui_scale(merged["ui_scale_percent"])
    merged.update(assistant_preferences(merged, for_storage=True))
    # The experimental whole-screen Dynamic workflow was removed because it
    # produced unrelated OCR fragments. Existing installations use the same
    # selected-area workflow as Mac, including old fullscreen settings.
    merged["game_capture_mode"] = "region"
    # Before per-action pairs existed, selected-text translation used the main
    # pair and fullscreen translation inherited the OCR pair. Preserve exactly
    # what an existing user had chosen when introducing the separate controls.
    if "selection_translate_source_language" not in source:
        merged["selection_translate_source_language"] = source.get(
            "main_translation_source_language",
            merged["selection_translate_source_language"],
        )
    if "selection_translate_target_language" not in source:
        merged["selection_translate_target_language"] = source.get(
            "main_translation_target_language",
            merged["selection_translate_target_language"],
        )
    if "replace_selection_source_language" not in source:
        merged["replace_selection_source_language"] = merged[
            "selection_translate_source_language"
        ]
    if "replace_selection_target_language" not in source:
        merged["replace_selection_target_language"] = merged[
            "selection_translate_target_language"
        ]
    if "fullscreen_translate_from" not in source:
        merged["fullscreen_translate_from"] = source.get(
            "ocr_translate_source_language",
            merged["fullscreen_translate_from"],
        )
    if "fullscreen_translate_to" not in source:
        merged["fullscreen_translate_to"] = source.get(
            "ocr_translate_target_language",
            merged["fullscreen_translate_to"],
        )
    # Default hotkeys have evolved. Migrate only values that exactly match a
    # shortcut previously shipped by us; custom and intentionally empty values
    # are user data and must remain untouched.
    try:
        defaults_revision = int(source.get("hotkey_defaults_revision", 1) or 1)
    except (TypeError, ValueError, OverflowError):
        # An unreadable revision does not establish that an empty shortcut
        # belongs to an old release. Preserve the user's explicit bindings.
        defaults_revision = HOTKEY_DEFAULTS_REVISION
        missing_keys += ("hotkey_defaults_revision",)
    if defaults_revision < 2 and (
        str(source.get("toggle_window_hotkey", "")).strip().lower()
        == LEGACY_TOGGLE_WINDOW_HOTKEY.lower()
    ):
        merged["toggle_window_hotkey"] = PREVIOUS_DEFAULT_HOTKEYS[
            "toggle_window_hotkey"
        ]
    if defaults_revision < 3:
        for key, old_default in PREVIOUS_DEFAULT_HOTKEYS.items():
            current = str(merged.get(key, "") or "").strip()
            if current.casefold() == old_default.casefold():
                merged[key] = ""
    if defaults_revision < 4:
        current_game = str(merged.get("game_translate_hotkey", "") or "").strip()
        # Revision 3 deliberately shipped Dynamic translation without a shortcut. It is a
        # first-class mode now, so give that known old state its requested
        # default while preserving every custom combination.
        if not current_game or current_game.casefold() == PREVIOUS_DEFAULT_HOTKEYS[
            "game_translate_hotkey"
        ].casefold():
            merged["game_translate_hotkey"] = DEFAULT_GAME_HOTKEY
    if defaults_revision < 5:
        # 1.7 makes every visible action usable immediately. Revision 3 had
        # intentionally cleared these shipped defaults, so an empty value in
        # an older config is a known product state rather than a later user
        # choice. Configs already on revision 5 keep intentional empty fields.
        all_action_defaults = {
            "translate_selection_hotkey": DEFAULT_SELECTION_HOTKEY,
            "translate_replace_selection_hotkey": DEFAULT_REPLACE_SELECTION_HOTKEY,
            "game_translate_hotkey": DEFAULT_GAME_HOTKEY,
            "toggle_window_hotkey": DEFAULT_TOGGLE_WINDOW_HOTKEY,
        }
        for key, default_hotkey in all_action_defaults.items():
            if not str(merged.get(key, "") or "").strip():
                merged[key] = default_hotkey
    # A non-string is neither a deliberate key code nor an old shipped
    # binding. QKeySequence accepts integers as key codes and rejects arrays.
    # Clear only the damaged binding, even for pre-migration profiles.
    for key in DEFAULT_CONFIG:
        if key.endswith("_hotkey") and not isinstance(source.get(key, ""), str):
            merged[key] = ""
            missing_keys += (key,)
    merged["hotkey_defaults_revision"] = HOTKEY_DEFAULTS_REVISION
    return merged, missing_keys


def normalize_interface_language(language_code):
    code = str(language_code or "").lower()
    if code in INTERFACE_LANGUAGE_BY_CODE:
        return code
    return DEFAULT_CONFIG["interface_language"]


def get_interface_language_option(language_code):
    return INTERFACE_LANGUAGE_BY_CODE.get(
        normalize_interface_language(language_code),
        INTERFACE_LANGUAGE_BY_CODE[DEFAULT_CONFIG["interface_language"]],
    )


def apply_windows_dark_frame(widget, enabled=True):
    if sys.platform != "win32" or widget is None:
        return
    try:
        hwnd = int(widget.winId())
        dwmapi = ctypes.windll.dwmapi
        dark_value = ctypes.c_int(1 if enabled else 0)
        for attribute in (20, 19):
            try:
                dwmapi.DwmSetWindowAttribute(
                    wintypes.HWND(hwnd),
                    ctypes.c_uint(attribute),
                    ctypes.byref(dark_value),
                    ctypes.sizeof(dark_value),
                )
            except Exception:
                pass

        if enabled:
            border_color = ctypes.c_uint(0x000000)
            caption_color = ctypes.c_uint(0x000000)
            text_color = ctypes.c_uint(0xFFFFFF)
        else:
            default_color = ctypes.c_uint(0xFFFFFFFF)
            border_color = caption_color = text_color = default_color

        for attribute, value in ((34, border_color), (35, caption_color), (36, text_color)):
            try:
                dwmapi.DwmSetWindowAttribute(
                    wintypes.HWND(hwnd),
                    ctypes.c_uint(attribute),
                    ctypes.byref(value),
                    ctypes.sizeof(value),
                )
            except Exception:
                pass
    except Exception:
        pass


def _frozen_executable_dir():
    return portable_paths.frozen_executable_dir()


def _portable_base_dir():
    return portable_paths.portable_base_dir()


def _public_executable_path():
    return portable_paths.public_executable_path()


def _autostart_startup_dir():
    appdata = os.environ.get("APPDATA")
    if appdata:
        return os.path.join(
            appdata,
            "Microsoft",
            "Windows",
            "Start Menu",
            "Programs",
            "Startup",
        )
    return os.path.join(
        os.path.expanduser("~"),
        "AppData",
        "Roaming",
        "Microsoft",
        "Windows",
        "Start Menu",
        "Programs",
        "Startup",
    )


def _autostart_shortcut_path():
    return os.path.join(_autostart_startup_dir(), AUTOSTART_SHORTCUT_NAME)


def _run_store_async(awaitable):
    """Run a WinRT asynchronous operation from the synchronous Qt UI thread."""
    return asyncio.run(awaitable)


def _get_store_startup_task():
    from winrt.windows.applicationmodel import StartupTask

    return _run_store_async(StartupTask.get_async(STORE_STARTUP_TASK_ID))


def _store_startup_state_name(state):
    return str(getattr(state, "name", state) or "").upper()


def _read_store_autostart_state():
    try:
        task = _get_store_startup_task()
        return _store_startup_state_name(task.state) in {
            "ENABLED",
            "ENABLED_BY_POLICY",
        }
    except Exception:
        return False


def _write_store_autostart_state(enable):
    task = _get_store_startup_task()
    if enable:
        state = _run_store_async(task.request_enable_async())
        return _store_startup_state_name(state) in {
            "ENABLED",
            "ENABLED_BY_POLICY",
        }
    task.disable()
    return False


def _current_autostart_shortcut_info():
    """Return target/arguments for the Startup folder shortcut."""
    if getattr(sys, "frozen", False):
        target = _public_executable_path()
        return {
            "target": target,
            "arguments": "--autostart",
            "working_dir": os.path.dirname(target),
            "icon": f"{target},0",
        }

    python_exe = os.path.abspath(sys.executable)
    pythonw = python_exe
    if os.path.basename(python_exe).lower() == "python.exe":
        candidate = os.path.join(os.path.dirname(python_exe), "pythonw.exe")
        pythonw = candidate if os.path.exists(candidate) else python_exe

    script_path = os.path.abspath(sys.argv[0])
    return {
        "target": pythonw,
        "arguments": subprocess.list2cmdline([script_path, "--autostart"]),
        "working_dir": os.path.dirname(script_path),
        "icon": os.path.abspath(os.path.join(get_app_dir(), "icons", "icon.ico")),
    }


def _build_autostart_command():
    info = _current_autostart_shortcut_info()
    parts = [info["target"]]
    if info["arguments"]:
        parts.extend(_parse_windows_command_line(info["arguments"]))
    return subprocess.list2cmdline(parts)


def _parse_windows_command_line(command):
    command = str(command or "").strip()
    if not command:
        return []
    try:
        argc = ctypes.c_int(0)
        command_line_to_argv = ctypes.windll.shell32.CommandLineToArgvW
        command_line_to_argv.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
        command_line_to_argv.restype = ctypes.POINTER(ctypes.c_wchar_p)
        argv = command_line_to_argv(command, ctypes.byref(argc))
        if not argv:
            return []
        try:
            return [argv[i] for i in range(argc.value)]
        finally:
            local_free = ctypes.windll.kernel32.LocalFree
            local_free.argtypes = [wintypes.HLOCAL]
            local_free.restype = wintypes.HLOCAL
            local_free(argv)
    except Exception:
        return [command.strip('"')]


def _normalize_autostart_arg(arg):
    value = os.path.expandvars(str(arg or "").strip().strip('"'))
    if not value:
        return ""
    value = value.replace("/", "\\")
    if os.path.isabs(value):
        return os.path.normcase(os.path.abspath(value))
    return value.lower()


def _normalize_autostart_command(command):
    return tuple(
        _normalize_autostart_arg(arg)
        for arg in _parse_windows_command_line(command)
        if str(arg or "").strip()
    )


def _autostart_commands_equivalent(left, right):
    left_norm = _normalize_autostart_command(left)
    right_norm = _normalize_autostart_command(right)
    return bool(left_norm and right_norm and left_norm == right_norm)


def _ps_single_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def _run_hidden_powershell(script):
    # Keep both ends of the redirected pipe on UTF-8. The Windows ANSI
    # code page often cannot represent the portable install's directory.
    script = "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)\n" + script
    startupinfo = None
    creationflags = 0
    if os.name == "nt":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8-sig",
        errors="replace",
        startupinfo=startupinfo,
        creationflags=creationflags,
        timeout=15,
    )


def _write_autostart_shortcut():
    info = _current_autostart_shortcut_info()
    shortcut_path = _autostart_shortcut_path()
    os.makedirs(os.path.dirname(shortcut_path), exist_ok=True)
    script = "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            "$ws = New-Object -ComObject WScript.Shell",
            f"$shortcut = $ws.CreateShortcut({_ps_single_quote(shortcut_path)})",
            f"$shortcut.TargetPath = {_ps_single_quote(info['target'])}",
            f"$shortcut.Arguments = {_ps_single_quote(info['arguments'])}",
            f"$shortcut.WorkingDirectory = {_ps_single_quote(info['working_dir'])}",
            f"$shortcut.IconLocation = {_ps_single_quote(info['icon'])}",
            "$shortcut.WindowStyle = 7",
            "$shortcut.Save()",
        ]
    )
    result = _run_hidden_powershell(script)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout or "Failed to create Startup shortcut").strip())


def _read_autostart_shortcut():
    shortcut_path = _autostart_shortcut_path()
    if not os.path.exists(shortcut_path):
        return None
    script = "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            "$ws = New-Object -ComObject WScript.Shell",
            f"$shortcut = $ws.CreateShortcut({_ps_single_quote(shortcut_path)})",
            "@{",
            "  TargetPath = $shortcut.TargetPath",
            "  Arguments = $shortcut.Arguments",
            "  WorkingDirectory = $shortcut.WorkingDirectory",
            "} | ConvertTo-Json -Compress",
        ]
    )
    result = _run_hidden_powershell(script)
    if result.returncode != 0:
        raise OSError((result.stderr or "Could not read the Startup shortcut").strip())
    try:
        data = json.loads(result.stdout or "")
    except ValueError as exc:
        raise OSError("Invalid Startup shortcut response") from exc
    if not isinstance(data, dict) or "TargetPath" not in data:
        raise OSError("Missing Startup shortcut target")
    return {
        "target": str(data.get("TargetPath") or ""),
        "arguments": str(data.get("Arguments") or ""),
        "working_dir": str(data.get("WorkingDirectory") or ""),
    }


def _autostart_shortcut_matches_current(shortcut_info):
    if not shortcut_info:
        return False
    expected = _current_autostart_shortcut_info()
    left = [shortcut_info.get("target", "")]
    left.extend(_parse_windows_command_line(shortcut_info.get("arguments", "")))
    right = [expected["target"]]
    right.extend(_parse_windows_command_line(expected.get("arguments", "")))
    return _autostart_commands_equivalent(
        subprocess.list2cmdline(left),
        subprocess.list2cmdline(right),
    )


def _read_legacy_autostart_command():
    if not platform_support.IS_WINDOWS:
        return ""
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, LEGACY_AUTOSTART_RUN_KEY, 0, winreg.KEY_QUERY_VALUE
        ) as key:
            value, value_type = winreg.QueryValueEx(key, LEGACY_AUTOSTART_RUN_VALUE)
            return str(value or "") if value_type in (winreg.REG_SZ, winreg.REG_EXPAND_SZ) else ""
    except FileNotFoundError:
        return ""


def _remove_legacy_autostart_command():
    """Remove only the per-user Run value written by older releases."""
    if not platform_support.IS_WINDOWS:
        return
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, LEGACY_AUTOSTART_RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, LEGACY_AUTOSTART_RUN_VALUE)
    except FileNotFoundError:
        pass


def _write_autostart_command(enable):
    with _AUTOSTART_LOCK:
        shortcut_path = _autostart_shortcut_path()
        if enable:
            had_shortcut = os.path.exists(shortcut_path)
            # Keep the old Run entry until its replacement has been written.
            _write_autostart_shortcut()
            try:
                _remove_legacy_autostart_command()
            except OSError:
                if not had_shortcut:
                    try:
                        os.remove(shortcut_path)
                    except OSError:
                        logging.exception("Could not roll back the new autostart shortcut")
                raise
            return

        _remove_legacy_autostart_command()
        try:
            os.remove(shortcut_path)
        except FileNotFoundError:
            pass


def _read_autostart_command():
    shortcut_info = _read_autostart_shortcut()
    if not shortcut_info:
        return ""
    parts = [shortcut_info.get("target", "")]
    parts.extend(_parse_windows_command_line(shortcut_info.get("arguments", "")))
    return subprocess.list2cmdline([part for part in parts if str(part or "").strip()])

# --- Глобальный кэш конфигурации ---
_config_cache = None
_config_revision = None

def get_cached_config():
    """Возвращает закэшированную конфигурацию, перечитывая только при изменении файла."""
    global _config_cache, _config_revision
    _config_cache, _config_revision = read_cached_settings(
        get_data_file("config.json"), _config_cache, _config_revision, default=DEFAULT_CONFIG.copy,
        prepare=lambda values: merge_config_defaults(values)[0])
    return _config_cache

def invalidate_config_cache():
    """Сбрасывает кэш конфигурации после записи."""
    global _config_cache, _config_revision
    _config_cache = None
    _config_revision = None

# --- Константы для RegisterHotKey ---
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008

APP_WINDOW_TITLE = "Click'n'Translate"
SINGLE_INSTANCE_MUTEX_NAME = "ClicknTranslate_SingleInstance_Mutex"
SINGLE_INSTANCE_SHOW_MESSAGE = "ClicknTranslate_ShowWindow_Message"
HWND_BROADCAST = 0xFFFF
ERROR_ALREADY_EXISTS = 183
SW_SHOW = 5
SW_RESTORE = 9

_SHOW_WINDOW_MESSAGE_ID = 0
_CLOSE_WINDOW_MESSAGE_ID = 0
if sys.platform == "win32":
    try:
        _SHOW_WINDOW_MESSAGE_ID = ctypes.windll.user32.RegisterWindowMessageW(SINGLE_INSTANCE_SHOW_MESSAGE)
        from instance_lifecycle import CLOSE_MESSAGE
        _CLOSE_WINDOW_MESSAGE_ID = ctypes.windll.user32.RegisterWindowMessageW(CLOSE_MESSAGE)
    except Exception:
        _SHOW_WINDOW_MESSAGE_ID = 0

_main_window_ref = None
_single_instance_event_filter = None

def _current_process_path():
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable)
    return os.path.abspath(sys.argv[0])


def _running_clickntranslate_instances():
    from instance_lifecycle import running_instances
    return running_instances(_current_process_path())


def _started_from_autostart():
    return "--autostart" in sys.argv


def _should_start_in_shadow_mode(start_minimized, show_after_update=False):
    return bool(start_minimized and _started_from_autostart() and not show_after_update)


def _restore_same_install():
    if _started_from_autostart():
        return False
    if any(item.get('same_path') for item in _running_clickntranslate_instances()):
        _bring_existing_to_front()
        return True
    return False


_startup_qt_app = None
_show_after_instance_replacement = False


def _ensure_startup_application():
    """Create Qt once, before a duplicate-launch prompt if it is needed."""
    global _startup_qt_app
    app = QApplication.instance()
    if app is None:
        if platform_support.IS_LINUX or platform_support.IS_MAC:
            QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
            QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
        app = QApplication([])
    _startup_qt_app = app
    app.setApplicationName('ClicknTranslate')  # Stable Qt paths and Linux WM_CLASS
    app.setApplicationDisplayName(APP_WINDOW_TITLE)
    app.setApplicationVersion(APP_VERSION)
    if not getattr(app, '_startup_appearance_ready', False):
        from ui_scaling import configure_interface_font
        from window_appearance import install_window_appearance
        configure_interface_font()
        config = get_cached_config()
        from interface_direction import apply_interface_direction
        apply_interface_direction(config.get('interface_language', 'en'), application=True)
        install_qt_exception_guard()
        install_window_appearance(app, config.get('ui_scale_percent', DEFAULT_SCALE),
                                  config.get('theme', DEFAULT_CONFIG['theme']))
        app._native_dialog_frame_filter = NativeDialogFrameFilter(app)
        app.installEventFilter(app._native_dialog_frame_filter)
        app.setQuitOnLastWindowClosed(False)
        app._startup_appearance_ready = True
    return app


class StartupProfileUnavailable(OSError):
    """The active settings could not be read, so no writable GUI may start."""


def _save_profile_if_possible(window, stage):
    """Keep automatic migration and final cleanup usable on a read-only drive."""
    try:
        window.save_config()
    except (OSError, UnicodeError) as error:
        logging.warning("Could not save settings during %s: %s", stage, error)


def _open_startup_main_window():
    try:
        return DarkThemeApp()
    except StartupProfileUnavailable as error:
        logging.warning("Settings unavailable at startup: %s", error)
        if not _started_from_autostart():
            from startup_dialogs import show_settings_read_error
            show_settings_read_error(QtCore.QLocale.system().name().split('_', 1)[0])
        return None


def dispose_native_application(app):
    """Destroy Cocoa widgets while Qt is alive, before SIP's atexit traversal."""
    if not platform_support.IS_MAC:
        return
    from PyQt5 import sip
    if sip.isdeleted(app):
        return
    # SIP's shutdown visitor can encounter a wrapper freed when it deletes a
    # parent. Flush the Qt-owned trees explicitly before interpreter teardown.
    windows = app.topLevelWidgets()
    for widget in windows:
        if not sip.isdeleted(widget):
            widget.hide()
    for widget in windows:
        if not sip.isdeleted(widget) and widget.parentWidget() is None and widget.graphicsProxyWidget() is None:
            widget.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    sip.delete(app)


def _confirm_close_other_install(instances):
    if _started_from_autostart():
        return False
    _ensure_startup_application()
    from startup_dialogs import ask_replacement
    return ask_replacement(get_cached_config().get('interface_language', 'en'), APP_VERSION)


def _show_instance_replacement_error():
    _ensure_startup_application()
    from startup_dialogs import show_replacement_error
    show_replacement_error(get_cached_config().get('interface_language', 'en'))


def _replace_existing_instance():
    global _show_after_instance_replacement
    instances = _running_clickntranslate_instances()
    if not platform_support.IS_WINDOWS and any(item.get('same_path') for item in instances):
        # The POSIX launch already sent "show" to the owner of the command socket.
        return False
    if not _confirm_close_other_install(instances):
        return False
    if not instances:
        _show_instance_replacement_error()
        raise SystemExit(75)
    from instance_lifecycle import close_instances
    from startup_dialogs import close_with_progress
    closed = close_with_progress(
        get_cached_config().get('interface_language', 'en'),
        lambda: close_instances(instances, _current_process_path()),
    )
    if not closed:
        _show_instance_replacement_error()
        raise SystemExit(75)
    _show_after_instance_replacement = True
    return closed


def _request_running_instance_exit():
    target = _main_window_ref
    if target is None or getattr(target, '_instance_exit_requested', False):
        return
    target._instance_exit_requested = True
    target.force_quit = True
    target.close()
    QApplication.instance().quit()


def _show_running_instance():
    """Показать главное окно уже запущенного экземпляра."""
    app = QApplication.instance()
    if app is None:
        return

    target = _main_window_ref
    if target is None:
        for widget in app.topLevelWidgets():
            if hasattr(widget, "show_window_from_tray") and widget.windowTitle() == APP_WINDOW_TITLE:
                target = widget
                break
    if target is None:
        return

    try:
        target.show_window_from_tray(force_show=True)
    except Exception:
        logging.exception("Could not restore the running application window")

class _SingleInstanceMessageFilter(QtCore.QAbstractNativeEventFilter):
    """Глобальный фильтр системного сообщения активации уже запущенного экземпляра."""
    def __init__(self):
        super().__init__()
        self._waiting_for_owner = False
        self._show_queued = False

    def request_show(self):
        if _main_window_ref is None:
            # Welcome has its own event loop while the main window is still
            # being constructed. Do not display that half-built window.
            self._waiting_for_owner = True
        elif not self._show_queued:
            # One HWND_BROADCAST posts one message per top-level widget.
            self._show_queued = True
            QTimer.singleShot(0, self._deliver_show)

    def set_ready(self):
        if self._waiting_for_owner:
            self._waiting_for_owner = False
            self.request_show()

    def _deliver_show(self):
        try:
            _show_running_instance()
        finally:
            self._show_queued = False

    def nativeEventFilter(self, eventType, message):
        event_name = bytes(eventType).decode("utf-8", "ignore") if isinstance(eventType, (bytes, bytearray, QtCore.QByteArray)) else str(eventType)
        if _SHOW_WINDOW_MESSAGE_ID and event_name in ("windows_generic_MSG", "windows_dispatcher_MSG"):
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == _SHOW_WINDOW_MESSAGE_ID:
                    self.request_show()
                    return True, 0
                if _CLOSE_WINDOW_MESSAGE_ID and msg.message == _CLOSE_WINDOW_MESSAGE_ID:
                    QTimer.singleShot(0, _request_running_instance_exit)
                    return True, 0
            except Exception:
                pass
        return False, 0


def _bring_existing_to_front():
    if not _SHOW_WINDOW_MESSAGE_ID:
        return False
    try:
        from instance_lifecycle import show_instances
        show_instances(_running_clickntranslate_instances())
        return bool(ctypes.windll.user32.PostMessageW(HWND_BROADCAST, _SHOW_WINDOW_MESSAGE_ID, 0, 0))
    except Exception:
        return False

# --- Диспетчер для безопасного вызова UI из потоков хоткеев ---
def _in_hotkey_editor(widget):
    while widget is not None:
        if isinstance(widget, QtWidgets.QKeySequenceEdit):
            return True
        widget = widget.parentWidget()
    return False


class _HotkeyDispatcher(QtCore.QObject):
    triggered = QtCore.pyqtSignal(object)
    recording_shortcut = False

    def track_editor_focus(self, app):
        if getattr(app, '_hotkey_focus_dispatcher', None) is not self:
            app.focusChanged.connect(self._editor_focus_changed)
            app._hotkey_focus_dispatcher = self
        self._editor_focus_changed(None, app.focusWidget())

    def _editor_focus_changed(self, previous, current):
        # The listener threads may read this boolean, but never Qt widgets.
        self.recording_shortcut = _in_hotkey_editor(current)

hotkey_dispatcher = _HotkeyDispatcher()

def simulate_copy():
    if platform_support.IS_MAC:
        from macos_desktop import send_edit_shortcut
        return send_edit_shortcut("c")
    # Эмуляция нажатия Ctrl+C для копирования выделенного текста
    VK_CONTROL = 0x11
    VK_C = 0x43
    KEYEVENTF_KEYUP = 0x0002
    ctypes.windll.user32.keybd_event(VK_CONTROL, 0, 0, 0)
    ctypes.windll.user32.keybd_event(VK_C, 0, 0, 0)
    time.sleep(0.02)  # Уменьшено с 0.05 для ускорения
    ctypes.windll.user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
    ctypes.windll.user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def _copy_from_focused_target(validate_target):
    if platform_support.IS_MAC:
        # Quartz waits for the user's modifiers to lift before it can send Cmd+C.
        from macos_desktop import send_edit_shortcut
        return send_edit_shortcut("c", validate_target=validate_target)
    if platform_support.IS_WINDOWS:
        from windows_selection import wait_for_modifier_release
        if not wait_for_modifier_release():
            return False
    if not validate_target():
        return False
    simulate_copy()
    return True


def simulate_paste():
    """Send Ctrl+V after the caller has verified the target selection."""
    if platform_support.IS_MAC:
        from macos_desktop import send_edit_shortcut
        return send_edit_shortcut("v")
    VK_CONTROL = 0x11
    VK_V = 0x56
    KEYEVENTF_KEYUP = 0x0002
    ctypes.windll.user32.keybd_event(VK_CONTROL, 0, 0, 0)
    ctypes.windll.user32.keybd_event(VK_V, 0, 0, 0)
    time.sleep(0.02)
    ctypes.windll.user32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
    ctypes.windll.user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def _windows_edit_target(expected_window):
    from windows_selection import read_windows_edit_target
    return read_windows_edit_target(expected_window)


def select_all_text_in_foreground(expected_target, *, expected_edit_target=None, cancel_callback=None):
    """Select the whole input only while the requested replacement target owns focus."""
    if platform_support.IS_MAC:
        from macos_desktop import same_foreground_target, send_edit_shortcut
        return send_edit_shortcut("a", validate_target=lambda: same_foreground_target(
            expected_target, require_focused_element=True) and (cancel_callback is None or not cancel_callback()))
    if not platform_support.IS_WINDOWS or not expected_target:
        return False
    from windows_selection import wait_for_modifier_release
    if not wait_for_modifier_release() or _windows_foreground_window() != expected_target:
        return False
    editor = _windows_edit_target(expected_target)
    if editor is None or (expected_edit_target is not None and editor != expected_edit_target):
        return False
    if cancel_callback is not None and cancel_callback():
        return False
    if _windows_foreground_window() != expected_target:
        return False
    user32 = ctypes.windll.user32
    try:
        user32.keybd_event(0x11, 0, 0, 0)
        user32.keybd_event(0x41, 0, 0, 0)
        time.sleep(0.02)
    finally:
        user32.keybd_event(0x41, 0, 0x0002, 0)
        user32.keybd_event(0x11, 0, 0x0002, 0)
    return (_windows_foreground_window() == expected_target
            and _windows_edit_target(expected_target) == editor)


def _windows_foreground_window():
    """Return the active HWND, or zero when Windows cannot provide one."""
    if not platform_support.IS_WINDOWS:
        return 0
    try:
        foreground = ctypes.windll.user32.GetForegroundWindow
        foreground.argtypes = []
        foreground.restype = wintypes.HWND
        return int(foreground() or 0)
    except Exception:
        return 0


def _clipboard_sequence_number():
    """Windows increments this value whenever clipboard contents change."""
    from clipboard_preservation import clipboard_sequence_number
    return clipboard_sequence_number()


def _wait_for_clipboard_change(previous, timeout=0.8):
    """Wait for Ctrl+C to publish its result without a fixed blind delay."""
    if previous is None:
        time.sleep(min(float(timeout), 0.12))
        return True
    deadline = time.monotonic() + max(0.0, float(timeout))
    while time.monotonic() < deadline:
        current = _clipboard_sequence_number()
        if current is not None and current != previous:
            return True
        time.sleep(0.02)
    return False


def replace_selected_text_in_foreground(original_text, translated_text,
                                        expected_window_handle, *, clipboard_preservation=None,
                                        expected_edit_target=None, cancel_callback=None):
    """Safely replace a still-active Windows text selection.

    Translation can take seconds. During that time the user may switch windows
    or select different text, so blindly pressing Ctrl+V can overwrite the
    wrong content. Verify the selection, focused control, clipboard payload
    and request lifetime before delivery.
    """
    if not (platform_support.IS_WINDOWS or platform_support.IS_MAC):
        return False, "unsupported"
    expected = expected_window_handle
    if platform_support.IS_MAC:
        from macos_desktop import same_foreground_target
        still_focused = lambda: same_foreground_target(expected, require_focused_element=True)
    else:
        still_focused = lambda: bool(expected) and _windows_foreground_window() == expected
    if not still_focused():
        return False, "focus_changed"
    if platform_support.IS_WINDOWS:
        editor = _windows_edit_target(expected)
        if editor is None:
            return False, "not_editable"
        if expected_edit_target is not None and editor != expected_edit_target:
            return False, "editor_changed"
    else:
        editor = None

    def same_editor():
        return (still_focused()
                and (not platform_support.IS_WINDOWS or _windows_edit_target(expected) == editor)
                and (cancel_callback is None or not cancel_callback()))

    if cancel_callback is not None and cancel_callback():
        return False, "cancelled"
    snapshot_sequence = _clipboard_sequence_number()
    if clipboard_preservation is None:
        from clipboard_formats import application_clipboard_formats
        from clipboard_preservation import ClipboardPreservation
        clipboard_preservation = ClipboardPreservation(
            pyperclip.paste, platform_support.copy_text, _clipboard_sequence_number,
            formats=application_clipboard_formats())
    elif not clipboard_preservation.preserve_current_if_changed():
        return False, "clipboard_changed"
    if not clipboard_preservation.has_snapshot():
        return False, "clipboard_changed"
    if snapshot_sequence is not None and _clipboard_sequence_number() != snapshot_sequence:
        return False, "clipboard_changed"
    marker = f"__CLICKNTRANSLATE_SELECTION_{time.time_ns()}__"
    if not platform_support.copy_text(marker):
        return False, "clipboard_unavailable"
    if not clipboard_preservation.claim(marker):
        return False, "clipboard_changed"
    previous = _clipboard_sequence_number()

    def ready_to_verify():
        return (clipboard_preservation.owns_text(marker) and same_editor()
                and clipboard_preservation.owns_clipboard()
                and (not platform_support.IS_WINDOWS or still_focused()))

    if not _copy_from_focused_target(ready_to_verify):
        return False, "editor_changed" if clipboard_preservation.owns_text(marker) else "clipboard_changed"
    published = _clipboard_sequence_number()
    if published is None or published == previous:
        if not _wait_for_clipboard_change(previous):
            return False, "selection_lost"
        published = _clipboard_sequence_number()

    def refusal_after_copy():
        if published is not None and _clipboard_sequence_number() != published:
            return False, "clipboard_changed"
        return False, "focus_changed"

    if not same_editor():
        return refusal_after_copy()
    try:
        selected_now = clipboard_preservation.read_and_claim(same_editor, published)
    except Exception:
        return False, "clipboard_unavailable"
    if selected_now is None:
        return refusal_after_copy()
    if selected_now == marker:
        return False, "selection_lost"
    if selected_now != str(original_text or ""):
        return False, "selection_changed"

    if not clipboard_preservation.owns_clipboard():
        return False, "clipboard_changed"
    if not platform_support.copy_text(translated_text):
        return False, "clipboard_unavailable"
    if not clipboard_preservation.claim(translated_text):
        return False, "clipboard_changed"
    if platform_support.IS_WINDOWS:
        from windows_selection import wait_for_modifier_release
        if not wait_for_modifier_release():
            return False, "modifiers_held"

    paste_refusal = "focus_changed"

    def can_paste():
        nonlocal paste_refusal
        # A delayed clipboard read can move focus; a delayed UIA/AX query can
        # outlast a newer clipboard write. Check the generation across both.
        if clipboard_preservation.owns_text(translated_text):
            focused = same_editor()
            if clipboard_preservation.owns_clipboard():
                # Even the final read can yield to another foreground window.
                return focused and (not platform_support.IS_WINDOWS or still_focused())
        paste_refusal = "clipboard_changed"
        return False

    if platform_support.IS_MAC:
        from macos_desktop import send_edit_shortcut
        if not send_edit_shortcut("v", validate_target=can_paste):
            return False, paste_refusal
    else:
        if not can_paste():
            return False, paste_refusal
        simulate_paste()
    return True, "replaced"

def get_app_dir():
    """Directory with app resources (icons, etc). In PyInstaller — temp extraction dir."""
    if hasattr(sys, '_MEIPASS'):
        return sys._MEIPASS
    return str(resource_root())

def get_portable_dir():
    """Directory next to the exe for portable data (config, history, cache).
    Settings survive program updates — user just replaces exe/program files."""
    return _portable_base_dir()

def ensure_data_dir_and_files():
    data_dir = os.path.join(get_portable_dir(), "data")
    os.makedirs(data_dir, exist_ok=True)
    config_path = os.path.join(data_dir, "config.json")
    ensure_json_file(config_path, DEFAULT_CONFIG)
    # copy_history.json
    copy_history_path = os.path.join(data_dir, "copy_history.json")
    ensure_json_file(copy_history_path, [])
    # translation_history.json
    translation_history_path = os.path.join(data_dir, "translation_history.json")
    ensure_json_file(translation_history_path, [])
    # settings.json
    settings_path = os.path.join(data_dir, "settings.json")
    ensure_json_file(settings_path, {})

def get_data_file(filename):
    data_dir = os.path.join(get_portable_dir(), "data")
    os.makedirs(data_dir, exist_ok=True)
    file_path = os.path.join(data_dir, filename)
    # Автоматически создаём нужные json-файлы с дефолтным содержимым
    if filename == "config.json":
        ensure_json_file(file_path, DEFAULT_CONFIG)
    # History writers initialize their files while holding the shared lock.
    # Creating [] here could erase another thread's first completed result.
    elif filename == "settings.json":
        ensure_json_file(file_path, {})
    return file_path

def _save_copy_history_sync(text, *, submitted=None):
    """Синхронная запись в историю копирований (выполняется в отдельном потоке)."""
    try:
        config = get_cached_config()
        if not config.get("copy_history", True):
            return
    except Exception:
        return

    record = {"timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "text": text}
    try:
        history_file = get_data_file("copy_history.json")
        from history_storage import append_record
        append_record(history_file, record, deduplicate_field="text", submitted=submitted)
    except Exception as error:
        # Refuse to replace an unreadable history; it may still be recoverable.
        logging.error("Copy history save refused; existing data preserved (%s)", type(error).__name__)

def notify_copy_completed(config=None):
    """Queue the optional copy notification on the main Qt thread."""
    source = config if isinstance(config, dict) else get_cached_config()
    if not bool(source.get("notifications", False)):
        return False
    lang = normalize_interface_language(source.get("interface_language", "en"))
    from copy_feedback import emit_copy_feedback
    return emit_copy_feedback(lang)


def save_copy_history(text):
    """Асинхронно сохранить текст в историю копирований (не блокирует UI)."""
    config = get_cached_config()
    notify_copy_completed(config)
    if config.get('copy_history', True):
        from history_storage import queue_write
        queue_write(_save_copy_history_sync, text)


def notify_copy_failed(config=None):
    """Report a clipboard failure through the existing status UI, on its thread."""
    source = config if isinstance(config, dict) else get_cached_config()
    lang = normalize_interface_language(source.get('interface_language', 'en'))
    from copy_feedback import emit_copy_feedback
    return emit_copy_feedback(lang, failed=True)


def copy_result_text(text, *, record_history=True, config=None):
    """Only confirm and record copies that the platform actually accepted."""
    try:
        copied = platform_support.copy_text(text)
    except Exception:
        copied = False
    if copied is False:
        notify_copy_failed(config)
        return False
    if record_history:
        save_copy_history(text)
    else:
        notify_copy_completed(config)
    return True


def save_translation_history(original_text, translated_text, language):
    """Persist a translation through OCR's shared portable history writer."""
    try:
        from ocr import save_translation_history as _save_translation_history

        _save_translation_history(original_text, translated_text, language)
    except Exception:
        logging.getLogger("clickntranslate.history").exception(
            "Could not save translation history"
        )

# Сигнал для уведомления об ошибке регистрации хоткея
class _HotkeyErrorDispatcher(QtCore.QObject):
    registration_failed = QtCore.pyqtSignal(str)
    registration_failed_owned = QtCore.pyqtSignal(object, str)

hotkey_error_dispatcher = _HotkeyErrorDispatcher()


class _HotkeyAdmission(QtCore.QObject):
    """Deliver native registration results to the settings editor on the GUI thread."""
    finished = QtCore.pyqtSignal(bool)


def _cancel_pending_hotkey_replacements(owner):
    pending = getattr(owner, '_pending_hotkey_replacements', None)
    if pending:
        candidates = tuple(pending.values())
        pending.clear()
        for candidate in candidates:
            candidate.stop()


def _selection_hotkey(callback):
    """Capture the source HWND when Windows delivers this action's shortcut."""
    callback._capture_hotkey_window = True
    return callback


class HotkeyListenerThread(threading.Thread):
    def __init__(self, hotkey_str, callback, hotkey_id=1):
        super().__init__()
        self.hotkey_str = hotkey_str
        self.callback = callback
        self.hotkey_id = hotkey_id
        self.daemon = True  # поток завершается вместе с основным приложением
        self._stop_event = threading.Event()
        self._registered = False
        self._admission = None
        self._mac_registration = None
        self._double_registration = None
        from double_tap_hotkeys import parse_double_tap
        self._double_tap = parse_double_tap(hotkey_str)
        self.modifiers, self.vk = (0, self._double_tap[1]) if self._double_tap else self.parse_hotkey(self.hotkey_str)
        if self.vk is None:
            print("Неверный формат горячей клавиши.")

    def start_pending(self, callback):
        """Reserve a new binding without allowing it to launch its action yet."""
        self._admission = _HotkeyAdmission()
        self._admission.finished.connect(callback)
        self.start()

    def activate(self):
        self._admission = None

    def _registration_result(self, success):
        admission = self._admission
        if self._stop_event.is_set():
            return
        if admission is not None:
            admission.finished.emit(success)
        elif not success:
            hotkey_error_dispatcher.registration_failed_owned.emit(self._stop_event, self.hotkey_str)

    def start(self):
        if self._double_tap:
            try:
                from double_tap_hotkeys import registry
                self._double_registration = registry().register(
                    self.hotkey_str, self._queue_invoke)
            except Exception:
                logging.exception('Could not register double-tap shortcut')
            self._registration_result(self._double_registration is not None)
            return
        if not platform_support.IS_MAC:
            return super().start()
        try:
            from macos_hotkeys import registry
            self._mac_registration = registry().register(
                self.hotkey_str, self._queue_invoke)
        except Exception:
            logging.exception("Could not register macOS shortcut")
        self._registration_result(self._mac_registration is not None)

    def is_alive(self):
        if self._double_tap:
            return self._double_registration is not None
        if platform_support.IS_MAC:
            return self._mac_registration is not None
        return super().is_alive()

    def join(self, timeout=None):
        if not self._double_tap and not platform_support.IS_MAC:
            return super().join(timeout)

    def stop(self):
        """Остановить поток и отменить регистрацию горячей клавиши."""
        self._stop_event.set()
        self._admission = None
        if self._double_registration is not None:
            from double_tap_hotkeys import registry
            registry().unregister(self._double_registration)
            self._double_registration = None
        if self._mac_registration is not None:
            from macos_hotkeys import registry
            registry().unregister(self._mac_registration)
            self._mac_registration = None
        # A thread-owned Windows hotkey must be unregistered by its listener,
        # not by the GUI thread calling stop(). The short wait in run() wakes
        # within 50 ms and releases it in finally before join() returns.

    def _queue_invoke(self):
        # Also discard a key that arrived during recording, even if Qt focus moves before delivery.
        if (self._admission is not None or self._stop_event.is_set()
                or getattr(hotkey_dispatcher, 'recording_shortcut', False) is True):
            return
        if platform_support.IS_WINDOWS and getattr(self.callback, '_capture_hotkey_window', False) is True:
            # The GUI may consume this event after another application takes focus.
            # A zero HWND must also travel with the event, so it cannot adopt a new window.
            window = _windows_foreground_window()
            hotkey_dispatcher.triggered.emit(lambda: self._invoke(_hotkey_window=window))
        else:
            hotkey_dispatcher.triggered.emit(self._invoke)

    def _invoke(self, **selection_options):
        if self._admission is not None or self._stop_event.is_set():
            return
        if _in_hotkey_editor(QApplication.focusWidget()):
            return  # Focus can also move into the editor before Qt delivers the event.
        self.callback(**selection_options)

    @staticmethod
    def parse_hotkey(hotkey_str):
        if not isinstance(hotkey_str, str) or not hotkey_str.strip():
            return 0, None
        if platform_support.IS_MAC:
            from macos_hotkeys import parse_hotkey
            try:
                return parse_hotkey(hotkey_str)
            except ValueError:
                return 0, None
        modifiers = 0
        vk = None
        main_keys = []
        # Маппинг спецсимволов на виртуальные коды Windows
        special_vk = {
            ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "/": 0xBF, "`": 0xC0,
            "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
            "space": 0x20, "enter": 0x0D, "return": 0x0D, "tab": 0x09,
            "backspace": 0x08, "escape": 0x1B, "esc": 0x1B, "del": 0x2E, "delete": 0x2E,
            "insert": 0x2D, "ins": 0x2D, "home": 0x24, "end": 0x23,
            "pageup": 0x21, "pgup": 0x21, "pagedown": 0x22, "pgdn": 0x22,
            "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
            "printscreen": 0x2C, "print": 0x2C, "pause": 0x13,
            "numlock": 0x90, "capslock": 0x14, "scrolllock": 0x91
        }
        # Маппинг кириллических букв на латинские эквиваленты (для раскладки)
        cyrillic_to_latin = {
            'й': 'q', 'ц': 'w', 'у': 'e', 'к': 'r', 'е': 't', 'н': 'y', 'г': 'u', 'ш': 'i', 'щ': 'o', 'з': 'p',
            'ф': 'a', 'ы': 's', 'в': 'd', 'а': 'f', 'п': 'g', 'р': 'h', 'о': 'j', 'л': 'k', 'д': 'l',
            'я': 'z', 'ч': 'x', 'с': 'c', 'м': 'v', 'и': 'b', 'т': 'n', 'ь': 'm',
            'х': '[', 'ъ': ']', 'ж': ';', 'э': "'", 'б': ',', 'ю': '.', 'ё': '`'
        }
        parts = [part.strip() for part in hotkey_str.split("+")]
        if len(parts) >= 2 and parts[-2:] == ['', '']:
            # QKeySequence.PortableText writes the plus key as e.g. Ctrl++.
            parts = parts[:-2] + ['+']
        for part in parts:
            original = part.strip()
            token = original.lower()
            if len(original) == 1 and len(token) != 1:
                token = original
            # Преобразуем кириллицу в латиницу для раскладко-независимости
            if len(token) == 1 and token in cyrillic_to_latin:
                token = cyrillic_to_latin[token]
                if token in special_vk:
                    main_keys.append(special_vk[token])
                    continue
            if token in ("ctrl", "control"):
                modifiers |= MOD_CONTROL
            elif token == "alt":
                modifiers |= MOD_ALT
            elif token == "shift":
                modifiers |= MOD_SHIFT
            elif token in ("win", "meta", "super"):
                modifiers |= MOD_WIN
            elif token in special_vk and len(token) > 1:
                main_keys.append(special_vk[token])
            elif token.startswith("f") and len(token) > 1 and token[1:].isdigit():
                try:
                    fnum = int(token[1:])
                except ValueError:
                    return modifiers, None
                if not 1 <= fnum <= 24:
                    return modifiers, None
                main_keys.append(0x70 + fnum - 1)  # VK_F1 = 0x70
            elif len(token) == 1:
                ch = token.upper()
                if len(ch) != 1:
                    ch = token
                # ASCII буквы/цифры — VK коды совпадают с ASCII
                if ('A' <= ch <= 'Z') or ('0' <= ch <= '9'):
                    main_keys.append(ord(ch))
                else:
                    # Пытаемся получить VK через WinAPI
                    try:
                        vk_scan = ctypes.windll.user32.VkKeyScanW(ord(ch))
                        if vk_scan != -1 and (vk_scan & 0xFF) != 0xFF:
                            main_keys.append(vk_scan & 0xFF)
                            # Letter labels are conventionally uppercase in
                            # QKeySequence; that case alone must not add Shift.
                            for flag, modifier in ((1, MOD_SHIFT), (2, MOD_CONTROL), (4, MOD_ALT)):
                                if (vk_scan >> 8) & flag and (flag != 1 or not ch.isalpha()):
                                    modifiers |= modifier
                        else:
                            return modifiers, None
                    except Exception:
                        return modifiers, None
            else:
                return modifiers, None
        if len(main_keys) == 0:
            print(f"Ошибка: не выбрана основная клавиша для хоткея: {hotkey_str}")
            return modifiers, None
        if len(main_keys) > 1:
            print(f"Ошибка: Windows поддерживает только одну основную клавишу в хоткее! Выбрано: {main_keys}")
            return modifiers, None
        vk = main_keys[0]
        # Добавляем MOD_NOREPEAT для предотвращения повторных срабатываний
        MOD_NOREPEAT = 0x4000
        modifiers |= MOD_NOREPEAT
        return modifiers, vk

    def run(self):
        if self._stop_event.is_set():
            return
        if self.vk is None:
            print("VK is None, aborting hotkey registration.")
            self._registration_result(False)
            return
        # Повышаем приоритет текущего потока хоткея для меньшей задержки
        try:
            ctypes.windll.kernel32.SetThreadPriority(ctypes.windll.kernel32.GetCurrentThread(), 2)  # THREAD_PRIORITY_HIGHEST
        except Exception:
            pass
        try:
            registered = ctypes.windll.user32.RegisterHotKey(None, self.hotkey_id, self.modifiers, self.vk)
        except OSError:
            logging.exception("Could not register Windows shortcut")
            registered = False
        if not registered:
            print(f"Failed to register hotkey: {self.hotkey_str}")
            self._registration_result(False)
            return
        else:
            print(f"Hotkey registered successfully: {self.hotkey_str}")
            self._registered = True

        msg = wintypes.MSG()
        # Используем MsgWaitForMultipleObjects для эффективного ожидания без busy-wait
        QS_ALLINPUT = 0x04FF

        try:
            self._registration_result(True)
            while not self._stop_event.is_set():
                ctypes.windll.user32.MsgWaitForMultipleObjects(0, None, False, 50, QS_ALLINPUT)
                while not self._stop_event.is_set() and ctypes.windll.user32.PeekMessageW(
                        ctypes.byref(msg), None, 0, 0, 0x0001):  # PM_REMOVE
                    if msg.message == WM_HOTKEY and msg.wParam == self.hotkey_id:
                        self._queue_invoke()
                    ctypes.windll.user32.TranslateMessage(ctypes.byref(msg))
                    ctypes.windll.user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            logging.exception("Hotkey listener stopped unexpectedly: %s", self.hotkey_str)
            if not self._stop_event.is_set():
                hotkey_error_dispatcher.registration_failed_owned.emit(self._stop_event, self.hotkey_str)
        finally:
            if self._registered:
                try:
                    if not ctypes.windll.user32.UnregisterHotKey(None, self.hotkey_id):
                        logging.warning("Could not unregister hotkey: %s", self.hotkey_str)
                except Exception:
                    logging.exception("Could not unregister hotkey: %s", self.hotkey_str)
                finally:
                    self._registered = False

LANGUAGES = {
    code: language_names(code)
    for code in INTERFACE_LANGUAGE_BY_CODE
}

INTERFACE_TEXT = {
    "en": {
        "title": APP_WINDOW_TITLE,
        "select_language": "Select languages for translation",
        "start": "Start",
        "translation_selected": "Selected translation: {src} → {tgt}",
        "settings": "Settings",
        "back": "Back to main",
        "ocr": "OCR",
        "help": "Help",
        "choose_interface_language": "Choose interface language",
        "theme": "Change theme",
        "minimize": "Minimize",
        "tray_open": "Open",
        "tray_exit": "Exit",
        "tray_copy": "Copy Text",
        "tray_translate": "Translate",
        "tray_translate_screen": "Translate Screen",
        "game_translate": "Dynamic translation",
        "tray_game_translate": "Dynamic Translation",
        "input_placeholder": "Enter text to translate",
        "translate_button": "Translate",
        "hotkey_copy": "Copy",
        "hotkey_ocr_translate": "OCR Translate",
        "hotkey_fullscreen": "Fullscreen",
        "hotkey_gaming": "Dynamic",
        "hotkey_selection": "Selection",
        "hotkey_toggle": "Window",
        "hotkey_replace": "Replace",
        "selection_pair_hint": "{hotkey}: {src} → {tgt}",
        "direction_typed": "Typed text",
        "direction_shortcuts": "Shortcuts",
        "direction_hint": "The box above translates the text you type.\nThe shortcuts translate the screen or the selected text, and each\nof them keeps its own direction — change it in the row below.",
        "translator": "Translator",
        "shadow_mode": "Shadow mode",
        "copy": "Copy",
        "google": "Google",
        "close": "Close",
        "got_it": "Got it",
        "no_text_selected": "No text selected",
        "translating": "Translating...",
        "translation_error": "Translation error",
        "selection_replaced": "Selected text replaced",
        "selection_replace_fallback": "Selection changed. Translation copied instead.",
        "installing_language_packages": "Installing language packages…",
        "argos_package_missing_title": "Argos language package required",
        "argos_package_missing_prompt": "The Argos package for {pair} is not installed. Download and install it now?\n\nThe size depends on the language and can be several hundred megabytes.",
        "argos_preparing": "Preparing Argos package {pair}…",
        "argos_downloading": "Downloading Argos package {pair}…",
        "argos_installing": "Installing Argos package {pair}…",
        "argos_canceling": "Canceling Argos package installation…",
        "argos_install_cancelled": "Argos package installation was canceled.",
        "install_argos_packages_hint": "Install the required Argos direction in Settings → {path}."
    },
    "ru": {
        "title": APP_WINDOW_TITLE,
        "select_language": "Выберите языки перевода",
        "start": "Старт",
        "translation_selected": "Выбран перевод: {src} → {tgt}",
        "settings": "Настройки",
        "back": "На главный экран",
        "ocr": "OCR",
        "help": "Помощь",
        "choose_interface_language": "Выбрать язык интерфейса",
        "theme": "Сменить тему",
        "minimize": "Свернуть",
        "tray_open": "Открыть",
        "tray_exit": "Закрыть программу",
        "tray_copy": "Копировать текст",
        "tray_translate": "Перевести",
        "tray_translate_screen": "Перевести экран",
        "game_translate": "Динамический перевод",
        "tray_game_translate": "Динамический перевод",
        "input_placeholder": "Введите текст для перевода",
        "translate_button": "Перевести",
        "hotkey_copy": "Копир.",
        "hotkey_ocr_translate": "OCR перевод",
        "hotkey_fullscreen": "Экран",
        "hotkey_gaming": "Динамич.",
        "hotkey_selection": "Выделение",
        "hotkey_toggle": "Окно",
        "hotkey_replace": "Замена",
        "selection_pair_hint": "{hotkey}: {src} → {tgt}",
        "direction_typed": "Текст в поле",
        "direction_shortcuts": "Клавиши",
        "direction_hint": "Поле выше переводит текст, который вы вводите.\nГорячие клавиши переводят экран или выделенный текст, и у каждой\nсвоё направление — измените его в строке ниже.",
        "translator": "Переводчик",
        "shadow_mode": "Режим тени",
        "copy": "Копировать",
        "google": "Гугл",
        "close": "Закрыть",
        "got_it": "Понятно",
        "no_text_selected": "Текст не выделен",
        "translating": "Переводим...",
        "translation_error": "Ошибка перевода",
        "selection_replaced": "Выделенный текст заменён",
        "selection_replace_fallback": "Выделение изменилось. Перевод скопирован в буфер.",
        "installing_language_packages": "Установка языковых пакетов…",
        "argos_package_missing_title": "Нужен языковой пакет Argos",
        "argos_package_missing_prompt": "Пакет Argos для направления {pair} не установлен. Скачать и установить его сейчас?\n\nРазмер зависит от языка и может составлять несколько сотен мегабайт.",
        "argos_preparing": "Подготовка пакета Argos {pair}…",
        "argos_downloading": "Загрузка пакета Argos {pair}…",
        "argos_installing": "Установка пакета Argos {pair}…",
        "argos_canceling": "Отмена установки пакета Argos…",
        "argos_install_cancelled": "Установка пакета Argos отменена.",
        "install_argos_packages_hint": "Установите языковую пару в разделе «Настройки → {path}»."
    },
    "es": {
        "title": APP_WINDOW_TITLE,
        "select_language": "Selecciona idiomas",
        "start": "Iniciar",
        "translation_selected": "Traducción: {src} → {tgt}",
        "settings": "Ajustes",
        "back": "Volver al inicio",
        "ocr": "OCR",
        "help": "Ayuda",
        "choose_interface_language": "Elegir idioma de la interfaz",
        "theme": "Cambiar tema",
        "minimize": "Minimizar",
        "tray_open": "Abrir",
        "tray_exit": "Salir",
        "tray_copy": "Copiar texto",
        "tray_translate": "Traducir",
        "tray_translate_screen": "Traducir pantalla",
        "game_translate": "Traducción dinámica",
        "tray_game_translate": "Traducción dinámica",
        "input_placeholder": "Escribe texto para traducir",
        "translate_button": "Traducir",
        "hotkey_copy": "Copiar",
        "hotkey_ocr_translate": "OCR traducir",
        "hotkey_fullscreen": "Pantalla",
        "hotkey_gaming": "Dinámico",
        "hotkey_selection": "Selección",
        "hotkey_toggle": "Ventana",
        "hotkey_replace": "Reemplazar",
        "selection_pair_hint": "{hotkey}: {src} → {tgt}",
        "direction_typed": "Texto escrito",
        "direction_shortcuts": "Atajos",
        "direction_hint": "El campo de arriba traduce el texto que escribes.\nLos atajos traducen la pantalla o el texto seleccionado, y cada uno\nguarda su propia dirección: cámbiala en la fila de abajo.",
        "translator": "Traductor",
        "shadow_mode": "Modo sombra",
        "copy": "Copiar",
        "google": "Google",
        "close": "Cerrar",
        "got_it": "Entendido",
        "no_text_selected": "No hay texto seleccionado",
        "translating": "Traduciendo...",
        "translation_error": "Error de traducción",
        "selection_replaced": "Texto seleccionado reemplazado",
        "selection_replace_fallback": "La selección cambió. La traducción se copió al portapapeles.",
        "installing_language_packages": "Instalando paquetes de idioma…",
        "argos_package_missing_title": "Se necesita el paquete de idioma de Argos",
        "argos_package_missing_prompt": "El paquete de Argos para {pair} no está instalado. ¿Descargarlo e instalarlo ahora?\n\nEl tamaño depende del idioma y puede ser de varios cientos de megabytes.",
        "argos_preparing": "Preparando el paquete de Argos {pair}…",
        "argos_downloading": "Descargando el paquete de Argos {pair}…",
        "argos_installing": "Instalando el paquete de Argos {pair}…",
        "argos_canceling": "Cancelando la instalación del paquete de Argos…",
        "argos_install_cancelled": "Se canceló la instalación del paquete de Argos.",
        "install_argos_packages_hint": "Instala la dirección Argos necesaria en Ajustes → {path}."
    },
    "de": {
        "title": APP_WINDOW_TITLE,
        "select_language": "Sprachen wählen",
        "start": "Start",
        "translation_selected": "Übersetzung: {src} → {tgt}",
        "settings": "Einstellungen",
        "back": "Zur Startseite",
        "ocr": "OCR",
        "help": "Hilfe",
        "choose_interface_language": "Sprache der Oberfläche wählen",
        "theme": "Design ändern",
        "minimize": "Minimieren",
        "tray_open": "Öffnen",
        "tray_exit": "Beenden",
        "tray_copy": "Text kopieren",
        "tray_translate": "Übersetzen",
        "tray_translate_screen": "Bildschirm übersetzen",
        "game_translate": "Dynamische Übersetzung",
        "tray_game_translate": "Dynamische Übersetzung",
        "input_placeholder": "Text zum Übersetzen eingeben",
        "translate_button": "Übersetzen",
        "hotkey_copy": "Kopie",
        "hotkey_ocr_translate": "OCR Übers.",
        "hotkey_fullscreen": "Bildschirm",
        "hotkey_gaming": "Dynamisch",
        "hotkey_selection": "Auswahl",
        "hotkey_toggle": "Fenster",
        "hotkey_replace": "Ersetzen",
        "selection_pair_hint": "{hotkey}: {src} → {tgt}",
        "direction_typed": "Eingabetext",
        "direction_shortcuts": "Kürzel",
        "direction_hint": "Das Feld oben übersetzt den Text, den Sie eingeben.\nDie Kürzel übersetzen den Bildschirm oder den markierten Text, und\njedes behält seine eigene Richtung — änderbar in der Zeile unten.",
        "translator": "Übersetzer",
        "shadow_mode": "Schattenmodus",
        "copy": "Kopieren",
        "google": "Google",
        "close": "Schließen",
        "got_it": "Verstanden",
        "no_text_selected": "Kein Text ausgewählt",
        "translating": "Übersetze...",
        "translation_error": "Übersetzungsfehler",
        "selection_replaced": "Markierter Text wurde ersetzt",
        "selection_replace_fallback": "Die Auswahl hat sich geändert. Die Übersetzung wurde kopiert.",
        "installing_language_packages": "Sprachpakete werden installiert…",
        "argos_package_missing_title": "Argos-Sprachpaket erforderlich",
        "argos_package_missing_prompt": "Das Argos-Paket für {pair} ist nicht installiert. Jetzt herunterladen und installieren?\n\nDie Größe hängt von der Sprache ab und kann mehrere hundert Megabyte betragen.",
        "argos_preparing": "Argos-Paket {pair} wird vorbereitet…",
        "argos_downloading": "Argos-Paket {pair} wird heruntergeladen…",
        "argos_installing": "Argos-Paket {pair} wird installiert…",
        "argos_canceling": "Installation des Argos-Pakets wird abgebrochen…",
        "argos_install_cancelled": "Die Installation des Argos-Pakets wurde abgebrochen.",
        "install_argos_packages_hint": "Installiere die benötigte Argos-Richtung unter Einstellungen → {path}."
    },
    "fr": {
        "title": APP_WINDOW_TITLE,
        "select_language": "Choisir les langues",
        "start": "Démarrer",
        "translation_selected": "Traduction : {src} → {tgt}",
        "settings": "Réglages",
        "back": "Retour à l’accueil",
        "ocr": "OCR",
        "help": "Aide",
        "choose_interface_language": "Choisir la langue de l'interface",
        "theme": "Changer de thème",
        "minimize": "Réduire",
        "tray_open": "Ouvrir",
        "tray_exit": "Quitter",
        "tray_copy": "Copier le texte",
        "tray_translate": "Traduire",
        "tray_translate_screen": "Traduire l'écran",
        "game_translate": "Traduction dynamique",
        "tray_game_translate": "Traduction dynamique",
        "input_placeholder": "Saisir le texte à traduire",
        "translate_button": "Traduire",
        "hotkey_copy": "Copier",
        "hotkey_ocr_translate": "OCR traduire",
        "hotkey_fullscreen": "Écran",
        "hotkey_gaming": "Dynamique",
        "hotkey_selection": "Sélection",
        "hotkey_toggle": "Fenêtre",
        "hotkey_replace": "Remplacer",
        "selection_pair_hint": "{hotkey}: {src} → {tgt}",
        "direction_typed": "Texte saisi",
        "direction_shortcuts": "Raccourcis",
        "direction_hint": "Le champ ci-dessus traduit le texte que vous saisissez.\nLes raccourcis traduisent l'écran ou le texte sélectionné, et chacun\ngarde sa propre direction — modifiable dans la ligne ci-dessous.",
        "translator": "Traducteur",
        "shadow_mode": "Mode ombre",
        "copy": "Copier",
        "google": "Google",
        "close": "Fermer",
        "got_it": "Compris",
        "no_text_selected": "Aucun texte sélectionné",
        "translating": "Traduction...",
        "translation_error": "Erreur de traduction",
        "selection_replaced": "Texte sélectionné remplacé",
        "selection_replace_fallback": "La sélection a changé. La traduction a été copiée.",
        "installing_language_packages": "Installation des modules de langue…",
        "argos_package_missing_title": "Module linguistique Argos requis",
        "argos_package_missing_prompt": "Le module Argos pour {pair} n’est pas installé. Le télécharger et l’installer maintenant ?\n\nSa taille dépend de la langue et peut atteindre plusieurs centaines de mégaoctets.",
        "argos_preparing": "Préparation du module Argos {pair}…",
        "argos_downloading": "Téléchargement du module Argos {pair}…",
        "argos_installing": "Installation du module Argos {pair}…",
        "argos_canceling": "Annulation de l’installation du module Argos…",
        "argos_install_cancelled": "L’installation du module Argos a été annulée.",
        "install_argos_packages_hint": "Installez la direction Argos requise dans Réglages → {path}."
    },
    "zh": {
        "title": APP_WINDOW_TITLE,
        "select_language": "选择翻译语言",
        "start": "开始",
        "translation_selected": "已选翻译：{src} → {tgt}",
        "settings": "设置",
        "back": "返回主页",
        "ocr": "OCR",
        "help": "帮助",
        "choose_interface_language": "选择界面语言",
        "theme": "切换主题",
        "minimize": "最小化",
        "tray_open": "打开",
        "tray_exit": "退出",
        "tray_copy": "复制文本",
        "tray_translate": "翻译",
        "tray_translate_screen": "翻译屏幕",
        "game_translate": "动态翻译",
        "tray_game_translate": "动态翻译",
        "input_placeholder": "输入要翻译的文本",
        "translate_button": "翻译",
        "hotkey_copy": "复制",
        "hotkey_ocr_translate": "OCR 翻译",
        "hotkey_fullscreen": "全屏",
        "hotkey_gaming": "动态",
        "hotkey_selection": "选区",
        "hotkey_toggle": "窗口",
        "hotkey_replace": "替换",
        "selection_pair_hint": "{hotkey}: {src} → {tgt}",
        "direction_typed": "输入的文本",
        "direction_shortcuts": "快捷键",
        "direction_hint": "上面的输入框翻译你键入的文本。\n快捷键翻译屏幕或选中的文本，每个快捷键都有自己的方向——\n可在下面一行修改。",
        "translator": "翻译器",
        "shadow_mode": "阴影模式",
        "copy": "复制",
        "google": "Google",
        "close": "关闭",
        "got_it": "知道了",
        "no_text_selected": "未选择文本",
        "translating": "正在翻译...",
        "translation_error": "翻译错误",
        "selection_replaced": "已替换所选文本",
        "selection_replace_fallback": "所选内容已改变，译文已改为复制到剪贴板。",
        "installing_language_packages": "正在安装语言包…",
        "argos_package_missing_title": "需要 Argos 语言包",
        "argos_package_missing_prompt": "尚未安装 {pair} 的 Argos 语言包。是否立即下载并安装？\n\n大小取决于语言，可能达到数百 MB。",
        "argos_preparing": "正在准备 Argos 语言包 {pair}…",
        "argos_downloading": "正在下载 Argos 语言包 {pair}…",
        "argos_installing": "正在安装 Argos 语言包 {pair}…",
        "argos_canceling": "正在取消 Argos 语言包安装…",
        "argos_install_cancelled": "Argos 语言包安装已取消。",
        "install_argos_packages_hint": "请在设置 → {path} 中安装所需的翻译方向。"
    },
    'pt': {'title': "Click'n'Translate",
     'select_language': 'Selecione os idiomas para tradução',
     'start': 'Iniciar',
     'translation_selected': 'Tradução selecionada: {src} → {tgt}',
     'settings': 'Configurações',
     'back': 'Voltar ao início',
     'ocr': 'OCR',
     'help': 'Ajuda',
     'choose_interface_language': 'Escolha o idioma da interface',
     'theme': 'Alterar tema',
     'minimize': 'Minimizar',
     'tray_open': 'Abrir',
     'tray_exit': 'Sair',
     'tray_copy': 'Copiar texto',
     'tray_translate': 'Traduzir',
     'tray_translate_screen': 'Traduzir tela',
     'game_translate': 'Tradução dinâmica',
     'tray_game_translate': 'Tradução Dinâmica',
     'input_placeholder': 'Digite o texto para traduzir',
     'translate_button': 'Traduzir',
     'hotkey_copy': 'Copiar',
     'hotkey_ocr_translate': 'Traduzir área',
     'hotkey_fullscreen': 'Tela cheia',
     'hotkey_gaming': 'Dinâmico',
     'hotkey_selection': 'Seleção',
     'hotkey_toggle': 'Janela',
     'hotkey_replace': 'Substituir',
     'selection_pair_hint': '{hotkey}: {src} → {tgt}',
     'direction_typed': 'Texto digitado',
     'direction_shortcuts': 'Atalhos',
     'direction_hint': 'A caixa acima traduz o texto digitado.\n'
                       'Os atalhos traduzem a tela ou o texto selecionado. Cada modo\n'
                       'tem seu próprio par de idiomas, configurável na linha abaixo.',
     'translator': 'Tradutor',
     'shadow_mode': 'Modo sombra',
     'copy': 'Copiar',
     'google': 'Google',
     'close': 'Fechar',
     'got_it': 'Entendi',
     'no_text_selected': 'Nenhum texto selecionado',
     'translating': 'Traduzindo...',
     'translation_error': 'Erro de tradução',
     'selection_replaced': 'Texto selecionado substituído',
     'selection_replace_fallback': 'A seleção mudou. A tradução foi copiada.',
     'installing_language_packages': 'Instalando pacotes de idiomas…',
     'argos_package_missing_title': 'Pacote de idiomasArgos necessário',
     'argos_package_missing_prompt': 'O pacote Argos para {pair} não está instalado. Baixe e instale '
                                     'agora?\n'
                                     '\n'
                                     'O tamanho depende do idioma e pode ser de várias centenas de '
                                     'megabytes.',
     'argos_preparing': 'Preparando pacote Argos {pair}…',
     'argos_downloading': 'Baixando o pacote Argos {pair}…',
     'argos_installing': 'Instalando o pacote Argos {pair}…',
     'argos_canceling': 'Cancelando a instalação do pacote Argos …',
     'argos_install_cancelled': 'A instalação do pacoteArgos foi cancelada.',
     'install_argos_packages_hint': 'Instale o par de idiomas do Argos em Configurações → {path}.'},
    'it': {'title': "Click'n'Translate",
     'select_language': 'Seleziona le lingue per la traduzione',
     'start': 'Avvia',
     'translation_selected': 'Traduzione selezionata: {src} → {tgt}',
     'settings': 'Impostazioni',
     'back': 'Torna alla schermata principale',
     'ocr': 'OCR',
     'help': 'Aiuto',
     'choose_interface_language': "Scegli la lingua dell'interfaccia",
     'theme': 'Cambia tema',
     'minimize': 'Riduci a icona',
     'tray_open': 'Apri',
     'tray_exit': 'Esci',
     'tray_copy': 'Copia testo',
     'tray_translate': 'Traduci',
     'tray_translate_screen': 'Traduci schermo',
     'game_translate': 'Traduzione dinamica',
     'tray_game_translate': 'Traduzione dinamica',
     'input_placeholder': 'Inserisci il testo da tradurre',
     'translate_button': 'Traduci',
     'hotkey_copy': 'Copia',
     'hotkey_ocr_translate': 'Traduci area',
     'hotkey_fullscreen': 'Schermo intero',
     'hotkey_gaming': 'Dinamico',
     'hotkey_selection': 'Selezione',
     'hotkey_toggle': 'Finestra',
     'hotkey_replace': 'Sostituisci',
     'selection_pair_hint': '{hotkey}: {src} → {tgt}',
     'direction_typed': 'Testo digitato',
     'direction_shortcuts': 'Scorciatoie',
     'direction_hint': 'La casella sopra traduce il testo digitato.\n'
                       'Le scorciatoie traducono lo schermo o il testo selezionato. Ogni modalità\n'
                       'ha una propria coppia di lingue, modificabile nella riga sotto.',
     'translator': 'Traduttore',
     'shadow_mode': 'Modalità ombra',
     'copy': 'Copia',
     'google': 'Google',
     'close': 'Chiudi',
     'got_it': 'Capito',
     'no_text_selected': 'Nessun testo selezionato',
     'translating': 'Traduzione...',
     'translation_error': 'Errore di traduzione',
     'selection_replaced': 'Il testo selezionato è stato sostituito',
     'selection_replace_fallback': 'La selezione è cambiata. La traduzione è stata copiata.',
     'installing_language_packages': 'Installazione dei pacchetti lingua…',
     'argos_package_missing_title': 'È richiesto il pacchetto linguisticoArgos',
     'argos_package_missing_prompt': 'Il pacchetto Argos per {pair} non è installato. Scaricarlo e '
                                     'installarlo adesso?\n'
                                     '\n'
                                     'La dimensione dipende dalla lingua e può essere di diverse '
                                     'centinaia di megabyte.',
     'argos_preparing': 'Preparazione del pacchetto Argos {pair}…',
     'argos_downloading': 'Download del pacchetto Argos {pair}…',
     'argos_installing': 'Installazione del pacchetto Argos {pair}…',
     'argos_canceling': "Annullamento dell'installazione del pacchetto Argos …",
     'argos_install_cancelled': "L'installazione del pacchettoArgos è stata annullata.",
     'install_argos_packages_hint': 'Installa la coppia di lingue Argos in Impostazioni → {path}.'},

    'ar': {'title': "Click'n'Translate",
     'select_language': 'اختر لغات الترجمة',
     'start': 'ابدأ',
     'translation_selected': 'الترجمة المختارة: {src} ← {tgt}',
     'settings': 'الإعدادات',
     'back': 'العودة للرئيسية',
     'ocr': 'OCR',
     'help': 'المساعدة',
     'choose_interface_language': 'اختر لغة الواجهة',
     'theme': 'تغيير المظهر',
     'minimize': 'تصغير',
     'tray_open': 'فتح',
     'tray_exit': 'خروج',
     'tray_copy': 'نسخ النص',
     'tray_translate': 'ترجمة',
     'tray_translate_screen': 'ترجمة الشاشة',
     'game_translate': 'الترجمة المستمرة',
     'tray_game_translate': 'الترجمة المستمرة',
     'input_placeholder': 'أدخل النص للترجمة',
     'translate_button': 'ترجمة',
     'hotkey_copy': 'نسخ',
     'hotkey_ocr_translate': 'ترجمة منطقة',
     'hotkey_fullscreen': 'الشاشة كاملة',
     'hotkey_gaming': 'مستمر',
     'hotkey_selection': 'التحديد',
     'hotkey_toggle': 'النافذة',
     'hotkey_replace': 'الاستبدال',
     'selection_pair_hint': '{hotkey}: {src} ← {tgt}',
     'direction_typed': 'النص المُدخل',
     'direction_shortcuts': 'الاختصارات',
     'direction_hint': 'يترجم الحقل أعلاه النص الذي تكتبه.\n'
                       'وتترجم الاختصارات الشاشة أو النص المحدد، ولكل منها\n'
                       'لغتا ترجمة مستقلتان يمكنك تغييرهما في الصف أدناه.',
     'translator': 'المترجم',
     'shadow_mode': 'الوضع المصغر',
     'copy': 'نسخ',
     'google': 'Google',
     'close': 'إغلاق',
     'got_it': 'فهمت',
     'no_text_selected': 'لم يُحدد أي نص',
     'translating': 'جارٍ الترجمة...',
     'translation_error': 'خطأ في الترجمة',
     'selection_replaced': 'استُبدل النص المحدد',
     'selection_replace_fallback': 'تغيّر التحديد، لذا نُسخت الترجمة بدلًا من استبداله.',
     'installing_language_packages': 'جارٍ تثبيت حزم اللغات…',
     'argos_package_missing_title': 'يلزم تثبيت حزمة لغة Argos',
     'argos_package_missing_prompt': 'حزمة Argos للاتجاه {pair} غير مثبتة. هل تريد تنزيلها وتثبيتها '
                                     'الآن؟\n'
                                     '\n'
                                     'يعتمد الحجم على اللغة وقد يبلغ عدة مئات من الميغابايت.',
     'argos_preparing': 'جارٍ تجهيز حزمة Argos للاتجاه {pair}…',
     'argos_downloading': 'جارٍ تنزيل حزمة Argos للاتجاه {pair}…',
     'argos_installing': 'جارٍ تثبيت حزمة Argos للاتجاه {pair}…',
     'argos_canceling': 'جارٍ إلغاء تثبيت حزمة Argos…',
     'argos_install_cancelled': 'أُلغي تثبيت حزمة Argos.',
     'install_argos_packages_hint': 'ثبّت اتجاه Argos المطلوب من الإعدادات ← {path}.'},

    'tr': {'title': "Click'n'Translate",
     'select_language': 'Çeviri dillerini seçin',
     'start': 'Başlat',
     'translation_selected': 'Seçili çeviri: {src} → {tgt}',
     'settings': 'Ayarlar',
     'back': 'Ana ekrana dön',
     'ocr': 'OCR',
     'help': 'Yardım',
     'choose_interface_language': 'Arayüz dilini seçin',
     'theme': 'Temayı değiştir',
     'minimize': 'Simge durumuna küçült',
     'tray_open': 'Aç',
     'tray_exit': 'Çıkış',
     'tray_copy': 'Metni kopyala',
     'tray_translate': 'Çevir',
     'tray_translate_screen': 'Ekranı çevir',
     'game_translate': 'Dinamik çeviri',
     'tray_game_translate': 'Dinamik çeviri',
     'input_placeholder': 'Çevrilecek metni girin',
     'translate_button': 'Çevir',
     'hotkey_copy': 'Kopyala',
     'hotkey_ocr_translate': 'OCR çevirisi',
     'hotkey_fullscreen': 'Tam ekran',
     'hotkey_gaming': 'Dinamik',
     'hotkey_selection': 'Seçim',
     'hotkey_toggle': 'Pencere',
     'hotkey_replace': 'Değiştir',
     'selection_pair_hint': '{hotkey}: {src} → {tgt}',
     'direction_typed': 'Yazılan metin',
     'direction_shortcuts': 'Kısayollar',
     'direction_hint': 'Yukarıdaki kutu yazdığınız metni çevirir.\n'
                       'Kısayollar ekranı veya seçili metni çevirir ve her biri kendi\n'
                       'çeviri yönünü saklar — aşağıdaki satırdan değiştirebilirsiniz.',
     'translator': 'Çevirmen',
     'shadow_mode': 'Gölge modu',
     'copy': 'Kopyala',
     'google': 'Google',
     'close': 'Kapat',
     'got_it': 'Anladım',
     'no_text_selected': 'Metin seçilmedi',
     'translating': 'Çevriliyor...',
     'translation_error': 'Çeviri hatası',
     'selection_replaced': 'Seçili metin değiştirildi',
     'selection_replace_fallback': 'Seçim değişti. Çeviri bunun yerine kopyalandı.',
     'installing_language_packages': 'Dil paketleri kuruluyor…',
     'argos_package_missing_title': 'Argos dil paketi gerekli',
     'argos_package_missing_prompt': '{pair} için Argos paketi kurulu değil. Şimdi indirilip kurulsun '
                                     'mu?\n'
                                     '\n'
                                     'Boyutu dile bağlıdır ve birkaç yüz megabayt olabilir.',
     'argos_preparing': 'Argos paketi {pair} hazırlanıyor…',
     'argos_downloading': 'Argos paketi {pair} indiriliyor…',
     'argos_installing': 'Argos paketi {pair} kuruluyor…',
     'argos_canceling': 'Argos paketinin kurulumu iptal ediliyor…',
     'argos_install_cancelled': 'Argos paketinin kurulumu iptal edildi.',
     'install_argos_packages_hint': 'Gerekli Argos yönünü Ayarlar → {path} bölümünden kurun.'},
    'hi': {'title': "Click'n'Translate",
     'select_language': 'अनुवाद की भाषाएँ चुनें',
     'start': 'शुरू करें',
     'translation_selected': 'चुना गया अनुवाद: {src} → {tgt}',
     'settings': 'सेटिंग्स',
     'back': 'मुख्य स्क्रीन पर लौटें',
     'ocr': 'OCR',
     'help': 'सहायता',
     'choose_interface_language': 'इंटरफ़ेस की भाषा चुनें',
     'theme': 'थीम बदलें',
     'minimize': 'छोटा करें',
     'tray_open': 'खोलें',
     'tray_exit': 'बाहर निकलें',
     'tray_copy': 'टेक्स्ट कॉपी करें',
     'tray_translate': 'अनुवाद करें',
     'tray_translate_screen': 'स्क्रीन का अनुवाद करें',
     'game_translate': 'गतिशील अनुवाद',
     'tray_game_translate': 'गतिशील अनुवाद',
     'input_placeholder': 'अनुवाद के लिए टेक्स्ट लिखें',
     'translate_button': 'अनुवाद करें',
     'hotkey_copy': 'कॉपी करें',
     'hotkey_ocr_translate': 'OCR अनुवाद',
     'hotkey_fullscreen': 'पूरी स्क्रीन',
     'hotkey_gaming': 'गतिशील',
     'hotkey_selection': 'चयन',
     'hotkey_toggle': 'विंडो',
     'hotkey_replace': 'बदलें',
     'selection_pair_hint': '{hotkey}: {src} → {tgt}',
     'direction_typed': 'लिखा गया टेक्स्ट',
     'direction_shortcuts': 'शॉर्टकट',
     'direction_hint': 'ऊपर का बॉक्स आपके लिखे टेक्स्ट का अनुवाद करता है।\n'
                       'शॉर्टकट स्क्रीन या चुने हुए टेक्स्ट का अनुवाद करते हैं। हर शॉर्टकट\n'
                       'अपनी भाषा जोड़ी रखता है — नीचे की पंक्ति में बदलें।',
     'translator': 'अनुवादक',
     'shadow_mode': 'छाया मोड',
     'copy': 'कॉपी करें',
     'google': 'Google',
     'close': 'बंद करें',
     'got_it': 'समझ गया',
     'no_text_selected': 'कोई टेक्स्ट नहीं चुना गया',
     'translating': 'अनुवाद हो रहा है...',
     'translation_error': 'अनुवाद में त्रुटि',
     'selection_replaced': 'चुना गया टेक्स्ट बदल दिया गया',
     'selection_replace_fallback': 'चयन बदल गया। अनुवाद कॉपी कर दिया गया।',
     'installing_language_packages': 'भाषा पैकेज इंस्टॉल हो रहे हैं…',
     'argos_package_missing_title': 'Argos भाषा पैकेज चाहिए',
     'argos_package_missing_prompt': '{pair} के लिए Argos पैकेज इंस्टॉल नहीं है। अभी डाउनलोड करके '
                                     'इंस्टॉल करें?\n'
                                     '\n'
                                     'आकार भाषा पर निर्भर करता है और कई सौ मेगाबाइट हो सकता है।',
     'argos_preparing': 'Argos पैकेज {pair} तैयार हो रहा है…',
     'argos_downloading': 'Argos पैकेज {pair} डाउनलोड हो रहा है…',
     'argos_installing': 'Argos पैकेज {pair} इंस्टॉल हो रहा है…',
     'argos_canceling': 'Argos पैकेज का इंस्टॉलेशन रद्द हो रहा है…',
     'argos_install_cancelled': 'Argos पैकेज का इंस्टॉलेशन रद्द कर दिया गया।',
     'install_argos_packages_hint': 'सेटिंग्स → {path} में ज़रूरी भाषा जोड़ी इंस्टॉल करें।'},
    'id': {'title': "Click'n'Translate",
     'select_language': 'Pilih bahasa terjemahan',
     'start': 'Mulai',
     'translation_selected': 'Terjemahan pilihan: {src} → {tgt}',
     'settings': 'Pengaturan',
     'back': 'Kembali ke beranda',
     'ocr': 'OCR',
     'help': 'Bantuan',
     'choose_interface_language': 'Pilih bahasa antarmuka',
     'theme': 'Ganti tema',
     'minimize': 'Minimalkan',
     'tray_open': 'Buka',
     'tray_exit': 'Keluar',
     'tray_copy': 'Salin teks',
     'tray_translate': 'Terjemahkan',
     'tray_translate_screen': 'Terjemahkan layar',
     'game_translate': 'Terjemahan dinamis',
     'tray_game_translate': 'Terjemahan dinamis',
     'input_placeholder': 'Masukkan teks yang akan diterjemahkan',
     'translate_button': 'Terjemahkan',
     'hotkey_copy': 'Salin',
     'hotkey_ocr_translate': 'Terjemahan OCR',
     'hotkey_fullscreen': 'Layar penuh',
     'hotkey_gaming': 'Dinamis',
     'hotkey_selection': 'Pilihan',
     'hotkey_toggle': 'Jendela',
     'hotkey_replace': 'Ganti',
     'selection_pair_hint': '{hotkey}: {src} → {tgt}',
     'direction_typed': 'Teks ketikan',
     'direction_shortcuts': 'Pintasan',
     'direction_hint': 'Kotak di atas menerjemahkan teks yang Anda ketik.\n'
                       'Pintasan menerjemahkan layar atau teks pilihan. Masing-masing\n'
                       'menyimpan arah bahasanya sendiri — ubah di baris bawah.',
     'translator': 'Penerjemah',
     'shadow_mode': 'Mode bayangan',
     'copy': 'Salin',
     'google': 'Google',
     'close': 'Tutup',
     'got_it': 'Mengerti',
     'no_text_selected': 'Tidak ada teks yang dipilih',
     'translating': 'Menerjemahkan...',
     'translation_error': 'Kesalahan terjemahan',
     'selection_replaced': 'Teks pilihan telah diganti',
     'selection_replace_fallback': 'Pilihan berubah. Terjemahan disalin sebagai gantinya.',
     'installing_language_packages': 'Memasang paket bahasa…',
     'argos_package_missing_title': 'Paket bahasa Argos diperlukan',
     'argos_package_missing_prompt': 'Paket Argos untuk {pair} belum terpasang. Unduh dan pasang '
                                     'sekarang?\n'
                                     '\n'
                                     'Ukurannya bergantung pada bahasa dan bisa mencapai beberapa '
                                     'ratus megabita.',
     'argos_preparing': 'Menyiapkan paket Argos {pair}…',
     'argos_downloading': 'Mengunduh paket Argos {pair}…',
     'argos_installing': 'Memasang paket Argos {pair}…',
     'argos_canceling': 'Membatalkan pemasangan paket Argos…',
     'argos_install_cancelled': 'Pemasangan paket Argos dibatalkan.',
     'install_argos_packages_hint': 'Pasang arah Argos yang diperlukan di Pengaturan → {path}.'},
}


def ui_text(lang, key):
    text = INTERFACE_TEXT.get(lang, INTERFACE_TEXT["en"]).get(key, INTERFACE_TEXT["en"].get(key, key))
    if key == 'install_argos_packages_hint':
        from settings_window import language_manager_text
        return text.format(path=engine_path(lang, language_manager_text(lang, 'translation_section'), 'Argos'))
    return text


HOTKEY_ERROR_TEXT = {
    "en": {"title": "Hotkey unavailable", "message": "Failed to register <b>{hotkey}</b>.<br><br>Another application or the system already owns this global combination.<br><br>Choose a different combination in settings."},
    "ru": {"title": "Горячая клавиша недоступна", "message": "Не удалось зарегистрировать <b>{hotkey}</b>.<br><br>Это глобальное сочетание уже занято другой программой или системой.<br><br>Выберите другое сочетание в настройках."},
    "es": {"title": "Atajo no disponible", "message": "No se pudo registrar <b>{hotkey}</b>.<br><br>Otra aplicación o el sistema ya usan esta combinación global.<br><br>Elige otra combinación en los ajustes."},
    "de": {"title": "Tastenkürzel nicht verfügbar", "message": "<b>{hotkey}</b> konnte nicht registriert werden.<br><br>Diese globale Kombination wird bereits von einer anderen App oder dem System verwendet.<br><br>Wähle in den Einstellungen eine andere Kombination."},
    "fr": {"title": "Raccourci indisponible", "message": "Impossible d’enregistrer <b>{hotkey}</b>.<br><br>Cette combinaison globale est déjà utilisée par une autre application ou par le système.<br><br>Choisissez une autre combinaison dans les réglages."},
    "zh": {"title": "快捷键不可用", "message": "无法注册 <b>{hotkey}</b>。<br><br>该全局组合键已被其他应用或系统占用。<br><br>请在设置中选择其他组合键。"},

    'pt': {'title': 'Atalho indisponível',
     'message': 'Falha ao registrar <b>{hotkey}</b>.<br><br>Outra aplicação ou sistema já possui esta '
                'combinação global.<br><br>Escolha uma combinação diferente nas configurações.'},
    'it': {'title': 'Scorciatoia non disponibile',
     'message': "Impossibile registrare <b>{hotkey}</b>.<br><br>Un'altra applicazione o il sistema "
                'possiede già questa combinazione globale.<br><br>Scegli una combinazione diversa '
                'nelle impostazioni.'},

    'ar': {'title': 'الاختصار غير متاح',
     'message': 'تعذّر تسجيل الاختصار <b>{hotkey}</b>.<br><br>هذا الاختصار العام مستخدم بالفعل في '
                'تطبيق آخر أو في النظام.<br><br>اختر اختصارًا آخر من الإعدادات.'},

    'tr': {'title': 'Kısayol kullanılamıyor',
     'message': '<b>{hotkey}</b> kaydedilemedi.<br><br>Bu genel kısayolu başka bir uygulama veya '
                'sistem kullanıyor.<br><br>Ayarlardan farklı bir tuş birleşimi seçin.'},
    'hi': {'title': 'शॉर्टकट उपलब्ध नहीं है',
     'message': '<b>{hotkey}</b> पंजीकृत नहीं हो सका।<br><br>यह वैश्विक शॉर्टकट किसी दूसरे ऐप या '
                'सिस्टम द्वारा उपयोग में है।<br><br>सेटिंग्स में दूसरी कुंजी जोड़ी चुनें।'},
    'id': {'title': 'Pintasan tidak tersedia',
     'message': 'Gagal mendaftarkan <b>{hotkey}</b>.<br><br>Kombinasi global ini sudah digunakan '
                'aplikasi lain atau sistem.<br><br>Pilih kombinasi lain di pengaturan.'},
}


def hotkey_error_text(lang, key, **values):
    texts = HOTKEY_ERROR_TEXT.get(lang, HOTKEY_ERROR_TEXT["en"])
    return texts.get(key, HOTKEY_ERROR_TEXT["en"].get(key, key)).format(**values)


DOCUMENT_TEXT = {
    "en": {
        "title": "Document translation",
        "main_file_tooltip": "Enter translates  ·  Shift+Enter starts a new line\n.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\nDrop a file here, press Ctrl+O, or right-click the main window.",
        "main_file_hint": "Drop a document here or right-click",
        "attach_file": "Attach file",
        "remove_file": "Remove file",
        "translate_file": "Translate text",
        "translate_selected": "Translate selected",
        "save_translation": "Save translation",
        "open_session": "Open session",
        "context_translate_file": "Choose file to translate",
        "context_choose_folder": "Choose folder with file",
        "source": "Source",
        "target": "Target",
        "auto_detect": "Auto-detect",
        "original": "Original",
        "translated": "Translated",
        "drop_hint": "Type or paste text here, or drop a document.",
        "no_file": "Enter text or attach a file.",
        "loading": "Loading file...",
        "loaded": "Loaded",
        "translating": "Translating",
        "done": "Translation complete",
        "error": "Document translation error",
        "file": "File",
        "size": "Size",
        "detected": "Detected",
        "provider": "Provider",
        "status": "Status",
        "chunks": "Chunks",
        "no_selection": "Select text in the original document first.",
        "no_translation": "There is no translated text to save.",
        "saved": "Saved",
        "session_loaded": "Session loaded",
        "translate_failed": "Translation finished with failed chunks",
        "provider_unavailable_title": "Selected provider is not ready",
        "provider_unavailable_argos": "Argos works offline, but the required local language package is not installed for this language pair. Open Settings, choose Argos and install the needed language package, or choose another provider here.",
        "provider_unavailable_hymt": "Hy-MT works offline, but the local Hy-MT package is not installed. Open Settings, choose Hy-MT and download the offline package, or choose another provider here.",
        "provider_unavailable_online": "This online provider did not return a translation. Check your internet connection or choose another provider here.",
        "provider_unavailable_generic": "Choose another provider here, or open Settings and install the required local package for the selected provider.",
        "technical_error": "Technical error", "documents_filter": "Documents", "all_files_filter": "All files",
        "text_file_filter": "Text file", "markdown_file_filter": "Markdown file", "session_file_filter": "Session file",
        "translation_sessions_filter": "Translation sessions",
    },
    "ru": {
        "title": "Перевод документов",
        "main_file_tooltip": "Enter — перевести  ·  Shift+Enter — новая строка\n.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\nПеретащите файл сюда, нажмите Ctrl+O или кликните ПКМ.",
        "main_file_hint": "Перетащите документ сюда или кликните правой кнопкой мыши",
        "attach_file": "Прикрепить файл",
        "remove_file": "Убрать файл",
        "translate_file": "Перевести текст",
        "translate_selected": "Перевести выделение",
        "save_translation": "Сохранить перевод",
        "open_session": "Открыть сессию",
        "context_translate_file": "Выбрать файл для перевода",
        "context_choose_folder": "Выбрать папку с файлом",
        "source": "Исходный",
        "target": "Целевой",
        "auto_detect": "Автоопределение",
        "original": "Оригинал",
        "translated": "Перевод",
        "drop_hint": "Введите или вставьте текст сюда, либо перетащите документ.",
        "no_file": "Введите текст или прикрепите файл.",
        "loading": "Загрузка файла...",
        "loaded": "Загружено",
        "translating": "Перевод",
        "done": "Перевод завершен",
        "error": "Ошибка перевода документа",
        "file": "Файл",
        "size": "Размер",
        "detected": "Определен",
        "provider": "Провайдер",
        "status": "Статус",
        "chunks": "Части",
        "no_selection": "Сначала выделите текст в оригинале.",
        "no_translation": "Нет переведенного текста для сохранения.",
        "saved": "Сохранено",
        "session_loaded": "Сессия загружена",
        "translate_failed": "Перевод завершен с ошибками в частях",
        "provider_unavailable_title": "Выбранный провайдер не готов",
        "provider_unavailable_argos": "Argos работает офлайн, но для этой пары языков не установлен локальный языковой пакет. Откройте настройки, выберите Argos и установите нужный пакет, либо выберите другой провайдер здесь.",
        "provider_unavailable_hymt": "Hy-MT работает офлайн, но локальный пакет Hy-MT не установлен. Откройте настройки, выберите Hy-MT и скачайте офлайн-пакет, либо выберите другой провайдер здесь.",
        "provider_unavailable_online": "Онлайн-провайдер не вернул перевод. Проверьте интернет или выберите другой провайдер здесь.",
        "provider_unavailable_generic": "Выберите другой провайдер здесь, либо откройте настройки и установите нужный локальный пакет для выбранного провайдера.",
        "technical_error": "Техническая ошибка", "documents_filter": "Документы", "all_files_filter": "Все файлы",
        "text_file_filter": "Текстовый файл", "markdown_file_filter": "Файл Markdown", "session_file_filter": "Файл сессии",
        "translation_sessions_filter": "Сессии перевода",
    },
    "es": {
        "title": "Traducción de documentos",
        "main_file_tooltip": "Enter traduce  ·  Shift+Enter crea una línea nueva\n.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\nArrastra un archivo, pulsa Ctrl+O o haz clic derecho.",
        "main_file_hint": "Arrastra un documento aquí o haz clic derecho",
        "attach_file": "Adjuntar archivo",
        "remove_file": "Quitar archivo",
        "translate_file": "Traducir texto",
        "translate_selected": "Traducir selección",
        "save_translation": "Guardar traducción",
        "open_session": "Abrir sesión",
        "context_translate_file": "Elegir archivo para traducir",
        "context_choose_folder": "Elegir carpeta con archivo",
        "source": "Origen",
        "target": "Destino",
        "auto_detect": "Detectar auto",
        "original": "Original",
        "translated": "Traducido",
        "drop_hint": "Escribe o pega texto aquí, o arrastra un documento.",
        "no_file": "Introduce texto o adjunta un archivo.",
        "loading": "Cargando archivo...",
        "loaded": "Cargado",
        "translating": "Traduciendo",
        "done": "Traducción completada",
        "error": "Error de traducción de documento",
        "file": "Archivo",
        "size": "Tamaño",
        "detected": "Detectado",
        "provider": "Proveedor",
        "status": "Estado",
        "chunks": "Partes",
        "no_selection": "Selecciona texto en el documento original.",
        "no_translation": "No hay texto traducido para guardar.",
        "saved": "Guardado",
        "session_loaded": "Sesión cargada",
        "translate_failed": "No se pudieron traducir algunas partes",
        "provider_unavailable_title": "El proveedor elegido no está listo",
        "provider_unavailable_argos": "Argos funciona sin conexión, pero falta el paquete local para este par de idiomas. Abre Ajustes, elige Argos e instala el paquete necesario, o elige otro proveedor aquí.",
        "provider_unavailable_hymt": "Hy-MT funciona sin conexión, pero el paquete local no está instalado. Abre Ajustes, elige Hy-MT y descarga el paquete sin conexión, o elige otro proveedor aquí.",
        "provider_unavailable_online": "Este proveedor en línea no devolvió traducción. Revisa tu conexión a Internet o elige otro proveedor aquí.",
        "provider_unavailable_generic": "Elige otro proveedor aquí, o abre Ajustes e instala el paquete local requerido.",
        "technical_error": "Error técnico", "documents_filter": "Documentos", "all_files_filter": "Todos los archivos",
        "text_file_filter": "Archivo de texto", "markdown_file_filter": "Archivo Markdown", "session_file_filter": "Archivo de sesión",
        "translation_sessions_filter": "Sesiones de traducción",
    },
    "de": {
        "title": "Dokumentübersetzung",
        "main_file_tooltip": "Enter übersetzt  ·  Shift+Enter fügt eine Zeile ein\n.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\nDatei hier ablegen, Ctrl+O drücken oder rechtsklicken.",
        "main_file_hint": "Dokument hier ablegen oder rechtsklicken",
        "attach_file": "Datei anhängen",
        "remove_file": "Datei entfernen",
        "translate_file": "Text übersetzen",
        "translate_selected": "Auswahl übersetzen",
        "save_translation": "Übersetzung speichern",
        "open_session": "Sitzung öffnen",
        "context_translate_file": "Datei zum Übersetzen wählen",
        "context_choose_folder": "Ordner mit Datei wählen",
        "source": "Quelle",
        "target": "Ziel",
        "auto_detect": "Automatisch",
        "original": "Original",
        "translated": "Übersetzung",
        "drop_hint": "Text hier eingeben, einfügen oder Dokument ablegen.",
        "no_file": "Text eingeben oder Datei anhängen.",
        "loading": "Datei wird geladen...",
        "loaded": "Geladen",
        "translating": "Übersetze",
        "done": "Übersetzung abgeschlossen",
        "error": "Fehler bei der Dokumentübersetzung",
        "file": "Datei",
        "size": "Größe",
        "detected": "Erkannt",
        "provider": "Anbieter",
        "status": "Status",
        "chunks": "Teile",
        "no_selection": "Markiere zuerst Text im Original.",
        "no_translation": "Kein übersetzter Text zum Speichern.",
        "saved": "Gespeichert",
        "session_loaded": "Sitzung geladen",
        "translate_failed": "Einige Abschnitte konnten nicht übersetzt werden",
        "provider_unavailable_title": "Der gewählte Anbieter ist nicht bereit",
        "provider_unavailable_argos": "Argos arbeitet offline, aber das lokale Sprachpaket für dieses Sprachpaar fehlt. Öffne die Einstellungen, wähle Argos und installiere das Paket, oder wähle hier einen anderen Anbieter.",
        "provider_unavailable_hymt": "Hy-MT arbeitet offline, aber das lokale Hy-MT-Paket fehlt. Öffne die Einstellungen, wähle Hy-MT und lade das Offline-Paket, oder wähle hier einen anderen Anbieter.",
        "provider_unavailable_online": "Dieser Online-Anbieter hat keine Übersetzung geliefert. Prüfe die Internetverbindung oder wähle hier einen anderen Anbieter.",
        "provider_unavailable_generic": "Wähle hier einen anderen Anbieter, oder öffne die Einstellungen und installiere das erforderliche lokale Paket.",
        "technical_error": "Technischer Fehler", "documents_filter": "Dokumente", "all_files_filter": "Alle Dateien",
        "text_file_filter": "Textdatei", "markdown_file_filter": "Markdown-Datei", "session_file_filter": "Sitzungsdatei",
        "translation_sessions_filter": "Übersetzungssitzungen",
    },
    "fr": {
        "title": "Traduction de documents",
        "main_file_tooltip": "Entrée traduit  ·  Maj+Entrée insère une ligne\n.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\nDéposez un fichier, appuyez sur Ctrl+O ou faites un clic droit.",
        "main_file_hint": "Déposez un document ici ou faites un clic droit",
        "attach_file": "Joindre un fichier",
        "remove_file": "Retirer le fichier",
        "translate_file": "Traduire le texte",
        "translate_selected": "Traduire la sélection",
        "save_translation": "Enregistrer",
        "open_session": "Ouvrir une session",
        "context_translate_file": "Choisir le fichier à traduire",
        "context_choose_folder": "Choisir le dossier du fichier",
        "source": "Source",
        "target": "Cible",
        "auto_detect": "Détection auto",
        "original": "Original",
        "translated": "Traduction",
        "drop_hint": "Saisissez ou collez du texte ici, ou déposez un document.",
        "no_file": "Saisissez du texte ou joignez un fichier.",
        "loading": "Chargement du fichier...",
        "loaded": "Chargé",
        "translating": "Traduction",
        "done": "Traduction terminée",
        "error": "Erreur de traduction du document",
        "file": "Fichier",
        "size": "Taille",
        "detected": "Détecté",
        "provider": "Fournisseur",
        "status": "État",
        "chunks": "Parties",
        "no_selection": "Sélectionnez d'abord du texte dans l'original.",
        "no_translation": "Aucun texte traduit à enregistrer.",
        "saved": "Enregistré",
        "session_loaded": "Session chargée",
        "translate_failed": "Certains passages n’ont pas pu être traduits",
        "provider_unavailable_title": "Le fournisseur choisi n'est pas prêt",
        "provider_unavailable_argos": "Argos fonctionne hors ligne, mais le module local manque pour cette paire de langues. Ouvrez les réglages, choisissez Argos et installez le module, ou choisissez un autre fournisseur ici.",
        "provider_unavailable_hymt": "Hy-MT fonctionne hors ligne, mais le paquet local Hy-MT n'est pas installé. Ouvrez les réglages, choisissez Hy-MT et téléchargez le paquet hors ligne, ou choisissez un autre fournisseur ici.",
        "provider_unavailable_online": "Ce fournisseur en ligne n'a pas renvoyé de traduction. Vérifiez votre connexion Internet ou choisissez un autre fournisseur ici.",
        "provider_unavailable_generic": "Choisissez un autre fournisseur ici, ou ouvrez les réglages et installez le paquet local requis.",
        "technical_error": "Erreur technique", "documents_filter": "Documents", "all_files_filter": "Tous les fichiers",
        "text_file_filter": "Fichier texte", "markdown_file_filter": "Fichier Markdown", "session_file_filter": "Fichier de session",
        "translation_sessions_filter": "Sessions de traduction",
    },
    "zh": {
        "title": "文档翻译",
        "main_file_tooltip": "Enter 翻译  ·  Shift+Enter 换行\n.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\n将文件拖到这里，按 Ctrl+O，或单击右键。",
        "main_file_hint": "将文档拖到这里或右键单击",
        "attach_file": "附加文件",
        "remove_file": "移除文件",
        "translate_file": "翻译文本",
        "translate_selected": "翻译选中内容",
        "save_translation": "保存翻译",
        "open_session": "打开会话",
        "context_translate_file": "选择要翻译的文件",
        "context_choose_folder": "选择文件所在文件夹",
        "source": "源语言",
        "target": "目标语言",
        "auto_detect": "自动检测",
        "original": "原文",
        "translated": "译文",
        "drop_hint": "在此输入或粘贴文本，或拖入文档。",
        "no_file": "请输入文本或附加文件。",
        "loading": "正在加载文件...",
        "loaded": "已加载",
        "translating": "正在翻译",
        "done": "翻译完成",
        "error": "文档翻译错误",
        "file": "文件",
        "size": "大小",
        "detected": "检测到",
        "provider": "提供商",
        "status": "状态",
        "chunks": "分块",
        "no_selection": "请先在原文中选择文本。",
        "no_translation": "没有可保存的译文。",
        "saved": "已保存",
        "session_loaded": "会话已加载",
        "translate_failed": "翻译完成，但部分分块失败",
        "provider_unavailable_title": "所选提供商尚未就绪",
        "provider_unavailable_argos": "Argos 可离线工作，但当前语言方向缺少本地语言包。请打开设置，选择 Argos 并安装所需语言包，或在这里选择其他提供商。",
        "provider_unavailable_hymt": "Hy-MT 可离线工作，但本地 Hy-MT 包尚未安装。请打开设置，选择 Hy-MT 并下载离线包，或在这里选择其他提供商。",
        "provider_unavailable_online": "该在线提供商没有返回翻译。请检查网络，或在这里选择其他提供商。",
        "provider_unavailable_generic": "请在这里选择其他提供商，或打开设置并安装所选提供商所需的本地包。",
        "technical_error": "技术错误", "documents_filter": "文档", "all_files_filter": "所有文件",
        "text_file_filter": "文本文件", "markdown_file_filter": "Markdown 文件", "session_file_filter": "会话文件",
        "translation_sessions_filter": "翻译会话",
    },

    'pt': {'title': 'Tradução de documentos',
     'main_file_tooltip': 'Enter traduz  ·  Shift+Enter insere uma nova linha\n'
                          '.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\n'
                          'Solte um arquivo aqui, pressione Ctrl+O ou clique com o botão direito na '
                          'janela principal.',
     'main_file_hint': 'Solte um documento aqui ou clique com o botão direito',
     'attach_file': 'Anexar arquivo',
     'remove_file': 'Remover arquivo',
     'translate_file': 'Traduzir texto',
     'translate_selected': 'Traduzir selecionado',
     'save_translation': 'Salvar tradução',
     'open_session': 'Abrir sessão',
     'context_translate_file': 'Escolha o arquivo para traduzir',
     'context_choose_folder': 'Escolha a pasta com o arquivo',
     'source': 'Origem',
     'target': 'Destino',
     'auto_detect': 'Detecção automática',
     'original': 'Original',
     'translated': 'Traduzido',
     'drop_hint': 'Digite ou cole texto aqui ou solte um documento.',
     'no_file': 'Digite o texto ou anexe um arquivo.',
     'loading': 'Carregando arquivo...',
     'loaded': 'Carregado',
     'translating': 'Traduzindo',
     'done': 'Tradução concluída',
     'error': 'Erro na tradução do documento',
     'file': 'Arquivo',
     'size': 'Tamanho',
     'detected': 'Detectado',
     'provider': 'Provedor',
     'status': 'Status',
     'chunks': 'Blocos',
     'no_selection': 'Selecione primeiro o texto no documento original.',
     'no_translation': 'Não há texto traduzido para salvar.',
     'saved': 'Salvo',
     'session_loaded': 'Sessão carregada',
     'translate_failed': 'Tradução concluída com falhas em alguns blocos',
     'provider_unavailable_title': 'O provedor selecionado não está pronto',
     'provider_unavailable_argos': 'Argos funciona offline, mas o pacote de idioma local necessário '
                                   'não está instalado para este par de idiomas. Abra Configurações, '
                                   'escolha Argos e instale o pacote de idiomas necessário ou escolha '
                                   'outro provedor aqui.',
     'provider_unavailable_hymt': 'Hy-MT funciona offline, mas o pacote Hy-MT local não está '
                                  'instalado. Abra Configurações, escolha Hy-MT e baixe o pacote '
                                  'offline ou escolha outro provedor aqui.',
     'provider_unavailable_online': 'Este provedor on-line não retornou uma tradução. Verifique sua '
                                    'conexão com a Internet ou escolha outro provedor aqui.',
     'provider_unavailable_generic': 'Escolha outro provedor aqui ou abra Configurações e instale o '
                                     'pacote local necessário para o provedor selecionado.',
     'technical_error': 'Erro técnico',
     'documents_filter': 'Documentos',
     'all_files_filter': 'Todos os arquivos',
     'text_file_filter': 'Arquivo de texto',
     'markdown_file_filter': 'Arquivo Markdown',
     'session_file_filter': 'Arquivo de sessão',
     'translation_sessions_filter': 'Sessões de tradução'},
    'it': {'title': 'Traduzione di documenti',
     'main_file_tooltip': 'Invio traduce  ·  Shift+Enter va a capo\n'
                          '.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\n'
                          'Trascina qui un file, premi Ctrl+O o fai clic destro sulla finestra '
                          'principale.',
     'main_file_hint': 'Rilascia un documento qui o fai clic con il pulsante destro del mouse',
     'attach_file': 'Allega file',
     'remove_file': 'Rimuovi file',
     'translate_file': 'Traduci il testo',
     'translate_selected': 'Traduci selezionato',
     'save_translation': 'Salva la traduzione',
     'open_session': 'Apri sessione',
     'context_translate_file': 'Scegli il file da tradurre',
     'context_choose_folder': 'Scegli la cartella con il file',
     'source': 'Origine',
     'target': 'Destinazione',
     'auto_detect': 'Rilevamento automatico',
     'original': 'Originale',
     'translated': 'Tradotto',
     'drop_hint': 'Digita o incolla il testo qui oppure rilascia un documento.',
     'no_file': 'Inserisci il testo o allega un file.',
     'loading': 'Caricamento file...',
     'loaded': 'Caricato',
     'translating': 'Traduzione in corso',
     'done': 'Traduzione completata',
     'error': 'Errore di traduzione del documento',
     'file': 'File',
     'size': 'Dimensioni',
     'detected': 'Rilevato',
     'provider': 'Fornitore',
     'status': 'Stato',
     'chunks': 'Blocchi',
     'no_selection': 'Seleziona prima il testo nel documento originale.',
     'no_translation': "Non c'è testo tradotto da salvare.",
     'saved': 'Salvato',
     'session_loaded': 'Sessione caricata',
     'translate_failed': 'Traduzione completata con errori in alcuni blocchi',
     'provider_unavailable_title': 'Il fornitore selezionato non è pronto',
     'provider_unavailable_argos': 'Argos funziona offline, ma il pacchetto della lingua locale '
                                   'richiesto non è installato per questa coppia linguistica. Apri '
                                   'Impostazioni, scegli Argos e installa il pacchetto linguistico '
                                   'necessario oppure scegli un altro provider qui.',
     'provider_unavailable_hymt': 'Hy-MT funziona offline, ma il pacchetto Hy-MT locale non è '
                                  'installato. Apri Impostazioni, scegli Hy-MT e scarica il pacchetto '
                                  'offline oppure scegli un altro provider qui.',
     'provider_unavailable_online': 'Questo fornitore online non ha restituito una traduzione. '
                                    'Controlla la tua connessione Internet o scegli un altro provider '
                                    'qui.',
     'provider_unavailable_generic': 'Scegli un altro provider qui oppure apri Impostazioni e installa '
                                     'il pacchetto locale richiesto per il provider selezionato.',
     'technical_error': 'Errore tecnico',
     'documents_filter': 'Documenti',
     'all_files_filter': 'Tutti i file',
     'text_file_filter': 'File di testo',
     'markdown_file_filter': 'File Markdown',
     'session_file_filter': 'File di sessione',
     'translation_sessions_filter': 'Sessioni di traduzione'},

    'ar': {'title': 'ترجمة المستندات',
     'main_file_tooltip': 'Enter للترجمة  ·  Shift+Enter لسطر جديد\n'
                          '.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\n'
                          'أسقط ملفًا هنا، أو اضغط Ctrl+O، أو انقر بزر الفأرة الأيمن في النافذة '
                          'الرئيسية.',
     'main_file_hint': 'أسقط مستندًا هنا أو انقر بزر الفأرة الأيمن',
     'attach_file': 'إرفاق ملف',
     'remove_file': 'إزالة الملف',
     'translate_file': 'ترجمة النص',
     'translate_selected': 'ترجمة المحدد',
     'save_translation': 'حفظ الترجمة',
     'open_session': 'فتح جلسة',
     'context_translate_file': 'اختر ملفًا للترجمة',
     'context_choose_folder': 'اختر المجلد الذي يحتوي على الملف',
     'source': 'المصدر',
     'target': 'الهدف',
     'auto_detect': 'اكتشاف تلقائي',
     'original': 'الأصل',
     'translated': 'الترجمة',
     'drop_hint': 'اكتب النص أو الصقه هنا، أو أسقط مستندًا.',
     'no_file': 'أدخل نصًا أو أرفق ملفًا.',
     'loading': 'جارٍ تحميل الملف...',
     'loaded': 'تم التحميل',
     'translating': 'جارٍ الترجمة',
     'done': 'اكتملت الترجمة',
     'error': 'خطأ في ترجمة المستند',
     'file': 'الملف',
     'size': 'الحجم',
     'detected': 'المكتشف',
     'provider': 'الخدمة',
     'status': 'الحالة',
     'chunks': 'المقاطع',
     'no_selection': 'حدد نصًا في المستند الأصلي أولًا.',
     'no_translation': 'لا يوجد نص مترجم لحفظه.',
     'saved': 'تم الحفظ',
     'session_loaded': 'تم تحميل الجلسة',
     'translate_failed': 'اكتملت الترجمة مع تعذّر ترجمة بعض المقاطع',
     'provider_unavailable_title': 'الخدمة المختارة غير جاهزة',
     'provider_unavailable_argos': 'يعمل Argos دون اتصال، لكن حزمة اللغة المطلوبة لهذا الاتجاه غير '
                                   'مثبتة. افتح الإعدادات واختر Argos ثم ثبّت حزمة اللغة، أو اختر خدمة '
                                   'أخرى هنا.',
     'provider_unavailable_hymt': 'يعمل Hy-MT دون اتصال، لكن حزمته المحلية غير مثبتة. افتح الإعدادات '
                                  'واختر Hy-MT ثم نزّل الحزمة، أو اختر خدمة أخرى هنا.',
     'provider_unavailable_online': 'لم تُرجع خدمة الترجمة عبر الإنترنت أي ترجمة. تحقق من الاتصال '
                                    'بالإنترنت أو اختر خدمة أخرى هنا.',
     'provider_unavailable_generic': 'اختر خدمة أخرى هنا، أو افتح الإعدادات وثبّت الحزمة المحلية '
                                     'المطلوبة للخدمة المختارة.',
     'technical_error': 'خطأ تقني',
     'documents_filter': 'المستندات',
     'all_files_filter': 'كل الملفات',
     'text_file_filter': 'ملف نصي',
     'markdown_file_filter': 'ملف Markdown',
     'session_file_filter': 'ملف جلسة',
     'translation_sessions_filter': 'جلسات الترجمة'},

    'tr': {'title': 'Belge çevirisi',
     'main_file_tooltip': 'Enter çevirir  ·  Shift+Enter yeni satır açar\n'
                          '.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\n'
                          'Buraya dosya bırakın, Ctrl+O tuşlarına basın veya ana pencereye sağ '
                          'tıklayın.',
     'main_file_hint': 'Buraya belge bırakın veya sağ tıklayın',
     'attach_file': 'Dosya ekle',
     'remove_file': 'Dosyayı kaldır',
     'translate_file': 'Metni çevir',
     'translate_selected': 'Seçimi çevir',
     'save_translation': 'Çeviriyi kaydet',
     'open_session': 'Oturum aç',
     'context_translate_file': 'Çevrilecek dosyayı seçin',
     'context_choose_folder': 'Dosyanın klasörünü seçin',
     'source': 'Kaynak',
     'target': 'Hedef',
     'auto_detect': 'Otomatik algıla',
     'original': 'Özgün metin',
     'translated': 'Çeviri',
     'drop_hint': 'Buraya metin yazın, yapıştırın veya belge bırakın.',
     'no_file': 'Metin girin veya dosya ekleyin.',
     'loading': 'Dosya yükleniyor...',
     'loaded': 'Yüklendi',
     'translating': 'Çevriliyor',
     'done': 'Çeviri tamamlandı',
     'error': 'Belge çevirisi hatası',
     'file': 'Dosya',
     'size': 'Boyut',
     'detected': 'Algılanan',
     'provider': 'Sağlayıcı',
     'status': 'Durum',
     'chunks': 'Parçalar',
     'no_selection': 'Önce özgün belgede metin seçin.',
     'no_translation': 'Kaydedilecek çevrilmiş metin yok.',
     'saved': 'Kaydedildi',
     'session_loaded': 'Oturum yüklendi',
     'translate_failed': 'Çeviri tamamlandı; bazı parçalar başarısız oldu',
     'provider_unavailable_title': 'Seçilen sağlayıcı hazır değil',
     'provider_unavailable_argos': 'Argos çevrimdışı çalışır, ancak bu dil çifti için yerel paket '
                                   "kurulu değil. Ayarları açıp Argos'u seçerek gerekli dil paketini "
                                   'kurun veya buradan başka sağlayıcı seçin.',
     'provider_unavailable_hymt': 'Hy-MT çevrimdışı çalışır, ancak yerel Hy-MT paketi kurulu değil. '
                                  "Ayarlardan Hy-MT'yi seçip çevrimdışı paketi indirin veya buradan "
                                  'başka sağlayıcı seçin.',
     'provider_unavailable_online': 'Bu çevrimiçi sağlayıcı çeviri döndürmedi. İnternet bağlantınızı '
                                    'kontrol edin veya başka sağlayıcı seçin.',
     'provider_unavailable_generic': 'Buradan başka sağlayıcı seçin veya Ayarları açıp seçili '
                                     'sağlayıcının gerekli yerel paketini kurun.',
     'technical_error': 'Teknik hata',
     'documents_filter': 'Belgeler',
     'all_files_filter': 'Tüm dosyalar',
     'text_file_filter': 'Metin dosyası',
     'markdown_file_filter': 'Markdown dosyası',
     'session_file_filter': 'Oturum dosyası',
     'translation_sessions_filter': 'Çeviri oturumları'},
    'hi': {'title': 'दस्तावेज़ अनुवाद',
     'main_file_tooltip': 'Enter से अनुवाद  ·  Shift+Enter से नई पंक्ति\n'
                          '.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\n'
                          'फ़ाइल यहाँ छोड़ें, Ctrl+O दबाएँ या मुख्य विंडो पर दायाँ क्लिक करें।',
     'main_file_hint': 'दस्तावेज़ यहाँ छोड़ें या दायाँ क्लिक करें',
     'attach_file': 'फ़ाइल जोड़ें',
     'remove_file': 'फ़ाइल हटाएँ',
     'translate_file': 'टेक्स्ट का अनुवाद करें',
     'translate_selected': 'चयन का अनुवाद करें',
     'save_translation': 'अनुवाद सहेजें',
     'open_session': 'सत्र खोलें',
     'context_translate_file': 'अनुवाद के लिए फ़ाइल चुनें',
     'context_choose_folder': 'फ़ाइल वाला फ़ोल्डर चुनें',
     'source': 'स्रोत',
     'target': 'लक्ष्य',
     'auto_detect': 'अपने आप पहचानें',
     'original': 'मूल टेक्स्ट',
     'translated': 'अनुवादित',
     'drop_hint': 'यहाँ टेक्स्ट लिखें, चिपकाएँ या दस्तावेज़ छोड़ें।',
     'no_file': 'टेक्स्ट लिखें या फ़ाइल जोड़ें।',
     'loading': 'फ़ाइल खुल रही है...',
     'loaded': 'लोड हो गया',
     'translating': 'अनुवाद हो रहा है',
     'done': 'अनुवाद पूरा हुआ',
     'error': 'दस्तावेज़ अनुवाद में त्रुटि',
     'file': 'फ़ाइल',
     'size': 'आकार',
     'detected': 'पहचाना गया',
     'provider': 'प्रदाता',
     'status': 'स्थिति',
     'chunks': 'खंड',
     'no_selection': 'पहले मूल दस्तावेज़ में टेक्स्ट चुनें।',
     'no_translation': 'सहेजने के लिए अनुवादित टेक्स्ट नहीं है।',
     'saved': 'सहेजा गया',
     'session_loaded': 'सत्र लोड हुआ',
     'translate_failed': 'अनुवाद पूरा हुआ, कुछ खंड विफल रहे',
     'provider_unavailable_title': 'चुना गया प्रदाता तैयार नहीं है',
     'provider_unavailable_argos': 'Argos ऑफ़लाइन चलता है, लेकिन इस भाषा जोड़ी का स्थानीय पैकेज '
                                   'इंस्टॉल नहीं है। सेटिंग्स में Argos चुनकर ज़रूरी भाषा पैकेज '
                                   'इंस्टॉल करें, या यहाँ दूसरा प्रदाता चुनें।',
     'provider_unavailable_hymt': 'Hy-MT ऑफ़लाइन चलता है, लेकिन स्थानीय Hy-MT पैकेज इंस्टॉल नहीं है। '
                                  'सेटिंग्स में Hy-MT चुनकर ऑफ़लाइन पैकेज डाउनलोड करें, या यहाँ दूसरा '
                                  'प्रदाता चुनें।',
     'provider_unavailable_online': 'इस ऑनलाइन प्रदाता से अनुवाद नहीं मिला। इंटरनेट कनेक्शन जाँचें या '
                                    'दूसरा प्रदाता चुनें।',
     'provider_unavailable_generic': 'यहाँ दूसरा प्रदाता चुनें, या सेटिंग्स में चुने हुए प्रदाता का '
                                     'ज़रूरी स्थानीय पैकेज इंस्टॉल करें।',
     'technical_error': 'तकनीकी त्रुटि',
     'documents_filter': 'दस्तावेज़',
     'all_files_filter': 'सभी फ़ाइलें',
     'text_file_filter': 'टेक्स्ट फ़ाइल',
     'markdown_file_filter': 'Markdown फ़ाइल',
     'session_file_filter': 'सत्र फ़ाइल',
     'translation_sessions_filter': 'अनुवाद सत्र'},
    'id': {'title': 'Terjemahan dokumen',
     'main_file_tooltip': 'Enter menerjemahkan  ·  Shift+Enter membuat baris baru\n'
                          '.txt  ·  .md  ·  .docx  ·  .pdf  ·  .html  ·  .rtf\n'
                          'Letakkan berkas di sini, tekan Ctrl+O, atau klik kanan jendela utama.',
     'main_file_hint': 'Letakkan dokumen di sini atau klik kanan',
     'attach_file': 'Lampirkan berkas',
     'remove_file': 'Hapus berkas',
     'translate_file': 'Terjemahkan teks',
     'translate_selected': 'Terjemahkan pilihan',
     'save_translation': 'Simpan terjemahan',
     'open_session': 'Buka sesi',
     'context_translate_file': 'Pilih berkas yang akan diterjemahkan',
     'context_choose_folder': 'Pilih folder berkas',
     'source': 'Sumber',
     'target': 'Tujuan',
     'auto_detect': 'Deteksi otomatis',
     'original': 'Asli',
     'translated': 'Terjemahan',
     'drop_hint': 'Ketik atau tempel teks di sini, atau letakkan dokumen.',
     'no_file': 'Masukkan teks atau lampirkan berkas.',
     'loading': 'Memuat berkas...',
     'loaded': 'Dimuat',
     'translating': 'Menerjemahkan',
     'done': 'Terjemahan selesai',
     'error': 'Kesalahan terjemahan dokumen',
     'file': 'Berkas',
     'size': 'Ukuran',
     'detected': 'Terdeteksi',
     'provider': 'Penyedia',
     'status': 'Status',
     'chunks': 'Bagian',
     'no_selection': 'Pilih teks di dokumen asli terlebih dahulu.',
     'no_translation': 'Tidak ada teks terjemahan untuk disimpan.',
     'saved': 'Disimpan',
     'session_loaded': 'Sesi dimuat',
     'translate_failed': 'Terjemahan selesai dengan beberapa bagian gagal',
     'provider_unavailable_title': 'Penyedia pilihan belum siap',
     'provider_unavailable_argos': 'Argos bekerja luring, tetapi paket bahasa lokal untuk pasangan ini '
                                   'belum terpasang. Buka Pengaturan, pilih Argos dan pasang paket '
                                   'yang diperlukan, atau pilih penyedia lain di sini.',
     'provider_unavailable_hymt': 'Hy-MT bekerja luring, tetapi paket lokal Hy-MT belum terpasang. '
                                  'Buka Pengaturan, pilih Hy-MT dan unduh paket luring, atau pilih '
                                  'penyedia lain di sini.',
     'provider_unavailable_online': 'Penyedia daring ini tidak mengembalikan terjemahan. Periksa '
                                    'koneksi internet atau pilih penyedia lain di sini.',
     'provider_unavailable_generic': 'Pilih penyedia lain di sini, atau buka Pengaturan dan pasang '
                                     'paket lokal yang diperlukan untuk penyedia pilihan.',
     'technical_error': 'Kesalahan teknis',
     'documents_filter': 'Dokumen',
     'all_files_filter': 'Semua berkas',
     'text_file_filter': 'Berkas teks',
     'markdown_file_filter': 'Berkas Markdown',
     'session_file_filter': 'Berkas sesi',
     'translation_sessions_filter': 'Sesi terjemahan'},
}


for _doc_language, _doc_cancel_text in {
    'en': ('Stop', 'Stopping after the current request…', 'Translation stopped'),
    'ru': ('Остановить', 'Остановка после текущего запроса…', 'Перевод остановлен'),
    'es': ('Detener', 'Deteniendo tras la solicitud actual…', 'Traducción detenida'),
    'de': ('Stoppen', 'Wird nach der aktuellen Anfrage gestoppt…', 'Übersetzung gestoppt'),
    'fr': ('Arrêter', 'Arrêt après la requête en cours…', 'Traduction arrêtée'),
    'zh': ('停止', '当前请求完成后停止…', '翻译已停止'),

    'pt': ('Parar', 'Parando após a solicitação atual…', 'Tradução interrompida'),
    'it': ('Interrompi', 'Interruzione dopo la richiesta corrente…', 'La traduzione è stata interrotta'),

    'ar': ('إيقاف', 'سيتم الإيقاف بعد الطلب الحالي…', 'أُوقفت الترجمة'),

    'tr': ('Durdur', 'Mevcut istekten sonra durduruluyor…', 'Çeviri durduruldu'),
    'hi': ('रोकें', 'मौजूदा अनुरोध के बाद रुक रहा है…', 'अनुवाद रोका गया'),
    'id': ('Hentikan', 'Berhenti setelah permintaan saat ini…', 'Terjemahan dihentikan'),
}.items():
    DOCUMENT_TEXT[_doc_language].update(zip(('cancel_translation', 'canceling_translation', 'translation_canceled'), _doc_cancel_text))


for _doc_language, _clear_text in {
        'en': 'Clear text', 'ru': 'Очистить текст', 'es': 'Borrar texto', 'de': 'Text löschen',
        'fr': 'Effacer le texte', 'zh': '清空文本', 'pt': 'Limpar texto', 'it': 'Cancella testo',
        'ar': 'مسح النص', 'tr': 'Metni temizle', 'hi': 'टेक्स्ट साफ़ करें', 'id': 'Hapus teks',
}.items():
    DOCUMENT_TEXT[_doc_language]['clear_text'] = _clear_text


def doc_text(lang, key):
    text = DOCUMENT_TEXT.get(lang, DOCUMENT_TEXT["en"])
    return text.get(key, DOCUMENT_TEXT["en"].get(key, key))


def document_file_filter(lang="en"):
    extensions = " ".join(f"*{extension}" for extension in sorted(SUPPORTED_EXTENSIONS))
    return f"{doc_text(lang, 'documents_filter')} ({extensions});;{doc_text(lang, 'all_files_filter')} (*.*)"


def attachment_file_filter(lang='en'):
    from image_input import EXTENSIONS, attachment_text, image_filter
    patterns = ' '.join('*'+extension for extension in sorted(SUPPORTED_EXTENSIONS | EXTENSIONS))
    return (f"{attachment_text(lang, 'files')} ({patterns});;{image_filter(lang)};;"
            + document_file_filter(lang))


def translation_save_filter(lang="en"):
    return (
        f"{doc_text(lang, 'text_file_filter')} (*.txt);;"
        f"{doc_text(lang, 'markdown_file_filter')} (*.md);;"
        f"{doc_text(lang, 'session_file_filter')} (*.json)"
    )


def translation_session_filter(lang="en"):
    return (
        f"{doc_text(lang, 'translation_sessions_filter')} (*.json);;"
        f"{doc_text(lang, 'all_files_filter')} (*.*)"
    )


from provider_catalog import TRANSLATION_PROVIDERS as TRANSLATION_PROVIDER_OPTIONS

PROVIDER_GROUP_TEXT = {
    "en": {"online": "Online", "offline": "Offline"},
    "ru": {"online": "Онлайн", "offline": "Офлайн"},
    "es": {"online": "En línea", "offline": "Sin conexión"},
    "de": {"online": "Online", "offline": "Offline"},
    "fr": {"online": "En ligne", "offline": "Hors ligne"},
    "zh": {"online": "在线", "offline": "离线"},

    'pt': {'online': 'Online', 'offline': 'Offline'},
    'it': {'online': 'Online', 'offline': 'Offline'},

    'ar': {'online': 'عبر الإنترنت', 'offline': 'دون اتصال'},

    'tr': {'online': 'Çevrimiçi', 'offline': 'Çevrimdışı'},
    'hi': {'online': 'ऑनलाइन', 'offline': 'ऑफ़लाइन'},
    'id': {'online': 'Daring', 'offline': 'Luring'},
}


def provider_kind_text(kind, lang):
    if kind == "offline":
        return {
            "ru": "офлайн",
            "es": "offline",
            "de": "offline",
            "fr": "offline",
            "zh": "离线",

            'pt': 'offline',
            'it': 'offline',

            'ar': 'دون اتصال',

            'tr': 'çevrimdışı',
            'hi': 'ऑफ़लाइन',
            'id': 'luring',
        }.get(lang, "offline")
    return {
        "ru": "онлайн",
        "es": "online",
        "de": "online",
        "fr": "online",
        "zh": "在线",

        'pt': 'online',
        'it': 'online',

        'ar': 'عبر الإنترنت',

        'tr': 'çevrimiçi',
        'hi': 'ऑनलाइन',
        'id': 'daring',
    }.get(lang, "online")


def provider_display_name(engine, lang, include_kind=False):
    engine = str(engine or "google").lower()
    for key, name, kind in TRANSLATION_PROVIDER_OPTIONS:
        if key == engine:
            if include_kind:
                return f"{name} · {provider_kind_text(kind, lang)}"
            return name
    return str(engine or "Google")


def document_translation_icon(theme_name):
    return header_icon('document', theme_name)


def send_arrow_icon(theme_name):
    """Messenger-style solid arrow with a concave tail, rendered sharply."""
    dark = is_dark_theme(theme_name)
    from theme_presets import custom_classic_palette
    custom = custom_classic_palette(dark, theme_name)
    color = QColor(custom['accent_text'] if custom is not None
                   else ("#8db6e8" if dark else "#587faa"))
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.scale(4, 4)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(color))
    arrow = QPainterPath()
    arrow.moveTo(3.0, 4.0)
    arrow.lineTo(22.0, 12.0)
    arrow.lineTo(3.0, 20.0)
    arrow.lineTo(5.2, 13.2)
    arrow.lineTo(13.0, 12.0)
    arrow.lineTo(5.2, 10.8)
    arrow.closeSubpath()
    painter.drawPath(arrow)
    painter.end()
    return QIcon(pixmap)


def document_expand_icon(theme_name):
    """Quiet four-corner icon used to move long input into document mode."""
    dark = is_dark_theme(theme_name)
    from theme_presets import custom_classic_palette
    custom = custom_classic_palette(dark, theme_name)
    color = QColor(custom['accent_text'] if custom is not None
                   else ("#c5b3e9" if dark else "#674586"))
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.scale(4, 4)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(color, 1.8)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)

    # Four open corners read as "expand" without looking like another filled
    # action button beside the messenger-style send arrow.
    painter.drawLine(5, 9, 5, 5)
    painter.drawLine(5, 5, 9, 5)
    painter.drawLine(15, 5, 19, 5)
    painter.drawLine(19, 5, 19, 9)
    painter.drawLine(5, 15, 5, 19)
    painter.drawLine(5, 19, 9, 19)
    painter.drawLine(15, 19, 19, 19)
    painter.drawLine(19, 19, 19, 15)
    painter.end()
    return QIcon(pixmap)


def _apply_language_flags(combo, interface_language):
    """Decorate the existing rows without changing their text or selection."""
    combo.setIconSize(QtCore.QSize(20, 20))
    for index in range(combo.count()):
        code = combo.itemData(index) or language_code_from_name(combo.itemText(index), interface_language)
        path = language_icon_path(code)
        combo.setItemIcon(index, load_icon(resource_path(path)) if path else QIcon())


def clipboard_copy_icon(theme_name):
    pixmap = QPixmap(96, 96)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.scale(4, 4)
    painter.setRenderHint(QPainter.Antialiasing)
    dark = is_dark_theme(theme_name)
    from theme_presets import custom_classic_palette
    custom = custom_classic_palette(dark, theme_name)
    pen = QPen(QColor(custom['accent_text'] if custom is not None
                      else ("#c5b3e9" if dark else "#674586")), 1.8)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawRoundedRect(QtCore.QRectF(8, 8, 12, 13), 2, 2)
    painter.drawLine(5, 16, 4, 16)
    painter.drawLine(4, 16, 4, 4)
    painter.drawLine(4, 4, 15, 4)
    painter.drawLine(15, 4, 15, 5)
    painter.end()
    return QIcon(pixmap)


WELCOME_TEXT = {'en': {'window': 'News',
        'eyebrow': 'What’s new',
        'title': "Welcome to Click'n'Translate!",
        'body': 'In this update',
        'telegram': 'Open Telegram',
        'github': 'Star the project on GitHub',
        'support': 'Thank you for your support! Find us on Telegram and GitHub.',
        'checkbox': "Don't show this window again",
        'guide': 'Show me around',
        'skip': 'Skip',
        'close': 'Start',
        'features': ("Add your favorite actions to the radial menu.",
                     "Switch languages in the shortcut settings without losing your choice.",
                     "Live translation uses less memory.",
                     "Arabic text in documents now reads from right to left.",
                     "Update in the app or download from GitHub.")},
 'ru': {'window': 'Новости',
        'eyebrow': 'Что нового',
        'title': "Добро пожаловать в Click'n'Translate!",
        'body': 'В этом обновлении',
        'telegram': 'Открыть Telegram',
        'github': 'Поставить звезду проекту на GitHub',
        'support': 'Спасибо за поддержку! Мы есть в Telegram и на GitHub.',
        'checkbox': 'Больше не показывать это окно',
        'guide': 'Пройти обучение',
        'skip': 'Пропустить',
        'close': 'Начать',
        'features': ("Добавьте нужные команды в радиальное меню.",
                     "Меняйте языки в горячих клавишах без сброса выбранной пары.",
                     "Динамический перевод расходует меньше памяти.",
                     "Арабский текст в документах читается справа налево.",
                     "Обновляйте приложение здесь или скачайте файл с GitHub.")},
 'es': {'window': 'Noticias',
        'eyebrow': 'Novedades',
        'title': "¡Bienvenido a Click'n'Translate!",
        'body': 'En esta actualización',
        'telegram': 'Abrir Telegram',
        'github': 'Dar una estrella al proyecto en GitHub',
        'support': '¡Gracias por tu apoyo! Estamos en Telegram y GitHub.',
        'checkbox': 'No volver a mostrar esta ventana',
        'guide': 'Ver guía',
        'skip': 'Omitir',
        'close': 'Empezar',
        'features': ("Añade tus acciones favoritas al menú radial.",
                     "Cambia los idiomas de los atajos sin perder tu selección.",
                     "La traducción en vivo usa menos memoria.",
                     "El texto árabe de los documentos se lee de derecha a izquierda.",
                     "Actualiza desde la aplicación o descarga el archivo de GitHub.")},
 'de': {'window': 'Neuigkeiten',
        'eyebrow': 'Was ist neu?',
        'title': "Willkommen bei Click'n'Translate!",
        'body': 'Neu in diesem Update',
        'telegram': 'Telegram öffnen',
        'github': 'Dem Projekt auf GitHub einen Stern geben',
        'support': 'Danke für eure Unterstützung! Ihr findet uns auf Telegram und GitHub.',
        'checkbox': 'Dieses Fenster nicht mehr anzeigen',
        'guide': 'Tour starten',
        'skip': 'Überspringen',
        'close': 'Starten',
        'features': ("Lege deine Lieblingsaktionen ins Radialmenü.",
                     "Deine Sprachauswahl für Tastenkürzel bleibt erhalten.",
                     "Die Live-Übersetzung braucht weniger Speicher.",
                     "Arabischer Text in Dokumenten läuft von rechts nach links.",
                     "Aktualisiere die App direkt oder lade das Update von GitHub herunter.")},
 'fr': {'window': 'Actualités',
        'eyebrow': 'Nouveautés',
        'title': "Bienvenue dans Click'n'Translate !",
        'body': 'Dans cette mise à jour',
        'telegram': 'Ouvrir Telegram',
        'github': 'Mettre une étoile au projet sur GitHub',
        'support': 'Merci pour votre soutien ! Retrouvez-nous sur Telegram et GitHub.',
        'checkbox': 'Ne plus afficher cette fenêtre',
        'guide': 'Voir le guide',
        'skip': 'Passer',
        'close': 'Commencer',
        'features': ("Ajoutez vos actions favorites au menu radial.",
                     "Les raccourcis conservent les langues choisies.",
                     "La traduction en direct utilise moins de mémoire.",
                     "Le texte arabe des documents se lit de droite à gauche.",
                     "Installez la mise à jour ici ou téléchargez-la sur GitHub.")},
 'zh': {'window': '更新',
        'eyebrow': '更新内容',
        'title': "欢迎使用 Click'n'Translate！",
        'body': '本次更新',
        'telegram': '打开 Telegram',
        'github': '在 GitHub 上为项目点亮星标',
        'support': '感谢你的支持！欢迎在 Telegram 和 GitHub 上关注我们。',
        'checkbox': '不再显示此窗口',
        'guide': '开始引导',
        'skip': '跳过',
        'close': '开始',
        'features': ("将常用操作添加到环形菜单。",
                     "切换界面语言时会保留快捷键的翻译语言设置。",
                     "实时翻译占用的内存更少。",
                     "文档中的阿拉伯语文本按从右到左的顺序显示。",
                     "在应用内更新，或从 GitHub 下载更新包。")},
 'pt': {'window': 'Notícias',
        'eyebrow': 'Novidades',
        'title': "Bem-vindo ao Click'n'Translate!",
        'body': 'Nesta atualização',
        'telegram': 'Abra Telegram',
        'github': 'Dê uma estrela ao projeto no GitHub',
        'support': 'Obrigado pelo apoio! Estamos no Telegram e no GitHub.',
        'checkbox': 'Não mostrar esta janela novamente',
        'guide': 'Conhecer o aplicativo',
        'skip': 'Pular',
        'close': 'Iniciar',
        'features': ("Adicione suas ações favoritas ao menu radial.",
                     "Os atalhos mantêm os idiomas escolhidos.",
                     "A tradução em tempo real usa menos memória.",
                     "O texto em árabe nos documentos é exibido da direita para a esquerda.",
                     "Atualize pelo aplicativo ou baixe a atualização no GitHub.")},
 'it': {'window': 'Novità',
        'eyebrow': 'Novità',
        'title': "Benvenuto in Click'n'Translate!",
        'body': 'In questo aggiornamento',
        'telegram': 'Apri Telegram',
        'github': 'Aggiungi una stella al progetto su GitHub',
        'support': 'Grazie per il sostegno! Ci trovi su Telegram e GitHub.',
        'checkbox': 'Non mostrare più questa finestra',
        'guide': 'Mostra la guida',
        'skip': 'Salta',
        'close': 'Avvia',
        'features': ("Aggiungi le tue azioni preferite al menu radiale.",
                     "Le scorciatoie mantengono le lingue scelte.",
                     "La traduzione in tempo reale usa meno memoria.",
                     "Nei documenti il testo arabo si legge da destra a sinistra.",
                     "Aggiorna dall’app o scarica il file da GitHub.")},
 'ar': {'window': 'الأخبار',
        'eyebrow': 'ما الجديد',
        'title': "مرحبًا بك في Click'n'Translate!",
        'body': 'في هذا التحديث',
        'telegram': 'فتح Telegram',
        'github': 'أضف نجمة للمشروع على GitHub',
        'support': 'شكرًا لدعمكم! تجدوننا على Telegram وGitHub.',
        'checkbox': 'عدم إظهار هذه النافذة مجددًا',
        'guide': 'عرّفني على التطبيق',
        'skip': 'تخطي',
        'close': 'ابدأ',
        'features': ("أضف إجراءاتك المفضلة إلى القائمة الدائرية.",
                     "تحتفظ اختصارات لوحة المفاتيح باللغات التي تختارها.",
                     "تستهلك الترجمة الفورية ذاكرة أقل.",
                     "يظهر النص العربي في المستندات من اليمين إلى اليسار.",
                     "حدّث التطبيق مباشرة أو نزّل التحديث من GitHub.")},
 'tr': {'window': 'Yenilikler',
        'eyebrow': 'Yenilikler',
        'title': "Click'n'Translate'e hoş geldiniz!",
        'body': 'Bu güncellemedeki yenilikler',
        'telegram': "Telegram'ı aç",
        'github': "GitHub'da projeye yıldız verin",
        'support': 'Desteğiniz için teşekkürler! Bizi Telegram ve GitHub’da bulabilirsiniz.',
        'checkbox': 'Bu pencereyi bir daha gösterme',
        'guide': 'Bana tanıt',
        'skip': 'Atla',
        'close': 'Başlat',
        'features': ("Sık kullandığınız işlemleri dairesel menüye ekleyin.",
                     "Klavye kısayolları seçtiğiniz dilleri korur.",
                     "Canlı çeviri daha az bellek kullanır.",
                     "Belgelerdeki Arapça metin sağdan sola gösterilir.",
                     "Uygulamadan güncelleyin veya dosyayı GitHub’dan indirin.")},
 'hi': {'window': 'नया क्या है',
        'eyebrow': 'नया क्या है',
        'title': "Click'n'Translate में आपका स्वागत है!",
        'body': 'इस अपडेट में नया',
        'telegram': 'Telegram खोलें',
        'github': 'GitHub पर प्रोजेक्ट को स्टार दें',
        'support': 'आपके समर्थन के लिए धन्यवाद! हम Telegram और GitHub पर हैं।',
        'checkbox': 'यह विंडो दोबारा न दिखाएँ',
        'guide': 'ऐप का परिचय दें',
        'skip': 'छोड़ें',
        'close': 'शुरू करें',
        'features': ("अपने पसंदीदा काम रेडियल मेन्यू में जोड़ें।",
                     "कीबोर्ड शॉर्टकट के लिए चुनी गई भाषाएँ बनी रहती हैं।",
                     "लाइव अनुवाद में अब कम मेमोरी लगती है।",
                     "दस्तावेज़ों में अरबी पाठ दाईं से बाईं ओर दिखता है।",
                     "ऐप में अपडेट करें या GitHub से फ़ाइल डाउनलोड करें।")},
 'id': {'window': 'Berita',
        'eyebrow': 'Yang baru',
        'title': "Selamat datang di Click'n'Translate!",
        'body': 'Dalam pembaruan ini',
        'telegram': 'Buka Telegram',
        'github': 'Beri bintang proyek di GitHub',
        'support': 'Terima kasih atas dukungannya! Temukan kami di Telegram dan GitHub.',
        'checkbox': 'Jangan tampilkan jendela ini lagi',
        'guide': 'Tunjukkan panduan',
        'skip': 'Lewati',
        'close': 'Mulai',
        'features': ("Tambahkan tindakan favorit Anda ke menu radial.",
                     "Pintasan keyboard menyimpan pilihan bahasa Anda.",
                     "Terjemahan langsung menggunakan lebih sedikit memori.",
                     "Teks Arab dalam dokumen tampil dari kanan ke kiri.",
                     "Perbarui dari aplikasi atau unduh berkas dari GitHub.")}}


def welcome_text(lang):
    return {
        **WELCOME_TEXT.get(lang, WELCOME_TEXT["en"]),
        "guide": GUIDE_SETUP_INTRO.get(lang, GUIDE_SETUP_INTRO["en"])[2],
    }


STARTUP_NEWS_TEXT = {
    language: {
        "window": copy["window"],
        "title": copy["eyebrow"],
        "intro": copy["body"],
        "continue": {'en': 'Got it', 'ru': 'Понятно', 'es': 'Entendido', 'de': 'Verstanden', 'fr': 'Compris', 'zh': '知道了',
            'pt': 'Entendi',
            'it': 'Capito',

            'ar': 'فهمت',

        'tr': 'Anladım',
        'hi': 'समझ गया',
        'id': 'Mengerti',
    }[language],
    }
    for language, copy in WELCOME_TEXT.items()
}


def startup_news_text(lang, version=None):
    """Accept the old version argument for callers using this presentation helper."""
    return dict(STARTUP_NEWS_TEXT.get(lang, STARTUP_NEWS_TEXT["en"]))


def startup_news_html(lang, version=None):
    from html import escape
    text = startup_news_text(lang)
    features = ''.join(f'<li>{escape(point)}</li>' for point in welcome_text(lang)['features'])
    return (
        f"<div style='line-height:1.35'>"
        f"<div style='font-size:18px;font-weight:800'>{escape(text['title'])}</div>"
        f"<p>{escape(text['intro'])}</p><ul>{features}</ul>"
        f"</div>"
    )


GUIDE_TEXT = {
    "en": {
        "progress": "{current}/{total}",
        "click_hint": "Click highlighted control",
        "read_hint": "Hover for details · Next",
        "document_hint": "Open icon · Next",
        "skip": "Next",
        "done_title": "Ready",
        "done_body": "You know the main controls now. The full FAQ stays under the info button.",
        "steps": [
            ("language", "Interface language", 'Flag changes app, settings, tray and help language. Choose a language in the panel. Arrows turn pages; × or Esc closes it. The flag stays highlighted while it is open.'),
            ("theme", "Theme", "Sun/moon switches dark and light themes."),
            ("help", "Help", "Info opens OCR, hotkeys and translator help."),
            ("shortcut_overview", "Your hotkeys", "These are your current hotkeys. Hover any one on the main screen for its full description. The mode row above sets a separate language pair for each translation action."),
            ("shortcut_copy", "Copy", "Select a screen area. OCR recognizes its text and copies it to the clipboard without translating it."),
            ("shortcut_ocr", "OCR Translate", "Select a screen area. OCR recognizes it, then translates it with the language pair saved for the OCR mode."),
            ("shortcut_fullscreen", "Fullscreen", "Captures the whole screen and places translations over visible text blocks, using the Screen mode's saved language pair."),
            ("shortcut_game", "Dynamic", "Press Ctrl+Alt+G, select one or more text areas, then Start. Translations keep updating in place; press the shortcut again to stop."),
            ("shortcut_selection", "Selection", "Select existing text in another app and press the shortcut you assigned in Settings. This mode translates it without changing the original selection."),
            ("shortcut_replace", "Replace", "Select editable text in another app and press its assigned shortcut. The same selection is replaced by its translation; if focus changed, the result is only copied."),
            ("shortcut_toggle", "Window", "Hides the app to its previous destination or restores it from the tray or taskbar. Translation hotkeys keep working while it is hidden."),
            ("document_translation", "Document translation", "Open the document icon for long text or a file. Paste, drop or attach a document, then translate everything or only the selected fragment. Long text in the main field also reveals an expand icon."),
            ("settings", "Settings", "Gear opens engines, history, updates and hotkeys."),
            ("ocr_engine", "OCR engine", "Choose Windows, Tesseract, EasyOCR or RapidOCR. Install each engine and its languages before recognition."),
            ("translator", "Translator", "Translator: Google online; Argos and Hy-MT offline."),
            ("result_window", "Result window", "Choose which translation actions open the result window. Unticked actions copy the result instead."),
            ("language_packages", "Language packages", "Install OCR languages and Argos directions here first. Only ready languages appear in selectors."),
            ("hotkeys", "Configure hotkeys", "If a shortcut is inconvenient, open Configure hotkeys. Click its field and press a new combination; press Esc to clear it. Changes apply immediately."),
            ("back_home", "Back home", 'Home returns to the main screen. The top pair translates typed text; each shortcut mode below keeps its own language pair. Use the flag to choose the interface language. Arrows turn language pages; × or Esc closes the panel.'),
        ],
    },
    "ru": {
        "progress": "{current}/{total}",
        "click_hint": "Нажмите выделенный элемент",
        "read_hint": "Наведите для справки · Далее",
        "document_hint": "Значок · Далее",
        "skip": "Далее",
        "done_title": "Готово",
        "done_body": "Готово. Полная справка - под кнопкой информации.",
        "steps": [
            ("language", "Язык интерфейса", 'Флаг меняет язык окна, настроек, трея и справки. Выберите язык на панели. Стрелки листают страницы; × или Esc закрывают выбор. Пока панель открыта, флаг подсвечен.'),
            ("theme", "Тема", "Солнце/луна переключает темную и светлую тему."),
            ("help", "Помощь", "Информация: OCR, хоткеи и переводчики."),
            ("shortcut_overview", "Ваши горячие клавиши", "Здесь показаны ваши текущие сочетания. Наведите курсор на любое из них — появится полное описание. В строке режимов выше для каждого действия задаётся своя пара языков."),
            ("shortcut_copy", "Копирование", "Выделите область экрана. OCR распознает текст и скопирует его в буфер без перевода."),
            ("shortcut_ocr", "OCR-перевод", "Выделите область экрана. OCR распознает её и переведёт с парой языков, сохранённой для режима OCR."),
            ("shortcut_fullscreen", "Экран", "Захватывает весь экран и накладывает перевод на видимые текстовые блоки, используя сохранённую пару режима «Экран»."),
            ("shortcut_game", "Динамический", "Нажмите Ctrl+Alt+G, выделите одну или несколько областей и запустите. Перевод обновляется на месте; повтор клавиш остановит режим."),
            ("shortcut_selection", "Выделение", "Выделите готовый текст в другой программе и нажмите сочетание, назначенное в настройках. Режим переведёт его, не изменяя исходное выделение."),
            ("shortcut_replace", "Замена", "Выделите редактируемый текст и нажмите назначенное сочетание. То же выделение заменится переводом; если фокус изменился, результат только скопируется."),
            ("shortcut_toggle", "Окно", "Скрывает программу туда, где она была, или возвращает её из трея либо панели задач. Пока окно скрыто, горячие клавиши перевода продолжают работать."),
            ("document_translation", "Перевод документов", "Значок документа открывает режим для длинного текста или файла. Вставьте, перетащите или прикрепите документ и переведите всё либо выделенный фрагмент. Если в главном поле больше двух строк, там появится значок разворота."),
            ("settings", "Настройки", "Шестеренка: движки, история, обновления и хоткеи."),
            ("ocr_engine", "OCR-движок", "Выберите Windows, Tesseract, EasyOCR или RapidOCR. До распознавания установите движок и нужные языки."),
            ("translator", "Переводчик", "Переводчик: Google онлайн, Argos и Hy-MT офлайн."),
            ("result_window", "Окно результата", "Выберите, после каких действий открывать окно результата. Для отключённых действий перевод копируется в буфер."),
            ("language_packages", "Языковые пакеты", "Здесь заранее ставятся языки OCR и направления Argos. В списках видны только готовые языки."),
            ("hotkeys", "Настроить клавиши", "Если сочетание неудобно, откройте «Настроить горячие клавиши». Нажмите его поле и введите новое сочетание; Esc очищает поле. Изменения применяются сразу."),
            ("back_home", "Назад домой", 'Домик возвращает на главный экран. Верхняя пара переводит введённый текст, а для каждого режима горячих клавиш ниже хранится своя пара языков. Нажмите флаг для выбора языка интерфейса. Стрелки листают языки; × или Esc закрывают панель.'),
        ],
    },
    "es": {
        "progress": "{current}/{total}",
        "click_hint": "Pulsa el control resaltado",
        "read_hint": "Pasa el ratón · Siguiente",
        "document_hint": "Icono · Siguiente",
        "skip": "Siguiente",
        "done_title": "Listo",
        "done_body": "Ya conoces los controles principales. La guía completa está en el botón de información.",
        "steps": [
            ("language", "Idioma", 'Bandera: ventana, ajustes, bandeja y ayuda. Elige un idioma en el panel. Las flechas cambian de página; × o Esc lo cierran. La bandera queda resaltada mientras está abierto.'),
            ("theme", "Tema", "Sol/luna cambia entre tema oscuro y claro."),
            ("help", "Ayuda", "Info: OCR, atajos y traductores."),
            ("shortcut_overview", "Tus atajos", "Aquí aparecen tus combinaciones actuales. Pasa el ratón por cualquiera para ver su descripción completa. La fila de modos guarda un par de idiomas independiente para cada acción."),
            ("shortcut_copy", "Copiar", "Selecciona un área de pantalla. OCR reconoce el texto y lo copia al portapapeles sin traducirlo."),
            ("shortcut_ocr", "OCR traducir", "Selecciona un área. OCR la reconoce y la traduce con el par de idiomas guardado para el modo OCR."),
            ("shortcut_fullscreen", "Pantalla", "Captura toda la pantalla y superpone traducciones sobre los bloques de texto visibles con el par guardado de Pantalla."),
            ("shortcut_game", "Dinámico", "Pulsa Ctrl+Alt+G, elige una o varias zonas y empieza. La traducción se actualiza en el lugar; repite el atajo para detenerla."),
            ("shortcut_selection", "Selección", "Selecciona texto en otra aplicación y pulsa el atajo que asignaste en Ajustes. Este modo lo traduce sin modificar la selección original."),
            ("shortcut_replace", "Reemplazar", "Selecciona texto editable y pulsa el atajo asignado. La misma selección se reemplaza; si cambió el foco, el resultado solo se copia."),
            ("shortcut_toggle", "Ventana", "Oculta la app en su ubicación anterior o la restaura desde la bandeja/barra de tareas. Los atajos siguen funcionando mientras está oculta."),
            ("document_translation", "Traducción de documentos", "Abre el icono de documento para texto largo o archivos. Pega, arrastra o adjunta un documento y traduce todo o solo el fragmento seleccionado. El texto largo del campo principal también muestra un icono para expandirlo."),
            ("settings", "Ajustes", "Engranaje: motores, historial, updates y atajos."),
            ("ocr_engine", "Motor OCR", "Elige Windows, Tesseract, EasyOCR o RapidOCR. Instala el motor y sus idiomas antes de reconocer texto."),
            ("translator", "Traductor", "Traductor: Google online; Argos y Hy-MT offline."),
            ("result_window", "Ventana de resultado", "Elige qué acciones abren la ventana de resultado. Las desmarcadas copian la traducción."),
            ("language_packages", "Paquetes de idioma", "Instala aquí idiomas OCR y direcciones Argos. Los selectores muestran solo los que están listos."),
            ("hotkeys", "Configurar atajos", "Si un atajo no te resulta cómodo, abre Configurar atajos. Pulsa su campo e introduce otra combinación; Esc lo borra. El cambio se aplica al instante."),
            ("back_home", "Volver", 'Vuelve a la pantalla principal. El par superior traduce el texto escrito; cada modo de atajo inferior conserva su propio par de idiomas. Pulsa la bandera para elegir el idioma de la interfaz. Las flechas cambian de página; × o Esc cierra el panel.'),
        ],
    },
    "de": {
        "progress": "{current}/{total}",
        "click_hint": "Markiertes Element anklicken",
        "read_hint": "Für Details zeigen · Weiter",
        "document_hint": "Symbol · Weiter",
        "skip": "Weiter",
        "done_title": "Fertig",
        "done_body": "Die wichtigsten Bedienelemente sind bekannt. Die komplette Hilfe bleibt im Info-Button.",
        "steps": [
            ("language", "Sprache", 'Flagge: Sprache für App, Tray und Hilfe. Sprache im Bereich wählen. Pfeile blättern; × oder Esc schließt ihn. Die Flagge bleibt hervorgehoben, solange er geöffnet ist.'),
            ("theme", "Design", "Sonne/Mond wechselt dunkel und hell."),
            ("help", "Hilfe", "Info: OCR, Hotkeys und Übersetzer."),
            ("shortcut_overview", "Ihre Hotkeys", "Hier stehen Ihre aktuellen Kombinationen. Zeigen Sie auf eine davon, um die vollständige Erklärung zu sehen. Die Moduszeile speichert für jede Übersetzungsaktion ein eigenes Sprachpaar."),
            ("shortcut_copy", "Kopieren", "Bildschirmbereich markieren. OCR erkennt den Text und kopiert ihn ohne Übersetzung in die Zwischenablage."),
            ("shortcut_ocr", "OCR-Übersetzen", "Bereich markieren. OCR erkennt und übersetzt ihn mit dem für den OCR-Modus gespeicherten Sprachpaar."),
            ("shortcut_fullscreen", "Bildschirm", "Erfasst den ganzen Bildschirm und legt Übersetzungen mit dem gespeicherten Bildschirm-Sprachpaar über sichtbare Textblöcke."),
            ("shortcut_game", "Dynamisch", "Ctrl+Alt+G drücken, einen oder mehrere Bereiche wählen und starten. Die Übersetzung aktualisiert sich dort; erneut drücken beendet sie."),
            ("shortcut_selection", "Auswahl", "Text in einer anderen App markieren und das in den Einstellungen zugewiesene Kürzel drücken. Der Modus übersetzt ihn, ohne die Auswahl zu ändern."),
            ("shortcut_replace", "Ersetzen", "Bearbeitbaren Text markieren und das zugewiesene Kürzel drücken. Dieselbe Auswahl wird ersetzt; bei geändertem Fokus wird das Ergebnis nur kopiert."),
            ("shortcut_toggle", "Fenster", "Blendet die App an ihrem vorherigen Ziel aus oder holt sie aus Tray/Taskleiste zurück. Hotkeys funktionieren auch im ausgeblendeten Zustand."),
            ("document_translation", "Dokumentübersetzung", "Öffnen Sie das Dokumentsymbol für lange Texte oder Dateien. Text einfügen oder Dokument ablegen/anhängen und alles oder nur die Auswahl übersetzen. Bei langem Text erscheint im Hauptfeld ebenfalls ein Erweitern-Symbol."),
            ("settings", "Einstellungen", "Zahnrad: Engines, Verlauf, Updates und Hotkeys."),
            ("ocr_engine", "OCR-Engine", "Windows, Tesseract, EasyOCR oder RapidOCR wählen. Engine und Sprachen vor der Erkennung installieren."),
            ("translator", "Übersetzer", "Übersetzer: Google online; Argos/Hy-MT offline."),
            ("result_window", "Ergebnisfenster", "Wählen Sie, welche Aktionen das Ergebnisfenster öffnen. Nicht markierte Aktionen kopieren die Übersetzung."),
            ("language_packages", "Sprachpakete", "OCR-Sprachen und Argos-Richtungen hier vorab installieren. Nur fertige Sprachen erscheinen in Listen."),
            ("hotkeys", "Hotkeys konfigurieren", "Ist ein Kürzel unpraktisch, öffnen Sie Hotkeys konfigurieren. Feld anklicken und neue Kombination drücken; Esc löscht sie. Änderungen gelten sofort."),
            ("back_home", "Zurück", 'Zurück zum Hauptbildschirm. Das obere Paar übersetzt eingegebenen Text; jedes Übersetzungs-Kürzel darunter behält sein eigenes Sprachpaar. Die Flagge öffnet die Sprachauswahl. Pfeile blättern; × oder Esc schließt den Bereich.'),
        ],
    },
    "fr": {
        "progress": "{current}/{total}",
        "click_hint": "Cliquez sur le contrôle surligné",
        "read_hint": "Survolez pour l'aide · Suivant",
        "document_hint": "Icône · Suivant",
        "skip": "Suivant",
        "done_title": "Prêt",
        "done_body": "Les contrôles principaux sont vus. L'aide complète reste dans le bouton info.",
        "steps": [
            ("language", "Langue", "Drapeau: langue de l'app, réglages et aide. Choisissez une langue dans le panneau. Les flèches changent de page ; × ou Esc le ferme. Le drapeau reste surligné tant qu’il est ouvert."),
            ("theme", "Thème", "Soleil/lune alterne sombre et clair."),
            ("help", "Aide", "Info: OCR, raccourcis et traducteurs."),
            ("shortcut_overview", "Vos raccourcis", "Voici vos combinaisons actuelles. Survolez-en une pour lire sa description complète. La ligne des modes garde une paire de langues distincte pour chaque action de traduction."),
            ("shortcut_copy", "Copier", "Sélectionnez une zone d’écran. L’OCR reconnaît le texte et le copie dans le presse-papiers sans le traduire."),
            ("shortcut_ocr", "OCR traduire", "Sélectionnez une zone. L’OCR la reconnaît puis la traduit avec la paire de langues enregistrée pour le mode OCR."),
            ("shortcut_fullscreen", "Écran", "Capture tout l’écran et superpose les traductions aux blocs de texte visibles avec la paire enregistrée du mode Écran."),
            ("shortcut_game", "Dynamique", "Appuyez sur Ctrl+Alt+G, choisissez une ou plusieurs zones puis lancez. La traduction s’actualise sur place ; le même raccourci l’arrête."),
            ("shortcut_selection", "Sélection", "Sélectionnez du texte dans une autre app et utilisez le raccourci attribué dans les réglages. Ce mode le traduit sans modifier la sélection."),
            ("shortcut_replace", "Remplacer", "Sélectionnez du texte modifiable et utilisez le raccourci attribué. La même sélection est remplacée ; si le focus change, le résultat est seulement copié."),
            ("shortcut_toggle", "Fenêtre", "Masque l’app à son emplacement précédent ou la restaure depuis la zone de notification/barre des tâches. Les raccourcis restent actifs quand elle est masquée."),
            ("document_translation", "Traduction de documents", "Ouvrez l’icône de document pour un long texte ou un fichier. Collez, déposez ou joignez le document, puis traduisez tout ou seulement la sélection. Un texte long dans le champ principal affiche aussi une icône d’agrandissement."),
            ("settings", "Réglages", "Engrenage: moteurs, historique, mises à jour."),
            ("ocr_engine", "Moteur OCR", "Choisissez Windows, Tesseract, EasyOCR ou RapidOCR. Installez le moteur et ses langues avant la reconnaissance."),
            ("translator", "Traducteur", "Traducteur: Google online; Argos/Hy-MT offline."),
            ("result_window", "Fenêtre de résultat", "Choisissez quelles actions ouvrent la fenêtre de résultat. Les actions décochées copient la traduction."),
            ("language_packages", "Modules de langue", "Installez ici les langues OCR et directions Argos. Seules les langues prêtes figurent dans les listes."),
            ("hotkeys", "Configurer les raccourcis", "Si un raccourci ne convient pas, ouvrez Configurer les raccourcis. Cliquez son champ et saisissez une autre combinaison ; Échap l’efface. Le changement est immédiat."),
            ("back_home", "Retour", 'Retour à l’écran principal. La paire supérieure traduit le texte saisi ; chaque mode de raccourci dessous conserve sa propre paire de langues. Le drapeau ouvre le choix de langue. Les flèches changent de page ; × ou Esc ferme le panneau.'),
        ],
    },
    "zh": {
        "progress": "{current}/{total}",
        "click_hint": "点击高亮控件",
        "read_hint": "悬停查看说明 · 下一步",
        "document_hint": "点击图标 · 下一步",
        "skip": "下一步",
        "done_title": "完成",
        "done_body": "你已经看过主要控件。完整帮助在信息按钮里。",
        "steps": [
            ("language", "界面语言", '点击旗帜。它会切换窗口、设置、托盘和帮助的语言。 在面板中选择语言。用箭头翻页，按 × 或 Esc 关闭。面板打开时，旗帜按钮保持高亮。'),
            ("theme", "主题", "点击太阳/月亮。这里切换深色和浅色主题。"),
            ("help", "帮助", "点击信息按钮。这里有 OCR、快捷键和翻译器说明。"),
            ("shortcut_overview", "你的快捷键", "这里显示当前组合键。将鼠标悬停在任意一项上可查看完整说明。上方模式栏会为每个翻译操作保存独立的语言对。"),
            ("shortcut_copy", "复制", "框选屏幕区域。OCR 会识别文字并复制到剪贴板，不进行翻译。"),
            ("shortcut_ocr", "OCR 翻译", "框选屏幕区域。OCR 识别后，会使用 OCR 模式保存的语言对进行翻译。"),
            ("shortcut_fullscreen", "全屏", "捕获整个屏幕，并使用“全屏”模式保存的语言对，将译文覆盖在可见文字块上。"),
            ("shortcut_game", "动态", "按 Ctrl+Alt+G，选择一个或多个文字区域后启动。译文会在原位置更新；再次按快捷键即可停止。"),
            ("shortcut_selection", "选择", "在其他应用中选中文字，然后按下你在设置中分配的快捷键。此模式只翻译，不修改原选区。"),
            ("shortcut_replace", "替换", "选中可编辑文字并按下已分配的快捷键。相同选区会被译文替换；如果焦点改变，则只复制结果。"),
            ("shortcut_toggle", "窗口", "将应用隐藏到原来的位置，或从托盘/任务栏恢复。应用隐藏时，翻译快捷键仍然有效。"),
            ("document_translation", "文档翻译", "长文本或文件请打开文档图标。可粘贴、拖放或附加文档，然后翻译全部内容或仅翻译选中片段。主输入框中的长文本也会显示展开图标。"),
            ("settings", "设置", "点击齿轮。引擎、历史、更新和快捷键都在这里。"),
            ("ocr_engine", "OCR 引擎", "选择 Windows、Tesseract、EasyOCR 或 RapidOCR。识别前请先安装引擎和所需语言。"),
            ("translator", "翻译器", "打开翻译器。Google 在线；Argos 和 Hy-MT 可离线使用。"),
            ("result_window", "结果窗口", "选择哪些翻译操作显示结果窗口。未勾选的操作会复制译文。"),
            ("language_packages", "语言包", "请先在这里安装 OCR 语言和 Argos 翻译方向。下拉列表只显示已就绪的语言。"),
            ("hotkeys", "设置快捷键", "如果组合键不方便，请打开“设置快捷键”。点击对应输入框并按下新组合；按 Esc 可清除。更改会立即生效。"),
            ("back_home", "返回主页", '返回主界面。上方语言对用于输入文本；下方每个快捷键模式都会保存自己独立的语言对。 点击旗帜选择界面语言。用箭头翻页，按 × 或 Esc 关闭面板。'),
        ],
    },

    'pt': {'progress': '{current}/{total}',
     'click_hint': 'Clique no controle destacado',
     'read_hint': 'Passe o mouse para ver detalhes · Próximo',
     'document_hint': 'Abra o ícone · Avançar',
     'skip': 'Avançar',
     'done_title': 'Pronto',
     'done_body': 'Você conhece os controles principais agora. O FAQ completo fica no botão de '
                  'informações.',
     'steps': [('language',
                'Idioma da interface',
                'A bandeira altera o idioma do aplicativo, das configurações, do menu da bandeja e da ajuda. Escolha um idioma no painel. As setas mudam a página; × ou Esc fecha o painel. A bandeira fica destacada enquanto ele está aberto.'),
               ('theme', 'Tema', 'Sol/lua alterna temas claros e escuros.'),
               ('help',
                'Ajuda',
                'O botão de informações abre a ajuda sobre OCR, atalhos e tradutores.'),
               ('shortcut_overview',
                'Seus atalhos',
                'Estas são suas atalhos atuais. Passe o mouse sobre qualquer um na tela principal para '
                'ver sua descrição completa. A linha de modo acima define um par de idiomas separado '
                'para cada ação de tradução.'),
               ('shortcut_copy',
                'Copiar',
                'Selecione uma área da tela. OCR reconhece seu texto e o copia para a área de '
                'transferência sem traduzi-lo.'),
               ('shortcut_ocr',
                'Traduzir área',
                'Selecione uma área da tela. O OCR o reconhece e depois o traduz com o par de idiomas '
                'salvo para o modo OCR.'),
               ('shortcut_fullscreen',
                'Tela cheia',
                'Captura a tela inteira e coloca traduções sobre blocos de texto visíveis, usando o '
                'par de idiomas salvo no modo Tela.'),
               ('shortcut_game',
                'Dinâmico',
                'Pressione Ctrl+Alt+G, selecione uma ou mais áreas de texto e depois Iniciar. As '
                'traduções continuam sendo atualizadas; pressione o atalho novamente para parar.'),
               ('shortcut_selection',
                'Seleção',
                'Selecione o texto existente em outro aplicativo e pressione o atalho atribuído em '
                'Configurações. Este modo traduz sem alterar a seleção original.'),
               ('shortcut_replace',
                'Substituir',
                'Selecione o texto editável em outro aplicativo e pressione o atalho atribuído. A '
                'mesma seleção é substituída pela sua tradução; se o foco for alterado, o resultado '
                'será apenas copiado.'),
               ('shortcut_toggle',
                'Janela',
                'Oculta o aplicativo no destino usado anteriormente ou o restaura pela bandeja ou '
                'barra de tarefas. Os atalhos de tradução continuam funcionando com a janela oculta.'),
               ('document_translation',
                'Tradução de documentos',
                'Abra o ícone do documento para um texto longo ou um arquivo. Cole, solte ou anexe um '
                'documento e traduza tudo ou apenas o fragmento selecionado. O texto longo no campo '
                'principal também revela um ícone de expansão.'),
               ('settings', 'Configurações', 'O Gear abre motores, histórico, atualizações e atalhos.'),
               ('ocr_engine',
                'Mecanismo de OCR',
                'Escolha Windows, Tesseract, EasyOCR ou RapidOCR. Instale cada mecanismo e seus '
                'idiomas antes do reconhecimento.'),
               ('translator', 'Tradutor', 'Tradutor: Google on-line; Argos e Hy-MT off-line.'),
               ('result_window',
                'Janela de resultados',
                'Escolha quais ações de tradução abrem a janela de resultados. As ações desmarcadas '
                'copiam o resultado.'),
               ('language_packages',
                'Pacotes de idiomas',
                'Instale aqui os idiomas de OCR e os pares de idiomas do Argos. Os seletores mostram '
                'apenas os idiomas disponíveis.'),
               ('hotkeys',
                'Configurar atalhos',
                'Se um atalho for inconveniente, abra Configurar atalhos. Clique no seu campo e '
                'pressione uma nova combinação; pressione Esc para limpá-lo. As alterações aplicam-se '
                'imediatamente.'),
               ('back_home',
                'Voltar ao início',
                'Home retorna à tela principal. O par superior traduz o texto digitado; cada modo de atalho abaixo mantém seu próprio par de idiomas. A bandeira abre a escolha do idioma. As setas mudam a página; × ou Esc fecha o painel.')]},
    'it': {'progress': '{current}/{total}',
     'click_hint': 'Fare clic sul controllo evidenziato',
     'read_hint': 'Passa il mouse per i dettagli · Avanti',
     'document_hint': 'Apri l’icona · Avanti',
     'skip': 'Avanti',
     'done_title': 'Pronto',
     'done_body': 'Adesso conosci i controlli principali. Le domande frequenti complete si trovano '
                  'sotto il pulsante informazioni.',
     'steps': [('language',
                'Lingua dell’interfaccia',
                'La bandiera cambia la lingua dell’app, delle impostazioni, del menu nell’area di notifica e della guida. Scegli una lingua nel pannello. Le frecce cambiano pagina; × o Esc lo chiude. La bandiera resta evidenziata finché è aperto.'),
               ('theme', 'Tema', 'Sole/Luna alterna i temi chiaro e scuro.'),
               ('help',
                'Aiuto',
                'Il pulsante informazioni apre la guida a OCR, scorciatoie e traduttori.'),
               ('shortcut_overview',
                'Le tue scorciatoie',
                'Questi sono le scorciatoie attuali. Passa il mouse su uno qualsiasi della schermata '
                'principale per visualizzarne la descrizione completa. La riga della modalità sopra '
                'imposta una coppia linguistica separata per ogni azione di traduzione.'),
               ('shortcut_copy',
                'Copia',
                "Seleziona un'area dello schermo. L'OCR ne riconosce il testo e lo copia negli appunti "
                'senza tradurlo.'),
               ('shortcut_ocr',
                'Traduci area',
                "Seleziona un'area dello schermo. L'OCR lo riconosce, quindi lo traduce con la coppia "
                'linguistica salvata per la modalità OCR.'),
               ('shortcut_fullscreen',
                'Schermo intero',
                "Cattura l'intero schermo e inserisce le traduzioni su blocchi di testo visibili, "
                'utilizzando la coppia linguistica salvata della modalità Schermo.'),
               ('shortcut_game',
                'Dinamico',
                'Premere Ctrl+Alt+G, selezionare una o più aree di testo, quindi Avvia. Le traduzioni '
                'continuano ad essere aggiornate; premere nuovamente la scorciatoia per interrompere.'),
               ('shortcut_selection',
                'Selezione',
                "Seleziona il testo esistente in un'altra app e premi la scorciatoia assegnata in "
                'Impostazioni. Questa modalità lo traduce senza modificare la selezione originale.'),
               ('shortcut_replace',
                'Sostituisci',
                "Seleziona il testo modificabile in un'altra app e premi la scorciatoia assegnata. La "
                'stessa selezione è sostituita dalla sua traduzione; se il focus è cambiato, il '
                'risultato viene solo copiato.'),
               ('shortcut_toggle',
                'Finestra',
                'Nasconde l’app nella destinazione usata in precedenza oppure la ripristina dall’area '
                'di notifica o dalla barra delle applicazioni. Le scorciatoie di traduzione continuano '
                'a funzionare con la finestra nascosta.'),
               ('document_translation',
                'Traduzione di documenti',
                "Apri l'icona del documento per un testo lungo o un file. Incolla, rilascia o allega "
                'un documento, quindi traduci tutto o solo il frammento selezionato. Il testo lungo '
                "nel campo principale rivela anche un'icona di espansione."),
               ('settings',
                'Impostazioni',
                'Gear apre motori, cronologia, aggiornamenti e scorciatoie.'),
               ('ocr_engine',
                "Motore dell'OCR",
                'Scegli Windows, Tesseract, EasyOCR o RapidOCR. Installare ciascun motore e le '
                'relative lingue prima del riconoscimento.'),
               ('translator', 'Traduttore', 'Traduttore: Google in linea; Argos e Hy-MT offline.'),
               ('result_window',
                'Finestra dei risultati',
                'Scegli quali azioni di traduzione aprono la finestra dei risultati. Le azioni '
                'deselezionate copiano invece il risultato.'),
               ('language_packages',
                'Pacchetti lingua',
                'Installa qui le lingue OCR e le coppie di lingue Argos. I selettori mostrano solo le '
                'lingue disponibili.'),
               ('hotkeys',
                'Configura scorciatoie',
                'Se una scorciatoia è scomoda, apri Configura scorciatoie. Fare clic sul suo campo e '
                'premere una nuova combinazione; premere Esc per cancellarlo. Le modifiche si '
                'applicano immediatamente.'),
               ('back_home',
                'Torna alla schermata principale',
                'L’icona Home torna alla schermata principale. La coppia superiore traduce il testo digitato; ciascuna modalità di scorciatoia riportata di seguito mantiene la propria coppia linguistica. La bandiera apre la scelta della lingua. Le frecce cambiano pagina; × o Esc chiude il pannello.')]},

    'ar': {'progress': '{current}/{total}',
     'click_hint': 'انقر على العنصر المميز',
     'read_hint': 'مرّر المؤشر للتفاصيل · التالي',
     'document_hint': 'افتح الأيقونة · التالي',
     'skip': 'التالي',
     'done_title': 'جاهز',
     'done_body': 'تعرفت الآن على العناصر الرئيسية. يمكنك الرجوع إلى الأسئلة الشائعة من زر المعلومات.',
     'steps': [('language',
                'لغة الواجهة',
                'يغيّر العلم لغة التطبيق والإعدادات وقائمة علبة النظام والمساعدة. اختر لغة من اللوحة. تنقّل بالأسهم بين الصفحات، وأغلقها بزر × أو Esc. يظل زر العلم مميزًا أثناء فتحها.'),
               ('theme', 'المظهر', 'تبدّل أيقونة الشمس والقمر بين المظهرين الداكن والفاتح.'),
               ('help',
                'المساعدة',
                'يفتح زر المعلومات تعليمات التعرف على النص والاختصارات والمترجمين.'),
               ('shortcut_overview',
                'اختصاراتك',
                'هذه اختصاراتك الحالية. مرّر المؤشر فوق أي اختصار في الشاشة الرئيسية لقراءة وصفه '
                'الكامل. يحدد صف الأوضاع أعلاه لغتي ترجمة مستقلتين لكل إجراء.'),
               ('shortcut_copy',
                'نسخ',
                'حدد منطقة من الشاشة ليتعرف التطبيق على نصها وينسخه إلى الحافظة دون ترجمة.'),
               ('shortcut_ocr',
                'ترجمة منطقة',
                'حدد منطقة من الشاشة ليتعرف التطبيق على نصها ثم يترجمه باللغتين المحفوظتين لوضع ترجمة '
                'المنطقة.'),
               ('shortcut_fullscreen',
                'الشاشة كاملة',
                'يلتقط الشاشة كاملة ويضع الترجمات فوق النصوص الظاهرة باستخدام لغتي الترجمة المحفوظتين '
                'لوضع الشاشة.'),
               ('shortcut_game',
                'مستمر',
                'اضغط Ctrl+Alt+G، وحدد منطقة نصية أو أكثر، ثم اضغط «ابدأ». تتجدد الترجمات في مكانها؛ '
                'اضغط الاختصار مرة أخرى للإيقاف.'),
               ('shortcut_selection',
                'التحديد',
                'حدد نصًا في تطبيق آخر ثم اضغط الاختصار الذي اخترته في الإعدادات. يُترجم النص دون '
                'تغيير التحديد الأصلي.'),
               ('shortcut_replace',
                'الاستبدال',
                'حدد نصًا قابلًا للتحرير في تطبيق آخر واضغط اختصاره. يُستبدل التحديد نفسه بترجمته؛ '
                'وإذا انتقل التركيز إلى مكان آخر، تُنسخ الترجمة فقط.'),
               ('shortcut_toggle',
                'النافذة',
                'يخفي التطبيق إلى الوجهة السابقة أو يستعيده من علبة النظام أو شريط المهام. تظل '
                'اختصارات الترجمة تعمل وهو مخفي.'),
               ('document_translation',
                'ترجمة المستندات',
                'افتح أيقونة المستند لترجمة نص طويل أو ملف. الصق مستندًا أو أسقطه أو أرفقه، ثم ترجم '
                'المستند كله أو الجزء المحدد منه. يظهر أيضًا زر التوسيع عند إدخال نص طويل في الحقل '
                'الرئيسي.'),
               ('settings', 'الإعدادات', 'يفتح الترس إعدادات المحركات والسجل والتحديثات والاختصارات.'),
               ('ocr_engine',
                'محرك التعرف على النص',
                'اختر Windows أو Tesseract أو EasyOCR أو RapidOCR. ثبّت المحرك ولغاته قبل بدء التعرف '
                'على النص.'),
               ('translator', 'المترجم', 'المترجم: Google عبر الإنترنت؛ وArgos وHy-MT دون اتصال.'),
               ('result_window',
                'نافذة النتيجة',
                'اختر إجراءات الترجمة التي تفتح نافذة النتيجة. إذا لم يُحدد الإجراء، تُنسخ نتيجته '
                'بدلًا من فتح النافذة.'),
               ('language_packages',
                'حزم اللغات',
                'ثبّت لغات التعرف على النص واتجاهات Argos هنا أولًا. لا تظهر في القوائم إلا اللغات '
                'الجاهزة.'),
               ('hotkeys',
                'ضبط الاختصارات',
                'إذا كان الاختصار غير مريح، افتح «ضبط الاختصارات». انقر حقله واضغط مجموعة مفاتيح '
                'جديدة، أو اضغط Esc لمسحه. تُطبق التغييرات فورًا.'),
               ('back_home',
                'العودة للرئيسية',
                'يعيدك زر الرئيسية إلى الشاشة الرئيسية. اللغتان في الأعلى تخصان النص المُدخل، ولكل وضع من الاختصارات أدناه لغتا ترجمة مستقلتان. اضغط العلم لاختيار لغة الواجهة. تنقّل بالأسهم بين صفحات اللغات، وأغلق اللوحة بزر × أو Esc.')]},

    'tr': {'progress': '{current}/{total}',
     'click_hint': 'Vurgulanan kontrole tıklayın',
     'read_hint': 'Ayrıntılar için üzerine gelin · İleri',
     'document_hint': 'Simgeyi açın · İleri',
     'skip': 'İleri',
     'done_title': 'Hazır',
     'done_body': "Artık temel kontrolleri biliyorsunuz. Tüm SSS'lere bilgi düğmesinden "
                  'ulaşabilirsiniz.',
     'steps': [('language',
                'Arayüz dili',
                'Bayrak; uygulama, ayarlar, tepsi ve yardım dilini değiştirir. Panelden dil seçin. Oklar sayfaları değiştirir; × veya Esc kapatır. Panel açıkken bayrak vurgulanır.'),
               ('theme', 'Tema', 'Güneş/ay simgesi koyu ve açık temalar arasında geçiş yapar.'),
               ('help', 'Yardım', 'Bilgi düğmesi OCR, kısayol ve çevirmen yardımını açar.'),
               ('shortcut_overview',
                'Kısayollarınız',
                'Bunlar mevcut kısayollarınızdır. Tam açıklama için ana ekranda üzerlerine gelin. '
                'Üstteki mod satırı, her çeviri işlemi için ayrı dil çifti belirler.'),
               ('shortcut_copy',
                'Kopyala',
                'Bir ekran alanı seçin. OCR metni tanır ve çevirmeden panoya kopyalar.'),
               ('shortcut_ocr',
                'OCR çevirisi',
                'Bir ekran alanı seçin. OCR metni tanır ve OCR modu için kaydedilen dil çiftiyle '
                'çevirir.'),
               ('shortcut_fullscreen',
                'Tam ekran',
                'Tüm ekranı yakalar ve Ekran modunun dil çiftiyle çevirileri görünen metin bloklarının '
                'üzerine yerleştirir.'),
               ('shortcut_game',
                'Dinamik',
                "Ctrl+Alt+G'ye basın, bir veya daha fazla metin alanı seçip Başlat'a tıklayın. "
                'Çeviriler yerinde güncellenir; durdurmak için kısayola tekrar basın.'),
               ('shortcut_selection',
                'Seçim',
                "Başka bir uygulamada metin seçip Ayarlar'da atadığınız kısayola basın. Bu mod özgün "
                'seçimi değiştirmeden çevirir.'),
               ('shortcut_replace',
                'Değiştir',
                'Başka bir uygulamada düzenlenebilir metin seçip atanan kısayola basın. Seçim '
                'çevirisiyle değiştirilir; odak değişmişse sonuç yalnızca kopyalanır.'),
               ('shortcut_toggle',
                'Pencere',
                'Uygulamayı önceki konumuna gizler veya tepsiden ya da görev çubuğundan geri getirir. '
                'Gizliyken çeviri kısayolları çalışmaya devam eder.'),
               ('document_translation',
                'Belge çevirisi',
                'Uzun metin veya dosya için belge simgesini açın. Belgeyi yapıştırın, bırakın ya da '
                'ekleyin; tümünü veya seçili kısmı çevirin. Ana alandaki uzun metin de genişletme '
                'simgesini gösterir.'),
               ('settings',
                'Ayarlar',
                'Dişli; motorları, geçmişi, güncellemeleri ve kısayolları açar.'),
               ('ocr_engine',
                'OCR motoru',
                'Windows, Tesseract, EasyOCR veya RapidOCR seçin. Tanımadan önce motoru ve dillerini '
                'kurun.'),
               ('translator', 'Çevirmen', 'Çevirmen: Google çevrimiçi; Argos ve Hy-MT çevrimdışı.'),
               ('result_window',
                'Sonuç penceresi',
                'Hangi çeviri işlemlerinin sonuç penceresini açacağını seçin. İşaretlenmeyenler sonucu '
                'kopyalar.'),
               ('language_packages',
                'Dil paketleri',
                'Önce buradan OCR dillerini ve Argos yönlerini kurun. Seçicilerde yalnızca hazır '
                'diller görünür.'),
               ('hotkeys',
                'Kısayolları ayarla',
                "Bir kısayol uygun değilse Kısayolları ayarla'yı açın. Alanına tıklayıp yeni tuşlara "
                "basın; silmek için Esc'ye basın. Değişiklikler hemen uygulanır."),
               ('back_home',
                'Ana ekrana dön',
                'Ana ekran düğmesi ana ekrana döner. Üstteki çift yazılan metni çevirir; aşağıdaki her kısayol modu kendi dil çiftini saklar. Arayüz dili için bayrağa tıklayın. Oklar dil sayfalarını değiştirir; × veya Esc paneli kapatır.')]},
    'hi': {'progress': '{current}/{total}',
     'click_hint': 'हाइलाइट किए नियंत्रण पर क्लिक करें',
     'read_hint': 'जानकारी के लिए माउस रखें · अगला',
     'document_hint': 'आइकन खोलें · अगला',
     'skip': 'अगला',
     'done_title': 'तैयार',
     'done_body': 'अब आप मुख्य नियंत्रण जान गए हैं। पूरे सवाल-जवाब जानकारी बटन में मिलेंगे।',
     'steps': [('language',
                'इंटरफ़ेस की भाषा',
                'झंडे से ऐप, सेटिंग्स, ट्रे और सहायता की भाषा बदलती है। पैनल में भाषा चुनें। तीरों से पेज बदलें; × या Esc से बंद करें। पैनल खुला हो तो झंडा हाइलाइट रहता है।'),
               ('theme', 'थीम', 'सूरज/चाँद से हल्की और गहरी थीम बदलें।'),
               ('help', 'सहायता', 'जानकारी बटन OCR, शॉर्टकट और अनुवादक की सहायता खोलता है।'),
               ('shortcut_overview',
                'आपके शॉर्टकट',
                'ये आपके मौजूदा शॉर्टकट हैं। पूरा विवरण देखने के लिए मुख्य स्क्रीन पर उन पर माउस रखें। '
                'ऊपर की मोड पंक्ति हर अनुवाद क्रिया की अलग भाषा जोड़ी तय करती है।'),
               ('shortcut_copy',
                'कॉपी करें',
                'स्क्रीन का क्षेत्र चुनें। OCR टेक्स्ट पहचानकर बिना अनुवाद किए क्लिपबोर्ड पर कॉपी करता '
                'है।'),
               ('shortcut_ocr',
                'OCR अनुवाद',
                'स्क्रीन का क्षेत्र चुनें। OCR उसे पहचानकर OCR मोड में सहेजी भाषा जोड़ी से अनुवाद करता '
                'है।'),
               ('shortcut_fullscreen',
                'पूरी स्क्रीन',
                'पूरी स्क्रीन कैप्चर करके स्क्रीन मोड की सहेजी भाषा जोड़ी से अनुवाद दिखाई देने वाले '
                'टेक्स्ट खंडों पर रखता है।'),
               ('shortcut_game',
                'गतिशील',
                'Ctrl+Alt+G दबाएँ, एक या अधिक टेक्स्ट क्षेत्र चुनें, फिर शुरू करें दबाएँ। अनुवाद वहीं '
                'अपडेट होते रहेंगे; रोकने के लिए शॉर्टकट दोबारा दबाएँ।'),
               ('shortcut_selection',
                'चयन',
                'दूसरे ऐप में टेक्स्ट चुनें और सेटिंग्स में तय शॉर्टकट दबाएँ। यह मोड मूल चयन बदले बिना '
                'अनुवाद करता है।'),
               ('shortcut_replace',
                'बदलें',
                'दूसरे ऐप में संपादन योग्य टेक्स्ट चुनें और उसका शॉर्टकट दबाएँ। चयन अनुवाद से बदल जाता '
                'है; फ़ोकस बदल गया हो तो परिणाम सिर्फ़ कॉपी होता है।'),
               ('shortcut_toggle',
                'विंडो',
                'ऐप को पिछली जगह छिपाता है या ट्रे/टास्कबार से वापस लाता है। छिपे होने पर भी अनुवाद '
                'शॉर्टकट काम करते हैं।'),
               ('document_translation',
                'दस्तावेज़ अनुवाद',
                'लंबे टेक्स्ट या फ़ाइल के लिए दस्तावेज़ आइकन खोलें। दस्तावेज़ चिपकाएँ, छोड़ें या '
                'जोड़ें, फिर पूरा या चुना भाग अनुवाद करें। मुख्य बॉक्स में लंबा टेक्स्ट होने पर '
                'विस्तार आइकन भी दिखता है।'),
               ('settings', 'सेटिंग्स', 'गियर से इंजन, इतिहास, अपडेट और शॉर्टकट खोलें।'),
               ('ocr_engine',
                'OCR इंजन',
                'Windows, Tesseract, EasyOCR या RapidOCR चुनें। पहचान से पहले इंजन और उसकी भाषाएँ '
                'इंस्टॉल करें।'),
               ('translator', 'अनुवादक', 'अनुवादक: Google ऑनलाइन; Argos और Hy-MT ऑफ़लाइन।'),
               ('result_window',
                'परिणाम विंडो',
                'चुनें किन अनुवाद क्रियाओं पर परिणाम विंडो खुले। बिना टिक वाली क्रियाएँ परिणाम कॉपी '
                'करेंगी।'),
               ('language_packages',
                'भाषा पैकेज',
                'पहले यहाँ OCR भाषाएँ और Argos की भाषा जोड़ियाँ इंस्टॉल करें। चयन सूचियों में सिर्फ़ '
                'तैयार भाषाएँ दिखती हैं।'),
               ('hotkeys',
                'शॉर्टकट सेट करें',
                'शॉर्टकट सुविधाजनक न हो तो शॉर्टकट सेट करें खोलें। उसके बॉक्स में क्लिक करके नई '
                'कुंजियाँ दबाएँ; हटाने के लिए Esc दबाएँ। बदलाव तुरंत लागू होंगे।'),
               ('back_home',
                'मुख्य स्क्रीन पर लौटें',
                'होम से मुख्य स्क्रीन पर लौटें। ऊपर की भाषा जोड़ी लिखे टेक्स्ट के लिए है; नीचे हर शॉर्टकट मोड अपनी भाषा जोड़ी रखता है। इंटरफ़ेस की भाषा चुनने के लिए झंडा दबाएँ। तीरों से भाषा पेज बदलें; × या Esc से पैनल बंद करें।')]},
    'id': {'progress': '{current}/{total}',
     'click_hint': 'Klik kontrol yang disorot',
     'read_hint': 'Arahkan untuk detail · Berikutnya',
     'document_hint': 'Buka ikon · Berikutnya',
     'skip': 'Berikutnya',
     'done_title': 'Siap',
     'done_body': 'Kini Anda mengenal kontrol utama. FAQ lengkap tetap tersedia melalui tombol info.',
     'steps': [('language',
                'Bahasa antarmuka',
                'Bendera mengganti bahasa aplikasi, pengaturan, baki sistem, dan bantuan. Pilih bahasa di panel. Panah mengganti halaman; × atau Esc menutupnya. Bendera tetap disorot selama panel terbuka.'),
               ('theme', 'Tema', 'Matahari/bulan beralih antara tema gelap dan terang.'),
               ('help', 'Bantuan', 'Info membuka bantuan OCR, pintasan, dan penerjemah.'),
               ('shortcut_overview',
                'Pintasan Anda',
                'Ini adalah pintasan Anda saat ini. Arahkan kursor ke pintasan di beranda untuk '
                'deskripsi lengkap. Baris mode di atas mengatur pasangan bahasa terpisah untuk setiap '
                'tindakan terjemahan.'),
               ('shortcut_copy',
                'Salin',
                'Pilih area layar. OCR mengenali teksnya dan menyalinnya ke papan klip tanpa '
                'menerjemahkan.'),
               ('shortcut_ocr',
                'Terjemahan OCR',
                'Pilih area layar. OCR mengenali lalu menerjemahkannya dengan pasangan bahasa yang '
                'disimpan untuk mode OCR.'),
               ('shortcut_fullscreen',
                'Layar penuh',
                'Menangkap seluruh layar dan menempatkan terjemahan di atas blok teks dengan pasangan '
                'bahasa mode Layar.'),
               ('shortcut_game',
                'Dinamis',
                'Tekan Ctrl+Alt+G, pilih satu atau beberapa area teks, lalu Mulai. Terjemahan '
                'diperbarui di tempat; tekan pintasan lagi untuk berhenti.'),
               ('shortcut_selection',
                'Pilihan',
                'Pilih teks di aplikasi lain dan tekan pintasan yang diatur di Pengaturan. Mode ini '
                'menerjemahkan tanpa mengubah teks asli.'),
               ('shortcut_replace',
                'Ganti',
                'Pilih teks yang dapat diedit di aplikasi lain dan tekan pintasannya. Pilihan diganti '
                'dengan terjemahan; jika fokus berubah, hasil hanya disalin.'),
               ('shortcut_toggle',
                'Jendela',
                'Menyembunyikan aplikasi ke tujuan sebelumnya atau memulihkannya dari baki sistem atau '
                'bilah tugas. Pintasan terjemahan tetap bekerja saat tersembunyi.'),
               ('document_translation',
                'Terjemahan dokumen',
                'Buka ikon dokumen untuk teks panjang atau berkas. Tempel, letakkan, atau lampirkan '
                'dokumen, lalu terjemahkan semuanya atau bagian pilihan. Teks panjang di kolom utama '
                'juga menampilkan ikon perluas.'),
               ('settings', 'Pengaturan', 'Roda gigi membuka mesin, riwayat, pembaruan, dan pintasan.'),
               ('ocr_engine',
                'Mesin OCR',
                'Pilih Windows, Tesseract, EasyOCR, atau RapidOCR. Pasang mesin dan bahasanya sebelum '
                'pengenalan.'),
               ('translator', 'Penerjemah', 'Penerjemah: Google daring; Argos dan Hy-MT luring.'),
               ('result_window',
                'Jendela hasil',
                'Pilih tindakan terjemahan yang membuka jendela hasil. Tindakan yang tidak dicentang '
                'menyalin hasil.'),
               ('language_packages',
                'Paket bahasa',
                'Pasang bahasa OCR dan arah Argos di sini terlebih dahulu. Hanya bahasa yang siap '
                'muncul di pemilih.'),
               ('hotkeys',
                'Atur pintasan',
                'Jika pintasan tidak nyaman, buka Atur pintasan. Klik kolomnya dan tekan kombinasi '
                'baru; tekan Esc untuk menghapus. Perubahan langsung berlaku.'),
               ('back_home',
                'Kembali ke beranda',
                'Beranda kembali ke layar utama. Pasangan di atas menerjemahkan teks ketikan; setiap mode pintasan di bawah menyimpan pasangan bahasanya sendiri. Klik bendera untuk memilih bahasa antarmuka. Panah mengganti halaman bahasa; × atau Esc menutup panel.')]},
}


GUIDE_TOUR_EXTRAS = {
    "en": {
        "main_translate": ("Send translation", "The arrow sends text from the main field for translation, like the send button in a messenger."),
        "shadow_mode": ("Shadow mode", "This bottom button hides the full window and leaves the compact translator available."),
        "autostart": ("Start with Windows", "Enable this so Click'n'Translate is ready after you sign in."),
        "start_minimized": ("Start in shadow mode", "Enable this so automatic startup opens the compact shadow view instead of the full window."),
        "actions_panel": ("Settings actions", "Clear cache removes temporary files; Reset restores behaviour settings without changing the interface language; Update checks releases. The second row opens language packages and both histories; the last row opens hotkeys."),
        "settings_page_updates": ("More settings", "Open Translation and OCR for engines, selected-text translation and result window behaviour."),
        "ocr_behavior": ("OCR behaviour", "Here you control window visibility, frozen or dimmed capture, clipboard restoration and quiet notifications."),
        "export_settings": ("Export settings", "Save your complete configuration to a JSON file for backup or another computer."),
        "import_settings": ("Import settings", "Restore a configuration file. The interface returns to the first settings page afterwards."),
        "bug_report": ("Bug report", "Creates a safe diagnostic folder and opens it. Describe the problem and send the ZIP to the developer via Telegram or GitHub."),
        "settings_page_game": ("Dynamic translation settings", "Open the Dynamic translation tab to configure and start translation of changing screen areas."),
        "game_controls": ("Dynamic mode", "Choose its language pair, refresh interval and overlay opacity. It can pause when the bound app is inactive and optionally keep the original text visible."),
        "settings_page_main": ("General settings", "Open the General settings tab to return to engines, startup options and history."),
    },
    "ru": {
        "main_translate": ("Отправить на перевод", "Стрелка отправляет текст из главного поля на перевод — как кнопка отправки в мессенджере."),
        "shadow_mode": ("Режим тени", "Нижняя кнопка скрывает полное окно и оставляет компактный переводчик."),
        "autostart": ("Запуск вместе с ОС", "Включите, чтобы Click'n'Translate был готов сразу после входа в Windows."),
        "start_minimized": ("Запуск в режиме тени", "Включите, чтобы при автозапуске открывался компактный режим тени, а не полное окно."),
        "actions_panel": ("Кнопки настроек", "«Очистить кэш» удаляет временные файлы; «Сброс» возвращает настройки поведения, но не меняет язык интерфейса; «Обновление» проверяет релизы. Ниже — языковые пакеты, обе истории и настройка горячих клавиш."),
        "settings_page_updates": ("Дополнительные настройки", "Откройте вкладку «Перевод и OCR»: здесь движки, перевод выделения и поведение результата."),
        "ocr_behavior": ("Поведение OCR", "Здесь настраиваются видимость окна, заморозка или затемнение захвата, восстановление буфера и тихие уведомления."),
        "export_settings": ("Экспорт настроек", "Сохраните всю конфигурацию в JSON для резервной копии или переноса на другой компьютер."),
        "import_settings": ("Импорт настроек", "Восстановите конфигурацию из файла. После импорта настройки откроются с первой страницы."),
        "bug_report": ("Баг-репорт", "Создаёт безопасную папку с диагностикой и открывает её. Опишите проблему и отправьте ZIP разработчику в Telegram или GitHub."),
        "settings_page_game": ("Настройки динамического перевода", "Во вкладке «Динамический перевод» можно настроить и запустить перевод меняющегося текста на экране."),
        "game_controls": ("Динамический режим", "Выберите пару языков, частоту обновления и прозрачность. Режим можно ставить на паузу, когда целевое окно неактивно, и показывать исходный текст."),
        "settings_page_main": ("Основные настройки", "Откройте вкладку «Основные настройки», чтобы вернуться к движкам, запуску и истории."),
    },
    "es": {
        "main_translate": ("Enviar traducción", "La flecha envía el texto del campo principal, como el botón de enviar de un chat."),
        "shadow_mode": ("Modo sombra", "El botón inferior oculta la ventana completa y deja disponible el traductor compacto."),
        "autostart": ("Iniciar con Windows", "Actívalo para que Click'n'Translate esté listo al iniciar sesión."),
        "start_minimized": ("Iniciar en modo sombra", "Actívalo para que el inicio automático abra la vista compacta."),
        "actions_panel": ("Acciones de ajustes", "Borrar caché elimina temporales; Restablecer recupera el comportamiento sin cambiar el idioma; Actualizar busca versiones. Debajo están paquetes, historiales y atajos."),
        "settings_page_updates": ("Más ajustes", "Abre Traducción y OCR para los motores, la selección y la ventana de resultados."),
        "ocr_behavior": ("Comportamiento OCR", "Controla visibilidad, captura congelada u oscurecida, restauración del portapapeles y avisos silenciosos."),
        "export_settings": ("Exportar ajustes", "Guarda toda la configuración en JSON para copiarla o usarla en otro equipo."),
        "import_settings": ("Importar ajustes", "Restaura un archivo de configuración y vuelve a la primera página."),
        "bug_report": ("Informe de error", "Crea y abre una carpeta de diagnóstico segura. Describe el fallo y envía el ZIP por Telegram o GitHub."),
        "settings_page_game": ("Ajustes de traducción dinámica", "Abre la pestaña Traducción dinámica para configurar e iniciar la traducción de zonas que cambian."),
        "game_controls": ("Modo dinámico", "Elige idiomas, intervalo y opacidad. Puede pausarse cuando la aplicación vinculada está inactiva y mostrar el original."),
        "settings_page_main": ("Ajustes generales", "Abre la pestaña Ajustes generales para volver a motores, inicio e historiales."),
    },
    "de": {
        "main_translate": ("Übersetzung senden", "Der Pfeil sendet den Text wie die Senden-Taste in einem Messenger."),
        "shadow_mode": ("Schattenmodus", "Die untere Taste blendet das große Fenster aus und lässt den kompakten Übersetzer verfügbar."),
        "autostart": ("Mit Windows starten", "Aktivieren, damit Click'n'Translate nach der Anmeldung bereit ist."),
        "start_minimized": ("Im Schattenmodus starten", "Aktivieren, damit der Autostart die kompakte Ansicht öffnet."),
        "actions_panel": ("Einstellungsaktionen", "Cache leeren entfernt Temporäres; Zurücksetzen stellt Verhalten wieder her, ohne die Sprache zu ändern; Aktualisieren sucht Releases. Darunter: Pakete, Verläufe und Hotkeys."),
        "settings_page_updates": ("Weitere Einstellungen", "Übersetzung und OCR enthält Engines, Auswahlübersetzung und Ergebnisfenster."),
        "ocr_behavior": ("OCR-Verhalten", "Hier steuern Sie Sichtbarkeit, eingefrorene oder abgedunkelte Aufnahme, Zwischenablage und stille Hinweise."),
        "export_settings": ("Einstellungen exportieren", "Die komplette Konfiguration als JSON sichern oder auf einen anderen PC übertragen."),
        "import_settings": ("Einstellungen importieren", "Eine Konfiguration laden; danach erscheint wieder die erste Seite."),
        "bug_report": ("Fehlerbericht", "Erstellt und öffnet einen sicheren Diagnoseordner. Problem beschreiben und ZIP per Telegram oder GitHub senden."),
        "settings_page_game": ("Dynamische Übersetzung", "Im Tab Dynamische Übersetzung lässt sich die Übersetzung wechselnder Bildschirmbereiche einstellen und starten."),
        "game_controls": ("Dynamischer Modus", "Sprachpaar, Intervall und Deckkraft wählen. Bei inaktiver Ziel-App pausieren und Originaltext anzeigen sind optional."),
        "settings_page_main": ("Allgemeine Einstellungen", "Der Tab Allgemeine Einstellungen führt zu Engines, Startoptionen und Verläufen zurück."),
    },
    "fr": {
        "main_translate": ("Envoyer la traduction", "La flèche envoie le texte comme le bouton d’envoi d’une messagerie."),
        "shadow_mode": ("Mode ombre", "Le bouton inférieur masque la grande fenêtre et garde le traducteur compact disponible."),
        "autostart": ("Démarrer avec Windows", "Activez cette option pour que Click'n'Translate soit prêt à la connexion."),
        "start_minimized": ("Démarrer en mode ombre", "Activez-la pour que le démarrage automatique ouvre la vue compacte."),
        "actions_panel": ("Actions des réglages", "Vider le cache supprime les temporaires ; Réinitialiser restaure le comportement sans changer la langue ; Mise à jour cherche les versions. Dessous : modules, historiques et raccourcis."),
        "settings_page_updates": ("Autres réglages", "Traduction et OCR contient les moteurs, la sélection et la fenêtre de résultat."),
        "ocr_behavior": ("Comportement OCR", "Réglez visibilité, capture figée ou assombrie, restauration du presse-papiers et notifications discrètes."),
        "export_settings": ("Exporter les réglages", "Enregistrez toute la configuration en JSON pour une sauvegarde ou un autre PC."),
        "import_settings": ("Importer les réglages", "Restaurez un fichier de configuration puis revenez à la première page."),
        "bug_report": ("Rapport de bug", "Crée et ouvre un dossier de diagnostic sûr. Décrivez le bug et envoyez le ZIP par Telegram ou GitHub."),
        "settings_page_game": ("Réglages de traduction dynamique", "L’onglet Traduction dynamique permet de régler et lancer la traduction des zones qui changent."),
        "game_controls": ("Mode dynamique", "Choisissez langues, fréquence et opacité. Il peut se mettre en pause quand l’application liée est inactive et afficher l’original."),
        "settings_page_main": ("Réglages généraux", "L’onglet Réglages généraux revient aux moteurs, au démarrage et aux historiques."),
    },
    "zh": {
        "main_translate": ("发送翻译", "箭头会像聊天软件的发送按钮一样提交主输入框中的文字。"),
        "shadow_mode": ("影子模式", "底部按钮会隐藏完整窗口，并保留紧凑翻译器。"),
        "autostart": ("随 Windows 启动", "启用后，登录系统时 Click'n'Translate 会自动就绪。"),
        "start_minimized": ("以影子模式启动", "启用后，自动启动时会打开紧凑视图。"),
        "actions_panel": ("设置操作", "清理缓存会删除临时文件；重置会恢复行为设置但保留界面语言；更新会检查新版本。下方还有语言包、两种历史记录和快捷键。"),
        "settings_page_updates": ("更多设置", "打开“翻译与 OCR”选项卡，设置引擎、选区翻译和结果窗口。"),
        "ocr_behavior": ("OCR 行为", "可设置窗口可见性、冻结或变暗捕获画面、恢复剪贴板和静默通知。"),
        "export_settings": ("导出设置", "将完整配置保存为 JSON，以便备份或迁移到另一台电脑。"),
        "import_settings": ("导入设置", "从文件恢复配置；完成后会返回设置第一页。"),
        "bug_report": ("错误报告", "创建并打开安全的诊断文件夹。请描述问题，并通过 Telegram 或 GitHub 发送 ZIP。"),
        "settings_page_game": ("动态翻译设置", "打开“动态翻译”选项卡，配置并启动屏幕区域中变化文字的翻译。"),
        "game_controls": ("动态模式", "选择语言对、刷新间隔和透明度；还可在绑定应用失去焦点时暂停，并显示原文。"),
        "settings_page_main": ("常规设置", "打开“常规设置”选项卡，返回引擎、启动选项和历史记录。"),
    },

    'pt': {'main_translate': ('Enviar tradução',
                        'A seta envia o texto do campo principal para tradução, como o botão enviar de '
                        'um messenger.'),
     'shadow_mode': ('Modo sombra',
                     'Este botão inferior oculta toda a janela e deixa disponível o tradutor '
                     'compacto.'),
     'autostart': ('Iniciar com o Windows',
                   "Habilite isto para que Click'n'Translate esteja pronto após você entrar."),
     'start_minimized': ('Iniciar no modo sombra',
                         'Habilite isto para que a inicialização automática abra a visualização de '
                         'sombra compacta em vez da janela completa.'),
     'actions_panel': ('Ações de configurações',
                       'Limpar cache remove arquivos temporários; Redefinir restaura as configurações '
                       'de comportamento sem alterar o idioma da interface; Atualizar verificações de '
                       'lançamentos. A segunda linha abre pacotes de idiomas e ambos os históricos; a '
                       'última linha abre atalhos.'),
     'settings_page_updates': ('Mais configurações',
                               'Abra Tradução e OCR para configurar os mecanismos, a tradução de texto '
                               'selecionado e o comportamento do resultado.'),
     'ocr_behavior': ('Comportamento de OCR',
                      'Aqui você controla a visibilidade da janela, captura congelada ou esmaecida, '
                      'restauração da área de transferência e notificações silenciosas.'),
     'export_settings': ('Exportar configurações',
                         'Salve sua configuração completa em um arquivo JSON para backup ou em outro '
                         'computador.'),
     'import_settings': ('Importar configurações',
                         'Restaure um arquivo de configuração. A interface retorna à primeira página '
                         'de configurações posteriormente.'),
     'bug_report': ('Relatar problema',
                    'Cria uma pasta de diagnóstico segura e a abre. Descreva o problema e envie o ZIP '
                    'ao desenvolvedor via Telegram ou GitHub.'),
     'settings_page_game': ('Configurações de tradução dinâmica',
                            'Abra a guia Tradução dinâmica para configurar e iniciar a tradução de '
                            'áreas variáveis da tela.'),
     'game_controls': ('Modo dinâmico',
                       'Escolha seu par de idiomas, intervalo de atualização e opacidade da '
                       'sobreposição. Ele pode pausar quando o aplicativo vinculado estiver inativo e, '
                       'opcionalmente, manter o texto original visível.'),
     'settings_page_main': ('Configurações gerais',
                            'Abra a guia Configurações gerais para retornar aos mecanismos, opções de '
                            'inicialização e histórico.')},
    'it': {'main_translate': ('Invia traduzione',
                        'La freccia invia il testo dal campo principale per la traduzione, come il '
                        'pulsante di invio in un messenger.'),
     'shadow_mode': ('Modalità ombra',
                     "Questo pulsante in basso nasconde l'intera finestra e lascia disponibile il "
                     'traduttore compatto.'),
     'autostart': ('Avvia con Windows',
                   "Abilitalo in modo che Click'n'Translate sia pronto dopo aver effettuato "
                   "l'accesso."),
     'start_minimized': ('Avvia in modalità ombra',
                         "Abilita questa opzione in modo che l'avvio automatico apra la vista ombra "
                         'compatta invece della finestra intera.'),
     'actions_panel': ('Azioni delle impostazioni',
                       'Cancella cache rimuove i file temporanei; Reset ripristina le impostazioni del '
                       "comportamento senza modificare la lingua dell'interfaccia; L'aggiornamento "
                       'controlla le versioni. La seconda riga apre i pacchetti lingua ed entrambe le '
                       "cronologie; l'ultima riga apre le scorciatoie."),
     'settings_page_updates': ('Più impostazioni',
                               'Apri Traduzione e OCR per configurare motori, traduzione del testo '
                               'selezionato e comportamento del risultato.'),
     'ocr_behavior': ("Comportamento dell'OCR",
                      "Qui puoi controllare la visibilità della finestra, l'acquisizione bloccata o "
                      'oscurata, il ripristino degli appunti e le notifiche silenziose.'),
     'export_settings': ('Esporta impostazioni',
                         'Salva la configurazione completa in un file JSON per il backup o su un altro '
                         'computer.'),
     'import_settings': ('Importa impostazioni',
                         "Ripristinare un file di configurazione. Successivamente l'interfaccia "
                         'ritorna alla prima pagina delle impostazioni.'),
     'bug_report': ('Segnala un problema',
                    'Crea una cartella diagnostica sicura e la apre. Descrivi il problema e invia lo '
                    'ZIP allo sviluppatore tramite Telegram o GitHub.'),
     'settings_page_game': ('Impostazioni di traduzione dinamica',
                            'Apri la scheda Traduzione dinamica per configurare e avviare la '
                            'traduzione delle aree variabili dello schermo.'),
     'game_controls': ('Modalità dinamica',
                       "Scegli la coppia linguistica, l'intervallo di aggiornamento e l'opacità della "
                       "sovrapposizione. Può essere messo in pausa quando l'app associata è inattiva "
                       'e, facoltativamente, mantenere visibile il testo originale.'),
     'settings_page_main': ('Impostazioni generali',
                            'Apri la scheda Impostazioni generali per tornare ai motori, alle opzioni '
                            'di avvio e alla cronologia.')},

    'ar': {'main_translate': ('إرسال للترجمة',
                        'يرسل السهم النص من الحقل الرئيسي للترجمة، مثل زر الإرسال في تطبيقات '
                        'المحادثة.'),
     'shadow_mode': ('الوضع المصغر',
                     'يخفي هذا الزر السفلي النافذة الكاملة ويُبقي المترجم المصغر متاحًا.'),
     'autostart': ('التشغيل مع Windows',
                   "فعّل هذا الخيار ليكون Click'n'Translate جاهزًا بعد تسجيل الدخول."),
     'start_minimized': ('البدء بالوضع المصغر',
                         'يفتح التشغيل التلقائي واجهة الوضع المصغر بدلًا من النافذة الكاملة عند تفعيل '
                         'هذا الخيار.'),
     'actions_panel': ('إجراءات الإعدادات',
                       'يحذف «مسح الذاكرة المؤقتة» الملفات المؤقتة، ويعيد «إعادة الضبط» إعدادات السلوك '
                       'دون تغيير لغة الواجهة، ويفحص «التحديث» الإصدارات. يفتح الصف الثاني حزم اللغات '
                       'وسجلي النسخ والترجمة؛ ويفتح الصف الأخير الاختصارات.'),
     'settings_page_updates': ('مزيد من الإعدادات',
                               'افتح «الترجمة والتعرف على النص» لضبط المحركات وترجمة النص المحدد وسلوك '
                               'نافذة النتيجة.'),
     'ocr_behavior': ('سلوك التعرف على النص',
                      'اضبط هنا ظهور النافذة وتجميد الشاشة أو تعتيمها أثناء الالتقاط واستعادة الحافظة '
                      'والإشعارات الهادئة.'),
     'export_settings': ('تصدير الإعدادات',
                         'احفظ إعداداتك الكاملة في ملف JSON للنسخ الاحتياطي أو لنقلها إلى جهاز آخر.'),
     'import_settings': ('استيراد الإعدادات',
                         'استعد الإعدادات من ملف. تعود الواجهة بعد الاستيراد إلى أول صفحة من '
                         'الإعدادات.'),
     'bug_report': ('تقرير مشكلة',
                    'ينشئ مجلد تشخيص آمنًا ويفتحه. صف المشكلة وأرسل ملف ZIP إلى المطور عبر Telegram أو '
                    'GitHub.'),
     'settings_page_game': ('إعدادات الترجمة المستمرة',
                            'افتح تبويب الترجمة المستمرة لضبط ترجمة المناطق المتغيرة على الشاشة '
                            'وتشغيلها.'),
     'game_controls': ('الوضع المستمر',
                       'اختر لغتي الترجمة وفترة التحديث وعتامة الطبقة. يمكن إيقاف الترجمة مؤقتًا عند '
                       'عدم نشاط التطبيق المرتبط، مع خيار إبقاء النص الأصلي ظاهرًا.'),
     'settings_page_main': ('الإعدادات العامة',
                            'افتح تبويب الإعدادات العامة للعودة إلى المحركات وخيارات بدء التشغيل '
                            'والسجل.')},

    'tr': {'main_translate': ('Çeviriye gönder',
                        'Ok, ana alandaki metni mesajlaşma uygulamasındaki gönder düğmesi gibi '
                        'çeviriye gönderir.'),
     'shadow_mode': ('Gölge modu',
                     'Alttaki bu düğme tam pencereyi gizler ve küçük çevirmeni kullanılabilir '
                     'bırakır.'),
     'autostart': ('Windows ile başlat',
                   "Oturum açtığınızda Click'n'Translate'in hazır olması için etkinleştirin."),
     'start_minimized': ('Gölge modunda başlat',
                         'Otomatik başlangıçta tam pencere yerine küçük gölge görünümünü açar.'),
     'actions_panel': ('Ayar işlemleri',
                       'Önbelleği temizle geçici dosyaları siler; Sıfırla arayüz dilini koruyarak '
                       'davranış ayarlarını geri yükler; Güncelle sürümleri denetler. İkinci satır dil '
                       'paketlerini ve iki geçmişi açar; son satır kısayolları açar.'),
     'settings_page_updates': ('Diğer ayarlar',
                               'Motorlar, seçili metin çevirisi ve sonuç penceresi davranışı için '
                               "Çeviri ve OCR'ı açın."),
     'ocr_behavior': ('OCR davranışı',
                      'Pencere görünürlüğünü, dondurulmuş veya karartılmış yakalamayı, panoyu geri '
                      'yüklemeyi ve sessiz bildirimleri buradan ayarlayın.'),
     'export_settings': ('Ayarları dışa aktar',
                         'Yedekleme veya başka bilgisayar için tüm yapılandırmanızı JSON dosyasına '
                         'kaydedin.'),
     'import_settings': ('Ayarları içe aktar',
                         'Bir yapılandırma dosyasını geri yükleyin. Ardından ilk ayarlar sayfası '
                         'açılır.'),
     'bug_report': ('Hata raporu',
                    "Güvenli bir tanılama klasörü oluşturup açar. Sorunu açıklayıp ZIP'i Telegram veya "
                    'GitHub üzerinden geliştiriciye gönderin.'),
     'settings_page_game': ('Dinamik çeviri ayarları',
                            'Değişen ekran alanlarının çevirisini ayarlayıp başlatmak için Dinamik '
                            'çeviri sekmesini açın.'),
     'game_controls': ('Dinamik mod',
                       'Dil çiftini, yenileme aralığını ve katman opaklığını seçin. Bağlı uygulama '
                       'etkin değilken duraklatılabilir ve özgün metin isteğe bağlı gösterilebilir.'),
     'settings_page_main': ('Genel ayarlar',
                            'Motorlara, başlangıç seçeneklerine ve geçmişe dönmek için Genel ayarlar '
                            'sekmesini açın.')},
    'hi': {'main_translate': ('अनुवाद के लिए भेजें',
                        'तीर मुख्य बॉक्स का टेक्स्ट अनुवाद के लिए भेजता है, जैसे चैट ऐप का भेजें बटन।'),
     'shadow_mode': ('छाया मोड', 'नीचे का यह बटन पूरी विंडो छिपाकर छोटा अनुवादक उपलब्ध रखता है।'),
     'autostart': ('Windows के साथ शुरू करें',
                   "इसे चालू करें ताकि साइन इन करते ही Click'n'Translate तैयार मिले।"),
     'start_minimized': ('छाया मोड में शुरू करें',
                         'चालू करने पर अपने आप शुरू होते समय पूरी विंडो की जगह छोटा छाया दृश्य '
                         'खुलेगा।'),
     'actions_panel': ('सेटिंग्स क्रियाएँ',
                       'कैश साफ़ करें अस्थायी फ़ाइलें हटाता है; रीसेट इंटरफ़ेस की भाषा बदले बिना '
                       'व्यवहार सेटिंग्स लौटाता है; अपडेट नए संस्करण जाँचता है। दूसरी पंक्ति भाषा '
                       'पैकेज और दोनों इतिहास खोलती है; आखिरी पंक्ति शॉर्टकट खोलती है।'),
     'settings_page_updates': ('अन्य सेटिंग्स',
                               'इंजन, चुने टेक्स्ट के अनुवाद और परिणाम विंडो के व्यवहार के लिए अनुवाद '
                               'और OCR खोलें।'),
     'ocr_behavior': ('OCR का व्यवहार',
                      'यहाँ विंडो की दृश्यता, स्थिर या मंद कैप्चर, क्लिपबोर्ड बहाली और शांत सूचनाएँ तय '
                      'करें।'),
     'export_settings': ('सेटिंग्स निर्यात करें',
                         'बैकअप या दूसरे कंप्यूटर के लिए पूरी सेटिंग्स JSON फ़ाइल में सहेजें।'),
     'import_settings': ('सेटिंग्स आयात करें',
                         'सेटिंग्स फ़ाइल बहाल करें। इसके बाद सेटिंग्स का पहला पेज खुलेगा।'),
     'bug_report': ('बग रिपोर्ट',
                    'सुरक्षित निदान फ़ोल्डर बनाकर खोलता है। समस्या लिखकर ZIP डेवलपर को Telegram या '
                    'GitHub से भेजें।'),
     'settings_page_game': ('गतिशील अनुवाद की सेटिंग्स',
                            'बदलते स्क्रीन क्षेत्रों का अनुवाद सेट करने और शुरू करने के लिए गतिशील '
                            'अनुवाद टैब खोलें।'),
     'game_controls': ('गतिशील मोड',
                       'भाषा जोड़ी, अपडेट अंतराल और परत की अपारदर्शिता चुनें। जुड़ा ऐप निष्क्रिय होने '
                       'पर रुक सकता है और मूल टेक्स्ट भी दिखा सकता है।'),
     'settings_page_main': ('सामान्य सेटिंग्स',
                            'इंजन, स्टार्टअप विकल्प और इतिहास पर लौटने के लिए सामान्य सेटिंग्स टैब '
                            'खोलें।')},
    'id': {'main_translate': ('Kirim untuk diterjemahkan',
                        'Panah mengirim teks dari kolom utama untuk diterjemahkan, seperti tombol '
                        'kirim di aplikasi pesan.'),
     'shadow_mode': ('Mode bayangan',
                     'Tombol bawah ini menyembunyikan jendela penuh dan membiarkan penerjemah ringkas '
                     'tersedia.'),
     'autostart': ('Mulai bersama Windows', "Aktifkan agar Click'n'Translate siap setelah Anda masuk."),
     'start_minimized': ('Mulai dalam mode bayangan',
                         'Aktifkan agar mulai otomatis membuka tampilan bayangan ringkas, bukan '
                         'jendela penuh.'),
     'actions_panel': ('Tindakan pengaturan',
                       'Bersihkan cache menghapus berkas sementara; Reset memulihkan pengaturan '
                       'perilaku tanpa mengubah bahasa antarmuka; Pembaruan memeriksa rilis. Baris '
                       'kedua membuka paket bahasa dan kedua riwayat; baris terakhir membuka '
                       'pintasan.'),
     'settings_page_updates': ('Pengaturan lainnya',
                               'Buka Terjemahan dan OCR untuk mesin, terjemahan teks pilihan, dan '
                               'perilaku jendela hasil.'),
     'ocr_behavior': ('Perilaku OCR',
                      'Di sini Anda mengatur visibilitas jendela, tangkapan beku atau redup, pemulihan '
                      'papan klip, dan notifikasi senyap.'),
     'export_settings': ('Ekspor pengaturan',
                         'Simpan seluruh konfigurasi ke berkas JSON untuk cadangan atau komputer '
                         'lain.'),
     'import_settings': ('Impor pengaturan',
                         'Pulihkan berkas konfigurasi. Antarmuka kembali ke halaman pengaturan pertama '
                         'setelahnya.'),
     'bug_report': ('Laporan bug',
                    'Membuat folder diagnostik aman dan membukanya. Jelaskan masalah dan kirim ZIP ke '
                    'pengembang melalui Telegram atau GitHub.'),
     'settings_page_game': ('Pengaturan terjemahan dinamis',
                            'Buka tab Terjemahan dinamis untuk mengatur dan memulai terjemahan area '
                            'layar yang berubah.'),
     'game_controls': ('Mode dinamis',
                       'Pilih pasangan bahasa, interval penyegaran, dan opasitas lapisan. Mode dapat '
                       'dijeda saat aplikasi terkait tidak aktif dan dapat menampilkan teks asli.'),
     'settings_page_main': ('Pengaturan umum',
                            'Buka tab Pengaturan umum untuk kembali ke mesin, opsi mulai, dan '
                            'riwayat.')},
}


for _guide_lang, _bodies in {
    'en': ('Startup, history, tooltips, updates, result window behaviour, interface scale and result text size.',
           'Choose OCR and translation engines, API connections, selection behaviour and language packages.',
           'Clear cache, reset or update the app; export or import settings, create a bug report, or configure hotkeys.'),
    'ru': ('Запуск, история, подсказки, обновления, поведение окна результата, масштаб интерфейса и размер текста.',
           'Движки OCR и перевода, API-подключения, работа с выделением и языковые пакеты.',
           'Очистка кэша, сброс и обновление; экспорт, импорт, баг-репорт и настройка горячих клавиш.'),
    'es': ('Inicio, historial, ayudas, actualizaciones, ventana de resultado, escala y tamaño del texto.',
           'Motores OCR y de traducción, conexiones API, selección y paquetes de idioma.',
           'Borrar caché, restablecer y actualizar; exportar, importar, informe de errores y atajos.'),
    'de': ('Start, Verlauf, Hinweise, Updates, Ergebnisfenster, Skalierung und Textgröße.',
           'OCR- und Übersetzungsdienste, API-Verbindungen, Textauswahl und Sprachpakete.',
           'Cache löschen, zurücksetzen und aktualisieren; Export, Import, Fehlerbericht und Tastenkürzel.'),
    'fr': ('Démarrage, historique, aides, mises à jour, fenêtre de résultat, échelle et taille du texte.',
           'Moteurs OCR et traduction, connexions API, sélection et modules de langue.',
           'Vider le cache, réinitialiser et mettre à jour ; export, import, rapport de bug et raccourcis.'),
    'zh': ('启动、历史、提示、更新、结果窗口、界面缩放和结果文字大小。',
           'OCR 和翻译引擎、API 连接、文本选择和语言包。',
           '清除缓存、重置、更新、导出、导入、错误报告和快捷键设置。'),

    'pt': ('Inicialização, histórico, dicas de ferramentas, atualizações, comportamento da janela de '
     'resultados, escala da interface e tamanho do texto do resultado.',
     'Escolha mecanismos de OCR e tradução, conexões API, comportamento de seleção e pacotes de '
     'idiomas.',
     'Limpe o cache, redefina ou atualize o aplicativo; exporte ou importe configurações, crie um '
     'relatório de bug ou configure atalhos.'),
    'it': ('Avvio, cronologia, descrizioni comandi, aggiornamenti, comportamento della finestra dei '
     "risultati, scala dell'interfaccia e dimensione del testo dei risultati.",
     'Scegli OCR e motori di traduzione, connessioni API, comportamento di selezione e pacchetti '
     'lingua.',
     "Svuota cache, reimposta o aggiorna l'app; esportare o importare impostazioni, creare una "
     'segnalazione di bug o configurare le scorciatoie.'),

    'ar': ('بدء التشغيل والسجل والتلميحات والتحديثات وسلوك نافذة النتيجة وتكبير الواجهة وحجم نص النتيجة.',
     'اختر محركات التعرف والترجمة واتصالات API وسلوك التحديد وحزم اللغات.',
     'امسح الذاكرة المؤقتة أو أعد ضبط التطبيق أو حدّثه؛ وصدّر الإعدادات أو استوردها، أو أنشئ تقرير '
     'مشكلة، أو اضبط الاختصارات.'),

    'tr': ('Başlangıç, geçmiş, ipuçları, güncellemeler, sonuç penceresi davranışı, arayüz ölçeği ve sonuç '
     'metin boyutu.',
     'OCR ve çeviri motorlarını, API bağlantılarını, seçim davranışını ve dil paketlerini seçin.',
     'Önbelleği temizleyin, sıfırlayın veya güncelleyin; ayarları dışa/içe aktarın, hata raporu '
     'oluşturun veya kısayolları ayarlayın.'),
    'hi': ('स्टार्टअप, इतिहास, संकेत, अपडेट, परिणाम विंडो व्यवहार, इंटरफ़ेस स्केल और परिणाम टेक्स्ट का आकार।',
     'OCR और अनुवाद इंजन, API कनेक्शन, चयन व्यवहार और भाषा पैकेज चुनें।',
     'कैश साफ़ करें, रीसेट या अपडेट करें; सेटिंग्स आयात/निर्यात करें, बग रिपोर्ट बनाएँ या शॉर्टकट सेट '
     'करें।'),
    'id': ('Mulai, riwayat, petunjuk, pembaruan, perilaku jendela hasil, skala antarmuka, dan ukuran teks '
     'hasil.',
     'Pilih mesin OCR dan terjemahan, koneksi API, perilaku pilihan, dan paket bahasa.',
     'Bersihkan cache, reset atau perbarui aplikasi; ekspor/impor pengaturan, buat laporan bug, atau '
     'atur pintasan.'),
}.items():
    for _key, _body in zip(('settings_page_main', 'settings_page_updates', 'actions_panel'), _bodies):
        _title = GUIDE_TOUR_EXTRAS[_guide_lang][_key][0]
        GUIDE_TOUR_EXTRAS[_guide_lang][_key] = (_title, _body)

from settings_guide_content import engine_path, guide_updates, COPY as SETTINGS_GUIDE_COPY
for _guide_language in GUIDE_TOUR_EXTRAS:
    GUIDE_TOUR_EXTRAS[_guide_language].update(guide_updates(_guide_language))
    for _action, _body_index in (('settings_page_main', 1), ('settings_page_updates', 2)):
        _title = GUIDE_TOUR_EXTRAS[_guide_language][_action][0]
        GUIDE_TOUR_EXTRAS[_guide_language][_action] = (_title, SETTINGS_GUIDE_COPY[_guide_language][_body_index])
GUIDE_TOUR_ORDER = GUIDE_SETUP_ORDER


def _current_settings_captions(language, text):
    # Guide prose has plain text, while Qt may wrap Arabic labels with
    # directional markers. Match the catalog entry before those are added.
    from settings_window import SETTINGS_TEXT
    from engine_center import text as center_text
    labels = SETTINGS_TEXT.get(language, SETTINGS_TEXT['en'])
    text = text.replace(labels['hotkeys'], hotkey_language_text(language, 'hotkey_section'))
    # Keep ordinary mentions of packages, e.g. the Windows language packs.
    return text.replace(labels['ocr_language_packs'] + '</span>', center_text(language, 'title') + '</span>')


def guide_text(lang):
    language = lang if lang in GUIDE_TEXT else "en"
    base = GUIDE_TEXT[language]
    existing = {action: (action, title, body) for action, title, body in base["steps"]}
    extras = GUIDE_TOUR_EXTRAS.get(language, GUIDE_TOUR_EXTRAS["en"])
    steps = []
    for action in GUIDE_TOUR_ORDER:
        if action == "settings":
            title, body, _button = GUIDE_SETUP_INTRO[language]
            steps.append((action, title, body))
        elif action in GUIDE_SETTING_STEPS:
            key = {"notifications": "copy_notification",
                   "game_pause_when_inactive": "game_pause_inactive",
                   "game_show_original_text": "game_show_original"}.get(action, action)
            title = settings_text(language, key)
            steps.append((action, title, setting_body(language, action)))
        elif action == 'language_packages':
            from engine_center import text as center_text
            steps.append((action, center_text(language, 'title'), center_text(language, 'intro')))
        elif action == 'hotkeys' and action in existing:
            caption = hotkey_language_text(language, 'hotkey_section')
            body = _current_settings_captions(language, existing[action][2])
            steps.append((action, caption, body))
        elif action in existing:
            steps.append(existing[action])
        elif action in extras:
            title, body = extras[action]
            if action == "game_controls":
                body = settings_text(language, "game_workflow_note")
            steps.append((action, title, body))
    if platform_support.IS_MAC:
        from macos_text import macos_text
        steps = [(action, title, (
            "Apple Vision / Tesseract / RapidOCR / EasyOCR.\n" + macos_text(language, "vision_note")
            if action == "ocr_engine" else body.replace("Ctrl+", "Cmd+")))
            for action, title, body in steps]
    return {**base, "steps": steps}



_HELP_STYLE = """
<style>
    body { color: #e8e0f7; font-family: "Segoe UI"; }
    .hero {
        background-color: transparent;
        border: 1px solid rgba(197, 179, 233, 0.45);
        border-radius: 14px;
        padding: 13px;
        margin-bottom: 14px;
    }
    .hero-title { color: #eee7f5; font-size: 20px; font-weight: 900; margin-bottom: 6px; }
    .hero-subtitle { color: #cfc4e8; font-size: 13px; line-height: 1.45; }
    .section {
        background-color: transparent;
        border: 1px solid rgba(197, 179, 233, 0.22);
        border-radius: 13px;
        margin-bottom: 12px;
        padding: 12px;
    }
    .section-title {
        color: #c5b3e9;
        background-color: transparent;
        font-size: 16px;
        font-weight: 900;
        margin-bottom: 8px;
    }
    .item { margin: 7px 0; font-size: 13px; line-height: 1.42; }
    .item-title { color: #dfd4ff; font-weight: 900; }
    .recommended { color: #7ee787; font-size: 12px; font-weight: 800; }
    .step {
        background-color: rgba(197, 179, 233, 0.10);
        border-radius: 10px;
        padding: 8px 10px;
        margin: 6px 0;
        font-size: 13px;
    }
    .kbd {
        color: #111827;
        background-color: #c5b3e9;
        border-radius: 7px;
        padding: 2px 6px;
        font-weight: 900;
    }
    .note {
        color: #cfc4e8;
        background-color: rgba(42, 171, 238, 0.10);
        border: 1px solid rgba(42, 171, 238, 0.25);
        border-radius: 10px;
        padding: 9px;
        margin-top: 8px;
    }
    .footer { margin-top: 16px; text-align: center; }
    .footer a {
        color: #efe8ff;
        background-color: #2a2238;
        border: 1px solid #8f6fd1;
        padding: 8px 16px;
        font-weight: 800;
        text-decoration: none;
    }
</style>
"""

_HELP_STYLE_LIGHT = """
<style>
    body { color: #2b2532; background-color: #f0edf3; font-family: "Segoe UI"; }
    .hero {
        background-color: transparent;
        border: 1px solid rgba(122, 95, 161, 0.34);
        border-radius: 14px;
        padding: 13px;
        margin-bottom: 14px;
    }
    .hero-title { color: #211b28; font-size: 20px; font-weight: 900; margin-bottom: 6px; }
    .hero-subtitle { color: #655c70; font-size: 13px; line-height: 1.45; }
    .section {
        background-color: transparent;
        border: 1px solid rgba(122, 95, 161, 0.20);
        border-radius: 13px;
        margin-bottom: 12px;
        padding: 12px;
    }
    .section-title {
        color: #68478f;
        background-color: transparent;
        font-size: 16px;
        font-weight: 900;
        margin-bottom: 8px;
    }
    .item { margin: 7px 0; font-size: 13px; line-height: 1.42; }
    .item-title { color: #65438d; font-weight: 900; }
    .recommended { color: #238047; font-size: 12px; font-weight: 800; }
    .step {
        background-color: rgba(122, 95, 161, 0.08);
        border-radius: 10px;
        padding: 8px 10px;
        margin: 6px 0;
        font-size: 13px;
    }
    .kbd {
        color: #eee7f5;
        background-color: #76599d;
        border-radius: 7px;
        padding: 2px 6px;
        font-weight: 900;
    }
    .note {
        color: #51485c;
        background-color: rgba(42, 140, 190, 0.08);
        border: 1px solid rgba(42, 140, 190, 0.20);
        border-radius: 10px;
        padding: 9px;
        margin-top: 8px;
    }
    .footer { margin-top: 16px; text-align: center; }
    .footer a {
        color: #5f3f86;
        background-color: #e2d9e9;
        border: 1px solid #9d83bd;
        padding: 8px 16px;
        font-weight: 800;
        text-decoration: none;
    }
</style>
"""

ADDITIONAL_HELP_TEXT = {
    "es": _HELP_STYLE + """
<div class="section"><div class="section-title">🚀 Inicio rápido</div>
<div class="step"><b>1.</b> Pulsa el atajo para copiar o traducir</div>
<div class="step"><b>2.</b> Selecciona el área de la pantalla con texto</div>
<div class="step"><b>3.</b> Elige el idioma del texto en el selector</div>
<div class="step"><b>4.</b> Listo: el texto se copiará o traducirá</div></div>
<div class="section"><div class="section-title">🌐 Traductores</div>
<div class="item"><span class="item-title">Google</span> — rápido y preciso <span class="recommended">✓ Recomendado</span></div>
<div class="item"><span class="item-title">Argos</span> — sin conexión y privado</div>
<div class="item"><span class="item-title">Hy-MT</span> — modelo LLM sin conexión, se instala aparte</div>
<div class="item"><span class="item-title">MyMemory / Lingva / LibreTranslate</span> — proveedores en línea alternativos</div></div>
<div class="section"><div class="section-title">👁 Motores OCR</div>
<div class="item"><span class="item-title">Windows</span> — integrado y rápido <span class="recommended">✓ Recomendado</span></div>
<div class="item"><span class="item-title">Tesseract</span> — sin conexión, preciso, se instala desde ajustes</div></div>
<div class="section"><div class="section-title">⚙️ Ajustes</div>
<div class="item">Configura inicio automático, historial, caché, motores OCR, traductores y atajos.</div>
<div class="item">Si un atajo no funciona, puede estar ocupado por otra aplicación.</div></div>
""",
    "de": _HELP_STYLE + """
<div class="section"><div class="section-title">🚀 Schnellstart</div>
<div class="step"><b>1.</b> Hotkey zum Kopieren oder Übersetzen drücken</div>
<div class="step"><b>2.</b> Bildschirmbereich mit Text markieren</div>
<div class="step"><b>3.</b> Textsprache im Auswahlfeld wählen</div>
<div class="step"><b>4.</b> Fertig: Text wird kopiert oder übersetzt</div></div>
<div class="section"><div class="section-title">🌐 Übersetzer</div>
<div class="item"><span class="item-title">Google</span> — schnell und präzise <span class="recommended">✓ Empfohlen</span></div>
<div class="item"><span class="item-title">Argos</span> — offline und privat</div>
<div class="item"><span class="item-title">Hy-MT</span> — Offline-LLM-Modell, separat installierbar</div>
<div class="item"><span class="item-title">MyMemory / Lingva / LibreTranslate</span> — alternative Online-Anbieter</div></div>
<div class="section"><div class="section-title">👁 OCR-Engines</div>
<div class="item"><span class="item-title">Windows</span> — integriert und schnell <span class="recommended">✓ Empfohlen</span></div>
<div class="item"><span class="item-title">Tesseract</span> — offline, präzise, über Einstellungen installierbar</div></div>
<div class="section"><div class="section-title">⚙️ Einstellungen</div>
<div class="item">Autostart, Verlauf, Cache, OCR-Engines, Übersetzer und Hotkeys werden hier verwaltet.</div>
<div class="item">Wenn ein Hotkey nicht funktioniert, wird er vermutlich von einer anderen App genutzt.</div></div>
""",
    "fr": _HELP_STYLE + """
<div class="section"><div class="section-title">🚀 Démarrage rapide</div>
<div class="step"><b>1.</b> Appuyez sur le raccourci pour copier ou traduire</div>
<div class="step"><b>2.</b> Sélectionnez la zone de l'écran contenant du texte</div>
<div class="step"><b>3.</b> Choisissez la langue du texte dans le sélecteur</div>
<div class="step"><b>4.</b> Terminé : le texte est copié ou traduit</div></div>
<div class="section"><div class="section-title">🌐 Traducteurs</div>
<div class="item"><span class="item-title">Google</span> — rapide et précis <span class="recommended">✓ Recommandé</span></div>
<div class="item"><span class="item-title">Argos</span> — hors ligne et privé</div>
<div class="item"><span class="item-title">Hy-MT</span> — modèle LLM hors ligne, installé séparément</div>
<div class="item"><span class="item-title">MyMemory / Lingva / LibreTranslate</span> — fournisseurs en ligne alternatifs</div></div>
<div class="section"><div class="section-title">👁 Moteurs OCR</div>
<div class="item"><span class="item-title">Windows</span> — intégré et rapide <span class="recommended">✓ Recommandé</span></div>
<div class="item"><span class="item-title">Tesseract</span> — hors ligne, précis, installable depuis les réglages</div></div>
<div class="section"><div class="section-title">⚙️ Réglages</div>
<div class="item">Gérez le démarrage automatique, l'historique, le cache, les moteurs OCR, les traducteurs et les raccourcis.</div>
<div class="item">Si un raccourci ne fonctionne pas, il est peut-être utilisé par une autre application.</div></div>
""",
    "zh": _HELP_STYLE + """
<div class="section"><div class="section-title">🚀 快速开始</div>
<div class="step"><b>1.</b> 按复制或翻译快捷键</div>
<div class="step"><b>2.</b> 用鼠标选择屏幕上的文本区域</div>
<div class="step"><b>3.</b> 在选择器中选择文本语言</div>
<div class="step"><b>4.</b> 完成：文本会被复制或翻译</div></div>
<div class="section"><div class="section-title">🌐 翻译器</div>
<div class="item"><span class="item-title">Google</span> — 快速且准确 <span class="recommended">✓ 推荐</span></div>
<div class="item"><span class="item-title">Argos</span> — 离线、私密</div>
<div class="item"><span class="item-title">Hy-MT</span> — 离线 LLM 模型，需要单独安装</div>
<div class="item"><span class="item-title">MyMemory / Lingva / LibreTranslate</span> — 其他在线提供商</div></div>
<div class="section"><div class="section-title">👁 OCR 引擎</div>
<div class="item"><span class="item-title">Windows</span> — 系统内置，速度快 <span class="recommended">✓ 推荐</span></div>
<div class="item"><span class="item-title">Tesseract</span> — 离线、准确，可在设置中安装</div></div>
<div class="section"><div class="section-title">⚙️ 设置</div>
<div class="item">这里可以管理自动启动、历史记录、缓存、OCR 引擎、翻译器和快捷键。</div>
<div class="item">如果快捷键不起作用，可能已被其他应用占用。</div></div>
""",
}

HELP_CONTENT = {
    "en": [
        ("Quick Start", [
            "<b>1.</b> Press the copy or translate hotkey.",
            "<b>2.</b> If needed, choose the language of the text on the capture toolbar.",
            "<b>3.</b> Drag over the text you want to recognize.",
            "<b>4.</b> The app copies recognized text or shows the translation.",
        ]),
        ("Interface Language", [
            "Use the flag button in the title bar to switch the interface language.",
            "The main window, settings, hotkeys, history screens, tray menu and this FAQ follow the selected language.",
            "OCR and translation language selection is separate from the interface language.",
        ]),
        ("Translators", [
            "<span class='item-title'>Google</span> - fast online translation, recommended by default.",
            "<span class='item-title'>Argos</span> - offline and private, requires local language packages.",
            "<span class='item-title'>Hy-MT</span> - local LLM translation package, installed separately from Settings.",
            "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - alternative online providers.",
        ]),
        ("OCR Engines", [
            "<span class='item-title'>Windows</span> - built into Windows, fast, depends on installed Windows language packs.",
            "<span class='item-title'>Tesseract</span> - offline OCR engine; Settings can download a local portable package.",
            "<span class='item-title'>AUTO</span> cannot know the language before OCR. With Windows OCR it tries installed OCR languages and selects the most readable result.",
            "If the needed language is not installed in Windows OCR, install its Windows language pack, choose a specific language, or use Tesseract.",
        ]),
        ("Settings: the three lists on the right", [
            "<span class='item-title'>OCR</span> picks the engine that reads text off the screen. Only engines you have installed are offered. Engines are installed and removed on their own tab in <span class='item-title'>Language packages</span>.",
            "<span class='item-title'>Translate</span> picks the translation provider. Online providers send your text away; Argos and Hy-MT keep it on this computer.",
            "<span class='item-title'>Show window</span> ticks the actions that open the translation window: translating selected text, translating a screen area, and pressing Translate.",
            "Those three are independent switches, so any combination is allowed. An unticked action still translates &mdash; it copies the result straight to the clipboard instead of opening a window.",
            "The closed field lists what is on, or reads All and Never when the three agree. Hover it to see the full list.",
        ]),
        ("Settings: the check boxes", [
            "<span class='item-title'>Start with OS</span> launches the app when Windows starts.",
            "<span class='item-title'>Start in shadow mode</span> starts it hidden in the tray. Hotkeys keep working, and the tray icon opens the window.",
            "<span class='item-title'>Copy translated text</span> puts every translation into the clipboard as soon as it is ready.",
            "<span class='item-title'>Save copy history</span> and <span class='item-title'>Save translation history</span> keep what you copied and translated. Leave them off and nothing is written to disk.",
            "<span class='item-title'>Keep window visible during OCR</span> stops the main window from hiding while you drag a selection.",
            "<span class='item-title'>Freeze screen during OCR</span> holds the picture still, which is how you capture text that moves or disappears.",
        ]),
        ("Settings: the buttons", [
            "<span class='item-title'>Clear cache</span> drops cached translations and temporary files. Installed engines and language packages stay.",
            "<span class='item-title'>Reset</span> puts every setting back to its default. It uninstalls nothing.",
            "<span class='item-title'>Update</span> checks for a newer version and replaces the portable folder with it.",
            "<span class='item-title'>Language packages</span> installs OCR languages and Argos directions in advance.",
            "<span class='item-title'>Copy history</span> and <span class='item-title'>Translation history</span> open what was saved. They stay empty while the matching check box is off.",
            "<span class='item-title'>Configure hotkeys</span> sets copy, OCR, fullscreen, safe selection translation, translate-and-replace, and show/hide shortcuts.",
        ]),
        ("Hotkeys", [
            "Hover any shortcut on the main screen for its description, or click its key badge to open that exact setting. The mode row stores a separate source and target language for OCR, Fullscreen, Dynamic, Selection and Replace.",
            "<span class='item-title'>Copy</span> recognizes the selected area and copies text.",
            "<span class='item-title'>OCR Translate</span> recognizes the selected area and translates it.",
            "<span class='item-title'>Fullscreen</span> translates visible text blocks on the screen.",
            "<span class='item-title'>Dynamic</span> starts with Ctrl+Alt+G, lets you select one or more text areas, and keeps their translations updated in place. Press the shortcut again to stop.",
            "<span class='item-title'>Selection</span> translates the currently selected text from another app.",
            "<span class='item-title'>Translate and replace selection</span> writes the translation back only if the same text remains selected in the same window. Otherwise it safely copies the translation.",
            "<span class='item-title'>Window</span> hides the app to its previous destination or restores it from the tray/taskbar.",
            "If a combination is inconvenient, open <span class='item-title'>Settings → Configure hotkeys</span>, click its field and press a new combination. Esc clears the field; changes apply immediately.",
        ]),
        ("Portable App", [
            "The app stores config, history, cache and optional local engines next to the program folder.",
            "Move the folder to its final location before enabling autostart or creating shortcuts.",
        ]),
    ],
    "ru": [
        ("Быстрый старт", [
            "<b>1.</b> Нажмите горячую клавишу копирования или перевода.",
            "<b>2.</b> Если нужно, выберите язык текста на панели захвата.",
            "<b>3.</b> Выделите мышью область экрана с нужным текстом.",
            "<b>4.</b> Программа скопирует распознанный текст или покажет перевод.",
        ]),
        ("Язык интерфейса", [
            "Кнопка с флагом в заголовке переключает язык интерфейса.",
            "Главное окно, настройки, горячие клавиши, история, меню трея и этот FAQ следуют выбранному языку.",
            "Язык интерфейса не меняет язык OCR и направление перевода: они настраиваются отдельно.",
        ]),
        ("Переводчики", [
            "<span class='item-title'>Google</span> - быстрый онлайн-перевод, выбран по умолчанию.",
            "<span class='item-title'>Argos</span> - офлайн и приватно, нужны локальные языковые пакеты.",
            "<span class='item-title'>Hy-MT</span> - локальный LLM-пакет перевода, устанавливается отдельно из настроек.",
            "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - альтернативные онлайн-провайдеры.",
        ]),
        ("OCR-движки", [
            "<span class='item-title'>Windows</span> - встроен в Windows, быстрый, зависит от установленных языковых пакетов Windows.",
            "<span class='item-title'>Tesseract</span> - офлайн OCR; настройки умеют скачать локальный portable-пакет.",
            "<span class='item-title'>AUTO</span> не может узнать язык до OCR, потому что текста еще нет. В Windows OCR он пробует установленные OCR-языки и выбирает самый читаемый результат.",
            "Если нужный язык не установлен в Windows OCR, установите языковой пакет Windows, выберите язык вручную или используйте Tesseract.",
        ]),
        ("Настройки: три списка справа", [
            "<span class='item-title'>OCR</span> — движок, который читает текст с экрана. В списке только установленные движки. Ставят и удаляют движки на их вкладке в разделе <span class='item-title'>Языковые пакеты</span>.",
            "<span class='item-title'>Перевод</span> — провайдер перевода. Онлайн-провайдеры отправляют текст в сеть; Argos и Hy-MT работают только на этом компьютере.",
            "<span class='item-title'>Показывать окно</span> — отметьте действия, после которых открывается окно перевода: перевод выделенного текста, перевод области экрана и кнопка «Перевести».",
            "Это три независимых переключателя, поэтому допустимо любое сочетание. Снятая галочка не отключает перевод: результат сразу уходит в буфер обмена, окно не открывается.",
            "В закрытом поле перечислено включённое, а когда все три совпадают — «Все» или «Никогда». Наведите курсор, чтобы увидеть полный список.",
        ]),
        ("Настройки: галочки", [
            "<span class='item-title'>Запускать вместе с ОС</span> — программа стартует вместе с Windows.",
            "<span class='item-title'>Запускать в режиме тени</span> — старт скрытым в трее. Горячие клавиши работают, окно открывается из трея.",
            "<span class='item-title'>Копировать переведённый текст</span> — каждый перевод попадает в буфер обмена сразу после готовности.",
            "<span class='item-title'>Сохранять историю копирований</span> и <span class='item-title'>Сохранять историю переводов</span> — хранят скопированное и переведённое. Выключите их, и на диск ничего не пишется.",
            "<span class='item-title'>Не сворачивать при OCR</span> — главное окно остаётся на экране, пока вы выделяете область.",
            "<span class='item-title'>Заморозить экран при OCR</span> — картинка замирает; так ловится текст, который двигается или исчезает.",
        ]),
        ("Настройки: кнопки", [
            "<span class='item-title'>Очистить кэш</span> — удаляет кэш переводов и временные файлы. Установленные движки и языковые пакеты остаются.",
            "<span class='item-title'>Сброс</span> — возвращает все настройки к значениям по умолчанию и ничего не удаляет.",
            "<span class='item-title'>Обновление</span> — проверяет новую версию и заменяет portable-папку.",
            "<span class='item-title'>Языковые пакеты</span> — заранее ставит языки OCR и направления Argos.",
            "<span class='item-title'>История копирований</span> и <span class='item-title'>История переводов</span> — открывают сохранённые списки. Пока соответствующая галочка выключена, они пустые.",
            "<span class='item-title'>Настроить горячие клавиши</span> — задаёт сочетания для копирования, OCR, экрана, безопасного перевода выделения, перевода с заменой и окна программы.",
        ]),
        ("Горячие клавиши", [
            "Наведите курсор на любую горячую клавишу в главном окне для описания или нажмите её плашку, чтобы открыть именно эту настройку. В строке режимов отдельно сохраняются языки для OCR, Экрана, Динамического режима, Выделения и Замены.",
            "<span class='item-title'>Копирование</span> распознает выделенную область и копирует текст.",
            "<span class='item-title'>OCR-перевод</span> распознает выделенную область и переводит ее.",
            "<span class='item-title'>Экран</span> переводит видимые текстовые блоки на экране.",
            "<span class='item-title'>Динамический режим</span> запускается сочетанием Ctrl+Alt+G: выделите одну или несколько областей, и перевод будет обновляться прямо поверх них. Повторное нажатие останавливает режим.",
            "<span class='item-title'>Выделение</span> переводит уже выделенный текст из другого приложения.",
            "<span class='item-title'>Перевести и заменить выделенное</span> подставляет перевод, только если тот же текст всё ещё выделен в том же окне. Иначе перевод безопасно копируется в буфер.",
            "<span class='item-title'>Окно</span> сворачивает программу туда, где она была, либо возвращает её из трея/панели задач.",
            "Если сочетание неудобно, откройте <span class='item-title'>Настройки → Настроить горячие клавиши</span>, нажмите его поле и введите новое. Esc очищает поле; изменение применяется сразу.",
        ]),
        ("Портативность", [
            "Конфиг, история, кэш и локальные движки хранятся рядом с папкой программы.",
            "Переместите папку в постоянное место до включения автозапуска или создания ярлыков.",
        ]),
    ],
    "es": [
        ("Inicio rapido", [
            "<b>1.</b> Pulsa el atajo de copiar o traducir.",
            "<b>2.</b> Si hace falta, elige el idioma del texto en la barra de captura.",
            "<b>3.</b> Arrastra el puntero sobre el texto que quieres reconocer.",
            "<b>4.</b> La app copia el texto reconocido o muestra la traduccion.",
        ]),
        ("Idioma de la interfaz", [
            "El boton de bandera en la barra superior cambia el idioma de la interfaz.",
            "Ventana principal, ajustes, atajos, historiales, menu de bandeja y este FAQ usan el idioma elegido.",
            "El idioma de interfaz no cambia el idioma OCR ni la direccion de traduccion.",
        ]),
        ("Traductores", [
            "<span class='item-title'>Google</span> - traduccion online rapida, recomendada por defecto.",
            "<span class='item-title'>Argos</span> - sin conexion y privado; requiere paquetes locales.",
            "<span class='item-title'>Hy-MT</span> - paquete LLM local, se instala aparte desde Ajustes.",
            "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - proveedores online alternativos.",
        ]),
        ("Motores OCR", [
            "<span class='item-title'>Windows</span> - integrado en Windows, rapido, depende de paquetes de idioma instalados.",
            "<span class='item-title'>Tesseract</span> - OCR sin conexion; Ajustes puede descargar un paquete portable.",
            "<span class='item-title'>AUTO</span> no puede saber el idioma antes del OCR. Con Windows OCR prueba los idiomas OCR instalados y elige el resultado mas legible.",
            "Si el idioma necesario no esta instalado en Windows OCR, instala su paquete de idioma de Windows, elige un idioma concreto o usa Tesseract.",
        ]),
        ("Ajustes: las tres listas de la derecha", [
            "<span class='item-title'>OCR</span> elige el motor que lee el texto de la pantalla. Solo aparecen los motores instalados. Los motores se instalan y se eliminan en su pestaña de <span class='item-title'>Paquetes de idiomas</span>.",
            "<span class='item-title'>Traduccion</span> elige el proveedor. Los proveedores en linea envian el texto; Argos y Hy-MT lo mantienen en este equipo.",
            "<span class='item-title'>Mostrar ventana</span> marca las acciones que abren la ventana de traduccion: traducir texto seleccionado, traducir un area de la pantalla y pulsar Traducir.",
            "Son tres interruptores independientes, asi que vale cualquier combinacion. Una accion sin marcar sigue traduciendo: copia el resultado al portapapeles en vez de abrir una ventana.",
            "El campo cerrado enumera lo activo, o indica Todas y Nunca cuando las tres coinciden. Pasa el raton por encima para ver la lista completa.",
        ]),
        ("Ajustes: las casillas", [
            "<span class='item-title'>Iniciar con el sistema</span> arranca la app junto con Windows.",
            "<span class='item-title'>Iniciar en modo sombra</span> la inicia oculta en la bandeja. Los atajos siguen funcionando.",
            "<span class='item-title'>Copiar el texto traducido</span> deja cada traduccion en el portapapeles.",
            "<span class='item-title'>Guardar historial de copias</span> y <span class='item-title'>Guardar historial de traducciones</span> conservan lo copiado y traducido. Desactivalos y no se escribe nada en disco.",
            "<span class='item-title'>Mantener ventana visible durante OCR</span> evita que la ventana principal se oculte mientras seleccionas.",
            "<span class='item-title'>Congelar pantalla durante OCR</span> detiene la imagen para capturar texto que se mueve o desaparece.",
        ]),
        ("Ajustes: los botones", [
            "<span class='item-title'>Borrar cache</span> elimina traducciones en cache y archivos temporales. Los motores e idiomas instalados permanecen.",
            "<span class='item-title'>Restablecer</span> devuelve cada ajuste a su valor por defecto; no desinstala nada.",
            "<span class='item-title'>Actualizar</span> busca una version nueva y reemplaza la carpeta portatil.",
            "<span class='item-title'>Paquetes de idiomas</span> instala de antemano idiomas OCR y direcciones Argos.",
            "<span class='item-title'>Historial de copias</span> y <span class='item-title'>Historial de traducciones</span> abren lo guardado; estan vacios mientras la casilla correspondiente este desactivada.",
            "<span class='item-title'>Configurar atajos</span> define copiar, OCR, pantalla, traducción segura de selección, traducción con reemplazo y ventana.",
        ]),
        ("Atajos", [
            "Pasa el ratón por un atajo para ver su descripción o pulsa su insignia para abrir ese ajuste. La fila de modos guarda idiomas independientes para OCR, Pantalla, Dinámico, Selección y Reemplazo.",
            "<span class='item-title'>Copiar</span> reconoce el area seleccionada y copia el texto.",
            "<span class='item-title'>OCR traducir</span> reconoce el area seleccionada y la traduce.",
            "<span class='item-title'>Pantalla</span> traduce bloques de texto visibles en pantalla.",
            "<span class='item-title'>Dinámico</span> se inicia con Ctrl+Alt+G: elige una o varias áreas y su traducción se actualizará en el lugar. Repite el atajo para detenerlo.",
            "<span class='item-title'>Seleccion</span> traduce texto ya seleccionado en otra app.",
            "<span class='item-title'>Traducir y reemplazar selección</span> sustituye solo si el mismo texto sigue seleccionado en la misma ventana; si no, copia la traducción.",
            "<span class='item-title'>Ventana</span> oculta la aplicación o la restaura desde la bandeja/barra de tareas.",
            "Si una combinación no resulta cómoda, abre <span class='item-title'>Ajustes → Configurar atajos</span>, pulsa su campo e introduce otra. Esc borra el campo y el cambio se aplica al instante.",
        ]),
        ("Portabilidad", [
            "Config, historial, cache y motores locales se guardan junto a la carpeta del programa.",
            "Mueve la carpeta a su ubicacion final antes de activar inicio automatico o crear accesos directos.",
        ]),
    ],
    "de": [
        ("Schnellstart", [
            "<b>1.</b> Drucken Sie das Kopieren- oder Ubersetzen-Tastenkurzel.",
            "<b>2.</b> Wählen Sie bei Bedarf die Sprache des Textes in der Aufnahmeleiste.",
            "<b>3.</b> Ziehen Sie mit der Maus einen Rahmen um den gewünschten Text.",
            "<b>4.</b> Die App kopiert erkannten Text oder zeigt die Ubersetzung.",
        ]),
        ("Sprache der Oberflache", [
            "Die Flagge in der Titelleiste wechselt die Sprache der Oberflache.",
            "Hauptfenster, Einstellungen, Tastenkurzel, Verlauf, Tray-Menu und dieses FAQ folgen der gewahlten Sprache.",
            "Die Oberflachensprache andert OCR-Sprache und Ubersetzungsrichtung nicht.",
        ]),
        ("Ubersetzer", [
            "<span class='item-title'>Google</span> - schnelle Online-Ubersetzung, standardmassig empfohlen.",
            "<span class='item-title'>Argos</span> - offline und privat; lokale Sprachpakete erforderlich.",
            "<span class='item-title'>Hy-MT</span> - lokales LLM-Paket, separat in den Einstellungen installierbar.",
            "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - alternative Online-Anbieter.",
        ]),
        ("OCR-Engines", [
            "<span class='item-title'>Windows</span> - in Windows integriert, schnell, hangt von installierten Sprachpaketen ab.",
            "<span class='item-title'>Tesseract</span> - Offline-OCR; Einstellungen konnen ein portables Paket laden.",
            "<span class='item-title'>AUTO</span> kann die Sprache nicht vor der OCR kennen. Mit Windows OCR werden installierte OCR-Sprachen getestet und das lesbarste Ergebnis gewahlt.",
            "Wenn die benotigte Sprache in Windows OCR fehlt, installiere das Windows-Sprachpaket, wahle eine konkrete Sprache oder nutze Tesseract.",
        ]),
        ("Einstellungen: die drei Listen rechts", [
            "<span class='item-title'>OCR</span> wahlt die Engine, die Text vom Bildschirm liest. Angeboten werden nur installierte Engines. Installiert und entfernt werden sie auf ihrem Tab unter <span class='item-title'>Sprachpakete</span>.",
            "<span class='item-title'>Ubersetzung</span> wahlt den Anbieter. Online-Anbieter senden den Text weg; Argos und Hy-MT behalten ihn auf diesem Rechner.",
            "<span class='item-title'>Fenster zeigen</span> hakt die Aktionen an, die das Ubersetzungsfenster offnen: markierten Text ubersetzen, einen Bildschirmbereich ubersetzen und Ubersetzen drucken.",
            "Das sind drei unabhangige Schalter, jede Kombination ist erlaubt. Eine nicht angehakte Aktion ubersetzt weiterhin, kopiert das Ergebnis aber direkt in die Zwischenablage.",
            "Das geschlossene Feld nennt, was aktiv ist, oder Alle und Nie, wenn alle drei ubereinstimmen. Der Tooltip zeigt die vollstandige Liste.",
        ]),
        ("Einstellungen: die Kontrollkastchen", [
            "<span class='item-title'>Mit dem System starten</span> startet die App zusammen mit Windows.",
            "<span class='item-title'>Im Schattenmodus starten</span> startet sie versteckt im Tray. Tastenkurzel funktionieren weiter.",
            "<span class='item-title'>Ubersetzten Text kopieren</span> legt jede Ubersetzung in die Zwischenablage.",
            "<span class='item-title'>Kopierverlauf speichern</span> und <span class='item-title'>Ubersetzungsverlauf speichern</span> bewahren Kopiertes und Ubersetztes auf. Ausgeschaltet wird nichts auf die Platte geschrieben.",
            "<span class='item-title'>Fenster wahrend OCR sichtbar halten</span> verhindert, dass sich das Hauptfenster beim Auswahlen versteckt.",
            "<span class='item-title'>Bildschirm wahrend OCR einfrieren</span> halt das Bild an, damit auch bewegter Text erfasst wird.",
        ]),
        ("Einstellungen: die Schaltflachen", [
            "<span class='item-title'>Cache leeren</span> loscht zwischengespeicherte Ubersetzungen und temporare Dateien. Installierte Engines und Sprachpakete bleiben.",
            "<span class='item-title'>Zurucksetzen</span> setzt jede Einstellung auf den Standard zuruck und deinstalliert nichts.",
            "<span class='item-title'>Aktualisieren</span> sucht eine neue Version und ersetzt den Portable-Ordner.",
            "<span class='item-title'>Sprachpakete</span> installiert OCR-Sprachen und Argos-Richtungen im Voraus.",
            "<span class='item-title'>Kopierverlauf</span> und <span class='item-title'>Ubersetzungsverlauf</span> offnen das Gespeicherte; sie bleiben leer, solange das passende Kastchen aus ist.",
            "<span class='item-title'>Tastenkurzel konfigurieren</span> legt Kopieren, OCR, Vollbild, sichere Auswahlübersetzung, Übersetzen und Ersetzen sowie das App-Fenster fest.",
        ]),
        ("Tastenkurzel", [
            "Zeigen Sie auf ein Kürzel für die Erklärung oder klicken Sie dessen Feld, um genau diese Einstellung zu öffnen. Die Moduszeile speichert eigene Sprachpaare für OCR, Bildschirm, Dynamisch, Auswahl und Ersetzen.",
            "<span class='item-title'>Kopieren</span> erkennt den markierten Bereich und kopiert Text.",
            "<span class='item-title'>OCR-Ubersetzen</span> erkennt den markierten Bereich und ubersetzt ihn.",
            "<span class='item-title'>Bildschirm</span> ubersetzt sichtbare Textblocke auf dem Bildschirm.",
            "<span class='item-title'>Dynamisch</span> startet mit Ctrl+Alt+G: einen oder mehrere Bereiche wählen, deren Übersetzung dann direkt dort aktualisiert wird. Erneut drücken beendet den Modus.",
            "<span class='item-title'>Auswahl</span> ubersetzt bereits markierten Text aus einer anderen App.",
            "<span class='item-title'>Auswahl übersetzen und ersetzen</span> ersetzt nur, wenn derselbe Text noch im selben Fenster markiert ist; sonst wird die Übersetzung kopiert.",
            "<span class='item-title'>Fenster</span> blendet die App aus oder stellt sie aus Tray/Taskleiste wieder her.",
            "Ist eine Kombination unpraktisch, öffnen Sie <span class='item-title'>Einstellungen → Tastenkurzel konfigurieren</span>, klicken Sie das Feld an und drücken Sie eine neue. Esc löscht das Feld; die Änderung gilt sofort.",
        ]),
        ("Portabilitat", [
            "Konfig, Verlauf, Cache und lokale Engines liegen neben dem Programmordner.",
            "Verschieben Sie den Ordner an seinen endgultigen Ort, bevor Autostart oder Verknupfungen erstellt werden.",
        ]),
    ],
    "fr": [
        ("Demarrage rapide", [
            "<b>1.</b> Appuyez sur le raccourci de copie ou de traduction.",
            "<b>2.</b> Si nécessaire, choisissez la langue du texte dans la barre de capture.",
            "<b>3.</b> Faites glisser le pointeur pour encadrer le texte à reconnaître.",
            "<b>4.</b> L'app copie le texte reconnu ou affiche la traduction.",
        ]),
        ("Langue de l'interface", [
            "Le bouton drapeau dans la barre de titre change la langue de l'interface.",
            "Fenetre principale, reglages, raccourcis, historiques, menu de zone de notification et ce FAQ suivent la langue choisie.",
            "La langue de l'interface ne change pas la langue OCR ni le sens de traduction.",
        ]),
        ("Traducteurs", [
            "<span class='item-title'>Google</span> - traduction en ligne rapide, recommandee par defaut.",
            "<span class='item-title'>Argos</span> - hors ligne et prive; modules locaux requis.",
            "<span class='item-title'>Hy-MT</span> - paquet LLM local, installe separement depuis les reglages.",
            "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - fournisseurs en ligne alternatifs.",
        ]),
        ("Moteurs OCR", [
            "<span class='item-title'>Windows</span> - integre a Windows, rapide, depend des modules de langue installes.",
            "<span class='item-title'>Tesseract</span> - OCR hors ligne; les reglages peuvent telecharger un paquet portable.",
            "<span class='item-title'>AUTO</span> ne peut pas connaitre la langue avant l'OCR. Avec Windows OCR, il teste les langues OCR installees et choisit le resultat le plus lisible.",
            "Si la langue requise manque dans Windows OCR, installe le module de langue Windows, choisis une langue precise ou utilise Tesseract.",
        ]),
        ("Reglages : les trois listes de droite", [
            "<span class='item-title'>OCR</span> choisit le moteur qui lit le texte a l'ecran. Seuls les moteurs installes sont proposes. Ils s'installent et se suppriment depuis leur onglet dans <span class='item-title'>Modules linguistiques</span>.",
            "<span class='item-title'>Traduction</span> choisit le fournisseur. Les fournisseurs en ligne envoient le texte ; Argos et Hy-MT le gardent sur cet ordinateur.",
            "<span class='item-title'>Afficher fenetre</span> coche les actions qui ouvrent la fenetre de traduction : traduire le texte selectionne, traduire une zone de l'ecran et cliquer sur Traduire.",
            "Ce sont trois interrupteurs independants, toute combinaison est possible. Une action decochee traduit toujours : le resultat va directement dans le presse-papiers.",
            "Le champ ferme enumere ce qui est actif, ou affiche Toutes et Jamais quand les trois s'accordent. L'infobulle donne la liste complete.",
        ]),
        ("Reglages : les cases a cocher", [
            "<span class='item-title'>Demarrer avec le systeme</span> lance l'app en meme temps que Windows.",
            "<span class='item-title'>Demarrer en mode ombre</span> la lance cachee dans la zone de notification. Les raccourcis restent actifs.",
            "<span class='item-title'>Copier le texte traduit</span> place chaque traduction dans le presse-papiers.",
            "<span class='item-title'>Enregistrer l'historique des copies</span> et <span class='item-title'>Garder l'historique des traductions</span> conservent ce qui a ete copie et traduit. Desactives, rien n'est ecrit sur le disque.",
            "<span class='item-title'>Garder la fenetre visible pendant l'OCR</span> empeche la fenetre principale de se cacher pendant la selection.",
            "<span class='item-title'>Figer l'ecran pendant l'OCR</span> immobilise l'image pour capturer un texte qui bouge ou disparait.",
        ]),
        ("Reglages : les boutons", [
            "<span class='item-title'>Vider le cache</span> supprime les traductions en cache et les fichiers temporaires. Les moteurs et modules installes restent.",
            "<span class='item-title'>Reinitialiser</span> remet chaque reglage par defaut et ne desinstalle rien.",
            "<span class='item-title'>Mettre a jour</span> cherche une nouvelle version et remplace le dossier portable.",
            "<span class='item-title'>Modules linguistiques</span> installe a l'avance les langues OCR et les directions Argos.",
            "<span class='item-title'>Historique des copies</span> et <span class='item-title'>Historique des traductions</span> ouvrent ce qui a ete enregistre ; ils restent vides tant que la case correspondante est decochee.",
            "<span class='item-title'>Configurer les raccourcis</span> définit copie, OCR, plein écran, traduction sûre de la sélection, traduction avec remplacement et fenêtre.",
        ]),
        ("Raccourcis", [
            "Survolez un raccourci pour lire sa description ou cliquez sa pastille pour ouvrir directement son réglage. La ligne conserve des paires distinctes pour OCR, Écran, Dynamique, Sélection et Remplacement.",
            "<span class='item-title'>Copier</span> reconnait la zone selectionnee et copie le texte.",
            "<span class='item-title'>OCR traduire</span> reconnait la zone selectionnee et la traduit.",
            "<span class='item-title'>Plein ecran</span> traduit les blocs de texte visibles a l'ecran.",
            "<span class='item-title'>Dynamique</span> démarre avec Ctrl+Alt+G : choisissez une ou plusieurs zones, puis leur traduction s’actualise sur place. Le même raccourci arrête le mode.",
            "<span class='item-title'>Selection</span> traduit le texte deja selectionne dans une autre app.",
            "<span class='item-title'>Traduire et remplacer la sélection</span> ne remplace que si le même texte reste sélectionné dans la même fenêtre ; sinon la traduction est copiée.",
            "<span class='item-title'>Fenêtre</span> masque l'application ou la restaure depuis la zone de notification/barre des tâches.",
            "Si une combinaison ne convient pas, ouvrez <span class='item-title'>Réglages → Configurer les raccourcis</span>, cliquez son champ et saisissez-en une autre. Échap efface le champ ; le changement est immédiat.",
        ]),
        ("Portabilite", [
            "Config, historique, cache et moteurs locaux sont stockes a cote du dossier du programme.",
            "Deplacez le dossier a son emplacement final avant d'activer le demarrage automatique ou de creer des raccourcis.",
        ]),
    ],
    "zh": [
        ("快速开始", [
            "<b>1.</b> 按复制或翻译快捷键。",
            "<b>2.</b> 如有需要，在截图工具栏选择文字的语言。",
            "<b>3.</b> 拖动鼠标，选中要识别的文字区域。",
            "<b>4.</b> 应用会复制识别文本或显示翻译。",
        ]),
        ("界面语言", [
            "标题栏的旗帜按钮用于切换界面语言。",
            "主窗口、设置、快捷键、历史记录、托盘菜单和本 FAQ 都会跟随所选语言。",
            "界面语言不会改变 OCR 语言或翻译方向，这些需要单独设置。",
        ]),
        ("翻译器", [
            "<span class='item-title'>Google</span> - 快速在线翻译，默认推荐。",
            "<span class='item-title'>Argos</span> - 离线且私密，需要本地语言包。",
            "<span class='item-title'>Hy-MT</span> - 本地 LLM 翻译包，可在设置中单独安装。",
            "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - 其他在线翻译服务。",
        ]),
        ("OCR 引擎", [
            "<span class='item-title'>Windows</span> - Windows 内置，速度快，依赖已安装的 Windows 语言包。",
            "<span class='item-title'>Tesseract</span> - 离线 OCR；设置中可以下载本地便携包。",
            "<span class='item-title'>AUTO</span> 无法在 OCR 前知道语言，因为文字还没有被识别。使用 Windows OCR 时，它会尝试已安装的 OCR 语言并选择最可读的结果。",
            "如果 Windows OCR 没有所需语言，请安装对应 Windows 语言包、手动选择语言，或使用 Tesseract。",
        ]),
        ("设置：右侧的三个下拉列表", [
            "<span class='item-title'>OCR</span> 选择读取屏幕文字的引擎。列表只显示已安装的引擎。引擎的安装和卸载都在<span class='item-title'>语言包</span>里各自的标签页中完成。",
            "<span class='item-title'>翻译</span> 选择翻译提供方。在线提供方会把文本发送出去；Argos 和 Hy-MT 只在本机运行。",
            "<span class='item-title'>显示窗口</span> 勾选哪些操作会打开翻译窗口：翻译选中的文本、翻译屏幕区域，以及点击“翻译”按钮。",
            "这三项是彼此独立的开关，可以任意组合。未勾选的操作依然会翻译，只是把结果直接复制到剪贴板，不再打开窗口。",
            "关闭状态下的字段会列出已启用的项；三项一致时显示“全部”或“从不”。把鼠标悬停在上面可以看到完整列表。",
        ]),
        ("设置：复选框", [
            "<span class='item-title'>随系统启动</span> 让程序随 Windows 一起启动。",
            "<span class='item-title'>以阴影模式启动</span> 启动后隐藏在托盘中，快捷键照常可用。",
            "<span class='item-title'>复制翻译文本</span> 会在翻译完成后立即放入剪贴板。",
            "<span class='item-title'>保存复制历史</span> 和 <span class='item-title'>保存翻译历史</span> 会保留复制和翻译过的内容；关闭后不会写入磁盘。",
            "<span class='item-title'>OCR 时保持窗口可见</span> 让主窗口在框选时不隐藏。",
            "<span class='item-title'>OCR 时冻结屏幕</span> 会定格画面，便于捕捉会移动或消失的文字。",
        ]),
        ("设置：按钮", [
            "<span class='item-title'>清除缓存</span> 会删除翻译缓存和临时文件，已安装的引擎与语言包保留。",
            "<span class='item-title'>重置</span> 把所有设置恢复为默认值，不会卸载任何内容。",
            "<span class='item-title'>更新</span> 检查新版本并替换便携文件夹。",
            "<span class='item-title'>语言包</span> 用来提前安装 OCR 语言和 Argos 翻译方向。",
            "<span class='item-title'>复制历史</span> 和 <span class='item-title'>翻译历史</span> 打开已保存的记录；对应复选框关闭时它们是空的。",
            "<span class='item-title'>配置快捷键</span> 可设置复制、OCR、全屏、安全选区翻译、翻译并替换和显示/隐藏应用快捷键。",
        ]),
        ("快捷键", [
            "将鼠标悬停在快捷键上可查看说明，点击按键标签可直接打开对应设置。模式栏会分别保存 OCR、全屏、动态、选择和替换的语言对。",
            "<span class='item-title'>复制</span> 识别所选区域并复制文本。",
            "<span class='item-title'>OCR 翻译</span> 识别所选区域并翻译。",
            "<span class='item-title'>全屏</span> 翻译屏幕上可见的文本块。",
            "<span class='item-title'>动态模式</span> 使用 Ctrl+Alt+G 启动：选择一个或多个区域后，译文会在原位置持续更新；再次按快捷键即可停止。",
            "<span class='item-title'>选区</span> 翻译其他应用中已选中的文本。",
            "<span class='item-title'>翻译并替换所选文本</span> 仅在同一窗口仍选中相同文本时替换；否则会安全复制译文。",
            "<span class='item-title'>窗口</span> 隐藏应用，或从托盘/任务栏恢复应用。",
            "如果组合键不方便，请打开<span class='item-title'>设置 → 配置快捷键</span>，点击对应输入框并按下新组合。Esc 可清除输入框，更改会立即生效。",
        ]),
        ("便携应用", [
            "配置、历史、缓存和本地引擎都保存在程序文件夹旁边。",
            "启用自启动或创建快捷方式前，请先把程序文件夹移动到最终位置。",
        ]),
    ],

    'pt': [('Início rápido',
      ['<b>1.</b> Pressione o atalho copiar ou traduzir.',
       '<b>2.</b> Se necessário, escolha o idioma do texto na barra de captura.',
       '<b>3.</b> Arraste o cursor sobre o texto que deseja reconhecer.',
       '<b>4.</b> O aplicativo copia o texto reconhecido ou mostra a tradução.']),
     ('Idioma da interface',
      ['Use o botão de bandeira na barra de título para mudar o idioma da interface.',
       'A janela principal, configurações, atalhos, telas de histórico, menu da bandeja e este FAQ '
       'seguem o idioma selecionado.',
       'A seleção do idioma de OCR e de tradução é separada do idioma da interface.']),
     ('Tradutores',
      ["<span class='item-title'>Google</span> - tradução online rápida, recomendada por padrão.",
       "<span class='item-title'>Argos</span> - off-line e privado, requer pacotes de idiomas locais.",
       "<span class='item-title'>Hy-MT</span> - pacote de tradução LLM local, instalado separadamente "
       'em Configurações.',
       "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - provedores online "
       'alternativos.']),
     ('Mecanismos de OCR',
      ["<span class='item-title'>Windows</span> - integrado ao Windows, rápido, depende dos pacotes de "
       'idiomas Windows instalados.',
       "<span class='item-title'>Tesseract</span> - mecanismo de OCR off-line; As configurações podem "
       'baixar um pacote portátil local.',
       "<span class='item-title'>AUTO</span> não consegue saber o idioma antes do OCR. Com Windows OCR "
       'ele tenta os idiomas OCR instalados e seleciona o resultado mais legível.',
       'Se o idioma necessário não estiver instalado em Windows OCR, instale o pacote de idiomas '
       'Windows, escolha um idioma específico ou use Tesseract.']),
     ('Configurações: as listas à direita',
      ["<span class='item-title'>OCR</span> escolhe o mecanismo que lê o texto na tela. Apenas os "
       'motores que você instalou são oferecidos. Os mecanismos são instalados e removidos em sua '
       "própria guia em <span class='item-title'>Pacotes de idiomas</span>.",
       "<span class='item-title'>Traduzir</span> escolhe o provedor de tradução. Provedores online "
       'enviam seu texto embora; Argos e Hy-MT o mantêm neste computador.',
       "<span class='item-title'>Mostrar janela</span> marca as ações que abrem a janela de tradução: "
       'traduzir o texto selecionado, traduzir uma área da tela e pressionar Traduzir.',
       'Esses três são interruptores independentes, portanto qualquer combinação é permitida. Uma ação '
       'desmarcada ainda é traduzida – ela copia o resultado diretamente para a área de transferência '
       'em vez de abrir uma janela.',
       'O campo mostra as ações ativadas, ou Tudo e Nunca quando todas têm o mesmo estado. Passe o '
       'mouse para ver a lista completa.']),
     ('Configurações: caixas de seleção',
      ["<span class='item-title'>Iniciar com o sistema</span> inicia o aplicativo quando Windows é "
       'iniciado.',
       "<span class='item-title'>Iniciar no modo sombra</span> inicia escondido na bandeja. As atalhos "
       'continuam funcionando e o ícone da bandeja abre a janela.',
       "<span class='item-title'>Copiar texto traduzido</span> coloca cada tradução na área de "
       'transferência assim que estiver pronta.',
       "<span class='item-title'>Salvar histórico de cópias</span> e <span class='item-title'>Salvar "
       'histórico de tradução</span> mantém o que você copiou e traduziu. Deixe-os desligados e nada '
       'será gravado no disco.',
       "<span class='item-title'>Mantenha a janela visível durante o OCR</span> impede que a janela "
       'principal fique oculta enquanto você arrasta uma seleção.',
       "<span class='item-title'>Congelar tela durante OCR</span> mantém a imagem imóvel, que é como "
       'você captura texto que se move ou desaparece.']),
     ('Configurações: os botões',
      ["<span class='item-title'>Limpar cache</span> descarta traduções e arquivos temporários "
       'armazenados em cache. Os mecanismos instalados e os pacotes de idiomas permanecem.',
       "<span class='item-title'>Redefinir</span> coloca todas as configurações de volta ao padrão. "
       'Não desinstala nada.',
       "<span class='item-title'>Atualizar</span> verifica se há uma versão mais recente e substitui a "
       'pasta portátil por ela.',
       "<span class='item-title'>Pacotes de idiomas</span> instala idiomas OCR e instruções Argos com "
       'antecedência.',
       "<span class='item-title'>Histórico de cópias</span> e <span class='item-title'>Histórico de "
       'traduções</span> abrir o que foi salvo. Eles permanecem vazios enquanto a caixa de seleção '
       'correspondente estiver desativada.',
       "<span class='item-title'>Configurar atalhos</span> define cópia, OCR, tela cheia, tradução de "
       'seleção segura, traduzir e substituir e mostrar/ocultar atalhos.']),
     ('Atalhos',
      ['Passe o mouse sobre qualquer atalho na tela principal para ver sua descrição ou clique no '
       'emblema da tecla para abrir a configuração exata. A linha de modo armazena um idioma de origem '
       'e de destino separados para OCR, Tela Cheia, Dinâmico, Seleção e Substituição.',
       "<span class='item-title'>Copiar</span> reconhece a área selecionada e copia o texto.",
       "<span class='item-title'>Traduzir área</span> reconhece a área selecionada e a traduz.",
       "<span class='item-title'>Tela cheia</span> traduz blocos de texto visíveis na tela.",
       "<span class='item-title'>Dinâmico</span> dinâmico começa com Ctrl+Alt+G, permite selecionar "
       'uma ou mais áreas de texto e mantém suas traduções atualizadas. Pressione o atalho novamente '
       'para parar.',
       "<span class='item-title'>Seleção</span> traduz o texto atualmente selecionado de outro "
       'aplicativo.',
       "<span class='item-title'>Traduzir e substituir seleção</span> grava a tradução de volta "
       'somente se o mesmo texto permanecer selecionado na mesma janela. Caso contrário, ele copia a '
       'tradução com segurança.',
       "<span class='item-title'>Janela</span> oculta o aplicativo em seu destino anterior ou o "
       'restaura da bandeja/barra de tarefas.',
       "Se uma combinação for inconveniente, abra Configurações <span class='item-title'>Configurações "
       '→ Configurar atalhos</span>, clique em seu campo e pressione uma nova combinação. Esc limpa o '
       'campo; as alterações se aplicam imediatamente.']),
     ('Aplicativo portátil',
      ['O aplicativo armazena configuração, histórico, cache e mecanismos locais opcionais próximos à '
       'pasta do programa.',
       'Mova a pasta para seu local final antes de ativar a inicialização automática ou criar '
       'atalhos.'])],
    'it': [('Avvio rapido',
      ['<b>1.</b> Premere la scorciatoia copia o traduci.',
       '<b>2.</b> Se necessario, scegli la lingua del testo nella barra di acquisizione.',
       '<b>3.</b> Trascina il puntatore per selezionare il testo da riconoscere.',
       "<b>4.</b> L'app copia il testo riconosciuto o mostra la traduzione."]),
     ('Lingua dell’interfaccia',
      ['Utilizzare il pulsante bandiera nella barra del titolo per cambiare la lingua '
       "dell'interfaccia.",
       'La finestra principale, le impostazioni, le scorciatoie, le schermate della cronologia, il '
       'menu della barra delle applicazioni e queste domande frequenti seguono la lingua selezionata.',
       "La selezione della lingua OCR e di traduzione è separata dalla lingua dell'interfaccia."]),
     ('Traduttori',
      ["<span class='item-title'>Google</span> : traduzione online veloce, consigliata per "
       'impostazione predefinita.',
       "<span class='item-title'>Argos</span> - offline e privato, richiede pacchetti in lingua "
       'locale.',
       "<span class='item-title'>Hy-MT</span> - pacchetto di traduzione LLM locale, installato "
       'separatamente da Impostazioni.',
       "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - fornitori online "
       'alternativi.']),
     ('Motori OCR',
      ["<span class='item-title'>Windows</span> - integrato in Windows, veloce, dipende dai pacchetti "
       'lingua Windows installati.',
       "<span class='item-title'>Tesseract</span> - motore OCR offline; Le impostazioni possono "
       'scaricare un pacchetto portatile locale.',
       "<span class='item-title'>AUTO</span> non può conoscere la lingua prima dell'OCR. Con Windows "
       'OCR prova le lingue OCR installate e seleziona il risultato più leggibile.',
       'Se la lingua necessaria non è installata in Windows OCR, installare il relativo pacchetto '
       'lingua Windows, scegliere una lingua specifica o utilizzare Tesseract.']),
     ('Impostazioni: gli elenchi a destra',
      ["<span class='item-title'>OCR</span> seleziona il motore che legge il testo dallo schermo. "
       'Vengono offerti solo i motori che hai installato. I motori vengono installati e rimossi nella '
       "propria scheda in <span class='item-title'>Pacchetti lingua</span>.",
       "<span class='item-title'>Traduci</span> sceglie il fornitore di traduzione. I fornitori online "
       'inviano il tuo testo; Argos e Hy-MT lo mantengono su questo computer.',
       "<span class='item-title'>Mostra finestra</span> seleziona le azioni che aprono la finestra di "
       "traduzione: tradurre il testo selezionato, tradurre un'area dello schermo e premere Traduci.",
       'Questi tre sono interruttori indipendenti, quindi è consentita qualsiasi combinazione. '
       "Un'azione deselezionata si traduce comunque: copia il risultato direttamente negli appunti "
       'invece di aprire una finestra.',
       'Il campo mostra le azioni attive, oppure Tutte e Mai quando hanno tutte lo stesso stato. Passa '
       'il puntatore sul campo per vedere l’elenco completo.']),
     ('Impostazioni: caselle di controllo',
      ["<span class='item-title'>Avvia con il sistema</span> avvia l'app all'avvio di Windows.",
       "<span class='item-title'>Avvia in modalità ombra</span> lo avvia nascosto nell’area di "
       "notifica. I scorciatoie continuano a funzionare e l'icona nella barra delle applicazioni apre "
       'la finestra.',
       "<span class='item-title'>Copia il testo tradotto</span> inserisce ogni traduzione negli "
       'appunti non appena è pronta.',
       "<span class='item-title'>Salva la cronologia delle copie</span> e <span "
       "class='item-title'>Salva la cronologia delle traduzioni</span> conserva ciò che hai copiato e "
       'tradotto. Lasciali disattivati e nulla verrà scritto sul disco.',
       "<span class='item-title'>Mantieni la finestra visibile durante l'OCR</span> impedisce alla "
       'finestra principale di nascondersi mentre si trascina una selezione.',
       "<span class='item-title'>Blocca lo schermo durante l'OCR</span> mantiene ferma l'immagine, "
       'ovvero il modo in cui si cattura il testo che si muove o scompare.']),
     ('Impostazioni: i pulsanti',
      ["<span class='item-title'>Svuota cache</span> elimina le traduzioni memorizzate nella cache e i "
       'file temporanei. I motori installati e i pacchetti lingua rimangono.',
       "<span class='item-title'>Ripristina</span> riporta tutte le impostazioni ai valori "
       'predefiniti. Non disinstalla nulla.',
       "<span class='item-title'>Aggiorna</span> verifica la presenza di una versione più recente e "
       'sostituisce con essa la cartella portatile.',
       "<span class='item-title'>Pacchetti lingua</span> installa in anticipo le lingue OCR e le "
       'indicazioni Argos.',
       "<span class='item-title'>Cronologia copie</span> e <span class='item-title'>Cronologia "
       'traduzioni</span> aprono ciò che è stato salvato. Rimangono vuoti finché la casella di '
       'controllo corrispondente è disattivata.',
       "<span class='item-title'>Configura scorciatoie</span> imposta copia, OCR, schermo intero, "
       'traduzione selezione sicura, traduci e sostituisci e mostra/nascondle scorciatoie.']),
     ('Scorciatoie',
      ['Passa il mouse su qualsiasi collegamento nella schermata principale per visualizzarne la '
       "descrizione o fai clic sul badge del tasto per aprire l'impostazione esatta. La riga della "
       'modalità memorizza una lingua di origine e di destinazione separata per OCR, Schermo intero, '
       'Dinamico, Selezione e Sostituisci.',
       "<span class='item-title'>Copia</span> riconosce l'area selezionata e copia il testo.",
       "<span class='item-title'>Traduci area</span> riconosce l'area selezionata e la traduce.",
       "<span class='item-title'>Schermo intero</span> traduce i blocchi di testo visibili sullo "
       'schermo.',
       "<span class='item-title'>Dinamico</span> inizia con Ctrl+Alt+G, consente di selezionare una o "
       'più aree di testo e mantiene aggiornate le relative traduzioni. Premi di nuovo la scorciatoia '
       'per interrompere.',
       "<span class='item-title'>Selezione</span> traduce il testo attualmente selezionato da un'altra "
       'app.',
       "<span class='item-title'>Traduci e sostituisci selezione</span> riscrive la traduzione solo se "
       'lo stesso testo rimane selezionato nella stessa finestra. Altrimenti copia in modo sicuro la '
       'traduzione.',
       "<span class='item-title'>Finestra</span> nasconde l'app nella sua destinazione precedente o la "
       'ripristina dalla barra delle applicazioni/barra delle applicazioni.',
       "Se una combinazione è scomoda, apri <span class='item-title'>Impostazioni → Configura "
       'scorciatoie</span>, fai clic sul suo campo e premi una nuova combinazione. Esc libera il '
       'campo; le modifiche si applicano immediatamente.']),
     ('Applicazione portatile',
      ["L'app memorizza configurazione, cronologia, cache e motori locali opzionali accanto alla "
       'cartella del programma.',
       "Sposta la cartella nella sua posizione finale prima di abilitare l'avvio automatico o creare "
       'scorciatoie.'])],

    'ar': [('البدء السريع',
      ['<b>1.</b> اضغط اختصار النسخ أو الترجمة.',
       '<b>2.</b> عند الحاجة، اختر لغة النص من شريط أدوات الالتقاط.',
       '<b>3.</b> اسحب المؤشر لتحديد النص الذي تريد التعرف عليه.',
       '<b>4.</b> ينسخ التطبيق النص الذي تعرف عليه أو يعرض ترجمته.']),
     ('لغة الواجهة',
      ['استخدم زر العلم في شريط العنوان لتغيير لغة الواجهة.',
       'تتبع النافذة الرئيسية والإعدادات والاختصارات وشاشات السجل وقائمة علبة النظام وهذه الأسئلة '
       'الشائعة اللغة المختارة.',
       'اختيار لغات التعرف على النص والترجمة مستقل عن لغة الواجهة.']),
     ('المترجمون',
      ["<span class='item-title'>Google</span> — ترجمة سريعة عبر الإنترنت، وهو الخيار الافتراضي الموصى "
       'به.',
       "<span class='item-title'>Argos</span> — ترجمة محلية تحافظ على الخصوصية وتتطلب حزم لغات مثبتة.",
       "<span class='item-title'>Hy-MT</span> — حزمة نموذج لغوي محلي للترجمة، تُثبت بشكل منفصل من "
       'الإعدادات.',
       "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> — خدمات ترجمة بديلة عبر "
       'الإنترنت.']),
     ('محركات التعرف على النص',
      ["<span class='item-title'>Windows</span> — محرك سريع مدمج في Windows، يعتمد على حزم لغات "
       'Windows المثبتة.',
       "<span class='item-title'>Tesseract</span> — محرك للتعرف على النص دون اتصال؛ يمكن تنزيل حزمة "
       'محمولة محلية من الإعدادات.',
       "لا يستطيع <span class='item-title'>AUTO</span> معرفة اللغة قبل التعرف على النص. مع محرك "
       'Windows، يجرب لغات التعرف المثبتة ويختار النتيجة الأوضح.',
       'إذا لم تكن اللغة المطلوبة مثبتة في محرك Windows، فثبّت حزمة لغتها في Windows، أو اختر لغة '
       'محددة، أو استخدم Tesseract.']),
     ('الإعدادات: قوائم اختيار المحركات والنتيجة',
      ["يحدد <span class='item-title'>محرك التعرف على النص</span> الخدمة التي تقرأ النص من الشاشة. "
       'تظهر المحركات المثبتة فقط. يمكنك تثبيت المحركات وإزالتها من تبويبها في <span '
       "class='item-title'>حزم اللغات</span>.",
       "يحدد <span class='item-title'>المترجم</span> خدمة الترجمة. ترسل الخدمات المتصلة نصك إلى "
       'خوادمها، بينما يحتفظ به Argos وHy-MT على هذا الجهاز.',
       "يحدد <span class='item-title'>إظهار النافذة</span> الإجراءات التي تفتح نافذة الترجمة: ترجمة "
       'النص المحدد وترجمة منطقة من الشاشة والضغط على زر الترجمة.',
       'هذه الخيارات الثلاثة مستقلة، ويمكن تفعيل أي مجموعة منها. يستمر الإجراء غير المحدد في الترجمة '
       '&mdash; لكنه ينسخ النتيجة إلى الحافظة مباشرة بدلًا من فتح نافذة.',
       'يعرض الحقل المغلق الإجراءات المفعلة، أو «الكل» و«أبدًا» عند تطابق حالات الخيارات الثلاثة. مرّر '
       'المؤشر فوقه لقراءة القائمة الكاملة.']),
     ('الإعدادات: مربعات الاختيار',
      ["يشغّل <span class='item-title'>التشغيل مع النظام</span> التطبيق عند بدء Windows.",
       "يفتح <span class='item-title'>البدء بالوضع المصغر</span> التطبيق مخفيًا في علبة النظام. تظل "
       'الاختصارات تعمل، وتفتح أيقونة علبة النظام النافذة.',
       "يضع <span class='item-title'>نسخ النص المترجم</span> كل ترجمة في الحافظة فور اكتمالها.",
       "يحفظ <span class='item-title'>حفظ سجل النسخ</span> و<span class='item-title'>حفظ سجل "
       'الترجمة</span> ما نسخته وترجمته. عند تعطيلهما، لا تُكتب النصوص على القرص.',
       "يمنع <span class='item-title'>إبقاء النافذة ظاهرة أثناء التعرف</span> إخفاء النافذة الرئيسية "
       'عند تحديد منطقة بالفأرة.',
       "يثبّت <span class='item-title'>تجميد الشاشة أثناء التعرف</span> الصورة لالتقاط النصوص المتحركة "
       'أو التي تختفي بسرعة.']),
     ('الإعدادات: الأزرار',
      ["يحذف <span class='item-title'>مسح الذاكرة المؤقتة</span> الترجمات المحفوظة مؤقتًا والملفات "
       'المؤقتة، مع إبقاء المحركات وحزم اللغات المثبتة.',
       "يعيد <span class='item-title'>إعادة الضبط</span> الإعدادات إلى قيمها الافتراضية، دون إزالة أي "
       'مكونات.',
       "يفحص <span class='item-title'>التحديث</span> الإصدارات الجديدة ويستبدل مجلد النسخة المحمولة "
       'بالإصدار الأحدث.',
       "يثبّت <span class='item-title'>حزم اللغات</span> لغات التعرف على النص واتجاهات Argos مسبقًا.",
       "يفتح <span class='item-title'>سجل النسخ</span> و<span class='item-title'>سجل الترجمة</span> "
       'النصوص المحفوظة. يظلان فارغين إذا كان خيار الحفظ المقابل معطلًا.',
       "يضبط <span class='item-title'>ضبط الاختصارات</span> اختصارات النسخ وترجمة المنطقة والشاشة "
       'والتحديد الآمن والاستبدال بالترجمة وإظهار النافذة وإخفائها.']),
     ('الاختصارات',
      ['مرّر المؤشر فوق أي اختصار في الشاشة الرئيسية لقراءة وصفه، أو انقر شارة المفاتيح لفتح إعداده '
       'مباشرة. يحتفظ صف الأوضاع بلغتي مصدر وهدف مستقلتين لترجمة المنطقة والشاشة والترجمة المستمرة '
       'والتحديد والاستبدال.',
       "يتعرف <span class='item-title'>النسخ</span> على نص المنطقة المحددة وينسخه.",
       "يتعرف <span class='item-title'>ترجمة منطقة</span> على نص المنطقة المحددة ويترجمه.",
       "يترجم <span class='item-title'>الشاشة كاملة</span> كتل النص الظاهرة على الشاشة.",
       "يبدأ <span class='item-title'>المستمر</span> بالاختصار Ctrl+Alt+G، ثم تختار منطقة نصية أو أكثر "
       'لتتجدد ترجماتها في مكانها. اضغط الاختصار مجددًا للإيقاف.',
       "يترجم <span class='item-title'>التحديد</span> النص المحدد حاليًا في تطبيق آخر.",
       "يستبدل <span class='item-title'>الترجمة واستبدال التحديد</span> النص بترجمته فقط إذا بقي النص "
       'نفسه محددًا في النافذة نفسها. وإلا، ينسخ الترجمة بأمان.',
       "يخفي <span class='item-title'>النافذة</span> التطبيق إلى وجهته السابقة أو يستعيده من علبة "
       'النظام أو شريط المهام.',
       "لتغيير اختصار غير مريح، افتح <span class='item-title'>الإعدادات → ضبط الاختصارات</span>، وانقر "
       'حقله ثم اضغط مجموعة مفاتيح جديدة. يمسح Esc الحقل، وتُطبق التغييرات فورًا.']),
     ('تطبيق محمول',
      ['يحفظ التطبيق الإعدادات والسجل والذاكرة المؤقتة والمحركات المحلية الاختيارية بجوار مجلد '
       'البرنامج.',
       'انقل المجلد إلى موقعه النهائي قبل تفعيل التشغيل التلقائي أو إنشاء الاختصارات.'])],

    'tr': [('Hızlı başlangıç',
      ['<b>1.</b> Kopyalama veya çeviri kısayoluna basın.',
       '<b>2.</b> Gerekirse yakalama araç çubuğundan metnin dilini seçin.',
       '<b>3.</b> Tanınacak metni seçmek için fareyi sürükleyin.',
       '<b>4.</b> Uygulama tanınan metni kopyalar veya çeviriyi gösterir.']),
     ('Arayüz dili',
      ['Arayüz dilini değiştirmek için başlık çubuğundaki bayrak düğmesini kullanın.',
       'Ana pencere, ayarlar, kısayollar, geçmiş ekranları, tepsi menüsü ve bu SSS seçilen dili '
       'kullanır.',
       'OCR ve çeviri dili arayüz dilinden bağımsız seçilir.']),
     ('Çevirmenler',
      ["<span class='item-title'>Google</span> - hızlı çevrimiçi çeviri, varsayılan olarak önerilir.",
       "<span class='item-title'>Argos</span> - çevrimdışı ve özel, yerel dil paketleri gerektirir.",
       "<span class='item-title'>Hy-MT</span> - yerel dil modeli paketi, Ayarlardan ayrıca kurulur.",
       "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - alternatif çevrimiçi "
       'sağlayıcılar.']),
     ('OCR motorları',
      ["<span class='item-title'>Windows</span> - Windows'a yerleşik ve hızlıdır; kurulu Windows dil "
       'paketlerine bağlıdır.',
       "<span class='item-title'>Tesseract</span> - çevrimdışı OCR; yerel taşınabilir paketi "
       'Ayarlardan indirebilirsiniz.',
       "<span class='item-title'>AUTO</span> OCR'dan önce dili bilemez. Windows OCR ile kurulu dilleri "
       'deneyip en okunabilir sonucu seçer.',
       'Gerekli Windows OCR dili yoksa Windows dil paketini kurun, belirli bir dil seçin veya '
       'Tesseract kullanın.']),
     ('Ayarlar: sağdaki üç liste',
      ["<span class='item-title'>OCR</span> ekrandaki metni okuyan motoru seçer. Yalnızca kurulu "
       "motorlar sunulur. Motorları <span class='item-title'>Dil paketleri</span> içindeki "
       'sekmelerinden kurup kaldırabilirsiniz.',
       "<span class='item-title'>Çeviri</span> sağlayıcıyı seçer. Çevrimiçi sağlayıcılar metni "
       'sunucularına gönderir; Argos ve Hy-MT bu bilgisayarda tutar.',
       "<span class='item-title'>Pencereyi göster</span> sonuç penceresini açan işlemleri seçer: "
       'seçili metin, ekran alanı çevirisi ve Çevir düğmesi.',
       'Bu üç seçenek bağımsızdır; istediğiniz birleşimi seçebilirsiniz. İşaretlenmeyen işlem de '
       'çevirir &mdash; pencere açmak yerine sonucu doğrudan panoya kopyalar.',
       'Kapalı alan etkin seçenekleri listeler; üçü aynıysa Tümü veya Hiçbiri yazar. Tam liste için '
       'üzerine gelin.']),
     ('Ayarlar: onay kutuları',
      ["<span class='item-title'>İşletim sistemiyle başlat</span> Windows açıldığında uygulamayı "
       'başlatır.',
       "<span class='item-title'>Gölge modunda başlat</span> tepside gizli başlatır. Kısayollar "
       'çalışır; tepsi simgesi pencereyi açar.',
       "<span class='item-title'>Çevrilen metni kopyala</span> her çeviriyi hazır olur olmaz panoya "
       'koyar.',
       "<span class='item-title'>Kopyalama geçmişini kaydet</span> ve <span class='item-title'>Çeviri "
       'geçmişini kaydet</span> kopyalanan ve çevrilen metinleri saklar. Kapalıyken diske yazılmaz.',
       "<span class='item-title'>OCR sırasında pencereyi görünür tut</span> seçim yaparken ana "
       'pencerenin gizlenmesini önler.',
       "<span class='item-title'>OCR sırasında ekranı dondur</span> hareket eden veya kaybolan metni "
       'yakalamak için görüntüyü sabitler.']),
     ('Ayarlar: düğmeler',
      ["<span class='item-title'>Önbelleği temizle</span> çeviri önbelleğini ve geçici dosyaları "
       'siler. Kurulu motorlar ve dil paketleri kalır.',
       "<span class='item-title'>Sıfırla</span> ayarları varsayılana döndürür. Hiçbir şey kaldırılmaz.",
       "<span class='item-title'>Güncelle</span> yeni sürümü denetler ve taşınabilir klasörü yenisiyle "
       'değiştirir.',
       "<span class='item-title'>Dil paketleri</span> OCR dillerini ve Argos yönlerini önceden kurar.",
       "<span class='item-title'>Kopyalama geçmişi</span> ve <span class='item-title'>Çeviri "
       'geçmişi</span> kaydedilenleri açar. İlgili kutu kapalıyken boş kalırlar.',
       "<span class='item-title'>Kısayolları ayarla</span> kopyalama, OCR, tam ekran, güvenli seçim "
       'çevirisi, çevirip değiştirme ve göster/gizle kısayollarını belirler.']),
     ('Kısayollar',
      ['Açıklama için ana ekrandaki kısayolun üzerine gelin veya ilgili ayarı açmak için tuş etiketine '
       'tıklayın. Mod satırı OCR, Tam ekran, Dinamik, Seçim ve Değiştir için ayrı dil çiftleri saklar.',
       "<span class='item-title'>Kopyala</span> seçili alanı tanır ve metni kopyalar.",
       "<span class='item-title'>OCR çevirisi</span> seçili alanı tanır ve çevirir.",
       "<span class='item-title'>Tam ekran</span> ekrandaki görünür metin bloklarını çevirir.",
       "<span class='item-title'>Dinamik</span> Ctrl+Alt+G ile başlar; bir veya daha fazla alan "
       'seçmenizi sağlar ve çevirileri yerinde günceller. Durdurmak için kısayola tekrar basın.',
       "<span class='item-title'>Seçim</span> başka uygulamadaki seçili metni çevirir.",
       "<span class='item-title'>Seçimi çevirip değiştir</span> yalnızca aynı pencerede aynı metin "
       'seçiliyse çeviriyi yazar. Aksi durumda çeviriyi güvenle kopyalar.',
       "<span class='item-title'>Pencere</span> uygulamayı önceki yerine gizler veya tepsiden/görev "
       'çubuğundan geri getirir.',
       "Kısayol uygun değilse <span class='item-title'>Ayarlar → Kısayolları ayarla</span> bölümünde "
       'alanına tıklayıp yeni birleşime basın. Esc alanı temizler; değişiklikler hemen uygulanır.']),
     ('Taşınabilir uygulama',
      ['Ayarlar, geçmiş, önbellek ve isteğe bağlı yerel motorlar program klasörünün yanında saklanır.',
       'Otomatik başlatmayı veya kısayolları etkinleştirmeden önce klasörü kalıcı konumuna taşıyın.'])],
    'hi': [('जल्दी शुरू करें',
      ['<b>1.</b> कॉपी या अनुवाद शॉर्टकट दबाएँ।',
       '<b>2.</b> ज़रूरत हो तो कैप्चर टूलबार में टेक्स्ट की भाषा चुनें।',
       '<b>3.</b> जिस टेक्स्ट को पहचानना है, उस पर माउस खींचकर उसे चुनें।',
       '<b>4.</b> ऐप पहचाना टेक्स्ट कॉपी करता है या अनुवाद दिखाता है।']),
     ('इंटरफ़ेस की भाषा',
      ['इंटरफ़ेस की भाषा बदलने के लिए शीर्षक पट्टी के झंडे का बटन दबाएँ।',
       'मुख्य विंडो, सेटिंग्स, शॉर्टकट, इतिहास, ट्रे मेनू और ये सवाल-जवाब चुनी भाषा में दिखेंगे।',
       'OCR और अनुवाद की भाषा इंटरफ़ेस की भाषा से अलग चुनी जाती है।']),
     ('अनुवादक',
      ["<span class='item-title'>Google</span> - तेज़ ऑनलाइन अनुवाद, सामान्य उपयोग के लिए सुझाया गया।",
       "<span class='item-title'>Argos</span> - ऑफ़लाइन और निजी, स्थानीय भाषा पैकेज चाहिए।",
       "<span class='item-title'>Hy-MT</span> - स्थानीय भाषा मॉडल पैकेज, सेटिंग्स से अलग इंस्टॉल करें।",
       "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - वैकल्पिक ऑनलाइन प्रदाता।"]),
     ('OCR इंजन',
      ["<span class='item-title'>Windows</span> - Windows में शामिल तेज़ इंजन; इंस्टॉल किए Windows "
       'भाषा पैकेज पर निर्भर है।',
       "<span class='item-title'>Tesseract</span> - ऑफ़लाइन OCR इंजन; सेटिंग्स से स्थानीय पोर्टेबल "
       'पैकेज डाउनलोड करें।',
       "<span class='item-title'>AUTO</span> OCR से पहले भाषा नहीं जानता। Windows OCR में इंस्टॉल "
       'भाषाएँ आज़माकर सबसे पठनीय परिणाम चुनता है।',
       'ज़रूरी Windows OCR भाषा न हो तो उसका Windows भाषा पैकेज इंस्टॉल करें, विशिष्ट भाषा चुनें या '
       'Tesseract इस्तेमाल करें।']),
     ('सेटिंग्स: दाईं ओर की तीन सूचियाँ',
      ["<span class='item-title'>OCR</span> स्क्रीन का टेक्स्ट पढ़ने वाला इंजन चुनता है। सिर्फ़ "
       "इंस्टॉल इंजन दिखते हैं। इन्हें <span class='item-title'>भाषा पैकेज</span> में उनके टैब से "
       'इंस्टॉल या हटाएँ।',
       "<span class='item-title'>अनुवाद</span> प्रदाता चुनता है। ऑनलाइन प्रदाता टेक्स्ट बाहर भेजते "
       'हैं; Argos और Hy-MT इसे इसी कंप्यूटर पर रखते हैं।',
       "<span class='item-title'>विंडो दिखाएँ</span> तय करता है किन क्रियाओं पर परिणाम खुले: चुने "
       'टेक्स्ट का अनुवाद, स्क्रीन क्षेत्र का अनुवाद और अनुवाद बटन।',
       'तीनों विकल्प स्वतंत्र हैं। बिना टिक वाली क्रिया भी अनुवाद करती है &mdash; विंडो खोलने के बजाय '
       'परिणाम सीधे क्लिपबोर्ड पर कॉपी होता है।',
       'बंद बॉक्स चालू विकल्प दिखाता है; तीनों एक जैसे हों तो सभी या कभी नहीं दिखता है। पूरी सूची के '
       'लिए माउस रखें।']),
     ('सेटिंग्स: चेकबॉक्स',
      ["<span class='item-title'>सिस्टम के साथ शुरू करें</span> Windows शुरू होने पर ऐप चलाता है।",
       "<span class='item-title'>छाया मोड में शुरू करें</span> ट्रे में छिपाकर शुरू करता है। शॉर्टकट "
       'काम करते हैं; ट्रे आइकन से विंडो खोलें।',
       "<span class='item-title'>अनुवादित टेक्स्ट कॉपी करें</span> हर तैयार अनुवाद क्लिपबोर्ड पर रखता "
       'है।',
       "<span class='item-title'>कॉपी इतिहास सहेजें</span> और <span class='item-title'>अनुवाद इतिहास "
       'सहेजें</span> आपके टेक्स्ट रखते हैं। बंद रखने पर डिस्क पर कुछ नहीं लिखा जाता।',
       "<span class='item-title'>OCR के दौरान विंडो दिखाएँ</span> क्षेत्र चुनते समय मुख्य विंडो को "
       'छिपने से रोकता है।',
       "<span class='item-title'>OCR के दौरान स्क्रीन स्थिर करें</span> हिलते या गायब होते टेक्स्ट को "
       'कैप्चर करने के लिए दृश्य रोकता है।']),
     ('सेटिंग्स: बटन',
      ["<span class='item-title'>कैश साफ़ करें</span> पुराने कैश और अस्थायी फ़ाइलें हटाता है। इंस्टॉल "
       'इंजन और भाषा पैकेज रहते हैं।',
       "<span class='item-title'>रीसेट</span> सेटिंग्स डिफ़ॉल्ट पर लौटाता है। कुछ अनइंस्टॉल नहीं होता।",
       "<span class='item-title'>अपडेट</span> नया संस्करण जाँचकर पोर्टेबल फ़ोल्डर बदलता है।",
       "<span class='item-title'>भाषा पैकेज</span> से OCR भाषाएँ और Argos की भाषा जोड़ियाँ पहले "
       'इंस्टॉल करें।',
       "<span class='item-title'>कॉपी इतिहास</span> और <span class='item-title'>अनुवाद इतिहास</span> "
       'सहेजा टेक्स्ट खोलते हैं। संबंधित विकल्प बंद हो तो खाली रहते हैं।',
       "<span class='item-title'>शॉर्टकट सेट करें</span> से कॉपी, OCR, पूरी स्क्रीन, चयन अनुवाद, "
       'अनुवाद से बदलें और दिखाएँ/छिपाएँ के शॉर्टकट तय करें।']),
     ('शॉर्टकट',
      ['विवरण के लिए मुख्य स्क्रीन पर शॉर्टकट पर माउस रखें या उसकी सेटिंग खोलने के लिए कुंजी बैज '
       'दबाएँ। मोड पंक्ति OCR, पूरी स्क्रीन, गतिशील, चयन और बदलें के लिए अलग भाषा जोड़ी रखती है।',
       "<span class='item-title'>कॉपी करें</span> चुना क्षेत्र पहचानकर टेक्स्ट कॉपी करता है।",
       "<span class='item-title'>OCR अनुवाद</span> चुना क्षेत्र पहचानकर अनुवाद करता है।",
       "<span class='item-title'>पूरी स्क्रीन</span> स्क्रीन पर दिखाई देने वाले टेक्स्ट खंडों का "
       'अनुवाद करता है।',
       "<span class='item-title'>गतिशील</span> Ctrl+Alt+G से शुरू होता है; एक या अधिक क्षेत्र चुनकर "
       'उनके अनुवाद वहीं अपडेट रखें। रोकने के लिए शॉर्टकट दोबारा दबाएँ।',
       "<span class='item-title'>चयन</span> दूसरे ऐप के चुने टेक्स्ट का अनुवाद करता है।",
       "<span class='item-title'>चयन का अनुवाद करके बदलें</span> उसी विंडो में वही टेक्स्ट चुना हो तभी "
       'लिखता है। अन्यथा अनुवाद सुरक्षित रूप से कॉपी होता है।',
       "<span class='item-title'>विंडो</span> ऐप को पिछली जगह छिपाता है या ट्रे/टास्कबार से वापस लाता "
       'है।',
       "शॉर्टकट बदलने के लिए <span class='item-title'>सेटिंग्स → शॉर्टकट सेट करें</span> में उसका "
       'बॉक्स क्लिक करके नई कुंजियाँ दबाएँ। Esc से साफ़ करें; बदलाव तुरंत लागू होते हैं।']),
     ('पोर्टेबल ऐप',
      ['सेटिंग्स, इतिहास, कैश और वैकल्पिक स्थानीय इंजन प्रोग्राम फ़ोल्डर के पास रखे जाते हैं।',
       'अपने आप शुरू करना या शॉर्टकट बनाने से पहले फ़ोल्डर को अंतिम स्थान पर रखें।'])],
    'id': [('Mulai cepat',
      ['<b>1.</b> Tekan pintasan salin atau terjemahkan.',
       '<b>2.</b> Jika perlu, pilih bahasa teks di bilah alat tangkapan layar.',
       '<b>3.</b> Seret penunjuk untuk memilih teks yang ingin dikenali.',
       '<b>4.</b> Aplikasi menyalin teks yang dikenali atau menampilkan terjemahan.']),
     ('Bahasa antarmuka',
      ['Gunakan tombol bendera di bilah judul untuk mengganti bahasa antarmuka.',
       'Jendela utama, pengaturan, pintasan, riwayat, menu baki sistem, dan FAQ ini mengikuti bahasa '
       'pilihan.',
       'Pilihan bahasa OCR dan terjemahan terpisah dari bahasa antarmuka.']),
     ('Penerjemah',
      ["<span class='item-title'>Google</span> - terjemahan daring cepat, disarankan secara bawaan.",
       "<span class='item-title'>Argos</span> - luring dan privat, memerlukan paket bahasa lokal.",
       "<span class='item-title'>Hy-MT</span> - paket model bahasa lokal, dipasang terpisah dari "
       'Pengaturan.',
       "<span class='item-title'>MyMemory, Lingva, LibreTranslate</span> - penyedia daring "
       'alternatif.']),
     ('Mesin OCR',
      ["<span class='item-title'>Windows</span> - bawaan Windows, cepat, bergantung pada paket bahasa "
       'Windows yang terpasang.',
       "<span class='item-title'>Tesseract</span> - OCR luring; Pengaturan dapat mengunduh paket "
       'portabel lokal.',
       "<span class='item-title'>AUTO</span> tidak mengetahui bahasa sebelum OCR. Dengan Windows OCR, "
       'mode ini mencoba bahasa terpasang dan memilih hasil paling terbaca.',
       'Jika bahasa yang diperlukan belum ada di Windows OCR, pasang paket bahasanya, pilih bahasa '
       'tertentu, atau gunakan Tesseract.']),
     ('Pengaturan: tiga daftar di kanan',
      ["<span class='item-title'>OCR</span> memilih mesin pembaca teks layar. Hanya mesin terpasang "
       'yang ditawarkan. Pasang dan hapus mesin pada tab masing-masing di <span '
       "class='item-title'>Paket bahasa</span>.",
       "<span class='item-title'>Terjemahan</span> memilih penyedia. Penyedia daring mengirim teks ke "
       'layanan mereka; Argos dan Hy-MT menyimpannya di komputer ini.',
       "<span class='item-title'>Tampilkan jendela</span> memilih tindakan yang membuka hasil: teks "
       'pilihan, area layar, dan tombol Terjemahkan.',
       'Ketiganya terpisah dan dapat dikombinasikan. Tindakan tanpa centang tetap menerjemahkan '
       '&mdash; hasil langsung disalin ke papan klip tanpa membuka jendela.',
       'Kolom tertutup menampilkan opsi aktif, atau Semua dan Tidak pernah jika ketiganya sama. '
       'Arahkan kursor untuk daftar lengkap.']),
     ('Pengaturan: kotak centang',
      ["<span class='item-title'>Mulai bersama OS</span> menjalankan aplikasi saat Windows dimulai.",
       "<span class='item-title'>Mulai dalam mode bayangan</span> memulai tersembunyi di baki sistem. "
       'Pintasan tetap bekerja, ikon baki membuka jendela.',
       "<span class='item-title'>Salin teks terjemahan</span> menyalin setiap terjemahan ke papan klip "
       'begitu siap.',
       "<span class='item-title'>Simpan riwayat salinan</span> dan <span class='item-title'>Simpan "
       'riwayat terjemahan</span> menyimpan teks Anda. Nonaktifkan agar tidak ditulis ke disk.',
       "<span class='item-title'>Tetap tampilkan jendela saat OCR</span> mencegah jendela utama "
       'tersembunyi saat memilih area.',
       "<span class='item-title'>Bekukan layar saat OCR</span> menahan gambar agar teks bergerak atau "
       'menghilang dapat ditangkap.']),
     ('Pengaturan: tombol',
      ["<span class='item-title'>Bersihkan cache</span> menghapus cache terjemahan dan berkas "
       'sementara. Mesin dan paket bahasa tetap terpasang.',
       "<span class='item-title'>Reset</span> mengembalikan pengaturan bawaan tanpa menghapus "
       'instalasi apa pun.',
       "<span class='item-title'>Pembaruan</span> memeriksa versi baru dan mengganti folder portabel.",
       "<span class='item-title'>Paket bahasa</span> memasang bahasa OCR dan arah Argos terlebih "
       'dahulu.',
       "<span class='item-title'>Riwayat salinan</span> dan <span class='item-title'>Riwayat "
       'terjemahan</span> membuka data tersimpan. Keduanya kosong jika kotak centang terkait nonaktif.',
       "<span class='item-title'>Atur pintasan</span> mengatur salin, OCR, layar penuh, terjemahan "
       'pilihan aman, terjemahkan dan ganti, serta tampilkan/sembunyikan.']),
     ('Pintasan',
      ['Arahkan kursor ke pintasan untuk deskripsi, atau klik lencana tombol untuk membuka '
       'pengaturannya. Baris mode menyimpan pasangan bahasa terpisah untuk OCR, Layar penuh, Dinamis, '
       'Pilihan, dan Ganti.',
       "<span class='item-title'>Salin</span> mengenali area pilihan dan menyalin teks.",
       "<span class='item-title'>Terjemahan OCR</span> mengenali dan menerjemahkan area pilihan.",
       "<span class='item-title'>Layar penuh</span> menerjemahkan blok teks yang terlihat di layar.",
       "<span class='item-title'>Dinamis</span> dimulai dengan Ctrl+Alt+G, memungkinkan pemilihan "
       'beberapa area dan memperbarui terjemahan di tempat. Tekan lagi untuk berhenti.',
       "<span class='item-title'>Pilihan</span> menerjemahkan teks pilihan dari aplikasi lain.",
       "<span class='item-title'>Terjemahkan dan ganti pilihan</span> menulis hasil hanya jika teks "
       'yang sama masih dipilih di jendela yang sama. Jika tidak, terjemahan disalin dengan aman.',
       "<span class='item-title'>Jendela</span> menyembunyikan aplikasi ke tempat sebelumnya atau "
       'memulihkannya dari baki/bilah tugas.',
       "Jika kombinasi tidak nyaman, buka <span class='item-title'>Pengaturan → Atur pintasan</span>, "
       'klik kolom dan tekan kombinasi baru. Esc mengosongkan kolom; perubahan langsung berlaku.']),
     ('Aplikasi portabel',
      ['Aplikasi menyimpan konfigurasi, riwayat, cache, dan mesin lokal opsional di samping folder '
       'program.',
       'Pindahkan folder ke lokasi akhirnya sebelum mengaktifkan mulai otomatis atau membuat '
       'pintasan.'])],
}


HELP_INTRO = {
    "en": (
        "Click'n'Translate is a portable assistant for screen OCR, quick translation, hotkeys and optional offline engines. "
        "Use this FAQ as a map; the interactive guide can be launched again from the button below."
    ),
    "ru": (
        "Click'n'Translate - портативный помощник для OCR с экрана, быстрого перевода, горячих клавиш и офлайн-движков. "
        "Этот FAQ работает как карта программы; интерактивное обучение можно снова запустить кнопкой ниже."
    ),
    "es": (
        "Click'n'Translate es un asistente portátil para OCR de pantalla, traducción rápida, atajos y motores offline opcionales. "
        "Este FAQ sirve como mapa; la guía interactiva se puede abrir de nuevo con el botón inferior."
    ),
    "de": (
        "Click'n'Translate ist ein portabler Assistent für Bildschirm-OCR, schnelle Übersetzung, Hotkeys und optionale Offline-Engines. "
        "Diese FAQ ist die Karte; die interaktive Tour kann unten erneut gestartet werden."
    ),
    "fr": (
        "Click'n'Translate est un assistant portable pour OCR d'écran, traduction rapide, raccourcis et moteurs offline optionnels. "
        "Cette FAQ sert de carte; le guide interactif peut être relancé avec le bouton en bas."
    ),
    "zh": (
        "Click'n'Translate 是便携式屏幕 OCR、快速翻译、快捷键和可选离线引擎助手。"
        "这份 FAQ 是功能地图；底部按钮可以重新启动交互式引导。"
    ),

    'pt': ("Click'n'Translate é um assistente portátil para OCR de tela, tradução rápida, atalhos e "
     'mecanismos off-line opcionais. Use este FAQ como um mapa; o guia interativo pode ser iniciado '
     'novamente a partir do botão abaixo.'),
    'it': ("Click'n'Translate è un assistente portatile per OCR dello schermo, traduzione rapida, "
     'scorciatoie e motori offline opzionali. Usa queste FAQ come una mappa; la guida interattiva può '
     'essere lanciata nuovamente dal pulsante sottostante.'),

    'ar': ("Click'n'Translate مساعد محمول للتعرف على نص الشاشة والترجمة السريعة والاختصارات، مع محركات "
     'اختيارية دون اتصال. استخدم هذه الأسئلة الشائعة كدليل، ويمكنك إعادة تشغيل الجولة التفاعلية من '
     'الزر أدناه.'),

    'tr': ("Click'n'Translate; ekran OCR'ı, hızlı çeviri, kısayollar ve isteğe bağlı çevrimdışı motorlar "
     'sunan taşınabilir bir yardımcıdır. Bu SSS yol haritanızdır; etkileşimli rehberi aşağıdan yeniden '
     'başlatabilirsiniz.'),
    'hi': ("Click'n'Translate स्क्रीन OCR, तेज़ अनुवाद, शॉर्टकट और वैकल्पिक ऑफ़लाइन इंजन वाला पोर्टेबल सहायक "
     'है। इन सवाल-जवाब से मदद लें; नीचे के बटन से इंटरैक्टिव गाइड फिर शुरू करें।'),
    'id': ("Click'n'Translate adalah asisten portabel untuk OCR layar, terjemahan cepat, pintasan, dan mesin "
     'luring opsional. Gunakan FAQ ini sebagai panduan; panduan interaktif dapat dimulai lagi dari '
     'tombol di bawah.'),
}

HELP_EXTRA_CONTENT = {
    "en": [
        ("Best OCR results", [
            "Select only the text area, not the whole window. Smaller captures are faster and cleaner.",
            "Use <span class='item-title'>Freeze screen during OCR</span> when the source moves, fades, or disappears.",
            "If Windows OCR misses a language, try Tesseract or install the needed Windows language pack.",
        ]),
        ("Offline packages", [
            "<span class='item-title'>Tesseract</span> adds offline OCR and many recognition languages.",
            "<span class='item-title'>Argos</span> is offline translation with small language packages.",
            "<span class='item-title'>Hy-MT</span> is a larger local model; install it only when you need offline quality and have disk space.",
        ]),
        ("Updates and portable mode", [
            "On start-up the app quietly asks GitHub for the newest release. If yours is current you see nothing; if not, you are offered <span class='item-title'>Update now</span>, <span class='item-title'>Skip this version</span> or <span class='item-title'>Later</span>. A skipped version is never offered again.",
            "The update button downloads the release archive and replaces the portable folder automatically.",
            "Keep the app in a stable folder before enabling autostart, otherwise Windows may point to the old path.",
            "Config, cache, history and local engines live in the program data folder so the app can move as one package.",
        ]),
        ("Privacy", [
            "Online providers send text to their service. Use Argos, Hy-MT and Tesseract when you need local-only work.",
            "History and copy history are optional; turn them off if you do not want text stored locally.",
        ]),
    ],
    "ru": [
        ("Как получить точный OCR", [
            "Выделяй только область с текстом, а не всё окно. Маленький захват быстрее и чище.",
            "Включай <span class='item-title'>Заморозку экрана при OCR</span>, если текст движется, пропадает или меняется.",
            "Если Windows OCR не видит язык, попробуй Tesseract или установи нужный языковой пакет Windows.",
        ]),
        ("Офлайн-пакеты", [
            "<span class='item-title'>Tesseract</span> добавляет офлайн OCR и много языков распознавания.",
            "<span class='item-title'>Argos</span> даёт офлайн-перевод через небольшие языковые пакеты.",
            "<span class='item-title'>Hy-MT</span> - крупная локальная модель; ставь её, когда нужна офлайн-точность и есть место на диске.",
        ]),
        ("Обновления и portable-режим", [
            "При запуске программа тихо спрашивает у GitHub последний релиз. Если версия свежая, вы ничего не увидите; если нет — предложит <span class='item-title'>Обновить</span>, <span class='item-title'>Пропустить эту версию</span> или <span class='item-title'>Позже</span>. Пропущенная версия больше не предлагается.",
            "Кнопка обновления скачивает архив релиза и автоматически заменяет portable-папку.",
            "Перед автозапуском положи программу в постоянную папку, иначе Windows может помнить старый путь.",
            "Конфиг, кэш, история и локальные движки лежат в папке данных программы, поэтому её можно переносить целиком.",
        ]),
        ("Приватность", [
            "Онлайн-провайдеры отправляют текст в свой сервис. Для локальной работы используй Argos, Hy-MT и Tesseract.",
            "История переводов и копирования необязательны; отключи их, если не хочешь хранить текст локально.",
        ]),
    ],
    "es": [
        ("Mejor OCR", [
            "Selecciona solo el área con texto, no toda la ventana.",
            "Usa <span class='item-title'>Congelar pantalla durante OCR</span> si el texto se mueve o desaparece.",
            "Si Windows OCR no reconoce un idioma, prueba Tesseract o instala el paquete de idioma de Windows.",
        ]),
        ("Paquetes offline", [
            "<span class='item-title'>Tesseract</span> agrega OCR offline y muchos idiomas.",
            "<span class='item-title'>Argos</span> traduce offline con paquetes pequeños.",
            "<span class='item-title'>Hy-MT</span> es un modelo local más grande para mejor calidad offline.",
        ]),
        ("Actualizaciones y modo portátil", [
            "Al iniciarse, la app consulta discretamente el último lanzamiento en GitHub. Si tu versión está al día no verás nada; si no, te ofrece <span class='item-title'>Actualizar</span>, <span class='item-title'>Omitir esta versión</span> o <span class='item-title'>Más tarde</span>. Una versión omitida no se vuelve a proponer.",
            "El botón de actualización descarga el release y reemplaza la carpeta portable.",
            "Coloca la app en una carpeta fija antes de activar inicio automático.",
            "Config, caché, historial y motores locales viven junto a la app.",
        ]),
        ("Privacidad", [
            "Los proveedores online reciben el texto. Para trabajo local usa Argos, Hy-MT y Tesseract.",
            "El historial es opcional; desactívalo si no quieres guardar texto localmente.",
        ]),
    ],
    "de": [
        ("Bessere OCR-Ergebnisse", [
            "Markiere nur den Textbereich, nicht das ganze Fenster.",
            "Nutze <span class='item-title'>Bildschirm einfrieren</span>, wenn Text sich bewegt oder verschwindet.",
            "Wenn Windows OCR eine Sprache nicht erkennt, nutze Tesseract oder installiere das Windows-Sprachpaket.",
        ]),
        ("Offline-Pakete", [
            "<span class='item-title'>Tesseract</span> ergänzt Offline-OCR und viele Sprachen.",
            "<span class='item-title'>Argos</span> übersetzt offline mit kleinen Sprachpaketen.",
            "<span class='item-title'>Hy-MT</span> ist ein größeres lokales Modell für bessere Offline-Qualität.",
        ]),
        ("Updates und Portable-Modus", [
            "Beim Start fragt die App still nach dem neuesten Release auf GitHub. Ist Ihre Version aktuell, sehen Sie nichts; sonst bietet sie <span class='item-title'>Jetzt aktualisieren</span>, <span class='item-title'>Diese Version überspringen</span> oder <span class='item-title'>Später</span> an. Eine übersprungene Version wird nicht erneut angeboten.",
            "Der Update-Button lädt das Release und ersetzt den portablen Ordner.",
            "Lege die App vor Autostart in einen festen Ordner.",
            "Konfig, Cache, Verlauf und lokale Engines liegen neben der App.",
        ]),
        ("Datenschutz", [
            "Online-Anbieter erhalten den Text. Für lokale Arbeit nutze Argos, Hy-MT und Tesseract.",
            "Verlauf ist optional; ausschalten, wenn lokal nichts gespeichert werden soll.",
        ]),
    ],
    "fr": [
        ("Meilleur OCR", [
            "Sélectionne seulement la zone de texte, pas toute la fenêtre.",
            "Utilise <span class='item-title'>Figer l'écran pendant l'OCR</span> si le texte bouge ou disparaît.",
            "Si Windows OCR ne reconnaît pas une langue, essaie Tesseract ou installe le module Windows.",
        ]),
        ("Modules offline", [
            "<span class='item-title'>Tesseract</span> ajoute OCR offline et beaucoup de langues.",
            "<span class='item-title'>Argos</span> traduit offline avec de petits modules.",
            "<span class='item-title'>Hy-MT</span> est un modèle local plus grand pour meilleure qualité offline.",
        ]),
        ("Mises à jour et mode portable", [
            "Au démarrage, l'app interroge discrètement GitHub sur la dernière version. Si la vôtre est à jour, rien ne s'affiche ; sinon elle propose <span class='item-title'>Mettre à jour</span>, <span class='item-title'>Ignorer cette version</span> ou <span class='item-title'>Plus tard</span>. Une version ignorée n'est plus proposée.",
            "Le bouton de mise à jour télécharge le release et remplace le dossier portable.",
            "Place l'app dans un dossier stable avant d'activer le démarrage automatique.",
            "Config, cache, historique et moteurs locaux restent à côté de l'app.",
        ]),
        ("Confidentialité", [
            "Les fournisseurs en ligne reçoivent le texte. Pour rester local, utilise Argos, Hy-MT et Tesseract.",
            "L'historique est optionnel; désactive-le si tu ne veux rien stocker localement.",
        ]),
    ],
    "zh": [
        ("提升 OCR 准确率", [
            "只选择文字区域，不要截取整个窗口。",
            "如果文字会移动或消失，请使用 <span class='item-title'>OCR 时冻结屏幕</span>。",
            "如果 Windows OCR 缺少语言，请尝试 Tesseract 或安装 Windows 语言包。",
        ]),
        ("离线包", [
            "<span class='item-title'>Tesseract</span> 提供离线 OCR 和多语言识别。",
            "<span class='item-title'>Argos</span> 使用小型语言包进行离线翻译。",
            "<span class='item-title'>Hy-MT</span> 是更大的本地模型，适合需要离线质量时使用。",
        ]),
        ("更新和便携模式", [
            "启动时应用会静默向 GitHub 查询最新版本。已是最新则不会打扰你；否则会提供<span class='item-title'>立即更新</span>、<span class='item-title'>跳过此版本</span>或<span class='item-title'>稍后</span>。跳过的版本不会再次提示。",
            "更新按钮会下载 release 压缩包并替换便携文件夹。",
            "启用自启动前，请把程序放到固定位置。",
            "配置、缓存、历史和本地引擎都保存在程序数据目录中。",
        ]),
        ("隐私", [
            "在线提供商会接收文本。需要本地处理时请使用 Argos、Hy-MT 和 Tesseract。",
            "历史记录是可选的；如果不想本地保存文本，可以关闭。",
        ]),
    ],

    'pt': [('Melhores resultados de OCR',
      ['Selecione apenas a área de texto, não a janela inteira. Capturas menores são mais rápidas e '
       'limpas.',
       "Use <span class='item-title'>Congelar tela durante OCR</span> quando a fonte se move, "
       'desaparece ou desaparece.',
       'Se faltar um idioma no Windows OCR, tente Tesseract ou instale o pacote de idiomas Windows '
       'necessário.']),
     ('Pacotes off-line',
      ["<span class='item-title'>Tesseract</span> adiciona OCR offline e muitos idiomas de "
       'reconhecimento.',
       "<span class='item-title'>Argos</span> é uma tradução offline com pequenos pacotes de idiomas.",
       "<span class='item-title'>Hy-MT</span> é um modelo local maior; instale-o somente quando "
       'precisar de qualidade offline e tiver espaço em disco.']),
     ('Atualizações e modo portátil',
      ['Na inicialização, o aplicativo solicita silenciosamente ao GitHub a versão mais recente. Se o '
       'seu estiver atual, você não verá nada; caso contrário, será oferecido a você <span '
       "class='item-title'>Atualizar agora</span>, <span class='item-title'>Pular esta versão</span> "
       "ou <span class='item-title'>Mais tarde</span>. Uma versão ignorada nunca mais será oferecida.",
       'O botão de atualização baixa o arquivo de lançamento e substitui a pasta portátil '
       'automaticamente.',
       'Mantenha o aplicativo em uma pasta estável antes de ativar a inicialização automática, caso '
       'contrário, Windows poderá apontar para o caminho antigo.',
       'Configuração, cache, histórico e mecanismos locais ficam na pasta de dados do programa para '
       'que o aplicativo possa ser movido como um pacote.']),
     ('Privacidade',
      ['Provedores online enviam texto para seus serviços. Use Argos, Hy-MT e Tesseract quando '
       'precisar de trabalho apenas local.',
       'O histórico e o histórico de cópias são opcionais; desative-os se não quiser que o texto seja '
       'armazenado localmente.'])],
    'it': [("I migliori risultati dell'OCR",
      ["Seleziona solo l'area di testo, non l'intera finestra. Le acquisizioni più piccole sono più "
       'veloci e più pulite.',
       "Utilizzare <span class='item-title'>Blocca lo schermo durante l'OCR</span> quando la sorgente "
       'si sposta, si attenua o scompare.',
       'Se a Windows OCR manca una lingua, provare Tesseract o installare il pacchetto lingua Windows '
       'necessario.']),
     ('Pacchetti offline',
      ["<span class='item-title'>Tesseract</span> aggiunge OCR offline e molte lingue di "
       'riconoscimento.',
       "<span class='item-title'>Argos</span> è la traduzione offline con piccoli pacchetti lingua.",
       "<span class='item-title'>Hy-MT</span> è un modello locale più grande; installalo solo quando "
       'hai bisogno della qualità offline e disponi di spazio su disco.']),
     ('Aggiornamenti e modalità portatile',
      ["All'avvio l'app richiede silenziosamente a GitHub la versione più recente. Se il tuo è attuale "
       "non vedi nulla; in caso contrario, ti verrà offerto <span class='item-title'>Aggiorna "
       "ora</span>, <span class='item-title'>Salta questa versione</span> o <span "
       "class='item-title'>Più tardi</span>. Una versione saltata non viene mai più offerta.",
       "Il pulsante Aggiorna scarica l'archivio della versione e sostituisce automaticamente la "
       'cartella portatile.',
       "Conserva l'app in una cartella stabile prima di abilitare l'avvio automatico, altrimenti "
       'Windows potrebbe puntare al vecchio percorso.',
       'Configurazione, cache, cronologia e motori locali risiedono nella cartella dei dati del '
       "programma in modo che l'app possa essere spostata come un unico pacchetto."]),
     ('Privacy',
      ['I fornitori online inviano testo al loro servizio. Utilizza Argos, Hy-MT e Tesseract quando '
       'hai bisogno di lavoro solo locale.',
       'La cronologia e la cronologia delle copie sono facoltative; disattivali se non desideri che il '
       'testo venga archiviato localmente.'])],

    'ar': [('نتائج أفضل للتعرف على النص',
      ['حدد منطقة النص فقط بدلًا من النافذة الكاملة؛ فاللقطات الأصغر أسرع وأوضح.',
       "استخدم <span class='item-title'>تجميد الشاشة أثناء التعرف</span> إذا كان المصدر يتحرك أو "
       'يتلاشى أو يختفي.',
       'إذا لم يدعم محرك Windows لغةً ما، فجرب Tesseract أو ثبّت حزمة اللغة المطلوبة في Windows.']),
     ('الحزم غير المتصلة',
      ["يوفر <span class='item-title'>Tesseract</span> التعرف على النص دون اتصال مع عدد كبير من لغات "
       'التعرف.',
       "يوفر <span class='item-title'>Argos</span> الترجمة دون اتصال باستخدام حزم لغات صغيرة.",
       "يستخدم <span class='item-title'>Hy-MT</span> نموذجًا محليًا أكبر؛ ثبّته عند الحاجة إلى ترجمة "
       'محلية جيدة وتوفر مساحة على القرص.']),
     ('التحديثات والوضع المحمول',
      ['يفحص التطبيق أحدث إصدار على GitHub بهدوء عند بدء التشغيل. إذا كان إصدارك محدثًا، فلا تظهر '
       "رسالة؛ وإلا، يُعرض <span class='item-title'>التحديث الآن</span> أو <span "
       "class='item-title'>تخطي هذا الإصدار</span> أو <span class='item-title'>لاحقًا</span>. لا يُعرض "
       'الإصدار المتخطى مجددًا.',
       'ينزّل زر التحديث أرشيف الإصدار ويستبدل مجلد النسخة المحمولة تلقائيًا.',
       'أبقِ التطبيق في مجلد ثابت قبل تفعيل التشغيل التلقائي، وإلا قد يشير Windows إلى المسار القديم.',
       'توجد الإعدادات والذاكرة المؤقتة والسجل والمحركات المحلية في مجلد بيانات البرنامج، ليبقى '
       'التطبيق قابلًا للنقل كحزمة واحدة.']),
     ('الخصوصية',
      ['ترسل الخدمات المتصلة النصوص إلى خوادمها. استخدم Argos وHy-MT وTesseract للعمل محليًا فقط.',
       'سجلا الترجمة والنسخ اختياريان؛ عطّلهما إذا كنت لا تريد حفظ النصوص محليًا.'])],

    'tr': [('Daha iyi OCR sonuçları',
      ['Tüm pencere yerine yalnızca metin alanını seçin. Küçük yakalamalar daha hızlı ve temizdir.',
       "Kaynak hareket ediyor veya kayboluyorsa <span class='item-title'>OCR sırasında ekranı "
       'dondur</span> seçeneğini kullanın.',
       "Windows OCR dili tanımıyorsa Tesseract'ı deneyin veya Windows dil paketini kurun."]),
     ('Çevrimdışı paketler',
      ["<span class='item-title'>Tesseract</span> çevrimdışı OCR ve birçok tanıma dili ekler.",
       "<span class='item-title'>Argos</span> küçük dil paketleriyle çevrimdışı çevirir.",
       "<span class='item-title'>Hy-MT</span> daha büyük yerel modeldir; yalnızca çevrimdışı kaliteye "
       've yeterli disk alanına ihtiyacınız varsa kurun.']),
     ('Güncellemeler ve taşınabilir mod',
      ["Başlangıçta GitHub'daki son sürüm sessizce denetlenir. Güncelseniz bildirim olmaz; aksi halde "
       "<span class='item-title'>Şimdi güncelle</span>, <span class='item-title'>Bu sürümü atla</span> "
       "veya <span class='item-title'>Daha sonra</span> sunulur. Atlanan sürüm tekrar önerilmez.",
       'Güncelle düğmesi sürüm arşivini indirir ve taşınabilir klasörü otomatik değiştirir.',
       'Otomatik başlatmayı açmadan önce uygulamayı sabit bir klasöre koyun; yoksa Windows eski yolu '
       'kullanabilir.',
       'Ayarlar, önbellek, geçmiş ve yerel motorlar veri klasöründe tutulur; böylece uygulama tek '
       'paket olarak taşınabilir.']),
     ('Gizlilik',
      ['Çevrimiçi sağlayıcılar metni hizmetlerine gönderir. Yalnızca yerel çalışma için Argos, Hy-MT '
       've Tesseract kullanın.',
       'Geçmişler isteğe bağlıdır; metnin yerel kaydedilmesini istemiyorsanız kapatın.'])],
    'hi': [('बेहतर OCR परिणाम',
      ['पूरी विंडो की बजाय सिर्फ़ टेक्स्ट क्षेत्र चुनें। छोटे कैप्चर तेज़ और साफ़ होते हैं।',
       "स्रोत हिलता या गायब होता हो तो <span class='item-title'>OCR के दौरान स्क्रीन स्थिर करें</span> "
       'इस्तेमाल करें।',
       'Windows OCR भाषा न पढ़े तो Tesseract आज़माएँ या ज़रूरी Windows भाषा पैकेज इंस्टॉल करें।']),
     ('ऑफ़लाइन पैकेज',
      ["<span class='item-title'>Tesseract</span> ऑफ़लाइन OCR और कई पहचान भाषाएँ देता है।",
       "<span class='item-title'>Argos</span> छोटे भाषा पैकेज से ऑफ़लाइन अनुवाद करता है।",
       "<span class='item-title'>Hy-MT</span> बड़ा स्थानीय मॉडल है; बेहतर ऑफ़लाइन गुणवत्ता चाहिए और "
       'डिस्क में जगह हो तभी इंस्टॉल करें।']),
     ('अपडेट और पोर्टेबल मोड',
      ['शुरू होते समय ऐप चुपचाप GitHub पर नया संस्करण जाँचता है। नया न हो तो कुछ नहीं दिखता; वरना '
       "<span class='item-title'>अभी अपडेट करें</span>, <span class='item-title'>यह संस्करण "
       "छोड़ें</span> या <span class='item-title'>बाद में</span> चुनें। छोड़ा संस्करण फिर नहीं सुझाया "
       'जाता।',
       'अपडेट बटन संस्करण का संग्रह डाउनलोड करके पोर्टेबल फ़ोल्डर अपने आप बदलता है।',
       'अपने आप शुरू करना चालू करने से पहले ऐप को स्थायी फ़ोल्डर में रखें, वरना Windows पुराने पथ पर '
       'जा सकता है।',
       'सेटिंग्स, कैश, इतिहास और स्थानीय इंजन प्रोग्राम के डेटा फ़ोल्डर में हैं, ताकि ऐप एक पैकेज की '
       'तरह ले जा सकें।']),
     ('गोपनीयता',
      ['ऑनलाइन प्रदाता टेक्स्ट अपनी सेवा को भेजते हैं। सिर्फ़ स्थानीय काम के लिए Argos, Hy-MT और '
       'Tesseract इस्तेमाल करें।',
       'अनुवाद और कॉपी इतिहास वैकल्पिक हैं; स्थानीय टेक्स्ट न रखना चाहें तो बंद करें।'])],
    'id': [('Hasil OCR terbaik',
      ['Pilih area teks saja, bukan seluruh jendela. Tangkapan kecil lebih cepat dan bersih.',
       "Gunakan <span class='item-title'>Bekukan layar saat OCR</span> saat sumber bergerak, memudar, "
       'atau menghilang.',
       'Jika Windows OCR tidak mengenali bahasa, coba Tesseract atau pasang paket bahasa Windows.']),
     ('Paket luring',
      ["<span class='item-title'>Tesseract</span> menambah OCR luring dan banyak bahasa pengenalan.",
       "<span class='item-title'>Argos</span> menyediakan terjemahan luring dengan paket bahasa kecil.",
       "<span class='item-title'>Hy-MT</span> adalah model lokal lebih besar; pasang jika memerlukan "
       'kualitas luring dan memiliki ruang disk.']),
     ('Pembaruan dan mode portabel',
      ['Saat mulai, aplikasi diam-diam memeriksa rilis terbaru di GitHub. Jika sudah terbaru, tidak '
       "ada pemberitahuan; jika belum, pilih <span class='item-title'>Perbarui sekarang</span>, <span "
       "class='item-title'>Lewati versi ini</span> atau <span class='item-title'>Nanti</span>. Versi "
       'yang dilewati tidak ditawarkan lagi.',
       'Tombol pembaruan mengunduh arsip rilis dan mengganti folder portabel secara otomatis.',
       'Simpan aplikasi di folder tetap sebelum mengaktifkan mulai otomatis agar Windows tidak memakai '
       'jalur lama.',
       'Konfigurasi, cache, riwayat, dan mesin lokal berada di folder data program agar aplikasi dapat '
       'dipindah sebagai satu paket.']),
     ('Privasi',
      ['Penyedia daring mengirim teks ke layanan mereka. Gunakan Argos, Hy-MT, dan Tesseract untuk '
       'pemrosesan lokal saja.',
       'Riwayat terjemahan dan salinan bersifat opsional; nonaktifkan jika tidak ingin teks tersimpan '
       'lokal.'])],
}

from settings_guide_content import update_help as _update_settings_help
_update_settings_help(HELP_CONTENT)

BUG_REPORT_HELP_CONTENT = {
    "en": [("Bug reports", [
        "Open <span class='item-title'>Help → Bug report</span> to create a diagnostic ZIP, then attach it to GitHub Issues or Telegram.",
        "The report contains version, OS, engine choices, file checks and updater logs. Clipboard, histories, document text and OCR logs are excluded.",
        "If the app cannot start, use <span class='item-title'>Create bug report</span> in the startup error window; it creates the same kind of safe startup report.",
    ])],
    "ru": [("Как сообщить об ошибке", [
        "Откройте <span class='item-title'>Справка → Отчёт об ошибке</span>: программа создаст диагностический ZIP, который можно прикрепить в GitHub Issues или Telegram.",
        "В отчёте есть версия, Windows, выбранные движки, проверка файлов и логи обновления. Буфер обмена, истории, документы и OCR-логи исключены.",
        "Если программа не запускается, нажмите <span class='item-title'>Создать отчёт</span> прямо в стартовом окне ошибки — оно создаст безопасный отчёт без запуска приложения.",
    ])],
    "es": [("Informar de un error", [
        "Abre <span class='item-title'>Ayuda → Informe de error</span> y adjunta el ZIP creado en GitHub o Telegram.",
        "El informe excluye el portapapeles, los historiales, los documentos y los registros OCR.",
        "Si la app no inicia, usa <span class='item-title'>Create bug report</span> en la ventana de error.",
    ])],
    "de": [("Fehler melden", [
        "Öffne <span class='item-title'>Hilfe → Fehlerbericht</span> und hänge die ZIP-Datei an GitHub oder Telegram an.",
        "Zwischenablage, Verläufe, Dokumente und OCR-Protokolle werden nicht aufgenommen.",
        "Wenn die App nicht startet, nutze <span class='item-title'>Create bug report</span> im Startfehlerfenster.",
    ])],
    "fr": [("Signaler une erreur", [
        "Ouvrez <span class='item-title'>Aide → Rapport d’erreur</span> puis joignez le ZIP sur GitHub ou Telegram.",
        "Le presse-papiers, les historiques, les documents et les journaux OCR sont exclus.",
        "Si l’app ne démarre pas, utilisez <span class='item-title'>Create bug report</span> dans la fenêtre d’erreur.",
    ])],
    "zh": [("报告错误", [
        "打开<span class='item-title'>帮助 → 错误报告</span>，然后将生成的 ZIP 附加到 GitHub 或 Telegram。",
        "报告不包含剪贴板、历史记录、文档文本或 OCR 日志。",
        "如果应用无法启动，请在启动错误窗口中选择 <span class='item-title'>Create bug report</span>。",
    ])],

    'pt': [('Relatórios de bugs',
      ["Abra Ajuda <span class='item-title'>Ajuda → Relatar problema</span> para criar um ZIP de "
       'diagnóstico e anexe-o a Problemas GitHub ou Telegram.',
       'O relatório contém versão, sistema operacional, opções de mecanismo, verificações de arquivos '
       'e logs do atualizador. Área de transferência, históricos, texto de documentos e registros de '
       'OCR são excluídos.',
       "Se o aplicativo não puder ser iniciado, use <span class='item-title'>Criar relatório de "
       'problema</span> na janela de erro de inicialização; ele cria o mesmo tipo de relatório de '
       'inicialização segura.'])],
    'it': [('Segnalazioni di bug',
      ["Apri Guida <span class='item-title'>Aiuto → Segnala un problema</span> per creare uno ZIP "
       'diagnostico, quindi allegalo a GitHub Issues o Telegram.',
       'Il rapporto contiene la versione, il sistema operativo, le scelte del motore, i controlli dei '
       'file e i registri degli aggiornamenti. Sono esclusi gli appunti, le cronologie, il testo dei '
       'documenti e i registri OCR.',
       "Se l'app non può essere avviata, utilizza <span class='item-title'>Crea rapporto "
       'diagnostico</span> nella finestra di errore di avvio; crea lo stesso tipo di rapporto di avvio '
       'sicuro.'])],

    'ar': [('تقارير المشكلات',
      ["افتح <span class='item-title'>المساعدة → تقرير مشكلة</span> لإنشاء ملف ZIP للتشخيص، ثم أرفقه "
       'بمشكلة على GitHub أو أرسله عبر Telegram.',
       'يتضمن التقرير الإصدار والنظام والمحركات المختارة وفحوص الملفات وسجلات التحديث. لا يتضمن '
       'الحافظة أو سجلات النصوص أو نصوص المستندات أو سجلات التعرف على النص.',
       "إذا تعذّر تشغيل التطبيق، فاستخدم <span class='item-title'>إنشاء تقرير مشكلة</span> من نافذة "
       'خطأ بدء التشغيل؛ فهو ينشئ تقرير بدء تشغيل آمنًا من النوع نفسه.'])],

    'tr': [('Hata raporları',
      ["Tanılama ZIP'i oluşturmak için <span class='item-title'>Yardım → Hata raporu</span> bölümünü "
       "açın, ardından GitHub Issues veya Telegram'a ekleyin.",
       'Rapor; sürüm, işletim sistemi, motor seçimi, dosya denetimleri ve güncelleme günlüklerini '
       'içerir. Pano, geçmiş, belge metni ve OCR günlükleri dahil edilmez.',
       "Uygulama açılmazsa başlangıç hata penceresindeki <span class='item-title'>Hata raporu "
       'oluştur</span> düğmesini kullanın; aynı türde güvenli rapor oluşturur.'])],
    'hi': [('बग रिपोर्ट',
      ["निदान ZIP बनाने के लिए <span class='item-title'>सहायता → बग रिपोर्ट</span> खोलें, फिर GitHub "
       'Issues या Telegram पर भेजें।',
       'रिपोर्ट में संस्करण, सिस्टम, इंजन चयन, फ़ाइल जाँच और अपडेट लॉग हैं। क्लिपबोर्ड, इतिहास, '
       'दस्तावेज़ टेक्स्ट और OCR लॉग शामिल नहीं हैं।',
       "ऐप न खुले तो स्टार्टअप त्रुटि विंडो में <span class='item-title'>बग रिपोर्ट बनाएँ</span> "
       'दबाएँ; वही सुरक्षित रिपोर्ट बनेगी।'])],
    'id': [('Laporan bug',
      ["Buka <span class='item-title'>Bantuan → Laporan bug</span> untuk membuat ZIP diagnostik, lalu "
       'lampirkan ke GitHub Issues atau Telegram.',
       'Laporan berisi versi, OS, pilihan mesin, pemeriksaan berkas, dan log pembaruan. Papan klip, '
       'riwayat, teks dokumen, dan log OCR dikecualikan.',
       "Jika aplikasi gagal dimulai, gunakan <span class='item-title'>Buat laporan bug</span> di "
       'jendela kesalahan awal untuk membuat laporan aman yang sama.'])],
}

LANGUAGE_PACKAGE_HELP_CONTENT = {
    "en": [
        ("Language packages", [
            f"Open <span class='item-title'>Settings → {engine_path('en')}</span> and install languages before OCR or offline translation. Recognition and translation never download them silently.",
            "Windows installs optional OCR components with administrator permission and shows real progress. Tesseract and EasyOCR use separate local language models.",
            "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["en"]["rapidocr"],
            "Argos packages are directional, such as RU→EN, and a non-English pair can require two directions through English.",
            "Language selectors show only packages that are installed and usable by the chosen engine.",
            "To remove a package, highlight its installed row and choose Remove highlighted. Shared EasyOCR models may serve several related languages.",
        ]),
    ],
    "ru": [
        ("Языковые пакеты", [
            f"Откройте <span class='item-title'>Настройки → {engine_path('ru')}</span> и заранее установите языки для OCR или офлайн-перевода. Во время распознавания и перевода скрытых загрузок нет.",
            "Windows ставит дополнительные OCR-компоненты с правами администратора и показывает реальный прогресс. Tesseract и EasyOCR используют отдельные локальные модели языков.",
            "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["ru"]["rapidocr"],
            "Пакеты Argos направленные, например RU→EN, а для пары без английского могут понадобиться два направления через английский.",
            "В списках выбора показываются только установленные и готовые для выбранного движка языки.",
            "Чтобы удалить пакет, выделите установленную строку и нажмите «Удалить выделенные». Одна общая модель EasyOCR может обслуживать несколько родственных языков.",
        ]),
    ],
    "es": [
        ("Paquetes de idioma", [
            f"Abre <span class='item-title'>Ajustes → {engine_path('es')}</span> e instala los idiomas antes del OCR o la traducción offline. No hay descargas ocultas durante el uso.",
            "Windows instala componentes OCR opcionales con permiso de administrador y muestra el progreso real. Tesseract y EasyOCR usan modelos locales separados.",
            "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["es"]["rapidocr"],
            "Los paquetes Argos tienen dirección; un par sin inglés puede necesitar dos direcciones a través del inglés.",
            "Los selectores muestran solo idiomas instalados y utilizables por el motor elegido.",
            "Para eliminar un paquete, resalta su fila instalada y pulsa Eliminar resaltados. Un modelo EasyOCR compartido puede servir a varios idiomas relacionados.",
        ]),
    ],
    "de": [
        ("Sprachpakete", [
            f"Unter <span class='item-title'>Einstellungen → {engine_path('de')}</span> Sprachen vor OCR oder Offline-Übersetzung installieren. Während der Nutzung gibt es keine versteckten Downloads.",
            "Windows installiert optionale OCR-Komponenten mit Administratorrechten und echtem Fortschritt. Tesseract und EasyOCR verwenden getrennte lokale Sprachmodelle.",
            "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["de"]["rapidocr"],
            "Argos-Pakete sind gerichtet; Paare ohne Englisch können zwei Richtungen über Englisch benötigen.",
            "Auswahllisten zeigen nur installierte und für die gewählte Engine nutzbare Sprachen.",
            "Zum Entfernen eines Pakets die installierte Zeile markieren und Markierte entfernen wählen. Ein gemeinsames EasyOCR-Modell kann mehrere verwandte Sprachen bedienen.",
        ]),
    ],
    "fr": [
        ("Modules de langue", [
            f"Ouvrez <span class='item-title'>Réglages → {engine_path('fr')}</span> et installez les langues avant l'OCR ou la traduction hors ligne. Aucun téléchargement caché pendant l'utilisation.",
            "Windows installe les composants OCR optionnels avec autorisation administrateur et affiche la progression réelle. Tesseract et EasyOCR utilisent des modèles locaux séparés.",
            "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["fr"]["rapidocr"],
            "Les modules Argos sont directionnels ; une paire sans anglais peut nécessiter deux directions via l'anglais.",
            "Les listes affichent uniquement les langues installées et utilisables par le moteur choisi.",
            "Pour supprimer un module, sélectionnez sa ligne installée puis Supprimer la sélection. Un modèle EasyOCR partagé peut servir plusieurs langues proches.",
        ]),
    ],
    "zh": [
        ("语言包", [
            f"请打开 <span class='item-title'>设置 → {engine_path('zh')}</span>，在 OCR 或离线翻译前安装所需语言。识别和翻译过程中不会静默下载。",
            "Windows 会在获得管理员权限后安装可选 OCR 组件，并显示真实进度。Tesseract 和 EasyOCR 使用各自的本地语言模型。",
            "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["zh"]["rapidocr"],
            "Argos 语言包有方向，例如 RU→EN；两个非英语语言之间可能需要经英语安装两个方向。",
            "下拉列表只显示已安装且可由当前引擎使用的语言。",
            "如需删除语言包，请高亮已安装的行并选择“删除高亮项”。一个共享的 EasyOCR 模型可能同时用于多种相关语言。",
        ]),
    ],

    'pt': [('Pacotes de idiomas',
      [f"Abra <span class='item-title'>Configurações → {engine_path('pt')}</span> e "
       'instale os idiomas antes do OCR ou da tradução offline. O reconhecimento e a tradução nunca os '
       'baixam silenciosamente.',
       'Windows instala componentes OCR opcionais com permissão de administrador e mostra progresso '
       'real. Tesseract e EasyOCR usam modelos de idioma local separados.',
       "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["pt"]["rapidocr"],
       'Os pacotes '
       'Argos são direcionais, como RU→EN, e um par que não seja em inglês pode exigir duas direções '
       'através do inglês.',
       'Os seletores de idioma mostram apenas os pacotes instalados e utilizáveis pelo mecanismo '
       'escolhido.',
       'Para remover um pacote, destaque sua linha instalada e escolha Remover destacado. Os modelos '
       'EasyOCR compartilhados podem atender vários idiomas relacionados.'])],
    'it': [('Pacchetti lingua',
      [f"Apri <span class='item-title'>Impostazioni → {engine_path('it')}</span> e installa le lingue "
       "prima dell'OCR o della traduzione offline. Il riconoscimento e la traduzione non li scaricano "
       'mai silenziosamente.',
       'Windows installa componenti OCR opzionali con autorizzazione di amministratore e mostra '
       'progressi reali. Tesseract e EasyOCR utilizzano modelli linguistici locali separati.',
       "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["it"]["rapidocr"],
       'I pacchetti Argos '
       'sono direzionali, come RU→EN, e una coppia non inglese può richiedere due direzioni tramite '
       "l'inglese.",
       'I selettori della lingua mostrano solo i pacchetti installati e utilizzabili dal motore '
       'scelto.',
       'Per rimuovere un pacchetto, evidenzia la riga installata e scegli Rimuovi evidenziato. I '
       'modelli EasyOCR condivisi possono supportare diverse lingue correlate.'])],

    'ar': [('حزم اللغات',
      [f"افتح <span class='item-title'>الإعدادات ← {engine_path('ar')}</span> وثبّت اللغات قبل التعرف على النص "
       'أو الترجمة دون اتصال. لا تُنزّل الحزم خفيةً أثناء التعرف أو الترجمة.',
       'يتطلب تثبيت مكونات التعرف الاختيارية في Windows صلاحية المسؤول ويعرض تقدمًا فعليًا. يستخدم '
       'Tesseract وEasyOCR نماذج لغات محلية منفصلة.',
       "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["ar"]["rapidocr"],
       'حزم Argos خاصة باتجاه محدد، '
       'مثل RU→EN، وقد تحتاج الترجمة بين لغتين غير الإنجليزية إلى اتجاهين عبر الإنجليزية.',
       'تعرض قوائم اللغات الحزم المثبتة والقابلة للاستخدام بالمحرك المختار فقط.',
       'لإزالة حزمة، حدد صفها المثبت واختر «إزالة المحدد». قد يخدم نموذج EasyOCR المشترك عدة لغات '
       'متقاربة.'])],

    'tr': [('Dil paketleri',
      [f"OCR veya çevrimdışı çeviriden önce <span class='item-title'>Ayarlar → {engine_path('tr')}</span> "
       'bölümünden dilleri kurun. Tanıma ve çeviri bunları sessizce indirmez.',
       'Windows, isteğe bağlı OCR bileşenlerini yönetici izniyle kurar ve gerçek ilerlemeyi gösterir. '
       'Tesseract ve EasyOCR ayrı yerel modeller kullanır.',
       "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["tr"]["rapidocr"],
       'Argos paketleri RU→EN '
       'gibi yönlüdür; İngilizce dışındaki çiftler İngilizce üzerinden iki yön gerektirebilir.',
       'Dil seçiciler yalnızca seçilen motorun kullanabildiği kurulu paketleri gösterir.',
       "Paketi kaldırmak için kurulu satırını vurgulayıp Vurgulananı kaldır'a basın. Ortak EasyOCR "
       'modelleri birden fazla yakın dili destekleyebilir.'])],
    'hi': [('भाषा पैकेज',
      [f"OCR या ऑफ़लाइन अनुवाद से पहले <span class='item-title'>सेटिंग्स → {engine_path('hi')}</span> से भाषाएँ "
       'इंस्टॉल करें। पहचान और अनुवाद इन्हें चुपचाप डाउनलोड नहीं करते।',
       'Windows वैकल्पिक OCR घटक व्यवस्थापक की अनुमति से इंस्टॉल करता है और वास्तविक प्रगति दिखाता है। '
       'Tesseract और EasyOCR अलग स्थानीय भाषा मॉडल इस्तेमाल करते हैं।',
       "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["hi"]["rapidocr"],
       'Argos पैकेज RU→EN जैसी दिशा '
       'में होते हैं; दूसरी भाषाओं के लिए अंग्रेज़ी के रास्ते दो दिशाएँ लग सकती हैं।',
       'भाषा सूचियों में सिर्फ़ चुने इंजन के इंस्टॉल और उपयोग योग्य पैकेज दिखते हैं।',
       'पैकेज हटाने के लिए उसकी इंस्टॉल पंक्ति चुनकर चुना हटाएँ दबाएँ। साझा EasyOCR मॉडल कई संबंधित '
       'भाषाओं के लिए हो सकते हैं।'])],
    'id': [('Paket bahasa',
      [f"Buka <span class='item-title'>Pengaturan → {engine_path('id')}</span> dan pasang bahasa sebelum OCR "
       'atau terjemahan luring. Pengenalan dan terjemahan tidak mengunduhnya diam-diam.',
       'Windows memasang komponen OCR opsional dengan izin administrator dan menampilkan kemajuan '
       'nyata. Tesseract dan EasyOCR memakai model bahasa lokal terpisah.',
       "<span class='item-title'>RapidOCR</span> — " + OCR_DETAIL_TEXT["id"]["rapidocr"],
       'Paket Argos '
       'berarah, seperti RU→EN; pasangan non-Inggris mungkin memerlukan dua arah melalui bahasa '
       'Inggris.',
       'Pemilih bahasa hanya menampilkan paket terpasang yang dapat digunakan mesin pilihan.',
       'Untuk menghapus paket, sorot baris yang terpasang dan pilih Hapus yang disorot. Model bersama '
       'EasyOCR dapat melayani beberapa bahasa terkait.'])],
}


DOCUMENT_HELP_CONTENT = {
    "en": [
        ("Document translation", [
            "Open the document icon in the title bar at any time. For text longer than two visual lines, the main input also shows an expand icon and transfers the text into the document workspace.",
            "Paste text there, drop or attach a .txt, .md, .docx, .pdf, .html or .rtf file, or press Ctrl+O from the main window.",
            "Choose the source language, target language and provider explicitly. Argos shows only directions whose packages are installed.",
            "Translate the whole document, or select a fragment in the left field and choose Translate selection.",
            "Long files are split into ordered chunks; failed chunks stay visible in the result.",
            "Translations can be saved locally as .txt, .md or a reopenable session in the program data folder.",
        ]),
    ],
    "ru": [
        ("Перевод документов", [
            "Значок документа в заголовке всегда открывает отдельный режим. Если текст в главном поле занял больше двух строк, там также появится значок разворота: он перенесёт текст в окно документов.",
            "Вставьте текст, перетащите или прикрепите .txt, .md, .docx, .pdf, .html или .rtf. Из главного окна файл также открывается по Ctrl+O.",
            "Явно выберите исходный и целевой языки и провайдера. Для Argos показываются только направления с установленными пакетами.",
            "Можно перевести весь документ либо выделить фрагмент в левом поле и нажать «Перевести выделение».",
            "Длинные файлы режутся на части по порядку; ошибки отдельных частей остаются видимыми в результате.",
            "Перевод можно сохранить локально как .txt, .md или сессию для повторного открытия.",
        ]),
    ],
    "es": [
        ("Traduccion de documentos", [
            "Abre el icono de documento de la barra superior. Si el texto principal supera dos líneas visuales, aparece también un icono para expandirlo y transferirlo al espacio de documentos.",
            "Pega texto, arrastra o adjunta .txt, .md, .docx, .pdf, .html o .rtf. Desde la ventana principal también puedes pulsar Ctrl+O.",
            "Elige explícitamente el idioma de origen, el de destino y el proveedor. Argos muestra solo las direcciones instaladas.",
            "Traduce todo el documento o selecciona un fragmento del campo izquierdo y pulsa Traducir selección.",
            "Los archivos largos se dividen en partes ordenadas; las partes fallidas quedan visibles.",
            "La traduccion se guarda localmente como .txt, .md o sesion reutilizable.",
        ]),
    ],
    "de": [
        ("Dokumentubersetzung", [
            "Das Dokumentsymbol in der Titelleiste öffnet den Arbeitsbereich jederzeit. Bei mehr als zwei sichtbaren Zeilen erscheint auch im Hauptfeld ein Erweitern-Symbol und überträgt den Text dorthin.",
            "Text einfügen, .txt, .md, .docx, .pdf, .html oder .rtf ablegen/anhängen oder im Hauptfenster Ctrl+O drücken.",
            "Quellsprache, Zielsprache und Anbieter ausdrücklich wählen. Argos zeigt nur Richtungen mit installierten Paketen.",
            "Das ganze Dokument übersetzen oder links einen Abschnitt markieren und Auswahl übersetzen wählen.",
            "Lange Dateien werden in geordnete Teile geteilt; fehlgeschlagene Teile bleiben sichtbar.",
            "Ubersetzungen werden lokal als .txt, .md oder wieder offnbare Sitzung gespeichert.",
        ]),
    ],
    "fr": [
        ("Traduction de documents", [
            "L’icône de document dans la barre de titre ouvre toujours cet espace. Au-delà de deux lignes visuelles, le champ principal affiche aussi une icône d’agrandissement qui y transfère le texte.",
            "Collez du texte, déposez ou joignez un .txt, .md, .docx, .pdf, .html ou .rtf, ou appuyez sur Ctrl+O dans la fenêtre principale.",
            "Choisissez explicitement la langue source, la cible et le fournisseur. Argos n’affiche que les directions dont les modules sont installés.",
            "Traduisez tout le document, ou sélectionnez un passage dans le champ gauche puis choisissez Traduire la sélection.",
            "Les longs fichiers sont decoupes en parties ordonnees; les erreurs restent visibles.",
            "La traduction se sauvegarde localement en .txt, .md ou session reutilisable.",
        ]),
    ],
    "zh": [
        ("文档翻译", [
            "标题栏的文档图标可随时打开文档工作区。主输入框超过两行时也会显示展开图标，并把文字带入文档窗口。",
            "可以粘贴文字、拖放或附加 .txt、.md、.docx、.pdf、.html 或 .rtf；也可在主窗口按 Ctrl+O。",
            "请明确选择源语言、目标语言和提供商。Argos 只显示已安装语言包的翻译方向。",
            "可以翻译整个文档，也可在左侧选中片段后点击“翻译选中内容”。",
            "长文件会按顺序分块翻译；失败的分块会保留在结果中。",
            "译文可本地保存为 .txt、.md 或可重新打开的会话。",
        ]),
    ],

    'pt': [('Tradução de documentos',
      ['Abra o ícone do documento na barra de título a qualquer momento. Para texto com mais de duas '
       'linhas visuais, a entrada principal também mostra um ícone de expansão e transfere o texto '
       'para a área de trabalho do documento.',
       'Cole o texto lá, solte ou anexe um arquivo.txt,.md,.docx,.pdf,.html ou.rtf ou pressione Ctrl+O '
       'na janela principal.',
       'Escolha explicitamente o idioma de origem, o idioma de destino e o provedor. Argos mostra '
       'apenas as direções cujos pacotes estão instalados.',
       'Traduza o documento inteiro ou selecione um fragmento no campo esquerdo e escolha Traduzir '
       'seleção.',
       'Arquivos longos são divididos em partes ordenadas; pedaços com falha permanecem visíveis no '
       'resultado.',
       'As traduções podem ser salvas localmente como.txt,.md ou uma sessão reaberta na pasta de dados '
       'do programa.'])],
    'it': [('Traduzione di documenti',
      ["Apri l'icona del documento nella barra del titolo in qualsiasi momento. Per il testo più lungo "
       "di due righe visive, l'input principale mostra anche un'icona di espansione e trasferisce il "
       "testo nell'area di lavoro del documento.",
       'Incolla il testo lì, rilascia o allega un file.txt,.md,.docx,.pdf,.html o.rtf oppure premi '
       'Ctrl+O dalla finestra principale.',
       'Scegli esplicitamente la lingua di origine, la lingua di destinazione e il fornitore. Argos '
       'mostra solo le direzioni i cui pacchetti sono installati.',
       "Traduci l'intero documento oppure seleziona un frammento nel campo a sinistra e scegli Traduci "
       'selezione.',
       'I file lunghi vengono suddivisi in blocchi ordinati; i pezzi non riusciti rimangono visibili '
       'nel risultato.',
       'Le traduzioni possono essere salvate localmente come.txt,.md o come sessione riapribile nella '
       'cartella dei dati del programma.'])],

    'ar': [('ترجمة المستندات',
      ['يمكنك فتح أيقونة المستند في شريط العنوان في أي وقت. عند تجاوز النص سطرين ظاهرين، يُظهر حقل '
       'الإدخال الرئيسي أيضًا أيقونة توسيع تنقل النص إلى مساحة المستندات.',
       'الصق النص هناك، أو أسقط ملف .txt أو .md أو .docx أو .pdf أو .html أو .rtf أو أرفقه، أو اضغط '
       'Ctrl+O من النافذة الرئيسية.',
       'اختر لغة المصدر ولغة الهدف وخدمة الترجمة بوضوح. لا يعرض Argos إلا الاتجاهات ذات الحزم المثبتة.',
       'ترجم المستند كله، أو حدد جزءًا من حقل الأصل واختر «ترجمة المحدد».',
       'تُقسم الملفات الطويلة إلى مقاطع مرتبة، وتظل المقاطع التي تعذّرت ترجمتها ظاهرة في النتيجة.',
       'يمكن حفظ الترجمات محليًا بصيغة .txt أو .md أو كجلسة يمكن فتحها مجددًا في مجلد بيانات '
       'البرنامج.'])],

    'tr': [('Belge çevirisi',
      ['Başlık çubuğundaki belge simgesini istediğiniz zaman açın. Ana girişte metin iki görsel satırı '
       'aşınca genişletme simgesi belirir ve metni belge alanına aktarır.',
       'Metin yapıştırın; .txt, .md, .docx, .pdf, .html veya .rtf dosyası bırakın ya da ekleyin; ana '
       "pencereden Ctrl+O'ya da basabilirsiniz.",
       'Kaynak dil, hedef dil ve sağlayıcıyı açıkça seçin. Argos yalnızca paketleri kurulu yönleri '
       'gösterir.',
       "Belgenin tümünü çevirin veya soldaki alanda metin seçip Seçimi çevir'i kullanın.",
       'Uzun dosyalar sıralı parçalara bölünür; başarısız parçalar sonuçta görünür kalır.',
       'Çeviriler veri klasöründe .txt, .md veya yeniden açılabilen oturum olarak kaydedilebilir.'])],
    'hi': [('दस्तावेज़ अनुवाद',
      ['शीर्षक पट्टी का दस्तावेज़ आइकन कभी भी खोलें। मुख्य बॉक्स में दो दृश्य पंक्तियों से लंबा '
       'टेक्स्ट होने पर विस्तार आइकन दिखेगा और टेक्स्ट दस्तावेज़ कार्यक्षेत्र में जाएगा।',
       'टेक्स्ट चिपकाएँ, .txt, .md, .docx, .pdf, .html या .rtf फ़ाइल छोड़ें या जोड़ें; मुख्य विंडो से '
       'Ctrl+O भी दबा सकते हैं।',
       'स्रोत भाषा, लक्ष्य भाषा और प्रदाता चुनें। Argos में सिर्फ़ इंस्टॉल पैकेज वाली दिशाएँ दिखती '
       'हैं।',
       'पूरा दस्तावेज़ अनुवाद करें या बाएँ बॉक्स में भाग चुनकर चयन का अनुवाद करें दबाएँ।',
       'लंबी फ़ाइलें क्रमबद्ध खंडों में बँटती हैं; विफल खंड परिणाम में दिखाई देते रहते हैं।',
       'अनुवाद डेटा फ़ोल्डर में .txt, .md या फिर खोलने योग्य सत्र में सहेज सकते हैं।'])],
    'id': [('Terjemahan dokumen',
      ['Buka ikon dokumen di bilah judul kapan saja. Teks utama lebih dari dua baris visual '
       'menampilkan ikon perluas yang memindahkannya ke ruang dokumen.',
       'Tempel teks, letakkan atau lampirkan berkas .txt, .md, .docx, .pdf, .html atau .rtf, atau '
       'tekan Ctrl+O dari jendela utama.',
       'Pilih bahasa sumber, tujuan, dan penyedia secara eksplisit. Argos hanya menampilkan arah '
       'dengan paket terpasang.',
       'Terjemahkan seluruh dokumen, atau pilih bagian di kolom kiri lalu pilih Terjemahkan pilihan.',
       'Berkas panjang dibagi menjadi bagian berurutan; bagian gagal tetap terlihat dalam hasil.',
       'Terjemahan dapat disimpan lokal sebagai .txt, .md, atau sesi yang dapat dibuka kembali di '
       'folder data program.'])],
}


HELP_ACTION_TEXT = {
    "en": {"title": "FAQ", "guide": "Start interactive guide", "github": "GitHub project", "telegram": "Telegram", "report": "Bug report", "report_ready": "The report folder is ready. Send the ZIP to GitHub or Telegram and describe what you did, what you expected, and what happened.\n\nFolder:\n{directory}\n\nFile to send:\n{file}", "report_failed": "The diagnostic report could not be created.\n\n{error}", "close": "Got it"},
    "ru": {"title": "Справка", "guide": "Пройти обучение", "github": "Проект на GitHub", "telegram": "Telegram", "report": "Отчёт об ошибке", "report_ready": "Папка баг-репорта готова. Передайте ZIP разработчику в Telegram или GitHub и опишите: что делали, что ожидали и что произошло.\n\nПапка:\n{directory}\n\nФайл для отправки:\n{file}", "report_failed": "Не удалось создать диагностический отчёт.\n\n{error}", "close": "Понятно"},
    "es": {"title": "Ayuda", "guide": "Iniciar guía", "github": "Proyecto en GitHub", "telegram": "Telegram", "report": "Informe de error", "report_ready": "La carpeta del informe está lista. Describe qué hiciste, qué esperabas y qué ocurrió; envía el ZIP por GitHub o Telegram.\n\nCarpeta:\n{directory}\n\nArchivo:\n{file}", "report_failed": "No se pudo crear el informe de diagnóstico.\n\n{error}", "close": "Entendido"},
    "de": {"title": "Hilfe", "guide": "Tour starten", "github": "Projekt auf GitHub", "telegram": "Telegram", "report": "Fehlerbericht", "report_ready": "Der Berichtsordner ist fertig. Beschreiben Sie Schritte, Erwartung und Ergebnis und senden Sie die ZIP über GitHub oder Telegram.\n\nOrdner:\n{directory}\n\nDatei:\n{file}", "report_failed": "Der Diagnosebericht konnte nicht erstellt werden.\n\n{error}", "close": "Verstanden"},
    "fr": {"title": "Aide", "guide": "Lancer le guide", "github": "Projet sur GitHub", "telegram": "Telegram", "report": "Rapport d’erreur", "report_ready": "Le dossier du rapport est prêt. Décrivez les étapes, le résultat attendu et le résultat obtenu, puis envoyez le ZIP via GitHub ou Telegram.\n\nDossier :\n{directory}\n\nFichier :\n{file}", "report_failed": "Impossible de créer le rapport de diagnostic.\n\n{error}", "close": "Compris"},
    "zh": {"title": "帮助", "guide": "开始引导", "github": "GitHub 项目", "telegram": "Telegram", "report": "错误报告", "report_ready": "错误报告文件夹已创建。请说明操作步骤、预期结果和实际结果，并通过 GitHub 或 Telegram 发送 ZIP。\n\n文件夹：\n{directory}\n\n文件：\n{file}", "report_failed": "无法创建诊断报告。\n\n{error}", "close": "知道了"},

    'pt': {'title': 'FAQ',
     'guide': 'Iniciar guia interativo',
     'github': 'ProjetoGitHub',
     'telegram': 'Telegram',
     'report': 'Relatar problema',
     'report_ready': 'A pasta do relatório está pronta. Envie o arquivo ZIP pelo GitHub ou Telegram e '
                     'descreva o que fez, o que esperava e o que aconteceu.\n'
                     '\n'
                     'Pasta:\n'
                     '{directory}\n'
                     '\n'
                     'Arquivo para enviar:\n'
                     '{file}',
     'report_failed': 'Não foi possível criar o relatório de diagnóstico.\n\n{error}',
     'close': 'Entendi'},
    'it': {'title': 'FAQ',
     'guide': 'Avvia la guida interattiva',
     'github': 'ProgettoGitHub',
     'telegram': 'Telegram',
     'report': 'Segnala un problema',
     'report_ready': 'La cartella del rapporto è pronta. Invia il file ZIP tramite GitHub o Telegram e '
                     'descrivi cosa hai fatto, cosa ti aspettavi e cosa è successo.\n'
                     '\n'
                     'Cartella:\n'
                     '{directory}\n'
                     '\n'
                     'File da inviare:\n'
                     '{file}',
     'report_failed': 'Impossibile creare il report diagnostico.\n\n{error}',
     'close': 'Capito'},

    'ar': {'title': 'الأسئلة الشائعة',
     'guide': 'بدء الجولة التفاعلية',
     'github': 'المشروع على GitHub',
     'telegram': 'Telegram',
     'report': 'تقرير مشكلة',
     'report_ready': 'مجلد التقرير جاهز. أرسل ملف ZIP إلى GitHub أو Telegram، وصف ما فعلته وما توقعته '
                     'وما حدث بالفعل.\n'
                     '\n'
                     'المجلد:\n'
                     '{directory}\n'
                     '\n'
                     'الملف المطلوب إرساله:\n'
                     '{file}',
     'report_failed': 'تعذّر إنشاء تقرير التشخيص.\n\n{error}',
     'close': 'فهمت'},

    'tr': {'title': 'FAQ',
     'guide': 'Etkileşimli rehberi başlat',
     'github': 'GitHub projesi',
     'telegram': 'Telegram',
     'report': 'Hata raporu',
     'report_ready': "Rapor klasörü hazır. ZIP'i GitHub veya Telegram'a gönderin; ne yaptığınızı, ne "
                     'beklediğinizi ve ne olduğunu açıklayın.\n'
                     '\n'
                     'Klasör:\n'
                     '{directory}\n'
                     '\n'
                     'Gönderilecek dosya:\n'
                     '{file}',
     'report_failed': 'Tanılama raporu oluşturulamadı.\n\n{error}',
     'close': 'Anladım'},
    'hi': {'title': 'FAQ',
     'guide': 'इंटरैक्टिव गाइड शुरू करें',
     'github': 'GitHub प्रोजेक्ट',
     'telegram': 'Telegram',
     'report': 'बग रिपोर्ट',
     'report_ready': 'रिपोर्ट फ़ोल्डर तैयार है। ZIP GitHub या Telegram पर भेजें और बताएँ आपने क्या '
                     'किया, क्या अपेक्षा थी और क्या हुआ।\n'
                     '\n'
                     'फ़ोल्डर:\n'
                     '{directory}\n'
                     '\n'
                     'भेजने की फ़ाइल:\n'
                     '{file}',
     'report_failed': 'निदान रिपोर्ट नहीं बन सकी।\n\n{error}',
     'close': 'समझ गया'},
    'id': {'title': 'FAQ',
     'guide': 'Mulai panduan interaktif',
     'github': 'Proyek GitHub',
     'telegram': 'Telegram',
     'report': 'Laporan bug',
     'report_ready': 'Folder laporan siap. Kirim ZIP ke GitHub atau Telegram dan jelaskan tindakan, '
                     'hasil yang diharapkan, dan yang terjadi.\n'
                     '\n'
                     'Folder:\n'
                     '{directory}\n'
                     '\n'
                     'Berkas untuk dikirim:\n'
                     '{file}',
     'report_failed': 'Laporan diagnostik tidak dapat dibuat.\n\n{error}',
     'close': 'Mengerti'},
}


def help_action_text(lang, key):
    text = HELP_ACTION_TEXT.get(lang, HELP_ACTION_TEXT["en"])
    return text.get(key, HELP_ACTION_TEXT["en"].get(key, key))


def help_text(lang, theme="Темная"):
    sections = (
        HELP_CONTENT.get(lang, HELP_CONTENT["en"])
        + LANGUAGE_PACKAGE_HELP_CONTENT.get(lang, LANGUAGE_PACKAGE_HELP_CONTENT["en"])
        + DOCUMENT_HELP_CONTENT.get(lang, DOCUMENT_HELP_CONTENT["en"])
        + HELP_EXTRA_CONTENT.get(lang, HELP_EXTRA_CONTENT["en"])
        + BUG_REPORT_HELP_CONTENT.get(lang, BUG_REPORT_HELP_CONTENT["en"])
    )
    intro = HELP_INTRO.get(lang, HELP_INTRO["en"])
    dark = is_dark_theme(theme)
    from theme_presets import custom_classic_palette
    custom = custom_classic_palette(dark, theme)
    ink = custom['text'] if custom is not None else ('#eee7f5' if dark else '#302639')
    accent = custom['accent_text'] if custom is not None else ('#b9a1d5' if dark else '#755397')
    style = f"""<style>
        body {{ color:{ink}; font-family:'Segoe UI'; font-size:13px; }}
        h3 {{ color:{accent}; font-size:14px; font-weight:600; margin:16px 0 6px; }}
        p {{ margin:6px 0; line-height:1.35; }}
        a {{ color:{accent}; }}
        .item-title, .kbd {{ font-weight:600; }}
    </style>"""
    rtl = QtCore.QLocale(lang).textDirection() == Qt.RightToLeft
    direction, alignment = ('rtl', 'right') if rtl else ('ltr', 'left')
    blocks = [f'<html><head>{style}</head><body dir="{direction}" align="{alignment}">', f'<p>{intro}</p>']
    for title, items in sections:
        blocks.append(f'<h3>{title}</h3>')
        blocks.extend(f'<p>{item}</p>' for item in items)
    blocks.append('</body></html>')
    return _current_settings_captions(lang, "\n".join(blocks))

from theme_presets import all_main_themes
THEMES = all_main_themes()

def resource_path(relative_path):
    """ Получить абсолютный путь к ресурсу, работает для dev и для PyInstaller """
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(resource_root(), relative_path)


ARGOS_PACKAGE_DIALOG_TEXT = {
    "en": {
        "title": "Download Argos language package?",
        "eyebrow": "ARGOS · OFFLINE TRANSLATION",
        "direction": "TRANSLATION DIRECTION",
        "body": "This direction is not installed yet. After a one-time download, translation works entirely offline.",
        "detail": "Argos automatically chooses a direct package or a route through English. The download can be several hundred megabytes.",
        "install": "Download and install",
        "cancel": "Not now",
    },
    "ru": {
        "title": "Скачать пакет Argos?",
        "eyebrow": "ARGOS · ОФЛАЙН-ПЕРЕВОД",
        "direction": "НАПРАВЛЕНИЕ ПЕРЕВОДА",
        "body": "Это направление ещё не установлено. После однократной загрузки перевод будет полностью работать офлайн.",
        "detail": "Argos сам выберет прямой пакет или маршрут через английский. Размер загрузки может составлять несколько сотен мегабайт.",
        "install": "Скачать и установить",
        "cancel": "Не сейчас",
    },
    "es": {
        "title": "¿Descargar el paquete de Argos?",
        "eyebrow": "ARGOS · TRADUCCIÓN OFFLINE",
        "direction": "DIRECCIÓN DE TRADUCCIÓN",
        "body": "Esta dirección aún no está instalada. Después de una sola descarga, la traducción funcionará completamente offline.",
        "detail": "Argos elige automáticamente un paquete directo o una ruta por inglés. La descarga puede ocupar varios cientos de megabytes.",
        "install": "Descargar e instalar",
        "cancel": "Ahora no",
    },
    "de": {
        "title": "Argos-Sprachpaket herunterladen?",
        "eyebrow": "ARGOS · OFFLINE-ÜBERSETZUNG",
        "direction": "ÜBERSETZUNGSRICHTUNG",
        "body": "Diese Richtung ist noch nicht installiert. Nach einem einmaligen Download funktioniert die Übersetzung vollständig offline.",
        "detail": "Argos wählt automatisch ein Direktpaket oder eine Route über Englisch. Der Download kann mehrere hundert Megabyte groß sein.",
        "install": "Herunterladen",
        "cancel": "Nicht jetzt",
    },
    "fr": {
        "title": "Télécharger le paquet Argos ?",
        "eyebrow": "ARGOS · TRADUCTION HORS LIGNE",
        "direction": "DIRECTION DE TRADUCTION",
        "body": "Cette direction n’est pas encore installée. Après un téléchargement unique, la traduction fonctionnera entièrement hors ligne.",
        "detail": "Argos choisit automatiquement un paquet direct ou un itinéraire via l’anglais. Le téléchargement peut atteindre plusieurs centaines de mégaoctets.",
        "install": "Télécharger",
        "cancel": "Plus tard",
    },
    "zh": {
        "title": "下载 Argos 语言包？",
        "eyebrow": "ARGOS · 离线翻译",
        "direction": "翻译方向",
        "body": "尚未安装此翻译方向。一次下载后，即可完全离线翻译。",
        "detail": "Argos 会自动选择直连语言包或经英语中转。下载大小可能达到数百 MB。",
        "install": "下载并安装",
        "cancel": "暂不",
    },

    'pt': {'title': 'Baixar o pacote de idiomas Argos?',
     'eyebrow': 'ARGOS · TRADUÇÃO OFFLINE',
     'direction': 'DIREÇÃO DE TRADUÇÃO',
     'body': 'Esta direção ainda não está instalada. Após um download único, a tradução funciona '
             'totalmente offline.',
     'detail': 'Argos escolhe automaticamente um pacote direto ou uma rota em inglês. O download pode '
               'ter várias centenas de megabytes.',
     'install': 'Baixe e instale',
     'cancel': 'Agora não'},
    'it': {'title': 'Scaricare il pacchetto linguistico Argos?',
     'eyebrow': 'ARGOS · TRADUZIONE OFFLINE',
     'direction': 'DIREZIONE DELLA TRADUZIONE',
     'body': 'Questa direzione non è ancora installata. Dopo un download una tantum, la traduzione '
             'funziona completamente offline.',
     'detail': "Argos sceglie automaticamente un pacchetto diretto o un percorso attraverso l'inglese. "
               'Il download può essere di diverse centinaia di megabyte.',
     'install': 'Scarica e installa',
     'cancel': 'Non ora'},

    'ar': {'title': 'هل تريد تنزيل حزمة لغة Argos؟',
     'eyebrow': 'Argos · ترجمة دون اتصال',
     'direction': 'اتجاه الترجمة',
     'body': 'هذا الاتجاه غير مثبت بعد. بعد تنزيل الحزمة مرة واحدة، تعمل الترجمة بالكامل دون اتصال.',
     'detail': 'يختار Argos تلقائيًا حزمة مباشرة أو مسارًا عبر الإنجليزية. قد يبلغ التنزيل عدة مئات من '
               'الميغابايت.',
     'install': 'تنزيل وتثبيت',
     'cancel': 'ليس الآن'},

    'tr': {'title': 'Argos dil paketi indirilsin mi?',
     'eyebrow': 'ARGOS · ÇEVRİMDIŞI ÇEVİRİ',
     'direction': 'ÇEVİRİ YÖNÜ',
     'body': 'Bu yön henüz kurulu değil. Bir kez indirildikten sonra çeviri tamamen çevrimdışı '
             'çalışır.',
     'detail': 'Argos doğrudan paketi veya İngilizce üzerinden yolu otomatik seçer. İndirme birkaç yüz '
               'megabayt olabilir.',
     'install': 'İndir ve kur',
     'cancel': 'Şimdi değil'},
    'hi': {'title': 'Argos भाषा पैकेज डाउनलोड करें?',
     'eyebrow': 'ARGOS · ऑफ़लाइन अनुवाद',
     'direction': 'अनुवाद की दिशा',
     'body': 'यह दिशा अभी इंस्टॉल नहीं है। एक बार डाउनलोड करने पर अनुवाद पूरी तरह ऑफ़लाइन चलेगा।',
     'detail': 'Argos सीधा पैकेज या अंग्रेज़ी के रास्ते का चयन अपने आप करता है। डाउनलोड कई सौ मेगाबाइट '
               'हो सकता है।',
     'install': 'डाउनलोड और इंस्टॉल करें',
     'cancel': 'अभी नहीं'},
    'id': {'title': 'Unduh paket bahasa Argos?',
     'eyebrow': 'ARGOS · TERJEMAHAN LURING',
     'direction': 'ARAH TERJEMAHAN',
     'body': 'Arah ini belum terpasang. Setelah sekali diunduh, terjemahan bekerja sepenuhnya luring.',
     'detail': 'Argos otomatis memilih paket langsung atau jalur melalui Inggris. Unduhan dapat '
               'mencapai beberapa ratus megabita.',
     'install': 'Unduh dan pasang',
     'cancel': 'Tidak sekarang'},
}


class ArgosPackageInstallDialog(QDialog):
    """Theme-aware confirmation shown before an Argos package download."""

    def __init__(self, parent, pair_label, lang="en", theme="Темная"):
        super().__init__(parent)
        text = ARGOS_PACKAGE_DIALOG_TEXT.get(lang, ARGOS_PACKAGE_DIALOG_TEXT["en"])
        self.setWindowTitle(text["title"])
        self.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setFixedSize(510, 310)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(12)
        icon = QLabel("A")
        icon.setObjectName("argosDialogIcon")
        icon.setAlignment(Qt.AlignCenter)
        icon.setFixedSize(42, 42)
        header.addWidget(icon)

        heading = QVBoxLayout()
        heading.setSpacing(1)
        eyebrow = QLabel(text["eyebrow"])
        eyebrow.setObjectName("argosDialogEyebrow")
        self.title_label = QLabel(text["title"])
        self.title_label.setObjectName("argosDialogTitle")
        heading.addWidget(eyebrow)
        heading.addWidget(self.title_label)
        header.addLayout(heading)
        header.addStretch()
        layout.addLayout(header)

        route_card = QFrame(self)
        route_card.setObjectName("argosRouteCard")
        route_layout = QVBoxLayout(route_card)
        route_layout.setContentsMargins(16, 11, 16, 12)
        route_layout.setSpacing(2)
        route_caption = QLabel(text["direction"])
        route_caption.setObjectName("argosRouteCaption")
        normalized_pair = " → ".join(part.strip() for part in str(pair_label).split("→"))
        self.route_label = QLabel(normalized_pair)
        self.route_label.setObjectName("argosRouteLabel")
        route_layout.addWidget(route_caption)
        route_layout.addWidget(self.route_label)
        layout.addWidget(route_card)

        self.body_label = QLabel(text["body"])
        self.body_label.setObjectName("argosDialogBody")
        self.body_label.setWordWrap(True)
        layout.addWidget(self.body_label)

        detail_label = QLabel(text["detail"])
        detail_label.setObjectName("argosDialogDetail")
        detail_label.setWordWrap(True)
        layout.addWidget(detail_label)
        layout.addStretch()

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch()
        self.cancel_button = QPushButton(text["cancel"])
        self.cancel_button.setObjectName("argosCancelButton")
        self.cancel_button.setMinimumSize(112, 38)
        self.cancel_button.setAutoDefault(False)
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        self.install_button = QPushButton(text["install"])
        self.install_button.setObjectName("argosInstallButton")
        self.install_button.setMinimumSize(168, 38)
        self.install_button.setAutoDefault(False)
        self.install_button.clicked.connect(self.accept)
        buttons.addWidget(self.install_button)
        layout.addLayout(buttons)

        from classic_style import classic_feedback_style
        self.setStyleSheet(classic_feedback_style(is_dark_theme(theme))
                          + standard_buttons(is_dark_theme(theme), compact=True))


ARGOS_ERROR_DIALOG_TEXT = {
    "en": {
        "title": "Translation failed",
        "eyebrow": "ARGOS · OFFLINE TRANSLATION",
        "body": "Argos could not complete this translation. Try once more. If the error repeats, reinstall the packages for this direction.",
        "details": "TECHNICAL DETAILS",
        "fallback": "Argos did not return an error description.",
        "close": "Close",
        "cancel": "Cancel",
    },
    "ru": {
        "title": "Не удалось перевести",
        "eyebrow": "ARGOS · ОФЛАЙН-ПЕРЕВОД",
        "body": "Argos не смог завершить перевод. Попробуйте ещё раз. Если ошибка повторится, переустановите пакеты для этого направления.",
        "details": "ТЕХНИЧЕСКИЕ ПОДРОБНОСТИ",
        "fallback": "Argos не вернул описание ошибки.",
        "close": "Закрыть",
        "cancel": "Отмена",
    },
    "es": {
        "title": "No se pudo traducir",
        "eyebrow": "ARGOS · TRADUCCIÓN OFFLINE",
        "body": "Argos no pudo completar la traducción. Inténtalo de nuevo. Si el error se repite, reinstala los paquetes de esta dirección.",
        "details": "DETALLES TÉCNICOS",
        "fallback": "Argos no proporcionó una descripción del error.",
        "close": "Cerrar",
        "cancel": "Cancelar",
    },
    "de": {
        "title": "Übersetzung fehlgeschlagen",
        "eyebrow": "ARGOS · OFFLINE-ÜBERSETZUNG",
        "body": "Argos konnte die Übersetzung nicht abschließen. Versuche es erneut. Falls der Fehler wiederkehrt, installiere die Pakete für diese Richtung neu.",
        "details": "TECHNISCHE DETAILS",
        "fallback": "Argos hat keine Fehlerbeschreibung zurückgegeben.",
        "close": "Schließen",
        "cancel": "Abbrechen",
    },
    "fr": {
        "title": "Échec de la traduction",
        "eyebrow": "ARGOS · TRADUCTION HORS LIGNE",
        "body": "Argos n’a pas pu terminer la traduction. Réessayez. Si l’erreur persiste, réinstallez les paquets pour cette direction.",
        "details": "DÉTAILS TECHNIQUES",
        "fallback": "Argos n’a fourni aucune description de l’erreur.",
        "close": "Fermer",
        "cancel": "Annuler",
    },
    "zh": {
        "title": "翻译失败",
        "eyebrow": "ARGOS · 离线翻译",
        "body": "Argos 无法完成此次翻译。请重试；如果错误再次出现，请重新安装此方向的语言包。",
        "details": "技术详情",
        "fallback": "Argos 未返回错误说明。",
        "close": "关闭",
        "cancel": "取消",
    },

    'pt': {'title': 'Falha na tradução',
     'eyebrow': 'ARGOS · TRADUÇÃO OFFLINE',
     'body': 'Argos não pôde concluir esta tradução. Tente mais uma vez. Se o erro persistir, '
             'reinstale os pacotes para esta direção.',
     'details': 'DETALHES TÉCNICOS',
     'fallback': 'Argos não retornou uma descrição de erro.',
     'close': 'Fechar',
     'cancel': 'Cancelar'},
    'it': {'title': 'Traduzione fallita',
     'eyebrow': 'ARGOS · TRADUZIONE OFFLINE',
     'body': "Argos non ha potuto completare questa traduzione. Prova ancora una volta. Se l'errore si "
             'ripete, reinstallare i pacchetti per questa direzione.',
     'details': 'DETTAGLI TECNICI',
     'fallback': "Argos non ha restituito una descrizione dell'errore.",
     'close': 'Chiudi',
     'cancel': 'Annulla'},

    'ar': {'title': 'تعذّرت الترجمة',
     'eyebrow': 'Argos · ترجمة دون اتصال',
     'body': 'تعذّر على Argos إكمال هذه الترجمة. حاول مجددًا، وإذا تكرر الخطأ فأعد تثبيت حزم هذا '
             'الاتجاه.',
     'details': 'التفاصيل التقنية',
     'fallback': 'لم يُرجع Argos وصفًا للخطأ.',
     'close': 'إغلاق',
     'cancel': 'إلغاء'},

    'tr': {'title': 'Çeviri başarısız',
     'eyebrow': 'ARGOS · ÇEVRİMDIŞI ÇEVİRİ',
     'body': 'Argos bu çeviriyi tamamlayamadı. Tekrar deneyin. Hata yinelenirse bu yönün paketlerini '
             'yeniden kurun.',
     'details': 'TEKNİK AYRINTILAR',
     'fallback': 'Argos hata açıklaması döndürmedi.',
     'close': 'Kapat',
     'cancel': 'İptal'},
    'hi': {'title': 'अनुवाद विफल',
     'eyebrow': 'ARGOS · ऑफ़लाइन अनुवाद',
     'body': 'Argos अनुवाद पूरा नहीं कर सका। फिर कोशिश करें। त्रुटि दोहराए तो इस दिशा के पैकेज फिर '
             'इंस्टॉल करें।',
     'details': 'तकनीकी विवरण',
     'fallback': 'Argos ने त्रुटि विवरण नहीं दिया।',
     'close': 'बंद करें',
     'cancel': 'रद्द करें'},
    'id': {'title': 'Terjemahan gagal',
     'eyebrow': 'ARGOS · TERJEMAHAN LURING',
     'body': 'Argos tidak dapat menyelesaikan terjemahan ini. Coba lagi. Jika berulang, pasang ulang '
             'paket untuk arah ini.',
     'details': 'DETAIL TEKNIS',
     'fallback': 'Argos tidak mengembalikan deskripsi kesalahan.',
     'close': 'Tutup',
     'cancel': 'Batal'},
}


class ArgosTranslationErrorDialog(QDialog):
    """Compact themed error dialog that keeps the actual Argos error visible."""

    def __init__(self, parent, pair_label, error_text, lang="en", theme="Темная"):
        super().__init__(parent)
        text = ARGOS_ERROR_DIALOG_TEXT.get(lang, ARGOS_ERROR_DIALOG_TEXT["en"])
        self.setWindowTitle(text["title"])
        self.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setFixedSize(520, 320)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(13)

        header = QHBoxLayout()
        header.setSpacing(12)
        icon = QLabel("!")
        icon.setObjectName("argosErrorIcon")
        icon.setAlignment(Qt.AlignCenter)
        icon.setFixedSize(42, 42)
        header.addWidget(icon)

        heading = QVBoxLayout()
        heading.setSpacing(1)
        eyebrow = QLabel(text["eyebrow"])
        eyebrow.setObjectName("argosErrorEyebrow")
        self.title_label = QLabel(text["title"])
        self.title_label.setObjectName("argosErrorTitle")
        heading.addWidget(eyebrow)
        heading.addWidget(self.title_label)
        header.addLayout(heading)
        header.addStretch()
        layout.addLayout(header)

        normalized_pair = " → ".join(part.strip() for part in str(pair_label).split("→"))
        self.route_label = QLabel(normalized_pair or "ARGOS")
        self.route_label.setObjectName("argosErrorRoute")
        layout.addWidget(self.route_label)

        self.body_label = QLabel(text["body"])
        self.body_label.setObjectName("argosErrorBody")
        self.body_label.setWordWrap(True)
        layout.addWidget(self.body_label)

        details_caption = QLabel(text["details"])
        details_caption.setObjectName("argosErrorDetailsCaption")
        layout.addWidget(details_caption)
        self.details_box = QTextEdit(self)
        self.details_box.setObjectName("argosErrorDetails")
        self.details_box.setReadOnly(True)
        self.details_box.setPlainText(str(error_text or "").strip() or text["fallback"])
        self.details_box.setFixedHeight(58)
        self.details_box.setTabChangesFocus(True)
        layout.addWidget(self.details_box)
        layout.addStretch()

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.close_button = QPushButton(text["close"])
        self.close_button.setObjectName("argosErrorCloseButton")
        self.close_button.setMinimumSize(112, 38)
        self.close_button.setAutoDefault(False)
        self.close_button.clicked.connect(self.accept)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

        from classic_style import classic_feedback_style
        self.setStyleSheet(classic_feedback_style(is_dark_theme(theme))
                          + standard_buttons(is_dark_theme(theme), compact=True))

TRANSLATION_RESULT_DIALOG_TEXT = {
    "en": {
        "eyebrow": "TRANSLATION RESULT",
        "title": "Translation ready",
        "auto_copied": "Copied to the clipboard automatically",
        "ready": "Result is ready to copy",
        "copied": "Copied to the clipboard",
        "copy_again": "Copy again",
        "swap": "Swap the languages",
    },
    "ru": {
        "eyebrow": "РЕЗУЛЬТАТ ПЕРЕВОДА",
        "title": "Перевод готов",
        "auto_copied": "Автоматически скопировано в буфер обмена",
        "ready": "Результат готов к копированию",
        "copied": "Скопировано в буфер обмена",
        "copy_again": "Копировать ещё раз",
        "swap": "Поменять языки местами",
    },
    "es": {
        "eyebrow": "RESULTADO DE LA TRADUCCIÓN",
        "title": "Traducción lista",
        "auto_copied": "Copiado automáticamente al portapapeles",
        "ready": "El resultado está listo para copiar",
        "copied": "Copiado al portapapeles",
        "copy_again": "Copiar de nuevo",
        "swap": "Intercambiar los idiomas",
    },
    "de": {
        "eyebrow": "ÜBERSETZUNGSERGEBNIS",
        "title": "Übersetzung fertig",
        "auto_copied": "Automatisch in die Zwischenablage kopiert",
        "ready": "Das Ergebnis kann kopiert werden",
        "copied": "In die Zwischenablage kopiert",
        "copy_again": "Erneut kopieren",
        "swap": "Sprachen tauschen",
    },
    "fr": {
        "eyebrow": "RÉSULTAT DE LA TRADUCTION",
        "title": "Traduction terminée",
        "auto_copied": "Copié automatiquement dans le presse-papiers",
        "ready": "Le résultat est prêt à être copié",
        "copied": "Copié dans le presse-papiers",
        "copy_again": "Copier à nouveau",
        "swap": "Inverser les langues",
    },
    "zh": {
        "eyebrow": "翻译结果",
        "title": "翻译完成",
        "auto_copied": "已自动复制到剪贴板",
        "ready": "结果可复制",
        "copied": "已复制到剪贴板",
        "copy_again": "再次复制",
        "swap": "交换语言",
    },

    'pt': {'eyebrow': 'RESULTADO DA TRADUÇÃO',
     'title': 'Tradução pronta',
     'auto_copied': 'Copiado para a área de transferência automaticamente',
     'ready': 'O resultado está pronto para ser copiado',
     'copied': 'Copiado para a área de transferência',
     'copy_again': 'Copie novamente',
     'swap': 'Troque os idiomas'},
    'it': {'eyebrow': 'RISULTATO DELLA TRADUZIONE',
     'title': 'Traduzione pronta',
     'auto_copied': 'Copiato automaticamente negli appunti',
     'ready': 'Il risultato è pronto per la copia',
     'copied': 'Copiato negli appunti',
     'copy_again': 'Copia di nuovo',
     'swap': 'Scambia le lingue'},

    'ar': {'eyebrow': 'نتيجة الترجمة',
     'title': 'الترجمة جاهزة',
     'auto_copied': 'نُسخت إلى الحافظة تلقائيًا',
     'ready': 'النتيجة جاهزة للنسخ',
     'copied': 'نُسخت إلى الحافظة',
     'copy_again': 'نسخ مجددًا',
     'swap': 'تبديل اللغتين'},

    'tr': {'eyebrow': 'ÇEVİRİ SONUCU',
     'title': 'Çeviri hazır',
     'auto_copied': 'Panoya otomatik kopyalandı',
     'ready': 'Sonuç kopyalanmaya hazır',
     'copied': 'Panoya kopyalandı',
     'copy_again': 'Yeniden kopyala',
     'swap': 'Dilleri değiştir'},
    'hi': {'eyebrow': 'अनुवाद परिणाम',
     'title': 'अनुवाद तैयार है',
     'auto_copied': 'क्लिपबोर्ड पर अपने आप कॉपी हुआ',
     'ready': 'परिणाम कॉपी करने के लिए तैयार है',
     'copied': 'क्लिपबोर्ड पर कॉपी हुआ',
     'copy_again': 'फिर कॉपी करें',
     'swap': 'भाषाएँ अदलें'},
    'id': {'eyebrow': 'HASIL TERJEMAHAN',
     'title': 'Terjemahan siap',
     'auto_copied': 'Disalin ke papan klip secara otomatis',
     'ready': 'Hasil siap disalin',
     'copied': 'Disalin ke papan klip',
     'copy_again': 'Salin lagi',
     'swap': 'Tukar bahasa'},
}


for _lang, _copy_error in {
    'en': 'Could not copy. Please try again.',
    'ru': 'Не удалось скопировать. Попробуйте ещё раз.',
    'es': 'No se pudo copiar. Inténtalo de nuevo.',
    'de': 'Kopieren fehlgeschlagen. Bitte erneut versuchen.',
    'fr': 'Copie impossible. Réessayez.',
    'zh': '无法复制，请重试。',
    'pt': 'Não foi possível copiar. Tente novamente.',
    'it': 'Impossibile copiare. Riprova.',
    'ar': 'تعذّر النسخ. يُرجى المحاولة مجددًا.',
    'tr': 'Kopyalanamadı. Lütfen tekrar deneyin.',
    'hi': 'कॉपी नहीं हो सका। फिर से कोशिश करें।',
    'id': 'Tidak dapat menyalin. Silakan coba lagi.',
}.items():
    TRANSLATION_RESULT_DIALOG_TEXT[_lang]['copy_failed'] = _copy_error


for _lang, _edited in {
    "ru": "Текст изменён — можно скопировать",
    "en": "Text edited — ready to copy",
    "de": "Text bearbeitet — bereit zum Kopieren",
    "fr": "Texte modifié — prêt à copier",
    "es": "Texto editado — listo para copiar",
    "zh": "文本已修改，可以复制",

    'pt': 'Texto editado – pronto para copiar',
    'it': 'Testo modificato: pronto per la copia',

    'ar': 'عُدّل النص وأصبح جاهزًا للنسخ',

    'tr': 'Metin düzenlendi — kopyalanmaya hazır',
    'hi': 'टेक्स्ट बदला — कॉपी के लिए तैयार',
    'id': 'Teks diedit — siap disalin',
}.items():
    TRANSLATION_RESULT_DIALOG_TEXT[_lang]["edited"] = _edited


for _lang, _labels in {
    "ru": ("Перевод", "Исходный текст", "Исходный текст изменён — нажмите «Перевести»"),
    "en": ("Translation", "Source text", "Source text edited — click Translate"),
    "de": ("Übersetzung", "Ausgangstext", "Ausgangstext geändert — Übersetzen drücken"),
    "fr": ("Traduction", "Texte source", "Texte source modifié — cliquez sur Traduire"),
    "es": ("Traducción", "Texto original", "Texto original editado — pulsa Traducir"),
    "zh": ("译文", "原文", "原文已修改，请点击翻译"),

    'pt': ('Tradução', 'Texto original', 'Texto fonte editado – clique em Traduzir'),
    'it': ('Traduzione', 'Testo originale', 'Testo sorgente modificato: fai clic su Traduci'),

    'ar': ('الترجمة', 'النص الأصلي', 'عُدّل النص الأصلي؛ اضغط «ترجمة»'),

    'tr': ('Çeviri', 'Kaynak metin', "Kaynak metin değişti — Çevir'e tıklayın"),
    'hi': ('अनुवाद', 'स्रोत टेक्स्ट', 'स्रोत टेक्स्ट बदला — अनुवाद करें दबाएँ'),
    'id': ('Terjemahan', 'Teks sumber', 'Teks sumber diedit — klik Terjemahkan'),
}.items():
    TRANSLATION_RESULT_DIALOG_TEXT[_lang].update(result_tab=_labels[0], source_tab=_labels[1], source_edited=_labels[2])


for _lang, _labels in {
    "ru": ("Переводчик", "Введите или вставьте текст", "Здесь появится перевод", "Поменять языки и текст местами"),
    "en": ("Translator", "Type or paste text", "Your translation appears here", "Swap languages and text"),
    "de": ("Übersetzer", "Text eingeben oder einfügen", "Hier erscheint die Übersetzung", "Sprachen und Texte tauschen"),
    "fr": ("Traducteur", "Saisissez ou collez du texte", "La traduction apparaît ici", "Inverser les langues et les textes"),
    "es": ("Traductor", "Escribe o pega texto", "La traducción aparecerá aquí", "Intercambiar idiomas y textos"),
    "zh": ("翻译器", "输入或粘贴文本", "译文将显示在这里", "交换语言和文本"),

    'pt': ('Tradutor', 'Digite ou cole o texto', 'Sua tradução aparece aqui', 'Trocar idiomas e texto'),
    'it': ('Traduttore',
     'Digita o incolla il testo',
     'La tua traduzione appare qui',
     'Scambia lingue e testo'),

    'ar': ('المترجم', 'اكتب النص أو الصقه', 'تظهر ترجمتك هنا', 'تبديل اللغتين والنصين'),

    'tr': ('Çevirmen', 'Metin yazın veya yapıştırın', 'Çeviriniz burada görünür', 'Dilleri ve metni değiştir'),
    'hi': ('अनुवादक', 'टेक्स्ट लिखें या चिपकाएँ', 'आपका अनुवाद यहाँ दिखेगा', 'भाषाएँ और टेक्स्ट अदलें'),
    'id': ('Penerjemah', 'Ketik atau tempel teks', 'Terjemahan Anda muncul di sini', 'Tukar bahasa dan teks'),
}.items():
    TRANSLATION_RESULT_DIALOG_TEXT[_lang].update(zip(
        ("workspace_title", "source_placeholder", "result_placeholder", "swap_texts"), _labels))


for _lang, _labels in {
    "ru": ("Ввод", "Скрыть ввод", "Показать ввод", "Открыть перевод в отдельном окне", "Предыдущий перевод", "Ввод или языки изменены. Нажмите «Перевести»."),
    "en": ("Input", "Hide input", "Show input", "Open translation in a separate window", "Previous translation", "The input or languages changed. Click Translate."),
    "de": ("Eingabe", "Eingabe ausblenden", "Eingabe einblenden", "Übersetzung in einem eigenen Fenster öffnen", "Vorherige Übersetzung", "Eingabe oder Sprachen geändert. Klicke auf Übersetzen."),
    "fr": ("Saisie", "Masquer la saisie", "Afficher la saisie", "Ouvrir la traduction dans une fenêtre séparée", "Traduction précédente", "La saisie ou les langues ont changé. Cliquez sur Traduire."),
    "es": ("Entrada", "Ocultar entrada", "Mostrar entrada", "Abrir la traducción en otra ventana", "Traducción anterior", "La entrada o los idiomas han cambiado. Pulsa Traducir."),
    "zh": ("输入", "隐藏输入", "显示输入", "在独立窗口中打开译文", "上次译文", "输入或语言已更改，请点击翻译。"),

    'pt': ('Entrada',
     'Ocultar entrada',
     'Mostrar entrada',
     'Abra a tradução em uma janela separada',
     'Tradução anterior',
     'A entrada ou os idiomas foram alterados. Clique em Traduzir.'),
    'it': ('Input',
     'Nascondi input',
     'Mostra input',
     'Apri la traduzione in una finestra separata',
     'Traduzione precedente',
     "L'input o le lingue sono cambiati. Fare clic su Traduci."),

    'ar': ('الإدخال',
     'إخفاء الإدخال',
     'إظهار الإدخال',
     'فتح الترجمة في نافذة مستقلة',
     'الترجمة السابقة',
     'تغيّر النص أو اللغتان. اضغط «ترجمة».'),

    'tr': ('Giriş',
     'Girişi gizle',
     'Girişi göster',
     'Çeviriyi ayrı pencerede aç',
     'Önceki çeviri',
     "Giriş veya diller değişti. Çevir'e tıklayın."),
    'hi': ('इनपुट',
     'इनपुट छिपाएँ',
     'इनपुट दिखाएँ',
     'अनुवाद अलग विंडो में खोलें',
     'पिछला अनुवाद',
     'टेक्स्ट या भाषाएँ बदलीं। अनुवाद करें दबाएँ।'),
    'id': ('Masukan',
     'Sembunyikan masukan',
     'Tampilkan masukan',
     'Buka terjemahan di jendela terpisah',
     'Terjemahan sebelumnya',
     'Masukan atau bahasa berubah. Klik Terjemahkan.'),
}.items():
    TRANSLATION_RESULT_DIALOG_TEXT[_lang].update(zip(
        ("input_tab", "hide_source", "show_source", "open_result", "previous_result", "result_needs_update"), _labels))


for _lang, _label in {
    'ru': 'Переводится в реальном времени',
    'en': 'Translating in real time',
    'es': 'Traduciendo en tiempo real',
    'de': 'Übersetzung in Echtzeit',
    'fr': 'Traduction en temps réel',
    'zh': '正在实时翻译',

    'pt': 'Traduzindo em tempo real',
    'it': 'Traduzione in tempo reale',

    'ar': 'جارٍ الترجمة الفورية',

    'tr': 'Gerçek zamanlı çevriliyor',
    'hi': 'रीयल टाइम में अनुवाद',
    'id': 'Menerjemahkan langsung',
}.items():
    TRANSLATION_RESULT_DIALOG_TEXT[_lang]['live_translation'] = _label + '...'


def _translation_progress_message(label, done=0, total=0):
    # Keep the whole line empty until a multi-part request reports progress.
    # A single-block request must never flash a status before its result.
    if total > 1 and done < total:
        return f'{completion_percent(done, total)}% · {label}'
    return ''


from image_input import (ImageInputTextEdit, ImageImportController, image_text,
                         image_from_mime, has_image_mime, is_image_file, attachment_text, browse_icon)


class TranslateOnEnterTextEdit(ImageInputTextEdit):
    """Enter translates, Shift+Enter starts a new line.

    A box that swallows Enter leaves people hunting for the button after they
    have already finished typing. Ctrl+Enter still translates too, and Alt or
    Meta with Enter falls through to Qt, so nothing that used to insert a break
    stopped doing it.
    """

    #: The user asked for a translation from the keyboard.
    translation_requested = QtCore.pyqtSignal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            modifiers = event.modifiers()
            if modifiers & (Qt.ShiftModifier | Qt.AltModifier | Qt.MetaModifier):
                super().keyPressEvent(event)
                return
            self.translation_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


def _translation_editor_text(editor):
    """Read plain text without Qt's conversion of non-breaking spaces."""
    # Keep the existing API line-break convention for Qt's structural separators.
    return editor.document().toRawText().replace('\u2028', '\n').replace('\u2029', '\n')


def _update_translation_editor(editor, text, *, reset=False):
    """Append completed parts without jumping away from the user's reading position."""
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    previous = _translation_editor_text(editor)
    if previous == text:
        return
    scroll = editor.verticalScrollBar()
    position, following_end = scroll.value(), scroll.value() >= scroll.maximum() - 2
    append = not reset and bool(previous) and text.startswith(previous)
    with QtCore.QSignalBlocker(editor):
        cursor = QtGui.QTextCursor(editor.document())
        cursor.beginEditBlock()
        if append:
            cursor.movePosition(QtGui.QTextCursor.End)
            cursor.insertText(text[len(previous):])
        else:
            cursor.select(QtGui.QTextCursor.Document)
            cursor.insertText(text)
        cursor.endEditBlock()
    scroll.setValue((scroll.maximum() if following_end else position) if append else 0)


class _ResultWindowOutsideCloseFilter(QtCore.QObject):
    """Close the result window when the user clicks another app or window."""

    def __init__(self, dialog):
        super().__init__(dialog)
        self._dialog = dialog

    def eventFilter(self, watched, event):
        try:
            dialog = getattr(self, "_dialog", None)
            if dialog is None or getattr(dialog, "_closed", True):
                return False
        except RuntimeError:
            return False
        etype = event.type()
        if etype == QtCore.QEvent.ApplicationDeactivate:
            dialog._schedule_outside_close()
        elif etype == QtCore.QEvent.ApplicationActivate:
            dialog._pending_outside_close = False
        elif etype == QtCore.QEvent.MouseButtonPress:
            widget = watched if isinstance(watched, QWidget) else None
            if widget is not None and not dialog._widget_belongs_to_result_window(widget):
                dialog._schedule_outside_close()
        return False


def _translation_app_owner(widget):
    """Find the app hosting a result, including standalone capture processes."""
    from PyQt5 import sip
    owner = widget
    while owner is not None and not sip.isdeleted(owner) and not callable(getattr(owner, 'show_settings', None)):
        owner = owner.parentWidget()
    if owner is None or sip.isdeleted(owner) or getattr(owner, 'force_quit', False):
        candidates = [_main_window_ref, getattr(widget, '_translation_settings_host', None)]
        candidates.extend(QApplication.topLevelWidgets())
        owner = next((candidate for candidate in candidates if candidate is not None
                      and not sip.isdeleted(candidate) and not getattr(candidate, 'force_quit', False)
                      and callable(getattr(candidate, 'show_settings', None))), None)
    if owner is None:
        # A standalone OCR result needs settings without another set of global
        # shortcuts, tray jobs or startup announcements in this process.
        owner = DarkThemeApp(background_services=False)
        owner.setAttribute(Qt.WA_DeleteOnClose, True)
        QApplication.instance()._translation_settings_host = owner
        widget._translation_settings_host = owner
    return owner


def _open_translation_packages(widget, engine, source='', target=''):
    """Open the actual installer tab, including from standalone result windows."""
    owner = _translation_app_owner(widget)
    owner.show()
    owner.show_settings()
    owner.settings_window.show_ocr_language_manager(engine, source, target)
    return owner.settings_window._language_manager_dialog


def _resolve_translation_provider(widget, engine, source, target, language):
    from translation_availability import missing_provider, offer_provider_recovery
    issue = missing_provider(engine, source, target)
    if issue is None:
        return engine
    choice = offer_provider_recovery(widget, issue, TRANSLATION_PROVIDER_OPTIONS, language)
    if choice == 'install':
        widget._provider_settings_window = _open_translation_packages(widget, issue.engine, source, target)
        return None
    return choice


def _main_recovery_context(owner):
    """A provider prompt runs a nested event loop. Retry only its original draft."""
    if (getattr(owner, "force_quit", False) or getattr(owner, "settings_window", None) is not None
            or getattr(getattr(owner, "_image_importer", None), "busy", False)):
        return None
    config = getattr(owner, "config", {})
    return (getattr(owner, "_main_provider_request_id", 0), getattr(owner, "_main_input_draft", ""),
            config.get("main_translation_source_language"), config.get("main_translation_target_language"),
            config.get("translator_engine"))


def _main_translation_context(owner):
    """The typed draft and routing, independent of which page is displayed."""
    from provider_catalog import provider_id
    config = getattr(owner, 'config', {})
    return (getattr(owner, '_main_input_draft', ''),
            config.get('main_translation_source_language'),
            config.get('main_translation_target_language'),
            provider_id(config.get('translator_engine', 'google')))


class TranslationResultDialog(QDialog):
    """Editable source and result, with requests bound to an exact input revision."""

    _retranslated_signal = QtCore.pyqtSignal(int, str, str)
    _partial_translation_signal = QtCore.pyqtSignal(int, str, int, int)
    _provider_unavailable_signal = QtCore.pyqtSignal(int, object)

    def __init__(self, parent, translated_text, auto_copy=True, lang="ru", theme="Темная",
                 source_text="", source_lang="", target_lang="", result_mode="main"):
        super().__init__(parent)
        self.translated_text = str(translated_text or "")
        self.source_text = str(source_text or "")
        # Expand can open the main editor before its first translation.
        self._draft_editor = 'source' if self.source_text.strip() and not self.translated_text.strip() else None
        self.auto_copy = bool(auto_copy)
        self.lang = lang if lang in TRANSLATION_RESULT_DIALOG_TEXT else "en"
        self.text = TRANSLATION_RESULT_DIALOG_TEXT[self.lang]
        from interface_direction import apply_interface_direction
        apply_interface_direction(self.lang, self)
        self.result_mode = str(result_mode or "main").lower()
        if self.result_mode == 'area':
            self.result_mode = 'ocr'
        config = self._current_config()
        preferences = config.get('result_window_preferences', {})
        preferences = preferences.get(self.result_mode, {}) if isinstance(preferences, dict) else {}
        self._mode_preferences = dict(preferences) if isinstance(preferences, dict) else {}
        self._view_sizes = {}
        for key in ('expanded_size', 'collapsed_size'):
            size = self._mode_preferences.get(key)
            if (isinstance(size, (list, tuple)) and len(size) == 2
                    and all(isinstance(value, (int, float)) and 100 <= value <= 10000 for value in size)):
                self._view_sizes[key] = QSize(round(size[0]), round(size[1]))
        self._view_restored = False
        self._engine_override = bool(self._mode_preferences.get('engine'))
        pair_keys = HOTKEY_LANGUAGE_CONFIG_KEYS.get(self.result_mode,
            ('main_translation_source_language', 'main_translation_target_language'))
        self.source_code = str(source_lang or config.get(pair_keys[0], "en")).lower()
        if self.source_code != 'auto' and get_language(self.source_code) is None:
            self.source_code = "en"
        self.target_code = default_target_for_source(
            self.source_code, str(target_lang or config.get(pair_keys[1], "ru")).lower())
        self.pair_row_available = True
        self._drag_position = None
        self._stack_offset = QtCore.QPoint()
        self._centered_once = False
        self._closed = False
        self._retranslating = False
        self._request_id = 0
        self._pending_request = None
        self._cancel_event = None
        self._pending_automatic = False
        self._auto_translate_last_dispatch = None
        self._auto_translate_timer = QTimer(self)
        self._auto_translate_timer.setSingleShot(True)
        self._auto_translate_timer.timeout.connect(self._run_auto_translation)
        self._panel_orientation = None
        self._source_collapsed = False
        self._status_message = ""
        saved_scale = self._mode_preferences.get('scale_percent')
        if isinstance(saved_scale, (int, float)) and MIN_SCALE <= saved_scale <= MAX_SCALE:
            self.setProperty('ui_scale_override', round(saved_scale))

        self.setObjectName("translationResultRoot")
        self.setWindowTitle(self.text["workspace_title"])
        self.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumSize(400, 330)
        self.resize(700, 420)

        outer = QVBoxLayout(self)
        # The stacked editors need more height than the two-column layout.
        # Let Qt recompute the minimum when reflow/font scaling changes it;
        # the original fixed minimum allowed editors to paint over the frame.
        outer.setSizeConstraint(QtWidgets.QLayout.SetMinimumSize)
        outer.setContentsMargins(8, 8, 8, 8)
        self.frame = QFrame(self)
        self.frame.setObjectName("translationResultFrame")
        from rounded_windows import clip_rounded_window
        clip_rounded_window(self, self.frame, 7)
        outer.addWidget(self.frame)
        layout = QVBoxLayout(self.frame)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header = QGridLayout()
        header.setSpacing(8)
        self.engine_header = header
        self._header_compact = None
        header.setColumnStretch(0, 0)
        header.setColumnStretch(1, 1)
        self.title_label = QLabel(self.text["workspace_title"])
        self.title_label.setObjectName("translationResultTitle")
        self.title_label.setMinimumWidth(0)
        # QLabel's advance-based hint can miss the last bold glyph's bearing.
        self.title_label.setMargin(2)
        header.addWidget(self.title_label, 0, 0)
        self.engine_combo = self._language_combo()
        self.engine_combo.setFixedWidth(150)
        self.engine_combo.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        header.addWidget(self.engine_combo, 0, 1)
        from ui_scaling import ScalePercentEdit
        from number_controls import StepperFrame
        self.scale_value = ScalePercentEdit()
        self.scale_value.setObjectName("translationResultScale")
        self.scale_control = StepperFrame(self.scale_value, self, dark=is_dark_theme(theme))
        self.scale_control.setObjectName("translationResultScaleControl")
        self.scale_control.setFixedSize(112, 28)
        self.scale_decrease = self.scale_control.decrease
        self.scale_increase = self.scale_control.increase
        self._refresh_result_header(self._mode_preferences.get('engine') or config.get('translator_engine', 'Google'))
        header.addWidget(self.scale_control, 0, 2)
        self.scale_decrease.clicked.connect(lambda: self._step_scale(-1, self.scale_decrease))
        self.scale_increase.clicked.connect(lambda: self._step_scale(1, self.scale_increase))
        self._scale_commit_timer = QTimer(self)
        self._scale_commit_timer.setSingleShot(True)
        self._scale_commit_timer.timeout.connect(self._commit_scale)
        self.scale_value.editingFinished.connect(self._commit_scale)
        self.scale_value.cancel_requested.connect(self._refresh_scale_caption)
        self.scale_value.step_requested.connect(self._step_scale)
        self.title_close_button = ScaledIconToolButton(self)
        self.title_close_button.setObjectName("translationResultTitleClose")
        self.title_close_button.setText("×")
        self.title_close_button.setFixedSize(32, 32)
        self.title_close_button.setToolTip(tooltip_text(ui_text(self.lang, "close")))
        self.title_close_button.setAccessibleName(ui_text(self.lang, "close"))
        self.title_close_button.clicked.connect(self.accept)
        header.addWidget(self.title_close_button, 0, 3)
        layout.addLayout(header)

        self.source_combo = self._language_combo()
        self.target_combo = self._language_combo()
        self._fill_language_combos()
        self.source_edit = self._text_editor("translationSourceText", self.source_text, self.text["source_placeholder"])
        self.text_edit = self._text_editor("translationResultText", self.translated_text, self.text["result_placeholder"])
        self.image_importer = ImageImportController(self)
        self.image_importer.ready.connect(self._image_recognized)
        self.image_importer.failed.connect(self._image_failed)
        self.image_importer.busy_changed.connect(self._image_busy_changed)
        self.source_edit.image_requested.connect(self._import_image)
        self.source_edit.file_requested.connect(self._open_attachment)
        self.source_text = _translation_editor_text(self.source_edit)
        self.translated_text = _translation_editor_text(self.text_edit)
        self.source_panel = self._editor_panel(self.text["source_tab"], self.source_combo, self.source_edit)
        self.result_panel = self._editor_panel(self.text["result_tab"], self.target_combo, self.text_edit)
        self.source_toggle = QToolButton(self)
        self.source_toggle.setObjectName("translationSourceToggle")
        self.source_toggle.setText(self.text["hide_source"])
        self.source_toggle.setAccessibleName(self.text["hide_source"])
        self.source_toggle.setToolTip(self.text["hide_source"])
        self.source_toggle.setCheckable(True)
        self.source_toggle.setFixedHeight(24)
        self.source_toggle.setCursor(Qt.PointingHandCursor)
        self.source_toggle.toggled.connect(self._set_source_collapsed)
        self.result_panel.caption_layout.addWidget(self.source_toggle)
        self.swap_button = LanguageSwapButton(self)
        self.swap_button.setObjectName("translationResultSwap")
        self.swap_button.setFixedSize(34, self.source_combo.minimumHeight())
        self.swap_button.setToolTip(tooltip_text(self.text["swap_texts"]))
        self.swap_button.setAccessibleName(self.text["swap_texts"])
        self.swap_button.clicked.connect(self._swap_languages)
        self.editors = QWidget(self)
        # This slot follows the language fields in the wide layout and
        # collapses to a single button between stacked editors.
        self._swap_slot = QWidget(self.editors)
        self._swap_stack = QVBoxLayout(self._swap_slot)
        self._swap_stack.setContentsMargins(0, 0, 0, 0)
        self._swap_stack.setSpacing(0)
        self._swap_stack.addWidget(self.swap_button, 0, Qt.AlignHCenter)
        self._swap_stack.addStretch(1)
        self.source_combo.installEventFilter(self)
        self.body_grid = QGridLayout(self.editors)
        self.body_grid.setContentsMargins(0, 0, 0, 0)
        self.body_grid.setSpacing(10)
        layout.addWidget(self.editors, 1)

        # A single line with a full tooltip keeps a long server error from
        # taking space away from both editors or pushing the buttons offscreen.
        self.status_label = QLabel(self)
        self.status_label.setObjectName("translationResultStatus")
        self.status_label.setTextFormat(Qt.PlainText)
        self.status_label.linkActivated.connect(self._open_provider_settings)
        self.status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        layout.addWidget(self.status_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        # File picking belongs to the main/document inputs. A result window
        # only needs an escape from recognition initiated by pasting in Source.
        self.image_cancel_button = QPushButton(image_text(self.lang, 'cancel'))
        self.image_cancel_button.setToolTip(tooltip_text(image_text(self.lang, 'cancel')))
        self.image_cancel_button.setAutoDefault(False)
        self.image_cancel_button.clicked.connect(self._cancel_image_import)
        self.image_cancel_button.hide()
        buttons.addWidget(self.image_cancel_button)
        self.close_button = QPushButton(ui_text(self.lang, "close"), self)
        self.close_button.setObjectName("translationResultClose")
        self.close_button.clicked.connect(self.accept)
        self.close_button.hide()
        buttons.addStretch(1)
        self.copy_button = QPushButton()
        self.copy_button.setObjectName("translationResultCopyText")
        self.copy_button.setAccessibleName(ui_text(self.lang, "copy"))
        self.copy_button.setToolTip(tooltip_text(ui_text(self.lang, "copy")))
        self.copy_button.clicked.connect(self._copy_result)
        buttons.addWidget(self.copy_button)
        self.translate_button = QPushButton(ui_text(self.lang, "translate_button"))
        self.translate_button.setProperty("buttonRole", "primary")
        self.translate_button.clicked.connect(self._start_retranslate)
        buttons.addWidget(self.translate_button)
        for button in (self.close_button, self.copy_button, self.translate_button):
            button.setMinimumHeight(36)
            button.setAutoDefault(False)
        self.copy_button.setText("")
        self.copy_button.setFixedWidth(48)
        # QDialog's automatic grip sits outside the inset rounded surface (and
        # its window mask). Keep the resize affordance inside the footer.
        self.resize_grip = QtWidgets.QSizeGrip(self.frame)
        self.resize_grip.setFixedSize(16, 16)
        buttons.addWidget(self.resize_grip, 0, Qt.AlignBottom)
        layout.addLayout(buttons)
        self.translate_shortcuts = []
        for key in ("Ctrl+Return", "Ctrl+Enter"):
            shortcut = QtWidgets.QShortcut(QtGui.QKeySequence(key), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self._start_retranslate)
            self.translate_shortcuts.append(shortcut)
        self.translate_button.setToolTip(tooltip_text(
            ui_text(self.lang, "translate_button") + " · " + QtGui.QKeySequence("Ctrl+Return").toString(QtGui.QKeySequence.NativeText)))

        self.source_edit.textChanged.connect(self._edited_source)
        self.text_edit.textChanged.connect(self._edited_result)
        self.engine_combo.currentIndexChanged.connect(self._on_engine_changed)
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        self.target_combo.currentIndexChanged.connect(self._on_target_changed)
        self._retranslated_signal.connect(self._on_retranslated)
        self._partial_translation_signal.connect(self._on_partial_translation)
        self._provider_unavailable_signal.connect(self._on_provider_unavailable)
        self.refresh_theme(theme)
        self._reflow_editors()
        self._refresh_scale_caption()
        self._update_actions()
        self._set_status(self.text["source_edited"] if self._draft_editor else
                         self.text["auto_copied"] if auto_copy else self.text["ready"])
        self.source_edit.setFocus(Qt.OtherFocusReason)
        if self._mode_preferences.get('source_collapsed') is True:
            with QtCore.QSignalBlocker(self.source_toggle):
                self.source_toggle.setChecked(True)
            self._set_source_collapsed(True, resize_window=False)
        initial_size = self._view_sizes.get('collapsed_size' if self._source_collapsed else 'expanded_size')
        if initial_size is not None:
            self._resize_result_view(initial_size)

        self._pending_outside_close = False
        self._outside_close_ready_at = time.monotonic() + 0.25
        self._outside_close_timer = QTimer(self)
        self._outside_close_timer.setSingleShot(True)
        self._outside_close_timer.setInterval(60)
        self._outside_close_timer.timeout.connect(self._close_after_outside_click)
        self._outside_close_filter = _ResultWindowOutsideCloseFilter(self)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._outside_close_filter)

    def _refresh_result_header(self, engine):
        from settings_window import _populate_grouped_translator_combo
        self.engine_combo.setAccessibleName(ui_text(self.lang, 'translator'))
        bar = getattr(self.engine_combo, '_provider_category_bar', None)
        category = bar.currentIndex() if bar is not None and bar.isVisible() else -1
        with QtCore.QSignalBlocker(self.engine_combo):
            _populate_grouped_translator_combo(self.engine_combo, self.lang)
            self.set_window_engine(engine)
        if category >= 0:
            from provider_categories import prepare_categories
            prepare_categories(self.engine_combo)
            bar.setCurrentIndex(category)
        self.scale_value.setAccessibleName(settings_text(self.lang, 'ui_scale'))
        self.scale_value.setToolTip(tooltip_text(settings_text(self.lang, 'ui_scale_edit_hint')))
        for button, key in ((self.scale_decrease, 'ui_scale_decrease'), (self.scale_increase, 'ui_scale_increase')):
            button.setAccessibleName(settings_text(self.lang, key))
            button.setToolTip(settings_text(self.lang, key))

    def set_window_engine(self, engine):
        """Set an initial/followed provider without changing the app or sending text."""
        from provider_catalog import provider_id
        key = provider_id(engine)
        self.window_engine = next((name for known, name, _kind in TRANSLATION_PROVIDER_OPTIONS if known == key), str(engine))
        with QtCore.QSignalBlocker(self.engine_combo):
            index = self.engine_combo.findData(key)
            if index < 0:
                # Never silently fall back from an unknown/offline provider
                # to an online one; preserve the explicitly configured value.
                self.engine_combo.addItem(self.window_engine, key)
                index = self.engine_combo.count() - 1
            self.engine_combo.setCurrentIndex(index)
        hints = {
            'ru': 'Движок только для этого окна. Общие настройки не меняются.',
            'en': 'Provider for this window only. Global settings stay unchanged.',
            'de': 'Anbieter nur für dieses Fenster. Globale Einstellungen bleiben unverändert.',
            'es': 'Proveedor solo para esta ventana. Los ajustes globales no cambian.',
            'fr': 'Fournisseur pour cette fenêtre uniquement. Les réglages globaux restent inchangés.',
            'zh': '仅更改此窗口的翻译引擎，不影响全局设置。',

            'pt': 'Provedor apenas para esta janela. As configurações globais permanecem inalteradas.',
            'it': 'Provider solo per questa finestra. Le impostazioni globali rimangono invariate.',

            'ar': 'خدمة الترجمة لهذه النافذة فقط. لا تتغير الإعدادات العامة.',

            'tr': 'Yalnızca bu pencerenin sağlayıcısı. Genel ayarlar değişmez.',
            'hi': 'सिर्फ़ इस विंडो का प्रदाता। सामान्य सेटिंग्स नहीं बदलेंगी।',
            'id': 'Penyedia hanya untuk jendela ini. Pengaturan global tidak berubah.',
        }
        self.engine_combo.setToolTip(tooltip_text(hints.get(self.lang, hints['en'])))
        if (hasattr(self, 'source_combo')
                and supports_auto_source(key) != (self.source_combo.findData('auto') >= 0)):
            self._fill_language_combos()
            self._update_actions()

    def _on_engine_changed(self, *_args):
        from provider_catalog import provider_id
        key = self.engine_combo.currentData()
        if not key or key == provider_id(self.window_engine):
            return
        self._engine_override = True
        self._invalidate_request()
        self.set_window_engine(key)
        self._translation_choice_changed(validate_selected_engine=True)

    def _reflow_engine_header(self, available_width=None):
        factor = float(self.property('ui_effective_scale') or 1)
        compact = (self.frame.width() if available_width is None else available_width) < round(570 * factor)
        if compact == self._header_compact:
            return
        self._header_compact = compact
        self.engine_header.removeWidget(self.engine_combo)
        if compact:
            self.engine_header.addWidget(self.engine_combo, 1, 0, 1, 2, Qt.AlignLeft)
        else:
            self.engine_header.addWidget(self.engine_combo, 0, 1, 1, 1, Qt.AlignLeft | Qt.AlignVCenter)
        self.engine_header.setColumnStretch(1, 0 if compact else 1)

    def _current_config(self):
        config = getattr(self.parentWidget(), "config", None)
        return config if isinstance(config, dict) else get_cached_config()

    def _language_combo(self):
        combo = DropDownCombo(self)
        combo.setObjectName("translationResultCombo")
        combo.setMinimumHeight(28)
        combo.setMinimumWidth(0)
        combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        combo.setMaxVisibleItems(9)
        return combo

    def _text_editor(self, name, text, placeholder):
        editor = ImageInputTextEdit(self) if name == 'translationSourceText' else QTextEdit(self)
        editor.setObjectName(name)
        editor.setAcceptRichText(False)
        editor.setPlainText(text)
        editor.setPlaceholderText(placeholder)
        editor.setMinimumSize(0, 65)
        editor.setLineWrapMode(QTextEdit.WidgetWidth)
        editor.setWordWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
        editor.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        editor.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        return editor

    def _editor_panel(self, caption, combo, editor):
        panel = QFrame(self)
        panel.setObjectName("translationEditorPanel")
        panel.setMinimumWidth(140)
        contents = QVBoxLayout(panel)
        contents.setContentsMargins(0, 0, 0, 0)
        contents.setSpacing(6)
        label = QLabel(caption)
        label.setObjectName("translationEditorCaption")
        label.setMinimumHeight(24)
        label.setBuddy(editor)
        panel.caption_layout = QHBoxLayout()
        panel.caption_layout.setSpacing(6)
        panel.caption_layout.addWidget(label, 1)
        contents.addLayout(panel.caption_layout)
        contents.addWidget(combo)
        contents.addWidget(editor, 1)
        return panel

    def _remember_view_size(self):
        factor = float(self.property('ui_effective_scale') or 1)
        key = 'collapsed_size' if self._source_collapsed else 'expanded_size'
        self._view_sizes[key] = self.size() / factor

    def _sync_result_layout(self):
        if getattr(self, '_syncing_result_layout', False):
            return
        # Invalidate from the editors outwards. Otherwise the outer layout
        # keeps the two-panel minimum for one event-loop turn and blocks shrink.
        self._syncing_result_layout = True
        try:
            for layout in (self.body_grid, self.frame.layout(), self.layout()):
                layout.invalidate()
                layout.activate()
            self.setMinimumSize(self.minimumSizeHint())
        finally:
            self._syncing_result_layout = False

    def _resize_result_view(self, size):
        margins = self.layout().contentsMargins()
        self._reflow_engine_header(size.width()-margins.left()-margins.right())
        self._sync_result_layout()
        manager = getattr(QApplication.instance(), '_dialog_appearance', None)
        if manager is not None:
            bounds = manager.available_geometry(self)
        else:
            from ui_scaling import window_position_context
            bounds = window_position_context(self)[1]
        self.resize(size.expandedTo(self.minimumSizeHint()).boundedTo(bounds.size()))
        self._reflow_editors()

    def _restore_mode_view(self):
        if self._closed or self._view_restored:
            return
        self._view_restored = True
        factor = float(self.property('ui_effective_scale') or 1)
        key = 'collapsed_size' if self._source_collapsed else 'expanded_size'
        size = self._view_sizes.get(key)
        if size is not None:
            self._resize_result_view(size * factor)
        elif self._source_collapsed:
            self._view_sizes.setdefault('expanded_size', self.size() / factor)
            self._resize_result_view(QSize(round(self.width()/2), self.height()))
        self._center_on_parent()

    def _save_mode_preferences(self):
        if not self._view_restored:
            return
        self._remember_view_size()
        preferences = dict(self._mode_preferences)
        preferences['source_collapsed'] = self._source_collapsed
        for key, size in self._view_sizes.items():
            preferences[key] = [size.width(), size.height()]
        preferences['scale_percent'] = self.property('ui_scale_override')
        if self._engine_override:
            preferences['engine'] = self.window_engine
        config = self._current_config()
        modes = config.get('result_window_preferences', {})
        modes = dict(modes) if isinstance(modes, dict) else {}
        modes[self.result_mode] = preferences
        config['result_window_preferences'] = modes
        owner_save = getattr(self.parentWidget(), 'save_config', None)
        if callable(owner_save):
            owner_save()
        else:
            # Also synchronize the live main window when OCR owns this dialog.
            from ocr import _write_ocr_config_updates
            _write_ocr_config_updates({'result_window_preferences': modes})

    def _set_source_collapsed(self, collapsed, *, resize_window=True):
        horizontal = self._panel_orientation is True
        removed = (self.source_panel.width() + self.swap_button.width() + 2*self.body_grid.horizontalSpacing()
                   if horizontal else self.source_panel.height() + self.swap_button.height() + 2*self.body_grid.verticalSpacing())
        before = self.size()
        if resize_window:
            self._remember_view_size()
        self._source_collapsed = bool(collapsed)
        caption = self.text["show_source" if collapsed else "hide_source"]
        self.source_toggle.setText(caption)
        self.source_toggle.setAccessibleName(caption)
        self.source_toggle.setToolTip(caption)
        self._reflow_editors()
        if resize_window:
            factor = float(self.property('ui_effective_scale') or 1)
            key = 'collapsed_size' if collapsed else 'expanded_size'
            size = self._view_sizes.get(key)
            if size is not None:
                target = size * factor
            elif collapsed:
                target = QSize(before.width()-removed, before.height()) if horizontal else QSize(before.width(), before.height()-removed)
            else:
                target = QSize(round(700*factor), round(420*factor))
            self._resize_result_view(target)
        (self.text_edit if collapsed else self.source_edit).setFocus(Qt.OtherFocusReason)

    def eventFilter(self, watched, event):
        if (watched is getattr(self, 'source_combo', None) and
                event.type() in (QtCore.QEvent.Move, QtCore.QEvent.Resize, QtCore.QEvent.Show)):
            self._align_swap_button()
        return super().eventFilter(watched, event)

    def _align_swap_button(self):
        offset = 0
        if self._panel_orientation is True:
            offset = max(0, self.source_combo.geometry().center().y() - self.swap_button.rect().center().y())
        if self._swap_stack.contentsMargins().top() != offset:
            self._swap_stack.setContentsMargins(0, offset, 0, 0)

    def _reflow_editors(self):
        if not hasattr(self, "body_grid"):
            return
        self._reflow_engine_header()
        factor = float(self.property("ui_effective_scale") or 1)
        horizontal = self.editors.width() >= round(620 * factor)
        orientation = "collapsed" if self._source_collapsed else horizontal
        if orientation == self._panel_orientation:
            return
        self._panel_orientation = orientation
        for widget in (self.source_panel, self._swap_slot, self.result_panel):
            self.body_grid.removeWidget(widget)
        for position in range(3):
            self.body_grid.setColumnStretch(position, 0)
            self.body_grid.setRowStretch(position, 0)
        self.source_panel.setVisible(not self._source_collapsed)
        self._swap_slot.setVisible(not self._source_collapsed)
        self._align_swap_button()
        if self._source_collapsed:
            self.body_grid.addWidget(self.result_panel, 0, 0)
            self.body_grid.setColumnStretch(0, 1)
            self.body_grid.setRowStretch(0, 1)
            return
        self.body_grid.addWidget(self.source_panel, 0, 0)
        if horizontal:
            self.body_grid.addWidget(self._swap_slot, 0, 1)
            self.body_grid.addWidget(self.result_panel, 0, 2)
            self.body_grid.setColumnStretch(0, 1)
            self.body_grid.setColumnStretch(2, 1)
            self.body_grid.setRowStretch(0, 1)
        else:
            self.body_grid.addWidget(self._swap_slot, 1, 0, Qt.AlignCenter)
            self.body_grid.addWidget(self.result_panel, 2, 0)
            self.body_grid.setColumnStretch(0, 1)
            self.body_grid.setRowStretch(0, 1)
            self.body_grid.setRowStretch(2, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow_editors()
        if hasattr(self, 'body_grid'):
            self._sync_result_layout()
        if hasattr(self, "status_label"):
            self._render_status()

    def _set_status(self, message, provider_issue=None):
        self._provider_issue = provider_issue
        self._status_message = str(message)
        self._render_status()

    def _cancel_image_import(self):
        self.image_importer.cancel()
        self._set_status(self.text['ready'])

    def _open_attachment(self, path):
        if self.image_importer.busy:
            return
        if is_image_file(path):
            self._import_image(path)
        else:
            _translation_app_owner(self).open_document_translation(path)

    def _import_image(self, payload):
        if self.image_importer.busy:
            return
        self._invalidate_request()
        self._image_pair = (self.source_code, self.target_code)
        self.image_importer.start(payload, self._current_config(), *self._image_pair)

    def _image_busy_changed(self, busy):
        if busy:
            self._stop_auto_translation()
        self.source_edit.setReadOnly(busy)
        self.text_edit.setReadOnly(busy)
        for control in (self.source_combo, self.target_combo, self.engine_combo, self.swap_button):
            control.setEnabled(not busy)
        self.image_cancel_button.setVisible(busy)
        self._update_actions()
        if busy:
            self.translate_button.setEnabled(False)
            self._set_status(image_text(self.lang, 'reading'))

    def _image_recognized(self, original, translated):
        if self._closed:
            return
        self._replace_editor_text(self.source_edit, original)
        self.source_text = original
        self._draft_editor = None
        if translated is None:
            self._start_retranslate()
        else:
            self._request_id += 1
            self._pending_request = (original, self.source_code, self.target_code)
            self._received_partial = False
            self._on_retranslated(self._request_id, translated, '')

    def _image_failed(self, error):
        message = image_text(self.lang, error) if error in ('large', 'invalid', 'empty') else image_text(self.lang, 'error') + ': ' + error
        self._set_status(message)
        QMessageBox.warning(self, image_text(self.lang, 'error'), message)

    def _render_status(self):
        issue = getattr(self, '_provider_issue', None)
        if issue is not None:
            from html import escape
            from translation_availability import recovery_text
            self.status_label.setTextFormat(Qt.RichText)
            label = f'{"Argos" if issue.engine == "argos" else "Hy-MT"}: {recovery_text(self.lang, "install")}'
            from theme_presets import custom_classic_palette
            _custom = custom_classic_palette(is_dark_theme(self.theme), self.theme)
            accent = _custom['accent_text'] if _custom is not None else (
                '#c5b3df' if is_dark_theme(self.theme) else '#74558f')
            self.status_label.setText(f'<a href="install" style="color:{accent}">{escape(label)}</a>')
            self.status_label.setAccessibleDescription(self._status_message)
            self.status_label.setToolTip(tooltip_text(self._status_message))
            return
        self.status_label.setTextFormat(Qt.PlainText)
        line = " ".join(self._status_message.splitlines())
        self.status_label.setText(self.status_label.fontMetrics().elidedText(
            line, Qt.ElideRight, max(1, self.status_label.contentsRect().width())) if self.isVisible() else line)
        self.status_label.setToolTip(tooltip_text(self._status_message))

    def _open_provider_settings(self, *_args):
        engine = self.engine_combo.currentData() or self.window_engine
        self._provider_settings_window = _open_translation_packages(self, engine, self.source_code, self.target_code)

    def _update_actions(self):
        draft = self.translated_text if self._draft_editor == 'result' and self.translated_text.strip() else self.source_text
        image_busy = getattr(getattr(self, 'image_importer', None), 'busy', False)
        self.translate_button.setEnabled(bool(draft.strip()) and not self._retranslating and not image_busy)
        self.copy_button.setEnabled(bool(self.translated_text))
        self.swap_button.setEnabled(self.source_code != 'auto' and bool(self.source_text or self.translated_text) and not image_busy)

    def refresh_language(self, lang):
        old_text = self.text
        old_lang = self.lang
        self.lang = normalize_interface_language(lang)
        self.text = TRANSLATION_RESULT_DIALOG_TEXT[self.lang]
        from interface_direction import apply_interface_direction
        apply_interface_direction(self.lang, self)
        self.setWindowTitle(self.text['workspace_title'])
        self.title_label.setText(self.text['workspace_title'])
        self.source_panel.findChild(QLabel, 'translationEditorCaption').setText(self.text['source_tab'])
        self.result_panel.findChild(QLabel, 'translationEditorCaption').setText(self.text['result_tab'])
        self.source_edit.setPlaceholderText(self.text['source_placeholder'])
        self.text_edit.setPlaceholderText(self.text['result_placeholder'])
        self._refresh_result_header(self.window_engine)
        self._fill_language_combos()
        self.translate_button.setText(ui_text(self.lang, 'translate_button'))
        self.translate_button.setToolTip(tooltip_text(ui_text(self.lang, 'translate_button') + ' · ' + QtGui.QKeySequence('Ctrl+Return').toString(QtGui.QKeySequence.NativeText)))
        self.title_close_button.setToolTip(tooltip_text(ui_text(self.lang, 'close')))
        self.title_close_button.setAccessibleName(ui_text(self.lang, 'close'))
        self.close_button.setText(ui_text(self.lang, 'close'))
        self.copy_button.setToolTip(tooltip_text(ui_text(self.lang, 'copy')))
        self.copy_button.setAccessibleName(ui_text(self.lang, 'copy'))
        self.swap_button.setToolTip(tooltip_text(self.text['swap_texts']))
        self.swap_button.setAccessibleName(self.text['swap_texts'])
        toggle = self.text['show_source' if self._source_collapsed else 'hide_source']
        self.source_toggle.setText(toggle)
        self.source_toggle.setToolTip(tooltip_text(toggle))
        self.source_toggle.setAccessibleName(toggle)
        self.image_cancel_button.setText(image_text(self.lang, 'cancel'))
        self.image_cancel_button.setToolTip(tooltip_text(image_text(self.lang, 'cancel')))
        status = self._status_message
        for key in ('reading', 'large', 'invalid', 'empty'):
            if status == image_text(old_lang, key):
                status = image_text(self.lang, key)
                break
        for key, value in old_text.items():
            if value == status and key in self.text:
                status = self.text[key]
                break
        issue = getattr(self, '_provider_issue', None)
        self._set_status(issue.message(self.lang) if issue is not None else status, issue)

    def _stop_auto_translation(self):
        timer = getattr(self, '_auto_translate_timer', None)
        if timer is not None:
            timer.stop()

    def _auto_translate_delay_ms(self):
        config = self._current_config() or {}
        return normalize_auto_translate_delay(config.get('auto_translate_delay_ms'))

    def _auto_translate_interval_ms(self):
        from provider_catalog import provider_kind
        engine = self.engine_combo.currentData() or self.window_engine
        delay = self._auto_translate_delay_ms()
        if provider_kind(engine) == 'offline':
            return delay
        return max(delay, AUTO_TRANSLATE_ONLINE_INTERVAL_MS)

    def _auto_translation_enabled(self):
        # A delay imported from a previous profile is not consent to send drafts.
        return (self._current_config() or {}).get('auto_translate_enabled') is True

    def _schedule_auto_translation(self):
        if self._closed or not self.source_text.strip() or not self._auto_translation_enabled():
            self._stop_auto_translation()
            return
        self._auto_translate_timer.start(self._auto_translate_interval_ms())

    def _run_auto_translation(self):
        if self._closed or self._retranslating or self.image_importer.busy:
            return
        if self._draft_editor != 'source' or not self.source_text.strip() or not self._auto_translation_enabled():
            return
        from provider_catalog import provider_kind
        engine = self.engine_combo.currentData() or self.window_engine
        if provider_kind(engine) != 'offline' and self._auto_translate_last_dispatch is not None:
            elapsed_ms = (time.monotonic() - self._auto_translate_last_dispatch) * 1000
            remaining = self._auto_translate_interval_ms() - elapsed_ms
            if remaining > 1:
                self._auto_translate_timer.start(max(1, round(remaining)))
                return
        self._start_retranslate(automatic=True)

    def _invalidate_request(self):
        self._following_main_translation = False
        self._stop_auto_translation()
        self._pending_automatic = False
        self._request_id += 1
        if self._cancel_event is not None:
            self._cancel_event.set()
        self._cancel_event = None
        self._pending_request = None
        self._retranslating = False

    def _edited_source(self, *, allow_auto=True):
        current = _translation_editor_text(self.source_edit)
        if current == self.source_text:
            return  # Font/theme changes can notify the document without editing its text.
        self._invalidate_request()
        self.source_text = current
        self._draft_editor = 'source' if current.strip() else None
        if not self._draft_editor:
            self.translated_text = ''
            with QtCore.QSignalBlocker(self.text_edit):
                self.text_edit.clear()
            self._update_actions()
            self._set_status('')
            return
        self._update_actions()
        self._set_status(self.text["source_edited"])
        if allow_auto:
            self._schedule_auto_translation()

    def _edited_result(self):
        current = _translation_editor_text(self.text_edit)
        if current == self.translated_text:
            return
        self._invalidate_request()
        self.translated_text = current
        self._draft_editor = 'result'
        self._update_actions()
        self._set_status(self.text["edited"])

    def _fill_language_combos(self):
        # A window can override the global provider, including on reopen.
        codes = [language.code for language in APP_LANGUAGES]
        if supports_auto_source(self.engine_combo.currentData()):
            codes.insert(0, 'auto')
        self.source_code, self.target_code = available_translation_pair(
            self.source_code, self.target_code, codes)
        with QtCore.QSignalBlocker(self.source_combo):
            self.source_combo.clear()
            for code in codes:
                self.source_combo.addItem(language_display_name(code, self.lang), code)
            _apply_language_flags(self.source_combo, self.lang)
            self.source_combo.setCurrentIndex(self.source_combo.findData(self.source_code))
        self._fill_target_combo(self.target_code)

    def _fill_target_combo(self, preferred_code):
        codes = [language.code for language in APP_LANGUAGES if language.code != self.source_code]
        if preferred_code not in codes:
            preferred_code = default_target_for_source(self.source_code, preferred_code)
        blocker = QtCore.QSignalBlocker(self.target_combo)
        self.target_combo.clear()
        for code in codes:
            self.target_combo.addItem(language_display_name(code, self.lang), code)
        _apply_language_flags(self.target_combo, self.lang)
        self.target_combo.setCurrentIndex(max(0, self.target_combo.findData(preferred_code)))
        self.target_code = self.target_combo.currentData() or preferred_code
        del blocker

    def _on_source_changed(self, *_args):
        new_source = self.source_combo.currentData()
        if not new_source or new_source == self.source_code:
            return
        self._invalidate_request()
        preferred = default_target_for_source(new_source, self.target_code, previous_source=self.source_code)
        self.source_code = new_source
        self._fill_target_combo(preferred)
        self._translation_choice_changed()

    def _on_target_changed(self, *_args):
        new_target = self.target_combo.currentData()
        if not new_target or new_target == self.target_code:
            return
        self._invalidate_request()
        self.target_code = new_target
        self._translation_choice_changed()

    def _translation_choice_changed(self, *, validate_selected_engine=False):
        # Re-translate a completed result, never a draft from either editor.
        # Commit any active composition before checking which pane they edited.
        QApplication.inputMethod().commit()
        if self._draft_editor:
            if not validate_selected_engine:
                self._remember_language_pair()
            self._update_actions()
            status = "edited" if self._draft_editor == 'result' else "source_edited"
            self._set_status(self.text[status if self.translate_button.isEnabled() else "source_placeholder"])
            return
        self._start_retranslate(validate_selected_engine=validate_selected_engine)

    def _swap_languages(self):
        if self.source_code == 'auto':
            return
        QApplication.inputMethod().commit()
        self._invalidate_request()
        source = _translation_editor_text(self.source_edit)
        result = _translation_editor_text(self.text_edit)
        old_source, old_target = self.source_code, self.target_code
        with QtCore.QSignalBlocker(self.source_combo), QtCore.QSignalBlocker(self.source_edit), QtCore.QSignalBlocker(self.text_edit):
            self.source_code = old_target
            self.source_combo.setCurrentIndex(self.source_combo.findData(old_target))
            self._fill_target_combo(old_source)
            self.source_edit.setPlainText(result)
            self.text_edit.setPlainText(source)
        self.source_text, self.translated_text = result, source
        # Swapping makes the new source the input, but does not submit a
        # private edit. Keep this true even if one of the editors was empty.
        if self._draft_editor:
            self._draft_editor = 'source'
        self._translation_choice_changed()

    def _start_retranslate(self, *, validate_selected_engine=False, automatic=False):
        if self._closed or self._retranslating or self.image_importer.busy:
            return
        self._stop_auto_translation()
        # Finish an input-method composition before taking the editable draft.
        QApplication.inputMethod().commit()
        self._edited_source(allow_auto=False)
        draft = _translation_editor_text(self.text_edit) if self._draft_editor == 'result' else ''
        # A background preview must not change another editor's current pair.
        if not automatic:
            self._remember_language_pair()
        self._update_actions()
        from translation_availability import missing_provider
        engine = self.engine_combo.currentData() or self.window_engine
        has_source = bool(draft.strip() or self.source_text.strip())
        issue = (missing_provider(engine, self.source_code, self.target_code)
                 if has_source or validate_selected_engine else None)
        if issue is not None:
            self._set_status(issue.message(self.lang), provider_issue=issue)
            if automatic:
                return
            revision = self._request_id
            chosen = _resolve_translation_provider(self, engine, self.source_code, self.target_code, self.lang)
            if not chosen or self._closed or revision != self._request_id:
                return
            self._engine_override = True
            self.set_window_engine(provider_display_name(chosen, self.lang))
        if not has_source:
            self._set_status(self.text["source_placeholder"])
            return
        # A declined package prompt leaves both editors intact for a retry.
        if draft.strip():
            self._replace_editor_text(self.source_edit, draft)
            self.source_text = draft
        if self._draft_editor:
            self._draft_editor = 'source'
        self._request_id += 1
        request_id = self._request_id
        cancelled = threading.Event()
        self._cancel_event = cancelled
        # Dispatch the stable provider ID, not its display name (Hy-MT != hymt).
        engine = self.engine_combo.currentData() or self.window_engine
        source_text, source_code, target_code = self.source_text, self.source_code, self.target_code
        self._pending_request = (source_text, source_code, target_code)
        self._pending_automatic = bool(automatic)
        if automatic:
            self._auto_translate_last_dispatch = time.monotonic()
        self._received_partial = False
        self._retranslating = True
        self._update_actions()
        self._set_status('')
        error_label = ui_text(self.lang, "translation_error")

        def worker():
            try:
                from translater import translate_text
                result = translate_text(source_text, source_code, target_code,
                                       engine=engine, cancel_callback=cancelled.is_set)
                error = "" if str(result or "").strip() else error_label
            except translater.OfflineProviderUnavailable as exc:
                if not cancelled.is_set():
                    try:
                        self._provider_unavailable_signal.emit(request_id, exc.issue)
                    except RuntimeError:
                        pass
                return
            except Exception as exc:
                result, error = "", f"{error_label}: {exc}"
            if cancelled.is_set():
                return
            try:
                self._retranslated_signal.emit(request_id, str(result or ""), error)
            except RuntimeError:
                pass  # The window was deleted after the request was cancelled.

        try:
            threading.Thread(target=worker, daemon=True).start()
        except Exception as exc:
            self._on_retranslated(request_id, "", f"{error_label}: {exc}")

    @QtCore.pyqtSlot(int, object)
    def _on_provider_unavailable(self, request_id, issue):
        if self._closed or request_id != self._request_id or self._pending_request is None:
            return
        automatic = getattr(self, '_pending_automatic', False)
        self._pending_automatic = False
        self._retranslating = False
        self._pending_request = None
        self._cancel_event = None
        self._update_actions()
        self._set_status(issue.message(self.lang), provider_issue=issue)
        if automatic:
            return
        from translation_availability import offer_provider_recovery
        chosen = offer_provider_recovery(self, issue, TRANSLATION_PROVIDER_OPTIONS, self.lang)
        if self._closed or request_id != self._request_id:
            return
        if chosen == 'install':
            self._open_provider_settings()
        elif chosen:
            self._engine_override = True
            self.set_window_engine(provider_display_name(chosen, self.lang))
            self._start_retranslate()

    @QtCore.pyqtSlot(int, str, int, int)
    def _on_partial_translation(self, request_id, text, done, total):
        if self._closed or request_id != self._request_id or self._pending_request is None:
            return
        _update_translation_editor(self.text_edit, text, reset=not self._received_partial)
        self._received_partial = True
        self.translated_text = text
        self._update_actions()
        self._set_status(_translation_progress_message(self.text['live_translation'], done, total))

    def _follow_main_translation(self, request, progress=None):
        # The saved window provider may not have supported the main request's auto source.
        if (self.source_code, self.target_code) != request[1:]:
            self.source_code, self.target_code = request[1:]
            self._fill_language_combos()
        self._stop_auto_translation()
        self._pending_automatic = False
        self._draft_editor = None
        self._following_main_translation = True
        self._request_id += 1
        self._pending_request = request
        self._received_partial = bool(self.translated_text)
        self._retranslating = True
        self._update_actions()
        self._set_status(_translation_progress_message(self.text['live_translation'], *(progress or (0, 0))))

    def _finish_main_preview(self, text, error):
        if self._closed or not getattr(self, '_following_main_translation', False):
            return
        self._following_main_translation = False
        self._pending_request = None
        self._retranslating = False
        if text is not None and not error:
            _update_translation_editor(self.text_edit, text, reset=not self._received_partial)
            self.translated_text = text
            self._draft_editor = None
        self._update_actions()
        # The originating main request owns history and automatic copying.
        self._set_status(error or self.text['ready'])

    @QtCore.pyqtSlot(int, str, str)
    def _on_retranslated(self, request_id, translated_text, error):
        if self._closed or request_id != self._request_id or self._pending_request is None:
            return
        original, _source, target = self._pending_request
        automatic = getattr(self, '_pending_automatic', False)
        self._pending_automatic = False
        self._retranslating = False
        self._pending_request = None
        self._cancel_event = None
        if error or not translated_text.strip():
            self._update_actions()
            self._set_status(error or ui_text(self.lang, "translation_error"))
            return
        _update_translation_editor(self.text_edit, translated_text,
                                   reset=not getattr(self, '_received_partial', False))
        self.translated_text = translated_text
        # A preview must not turn a draft into an implicit request to another service.
        if not automatic:
            self._draft_editor = None
        self._update_actions()
        if automatic:
            # Background edits must not flood history or replace the clipboard.
            self._set_status(self.text['ready'])
            return
        save_translation_history(original, translated_text, target)
        copied = self.auto_copy and copy_result_text(translated_text)
        self._set_status(self.text['copy_failed'] if self.auto_copy and not copied
                         else self.text['auto_copied'] if copied else self.text['ready'])

    @staticmethod
    def _replace_editor_text(editor, text):
        # Keep the previous text and manual edits available through Undo.
        # setPlainText() silently discards the document's undo history.
        with QtCore.QSignalBlocker(editor):
            cursor = editor.textCursor()
            cursor.beginEditBlock()
            cursor.select(QtGui.QTextCursor.Document)
            cursor.insertText(text)
            cursor.endEditBlock()

    def _copy_result(self):
        copied = copy_result_text(self.translated_text)
        self._set_status(self.text['copied'] if copied else self.text['copy_failed'])

    def done(self, result):
        self._closed = True
        self.image_importer.cancel()
        self._pending_outside_close = False
        timer = getattr(self, "_outside_close_timer", None)
        if timer is not None:
            timer.stop()
        app = QApplication.instance()
        filter_obj = getattr(self, "_outside_close_filter", None)
        if app is not None and filter_obj is not None:
            app.removeEventFilter(filter_obj)
        try:
            self._save_mode_preferences()
        except (OSError, ValueError, RuntimeError):
            logging.getLogger('clickntranslate.result').exception('Could not save result-window preferences')
        self._invalidate_request()
        super().done(result)

    def showEvent(self, event):
        super().showEvent(event)
        self._outside_close_ready_at = time.monotonic() + 0.25
        if not self._centered_once:
            self._centered_once = True
            self._center_on_parent()
            QTimer.singleShot(0, self._center_on_parent)
        QTimer.singleShot(0, self._reflow_editors)
        QTimer.singleShot(0, self._render_status)
        QTimer.singleShot(0, self._restore_mode_view)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.WindowActivate:
            self._pending_outside_close = False
            return
        if event.type() == QtCore.QEvent.WindowDeactivate:
            self._schedule_outside_close()

    def event(self, event):
        etype = event.type()
        if etype == QtCore.QEvent.WindowActivate:
            self._pending_outside_close = False
        elif etype == QtCore.QEvent.WindowDeactivate:
            self._schedule_outside_close()
        return super().event(event)

    def _outside_click_close_enabled(self):
        return self._current_config().get("close_result_window_on_outside_click", True) is True

    def _widget_belongs_to_result_window(self, widget):
        current = widget
        while current is not None:
            if current is self:
                return True
            current = current.parentWidget()
        try:
            handle = widget.windowHandle() if widget is not None else None
            ours = self.windowHandle()
            if handle is not None and ours is not None and handle.transientParent() is ours:
                return True
        except RuntimeError:
            return False
        return False

    def _has_owned_popup(self):
        from PyQt5 import sip
        app = QApplication.instance()
        if app is None:
            return False
        installer = getattr(self, '_provider_settings_window', None)
        if installer is not None and not sip.isdeleted(installer) and installer.isVisible():
            return True
        popup = app.activePopupWidget()
        if popup is not None and popup is not self and self._widget_belongs_to_result_window(popup):
            return True
        modal = app.activeModalWidget()
        if modal is not None and modal is not self and self._widget_belongs_to_result_window(modal):
            return True
        for combo in self.findChildren(QComboBox):
            view = combo.view()
            try:
                if view is not None and view.isVisible() and view.window() is not self:
                    return True
            except RuntimeError:
                continue
        return False

    def _schedule_outside_close(self):
        if self._closed or not self.isVisible() or not self._outside_click_close_enabled():
            return
        if time.monotonic() < self._outside_close_ready_at:
            return
        self._pending_outside_close = True
        self._outside_close_timer.start()

    def _close_after_outside_click(self):
        if self._closed or not self._pending_outside_close or not self.isVisible():
            return
        if not self._outside_click_close_enabled() or self._has_owned_popup():
            self._pending_outside_close = False
            return
        self.accept()

    def refresh_theme(self, theme):
        self.theme = theme
        dark = is_dark_theme(theme)
        from classic_style import classic_palette
        colors = classic_palette(dark, theme=theme)
        background, surface = colors['background'], colors['field']
        ink, muted, edge = colors['text'], colors['muted'], colors['border']
        font_px = translation_result_font_px(self._current_config())
        self.setStyleSheet(f"""
            QDialog#translationResultRoot {{ background:transparent; }}
            QFrame#translationResultFrame {{ background: {background}; border:1px solid {edge}; border-radius:7px; }}
            QLabel#translationResultTitle {{ color:{ink}; font-size:16px; font-weight:600; }}
            QLabel#translationResultEngine, QLabel#translationResultStatus {{ color:{muted}; font-size:12px; }}
            QFrame#translationEditorPanel {{ background:transparent; border:0; }}
            QLabel#translationEditorCaption {{ color:{ink}; font-size:14px; font-weight:400; }}
            QTextEdit#translationSourceText, QTextEdit#translationResultText {{ background:{surface}; color:{ink}; border:1px solid {edge}; border-radius:7px; padding:6px; font-size:{font_px}px; selection-background-color:{colors['accent']}; }}
            QComboBox#translationResultCombo {{ background:{surface}; color:{ink}; border:1px solid {edge}; border-radius:7px; padding:0 27px 0 9px; font-size:14px; font-weight:400; }}
            QComboBox#translationResultCombo::drop-down {{ border:0; width:24px; }}
            QComboBox#translationResultCombo QAbstractItemView {{ background:{surface}; color:{ink}; border:1px solid {edge}; selection-background-color:{colors['accent']}; outline:0; }}
        """ + standard_buttons(dark, compact=False))
        self.scale_control.set_theme(dark)
        self.source_toggle.setStyleSheet(
            button_qss(dark, "quiet", selector="QToolButton", compact=True, radius=4)
            + "QToolButton { font-size:12px; padding:0 5px; }")
        for combo in (self.source_combo, self.target_combo, self.engine_combo):
            combo.set_popup_background(surface)
        self.copy_button.setIcon(clipboard_copy_icon(theme))
        self.copy_button.setIconSize(QSize(18, 18))

    def _appearance_manager(self):
        from window_appearance import install_window_appearance
        app = QApplication.instance()
        manager = getattr(app, '_dialog_appearance', None)
        if manager is None:
            config = self._current_config()
            manager = install_window_appearance(app, config.get('ui_scale_percent', DEFAULT_SCALE), self.theme)
        return manager

    def _refresh_scale_caption(self):
        self._reflow_editors()
        self._sync_result_layout()
        manager = getattr(QApplication.instance(), '_dialog_appearance', None)
        value = manager.window_percent(self) if manager else DEFAULT_SCALE
        if self.property('ui_effective_scale') is not None:
            value = round(float(self.property('ui_effective_scale')) * BASE_SCALE)
        blocker = QtCore.QSignalBlocker(self.scale_value)
        self.scale_value.setText(f'{value}%')
        del blocker
        self.scale_decrease.setEnabled(value > MIN_SCALE)
        maximum = self.property('ui_maximum_scale_percent')
        self.scale_increase.setEnabled(value < (maximum if maximum is not None else MAX_SCALE))

    def _commit_scale(self):
        if self._closed:
            return
        if QApplication.mouseButtons() != Qt.NoButton:
            self._scale_commit_timer.start(30)
            return
        try:
            value = int(self.scale_value.text().strip().rstrip('%'))
        except ValueError:
            self._refresh_scale_caption()
            return
        self._appearance_manager().set_window_percent(self, value, self.scale_value)

    def _step_scale(self, direction, anchor_widget=None):
        self._scale_commit_timer.stop()
        manager = self._appearance_manager()
        try:
            value = int(self.scale_value.text().strip().rstrip('%'))
        except ValueError:
            value = manager.window_percent(self)
        from ui_scaling import SCALE_STEP
        manager.set_window_percent(self, value + direction * SCALE_STEP, anchor_widget or self.scale_value)

    def _remember_language_pair(self):
        """Keep the pair selected here in sync with future app translations."""
        owner = self.parentWidget()
        remember = getattr(owner, "_remember_translation_result_pair", None)
        if callable(remember):
            try:
                remember(self.source_code, self.target_code, self.result_mode)
            except (RuntimeError, OSError, ValueError):
                logging.getLogger("clickntranslate.result").exception(
                    "Could not remember the translation-result language pair"
                )
        else:
            keys = HOTKEY_LANGUAGE_CONFIG_KEYS.get(self.result_mode)
            if self.result_mode == 'main':
                keys = ('main_translation_source_language', 'main_translation_target_language')
            if keys:
                from ocr import _write_ocr_config_updates
                _write_ocr_config_updates({keys[0]: self.source_code, keys[1]: self.target_code})

    def _center_on_parent(self):
        from ui_scaling import center_window
        self.ensurePolished()
        center_window(self, offset=self._stack_offset)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.pos().y() <= 78:
            self._drag_position = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_position is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_position)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_position = None
        super().mouseReleaseEvent(event)

class WelcomeLanguageCombo(DropDownCombo):
    ALIGN_POPUP_TO_TRAILING_EDGE = True

    def _paint_combo(self, painter, option):
        from icon_rendering import paint_icon
        option.subControls = QtWidgets.QStyle.SC_ComboBoxFrame
        painter.drawComplexControl(QtWidgets.QStyle.CC_ComboBox, option)
        scale = float(self.window().property('ui_effective_scale') or 1)
        icon_rect = QtWidgets.QStyle.alignedRect(self.layoutDirection(), Qt.AlignCenter,
                                                 option.iconSize * scale, self.rect())
        paint_icon(painter, option.currentIcon, icon_rect)


class WelcomeDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self._drag_position = None
        self._animations = []
        self.start_guide_requested = False
        self.lang = normalize_interface_language(
            parent.current_interface_language if hasattr(parent, 'current_interface_language') else 'ru'
        )
        self.setWindowTitle(welcome_text(self.lang)["window"])
        self.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        # Keep the compact width, but let wrapped copy use its real font height.
        self.setFixedWidth(560)
        self.setMinimumHeight(390)
        self.resize(560, 390)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.init_ui()
        controller = getattr(parent, '_ui_scale_controller', None)
        if controller is not None:
            controller.place_welcome(self)

    def open(self):
        if QApplication.platformName() == "cocoa":
            # QDialog.open() reparents the card as an attached Cocoa sheet.
            # The welcome card must keep its frame and be draggable to another display.
            self.setWindowModality(Qt.ApplicationModal)
            self.setResult(QDialog.Rejected)
            self.show()
        else:
            super().open()

    def init_ui(self):
        previous_checked = (self.checkbox.isChecked() if hasattr(self, 'checkbox') else
                            not getattr(self.parent, 'config', {}).get('show_update_info', True))
        self._stop_animations()
        self._clear_layout()
        text = welcome_text(self.lang)
        from interface_direction import apply_interface_direction
        apply_interface_direction(self.lang, self)
        from classic_style import classic_palette
        dark = is_dark_theme(getattr(self.parent, 'current_theme', DEFAULT_CONFIG['theme']))
        colors = classic_palette(dark, theme=getattr(self.parent, 'current_theme', DEFAULT_CONFIG['theme']))
        self.setWindowTitle(text["window"])
        self.setStyleSheet(f"""
            QDialog {{
                background: transparent;
            }}
            QFrame#welcomeCard {{
                background: {colors['background']};
                border: 1px solid {colors['border']};
                border-radius: 7px;
            }}
            QLabel {{
                color: {colors['text']};
                background: transparent;
                font-size: 14px;
                font-weight: 400;
            }}
            QLabel#welcomeLogo {{
                background: {colors['field']};
                color: {colors['accent_text']};
                border: 1px solid {colors['border']};
                border-radius: 5px;
                font-size: 14px;
                font-weight: 600;
            }}
            QLabel#welcomeEyebrow {{
                color: {colors['muted']};
                font-size: 12px;
                font-weight: 400;
            }}
            QLabel#welcomeTitle {{
                color: {colors['text']};
                font-size: 18px;
                font-weight: 600;
            }}
            QLabel#welcomeBody, QLabel#welcomeSupport {{
                color: {colors['text']};
                font-size: 14px;
                font-weight: 400;
            }}
            QLabel#welcomeFeature, QLabel#welcomeFeatureBullet {{
                color: {colors['text']};
                background: transparent;
                border: none;
                padding: 0;
                font-size: 14px;
                font-weight: 400;
            }}

            QCheckBox {{
                color: {colors['text']};
                font-size: 13px;
                spacing: 8px;
            }}
            QCheckBox::indicator {{
                width: 18px;
                height: 18px;
                border-radius: 4px;
                border: 1px solid {colors['border']};
                background: {colors['field']};
            }}
            QCheckBox::indicator:checked {{
                background: {colors['accent']};
                border: 1px solid {colors['accent']};
            }}
        """ + tooltip_stylesheet(dark) + standard_buttons(dark, compact=True))

        if self.layout() is None:
            self.main_layout = QVBoxLayout(self)
        else:
            self.main_layout = self.layout()
        self.main_layout.setContentsMargins(8, 8, 8, 8)
        self.main_layout.setSpacing(0)

        card = QFrame(self)
        card.setObjectName("welcomeCard")
        from rounded_windows import clip_rounded_window
        clip_rounded_window(self, card, 7)
        self.main_layout.addWidget(card)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)

        logo = QLabel("CT")
        logo.setObjectName("welcomeLogo")
        logo.setFixedSize(32, 32)
        logo.setAlignment(Qt.AlignCenter)
        top_row.addWidget(logo)

        app_name = QLabel("Click'n'Translate")
        app_name.setStyleSheet(f"font-size:16px; font-weight:600; color:{colors['text']};")
        top_row.addWidget(app_name)
        top_row.addStretch()

        self.flag_button = WelcomeLanguageCombo()
        self.flag_button.setObjectName("welcomeLang")
        for option in INTERFACE_LANGUAGE_OPTIONS:
            self.flag_button.addItem(load_icon(resource_path(option["icon"])), option["name"], option["code"])
        self.flag_button.setCurrentIndex(self.flag_button.findData(self.lang))
        self.flag_button.setIconSize(QSize(20, 20))
        self.flag_button.setFixedSize(36, 32)
        self.flag_button.setStyleSheet("QComboBox#welcomeLang { font-size:14px; }")
        self.flag_button.set_popup_background(colors['field'])
        self.flag_button.setAccessibleName(ui_text(self.lang, "choose_interface_language"))
        self.flag_button.setToolTip(tooltip_text(ui_text(self.lang, "choose_interface_language")))
        self.flag_button.currentIndexChanged.connect(lambda index: self.set_language(self.flag_button.itemData(index)))
        top_row.addWidget(self.flag_button)

        close_x = QPushButton("×")
        close_x.setObjectName("welcomeClose")
        close_x.setAccessibleName(ui_text(self.lang, "close"))
        close_x.setToolTip(tooltip_text(ui_text(self.lang, "close")))
        close_x.setFixedSize(32, 32)
        close_x.setStyleSheet(button_qss(dark, 'close', icon=True)
                             + "QPushButton { font-size:18px; font-weight:400; }")
        close_x.clicked.connect(self.skip_guide)
        top_row.addWidget(close_x)
        card_layout.addLayout(top_row)

        hero = QVBoxLayout()
        hero.setSpacing(6)
        title = QLabel(text["title"])
        title.setObjectName("welcomeTitle")
        title.setWordWrap(True)
        hero.addWidget(title)

        body = QLabel(text["body"])
        body.setObjectName("welcomeBody")
        body.setWordWrap(True)
        hero.addWidget(body)
        card_layout.addLayout(hero)

        features = QGridLayout()
        features.setContentsMargins(0, 0, 0, 0)
        features.setHorizontalSpacing(8)
        features.setVerticalSpacing(5)
        features.setColumnStretch(1, 1)
        self.feature_labels = []
        for row, point in enumerate(text['features']):
            bullet = QLabel('•')
            bullet.setObjectName('welcomeFeatureBullet')
            bullet.setAlignment(Qt.AlignLeading | Qt.AlignTop)
            label = QLabel(point)
            label.setObjectName('welcomeFeature')
            label.setTextFormat(Qt.PlainText)
            label.setAlignment(Qt.AlignLeading | Qt.AlignTop)
            label.setWordWrap(True)
            features.addWidget(bullet, row, 0, Qt.AlignTop)
            features.addWidget(label, row, 1)
            self.feature_labels.append(label)
        card_layout.addLayout(features)
        support = QLabel(text["support"])
        support.setObjectName("welcomeSupport")
        support.setWordWrap(True)
        card_layout.addWidget(support)
        card_layout.addStretch()

        from ui_details import WelcomeCheckBox, social_icon
        self.checkbox = WelcomeCheckBox(text["checkbox"])
        self.checkbox.setMinimumHeight(24)
        self.checkbox.setCursor(Qt.PointingHandCursor)
        self.checkbox.setChecked(previous_checked)
        card_layout.addWidget(self.checkbox)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.telegram_btn = QPushButton()
        self.telegram_btn.setObjectName("welcomeTelegram")
        self.telegram_btn.clicked.connect(self.open_telegram)
        self.github_btn = QPushButton()
        self.github_btn.setObjectName("welcomeGitHub")
        self.github_btn.clicked.connect(lambda: webbrowser.open("https://github.com/jabrailkhalil/clickntranslate"))
        for button, kind, label in ((self.telegram_btn, 'telegram', text['telegram']),
                                    (self.github_btn, 'github', text['github'])):
            button.setIcon(social_icon(kind, dark=None))
            button.setIconSize(QSize(20, 20))
            button.setFixedSize(32, 32)
            button.setAccessibleName(label)
            button.setToolTip(tooltip_text(label))
            button.setCursor(Qt.PointingHandCursor)
            button.setAutoDefault(False)
            button.setStyleSheet(button_qss(dark, 'quiet', icon=True))
            actions.addWidget(button)
        actions.addStretch()

        self.skip_btn = QPushButton(text["skip"])
        self.skip_btn.setObjectName("welcomeSkip")
        self.skip_btn.setStyleSheet(button_qss(dark, 'secondary', compact=True))
        self.skip_btn.setMinimumSize(104, 32)
        self.skip_btn.setCursor(Qt.PointingHandCursor)
        self.skip_btn.setAutoDefault(False)
        self.skip_btn.clicked.connect(self.skip_guide)
        actions.addWidget(self.skip_btn)

        self.guide_btn = QPushButton(text["guide"])
        self.guide_btn.setObjectName("welcomeStart")
        self.guide_btn.setMinimumHeight(32)
        self.guide_btn.clicked.connect(self.start_guide)
        actions.addWidget(self.guide_btn)
        card_layout.addLayout(actions)

        # The language control has a static accent, not a repeatedly rasterized
        # drop shadow. This welcome page has no animation timer.

        # Windows and Linux fonts have different line heights. Measure after
        # stylesheet polishing; a fixed-height card clipped Russian/German copy.
        # Repeat only when rebuilding the dialog (including language changes).
        card.ensurePolished()
        card.show()  # Rebuilt children must participate in height-for-width now.
        self.main_layout.invalidate()
        self.main_layout.activate()
        self.resize(self.width(), max(self.minimumHeight(),
                    self.main_layout.totalHeightForWidth(self.width())))

    def _pulse_flag_button(self):
        # Kept as a compatibility hook for older callers; deliberately static.
        if getattr(self, 'flag_button', None) is not None:
            self.flag_button.setGraphicsEffect(None)

    def _stop_animations(self):
        for animation in getattr(self, "_animations", []):
            try:
                animation.stop()
            except Exception:
                pass
        self._animations = []

    def _clear_layout(self):
        layout = self.layout()
        if layout is None:
            return
        while layout.count():
            self._delete_layout_item(layout.takeAt(0))

    def _delete_layout_item(self, item):
        widget = item.widget()
        if widget is not None:
            # Language changes rebuild the card inside a modal event loop.
            # Do not leave the old visible card intercepting pointer input
            # until Qt gets around to its DeferredDelete event.
            widget.hide()
            widget.deleteLater()
        child_layout = item.layout()
        if child_layout is not None:
            while child_layout.count():
                self._delete_layout_item(child_layout.takeAt(0))

    def open_telegram(self):
        webbrowser.open("https://t.me/jabrail_digital")

    def start_guide(self):
        self.start_guide_requested = True
        self.accept()

    def skip_guide(self):
        self.start_guide_requested = False
        self.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_position = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_position is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_position)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_position = None
        super().mouseReleaseEvent(event)

    def toggle_language(self):
        codes = [option["code"] for option in INTERFACE_LANGUAGE_OPTIONS]
        index = codes.index(self.lang) if self.lang in codes else 0
        self.set_language(codes[(index + 1) % len(codes)])

    def set_language(self, language_code):
        self.lang = normalize_interface_language(language_code)
        apply_language = getattr(self.parent, "set_interface_language", None)
        if callable(apply_language) and hasattr(self.parent, "source_lang"):
            # The same welcome card can be opened over an existing home page.
            # Relabel its controls and update RTL direction in that case.
            apply_language(self.lang)
        elif self.parent is not None:
            self.parent.current_interface_language = self.lang
            if callable(apply_language):
                # The first-run card precedes the home controls. Update the
                # application now so the new canvas inherits the right order.
                from interface_direction import apply_interface_direction
                apply_interface_direction(self.lang, self.parent, application=True)
            if hasattr(self.parent, "config"):
                self.parent.config["interface_language"] = self.lang
                follow_default_translation_language(self.parent.config, self.lang)
                if callable(getattr(self.parent, "save_config", None)):
                    try_save_preferences(self.parent, {"interface_language": self.lang}, keep_for_session=True)
        self.init_ui()

    def _save_choice(self, result):
        config = getattr(self.parent, "config", None)
        if not isinstance(config, dict):
            return
        # A first-run card and the later non-blocking announcement both write
        # the opt-out and the announcement ID together. Otherwise an Escape or
        # a window-manager close can cause an immediate repeat on next launch.
        announcement = getattr(self.parent, "_startup_news_dialog", None) is self
        changes = {"show_update_info": not self.checkbox.isChecked()}
        if announcement or result == QDialog.Accepted or self.checkbox.isChecked():
            changes.update(last_seen_startup_news_id=STARTUP_NEWS_ID,
                           last_seen_startup_news_version=APP_VERSION)
        # Both card variants offer the same explicit Skip and Start actions.
        # A skip must also retire an interrupted setup from a previous launch.
        if result == QDialog.Accepted:
            changes.update(first_run_guide_completed=not self.start_guide_requested,
                           first_run_guide_pending=self.start_guide_requested)
        if any(config.get(key) != value for key, value in changes.items()):
            if callable(getattr(self.parent, "save_config", None)):
                try_save_preferences(self.parent, changes, keep_for_session=True)
            else:
                config.update(changes)

    def done(self, result):
        self._stop_animations()
        controller = getattr(self.parent, '_ui_scale_controller', None)
        if controller is not None and self.isVisible():
            controller.continue_from_welcome(self)
        self._save_choice(result)
        super().done(result)

    def closeEvent(self, event):
        self._stop_animations()
        super().closeEvent(event)

class DocumentTranslationDialog(CenteredFramelessDialog):
    _document_loaded_signal = QtCore.pyqtSignal(int, object)
    _document_load_error_signal = QtCore.pyqtSignal(int, str)
    _document_error_signal = QtCore.pyqtSignal(str)
    _document_progress_signal = QtCore.pyqtSignal(int, int, str)
    _document_partial_signal = QtCore.pyqtSignal(str, int, int)
    _document_delta_signal = QtCore.pyqtSignal(str, int, int)
    _document_done_signal = QtCore.pyqtSignal(str, object)
    _document_translation_signal = QtCore.pyqtSignal(int, str, object)

    def __init__(self, parent_app, initial_path=None):
        super().__init__(parent_app, drag_height=64)
        self.parent_app = parent_app
        self.lang = getattr(parent_app, "current_interface_language", "en")
        from interface_direction import apply_interface_direction
        apply_interface_direction(self.lang, self)
        self.theme_name = getattr(parent_app, "current_theme", DEFAULT_CONFIG["theme"])
        self.current_document = None
        self.session_payload = None
        self.translated_text = ""
        self.translation_results = []
        self.translation_error_message_visible = False
        self.translation_running = False
        self._document_load_generation = 0
        self._document_loading = False
        self._initial_load_timer = None
        self._translation_cancel_event = None
        self._document_translation_generation = 0
        self._active_translation_source_text = ""
        self._document_result_settings = {}

        self._document_loaded_signal.connect(self._on_document_loaded)
        self._document_load_error_signal.connect(self._on_document_load_error)
        self._document_error_signal.connect(self._on_document_error)
        self._document_progress_signal.connect(self._on_translation_progress)
        self._document_partial_signal.connect(self._on_document_partial)
        self._document_delta_signal.connect(self._on_document_delta)
        self._document_done_signal.connect(self._on_translation_done)
        self._document_translation_signal.connect(self._deliver_document_translation)

        self.setWindowTitle(doc_text(self.lang, "title"))
        self.setObjectName("documentTranslationDialog")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumSize(980, 680)
        self.resize(1080, 700)
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._build_ui()
        self._apply_dialog_theme()
        self._apply_native_frame_theme()
        self._set_status(doc_text(self.lang, "no_file"))
        self._set_busy(False)
        if initial_path:
            self._initial_load_path = initial_path
            self._initial_load_generation = self._document_load_generation
            self._initial_load_timer = QTimer(self)
            self._initial_load_timer.setSingleShot(True)
            self._initial_load_timer.timeout.connect(self._start_initial_document_load)
            self._initial_load_timer.start(0)

    @QtCore.pyqtSlot()
    def _start_initial_document_load(self):
        if self._initial_load_generation == self._document_load_generation:
            self.load_file(self._initial_load_path)

    def showEvent(self, event):
        super().showEvent(event)
        self._apply_native_frame_theme()

    def _request_translation_cancel(self, *, retire=False):
        if self.translation_running:
            if self._translation_cancel_event is not None:
                self._translation_cancel_event.set()
            notify_activity(self.parent_app, 'idle', f'document:{id(self)}')
            if retire:
                # Dismissal ends this dialog's ownership immediately. A late
                # worker error must not reopen it or complete a reused dialog.
                self._document_translation_generation += 1
                self.translation_running = False
                self._translation_cancel_event = None
                self.translated_text = self.translated_view.toPlainText()
                self._set_busy(False)
                self._set_status(doc_text(self.lang, 'translation_canceled'))
            else:
                self.translate_file_button.setEnabled(False)
                self._set_status(doc_text(self.lang, 'canceling_translation'))

    def reject(self):
        self._invalidate_document_load()
        self._request_translation_cancel(retire=True)
        super().reject()

    def closeEvent(self, event):
        self._invalidate_document_load()
        self._request_translation_cancel(retire=True)
        super().closeEvent(event)

    def _build_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(8, 8, 8, 8)
        root_layout.setSpacing(0)

        self.window_frame = QFrame(self)
        self.window_frame.setObjectName("docWindowFrame")
        from rounded_windows import clip_rounded_window
        clip_rounded_window(self, self.window_frame, 7)
        self.window_frame.setAttribute(Qt.WA_StyledBackground, True)
        root_layout.addWidget(self.window_frame)

        layout = QVBoxLayout(self.window_frame)
        # Keep opaque child surfaces one physical pixel inside the frame. With
        # zero margins they could repaint over the outer border after a theme
        # or language switch.
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("docTopBar")
        header.setAttribute(Qt.WA_StyledBackground, True)
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(14, 10, 14, 12)
        header_layout.setSpacing(10)

        header_top = QHBoxLayout()
        header_top.setSpacing(12)
        self.doc_icon_label = QLabel()
        self.doc_icon_label.setObjectName("docHeaderIcon")
        self.doc_icon_label.setFixedSize(28, 28)
        self.doc_icon_label.setAlignment(Qt.AlignCenter)
        header_top.addWidget(self.doc_icon_label)

        self.header_title = QLabel(doc_text(self.lang, "title"))
        self.header_title.setObjectName("docTitle")
        header_top.addWidget(self.header_title, 1, Qt.AlignVCenter)

        self.status_pill = QLabel(doc_text(self.lang, "no_file"))
        self.status_pill.setObjectName("docStatusPill")
        self.status_pill.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.status_pill.setWordWrap(True)
        self.status_pill.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        self.doc_minimize_button = ScaledIconToolButton(self)
        self.doc_minimize_button.setObjectName("docWindowButton")
        self.doc_minimize_button.setText("−")
        self.doc_minimize_button.setToolTip(tooltip_text(ui_text(self.lang, "minimize")))
        self.doc_minimize_button.setAccessibleName(ui_text(self.lang, "minimize"))
        self.doc_minimize_button.setFixedSize(34, 32)
        self.doc_minimize_button.clicked.connect(self.showMinimized)
        header_top.addWidget(self.doc_minimize_button, alignment=Qt.AlignVCenter)

        self.doc_close_button = ScaledIconToolButton(self)
        self.doc_close_button.setObjectName("docWindowClose")
        self.doc_close_button.setText("×")
        self.doc_close_button.setToolTip(tooltip_text(ui_text(self.lang, "close")))
        self.doc_close_button.setAccessibleName(ui_text(self.lang, "close"))
        self.doc_close_button.setFixedSize(34, 32)
        self.doc_close_button.clicked.connect(self.close)
        header_top.addWidget(self.doc_close_button, alignment=Qt.AlignVCenter)
        header_layout.addLayout(header_top)

        control_row = QGridLayout()
        control_row.setSpacing(8)
        control_row.setColumnStretch(0, 2)
        control_row.setColumnStretch(2, 2)
        control_row.setColumnStretch(3, 1)
        self.source_field_label = QLabel(doc_text(self.lang, "source"))
        self.source_field_label.setObjectName("docFieldLabel")
        control_row.addWidget(self.source_field_label, 0, 0)
        self.source_combo = DropDownCombo()
        # Leave it empty until the provider is known. A provisional first
        # row would shadow the saved source when the form initially opens.
        self.source_combo.setMinimumWidth(150)
        control_row.addWidget(self.source_combo, 1, 0)

        self.language_arrow = LanguageSwapButton()
        self.language_arrow.setObjectName("docLanguageSwap")
        self.language_arrow.setFixedSize(34, 28)
        self.language_arrow.setAccessibleName(hotkey_language_text(self.lang, "swap"))
        self.language_arrow.setToolTip(
            tooltip_text(hotkey_language_text(self.lang, "swap"))
        )
        self.language_arrow.clicked.connect(self._swap_document_languages)
        control_row.addWidget(self.language_arrow, 1, 1, Qt.AlignVCenter)

        self.target_field_label = QLabel(doc_text(self.lang, "target"))
        self.target_field_label.setObjectName("docFieldLabel")
        control_row.addWidget(self.target_field_label, 0, 2)
        self.target_combo = DropDownCombo()
        self.target_combo.addItems(LANGUAGES[self.lang])
        target_code = str(
            get_cached_config().get("main_translation_target_language", "ru") or "ru"
        ).lower()
        target_widget = getattr(self.parent_app, "target_lang", None)
        if target_widget is not None:
            try:
                target_text = target_widget.currentText()
                target_index = self.target_combo.findText(target_text)
                if target_index >= 0:
                    target_code = language_code_from_name(target_text, self.lang)
            except RuntimeError:
                pass
        for target_index in range(self.target_combo.count()):
            if language_code_from_name(self.target_combo.itemText(target_index), self.lang) == target_code:
                self.target_combo.setCurrentIndex(target_index)
                break
        self.target_combo.setMinimumWidth(150)
        control_row.addWidget(self.target_combo, 1, 2)

        self.provider_field_label = QLabel(doc_text(self.lang, "provider"))
        self.provider_field_label.setObjectName("docFieldLabel")
        control_row.addWidget(self.provider_field_label, 0, 3)
        self.provider_combo = DropDownCombo()
        self.provider_combo.setMinimumWidth(170)
        self._populate_provider_combo()
        self.provider_combo.currentIndexChanged.connect(self._on_document_provider_changed)
        self.source_combo.currentIndexChanged.connect(self._on_document_source_changed)
        self.target_combo.currentIndexChanged.connect(self._update_document_swap_button)
        control_row.addWidget(self.provider_combo, 1, 3)
        header_layout.addLayout(control_row)
        layout.addWidget(header)

        actions_frame = QFrame()
        actions_frame.setObjectName("docToolBar")
        actions_frame.setAttribute(Qt.WA_StyledBackground, True)
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(14, 8, 14, 8)
        toolbar.setSpacing(8)
        self.attach_button = QPushButton(doc_text(self.lang, "attach_file"))
        self.attach_button.setObjectName("docButton")
        self.attach_button.clicked.connect(self.attach_file)
        toolbar.addWidget(self.attach_button)

        self.open_button = QPushButton(doc_text(self.lang, "open_session"))
        self.open_button.setObjectName("docButton")
        self.open_button.clicked.connect(self.open_session)
        toolbar.addWidget(self.open_button)

        toolbar.addStretch(1)
        self.remove_button = QPushButton(doc_text(self.lang, "remove_file"))
        self.remove_button.setObjectName("docDangerButton")
        self.remove_button.clicked.connect(self.remove_file)
        toolbar.addWidget(self.remove_button)

        actions_frame.setLayout(toolbar)
        layout.addWidget(actions_frame)

        footer = QFrame()
        footer.setObjectName("docFooter")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(14, 0, 14, 12)
        footer_layout.setSpacing(8)
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        action_row.addWidget(self.status_pill, 1)

        self.translate_selected_button = QPushButton(doc_text(self.lang, "translate_selected"))
        self.translate_selected_button.setObjectName("docButton")
        self.translate_selected_button.clicked.connect(self.translate_selected_text)
        action_row.addWidget(self.translate_selected_button)

        self.translate_file_button = QPushButton(doc_text(self.lang, "translate_file"))
        self.translate_file_button.setObjectName("docPrimaryButton")
        self.translate_file_button.clicked.connect(self.translate_file)
        action_row.addWidget(self.translate_file_button)

        self.save_button = QPushButton(doc_text(self.lang, "save_translation"))
        self.save_button.setObjectName("docButton")
        self.save_button.clicked.connect(self.save_translation)
        action_row.addWidget(self.save_button)

        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("docProgress")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(3)
        progress_policy = self.progress_bar.sizePolicy()
        progress_policy.setRetainSizeWhenHidden(True)
        self.progress_bar.setSizePolicy(progress_policy)
        footer_layout.addWidget(self.progress_bar)
        footer_layout.addLayout(action_row)

        content_frame = QFrame()
        content_frame.setObjectName("docContent")
        content_frame.setAttribute(Qt.WA_StyledBackground, True)
        content_layout = QVBoxLayout(content_frame)
        content_layout.setContentsMargins(14, 4, 14, 10)
        content_layout.setSpacing(0)
        splitter = QSplitter(Qt.Horizontal)
        self.document_splitter = splitter
        splitter.setObjectName("docSplitter")
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(14)
        splitter.addWidget(self._reader_column(doc_text(self.lang, "original"), True))
        splitter.addWidget(self._reader_column(doc_text(self.lang, "translated"), False))
        splitter.setSizes([490, 490])
        content_layout.addWidget(splitter, 1)
        layout.addWidget(content_frame, 1)
        layout.addWidget(footer)
        # Language/provider filtering also updates metadata and action state,
        # so run it only after both editor panes and every action button exist.
        self._refresh_document_provider_languages()

    def _reader_column(self, title, original):
        frame = QFrame()
        frame.setObjectName("docPane")
        frame.setAttribute(Qt.WA_StyledBackground, True)
        frame.setMinimumWidth(240)
        column = QVBoxLayout(frame)
        # One continuous outer border; the header/editor never paint over it.
        column.setContentsMargins(1, 1, 1, 1)
        column.setSpacing(0)

        header = QFrame()
        header.setObjectName("docPaneHeader")
        header.setAttribute(Qt.WA_StyledBackground, True)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(10, 8, 10, 4)
        header_layout.setSpacing(8)
        label = QLabel(title)
        label.setObjectName("docPaneTitle")
        header_layout.addWidget(label)
        header_layout.addStretch(1)
        column.addWidget(header)

        editor = QTextEdit()
        editor.setObjectName("docEditor")
        editor.setReadOnly(not original)
        editor.setLineWrapMode(QTextEdit.WidgetWidth)
        editor.setAcceptDrops(False)
        editor.setFrameShape(QFrame.NoFrame)
        if original:
            self.original_label = label
            self.original_view = editor
            editor.setPlaceholderText(self._document_hint())
            editor.textChanged.connect(self._on_original_text_changed)
            editor.selectionChanged.connect(self._sync_document_actions)
        else:
            self.translated_label = label
            self.translated_view = editor
        column.addWidget(editor, 1)
        return frame

    def _document_hint(self):
        hint = doc_text(self.lang, "drop_hint")
        # Qt 5 paints a QTextEdit placeholder using the application's
        # direction, which can still belong to the previous language.
        if self.layoutDirection() != QApplication.layoutDirection():
            return hint + ("\u200f" if self.isRightToLeft() else "\u200e")
        return hint

    def _apply_dialog_theme(self):
        is_dark = is_dark_theme(self.theme_name)
        from classic_style import classic_palette
        colors = classic_palette(is_dark, theme=self.theme_name)
        bg = top = colors['background']
        pane = editor = control = colors['field']
        control_hover = colors['hover']
        border = colors['border']
        soft_border = colors['soft_border']
        fg, muted = colors['text'], colors['muted']
        accent, accent_text = colors['accent'], '#eee7f5'
        if hasattr(self, "doc_icon_label"):
            self.doc_icon_label.setPixmap(document_translation_icon(self.theme_name).pixmap(24, 24))
        self.setStyleSheet(f"""
            QDialog#documentTranslationDialog {{
                background: transparent;
                color: {fg};
            }}
            {tooltip_stylesheet(is_dark)}
            QFrame#docWindowFrame {{
                background-color: {bg};
                border: 1px solid {border};
                border-radius: 7px;
            }}
            QLabel {{
                color: {fg};
                font-size: 13px;
            }}
            QFrame#docTopBar {{
                background-color: {top};
                border-bottom: 1px solid {soft_border};
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }}
            QFrame#docToolBar {{
                background: transparent;
                border: none;
            }}
            QFrame#docContent, QFrame#docFooter {{
                background: transparent;
                border: none;
            }}
            QFrame#docPane {{
                background-color: {editor};
                border: 1px solid {border};
                border-radius: 7px;
            }}
            QFrame#docPaneHeader {{
                background-color: {editor};
                border: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }}
            QLabel#docHeaderIcon {{
                background: transparent;
                border: none;
            }}
            QLabel#docTitle {{
                color: {fg};
                font-size: 16px;
                font-weight: 600;
            }}
            QLabel#docProvider {{
                color: {muted};
                font-size: 12px;
                font-weight: 600;
            }}
            QLabel#docStatusPill {{
                color: {muted};
                background: transparent;
                border: none;
                padding: 0;
                font-size: 12px;
                font-weight: 400;
            }}

            QLabel#docFieldLabel {{
                color: {fg};
                font-size: 14px;
                font-weight: 400;
            }}
            QLabel#docPaneTitle {{
                color: {fg};
                font-size: 14px;
                font-weight: 400;
            }}

            QPushButton {{ min-height: 28px; }}

            QComboBox {{
                background-color: {control};
                color: {fg};
                border: 1px solid {border};
                border-radius: 7px;
                padding: 0 27px 0 9px;
                min-height: 0;
                font-size: 14px;
                font-weight: 400;
            }}
            QComboBox::drop-down {{ border: none; background: transparent; width: 22px; }}
            QComboBox:hover {{
                border-color: {accent};
            }}
            QComboBox QAbstractItemView {{
                background-color: {pane};
                color: {fg};
                border: 1px solid {border};
                selection-background-color: {control_hover};
            }}
            QTextEdit#docEditor {{
                background-color: {editor};
                color: {fg};
                border: none;
                border-radius: 0;
                border-bottom-left-radius: 7px;
                border-bottom-right-radius: 7px;
                padding: 10px;
                font-size: 14px;
                font-weight: 400;
                selection-background-color: {accent};
                selection-color: {accent_text};
            }}
            QTextEdit#docEditor:focus {{
                border: none;
            }}
            QProgressBar#docProgress {{
                background-color: {control};
                border: none;
                border-radius: 0;
                max-height: 3px;
                text-align: center;
            }}
            QProgressBar#docProgress::chunk {{
                background-color: {accent};
                border-radius: 0;
            }}
            QSplitter#docSplitter {{ background: transparent; border: none; }}
            QSplitter#docSplitter::handle:horizontal {{
                background: transparent;
                width: 14px;
            }}
        """ + standard_buttons(is_dark, compact=True))

        for combo in (self.source_combo, self.target_combo, self.provider_combo):
            combo.setFixedHeight(28)
            combo.setMaxVisibleItems(9)
            combo.set_popup_background(pane)
        for editor_widget in (self.original_view, self.translated_view):
            palette = editor_widget.palette()
            palette.setColor(QtGui.QPalette.PlaceholderText, QColor(muted))
            editor_widget.setPalette(palette)

    def _apply_native_frame_theme(self):
        apply_windows_dark_frame(self, is_dark_theme(self.theme_name))

    def refresh_theme(self, theme_name):
        self.setUpdatesEnabled(False)
        try:
            self.theme_name = theme_name
            self._apply_dialog_theme()
            self._apply_native_frame_theme()
            # A cached document window may have spent the theme switch hidden.
            # Force Qt to discard the old dark backing stores before it is
            # shown again, otherwise several large frames keep their old fill
            # until the user resizes or interacts with the window.
            for widget in (self, *self.findChildren(QWidget)):
                style = widget.style()
                if style is not None:
                    style.unpolish(widget)
                    style.polish(widget)
                widget.updateGeometry()
                widget.update()
        finally:
            self.setUpdatesEnabled(True)
        self.update()

    def refresh_language(self, language_code):
        old_lang = self.lang
        self.lang = normalize_interface_language(language_code)
        from interface_direction import apply_interface_direction
        apply_interface_direction(self.lang, self)

        self.setWindowTitle(doc_text(self.lang, "title"))
        self.header_title.setText(doc_text(self.lang, "title"))
        self.doc_minimize_button.setToolTip(tooltip_text(ui_text(self.lang, "minimize")))
        self.doc_minimize_button.setAccessibleName(ui_text(self.lang, "minimize"))
        self.doc_close_button.setToolTip(tooltip_text(ui_text(self.lang, "close")))
        self.doc_close_button.setAccessibleName(ui_text(self.lang, "close"))
        self.language_arrow.setAccessibleName(hotkey_language_text(self.lang, "swap"))
        self.language_arrow.setToolTip(tooltip_text(hotkey_language_text(self.lang, "swap")))
        self.attach_button.setText(doc_text(self.lang, "attach_file"))
        self._sync_document_actions()
        self.translate_file_button.setText(doc_text(self.lang, "cancel_translation" if self.translation_running else "translate_file"))
        self.translate_selected_button.setText(doc_text(self.lang, "translate_selected"))
        self.save_button.setText(doc_text(self.lang, "save_translation"))
        self.open_button.setText(doc_text(self.lang, "open_session"))
        self.source_field_label.setText(doc_text(self.lang, "source"))
        self.target_field_label.setText(doc_text(self.lang, "target"))
        self.original_label.setText(doc_text(self.lang, "original"))
        self.translated_label.setText(doc_text(self.lang, "translated"))
        self.original_view.setPlaceholderText(self._document_hint())

        self.provider_field_label.setText(doc_text(self.lang, "provider"))
        provider_engine = self._provider_engine()
        self._populate_provider_combo(provider_engine)
        self._refresh_document_provider_languages()
        if self.translation_running:
            canceling = self._translation_cancel_event is not None and self._translation_cancel_event.is_set()
            self.current_status = doc_text(self.lang, "canceling_translation" if canceling else "translating")
        elif self._document_loading:
            self.current_status = doc_text(self.lang, 'loading')
        else:
            for key in ('no_file', 'loaded', 'session_loaded', 'done', 'translation_canceled',
                        'provider_unavailable_title', 'translate_failed', 'saved'):
                previous = doc_text(old_lang, key)
                if self.current_status == previous or self.current_status.startswith(previous + ': '):
                    self.current_status = doc_text(self.lang, key) + self.current_status[len(previous):]
                    break
        self._set_status(self.current_status)
        # Relanguaging changes several complex controls in place. Re-polish the
        # complete dialog afterwards so their pane/window borders cannot keep
        # a partially invalidated stylesheet state.
        self.refresh_theme(self.theme_name)

    def _on_original_text_changed(self):
        if self._document_loading or (self._initial_load_timer is not None and self._initial_load_timer.isActive()):
            # A new draft supersedes a parser result still on its way back.
            self._invalidate_document_load()
        # Results belong to the source revision submitted to the worker. A
        # new draft may be edited immediately, but queued events from that
        # worker must never attach its old translation to the new source.
        self._document_translation_generation += 1
        if self._translation_cancel_event is not None:
            self._translation_cancel_event.set()
            self._translation_cancel_event = None
        if self.translation_running:
            notify_activity(self.parent_app, 'idle', f'document:{id(self)}')
        self.translation_running = False
        self.translated_text = ""
        self.translation_results = []
        self.translation_error_message_visible = False
        self.translated_view.clear()
        self.progress_bar.setValue(0)
        if self.original_view.toPlainText().strip():
            self._set_status(doc_text(self.lang, "loaded"))
        else:
            self._set_status(doc_text(self.lang, "no_file"))
        self._set_busy(False)

    def attach_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            doc_text(self.lang, "attach_file"),
            "",
            document_file_filter(self.lang),
        )
        if path:
            self.load_file(path)

    def load_file(self, path):
        if self.translation_running:
            return
        generation = self._invalidate_document_load()
        self._document_loading = True
        # Parsing is provisional. Keep the current draft/session and result
        # until a matching successful completion can replace them together.
        # A failed, dismissed or superseded attachment must not erase work.
        self.progress_bar.setRange(0, 0)
        self._set_status(doc_text(self.lang, "loading"))
        self._set_busy(True, loading=True)

        def worker():
            try:
                document = parse_document(path)
            except Exception as exc:
                try:
                    self._document_load_error_signal.emit(generation, str(exc))
                except RuntimeError:
                    pass  # The owning dialog may have been destroyed.
            else:
                try:
                    self._document_loaded_signal.emit(generation, document)
                except RuntimeError:
                    pass

        try:
            threading.Thread(target=worker, daemon=True).start()
        except Exception as exc:
            self._on_document_load_error(generation, str(exc))

    def _invalidate_document_load(self):
        self._document_load_generation += 1
        if self._initial_load_timer is not None:
            self._initial_load_timer.stop()
        was_loading, self._document_loading = self._document_loading, False
        if was_loading:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self._set_busy(False)
            self._set_status(doc_text(self.lang, 'loaded' if self.original_view.toPlainText().strip() else 'no_file'))
        return self._document_load_generation

    @QtCore.pyqtSlot(int, object)
    def _on_document_loaded(self, generation, document):
        if generation != self._document_load_generation or not self._document_loading:
            return
        self._document_loading = False
        self.current_document = document
        self.session_payload = None
        self.translated_text = ""
        self.translation_results = []
        self.translation_error_message_visible = False
        self.original_view.blockSignals(True)
        self.original_view.setPlainText(document.text)
        self.original_view.blockSignals(False)
        self.translated_view.clear()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_busy(False)
        self._set_status(doc_text(self.lang, "loaded"))

    @QtCore.pyqtSlot(int, str)
    def _on_document_load_error(self, generation, message):
        if generation != self._document_load_generation or not self._document_loading:
            return
        self._document_loading = False
        self._on_document_error(message)

    def _on_document_error(self, message):
        if (self.translation_running and self._translation_cancel_event is not None
                and self._translation_cancel_event.is_set()):
            self._on_translation_done(self.translated_view.toPlainText(), self.translation_results)
            return
        from document_messages import localized_document_error
        message = localized_document_error(message, self.lang)
        if self.translation_running:
            # The provider may fail after delivering several completed chunks.
            self.translated_text = self.translated_view.toPlainText()
            notify_activity(self.parent_app, 'error', f'document:{id(self)}')
        self.translation_running = False
        self._translation_cancel_event = None
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_busy(False)
        self.status_pill.setTextFormat(Qt.PlainText)
        self._set_status(message)
        # File names and library diagnostics are data, never rich-text markup.
        from html import escape
        QMessageBox.warning(self, doc_text(self.lang, "error"),
                            '<qt>' + escape(message).replace('\n', '<br>') + '</qt>')

    def remove_file(self):
        if self.translation_running:
            return
        self._invalidate_document_load()
        self.current_document = None
        self.session_payload = None
        self.translated_text = ""
        self.translation_results = []
        self.translation_error_message_visible = False
        self.original_view.blockSignals(True)
        self.original_view.clear()
        self.original_view.blockSignals(False)
        self.translated_view.clear()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_status(doc_text(self.lang, "no_file"))
        self._set_busy(False)

    def translate_file(self):
        if self.translation_running:
            self._request_translation_cancel()
            return
        if not self.current_document and not self.original_view.toPlainText().strip():
            QMessageBox.information(self, doc_text(self.lang, "title"), doc_text(self.lang, "no_file"))
            return
        self._start_translation(self.original_view.toPlainText())

    def translate_selected_text(self):
        selected = self.original_view.textCursor().selectedText().replace("\u2029", "\n").strip()
        if not selected:
            QMessageBox.information(self, doc_text(self.lang, "title"), doc_text(self.lang, "no_selection"))
            return
        self._start_translation(selected)

    def _provider_context(self):
        from PyQt5 import sip
        if sip.isdeleted(self) or getattr(self.parent_app, "force_quit", False):
            return None
        return (self._document_load_generation, self._document_translation_generation,
                self._document_translation_settings())

    def _provider_supported(self):
        engine = self._provider_engine()
        return any(key == engine for key, _name, _kind in TRANSLATION_PROVIDER_OPTIONS)

    def _start_translation(self, text):
        text = str(text or "").strip()
        if not text or self.translation_running or self._document_loading or not self._provider_supported():
            return
        engine = self._provider_engine()
        source = self._source_code()
        target = self.target_combo.currentData() or get_cached_config().get('main_translation_target_language', 'ru')
        context = self._provider_context()
        if context is None:
            return
        chosen = _resolve_translation_provider(self, engine, source, target, self.lang)
        if not chosen or context != self._provider_context():
            return
        if chosen != engine:
            self._populate_provider_combo(chosen)
            self._refresh_document_provider_languages()
        self.translation_running = True
        notify_activity(self.parent_app, 'busy', f'document:{id(self)}')
        self._translation_cancel_event = threading.Event()
        cancel_event = self._translation_cancel_event
        self._document_translation_generation += 1
        generation = self._document_translation_generation
        self.translated_text = ""
        self.translation_results = []
        self.translation_error_message_visible = False
        self.translated_view.clear()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_busy(True)
        self._set_status('')

        settings = self._document_translation_settings()
        self._document_result_settings = settings
        self._active_translation_source_text = text
        interface_language = self.lang

        def emit(kind, *values):
            try:
                self._document_translation_signal.emit(generation, kind, values)
            except RuntimeError:
                pass  # The owning dialog may have been destroyed.

        def progress(done, total, message):
            emit('progress', int(done), int(total), str(message))

        def worker():
            try:
                translated, results = translate_document_text(
                    text,
                    settings['source_language'],
                    settings['target_language'],
                    provider_engine=settings['provider_engine'],
                    progress_callback=progress,
                    cancel_event=cancel_event,
                    delta_callback=lambda *values: emit('delta', *values),
                    interface_language=interface_language,
                )
                emit('done', translated, results)
            except Exception as exc:
                emit('error', str(exc))

        try:
            threading.Thread(target=worker, daemon=True).start()
        except Exception as exc:
            emit('error', str(exc))

    @QtCore.pyqtSlot(int, str, object)
    def _deliver_document_translation(self, generation, kind, values):
        if generation != self._document_translation_generation or not self.translation_running:
            return
        handler = {'progress': self._on_translation_progress,
                   'delta': self._on_document_delta,
                   'done': self._on_translation_done,
                   'error': self._on_document_error}.get(kind)
        if handler is not None:
            handler(*values)

    def _on_document_delta(self, text, done, total):
        if not self.translation_running or (self._translation_cancel_event is not None
                                            and self._translation_cancel_event.is_set()):
            return
        # A delta contains only new completed chunks. Never read/copy the
        # entire growing document just to append its next part.
        editor = self.translated_view
        scroll = editor.verticalScrollBar()
        position, following_end = scroll.value(), scroll.value() >= scroll.maximum() - 2
        with QtCore.QSignalBlocker(editor):
            cursor = QtGui.QTextCursor(editor.document())
            cursor.movePosition(QtGui.QTextCursor.End)
            cursor.insertText(text)
        scroll.setValue(scroll.maximum() if following_end else position)

    def _on_document_partial(self, text, done, total):
        if not self.translation_running or (self._translation_cancel_event is not None
                                            and self._translation_cancel_event.is_set()):
            return
        self.translated_text = text
        _update_translation_editor(self.translated_view, text, reset=done == 1)

    def _on_translation_progress(self, done, total, message):
        if self._translation_cancel_event is not None and self._translation_cancel_event.is_set():
            return
        if total:
            percent = completion_percent(done, total)
            self.progress_bar.setValue(percent)
            self._set_status(_translation_progress_message(doc_text(self.lang, 'translating'), done, total))
        else:
            self.progress_bar.setValue(0)
            self._set_status(message)

    def _on_translation_done(self, translated, results):
        canceled = self._translation_cancel_event is not None and self._translation_cancel_event.is_set()
        self._translation_cancel_event = None
        self.translation_running = False
        self.translation_results = list(results or [])
        friendly_failure = self._friendly_provider_failure_text(self.translation_results)
        self.translation_error_message_visible = bool(friendly_failure)
        self.translated_text = friendly_failure or (translated or "")
        _update_translation_editor(self.translated_view, self.translated_text)
        self.progress_bar.setRange(0, 100)
        if not canceled:
            self.progress_bar.setValue(100)
        self._set_busy(False)
        failed = sum(1 for result in self.translation_results if getattr(result, "error", ""))
        notify_activity(self.parent_app, 'idle' if canceled else 'error' if failed or friendly_failure else 'success',
                        f'document:{id(self)}')
        if canceled:
            self._set_status(doc_text(self.lang, 'translation_canceled'))
        elif friendly_failure:
            self._set_status(doc_text(self.lang, "provider_unavailable_title"))
        elif failed:
            self._set_status(f"{doc_text(self.lang, 'translate_failed')}: {failed}")
        else:
            self._set_status(doc_text(self.lang, "done"))
            if self.translated_text:
                save_translation_history(
                    self._active_translation_source_text,
                    self.translated_text,
                    self._document_result_settings.get('target_language', ''),
                )

    def _friendly_provider_failure_text(self, results):
        results = list(results or [])
        if not results:
            return ""
        failed_results = [result for result in results if getattr(result, "error", "")]
        if not failed_results or len(failed_results) != len(results):
            return ""

        engine = self._provider_engine()
        provider_name = self._provider_name()
        first_error = str(getattr(failed_results[0], "error", "") or "").strip()
        error_lower = first_error.lower()

        if engine == "argos" or "argos offline translation package" in error_lower:
            advice_key = "provider_unavailable_argos"
        elif engine == "hymt" or "hy-mt" in error_lower or "hymt" in error_lower:
            advice_key = "provider_unavailable_hymt"
        elif engine in {"google", "mymemory", "lingva", "libretranslate"}:
            advice_key = "provider_unavailable_online"
        else:
            advice_key = "provider_unavailable_generic"

        return (
            f"{doc_text(self.lang, 'provider_unavailable_title')}: {provider_name}\n\n"
            f"{doc_text(self.lang, advice_key)}\n\n"
            f"{doc_text(self.lang, 'technical_error')}:\n{first_error}"
        ).strip()

    def save_translation(self):
        if self.translation_error_message_visible:
            QMessageBox.information(self, doc_text(self.lang, "title"), doc_text(self.lang, "provider_unavailable_title"))
            return
        if not self.translated_text.strip():
            QMessageBox.information(self, doc_text(self.lang, "title"), doc_text(self.lang, "no_translation"))
            return
        session_error = None
        try:
            paths = default_output_paths(self._data_dir(), self._source_file_name())
            suggested = paths["txt"]
        except OSError as exc:
            paths = None
            session_error = exc
            suggested = os.path.splitext(os.path.basename(self._source_file_name()))[0] + '.txt'
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            doc_text(self.lang, "save_translation"),
            suggested,
            translation_save_filter(self.lang),
        )
        if not path:
            return

        selected_filter = selected_filter or ""
        root, ext = os.path.splitext(path)
        if selected_filter.startswith(doc_text(self.lang, "markdown_file_filter")) and not ext:
            path = root + ".md"
        elif selected_filter.startswith(doc_text(self.lang, "session_file_filter")) and not ext:
            path = root + ".json"
        elif not ext:
            path = root + ".txt"

        session_file = path.lower().endswith('.json')
        try:
            if session_file:
                save_session(path, self._session_payload())
            else:
                save_text(path, self.translated_text)
        except (OSError, ValueError, TypeError) as exc:
            QMessageBox.warning(self, doc_text(self.lang, "error"), str(exc))
            return
        saved = f"{doc_text(self.lang, 'saved')}: {path}"
        self._set_status(saved)
        if session_file:
            return
        if paths is not None:
            try:
                save_session(paths["session"], self._session_payload(), unique=True)
            except (OSError, ValueError, TypeError) as exc:
                session_error = exc
        if session_error is not None:
            QMessageBox.warning(self, doc_text(self.lang, "error"),
                                f"{saved}\n\n{doc_text(self.lang, 'session_file_filter')}: {session_error}")

    def open_session(self):
        try:
            root = translations_dir(self._data_dir())
        except OSError:
            root = ''
        path, _ = QFileDialog.getOpenFileName(
            self,
            doc_text(self.lang, "open_session"),
            root,
            translation_session_filter(self.lang),
        )
        if not path:
            return
        try:
            payload = load_session(path)
        except Exception as exc:
            QMessageBox.warning(self, doc_text(self.lang, "error"), str(exc))
            return
        self._invalidate_document_load()
        self.current_document = None
        self.session_payload = payload
        self.translated_text = payload.get("translated_text", "")
        self.translation_results = [
            TranslationChunkResult(chunk['index'], chunk['source_text'], chunk['translated_text'], chunk.get('error', ''))
            for chunk in payload.get('chunks', [])
        ]
        self.translation_error_message_visible = False
        self.original_view.blockSignals(True)
        self.original_view.setPlainText(payload.get("original_text", ""))
        self.original_view.blockSignals(False)
        self.translated_view.setPlainText(self.translated_text)
        from provider_catalog import provider_id
        # Older sessions stored the provider label, including aliases such
        # as Hy-MT and Claude. Never turn a local choice into Google.
        engine = provider_id(payload.get("provider_engine")) or provider_id(payload.get("provider"))
        if engine:
            payload["provider_engine"] = engine
            self._populate_provider_combo(engine)
        self._refresh_document_provider_languages()
        source_index = self.source_combo.findData(payload.get('source_language'))
        if source_index >= 0:
            self.source_combo.setCurrentIndex(source_index)
        target_index = self.target_combo.findData(payload.get('target_language'))
        if target_index >= 0:
            self.target_combo.setCurrentIndex(target_index)
        self._document_result_settings = {
            field: payload.get(field) or value for field, value in self._document_translation_settings().items()
        }
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100 if self.translated_text else 0)
        self._set_status(doc_text(self.lang, "session_loaded" if self._provider_supported()
                                  else "provider_unavailable_title"))
        self._set_busy(False)

    def _source_code(self):
        data = self.source_combo.currentData()
        if data == "auto" or self.source_combo.currentText() == doc_text(self.lang, "auto_detect"):
            return "auto"
        if data and get_language(str(data)) is not None:
            return str(data)
        return language_code_from_name(self.source_combo.currentText(), self.lang)

    def _populate_provider_combo(self, selected_engine=None):
        from provider_catalog import provider_id
        selected_engine = provider_id(selected_engine or get_cached_config().get("translator_engine", "Google"))
        available_engines = {
            engine
            for engine, _name, kind in TRANSLATION_PROVIDER_OPTIONS
            if kind == "online"
        }
        from api_providers import configured_engines
        available_engines.update(configured_engines(get_cached_config()))
        # Keep an explicitly selected offline engine even when its package was
        # removed. Reopening a local session must never select an online engine.
        if selected_engine in {engine for engine, _name, _kind in TRANSLATION_PROVIDER_OPTIONS}:
            available_engines.add(selected_engine)
        try:
            if translater.argos_installed_translation_pairs_fast():
                available_engines.add("argos")
        except Exception:
            pass
        try:
            if translater.hymt_installed():
                available_engines.add("hymt")
        except Exception:
            pass

        self.provider_combo.blockSignals(True)
        self.provider_combo.clear()
        groups = PROVIDER_GROUP_TEXT.get(self.lang, PROVIDER_GROUP_TEXT["en"])
        visible_groups = []
        for kind in ("online", "offline", "api"):
            options = [
                option
                for option in TRANSLATION_PROVIDER_OPTIONS
                if option[2] == kind and option[0] in available_engines
            ]
            if not options:
                continue
            visible_groups.append(kind)
            self.provider_combo.addItem(f"  {groups.get(kind, 'API')}", None)
            self.provider_combo.set_group_header(self.provider_combo.count() - 1)
            for engine, _name, _kind in options:
                self.provider_combo.addItem(provider_display_name(engine, self.lang), engine)

        from provider_categories import configure_categories
        configure_categories(self.provider_combo, groups, visible_groups)

        selected_index = self.provider_combo.findData(selected_engine)
        if selected_index < 0:
            # Keep the session usable for reading and export. A provider
            # unknown to this build needs an explicit replacement.
            label = self.provider_combo.fontMetrics().elidedText(
                " ".join(selected_engine[:128].split()), Qt.ElideRight, 130)
            self.provider_combo.addItem(label, selected_engine)
            selected_index = self.provider_combo.count() - 1
        self.provider_combo.setCurrentIndex(selected_index)
        self.provider_combo.blockSignals(False)
        self._previous_document_provider = self._provider_engine()

    def _provider_engine(self):
        if hasattr(self, "provider_combo"):
            engine = self.provider_combo.currentData()
            if engine:
                return str(engine).lower()
        return str(get_cached_config().get("translator_engine", "Google")).lower()

    def _document_translation_pairs(self):
        if self._provider_engine() == "argos":
            try:
                installed = translater.argos_installed_translation_pairs_fast()
            except Exception:
                installed = set()
            app_codes = {language.code for language in APP_LANGUAGES}
            return {
                (source, target)
                for source, target in installed
                if source != target and source in app_codes and target in app_codes
            }
        return {
            (source.code, target.code)
            for source in APP_LANGUAGES
            for target in APP_LANGUAGES
            if source.code != target.code
        }

    def _refresh_document_provider_languages(self):
        configured_source = str(
            get_cached_config().get("main_translation_source_language", "en") or "en"
        )
        previous_source = (
            self._source_code() if self.source_combo.count() else configured_source
        )
        if previous_source == "auto" and not supports_auto_source(self._provider_engine()):
            previous_source = configured_source
        previous_target = (
            self.target_combo.currentData() or language_code_from_name(self.target_combo.currentText(), self.lang)
            if self.target_combo.count() else
            str(get_cached_config().get("main_translation_target_language", "ru") or "ru")
        )
        pairs = self._document_translation_pairs()
        argos = self._provider_engine() == "argos"
        selectable = pairs
        session = self.session_payload or {}
        if argos and session.get("provider_engine") == "argos":
            # A package may have been removed since the session was saved.
            # Preserve the requested route for the recovery prompt, without
            # pretending that package is installed for other actions.
            saved_source = get_language(session.get("source_language"))
            saved_target = get_language(session.get("target_language"))
            if saved_source and saved_target and saved_source != saved_target:
                selectable = pairs | {(saved_source.code, saved_target.code)}
        available_sources = {source for source, _ in selectable}
        source_codes = [language.code for language in APP_LANGUAGES if language.code in available_sources]
        if supports_auto_source(self._provider_engine()):
            source_codes.insert(0, 'auto')

        self.source_combo.blockSignals(True)
        self.target_combo.blockSignals(True)
        try:
            self.source_combo.clear()
            for code in source_codes:
                self.source_combo.addItem(language_display_name(code, self.lang), code)
            _apply_language_flags(self.source_combo, self.lang)
            if previous_source in source_codes:
                source_code = previous_source
            elif configured_source in source_codes:
                source_code = configured_source
            else:
                source_code = source_codes[0] if source_codes else ""
            source_index = self.source_combo.findData(source_code)
            if source_index >= 0:
                self.source_combo.setCurrentIndex(source_index)
            if source_code and previous_target == source_code:
                previous_target = default_target_for_source(
                    source_code, previous_target, previous_source=self.source_combo.property("previousSource"))
            self.source_combo.setProperty("previousSource", source_code)

            if argos:
                target_codes = [
                    language.code
                    for language in APP_LANGUAGES
                    if (source_code, language.code) in selectable
                ]
            else:
                target_codes = [
                    language.code
                    for language in APP_LANGUAGES
                    if language.code != source_code
                ]
            self.target_combo.clear()
            for code in target_codes:
                self.target_combo.addItem(language_display_name(code, self.lang), code)
            _apply_language_flags(self.target_combo, self.lang)
            if previous_target not in target_codes and target_codes:
                previous_target = target_codes[0]
            target_index = self.target_combo.findData(previous_target)
            if target_index >= 0:
                self.target_combo.setCurrentIndex(target_index)
        finally:
            self.source_combo.blockSignals(False)
            self.target_combo.blockSignals(False)

        supported = self._provider_supported()
        self.provider_combo.setToolTip(tooltip_text(
            provider_display_name(self._provider_engine(), self.lang, include_kind=True) if supported
            else doc_text(self.lang, "provider_unavailable_generic")))
        if hasattr(self, 'original_view'):
            self._sync_document_actions()
        self._update_document_swap_button(pairs=pairs)

    def _on_document_provider_changed(self):
        engine = self._provider_engine()
        source = self.source_combo.currentData() or get_cached_config().get('main_translation_source_language', 'en')
        target = self.target_combo.currentData() or get_cached_config().get('main_translation_target_language', 'ru')
        context = self._provider_context()
        if context is None:
            return
        chosen = _resolve_translation_provider(self, engine, source, target, self.lang)
        after = self._provider_context()
        if after is None or self._provider_engine() != engine:
            return
        if not chosen or after != context:
            chosen = getattr(self, '_previous_document_provider', engine)
        chosen_index = self.provider_combo.findData(chosen)
        if chosen_index < 0:
            # The recovery dialog can see a newly installed engine which was
            # not listed when this document opened. Index -1 means no provider.
            self._populate_provider_combo(chosen)
        else:
            with QtCore.QSignalBlocker(self.provider_combo):
                self.provider_combo.setCurrentIndex(chosen_index)
        self._previous_document_provider = chosen
        self._refresh_document_provider_languages()
        if (self.session_payload and self._provider_supported() and not self.translation_error_message_visible
                and self.current_status == doc_text(self.lang, "provider_unavailable_title")):
            self._set_status(doc_text(self.lang, "session_loaded"))

    def _on_document_source_changed(self):
        self._refresh_document_provider_languages()

    def _update_document_swap_button(self, *_args, pairs=None):
        button = getattr(self, "language_arrow", None)
        if not isinstance(button, QToolButton):
            return
        source = self.source_combo.currentData()
        target = self.target_combo.currentData()
        if self.translation_running or self._document_loading or not source or not target:
            button.setEnabled(False)
            return
        if pairs is None:
            pairs = self._document_translation_pairs()
        button.setEnabled((str(target), str(source)) in pairs)

    def _swap_document_languages(self):
        if self.translation_running or self._document_loading:
            return
        source = self.source_combo.currentData()
        target = self.target_combo.currentData()
        if not source or not target:
            return
        if (str(target), str(source)) not in self._document_translation_pairs():
            self._update_document_swap_button()
            return
        self.source_combo.blockSignals(True)
        try:
            self.source_combo.setCurrentIndex(self.source_combo.findData(target))
        finally:
            self.source_combo.blockSignals(False)
        self._refresh_document_provider_languages()
        target_index = self.target_combo.findData(source)
        if target_index >= 0:
            self.target_combo.setCurrentIndex(target_index)
        remember = getattr(self.parent_app, "_remember_translation_result_pair", None)
        if callable(remember):
            remember(str(target), str(source), "main")
        self._update_document_swap_button()

    def _provider_name(self):
        return provider_display_name(self._provider_engine(), self.lang)

    def _data_dir(self):
        return os.path.dirname(get_data_file("config.json"))

    def _source_file_name(self):
        if self.current_document:
            return self.current_document.file_name
        if self.session_payload:
            return self.session_payload.get("source_file_name") or "translation"
        return "translation"

    def _document_translation_settings(self):
        return {'source_language': self._source_code(), 'target_language': self.target_combo.currentData() or '',
                'provider_engine': self._provider_engine()}

    def _session_payload(self):
        # The controls may already describe the next translation.
        settings = self._document_result_settings if self.translated_text or self.translation_running else {}
        settings = settings or self._document_translation_settings()
        document = self.current_document
        return {
            "source_file_name": self._source_file_name(),
            "source_path": document.path if document else self.session_payload.get("source_path", "") if self.session_payload else "",
            "source_size": document.size_bytes if document else self.session_payload.get("source_size", 0) if self.session_payload else 0,
            "detected_language": document.detected_language if document else self.session_payload.get("detected_language", "") if self.session_payload else "",
            **settings,
            "provider": provider_display_name(settings['provider_engine'], self.lang),
            "original_text": self.original_view.toPlainText(),
            "translated_text": (self.translated_view.toPlainText()
                                if self.translation_running else self.translated_text),
            "chunks": [
                {
                    "index": result.index,
                    "source_text": result.source_text,
                    "translated_text": result.translated_text,
                    "error": result.error,
                }
                for result in self.translation_results
            ],
        }

    def _set_status(self, status):
        self.current_status = str(status)
        if hasattr(self, "status_pill"):
            self.status_pill.setText(self.current_status)
            self.status_pill.setToolTip(tooltip_text(self.current_status))

    def load_plain_text(self, text):
        """Open text from the compact composer without pretending it is a file."""
        value = str(text or "")
        if not value.strip() or self.translation_running:
            return
        self._invalidate_document_load()
        self.current_document = None
        self.session_payload = None
        self.translated_text = ""
        self.translation_results = []
        self.translation_error_message_visible = False
        self.original_view.blockSignals(True)
        self.original_view.setPlainText(value)
        self.original_view.blockSignals(False)
        self.translated_view.clear()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_busy(False)
        self._set_status(doc_text(self.lang, "loaded"))

    def _sync_document_actions(self):
        # A selection change must not copy a large document into Python or
        # query installed providers on every mouse move.
        has_source = not self.original_view.document().isEmpty()
        busy = self._document_loading or self.translation_running
        attached = self.current_document is not None or self.session_payload is not None
        self.remove_button.setText(doc_text(self.lang, "remove_file" if attached else "clear_text"))
        self.remove_button.setEnabled(not busy and bool(has_source or attached or self.translated_text))
        ready = (not busy and has_source and self.source_combo.count() > 0
                 and self.target_combo.count() > 0 and self._provider_supported())
        canceling = self._translation_cancel_event is not None and self._translation_cancel_event.is_set()
        self.translate_file_button.setEnabled(ready or (self.translation_running and not canceling))
        self.translate_selected_button.setEnabled(ready and self.original_view.textCursor().hasSelection())

    def _set_busy(self, busy, loading=False):
        loading = bool(loading or self._document_loading)
        busy = bool(busy or loading)
        self.progress_bar.setVisible(busy)
        has_translation = bool(str(self.translated_text or "").strip())
        self.attach_button.setEnabled(not busy)
        self.open_button.setEnabled(not busy)
        self._sync_document_actions()
        self.translate_file_button.setText(doc_text(self.lang, 'cancel_translation' if self.translation_running else 'translate_file'))
        self.save_button.setEnabled(not busy and has_translation and not self.translation_error_message_visible)
        self.source_combo.setEnabled(not busy)
        self.target_combo.setEnabled(not busy)
        self.provider_combo.setEnabled(not busy)
        self.language_arrow.setEnabled(not busy)
        if not busy:
            self._update_document_swap_button()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and event.mimeData().urls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path:
                self.load_file(path)
                event.acceptProposedAction()
                return
        super().dropEvent(event)


def styled_transparent_button_qss(dark=True, role="quiet", theme=None):
    """Title-bar control style: borderless, with the softer header ink.

    The glyph colour matches the vector title icons and the theme toggle in
    ``header_icons`` so every control on the header shares one tone instead of
    stark white on dark or pure black on light.
    """
    from header_icons import header_icon_color
    style = button_qss(dark, role, icon=True, theme=theme)
    ink = header_icon_color(theme if theme is not None else dark).name()
    return style + f"\nQPushButton {{ color: {ink}; }}"


class TitleCloseButton(QPushButton):
    """Paint the title-bar close glyph by its ink bounds, not font metrics.

    Platform fonts reserve different descent/line-gap space above and below
    the multiplication sign, which made a regular QPushButton label sit low
    inside the 30 px title control.
    """

    def paintEvent(self, event):
        self.ensurePolished()
        option = QtWidgets.QStyleOptionButton()
        self.initStyleOption(option)
        painter = QtWidgets.QStylePainter(self)
        painter.drawControl(QtWidgets.QStyle.CE_PushButtonBevel, option)
        text = self.text()
        if text:
            font = QtGui.QFont(self.font())
            group = QtGui.QPalette.Active if self.isEnabled() else QtGui.QPalette.Disabled
            paint_centered_glyph(painter, self.rect(), text, font,
                                 option.palette.color(group, QtGui.QPalette.ButtonText))
        painter.end()


class GuideSpotlight(QWidget):
    """Dims the window except for the control the guide is talking about.

    A glow behind a small button is easy to miss on a dark window — it reads as
    part of the theme. Everything but the target going dark cannot be missed,
    and it says which control the card means without an arrow to interpret.
    """

    PADDING = 6
    RADIUS = 10

    def __init__(self, parent):
        super().__init__(parent)
        self._target = QtCore.QRect()
        self._ring = 0.0
        # The user still has to click the control underneath.
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(QtCore.Qt.WA_NoSystemBackground, True)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
        self.hide()

        self._pulse = QtCore.QPropertyAnimation(self, b"ring", self)
        self._pulse.setStartValue(0.0)
        self._pulse.setEndValue(1.0)
        self._pulse.setDuration(950)
        self._pulse.setEasingCurve(QtCore.QEasingCurve.InOutSine)
        self._pulse.setLoopCount(-1)

    def get_ring(self):
        return self._ring

    def set_ring(self, value):
        self._ring = float(value)
        self.update()

    ring = QtCore.pyqtProperty(float, fget=get_ring, fset=set_ring)

    def spotlight(self, rect):
        self.setGeometry(self.parentWidget().rect())
        self._target = QtCore.QRect(rect).adjusted(
            -self.PADDING, -self.PADDING, self.PADDING, self.PADDING
        )
        self.show()
        self.raise_()
        if self._pulse.state() != QtCore.QAbstractAnimation.Running:
            self._pulse.start()
        self.update()

    def clear(self):
        self._pulse.stop()
        self._target = QtCore.QRect()
        self.hide()

    def paintEvent(self, event):
        if self._target.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        shade = QPainterPath()
        shade.addRect(QtCore.QRectF(self.rect()))
        hole = QPainterPath()
        hole.addRoundedRect(QtCore.QRectF(self._target), self.RADIUS, self.RADIUS)
        painter.fillPath(shade.subtracted(hole), QColor(8, 6, 14, 165))

        # The ring breathes so a static screenshot still reads, and a moving
        # edge draws the eye to the control rather than to the dimming.
        width = 2.0 + 1.6 * self._ring
        alpha = int(190 + 55 * self._ring)
        painter.setPen(QPen(QColor(197, 179, 233, alpha), width))
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.drawRoundedRect(
            QtCore.QRectF(self._target).adjusted(width / 2, width / 2, -width / 2, -width / 2),
            self.RADIUS,
            self.RADIUS,
        )
        painter.end()


HOTKEY_LANGUAGE_MODES = ("ocr", "fullscreen", "game", "selection", "replace")
HOTKEY_LANGUAGE_CONFIG_KEYS = {
    "ocr": ("ocr_translate_source_language", "ocr_translate_target_language"),
    "fullscreen": ("fullscreen_translate_from", "fullscreen_translate_to"),
    "game": ("game_translate_source_language", "game_translate_target_language"),
    "selection": ("selection_translate_source_language", "selection_translate_target_language"),
    "replace": ("replace_selection_source_language", "replace_selection_target_language"),
}
HOTKEY_LANGUAGE_HOTKEY_KEYS = {
    "ocr": ("translate_hotkey", "Ctrl+Alt+T"),
    "fullscreen": ("fullscreen_translate_hotkey", "Ctrl+Alt+F"),
    "game": ("game_translate_hotkey", DEFAULT_GAME_HOTKEY),
    "selection": ("translate_selection_hotkey", DEFAULT_SELECTION_HOTKEY),
    "replace": ("translate_replace_selection_hotkey", DEFAULT_REPLACE_SELECTION_HOTKEY),
}

HOTKEY_LANGUAGE_TEXT = {
    "en": {
        "mode_direction": "Languages for the selected mode",
        "text_section": "Text translation",
        "hotkey_section": "Keyboard shortcuts",
        "title": "Languages for hotkeys",
        "body": "Each translation shortcut keeps its own language pair.",
        "bar_hint": "Hotkey languages — choose a mode, then its direction",
        "bar_caption": "Languages:",
        "mode_language_heading": "Translation languages by mode",
        "mode": "Action",
        "from": "From",
        "to": "To",
        "swap": "Swap languages",
        "done": "Done",
        "no_pairs": "No ready language pair. Install the required OCR or Argos packages first.",
        "ocr": "OCR",
        "fullscreen": "Screen",
        "game": "Dynamic",
        "selection": "Selection",
        "replace": "Replace",
        "hint": "{mode} · {hotkey}: {src} → {tgt}  ▾",
    },
    "ru": {
        "mode_direction": "Языки выбранного режима",
        "text_section": "Перевод текста",
        "hotkey_section": "Горячие клавиши",
        "title": "Языки горячих клавиш",
        "body": "Для каждого режима сохраняется своя пара языков.",
        "bar_hint": "Языки горячих клавиш — выберите режим, затем направление",
        "bar_caption": "Языки режима:",
        "mode_language_heading": "Языки перевода в режимах",
        "mode": "Режим",
        "from": "С языка",
        "to": "На язык",
        "swap": "Поменять языки местами",
        "done": "Готово",
        "no_pairs": "Нет готовой пары. Сначала установите нужные пакеты OCR или Argos.",
        "ocr": "OCR",
        "fullscreen": "Экран",
        "game": "Динамический",
        "selection": "Выделение",
        "replace": "Замена",
        "hint": "{mode} · {hotkey}: {src} → {tgt}  ▾",
    },
    "es": {
        "mode_direction": "Idiomas del modo seleccionado",
        "text_section": "Traducir texto",
        "hotkey_section": "Atajos de teclado",
        "title": "Idiomas de los atajos",
        "body": "Cada atajo de traducción conserva su propio par de idiomas.",
        "bar_hint": "Idiomas de atajos — elija el modo y la dirección",
        "bar_caption": "Idiomas:",
        "mode_language_heading": "Idiomas de traducción por modo",
        "mode": "Acción",
        "from": "De",
        "to": "A",
        "swap": "Intercambiar idiomas",
        "done": "Listo",
        "no_pairs": "No hay ningún par preparado. Instala antes los paquetes OCR o Argos necesarios.",
        "ocr": "OCR",
        "fullscreen": "Pantalla",
        "game": "Dinámico",
        "selection": "Selección",
        "replace": "Reemplazo",
        "hint": "{mode} · {hotkey}: {src} → {tgt}  ▾",
    },
    "de": {
        "mode_direction": "Sprachen für den gewählten Modus",
        "text_section": "Text übersetzen",
        "hotkey_section": "Tastenkürzel",
        "title": "Sprachen für Tastenkürzel",
        "body": "Jedes Übersetzungs-Tastenkürzel behält sein eigenes Sprachpaar.",
        "bar_hint": "Tastenkürzel-Sprachen — Modus und Richtung wählen",
        "bar_caption": "Sprachen:",
        "mode_language_heading": "Übersetzungssprachen nach Modus",
        "mode": "Aktion",
        "from": "Von",
        "to": "Nach",
        "swap": "Sprachen tauschen",
        "done": "Fertig",
        "no_pairs": "Kein fertiges Sprachpaar. Zuerst die benötigten OCR- oder Argos-Pakete installieren.",
        "ocr": "OCR",
        "fullscreen": "Bildschirm",
        "game": "Dynamisch",
        "selection": "Auswahl",
        "replace": "Ersetzen",
        "hint": "{mode} · {hotkey}: {src} → {tgt}  ▾",
    },
    "fr": {
        "mode_direction": "Langues du mode sélectionné",
        "text_section": "Traduire du texte",
        "hotkey_section": "Raccourcis clavier",
        "title": "Langues des raccourcis",
        "body": "Chaque raccourci de traduction conserve sa propre paire de langues.",
        "bar_hint": "Langues des raccourcis — choisissez le mode et la direction",
        "bar_caption": "Langues :",
        "mode_language_heading": "Langues de traduction par mode",
        "mode": "Action",
        "from": "De",
        "to": "Vers",
        "swap": "Inverser les langues",
        "done": "Terminé",
        "no_pairs": "Aucune paire prête. Installez d’abord les modules OCR ou Argos requis.",
        "ocr": "OCR",
        "fullscreen": "Écran",
        "game": "Dynamique",
        "selection": "Sélection",
        "replace": "Remplacement",
        "hint": "{mode} · {hotkey}: {src} → {tgt}  ▾",
    },
    "zh": {
        "mode_direction": "所选模式的翻译语言",
        "text_section": "文本翻译",
        "hotkey_section": "键盘快捷键",
        "title": "快捷键语言",
        "body": "每个翻译快捷键都会保存自己的语言对。",
        "bar_hint": "快捷键语言 — 选择模式和翻译方向",
        "bar_caption": "翻译语言：",
        "mode_language_heading": "各模式的翻译语言",
        "mode": "操作",
        "from": "源语言",
        "to": "目标语言",
        "swap": "交换语言",
        "done": "完成",
        "no_pairs": "没有可用的语言对。请先安装所需的 OCR 或 Argos 语言包。",
        "ocr": "OCR",
        "fullscreen": "全屏",
        "game": "动态",
        "selection": "选择",
        "replace": "替换",
        "hint": "{mode} · {hotkey}: {src} → {tgt}  ▾",
    },

    'pt': {'mode_direction': 'Idiomas para o modo selecionado',
     'text_section': 'Tradução de texto',
     'hotkey_section': 'Atalhos de teclado',
     'title': 'Idiomas para atalhos',
     'body': 'Cada atalho de tradução mantém seu próprio par de idiomas.',
     'bar_hint': 'Idiomas de atalhos — escolha um modo e depois sua direção',
     'bar_caption': 'Idiomas:',
     'mode_language_heading': 'Idiomas de tradução por modo',
     'mode': 'Ação',
     'from': 'De',
     'to': 'Para',
     'swap': 'Trocar idiomas',
     'done': 'Concluído',
     'no_pairs': 'Nenhum par de idiomas pronto. Instale primeiro os pacotes OCR ou Argos necessários.',
     'ocr': 'OCR',
     'fullscreen': 'Tela',
     'game': 'Dinâmico',
     'selection': 'Seleção',
     'replace': 'Substituir',
     'hint': '{mode} · {hotkey}: {src} → {tgt} ▾'},
    'it': {'mode_direction': 'Lingue per la modalità selezionata',
     'text_section': 'Traduzione del testo',
     'hotkey_section': 'Scorciatoie da tastiera',
     'title': 'Lingue per le scorciatoie',
     'body': 'Ogni scorciatoia di traduzione mantiene la propria coppia linguistica.',
     'bar_hint': 'Lingue dele scorciatoie: scegli una modalità, quindi la sua direzione',
     'bar_caption': 'Lingue:',
     'mode_language_heading': 'Lingue di traduzione per modalità',
     'mode': 'Azione',
     'from': 'Da',
     'to': 'A',
     'swap': 'Scambiare le lingue',
     'done': 'Fatto',
     'no_pairs': 'Nessuna coppia linguistica pronta. Installare prima i pacchetti OCR o Argos '
                 'richiesti.',
     'ocr': 'OCR',
     'fullscreen': 'Schermo',
     'game': 'Dinamico',
     'selection': 'Selezione',
     'replace': 'Sostituisci',
     'hint': '{mode} · {hotkey}: {src} → {tgt} ▾'},

    'ar': {'mode_direction': 'لغات الوضع المختار',
     'text_section': 'ترجمة النص',
     'hotkey_section': 'اختصارات لوحة المفاتيح',
     'title': 'لغات الاختصارات',
     'body': 'يحتفظ كل اختصار ترجمة بلغتين مستقلتين.',
     'bar_hint': 'لغات الاختصارات: اختر الوضع ثم اتجاه الترجمة',
     'bar_caption': 'اللغات:',
     'mode_language_heading': 'لغات الترجمة حسب الوضع',
     'mode': 'الإجراء',
     'from': 'من',
     'to': 'إلى',
     'swap': 'تبديل اللغتين',
     'done': 'تم',
     'no_pairs': 'لا يوجد اتجاه ترجمة جاهز. ثبّت حزم التعرف على النص أو Argos المطلوبة أولًا.',
     'ocr': 'OCR',
     'fullscreen': 'الشاشة',
     'game': 'مستمر',
     'selection': 'التحديد',
     'replace': 'الاستبدال',
     'hint': '{mode} · {hotkey}: {src} ← {tgt}  ▾'},

    'tr': {'mode_direction': 'Seçili modun dilleri',
     'text_section': 'Metin çevirisi',
     'hotkey_section': 'Klavye kısayolları',
     'title': 'Kısayol dilleri',
     'body': 'Her çeviri kısayolu kendi dil çiftini saklar.',
     'bar_hint': 'Kısayol dilleri — önce modu, sonra yönünü seçin',
     'bar_caption': 'Diller:',
     'mode_language_heading': 'Moda göre çeviri dilleri',
     'mode': 'İşlem',
     'from': 'Kaynak',
     'to': 'Hedef',
     'swap': 'Dilleri değiştir',
     'done': 'Tamam',
     'no_pairs': 'Hazır dil çifti yok. Önce gerekli OCR veya Argos paketlerini kurun.',
     'ocr': 'OCR',
     'fullscreen': 'Ekran',
     'game': 'Dinamik',
     'selection': 'Seçim',
     'replace': 'Değiştir',
     'hint': '{mode} · {hotkey}: {src} → {tgt}  ▾'},
    'hi': {'mode_direction': 'चुने मोड की भाषाएँ',
     'text_section': 'टेक्स्ट अनुवाद',
     'hotkey_section': 'कीबोर्ड शॉर्टकट',
     'title': 'शॉर्टकट की भाषाएँ',
     'body': 'हर अनुवाद शॉर्टकट अपनी भाषा जोड़ी रखता है।',
     'bar_hint': 'शॉर्टकट भाषाएँ — पहले मोड, फिर दिशा चुनें',
     'bar_caption': 'भाषाएँ:',
     'mode_language_heading': 'मोड के अनुसार अनुवाद भाषाएँ',
     'mode': 'क्रिया',
     'from': 'से',
     'to': 'में',
     'swap': 'भाषाएँ अदलें',
     'done': 'हो गया',
     'no_pairs': 'कोई भाषा जोड़ी तैयार नहीं है। पहले ज़रूरी OCR या Argos पैकेज इंस्टॉल करें।',
     'ocr': 'OCR',
     'fullscreen': 'स्क्रीन',
     'game': 'गतिशील',
     'selection': 'चयन',
     'replace': 'बदलें',
     'hint': '{mode} · {hotkey}: {src} → {tgt}  ▾'},
    'id': {'mode_direction': 'Bahasa untuk mode pilihan',
     'text_section': 'Terjemahan teks',
     'hotkey_section': 'Pintasan papan ketik',
     'title': 'Bahasa pintasan',
     'body': 'Setiap pintasan terjemahan menyimpan pasangan bahasanya sendiri.',
     'bar_hint': 'Bahasa pintasan — pilih mode, lalu arahnya',
     'bar_caption': 'Bahasa:',
     'mode_language_heading': 'Bahasa terjemahan per mode',
     'mode': 'Tindakan',
     'from': 'Dari',
     'to': 'Ke',
     'swap': 'Tukar bahasa',
     'done': 'Selesai',
     'no_pairs': 'Tidak ada pasangan bahasa siap pakai. Pasang paket OCR atau Argos yang diperlukan '
                 'terlebih dahulu.',
     'ocr': 'OCR',
     'fullscreen': 'Layar',
     'game': 'Dinamis',
     'selection': 'Pilihan',
     'replace': 'Ganti',
     'hint': '{mode} · {hotkey}: {src} → {tgt}  ▾'},
}


def hotkey_language_text(lang, key):
    if key in HOTKEY_LANGUAGE_MODES:
        return main_hotkey_compact_caption(lang, key)
    return HOTKEY_LANGUAGE_TEXT.get(lang, HOTKEY_LANGUAGE_TEXT["en"]).get(
        key, HOTKEY_LANGUAGE_TEXT["en"].get(key, key)
    )


MAIN_HOTKEY_TOOLTIPS = {
    "en": {
        "copy": "Select a screen area. OCR copies the recognized text.",
        "ocr": "Select a screen area. OCR translates it with this mode's language pair.",
        "fullscreen": "Translate visible text blocks across the whole screen with the Screen pair.",
        "game": "Select text to read, then choose where to display its live translation. Adjust the output and save templates. Press the shortcut again to stop.",
        "selection": "Select text in another app, then translate it without changing the original.",
        "replace": "Select editable text in another app. The same selection is replaced by its translation; if focus changed, the result is only copied.",
        "toggle": "Hide the app to its previous place or restore it from the tray/taskbar.",
    },
    "ru": {
        "copy": "Выделите область экрана. OCR распознает и скопирует текст.",
        "ocr": "Выделите область экрана. OCR переведёт её с парой языков этого режима.",
        "fullscreen": "Переведёт видимые блоки текста на всём экране с парой режима «Экран».",
        "game": "Выделите исходный текст, затем место вывода перевода. Окно можно настроить, расположение — сохранить как шаблон. Повторная горячая клавиша остановит перевод.",
        "selection": "Выделите текст в другой программе: он переведётся без изменения оригинала.",
        "replace": "Выделите редактируемый текст в другой программе. То же выделение заменится переводом; при смене фокуса результат только скопируется.",
        "toggle": "Скроет программу туда, где она была, или вернёт её из трея/панели задач.",
    },
    "es": {
        "copy": "Selecciona un área de pantalla. OCR reconoce y copia el texto.",
        "ocr": "Selecciona un área. OCR la traduce con el par de idiomas de este modo.",
        "fullscreen": "Traduce los bloques de texto visibles en toda la pantalla con el par Pantalla.",
        "game": "Selecciona el texto original y dónde mostrar su traducción. Ajusta la salida y guarda plantillas. Repite el atajo para detener.",
        "selection": "Selecciona texto en otra app y tradúcelo sin cambiar el original.",
        "replace": "Selecciona texto editable en otra app. La misma selección se reemplaza; si cambia el foco, el resultado solo se copia.",
        "toggle": "Oculta la app en su ubicación anterior o la restaura desde bandeja/barra de tareas.",
    },
    "de": {
        "copy": "Bildschirmbereich markieren. OCR erkennt und kopiert den Text.",
        "ocr": "Bereich markieren. OCR übersetzt ihn mit dem Sprachpaar dieses Modus.",
        "fullscreen": "Sichtbare Textblöcke des ganzen Bildschirms mit dem Bildschirm-Paar übersetzen.",
        "game": "Quelltext und Ausgabebereich wählen. Ausgabe anpassen und Vorlagen speichern. Erneutes Tastenkürzel beendet die Übersetzung.",
        "selection": "Text in einer anderen App markieren und übersetzen, ohne das Original zu ändern.",
        "replace": "Bearbeitbaren Text markieren. Dieselbe Auswahl wird ersetzt; bei geändertem Fokus wird das Ergebnis nur kopiert.",
        "toggle": "App an den vorherigen Ort ausblenden oder aus Tray/Taskleiste wiederherstellen.",
    },
    "fr": {
        "copy": "Sélectionnez une zone d’écran. L’OCR reconnaît et copie le texte.",
        "ocr": "Sélectionnez une zone. L’OCR la traduit avec la paire de langues de ce mode.",
        "fullscreen": "Traduit les blocs de texte visibles sur tout l’écran avec la paire Écran.",
        "game": "Choisissez le texte source, puis où afficher sa traduction. Réglez la sortie et enregistrez des modèles. Répétez le raccourci pour arrêter.",
        "selection": "Sélectionnez du texte dans une autre app et traduisez-le sans modifier l’original.",
        "replace": "Sélectionnez du texte modifiable. La même sélection est remplacée ; si le focus change, le résultat est seulement copié.",
        "toggle": "Masque l’app à son emplacement précédent ou la restaure depuis la zone de notification/barre des tâches.",
    },
    "zh": {
        "copy": "框选屏幕区域；OCR 会识别并复制文字。",
        "ocr": "框选屏幕区域；OCR 使用此模式的语言对进行翻译。",
        "fullscreen": "使用“全屏”语言对翻译整个屏幕上的可见文字块。",
        "game": "先选择原文，再选择译文显示区域。可调整输出窗口并保存模板。再次按快捷键停止翻译。",
        "selection": "在其他应用中选中文字并翻译，不修改原文。",
        "replace": "在其他应用中选中可编辑文字；相同选区会被译文替换，焦点变化时只复制结果。",
        "toggle": "隐藏应用到原来的位置，或从托盘/任务栏恢复。",
    },

    'pt': {'copy': 'Selecione uma área da tela. OCR copia o texto reconhecido.',
     'ocr': 'Selecione uma área da tela. OCR traduz com o par de idiomas deste modo.',
     'fullscreen': 'Traduza blocos de texto visíveis em toda a tela com o par Tela.',
     'game': 'Selecione o texto para ler e escolha onde exibir sua tradução ao vivo. Ajuste a saída e '
             'salve os modelos. Pressione o atalho novamente para parar.',
     'selection': 'Selecione o texto em outro aplicativo e traduza-o sem alterar o original.',
     'replace': 'Selecione texto editável em outro aplicativo. A mesma seleção é substituída pela sua '
                'tradução; se o foco for alterado, o resultado será apenas copiado.',
     'toggle': 'Oculte o aplicativo em seu local anterior ou restaure-o na bandeja/barra de tarefas.'},
    'it': {'copy': "Seleziona un'area dello schermo. L'OCR copia il testo riconosciuto.",
     'ocr': "Seleziona un'area dello schermo. L'OCR lo traduce con la coppia linguistica di questa "
            'modalità.',
     'fullscreen': "Traduci i blocchi di testo visibili sull'intero schermo con la coppia di schermi.",
     'game': 'Seleziona il testo da leggere, quindi scegli dove visualizzarne la traduzione in tempo '
             "reale. Regola l'output e salva i modelli. Premi di nuovo la scorciatoia per "
             'interrompere.',
     'selection': "Seleziona il testo in un'altra app, quindi traducilo senza modificare l'originale.",
     'replace': "Seleziona il testo modificabile in un'altra app. La stessa selezione è sostituita "
                'dalla sua traduzione; se il focus è cambiato, il risultato viene solo copiato.',
     'toggle': "Nascondi l'app nella posizione precedente o ripristinala dalla barra delle "
               'applicazioni/barra delle applicazioni.'},

    'ar': {'copy': 'حدد منطقة من الشاشة ليتعرف التطبيق على نصها وينسخه.',
     'ocr': 'حدد منطقة من الشاشة لترجمتها بلغتي هذا الوضع.',
     'fullscreen': 'ترجم كتل النص الظاهرة في الشاشة كاملة بلغتي وضع الشاشة.',
     'game': 'حدد النص المطلوب قراءته، ثم اختر مكان عرض ترجمته المستمرة. اضبط منطقة النتيجة واحفظ '
             'القوالب. اضغط الاختصار مجددًا للإيقاف.',
     'selection': 'حدد نصًا في تطبيق آخر، ثم ترجمه دون تغيير الأصل.',
     'replace': 'حدد نصًا قابلًا للتحرير في تطبيق آخر ليُستبدل التحديد نفسه بترجمته؛ وإذا تغير '
                'التركيز، تُنسخ النتيجة فقط.',
     'toggle': 'أخفِ التطبيق إلى وجهته السابقة أو استعده من علبة النظام أو شريط المهام.'},

    'tr': {'copy': 'Ekran alanını seçin. OCR tanınan metni kopyalar.',
     'ocr': 'Ekran alanını seçin. OCR bu modun dil çiftiyle çevirir.',
     'fullscreen': 'Tüm ekrandaki görünür metni Ekran dil çiftiyle çevirir.',
     'game': 'Okunacak metni seçin, canlı çevirinin konumunu belirleyin. Çıktıyı ayarlayıp şablon '
             'kaydedin. Durdurmak için kısayola tekrar basın.',
     'selection': 'Başka uygulamada metin seçip özgününü değiştirmeden çevirin.',
     'replace': 'Başka uygulamada düzenlenebilir metin seçin. Aynı seçim çevirisiyle değiştirilir; '
                'odak değişmişse sonuç yalnızca kopyalanır.',
     'toggle': 'Uygulamayı önceki yerine gizler veya tepsiden/görev çubuğundan geri getirir.'},
    'hi': {'copy': 'स्क्रीन का क्षेत्र चुनें। OCR पहचाना टेक्स्ट कॉपी करता है।',
     'ocr': 'स्क्रीन का क्षेत्र चुनें। OCR इस मोड की भाषा जोड़ी से अनुवाद करता है।',
     'fullscreen': 'पूरी स्क्रीन के दिखाई देते टेक्स्ट का स्क्रीन की भाषा जोड़ी से अनुवाद करें।',
     'game': 'पढ़ने का टेक्स्ट चुनें, फिर उसके लाइव अनुवाद की जगह चुनें। परिणाम समायोजित करके टेम्पलेट '
             'सहेजें। रोकने के लिए शॉर्टकट फिर दबाएँ।',
     'selection': 'दूसरे ऐप में टेक्स्ट चुनें, फिर मूल बदले बिना अनुवाद करें।',
     'replace': 'दूसरे ऐप में संपादन योग्य टेक्स्ट चुनें। वही चयन अनुवाद से बदलेगा; फ़ोकस बदल गया हो '
                'तो परिणाम सिर्फ़ कॉपी होगा।',
     'toggle': 'ऐप को पिछली जगह छिपाएँ या ट्रे/टास्कबार से लौटाएँ।'},
    'id': {'copy': 'Pilih area layar. OCR menyalin teks yang dikenali.',
     'ocr': 'Pilih area layar. OCR menerjemahkannya dengan pasangan bahasa mode ini.',
     'fullscreen': 'Terjemahkan blok teks di seluruh layar dengan pasangan bahasa Layar.',
     'game': 'Pilih teks lalu tentukan lokasi terjemahan langsung. Atur keluaran dan simpan templat. '
             'Tekan pintasan lagi untuk berhenti.',
     'selection': 'Pilih teks di aplikasi lain, lalu terjemahkan tanpa mengubah aslinya.',
     'replace': 'Pilih teks yang dapat diedit di aplikasi lain. Pilihan yang sama diganti dengan '
                'terjemahan; jika fokus berubah, hasil hanya disalin.',
     'toggle': 'Sembunyikan aplikasi ke tempat sebelumnya atau pulihkan dari baki/bilah tugas.'},
}


def main_hotkey_tooltip(lang, key):
    text = MAIN_HOTKEY_TOOLTIPS.get(lang, MAIN_HOTKEY_TOOLTIPS["en"])
    return text.get(key, MAIN_HOTKEY_TOOLTIPS["en"].get(key, key))


HOTKEY_SETTINGS_PROMPT_TEXT = {
    "en": {
        "title": "Hotkey settings",
        "edit_hint": "Click anywhere on this row to configure the hotkey.",
        "set": "Set a hotkey for “{action}” in Settings?",
        "change": "Change the “{action}” hotkey ({hotkey}) in Settings?",
        "open": "Open settings",
        "cancel": "Cancel",
    },
    "ru": {
        "title": "Настройка клавиш",
        "edit_hint": "Нажмите в любом месте строки, чтобы настроить горячую клавишу.",
        "set": "Назначить горячую клавишу для режима «{action}»?",
        "change": "Изменить горячую клавишу режима «{action}» ({hotkey})?",
        "open": "Открыть настройки",
        "cancel": "Нет",
    },
    "es": {
        "title": "Configurar atajo",
        "edit_hint": "Haz clic en cualquier parte de esta fila para configurar el atajo.",
        "set": "¿Asignar un atajo para «{action}» en Ajustes?",
        "change": "¿Cambiar el atajo de «{action}» ({hotkey}) en Ajustes?",
        "open": "Abrir ajustes",
        "cancel": "Cancelar",
    },
    "de": {
        "title": "Tastenkürzel einstellen",
        "edit_hint": "Klicken Sie auf die Zeile, um das Tastenkürzel einzustellen.",
        "set": "Tastenkürzel für „{action}“ in den Einstellungen festlegen?",
        "change": "Tastenkürzel für „{action}“ ({hotkey}) ändern?",
        "open": "Einstellungen öffnen",
        "cancel": "Abbrechen",
    },
    "fr": {
        "title": "Réglage du raccourci",
        "edit_hint": "Cliquez n’importe où sur cette ligne pour configurer le raccourci.",
        "set": "Attribuer un raccourci à « {action} » dans les réglages ?",
        "change": "Modifier le raccourci de « {action} » ({hotkey}) ?",
        "open": "Ouvrir les réglages",
        "cancel": "Annuler",
    },
    "zh": {
        "title": "快捷键设置",
        "edit_hint": "点击此行的任意位置即可设置快捷键。",
        "set": "要在设置中为“{action}”分配快捷键吗？",
        "change": "要修改“{action}”的快捷键（{hotkey}）吗？",
        "open": "打开设置",
        "cancel": "取消",
    },

    'pt': {'title': 'Configurações de atalhos',
     'edit_hint': 'Clique em qualquer lugar nesta linha para configurar o atalho.',
     'set': 'Definir um atalho para “{action}” em Configurações?',
     'change': 'Alterar o atalho “{action}” ({hotkey}) em Configurações?',
     'open': 'Abrir configurações',
     'cancel': 'Cancelar'},
    'it': {'title': 'Impostazioni dele scorciatoie',
     'edit_hint': 'Fare clic in un punto qualsiasi di questa riga per configurare la scorciatoia.',
     'set': 'Impostare un scorciatoia per "{action}" in Impostazioni?',
     'change': 'Modificare la scorciatoia "{action}" ({hotkey}) in Impostazioni?',
     'open': 'Apri le impostazioni',
     'cancel': 'Annulla'},

    'ar': {'title': 'إعدادات الاختصارات',
     'edit_hint': 'انقر أي مكان في هذا الصف لضبط الاختصار.',
     'set': 'هل تريد تعيين اختصار لإجراء «{action}» في الإعدادات؟',
     'change': 'هل تريد تغيير اختصار «{action}» ({hotkey}) في الإعدادات؟',
     'open': 'فتح الإعدادات',
     'cancel': 'إلغاء'},

    'tr': {'title': 'Kısayol ayarları',
     'edit_hint': 'Kısayolu ayarlamak için bu satıra tıklayın.',
     'set': '“{action}” için Ayarlarda kısayol belirlensin mi?',
     'change': '“{action}” kısayolu ({hotkey}) Ayarlardan değiştirilsin mi?',
     'open': 'Ayarları aç',
     'cancel': 'İptal'},
    'hi': {'title': 'शॉर्टकट सेटिंग्स',
     'edit_hint': 'शॉर्टकट सेट करने के लिए इस पंक्ति पर कहीं भी क्लिक करें।',
     'set': 'सेटिंग्स में “{action}” का शॉर्टकट तय करें?',
     'change': 'सेटिंग्स में “{action}” का शॉर्टकट ({hotkey}) बदलें?',
     'open': 'सेटिंग्स खोलें',
     'cancel': 'रद्द करें'},
    'id': {'title': 'Pengaturan pintasan',
     'edit_hint': 'Klik di mana saja pada baris ini untuk mengatur pintasan.',
     'set': 'Atur pintasan untuk “{action}” di Pengaturan?',
     'change': 'Ubah pintasan “{action}” ({hotkey}) di Pengaturan?',
     'open': 'Buka pengaturan',
     'cancel': 'Batal'},
}

# Full action names share a line with their shortcuts in two aligned columns.
MAIN_HOTKEY_COMPACT_CAPTIONS = {
    "en": {"copy": "Copy text", "ocr": "Translate area", "fullscreen": "Translate screen", "selection": "Translate selection", "replace": "Replace with translation", "toggle": "Show or hide window", "game": "Dynamic translation", "recognition": "Text recognition"},
    "ru": {"copy": "Копировать текст", "ocr": "Перевести область", "fullscreen": "Перевести экран", "selection": "Перевести выделение", "replace": "Заменить переводом", "toggle": "Показать или скрыть окно", "game": "Динамический перевод", "recognition": "Распознавание"},
    "es": {"copy": "Copiar texto", "ocr": "Traducir área", "fullscreen": "Traducir pantalla", "selection": "Traducir selección", "replace": "Reemplazar con traducción", "toggle": "Mostrar u ocultar ventana", "game": "Traducción dinámica", "recognition": "Reconocimiento"},
    "de": {"copy": "Text kopieren", "ocr": "Bereich übersetzen", "fullscreen": "Bildschirm übersetzen", "selection": "Auswahl übersetzen", "replace": "Auswahl ersetzen", "toggle": "Fenster ein- oder ausblenden", "game": "Dynamische Übersetzung", "recognition": "Texterkennung"},
    "fr": {"copy": "Copier le texte", "ocr": "Traduire une zone", "fullscreen": "Traduire l’écran", "selection": "Traduire la sélection", "replace": "Remplacer par la traduction", "toggle": "Afficher/masquer la fenêtre", "game": "Traduction dynamique", "recognition": "Reconnaissance"},
    "zh": {"copy": "复制文字", "ocr": "翻译屏幕区域", "fullscreen": "翻译整个屏幕", "selection": "翻译选中文字", "replace": "用译文替换选区", "toggle": "显示或隐藏窗口", "game": "动态翻译", "recognition": "文字识别"},

    'pt': {'copy': 'Copiar texto',
     'ocr': 'Traduzir área',
     'fullscreen': 'Traduzir tela',
     'selection': 'Traduzir seleção',
     'replace': 'Substitua pela tradução',
     'toggle': 'Mostrar ou ocultar janela',
     'game': 'Tradução dinâmica',
     'recognition': 'Reconhecimento de texto'},
    'it': {'copy': 'Copia testo',
     'ocr': 'Traduci area',
     'fullscreen': 'Traduci schermo',
     'selection': 'Traduci la selezione',
     'replace': 'Sostituisci con la traduzione',
     'toggle': 'Mostra o nascondi la finestra',
     'game': 'Traduzione dinamica',
     'recognition': 'Riconoscimento del testo'},

    'ar': {'copy': 'نسخ النص',
     'ocr': 'ترجمة منطقة',
     'fullscreen': 'ترجمة الشاشة',
     'selection': 'ترجمة التحديد',
     'replace': 'الاستبدال بالترجمة',
     'toggle': 'إظهار النافذة أو إخفاؤها',
     'game': 'الترجمة المستمرة',
     'recognition': 'التعرف على النص'},

    'tr': {'copy': 'Metni kopyala',
     'ocr': 'Alanı çevir',
     'fullscreen': 'Ekranı çevir',
     'selection': 'Seçimi çevir',
     'replace': 'Çeviriyle değiştir',
     'toggle': 'Pencereyi göster veya gizle',
     'game': 'Dinamik çeviri',
     'recognition': 'Metin tanıma'},
    'hi': {'copy': 'टेक्स्ट कॉपी करें',
     'ocr': 'क्षेत्र का अनुवाद करें',
     'fullscreen': 'स्क्रीन का अनुवाद करें',
     'selection': 'चयन का अनुवाद करें',
     'replace': 'अनुवाद से बदलें',
     'toggle': 'विंडो दिखाएँ या छिपाएँ',
     'game': 'गतिशील अनुवाद',
     'recognition': 'टेक्स्ट पहचान'},
    'id': {'copy': 'Salin teks',
     'ocr': 'Terjemahkan area',
     'fullscreen': 'Terjemahkan layar',
     'selection': 'Terjemahkan pilihan',
     'replace': 'Ganti dengan terjemahan',
     'toggle': 'Tampilkan atau sembunyikan jendela',
     'game': 'Terjemahan dinamis',
     'recognition': 'Pengenalan teks'},
}


def main_hotkey_compact_caption(language, action):
    language = normalize_interface_language(language)
    if action == 'repeat_area':
        from area_result import labels
        return labels(language)[2]
    if action == 'radial':
        from radial_text import radial_text
        return radial_text(language, 'title')
    return MAIN_HOTKEY_COMPACT_CAPTIONS.get(
        language, MAIN_HOTKEY_COMPACT_CAPTIONS["en"]
    ).get(action, action)


def hotkey_settings_prompt_text(lang, key):
    text = HOTKEY_SETTINGS_PROMPT_TEXT.get(lang, HOTKEY_SETTINGS_PROMPT_TEXT["en"])
    return text.get(key, HOTKEY_SETTINGS_PROMPT_TEXT["en"].get(key, key))


class HotkeyReferenceRow(QPushButton):
    """One hit target and keyboard focus stop for the action and its shortcut."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAutoDefault(False)
        self._pointer_inside = False
        self.setMouseTracking(True)

    def enterEvent(self, event):
        # Only one reference may own hover. Graphics proxies can retain Qt's
        # native :hover state after opening another window or rebuilding a page.
        parent = self.parentWidget()
        if parent is not None:
            for row in parent.findChildren(HotkeyReferenceRow):
                row._pointer_inside = row is self
                row.update()
        self._pointer_inside = True
        from button_styles import set_pointer_hover
        set_pointer_hover(self, True)
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._pointer_inside = False
        from button_styles import set_pointer_hover
        set_pointer_hover(self, False)
        self.update()
        super().leaveEvent(event)

    def hideEvent(self, event):
        self._pointer_inside = False
        self.setDown(False)
        super().hideEvent(event)

    def showEvent(self, event):
        from ui_scaling import native_window_parent
        native_window_parent(self).installEventFilter(self)
        super().showEvent(event)

    def eventFilter(self, watched, event):
        if event.type() in (QtCore.QEvent.WindowDeactivate, QtCore.QEvent.Hide):
            self._pointer_inside = False
            self.setDown(False)
            self.update()
        return super().eventFilter(watched, event)

    def paintEvent(self, event):
        super().paintEvent(event)
        from ui_scaling import native_window_parent, widget_global_rect
        owner = native_window_parent(self)
        if not owner.isActiveWindow():
            return
        hovered = bool(self.property('pointerHover')) and widget_global_rect(self).contains(QtGui.QCursor.pos())
        keyboard = self.hasFocus() and bool(self.property('keyboardFocus'))
        if hovered or keyboard:
            painter = QtGui.QPainter(self)
            color = self.property('referencePressed') if self.isDown() else self.property('referenceHover')
            painter.fillRect(self.rect().adjusted(0, 0, 0, -1), QtGui.QColor(color or '#282230'))

    def sizeHint(self):
        # QPushButton normally measures its own text. This button's content
        # is a layout, so measure both labels and their spacing instead.
        layout = self.layout()
        return layout.totalSizeHint() if layout is not None else super().sizeHint()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if not event.isAutoRepeat():
                self.click()
            event.accept()
            return
        super().keyPressEvent(event)


def _hotkey_source_codes(pairs):
    available = {source for source, _ in pairs}
    return (["auto"] if "auto" in available else []) + [
        language.code for language in APP_LANGUAGES if language.code in available
    ]


class HotkeyLanguageDialog(QDialog):
    """Language and activation choices for a translation shortcut."""

    # Reserve the trigger row and two lines of status text in every mode.
    # A changing baseline would be mistaken for a user resize during scaling.
    _CARD_SIZE = QtCore.QSize(520, 280)

    def __init__(self, owner, anchor=None, mode=None):
        super().__init__(owner, Qt.Popup | Qt.FramelessWindowHint)
        self.owner = owner
        self._anchor = anchor or getattr(owner, "hotkey_language_bar", None) or owner
        self._anchor_bounds = None
        self.lang = owner.current_interface_language
        self._loading = False
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setFixedSize(self._CARD_SIZE)

        root = QFrame(self)
        root.setObjectName("hotkeyLanguageCard")
        self._card = root
        from rounded_windows import clip_rounded_window
        clip_rounded_window(self, root, 7)
        root.setGeometry(self.rect())

        layout = QVBoxLayout(root)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        title_row = QHBoxLayout()
        title = QLabel(hotkey_language_text(self.lang, "title"))
        title.setObjectName("hotkeyLanguageTitle")
        title_row.addWidget(title, 1)
        close_button = ScaledIconToolButton()
        close_button.setObjectName("hotkeyLanguageClose")
        close_button.setAccessibleName(ui_text(self.lang, "close"))
        close_button.setToolTip(tooltip_text(ui_text(self.lang, "close")))
        close_button.setText("×")
        close_button.setFixedSize(30, 30)
        close_button.clicked.connect(self.close)
        title_row.addWidget(close_button)
        layout.addLayout(title_row)

        body = QLabel(hotkey_language_text(self.lang, "body"))
        body.setObjectName("hotkeyLanguageBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        self.mode_combo = DropDownCombo()
        self.mode_combo.setObjectName("hotkeyLanguageCombo")
        self.mode_combo.setAccessibleName(hotkey_language_text(self.lang, "mode"))
        for action in HOTKEY_LANGUAGE_MODES:
            hotkey = owner._hotkey_for_translation_mode(action)
            self.mode_combo.addItem(
                f"{hotkey_language_text(self.lang, action)}  ·  {hotkey}", action
            )
        preferred_mode = mode or owner._hotkey_language_editor_mode()
        self.mode_combo.setCurrentIndex(
            max(0, self.mode_combo.findData(preferred_mode))
        )
        layout.addWidget(self.mode_combo)

        pair_row = QHBoxLayout()
        pair_row.setSpacing(8)
        self.source_combo = OcrSourceCombo()
        self.source_combo.packagesRequested.connect(owner._open_hotkey_ocr_packages)
        self.source_combo.setObjectName("hotkeyLanguageCombo")
        self.source_combo.setAccessibleName(hotkey_language_text(self.lang, "from"))
        self.swap_button = LanguageSwapButton()
        self.swap_button.setObjectName("hotkeyLanguageSwap")
        self.swap_button.setAccessibleName(hotkey_language_text(self.lang, "swap"))
        self.swap_button.setFixedSize(28, 28)
        self.swap_button.setToolTip(
            tooltip_text(hotkey_language_text(self.lang, "swap"))
        )
        self.target_combo = DropDownCombo()
        self.target_combo.setObjectName("hotkeyLanguageCombo")
        self.target_combo.setAccessibleName(hotkey_language_text(self.lang, "to"))
        pair_row.addWidget(self.source_combo, 1)
        pair_row.addWidget(self.swap_button)
        pair_row.addWidget(self.target_combo, 1)
        layout.addLayout(pair_row)

        from selection_options import SelectionTriggerControl
        self.selection_trigger = SelectionTriggerControl(owner, root)
        self.selection_trigger.label.setObjectName("hotkeyLanguageTrigger")
        layout.addWidget(self.selection_trigger)

        self.status_label = QLabel("")
        self.status_label.setObjectName("hotkeyLanguageStatus")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label, 1)

        done_button = QPushButton(hotkey_language_text(self.lang, "done"))
        done_button.setObjectName("hotkeyLanguageDone")
        done_button.setFixedHeight(34)
        done_button.clicked.connect(self.close)
        layout.addWidget(done_button, 0, Qt.AlignRight)

        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        self.target_combo.currentIndexChanged.connect(self._persist_pair)
        self.swap_button.clicked.connect(self._swap_languages)
        self._apply_theme()
        self._load_mode()
        self._position_timer = QTimer(self)
        self._position_timer.setSingleShot(True)
        self._position_timer.timeout.connect(self._position_at_anchor)
        owner.installEventFilter(self)
        if self._anchor is not owner:
            self._anchor.installEventFilter(self)
        controller = getattr(owner, '_ui_scale_controller', None)
        if controller is not None:
            controller.changed.connect(self._queue_position)

    def _apply_theme(self):
        dark = is_dark_theme(self.owner.current_theme)
        from classic_style import classic_palette
        from settings_window import compact_combo_style
        c = classic_palette(dark, theme=self.owner.current_theme)
        card, text, muted, border = (c[key] for key in ('background', 'text', 'muted', 'border'))
        self.setStyleSheet(f"""
            QFrame#hotkeyLanguageCard {{ background: {card}; border: 1px solid {border}; border-radius: 7px; }}
            QLabel#hotkeyLanguageTitle {{ color: {text}; font-size: 16px; font-weight: 600; border: none; }}
            QLabel#hotkeyLanguageBody, QLabel#hotkeyLanguageStatus {{ color: {muted}; font-size: 12px; border: none; }}
            QLabel#hotkeyLanguageTrigger {{ color: {text}; font-size: 13px; border: none; }}

        """ + standard_buttons(dark, compact=False))
        combo_style = compact_combo_style(dark)
        for combo in (self.mode_combo, self.source_combo, self.target_combo, self.selection_trigger.combo):
            combo.setStyleSheet(combo_style)
            combo.setFixedHeight(28)

    def current_mode(self):
        return str(self.mode_combo.currentData() or "selection")

    def _queue_position(self, *_args):
        if self.isVisible():
            self._position_timer.start(0)

    def _scale_language_flags(self):
        size = QtCore.QSize(20, 20) * float(self.property('ui_effective_scale') or 1)
        for combo in (self.source_combo, self.target_combo):
            if combo.iconSize() != size:
                combo.setIconSize(size)

    def eventFilter(self, watched, event):
        if watched is self.owner or watched is self._anchor:
            if event.type() in (QtCore.QEvent.Hide, QtCore.QEvent.Close):
                self.close()
            elif event.type() in (QtCore.QEvent.Move, QtCore.QEvent.Resize):
                self._queue_position()
        return super().eventFilter(watched, event)

    def _position_at_anchor(self):
        from PyQt5 import sip
        from ui_scaling import combo_popup_geometry
        if sip.isdeleted(self._anchor):
            self.close()
            return
        anchor = widget_global_rect(self._anchor)
        screen = QApplication.screenAt(anchor.center()) or self.owner.screen()
        bounds = screen.availableGeometry().adjusted(6, 6, -6, -6)
        prepare_native_popup(self, anchor.center())
        previous, self._anchor_bounds = self._anchor_bounds, bounds
        if previous is not None and previous != bounds:
            appearance = getattr(QApplication.instance(), '_dialog_appearance', None)
            if appearance is not None:
                appearance.apply(self)
        # DialogAppearance already scaled the controls before showEvent. Keep
        # the card at that same scale when changing modes or following an anchor.
        scale = float(self.property('ui_effective_scale') or 1)
        self.setFixedSize((self._CARD_SIZE * scale).boundedTo(bounds.size()))
        self._scale_language_flags()
        anchor.moveLeft(anchor.center().x() - self.width() // 2)
        geometry = combo_popup_geometry(anchor, self.size(), bounds, 3)
        y = max(bounds.top(), min(geometry.top(), bounds.bottom() - self.height() + 1))
        self.move(geometry.left(), y)
        self._card.setGeometry(self.rect())

    def showEvent(self, event):
        self._position_at_anchor()
        super().showEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_position_timer'):
            self._queue_position()

    def _load_mode(self, pairs=None):
        mode = self.current_mode()
        self.selection_trigger.setVisible(mode == 'selection')
        if pairs is None:
            pairs = self.owner._available_hotkey_translation_pairs(mode)
        source, target = self.owner._configured_hotkey_translation_pair(mode, pairs)
        source_codes = _hotkey_source_codes(pairs)
        self._loading = True
        try:
            self.source_combo.clear()
            for code in source_codes:
                self.source_combo.addItem(language_display_name(code, self.lang), code)
            _apply_language_flags(self.source_combo, self.lang)
            if source not in source_codes and source_codes:
                source = source_codes[0]
            self.source_combo.setCurrentIndex(
                max(0, self.source_combo.findData(source))
                if source_codes else -1
            )
            self._fill_targets(target, pairs)
        finally:
            self._loading = False
        ready = self.source_combo.count() > 0 and self.target_combo.count() > 0
        self.source_combo.setEnabled(ready)
        self.target_combo.setEnabled(ready)
        engine = self.owner.config.get('ocr_engine', platform_support.default_ocr_engine())
        self.source_combo.configure_packages(engine if mode in {'ocr', 'fullscreen', 'game'} else None,
                                             self.lang, control_hint(self.lang, 'source_language'))
        hint = control_hint(self.lang, 'target_language')
        self.target_combo.setToolTip(tooltip_text(hint))
        self.target_combo.setAccessibleDescription(hint)
        self.swap_button.setEnabled((self.target_combo.currentData(), self.source_combo.currentData()) in pairs)
        self.mode_combo.setToolTip(tooltip_text(main_hotkey_tooltip(self.lang, mode)))
        self.status_label.setText(
            self.source_combo.single_source_hint if ready else hotkey_language_text(self.lang, "no_pairs")
        )
        # Loading a mode has the same read-only pair semantics as the inline
        # selector. Only edits to source/target may save a replacement pair.
        if mode != self.owner._hotkey_language_editor_mode():
            try_save_preferences(self.owner, {"hotkey_language_editor_mode": mode}, keep_for_session=True)
            self.owner._refresh_selection_pair_hint(pairs)

    def _fill_targets(self, preferred, pairs):
        source = self.source_combo.currentData()
        targets = [
            language.code for language in APP_LANGUAGES
            if (source, language.code) in pairs
        ]
        self.target_combo.clear()
        for code in targets:
            self.target_combo.addItem(language_display_name(code, self.lang), code)
        _apply_language_flags(self.target_combo, self.lang)
        self._scale_language_flags()
        if preferred not in targets and targets:
            preferred = targets[0]
        self.target_combo.setCurrentIndex(
            max(0, self.target_combo.findData(preferred)) if targets else -1
        )

    def _on_mode_changed(self, *_args):
        if not self._loading:
            self._load_mode()

    def _on_source_changed(self, *_args):
        if self._loading:
            return
        preferred = self.target_combo.currentData()
        mode = self.current_mode()
        pairs = self.owner._available_hotkey_translation_pairs(mode)
        if preferred == self.source_combo.currentData():
            preferred, _ = self.owner._configured_hotkey_translation_pair(mode, pairs)
        self._loading = True
        try:
            self._fill_targets(preferred, pairs)
        finally:
            self._loading = False
        self._persist_pair(pairs=pairs)

    def _persist_pair(self, *_args, pairs=None):
        if self._loading:
            return
        mode = self.current_mode()
        if pairs is None:
            pairs = self.owner._available_hotkey_translation_pairs(mode)
        source = self.source_combo.currentData()
        target = self.target_combo.currentData()
        if (source, target) not in pairs:
            self._load_mode(pairs)
            return
        self.swap_button.setEnabled((target, source) in pairs)
        if not self.owner._set_hotkey_translation_pair(mode, source, target, pairs):
            self._load_mode(pairs)

    def _swap_languages(self):
        source = self.source_combo.currentData()
        target = self.target_combo.currentData()
        pairs = self.owner._available_hotkey_translation_pairs(self.current_mode())
        if not source or not target or (target, source) not in pairs:
            self._load_mode(pairs)
            return
        self._loading = True
        try:
            self.source_combo.setCurrentIndex(self.source_combo.findData(target))
            self._fill_targets(source, pairs)
        finally:
            self._loading = False
        self._persist_pair(pairs=pairs)

    def closeEvent(self, event):
        self._position_timer.stop()
        if getattr(self.owner, "_hotkey_language_dialog", None) is self:
            self.owner._hotkey_language_dialog = None
        super().closeEvent(event)


def _atomic_page_change(method):
    """Keep the previous frame visible until the next page has its final geometry."""
    from functools import wraps

    @wraps(method)
    def change(self):
        roots = list(dict.fromkeys((self, getattr(self, 'ui_root', self))))
        frozen = [(widget, widget.updatesEnabled()) for widget in roots]
        for widget, _ in frozen:
            widget.setUpdatesEnabled(False)
        try:
            return method(self)
        finally:
            for widget, enabled in reversed(frozen):
                widget.setUpdatesEnabled(enabled)
                if enabled:
                    widget.update()
    return change


class DarkThemeApp(QMainWindow):
    # Signal to show translation dialog from background thread
    _show_selection_signal = QtCore.pyqtSignal(str, bool, str, str, str, str, str)
    _selection_finished_signal = QtCore.pyqtSignal(bool)
    _companion_selection_status_signal = QtCore.pyqtSignal(object, str)
    _companion_selection_finished_signal = QtCore.pyqtSignal(object, bool)
    _companion_selection_hide_status_signal = QtCore.pyqtSignal(object)
    _companion_selection_result_signal = QtCore.pyqtSignal(object, object)
    _main_worker_event = QtCore.pyqtSignal(int, str, object)
    _launch_update_signal = QtCore.pyqtSignal(str)
    _copy_notification_signal = QtCore.pyqtSignal(str)
    _copy_failure_signal = QtCore.pyqtSignal(str)

    def __init__(self, *, background_services=True):
        from ui_scaling import configure_interface_style
        configure_interface_style()
        super().__init__()
        self._background_services = bool(background_services)
        if not self._background_services:
            self.tray_available = False
        services = self._background_services and not LAYOUT_EDITOR_MODE
        self._hotkey_services_enabled = services and not platform_support.IS_LINUX
        self._launch_update_signal.connect(self._on_launch_update_found)
        self._copy_notification_signal.connect(self._show_copy_notification, Qt.QueuedConnection)
        self._copy_failure_signal.connect(self._show_copy_failure, Qt.QueuedConnection)
        self._show_selection_signal.connect(self._show_selection_translation)
        self._companion_selection_status_signal.connect(self._show_companion_selection_status)
        self._companion_selection_hide_status_signal.connect(self._hide_companion_selection_status)
        self._companion_selection_result_signal.connect(self._show_companion_selection_result)
        self._main_worker_event.connect(self._on_main_worker_event)
        self._main_translation_running = False
        self._main_provider_request_id = 0
        self._argos_install_required = False
        self._argos_cancel_enabled = False
        self._argos_active_pair = ""
        self._main_active_request = ("", "", "")
        self._argos_progress = None
        self._argos_cancel_requested = threading.Event()
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setWindowTitle(APP_WINDOW_TITLE)
        self.setFixedSize(700, 400)
        self._is_dragging = False
        self.setAcceptDrops(True)
        self.document_dialog = None
        # Важно для single-instance в режиме "start minimized":
        # создаем native HWND заранее, чтобы окно могло получить Windows message.
        self.winId()
        self._init_status_tooltip()

        self.load_config()
        QApplication.instance().setProperty(
            "buttonTooltipsEnabled", bool(self.config.get("button_tooltips_enabled", True))
        )

        from ui_scaling import MainWindowScaleController
        self._ui_scale_controller = MainWindowScaleController(self)
        self.ui_root = self._ui_scale_controller.canvas

        # A modal welcome runs its own event loop before the tray or shortcut
        # listeners exist. Decide about a silent login before creating it.
        update_restart = ('--show-after-update' in sys.argv or
                          any(arg.startswith('--update-ack=') for arg in sys.argv[1:]))
        self._shadow_start_pending = services and _should_start_in_shadow_mode(
            self.start_minimized, update_restart)
        interactive_start = services and not update_restart and not self._shadow_start_pending
        welcome_was_due = interactive_start and self.config.get("show_update_info", True)
        if welcome_was_due:
            dlg = WelcomeDialog(self)
            dlg.exec_()
            dlg.deleteLater()

        self.central_widget = QWidget()
        self.ui_root.setCentralWidget(self.central_widget)
        self.central_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.central_widget.customContextMenuRequested.connect(
            lambda pos: self.show_main_context_menu(widget_global_point(self.central_widget, pos))
        )
        self.main_layout = QVBoxLayout()
        # 5px on every side put the content against the frame, and 45 left the
        # first row 5px under a 40px title bar. The window is fixed at 700x400,
        # so the air comes out of the padding below: the blocks lost a couple of
        # pixels each and the text box still ends up the tallest thing here.
        self.main_layout.setContentsMargins(14, 52, 14, 14)
        self.main_layout.setSpacing(8)
        self.central_widget.setLayout(self.main_layout)

        self.hotkeys_mode = False
        self.force_quit = False
        # The toggle shortcut returns the window to the same place it came
        # from.  The title-bar button uses the taskbar; shadow mode and Close
        # use the tray when one is available.
        self._window_hide_destination = "taskbar"
        self._mac_summoned_window = None
        self._mac_fullscreen_panel = None
        if platform_support.IS_MAC and QApplication.platformName() == 'cocoa':
            QApplication.instance().applicationStateChanged.connect(self._restore_mac_space_if_inactive)
        self._update_flow_active = False
        self._guide_active = False
        self._guide_step_index = 0
        self._guide_effect_widget = None
        self._guide_bubble = None
        self._guide_waiting_action = None
        self._guide_target_animation = None
        self._guide_spotlight = None
        self._startup_news_dialog = None
        # Keep the settings widget alive while the main page is visible.  Its
        # engine pickers and game-language lists are relatively expensive to
        # construct; rebuilding that entire tree on every click made the
        # Settings button feel as if it had stopped responding.
        self.settings_window = None
        self._cached_settings_window = None
        self._guide_step_timer = QTimer(self)
        self._guide_step_timer.setSingleShot(True)
        self._guide_step_timer.timeout.connect(self._show_guide_step)
        self.init_ui()

        self._ui_scale_controller.set_percent(self.config.get("ui_scale_percent", DEFAULT_SCALE))

        if services:
            self.create_tray_icon()
            self._sync_desktop_assistant()
            self._sync_selection_quick_translate()
            self._sync_radial_menu()
        if os.environ.get("CLICKNTRANSLATE_PREVIEW_NOTIFICATION") == "1":
            # Developer/UI preview only: show the real notification without
            # changing the user's opt-in setting in config.json.
            QTimer.singleShot(
                1200,
                lambda: self._show_copy_notification(
                    self.current_interface_language,
                    force=True,
                ),
            )
        if interactive_start:
            if not welcome_was_due:
                QTimer.singleShot(350, self._maybe_show_startup_news)
            QTimer.singleShot(700, self._maybe_start_first_run_guide)
        # Late enough that it never competes with start-up for the network or
        # the user's attention, and after the first-run guide has had its turn.
        if services:
            QTimer.singleShot(9000, self._maybe_check_updates_on_launch)
            if getattr(sys, 'frozen', False) and not portable_paths.is_windows_packaged():
                self._update_recheck_timer = QTimer(self)
                self._update_recheck_timer.setInterval(6 * 60 * 60 * 1000)
                self._update_recheck_timer.timeout.connect(self._periodic_update_check)
                self._update_recheck_timer.start()

        # A settings host opened by a standalone result must not duplicate
        # process-wide command or listener notifications.
        if self._background_services:
            hotkey_dispatcher.track_editor_focus(QApplication.instance())
            hotkey_dispatcher.triggered.connect(self._invoke_callback_safely)
            hotkey_error_dispatcher.registration_failed.connect(self._on_hotkey_registration_failed)
            hotkey_error_dispatcher.registration_failed_owned.connect(self._on_owned_hotkey_registration_failed)
        if getattr(self, "_autostart_sync_pending", False) and services:
            QTimer.singleShot(0, self._start_deferred_autostart_sync)

        # Слушатели для горячих клавиш копирования и перевода (значения берутся из настроек).
        # На Linux глобальные хоткеи не регистрируются: X11-захват конфликтует с
        # рабочим столом, а Wayland их вовсе запрещает. Пользователь назначает
        # команды (clickntranslate --ocr и т.д.) в настройках своей среды —
        # см. single_instance.py.
        copy_hotkey = (
            "" if platform_support.IS_LINUX or not services
            else self.config.get("copy_hotkey", "")
        )
        if copy_hotkey:
            self.copy_hotkey_thread = HotkeyListenerThread(copy_hotkey, self.launch_copy, hotkey_id=1)
            self.copy_hotkey_thread.start()
        translate_hotkey = (
            "" if platform_support.IS_LINUX or not services
            else self.config.get("translate_hotkey", "")
        )
        if translate_hotkey:
            self.translate_hotkey_thread = HotkeyListenerThread(translate_hotkey, self.launch_translate, hotkey_id=2)
            self.translate_hotkey_thread.start()

        fullscreen_translate_hotkey = (
            "" if platform_support.IS_LINUX or not services
            else self.config.get("fullscreen_translate_hotkey", "")
        )
        if fullscreen_translate_hotkey:
            self.fullscreen_translate_hotkey_thread = HotkeyListenerThread(fullscreen_translate_hotkey, self.launch_fullscreen_translate, hotkey_id=3)
            self.fullscreen_translate_hotkey_thread.start()

        translate_selection_hotkey = (
            "" if platform_support.IS_LINUX or not services
            else self.config.get("translate_selection_hotkey", "")
        )
        if translate_selection_hotkey:
            self.translate_selection_hotkey_thread = HotkeyListenerThread(translate_selection_hotkey, self.launch_translate_selection, hotkey_id=4)
            self.translate_selection_hotkey_thread.start()

        translate_replace_selection_hotkey = (
            "" if platform_support.IS_LINUX or not services
            else self.config.get("translate_replace_selection_hotkey", "")
        )
        if translate_replace_selection_hotkey:
            self.translate_replace_selection_hotkey_thread = HotkeyListenerThread(
                translate_replace_selection_hotkey,
                self.launch_translate_replace_selection,
                hotkey_id=6,
            )
            self.translate_replace_selection_hotkey_thread.start()

        toggle_window_hotkey = (
            "" if platform_support.IS_LINUX or not services
            else self.config.get("toggle_window_hotkey", "")
        )
        if toggle_window_hotkey:
            self.toggle_window_hotkey_thread = HotkeyListenerThread(
                toggle_window_hotkey,
                self.toggle_window_visibility,
                hotkey_id=5,
            )
            self.toggle_window_hotkey_thread.start()

        game_translate_hotkey = (
            "" if platform_support.IS_LINUX or not services
            else self.config.get("game_translate_hotkey", "")
        )
        if game_translate_hotkey:
            self.game_translate_hotkey_thread = HotkeyListenerThread(
                game_translate_hotkey,
                self.launch_game_translate,
                hotkey_id=7,
            )
            self.game_translate_hotkey_thread.start()

        repeat_shortcut = self.config.get("repeat_area_hotkey", "")
        if repeat_shortcut and services and not platform_support.IS_LINUX:
            self.repeat_area_hotkey_thread = HotkeyListenerThread(
                repeat_shortcut, self.launch_repeat_area, hotkey_id=9)
            self.repeat_area_hotkey_thread.start()

        radial_shortcut = self.config.get("radial_menu_hotkey", "")
        if radial_shortcut and services and not platform_support.IS_LINUX:
            self.radial_menu_hotkey_thread = HotkeyListenerThread(
                radial_shortcut, self.show_radial_menu, hotkey_id=8)
            self.radial_menu_hotkey_thread.start()

        self.HotkeyListenerThread = HotkeyListenerThread

        self.setWindowIcon(load_icon(resource_path("icons/icon.ico")))

    def load_config(self):
        migrated_keys = ()
        try:
            config_path = get_data_file("config.json")
            try:
                source = open(config_path, "r", encoding="utf-8-sig")
            except FileNotFoundError:
                self.config = fresh_config()
                ensure_json_file(config_path, self.config)
                invalidate_config_cache()
            else:
                try:
                    with source as stream:
                        loaded_config = json.load(stream)
                    if not isinstance(loaded_config, dict):
                        raise ValueError("config root is not an object")
                except ValueError as exc:
                    logging.warning("Config file is invalid; starting with defaults: %s", exc)
                    loaded_config = {}
                self.config, migrated_keys = merge_config_defaults(loaded_config)
                if not loaded_config:
                    # Parsed corruption is repairable. A read error below is
                    # not evidence that the file's contents should be replaced.
                    try:
                        write_json(config_path, self.config, indent=4)
                    except OSError:
                        pass
        except OSError as exc:
            # Starting with temporary defaults would let migration, normal
            # settings actions or window close later overwrite a valid file.
            raise StartupProfileUnavailable(str(exc)) from exc
        # Извлекаем значения с дефолтами из DEFAULT_CONFIG
        self.current_theme = self.config.get("theme", DEFAULT_CONFIG["theme"])
        raw_interface_language = self.config.get("interface_language", DEFAULT_CONFIG["interface_language"])
        self.current_interface_language = normalize_interface_language(
            raw_interface_language
        )
        self.config["interface_language"] = self.current_interface_language
        from interface_direction import apply_interface_direction
        apply_interface_direction(self.current_interface_language, self, application=True)
        stored_autostart = self.config.get("autostart", DEFAULT_CONFIG["autostart"])
        stored_autostart_backend = self.config.get("autostart_backend")
        self._autostart_sync_pending = bool(
            platform_support.IS_WINDOWS and not portable_paths.is_windows_packaged()
        )
        if not getattr(self, '_background_services', True):
            self._autostart_sync_pending = False
            self.autostart = bool(stored_autostart)
        elif self._autostart_sync_pending:
            # Reading a .lnk through WScript.Shell starts PowerShell.  Use the
            # persisted value for first paint and verify/repair the real
            # shortcut immediately afterwards without blocking the GUI.
            # Merged defaults are not evidence that an old opt-in has
            # already migrated. An immediate exit must leave it retryable.
            if stored_autostart is True and "autostart_backend" in migrated_keys:
                stored_autostart_backend = "legacy_registry"
            self._autostart_probe_stored_value = bool(stored_autostart)
            self._autostart_probe_stored_backend = stored_autostart_backend
            self.autostart = bool(stored_autostart)
            self.config["autostart_backend"] = stored_autostart_backend
        else:
            self.autostart = self.sync_autostart_state(repair_stale=True)
        self.translation_mode = self.config.get("translation_mode", LANGUAGES[self.current_interface_language][0])
        self.start_minimized = self.config.get("start_minimized", DEFAULT_CONFIG["start_minimized"])
        if (
            raw_interface_language != self.current_interface_language
            or stored_autostart != self.autostart
            or stored_autostart_backend != AUTOSTART_BACKEND
            or bool(migrated_keys)
        ):
            _save_profile_if_possible(self, "profile migration")
        from smart_ocr_config import set_preference
        set_preference(self.config["smart_ocr_enabled"])

    @staticmethod
    def _probe_portable_windows_autostart(stored_autostart, stored_backend, repair_stale=True):
        """Reconcile the Startup shortcut and the Run entry from older releases."""
        with _AUTOSTART_LOCK:
            shortcut_info = _read_autostart_shortcut()
            if _autostart_shortcut_matches_current(shortcut_info):
                try:
                    if repair_stale and _read_legacy_autostart_command():
                        _remove_legacy_autostart_command()
                except OSError:
                    logging.warning("Could not remove the duplicate Run entry", exc_info=True)
                return True
            legacy_enabled = bool(_read_legacy_autostart_command())
            if not repair_stale:
                return legacy_enabled
            stale = bool(shortcut_info) and getattr(sys, "frozen", False)
            # Legacy installs may have only the opt-in or only the Run value.
            # A missing modern shortcut can be an intentional OS-level opt-out.
            restore_missing = (stored_autostart or legacy_enabled) if stored_backend != AUTOSTART_BACKEND else (
                stored_autostart and legacy_enabled)
            if stale or (not shortcut_info and restore_missing):
                _write_autostart_command(True)
                if not _autostart_shortcut_matches_current(_read_autostart_shortcut()):
                    raise OSError("Could not verify the new Startup shortcut")
                return True
            if not shortcut_info and legacy_enabled:
                # The current backend is explicitly off, including any
                # Run entry left behind by an incomplete migration.
                _remove_legacy_autostart_command()
            return False

    def _start_deferred_autostart_sync(self):
        if not getattr(self, "_autostart_sync_pending", False):
            return
        self._autostart_sync_pending = False
        stored_autostart = bool(
            getattr(
                self,
                "_autostart_probe_stored_value",
                self.config.get("autostart", False),
            )
        )
        stored_backend = getattr(
            self,
            "_autostart_probe_stored_backend",
            self.config.get("autostart_backend"),
        )
        revision = getattr(self, "_autostart_revision", 0)

        def worker():
            with _AUTOSTART_LOCK:
                if (
                    getattr(self, "_autostart_revision", 0) != revision
                    or bool(self.config.get("autostart", False)) != stored_autostart
                ):
                    return
                try:
                    enabled = self._probe_portable_windows_autostart(stored_autostart, stored_backend)
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    # A blocked or timed-out probe says nothing about the
                    # shortcut. Never overwrite it or mark migration complete.
                    logging.warning("Could not verify the Startup shortcut", exc_info=True)
                    return

            def apply_result():
                # Do not overwrite a choice the user made while the shortcut
                # probe was running in the background.
                if (
                    getattr(self, "_autostart_revision", 0) != revision
                    or bool(self.config.get("autostart", False)) != stored_autostart
                ):
                    return
                changed = (
                    bool(self.config.get("autostart", False)) != bool(enabled)
                    or self.config.get("autostart_backend") != AUTOSTART_BACKEND
                )
                self.autostart = bool(enabled)
                self.config["autostart"] = self.autostart
                self.config["autostart_backend"] = AUTOSTART_BACKEND
                settings = getattr(self, "settings_window", None) or getattr(self, "_cached_settings_window", None)
                checkbox = getattr(settings, "autostart_checkbox", None)
                if checkbox is not None:
                    from PyQt5 import sip
                    if not sip.isdeleted(checkbox):
                        # The write path listens to clicked, not toggled.
                        checkbox.setChecked(self.autostart)
                if changed:
                    _save_profile_if_possible(self, "Startup shortcut reconciliation")

            hotkey_dispatcher.triggered.emit(apply_result)

        try:
            threading.Thread(
                target=worker,
                name="ClicknTranslate-autostart-probe",
                daemon=True,
            ).start()
        except RuntimeError:
            logging.warning("Could not start the optional Startup shortcut check", exc_info=True)

    def save_config(self, *, capture_languages=True):
        if capture_languages:
            self._capture_main_translation_languages()
        self.config["theme"] = self.current_theme
        self.config["interface_language"] = self.current_interface_language
        self.config["autostart"] = getattr(self, "autostart", False)
        self.config.setdefault("autostart_backend", AUTOSTART_BACKEND)
        self.config["translation_mode"] = getattr(self, "translation_mode",
                                                  LANGUAGES[self.current_interface_language][0])
        self.config["start_minimized"] = getattr(self, "start_minimized", False)
        config_path = get_data_file("config.json")
        write_json(config_path, self.config, indent=4)
        invalidate_config_cache()  # Сбрасываем кэш после записи

    def _sync_desktop_assistant(self):
        if not getattr(self, '_background_services', True) or getattr(self, 'force_quit', False):
            return
        action = getattr(self, '_tray_assistant_action', None)
        suppressed = bool(getattr(self, '_desktop_assistant_suppressed_until_restart', False))
        if action is not None:
            from assistant_text import assistant_text
            visible = self.config.get('desktop_assistant_enabled') is True and not suppressed
            action.setText(assistant_text(self.current_interface_language, 'tray_hide' if visible else 'tray_show'))
        assistant = getattr(self, '_desktop_assistant', None)
        if self.config.get('desktop_assistant_enabled') is True and not suppressed:
            if assistant is None:
                from desktop_assistant import DesktopAssistant
                self._desktop_assistant = DesktopAssistant(self)
            else:
                assistant.refresh()
        elif assistant is not None:
            assistant.dispose()
            self._desktop_assistant = None

    def dismiss_desktop_assistant_until_restart(self):
        """Hide the desktop companion persistently; keep the main-menu choice."""
        self.set_desktop_assistant_enabled(False)
        settings = self.settings_window or self._cached_settings_window
        button = getattr(settings, 'desktop_assistant_dismiss_button', None)
        if button is not None:
            button.setEnabled(False)

    def ensure_mac_accessibility_for_selection(self):
        if not platform_support.IS_MAC:
            return True
        from macos_desktop import ensure_permission

        return ensure_permission("accessibility", self, self.current_interface_language)

    def _sync_selection_quick_translate(self):
        controller = getattr(self, "_selection_quick_translate", None)
        enabled = self.config.get("selection_quick_translate_enabled") is True
        mode = str(self.config.get("selection_quick_translate_mode") or "button")
        if (enabled and not LAYOUT_EDITOR_MODE and getattr(self, '_background_services', True)
                and not getattr(self, 'force_quit', False)):
            if controller is None:
                from selection_quick_translate import SelectionQuickTranslateController

                self._selection_quick_translate = SelectionQuickTranslateController(self)
                self._selection_quick_translate.translate_requested.connect(
                    self.launch_translate_selection_from_quick_action
                )
                controller = self._selection_quick_translate
            controller.configure(True, mode)
        elif controller is not None:
            controller.configure(False, mode)

    def _ensure_radial_menu(self):
        controller = getattr(self, '_radial_menu', None)
        if controller is None:
            from radial_menu import RadialMenuController
            self._radial_menu = controller = RadialMenuController(self)
        return controller

    def _sync_radial_menu(self):
        enabled = (self.config.get('radial_menu_enabled') is True
                   and self._background_services and not LAYOUT_EDITOR_MODE and not self.force_quit)
        if enabled or getattr(self, '_radial_menu', None) is not None:
            self._ensure_radial_menu().configure(enabled)

    @_selection_hotkey
    def show_radial_menu(self, *, _hotkey_window=None):
        if _hotkey_window is not None and (not _hotkey_window or _windows_foreground_window() != _hotkey_window):
            return
        self._ensure_radial_menu().toggle_at_cursor()

    def _apply_translation_result_font_size(self):
        _refresh_area_card(self)
        controller = getattr(self, "_selection_quick_translate", None)
        clear = getattr(controller, "clear_auto_dedupe", None)
        if callable(clear):
            clear()
        for dialog in _live_translation_result_dialogs():
            try:
                dialog.refresh_theme(dialog.theme)
            except RuntimeError:
                continue

    def launch_translate_selection_from_quick_action(self, text):
        self._launch_translate_selection(replace_selection=False, preloaded_text=str(text or ""))

    def set_desktop_assistant_enabled(self, enabled):
        # A temporary write refusal must not keep the mascot on the desktop.
        # The next successful save, including normal shutdown, retries hiding it.
        saved = try_save_preferences(self, {'desktop_assistant_enabled': bool(enabled)},
                                     keep_for_session=not enabled)
        if enabled and saved:
            self._desktop_assistant_suppressed_until_restart = False
        if saved or not enabled:
            self._sync_desktop_assistant()
        settings = self.settings_window or self._cached_settings_window
        page = getattr(settings, 'settings_assistant_page', None)
        if page is not None:
            page.refresh()

    def set_main_assistant_visible(self, visible):
        from PyQt5 import sip
        try_save_preferences(self, {'main_assistant_visible': bool(visible)}, keep_for_session=not visible)
        preview = getattr(self, 'assistant_preview', None)
        if preview is not None and not sip.isdeleted(preview):
            preview.setVisible(self.settings_window is None and self.config.get('main_assistant_visible', True) is True)
        settings = self.settings_window or self._cached_settings_window
        page = getattr(settings, 'settings_assistant_page', None)
        if page is not None and not sip.isdeleted(page):
            page.refresh()

    def show_assistant_settings(self):
        self.show_settings()
        self.settings_window._set_settings_page(3)

    def set_ui_scale_percent(self, value, anchor_widget=None):
        from ui_scaling import normalize_ui_scale
        self.config["ui_scale_percent"] = normalize_ui_scale(value)
        actual = self._ui_scale_controller.set_percent(value, anchor_widget)
        try_save_preferences(self, {"ui_scale_percent": self.config["ui_scale_percent"]}, keep_for_session=True)
        from window_appearance import refresh_window_appearance
        refresh_window_appearance(percent=self.config['ui_scale_percent'])
        _refresh_area_card(self)
        return actual

    def showEvent(self, event):
        super().showEvent(event)
        controller = getattr(self, '_ui_scale_controller', None)
        if controller is not None:
            self._set_macos_dock_visible(True)
            controller.canvas.show()
        if getattr(self, '_shadow_start_pending', False) and not self.isMinimized():
            self._shadow_start_pending = False
            if getattr(self, '_pending_hotkey_registration_errors', None):
                self._hotkey_registration_error_timer.start(100)

    def hideEvent(self, event):
        controller = getattr(self, '_ui_scale_controller', None)
        if controller is not None:
            controller.canvas.hide()
        super().hideEvent(event)
        self._restore_mac_space_if_inactive()
        if getattr(self, '_mac_fullscreen_panel', None) is not None:
            QTimer.singleShot(0, self._restore_hidden_mac_panel)
        ocr_module = sys.modules.get("ocr")
        invalidate_ocr = getattr(ocr_module, "invalidate_ocr_config_cache", None)
        if callable(invalidate_ocr):
            invalidate_ocr()

    def _available_main_translation_pairs(self):
        # Direction editing must not depend on downloaded Argos packages.
        # Otherwise installing EN→RU silently disables both reverse arrows.
        # Translation prepares missing packages through the explicit progress flow.
        pairs = {
            (source.code, target.code)
            for source in APP_LANGUAGES
            for target in APP_LANGUAGES
            if source.code != target.code
        }
        if supports_auto_source(self.config.get('translator_engine', 'Google')):
            pairs.update(('auto', target.code) for target in APP_LANGUAGES)
        return pairs

    def _main_translation_source_codes(self):
        # Lists are linear in catalog size. Building every possible pair and
        # scanning it for every source made larger catalogs noticeably stall.
        return (['auto'] if supports_auto_source(self.config.get('translator_engine', 'Google')) else []) + [
            language.code for language in APP_LANGUAGES]

    def _main_translation_target_codes(self, source_code):
        return [
            language.code
            for language in APP_LANGUAGES
            if language.code != source_code
        ]

    def _configured_main_translation_pair(self):
        source_code = str(
            self.config.get(
                "main_translation_source_language",
                DEFAULT_CONFIG["main_translation_source_language"],
            )
        ).lower()
        target_code = str(
            self.config.get(
                "main_translation_target_language",
                DEFAULT_CONFIG["main_translation_target_language"],
            )
        ).lower()
        if not valid_translation_source(source_code, self.config.get('translator_engine', 'Google')):
            source_code = DEFAULT_CONFIG["main_translation_source_language"]
        if get_language(target_code) is None or target_code == source_code:
            target_code = default_target_for_source(source_code)
        return source_code, target_code

    def _remember_translation_result_pair(self, source_code, target_code, mode="main"):
        """Persist a result-window pair only for the action that opened it."""
        source_code = str(source_code or "").lower()
        target_code = str(target_code or "").lower()
        if (
            not valid_translation_source(source_code, self.config.get('translator_engine', 'Google'))
            or get_language(target_code) is None
            or source_code == target_code
        ):
            return

        normalized_mode = str(mode or "main").lower()
        if normalized_mode in {"area", "ocr"}:
            normalized_mode = "ocr"
        if source_code == 'auto' and normalized_mode not in {'main', 'selection', 'replace'}:
            return

        if normalized_mode == "main":
            source_key = "main_translation_source_language"
            target_key = "main_translation_target_language"
        else:
            keys = HOTKEY_LANGUAGE_CONFIG_KEYS.get(normalized_mode)
            if keys is None:
                logging.getLogger("clickntranslate.result").warning(
                    "Ignoring unknown translation-result mode: %s", mode
                )
                return
            source_key, target_key = keys

        self.config[source_key] = source_code
        self.config[target_key] = target_code

        if normalized_mode == "main" and hasattr(self, "source_lang") and hasattr(self, "target_lang"):
            try:
                self._restore_main_translation_languages()
                self._refresh_main_result_caption()
            except RuntimeError:
                # The main controls can be queued for deletion while settings
                # are open. save_config() then keeps the just-written pair.
                pass
        if normalized_mode == 'main' and getattr(self, '_main_translation_running', False):
            # Restoring the controls blocks their signals. Retire the old
            # request even if the pair changes back before its reply.
            self._retire_main_translation_if_changed()
        try_save_preferences(self, {source_key: source_code, target_key: target_code}, keep_for_session=True)
        refresh = getattr(self, "_refresh_selection_pair_hint", None)
        if callable(refresh):
            refresh()

    def _capture_main_translation_languages(self):
        if not hasattr(self, "config") or getattr(self, "settings_window", None) is not None:
            return
        source_combo = getattr(self, "source_lang", None)
        target_combo = getattr(self, "target_lang", None)
        try:
            if source_combo is None or target_combo is None:
                return
            # A language change saves the profile before rebuilding the lists.
            # Decoding e.g. French labels as German would replace a custom
            # direction, and recognized labels can undo a new default pair.
            if getattr(self, "_main_pair_locale", self.current_interface_language) != self.current_interface_language:
                return
            if source_combo.count() == 0 or target_combo.count() == 0:
                return
            source_code = language_code_from_name(
                source_combo.currentText(), self.current_interface_language
            )
            target_code = language_code_from_name(
                target_combo.currentText(), self.current_interface_language
            )
            if not valid_translation_source(source_code, self.config.get('translator_engine', 'Google')) or get_language(target_code) is None:
                return
            if source_code == target_code:
                target_code = default_target_for_source(source_code)
            self.config["main_translation_source_language"] = source_code
            self.config["main_translation_target_language"] = target_code
        except RuntimeError:
            # The main-screen controls may already be queued for deletion while
            # navigating to settings or shutting down.
            return

    def _restore_main_translation_languages(self):
        source_code, target_code = self._configured_main_translation_pair()

        self.source_lang.blockSignals(True)
        self.target_lang.blockSignals(True)
        try:
            source_codes = self._main_translation_source_codes()
            self.source_lang.clear()
            self.source_lang.addItems([
                language_display_name(code, self.current_interface_language)
                for code in source_codes
            ])
            if source_code not in source_codes and source_codes:
                source_code = source_codes[0]
            self.source_lang.setCurrentText(
                language_display_name(source_code, self.current_interface_language)
            )
            target_codes = self._main_translation_target_codes(source_code)
            self.target_lang.clear()
            self.target_lang.addItems([
                language_display_name(code, self.current_interface_language)
                for code in target_codes
            ])
            if target_code not in target_codes and target_codes:
                target_code = target_codes[0]
            self.target_lang.setCurrentText(
                language_display_name(target_code, self.current_interface_language)
            )
            _apply_language_flags(self.source_lang, self.current_interface_language)
            _apply_language_flags(self.target_lang, self.current_interface_language)
            self._main_pair_locale = self.current_interface_language
        finally:
            self.source_lang.blockSignals(False)
            self.target_lang.blockSignals(False)
        self._capture_main_translation_languages()
        update_swap = getattr(self, "_update_main_language_swap", None)
        if callable(update_swap):
            update_swap()

    def _save_main_translation_languages(self):
        self._capture_main_translation_languages()
        source, target = self._configured_main_translation_pair()
        try_save_preferences(self, {"main_translation_source_language": source,
                                    "main_translation_target_language": target}, keep_for_session=True)
        if getattr(self, "_main_translation_running", False):
            self._retire_main_translation_if_changed()
        self._refresh_direction_summary()

    def _hotkey_language_editor_mode(self):
        mode = str(self.config.get("hotkey_language_editor_mode", "selection"))
        return mode if mode in HOTKEY_LANGUAGE_MODES else "selection"

    def _hotkey_for_translation_mode(self, mode):
        key, fallback = HOTKEY_LANGUAGE_HOTKEY_KEYS.get(
            mode, HOTKEY_LANGUAGE_HOTKEY_KEYS["selection"]
        )
        return str(self.config.get(key, "") or fallback)

    def _available_hotkey_translation_pairs(self, mode):
        """Pairs usable by both the translator and the OCR action, if any."""
        if mode not in {"ocr", "fullscreen", "game"}:
            return self._available_main_translation_pairs()
        try:
            from ocr import installed_ocr_language_codes, direct_vision_provider, _installed_argos_translation_pairs
            engine = self.config.get(
                "ocr_engine", platform_support.default_ocr_engine()
            )
            installed_sources = {code for code in installed_ocr_language_codes(engine=engine, config=self.config)
                                 if get_language(code) is not None}
            if not installed_sources:
                return set()
            # Match the capture and Dynamic pickers: Argos needs a local direction,
            # unless the vision provider translates the image itself.
            use_argos = str(self.config.get('translator_engine', '')).lower() == 'argos'
            if use_argos and not direct_vision_provider(self.config):
                return {(source, target) for source, target in _installed_argos_translation_pairs()
                        if source in installed_sources and source != target}
            return {(source, target.code) for source in installed_sources for target in APP_LANGUAGES
                    if source != target.code}
        except Exception:
            logging.exception("Could not inspect hotkey language availability")
            return set()

    def _configured_hotkey_translation_pair(self, mode, pairs=None):
        source_key, target_key = HOTKEY_LANGUAGE_CONFIG_KEYS.get(
            mode, HOTKEY_LANGUAGE_CONFIG_KEYS["selection"]
        )
        source = str(self.config.get(source_key, "en") or "en").lower()
        target = str(
            self.config.get(target_key, default_target_for_source(source))
            or default_target_for_source(source)
        ).lower()
        if pairs is None:
            pairs = self._available_hotkey_translation_pairs(mode)
        if (source, target) in pairs:
            return source, target
        if pairs:
            return available_translation_pair(source, target, _hotkey_source_codes(pairs), pairs)
        if get_language(source) is None:
            source = "en"
        if get_language(target) is None or target == source:
            target = default_target_for_source(source)
        return source, target

    def _set_hotkey_translation_pair(self, mode, source, target, pairs=None):
        if mode not in HOTKEY_LANGUAGE_CONFIG_KEYS:
            return False
        source = str(source or "").lower()
        target = str(target or "").lower()
        if pairs is None:
            pairs = self._available_hotkey_translation_pairs(mode)
        if (source, target) not in pairs:
            return False
        source_key, target_key = HOTKEY_LANGUAGE_CONFIG_KEYS[mode]
        source_changed = self.config.get(source_key) != source
        if not try_save_preferences(self, {source_key: source, target_key: target,
                                           "hotkey_language_editor_mode": mode}):
            return False
        if source_changed and mode in {'ocr', 'fullscreen', 'game'}:
            from ocr_readiness import selected
            selected(self.config, language=source)
        self._refresh_selection_pair_hint(pairs)
        return True

    def _fill_hotkey_target_control(self, preferred_target=None, pairs=None):
        source_combo = getattr(self, "hotkey_source_combo", None)
        target_combo = getattr(self, "hotkey_target_combo", None)
        if source_combo is None or target_combo is None:
            return
        if pairs is None:
            pairs = self._available_hotkey_translation_pairs(self._hotkey_language_editor_mode())
        source = source_combo.currentData()
        targets = [
            language.code
            for language in APP_LANGUAGES
            if (source, language.code) in pairs
        ]
        target_combo.clear()
        for code in targets:
            target_combo.addItem(
                language_display_name(code, self.current_interface_language), code
            )
        _apply_language_flags(target_combo, self.current_interface_language)
        if preferred_target not in targets and targets:
            preferred_target = targets[0]
        target_combo.setCurrentIndex(
            target_combo.findData(preferred_target) if preferred_target in targets else -1
        )

    def _refresh_hotkey_language_controls(self, pairs=None):
        mode_combo = getattr(self, "hotkey_mode_combo", None)
        source_combo = getattr(self, "hotkey_source_combo", None)
        target_combo = getattr(self, "hotkey_target_combo", None)
        if mode_combo is None or source_combo is None or target_combo is None:
            return False
        try:
            mode = self._hotkey_language_editor_mode()
            if pairs is None:
                pairs = self._available_hotkey_translation_pairs(mode)
            source, target = self._configured_hotkey_translation_pair(mode, pairs)
            self._hotkey_language_controls_loading = True
            mode_index = mode_combo.findData(mode)
            if mode_index >= 0 and mode_combo.currentIndex() != mode_index:
                mode_combo.setCurrentIndex(mode_index)
            mode_combo.setToolTip(
                tooltip_text(main_hotkey_tooltip(self.current_interface_language, mode))
            )
            source_codes = _hotkey_source_codes(pairs)
            source_combo.clear()
            for code in source_codes:
                source_combo.addItem(
                    language_display_name(code, self.current_interface_language), code
                )
            _apply_language_flags(source_combo, self.current_interface_language)
            if source not in source_codes and source_codes:
                source = source_codes[0]
            source_combo.setCurrentIndex(
                source_combo.findData(source) if source in source_codes else -1
            )
            self._fill_hotkey_target_control(target, pairs)
            ready = source_combo.count() > 0 and target_combo.count() > 0
            source_combo.setEnabled(ready)
            target_combo.setEnabled(ready)
            from ocr import ocr_ui_text
            for combo, hint_key in ((source_combo, 'source_language'), (target_combo, 'target_language')):
                hint = (control_hint(self.current_interface_language, hint_key) if ready
                        else ocr_ui_text(self.current_interface_language, 'install_languages_first'))
                if combo is source_combo and isinstance(combo, OcrSourceCombo):
                    engine = self.config.get('ocr_engine', platform_support.default_ocr_engine())
                    combo.configure_packages(engine if mode in {'ocr', 'fullscreen', 'game'} else None,
                                             self.current_interface_language, hint)
                else:
                    combo.setToolTip(tooltip_text(hint))
                    combo.setAccessibleDescription(hint)
            swap_button = getattr(self, "hotkey_language_swap", None)
            if isinstance(swap_button, QToolButton):
                swap_button.setEnabled(
                    ready
                    and (str(target_combo.currentData()), str(source_combo.currentData())) in pairs
                )
            return True
        except RuntimeError:
            return False
        finally:
            self._hotkey_language_controls_loading = False

    def _on_hotkey_mode_changed(self, *_args):
        if getattr(self, "_hotkey_language_controls_loading", False):
            return
        combo = getattr(self, "hotkey_mode_combo", None)
        mode = str(combo.currentData() or "selection") if combo is not None else "selection"
        if mode not in HOTKEY_LANGUAGE_MODES:
            return
        # Selecting which mode to edit is navigation. A temporary fallback
        # (for example while a language package is absent) must not replace
        # that mode's saved pair until the user actually edits its languages.
        try_save_preferences(self, {"hotkey_language_editor_mode": mode}, keep_for_session=True)
        self._refresh_hotkey_language_controls()

    def _on_hotkey_source_changed(self, *_args):
        if getattr(self, "_hotkey_language_controls_loading", False):
            return
        target_combo = getattr(self, "hotkey_target_combo", None)
        preferred = target_combo.currentData() if target_combo is not None else None
        mode = self._hotkey_language_editor_mode()
        pairs = self._available_hotkey_translation_pairs(mode)
        if preferred == self.hotkey_source_combo.currentData():
            preferred, _ = self._configured_hotkey_translation_pair(mode, pairs)
        self._hotkey_language_controls_loading = True
        try:
            self._fill_hotkey_target_control(preferred, pairs)
        finally:
            self._hotkey_language_controls_loading = False
        self._persist_hotkey_language_controls(pairs=pairs)

    def _persist_hotkey_language_controls(self, *_args, pairs=None):
        if getattr(self, "_hotkey_language_controls_loading", False):
            return
        source_combo = getattr(self, "hotkey_source_combo", None)
        target_combo = getattr(self, "hotkey_target_combo", None)
        if source_combo is None or target_combo is None:
            return
        source = source_combo.currentData()
        target = target_combo.currentData()
        mode = self._hotkey_language_editor_mode()
        if pairs is None:
            pairs = self._available_hotkey_translation_pairs(mode)
        if not self._set_hotkey_translation_pair(mode, source, target, pairs):
            self._refresh_hotkey_language_controls(pairs)

    def _swap_hotkey_language_controls(self):
        source_combo = getattr(self, "hotkey_source_combo", None)
        target_combo = getattr(self, "hotkey_target_combo", None)
        if source_combo is None or target_combo is None:
            return
        source = source_combo.currentData()
        target = target_combo.currentData()
        mode = self._hotkey_language_editor_mode()
        if not source or not target:
            return
        pairs = self._available_hotkey_translation_pairs(mode)
        if not self._set_hotkey_translation_pair(mode, target, source, pairs):
            self._refresh_hotkey_language_controls(pairs)

    def show_hotkey_language_dialog(self, anchor=None, mode=None):
        existing = getattr(self, "_hotkey_language_dialog", None)
        if existing is not None and existing.isVisible():
            existing.close()
            return
        dialog = HotkeyLanguageDialog(self, anchor, mode)
        self._hotkey_language_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _open_hotkey_ocr_packages(self):
        editor = getattr(self, '_hotkey_language_dialog', None)
        if editor is not None:
            editor.close()
        if self.settings_window is None or getattr(self.settings_window, '_secondary_view_kind', None):
            self.show_settings()
        self.settings_window.show_ocr_packages()

    #: The short chip caption each hotkey mode is known by on this screen.
    HOTKEY_MODE_CAPTION_KEYS = {
        "ocr": "hotkey_ocr_translate",
        "fullscreen": "hotkey_fullscreen",
        "game": "hotkey_gaming",
        "selection": "hotkey_selection",
        "replace": "hotkey_replace",
    }

    def _stored_hotkey_pair(self, mode):
        """The pair a mode is configured with, asking no engine anything.

        _configured_hotkey_translation_pair() inspects the installed OCR
        languages, which is far too much work for a label that redraws whenever
        a combo changes.
        """
        source_key, target_key = HOTKEY_LANGUAGE_CONFIG_KEYS.get(
            mode, HOTKEY_LANGUAGE_CONFIG_KEYS["selection"]
        )
        source = str(self.config.get(source_key, "en") or "en").lower()
        target = str(self.config.get(target_key, "") or "").lower()
        text_mode = mode in {'selection', 'replace'}
        valid_source = valid_translation_source(source, self.config.get('translator_engine', 'Google'))
        if text_mode and get_language(target) is not None and (not valid_source or source == target):
            # Match the picker when switching away from an auto-detect engine:
            # retain the destination and use the first compatible text source.
            source = next(code for code in self._main_translation_source_codes() if code != target)
        elif not valid_source or (source == 'auto' and not text_mode):
            source = "en"
        if get_language(target) is None or target == source:
            target = default_target_for_source(source)
        return source, target

    def _direction_summary_text(self, names=True, modes=True):
        """One line: what the button translates, and what the shortcuts do.

        Modes that share a direction are listed together, so the common case —
        all four the same — reads as a single pair instead of four repetitions.
        """
        language = self.current_interface_language

        def shown(code):
            return language_display_name(code, language) if names else code.upper()

        typed_source, typed_target = self._configured_main_translation_pair()
        groups = []
        for mode in HOTKEY_LANGUAGE_MODES:
            pair = self._stored_hotkey_pair(mode)
            caption = ui_text(language, self.HOTKEY_MODE_CAPTION_KEYS[mode])
            for known_pair, captions in groups:
                if known_pair == pair:
                    captions.append(caption)
                    break
            else:
                groups.append((pair, [caption]))

        if modes and len(groups) > 1:
            shortcuts = ",  ".join(
                f"{shown(source)} → {shown(target)} ({'/'.join(captions)})"
                for (source, target), captions in groups
            )
        else:
            shortcuts = ",  ".join(
                dict.fromkeys(
                    f"{shown(source)} → {shown(target)}" for (source, target), _ in groups
                )
            )
        return (
            f"{ui_text(language, 'direction_typed')}: "
            f"{shown(typed_source)} → {shown(typed_target)}"
            "      ·      "
            f"{ui_text(language, 'direction_shortcuts')}: {shortcuts}"
        )

    def _refresh_direction_summary(self):
        """Keep the direction map in the single-row language bar's hover help."""
        label = getattr(self, "direction_summary", None)
        if label is None:
            return
        try:
            label.setText(
                hotkey_language_text(
                    self.current_interface_language, "mode_language_heading"
                )
            )
            label.setToolTip(
                tooltip_text(
                    f"{self._direction_summary_text()}\n"
                    f"{ui_text(self.current_interface_language, 'direction_hint')}"
                )
            )
            bar = getattr(self, "hotkey_language_bar", None)
            if bar is not None:
                bar.setToolTip(label.toolTip())
        except RuntimeError:
            return

    def _refresh_selection_pair_hint(self, pairs=None):
        self._refresh_direction_summary()
        if self._refresh_hotkey_language_controls(pairs):
            return
        label = getattr(self, "label", None)
        if label is None:
            return
        try:
            mode = self._hotkey_language_editor_mode()
            source_code, target_code = self._configured_hotkey_translation_pair(mode, pairs)
            label.setText(
                hotkey_language_text(self.current_interface_language, "hint").format(
                    mode=hotkey_language_text(self.current_interface_language, mode),
                    src=language_display_name(
                        source_code, self.current_interface_language
                    ),
                    tgt=language_display_name(
                        target_code, self.current_interface_language
                    ),
                    hotkey=self._hotkey_for_translation_mode(mode),
                )
            )
            label.setToolTip(
                tooltip_text(
                    hotkey_language_text(self.current_interface_language, "body")
                )
            )
        except RuntimeError:
            return

    def _on_main_translation_target_changed(self, *_args):
        self._save_main_translation_languages()
        self._refresh_selection_pair_hint()
        update_swap = getattr(self, "_update_main_language_swap", None)
        if callable(update_swap):
            update_swap()

    def _update_main_language_swap(self):
        button = getattr(self, "main_language_swap", None)
        source_combo = getattr(self, "source_lang", None)
        target_combo = getattr(self, "target_lang", None)
        if not isinstance(button, QToolButton) or source_combo is None or target_combo is None:
            return
        try:
            source = language_code_from_name(
                source_combo.currentText(), self.current_interface_language
            )
            target = language_code_from_name(
                target_combo.currentText(), self.current_interface_language
            )
            image_busy = getattr(getattr(self, '_image_importer', None), 'busy', False)
            button.setEnabled(not image_busy and (target, source) in self._available_main_translation_pairs())
        except RuntimeError:
            return

    def _swap_main_translation_languages(self):
        source = language_code_from_name(
            self.source_lang.currentText(), self.current_interface_language
        )
        target = language_code_from_name(
            self.target_lang.currentText(), self.current_interface_language
        )
        if (target, source) not in self._available_main_translation_pairs():
            self._update_main_language_swap()
            return
        self.config["main_translation_source_language"] = target
        self.config["main_translation_target_language"] = source
        self._restore_main_translation_languages()
        self._save_main_translation_languages()
        self._refresh_selection_pair_hint()

    def _selected_text_translation_pair(self):
        """Return the persistent pair for the selected-text action."""
        return self._configured_hotkey_translation_pair("selection")

    def _replace_selected_text_translation_pair(self):
        """Return the independent pair for translate-and-replace."""
        return self._configured_hotkey_translation_pair("replace")

    def sync_autostart_state(self, repair_stale=False):
        """Sync config with the real Startup folder shortcut."""
        if platform_support.IS_MAC:
            import macos_desktop
            enabled = macos_desktop.autostart_enabled()
            if repair_stale:
                enabled = macos_desktop.repair_autostart(restore_missing=bool(self.config.get("autostart")))
            self.autostart = self.config["autostart"] = enabled
            self.config["autostart_backend"] = "macos_launchagent"
            return enabled
        if platform_support.IS_LINUX:
            import linux_desktop

            enabled = linux_desktop.autostart_enabled()
            if repair_stale:
                enabled = linux_desktop.repair_autostart(
                    portable_paths.public_executable_path(),
                    restore_missing=bool(self.config.get("autostart")),
                )
            self.autostart = enabled
            self.config["autostart"] = enabled
            self.config["autostart_backend"] = "xdg_autostart"
            return enabled

        if portable_paths.is_windows_packaged():
            enabled = _read_store_autostart_state()
            self.autostart = enabled
            self.config["autostart"] = enabled
            self.config["autostart_backend"] = AUTOSTART_BACKEND
            return enabled

        stored_autostart = bool(self.config.get("autostart", DEFAULT_CONFIG["autostart"]))
        stored_backend = self.config.get("autostart_backend")
        try:
            enabled = DarkThemeApp._probe_portable_windows_autostart(
                stored_autostart, stored_backend, repair_stale=repair_stale
            )
        except (OSError, RuntimeError, subprocess.SubprocessError):
            logging.warning("Could not verify the Startup shortcut", exc_info=True)
            self.autostart = stored_autostart
            return stored_autostart
        self.autostart = enabled
        self.config["autostart"] = enabled
        self.config["autostart_backend"] = AUTOSTART_BACKEND
        return enabled

    def set_autostart(self, enable: bool):
        self._autostart_sync_pending = False
        self._autostart_revision = getattr(self, "_autostart_revision", 0) + 1
        self._autostart_error = ''
        try:
            if platform_support.IS_MAC:
                import macos_desktop
                self.autostart = macos_desktop.set_autostart(bool(enable))
                self.config["autostart"] = self.autostart
                self.config["autostart_backend"] = "macos_launchagent"
                return self.autostart
            if platform_support.IS_LINUX:
                import linux_desktop

                actual = linux_desktop.set_autostart(
                    bool(enable), portable_paths.public_executable_path()
                )
                self.autostart = bool(actual)
                self.config["autostart"] = self.autostart
                self.config["autostart_backend"] = "xdg_autostart"
                return self.autostart
            if portable_paths.is_windows_packaged():
                actual = _write_store_autostart_state(bool(enable))
                self.autostart = bool(actual)
                self.config["autostart"] = self.autostart
                self.config["autostart_backend"] = AUTOSTART_BACKEND
                return self.autostart
            _write_autostart_command(bool(enable))
            actual = _autostart_shortcut_matches_current(_read_autostart_shortcut())
            self.autostart = bool(actual)
            self.config["autostart"] = self.autostart
            self.config["autostart_backend"] = AUTOSTART_BACKEND
            return self.autostart
        except Exception as e:
            logging.exception("Could not change autostart")
            self._autostart_error = str(e)
            # A failed removal must not uncheck a still-enabled LaunchAgent.
            if platform_support.IS_MAC:
                self.autostart = macos_desktop.autostart_enabled()
            self.config["autostart"] = bool(getattr(self, 'autostart', False))
            self.config["autostart_backend"] = AUTOSTART_BACKEND
            return self.config["autostart"]

    def init_ui(self):
        self.title_bar = QLabel(self.ui_root)
        self._refresh_title_bar()
        self.title_bar.setGeometry(0, 0, self.ui_root.width(), 40)
        self.title_bar.setAlignment(Qt.AlignCenter)

        self.flag_button = ScaledIconButton(self.ui_root)
        self.flag_button.setStyleSheet(styled_transparent_button_qss(is_dark_theme(self.current_theme), theme=self.current_theme))
        self.flag_button.clicked.connect(self.show_interface_language_menu)
        self.update_interface_language_button()

        self.theme_button = ScaledIconButton(self.ui_root)
        self.update_theme_icon()
        self.theme_button.setStyleSheet(styled_transparent_button_qss(is_dark_theme(self.current_theme), theme=self.current_theme))
        self.theme_button.clicked.connect(self.request_theme_change)

        from assistant_preview import AssistantPreview
        self.assistant_preview = AssistantPreview(self, self.current_interface_language, self.ui_root)
        self.assistant_preview.hide()
        self.assistant_preview.settings_requested.connect(self._offer_mascot_settings)
        self.assistant_preview.dismiss_requested.connect(lambda: self.set_main_assistant_visible(False))

        self.minimize_button = ScaledIconButton(self.ui_root)
        self.minimize_button.setText("‒")
        self.minimize_button.setToolTip(tooltip_text(ui_text(self.current_interface_language, "minimize")))
        self.minimize_button.setStyleSheet(styled_transparent_button_qss(is_dark_theme(self.current_theme), theme=self.current_theme))
        self.minimize_button.clicked.connect(self.minimize_to_taskbar)

        self.document_button = ScaledIconButton(self.ui_root)
        self.document_button.setAccessibleName(
            doc_text(self.current_interface_language, "title")
        )
        self.document_button.setToolTip(
            tooltip_text(doc_text(self.current_interface_language, "title"))
        )
        self.document_button.setStyleSheet(styled_transparent_button_qss(is_dark_theme(self.current_theme), theme=self.current_theme))
        self.document_button.clicked.connect(
            lambda _checked=False: self.open_document_translation()
        )

        # Кнопка помощи (FAQ)
        self.help_button = ScaledIconButton(self.ui_root)
        from keyboard_navigation import text as keyboard_text
        self.help_button.setToolTip(tooltip_text(ui_text(self.current_interface_language, "help")
                                                + '\nF1 — ' + keyboard_text(self.current_interface_language, 'title')))
        self.help_button.setAccessibleDescription('F1 — ' + keyboard_text(self.current_interface_language, 'title'))
        self.help_button.setStyleSheet(styled_transparent_button_qss(is_dark_theme(self.current_theme), theme=self.current_theme))
        self.help_button.clicked.connect(self.show_help_dialog)
        self.update_help_icon()

        self.settings_button = ScaledIconButton(self.ui_root)
        self.settings_button.setToolTip(tooltip_text(INTERFACE_TEXT[self.current_interface_language]['settings']))
        self.settings_button.setStyleSheet(styled_transparent_button_qss(is_dark_theme(self.current_theme), theme=self.current_theme))
        self.settings_button.clicked.connect(self.show_settings)

        self.close_button = TitleCloseButton(self.ui_root)
        self.close_button.setText("×")
        self.close_button.setToolTip(tooltip_text(ui_text(self.current_interface_language, "close")))
        self.close_button.setAccessibleName(ui_text(self.current_interface_language, "close"))
        self.close_button.setStyleSheet(styled_transparent_button_qss(is_dark_theme(self.current_theme), theme=self.current_theme))
        self.close_button.clicked.connect(self.close)

        self._layout_title_buttons()
        self.show_main_screen()
        self.apply_theme()

    def _layout_title_buttons(self):
        """Keep the title bar controls aligned when the scaled canvas grows."""
        controls = ("title_bar", "flag_button", "theme_button", "document_button",
                    "help_button", "settings_button", "minimize_button", "close_button")
        if not all(hasattr(self, name) for name in controls):
            return
        size, gap = 30, 6
        left_inset, right_inset = 6, 10
        left = (self.flag_button, self.theme_button)
        right = (self.document_button, self.help_button, self.settings_button,
                 self.minimize_button, self.close_button)
        self.title_bar.setGeometry(0, 0, self.ui_root.width(), self.title_bar.height())
        right_width = len(right) * size + (len(right) - 1) * gap
        y = (self.title_bar.height() - size) // 2
        groups = ((left, left_inset),
                  (right, self.ui_root.width() - right_inset - right_width))
        for buttons, start in groups:
            for index, button in enumerate(buttons):
                button.setGeometry(start + index * (size + gap), y, size, size)
                button.setIconSize(QSize(20, 20) if button is self.flag_button else QSize(24, 24))
        self.assistant_preview.move(left_inset + len(left) * (size + gap), y)

    def create_tray_icon(self):
        self.tray_icon = QSystemTrayIcon(load_icon(resource_path("icons/icon.ico")), self)
        self.tray_icon.setToolTip(tooltip_text(APP_WINDOW_TITLE))
        self.update_tray_menu()
        self.tray_icon.activated.connect(self.on_tray_icon_activated)
        self.tray_icon.show()
        if platform_support.IS_MAC and QApplication.instance().platformName() == "cocoa":
            from macos_desktop import install_status_item_click_handler
            self._mac_status_click_monitor = install_status_item_click_handler(self.tray_icon)
        # GNOME has no tray unless an AppIndicator extension is installed, and
        # some window managers have none at all. Without this check the window
        # would hide into a tray that does not exist.
        self.tray_available = bool(QSystemTrayIcon.isSystemTrayAvailable())
        if not self.tray_available:
            logging.warning("System tray is unavailable at startup.")

    def has_tray(self):
        # Explorer can finish initializing after the login shortcut. Qt will
        # add the requested icon when the tray appears. Recheck on demand.
        if (platform_support.IS_WINDOWS and not getattr(self, 'tray_available', True)
                and getattr(self, 'tray_icon', None) is not None):
            self.tray_available = bool(QSystemTrayIcon.isSystemTrayAvailable())
        return bool(getattr(self, "tray_available", True))

    def _set_macos_dock_visible(self, visible):
        app = QApplication.instance()
        if platform_support.IS_MAC and app is not None and app.platformName() == "cocoa":
            if visible and getattr(self, '_mac_fullscreen_panel', None) is not None:
                return
            try:
                from macos_desktop import set_dock_visible
                set_dock_visible(visible)
            except Exception:
                logging.exception("Could not change macOS Dock visibility")

    def update_tray_menu(self):
        lang = self.current_interface_language
        previous_menu = getattr(self, "_tray_menu", None)
        tray_menu = QMenu(self)
        open_action = tray_menu.addAction(ui_text(lang, "tray_open"))
        # Leave native NSMenu tracking before changing the activation policy.
        open_action.triggered.connect(
            lambda: QTimer.singleShot(0, lambda: self.show_window_from_tray(force_show=True)))
        copy_action = tray_menu.addAction(ui_text(lang, "tray_copy"))
        copy_action.triggered.connect(self.launch_copy)
        translate_action = tray_menu.addAction(ui_text(lang, "tray_translate"))
        translate_action.triggered.connect(self.launch_translate)
        fullscreen_action = tray_menu.addAction(ui_text(lang, "tray_translate_screen"))
        fullscreen_action.triggered.connect(self.launch_fullscreen_translate)
        game_action = tray_menu.addAction(ui_text(lang, "tray_game_translate"))
        game_action.triggered.connect(self.launch_game_translate)
        from assistant_text import assistant_text
        assistant_visible = (self.config.get('desktop_assistant_enabled') is True
                             and not getattr(self, '_desktop_assistant_suppressed_until_restart', False))
        self._tray_assistant_action = tray_menu.addAction(
            assistant_text(lang, 'tray_hide' if assistant_visible else 'tray_show'))
        self._tray_assistant_action.triggered.connect(lambda: self.set_desktop_assistant_enabled(
            not (self.config.get('desktop_assistant_enabled') is True
                 and not getattr(self, '_desktop_assistant_suppressed_until_restart', False))))
        tray_menu.addSeparator()
        exit_action = tray_menu.addAction(ui_text(lang, "tray_exit"))
        exit_action.triggered.connect(self.exit_app)
        self.tray_icon.setContextMenu(tray_menu)
        self._tray_menu = tray_menu
        if previous_menu is not None:
            previous_menu.deleteLater()

    def on_tray_icon_activated(self, reason):
        if platform_support.IS_MAC and self.tray_icon.contextMenu() is not None:
            # Cocoa opens the menu on mouse press. Do not also toggle the main
            # window underneath it; its Open action restores the application.
            return
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window_from_tray()

    def show_window_from_tray(self, force_show=False):
        if getattr(self, "force_quit", False) is True:
            return
        if self.isVisible() and not force_show:
            if not self.has_tray():
                # Nothing to hide into: raise the window instead of losing it.
                self.raise_()
                self.activateWindow()
                return
            self.minimize_to_tray()
            return
        position = getattr(self, "_window_restore_position", None)
        if position is None:
            position = self.pos()
        native_mac = platform_support.IS_MAC and QApplication.instance().platformName() == "cocoa"
        if native_mac:
            from macos_desktop import (
                _other_application_is_fullscreen, main_window_position, prepare_summoned_window,
                restore_main_window_flags, show_main_panel_over_fullscreen,
            )
            try:
                if _other_application_is_fullscreen():
                    # Do not keep restoration work for a surface Qt is about to replace.
                    self._restore_mac_space_if_inactive()
                    show_main_panel_over_fullscreen(self, position)
                    self._window_restore_position = None
                    return
            except Exception:
                # A Space or display can vanish between querying WindowServer and
                # mapping the panel. Recover the same editable widget as a window.
                logging.exception("Could not present the translator in the active macOS Space")
            if self._mac_fullscreen_panel is not None:
                restore_main_window_flags(self)
                position = self.pos()
            if self._mac_summoned_window is None:
                # Inspect the front app's Space before changing our Dock/activation policy.
                try:
                    self._mac_summoned_window = prepare_summoned_window(self)
                except Exception:
                    logging.exception("Could not move the translator into the active macOS Space")
        self._set_macos_dock_visible(True)
        if native_mac:
            from macos_desktop import restore_minimized_window
            restore_minimized_window(self)
        else:
            self.setWindowState(Qt.WindowNoState)
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        if not native_mac:
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized | Qt.WindowActive)
        # Changing AppKit's activation policy may relocate a hidden Qt window.
        # Restoring from shadow mode must keep the position chosen by the user.
        if platform_support.IS_MAC:
            self.move(main_window_position(self, position) if native_mac else position)
        self._window_restore_position = None
        if sys.platform == "win32":
            try:
                hwnd = int(self.winId())
                ctypes.windll.user32.ShowWindow(hwnd, SW_SHOW)
                ctypes.windll.user32.ShowWindow(hwnd, SW_RESTORE)
                ctypes.windll.user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
        QTimer.singleShot(250, self._maybe_start_first_run_guide)

    def minimize_to_taskbar(self):
        """Minimize normally and remember where the toggle key should return."""
        if getattr(self, '_mac_fullscreen_panel', None) is not None:
            from macos_desktop import restore_main_window_flags
            restore_main_window_flags(self)
        self._window_hide_destination = "taskbar"
        if platform_support.IS_MAC and not self.isMinimized():
            self._window_restore_position = self.pos()
        self._set_macos_dock_visible(True)
        self.showMinimized()

    def _restore_hidden_mac_panel(self):
        if self.isHidden() and self._mac_fullscreen_panel is not None:
            from macos_desktop import restore_main_window_flags
            restore_main_window_flags(self)
            self._window_restore_position = self.pos()

    def _restore_mac_space_if_inactive(self, state=Qt.ApplicationInactive):
        original = getattr(self, '_mac_summoned_window', None)
        if original is not None and state != Qt.ApplicationActive:
            self._mac_summoned_window = None
            window, behavior, level = original
            try:
                window.setLevel_(level)
                window.setCollectionBehavior_(behavior)
            except Exception:
                logging.exception("Could not restore a previous macOS window after deactivation")

    def toggle_window_visibility(self):
        """Restore the app, or hide it back to its last destination.

        A window restored from the tray goes back to the tray.  A window
        restored from the taskbar minimizes back to the taskbar.  This avoids
        a surprising switch of behaviour every time the global hotkey is used.
        """
        if not self.isVisible() or bool(self.windowState() & Qt.WindowMinimized):
            self.show_window_from_tray(force_show=True)
            return
        if (platform_support.IS_MAC and QApplication.platformName() == 'cocoa'
                and self._mac_fullscreen_panel is None):
            from macos_desktop import main_window_needs_summon
            if main_window_needs_summon(self):
                self.show_window_from_tray(force_show=True)
                return
        if self._window_hide_destination == "tray" and self.has_tray():
            self.minimize_to_tray()
            return
        self.minimize_to_taskbar()

    def _periodic_update_check(self):
        if not getattr(self, '_update_flow_active', False):
            self._launch_update_checked = False
            self._maybe_check_updates_on_launch()

    def _maybe_check_updates_on_launch(self):
        """Ask the releases feed once per start, and stay quiet unless there is
        something to say.

        No dialog when the app is current, when the user skipped this version,
        or when updating is not ours to do (dev build, Microsoft Store)."""
        if getattr(self, "force_quit", False) or not self.config.get(
                "update_check_on_launch", DEFAULT_CONFIG["update_check_on_launch"]):
            return
        if not getattr(sys, "frozen", False) or portable_paths.is_windows_packaged():
            return
        if getattr(self, "_launch_update_checked", False):
            return
        self._launch_update_checked = True
        try:
            threading.Thread(target=self._launch_update_worker, daemon=True).start()
        except RuntimeError:
            self._launch_update_checked = False
            logging.getLogger(__name__).debug("Could not start the optional update check", exc_info=True)

    def _maybe_show_startup_news(self):
        """Show this announcement once, independently of app version changes.

        The dialog is non-blocking so startup, hotkeys and the tray are already
        usable. It remains modal to the main window so startup interactions do
        not compete for focus.
        """
        seen = self.config.get("last_seen_startup_news_id")
        # A legacy profile can still receive its first introduction. Once
        # dismissed, a new set of release notes must respect the opt-out.
        if (getattr(self, "force_quit", False) or seen == STARTUP_NEWS_ID
                or (seen and self.config.get("show_update_info") is False)):
            return
        current = getattr(self, "_startup_news_dialog", None)
        if current is not None:
            try:
                if current.isVisible():
                    return
            except RuntimeError:
                pass

        # Existing users get the same introduction and project links as a
        # fresh installation, rather than a second, plain "Got it" dialog.
        box = WelcomeDialog(self)
        self._startup_news_dialog = box

        def finish_announcement(_result):
            if getattr(self, "_startup_news_dialog", None) is box:
                self._startup_news_dialog = None
            box.deleteLater()
            QTimer.singleShot(150, self._maybe_start_first_run_guide)

        box.finished.connect(finish_announcement)
        box.open()

    def _launch_update_worker(self):
        try:
            if not platform_support.supports_in_app_update():
                return
            from settings_window import _check_desktop_update
            offer = _check_desktop_update(APP_VERSION)
        except Exception:
            # A start-up check is a courtesy; a failed one says nothing.
            return
        if offer['status'] == 'ready':
            self._launch_update_offer = offer
            self._launch_update_signal.emit(offer['latest_version'])

    def _settings_for_update(self):
        settings = self.settings_window or self._cached_settings_window
        if settings is None:
            from settings_window import SettingsWindow
            settings = self._cached_settings_window = SettingsWindow(self)
            settings.hide()
        return settings

    @QtCore.pyqtSlot(str)
    def _on_launch_update_found(self, latest_version):
        if not latest_version or getattr(self, "force_quit", False):
            return
        news = getattr(self, "_startup_news_dialog", None)
        if news is not None:
            try:
                if news.isVisible():
                    QTimer.singleShot(
                        800,
                        lambda version=latest_version: self._on_launch_update_found(version),
                    )
                    return
            except RuntimeError:
                pass
        if latest_version == str(self.config.get("skipped_update_version", "")):
            return
        if getattr(self, "_update_flow_active", False) or latest_version == getattr(self, "_last_offered_update", ""):
            return
        settings = self.settings_window or getattr(self, '_cached_settings_window', None)
        dialog = getattr(settings, '_update_progress', None)
        if isinstance(dialog, QDialog) and dialog.isVisible():
            return
        if QApplication.activeModalWidget() is not None:
            QTimer.singleShot(1500, lambda: self._on_launch_update_found(latest_version))
            return
        self._last_offered_update = latest_version
        # The offer has its own top-level window. Leave the user's main
        # window in the tray, minimized or on its current page.
        settings = self._settings_for_update()
        import update_dialog
        offer = getattr(self, '_launch_update_offer', {})
        if offer.get('latest_version') == latest_version:
            settings._on_update_check_result(json.dumps(offer))
        else:
            settings._update_offer = None
            update_dialog.result(settings, 'launch_prompt', latest=latest_version, current=APP_VERSION)
        dialog = update_dialog.dialog_for(settings)

        def skip():
            try_save_preferences(self, {"skipped_update_version": latest_version}, keep_for_session=True)
            dialog.reject()

        dialog.set_skip(skip)

    def _show_pending_update_failure(self):
        if getattr(self, "force_quit", False):
            return
        from pathlib import Path
        path = Path(get_data_file("update-failure.txt"))
        if not path.is_file():
            return
        try:
            error = path.read_text(encoding="utf-8")[:4000]
            path.unlink()
        except OSError:
            return
        self._settings_for_update()._on_update_failed(error)

    def _maybe_start_first_run_guide(self):
        if getattr(self, "force_quit", False):
            return
        news = getattr(self, "_startup_news_dialog", None)
        if news is not None:
            try:
                if news.isVisible():
                    QTimer.singleShot(300, self._maybe_start_first_run_guide)
                    return
            except RuntimeError:
                pass
        if not self.isVisible():
            return
        if platform_support.IS_MAC and not LAYOUT_EDITOR_MODE:
            from macos_permissions import maybe_show_permissions
            if maybe_show_permissions(self):
                return
        if not self.config.get("first_run_guide_pending", DEFAULT_CONFIG["first_run_guide_pending"]):
            return
        if self.config.get("first_run_guide_completed", DEFAULT_CONFIG["first_run_guide_completed"]):
            return
        if self._guide_active:
            return
        if not self.isVisible():
            return
        self._guide_active = True
        self._guide_step_index = 0
        self._schedule_guide_step(0)

    def _schedule_guide_step(self, delay_ms=0):
        if not self._guide_active:
            return
        self._guide_step_timer.stop()
        self._guide_step_timer.start(max(0, int(delay_ms)))

    def _guide_steps(self):
        language = self.current_interface_language
        reference = [*GUIDE_TEXT.get(language, GUIDE_TEXT['en'])["steps"],
                     *guide_text(language)["steps"]]
        steps = onboarding_steps(language, reference)
        if platform_support.IS_LINUX:
            steps = [step for step in steps if step[0] not in CHAT_STEPS]
        return steps

    def _guide_current_action(self):
        steps = self._guide_steps()
        if not steps or self._guide_step_index >= len(steps):
            return None
        return steps[self._guide_step_index][0]

    def _guide_target_widget(self, action):
        if action == 'chat_languages':
            return getattr(self, 'hotkey_source_combo', None)
        if action == "language":
            return getattr(self, "flag_button", None)
        if action == "theme":
            return getattr(self, "theme_button", None)
        if action == "help":
            return getattr(self, "help_button", None)
        if action in ("settings", "back_home"):
            return getattr(self, "settings_button", None)
        if action == "shortcut_overview":
            return getattr(self, "hotkey_mode_combo", None)
        if action.startswith("shortcut_"):
            key = action.removeprefix("shortcut_")
            return (getattr(self, "main_hotkey_references", None) or {}).get(key)
        if action == "document_translation":
            return getattr(self, "main_image_button", None)
        if action == "main_translate":
            return getattr(self, "translate_button", None)
        if action == "shadow_mode":
            return getattr(self, "start_button", None)

        settings_window = getattr(self, "settings_window", None)
        if settings_window is None:
            return None
        if action in GUIDE_SETTING_STEPS:
            return getattr(settings_window, GUIDE_SETTING_STEPS[action][0], None)
        if action == 'companion_settings':
            return getattr(settings_window, 'desktop_assistant_checkbox', None)
        if action == "ocr_engine":
            return getattr(settings_window, "ocr_engine_combo", None)
        if action == "translator":
            return getattr(settings_window, "translator_combo", None)
        if action == "result_window":
            return getattr(settings_window, "result_window_control", None)
        if action == "result_text":
            return getattr(settings_window, "translation_font_control", None)
        if action == "result_behavior":
            return getattr(settings_window, "close_result_on_outside_click_checkbox", None)
        if action == "api_connections":
            return getattr(settings_window, "translation_api_button", None)
        if action == "selection_behavior":
            return getattr(settings_window, "selection_mode_button", None)
        if action == "language_packages":
            return getattr(settings_window, "translation_offline_button", None)
        if action == "hotkeys":
            return getattr(settings_window, "hotkeys_button", None)
        if action == "actions_panel":
            return getattr(settings_window, "settings_action_panel", None)
        if action == "settings_page_updates":
            dots = getattr(settings_window, "settings_page_dots", ())
            return dots[1] if len(dots) > 1 else None
        if action == "ocr_behavior":
            return getattr(settings_window, "settings_ocr_page", None)
        if action == "export_settings":
            return getattr(settings_window, "export_settings_btn", None)
        if action == "import_settings":
            return getattr(settings_window, "import_settings_btn", None)
        if action == "bug_report":
            return getattr(settings_window, "create_bug_report_btn", None)
        if action == "settings_page_game":
            dots = getattr(settings_window, "settings_page_dots", ())
            return dots[2] if len(dots) > 2 else None
        if action == "game_controls":
            return getattr(settings_window, "game_language_controls", None)
        if action == "settings_page_main":
            dots = getattr(settings_window, "settings_page_dots", ())
            return dots[0] if dots else None
        return None

    def _prepare_guide_settings_page(self, action):
        # Recover the correct screen when the user explored elsewhere. Suppress
        # completion signals emitted while rebuilding or selecting a page.
        self._guide_preparing = True
        changed = False
        try:
            settings = getattr(self, "settings_window", None)
            main_action = (action in {'settings', 'language', 'theme', 'chat_languages',
                                     'document_translation', 'main_translate'}
                           or action.startswith('shortcut_'))
            if main_action:
                if settings is not None:
                    self.show_main_screen()
                    changed = True
            else:
                if settings is None or getattr(settings, "_secondary_view_kind", None):
                    self.show_settings()
                    changed = True
                settings = self.settings_window
                page = GUIDE_SETTING_STEPS.get(action, (None, None, None))[1]
                if action in {"translator", "result_behavior", "result_window", "selection_behavior"}:
                    page = PAGE_TRANSLATION
                elif action in {'language_packages', 'api_connections'}:
                    page = PAGE_APPLICATION
                elif action in {"ocr_engine", "ocr_behavior"}:
                    page = PAGE_OCR
                elif action in {"hotkeys", "result_text"}:
                    page = PAGE_APPLICATION
                elif action == "game_controls":
                    page = PAGE_DYNAMIC
                elif action == 'companion_settings':
                    page = PAGE_COMPANION
                if page is not None and settings._settings_page_index != page:
                    settings._set_settings_page(page)
                    changed = True
                if action in {"actions_panel", "export_settings", "import_settings", "bug_report"}:
                    settings._set_settings_page(PAGE_APPLICATION)
                    changed = True
            if not main_action and settings is not None:
                target = self._guide_target_widget(action)
                if target is not None:
                    from settings_categories import reveal
                    reveal(settings, target)
            if action == 'chat_languages':
                combo = self.hotkey_mode_combo
                index = combo.findData('replace')
                if combo.currentIndex() != index and index >= 0:
                    combo.setCurrentIndex(index)
            self.main_layout.activate()
            if getattr(self, "settings_window", None) is not None:
                self.settings_window.layout().activate()
        finally:
            self._guide_preparing = False
        return changed

    def _guide_setting_ready(self, action):
        if action == "result_window":
            return not result_window_hidden_modes(self.config)
        if action in GUIDE_SETTING_STEPS:
            desired = GUIDE_SETTING_STEPS[action][2]
            return bool(self.config.get(action, DEFAULT_CONFIG.get(action))) == desired
        return False

    def _complete_guide_setting(self, key):
        if key in GUIDE_SETTING_STEPS:
            self._complete_guide_step(key)

    def _guide_navigate(self, action):
        if action == "settings":
            self.show_settings()
        elif action == "back_home":
            self.show_main_screen()
        elif action.startswith("settings_page_"):
            page = {"settings_page_main": PAGE_APPLICATION, "settings_page_updates": PAGE_TRANSLATION,
                    "settings_page_game": PAGE_DYNAMIC}[action]
            self.settings_window._set_settings_page(page)

    def _apply_guide_step(self):
        if not self._guide_active:
            self._hide_guide_bubble()
            return
        action = self._guide_current_action()
        if not self._guide_primary_btn.isEnabled() or self._guide_waiting_action != action:
            return
        recommendation = action in GUIDE_SETTING_STEPS or action == "result_window"
        if recommendation and not self._guide_setting_ready(action):
            target = self._guide_target_widget(action)
            if action == "result_window":
                target.set_checked_modes(RESULT_WINDOW_MODES)
                self.settings_window._save_result_window_modes()
            else:
                # click() uses the same persistence/backend path as a real
                # checkbox click, including verifying OS autostart registration.
                target.click()
            if self._guide_current_action() != action:
                return  # The setting's saved signal already advanced once.
            if not self._guide_setting_ready(action):
                self._guide_hint.setText(setup_labels(self.current_interface_language)["failed"])
                self._position_guide_bubble(target)
                return
        self._complete_guide_step(action)
        self._guide_navigate(action)

    def _show_guide_step(self):
        if not self._guide_active:
            return
        steps = self._guide_steps()
        if self._guide_step_index >= len(steps):
            self._finish_first_run_guide()
            return
        action, title, body = steps[self._guide_step_index]
        from PyQt5 import sip
        settings = getattr(self, 'settings_window', None)
        manager = getattr(settings, '_language_manager_dialog', None)
        if manager is not None and not sip.isdeleted(manager) and manager.isVisible():
            self._hide_guide_bubble()
            return
        if getattr(self, '_interface_language_picker', None) is not None:
            self._hide_guide_bubble()
            return
        settings = getattr(self, "settings_window", None)
        if action == "back_home" and getattr(settings, "_secondary_view_kind", None) == "hotkeys":
            # Let the user finish editing shortcuts unobstructed. Home resumes
            # the tour through its normal completion signal.
            self._guide_waiting_action = action
            self._hide_guide_bubble()
            return
        if action == 'shortcut_replace' and getattr(settings, '_secondary_view_kind', None) == 'hotkeys':
            # Editing a shortcut is part of this task. Never rebuild the home
            # page over the editor; returning from it restores the same card.
            self._hide_guide_bubble()
            return
        if self._prepare_guide_settings_page(action):
            # Newly shown children receive their final Qt layout on the next
            # event turn. Measure only then, never from stale/default geometry.
            self._schedule_guide_step(0)
            return
        target = self._guide_target_widget(action)
        if target is None or not target.isVisible():
            self._schedule_guide_step(250)
            return
        self._highlight_guide_target(target, action)
        self._ensure_guide_bubble()
        labels = setup_labels(self.current_interface_language)
        self._guide_bubble.set_dark(is_dark_theme(self.current_theme))
        chapter = ('startup' if action in {'language', 'theme'} else
                   'translation' if action in CHAT_STEPS else
                   'capture' if action in {'shortcut_ocr', 'shortcut_fullscreen', 'shortcut_selection'} else
                   'dynamic' if action == 'game_controls' else 'finish')
        self._guide_bubble.chapter.setText(labels[chapter])
        if action in {'language', 'theme'}:
            from guide_scenarios import APPEARANCE_CHAPTER
            self._guide_bubble.chapter.setText(APPEARANCE_CHAPTER[self.current_interface_language])
        self._guide_progress.setText(f"{self._guide_step_index + 1} / {len(steps)}")
        self._guide_bubble.progress_bar.setRange(0, len(steps))
        self._guide_bubble.progress_bar.setValue(self._guide_step_index + 1)
        if action in GUIDE_SETTING_STEPS and action != 'replace_selection_select_all':
            title = target.text()
        if platform_support.IS_LINUX:
            bodies = GUIDE_LINUX_BODIES.get(self.current_interface_language, GUIDE_LINUX_BODIES["en"])
            body = bodies.get(action, body)
        self._guide_title.setText(title)
        if action == 'shortcut_replace':
            from guide_scenarios import chat_shortcut_body
            body = chat_shortcut_body(self.current_interface_language)
        self._guide_body.setText(body)
        recommendation = action in GUIDE_SETTING_STEPS or action == "result_window"
        ready = self._guide_setting_ready(action)
        desired = GUIDE_SETTING_STEPS.get(action, (None, None, True))[2]
        if recommendation:
            hint = labels["ready" if ready else "recommended" if desired else "recommended_off"]
            primary = labels["next" if ready else "enable" if desired else "disable"]
        else:
            hint = labels["inspect"]
            primary = labels["open" if action in {"settings", "back_home"} or action.startswith("settings_page_") else "next"]
            if action == "settings":
                primary = GUIDE_SETUP_INTRO.get(self.current_interface_language, GUIDE_SETUP_INTRO["en"])[2]
        self._guide_hint.setText(hint)
        if action == 'replace_selection_select_all':
            self._guide_hint.setText(settings_text(self.current_interface_language, 'replace_select_all'))
            primary = onboarding_copy(self.current_interface_language)[11]
        elif action in {'language', 'theme', 'chat_languages', 'companion_settings'}:
            self._guide_hint.setText(GUIDE_TEXT.get(self.current_interface_language, GUIDE_TEXT['en'])['click_hint'])
        shortcut_keys = {'shortcut_replace': 'translate_replace_selection_hotkey',
                         'shortcut_ocr': 'translate_hotkey',
                         'shortcut_fullscreen': 'fullscreen_translate_hotkey',
                         'shortcut_selection': 'translate_selection_hotkey',
                         'game_controls': 'game_translate_hotkey'}
        if action in shortcut_keys:
            key = str(self.config.get(shortcut_keys[action], '') or '').strip()
            self._guide_hint.setText(key or settings_text(self.current_interface_language, 'hotkeys'))
        self._guide_hint.show()
        self._guide_skip_btn.setText(onboarding_copy(self.current_interface_language)[12])
        self._guide_skip_btn.setVisible(action == 'replace_selection_select_all')
        self._guide_skip_btn.setEnabled(True)
        self._guide_primary_btn.setText(primary)
        self._guide_primary_btn.setEnabled(True)
        self._guide_bubble.close_button.setToolTip(labels["close"])
        self._guide_bubble.close_button.setAccessibleName(labels["close"])
        self._position_guide_bubble(target)
        self._guide_bubble.show()
        self._guide_bubble.raise_()

    def _ensure_guide_bubble(self):
        if self._guide_bubble is not None:
            return
        self._guide_bubble = SetupGuideCard(getattr(self, 'ui_root', self))
        self._guide_bubble.set_companion(QPixmap(resource_path('icons/onboarding/click-guide.png')))
        self._guide_progress = self._guide_bubble.progress
        self._guide_title = self._guide_bubble.title
        self._guide_body = self._guide_bubble.body
        self._guide_hint = self._guide_bubble.hint
        self._guide_skip_btn = self._guide_bubble.skip_button
        self._guide_primary_btn = self._guide_bubble.primary_button
        self._guide_skip_btn.clicked.connect(self.skip_current_guide_step)
        self._guide_primary_btn.clicked.connect(self._apply_guide_step)
        self._guide_bubble.close_button.clicked.connect(self.skip_first_run_guide)

    def _position_guide_bubble(self, target):
        self._guide_bubble.place(self._guide_target_rect(target))

    def _guide_target_rect(self, target):
        if self._guide_current_action() == 'chat_languages':
            root = getattr(self, 'ui_root', self)
            rect = QtCore.QRect()
            for widget in (self.hotkey_mode_combo, self.hotkey_source_combo,
                           self.hotkey_target_combo, self.hotkey_language_swap):
                rect = rect.united(QtCore.QRect(widget.mapTo(root, QtCore.QPoint()), widget.size()))
            return rect
        rect = target.rect()
        if isinstance(target, QCheckBox):
            # A grid cell may span the whole window. Highlight the actual
            # checkbox and caption, leaving unused cell space for the card.
            rect.setWidth(min(rect.width(), target.sizeHint().width()))
            if target.isRightToLeft():
                rect.moveRight(target.rect().right())
        return rect.translated(target.mapTo(getattr(self, 'ui_root', self), QtCore.QPoint()))

    def _highlight_guide_target(self, target, action):
        if self._guide_target_animation is not None:
            try:
                self._guide_target_animation.stop()
            except Exception:
                pass
            self._guide_target_animation = None
        if self._guide_effect_widget is not None and self._guide_effect_widget is not target:
            try:
                self._guide_effect_widget.removeEventFilter(self)
                self._guide_effect_widget.setGraphicsEffect(None)
            except Exception:
                pass
        self._guide_effect_widget = target
        self._guide_waiting_action = action

        try:
            target.removeEventFilter(self)
        except Exception:
            pass

        # No glow here any more. It was a blurred drop shadow animated in a
        # forever loop, re-rendered in software on every frame for as long as the
        # guide was on screen — and since the spotlight dims everything around
        # the target, the glow it used to draw is not even visible. The ring the
        # spotlight paints does the same job for the cost of a stroked rectangle.
        self._spotlight_guide_target(target)

    def _spotlight_guide_target(self, target):
        if self._guide_spotlight is None:
            self._guide_spotlight = GuideSpotlight(getattr(self, 'ui_root', self))
        rect = self._guide_target_rect(target)
        self._guide_spotlight.spotlight(rect)
        # The card explains the step, so it stays above the dimming.
        if self._guide_bubble is not None:
            self._guide_bubble.raise_()

    def _clear_guide_spotlight(self):
        if self._guide_spotlight is not None:
            self._guide_spotlight.clear()

    def _complete_guide_step(self, action):
        if not self._guide_active or getattr(self, "_guide_preparing", False):
            return
        if action != self._guide_current_action() or action != self._guide_waiting_action:
            return
        if (action in GUIDE_SETTING_STEPS or action == "result_window") and not self._guide_setting_ready(action):
            return
        self._advance_guide_step()

    def _advance_guide_step(self):
        # Both buttons describe the old step until the next card is rendered.
        for name in ("_guide_skip_btn", "_guide_primary_btn"):
            button = getattr(self, name, None)
            if button is not None:
                button.setEnabled(False)
        self._guide_step_index += 1
        self._schedule_guide_step(120)

    def skip_current_guide_step(self):
        if not self._guide_active:
            return
        button = getattr(self, "_guide_skip_btn", None)
        if button is not None and not button.isEnabled():
            return
        action = self._guide_current_action()
        if action == 'replace_selection_select_all':
            # Skip the whole chat scenario without changing a saved preference.
            actions = [step[0] for step in self._guide_steps()]
            self._guide_step_index = actions.index('shortcut_replace')
        self._advance_guide_step()
        self._guide_navigate(action)

    def skip_first_run_guide(self):
        try_save_preferences(self, {"first_run_guide_completed": True, "first_run_guide_pending": False},
                             keep_for_session=True)
        self._guide_active = False
        self._guide_waiting_action = None
        self._guide_step_timer.stop()

        if self._guide_effect_widget is not None:
            try:
                self._guide_effect_widget.removeEventFilter(self)
                self._guide_effect_widget.setGraphicsEffect(None)
            except Exception:
                pass
        self._guide_effect_widget = None

        if self._guide_target_animation is not None:
            try:
                self._guide_target_animation.stop()
            except Exception:
                pass
            self._guide_target_animation = None
        self._clear_guide_spotlight()

        if self._guide_bubble is not None:
            self._guide_bubble.hide()

    def _finish_first_run_guide(self):
        if not self._guide_active:
            return
        self.skip_first_run_guide()
        self._ensure_guide_bubble()
        labels = setup_labels(self.current_interface_language)
        self._guide_bubble.set_dark(is_dark_theme(self.current_theme))
        self._guide_bubble.chapter.setText(labels["completed"])
        # Progress measures steps, not how many optional settings were enabled.
        step_count = len(self._guide_steps())
        self._guide_progress.setText(f"{step_count} / {step_count}")
        self._guide_bubble.progress_bar.setRange(0, step_count)
        self._guide_bubble.progress_bar.setValue(step_count)
        self._guide_title.setText(labels["done"])
        self._guide_body.setText(onboarding_copy(self.current_interface_language)[10])
        self._guide_hint.hide()
        self._guide_skip_btn.hide()
        self._guide_primary_btn.setText(labels["finish_button"])
        self._guide_primary_btn.setEnabled(True)
        self._guide_bubble.place()
        self._guide_bubble.show()
        self._guide_bubble.raise_()

    def _hide_guide_bubble(self):
        self._clear_guide_spotlight()
        if self._guide_bubble is not None:
            self._guide_bubble.hide()

    def eventFilter(self, watched, event):
        picker = getattr(self, '_interface_language_picker', None)
        if picker is not None:
            if (watched is getattr(self, 'main_text_section', None)
                    and event.type() in (QtCore.QEvent.Move, QtCore.QEvent.Resize)):
                QTimer.singleShot(0, self._position_interface_language_picker)
            elif event.type() == QtCore.QEvent.WindowDeactivate and watched is self:
                self._close_interface_language_picker(restore_focus=False)
            elif event.type() == QtCore.QEvent.MouseButtonPress and isinstance(watched, QWidget):
                if watched.window() is self.ui_root:
                    point = widget_global_point(watched, event.pos())
                elif watched.window() is self:
                    point = event.globalPos()
                else:
                    return super().eventFilter(watched, event)
                in_panel = widget_global_rect(picker).contains(point)
                in_flag = widget_global_rect(self.flag_button).contains(point)
                if not (in_panel or in_flag):
                    # Let the same click reach its original target once.
                    self._close_interface_language_picker(restore_focus=False)
        return super().eventFilter(watched, event)

    def nativeEvent(self, eventType, message):
        event_name = bytes(eventType).decode("utf-8", "ignore") if isinstance(eventType, (bytes, bytearray, QtCore.QByteArray)) else str(eventType)
        if _SHOW_WINDOW_MESSAGE_ID and event_name in ("windows_generic_MSG", "windows_dispatcher_MSG"):
            try:
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == _SHOW_WINDOW_MESSAGE_ID:
                    QTimer.singleShot(0, _show_running_instance)
                    return True, 0
            except Exception:
                pass
        return super().nativeEvent(eventType, message)

    def _start_external(self, script_or_exe, *args):
        """Launch helper that works both in dev (python script) and frozen (exe)."""
        if getattr(sys, 'frozen', False):
            # В собранной версии просто перезапускаем тот же exe с нужным параметром
            subprocess.Popen([sys.executable, *args])
        else:
            # В режиме разработки запускаем python-скрипт
            subprocess.Popen([sys.executable, script_or_exe, *args])

    def handle_shortcut_command(self, command):
        """Run a command sent by a desktop shortcut through the command socket.

        Linux has no in-app global hotkeys (see single_instance.py), so the user
        binds `clickntranslate --ocr` and friends in their desktop environment.
        The command arrives on the socket thread and is handed to the UI thread
        through the same dispatcher the Windows hotkey listeners use.
        """
        actions = {
            "show": lambda: _show_running_instance(),
            "quit": _request_running_instance_exit,
            "toggle": self.toggle_window_visibility,
            "ocr": self.launch_ocr,
            "copy": self.launch_copy,
            "translate": self.launch_translate,
            "fullscreen": self.launch_fullscreen_translate,
            "selection": self.launch_translate_selection,
            "game": self.launch_game_translate,
            "radial-menu": self.show_radial_menu,
            "repeat-area": getattr(self, "launch_repeat_area", None),
        }
        callback = actions.get(str(command or "").strip())
        if callback is None:
            logging.warning(f"Ignoring unknown shortcut command: {command!r}")
            return
        logging.info(f"Shortcut command received: {command}")
        hotkey_dispatcher.triggered.emit(callback)

    def launch_ocr(self):
        if not self._ensure_capture_permission():
            return
        print("launch_ocr called")
        if hasattr(self, "source_lang"):
            src_text = self.source_lang.currentText().lower()
            lang = "en" if ("english" in src_text or "английский" in src_text) else "ru"
        else:
            lang = self.config.get("ocr_language", self.current_interface_language)
        try:
            # Lazy import to avoid startup penalty
            from ocr import run_screen_capture
            self.hide()
            # run overlay in current QApplication (non-blocking)
            run_screen_capture(mode="ocr")
        except Exception as e:
            print(f"Error launching OCR: {e}")
            # fallback to previous behavior
            if getattr(sys, 'frozen', False):
                self._start_external("ocr.py", "ocr", lang)
            else:
                self._start_external("ocr.py", lang)
            self.hide()

    def launch_copy(self):
        if not self._ensure_capture_permission():
            return
        print("launch_copy called")
        try:
            from ocr import run_screen_capture
            # Проверяем настройку - сворачивать ли окно
            if not self.config.get("keep_visible_on_ocr", False):
                self.hide()
            run_screen_capture(mode="copy")
        except Exception as e:
            print(f"Error launching copy: {e}")
            if getattr(sys, 'frozen', False):
                self._start_external("ocr.py", "copy")
            else:
                self._start_external("ocr.py", "copy")
            if not self.config.get("keep_visible_on_ocr", False):
                self.hide()

    def launch_translate(self):
        if not self._ensure_capture_permission():
            return
        print("launch_translate called")
        try:
            from ocr import run_screen_capture
            # Проверяем настройку - сворачивать ли окно
            if not self.config.get("keep_visible_on_ocr", False):
                self.hide()
            run_screen_capture(mode="translate")
        except Exception as e:
            print(f"Error launching translate: {e}")
            if getattr(sys, 'frozen', False):
                self._start_external("ocr.py", "translate")
            else:
                self._start_external("ocr.py", "translate")
            if not self.config.get("keep_visible_on_ocr", False):
                self.hide()

    def launch_repeat_area(self):
        if not self._ensure_capture_permission():
            return
        from ocr import run_screen_capture
        if not self.config.get("keep_visible_on_ocr", False):
            self.hide()
        run_screen_capture(mode="translate", repeat=True)

    def launch_fullscreen_translate(self):
        if not self._ensure_capture_permission():
            return
        print("launch_fullscreen_translate called")
        try:
            from ocr import run_fullscreen_translate
            from mode_coordinator import defer_mode_request, mode_request_is_current
            token = defer_mode_request("fullscreen")
            if token is None:
                return
            if not self.config.get("keep_visible_on_ocr", False):
                self.hide()

            def _do_translate():
                if not mode_request_is_current(token):
                    return
                try:
                    run_fullscreen_translate()
                except Exception as e:
                    print(f"Error in fullscreen translate: {e}")
                    import traceback
                    traceback.print_exc()

            # Small delay to ensure window is hidden before screenshot
            QTimer.singleShot(150, _do_translate)
        except Exception as e:
            print(f"Error launching fullscreen translate: {e}")
            import traceback
            traceback.print_exc()

    def launch_game_translate(self):
        """Toggle the game workflow selected in Settings."""
        if not self._ensure_capture_permission():
            return
        try:
            from game_mode import game_mode_active, toggle_game_mode
            from mode_coordinator import defer_mode_request, mode_request_is_current
            token = defer_mode_request("game")
            if token is None:
                return

            already_active = game_mode_active()
            if not already_active and getattr(QApplication.instance(), '_area_result_card', None) is not None:
                from area_result import close_card
                close_card()
            if not already_active and not self.config.get("keep_visible_on_ocr", False):
                self.hide()
            # Give the game focus back before binding the region to its window.
            def start_if_current():
                if mode_request_is_current(token):
                    toggle_game_mode()
            QTimer.singleShot(0 if already_active else 180, start_if_current)
        except Exception:
            logging.exception("Could not launch dynamic translation")

    def _ensure_capture_permission(self):
        if platform_support.IS_MAC:
            from macos_desktop import ensure_permission
            return ensure_permission("screen", self, self.current_interface_language)
        return True

    # Signal to show/hide status tooltip
    _show_status_signal = QtCore.pyqtSignal(str)
    _hide_status_signal = QtCore.pyqtSignal()

    def _init_status_tooltip(self):
        """Initialize floating status tooltip."""
        from styled_dialogs import CopyNotificationPopup
        # Window flags keep these native surfaces separate even while the
        # owner is hidden; QObject ownership disposes timers and styles safely.
        self._copy_notice = CopyNotificationPopup(self)
        self._status_label = StatusPopup(self)
        self._status_label.hide()
        self._status_dismiss = QTimer(self)
        self._status_dismiss.setSingleShot(True)
        self._status_dismiss.timeout.connect(self._on_hide_status)
        from copy_feedback import register_copy_feedback
        register_copy_feedback(self)
        self._show_status_signal.connect(self._on_show_status)
        self._hide_status_signal.connect(self._on_hide_status)

    def _on_show_status(self, text):
        if getattr(self, "force_quit", False):
            return
        self._status_dismiss.stop()
        self._status_label.show_status(text)

    def _on_hide_status(self):
        self._status_dismiss.stop()
        self._status_label.hide()

    @QtCore.pyqtSlot(str)
    def _show_copy_notification(self, language_code="", force=False):
        if getattr(self, "force_quit", False):
            return
        if not force and not bool(self.config.get("notifications", False)):
            return
        lang = normalize_interface_language(
            language_code or self.current_interface_language
        )
        message = TRANSLATION_RESULT_DIALOG_TEXT.get(
            lang, TRANSLATION_RESULT_DIALOG_TEXT["en"]
        )["copied"]
        self._copy_notice.show_message(message, anchor=QApplication.activeWindow())

    def _preview_copy_notification(self):
        """Show where copy feedback appears without pretending text was copied."""
        from settings_window import settings_text
        self._copy_notice.show_message(
            settings_text(self.current_interface_language, 'copy_notification_preview'),
            anchor=self)

    @QtCore.pyqtSlot(str)
    def _show_copy_failure(self, language_code=''):
        if getattr(self, "force_quit", False):
            return
        lang = normalize_interface_language(language_code or self.current_interface_language)
        self._copy_notice.show_message(TRANSLATION_RESULT_DIALOG_TEXT[lang]['copy_failed'],
                                       anchor=QApplication.activeWindow(), success=False)

    def _read_primary_selection(self):
        """Read a manually requested PRIMARY on Wayland or X11 in the worker."""
        from selection_platform import read_primary_selection
        return read_primary_selection(use_qt=False, explicit=True)

    @_selection_hotkey
    def launch_translate_selection(self, expected_target=None, **request_options):
        """Translate selected text without ever modifying the source application."""
        return self._launch_translate_selection(replace_selection=False, expected_target=expected_target,
                                               **request_options)

    @_selection_hotkey
    def launch_translate_replace_selection(self, expected_target=None, **request_options):
        """Translate selected text and safely replace that exact selection on Windows."""
        return self._launch_translate_selection(replace_selection=True, expected_target=expected_target,
                                               **request_options)

    def _launch_translate_selection(self, replace_selection=False, preloaded_text=None, expected_target=None,
                                    *, _request_token=None, _hotkey_window=None):
        """Shared selected-text workflow used by the safe and replacement hotkeys."""
        if getattr(self, "force_quit", False):
            return False
        preloaded = str(preloaded_text or "").strip()
        if platform_support.IS_MAC and not preloaded:
            from macos_desktop import ensure_permission
            if not ensure_permission("accessibility", self, self.current_interface_language):
                return False
        from mode_coordinator import cancel_deferred_mode_request
        cancel_deferred_mode_request()
        print("launch_translate_selection called")
        source_code, target_code = (
            self._replace_selected_text_translation_pair()
            if replace_selection
            else self._selected_text_translation_pair()
        )
        replace_selection = bool(replace_selection and (platform_support.IS_WINDOWS or platform_support.IS_MAC))
        if platform_support.IS_LINUX and not preloaded and (_request_token is None or not _request_token.is_set()):
            # Pin the selection before scheduling the worker. QClipboard belongs
            # to the GUI thread and the user may select something else meanwhile.
            from selection_platform import read_qt_primary_selection
            preloaded = read_qt_primary_selection()
        if platform_support.IS_WINDOWS and (replace_selection or not preloaded):
            # Lazy preparation on the GUI thread; no model or automation
            # object is started at application launch or in a pool worker.
            from windows_selection import prepare_windows_selection
            prepare_windows_selection()
        # Pin the source of a hotkey before its worker starts waiting for modifiers.
        selection_window = expected_target if expected_target is not None else _hotkey_window
        clipboard_formats = None
        if (platform_support.IS_WINDOWS or platform_support.IS_MAC) and (replace_selection or not preloaded):
            from clipboard_formats import application_clipboard_formats
            clipboard_formats = application_clipboard_formats()
        if selection_window is None and (replace_selection or not preloaded):
            if platform_support.IS_WINDOWS:
                selection_window = _windows_foreground_window()
            elif platform_support.IS_MAC:
                from macos_desktop import foreground_target
                try:
                    selection_window = foreground_target()
                except Exception:
                    logging.debug("Could not identify the macOS selection window", exc_info=True)

        # A visible dialog can auto-copy on the GUI thread. A hidden one copies
        # from this worker. Both must respect copies made during translation.
        watch_clipboard = (not replace_selection and (platform_support.IS_WINDOWS or platform_support.IS_MAC)
                           and (self.config.get("copy_translated_text", False)
                                or result_window_hidden_for(self.config, "selection")))
        original_sequence = _clipboard_sequence_number() if watch_clipboard else None

        def _do_copy_and_translate():
            from PyQt5 import sip
            lang = self.config.get("interface_language", "ru")
            clipboard_preservation = None
            published_sequence = None
            translation_received = False
            edit_target = None
            keep_newer_clipboard = False
            copy_sequence = original_sequence

            def owner_closed():
                # Qt can keep the Python wrapper alive during final teardown.
                # A hotkey request has no companion cancellation token.
                return ((isinstance(self, QtCore.QObject) and sip.isdeleted(self))
                        or getattr(self, "force_quit", False))

            def request_cancelled():
                return owner_closed() or (_request_token is not None and _request_token.is_set())

            def show_status(message):
                if request_cancelled():
                    return
                if _request_token is not None:
                    self._companion_selection_status_signal.emit(_request_token, message)
                else:
                    self._show_status_signal.emit(message)

            def hide_status():
                if not request_cancelled():
                    if _request_token is not None:
                        self._companion_selection_hide_status_signal.emit(_request_token)
                    else:
                        self._hide_status_signal.emit()

            def show_result(*payload):
                if request_cancelled():
                    return
                sequence = copy_sequence if payload[1] else None
                delivery = getattr(self, '_companion_selection_result_signal', None)
                if delivery is not None and (_request_token is not None or sequence is not None):
                    delivery.emit(_request_token, (sequence, payload))
                else:
                    self._show_selection_signal.emit(*payload)

            def restore_captured_clipboard(force=False):
                restore_enabled = bool(
                    self.config.get("restore_clipboard_after_selection", False)
                )
                if (
                    (platform_support.IS_WINDOWS or platform_support.IS_MAC)
                    and clipboard_preservation is not None
                    and (force or restore_enabled)
                ):
                    clipboard_preservation.restore()

            def stop_capture(message):
                restore_captured_clipboard(force=True)
                show_status(message)
                time.sleep(1.5)
                hide_status()
                return False

            def reject_focus_change():
                from assistant_text import assistant_text
                return stop_capture(assistant_text(lang, 'selection_focus_lost'))

            def expected_target_is_active():
                if request_cancelled():
                    restore_captured_clipboard(force=True)
                    return False
                try:
                    if platform_support.IS_WINDOWS:
                        matches = bool(selection_window) and _windows_foreground_window() == selection_window
                    elif platform_support.IS_MAC:
                        from macos_desktop import same_foreground_target
                        matches = selection_window is not None and same_foreground_target(selection_window)
                    else:
                        return True  # Linux reads PRIMARY without simulating Ctrl+C.
                except Exception:
                    matches = False
                if matches:
                    return True
                return reject_focus_change()

            def reject_editor_target():
                from selection_safety_text import edit_target_unavailable
                return stop_capture(edit_target_unavailable(lang))

            def editor_is_active():
                if edit_target is None or _windows_edit_target(selection_window) == edit_target:
                    return True
                return reject_editor_target() if replace_selection else reject_focus_change()

            def capture_target_is_active():
                return expected_target_is_active() and editor_is_active()

            def read_direct_selection():
                from selection_platform import read_selected_text
                try:
                    return read_selected_text(allow_copy_fallback=False, validate_target=capture_target_is_active)
                except Exception:
                    return ""

            def read_copied_selection():
                nonlocal keep_newer_clipboard
                selected = clipboard_preservation.read_and_claim(capture_target_is_active, published_sequence)
                if selected is not None:
                    return selected
                if (not platform_support.IS_WINDOWS or replace_selection or edit_target is None
                        or published_sequence is None or _clipboard_sequence_number() == published_sequence
                        or not capture_target_is_active()):
                    return None
                # WPF publishes a copy in two steps. A second user copy from
                # the same editor can look identical. Only trust the UIA range.
                selected = read_direct_selection()
                if selected and capture_target_is_active():
                    keep_newer_clipboard = True
                    return selected
                return None

            try:
                if request_cancelled():
                    return
                if (platform_support.IS_MAC and replace_selection and selection_window is not None
                        and selection_window.focused_element is None):
                    return reject_editor_target()
                if platform_support.IS_WINDOWS and (replace_selection or not preloaded):
                    if not expected_target_is_active():
                        return
                    edit_target = _windows_edit_target(selection_window)
                    # Read-only documents keep their normal explicit copy action.
                    # When a writable field is identifiable, pin it for reading too.
                    if replace_selection and edit_target is None:
                        reject_editor_target()
                        return
                direct_text = preloaded
                if (not direct_text and not replace_selection and
                        (platform_support.IS_WINDOWS or (platform_support.IS_MAC and
                         not self.config.get("restore_clipboard_after_selection", False)))):
                    # This path can complete without changing, rendering or backing up
                    # an unrelated clipboard item, including an Office file promise.
                    if not capture_target_is_active():
                        return
                    direct_text = read_direct_selection()
                    if not capture_target_is_active():
                        return
                if direct_text:
                    text = direct_text
                elif platform_support.IS_LINUX:
                    # X11 and Wayland keep the highlighted text in the PRIMARY
                    # selection, so it can be read directly — no key simulation,
                    # and nothing is written to the user's clipboard.
                    text = self._read_primary_selection()
                else:
                    if not expected_target_is_active():
                        return
                    if platform_support.IS_WINDOWS:
                        from windows_selection import wait_for_modifier_release
                        if not wait_for_modifier_release():
                            from selection_safety_text import RELEASE_SHORTCUT_KEYS
                            show_status(RELEASE_SHORTCUT_KEYS.get(lang, RELEASE_SHORTCUT_KEYS['en']))
                            time.sleep(1.5)
                            hide_status()
                            return
                    else:
                        time.sleep(0.35)
                    if not expected_target_is_active():
                        return
                    from clipboard_preservation import ClipboardPreservation
                    snapshot_sequence = _clipboard_sequence_number()
                    clipboard_preservation = ClipboardPreservation(
                        pyperclip.paste, platform_support.copy_text, _clipboard_sequence_number,
                        formats=clipboard_formats)
                    if not clipboard_preservation.has_snapshot():
                        notify_copy_failed(self.config)
                        return
                    if not capture_target_is_active():
                        return
                    if (replace_selection and self.config.get("replace_selection_select_all") is True):
                        if not select_all_text_in_foreground(
                                selection_window, cancel_callback=request_cancelled,
                                **({'expected_edit_target': edit_target}
                                                    if platform_support.IS_WINDOWS else {})):
                            if platform_support.IS_WINDOWS and expected_target_is_active():
                                reject_editor_target()
                            return
                        time.sleep(0.08)
                        if not expected_target_is_active():
                            return
                    # Clear clipboard, then Ctrl+C to capture selection
                    if not capture_target_is_active():
                        return
                    if snapshot_sequence is not None and _clipboard_sequence_number() != snapshot_sequence:
                        return
                    if platform_support.copy_text("") is False:
                        # A busy clipboard must never make an unrelated old
                        # value look like newly captured selected text.
                        notify_copy_failed(self.config)
                        return
                    if not clipboard_preservation.claim(""):
                        return
                    cleared_sequence = _clipboard_sequence_number()
                    if cleared_sequence is not None and not clipboard_preservation.owns_text(""):
                        return

                    def ready_to_copy():
                        if not capture_target_is_active():
                            return False
                        # A grid cell and its inline text editor can share the
                        # same HWND. Do not copy if releasing modifiers opened
                        # an editor after the original selection was captured.
                        if (platform_support.IS_WINDOWS and edit_target is None
                                and _windows_edit_target(selection_window) is not None):
                            return reject_focus_change()
                        if cleared_sequence is not None and _clipboard_sequence_number() != cleared_sequence:
                            return False
                        return not platform_support.IS_WINDOWS or expected_target_is_active()

                    if not _copy_from_focused_target(ready_to_copy):
                        restore_captured_clipboard(force=True)
                        return
                    # Many editors have already published by key-up. Pin that
                    # generation before a slow focus query or clipboard read.
                    after_copy = _clipboard_sequence_number()
                    if after_copy != cleared_sequence:
                        published_sequence = after_copy
                    if not capture_target_is_active():
                        return
                    time.sleep(0.25)
                    if not capture_target_is_active():
                        return
                    text = read_copied_selection()
                    if text is None:
                        return
                if not text or not text.strip():
                    time.sleep(0.3)
                    if preloaded:
                        text = preloaded
                    else:
                        if not capture_target_is_active():
                            return
                        if platform_support.IS_LINUX:
                            text = self._read_primary_selection()
                            if not capture_target_is_active():
                                return
                        else:
                            text = read_copied_selection()
                            if text is None:
                                return
                if not text or not text.strip():
                    restore_captured_clipboard(force=True)
                    lang = self.config.get("interface_language", "ru")
                    if expected_target is not None:
                        from assistant_text import assistant_text
                        no_text = assistant_text(lang, 'selection_empty')
                    else:
                        no_text = ui_text(lang, "no_text_selected")
                    show_status(no_text)
                    time.sleep(1.5)
                    hide_status()
                    return
                original_selection = text
                text = text.strip()
                if watch_clipboard and clipboard_preservation is not None:
                    # The explicit copy fallback legitimately advanced the
                    # sequence. Its own claim is checked again after the wait.
                    copy_sequence = _clipboard_sequence_number()
                if request_cancelled():
                    restore_captured_clipboard(force=True)
                    return
                # Show status
                lang = self.config.get("interface_language", "ru")
                if _request_token is not None:
                    from assistant_text import assistant_text
                    status_msg = assistant_text(lang, 'activity_busy')
                else:
                    status_msg = ui_text(lang, "translating")
                show_status(status_msg)
                print(f"[SEL] translating {source_code}->{target_code}, {len(text)} chars...")
                from translater import translate_text
                translated = translate_text(text, source_code, target_code,
                    **({'cancel_callback': request_cancelled} if _request_token is not None else {}))
                if request_cancelled():
                    restore_captured_clipboard(force=True)
                    return
                hide_status()
                print(f"[SEL] result: {len(translated) if translated else 0} chars")
                if not str(translated or "").strip():
                    if _request_token is not None:
                        # The persistent panel displays failure on completion
                        # and can re-enable its buttons immediately.
                        restore_captured_clipboard(force=True)
                    else:
                        from assistant_text import assistant_text
                        stop_capture(assistant_text(lang, 'activity_error'))
                    return
                translation_received = True

                save_translation_history(text, translated, target_code)

                if request_cancelled():
                    restore_captured_clipboard(force=True)
                    return
                if watch_clipboard and not keep_newer_clipboard:
                    if clipboard_preservation is not None:
                        keep_newer_clipboard = not clipboard_preservation.owns_clipboard()
                    elif copy_sequence is not None:
                        keep_newer_clipboard = _clipboard_sequence_number() != copy_sequence
                if keep_newer_clipboard:
                    show_result(translated, False, lang, self.config.get('theme', 'Темная'),
                                text, source_code, target_code)
                    return

                replacement_attempted = replace_selection
                replacement_succeeded = False
                fallback_copied = False
                if replacement_attempted:
                    replacement_succeeded, reason = replace_selected_text_in_foreground(
                        original_selection, translated, selection_window,
                        clipboard_preservation=clipboard_preservation,
                        **({'expected_edit_target': edit_target} if platform_support.IS_WINDOWS else {}),
                        cancel_callback=request_cancelled,
                    )
                    if request_cancelled():
                        restore_captured_clipboard(force=True)
                        return
                    if reason == "clipboard_changed" or (
                        not replacement_succeeded and clipboard_preservation is not None
                        and not clipboard_preservation.owns_clipboard()
                    ):
                        # A focus or editor change can reject the paste before
                        # it checks the clipboard. Don't overwrite a newer copy
                        # with a fallback write, even if its text is identical.
                        show_result(translated, False, lang, self.config.get('theme', 'Темная'),
                                    text, source_code, target_code)
                        return
                    # Ctrl+V needs the translation in the clipboard. On a safe
                    # fallback we put it there explicitly, so the user never
                    # loses a finished translation even if focus moved.
                    if not replacement_succeeded:
                        fallback_copied = copy_result_text(translated, config=self.config)
                    elif self.config.get("copy_translated_text", False):
                        # Successful replacement leaves the translated text in
                        # the clipboard; record it only when auto-copy is on.
                        save_copy_history(translated)
                    else:
                        # Ctrl+V already consumed the translated text. Restore
                        # what was on the clipboard before replacement so the
                        # auto-copy checkbox really remains off.
                        time.sleep(0.08)
                        restore_captured_clipboard()
                    if not replacement_succeeded and not fallback_copied:
                        show_status(TRANSLATION_RESULT_DIALOG_TEXT[lang]['copy_failed'])
                        show_result(
                            translated, False, lang, self.config.get('theme', 'Темная'),
                            text, source_code, target_code)
                    else:
                        show_status(ui_text(
                            lang, 'selection_replaced' if replacement_succeeded
                            else 'selection_replace_fallback'))

                    # Replacement remains seamless when either pasting or the
                    # clipboard fallback succeeds. If both failed, the existing
                    # result window above keeps the finished text recoverable.
                    time.sleep(1.2)
                    hide_status()
                    return

                if result_window_hidden_for(self.config, "selection"):
                    copied = copy_result_text(translated, config=self.config)
                    dialog_text = TRANSLATION_RESULT_DIALOG_TEXT.get(
                        lang, TRANSLATION_RESULT_DIALOG_TEXT["en"]
                    )
                    show_status(dialog_text['copied'] if copied else dialog_text['copy_failed'])
                    if not copied:
                        show_result(
                            translated, False, lang, self.config.get('theme', 'Темная'),
                            text, source_code, target_code)
                    time.sleep(1.2)
                    hide_status()
                    return
                theme = self.config.get("theme", "Темная")
                auto_copy = self.config.get("copy_translated_text", False)
                if not auto_copy:
                    restore_captured_clipboard()
                show_result(
                    translated, auto_copy, lang, theme, text, source_code, target_code
                )
            except Exception as e:
                restore_captured_clipboard(force=True)
                if request_cancelled():
                    return
                err_msg = ui_text(lang, "translation_error")
                show_status(f"{err_msg}: {e}")
                print(f"Error in translate_selection: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(3)
                hide_status()
            finally:
                # Only companion requests use this completion channel; an
                # unrelated hotkey must not complete the panel's active job.
                succeeded = translation_received and not request_cancelled()
                try:
                    if not owner_closed():
                        if _request_token is not None:
                            self._companion_selection_finished_signal.emit(_request_token, succeeded)
                        if expected_target is not None:
                            finished = getattr(self, '_selection_finished_signal', None)
                            if finished is not None:
                                finished.emit(succeeded)
                except RuntimeError:
                    if not owner_closed():
                        raise

        threading.Thread(target=_do_copy_and_translate, daemon=True).start()
        return True

    @QtCore.pyqtSlot(object, str)
    def _show_companion_selection_status(self, token, message):
        if not token.is_set():
            self._show_status_signal.emit(message)

    @QtCore.pyqtSlot(object)
    def _hide_companion_selection_status(self, token):
        if not token.is_set():
            self._hide_status_signal.emit()

    @QtCore.pyqtSlot(object, object)
    def _show_companion_selection_result(self, token, delivery):
        if getattr(self, "force_quit", False) or (token is not None and token.is_set()):
            return
        sequence, payload = delivery
        if sequence is not None and _clipboard_sequence_number() != sequence:
            # A user copy can also arrive between the worker and this Qt slot.
            payload = (payload[0], False, *payload[2:])
        self._show_selection_signal.emit(*payload)

    def _show_selection_translation(self, translated, auto_copy, lang, theme,
                                    source_text="", source_lang="", target_lang=""):
        """Show translation dialog from selection (called in UI thread)."""
        if getattr(self, "force_quit", False):
            return
        try:
            show_translation_dialog(
                self,
                translated,
                auto_copy=auto_copy,
                lang=lang,
                theme=theme,
                source_text=source_text,
                source_lang=source_lang,
                target_lang=target_lang,
                result_mode="selection",
            )
        except Exception as e:
            print(f"Error showing translation dialog: {e}")

    def restart_hotkey_listener(self):
        if not self._hotkey_services_enabled:
            return  # shortcuts are bound in the desktop environment, not here
        old = getattr(self, 'hotkey_thread', None)
        if old is not None:
            old.stop()
            old.join(timeout=0.5)
        self.hotkey_thread = HotkeyListenerThread(self.config.get("ocr_hotkeys", "Ctrl+O"), self.launch_ocr)
        self.hotkey_thread.start()

    def restart_all_hotkey_listeners(self):
        """Re-register every configurable global shortcut after an import."""
        _cancel_pending_hotkey_replacements(self)
        self._pending_hotkey_registration_errors = []
        timer = getattr(self, '_hotkey_registration_error_timer', None)
        if timer is not None:
            from PyQt5 import sip
            if not sip.isdeleted(timer):
                timer.stop()
        bindings = (
            ("copy_hotkey_thread", "copy_hotkey", self.launch_copy, 1),
            ("translate_hotkey_thread", "translate_hotkey", self.launch_translate, 2),
            ("fullscreen_translate_hotkey_thread", "fullscreen_translate_hotkey", self.launch_fullscreen_translate, 3),
            ("translate_selection_hotkey_thread", "translate_selection_hotkey", self.launch_translate_selection, 4),
            ("translate_replace_selection_hotkey_thread", "translate_replace_selection_hotkey", self.launch_translate_replace_selection, 6),
            ("toggle_window_hotkey_thread", "toggle_window_hotkey", self.toggle_window_visibility, 5),
            ("game_translate_hotkey_thread", "game_translate_hotkey", self.launch_game_translate, 7),
            ("radial_menu_hotkey_thread", "radial_menu_hotkey", getattr(self, "show_radial_menu", None), 8),
            ("repeat_area_hotkey_thread", "repeat_area_hotkey", getattr(self, "launch_repeat_area", None), 9),
        )
        for attribute, _key, _callback, _hotkey_id in bindings:
            thread = getattr(self, attribute, None)
            if thread is not None:
                try:
                    thread.stop()
                    thread.join(timeout=0.5)
                except Exception:
                    logging.exception("Could not stop hotkey listener %s", attribute)
            setattr(self, attribute, None)
        if not self._hotkey_services_enabled:
            return
        listener_class = getattr(self, "HotkeyListenerThread", HotkeyListenerThread)
        for attribute, key, callback, hotkey_id in bindings:
            shortcut = str(self.config.get(key, "") or "").strip()
            if not shortcut or callback is None:
                continue
            thread = None
            try:
                thread = listener_class(shortcut, callback, hotkey_id=hotkey_id)
                thread.start()
            except Exception:
                logging.exception("Could not start hotkey listener %s", attribute)
                if thread is not None:
                    try:
                        thread.stop()
                        if thread.is_alive():
                            thread.join(timeout=0.5)
                    except Exception:
                        logging.exception("Could not retire failed hotkey listener %s", attribute)
                hotkey_error_dispatcher.registration_failed.emit(shortcut)
                continue
            setattr(self, attribute, thread)

    def apply_theme(self):
        if hasattr(self, 'config'):
            self._sync_desktop_assistant()
        theme = THEMES.get(self.current_theme) or THEMES[DEFAULT_THEME]
        from window_appearance import refresh_window_appearance
        refresh_window_appearance(percent=self.config.get('ui_scale_percent', DEFAULT_SCALE), theme=self.current_theme)
        _refresh_area_card(self)
        # Remember the stylesheet already installed on the fixed main window.
        # Reapplying it while the cached Settings tree is merely hidden makes
        # Qt repolish hundreds of controls and caused the visible pause on Back.
        self._applied_main_theme = self.current_theme
        # Настроим стиль скроллбара в зависимости от темы
        # Настроим стиль скроллбара в зависимости от темы (как в FAQ)
        is_dark = is_dark_theme(self.current_theme)
        tokens = chrome_tokens(self.current_theme)
        shadow_surface = tokens['shadow_surface']
        shadow_border = tokens['shadow_border']
        status_label = getattr(self, '_status_label', None)
        if status_label is not None:
            status_label.setStyleSheet(
                tooltip_stylesheet(is_dark).replace('QToolTip', 'QLabel')
            )
        # This is passive status information, not another control. A single
        # quiet divider separates it from the shortcuts without creating a
        # button- or card-shaped target.
        engine_panel_divider = tokens['engine_panel_divider']
        engine_panel_text = tokens['engine_panel_text']
        input_border = tokens['input_border']
        input_border_focus = tokens['input_border_focus']
        style_sheet = f"""
            QMainWindow {{
                background-color: {theme['background']};
            }}
            {tooltip_stylesheet(is_dark)}
            QLabel {{
                color: {theme['text_color']};
                font-size: 16px;
            }}
            QFrame#mainEngineStatusPanel {{
                background: transparent;
                border: none;
                border-radius: 0;
            }}
            QFrame#mainEngineStatusSeparator {{
                background: {engine_panel_divider};
                border: none;
                border-radius: 0;
            }}
            QFrame#mainSectionDivider {{
                background: {engine_panel_divider};
                border: none;
                max-height: 1px;
            }}
            QLabel#mainOcrSummary,
            QLabel#mainTranslatorSummary {{
                color: {engine_panel_text};
                background: transparent;
                border: none;
                font-size: 12px;
                font-weight: 400;
                margin: 0;
                padding: 0;
            }}
            QLabel#mainShortcutSectionTitle {{
                color:{engine_panel_text}; background:transparent; border:none;
                font-size:12px; font-weight:500;
            }}
            QComboBox {{
                background-color: {theme['button_background']};
                color: {theme['text_color']};
                border: none;
                padding: 5px;
                font-size: 18px;
            }}
            QCheckBox#selectionSkipDialog {{
                color: {theme['text_color']};
                font-size: 13px;
                font-weight: 700;
                spacing: 6px;
            }}
            QCheckBox#selectionSkipDialog::indicator {{
                width: 15px;
                height: 15px;
                border: 2px solid #C5B3E9;
                border-radius: 4px;
                background-color: {theme['button_background']};
            }}
            QCheckBox#selectionSkipDialog::indicator:checked {{
                background-color: #7A5FA1;
                border: 2px solid #7A5FA1;
            }}
            QComboBox QAbstractItemView {{
                background-color: {theme['button_background']};
                color: {theme['text_color']};
                border: none;
            }}
            QComboBox QAbstractItemView::item:hover {{
                background-color: {theme['item_hover_background']};
                color: {theme['item_hover_color']};
            }}
            QComboBox QAbstractItemView::item:selected {{
                background-color: {theme['item_selected_background']};
                color: {theme['item_selected_color']};
            }}

            QLineEdit, QTextEdit {{
                background-color: {theme['button_background']};
                color: {theme['text_color']};
                /* Was a dark red hairline, which reads as an error state around
                   the box you are meant to type in. */
                border: 1px solid {input_border};
                border-radius: 8px;
                padding: 6px;
                font-size: 14px;
            }}
            QLineEdit:focus, QTextEdit:focus {{
                border: 1px solid {input_border_focus};
            }}
        """ + standard_buttons(is_dark, compact=False)
        # Keep the shadow action in the live window theme. A private stylesheet
        # on the button kept its creation-time colours after a theme switch.
        style_sheet += (
            button_qss(is_dark, selector="QPushButton#mainShadowButton", compact=True)
            + f"QPushButton#mainShadowButton {{ background:{shadow_surface}; border-color:{shadow_border};"
            " min-height:28px; min-width:142px; }"
        )
        from styled_dialogs import set_widget_stylesheet
        set_widget_stylesheet(self, style_sheet)
        picker = getattr(self, '_interface_language_picker', None)
        if picker is not None:
            picker.set_theme(is_dark)
        controller = getattr(self, '_ui_scale_controller', None)
        if controller is not None:
            controller.apply_theme(style_sheet, theme['background'])
            from ui_scaling import normalize_ui_scale
            requested = normalize_ui_scale(self.config.get('ui_scale_percent', DEFAULT_SCALE))
            if controller.requested_percent != requested:
                controller.set_percent(requested)
        if self.settings_window is None:
            self._apply_main_combo_theme(is_dark)
            self._apply_main_hotkey_theme()
            self._fit_hotkey_mode_combo()
            self._main_controls_theme = self.current_theme
        # Hidden home controls retain the theme they actually have. Refresh
        # only if it differs when returning home (two toggles need no work).
        if hasattr(self, "title_bar"):
            header_bg = window_header_color(is_dark_theme(self.current_theme))
            set_widget_stylesheet(self.title_bar,
                f"font-size: 18px; font-weight: bold; color: {theme['text_color']}; background-color: {header_bg};"
            )

        for name in ("flag_button", "theme_button", "document_button", "help_button", "settings_button"):
            control = getattr(self, name, None)
            if control is not None:
                set_widget_stylesheet(control, styled_transparent_button_qss(is_dark, theme=self.current_theme))
        if hasattr(self, 'assistant_preview'):
            set_widget_stylesheet(self.assistant_preview.button, styled_transparent_button_qss(is_dark, theme=self.current_theme))
        if picker is not None:
            self.update_interface_language_button()

        if hasattr(self, "minimize_button") and hasattr(self, "close_button"):
            set_widget_stylesheet(self.minimize_button, styled_transparent_button_qss(
                is_dark, theme=self.current_theme))
            set_widget_stylesheet(self.close_button, styled_transparent_button_qss(
                is_dark, role="close", theme=self.current_theme))
        # Обновить иконку кнопки помощи
        self.update_help_icon()
        self.update_theme_icon()
        self.update_document_icon()
        if hasattr(self, "settings_button"):
            kind = 'settings' if self.settings_window is None else 'home'
            self.settings_button.setIcon(header_icon(kind, self.current_theme))
            tooltip_key = 'settings' if kind == 'settings' else 'back'
            self.settings_button.setToolTip(tooltip_text(INTERFACE_TEXT[self.current_interface_language][tooltip_key]))

    def _apply_main_combo_theme(self, is_dark):
        """Restyle live main-page selectors and forget deleted Qt wrappers.

        Navigating to Settings deletes the main page asynchronously. Python
        attributes can therefore still reference wrappers whose C++ combo has
        already gone. Touching one raises RuntimeError and used to abort the
        theme switch halfway through, producing a light title over dark blocks.
        """
        tokens = chrome_tokens(getattr(self, 'current_theme', "Темная" if is_dark else "Светлая"))
        popup_background = tokens['combo_popup_bg']
        hotkey_bar = getattr(self, "hotkey_language_bar", None)
        if isinstance(hotkey_bar, QFrame):
            try:
                hotkey_bar.setStyleSheet(
                    "QFrame#hotkeyLanguageBar { background:transparent; border:none; }"
                    + tooltip_stylesheet(is_dark)
                    + button_qss(is_dark, "quiet", selector="QToolButton#hotkeyLanguageBarSwap", icon=True)
                )
            except RuntimeError:
                self.hotkey_language_bar = None
        for combo_name in (
            "source_lang",
            "target_lang",
            "hotkey_mode_combo",
            "hotkey_source_combo",
            "hotkey_target_combo",
        ):
            combo = getattr(self, combo_name, None)
            if isinstance(combo, DropDownCombo):
                try:
                    font_size = 13
                    combo_style = modern_combo_style(is_dark, font_size=font_size)
                    field = tokens['combo_field']
                    field_border = tokens['combo_field_border']
                    hover = tokens['combo_hover']
                    focus = tokens['combo_focus']
                    combo_style += f"""
                        QComboBox {{ background:{field}; border:1px solid {field_border};
                            margin:0; min-height:22px; max-height:22px; }}
                        QComboBox:hover, QComboBox:on {{ background:{hover}; border-color:{focus}; }}
                        QComboBox[keyboardFocus="true"]:focus {{ background:{hover}; }}
                    """
                    combo.setStyleSheet(combo_style)
                    combo.setFixedHeight(30)
                    combo.set_popup_background(popup_background)
                except RuntimeError:
                    # The corresponding page is already gone; show_main_screen
                    # creates a fresh selector when the user returns.
                    setattr(self, combo_name, None)
        main_swap = getattr(self, "main_language_swap", None)
        if isinstance(main_swap, QToolButton):
            try:
                main_swap.setStyleSheet(button_qss(is_dark, "quiet", selector="QToolButton", icon=True))
            except RuntimeError:
                self.main_language_swap = None
        self._apply_main_translate_button_theme(is_dark)

    def _apply_main_translate_button_theme(self, is_dark):
        """Match the shortcut panel: one frame, toolbar, and inset work surface."""
        button = getattr(self, "translate_button", None)
        if not isinstance(button, QPushButton):
            return
        try:
            composer = getattr(self, "main_composer", None)
            theme_name = getattr(self, 'current_theme', "Темная" if is_dark else "Светлая")
            tokens = chrome_tokens(theme_name)
            from classic_style import classic_palette
            palette = classic_palette(is_dark, theme=theme_name)
            background = tokens['composer_bg']
            border = tokens['composer_border']
            work_surface = tokens['work_surface']
            work_edge = tokens['work_edge']
            divider = tokens['work_divider']
            input_text = tokens['input_text']
            muted = tokens['muted_text']
            section = getattr(self, "main_text_section", None)
            if isinstance(section, QFrame):
                section.setStyleSheet(
                    "QFrame#mainTextSection {"
                    f" background:{background}; border:1px solid {border}; border-radius:10px; }}"
                    "QFrame#mainTextToolbar { background:transparent; border:0; }"
                )
            shortcuts = getattr(self, "main_shortcut_section", None)
            if isinstance(shortcuts, QFrame):
                shortcuts.setStyleSheet(
                    "QFrame#mainShortcutSection {"
                    f" background:{background}; border:1px solid {border}; border-radius:10px; }}"
                )
            from styled_dialogs import set_widget_stylesheet
            title_style = f"color:{input_text}; background:transparent; border:none; font-size:12px; font-weight:600;"
            for title in (getattr(self, 'main_text_section_title', None),
                          getattr(self, 'main_shortcut_section_title', None)):
                if isinstance(title, QLabel):
                    set_widget_stylesheet(title, title_style)
            if isinstance(composer, QFrame):
                composer.setStyleSheet(
                    "QFrame#mainComposer {"
                    f" background:{work_surface}; border:0; border-top:1px solid {work_edge};"
                    " border-bottom-left-radius:9px; border-bottom-right-radius:9px; }"
                    "QFrame#mainInputPane, QFrame#mainResultPane {"
                    " background:transparent; border:0; }"
                    "QTextEdit#mainComposerInput, QTextEdit#mainComposerResult {"
                    f" background: transparent; color: {input_text};"
                    f" selection-background-color: {palette['accent']}; border: none;"
                    " padding: 7px 9px; font-size: 14px; }"
                    "QTextEdit#mainComposerInput:disabled {"
                    f" color: {muted}; }}"





                    + tooltip_stylesheet(is_dark)
                )
            for caption in (getattr(self, 'main_input_caption', None), getattr(self, 'main_result_caption', None)):
                if isinstance(caption, QLabel):
                    caption.setStyleSheet(
                        f"color:{muted}; background:transparent; border:0; font-size:12px; font-weight:500;")
            status = getattr(self, 'main_translation_status', None)
            if isinstance(status, QLabel):
                status.setStyleSheet(
                    f"color:{muted}; background:transparent; border:0; padding-left:9px; font-size:11px; font-weight:400;")
            line = getattr(self, 'main_composer_divider', None)
            if isinstance(line, QFrame):
                line.setStyleSheet(f"background:{divider}; border:0;")
            for name, icon in (('main_result_expand_button', document_expand_icon),
                               ('main_result_copy_button', clipboard_copy_icon)):
                action = getattr(self, name, None)
                if isinstance(action, QPushButton):
                    style = button_qss(is_dark, 'quiet', icon=True)
                    if name == 'main_result_copy_button':
                        # A disabled quiet button normally gets a framed tile.
                        # Copy stays an unframed icon, including before a result.
                        focus_background = palette['selected']
                        style += (
                            'QPushButton { border:0; }'
                            'QPushButton:disabled { background:transparent; border:0; }'
                            'QPushButton[keyboardFocus="true"]:focus {'
                            f' background:{focus_background}; border:0; }}'
                        )
                    action.setStyleSheet(style + tooltip_stylesheet(is_dark))
                    action.setIcon(icon(theme_name))
                    action.setIconSize(QSize(24, 24))
            image_action = getattr(self, 'main_image_button', None)
            if isinstance(image_action, QPushButton):
                image_action.setStyleSheet(button_qss(is_dark, 'quiet', icon=True) + tooltip_stylesheet(is_dark))
                image_action.setIcon(browse_icon(is_dark))
                image_action.setIconSize(QSize(24, 24))
            button.setStyleSheet(
                button_qss(is_dark, "quiet", icon=True)
                + 'QPushButton, QPushButton:hover, QPushButton:pressed, QPushButton:disabled,'
                  'QPushButton[keyboardFocus="true"]:focus { background:transparent; border:0; }'
                + tooltip_stylesheet(is_dark)
            )
            button.setIcon(send_arrow_icon(theme_name))
            button.setIconSize(QSize(24, 24))
            heading = getattr(self, "direction_summary", None)
            if isinstance(heading, QLabel):
                heading_color = tokens['heading']
                heading.setStyleSheet(
                    "QLabel#mainDirectionSummary {"
                    f" color: {heading_color}; background: transparent;"
                    " border: none; padding: 0 3px; margin: 0;"
                    " font-size: 14px; font-weight: 700; }"
                    + tooltip_stylesheet(is_dark)
                )
        except RuntimeError:
            self.translate_button = None

    def update_theme_icon(self):
        icons = getattr(self, '_theme_icons', None)
        if icons is None:
            icons = self._theme_icons = {}
        if self.current_theme not in icons:
            from header_icons import theme_toggle_icon
            icons[self.current_theme] = theme_toggle_icon(
                self.current_theme,
                resource_path("icons/moon.png"),
                resource_path("icons/sun.png"),
            )
        self.theme_button.setIcon(icons[self.current_theme])
        action = 'theme_to_light' if is_dark_theme(self.current_theme) else 'theme_to_dark'
        hint = settings_text(self.current_interface_language, action)
        self.theme_button.setToolTip(tooltip_text(hint))
        self.theme_button.setAccessibleName(hint)

    def update_help_icon(self):
        """Обновить иконку кнопки помощи в зависимости от темы."""
        if hasattr(self, "help_button"):
            self.help_button.setIcon(header_icon('help', self.current_theme))

    def update_document_icon(self):
        title_button = getattr(self, "document_button", None)
        if isinstance(title_button, QPushButton):
            try:
                title_button.setIcon(document_translation_icon(self.current_theme))
            except RuntimeError:
                self.document_button = None

    # Keep the zero-argument Qt slot explicit: the timing wrapper accepts
    # *args, so PyQt otherwise forwards clicked(bool) into toggle_theme(self).
    @QtCore.pyqtSlot()
    @measure('ui.theme')
    def toggle_theme(self):
        from ui_operations import consume_steps
        return consume_steps(self._theme_change_steps())

    @QtCore.pyqtSlot()
    def request_theme_change(self):
        from ui_operations import operation_for, show_operation_error
        return operation_for(self).start('theme', steps=lambda _value: self._theme_change_steps(keep_header_live=True),
            failed=lambda error: show_operation_error(self, error))

    def request_theme_selection(self, theme):
        """Switch to a specific preset chosen in the Application page."""
        target = normalize_theme(theme, self.current_theme)
        if target == self.current_theme:
            return False
        from ui_operations import operation_for, show_operation_error
        return operation_for(self).start(
            'theme',
            steps=lambda _value: self._theme_change_steps(
                keep_header_live=True, target_theme=target),
            failed=lambda error: show_operation_error(self, error))

    def _theme_change_steps(self, *, keep_header_live=False, target_theme=None):
        from PyQt5 import sip
        # Apply the parent and every open child as one paint transaction.  Qt
        # otherwise exposes the parent with the new palette while cached child
        # backing stores still contain the old one, leaving dark rectangles in
        # the light theme until another repaint happens.
        # The scaled canvas is a separate top-level widget embedded in a
        # graphics proxy: disabling the native owner alone does not freeze it.
        # Keep the native owner alive for the in-window header indicator while
        # its proxy canvas and dialogs retain their last complete frame.
        ui_root = getattr(self, 'ui_root', self)
        roots = list(dict.fromkeys((self.central_widget,
            ui_root, getattr(getattr(self, '_ui_scale_controller', None), 'view', None),
            *(widget for widget in QApplication.topLevelWidgets() if widget not in (self, ui_root)))))
        if not keep_header_live:
            roots = list(dict.fromkeys((self, ui_root, *QApplication.topLevelWidgets())))
        frozen = [(widget, widget.updatesEnabled()) for widget in roots
                  if widget is not None and (widget.isVisible() or widget in (self, ui_root))]
        for widget, _enabled in frozen:
            widget.setUpdatesEnabled(False)
        try:
            previous_theme = self.current_theme
            previous_config_theme = self.config.get('theme')
            requested = target_theme if target_theme is not None else paired_theme(previous_theme)
            self.current_theme = normalize_theme(requested, previous_theme)
            try:
                self.save_config()
            except Exception:
                self.current_theme = previous_theme
                if previous_config_theme is None:
                    self.config.pop('theme', None)
                else:
                    self.config['theme'] = previous_config_theme
                settings = self.settings_window or self._cached_settings_window
                if settings is not None and not sip.isdeleted(settings):
                    settings._sync_theme_combo(previous_theme)
                raise
            yield 'theme'
            self.apply_theme()
            yield 'theme'
            if self.settings_window is not None:
                self.settings_window.apply_theme()
                yield 'theme'
            if self.document_dialog is not None:
                self.document_dialog.refresh_theme(self.current_theme)
                yield 'theme'
        finally:
            for widget, enabled in reversed(frozen):
                if not sip.isdeleted(widget):
                    widget.setUpdatesEnabled(enabled)
        self._refresh_theme_paint_tree()
        self._complete_guide_step("theme")

    def _refresh_theme_paint_tree(self):
        """Schedule one complete frame after the theme transaction.

        setStyleSheet already repolishes its descendants. Repeating that walk
        twice also touched hidden Settings controls and delayed every toggle.
        """
        try:
            root = getattr(self, 'ui_root', self)
            central = self.central_widget
            if central is not None and central.layout() is not None:
                central.layout().invalidate()
                central.layout().activate()
            root.update()
            controller = getattr(self, '_ui_scale_controller', None)
            if controller is not None:
                controller.view.resetCachedContent()
                controller.scene.invalidate(controller.scene.sceneRect())
                controller.proxy.update()
                controller.view.viewport().update()
            self.update()
        except RuntimeError:
            pass

    def toggle_language(self):
        codes = [option["code"] for option in INTERFACE_LANGUAGE_OPTIONS]
        index = codes.index(self.current_interface_language) if self.current_interface_language in codes else 0
        self.set_interface_language(codes[(index + 1) % len(codes)])

    def update_interface_language_button(self):
        option = get_interface_language_option(self.current_interface_language)
        self.flag_button.setIcon(load_icon(resource_path(option["icon"])))
        self.flag_button.setIconSize(QSize(20, 20))
        from interface_language_picker import PICKER_TEXT
        expanded = getattr(self, '_interface_language_picker', None) is not None
        self.flag_button.setCheckable(True)
        self.flag_button.setChecked(expanded)
        self.flag_button.setProperty('languagePickerExpanded', expanded)
        style = styled_transparent_button_qss(is_dark_theme(self.current_theme), theme=self.current_theme)
        self.flag_button.setStyleSheet(style)
        label = (PICKER_TEXT[self.current_interface_language][3] if expanded
                 else ui_text(self.current_interface_language, "choose_interface_language"))
        self.flag_button.setToolTip(tooltip_text(label))
        self.flag_button.setAccessibleName(label)

    def _refresh_title_bar(self):
        self.title_bar.setText(INTERFACE_TEXT[self.current_interface_language]["title"])

    def refresh_interface_language_ui(self):
        _refresh_area_card(self)
        lang = self.current_interface_language
        from interface_direction import apply_interface_direction
        apply_interface_direction(lang, self, application=True)
        if hasattr(self, "title_bar"):
            self._refresh_title_bar()
        if hasattr(self, "flag_button"):
            self.update_interface_language_button()
        if hasattr(self, "theme_button"):
            self.update_theme_icon()
        if hasattr(self, "minimize_button"):
            self.minimize_button.setToolTip(tooltip_text(ui_text(lang, "minimize")))
            self.minimize_button.setAccessibleName(ui_text(lang, "minimize"))
        if hasattr(self, "help_button"):
            from keyboard_navigation import text as keyboard_text
            self.help_button.setToolTip(tooltip_text(ui_text(lang, "help") + '\nF1 — ' + keyboard_text(lang, 'title')))
            self.help_button.setAccessibleName(ui_text(lang, "help"))
            self.help_button.setAccessibleDescription('F1 — ' + keyboard_text(lang, 'title'))
        document_button = getattr(self, "document_button", None)
        if isinstance(document_button, QPushButton):
            try:
                document_button.setAccessibleName(doc_text(lang, "title"))
                document_button.setToolTip(tooltip_text(doc_text(lang, "title")))
            except RuntimeError:
                self.document_button = None
        if hasattr(self, "settings_button"):
            key = "back" if getattr(self, "settings_window", None) is not None else "settings"
            self.settings_button.setToolTip(tooltip_text(INTERFACE_TEXT[lang][key]))
            self.settings_button.setAccessibleName(INTERFACE_TEXT[lang][key])
        if hasattr(self, "close_button"):
            self.close_button.setToolTip(tooltip_text(ui_text(lang, "close")))
            self.close_button.setAccessibleName(ui_text(lang, "close"))
        if hasattr(self, "tray_icon"):
            self.update_tray_menu()
        if (
            getattr(self, "settings_window", None) is None
            and hasattr(self, "source_lang")
            and hasattr(self, "target_lang")
        ):
            self._restore_main_translation_languages()
            self._refresh_selection_pair_hint()
        if getattr(self, "_guide_active", False):
            # Repaint the current card immediately; previously it retained the
            # old language until the user advanced to the next step.
            QTimer.singleShot(0, self._show_guide_step)

    def show_interface_language_menu(self, *, restore_to='flag'):
        if getattr(self, '_interface_language_picker', None) is not None:
            self._close_interface_language_picker()
            return
        if getattr(self, '_guide_active', False):
            self._hide_guide_bubble()
        from interface_language_picker import InterfaceLanguagePicker
        picker = InterfaceLanguagePicker(INTERFACE_LANGUAGE_OPTIONS, self.current_interface_language,
                                         resource_path, self.central_widget,
                                         dark=is_dark_theme(self.current_theme))
        self._interface_language_picker = picker
        self._interface_language_return_target = restore_to
        navigator = getattr(QApplication.instance(), '_keyboard_navigation', None)
        keyboard = bool(navigator is not None and navigator.keyboard)
        QApplication.instance().installEventFilter(self)
        self.update_interface_language_button()
        picker.languageSelected.connect(self.set_interface_language)
        picker.dismissed.connect(self._close_interface_language_picker)
        if not getattr(self, '_language_picker_position_connected', False):
            self._ui_scale_controller.changed.connect(self._position_interface_language_picker)
            self._language_picker_position_connected = True
        self._position_interface_language_picker()
        picker.show()
        self._position_interface_language_picker()
        picker.focus_current_language(keyboard=keyboard)
        # The graphics proxy finishes restoring mouse focus after clicked().
        QtCore.QTimer.singleShot(0, lambda: picker.focus_current_language()
                                if self._interface_language_picker is picker else None)

    def _remember_interface_language_panel(self):
        pane = getattr(self, 'main_text_section', None)
        if pane is not None and self.settings_window is None and pane.isVisibleTo(self.central_widget):
            self.main_layout.activate()
            rect = QtCore.QRect(pane.mapTo(self.central_widget, QtCore.QPoint()), pane.size())
            if self.central_widget.rect().contains(rect) and rect.height() >= 90:
                self._interface_language_home_height = rect.height()
                return rect
        return None

    def _position_interface_language_picker(self, *_args):
        picker = getattr(self, '_interface_language_picker', None)
        if picker is None:
            return
        # Settle the actual panel before measuring a newly relabelled page;
        # a fresh hidden QWidget can otherwise still report 640x480.
        self.main_layout.activate()
        margins = self.main_layout.contentsMargins()
        rect = self._remember_interface_language_panel()
        if rect is None:
            height = getattr(self, '_interface_language_home_height', picker.PANEL_HEIGHT)
            rect = QtCore.QRect(margins.left(), margins.top(),
                         self.central_widget.width()-margins.left()-margins.right(), height)
            if self.settings_window is not None:
                settings = self.settings_window
                area = QtCore.QRect(settings.mapTo(self.central_widget, QtCore.QPoint()), settings.size())
                if self.central_widget.rect().contains(area) and area.height() >= 90:
                    rect = QtCore.QRect(area.topLeft(), QtCore.QSize(area.width(), min(height, area.height())))
        picker.setGeometry(rect)
        picker.raise_()
        self.flag_button.raise_()

    def _close_interface_language_picker(self, restore_focus=True):
        picker = getattr(self, '_interface_language_picker', None)
        if picker is None:
            return
        self._interface_language_picker = None
        QApplication.instance().removeEventFilter(self)
        self.update_interface_language_button()
        picker.hide()
        picker.deleteLater()
        if restore_focus:
            navigator = getattr(QApplication.instance(), '_keyboard_navigation', None)
            target = self.flag_button
            if getattr(self, '_interface_language_return_target', 'flag') == 'settings':
                settings = getattr(self, 'settings_window', None)
                control = getattr(settings, 'interface_language_button', None)
                if control is not None and control.isVisible():
                    target = control
            target.setFocus(Qt.TabFocusReason if navigator is not None and navigator.keyboard else Qt.OtherFocusReason)
        self._interface_language_return_target = None
        self._complete_guide_step('language')

    def set_interface_language(self, language_code):
        language_code = normalize_interface_language(language_code)
        if language_code == self.current_interface_language:
            self.refresh_interface_language_ui()
            return
        # Both home and settings replace the editor's anchor during relabeling.
        # Retire its nested list before applying a different layout direction.
        from PyQt5 import sip
        editor = getattr(self, '_hotkey_language_dialog', None)
        if editor is not None and not sip.isdeleted(editor):
            editor.close()
        importer = getattr(self, '_image_importer', None)
        if importer is not None:
            importer.cancel()
        self.current_interface_language = language_code
        follow_default_translation_language(self.config, language_code)
        try_save_preferences(self, {"interface_language": language_code}, keep_for_session=True)
        self.refresh_interface_language_ui()
        if self.settings_window is not None:
            refresh = getattr(self.settings_window, 'refresh_current_language', None)
            if callable(refresh):
                refresh()
            else:
                self.settings_window.update_language()
        else:
            # Keep the language overlay while replacing only the home content.
            self._relabeling_interface = True
            try:
                self.show_main_screen()
            finally:
                self._relabeling_interface = False
        picker = getattr(self, '_interface_language_picker', None)
        if picker is not None:
            picker.set_language(language_code)
            QTimer.singleShot(0, self._position_interface_language_picker)
        if self.document_dialog is not None and self.document_dialog.isVisible():
            self.document_dialog.refresh_language(language_code)
        for dialog in _live_translation_result_dialogs():
            dialog.refresh_language(language_code)
        self.apply_theme()
        self.update_theme_icon()

    def show_help_dialog(self):
        lang, theme = self.current_interface_language, self.current_theme
        dark = is_dark_theme(theme)
        from button_styles import button_palette
        from ui_details import social_icon
        from rounded_windows import clip_rounded_window
        from window_appearance import set_scalable_browser_html
        colors = button_palette(dark, theme=theme)
        dialog = CenteredFramelessDialog(self, drag_height=54)
        dialog.setObjectName('helpDialogRoot')
        dialog.setWindowTitle(f"{help_action_text(lang, 'title')} V {APP_VERSION}")
        dialog.setFixedSize(620, 520)
        dialog.setWindowIcon(load_icon(resource_path('icons/icon.ico')))
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QFrame(dialog)
        frame.setObjectName('helpDialogFrame')
        outer.addWidget(frame)
        clip_rounded_window(dialog, frame, 8)
        dialog.setStyleSheet(f"""
            QDialog#helpDialogRoot {{ background:transparent; }}
            QFrame#helpDialogFrame {{ background:{THEMES[theme]['background']};
                border:1px solid {colors['border']}; border-radius:8px; }}
            QLabel {{ color:{colors['text']}; background:transparent; border:0; }}
        """)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(12)
        header = QHBoxLayout()
        title = QLabel(dialog.windowTitle())
        title.setStyleSheet('font-size:18px; font-weight:600;')
        header.addWidget(title)
        header.addStretch(1)
        close = ScaledIconToolButton()
        close.setObjectName('helpTitleClose')
        close.setText('×')
        close.setFixedSize(28, 28)
        close.setAccessibleName(ui_text(lang, 'close'))
        close.setToolTip(tooltip_text(ui_text(lang, 'close')))
        close.setStyleSheet(button_qss(dark, 'close', 'QToolButton', icon=True))
        close.clicked.connect(dialog.accept)
        header.addWidget(close)
        layout.addLayout(header)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        set_scalable_browser_html(browser, help_text(lang, theme))
        browser.setStyleSheet(f"""
            QTextBrowser {{ background:{chrome_tokens(theme)['help_bg']};
                color:{colors['text']}; border:1px solid {colors['border']}; border-radius:6px;
                padding:10px; font-size:13px; }}
        """)
        layout.addWidget(browser, 1)
        footer = QHBoxLayout()
        footer.setSpacing(8)
        for kind, address in (('telegram', 'https://t.me/jabrail_digital'),
                              ('github', 'https://github.com/jabrailkhalil/clickntranslate')):
            link = QToolButton()
            link.setIcon(social_icon(kind, dark))
            link.setIconSize(QSize(21, 21))
            link.setFixedSize(32, 32)
            link.setAccessibleName('Telegram' if kind == 'telegram' else 'GitHub')
            link.setToolTip(link.accessibleName())
            link.setStyleSheet(button_qss(dark, 'quiet', 'QToolButton', icon=True))
            link.clicked.connect(lambda checked=False, url=address: webbrowser.open(url))
            footer.addWidget(link)
        footer.addStretch(1)
        report = QPushButton(help_action_text(lang, 'report'))
        report.setObjectName('helpBugReportButton')
        report.setStyleSheet(button_qss(dark, compact=True))
        report.setFixedHeight(32)
        report.clicked.connect(lambda: self._create_bug_report(dialog))
        footer.addWidget(report)
        guide = QPushButton(help_action_text(lang, 'guide'))
        guide.setObjectName('helpGuideButton')
        guide.setStyleSheet(button_qss(dark, 'primary', compact=True))
        guide.setFixedHeight(32)
        guide.clicked.connect(lambda: self._close_help_and_start_guide(dialog))
        footer.addWidget(guide)
        layout.addLayout(footer)
        dialog.exec_()
        self._complete_guide_step('help')

    def _create_bug_report(self, parent=None):
        active = getattr(self, '_diagnostic_job', None)
        if active is not None:
            return active
        from diagnostic_job import DiagnosticJob
        job = DiagnosticJob(self, app_version=APP_VERSION,
            data_dir=Path(get_data_file('config.json')).parent,
            runtime=diagnostics.application_snapshot(self))
        self._diagnostic_job = job
        self._diagnostic_parent = parent
        button = getattr(parent, 'create_bug_report_btn', None)
        if button is not None:
            button.setEnabled(False)
        job.finished.connect(self._finish_bug_report)
        job.start()
        return job

    def _finish_bug_report(self, report_path, error):
        from PyQt5 import sip
        job = getattr(self, '_diagnostic_job', None)
        self._diagnostic_job = None
        if job is not None:
            job.deleteLater()
        parent = getattr(self, '_diagnostic_parent', None)
        self._diagnostic_parent = None
        if parent is not None and sip.isdeleted(parent):
            parent = None
        button = getattr(parent, 'create_bug_report_btn', None)
        if button is not None and not sip.isdeleted(button):
            button.setEnabled(True)
        lang = self.current_interface_language
        if error:
            QMessageBox.warning(
                parent or self,
                help_action_text(lang, "report"),
                help_action_text(lang, "report_failed").format(error=error),
            )
            return

        try:
            if platform_support.IS_WINDOWS:
                subprocess.Popen(
                    ["explorer.exe", str(report_path.parent)],
                    **platform_support.no_window_kwargs(),
                )
            elif platform_support.IS_LINUX:
                subprocess.Popen(["xdg-open", str(report_path.parent)])
            elif platform_support.IS_MAC:
                subprocess.Popen(["/usr/bin/open", str(report_path.parent)])
        except Exception:
            logging.exception("Could not reveal the diagnostic report")

        QMessageBox.information(
            parent or self,
            help_action_text(lang, "report"),
            help_action_text(lang, "report_ready").format(
                path=report_path,
                directory=report_path.parent,
                file=report_path.name,
            ),
        )
        return report_path

    def _close_help_and_start_guide(self, dialog):
        dialog.accept()
        QTimer.singleShot(120, self.start_first_run_guide)

    def start_first_run_guide(self):
        if getattr(self, "force_quit", False):
            return
        try_save_preferences(self, {"first_run_guide_completed": False, "first_run_guide_pending": True},
                             keep_for_session=True)
        self._guide_step_timer.stop()
        self._guide_active = False
        self._guide_step_index = 0
        self._guide_waiting_action = None
        if self._guide_effect_widget is not None:
            try:
                self._guide_effect_widget.removeEventFilter(self)
                self._guide_effect_widget.setGraphicsEffect(None)
            except Exception:
                pass
        self._guide_effect_widget = None
        self._clear_guide_spotlight()
        if self._guide_bubble is not None:
            self._guide_bubble.hide()
        self.show_main_screen()
        self.show_window_from_tray(force_show=True)
        QTimer.singleShot(250, self._maybe_start_first_run_guide)

    def set_settings_button_to_home(self):
        self.settings_button.setIcon(header_icon('home', self.current_theme))
        self.settings_button.setToolTip(tooltip_text(INTERFACE_TEXT[self.current_interface_language]['back']))
        self.settings_button.setAccessibleName(INTERFACE_TEXT[self.current_interface_language]['back'])
        try:
            self.settings_button.clicked.disconnect()
        except Exception:
            pass
        self.settings_button.clicked.connect(self.show_main_screen)

    def set_settings_button_to_settings(self):
        self.settings_button.setIcon(header_icon('settings', self.current_theme))
        self.settings_button.setToolTip(tooltip_text(INTERFACE_TEXT[self.current_interface_language]['settings']))
        self.settings_button.setAccessibleName(INTERFACE_TEXT[self.current_interface_language]['settings'])
        try:
            self.settings_button.clicked.disconnect()
        except Exception:
            pass
        self.settings_button.clicked.connect(self.show_settings)

    @staticmethod
    def _create_main_hotkey_pair(caption, sequence, compact=False):
        """Keep an action and its shortcut on the same baseline.

        The grid owns the row width; the key keeps its measured width and
        the caption receives the remaining space. No separate card surfaces.
        """
        from double_tap_hotkeys import parse_double_tap
        double = parse_double_tap(sequence)
        if double:
            sequence = double[0] + ' ×2'
        elif platform_support.IS_MAC and sequence and sequence != "—":
            sequence = QtGui.QKeySequence(sequence).toString(QtGui.QKeySequence.NativeText)
        pair = HotkeyReferenceRow()
        pair.setObjectName("mainHotkeyPair")
        pair.setStyleSheet('QPushButton#mainHotkeyPair { background:transparent; border:0; padding:0; }')
        pair.setAccessibleName(f"{caption}: {sequence}")
        layout = QHBoxLayout(pair)
        # QFontMetrics.horizontalAdvance excludes a glyph's anti-aliased edge
        # overhang. With an exactly-sized bold label the final C/F/Q loses its
        # rightmost pixels, so keep a small optical safety area at the end.
        trailing_glyph_room = 2 if compact else 4
        if compact:
            layout.setContentsMargins(6, 0, 6, 0)
        else:
            layout.setContentsMargins(0, 0, trailing_glyph_room, 0)
        layout.setSpacing(10 if compact else 3)

        caption_label = QLabel(caption if compact else f"{caption}:")
        caption_label.setObjectName("mainHotkeyCaption")
        caption_label.setStyleSheet(
            "font-size: 13px; color: #99919f; padding: 0; margin: 0;"
            if compact else
            "font-size: 14px; color: #99919f; padding: 0; margin: 0;"
        )
        caption_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        caption_label.setWordWrap(False)
        value_label = QLabel(str(sequence))
        value_label.setObjectName("mainHotkeyValue")
        value_label.setStyleSheet(
            "font-size: 12px; color: #9f7aca; font-weight: bold; "
            "background: transparent; border: none; "
            "padding: 0; margin: 0;"
            if compact else
            "font-size: 13px; color: #9f7aca; font-weight: bold; "
            "background-color: rgba(122, 95, 161, 22); "
            "border: 1px solid rgba(122, 95, 161, 105); border-radius: 5px; "
            "padding: 1px 4px; margin: 0;"
        )
        value_label.setAlignment((Qt.AlignRight | Qt.AlignVCenter) if compact else Qt.AlignCenter)
        value_label.setAccessibleName(f"{caption}: {sequence}")
        layout.addWidget(caption_label, 1 if compact else 0)
        layout.addWidget(value_label)
        for label in (caption_label, value_label):
            # Mouse and keyboard input belong to the row, including clicks
            # directly on either label. Avoid two handlers for one gesture.
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            label.setFocusPolicy(Qt.NoFocus)

        if compact:
            for label in (caption_label, value_label):
                label.ensurePolished()
            row_height = max(caption_label.sizeHint().height(), value_label.sizeHint().height())
            caption_label.setFixedHeight(row_height)
            value_label.setFixedHeight(row_height)
            pair.setFixedHeight(row_height + 1)
        else:
            for label in (caption_label, value_label):
                label.setFixedHeight(22)
            pair.setFixedHeight(22)
        for label in (caption_label, value_label):
            label.ensurePolished()
        pair.setSizePolicy(QSizePolicy.Expanding if compact else QSizePolicy.Fixed, QSizePolicy.Fixed)
        pair.ensurePolished()
        layout.activate()
        if compact:
            # Account for real glyph widths instead of assigning key columns
            # a language-dependent constant.
            value_label.setFixedWidth(value_label.sizeHint().width() + 2)
            pair.setMinimumWidth(pair.sizeHint().width())
        else:
            pair.setFixedWidth(pair.sizeHint().width())
        layout.invalidate()
        layout.activate()
        pair.trailing_glyph_room = trailing_glyph_room
        pair.setToolTip(tooltip_text(f"{caption}: {sequence}"))
        pair.caption_label = caption_label
        pair.value_label = value_label
        return pair

    def _apply_main_hotkey_theme(self):
        from PyQt5 import sip
        dark = is_dark_theme(self.current_theme)
        tokens = chrome_tokens(self.current_theme)
        caption = tokens['hotkey_caption']
        shortcut = tokens['hotkey_accent']
        divider = tokens['hotkey_divider']
        hover = tokens['hotkey_hover']
        pressed = tokens['hotkey_pressed']
        focus = tokens['hotkey_focus']
        area = getattr(self, "main_hotkey_area", None)
        if isinstance(area, QFrame):
            try:
                surface = tokens['work_surface']
                edge = tokens['combo_field_border']
                area.setStyleSheet(f"""
                    QFrame#mainHotkeyArea {{ background:{surface}; border:none;
                        border-top:1px solid {edge};
                        border-bottom-left-radius:9px; border-bottom-right-radius:9px; }}
                """)
            except RuntimeError:
                area = None
        pairs = list(getattr(self, "main_hotkey_references", {}).values())
        repeat = getattr(self, 'repeat_area_reference', None)
        if repeat is not None and not sip.isdeleted(repeat):
            pairs.append(repeat)
        row_heights = []
        for pair in pairs:
            try:
                pair.setStyleSheet(f"""
                    QPushButton#mainHotkeyPair {{ background:transparent; border:none;
                        border-bottom:1px solid {divider}; border-radius:0; padding:0; }}
                    QPushButton#mainHotkeyPair[lastShortcutRow="true"] {{ border-bottom-color:transparent; }}
                """)
                pair.setProperty('referenceHover', hover)
                pair.setProperty('referencePressed', pressed)
                pair.caption_label.setStyleSheet(
                    f"font-size: 13px; color:{caption}; background:transparent; border:none; padding:0; margin:0;"
                )
                pair.value_label.setStyleSheet(
                    f"font-size: 12px; font-weight:bold; color:{shortcut}; background:transparent; border:none; padding:0; margin:0;"
                )
                row_heights.append(max(pair.caption_label.sizeHint().height(),
                                       pair.value_label.sizeHint().height()))
            except RuntimeError:
                continue

        if row_heights:
            row_height = max(row_heights)
            for pair in pairs:
                for label in (pair.caption_label, pair.value_label):
                    label.setFixedHeight(row_height)
                pair.setFixedHeight(row_height + 1)

        if isinstance(area, QFrame) and area.layout() is not None:
            area.ensurePolished()
            area.layout().invalidate()
            # Let the row fonts, layout margins and separator determine height.
            area.setFixedHeight(area.sizeHint().height())

    def _connect_main_hotkey_pair(self, pair, config_key, action_name):
        """Use one handler for the row, its caption, and its shortcut."""
        if config_key == 'game_translate_hotkey':
            from dynamic_templates import text
            pair.setToolTip(tooltip_text(text(self.current_interface_language, 'help')))
            pair.setAccessibleDescription(text(self.current_interface_language, 'help'))
            for label in pair.findChildren(QLabel):
                label.setToolTip(pair.toolTip())
            pair.clicked.connect(lambda: self.show_dynamic_translation_help())
            return
        pair.clicked.connect(
            lambda _checked=False, key=config_key, action=action_name: self._offer_hotkey_settings(
                key, action
            )
        )
        pair.value_label.setToolTip(pair.toolTip())

    def show_dynamic_translation_help(self):
        from dynamic_templates import text
        from capture_regions import text as region_text
        from keyboard_navigation import text as keyboard_text
        lang = self.current_interface_language
        box = QMessageBox(self)
        box.setWindowTitle(ui_text(lang, 'game_translate'))
        box.setText(text(lang, 'instructions').format(hotkey=self.config.get('game_translate_hotkey') or DEFAULT_GAME_HOTKEY)
                    + '\n\n' + region_text(lang, 'dynamic_remember') + ': ' + region_text(lang, 'dynamic_hint')
                    + '\n\n' + keyboard_text(lang, 'area') + '\n' + keyboard_text(lang, 'pairs'))
        start = box.addButton(settings_text(lang, 'game_launch'), QMessageBox.AcceptRole)
        shortcut = box.addButton(text(lang, 'shortcuts'), QMessageBox.ActionRole)
        box.addButton(settings_text(lang, 'cancel'), QMessageBox.RejectRole)
        box.setDefaultButton(start)
        box.exec_()
        if box.clickedButton() is start:
            self.launch_game_translate()
        elif box.clickedButton() is shortcut:
            self._offer_hotkey_settings('game_translate_hotkey', ui_text(lang, 'hotkey_gaming'))

    def _confirm_open_hotkey_settings(self, action_name, hotkey):
        lang = self.current_interface_language
        text_key = "change" if hotkey else "set"
        message = hotkey_settings_prompt_text(lang, text_key).format(
            action=action_name,
            hotkey=hotkey,
        )
        box = QMessageBox(self)
        box.setWindowTitle(hotkey_settings_prompt_text(lang, "title"))
        box.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        box.setIcon(QMessageBox.Question)
        box.setText(message)
        open_button = box.addButton(
            hotkey_settings_prompt_text(lang, "open"), QMessageBox.AcceptRole
        )
        box.addButton(
            hotkey_settings_prompt_text(lang, "cancel"), QMessageBox.RejectRole
        )
        box.setDefaultButton(open_button)
        box.exec_()
        return box.clickedButton() is open_button

    def _offer_hotkey_settings(self, config_key, action_name):
        if config_key == "radial_menu_hotkey":
            from radial_settings import RadialSettingsDialog
            dialog = RadialSettingsDialog(self)
            try:
                accepted = dialog.exec_() == QDialog.Accepted
                if accepted:
                    self.show_main_screen()
                return accepted
            finally:
                dialog.deleteLater()
        hotkey = str(self.config.get(config_key, "") or "").strip()
        if not self._confirm_open_hotkey_settings(action_name, hotkey):
            return False
        self._open_hotkey_setting(config_key)
        return True

    def _offer_mascot_settings(self):
        from PyQt5 import sip
        from assistant_text import assistant_text
        lang = self.current_interface_language
        existing = getattr(self, '_mascot_settings_prompt', None)
        if existing is not None and not sip.isdeleted(existing) and existing.isVisible():
            existing.raise_()
            existing.activateWindow()
            return False
        box = QMessageBox(self)
        box.setWindowTitle(assistant_text(lang, 'companion_section'))
        box.setWindowIcon(load_icon(resource_path('icons/icon.ico')))
        box.setIcon(QMessageBox.Question)
        box.setText(assistant_text(lang, 'preview_settings_question'))
        open_button = box.addButton(assistant_text(lang, 'preview_open_settings'), QMessageBox.AcceptRole)
        box.addButton(hotkey_settings_prompt_text(lang, 'cancel'), QMessageBox.RejectRole)
        box.setDefaultButton(open_button)
        # This is a suggestion, not a required step: keeping it non-modal lets
        # an OCR area selection run while the prompt is still on screen. The
        # Windows modal input block otherwise beeps on every overlay click.
        box.setModal(False)
        box.setWindowModality(Qt.NonModal)

        def finish(current, accept_button):
            if getattr(self, '_mascot_settings_prompt', None) is current:
                self._mascot_settings_prompt = None
            accepted = current.clickedButton() is accept_button
            current.deleteLater()
            if accepted:
                self.activateWindow()
                self.show_desktop_assistant_settings()

        box.finished.connect(lambda _result: finish(box, open_button))
        self._mascot_settings_prompt = box
        box.show()
        box.raise_()
        box.activateWindow()
        return True

    def _open_hotkey_setting(self, config_key):
        self.show_settings()
        settings = getattr(self, "settings_window", None)
        if settings is None:
            return False
        settings.focus_hotkey_setting(config_key)
        return True

    @staticmethod
    def _align_main_hotkey_pair_group(*pairs):
        """Align keycap borders within one fixed legend column."""
        pairs = tuple(pair for pair in pairs if pair is not None)
        if not pairs:
            return
        caption_width = max(pair.caption_label.sizeHint().width() for pair in pairs)
        value_width = max(pair.value_label.sizeHint().width() for pair in pairs)
        for pair in pairs:
            pair.caption_label.setFixedWidth(caption_width)
            pair.value_label.setFixedWidth(value_width)
            pair.setFixedWidth(
                caption_width
                + value_width
                + pair.layout().spacing()
                + pair.trailing_glyph_room
            )

    def _main_page_signature(self):
        from PyQt5 import sip
        composer = getattr(self, 'main_composer', None)
        minimum = composer.minimumSize() if composer is not None and not sip.isdeleted(composer) else None
        # History, startup flags and scale do not change the home widget tree.
        # Serializing every preference used to rebuild the page after editing
        # any setting, including a theme that can be applied to existing items.
        keys = (
            'ocr_engine', 'translator_engine', 'api_providers',
            'copy_hotkey', 'translate_hotkey', 'repeat_area_hotkey', 'fullscreen_translate_hotkey',
            'game_translate_hotkey', 'translate_selection_hotkey',
            'translate_replace_selection_hotkey', 'toggle_window_hotkey', 'radial_menu_hotkey', 'radial_menu_enabled',
            'main_assistant_visible', 'desktop_assistant_mascot', 'desktop_assistant_reactions',
            'hotkey_language_editor_mode', 'main_translation_source_language',
            'main_translation_target_language', 'ocr_translate_source_language',
            'ocr_translate_target_language', 'fullscreen_translate_from', 'fullscreen_translate_to',
            'selection_translate_source_language', 'selection_translate_target_language',
            'replace_selection_source_language', 'replace_selection_target_language',
            'game_translate_source_language', 'game_translate_target_language',
        )
        state = {key: self.config.get(key) for key in keys}
        return (self.current_interface_language,
                json.dumps(state, sort_keys=True, ensure_ascii=False, default=str), minimum)

    @_atomic_page_change
    @measure('ui.home')
    def show_main_screen(self):
        if not getattr(self, '_relabeling_interface', False):
            self._close_interface_language_picker(restore_focus=False)
        active_settings = getattr(self, "settings_window", None)
        if active_settings is not None:
            self._cached_settings_window = active_settings
        from PyQt5 import sip
        cached = getattr(self, '_main_page_widgets', ())
        reuse = (bool(cached) and all(not sip.isdeleted(widget) for widget in cached)
                 and getattr(self, '_main_page_key', None) == self._main_page_signature())
        preserved = ((active_settings,) if active_settings is not None else ()) + (cached if reuse else ())
        self.clear_layout(preserve_widgets=preserved)
        if cached and not reuse:
            for widget in cached:
                if not sip.isdeleted(widget):
                    widget.hide()
                    widget.deleteLater()
            self._main_page_widgets = ()
        self.main_layout.setContentsMargins(14, 48, 14, 14)
        self.main_layout.setSpacing(7)
        self.settings_window = None
        self.set_settings_button_to_settings()
        if not reuse:
            self.assistant_preview.language = self.current_interface_language
            self.assistant_preview.set_mascot(self.config.get('desktop_assistant_mascot'))
        self.assistant_preview.setVisible(self.config.get('main_assistant_visible', True) is True)
        if reuse:
            for widget in cached:
                self.main_layout.addWidget(widget)
                widget.show()
            if getattr(self, '_main_controls_theme', None) != self.current_theme:
                self._apply_main_combo_theme(is_dark_theme(self.current_theme))
                self._apply_main_hotkey_theme()
                self._fit_hotkey_mode_combo()
                self._main_controls_theme = self.current_theme
            self._ui_scale_controller.refresh()
            self._complete_guide_step("back_home")
            return

        # Read both passive engine names once.  They belong in the quiet status
        # column used by the original compact main page, not in another card.
        cached_config = get_cached_config()
        translator_engine = cached_config.get("translator_engine", "Google").lower()
        ocr_engine = cached_config.get(
            "ocr_engine", platform_support.default_ocr_engine()
        )

        self.main_text_section = QFrame()
        self.main_text_section.setObjectName("mainTextSection")
        text_section_layout = QVBoxLayout(self.main_text_section)
        text_section_layout.setContentsMargins(0, 2, 0, 2)
        text_section_layout.setSpacing(6)
        self.main_text_toolbar = QFrame()
        self.main_text_toolbar.setObjectName('mainTextToolbar')
        text_toolbar_layout = QVBoxLayout(self.main_text_toolbar)
        text_toolbar_layout.setContentsMargins(8, 0, 8, 0)
        text_toolbar_layout.setSpacing(4)
        text_section_layout.addWidget(self.main_text_toolbar)
        self.mainTextSectionTitle = QLabel(
            hotkey_language_text(self.current_interface_language, "text_section")
        )
        self.mainTextSectionTitle.setObjectName("mainTextSectionTitle")
        self.mainTextSectionTitle.setAlignment(Qt.AlignCenter)
        self.mainTextSectionTitle.setFixedHeight(18)
        text_toolbar_layout.addWidget(self.mainTextSectionTitle)
        self.main_text_section_title = self.mainTextSectionTitle
        self.main_shortcut_section = QFrame()
        self.main_shortcut_section.setObjectName("mainShortcutSection")
        shortcut_section_layout = QVBoxLayout(self.main_shortcut_section)
        shortcut_section_layout.setContentsMargins(0, 2, 0, 0)
        shortcut_section_layout.setSpacing(6)
        self.mainShortcutSectionTitle = QLabel(
            hotkey_language_text(self.current_interface_language, "hotkey_section")
        )
        self.mainShortcutSectionTitle.setObjectName("mainShortcutSectionTitle")
        self.mainShortcutSectionTitle.setFixedHeight(18)
        self.mainShortcutSectionTitle.setContentsMargins(6, 0, 6, 0)
        self.mainShortcutSectionTitle.setAlignment(Qt.AlignCenter)
        self.repeat_area_reference = None
        repeat_hk = '' if platform_support.IS_LINUX else self.config.get('repeat_area_hotkey', '')
        if repeat_hk:
            # Keep the four-row legend and its editable slot order intact.
            # Only an assigned shortcut takes space beside the centered title.
            from capture_regions import text as region_text
            locale = self.current_interface_language
            name = main_hotkey_compact_caption(locale, 'repeat_area')
            repeat = self._create_main_hotkey_pair(region_text(locale, 'repeat'), repeat_hk, compact=True)
            repeat.setProperty('lastShortcutRow', True)
            repeat.setAccessibleName(f'{name}: {repeat.value_label.text()}')
            hint = f"{hotkey_settings_prompt_text(locale, 'edit_hint')}\n{name}"
            repeat.setToolTip(tooltip_text(hint))
            repeat.setAccessibleDescription(hint)
            self._connect_main_hotkey_pair(repeat, 'repeat_area_hotkey', name)
            self.repeat_area_reference = repeat
            heading = QGridLayout()
            heading.setContentsMargins(0, 0, 0, 0)
            heading.setHorizontalSpacing(0)
            for column in (0, 2):
                heading.setColumnStretch(column, 1)
            heading.addWidget(self.mainShortcutSectionTitle, 0, 1, Qt.AlignCenter)
            heading.addWidget(repeat, 0, 2, Qt.AlignRight | Qt.AlignVCenter)
            shortcut_section_layout.addLayout(heading)
        else:
            shortcut_section_layout.addWidget(self.mainShortcutSectionTitle, 0, Qt.AlignHCenter)
        self.main_shortcut_section_title = self.mainShortcutSectionTitle

        self.label = None
        self._hotkey_language_controls_loading = True
        # The window had three competing rows of language pickers and put the
        # hotkey one first, so the first thing the eye landed on was the control
        # you need least. Order now follows what the window is for: pick a
        # direction, type, translate — then the hotkey settings, then reference.
        self.hotkey_language_bar = QFrame()
        self.hotkey_language_bar.setObjectName("hotkeyLanguageBar")
        self.hotkey_language_bar.setFixedHeight(30)
        hotkey_bar_layout = QVBoxLayout(self.hotkey_language_bar)
        hotkey_bar_layout.setContentsMargins(8, 0, 8, 0)
        hotkey_bar_layout.setSpacing(3)
        self.direction_summary = QLabel(self.hotkey_language_bar)
        self.direction_summary.setObjectName("mainDirectionSummary")
        self.direction_summary.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.direction_summary.setFixedHeight(22)
        self.direction_summary.hide()
        hotkey_row = QHBoxLayout()
        hotkey_row.setContentsMargins(0, 0, 0, 0)
        hotkey_row.setSpacing(6)
        self.hotkey_language_bar.setToolTip(
            tooltip_text(hotkey_language_text(self.current_interface_language, "bar_hint"))
        )
        self.hotkey_mode_combo = DropDownCombo()
        self.hotkey_mode_combo.setMaxVisibleItems(5)
        for mode in HOTKEY_LANGUAGE_MODES:
            self.hotkey_mode_combo.addItem(
                hotkey_language_text(self.current_interface_language, mode),
                mode,
            )
            self.hotkey_mode_combo.setItemData(
                self.hotkey_mode_combo.count() - 1,
                tooltip_text(main_hotkey_tooltip(self.current_interface_language, mode)),
                Qt.ToolTipRole,
            )
        self.hotkey_mode_combo.setFixedWidth(160)
        self.hotkey_source_combo = OcrSourceCombo()
        self.hotkey_source_combo.packagesRequested.connect(self._open_hotkey_ocr_packages)
        self.hotkey_source_combo.setMaxVisibleItems(9)
        self.hotkey_target_combo = DropDownCombo()
        self.hotkey_target_combo.setMaxVisibleItems(9)
        for combo in (self.hotkey_source_combo, self.hotkey_target_combo):
            # The mode and its language pair share one row. Catalog size hints
            # must not push either selector outside the panel.
            combo.setMinimumWidth(0)
            combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.hotkey_language_swap = LanguageSwapButton()
        self.hotkey_language_swap.setObjectName("hotkeyLanguageBarSwap")
        self.hotkey_language_swap.setAccessibleName(hotkey_language_text(self.current_interface_language, "swap"))
        self.hotkey_language_swap.setFixedSize(30, 30)
        self.hotkey_language_swap.setToolTip(
            tooltip_text(hotkey_language_text(self.current_interface_language, "swap"))
        )
        hotkey_row.addWidget(self.hotkey_mode_combo)
        hotkey_row.addWidget(self.hotkey_source_combo, 1)
        hotkey_row.addWidget(self.hotkey_language_swap)
        hotkey_row.addWidget(self.hotkey_target_combo, 1)
        hotkey_bar_layout.addLayout(hotkey_row)

        self.source_lang = DropDownCombo()
        self.source_lang.setMaxVisibleItems(9)
        self.source_lang.addItems(LANGUAGES[self.current_interface_language])
        self.target_lang = DropDownCombo()
        self.target_lang.setMaxVisibleItems(9)
        for combo, key in ((self.source_lang, 'source_language'),
                           (self.target_lang, 'target_language'),
                           (self.hotkey_source_combo, 'source_language'),
                           (self.hotkey_target_combo, 'target_language')):
            combo.setToolTip(tooltip_text(control_hint(self.current_interface_language, key)))
            combo.setAccessibleName(control_hint(self.current_interface_language, key))
        self._apply_main_combo_theme(is_dark_theme(self.current_theme))
        # Side by side with an arrow between them, so it reads as one direction
        # rather than two unrelated drop-downs — and it costs one row instead of
        # two, which is what the text box below gets back.
        language_picker_layout = QHBoxLayout()
        language_picker_layout.setContentsMargins(0, 0, 0, 0)
        language_picker_layout.setSpacing(6)
        self.main_language_swap = LanguageSwapButton()
        self.main_language_swap.setObjectName("mainLanguageSwap")
        self.main_language_swap.setAccessibleName(hotkey_language_text(self.current_interface_language, "swap"))
        self.main_language_swap.setFixedSize(30, 30)
        self.main_language_swap.setToolTip(
            tooltip_text(hotkey_language_text(self.current_interface_language, "swap"))
        )
        result_labels = TRANSLATION_RESULT_DIALOG_TEXT[self.current_interface_language]
        # No redundant heading row above the language fields. Keep the small
        # metadata labels off-layout for stale-result state/page restoration;
        # the visible editors expose the same text to accessibility and tips.
        self.main_input_caption = QLabel(result_labels['input_tab'], self.main_text_section)
        self.main_result_caption = QLabel(result_labels['result_tab'], self.main_text_section)
        self.main_input_caption.hide()
        self.main_result_caption.hide()
        for combo in (self.source_lang, self.target_lang):
            combo.setFixedHeight(30)
            combo.setMinimumWidth(0)
            combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        language_picker_layout.addWidget(self.source_lang, 1)
        language_picker_layout.addWidget(self.main_language_swap)
        language_picker_layout.addWidget(self.target_lang, 1)
        text_toolbar_layout.addLayout(language_picker_layout)
        self._apply_main_combo_theme(is_dark_theme(self.current_theme))
        self._restore_main_translation_languages()
        self._refresh_selection_pair_hint()
        self.hotkey_mode_combo.currentIndexChanged.connect(
            self._on_hotkey_mode_changed
        )
        self.hotkey_source_combo.currentIndexChanged.connect(
            self._on_hotkey_source_changed
        )
        self.hotkey_target_combo.currentIndexChanged.connect(
            self._persist_hotkey_language_controls
        )
        self.hotkey_language_swap.clicked.connect(self._swap_hotkey_language_controls)
        self._hotkey_language_controls_loading = False
        self.source_lang.currentIndexChanged.connect(self.update_languages)
        self.target_lang.currentIndexChanged.connect(self._on_main_translation_target_changed)
        self.main_language_swap.clicked.connect(self._swap_main_translation_languages)
        self.source_lang.currentIndexChanged.connect(self._refresh_main_result_caption)
        self.target_lang.currentIndexChanged.connect(self._refresh_main_result_caption)
        self.main_composer = QFrame()
        self.main_composer.setObjectName("mainComposer")
        self.main_composer.setMinimumHeight(74)
        composer_layout = QGridLayout(self.main_composer)
        composer_layout.setContentsMargins(0, 0, 0, 0)
        composer_layout.setSpacing(0)
        composer_layout.setColumnStretch(0, 1)
        composer_layout.setColumnStretch(2, 1)
        input_pane = QFrame(self.main_composer)
        result_pane = QFrame(self.main_composer)
        input_pane.setObjectName('mainInputPane')
        result_pane.setObjectName('mainResultPane')
        self.main_input_pane, self.main_result_pane = input_pane, result_pane
        input_layout = QGridLayout(input_pane)
        result_layout = QGridLayout(result_pane)
        for pane_layout in (input_layout, result_layout):
            pane_layout.setContentsMargins(3, 2, 3, 2)
            pane_layout.setSpacing(0)
            pane_layout.setColumnStretch(0, 1)
            pane_layout.setRowStretch(0, 1)
            # Both editors reserve the same footer height. The live progress
            # line belongs below the result, but must not shorten only it.
            pane_layout.setRowMinimumHeight(1, 14)
        divider_space = QWidget(self.main_composer)
        divider_space.setFixedWidth(8)
        divider_layout = QHBoxLayout(divider_space)
        divider_layout.setContentsMargins(0, 6, 0, 6)
        self.main_composer_divider = QFrame(divider_space)
        self.main_composer_divider.setFixedWidth(1)
        divider_layout.addWidget(self.main_composer_divider, 0, Qt.AlignHCenter)
        composer_layout.addWidget(input_pane, 0, 0)
        composer_layout.addWidget(divider_space, 0, 1)
        composer_layout.addWidget(result_pane, 0, 2)

        self.text_input = TranslateOnEnterTextEdit()
        self.text_input.setPlainText(getattr(self, '_main_input_draft', ''))
        self.text_input.setObjectName("mainComposerInput")
        self.text_input.setAccessibleName(result_labels['input_tab'])
        self.text_input.setPlaceholderText(ui_text(self.current_interface_language, 'input_placeholder'))
        self.text_input.setToolTip(tooltip_text(
            doc_text(self.current_interface_language, "main_file_tooltip").splitlines()[0]))
        self.text_input.setMinimumHeight(50)
        self.text_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.text_input.setViewportMargins(0, 0, 0, 0)
        self.text_input.setLineWrapMode(QTextEdit.WidgetWidth)
        self.text_input.setWordWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.text_input.setAcceptDrops(False)
        self.text_input.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.text_input.setContextMenuPolicy(Qt.CustomContextMenu)
        self.text_input.customContextMenuRequested.connect(self._show_text_input_context_menu)
        self.text_input.translation_requested.connect(self.translate_input_text)
        self.text_input.textChanged.connect(self._remember_main_input)
        self.text_input.textChanged.connect(self._update_main_translate_button)
        self.source_lang.currentIndexChanged.connect(self._update_main_translate_button)
        self.target_lang.currentIndexChanged.connect(self._update_main_translate_button)
        input_layout.addWidget(self.text_input, 0, 0)

        composer_actions = QWidget(self.main_composer)
        self.main_input_actions = composer_actions
        composer_actions.setObjectName("mainComposerActions")
        composer_actions.setFixedWidth(34)
        composer_actions_layout = QVBoxLayout(composer_actions)
        composer_actions_layout.setContentsMargins(0, 0, 0, 0)
        composer_actions_layout.setSpacing(0)

        self._ensure_image_importer()
        self.text_input.setAcceptDrops(True)
        self.text_input.image_requested.connect(self._import_main_image)
        self.text_input.file_requested.connect(self.open_document_translation)
        self.main_image_button = ScaledIconButton()
        self.main_image_button.setObjectName('mainImageButton')
        self.main_image_button.setFixedSize(28, 28)
        self.main_image_button.setIcon(browse_icon(is_dark_theme(self.current_theme)))
        self.main_image_button.setAccessibleName(attachment_text(self.current_interface_language, 'browse'))
        self.main_image_button.setToolTip(tooltip_text(attachment_text(self.current_interface_language, 'hint')))
        self.main_image_button.clicked.connect(self._choose_main_attachment)
        composer_actions_layout.addWidget(self.main_image_button, 0, Qt.AlignHCenter | Qt.AlignTop)

        composer_actions_layout.addStretch(1)

        translate_action_text = ui_text(
            self.current_interface_language, "translate_button"
        )
        self.translate_button = ScaledIconButton()
        self.translate_button.setEnabled(False)
        self.translate_button.clicked.connect(self.translate_input_text)
        self.translate_button.setObjectName("mainTranslateButton")
        self.translate_button.setAccessibleName(translate_action_text)
        self.translate_button.setToolTip(
            tooltip_text(f"{translate_action_text} (Enter)")
        )
        self.translate_button.setFixedSize(32, 32)
        composer_actions_layout.addWidget(
            self.translate_button, 0, Qt.AlignHCenter | Qt.AlignBottom
        )
        input_layout.addWidget(composer_actions, 0, 1, 2, 1)
        self.main_translation_status = QLabel()
        self.main_translation_status.setObjectName('mainTranslationStatus')
        self.main_translation_status.setFixedHeight(14)
        self.main_translation_status.setMinimumWidth(0)
        self.main_translation_status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        result_layout.addWidget(self.main_translation_status, 1, 0)
        self.main_result_view = QTextEdit()
        self.main_result_view.setObjectName('mainComposerResult')
        self.main_result_view.setReadOnly(True)
        self.main_result_view.setAcceptRichText(False)
        # Reserve the progress line below the result without enlarging the window.
        self.main_result_view.setMinimumHeight(50)
        self.main_result_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.main_result_view.setLineWrapMode(QTextEdit.WidgetWidth)
        self.main_result_view.setWordWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.main_result_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.main_result_view.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.main_result_view.setAccessibleName(result_labels['result_tab'])
        self.main_result_view.setPlaceholderText(result_labels['result_placeholder'])
        result_layout.addWidget(self.main_result_view, 0, 0)
        self.main_result_actions = QWidget(self.main_composer)
        self.main_result_actions.setFixedWidth(34)
        result_actions_layout = QVBoxLayout(self.main_result_actions)
        result_actions_layout.setContentsMargins(0, 0, 0, 0)
        result_actions_layout.setSpacing(0)
        self.main_result_expand_button = ScaledIconButton()
        self.main_result_expand_button.setFocusPolicy(Qt.TabFocus)
        self.main_result_expand_button.setAutoDefault(False)
        self.main_result_expand_button.setAttribute(Qt.WA_MacShowFocusRect, False)
        self.main_result_expand_button.setFixedSize(28, 28)
        self.main_result_expand_button.setAccessibleName(result_labels['open_result'])
        self.main_result_expand_button.setToolTip(tooltip_text(result_labels['open_result']))
        self.main_result_expand_button.clicked.connect(self._open_main_result_window)
        result_actions_layout.addWidget(self.main_result_expand_button, 0, Qt.AlignHCenter | Qt.AlignTop)
        result_actions_layout.addStretch(1)
        self.main_result_copy_button = ScaledIconButton()
        self.main_result_copy_button.setFocusPolicy(Qt.TabFocus)
        self.main_result_copy_button.setAutoDefault(False)
        self.main_result_copy_button.setAttribute(Qt.WA_MacShowFocusRect, False)
        self.main_result_copy_button.setFixedSize(32, 32)
        self.main_result_copy_button.setAccessibleName(ui_text(self.current_interface_language, 'copy'))
        self.main_result_copy_button.setToolTip(tooltip_text(ui_text(self.current_interface_language, 'copy')))
        self.main_result_copy_button.clicked.connect(self._copy_main_result)
        result_actions_layout.addWidget(self.main_result_copy_button, 0, Qt.AlignHCenter | Qt.AlignBottom)
        # Match the send column's full height. Progress belongs only to the
        # text column, so it cannot lift Copy above Send.
        result_layout.addWidget(self.main_result_actions, 0, 1, 2, 1)
        self._restore_main_result_widgets()
        self._apply_main_translate_button_theme(is_dark_theme(self.current_theme))
        has_translation_pair = self.source_lang.count() > 0 and self.target_lang.count() > 0
        self._update_main_translate_button()
        if not has_translation_pair:
            self.translate_button.setToolTip(
                tooltip_text(
                    ui_text(self.current_interface_language, "install_argos_packages_hint")
                )
            )
        text_section_layout.addWidget(self.main_composer, 1)
        self.main_layout.addWidget(self.main_text_section, 1)

        self._refresh_direction_summary()
        self._apply_main_translate_button_theme(is_dark_theme(self.current_theme))

        shortcut_section_layout.addWidget(self.hotkey_language_bar)

        # --- Блок хоткеев (показываем всегда) ---
        not_set = "—"
        lang = self.current_interface_language

        copy_hk = self.config.get("copy_hotkey", "") or not_set
        translate_hk = self.config.get("translate_hotkey", "") or not_set
        fs_hk = self.config.get("fullscreen_translate_hotkey", "") or not_set
        game_hk = self.config.get("game_translate_hotkey", "") or not_set
        sel_hk = self.config.get("translate_selection_hotkey", "") or not_set
        toggle_hk = self.config.get("toggle_window_hotkey", "") or not_set
        from radial_text import radial_text
        radial_caption = main_hotkey_compact_caption(lang, 'radial')
        radial_hk = '' if platform_support.IS_LINUX else self.config.get('radial_menu_hotkey', '')
        if not radial_hk:
            radial_hk = radial_text(lang, 'chord' if self.config.get('radial_menu_enabled') is True else 'setup')
        replace_hk = self.config.get("translate_replace_selection_hotkey", "") or not_set

        tr_names = {
            "argos": "Argos",
            "hymt": "Hy-MT",
            "google": "Google",
            "mymemory": "MyMemory",
            "lingva": "Lingva",
            "libretranslate": "LibreTranslate",
        }
        tr_name = tr_names.get(translator_engine, translator_engine.capitalize())

        # Two columns of inline references align actions and keys. Engine
        # status has its own footer and cannot squeeze the shortcut columns.
        layout_draft = getattr(self, "_layout_editor_values", {}) or {}
        main_draft = layout_draft.get("main", {}) or {}
        try:
            hotkey_spacing = max(
                0,
                min(
                    40,
                    int(
                        main_draft.get(
                            "hotkey_horizontal_spacing",
                            MAIN_HOTKEY_HORIZONTAL_SPACING,
                        )
                    ),
                ),
            )
        except (TypeError, ValueError):
            hotkey_spacing = MAIN_HOTKEY_HORIZONTAL_SPACING

        self.main_hotkey_area = QFrame()
        self.main_hotkey_area.setObjectName("mainHotkeyArea")
        hotkey_grid = QGridLayout(self.main_hotkey_area)
        hotkey_grid.setContentsMargins(0, 1, 0, 0)
        hotkey_grid.setHorizontalSpacing(hotkey_spacing)
        hotkey_grid.setVerticalSpacing(0)

        r1_copy = self._create_main_hotkey_pair(
            main_hotkey_compact_caption(lang, "copy"), copy_hk, compact=True
        )
        r1_translate = self._create_main_hotkey_pair(
            main_hotkey_compact_caption(lang, "ocr"), translate_hk, compact=True
        )
        r1_toggle = self._create_main_hotkey_pair(
            main_hotkey_compact_caption(lang, "toggle"), toggle_hk, compact=True
        )
        r2_fullscreen = self._create_main_hotkey_pair(
            main_hotkey_compact_caption(lang, "fullscreen"), fs_hk, compact=True
        )
        r2_selection = self._create_main_hotkey_pair(
            main_hotkey_compact_caption(lang, "selection"), sel_hk, compact=True
        )
        r2_replace = self._create_main_hotkey_pair(
            main_hotkey_compact_caption(lang, "replace"), replace_hk, compact=True
        )
        game_reference = self._create_main_hotkey_pair(
            main_hotkey_compact_caption(lang, "game"), game_hk, compact=True
        )
        radial_reference = self._create_main_hotkey_pair(radial_caption, radial_hk, compact=True)
        self.main_hotkey_references = {
            "copy": r1_copy,
            "ocr": r1_translate,
            "toggle": r1_toggle,
            "fullscreen": r2_fullscreen,
            "game": game_reference,
            "selection": r2_selection,
            "replace": r2_replace,
            "radial": radial_reference,
        }
        self.replace_hotkey_reference = r2_replace
        for help_key, pair in (
            ("copy", r1_copy),
            ("ocr", r1_translate),
            ("toggle", r1_toggle),
            ("fullscreen", r2_fullscreen),
            ("game", game_reference),
            ("selection", r2_selection),
            ("replace", r2_replace),
            ("radial", radial_reference),
        ):
            hint = radial_text(lang, 'help') if help_key == 'radial' else main_hotkey_tooltip(lang, help_key)
            edit = radial_text(lang, 'configure') if help_key == 'radial' else hotkey_settings_prompt_text(lang, 'edit_hint')
            help_text = f"{edit}\n{hint}"
            help_value = tooltip_text(help_text)
            pair.setToolTip(help_value)
            pair.setAccessibleDescription(help_text)
            for label in pair.findChildren(QLabel):
                label.setToolTip(help_value)

        hotkey_bindings = (
            (r1_copy, "copy_hotkey", ui_text(lang, "hotkey_copy")),
            (r1_translate, "translate_hotkey", ui_text(lang, "hotkey_ocr_translate")),
            (r2_fullscreen, "fullscreen_translate_hotkey", ui_text(lang, "hotkey_fullscreen")),
            (game_reference, "game_translate_hotkey", ui_text(lang, "hotkey_gaming")),
            (r2_selection, "translate_selection_hotkey", ui_text(lang, "hotkey_selection")),
            (r2_replace, "translate_replace_selection_hotkey", ui_text(lang, "hotkey_replace")),
            (r1_toggle, "toggle_window_hotkey", ui_text(lang, "hotkey_toggle")),
            (radial_reference, "radial_menu_hotkey", radial_caption),
        )
        for pair, config_key, action_name in hotkey_bindings:
            self._connect_main_hotkey_pair(pair, config_key, action_name)

        ocr_summary = QLabel(f"{main_hotkey_compact_caption(lang, 'recognition')}: {ocr_engine}")
        ocr_summary.setObjectName("mainOcrSummary")
        translator_summary = QLabel(
            f"{ui_text(lang, 'translator')}: {tr_name}"
        )
        translator_summary.setObjectName("mainTranslatorSummary")
        for summary in (ocr_summary, translator_summary):
            summary.setTextFormat(Qt.PlainText)
            summary.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            summary.setMinimumWidth(0)
            summary.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        engine_status_panel = QFrame()
        engine_status_panel.setObjectName("mainEngineStatusPanel")
        translator_summary.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        # Retain the editor's width cap for the left status area. Equal grid
        # stretches on both sides keep the shadow action at the window center.
        try:
            engine_status_width = max(
                480,
                min(
                    MAIN_ENGINE_STATUS_WIDTH,
                    int(
                        main_draft.get(
                            "engine_status_width", MAIN_ENGINE_STATUS_WIDTH
                        )
                    ),
                ),
            )
        except (TypeError, ValueError):
            engine_status_width = MAIN_ENGINE_STATUS_WIDTH
        engine_status_panel.setMaximumWidth(engine_status_width)
        engine_status_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        engine_status_panel.setFixedHeight(30)
        engine_status_layout = QVBoxLayout(engine_status_panel)
        engine_status_layout.setContentsMargins(0, 0, 8, 0)
        engine_status_layout.setSpacing(0)
        engine_status_layout.addWidget(translator_summary, 1)
        self.main_engine_task_button = QPushButton(engine_status_panel)
        self.main_engine_task_button.setObjectName('mainEngineTaskStatus')
        self.main_engine_task_button.setMinimumWidth(0)
        self.main_engine_task_button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.main_engine_task_button.clicked.connect(self._open_engine_task)
        self.main_engine_task_button.hide()
        engine_status_layout.addWidget(self.main_engine_task_button, 1)

        for column in range(2):
            hotkey_grid.setColumnStretch(column, 1)
        draft_order = main_draft.get("hotkey_order", MAIN_HOTKEY_DEFAULT_ORDER)
        known_order = [key for key in MAIN_HOTKEY_DEFAULT_ORDER if key is not None]
        requested = list(draft_order) if isinstance(draft_order, (list, tuple)) else []
        slot_order = []
        used = set()
        for key in requested[:8]:
            if key is None:
                slot_order.append(None)
            elif key in known_order and key not in used:
                slot_order.append(key)
                used.add(key)
            else:
                slot_order.append(None)
        for key in known_order:
            if key not in used:
                try:
                    empty_index = slot_order.index(None)
                except ValueError:
                    slot_order.append(key)
                else:
                    slot_order[empty_index] = key
                used.add(key)
        slot_order = (slot_order + [None] * 8)[:8]
        self.main_hotkey_slot_order = list(slot_order)
        for slot, key in enumerate(slot_order):
            if key is None:
                continue
            row, column = divmod(slot, 2)
            self.main_hotkey_references[key].setProperty("lastShortcutRow", row == 3)
            hotkey_grid.addWidget(
                self.main_hotkey_references[key],
                row,
                column,
                alignment=Qt.AlignVCenter,
            )
        self.main_hotkey_grid = hotkey_grid
        self.main_engine_status_panel = engine_status_panel
        shortcut_section_layout.addWidget(self.main_hotkey_area)
        self.main_layout.addWidget(self.main_shortcut_section)

        self.main_footer = QWidget()
        self.main_footer.setObjectName("mainFooter")
        footer_layout = QGridLayout(self.main_footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(12)
        footer_layout.setColumnStretch(0, 1)
        footer_layout.setColumnStretch(2, 1)
        footer_layout.addWidget(engine_status_panel, 0, 0)

        # Кнопка старт (shadow mode) в самом низу
        start_text = ui_text(self.current_interface_language, "shadow_mode")
        self.start_button = QPushButton(start_text)
        # Secondary: it sends the window away, which is not what someone opening
        # this window came to do. It used to be the only filled button here.
        self.start_button.setObjectName("mainShadowButton")
        self.start_button.setToolTip(tooltip_text(control_hint(self.current_interface_language, 'shadow_mode')))
        footer_layout.addWidget(self.start_button, 0, 1)
        ocr_summary.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        footer_layout.addWidget(ocr_summary, 0, 2)
        self.main_layout.addWidget(self.main_footer)
        self.start_button.clicked.connect(self.minimize_to_tray)
        # The new widgets inherit the QMainWindow stylesheet.  Reapplying the
        # same theme here would also repolish the hidden cached Settings page
        # and was the source of the pause when returning to the main screen.
        if getattr(self, "_applied_main_theme", None) != self.current_theme:
            self.apply_theme()
        self._fit_hotkey_mode_combo()
        self._apply_main_hotkey_theme()
        self._ui_scale_controller.refresh()
        self._complete_guide_step("back_home")
        self._main_controls_theme = self.current_theme
        self._main_page_widgets = (self.main_text_section, self.main_shortcut_section, self.main_footer)
        self._main_page_key = self._main_page_signature()
        self.set_engine_task_status(getattr(self, '_engine_task_state', {}))

    def _open_engine_task(self):
        self.show_settings()
        self.settings_window.show_ocr_language_manager()

    def set_engine_task_status(self, state):
        """Expose background work on the main page and tray without polling."""
        self._engine_task_state = dict(state or {})
        state = self._engine_task_state
        active = state.get('kind') in ('running', 'failed')
        detail = str(state.get('text') or '')
        tray = getattr(self, 'tray_icon', None)
        if tray is not None:
            tray.setToolTip(APP_WINDOW_TITLE + ('\n' + detail if active and detail else ''))
        button = getattr(self, 'main_engine_task_button', None)
        try:
            if button is None:
                return
            button.setVisible(active)
            summary = button.parentWidget().findChild(QLabel, 'mainTranslatorSummary')
            if summary is not None:
                summary.setVisible(not active)
            if active:
                from settings_window import language_manager_text
                caption = language_manager_text(self.current_interface_language, 'task_packages_short')
                percent = state.get('percent')
                suffix = str(int(percent)) + '%' if percent is not None else language_manager_text(
                    self.current_interface_language, 'task_installing_short')
                button.setText(caption + ' · ' + ('!' if state.get('kind') == 'failed' else suffix))
                button.setToolTip(tooltip_text(detail))
                button.setAccessibleDescription(detail)
        except RuntimeError:
            pass  # Settings may currently own the page; state survives rebuild.

    def _fit_hotkey_mode_combo(self):
        """Measure full mode names before dividing the remaining language space."""
        combo = getattr(self, "hotkey_mode_combo", None)
        if combo is None:
            return
        try:
            # Ask Qt instead of guessing at the padding. Adding a margin by hand
            # was wrong twice: the stylesheet's padding, the chevron and the
            # frame do not add up to any number worth hard-coding, and German
            # kept losing the last character of "Ctrl+Shift+Q".
            combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
            combo.setMinimumWidth(0)
            combo.setMaximumWidth(16777215)
            needed = combo.sizeHint().width()
            combo.setFixedWidth(max(160, needed))
        except RuntimeError:
            pass

    def show_desktop_assistant_settings(self):
        self.show_assistant_settings()
        self.settings_window.settings_assistant_page.mascot_preview.next_button.setFocus(Qt.OtherFocusReason)

    @_atomic_page_change
    @measure('ui.settings')
    def show_settings(self):
        self._remember_interface_language_panel()
        self._close_interface_language_picker(restore_focus=False)
        self.assistant_preview.hide()
        importer = getattr(self, '_image_importer', None)
        if importer is not None:
            importer.cancel()
        active_settings = getattr(self, "settings_window", None)
        preserved = ((active_settings,) if active_settings is not None else ()) + getattr(self, '_main_page_widgets', ())
        self.clear_layout(preserve_widgets=preserved)
        # Derive the attachment edge from the actual title bar. The settings
        # layout owns the shelf and the pages beneath it; nothing overlays them.
        self.main_layout.setContentsMargins(14, self.title_bar.geometry().bottom() + 1, 14, 14)
        self.main_layout.setSpacing(8)
        from settings_window import SettingsWindow
        settings = getattr(self, "_cached_settings_window", None)
        try:
            if settings is not None and settings.parentWidget() is None:
                settings = None
        except RuntimeError:
            settings = None
        if settings is None:
            settings = SettingsWindow(self)
            self._cached_settings_window = settings
        else:
            if (getattr(settings, "_secondary_view_kind", None)
                    or getattr(settings, "_ui_language", None) != self.current_interface_language):
                # Secondary screens replace the page stack. Recreate the
                # general view before touching any old page references.
                settings.update_language()
            elif getattr(settings, "_ui_theme", None) != self.current_theme:
                settings.apply_theme()
        self.settings_window = settings
        self.main_layout.addWidget(self.settings_window)
        # Settings is a destination, not a remembered document position.  A
        # fresh visit always opens on the compact general page.
        self.settings_window._set_settings_page(0)
        self.settings_window.show()
        self.set_settings_button_to_home()
        # Settle the owner's native geometry before a settings action opens
        # and centers a dialog in the same event-loop turn.
        self._ui_scale_controller.refresh()
        self._complete_guide_step("settings")

    def update_languages(self):
        if self.source_lang.count() == 0:
            self.target_lang.clear()
            return
        src = self.source_lang.currentText()
        source_code = language_code_from_name(src, self.current_interface_language)
        target_code = language_code_from_name(
            self.target_lang.currentText(), self.current_interface_language
        )
        if target_code == source_code or get_language(target_code) is None:
            stored_source, stored_target = self._configured_main_translation_pair()
            target_code = default_target_for_source(source_code, stored_target, previous_source=stored_source)
        available_target_codes = self._main_translation_target_codes(source_code)
        available_targets = [
            language_display_name(code, self.current_interface_language)
            for code in available_target_codes
        ]
        target_name = language_display_name(target_code, self.current_interface_language)
        self.target_lang.blockSignals(True)
        try:
            self.target_lang.clear()
            self.target_lang.addItems(available_targets)
            _apply_language_flags(self.target_lang, self.current_interface_language)
            if target_name in available_targets:
                self.target_lang.setCurrentText(target_name)
            elif available_targets:
                self.target_lang.setCurrentIndex(0)
        finally:
            self.target_lang.blockSignals(False)
        if getattr(self, "translate_button", None) is not None:
            self._update_main_translate_button()
        self._save_main_translation_languages()
        self._refresh_selection_pair_hint()
        update_swap = getattr(self, "_update_main_language_swap", None)
        if callable(update_swap):
            update_swap()

    def clear_layout(self, preserve_widgets=()):
        # Hide removed pages synchronously.  deleteLater() alone leaves their
        # old backing stores visible until Qt processes deferred deletes; when
        # the theme changes in that interval, those stale dark widgets appear
        # as black rectangles over the light settings page.
        preserved = {widget for widget in preserve_widgets if widget is not None}
        while self.main_layout.count():
            item = self.main_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                if widget not in preserved:
                    widget.deleteLater()
            elif item.layout():
                self._clear_nested_layout(item.layout())

    def _clear_nested_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.deleteLater()
            elif item.layout():
                self._clear_nested_layout(item.layout())

    def _remember_main_input(self, *_args):
        try:
            self._main_input_draft = _translation_editor_text(self.text_input)
            self._retire_main_translation_if_changed()
            if not self._main_input_draft.strip():
                # A pending reply belongs to the deleted source. Cancel it and
                # drain its completion before allowing another request.
                if getattr(self, '_main_translation_running', False):
                    self._main_discard_result = True
                    self._argos_cancel_requested.set()
                self._main_result_snapshot = None
                self._main_streamed_text = ''
                self._main_result_progress = None
                self._main_result_error = ''
                self._update_main_preview_windows('')
                result = getattr(self, 'main_result_view', None)
                if result is not None:
                    result.clear()
                copy = getattr(self, 'main_result_copy_button', None)
                if copy is not None:
                    copy.setEnabled(False)
            self._refresh_main_result_caption()
        except RuntimeError:
            return  # The previous page's document can finish a queued layout.

    def _refresh_main_result_caption(self, *_args):
        caption = getattr(self, 'main_result_caption', None)
        if caption is None:
            return
        labels = TRANSLATION_RESULT_DIALOG_TEXT[self.current_interface_language]
        snapshot = getattr(self, '_main_result_snapshot', None)
        try:
            status = getattr(self, 'main_translation_status', None)
            progress = getattr(self, '_main_result_progress', None)
            error = getattr(self, '_main_result_error', '')
            if isinstance(status, QLabel):
                if (self._main_translation_running and not self._argos_cancel_requested.is_set()
                        and not getattr(self, '_main_discard_result', False)):
                    status.setText(_translation_progress_message(labels['live_translation'], *(progress or (0, 0))))
                else:
                    status.clear()
                status.setToolTip(tooltip_text(error) if error else status.text())
            stale = False
            detail = ''
            if snapshot:
                source = language_code_from_name(self.source_lang.currentText(), self.current_interface_language)
                target = language_code_from_name(self.target_lang.currentText(), self.current_interface_language)
                stale = (_translation_editor_text(self.text_input) != snapshot['source_text']
                         or (source, target) != (snapshot['source_lang'], snapshot['target_lang']))
                detail = (language_display_name(snapshot['source_lang'], self.current_interface_language)
                          + ' → ' + language_display_name(snapshot['target_lang'], self.current_interface_language))
                if stale:
                    detail += '\n' + labels['result_needs_update']
            title = labels['previous_result' if stale else 'result_tab']
            if error:
                title += ' · !'
                detail += '\n' + error
            caption.setText(title)
            caption.setToolTip(tooltip_text(detail))
            result_view = getattr(self, 'main_result_view', None)
            if isinstance(result_view, QTextEdit):
                result_view.setAccessibleName(title)
                result_view.setToolTip(tooltip_text(detail))
        except RuntimeError:
            pass  # A language change may arrive as the old page is disposed.

    def _restore_main_result_widgets(self):
        snapshot = getattr(self, '_main_result_snapshot', None)
        try:
            if snapshot:
                _update_translation_editor(self.main_result_view, snapshot['translated_text'],
                                           reset=getattr(self, '_main_reset_preview', False))
                self._main_reset_preview = False
            self.main_result_actions.setEnabled(True)
            self.main_result_expand_button.setEnabled(True)
            self.main_result_copy_button.setEnabled(bool(snapshot))
            self._refresh_main_result_caption()
        except RuntimeError:
            # A completed worker may arrive while Settings owns the page.
            # Keep the snapshot for the next main-page reconstruction.
            pass

    def _show_inline_main_result(self, translated_text, source_text, source_lang, target_lang):
        self._main_result_snapshot = dict(translated_text=translated_text, source_text=source_text,
                                          source_lang=source_lang, target_lang=target_lang)
        self._restore_main_result_widgets()

    def _copy_main_result(self):
        snapshot = getattr(self, '_main_result_snapshot', None)
        if snapshot:
            copy_result_text(snapshot['translated_text'], config=self.config)

    def open_text_translation(self):
        """Open the editable translator directly, including from the tray companion."""
        from PyQt5 import sip
        dialog = getattr(self, '_manual_translation_dialog', None)
        if dialog is None or sip.isdeleted(dialog) or dialog._closed:
            dialog = show_translation_dialog(
                self, '', auto_copy=False, lang=self.current_interface_language,
                theme=self.current_theme,
                source_lang=self.config.get('main_translation_source_language', 'en'),
                target_lang=self.config.get('main_translation_target_language', 'ru'))
            dialog.auto_copy = bool(self.config.get('copy_translated_text', False))
            self._manual_translation_dialog = dialog
            dialog.finished.connect(lambda _result: setattr(self, '_manual_translation_dialog', None))
        else:
            dialog.showNormal()
            dialog.raise_()
            dialog.activateWindow()
        dialog.source_edit.setFocus(Qt.OtherFocusReason)
        return dialog

    def _open_main_result_window(self):
        snapshot = getattr(self, '_main_result_snapshot', None)
        follow_request = (self._main_translation_running and not self._argos_cancel_requested.is_set()
                          and not getattr(self, '_main_discard_result', False))
        if follow_request:
            source_text, source_lang, target_lang = self._main_active_request
            text = getattr(self, '_main_streamed_text', '')
            snapshot = dict(translated_text=text, source_text=source_text,
                            source_lang=source_lang, target_lang=target_lang)
        elif snapshot is None:
            snapshot = dict(translated_text='', source_text=_translation_editor_text(self.text_input),
                            source_lang=language_code_from_name(
                                self.source_lang.currentText(), self.current_interface_language),
                            target_lang=language_code_from_name(
                                self.target_lang.currentText(), self.current_interface_language))
        dialog = show_translation_dialog(self, auto_copy=False, lang=self.current_interface_language,
                                         theme=self.current_theme, result_mode='main', **snapshot)
        dialog.auto_copy = bool(get_cached_config().get('copy_translated_text', False))
        if follow_request:
            dialog.set_window_engine(self._main_active_engine)
            dialog._follow_main_translation(self._main_active_request, self._main_result_progress)
            self._main_preview_dialogs.append(dialog)
        return dialog

    def _update_main_preview_windows(self, text, done=None, total=None, error=''):
        # Deliver from the GUI completion handlers, not directly from the worker:
        # a click can open a preview after the worker has already queued its result.
        for dialog in getattr(self, '_main_preview_dialogs', []):
            try:
                if dialog._closed or not getattr(dialog, '_following_main_translation', False):
                    continue
                if done is None:
                    dialog._finish_main_preview(text, error)
                else:
                    dialog._on_partial_translation(dialog._request_id, text, done, total)
            except RuntimeError:
                pass  # The preview may have been closed during this request.
        if done is None:
            self._main_preview_dialogs = []

    def _on_document_dialog_destroyed(self, *_args):
        self.document_dialog = None

    def open_document_translation(self, path=None, initial_text=None):
        dialog = self.document_dialog
        try:
            if dialog is not None:
                dialog.windowTitle()
        except RuntimeError:
            dialog = None

        if dialog is None:
            dialog = DocumentTranslationDialog(self)
            dialog.destroyed.connect(self._on_document_dialog_destroyed)
            self.document_dialog = dialog

        # The dialog is cached after closing. It therefore may have missed a
        # theme or interface-language change while hidden; synchronise it on
        # every open instead of trusting the state from its first creation.
        dialog.refresh_theme(self.current_theme)
        if dialog.lang != self.current_interface_language:
            dialog.refresh_language(self.current_interface_language)

        if path:
            dialog.load_file(path)
        elif initial_text is not None:
            dialog.load_plain_text(initial_text)

        if dialog.isMinimized():
            dialog.showNormal()
        else:
            dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog

    def _apply_main_context_menu_style(self, menu):
        if self.current_theme not in ("Темная", "Светлая"):
            from classic_style import classic_palette
            colors = classic_palette(is_dark_theme(self.current_theme), theme=self.current_theme)
            menu.setStyleSheet(f"""
                QMenu {{
                    background-color: {colors['field']};
                    color: {colors['text']};
                    border: 1px solid {colors['border']};
                    border-radius: 8px;
                    padding: 6px;
                }}
                QMenu::item {{
                    padding: 7px 20px 7px 10px;
                    border-radius: 6px;
                }}
                QMenu::item:selected {{
                    background-color: {colors['hover']};
                }}
            """)
        elif is_dark_theme(self.current_theme):
            menu.setStyleSheet("""
                QMenu {
                    background-color: #11151d;
                    color: #eee7f5;
                    border: 1px solid #54617a;
                    border-radius: 8px;
                    padding: 6px;
                }
                QMenu::item {
                    padding: 7px 20px 7px 10px;
                    border-radius: 6px;
                }
                QMenu::item:selected {
                    background-color: #314968;
                }
            """)
        else:
            menu.setStyleSheet("""
                QMenu {
                    background-color: #f0edf3;
                    color: #1f2937;
                    border: 1px solid #c5b3e9;
                    border-radius: 8px;
                    padding: 6px;
                }
                QMenu::item {
                    padding: 7px 20px 7px 10px;
                    border-radius: 6px;
                }
                QMenu::item:selected {
                    background-color: #e9ddff;
                }
            """)

    def _add_document_context_actions(self, menu):
        lang = self.current_interface_language
        file_action = menu.addAction(doc_text(lang, "context_translate_file"))
        file_action.triggered.connect(self._choose_document_from_main)
        folder_action = menu.addAction(doc_text(lang, "context_choose_folder"))
        folder_action.triggered.connect(self._choose_document_directory_from_main)

    def show_main_context_menu(self, global_pos):
        # Buttons on the embedded Settings page may ignore a right press.
        # That event must not open the main page's document actions.
        if getattr(self, 'settings_window', None) is not None:
            return
        menu = QMenu(self)
        self._apply_main_context_menu_style(menu)
        self._add_document_context_actions(menu)
        from radial_text import radial_text
        menu.addSeparator()
        menu.addAction(radial_text(self.current_interface_language, 'title')).triggered.connect(
            lambda: QTimer.singleShot(0, self.show_radial_menu))
        prepare_native_popup(menu, global_pos)
        menu.exec_(global_pos)
        menu.deleteLater()

    def _show_text_input_context_menu(self, pos):
        standard_menu = self.text_input.createStandardContextMenu()
        # Borrow the editor's standard actions in a native menu. Reparenting
        # its original menu leaves Qt's automatic child proxy attached.
        menu = QMenu(self)
        menu.addActions(standard_menu.actions())
        menu.addSeparator()
        self._add_document_context_actions(menu)
        self._apply_main_context_menu_style(menu)
        position = widget_global_point(self.text_input, pos)
        prepare_native_popup(menu, position)
        menu.exec_(position)
        menu.deleteLater()
        standard_menu.deleteLater()

    def _choose_document_from_main(self, initial_dir=""):
        path, _ = QFileDialog.getOpenFileName(
            self,
            doc_text(self.current_interface_language, "attach_file"),
            initial_dir or "",
            attachment_file_filter(self.current_interface_language),
        )
        if path:
            self._open_main_attachment(path)

    def _ensure_image_importer(self):
        if getattr(self, '_image_importer', None) is None:
            self._image_importer = ImageImportController(self)
            self._image_importer.ready.connect(self._main_image_recognized)
            self._image_importer.failed.connect(self._main_image_failed)
            self._image_importer.busy_changed.connect(self._main_image_busy_changed)

    def _choose_main_attachment(self):
        self._ensure_image_importer()
        if self._image_importer.busy:
            self._image_importer.cancel()
            self._refresh_main_result_caption()
            return
        path, _ = QFileDialog.getOpenFileName(self, attachment_text(self.current_interface_language, 'browse'), '', attachment_file_filter(self.current_interface_language))
        if path:
            self._open_main_attachment(path)

    def _open_main_attachment(self, path):
        if is_image_file(path):
            self._import_main_image(path)
        else:
            self.open_document_translation(path)

    def _import_main_image(self, payload):
        self._ensure_image_importer()
        if self._main_translation_running or self._image_importer.busy:
            return
        self._image_pair = tuple(language_code_from_name(combo.currentText(), self.current_interface_language)
                                 for combo in (self.source_lang, self.target_lang))
        if not all(self._image_pair):
            return
        self._image_importer.start(payload, self.config, *self._image_pair)

    def _main_image_busy_changed(self, busy):
        try:
            self.text_input.setReadOnly(busy)
            for control in (self.source_lang, self.target_lang):
                control.setEnabled(not busy)
            self._update_main_language_swap()
            self.main_image_button.setToolTip(tooltip_text(image_text(self.current_interface_language, 'cancel') if busy
                                                         else attachment_text(self.current_interface_language, 'hint')))
            self.main_image_button.setAccessibleName(image_text(self.current_interface_language, 'cancel') if busy
                                                    else attachment_text(self.current_interface_language, 'browse'))
            self._update_main_translate_button()
            if busy:
                self.translate_button.setEnabled(False)
                self.main_translation_status.setText(image_text(self.current_interface_language, 'reading'))
                self.main_translation_status.setToolTip(tooltip_text(image_text(self.current_interface_language, 'reading')))
        except RuntimeError:
            pass  # The main canvas may have been replaced by Settings.

    def _main_image_recognized(self, original, translated):
        self._main_input_draft = original
        try:
            self.text_input.setPlainText(original)
        except RuntimeError:
            return
        if translated is None:
            self.translate_input_text()
        else:
            self._present_main_translation_result(translated, source_text=original,
                                                  source_lang=self._image_pair[0], target_lang=self._image_pair[1])
            self._refresh_main_result_caption()

    def _main_image_failed(self, error):
        lang = self.current_interface_language
        message = image_text(lang, error) if error in ('large', 'invalid', 'empty') else image_text(lang, 'error') + ': ' + error
        self._main_result_error = message
        self._refresh_main_result_caption()
        QMessageBox.warning(self, image_text(lang, 'error'), message)

    def _choose_document_directory_from_main(self):
        directory = QFileDialog.getExistingDirectory(
            self,
            doc_text(self.current_interface_language, "context_choose_folder"),
            "",
        )
        if directory:
            self._choose_document_from_main(directory)

    def _first_dropped_file(self, event):
        if not event.mimeData().hasUrls():
            return ""
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path:
                return path
        return ""

    def dragEnterEvent(self, event):
        if self._first_dropped_file(event) or has_image_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        image = image_from_mime(event.mimeData())
        if image is not None:
            if self.settings_window is not None:
                self.show_main_screen()
            self._import_main_image(image)
            event.acceptProposedAction()
            return
        path = self._first_dropped_file(event)
        if path:
            self.open_document_translation(path)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    def keyPressEvent(self, event):
        from keyboard_navigation import matches_control_shortcut
        if matches_control_shortcut(event, Qt.Key_O):
            self._choose_document_from_main()
            event.accept()
            return
        if (event.matches(QtGui.QKeySequence.Paste) and self.settings_window is None
                and getattr(self, '_interface_language_picker', None) is None
                and not getattr(getattr(self, '_image_importer', None), 'busy', False)):
            mime = QApplication.clipboard().mimeData()
            image = image_from_mime(mime)
            if image is not None:
                self._import_main_image(image)
                event.accept()
                return
            path = next((url.toLocalFile() for url in mime.urls() if url.isLocalFile()), '')
            if path:
                self._open_main_attachment(path)
                event.accept()
                return
        super().keyPressEvent(event)

    def _main_mouse_global_position(self, event):
        controller = getattr(self, '_ui_scale_controller', None)
        position = controller.view.mouse_global_position if controller is not None else None
        return position if position is not None else event.globalPos()

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.show_main_context_menu(self._main_mouse_global_position(event))
            event.accept()
            return
        if event.button() == Qt.LeftButton and event.y() <= 40:
            self._is_dragging = True
            self._drag_start_position = self._main_mouse_global_position(event) - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._is_dragging:
            self.move(self._main_mouse_global_position(event) - self._drag_start_position)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._is_dragging = False
            event.accept()

    def _invoke_callback_safely(self, cb):
        if getattr(self, 'force_quit', False) is True:
            return
        try:
            cb()
        except Exception:
            pass

    @QtCore.pyqtSlot(object, str)
    def _on_owned_hotkey_registration_failed(self, cancelled, hotkey_str):
        self._on_hotkey_registration_failed(hotkey_str, _cancelled=cancelled)

    def _on_hotkey_registration_failed(self, hotkey_str, *, _cancelled=None):
        """Показать уведомление, когда хоткей занят другим приложением."""
        from PyQt5 import sip
        if sip.isdeleted(self) or getattr(self, 'force_quit', False):
            return
        if _cancelled is not None and _cancelled.is_set():
            return
        pending = getattr(self, '_pending_hotkey_registration_errors', None)
        if pending is None:
            pending = self._pending_hotkey_registration_errors = []
        entry = (hotkey_str, _cancelled)
        if entry not in pending:
            pending.append(entry)
        if getattr(self, '_hotkey_error_dialog_open', False):
            return
        timer = getattr(self, '_hotkey_registration_error_timer', None)
        if timer is None or sip.isdeleted(timer):
            timer = self._hotkey_registration_error_timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._flush_hotkey_registration_errors)
        if not timer.isActive():
            timer.start(100)

    def _flush_hotkey_registration_errors(self):
        from PyQt5 import sip
        if sip.isdeleted(self) or getattr(self, '_hotkey_error_dialog_open', False):
            return
        if getattr(self, '_shadow_start_pending', False):
            # Keep ownership/cancellation information until the first open.
            return
        pending = list(dict.fromkeys(
            text for text, cancelled in self._pending_hotkey_registration_errors
            if cancelled is None or not cancelled.is_set()))
        self._pending_hotkey_registration_errors = []
        if not pending or getattr(self, 'force_quit', False):
            return
        from html import escape
        lang = self.current_interface_language
        title = hotkey_error_text(lang, "title")
        msg = hotkey_error_text(lang, "message", hotkey=', '.join(escape(value) for value in pending))
        self._hotkey_error_dialog_open = True
        try:
            self._show_hotkey_error_dialog(title, msg)
        finally:
            self._hotkey_error_dialog_open = False
            if not sip.isdeleted(self):
                if getattr(self, 'force_quit', False):
                    self._pending_hotkey_registration_errors = []
                elif self._pending_hotkey_registration_errors:
                    timer = self._hotkey_registration_error_timer
                    if not sip.isdeleted(timer):
                        timer.start(100)

    def _show_hotkey_error_dialog(self, title, msg):
        """Показать диалог ошибки регистрации хоткея."""
        theme = self.current_theme
        dialog = QMessageBox(self)
        dialog.setWindowTitle(title)
        dialog.setTextFormat(Qt.RichText)
        dialog.setText(msg)
        dialog.setIcon(QMessageBox.Warning)
        dialog.setWindowIcon(load_icon(resource_path("icons/icon.ico")))

        tokens = chrome_tokens(theme)
        theme_colors = THEMES.get(theme) or THEMES[DEFAULT_THEME]
        dialog.setStyleSheet(f"""
            QMessageBox {{ background-color: {tokens['error_bg']}; }}
            QLabel {{ color: {tokens['error_text']}; font-size: 14px; }}
            QPushButton {{ background-color: {tokens['error_button']}; color: {tokens['error_text']};
                border: 1px solid {theme_colors['button_border']}; padding: 6px 16px; min-width: 80px; }}
            QPushButton:hover {{ background-color: {tokens['error_button_hover']}; }}
        """)

        dialog.exec_()

    def closeEvent(self, event):
        settings = getattr(self, 'settings_window', None) or getattr(self, '_cached_settings_window', None)
        if (not getattr(self, 'force_quit', False) and settings is not None
                and getattr(settings, '_update_in_progress', False)):
            event.ignore()
            settings._handle_update_progress_close_attempt()
            return
        # A shell restart can change tray availability during a single close.
        # Base both the decision and the hide on the same observation.
        quit_on_close = not self.force_quit
        if quit_on_close and self.has_tray():
            event.ignore()
            self.minimize_to_tray(tray_available=True)
            return
        # Terminal close owns cancellation, unlike the tray hide above. A
        # completion already queued on Qt must not copy, save or reopen UI.
        self.force_quit = True
        _cancel_pending_hotkey_replacements(self)
        self._autostart_sync_pending = False
        self._autostart_revision = getattr(self, '_autostart_revision', 0) + 1
        self._guide_active = False
        for name in ('_guide_step_timer', '_hotkey_registration_error_timer', '_update_recheck_timer',
                     '_status_dismiss'):
            timer = getattr(self, name, None)
            if timer is not None:
                timer.stop()
        for name in ('_status_label', '_copy_notice'):
            popup = getattr(self, name, None)
            if popup is not None:
                popup.hide()
        selection = getattr(self, '_selection_quick_translate', None)
        if selection is not None:
            selection.dispose()
            self._selection_quick_translate = None
        if getattr(self, '_main_translation_running', False):
            self._main_discard_result = True
            self._argos_cancel_requested.set()
        radial = getattr(self, '_radial_menu', None)
        if radial is not None:
            radial.dispose()
        importer = getattr(self, '_image_importer', None)
        if importer is not None:
            importer.cancel()
        assistant = getattr(self, '_desktop_assistant', None)
        if assistant is not None:
            assistant.dispose()
            self._desktop_assistant = None
        if not getattr(self, '_background_services', True):
            _save_profile_if_possible(self, "shutdown")
            super().closeEvent(event)
            return
        try:
            if hasattr(self, "hotkey_thread") and self.hotkey_thread is not None:
                self.hotkey_thread.stop()
                self.hotkey_thread.join(timeout=0.5)
        except Exception as e:
            print(f"Error stopping OCR hotkey thread: {e}")
        try:
            if hasattr(self, "copy_hotkey_thread") and self.copy_hotkey_thread is not None:
                self.copy_hotkey_thread.stop()
                self.copy_hotkey_thread.join(timeout=0.5)
        except Exception as e:
            print(f"Error stopping copy hotkey thread: {e}")
        try:
            if hasattr(self, "translate_hotkey_thread") and self.translate_hotkey_thread is not None:
                self.translate_hotkey_thread.stop()
                self.translate_hotkey_thread.join(timeout=0.5)
        except Exception as e:
            print(f"Error stopping translate hotkey thread: {e}")
        try:
            if hasattr(self, "fullscreen_translate_hotkey_thread") and self.fullscreen_translate_hotkey_thread is not None:
                self.fullscreen_translate_hotkey_thread.stop()
                self.fullscreen_translate_hotkey_thread.join(timeout=0.5)
        except Exception as e:
            print(f"Error stopping fullscreen translate hotkey thread: {e}")
        try:
            if hasattr(self, "translate_selection_hotkey_thread") and self.translate_selection_hotkey_thread is not None:
                self.translate_selection_hotkey_thread.stop()
                self.translate_selection_hotkey_thread.join(timeout=0.5)
        except Exception as e:
            print(f"Error stopping selection hotkey thread: {e}")
        try:
            thread = getattr(self, "translate_replace_selection_hotkey_thread", None)
            if thread is not None:
                thread.stop()
                thread.join(timeout=0.5)
        except Exception as e:
            print(f"Error stopping replace-selection hotkey thread: {e}")
        try:
            if hasattr(self, "toggle_window_hotkey_thread") and self.toggle_window_hotkey_thread is not None:
                self.toggle_window_hotkey_thread.stop()
                self.toggle_window_hotkey_thread.join(timeout=0.5)
        except Exception as e:
            print(f"Error stopping window toggle hotkey thread: {e}")
        try:
            thread = getattr(self, "game_translate_hotkey_thread", None)
            if thread is not None:
                thread.stop()
                thread.join(timeout=0.5)
        except Exception as e:
            print(f"Error stopping dynamic translation hotkey thread: {e}")
        try:
            listener = getattr(self, 'repeat_area_hotkey_thread', None)
            if listener is not None:
                listener.stop()
                listener.join(timeout=0.5)
        except Exception:
            logging.exception("Could not stop the repeat area shortcut")
        try:
            listener = getattr(self, 'radial_menu_hotkey_thread', None)
            if listener is not None:
                listener.stop()
                listener.join(timeout=0.5)
        except Exception:
            logging.exception("Could not stop the radial menu shortcut")
        try:
            from mode_coordinator import stop_active_mode
            stop_active_mode()
        except Exception:
            # A partially initialized optional OCR backend must never block the
            # ordinary application shutdown path.
            pass
        from ocr_readiness import SERVICE
        SERVICE.shutdown()
        _save_profile_if_possible(self, "shutdown")
        tray_icon = getattr(self, "tray_icon", None)
        if tray_icon is not None:
            tray_icon.hide()  # Убираем иконку из трея
        event.accept()
        if quit_on_close:
            # setQuitOnLastWindowClosed(False) keeps the tray app alive.
            # Without a tray the close button must also exit the event loop.
            app = QApplication.instance()
            if app is not None and app.thread().loopLevel():
                app.quit()

    def exit_app(self):
        """Полный выход из приложения (вызывается из трея)."""
        self.force_quit = True
        self.close()
        # Явно завершаем приложение Qt
        QApplication.instance().quit()
        # Return from the Qt callback so exec_() can finish the normal cleanup.

    def _confirm_argos_package_install(self, pair_label):
        from translation_availability import MissingProvider, offer_provider_recovery
        source, target = (part.strip().lower() for part in pair_label.split('→'))
        context = _main_recovery_context(self)
        if context is None:
            return False
        choice = offer_provider_recovery(self, MissingProvider('argos', source, target),
                                         TRANSLATION_PROVIDER_OPTIONS, self.current_interface_language,
                                         allow_download=True)
        if context != _main_recovery_context(self):
            return False
        if choice == 'download':
            return True
        if choice == 'install':
            _open_translation_packages(self, 'argos', source, target)
        elif choice and self._set_translation_provider(choice):
            self.translate_input_text()
        return False

    def _set_translation_provider(self, engine):
        # Retries read the active provider from the persisted profile. A failed
        # switch must never retry on a different service or leak into a later save.
        if not try_save_preferences(self, {'translator_engine': engine}):
            return False
        invalidate_config_cache()
        self._retire_main_translation_if_changed()
        panel = getattr(self, 'main_engine_status_panel', None)
        summary = panel.findChild(QLabel, 'mainTranslatorSummary') if panel is not None else None
        if summary is not None:
            summary.setText(f'{ui_text(self.current_interface_language, "translator")}: {provider_display_name(engine, self.current_interface_language)}')
        settings = getattr(self, '_cached_settings_window', None)
        if settings is not None:
            settings._set_translator_combo_silently(engine)
        return True

    def _show_argos_progress(self, text, percent=0, determinate=False):
        if self._argos_progress is None:
            self._argos_progress = TesseractInstallProgressDialog(
                self,
                title="Argos",
                in_progress_attr="_main_translation_running",
                cancel_callback=self._request_argos_install_cancel,
            )
            self._argos_progress.setCancelButtonText(ui_text(self.current_interface_language, "cancel"))
            self._argos_progress.setWindowModality(Qt.NonModal)
            self._argos_progress.setAutoClose(False)
            self._argos_progress.setAutoReset(False)
            self._argos_progress.setMinimumDuration(0)
            self._argos_progress.setMinimumWidth(430)
            self._argos_progress.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
            try:
                progress_frame = self._argos_progress.frameGeometry()
                progress_frame.moveCenter(self.frameGeometry().center())
                self._argos_progress.move(progress_frame.topLeft())
            except Exception:
                pass
        self._argos_progress.setLabelText(str(text))
        if determinate:
            self._argos_progress.setRange(0, 100)
            self._argos_progress.setValue(max(0, min(100, int(percent))))
        else:
            self._argos_progress.setRange(0, 0)
        if not self._argos_progress.isVisible() and not getattr(self._argos_progress, "_user_minimized", False):
            self._argos_progress.show()
        self._argos_progress.bring_to_front()
        if self._argos_install_required:
            self._report_main_argos_package(str(text), percent if determinate else None)

    def _report_main_argos_package(self, text, percent=None, kind='running'):
        settings = self.settings_window or self._cached_settings_window
        if settings is not None:
            settings._report_engine_task('argos', text, percent, kind)
            if kind != 'running':
                dialog = getattr(settings, '_language_manager_dialog', None)
                if dialog is not None:
                    dialog._refresh_engine_table(dialog.argos_table)
                    dialog._refresh_activation()
        else:
            self.set_engine_task_status(dict(text='Argos: ' + text, percent=percent, kind=kind))

    @QtCore.pyqtSlot(str)
    def _on_argos_status(self, message):
        if not self._argos_install_required or self._argos_cancel_requested.is_set():
            return
        pair_label = self._argos_active_pair
        message_lower = str(message or "").lower()
        if "индекса" in message_lower or "prepar" in message_lower:
            text = ui_text(self.current_interface_language, "argos_preparing").format(pair=pair_label)
        elif "загрузка" in message_lower or "download" in message_lower:
            text = ui_text(self.current_interface_language, "argos_downloading").format(pair=pair_label)
        elif "установка" in message_lower or "install" in message_lower or "установлен" in message_lower:
            text = ui_text(self.current_interface_language, "argos_installing").format(pair=pair_label)
            self._argos_cancel_enabled = False
            if self._argos_progress is not None:
                self._argos_progress.cancel_button.setEnabled(False)
                self._argos_progress.close_button.setEnabled(False)
        else:
            text = str(message)
        self._show_argos_progress(text, determinate=False)

    @QtCore.pyqtSlot(str, int, int)
    def _on_argos_progress(self, pair_label, downloaded_bytes, total_bytes):
        if not self._argos_install_required or self._argos_cancel_requested.is_set():
            return
        if pair_label:
            self._argos_active_pair = str(pair_label)
        text = ui_text(self.current_interface_language, "argos_downloading").format(
            pair=self._argos_active_pair
        )
        if total_bytes > 0:
            percent = int(max(0, min(100, downloaded_bytes * 100 / total_bytes)))
            self._show_argos_progress(text, percent=percent, determinate=True)
        else:
            self._show_argos_progress(text, determinate=False)

    def _request_argos_install_cancel(self):
        if (not self._main_translation_running or not self._argos_cancel_enabled
                or self._argos_cancel_requested.is_set()):
            return
        self._argos_cancel_requested.set()
        text = ui_text(self.current_interface_language, "argos_canceling")
        self._show_argos_progress(text, determinate=False)
        if self._argos_progress is not None:
            self._argos_progress.cancel_button.setEnabled(False)
            self._argos_progress.close_button.setEnabled(False)

    def _retire_main_translation_if_changed(self):
        context = getattr(self, '_main_request_context', None)
        if (not self._main_translation_running or getattr(self, '_main_discard_result', False)
                or context is None or context == _main_translation_context(self)):
            return
        self._main_discard_result = True
        self._main_streamed_text = ''
        self._main_result_progress = None
        self._main_result_snapshot = self._main_previous_snapshot
        self._main_reset_preview = True
        self._update_main_preview_windows('')
        if self._main_result_snapshot is None:
            try:
                self.main_result_view.clear()
            except (AttributeError, RuntimeError):
                pass  # Settings may own the page while the provider changes.
        self._restore_main_result_widgets()
        if not self._argos_install_required:
            # Release the composer immediately. The old worker owns this
            # cancellation token; the next request must get a different one.
            self._argos_cancel_requested.set()
            self._finish_main_translation_state()

    def _finish_main_translation_state(self, translated_text=None, error=''):
        self._main_request_context = None
        self._main_previous_snapshot = None
        self._main_retry_context = None
        package_task = self._argos_install_required
        self._update_main_preview_windows(translated_text, error=error)
        self._main_translation_running = False
        notify_activity(self, 'idle' if self._argos_cancel_requested.is_set() else 'error' if error else 'success')
        self._main_result_progress = None
        self._argos_install_required = False
        self._argos_cancel_enabled = False
        if package_task:
            from settings_window import engine_text, language_manager_text
            canceled = self._argos_cancel_requested.is_set()
            message = (error or language_manager_text(self.current_interface_language, 'canceled') if canceled
                       else error or engine_text(self.current_interface_language, 'done'))
            self._report_main_argos_package(message, kind='idle' if canceled else 'failed' if error else 'done')
        if getattr(self, "translate_button", None) is not None:
            try:
                self._update_main_translate_button()
            except RuntimeError:
                pass
        if self._argos_progress is not None:
            progress = self._argos_progress
            self._argos_progress = None
            try:
                progress.blockSignals(True)
                progress.hide()
                progress.close()
                progress.deleteLater()
            except Exception:
                pass
        try:
            self.main_result_expand_button.setEnabled(True)
            self._refresh_main_result_caption()
        except (AttributeError, RuntimeError):
            pass  # The main page may have been replaced by Settings.

    def _present_main_translation_result(self, translated_text, source_text="",
                                         source_lang="", target_lang=""):
        if not str(translated_text or '').strip():
            QMessageBox.warning(self, ui_text(self.current_interface_language, 'translation_error'),
                                ui_text(self.current_interface_language, 'translation_error'))
            return
        config = get_cached_config()
        auto_copy = config.get("copy_translated_text", False)
        lang = config.get("interface_language", "ru")
        save_translation_history(source_text, translated_text, target_lang)
        if result_window_hidden_for(config, "main"):
            # Hiding the result window explicitly makes the clipboard the only
            # delivery channel, independent of the auto-copy preference.
            copied = copy_result_text(translated_text, config=config)
            dialog_text = TRANSLATION_RESULT_DIALOG_TEXT.get(
                lang, TRANSLATION_RESULT_DIALOG_TEXT["en"]
            )
            self._show_status_signal.emit(dialog_text['copied'] if copied else dialog_text['copy_failed'])
            timer = getattr(self, '_status_dismiss', None)
            if timer is not None:
                timer.start(1200)
            if not copied:
                self._show_inline_main_result(translated_text, source_text, source_lang, target_lang)
            return
        if auto_copy:
            copy_result_text(translated_text, config=config)
        self._show_inline_main_result(translated_text, source_text, source_lang, target_lang)

    def _start_argos_translation(self, text, source_code, target_code):
        if self._main_translation_running:
            return
        pair_label = f"{source_code.upper()}→{target_code.upper()}"
        try:
            package_installed = (
                source_code,
                target_code,
            ) in translater.argos_installed_translation_pairs_fast()
        except Exception as exc:
            self._show_argos_translation_error(str(exc), pair_label)
            return
        if not package_installed and not self._confirm_argos_package_install(pair_label):
            return

        self._start_main_translation(text, source_code, target_code, 'argos', package_installed)

    def _start_main_translation(self, text, source_code, target_code, engine, package_installed=True):
        if self._main_translation_running:
            return
        if engine == 'argos' and not package_installed:
            from settings_window import _package_mutation_busy
            settings = self.settings_window or self._cached_settings_window
            if settings is not None and _package_mutation_busy(settings):
                # Online/installed translators remain usable; another package
                # mutation must finish or be cancelled before adding this one.
                settings.show_ocr_language_manager('argos', source_code, target_code)
                return
        if engine != 'argos':
            context = _main_recovery_context(self)
            chosen = _resolve_translation_provider(self, engine, source_code, target_code, self.current_interface_language)
            if not chosen or context is None or context != _main_recovery_context(self):
                return
            if chosen != engine:
                if not self._set_translation_provider(chosen):
                    return
                engine = chosen
        pair_label = f"{source_code.upper()}→{target_code.upper()}"

        self._main_translation_running = True
        self._main_discard_result = False
        self._main_provider_request_id = getattr(self, '_main_provider_request_id', 0) + 1
        provider_request_id = self._main_provider_request_id
        self._main_request_context = _main_translation_context(self)
        self._main_previous_snapshot = getattr(self, '_main_result_snapshot', None)
        self._main_retry_context = _main_recovery_context(self)
        notify_activity(self, 'busy')
        self._argos_install_required = not package_installed
        self._argos_cancel_enabled = not package_installed
        self._argos_active_pair = pair_label
        self._main_active_request = (text, source_code, target_code)
        self._main_active_engine = engine
        self._main_preview_dialogs = []
        self._main_streamed_text = ''
        self._main_result_progress = None
        self._main_result_error = ''
        self._main_reset_preview = True
        cancelled = self._argos_cancel_requested = threading.Event()
        self._refresh_main_result_caption()
        if hasattr(self, "translate_button"):
            self.translate_button.setEnabled(False)
        if not package_installed:
            self._show_argos_progress(
                ui_text(self.current_interface_language, "argos_preparing").format(pair=pair_label),
                determinate=False,
            )

        def publish(event, *args):
            try:
                self._main_worker_event.emit(provider_request_id, event, args)
            except RuntimeError:
                pass  # The owner may have been destroyed while the worker was returning.

        def worker():
            try:
                translated_text = translater.translate_text(
                    text,
                    source_code,
                    target_code,
                    engine=engine,
                    status_callback=(lambda *args: publish('status', *args)) if not package_installed else None,
                    progress_callback=(lambda *args: publish('progress', *args)) if not package_installed else None,
                    cancel_callback=cancelled.is_set,
                    partial_callback=lambda *args: publish('partial', *args),
                )
                publish('done', str(translated_text or ''))
            except (translater.ArgosInstallCancelledError, translater.TranslationCancelledError):
                publish('cancel')
            except translater.OfflineProviderUnavailable as exc:
                publish('unavailable', exc.issue)
            except Exception as exc:
                if not cancelled.is_set():
                    logging.getLogger('clickntranslate.translation').exception(
                        '%s translation failed for %s', engine, pair_label
                    )
                publish('error', str(exc))

        try:
            threading.Thread(target=worker, daemon=True).start()
        except Exception as exc:
            self._on_main_worker_event(provider_request_id, 'error', (str(exc),))

    @QtCore.pyqtSlot(int, str, object)
    def _on_main_worker_event(self, request_id, event, args):
        if request_id != self._main_provider_request_id or not self._main_translation_running:
            return
        self._retire_main_translation_if_changed()
        if not self._main_translation_running:
            return
        if event == 'status':
            self._on_argos_status(*args)
        elif event == 'progress':
            self._on_argos_progress(*args)
        elif getattr(self, '_main_discard_result', False):
            if event != 'partial':
                # An approved package install can finish independently of its
                # obsolete text. Report that job without publishing the text.
                error = ''
                if self._argos_install_required and not self._argos_cancel_requested.is_set():
                    if event == 'error':
                        error = args[0]
                    elif event == 'unavailable':
                        error = args[0].message(self.current_interface_language)
                self._finish_main_translation_state(error=error)
        elif event == 'partial':
            self._on_main_translation_partial(*args)
        elif event == 'done':
            self._on_main_translation_done(*args)
        elif event == 'error':
            self._on_main_translation_error(*args)
        elif event == 'unavailable':
            self._on_main_provider_unavailable(request_id, *args)
        elif event == 'cancel':
            self._on_argos_translation_cancelled()

    @QtCore.pyqtSlot(str, int, int)
    def _on_main_translation_partial(self, text, done, total):
        if not self._main_translation_running or self._argos_cancel_requested.is_set():
            return
        self._main_streamed_text = text
        self._main_result_progress = (done, total)
        self._update_main_preview_windows(text, done, total)
        if result_window_hidden_for(get_cached_config(), 'main'):
            return
        if self._argos_progress is not None:
            self._argos_progress.hide()
        source_text, source_code, target_code = self._main_active_request
        self._show_inline_main_result(text, source_text, source_code, target_code)

    @QtCore.pyqtSlot(str)
    def _on_main_translation_done(self, translated_text):
        if self._argos_cancel_requested.is_set():
            self._on_argos_translation_cancelled()
            return
        error = '' if translated_text.strip() else ui_text(self.current_interface_language, 'translation_error')
        self._finish_main_translation_state(translated_text, error)
        source_text, source_code, target_code = self._main_active_request
        self._present_main_translation_result(
            translated_text,
            source_text=source_text,
            source_lang=source_code,
            target_lang=target_code,
        )

    @QtCore.pyqtSlot(int, object)
    def _on_main_provider_unavailable(self, request_id, issue):
        if not self._main_translation_running or request_id != self._main_provider_request_id:
            return
        if self._argos_cancel_requested.is_set():
            self._on_argos_translation_cancelled()
            return
        background = self._argos_install_required and getattr(self._argos_progress, '_user_minimized', False)
        context = self._main_retry_context
        self._finish_main_translation_state(error=issue.message(self.current_interface_language))
        if background or context is None or context != _main_recovery_context(self):
            return  # Never offer to send a newer draft to an alternative provider.
        from translation_availability import offer_provider_recovery
        chosen = offer_provider_recovery(self, issue, TRANSLATION_PROVIDER_OPTIONS, self.current_interface_language)
        if context != _main_recovery_context(self):
            return
        if chosen == 'install':
            _open_translation_packages(self, issue.engine, issue.source, issue.target)
        elif chosen and self._set_translation_provider(chosen):
            self.translate_input_text()

    @QtCore.pyqtSlot(str)
    def _on_main_translation_error(self, error_text):
        if self._argos_cancel_requested.is_set():
            self._on_argos_translation_cancelled()
            return
        background = self._argos_install_required and getattr(self._argos_progress, '_user_minimized', False)
        self._main_result_error = str(error_text)
        self._finish_main_translation_state(error=error_text)
        if background:
            return
        if self._main_active_engine == 'argos':
            self._show_argos_translation_error(error_text, self._argos_active_pair)
        else:
            QMessageBox.warning(self, ui_text(self.current_interface_language, 'translation_error'), error_text)

    def _show_argos_translation_error(self, error_text, pair_label=""):
        dialog = ArgosTranslationErrorDialog(
            self,
            pair_label,
            error_text,
            lang=self.current_interface_language,
            theme=self.current_theme,
        )
        dialog.exec_()

    @QtCore.pyqtSlot()
    def _on_argos_translation_cancelled(self):
        if getattr(self, '_main_discard_result', False):
            self._finish_main_translation_state()
            return
        background = self._argos_install_required and getattr(self._argos_progress, '_user_minimized', False)
        self._finish_main_translation_state(error=ui_text(self.current_interface_language, 'argos_install_cancelled'))
        if background:
            return
        QMessageBox.information(
            self,
            "Argos",
            ui_text(self.current_interface_language, "argos_install_cancelled"),
        )

    def translate_input_text(self):
        if self._main_translation_running or getattr(getattr(self, '_image_importer', None), 'busy', False):
            return
        text = _translation_editor_text(self.text_input)
        if text.strip():
            source_code = language_code_from_name(self.source_lang.currentText(), self.current_interface_language)
            target_code = language_code_from_name(self.target_lang.currentText(), self.current_interface_language)
            engine = str(get_cached_config().get("translator_engine", "Google")).lower()
            if engine == "argos":
                self._start_argos_translation(text, source_code, target_code)
                return
            self._start_main_translation(text, source_code, target_code, engine)

    def _update_main_translate_button(self, *_args):
        """Translate is only meaningful with a language pair and non-empty text."""
        if getattr(self, "translate_button", None) is None:
            return
        try:
            pair = self.target_lang.count() > 0
            text = bool(_translation_editor_text(self.text_input).strip())
            image_busy = getattr(getattr(self, '_image_importer', None), 'busy', False)
            self.translate_button.setEnabled(pair and text and not self._main_translation_running and not image_busy)
        except RuntimeError:
            pass

    def minimize_to_tray(self, *, tray_available=None):
        if tray_available is None:
            tray_available = self.has_tray()
        # At Windows login a missing tray may be temporary. Even calling
        # showMinimized() here can flash a never-shown window. A manual
        # shortcut still restores this instance while Explorer is starting.
        waiting_for_shell = platform_support.IS_WINDOWS and getattr(self, '_shadow_start_pending', False)
        if not tray_available and not waiting_for_shell:
            # Hiding without a tray icon would leave no way to bring the app
            # back, so minimize to the taskbar instead.
            self.minimize_to_taskbar()
            return
        self._window_hide_destination = "tray"
        if platform_support.IS_MAC and not self.isMinimized():
            self._window_restore_position = self.pos()
        self.hide()
        self._set_macos_dock_visible(False)

_translation_result_dialogs = []


def _install_linux_desktop_entry():
    """Put the app in the application menu on first run.

    An AppImage or an extracted tarball is not registered with the desktop, so
    without this there is no launcher icon and no right-click capture actions.
    The entry is rewritten whenever the executable path changes, which is what
    happens when the user downloads a new AppImage.
    """
    try:
        import linux_desktop

        executable = portable_paths.public_executable_path()
        entry_path = linux_desktop.application_entry_path()
        expected = linux_desktop.desktop_entry_text(executable)
        try:
            with open(entry_path, encoding="utf-8") as handle:
                if handle.read() == expected:
                    return
        except OSError:
            pass
        linux_desktop.install_desktop_entry(executable, resource_path("icons/icon.ico"))
        logging.info(f"Desktop entry installed: {entry_path}")
    except Exception:
        # Desktop integration is a convenience; never let it stop startup.
        logging.exception("Could not install the desktop entry")


def _forget_translation_result_dialog(dialog):
    try:
        _translation_result_dialogs.remove(dialog)
    except ValueError:
        pass


def _live_translation_result_dialogs():
    live = []
    for dialog in _translation_result_dialogs:
        try:
            if dialog is not None and dialog.isVisible():
                live.append(dialog)
        except RuntimeError:
            continue
    return live


# --- Универсальный диалог перевода ---
def show_translation_dialog(parent, translated_text, auto_copy=True, lang='ru', theme='Темная',
                            source_text="", source_lang="", target_lang="",
                            result_mode="main"):
    copy_failed = auto_copy and not copy_result_text(translated_text)
    _translation_result_dialogs[:] = _live_translation_result_dialogs()
    dialog = TranslationResultDialog(
        parent,
        translated_text,
        auto_copy=auto_copy,
        lang=lang,
        theme=theme,
        source_text=source_text,
        source_lang=source_lang,
        target_lang=target_lang,
        result_mode=result_mode,
    )
    if copy_failed:
        dialog._set_status(dialog.text['copy_failed'])
    stack_index = min(len(_translation_result_dialogs), 4)
    dialog._stack_offset = QtCore.QPoint(18 * stack_index, 48 * stack_index)
    dialog.setAttribute(Qt.WA_DeleteOnClose, True)
    dialog.finished.connect(lambda _result, item=dialog: _forget_translation_result_dialog(item))
    _translation_result_dialogs.append(dialog)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    return dialog

def _prepare_ocr_overlays_on_gui_thread():
    """Create cached OCR widgets only from QApplication's owning thread."""
    app = QApplication.instance()
    if app is None:
        return
    if QtCore.QThread.currentThread() != app.thread():
        logging.error("Refusing to prepare OCR overlays outside the GUI thread")
        return

    from ocr import prepare_overlay

    for mode in ("ocr", "copy", "translate"):
        prepare_overlay(mode)


def _warm_up_ocr_after_window_is_visible():
    """Log startup without loading models, probing engines or creating overlays.

    The first explicit OCR action creates its own widgets and worker. Keeping
    this hook preserves launch diagnostics without idle CPU/RAM warm-up.
    """
    try:
        config = get_cached_config()
        logging.info("=" * 50)
        logging.info("%s started", APP_WINDOW_TITLE)
        logging.info(f"OCR Engine: {config.get('ocr_engine', 'Windows').upper()}")
        logging.info(f"Translator: {config.get('translator_engine', 'Google').upper()}")
        logging.info(f"OCR Language: {config.get('last_ocr_language', 'ru').upper()}")
        logging.info("=" * 50)
    except Exception:
        logging.exception("Startup diagnostics failed")


if __name__ == "__main__":
    if "--candidate-smoke-test" in sys.argv:
        from candidate_smoke import run
        report_index = sys.argv.index("--candidate-smoke-test") + 1
        if report_index >= len(sys.argv):
            raise SystemExit("--candidate-smoke-test requires an output JSON path.")
        raise SystemExit(run(sys.modules[__name__], sys.argv[report_index]))
    if "--macos-permission-report" in sys.argv:
        if not platform_support.IS_MAC:
            raise SystemExit("The permission diagnostic requires macOS.")
        from macos_desktop import write_permission_report
        report_index = sys.argv.index("--macos-permission-report") + 1
        if report_index >= len(sys.argv):
            raise SystemExit("--macos-permission-report requires an output JSON path.")
        write_permission_report(sys.argv[report_index], capture="--macos-capture-check" in sys.argv)
        raise SystemExit(0)
    if "--smoke-test" in sys.argv:
        if not platform_support.IS_MAC:
            raise SystemExit("The native bundle smoke check is for macOS.")
        from macos_smoke import run
        raise SystemExit(run(sys.modules[__name__], sys.argv[sys.argv.index("--smoke-test") + 1]))
    # ONNX Runtime and torch can fail to initialize after Qt on Windows. The
    # optional RapidOCR/EasyOCR engines therefore run in the non-Qt worker.
    if sys.platform == "win32":
        os.environ["CLICKNTRANSLATE_USE_OCR_WORKER"] = "1"


    # --- Обработка вызова как OCR подпроцесса -----------------
    if len(sys.argv) > 1 and sys.argv[1] in ("ocr", "copy", "translate"):
        from ocr import run_screen_capture
        mode_arg = sys.argv[1]
        run_screen_capture(mode="ocr" if mode_arg == "ocr" else mode_arg)
        sys.exit(0)

    # --- Linux: команды рабочего стола вместо глобальных хоткеев ------------
    # Пользователь назначает `clickntranslate --ocr` (и т.д.) в настройках своей
    # среды; такой запуск передаёт команду уже работающему экземпляру.
    _requested_shortcut_action = ""
    for _argument in sys.argv[1:]:
        _candidate = _argument[2:] if _argument.startswith("--") else ""
        if _candidate in platform_support.SHORTCUT_ACTIONS:
            _requested_shortcut_action = _candidate
            break

    _command_server = None
    if (platform_support.IS_LINUX or platform_support.IS_MAC) and not LAYOUT_EDITOR_MODE:
        import single_instance

        # A second login entry can race the first launch after a migration.
        # Observe ownership without opening a deliberately hidden window.
        _probe_only = not _requested_shortcut_action and _started_from_autostart()
        _forward_status = single_instance.send_command_status(
            _requested_shortcut_action or "show", probe_only=_probe_only)
        if _forward_status is single_instance.CommandStatus.ACCEPTED:
            if _requested_shortcut_action or _started_from_autostart():
                sys.exit(0)  # A desktop action is forwarded without an interactive prompt.
            if not _replace_existing_instance():
                sys.exit(0)
            invalidate_config_cache()
            _forward_status = single_instance.CommandStatus.UNAVAILABLE
        if _forward_status is not single_instance.CommandStatus.UNAVAILABLE:
            logging.error("Existing instance did not acknowledge command: %s", _forward_status.value)
            print("Click'n'Translate is busy or the command could not be confirmed.", file=sys.stderr)
            sys.exit(75)

        def _dispatch_shortcut_command(command):
            window = _main_window_ref
            if window is None:
                return
            try:
                window.handle_shortcut_command(command)
            except Exception:
                logging.exception(f"Shortcut command failed: {command}")

        _command_server = single_instance.CommandServer(_dispatch_shortcut_command, start_ready=False)
        if not _command_server.bind():
            # The first connect admitted nothing. Another launch may have won
            # ownership meanwhile; forwarding once here cannot replay that call.
            _forward_status = single_instance.send_command_status(
                _requested_shortcut_action or "show", probe_only=_probe_only)
            if _forward_status is single_instance.CommandStatus.ACCEPTED:
                if _requested_shortcut_action or _started_from_autostart():
                    sys.exit(0)
                if not _replace_existing_instance():
                    sys.exit(0)
                invalidate_config_cache()
                if not _command_server.bind():
                    _show_instance_replacement_error()
                    sys.exit(75)
            else:
                logging.error("Could not claim or forward to the command socket: %s", _forward_status.value)
                print("Click'n'Translate could not forward the command to the existing instance.", file=sys.stderr)
                sys.exit(75)
        _command_server.start()

    # The named mutex is held for this process's lifetime, including startup.
    _instance_guard = None
    if platform_support.IS_WINDOWS and not LAYOUT_EDITOR_MODE:
        from instance_lifecycle import WindowsInstanceGuard
        _instance_guard = WindowsInstanceGuard()
        if not _instance_guard.acquire():
            if _started_from_autostart() or _restore_same_install():
                sys.exit(0)
            if not _replace_existing_instance():
                _bring_existing_to_front()
                sys.exit(0)
            if not _instance_guard.acquire():
                # Another launch may win ownership while the old copy closes.
                # Never silently continue with a second GUI or close that new owner.
                _show_instance_replacement_error()
                _bring_existing_to_front()
                sys.exit(75)
            invalidate_config_cache()

    # Читаем конфиг
    start_minimized = False
    try:
        config_path = get_data_file("config.json")
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
            start_minimized = config.get("start_minimized", False)
    except Exception:
        pass
    app = _ensure_startup_application()
    if platform_support.IS_LINUX:
        app.setDesktopFileName(platform_support.DESKTOP_ENTRY_NAME.replace(".desktop", ""))
    app.setQuitOnLastWindowClosed(LAYOUT_EDITOR_MODE)
    if _SHOW_WINDOW_MESSAGE_ID:
        try:
            _single_instance_event_filter = _SingleInstanceMessageFilter()
            app.installNativeEventFilter(_single_instance_event_filter)
        except Exception:
            _single_instance_event_filter = None
    # Preserve the existing scheduling policy; performance changes below do
    # not trade foreground responsiveness for a lower process priority.
    try:
        HIGH_PRIORITY_CLASS = 0x00000080
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), HIGH_PRIORITY_CLASS)
    except Exception:
        pass
    if platform_support.IS_LINUX:
        # Before the window: the first run opens a modal welcome dialog, and the
        # launcher entry should not wait for the user to dismiss it.
        _install_linux_desktop_entry()

    window = _open_startup_main_window()
    if window is None:
        if _command_server is not None:
            _command_server.stop()
            _command_server.join(timeout=2.0)
        if platform_support.IS_MAC:
            dispose_native_application(app)
        sys.exit(75)
    _main_window_ref = window
    if _single_instance_event_filter is not None:
        _single_instance_event_filter.set_ready()
    if platform_support.IS_MAC:
        from macos_desktop import install_dock_reopen_handler
        app._mac_reopen_handler = install_dock_reopen_handler(
            app, lambda: window.handle_shortcut_command("show"))
    if _command_server is not None:
        _command_server.set_ready()
    # После обновления главное окно всегда показывается: пользователь должен
    # сразу увидеть, что запущена новая версия, даже если обычно стартует в трее.
    show_after_update = "--show-after-update" in sys.argv or _show_after_instance_replacement
    if "--show-after-update" in sys.argv:
        QTimer.singleShot(1500, window._show_pending_update_failure)
    if LAYOUT_EDITOR_MODE:
        window.show()
        from layout_editor import start_layout_editor
        _layout_editor_panel = start_layout_editor(window)
    elif (_should_start_in_shadow_mode(window.start_minimized, show_after_update)
          or (_requested_shortcut_action == "radial-menu" and not show_after_update)):
        # A desktop shortcut can open the wheel over the user's selection on a cold start.
        if _requested_shortcut_action == 'radial-menu' and app.platformName().startswith('wayland') and not window.has_tray():
            # Compositors with no system tray can ignore showMinimized() and
            # cover the source application. The launcher can always reopen us.
            window.hide()
        else:
            window.minimize_to_tray()
    else:
        window.show()
        if show_after_update:
            window.showNormal()
            window.raise_()
            window.activateWindow()
    from update_handshake import acknowledge_ready
    _update_package_root = get_portable_dir() if platform_support.IS_WINDOWS and getattr(sys, 'frozen', False) else None
    QTimer.singleShot(0, lambda: acknowledge_ready(sys.argv[1:], APP_VERSION, _update_package_root))
    # Первый запуск из ярлыка рабочего стола: экземпляра ещё не было, поэтому
    # действие выполняем сами, как только окно готово.
    if _requested_shortcut_action:
        QTimer.singleShot(
            0, lambda: window.handle_shortcut_command(_requested_shortcut_action)
        )

    if not LAYOUT_EDITOR_MODE:
        threading.Thread(
            target=_warm_up_ocr_after_window_is_visible,
            name="ClicknTranslateStartupWarmup",
            daemon=True,
        ).start()
    try:
        app.exec_()
    finally:
        if _command_server is not None:
            _command_server.stop()
            _command_server.join(timeout=2.0)
        if platform_support.IS_MAC:
            dispose_native_application(app)
