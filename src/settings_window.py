from icon_rendering import load_icon
from button_styles import button_qss, button_palette, standard_buttons, paint_down_arrow
from number_controls import ChoiceStepper, StepperFrame
from atomic_storage import ensure_json_file
from settings_persistence import save_preferences, save_profile, try_save_preferences
from numeric_stepper import NumericStepper
from control_hints import control_hint
from settings_sections import (
    PAGE_APPLICATION, PAGE_TRANSLATION, PAGE_DYNAMIC, PAGE_COMPANION, PAGE_OCR,
    PAGE_COUNT, VISUAL_PAGE_ORDER, page_caption, section_text,
)
from package_table import PackageTable
from engine_center_widgets import EngineCenterSurface, EngineActivationButton, EngineTaskLabel
from ui_scaling import DEFAULT_SCALE, MAX_SCALE, MIN_SCALE, SCALE_STEP, ScalePercentEdit, ScaleArrowButton, ScaledIconToolButton, native_window_parent, position_embedded_combo_popup, combo_popup_geometry, widget_global_point, widget_global_rect
from PyQt5 import sip
import os
import json
import math
import webbrowser
import requests
import zipfile
import tempfile
import shutil
import threading
import hashlib
import sys
import subprocess
import platform
import re
import time
import ctypes
import logging
import base64
import importlib.util
from pathlib import Path
from package_installation import install_directory
from rapidocr_models import RAPIDOCR_VERSION
from component_runtime import managed_install_supported
from component_texts import update_label as component_update_label
from urllib.parse import quote, urlparse
import update_dialog
from update_dialog import UpdateProgressDialog
try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows development hosts
    winreg = None
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QCheckBox, QKeySequenceEdit,
    QMessageBox, QTextEdit, QHBoxLayout, QComboBox, QSpacerItem, QSizePolicy, QApplication, QToolButton,
    QDialog, QProgressBar, QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QLineEdit, QFrame, QGridLayout, QScrollArea, QStackedWidget, QRadioButton
)
from PyQt5.QtCore import Qt, QMetaObject, QUrl, pyqtSlot
from PyQt5.QtGui import QDesktopServices, QKeySequence, QIcon, QColor, QBrush
from PyQt5 import QtCore, QtGui, QtWidgets
from styled_dialogs import (
    StyledMessageBox,
    tooltip_stylesheet,
    accent_check_pixmap,
    install_accent_controls,
    set_widget_stylesheet,
    tooltip_text,
)

QMessageBox = StyledMessageBox
from app_version import APP_VERSION
import platform_support
import portable_paths
from languages import (
    LANGUAGES as APP_LANGUAGES,
    easyocr_language_codes,
    language_display_name,
    language_pair_name,
    language_icon_path,
    locale_icon_path,
    tesseract_language_code,
    windows_ocr_tag,
)

# Импортируем функцию инвалидации кэша (ленивый импорт для избежания циклического импорта)
def _invalidate_main_config_cache():
    for module_name in ("main", "__main__"):
        module = sys.modules.get(module_name)
        invalidate_config_cache = getattr(module, "invalidate_config_cache", None)
        if callable(invalidate_config_cache):
            try:
                invalidate_config_cache()
            except Exception:
                pass
    ocr_module = sys.modules.get("ocr")
    invalidate_ocr = getattr(ocr_module, "invalidate_ocr_config_cache", None)
    if callable(invalidate_ocr):
        try:
            invalidate_ocr()
        except Exception:
            pass

def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), relative_path)


def _frozen_executable_dir():
    return portable_paths.frozen_executable_dir()


def _portable_base_dir():
    return portable_paths.portable_base_dir()


def _public_executable_path():
    return portable_paths.public_executable_path()


GITHUB_OWNER = "jabrailkhalil"
GITHUB_REPO = "clickntranslate"
GITHUB_RELEASES_PAGE = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/"
GITHUB_LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
UPDATE_API_ENV = "CLICKNTRANSLATE_UPDATE_API_URL"
UPDATE_TOKEN_ENV = "CLICKNTRANSLATE_UPDATE_TOKEN"
INNO_UNINSTALL_KEY = (
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    r"\{70f13ecd-bf6d-4c9d-bba6-3fb112272e36}_is1"
)

logger = logging.getLogger("clickntranslate.settings")
# Windows component servicing takes one caller at a time. Two DISM sessions on
# the online image answer each other with "servicing is busy", so every query
# this app makes goes through here rather than racing the others.
_WINDOWS_SERVICING_LOCK = threading.Lock()
MICROSOFT_STORE_UPDATES_URI = "ms-windows-store://downloadsandupdates"
TESSERACT_BUNDLE_RELEASE_TAG = "v1.3.2"
TESSERACT_BUNDLE_NAME_WIN64 = "ClicknTranslate-tesseract-win64.zip"
TESSERACT_BUNDLE_SHA256_WIN64 = "b4414878875a3ee10afca0ba2c9d47342becb970045b3db4da8e01fd86258da4"
TESSERACT_BUNDLE_URL_WIN64 = (
    f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/download/"
    f"{TESSERACT_BUNDLE_RELEASE_TAG}/{TESSERACT_BUNDLE_NAME_WIN64}"
)
HYMT_MODEL_FILE = "HY-MT1.5-1.8B-Q4_K_M.gguf"
HYMT_MODEL_REVISION = "265b2e615a7dc9b06c435dc878829ad99a512ba2"
HYMT_MODEL_URL = (
    f"https://huggingface.co/tencent/HY-MT1.5-1.8B-GGUF/resolve/{HYMT_MODEL_REVISION}/"
    f"{HYMT_MODEL_FILE}?download=true"
)
HYMT_MODEL_SHA256 = "4383ac0c3c8e476de98ff979c2a3f069f8c4fb385e7860cf2d28da896cc477c7"
HYMT_RUNTIME_ARCHIVE_NAME_WIN64 = "llama-b9048-bin-win-cpu-x64.zip"
HYMT_RUNTIME_URL_WIN64 = (
    "https://github.com/ggml-org/llama.cpp/releases/download/b9048/"
    f"{HYMT_RUNTIME_ARCHIVE_NAME_WIN64}"
)
HYMT_RUNTIME_SHA256 = "7412d3b73de94b9d29d3a7f9f971c68f35bac3cc47c1a45fc60b01b962663938"
HYMT_LICENSE_URL = f"https://huggingface.co/tencent/HY-MT1.5-1.8B-GGUF/resolve/{HYMT_MODEL_REVISION}/License.txt?download=true"
HYMT_README_URL = f"https://huggingface.co/tencent/HY-MT1.5-1.8B-GGUF/resolve/{HYMT_MODEL_REVISION}/README.md?download=true"
HYMT_NOTICE_TEXT = (
    "Tencent HY is licensed under the Tencent HY Community License Agreement, "
    "Copyright (c) 2025 Tencent. All Rights Reserved. The trademark rights of "
    "\"Tencent HY\" are owned by Tencent or its affiliate."
)
HYMT_ENGINE_KEY = "hymt"
HYMT_ENGINE_DISPLAY = "Hy-MT"
RAPIDOCR_ENGINE_DISPLAY = "RapidOCR"
RAPIDOCR_PIP_PACKAGES = (f"rapidocr[rtl]=={RAPIDOCR_VERSION}",)
EASYOCR_ENGINE_DISPLAY = "EasyOCR"
EASYOCR_PYTHON_VERSION = "3.12.10"
EASYOCR_PYTHON_ARCHIVE = f"python-{EASYOCR_PYTHON_VERSION}-embed-amd64.zip"
EASYOCR_PYTHON_URL = (
    f"https://www.python.org/ftp/python/{EASYOCR_PYTHON_VERSION}/"
    f"{EASYOCR_PYTHON_ARCHIVE}"
)
EASYOCR_PYTHON_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
EASYOCR_PIP_WHEEL = "pip-25.2-py3-none-any.whl"
EASYOCR_PIP_URL = (
    "https://files.pythonhosted.org/packages/b7/3f/"
    "945ef7ab14dc4f9d7f40288d2df998d1837ee0888ec3659c813487572faa/"
    f"{EASYOCR_PIP_WHEEL}"
)
EASYOCR_PIP_SHA256 = "6d67a2b4e7f14d8b31b8b52648866fa717f45a1eb70e83002f4331d07e953717"
EASYOCR_EXTRA_INDEX_URL = "https://download.pytorch.org/whl/cpu"
# Keep this dependency set reproducible.  EasyOCR's metadata leaves most
# dependencies unpinned, which previously made an installation performed
# months after release depend on whatever PyPI happened to serve that day.
EASYOCR_PIP_PACKAGES = (
    "easyocr==1.7.2",
    "torch==2.12.1+cpu",
    "torchvision==0.27.1+cpu",
    "opencv-python-headless==5.0.0.93",
    "scipy==1.18.0",
    "numpy==2.5.1",
    "Pillow==12.3.0",
    "scikit-image==0.26.0",
    "python-bidi==0.6.11",
    "PyYAML==6.0.3",
    "Shapely==2.1.2",
    "pyclipper==1.4.0",
    "ninja==1.13.0",
    "filelock==3.32.2",
    "typing-extensions==4.16.0",
    "setuptools==81.0.0",
    "sympy==1.14.0",
    "networkx==3.6.1",
    "jinja2==3.1.6",
    "fsspec==2026.7.0",
    "mpmath==1.3.0",
    "MarkupSafe==3.0.3",
    "imageio==2.37.4",
    "tifffile==2026.7.31",
    "packaging==26.2",
    "lazy-loader==0.5",
)
# The tree above is resolved for our Windows Python 3.12/3.13 runtimes.
# A distribution's Python is whatever the distribution ships — 3.10 on
# Ubuntu 22.04 — and most of those pins have no wheel for it, so the install died
# with "No matching distribution found for scipy==1.18.0" before anything was
# installed. For an interpreter we do not control, pin EasyOCR itself and leave
# the rest to pip, which knows what fits that version. `--only-binary=:all:`
# still applies, so it stays wheels-only.
EASYOCR_PIP_PACKAGES_ANY_PYTHON = (
    "easyocr==1.7.2",
    "torch",
    "torchvision",
    "opencv-python-headless",
    "numpy<3",
)
# Do not apply this lock to an untested future Python version either.
EASYOCR_PINNED_PYTHONS = {(3, 12), (3, 13)}

from provider_catalog import TRANSLATION_PROVIDERS as TRANSLATOR_ENGINE_OPTIONS


def _update_feed_api_url():
    return (os.environ.get(UPDATE_API_ENV) or GITHUB_LATEST_RELEASE_API).strip()


def _update_request_headers(url="", accept_json=False):
    headers = {"User-Agent": f"ClicknTranslate/{APP_VERSION}"}
    if accept_json:
        headers["Accept"] = "application/vnd.github+json"

    token = (os.environ.get(UPDATE_TOKEN_ENV) or "").strip()
    if token:
        host = (urlparse(url or _update_feed_api_url()).hostname or "").lower()
        if host in ("api.github.com", "github.com"):
            headers["Authorization"] = f"Bearer {token}"
            if host == "api.github.com" and "/releases/assets/" in (urlparse(url).path or ""):
                headers["Accept"] = "application/octet-stream"
    return headers


def _update_asset_download_url(asset):
    token = (os.environ.get(UPDATE_TOKEN_ENV) or "").strip()
    if token and asset.get("url"):
        return asset.get("url")
    return asset.get("browser_download_url")


def _normalized_windows_path(path):
    try:
        return os.path.normcase(os.path.realpath(os.path.abspath(str(path or "")))).rstrip("\\/")
    except (OSError, TypeError, ValueError):
        return ""


def _inno_install_root():
    if winreg is None or os.name != "nt":
        return ""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, INNO_UNINSTALL_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, "InstallLocation")
    except OSError:
        return ""
    return _normalized_windows_path(value)


def _is_inno_installed_copy(app_dir=None):
    if portable_paths.is_windows_packaged() or not getattr(sys, "frozen", False):
        return False
    registered_root = _inno_install_root()
    current_root = _normalized_windows_path(app_dir or _portable_base_dir())
    return bool(registered_root and current_root and registered_root == current_root)


def _provider_kind_text(kind, lang):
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


def _translator_combo_labels(lang):
    return [
        name
        for _key, name, kind in TRANSLATOR_ENGINE_OPTIONS
    ]


TRANSLATOR_GROUP_TEXT = {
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


def _configure_engine_group_header(combo, index, foreground="#f4f6fb"):
    header_item = combo.model().item(index)
    if header_item is None:
        return
    header_item.setEnabled(False)
    header_font = header_item.font()
    header_font.setBold(True)
    header_item.setFont(header_font)
    header_item.setData(True, DropDownCombo.GROUP_HEADER_ROLE)
    background = getattr(combo, '_popup_background', '')
    if background:
        foreground = '#f4f6fb' if QColor(background).lightness() < 128 else '#202124'
    header_item.setForeground(QBrush(QColor(foreground)))


def _populate_grouped_translator_combo(
    combo,
    lang,
    foreground="#f4f6fb",
    installed_engines=None,
    ready_only=False,
):
    """Populate a compact combo with disabled online/offline group labels."""
    combo.clear()
    groups = TRANSLATOR_GROUP_TEXT.get(lang, TRANSLATOR_GROUP_TEXT["en"])
    installed = {str(engine).lower() for engine in (installed_engines or ())}
    engines_by_index = []
    visible_groups = []
    for kind in ("online", "offline", "api"):
        combo.addItem(f"  {groups.get(kind, 'API')}", None)
        header_index = combo.count() - 1
        engines_by_index.append(None)
        _configure_engine_group_header(combo, header_index, foreground)
        options = [
            option
            for option in TRANSLATOR_ENGINE_OPTIONS
            if option[2] == kind
            and (not ready_only or option[0].lower() in installed)
        ]
        if not options:
            combo.removeItem(header_index)
            engines_by_index.pop()
            continue
        visible_groups.append(kind)
        options = [
            option
            for _index, option in sorted(
                enumerate(options),
                key=lambda pair: (
                    0 if pair[1][0].lower() in installed else 1,
                    pair[0],
                ),
            )
        ]
        for engine, name, option_kind in options:
            combo.addItem(name, engine)
            option_index = combo.count() - 1
            engines_by_index.append(engine)
            combo.setItemData(
                option_index,
                _translator_combo_tooltip(engine, name, option_kind, lang),
                Qt.ToolTipRole,
            )
    from provider_categories import configure_categories
    configure_categories(combo, groups, tuple(visible_groups))
    return engines_by_index


class _DropDownProxyStyle(QtWidgets.QProxyStyle):
    """Use a real scrollable list instead of the GTK menu-style popup."""

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QtWidgets.QStyle.SH_ComboBox_Popup:
            return 0
        if hint in (QtWidgets.QStyle.SH_Menu_FlashTriggeredItem, QtWidgets.QStyle.SH_Menu_FadeOutOnHide):
            # Qt's hidePopup can otherwise run nested timed event loops for
            # selection flashing/fade-out before it releases the old list.
            return 0
        return super().styleHint(hint, option, widget, returnData)


class DropDownCombo(QComboBox):
    """Combo whose list opens under the field instead of on top of it.

    Qt lines the current row up with the closed control, so the list lands one
    pixel into the field and eats the coloured outline along that edge — and
    with a long list it can cover the field completely. Dropping it below,
    clear of the border, is what every other drop-down in this window does.
    """

    POPUP_GAP = 3
    ALIGN_POPUP_TO_TRAILING_EDGE = False
    GROUP_HEADER_ROLE = Qt.UserRole + 100
    aboutToShowPopup = QtCore.pyqtSignal()

    def set_group_header(self, index):
        _configure_engine_group_header(self, index)

    def initStyleOption(self, option):
        super().initStyleOption(option)
        # The native combo adds its placeholder in paintEvent, which this
        # control replaces to draw its own arrow and elide the label.
        if self.currentIndex() < 0 and not self.isEditable() and self.placeholderText():
            option.currentText = self.placeholderText()
            option.palette.setBrush(QtGui.QPalette.ButtonText,
                                    option.palette.brush(QtGui.QPalette.PlaceholderText))

    def _closed_display_text(self):
        option = QtWidgets.QStyleOptionComboBox()
        self.initStyleOption(option)
        return option.currentText

    def elided_value_tooltip(self):
        """Keep a long chosen value readable without widening the form."""
        option = QtWidgets.QStyleOptionComboBox()
        self.initStyleOption(option)
        value = self._closed_display_text()
        field = self.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, option,
                                            QtWidgets.QStyle.SC_ComboBoxEditField, self)
        icon_width = option.iconSize.width() + 6 if not option.currentIcon.isNull() else 0
        if not value or self.fontMetrics().horizontalAdvance(value) <= field.width() - icon_width:
            return ''
        hint = self.toolTip()
        if re.search(r'<(?:qt|html|body|div|span|p|br|b|i|strong|em|a|table)\b', hint, re.I):
            document = QtGui.QTextDocument()
            document.setHtml(hint)
            hint = document.toPlainText()
        full = hint if value in hint else '\n'.join(part for part in (hint, value) if part)
        import html
        return '<qt><div style="width:240px">' + html.escape(full).replace('\n', '<br>') + '</div></qt>'

    def event(self, event):
        if event.type() == QtCore.QEvent.ToolTip:
            app = QtWidgets.QApplication.instance()
            if app is not None and app.property('buttonTooltipsEnabled') is False:
                QtWidgets.QToolTip.hideText()
                event.accept()
                return True
            text = self.elided_value_tooltip()
            if text:
                QtWidgets.QToolTip.showText(event.globalPos(), text, self)
                event.accept()
                return True
        return super().event(event)

    def paintEvent(self, event):
        option = QtWidgets.QStyleOptionComboBox()
        self.initStyleOption(option)
        painter = QtWidgets.QStylePainter(self)
        self._paint_combo(painter, option)

    def _paint_combo(self, painter, option):
        arrow = self.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, option,
                                           QtWidgets.QStyle.SC_ComboBoxArrow, self)
        option.subControls &= ~QtWidgets.QStyle.SC_ComboBoxArrow
        painter.drawComplexControl(QtWidgets.QStyle.CC_ComboBox, option)
        if not option.currentIcon.isNull():
            # Paint both parts within one measured field. Native stylesheet
            # icon labels can consume the text space inside a proxy widget.
            field = self.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, option,
                                                QtWidgets.QStyle.SC_ComboBoxEditField, self)
            icon_size = option.iconSize.boundedTo(field.size())
            rtl = option.direction == Qt.RightToLeft
            icon_rect = QtCore.QRect(field.right()-icon_size.width()+1 if rtl else field.left(),
                field.center().y()-icon_size.height()//2, icon_size.width(),icon_size.height())
            text_rect = (field.adjusted(0,0,-icon_size.width()-6,0) if rtl
                         else field.adjusted(icon_size.width()+6,0,0,0))
            painter.save()
            painter.setClipRect(field)
            from icon_rendering import paint_icon
            paint_icon(painter, option.currentIcon, icon_rect,
                       QIcon.Normal if self.isEnabled() else QIcon.Disabled)
            painter.setFont(self.font())
            painter.setPen(option.palette.color(QtGui.QPalette.Active if self.isEnabled()
                                               else QtGui.QPalette.Disabled,QtGui.QPalette.Text))
            value = self.fontMetrics().elidedText(option.currentText,Qt.ElideRight,max(0,text_rect.width()))
            painter.drawText(text_rect,(Qt.AlignRight if rtl else Qt.AlignLeft)
                             |Qt.AlignVCenter|Qt.AlignAbsolute,value)
            painter.restore()
        else:
            field = self.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, option,
                                                QtWidgets.QStyle.SC_ComboBoxEditField, self)
            # The style's label leaves one pixel on either side of the field.
            # Fit the complete elision glyph rather than clipping the raw text.
            option.currentText = self.fontMetrics().elidedText(
                option.currentText, Qt.ElideRight, max(0, field.width()-2))
            painter.drawControl(QtWidgets.QStyle.CE_ComboBoxLabel, option)
        dark = option.palette.color(QtGui.QPalette.Text).lightness() > 128
        color = QtGui.QColor(button_palette(dark)['text' if self.isEnabled() else 'disabled'])
        factor = float(self.window().property('ui_effective_scale') or 1)
        paint_down_arrow(painter, QtCore.QRectF(arrow), self.font(), color, factor)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # GTK's native menu popup ignores maxVisibleItems and adds large
        # up/down scroller buttons.  A private proxy instance keeps the rest of
        # the current Qt style while requesting the standard list popup, which
        # honours the row limit and uses the styled scrollbar.
        self._drop_down_style = (_DropDownProxyStyle(QtWidgets.QStyleFactory.create('Fusion'))
                                 if sys.platform == 'darwin' else _DropDownProxyStyle())
        # Popup children still use this style while QWidget tears down focus.
        # Parenting the style to the combo deletes it before those children on
        # X11, causing QStyleSheetStyle::event to call a freed base style.
        from styled_dialogs import retain_control_style
        retain_control_style(self, self._drop_down_style)
        self.setStyle(self._drop_down_style)
        self._laying_out_popup = False
        self._popup_model = None
        self._popup_model_changed = False
        self._language_popup_origin = None
        self._language_popup_anchor = None
        self._language_popup_bounds = None
        self._popup_filter_installed = False
        self._popup_host_handle = None
        self._popup_frame = None
        self._prepared_popup_metrics = None
        self._popup_layout_timer = QtCore.QTimer(self)
        self._popup_layout_timer.setSingleShot(True)
        self._popup_layout_timer.timeout.connect(self._layout_open_popup)
        from combo_popup import PopupRowDelegate, PopupListView
        self.setView(PopupListView(self))
        self.setItemDelegate(PopupRowDelegate(self))
        self.view().setMouseTracking(True)
        self.view().setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.view().setTextElideMode(Qt.ElideRight)
        self.view().setFrameShape(QtWidgets.QFrame.NoFrame)
        self.view().setUniformItemSizes(False)

    def popup_colors(self):
        from combo_popup import popup_palette
        background = getattr(self, '_popup_background', '')
        dark = (QtGui.QColor(background).lightness() < 128 if background
                else self.palette().color(QtGui.QPalette.Text).lightness() > 128)
        return popup_palette(dark, background or None)

    def set_popup_background(self, colour):
        """Colour for the frame Qt wraps the list in.

        The list itself is styled through the combo's stylesheet, but the popup
        is a window of its own: on Linux its frame keeps the platform default and
        showed as white bands down both sides of the list. Windows never showed
        it because the frame there ends up the same colour as the list.
        """
        self._popup_background = str(colour or "")
        self._paint_popup_frame()
        if self._popup_filter_installed:
            self._queue_popup_layout()

    def _paint_popup_frame(self):
        view = self.view()
        popup = view.window() if view is not None else None
        if popup is None:
            return
        colors = self.popup_colors()
        background, text = colors['surface'], colors['text']
        from combo_popup import popup_scale
        factor = popup_scale(self)
        popup.setProperty('roundedPopupRadius', round(5*factor))
        popup.setProperty('roundedPopupInset', .5)
        popup.setProperty('roundedPopupStroke', 1.)
        # Disabled section labels store their own ForegroundRole. A stylesheet
        # change alone leaves that brush in the previous theme (black on black
        # after the first light -> dark switch).
        for row in range(self.count()):
            if self.itemData(row, self.GROUP_HEADER_ROLE):
                foreground = QBrush(QColor(text))
                if self.itemData(row, Qt.ForegroundRole) != foreground:
                    self.setItemData(row, foreground, Qt.ForegroundRole)
        for widget in (popup, view, view.viewport()):
            palette = widget.palette()
            for role, colour in ((QtGui.QPalette.Base, background),
                                 (QtGui.QPalette.Window, background),
                                 (QtGui.QPalette.Text, text),
                                 (QtGui.QPalette.WindowText, text)):
                palette.setColor(role, QColor(colour))
            if widget.palette() != palette:
                widget.setPalette(palette)
        popup.setObjectName('appComboPopup')
        popup.setProperty('clickntranslateRoundedPopup', True)
        popup.setWindowFlag(Qt.FramelessWindowHint, True)
        popup.setAttribute(Qt.WA_TranslucentBackground, True)
        popup.setAutoFillBackground(False)
        set_widget_stylesheet(popup, 'QFrame#appComboPopup {background:transparent; border:0;}')
        from scrollbar_styles import scrollbar_stylesheet
        set_widget_stylesheet(view, f'''
            QAbstractItemView {{ background:{background}; color:{text}; border:0; outline:none; padding:0; }}
            QAbstractItemView::item {{ border:0; padding:0; }}
        ''' + scrollbar_stylesheet())
        view.viewport().setAutoFillBackground(False)
        view.verticalScrollBar().setProperty('_cntScrollDark', QtGui.QColor(background).lightness() < 128)
        if popup.layout() is not None:
            inset = max(3, round(3*factor))
            popup.layout().setContentsMargins(inset, inset, inset, inset)
            popup.layout().setSpacing(max(2, round(2*factor)))

    def _popup_metrics(self):
        from combo_popup import popup_host_factor
        surface = getattr(self, '_popup_background', '') or self.palette().color(QtGui.QPalette.Text)
        return popup_host_factor(self), self.font(), surface, self.layoutDirection()

    def _prepare_popup(self):
        # Polish the list before QComboBox measures it for the first opening.
        # Its native popup lives outside the dialog's font/scale traversal.
        self.ensurePolished()
        view = self.view()
        from combo_popup import popup_font
        self._prepared_popup_metrics = self._popup_metrics()
        font = popup_font(self)
        if view.font() != font:
            view.setFont(font)
        self._paint_popup_frame()
        popup = view.window()
        popup.ensurePolished()
        view.ensurePolished()
        view.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        view.setMinimumSize(0, 0)
        view.setMaximumSize(16777215, 16777215)
        view.setViewportMargins(0, 0, 0, 0)
        view.setFrameShape(QtWidgets.QFrame.NoFrame)
        popup.setMinimumSize(0, 0)
        popup.setMaximumSize(16777215, 16777215)
        view.doItemsLayout()
        self._popup_frame = popup
        popup.installEventFilter(self)
        model = self.model()
        if model is not self._popup_model:
            if self._popup_model is not None and not sip.isdeleted(self._popup_model):
                for name in ('rowsInserted', 'rowsRemoved', 'modelReset', 'dataChanged', 'layoutChanged'):
                    getattr(self._popup_model, name).disconnect(self._on_popup_model_change)
            self._popup_model = model
            for name in ('rowsInserted', 'rowsRemoved', 'modelReset', 'dataChanged', 'layoutChanged'):
                getattr(model, name).connect(self._on_popup_model_change)
        return popup

    def showPopup(self):
        app = QtWidgets.QApplication.instance()
        previous = getattr(app, '_cnt_open_combo', lambda: None)()
        if previous is not None and not sip.isdeleted(previous) and previous is not self:
            previous.hidePopup()
        self._language_popup_size = None
        self._language_popup_origin = None
        self._language_popup_anchor = None
        self._language_popup_bounds = None
        self.aboutToShowPopup.emit()
        self.ensurePolished()
        self._prepare_native_popup()
        from language_search import prepare_language_search
        prepare_language_search(self)
        from provider_categories import prepare_categories
        prepare_categories(self)
        self._prepare_popup()
        animated = QtWidgets.QApplication.isEffectEnabled(Qt.UI_AnimateCombo)
        try:
            QtWidgets.QApplication.setEffectEnabled(Qt.UI_AnimateCombo, False)
            super().showPopup()
        finally:
            QtWidgets.QApplication.setEffectEnabled(Qt.UI_AnimateCombo, animated)
        self._sync_popup_host_metrics()
        self._layout_open_popup()
        self.view().scrollTo(self.view().currentIndex(), QtWidgets.QAbstractItemView.EnsureVisible)
        search = getattr(self, '_language_search', None)
        if search is not None and not search.isHidden():
            search.setFocus(Qt.PopupFocusReason)
        if self.view().window().isVisible():
            import weakref
            app._cnt_open_combo = weakref.ref(self)
            app.installEventFilter(self)
            if not self._popup_filter_installed:
                self._popup_host_handle = native_window_parent(self).window().windowHandle()
                if self._popup_host_handle is not None:
                    self._popup_host_handle.screenChanged.connect(self._queue_popup_layout)
            self._popup_filter_installed = True
        # Cocoa synchronizes a newly created QGraphicsProxyWidget after Show.
        # That can overwrite the scene position with unscaled window coordinates.
        self._queue_popup_layout()

    def _sync_popup_host_metrics(self):
        # An open native popup can outlive a scale change of its proxy canvas.
        if self._uses_native_popup():
            self._popup_native_factor = widget_global_rect(self).width() / max(1, self.width())
        if self._popup_metrics() != self._prepared_popup_metrics:
            # Qt may attach or retain a scene proxy during Show despite the
            # requested bypass. The native list and search field also need the
            # current dialog palette and font when the theme changes in place.
            self._language_popup_size = None
            self.itemDelegate().invalidate_metrics()
            categories = getattr(self, '_provider_category_bar', None)
            category = categories.tabData(categories.currentIndex()) if categories is not None else None
            from language_search import prepare_language_search
            from provider_categories import prepare_categories
            prepare_language_search(self, preserve_query=True)
            prepare_categories(self)
            self._prepare_popup()
            if category is not None:
                for index in range(categories.count()):
                    if categories.tabData(index) == category:
                        categories.setCurrentIndex(index)
                        break

    def hidePopup(self):
        self._popup_layout_timer.stop()
        self._clear_popup_session()
        super().hidePopup()

    def _clear_popup_session(self):
        self._popup_model_changed = False
        self._language_popup_size = None
        self._language_popup_origin = None
        self._language_popup_anchor = None
        self._language_popup_bounds = None
        app = QtWidgets.QApplication.instance()
        if app is not None:
            if getattr(app, '_cnt_open_combo', lambda: None)() is self:
                app._cnt_open_combo = lambda: None
            if self._popup_filter_installed:
                app.removeEventFilter(self)
        handle, self._popup_host_handle = self._popup_host_handle, None
        if handle is not None and not sip.isdeleted(handle):
            handle.screenChanged.disconnect(self._queue_popup_layout)
        self._popup_filter_installed = False

    def _combo_at_global_point(self, watched, point):
        candidate = watched if isinstance(watched, QtWidgets.QWidget) else None
        while candidate is not None:
            if isinstance(candidate, DropDownCombo):
                if widget_global_rect(candidate).contains(point):
                    return candidate
                break
            candidate = candidate.parentWidget()
        # A native popup outside the proxy canvas receives the mouse grab.
        # Resolve another field from that canvas, rather than requiring a
        # second click to pass through Qt's private popup container.
        for candidate in self.window().findChildren(DropDownCombo):
            if candidate.isVisible() and candidate.isEnabled() and widget_global_rect(candidate).contains(point):
                return candidate
        if widget_global_rect(self).contains(point):
            return self
        return None

    def _open_from_pointer_press(self, event, point):
        # QComboBox's normal mouse-press path arms its release guard. Calling
        # showPopup() directly skips that path, so a native grabbed release
        # outside the new popup immediately closes it again.
        rect = widget_global_rect(self)
        local = QtCore.QPointF((point.x()-rect.x())*self.width()/max(1, rect.width()),
                              (point.y()-rect.y())*self.height()/max(1, rect.height()))
        press = QtGui.QMouseEvent(QtCore.QEvent.MouseButtonPress, local, QtCore.QPointF(point),
                                 event.button(), event.buttons(), event.modifiers())
        QtWidgets.QApplication.sendEvent(self, press)

    def _uses_native_popup(self):
        return sys.platform in ('win32', 'darwin') and getattr(self.window(), '_ui_native_owner', None) is not None

    def _prepare_native_popup(self):
        # Scene popups cannot extend below the fixed application canvas.
        # Native child popups can use the desktop space beneath lower fields.
        popup = self.view().window()
        before = getattr(self, '_popup_native_factor', 1.)
        if self._uses_native_popup():
            popup.setWindowFlag(Qt.BypassGraphicsProxyWidget, True)
            self._popup_native_factor = widget_global_rect(self).width() / max(1, self.width())
        else:
            self._popup_native_factor = 1.
        if before != self._popup_native_factor:
            self.itemDelegate().invalidate_metrics()

    def eventFilter(self, watched, event):
        if self._popup_filter_installed:
            event_type = event.type()
            if event_type in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.GraphicsSceneMousePress):
                point = event.globalPos() if hasattr(event, 'globalPos') else event.screenPos()
                if not widget_global_rect(self.view().window()).contains(point):
                    candidate = self._combo_at_global_point(watched, point)
                    self.hidePopup()
                    if candidate is self:
                        return True  # A second click on the open field closes it.
                    if candidate is not None and candidate.isEnabled():
                        candidate._open_from_pointer_press(event, point)
                        return True
                    # The original click can still activate the button/editor
                    # it was addressed to, after synchronous dismissal.
            elif event_type == QtCore.QEvent.ApplicationDeactivate:
                self.hidePopup()
            elif event_type == QtCore.QEvent.Hide and watched is self:
                self.hidePopup()
            elif watched is self and event_type in (QtCore.QEvent.PaletteChange, QtCore.QEvent.FontChange,
                                                     QtCore.QEvent.StyleChange, QtCore.QEvent.LayoutDirectionChange):
                self._queue_popup_layout()
            elif event_type in (QtCore.QEvent.Move, QtCore.QEvent.Resize) and isinstance(watched, QtWidgets.QWidget):
                # The native popup receives no move when a parent window or
                # the viewport hosting a QGraphicsProxyWidget changes screens.
                if (watched is self or watched is native_window_parent(self).window()
                        or watched.isAncestorOf(self)):
                    self._queue_popup_layout()
        # A filter may still receive events while Qt destroys its item view.
        # Never ask a partially destroyed view for its window or viewport.
        if watched is getattr(self, '_popup_frame', None):
            if event.type() == QtCore.QEvent.Paint:
                from combo_popup import popup_scale
                colors = self.popup_colors()
                painter = QtGui.QPainter(watched)
                # A proxy paints into the owner's scene. Clearing it with
                # Source also erases the page under the rounded corners.
                # Only an independent native popup owns a transparent surface.
                if watched.graphicsProxyWidget() is None:
                    painter.setCompositionMode(QtGui.QPainter.CompositionMode_Source)
                    painter.fillRect(watched.rect(), Qt.transparent)
                painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceOver)
                painter.setRenderHint(QtGui.QPainter.Antialiasing)
                painter.setPen(QtGui.QPen(QtGui.QColor(colors['border']), 1))
                painter.setBrush(QtGui.QColor(colors['surface']))
                radius = float(watched.property('roundedPopupRadius') or round(5*popup_scale(self)))
                painter.drawRoundedRect(QtCore.QRectF(watched.rect()).adjusted(.5, .5, -.5, -.5), radius, radius)
                return True
            elif event.type() in (QtCore.QEvent.Move, QtCore.QEvent.Resize, QtCore.QEvent.Show):
                self._queue_popup_layout()
            elif event.type() == QtCore.QEvent.Hide:
                self._popup_layout_timer.stop()
                self._clear_popup_session()
        return super().eventFilter(watched, event)

    def _queue_popup_layout(self, *args):
        if not self._laying_out_popup and self.view().window().isVisible():
            self._popup_layout_timer.start(0)

    def _on_popup_model_change(self, *args):
        if self.view().window().isVisible():
            self._popup_model_changed = True
            self._queue_popup_layout()

    def _popup_content_size(self):
        view = self.view()
        heights, widest = [], 0
        root = self.rootModelIndex()
        option = QtWidgets.QStyleOptionViewItem()
        option.initFrom(view)
        for row in range(self.model().rowCount(root)):
            if hasattr(view, 'isRowHidden') and view.isRowHidden(row):
                continue
            index = self.model().index(row, self.modelColumn(), root)
            font = index.data(Qt.FontRole) or view.font()
            metrics = QtGui.QFontMetrics(font)
            hint = self.itemDelegate().sizeHint(option, index)
            height = hint.height()
            heights.append(height if height > 0 else metrics.height() + 6)
            # SizeHintRole may specify only a row height (the checkbox picker).
            # Measure text and decoration as well, so localized labels fit.
            width = metrics.horizontalAdvance(str(index.data(Qt.DisplayRole) or ''))
            icon = index.data(Qt.DecorationRole)
            if icon is not None:
                width += max(18, self.iconSize().width()) + 6
            widest = max(widest, width, hint.width())
        visible = max(1, min(len(heights), self.maxVisibleItems()))
        # Allow any scrolled group of rows, including taller section headers.
        content_height = sum(sorted(heights, reverse=True)[:visible])
        # The explicit empty-state label replaces the list completely.
        empty = getattr(self, '_language_empty', None)
        view.setMaximumHeight(0 if empty is not None and not empty.isHidden() and not heights else 16777215)
        layout = view.window().layout()
        margins = layout.contentsMargins()
        extras = [layout.itemAt(i).widget() for i in range(layout.count())]
        extras = [widget for widget in extras if widget is not None and widget is not view and not widget.isHidden()]
        chrome = margins.top()+margins.bottom()+sum(
            max(widget.minimumHeight(), min(widget.maximumHeight(), widget.sizeHint().height()))
            for widget in extras)+len(extras)*layout.spacing()
        # At the physical screen edge the search bar and one complete item
        # still have to fit. The remaining items are reached by scrolling.
        self._popup_minimum_height = chrome + max(heights, default=0)
        # Even a short list needs a scrollbar when the display edge limits
        # its height. Leave enough width for the longest row in either state.
        scrollbar = view.verticalScrollBar().sizeHint().width() if len(heights) > 1 else 0
        from combo_popup import popup_scale
        search = getattr(self, '_language_search', None)
        search_width = round(240*popup_scale(self)) if search is not None and not search.isHidden() else 0
        chrome_width = max((widget.minimumSizeHint().width() for widget in extras), default=0)
        from combo_popup import popup_host_factor
        control_width = round(self.width() * popup_host_factor(self))
        width = max(control_width, search_width, chrome_width + margins.left()+margins.right(),
                    widest + margins.left()+margins.right()+scrollbar)
        return QtCore.QSize(width, content_height + chrome)

    def _layout_open_popup(self):
        if self._laying_out_popup or not self.view().window().isVisible():
            return
        self._laying_out_popup = True
        try:
            self._sync_popup_host_metrics()
            if self._popup_model_changed:
                self._popup_model_changed = False
                from language_search import prepare_language_search
                prepare_language_search(self, model_changed=True)
            popup = self.view().window()
            desired = self._popup_content_size()
            from language_search import stable_search_popup_size
            desired = stable_search_popup_size(self, desired)
            popup.setMinimumSize(0, 0)
            anchor = widget_global_rect(self)
            align_right = self.ALIGN_POPUP_TO_TRAILING_EDGE and self.layoutDirection() == Qt.LeftToRight
            embedded = position_embedded_combo_popup(self, popup, self.POPUP_GAP, desired,
                                                     minimum_height=self._popup_minimum_height, align_right=align_right)
            if not embedded:
                available = self._available_screen_rect()
                popup.setGeometry(combo_popup_geometry(
                    anchor, desired, available, self.POPUP_GAP,
                    prefer_below=True, minimum_height=self._popup_minimum_height, align_right=align_right))
            search = getattr(self, '_language_search', None)
            if search is not None and not search.isHidden():
                proxy = popup.graphicsProxyWidget() if embedded else None
                bounds = self.window().rect() if embedded else available
                context = (embedded, QtCore.QRect(bounds))
                if (self._language_popup_anchor == anchor and self._language_popup_origin is not None
                        and self._language_popup_bounds == context):
                    if proxy is not None:
                        placed = QtCore.QPointF(proxy.pos())
                        proxy.setPos(self._language_popup_origin)
                        rect = proxy.mapRectToItem(self.window().graphicsProxyWidget(), proxy.boundingRect()).toAlignedRect()
                        if not bounds.contains(rect):
                            proxy.setPos(placed)
                    elif bounds.contains(QtCore.QRect(self._language_popup_origin, popup.size())):
                        popup.move(self._language_popup_origin)
                self._language_popup_anchor = QtCore.QRect(anchor)
                self._language_popup_bounds = context
                self._language_popup_origin = (QtCore.QPointF(proxy.pos()) if proxy is not None
                                               else QtCore.QPoint(popup.pos()))
            if popup.layout() is not None:
                popup.layout().activate()
            # Reserve the scrollbar gutter when it disappears after filtering.
            # In RTL this keeps flag columns from moving sideways.
            if search is not None and not search.isHidden():
                view = self.view()
                gutter = view.verticalScrollBar().sizeHint().width() if not view.verticalScrollBar().isVisible() else 0
                rtl = view.layoutDirection() == Qt.RightToLeft
                margins = QtCore.QMargins(gutter if rtl else 0, 0, 0 if rtl else gutter, 0)
                if view.viewportMargins() != margins:
                    view.setViewportMargins(margins)
        finally:
            self._laying_out_popup = False

    def _available_screen_rect(self):
        screen = QtWidgets.QApplication.screenAt(widget_global_point(self, self.rect().center()))
        if screen is None:
            owner = native_window_parent(self).window()
            handle = owner.windowHandle()
            screen = handle.screen() if handle is not None else owner.screen()
        if screen is None:
            screen = QtWidgets.QApplication.primaryScreen()
        return screen.availableGeometry()


def modern_combo_style(dark, font_size=15):
    """Return the shared modern selector style used throughout the app."""
    is_dark = bool(dark)
    bg = "#17181d" if is_dark else "#e9e4ed"
    bg_lit = "#221f2c" if is_dark else "#ded7e5"
    text = "#f4f6fb" if is_dark else "#202124"
    border = "#3d3948" if is_dark else "#d7cde7"
    border_hover = "#6f598d" if is_dark else "#ad97cb"
    accent = "#9A7FC1" if is_dark else "#8063a8"
    popup_bg = bg
    selection = "#5f4a88" if is_dark else "#cfc1df"
    return f"""
        QComboBox {{
            /* Keep the fixed 32px row, but inset the painted field vertically.
               Three stacked selectors then have a clear 7px visual gap without
               moving any surrounding controls in the 700x400 window. */
            margin: 2px 3px;
            padding: 3px 28px 3px 10px;
            min-height: 20px;
            background-color: {bg};
            color: {text};
            border: 1px solid {border};
            border-radius: 7px;
            font-size: {int(font_size)}px;
            font-weight: 400;
        }}
        QComboBox:hover {{
            background-color: {bg_lit};
            border-color: {border_hover};
        }}
        QComboBox:focus, QComboBox:on {{
            background-color: {bg_lit};
        }}
        QComboBox:on {{
            border-color: {accent};
        }}
        QComboBox::drop-down {{
            subcontrol-origin: padding;
            subcontrol-position: center right;
            width: 24px;
            border: none;
            background: transparent;
        }}
        QComboBox::down-arrow {{ image: none; }}
        QComboBox QAbstractItemView {{
            background-color: {popup_bg};
            color: {text};
            selection-background-color: {selection};
            selection-color: #ffffff;
            outline: none;
            border: 1px solid {border};
            border-radius: 7px;
            padding: 3px 0px;
        }}
        QComboBox QAbstractItemView::item {{
            min-height: 24px;
            padding: 2px 8px;
            color: {text};
        }}
        QComboBox QAbstractItemView::item:disabled {{
            color: {text};
            background-color: {popup_bg};
        }}
    """


def compact_combo_style(dark):
    """One full-height field outline for the 28px settings rows."""
    return modern_combo_style(dark, font_size=14) + """
        QComboBox { margin:0; min-height:0; padding:0 27px 0 9px; }
        QComboBox::drop-down { width:24px; }
    """


from combo_popup import PopupRowDelegate


class _ResultModeDelegate(PopupRowDelegate):
    def __init__(self, combo):
        super().__init__(combo, mark_current=False)

    def paint(self, painter, option, index):
        view = self.combo.view()
        if view.property('keyboardModeSelection') and view.currentIndex() == index:
            option.state |= QtWidgets.QStyle.State_Selected
        super().paint(painter, option, index)


class OcrSourceCombo(DropDownCombo):
    """Keep package management out of the selected language and search results."""

    packagesRequested = QtCore.pyqtSignal()
    _package_label = ''
    _package_button = None
    single_source_hint = ''

    def configure_packages(self, engine, lang, fallback_hint):
        from engine_center import text
        from ocr import usable_ocr_engine
        # These engines support adding individual language packs in the center.
        engine = usable_ocr_engine(engine) if engine else ''
        has_packages = engine.lower() in {'windows', 'tesseract', 'easyocr'}
        self._package_label = text(lang, 'add_ocr_languages') if has_packages else ''
        if self._package_button is not None:
            self._package_button.setText(self._package_label)
            self._package_button.setVisible(has_packages)
        if has_packages:
            self.setEnabled(True)
        self.setPlaceholderText(self._package_label)
        hint = text(lang, 'installed_ocr_languages').format(engine=engine) if has_packages else fallback_hint
        self.single_source_hint = (text(lang, 'single_ocr_source')
                                   if has_packages and self.count() == 1 and self.itemData(0) else '')
        self.setToolTip(tooltip_text('\n'.join(filter(None, (hint, self.single_source_hint)))))
        self.setAccessibleDescription(hint)

    def _open_packages(self):
        self.hidePopup()
        self.packagesRequested.emit()

    def showPopup(self):
        if self._package_label and (self.count() == 0 or self.count() == 1 and self.itemData(0) is None):
            self.packagesRequested.emit()
            return
        super().showPopup()

    def eventFilter(self, watched, event):
        button = self._package_button
        if button is not None and self._package_label and self._popup_filter_installed and event.type() == QtCore.QEvent.KeyPress:
            if watched in (self.view(), getattr(self, '_language_search', None)) and event.key() == Qt.Key_Tab:
                button.setFocus(Qt.TabFocusReason)
                return True
            if watched is button:
                if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                    self._open_packages()
                    return True
                if event.key() in (Qt.Key_Backtab, Qt.Key_Up):
                    self.view().setFocus(Qt.BacktabFocusReason)
                    return True
        return super().eventFilter(watched, event)

    def _prepare_popup(self):
        popup = super()._prepare_popup()
        if self._package_label:
            if self._package_button is None:
                button = QPushButton(popup)
                button.setObjectName('addOcrLanguages')
                button.setFocusPolicy(Qt.StrongFocus)
                button.clicked.connect(self._open_packages)
                popup.layout().addWidget(button)
                self._package_button = button
            from combo_popup import popup_font, popup_scale
            button = self._package_button
            button.setText(self._package_label)
            font = popup_font(self)
            font_px = font.pixelSize() if font.pixelSize() > 0 else QtGui.QFontInfo(font).pixelSize()
            button.setFont(font)
            scale = popup_scale(self)
            colors = self.popup_colors()
            set_widget_stylesheet(button, f'''
                QPushButton {{ color: {colors['accent']}; background: {colors['surface']};
                    border: 0; border-top: 1px solid {colors['border']}; border-radius: 0; padding: 0 6px;
                    font-size: {font_px}px; font-weight: normal; }}
                QPushButton:hover, QPushButton:focus {{ background: {colors['hover']}; }}
            ''')
            button.ensurePolished()
            button.setFixedHeight(max(round(30 * scale), button.fontMetrics().height() + round(8 * scale)))
            button.show()
        return popup


class CompactDynamicLanguageCombo(OcrSourceCombo):
    """Flag and code in the field; full localized names in the shared popup."""

    def initStyleOption(self, option):
        super().initStyleOption(option)
        if self.currentData():
            from languages import language_short_label
            option.currentText = language_short_label(self.currentData())
            option.direction = Qt.LeftToRight
        else:
            option.currentText = self._package_label or '—'

    def elided_value_tooltip(self):
        hint = self.toolTip()
        document = QtGui.QTextDocument()
        document.setHtml(hint)
        hint = document.toPlainText()
        return tooltip_text('\n'.join(value for value in (self.currentText(), hint) if value))

    def _paint_combo(self, painter, option):
        option = QtWidgets.QStyleOptionComboBox(option)
        field = self.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, option,
                                            QtWidgets.QStyle.SC_ComboBoxEditField, self)
        icon_width = option.iconSize.width()+6 if not option.currentIcon.isNull() else 0
        option.currentText = self.fontMetrics().elidedText(option.currentText, Qt.ElideRight,
                                                          max(0, field.width()-icon_width))
        super()._paint_combo(painter, option)


class TemplatePickerCombo(DropDownCombo):
    """An empty catalog opens its sole action directly, without a second click."""

    create_requested = QtCore.pyqtSignal()

    def showPopup(self):
        if self.property('templateCatalogAvailable') is False:
            self.create_requested.emit()
            return
        super().showPopup()


class ResultWindowModeCombo(DropDownCombo):
    """Drop-down that turns the result window on or off per action.

    The three actions — translating selected text, a screen area, or pressing
    Translate — are independent switches, not one choice, so an ordinary
    drop-down cannot express them: picking "Area" would have to mean the other
    two are off. This keeps the drop-down shape asked for while staying honest
    about the setting: every row in the list has its own check box, the list
    stays open while several are toggled, and the closed control summarises
    what is on.
    """

    modes_changed = QtCore.pyqtSignal()

    ROW_HEIGHT = 28

    def __init__(self, modes, labels, summaries, dark=True, parent=None,
                 short_labels=None, header="", header_color="#f4f6fb", footer=""):
        super().__init__(parent)
        self._modes = tuple(modes)
        self._summaries = dict(summaries)
        self._dark = bool(dark)
        self._help = ""
        # The closed control has 180px to work with, so it names the modes with
        # the short words; the list itself has room to spell them out.
        self._short = dict(short_labels or labels)
        self._checked = {mode: True for mode in self._modes}
        self.setModel(QtGui.QStandardItemModel(0, 1, self))
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)

        def append_header(text):
            if not text:
                return
            # "Show:" alone does not say show what, or after what. A disabled
            # first row says it where it is needed, the same way the engine
            # combos label their Online/Offline groups.
            head = QtGui.QStandardItem(text)
            head.setFlags(Qt.NoItemFlags)
            head.setSizeHint(QtCore.QSize(0, self.ROW_HEIGHT))
            self.model().appendRow(head)
            _configure_engine_group_header(self, self.count() - 1, header_color)

        append_header(header)
        for mode in self._modes:
            item = QtGui.QStandardItem(labels[mode])
            item.setData(mode, Qt.UserRole)
            item.setFlags(Qt.ItemIsEnabled)
            # Rows are a tick plus a short word; without this they collapse to
            # the text height and the three of them look cramped together.
            item.setSizeHint(QtCore.QSize(0, self.ROW_HEIGHT))
            self.model().appendRow(item)

        append_header(footer)
        self._refresh_icons()
        # Toggle on press instead of letting the view "select" a row, so the
        # list stays open and no row ever looks like the chosen one.
        self.view().pressed.connect(self._toggle_pressed)
        self.view().setItemDelegate(_ResultModeDelegate(self))
        self._mode_view = self.view()
        self._mode_viewport = self._mode_view.viewport()
        self._mode_view.installEventFilter(self)
        self._mode_viewport.installEventFilter(self)

    def eventFilter(self, watched, event):
        if (event.type() == QtCore.QEvent.ShortcutOverride and watched is self._mode_view
                and event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space)):
            # Keep Qt's single-choice popup from accepting these before the
            # existing key handler toggles an independent mode in place.
            event.accept()
            return True
        if event.type() == QtCore.QEvent.KeyPress and watched is self._mode_view:
            rows = [row for row in range(self.count()) if self.itemData(row) in self._modes]
            key = event.key()
            current = self.view().currentIndex().row()
            if rows and key in (Qt.Key_Down, Qt.Key_Up, Qt.Key_Home, Qt.Key_End, Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
                index = rows.index(current) if current in rows else -1
                if key in (Qt.Key_Down, Qt.Key_Up):
                    index = max(0, min(len(rows)-1, index+(1 if key == Qt.Key_Down else -1)))
                elif key in (Qt.Key_Home, Qt.Key_End):
                    index = 0 if key == Qt.Key_Home else len(rows)-1
                index = max(0, index)
                model_index = self.model().index(rows[index], self.modelColumn())
                self.view().setCurrentIndex(model_index)
                self.view().setProperty('keyboardModeSelection', True)
                if key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and not event.isAutoRepeat():
                    self._toggle_pressed(model_index)
                self.view().viewport().update()
                event.accept()
                return True
        elif event.type() == QtCore.QEvent.MouseMove and watched is self._mode_viewport:
            self._mode_view.setProperty('keyboardModeSelection', False)
        return super().eventFilter(watched, event)

    # --- state ---------------------------------------------------------------

    def _item(self, mode):
        for row in range(self.model().rowCount()):
            item = self.model().item(row)
            if item.data(Qt.UserRole) == mode:
                return item
        return None

    def is_mode_checked(self, mode):
        return bool(self._checked.get(mode, False))

    def checked_modes(self):
        return tuple(mode for mode in self._modes if self._checked.get(mode))

    def set_checked_modes(self, modes):
        wanted = set(modes)
        self._checked = {mode: mode in wanted for mode in self._modes}
        self._refresh_icons()
        self._refresh_text()

    def set_mode_checked(self, mode, checked):
        if mode not in self._checked:
            return
        self._checked[mode] = bool(checked)
        self._refresh_icons()
        self._refresh_text()
        self.modes_changed.emit()

    def toggle_mode(self, mode):
        self.set_mode_checked(mode, not self.is_mode_checked(mode))

    def _toggle_pressed(self, index):
        item = self.model().itemFromIndex(index)
        if item is None or not item.isEnabled():
            return
        value = item.data(Qt.UserRole)
        if value in self._modes:
            self.toggle_mode(value)

    def _refresh_icons(self):
        # Independent switches keep their state while sharing the ordinary
        # language selector's trailing tick, row padding and selection colour.
        from combo_popup import CHECKED_ROLE
        for mode in self._modes:
            item = self._item(mode)
            if item is None:
                continue
            checked = self._checked.get(mode, False)
            item.setIcon(QIcon())
            item.setData(bool(checked), CHECKED_ROLE)
            state = self._summaries.get("on" if checked else "off", "")
            item.setData(f"{item.text()} — {state}" if state else item.text(),
                         Qt.AccessibleDescriptionRole)

    # --- appearance ----------------------------------------------------------

    def available_text_width(self):
        """Room for the summary once padding and the chevron are taken out."""
        return max(40, self.width() - 42)

    def _closed_display_text(self):
        return self.summary_text()

    def summary_text(self):
        checked = self.checked_modes()
        if len(checked) == len(self._modes):
            return self._summaries["all"]
        if not checked:
            return self._summaries["none"]

        names = ", ".join(self._short.get(mode, mode) for mode in checked)
        # The window cannot grow, so fall back to a count when the names would
        # be clipped — which happens in the longer languages.
        if QtGui.QFontMetrics(self.font()).horizontalAdvance(names) <= self.available_text_width():
            return names
        return self._summaries["count"].format(count=len(checked), total=len(self._modes))

    def detail_text(self):
        """The full list of what is on — never abbreviated to a count."""
        checked = self.checked_modes()
        if not checked:
            return self._summaries["none"]
        return ", ".join(
            item.text() for item in (self._item(mode) for mode in checked)
            if item is not None
        )

    def set_help_text(self, text):
        self._help = str(text or "")
        for row in range(self.model().rowCount()):
            item = self.model().item(row)
            if not item.isEnabled():
                item.setToolTip(self._help)
        self._refresh_text()

    def set_labels(self, labels, summaries, short_labels, *, header='', footer=''):
        with QtCore.QSignalBlocker(self), QtCore.QSignalBlocker(self.model()):
            self._summaries = dict(summaries)
            self._short = dict(short_labels)
            for mode, label in labels.items():
                self._item(mode).setText(label)
            headings = [self.model().item(row) for row in range(self.count())
                        if not self.model().item(row).isEnabled()]
            for item, label in zip(headings, (header, footer)):
                item.setText(label)
            self._refresh_icons()
        self._refresh_text()

    def set_dark(self, dark):
        """Repaint the shared row indicators after a theme switch."""
        dark = bool(dark)
        if dark != self._dark:
            self._dark = dark
            self.view().viewport().update()

    def _refresh_text(self):
        # The closed control may only have room for "2 of 3", so the tooltip and
        # the screen reader always spell out which actions are on.
        detail = self.detail_text()
        accessible_detail = detail
        self.setAccessibleDescription(
            f"{self._help}. {accessible_detail}" if self._help else accessible_detail
        )
        if self._help:
            self.setToolTip(tooltip_text(f"{self._help}\n{accessible_detail}"))
        self.update()

    def paintEvent(self, event):
        # The combo would otherwise show whichever row is "current"; it has to
        # show the summary instead.
        painter = QtWidgets.QStylePainter(self)
        painter.setPen(self.palette().color(QtGui.QPalette.Text))
        option = QtWidgets.QStyleOptionComboBox()
        self.initStyleOption(option)
        option.currentText = self.summary_text()
        option.currentIcon = QtGui.QIcon()
        self._paint_combo(painter, option)
        painter.end()


class OpticallyCenteredPushButton(QPushButton):
    """Fit and centre the actual glyphs inside a fixed action-grid cell.

    QSS padding and a fixed vertical offset depend on the platform font. Use
    Qt's styled content rectangle and the ink bounds instead, including for
    long translations and fallback fonts on Linux.
    """

    def __init__(self, text="", parent=None, label_offset_y=0):
        super().__init__(text, parent)
        self._label_offset_y = int(label_offset_y)

    def _label_area(self):
        option = QtWidgets.QStyleOptionButton()
        self.initStyleOption(option)
        return self.style().subElementRect(
            QtWidgets.QStyle.SE_PushButtonContents, option, self
        ).adjusted(2, 1, -2, -1)

    def _label_ink_bounds(self, metrics):
        return metrics.boundingRect(self.text())

    def _label_fits(self, metrics):
        bounds = self._label_ink_bounds(metrics)
        area = self._label_area()
        return bounds.width() <= area.width() and bounds.height() <= area.height()

    def label_layout(self):
        self.ensurePolished()
        area = self._label_area()
        font = QtGui.QFont(self.font())
        # Keep the normal 16px type whenever it fits. A long translated action
        # may use a smaller font, but cannot move its cell or clip its neighbours.
        size = font.pixelSize()
        if size <= 0:
            size = round(QtGui.QFontInfo(font).pixelSize())
        peers = [self]
        grid = self.parentWidget().layout() if self.parentWidget() else None
        if isinstance(grid, QGridLayout) and grid.indexOf(self) >= 0:
            row = grid.getItemPosition(grid.indexOf(self))[0]
            peers = [
                grid.itemAt(index).widget() for index in range(grid.count())
                if grid.getItemPosition(index)[0] == row
                and isinstance(grid.itemAt(index).widget(), OpticallyCenteredPushButton)
            ]
        for pixels in range(size, 11, -1):
            font.setPixelSize(pixels)
            metrics = QtGui.QFontMetricsF(font)
            if all(peer._label_fits(metrics) for peer in peers):
                break
        return font, area

    def label_color(self, option):
        group = QtGui.QPalette.Active if self.isEnabled() else QtGui.QPalette.Disabled
        return option.palette.color(group, QtGui.QPalette.ButtonText)

    def paintEvent(self, event):
        option = QtWidgets.QStyleOptionButton()
        self.initStyleOption(option)
        painter = QtWidgets.QStylePainter(self)
        painter.drawControl(QtWidgets.QStyle.CE_PushButtonBevel, option)
        font, area = self.label_layout()
        painter.setFont(font)
        painter.setPen(self.label_color(option))
        bounds = self._label_ink_bounds(QtGui.QFontMetricsF(font))
        origin = QtCore.QRectF(area).center() - bounds.center()
        origin.setY(origin.y() + self._label_offset_y)
        painter.drawText(origin, self.text())
        painter.end()


class InterfaceLanguageButton(OpticallyCenteredPushButton):
    """Open the shared language picker, with the same field and arrow as combos."""

    def _label_area(self):
        return super()._label_area().adjusted(23, 0, -18, 0)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        if not self.icon().isNull():
            self.icon().paint(painter, QtCore.QRect(9, (self.height()-18)//2, 18, 18))
        color = self.palette().color(QtGui.QPalette.ButtonText)
        paint_down_arrow(painter, QtCore.QRectF(self.width()-24, 0, 20, self.height()),
                         self.font(), color)
        painter.end()


class LanguageSwapButton(ScaledIconToolButton):
    """Consistent vector swap icon for every language-pair control.

    A Unicode swap glyph changes shape and vertical alignment with the active
    font.  Drawing the two arrows ourselves keeps page 3 identical to the main
    and result-window controls at every DPI and in both themes.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setText("")
        from dialog_text import dialog_action_text
        self.setAccessibleName(dialog_action_text(self,'Swap languages'))
        self.setIconSize(QtCore.QSize(20, 16))
        self._refresh_swap_icon()

    @staticmethod
    def _swap_pixmap(color):
        ratio = 4.0
        pixmap = QtGui.QPixmap(int(22 * ratio), int(16 * ratio))
        pixmap.fill(Qt.transparent)
        painter = QtGui.QPainter(pixmap)
        painter.scale(ratio, ratio)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            pen = QtGui.QPen(QtGui.QColor(color), 1.8)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(QtCore.QPointF(3.0, 5.0), QtCore.QPointF(18.0, 5.0))
            painter.drawLine(QtCore.QPointF(18.0, 5.0), QtCore.QPointF(14.5, 2.0))
            painter.drawLine(QtCore.QPointF(18.0, 5.0), QtCore.QPointF(14.5, 8.0))
            painter.drawLine(QtCore.QPointF(19.0, 11.0), QtCore.QPointF(4.0, 11.0))
            painter.drawLine(QtCore.QPointF(4.0, 11.0), QtCore.QPointF(7.5, 8.0))
            painter.drawLine(QtCore.QPointF(4.0, 11.0), QtCore.QPointF(7.5, 14.0))
        finally:
            painter.end()
        return pixmap

    def _refresh_swap_icon(self):
        # A transparent button has no usable Window colour. Its foreground
        # follows the actual theme even on the borderless main-page controls.
        dark = self.palette().color(QtGui.QPalette.Active, QtGui.QPalette.ButtonText).lightness() > 128
        normal = "#c5b3e9" if dark else "#6b4f96"
        active = "#e0d4f7" if dark else "#7a5fa1"
        disabled = QtGui.QColor(normal)
        disabled.setAlpha(90)
        icon = QtGui.QIcon()
        icon.addPixmap(self._swap_pixmap(normal), QtGui.QIcon.Normal, QtGui.QIcon.Off)
        icon.addPixmap(self._swap_pixmap(active), QtGui.QIcon.Active, QtGui.QIcon.Off)
        icon.addPixmap(self._swap_pixmap(disabled), QtGui.QIcon.Disabled, QtGui.QIcon.Off)
        self.setIcon(icon)

    def showEvent(self, event):
        self._refresh_swap_icon()
        super().showEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QtCore.QEvent.PaletteChange, QtCore.QEvent.StyleChange):
            self._refresh_swap_icon()


def window_header_color(dark):
    """The title bar and its attached navigation use one continuous surface."""
    return "#1e1e1e" if dark else "#ddd7e2"


class SettingsPageTabButton(OpticallyCenteredPushButton):
    """A named destination that remains readable in the fixed viewport."""

    def __init__(self, text, parent=None, dark=True):
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(26)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.set_dark(dark)

    def sizeHint(self):
        # The active Qt style can resolve a different font for Arabic. Use the
        # polished button font that label_layout() also gives to the painter.
        self.ensurePolished()
        metrics = self.fontMetrics()
        ink_width = max(metrics.horizontalAdvance(self.text()), metrics.boundingRect(self.text()).width())
        return QtCore.QSize(ink_width + 18, 26)

    def minimumSizeHint(self):
        return self.sizeHint()

    def _label_ink_bounds(self, metrics):
        # A fallback font's line box can include several unused pixels above
        # the caption. Centre the painted glyphs in the fixed tab instead.
        return metrics.tightBoundingRect(self.text())

    def _label_area(self):
        # QSS already pads these compact tabs. Keep one additional pixel per
        # side so fractional Cocoa glyph widths fit without reducing legibility.
        return super()._label_area().adjusted(-1, 0, 1, 0)

    def set_dark(self, dark):
        self._dark = bool(dark)
        colors = button_palette(dark)
        text = "#9b92a6" if dark else "#766d80"
        active = "#f5efff" if dark else "#41275f"
        self.setStyleSheet(f"""
            QPushButton {{ background:transparent; color:{text};
                border:1px solid transparent; border-radius:0;
                padding:0 3px; font-size:13px; font-weight:500; }}
            QPushButton:hover, QPushButton[pointerHover="true"] {{
                color:{active}; }}
            QPushButton[pointerHover="false"]:hover {{ color:{text}; }}
            QPushButton:checked, QPushButton:checked:hover,
            QPushButton:checked[pointerHover="false"]:hover {{
                color:{active}; }}
            QPushButton:disabled {{ color:{colors['disabled']}; background:transparent; }}
        """)

    def label_color(self, option):
        # The label is painted separately from Qt's button bevel. Select its
        # state colour explicitly; the base palette ignores :checked text.
        colors = button_palette(self._dark)
        if not self.isEnabled():
            return QtGui.QColor(colors['disabled'])
        hover = self.property('pointerHover')
        if self.isChecked():
            return QtGui.QColor("#f5efff" if self._dark else "#41275f")
        hovered = self.underMouse() if hover is None else bool(hover)
        if hovered:
            return QtGui.QColor(colors['text'])
        return QtGui.QColor("#9b92a6" if self._dark else "#766d80")


class SettingsPageNavigation(QFrame):
    """The original attached shelf, with five stable settings destinations."""

    def __init__(self, parent=None, dark=True):
        super().__init__(parent)
        self.setObjectName("settingsPageNavigation")
        self.setFixedHeight(32)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.set_dark(dark)

    def set_dark(self, dark):
        self._dark = bool(dark)
        border = "#3b3542" if dark else "#c5bacf"
        self.setStyleSheet(
            "QFrame#settingsPageNavigation {"
            f"background:{window_header_color(dark)}; border:1px solid {border}; border-top:none;"
            "border-bottom-left-radius:11px; border-bottom-right-radius:11px;"
            "}"
        )
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        tabs = sorted(self.findChildren(SettingsPageTabButton,
                      options=Qt.FindDirectChildrenOnly), key=lambda tab: tab.geometry().left())
        selected = next((tab for tab in tabs if tab.isChecked()), None)
        if selected is None:
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        pen = QtGui.QPen(QColor("#b99adb" if self._dark else "#8057a5"), 2)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        path = QtGui.QPainterPath()
        edge, radius = self.height()-1.0, 11.0
        rect = selected.geometry()
        if selected is tabs[0]:
            path.moveTo(1.0, edge-radius)
            path.quadTo(1.0, edge, radius, edge)
        else:
            path.moveTo(rect.left(), edge)
        if selected is tabs[-1]:
            right = self.width()-1.0
            path.lineTo(right-radius, edge)
            path.quadTo(right, edge, right, edge-radius)
        else:
            path.lineTo(rect.right(), edge)
        painter.drawPath(path)


class SettingsPageDotButton(QToolButton):
    """Small page indicator with a comfortably large click target."""

    def __init__(self, parent=None, dark=True):
        super().__init__(parent)
        self._dark = bool(dark)
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setAutoRaise(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(24, 16)

    def set_dark(self, dark):
        self._dark = bool(dark)
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        if self.isChecked():
            color = QColor("#B89AE8" if self._dark else "#7A5FA1")
            diameter = 10
        else:
            color = QColor("#756B80" if self._dark else "#B6A9C7")
            diameter = 9
        if self.underMouse():
            color = QColor("#D1B8F5" if self._dark else "#8B70B2")
        x = (self.width() - diameter) / 2
        y = (self.height() - diameter) / 2
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QtCore.QRectF(x, y, diameter, diameter))
        painter.end()


def _populate_grouped_ocr_combo(
    combo,
    lang,
    foreground="#f4f6fb",
    installed_engines=None,
    ready_only=False,
):
    """All bundled OCR providers process recognition locally/offline."""
    combo.clear()
    groups = TRANSLATOR_GROUP_TEXT.get(lang, TRANSLATOR_GROUP_TEXT["en"])
    combo.addItem(f"  {groups['offline']}", None)
    _configure_engine_group_header(combo, 0, foreground)
    installed = {str(engine).lower() for engine in (installed_engines or ())}
    # The WinRT engine only exists on Windows; other systems start at Tesseract,
    # which their distribution packages.
    names = {"windows": "Windows", "apple vision": "Apple Vision", "tesseract": "Tesseract",
             "rapidocr": "RapidOCR", "easyocr": "EasyOCR"}
    engines = tuple(names[name] for name in platform_support.MAC_OCR_ENGINES) if platform_support.IS_MAC else (
        ("Windows", "Tesseract", "RapidOCR", "EasyOCR") if platform_support.supports_windows_ocr()
        else ("Tesseract", "RapidOCR", "EasyOCR"))
    engines = [
        engine
        for _index, engine in sorted(
            enumerate(engines),
            key=lambda pair: (
                0 if pair[1].lower() in installed else 1,
                pair[0],
            ),
        )
    ]
    for engine in engines:
        if ready_only and engine.lower() not in installed:
            continue
        combo.addItem(engine, engine)
        combo.setItemData(
            combo.count() - 1,
            _ocr_combo_tooltip(engine, lang),
            Qt.ToolTipRole,
        )
    from api_providers import VISION_ENGINES
    from provider_settings import provider_text
    combo.addItem('  API', None)
    _configure_engine_group_header(combo, combo.count() - 1, foreground)
    for name in VISION_ENGINES:
        if ready_only and name.lower() not in installed:
            continue
        combo.addItem(name, name)
        combo.setItemData(combo.count() - 1, tooltip_text(provider_text(lang, 'help')), Qt.ToolTipRole)
    from provider_categories import configure_categories
    # Remove empty headings/categories instead of opening a blank API list.
    visible = []
    for kind, caption in (('offline', f"  {groups['offline']}"), ('api', '  API')):
        header = combo.findText(caption)
        if header >= 0:
            following = header + 1
            if following >= combo.count() or combo.itemData(following, DropDownCombo.GROUP_HEADER_ROLE):
                combo.removeItem(header)
            else:
                visible.append(kind)
    configure_categories(combo, groups, tuple(visible))


OCR_DETAIL_TEXT = {
    "en": {
        "windows": "Built into Windows. Fast for regular interface text; languages are installed in Language packages.",
        "tesseract": "Local classic OCR. Broad language support and predictable offline recognition.",
        "rapidocr": 'PP-OCRv5 runs locally. Installation includes English, Cyrillic, Arabic, Latin and Chinese models. The recognition language selects the model; no download starts during OCR.',
        "easyocr": "Local neural OCR for difficult images and multiple scripts; selected language models must be installed first.",
    },
    "ru": {
        "windows": "Встроен в Windows. Быстрый для обычного текста интерфейса; языки ставятся в разделе «Языковые пакеты».",
        "tesseract": "Классический локальный OCR. Много языков и предсказуемое офлайн-распознавание.",
        "rapidocr": 'PP-OCRv5 работает локально. Установка включает модели для английского, кириллицы, арабского, латиницы и китайского. Модель выбирается по языку распознавания; во время OCR ничего не скачивается.',
        "easyocr": "Локальный нейросетевой OCR для сложных изображений и разных письменностей; языковые модели ставятся заранее.",
    },
    "es": {
        "windows": "Integrado en Windows; rápido para texto normal. Los idiomas se instalan en Paquetes de idioma.",
        "tesseract": "OCR clásico local con muchos idiomas y funcionamiento sin conexión.",
        "rapidocr": 'PP-OCRv5 funciona localmente. La instalación incluye modelos para inglés y las escrituras cirílica, árabe, latina y china. El idioma de reconocimiento selecciona el modelo; no se descarga nada durante el OCR.',
        "easyocr": "OCR neuronal local para imágenes difíciles; instala antes los modelos de idioma.",
    },
    "de": {
        "windows": "In Windows integriert und schnell für normalen Text. Sprachen werden unter Sprachpakete installiert.",
        "tesseract": "Klassische lokale OCR mit vielen Sprachen und zuverlässigem Offline-Betrieb.",
        "rapidocr": 'PP-OCRv5 arbeitet lokal. Die Installation enthält Modelle für Englisch, Kyrillisch, Arabisch, Lateinisch und Chinesisch. Die Erkennungssprache bestimmt das Modell; während der OCR wird nichts heruntergeladen.',
        "easyocr": "Lokale neuronale OCR für schwierige Bilder; Sprachmodelle müssen vorher installiert werden.",
    },
    "fr": {
        "windows": "Intégré à Windows et rapide pour le texte courant. Les langues s’installent dans Modules de langue.",
        "tesseract": "OCR local classique avec de nombreuses langues et un fonctionnement hors ligne fiable.",
        "rapidocr": 'PP-OCRv5 fonctionne localement. L’installation comprend des modèles anglais, cyrillique, arabe, latin et chinois. La langue de reconnaissance détermine le modèle ; aucun téléchargement ne démarre pendant l’OCR.',
        "easyocr": "OCR neuronal local pour les images difficiles ; installez d’abord les modèles de langue.",
    },
    "zh": {
        "windows": "Windows 内置，适合普通界面文字；语言可在“语言包”中安装。",
        "tesseract": "经典本地 OCR，支持多种语言，可离线稳定运行。",
        "rapidocr": 'PP-OCRv5 在本地运行。安装时会下载英语、西里尔文、阿拉伯文、拉丁文和中文模型，并根据识别语言选择模型。识别过程中不会下载文件。',
        "easyocr": "适合复杂图像和多种文字的本地神经 OCR；需提前安装语言模型。",
    },

    'pt': {'windows': 'Integrado em Windows. Rápido para texto normal da interface; idiomas são instalados '
                'em pacotes de idiomas.',
     'tesseract': 'OCR clássico local. Amplo suporte a idiomas e reconhecimento offline previsível.',
     'rapidocr': 'O PP-OCRv5 funciona localmente. A instalação inclui modelos para inglês e as escritas cirílica, árabe, latina e chinesa. O idioma de reconhecimento seleciona o modelo; nada é baixado durante o OCR.',
     'easyocr': 'OCR neural local para imagens difíceis e vários scripts; os modelos de idioma '
                'selecionados devem ser instalados primeiro.'},
    'it': {'windows': "Integrato in Windows. Veloce per il testo dell'interfaccia normale; le lingue sono "
                'installate nei pacchetti lingua.',
     'tesseract': 'OCR classico locale. Ampio supporto linguistico e riconoscimento offline '
                  'prevedibile.',
     'rapidocr': 'PP-OCRv5 funziona in locale. L’installazione include modelli per inglese e scritture cirillica, araba, latina e cinese. La lingua di riconoscimento seleziona il modello; durante l’OCR non viene scaricato nulla.',
     'easyocr': 'OCR neurale locale per immagini difficili e script multipli; i modelli linguistici '
                'selezionati devono essere installati per primi.'},

    'ar': {'windows': 'مدمج في Windows. سريع للنص المعتاد في الواجهات؛ تُثبّت اللغات من حزم اللغات.',
     'tesseract': 'محرك تعرف تقليدي محلي. يدعم لغات كثيرة ويعمل دون اتصال.',
     'rapidocr': 'يعمل PP-OCRv5 محليًا. يتضمن التثبيت نماذج للإنجليزية والسيريلية والعربية واللاتينية والصينية. تُختار النماذج وفق لغة التعرف؛ لا يبدأ تنزيل أثناء التعرف على النص.',
     'easyocr': 'محرك تعرف عصبي محلي للصور الصعبة وأنظمة الكتابة المتعددة؛ يجب تثبيت نماذج اللغات '
                'المختارة أولًا.'},

    'tr': {'windows': "Windows'a yerleşiktir. Arayüz metninde hızlıdır; diller Dil paketleri bölümünden "
                'kurulur.',
     'tesseract': 'Yerel klasik OCR. Geniş dil desteği ve tutarlı çevrimdışı tanıma.',
     'rapidocr': 'PP-OCRv5 yerel olarak çalışır. Kurulum İngilizce, Kiril, Arap, Latin ve Çin yazıları için modeller içerir. Model, tanıma diline göre seçilir; OCR sırasında indirme yapılmaz.',
     'easyocr': 'Zor görüntüler ve farklı alfabeler için yerel sinirsel OCR; önce seçili dil modelleri '
                'kurulmalıdır.'},
    'hi': {'windows': 'Windows में शामिल। सामान्य इंटरफ़ेस टेक्स्ट में तेज़; भाषाएँ भाषा पैकेज से इंस्टॉल '
                'करें।',
     'tesseract': 'स्थानीय पारंपरिक OCR। कई भाषाएँ और भरोसेमंद ऑफ़लाइन पहचान।',
     'rapidocr': 'PP-OCRv5 स्थानीय रूप से चलता है। स्थापना में अंग्रेज़ी, सिरिलिक, अरबी, लैटिन और चीनी मॉडल शामिल हैं। पहचान की भाषा के अनुसार मॉडल चुना जाता है; OCR के दौरान कुछ डाउनलोड नहीं होता।',
     'easyocr': 'कठिन इमेज और कई लिपियों के लिए स्थानीय न्यूरल OCR; पहले चुनी भाषा के मॉडल इंस्टॉल '
                'करें।'},
    'id': {'windows': 'Bawaan Windows. Cepat untuk teks antarmuka biasa; bahasa dipasang di Paket bahasa.',
     'tesseract': 'OCR klasik lokal. Dukungan bahasa luas dan pengenalan luring yang konsisten.',
     'rapidocr': 'PP-OCRv5 berjalan secara lokal. Instalasi mencakup model Inggris, Kiril, Arab, Latin, dan Mandarin. Model dipilih sesuai bahasa pengenalan; tidak ada unduhan selama OCR.',
     'easyocr': 'OCR neural lokal untuk gambar sulit dan berbagai aksara; model bahasa pilihan harus '
                'dipasang dahulu.'},
}


def _ocr_combo_tooltip(engine, lang):
    if str(engine).lower() == "apple vision":
        from macos_text import macos_text
        return macos_text(lang, "vision_note")
    details = OCR_DETAIL_TEXT.get(lang, OCR_DETAIL_TEXT["en"])
    return details.get(str(engine or "").lower(), str(engine or ""))


TRANSLATOR_DETAIL_TEXT = {
    "en": {"google": "fast, accurate, needs internet", "argos": "local translation, requires installed language packages", HYMT_ENGINE_KEY: "local LLM model, installed separately", "mymemory": "online API with daily limit", "lingva": "online Google proxy", "libretranslate": "online LibreTranslate server"},
    "ru": {"google": "быстрый, точный, нужен интернет", "argos": "локальный перевод, нужен установленный языковой пакет", HYMT_ENGINE_KEY: "локальная LLM-модель, ставится отдельным пакетом", "mymemory": "онлайн API, есть дневной лимит", "lingva": "онлайн прокси Google", "libretranslate": "онлайн сервер LibreTranslate"},
    "es": {"google": "rápido y preciso; necesita internet", "argos": "traducción local; requiere paquetes de idioma instalados", HYMT_ENGINE_KEY: "modelo LLM local; se instala por separado", "mymemory": "API en línea con límite diario", "lingva": "proxy en línea de Google", "libretranslate": "servidor en línea LibreTranslate"},
    "de": {"google": "schnell und genau; benötigt Internet", "argos": "lokale Übersetzung; installierte Sprachpakete erforderlich", HYMT_ENGINE_KEY: "lokales LLM-Modell; wird separat installiert", "mymemory": "Online-API mit Tageslimit", "lingva": "Online-Proxy für Google", "libretranslate": "Online-Server LibreTranslate"},
    "fr": {"google": "rapide et précis ; connexion Internet requise", "argos": "traduction locale ; modules de langue installés requis", HYMT_ENGINE_KEY: "modèle LLM local ; installé séparément", "mymemory": "API en ligne avec limite quotidienne", "lingva": "proxy Google en ligne", "libretranslate": "serveur LibreTranslate en ligne"},
    "zh": {"google": "快速、准确，需要联网", "argos": "本地翻译，需要已安装的语言包", HYMT_ENGINE_KEY: "本地 LLM 模型，需要单独安装", "mymemory": "在线 API，设有每日限额", "lingva": "Google 在线代理", "libretranslate": "LibreTranslate 在线服务器"},

    'pt': {'google': 'rápido, preciso, precisa de internet', 'argos': 'tradução local, requer pacotes de idiomas instalados', HYMT_ENGINE_KEY: 'modelo LLM local, instalado separadamente', 'mymemory': 'API online com limite diário', 'lingva': 'proxy on-line do Google', 'libretranslate': 'servidor on-line LibreTranslate'},
    'it': {'google': 'veloce, preciso, necessita di internet', 'argos': 'traduzione locale, richiede pacchetti lingua installati', HYMT_ENGINE_KEY: 'modello LLM locale, installato separatamente', 'mymemory': 'API online con limite giornaliero', 'lingva': 'proxy online di Google', 'libretranslate': 'server LibreTranslate in linea'},

    'ar': {'google': 'سريع ودقيق، ويتطلب الإنترنت', 'argos': 'ترجمة محلية تتطلب تثبيت حزم اللغات', HYMT_ENGINE_KEY: 'نموذج لغوي محلي يُثبَّت بشكل منفصل', 'mymemory': 'API عبر الإنترنت بحد يومي', 'lingva': 'وسيط Google عبر الإنترنت', 'libretranslate': 'خادم LibreTranslate عبر الإنترنت'},

    'tr': {'google': 'hızlı, doğru, internet gerekir', 'argos': 'yerel çeviri, dil paketleri gerekir', HYMT_ENGINE_KEY: 'yerel dil modeli, ayrıca kurulur', 'mymemory': 'günlük sınırlı çevrimiçi API', 'lingva': 'çevrimiçi Google vekili', 'libretranslate': 'çevrimiçi LibreTranslate sunucusu'},
    'hi': {'google': 'तेज़, सटीक, इंटरनेट चाहिए', 'argos': 'स्थानीय अनुवाद, भाषा पैकेज चाहिए', HYMT_ENGINE_KEY: 'स्थानीय भाषा मॉडल, अलग इंस्टॉल होता है', 'mymemory': 'दैनिक सीमा वाली ऑनलाइन API', 'lingva': 'ऑनलाइन Google प्रॉक्सी', 'libretranslate': 'ऑनलाइन LibreTranslate सर्वर'},
    'id': {'google': 'cepat, akurat, perlu internet', 'argos': 'terjemahan lokal, perlu paket bahasa', HYMT_ENGINE_KEY: 'model bahasa lokal, dipasang terpisah', 'mymemory': 'API daring dengan batas harian', 'lingva': 'proksi Google daring', 'libretranslate': 'server LibreTranslate daring'},
}


def _translator_combo_tooltip(engine, name, kind, lang):
    if kind == 'api':
        from provider_settings import provider_text
        return name + ' · API\n' + provider_text(lang, 'help')
    kind_text = _provider_kind_text(kind, lang)
    details = TRANSLATOR_DETAIL_TEXT.get(lang, TRANSLATOR_DETAIL_TEXT["en"])
    return f"{name}: {kind_text}. {details.get(engine, '')}".strip()


class UpdateCancelledError(RuntimeError):
    pass


class TesseractInstallCancelledError(RuntimeError):
    pass


class RapidOCRInstallCancelledError(RuntimeError):
    pass


class EasyOCRInstallCancelledError(RuntimeError):
    pass


class HyMTInstallCancelledError(RuntimeError):
    pass


PROGRESS_DIALOG_STYLE = """
    QDialog#progressDialogRoot {
        background: transparent;
    }
    QWidget#progressDialogFrame {
        background-color: #111111;
        color: #ffffff;
        border: 1px solid #7a61b3;
        border-radius: 10px;
    }
    QLabel {
        color: #ffffff;
        font-size: 15px;
        background: transparent;
    }

    QProgressBar {
        border: 1px solid #555555;
        border-radius: 6px;
        text-align: center;
        background: #1d1d1d;
        color: #ffffff;
        min-height: 20px;
    }
    QProgressBar::chunk {
        background-color: #7a61b3;
        border-radius: 5px;
    }

""" + standard_buttons(True) + button_qss(True, "quiet", selector="QToolButton", icon=True)
PROGRESS_DIALOG_STYLE += button_qss(True, "close", selector="QToolButton#progressClose", icon=True)


def _configure_progress_dialog_window(dialog):
    dialog.setObjectName("progressDialogRoot")
    dialog.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
    dialog.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
    dialog.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, False)
    dialog.setWindowModality(Qt.NonModal)
    dialog.setMinimumWidth(430)
    dialog.setStyleSheet(PROGRESS_DIALOG_STYLE)


def _bring_progress_dialog_to_front(dialog):
    if getattr(dialog, "_user_minimized", False):
        return
    try:
        if dialog.isMinimized():
            dialog.showNormal()
        dialog.raise_()
        dialog.activateWindow()
    except Exception:
        pass


def _center_progress_dialog(dialog, owner):
    """Center a frameless progress window after its final size is known."""
    from ui_scaling import center_window
    if not isinstance(owner, QWidget):
        owner = getattr(owner, "parent", None)
        if callable(owner):
            owner = owner()
    dialog.ensurePolished()
    dialog.adjustSize()
    appearance = getattr(QApplication.instance(), '_dialog_appearance', None)
    if appearance is not None:
        # Font scaling can add a final height-for-width pixel after adjustSize.
        # Settle it before choosing the center, rather than moving afterwards.
        appearance.apply(dialog)
    center_window(dialog, owner=owner)


class TesseractInstallProgressDialog(QDialog):
    canceled = QtCore.pyqtSignal()
    backgrounded = QtCore.pyqtSignal(str)

    def __init__(
        self,
        owner,
        title="Tesseract",
        in_progress_attr="_tesseract_install_in_progress",
        cancel_callback=None,
        anchor_owner=None,
    ):
        transient_owner = anchor_owner if isinstance(anchor_owner, QWidget) else owner if isinstance(owner, QWidget) else None
        super().__init__(native_window_parent(transient_owner))
        self._owner = owner
        self._anchor_owner = transient_owner or owner
        self._title = title
        self._stable_windows_layout = str(title) == "Windows OCR"
        self._in_progress_attr = in_progress_attr
        self._cancel_callback = cancel_callback
        self._drag_position = None
        self._user_minimized = False
        owner_parent = getattr(owner, "parent", None)
        if callable(owner_parent):
            owner_parent = None
        self._lang = getattr(
            owner_parent,
            "current_interface_language",
            getattr(owner, "current_interface_language", "en"),
        )
        self.setWindowTitle(title)
        _configure_progress_dialog_window(self)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.frame = QWidget(self)
        self.frame.setObjectName("progressDialogFrame")
        self.frame.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        outer.addWidget(self.frame)

        frame_layout = QVBoxLayout(self.frame)
        frame_layout.setContentsMargins(1, 1, 1, 1)
        frame_layout.setSpacing(0)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(12, 8, 8, 5)
        title_row.setSpacing(6)
        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #c5b3e9;")
        title_row.addWidget(self.title_label)
        title_row.addStretch()
        self.minimize_button = QToolButton(self)
        self.minimize_button.setText("–")
        self.minimize_button.setToolTip(tooltip_text(settings_text(self._lang, "minimize")))
        self.minimize_button.setFixedSize(28, 24)
        self.minimize_button.clicked.connect(self._minimize_to_taskbar)
        title_row.addWidget(self.minimize_button)
        self.close_button = QToolButton(self)
        self.close_button.setObjectName("progressClose")
        self.close_button.setText("×")
        self.close_button.setToolTip(tooltip_text(settings_text(self._lang, "cancel")))
        self.close_button.setFixedSize(28, 24)
        self.close_button.clicked.connect(self.reject)
        title_row.addWidget(self.close_button)
        frame_layout.addLayout(title_row)

        body = QVBoxLayout()
        body.setContentsMargins(16, 8, 16, 16)
        body.setSpacing(10)
        self.message_label = QLabel("")
        self.message_label.setAlignment(Qt.AlignCenter)
        self.message_label.setWordWrap(True)
        body.addWidget(self.message_label)
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, 100)
        body.addWidget(self.progress_bar)
        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.addStretch()
        self.background_button = QPushButton(language_manager_text(self._lang, "continue_background"))
        self.background_button.clicked.connect(self._continue_in_background)
        action_row.addWidget(self.background_button)
        self.cancel_button = QPushButton(settings_text(self._lang, "cancel"))
        self.cancel_button.clicked.connect(self.reject)
        action_row.addWidget(self.cancel_button)
        body.addLayout(action_row)
        frame_layout.addLayout(body)

        # Windows OCR grows from a one-line "Preparing" message to several
        # lines of real Windows Update / DISM detail.  Reserving that space on
        # the first frame prevents the dialog from visibly jumping in size as
        # soon as servicing starts.  Other engine installers keep their compact
        # dynamically-sized dialog.
        if self._stable_windows_layout:
            self.setFixedWidth(560)
            self.message_label.setFixedHeight(172)
            self.adjustSize()
            self.setFixedSize(560, max(340, self.sizeHint().height()))

    def _minimize_to_taskbar(self):
        self._user_minimized = True
        self.backgrounded.emit(self.message_label.text())
        self.showMinimized()

    def _continue_in_background(self):
        """Keep the worker running without repeatedly raising this window."""
        self._user_minimized = True
        self.backgrounded.emit(self.message_label.text())
        self.hide()

    def restore_from_background(self):
        """Return a deliberately hidden/minimized task to the foreground."""
        self._user_minimized = False
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.center_on_owner()
        self.bring_to_front()

    def bring_to_front(self):
        _bring_progress_dialog_to_front(self)

    def center_on_owner(self):
        _center_progress_dialog(self, self._anchor_owner)

    def showEvent(self, event):
        self.center_on_owner()
        super().showEvent(event)
        QtCore.QTimer.singleShot(0, self.center_on_owner)

    def setCancelButtonText(self, text):
        self.cancel_button.setText(text)
        self.close_button.setToolTip(tooltip_text(text))

    def setBackgroundButtonText(self, text):
        self.background_button.setText(text)

    def setCancellationPending(self, text):
        self.cancel_button.setText(text)
        self.cancel_button.setEnabled(False)
        self.close_button.setEnabled(False)
        self.close_button.setToolTip(tooltip_text(text))

    def setLabelText(self, text):
        self.message_label.setText(text)
        if self._stable_windows_layout:
            return
        # The Windows OCR message grows a line when Windows Update goes
        # quiet. A word-wrapped label does not report the height it needs
        # unless it is asked at the width it actually has, so the dialog
        # would clip the extra line instead of growing for it.
        width = max(1, self.message_label.width())
        self.message_label.setMinimumHeight(self.message_label.heightForWidth(width))
        self.adjustSize()

    def setRange(self, minimum, maximum):
        self.progress_bar.setRange(minimum, maximum)

    def setValue(self, value):
        self.progress_bar.setValue(value)

    def setAutoClose(self, _value):
        pass

    def setAutoReset(self, _value):
        pass

    def setMinimumDuration(self, _value):
        pass

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.pos().y() <= 38:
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

    def changeEvent(self, event):
        if event.type() == QtCore.QEvent.WindowStateChange:
            self._user_minimized = self.isMinimized()
        super().changeEvent(event)

    def closeEvent(self, event):
        if self._owner and getattr(self._owner, self._in_progress_attr, False):
            self._request_cancel()
            event.ignore()
            return
        super().closeEvent(event)

    def reject(self):
        if self._owner and getattr(self._owner, self._in_progress_attr, False):
            self._request_cancel()
            return
        super().reject()

    def _request_cancel(self):
        if callable(self._cancel_callback):
            self._cancel_callback()
            return
        if self._owner and hasattr(self._owner, "_request_tesseract_install_cancel"):
            self._owner._request_tesseract_install_cancel()


def _normalize_version(version_text):
    if not version_text:
        return "0"
    version = version_text.strip()
    if version.lower().startswith("v"):
        version = version[1:]
    return version


def _version_to_tuple(version_text):
    normalized = _normalize_version(version_text)
    parts = re.findall(r"\d+", normalized)
    if not parts:
        return (0,)
    return tuple(int(p) for p in parts)


def _is_newer_version(latest, current):
    from packaging.version import InvalidVersion, Version
    if (not isinstance(latest, str) or not latest.strip()
            or not isinstance(current, str) or not current.strip()):
        return False
    try:
        latest_version = Version(_normalize_version(latest))
        current_version = Version(_normalize_version(current))
    except InvalidVersion:
        return False
    # Build identifiers do not make another release; prereleases retain their
    # actual ordering instead of contributing extra numeric version parts.
    return Version(latest_version.public) > Version(current_version.public)


def _desktop_update_asset(assets):
    from release_assets import release_distribution

    if not platform_support.IS_WINDOWS:
        from posix_update import pick_asset, update_target
        target = update_target()
        kind = target[0] if target else ('macos' if platform_support.IS_MAC else 'appimage')
        return pick_asset(assets, kind)

    installed = _is_inno_installed_copy()
    best, best_rank = None, ()
    for asset in assets:
        name = asset['name'].lower()
        distribution = release_distribution(name, allow_unversioned=True)
        if not distribution or distribution[0] != 'Windows' or distribution[2] not in ('x64', ''):
            continue
        executable = distribution[1] == 'Setup'
        if (not _update_asset_download_url(asset)
                or not (distribution[1] == 'Portable ZIP' or (installed and executable))):
            continue
        # Prefer a full installer for an installed copy, then an explicitly
        # named Windows portable archive over the legacy ClicknTranslate.zip.
        rank = (executable, 'installer' in name, 'win' in name, 'portable' in name,
                any(arch in name for arch in ('x64', 'amd64', 'x86_64', 'x86-64', 'win64')))
        if rank > best_rank:
            best, best_rank = asset, rank
    return best


def _desktop_checksum_url(assets, asset_name):
    if not asset_name:
        return ''
    name = asset_name.lower()
    stem = re.sub(r'\.(tar\.gz|appimage|zip|exe)$', '', name)
    by_name = {asset['name'].lower(): asset for asset in assets}
    # macOS and Linux can share one manifest between two package formats.
    # An exact per-file checksum has priority regardless of GitHub's ordering.
    for base in (name, stem):
        for suffix in ('.sha256', '.sha256.txt', '.sha256sum', '.sha256sum.txt'):
            url = _update_asset_download_url(by_name.get(base + suffix, {}))
            if url:
                return url
    return _update_asset_download_url(by_name.get(name + '.txt', {})) or ''


def _desktop_release_offer(release, current_version, pick_asset=_desktop_update_asset,
                           pick_checksum=_desktop_checksum_url):
    """Describe an installable release using its metadata alone."""
    from release_assets import release_distribution

    if not isinstance(release, dict):
        raise ValueError('The update server returned invalid release metadata.')
    tag = release.get('tag_name') or release.get('name')
    if not isinstance(tag, str) or not tag.strip():
        raise ValueError('The release is missing its version.')
    latest = _normalize_version(tag)
    if not re.fullmatch(r'\d+(?:\.\d+){1,3}(?:[-+][0-9A-Za-z.-]+)?', latest):
        raise ValueError('The release version is invalid.')
    assets = release.get('assets', [])
    if not isinstance(assets, list):
        raise ValueError('The release asset list is invalid.')
    for asset in assets:
        if (not isinstance(asset, dict) or not isinstance(asset.get('name'), str)
                or not asset['name'].strip()
                or any(asset.get(key) is not None and not isinstance(asset[key], str)
                       for key in ('url', 'browser_download_url'))):
            raise ValueError('The release contains invalid asset metadata.')
    if not _is_newer_version(latest, current_version):
        return {'status': 'up_to_date', 'latest_version': latest}

    uploaded = [asset for asset in assets
                if asset.get('state', 'uploaded') == 'uploaded' and asset.get('size') != 0]
    candidates = [asset for asset in uploaded
                  if release_distribution(asset['name'], latest, allow_unversioned=True)]
    asset = pick_asset(candidates)
    while asset is not None:
        url = _update_asset_download_url(asset)
        checksum = pick_checksum(uploaded, asset['name'])
        if url and checksum:
            offer = {'status': 'ready', 'latest_version': latest, 'asset_name': asset['name'],
                     'asset_url': url, 'checksum_url': checksum}
            release_tag = tag.strip()
            if release_tag != 'v' + latest:
                offer['tag'] = release_tag
            public_url = GITHUB_RELEASES_PAGE + 'download/' + quote(release_tag, safe='') + '/' + quote(asset['name'], safe='')
            if asset.get('browser_download_url') == public_url:
                offer['browser_url'] = public_url
            digest = asset.get('digest')
            if isinstance(digest, str) and re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest):
                offer['sha256'] = digest[7:].lower()
            return offer
        candidates.remove(asset)
        asset = pick_asset(candidates)
    return {'status': 'no_asset', 'latest_version': latest}


def _check_desktop_update(current_version, *, timeout=(3.05, 6), cancelled=None, manifest_only=False,
                          fallback_on_error=True,
                          pick_asset=_desktop_update_asset, pick_checksum=_desktop_checksum_url):
    url = _update_feed_api_url()
    headers = _update_request_headers(url, accept_json=True)

    def check_cancelled():
        if cancelled and cancelled():
            raise UpdateCancelledError('Update canceled by the user.')

    def read(endpoint):
        check_cancelled()
        response = requests.get(endpoint, headers=headers, timeout=timeout)
        response.raise_for_status()
        data = response.json()
        check_cancelled()
        return data, response

    def public_manifest():
        from update_manifest import published_manifest
        release, checksum = published_manifest(GITHUB_RELEASES_PAGE, check_cancelled)
        check_cancelled()
        return _desktop_release_offer(release, current_version, pick_asset, lambda *_: checksum)

    if manifest_only and url == GITHUB_LATEST_RELEASE_API:
        return public_manifest()
    try:
        release, _ = read(url)
    except requests.RequestException:
        if not fallback_on_error or url != GITHUB_LATEST_RELEASE_API:
            raise
        # github.com often works even when api.github.com is blocked or rate-limited.
        return public_manifest()
    offer = _desktop_release_offer(release, current_version, pick_asset, pick_checksum)
    if offer['status'] != 'no_asset' or url != GITHUB_LATEST_RELEASE_API:
        return offer

    # Mobile and desktop packages can be published independently in this repository.
    # Honour the release marked latest, including when the maintainer rolls it back.
    latest = offer['latest_version']
    best = current_version
    seen = set()
    page = 1
    while True:
        releases, response = read(f"{url.removesuffix('/latest')}?per_page=50&page={page}")
        if not isinstance(releases, list):
            raise ValueError('The update server returned invalid release history.')
        new_tags = set()
        for entry in releases:
            if not isinstance(entry, dict) or entry.get('prerelease') or entry.get('draft'):
                continue
            tag = entry.get('tag_name')
            if not isinstance(tag, str) or not re.fullmatch(r'v?\d+(?:\.\d+){1,3}', tag, re.IGNORECASE):
                continue
            new_tags.add(tag)
            if tag in seen or not (_is_newer_version(tag, best) and _is_newer_version(latest, tag)):
                continue
            candidate = _desktop_release_offer(entry, current_version, pick_asset, pick_checksum)
            if candidate['status'] == 'ready':
                offer = candidate
                best = candidate['latest_version']
        if 'next' not in response.links or (new_tags and new_tags <= seen) or not releases:
            return offer
        seen.update(new_tags)
        page += 1


SETTINGS_TEXT = {
    "en": {
        "autostart": "Start with OS",
        "update_check_on_launch": "Automatically check for updates",
        "dim_screen_during_ocr": "Dim the screen while selecting an OCR area",
        "ocr_dim_strength_tooltip": "Choose how dark the area outside the OCR selection becomes.",
        "restore_clipboard_after_selection": "Restore clipboard after selected-text actions",
        "restore_clipboard_tooltip": "Restore what was in the clipboard after a visible selection translation or a successful replacement. Explicit copy actions still keep the result.",
        "copy_notification": "Notify me after text is copied",
        "copy_notification_tooltip": "After OCR copying or the Copy button, shows a confirmation for three seconds near the lower-right corner of the active app window. In shadow mode it appears at the monitor’s lower-right corner. Translation without copying does not trigger it.",
        "copy_notification_preview": "Copy notifications are on",
        "create_bug_report": "Bug report",
        "bug_report_tooltip": "Create a diagnostic ZIP without clipboard contents, histories or document text.",
        "export_settings": "Export",
        "import_settings": "Import",
        "export_settings_tooltip": "Save all application settings to a portable JSON file.",
        "import_settings_tooltip": "Load a Click'n'Translate settings JSON and apply it now.",
        "settings_exported": "Settings were exported.\n\n{path}",
        "settings_imported": "Settings were imported and applied.",
        "settings_transfer_failed": "Could not transfer settings.\n\n{error}",
        "settings_file_filter": "Click'n'Translate settings (*.json)",
        "ocr_behavior_heading": "OCR behavior",
        "updates_heading": "Updates",
        "settings_page_main": "General settings",
        "settings_page_updates": "Translation and OCR",
        "settings_page_game": "Dynamic translation",
        "game_settings_heading": "Dynamic translation",
        "game_intro": 'Select text on screen. Translation overlays it and updates automatically. Enable separate output to choose another area.',
        "game_launch": 'Select text on screen',
        "game_languages": "Languages:",
        "game_swap_languages": "Swap dynamic translation languages",
        "game_scan_interval": "Scan interval:",
        "game_overlay_opacity": "Translation background:",
        "game_pause_inactive": "Pause when the target app is inactive",
        "game_pause_inactive_tooltip": "Pauses OCR when the window active at mode start is minimized or no longer in the foreground. Translation resumes automatically when you return.",
        "game_show_original": "Show recognized text with the translation",
        "game_workflow_note": 'Select text on screen. Translation overlays it and updates automatically. Enable separate output to choose another area.',
        "translation_mode": "Text translation mode: {mode}",
        "hotkeys": "Configure hotkeys",
        "save_and_back": "Save and return",
        "copy_to_clipboard": "Copy to clipboard",
        "history": "Save translation history",
        "button_hover_tips": "Button hover tips",
        "replace_select_all": "Select all before replacing",
        "replace_select_all_hint": "For Translate and replace: selects all text in the active input before translating and replacing it. Useful for chat messages. When off, only your selected text is replaced. Does not send the message.",
        "test_ocr": "Test OCR Translation",
        "save": "Save",
        "back": "Back",
        "remove_hotkey": "Press ESC to remove hotkey",
        "hotkey_record_prompt": "Press a shortcut",
        "hotkey_update_failed": "Could not apply this shortcut.",
        "invalid_hotkey_format": "Use a single key combination. Double-tap shortcuts are available on Windows.",
        "history_view": "View translation history",
        "start_minimized": "Start in shadow mode",
        "copy_history_view": "Show copy history",
        "copy_history": "Save copy history",
        "clear_copy_history": "Clear copy history",
        "clear_translation_history": "Clear translation history",
        "history_title": "Translation history",
        "copy_history_title": "Copy history",
        "history_empty": "History is empty.",
        "history_error": "Error reading history.",
        "error_title": "Error",
        "clear_translation_history_error": "Could not clear translation history.",
        "clear_copy_history_error": "Could not clear copy history.",
        "copy_translated_text": "Copy translated text",
        "freeze_screen_on_ocr": "Freeze screen during OCR",
        "fullscreen_translate_hotkey": "Fullscreen Translate Hotkey:",
        "fullscreen_from": "From:",
        "fullscreen_to": "To:",
        "translate_selection_hotkey": "Translate Selection Hotkey:",
        "translator_label": "Translate:",
        "keep_visible_on_ocr": "Keep window visible during OCR",
        "clear_cache": "Clear cache",
        "reset": "Reset",
        "update": "Update",
        "translation_history_button": "Translation history",
        "copy_history_button": "Copy history",
        "fullscreen_translate_label": "Fullscreen Translate:",
        "game_translate_label": "Dynamic:",
        "selection_translate_label": "Selection Translate:",
        "toggle_window_hotkey_label": "Show / hide app:",
        "result_window_label": "Show window:",
        "result_window_mode_selection": "Text",
        "result_window_mode_area": "Area",
        "result_window_mode_main": "Main",
        "result_window_modes_header": "Show the window after:",
        "result_window_row_selection": "Translating selected text",
        "result_window_row_area": "Translating a screen area",
        "result_window_row_main": "Pressing Translate",
        "result_window_summary_all": "All",
        "result_window_summary_none": "Never",
        "result_window_summary_on": "shown",
        "result_window_summary_off": "hidden",
        "result_window_summary_count": "{count} of {total}",
        "result_window_tooltip": "Tick the actions that should open the translation window. Unticked actions copy the translation straight to the clipboard.",
        "result_window_mode_selection_tooltip": "Show the result window after translating selected text.",
        "result_window_mode_area_tooltip": "Show the result window after translating a screen area.",
        "result_window_mode_main_tooltip": "Show the translation next to the input in the main window.",
        "translation_result_font_label": "Result text:",
        "translation_result_font_sample": "Sample text",
        "translation_result_font_decrease": "Decrease result text size",
        "translation_result_font_increase": "Increase result text size",
        "translation_result_font_tooltip": "Only changes source and translated text in the separate result window. Use Scale to resize the whole interface.",
        "translation_result_font_xsmall": "Extra small",
        "translation_result_font_small": "Small",
        "translation_result_font_medium": "Medium",
        "translation_result_font_large": "Large",
        "translation_result_font_xlarge": "Extra large",
        "replace_selection_translate_label": "Translate and replace selection:",
        "replace_selection_unavailable": "Automatic replacement is available on Windows and macOS.",
        "selection_quick_translate_enabled": "Quick translate for selected text",
        "selection_quick_translate_tooltip": "Show a translate button near selected text in other apps, or translate immediately. Uses the selection language pair configured for hotkeys. Requires Accessibility on macOS; on Linux uses PRIMARY selection (limited on some Wayland setups). Paused during OCR and dynamic translation.",
        "selection_quick_translate_mode_button": "Show a button after selecting",
        "selection_quick_translate_mode_automatic": "Translate immediately after selecting",
        "close_result_window_on_outside_click": "Close translation window on outside click",
        "close_result_window_on_outside_click_tooltip": "Closes the translation window when you click another app or anywhere outside it, so you do not need the close button.",
        "copy_hotkey_label": "Copy Selected Hotkey:",
        "translate_hotkey_label": "Translate Hotkey:",
        "remove_local_tesseract": "Remove local Tesseract",
        "remove_local_rapidocr": "Remove local RapidOCR",
        "remove_local_easyocr": "Remove local EasyOCR",
        "remove_local_hymt": "Remove local Hy-MT",
        "ocr_language_packs": "Language packages",
        "manage_ocr_languages": "Manage OCR and Argos language packages",
        "clearing": "Clearing...",
        "cleared": "Cleared {size}",
        "yes": "Yes",
        "no": "No",
        "cancel": "Cancel",
        "minimize": "Minimize",
        "close": "Close",
        "open": "Open",
        "install": "Install",
        "later": "Later",
        "remove": "Remove",
        "reset_question": "Are you sure you want to reset all settings?",
        "clear_histories_title": "Clear histories?",
        "clear_histories_question": "Clear translation history and copy history?",
        "settings_reset_done": "Settings were reset"
    },
    "ru": {
        "autostart": "Запускать вместе с ОС",
        "update_check_on_launch": "Автоматически проверять обновления",
        "dim_screen_during_ocr": "Затемнять экран при выборе области OCR",
        "ocr_dim_strength_tooltip": "Настройте силу затемнения за пределами выбранной области OCR.",
        "restore_clipboard_after_selection": "Восстанавливать буфер после работы с выделением",
        "restore_clipboard_tooltip": "Возвращает прежнее содержимое буфера после показа перевода или успешной замены. Явное копирование всё равно сохраняет результат.",
        "copy_notification": "Уведомлять после копирования текста",
        "copy_notification_tooltip": "После копирования OCR или кнопкой «Копировать» на три секунды показывает подтверждение внизу справа в активном окне приложения. В режиме тени — внизу справа на мониторе. Перевод без копирования не вызывает уведомление.",
        "copy_notification_preview": "Уведомления о копировании включены",
        "create_bug_report": "Баг-репорт",
        "bug_report_tooltip": "Создаёт диагностический ZIP без содержимого буфера, историй и текста документов.",
        "export_settings": "Экспорт",
        "import_settings": "Импорт",
        "export_settings_tooltip": "Сохраняет все настройки в переносимый JSON-файл.",
        "import_settings_tooltip": "Загружает JSON настроек Click'n'Translate и сразу применяет его.",
        "settings_exported": "Настройки экспортированы.\n\n{path}",
        "settings_imported": "Настройки импортированы и применены.",
        "settings_transfer_failed": "Не удалось перенести настройки.\n\n{error}",
        "settings_file_filter": "Настройки Click'n'Translate (*.json)",
        "ocr_behavior_heading": "Поведение OCR",
        "updates_heading": "Обновления",
        "settings_page_main": "Основные настройки",
        "settings_page_updates": "Перевод и OCR",
        "settings_page_game": "Динамический перевод",
        "game_settings_heading": "Динамический перевод",
        "game_intro": 'Выделите текст на экране. Перевод появится поверх него и будет обновляться сам. Для отдельного вывода включите «Не накладывать на текст».',
        "game_launch": 'Выделить текст на экране',
        "game_languages": "Языки:",
        "game_swap_languages": "Поменять языки динамического перевода местами",
        "game_scan_interval": "Частота проверки:",
        "game_overlay_opacity": "Фон перевода:",
        "game_pause_inactive": "Пауза, когда целевое окно неактивно",
        "game_pause_inactive_tooltip": "OCR приостанавливается, если окно, активное при запуске режима, свёрнуто или больше не находится на переднем плане. При возврате перевод продолжится автоматически.",
        "game_show_original": "Показывать распознанный текст вместе с переводом",
        "game_workflow_note": 'Выделите текст на экране. Перевод появится поверх него и будет обновляться сам. Для отдельного вывода включите «Не накладывать на текст».',
        "translation_mode": "Режим перевода текста: {mode}",
        # Обновлённый текст: теперь явно указывается мгновенный перевод выделенного текста
        "hotkeys": "Настроить горячие клавиши",
        "save_and_back": "Сохранить и вернуться",
        "copy_to_clipboard": "Копировать в буфер",
        "history": "Сохранять историю переводов",
        "button_hover_tips": "Подсказки при наведении",
        "replace_select_all": "Выделять всё перед заменой",
        "replace_select_all_hint": "Для команды «Перевести и заменить»: выделяет весь текст в активном поле ввода, переводит и заменяет его. Удобно для сообщений в чате. Без галочки заменяется только выделенный фрагмент. Сообщение не отправляется.",
        "test_ocr": "Проверить OCR",
        "save": "Сохранить",
        "back": "Назад",
        "remove_hotkey": "Нажмите ESC для удаления горячей клавиши",
        "hotkey_record_prompt": "Нажмите сочетание клавиш",
        "hotkey_update_failed": "Не удалось задать сочетание клавиш.",
        "invalid_hotkey_format": "Используйте одно сочетание клавиш. Двойное нажатие одной клавиши доступно в Windows.",
        "history_view": "Посмотреть историю переводов",
        "start_minimized": "Запускать в режиме тени",
        "copy_history_view": "Показать историю копирований",
        "copy_history": "Сохранять историю копирований",
        "clear_copy_history": "Очистить историю копирований",
        "clear_translation_history": "Очистить историю переводов",
        "history_title": "История переводов",
        "copy_history_title": "История копирований",
        "history_empty": "История пуста.",
        "history_error": "Ошибка чтения истории.",
        "error_title": "Ошибка",
        "clear_translation_history_error": "Не удалось очистить историю переводов.",
        "clear_copy_history_error": "Не удалось очистить историю копирований.",
        "copy_translated_text": "Копировать переведённый текст",
        "freeze_screen_on_ocr": "Заморозить экран при OCR",
        "fullscreen_translate_hotkey": "Горячая клавиша для перевода всего экрана",
        "fullscreen_from": "С:",
        "fullscreen_to": "На:",
        "translate_selection_hotkey": "Перевод выделенного текста",
        "translator_label": "Перевод:",
        "keep_visible_on_ocr": "Не сворачивать при OCR",
        "clear_cache": "Очистить кэш",
        "reset": "Сброс",
        "update": "Обновление",
        "translation_history_button": "История переводов",
        "copy_history_button": "История копирований",
        "fullscreen_translate_label": "Перевод всего экрана",
        "game_translate_label": "Динамический",
        "selection_translate_label": "Перевод выделенного текста",
        "toggle_window_hotkey_label": "Свернуть / развернуть программу",
        "result_window_label": "Показывать окно:",
        "result_window_mode_selection": "Текст",
        "result_window_mode_area": "Зона",
        "result_window_mode_main": "Кнопка",
        "result_window_modes_header": "Показывать окно после:",
        "result_window_row_selection": "Перевода выделенного текста",
        "result_window_row_area": "Перевода области экрана",
        "result_window_row_main": "Нажатия кнопки «Перевести»",
        "result_window_summary_all": "Все",
        "result_window_summary_none": "Никогда",
        "result_window_summary_on": "показывать",
        "result_window_summary_off": "скрывать",
        "result_window_summary_count": "{count} из {total}",
        "result_window_tooltip": "Отметьте действия, после которых открывать окно перевода. Остальные действия сразу копируют перевод в буфер.",
        "result_window_mode_selection_tooltip": "Показывать окно после перевода выделенного текста.",
        "result_window_mode_area_tooltip": "Показывать окно после перевода области экрана.",
        "result_window_mode_main_tooltip": "Показывать перевод рядом с вводом в главном окне.",
        "translation_result_font_label": "Текст результата:",
        "translation_result_font_sample": "Пример текста",
        "translation_result_font_decrease": "Уменьшить текст результата",
        "translation_result_font_increase": "Увеличить текст результата",
        "translation_result_font_tooltip": "Только размер оригинала и перевода в отдельном окне результата. Общий размер интерфейса меняется пунктом «Масштаб».",
        "translation_result_font_xsmall": "Очень мелкий",
        "translation_result_font_small": "Мелкий",
        "translation_result_font_medium": "Обычный",
        "translation_result_font_large": "Крупный",
        "translation_result_font_xlarge": "Очень крупный",
        "replace_selection_translate_label": "Перевести и заменить выделенное:",
        "replace_selection_unavailable": "Автоматическая замена доступна в Windows и macOS.",
        "selection_quick_translate_enabled": "Быстрый перевод выделенного текста",
        "selection_quick_translate_tooltip": "Показывает кнопку перевода рядом с выделением в других приложениях или переводит сразу. Использует языковую пару для перевода выделения из горячих клавиш. На macOS нужен универсальный доступ; на Linux — PRIMARY selection (на Wayland может не работать). Не работает во время OCR и динамического перевода.",
        "selection_quick_translate_mode_button": "Показывать кнопку после выделения",
        "selection_quick_translate_mode_automatic": "Переводить сразу после выделения",
        "close_result_window_on_outside_click": "Закрывать результат кликом снаружи",
        "close_result_window_on_outside_click_tooltip": "Окно перевода закроется, если кликнуть другое приложение или мимо него — нажимать крестик не нужно.",
        "copy_hotkey_label": "Горячая клавиша для копирования",
        "translate_hotkey_label": "Перевод выделенного (OCR)",
        "remove_local_tesseract": "Удалить локальный Tesseract",
        "remove_local_rapidocr": "Удалить локальный RapidOCR",
        "remove_local_easyocr": "Удалить локальный EasyOCR",
        "remove_local_hymt": "Удалить локальный Hy-MT",
        "ocr_language_packs": "Языковые пакеты",
        "manage_ocr_languages": "Управление пакетами OCR и Argos",
        "clearing": "Выполняется...",
        "cleared": "Очищено {size}",
        "yes": "Да",
        "no": "Нет",
        "cancel": "Отмена",
        "minimize": "Свернуть",
        "close": "Закрыть",
        "open": "Открыть",
        "install": "Установить",
        "later": "Позже",
        "remove": "Удалить",
        "reset_question": "Вы уверены, что хотите сбросить все настройки?",
        "clear_histories_title": "Очистить истории?",
        "clear_histories_question": "Очистить историю переводов и историю копирований?",
        "settings_reset_done": "Настройки сброшены"
    },
    "es": {
        "autostart": "Iniciar con el sistema",
        "update_check_on_launch": "Buscar actualizaciones automáticamente",
        "dim_screen_during_ocr": "Oscurecer la pantalla al seleccionar un área OCR",
        "ocr_dim_strength_tooltip": "Elige cuánto se oscurece el área fuera de la selección OCR.",
        "restore_clipboard_after_selection": "Restaurar el portapapeles tras usar texto seleccionado",
        "restore_clipboard_tooltip": "Restaura el contenido anterior tras mostrar una traducción o reemplazar la selección. Las copias explícitas conservan el resultado.",
        "copy_notification": "Notificar después de copiar texto",
        "copy_notification_tooltip": "Tras copiar con OCR o con el botón Copiar, muestra una confirmación durante tres segundos abajo a la derecha de la ventana activa. En modo sombra aparece abajo a la derecha del monitor. Traducir sin copiar no la muestra.",
        "copy_notification_preview": "Notificaciones de copia activadas",
        "create_bug_report": "Informe de error",
        "bug_report_tooltip": "Crea un ZIP de diagnóstico sin portapapeles, historiales ni texto de documentos.",
        "export_settings": "Exportar", "import_settings": "Importar",
        "export_settings_tooltip": "Guarda todos los ajustes en un archivo JSON portable.",
        "import_settings_tooltip": "Carga y aplica un JSON de ajustes de Click'n'Translate.",
        "settings_exported": "Ajustes exportados.\n\n{path}",
        "settings_imported": "Los ajustes se importaron y aplicaron.",
        "settings_transfer_failed": "No se pudieron transferir los ajustes.\n\n{error}",
        "settings_file_filter": "Ajustes de Click'n'Translate (*.json)",
        "ocr_behavior_heading": "Comportamiento de OCR",
        "updates_heading": "Actualizaciones",
        "settings_page_main": "Ajustes generales",
        "settings_page_updates": "Traducción y OCR",
        "settings_page_game": "Traducción dinámica",
        "game_settings_heading": "Traducción dinámica",
        "game_intro": 'Selecciona texto en pantalla. La traducción lo cubre y se actualiza sola. Activa la salida separada para elegir otra zona.',
        "game_launch": 'Seleccionar texto',
        "game_languages": "Idiomas:",
        "game_swap_languages": "Intercambiar idiomas de traducción dinámica",
        "game_scan_interval": "Intervalo de lectura:",
        "game_overlay_opacity": "Fondo de traducción:",
        "game_pause_inactive": "Pausar si la aplicación vinculada está inactiva",
        "game_pause_inactive_tooltip": "Pausa el OCR si la ventana activa al iniciar el modo se minimiza o deja de estar en primer plano. La traducción se reanuda al volver.",
        "game_show_original": "Mostrar el texto reconocido junto con la traducción",
        "game_workflow_note": 'Selecciona texto en pantalla. La traducción lo cubre y se actualiza sola. Activa la salida separada para elegir otra zona.',
        "translation_mode": "Modo de traducción: {mode}",
        "hotkeys": "Configurar atajos",
        "save_and_back": "Guardar y volver",
        "copy_to_clipboard": "Copiar al portapapeles",
        "history": "Guardar historial de traducciones",
        "button_hover_tips": "Ayuda al pasar sobre botones",
        "replace_select_all": "Seleccionar todo al reemplazar",
        "replace_select_all_hint": "En Traducir y reemplazar, selecciona todo el texto del campo activo antes de traducirlo y reemplazarlo. Útil para chats. Desactivado: solo reemplaza la selección. No envía el mensaje.",
        "test_ocr": "Probar OCR",
        "save": "Guardar",
        "back": "Volver",
        "remove_hotkey": "Pulsa ESC para quitar el atajo",
        "hotkey_record_prompt": "Pulsa una combinación de teclas",
        "hotkey_update_failed": "No se pudo asignar el atajo.",
        "invalid_hotkey_format": "Usa una sola combinación de teclas. Los atajos de doble pulsación están disponibles en Windows.",
        "history_view": "Ver historial de traducciones",
        "start_minimized": "Iniciar en modo sombra",
        "copy_history_view": "Mostrar historial de copias",
        "copy_history": "Guardar historial de copias",
        "clear_copy_history": "Borrar historial de copias",
        "clear_translation_history": "Borrar historial de traducciones",
        "history_title": "Historial de traducciones",
        "copy_history_title": "Historial de copias",
        "history_empty": "El historial está vacío.",
        "history_error": "Error al leer el historial.",
        "error_title": "Error",
        "clear_translation_history_error": "No se pudo borrar el historial de traducciones.",
        "clear_copy_history_error": "No se pudo borrar el historial de copias.",
        "copy_translated_text": "Copiar el texto traducido",
        "freeze_screen_on_ocr": "Congelar pantalla durante OCR",
        "fullscreen_translate_hotkey": "Atajo de traducción de pantalla:",
        "fullscreen_from": "De:",
        "fullscreen_to": "A:",
        "translate_selection_hotkey": "Atajo para traducir selección:",
        "translator_label": "Traducir:",
        "keep_visible_on_ocr": "Mantener ventana visible durante OCR",
        "clear_cache": "Borrar caché",
        "reset": "Restablecer",
        "update": "Actualizar",
        "translation_history_button": "Historial de traducciones",
        "copy_history_button": "Historial de copias",
        "fullscreen_translate_label": "Traducción de pantalla:",
        "game_translate_label": "Dinámico:",
        "selection_translate_label": "Traducción de selección:",
        "toggle_window_hotkey_label": "Mostrar / ocultar aplicación:",
        "result_window_label": "Mostrar ventana:",
        "result_window_mode_selection": "Texto",
        "result_window_mode_area": "Área",
        "result_window_mode_main": "Botón",
        "result_window_modes_header": "Mostrar la ventana tras:",
        "result_window_row_selection": "Traducir texto seleccionado",
        "result_window_row_area": "Traducir un área de la pantalla",
        "result_window_row_main": "Pulsar Traducir",
        "result_window_summary_all": "Todas",
        "result_window_summary_none": "Nunca",
        "result_window_summary_on": "mostrar",
        "result_window_summary_off": "ocultar",
        "result_window_summary_count": "{count} de {total}",
        "result_window_tooltip": "Marca las acciones que abren la ventana de traducción. Las demás copian la traducción directamente al portapapeles.",
        "result_window_mode_selection_tooltip": "Mostrar la ventana al traducir texto seleccionado.",
        "result_window_mode_area_tooltip": "Mostrar la ventana al traducir un área de la pantalla.",
        "result_window_mode_main_tooltip": "Mostrar la traducción junto a la entrada en la ventana principal.",
        "translation_result_font_label": "Texto del resultado:",
        "translation_result_font_sample": "Ejemplo",
        "translation_result_font_decrease": "Reducir el texto del resultado",
        "translation_result_font_increase": "Ampliar el texto del resultado",
        "translation_result_font_tooltip": "Solo cambia el texto original y traducido en la ventana de resultado. Usa Escala para cambiar el tamaño de toda la interfaz.",
        "translation_result_font_xsmall": "Muy pequeña",
        "translation_result_font_small": "Pequeña",
        "translation_result_font_medium": "Mediana",
        "translation_result_font_large": "Grande",
        "translation_result_font_xlarge": "Muy grande",
        "replace_selection_translate_label": "Traducir y reemplazar selección:",
        "replace_selection_unavailable": "El reemplazo automático está disponible en Windows y macOS.",
        "selection_quick_translate_enabled": "Traducción rápida del texto seleccionado",
        "selection_quick_translate_tooltip": "Muestra un botón cerca del texto seleccionado en otras apps o traduce al instante. Usa el par de idiomas de la traducción por selección. En macOS requiere Accesibilidad; en Linux usa PRIMARY (limitado en Wayland). Se pausa durante OCR y traducción dinámica.",
        "selection_quick_translate_mode_button": "Mostrar un botón tras seleccionar",
        "selection_quick_translate_mode_automatic": "Traducir inmediatamente tras seleccionar",
        "close_result_window_on_outside_click": "Cerrar la ventana de traducción al hacer clic fuera",
        "close_result_window_on_outside_click_tooltip": "Cierra la ventana de traducción al hacer clic en otra app o fuera de ella, sin usar el botón de cierre.",
        "copy_hotkey_label": "Atajo para copiar selección:",
        "translate_hotkey_label": "Atajo de traducción:",
        "remove_local_tesseract": "Eliminar Tesseract local",
        "remove_local_rapidocr": "Eliminar RapidOCR local",
        "remove_local_easyocr": "Eliminar EasyOCR local",
        "remove_local_hymt": "Eliminar Hy-MT local",
        "ocr_language_packs": "Paquetes de idiomas",
        "manage_ocr_languages": "Gestionar paquetes de OCR y Argos",
        "clearing": "Borrando...",
        "cleared": "Borrado {size}",
        "yes": "Sí",
        "no": "No",
        "cancel": "Cancelar",
        "minimize": "Minimizar",
        "close": "Cerrar",
        "open": "Abrir",
        "install": "Instalar",
        "later": "Más tarde",
        "remove": "Eliminar",
        "reset_question": "¿Seguro que quieres restablecer todos los ajustes?",
        "clear_histories_title": "¿Borrar historiales?",
        "clear_histories_question": "¿Borrar el historial de traducciones y de copias?",
        "settings_reset_done": "Ajustes restablecidos"
    },
    "de": {
        "autostart": "Mit dem System starten",
        "update_check_on_launch": "Automatisch nach Updates suchen",
        "dim_screen_during_ocr": "Bildschirm bei der OCR-Auswahl abdunkeln",
        "ocr_dim_strength_tooltip": "Legt fest, wie stark der Bereich außerhalb der OCR-Auswahl abgedunkelt wird.",
        "restore_clipboard_after_selection": "Zwischenablage nach Textauswahl wiederherstellen",
        "restore_clipboard_tooltip": "Stellt den vorherigen Inhalt nach einer sichtbaren Übersetzung oder erfolgreichen Ersetzung wieder her. Explizites Kopieren behält das Ergebnis.",
        "copy_notification": "Nach dem Kopieren benachrichtigen",
        "copy_notification_tooltip": "Nach dem OCR-Kopieren oder der Schaltfläche Kopieren erscheint drei Sekunden lang eine Bestätigung unten rechts im aktiven App-Fenster. Im Schattenmodus erscheint sie unten rechts auf dem Monitor. Übersetzen ohne Kopieren löst sie nicht aus.",
        "copy_notification_preview": "Kopierbenachrichtigungen sind aktiv",
        "create_bug_report": "Fehlerbericht",
        "bug_report_tooltip": "Erstellt eine Diagnose-ZIP ohne Zwischenablage, Verläufe oder Dokumenttext.",
        "export_settings": "Exportieren", "import_settings": "Importieren",
        "export_settings_tooltip": "Speichert alle Einstellungen in einer portablen JSON-Datei.",
        "import_settings_tooltip": "Lädt eine Click'n'Translate-JSON und wendet sie sofort an.",
        "settings_exported": "Einstellungen wurden exportiert.\n\n{path}",
        "settings_imported": "Einstellungen wurden importiert und angewendet.",
        "settings_transfer_failed": "Einstellungen konnten nicht übertragen werden.\n\n{error}",
        "settings_file_filter": "Click'n'Translate-Einstellungen (*.json)",
        "ocr_behavior_heading": "OCR-Verhalten",
        "updates_heading": "Updates",
        "settings_page_main": "Allgemeine Einstellungen",
        "settings_page_updates": "Übersetzung und OCR",
        "settings_page_game": "Dynamische Übersetzung",
        "game_settings_heading": "Dynamische Übersetzung",
        "game_intro": 'Text auf dem Bildschirm wählen. Die Übersetzung überlagert ihn und aktualisiert sich automatisch. Für eine andere Position die separate Ausgabe aktivieren.',
        "game_launch": 'Text auswählen',
        "game_languages": "Sprachen:",
        "game_swap_languages": "Sprachen der dynamischen Übersetzung tauschen",
        "game_scan_interval": "Scanintervall:",
        "game_overlay_opacity": "Übersetzungshintergrund:",
        "game_pause_inactive": "Pausieren, wenn die Ziel-App inaktiv ist",
        "game_pause_inactive_tooltip": "OCR pausiert, wenn das beim Modusstart aktive Fenster minimiert wird oder nicht mehr im Vordergrund ist. Beim Zurückkehren läuft die Übersetzung automatisch weiter.",
        "game_show_original": "Erkannten Text zusammen mit der Übersetzung zeigen",
        "game_workflow_note": 'Text auf dem Bildschirm wählen. Die Übersetzung überlagert ihn und aktualisiert sich automatisch. Für eine andere Position die separate Ausgabe aktivieren.',
        "translation_mode": "Übersetzungsmodus: {mode}",
        "hotkeys": "Tastenkürzel konfigurieren",
        "save_and_back": "Speichern und zurück",
        "copy_to_clipboard": "In Zwischenablage kopieren",
        "history": "Übersetzungsverlauf speichern",
        "button_hover_tips": "Schaltflächenhinweise",
        "replace_select_all": "Vor Ersetzen alles auswählen",
        "replace_select_all_hint": "Bei Übersetzen und Ersetzen wird der gesamte Text im aktiven Eingabefeld ausgewählt, übersetzt und ersetzt. Praktisch für Chats. Sonst wird nur die Auswahl ersetzt. Sendet die Nachricht nicht ab.",
        "test_ocr": "OCR testen",
        "save": "Speichern",
        "back": "Zurück",
        "remove_hotkey": "ESC drücken, um das Tastenkürzel zu entfernen",
        "hotkey_record_prompt": "Tastenkürzel drücken",
        "hotkey_update_failed": "Tastenkürzel nicht übernommen.",
        "invalid_hotkey_format": "Verwenden Sie eine einzelne Tastenkombination. Doppeltipp-Tastenkürzel sind unter Windows verfügbar.",
        "history_view": "Übersetzungsverlauf anzeigen",
        "start_minimized": "Im Schattenmodus starten",
        "copy_history_view": "Kopierverlauf anzeigen",
        "copy_history": "Kopierverlauf speichern",
        "clear_copy_history": "Kopierverlauf leeren",
        "clear_translation_history": "Übersetzungsverlauf leeren",
        "history_title": "Übersetzungsverlauf",
        "copy_history_title": "Kopierverlauf",
        "history_empty": "Der Verlauf ist leer.",
        "history_error": "Fehler beim Lesen des Verlaufs.",
        "error_title": "Fehler",
        "clear_translation_history_error": "Der Übersetzungsverlauf konnte nicht gelöscht werden.",
        "clear_copy_history_error": "Der Kopierverlauf konnte nicht gelöscht werden.",
        "copy_translated_text": "Übersetzten Text kopieren",
        "freeze_screen_on_ocr": "Bildschirm während OCR einfrieren",
        "fullscreen_translate_hotkey": "Tastenkürzel für Bildschirmübersetzung:",
        "fullscreen_from": "Von:",
        "fullscreen_to": "Nach:",
        "translate_selection_hotkey": "Tastenkürzel für Auswahlübersetzung:",
        "translator_label": "Übersetzen:",
        "keep_visible_on_ocr": "Fenster während OCR sichtbar halten",
        "clear_cache": "Cache leeren",
        "reset": "Zurücksetzen",
        "update": "Aktualisieren",
        "translation_history_button": "Übersetzungsverlauf",
        "copy_history_button": "Kopierverlauf",
        "fullscreen_translate_label": "Bildschirmübersetzung:",
        "game_translate_label": "Dynamisch:",
        "selection_translate_label": "Auswahlübersetzung:",
        "toggle_window_hotkey_label": "App anzeigen / ausblenden:",
        "result_window_label": "Fenster zeigen:",
        "result_window_mode_selection": "Text",
        "result_window_mode_area": "Zone",
        "result_window_mode_main": "Knopf",
        "result_window_modes_header": "Fenster anzeigen nach:",
        "result_window_row_selection": "Übersetzen von markiertem Text",
        "result_window_row_area": "Übersetzen eines Bildschirmbereichs",
        "result_window_row_main": "Klick auf Übersetzen",
        "result_window_summary_all": "Alle",
        "result_window_summary_none": "Nie",
        "result_window_summary_on": "anzeigen",
        "result_window_summary_off": "ausblenden",
        "result_window_summary_count": "{count} von {total}",
        "result_window_tooltip": "Haken Sie die Aktionen an, die das Übersetzungsfenster öffnen sollen. Andere Aktionen kopieren die Übersetzung direkt.",
        "result_window_mode_selection_tooltip": "Fenster nach der Übersetzung markierten Textes zeigen.",
        "result_window_mode_area_tooltip": "Fenster nach der Übersetzung eines Bildschirmbereichs zeigen.",
        "result_window_mode_main_tooltip": "Übersetzung neben der Eingabe im Hauptfenster anzeigen.",
        "translation_result_font_label": "Ergebnistext:",
        "translation_result_font_sample": "Beispieltext",
        "translation_result_font_decrease": "Ergebnistext verkleinern",
        "translation_result_font_increase": "Ergebnistext vergrößern",
        "translation_result_font_tooltip": "Ändert nur Original und Übersetzung im separaten Ergebnisfenster. Die gesamte Oberfläche wird über Skalierung vergrößert oder verkleinert.",
        "translation_result_font_xsmall": "Sehr klein",
        "translation_result_font_small": "Klein",
        "translation_result_font_medium": "Mittel",
        "translation_result_font_large": "Groß",
        "translation_result_font_xlarge": "Sehr groß",
        "replace_selection_translate_label": "Auswahl übersetzen und ersetzen:",
        "replace_selection_unavailable": "Automatisches Ersetzen ist unter Windows und macOS verfügbar.",
        "selection_quick_translate_enabled": "Schnellübersetzung für markierten Text",
        "selection_quick_translate_tooltip": "Zeigt eine Übersetzen-Schaltfläche nahe der Auswahl in anderen Apps oder übersetzt sofort. Verwendet das Sprachpaar für Auswahlübersetzung. Unter macOS ist Bedienungshilfe nötig; unter Linux PRIMARY (eingeschränkt unter Wayland). Pausiert während OCR und dynamischer Übersetzung.",
        "selection_quick_translate_mode_button": "Schaltfläche nach der Auswahl anzeigen",
        "selection_quick_translate_mode_automatic": "Sofort nach der Auswahl übersetzen",
        "close_result_window_on_outside_click": "Übersetzungsfenster bei Klick außerhalb schließen",
        "close_result_window_on_outside_click_tooltip": "Schließt das Übersetzungsfenster, wenn Sie eine andere App oder außerhalb klicken. Der Schließen-Knopf ist dann nicht nötig.",
        "copy_hotkey_label": "Tastenkürzel zum Kopieren:",
        "translate_hotkey_label": "Tastenkürzel zum Übersetzen:",
        "remove_local_tesseract": "Lokales Tesseract entfernen",
        "remove_local_rapidocr": "Lokales RapidOCR entfernen",
        "remove_local_easyocr": "Lokales EasyOCR entfernen",
        "remove_local_hymt": "Lokales Hy-MT entfernen",
        "ocr_language_packs": "Sprachpakete",
        "manage_ocr_languages": "OCR- und Argos-Sprachpakete verwalten",
        "clearing": "Wird geleert...",
        "cleared": "{size} geleert",
        "yes": "Ja",
        "no": "Nein",
        "cancel": "Abbrechen",
        "minimize": "Minimieren",
        "close": "Schließen",
        "open": "Öffnen",
        "install": "Installieren",
        "later": "Später",
        "remove": "Entfernen",
        "reset_question": "Möchtest du wirklich alle Einstellungen zurücksetzen?",
        "clear_histories_title": "Verläufe leeren?",
        "clear_histories_question": "Übersetzungs- und Kopierverlauf leeren?",
        "settings_reset_done": "Einstellungen wurden zurückgesetzt"
    },
    "fr": {
        "autostart": "Démarrer avec le système",
        "update_check_on_launch": "Rechercher automatiquement les mises à jour",
        "dim_screen_during_ocr": "Assombrir l’écran pendant la sélection OCR",
        "ocr_dim_strength_tooltip": "Choisissez l’intensité de l’assombrissement hors de la sélection OCR.",
        "restore_clipboard_after_selection": "Restaurer le presse-papiers après une sélection",
        "restore_clipboard_tooltip": "Restaure le contenu précédent après l’affichage d’une traduction ou un remplacement réussi. Une copie explicite conserve le résultat.",
        "copy_notification": "Notifier après la copie du texte",
        "copy_notification_tooltip": "Après une copie OCR ou le bouton Copier, affiche une confirmation pendant trois secondes en bas à droite de la fenêtre active. En mode ombre, elle apparaît en bas à droite de l’écran. Une traduction sans copie ne la déclenche pas.",
        "copy_notification_preview": "Notifications de copie activées",
        "create_bug_report": "Rapport de bug",
        "bug_report_tooltip": "Crée un ZIP de diagnostic sans presse-papiers, historiques ni texte de document.",
        "export_settings": "Exporter", "import_settings": "Importer",
        "export_settings_tooltip": "Enregistre tous les réglages dans un fichier JSON portable.",
        "import_settings_tooltip": "Charge et applique un JSON de réglages Click'n'Translate.",
        "settings_exported": "Réglages exportés.\n\n{path}",
        "settings_imported": "Les réglages ont été importés et appliqués.",
        "settings_transfer_failed": "Impossible de transférer les réglages.\n\n{error}",
        "settings_file_filter": "Réglages Click'n'Translate (*.json)",
        "ocr_behavior_heading": "Comportement OCR",
        "updates_heading": "Mises à jour",
        "settings_page_main": "Réglages généraux",
        "settings_page_updates": "Traduction et OCR",
        "settings_page_game": "Traduction dynamique",
        "game_settings_heading": "Traduction dynamique",
        "game_intro": 'Sélectionnez du texte. La traduction le recouvre et se met à jour automatiquement. Activez la sortie séparée pour choisir une autre zone.',
        "game_launch": 'Sélectionner le texte',
        "game_languages": "Langues :",
        "game_swap_languages": "Inverser les langues de la traduction dynamique",
        "game_scan_interval": "Intervalle d’analyse :",
        "game_overlay_opacity": "Fond de traduction :",
        "game_pause_inactive": "Pause si l’application liée est inactive",
        "game_pause_inactive_tooltip": "L’OCR s’arrête si la fenêtre active au lancement du mode est réduite ou n’est plus au premier plan. La traduction reprend automatiquement au retour.",
        "game_show_original": "Afficher le texte reconnu avec la traduction",
        "game_workflow_note": 'Sélectionnez du texte. La traduction le recouvre et se met à jour automatiquement. Activez la sortie séparée pour choisir une autre zone.',
        "translation_mode": "Mode de traduction : {mode}",
        "hotkeys": "Configurer les raccourcis",
        "save_and_back": "Enregistrer et revenir",
        "copy_to_clipboard": "Copier dans le presse-papiers",
        "history": "Garder l'historique des traductions",
        "button_hover_tips": "Aide au survol des boutons",
        "replace_select_all": "Tout sélectionner avant remplacement",
        "replace_select_all_hint": "Pour Traduire et remplacer : sélectionne tout le texte du champ actif, puis le traduit et le remplace. Utile dans les chats. Sinon, seule la sélection est remplacée. N’envoie pas le message.",
        "test_ocr": "Tester l'OCR",
        "save": "Enregistrer",
        "back": "Retour",
        "remove_hotkey": "Appuyez sur ESC pour supprimer le raccourci",
        "hotkey_record_prompt": "Appuyez sur un raccourci",
        "hotkey_update_failed": "Impossible d’attribuer ce raccourci.",
        "invalid_hotkey_format": "Utilisez une seule combinaison de touches. Les raccourcis par double appui sont disponibles sous Windows.",
        "history_view": "Voir l'historique des traductions",
        "start_minimized": "Démarrer en mode ombre",
        "copy_history_view": "Afficher l'historique des copies",
        "copy_history": "Enregistrer l'historique des copies",
        "clear_copy_history": "Effacer l'historique des copies",
        "clear_translation_history": "Effacer l'historique des traductions",
        "history_title": "Historique des traductions",
        "copy_history_title": "Historique des copies",
        "history_empty": "L'historique est vide.",
        "history_error": "Erreur de lecture de l'historique.",
        "error_title": "Erreur",
        "clear_translation_history_error": "Impossible d’effacer l’historique des traductions.",
        "clear_copy_history_error": "Impossible d’effacer l’historique des copies.",
        "copy_translated_text": "Copier le texte traduit",
        "freeze_screen_on_ocr": "Figer l’écran pendant l’OCR",
        "fullscreen_translate_hotkey": "Raccourci de traduction plein écran :",
        "fullscreen_from": "De :",
        "fullscreen_to": "Vers :",
        "translate_selection_hotkey": "Raccourci de traduction de sélection :",
        "translator_label": "Traduire :",
        "keep_visible_on_ocr": "Garder la fenêtre visible pendant l’OCR",
        "clear_cache": "Vider le cache",
        "reset": "Réinitialiser",
        "update": "Mettre à jour",
        "translation_history_button": "Historique des traductions",
        "copy_history_button": "Historique des copies",
        "fullscreen_translate_label": "Traduction plein écran :",
        "game_translate_label": "Dynamique :",
        "selection_translate_label": "Traduction de sélection :",
        "toggle_window_hotkey_label": "Afficher / masquer l'application :",
        "result_window_label": "Afficher fenêtre :",
        "result_window_mode_selection": "Texte",
        "result_window_mode_area": "Zone",
        "result_window_mode_main": "Bouton",
        "result_window_modes_header": "Afficher la fenêtre après :",
        "result_window_row_selection": "Traduction du texte sélectionné",
        "result_window_row_area": "Traduction d’une zone de l’écran",
        "result_window_row_main": "Clic sur Traduire",
        "result_window_summary_all": "Toutes",
        "result_window_summary_none": "Jamais",
        "result_window_summary_on": "afficher",
        "result_window_summary_off": "masquer",
        "result_window_summary_count": "{count} sur {total}",
        "result_window_tooltip": "Cochez les actions qui ouvrent la fenêtre de traduction. Les autres copient directement la traduction dans le presse-papiers.",
        "result_window_mode_selection_tooltip": "Afficher la fenêtre après la traduction du texte sélectionné.",
        "result_window_mode_area_tooltip": "Afficher la fenêtre après la traduction d’une zone de l’écran.",
        "result_window_mode_main_tooltip": "Afficher la traduction à côté de la saisie dans la fenêtre principale.",
        "translation_result_font_label": "Texte du résultat :",
        "translation_result_font_sample": "Exemple",
        "translation_result_font_decrease": "Réduire le texte du résultat",
        "translation_result_font_increase": "Agrandir le texte du résultat",
        "translation_result_font_tooltip": "Modifie uniquement le texte source et traduit dans la fenêtre de résultat. Utilisez Échelle pour redimensionner toute l’interface.",
        "translation_result_font_xsmall": "Très petite",
        "translation_result_font_small": "Petite",
        "translation_result_font_medium": "Moyenne",
        "translation_result_font_large": "Grande",
        "translation_result_font_xlarge": "Très grande",
        "replace_selection_translate_label": "Traduire et remplacer la sélection :",
        "replace_selection_unavailable": "Le remplacement automatique est disponible sous Windows et macOS.",
        "selection_quick_translate_enabled": "Traduction rapide du texte sélectionné",
        "selection_quick_translate_tooltip": "Affiche un bouton près du texte sélectionné dans d'autres apps ou traduit immédiatement. Utilise la paire de langues de la traduction par sélection. macOS requiert l'accessibilité ; Linux utilise PRIMARY (limité sous Wayland). En pause pendant l'OCR et la traduction dynamique.",
        "selection_quick_translate_mode_button": "Afficher un bouton après la sélection",
        "selection_quick_translate_mode_automatic": "Traduire immédiatement après la sélection",
        "close_result_window_on_outside_click": "Fermer la fenêtre de traduction en cliquant à l’extérieur",
        "close_result_window_on_outside_click_tooltip": "Ferme la fenêtre de traduction si vous cliquez une autre app ou à l’extérieur, sans le bouton de fermeture.",
        "copy_hotkey_label": "Raccourci de copie :",
        "translate_hotkey_label": "Raccourci de traduction :",
        "remove_local_tesseract": "Supprimer Tesseract local",
        "remove_local_rapidocr": "Supprimer RapidOCR local",
        "remove_local_easyocr": "Supprimer EasyOCR local",
        "remove_local_hymt": "Supprimer Hy-MT local",
        "ocr_language_packs": "Modules linguistiques",
        "manage_ocr_languages": "Gérer les modules OCR et Argos",
        "clearing": "Nettoyage...",
        "cleared": "{size} nettoyé",
        "yes": "Oui",
        "no": "Non",
        "cancel": "Annuler",
        "minimize": "Réduire",
        "close": "Fermer",
        "open": "Ouvrir",
        "install": "Installer",
        "later": "Plus tard",
        "remove": "Supprimer",
        "reset_question": "Voulez-vous vraiment réinitialiser tous les réglages ?",
        "clear_histories_title": "Effacer les historiques ?",
        "clear_histories_question": "Effacer l'historique des traductions et des copies ?",
        "settings_reset_done": "Réglages réinitialisés"
    },
    "zh": {
        "autostart": "随系统启动",
        "update_check_on_launch": "自动检查更新",
        "dim_screen_during_ocr": "选择 OCR 区域时调暗屏幕",
        "ocr_dim_strength_tooltip": "设置 OCR 选择区域外的变暗程度。",
        "restore_clipboard_after_selection": "处理所选文本后恢复剪贴板",
        "restore_clipboard_tooltip": "显示翻译或成功替换后恢复原剪贴板内容；明确的复制操作仍会保留结果。",
        "copy_notification": "复制文本后通知我",
        "copy_notification_tooltip": "通过 OCR 或“复制”按钮复制后，在当前应用窗口右下角显示确认提示三秒。阴影模式下显示在当前屏幕右下角。仅翻译而不复制时不会提示。",
        "copy_notification_preview": "复制通知已开启",
        "create_bug_report": "创建安全错误报告",
        "bug_report_tooltip": "创建不包含剪贴板、历史记录或文档文本的诊断 ZIP。",
        "export_settings": "导出设置", "import_settings": "导入设置",
        "export_settings_tooltip": "将所有应用设置保存为可移植 JSON 文件。",
        "import_settings_tooltip": "加载 Click'n'Translate 设置 JSON 并立即应用。",
        "settings_exported": "设置已导出。\n\n{path}",
        "settings_imported": "设置已导入并应用。",
        "settings_transfer_failed": "无法传输设置。\n\n{error}",
        "settings_file_filter": "Click'n'Translate 设置 (*.json)",
        "ocr_behavior_heading": "OCR 行为",
        "updates_heading": "更新",
        "settings_page_main": "常规设置",
        "settings_page_updates": "翻译与 OCR",
        "settings_page_game": "动态翻译",
        "game_settings_heading": "动态翻译",
        "game_intro": '框选屏幕文字，译文会覆盖原文并自动更新。启用独立输出可选择另一处显示译文。',
        "game_launch": '选择屏幕文字',
        "game_languages": "语言：",
        "game_swap_languages": "交换动态翻译语言",
        "game_scan_interval": "扫描间隔：",
        "game_overlay_opacity": "翻译背景：",
        "game_pause_inactive": "绑定应用未激活时暂停",
        "game_pause_inactive_tooltip": "如果启动模式时的活动窗口被最小化或不再位于前台，OCR 会暂停；返回该窗口后会自动继续翻译。",
        "game_show_original": "同时显示识别文本和译文",
        "game_workflow_note": '框选屏幕文字，译文会覆盖原文并自动更新。启用独立输出可选择另一处显示译文。',
        "translation_mode": "文本翻译模式：{mode}",
        "hotkeys": "配置快捷键",
        "save_and_back": "保存并返回",
        "copy_to_clipboard": "复制到剪贴板",
        "history": "保存翻译历史",
        "button_hover_tips": "按钮悬停提示",
        "replace_select_all": "替换前全选文本",
        "replace_select_all_hint": "使用“翻译并替换”时，先全选当前输入框的文本，再翻译并替换。适合聊天消息。关闭后仅替换选中的部分。不会发送消息。",
        "test_ocr": "测试 OCR",
        "save": "保存",
        "back": "返回",
        "remove_hotkey": "按 ESC 删除快捷键",
        "hotkey_record_prompt": "按下快捷键",
        "hotkey_update_failed": "无法设置此快捷键。",
        "invalid_hotkey_format": "请使用单个组合键。Windows 支持连续按两次同一按键的快捷方式。",
        "history_view": "查看翻译历史",
        "start_minimized": "以阴影模式启动",
        "copy_history_view": "显示复制历史",
        "copy_history": "保存复制历史",
        "clear_copy_history": "清除复制历史",
        "clear_translation_history": "清除翻译历史",
        "history_title": "翻译历史",
        "copy_history_title": "复制历史",
        "history_empty": "历史为空。",
        "history_error": "读取历史时出错。",
        "error_title": "错误",
        "clear_translation_history_error": "无法清除翻译历史。",
        "clear_copy_history_error": "无法清除复制历史。",
        "copy_translated_text": "复制翻译文本",
        "freeze_screen_on_ocr": "OCR 时冻结屏幕",
        "fullscreen_translate_hotkey": "全屏翻译快捷键：",
        "fullscreen_from": "从：",
        "fullscreen_to": "到：",
        "translate_selection_hotkey": "翻译选中文本快捷键：",
        "translator_label": "翻译：",
        "keep_visible_on_ocr": "OCR 时保持窗口可见",
        "clear_cache": "清除缓存",
        "reset": "重置",
        "update": "更新",
        "translation_history_button": "翻译历史",
        "copy_history_button": "复制历史",
        "fullscreen_translate_label": "全屏翻译：",
        "game_translate_label": "动态模式：",
        "selection_translate_label": "选中文本翻译：",
        "toggle_window_hotkey_label": "显示 / 隐藏应用：",
        "result_window_label": "显示窗口：",
        "result_window_mode_selection": "文本",
        "result_window_mode_area": "区域",
        "result_window_mode_main": "按钮",
        "result_window_modes_header": "在以下操作后显示窗口：",
        "result_window_row_selection": "翻译选中的文本",
        "result_window_row_area": "翻译屏幕区域",
        "result_window_row_main": "点击“翻译”按钮",
        "result_window_summary_all": "全部",
        "result_window_summary_none": "从不",
        "result_window_summary_on": "显示",
        "result_window_summary_off": "隐藏",
        "result_window_summary_count": "{count}/{total}",
        "result_window_tooltip": "勾选需要打开翻译窗口的操作。未勾选的操作会直接把译文复制到剪贴板。",
        "result_window_mode_selection_tooltip": "翻译选中文本后显示窗口。",
        "result_window_mode_area_tooltip": "翻译屏幕区域后显示窗口。",
        "result_window_mode_main_tooltip": "在主窗口的输入旁边显示译文。",
        "translation_result_font_label": "结果文字：",
        "translation_result_font_sample": "示例文字",
        "translation_result_font_decrease": "缩小结果文字",
        "translation_result_font_increase": "放大结果文字",
        "translation_result_font_tooltip": "仅更改独立结果窗口中原文和译文的字号。整个界面的大小请通过“缩放”调整。",
        "translation_result_font_xsmall": "极小",
        "translation_result_font_small": "小",
        "translation_result_font_medium": "中",
        "translation_result_font_large": "大",
        "translation_result_font_xlarge": "特大",
        "replace_selection_translate_label": "翻译并替换所选文本：",
        "replace_selection_unavailable": "自动替换支持 Windows 和 macOS。",
        "selection_quick_translate_enabled": "快速翻译选中文本",
        "selection_quick_translate_tooltip": "在其他应用中选中文本后显示翻译按钮，或立即翻译。使用选中文本翻译的语言对。macOS 需要辅助功能；Linux 使用 PRIMARY 选区（部分 Wayland 环境受限）。OCR 和动态翻译期间暂停。",
        "selection_quick_translate_mode_button": "选中后显示按钮",
        "selection_quick_translate_mode_automatic": "选中后立即翻译",
        "close_result_window_on_outside_click": "点击窗口外时关闭翻译窗口",
        "close_result_window_on_outside_click_tooltip": "点击其他应用或翻译窗口外时自动关闭，无需点关闭按钮。",
        "copy_hotkey_label": "复制选区快捷键：",
        "translate_hotkey_label": "翻译快捷键：",
        "remove_local_tesseract": "删除本地 Tesseract",
        "remove_local_rapidocr": "删除本地 RapidOCR",
        "remove_local_easyocr": "删除本地 EasyOCR",
        "remove_local_hymt": "删除本地 Hy-MT",
        "ocr_language_packs": "语言包",
        "manage_ocr_languages": "管理 OCR 和 Argos 语言包",
        "clearing": "正在清除...",
        "cleared": "已清除 {size}",
        "yes": "是",
        "no": "否",
        "cancel": "取消",
        "minimize": "最小化",
        "close": "关闭",
        "open": "打开",
        "install": "安装",
        "later": "稍后",
        "remove": "删除",
        "reset_question": "确定要重置所有设置吗？",
        "clear_histories_title": "清除历史？",
        "clear_histories_question": "清除翻译历史和复制历史吗？",
        "settings_reset_done": "设置已重置"
    },
    'pt': {'autostart': 'Iniciar com o sistema',
     'update_check_on_launch': 'Verificar atualizações automaticamente',
     'dim_screen_during_ocr': 'Escureça a tela ao selecionar uma área de OCR',
     'ocr_dim_strength_tooltip': 'Escolha o quão escura ficará a área fora da seleção de OCR.',
     'restore_clipboard_after_selection': 'Restaurar a área de transferência após ações de texto '
                                          'selecionado',
     'restore_clipboard_tooltip': 'Restaure o que estava na área de transferência após uma tradução de '
                                  'seleção visível ou uma substituição bem-sucedida. As ações de cópia '
                                  'explícitas ainda mantêm o resultado.',
     'copy_notification': 'Avise-me depois que o texto for copiado',
     'copy_notification_tooltip': 'Após copiar pelo OCR ou pelo botão Copiar, mostra uma confirmação por três segundos no canto inferior direito da janela ativa. No modo sombra, aparece no canto inferior direito do monitor. Traduzir sem copiar não a exibe.',
     'copy_notification_preview': 'Notificações de cópia ativadas',
     'create_bug_report': 'Relatar problema',
     'bug_report_tooltip': 'Crie um ZIP de diagnóstico sem conteúdo da área de transferência, '
                           'históricos ou texto de documento.',
     'export_settings': 'Exportar',
     'import_settings': 'Importar',
     'export_settings_tooltip': 'Salve todas as configurações do aplicativo em um arquivo JSON '
                                'portátil.',
     'import_settings_tooltip': "Carregue um JSON de configurações Click'n'Translate e aplique-o "
                                'agora.',
     'settings_exported': 'As configurações foram exportadas.\n\n{path}',
     'settings_imported': 'As configurações foram importadas e aplicadas.',
     'settings_transfer_failed': 'Não foi possível transferir as configurações.\n\n{error}',
     'settings_file_filter': "Configurações Click'n'Translate (*.json)",
     'ocr_behavior_heading': 'Comportamento de OCR',
     'updates_heading': 'Atualizações',
     'settings_page_main': 'Configurações gerais',
     'settings_page_updates': 'Tradução e OCR',
     'settings_page_game': 'Tradução dinâmica',
     'game_settings_heading': 'Tradução dinâmica',
     'game_intro': 'Selecione o texto na tela. A tradução se sobrepõe e é atualizada automaticamente. '
                   'Ative a saída separada para escolher outra área.',
     'game_launch': 'Selecione o texto na tela',
     'game_languages': 'Idiomas:',
     'game_swap_languages': 'Trocar idiomas de tradução dinâmica',
     'game_scan_interval': 'Intervalo de verificação:',
     'game_overlay_opacity': 'Fundo da tradução:',
     'game_pause_inactive': 'Pausar quando o aplicativo de destino estiver inativo',
     'game_pause_inactive_tooltip': 'Pausa o OCR quando a janela ativa no início do modo é minimizada '
                                    'ou não está mais em primeiro plano. A tradução é retomada '
                                    'automaticamente quando você retorna.',
     'game_show_original': 'Mostrar texto reconhecido com a tradução',
     'game_workflow_note': 'Selecione o texto na tela. A tradução se sobrepõe e é atualizada '
                           'automaticamente. Ative a saída separada para escolher outra área.',
     'translation_mode': 'Modo de tradução de texto: {mode}',
     'hotkeys': 'Configurar atalhos',
     'save_and_back': 'Salvar e voltar',
     'copy_to_clipboard': 'Copiar para a área de transferência',
     'history': 'Salvar histórico de tradução',
     'button_hover_tips': 'Dicas ao passar o mouse',
     'replace_select_all': 'Selecione tudo antes de substituir',
     'replace_select_all_hint': 'Para Traduzir e substituir: seleciona todo o texto na entrada ativa '
                                'antes de traduzi-lo e substituí-lo. Útil para mensagens de bate-papo. '
                                'Quando desativado, apenas o texto selecionado é substituído. Não '
                                'envia a mensagem.',
     'test_ocr': 'Teste de tradução de OCR',
     'save': 'Salvar',
     'back': 'Voltar',
     'remove_hotkey': 'Pressione ESC para remover o atalho',
     'hotkey_record_prompt': 'Pressione um atalho',
     'hotkey_update_failed': 'Não foi possível aplicar o atalho.',
     'invalid_hotkey_format': 'Use uma única combinação de teclas. Atalhos de toque duplo estão '
                              'disponíveis em Windows.',
     'history_view': 'Ver histórico de tradução',
     'start_minimized': 'Iniciar no modo sombra',
     'copy_history_view': 'Mostrar histórico de cópias',
     'copy_history': 'Salvar histórico de cópias',
     'clear_copy_history': 'Limpar histórico de cópias',
     'clear_translation_history': 'Limpar histórico de tradução',
     'history_title': 'Histórico de traduções',
     'copy_history_title': 'Histórico de cópias',
     'history_empty': 'O histórico está vazio.',
     'history_error': 'Erro ao ler o histórico.',
     'error_title': 'Erro',
     'clear_translation_history_error': 'Não foi possível limpar o histórico de tradução.',
     'clear_copy_history_error': 'Não foi possível limpar o histórico de cópias.',
     'copy_translated_text': 'Copiar texto traduzido',
     'freeze_screen_on_ocr': 'Congelar tela durante OCR',
     'fullscreen_translate_hotkey': 'Atalho para traduzir tela:',
     'fullscreen_from': 'De:',
     'fullscreen_to': 'Para:',
     'translate_selection_hotkey': 'Atalho para traduzir seleção:',
     'translator_label': 'Traduzir:',
     'keep_visible_on_ocr': 'Mantenha a janela visível durante o OCR',
     'clear_cache': 'Limpar cache',
     'reset': 'Redefinir',
     'update': 'Atualizar',
     'translation_history_button': 'Histórico de traduções',
     'copy_history_button': 'Histórico de cópias',
     'fullscreen_translate_label': 'Tradução em tela cheia:',
     'game_translate_label': 'Dinâmico:',
     'selection_translate_label': 'Traduzir seleção:',
     'toggle_window_hotkey_label': 'Mostrar/ocultar aplicativo:',
     'result_window_label': 'Mostrar janela:',
     'result_window_mode_selection': 'Texto',
     'result_window_mode_area': 'Área',
     'result_window_mode_main': 'Principal',
     'result_window_modes_header': 'Mostrar a janela depois:',
     'result_window_row_selection': 'Traduzindo o texto selecionado',
     'result_window_row_area': 'Traduzindo uma área da tela',
     'result_window_row_main': 'Pressionando Traduzir',
     'result_window_summary_all': 'Todos',
     'result_window_summary_none': 'Nunca',
     'result_window_summary_on': 'mostrado',
     'result_window_summary_off': 'escondido',
     'result_window_summary_count': '{count} de {total}',
     'result_window_tooltip': 'Marque as ações que devem abrir a janela de tradução. As ações '
                              'desmarcadas copiam a tradução diretamente para a área de transferência.',
     'result_window_mode_selection_tooltip': 'Mostrar a janela de resultados após traduzir o texto '
                                             'selecionado.',
     'result_window_mode_area_tooltip': 'Mostrar a janela de resultados após traduzir uma área da '
                                        'tela.',
     'result_window_mode_main_tooltip': 'Mostre a tradução ao lado da entrada na janela principal.',
     'translation_result_font_label': 'Texto do resultado:',
     'translation_result_font_sample': 'Exemplo',
     'translation_result_font_decrease': 'Diminuir o tamanho do texto do resultado',
     'translation_result_font_increase': 'Aumentar o tamanho do texto do resultado',
     'translation_result_font_tooltip': 'Altera apenas o texto original e traduzido na janela de '
                                        'resultado. Use Escala para ajustar toda a interface.',
     'translation_result_font_xsmall': 'Muito pequeno',
     'translation_result_font_small': 'Pequeno',
     'translation_result_font_medium': 'Médio',
     'translation_result_font_large': 'Grande',
     'translation_result_font_xlarge': 'Muito grande',
     'replace_selection_translate_label': 'Traduzir e substituir seleção:',
     'replace_selection_unavailable': 'A substituição automática está disponível no Windows e no '
                                      'macOS.',
     'selection_quick_translate_enabled': 'Tradução rápida para texto selecionado',
     'selection_quick_translate_tooltip': 'Mostrar um botão junto ao texto selecionado em outros '
                                          'aplicativos ou traduzir imediatamente. Usa o par de idiomas '
                                          'do modo Seleção. Exige Acessibilidade no macOS; no Linux '
                                          'usa a seleção PRIMARY, limitada em algumas sessões Wayland. '
                                          'Pausado durante OCR e tradução dinâmica.',
     'selection_quick_translate_mode_button': 'Mostrar um botão após selecionar',
     'selection_quick_translate_mode_automatic': 'Traduzir imediatamente após selecionar',
     'close_result_window_on_outside_click': 'Fechar janela de tradução com clique externo',
     'close_result_window_on_outside_click_tooltip': 'Fecha a janela de tradução quando você clica em '
                                                     'outro aplicativo ou em qualquer lugar fora dele, '
                                                     'portanto você não precisa do botão Fechar.',
     'copy_hotkey_label': 'Atalho para copiar texto:',
     'translate_hotkey_label': 'Atalho para traduzir área:',
     'remove_local_tesseract': 'Remover Tesseractlocal',
     'remove_local_rapidocr': 'Remover RapidOCRlocal',
     'remove_local_easyocr': 'Remover EasyOCRlocal',
     'remove_local_hymt': 'Remover Hy-MTlocal',
     'ocr_language_packs': 'Pacotes de idiomas',
     'manage_ocr_languages': 'Gerenciar pacotes de idiomas OCR e Argos',
     'clearing': 'Limpando...',
     'cleared': '{size} liberados',
     'yes': 'Sim',
     'no': 'Não',
     'cancel': 'Cancelar',
     'minimize': 'Minimizar',
     'close': 'Fechar',
     'open': 'Abrir',
     'install': 'Instalar',
     'later': 'Mais tarde',
     'remove': 'Remover',
     'reset_question': 'Tem certeza de que deseja redefinir todas as configurações?',
     'clear_histories_title': 'Limpar históricos?',
     'clear_histories_question': 'Limpar histórico de tradução e histórico de cópias?',
     'settings_reset_done': 'As configurações foram redefinidas'},
    'it': {'autostart': 'Avvia con il sistema',
     'update_check_on_launch': "Controlla automaticamente gli aggiornamenti",
     'dim_screen_during_ocr': "Oscura lo schermo mentre selezioni un'area OCR",
     'ocr_dim_strength_tooltip': "Scegli quanto scura diventa l'area al di fuori della selezione OCR.",
     'restore_clipboard_after_selection': 'Ripristina gli appunti dopo le azioni del testo selezionato',
     'restore_clipboard_tooltip': 'Ripristina ciò che era negli appunti dopo una traduzione di '
                                  'selezione visibile o una sostituzione riuscita. Le azioni di copia '
                                  'esplicite mantengono comunque il risultato.',
     'copy_notification': 'Avvisami dopo che il testo è stato copiato',
     'copy_notification_tooltip': 'Dopo la copia OCR o il pulsante Copia, mostra una conferma per tre secondi in basso a destra nella finestra attiva. In modalità ombra appare in basso a destra sul monitor. Tradurre senza copiare non la mostra.',
     'copy_notification_preview': 'Notifiche di copia attive',
     'create_bug_report': 'Segnala un problema',
     'bug_report_tooltip': 'Crea uno ZIP diagnostico senza contenuto degli appunti, cronologie o testo '
                           'del documento.',
     'export_settings': 'Esporta',
     'import_settings': 'Importa',
     'export_settings_tooltip': "Salva tutte le impostazioni dell'applicazione in un file JSON "
                                'portatile.',
     'import_settings_tooltip': "Carica un JSON delle impostazioni Click'n'Translate e applicalo ora.",
     'settings_exported': 'Le impostazioni sono state esportate.\n\n{path}',
     'settings_imported': 'Le impostazioni sono state importate e applicate.',
     'settings_transfer_failed': 'Impossibile trasferire le impostazioni.\n\n{error}',
     'settings_file_filter': "Impostazioni Click'n'Translate (*.json)",
     'ocr_behavior_heading': "Comportamento dell'OCR",
     'updates_heading': 'Aggiornamenti',
     'settings_page_main': 'Impostazioni generali',
     'settings_page_updates': 'Traduzione e OCR',
     'settings_page_game': 'Traduzione dinamica',
     'game_settings_heading': 'Traduzione dinamica',
     'game_intro': 'Seleziona il testo sullo schermo. La traduzione si sovrappone e si aggiorna '
                   "automaticamente. Abilita l'output separato per scegliere un'altra area.",
     'game_launch': 'Seleziona il testo sullo schermo',
     'game_languages': 'Lingue:',
     'game_swap_languages': 'Scambia le lingue di traduzione dinamica',
     'game_scan_interval': 'Intervallo di scansione:',
     'game_overlay_opacity': 'Sfondo traduzione:',
     'game_pause_inactive': "Pausa quando l'app di destinazione è inattiva",
     'game_pause_inactive_tooltip': "Mette in pausa l'OCR quando la finestra attiva all'avvio della "
                                    'modalità è ridotta a icona o non è più in primo piano. La '
                                    'traduzione riprende automaticamente al tuo ritorno.',
     'game_show_original': 'Mostra il testo riconosciuto con la traduzione',
     'game_workflow_note': 'Seleziona il testo sullo schermo. La traduzione si sovrappone e si '
                           "aggiorna automaticamente. Abilita l'output separato per scegliere un'altra "
                           'area.',
     'translation_mode': 'Modalità di traduzione del testo: {mode}',
     'hotkeys': 'Configura scorciatoie',
     'save_and_back': 'Salva e torna indietro',
     'copy_to_clipboard': 'Copia negli appunti',
     'history': 'Salva la cronologia delle traduzioni',
     'button_hover_tips': 'Suggerimenti al passaggio del mouse',
     'replace_select_all': 'Seleziona tutto prima di sostituire',
     'replace_select_all_hint': "Per Traduci e sostituisci: seleziona tutto il testo nell'input attivo "
                                'prima di tradurlo e sostituirlo. Utile per i messaggi di chat. Quando '
                                'è disattivato, viene sostituito solo il testo selezionato. Non invia '
                                'il messaggio.',
     'test_ocr': 'Prova la traduzione OCR',
     'save': 'Salva',
     'back': 'Indietro',
     'remove_hotkey': 'Premere ESC per rimuovere la scorciatoia',
     'hotkey_record_prompt': 'Premi una combinazione di tasti',
     'hotkey_update_failed': 'Impossibile impostare la scorciatoia.',
     'invalid_hotkey_format': "Utilizza un'unica combinazione di tasti. Le scorciatoie con doppio "
                              'tocco sono disponibili su Windows.',
     'history_view': 'Visualizza la cronologia delle traduzioni',
     'start_minimized': 'Avvia in modalità ombra',
     'copy_history_view': 'Mostra la cronologia delle copie',
     'copy_history': 'Salva la cronologia delle copie',
     'clear_copy_history': 'Cancella la cronologia delle copie',
     'clear_translation_history': 'Cancella la cronologia delle traduzioni',
     'history_title': 'Cronologia traduzioni',
     'copy_history_title': 'Cronologia copie',
     'history_empty': 'La cronologia è vuota.',
     'history_error': 'Errore durante la lettura della cronologia.',
     'error_title': 'Errore',
     'clear_translation_history_error': 'Impossibile cancellare la cronologia delle traduzioni.',
     'clear_copy_history_error': 'Impossibile cancellare la cronologia delle copie.',
     'copy_translated_text': 'Copia il testo tradotto',
     'freeze_screen_on_ocr': "Blocca lo schermo durante l'OCR",
     'fullscreen_translate_hotkey': 'Scorciatoia traduci schermo:',
     'fullscreen_from': 'Da:',
     'fullscreen_to': 'A:',
     'translate_selection_hotkey': 'Scorciatoia traduci selezione:',
     'translator_label': 'Traduci:',
     'keep_visible_on_ocr': "Mantieni la finestra visibile durante l'OCR",
     'clear_cache': 'Svuota cache',
     'reset': 'Ripristina',
     'update': 'Aggiorna',
     'translation_history_button': 'Cronologia traduzioni',
     'copy_history_button': 'Cronologia copie',
     'fullscreen_translate_label': 'Traduzione a schermo intero:',
     'game_translate_label': 'Dinamico:',
     'selection_translate_label': 'Traduci selezione:',
     'toggle_window_hotkey_label': 'Mostra/nascondi app:',
     'result_window_label': 'Mostra finestra:',
     'result_window_mode_selection': 'Testo',
     'result_window_mode_area': 'Zona',
     'result_window_mode_main': 'Principale',
     'result_window_modes_header': 'Mostra la finestra dopo:',
     'result_window_row_selection': 'Traduzione del testo selezionato',
     'result_window_row_area': "Traduzione di un'area dello schermo",
     'result_window_row_main': 'Premendo Traduci',
     'result_window_summary_all': 'Tutto',
     'result_window_summary_none': 'Mai',
     'result_window_summary_on': 'mostrato',
     'result_window_summary_off': 'nascosto',
     'result_window_summary_count': '{count} di {total}',
     'result_window_tooltip': 'Spunta le azioni che dovrebbero aprire la finestra di traduzione. Le '
                              'azioni deselezionate copiano la traduzione direttamente negli appunti.',
     'result_window_mode_selection_tooltip': 'Mostra la finestra dei risultati dopo aver tradotto il '
                                             'testo selezionato.',
     'result_window_mode_area_tooltip': "Mostra la finestra dei risultati dopo aver tradotto un'area "
                                        'dello schermo.',
     'result_window_mode_main_tooltip': "Mostra la traduzione accanto all'input nella finestra "
                                        'principale.',
     'translation_result_font_label': 'Testo risultato:',
     'translation_result_font_sample': 'Esempio',
     'translation_result_font_decrease': 'Diminuisci la dimensione del testo del risultato',
     'translation_result_font_increase': 'Aumenta la dimensione del testo del risultato',
     'translation_result_font_tooltip': 'Modifica solo il testo originale e tradotto nella finestra '
                                        'del risultato. Usa Scala per ridimensionare l’intera '
                                        'interfaccia.',
     'translation_result_font_xsmall': 'Molto piccolo',
     'translation_result_font_small': 'Piccolo',
     'translation_result_font_medium': 'Medio',
     'translation_result_font_large': 'Grande',
     'translation_result_font_xlarge': 'Molto grande',
     'replace_selection_translate_label': 'Traduci e sostituisci la selezione:',
     'replace_selection_unavailable': 'La sostituzione automatica è disponibile su Windows e macOS.',
     'selection_quick_translate_enabled': 'Traduzione rapida per il testo selezionato',
     'selection_quick_translate_tooltip': 'Mostra un pulsante vicino al testo selezionato in altre app '
                                          'o traduci subito. Usa la coppia di lingue della modalità '
                                          'Selezione. Richiede Accessibilità su macOS; su Linux usa la '
                                          'selezione PRIMARY, limitata in alcune sessioni Wayland. In '
                                          'pausa durante OCR e traduzione dinamica.',
     'selection_quick_translate_mode_button': 'Mostra un pulsante dopo la selezione',
     'selection_quick_translate_mode_automatic': 'Traduci immediatamente dopo la selezione',
     'close_result_window_on_outside_click': 'Chiudi la finestra di traduzione con un clic esterno',
     'close_result_window_on_outside_click_tooltip': 'Chiude la finestra di traduzione quando fai clic '
                                                     "su un'altra app o in qualsiasi punto al di fuori "
                                                     'di essa, quindi non è necessario il pulsante di '
                                                     'chiusura.',
     'copy_hotkey_label': 'Scorciatoia copia testo:',
     'translate_hotkey_label': 'Scorciatoia traduci area:',
     'remove_local_tesseract': 'Rimuovere Tesseractlocale',
     'remove_local_rapidocr': 'Rimuovere RapidOCRlocale',
     'remove_local_easyocr': 'Rimuovere EasyOCRlocale',
     'remove_local_hymt': 'Rimuovere Hy-MTlocale',
     'ocr_language_packs': 'Pacchetti lingua',
     'manage_ocr_languages': 'Gestisci i pacchetti lingua OCR e Argos',
     'clearing': 'Cancellazione...',
     'cleared': 'Liberati {size}',
     'yes': 'Sì',
     'no': 'No',
     'cancel': 'Annulla',
     'minimize': 'Riduci a icona',
     'close': 'Chiudi',
     'open': 'Apri',
     'install': 'Installa',
     'later': 'Più tardi',
     'remove': 'Rimuovi',
     'reset_question': 'Sei sicuro di voler ripristinare tutte le impostazioni?',
     'clear_histories_title': 'Cancellare le cronologie?',
     'clear_histories_question': 'Cancellare la cronologia delle traduzioni e la cronologia delle '
                                 'copie?',
     'settings_reset_done': 'Le impostazioni sono state ripristinate'},

    'ar': {'autostart': 'التشغيل مع النظام',
     'update_check_on_launch': 'التحقق تلقائيًا من التحديثات',
     'dim_screen_during_ocr': 'تعتيم الشاشة أثناء تحديد منطقة OCR',
     'ocr_dim_strength_tooltip': 'اختر شدة تعتيم المنطقة خارج تحديد OCR.',
     'restore_clipboard_after_selection': 'استعادة الحافظة بعد إجراءات النص المحدد',
     'restore_clipboard_tooltip': 'استعد محتوى الحافظة السابق بعد إظهار ترجمة النص المحدد أو استبداله '
                                  'بنجاح. تبقى نتائج إجراءات النسخ الصريحة في الحافظة.',
     'copy_notification': 'إشعاري بعد نسخ النص',
     'copy_notification_tooltip': 'بعد نسخ OCR أو زر النسخ، يظهر تأكيد لثلاث ثوانٍ أسفل يمين نافذة التطبيق النشطة. في وضع الظل يظهر أسفل يمين الشاشة. الترجمة دون نسخ لا تعرض إشعارًا.',
     'copy_notification_preview': 'إشعارات النسخ مفعلة',
     'create_bug_report': 'تقرير مشكلة',
     'bug_report_tooltip': 'إنشاء ملف ZIP تشخيصي دون محتوى الحافظة أو السجلات أو نصوص المستندات.',
     'export_settings': 'تصدير',
     'import_settings': 'استيراد',
     'export_settings_tooltip': 'حفظ جميع إعدادات التطبيق في ملف JSON قابل للنقل.',
     'import_settings_tooltip': "تحميل ملف إعدادات JSON خاص بتطبيق Click'n'Translate وتطبيقه الآن.",
     'settings_exported': 'تم تصدير الإعدادات.\n\n{path}',
     'settings_imported': 'تم استيراد الإعدادات وتطبيقها.',
     'settings_transfer_failed': 'تعذر نقل الإعدادات.\n\n{error}',
     'settings_file_filter': "إعدادات Click'n'Translate \u200f(*.json)",
     'ocr_behavior_heading': 'سلوك التعرف على النص',
     'updates_heading': 'التحديثات',
     'settings_page_main': 'الإعدادات العامة',
     'settings_page_updates': 'الترجمة والتعرف على النص',
     'settings_page_game': 'الترجمة المستمرة',
     'game_settings_heading': 'الترجمة المستمرة',
     'game_intro': 'حدد نصًا على الشاشة. تظهر الترجمة فوقه وتُحدَّث تلقائيًا. فعّل الإخراج المنفصل '
                   'لاختيار منطقة أخرى.',
     'game_launch': 'تحديد نص على الشاشة',
     'game_languages': 'اللغات:',
     'game_swap_languages': 'تبديل لغتي الترجمة المستمرة',
     'game_scan_interval': 'الفاصل بين عمليات الفحص:',
     'game_overlay_opacity': 'خلفية الترجمة:',
     'game_pause_inactive': 'إيقاف مؤقت عندما يكون التطبيق المستهدف غير نشط',
     'game_pause_inactive_tooltip': 'يوقف OCR مؤقتًا عند تصغير النافذة التي كانت نشطة عند بدء الوضع أو '
                                    'نقلها إلى الخلفية. تُستأنف الترجمة تلقائيًا عند العودة.',
     'game_show_original': 'إظهار النص المتعرف عليه مع الترجمة',
     'game_workflow_note': 'حدد نصًا على الشاشة. تظهر الترجمة فوقه وتُحدَّث تلقائيًا. فعّل الإخراج '
                           'المنفصل لاختيار منطقة أخرى.',
     'translation_mode': 'وضع ترجمة النص: {mode}',
     'hotkeys': 'ضبط الاختصارات',
     'save_and_back': 'حفظ ورجوع',
     'copy_to_clipboard': 'نسخ إلى الحافظة',
     'history': 'حفظ سجل الترجمات',
     'button_hover_tips': 'تلميحات عند تمرير المؤشر',
     'replace_select_all': 'تحديد الكل قبل الاستبدال',
     'replace_select_all_hint': 'في وضع الترجمة والاستبدال: يحدد كل النص في حقل الإدخال النشط قبل '
                                'ترجمته واستبداله. مفيد لرسائل المحادثة. عند تعطيله، يُستبدل النص '
                                'المحدد فقط. لا يرسل الرسالة.',
     'test_ocr': 'اختبار ترجمة OCR',
     'save': 'حفظ',
     'back': 'رجوع',
     'remove_hotkey': 'اضغط ESC لإزالة الاختصار',
     'hotkey_record_prompt': 'اضغط اختصار لوحة المفاتيح',
     'hotkey_update_failed': 'تعذّر تعيين هذا الاختصار.',
     'invalid_hotkey_format': 'استخدم مجموعة مفاتيح واحدة. تتوفر اختصارات الضغط المزدوج في Windows.',
     'history_view': 'عرض سجل الترجمات',
     'start_minimized': 'البدء بالوضع المصغر',
     'copy_history_view': 'عرض سجل النسخ',
     'copy_history': 'حفظ سجل النسخ',
     'clear_copy_history': 'مسح سجل النسخ',
     'clear_translation_history': 'مسح سجل الترجمات',
     'history_title': 'سجل الترجمات',
     'copy_history_title': 'سجل النسخ',
     'history_empty': 'السجل فارغ.',
     'history_error': 'خطأ في قراءة السجل.',
     'error_title': 'خطأ',
     'clear_translation_history_error': 'تعذر مسح سجل الترجمات.',
     'clear_copy_history_error': 'تعذر مسح سجل النسخ.',
     'copy_translated_text': 'نسخ النص المترجم',
     'freeze_screen_on_ocr': 'تجميد الشاشة أثناء OCR',
     'fullscreen_translate_hotkey': 'اختصار ترجمة الشاشة كاملة:',
     'fullscreen_from': 'من:',
     'fullscreen_to': 'إلى:',
     'translate_selection_hotkey': 'اختصار ترجمة التحديد:',
     'translator_label': 'ترجمة:',
     'keep_visible_on_ocr': 'إبقاء النافذة ظاهرة أثناء OCR',
     'clear_cache': 'مسح التخزين المؤقت',
     'reset': 'إعادة الضبط',
     'update': 'تحديث',
     'translation_history_button': 'سجل الترجمات',
     'copy_history_button': 'سجل النسخ',
     'fullscreen_translate_label': 'ترجمة الشاشة كاملة:',
     'game_translate_label': 'المستمرة:',
     'selection_translate_label': 'ترجمة التحديد:',
     'toggle_window_hotkey_label': 'إظهار / إخفاء التطبيق:',
     'result_window_label': 'إظهار النافذة:',
     'result_window_mode_selection': 'نص',
     'result_window_mode_area': 'منطقة',
     'result_window_mode_main': 'الرئيسية',
     'result_window_modes_header': 'إظهار النافذة بعد:',
     'result_window_row_selection': 'ترجمة النص المحدد',
     'result_window_row_area': 'ترجمة منطقة من الشاشة',
     'result_window_row_main': 'الضغط على ترجمة',
     'result_window_summary_all': 'الكل',
     'result_window_summary_none': 'أبدًا',
     'result_window_summary_on': 'ظاهرة',
     'result_window_summary_off': 'مخفية',
     'result_window_summary_count': '{count} من {total}',
     'result_window_tooltip': 'حدد الإجراءات التي ينبغي أن تفتح نافذة الترجمة. تنسخ الإجراءات غير '
                              'المحددة الترجمة مباشرةً إلى الحافظة.',
     'result_window_mode_selection_tooltip': 'إظهار نافذة النتيجة بعد ترجمة النص المحدد.',
     'result_window_mode_area_tooltip': 'إظهار نافذة النتيجة بعد ترجمة منطقة من الشاشة.',
     'result_window_mode_main_tooltip': 'إظهار الترجمة بجوار الإدخال في النافذة الرئيسية.',
     'translation_result_font_label': 'نص النتيجة:',
     'translation_result_font_sample': 'نص للمعاينة',
     'translation_result_font_decrease': 'تصغير نص النتيجة',
     'translation_result_font_increase': 'تكبير نص النتيجة',
     'translation_result_font_tooltip': 'يغيّر حجم النص الأصلي والمترجم في نافذة النتيجة المنفصلة فقط. '
                                        'استخدم مقياس الواجهة لتغيير حجم الواجهة كاملة.',
     'translation_result_font_xsmall': 'صغير جدًا',
     'translation_result_font_small': 'صغير',
     'translation_result_font_medium': 'متوسط',
     'translation_result_font_large': 'كبير',
     'translation_result_font_xlarge': 'كبير جدًا',
     'replace_selection_translate_label': 'ترجمة التحديد واستبداله:',
     'replace_selection_unavailable': 'الاستبدال التلقائي متاح في Windows وmacOS.',
     'selection_quick_translate_enabled': 'الترجمة السريعة للنص المحدد',
     'selection_quick_translate_tooltip': 'إظهار زر ترجمة قرب النص المحدد في التطبيقات الأخرى، أو '
                                          'الترجمة فورًا. يستخدم زوج لغات التحديد المضبوط للاختصارات. '
                                          'يتطلب تسهيلات الاستخدام في macOS؛ ويستخدم تحديد PRIMARY في '
                                          'Linux مع قيود في بعض بيئات Wayland. يتوقف مؤقتًا أثناء OCR '
                                          'والترجمة المستمرة.',
     'selection_quick_translate_mode_button': 'إظهار زر بعد التحديد',
     'selection_quick_translate_mode_automatic': 'الترجمة فور التحديد',
     'close_result_window_on_outside_click': 'إغلاق نافذة الترجمة بالنقر خارجها',
     'close_result_window_on_outside_click_tooltip': 'يغلق نافذة الترجمة عند النقر على تطبيق آخر أو في '
                                                     'أي مكان خارجها، فلا تحتاج إلى زر الإغلاق.',
     'copy_hotkey_label': 'اختصار نسخ التحديد:',
     'translate_hotkey_label': 'اختصار الترجمة:',
     'remove_local_tesseract': 'إزالة Tesseract المحلي',
     'remove_local_rapidocr': 'إزالة RapidOCR المحلي',
     'remove_local_easyocr': 'إزالة EasyOCR المحلي',
     'remove_local_hymt': 'إزالة Hy-MT المحلي',
     'ocr_language_packs': 'حزم اللغات',
     'manage_ocr_languages': 'إدارة لغات OCR وحزم Argos',
     'clearing': 'جارٍ المسح...',
     'cleared': 'تم مسح {size}',
     'yes': 'نعم',
     'no': 'لا',
     'cancel': 'إلغاء',
     'minimize': 'تصغير',
     'close': 'إغلاق',
     'open': 'فتح',
     'install': 'تثبيت',
     'later': 'لاحقًا',
     'remove': 'إزالة',
     'reset_question': 'هل تريد بالتأكيد إعادة ضبط جميع الإعدادات؟',
     'clear_histories_title': 'مسح السجلات؟',
     'clear_histories_question': 'هل تريد مسح سجل الترجمات وسجل النسخ؟',
     'settings_reset_done': 'تمت إعادة ضبط الإعدادات'},

    'tr': {'autostart': 'İşletim sistemiyle başlat',
     'update_check_on_launch': 'Güncellemeleri otomatik denetle',
     'dim_screen_during_ocr': 'OCR alanı seçerken ekranı karart',
     'ocr_dim_strength_tooltip': 'OCR seçiminin dışının ne kadar kararacağını seçin.',
     'restore_clipboard_after_selection': 'Seçili metin işlemlerinden sonra panoyu geri yükle',
     'restore_clipboard_tooltip': 'Görünür seçim çevirisi veya başarılı değiştirmeden sonra önceki '
                                  'panoyu geri getirir. Açık kopyalama işlemleri sonucu korur.',
     'copy_notification': 'Metin kopyalanınca bildir',
     'copy_notification_tooltip': 'OCR ile veya Kopyala düğmesiyle kopyalama sonrası etkin pencerenin sağ alt köşesinde üç saniyelik onay gösterir. Gölge modunda monitörün sağ altında görünür. Kopyalamadan çeviri yapmak bildirim göstermez.',
     'copy_notification_preview': 'Kopyalama bildirimleri açık',
     'create_bug_report': 'Hata raporu',
     'bug_report_tooltip': "Pano içeriği, geçmişler ve belge metni olmadan tanılama ZIP'i oluşturur.",
     'export_settings': 'Dışa aktar',
     'import_settings': 'İçe aktar',
     'export_settings_tooltip': 'Tüm uygulama ayarlarını taşınabilir JSON dosyasına kaydeder.',
     'import_settings_tooltip': "Click'n'Translate ayar JSON'unu yükleyip hemen uygular.",
     'settings_exported': 'Ayarlar dışa aktarıldı.\n\n{path}',
     'settings_imported': 'Ayarlar içe aktarıldı ve uygulandı.',
     'settings_transfer_failed': 'Ayarlar aktarılamadı.\n\n{error}',
     'settings_file_filter': "Click'n'Translate ayarları (*.json)",
     'ocr_behavior_heading': 'OCR davranışı',
     'updates_heading': 'Güncellemeler',
     'settings_page_main': 'Genel ayarlar',
     'settings_page_updates': 'Çeviri ve OCR',
     'settings_page_game': 'Dinamik çeviri',
     'game_settings_heading': 'Dinamik çeviri',
     'game_intro': 'Ekrandaki metni seçin. Çeviri üstüne gelir ve otomatik güncellenir. Başka konum '
                   'için ayrı çıktıyı açın.',
     'game_launch': 'Ekrandaki metni seçin',
     'game_languages': 'Diller:',
     'game_swap_languages': 'Dinamik çeviri dillerini değiştir',
     'game_scan_interval': 'Tarama aralığı:',
     'game_overlay_opacity': 'Çeviri arka planı:',
     'game_pause_inactive': 'Hedef uygulama etkin değilken duraklat',
     'game_pause_inactive_tooltip': 'Mod başlarken etkin olan pencere küçültülür veya arka plana '
                                    'geçerse OCR duraklar. Geri dönünce otomatik sürer.',
     'game_show_original': 'Tanınan metni çeviriyle göster',
     'game_workflow_note': 'Ekrandaki metni seçin. Çeviri üstüne gelir ve otomatik güncellenir. Başka '
                           'konum için ayrı çıktıyı açın.',
     'translation_mode': 'Metin çevirisi modu: {mode}',
     'hotkeys': 'Kısayolları ayarla',
     'save_and_back': 'Kaydet ve dön',
     'copy_to_clipboard': 'Panoya kopyala',
     'history': 'Çeviri geçmişini kaydet',
     'button_hover_tips': 'Üzerine gelince ipuçları',
     'replace_select_all': 'Değiştirmeden önce tümünü seç',
     'replace_select_all_hint': 'Çevirip değiştir için: etkin girişteki tüm metni seçip çevirir ve '
                                'değiştirir. Sohbetlerde yararlıdır. Kapalıyken yalnızca seçili metin '
                                'değiştirilir. Mesajı göndermez.',
     'test_ocr': 'OCR çevirisini dene',
     'save': 'Kaydet',
     'back': 'Geri',
     'remove_hotkey': "Kısayolu silmek için ESC'ye basın",
     'hotkey_record_prompt': 'Kısayol tuşlarına basın',
     'hotkey_update_failed': 'Kısayol atanamadı.',
     'invalid_hotkey_format': "Tek bir tuş birleşimi kullanın. Çift basış kısayolları Windows'ta "
                              'kullanılabilir.',
     'history_view': 'Çeviri geçmişini görüntüle',
     'start_minimized': 'Gölge modunda başlat',
     'copy_history_view': 'Kopyalama geçmişini göster',
     'copy_history': 'Kopyalama geçmişini kaydet',
     'clear_copy_history': 'Kopyalama geçmişini temizle',
     'clear_translation_history': 'Çeviri geçmişini temizle',
     'history_title': 'Çeviri geçmişi',
     'copy_history_title': 'Kopyalama geçmişi',
     'history_empty': 'Geçmiş boş.',
     'history_error': 'Geçmiş okunamadı.',
     'error_title': 'Hata',
     'clear_translation_history_error': 'Çeviri geçmişi temizlenemedi.',
     'clear_copy_history_error': 'Kopyalama geçmişi temizlenemedi.',
     'copy_translated_text': 'Çevrilen metni kopyala',
     'freeze_screen_on_ocr': 'OCR sırasında ekranı dondur',
     'fullscreen_translate_hotkey': 'Tam ekran çeviri kısayolu:',
     'fullscreen_from': 'Kaynak:',
     'fullscreen_to': 'Hedef:',
     'translate_selection_hotkey': 'Seçim çevirisi kısayolu:',
     'translator_label': 'Çeviri:',
     'keep_visible_on_ocr': 'OCR sırasında pencereyi göster',
     'clear_cache': 'Önbelleği temizle',
     'reset': 'Sıfırla',
     'update': 'Güncelle',
     'translation_history_button': 'Çeviri geçmişi',
     'copy_history_button': 'Kopyalama geçmişi',
     'fullscreen_translate_label': 'Tam ekran çeviri:',
     'game_translate_label': 'Dinamik:',
     'selection_translate_label': 'Seçim çevirisi:',
     'toggle_window_hotkey_label': 'Göster / gizle:',
     'result_window_label': 'Pencereyi göster:',
     'result_window_mode_selection': 'Metin',
     'result_window_mode_area': 'Alan',
     'result_window_mode_main': 'Ana',
     'result_window_modes_header': 'Şundan sonra pencereyi göster:',
     'result_window_row_selection': 'Seçili metin çevirisi',
     'result_window_row_area': 'Ekran alanı çevirisi',
     'result_window_row_main': "Çevir'e basma",
     'result_window_summary_all': 'Tümü',
     'result_window_summary_none': 'Hiçbir zaman',
     'result_window_summary_on': 'görünür',
     'result_window_summary_off': 'gizli',
     'result_window_summary_count': '{count} / {total}',
     'result_window_tooltip': 'Çeviri penceresini açacak işlemleri işaretleyin. Diğerleri çeviriyi '
                              'doğrudan panoya kopyalar.',
     'result_window_mode_selection_tooltip': 'Seçili metin çevrildikten sonra sonuç penceresini '
                                             'göster.',
     'result_window_mode_area_tooltip': 'Ekran alanı çevrildikten sonra sonuç penceresini göster.',
     'result_window_mode_main_tooltip': 'Çeviriyi ana pencerede girişin yanında göster.',
     'translation_result_font_label': 'Sonuç metni:',
     'translation_result_font_sample': 'Örnek metin',
     'translation_result_font_decrease': 'Sonuç metnini küçült',
     'translation_result_font_increase': 'Sonuç metnini büyüt',
     'translation_result_font_tooltip': 'Yalnızca ayrı sonuç penceresindeki kaynak ve çeviri metnini '
                                        "değiştirir. Tüm arayüz için Ölçek'i kullanın.",
     'translation_result_font_xsmall': 'Çok küçük',
     'translation_result_font_small': 'Küçük',
     'translation_result_font_medium': 'Orta',
     'translation_result_font_large': 'Büyük',
     'translation_result_font_xlarge': 'Çok büyük',
     'replace_selection_translate_label': 'Seçimi çevirip değiştir:',
     'replace_selection_unavailable': "Otomatik değiştirme Windows ve macOS'te kullanılabilir.",
     'selection_quick_translate_enabled': 'Seçili metni hızlı çevir',
     'selection_quick_translate_tooltip': 'Diğer uygulamalarda seçili metnin yanında çeviri düğmesi '
                                          'gösterir veya hemen çevirir. Kısayollardaki Seçim dil '
                                          "çiftini kullanır. macOS'te Erişilebilirlik gerekir; "
                                          "Linux'ta PRIMARY seçimi kullanılır (bazı Wayland "
                                          'kurulumlarında sınırlı). OCR ve dinamik çeviride duraklar.',
     'selection_quick_translate_mode_button': 'Seçimden sonra düğme göster',
     'selection_quick_translate_mode_automatic': 'Seçimden hemen sonra çevir',
     'close_result_window_on_outside_click': 'Dışarı tıklanınca çeviri penceresini kapat',
     'close_result_window_on_outside_click_tooltip': 'Başka uygulamaya veya dışarı tıkladığınızda '
                                                     'çeviri penceresini kapatır; kapatma düğmesi '
                                                     'gerekmez.',
     'copy_hotkey_label': 'Seçimi kopyalama kısayolu:',
     'translate_hotkey_label': 'Çeviri kısayolu:',
     'remove_local_tesseract': "Yerel Tesseract'ı kaldır",
     'remove_local_rapidocr': "Yerel RapidOCR'ı kaldır",
     'remove_local_easyocr': "Yerel EasyOCR'ı kaldır",
     'remove_local_hymt': "Yerel Hy-MT'yi kaldır",
     'ocr_language_packs': 'Dil paketleri',
     'manage_ocr_languages': 'OCR ve Argos dil paketlerini yönet',
     'clearing': 'Temizleniyor...',
     'cleared': '{size} temizlendi',
     'yes': 'Evet',
     'no': 'Hayır',
     'cancel': 'İptal',
     'minimize': 'Simge durumuna küçült',
     'close': 'Kapat',
     'open': 'Aç',
     'install': 'Kur',
     'later': 'Daha sonra',
     'remove': 'Kaldır',
     'reset_question': 'Tüm ayarları sıfırlamak istediğinize emin misiniz?',
     'clear_histories_title': 'Geçmişler temizlensin mi?',
     'clear_histories_question': 'Çeviri ve kopyalama geçmişi temizlensin mi?',
     'settings_reset_done': 'Ayarlar sıfırlandı'},
    'hi': {'autostart': 'सिस्टम के साथ शुरू करें',
     'update_check_on_launch': 'अपडेट अपने आप जाँचें',
     'dim_screen_during_ocr': 'OCR क्षेत्र चुनते समय स्क्रीन मंद करें',
     'ocr_dim_strength_tooltip': 'OCR चयन के बाहर का अँधेरा स्तर चुनें।',
     'restore_clipboard_after_selection': 'चुने टेक्स्ट की क्रिया के बाद क्लिपबोर्ड बहाल करें',
     'restore_clipboard_tooltip': 'दिखने वाले चयन अनुवाद या सफल बदलाव के बाद पुराना क्लिपबोर्ड लौटाएँ। '
                                  'स्पष्ट कॉपी क्रियाएँ परिणाम रखती हैं।',
     'copy_notification': 'टेक्स्ट कॉपी होने पर बताएँ',
     'copy_notification_tooltip': 'OCR या कॉपी बटन से कॉपी करने पर सक्रिय ऐप विंडो के नीचे दाईं ओर तीन सेकंड की पुष्टि दिखती है। छाया मोड में यह मॉनिटर के नीचे दाईं ओर दिखती है। बिना कॉपी किए अनुवाद पर सूचना नहीं आती।',
     'copy_notification_preview': 'कॉपी सूचनाएँ चालू हैं',
     'create_bug_report': 'बग रिपोर्ट',
     'bug_report_tooltip': 'क्लिपबोर्ड, इतिहास या दस्तावेज़ टेक्स्ट के बिना निदान ZIP बनाएँ।',
     'export_settings': 'निर्यात',
     'import_settings': 'आयात',
     'export_settings_tooltip': 'सभी ऐप सेटिंग्स पोर्टेबल JSON फ़ाइल में सहेजें।',
     'import_settings_tooltip': "Click'n'Translate सेटिंग्स JSON लोड करके अभी लागू करें।",
     'settings_exported': 'सेटिंग्स निर्यात हुईं।\n\n{path}',
     'settings_imported': 'सेटिंग्स आयात और लागू हुईं।',
     'settings_transfer_failed': 'सेटिंग्स स्थानांतरित नहीं हो सकीं।\n\n{error}',
     'settings_file_filter': "Click'n'Translate सेटिंग्स (*.json)",
     'ocr_behavior_heading': 'OCR का व्यवहार',
     'updates_heading': 'अपडेट',
     'settings_page_main': 'सामान्य सेटिंग्स',
     'settings_page_updates': 'अनुवाद और OCR',
     'settings_page_game': 'गतिशील अनुवाद',
     'game_settings_heading': 'गतिशील अनुवाद',
     'game_intro': 'स्क्रीन पर टेक्स्ट चुनें। अनुवाद उसे ढककर अपने आप अपडेट होगा। दूसरी जगह के लिए अलग '
                   'परिणाम चालू करें।',
     'game_launch': 'स्क्रीन पर टेक्स्ट चुनें',
     'game_languages': 'भाषाएँ:',
     'game_swap_languages': 'गतिशील अनुवाद की भाषाएँ अदलें',
     'game_scan_interval': 'जाँच अंतराल:',
     'game_overlay_opacity': 'अनुवाद पृष्ठभूमि:',
     'game_pause_inactive': 'लक्ष्य ऐप निष्क्रिय हो तो विराम दें',
     'game_pause_inactive_tooltip': 'मोड शुरू करते समय सक्रिय विंडो छोटी हो या पीछे जाए तो OCR रुकता '
                                    'है। लौटने पर अपने आप जारी होता है।',
     'game_show_original': 'अनुवाद के साथ पहचाना टेक्स्ट दिखाएँ',
     'game_workflow_note': 'स्क्रीन पर टेक्स्ट चुनें। अनुवाद उसे ढककर अपने आप अपडेट होगा। दूसरी जगह के '
                           'लिए अलग परिणाम चालू करें।',
     'translation_mode': 'टेक्स्ट अनुवाद मोड: {mode}',
     'hotkeys': 'शॉर्टकट सेट करें',
     'save_and_back': 'सहेजें और लौटें',
     'copy_to_clipboard': 'क्लिपबोर्ड पर कॉपी करें',
     'history': 'अनुवाद इतिहास सहेजें',
     'button_hover_tips': 'माउस रखने पर संकेत',
     'replace_select_all': 'बदलने से पहले सब चुनें',
     'replace_select_all_hint': 'अनुवाद से बदलें के लिए: सक्रिय बॉक्स का पूरा टेक्स्ट चुनकर अनुवाद और '
                                'बदलाव करता है। चैट में उपयोगी। बंद हो तो सिर्फ़ चुना टेक्स्ट बदलेगा। '
                                'संदेश नहीं भेजता।',
     'test_ocr': 'OCR अनुवाद जाँचें',
     'save': 'सहेजें',
     'back': 'वापस',
     'remove_hotkey': 'शॉर्टकट हटाने के लिए ESC दबाएँ',
     'hotkey_record_prompt': 'शॉर्टकट कुंजियाँ दबाएँ',
     'hotkey_update_failed': 'यह शॉर्टकट सेट नहीं हो सका।',
     'invalid_hotkey_format': 'एक कुंजी जोड़ी इस्तेमाल करें। दो बार दबाने वाले शॉर्टकट Windows पर हैं।',
     'history_view': 'अनुवाद इतिहास देखें',
     'start_minimized': 'छाया मोड में शुरू करें',
     'copy_history_view': 'कॉपी इतिहास दिखाएँ',
     'copy_history': 'कॉपी इतिहास सहेजें',
     'clear_copy_history': 'कॉपी इतिहास साफ़ करें',
     'clear_translation_history': 'अनुवाद इतिहास साफ़ करें',
     'history_title': 'अनुवाद इतिहास',
     'copy_history_title': 'कॉपी इतिहास',
     'history_empty': 'इतिहास खाली है।',
     'history_error': 'इतिहास पढ़ने में त्रुटि।',
     'error_title': 'त्रुटि',
     'clear_translation_history_error': 'अनुवाद इतिहास साफ़ नहीं हुआ।',
     'clear_copy_history_error': 'कॉपी इतिहास साफ़ नहीं हुआ।',
     'copy_translated_text': 'अनुवादित टेक्स्ट कॉपी करें',
     'freeze_screen_on_ocr': 'OCR के दौरान स्क्रीन स्थिर करें',
     'fullscreen_translate_hotkey': 'पूरी स्क्रीन अनुवाद शॉर्टकट:',
     'fullscreen_from': 'से:',
     'fullscreen_to': 'में:',
     'translate_selection_hotkey': 'चयन अनुवाद शॉर्टकट:',
     'translator_label': 'अनुवाद:',
     'keep_visible_on_ocr': 'OCR के दौरान विंडो दिखाएँ',
     'clear_cache': 'कैश साफ़ करें',
     'reset': 'रीसेट',
     'update': 'अपडेट',
     'translation_history_button': 'अनुवाद इतिहास',
     'copy_history_button': 'कॉपी इतिहास',
     'fullscreen_translate_label': 'पूरी स्क्रीन अनुवाद:',
     'game_translate_label': 'गतिशील:',
     'selection_translate_label': 'चयन अनुवाद:',
     'toggle_window_hotkey_label': 'दिखाएँ / छिपाएँ:',
     'result_window_label': 'विंडो दिखाएँ:',
     'result_window_mode_selection': 'टेक्स्ट',
     'result_window_mode_area': 'क्षेत्र',
     'result_window_mode_main': 'मुख्य',
     'result_window_modes_header': 'इसके बाद विंडो दिखाएँ:',
     'result_window_row_selection': 'चुना टेक्स्ट अनुवाद',
     'result_window_row_area': 'स्क्रीन क्षेत्र अनुवाद',
     'result_window_row_main': 'अनुवाद बटन दबाना',
     'result_window_summary_all': 'सभी',
     'result_window_summary_none': 'कभी नहीं',
     'result_window_summary_on': 'दिख रहा है',
     'result_window_summary_off': 'छिपा है',
     'result_window_summary_count': '{total} में से {count}',
     'result_window_tooltip': 'उन क्रियाओं पर टिक करें जिनसे अनुवाद विंडो खुलनी चाहिए। बाकी सीधे '
                              'क्लिपबोर्ड पर कॉपी करती हैं।',
     'result_window_mode_selection_tooltip': 'चुना टेक्स्ट अनुवाद होने पर परिणाम विंडो दिखाएँ।',
     'result_window_mode_area_tooltip': 'स्क्रीन क्षेत्र अनुवाद होने पर परिणाम विंडो दिखाएँ।',
     'result_window_mode_main_tooltip': 'मुख्य विंडो में इनपुट के पास अनुवाद दिखाएँ।',
     'translation_result_font_label': 'परिणाम टेक्स्ट:',
     'translation_result_font_sample': 'उदाहरण टेक्स्ट',
     'translation_result_font_decrease': 'परिणाम टेक्स्ट छोटा करें',
     'translation_result_font_increase': 'परिणाम टेक्स्ट बड़ा करें',
     'translation_result_font_tooltip': 'सिर्फ़ अलग परिणाम विंडो का स्रोत और अनुवाद टेक्स्ट बदलता है। '
                                        'पूरे इंटरफ़ेस के लिए स्केल इस्तेमाल करें।',
     'translation_result_font_xsmall': 'बहुत छोटा',
     'translation_result_font_small': 'छोटा',
     'translation_result_font_medium': 'मध्यम',
     'translation_result_font_large': 'बड़ा',
     'translation_result_font_xlarge': 'बहुत बड़ा',
     'replace_selection_translate_label': 'चयन का अनुवाद और बदलाव:',
     'replace_selection_unavailable': 'अपने आप बदलाव Windows और macOS पर उपलब्ध है।',
     'selection_quick_translate_enabled': 'चुने टेक्स्ट का त्वरित अनुवाद',
     'selection_quick_translate_tooltip': 'दूसरे ऐप में चयन के पास अनुवाद बटन दिखाता है या तुरंत '
                                          'अनुवाद करता है। शॉर्टकट की चयन भाषा जोड़ी लगती है। macOS '
                                          'में सुलभता चाहिए; Linux में PRIMARY चयन है (कुछ Wayland '
                                          'सेटअप पर सीमित)। OCR और गतिशील अनुवाद में रुकता है।',
     'selection_quick_translate_mode_button': 'चयन के बाद बटन दिखाएँ',
     'selection_quick_translate_mode_automatic': 'चयन के तुरंत बाद अनुवाद करें',
     'close_result_window_on_outside_click': 'बाहर क्लिक पर अनुवाद विंडो बंद करें',
     'close_result_window_on_outside_click_tooltip': 'दूसरे ऐप या बाहर क्लिक पर अनुवाद विंडो बंद करता '
                                                     'है, इसलिए बंद करें बटन नहीं चाहिए।',
     'copy_hotkey_label': 'चयन कॉपी शॉर्टकट:',
     'translate_hotkey_label': 'अनुवाद शॉर्टकट:',
     'remove_local_tesseract': 'स्थानीय Tesseract हटाएँ',
     'remove_local_rapidocr': 'स्थानीय RapidOCR हटाएँ',
     'remove_local_easyocr': 'स्थानीय EasyOCR हटाएँ',
     'remove_local_hymt': 'स्थानीय Hy-MT हटाएँ',
     'ocr_language_packs': 'भाषा पैकेज',
     'manage_ocr_languages': 'OCR और Argos भाषा पैकेज सँभालें',
     'clearing': 'साफ़ हो रहा है...',
     'cleared': '{size} साफ़ हुआ',
     'yes': 'हाँ',
     'no': 'नहीं',
     'cancel': 'रद्द करें',
     'minimize': 'छोटा करें',
     'close': 'बंद करें',
     'open': 'खोलें',
     'install': 'इंस्टॉल करें',
     'later': 'बाद में',
     'remove': 'हटाएँ',
     'reset_question': 'सभी सेटिंग्स रीसेट करें?',
     'clear_histories_title': 'इतिहास साफ़ करें?',
     'clear_histories_question': 'अनुवाद और कॉपी इतिहास साफ़ करें?',
     'settings_reset_done': 'सेटिंग्स रीसेट हुईं'},
    'id': {'autostart': 'Mulai bersama OS',
     'update_check_on_launch': 'Periksa pembaruan secara otomatis',
     'dim_screen_during_ocr': 'Redupkan layar saat memilih area OCR',
     'ocr_dim_strength_tooltip': 'Pilih tingkat keredupan di luar area OCR.',
     'restore_clipboard_after_selection': 'Pulihkan papan klip setelah tindakan teks pilihan',
     'restore_clipboard_tooltip': 'Pulihkan isi papan klip setelah terjemahan pilihan terlihat atau '
                                  'penggantian berhasil. Tindakan salin eksplisit tetap mempertahankan '
                                  'hasil.',
     'copy_notification': 'Beri tahu setelah teks disalin',
     'copy_notification_tooltip': 'Setelah menyalin lewat OCR atau tombol Salin, tampilkan konfirmasi selama tiga detik di kanan bawah jendela aktif. Dalam mode bayangan, konfirmasi muncul di kanan bawah monitor. Terjemahan tanpa menyalin tidak memunculkannya.',
     'copy_notification_preview': 'Notifikasi salinan aktif',
     'create_bug_report': 'Laporan bug',
     'bug_report_tooltip': 'Buat ZIP diagnostik tanpa isi papan klip, riwayat, atau teks dokumen.',
     'export_settings': 'Ekspor',
     'import_settings': 'Impor',
     'export_settings_tooltip': 'Simpan semua pengaturan aplikasi ke berkas JSON portabel.',
     'import_settings_tooltip': "Muat JSON pengaturan Click'n'Translate dan terapkan sekarang.",
     'settings_exported': 'Pengaturan diekspor.\n\n{path}',
     'settings_imported': 'Pengaturan diimpor dan diterapkan.',
     'settings_transfer_failed': 'Tidak dapat memindahkan pengaturan.\n\n{error}',
     'settings_file_filter': "Pengaturan Click'n'Translate (*.json)",
     'ocr_behavior_heading': 'Perilaku OCR',
     'updates_heading': 'Pembaruan',
     'settings_page_main': 'Pengaturan umum',
     'settings_page_updates': 'Terjemahan dan OCR',
     'settings_page_game': 'Terjemahan dinamis',
     'game_settings_heading': 'Terjemahan dinamis',
     'game_intro': 'Pilih teks di layar. Terjemahan menimpanya dan diperbarui otomatis. Aktifkan '
                   'keluaran terpisah untuk area lain.',
     'game_launch': 'Pilih teks di layar',
     'game_languages': 'Bahasa:',
     'game_swap_languages': 'Tukar bahasa terjemahan dinamis',
     'game_scan_interval': 'Interval pemindaian:',
     'game_overlay_opacity': 'Latar terjemahan:',
     'game_pause_inactive': 'Jeda saat aplikasi tujuan tidak aktif',
     'game_pause_inactive_tooltip': 'Jeda OCR saat jendela yang aktif ketika mode dimulai diminimalkan '
                                    'atau tidak lagi di depan. Terjemahan dilanjutkan saat Anda '
                                    'kembali.',
     'game_show_original': 'Tampilkan teks dikenali bersama terjemahan',
     'game_workflow_note': 'Pilih teks di layar. Terjemahan menimpanya dan diperbarui otomatis. '
                           'Aktifkan keluaran terpisah untuk area lain.',
     'translation_mode': 'Mode terjemahan teks: {mode}',
     'hotkeys': 'Atur pintasan',
     'save_and_back': 'Simpan dan kembali',
     'copy_to_clipboard': 'Salin ke papan klip',
     'history': 'Simpan riwayat terjemahan',
     'button_hover_tips': 'Petunjuk saat diarahkan',
     'replace_select_all': 'Pilih semua sebelum mengganti',
     'replace_select_all_hint': 'Untuk Terjemahkan dan ganti: memilih semua teks di masukan aktif '
                                'sebelum menerjemahkan dan mengganti. Berguna untuk pesan chat. Jika '
                                'nonaktif, hanya teks pilihan diganti. Tidak mengirim pesan.',
     'test_ocr': 'Uji terjemahan OCR',
     'save': 'Simpan',
     'back': 'Kembali',
     'remove_hotkey': 'Tekan ESC untuk menghapus pintasan',
     'hotkey_record_prompt': 'Tekan kombinasi tombol',
     'hotkey_update_failed': 'Pintasan tidak dapat ditetapkan.',
     'invalid_hotkey_format': 'Gunakan satu kombinasi tombol. Pintasan ketuk dua kali tersedia di '
                              'Windows.',
     'history_view': 'Lihat riwayat terjemahan',
     'start_minimized': 'Mulai dalam mode bayangan',
     'copy_history_view': 'Tampilkan riwayat salinan',
     'copy_history': 'Simpan riwayat salinan',
     'clear_copy_history': 'Hapus riwayat salinan',
     'clear_translation_history': 'Hapus riwayat terjemahan',
     'history_title': 'Riwayat terjemahan',
     'copy_history_title': 'Riwayat salinan',
     'history_empty': 'Riwayat kosong.',
     'history_error': 'Gagal membaca riwayat.',
     'error_title': 'Kesalahan',
     'clear_translation_history_error': 'Tidak dapat menghapus riwayat terjemahan.',
     'clear_copy_history_error': 'Tidak dapat menghapus riwayat salinan.',
     'copy_translated_text': 'Salin teks terjemahan',
     'freeze_screen_on_ocr': 'Bekukan layar saat OCR',
     'fullscreen_translate_hotkey': 'Pintasan terjemahan layar penuh:',
     'fullscreen_from': 'Dari:',
     'fullscreen_to': 'Ke:',
     'translate_selection_hotkey': 'Pintasan terjemahan pilihan:',
     'translator_label': 'Terjemahan:',
     'keep_visible_on_ocr': 'Tetap tampilkan jendela saat OCR',
     'clear_cache': 'Bersihkan cache',
     'reset': 'Reset',
     'update': 'Perbarui',
     'translation_history_button': 'Riwayat terjemahan',
     'copy_history_button': 'Riwayat salinan',
     'fullscreen_translate_label': 'Terjemahan layar penuh:',
     'game_translate_label': 'Dinamis:',
     'selection_translate_label': 'Terjemahan pilihan:',
     'toggle_window_hotkey_label': 'Tampilkan / sembunyikan:',
     'result_window_label': 'Tampilkan jendela:',
     'result_window_mode_selection': 'Teks',
     'result_window_mode_area': 'Area',
     'result_window_mode_main': 'Utama',
     'result_window_modes_header': 'Tampilkan jendela setelah:',
     'result_window_row_selection': 'Menerjemahkan teks pilihan',
     'result_window_row_area': 'Menerjemahkan area layar',
     'result_window_row_main': 'Menekan Terjemahkan',
     'result_window_summary_all': 'Semua',
     'result_window_summary_none': 'Tidak pernah',
     'result_window_summary_on': 'ditampilkan',
     'result_window_summary_off': 'tersembunyi',
     'result_window_summary_count': '{count} dari {total}',
     'result_window_tooltip': 'Centang tindakan yang membuka jendela terjemahan. Tindakan tanpa '
                              'centang menyalin terjemahan langsung ke papan klip.',
     'result_window_mode_selection_tooltip': 'Tampilkan jendela hasil setelah menerjemahkan teks '
                                             'pilihan.',
     'result_window_mode_area_tooltip': 'Tampilkan jendela hasil setelah menerjemahkan area layar.',
     'result_window_mode_main_tooltip': 'Tampilkan terjemahan di sebelah masukan pada jendela utama.',
     'translation_result_font_label': 'Teks hasil:',
     'translation_result_font_sample': 'Contoh teks',
     'translation_result_font_decrease': 'Perkecil teks hasil',
     'translation_result_font_increase': 'Perbesar teks hasil',
     'translation_result_font_tooltip': 'Hanya mengubah teks sumber dan terjemahan di jendela hasil '
                                        'terpisah. Gunakan Skala untuk seluruh antarmuka.',
     'translation_result_font_xsmall': 'Sangat kecil',
     'translation_result_font_small': 'Kecil',
     'translation_result_font_medium': 'Sedang',
     'translation_result_font_large': 'Besar',
     'translation_result_font_xlarge': 'Sangat besar',
     'replace_selection_translate_label': 'Terjemahkan dan ganti pilihan:',
     'replace_selection_unavailable': 'Penggantian otomatis tersedia di Windows dan macOS.',
     'selection_quick_translate_enabled': 'Terjemahan cepat teks pilihan',
     'selection_quick_translate_tooltip': 'Tampilkan tombol dekat teks pilihan di aplikasi lain atau '
                                          'terjemahkan langsung. Memakai pasangan bahasa Pilihan untuk '
                                          'pintasan. Perlu Aksesibilitas di macOS; Linux memakai '
                                          'pilihan PRIMARY (terbatas pada beberapa Wayland). Dijeda '
                                          'selama OCR dan terjemahan dinamis.',
     'selection_quick_translate_mode_button': 'Tampilkan tombol setelah memilih',
     'selection_quick_translate_mode_automatic': 'Terjemahkan langsung setelah memilih',
     'close_result_window_on_outside_click': 'Tutup jendela terjemahan saat klik di luar',
     'close_result_window_on_outside_click_tooltip': 'Tutup jendela terjemahan saat mengklik aplikasi '
                                                     'lain atau di luarnya tanpa tombol tutup.',
     'copy_hotkey_label': 'Pintasan salin pilihan:',
     'translate_hotkey_label': 'Pintasan terjemahan:',
     'remove_local_tesseract': 'Hapus Tesseract lokal',
     'remove_local_rapidocr': 'Hapus RapidOCR lokal',
     'remove_local_easyocr': 'Hapus EasyOCR lokal',
     'remove_local_hymt': 'Hapus Hy-MT lokal',
     'ocr_language_packs': 'Paket bahasa',
     'manage_ocr_languages': 'Kelola paket bahasa OCR dan Argos',
     'clearing': 'Membersihkan...',
     'cleared': '{size} dibersihkan',
     'yes': 'Ya',
     'no': 'Tidak',
     'cancel': 'Batal',
     'minimize': 'Minimalkan',
     'close': 'Tutup',
     'open': 'Buka',
     'install': 'Pasang',
     'later': 'Nanti',
     'remove': 'Hapus',
     'reset_question': 'Yakin ingin mereset semua pengaturan?',
     'clear_histories_title': 'Hapus riwayat?',
     'clear_histories_question': 'Hapus riwayat terjemahan dan salinan?',
     'settings_reset_done': 'Pengaturan direset'},
}

for _locale, _opacity_caption in zip(
        ('en', 'ru', 'es', 'de', 'fr', 'zh', 'pt', 'it', 'ar', 'tr', 'hi', 'id'),
        ('Background opacity:', 'Непрозрачность фона:', 'Opacidad del fondo:',
         'Hintergrunddeckkraft:', 'Opacité du fond :', '背景不透明度：',
         'Opacidade do fundo:', 'Opacità dello sfondo:', 'عتامة الخلفية:',
         'Arka plan opaklığı:', 'पृष्ठभूमि की अपारदर्शिता:', 'Opasitas latar:')):
    SETTINGS_TEXT[_locale]['game_overlay_opacity'] = _opacity_caption
SETTINGS_TEXT['ru']['game_scan_interval'] = 'Интервал проверки:'

# Each row names its actual destination. In the main composer the result is
# inline; calling all three actions "open a window" hid that distinction.
from result_presentation_text import RESULT_PRESENTATION_TEXT
for _locale, _copy in RESULT_PRESENTATION_TEXT.items():
    for _key, _value in _copy.items():
        _setting_key = {
            'label': 'result_window_label', 'header': 'result_window_modes_header',
            'selection': 'result_window_row_selection', 'area': 'result_window_row_area',
            'main': 'result_window_row_main', 'all': 'result_window_summary_all',
            'none': 'result_window_summary_none', 'footer': 'result_window_footer',
            'help': 'result_window_tooltip',
            'tooltip_selection': 'result_window_mode_selection_tooltip',
            'tooltip_area': 'result_window_mode_area_tooltip',
            'tooltip_main': 'result_window_mode_main_tooltip',
        }[_key]
        SETTINGS_TEXT[_locale][_setting_key] = _value

def settings_text(lang, key):
    if key == 'radial_menu_label':
        from radial_text import radial_text
        return radial_text(lang, 'title')
    texts = SETTINGS_TEXT.get(lang, SETTINGS_TEXT["en"])
    from text_direction import ui_directional_text
    return ui_directional_text(texts.get(key, SETTINGS_TEXT["en"].get(key, key)), lang)


for _scale_lang, _scale_labels in {
    'en': ('Interface scale', 'Enlarge text, icons and controls in all app windows. Each window fits the available screen.', 'Decrease scale', 'Increase scale'),
    'ru': ('Масштаб интерфейса', 'Увеличивает текст, иконки и элементы управления во всех окнах приложения. Размер каждого окна ограничен экраном.', 'Уменьшить масштаб', 'Увеличить масштаб'),
    'de': ('Oberflächengröße', 'Vergrößert Text, Symbole und Bedienelemente in allen App-Fenstern. Jedes Fenster passt auf den Bildschirm.', 'Verkleinern', 'Vergrößern'),
    'fr': ('Échelle de l’interface', 'Agrandit le texte, les icônes et les commandes dans toutes les fenêtres. Chaque fenêtre reste adaptée à l’écran.', 'Réduire le zoom', 'Augmenter le zoom'),
    'es': ('Escala de la interfaz', 'Amplía el texto, los iconos y los controles de todas las ventanas. Cada ventana se ajusta a la pantalla.', 'Reducir escala', 'Aumentar escala'),
    'zh': ('界面缩放', '放大所有应用窗口中的文字、图标和控件。每个窗口的大小都会适应屏幕。', '缩小界面', '放大界面'),

    'pt': ('Escala de interface',
     'Amplie texto, ícones e controles em todas as janelas do aplicativo. Cada janela se ajusta à tela '
     'disponível.',
     'Diminuir escala',
     'Aumentar escala'),
    'it': ("Scala dell'interfaccia",
     "Ingrandisci testo, icone e controlli in tutte le finestre dell'app. Ogni finestra si adatta allo "
     'schermo disponibile.',
     'Riduci scala',
     'Aumenta scala'),

    'ar': ('مقياس الواجهة',
     'تكبير النص والأيقونات وعناصر التحكم في جميع نوافذ التطبيق. تتكيف كل نافذة مع الشاشة المتاحة.',
     'تصغير الواجهة',
     'تكبير الواجهة'),

    'tr': ('Arayüz ölçeği',
     'Tüm pencerelerde metin, simge ve kontrolleri büyütür. Her pencere ekrana sığdırılır.',
     'Ölçeği azalt',
     'Ölçeği artır'),
    'hi': ('इंटरफ़ेस स्केल',
     'सभी ऐप विंडो में टेक्स्ट, आइकन और नियंत्रण बड़े करें। हर विंडो उपलब्ध स्क्रीन में फिट होगी।',
     'स्केल घटाएँ',
     'स्केल बढ़ाएँ'),
    'id': ('Skala antarmuka',
     'Perbesar teks, ikon, dan kontrol di semua jendela aplikasi. Setiap jendela disesuaikan dengan '
     'layar.',
     'Kurangi skala',
     'Tambah skala'),
}.items():
    SETTINGS_TEXT[_scale_lang].update(ui_scale=_scale_labels[0], ui_scale_hint=_scale_labels[1],
                                    ui_scale_decrease=_scale_labels[2], ui_scale_increase=_scale_labels[3])


for _scale_lang, (_caption, _hint) in {
    'en': ('Scale:', 'Enter a percentage and press Enter or leave the field. Escape cancels. Arrows change the scale by 1%.'),
    'ru': ('Масштаб:', 'Введите процент и нажмите Enter или выйдите из поля. Escape отменяет ввод. Стрелки меняют масштаб на 1%.'),
    'de': ('Skalierung:', 'Prozentwert eingeben und mit Enter oder Verlassen des Feldes übernehmen. Escape verwirft. Pfeile ändern um 1%.'),
    'fr': ('Échelle :', 'Saisissez un pourcentage, puis Entrée ou quittez le champ. Échap annule. Les flèches changent de 1%.'),
    'es': ('Escala:', 'Introduzca un porcentaje y pulse Intro o salga del campo. Escape cancela. Las flechas cambian un 1%.'),
    'zh': ('缩放：', '输入百分比后按 Enter 或离开输入框生效。Escape 取消。箭头每次调整 1%。'),

    'pt': ('Escala:',
     'Digite uma porcentagem e pressione Enter ou saia do campo. Esc cancela. As setas ajustam a '
     'escala em 1%.'),
    'it': ('Scala:',
     'Inserisci una percentuale e premi Invio o esci dal campo. Esc annulla. Le frecce regolano la '
     'scala dell’1%.'),

    'ar': ('مقياس الواجهة:',
     'أدخل نسبة مئوية واضغط Enter أو غادر الحقل. يلغي Escape التغيير. تغيّر الأسهم المقياس بنسبة 1%.'),

    'tr': ('Ölçek:',
     "Yüzde girip Enter'a basın veya alandan çıkın. Escape iptal eder. Oklar ölçeği %1 değiştirir."),
    'hi': ('स्केल:',
     'प्रतिशत लिखकर Enter दबाएँ या बॉक्स छोड़ें। Escape रद्द करता है। तीर स्केल 1% बदलते हैं।'),
    'id': ('Skala:',
     'Masukkan persentase lalu tekan Enter atau tinggalkan kolom. Escape membatalkan. Panah mengubah '
     'skala sebesar 1%.'),
}.items():
    SETTINGS_TEXT[_scale_lang].update(ui_scale_caption=_caption, ui_scale_edit_hint=_hint)


for _refresh_lang, _refresh_text in {
    'en': 'Some controls could not be refreshed. Reopen settings or restart the application to finish applying them.',
    'ru': 'Не удалось обновить часть элементов интерфейса. Откройте настройки заново или перезапустите приложение, чтобы завершить применение.',
    'es': 'No se pudieron actualizar algunos controles. Vuelve a abrir los ajustes o reinicia la aplicación para terminar de aplicarlos.',
    'de': 'Einige Bedienelemente konnten nicht aktualisiert werden. Öffnen Sie die Einstellungen erneut oder starten Sie die Anwendung neu, um die Änderungen vollständig anzuwenden.',
    'fr': 'Certains contrôles n’ont pas pu être actualisés. Rouvrez les réglages ou redémarrez l’application pour terminer leur application.',
    'zh': '部分控件无法刷新。请重新打开设置或重启应用，以完成设置的应用。',
    'pt': 'Não foi possível atualizar alguns controles. Reabra as configurações ou reinicie o aplicativo para concluir a aplicação das alterações.',
    'it': 'Impossibile aggiornare alcuni controlli. Riapri le impostazioni o riavvia l’applicazione per completare l’applicazione delle modifiche.',
    'ar': 'تعذّر تحديث بعض عناصر الواجهة. أعد فتح الإعدادات أو أعد تشغيل التطبيق لإكمال تطبيقها.',
    'tr': 'Bazı denetimler yenilenemedi. Değişiklikleri uygulamayı tamamlamak için ayarları yeniden açın veya uygulamayı yeniden başlatın.',
    'hi': 'इंटरफ़ेस के कुछ नियंत्रण ताज़ा नहीं हो सके। बदलाव लागू करना पूरा करने के लिए सेटिंग फिर खोलें या ऐप दोबारा शुरू करें।',
    'id': 'Beberapa kontrol tidak dapat diperbarui. Buka kembali pengaturan atau mulai ulang aplikasi untuk menyelesaikan penerapannya.',
}.items():
    SETTINGS_TEXT[_refresh_lang]['settings_refresh_incomplete'] = _refresh_text


def _write_settings_payload(target, payload):
    """Atomic file-only work; payload was snapshotted on the GUI thread."""
    temporary = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', prefix=target.name+'.',
                suffix='.tmp', dir=target.parent, delete=False) as output:
            temporary = Path(output.name)
            json.dump(payload, output, ensure_ascii=False, indent=2, sort_keys=True)
            output.write('\n')
        os.replace(str(temporary), str(target))
        return target
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def _read_settings_payload(path, lang):
    with Path(path).open('rb') as source:
        content = source.read(1024 * 1024 + 1)
    if len(content) > 1024 * 1024:
        messages = {
            'en': 'This settings file is too large. Choose a ClicknTranslate export.',
            'ru': 'Файл настроек слишком большой. Выберите экспорт ClicknTranslate.',
            'es': 'El archivo es demasiado grande. Elige una exportación de ClicknTranslate.',
            'de': 'Die Einstellungsdatei ist zu groß. Wählen Sie einen ClicknTranslate-Export.',
            'fr': 'Ce fichier est trop volumineux. Choisissez un export ClicknTranslate.',
            'zh': '设置文件过大，请选择 ClicknTranslate 导出的文件。',

            'pt': 'Este arquivo de configurações é muito grande. Escolha uma exportação ClicknTranslate.',
            'it': "Questo file delle impostazioni è troppo grande. Scegli un'esportazione ClicknTranslate.",

            'ar': 'ملف الإعدادات كبير جدًا. اختر ملفًا مصدّرًا من ClicknTranslate.',

            'tr': 'Ayar dosyası çok büyük. ClicknTranslate dışa aktarımı seçin.',
            'hi': 'सेटिंग्स फ़ाइल बहुत बड़ी है। ClicknTranslate निर्यात चुनें।',
            'id': 'Berkas pengaturan terlalu besar. Pilih ekspor ClicknTranslate.',
        }
        raise ValueError(messages.get(lang, messages['en']))
    payload = json.loads(content.decode('utf-8-sig'))
    return payload


SETTINGS_EXPORT_FORMAT = "clickntranslate-settings"
SETTINGS_EXPORT_SCHEMA = 1

_HOTKEY_LABELS = {
    "copy_hotkey": "copy_hotkey_label",
    "translate_hotkey": "translate_hotkey_label",
    "fullscreen_translate_hotkey": "fullscreen_translate_label",
    "translate_selection_hotkey": "selection_translate_label",
    "translate_replace_selection_hotkey": "replace_selection_translate_label",
    "toggle_window_hotkey": "toggle_window_hotkey_label",
    "game_translate_hotkey": "game_translate_label",
    "radial_menu_hotkey": "radial_menu_label",
}


def _resolve_import_shortcuts(profile, previous):
    """Reconcile the final set, so a valid two-way exchange is never a conflict."""
    if platform_support.IS_LINUX:
        return ()  # Shortcuts are assigned by the desktop environment.
    from double_tap_hotkeys import canonical_double_tap
    restored = set()
    while True:
        bindings, conflicts = {}, set()
        for key in _HOTKEY_LABELS:
            shortcut = str(profile.get(key) or "").strip()
            if not shortcut:
                continue
            double = canonical_double_tap(shortcut)
            identity = double if double and platform_support.IS_WINDOWS else SettingsWindow._native_hotkey_id(shortcut)
            if identity is None:
                continue
            if identity in bindings:
                conflicts.update((bindings[identity], key))
            bindings[identity] = key
        # Restoring a previous combination may collide with a third edit.
        # Each field is restored at most once, even for an old invalid profile.
        conflicts -= restored
        if not conflicts:
            return tuple(key for key in _HOTKEY_LABELS if key in restored)
        for key in conflicts:
            profile[key] = previous.get(key) or ""
        restored.update(conflicts)


def _shortcut_import_warning(language, keys):
    messages = {
        "en": "Some shortcuts conflict. Kept the previous shortcuts for {actions}.",
        "ru": "Некоторые сочетания клавиш совпали. Сохранены прежние сочетания для действий «{actions}».",
        "es": "Hay atajos en conflicto. Se conservaron los anteriores para {actions}.",
        "de": "Einige Tastenkürzel sind doppelt belegt. Die bisherigen Kürzel bleiben für {actions} erhalten.",
        "fr": "Certains raccourcis sont en conflit. Les raccourcis précédents sont conservés pour {actions}.",
        "zh": "部分快捷键已被占用。以下操作保留原快捷键：{actions}。",
        "pt": "Há atalhos em conflito. Os atalhos anteriores foram mantidos para {actions}.",
        "it": "Alcune scorciatoie sono in conflitto. Sono state mantenute quelle precedenti per {actions}.",
        "ar": "تعارضت بعض الاختصارات. احتفظنا بالاختصارات السابقة للإجراءات التالية: {actions}.",
        "tr": "Bazı kısayollar çakışıyor. Şu işlemler için önceki kısayollar korundu: {actions}.",
        "hi": "कुछ शॉर्टकट एक जैसे हैं। इन कार्रवाइयों के पुराने शॉर्टकट रखे गए हैं: {actions}।",
        "id": "Beberapa pintasan bertentangan. Pintasan sebelumnya dipertahankan untuk {actions}.",
    }
    actions = [settings_text(language, _HOTKEY_LABELS[key]).rstrip(":：") for key in keys]
    return messages.get(language, messages["en"]).format(actions=" · ".join(actions))


def settings_export_payload(config):
    """Return a portable, JSON-only settings document."""
    safe = json.loads(json.dumps(dict(config or {}), ensure_ascii=False))
    def without_secrets(value):
        if isinstance(value, dict):
            return {key: without_secrets(item) for key, item in value.items()
                    if not re.search(r'(?i)(api[_-]?key|auth[_-]?key|password|secret|credential|access[_-]?token|refresh[_-]?token|authorization|(?:^|[_-])token(?:$|[_-]))', key)}
        if isinstance(value, list):
            return [without_secrets(item) for item in value]
        return value
    safe = without_secrets(safe)
    if 'api_providers' in safe:
        from api_providers import clean_profiles
        safe['api_providers'] = clean_profiles(safe['api_providers'])
    return {
        "format": SETTINGS_EXPORT_FORMAT,
        "schema": SETTINGS_EXPORT_SCHEMA,
        "app_version": APP_VERSION,
        "settings": safe,
    }


def _settings_import_error(error, lang):
    """Localize app validation; OS errors remain available as technical details."""
    if isinstance(error,(json.JSONDecodeError,UnicodeError)) or str(error).startswith((
            'The settings file must', 'This is not a Click', 'The settings schema',
            'Unsupported settings schema', 'The export does not', 'The export contains')):
        labels = {
            'en': 'Invalid settings file. Choose a compatible ClicknTranslate JSON export.',
            'ru': 'Неверный файл настроек. Выберите совместимый JSON-экспорт ClicknTranslate.',
            'es': 'Archivo de ajustes no válido. Elige una exportación JSON compatible de ClicknTranslate.',
            'de': 'Ungültige Einstellungsdatei. Einen kompatiblen ClicknTranslate-JSON-Export wählen.',
            'fr': 'Fichier de réglages invalide. Choisissez un export JSON ClicknTranslate compatible.',
            'zh': '设置文件无效。请选择兼容的 ClicknTranslate JSON 导出文件。',
            'pt': 'Arquivo de configurações inválido. Escolha um JSON compatível exportado pelo ClicknTranslate.',
            'it': 'File delle impostazioni non valido. Scegli un’esportazione JSON compatibile di ClicknTranslate.',

            'ar': 'ملف الإعدادات غير صالح. اختر ملف JSON متوافقًا ومصدّرًا من ClicknTranslate.',

            'tr': 'Geçersiz ayar dosyası. Uyumlu bir ClicknTranslate JSON dışa aktarımı seçin.',
            'hi': 'अमान्य सेटिंग्स फ़ाइल। अनुकूल ClicknTranslate JSON निर्यात चुनें।',
            'id': 'Berkas pengaturan tidak valid. Pilih ekspor JSON ClicknTranslate yang kompatibel.',
        }
        return labels.get(lang,labels['en'])
    return str(error)


def _finite_setting(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        # A JSON integer may be too large for a floating point control.
        return False


def validated_import_settings(payload, defaults):
    """Validate an exported document and return known, type-safe settings."""
    if not isinstance(payload, dict):
        raise ValueError("The settings file must contain a JSON object.")
    if payload.get("format") != SETTINGS_EXPORT_FORMAT:
        raise ValueError("This is not a Click'n'Translate settings export.")
    schema = payload.get("schema", 0)
    if isinstance(schema, bool) or (isinstance(schema, float) and not schema.is_integer()):
        raise ValueError("The settings schema is invalid.")
    try:
        schema = int(schema)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("The settings schema is invalid.") from exc
    if schema < 1 or schema > SETTINGS_EXPORT_SCHEMA:
        raise ValueError(f"Unsupported settings schema: {schema}")
    raw = payload.get("settings")
    if not isinstance(raw, dict):
        raise ValueError("The export does not contain a settings object.")

    accepted = {}
    for key, value in raw.items():
        if key not in defaults:
            continue
        default = defaults[key]
        if key == 'api_providers':
            from api_providers import clean_profiles
            accepted[key] = clean_profiles(value)
            continue
        if key in ('last_copy_area', 'last_translate_area'):
            from capture_regions import validated_area
            area = validated_area(value)
            if value is None or area is not None:
                accepted[key] = area
            continue
        if key == 'capture_area_memory_modes':
            from capture_regions import MEMORY_MODES
            if value is None:
                accepted[key] = None
            elif isinstance(value, (list, tuple)) and all(
                    isinstance(mode, str) and mode in MEMORY_MODES for mode in value):
                accepted[key] = [mode for mode in MEMORY_MODES if mode in value]
            continue
        if key == 'desktop_assistant_position':
            if value is None:
                accepted[key] = None
            elif (isinstance(value, dict) and isinstance(value.get('screen', ''), str)
                  and all(_finite_setting(value.get(axis)) for axis in ('x', 'y'))):
                accepted[key] = dict(screen=value.get('screen', '')[:256],
                                     x=max(0., min(1., value['x'])), y=max(0., min(1., value['y'])))
                if value.get('space') == 'screen':
                    accepted[key]['space'] = 'screen'
            continue
        valid = False
        if isinstance(default, bool):
            valid = isinstance(value, bool)
        elif isinstance(default, int) and not isinstance(default, bool):
            valid = isinstance(value, int) and not isinstance(value, bool)
        elif isinstance(default, float):
            valid = _finite_setting(value)
            if valid:
                value = float(value)
        elif isinstance(default, str):
            valid = isinstance(value, str)
        elif isinstance(default, (tuple, list)):
            valid = isinstance(value, (tuple, list))
            if valid:
                value = list(value)
        elif default is None:
            valid = value is None
        if valid:
            accepted[key] = value
    numeric_ranges = {
        "desktop_assistant_size": (60, 180),
        "desktop_assistant_speed": (20, 100),
        "desktop_assistant_opacity": (40, 100),
        "ui_scale_percent": (MIN_SCALE, MAX_SCALE),
        "ocr_dim_strength": (0, 80),
        "game_capture_interval_ms": (450, 10000),
        "game_overlay_opacity": (45, 100),
        "game_text_similarity": (0.50, 1.0),
    }
    for key, (minimum, maximum) in numeric_ranges.items():
        if key in accepted:
            accepted[key] = max(minimum, min(maximum, accepted[key]))
    if not accepted:
        raise ValueError("The export contains no compatible settings.")
    return accepted


HISTORY_RECORD_TEXT = {
    "en": {"original": "Original", "translated": "Translation", "copy": "Copy", "delete": "Delete"},
    "ru": {"original": "Оригинал", "translated": "Перевод", "copy": "Копировать", "delete": "Удалить"},
    "es": {"original": "Original", "translated": "Traducción", "copy": "Copiar", "delete": "Eliminar"},
    "de": {"original": "Original", "translated": "Übersetzung", "copy": "Kopieren", "delete": "Löschen"},
    "fr": {"original": "Original", "translated": "Traduction", "copy": "Copier", "delete": "Supprimer"},
    "zh": {"original": "原文", "translated": "译文", "copy": "复制", "delete": "删除"},

    'pt': {'original': 'Original', 'translated': 'Tradução', 'copy': 'Copiar', 'delete': 'Excluir'},
    'it': {'original': 'Originale', 'translated': 'Traduzione', 'copy': 'Copia', 'delete': 'Elimina'},

    'ar': {'original': 'الأصل', 'translated': 'الترجمة', 'copy': 'نسخ', 'delete': 'حذف'},

    'tr': {'original': 'Özgün metin', 'translated': 'Çeviri', 'copy': 'Kopyala', 'delete': 'Sil'},
    'hi': {'original': 'मूल टेक्स्ट', 'translated': 'अनुवाद', 'copy': 'कॉपी करें', 'delete': 'हटाएँ'},
    'id': {'original': 'Asli', 'translated': 'Terjemahan', 'copy': 'Salin', 'delete': 'Hapus'},
}


def history_record_text(lang, key):
    texts = HISTORY_RECORD_TEXT.get(lang, HISTORY_RECORD_TEXT["en"])
    return texts.get(key, HISTORY_RECORD_TEXT["en"].get(key, key))


UPDATE_TEXT = {
    "en": {
        "store_updates": "Updates for this version are delivered by Microsoft Store. Open the Microsoft Store Library and choose Get updates.",
        "dev_build": 'Auto-update is available in the packaged application. Python source is updated separately.',
        "checking_button": "Checking...", "checking": "Checking updates...", "downloading_word": "Downloading",
        "downloading_button": "Downloading...", "apply_wait": "The update is being applied.\nPlease wait...",
        "apply_close": "The update is already being applied. Closing is disabled right now.\nPlease wait.",
        "canceling_button": "Canceling...", "canceling_clean": "Canceling the update...\nCleaning temporary files, please wait.",
        "canceling_wait": "Canceling the update...\nPlease wait.", "check_failed": "Couldn’t check for updates. Try again later or open GitHub.",
        "parse_failed": "Failed to parse update response.", "check_cancelled": "Update check was canceled.",
        "error_title": "Update error", "unknown_error": "Unknown update error.",
        "up_to_date": "No updates available. Installed version {version}.",
        "no_asset": 'This release has no compatible update package for your installation yet. Try checking again later.',
        "invalid_url": "Invalid update asset URL.", "available_title": "Update available",
        "available_prompt": "New version found: V{latest}\nCurrent version: V{current}\n\nInstall now?",
        "preparing_download": "Preparing download...", "stage_download": "Downloading update package...",
        "stage_checksum": "Downloading checksum...", "stage_verify": "Verifying checksum...", "stage_prepare": "Preparing update...",
        "cancelled": "Update canceled. Temporary files were removed.",
        "install_failed": "Failed to install update:\n{error}",
        "restart_ready": "Update V{version} is ready.\nRestarting the app...", "restarting": "Restarting...",
        "launch_title": "Update available",
        "launch_prompt": "Version V{latest} is out. You have V{current}.",
        "launch_update": "Update now",
        "launch_skip": "Skip this version",
        "launch_later": "Later",
    },
    "ru": {
        "store_updates": "Обновления этой версии устанавливает Microsoft Store. Откройте Библиотеку Microsoft Store и нажмите «Получить обновления».",
        "dev_build": 'Автообновление доступно в собранном приложении. Исходники Python обновляются отдельно.',
        "checking_button": "Проверка...", "checking": "Проверка обновлений...", "downloading_word": "Скачивание",
        "downloading_button": "Скачивание...", "apply_wait": "Обновление уже применяется.\nПожалуйста, подождите...",
        "apply_close": "Обновление уже применяется. Закрытие сейчас недоступно.\nПожалуйста, подождите.",
        "canceling_button": "Отмена...", "canceling_clean": "Отмена обновления...\nУдаляем временные файлы, пожалуйста, подождите.",
        "canceling_wait": "Отмена обновления...\nПожалуйста, подождите.", "check_failed": "Не удалось проверить обновления. Попробуйте позже или откройте GitHub.",
        "parse_failed": "Не удалось обработать ответ от сервера обновлений.", "check_cancelled": "Проверка обновлений отменена.",
        "error_title": "Ошибка обновления", "unknown_error": "Неизвестная ошибка обновления.",
        "up_to_date": "Обновлений нет. Установлена версия {version}.",
        "no_asset": 'В этой версии пока нет подходящего пакета обновления для вашей установки. Повторите проверку позже.',
        "invalid_url": "Некорректный URL файла обновления.", "available_title": "Доступно обновление",
        "available_prompt": "Найдена новая версия: V{latest}\nТекущая версия: V{current}\n\nУстановить сейчас?",
        "preparing_download": "Подготовка загрузки...", "stage_download": "Загрузка файла обновления...",
        "stage_checksum": "Загрузка контрольной суммы...", "stage_verify": "Проверка контрольной суммы...", "stage_prepare": "Подготовка обновления...",
        "cancelled": "Обновление отменено. Временные файлы удалены.",
        "install_failed": "Не удалось установить обновление:\n{error}",
        "restart_ready": "Обновление до V{version} готово.\nПерезапуск приложения...", "restarting": "Перезапуск...",
        "launch_title": "Доступно обновление",
        "launch_prompt": "Вышла версия V{latest}. У вас V{current}.",
        "launch_update": "Обновить",
        "launch_skip": "Пропустить эту версию",
        "launch_later": "Позже",
    },
    "es": {
        "store_updates": "Las actualizaciones de esta versión se instalan desde Microsoft Store. Abre la Biblioteca de Microsoft Store y selecciona Obtener actualizaciones.",
        "dev_build": 'La actualización automática está disponible en la aplicación empaquetada. El código Python se actualiza por separado.',
        "checking_button": "Comprobando...", "checking": "Buscando actualizaciones...", "downloading_word": "Descargando",
        "downloading_button": "Descargando...", "apply_wait": "La actualización se está aplicando.\nEspera...",
        "apply_close": "La actualización ya se está aplicando. No se puede cerrar ahora.\nEspera.",
        "canceling_button": "Cancelando...", "canceling_clean": "Cancelando la actualización...\nEliminando archivos temporales, espera.",
        "canceling_wait": "Cancelando la actualización...\nEspera.", "check_failed": "No se pudieron buscar actualizaciones. Inténtalo más tarde o abre GitHub.",
        "parse_failed": "No se pudo procesar la respuesta del servidor de actualizaciones.", "check_cancelled": "Se canceló la búsqueda de actualizaciones.",
        "error_title": "Error de actualización", "unknown_error": "Error de actualización desconocido.",
        "up_to_date": "No hay actualizaciones disponibles. Tienes instalada la versión {version}.",
        "no_asset": 'Esta versión aún no tiene un paquete de actualización compatible con tu instalación. Vuelve a comprobarlo más tarde.',
        "invalid_url": "La URL del archivo de actualización no es válida.", "available_title": "Actualización disponible",
        "available_prompt": "Nueva versión: V{latest}\nVersión actual: V{current}\n\n¿Instalar ahora?",
        "preparing_download": "Preparando la descarga...", "stage_download": "Descargando el paquete de actualización...",
        "stage_checksum": "Descargando la suma de comprobación...", "stage_verify": "Verificando la suma de comprobación...", "stage_prepare": "Preparando la actualización...",
        "cancelled": "Actualización cancelada. Se eliminaron los archivos temporales.",
        "install_failed": "No se pudo instalar la actualización:\n{error}",
        "restart_ready": "La actualización V{version} está lista.\nReiniciando la aplicación...", "restarting": "Reiniciando...",
        "launch_title": "Actualización disponible",
        "launch_prompt": "Ya está la versión V{latest}. Tienes la V{current}.",
        "launch_update": "Actualizar",
        "launch_skip": "Omitir esta versión",
        "launch_later": "Más tarde",
    },
    "de": {
        "store_updates": "Updates für diese Version werden über den Microsoft Store installiert. Öffne die Bibliothek im Microsoft Store und wähle Updates abrufen.",
        "dev_build": 'Automatische Updates sind in der gepackten Anwendung verfügbar. Python-Quellcode wird separat aktualisiert.',
        "checking_button": "Prüfen...", "checking": "Nach Updates suchen...", "downloading_word": "Herunterladen",
        "downloading_button": "Herunterladen...", "apply_wait": "Das Update wird angewendet.\nBitte warten...",
        "apply_close": "Das Update wird bereits angewendet. Schließen ist momentan nicht möglich.\nBitte warten.",
        "canceling_button": "Abbrechen...", "canceling_clean": "Update wird abgebrochen...\nTemporäre Dateien werden entfernt. Bitte warten.",
        "canceling_wait": "Update wird abgebrochen...\nBitte warten.", "check_failed": "Die Suche nach Updates ist fehlgeschlagen. Versuche es später erneut oder öffne GitHub.",
        "parse_failed": "Die Antwort des Update-Servers konnte nicht verarbeitet werden.", "check_cancelled": "Die Update-Prüfung wurde abgebrochen.",
        "error_title": "Update-Fehler", "unknown_error": "Unbekannter Update-Fehler.",
        "up_to_date": "Keine Updates verfügbar. Installiert ist Version {version}.",
        "no_asset": 'Für diese Version gibt es noch kein passendes Update-Paket für deine Installation. Versuche es später erneut.',
        "invalid_url": "Die URL der Update-Datei ist ungültig.", "available_title": "Update verfügbar",
        "available_prompt": "Neue Version: V{latest}\nAktuelle Version: V{current}\n\nJetzt installieren?",
        "preparing_download": "Download wird vorbereitet...", "stage_download": "Update-Paket wird heruntergeladen...",
        "stage_checksum": "Prüfsumme wird heruntergeladen...", "stage_verify": "Prüfsumme wird geprüft...", "stage_prepare": "Update wird vorbereitet...",
        "cancelled": "Update abgebrochen. Temporäre Dateien wurden entfernt.",
        "install_failed": "Update konnte nicht installiert werden:\n{error}",
        "restart_ready": "Update V{version} ist bereit.\nDie App wird neu gestartet...", "restarting": "Neustart...",
        "launch_title": "Update verfügbar",
        "launch_prompt": "Version V{latest} ist da. Sie haben V{current}.",
        "launch_update": "Jetzt aktualisieren",
        "launch_skip": "Diese Version überspringen",
        "launch_later": "Später",
    },
    "fr": {
        "store_updates": "Les mises à jour de cette version sont installées par le Microsoft Store. Ouvrez la Bibliothèque du Microsoft Store et choisissez Obtenir les mises à jour.",
        "dev_build": 'La mise à jour automatique est disponible dans l’application compilée. Les sources Python se mettent à jour séparément.',
        "checking_button": "Vérification...", "checking": "Recherche de mises à jour...", "downloading_word": "Téléchargement",
        "downloading_button": "Téléchargement...", "apply_wait": "La mise à jour est en cours d’application.\nVeuillez patienter...",
        "apply_close": "La mise à jour est déjà en cours d’application. La fermeture est momentanément impossible.\nVeuillez patienter.",
        "canceling_button": "Annulation...", "canceling_clean": "Annulation de la mise à jour...\nSuppression des fichiers temporaires, veuillez patienter.",
        "canceling_wait": "Annulation de la mise à jour...\nVeuillez patienter.", "check_failed": "Impossible de vérifier les mises à jour. Réessayez plus tard ou ouvrez GitHub.",
        "parse_failed": "Impossible de traiter la réponse du serveur de mises à jour.", "check_cancelled": "La recherche de mises à jour a été annulée.",
        "error_title": "Erreur de mise à jour", "unknown_error": "Erreur de mise à jour inconnue.",
        "up_to_date": "Aucune mise à jour disponible. La version {version} est installée.",
        "no_asset": 'Cette version ne propose pas encore de mise à jour compatible avec votre installation. Réessayez plus tard.',
        "invalid_url": "L’URL du fichier de mise à jour n’est pas valide.", "available_title": "Mise à jour disponible",
        "available_prompt": "Nouvelle version : V{latest}\nVersion actuelle : V{current}\n\nInstaller maintenant ?",
        "preparing_download": "Préparation du téléchargement...", "stage_download": "Téléchargement du paquet de mise à jour...",
        "stage_checksum": "Téléchargement de la somme de contrôle...", "stage_verify": "Vérification de la somme de contrôle...", "stage_prepare": "Préparation de la mise à jour...",
        "cancelled": "Mise à jour annulée. Les fichiers temporaires ont été supprimés.",
        "install_failed": "Impossible d’installer la mise à jour :\n{error}",
        "restart_ready": "La mise à jour V{version} est prête.\nRedémarrage de l’application...", "restarting": "Redémarrage...",
        "launch_title": "Mise à jour disponible",
        "launch_prompt": "La version V{latest} est sortie. Vous avez la V{current}.",
        "launch_update": "Mettre à jour",
        "launch_skip": "Ignorer cette version",
        "launch_later": "Plus tard",
    },
    "zh": {
        "store_updates": "此版本由 Microsoft Store 提供更新。请打开 Microsoft Store 的“库”，然后选择“获取更新”。",
        "dev_build": '自动更新适用于打包后的应用。Python 源代码需要单独更新。',
        "checking_button": "正在检查...", "checking": "正在检查更新...", "downloading_word": "正在下载",
        "downloading_button": "正在下载...", "apply_wait": "正在应用更新。\n请稍候...",
        "apply_close": "更新已在应用中，现在无法关闭。\n请稍候。",
        "canceling_button": "正在取消...", "canceling_clean": "正在取消更新...\n正在清理临时文件，请稍候。",
        "canceling_wait": "正在取消更新...\n请稍候。", "check_failed": "无法检查更新。请稍后重试或打开 GitHub。",
        "parse_failed": "无法处理更新服务器的响应。", "check_cancelled": "已取消更新检查。",
        "error_title": "更新错误", "unknown_error": "未知更新错误。",
        "up_to_date": "暂无可用更新。已安装版本 {version}。",
        "no_asset": '此版本暂时没有适用于当前安装的更新包。请稍后重新检查。',
        "invalid_url": "更新文件 URL 无效。", "available_title": "有可用更新",
        "available_prompt": "发现新版本：V{latest}\n当前版本：V{current}\n\n现在安装吗？",
        "preparing_download": "正在准备下载...", "stage_download": "正在下载更新包...",
        "stage_checksum": "正在下载校验和...", "stage_verify": "正在验证校验和...", "stage_prepare": "正在准备更新...",
        "cancelled": "更新已取消，临时文件已删除。", "install_failed": "无法安装更新：\n{error}",
        "restart_ready": "更新 V{version} 已准备好。\n正在重启应用...", "restarting": "正在重启...",
        "launch_title": "有可用更新",
        "launch_prompt": "V{latest} 已发布，您当前是 V{current}。",
        "launch_update": "立即更新",
        "launch_skip": "跳过此版本",
        "launch_later": "稍后",
    },

    'pt': {'store_updates': 'As atualizações para esta versão são fornecidas pela Microsoft Store. Abra a '
                      'biblioteca da Microsoft Store e escolha Obter atualizações.',
     'dev_build': 'A atualização automática está disponível no aplicativo empacotado. O código Python é atualizado separadamente.',
     'checking_button': 'Verificando...',
     'checking': 'Verificando atualizações...',
     'downloading_word': 'Baixando',
     'downloading_button': 'Baixando...',
     'apply_wait': 'A atualização está sendo aplicada.\nAguarde...',
     'apply_close': 'A atualização já está sendo aplicada. O fechamento está desativado no momento.\n'
                    'Aguarde.',
     'canceling_button': 'Cancelando...',
     'canceling_clean': 'Cancelando a atualização...\nLimpando arquivos temporários, aguarde.',
     'canceling_wait': 'Cancelando a atualização...\nAguarde.',
     'check_failed': 'Não foi possível verificar se há atualizações. Tente mais tarde ou abra o GitHub.',
     'parse_failed': 'Falha ao analisar a resposta de atualização.',
     'check_cancelled': 'A verificação de atualização foi cancelada.',
     'error_title': 'Erro de atualização',
     'unknown_error': 'Erro de atualização desconhecido.',
     'up_to_date': 'Nenhuma atualização disponível. A versão {version} está instalada.',
     'no_asset': 'Esta versão ainda não tem um pacote de atualização compatível com sua instalação. Tente verificar novamente mais tarde.',
     'invalid_url': 'URL de recurso de atualização inválido.',
     'available_title': 'Atualização disponível',
     'available_prompt': 'Nova versão encontrada: V{latest}\n'
                         'Versão atual: V{current}\n'
                         '\n'
                         'Instalar agora?',
     'preparing_download': 'Preparando download...',
     'stage_download': 'Baixando pacote de atualização...',
     'stage_checksum': 'Baixando soma de verificação...',
     'stage_verify': 'Verificando soma de verificação...',
     'stage_prepare': 'Preparando atualização...',
     'cancelled': 'Atualização cancelada. Arquivos temporários foram removidos.',
     'install_failed': 'Falha ao instalar a atualização:\n{error}',
     'restart_ready': 'A atualização V{version} está pronta.\nReiniciando o aplicativo...',
     'restarting': 'Reiniciando...',
     'launch_title': 'Atualização disponível',
     'launch_prompt': 'A versão V{latest} foi lançada. Você tem V{current}.',
     'launch_update': 'Atualizar agora',
     'launch_skip': 'Pular esta versão',
     'launch_later': 'Mais tarde'},
    'it': {'store_updates': 'Gli aggiornamenti per questa versione vengono forniti da Microsoft Store. Apri '
                      'la Libreria di Microsoft Store e scegli Ottieni aggiornamenti.',
     'dev_build': 'L’aggiornamento automatico è disponibile nell’applicazione compilata. Il codice Python viene aggiornato separatamente.',
     'checking_button': 'Controllo...',
     'checking': 'Controllo aggiornamenti...',
     'downloading_word': 'Download in corso',
     'downloading_button': 'Download in corso...',
     'apply_wait': "L'aggiornamento è in fase di applicazione.\nAttendere prego...",
     'apply_close': "L'aggiornamento è già in fase di applicazione. La chiusura è disabilitata in "
                    'questo momento.\n'
                    'Attendere prego.',
     'canceling_button': 'Annullamento...',
     'canceling_clean': "Annullamento dell'aggiornamento in corso...\n"
                        'Pulizia dei file temporanei, attendere.',
     'canceling_wait': 'Annullamento aggiornamento in corso...\nAttendere prego.',
     'check_failed': 'Impossibile verificare gli aggiornamenti. Riprova più tardi o apri GitHub.',
     'parse_failed': "Impossibile analizzare la risposta all'aggiornamento.",
     'check_cancelled': "Il controllo dell'aggiornamento è stato annullato.",
     'error_title': 'Errore di aggiornamento',
     'unknown_error': 'Errore di aggiornamento sconosciuto.',
     'up_to_date': 'Nessun aggiornamento disponibile. È installata la versione {version}.',
     'no_asset': 'Questa versione non dispone ancora di un pacchetto di aggiornamento compatibile con la tua installazione. Riprova più tardi.',
     'invalid_url': 'URL della risorsa di aggiornamento non valido.',
     'available_title': 'Aggiornamento disponibile',
     'available_prompt': 'Nuova versione trovata: V{latest}\n'
                         'Versione corrente: V{current}\n'
                         '\n'
                         'Installare ora?',
     'preparing_download': 'Preparazione download...',
     'stage_download': 'Download del pacchetto di aggiornamento in corso...',
     'stage_checksum': 'Download del checksum in corso...',
     'stage_verify': 'Verifica del checksum...',
     'stage_prepare': 'Preparazione aggiornamento...',
     'cancelled': 'Aggiornamento annullato. I file temporanei sono stati rimossi.',
     'install_failed': "Impossibile installare l'aggiornamento:\n{error}",
     'restart_ready': "L'aggiornamento V{version} è pronto.\nRiavvio dell'app...",
     'restarting': 'Riavvio...',
     'launch_title': 'Aggiornamento disponibile',
     'launch_prompt': 'È uscita la versione V{latest}. Hai V{current}.',
     'launch_update': 'Aggiorna ora',
     'launch_skip': 'Salta questa versione',
     'launch_later': 'Più tardi'},

    'ar': {'store_updates': 'تصل تحديثات هذه النسخة عبر Microsoft Store. افتح مكتبة Microsoft Store واختر '
                      'الحصول على التحديثات.',
     'dev_build': 'التحديث التلقائي متاح في النسخة المجمّعة من التطبيق. تُحدَّث مصادر Python بشكل '
                  'منفصل.',
     'checking_button': 'جارٍ التحقق...',
     'checking': 'جارٍ التحقق من التحديثات...',
     'downloading_word': 'التنزيل',
     'downloading_button': 'جارٍ التنزيل...',
     'apply_wait': 'جارٍ تطبيق التحديث.\nيرجى الانتظار...',
     'apply_close': 'التحديث قيد التطبيق بالفعل. الإغلاق معطّل حاليًا.\nيرجى الانتظار.',
     'canceling_button': 'جارٍ الإلغاء...',
     'canceling_clean': 'جارٍ إلغاء التحديث...\nيرجى الانتظار أثناء تنظيف الملفات المؤقتة.',
     'canceling_wait': 'جارٍ إلغاء التحديث...\nيرجى الانتظار.',
     'check_failed': 'تعذّر البحث عن تحديثات. حاول لاحقًا أو افتح GitHub.',
     'parse_failed': 'تعذر تحليل استجابة التحديث.',
     'check_cancelled': 'أُلغي التحقق من التحديثات.',
     'error_title': 'خطأ في التحديث',
     'unknown_error': 'خطأ غير معروف في التحديث.',
     'up_to_date': 'لا توجد تحديثات متاحة. الإصدار المثبّت هو {version}.',
     'no_asset': 'لا يحتوي هذا الإصدار على حزمة تحديث متوافقة مع نسختك بعد. حاول التحقق لاحقًا.',
     'invalid_url': 'رابط ملف التحديث غير صالح.',
     'available_title': 'يتوفر تحديث',
     'available_prompt': 'عُثر على إصدار جديد: V{latest}\n'
                         'الإصدار الحالي: V{current}\n'
                         '\n'
                         'هل تريد التثبيت الآن؟',
     'preparing_download': 'جارٍ تجهيز التنزيل...',
     'stage_download': 'جارٍ تنزيل حزمة التحديث...',
     'stage_checksum': 'جارٍ تنزيل المجموع الاختباري...',
     'stage_verify': 'جارٍ التحقق من المجموع الاختباري...',
     'stage_prepare': 'جارٍ تجهيز التحديث...',
     'cancelled': 'أُلغي التحديث. حُذفت الملفات المؤقتة.',
     'install_failed': 'تعذر تثبيت التحديث:\n{error}',
     'restart_ready': 'التحديث V{version} جاهز.\nجارٍ إعادة تشغيل التطبيق...',
     'restarting': 'جارٍ إعادة التشغيل...',
     'launch_title': 'يتوفر تحديث',
     'launch_prompt': 'الإصدار V{latest} متاح. لديك V{current}.',
     'launch_update': 'التحديث الآن',
     'launch_skip': 'تخطي هذا الإصدار',
     'launch_later': 'لاحقًا'},

    'tr': {'store_updates': "Bu sürüm Microsoft Store üzerinden güncellenir. Microsoft Store Kitaplığı'nda "
                      "Güncelleştirmeleri al'ı seçin.",
     'dev_build': 'Otomatik güncelleme paketlenmiş uygulamada kullanılabilir. Python kaynak kodu '
                  'ayrıca güncellenir.',
     'checking_button': 'Denetleniyor...',
     'checking': 'Güncellemeler denetleniyor...',
     'downloading_word': 'İndiriliyor',
     'downloading_button': 'İndiriliyor...',
     'apply_wait': 'Güncelleme uygulanıyor.\nLütfen bekleyin...',
     'apply_close': 'Güncelleme zaten uygulanıyor. Şu anda kapatılamaz.\nLütfen bekleyin.',
     'canceling_button': 'İptal ediliyor...',
     'canceling_clean': 'Güncelleme iptal ediliyor...\nGeçici dosyalar temizleniyor, lütfen bekleyin.',
     'canceling_wait': 'Güncelleme iptal ediliyor...\nLütfen bekleyin.',
     'check_failed': 'Güncellemeler denetlenemedi. Daha sonra tekrar deneyin veya GitHub’ı açın.',
     'parse_failed': 'Güncelleme yanıtı çözümlenemedi.',
     'check_cancelled': 'Güncelleme denetimi iptal edildi.',
     'error_title': 'Güncelleme hatası',
     'unknown_error': 'Bilinmeyen güncelleme hatası.',
     'up_to_date': 'Güncelleme yok. Yüklü sürüm {version}.',
     'no_asset': 'Bu sürümde kurulumunuza uygun güncelleme paketi henüz yok. Daha sonra denetleyin.',
     'invalid_url': 'Geçersiz güncelleme dosyası adresi.',
     'available_title': 'Güncelleme mevcut',
     'available_prompt': 'Yeni sürüm: V{latest}\nMevcut sürüm: V{current}\n\nŞimdi kurulsun mu?',
     'preparing_download': 'İndirme hazırlanıyor...',
     'stage_download': 'Güncelleme paketi indiriliyor...',
     'stage_checksum': 'Sağlama toplamı indiriliyor...',
     'stage_verify': 'Sağlama toplamı doğrulanıyor...',
     'stage_prepare': 'Güncelleme hazırlanıyor...',
     'cancelled': 'Güncelleme iptal edildi. Geçici dosyalar silindi.',
     'install_failed': 'Güncelleme kurulamadı:\n{error}',
     'restart_ready': 'V{version} güncellemesi hazır.\nUygulama yeniden başlatılıyor...',
     'restarting': 'Yeniden başlatılıyor...',
     'launch_title': 'Güncelleme mevcut',
     'launch_prompt': 'V{latest} çıktı. Sizde V{current} var.',
     'launch_update': 'Şimdi güncelle',
     'launch_skip': 'Bu sürümü atla',
     'launch_later': 'Daha sonra'},
    'hi': {'store_updates': 'इस संस्करण के अपडेट Microsoft Store से आते हैं। Microsoft Store लाइब्रेरी में '
                      'अपडेट पाएँ चुनें।',
     'dev_build': 'अपने आप अपडेट पैकेज वाले ऐप में है। Python स्रोत अलग अपडेट होता है।',
     'checking_button': 'जाँच हो रही है...',
     'checking': 'अपडेट जाँचे जा रहे हैं...',
     'downloading_word': 'डाउनलोड हो रहा है',
     'downloading_button': 'डाउनलोड हो रहा है...',
     'apply_wait': 'अपडेट लागू हो रहा है।\nप्रतीक्षा करें...',
     'apply_close': 'अपडेट लागू हो रहा है। अभी बंद नहीं कर सकते।\nप्रतीक्षा करें।',
     'canceling_button': 'रद्द हो रहा है...',
     'canceling_clean': 'अपडेट रद्द हो रहा है...\nअस्थायी फ़ाइलें हट रही हैं, प्रतीक्षा करें।',
     'canceling_wait': 'अपडेट रद्द हो रहा है...\nप्रतीक्षा करें।',
     'check_failed': 'अपडेट की जाँच नहीं हो सकी। बाद में फिर कोशिश करें या GitHub खोलें।',
     'parse_failed': 'अपडेट उत्तर पढ़ नहीं सके।',
     'check_cancelled': 'अपडेट जाँच रद्द हुई।',
     'error_title': 'अपडेट त्रुटि',
     'unknown_error': 'अज्ञात अपडेट त्रुटि।',
     'up_to_date': 'कोई अपडेट उपलब्ध नहीं है। संस्करण {version} इंस्टॉल है।',
     'no_asset': 'इस संस्करण में आपके इंस्टॉलेशन के अनुकूल अपडेट पैकेज अभी नहीं है। बाद में जाँचें।',
     'invalid_url': 'अपडेट फ़ाइल का URL अमान्य है।',
     'available_title': 'अपडेट उपलब्ध है',
     'available_prompt': 'नया संस्करण: V{latest}\nमौजूदा संस्करण: V{current}\n\nअभी इंस्टॉल करें?',
     'preparing_download': 'डाउनलोड तैयार हो रहा है...',
     'stage_download': 'अपडेट पैकेज डाउनलोड हो रहा है...',
     'stage_checksum': 'चेकसम डाउनलोड हो रहा है...',
     'stage_verify': 'चेकसम जाँचा जा रहा है...',
     'stage_prepare': 'अपडेट तैयार हो रहा है...',
     'cancelled': 'अपडेट रद्द। अस्थायी फ़ाइलें हट गईं।',
     'install_failed': 'अपडेट इंस्टॉल नहीं हुआ:\n{error}',
     'restart_ready': 'अपडेट V{version} तैयार है।\nऐप फिर शुरू हो रहा है...',
     'restarting': 'फिर शुरू हो रहा है...',
     'launch_title': 'अपडेट उपलब्ध है',
     'launch_prompt': 'V{latest} उपलब्ध है। आपके पास V{current} है।',
     'launch_update': 'अभी अपडेट करें',
     'launch_skip': 'यह संस्करण छोड़ें',
     'launch_later': 'बाद में'},
    'id': {'store_updates': 'Pembaruan versi ini disediakan Microsoft Store. Buka Pustaka Microsoft Store '
                      'dan pilih Dapatkan pembaruan.',
     'dev_build': 'Pembaruan otomatis tersedia pada aplikasi paket. Sumber Python diperbarui terpisah.',
     'checking_button': 'Memeriksa...',
     'checking': 'Memeriksa pembaruan...',
     'downloading_word': 'Mengunduh',
     'downloading_button': 'Mengunduh...',
     'apply_wait': 'Pembaruan sedang diterapkan.\nHarap tunggu...',
     'apply_close': 'Pembaruan sedang diterapkan. Penutupan dinonaktifkan saat ini.\nHarap tunggu.',
     'canceling_button': 'Membatalkan...',
     'canceling_clean': 'Membatalkan pembaruan...\nMembersihkan berkas sementara, harap tunggu.',
     'canceling_wait': 'Membatalkan pembaruan...\nHarap tunggu.',
     'check_failed': 'Tidak dapat memeriksa pembaruan. Coba lagi nanti atau buka GitHub.',
     'parse_failed': 'Gagal membaca respons pembaruan.',
     'check_cancelled': 'Pemeriksaan pembaruan dibatalkan.',
     'error_title': 'Kesalahan pembaruan',
     'unknown_error': 'Kesalahan pembaruan tidak dikenal.',
     'up_to_date': 'Belum ada pembaruan. Versi {version} terpasang.',
     'no_asset': 'Rilis ini belum memiliki paket pembaruan yang cocok. Coba periksa lagi nanti.',
     'invalid_url': 'URL aset pembaruan tidak valid.',
     'available_title': 'Pembaruan tersedia',
     'available_prompt': 'Versi baru: V{latest}\nVersi saat ini: V{current}\n\nPasang sekarang?',
     'preparing_download': 'Menyiapkan unduhan...',
     'stage_download': 'Mengunduh paket pembaruan...',
     'stage_checksum': 'Mengunduh checksum...',
     'stage_verify': 'Memverifikasi checksum...',
     'stage_prepare': 'Menyiapkan pembaruan...',
     'cancelled': 'Pembaruan dibatalkan. Berkas sementara dihapus.',
     'install_failed': 'Gagal memasang pembaruan:\n{error}',
     'restart_ready': 'Pembaruan V{version} siap.\nMemulai ulang aplikasi...',
     'restarting': 'Memulai ulang...',
     'launch_title': 'Pembaruan tersedia',
     'launch_prompt': 'V{latest} tersedia. Anda memakai V{current}.',
     'launch_update': 'Perbarui sekarang',
     'launch_skip': 'Lewati versi ini',
     'launch_later': 'Nanti'},
}


ENGINE_TEXT = {
    "en": {
        "not_found": "{engine} not found", "install": "Install", "cancel": "Cancel", "remove": "Remove",
        "tesseract_prompt": "Tesseract-OCR was not found. Download and install it locally?",
        "linux_tesseract_hint": "Tesseract is not installed. Install it with your package manager:\n\n{command}",
        "manual_hymt_hint": "Automatic Hy-MT installation is available on Windows and macOS.\n\nPut the {model} model and a llama.cpp runner ({runners}) in:\n{directory}",
        "easyocr_prompt": "EasyOCR is not installed locally. Install the neural OCR engine into the app folder?\n\nThis needs internet and about 1 GB of free disk space. The app downloads its own private installer runtime; you do not need to install Python. Language models are downloaded on first recognition. Packages will be saved to ocr\\easyocr.",
        "rapidocr_prompt": 'Install RapidOCR and PP-OCRv5 models in the app folder? Internet is required for installation. Python does not need to be installed separately.',
        "hymt_prompt": "The local Hy-MT model is not installed. Download and install the offline translation package?\n\nAbout 1.2 GB will be downloaded: the Hy-MT model and local llama.cpp runtime.",
        "preparing": "Preparing {engine} install...", "downloading_packages": "Downloading and installing {engine} packages...",
        "downloading_engine": "Downloading {engine}...", "extracting_engine": "Extracting {engine}...",
        "downloading_language": "Downloading language data {name}...", "applying": "Applying install...", "done": "Done",
        "canceling": "Canceling install...", "ready": "{engine} is installed and ready.",
        "hymt_ready": "Hy-MT is installed and ready for offline translation.", "error_title": "{engine} error",
        "install_failed": "Failed to install {engine}:\n{error}", "cancelled_title": "Cancelled",
        "install_cancelled": "{engine} installation canceled. Temporary files were removed.",
        "remove_title": "Remove {engine}", "remove_ocr_prompt": "Remove the local {engine} engine from the app folder?",
        "remove_hymt_prompt": "Remove the local Hy-MT model and runtime from the app folder?", "removed": "Local {engine} was removed.",
        "remove_failed": "Failed to remove {engine}:\n{error}", "hymt_runtime": "Downloading Hy-MT runtime...",
        "hymt_extract": "Extracting Hy-MT runtime...", "hymt_model": "Downloading Hy-MT model...", "hymt_license": "Saving Hy-MT license...",
    },
    "ru": {
        "not_found": "{engine} не найден", "install": "Установить", "cancel": "Отмена", "remove": "Удалить",
        "tesseract_prompt": "Tesseract-OCR не найден. Скачать и установить локально?",
        "linux_tesseract_hint": "Tesseract не найден. Установите его через пакетный менеджер:\n\n{command}",
        "manual_hymt_hint": "Автоматическая установка Hy-MT доступна в Windows и macOS.\n\nПоложите модель {model} и исполняемый файл llama.cpp ({runners}) в папку:\n{directory}",
        "easyocr_prompt": "EasyOCR не установлен локально. Установить нейросетевой OCR в папку программы?\n\nПонадобится интернет и около 1 ГБ свободного места. Программа сама загрузит изолированную среду установки — отдельно ставить Python не нужно. Языковые модели загрузятся при первом распознавании. Пакеты будут сохранены в ocr\\easyocr.",
        "rapidocr_prompt": 'Установить RapidOCR и модели PP-OCRv5 в папку программы? Для установки потребуется интернет. Отдельно устанавливать Python не нужно.',
        "hymt_prompt": "Локальная модель Hy-MT не установлена. Скачать и установить офлайн-пакет перевода?\n\nБудет скачано около 1,2 ГБ: модель Hy-MT и локальный runtime llama.cpp.",
        "preparing": "Подготовка установки {engine}...", "downloading_packages": "Загрузка и установка пакетов {engine}...",
        "downloading_engine": "Загрузка {engine}...", "extracting_engine": "Распаковка {engine}...",
        "downloading_language": "Загрузка языковой модели {name}...", "applying": "Применение установки...", "done": "Готово",
        "canceling": "Отмена установки...", "ready": "{engine} установлен и готов к работе.",
        "hymt_ready": "Hy-MT установлен и готов к офлайн-переводу.", "error_title": "Ошибка {engine}",
        "install_failed": "Не удалось установить {engine}:\n{error}", "cancelled_title": "Отмена",
        "install_cancelled": "Установка {engine} отменена. Временные файлы удалены.",
        "remove_title": "Удалить {engine}", "remove_ocr_prompt": "Удалить локальный движок {engine} из папки программы?",
        "remove_hymt_prompt": "Удалить локальную модель Hy-MT и runtime из папки программы?", "removed": "Локальный {engine} удалён.",
        "remove_failed": "Не удалось удалить {engine}:\n{error}", "hymt_runtime": "Загрузка runtime Hy-MT...",
        "hymt_extract": "Распаковка runtime Hy-MT...", "hymt_model": "Загрузка модели Hy-MT...", "hymt_license": "Сохранение лицензии Hy-MT...",
    },
    "es": {
        "not_found": "No se encontró {engine}", "install": "Instalar", "cancel": "Cancelar", "remove": "Eliminar",
        "tesseract_prompt": "No se encontró Tesseract-OCR. ¿Descargarlo e instalarlo localmente?",
        "linux_tesseract_hint": "Tesseract no está instalado. Instálalo con el gestor de paquetes:\n\n{command}",
        "manual_hymt_hint": "La instalación automática de Hy-MT está disponible en Windows y macOS.\n\nColoca el modelo {model} y un ejecutable de llama.cpp ({runners}) en:\n{directory}",
        "easyocr_prompt": "EasyOCR no está instalado localmente. ¿Instalar el motor OCR neuronal en la carpeta de la aplicación?\n\nSe necesita internet y aproximadamente 1 GB de espacio libre. La aplicación descarga su propio entorno de instalación; no necesitas instalar Python. Los modelos de idioma se descargan durante el primer reconocimiento. Los paquetes se guardarán en ocr\\easyocr.",
        "rapidocr_prompt": '¿Instalar RapidOCR y los modelos PP-OCRv5 en la carpeta de la aplicación? La instalación requiere internet. No es necesario instalar Python por separado.',
        "hymt_prompt": "El modelo local Hy-MT no está instalado. ¿Descargar e instalar el paquete de traducción sin conexión?\n\nSe descargarán aproximadamente 1,2 GB: el modelo Hy-MT y el runtime local de llama.cpp.",
        "preparing": "Preparando la instalación de {engine}...", "downloading_packages": "Descargando e instalando paquetes de {engine}...",
        "downloading_engine": "Descargando {engine}...", "extracting_engine": "Extrayendo {engine}...",
        "downloading_language": "Descargando datos del idioma {name}...", "applying": "Aplicando la instalación...", "done": "Listo",
        "canceling": "Cancelando la instalación...", "ready": "{engine} está instalado y listo.",
        "hymt_ready": "Hy-MT está instalado y listo para traducir sin conexión.", "error_title": "Error de {engine}",
        "install_failed": "No se pudo instalar {engine}:\n{error}", "cancelled_title": "Cancelado",
        "install_cancelled": "Se canceló la instalación de {engine}. Se eliminaron los archivos temporales.",
        "remove_title": "Eliminar {engine}", "remove_ocr_prompt": "¿Eliminar el motor local {engine} de la carpeta de la aplicación?",
        "remove_hymt_prompt": "¿Eliminar el modelo local Hy-MT y el runtime de la carpeta de la aplicación?", "removed": "Se eliminó {engine} local.",
        "remove_failed": "No se pudo eliminar {engine}:\n{error}", "hymt_runtime": "Descargando el runtime de Hy-MT...",
        "hymt_extract": "Extrayendo el runtime de Hy-MT...", "hymt_model": "Descargando el modelo Hy-MT...", "hymt_license": "Guardando la licencia de Hy-MT...",
    },
    "de": {
        "not_found": "{engine} nicht gefunden", "install": "Installieren", "cancel": "Abbrechen", "remove": "Entfernen",
        "tesseract_prompt": "Tesseract-OCR wurde nicht gefunden. Lokal herunterladen und installieren?",
        "linux_tesseract_hint": "Tesseract ist nicht installiert. Installieren Sie es mit Ihrer Paketverwaltung:\n\n{command}",
        "manual_hymt_hint": "Die automatische Installation von Hy-MT ist unter Windows und macOS verfügbar.\n\nLegen Sie das Modell {model} und eine ausführbare llama.cpp-Datei ({runners}) in diesem Ordner ab:\n{directory}",
        "easyocr_prompt": "EasyOCR ist nicht lokal installiert. Die neuronale OCR-Engine im App-Ordner installieren?\n\nDafür werden Internet und etwa 1 GB freier Speicherplatz benötigt. Die App lädt eine eigene isolierte Installationsumgebung; Python muss nicht separat installiert werden. Sprachmodelle werden bei der ersten Erkennung geladen. Die Pakete werden unter ocr\\easyocr gespeichert.",
        "rapidocr_prompt": 'RapidOCR und PP-OCRv5-Modelle im App-Ordner installieren? Die Installation benötigt Internet. Python muss nicht separat installiert werden.',
        "hymt_prompt": "Das lokale Hy-MT-Modell ist nicht installiert. Das Offline-Übersetzungspaket herunterladen und installieren?\n\nEtwa 1,2 GB werden geladen: das Hy-MT-Modell und die lokale llama.cpp-Laufzeit.",
        "preparing": "Installation von {engine} wird vorbereitet...", "downloading_packages": "Pakete für {engine} werden heruntergeladen und installiert...",
        "downloading_engine": "{engine} wird heruntergeladen...", "extracting_engine": "{engine} wird entpackt...",
        "downloading_language": "Sprachdaten {name} werden heruntergeladen...", "applying": "Installation wird angewendet...", "done": "Fertig",
        "canceling": "Installation wird abgebrochen...", "ready": "{engine} ist installiert und bereit.",
        "hymt_ready": "Hy-MT ist installiert und für Offline-Übersetzungen bereit.", "error_title": "{engine}-Fehler",
        "install_failed": "{engine} konnte nicht installiert werden:\n{error}", "cancelled_title": "Abgebrochen",
        "install_cancelled": "Die Installation von {engine} wurde abgebrochen. Temporäre Dateien wurden entfernt.",
        "remove_title": "{engine} entfernen", "remove_ocr_prompt": "Die lokale {engine}-Engine aus dem App-Ordner entfernen?",
        "remove_hymt_prompt": "Das lokale Hy-MT-Modell und die Laufzeit aus dem App-Ordner entfernen?", "removed": "Das lokale {engine} wurde entfernt.",
        "remove_failed": "{engine} konnte nicht entfernt werden:\n{error}", "hymt_runtime": "Hy-MT-Laufzeit wird heruntergeladen...",
        "hymt_extract": "Hy-MT-Laufzeit wird entpackt...", "hymt_model": "Hy-MT-Modell wird heruntergeladen...", "hymt_license": "Hy-MT-Lizenz wird gespeichert...",
    },
    "fr": {
        "not_found": "{engine} introuvable", "install": "Installer", "cancel": "Annuler", "remove": "Supprimer",
        "tesseract_prompt": "Tesseract-OCR est introuvable. Le télécharger et l’installer localement ?",
        "linux_tesseract_hint": "Tesseract n’est pas installé. Installez-le avec votre gestionnaire de paquets :\n\n{command}",
        "manual_hymt_hint": "L’installation automatique de Hy-MT est disponible sous Windows et macOS.\n\nPlacez le modèle {model} et un exécutable llama.cpp ({runners}) dans ce dossier :\n{directory}",
        "easyocr_prompt": "EasyOCR n’est pas installé localement. Installer le moteur OCR neuronal dans le dossier de l’application ?\n\nUne connexion Internet et environ 1 Go d’espace libre sont nécessaires. L’application télécharge son propre environnement d’installation isolé ; vous n’avez pas besoin d’installer Python. Les modèles de langue sont téléchargés lors de la première reconnaissance. Les paquets seront enregistrés dans ocr\\easyocr.",
        "rapidocr_prompt": 'Installer RapidOCR et les modèles PP-OCRv5 dans le dossier de l’application ? L’installation nécessite Internet. Il n’est pas nécessaire d’installer Python séparément.',
        "hymt_prompt": "Le modèle Hy-MT local n’est pas installé. Télécharger et installer le paquet de traduction hors ligne ?\n\nEnviron 1,2 Go seront téléchargés : le modèle Hy-MT et le runtime local llama.cpp.",
        "preparing": "Préparation de l’installation de {engine}...", "downloading_packages": "Téléchargement et installation des paquets de {engine}...",
        "downloading_engine": "Téléchargement de {engine}...", "extracting_engine": "Extraction de {engine}...",
        "downloading_language": "Téléchargement des données de langue {name}...", "applying": "Application de l’installation...", "done": "Terminé",
        "canceling": "Annulation de l’installation...", "ready": "{engine} est installé et prêt.",
        "hymt_ready": "Hy-MT est installé et prêt pour la traduction hors ligne.", "error_title": "Erreur {engine}",
        "install_failed": "Impossible d’installer {engine} :\n{error}", "cancelled_title": "Annulé",
        "install_cancelled": "L’installation de {engine} a été annulée. Les fichiers temporaires ont été supprimés.",
        "remove_title": "Supprimer {engine}", "remove_ocr_prompt": "Supprimer le moteur local {engine} du dossier de l’application ?",
        "remove_hymt_prompt": "Supprimer le modèle Hy-MT local et le runtime du dossier de l’application ?", "removed": "Le {engine} local a été supprimé.",
        "remove_failed": "Impossible de supprimer {engine} :\n{error}", "hymt_runtime": "Téléchargement du runtime Hy-MT...",
        "hymt_extract": "Extraction du runtime Hy-MT...", "hymt_model": "Téléchargement du modèle Hy-MT...", "hymt_license": "Enregistrement de la licence Hy-MT...",
    },
    "zh": {
        "not_found": "未找到 {engine}", "install": "安装", "cancel": "取消", "remove": "删除",
        "tesseract_prompt": "未找到 Tesseract-OCR。是否下载并在本地安装？",
        "linux_tesseract_hint": "尚未安装 Tesseract。请通过软件包管理器安装：\n\n{command}",
        "manual_hymt_hint": "Windows 和 macOS 支持自动安装 Hy-MT。\n\n请将 {model} 模型和 llama.cpp 可执行文件（{runners}）放入以下文件夹：\n{directory}",
        "easyocr_prompt": "EasyOCR 未在本地安装。是否将神经网络 OCR 引擎安装到应用文件夹？\n\n需要联网并预留约 1 GB 可用空间。应用会自行下载独立的安装环境，无需另外安装 Python。语言模型会在首次识别时下载。软件包将保存到 ocr\\easyocr。",
        "rapidocr_prompt": '将 RapidOCR 和 PP-OCRv5 模型安装到应用文件夹？安装时需要联网，无需单独安装 Python。',
        "hymt_prompt": "本地 Hy-MT 模型尚未安装。是否下载并安装离线翻译包？\n\n将下载约 1.2 GB：Hy-MT 模型和本地 llama.cpp 运行时。",
        "preparing": "正在准备安装 {engine}...", "downloading_packages": "正在下载并安装 {engine} 软件包...",
        "downloading_engine": "正在下载 {engine}...", "extracting_engine": "正在解压 {engine}...",
        "downloading_language": "正在下载语言数据 {name}...", "applying": "正在应用安装...", "done": "完成",
        "canceling": "正在取消安装...", "ready": "{engine} 已安装并可用。",
        "hymt_ready": "Hy-MT 已安装并可用于离线翻译。", "error_title": "{engine} 错误",
        "install_failed": "无法安装 {engine}：\n{error}", "cancelled_title": "已取消",
        "install_cancelled": "已取消安装 {engine}，临时文件已删除。",
        "remove_title": "删除 {engine}", "remove_ocr_prompt": "是否从应用文件夹中删除本地 {engine} 引擎？",
        "remove_hymt_prompt": "是否从应用文件夹中删除本地 Hy-MT 模型和运行时？", "removed": "本地 {engine} 已删除。",
        "remove_failed": "无法删除 {engine}：\n{error}", "hymt_runtime": "正在下载 Hy-MT 运行时...",
        "hymt_extract": "正在解压 Hy-MT 运行时...", "hymt_model": "正在下载 Hy-MT 模型...", "hymt_license": "正在保存 Hy-MT 许可证...",
    },

    'pt': {'not_found': '{engine} não encontrado',
     'install': 'Instalar',
     'cancel': 'Cancelar',
     'remove': 'Remover',
     'tesseract_prompt': 'Tesseract-OCR não foi encontrado. Baixar e instalar localmente?',
     'linux_tesseract_hint': 'Tesseract não está instalado. Instale-o com seu gerenciador de pacotes:\n'
                             '\n'
                             '{command}',
     'manual_hymt_hint': 'A instalação automática do Hy-MT está disponível no Windows e macOS.\n'
                         '\n'
                         'Coloque o modelo {model} e um executável llama.cpp ({runners}) em:\n'
                         '{directory}',
     'easyocr_prompt': 'EasyOCR não está instalado localmente. Instalar o mecanismo de OCR neural na '
                       'pasta do aplicativo?\n'
                       '\n'
                       'Isso precisa de internet e cerca de 1 GB de espaço livre em disco. O '
                       'aplicativo baixa seu próprio tempo de execução do instalador privado; você não '
                       'precisa instalar o Python. Os modelos de linguagem são baixados no primeiro '
                       'reconhecimento. Os pacotes serão salvos em ocr\\easyocr.',
     'rapidocr_prompt': 'Instalar o RapidOCR e os modelos PP-OCRv5 na pasta do aplicativo? A instalação requer internet. Não é necessário instalar o Python separadamente.',
     'hymt_prompt': 'O modelo Hy-MT local não está instalado. Baixar e instalar o pacote de tradução '
                    'offline?\n'
                    '\n'
                    'Serão baixados cerca de 1,2 GB: o modelo Hy-MT e o tempo de execução local '
                    'llama.cpp.',
     'preparing': 'Preparando a instalação do {engine}...',
     'downloading_packages': 'Baixando e instalando pacotes {engine}...',
     'downloading_engine': 'Baixando {engine}...',
     'extracting_engine': 'Extraindo {engine}...',
     'downloading_language': 'Baixando dados de idioma {name}...',
     'applying': 'Aplicando instalação...',
     'done': 'Concluído',
     'canceling': 'Cancelando instalação...',
     'ready': '{engine} está instalado e pronto.',
     'hymt_ready': 'Hy-MT está instalado e pronto para tradução offline.',
     'error_title': 'Erro{engine}',
     'install_failed': 'Falha ao instalar {engine}:\n{error}',
     'cancelled_title': 'Cancelado',
     'install_cancelled': 'Instalação do{engine} cancelada. Arquivos temporários foram removidos.',
     'remove_title': 'Remover {engine}',
     'remove_ocr_prompt': 'Remover o mecanismo {engine} local da pasta do aplicativo?',
     'remove_hymt_prompt': 'Remover o modelo Hy-MT local e o tempo de execução da pasta do aplicativo?',
     'removed': 'O {engine} local foi removido.',
     'remove_failed': 'Falha ao remover {engine}:\n{error}',
     'hymt_runtime': 'Baixando o tempo de execução do Hy-MT...',
     'hymt_extract': 'Extraindo o tempo de execução Hy-MT...',
     'hymt_model': 'Baixando o modelo Hy-MT...',
     'hymt_license': 'Salvando licença Hy-MT...'},
    'it': {'not_found': '{engine} non trovato',
     'install': 'Installa',
     'cancel': 'Annulla',
     'remove': 'Rimuovi',
     'tesseract_prompt': 'Tesseract-OCR non trovato. Scaricarlo e installarlo localmente?',
     'linux_tesseract_hint': 'Tesseract non è installato. Installalo con il tuo gestore pacchetti:\n'
                             '\n'
                             '{command}',
     'manual_hymt_hint': 'L’installazione automatica di Hy-MT è disponibile su Windows e macOS.\n'
                         '\n'
                         'Inserisci il modello {model} e un eseguibile llama.cpp ({runners}) in:\n'
                         '{directory}',
     'easyocr_prompt': 'EasyOCR non è installato localmente. Installare il motore OCR neurale nella '
                       "cartella dell'app?\n"
                       '\n'
                       "Richiede Internet e circa 1 GB di spazio libero su disco. L'app scarica il "
                       'proprio runtime di installazione privato; non è necessario installare Python. '
                       'I modelli linguistici vengono scaricati al primo riconoscimento. I pacchetti '
                       'verranno salvati in ocr\\easyocr.',
     'rapidocr_prompt': 'Installare RapidOCR e i modelli PP-OCRv5 nella cartella dell’applicazione? L’installazione richiede Internet. Non è necessario installare Python separatamente.',
     'hymt_prompt': 'Il modello Hy-MT locale non è installato. Scaricare e installare il pacchetto di '
                    'traduzione offline?\n'
                    '\n'
                    'Verranno scaricati circa 1,2 GB: il modello Hy-MT e il runtime locale llama.cpp.',
     'preparing': "Preparazione dell'installazione di {engine}...",
     'downloading_packages': 'Download e installazione dei pacchetti {engine} in corso...',
     'downloading_engine': 'Download di {engine}in corso...',
     'extracting_engine': 'Estrazione {engine}...',
     'downloading_language': 'Download dei dati della lingua {name}...',
     'applying': "Applicazione dell'installazione in corso...",
     'done': 'Fatto',
     'canceling': 'Annullamento installazione...',
     'ready': '{engine} è installato e pronto.',
     'hymt_ready': 'Hy-MT è installato e pronto per la traduzione offline.',
     'error_title': 'Errore{engine}',
     'install_failed': 'Impossibile installare {engine}:\n{error}',
     'cancelled_title': 'Annullato',
     'install_cancelled': 'Installazione{engine} annullata. I file temporanei sono stati rimossi.',
     'remove_title': 'Rimuovere {engine}',
     'remove_ocr_prompt': "Rimuovere il motore {engine} locale dalla cartella dell'app?",
     'remove_hymt_prompt': "Rimuovere il modello Hy-MT locale e il runtime dalla cartella dell'app?",
     'removed': '{engine} locale è stato rimosso.',
     'remove_failed': 'Impossibile rimuovere {engine}:\n{error}',
     'hymt_runtime': 'Download del runtime Hy-MT in corso...',
     'hymt_extract': 'Estrazione del runtime Hy-MT in corso...',
     'hymt_model': 'Download del modello Hy-MT...',
     'hymt_license': 'Salvataggio della licenza Hy-MT...'},

    'ar': {'not_found': 'لم يُعثر على {engine}',
     'install': 'تثبيت',
     'cancel': 'إلغاء',
     'remove': 'إزالة',
     'tesseract_prompt': 'لم يُعثر على Tesseract-OCR. هل تريد تنزيله وتثبيته محليًا؟',
     'linux_tesseract_hint': 'Tesseract غير مثبت. ثبّته باستخدام مدير الحزم:\n\n{command}',
     'manual_hymt_hint': 'التثبيت التلقائي لـ Hy-MT متاح في Windows وmacOS.\n'
                         '\n'
                         'ضع النموذج {model} ومشغّل llama.cpp \u200f({runners}) في:\n'
                         '{directory}',
     'easyocr_prompt': 'EasyOCR غير مثبت محليًا. هل تريد تثبيت محرك التعرف العصبي في مجلد التطبيق؟\n'
                       '\n'
                       'يتطلب ذلك الإنترنت وحوالي 1 جيجابايت من المساحة الحرة. ينزّل التطبيق بيئة '
                       'تثبيت خاصة به؛ لا تحتاج إلى تثبيت Python. تُنزَّل نماذج اللغات عند أول استخدام '
                       'للتعرف على النص. ستُحفظ الحزم في ocr\\easyocr.',
     'rapidocr_prompt': 'هل تريد تثبيت RapidOCR ونماذج PP-OCRv5 في مجلد التطبيق؟ يتطلب التثبيت اتصالًا بالإنترنت. لا حاجة إلى تثبيت Python بشكل منفصل.',
     'hymt_prompt': 'نموذج Hy-MT المحلي غير مثبت. هل تريد تنزيل حزمة الترجمة دون اتصال وتثبيتها؟\n'
                    '\n'
                    'سيُنزَّل حوالي 1.2 جيجابايت: نموذج Hy-MT وبيئة تشغيل llama.cpp المحلية.',
     'preparing': 'جارٍ تجهيز تثبيت {engine}...',
     'downloading_packages': 'جارٍ تنزيل حزم {engine} وتثبيتها...',
     'downloading_engine': 'جارٍ تنزيل {engine}...',
     'extracting_engine': 'جارٍ استخراج {engine}...',
     'downloading_language': 'جارٍ تنزيل بيانات اللغة {name}...',
     'applying': 'جارٍ تطبيق التثبيت...',
     'done': 'تم',
     'canceling': 'جارٍ إلغاء التثبيت...',
     'ready': 'تم تثبيت {engine} وهو جاهز.',
     'hymt_ready': 'تم تثبيت Hy-MT وهو جاهز للترجمة دون اتصال.',
     'error_title': 'خطأ في {engine}',
     'install_failed': 'تعذر تثبيت {engine}:\n{error}',
     'cancelled_title': 'أُلغي',
     'install_cancelled': 'أُلغي تثبيت {engine}. حُذفت الملفات المؤقتة.',
     'remove_title': 'إزالة {engine}',
     'remove_ocr_prompt': 'هل تريد إزالة محرك {engine} المحلي من مجلد التطبيق؟',
     'remove_hymt_prompt': 'هل تريد إزالة نموذج Hy-MT المحلي وبيئة تشغيله من مجلد التطبيق؟',
     'removed': 'تمت إزالة {engine} المحلي.',
     'remove_failed': 'تعذرت إزالة {engine}:\n{error}',
     'hymt_runtime': 'جارٍ تنزيل بيئة تشغيل Hy-MT...',
     'hymt_extract': 'جارٍ استخراج بيئة تشغيل Hy-MT...',
     'hymt_model': 'جارٍ تنزيل نموذج Hy-MT...',
     'hymt_license': 'جارٍ حفظ ترخيص Hy-MT...'},

    'tr': {'not_found': '{engine} bulunamadı',
     'install': 'Kur',
     'cancel': 'İptal',
     'remove': 'Kaldır',
     'tesseract_prompt': 'Tesseract-OCR bulunamadı. Yerel olarak indirilip kurulsun mu?',
     'linux_tesseract_hint': 'Tesseract kurulu değil. Paket yöneticinizle kurun:\n\n{command}',
     'manual_hymt_hint': "Hy-MT otomatik kurulumu Windows ve macOS'te mevcuttur.\n"
                         '\n'
                         '{model} modelini ve llama.cpp çalıştırıcısını ({runners}) şuraya koyun:\n'
                         '{directory}',
     'easyocr_prompt': 'EasyOCR yerel olarak kurulu değil. Sinirsel OCR motoru uygulama klasörüne '
                       'kurulsun mu?\n'
                       '\n'
                       'İnternet ve yaklaşık 1 GB boş alan gerekir. Uygulama özel kurulum ortamını '
                       'indirir; Python kurmanız gerekmez. Dil modelleri ilk tanımada indirilir. '
                       'Paketler ocr\\easyocr konumuna kaydedilir.',
     'rapidocr_prompt': 'RapidOCR ve PP-OCRv5 modelleri uygulama klasörüne kurulsun mu? Kurulum için internet gerekir. Python’ı ayrıca kurmanız gerekmez.',
     'hymt_prompt': 'Yerel Hy-MT modeli kurulu değil. Çevrimdışı çeviri paketi indirilip kurulsun mu?\n'
                    '\n'
                    'Hy-MT modeli ve yerel llama.cpp ortamı için yaklaşık 1,2 GB indirilecek.',
     'preparing': '{engine} kurulumu hazırlanıyor...',
     'downloading_packages': '{engine} paketleri indirilip kuruluyor...',
     'downloading_engine': '{engine} indiriliyor...',
     'extracting_engine': '{engine} çıkarılıyor...',
     'downloading_language': '{name} dil verisi indiriliyor...',
     'applying': 'Kurulum uygulanıyor...',
     'done': 'Tamam',
     'canceling': 'Kurulum iptal ediliyor...',
     'ready': '{engine} kuruldu ve hazır.',
     'hymt_ready': 'Hy-MT kuruldu, çevrimdışı çeviriye hazır.',
     'error_title': '{engine} hatası',
     'install_failed': '{engine} kurulamadı:\n{error}',
     'cancelled_title': 'İptal edildi',
     'install_cancelled': '{engine} kurulumu iptal edildi. Geçici dosyalar silindi.',
     'remove_title': '{engine} kaldır',
     'remove_ocr_prompt': 'Yerel {engine} motoru uygulama klasöründen kaldırılsın mı?',
     'remove_hymt_prompt': 'Yerel Hy-MT modeli ve çalışma ortamı uygulama klasöründen kaldırılsın mı?',
     'removed': 'Yerel {engine} kaldırıldı.',
     'remove_failed': '{engine} kaldırılamadı:\n{error}',
     'hymt_runtime': 'Hy-MT çalışma ortamı indiriliyor...',
     'hymt_extract': 'Hy-MT çalışma ortamı çıkarılıyor...',
     'hymt_model': 'Hy-MT modeli indiriliyor...',
     'hymt_license': 'Hy-MT lisansı kaydediliyor...'},
    'hi': {'not_found': '{engine} नहीं मिला',
     'install': 'इंस्टॉल करें',
     'cancel': 'रद्द करें',
     'remove': 'हटाएँ',
     'tesseract_prompt': 'Tesseract-OCR नहीं मिला। स्थानीय रूप से डाउनलोड और इंस्टॉल करें?',
     'linux_tesseract_hint': 'Tesseract इंस्टॉल नहीं है। पैकेज मैनेजर से इंस्टॉल करें:\n\n{command}',
     'manual_hymt_hint': 'Hy-MT का अपने आप इंस्टॉलेशन Windows और macOS पर है।\n'
                         '\n'
                         '{model} मॉडल और llama.cpp रनर ({runners}) यहाँ रखें:\n'
                         '{directory}',
     'easyocr_prompt': 'EasyOCR स्थानीय रूप से इंस्टॉल नहीं है। न्यूरल OCR इंजन ऐप फ़ोल्डर में इंस्टॉल '
                       'करें?\n'
                       '\n'
                       'इंटरनेट और लगभग 1 GB खाली जगह चाहिए। ऐप अपना निजी इंस्टॉलर डाउनलोड करता है; '
                       'Python इंस्टॉल नहीं करना पड़ता। भाषा मॉडल पहली पहचान में डाउनलोड होते हैं। '
                       'पैकेज ocr\\easyocr में रखे जाएँगे।',
     'rapidocr_prompt': 'ऐप के फ़ोल्डर में RapidOCR और PP-OCRv5 मॉडल स्थापित करें? स्थापना के लिए इंटरनेट आवश्यक है। Python अलग से स्थापित करने की आवश्यकता नहीं है।',
     'hymt_prompt': 'स्थानीय Hy-MT मॉडल इंस्टॉल नहीं है। ऑफ़लाइन अनुवाद पैकेज डाउनलोड और इंस्टॉल '
                    'करें?\n'
                    '\n'
                    'लगभग 1.2 GB डाउनलोड होगा: Hy-MT मॉडल और स्थानीय llama.cpp रनटाइम।',
     'preparing': '{engine} इंस्टॉलेशन तैयार हो रहा है...',
     'downloading_packages': '{engine} पैकेज डाउनलोड और इंस्टॉल हो रहे हैं...',
     'downloading_engine': '{engine} डाउनलोड हो रहा है...',
     'extracting_engine': '{engine} निकाला जा रहा है...',
     'downloading_language': '{name} भाषा डेटा डाउनलोड हो रहा है...',
     'applying': 'इंस्टॉलेशन लागू हो रहा है...',
     'done': 'हो गया',
     'canceling': 'इंस्टॉलेशन रद्द हो रहा है...',
     'ready': '{engine} इंस्टॉल और तैयार है।',
     'hymt_ready': 'Hy-MT इंस्टॉल है, ऑफ़लाइन अनुवाद के लिए तैयार।',
     'error_title': '{engine} त्रुटि',
     'install_failed': '{engine} इंस्टॉल नहीं हुआ:\n{error}',
     'cancelled_title': 'रद्द हुआ',
     'install_cancelled': '{engine} इंस्टॉलेशन रद्द। अस्थायी फ़ाइलें हट गईं।',
     'remove_title': '{engine} हटाएँ',
     'remove_ocr_prompt': 'स्थानीय {engine} इंजन ऐप फ़ोल्डर से हटाएँ?',
     'remove_hymt_prompt': 'स्थानीय Hy-MT मॉडल और रनटाइम ऐप फ़ोल्डर से हटाएँ?',
     'removed': 'स्थानीय {engine} हटा दिया गया।',
     'remove_failed': '{engine} हट नहीं सका:\n{error}',
     'hymt_runtime': 'Hy-MT रनटाइम डाउनलोड हो रहा है...',
     'hymt_extract': 'Hy-MT रनटाइम निकाला जा रहा है...',
     'hymt_model': 'Hy-MT मॉडल डाउनलोड हो रहा है...',
     'hymt_license': 'Hy-MT लाइसेंस सहेजा जा रहा है...'},
    'id': {'not_found': '{engine} tidak ditemukan',
     'install': 'Pasang',
     'cancel': 'Batal',
     'remove': 'Hapus',
     'tesseract_prompt': 'Tesseract-OCR tidak ditemukan. Unduh dan pasang secara lokal?',
     'linux_tesseract_hint': 'Tesseract belum terpasang. Pasang dengan pengelola paket:\n\n{command}',
     'manual_hymt_hint': 'Pemasangan otomatis Hy-MT tersedia di Windows dan macOS.\n'
                         '\n'
                         'Letakkan model {model} dan pelaksana llama.cpp ({runners}) di:\n'
                         '{directory}',
     'easyocr_prompt': 'EasyOCR belum terpasang lokal. Pasang mesin OCR neural ke folder aplikasi?\n'
                       '\n'
                       'Perlu internet dan sekitar 1 GB ruang kosong. Aplikasi mengunduh runtime '
                       'pemasang privat; Anda tidak perlu memasang Python. Model bahasa diunduh saat '
                       'pengenalan pertama. Paket disimpan di ocr\\easyocr.',
     'rapidocr_prompt': 'Pasang RapidOCR dan model PP-OCRv5 di folder aplikasi? Instalasi memerlukan internet. Python tidak perlu dipasang terpisah.',
     'hymt_prompt': 'Model Hy-MT lokal belum terpasang. Unduh dan pasang paket terjemahan luring?\n'
                    '\n'
                    'Sekitar 1,2 GB akan diunduh: model Hy-MT dan runtime llama.cpp lokal.',
     'preparing': 'Menyiapkan pemasangan {engine}...',
     'downloading_packages': 'Mengunduh dan memasang paket {engine}...',
     'downloading_engine': 'Mengunduh {engine}...',
     'extracting_engine': 'Mengekstrak {engine}...',
     'downloading_language': 'Mengunduh data bahasa {name}...',
     'applying': 'Menerapkan pemasangan...',
     'done': 'Selesai',
     'canceling': 'Membatalkan pemasangan...',
     'ready': '{engine} terpasang dan siap.',
     'hymt_ready': 'Hy-MT terpasang dan siap menerjemahkan luring.',
     'error_title': 'Kesalahan {engine}',
     'install_failed': 'Gagal memasang {engine}:\n{error}',
     'cancelled_title': 'Dibatalkan',
     'install_cancelled': 'Pemasangan {engine} dibatalkan. Berkas sementara dihapus.',
     'remove_title': 'Hapus {engine}',
     'remove_ocr_prompt': 'Hapus mesin {engine} lokal dari folder aplikasi?',
     'remove_hymt_prompt': 'Hapus model Hy-MT dan runtime lokal dari folder aplikasi?',
     'removed': '{engine} lokal dihapus.',
     'remove_failed': 'Gagal menghapus {engine}:\n{error}',
     'hymt_runtime': 'Mengunduh runtime Hy-MT...',
     'hymt_extract': 'Mengekstrak runtime Hy-MT...',
     'hymt_model': 'Mengunduh model Hy-MT...',
     'hymt_license': 'Menyimpan lisensi Hy-MT...'},
}


UPDATE_TEXT['en'].update(open_github='Open GitHub', choose_package='Choose downloaded file…', copy_package='Copying the selected package…')
UPDATE_TEXT['ru'].update(open_github='Открыть GitHub', choose_package='Выбрать скачанный файл…', copy_package='Копируем выбранный пакет…')
UPDATE_TEXT['de'].update(open_github='GitHub öffnen', choose_package='Datei auswählen…', copy_package='Paket wird kopiert…')
UPDATE_TEXT['es'].update(open_github='Abrir GitHub', choose_package='Elegir archivo descargado…', copy_package='Copiando el paquete…')
UPDATE_TEXT['fr'].update(open_github='Ouvrir GitHub', choose_package='Choisir le fichier téléchargé…', copy_package='Copie du paquet…')
UPDATE_TEXT['it'].update(open_github='Apri GitHub', choose_package='Scegli il file scaricato…', copy_package='Copia del pacchetto…')
UPDATE_TEXT['pt'].update(open_github='Abrir GitHub', choose_package='Escolher arquivo baixado…', copy_package='Copiando o pacote…')
UPDATE_TEXT['zh'].update(open_github='打开 GitHub', choose_package='选择已下载的文件…', copy_package='正在复制所选安装包…')
UPDATE_TEXT['ar'].update(open_github='فتح GitHub', choose_package='اختيار ملف تم تنزيله…', copy_package='جارٍ نسخ الحزمة…')
UPDATE_TEXT['tr'].update(open_github='GitHub’ı aç', choose_package='İndirilen dosyayı seç…', copy_package='Paket kopyalanıyor…')
UPDATE_TEXT['hi'].update(open_github='GitHub खोलें', choose_package='डाउनलोड की गई फ़ाइल चुनें…', copy_package='पैकेज कॉपी हो रहा है…')
UPDATE_TEXT['id'].update(open_github='Buka GitHub', choose_package='Pilih berkas unduhan…', copy_package='Menyalin paket…')


for _lang, _captions in {
    'en': ('Update in app', 'Download from GitHub', 'Version {latest} is available.', 'Choose the downloaded file to install it.', 'Couldn’t open the browser. Release page', 'Choose file…'),
    'ru': ('Обновить в приложении', 'Скачать с GitHub', 'Доступна версия {latest}.', 'После загрузки выберите файл для установки.', 'Браузер не открылся. Страница релиза', 'Выбрать файл…'),
    'es': ('Actualizar en la aplicación', 'Descargar de GitHub', 'La versión {latest} está disponible.', 'Elige el archivo descargado para instalarlo.', 'No se pudo abrir el navegador. Página de la versión', 'Elegir archivo…'),
    'de': ('In der App aktualisieren', 'Von GitHub laden', 'Version {latest} ist verfügbar.', 'Wähle die heruntergeladene Datei zur Installation aus.', 'Der Browser konnte nicht geöffnet werden. Seite zur Version', 'Datei wählen…'),
    'fr': ('Mettre à jour ici', 'Télécharger sur GitHub', 'La version {latest} est disponible.', 'Sélectionnez le fichier téléchargé pour l’installer.', 'Impossible d’ouvrir le navigateur. Page de la version', 'Choisir un fichier…'),
    'zh': ('在应用内更新', '从 GitHub 下载', '新版本 {latest} 可用。', '下载完成后，选择文件进行安装。', '无法打开浏览器。发布页面', '选择文件…'),
    'pt': ('Atualizar no aplicativo', 'Baixar do GitHub', 'A versão {latest} está disponível.', 'Selecione o arquivo baixado para instalá-lo.', 'Não foi possível abrir o navegador. Página da versão', 'Escolher arquivo…'),
    'it': ('Aggiorna nell’app', 'Scarica da GitHub', 'È disponibile la versione {latest}.', 'Seleziona il file scaricato per installarlo.', 'Impossibile aprire il browser. Pagina della versione', 'Scegli file…'),
    'ar': ('تحديث من داخل التطبيق', 'تنزيل من GitHub', 'الإصدار {latest} متاح.', 'بعد التنزيل، اختر الملف لتثبيته.', 'تعذّر فتح المتصفح. صفحة الإصدار', 'اختيار ملف…'),
    'tr': ('Uygulamada güncelle', 'GitHub’dan indir', '{latest} sürümü hazır.', 'Yüklemek için indirdiğiniz dosyayı seçin.', 'Tarayıcı açılamadı. Sürüm sayfası', 'Dosya seç…'),
    'hi': ('ऐप में अपडेट करें', 'GitHub से डाउनलोड करें', 'संस्करण {latest} उपलब्ध है।', 'इंस्टॉल करने के लिए डाउनलोड की गई फ़ाइल चुनें।', 'ब्राउज़र नहीं खुला। रिलीज़ पेज', 'फ़ाइल चुनें…'),
    'id': ('Perbarui di aplikasi', 'Unduh dari GitHub', 'Versi {latest} tersedia.', 'Pilih berkas yang sudah diunduh untuk memasangnya.', 'Peramban tidak dapat dibuka. Halaman rilis', 'Pilih berkas…'),
}.items():
    UPDATE_TEXT[_lang].update(zip(('in_app', 'github_download', 'source_prompt', 'manual_hint', 'browser_failed', 'choose_file'), _captions))


_UPDATE_FAILURE_TEXT = {
    'en': {
        'verify_unavailable': "Couldn’t retrieve the SHA-256 checksum. Check your connection and choose the file again.",
        'transfer_interrupted': "The download stopped. Check your connection or choose a file you already downloaded.",
        'package_invalid': "The file failed verification. Download the update again or choose a different file.",
        'kept_current': "Couldn’t install the update. Your current version was kept. Close other copies of the app and try again.",
        'folder_denied': "Windows blocked access to the application folder. Close other copies of Click'n'Translate and approve the administrator prompt, then try again.",
    },
    'ru': {
        'verify_unavailable': "Не удалось получить контрольную сумму SHA-256. Проверьте подключение и выберите файл ещё раз.",
        'transfer_interrupted': "Загрузка прервалась. Проверьте подключение или выберите уже скачанный файл.",
        'package_invalid': "Файл не прошёл проверку. Скачайте обновление заново или выберите другой файл.",
        'kept_current': "Не удалось установить обновление. Текущая версия сохранена. Закройте другие копии программы и повторите попытку.",
        'folder_denied': "Windows запретила доступ к папке программы. Закройте другие копии Click'n'Translate, подтвердите запрос администратора и повторите попытку.",
    },
    'es': {
        'verify_unavailable': "No se pudo obtener la suma SHA-256. Comprueba la conexión y vuelve a elegir el archivo.",
        'transfer_interrupted': "Se interrumpió la descarga. Comprueba la conexión o elige un archivo que ya hayas descargado.",
        'package_invalid': "El archivo no pasó la verificación. Descarga la actualización de nuevo o elige otro archivo.",
        'kept_current': "No se pudo instalar la actualización. Se conservó la versión actual. Cierra las demás copias y vuelve a intentarlo.",
        'folder_denied': "Windows bloqueó el acceso a la carpeta. Cierra otras copias de Click'n'Translate, acepta el permiso de administrador e inténtalo de nuevo.",
    },
    'de': {
        'verify_unavailable': "Die SHA-256-Prüfsumme ist nicht verfügbar. Prüfe die Verbindung und wähle die Datei erneut aus.",
        'transfer_interrupted': "Der Download wurde unterbrochen. Prüfe die Verbindung oder wähle eine bereits heruntergeladene Datei aus.",
        'package_invalid': "Die Datei hat die Prüfung nicht bestanden. Lade das Update erneut herunter oder wähle eine andere Datei aus.",
        'kept_current': "Das Update konnte nicht installiert werden. Die aktuelle Version bleibt erhalten. Schließe weitere Instanzen und versuche es erneut.",
        'folder_denied': "Windows hat den Zugriff auf den Programmordner blockiert. Schließen Sie weitere App-Kopien, bestätigen Sie die Administratorabfrage und versuchen Sie es erneut.",
    },
    'fr': {
        'verify_unavailable': "Impossible de récupérer la somme de contrôle SHA-256. Vérifiez la connexion et sélectionnez à nouveau le fichier.",
        'transfer_interrupted': "Téléchargement interrompu. Vérifiez la connexion ou sélectionnez un fichier déjà téléchargé.",
        'package_invalid': "La vérification du fichier a échoué. Téléchargez à nouveau la mise à jour ou choisissez un autre fichier.",
        'kept_current': "Échec de l’installation. La version actuelle a été conservée. Fermez les autres instances et réessayez.",
        'folder_denied': "Windows a bloqué l’accès au dossier. Fermez les autres copies, acceptez la demande administrateur puis réessayez.",
    },
    'zh': {
        'verify_unavailable': "无法获取 SHA-256 校验值。请检查网络连接，然后重新选择文件。",
        'transfer_interrupted': "下载中断。请检查网络连接或选择已下载的文件。",
        'package_invalid': "文件未通过验证。请重新下载更新或选择其他文件。",
        'kept_current': "无法安装更新，已保留当前版本。请关闭其他应用实例后重试。",
        'folder_denied': "Windows 阻止访问程序文件夹。请关闭其他 Click'n'Translate 实例，确认管理员提示后重试。",
    },
    'pt': {
        'verify_unavailable': "Não foi possível obter a soma SHA-256. Verifique a conexão e escolha o arquivo novamente.",
        'transfer_interrupted': "O download foi interrompido. Verifique a conexão ou escolha um arquivo já baixado.",
        'package_invalid': "O arquivo não passou na verificação. Baixe a atualização novamente ou escolha outro arquivo.",
        'kept_current': "Não foi possível instalar a atualização. A versão atual foi mantida. Feche outras cópias do aplicativo e tente novamente.",
        'folder_denied': "Windows bloqueou o acesso à pasta do aplicativo. Feche outras cópias de Click'n'Translate, aprove o prompt do administrador e tente novamente.",
    },
    'it': {
        'verify_unavailable': "Impossibile ottenere il codice di controllo SHA-256. Controlla la connessione e seleziona di nuovo il file.",
        'transfer_interrupted': "Download interrotto. Controlla la connessione o scegli un file già scaricato.",
        'package_invalid': "Il file non ha superato la verifica. Scarica di nuovo l’aggiornamento o scegli un altro file.",
        'kept_current': "Impossibile installare l’aggiornamento. È stata mantenuta la versione attuale. Chiudi le altre istanze e riprova.",
        'folder_denied': "Windows ha bloccato l'accesso alla cartella dell'applicazione. Chiudi le altre copie di Click'n'Translate e approva la richiesta dell'amministratore, quindi riprova.",
    },
    'ar': {
        'verify_unavailable': "تعذّر جلب قيمة التحقق SHA-256. تحقق من اتصالك واختر الملف مرة أخرى.",
        'transfer_interrupted': "توقف التنزيل. تحقق من اتصالك أو اختر ملفًا سبق تنزيله.",
        'package_invalid': "لم يجتز الملف التحقق. نزّل التحديث مجددًا أو اختر ملفًا آخر.",
        'kept_current': "تعذّر تثبيت التحديث. احتُفظ بالإصدار الحالي. أغلق النسخ الأخرى من التطبيق وحاول مرة أخرى.",
        'folder_denied': "حظر Windows الوصول إلى مجلد التطبيق. أغلق النسخ الأخرى من Click'n'Translate ووافق على طلب المسؤول ثم حاول مجددًا.",
    },
    'tr': {
        'verify_unavailable': "SHA-256 sağlama toplamı alınamadı. Bağlantınızı kontrol edip dosyayı yeniden seçin.",
        'transfer_interrupted': "İndirme kesildi. Bağlantınızı kontrol edin veya önceden indirdiğiniz bir dosyayı seçin.",
        'package_invalid': "Dosya doğrulanamadı. Güncellemeyi yeniden indirin veya başka bir dosya seçin.",
        'kept_current': "Güncelleme yüklenemedi. Mevcut sürüm korundu. Uygulamanın diğer kopyalarını kapatıp tekrar deneyin.",
        'folder_denied': "Windows uygulama klasörüne erişimi engelledi. Diğer Click'n'Translate kopyalarını kapatıp yönetici istemini onaylayın ve tekrar deneyin.",
    },
    'hi': {
        'verify_unavailable': "SHA-256 चेकसम नहीं मिला। कनेक्शन जाँचें और फ़ाइल फिर से चुनें।",
        'transfer_interrupted': "डाउनलोड रुक गया। कनेक्शन जाँचें या पहले से डाउनलोड की गई फ़ाइल चुनें।",
        'package_invalid': "फ़ाइल की पुष्टि नहीं हो सकी। अपडेट फिर से डाउनलोड करें या दूसरी फ़ाइल चुनें।",
        'kept_current': "अपडेट इंस्टॉल नहीं हुआ। मौजूदा संस्करण सुरक्षित है। ऐप की दूसरी प्रतियाँ बंद करके फिर कोशिश करें।",
        'folder_denied': "Windows ने ऐप फ़ोल्डर की पहुँच रोकी। Click'n'Translate की दूसरी प्रतियाँ बंद करें, व्यवस्थापक अनुरोध स्वीकारें और फिर कोशिश करें।",
    },
    'id': {
        'verify_unavailable': "Nilai SHA-256 tidak dapat diambil. Periksa koneksi lalu pilih kembali berkas.",
        'transfer_interrupted': "Unduhan terputus. Periksa koneksi atau pilih berkas yang sudah diunduh.",
        'package_invalid': "Berkas gagal diverifikasi. Unduh ulang pembaruan atau pilih berkas lain.",
        'kept_current': "Pembaruan tidak dapat dipasang. Versi saat ini tetap tersimpan. Tutup salinan aplikasi lain lalu coba lagi.",
        'folder_denied': "Windows memblokir akses folder aplikasi. Tutup salinan Click'n'Translate lain dan setujui permintaan administrator, lalu coba lagi.",
    },
}
for _lang, _captions in _UPDATE_FAILURE_TEXT.items():
    UPDATE_TEXT[_lang].update(_captions)


def update_text(lang, key, **values):
    texts = UPDATE_TEXT.get(lang, UPDATE_TEXT["en"])
    template = texts.get(key, UPDATE_TEXT["en"].get(key, key))
    return template.format(**values)


def engine_text(lang, key, **values):
    texts = ENGINE_TEXT.get(lang, ENGINE_TEXT["en"])
    template = texts.get(key, ENGINE_TEXT["en"].get(key, key))
    return template.format(**values)

class ClearableKeySequenceEdit(QKeySequenceEdit):
    """Keep shortcut names portable while preserving physical-key aliases."""

    _CYR_TO_LAT = {
        'Й': 'Q', 'Ц': 'W', 'У': 'E', 'К': 'R', 'Е': 'T', 'Н': 'Y', 'Г': 'U', 'Ш': 'I', 'Щ': 'O', 'З': 'P',
        'Ф': 'A', 'Ы': 'S', 'В': 'D', 'А': 'F', 'П': 'G', 'Р': 'H', 'О': 'J', 'Л': 'K', 'Д': 'L',
        'Я': 'Z', 'Ч': 'X', 'С': 'C', 'М': 'V', 'И': 'B', 'Т': 'N', 'Ь': 'M',
        'Х': '[', 'Ъ': ']', 'Ж': ';', 'Э': "'", 'Б': ',', 'Ю': '.',
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLayoutDirection(Qt.LeftToRight)
        # Qt records keys on this widget. Its child line edit only displays
        # the result; accepting pasted or composed text there fakes a shortcut.
        self._editor = self.findChild(QLineEdit)
        self._editor.setReadOnly(True)
        self._record_prompt = self._editor.placeholderText()
        self._double_text = ''
        self._tap_down = set()
        self._tap_candidate = None
        self._tap_previous = None
        self.editingFinished.connect(self._refresh_display)

    def set_recording_labels(self, action, hint, prompt):
        for widget in (self, self._editor):
            widget.setAccessibleName(action)
            widget.setAccessibleDescription(hint)
        self._record_prompt = prompt
        self._refresh_display()

    def hotkeyText(self):
        return self._double_text or self._normalize_hotkey(
            self.keySequence().toString(QKeySequence.PortableText))

    def setHotkeyText(self, text):
        from double_tap_hotkeys import canonical_double_tap
        self._double_text = canonical_double_tap(text) or ''
        super().setKeySequence(QKeySequence() if self._double_text else QKeySequence(text))
        self._refresh_display()

    def _refresh_display(self):
        # QKeySequenceEdit restores Qt's default English prompt after clearing
        # or finishing a sequence, including its deferred recording timeout.
        self._editor.setPlaceholderText(self._record_prompt)
        if self._double_text:
            self._editor.setText(self._double_text.replace(', ', ' → '))

    def clear(self):
        self._double_text = ''
        self._tap_candidate = self._tap_previous = None
        self._tap_down.clear()
        super().clear()
        self._refresh_display()

    def focusOutEvent(self, event):
        self._tap_candidate = self._tap_previous = None
        self._tap_down.clear()
        super().focusOutEvent(event)
        self._refresh_display()

    def keyPressEvent(self, event):
        if event.isAutoRepeat():
            self._tap_candidate = self._tap_previous = None
            event.accept()
            return
        if event.key() == Qt.Key_Escape:
            self.clear()
            self.editingFinished.emit()
            return
        key = event.key()
        modifiers = {Qt.Key_Shift: ('Shift', Qt.ShiftModifier),
                     Qt.Key_Control: ('Ctrl', Qt.ControlModifier),
                     Qt.Key_Alt: ('Alt', Qt.AltModifier)}
        if platform_support.IS_WINDOWS:
            name, own_modifier = modifiers.get(key, (
                self._normalize_hotkey(QKeySequence(key).toString(QKeySequence.PortableText)), 0))
            clean = not self._tap_down and not (int(event.modifiers()) & ~int(own_modifier))
            self._tap_down.add(key)
            self._tap_candidate = (key, name, time.monotonic()) if clean else None
            if not clean:
                self._tap_previous = None
        if key in modifiers:
            event.accept()
            return
        if self._double_text:
            self._double_text = ''
            super().clear()
        super().keyPressEvent(event)
        seq_str = self.keySequence().toString(QKeySequence.PortableText)
        normalized = self._normalize_hotkey(seq_str)
        if normalized != seq_str:
            self.setKeySequence(QKeySequence(normalized))

    def keyReleaseEvent(self, event):
        if event.isAutoRepeat():
            event.accept()
            return
        from double_tap_hotkeys import TAP_INTERVAL, MAX_HOLD, canonical_double_tap
        self._tap_down.discard(event.key())
        candidate, self._tap_candidate = self._tap_candidate, None
        now = time.monotonic()
        if (candidate and candidate[0] == event.key() and not self._tap_down
                and now - candidate[2] <= MAX_HOLD):
            previous = self._tap_previous
            text = canonical_double_tap(f'{candidate[1]}, {candidate[1]}')
            if text and previous and previous[0] == candidate[0] and now - previous[1] <= TAP_INTERVAL:
                self._tap_previous = None
                self.setHotkeyText(text)
                self.editingFinished.emit()
                event.accept()
                return
            self._tap_previous = (candidate[0], now)
        else:
            self._tap_previous = None
        if event.key() not in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt):
            super().keyReleaseEvent(event)
        else:
            event.accept()

    @classmethod
    def _normalize_hotkey(cls, hotkey_str):
        result = []
        for ch in hotkey_str:
            upper = ch.upper()
            if upper in cls._CYR_TO_LAT:
                latin = cls._CYR_TO_LAT[upper]
                # The Windows parser knows the physical key for Ж, Х, etc.
                # Rewriting Ж to a literal semicolon here would ask the active
                # keyboard layout for a different chord (Shift+4 in Russian).
                result.append(upper if platform_support.IS_WINDOWS and not latin.isalpha() else latin)
            else:
                result.append(ch)
        return ''.join(result)

# Класс HistoryDialog удалён, т.к. история теперь отображается внутри настроек

def get_data_file(filename):
    data_dir = os.path.join(_portable_base_dir(), "data")
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, filename)


from easyocr_models import (LANGUAGE_GROUPS as EASYOCR_MODEL_GROUP_BY_LANGUAGE,
                            MODEL_FILE_VARIANTS as EASYOCR_MODEL_FILE_VARIANTS)


LANGUAGE_MANAGER_TEXT = {
    "en": {
        "intro": "Install OCR languages or Argos offline translation directions here. Packages are downloaded in advance, not during recognition or translation.",
        "refresh": "Refresh", "windows_note": "Shows OCR languages available in Windows. Install only OCR without adding a keyboard.",
        "install_selected": "Install selected", "windows_settings": "Windows settings", "tesseract_note": "Tick languages to download into the local tessdata folder.",
        "install_engine": "Install engine", "easyocr_note": "Tick languages to predownload EasyOCR models. English is added as a fallback.",
        "remove_engine": "Remove engine",
        "remove_engine_tooltip": "Delete the installed {engine} engine from this computer.",
        "hymt_note": "Hy-MT is one local translation model, not per-language packages. Install it here and it appears in the translator list.",
        "translation_engine": "Translation engine", "local_model": "Local model",
        "rapidocr_note": 'PP-OCRv5 runs locally. Installation includes English, Cyrillic, Arabic, Latin and Chinese models. The recognition language selects the model; no download starts during OCR.',
        "component": "Component", "package": "Package", "status": "Status", "argos_note": "All available Argos packages are shown. Non-English pairs use two packages through English.",
        "remove_highlighted": "Remove highlighted", "direction": "Direction", "search": "Search: Russian, ru, en→ru…", "language": "Language",
        "installed": "Installed", "missing": "Missing", "can_download": "Can download", "engine_missing": "{engine} missing", "checking": "Checking…",
        "unavailable": "Not available on this Windows build", "first_use": "Prepared on first OCR", "engine_first": "Install the engine first",
        "ocr_engine": "OCR engine", "runtime": "Neural runtime", "detector": "Text detection + orientation", "recognition": "Recognition",
        "loading": "Loading package list…", "load_error": "Could not load package list: ", "no_match": "No packages match your search", "no_packages": "No packages found",
        "no_selection": "Tick at least one language to install.", "already": "{engine} is already installed.", "still": "{engine} is still being checked. Please wait a moment.",
        "win_confirm": "Install selected Windows OCR components?\n\nAdministrator permission will be requested. Only OCR is installed; no keyboard or input layout is added.",
        "easy_prompt": "EasyOCR must be installed first. Start engine installation?", "argos_installed": "Selected Argos directions are installed.",
        "highlight": "Highlight one or more installed rows.", "remove_confirm": "Remove Argos packages: {packages}?\n\nThese directions will no longer work offline.", "removed": "Selected Argos packages were removed.",
        "preparing": "Preparing…", "canceling": "Canceling…", "install_failed": "Failed to install language packages:\n", "ready": "Selected language packages are ready.", "canceled": "Canceled",
        "tess_down": "Tesseract: downloading languages…", "win_wait": "Windows OCR: waiting for administrator permission…", "win_done": "Windows OCR: done",
        "win_installing": "Windows OCR: installing {language} ({current}/{total})…",
        "win_checking": "Windows OCR: checking {language}…",
        "win_verifying": "Windows OCR: verifying {language}…",
        "easy_down": "EasyOCR: downloading {language} models…", "easy_done": "EasyOCR: done",
        "ocr_section": "OCR", "translation_section": "Translation",
        "engine_not_installed_title": "{engine} is not installed",
        "engine_not_installed_body": "Install the engine first. Language packages will appear here after installation.",
        "repair_needed": "Needs repair",
        "remove_packages_confirm": "Remove selected {engine} packages: {packages}?",
        "easy_shared_removal": "EasyOCR shares models between languages. Removing this package affects: {packages}.",
        "packages_removed": "Selected {engine} language packages were removed.",
        "remove_failed": "Failed to remove language packages:\n",
        "win_removing": "Windows OCR: removing {language} ({current}/{total})…",
        "win_rolling_back": "Windows OCR: canceling and removing incomplete packages…",
    },
    "ru": {
        "intro": "Установите языки OCR или офлайн-направления Argos. Пакеты загружаются заранее, а не во время распознавания или перевода.",
        "refresh": "Обновить", "windows_note": "Показаны OCR-языки Windows. Можно установить только OCR без добавления клавиатуры.",
        "install_selected": "Установить выбранные", "windows_settings": "Настройки Windows", "tesseract_note": "Отметьте языки для загрузки в локальную папку tessdata.",
        "install_engine": "Установить движок", "easyocr_note": "Отметьте языки для загрузки моделей EasyOCR. Английский добавляется как резервный.",
        "remove_engine": "Удалить движок",
        "remove_engine_tooltip": "Удалить установленный движок {engine} с этого компьютера.",
        "hymt_note": "Hy-MT — одна локальная модель перевода, а не пакеты по языкам. Установите её здесь, и она появится в списке переводчиков.",
        "translation_engine": "Движок перевода", "local_model": "Локальная модель",
        "rapidocr_note": 'PP-OCRv5 работает локально. Установка включает модели для английского, кириллицы, арабского, латиницы и китайского. Модель выбирается по языку распознавания; во время OCR ничего не скачивается.',
        "component": "Компонент", "package": "Пакет", "status": "Статус", "argos_note": "Показаны все пакеты Argos. Неанглийские пары используют два пакета через английский.",
        "remove_highlighted": "Удалить выделенные", "direction": "Направление", "search": "Поиск: русский, ru, en→ru…", "language": "Язык",
        "installed": "Установлен", "missing": "Не установлен", "can_download": "Можно скачать", "engine_missing": "{engine} не установлен", "checking": "Проверка…",
        "unavailable": "Недоступен в этой версии Windows", "first_use": "Подготовится при первом OCR", "engine_first": "Сначала установите движок",
        "ocr_engine": "OCR-движок", "runtime": "Нейросетевой runtime", "detector": "Поиск и ориентация текста", "recognition": "Распознавание",
        "loading": "Загрузка списка пакетов…", "load_error": "Не удалось загрузить список: ", "no_match": "По запросу ничего не найдено", "no_packages": "Пакеты не найдены",
        "no_selection": "Отметьте хотя бы один язык.", "already": "{engine} уже установлен.", "still": "Проверка {engine} ещё выполняется. Подождите немного.",
        "win_confirm": "Установить выбранные OCR-компоненты Windows?\n\nБудет запрошено разрешение администратора. Устанавливается только OCR без клавиатуры и раскладки.",
        "easy_prompt": "Сначала нужно установить EasyOCR. Запустить установку движка?", "argos_installed": "Выбранные направления Argos установлены.",
        "highlight": "Выделите установленные строки.", "remove_confirm": "Удалить пакеты Argos: {packages}?\n\nЭти направления перестанут работать офлайн.", "removed": "Выбранные пакеты Argos удалены.",
        "preparing": "Подготовка…", "canceling": "Отмена…", "install_failed": "Не удалось установить языковые пакеты:\n", "ready": "Выбранные пакеты готовы.", "canceled": "Отменено",
        "tess_down": "Tesseract: загрузка языков…", "win_wait": "Windows OCR: ожидание разрешения администратора…", "win_done": "Windows OCR: готово",
        "win_installing": "Windows OCR: установка {language} ({current}/{total})…",
        "win_checking": "Windows OCR: проверка {language}…",
        "win_verifying": "Windows OCR: подтверждение установки {language}…",
        "easy_down": "EasyOCR: загрузка моделей {language}…", "easy_done": "EasyOCR: готово",
        "ocr_section": "OCR", "translation_section": "Переводчики",
        "engine_not_installed_title": "{engine} не установлен",
        "engine_not_installed_body": "Сначала установите движок. После установки здесь появятся языковые пакеты.",
        "repair_needed": "Требуется восстановление",
        "remove_packages_confirm": "Удалить выбранные пакеты {engine}: {packages}?",
        "easy_shared_removal": "EasyOCR использует общие модели для нескольких языков. Удаление пакета затронет: {packages}.",
        "packages_removed": "Выбранные языковые пакеты {engine} удалены.",
        "remove_failed": "Не удалось удалить языковые пакеты:\n",
        "win_removing": "Windows OCR: удаление {language} ({current}/{total})…",
        "win_rolling_back": "Windows OCR: отмена и удаление незавершённых пакетов…",
    },
    "es": {
        "intro": "Instala aquí idiomas OCR o direcciones sin conexión de Argos. Los paquetes se descargan por adelantado.",
        "refresh": "Actualizar", "windows_note": "Muestra los idiomas OCR de Windows. Instala solo OCR sin añadir un teclado.",
        "install_selected": "Instalar seleccionados", "windows_settings": "Configuración de Windows", "tesseract_note": "Marca idiomas para descargarlos en la carpeta tessdata local.",
        "install_engine": "Instalar motor", "easyocr_note": "Marca idiomas para descargar modelos EasyOCR. Se añade inglés como reserva.",
        "remove_engine": "Eliminar motor",
        "remove_engine_tooltip": "Eliminar el motor {engine} instalado en este equipo.",
        "hymt_note": "Hy-MT es un único modelo local de traducción, no paquetes por idioma. Instálalo aquí y aparecerá en la lista de traductores.",
        "translation_engine": "Motor de traducción", "local_model": "Modelo local",
        "rapidocr_note": 'PP-OCRv5 funciona localmente. La instalación incluye modelos para inglés y las escrituras cirílica, árabe, latina y china. El idioma de reconocimiento selecciona el modelo; no se descarga nada durante el OCR.',
        "component": "Componente", "package": "Paquete", "status": "Estado", "argos_note": "Se muestran todos los paquetes Argos. Los pares sin inglés usan dos paquetes a través del inglés.",
        "remove_highlighted": "Eliminar resaltados", "direction": "Dirección", "search": "Buscar: ruso, ru, en→ru…", "language": "Idioma",
        "installed": "Instalado", "missing": "No instalado", "can_download": "Disponible", "engine_missing": "Falta {engine}", "checking": "Comprobando…",
        "unavailable": "No disponible en esta versión de Windows", "first_use": "Se preparará en el primer OCR", "engine_first": "Instala primero el motor",
        "ocr_engine": "Motor OCR", "runtime": "Entorno neuronal", "detector": "Detección y orientación", "recognition": "Reconocimiento",
        "loading": "Cargando lista de paquetes…", "load_error": "No se pudo cargar la lista: ", "no_match": "No hay paquetes coincidentes", "no_packages": "No se encontraron paquetes",
        "no_selection": "Marca al menos un idioma.", "already": "{engine} ya está instalado.", "still": "Todavía se está comprobando {engine}. Espera un momento.",
        "win_confirm": "¿Instalar los componentes OCR de Windows seleccionados?\n\nSe solicitará permiso de administrador. Solo se instala OCR, sin teclado ni distribución.",
        "easy_prompt": "Primero debes instalar EasyOCR. ¿Iniciar la instalación?", "argos_installed": "Las direcciones de Argos seleccionadas están instaladas.",
        "highlight": "Resalta filas instaladas.", "remove_confirm": "¿Eliminar paquetes Argos: {packages}?\n\nEstas direcciones dejarán de funcionar sin conexión.", "removed": "Se eliminaron los paquetes Argos seleccionados.",
        "preparing": "Preparando…", "canceling": "Cancelando…", "install_failed": "No se pudieron instalar los paquetes:\n", "ready": "Los paquetes seleccionados están listos.", "canceled": "Cancelado",
        "tess_down": "Tesseract: descargando idiomas…", "win_wait": "Windows OCR: esperando permiso de administrador…", "win_done": "Windows OCR: listo",
        "win_installing": "Windows OCR: instalando {language} ({current}/{total})…",
        "win_checking": "Windows OCR: comprobando {language}…",
        "win_verifying": "Windows OCR: verificando {language}…",
        "easy_down": "EasyOCR: descargando modelos de {language}…", "easy_done": "EasyOCR: listo",
        "ocr_section": "OCR", "translation_section": "Traducción",
        "engine_not_installed_title": "{engine} no está instalado",
        "engine_not_installed_body": "Instala primero el motor. Los paquetes de idioma aparecerán aquí después.",
        "repair_needed": "Requiere reparación",
        "remove_packages_confirm": "¿Eliminar los paquetes seleccionados de {engine}: {packages}?",
        "easy_shared_removal": "EasyOCR comparte modelos entre idiomas. Eliminar este paquete afecta a: {packages}.",
        "packages_removed": "Se eliminaron los paquetes de idioma seleccionados de {engine}.",
        "remove_failed": "No se pudieron eliminar los paquetes:\n",
        "win_removing": "Windows OCR: eliminando {language} ({current}/{total})…",
        "win_rolling_back": "Windows OCR: cancelando y eliminando paquetes incompletos…",
    },
    "de": {
        "intro": "Installiere hier OCR-Sprachen oder Argos-Offline-Richtungen. Pakete werden vorab heruntergeladen.",
        "refresh": "Aktualisieren", "windows_note": "Zeigt Windows-OCR-Sprachen. Installiert nur OCR ohne zusätzliche Tastatur.",
        "install_selected": "Ausgewählte installieren", "windows_settings": "Windows-Einstellungen", "tesseract_note": "Markiere Sprachen für den lokalen tessdata-Ordner.",
        "install_engine": "Engine installieren", "easyocr_note": "Markiere Sprachen für EasyOCR-Modelle. Englisch wird als Reserve ergänzt.",
        "remove_engine": "Engine entfernen",
        "remove_engine_tooltip": "Die installierte {engine}-Engine von diesem Rechner löschen.",
        "hymt_note": "Hy-MT ist ein einzelnes lokales Übersetzungsmodell, keine Sprachpakete. Hier installieren, dann erscheint es in der Übersetzerliste.",
        "translation_engine": "Übersetzungs-Engine", "local_model": "Lokales Modell",
        "rapidocr_note": 'PP-OCRv5 arbeitet lokal. Die Installation enthält Modelle für Englisch, Kyrillisch, Arabisch, Lateinisch und Chinesisch. Die Erkennungssprache bestimmt das Modell; während der OCR wird nichts heruntergeladen.',
        "component": "Komponente", "package": "Paket", "status": "Status", "argos_note": "Alle Argos-Pakete werden angezeigt. Nicht englische Paare verwenden zwei Pakete über Englisch.",
        "remove_highlighted": "Markierte entfernen", "direction": "Richtung", "search": "Suchen: Russisch, ru, en→ru…", "language": "Sprache",
        "installed": "Installiert", "missing": "Nicht installiert", "can_download": "Verfügbar", "engine_missing": "{engine} fehlt", "checking": "Prüfung…",
        "unavailable": "In dieser Windows-Version nicht verfügbar", "first_use": "Beim ersten OCR vorbereitet", "engine_first": "Zuerst die Engine installieren",
        "ocr_engine": "OCR-Engine", "runtime": "Neuronale Laufzeit", "detector": "Texterkennung und Ausrichtung", "recognition": "Erkennung",
        "loading": "Paketliste wird geladen…", "load_error": "Paketliste konnte nicht geladen werden: ", "no_match": "Keine passenden Pakete", "no_packages": "Keine Pakete gefunden",
        "no_selection": "Markiere mindestens eine Sprache.", "already": "{engine} ist bereits installiert.", "still": "{engine} wird noch geprüft. Bitte kurz warten.",
        "win_confirm": "Ausgewählte Windows-OCR-Komponenten installieren?\n\nAdministratorrechte werden angefordert. Nur OCR wird installiert, ohne Tastatur oder Layout.",
        "easy_prompt": "EasyOCR muss zuerst installiert werden. Installation starten?", "argos_installed": "Die ausgewählten Argos-Richtungen sind installiert.",
        "highlight": "Markiere installierte Zeilen.", "remove_confirm": "Argos-Pakete entfernen: {packages}?\n\nDiese Richtungen funktionieren danach nicht mehr offline.", "removed": "Die ausgewählten Argos-Pakete wurden entfernt.",
        "preparing": "Vorbereitung…", "canceling": "Abbruch…", "install_failed": "Sprachpakete konnten nicht installiert werden:\n", "ready": "Die ausgewählten Pakete sind bereit.", "canceled": "Abgebrochen",
        "tess_down": "Tesseract: Sprachen werden geladen…", "win_wait": "Windows OCR: Administratorfreigabe wird erwartet…", "win_done": "Windows OCR: fertig",
        "win_installing": "Windows OCR: {language} wird installiert ({current}/{total})…",
        "win_checking": "Windows OCR: {language} wird geprüft…",
        "win_verifying": "Windows OCR: {language} wird verifiziert…",
        "easy_down": "EasyOCR: Modelle für {language} werden geladen…", "easy_done": "EasyOCR: fertig",
        "ocr_section": "OCR", "translation_section": "Übersetzung",
        "engine_not_installed_title": "{engine} ist nicht installiert",
        "engine_not_installed_body": "Installiere zuerst die Engine. Danach werden die Sprachpakete hier angezeigt.",
        "repair_needed": "Reparatur erforderlich",
        "remove_packages_confirm": "Ausgewählte {engine}-Pakete entfernen: {packages}?",
        "easy_shared_removal": "EasyOCR verwendet gemeinsame Sprachmodelle. Das Entfernen betrifft: {packages}.",
        "packages_removed": "Die ausgewählten {engine}-Sprachpakete wurden entfernt.",
        "remove_failed": "Sprachpakete konnten nicht entfernt werden:\n",
        "win_removing": "Windows OCR: {language} wird entfernt ({current}/{total})…",
        "win_rolling_back": "Windows OCR: Abbruch und Entfernung unvollständiger Pakete…",
    },
    "fr": {
        "intro": "Installez ici les langues OCR ou les directions Argos hors ligne. Les modules sont téléchargés à l’avance.",
        "refresh": "Actualiser", "windows_note": "Affiche les langues OCR Windows. Installe uniquement OCR sans ajouter de clavier.",
        "install_selected": "Installer la sélection", "windows_settings": "Paramètres Windows", "tesseract_note": "Cochez les langues à placer dans le dossier tessdata local.",
        "install_engine": "Installer le moteur", "easyocr_note": "Cochez les langues pour les modèles EasyOCR. L’anglais est ajouté en secours.",
        "remove_engine": "Supprimer le moteur",
        "remove_engine_tooltip": "Supprimer le moteur {engine} installé sur cet ordinateur.",
        "hymt_note": "Hy-MT est un seul modèle de traduction local, pas des modules par langue. Installez-le ici et il apparaît dans la liste des traducteurs.",
        "translation_engine": "Moteur de traduction", "local_model": "Modèle local",
        "rapidocr_note": 'PP-OCRv5 fonctionne localement. L’installation comprend des modèles anglais, cyrillique, arabe, latin et chinois. La langue de reconnaissance détermine le modèle ; aucun téléchargement ne démarre pendant l’OCR.',
        "component": "Composant", "package": "Module", "status": "État", "argos_note": "Tous les modules Argos sont affichés. Les paires sans anglais utilisent deux modules via l’anglais.",
        "remove_highlighted": "Supprimer la sélection", "direction": "Direction", "search": "Rechercher : russe, ru, en→ru…", "language": "Langue",
        "installed": "Installé", "missing": "Non installé", "can_download": "Disponible", "engine_missing": "{engine} manquant", "checking": "Vérification…",
        "unavailable": "Indisponible dans cette version de Windows", "first_use": "Préparé au premier OCR", "engine_first": "Installez d’abord le moteur",
        "ocr_engine": "Moteur OCR", "runtime": "Runtime neuronal", "detector": "Détection et orientation", "recognition": "Reconnaissance",
        "loading": "Chargement de la liste…", "load_error": "Impossible de charger la liste : ", "no_match": "Aucun module correspondant", "no_packages": "Aucun module trouvé",
        "no_selection": "Cochez au moins une langue.", "already": "{engine} est déjà installé.", "still": "{engine} est encore vérifié. Patientez un instant.",
        "win_confirm": "Installer les composants OCR Windows sélectionnés ?\n\nUne autorisation administrateur sera demandée. Seul OCR sera installé, sans clavier ni disposition.",
        "easy_prompt": "EasyOCR doit d’abord être installé. Lancer l’installation ?", "argos_installed": "Les directions Argos sélectionnées sont installées.",
        "highlight": "Sélectionnez des lignes installées.", "remove_confirm": "Supprimer les modules Argos : {packages} ?\n\nCes directions ne fonctionneront plus hors ligne.", "removed": "Les modules Argos sélectionnés ont été supprimés.",
        "preparing": "Préparation…", "canceling": "Annulation…", "install_failed": "Impossible d’installer les modules :\n", "ready": "Les modules sélectionnés sont prêts.", "canceled": "Annulé",
        "tess_down": "Tesseract : téléchargement des langues…", "win_wait": "Windows OCR : attente de l’autorisation administrateur…", "win_done": "Windows OCR : terminé",
        "win_installing": "Windows OCR : installation de {language} ({current}/{total})…",
        "win_checking": "Windows OCR : vérification de {language}…",
        "win_verifying": "Windows OCR : validation de {language}…",
        "easy_down": "EasyOCR : téléchargement des modèles {language}…", "easy_done": "EasyOCR : terminé",
        "ocr_section": "OCR", "translation_section": "Traduction",
        "engine_not_installed_title": "{engine} n’est pas installé",
        "engine_not_installed_body": "Installez d’abord le moteur. Les modules de langue apparaîtront ensuite ici.",
        "repair_needed": "Réparation requise",
        "remove_packages_confirm": "Supprimer les modules {engine} sélectionnés : {packages} ?",
        "easy_shared_removal": "EasyOCR partage ses modèles entre plusieurs langues. La suppression affecte : {packages}.",
        "packages_removed": "Les modules linguistiques {engine} sélectionnés ont été supprimés.",
        "remove_failed": "Impossible de supprimer les modules :\n",
        "win_removing": "Windows OCR : suppression de {language} ({current}/{total})…",
        "win_rolling_back": "Windows OCR : annulation et suppression des modules incomplets…",
    },
    "zh": {
        "intro": "在此安装 OCR 语言或 Argos 离线翻译方向。语言包会提前下载，不会在识别或翻译时临时下载。",
        "refresh": "刷新", "windows_note": "显示 Windows 可用的 OCR 语言。只安装 OCR 组件，不添加键盘。",
        "install_selected": "安装所选项", "windows_settings": "Windows 设置", "tesseract_note": "勾选要下载到本地 tessdata 文件夹的语言。",
        "install_engine": "安装引擎", "easyocr_note": "勾选要预下载的 EasyOCR 模型。英语模型会作为备用模型。",
        "remove_engine": "卸载引擎",
        "remove_engine_tooltip": "从这台电脑上删除已安装的 {engine} 引擎。",
        "hymt_note": "Hy-MT 是一个本地翻译模型，而不是按语言划分的语言包。在这里安装后，它会出现在翻译器列表中。",
        "translation_engine": "翻译引擎", "local_model": "本地模型",
        "rapidocr_note": 'PP-OCRv5 在本地运行。安装时会下载英语、西里尔文、阿拉伯文、拉丁文和中文模型，并根据识别语言选择模型。识别过程中不会下载文件。',
        "component": "组件", "package": "语言包", "status": "状态", "argos_note": "显示所有 Argos 语言包。两个非英语语言之间需要通过英语使用两个语言包。",
        "remove_highlighted": "删除高亮项", "direction": "方向", "search": "搜索：俄语、ru、en→ru…", "language": "语言",
        "installed": "已安装", "missing": "未安装", "can_download": "可下载", "engine_missing": "未安装 {engine}", "checking": "正在检查…",
        "unavailable": "此 Windows 版本不可用", "first_use": "首次 OCR 时准备", "engine_first": "请先安装引擎",
        "ocr_engine": "OCR 引擎", "runtime": "神经网络运行时", "detector": "文本检测与方向", "recognition": "识别",
        "loading": "正在加载语言包列表…", "load_error": "无法加载语言包列表：", "no_match": "没有匹配的语言包", "no_packages": "未找到语言包",
        "no_selection": "请至少勾选一种语言。", "already": "{engine} 已安装。", "still": "仍在检查 {engine}，请稍候。",
        "win_confirm": "安装所选 Windows OCR 组件？\n\n系统将请求管理员权限。只安装 OCR 组件，不添加键盘或输入法布局。",
        "easy_prompt": "需要先安装 EasyOCR。是否开始安装？", "argos_installed": "所选 Argos 翻译方向已安装。",
        "highlight": "请高亮已安装项。", "remove_confirm": "删除 Argos 语言包：{packages}？\n\n这些方向将无法继续离线使用。", "removed": "所选 Argos 语言包已删除。",
        "preparing": "正在准备…", "canceling": "正在取消…", "install_failed": "无法安装语言包：\n", "ready": "所选语言包已准备就绪。", "canceled": "已取消",
        "tess_down": "Tesseract：正在下载语言…", "win_wait": "Windows OCR：正在等待管理员授权…", "win_done": "Windows OCR：完成",
        "win_installing": "Windows OCR：正在安装 {language}（{current}/{total}）…",
        "win_checking": "Windows OCR：正在检查 {language}…",
        "win_verifying": "Windows OCR：正在验证 {language}…",
        "easy_down": "EasyOCR：正在下载 {language} 模型…", "easy_done": "EasyOCR：完成",
        "ocr_section": "OCR", "translation_section": "翻译",
        "engine_not_installed_title": "未安装 {engine}",
        "engine_not_installed_body": "请先安装引擎。安装完成后，语言包会显示在这里。",
        "repair_needed": "需要修复",
        "remove_packages_confirm": "删除所选 {engine} 语言包：{packages}？",
        "easy_shared_removal": "EasyOCR 的多种语言共用模型。删除此语言包将影响：{packages}。",
        "packages_removed": "已删除所选 {engine} 语言包。",
        "remove_failed": "无法删除语言包：\n",
        "win_removing": "Windows OCR：正在删除 {language}（{current}/{total}）…",
        "win_rolling_back": "Windows OCR：正在取消并删除未完成的语言包…",
    },

    'pt': {'intro': 'Instale aqui os idiomas de OCR e os pares de tradução offline do Argos. Os pacotes são '
              'baixados antecipadamente, não durante o reconhecimento ou a tradução.',
     'refresh': 'Atualizar',
     'windows_note': 'Mostra os idiomas de OCR disponíveis em Windows. Instale apenas OCR sem '
                     'adicionar um teclado.',
     'install_selected': 'Instalar selecionados',
     'windows_settings': 'Configurações do Windows',
     'tesseract_note': 'Marque os idiomas para baixar na pasta tessdata local.',
     'install_engine': 'Instalar motor',
     'easyocr_note': 'Marque os idiomas para pré-baixar os modelos EasyOCR. O inglês é adicionado como '
                     'alternativa.',
     'remove_engine': 'Remover motor',
     'remove_engine_tooltip': 'Exclua o mecanismo {engine} instalado deste computador.',
     'hymt_note': 'Hy-MT é um modelo de tradução local, não pacotes por idioma. Instale-o aqui e ele '
                  'aparecerá na lista de tradutores.',
     'translation_engine': 'Mecanismo de tradução',
     'local_model': 'Modelo local',
     'rapidocr_note': 'O PP-OCRv5 funciona localmente. A instalação inclui modelos para inglês e as escritas cirílica, árabe, latina e chinesa. O idioma de reconhecimento seleciona o modelo; nada é baixado durante o OCR.',
     'component': 'Componente',
     'package': 'Pacote',
     'status': 'Status',
     'argos_note': 'Todos os pacotes Argos disponíveis são exibidos. Pares sem inglês usam dois '
                   'pacotes com inglês como idioma intermediário.',
     'remove_highlighted': 'Remover destacado',
     'direction': 'Par de idiomas',
     'search': 'Pesquisa: Russo, ru, en→ru…',
     'language': 'Idioma',
     'installed': 'Instalado',
     'missing': 'Não instalado',
     'can_download': 'Disponível para baixar',
     'engine_missing': '{engine} ausente',
     'checking': 'Verificando…',
     'unavailable': 'Não disponível nesta versão Windows',
     'first_use': 'Preparado no primeiro OCR',
     'engine_first': 'Instale o motor primeiro',
     'ocr_engine': 'Mecanismo de OCR',
     'runtime': 'Tempo de execução neural',
     'detector': 'Detecção de texto + orientação',
     'recognition': 'Reconhecimento',
     'loading': 'Carregando lista de pacotes…',
     'load_error': 'Não foi possível carregar a lista de pacotes: ',
     'no_match': 'Nenhum pacote corresponde à sua pesquisa',
     'no_packages': 'Nenhum pacote encontrado',
     'no_selection': 'Marque pelo menos um idioma para instalar.',
     'already': '{engine} já está instalado.',
     'still': '{engine} ainda está sendo verificado. Por favor, espere um momento.',
     'win_confirm': 'Instalar componentes Windows OCR selecionados?\n'
                    '\n'
                    'A permissão do administrador será solicitada. Apenas o OCR está instalado; nenhum '
                    'teclado ou layout de entrada é adicionado.',
     'easy_prompt': 'EasyOCR deve ser instalado primeiro. Iniciar a instalação do motor?',
     'argos_installed': 'Os pares de idiomas Argos selecionados foram instalados.',
     'highlight': 'Destaque uma ou mais linhas instaladas.',
     'remove_confirm': 'Remover os pacotes Argos: {packages}?\n'
                       '\n'
                       'Esses pares de idiomas não funcionarão mais offline.',
     'removed': 'Pacotes Argos selecionados foram removidos.',
     'preparing': 'Preparando…',
     'canceling': 'Cancelando…',
     'install_failed': 'Falha ao instalar pacotes de idiomas:\n',
     'ready': 'Os pacotes de idiomas selecionados estão prontos.',
     'canceled': 'Cancelado',
     'tess_down': 'Tesseract: baixando idiomas…',
     'win_wait': 'Windows OCR: aguardando permissão do administrador…',
     'win_done': 'Windows OCR: concluído',
     'win_installing': 'Windows OCR: instalando {language} ({current}/{total})…',
     'win_checking': 'Windows OCR: verificando {language}…',
     'win_verifying': 'Windows OCR: verificando {language}…',
     'easy_down': 'EasyOCR: baixando modelos {language} …',
     'easy_done': 'EasyOCR: concluído',
     'ocr_section': 'OCR',
     'translation_section': 'Tradução',
     'engine_not_installed_title': '{engine} não está instalado',
     'engine_not_installed_body': 'Instale o motor primeiro. Os pacotes de idiomas aparecerão aqui '
                                  'após a instalação.',
     'repair_needed': 'Precisa de reparo',
     'remove_packages_confirm': 'Remover pacotes {engine} selecionados: {packages}?',
     'easy_shared_removal': 'EasyOCR compartilha modelos entre idiomas. A remoção deste pacote afeta: '
                            '{packages}.',
     'packages_removed': 'Os pacotes de idiomas {engine} selecionados foram removidos.',
     'remove_failed': 'Falha ao remover pacotes de idiomas:\n',
     'win_removing': 'Windows OCR: removendo {language} ({current}/{total})…',
     'win_rolling_back': 'Windows OCR: cancelando e removendo pacotes incompletos…'},
    'it': {'intro': 'Installa qui le lingue OCR e le coppie di traduzione offline Argos. I pacchetti vengono '
              'scaricati prima dell’uso, non durante il riconoscimento o la traduzione.',
     'refresh': 'Aggiorna',
     'windows_note': 'Mostra le lingue OCR disponibili in Windows. Installa solo OCR senza aggiungere '
                     'una tastiera.',
     'install_selected': 'Installa selezionati',
     'windows_settings': 'Impostazioni di Windows',
     'tesseract_note': 'Seleziona le lingue da scaricare nella cartella tessdata locale.',
     'install_engine': 'Installa motore',
     'easyocr_note': "Seleziona le lingue per prescaricare i modelli EasyOCR. L'inglese viene aggiunto "
                     'come fallback.',
     'remove_engine': 'Rimuovi motore',
     'remove_engine_tooltip': 'Elimina il motore {engine} installato da questo computer.',
     'hymt_note': 'Hy-MT è un modello di traduzione locale, non pacchetti per lingua. Installalo qui e '
                  "apparirà nell'elenco dei traduttori.",
     'translation_engine': 'Motore di traduzione',
     'local_model': 'Modello locale',
     'rapidocr_note': 'PP-OCRv5 funziona in locale. L’installazione include modelli per inglese e scritture cirillica, araba, latina e cinese. La lingua di riconoscimento seleziona il modello; durante l’OCR non viene scaricato nulla.',
     'component': 'Componente',
     'package': 'Pacchetto',
     'status': 'Stato',
     'argos_note': 'Sono mostrati tutti i pacchetti Argos disponibili. Le coppie senza inglese usano '
                   'due pacchetti con l’inglese come lingua intermedia.',
     'remove_highlighted': 'Rimuovi evidenziato',
     'direction': 'Coppia di lingue',
     'search': 'Cerca: russo, ru, en→ru…',
     'language': 'Lingua',
     'installed': 'Installato',
     'missing': 'Non installato',
     'can_download': 'Scaricabile',
     'engine_missing': '{engine} mancante',
     'checking': 'Controllo…',
     'unavailable': 'Non disponibile su questa build Windows',
     'first_use': 'Preparato sul primo OCR',
     'engine_first': 'Installare prima il motore',
     'ocr_engine': "Motore dell'OCR",
     'runtime': 'Tempo di esecuzione neurale',
     'detector': 'Rilevamento testo + orientamento',
     'recognition': 'Riconoscimento',
     'loading': 'Caricamento elenco pacchetti...',
     'load_error': "Impossibile caricare l'elenco dei pacchetti: ",
     'no_match': 'Nessun pacchetto corrisponde alla tua ricerca',
     'no_packages': 'Nessun pacchetto trovato',
     'no_selection': 'Seleziona almeno una lingua da installare.',
     'already': '{engine} è già installato.',
     'still': '{engine} è ancora in fase di controllo. Per favore aspetta un momento.',
     'win_confirm': 'Installare i componenti Windows OCR selezionati?\n'
                    '\n'
                    "Verrà richiesta l'autorizzazione dell'amministratore. È installato solo l'OCR; "
                    'non viene aggiunta alcuna tastiera o layout di input.',
     'easy_prompt': "EasyOCR deve essere installato per primo. Avviare l'installazione del motore?",
     'argos_installed': 'Le coppie di lingue Argos selezionate sono state installate.',
     'highlight': 'Evidenzia una o più righe installate.',
     'remove_confirm': 'Rimuovere i pacchetti Argos: {packages}?\n'
                       '\n'
                       'Queste coppie di lingue non funzioneranno più offline.',
     'removed': 'I pacchetti Argos selezionati sono stati rimossi.',
     'preparing': 'Preparazione…',
     'canceling': 'Annullamento…',
     'install_failed': 'Impossibile installare i pacchetti di lingue:\n',
     'ready': 'I pacchetti lingua selezionati sono pronti.',
     'canceled': 'Annullato',
     'tess_down': 'Tesseract: download delle lingue…',
     'win_wait': "Windows OCR: in attesa dell'autorizzazione dell'amministratore…",
     'win_done': 'Windows OCR: fatto',
     'win_installing': 'Windows OCR: installazione di {language} ({current}/{total})...',
     'win_checking': 'Windows OCR: controllo {language}…',
     'win_verifying': 'Windows OCR: verifica {language}...',
     'easy_down': 'EasyOCR: download dei modelli {language} …',
     'easy_done': 'EasyOCR: fatto',
     'ocr_section': 'OCR',
     'translation_section': 'Traduzione',
     'engine_not_installed_title': '{engine} non è installato',
     'engine_not_installed_body': 'Installare prima il motore. I pacchetti lingua verranno '
                                  "visualizzati qui dopo l'installazione.",
     'repair_needed': 'Necessita di riparazione',
     'remove_packages_confirm': 'Rimuovi i pacchetti {engine} selezionati: {packages}?',
     'easy_shared_removal': 'EasyOCR condivide i modelli tra le lingue. La rimozione di questo '
                            'pacchetto influisce su: {packages}.',
     'packages_removed': 'I pacchetti lingua {engine} selezionati sono stati rimossi.',
     'remove_failed': 'Impossibile rimuovere i pacchetti di lingue:\n',
     'win_removing': 'Windows OCR: rimozione di {language} ({current}/{total})…',
     'win_rolling_back': 'Windows OCR: annullamento e rimozione pacchetti incompleti…'},

    'ar': {'intro': 'ثبّت هنا لغات OCR أو اتجاهات الترجمة دون اتصال في Argos. تُنزَّل الحزم مسبقًا، وليس '
              'أثناء التعرف على النص أو الترجمة.',
     'refresh': 'تحديث القائمة',
     'windows_note': 'يعرض لغات OCR المتاحة في Windows. يمكنك تثبيت OCR فقط دون إضافة لوحة مفاتيح.',
     'install_selected': 'تثبيت المحدد',
     'windows_settings': 'إعدادات Windows',
     'tesseract_note': 'حدد اللغات لتنزيلها إلى مجلد tessdata المحلي.',
     'install_engine': 'تثبيت المحرك',
     'easyocr_note': 'حدد اللغات لتنزيل نماذج EasyOCR مسبقًا. تُضاف الإنجليزية كلغة احتياطية.',
     'remove_engine': 'إزالة المحرك',
     'remove_engine_tooltip': 'حذف محرك {engine} المثبت من هذا الكمبيوتر.',
     'hymt_note': 'Hy-MT نموذج ترجمة محلي واحد، وليس حزمًا منفصلة لكل لغة. ثبّته هنا ليظهر في قائمة '
                  'المترجمين.',
     'translation_engine': 'محرك الترجمة',
     'local_model': 'النموذج المحلي',
     'rapidocr_note': 'يعمل PP-OCRv5 محليًا. يتضمن التثبيت نماذج للإنجليزية والسيريلية والعربية واللاتينية والصينية. تُختار النماذج وفق لغة التعرف؛ لا يبدأ تنزيل أثناء التعرف على النص.',
     'component': 'المكوّن',
     'package': 'الحزمة',
     'status': 'الحالة',
     'argos_note': 'تُعرض جميع حزم Argos المتاحة. تستخدم أزواج اللغات غير الإنجليزية حزمتين عبر '
                   'الإنجليزية.',
     'remove_highlighted': 'إزالة الصفوف المحددة',
     'direction': 'الاتجاه',
     'search': 'ابحث: العربية، ar، en→ar…',
     'language': 'اللغة',
     'installed': 'مثبتة',
     'missing': 'غير مثبتة',
     'can_download': 'متاحة للتنزيل',
     'engine_missing': 'المحرك {engine} غير مثبت',
     'checking': 'جارٍ التحقق…',
     'unavailable': 'غير متاحة في هذا الإصدار من Windows',
     'first_use': 'تُجهَّز عند أول استخدام لـ OCR',
     'engine_first': 'ثبّت المحرك أولًا',
     'ocr_engine': 'محرك التعرف على النص',
     'runtime': 'بيئة التشغيل العصبية',
     'detector': 'اكتشاف النص واتجاهه',
     'recognition': 'التعرف على النص',
     'loading': 'جارٍ تحميل قائمة الحزم…',
     'load_error': 'تعذر تحميل قائمة الحزم: ',
     'no_match': 'لا توجد حزم تطابق البحث',
     'no_packages': 'لم يُعثر على حزم',
     'no_selection': 'حدد لغة واحدة على الأقل للتثبيت.',
     'already': 'المحرك {engine} مثبت بالفعل.',
     'still': 'لا يزال التحقق من {engine} جاريًا. انتظر قليلًا.',
     'win_confirm': 'هل تريد تثبيت مكونات Windows OCR المحددة؟\n'
                    '\n'
                    'سيُطلب إذن المسؤول. يُثبَّت OCR فقط؛ لا تُضاف لوحة مفاتيح أو طريقة إدخال.',
     'easy_prompt': 'يجب تثبيت EasyOCR أولًا. هل تريد بدء تثبيت المحرك؟',
     'argos_installed': 'تم تثبيت اتجاهات Argos المحددة.',
     'highlight': 'حدد صفًا مثبتًا واحدًا أو أكثر.',
     'remove_confirm': 'هل تريد إزالة حزم Argos: {packages}؟\n'
                       '\n'
                       'لن تعمل هذه الاتجاهات دون اتصال بعد ذلك.',
     'removed': 'تمت إزالة حزم Argos المحددة.',
     'preparing': 'جارٍ التجهيز…',
     'canceling': 'جارٍ الإلغاء…',
     'install_failed': 'تعذر تثبيت حزم اللغات:\n',
     'ready': 'حزم اللغات المحددة جاهزة.',
     'canceled': 'أُلغي',
     'tess_down': 'Tesseract: جارٍ تنزيل اللغات…',
     'win_wait': 'Windows OCR: بانتظار إذن المسؤول…',
     'win_done': 'Windows OCR: اكتمل',
     'win_installing': 'Windows OCR: جارٍ تثبيت {language} \u200f({current}/{total})…',
     'win_checking': 'Windows OCR: جارٍ فحص {language}…',
     'win_verifying': 'Windows OCR: جارٍ التحقق من {language}…',
     'easy_down': 'EasyOCR: جارٍ تنزيل نماذج {language}…',
     'easy_done': 'EasyOCR: اكتمل',
     'ocr_section': 'OCR',
     'translation_section': 'الترجمة',
     'engine_not_installed_title': 'المحرك {engine} غير مثبت',
     'engine_not_installed_body': 'ثبّت المحرك أولًا. ستظهر حزم اللغات هنا بعد التثبيت.',
     'repair_needed': 'تحتاج إلى إصلاح',
     'remove_packages_confirm': 'هل تريد إزالة حزم {engine} المحددة: {packages}؟',
     'easy_shared_removal': 'يشارك EasyOCR النماذج بين اللغات. تؤثر إزالة هذه الحزمة على: {packages}.',
     'packages_removed': 'تمت إزالة حزم لغات {engine} المحددة.',
     'remove_failed': 'تعذرت إزالة حزم اللغات:\n',
     'win_removing': 'Windows OCR: جارٍ إزالة {language} \u200f({current}/{total})…',
     'win_rolling_back': 'Windows OCR: جارٍ الإلغاء وإزالة الحزم غير المكتملة…'},

    'tr': {'intro': 'OCR dillerini veya Argos çevrimdışı yönlerini buradan kurun. Paketler tanıma veya '
              'çeviri sırasında değil, önceden indirilir.',
     'refresh': 'Yenile',
     'windows_note': "Windows'taki OCR dillerini gösterir. Klavye eklemeden yalnızca OCR "
                     'kurabilirsiniz.',
     'install_selected': 'Seçilenleri kur',
     'windows_settings': 'Windows ayarları',
     'tesseract_note': 'Yerel tessdata klasörüne indirilecek dilleri işaretleyin.',
     'install_engine': 'Motoru kur',
     'easyocr_note': 'EasyOCR modellerini önceden indirmek için dilleri işaretleyin. İngilizce yedek '
                     'olarak eklenir.',
     'remove_engine': 'Motoru kaldır',
     'remove_engine_tooltip': 'Kurulu {engine} motorunu bu bilgisayardan siler.',
     'hymt_note': 'Hy-MT dil başına paket değil, tek bir yerel çeviri modelidir. Buradan kurunca '
                  'çevirmen listesinde görünür.',
     'translation_engine': 'Çeviri motoru',
     'local_model': 'Yerel model',
     'rapidocr_note': 'PP-OCRv5 yerel olarak çalışır. Kurulum İngilizce, Kiril, Arap, Latin ve Çin yazıları için modeller içerir. Model, tanıma diline göre seçilir; OCR sırasında indirme yapılmaz.',
     'component': 'Bileşen',
     'package': 'Paket',
     'status': 'Durum',
     'argos_note': 'Tüm mevcut Argos paketleri gösterilir. İngilizce dışındaki çiftler İngilizce '
                   'üzerinden iki paket kullanır.',
     'remove_highlighted': 'Vurgulananları kaldır',
     'direction': 'Yön',
     'search': 'Ara: Türkçe, tr, en→tr…',
     'language': 'Dil',
     'installed': 'Kurulu',
     'missing': 'Eksik',
     'can_download': 'İndirilebilir',
     'engine_missing': '{engine} eksik',
     'checking': 'Denetleniyor…',
     'unavailable': 'Bu Windows sürümünde yok',
     'first_use': "İlk OCR'da hazırlanır",
     'engine_first': 'Önce motoru kurun',
     'ocr_engine': 'OCR motoru',
     'runtime': 'Sinir ağı ortamı',
     'detector': 'Metin algılama + yön',
     'recognition': 'Tanıma',
     'loading': 'Paket listesi yükleniyor…',
     'load_error': 'Paket listesi yüklenemedi: ',
     'no_match': 'Aramanıza uygun paket yok',
     'no_packages': 'Paket bulunamadı',
     'no_selection': 'Kurmak için en az bir dil işaretleyin.',
     'already': '{engine} zaten kurulu.',
     'still': '{engine} hâlâ denetleniyor. Biraz bekleyin.',
     'win_confirm': 'Seçili Windows OCR bileşenleri kurulsun mu?\n'
                    '\n'
                    'Yönetici izni istenir. Yalnızca OCR kurulur; klavye veya giriş düzeni eklenmez.',
     'easy_prompt': 'Önce EasyOCR kurulmalıdır. Motor kurulumu başlatılsın mı?',
     'argos_installed': 'Seçili Argos yönleri kuruldu.',
     'highlight': 'Bir veya daha fazla kurulu satırı vurgulayın.',
     'remove_confirm': 'Argos paketleri kaldırılsın mı: {packages}?\n'
                       '\n'
                       'Bu yönler artık çevrimdışı çalışmaz.',
     'removed': 'Seçili Argos paketleri kaldırıldı.',
     'preparing': 'Hazırlanıyor…',
     'canceling': 'İptal ediliyor…',
     'install_failed': 'Dil paketleri kurulamadı:\n',
     'ready': 'Seçili dil paketleri hazır.',
     'canceled': 'İptal edildi',
     'tess_down': 'Tesseract: diller indiriliyor…',
     'win_wait': 'Windows OCR: yönetici izni bekleniyor…',
     'win_done': 'Windows OCR: tamamlandı',
     'win_installing': 'Windows OCR: {language} kuruluyor ({current}/{total})…',
     'win_checking': 'Windows OCR: {language} denetleniyor…',
     'win_verifying': 'Windows OCR: {language} doğrulanıyor…',
     'easy_down': 'EasyOCR: {language} modelleri indiriliyor…',
     'easy_done': 'EasyOCR: tamamlandı',
     'ocr_section': 'OCR',
     'translation_section': 'Çeviri',
     'engine_not_installed_title': '{engine} kurulu değil',
     'engine_not_installed_body': 'Önce motoru kurun. Kurulumdan sonra dil paketleri burada görünür.',
     'repair_needed': 'Onarım gerekli',
     'remove_packages_confirm': 'Seçili {engine} paketleri kaldırılsın mı: {packages}?',
     'easy_shared_removal': 'EasyOCR diller arasında model paylaşır. Bu paketin kaldırılması şunları '
                            'etkiler: {packages}.',
     'packages_removed': 'Seçili {engine} dil paketleri kaldırıldı.',
     'remove_failed': 'Dil paketleri kaldırılamadı:\n',
     'win_removing': 'Windows OCR: {language} kaldırılıyor ({current}/{total})…',
     'win_rolling_back': 'Windows OCR: iptal edilip eksik paketler kaldırılıyor…'},
    'hi': {'intro': 'OCR भाषाएँ या Argos ऑफ़लाइन अनुवाद दिशाएँ यहाँ इंस्टॉल करें। पैकेज पहले डाउनलोड होते '
              'हैं, पहचान या अनुवाद के दौरान नहीं।',
     'refresh': 'ताज़ा करें',
     'windows_note': 'Windows में उपलब्ध OCR भाषाएँ दिखाता है। कीबोर्ड जोड़े बिना सिर्फ़ OCR इंस्टॉल '
                     'करें।',
     'install_selected': 'चुने इंस्टॉल करें',
     'windows_settings': 'Windows सेटिंग्स',
     'tesseract_note': 'स्थानीय tessdata फ़ोल्डर में डाउनलोड की भाषाएँ चुनें।',
     'install_engine': 'इंजन इंस्टॉल करें',
     'easyocr_note': 'EasyOCR मॉडल पहले डाउनलोड करने के लिए भाषाएँ चुनें। अंग्रेज़ी बैकअप में जुड़ती '
                     'है।',
     'remove_engine': 'इंजन हटाएँ',
     'remove_engine_tooltip': 'इस कंप्यूटर से इंस्टॉल {engine} इंजन हटाएँ।',
     'hymt_note': 'Hy-MT अलग भाषा पैकेज नहीं, एक स्थानीय अनुवाद मॉडल है। यहाँ इंस्टॉल करें, फिर '
                  'अनुवादक सूची में दिखेगा।',
     'translation_engine': 'अनुवाद इंजन',
     'local_model': 'स्थानीय मॉडल',
     'rapidocr_note': 'PP-OCRv5 स्थानीय रूप से चलता है। स्थापना में अंग्रेज़ी, सिरिलिक, अरबी, लैटिन और चीनी मॉडल शामिल हैं। पहचान की भाषा के अनुसार मॉडल चुना जाता है; OCR के दौरान कुछ डाउनलोड नहीं होता।',
     'component': 'घटक',
     'package': 'पैकेज',
     'status': 'स्थिति',
     'argos_note': 'सभी उपलब्ध Argos पैकेज दिखते हैं। अन्य भाषा जोड़ियाँ अंग्रेज़ी के रास्ते दो पैकेज '
                   'उपयोग करती हैं।',
     'remove_highlighted': 'चुनी पंक्तियाँ हटाएँ',
     'direction': 'दिशा',
     'search': 'खोजें: हिन्दी, hi, en→hi…',
     'language': 'भाषा',
     'installed': 'इंस्टॉल है',
     'missing': 'उपलब्ध नहीं',
     'can_download': 'डाउनलोड कर सकते हैं',
     'engine_missing': '{engine} नहीं है',
     'checking': 'जाँच हो रही है…',
     'unavailable': 'इस Windows संस्करण में नहीं है',
     'first_use': 'पहले OCR में तैयार होगा',
     'engine_first': 'पहले इंजन इंस्टॉल करें',
     'ocr_engine': 'OCR इंजन',
     'runtime': 'न्यूरल रनटाइम',
     'detector': 'टेक्स्ट खोज + दिशा',
     'recognition': 'पहचान',
     'loading': 'पैकेज सूची लोड हो रही है…',
     'load_error': 'पैकेज सूची नहीं खुली: ',
     'no_match': 'खोज से मेल खाते पैकेज नहीं हैं',
     'no_packages': 'पैकेज नहीं मिले',
     'no_selection': 'इंस्टॉल करने को कम से कम एक भाषा चुनें।',
     'already': '{engine} पहले से इंस्टॉल है।',
     'still': '{engine} की जाँच जारी है। थोड़ा रुकें।',
     'win_confirm': 'चुने Windows OCR घटक इंस्टॉल करें?\n'
                    '\n'
                    'व्यवस्थापक अनुमति माँगी जाएगी। सिर्फ़ OCR इंस्टॉल होगा; कीबोर्ड या इनपुट लेआउट '
                    'नहीं जुड़ेगा।',
     'easy_prompt': 'पहले EasyOCR इंस्टॉल होना चाहिए। इंजन इंस्टॉल शुरू करें?',
     'argos_installed': 'चुनी Argos दिशाएँ इंस्टॉल हुईं।',
     'highlight': 'एक या अधिक इंस्टॉल पंक्तियाँ चुनें।',
     'remove_confirm': 'Argos पैकेज हटाएँ: {packages}?\n\nये दिशाएँ ऑफ़लाइन नहीं चलेंगी।',
     'removed': 'चुने Argos पैकेज हटा दिए गए।',
     'preparing': 'तैयार हो रहा है…',
     'canceling': 'रद्द हो रहा है…',
     'install_failed': 'भाषा पैकेज इंस्टॉल नहीं हुए:\n',
     'ready': 'चुने भाषा पैकेज तैयार हैं।',
     'canceled': 'रद्द हुआ',
     'tess_down': 'Tesseract: भाषाएँ डाउनलोड हो रही हैं…',
     'win_wait': 'Windows OCR: व्यवस्थापक अनुमति की प्रतीक्षा…',
     'win_done': 'Windows OCR: पूरा हुआ',
     'win_installing': 'Windows OCR: {language} इंस्टॉल हो रहा है ({current}/{total})…',
     'win_checking': 'Windows OCR: {language} जाँच हो रही है…',
     'win_verifying': 'Windows OCR: {language} सत्यापन हो रहा है…',
     'easy_down': 'EasyOCR: {language} मॉडल डाउनलोड हो रहे हैं…',
     'easy_done': 'EasyOCR: पूरा हुआ',
     'ocr_section': 'OCR',
     'translation_section': 'अनुवाद',
     'engine_not_installed_title': '{engine} इंस्टॉल नहीं है',
     'engine_not_installed_body': 'पहले इंजन इंस्टॉल करें। उसके बाद भाषा पैकेज यहाँ दिखेंगे।',
     'repair_needed': 'मरम्मत चाहिए',
     'remove_packages_confirm': 'चुने {engine} पैकेज हटाएँ: {packages}?',
     'easy_shared_removal': 'EasyOCR भाषाओं में मॉडल साझा करता है। यह पैकेज हटाने से प्रभावित होंगे: '
                            '{packages}।',
     'packages_removed': 'चुने {engine} भाषा पैकेज हटा दिए गए।',
     'remove_failed': 'भाषा पैकेज हट नहीं सके:\n',
     'win_removing': 'Windows OCR: {language} हट रहा है ({current}/{total})…',
     'win_rolling_back': 'Windows OCR: रद्द करके अधूरे पैकेज हटा रहा है…'},
    'id': {'intro': 'Pasang bahasa OCR atau arah terjemahan luring Argos di sini. Paket diunduh sebelumnya, '
              'bukan saat pengenalan atau terjemahan.',
     'refresh': 'Segarkan',
     'windows_note': 'Menampilkan bahasa OCR Windows. Pasang OCR saja tanpa menambah papan ketik.',
     'install_selected': 'Pasang pilihan',
     'windows_settings': 'Pengaturan Windows',
     'tesseract_note': 'Centang bahasa untuk diunduh ke folder tessdata lokal.',
     'install_engine': 'Pasang mesin',
     'easyocr_note': 'Centang bahasa untuk mengunduh model EasyOCR sebelumnya. Inggris ditambahkan '
                     'sebagai cadangan.',
     'remove_engine': 'Hapus mesin',
     'remove_engine_tooltip': 'Hapus mesin {engine} terpasang dari komputer ini.',
     'hymt_note': 'Hy-MT adalah satu model terjemahan lokal, bukan paket per bahasa. Pasang di sini '
                  'agar muncul di daftar penerjemah.',
     'translation_engine': 'Mesin terjemahan',
     'local_model': 'Model lokal',
     'rapidocr_note': 'PP-OCRv5 berjalan secara lokal. Instalasi mencakup model Inggris, Kiril, Arab, Latin, dan Mandarin. Model dipilih sesuai bahasa pengenalan; tidak ada unduhan selama OCR.',
     'component': 'Komponen',
     'package': 'Paket',
     'status': 'Status',
     'argos_note': 'Semua paket Argos tersedia ditampilkan. Pasangan non-Inggris memakai dua paket '
                   'melalui Inggris.',
     'remove_highlighted': 'Hapus yang disorot',
     'direction': 'Arah',
     'search': 'Cari: Indonesia, id, en→id…',
     'language': 'Bahasa',
     'installed': 'Terpasang',
     'missing': 'Belum ada',
     'can_download': 'Dapat diunduh',
     'engine_missing': '{engine} belum ada',
     'checking': 'Memeriksa…',
     'unavailable': 'Tidak tersedia di versi Windows ini',
     'first_use': 'Disiapkan saat OCR pertama',
     'engine_first': 'Pasang mesin terlebih dahulu',
     'ocr_engine': 'Mesin OCR',
     'runtime': 'Runtime neural',
     'detector': 'Deteksi teks + orientasi',
     'recognition': 'Pengenalan',
     'loading': 'Memuat daftar paket…',
     'load_error': 'Tidak dapat memuat daftar paket: ',
     'no_match': 'Tidak ada paket cocok dengan pencarian',
     'no_packages': 'Paket tidak ditemukan',
     'no_selection': 'Centang setidaknya satu bahasa untuk dipasang.',
     'already': '{engine} sudah terpasang.',
     'still': '{engine} masih diperiksa. Harap tunggu sebentar.',
     'win_confirm': 'Pasang komponen Windows OCR pilihan?\n'
                    '\n'
                    'Izin administrator akan diminta. Hanya OCR dipasang; tidak ada papan ketik atau '
                    'tata masukan ditambahkan.',
     'easy_prompt': 'EasyOCR harus dipasang dahulu. Mulai pemasangan mesin?',
     'argos_installed': 'Arah Argos pilihan terpasang.',
     'highlight': 'Sorot satu atau beberapa baris terpasang.',
     'remove_confirm': 'Hapus paket Argos: {packages}?\n\nArah ini tidak lagi bekerja luring.',
     'removed': 'Paket Argos pilihan dihapus.',
     'preparing': 'Menyiapkan…',
     'canceling': 'Membatalkan…',
     'install_failed': 'Gagal memasang paket bahasa:\n',
     'ready': 'Paket bahasa pilihan siap.',
     'canceled': 'Dibatalkan',
     'tess_down': 'Tesseract: mengunduh bahasa…',
     'win_wait': 'Windows OCR: menunggu izin administrator…',
     'win_done': 'Windows OCR: selesai',
     'win_installing': 'Windows OCR: memasang {language} ({current}/{total})…',
     'win_checking': 'Windows OCR: memeriksa {language}…',
     'win_verifying': 'Windows OCR: memverifikasi {language}…',
     'easy_down': 'EasyOCR: mengunduh model {language}…',
     'easy_done': 'EasyOCR: selesai',
     'ocr_section': 'OCR',
     'translation_section': 'Terjemahan',
     'engine_not_installed_title': '{engine} belum terpasang',
     'engine_not_installed_body': 'Pasang mesin dahulu. Paket bahasa akan muncul di sini setelah '
                                  'pemasangan.',
     'repair_needed': 'Perlu perbaikan',
     'remove_packages_confirm': 'Hapus paket {engine} pilihan: {packages}?',
     'easy_shared_removal': 'EasyOCR berbagi model antarbahasa. Menghapus paket ini memengaruhi: '
                            '{packages}.',
     'packages_removed': 'Paket bahasa {engine} pilihan dihapus.',
     'remove_failed': 'Gagal menghapus paket bahasa:\n',
     'win_removing': 'Windows OCR: menghapus {language} ({current}/{total})…',
     'win_rolling_back': 'Windows OCR: membatalkan dan menghapus paket tidak lengkap…'},
}


WINDOWS_OCR_RUNTIME_TEXT = {
    "en": {
        "continue_background": "Continue in background",
        "show_progress": "Show",
        "task_installing_short": "Installing",
        "task_packages_short": "Packages",
        "task_busy_help": "Another package operation is running. Your selections are preserved; open its progress or wait for it to finish.",
        "win_component_short": "DISM {percent}%",
        "win_stage": "Step {stage}/4 · Language {current}/{total}",
        "win_time_unknown": "Windows Update controls the remaining time; an exact finish time is not available.",
        "win_activity_recent": "Windows is responding",
        "win_background_info": "Windows downloads the language from Windows Update. Expect 5-20 minutes per language, and expect the percentage to sit still for minutes at a time — that is normal, not a freeze. The work runs as a Windows service, so it continues if you send it to the background, and this window reports the result.",
        "win_download_stage": "Windows Update: {percent}% downloaded",
        "win_quiet": "No progress for {minutes} min. Windows is still responding, but its download may be stalled. You can keep waiting in the background or cancel safely.",
        "win_installing_basic": "Windows is preparing {language} ({current}/{total}). This required language component may take several minutes.",
        "win_installing": "Windows Update is downloading and installing OCR for {language} ({current}/{total}). This may take several minutes.",
        "win_cancel_pending": "Cancel requested. Windows is safely finishing the current component; this can take several minutes.",
        "win_still_working": "Windows Update is still working. Do not turn off the PC.",
        "win_registering": "Windows is registering the new OCR language. This can take a moment…",
        "win_installed_pending_restart": "Windows finished installing the OCR package. {languages} is not available to the app yet — restart Click'n'Translate, or Windows if it still does not appear.",
        "win_error_policy": "Windows Update policy blocked this OCR package. Open Windows settings or contact the system administrator (0x800f0954).",
        "win_error_source": "Windows could not download the OCR package. Check Windows Update, the internet connection, and free disk space, then try again.",
        "win_error_restart": "Windows needs a restart before it can install components. Restart the PC and try again.",
        "win_error_busy": "Windows component servicing is busy — usually Windows Update or another install is running. Wait a minute and try again; no restart is needed.",
        "win_error_generic": "Windows could not finish the OCR package operation. Install pending Windows updates, restart the PC, and try again.",
    },
    "ru": {
        "continue_background": "Продолжить в фоне",
        "show_progress": "Открыть",
        "task_installing_short": "Установка",
        "task_packages_short": "Пакеты",
        "task_busy_help": "Уже выполняется другая операция с пакетами. Выбранные галочки сохранены — откройте её прогресс или дождитесь завершения.",
        "win_component_short": "DISM {percent}%",
        "win_stage": "Этап {stage}/4 · Язык {current}/{total}",
        "win_time_unknown": "Оставшееся время определяет Центр обновления Windows; точное время завершения неизвестно.",
        "win_activity_recent": "Windows отвечает",
        "win_background_info": "Язык скачивает Центр обновления Windows. На один язык обычно уходит 5-20 минут, и проценты подолгу стоят на месте — это нормально, а не зависание. Установку выполняет служба Windows, поэтому она продолжится в фоне, а окно покажет результат.",
        "win_download_stage": "Центр обновления Windows: скачано {percent}%",
        "win_quiet": "Нет прогресса {minutes} мин. Windows отвечает, но загрузка могла остановиться. Можно продолжить ожидание в фоне или безопасно отменить.",
        "win_installing_basic": "Windows подготавливает язык {language} ({current}/{total}). Установка обязательного компонента может занять несколько минут.",
        "win_installing": "Центр обновления Windows загружает и устанавливает OCR для языка {language} ({current}/{total}). Это может занять несколько минут.",
        "win_cancel_pending": "Отмена запрошена. Windows безопасно завершает текущий компонент — это может занять несколько минут.",
        "win_still_working": "Центр обновления Windows продолжает работу. Не выключайте компьютер.",
        "win_registering": "Windows регистрирует новый язык OCR. Это может занять некоторое время…",
        "win_installed_pending_restart": "Windows установила OCR-пакет. Язык {languages} пока недоступен приложению — перезапустите Click'n'Translate, а если язык не появится, перезагрузите Windows.",
        "win_error_policy": "Политика Центра обновления Windows заблокировала OCR-пакет. Откройте настройки Windows или обратитесь к администратору (0x800f0954).",
        "win_error_source": "Windows не смогла скачать OCR-пакет. Проверьте Центр обновления, интернет и свободное место, затем повторите попытку.",
        "win_error_restart": "Windows требуется перезагрузка, прежде чем устанавливать компоненты. Перезагрузите компьютер и повторите попытку.",
        "win_error_busy": "Система обслуживания компонентов Windows занята — обычно это работающий Центр обновления или другая установка. Подождите минуту и повторите попытку, перезагрузка не нужна.",
        "win_error_generic": "Windows не смогла завершить операцию с OCR-пакетом. Установите ожидающие обновления Windows, перезагрузите компьютер и повторите попытку.",
    },
    "es": {
        "continue_background": "Continuar en segundo plano",
        "show_progress": "Ver",
        "task_installing_short": "Instalando",
        "task_packages_short": "Paquetes",
        "task_busy_help": "Ya hay otra operación de paquetes en curso. La selección se conserva; abre su progreso o espera a que termine.",
        "win_component_short": "DISM {percent}%",
        "win_stage": "Paso {stage}/4 · Idioma {current}/{total}",
        "win_time_unknown": "Windows Update controla el tiempo restante; no se puede calcular una hora exacta de finalización.",
        "win_activity_recent": "Windows está respondiendo",
        "win_background_info": "Windows Update descarga el idioma. Cuenta con 5-20 minutos por idioma, y el porcentaje puede quedarse quieto durante minutos: es normal, no está bloqueado. Lo ejecuta un servicio de Windows, así que continúa en segundo plano y esta ventana te dará el resultado.",
        "win_download_stage": "Windows Update: {percent}% descargado",
        "win_quiet": "Sin progreso desde hace {minutes} min. Windows sigue respondiendo, pero la descarga puede haberse detenido. Puedes esperar en segundo plano o cancelar de forma segura.",
        "win_installing_basic": "Windows está preparando {language} ({current}/{total}). Este componente obligatorio puede tardar varios minutos.",
        "win_installing": "Windows Update está descargando e instalando OCR para {language} ({current}/{total}). Puede tardar varios minutos.",
        "win_cancel_pending": "Cancelación solicitada. Windows está terminando de forma segura el componente actual; puede tardar varios minutos.",
        "win_still_working": "Windows Update sigue trabajando. No apagues el equipo.",
        "win_registering": "Windows está registrando el nuevo idioma de OCR. Puede tardar un momento…",
        "win_installed_pending_restart": "Windows terminó de instalar el paquete OCR. {languages} aún no está disponible en la aplicación: reinicia Click'n'Translate y, si sigue sin aparecer, reinicia Windows.",
        "win_error_policy": "La directiva de Windows Update bloqueó este paquete OCR. Abre Configuración de Windows o contacta con el administrador (0x800f0954).",
        "win_error_source": "Windows no pudo descargar el paquete OCR. Comprueba Windows Update, Internet y el espacio libre y vuelve a intentarlo.",
        "win_error_restart": "Windows necesita reiniciarse antes de instalar componentes. Reinicia el equipo y vuelve a intentarlo.",
        "win_error_busy": "El servicio de componentes de Windows está ocupado, normalmente por Windows Update u otra instalación. Espera un minuto y reinténtalo; no hace falta reiniciar.",
        "win_error_generic": "Windows no pudo finalizar la operación del paquete OCR. Instala las actualizaciones pendientes, reinicia el equipo y vuelve a intentarlo.",
    },
    "de": {
        "continue_background": "Im Hintergrund fortsetzen",
        "show_progress": "Öffnen",
        "task_installing_short": "Installation",
        "task_packages_short": "Pakete",
        "task_busy_help": "Ein anderer Paketvorgang läuft bereits. Die Auswahl bleibt erhalten; öffnen Sie den Fortschritt oder warten Sie auf den Abschluss.",
        "win_component_short": "DISM {percent}%",
        "win_stage": "Schritt {stage}/4 · Sprache {current}/{total}",
        "win_time_unknown": "Die Restzeit wird von Windows Update bestimmt; eine genaue Endzeit ist nicht verfügbar.",
        "win_activity_recent": "Windows antwortet",
        "win_background_info": "Windows Update lädt die Sprache herunter. Rechnen Sie mit 5-20 Minuten pro Sprache, und damit, dass die Prozentzahl minutenlang stehen bleibt — das ist normal und kein Hänger. Die Arbeit erledigt ein Windows-Dienst, sie läuft also im Hintergrund weiter, und dieses Fenster meldet das Ergebnis.",
        "win_download_stage": "Windows Update: {percent}% geladen",
        "win_quiet": "Seit {minutes} Min. kein Fortschritt. Windows antwortet noch, der Download könnte jedoch feststecken. Sie können im Hintergrund weiter warten oder sicher abbrechen.",
        "win_installing_basic": "Windows bereitet {language} vor ({current}/{total}). Diese erforderliche Komponente kann mehrere Minuten dauern.",
        "win_installing": "Windows Update lädt OCR für {language} herunter und installiert es ({current}/{total}). Dies kann mehrere Minuten dauern.",
        "win_cancel_pending": "Abbruch angefordert. Windows schließt die aktuelle Komponente sicher ab; dies kann einige Minuten dauern.",
        "win_still_working": "Windows Update arbeitet weiter. Schalten Sie den PC nicht aus.",
        "win_registering": "Windows registriert die neue OCR-Sprache. Das kann einen Moment dauern…",
        "win_installed_pending_restart": "Windows hat das OCR-Paket installiert. {languages} steht der App noch nicht zur Verfügung – starten Sie Click'n'Translate neu, und falls es weiterhin fehlt, Windows.",
        "win_error_policy": "Eine Windows-Update-Richtlinie hat dieses OCR-Paket blockiert. Öffnen Sie die Windows-Einstellungen oder wenden Sie sich an den Administrator (0x800f0954).",
        "win_error_source": "Windows konnte das OCR-Paket nicht laden. Prüfen Sie Windows Update, Internet und freien Speicherplatz und versuchen Sie es erneut.",
        "win_error_restart": "Windows benötigt einen Neustart, bevor Komponenten installiert werden können. Starten Sie den PC neu und versuchen Sie es erneut.",
        "win_error_busy": "Die Windows-Komponentenwartung ist beschäftigt — meist läuft Windows Update oder eine andere Installation. Warten Sie eine Minute und versuchen Sie es erneut; ein Neustart ist nicht nötig.",
        "win_error_generic": "Windows konnte den OCR-Paketvorgang nicht abschließen. Installieren Sie ausstehende Updates, starten Sie den PC neu und versuchen Sie es erneut.",
    },
    "fr": {
        "continue_background": "Continuer en arrière-plan",
        "show_progress": "Afficher",
        "task_installing_short": "Installation",
        "task_packages_short": "Modules",
        "task_busy_help": "Une autre opération de paquet est déjà en cours. Votre sélection est conservée ; affichez sa progression ou attendez la fin.",
        "win_component_short": "DISM {percent}%",
        "win_stage": "Étape {stage}/4 · Langue {current}/{total}",
        "win_time_unknown": "Windows Update détermine le temps restant ; aucune heure de fin exacte n’est disponible.",
        "win_activity_recent": "Windows répond",
        "win_background_info": "Windows Update télécharge la langue. Comptez 5 à 20 minutes par langue, et un pourcentage qui reste figé plusieurs minutes : c'est normal, ce n'est pas bloqué. Le travail est fait par un service Windows : il continue en arrière-plan et cette fenêtre annoncera le résultat.",
        "win_download_stage": "Windows Update : {percent}% téléchargés",
        "win_quiet": "Aucune progression depuis {minutes} min. Windows répond encore, mais le téléchargement peut être bloqué. Vous pouvez attendre en arrière-plan ou annuler sans risque.",
        "win_installing_basic": "Windows prépare {language} ({current}/{total}). Ce composant requis peut prendre plusieurs minutes.",
        "win_installing": "Windows Update télécharge et installe OCR pour {language} ({current}/{total}). Cela peut prendre plusieurs minutes.",
        "win_cancel_pending": "Annulation demandée. Windows termine le composant actuel en toute sécurité ; cela peut prendre plusieurs minutes.",
        "win_still_working": "Windows Update continue de travailler. N’éteignez pas le PC.",
        "win_registering": "Windows enregistre la nouvelle langue OCR. Cela peut prendre un moment…",
        "win_installed_pending_restart": "Windows a terminé l’installation du module OCR. {languages} n’est pas encore disponible dans l’application : redémarrez Click'n'Translate, puis Windows si la langue reste absente.",
        "win_error_policy": "La stratégie Windows Update a bloqué ce module OCR. Ouvrez les paramètres Windows ou contactez l’administrateur (0x800f0954).",
        "win_error_source": "Windows n’a pas pu télécharger le module OCR. Vérifiez Windows Update, Internet et l’espace libre, puis réessayez.",
        "win_error_restart": "Windows doit redémarrer avant de pouvoir installer des composants. Redémarrez le PC puis réessayez.",
        "win_error_busy": "La maintenance des composants Windows est occupée — généralement Windows Update ou une autre installation. Attendez une minute et réessayez ; aucun redémarrage n'est nécessaire.",
        "win_error_generic": "Windows n’a pas pu terminer l’opération du module OCR. Installez les mises à jour en attente, redémarrez le PC puis réessayez.",
    },
    "zh": {
        "continue_background": "在后台继续",
        "show_progress": "查看",
        "task_installing_short": "安装中",
        "task_packages_short": "语言包",
        "task_busy_help": "已有另一个软件包操作正在进行。所选项目会保留；请查看其进度或等待完成。",
        "win_component_short": "DISM {percent}%",
        "win_stage": "步骤 {stage}/4 · 语言 {current}/{total}",
        "win_time_unknown": "剩余时间由 Windows 更新决定，无法提供准确的完成时间。",
        "win_activity_recent": "Windows 正在响应",
        "win_background_info": "语言包由 Windows 更新下载。每种语言通常需要 5-20 分钟，进度百分比可能几分钟停在同一个数字上，这是正常现象，并非卡死。安装由 Windows 服务执行，转入后台也会继续，完成后本窗口会给出结果。",
        "win_download_stage": "Windows 更新：已下载 {percent}%",
        "win_quiet": "已有 {minutes} 分钟没有进展。Windows 仍有响应，但下载可能已停滞。您可以在后台继续等待，也可以安全取消。",
        "win_installing_basic": "Windows 正在准备 {language}（{current}/{total}）。安装必需的语言组件可能需要几分钟。",
        "win_installing": "Windows 更新正在下载并安装 {language} 的 OCR（{current}/{total}）。这可能需要几分钟。",
        "win_cancel_pending": "已请求取消。Windows 正在安全完成当前组件，这可能需要几分钟。",
        "win_still_working": "Windows 更新仍在工作，请勿关闭电脑。",
        "win_registering": "Windows 正在注册新的 OCR 语言，请稍候…",
        "win_installed_pending_restart": "Windows 已完成 OCR 包的安装。应用暂时还看不到 {languages}，请重启 Click'n'Translate；若仍未出现，请重启 Windows。",
        "win_error_policy": "Windows 更新策略阻止了此 OCR 包。请打开 Windows 设置或联系系统管理员 (0x800f0954)。",
        "win_error_source": "Windows 无法下载 OCR 包。请检查 Windows 更新、网络连接和可用磁盘空间，然后重试。",
        "win_error_restart": "Windows 需要先重启才能安装组件。请重启电脑后重试。",
        "win_error_busy": "Windows 组件服务正忙，通常是 Windows 更新或其他安装正在进行。请等待一分钟后重试，不需要重启。",
        "win_error_generic": "Windows 无法完成 OCR 包操作。请安装待处理的 Windows 更新，重启电脑后重试。",
    },

    'pt': {'continue_background': 'Continuar em segundo plano',
     'show_progress': 'Mostrar',
     'task_installing_short': 'Instalando',
     'task_packages_short': 'Pacotes',
     'task_busy_help': 'Outra operação de pacote está em execução. Suas seleções são preservadas; abra '
                       'seu progresso ou espere que termine.',
     'win_component_short': 'DISM {percent}%',
     'win_stage': 'Etapa {stage}/4 · Idioma {current}/{total}',
     'win_time_unknown': 'Windows Update controla o tempo restante; um horário exato de término não '
                         'está disponível.',
     'win_activity_recent': 'Windows está respondendo',
     'win_background_info': 'Windows baixa o idioma d Windows Update. Espere de 5 a 20 minutos por '
                            'idioma e espere que a porcentagem fique parada por alguns minutos de cada '
                            'vez - isso é normal, não um congelamento. O trabalho é executado como um '
                            'serviço Windows, portanto continua se você enviá-lo para segundo plano, e '
                            'esta janela informa o resultado.',
     'win_download_stage': 'AtualizaçãoWindows : {percent}% baixado',
     'win_quiet': 'Nenhum progresso para {minutes} min. Windows ainda está respondendo, mas seu '
                  'download pode estar paralisado. Você pode continuar esperando em segundo plano ou '
                  'cancelar com segurança.',
     'win_installing_basic': 'Windows está preparando {language} ({current}/{total}). Este componente '
                             'de idioma obrigatório pode levar vários minutos.',
     'win_installing': 'Windows Update está baixando e instalando OCR para {language} '
                       '({current}/{total}). Isso pode levar vários minutos.',
     'win_cancel_pending': 'Cancelar solicitado. Windows está finalizando com segurança o componente '
                           'atual; isso pode levar vários minutos.',
     'win_still_working': 'Windows Update ainda está funcionando. Não desligue o PC.',
     'win_registering': 'Windows está registrando o novo idioma OCR. Isso pode demorar um pouco…',
     'win_installed_pending_restart': 'Windows concluiu a instalação do pacote OCR. {languages} ainda '
                                      'não está disponível para o aplicativo – reinicie '
                                      "Click'n'Translateou Windows se ainda não aparecer.",
     'win_error_policy': 'Uma política do Windows Update bloqueou este pacote de OCR. Abra as '
                         'configurações do Windows ou contate o administrador do sistema (0x800f0954).',
     'win_error_source': 'Windows não pôde baixar o pacote OCR. Verifique Windows Update, a conexão '
                         'com a Internet e o espaço livre em disco e tente novamente.',
     'win_error_restart': 'Windows precisa ser reiniciado antes de poder instalar componentes. '
                          'Reinicie o PC e tente novamente.',
     'win_error_busy': 'A manutenção do componente Windows está ocupada - geralmente Windows Update ou '
                       'outra instalação está em execução. Espere um minuto e tente novamente; nenhuma '
                       'reinicialização é necessária.',
     'win_error_generic': 'Windows não pôde concluir a operação do pacote OCR. Instale as atualizações '
                          'pendentes do Windows, reinicie o PC e tente novamente.'},
    'it': {'continue_background': 'Continua in sottofondo',
     'show_progress': 'Mostra',
     'task_installing_short': 'Installazione',
     'task_packages_short': 'Pacchetti',
     'task_busy_help': "È in esecuzione un'altra operazione sul pacchetto. Le tue selezioni vengono "
                       "conservate; aprirne l'avanzamento o attendere che finisca.",
     'win_component_short': 'DISM {percent}%',
     'win_stage': 'Passo {stage}/4 · Lingua {current}/{total}',
     'win_time_unknown': "Windows L'aggiornamento controlla il tempo rimanente; non è disponibile "
                         "un'ora di fine esatta.",
     'win_activity_recent': 'Windows sta rispondendo',
     'win_background_info': 'Windows scarica la lingua dal Windows Update. Aspettatevi 5-20 minuti per '
                            'lingua e aspettatevi che la percentuale rimanga ferma per minuti alla '
                            'volta: è normale, non un blocco. Il lavoro viene eseguito come servizio '
                            'Windows, quindi continua se lo mandi in background e questa finestra '
                            'riporta il risultato.',
     'win_download_stage': 'AggiornamentoWindows : {percent}% scaricato',
     'win_quiet': 'Nessun progresso per {minutes} min. Windows risponde ancora, ma il download '
                  'potrebbe essere bloccato. Puoi continuare ad attendere in background o annullare in '
                  'tutta sicurezza.',
     'win_installing_basic': 'Windows sta preparando {language} ({current}/{total}). Questo componente '
                             'linguistico richiesto potrebbe richiedere diversi minuti.',
     'win_installing': "Windows Update sta scaricando e installando l'OCR per {language} "
                       "({current}/{total}). L'operazione potrebbe richiedere diversi minuti.",
     'win_cancel_pending': 'Annulla richiesta. Windows sta terminando in sicurezza il componente '
                           "corrente; l'operazione può richiedere diversi minuti.",
     'win_still_working': 'Windows Update funziona ancora. Non spegnere il PC.',
     'win_registering': "Windows sta registrando la nuova lingua OCR. L'operazione può richiedere un "
                        'momento...',
     'win_installed_pending_restart': "Windows ha terminato l'installazione del pacchetto OCR. "
                                      "{languages} non è ancora disponibile per l'app: riavvia "
                                      "Click'n'Translateo Windows se ancora non viene visualizzato.",
     'win_error_policy': 'Un criterio di Windows Update ha bloccato questo pacchetto OCR. Apri le '
                         'impostazioni di Windows o contatta l’amministratore di sistema (0x800f0954).',
     'win_error_source': 'Windows non è riuscito a scaricare il pacchetto OCR. Controlla Windows '
                         'Update, la connessione Internet e lo spazio libero su disco, quindi riprova.',
     'win_error_restart': 'Windows necessita di un riavvio prima di poter installare i componenti. '
                          'Riavviare il PC e riprovare.',
     'win_error_busy': 'La manutenzione del componente Windows è occupata: in genere è in esecuzione '
                       "Windows Update o un'altra installazione. Aspetta un minuto e riprova; non è "
                       'necessario riavviare.',
     'win_error_generic': "Windows non è riuscito a completare l'operazione del pacchetto OCR. "
                          'Installa gli aggiornamenti Windows in sospeso, riavvia il PC e riprova.'},

    'ar': {'continue_background': 'المتابعة في الخلفية',
     'show_progress': 'إظهار',
     'task_installing_short': 'جارٍ التثبيت',
     'task_packages_short': 'الحزم',
     'task_busy_help': 'هناك عملية أخرى للحزم قيد التشغيل. اختياراتك محفوظة؛ افتح نافذة تقدمها أو '
                       'انتظر حتى تنتهي.',
     'win_component_short': 'DISM \u200f{percent}%',
     'win_stage': 'الخطوة {stage}/4 · اللغة {current}/{total}',
     'win_time_unknown': 'يتحكم Windows Update في الوقت المتبقي؛ لا يمكن تحديد وقت الانتهاء بدقة.',
     'win_activity_recent': 'Windows يستجيب',
     'win_background_info': 'ينزّل Windows اللغة من Windows Update. توقع من 5 إلى 20 دقيقة لكل لغة، '
                            'وقد تبقى النسبة ثابتة لعدة دقائق؛ هذا طبيعي ولا يعني توقف العملية. يعمل '
                            'التثبيت كخدمة Windows ويستمر عند إرساله إلى الخلفية، وتعرض هذه النافذة '
                            'النتيجة.',
     'win_download_stage': 'Windows Update: تم تنزيل {percent}%',
     'win_quiet': 'لم يحدث تقدم منذ {minutes} دقيقة. لا يزال Windows يستجيب، لكن التنزيل قد يكون '
                  'متوقفًا. يمكنك الانتظار في الخلفية أو الإلغاء بأمان.',
     'win_installing_basic': 'يجهّز Windows اللغة {language} \u200f({current}/{total}). قد يستغرق '
                             'مكوّن اللغة المطلوب عدة دقائق.',
     'win_installing': 'ينزّل Windows Update مكونات OCR للغة {language} ويثبّتها ({current}/{total}). '
                       'قد يستغرق ذلك عدة دقائق.',
     'win_cancel_pending': 'طُلب الإلغاء. يُنهي Windows المكوّن الحالي بأمان؛ قد يستغرق ذلك عدة دقائق.',
     'win_still_working': 'لا يزال Windows Update يعمل. لا تُطفئ الكمبيوتر.',
     'win_registering': 'يسجّل Windows لغة OCR الجديدة. قد يستغرق ذلك لحظة…',
     'win_installed_pending_restart': 'انتهى Windows من تثبيت حزمة OCR. اللغة {languages} غير متاحة '
                                      "للتطبيق بعد؛ أعد تشغيل Click'n'Translate، أو أعد تشغيل Windows "
                                      'إذا لم تظهر.',
     'win_error_policy': 'حظرت سياسة Windows Update حزمة OCR هذه. افتح إعدادات Windows أو تواصل مع '
                         'مسؤول النظام (0x800f0954).',
     'win_error_source': 'تعذر على Windows تنزيل حزمة OCR. تحقق من Windows Update والاتصال بالإنترنت '
                         'والمساحة الحرة، ثم حاول مجددًا.',
     'win_error_restart': 'يحتاج Windows إلى إعادة التشغيل قبل تثبيت المكونات. أعد تشغيل الكمبيوتر ثم '
                          'حاول مجددًا.',
     'win_error_busy': 'خدمة مكونات Windows مشغولة؛ غالبًا بسبب Windows Update أو تثبيت آخر. انتظر '
                       'دقيقة ثم حاول مجددًا؛ لا حاجة إلى إعادة التشغيل.',
     'win_error_generic': 'تعذر على Windows إكمال عملية حزمة OCR. ثبّت تحديثات Windows المعلقة وأعد '
                          'تشغيل الكمبيوتر ثم حاول مجددًا.'},

    'tr': {'continue_background': 'Arka planda devam et',
     'show_progress': 'Göster',
     'task_installing_short': 'Kuruluyor',
     'task_packages_short': 'Paketler',
     'task_busy_help': 'Başka paket işlemi sürüyor. Seçimleriniz korunuyor; ilerlemesini açın veya '
                       'bitmesini bekleyin.',
     'win_component_short': 'DISM %{percent}',
     'win_stage': 'Adım {stage}/4 · Dil {current}/{total}',
     'win_time_unknown': 'Kalan süreyi Windows Update belirler; kesin bitiş zamanı bilinemez.',
     'win_activity_recent': 'Windows yanıt veriyor',
     'win_background_info': "Windows dili Windows Update'ten indirir. Dil başına 5–20 dakika sürebilir "
                            've yüzde birkaç dakika sabit kalabilir; bu normaldir. İşlem Windows '
                            'hizmeti olarak çalışır, arka planda da sürer ve bu pencere sonucu '
                            'bildirir.',
     'win_download_stage': 'Windows Update: %{percent} indirildi',
     'win_quiet': '{minutes} dakikadır ilerleme yok. Windows yanıt veriyor ama indirme durmuş '
                  'olabilir. Arka planda bekleyebilir veya güvenle iptal edebilirsiniz.',
     'win_installing_basic': 'Windows {language} hazırlıyor ({current}/{total}). Bu gerekli dil '
                             'bileşeni birkaç dakika sürebilir.',
     'win_installing': "Windows Update {language} OCR'ını indirip kuruyor ({current}/{total}). Birkaç "
                       'dakika sürebilir.',
     'win_cancel_pending': 'İptal istendi. Windows mevcut bileşeni güvenle tamamlıyor; birkaç dakika '
                           'sürebilir.',
     'win_still_working': 'Windows Update hâlâ çalışıyor. Bilgisayarı kapatmayın.',
     'win_registering': 'Windows yeni OCR dilini kaydediyor. Biraz sürebilir…',
     'win_installed_pending_restart': 'Windows OCR paketini kurdu. {languages} henüz uygulamada '
                                      "görünmüyor — Click'n'Translate'i, hâlâ görünmezse Windows'u "
                                      'yeniden başlatın.',
     'win_error_policy': 'Windows Update ilkesi OCR paketini engelledi. Windows ayarlarını açın veya '
                         'yöneticiye başvurun (0x800f0954).',
     'win_error_source': "Windows OCR paketini indiremedi. Windows Update'i, interneti ve boş disk "
                         'alanını denetleyip tekrar deneyin.',
     'win_error_restart': "Bileşen kurulumu için Windows'un yeniden başlaması gerekli. Bilgisayarı "
                          'yeniden başlatıp tekrar deneyin.',
     'win_error_busy': 'Windows bileşen hizmeti meşgul; genellikle Windows Update veya başka kurulum '
                       'çalışıyordur. Bir dakika bekleyip tekrar deneyin; yeniden başlatma gerekmez.',
     'win_error_generic': 'Windows OCR işlemini tamamlayamadı. Bekleyen Windows güncellemelerini '
                          'kurun, bilgisayarı yeniden başlatıp tekrar deneyin.'},
    'hi': {'continue_background': 'पृष्ठभूमि में जारी रखें',
     'show_progress': 'दिखाएँ',
     'task_installing_short': 'इंस्टॉल हो रहा है',
     'task_packages_short': 'पैकेज',
     'task_busy_help': 'दूसरा पैकेज काम चल रहा है। आपके चयन सुरक्षित हैं; उसकी प्रगति खोलें या पूरा '
                       'होने दें।',
     'win_component_short': 'DISM {percent}%',
     'win_stage': 'चरण {stage}/4 · भाषा {current}/{total}',
     'win_time_unknown': 'बाकी समय Windows Update तय करता है; पूरा होने का सटीक समय उपलब्ध नहीं है।',
     'win_activity_recent': 'Windows जवाब दे रहा है',
     'win_background_info': 'Windows भाषा Windows Update से डाउनलोड करता है। हर भाषा में 5–20 मिनट लग '
                            'सकते हैं और प्रतिशत कई मिनट स्थिर रह सकता है — यह सामान्य है। काम Windows '
                            'सेवा में होता है, इसलिए पृष्ठभूमि में भी चलता रहता है और यह विंडो परिणाम '
                            'बताती है।',
     'win_download_stage': 'Windows Update: {percent}% डाउनलोड हुआ',
     'win_quiet': '{minutes} मिनट से प्रगति नहीं। Windows जवाब दे रहा है, लेकिन डाउनलोड अटका हो सकता '
                  'है। पृष्ठभूमि में प्रतीक्षा करें या सुरक्षित रद्द करें।',
     'win_installing_basic': 'Windows {language} तैयार कर रहा है ({current}/{total})। इस ज़रूरी भाषा '
                             'घटक में कुछ मिनट लग सकते हैं।',
     'win_installing': 'Windows Update {language} का OCR डाउनलोड और इंस्टॉल कर रहा है '
                       '({current}/{total})। कुछ मिनट लग सकते हैं।',
     'win_cancel_pending': 'रद्द करने का अनुरोध हुआ। Windows मौजूदा घटक सुरक्षित पूरा कर रहा है; कुछ '
                           'मिनट लग सकते हैं।',
     'win_still_working': 'Windows Update अभी काम कर रहा है। कंप्यूटर बंद न करें।',
     'win_registering': 'Windows नई OCR भाषा पंजीकृत कर रहा है। थोड़ा समय लग सकता है…',
     'win_installed_pending_restart': 'Windows ने OCR पैकेज इंस्टॉल कर दिया। {languages} अभी ऐप में '
                                      "उपलब्ध नहीं है — Click'n'Translate फिर शुरू करें; फिर भी न दिखे "
                                      'तो Windows फिर शुरू करें।',
     'win_error_policy': 'Windows Update नीति ने OCR पैकेज रोका। Windows सेटिंग्स खोलें या सिस्टम '
                         'व्यवस्थापक से संपर्क करें (0x800f0954)।',
     'win_error_source': 'Windows OCR पैकेज डाउनलोड नहीं कर सका। Windows Update, इंटरनेट और खाली डिस्क '
                         'जगह जाँचकर फिर कोशिश करें।',
     'win_error_restart': 'घटक इंस्टॉल करने से पहले Windows फिर शुरू होना चाहिए। कंप्यूटर फिर शुरू '
                          'करके आज़माएँ।',
     'win_error_busy': 'Windows घटक सेवा व्यस्त है — आमतौर पर Windows Update या दूसरा इंस्टॉलेशन चल '
                       'रहा है। एक मिनट बाद फिर कोशिश करें; रीस्टार्ट ज़रूरी नहीं।',
     'win_error_generic': 'Windows OCR पैकेज का काम पूरा नहीं कर सका। लंबित Windows अपडेट इंस्टॉल '
                          'करें, कंप्यूटर फिर शुरू करके आज़माएँ।'},
    'id': {'continue_background': 'Lanjutkan di latar belakang',
     'show_progress': 'Tampilkan',
     'task_installing_short': 'Memasang',
     'task_packages_short': 'Paket',
     'task_busy_help': 'Operasi paket lain sedang berjalan. Pilihan Anda dipertahankan; buka '
                       'kemajuannya atau tunggu hingga selesai.',
     'win_component_short': 'DISM {percent}%',
     'win_stage': 'Langkah {stage}/4 · Bahasa {current}/{total}',
     'win_time_unknown': 'Sisa waktu ditentukan Windows Update; waktu selesai pasti tidak tersedia.',
     'win_activity_recent': 'Windows merespons',
     'win_background_info': 'Windows mengunduh bahasa dari Windows Update. Perlu 5–20 menit per '
                            'bahasa, dan persentase dapat diam beberapa menit — ini normal. Proses '
                            'berjalan sebagai layanan Windows sehingga tetap berlanjut di latar '
                            'belakang, dan jendela ini melaporkan hasilnya.',
     'win_download_stage': 'Windows Update: {percent}% diunduh',
     'win_quiet': 'Tidak ada kemajuan selama {minutes} menit. Windows masih merespons, tetapi unduhan '
                  'mungkin macet. Tunggu di latar belakang atau batalkan dengan aman.',
     'win_installing_basic': 'Windows menyiapkan {language} ({current}/{total}). Komponen bahasa wajib '
                             'ini dapat memerlukan beberapa menit.',
     'win_installing': 'Windows Update mengunduh dan memasang OCR untuk {language} '
                       '({current}/{total}). Ini dapat memerlukan beberapa menit.',
     'win_cancel_pending': 'Pembatalan diminta. Windows menyelesaikan komponen saat ini dengan aman; '
                           'ini dapat memerlukan beberapa menit.',
     'win_still_working': 'Windows Update masih bekerja. Jangan matikan PC.',
     'win_registering': 'Windows mendaftarkan bahasa OCR baru. Ini dapat memerlukan waktu sebentar…',
     'win_installed_pending_restart': 'Windows selesai memasang paket OCR. {languages} belum tersedia '
                                      "di aplikasi — mulai ulang Click'n'Translate, atau Windows jika "
                                      'masih belum muncul.',
     'win_error_policy': 'Kebijakan Windows Update memblokir paket OCR ini. Buka pengaturan Windows '
                         'atau hubungi administrator (0x800f0954).',
     'win_error_source': 'Windows tidak dapat mengunduh paket OCR. Periksa Windows Update, koneksi '
                         'internet, dan ruang disk, lalu coba lagi.',
     'win_error_restart': 'Windows perlu dimulai ulang sebelum memasang komponen. Mulai ulang PC dan '
                          'coba lagi.',
     'win_error_busy': 'Layanan komponen Windows sibuk — biasanya Windows Update atau pemasangan lain '
                       'berjalan. Tunggu sebentar dan coba lagi; tidak perlu memulai ulang.',
     'win_error_generic': 'Windows tidak dapat menyelesaikan operasi paket OCR. Pasang pembaruan '
                          'Windows tertunda, mulai ulang PC, lalu coba lagi.'},
}
for _runtime_lang, _runtime_values in WINDOWS_OCR_RUNTIME_TEXT.items():
    LANGUAGE_MANAGER_TEXT.setdefault(_runtime_lang, {}).update(_runtime_values)


def language_manager_text(lang, key, **values):
    texts = LANGUAGE_MANAGER_TEXT.get(lang, LANGUAGE_MANAGER_TEXT["en"])
    value = texts.get(key, LANGUAGE_MANAGER_TEXT["en"].get(key, key))
    return value.format(**values) if values else value


def _package_controls(table):
    return [*getattr(table, '_package_action_buttons', ()),
            *getattr(table, '_package_engine_actions', ())]


def _package_mutation_busy(owner):
    """Language packs and engine bundles share one mutation lane."""
    app_owner = getattr(owner, 'parent', None)
    if not callable(app_owner) and app_owner is not None:
        if (getattr(app_owner, '_main_translation_running', False)
                and getattr(app_owner, '_argos_install_required', False)):
            return True
    if any(getattr(owner, '_' + engine + '_install_in_progress', False)
           for engine in ('tesseract', 'rapidocr', 'easyocr', 'hymt')):
        return True
    dialog = getattr(owner, '_language_manager_dialog', None)
    return bool(dialog is not None and not sip.isdeleted(dialog)
                and getattr(dialog, '_install_in_progress', False))


class OcrLanguageManagerDialog(QDialog):
    _runtime_probe_ready = QtCore.pyqtSignal(object)
    _package_sizes_ready = QtCore.pyqtSignal(object)
    _update_plan_ready = QtCore.pyqtSignal(str, object, int)
    _engine_states_ready = QtCore.pyqtSignal(object)
    _argos_result_ready = QtCore.pyqtSignal(str, object)

    def hasHeightForWidth(self):
        # Win32 calls QLayout::closestAcceptableSize before showing the window.
        # Wrapped notes belong to the scrollable pages and cannot resize the
        # fixed frame while changing engines, themes or UI scale.
        return False

    def __init__(self, owner):
        super().__init__(native_window_parent(owner))
        self.owner = owner
        owner_parent = getattr(owner, "parent", None)
        if callable(owner_parent):
            try:
                owner_parent = owner_parent()
            except Exception:
                owner_parent = None
        self.lang = getattr(
            owner_parent,
            "current_interface_language",
            getattr(owner, "current_interface_language", "en"),
        )
        self._install_in_progress = False
        self._active_language_task_title = ""
        self._cancel_requested = threading.Event()
        self._windows_ocr_cancel_marker = ""
        self.progress_dialog = None
        self._task_success_message = ""
        self._task_failure_key = "install_failed"
        self._last_task_error_details = ""
        self._argos_catalog = []
        self._argos_catalog_error = ""
        self._argos_catalog_loading = True
        self._argos_catalog_request_active = False
        self._argos_refresh_pending = None
        self._windows_tags_cache = None
        self._windows_capabilities_cache = None
        self._windows_ready_codes_cache = None
        self._easyocr_status_cache = None
        self._rapidocr_status_cache = None
        self._runtime_probe_active = False
        self._runtime_probe_pending = False
        self._runtime_probe_start_error = ''
        self._package_sizes = None
        self._package_sizes_error = ''
        self._catalog_read_lock = threading.Lock()
        self._verified_catalog = None
        self._update_check_generation = 0
        self._engine_states = {}
        self._download_access_page = None
        self._title_drag_offset = None
        self._centered_once = False

        from package_presentation import text as package_text
        from engine_center import text as center_text
        self.setWindowTitle(center_text(self.lang, 'title'))
        self.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        self.setObjectName("languageManagerDialog")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, False)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setWindowModality(Qt.NonModal)
        self.setFixedSize(640, 558)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(1, 1, 1, 1)
        root_layout.setSpacing(0)
        root_layout.setSizeConstraint(QtWidgets.QLayout.SetNoConstraint)

        self.title_bar = QFrame(self)
        self.title_bar.setObjectName("languageManagerTitleBar")
        self.title_bar.setFixedHeight(38)
        title_layout = QHBoxLayout(self.title_bar)
        title_layout.setContentsMargins(10, 0, 5, 0)
        title_layout.setSpacing(8)

        self.title_icon = QLabel()
        self.title_icon.setObjectName("languageManagerTitleIcon")
        self.title_icon.setFixedSize(18, 18)
        self.title_icon.setPixmap(load_icon(resource_path("icons/icon.ico")).pixmap(18, 18))
        title_layout.addWidget(self.title_icon, 0, Qt.AlignVCenter)

        self.title_label = QLabel(center_text(self.lang, 'title'))
        self.title_label.setObjectName("languageManagerTitleLabel")
        self.title_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        title_layout.addWidget(self.title_label, 1)

        self.title_close_btn = QToolButton()
        self.title_close_btn.setObjectName("languageManagerTitleClose")
        self.title_close_btn.setText("×")
        self.title_close_btn.setAccessibleName(settings_text(self.lang, "close"))
        self.title_close_btn.setToolTip(tooltip_text(settings_text(self.lang, "close")))
        self.title_close_btn.setCursor(Qt.PointingHandCursor)
        self.title_close_btn.setFixedSize(30, 28)
        self.title_close_btn.clicked.connect(self.reject)
        title_layout.addWidget(self.title_close_btn, 0, Qt.AlignVCenter)
        root_layout.addWidget(self.title_bar)

        self.content_widget = EngineCenterSurface(self)
        self.content_widget.setObjectName("languageManagerContent")
        root_layout.addWidget(self.content_widget, 1)

        layout = QVBoxLayout(self.content_widget)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        self._title_drag_widgets = (self.title_bar, self.title_icon, self.title_label)
        for drag_widget in self._title_drag_widgets:
            drag_widget.installEventFilter(self)

        intro = QLabel(center_text(self.lang, 'intro'), self.content_widget)
        self.intro_label = intro
        intro.setWordWrap(True)
        intro.setStyleSheet("font-size: 13px;")
        intro.setMinimumHeight(32)
        intro.hide()

        # Keep OCR engines and translation packages in two explicit visual
        # sections.  Nested tabs preserve the fixed window size while avoiding
        # one undifferentiated row of unrelated engines.
        self.tabs = QTabWidget(self)
        from package_tabs import PackageTabBar
        self.tabs.setTabBar(PackageTabBar(self.tabs, primary=True))
        self.tabs.setObjectName("languagePackageSections")
        self.ocr_section_page = QWidget(self.tabs)
        self.translation_section_page = QWidget(self.tabs)
        ocr_section_layout = QVBoxLayout(self.ocr_section_page)
        translation_section_layout = QVBoxLayout(self.translation_section_page)
        for section_layout in (ocr_section_layout, translation_section_layout):
            section_layout.setContentsMargins(0, 0, 0, 0)
            section_layout.setSpacing(0)
        self.ocr_tabs = QTabWidget(self.ocr_section_page)
        self.translation_tabs = QTabWidget(self.translation_section_page)
        self.ocr_tabs.setTabBar(PackageTabBar(self.ocr_tabs))
        self.translation_tabs.setTabBar(PackageTabBar(self.translation_tabs))
        self.ocr_tabs.setObjectName("ocrPackageTabs")
        self.translation_tabs.setObjectName("translationPackageTabs")
        ocr_section_layout.addWidget(self.ocr_tabs)
        translation_section_layout.addWidget(self.translation_tabs)
        self.tabs.addTab(self.ocr_section_page, language_manager_text(self.lang, "ocr_section"))
        self.tabs.addTab(
            self.translation_section_page,
            language_manager_text(self.lang, "translation_section"),
        )
        self.api_section_page = QWidget(self.tabs)
        self.api_section_layout = QVBoxLayout(self.api_section_page)
        self.api_section_layout.setContentsMargins(0, 0, 0, 0)
        # This explanation belongs to API content, below the shared tab row.
        # Showing it above the tabs moved the whole navigation on every visit.
        intro.setContentsMargins(0, 8, 0, 0)
        self.api_section_layout.addWidget(intro)
        self.api_page = None
        self.tabs.addTab(self.api_section_page, "API")
        self.body_stack = QStackedWidget(self)
        self.body_stack.addWidget(self.tabs)
        layout.addWidget(self.body_stack, 1)

        self.windows_table = None
        self.tesseract_table = None
        self.easyocr_table = None
        self.rapidocr_table = None
        self.hymt_table = None
        self.argos_table = None
        self._build_tabs()
        from engine_center import text as center_text
        for engine, name, kind in reversed(TRANSLATOR_ENGINE_OPTIONS):
            if kind != 'online':
                continue
            page = QWidget(self.translation_tabs)
            page.setProperty('translationEngine', engine)
            body = QVBoxLayout(page)
            body.setContentsMargins(8, 8, 8, 8)
            note = QLabel(center_text(self.lang, 'no_download'), page)
            note.setWordWrap(True)
            body.addWidget(note)
            description = QLabel(page)
            description.setWordWrap(True)
            description.setTextFormat(Qt.PlainText)
            from translation_availability import recovery_text
            description.setText(name + ' · ' + recovery_text(self.lang, 'online'))
            body.addWidget(description)
            body.addStretch(1)
            self.translation_tabs.insertTab(0, page, name)
        self._engine_selectors = []
        for inner, section_layout in ((self.ocr_tabs, ocr_section_layout),
                                      (self.translation_tabs, translation_section_layout)):
            row = QWidget(self)
            form = QHBoxLayout(row)
            form.setContentsMargins(8, 4, 8, 8)
            form.setSpacing(10)
            label = QLabel(package_text(self.lang, 'engine') + ':', row)
            picker = DropDownCombo(row)
            label.setBuddy(picker)
            picker.setAccessibleName(package_text(self.lang, 'engine'))
            picker.setFixedHeight(30)
            for index in range(inner.count()):
                picker.addItem(inner.tabText(index), index)
            picker.currentIndexChanged.connect(inner.setCurrentIndex)
            inner.currentChanged.connect(picker.setCurrentIndex)
            inner.tabBar().hide()
            form.addWidget(label)
            form.addWidget(picker, 1)
            activate = EngineActivationButton(center_text(self.lang, 'activate'), row)
            activate.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
            activate.setObjectName('engineActivateButton')
            activate.setFixedHeight(30)
            activate.clicked.connect(self._activate_selected_engine)
            form.addWidget(activate)
            inner._activate_button = activate
            tools = QToolButton(row)
            tools.setObjectName('engineTools')
            tools.setIconSize(QtCore.QSize(18, 18))
            tools.setFixedSize(30, 30)
            tools.setAccessibleName(center_text(self.lang, 'more'))
            tools.setToolTip(tooltip_text(center_text(self.lang, 'more')))
            tools.setPopupMode(QToolButton.InstantPopup)
            menu = QtWidgets.QMenu(tools)
            tools.setMenu(menu)
            inner._tools_button, inner._tools_menu = tools, menu
            menu.aboutToShow.connect(lambda target=inner: self._populate_engine_menu(target))
            form.addWidget(tools)
            section_layout.insertWidget(0, row)
            self._engine_selectors.append(picker)
            config_key = 'ocr_engine' if inner is self.ocr_tabs else 'translator_engine'
            from provider_catalog import provider_id
            current = provider_id(getattr(self._owner_app(), 'config', {}).get(config_key))
            for index in range(inner.count()):
                page = inner.widget(index)
                table = page.findChild(PackageTable)
                key = table._package_engine if table is not None else page.property('translationEngine')
                if current == key:
                    inner.setCurrentIndex(index)
                    break
        for inner in (self.tabs, self.ocr_tabs, self.translation_tabs):
            inner.currentChanged.connect(self._on_tab_changed)

        bottom = QHBoxLayout()
        # Where a backgrounded install reports itself. Sending the progress
        # window away should not mean losing sight of the work, and it should
        # not cost another window either.
        self.task_status_label = EngineTaskLabel(self.content_widget)
        self.task_status_label.setObjectName("languagePackageTaskStatus")
        self.task_status_label.setWordWrap(False)
        self.task_status_label.hide()
        bottom.addWidget(self.task_status_label, 1)
        self.task_show_button = QPushButton(
            language_manager_text(self.lang, "show_progress")
        )
        self.task_show_button.setObjectName("languagePackageTaskShow")
        self.task_show_button.setFixedHeight(30)
        self.task_show_button.clicked.connect(self._restore_task_progress)
        self.task_show_button.hide()
        bottom.addWidget(self.task_show_button)
        self.task_progress = QProgressBar(self.content_widget)
        self.task_progress.setObjectName('languagePackageTaskProgress')
        self.task_progress.setFixedWidth(90)
        self.task_progress.setFixedHeight(18)
        self.task_progress.hide()
        bottom.addWidget(self.task_progress)
        self.task_cancel_button = QPushButton(settings_text(self.lang, 'cancel'), self.content_widget)
        self.task_cancel_button.setObjectName('languagePackageTaskCancel')
        self.task_cancel_button.setFixedHeight(30)
        self.task_cancel_button.clicked.connect(self._cancel_active_task)
        self.task_cancel_button.hide()
        bottom.addWidget(self.task_cancel_button)
        bottom.addStretch()
        self.download_access_btn = EngineActivationButton(self.content_widget)
        # Reserve the same space for both states, including during downloads.
        self.download_access_btn.captions = tuple(center_text(self.lang, key) for key in ('connection', 'back'))
        self.download_access_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._set_download_access_action()
        self.download_access_btn.clicked.connect(self._toggle_download_access)
        bottom.addWidget(self.download_access_btn)
        self.refresh_btn = QtWidgets.QAction(center_text(self.lang, 'refresh_list'), self)
        self.refresh_btn.triggered.connect(self.refresh_catalog)
        self.close_btn = QPushButton(settings_text(self.lang, "close"), self.content_widget)
        self.close_btn.clicked.connect(self.accept)
        bottom.addWidget(self.close_btn)
        for button in (self.download_access_btn, self.close_btn):
            button.setFixedHeight(30)
        layout.addLayout(bottom)

        self._surface_refresh_timer = QtCore.QTimer(self)
        self._surface_refresh_timer.setSingleShot(True)
        self._surface_refresh_timer.timeout.connect(self._refresh_surfaces)

        self._apply_style()
        for package_table in (
            self.windows_table,
            self.tesseract_table,
            self.easyocr_table,
            self.rapidocr_table,
            self.hymt_table,
            self.argos_table,
        ):
            self._apply_missing_engine_card_style(package_table)
        self._apply_package_tab_styles()
        # Four OCR tabs must fit without tiny scroll arrows in the fixed-size
        # window, including at 125–150% Windows scaling.
        self.ocr_tabs.tabBar().setUsesScrollButtons(False)
        self.ocr_tabs.tabBar().setElideMode(Qt.ElideRight)
        self.translation_tabs.tabBar().setUsesScrollButtons(False)
        self._runtime_probe_ready.connect(self._on_runtime_probe_ready)
        self._argos_result_ready.connect(self._on_argos_catalog_ready)
        self._package_sizes_ready.connect(self._on_package_sizes_ready)
        self._update_plan_ready.connect(self._on_update_plan_ready)
        self._engine_states_ready.connect(self._on_engine_states_ready)
        # These callbacks belong to this dialog. A bare singleShot lambda can
        # outlive it when the app closes before the first event-loop turn.
        self._deferred_initial_reads = set()
        self._initial_probe_timer = QtCore.QTimer(self)
        self._initial_probe_timer.setSingleShot(True)
        self._initial_probe_timer.timeout.connect(self._initial_read)
        self._initial_probe_timer.start(0)
        self._initial_catalog_timer = QtCore.QTimer(self)
        self._initial_catalog_timer.setSingleShot(True)
        self._initial_catalog_timer.timeout.connect(self._initial_read)
        self._initial_catalog_timer.start(0)
        self._ensure_engine_table(self._active_engine_table())
        self._refresh_activation()
        if self._packages_busy():
            self._set_package_actions_busy(True)
        previous_task = dict(getattr(owner, '_language_package_task_state', {}) or {})
        if previous_task.get('text'):
            self._show_task_status(previous_task['text'], previous_task.get('percent'),
                                   previous_task.get('kind', 'idle'))

    def _owner_app(self):
        owner_parent = getattr(self.owner, "parent", None)
        if callable(owner_parent) and not hasattr(owner_parent, "current_theme"):
            try:
                owner_parent = self.owner.parent()
            except Exception:
                owner_parent = None
        return owner_parent

    def paintEvent(self, event):
        # Clear the native backing store when table/empty-state layouts move
        # their controls. Transparent child pages must not retain old pixels.
        from classic_style import classic_palette
        painter = QtGui.QPainter(self)
        colors = classic_palette(self._is_dark_theme())
        painter.fillRect(self.rect(), QColor(colors['background']))
        painter.setPen(QColor(colors['border']))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()

    def event(self, event):
        result = super().event(event)
        timer = getattr(self, '_surface_refresh_timer', None)
        if timer is not None and event.type() in (QtCore.QEvent.LayoutRequest, QtCore.QEvent.Resize,
                                                   QtCore.QEvent.StyleChange, QtCore.QEvent.FontChange):
            timer.start(0)
        return result

    def _refresh_surfaces(self):
        if not self.updatesEnabled():
            return
        self.update(self.rect())
        self.content_widget.update(self.content_widget.rect())

    def _populate_engine_menu(self, tabs):
        menu = tabs._tools_menu
        # QToolButton opens this menu internally, bypassing the explicit popup
        # preparation used by context menus. Select the button's current
        # monitor before QMenu clamps its position in the native popup loop.
        from ui_scaling import prepare_native_popup
        prepare_native_popup(menu, widget_global_rect(tabs._tools_button).center())
        menu.clear()
        page = tabs.currentWidget()
        table = page.findChild(PackageTable) if page is not None else None
        if table is not None and not getattr(table, '_package_is_missing', True):
            for action in table._package_engine_actions:
                if action.isVisible():
                    menu.addAction(action)
            remove = getattr(table, '_package_remove_engine_button', None)
            if remove is not None and remove.isVisible():
                if menu.actions():
                    menu.addSeparator()
                menu.addAction(remove)
        if menu.actions():
            menu.addSeparator()
        menu.addAction(self.refresh_btn)

    def _is_dark_theme(self):
        theme = str(getattr(self._owner_app(), "current_theme", "") or "").strip().lower()
        return bool(theme) and theme not in {"светлая", "light", "white"}

    def _apply_style(self):
        from classic_style import classic_palette
        dark = self._is_dark_theme()
        self.content_widget.set_dark(dark)
        c = classic_palette(dark)
        set_widget_stylesheet(self, f"""
            QDialog#languageManagerDialog {{ background:{c['background']}; color:{c['text']}; border:1px solid {c['border']}; font-family:'Segoe UI'; font-size:13px; }}
            QWidget#languageManagerContent {{ background:{c['background']}; }}
            QLabel {{ color:{c['text']}; font-size:13px; }}
            QLabel#packageSizeSummary {{ color:{c['muted']}; font-size:12px; padding:2px 0; }}
            QFrame#downloadAccessRow {{ background:{c['field']}; border:1px solid {c['border']}; border-radius:6px; }}
            QFrame#downloadAccessRow QLabel {{ background:transparent; border:0; }}
            QFrame#languageManagerTitleBar {{ background:{c['header']}; border:0; border-bottom:1px solid {c['header_border']}; }}
            QLabel#languageManagerTitleIcon, QLabel#languageManagerTitleLabel {{ background:transparent; border:0; }}
            QLabel#languageManagerTitleLabel {{ font-size:13px; font-weight:600; }}
            QTabWidget::pane, QTabWidget > QStackedWidget {{ background:{c['background']}; }}
            QTabWidget::pane {{ border:0; border-top:1px solid {c['border']}; top:0; }}
            QTableWidget {{ background:{c['field']}; alternate-background-color:{c['field']}; color:{c['text']}; gridline-color:{c['border']}; selection-background-color:{c['selected']}; selection-color:{c['text']}; font-family:'Segoe UI'; font-size:14px; border:1px solid {c['border']}; border-radius:0; }}
            QTableWidget::item {{ color:{c['text']}; background:{c['field']}; }}
            QTableWidget::item:disabled {{ color:{c['muted']}; }}
            QTableWidget::indicator {{ width:18px; height:18px; }}
            QTableWidget::item:selected, QTableWidget::item:selected:!active {{ background:{c['selected']}; color:{c['text']}; }}
            QTableCornerButton::section, QHeaderView::section {{ background:{c['header']}; color:{c['text']}; border:0; padding:5px; font-size:13px; font-weight:600; }}
            QPushButton#languagePackageAction {{ min-height:18px; }}
            QFrame#languagePackageEmptyState {{ background:transparent; border:0; }}
            QLabel#languagePackageEmptyTitle {{ color:{c['text']}; font-size:16px; font-weight:600; }}
            QLabel#languagePackageEmptyBody {{ color:{c['muted']}; font-size:13px; }}
            QLineEdit {{ background:{c['field']}; color:{c['text']}; border:1px solid {c['border']}; border-radius:7px; padding:4px 9px; font-size:14px; }}
            QLineEdit:focus {{ border-color:{c['accent']}; }}
            QProgressBar#languagePackageTaskProgress {{ background:{c['field']}; color:{c['text']}; border:1px solid {c['border']}; border-radius:4px; text-align:center; font-size:11px; }}
            QProgressBar#languagePackageTaskProgress::chunk {{ background:{c['accent']}; border-radius:3px; }}
        """ + tooltip_stylesheet(dark) + standard_buttons(dark, compact=True))
        install_accent_controls(self, dark)
        if self.api_page is not None:
            self.api_page.apply_theme()

    def _ensure_api_page(self, edit_state=None):
        if self.api_page is None:
            from provider_settings import ProviderSettingsPage
            self.api_page = ProviderSettingsPage(self.owner, self.api_section_page, edit_state=edit_state)
            self.api_section_layout.addWidget(self.api_page)

    def show_api(self, provider=None):
        self.body_stack.setCurrentWidget(self.tabs)
        self._ensure_api_page()
        self.tabs.setCurrentWidget(self.api_section_page)
        from engine_center import text as center_text
        self.intro_label.setText(center_text(self.lang, 'api_intro'))
        self.intro_label.show()
        self.refresh_btn.setVisible(False)
        if provider is not None:
            index = self.api_page.service.findData(provider)
            if index >= 0:
                self.api_page.service.setCurrentIndex(index)
        self.api_page.apply_theme()
        return self.api_page

    def _set_download_access_action(self, *, back=False):
        from engine_center import text as center_text
        self.download_access_btn.setText(center_text(self.lang, 'back' if back else 'connection'))
        self.download_access_btn.setAccessibleName(center_text(self.lang, 'back' if back else 'check_access'))
        hint = center_text(self.lang, 'back' if back else 'network_intro')
        self.download_access_btn.setToolTip(tooltip_text(hint))

    def _toggle_download_access(self):
        if self.body_stack.currentWidget() is self.tabs:
            if self._download_access_page is None:
                from download_access import DownloadAccessPage
                self._download_access_page = DownloadAccessPage(self.lang, self)
                self.body_stack.addWidget(self._download_access_page)
            self.body_stack.setCurrentWidget(self._download_access_page)
            self.intro_label.hide()
            self.refresh_btn.setVisible(False)
            self._set_download_access_action(back=True)
            catalog = self._package_sizes.catalog if self._package_sizes is not None else None
            self._download_access_page.start(catalog)
        else:
            self.body_stack.setCurrentWidget(self.tabs)
            self._set_download_access_action()
            self._on_tab_changed(self.tabs.currentIndex())

    def _apply_package_tab_styles(self):
        from engine_center import text as center_text
        from engine_center_widgets import engine_actions_icon
        from combo_popup import popup_palette
        colors = popup_palette(self._is_dark_theme())
        for inner in (self.ocr_tabs, self.translation_tabs):
            if not hasattr(inner, '_tools_button'):
                continue
            inner._tools_button.setStyleSheet(button_qss(self._is_dark_theme(), 'secondary',
                'QToolButton#engineTools', compact=True) + '''QToolButton#engineTools { padding:0; }
                QToolButton#engineTools::menu-indicator { image:none; width:0; height:0; }''')
            inner._tools_button.setIcon(engine_actions_icon(self._is_dark_theme()))
            inner._tools_menu.setStyleSheet(f'''QMenu {{ background:{colors['surface']}; color:{colors['text']};
                border:1px solid {colors['border']}; padding:4px; }}
                QMenu::item {{ padding:6px 16px; }}
                QMenu::item:selected {{ background:{colors['hover']}; }}
                QMenu::item:disabled {{ color:{colors['muted']}; }}''')
            button = inner._activate_button
            button.captions = tuple(center_text(self.lang, key) for key in ('active', 'activate'))
            button.updateGeometry()
        for tabs in (self.tabs, self.ocr_tabs, self.translation_tabs):
            tabs.tabBar().setStyleSheet('')
            tabs.tabBar().apply_theme(self._is_dark_theme())
        for picker in self._engine_selectors:
            picker.setStyleSheet(compact_combo_style(self._is_dark_theme()))
            picker.set_popup_background('#17181d' if self._is_dark_theme() else '#e9e4ed')
            picker.ensurePolished()
            picker.setFixedHeight(30)
        for table in (self.windows_table, self.tesseract_table, self.easyocr_table, self.rapidocr_table,
                      self.hymt_table, self.argos_table):
            if table is not None:
                for button in _package_controls(table):
                    if isinstance(button, QWidget) and button.property('packageAction') in ('update', 'settings'):
                        button.ensurePolished()
                        button.setFixedHeight(30)
                        if button.property('packageAction') == 'update':
                            self._set_update_button_caption(button)

    @staticmethod
    def _apply_tab_bar_font(tab_bar, pixel_size, bold=False):
        font = QtGui.QFont("Segoe UI")
        font.setPixelSize(pixel_size)
        font.setBold(bold)
        tab_bar.setFont(font)

    def _apply_missing_engine_card_style(self, table):
        if table is None:
            return
        frame = getattr(table, "_package_missing_frame", None)
        if frame is None:
            return
        dark = self._is_dark_theme()
        card = "#111111" if dark else "#f0ecf3"
        border = "#34313f" if dark else "#d8d2e2"
        text = "#f4f6fb" if dark else "#202124"
        muted = "#b7b0c2" if dark else "#675f72"
        frame.setStyleSheet(f"""
            QFrame#languagePackageEmptyState {{
                background-color: {card};
                border: none;
            }}
            QLabel#languagePackageEmptyTitle {{
                background: transparent;
                color: {text};
                border: none;
                font-family: 'Segoe UI';
                font-size: 16px;
                font-weight: 600;
            }}
            QLabel#languagePackageEmptyBody {{
                background: transparent;
                color: {muted};
                border: none;
                font-family: 'Segoe UI';
                font-size: 13px;
            }}
        """ + standard_buttons(dark, compact=False) + """
            QFrame#languagePackageEmptyState QPushButton#languagePackageAction {
                min-height:32px; padding:0 18px;
            }
        """)

    def eventFilter(self, obj, event):
        if obj in getattr(self, "_title_drag_widgets", ()):
            if event.type() == QtCore.QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._title_drag_offset = event.globalPos() - self.frameGeometry().topLeft()
                return True
            if event.type() == QtCore.QEvent.MouseMove and event.buttons() & Qt.LeftButton:
                if self._title_drag_offset is not None:
                    self.move(event.globalPos() - self._title_drag_offset)
                return True
            if event.type() == QtCore.QEvent.MouseButtonRelease:
                self._title_drag_offset = None
                return True
        return super().eventFilter(obj, event)

    _MAX_WIDGET_HEIGHT = 16777215

    @classmethod
    def _snap_table_to_whole_rows(cls, table):
        """Let the table show whole rows only.

        The window is a fixed size, so whatever height is left over lands the
        last row half-drawn against the bottom border, which reads as a drawing
        glitch rather than as "scroll for more".

        Only ever measured while the table is uncapped: measuring a capped table
        and capping it again shaves a row off on every pass. QTableView owns its
        viewport margins for its headers, so those are not free for this.
        """
        if table.rowCount() <= 0:
            return
        if (table.maximumHeight() < cls._MAX_WIDGET_HEIGHT
                and table.height() >= table.maximumHeight()):
            return
        row_height = table.rowHeight(0) or table.verticalHeader().defaultSectionSize()
        # Use the actual viewport. Fractional native scaling can round the
        # header/frame independently, leaving a fraction of the last row if
        # their nominal sizes are added instead. A newly visible footer may
        # also allocate less height than a cap measured on the first frame.
        available = table.viewport().height()
        chrome = table.height() - available
        if row_height <= 0 or available < row_height:
            return
        table.setMaximumHeight((available // row_height) * row_height + chrome)

    def _center_on_owner(self):
        from ui_scaling import center_window
        center_window(self, owner=self.owner)

    def _initial_read(self):
        # A dialog can be closed before its first event-loop turn, or
        # constructed well before it is shown. Neither should start an
        # import probe or a catalog download on a hidden window.
        timer = self.sender()
        if not self.isVisible():
            self._deferred_initial_reads.add(timer)
        elif timer is self._initial_probe_timer:
            self._start_runtime_probe()
        else:
            self._start_argos_catalog_refresh(True)

    def showEvent(self, event):
        super().showEvent(event)
        for timer in self._deferred_initial_reads:
            timer.start(0)
        self._deferred_initial_reads.clear()
        if not self._centered_once:
            self._centered_once = True
            self._center_on_owner()
            QtCore.QTimer.singleShot(0, self._center_on_owner)
        # After the first idle turn the layout is final, which is the only point
        # at which a table's height means anything.
        QtCore.QTimer.singleShot(0, self._snap_visible_table)
        for tab_widget in (self.tabs, self.ocr_tabs, self.translation_tabs):
            try:
                tab_widget.currentChanged.disconnect(self._on_tab_changed)
            except TypeError:
                pass
            tab_widget.currentChanged.connect(self._on_tab_changed)

    def _on_tab_changed(self, _index):
        api = self.tabs.currentWidget() is self.api_section_page
        from package_presentation import text as package_text
        from engine_center import text as center_text
        self.intro_label.setText(center_text(self.lang, 'api_intro') if api else center_text(self.lang, 'intro'))
        self.intro_label.setVisible(api)
        self.refresh_btn.setVisible(not api)
        if api and self.api_page is None:
            self.show_api()
        self._ensure_engine_table(self._active_engine_table())
        self._refresh_activation()
        if self._packages_busy():
            self._set_package_actions_busy(True)
        # A page is laid out when it is first shown, so its table can only be
        # measured after switching to it.
        QtCore.QTimer.singleShot(0, self._snap_visible_table)

    def _snap_visible_table(self):
        table = self._active_engine_table()
        self._ensure_engine_table(table)
        if table is not None and table.isVisible():
            # Fitting columns may remove a temporary horizontal scrollbar
            # and change row heights. Measure the cap after that settles.
            table.fit_columns()
            self._snap_table_to_whole_rows(table)

    def _active_engine_table(self):
        """Use selected pages even before show(); an empty page must never paint."""
        if self.body_stack.currentWidget() is not self.tabs:
            return None
        section = self.tabs.currentWidget()
        inner = (self.ocr_tabs if section is self.ocr_section_page else
                 self.translation_tabs if section is self.translation_section_page else None)
        page = inner.currentWidget() if inner is not None else None
        return page.findChild(PackageTable) if page is not None else None

    def _engine_can_activate(self, table):
        if table is None or getattr(table, '_package_is_missing', True):
            return False
        # The Argos tab remains visible before installation. It is the
        # installed pairs, not the current search results, that make it usable.
        return (table._package_engine != 'argos'
                or any(pair.get('installed') for pair in self._argos_catalog))

    def _refresh_activation(self):
        from engine_center import text as center_text
        from provider_catalog import provider_id
        app = self._owner_app()
        config = getattr(app, 'config', {}) or {}
        for inner, key in ((self.ocr_tabs, 'ocr_engine'), (self.translation_tabs, 'translator_engine')):
            button = getattr(inner, '_activate_button', None)
            if button is None:
                continue
            page = inner.currentWidget()
            table = page.findChild(PackageTable) if page is not None else None
            online = page.property('translationEngine') if page is not None else None
            ready = bool(online) or self._engine_can_activate(table)
            engine = table._package_engine if table is not None else online or ''
            active = ready and provider_id(config.get(key)) == engine
            button.setText(center_text(self.lang, 'active' if active else 'activate'))
            button.setEnabled(ready and not active and not self._packages_busy())
            button.setToolTip(tooltip_text(center_text(self.lang, 'setup_first')) if not ready
                              else tooltip_text(button.text()))

    def _activate_selected_engine(self):
        table = self._active_engine_table()
        online_page = self.translation_tabs.currentWidget()
        online = online_page.property('translationEngine') if online_page is not None else None
        if table is None:
            if self.tabs.currentWidget() is not self.translation_section_page or not online:
                return
            engine = online
        elif not self._engine_can_activate(table):
            return
        else:
            engine = table._package_engine
        if table is not None and table._package_target_tabs is self.ocr_tabs:
            name = 'Apple Vision' if engine == 'apple vision' else next(
                (self.ocr_tabs.tabText(i) for i in range(self.ocr_tabs.count())
                 if self.ocr_tabs.widget(i) is table.parentWidget()), engine)
            self.owner.save_ocr_engine(name)
        else:
            self.owner.auto_save_setting('translator_engine', engine)
        self.owner._refresh_ready_engine_choices()
        from provider_settings import refresh_provider_routing
        refresh_provider_routing(self.owner)
        self._refresh_activation()

    def _ensure_engine_table(self, table):
        if table is None or getattr(table, '_package_populating', False):
            return
        populate = getattr(table, '_package_populate', None)
        if populate is None or not getattr(table, '_package_rows_dirty', True):
            return
        table._package_populating = True
        try:
            populate(table)
            table._package_rows_dirty = False
            states = getattr(self, '_engine_states', None)
            if states:
                self._on_engine_states_ready(states)
        finally:
            table._package_populating = False

    def _refresh_engine_table(self, table):
        if table is not None:
            table._package_rows_dirty = True
            if table is self._active_engine_table():
                self._ensure_engine_table(table)

    def _build_tabs(self):
        if platform_support.IS_MAC:
            from macos_text import macos_text
            note = macos_text(self.lang, "vision_note")
            self.apple_vision_table = self._add_engine_tab(
                self.ocr_tabs, "Apple Vision", note, self._populate_apple_vision_table, [])
            self.apple_vision_table.setColumnHidden(0, True)
        # The Windows OCR tab drives Windows Features on Demand through elevated
        # PowerShell; there is no such engine or mechanism on other systems.
        if platform_support.supports_windows_ocr():
            self.windows_table = self._add_engine_tab(
                self.ocr_tabs,
                "Windows",
                language_manager_text(self.lang, "windows_note"),
                self._populate_windows_table,
                [
                    (language_manager_text(self.lang, "install_selected"), self._install_selected_windows, "primary"),
                    (language_manager_text(self.lang, "remove_highlighted"), self._remove_selected_windows, "danger"),
                    (language_manager_text(self.lang, "windows_settings"), self._open_windows_settings, "secondary"),
                ],
            )
        self.tesseract_table = self._add_engine_tab(
            self.ocr_tabs,
            "Tesseract",
            language_manager_text(self.lang, "tesseract_note"),
            self._populate_tesseract_table,
            [
                (language_manager_text(self.lang, "install_selected"), self._install_selected_tesseract, "primary"),
                (language_manager_text(self.lang, "remove_highlighted"), self._remove_selected_tesseract, "danger"),
                *(([(component_update_label(self.lang, 'Tesseract'),
                     self._update_tesseract_engine, 'secondary')]) if managed_install_supported() else []),
            ],
            missing_engine="Tesseract",
            install_engine_callback=self._install_tesseract_engine,
            remove_engine_callback=self._remove_tesseract_engine,
        )
        self.easyocr_table = self._add_engine_tab(
            self.ocr_tabs,
            "EasyOCR",
            language_manager_text(self.lang, "easyocr_note"),
            self._populate_easyocr_table,
            [
                (language_manager_text(self.lang, "install_selected"), self._install_selected_easyocr, "primary"),
                (language_manager_text(self.lang, "remove_highlighted"), self._remove_selected_easyocr, "danger"),
                *([(component_update_label(self.lang, 'EasyOCR'), self._update_easyocr_engine, 'secondary')]
                  if managed_install_supported() else []),
            ],
            missing_engine=EASYOCR_ENGINE_DISPLAY,
            install_engine_callback=self._install_easyocr_engine,
            remove_engine_callback=self._remove_easyocr_engine,
        )
        self.rapidocr_table = self._add_engine_tab(
            self.ocr_tabs,
            "RapidOCR",
            language_manager_text(self.lang, "rapidocr_note"),
            self._populate_rapidocr_table,
            [(component_update_label(self.lang),
               self._update_rapidocr_engine, 'secondary')],
            header_labels=[
                "",
                language_manager_text(self.lang, "component"),
                language_manager_text(self.lang, "package"),
                language_manager_text(self.lang, "status"),
            ],
            missing_engine=RAPIDOCR_ENGINE_DISPLAY,
            install_engine_callback=self._install_rapidocr_engine,
            remove_engine_callback=self._remove_rapidocr_engine,
        )
        self.rapidocr_table.setColumnHidden(0, True)

        self.hymt_table = self._add_engine_tab(
            self.translation_tabs,
            HYMT_ENGINE_DISPLAY,
            language_manager_text(self.lang, "hymt_note"),
            self._populate_hymt_table,
            [(component_update_label(self.lang, 'Hy-MT'), self._update_hymt_engine, 'secondary')]
            if managed_install_supported() else [],
            header_labels=[
                "",
                language_manager_text(self.lang, "component"),
                language_manager_text(self.lang, "package"),
                language_manager_text(self.lang, "status"),
            ],
            missing_engine=HYMT_ENGINE_DISPLAY,
            install_engine_callback=self._install_hymt_engine,
            remove_engine_callback=self._remove_hymt_engine,
        )
        self.hymt_table.setColumnHidden(0, True)

        self.argos_table = self._add_engine_tab(
            self.translation_tabs,
            "Argos",
            language_manager_text(self.lang, "argos_note"),
            self._populate_argos_table,
            [
                (language_manager_text(self.lang, "install_selected"), self._install_selected_argos, "primary"),
                (language_manager_text(self.lang, "remove_highlighted"), self._remove_selected_argos, "danger"),
                *([(component_update_label(self.lang, 'Argos'), self._update_argos_engine, 'secondary')]
                  if managed_install_supported() else []),
            ],
            header_labels=[
                "",
                language_manager_text(self.lang, "direction"),
                language_manager_text(self.lang, "package"),
                language_manager_text(self.lang, "status"),
            ],
            search_placeholder=language_manager_text(self.lang, "search"),
        )

    def _engine_remove_button_style(self):
        return button_qss(self._is_dark_theme(), "danger",
                          selector="QPushButton#languagePackageEngineRemove", compact=True)

    def _add_engine_tab(
        self,
        target_tabs,
        title,
        note,
        populate_func,
        actions,
        header_labels=None,
        search_placeholder="",
        missing_engine="",
        install_engine_callback=None,
        remove_engine_callback=None,
    ):
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        note_label = QLabel(note)
        note_label.setWordWrap(True)

        # Engine maintenance belongs to the selector menu. The language list
        # below offers only installing or removing its selected packages.
        remove_engine_button = None
        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(10)
        header_row.addWidget(note_label, 1)
        if remove_engine_callback is not None:
            remove_engine_button = QtWidgets.QAction(language_manager_text(self.lang, "remove_engine"), page)
            remove_engine_button.setObjectName("languagePackageEngineRemove")
            remove_engine_button.setToolTip(
                tooltip_text(language_manager_text(self.lang, "remove_engine_tooltip", engine=title))
            )
            remove_engine_button.triggered.connect(remove_engine_callback)
        layout.addLayout(header_row)

        from package_presentation import text as package_text
        size_label = QLabel(package_text(self.lang, 'unknown'), page)
        size_label.setTextFormat(Qt.PlainText)
        size_label.setObjectName('packageSizeSummary')
        size_label.setWordWrap(True)
        size_label.setToolTip(tooltip_text(package_text(self.lang, 'size_help')))
        layout.addWidget(size_label)

        missing_frame = QFrame(page)
        missing_frame.setObjectName("languagePackageEmptyState")
        missing_layout = QVBoxLayout(missing_frame)
        missing_layout.setContentsMargins(20, 16, 20, 16)
        missing_layout.setSpacing(10)
        missing_layout.addStretch()
        missing_title = QLabel()
        missing_title.setObjectName("languagePackageEmptyTitle")
        missing_title.setAlignment(Qt.AlignCenter)
        missing_layout.addWidget(missing_title)
        missing_body = QLabel(language_manager_text(self.lang, "engine_not_installed_body"))
        if title in (HYMT_ENGINE_DISPLAY, RAPIDOCR_ENGINE_DISPLAY):
            missing_body.setText(note)
        missing_body.setObjectName("languagePackageEmptyBody")
        missing_body.setAlignment(Qt.AlignCenter)
        missing_body.setWordWrap(True)
        missing_layout.addWidget(missing_body)
        missing_install_button = QPushButton(language_manager_text(self.lang, "install_engine"))
        missing_install_button.setObjectName("languagePackageAction")
        missing_install_button.setMinimumHeight(34)
        missing_install_button.setMaximumWidth(480)
        if install_engine_callback is not None:
            missing_install_button.clicked.connect(install_engine_callback)
        else:
            missing_install_button.hide()
        missing_layout.addWidget(missing_install_button, 0, Qt.AlignHCenter)
        missing_layout.addStretch()
        missing_frame.hide()
        layout.addWidget(missing_frame, 1)

        filter_edit = None
        if search_placeholder:
            filter_edit = QLineEdit(page)
            filter_edit.setPlaceholderText(search_placeholder)
            filter_edit.setClearButtonEnabled(True)
            layout.addWidget(filter_edit)

        table = PackageTable(page)
        table.rows_fitted.connect(lambda target=table: self._snap_table_to_whole_rows(target))
        table.setColumnCount(5)
        table.setHorizontalHeaderLabels((header_labels or [
            "",
            language_manager_text(self.lang, "language"),
            language_manager_text(self.lang, "package"),
            language_manager_text(self.lang, "status"),
        ]) + [package_text(self.lang, 'size')])
        table.verticalHeader().setVisible(False)
        # Missing packages are selected with checkboxes; installed packages
        # are selected as rows for removal.  NoSelection made the removal
        # action impossible to use.
        table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setAlternatingRowColors(False)
        table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        table.verticalScrollBar().setSingleStep(24)
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        if self._is_dark_theme():
            header.setStyleSheet("QHeaderView::section { background-color: #24212e; color: #f4f6fb; border: 0; padding: 5px; }")
        else:
            header.setStyleSheet("QHeaderView::section { background-color: #f0eef7; color: #202124; border: 0; padding: 5px; }")
        table.setColumnWidth(0, 34)
        table.setColumnHidden(2, True)
        table._package_filter_edit = filter_edit
        table._pending_package_codes = set()
        table.itemChanged.connect(
            lambda item, target=table: self._on_package_item_changed(target, item)
        )
        table.cellClicked.connect(
            lambda row, column, target=table: self._on_package_row_clicked(target, row, column)
        )
        table.itemSelectionChanged.connect(lambda target=table: self._sync_package_selection(target))
        if filter_edit is not None:
            filter_edit.textChanged.connect(lambda _text, target=table: populate_func(target))
        layout.addWidget(table, 1)

        action_widget = QWidget(page)
        action_row = QGridLayout(action_widget)
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(6)
        action_row.setColumnStretch(0, 1)
        action_row.setColumnStretch(1, 1)
        table._package_action_buttons = []
        table._package_engine_actions = []
        for index, (text, callback, role) in enumerate(actions):
            # Give every action an owner before setting its visibility. Update
            # and settings actions previously flashed as tiny native windows.
            action = ('install' if role == 'primary' else 'remove' if role == 'danger' else
                      'update' if callback.__name__.startswith('_update_') else 'settings')
            if action in ('update', 'settings'):
                button = QtWidgets.QAction(text, table)
                trigger = button.triggered
                table._package_engine_actions.append(button)
            else:
                button = QPushButton(text, action_widget)
                button.setObjectName("languagePackageAction")
                button.setMinimumHeight(32)
                button.setAccessibleName(text)
                button.setStyleSheet(button_qss(self._is_dark_theme(), role))
                trigger = button.clicked
                table._package_action_buttons.append(button)
            button.setProperty("buttonRole", role)
            button.setProperty('packageBaseText', text)
            button.setProperty('packageAction', action)
            if action == 'update':
                button.setToolTip(tooltip_text(text))
            if action == 'update':
                button.setProperty('packageUpdatePlan', None)
                trigger.connect(lambda _checked=False, target=table, action_button=button, install=callback:
                                       self._request_update_check(target, action_button, install))
                self._set_update_button_caption(button)
            else:
                trigger.connect(callback)
            if role == 'primary':
                action_row.addWidget(button, 0, 0)
            elif role == 'danger':
                action_row.addWidget(button, 0, 1)
        action_widget.setVisible(bool(table._package_action_buttons))
        layout.addWidget(action_widget)

        table._package_note_label = note_label
        table._package_default_note = note
        missing_body.setToolTip(tooltip_text(note))
        from engine_center import text as center_text
        if install_engine_callback is not None:
            missing_body.setText(center_text(self.lang, 'base'))
        table._package_remove_engine_button = remove_engine_button
        table._package_action_widget = action_widget
        table._package_missing_frame = missing_frame
        table._package_missing_title = missing_title
        table._package_missing_body = missing_body
        table._package_default_missing_body = missing_body.text()
        table._package_missing_install_button = missing_install_button
        table._package_missing_engine = str(missing_engine or "")
        table._package_target_tabs = target_tabs
        table._package_engine = title.lower().replace('hy-mt', 'hymt')
        table._package_size_label = size_label
        table._package_populate = populate_func
        table._package_rows_dirty = True
        target_tabs.addTab(page, title)
        # All pages retain their normal structure and actions. Populate only
        # the selected page; hidden tables can contain hundreds of language
        # items and should not delay opening an unrelated engine or API page.
        if table is self._active_engine_table():
            self._ensure_engine_table(table)
        self._update_package_sizes(table)
        self._sync_package_selection(table)
        return table

    def _sync_package_selection(self, table):
        from engine_center import text as center_text
        pending = bool(getattr(table, '_pending_package_codes', ())) or any(table.item(row, 0) is not None
                      and table.item(row, 0).checkState() == Qt.Checked
                      and not table.item(row, 0).data(Qt.UserRole + 1)
                      and bool(table.item(row, 0).flags() & Qt.ItemIsEnabled)
                      for row in range(table.rowCount()))
        removable = bool(self._highlighted_installed_codes(table))
        busy = self._packages_busy() or getattr(self, '_package_actions_busy', False)
        available = not getattr(table, '_package_download_unavailable', False)
        missing_install = getattr(table, '_package_missing_install_button', None)
        if missing_install is not None:
            missing_install.setEnabled(available and not busy)
        for button in getattr(table, '_package_action_buttons', ()):
            install = button.property('packageAction') == 'install'
            button.setEnabled(not busy and (pending and available if install else removable))
            button.setToolTip(tooltip_text(center_text(self.lang, 'install_hint' if install else 'remove_hint')))

    def _set_engine_missing_state(self, table, missing, engine_name=""):
        missing = bool(missing)
        table._package_is_missing = missing
        engine_name = str(engine_name or getattr(table, "_package_missing_engine", ""))
        frame = getattr(table, "_package_missing_frame", None)
        if frame is None:
            return
        frame.setVisible(missing)
        table.setVisible(not missing)
        note = getattr(table, "_package_note_label", None)
        if note is not None:
            note.setVisible(not missing)
        filter_edit = getattr(table, "_package_filter_edit", None)
        if filter_edit is not None:
            filter_edit.setVisible(not missing)
        actions = getattr(table, "_package_action_widget", None)
        if actions is not None:
            actions.setVisible(not missing and bool(table._package_action_buttons))
        # Nothing to remove while the engine is missing: that state offers
        # Install engine in the middle of the page instead.
        remove_engine = getattr(table, "_package_remove_engine_button", None)
        if remove_engine is not None:
            remove_engine.setVisible(not missing)
        title = getattr(table, "_package_missing_title", None)
        if title is not None:
            title.setText(
                language_manager_text(
                    self.lang,
                    "engine_not_installed_title",
                    engine=engine_name,
                )
            )
        self._refresh_activation()

    def focus_translation_engine(self, engine, source='', target=''):
        engine = str(engine).lower().replace('hy-mt', 'hymt')
        self.tabs.setCurrentWidget(self.translation_section_page)
        for index in range(self.translation_tabs.count()):
            if self.translation_tabs.widget(index).property('translationEngine') == engine:
                self.translation_tabs.setCurrentIndex(index)
                return
        table = self.hymt_table if engine == 'hymt' else self.argos_table
        self.translation_tabs.setCurrentWidget(table.parentWidget())
        if engine == 'argos':
            search = getattr(table, '_package_filter_edit', None)
            if search is not None:
                search.clear()
            self._requested_argos_pair = (str(source), str(target))
            self._focus_requested_argos_pair()

    def _focus_requested_argos_pair(self):
        pair = getattr(self, '_requested_argos_pair', None)
        if not pair or not all(pair):
            return
        table = self.argos_table
        direct = f'{pair[0]}->{pair[1]}'
        for row in range(table.rowCount()):
            item = table.item(row, 0)
            if item is not None and item.data(Qt.UserRole) == direct:
                self._requested_argos_pair = None
                table.selectRow(row)
                table.scrollToItem(item, QAbstractItemView.PositionAtCenter)
                return

    def refresh_all(self):
        for name in ('apple_vision_table', 'windows_table', 'tesseract_table', 'easyocr_table',
                     'rapidocr_table', 'hymt_table', 'argos_table'):
            self._refresh_engine_table(getattr(self, name, None))

    def refresh_catalog(self):
        self._invalidate_update_checks()
        self._windows_tags_cache = None
        self._windows_capabilities_cache = None
        self._windows_ready_codes_cache = None
        self._easyocr_status_cache = None
        self._rapidocr_status_cache = None
        self.refresh_all()
        self._start_runtime_probe()
        self._start_argos_catalog_refresh(True)

    def _start_runtime_probe(self):
        """Refresh slow OCR capabilities without delaying the dialog itself."""
        if self._runtime_probe_active:
            self._runtime_probe_pending = True
            return
        self._initial_probe_timer.stop()
        self._deferred_initial_reads.discard(self._initial_probe_timer)
        if self._runtime_probe_start_error and self.task_status_label.text() == self._runtime_probe_start_error:
            self.task_status_label.clear()
            self.task_status_label.hide()
        self._runtime_probe_start_error = ''
        self._runtime_probe_active = True
        try:
            threading.Thread(target=self._runtime_probe_worker, daemon=True).start()
        except Exception as error:
            self._runtime_probe_active = False
            self._runtime_probe_start_error = language_manager_text(self.lang, 'load_error') + str(error)
            self._show_task_status(self._runtime_probe_start_error, kind='failed')
            self.refresh_all()

    def _runtime_probe_worker(self):
        # A local receipt lookup must also work when metadata is unreachable.
        from engine_center import installed_states
        try:
            states = installed_states()
        except Exception:
            logging.debug('Could not inspect component receipts', exc_info=True)
        else:
            try:
                self._engine_states_ready.emit(states)
            except RuntimeError:
                return
        windows_payload = {
            "windows_tags": [],
            "windows_capabilities": None,
            "windows_ready_codes": [],
        }
        try:
            windows_payload["windows_tags"] = self._available_windows_tags()
        except Exception as exc:
            windows_payload["windows_error"] = str(exc)
        try:
            windows_payload["windows_capabilities"] = self._windows_ocr_capability_catalog()
        except Exception as exc:
            windows_payload["windows_capabilities_error"] = str(exc)
        try:
            import ocr
            available_by_tag = {
                str(tag).lower(): str(tag)
                for tag in windows_payload["windows_tags"]
                if str(tag).strip()
            }
            for language in APP_LANGUAGES:
                matched = ocr._match_available_windows_ocr_tag(
                    windows_ocr_tag(language.code),
                    available_by_tag,
                )
                if matched:
                    windows_payload["windows_ready_codes"].append(language.code)
        except Exception as exc:
            windows_payload["windows_ready_error"] = str(exc)
        self._emit_runtime_probe_payload(windows_payload)

        easyocr_status = (False, "EasyOCR check failed")
        try:
            # The package list needs the installed runtime even when no language
            # models are present. Importing EasyOCR here also loads PyTorch.
            easyocr_status = (self.owner._easyocr_runtime_installed(), "")
        except Exception as exc:
            easyocr_status = (False, str(exc))
        self._emit_runtime_probe_payload({"easyocr": easyocr_status})

        rapidocr_status = (False, "RapidOCR check failed")
        try:
            status = getattr(self.owner, '_rapidocr_runtime_status', None) or self.owner._rapidocr_importable_status
            rapidocr_status = status()
        except Exception as exc:
            rapidocr_status = (False, str(exc))
        self._emit_runtime_probe_payload({"rapidocr": rapidocr_status, "complete": True})

    def _emit_runtime_probe_payload(self, payload):
        try:
            self._runtime_probe_ready.emit(payload)
        except RuntimeError:
            # The user may close the package window while a native worker is
            # still finishing its import probe.
            pass

    @QtCore.pyqtSlot(object)
    def _on_runtime_probe_ready(self, payload):
        if not isinstance(payload, dict):
            return
        if payload.get("complete"):
            self._runtime_probe_active = False
        if self._runtime_probe_pending:
            if not self._runtime_probe_active:
                self._runtime_probe_pending = False
                self._start_runtime_probe()
            return
        if "windows_tags" in payload:
            self._windows_tags_cache = list(payload.get("windows_tags") or [])
            capabilities = payload.get("windows_capabilities")
            self._windows_capabilities_cache = (
                dict(capabilities)
                if isinstance(capabilities, dict) and capabilities
                else None
            )
            if "windows_ready_codes" in payload:
                self._windows_ready_codes_cache = set(
                    payload.get("windows_ready_codes") or []
                )
        if "easyocr" in payload:
            self._easyocr_status_cache = tuple(payload.get("easyocr") or (False, ""))
        if "rapidocr" in payload:
            self._rapidocr_status_cache = tuple(payload.get("rapidocr") or (False, ""))
        if "windows_tags" in payload and self.windows_table is not None:
            self._refresh_engine_table(self.windows_table)
        if "easyocr" in payload and self.easyocr_table is not None:
            self._refresh_engine_table(self.easyocr_table)
        if "rapidocr" in payload and self.rapidocr_table is not None:
            self._refresh_engine_table(self.rapidocr_table)
        if self._engine_states:
            self._on_engine_states_ready(self._engine_states)

    def _on_package_item_changed(self, table, item):
        if item is None or item.column() != 0:
            return
        code = item.data(Qt.UserRole)
        if not code or item.data(Qt.UserRole + 1) or not (item.flags() & Qt.ItemIsEnabled):
            return
        pending = table._pending_package_codes
        if item.checkState() == Qt.Checked:
            pending.add(code)
        else:
            pending.discard(code)
        self._update_package_sizes(table)
        self._sync_package_selection(table)

    def _on_package_row_clicked(self, table, row, column):
        # Qt already toggles the actual checkbox. Let the rest of the row act
        # as a larger hit target without toggling column 0 twice.
        if column == 0:
            return
        item = table.item(row, 0)
        if item is None:
            return
        required = Qt.ItemIsEnabled | Qt.ItemIsUserCheckable
        if (item.flags() & required) != required:
            return
        item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked)

    def _set_language_rows(self, table, rows):
        # A refresh is one model update. In particular, sorting must not move
        # a row between setItem(column=0) and its remaining cells. Preserve an
        # explicitly disabled child even when its parent is also paint-frozen.
        sorting = table.isSortingEnabled()
        updates = not table.testAttribute(Qt.WA_ForceUpdatesDisabled)
        highlighted = set(self._highlighted_codes(table))
        current = table.item(table.currentRow(), 0)
        current_code = current.data(Qt.UserRole) if current is not None else None
        current_column = table.currentColumn()
        blocker = QtCore.QSignalBlocker(table)
        table.setUpdatesEnabled(False)
        table.setSortingEnabled(False)
        try:
            self._populate_language_rows(table, rows)
            if highlighted or current_column >= 0:
                # A search or refresh can put a different package at the same
                # row number. Keep keyboard focus and removal tied to the ID.
                selection = QtCore.QItemSelection()
                new_current = QtCore.QModelIndex()
                model = table.model()
                for row in range(table.rowCount()):
                    first = model.index(row, 0)
                    code = first.data(Qt.UserRole)
                    if code in highlighted:
                        selection.select(first, first)
                    if code and code == current_code:
                        new_current = model.index(row, current_column)
                selector = table.selectionModel()
                selector.select(selection, selector.ClearAndSelect | selector.Rows)
                selector.setCurrentIndex(new_current, selector.NoUpdate)
        finally:
            table.setSortingEnabled(sorting)
            table.setUpdatesEnabled(updates)
            del blocker
        self._sync_package_selection(table)

    def _populate_language_rows(self, table, rows):
        pending = set(getattr(table, "_pending_package_codes", set()))
        # Healthy installed packages stay at the top.  Keep source order inside
        # each group so language lists remain predictable and stable.
        rows = [
            data
            for _source_index, data in sorted(
                enumerate(rows),
                key=lambda pair: (0 if pair[1].get("checked") else 1, pair[0]),
            )
        ]
        table.setRowCount(len(rows))
        dark = self._is_dark_theme()
        header_bg = QColor("#24212e" if dark else "#f0eef7")
        header_fg = QColor("#f4f6fb" if dark else "#202124")
        for column in range(table.columnCount()):
            header_item = table.horizontalHeaderItem(column)
            if header_item is not None:
                header_item.setBackground(QBrush(header_bg))
                header_item.setForeground(QBrush(header_fg))
        even_bg = QColor("#17181d" if dark else "#ffffff")
        odd_bg = QColor("#20212a" if dark else "#f7f6fb")
        fg = QColor("#f4f6fb" if dark else "#202124")
        muted_fg = QColor("#aeb2bf" if dark else "#777777")
        for row, data in enumerate(rows):
            bg = odd_bg if row % 2 else even_bg
            check_item = QTableWidgetItem()
            code = data["code"]
            check_item.setData(Qt.UserRole, code)
            check_item.setData(Qt.UserRole + 1, bool(data.get('checked')))
            show_checkbox = data.get("show_checkbox", True)
            selectable = bool(data.get("selectable", False))
            if data.get("checked") or data.get("selection_invalid", False):
                pending.discard(code)
            if show_checkbox:
                check_item.setCheckState(
                    Qt.Checked
                    if data["checked"] or (selectable and code in pending)
                    else Qt.Unchecked
                )
            flags = Qt.ItemIsUserCheckable if show_checkbox else Qt.NoItemFlags
            if show_checkbox and data.get('checked'):
                # Qt starts a full-row selection at column zero on some platforms.
                # An installed checkmark can select its row, but cannot be toggled.
                flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
            elif show_checkbox and selectable:
                flags |= Qt.ItemIsEnabled | Qt.ItemIsSelectable
            check_item.setFlags(flags)
            check_item.setData(Qt.UserRole + 2, int(flags))
            check_item.setBackground(QBrush(bg))
            check_item.setForeground(QBrush(fg if selectable else muted_fg))
            table.setItem(row, 0, check_item)

            icon_path = data.get("icon", "")
            icon = load_icon(resource_path(icon_path)) if icon_path else QIcon()
            lang_item = QTableWidgetItem(icon, data["name"])
            lang_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            lang_item.setBackground(QBrush(bg))
            lang_item.setForeground(QBrush(fg))
            lang_item.setToolTip(tooltip_text(data['name'] + '\n' + data['package']))
            table.setItem(row, 1, lang_item)

            package_item = QTableWidgetItem(data["package"])
            package_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            package_item.setBackground(QBrush(bg))
            package_item.setForeground(QBrush(fg))
            table.setItem(row, 2, package_item)

            status_item = QTableWidgetItem(data["status"])
            status_item.setData(Qt.UserRole, data['status'])
            status_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            status_item.setBackground(QBrush(bg))
            status_item.setForeground(QBrush(fg if data.get("checked") or data.get("selectable") else muted_fg))
            table.setItem(row, 3, status_item)
            size_item = QTableWidgetItem('—')
            size_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            size_item.setBackground(QBrush(bg))
            size_item.setForeground(QBrush(fg))
            size_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            from package_presentation import text as package_text
            size_item.setToolTip(tooltip_text(package_text(self.lang, 'unknown')))
            table.setItem(row, 4, size_item)
        table.resizeRowsToContents()
        table._schedule_fit()
        table._pending_package_codes = pending
        self._update_package_sizes(table)

    @QtCore.pyqtSlot(object)
    def _on_package_sizes_ready(self, catalog):
        from package_presentation import PackageSizes
        if isinstance(catalog, dict):
            previous = self._package_sizes.catalog.get('revision') if self._package_sizes else None
            revision = catalog.get('revision')
            if previous is not None and revision is not None:
                if revision < previous:
                    return
                if revision > previous:
                    self._invalidate_update_checks(completed_only=True)
            self._package_sizes = PackageSizes(catalog, channel=os.environ.get('CLICKNTRANSLATE_COMPONENT_CHANNEL', 'stable'))
            self._package_sizes_error = ''
            if self._download_access_page is not None:
                self._download_access_page._catalog = catalog
        else:
            self._package_sizes_error = str(catalog or '')
        for table in (self.windows_table, self.tesseract_table, self.easyocr_table,
                      self.rapidocr_table, self.hymt_table, self.argos_table):
            if table is not None:
                self._update_package_sizes(table)
                self._sync_package_selection(table)

    def _package_model_codes(self, engine, code):
        if not code:
            return []
        if engine == 'tesseract':
            return [tesseract_language_code(code)]
        if engine == 'easyocr':
            return self._easyocr_model_groups_for_language(code)
        return [code.replace('->', '__')] if engine == 'argos' else []

    def _update_package_sizes(self, table):
        from package_presentation import text as package_text, format_size
        label = getattr(table, '_package_size_label', None)
        if label is None:
            return
        engine = table._package_engine
        sizes = self._package_sizes
        unavailable = (sizes is not None and engine not in ('windows', 'apple vision')
                       and engine not in sizes.bundles and managed_install_supported())
        table._package_download_unavailable = unavailable
        managed_table = engine not in ('windows', 'apple vision')
        catalog_error = self._package_sizes_error if managed_table else ''
        catalog_notice = (package_text(self.lang, 'cached_sizes' if sizes is not None else 'catalog_failed')
                          if catalog_error else '')
        body = package_text(self.lang, 'unavailable') if unavailable else table._package_default_missing_body
        table._package_missing_body.setText(catalog_notice if catalog_notice and not unavailable else body)
        table._package_missing_body.setToolTip(tooltip_text(catalog_error or table._package_default_note))
        pending_codes = set()
        selected = set()
        installed_pairs = set()
        if engine == 'argos':
            installed_pairs = {f"{p.get('source_code')}__{p.get('target_code')}".lower()
                               for p in self._argos_catalog if p.get('installed')}
        label.setVisible(not getattr(table, '_package_is_missing', False))
        if engine in ('windows', 'apple vision'):
            summary = package_text(self.lang, 'windows' if engine == 'windows' else 'included')
        elif sizes is None:
            summary = package_text(self.lang, 'unknown')
        elif engine not in sizes.bundles:
            summary = package_text(self.lang, 'unavailable' if unavailable else 'unknown')
            if unavailable:
                if installed_pairs:
                    summary = package_text(self.lang, 'local_only')
                table._pending_package_codes.clear()
                blocker = QtCore.QSignalBlocker(table)
                for row in range(table.rowCount()):
                    check = table.item(row, 0)
                    size_item = table.item(row, 4)
                    if check is None or size_item is None:
                        continue
                    size_item.setText('—')
                    size_item.setToolTip(tooltip_text(summary))
                    if check.data(Qt.UserRole) and not check.data(Qt.UserRole + 1):
                        if check.data(Qt.CheckStateRole) is not None:
                            check.setCheckState(Qt.Unchecked)
                        check.setFlags(check.flags() & ~Qt.ItemIsEnabled)
                        table.item(row, 3).setText(summary)
                del blocker
                missing_install = table._package_missing_install_button
                missing_install.setText(language_manager_text(self.lang, 'install_engine'))
                missing_install.setToolTip(tooltip_text(summary))
                for button in table._package_action_buttons:
                    if button.property('packageAction') == 'install':
                        button.setText(str(button.property('packageBaseText')))
                        button.setAccessibleName(button.text())
        else:
            runtime, base_models = sizes.split_base(engine)
            blocker = QtCore.QSignalBlocker(table)
            for row in range(table.rowCount()):
                check = table.item(row, 0)
                size_item = table.item(row, 4)
                if check is None or size_item is None:
                    continue
                code = str(check.data(Qt.UserRole) or '')
                if not code:
                    continue
                codes = self._package_model_codes(engine, code)
                original_flags = check.data(Qt.UserRole + 2)
                if original_flags is not None:
                    check.setFlags(Qt.ItemFlags(original_flags))
                status_item = table.item(row, 3)
                if status_item.data(Qt.UserRole) is not None:
                    status_item.setText(str(status_item.data(Qt.UserRole)))
                size = sizes.size(engine, codes, base=False) if codes else None
                if engine == 'hymt':
                    size = base_models if code == 'hymt-model' else runtime
                elif engine == 'rapidocr':
                    files = sizes.bundles[engine]['files']
                    if code == 'rapidocr-engine':
                        size = runtime
                    elif code in ('rapidocr-detector', 'rapidocr-recognition'):
                        chosen = [f for f in files if f['destination'].startswith('models/')
                                  and (('_rec_' in f['destination']) == (code == 'rapidocr-recognition'))]
                        size = sum(sizes.catalog['artifacts'][digest]['size'] for digest in {f['sha256'] for f in chosen})
                supported = not codes or all(c in sizes.bundles[engine].get('language_files', {}) for c in codes)
                if check.checkState() == Qt.Checked and supported:
                    selected.update(codes)
                    if not check.data(Qt.UserRole + 1):
                        pending_codes.update(codes)
                value = format_size(size) if supported else '—'
                if engine == 'rapidocr' and code == 'rapidocr-runtime':
                    value = package_text(self.lang, 'included')
                size_item.setText(value)
                if not supported and not check.data(Qt.UserRole + 1):
                    check.setCheckState(Qt.Unchecked)
                    table._pending_package_codes.discard(code)
                    check.setFlags(check.flags() & ~Qt.ItemIsEnabled)
                    table.item(row, 3).setText(package_text(self.lang, 'unsupported'))
                hint = (package_text(self.lang, 'bundled') if engine == 'rapidocr' and code == 'rapidocr-runtime'
                        else package_text(self.lang, 'size_help'))
                size_item.setToolTip(tooltip_text(hint if supported else package_text(self.lang, 'unsupported')))
            del blocker
            # The Argos search only populates matching rows. Checked packages
            # which are now off screen still belong to the requested download.
            for code in tuple(table._pending_package_codes):
                codes = self._package_model_codes(engine, code)
                if all(c in sizes.bundles[engine].get('language_files', {}) for c in codes):
                    pending_codes.update(codes)
                else:
                    table._pending_package_codes.discard(code)
            selected.update(pending_codes, installed_pairs)
            runtime, models = sizes.breakdown(engine, selected)
            summary = (f"{package_text(self.lang, 'engine')}: {format_size(runtime)}"
                       f"   ·   {package_text(self.lang, 'models')}: {format_size(models)}")
            initial = {'tesseract': {'eng', 'rus'}, 'easyocr': {'english_g2'}}.get(engine, set())
            initial.intersection_update(sizes.bundles[engine].get('language_files', {}))
            install_size = sizes.size(engine, initial)
            install_button = table._package_missing_install_button
            install_button.setText(language_manager_text(self.lang, 'install_engine') + ' · ' + format_size(install_size))
            install_button.setToolTip(tooltip_text(package_text(self.lang, 'size_help')))
            for button in _package_controls(table):
                action = button.property('packageAction')
                base_text = str(button.property('packageBaseText'))
                if action == 'install' and pending_codes and engine == 'argos':
                    from component_runtime import managed_runtime
                    value = sizes.argos_transfer_size(installed_pairs, pending_codes,
                                                      first_install=managed_runtime('argos') is None)
                    if value is None:
                        table._package_download_unavailable = True
                        button.setText(base_text)
                        missing = installed_pairs.difference(sizes.bundles[engine]['languages'])
                        names = [code.upper().replace('__', '→') for code in sorted(missing)
                                 if re.fullmatch(r'[a-z0-9_-]{1,32}', code)]
                        summary = package_text(self.lang, 'preserve_pairs')
                        if names:
                            summary += ' · ' + ', '.join(names[:2]) + ('…' if len(names) > 2 else '')
                    else:
                        button.setText(base_text + ' · ' + format_size(value))
                elif action == 'install' and pending_codes:
                    value = sizes.size(engine, pending_codes, base=False)
                    button.setText(base_text + ' · ' + format_size(value))
                elif action == 'update':
                    self._set_update_button_caption(button)
                else:
                    button.setText(base_text)
                if action != 'update' and isinstance(button, QWidget):
                    button.setAccessibleName(button.text())
        if catalog_notice:
            summary = (summary + '\n' + catalog_notice) if sizes is not None else catalog_notice
        table._package_summary = summary
        table._package_summary_hint = catalog_error or package_text(self.lang, 'size_help')
        status = getattr(table, '_package_update_status', '')
        label.setText(summary + ('\n' + status if status else ''))
        label.setToolTip(tooltip_text(table._package_summary_hint))
        label.setAccessibleDescription(table._package_summary_hint)
        table._schedule_fit()

    def _set_update_button_caption(self, button):
        from engine_center import text as center_text
        from package_presentation import format_size
        plan = button.property('packageUpdatePlan')
        if button.property('packageUpdateChecking'):
            caption = center_text(self.lang, 'checking')
        elif isinstance(plan, dict) and not plan.get('current', True):
            caption = center_text(self.lang, 'update') + ' · ' + format_size(plan['size'])
        elif isinstance(plan, dict):
            caption = center_text(self.lang, 'current')
        else:
            caption = center_text(self.lang, 'check_updates')
        button.setText(caption)
        if isinstance(button, QWidget):
            button.setAccessibleName(caption)
        help_text = (center_text(self.lang, 'update') + ': ' + str(plan.get('available', ''))
                     + '\n' + format_size(plan['size'])
                     if isinstance(plan, dict) and not plan.get('current', True)
                     else center_text(self.lang, 'check_help'))
        button.setToolTip(tooltip_text(help_text))

    def _clear_update_offer(self, table, button):
        from package_presentation import text as package_text
        if getattr(table, '_package_update_status', ''):
            table._package_update_status = ''
            label = table._package_size_label
            label.setText(getattr(table, '_package_summary', ''))
            label.setToolTip(tooltip_text(getattr(table, '_package_summary_hint', package_text(self.lang, 'size_help'))))
        button.setProperty('packageUpdatePlan', None)
        button.setProperty('packageUpdateChecking', False)
        button.setEnabled(not self._packages_busy())
        self._set_update_button_caption(button)

    def _invalidate_update_checks(self, *, completed_only=False):
        # An offer includes the installed revision and the size of the package.
        # A refresh or a local installation invalidates those values.
        if not completed_only:
            self._update_check_generation += 1
        for table in (self.tesseract_table, self.easyocr_table, self.rapidocr_table,
                      self.hymt_table, self.argos_table):
            if table is None:
                continue
            for button in table._package_engine_actions:
                if button.property('packageAction') != 'update':
                    continue
                if not completed_only or not button.property('packageUpdateChecking'):
                    self._clear_update_offer(table, button)

    def _request_update_check(self, table, button, install):
        if self._packages_busy():
            self._restore_task_progress()
            return
        plan = button.property('packageUpdatePlan')
        if isinstance(plan, dict) and not plan.get('current', True):
            button.setProperty('packageUpdatePlan', None)
            self._set_update_button_caption(button)
            install()
            return
        if button.property('packageUpdateChecking'):
            return
        button.setProperty('packageUpdateChecking', True)
        button.setEnabled(False)
        self._set_update_button_caption(button)
        try:
            threading.Thread(target=self._check_update_worker, args=(table._package_engine, self._update_check_generation),
                             name='ComponentUpdateCheck', daemon=True).start()
        except Exception as error:
            from component_texts import error_text
            self._on_update_plan_ready(table._package_engine, {'error': error_text(self.lang, error)})

    def _refresh_catalog(self, store, previous):
        # Both locks are held. A concurrent request can reuse the catalog
        # refreshed since it started; a later independent check fetches again.
        from component_catalog import trusted_catalog
        if self._verified_catalog is previous:
            self._verified_catalog = trusted_catalog(store.root)
        return self._verified_catalog

    def _check_update_worker(self, engine, generation):
        from component_catalog import component_store_path
        from component_store import ComponentStore
        from engine_center import compare_update
        try:
            store = ComponentStore(component_store_path())
            previous = self._verified_catalog
            with self._catalog_read_lock, store.lock():
                catalog = self._refresh_catalog(store, previous)
                result = compare_update(catalog, engine, store=store,
                    channel=os.environ.get('CLICKNTRANSLATE_COMPONENT_CHANNEL', 'stable'))
                result['catalog_revision'] = catalog.get('revision')
            self._package_sizes_ready.emit(catalog)
        except Exception as error:
            from component_texts import error_text
            message = (language_manager_text(self.lang, 'task_busy_help')
                       if getattr(error, 'code', '') == 'operation_busy' else error_text(self.lang, error))
            result = {'error': message}
        try:
            self._update_plan_ready.emit(engine, result, generation)
        except RuntimeError:
            pass

    @QtCore.pyqtSlot(str, object, int)
    def _on_update_plan_ready(self, engine, plan, generation=None):
        if generation is not None and generation != self._update_check_generation:
            return
        from engine_center import text as center_text
        table = next((item for item in (self.tesseract_table, self.easyocr_table, self.rapidocr_table,
                     self.hymt_table, self.argos_table) if item is not None and item._package_engine == engine), None)
        if table is None:
            return
        for button in _package_controls(table):
            if button.property('packageAction') != 'update':
                continue
            revision = plan.get('catalog_revision')
            current = self._package_sizes.catalog.get('revision') if self._package_sizes else None
            if revision is not None and current is not None and revision < current:
                self._clear_update_offer(table, button)
                return
            button.setProperty('packageUpdateChecking', False)
            button.setEnabled(not self._packages_busy())
            if self._packages_busy() and button.property('packageBusyWasEnabled') is not None:
                button.setProperty('packageBusyWasEnabled', True)
            button.setProperty('packageUpdatePlan', None if 'error' in plan else plan)
            self._set_update_button_caption(button)
        label = table._package_size_label
        if 'error' in plan:
            table._package_update_status = str(plan['error'])
        else:
            table._package_update_status = (center_text(self.lang, 'current') + ': ' + plan['available'] if plan['current'] else
                center_text(self.lang, 'installed') + ': ' + (plan['installed'] or '—') + '\n' +
                center_text(self.lang, 'available') + ': ' + plan['available'])
        label.setText(getattr(table, '_package_summary', '') + '\n' + table._package_update_status)
        label.setToolTip(tooltip_text(label.text()))
        label.show()

    @QtCore.pyqtSlot(object)
    def _on_engine_states_ready(self, states):
        self._engine_states = states
        from engine_center import text as center_text
        for table in (self.tesseract_table, self.easyocr_table, self.rapidocr_table, self.hymt_table, self.argos_table):
            state = states.get(table._package_engine)
            if state is not None and not getattr(table, '_package_is_missing', True):
                note = table._package_note_label
                note.setText(center_text(self.lang, 'managed' if state else 'local'))
                note.setToolTip(tooltip_text(table._package_default_note + '\n' + center_text(self.lang, 'base')))

    def _language_name(self, language):
        return language.display_name(self.lang)

    def _language_display_name(self, code):
        for language in APP_LANGUAGES:
            if language.code == code:
                return language.display_name(self.lang)
        return str(code).upper()

    def _status_installed(self):
        return language_manager_text(self.lang, "installed")

    def _status_missing(self):
        return language_manager_text(self.lang, "missing")

    def _status_can_download(self):
        return language_manager_text(self.lang, "can_download")

    def _status_engine_missing(self, engine_name):
        return language_manager_text(self.lang, "engine_missing", engine=engine_name)

    def _status_checking(self):
        if getattr(self, '_runtime_probe_start_error', ''):
            from engine_center import text as center_text
            return center_text(self.lang, 'unchecked')
        return language_manager_text(self.lang, "checking")

    def _available_windows_tags(self):
        try:
            import ocr
            return list(ocr._get_available_windows_ocr_language_tags())
        except Exception:
            return []

    def _windows_ocr_capability_catalog(self):
        """Return OCR capability tags and states available on this Windows build."""
        if sys.platform != "win32":
            return {}
        create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        command = (
            "$ErrorActionPreference='Stop'; "
            "Get-WindowsCapability -Online | "
            "Where-Object { $_.Name -like 'Language.OCR~~~*' } | "
            "ForEach-Object { '{0}|{1}' -f $_.Name,$_.State }"
        )
        # One at a time. Every one of these opens a DISM session against the
        # online image, and the tab, the runtime probe and the post-install
        # verification all ask at once — dism.log showed three sessions inside
        # the same second. Overlapping sessions are what makes Windows answer
        # "servicing is busy", and each one costs a PowerShell start-up anyway.
        with _WINDOWS_SERVICING_LOCK:
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=create_no_window,
                timeout=30,
            )
        if completed.returncode != 0:
            raise RuntimeError((completed.stdout or "").strip() or "Could not query Windows OCR capabilities")
        catalog = {}
        pattern = re.compile(r"^Language\.OCR~~~(.+?)~0\.0\.1\.0\|(.+)$", re.IGNORECASE)
        for line in (completed.stdout or "").splitlines():
            match = pattern.match(line.strip())
            if match:
                catalog[match.group(1).lower()] = match.group(2).strip()
        return catalog

    def _populate_windows_table(self, table):
        self._set_engine_missing_state(table, False)
        available_tags = self._windows_tags_cache
        checking = available_tags is None
        available_tags = available_tags or []
        capability_catalog = self._windows_capabilities_cache
        catalog_known = isinstance(capability_catalog, dict)
        capability_catalog = capability_catalog or {}
        available_by_tag = {str(tag).lower(): str(tag) for tag in available_tags if str(tag).strip()}
        rows = []
        for language in APP_LANGUAGES:
            expected = windows_ocr_tag(language.code)
            matched = ""
            try:
                import ocr
                matched = ocr._match_available_windows_ocr_tag(expected, available_by_tag)
            except Exception:
                matched = available_by_tag.get(expected.lower(), "")
            api_installed = bool(matched)
            engine_ready = (
                language.code in self._windows_ready_codes_cache
                if self._windows_ready_codes_cache is not None
                else api_installed
            )
            capability_state = capability_catalog.get(expected.lower(), "")
            capability_installed = capability_state.lower() == "installed"
            supported = not catalog_known or expected.lower() in capability_catalog
            unavailable = bool(catalog_known and not supported)
            # Do not trust a single Windows signal.  Interrupted DISM work can
            # report the capability as Installed before WinRT can create/use
            # the OCR language.  Such rows are offered for repair instead of
            # being presented as healthy packages.
            installed = (
                api_installed and engine_ready and capability_installed
                if catalog_known
                else api_installed and engine_ready
            )
            repair_needed = bool(
                catalog_known
                and supported
                and (
                    api_installed != capability_installed
                    or (capability_installed and not engine_ready)
                )
            )
            if checking:
                status = self._status_checking()
            elif installed:
                status = f"{self._status_installed()} ({matched or expected})"
            elif repair_needed:
                status = language_manager_text(self.lang, "repair_needed")
            elif unavailable:
                status = language_manager_text(self.lang, "unavailable")
            else:
                status = self._status_missing()
            rows.append({
                "code": language.code,
                "icon": language_icon_path(language.code),
                "name": self._language_name(language),
                "package": expected,
                "status": status,
                "checked": installed,
                "selectable": bool(not checking and supported and not installed),
                "selection_invalid": unavailable,
                "repair": repair_needed,
            })
        self._set_language_rows(table, rows)

    def _tesseract_data_dirs(self):
        tess_cmd = self.owner._find_available_tesseract_exe()
        if not tess_cmd:
            return "", []
        import ocr
        return tess_cmd, ocr._tesseract_data_directories(tess_cmd)

    def _tesseract_language_installed(self, tess_code, data_dirs):
        import ocr
        return any(ocr._tesseract_model_present(path, tess_code) for path in data_dirs)

    def _populate_tesseract_table(self, table):
        tess_cmd, data_dirs = self._tesseract_data_dirs()
        self._set_engine_missing_state(table, not bool(tess_cmd), "Tesseract")
        if not tess_cmd:
            table.setRowCount(0)
            table._pending_package_codes.clear()
            return
        rows = []
        for language in APP_LANGUAGES:
            tess_code = tesseract_language_code(language.code)
            installed = bool(tess_cmd and self._tesseract_language_installed(tess_code, data_dirs))
            rows.append({
                "code": language.code,
                "icon": language_icon_path(language.code),
                "name": self._language_name(language),
                "package": f"{tess_code}.traineddata",
                "status": (
                    self._status_engine_missing("Tesseract")
                    if not tess_cmd else
                    self._status_installed()
                    if installed else
                    self._status_can_download()
                ),
                "checked": installed,
                "selectable": bool(tess_cmd and not installed),
            })
        self._set_language_rows(table, rows)

    def _easyocr_model_dir(self):
        return os.path.join(self.owner._local_easyocr_dir(), "models")

    def _easyocr_model_groups_for_language(self, language_code):
        manifest = getattr(self,'_easyocr_manifest',{})
        if manifest:
            group = manifest.get('language_groups',EASYOCR_MODEL_GROUP_BY_LANGUAGE).get(language_code)
            return [group] if group in manifest.get('available_languages',manifest.get('languages',())) else []
        # EasyOCR adds English as a compatible language, but loads one
        # recognition network chosen by the primary script (for example,
        # cyrillic_g2 for ["ru", "en"] or zh_sim_g2 for ["ch_sim", "en"]).
        # Requiring english_g2 as a second file made successful installs look
        # incomplete and hid them from language selectors.
        easy_codes = easyocr_language_codes(language_code)
        primary_code = easy_codes[0] if easy_codes else language_code
        group = EASYOCR_MODEL_GROUP_BY_LANGUAGE.get(
            primary_code,
            EASYOCR_MODEL_GROUP_BY_LANGUAGE.get(language_code),
        )
        return [group] if group else []

    def _easyocr_group_installed(self, group):
        model_dir = self._easyocr_model_dir()
        filename = getattr(self,'_easyocr_manifest',{}).get('model_files',{}).get(group)
        variants = (filename,) if filename else EASYOCR_MODEL_FILE_VARIANTS.get(group, (f"{group}.pth",))
        return any(os.path.isfile(os.path.join(model_dir, filename)) for filename in variants)

    def _easyocr_language_installed(self, language_code):
        model_dir = self._easyocr_model_dir()
        if not os.path.isfile(os.path.join(model_dir, "craft_mlt_25k.pth")):
            return False
        groups = self._easyocr_model_groups_for_language(language_code)
        return bool(groups) and all(self._easyocr_group_installed(group) for group in groups)

    def _populate_easyocr_table(self, table):
        from component_runtime import managed_runtime
        runtime = managed_runtime('easyocr')
        self._easyocr_manifest = runtime['receipt'] if runtime else {}
        checking = self._easyocr_status_cache is None
        engine_ready, _error = self._easyocr_status_cache or (False, "")
        self._set_engine_missing_state(
            table,
            bool(not checking and not engine_ready),
            EASYOCR_ENGINE_DISPLAY,
        )
        if not checking and not engine_ready:
            table.setRowCount(0)
            table._pending_package_codes.clear()
            return
        rows = []
        for language in APP_LANGUAGES:
            groups = self._easyocr_model_groups_for_language(language.code)
            installed = bool(engine_ready and self._easyocr_language_installed(language.code))
            package = "craft + " + ", ".join(groups) if groups else "craft"
            rows.append({
                "code": language.code,
                "icon": language_icon_path(language.code),
                "name": self._language_name(language),
                "package": package,
                "status": (
                    self._status_checking()
                    if checking else
                    {'ru': 'Язык не поддерживается этим движком', 'en': 'Language not supported by this engine',
                     'es': 'Idioma no compatible con este motor', 'de': 'Sprache von dieser Engine nicht unterstützt',
                     'fr': 'Langue non prise en charge par ce moteur', 'zh': '此引擎不支持该语言',
                        'pt': 'Idioma não suportado por este mecanismo',
                        'it': 'Lingua non supportata da questo motore',

                     'ar': 'هذا المحرك لا يدعم اللغة',

                    'tr': 'Bu motor dili desteklemiyor',
                    'hi': 'यह इंजन भाषा का समर्थन नहीं करता',
                    'id': 'Bahasa tidak didukung mesin ini',
                }.get(self.lang, 'Language not supported by this engine')
                    if not groups else
                    self._status_engine_missing(EASYOCR_ENGINE_DISPLAY)
                    if not engine_ready else
                    self._status_installed()
                    if installed else
                    self._status_can_download()
                ),
                "checked": installed,
                "selectable": bool(groups and engine_ready and not installed),
            })
        self._set_language_rows(table, rows)

    def _populate_apple_vision_table(self, table):
        from macos_ocr import localized_languages
        rows = []
        for tag, name in localized_languages(self.lang):
            rows.append({
                "code": tag, "name": name, "package": f"Apple Vision · {tag}",
                "icon": locale_icon_path(tag),
                "status": self._status_installed(), "checked": True,
                "selectable": False, "show_checkbox": False,
            })
        self._set_language_rows(table, rows)

    def _populate_rapidocr_table(self, table):
        from rapidocr_models import installed_languages
        locate = getattr(getattr(self, 'owner', None), '_local_rapidocr_dir', None)
        modern_models = bool(installed_languages(locate() if callable(locate) else
                             os.environ.get('CLICKNTRANSLATE_RAPIDOCR_DIR', '')))
        checking = self._rapidocr_status_cache is None
        engine_ready, _error = self._rapidocr_status_cache or (False, "")
        self._set_engine_missing_state(
            table,
            bool(not checking and not engine_ready),
            RAPIDOCR_ENGINE_DISPLAY,
        )
        if not checking and not engine_ready:
            table.setRowCount(0)
            table._pending_package_codes.clear()
            return
        installed = self._status_installed()
        missing = self._status_missing()
        needs_engine = language_manager_text(self.lang, "engine_first")
        rows = [
            {
                "code": "rapidocr-engine",
                "icon": "",
                "name": language_manager_text(self.lang, "ocr_engine"),
                "package": "rapidocr",
                "status": self._status_checking() if checking else installed if engine_ready else missing,
                "checked": bool(engine_ready),
                "selectable": False,
                "show_checkbox": False,
            },
            {
                "code": "rapidocr-runtime",
                "icon": "",
                "name": language_manager_text(self.lang, "runtime"),
                "package": "onnxruntime",
                "status": self._status_checking() if checking else installed if engine_ready else missing,
                "checked": bool(engine_ready),
                "selectable": False,
                "show_checkbox": False,
            },
            {
                "code": "rapidocr-detector",
                "icon": "",
                "name": language_manager_text(self.lang, "detector"),
                "package": "PP-OCRv5 mobile" if modern_models else "PP-OCR detector",
                "status": self._status_checking() if checking else installed if engine_ready else needs_engine,
                "checked": bool(engine_ready),
                "selectable": False,
                "show_checkbox": False,
            },
            {
                "code": "rapidocr-recognition",
                "icon": "",
                "name": language_manager_text(self.lang, "recognition"),
                "package": ("PP-OCRv5 mobile" if modern_models else
                            " + ".join(language_display_name(code, self.lang) for code in ('zh', 'en'))),
                "status": self._status_checking() if checking else installed if engine_ready else needs_engine,
                "checked": bool(engine_ready),
                "selectable": False,
                "show_checkbox": False,
            },
        ]
        self._set_language_rows(table, rows)

    def _hymt_package_name(self):
        locate = getattr(self.owner, "_local_hymt_dir", None)
        folder = locate() if callable(locate) else ""
        return os.path.basename(str(folder).rstrip("\\/")) or "hymt"

    def _populate_hymt_table(self, table):
        """Hy-MT ships as one local model, so the table lists what it is made of
        rather than languages to tick."""
        if table is None:
            return
        # An owner without the probe (a stub, a partially built window) means
        # "not installed" rather than a crash while the dialog is opening.
        probe = getattr(self.owner, "_hymt_installed", None)
        installed = bool(probe()) if callable(probe) else False
        self._set_engine_missing_state(table, not installed, HYMT_ENGINE_DISPLAY)
        if not installed:
            table.setRowCount(0)
            table._pending_package_codes.clear()
            return
        status = self._status_installed()
        from component_runtime import managed_runtime
        managed = managed_runtime('hymt')
        receipt = managed['receipt'] if managed else {}
        rows = [
            {
                "code": "hymt-engine",
                "icon": "",
                "name": language_manager_text(self.lang, "translation_engine"),
                "package": ('llama.cpp b' + receipt['runner_build']) if receipt else 'Hy-MT',
                "status": status,
                "checked": True,
                "selectable": False,
                "show_checkbox": False,
            },
            {
                "code": "hymt-model",
                "icon": "",
                "name": language_manager_text(self.lang, "local_model"),
                "package": os.path.basename(receipt['model']) if receipt else self._hymt_package_name(),
                "status": status,
                "checked": True,
                "selectable": False,
                "show_checkbox": False,
            },
        ]
        self._set_language_rows(table, rows)

    def _argos_direction_name(self, source_code, target_code):
        return language_pair_name(source_code, target_code, self.lang)

    def _populate_argos_table(self, table):
        self._set_engine_missing_state(table, False)
        languages_by_code = {language.code: language for language in APP_LANGUAGES}
        supported = set(languages_by_code)
        rows = []
        filter_edit = getattr(table, "_package_filter_edit", None)
        query = str(filter_edit.text() if filter_edit is not None else "").strip().casefold()
        normalized_query = query.replace("→", "->").replace(" ", "")

        def package_sort_key(package):
            source_code = str(package.get("source_code") or "").lower()
            target_code = str(package.get("target_code") or "").lower()
            pair = (source_code, target_code)
            preferred_rank = {("en", "ru"): 0, ("ru", "en"): 1}.get(pair, 2)
            return (
                0 if package.get("installed") else 1,
                preferred_rank,
                source_code,
                target_code,
            )

        packages = sorted(
            self._argos_catalog,
            key=package_sort_key,
        )
        for package in packages:
            source_code = str(package.get("source_code") or "").lower()
            target_code = str(package.get("target_code") or "").lower()
            if source_code not in supported or target_code not in supported:
                continue
            source = languages_by_code[source_code]
            target = languages_by_code[target_code]
            pair_code = f"{source_code}->{target_code}"
            direction = self._argos_direction_name(source_code, target_code)
            searchable = " ".join(
                (
                    pair_code,
                    direction,
                    source.english_name,
                    source.russian_name,
                    source.display_name(self.lang),
                    target.english_name,
                    target.russian_name,
                    target.display_name(self.lang),
                    str(package.get("package_name") or ""),
                )
            ).casefold()
            normalized_searchable = searchable.replace("→", "->").replace(" ", "")
            if query and query not in searchable and normalized_query not in normalized_searchable:
                continue
            installed = bool(package.get("installed"))
            available = bool(package.get("available"))
            version = str(package.get("version") or "").strip()
            status = self._status_installed() if installed else self._status_can_download() if available else self._status_missing()
            if version:
                status = f"{status} · v{version}"
            rows.append({
                "code": pair_code,
                "icon": language_icon_path(source_code),
                "name": direction,
                "package": str(package.get("package_name") or f"translate-{source_code}_{target_code}"),
                "status": status,
                "checked": installed,
                "selectable": bool(available and not installed),
            })
        if not rows:
            if self._argos_catalog_loading:
                message = language_manager_text(self.lang, "loading")
            elif query and self._argos_catalog:
                message = language_manager_text(self.lang, "no_match")
            elif self._argos_catalog_error and not getattr(table, '_package_download_unavailable', False):
                message = language_manager_text(self.lang, "load_error") + self._argos_catalog_error
            else:
                message = language_manager_text(self.lang, "no_packages")
            rows = [{
                "code": "",
                "icon": "",
                "name": message,
                "package": "",
                "status": "",
                "checked": False,
                "selectable": False,
                "show_checkbox": False,
            }]
        self._set_language_rows(table, rows)

    def _start_argos_catalog_refresh(self, refresh):
        if self._argos_catalog_request_active:
            self._argos_refresh_pending = bool(self._argos_refresh_pending or refresh)
            return
        self._initial_catalog_timer.stop()
        self._deferred_initial_reads.discard(self._initial_catalog_timer)
        self._argos_catalog_request_active = True
        self._argos_catalog_loading = True
        self._argos_catalog_error = ""
        if self.argos_table is not None:
            self._refresh_engine_table(self.argos_table)
        try:
            threading.Thread(target=self._load_argos_catalog_worker, args=(bool(refresh),), daemon=True).start()
        except Exception as error:
            self._on_argos_catalog_ready(str(error))

    def _load_argos_catalog_worker(self, refresh):
        error = ""
        packages = None
        catalog = None
        managed = managed_install_supported()
        load_sizes = refresh and managed
        try:
            import translater
            if managed:
                from component_catalog import component_store_path
                from component_store import ComponentStore
                from component_argos import catalog_rows
                store = ComponentStore(component_store_path())
                previous = self._verified_catalog
                with self._catalog_read_lock:
                    if refresh:
                        with store.lock():
                            catalog = self._refresh_catalog(store, previous)
                        self._package_sizes_ready.emit(catalog)
                    else:
                        # Reopening the dialog and completing a language task
                        # are local actions. Never fetch the SDK index here.
                        catalog = self._verified_catalog
                    # catalog_rows acquires its own store lock for installed models.
                    packages = catalog_rows(refresh=catalog is not None, catalog_loader=lambda _root: catalog)
            else:
                packages = translater.argos_package_catalog(refresh=refresh)
        except Exception as exc:
            from component_catalog import ComponentError
            from component_texts import error_text
            error = error_text(self.lang, exc) if isinstance(exc, ComponentError) else str(exc)
            if load_sizes and catalog is None:
                try:
                    self._package_sizes_ready.emit(error)
                except RuntimeError:
                    pass
            if managed:
                packages = []  # No verified download choices, but keep local models below.
            elif refresh:
                try:
                    packages = translater.argos_package_catalog(refresh=False)
                except Exception:
                    pass
        if managed:
            try:
                from component_argos import with_local_directions
                from translater import argos_installed_direct_pairs_fast
                packages = with_local_directions(packages, argos_installed_direct_pairs_fast())
            except (ImportError, OSError, ValueError) as exc:
                error = error or str(exc)
        try:
            self._argos_result_ready.emit(str(error), packages)
        except RuntimeError:
            pass

    @QtCore.pyqtSlot(str, object)
    def _on_argos_catalog_ready(self, error, packages=None):
        self._argos_catalog_request_active = False
        pending = self._argos_refresh_pending
        self._argos_refresh_pending = None
        if pending is not None:
            self._start_argos_catalog_refresh(pending)
            return
        if packages is not None:
            self._argos_catalog = list(packages)
        self._argos_catalog_loading = False
        self._argos_catalog_error = str(error or "")
        if self.argos_table is not None:
            self._refresh_engine_table(self.argos_table)
            self._focus_requested_argos_pair()

    def _selected_codes(self, table):
        codes = []
        for row in range(table.rowCount()):
            item = table.item(row, 0)
            if item is None or item.data(Qt.UserRole + 1):
                continue
            if not (item.flags() & Qt.ItemIsEnabled):
                continue
            if item.checkState() == Qt.Checked:
                codes.append(item.data(Qt.UserRole))
        for code in sorted(getattr(table, "_pending_package_codes", set())):
            if code and code not in codes:
                codes.append(code)
        return codes

    def _highlighted_codes(self, table):
        rows = sorted({index.row() for index in table.selectionModel().selectedRows()})
        codes = []
        for row in rows:
            item = table.item(row, 0)
            code = item.data(Qt.UserRole) if item is not None else ""
            if code:
                codes.append(code)
        return codes

    def _show_no_selection(self):
        QMessageBox.information(
            self,
            settings_text(self.lang, "ocr_language_packs"),
            language_manager_text(self.lang, "no_selection"),
        )

    def _open_windows_settings(self):
        try:
            if sys.platform == "win32":
                os.startfile("ms-settings:regionlanguage")
        except Exception as exc:
            QMessageBox.warning(self, "Windows OCR", str(exc))

    def _schedule_owner_refresh(self, in_progress_attr, delay=750):
        timer = QtCore.QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: self._refresh_after_owner_install(in_progress_attr))
        timer.timeout.connect(timer.deleteLater)
        timer.start(delay)

    def _refresh_after_owner_install(self, in_progress_attr):
        if sip.isdeleted(self) or sip.isdeleted(self.owner):
            return
        if bool(getattr(self.owner, in_progress_attr, False)):
            self._schedule_owner_refresh(in_progress_attr)
            return
        self._invalidate_update_checks()
        self._windows_tags_cache = None
        self._windows_capabilities_cache = None
        self._windows_ready_codes_cache = None
        self._easyocr_status_cache = None
        self._rapidocr_status_cache = None
        refresh = getattr(self.owner, '_refresh_ready_engine_choices', None)
        if callable(refresh):
            refresh()
        self.refresh_all()
        self._start_runtime_probe()

    def _remove_engine(self, remove_method, in_progress_attr):
        """Run the owner's removal, then show the result on this page.

        The confirmation, the deletion and the engine-selector fallback all live
        in SettingsWindow already; this only routes to them and refreshes.
        """
        if self._packages_busy():
            self._restore_task_progress()
            return
        remover = getattr(self.owner, remove_method, None)
        if remover is None:
            return
        remover()
        self._schedule_owner_refresh(in_progress_attr, 400)

    def _remove_tesseract_engine(self):
        self._remove_engine("remove_tesseract_engine", "_tesseract_install_in_progress")

    def _remove_easyocr_engine(self):
        self._remove_engine("remove_easyocr_engine", "_easyocr_install_in_progress")

    def _remove_rapidocr_engine(self):
        self._remove_engine("remove_rapidocr_engine", "_rapidocr_install_in_progress")

    def _remove_hymt_engine(self):
        self._remove_engine("remove_hymt_engine", "_hymt_install_in_progress")

    def _install_hymt_engine(self):
        if self.owner._hymt_installed():
            QMessageBox.information(
                self,
                HYMT_ENGINE_DISPLAY,
                language_manager_text(self.lang, "already", engine=HYMT_ENGINE_DISPLAY),
            )
            return
        self.owner.start_hymt_install(progress_owner=self)
        self._schedule_owner_refresh('_hymt_install_in_progress')

    def _install_tesseract_engine(self):
        if self.owner._find_available_tesseract_exe():
            QMessageBox.information(
                self,
                "Tesseract",
                language_manager_text(self.lang, "already", engine="Tesseract"),
            )
            return
        self.owner.start_tesseract_install(progress_owner=self)
        self._schedule_owner_refresh('_tesseract_install_in_progress')

    def _install_easyocr_engine(self):
        if self._easyocr_status_cache is None:
            QMessageBox.information(
                self,
                EASYOCR_ENGINE_DISPLAY,
                language_manager_text(self.lang, "still", engine=EASYOCR_ENGINE_DISPLAY),
            )
            return
        ready, _error = self._easyocr_status_cache or (False, "")
        if ready:
            QMessageBox.information(
                self,
                EASYOCR_ENGINE_DISPLAY,
                language_manager_text(self.lang, "already", engine=EASYOCR_ENGINE_DISPLAY),
            )
            return
        self.owner.start_easyocr_install(progress_owner=self)
        self._schedule_owner_refresh('_easyocr_install_in_progress')

    def _install_rapidocr_engine(self):
        if self._rapidocr_status_cache is None:
            QMessageBox.information(
                self,
                RAPIDOCR_ENGINE_DISPLAY,
                language_manager_text(self.lang, "still", engine=RAPIDOCR_ENGINE_DISPLAY),
            )
            return
        ready, _error = self._rapidocr_status_cache or (False, "")
        if ready:
            QMessageBox.information(
                self,
                RAPIDOCR_ENGINE_DISPLAY,
                language_manager_text(self.lang, "already", engine=RAPIDOCR_ENGINE_DISPLAY),
            )
            return
        self.owner.start_rapidocr_install(progress_owner=self)
        self._schedule_owner_refresh('_rapidocr_install_in_progress')

    def _update_rapidocr_engine(self):
        self.owner.start_rapidocr_install(progress_owner=self, select_on_success=False)
        self._schedule_owner_refresh('_rapidocr_install_in_progress')

    def _update_tesseract_engine(self):
        self.owner.start_tesseract_install(progress_owner=self, select_on_success=False)
        self._schedule_owner_refresh('_tesseract_install_in_progress')

    def _update_hymt_engine(self):
        self.owner.start_hymt_install(progress_owner=self, select_on_success=False)
        self._schedule_owner_refresh('_hymt_install_in_progress')

    def _update_easyocr_engine(self):
        self.owner.start_easyocr_install(progress_owner=self, select_on_success=False)
        self._schedule_owner_refresh('_easyocr_install_in_progress')

    def _windows_ocr_capability_name(self, language_code):
        return f"Language.OCR~~~{windows_ocr_tag(language_code)}~0.0.1.0"

    @staticmethod
    def _windows_ocr_tag_from_capability(capability):
        return str(capability).split("~~~", 1)[1].rsplit("~", 1)[0].lower()

    def _wait_for_windows_ocr_capabilities(self, capabilities, attempts=12, delay=0.75, timeout=None):
        """Wait for DISM state propagation after the elevated installer exits.

        Measured behaviour: `Get-WindowsCapability` reports `Installed` on the
        very first poll once servicing returns, so this normally exits after one
        round.  The retry budget only covers a servicing stack that is still
        busy, and it reports progress so a slow machine never looks frozen.
        """
        missing = list(capabilities)
        last_error = None
        deadline = None
        if timeout is not None:
            deadline = time.monotonic() + max(0.0, float(timeout))
        attempt = 0
        while True:
            if self._cancel_requested.is_set():
                return missing
            try:
                catalog = self._windows_ocr_capability_catalog()
                last_error = None
                missing = [
                    capability
                    for capability in capabilities
                    if catalog.get(self._windows_ocr_tag_from_capability(capability), "").lower() != "installed"
                ]
                if not missing:
                    return []
            except Exception as exc:
                last_error = exc
            attempt += 1
            if deadline is not None:
                if time.monotonic() >= deadline:
                    break
            elif attempt >= max(1, int(attempts)):
                break
            self._emit_language_progress(
                language_manager_text(self.lang, "win_registering"),
                100,
                False,
            )
            time.sleep(max(0.0, float(delay)))
        if last_error is not None:
            raise RuntimeError(str(last_error))
        return missing

    def _wait_for_windows_ocr_engines(self, codes, timeout=90.0, delay=2.0):
        """Wait until WinRT can actually build a recognizer for the new languages.

        `OcrEngine.AvailableRecognizerLanguages` does refresh inside a running
        process, but not necessarily in the same instant the capability flips to
        `Installed`.  Probing once turned successful installs into errors, so
        poll instead and return whatever is still unusable when time runs out.
        """
        pending = [str(code) for code in codes]
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            try:
                import ocr

                # The engine objects are cached per language tag; drop them so a
                # freshly installed language is not masked by an earlier miss.
                ocr._UNIVERSAL_OCR_ENGINE = None
                ocr._OCR_ENGINE_CACHE.clear()
                available_by_tag = {
                    str(tag).lower(): str(tag)
                    for tag in ocr._get_available_windows_ocr_language_tags()
                    if str(tag).strip()
                }
                still_pending = []
                for code in pending:
                    actual_tag = ocr._match_available_windows_ocr_tag(
                        windows_ocr_tag(code),
                        available_by_tag,
                    )
                    if not actual_tag or ocr._get_windows_ocr_engine(actual_tag) is None:
                        still_pending.append(code)
                pending = still_pending
            except Exception:
                logger.exception("Could not probe Windows OCR recognizer availability")
            if not pending or self._cancel_requested.is_set():
                return pending
            if time.monotonic() >= deadline:
                return pending
            self._emit_language_progress(
                language_manager_text(self.lang, "win_registering"),
                100,
                False,
            )
            time.sleep(max(0.0, float(delay)))

    def _wait_for_windows_ocr_removal(self, capabilities, attempts=12, delay=0.75):
        remaining = list(capabilities)
        last_error = None
        for attempt in range(max(1, int(attempts))):
            if self._cancel_requested.is_set():
                return remaining
            try:
                catalog = self._windows_ocr_capability_catalog()
                remaining = [
                    capability
                    for capability in capabilities
                    if catalog.get(
                        self._windows_ocr_tag_from_capability(capability),
                        "",
                    ).lower() == "installed"
                ]
                if not remaining:
                    return []
            except Exception as exc:
                last_error = exc
            if attempt + 1 < attempts:
                time.sleep(max(0.0, float(delay)))
        if last_error is not None:
            raise RuntimeError(str(last_error))
        return remaining

    def _install_selected_windows(self):
        codes = self._selected_codes(self.windows_table)
        if not codes:
            self._show_no_selection()
            return
        msg = QMessageBox(self)
        msg.setWindowTitle("Windows OCR")
        msg.setText(
            language_manager_text(self.lang, "win_confirm")
            + "\n\n"
            + language_manager_text(self.lang, "win_background_info")
        )
        msg.setIcon(QMessageBox.Question)
        yes_btn = msg.addButton(settings_text(self.lang, "install"), QMessageBox.YesRole)
        msg.addButton(settings_text(self.lang, "cancel"), QMessageBox.NoRole)
        msg.exec_()
        if msg.clickedButton() != yes_btn:
            return
        self._run_language_task("Windows OCR", codes, self._install_windows_ocr_worker)

    def _install_selected_tesseract(self):
        tess_cmd = self.owner._find_available_tesseract_exe()
        if not tess_cmd:
            self._install_tesseract_engine()
            return
        codes = self._selected_codes(self.tesseract_table)
        if not codes:
            self._show_no_selection()
            return
        self._run_language_task("Tesseract", codes, self._install_tesseract_worker)

    def _install_selected_easyocr(self):
        if self._easyocr_status_cache is None:
            QMessageBox.information(
                self,
                EASYOCR_ENGINE_DISPLAY,
                language_manager_text(self.lang, "still", engine=EASYOCR_ENGINE_DISPLAY),
            )
            return
        ready, error = self._easyocr_status_cache
        if not ready:
            msg = QMessageBox(self)
            msg.setWindowTitle("EasyOCR")
            msg.setText(language_manager_text(self.lang, "easy_prompt"))
            if error:
                msg.setDetailedText(str(error))
            msg.setIcon(QMessageBox.Question)
            yes_btn = msg.addButton(settings_text(self.lang, "install"), QMessageBox.YesRole)
            msg.addButton(settings_text(self.lang, "cancel"), QMessageBox.NoRole)
            msg.exec_()
            if msg.clickedButton() == yes_btn:
                self._install_easyocr_engine()
            return
        codes = self._selected_codes(self.easyocr_table)
        if not codes:
            self._show_no_selection()
            return
        self._run_language_task("EasyOCR", codes, self._install_easyocr_worker)

    def _install_selected_argos(self):
        if getattr(self.argos_table, '_package_download_unavailable', False):
            return
        codes = self._selected_codes(self.argos_table)
        if not codes:
            self._show_no_selection()
            return
        self._run_language_task(
            "Argos",
            codes,
            self._install_argos_worker,
            success_message=language_manager_text(self.lang, "argos_installed"),
        )

    def _highlighted_installed_codes(self, table):
        rows = sorted({index.row() for index in table.selectionModel().selectedRows()})
        codes = []
        for row in rows:
            item = table.item(row, 0)
            if item is None or not item.data(Qt.UserRole + 1):
                continue
            code = item.data(Qt.UserRole)
            if code:
                codes.append(str(code))
        return codes

    def _confirm_package_removal(self, engine, codes):
        if not codes:
            QMessageBox.information(
                self,
                engine,
                language_manager_text(self.lang, "highlight"),
            )
            return False
        labels = ", ".join(code.upper() for code in codes)
        msg = QMessageBox(self)
        msg.setWindowTitle(engine)
        msg.setText(
            language_manager_text(
                self.lang,
                "remove_packages_confirm",
                engine=engine,
                packages=labels,
            )
        )
        if engine == EASYOCR_ENGINE_DISPLAY:
            affected = self._easyocr_removal_languages(codes)
            if set(affected) - set(codes):
                msg.setInformativeText(language_manager_text(
                    self.lang, "easy_shared_removal", packages=", ".join(code.upper() for code in affected),
                ))
        msg.setIcon(QMessageBox.Warning)
        remove_btn = msg.addButton(settings_text(self.lang, "remove"), QMessageBox.DestructiveRole)
        msg.addButton(settings_text(self.lang, "cancel"), QMessageBox.RejectRole)
        msg.exec_()
        return msg.clickedButton() == remove_btn

    def _easyocr_removal_languages(self, codes):
        groups = {group for code in codes for group in self._easyocr_model_groups_for_language(code)}
        return [
            language.code for language in APP_LANGUAGES
            if groups.intersection(self._easyocr_model_groups_for_language(language.code))
            and self._easyocr_language_installed(language.code)
        ]

    def _remove_selected_windows(self):
        codes = self._highlighted_installed_codes(self.windows_table)
        if not self._confirm_package_removal("Windows OCR", codes):
            return
        self._run_language_task(
            "Windows OCR",
            codes,
            self._remove_windows_ocr_worker,
            success_message=language_manager_text(
                self.lang, "packages_removed", engine="Windows OCR"
            ),
            failure_key="remove_failed",
        )

    def _remove_selected_tesseract(self):
        codes = self._highlighted_installed_codes(self.tesseract_table)
        if not self._confirm_package_removal("Tesseract", codes):
            return
        self._run_language_task(
            "Tesseract",
            codes,
            self._remove_tesseract_worker,
            success_message=language_manager_text(
                self.lang, "packages_removed", engine="Tesseract"
            ),
            failure_key="remove_failed",
        )

    def _remove_selected_easyocr(self):
        codes = self._highlighted_installed_codes(self.easyocr_table)
        if not self._confirm_package_removal(EASYOCR_ENGINE_DISPLAY, codes):
            return
        self._run_language_task(
            EASYOCR_ENGINE_DISPLAY,
            codes,
            self._remove_easyocr_worker,
            success_message=language_manager_text(
                self.lang, "packages_removed", engine=EASYOCR_ENGINE_DISPLAY
            ),
            failure_key="remove_failed",
        )

    def _remove_selected_argos(self):
        highlighted = self._highlighted_codes(self.argos_table)
        installed = {
            f"{package.get('source_code')}->{package.get('target_code')}"
            for package in self._argos_catalog
            if package.get("installed")
        }
        codes = [code for code in highlighted if code in installed]
        if not codes:
            QMessageBox.information(
                self,
                "Argos",
                language_manager_text(self.lang, "highlight"),
            )
            return
        labels = ", ".join(code.replace("->", "→").upper() for code in codes)
        msg = QMessageBox(self)
        msg.setWindowTitle("Argos")
        msg.setText(language_manager_text(self.lang, "remove_confirm", packages=labels))
        msg.setIcon(QMessageBox.Question)
        remove_btn = msg.addButton(settings_text(self.lang, "remove"), QMessageBox.DestructiveRole)
        msg.addButton(settings_text(self.lang, "cancel"), QMessageBox.RejectRole)
        msg.exec_()
        if msg.clickedButton() != remove_btn:
            return
        self._run_language_task(
            "Argos",
            codes,
            self._remove_argos_worker,
            success_message=language_manager_text(self.lang, "removed"),
            failure_key="remove_failed",
        )

    def _is_process_elevated(self):
        if sys.platform != "win32":
            return False
        try:
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    def _run_powershell_script(self, script_path, elevated=False):
        create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if elevated and not self._is_process_elevated():
            escaped = script_path.replace("'", "''")
            command = (
                "$p = Start-Process -FilePath powershell.exe "
                "-Verb RunAs -Wait -PassThru "
                f"-ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File','{escaped}'); "
                "if ($null -eq $p) { exit 1223 } else { exit $p.ExitCode }"
            )
            return subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=create_no_window,
                timeout=None,
            )
        return subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=create_no_window,
            timeout=None,
        )

    def _run_language_task(
        self,
        title,
        codes,
        worker_func,
        success_message="",
        failure_key="install_failed",
    ):
        if self._packages_busy():
            # A second servicing/download operation must never be queued behind
            # the user's back. Bring the existing work back instead; checkbox
            # selections in every table remain untouched for a later click.
            self._restore_task_progress()
            return
        self._install_in_progress = True
        self._active_language_task_title = str(title or "")
        self._set_package_actions_busy(True)
        self._task_success_message = str(success_message or "")
        self._task_failure_key = str(failure_key or "install_failed")
        self._cancel_requested.clear()
        self.progress_dialog = TesseractInstallProgressDialog(
            self,
            title=title,
            in_progress_attr="_install_in_progress",
            cancel_callback=self._request_install_cancel,
        )
        self.progress_dialog.setCancelButtonText(settings_text(self.lang, "cancel"))
        self.progress_dialog.setBackgroundButtonText(
            language_manager_text(self.lang, "continue_background")
        )
        self.progress_dialog.setLabelText(language_manager_text(self.lang, "preparing"))
        self.progress_dialog.setRange(0, 0)
        self.progress_dialog.backgrounded.connect(
            lambda text, name=title: self._on_task_backgrounded(name, text)
        )
        self._clear_task_status()
        self._show_task_status(
            f"{title}: {language_manager_text(self.lang, 'preparing')}",
            kind="running",
        )
        self.progress_dialog.show()
        self.progress_dialog.center_on_owner()
        self.progress_dialog.bring_to_front()
        try:
            threading.Thread(target=worker_func, args=(codes,), daemon=True).start()
        except Exception as error:
            self._on_language_task_finished(str(title), str(error))

    def _packages_busy(self):
        return self._install_in_progress or _package_mutation_busy(self.owner)

    def _engine_task(self):
        for engine, attr in (('tesseract', 'progress'), ('rapidocr', 'rapidocr_progress'),
                             ('easyocr', 'easyocr_progress'), ('hymt', 'hymt_progress')):
            if getattr(self.owner, '_' + engine + '_install_in_progress', False):
                return engine, getattr(self.owner, attr, None)
        app_owner = self._owner_app()
        if (getattr(app_owner, '_main_translation_running', False)
                and getattr(app_owner, '_argos_install_required', False)):
            return 'argos', getattr(app_owner, '_argos_progress', None)
        return None, None

    def _cancel_active_task(self):
        engine, progress = self._engine_task()
        if engine == 'argos':
            if not getattr(self._owner_app(), '_argos_cancel_enabled', False):
                return
            self._owner_app()._request_argos_install_cancel()
        elif engine is not None:
            getattr(self.owner, '_request_' + engine + '_install_cancel')()
        elif self._install_in_progress:
            self._request_install_cancel()
        if self._packages_busy():
            self.task_cancel_button.setEnabled(False)
            self.task_cancel_button.setText(language_manager_text(self.lang, 'canceling'))

    def _show_engine_task_status(self, engine, text, percent=None, kind='running'):
        """Report owner's bundle job in the same persistent footer as packs."""
        busy = self._packages_busy()
        if busy != getattr(self, '_package_actions_busy', False):
            self._set_package_actions_busy(busy)
            self._refresh_activation()
        self._show_task_status(f'{engine}: {text}', percent, kind)

    def _set_package_actions_busy(self, busy):
        """Allow one package mutation at a time without discarding selections."""
        busy = bool(busy)
        self._package_actions_busy = busy
        help_text = language_manager_text(self.lang, "task_busy_help")
        buttons = [
            button
            for button in self.findChildren(QPushButton)
            if button.objectName() in {
                "languagePackageAction",
                "languagePackageEngineRemove",
            }
        ]
        refresh = getattr(self, "refresh_btn", None)
        if refresh is not None:
            buttons.append(refresh)
        tables = [self.windows_table, self.tesseract_table, self.easyocr_table,
                  self.rapidocr_table, self.hymt_table, self.argos_table]
        for table in tables:
            if table is None:
                continue
            buttons.extend(getattr(table, '_package_engine_actions', ()))
            remove = getattr(table, '_package_remove_engine_button', None)
            if remove is not None:
                buttons.append(remove)
        for button in buttons:
            if busy:
                if button.property("packageBusyWasEnabled") is None:
                    button.setProperty("packageBusyWasEnabled", bool(button.isEnabled()))
                    button.setProperty("packageBusyOldToolTip", button.toolTip())
                button.setEnabled(False)
                button.setToolTip(tooltip_text(help_text))
            else:
                was_enabled = button.property("packageBusyWasEnabled")
                if was_enabled is not None:
                    button.setEnabled(bool(was_enabled))
                    button.setToolTip(str(button.property("packageBusyOldToolTip") or ""))
                    button.setProperty("packageBusyWasEnabled", None)
                    button.setProperty("packageBusyOldToolTip", None)
        if not busy:
            for table in tables:
                if table is not None:
                    self._sync_package_selection(table)

    def reject(self):
        # Closing the package manager must not terminate an active Windows
        # servicing task. Keep the dialog object alive and let the user work
        # in the main window while the background worker finishes.
        if self._packages_busy():
            _engine, engine_progress = self._engine_task()
            progress = engine_progress or self.progress_dialog
            if progress is not None:
                progress._continue_in_background()
            self.hide()
            return
        super().reject()

    def accept(self):
        # The visible Back button calls accept(), while the title-bar close
        # button calls reject(). Both routes must mean the same thing during a
        # long Windows servicing operation: keep it running in the background.
        if self._packages_busy():
            _engine, engine_progress = self._engine_task()
            progress = engine_progress or self.progress_dialog
            if progress is not None:
                progress._continue_in_background()
            self.hide()
            return
        super().accept()

    def _request_install_cancel(self):
        if self._cancel_requested.is_set():
            return
        self._cancel_requested.set()
        marker = str(self._windows_ocr_cancel_marker or "")
        if marker:
            try:
                Path(marker).touch(exist_ok=True)
            except Exception:
                pass
        if self.progress_dialog is not None:
            self.progress_dialog.setLabelText(
                language_manager_text(self.lang, "win_cancel_pending")
            )
            self.progress_dialog.setRange(0, 0)
            self.progress_dialog.setCancellationPending(
                language_manager_text(self.lang, "canceling")
            )

    def _emit_language_progress(self, text, percent=0, determinate=True):
        QMetaObject.invokeMethod(
            self,
            "_on_language_progress",
            Qt.QueuedConnection,
            QtCore.Q_ARG(str, str(text)),
            QtCore.Q_ARG(int, int(max(0, min(100, percent)))),
            QtCore.Q_ARG(bool, bool(determinate)),
        )

    @QtCore.pyqtSlot(str, int, bool)
    def _on_language_progress(self, text, percent, determinate):
        if self.progress_dialog is None:
            return
        self.progress_dialog.setLabelText(text)
        if determinate:
            self.progress_dialog.setRange(0, 100)
            self.progress_dialog.setValue(percent)
        else:
            self.progress_dialog.setRange(0, 0)
        if getattr(self.progress_dialog, "_user_minimized", False):
            # Sent to the background: the window stays away, and this line in
            # the package manager carries the same information instead.
            self._show_task_status(text, percent if determinate else None)
        else:
            self._publish_owner_task_status(
                text,
                percent if determinate else None,
                kind="running",
            )
            self.progress_dialog.bring_to_front()

    def _on_task_backgrounded(self, engine, text):
        self._show_task_status(f"{engine}: {text}", kind="running")
        if getattr(self, "task_show_button", None) is not None:
            self.task_show_button.show()

    def _restore_task_progress(self):
        _engine, engine_progress = self._engine_task()
        dialog = engine_progress or self.progress_dialog
        if dialog is None or not self._packages_busy():
            return
        if getattr(self, "task_show_button", None) is not None:
            self.task_show_button.hide()
        dialog.restore_from_background()

    def _publish_owner_task_status(self, text, percent=None, kind="running"):
        publish = getattr(self.owner, "set_language_package_task_status", None)
        if callable(publish):
            publish(text, percent=percent, kind=kind)

    def _show_task_status(self, text, percent=None, kind="running"):
        """One line at the bottom of the package manager, no window involved."""
        label = getattr(self, "task_status_label", None)
        if label is None:
            return
        # The dialog's message is written over several lines. Windows exposes
        # several unrelated percentages, so its compact line names the current
        # component instead of making that number look like whole-job progress.
        parts = [piece.strip() for piece in str(text or "").splitlines() if piece.strip()]
        if self._active_language_task_title == "Windows OCR" and kind == "running":
            summary = parts[0] if parts else language_manager_text(self.lang, "task_installing_short")
            if percent is not None:
                component = language_manager_text(
                    self.lang, "win_component_short", percent=int(percent)
                )
                summary = f"{summary} · {component}"
        else:
            summary = " · ".join(parts[:2])
            if percent is not None:
                summary = f"{summary} · {int(percent)}%" if summary else f"{int(percent)}%"
        colors = {
            "running": "#c5b3e9" if self._is_dark_theme() else "#5f4a88",
            "done": "#8fd39b" if self._is_dark_theme() else "#2f7d43",
            "failed": "#e0879a" if self._is_dark_theme() else "#b03a52",
        }
        set_widget_stylesheet(label,
            f"color: {colors.get(kind, colors['running'])}; font-size: 12px; font-weight: 600;"
        )
        # Paint to the current available width. A guessed minimum of 320px
        # pushed the progress/connection/close buttons outside a fixed window.
        label.setText(summary)
        full_detail = str(text or summary).strip()
        if kind == "running":
            full_detail = f"{full_detail}\n\n{language_manager_text(self.lang, 'task_busy_help')}"
        label.setToolTip(tooltip_text(full_detail))
        label.setVisible(bool(summary))
        running = kind == 'running' and self._packages_busy()
        self.task_progress.setVisible(running)
        self.task_cancel_button.setVisible(running)
        if running:
            self.task_progress.setRange(0, 0 if percent is None else 100)
            if percent is not None:
                self.task_progress.setValue(int(percent))
            self.task_progress.setToolTip(tooltip_text(full_detail))
            engine, _progress = self._engine_task()
            event_owner = self._owner_app() if engine == 'argos' else self.owner
            event = (getattr(event_owner, '_' + engine + '_cancel_requested', None)
                     if engine else self._cancel_requested)
            canceling = bool(event is not None and event.is_set())
            cancellable = engine != 'argos' or getattr(event_owner, '_argos_cancel_enabled', False)
            self.task_cancel_button.setEnabled(not canceling and cancellable)
            self.task_cancel_button.setText(language_manager_text(self.lang, 'canceling') if canceling
                                            else settings_text(self.lang, 'cancel'))
            self.task_show_button.show()
        else:
            self.task_show_button.hide()
        self._publish_owner_task_status(summary, percent=percent, kind=kind)

    def _clear_task_status(self):
        label = getattr(self, "task_status_label", None)
        if label is not None:
            label.clear()
            label.hide()
        button = getattr(self, "task_show_button", None)
        if button is not None:
            button.hide()
        self.task_progress.hide()
        self.task_cancel_button.hide()

    def _finish_language_task(self, engine, error="", canceled=False):
        if not error:
            self._last_task_error_details = ""
        QMetaObject.invokeMethod(
            self,
            "_on_language_task_finished",
            Qt.QueuedConnection,
            QtCore.Q_ARG(str, str(engine)),
            QtCore.Q_ARG(str, str(error)),
            QtCore.Q_ARG(bool, bool(canceled)),
        )

    @QtCore.pyqtSlot(str, str, bool)
    def _on_language_task_finished(self, engine, error, canceled=False):
        refresh = getattr(self.owner, '_refresh_ready_engine_choices', None)
        if callable(refresh):
            refresh()
        self._install_in_progress = False
        self._set_package_actions_busy(False)
        self._invalidate_update_checks()
        self._active_language_task_title = ""
        # Whoever sent the work to the background asked not to be interrupted by
        # it, and that has to hold for the result too — it is reported on the
        # status line instead of in a window.
        backgrounded = bool(getattr(self.progress_dialog, "_user_minimized", False))
        if self.progress_dialog is not None:
            self.progress_dialog.hide()
            self.progress_dialog = None
        if getattr(self, "task_show_button", None) is not None:
            self.task_show_button.hide()
        self._windows_tags_cache = None
        self._windows_capabilities_cache = None
        self._windows_ready_codes_cache = None
        self._easyocr_status_cache = None
        self._rapidocr_status_cache = None
        self.refresh_all()
        self._start_runtime_probe()
        if engine == "Argos":
            self._start_argos_catalog_refresh(False)
        if not self.isVisible() and not backgrounded:
            self.show()
            self.raise_()
            self.activateWindow()
        if canceled:
            self._task_success_message = ""
            self._task_failure_key = "install_failed"
            message = language_manager_text(self.lang, "canceled")
            if backgrounded:
                self._show_task_status(f"{engine}: {message}", kind="running")
                self._publish_owner_task_status(f"{engine}: {message}", kind="idle")
                return
            self._publish_owner_task_status(f"{engine}: {message}", kind="idle")
            QMessageBox.information(self, engine, message)
            return
        if error:
            self._task_success_message = ""
            if backgrounded:
                details = str(self._last_task_error_details or "").strip()
                self._show_task_status(f"{engine}: {error}", kind="failed")
                if details:
                    self.task_status_label.setToolTip(tooltip_text(details))
                self._task_failure_key = "install_failed"
                self._last_task_error_details = ""
                return
            self._publish_owner_task_status(f"{engine}: {error}", kind="failed")
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle(engine)
            box.setText(language_manager_text(self.lang, self._task_failure_key) + error)
            # What Windows actually said, behind Details. Without it a failure
            # is a dead end for the user and for anyone reading a bug report.
            details = str(self._last_task_error_details or "").strip()
            if details:
                box.setDetailedText(details)
            box.exec_()
            self._task_failure_key = "install_failed"
            self._last_task_error_details = ""
            return
        message = self._task_success_message or language_manager_text(self.lang, "ready")
        if backgrounded:
            self._show_task_status(f"{engine}: {message}", kind="done")
        else:
            self._publish_owner_task_status(f"{engine}: {message}", 100, kind="done")
            QMessageBox.information(self, engine, message)
        self._task_success_message = ""
        self._task_failure_key = "install_failed"

    def _install_tesseract_worker(self, codes):
        try:
            if managed_install_supported():
                self._change_managed_tesseract_languages(codes)
                self._finish_language_task('Tesseract')
                return
            import ocr
            tess_cmd = self.owner._find_available_tesseract_exe()
            tess_codes = []
            for code in codes:
                tess_code = tesseract_language_code(code)
                if tess_code not in tess_codes:
                    tess_codes.append(tess_code)
            self._emit_language_progress(language_manager_text(self.lang, "tess_down"), 0, False)
            ocr._prepare_tesseract_data(
                tess_cmd,
                "+".join(tess_codes),
                status_callback=lambda text: self._emit_language_progress(text, 0, False),
                cancel_check=lambda: self._cancel_requested.is_set(),
                raise_on_error=True,
            )
            if self._cancel_requested.is_set():
                self._finish_language_task("Tesseract", canceled=True)
                return
            _tess_cmd, data_dirs = self._tesseract_data_dirs()
            missing = [
                f"{code}.traineddata"
                for code in tess_codes
                if not self._tesseract_language_installed(code, data_dirs)
            ]
            if missing:
                raise RuntimeError("Downloaded packages were not found: " + ", ".join(missing))
            self._finish_language_task("Tesseract")
        except Exception as exc:
            if self._cancel_requested.is_set():
                self._finish_language_task("Tesseract", canceled=True)
            else:
                self._finish_language_task("Tesseract", str(exc))

    def _change_managed_tesseract_languages(self, codes, remove=False):
        from component_runtime import install_tesseract
        from component_download import ComponentDownloader
        from component_catalog import ComponentError
        from component_texts import error_text
        tess_codes = [tesseract_language_code(code) for code in codes]
        _command, data_dirs = self._tesseract_data_dirs()

        def check_cancel():
            if self._cancel_requested.is_set():
                raise UpdateCancelledError('Tesseract language operation canceled')

        try:
            install_tesseract(
                ComponentDownloader(check_cancel, lambda url, done, total: self._emit_language_progress(
                    language_manager_text(self.lang, 'tess_down'), int(90 * done / total), True)),
                languages=() if remove else tess_codes,
                remove_languages=tess_codes if remove else (), legacy_data_dirs=data_dirs,
                check_cancel=check_cancel,
                progress=lambda index, total: self._emit_language_progress(
                    engine_text(self.lang, 'preparing', engine='Tesseract'), int(90 * index / total), True))
        except ComponentError as error:
            raise RuntimeError(error_text(self.lang, error)) from error
        self.owner._reset_tesseract_runtime_cache()

    @staticmethod
    def _powershell_literal(value):
        return "'" + str(value).replace("'", "''") + "'"

    def _windows_ocr_installer_script(
        self,
        codes,
        capabilities,
        repair_codes,
        status_path,
        cancel_path,
        result_path,
        output_dir,
    ):
        """Build an elevated Windows capability installer with observable phases."""
        ps = self._powershell_literal
        entries = ",\n".join(
            "    [pscustomobject]@{ Code = %s; BasicCapability = %s; Capability = %s; ForceRepair = %s }"
            % (
                ps(code),
                ps(f"Language.Basic~~~{windows_ocr_tag(code)}~0.0.1.0"),
                ps(capability),
                "$true" if code in set(repair_codes or []) else "$false",
            )
            for code, capability in zip(codes, capabilities)
        )
        return rf"""$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$StatusPath = {ps(status_path)}
$CancelPath = {ps(cancel_path)}
$ResultPath = {ps(result_path)}
$OutputDir = {ps(output_dir)}
$Packages = @(
{entries}
)
$process = $null
$InitiallyInstalled = @{{}}
$StartedAt = [DateTime]::UtcNow
$Script:DownloadPercent = -1
$Script:QuietSeconds = 0
$Script:RestartRequired = $false
$CbsLogPath = Join-Path $env:windir 'Logs\CBS\CBS.log'

function Read-CbsDownloadProgress {{
    # CBS writes "DownloadProgress: [ 49 / 100 ]" every couple of seconds while
    # Windows Update pulls the payload. That is the one signal that says the
    # install is alive when dism.exe has been showing the same number for
    # minutes. Reading it needs administrator rights, which this script has.
    param([long]$LastLength)
    $result = [pscustomobject]@{{ Length = $LastLength; Percent = $Script:DownloadPercent }}
    try {{
        $info = Get-Item -LiteralPath $CbsLogPath -Force -ErrorAction Stop
    }} catch {{
        return $result
    }}
    $result.Length = $info.Length
    if ($info.Length -le $LastLength) {{ return $result }}
    try {{
        $stream = [System.IO.File]::Open(
            $CbsLogPath,
            [System.IO.FileMode]::Open,
            [System.IO.FileAccess]::Read,
            [System.IO.FileShare]::ReadWrite
        )
    }} catch {{
        return $result
    }}
    try {{
        $window = [Math]::Min(65536, $info.Length)
        $null = $stream.Seek(-$window, [System.IO.SeekOrigin]::End)
        $buffer = New-Object byte[] $window
        $read = $stream.Read($buffer, 0, $window)
        $tail = [System.Text.Encoding]::UTF8.GetString($buffer, 0, $read)
    }} finally {{
        $stream.Dispose()
    }}
    $matches = [regex]::Matches($tail, 'DownloadProgress:\s*\[\s*(\d+)\s*/\s*100\s*\]')
    if ($matches.Count -gt 0) {{
        $result.Percent = [int]$matches[$matches.Count - 1].Groups[1].Value
    }}
    return $result
}}

function Write-OcrStatus([string]$Phase, [int]$Percent, [int]$Current, [int]$Total, [string]$Code, [string]$Message) {{
    $payload = @{{
        phase = $Phase
        percent = [Math]::Max(0, [Math]::Min(100, $Percent))
        current = $Current
        total = $Total
        code = $Code
        message = $Message
        elapsed = [int]([DateTime]::UtcNow - $StartedAt).TotalSeconds
        # What Windows is doing underneath dism.exe. Its console percentage can
        # sit on one number for many minutes while the payload downloads, so
        # these say whether anything is still moving.
        download = $Script:DownloadPercent
        quiet = $Script:QuietSeconds
        restart = $Script:RestartRequired
    }} | ConvertTo-Json -Compress
    $statusTemp = "$StatusPath.$PID.$([Guid]::NewGuid().ToString('N')).tmp"
    try {{
        [System.IO.File]::WriteAllText(
            $statusTemp,
            [string]$payload,
            [System.Text.UTF8Encoding]::new($false)
        )
        $moved = $false
        for ($attempt = 0; $attempt -lt 10; $attempt++) {{
            try {{
                Move-Item -LiteralPath $statusTemp -Destination $StatusPath -Force -ErrorAction Stop
                $moved = $true
                break
            }} catch {{
                Start-Sleep -Milliseconds 30
            }}
        }}
        if (-not $moved) {{ throw 'Could not publish Windows OCR status.' }}
    }} finally {{
        if (Test-Path -LiteralPath $statusTemp) {{
            Remove-Item -LiteralPath $statusTemp -Force -ErrorAction SilentlyContinue
        }}
    }}
}}

function Test-OcrCancel {{
    return (Test-Path -LiteralPath $CancelPath)
}}

function Install-OcrCapability {{
    param(
        [string]$Name,
        [string]$Phase,
        [int]$Index,
        [int]$Current,
        [int]$Total,
        [string]$Code,
        [int]$Slot,
        [int]$SlotCount,
        [int]$StepIndex
    )
    # Add-WindowsCapability is a blocking call that reports no progress at all.
    # A Feature on Demand that still has to be downloaded from Windows Update
    # can take eight minutes or more, so driving dism.exe directly and reading
    # its percentage is the only way to show the user real progress and to keep
    # Cancel responsive while the work runs.
    $stdoutPath = Join-Path $OutputDir ("add_" + $StepIndex + ".out")
    $stderrPath = Join-Path $OutputDir ("add_" + $StepIndex + ".err")
    Remove-Item -LiteralPath $stdoutPath, $stderrPath -Force -ErrorAction SilentlyContinue
    $arguments = @('/Online', '/Add-Capability', ("/CapabilityName:" + $Name), '/NoRestart', '/English')
    $proc = Start-Process -FilePath dism.exe -ArgumentList $arguments -PassThru -WindowStyle Hidden -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
    $lastComponentPercent = -1
    # DownloadProgress values belong to the component currently being added.
    # Do not carry 100% (or another stale value) over from the previous FOD.
    $Script:DownloadPercent = -1
    $cbsLength = 0
    try {{ $cbsLength = (Get-Item -LiteralPath $CbsLogPath -Force).Length }} catch {{}}
    $tick = 0
    $lastMovement = [DateTime]::UtcNow
    while (-not $proc.HasExited) {{
        $rawPercent = 0
        if (Test-Path -LiteralPath $stdoutPath) {{
            $content = Get-Content -LiteralPath $stdoutPath -Raw -ErrorAction SilentlyContinue
            if ($null -ne $content) {{
                $found = [regex]::Matches([string]$content, '(\d+)(?:[\.,]\d+)?%')
                if ($found.Count -gt 0) {{ $rawPercent = [int]$found[$found.Count - 1].Groups[1].Value }}
            }}
        }}
        # Windows can sit on one percentage for many minutes while the payload
        # comes down. Whether CBS.log is still growing is the difference between
        # "slow" and "wedged", and it is what the dialog reports to the user.
        # Read it every ~2 s, not every tick: the loop spins four times a second
        # to keep Cancel responsive, and that log runs to tens of megabytes.
        $tick = $tick + 1
        if (($tick % 8) -eq 1) {{
            $previousDownload = $Script:DownloadPercent
            $cbs = Read-CbsDownloadProgress -LastLength $cbsLength
            # CBS repeats the exact same DownloadProgress line every two
            # seconds even when Windows Update is stuck. Log growth proves the
            # service is alive, not that the download moved; only changed
            # percentages reset the no-progress timer.
            $moved = ($rawPercent -ne $lastComponentPercent) -or ($cbs.Percent -ne $previousDownload)
            $cbsLength = $cbs.Length
            $Script:DownloadPercent = $cbs.Percent
            if ($moved) {{ $lastMovement = [DateTime]::UtcNow }}
            $Script:QuietSeconds = [int]([DateTime]::UtcNow - $lastMovement).TotalSeconds
        }} elseif ($rawPercent -ne $lastComponentPercent) {{
            $lastMovement = [DateTime]::UtcNow
            $Script:QuietSeconds = 0
        }}

        if (Test-OcrCancel) {{
            Write-OcrStatus 'cancel_pending' $rawPercent $Current $Total $Code ''
        }} else {{
            # Re-published every tick even when nothing changed, so the elapsed
            # clock keeps ticking and the install still looks alive.
            Write-OcrStatus $Phase $rawPercent $Current $Total $Code ''
            $lastComponentPercent = $rawPercent
        }}
        Start-Sleep -Milliseconds 250
        $proc.Refresh()
    }}
    $proc.WaitForExit()
    $proc.Refresh()
    $exitCode = [int]$proc.ExitCode
    # 0 = done, 3010 = done but Windows wants a restart.  Anything else is only
    # a real failure when the capability did not actually reach Installed.
    if ($exitCode -eq 3010) {{ $Script:RestartRequired = $true }}
    if ($exitCode -ne 0 -and $exitCode -ne 3010) {{
        $state = (Get-WindowsCapability -Online -Name $Name).State
        if ($state -eq 'Installed') {{ return }}
        $details = ''
        if (Test-Path -LiteralPath $stderrPath) {{ $details = Get-Content -LiteralPath $stderrPath -Raw -ErrorAction SilentlyContinue }}
        if (-not $details -and (Test-Path -LiteralPath $stdoutPath)) {{ $details = Get-Content -LiteralPath $stdoutPath -Raw -ErrorAction SilentlyContinue }}
        throw ("DISM exited with code " + $exitCode + " for " + $Name + ". " + $details)
    }}
}}

try {{
    $total = [Math]::Max(1, $Packages.Count)
    Write-OcrStatus 'starting' 0 0 $total '' ''
    for ($index = 0; $index -lt $Packages.Count; $index++) {{
        $entry = $Packages[$index]
        $current = $index + 1
        if (Test-OcrCancel) {{ throw [System.OperationCanceledException]::new('Canceled') }}

        Write-OcrStatus 'checking' 0 $current $total $entry.Code ''
        $capability = Get-WindowsCapability -Online -Name $entry.Capability
        $InitiallyInstalled[$entry.Capability] = ($capability.State -eq 'Installed')
        if ($entry.ForceRepair -and $capability.State -eq 'Installed') {{
            Write-OcrStatus 'removing' 0 $current $total $entry.Code ''
            $repairOut = Join-Path $OutputDir ("repair_remove_" + $index + ".out")
            $repairErr = Join-Path $OutputDir ("repair_remove_" + $index + ".err")
            $repairArgs = @('/Online', '/Remove-Capability', ("/CapabilityName:" + $entry.Capability), '/NoRestart', '/English')
            $process = Start-Process -FilePath dism.exe -ArgumentList $repairArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput $repairOut -RedirectStandardError $repairErr
            while (-not $process.HasExited) {{
                if (Test-OcrCancel) {{
                    Write-OcrStatus 'cancel_pending' 0 $current $total $entry.Code ''
                }}
                Start-Sleep -Milliseconds 250
                $process.Refresh()
            }}
            $process.WaitForExit()
            $process.Refresh()
            $exitCode = [int]$process.ExitCode
            if ($exitCode -ne 0) {{
                $details = ''
                if (Test-Path -LiteralPath $repairErr) {{ $details = Get-Content -LiteralPath $repairErr -Raw -ErrorAction SilentlyContinue }}
                if (-not $details -and (Test-Path -LiteralPath $repairOut)) {{ $details = Get-Content -LiteralPath $repairOut -Raw -ErrorAction SilentlyContinue }}
                throw ("DISM repair removal exited with code " + $exitCode + ". " + $details)
            }}
            if (Test-OcrCancel) {{ throw [System.OperationCanceledException]::new('Canceled') }}
            $capability = Get-WindowsCapability -Online -Name $entry.Capability
        }}
        $basic = Get-WindowsCapability -Online -Name $entry.BasicCapability -ErrorAction SilentlyContinue
        if ($null -eq $basic) {{
            throw ("Windows does not offer the required capability " + $entry.BasicCapability)
        }}
        $InitiallyInstalled[$entry.BasicCapability] = ($basic.State -eq 'Installed')
        if ($basic.State -ne 'Installed') {{
            Write-OcrStatus 'installing_basic' 0 $current $total $entry.Code ''
            Install-OcrCapability -Name $entry.BasicCapability -Phase 'installing_basic' -Index $index -Current $current -Total $total -Code $entry.Code -Slot 0 -SlotCount 2 -StepIndex ($index * 2)
            if (Test-OcrCancel) {{ throw [System.OperationCanceledException]::new('Canceled') }}
            $basic = Get-WindowsCapability -Online -Name $entry.BasicCapability
            if ($basic.State -ne 'Installed') {{
                throw ("Windows did not install " + $entry.BasicCapability + ". State: " + $basic.State)
            }}
        }}

        if ($capability.State -ne 'Installed') {{
            Write-OcrStatus 'installing' 0 $current $total $entry.Code ''
            Install-OcrCapability -Name $entry.Capability -Phase 'installing' -Index $index -Current $current -Total $total -Code $entry.Code -Slot 1 -SlotCount 2 -StepIndex (($index * 2) + 1)
            if (Test-OcrCancel) {{ throw [System.OperationCanceledException]::new('Canceled') }}
        }}

        Write-OcrStatus 'verifying' 100 $current $total $entry.Code ''
        $capability = Get-WindowsCapability -Online -Name $entry.Capability
        if ($capability.State -ne 'Installed') {{
            throw ("Windows did not install " + $entry.Capability + ". State: " + $capability.State)
        }}
    }}
    # A restart-pending install is finished as far as Windows is concerned,
    # but the OCR engine will not see the language until the machine reboots,
    # so the app has to say so rather than claim it is ready.
    $resultText = if ($Script:RestartRequired) {{ 'OK_RESTART' }} else {{ 'OK' }}
    Set-Content -LiteralPath $ResultPath -Value $resultText -Encoding UTF8 -Force
    Write-OcrStatus 'done' 100 $total $total '' ''
    exit 0
}} catch [System.OperationCanceledException] {{
    Write-OcrStatus 'rolling_back' 0 0 $Packages.Count '' ''
    foreach ($entry in $Packages) {{
        foreach ($capabilityName in @($entry.Capability, $entry.BasicCapability)) {{
            if (-not $InitiallyInstalled.ContainsKey($capabilityName)) {{ continue }}
            $wasInstalled = [bool]$InitiallyInstalled[$capabilityName]
            $currentCapability = Get-WindowsCapability -Online -Name $capabilityName -ErrorAction SilentlyContinue
            if ($null -eq $currentCapability) {{ continue }}
            if ($wasInstalled -and $currentCapability.State -ne 'Installed') {{
                $null = Add-WindowsCapability -Online -Name $capabilityName -ErrorAction SilentlyContinue
            }} elseif (-not $wasInstalled -and $currentCapability.State -eq 'Installed') {{
                $null = Remove-WindowsCapability -Online -Name $capabilityName -ErrorAction SilentlyContinue
            }}
        }}
    }}
    Set-Content -LiteralPath $ResultPath -Value 'CANCELED' -Encoding UTF8 -Force
    Write-OcrStatus 'canceled' 0 0 $Packages.Count '' 'Canceled'
    exit 2
}} catch {{
    $details = ($_ | Out-String).Trim()
    Set-Content -LiteralPath $ResultPath -Value ("ERROR`n" + $details) -Encoding UTF8 -Force
    Write-OcrStatus 'error' 0 0 $Packages.Count '' $details
    exit 1
}}
"""

    def _windows_ocr_remover_script(
        self,
        codes,
        capabilities,
        status_path,
        cancel_path,
        result_path,
        output_dir,
    ):
        """Build an elevated, observable Windows OCR capability remover."""
        ps = self._powershell_literal
        entries = ",\n".join(
            "    [pscustomobject]@{ Code = %s; Capability = %s }"
            % (ps(code), ps(capability))
            for code, capability in zip(codes, capabilities)
        )
        return rf"""$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$StatusPath = {ps(status_path)}
$CancelPath = {ps(cancel_path)}
$ResultPath = {ps(result_path)}
$OutputDir = {ps(output_dir)}
$Packages = @(
{entries}
)
$process = $null
$StartedAt = [DateTime]::UtcNow

function Write-OcrStatus([string]$Phase, [int]$Percent, [int]$Current, [int]$Total, [string]$Code, [string]$Message) {{
    $payload = @{{
        phase = $Phase
        percent = [Math]::Max(0, [Math]::Min(100, $Percent))
        current = $Current
        total = $Total
        code = $Code
        message = $Message
        elapsed = [int]([DateTime]::UtcNow - $StartedAt).TotalSeconds
    }} | ConvertTo-Json -Compress
    $statusTemp = "$StatusPath.$PID.$([Guid]::NewGuid().ToString('N')).tmp"
    try {{
        [System.IO.File]::WriteAllText(
            $statusTemp,
            [string]$payload,
            [System.Text.UTF8Encoding]::new($false)
        )
        $moved = $false
        for ($attempt = 0; $attempt -lt 10; $attempt++) {{
            try {{
                Move-Item -LiteralPath $statusTemp -Destination $StatusPath -Force -ErrorAction Stop
                $moved = $true
                break
            }} catch {{
                Start-Sleep -Milliseconds 30
            }}
        }}
        if (-not $moved) {{ throw 'Could not publish Windows OCR status.' }}
    }} finally {{
        if (Test-Path -LiteralPath $statusTemp) {{
            Remove-Item -LiteralPath $statusTemp -Force -ErrorAction SilentlyContinue
        }}
    }}
}}

function Test-OcrCancel {{ return (Test-Path -LiteralPath $CancelPath) }}

try {{
    $total = [Math]::Max(1, $Packages.Count)
    for ($index = 0; $index -lt $Packages.Count; $index++) {{
        $entry = $Packages[$index]
        $current = $index + 1
        if (Test-OcrCancel) {{ throw [System.OperationCanceledException]::new('Canceled') }}
        Write-OcrStatus 'checking' ([int](100 * $index / $total)) $current $total $entry.Code ''
        $capability = Get-WindowsCapability -Online -Name $entry.Capability
        if ($capability.State -eq 'Installed') {{
            $stdoutPath = Join-Path $OutputDir ("remove_" + $index + ".out")
            $stderrPath = Join-Path $OutputDir ("remove_" + $index + ".err")
            $arguments = @('/Online', '/Remove-Capability', ("/CapabilityName:" + $entry.Capability), '/NoRestart', '/English')
            $process = Start-Process -FilePath dism.exe -ArgumentList $arguments -PassThru -WindowStyle Hidden -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
            while (-not $process.HasExited) {{
                $rawPercent = 0
                if (Test-Path -LiteralPath $stdoutPath) {{
                    $content = Get-Content -LiteralPath $stdoutPath -Raw -ErrorAction SilentlyContinue
                    if ($null -ne $content) {{
                        $matches = [regex]::Matches([string]$content, '(\d+)(?:[\.,]\d+)?%')
                        if ($matches.Count -gt 0) {{ $rawPercent = [int]$matches[$matches.Count - 1].Groups[1].Value }}
                    }}
                }}
                if (Test-OcrCancel) {{
                    Write-OcrStatus 'cancel_pending' $rawPercent $current $total $entry.Code ''
                }} else {{
                    Write-OcrStatus 'removing' $rawPercent $current $total $entry.Code ''
                }}
                Start-Sleep -Milliseconds 250
                $process.Refresh()
            }}
            $process.WaitForExit()
            $process.Refresh()
            $exitCode = [int]$process.ExitCode
            if ($exitCode -ne 0) {{
                # Some Windows builds return a stale/non-zero transport code
                # even though DISM has already removed the capability.  The
                # capability state is authoritative; only fail if it remains.
                $afterRemoval = Get-WindowsCapability -Online -Name $entry.Capability
                if ($afterRemoval.State -ne 'Installed') {{
                    continue
                }}
                $details = ''
                if (Test-Path -LiteralPath $stderrPath) {{ $details = Get-Content -LiteralPath $stderrPath -Raw -ErrorAction SilentlyContinue }}
                if (-not $details -and (Test-Path -LiteralPath $stdoutPath)) {{ $details = Get-Content -LiteralPath $stdoutPath -Raw -ErrorAction SilentlyContinue }}
                throw ("DISM exited with code " + $exitCode + ". " + $details)
            }}
            if (Test-OcrCancel) {{ throw [System.OperationCanceledException]::new('Canceled') }}
        }}
        Write-OcrStatus 'verifying' ([int](100 * $current / $total)) $current $total $entry.Code ''
        $capability = Get-WindowsCapability -Online -Name $entry.Capability
        if ($capability.State -eq 'Installed') {{
            throw ("Windows did not remove " + $entry.Capability)
        }}
    }}
    Set-Content -LiteralPath $ResultPath -Value 'OK' -Encoding UTF8 -Force
    Write-OcrStatus 'done' 100 $total $total '' ''
    exit 0
}} catch [System.OperationCanceledException] {{
    Set-Content -LiteralPath $ResultPath -Value 'CANCELED' -Encoding UTF8 -Force
    Write-OcrStatus 'canceled' 0 0 $Packages.Count '' 'Canceled'
    exit 2
}} catch {{
    $details = ($_ | Out-String).Trim()
    Set-Content -LiteralPath $ResultPath -Value ("ERROR`n" + $details) -Encoding UTF8 -Force
    Write-OcrStatus 'error' 0 0 $Packages.Count '' $details
    exit 1
}}
"""

    @staticmethod
    def _read_windows_ocr_status(status_path):
        try:
            payload = Path(status_path).read_text(encoding="utf-8-sig").strip()
            value = json.loads(payload)
            if not isinstance(value, dict):
                return None
            value["percent"] = max(0, min(100, int(value.get("percent", 0))))
            return value
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return None

    # Windows Update routinely holds one percentage for minutes at a time, so a
    # pause only becomes worth mentioning well past that.
    WINDOWS_OCR_QUIET_WARNING_SECONDS = 300

    def _windows_ocr_detail_lines(self, status, elapsed_text):
        """The second and third lines of the installer message.

        dism.exe's own number stops moving long before anything is wrong. The
        status heartbeat says whether the elevated installer and Windows
        servicing are still responding. Only the current component's DISM
        percentage is shown in the bar; there is no invented whole-job ETA.
        """
        quiet = max(0, int(status.get("quiet", 0) or 0))
        pieces = [elapsed_text]
        download_value = status.get("download", -1)
        download = -1 if download_value is None else int(download_value)
        if 0 <= download <= 100:
            pieces.append(
                language_manager_text(self.lang, "win_download_stage", percent=download)
            )
        if quiet < self.WINDOWS_OCR_QUIET_WARNING_SECONDS:
            pieces.append(language_manager_text(self.lang, "win_activity_recent"))
        lines = [" · ".join(pieces)]
        if quiet >= self.WINDOWS_OCR_QUIET_WARNING_SECONDS:
            lines.append(
                language_manager_text(self.lang, "win_quiet", minutes=quiet // 60)
            )
        return lines

    def _windows_ocr_stage_line(self, phase, current, total):
        stages = {
            "checking": 1,
            "installing_basic": 2,
            "installing": 3,
            "verifying": 4,
        }
        stage = stages.get(str(phase))
        if stage is None:
            return ""
        return language_manager_text(
            self.lang,
            "win_stage",
            stage=stage,
            current=max(1, int(current or 1)),
            total=max(1, int(total or 1)),
        )

    def _emit_windows_ocr_status(self, status):
        phase = str(status.get("phase", ""))
        percent = int(status.get("percent", 0))
        code = str(status.get("code", ""))
        current = int(status.get("current", 0) or 0)
        total = int(status.get("total", 0) or 0)
        elapsed = max(0, int(status.get("elapsed", 0) or 0))
        elapsed_text = f"{elapsed // 60:02d}:{elapsed % 60:02d}"
        language = self._language_display_name(code) if code else code.upper()
        stage_line = self._windows_ocr_stage_line(phase, current, total)
        if phase in {"installing", "installing_basic"}:
            text = language_manager_text(
                self.lang,
                "win_installing_basic" if phase == "installing_basic" else "win_installing",
                language=language,
                current=current,
                total=total,
            )
            # The percentage now comes straight from dism.exe, so it is safe to
            # drive a real progress bar instead of an endless marquee.
            self._emit_language_progress(
                "\n".join(
                    [stage_line, text]
                    + self._windows_ocr_detail_lines(status, elapsed_text)
                    + [language_manager_text(self.lang, "win_time_unknown")]
                ),
                percent,
                True,
            )
        elif phase == "checking":
            text = language_manager_text(self.lang, "win_checking", language=language)
            self._emit_language_progress(
                f"{stage_line}\n{text}\n{elapsed_text}", percent, False
            )
        elif phase == "cancel_pending":
            self._emit_language_progress(
                f"{language_manager_text(self.lang, 'win_cancel_pending')}\n{elapsed_text}",
                percent,
                False,
            )
        elif phase == "verifying":
            text = language_manager_text(self.lang, "win_verifying", language=language)
            self._emit_language_progress(
                f"{stage_line}\n{text}\n{elapsed_text}", percent, False
            )
        elif phase == "removing":
            text = language_manager_text(
                self.lang,
                "win_removing",
                language=language,
                current=current,
                total=total,
            )
            # Also a real dism.exe percentage.
            self._emit_language_progress(f"{text}\n{elapsed_text}", percent, True)
        elif phase == "rolling_back":
            self._emit_language_progress(
                f"{language_manager_text(self.lang, 'win_rolling_back')}\n{elapsed_text}",
                percent,
                False,
            )
        elif phase == "canceled":
            self._emit_language_progress(language_manager_text(self.lang, "canceled"), 0, False)
        elif phase == "done":
            self._emit_language_progress(language_manager_text(self.lang, "win_done"), 100, True)

    @staticmethod
    def _windows_reboot_pending():
        """Whether Windows itself says a restart is owed.

        Telling someone to reboot when Windows is not asking for one sends them
        away for five minutes to fix nothing. These are the keys the servicing
        stack sets, read directly rather than through another DISM session.
        """
        if sys.platform != "win32":
            return False
        try:
            import winreg
        except ImportError:
            return False
        keys = (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\PackagesPending",
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
        )
        for path in keys:
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path):
                    return True
            except OSError:
                continue
        return False

    def _friendly_windows_ocr_error(self, error):
        raw = str(error or "").strip()
        logger.error("Windows OCR servicing failed: %s", raw)
        self._last_task_error_details = raw
        lowered = raw.lower()
        if "0x800f0954" in lowered:
            return language_manager_text(self.lang, "win_error_policy")
        if any(code in lowered for code in ("0x800f081f", "0x800f0906", "0x802440", "incompleteread")):
            return language_manager_text(self.lang, "win_error_source")
        # A broken script is a bug here, not a Windows state. It used to be
        # reported as a busy servicing stack, because the parser error quoted the
        # line containing "OK_RESTART" and a bare "restart" match was enough.
        if any(marker in lowered for marker in (
            "parsererror", "missingstatementblock", "is not recognized as the name",
            "unexpected token", "commandnotfoundexception",
        )):
            return language_manager_text(self.lang, "win_error_generic")
        # Ask Windows whether a reboot is owed instead of reading tea leaves in
        # the message — and match whole words, so "OK_RESTART" is not a verdict.
        servicing_codes = ("0x800f0922", "0x800f0831", "0x800f0988", "0x800f0902", "already running")
        asks_for_reboot = re.search(r"\b(restart|reboot)\b", lowered) is not None
        if any(code in lowered for code in servicing_codes) or asks_for_reboot:
            if self._windows_reboot_pending():
                return language_manager_text(self.lang, "win_error_restart")
            return language_manager_text(self.lang, "win_error_busy")
        return language_manager_text(self.lang, "win_error_generic")

    def _install_windows_ocr_worker(self, codes):
        work_dir = ""
        try:
            capabilities = []
            unique_codes = []
            repair_codes = []
            available_tags = self._available_windows_tags()
            available_by_tag = {
                str(tag).lower(): str(tag)
                for tag in available_tags
                if str(tag).strip()
            }
            capability_catalog = self._windows_ocr_capability_catalog()
            for code in codes:
                capability = self._windows_ocr_capability_name(code)
                if capability not in capabilities:
                    capabilities.append(capability)
                    unique_codes.append(code)
                    expected = windows_ocr_tag(code)
                    try:
                        import ocr
                        actual_tag = ocr._match_available_windows_ocr_tag(
                            expected,
                            available_by_tag,
                        )
                        api_installed = bool(actual_tag)
                        engine_ready = bool(
                            actual_tag
                            and ocr._get_windows_ocr_engine(actual_tag) is not None
                        )
                    except Exception:
                        api_installed = expected.lower() in available_by_tag
                        engine_ready = api_installed
                    capability_installed = (
                        capability_catalog.get(expected.lower(), "").lower() == "installed"
                    )
                    if (
                        api_installed != capability_installed
                        or (capability_installed and not engine_ready)
                    ):
                        repair_codes.append(code)
            self._emit_language_progress(
                language_manager_text(self.lang, "win_wait"),
                0,
                False,
            )
            work_dir = tempfile.mkdtemp(prefix="clickntranslate_windows_ocr_")
            script_path = os.path.join(work_dir, "install.ps1")
            status_path = os.path.join(work_dir, "status.json")
            cancel_path = os.path.join(work_dir, "cancel.request")
            result_path = os.path.join(work_dir, "result.txt")
            Path(script_path).write_text(
                self._windows_ocr_installer_script(
                    unique_codes,
                    capabilities,
                    repair_codes,
                    status_path,
                    cancel_path,
                    result_path,
                    work_dir,
                ),
                encoding="utf-8-sig",
            )
            self._windows_ocr_cancel_marker = cancel_path

            completed_box = {}
            process_finished = threading.Event()

            def run_installer():
                try:
                    # Keep every query made by this process away from the
                    # online image until the elevated servicing session exits.
                    # Locking only the catalog queries was not enough: opening
                    # the package window again could start a second DISM
                    # session while Add-Capability was still running.
                    with _WINDOWS_SERVICING_LOCK:
                        completed_box["completed"] = self._run_powershell_script(
                            script_path,
                            elevated=True,
                        )
                except Exception as exc:
                    completed_box["error"] = exc
                finally:
                    process_finished.set()

            threading.Thread(target=run_installer, daemon=True).start()
            last_status = None
            started_at = time.monotonic()
            last_elapsed = -1
            while not process_finished.wait(0.15):
                if self._cancel_requested.is_set():
                    try:
                        Path(cancel_path).touch(exist_ok=True)
                    except OSError:
                        pass
                status = self._read_windows_ocr_status(status_path)
                if status is not None:
                    elapsed = int(time.monotonic() - started_at)
                    status["elapsed"] = max(elapsed, int(status.get("elapsed", 0) or 0))
                    if status != last_status or elapsed != last_elapsed:
                        last_status = dict(status)
                        last_elapsed = elapsed
                        self._emit_windows_ocr_status(status)

            status = self._read_windows_ocr_status(status_path)
            if status is not None and status != last_status:
                self._emit_windows_ocr_status(status)
            if "error" in completed_box:
                raise completed_box["error"]
            completed = completed_box.get("completed")
            if completed is None:
                raise RuntimeError("Windows OCR installer did not return a result")

            result = ""
            try:
                result = Path(result_path).read_text(encoding="utf-8-sig").strip()
            except OSError:
                pass
            if self._cancel_requested.is_set() or result == "CANCELED" or completed.returncode == 2:
                self._finish_language_task("Windows OCR", canceled=True)
                return
            if completed.returncode != 0:
                output = (completed.stdout or "").strip()
                details = result[6:].strip() if result.startswith("ERROR") else result
                raise RuntimeError(details or output or f"PowerShell exited with code {completed.returncode}")
            self._emit_language_progress(
                language_manager_text(self.lang, "win_registering"),
                100,
                False,
            )
            # Each probe spawns PowerShell and costs 1-3 s, so poll gently; the
            # state is normally already correct on the very first round.
            missing = self._wait_for_windows_ocr_capabilities(
                capabilities, delay=2.0, timeout=120.0
            )
            if self._cancel_requested.is_set():
                self._finish_language_task("Windows OCR", canceled=True)
                return
            if missing:
                raise RuntimeError(
                    "Windows reported that these OCR capabilities are still not installed: "
                    + ", ".join(missing)
                )
            # Windows says the capability is installed.  The recognizer usually
            # becomes usable within seconds, but never treat a lagging WinRT
            # refresh as a failed install - the package is on disk either way.
            pending = self._wait_for_windows_ocr_engines(unique_codes)
            if self._cancel_requested.is_set():
                self._finish_language_task("Windows OCR", canceled=True)
                return
            if result == "OK_RESTART" and not pending:
                # DISM answered 3010: the package is in place, but Windows wants
                # a reboot before it counts as serviced. Saying "ready" here
                # would be a promise the OCR engine may not keep until then.
                pending = list(unique_codes)
            if pending:
                logger.warning(
                    "Windows OCR capabilities installed but not yet exposed by WinRT: %s",
                    ", ".join(pending),
                )
                self._emit_language_progress(language_manager_text(self.lang, "win_done"), 100, True)
                self._task_success_message = language_manager_text(
                    self.lang,
                    "win_installed_pending_restart",
                    languages=", ".join(
                        self._language_display_name(code) for code in pending
                    ),
                )
                self._finish_language_task("Windows OCR")
                return
            self._emit_language_progress(language_manager_text(self.lang, "win_done"), 100, True)
            self._finish_language_task("Windows OCR")
        except Exception as exc:
            if self._cancel_requested.is_set():
                self._finish_language_task("Windows OCR", canceled=True)
            else:
                self._finish_language_task(
                    "Windows OCR",
                    self._friendly_windows_ocr_error(exc),
                )
        finally:
            self._windows_ocr_cancel_marker = ""
            if work_dir:
                shutil.rmtree(work_dir, ignore_errors=True)

    def _remove_windows_ocr_worker(self, codes):
        work_dir = ""
        try:
            unique_codes = []
            capabilities = []
            for code in codes:
                capability = self._windows_ocr_capability_name(code)
                if capability not in capabilities:
                    unique_codes.append(code)
                    capabilities.append(capability)
            work_dir = tempfile.mkdtemp(prefix="clickntranslate_windows_ocr_remove_")
            script_path = os.path.join(work_dir, "remove.ps1")
            status_path = os.path.join(work_dir, "status.json")
            cancel_path = os.path.join(work_dir, "cancel.request")
            result_path = os.path.join(work_dir, "result.txt")
            Path(script_path).write_text(
                self._windows_ocr_remover_script(
                    unique_codes,
                    capabilities,
                    status_path,
                    cancel_path,
                    result_path,
                    work_dir,
                ),
                encoding="utf-8-sig",
            )
            self._windows_ocr_cancel_marker = cancel_path
            completed_box = {}
            process_finished = threading.Event()

            def run_remover():
                try:
                    with _WINDOWS_SERVICING_LOCK:
                        completed_box["completed"] = self._run_powershell_script(
                            script_path,
                            elevated=True,
                        )
                except Exception as exc:
                    completed_box["error"] = exc
                finally:
                    process_finished.set()

            threading.Thread(target=run_remover, daemon=True).start()
            last_status = None
            while not process_finished.wait(0.15):
                if self._cancel_requested.is_set():
                    try:
                        Path(cancel_path).touch(exist_ok=True)
                    except OSError:
                        pass
                status = self._read_windows_ocr_status(status_path)
                if status is not None and status != last_status:
                    last_status = status
                    self._emit_windows_ocr_status(status)
            status = self._read_windows_ocr_status(status_path)
            if status is not None and status != last_status:
                self._emit_windows_ocr_status(status)
            if "error" in completed_box:
                raise completed_box["error"]
            completed = completed_box.get("completed")
            if completed is None:
                raise RuntimeError("Windows OCR remover did not return a result")
            try:
                result = Path(result_path).read_text(encoding="utf-8-sig").strip()
            except OSError:
                result = ""
            if self._cancel_requested.is_set() or result == "CANCELED" or completed.returncode == 2:
                self._finish_language_task("Windows OCR", canceled=True)
                return
            transport_error = ""
            if completed.returncode != 0:
                details = result[6:].strip() if result.startswith("ERROR") else result
                transport_error = (
                    details
                    or (completed.stdout or "").strip()
                    or f"PowerShell exited with code {completed.returncode}"
                )
            # The actual Windows capability state is authoritative.  This also
            # handles older DISM builds that report a non-zero/stale exit code
            # after printing "The operation completed successfully".
            remaining = self._wait_for_windows_ocr_removal(capabilities)
            if remaining:
                if transport_error:
                    raise RuntimeError(transport_error)
                raise RuntimeError(
                    "Windows reported that these OCR capabilities are still installed: "
                    + ", ".join(remaining)
                )
            try:
                import ocr
                ocr._UNIVERSAL_OCR_ENGINE = None
                ocr._OCR_ENGINE_CACHE.clear()
            except Exception:
                pass
            self._finish_language_task("Windows OCR")
        except Exception as exc:
            if self._cancel_requested.is_set():
                self._finish_language_task("Windows OCR", canceled=True)
            else:
                self._finish_language_task(
                    "Windows OCR",
                    self._friendly_windows_ocr_error(exc),
                )
        finally:
            self._windows_ocr_cancel_marker = ""
            if work_dir:
                shutil.rmtree(work_dir, ignore_errors=True)

    def _remove_tesseract_worker(self, codes):
        try:
            from component_runtime import managed_runtime
            if managed_runtime('tesseract'):
                self._change_managed_tesseract_languages(codes, remove=True)
                self._finish_language_task('Tesseract')
                return
            _tess_cmd, data_dirs = self._tesseract_data_dirs()
            if not data_dirs:
                raise RuntimeError("Tesseract tessdata folder was not found")
            if platform_support.IS_LINUX or platform_support.IS_MAC:
                import ocr
                managed = ocr._tesseract_managed_data_dir(_tess_cmd)
                for code in codes:
                    filename = f'{tesseract_language_code(code)}.traineddata'
                    if not managed or not os.path.isfile(os.path.join(managed, filename)):
                        raise RuntimeError(
                            f'{filename} belongs to the system Tesseract installation. '
                            'Remove this language with your distribution package manager.'
                        )
                data_dirs = [managed]
            total = max(1, len(codes))
            for index, code in enumerate(codes, 1):
                if self._cancel_requested.is_set():
                    self._finish_language_task("Tesseract", canceled=True)
                    return
                tess_code = tesseract_language_code(code)
                filename = f"{tess_code}.traineddata"
                self._emit_language_progress(f"Tesseract: {filename}", int(index * 100 / total), True)
                for data_dir in data_dirs:
                    data_root = Path(data_dir).resolve()
                    target = (data_root / filename).resolve()
                    if target.parent != data_root:
                        raise RuntimeError(f"Unsafe Tesseract package path: {target}")
                    if target.is_file():
                        target.unlink()
                if self._tesseract_language_installed(tess_code, data_dirs):
                    raise RuntimeError(f"Could not remove {filename}")
            self._finish_language_task("Tesseract")
        except Exception as exc:
            self._finish_language_task('Tesseract', '' if self._cancel_requested.is_set() else str(exc),
                                       canceled=self._cancel_requested.is_set())

    def _remove_easyocr_worker(self, codes):
        try:
            from component_runtime import managed_runtime
            if managed_runtime('easyocr'):
                self._change_managed_easyocr_models(codes,remove=True)
                self._finish_language_task(EASYOCR_ENGINE_DISPLAY)
                return
            groups = []
            for code in codes:
                for group in self._easyocr_model_groups_for_language(code):
                    if group and group not in groups:
                        groups.append(group)
            model_root = Path(self._easyocr_model_dir()).resolve()
            total = max(1, len(groups))
            for index, group in enumerate(groups, 1):
                if self._cancel_requested.is_set():
                    self._finish_language_task(EASYOCR_ENGINE_DISPLAY, canceled=True)
                    return
                self._emit_language_progress(
                    f"{EASYOCR_ENGINE_DISPLAY}: {group}",
                    int(index * 100 / total),
                    True,
                )
                for filename in EASYOCR_MODEL_FILE_VARIANTS.get(group, (f"{group}.pth",)):
                    target = (model_root / filename).resolve()
                    if target.parent != model_root:
                        raise RuntimeError(f"Unsafe EasyOCR model path: {target}")
                    if target.is_file():
                        target.unlink()
            self._finish_language_task(EASYOCR_ENGINE_DISPLAY)
        except Exception as exc:
            self._finish_language_task(EASYOCR_ENGINE_DISPLAY, str(exc))
        finally:
            reset = getattr(self.owner, "_reset_easyocr_runtime_cache", None)
            if callable(reset):
                reset(clear_modules=True)

    def _install_easyocr_worker(self, codes):
        try:
            from component_runtime import managed_runtime
            if managed_runtime('easyocr'):
                self._change_managed_easyocr_models(codes)
                self._finish_language_task(EASYOCR_ENGINE_DISPLAY)
                return
            import ocr
            total = max(1, len(codes))
            for index, code in enumerate(codes, 1):
                if self._cancel_requested.is_set():
                    self._finish_language_task("EasyOCR", canceled=True)
                    return
                language = next((item for item in APP_LANGUAGES if item.code == code), None)
                language_name = language.display_name(self.lang) if language else code.upper()
                self._emit_language_progress(
                    language_manager_text(self.lang, "easy_down", language=language_name),
                    int((index - 1) * 100 / total),
                    True,
                )
                if not ocr.easyocr_available(code, download_enabled=True):
                    detail = ocr._EASY_OCR_IMPORT_ERROR or "Unknown model installation error"
                    raise RuntimeError(f"EasyOCR could not prepare models for {language_name}:\n{detail}")
            self._emit_language_progress(language_manager_text(self.lang, "easy_done"), 100, True)
            self._finish_language_task("EasyOCR")
        except Exception as exc:
            if self._cancel_requested.is_set():
                self._finish_language_task("EasyOCR", canceled=True)
            else:
                self._finish_language_task("EasyOCR", str(exc))

    def _change_managed_easyocr_models(self, codes, remove=False):
        from component_easyocr import install
        from component_download import ComponentDownloader
        from component_catalog import ComponentError
        from component_texts import error_text
        groups = {group for code in codes for group in self._easyocr_model_groups_for_language(code)}
        if not groups:
            raise RuntimeError('Unsupported EasyOCR language')
        def check_cancel():
            if self._cancel_requested.is_set():
                raise UpdateCancelledError('EasyOCR model operation canceled')
        try:
            install(ComponentDownloader(check_cancel,lambda url,done,total:self._emit_language_progress(
                f'EasyOCR: {done//(1024*1024)} / {max(1,total//(1024*1024))} MB',int(90*done/total),True)),
                groups=() if remove else groups,remove_groups=groups if remove else (),
                check_cancel=check_cancel,progress=lambda index,total:self._emit_language_progress(
                    engine_text(self.lang,'preparing',engine='EasyOCR'),int(90*index/total),True))
        except ComponentError as error:
            raise RuntimeError(error_text(self.lang,error)) from error
        self.owner._reset_easyocr_runtime_cache(clear_modules=True)

    def _parse_argos_codes(self, codes):
        pairs = []
        for code in codes:
            source_code, separator, target_code = str(code or "").partition("->")
            if separator and source_code and target_code:
                pairs.append((source_code, target_code))
        return pairs

    def _update_argos_engine(self):
        self._run_language_task('Argos', [], self._update_argos_runtime_worker,
                                success_message=engine_text(self.lang, 'done'))

    def _update_argos_runtime_worker(self, _codes):
        self._install_argos_worker([], runtime_update=True)

    def _install_argos_worker(self, codes, runtime_update=False):
        try:
            import translater

            pairs = self._parse_argos_codes(codes)

            def status_callback(message):
                self._emit_language_progress(str(message), 0, False)

            def progress_callback(message, downloaded_bytes, total_bytes):
                total_bytes = int(total_bytes or 0)
                downloaded_bytes = int(downloaded_bytes or 0)
                label = 'Argos' + (f' {message}' if message and message != 'Argos' else '')
                if total_bytes > 0:
                    percent = int(downloaded_bytes * 100 / max(total_bytes, 1))
                    self._emit_language_progress(
                        f"{label}: {downloaded_bytes // (1024 * 1024)} / {max(1, total_bytes // (1024 * 1024))} MB",
                        percent,
                        True,
                    )
                else:
                    self._emit_language_progress(label, 0, False)

            installer = translater._change_managed_argos if runtime_update else translater.install_argos_packages
            installer(
                pairs,
                status_callback=status_callback,
                progress_callback=progress_callback,
                cancel_callback=lambda: self._cancel_requested.is_set(),
            )
            if self._cancel_requested.is_set():
                self._finish_language_task("Argos", canceled=True)
                return
            self._finish_language_task("Argos")
        except Exception as exc:
            if self._cancel_requested.is_set():
                self._finish_language_task("Argos", canceled=True)
            else:
                from component_catalog import ComponentError
                from component_texts import error_text
                self._finish_language_task('Argos', error_text(self.lang, exc) if isinstance(exc, ComponentError) else str(exc))

    def _remove_argos_worker(self, codes):
        try:
            import translater
            translater.uninstall_argos_packages(
                self._parse_argos_codes(codes),
                status_callback=lambda message: self._emit_language_progress(str(message), 0, False),
            )
            self._finish_language_task("Argos")
        except Exception as exc:
            from component_catalog import ComponentError
            from component_texts import error_text
            self._finish_language_task('Argos', error_text(self.lang, exc) if isinstance(exc, ComponentError) else str(exc))


class HotkeyBindings:
    """Shared recorder validation and OS registration for settings and the wheel."""

    _stage_first_hotkey = False

    def _write_hotkey(self, key, hotkey):
        save_preferences(self.parent, {key: hotkey})

    def _hotkey_edit_hint(self):
        lang = self.parent.current_interface_language
        if not platform_support.IS_WINDOWS:
            return settings_text(lang, 'remove_hotkey')
        hints = {
            'ru': 'Сочетание или два нажатия (Shift → Shift). Esc — убрать.',
            'en': 'Shortcut or double tap (Shift → Shift). Esc to clear.',
            'de': 'Tastenkürzel oder zweimal (Shift → Shift). Esc löscht.',
            'es': 'Atajo o doble pulsación (Shift → Shift). Esc: borrar.',
            'fr': 'Raccourci ou double appui (Shift → Shift). Échap : effacer.',
            'zh': '组合键或双击（Shift → Shift）。Esc 清除。',

            'pt': 'Atalho ou toque duplo (Shift → Shift). Esc para limpar.',
            'it': 'Scorciatoia o doppio tocco (Maiusc → Maiusc). Esc per cancellare.',

            'ar': 'اختصار أو ضغط مزدوج (Shift → Shift). اضغط Esc للمسح.',

            'tr': 'Kısayol veya çift basış (Shift → Shift). Silmek için Esc.',
            'hi': 'शॉर्टकट या दो बार दबाएँ (Shift → Shift)। साफ़ करने को Esc।',
            'id': 'Pintasan atau ketuk dua kali (Shift → Shift). Esc untuk menghapus.',
        }
        return hints.get(lang, hints['en'])

    @staticmethod
    def _native_hotkey_id(hotkey, listener=None):
        if not hotkey or platform_support.IS_LINUX:
            return None
        from double_tap_hotkeys import canonical_double_tap
        if canonical_double_tap(hotkey):
            return None
        # A keyboard layout change must not change the identity of a shortcut
        # already registered under the previous layout.
        if (listener is not None and getattr(listener, 'hotkey_str', None) == hotkey
                and isinstance(getattr(listener, 'vk', None), int) and listener.is_alive()):
            return listener.modifiers, listener.vk
        from main import HotkeyListenerThread
        modifiers, vk = HotkeyListenerThread.parse_hotkey(hotkey)
        return (modifiers, vk) if vk is not None else None

    def _reject_hotkey(self, key, message, *, attempted=None):
        field = getattr(self, key + "_input", None)
        if (field is None or sip.isdeleted(field)
                or (attempted is not None and field.hotkeyText() != attempted)):
            return  # A newer edit may have begun while waiting for the OS.
        with QtCore.QSignalBlocker(field):
            field.setHotkeyText(self.parent.config.get(key, "") or "")
        hint = getattr(self, "hotkey_hint_label", None)
        if hint is not None and not sip.isdeleted(hint):
            hint.setText(message)
            hint.setToolTip(tooltip_text(message))
        field.setToolTip(tooltip_text(message))

    def _checked_hotkey(self, key):
        field = getattr(self, key + "_input")
        hotkey = field.hotkeyText()
        from double_tap_hotkeys import canonical_double_tap
        double = canonical_double_tap(hotkey)
        if ((double and not platform_support.IS_WINDOWS)
                or (not double and QKeySequence(hotkey).count() > 1)):
            self._reject_hotkey(key, settings_text(
                self.parent.current_interface_language, 'invalid_hotkey_format'))
            return None
        native = self._native_hotkey_id(hotkey)
        if hotkey and not double and not platform_support.IS_LINUX and native is None:
            self._reject_hotkey(key, settings_text(self.parent.current_interface_language, 'hotkey_update_failed'))
            return None
        hotkey = double or hotkey
        lang = self.parent.current_interface_language
        hint = getattr(self, "hotkey_hint_label", None)
        for other, label in _HOTKEY_LABELS.items():
            if other == key or not hotkey:
                continue
            raw_existing = str(self.parent.config.get(other, "") or "").strip()
            existing = ClearableKeySequenceEdit._normalize_hotkey(raw_existing)
            existing = canonical_double_tap(existing) or QKeySequence(existing).toString(QKeySequence.PortableText)
            listener = getattr(self.parent, other + '_thread', None)
            pending = getattr(self.parent, '_pending_hotkey_replacements', {}).get(other)
            if (existing.casefold() == hotkey.casefold()
                    or (native is not None and native == self._native_hotkey_id(raw_existing, listener))
                    or (pending is not None and (pending.hotkey_str.casefold() == hotkey.casefold()
                        or native == (pending.modifiers, pending.vk)))):
                messages = {
                    "ru": "{hotkey} уже занято: {action}",
                    "en": "{hotkey} is already used: {action}",
                    "de": "{hotkey} bereits belegt: {action}",
                    "fr": "{hotkey} déjà utilisé : {action}",
                    "es": "{hotkey} ya está en uso: {action}",
                    "zh": "{hotkey} 已被占用：{action}",

                    'pt': '{hotkey} já está em uso: {action}',
                    'it': '{hotkey} è già utilizzato: {action}',

                    'ar': 'الاختصار {hotkey} مستخدم بالفعل: {action}',

                    'tr': '{hotkey} zaten kullanılıyor: {action}',
                    'hi': '{hotkey} पहले से उपयोग में है: {action}',
                    'id': '{hotkey} sudah digunakan: {action}',
                }
                message = messages.get(lang, messages["en"]).format(
                    hotkey=hotkey, action=settings_text(lang, label).rstrip(":"))
                self._reject_hotkey(key, message)
                return None
        if hint is not None:
            hint.setText(self._hotkey_edit_hint())
            hint.setToolTip("")
        field.setToolTip("")
        return hotkey

    def _hotkey_registration_enabled(self):
        return (not platform_support.IS_LINUX and bool(getattr(
            self.parent, '_hotkey_services_enabled', getattr(self.parent, '_background_services', True))))

    def _hotkey_is_unchanged_and_active(self, key, value):
        if self.parent.config.get(key, '') != value:
            return False
        if not value or not self._hotkey_registration_enabled():
            return True
        listener = getattr(self.parent, key + '_thread', None)
        return listener is not None and listener.is_alive()

    @staticmethod
    def _retire_hotkey(listener):
        if listener is None:
            return
        try:
            listener.stop()
            if listener.is_alive():
                listener.join(timeout=0.5)
        except Exception:
            logging.exception("Could not stop hotkey listener")

    def _save_hotkey(self, key, callback_name, hotkey_id):
        owner = self.parent
        if getattr(owner, 'force_quit', False):
            return
        pending = getattr(owner, '_pending_hotkey_replacements', None)
        if pending is None:
            pending = owner._pending_hotkey_replacements = {}
        hotkey = self._checked_hotkey(key)
        if key in pending:
            if pending[key].hotkey_str == hotkey:
                return  # editingFinished can fire twice on focus loss.
            pending.pop(key).stop()
        if hotkey is None or self._hotkey_is_unchanged_and_active(key, hotkey):
            return
        profile = owner.config
        previous = profile.get(key)
        old = getattr(owner, key + '_thread', None)
        if not self._hotkey_registration_enabled():
            return self._commit_hotkey(key, hotkey, old, old)
        native = self._native_hotkey_id(hotkey)
        if (native is not None and old is not None and old.is_alive()
                and native == self._native_hotkey_id(previous, old)):
            return self._commit_hotkey(key, hotkey, old, old)
        if not hotkey:
            return self._commit_hotkey(key, hotkey, old, None)

        def finish(registered):
            if pending.get(key) is not candidate:
                return
            pending.pop(key)
            if (sip.isdeleted(owner) or getattr(owner, 'force_quit', False)
                    or owner.config is not profile or profile.get(key) != previous
                    or getattr(owner, key + '_thread', None) is not old):
                candidate.stop()
                if self._stage_first_hotkey and not sip.isdeleted(owner):
                    self._reject_hotkey(key, settings_text(owner.current_interface_language, 'hotkey_update_failed'))
                return
            if not registered or not candidate.is_alive():
                self._retire_hotkey(candidate)
                self._reject_hotkey(key, settings_text(owner.current_interface_language, 'hotkey_update_failed'),
                                    attempted=hotkey)
                return
            self._commit_hotkey(key, hotkey, old, candidate, staged=True)

        candidate = None
        try:
            candidate = owner.HotkeyListenerThread(
                hotkey, getattr(owner, callback_name), hotkey_id=hotkey_id)
            if ((self._stage_first_hotkey or (old is not None and old.is_alive()))
                    and callable(getattr(type(candidate), 'start_pending', None))):
                # Thread.start() does not mean that Windows granted RegisterHotKey.
                # Keep the working binding until both native and disk writes succeed.
                pending[key] = candidate
                candidate.start_pending(finish)
                return
            # With no working binding retain the previous retry behaviour:
            # the requested shortcut is saved and native failures are reported.
            candidate.start()
        except Exception:
            logging.exception("Could not start shortcut %s", key)
            pending.pop(key, None)
            self._retire_hotkey(candidate)
            self._reject_hotkey(key, settings_text(owner.current_interface_language, 'hotkey_update_failed'))
            return
        self._commit_hotkey(key, hotkey, old, candidate)

    def _commit_hotkey(self, key, hotkey, old, candidate, *, staged=False):
        owner = self.parent
        previous = owner.config.get(key)
        try:
            self._write_hotkey(key, hotkey)
        except (OSError, UnicodeError):
            logging.exception("Could not save shortcut %s", key)
            if candidate is not old:
                self._retire_hotkey(candidate)
            self._reject_hotkey(key, settings_text(owner.current_interface_language, 'hotkey_update_failed'),
                                attempted=hotkey if staged else None)
            return
        if candidate is not old:
            self._retire_hotkey(old)
            setattr(owner, key + '_thread', candidate)
            if staged:
                candidate.activate()
                # The editor may have been rebuilt from the old profile while
                # the new shortcut was being registered in the background.
                field = getattr(self, key + '_input', None)
                if field is not None and not sip.isdeleted(field) and field.hotkeyText() == previous:
                    with QtCore.QSignalBlocker(field):
                        field.setHotkeyText(hotkey)
        elif old is not None:
            old.hotkey_str = hotkey
        if staged and not self._stage_first_hotkey and getattr(owner, 'settings_window', None) is None:
            owner.show_main_screen()
        elif key == 'game_translate_hotkey' and hasattr(owner, "refresh_interface_language_ui"):
            owner.refresh_interface_language_ui()
        return True


class SettingsWindow(QWidget, HotkeyBindings):
    def _read_ui_scale_value(self):
        controller = getattr(self.parent, '_ui_scale_controller', None)
        try:
            value = int(self.ui_scale_value.text().strip().rstrip('%'))
        except ValueError:
            value = controller.effective_percent if controller is not None else DEFAULT_SCALE
        # A tiny secondary display may temporarily fit less than MIN_SCALE.
        # Returning MIN_SCALE here would overwrite a larger saved preference
        # even when the user simply accepts the displayed value.
        return min(controller.maximum_percent if controller is not None else MAX_SCALE, max(MIN_SCALE, value))

    def _commit_ui_scale(self):
        controller = getattr(self.parent, '_ui_scale_controller', None)
        apply_scale = getattr(self.parent, 'set_ui_scale_percent', None)
        value = self._read_ui_scale_value()
        if controller is not None and controller.view.mouse_event_type == QtCore.QEvent.MouseButtonPress:
            # Resizing on focus-out would interrupt the click that is moving
            # focus from this editor to a button on native Windows.
            self._ui_scale_commit_pending = True
            return
        if controller is not None and callable(apply_scale) and value != controller.effective_percent:
            apply_scale(value, anchor_widget=self.ui_scale_value)
        else:
            self._refresh_ui_scale()

    def _commit_deferred_ui_scale(self):
        if not getattr(self, '_ui_scale_commit_pending', False):
            return
        self._ui_scale_commit_pending = False
        if getattr(self, 'ui_scale_control', None) is None:
            return
        if self.ui_scale_decrease.isDown() or self.ui_scale_increase.isDown():
            # The clicked arrow consumes the draft and applies its step once.
            return
        self._commit_ui_scale()

    def _step_ui_scale(self, direction, anchor_widget=None):
        controller = getattr(self.parent, '_ui_scale_controller', None)
        apply_scale = getattr(self.parent, 'set_ui_scale_percent', None)
        if controller is not None and callable(apply_scale):
            value = min(controller.maximum_percent, max(MIN_SCALE, self._read_ui_scale_value() + direction * SCALE_STEP))
            if value != controller.effective_percent:
                apply_scale(value, anchor_widget=anchor_widget)
            else:
                self._refresh_ui_scale()

    def _refresh_ui_scale(self, value=None, maximum=None):
        controller = getattr(self.parent, '_ui_scale_controller', None)
        if getattr(self, 'ui_scale_control', None) is None:
            return
        value = controller.effective_percent if controller is not None else DEFAULT_SCALE
        blocker = QtCore.QSignalBlocker(self.ui_scale_value)
        self.ui_scale_value.setText(f'{value}%')
        del blocker
        self._refresh_ui_scale_buttons()

    def _refresh_ui_scale_buttons(self):
        controller = getattr(self.parent, '_ui_scale_controller', None)
        maximum = controller.maximum_percent if controller is not None else MAX_SCALE
        value = self._read_ui_scale_value()
        self.ui_scale_decrease.setEnabled(value > MIN_SCALE)
        self.ui_scale_increase.setEnabled(value < maximum)

    def _apply_startup_checkbox(self):
        enabled = self.parent.set_autostart(self.autostart_checkbox.isChecked())
        self.autostart_checkbox.setChecked(enabled)
        error = getattr(self.parent, '_autostart_error', '')
        if error:
            lang = self.parent.current_interface_language
            QMessageBox.warning(self, settings_text(lang, 'error_title'),
                                settings_text(lang, 'autostart') + '\n\n' + error)
        return enabled

    def switch_startup(self, state):
        enabled = self._apply_startup_checkbox()
        self.parent.autostart = enabled
        # The OS has already applied this change independently of config.json.
        try_save_preferences(self.parent, {"autostart": enabled}, keep_for_session=True)
        _invalidate_main_config_cache()  # Сбрасываем кэш после сохранения
        if enabled:
            complete = getattr(self.parent, "_complete_guide_step", None)
            if callable(complete):
                complete("autostart")

    def auto_save_setting(self, key, value):
        # save_config serializes these two fields from the live owner.
        on_owner = key in ("start_minimized", "autostart")
        previous = self.parent.config.get(key)
        if on_owner:
            setattr(self.parent, key, value)
        if not try_save_preferences(self.parent, {key: value}):
            if on_owner:
                setattr(self.parent, key, previous)
            self._restore_setting_control(key, previous)
            return False
        _invalidate_main_config_cache()
        if key == 'translator_engine':
            retire = getattr(self.parent, '_retire_main_translation_if_changed', None)
            if callable(retire):
                retire()
        if key == "button_tooltips_enabled":
            app = QApplication.instance()
            if app is not None:
                app.setProperty("buttonTooltipsEnabled", bool(value))
        if key == 'game_show_toolbar':
            import game_mode
            controls = {getattr(overlay, 'controls', None) for overlay in game_mode._game_overlay_refs}
            for toolbar in controls:
                if toolbar is not None and hasattr(toolbar, 'set_toolbar_visible'):
                    toolbar.set_toolbar_visible(bool(value))
        if key in ("selection_quick_translate_enabled", "selection_quick_translate_mode"):
            sync = getattr(self.parent, "_sync_selection_quick_translate", None)
            if callable(sync):
                sync()
        if key == "translation_result_font_size":
            apply = getattr(self.parent, "_apply_translation_result_font_size", None)
            if callable(apply):
                apply()
        complete = getattr(self.parent, "_complete_guide_setting", None)
        if callable(complete):
            complete(key)
        return True

    def _restore_setting_control(self, key, previous):
        """Undo one failed edit without emitting a second save or rebuilding the page."""
        sender = self.sender()
        if isinstance(sender, QCheckBox):
            with QtCore.QSignalBlocker(sender):
                sender.setChecked(bool(previous))
        elif key == "result_window_hidden_modes":
            from main import RESULT_WINDOW_MODES, result_window_hidden_modes
            hidden = result_window_hidden_modes(self.parent.config)
            self.result_window_control.set_checked_modes(
                mode for mode in RESULT_WINDOW_MODES if mode not in hidden)
        elif key == "translation_result_font_size":
            from main import normalize_translation_result_font_size
            with QtCore.QSignalBlocker(self.translation_font_control):
                self.translation_font_control.setValue(normalize_translation_result_font_size(previous))
            self._refresh_translation_font_preview()
        elif key in ("game_capture_interval_ms", "game_overlay_opacity", "ocr_dim_strength"):
            from main import DEFAULT_CONFIG
            control = {"game_capture_interval_ms": self.game_interval_controls,
                       "game_overlay_opacity": self.game_opacity_controls,
                       "ocr_dim_strength": self.ocr_dim_strength_control}[key]
            previous = previous if previous is not None else DEFAULT_CONFIG[key]
            with QtCore.QSignalBlocker(control):
                control.setValue(int(previous) / 1000 if key == "game_capture_interval_ms" else int(previous))
        elif key == "translator_engine":
            self._set_translator_combo_silently(previous)
        elif key == "ocr_engine":
            self._set_ocr_combo_silently(previous)

    def _refresh_selection_quick_translate_mode_enabled(self):
        checkbox = getattr(self, "selection_quick_translate_checkbox", None)
        if checkbox is None:
            return
        enabled = checkbox.isChecked()
        mode_combo = getattr(self, "selection_quick_translate_mode_combo", None)
        if mode_combo is not None:
            mode_combo.setEnabled(enabled)
        for widget in (
            getattr(self, "selection_quick_translate_mode_button", None),
            getattr(self, "selection_quick_translate_mode_automatic", None),
        ):
            if widget is not None:
                widget.setEnabled(enabled)

    def _set_selection_quick_translate_enabled(self, enabled):
        if enabled:
            checker = getattr(self.parent, "ensure_mac_accessibility_for_selection", None)
            if callable(checker) and not checker():
                checkbox = self.selection_quick_translate_checkbox
                checkbox.blockSignals(True)
                checkbox.setChecked(False)
                checkbox.blockSignals(False)
                self._refresh_selection_quick_translate_mode_enabled()
                return
        self.auto_save_setting("selection_quick_translate_enabled", bool(enabled))
        self._refresh_selection_quick_translate_mode_enabled()

    def _set_selection_quick_translate_mode(self, mode):
        if mode not in ("button", "automatic"):
            return
        self.auto_save_setting("selection_quick_translate_mode", mode)

    def _set_translation_result_font_size(self, *_args):
        control = getattr(self, "translation_font_control", None)
        if control is None:
            return
        from main import (
            TRANSLATION_RESULT_FONT_SIZE_KEYS,
            normalize_translation_result_font_size,
        )
        key = normalize_translation_result_font_size(control.value())
        if key not in TRANSLATION_RESULT_FONT_SIZE_KEYS:
            return
        self._refresh_translation_font_preview()
        if self.parent.config.get("translation_result_font_size") == key:
            return
        self.auto_save_setting("translation_result_font_size", key)

    def _refresh_translation_font_preview(self):
        from main import translation_result_font_px
        key = self.translation_font_control.value()
        pixels = translation_result_font_px({'translation_result_font_size': key})
        self.translation_font_preview.setStyleSheet(
            f"font-size:{pixels}px; font-weight:400; margin:0;"
        )
        lang = self.parent.current_interface_language
        description = settings_text(lang, f'translation_result_font_{key}')
        hint = tooltip_text(f'{description} · {pixels} px\n{settings_text(lang, "translation_result_font_tooltip")}')
        self.translation_font_control.setToolTip(hint)
        self.translation_font_control.editor.setToolTip(hint)

    def _set_desktop_assistant_enabled(self, enabled):
        setter = getattr(self.parent, 'set_desktop_assistant_enabled', None)
        if callable(setter):
            setter(bool(enabled))
        else:
            self.auto_save_setting('desktop_assistant_enabled', bool(enabled))

    def _dismiss_desktop_assistant_until_restart(self):
        dismiss = getattr(self.parent, 'dismiss_desktop_assistant_until_restart', None)
        if callable(dismiss):
            dismiss()
        button = getattr(self, 'desktop_assistant_dismiss_button', None)
        if button is not None:
            button.setEnabled(False)

    def _on_start_minimized_toggled(self, state):
        enabled = bool(state)
        if self.auto_save_setting("start_minimized", enabled) is False:
            return
        if enabled:
            complete = getattr(self.parent, "_complete_guide_step", None)
            if callable(complete):
                complete("start_minimized")

    def _save_ocr_dim_strength(self, value):
        strength = max(0, min(80, int(value)))
        self.auto_save_setting("ocr_dim_strength", strength)

    def _save_game_scan_interval(self, value):
        interval = max(450, min(10000, round(float(value) * 1000)))
        self.auto_save_setting("game_capture_interval_ms", interval)

    def _save_game_overlay_opacity(self, value):
        opacity = max(45, min(100, int(value)))
        self.auto_save_setting("game_overlay_opacity", opacity)

    def _game_source_changed(self, _index=None):
        source_combo = getattr(self, "game_source_combo", None)
        target_combo = getattr(self, "game_target_combo", None)
        if source_combo is None or target_combo is None:
            return
        selected_target = target_combo.currentData()
        if source_combo.currentData() == selected_target:
            selected_target = target_combo.property('previousSource')
        self._populate_game_targets(selected_target)
        self._save_game_language_pair()

    def _populate_game_targets(self, selected_target=None, fast=False):
        source_combo = getattr(self, "game_source_combo", None)
        target_combo = getattr(self, "game_target_combo", None)
        if source_combo is None or target_combo is None:
            return
        source = source_combo.currentData()
        source = str(source) if source else None
        target_combo.setProperty('previousSource', source)
        preferred = str(
            selected_target
            or self.parent.config.get("game_translate_target_language")
            or "ru"
        )
        if source is None:
            available = set()
        elif fast:
            available = {preferred} if preferred != source else {
                "ru" if source != "ru" else "en"
            }
        else:
            try:
                from ocr import _translation_targets_for_source
                available = set(_translation_targets_for_source(source, self.parent.config))
            except Exception:
                logging.exception("Could not inspect dynamic translation directions")
                available = set()
        target_combo.blockSignals(True)
        try:
            target_combo.clear()
            for language in APP_LANGUAGES:
                if language.code not in available or language.code == source:
                    continue
                target_combo.addItem(load_icon(resource_path(language_icon_path(language.code))),
                    language.display_name(self.parent.current_interface_language), language.code)
            if target_combo.count() == 0:
                from ocr import ocr_ui_text
                target_combo.addItem(ocr_ui_text(
                    self.parent.current_interface_language, "no_installed_translation_pairs"), None)
            index = target_combo.findData(preferred)
            target_combo.setCurrentIndex(index if index >= 0 else 0)
            target_combo.setEnabled(target_combo.currentData() is not None)
            from ocr import ocr_ui_text
            hint = ocr_ui_text(self.parent.current_interface_language, "target_language")
            if target_combo.currentData() is None:
                hint += "\n" + ocr_ui_text(self.parent.current_interface_language, "install_languages_first")
            target_combo.setToolTip(tooltip_text(hint))
        finally:
            target_combo.blockSignals(False)
        launch = getattr(self, "game_launch_button", None)
        if launch is not None:
            enabled = bool(source and target_combo.currentData())
            launch.setEnabled(enabled)
            if not enabled:
                from ocr import ocr_ui_text
                launch.setToolTip(tooltip_text(ocr_ui_text(
                    self.parent.current_interface_language, "install_languages_first")))
            else:
                launch.setToolTip(tooltip_text(settings_text(
                    self.parent.current_interface_language, "game_workflow_note")))
        self._update_game_swap_enabled()

    def _populate_game_language_controls(self, fast=False):
        source_combo = getattr(self, "game_source_combo", None)
        target_combo = getattr(self, "game_target_combo", None)
        if source_combo is None or target_combo is None:
            return
        current_source = str(self.parent.config.get("game_translate_source_language") or "en").lower()
        current_target = str(self.parent.config.get("game_translate_target_language") or "ru").lower()
        config = dict(self.parent.config)
        empty_key = "no_installed_languages"
        if fast:
            available = {current_source}
        else:
            try:
                from ocr import _capture_translation_choice, installed_ocr_language_codes
                available = set(installed_ocr_language_codes(config=config))
                if available:
                    empty_key = "no_installed_translation_pairs"
                available, (current_source, current_target) = _capture_translation_choice(
                    config, available, current_source, current_target)
            except Exception:
                logging.exception("Could not inspect dynamic OCR languages")
                available = set()
        source_combo.blockSignals(True)
        try:
            source_combo.clear()
            for language in APP_LANGUAGES:
                if language.code not in available:
                    continue
                source_combo.addItem(load_icon(resource_path(language_icon_path(language.code))),
                    language.display_name(self.parent.current_interface_language), language.code)
            if source_combo.count() == 0:
                from ocr import ocr_ui_text
                source_combo.addItem(ocr_ui_text(
                    self.parent.current_interface_language, empty_key), None)
            index = source_combo.findData(current_source)
            source_combo.setCurrentIndex(index if index >= 0 else 0)
            source_combo.setEnabled(source_combo.currentData() is not None)
            from ocr import ocr_ui_text
            hint = ocr_ui_text(self.parent.current_interface_language, "source_language")
            if source_combo.currentData() is None:
                hint += "\n" + ocr_ui_text(self.parent.current_interface_language, "install_languages_first")
            if isinstance(source_combo, OcrSourceCombo):
                source_combo.configure_packages(config.get('ocr_engine', platform_support.default_ocr_engine()),
                                                self.parent.current_interface_language, hint)
            else:
                source_combo.setToolTip(tooltip_text(hint))
        finally:
            source_combo.blockSignals(False)
        self._populate_game_targets(current_target, fast=fast)

    def _refresh_game_language_controls(self):
        # Show the live saved pair immediately; reconcile optional packages
        # after painting so opening this page stays responsive.
        self._game_language_controls_verified = False
        self._populate_game_language_controls(fast=True)
        QtCore.QTimer.singleShot(80, self._verify_game_language_controls)

    def _verify_game_language_controls(self):
        """Do the slower installed-language probe after the feature page paints."""
        if getattr(self, "_game_language_controls_verified", False):
            return
        page = getattr(self, "settings_game_page", None)
        if page is None or not page.isVisible():
            return
        self._populate_game_language_controls()
        self._game_language_controls_verified = True

    def _save_game_language_pair(self, _index=None):
        source_combo = getattr(self, "game_source_combo", None)
        target_combo = getattr(self, "game_target_combo", None)
        if source_combo is None or target_combo is None:
            return
        source, target = source_combo.currentData(), target_combo.currentData()
        if not source or not target or source == target:
            self._update_game_swap_enabled()
            return
        unchanged = (
            str(self.parent.config.get("game_translate_source_language", "")) == str(source)
            and str(self.parent.config.get("game_translate_target_language", "")) == str(target)
        )
        if unchanged:
            self._update_game_swap_enabled()
            return
        source_changed = str(self.parent.config.get("game_translate_source_language", "")) != str(source)
        if not try_save_preferences(self.parent, dict(game_translate_source_language=str(source),
                                                    game_translate_target_language=str(target))):
            self._populate_game_language_controls()
            return
        _invalidate_main_config_cache()
        if source_changed:
            from ocr_readiness import selected
            selected(self.parent.config, language=source)
        self._update_game_swap_enabled()

    def _update_game_swap_enabled(self):
        button = getattr(self, "game_swap_button", None)
        source_combo = getattr(self, "game_source_combo", None)
        target_combo = getattr(self, "game_target_combo", None)
        if button is None or source_combo is None or target_combo is None:
            return
        source, target = source_combo.currentData(), target_combo.currentData()
        reverse_available = False
        if source and target and source_combo.findData(target) >= 0:
            try:
                from ocr import _translation_targets_for_source
                reverse_available = str(source) in _translation_targets_for_source(
                    str(target), self.parent.config
                )
            except Exception:
                logging.exception("Could not inspect reverse dynamic translation direction")
                reverse_available = False
        button.setEnabled(bool(reverse_available))

    def _swap_game_languages(self):
        source_combo = getattr(self, "game_source_combo", None)
        target_combo = getattr(self, "game_target_combo", None)
        if source_combo is None or target_combo is None:
            return
        source, target = source_combo.currentData(), target_combo.currentData()
        target_index = source_combo.findData(target)
        if target_index < 0:
            self._update_game_swap_enabled()
            return
        source_combo.blockSignals(True)
        try:
            source_combo.setCurrentIndex(target_index)
        finally:
            source_combo.blockSignals(False)
        self._populate_game_targets(source)
        reverse_index = target_combo.findData(source)
        if reverse_index >= 0:
            target_combo.setCurrentIndex(reverse_index)
        self._save_game_language_pair()

    def _set_ocr_dimming_enabled(self, enabled):
        enabled = bool(enabled)
        if self.auto_save_setting("dim_screen_during_ocr", enabled) is False:
            return
        control = getattr(self, "ocr_dim_strength_control", None)
        if control is not None:
            control.setEnabled(enabled)
        options = getattr(self, 'ocr_dimming_options', None)
        if options is not None:
            options.setEnabled(enabled)

    def _create_bug_report_from_settings(self):
        creator = getattr(self.parent, "_create_bug_report", None)
        if callable(creator):
            return creator(self)
        return None

    def _settings_default_export_path(self):
        desktop = QtCore.QStandardPaths.writableLocation(
            QtCore.QStandardPaths.DesktopLocation
        )
        folder = desktop or str(Path.home())
        return str(Path(folder) / f"ClicknTranslate-settings-v{APP_VERSION}.json")

    def export_settings(self):
        lang = self.parent.current_interface_language
        path, _selected = QtWidgets.QFileDialog.getSaveFileName(
            native_window_parent(self),
            settings_text(lang, "export_settings"),
            self._settings_default_export_path(),
            settings_text(lang, "settings_file_filter"),
        )
        if not path:
            return None
        target = Path(path)
        if target.suffix.lower() != ".json":
            target = target.with_suffix(".json")
        try:
            _write_settings_payload(target, settings_export_payload(self.parent.config))
        except Exception as error:
            QMessageBox.warning(self, settings_text(lang, 'export_settings'),
                settings_text(lang, 'settings_transfer_failed').format(error=error))
            return None
        QMessageBox.information(
            self,
            settings_text(lang, "export_settings"),
            settings_text(lang, "settings_exported").format(path=target),
        )
        return target


    def request_export_settings(self):
        from ui_operations import operation_for
        operation = operation_for(self.parent)
        if operation.active:
            return False
        lang = self.parent.current_interface_language
        path, _selected = QtWidgets.QFileDialog.getSaveFileName(
            native_window_parent(self),
            settings_text(lang, "export_settings"),
            self._settings_default_export_path(),
            settings_text(lang, "settings_file_filter"),
        )
        if not path:
            return None
        target = Path(path)
        if target.suffix.lower() != ".json":
            target = target.with_suffix(".json")
        try:
            payload = settings_export_payload(self.parent.config)
        except Exception as error:
            QMessageBox.warning(self, settings_text(lang, 'export_settings'),
                settings_text(lang, 'settings_transfer_failed').format(error=error))
            return False
        return operation.start('export', work=lambda: _write_settings_payload(target, payload),
            done=lambda result: QMessageBox.information(self, settings_text(lang, 'export_settings'),
                settings_text(lang, 'settings_exported').format(path=result)),
            failed=lambda error: QMessageBox.warning(self, settings_text(lang, 'export_settings'),
                settings_text(lang, 'settings_transfer_failed').format(error=error)))

    def import_settings(self):
        lang = self.parent.current_interface_language
        path, _selected = QtWidgets.QFileDialog.getOpenFileName(
            native_window_parent(self),
            settings_text(lang, "import_settings"),
            str(Path(self._settings_default_export_path()).parent),
            settings_text(lang, "settings_file_filter"),
        )
        if not path:
            return None
        from ui_operations import consume_steps
        try:
            payload = _read_settings_payload(path, lang)
        except Exception as error:
            return SettingsWindow._show_import_outcome(self, (None, 'warning',
                settings_text(lang, 'import_settings'), settings_text(lang, 'settings_transfer_failed').format(
                    error=_settings_import_error(error, lang))))
        return SettingsWindow._show_import_outcome(self, consume_steps(
            SettingsWindow._import_settings_steps(self, path, lang, payload)))

    def request_import_settings(self):
        from ui_operations import operation_for
        operation = operation_for(self.parent)
        if operation.active:
            return False
        lang = self.parent.current_interface_language
        path, _selected = QtWidgets.QFileDialog.getOpenFileName(
            native_window_parent(self),
            settings_text(lang, "import_settings"),
            str(Path(self._settings_default_export_path()).parent),
            settings_text(lang, "settings_file_filter"),
        )
        if not path:
            return None
        return operation.start('import', work=lambda: _read_settings_payload(path, lang),
            steps=lambda payload: SettingsWindow._import_settings_steps(self, path, lang, payload),
            done=lambda outcome: SettingsWindow._show_import_outcome(self, outcome),
            failed=lambda error: SettingsWindow._show_import_outcome(self, (None, 'warning',
                settings_text(lang, 'import_settings'), settings_text(lang, 'settings_transfer_failed').format(
                    error=_settings_import_error(error, lang)))))

    def _show_import_outcome(self, outcome):
        result, kind, title, message = outcome
        getattr(QMessageBox, kind)(self, title, message)
        return result

    def _import_settings_steps(self, path, lang, payload):
        try:
            from main import (
                DEFAULT_CONFIG,
                merge_config_defaults,
                normalize_interface_language,
            )

            imported = validated_import_settings(payload, DEFAULT_CONFIG)
            merged, _missing = merge_config_defaults(imported)
            merged["interface_language"] = normalize_interface_language(
                merged.get("interface_language")
            )
            merged["theme"] = (
                "Светлая" if merged.get("theme") == "Светлая" else "Темная"
            )
            # Dynamic translation has one supported workflow in this release.
            merged["game_capture_mode"] = "region"
            restored_shortcuts = _resolve_import_shortcuts(merged, self.parent.config)

            # Publish runtime/UI and OS changes only after the imported profile
            # has been saved atomically. save_config reads these attributes,
            # so stage them for the write and roll back before showing an error.
            previous = {name: getattr(self.parent, name) for name in (
                'config', 'current_theme', 'current_interface_language',
                'start_minimized', 'translation_mode', 'autostart')}
            try:
                self.parent.config = merged
                self.parent.current_theme = merged["theme"]
                self.parent.current_interface_language = merged["interface_language"]
                self.parent.start_minimized = bool(merged.get("start_minimized", False))
                self.parent.translation_mode = merged.get("translation_mode", "English")
                self.parent.autostart = bool(merged.get("autostart", False))
                save_profile(self.parent, capture_languages=False)
            except Exception:
                for name, value in previous.items():
                    setattr(self.parent, name, value)
                raise
            yield 'settings'
            app = QApplication.instance()
            if app is not None:
                app.setProperty(
                    "buttonTooltipsEnabled",
                    bool(merged.get("button_tooltips_enabled", True)),
                )
            requested_autostart = self.parent.autostart
            autostart_warning = None
            if requested_autostart != previous['autostart']:
                # Native backends retain this last known state on failure.
                # The imported preference is already durable, but it is not
                # evidence that the OS accepted the requested change.
                self.parent.autostart = previous['autostart']
                try:
                    actual_autostart = bool(self.parent.set_autostart(requested_autostart))
                except Exception:
                    logging.exception("Imported settings applied; autostart change failed")
                    actual_autostart = previous['autostart']
                    autostart_warning = 0
                if (actual_autostart != requested_autostart
                        or getattr(self.parent, '_autostart_error', '')):
                    autostart_warning = 0
                self.parent.autostart = actual_autostart
                self.parent.config["autostart"] = actual_autostart
                if actual_autostart != requested_autostart:
                    try:
                        save_profile(self.parent, capture_languages=False)
                    except Exception:
                        logging.exception("Imported settings applied; actual autostart state could not be saved")
                        autostart_warning = 1

            yield 'settings'
            from ui_operations import hold_content_paint
            with hold_content_paint(self.parent, self):
                refresh_warning = False
                finalizers = (
                    ('hotkeys', getattr(self.parent, 'restart_all_hotkey_listeners', None)),
                    ('application theme', self.parent.apply_theme),
                    ('selection', getattr(self.parent, '_sync_selection_quick_translate', None)),
                    ('radial menu', getattr(self.parent, '_sync_radial_menu', None)),
                    ('interface language', self.parent.refresh_interface_language_ui),
                    ('settings controls', self.init_ui),
                    ('settings theme', self.apply_theme),
                    ('settings page', lambda: self._set_settings_page(0)),
                )
                for name, finalize in finalizers:
                    if not callable(finalize):
                        continue
                    try:
                        finalize()
                    except Exception:
                        logging.exception('Imported settings saved; could not refresh %s', name)
                        refresh_warning = True
                    yield 'settings'
        except Exception as error:
            logging.exception("Could not import Click'n'Translate settings")
            return (None, 'warning', settings_text(lang, 'import_settings'),
                settings_text(lang, 'settings_transfer_failed').format(error=_settings_import_error(error, lang)))

        applied_lang = self.parent.current_interface_language
        followup_warnings = []
        if restored_shortcuts:
            followup_warnings.append(_shortcut_import_warning(applied_lang, restored_shortcuts))
        if autostart_warning is not None:
            messages = {
                'en': ('The requested autostart setting could not be confirmed. Check autostart in the application and system settings.',
                       'The actual autostart state could not be saved. The imported settings are applied; check autostart and save that setting again.'),
                'ru': ('Не удалось подтвердить запрошенную настройку автозапуска. Проверьте автозапуск в приложении и настройках системы.',
                       'Не удалось сохранить фактическое состояние автозапуска. Импортированные настройки применены; проверьте автозапуск и сохраните эту настройку ещё раз.'),
                'es': ('No se pudo confirmar el inicio automático solicitado. Revísalo en la aplicación y en los ajustes del sistema.',
                       'No se pudo guardar el estado real del inicio automático. Los ajustes importados están aplicados; revísalo y guarda esa opción de nuevo.'),
                'de': ('Der gewünschte Autostart konnte nicht bestätigt werden. Prüfen Sie ihn in der Anwendung und den Systemeinstellungen.',
                       'Der tatsächliche Autostart-Status konnte nicht gespeichert werden. Die importierten Einstellungen sind angewendet; prüfen und speichern Sie den Autostart erneut.'),
                'fr': ('Le démarrage automatique demandé n’a pas pu être confirmé. Vérifiez-le dans l’application et les paramètres système.',
                       'L’état réel du démarrage automatique n’a pas pu être enregistré. Les réglages importés sont appliqués ; vérifiez et enregistrez à nouveau cette option.'),
                'zh': ('无法确认所请求的自动启动设置。请检查应用和系统中的自动启动设置。',
                       '无法保存实际的自动启动状态。导入的设置已应用；请检查自动启动并重新保存该设置。'),
                'pt': ('Não foi possível confirmar a inicialização automática solicitada. Verifique-a no aplicativo e nas configurações do sistema.',
                       'Não foi possível salvar o estado real da inicialização automática. As configurações importadas foram aplicadas; verifique e salve essa opção novamente.'),
                'it': ('Impossibile confermare l’avvio automatico richiesto. Controllalo nell’applicazione e nelle impostazioni di sistema.',
                       'Impossibile salvare lo stato effettivo dell’avvio automatico. Le impostazioni importate sono applicate; controlla e salva nuovamente questa opzione.'),
                'ar': ('تعذّر تأكيد إعداد التشغيل التلقائي المطلوب. تحقّق منه في التطبيق وإعدادات النظام.',
                       'تعذّر حفظ الحالة الفعلية للتشغيل التلقائي. طُبّقت الإعدادات المستوردة؛ تحقّق من التشغيل التلقائي واحفظ هذا الإعداد مجددًا.'),
                'tr': ('İstenen otomatik başlatma ayarı doğrulanamadı. Uygulama ve sistem ayarlarından kontrol edin.',
                       'Gerçek otomatik başlatma durumu kaydedilemedi. İçe aktarılan ayarlar uygulandı; otomatik başlatmayı kontrol edip yeniden kaydedin.'),
                'hi': ('माँगी गई ऑटोस्टार्ट सेटिंग की पुष्टि नहीं हो सकी। ऐप और सिस्टम की सेटिंग में ऑटोस्टार्ट जाँचें।',
                       'ऑटोस्टार्ट की वास्तविक स्थिति सहेजी नहीं जा सकी। आयातित सेटिंग लागू हैं; ऑटोस्टार्ट जाँचकर यह सेटिंग फिर सहेजें।'),
                'id': ('Pengaturan mulai otomatis yang diminta tidak dapat dikonfirmasi. Periksa di aplikasi dan pengaturan sistem.',
                       'Status mulai otomatis yang sebenarnya tidak dapat disimpan. Pengaturan yang diimpor telah diterapkan; periksa dan simpan kembali opsi tersebut.'),
            }
            followup_warnings.append(messages.get(applied_lang, messages['en'])[autostart_warning])
        if refresh_warning:
            followup_warnings.append(settings_text(applied_lang, 'settings_refresh_incomplete'))
        message = settings_text(applied_lang, "settings_imported")
        if followup_warnings:
            message += '\n\n' + '\n\n'.join(followup_warnings)
        return (Path(path), 'warning' if followup_warnings else 'information',
                settings_text(applied_lang, "import_settings"), message)

    def on_history_checkbox_toggled(self, state):
        self.auto_save_setting("history", state)
        if hasattr(self, "history_view_button"):
            self.history_view_button.setEnabled(True)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.hotkeys_mode = False
        from ui_scaling import configure_interface_style
        configure_interface_style()
        self.previous_ocr_engine = None  # Для отката OCR движка при отмене загрузки
        self.previous_translator_engine = None
        self._update_in_progress = False
        self._update_phase = "idle"
        self._update_temp_dir = ""
        self._update_cancel_requested = threading.Event()
        self._update_handoff_lock = threading.Lock()
        self._update_progress = None
        self._update_offer = None
        self._pending_update_source = None
        self._tesseract_install_in_progress = False
        self._tesseract_install_phase = "idle"
        self._tesseract_temp_dir = ""
        self._tesseract_cancel_requested = threading.Event()
        self._tesseract_progress_owner = None
        self._rapidocr_install_in_progress = False
        self._rapidocr_install_phase = "idle"
        self._rapidocr_temp_dir = ""
        self._rapidocr_install_process = None
        self._rapidocr_cancel_requested = threading.Event()
        self._rapidocr_progress_owner = None
        self._easyocr_install_in_progress = False
        self._easyocr_install_phase = "idle"
        self._easyocr_temp_dir = ""
        self._easyocr_install_process = None
        self._easyocr_cancel_requested = threading.Event()
        self._easyocr_progress_owner = None
        self._hymt_install_in_progress = False
        self._hymt_install_phase = "idle"
        self._hymt_temp_dir = ""
        self._hymt_cancel_requested = threading.Event()
        self._language_manager_dialog = None
        self._language_package_task_state = {
            "text": "",
            "percent": None,
            "kind": "idle",
        }
        self.rapidocr_progress = None
        self.easyocr_progress = None
        self.hymt_progress = None
        self._parent_was_topmost_before_tesseract = None
        self.main_layout = QVBoxLayout()
        self.setLayout(self.main_layout)
        self.init_ui()
        self.apply_theme()
        controller = getattr(parent, '_ui_scale_controller', None)
        if controller is not None:
            controller.changed.connect(self._refresh_ui_scale)
            controller.view.before_mouse_release.connect(self._commit_deferred_ui_scale)

    def clear_main_layout(self):
        if self.main_layout is not None:
            while self.main_layout.count():
                item = self.main_layout.takeAt(0)
                widget = item.widget()
                if widget:
                    self._retire_settings_widget(widget)
                elif item.layout():
                    self.clear_nested_layout(item.layout())

    def clear_nested_layout(self, layout):
        if layout is not None:
            while layout.count():
                item = layout.takeAt(0)
                widget = item.widget()
                if widget:
                    self._retire_settings_widget(widget)
                elif item.layout():
                    self.clear_nested_layout(item.layout())

    def _retire_settings_widget(self, widget):
        # Hide before the safe deferred destruction, including proxy children.
        for child in widget.findChildren(QWidget):
            child.hide()
        widget.hide()
        widget.deleteLater()

    def setup_new_layout(self):
        # Scale/screen signals can arrive while a secondary page replaces the form.
        for name in ('history_cards_layout', 'copy_history_cards_layout'):
            layout = getattr(self, name, None)
            if layout is None or sip.isdeleted(layout):
                continue
            pager = getattr(layout, '_history_pager', None)
            if pager is not None and not sip.isdeleted(pager):
                pager.stop()
        self.ui_scale_control = None
        self.ui_scale_value = None
        self.translation_font_control = None
        self.selection_quick_translate_mode_combo = None
        self.clear_main_layout()
        # Clear page references as well as the layout during a rebuild.
        for attribute in (
            "settings_updates_page",
            "settings_game_page",
            "settings_assistant_page",
            "settings_ocr_page",
            "settings_action_panel",
            "settings_page_footer",
            "settings_pages",
        ):
            setattr(self, attribute, None)

    def _ready_engine_inventory(self, refresh=False):
        """Local metadata only; language changes reuse the same installation inventory."""
        from api_providers import configured_engines, VISION_ENGINES, profile
        config = self.parent.config
        key = json.dumps(config.get('api_providers', {}), sort_keys=True, default=str)
        if not refresh and getattr(self, '_ready_inventory_key', None) == key:
            return self._ready_inventory
        local = {'Windows'} if platform_support.supports_windows_ocr() else set()
        if platform_support.IS_MAC:
            local.add('Apple Vision')
        if self._find_available_tesseract_exe():
            local.add('Tesseract')
        if self._rapidocr_runtime_installed():
            local.add(RAPIDOCR_ENGINE_DISPLAY)
        if self._easyocr_runtime_installed():
            local.add(EASYOCR_ENGINE_DISPLAY)
        translators = {key for key, _name, kind in TRANSLATOR_ENGINE_OPTIONS if kind == 'online'}
        import translater
        if translater.argos_installed_translation_pairs_fast():
            translators.add('argos')
        if self._hymt_installed():
            translators.add(HYMT_ENGINE_KEY)
        configured = configured_engines(config)
        translators.update(configured)
        local.update(name for name, provider in VISION_ENGINES.items()
                     if provider in configured and profile(provider, config)['vision'])
        self._ready_inventory_key = key
        self._ready_inventory = (local, translators)
        return self._ready_inventory

    def _refresh_ready_engine_choices(self):
        from engine_center import text as center_text
        from provider_catalog import provider_id
        lang = self.parent.current_interface_language
        local, translators = self._ready_engine_inventory(refresh=True)
        color = '#f4f6fb' if self.parent.current_theme != 'Светлая' else '#202124'
        with QtCore.QSignalBlocker(self.ocr_engine_combo), QtCore.QSignalBlocker(self.translator_combo):
            _populate_grouped_ocr_combo(self.ocr_engine_combo, lang, color, local, ready_only=True)
            self._translator_engines = _populate_grouped_translator_combo(
                self.translator_combo, lang, color, translators, ready_only=True)
            self.ocr_engine_combo.setCurrentIndex(self.ocr_engine_combo.findData(self.parent.config.get('ocr_engine')))
            self.translator_combo.setCurrentIndex(self.translator_combo.findData(provider_id(self.parent.config.get('translator_engine'))))
            for combo in (self.ocr_engine_combo, self.translator_combo):
                combo.setPlaceholderText(center_text(lang, 'select'))
                combo.setToolTip(tooltip_text(center_text(lang, 'ready_help')))
        self._game_language_controls_verified = False
        self._verify_game_language_controls()
        refresh_hotkeys = getattr(self.parent, '_refresh_hotkey_language_controls', None)
        if callable(refresh_hotkeys):
            refresh_hotkeys()

    def init_ui(self):
        if self._update_in_progress and getattr(self, 'settings_pages', None) is not None:
            return
        # Every visit starts from the compact general page.  Remembering page
        # 2/3 made Settings appear empty or unfamiliar on the next opening.
        page_to_restore = 0
        self.setup_new_layout()
        self.hotkeys_mode = False
        self._secondary_view_kind = None
        self.secondary_view_shell = None
        # Navigation attaches to the title bar; only its own layout pads text.
        self.main_layout.setContentsMargins(5, 0, 5, 5)
        # Five general rows must finish clearly above the fixed action panel.
        # An 8px gap plus 38px rows produced a 46px rhythm and let the final
        # checkbox run into the buttons in the real embedded viewport.
        self.main_layout.setSpacing(4)
        # The stack receives the space left below the attached navigation.
        self.main_layout.setAlignment(Qt.AlignTop)
        lang = self.parent.current_interface_language
        self._ui_language = lang
        self._game_language_controls_verified = False

        # --- ГРУППА ЧЕКБОКСОВ ---
        # The layout margin already supplies the intended 5px top inset.

        # One checkbox size across every page; nine OCR rows must also fit the
        # fixed settings viewport without hiding the last option.
        fixed_height = 25
        engine_combo_width = 180
        engine_control_height = 28
        # Three joined action rows must fit above the pager in the real
        # 672x334 settings viewport. At 36px Qt overlaps the rows and paints
        # over their lower borders; 31px keeps every frame intact.
        action_button_height = 29

        # --- СТРОКА 1: Запускать вместе с ОС + Движок OCR ---
        # One grid owns the three selector rows. Separate horizontal layouts
        # with 300px checkbox minima and 90px labels overflowed with Linux
        # fonts; the shared columns measure their current translated content.
        form_grid = QGridLayout()
        form_grid.setContentsMargins(0, 0, 0, 0)
        form_grid.setHorizontalSpacing(8)
        form_grid.setVerticalSpacing(2)
        form_grid.setColumnStretch(0, 1)
        self.settings_form_grid = form_grid
        self.autostart_checkbox = QCheckBox(settings_text(lang, "autostart"))
        self.autostart_checkbox.setChecked(self.parent.config.get("autostart", False))
        self.autostart_checkbox.clicked.connect(self.switch_startup)
        self.autostart_checkbox.setStyleSheet("margin:0; padding:0;")
        self.autostart_checkbox.setFixedHeight(fixed_height)
        form_grid.addWidget(self.autostart_checkbox, 0, 0)

        # Правые блоки обеих строк имеют одинаковую высоту и разметку.
        # Кнопка удаления живёт в расширенной правой секции самого списка.
        self.ocr_engine_label = QLabel("OCR:")
        self.ocr_engine_label.setStyleSheet("margin:0; padding:0;")
        self.ocr_engine_label.setFixedHeight(engine_control_height)
        self.ocr_engine_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        # Same drop-down behaviour as the other two pickers: the list opens
        # below the field instead of covering it.
        self.ocr_engine_combo = DropDownCombo()
        engine_group_color = (
            "#f4f6fb" if self.parent.current_theme != "Светлая" else "#202124"
        )
        installed_ocr_engines, installed_translator_engines = self._ready_engine_inventory()
        _populate_grouped_ocr_combo(
            self.ocr_engine_combo,
            lang,
            engine_group_color,
            installed_engines=installed_ocr_engines,
            ready_only=True,
        )
        default_engine = platform_support.default_ocr_engine()
        current_engine = self.parent.config.get("ocr_engine", default_engine)
        idx = self.ocr_engine_combo.findText(current_engine, Qt.MatchFixedString)
        if idx >= 0:
            self.ocr_engine_combo.setCurrentIndex(idx)
        else:
            self.ocr_engine_combo.setCurrentIndex(-1)
        from engine_center import text as center_text
        self.ocr_engine_combo.setPlaceholderText(center_text(lang, 'select'))

        self.ocr_engine_combo.currentTextChanged.connect(self.handle_ocr_engine_change)
        self._apply_engine_combo_style(self.ocr_engine_combo)
        self.ocr_engine_combo.setFixedWidth(engine_combo_width)
        self.ocr_engine_combo.setFixedHeight(engine_control_height)
        form_grid.addWidget(self.ocr_engine_label, 0, 1, Qt.AlignVCenter)
        form_grid.addWidget(self.ocr_engine_combo, 0, 2, Qt.AlignVCenter)

        # Each popup item has its own concise explanation.  Avoid one giant
        # native tooltip covering most of the fixed settings window.
        ocr_picker_help = {
            "en": "Choose an OCR engine. Missing engines can be installed when selected.",
            "ru": "Выберите OCR. Отсутствующий движок можно установить после выбора.",
            "es": "Elige un OCR. Los motores que faltan se pueden instalar al elegirlos.",
            "de": "OCR-Engine wählen. Fehlende Engines können danach installiert werden.",
            "fr": "Choisissez un OCR. Un moteur manquant peut ensuite être installé.",
            "zh": "选择 OCR；缺少的引擎可在选择后安装。",

            'pt': 'Escolha um mecanismo de OCR. Motores ausentes podem ser instalados quando selecionados.',
            'it': 'Scegli un motore OCR. I motori mancanti possono essere installati quando selezionati.',

            'ar': 'اختر محركًا للتعرف على النص. يمكن تثبيت المحركات الناقصة عند اختيارها.',

            'tr': 'OCR motoru seçin. Eksik motorlar seçildiğinde kurulabilir.',
            'hi': 'OCR इंजन चुनें। जो इंस्टॉल नहीं हैं उन्हें चुनकर इंस्टॉल करें।',
            'id': 'Pilih mesin OCR. Mesin yang belum ada dapat dipasang saat dipilih.',
        }
        self.ocr_engine_combo.setToolTip(tooltip_text(center_text(lang, 'ready_help')))
        self.ocr_engine_label.setToolTip(self.ocr_engine_combo.toolTip())

        # --- СТРОКА 2: Запускать в режиме тень + Переводчик ---
        self.start_minimized_checkbox = QCheckBox(settings_text(lang, "start_minimized"))
        self.start_minimized_checkbox.setChecked(self.parent.config.get("start_minimized", False))
        self.start_minimized_checkbox.toggled.connect(self._on_start_minimized_toggled)
        self.start_minimized_checkbox.setStyleSheet("margin:0; padding:0;")
        self.start_minimized_checkbox.setFixedHeight(fixed_height)
        form_grid.addWidget(self.start_minimized_checkbox, 1, 0)

        # Блок переводчика повторяет ту же сетку, чтобы колонки не сдвигались.
        self.translator_engine_label = QLabel(settings_text(lang, "translator_label"))
        self.translator_engine_label.setStyleSheet("margin:0; padding:0;")
        self.translator_engine_label.setFixedHeight(engine_control_height)
        self.translator_engine_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.translator_combo = DropDownCombo()
        self._translator_engines = _populate_grouped_translator_combo(
            self.translator_combo,
            lang,
            engine_group_color,
            installed_engines=installed_translator_engines,
            ready_only=True,
        )

        current_tr = self.parent.config.get("translator_engine", "Google").lower()
        try:
            idx = self._translator_engines.index(current_tr)
        except ValueError:
            idx = -1
        self.translator_combo.setCurrentIndex(idx)
        self.translator_combo.setPlaceholderText(center_text(lang, 'select'))
        self.translator_combo.currentIndexChanged.connect(self._on_translator_changed)
        self._apply_engine_combo_style(self.translator_combo)
        self.translator_combo.setFixedWidth(engine_combo_width)
        self.translator_combo.setFixedHeight(engine_control_height)
        form_grid.addWidget(self.translator_engine_label, 1, 1, Qt.AlignVCenter)
        form_grid.addWidget(self.translator_combo, 1, 2, Qt.AlignVCenter)

        translator_picker_help = {
            "en": "Online providers need internet. Installed offline providers are listed separately.",
            "ru": "Онлайн-переводчикам нужен интернет. Установленные офлайн-пакеты показаны отдельно.",
            "es": "Los proveedores online necesitan internet; los offline instalados aparecen aparte.",
            "de": "Online-Anbieter benötigen Internet; installierte Offline-Anbieter stehen separat.",
            "fr": "Les services en ligne nécessitent Internet ; les moteurs hors ligne installés sont séparés.",
            "zh": "在线服务需要网络；已安装的离线翻译器会单独显示。",

            'pt': ('Provedores online precisam de internet. Os provedores off-line instalados são listados '
             'separadamente.'),
            'it': ('I fornitori online hanno bisogno di Internet. I provider offline installati sono elencati '
             'separatamente.'),

            'ar': 'تتطلب الخدمات عبر الإنترنت اتصالًا. تُعرض الخدمات المثبتة التي تعمل دون اتصال بشكل منفصل.',

            'tr': 'Çevrimiçi sağlayıcılar internet gerektirir. Kurulu çevrimdışı sağlayıcılar ayrı listelenir.',
            'hi': 'ऑनलाइन प्रदाता को इंटरनेट चाहिए। इंस्टॉल ऑफ़लाइन प्रदाता अलग दिखते हैं।',
            'id': 'Penyedia daring memerlukan internet. Penyedia luring terpasang ditampilkan terpisah.',
        }
        picker_help = center_text(lang, 'ready_help')
        self.translator_combo.setToolTip(tooltip_text(picker_help))
        self.translator_engine_label.setToolTip(tooltip_text(picker_help))

        # --- Подготовим кнопку обновления (перенесена в группу кнопок ниже) ---
        # Убрали из этой строки

        # --- Остальные чекбоксы (start_minimized уже добавлен выше) ---

        # --- СТРОКА 3: автокопирование + поведение окна результата ---
        # Не оставляем пустую строку в левой колонке: третий основной чекбокс
        # продолжает последовательность, а управление результатом остаётся
        # выровнено с OCR и переводчиком справа.
        self.copy_translated_checkbox = QCheckBox(settings_text(lang, "copy_translated_text"))
        self.copy_translated_checkbox.setChecked(self.parent.config.get("copy_translated_text", False))
        self.copy_translated_checkbox.toggled.connect(
            lambda state: self.auto_save_setting("copy_translated_text", state)
        )
        self.copy_translated_checkbox.setStyleSheet("margin:0; padding:0;")
        self.copy_translated_checkbox.setFixedHeight(fixed_height)
        form_grid.addWidget(self.copy_translated_checkbox, 2, 0)

        self.result_window_label = QLabel(settings_text(lang, "result_window_label"))
        self.result_window_label.setStyleSheet("margin:0; padding:0;")
        self.result_window_label.setFixedHeight(engine_control_height)
        self.result_window_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        # Ленивый импорт для избежания циклического импорта
        from main import RESULT_WINDOW_MODES, result_window_hidden_modes

        hidden_modes = set(result_window_hidden_modes(self.parent.config))
        # A drop-down keeps this row consistent with the two engine pickers
        # above it. The three actions are independent switches, so each row in
        # the list carries its own check box rather than being a single choice.
        self.result_window_control = ResultWindowModeCombo(
            RESULT_WINDOW_MODES,
            {mode: settings_text(lang, f"result_window_row_{mode}")
             for mode in RESULT_WINDOW_MODES},
            {
                "all": settings_text(lang, "result_window_summary_all"),
                "none": settings_text(lang, "result_window_summary_none"),
                "on": settings_text(lang, "result_window_summary_on"),
                "off": settings_text(lang, "result_window_summary_off"),
                "count": settings_text(lang, "result_window_summary_count"),
            },
            dark=self.parent.current_theme != "Светлая",
            short_labels={mode: settings_text(lang, f"result_window_mode_{mode}")
                          for mode in RESULT_WINDOW_MODES},
            header=settings_text(lang, "result_window_modes_header"),
            header_color="#f4f6fb" if self.parent.current_theme != "Светлая" else "#202124",
            footer=settings_text(lang, 'result_window_footer'),
        )
        self.result_window_control.setObjectName("resultWindowModes")
        self.result_window_control.setFixedSize(engine_combo_width, engine_control_height)
        self.result_window_control.setCursor(Qt.PointingHandCursor)
        for mode in RESULT_WINDOW_MODES:
            item = self.result_window_control._item(mode)
            if item is not None:
                item.setToolTip(settings_text(lang, f"result_window_mode_{mode}_tooltip"))
        # Checked means exactly what it looks like: this action SHOWS the
        # window. The persisted setting stores the inverse for backwards
        # compatibility with existing configurations.
        self.result_window_control.set_checked_modes(
            [mode for mode in RESULT_WINDOW_MODES if mode not in hidden_modes]
        )
        self.result_window_control.modes_changed.connect(self._save_result_window_modes)
        self.result_window_control.installEventFilter(self)

        self._apply_engine_combo_style(self.result_window_control)
        # The popup is a top-level widget of its own, so it misses the sweep
        # install_accent_controls() does over this window — and apply_theme()
        # runs before this control exists. Style it here, at its source.
        install_accent_controls(
            self.result_window_control.view(),
            dark=self.parent.current_theme != "Светлая",
        )
        self.result_window_control.setAccessibleName(settings_text(lang, "result_window_label"))
        # Sets both the tooltip and the accessible description, and keeps the
        # list of enabled actions in them as the rows are toggled.
        self.result_window_control.set_help_text(settings_text(lang, "result_window_tooltip"))
        self.result_window_label.setToolTip(tooltip_text(settings_text(lang, "result_window_tooltip")))

        form_grid.addWidget(self.result_window_label, 2, 1, Qt.AlignVCenter)
        form_grid.addWidget(self.result_window_control, 2, 2, Qt.AlignVCenter)
        self.main_layout.addLayout(form_grid)

        # Остальные чекбоксы
        self.copy_history_checkbox = QCheckBox(settings_text(lang, "copy_history"))
        self.copy_history_checkbox.setChecked(self.parent.config.get("copy_history", True))
        self.copy_history_checkbox.toggled.connect(lambda state: self.auto_save_setting("copy_history", state))
        self.copy_history_checkbox.setStyleSheet("margin:0; padding:0;")
        self.copy_history_checkbox.setFixedHeight(fixed_height)
        form_grid.addWidget(self.copy_history_checkbox, 3, 0, alignment=Qt.AlignLeft)

        self.history_checkbox = QCheckBox(settings_text(lang, "history"))
        self.history_checkbox.setChecked(self.parent.config.get("history", True))
        self.history_checkbox.toggled.connect(self.on_history_checkbox_toggled)
        self.history_checkbox.setStyleSheet("margin:0; padding:0;")
        self.history_checkbox.setFixedHeight(fixed_height)
        form_grid.addWidget(self.history_checkbox, 4, 0, alignment=Qt.AlignLeft)

        self.button_tooltips_checkbox = QCheckBox(settings_text(lang, "button_hover_tips"))
        self.button_tooltips_checkbox.setChecked(
            self.parent.config.get("button_tooltips_enabled", True) is True
        )
        self.button_tooltips_checkbox.toggled.connect(
            lambda enabled: self.auto_save_setting("button_tooltips_enabled", bool(enabled))
        )
        self.button_tooltips_checkbox.setStyleSheet("margin:0; padding:0;")
        self.button_tooltips_checkbox.setFixedHeight(fixed_height)
        form_grid.addWidget(self.button_tooltips_checkbox, 5, 0, alignment=Qt.AlignLeft)

        self.replace_select_all_checkbox = QCheckBox(settings_text(lang, "replace_select_all"))
        self.replace_select_all_checkbox.setChecked(self.parent.config.get("replace_selection_select_all") is True)
        self.replace_select_all_checkbox.setToolTip(tooltip_text(settings_text(lang, "replace_select_all_hint")))
        self.replace_select_all_checkbox.setAccessibleDescription(settings_text(lang, "replace_select_all_hint"))
        self.replace_select_all_checkbox.setStyleSheet("margin:0; padding:0;")
        self.replace_select_all_checkbox.setFixedHeight(fixed_height)
        self.replace_select_all_checkbox.setEnabled(not platform_support.IS_LINUX)
        self.replace_select_all_checkbox.toggled.connect(
            lambda state: self.auto_save_setting("replace_selection_select_all", bool(state)))
        form_grid.addWidget(self.replace_select_all_checkbox, 6, 0, alignment=Qt.AlignLeft)

        self.ui_scale_label = QLabel(settings_text(lang, 'ui_scale_caption'))
        self.ui_scale_label.setObjectName('uiScaleLabel')
        self.ui_scale_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.ui_scale_label.setFixedHeight(engine_control_height)
        self.ui_scale_control = QWidget()
        self.ui_scale_control.setObjectName('uiScaleControl')
        self.ui_scale_control.setFixedSize(engine_combo_width, engine_control_height)
        scale_outer = QHBoxLayout(self.ui_scale_control)
        scale_outer.setContentsMargins(0, 0, 0, 0)
        self.ui_scale_value = ScalePercentEdit()
        self.ui_scale_field = StepperFrame(self.ui_scale_value, dark=self.parent.current_theme != 'Светлая', font_size=14)
        self.ui_scale_field.setObjectName('uiScaleField')
        scale_outer.addWidget(self.ui_scale_field)
        self.ui_scale_decrease = self.ui_scale_field.decrease
        self.ui_scale_increase = self.ui_scale_field.increase
        for button, name, direction in (
            (self.ui_scale_decrease, 'uiScaleDecrease', -1),
            (self.ui_scale_increase, 'uiScaleIncrease', 1),
        ):
            button.setObjectName(name)
            description = settings_text(lang, 'ui_scale_decrease' if direction < 0 else 'ui_scale_increase')
            button.setAccessibleName(description)
            button.setToolTip(tooltip_text(f'{description} ({SCALE_STEP}%)'))
            button.clicked.connect(lambda checked=False, step=direction, anchor=button: self._step_ui_scale(step, anchor))
        self.ui_scale_value.setText(f'{DEFAULT_SCALE}%')
        self.ui_scale_value.setObjectName('uiScaleValue')
        self.ui_scale_value.setAccessibleName(settings_text(lang, 'ui_scale'))
        self.ui_scale_value.setToolTip(tooltip_text(settings_text(lang, 'ui_scale_edit_hint')))
        self.ui_scale_value.editingFinished.connect(self._commit_ui_scale)
        self.ui_scale_value.textEdited.connect(lambda text: self._refresh_ui_scale_buttons())
        self.ui_scale_value.cancel_requested.connect(self._refresh_ui_scale)
        self.ui_scale_value.step_requested.connect(lambda step: self._step_ui_scale(step, self.ui_scale_value))
        self.ui_scale_label.setBuddy(self.ui_scale_value)
        form_grid.addWidget(self.ui_scale_label, 3, 1, Qt.AlignVCenter)
        form_grid.addWidget(self.ui_scale_control, 3, 2, Qt.AlignVCenter)
        scale_tooltip = tooltip_text(settings_text(lang, 'ui_scale_hint'))
        self.ui_scale_control.setToolTip(scale_tooltip)
        self.ui_scale_label.setToolTip(scale_tooltip)
        self._refresh_ui_scale()

        self.translation_font_label = QLabel(settings_text(lang, "translation_result_font_label"))
        self.translation_font_label.setStyleSheet("margin:0; padding:0;")
        self.translation_font_label.setFixedHeight(engine_control_height)
        self.translation_font_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        from main import (
            TRANSLATION_RESULT_FONT_SIZE_KEYS,
            normalize_translation_result_font_size,
        )
        self.translation_font_control = ChoiceStepper(
            [(key, settings_text(lang, f'translation_result_font_{key}'))
             for key in TRANSLATION_RESULT_FONT_SIZE_KEYS],
            dark=self.parent.current_theme != 'Светлая', font_size=14)
        self.translation_font_control.setObjectName("translationResultFontSize")
        saved_font = normalize_translation_result_font_size(
            self.parent.config.get("translation_result_font_size")
        )
        self.translation_font_control.setValue(saved_font)
        self.translation_font_control.setFixedSize(engine_combo_width, engine_control_height)
        self.translation_font_control.setAccessibleName(settings_text(lang, "translation_result_font_label"))
        self.translation_font_control.editor.setAccessibleName(settings_text(lang, "translation_result_font_label"))
        font_tooltip = tooltip_text(settings_text(lang, "translation_result_font_tooltip"))
        self.translation_font_control.setAccessibleDescription(settings_text(lang, "translation_result_font_tooltip"))
        for button, direction in ((self.translation_font_control.decrease, 'decrease'),
                                  (self.translation_font_control.increase, 'increase')):
            hint = settings_text(lang, f'translation_result_font_{direction}')
            button.setAccessibleName(hint)
            button.setToolTip(tooltip_text(hint))
        self.translation_font_label.setToolTip(font_tooltip)
        self.translation_font_label.setBuddy(self.translation_font_control)
        self.translation_font_preview = QLabel(settings_text(lang, "translation_result_font_sample"))
        self.translation_font_preview.setObjectName("translationResultFontPreview")
        # The two reserved rows also fit scripts with taller fallback glyphs.
        self.translation_font_preview.setFixedWidth(engine_combo_width)
        self.translation_font_preview.setMinimumHeight(40)
        self.translation_font_preview.setAlignment(Qt.AlignCenter)
        self.translation_font_preview.setToolTip(font_tooltip)
        self._refresh_translation_font_preview()
        self.translation_font_control.valueChanged.connect(
            self._set_translation_result_font_size
        )
        form_grid.addWidget(self.translation_font_label, 4, 1, Qt.AlignVCenter)
        form_grid.addWidget(self.translation_font_control, 4, 2, Qt.AlignVCenter)
        form_grid.addWidget(self.translation_font_preview, 5, 2, 2, 1, Qt.AlignVCenter)

        # Companion preferences have their own page, not a hidden general row.
        from assistant_text import assistant_text

        # Чекбокс "Не сворачивать при OCR"
        self.keep_visible_checkbox = QCheckBox(settings_text(lang, "keep_visible_on_ocr"))
        self.keep_visible_checkbox.setChecked(self.parent.config.get("keep_visible_on_ocr", False))
        self.keep_visible_checkbox.toggled.connect(lambda state: self.auto_save_setting("keep_visible_on_ocr", state))
        self.keep_visible_checkbox.setStyleSheet("margin:0; padding:0;")
        self.keep_visible_checkbox.setFixedHeight(fixed_height)
        self.main_layout.addWidget(self.keep_visible_checkbox, alignment=Qt.AlignLeft)

        # Последний чекбокс в фиксированном окне: заморозка экрана при OCR
        self.freeze_screen_checkbox = QCheckBox(settings_text(lang, "freeze_screen_on_ocr"))
        self.freeze_screen_checkbox.setChecked(self.parent.config.get("freeze_screen_on_ocr", False))
        self.freeze_screen_checkbox.toggled.connect(lambda state: self.auto_save_setting("freeze_screen_on_ocr", state))
        self.freeze_screen_checkbox.setStyleSheet("margin:0; padding:0;")
        self.freeze_screen_checkbox.setFixedHeight(fixed_height)
        self.main_layout.addWidget(self.freeze_screen_checkbox, alignment=Qt.AlignLeft)

        # --- конец блока чекбоксов ---

        # All three action rows share one grid. Separate horizontal layouts
        # round a width that is not divisible by three independently, which
        # made their vertical dividers disagree by one pixel. A single grid
        # owns every column boundary and removes the gaps between the rows.
        self.settings_action_panel = QWidget(self)
        self.settings_action_panel.setObjectName("settingsActionPanel")
        self.settings_action_panel.setAttribute(Qt.WA_StyledBackground, True)
        self.settings_action_panel.setFixedHeight(action_button_height * 3 + 4)
        action_grid = QGridLayout(self.settings_action_panel)
        # The panel owns the complete outer frame. One-pixel layout gaps are
        # the internal dividers, so no child can paint over a neighbour's or
        # the panel's lower border after a language/theme rebuild.
        action_grid.setContentsMargins(1, 1, 1, 1)
        # With two 1px outer margins the fixed panel's inner width divides
        # exactly into three columns. A layout gap consumed an extra two pixels
        # and made the right column one pixel wider after every rebuild.
        action_grid.setHorizontalSpacing(0)
        action_grid.setVerticalSpacing(1)
        for column in range(3):
            action_grid.setColumnStretch(column, 1)

        # Левая кнопка - закругление слева (фиолетовая)
        self.clear_cache_btn = OpticallyCenteredPushButton(settings_text(lang, "clear_cache"))
        self.clear_cache_btn.setObjectName("settingsClearCacheButton")
        self.clear_cache_btn.setStyleSheet("")
        self.clear_cache_btn.setFixedHeight(action_button_height)
        self.clear_cache_btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.clear_cache_btn.clicked.connect(self.clear_all_cache)
        action_grid.addWidget(self.clear_cache_btn, 0, 0)

        # Средняя кнопка - без закругления (красная - сброс)
        self.reset_btn = OpticallyCenteredPushButton(settings_text(lang, "reset"))
        self.reset_btn.setObjectName("settingsResetButton")
        self.reset_btn.setStyleSheet("")
        self.reset_btn.setFixedHeight(action_button_height)
        self.reset_btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.reset_btn.clicked.connect(self.reset_settings)
        action_grid.addWidget(self.reset_btn, 0, 1)

        # Правая кнопка - закругление справа (фиолетовая - обновление)
        self.update_btn = OpticallyCenteredPushButton(settings_text(lang, "update"))
        self.update_btn.setObjectName("settingsUpdateButton")
        self.update_btn.setStyleSheet("")
        self.update_btn.setFixedHeight(action_button_height)
        self.update_btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.update_btn.clicked.connect(self.check_for_updates)
        action_grid.addWidget(self.update_btn, 0, 2)

        # --- ГРУППА КНОПОК: OCR languages | Hotkeys ---

        self.ocr_languages_btn = OpticallyCenteredPushButton(settings_text(lang, "ocr_language_packs"))
        self.ocr_languages_btn.setObjectName("settingsLanguagePackagesButton")
        self.ocr_languages_btn.clicked.connect(self.show_ocr_packages)
        self.ocr_languages_btn.setToolTip(tooltip_text(settings_text(lang, "manage_ocr_languages")))
        self.ocr_languages_btn.setStyleSheet("")
        self.ocr_languages_btn.setFixedHeight(action_button_height)
        self.ocr_languages_btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self._apply_language_package_task_status()
        action_grid.addWidget(self.ocr_languages_btn, 1, 0)

        # --- ГРУППА КНОПОК (расширенные для полного текста) ---
        self.hotkeys_button = OpticallyCenteredPushButton(settings_text(lang, "hotkeys"))
        self.hotkeys_button.setObjectName("settingsHotkeysButton")
        self.hotkeys_button.clicked.connect(self.show_hotkeys_screen)
        # Hotkeys: текст еще выше
        self.hotkeys_button.setStyleSheet("")
        self.hotkeys_button.setFixedHeight(action_button_height)
        self.hotkeys_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.translation_history_btn = OpticallyCenteredPushButton(
            settings_text(lang, "translation_history_button")
        )
        self.translation_history_btn.setObjectName("settingsTranslationHistoryButton")
        self.translation_history_btn.clicked.connect(self.show_history_view)
        self.translation_history_btn.setStyleSheet("")
        self.translation_history_btn.setFixedHeight(action_button_height)
        self.translation_history_btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        action_grid.addWidget(self.translation_history_btn, 1, 2)

        # --- Нижняя строка без вертикального разреза ---

        self.copy_history_btn = OpticallyCenteredPushButton(settings_text(lang, "copy_history_button"))
        self.copy_history_btn.setObjectName("settingsCopyHistoryButton")
        self.copy_history_btn.clicked.connect(self.show_copy_history_view)
        # Copy history lives beside translation history in the upper tools row.
        self.copy_history_btn.setStyleSheet("")
        self.copy_history_btn.setFixedHeight(action_button_height)
        self.copy_history_btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

        action_grid.addWidget(self.copy_history_btn, 1, 1)
        self.hotkeys_button.setStyleSheet("")
        self.hotkeys_button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        action_grid.addWidget(self.hotkeys_button, 2, 0, 1, 3)

        # --- Page 2: OCR behaviour and updates ---
        # Keep this as one clean page.  The fixed 700x400 window does not have
        # enough horizontal room for a second settings form beside it without
        # truncating both columns.
        self.settings_updates_page = QWidget(self)
        self.settings_updates_page.setObjectName("settingsUpdatesPage")
        self.settings_updates_page.setAttribute(Qt.WA_StyledBackground, True)
        updates_layout = QVBoxLayout(self.settings_updates_page)
        updates_layout.setContentsMargins(0, 0, 0, 0)
        updates_layout.setSpacing(2)
        updates_layout.setAlignment(Qt.AlignTop)
        page_checkbox_height = fixed_height

        # These controls belong together: they all change what happens while
        # the user is selecting an OCR region. Move the existing widgets from
        # page one instead of creating duplicate settings with divergent state.
        for checkbox in (self.keep_visible_checkbox, self.freeze_screen_checkbox):
            self.main_layout.removeWidget(checkbox)
            checkbox.setParent(self.settings_updates_page)
            checkbox.setObjectName("settingsPageCheckbox")
            checkbox.setStyleSheet("margin:0; padding:0;")
            checkbox.setFixedHeight(page_checkbox_height)
            updates_layout.addWidget(checkbox, alignment=Qt.AlignLeft)

        self.dim_screen_during_ocr_checkbox = QCheckBox(
            settings_text(lang, "dim_screen_during_ocr"), self.settings_updates_page
        )
        self.dim_screen_during_ocr_checkbox.setChecked(
            bool(self.parent.config.get("dim_screen_during_ocr", False))
        )
        self.dim_screen_during_ocr_checkbox.setStyleSheet(
            "margin:0; padding:0;"
        )
        self.dim_screen_during_ocr_checkbox.setObjectName("settingsPageCheckbox")
        self.dim_screen_during_ocr_checkbox.setFixedHeight(page_checkbox_height)
        dim_tooltip = settings_text(lang, "ocr_dim_strength_tooltip")
        self.dim_screen_during_ocr_checkbox.setToolTip(tooltip_text(dim_tooltip))

        dim_row = QHBoxLayout()
        dim_row.setContentsMargins(0, 0, 0, 0)
        dim_row.setSpacing(8)
        dim_row.addWidget(
            self.dim_screen_during_ocr_checkbox,
            alignment=Qt.AlignLeft | Qt.AlignVCenter,
        )
        dim_row.addStretch(1)
        try:
            dim_strength = int(self.parent.config.get("ocr_dim_strength", 60))
        except (TypeError, ValueError):
            dim_strength = 60
        dim_strength = max(0, min(80, dim_strength))
        self.ocr_dim_strength_control = NumericStepper(dark=self.parent.current_theme != 'Светлая')
        self.ocr_dim_strength_control.setObjectName('ocrDimStrengthControl')
        self.ocr_dim_strength_control.setRange(0, 80)
        self.ocr_dim_strength_control.setSingleStep(5)
        self.ocr_dim_strength_control.setSuffix('%')
        self.ocr_dim_strength_control.setValue(dim_strength)
        self.ocr_dim_strength_control.setFixedSize(180, 28)
        self.ocr_dim_strength_control.setToolTip(tooltip_text(dim_tooltip))
        self.ocr_dim_strength_control.setAccessibleName(settings_text(lang, 'dim_screen_during_ocr'))
        self.ocr_dim_strength_control.valueChanged.connect(self._save_ocr_dim_strength)
        dim_row.addWidget(self.ocr_dim_strength_control, alignment=Qt.AlignVCenter)
        updates_layout.addLayout(dim_row)
        self.dim_screen_during_ocr_checkbox.toggled.connect(
            self._set_ocr_dimming_enabled
        )
        self.ocr_dim_strength_control.setEnabled(
            self.dim_screen_during_ocr_checkbox.isChecked()
        )

        self.restore_clipboard_checkbox = QCheckBox(
            settings_text(lang, "restore_clipboard_after_selection"),
            self.settings_updates_page,
        )
        self.restore_clipboard_checkbox.setChecked(
            bool(self.parent.config.get("restore_clipboard_after_selection", False))
        )
        self.restore_clipboard_checkbox.setToolTip(
            tooltip_text(settings_text(lang, "restore_clipboard_tooltip"))
        )
        self.restore_clipboard_checkbox.setStyleSheet(
            "margin:0; padding:0;"
        )
        self.restore_clipboard_checkbox.setObjectName("settingsPageCheckbox")
        self.restore_clipboard_checkbox.setFixedHeight(page_checkbox_height)
        self.restore_clipboard_checkbox.toggled.connect(
            lambda state: self.auto_save_setting(
                "restore_clipboard_after_selection", bool(state)
            )
        )
        updates_layout.addWidget(self.restore_clipboard_checkbox, alignment=Qt.AlignLeft)

        self.copy_notification_checkbox = QCheckBox(
            settings_text(lang, "copy_notification"), self.settings_updates_page
        )
        self.copy_notification_checkbox.setChecked(
            bool(self.parent.config.get("notifications", False))
        )
        self.copy_notification_checkbox.setToolTip(
            tooltip_text(settings_text(lang, "copy_notification_tooltip"))
        )
        self.copy_notification_checkbox.setStyleSheet(
            "margin:0; padding:0;"
        )
        self.copy_notification_checkbox.setObjectName("settingsPageCheckbox")
        self.copy_notification_checkbox.setFixedHeight(page_checkbox_height)
        def set_copy_notifications(checked):
            if self.auto_save_setting("notifications", bool(checked)) is False:
                return
            if checked:
                preview = getattr(self.parent, '_preview_copy_notification', None)
                if callable(preview):
                    preview()
            else:
                notice = getattr(self.parent, '_copy_notice', None)
                if notice is not None:
                    notice.hide()
        self.copy_notification_checkbox.toggled.connect(set_copy_notifications)
        updates_layout.addWidget(
            self.copy_notification_checkbox, alignment=Qt.AlignLeft
        )

        self.update_check_on_launch_checkbox = QCheckBox(
            settings_text(lang, "update_check_on_launch")
        )
        self.update_check_on_launch_checkbox.setChecked(
            bool(self.parent.config.get("update_check_on_launch", True))
        )
        self.update_check_on_launch_checkbox.toggled.connect(
            lambda state: self.auto_save_setting("update_check_on_launch", bool(state))
        )
        self.update_check_on_launch_checkbox.setStyleSheet(
            "margin:0; padding:0;"
        )
        self.update_check_on_launch_checkbox.setObjectName("settingsPageCheckbox")
        self.update_check_on_launch_checkbox.setFixedHeight(page_checkbox_height)
        updates_layout.addWidget(
            self.update_check_on_launch_checkbox,
            alignment=Qt.AlignLeft | Qt.AlignVCenter,
        )

        self.settings_transfer_panel = QWidget(self.settings_updates_page)
        self.settings_transfer_panel.setObjectName("settingsTransferPanel")
        self.settings_transfer_panel.setAttribute(Qt.WA_StyledBackground, True)
        self.settings_transfer_panel.setFixedHeight(action_button_height + 2)
        transfer_row = QGridLayout(self.settings_transfer_panel)
        transfer_row.setContentsMargins(1, 1, 1, 1)
        transfer_row.setHorizontalSpacing(0)
        transfer_row.setVerticalSpacing(0)
        for column in range(3):
            transfer_row.setColumnStretch(column, 1)

        self.export_settings_btn = OpticallyCenteredPushButton(
            settings_text(lang, "export_settings"), self.settings_updates_page
        )
        self.export_settings_btn.setObjectName("settingsTransferButton")
        self.export_settings_btn.setToolTip(
            tooltip_text(settings_text(lang, "export_settings_tooltip"))
        )
        self.export_settings_btn.clicked.connect(self.request_export_settings)

        self.import_settings_btn = OpticallyCenteredPushButton(
            settings_text(lang, "import_settings"), self.settings_updates_page
        )
        self.import_settings_btn.setObjectName("settingsTransferButton")
        self.import_settings_btn.setToolTip(
            tooltip_text(settings_text(lang, "import_settings_tooltip"))
        )
        self.import_settings_btn.clicked.connect(self.request_import_settings)

        self.create_bug_report_btn = OpticallyCenteredPushButton(
            settings_text(lang, "create_bug_report"), self.settings_updates_page
        )
        self.create_bug_report_btn.setObjectName("settingsBugReportButton")
        self.create_bug_report_btn.setToolTip(
            tooltip_text(settings_text(lang, "bug_report_tooltip"))
        )
        self.create_bug_report_btn.clicked.connect(
            self._create_bug_report_from_settings
        )
        for column, button in enumerate((
            self.export_settings_btn,
            self.import_settings_btn,
            self.create_bug_report_btn,
        )):
            button.setProperty("secondaryActionColumn", column)
            button.setFixedHeight(action_button_height)
            button.setMinimumWidth(0)
            # Ignore translated size hints: all three buttons own exactly one
            # third of the fixed-width row in every interface language.
            button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            transfer_row.addWidget(button, 0, column)
        updates_layout.addStretch(1)
        updates_layout.addWidget(self.settings_transfer_panel)
        self.settings_updates_page.hide()

        # --- Page 3: dynamic translation ---
        # Dynamic translation has one predictable workflow: replace text in
        # one or more areas selected by the user.
        self.settings_game_page = QWidget(self)
        self.settings_game_page.setObjectName("settingsGamePage")
        self.settings_game_page.setAttribute(Qt.WA_StyledBackground, True)
        game_layout = QGridLayout(self.settings_game_page)
        game_layout.setContentsMargins(0, 0, 0, 0)
        game_layout.setHorizontalSpacing(12)
        game_layout.setVerticalSpacing(4)
        game_layout.setColumnStretch(0, 1)
        game_layout.setColumnMinimumWidth(1, 180)
        game_layout.setAlignment(Qt.AlignTop)

        self.game_settings_heading = QLabel(
            settings_text(lang, "game_settings_heading"), self.settings_game_page
        )
        self.game_settings_heading.setObjectName("gameSettingsHeading")
        # The selected named tab supplies the heading; the page starts with
        # an explanation of when to use this mode, followed by its controls.
        self.game_settings_heading.setFixedHeight(0)
        self.game_settings_heading.hide()

        def game_row(label_text):
            label = QLabel(label_text, self.settings_game_page)
            label.setObjectName("gameSettingsLabel")
            label.setFixedHeight(32)
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            return label

        self.game_languages_label = game_row(
            settings_text(lang, "game_languages")
        )
        self.game_language_row = QWidget(self.settings_game_page)
        self.game_language_row.setFixedHeight(32)
        language_header = QHBoxLayout(self.game_language_row)
        language_header.setContentsMargins(0, 0, 0, 0)
        language_header.setSpacing(12)
        language_header.addWidget(self.game_languages_label, 1)
        self.game_language_controls = QWidget(self.game_language_row)
        self.game_language_controls.setObjectName("gameLanguageControls")
        self.game_language_controls.setFixedHeight(32)
        self.game_language_controls.setFixedWidth(406)
        language_header.addWidget(self.game_language_controls)
        language_row = QHBoxLayout(self.game_language_controls)
        language_row.setContentsMargins(0, 0, 0, 0)
        language_row.setSpacing(6)
        self.game_source_combo = CompactDynamicLanguageCombo(self.settings_game_page)
        self.game_source_combo.packagesRequested.connect(self.show_ocr_packages)
        self.game_target_combo = CompactDynamicLanguageCombo(self.settings_game_page)
        for combo in (self.game_source_combo, self.game_target_combo):
            # A click can beat the deferred installed-language probe. Finish
            # it before showing the list, so clear()/repopulation cannot close
            # a one-row popup underneath the user's pointer.
            combo.aboutToShowPopup.connect(self._verify_game_language_controls)
            combo.setFixedHeight(32)
            combo.setFixedWidth(180)
            combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            self._apply_game_language_combo_style(combo)
        self.game_swap_button = LanguageSwapButton(self.settings_game_page)
        self.game_swap_button.setObjectName("gameLanguageSwap")
        self.game_swap_button.setFixedSize(34, 32)
        self.game_swap_button.setToolTip(tooltip_text(settings_text(lang, "game_swap_languages")))
        self.game_swap_button.setAccessibleName(settings_text(lang, "game_swap_languages"))
        language_row.addWidget(self.game_source_combo, 1)
        language_row.addWidget(self.game_swap_button)
        language_row.addWidget(self.game_target_combo, 1)
        self.game_languages_label.setBuddy(self.game_source_combo)
        game_layout.addWidget(self.game_language_row, 1, 0, 1, 2)

        self.game_scan_interval_label = game_row(
            settings_text(lang, "game_scan_interval")
        )
        try:
            game_interval = int(self.parent.config.get("game_capture_interval_ms", 850))
        except (TypeError, ValueError):
            game_interval = 850
        game_interval = max(450, min(10000, game_interval))
        self.game_interval_controls = NumericStepper(self.settings_game_page,
            dark=self.parent.current_theme != 'Светлая', decimals=2)
        self.game_scan_interval_control = self.game_interval_controls
        self.game_interval_controls.setObjectName('gameIntervalControls')
        self.game_interval_controls.setRange(.45, 10)
        self.game_interval_controls.setSingleStep(.05)
        self.game_interval_controls.setSuffix(' s')
        self.game_interval_controls.setValue(game_interval / 1000)
        self.game_interval_controls.setFixedSize(180, 28)
        self.game_interval_controls.setAccessibleName(settings_text(lang, 'game_scan_interval'))
        game_layout.addWidget(self.game_scan_interval_label, 3, 0)
        game_layout.addWidget(self.game_interval_controls, 3, 1)

        self.game_overlay_opacity_label = game_row(
            settings_text(lang, "game_overlay_opacity")
        )
        try:
            game_opacity = int(self.parent.config.get("game_overlay_opacity", 88))
        except (TypeError, ValueError):
            game_opacity = 88
        game_opacity = max(45, min(100, game_opacity))
        self.game_opacity_controls = NumericStepper(self.settings_game_page,
            dark=self.parent.current_theme != 'Светлая')
        self.game_overlay_opacity_control = self.game_opacity_controls
        self.game_opacity_controls.setObjectName('gameOpacityControls')
        self.game_opacity_controls.setRange(45, 100)
        self.game_opacity_controls.setSingleStep(1)
        self.game_opacity_controls.setSuffix('%')
        self.game_opacity_controls.setValue(game_opacity)
        self.game_opacity_controls.setFixedSize(180, 28)
        self.game_opacity_controls.setAccessibleName(settings_text(lang, 'game_overlay_opacity'))
        game_layout.addWidget(self.game_overlay_opacity_label, 4, 0)
        game_layout.addWidget(self.game_opacity_controls, 4, 1)

        self.game_pause_inactive_checkbox = QCheckBox(
            settings_text(lang, "game_pause_inactive"), self.settings_game_page
        )
        self.game_pause_inactive_checkbox.setChecked(
            bool(self.parent.config.get("game_pause_when_inactive", True))
        )
        self.game_pause_inactive_checkbox.setToolTip(
            tooltip_text(settings_text(lang, "game_pause_inactive_tooltip"))
        )
        self.game_pause_inactive_checkbox.setFixedHeight(page_checkbox_height)
        self.game_pause_inactive_checkbox.setObjectName("settingsPageCheckbox")
        self.game_pause_inactive_checkbox.setStyleSheet("margin:0; padding:0;")
        game_layout.addWidget(
            self.game_pause_inactive_checkbox, 5, 0, 1, 2, Qt.AlignLeft | Qt.AlignVCenter
        )

        self.game_show_original_checkbox = QCheckBox(
            settings_text(lang, "game_show_original"), self.settings_game_page
        )
        self.game_show_original_checkbox.setChecked(
            bool(self.parent.config.get("game_show_original_text", False))
        )
        self.game_show_original_checkbox.setFixedHeight(page_checkbox_height)
        self.game_show_original_checkbox.setObjectName("settingsPageCheckbox")
        self.game_show_original_checkbox.setStyleSheet("margin:0; padding:0;")
        game_layout.addWidget(
            self.game_show_original_checkbox, 5, 0, 1, 2, Qt.AlignLeft | Qt.AlignVCenter
        )
        # Dedicated output windows contain translation only. Keep the legacy
        # config value for older modes without exposing an ineffective option.
        self.game_show_original_checkbox.hide()

        from dynamic_templates import text as dynamic_text
        self.game_manual_output_checkbox = QCheckBox(dynamic_text(lang, 'manual_output'), self.settings_game_page)
        self.game_toolbar_checkbox = QCheckBox(dynamic_text(lang, 'show_toolbar'), self.settings_game_page)
        for row, checkbox, key, default in (
                (6, self.game_manual_output_checkbox, 'game_manual_output', False),
                (7, self.game_toolbar_checkbox, 'game_show_toolbar', True)):
            checkbox.setChecked(bool(self.parent.config.get(key, default)))
            checkbox.setFixedHeight(page_checkbox_height)
            checkbox.setObjectName('settingsPageCheckbox')
            checkbox.setStyleSheet('margin:0; padding:0;')
            checkbox.toggled.connect(lambda state, setting=key: self.auto_save_setting(setting, bool(state)))
            game_layout.addWidget(checkbox, row, 0, 1, 2, Qt.AlignLeft | Qt.AlignVCenter)
        self.game_toolbar_checkbox.setToolTip(tooltip_text(dynamic_text(lang, 'toolbar_hint').format(
            hotkey=self.parent.config.get('game_translate_hotkey') or 'Ctrl+Alt+G')))
        from capture_regions import text as region_text
        self.game_remember_template_checkbox = QCheckBox(region_text(lang, 'dynamic_remember'), self.settings_game_page)
        self.game_remember_template_checkbox.setObjectName('settingsPageCheckbox')
        self.game_remember_template_checkbox.setFixedHeight(page_checkbox_height)
        self.game_remember_template_checkbox.setStyleSheet('margin:0; padding:0;')
        self.game_remember_template_checkbox.setToolTip(tooltip_text(region_text(lang, 'dynamic_hint')))
        self.game_remember_template_checkbox.setChecked(self.parent.config.get('game_remember_template') is True)
        self.game_template_combo = TemplatePickerCombo(self.settings_game_page)
        self.game_template_combo.create_requested.connect(self._create_dynamic_template)
        self.game_template_combo.setMinimumWidth(0)
        self.game_template_combo.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.game_template_combo.setFixedHeight(28)
        self.game_template_combo.setFixedWidth(180)
        self.game_template_combo.setMaxVisibleItems(7)
        remembered_name = self.parent.config.get('game_last_template', '')
        if isinstance(remembered_name, str) and remembered_name:
            self.game_template_combo.addItem(remembered_name, remembered_name)
            self.game_template_combo.setCurrentIndex(0)
        self.game_template_combo.setToolTip(tooltip_text(region_text(lang, 'dynamic_hint')))
        self.game_template_combo.setAccessibleName(region_text(lang, 'template_label'))
        self.game_template_combo.setPlaceholderText(dynamic_text(lang, 'choose_template'))
        self.game_template_label = QLabel(region_text(lang, 'template_label'), self.settings_game_page)
        self.game_template_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.game_template_label.setToolTip(self.game_template_combo.toolTip())
        self.game_template_label.setBuddy(self.game_template_combo)
        self.game_template_label.hide()
        self.game_delete_template_button = QToolButton(self.settings_game_page)
        self.game_delete_template_button.setText('×')
        self.game_delete_template_button.setFixedSize(28, 28)
        self.game_delete_template_button.setObjectName('gameDeleteTemplate')
        self.game_delete_template_button.setCursor(Qt.PointingHandCursor)
        self.game_delete_template_button.setToolTip(tooltip_text(dynamic_text(lang, 'delete_selected_template')))
        self.game_delete_template_button.setAccessibleName(dynamic_text(lang, 'delete_selected_template'))
        self.game_delete_template_button.clicked.connect(self._delete_game_template)
        self.game_remember_template_checkbox.toggled.connect(self._game_template_memory_changed)
        self.game_template_combo.activated.connect(self._game_template_selected)
        game_layout.addWidget(self.game_remember_template_checkbox, 2, 0, Qt.AlignLeft | Qt.AlignVCenter)
        game_layout.addWidget(self.game_template_combo, 2, 1)

        self.game_workflow_note = QLabel(
            settings_text(lang, "game_intro"), self.settings_game_page
        )
        self.game_workflow_note.setObjectName("gameWorkflowNote")
        self.game_workflow_note.setWordWrap(True)
        self.game_workflow_note.setFixedHeight(44)
        self.game_workflow_note.setToolTip(tooltip_text(settings_text(lang, "game_workflow_note")))
        game_layout.addWidget(self.game_workflow_note, 0, 0, 1, 2)
        self.game_workflow_note.hide()
        game_layout.setRowStretch(9, 1)
        self.game_launch_button = OpticallyCenteredPushButton(
            settings_text(lang, "game_launch"), self.settings_game_page
        )
        self.game_launch_button.setObjectName("gameLaunchButton")
        self.game_launch_button.setFixedHeight(32)
        self.game_launch_button.setCursor(Qt.PointingHandCursor)
        self.game_launch_button.setToolTip(tooltip_text(settings_text(lang, "game_workflow_note")))
        self.game_launch_button.clicked.connect(self._launch_dynamic_translation)
        from dynamic_templates import text as dynamic_text
        self.game_help_button = OpticallyCenteredPushButton(dynamic_text(lang, 'help'), self.settings_game_page)
        self.game_help_button.setFixedHeight(32)
        self.game_help_button.clicked.connect(lambda: getattr(self.parent, 'show_dynamic_translation_help', lambda: None)())
        game_layout.addWidget(self.game_help_button, 10, 0)
        game_layout.addWidget(self.game_launch_button, 10, 1)

        # Build the hidden page from the known application language catalog.
        # Probing EasyOCR/Tesseract packages before Settings has even painted
        # was the visible pause reported by users; exact availability is
        # reconciled lazily when the Dynamic page is opened.
        self._populate_game_language_controls(fast=True)
        self.game_source_combo.currentIndexChanged.connect(self._game_source_changed)
        self.game_target_combo.currentIndexChanged.connect(self._save_game_language_pair)
        self.game_swap_button.clicked.connect(self._swap_game_languages)
        self.game_scan_interval_control.valueChanged.connect(
            self._save_game_scan_interval
        )
        self.game_overlay_opacity_control.valueChanged.connect(
            self._save_game_overlay_opacity
        )
        self.game_pause_inactive_checkbox.toggled.connect(
            lambda state: self.auto_save_setting("game_pause_when_inactive", bool(state))
        )
        self.game_show_original_checkbox.toggled.connect(
            lambda state: self.auto_save_setting("game_show_original_text", bool(state))
        )
        self.settings_game_page.hide()
        from assistant_settings import AssistantSettingsPage
        self.settings_assistant_page = AssistantSettingsPage(self)
        # Keep the public alias used by toggle synchronization and QA.
        self.desktop_assistant_checkbox = self.settings_assistant_page.toggle
        self.settings_assistant_page.hide()

        # --- Переключатель страниц ---
        # Named tabs expose each destination before the user opens it.
        # Keep the old attribute aliases for guide/editor integrations.
        dark = self.parent.current_theme != "Светлая"
        self.settings_page_footer = SettingsPageNavigation(self, dark=dark)
        self.settings_page_footer.setProperty('keyboardTabs', True)
        self.settings_page_navigation = self.settings_page_footer
        dots_layout = QGridLayout(self.settings_page_footer)
        dots_layout.setContentsMargins(8, 3, 8, 3)
        dots_layout.setSpacing(2)
        self.settings_page_dots = []
        self.settings_page_tabs = self.settings_page_dots
        for index in range(PAGE_COUNT):
            caption = page_caption(lang, index)
            dot = SettingsPageTabButton(caption, self.settings_page_footer, dark=dark)
            dot.setMinimumWidth(0)
            dot.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            dot.setAccessibleName(caption)
            dot.setToolTip(tooltip_text(caption))
            dot.clicked.connect(
                lambda _checked=False, page_index=index: self._set_settings_page(page_index)
            )
            dot.toggled.connect(
                lambda _checked, navigation=self.settings_page_footer: navigation.update()
            )
            column = VISUAL_PAGE_ORDER.index(index)
            dots_layout.addWidget(dot, 0, column)
            self.settings_page_dots.append(dot)
        self.settings_page_footer.setFixedHeight(32)

        # Reserve the footer and action area through layouts, not overlays.
        # All pages share one viewport; adding a row can no longer put it
        # behind the action buttons or leave a hidden page accepting focus.
        self.settings_general_page = QWidget(self)
        general_layout = QVBoxLayout(self.settings_general_page)
        general_layout.setContentsMargins(0, 0, 0, 0)
        general_layout.setSpacing(4)
        while self.main_layout.count():
            item = self.main_layout.takeAt(0)
            if item.layout() is not None:
                general_layout.addLayout(item.layout())
            elif item.widget() is not None:
                general_layout.addWidget(item.widget())
        general_layout.addStretch(1)
        general_layout.addWidget(self.settings_action_panel)

        self.settings_pages = QStackedWidget(self)
        self.settings_pages.setObjectName("settingsPages")
        self.settings_pages.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        for page in (
            self.settings_general_page, self.settings_updates_page, self.settings_game_page, self.settings_assistant_page
        ):
            self.settings_pages.addWidget(page)
        self.main_layout.addWidget(self.settings_page_footer, 0, Qt.AlignHCenter)
        self.main_layout.addWidget(self.settings_pages, 1)
        # Apply shared styling only after every page has been recreated.
        # Earlier calls could reach deleted controls from the previous visit.
        from settings_categories import organize
        organize(self, general_layout, form_grid, updates_layout, dim_row)
        self._apply_action_panel_style()
        self._set_control_hints()
        self._position_settings_updates_page()
        self._set_settings_page(page_to_restore)
        QtCore.QTimer.singleShot(0, self._position_settings_updates_page)

    def _set_control_hints(self):
        from guide_setup import GUIDE_SETTING_STEPS, setting_body
        lang = self.parent.current_interface_language
        for action, (attribute, _page, _default) in GUIDE_SETTING_STEPS.items():
            control = getattr(self, attribute, None)
            if control is not None and (not control.toolTip()
                    or control.toolTip() == control.property('automaticHoverHint')):
                control.setToolTip(tooltip_text(setting_body(lang, action)))
        for name, key in (
            ('button_tooltips_checkbox', 'hover_tips'), ('clear_cache_btn', 'clear_cache'),
            ('reset_btn', 'reset'), ('update_btn', 'update'),
            ('copy_history_btn', 'copy_history'), ('translation_history_btn', 'translation_history'),
            ('hotkeys_button', 'hotkeys'), ('keep_visible_checkbox', 'keep_visible'),
            ('game_scan_interval_control', 'scan_interval'),
            ('game_scan_interval_label', 'scan_interval'),
            ('game_overlay_opacity_control', 'overlay_background'),
            ('game_overlay_opacity_label', 'overlay_background'),
            ('game_manual_output_checkbox', 'no_overlay_on_text'),
            ('game_source_combo', 'source_language'), ('game_target_combo', 'target_language'),
        ):
            control = getattr(self, name)
            control.setToolTip(tooltip_text(control_hint(lang, key)))
            control.setAccessibleDescription(control_hint(lang, key))
        self.game_help_button.setToolTip(tooltip_text(settings_text(lang, 'game_workflow_note')))

    def _launch_dynamic_translation(self):
        launch = getattr(self.parent, "launch_game_translate", None)
        if callable(launch):
            launch()

    def _game_template_memory_changed(self, enabled):
        self.auto_save_setting('game_remember_template', bool(enabled))
        self._refresh_game_templates()

    def _refresh_capture_memory_modes(self):
        from capture_regions import memory_control_modes
        control = getattr(self, 'capture_memory_modes', None)
        if control is not None:
            control.set_checked_modes(memory_control_modes(self.parent.config))

    def _save_capture_memory_modes(self):
        from capture_regions import MEMORY_MODES, memory_control_modes, memory_keys
        from capture_memory_settings import text as memory_text
        selected = self.capture_memory_modes.checked_modes()
        previous_modes = memory_control_modes(self.parent.config)
        updates = {'capture_area_memory_modes': list(selected)}
        for mode in MEMORY_MODES:
            enabled_key, area_key = memory_keys(mode)
            if mode not in selected:
                updates.update({enabled_key: False, area_key: None})
            elif mode not in previous_modes:
                updates[enabled_key] = True
        missing = object()
        before = {key: self.parent.config.get(key, missing) for key in updates}
        self.parent.config.update(updates)
        try:
            if self.parent.save_config() is False:
                raise OSError('Could not save capture memory preferences')
        except Exception:
            for key, value in before.items():
                if value is missing:
                    self.parent.config.pop(key, None)
                else:
                    self.parent.config[key] = value
            self._refresh_capture_memory_modes()
            logging.exception('Could not save capture memory preferences')
            QMessageBox.warning(self, memory_text(self.parent.current_interface_language, 'label').rstrip(':： '),
                                memory_text(self.parent.current_interface_language, 'error'))
            return False
        _invalidate_main_config_cache()
        return True

    def _create_dynamic_template(self):
        from dynamic_workspace import open_template_builder
        def saved(value):
            if sip.isdeleted(self):
                return
            self._remember_game_template(value)
        return open_template_builder(self.parent, on_saved=saved)

    def _remember_game_template(self, value):
        """An explicit choice applies its languages; merely viewing does not."""
        from dynamic_templates import text as dynamic_text
        from ocr import installed_ocr_language_codes, _translation_targets_for_source, ocr_ui_text
        source, target = value.get('source_language'), value.get('target_language')
        try:
            available = set(installed_ocr_language_codes(config=self.parent.config))
            usable = (source in available and target in _translation_targets_for_source(source, self.parent.config))
        except Exception:
            logging.exception('Could not verify selected template languages')
            usable = False
        if not usable:
            self._refresh_game_templates()
            lang = self.parent.current_interface_language
            hint = dynamic_text(lang, 'unavailable') + '\n' + ocr_ui_text(lang, 'install_languages_first')
            self.game_template_combo.setToolTip(tooltip_text(hint))
            self.game_template_combo.setAccessibleDescription(hint)
            return False
        updates = dict(game_last_template=value['name'], game_remember_template=True,
                       game_translate_source_language=source, game_translate_target_language=target)
        missing = object()
        before = {key: self.parent.config.get(key, missing) for key in updates}
        self.parent.config.update(updates)
        try:
            if self.parent.save_config() is False:
                raise OSError('Could not save the selected template preference')
        except Exception:
            for key, previous in before.items():
                if previous is missing:
                    self.parent.config.pop(key, None)
                else:
                    self.parent.config[key] = previous
            self._refresh_game_templates()
            logging.exception('Could not save the selected dynamic template')
            lang = self.parent.current_interface_language
            QMessageBox.warning(self, dynamic_text(lang, 'choose_template'),
                                dynamic_text(lang, 'select_template_error'))
            return False
        _invalidate_main_config_cache()
        self._populate_game_language_controls()
        self._refresh_game_templates()
        return True

    def _game_template_selected(self, index):
        from dynamic_templates import TemplateStore
        name = self.game_template_combo.itemData(index)
        if isinstance(name, dict) and name.get('action') == 'create_template':
            # Restore the saved choice before opening the builder. Cancelling
            # creation must not leave an action displayed as a selected layout.
            self._refresh_game_templates()
            return self._create_dynamic_template()
        try:
            value = next((item for item in TemplateStore().load() if item['name'] == name), None)
        except Exception:
            logging.exception('Could not load selected dynamic template')
            value = None
        if value is not None:
            self._remember_game_template(value)
        else:
            self._refresh_game_templates()

    def _delete_game_template(self):
        from dynamic_templates import TemplateStore, text as dynamic_text
        import html
        name = self.game_template_combo.currentData()
        if not isinstance(name, str) or not name:
            return False
        store = TemplateStore()
        lang = self.parent.current_interface_language
        try:
            templates = store.load()
            if not any(item['name'] == name for item in templates):
                self._refresh_game_templates()
                return False
        except Exception:
            logging.exception('Could not load dynamic template before deletion')
            self._refresh_game_templates()
            return False
        question = dynamic_text(lang, 'delete_template_question').format(name=name)
        if QMessageBox.question(self, dynamic_text(lang, 'delete_template_title'),
                '<p>' + html.escape(question) + '</p>',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return False
        previous_name = self.parent.config.get('game_last_template', '')
        deleted = False
        try:
            store.delete(name)
            deleted = True
            self.parent.config['game_last_template'] = ''
            if self.parent.save_config() is False:
                raise OSError('Could not save the selected template preference')
        except Exception:
            self.parent.config['game_last_template'] = previous_name
            if deleted:
                try:
                    store._write(templates)
                except Exception:
                    logging.exception('Could not restore dynamic template after failed preference save')
            logging.exception('Could not delete dynamic template')
            QMessageBox.warning(self, dynamic_text(lang, 'delete_template_title'),
                dynamic_text(lang, 'delete_template_error'))
            self._refresh_game_templates()
            return False
        _invalidate_main_config_cache()
        self._refresh_game_templates()
        return True

    def _refresh_game_templates(self):
        from dynamic_templates import TemplateStore, text as dynamic_text
        from capture_regions import text as region_text
        from combo_popup import CHECKED_ROLE
        import html
        lang = self.parent.current_interface_language
        name = self.parent.config.get('game_last_template', '')
        try:
            templates = TemplateStore().load()
        except Exception:
            templates = []
        with QtCore.QSignalBlocker(self.game_template_combo):
            self.game_template_combo.clear()
            for item in templates:
                self.game_template_combo.addItem(item['name'], item['name'])
                self.game_template_combo.setItemData(self.game_template_combo.count()-1,
                    '<qt>' + html.escape(item['name']) + '</qt>', Qt.ToolTipRole)
            index = self.game_template_combo.findData(name)
            missing = bool(name) and index < 0
            if missing and templates:
                self.game_template_combo.addItem(str(name), str(name))
                index = self.game_template_combo.count()-1
                self.game_template_combo.model().item(index).setEnabled(False)
            self.game_template_combo.addItem(dynamic_text(lang, 'create_template'), {'action': 'create_template'})
            action_index = self.game_template_combo.count()-1
            self.game_template_combo.setItemData(action_index, False, CHECKED_ROLE)
            self.game_template_combo.setItemData(action_index,
                tooltip_text(dynamic_text(lang, 'create_template_hint')), Qt.ToolTipRole)
            self.game_template_combo.setCurrentIndex(index if index >= 0 else action_index if not templates else -1)
        self.game_template_combo.setProperty('templateCatalogAvailable', bool(templates))
        combo_hint = region_text(lang, 'dynamic_missing' if missing else 'dynamic_hint')
        if name:
            combo_hint = str(name) + '\n' + combo_hint
        self.game_template_combo.setToolTip(tooltip_text(combo_hint))
        self.game_template_combo.setAccessibleDescription(combo_hint)
        with QtCore.QSignalBlocker(self.game_remember_template_checkbox):
            self.game_remember_template_checkbox.setChecked(self.parent.config.get('game_remember_template') is True)
        self.game_template_combo.setEnabled(True)
        self.game_template_combo.setVisible(True)
        can_delete = any(item['name'] == name for item in templates)
        self.game_delete_template_button.setEnabled(can_delete)
        self.game_delete_template_button.setVisible(can_delete)
        set_widget_stylesheet(self.game_delete_template_button,
            button_qss(self.parent.current_theme != 'Светлая', 'close', 'QToolButton', icon=True))
        hint = (region_text(lang, 'dynamic_missing') if missing
                else region_text(lang, 'dynamic_hint') if templates
                else dynamic_text(lang, 'templates_empty'))
        self.game_remember_template_checkbox.setToolTip(tooltip_text(hint))

    def _set_settings_page(self, index):
        updates_page = getattr(self, "settings_updates_page", None)
        game_page = getattr(self, "settings_game_page", None)
        if updates_page is None or game_page is None:
            return
        index = max(0, min(int(index), self.settings_pages.count() - 1))
        self._settings_page_index = index
        self.settings_pages.setCurrentIndex(index)
        action_panel = getattr(self, "settings_action_panel", None)
        if index:
            if action_panel is not None:
                action_panel.hide()
            self._position_settings_updates_page()
        else:
            if action_panel is not None:
                action_panel.show()
                action_panel.raise_()
        updates_page.setVisible(index == 1)
        game_page.setVisible(index == 2)
        self.settings_assistant_page.setVisible(index == 3)
        ocr_page = getattr(self, 'settings_ocr_page', None)
        if ocr_page is not None:
            ocr_page.setVisible(index == PAGE_OCR)
        if index == 3:
            self.settings_assistant_page.refresh()
        if index == 1:
            self._refresh_capture_memory_modes()
            updates_page.raise_()
        elif index == 2:
            game_page.raise_()
            # This widget is cached across visits. Both the pair and the
            # installed engines may have changed from another screen.
            self._refresh_game_language_controls()
            self._refresh_game_templates()
        footer = getattr(self, "settings_page_footer", None)
        if footer is not None:
            footer.show()
            footer.raise_()
        for dot_index, dot in enumerate(getattr(self, "settings_page_dots", ())):
            dot.setChecked(dot_index == index)
        complete = getattr(self.parent, "_complete_guide_step", None)
        if callable(complete) and index < 3:
            complete({0: "settings_page_main", 1: "settings_page_updates", 2: "settings_page_game"}[index])

    def _position_settings_updates_page(self):
        """Apply the footer gap; the stack and page layouts own all geometry."""
        pages = getattr(self, "settings_pages", None)
        if pages is None or getattr(self, "_secondary_view_kind", None):
            return
        # Reserve a clear gap below the attached navigation. The developer
        # layout editor can preview a draft gap without changing user settings.
        layout_draft = getattr(self.parent, "_layout_editor_values", {}) or {}
        settings_draft = layout_draft.get("settings", {}) or {}
        try:
            fixed_gap = max(
                4,
                min(
                    64,
                    int(settings_draft.get("actions_footer_gap", 8)),
                ),
            )
        except (TypeError, ValueError):
            fixed_gap = 8
        self.main_layout.setSpacing(fixed_gap)
        self.main_layout.activate()

    def showEvent(self, event):
        super().showEvent(event)
        if (getattr(self, "_settings_page_index", 0) == 2
                and not getattr(self, "_secondary_view_kind", None)):
            # The screen selector can change the pair while the app is in
            # the tray, without navigating away from this cached page.
            self._refresh_game_language_controls()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_settings_updates_page()

    def set_language_package_task_status(self, text="", percent=None, kind="running"):
        """Keep a background package job visible after its dialog is hidden.

        A system notification would reintroduce the Windows notification sound
        that this app deliberately avoids. The settings button is always the
        route back to the package manager, so it carries the quiet persistent
        state instead.
        """
        self._language_package_task_state = {
            "text": str(text or ""),
            "percent": None if percent is None else max(0, min(100, int(percent))),
            "kind": str(kind or "idle"),
        }
        self._apply_language_package_task_status()
        publish = getattr(self.parent, 'set_engine_task_status', None)
        if callable(publish):
            publish(dict(self._language_package_task_state))

    def _apply_language_package_task_status(self):
        button = getattr(self, "ocr_languages_btn", None)
        if button is None or sip.isdeleted(button):
            return
        lang = getattr(self.parent, "current_interface_language", "en")
        from engine_center import text as center_text
        base = (center_text(lang, 'title') if button is getattr(self, 'engines_button', None)
                else section_text(lang, 'ocr_packages'))
        state = dict(getattr(self, "_language_package_task_state", {}) or {})
        kind = state.get("kind", "idle")
        if kind in {"running", "done", "failed"}:
            # The normal label fills almost the whole one-third-width button.
            # Status text used to push its first/last letters outside the fixed
            # window, so active badges use a deliberately short localized base.
            base = language_manager_text(lang, "task_packages_short")
        if kind == "running":
            # A package task can expose a download percentage and a separate
            # DISM component percentage. Neither is whole-job progress, so the
            # Settings button advertises the state, not a misleading number.
            suffix = " · " + language_manager_text(lang, "task_installing_short")
        elif kind == "done":
            suffix = " · " + engine_text(lang, "done")
        elif kind == "failed":
            suffix = " · !"
        else:
            suffix = ""
        if button.text() != base + suffix:
            button.setText(base + suffix)
        old_done = button.property("packageTaskDone")
        button.setProperty("packageTaskDone", kind == "done")
        # Dynamic Qt properties do not automatically trigger a stylesheet
        # recalculation.
        if old_done != (kind == "done"):
            button.style().unpolish(button)
            button.style().polish(button)
        help_text = (center_text(lang, 'intro') if button is getattr(self, 'engines_button', None)
                     else section_text(lang, 'ocr_packages_hint'))
        detail = str(state.get("text") or "").strip()
        button.setToolTip(tooltip_text(f"{help_text}\n{detail}" if detail else help_text))
        button.setAccessibleDescription(detail or help_text)

    def show_offline_translation_packages(self, _checked=False):
        engine = self.parent.config.get('translator_engine', 'argos')
        self.show_ocr_language_manager(engine if engine in ('argos', 'hymt') else None)
        dialog = self._language_manager_dialog
        dialog.tabs.setCurrentWidget(dialog.translation_section_page)

    def show_ocr_packages(self, _checked=False):
        self.show_ocr_language_manager()
        dialog = self._language_manager_dialog
        dialog.tabs.setCurrentWidget(dialog.ocr_section_page)
        from ocr import usable_ocr_engine
        engine = usable_ocr_engine(self.parent.config.get('ocr_engine')).lower()
        for index in range(dialog.ocr_tabs.count()):
            table = dialog.ocr_tabs.widget(index).findChild(PackageTable)
            if table is not None and table._package_engine == engine:
                dialog.ocr_tabs.setCurrentIndex(index)
                break

    def show_ocr_language_manager(self, engine=None, source='', target=''):
        # Completion is an unread badge until the user follows it. Opening the
        # package manager acknowledges it; ongoing and failed work remains
        # visible until it is actually resolved.
        state = dict(getattr(self, "_language_package_task_state", {}) or {})
        if state.get("kind") == "done":
            self.set_language_package_task_status(kind="idle")
        complete_guide_step = getattr(self.parent, "_complete_guide_step", None)
        if callable(complete_guide_step):
            complete_guide_step("language_packages")
        dialog = self._language_manager_dialog
        # Its text is built once, from the language it was created with, so a
        # dialog from before a language switch has to be replaced rather than
        # reused.
        if dialog is not None:
            try:
                stale = dialog.lang != getattr(self.parent, "current_interface_language", "en")
            except RuntimeError:
                stale = True
            if stale and not _package_mutation_busy(self):
                try:
                    dialog.close()
                    dialog.deleteLater()
                except RuntimeError:
                    pass
                dialog = None
                self._language_manager_dialog = None
        if dialog is None:
            dialog = OcrLanguageManagerDialog(self)
            self._language_manager_dialog = dialog
            def resume_guide(_result):
                schedule = getattr(self.parent, '_schedule_guide_step', None)
                if not sip.isdeleted(self.parent) and callable(schedule):
                    schedule(0)
            dialog.finished.connect(resume_guide)
        elif not _package_mutation_busy(self):
            dialog.refresh_all()
            dialog._start_runtime_probe()
            if dialog.argos_table.isVisible():
                dialog._start_argos_catalog_refresh(False)
        dialog.body_stack.setCurrentWidget(dialog.tabs)
        dialog._set_download_access_action()
        dialog._on_tab_changed(dialog.tabs.currentIndex())
        dialog._apply_style()
        dialog._apply_package_tab_styles()
        dialog.show()
        if isinstance(engine, str):
            dialog.focus_translation_engine(engine, source, target)
        dialog.raise_()
        dialog.activateWindow()

    def _fit_copy_translated_checkbox(self):
        """Measure the checkbox after the theme supplies its final font."""
        box = getattr(self, "copy_translated_checkbox", None)
        if box is None:
            return
        try:
            box.setMinimumWidth(box.sizeHint().width())
        except RuntimeError:
            pass

    def _apply_engine_combo_style(self, combo):
        if combo is None:
            return
        set_widget_stylesheet(combo, self._engine_combo_style())
        if isinstance(combo, DropDownCombo):
            dark = getattr(getattr(self, "parent", None), "current_theme", "") != "Светлая"
            combo.set_popup_background("#17181d" if dark else "#e9e4ed")

    def _apply_game_language_combo_style(self, combo):
        """Use the same readable field chrome without exceeding a 28px row."""
        if combo is None:
            return
        dark = getattr(getattr(self, "parent", None), "current_theme", "") != "Светлая"
        style = compact_combo_style(dark)
        if isinstance(combo, CompactDynamicLanguageCombo):
            style += '''QComboBox {padding:0 3px 0 7px;}
                        QComboBox::drop-down {width:18px;}'''
        set_widget_stylesheet(combo, style)
        if isinstance(combo, DropDownCombo):
            combo.set_popup_background("#17181d" if dark else "#e9e4ed")
        if combo is getattr(self, 'game_template_combo', None):
            delete_button = getattr(self, 'game_delete_template_button', None)
            if delete_button is not None:
                set_widget_stylesheet(delete_button, button_qss(dark, 'close', 'QToolButton', icon=True))

    def _engine_combo_style(self):
        is_dark = getattr(getattr(self, "parent", None), "current_theme", "") != "Светлая"
        return compact_combo_style(is_dark)

    def _secondary_palette(self):
        from classic_style import classic_palette
        return classic_palette(self.parent.current_theme != "Светлая")

    def _secondary_view_stylesheet(self):
        colors = self._secondary_palette()
        return f"""
            QFrame#secondaryViewShell {{
                background-color: {colors['surface']};
                border: none;
            }}
            QFrame#secondaryViewShell QLabel {{
                background: transparent;
                border: none;
                color: {colors['text']};
            }}
            QLabel#secondaryTitle {{
                color: {colors['text']};
                font-size: 16px;
                font-weight: 600;
            }}
            QLabel#secondaryHint {{
                color: {colors['muted']};
                font-size: 12px;
            }}
            QLabel#secondaryCount {{
                color: {colors['muted']};
                background: transparent;
                border: none;
                padding: 0;
                font-size: 12px;
                font-weight: 700;
            }}
            QFrame#secondaryCard {{
                background: transparent;
                border: none;
            }}
            QCheckBox#settingsPageCheckbox {{
                color: {colors['text']};
                font-size: 14px;
                spacing: 8px;
                background: transparent;
            }}
            QCheckBox#settingsPageCheckbox:disabled {{
                color: {colors['muted']};
            }}
            QRadioButton#settingsPageRadio {{
                color: {colors['text']};
                font-size: 13px;
                spacing: 8px;
                background: transparent;
            }}
            QRadioButton#settingsPageRadio:disabled {{
                color: {colors['muted']};
            }}
            QLabel#secondaryFieldLabel {{
                color: {colors['text']};
                font-size: 14px;
                font-weight: 400;
                padding-left: 2px;
            }}
            QKeySequenceEdit#secondaryHotkeyInput {{
                background: transparent;
                border: none;
                padding: 0px;
            }}
            QKeySequenceEdit#secondaryHotkeyInput QLineEdit {{
                background-color: {colors['field']};
                color: {colors['text']};
                border: 1px solid {colors['border']};
                border-radius: 7px;
                padding: 4px 10px;
                font-size: 14px;
                font-weight: 400;
                selection-background-color: {colors['accent']};
                selection-color: #ffffff;
            }}
            QKeySequenceEdit#secondaryHotkeyInput QLineEdit:focus {{
                border: 1px solid {colors['accent']};
            }}
            QScrollArea#historyScroll {{
                background: transparent;
                border: none;
            }}
            QWidget#historyScrollContent {{
                background: transparent;
            }}
            QFrame#historyRecordCard {{
                background-color: {colors['card']};
                border: 1px solid {colors['border']};
                border-radius: 7px;
            }}
            QLabel#historyMeta {{
                color: {colors['muted']};
                font-size: 11px;
                font-weight: 600;
            }}
            QLabel#historyLanguageBadge {{
                color: {colors['muted']};
                background: transparent;
                border: none;
                padding: 0;
                font-size: 11px;
                font-weight: 400;
            }}
            QLabel#historySectionCaption {{
                color: {colors['muted']};
                font-size: 11px;
                font-weight: 400;
                padding-left: 2px;
            }}
            QFrame#historyTextBlock {{
                background: transparent;
                border: none;
            }}
            QFrame#historyTextBlock[translated="true"] {{
                background: transparent;
                border: none;
            }}
            QLabel#historyRecordOriginal,
            QLabel#historyRecordTranslated,
            QLabel#historyRecordText {{
                background: transparent;
                color: {colors['text']};
                border: none;
                padding: 1px;
                font-family: 'Segoe UI';
                font-size: 14px;
            }}
            QLabel#historyRecordTranslated {{
                font-weight: 400;
            }}
            QLabel#historyEmptyState {{
                color: {colors['muted']};
                font-size: 14px;
                padding: 44px 12px;
            }}

        """ + standard_buttons(self.parent.current_theme != "Светлая", compact=True)

    def _create_secondary_shell(self, title, count_label=None):
        shell = QFrame()
        shell.setObjectName("secondaryViewShell")
        shell.setStyleSheet(self._secondary_view_stylesheet())
        shell_layout = QVBoxLayout(shell)
        shell_layout.setContentsMargins(4, 6, 4, 6)
        shell_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(2, 0, 2, 0)
        title_label = QLabel(title)
        title_label.setObjectName("secondaryTitle")
        header.addWidget(title_label, 1)
        if count_label is not None:
            count_label.setObjectName("secondaryCount")
            count_label.setAlignment(Qt.AlignCenter)
            header.addWidget(count_label, 0, Qt.AlignVCenter)
        shell_layout.addLayout(header)

        self.secondary_view_shell = shell
        self.secondary_title_label = title_label
        self.main_layout.addWidget(shell)
        return shell_layout

    @staticmethod
    def _configure_secondary_button(button, object_name):
        button.setObjectName(object_name)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(30)

    def _refresh_secondary_view_theme(self):
        shell = getattr(self, "secondary_view_shell", None)
        if shell is None:
            return
        try:
            style = self._secondary_view_stylesheet()
            set_widget_stylesheet(shell, style)
            count_label = shell.findChild(QLabel, 'secondaryCount')
            if count_label is not None:
                set_widget_stylesheet(count_label, style)
            for name in ('history_scroll_area', 'copy_history_scroll_area'):
                area = getattr(self, name, None)
                if area is not None and not sip.isdeleted(area) and shell.isAncestorOf(area):
                    # Apply the same shared rules on the scroll-content root.
                    # QGraphicsProxyWidget can retain inherited QSS across a
                    # QScrollArea viewport after its outer palette changes.
                    set_widget_stylesheet(area.widget(), style)
        except RuntimeError:
            self.secondary_view_shell = None

    def show_hotkeys_screen(self):
        self._remember_secondary_return_page()
        self.setup_new_layout()
        self.hotkeys_mode = True
        self._secondary_view_kind = "hotkeys"
        self.main_layout.setContentsMargins(10, 7, 10, 7)
        self.main_layout.setSpacing(0)

        lang = self.parent.current_interface_language
        from main import hotkey_language_text, main_hotkey_compact_caption
        shell_layout = self._create_secondary_shell(hotkey_language_text(lang, 'hotkey_section'))
        shell_layout.setContentsMargins(4, 2, 4, 2)
        shell_layout.setSpacing(4)

        hotkey_card = QFrame()
        hotkey_card.setObjectName("secondaryCard")
        hotkey_grid = QGridLayout(hotkey_card)
        hotkey_grid.setContentsMargins(12, 4, 12, 4)
        hotkey_grid.setHorizontalSpacing(14)
        hotkey_grid.setVerticalSpacing(3)
        hotkey_grid.setColumnStretch(0, 1)
        hotkey_grid.setColumnMinimumWidth(1, 230)
        self.hotkey_card = hotkey_card

        self.copy_hotkey_input = ClearableKeySequenceEdit()
        saved_copy_hotkey = self.parent.config.get("copy_hotkey", "")
        self.copy_hotkey_input.setHotkeyText(saved_copy_hotkey)
        self.translate_hotkey_input = ClearableKeySequenceEdit()
        saved_translate_hotkey = self.parent.config.get("translate_hotkey", "")
        self.translate_hotkey_input.setHotkeyText(saved_translate_hotkey)
        self.fullscreen_translate_hotkey_input = ClearableKeySequenceEdit()
        saved_fs_hotkey = self.parent.config.get("fullscreen_translate_hotkey", "")
        self.fullscreen_translate_hotkey_input.setHotkeyText(saved_fs_hotkey)
        self.translate_selection_hotkey_input = ClearableKeySequenceEdit()
        saved_sel_hotkey = self.parent.config.get("translate_selection_hotkey", "")
        self.translate_selection_hotkey_input.setHotkeyText(saved_sel_hotkey)
        self.translate_replace_selection_hotkey_input = ClearableKeySequenceEdit()
        saved_replace_hotkey = self.parent.config.get(
            "translate_replace_selection_hotkey", ""
        )
        self.translate_replace_selection_hotkey_input.setHotkeyText(saved_replace_hotkey)
        if platform_support.IS_LINUX:
            self.translate_replace_selection_hotkey_input.setEnabled(False)
            self.translate_replace_selection_hotkey_input.setToolTip(
                settings_text(lang, "replace_selection_unavailable")
            )
        self.toggle_window_hotkey_input = ClearableKeySequenceEdit()
        saved_toggle_hotkey = self.parent.config.get("toggle_window_hotkey", "")
        self.toggle_window_hotkey_input.setHotkeyText(saved_toggle_hotkey)
        self.game_translate_hotkey_input = ClearableKeySequenceEdit()
        saved_game_hotkey = self.parent.config.get("game_translate_hotkey", "")
        self.game_translate_hotkey_input.setHotkeyText(saved_game_hotkey)
        self.radial_menu_hotkey_input = ClearableKeySequenceEdit()
        if not platform_support.IS_LINUX:
            self.radial_menu_hotkey_input.setHotkeyText(self.parent.config.get('radial_menu_hotkey', ''))
        else:
            from radial_text import radial_text
            self.radial_menu_hotkey_input.setEnabled(False)
            self.radial_menu_hotkey_input.setToolTip(tooltip_text(radial_text(lang, 'app-only')))

        hotkey_rows = (
            ('copy', self.copy_hotkey_input),
            ('ocr', self.translate_hotkey_input),
            ('fullscreen', self.fullscreen_translate_hotkey_input),
            ('selection', self.translate_selection_hotkey_input),
            ('replace', self.translate_replace_selection_hotkey_input),
            ('game', self.game_translate_hotkey_input),
            ('toggle', self.toggle_window_hotkey_input),
            ('radial', self.radial_menu_hotkey_input),
        )
        self.hotkey_labels = []
        for row, (action, key_input) in enumerate(hotkey_rows):
            label_text = main_hotkey_compact_caption(lang, action)
            label = QLabel(label_text.rstrip(":"))
            label.setObjectName("secondaryFieldLabel")
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            label.setFixedHeight(27)
            label.setBuddy(key_input)
            help_text = f'{label_text.rstrip(":")}\n{self._hotkey_edit_hint()}'
            label.setToolTip(tooltip_text(help_text))
            if not key_input.toolTip():
                key_input.setToolTip(tooltip_text(help_text))
            key_input.set_recording_labels(label_text.rstrip(':'), self._hotkey_edit_hint(),
                                          settings_text(lang, 'hotkey_record_prompt'))
            key_input.setObjectName("secondaryHotkeyInput")
            key_input.setFixedHeight(27)
            key_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            hotkey_grid.addWidget(label, row, 0)
            hotkey_grid.addWidget(key_input, row, 1)
            if key_input is self.translate_replace_selection_hotkey_input and platform_support.IS_LINUX:
                label.setToolTip(settings_text(lang, "replace_selection_unavailable"))
            self.hotkey_labels.append(label)
        # Reserve the exact field and gutter heights, including both frame edges.
        hotkey_card.setFixedHeight(len(hotkey_rows) * 27 + (len(hotkey_rows) - 1) * 3 + 8 + 2)
        if platform_support.IS_LINUX:
            self.radial_menu_hotkey_input.findChild(QLineEdit).setPlaceholderText('--radial-menu')
        shell_layout.addWidget(hotkey_card)

        self.copy_hotkey_input.editingFinished.connect(self.save_copy_hotkey)
        self.translate_hotkey_input.editingFinished.connect(self.save_translate_hotkey)
        self.fullscreen_translate_hotkey_input.editingFinished.connect(self.save_fullscreen_translate_hotkey)
        self.translate_selection_hotkey_input.editingFinished.connect(self.save_translate_selection_hotkey)
        self.translate_replace_selection_hotkey_input.editingFinished.connect(
            self.save_translate_replace_selection_hotkey
        )
        self.toggle_window_hotkey_input.editingFinished.connect(self.save_toggle_window_hotkey)
        self.game_translate_hotkey_input.editingFinished.connect(self.save_game_translate_hotkey)
        self.radial_menu_hotkey_input.editingFinished.connect(self.save_radial_menu_hotkey)

        remove_label = QLabel(self._hotkey_edit_hint())
        remove_label.setObjectName("secondaryHint")
        remove_label.setAlignment(Qt.AlignLeading | Qt.AlignVCenter)
        remove_label.setWordWrap(True)
        remove_label.setMinimumWidth(0)
        self.hotkey_hint_label = remove_label

        back_button = QPushButton(settings_text(lang, "back"))
        self._configure_secondary_button(back_button, "secondaryBackButton")
        back_button.clicked.connect(self.back_from_hotkeys)
        self.hotkey_back_button = back_button

        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 2, 0)
        footer.addWidget(remove_label, 1)
        footer.addWidget(back_button, 0)
        shell_layout.addLayout(footer)

        self._refresh_secondary_view_theme()
        install_accent_controls(self, dark=self.parent.current_theme != "Светлая")
        if hasattr(self.parent, "_complete_guide_step"):
            self.parent._complete_guide_step("hotkeys")

    def _show_radial_options(self):
        from radial_settings import RadialSettingsDialog
        dialog = RadialSettingsDialog(self.parent)
        try:
            dialog.exec_()
        finally:
            dialog.deleteLater()

    def _show_selection_mode_options(self):
        self.parent.show_hotkey_language_dialog(anchor=self.selection_mode_button, mode='selection')

    def focus_hotkey_setting(self, config_key):
        """Open the hotkey page and focus the field named by its config key."""
        if not getattr(self, "hotkeys_mode", False):
            self.show_hotkeys_screen()
        field_names = {
            "copy_hotkey": "copy_hotkey_input",
            "translate_hotkey": "translate_hotkey_input",
            "fullscreen_translate_hotkey": "fullscreen_translate_hotkey_input",
            "translate_selection_hotkey": "translate_selection_hotkey_input",
            "translate_replace_selection_hotkey": "translate_replace_selection_hotkey_input",
            "game_translate_hotkey": "game_translate_hotkey_input",
            "toggle_window_hotkey": "toggle_window_hotkey_input",
            "radial_menu_hotkey": "radial_menu_hotkey_input",
        }
        field = getattr(self, field_names.get(str(config_key), ""), None)
        if field is None:
            return False

        def activate_field():
            try:
                field.setFocus(Qt.OtherFocusReason)
                editor = field.findChild(QLineEdit)
                if editor is not None:
                    editor.selectAll()
            except RuntimeError:
                pass

        QtCore.QTimer.singleShot(0, activate_field)
        return True

    def save_copy_hotkey(self):
        self._save_hotkey('copy_hotkey', 'launch_copy', 1)

    def save_translate_hotkey(self):
        self._save_hotkey('translate_hotkey', 'launch_translate', 2)

    def save_fullscreen_translate_hotkey(self):
        self._save_hotkey('fullscreen_translate_hotkey', 'launch_fullscreen_translate', 3)

    def save_translate_selection_hotkey(self):
        self._save_hotkey('translate_selection_hotkey', 'launch_translate_selection', 4)

    def save_translate_replace_selection_hotkey(self):
        self._save_hotkey('translate_replace_selection_hotkey', 'launch_translate_replace_selection', 6)

    def save_toggle_window_hotkey(self):
        self._save_hotkey('toggle_window_hotkey', 'toggle_window_visibility', 5)

    def save_game_translate_hotkey(self):
        self._save_hotkey('game_translate_hotkey', 'launch_game_translate', 7)

    def save_radial_menu_hotkey(self):
        if not platform_support.IS_LINUX:
            self._save_hotkey('radial_menu_hotkey', 'show_radial_menu', 8)

    def back_from_hotkeys(self):
        self._return_from_secondary_view()
        schedule = getattr(self.parent, "_schedule_guide_step", None)
        if callable(schedule):
            schedule(0)

    def show_history_view(self):
        self._remember_secondary_return_page()
        self.setup_new_layout()
        self.hotkeys_mode = False
        self._secondary_view_kind = "history"
        self.main_layout.setContentsMargins(10, 7, 10, 7)
        self.main_layout.setSpacing(0)
        lang = self.parent.current_interface_language

        self.history_count_label = QLabel("0")
        shell_layout = self._create_secondary_shell(
            settings_text(lang, "history_title"),
            self.history_count_label,
        )

        self.history_scroll_area, self.history_cards_layout = self._create_history_scroll()
        shell_layout.addWidget(self.history_scroll_area, 1)
        clear_button = QPushButton(settings_text(lang, "clear_translation_history"))
        self._configure_secondary_button(clear_button, "secondaryClearButton")
        clear_button.clicked.connect(self.clear_history)
        back_button = QPushButton(settings_text(lang, "back"))
        self._configure_secondary_button(back_button, "secondaryBackButton")
        back_button.clicked.connect(self.back_from_history)
        self.history_clear_button = clear_button
        self.history_back_button = back_button
        self.load_history_embedded()

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        footer.addWidget(clear_button, 0)
        footer.addStretch(1)
        footer.addWidget(back_button, 0)
        shell_layout.addLayout(footer)
        self._refresh_secondary_view_theme()

    def _create_history_scroll(self):
        scroll = QScrollArea()
        scroll.setObjectName("historyScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setMinimumHeight(190)

        content = QWidget()
        content.setObjectName("historyScrollContent")
        cards_layout = QVBoxLayout(content)
        cards_layout.setContentsMargins(0, 0, 4, 0)
        cards_layout.setSpacing(8)
        scroll.setWidget(content)
        return scroll, cards_layout

    def _clear_history_cards(self, cards_layout):
        if cards_layout is None or sip.isdeleted(cards_layout):
            return
        pager = getattr(cards_layout, '_history_pager', None)
        if pager is not None and not sip.isdeleted(pager):
            pager.stop()
            pager.deleteLater()
        cards_layout._history_pager = None
        while cards_layout.count():
            item = cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                self.clear_nested_layout(item.layout())

    @staticmethod
    def _format_history_timestamp(value):
        try:
            from datetime import datetime
            return datetime.fromisoformat(str(value or "")).strftime("%d.%m.%Y  ·  %H:%M")
        except Exception:
            return str(value or "")

    @staticmethod
    def _history_label(text, object_name):
        label = QLabel(str(text or ""))
        label.setObjectName(object_name)
        label.setTextFormat(Qt.PlainText)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        return label

    def _add_history_field(
        self,
        card_layout,
        caption,
        text,
        object_name,
        record_index,
        copy_mode,
        field_name,
        record_snapshot,
        translated=False,
    ):
        lang = self.parent.current_interface_language
        if caption:
            caption_label = QLabel(caption)
            caption_label.setObjectName("historySectionCaption")
            card_layout.addWidget(caption_label)

        text_block = QFrame()
        text_block.setObjectName("historyTextBlock")
        text_block.setProperty("translated", bool(translated))
        text_layout = QVBoxLayout(text_block)
        text_layout.setContentsMargins(10, 8, 10, 8)
        text_layout.setSpacing(0)
        text_layout.addWidget(self._history_label(text, object_name))
        card_layout.addWidget(text_block)

        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 2)
        action_row.setSpacing(6)
        action_row.addStretch(1)
        copy_button = QPushButton(history_record_text(lang, "copy"))
        copy_button.setObjectName("historyCopyButton")
        copy_button.setProperty("historyField", field_name)
        copy_button.setCursor(Qt.PointingHandCursor)
        copy_button.setMinimumHeight(28)
        def copy_history_text(_checked=False, value=str(text or '')):
            from main import copy_result_text
            copy_result_text(value, record_history=False, config=self.parent.config)
        copy_button.clicked.connect(copy_history_text)
        delete_button = QPushButton(history_record_text(lang, "delete"))
        delete_button.setObjectName("historyDeleteButton")
        delete_button.setProperty("recordIndex", record_index)
        delete_button.setProperty("historyField", field_name)
        delete_button.setCursor(Qt.PointingHandCursor)
        delete_button.setMinimumHeight(28)
        delete_button.clicked.connect(
            lambda _checked=False, index=record_index, mode=copy_mode, snapshot=record_snapshot:
                self._delete_history_record(mode, index, snapshot)
        )
        action_row.addWidget(copy_button)
        action_row.addWidget(delete_button)
        card_layout.addLayout(action_row)

    def _add_history_record_card(self, cards_layout, record, record_index, copy_mode=False):
        from copy import deepcopy
        # A writer may evict an old record while this card remains on screen.
        # Bind its content now, rather than resolving a stale index on click.
        record_snapshot = deepcopy(record)
        if not isinstance(record, dict):
            record = {"text": str(record or "")}
        lang = self.parent.current_interface_language

        card = QFrame()
        card.setObjectName("historyRecordCard")
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(11, 9, 11, 9)
        card_layout.setSpacing(5)

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.setSpacing(7)
        language = str(record.get("language", "") or "").upper()
        if language and not copy_mode:
            language_badge = QLabel(language)
            language_badge.setObjectName("historyLanguageBadge")
            meta_row.addWidget(language_badge, 0, Qt.AlignLeft | Qt.AlignVCenter)
        meta_row.addStretch(1)
        date_label = QLabel(self._format_history_timestamp(record.get("timestamp", "")))
        date_label.setObjectName("historyMeta")
        date_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        meta_row.addWidget(date_label, 0, Qt.AlignRight | Qt.AlignVCenter)
        card_layout.addLayout(meta_row)

        if copy_mode:
            self._add_history_field(
                card_layout,
                "",
                record.get("text", ""),
                "historyRecordText",
                record_index,
                True,
                "text",
                record_snapshot,
            )
        elif "original" in record or "translated" in record:
            self._add_history_field(
                card_layout,
                history_record_text(lang, "original"),
                record.get("original", ""),
                "historyRecordOriginal",
                record_index,
                False,
                "original",
                record_snapshot,
            )
            self._add_history_field(
                card_layout,
                history_record_text(lang, "translated"),
                record.get("translated", ""),
                "historyRecordTranslated",
                record_index,
                False,
                "translated",
                record_snapshot,
                translated=True,
            )
        else:
            self._add_history_field(
                card_layout,
                "",
                record.get("text", ""),
                "historyRecordText",
                record_index,
                False,
                "text",
                record_snapshot,
            )
        cards_layout.addWidget(card)
        return card

    def _populate_history_cards(self, records, copy_mode=False):
        records = records if isinstance(records, list) else []
        cards_layout = self.copy_history_cards_layout if copy_mode else self.history_cards_layout
        count_label = self.copy_history_count_label if copy_mode else self.history_count_label
        count_label.setText(str(len(records)))
        count_label.setVisible(bool(records))
        clear = self.copy_history_clear_button if copy_mode else self.history_clear_button
        clear.setVisible(bool(records))
        previous = getattr(cards_layout, '_history_pager', None)
        language = self.parent.current_interface_language
        if (previous is not None and not sip.isdeleted(previous) and previous.current()
                and previous.records == records and previous.language == language):
            # Repainting a theme does not require rebuilding the same cards.
            return
        self._clear_history_cards(cards_layout)
        cards = []
        if not records:
            empty_label = QLabel(settings_text(self.parent.current_interface_language, "history_empty"))
            empty_label.setObjectName("historyEmptyState")
            empty_label.setAlignment(Qt.AlignCenter)
            empty_label.setWordWrap(True)
            cards_layout.addWidget(empty_label, 1)
        if records:
            cards_layout.addStretch(1)
            from history_paging import HistoryCardPager
            name = 'copy_history_scroll_area' if copy_mode else 'history_scroll_area'
            kind = 'copy_history' if copy_mode else 'history'
            scroll = getattr(self, name)
            pager = HistoryCardPager(scroll, cards_layout, records,
                lambda record, index: self._add_history_record_card(cards_layout, record, index, copy_mode),
                lambda: getattr(self, '_secondary_view_kind', None) == kind and getattr(self, name, None) is scroll,
                lambda current: self._history_batch_added(current, copy_mode))
            pager.language = language
            cards_layout._history_pager = pager
            cards = pager.cards
        if copy_mode:
            self.copy_history_record_cards = cards
        else:
            self.history_record_cards = cards
        if records:
            pager.append_batch()
            # The first layout pass can change the viewport height.
            QtCore.QTimer.singleShot(0, lambda: self._history_batch_added(pager, copy_mode)
                                     if not sip.isdeleted(pager) and pager.current() else None)

    def _history_batch_added(self, pager, copy_mode):
        if not pager.current():
            return
        controls = [pager._last_button] if pager._last_button is not None else []
        shell = getattr(self, 'secondary_view_shell', None)
        prefix = 'copy_history' if copy_mode else 'history'
        for suffix in ('clear_button', 'back_button'):
            button = getattr(self, prefix+'_'+suffix, None)
            if (button is not None and not sip.isdeleted(button) and shell is not None
                    and shell.isAncestorOf(button)):
                controls.append(button)
        for first, second in zip(controls, controls[1:]):
            QtWidgets.QWidget.setTabOrder(first, second)

    @staticmethod
    def _write_history_records(history_file, records):
        from history_storage import update_records
        update_records(history_file, lambda _current: records, discard_older=True)

    def _delete_history_record(self, copy_mode, record_index, record_snapshot):
        try:
            history_file = get_data_file("copy_history.json" if copy_mode else "translation_history.json")
            from history_storage import update_records
            def delete_displayed(records):
                index = int(record_index)
                if not (0 <= index < len(records) and records[index] == record_snapshot):
                    index = next((candidate for candidate in range(len(records) - 1, -1, -1)
                                  if records[candidate] == record_snapshot), -1)
                if index < 0:
                    return None
                return records[:index] + records[index + 1:]
            update_records(history_file, delete_displayed)
            if copy_mode:
                self.load_copy_history_embedded()
            else:
                self.load_history_embedded()
        except Exception:
            lang = self.parent.current_interface_language
            QMessageBox.warning(
                self,
                settings_text(lang, "error_title"),
                settings_text(
                    lang,
                    "clear_copy_history_error" if copy_mode else "clear_translation_history_error",
                ),
            )

    def load_history_embedded(self):
        lang = self.parent.current_interface_language
        try:
            from history_storage import read_records
            history = read_records(get_data_file("translation_history.json"))
            self._populate_history_cards(history)
        except Exception:
            self.history_count_label.setText("!")
            self.history_count_label.show()
            self.history_clear_button.hide()
            self._clear_history_cards(self.history_cards_layout)
            error_label = QLabel(settings_text(lang, "history_error"))
            error_label.setObjectName("historyEmptyState")
            error_label.setAlignment(Qt.AlignCenter)
            self.history_cards_layout.addWidget(error_label, 1)

    def clear_history(self):
        try:
            history_file = get_data_file("translation_history.json")
            self._write_history_records(history_file, [])
            self.load_history_embedded()
        except Exception:
            lang = self.parent.current_interface_language
            QMessageBox.warning(
                self,
                settings_text(lang, "error_title"),
                settings_text(lang, "clear_translation_history_error"),
            )

    def back_from_history(self):
        self._return_from_secondary_view()

    def _remember_secondary_return_page(self):
        # Theme/language refreshes can rebuild an already open secondary view.
        # Only entering from the real settings stack changes its destination.
        if not getattr(self, '_secondary_view_kind', None):
            self._secondary_return_page = getattr(self, '_settings_page_index', 0)
            scroll = self._settings_scroll_for_page(self._secondary_return_page)
            self._secondary_return_scroll = scroll.verticalScrollBar().value() if scroll else 0

    def _settings_scroll_for_page(self, page):
        name = {PAGE_APPLICATION: 'application_settings_scroll',
                PAGE_TRANSLATION: 'translation_settings_scroll', PAGE_OCR: 'ocr_settings_scroll',
                PAGE_DYNAMIC: 'game_settings_scroll', PAGE_COMPANION: 'assistant_settings_scroll'}.get(page)
        scroll = getattr(self, name, None) if name else None
        return scroll if scroll is not None and not sip.isdeleted(scroll) else None

    def _return_from_secondary_view(self):
        if self._update_in_progress:
            self._handle_update_progress_close_attempt()
            return
        page = getattr(self, '_secondary_return_page', 0)
        position = getattr(self, '_secondary_return_scroll', 0)
        self.init_ui()
        self._set_settings_page(page)
        self.apply_theme()
        scroll = self._settings_scroll_for_page(page)
        if scroll is not None:
            def restore_scroll():
                if not sip.isdeleted(scroll):
                    scroll.verticalScrollBar().setValue(position)
            QtCore.QTimer.singleShot(0, restore_scroll)

    def show_copy_history_view(self):
        self._remember_secondary_return_page()
        self.setup_new_layout()
        self.hotkeys_mode = False
        self._secondary_view_kind = "copy_history"
        self.main_layout.setContentsMargins(10, 7, 10, 7)
        self.main_layout.setSpacing(0)
        lang = self.parent.current_interface_language

        self.copy_history_count_label = QLabel("0")
        shell_layout = self._create_secondary_shell(
            settings_text(lang, "copy_history_title"),
            self.copy_history_count_label,
        )

        self.copy_history_scroll_area, self.copy_history_cards_layout = self._create_history_scroll()
        shell_layout.addWidget(self.copy_history_scroll_area, 1)
        clear_button = QPushButton(settings_text(lang, "clear_copy_history"))
        self._configure_secondary_button(clear_button, "secondaryClearButton")
        clear_button.clicked.connect(self.clear_copy_history)
        back_button = QPushButton(settings_text(lang, "back"))
        self._configure_secondary_button(back_button, "secondaryBackButton")
        back_button.clicked.connect(self.back_from_copy_history)
        self.copy_history_clear_button = clear_button
        self.copy_history_back_button = back_button
        self.load_copy_history_embedded()

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        footer.addWidget(clear_button, 0)
        footer.addStretch(1)
        footer.addWidget(back_button, 0)
        shell_layout.addLayout(footer)
        self._refresh_secondary_view_theme()

    def load_copy_history_embedded(self):
        lang = self.parent.current_interface_language
        try:
            from history_storage import read_records
            history = read_records(get_data_file("copy_history.json"))
            self._populate_history_cards(history, copy_mode=True)
        except Exception:
            self.copy_history_count_label.setText("!")
            self.copy_history_count_label.show()
            self.copy_history_clear_button.hide()
            self._clear_history_cards(self.copy_history_cards_layout)
            error_label = QLabel(settings_text(lang, "history_error"))
            error_label.setObjectName("historyEmptyState")
            error_label.setAlignment(Qt.AlignCenter)
            self.copy_history_cards_layout.addWidget(error_label, 1)

    def clear_copy_history(self):
        try:
            history_file = get_data_file("copy_history.json")
            self._write_history_records(history_file, [])
            self.load_copy_history_embedded()
        except Exception:
            lang = self.parent.current_interface_language
            QMessageBox.warning(
                self,
                settings_text(lang, "error_title"),
                settings_text(lang, "clear_copy_history_error"),
            )

    def back_from_copy_history(self):
        self._return_from_secondary_view()

    def save_and_back(self):
        autostart_enabled = self._apply_startup_checkbox()
        self.parent.config["autostart"] = autostart_enabled
        self.parent.config["copy_translated_text"] = self.copy_translated_checkbox.isChecked()
        self.parent.config["copy_history"] = self.copy_history_checkbox.isChecked()
        self.parent.config["history"] = self.history_checkbox.isChecked()
        self.parent.config["start_minimized"] = self.start_minimized_checkbox.isChecked()
        self.parent.autostart = autostart_enabled
        self.parent.start_minimized = self.start_minimized_checkbox.isChecked()
        self.parent.save_config()
        self.init_ui()
        self.parent.show_main_screen()

    def check_for_updates(self):
        lang = self.parent.current_interface_language

        if portable_paths.is_windows_packaged():
            if not QDesktopServices.openUrl(QUrl(MICROSOFT_STORE_UPDATES_URI)):
                QMessageBox.information(
                    self,
                    settings_text(lang, "update"),
                    update_text(lang, "store_updates"),
                )
            return

        dialog = self._update_progress
        if dialog is not None and not sip.isdeleted(dialog) and (dialog.isVisible() or self._update_in_progress):
            dialog.present(activate=True)
            return
        if not getattr(sys, "frozen", False):
            update_dialog.result(self, 'dev_build')
            return
        self._start_update_check()

    def _start_update_check(self, *, local_file=None):
        if self._update_in_progress:
            return
        lang = self.parent.current_interface_language
        self._set_parent_update_flow_active(True)
        self._update_cancel_requested.clear()
        self._update_phase = "checking"
        self._update_temp_dir = ""
        self._update_offer = None
        self._pending_update_source = None
        self._pending_update_file = local_file
        self._check_generation = generation = getattr(self, '_check_generation', 0) + 1
        self._check_stop = stop = threading.Event()
        # Manual checks can race a slow DNS/HTTPS lookup against the other
        # official GitHub host. Private feeds never contact a public fallback.
        public = _update_feed_api_url() == GITHUB_LATEST_RELEASE_API
        self._check_alternate = ('api' if local_file else 'manifest') if public else None
        self._check_running = 1
        self._update_in_progress = True
        self._set_update_controls_enabled(False, update_text(lang, "checking_button"))
        self._show_update_progress('checking')

        try:
            worker = threading.Thread(target=self._check_latest_release_worker,
                                      args=(generation, stop, bool(local_file)), daemon=True)
            worker.start()
            if isinstance(self, QWidget):
                if public:
                    QtCore.QTimer.singleShot(3000, lambda: self._try_alternate_check(generation))
                # Socket timeouts do not cover DNS resolution or a stream of slow bytes.
                QtCore.QTimer.singleShot(15000, lambda: self._expire_update_check(generation))
        except Exception as error:
            self._on_update_check_result(json.dumps({
                'status': 'error', 'error': str(error),
            }, ensure_ascii=False))

    def _try_alternate_check(self, generation):
        if (sip.isdeleted(self) or generation != self._check_generation
                or self._update_phase != 'checking' or not self._check_alternate):
            return
        route, self._check_alternate = self._check_alternate, None
        try:
            worker = threading.Thread(target=self._check_latest_release_worker,
                                      args=(generation, self._check_stop, route == 'manifest'), daemon=True)
            worker.start()
        except RuntimeError:
            return  # The first route still owns the terminal result.
        self._check_running += 1

    def _expire_update_check(self, generation):
        if not sip.isdeleted(self) and self._check_generation == generation and self._update_phase == 'checking':
            self._on_update_check_result('{"status":"error"}')

    def _set_parent_update_flow_active(self, active):
        parent = getattr(self, "parent", None)
        if parent is not None:
            parent._update_flow_active = bool(active)

    def _set_update_controls_enabled(self, enabled, text=None):
        if not hasattr(self, "update_btn"):
            return
        if text is None:
            text = settings_text(self.parent.current_interface_language, "update")
        # Clicking the progress caption restores the same window, including from the taskbar.
        self.update_btn.setEnabled(True)
        self.update_btn.setText(text)
        for tab in getattr(self, 'settings_page_tabs', ()):
            tab.setEnabled(enabled)

    def _show_update_progress(self, message, value=None, detail='', **values):
        update_dialog.dialog_for(self).show_progress(message, value, detail, **values)

    @QtCore.pyqtSlot(str)
    def _on_update_progress_text(self, message):
        if self._update_in_progress and not self._update_cancel_requested.is_set():
            self._show_update_progress(message)

    @QtCore.pyqtSlot(str, 'qint64', 'qint64')
    def _on_update_download_progress(self, stage, downloaded_bytes, total_bytes):
        if not self._update_in_progress or self._update_cancel_requested.is_set():
            return
        lang = self.parent.current_interface_language
        done, total = max(0, downloaded_bytes), max(0, total_bytes)
        amount = done / (1024 * 1024)
        percent = min(100, done * 100 // total) if total else None
        if total:
            detail = f"\n{amount:.1f}/{total / (1024 * 1024):.1f} MiB ({percent}%)"
            caption = f"{update_text(lang, 'downloading_word')} {percent}%"
        else:
            detail = f"\n{amount:.1f} MiB"
            caption = update_text(lang, 'downloading_button')
        self._show_update_progress(stage, percent, detail)
        self._set_update_controls_enabled(False, caption)

    def _cleanup_update_temp_dir(self):
        temp_dir = getattr(self, "_update_temp_dir", "") or ""
        self._update_temp_dir = ""
        if not temp_dir:
            return
        try:
            if os.path.isdir(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception:
            pass

    def _is_update_apply_stage(self):
        return getattr(self, "_update_phase", "") in ("applying", "restarting")

    def _handle_update_progress_close_attempt(self):
        if not self._update_in_progress:
            return
        if self._update_phase == 'checking':
            # There is no installer or staged file yet. Detach from the pending
            # read immediately and never allow its reply to overwrite a retry.
            self._on_update_check_result('{"status":"cancelled"}')
            return True

        # Serialize accepting a cancel/switch with the worker's final installer handoff.
        with self._update_handoff_lock:
            applying = self._is_update_apply_stage()
            if not applying:
                self._update_cancel_requested.set()
                self._update_phase = 'canceling'
        if applying:
            self._pending_update_source = None
            self._show_update_progress('apply_wait')
        else:
            lang = self.parent.current_interface_language
            self._set_update_controls_enabled(False, update_text(lang, 'canceling_button'))
            self._show_update_progress('canceling_clean')
        return not applying

    def _check_update_cancel_requested(self):
        if self._update_cancel_requested.is_set():
            raise UpdateCancelledError("Обновление отменено пользователем.")

    def _post_update_check_result(self, payload):
        try:
            payload_text = json.dumps(payload, ensure_ascii=False)
        except Exception as e:
            payload_text = json.dumps({
                "status": "error",
                "error": f"Invalid update payload: {e}"
            })
        QMetaObject.invokeMethod(
            self,
            "_on_update_check_result",
            Qt.QueuedConnection,
            QtCore.Q_ARG(str, payload_text)
        )

    def _check_latest_release_worker(self, generation=None, stop=None, manifest_only=False):
        cancellation = stop or self._update_cancel_requested
        try:
            payload = _check_desktop_update(APP_VERSION, cancelled=cancellation.is_set, manifest_only=manifest_only,
                                            fallback_on_error=generation is None,
                                            pick_asset=self._pick_update_asset, pick_checksum=self._pick_checksum_url)
        except UpdateCancelledError:
            payload = {"status": "cancelled"}
        except Exception as e:
            payload = {"status": "error", "error": str(e)}
        if stop is not None and stop.is_set():
            return
        if cancellation.is_set():
            payload = {"status": "cancelled"}
        if generation is not None:
            payload['generation'] = generation
        # Every response, including malformed JSON values, releases the UI's
        # busy state through exactly one terminal callback.
        self._post_update_check_result(payload)

    @QtCore.pyqtSlot(str)
    def _on_update_check_result(self, payload_text):
        try:
            payload = json.loads(payload_text)
        except (ValueError, TypeError):
            payload = None
        if not isinstance(payload, dict):
            payload = {'status': 'parse_failed'}
        generation = payload.pop('generation', None)
        if generation is not None and (generation != getattr(self, '_check_generation', None)
                                       or self._update_phase != 'checking'):
            return
        if generation is not None and payload.get('status') == 'error':
            # Start the alternate immediately on failure. If it is already
            # running, its failure alone must not dismiss a slower valid offer.
            self._try_alternate_check(generation)
            self._check_running -= 1
            if self._check_running:
                return
        stop = getattr(self, '_check_stop', None)
        if stop is not None:
            stop.set()
        local_file = getattr(self, '_pending_update_file', None)
        self._pending_update_file = None
        self._update_in_progress = False
        self._update_phase = "idle"
        self._set_update_controls_enabled(True)
        self._set_parent_update_flow_active(False)
        status = payload.get('status')
        self._update_offer = None
        if status == 'cancelled' or self._update_cancel_requested.is_set():
            self._update_cancel_requested.clear()
            update_dialog.result(self, 'check_cancelled')
        elif status == 'error':
            update_dialog.result(self, 'verify_unavailable' if local_file else 'check_failed')
        elif status == 'parse_failed':
            update_dialog.result(self, 'parse_failed')
        elif status == 'up_to_date':
            update_dialog.result(self, 'up_to_date', version=APP_VERSION)
        elif (status == 'ready' and all(payload.get(k) for k in ('asset_url', 'asset_name', 'latest_version', 'checksum_url'))
              and platform_support.supports_in_app_update()):
            self._update_offer = payload
            if local_file:
                # Use the same private snapshot and SHA-256 verification as an in-app download.
                self._start_update_download(payload['asset_url'], payload['asset_name'], payload['latest_version'],
                                            payload['checksum_url'], local_file, payload.get('sha256', ''))
            else:
                update_dialog.result(self, 'offer')
        else:
            update_dialog.result(self, 'no_asset')

    def _start_update_download(self, asset_url, asset_name, latest_version, checksum_url="", local_file=None, expected_hash=""):
        if self._update_in_progress:
            return
        lang = self.parent.current_interface_language
        self._set_parent_update_flow_active(True)
        self._update_in_progress = True
        self._update_phase = "preparing_download"
        self._update_temp_dir = ""
        self._update_cancel_requested.clear()
        self._set_update_controls_enabled(False, update_text(lang, "downloading_button"))
        self._show_update_progress('preparing_download')
        try:
            worker = threading.Thread(
                target=self._download_and_prepare_update,
                args=(asset_url, asset_name, latest_version, checksum_url, local_file, expected_hash),
                daemon=True
            )
            worker.start()
        except Exception as error:
            self._on_update_failed(str(error))

    def _pick_update_asset(self, assets):
        return _desktop_update_asset(assets)

    def _pick_checksum_url(self, assets, asset_name):
        return _desktop_checksum_url(assets, asset_name)

    def _read_checksum(self, checksum_path, archive_name):
        try:
            with open(checksum_path, "r", encoding="utf-8-sig") as f:
                content = f.read()
        except Exception:
            return ""
        archive_name = archive_name.lower()
        lines = [line.strip() for line in content.splitlines()
                 if line.strip() and not line.lstrip().startswith("#")]
        # A per-file checksum may contain just its digest. A manifest must match
        # the exact filename; a substring or another platform's hash is invalid.
        if len(lines) == 1 and re.fullmatch(r"[0-9a-fA-F]{64}", lines[0]):
            return lines[0].lower()
        def matches_name(name):
            return name.lower() in (archive_name, "./" + archive_name, "releases/" + archive_name)
        matches = []
        for line in lines:
            gnu = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+)", line)
            bsd = re.fullmatch(r"SHA256\s*\((.+)\)\s*=\s*([0-9a-fA-F]{64})", line, re.IGNORECASE)
            if gnu and matches_name(gnu[2]):
                matches.append(gnu[1].lower())
            elif bsd and matches_name(bsd[1]):
                matches.append(bsd[2].lower())
        return matches[0] if len(matches) == 1 else ""

    def _compute_sha256(self, filepath, *, check_cancel=None):
        digest = hashlib.sha256()
        try:
            with open(filepath, "rb") as f:
                while True:
                    if check_cancel is not None:
                        check_cancel()
                    chunk = f.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
        except OSError:
            return ""
        return digest.hexdigest().lower()

    def _download_file(
        self,
        url,
        destination_path,
        timeout=120,
        progress_callback=None,
        cancel_callback=None,
        max_attempts=5,
    ):
        """Download atomically with retry and HTTP Range resume support."""
        from component_download import strong_etag

        partial_path = destination_path + ".part"
        last_error = None
        validator = None
        total_bytes = 0
        max_attempts = max(1, int(max_attempts))
        for attempt in range(1, max_attempts + 1):
            if cancel_callback and cancel_callback():
                try:
                    os.remove(partial_path)
                except FileNotFoundError:
                    pass
                raise UpdateCancelledError("Update canceled by the user.")

            try:
                downloaded_bytes = os.path.getsize(partial_path)
            except OSError:
                downloaded_bytes = 0
            if not downloaded_bytes:
                validator = None
                total_bytes = 0

            headers = _update_request_headers(url)
            # iter_content decodes gzip, whereas byte ranges refer to the wire
            # representation. Always request the actual file bytes.
            headers["Accept-Encoding"] = "identity"
            if downloaded_bytes > 0:
                headers["Range"] = f"bytes={downloaded_bytes}-"
                if validator:
                    headers["If-Range"] = validator

            try:
                with requests.get(
                    url,
                    stream=True,
                    timeout=(20, timeout),
                    headers=headers,
                ) as response:
                    if getattr(response, "status_code", 200) == 416:
                        # A stale partial must not trap every retry at the same
                        # invalid offset. Start the next request from zero.
                        if os.path.exists(partial_path):
                            os.remove(partial_path)
                        validator = None
                        raise IOError("The partial file no longer matches the server file")
                    response.raise_for_status()
                    status = getattr(response, "status_code", 200)
                    if status not in (200, 206):
                        raise IOError("Unexpected download status")
                    content_range = response.headers.get("Content-Range") or ""
                    range_match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range.strip(), re.ASCII | re.IGNORECASE)
                    etag = strong_etag(response.headers.get("ETag"))
                    modified = response.headers.get("Last-Modified")
                    if status == 206:
                        returned_validator = etag if strong_etag(validator) else modified
                        if not range_match or not (
                            int(range_match[1]) == downloaded_bytes
                            and int(range_match[1]) <= int(range_match[2]) < int(range_match[3])
                            and (not total_bytes or total_bytes == int(range_match[3]))
                            and (not validator or not returned_validator or validator == returned_validator)
                        ):
                            if os.path.exists(partial_path):
                                os.remove(partial_path)
                            validator = None
                            raise IOError("The server returned an invalid download range")
                    encoding = (response.headers.get("Content-Encoding") or "identity").strip().lower()
                    if encoding != "identity":
                        if os.path.exists(partial_path):
                            os.remove(partial_path)
                        raise IOError("The server compressed a binary download despite Accept-Encoding: identity")
                    resumed = downloaded_bytes > 0 and status == 206
                    if downloaded_bytes > 0 and not resumed:
                        downloaded_bytes = 0
                        try:
                            os.remove(partial_path)
                        except OSError:
                            pass

                    # Preserve the original validator through repeated partial
                    # responses. A full restart always takes the new file's value.
                    validator = etag or (validator if resumed else None) or modified
                    if status == 206:
                        total_bytes = int(range_match[3])
                    else:
                        try:
                            remaining = int(
                                (response.headers.get("Content-Length") or "0").strip()
                                or "0"
                            )
                        except (TypeError, ValueError):
                            remaining = 0
                        total_bytes = downloaded_bytes + remaining if remaining else 0

                    if progress_callback:
                        try:
                            progress_callback(downloaded_bytes, total_bytes)
                        except Exception:
                            pass

                    with open(partial_path, "ab" if resumed else "wb") as output:
                        for chunk in response.iter_content(chunk_size=1024 * 1024):
                            if cancel_callback and cancel_callback():
                                raise UpdateCancelledError("Update canceled by the user.")
                            if not chunk:
                                continue
                            output.write(chunk)
                            downloaded_bytes += len(chunk)
                            if progress_callback:
                                try:
                                    progress_callback(downloaded_bytes, total_bytes)
                                except Exception:
                                    pass
                        output.flush()
                        os.fsync(output.fileno())

                    if total_bytes and downloaded_bytes != total_bytes:
                        raise IOError(
                            f"Incomplete download: received {downloaded_bytes} of {total_bytes} bytes"
                        )
                    if downloaded_bytes <= 0:
                        raise IOError("The server returned an empty update file")

                if cancel_callback and cancel_callback():
                    raise UpdateCancelledError("Update canceled by the user.")
                os.replace(partial_path, destination_path)
                return
            except UpdateCancelledError:
                try:
                    os.remove(partial_path)
                except OSError:
                    pass
                raise
            except Exception as error:
                last_error = error
                logger.warning(
                    "Update download attempt %s/%s failed for %s: %s",
                    attempt,
                    max_attempts,
                    url,
                    error,
                )
                if attempt >= max_attempts:
                    break
                for _step in range(attempt * 4):
                    if cancel_callback and cancel_callback():
                        try:
                            os.remove(partial_path)
                        except OSError:
                            pass
                        raise UpdateCancelledError("Update canceled by the user.")
                    time.sleep(0.25)

        raise RuntimeError("The update download was interrupted repeatedly.") from last_error

    def _download_and_prepare_update(self, asset_url, asset_name, latest_version, checksum_url="", local_file=None, expected_hash=""):
        temp_dir = None
        try:
            def _emit_stage_text(stage_text):
                QMetaObject.invokeMethod(
                    self,
                    "_on_update_progress_text",
                    Qt.QueuedConnection,
                    QtCore.Q_ARG(str, stage_text)
                )

            last_progress_at = 0.0

            def _emit_download_progress(stage_text, downloaded, total):
                nonlocal last_progress_at
                now = time.monotonic()
                if downloaded and downloaded != total and now - last_progress_at < 0.15:
                    return
                last_progress_at = now
                QMetaObject.invokeMethod(
                    self,
                    "_on_update_download_progress",
                    Qt.QueuedConnection,
                    QtCore.Q_ARG(str, stage_text),
                    QtCore.Q_ARG('qint64', int(downloaded)),
                    QtCore.Q_ARG('qint64', int(total))
                )

            temp_dir = tempfile.mkdtemp(prefix="clickntranslate_update_")
            self._update_temp_dir = temp_dir
            safe_name = os.path.basename(asset_name or f"ClicknTranslate-v{latest_version}.zip")
            package_path = os.path.join(temp_dir, safe_name)
            package_kind = os.path.splitext(safe_name)[1].lower()
            if safe_name.lower().endswith(".tar.gz"):
                package_kind = ".tar.gz"
            if package_kind not in (".zip", ".exe", ".appimage", ".AppImage", ".tar.gz"):
                raise RuntimeError("Unsupported update package type.")
            if package_kind == ".exe" and not _is_inno_installed_copy():
                raise RuntimeError("Installer updates are available only for an installed copy.")
            if not checksum_url:
                raise RuntimeError("The release is missing its SHA256 checksum. Your current version has not been changed.")

            self._check_update_cancel_requested()
            transfer_start = time.monotonic()
            if local_file:
                self._update_phase = "copying"
                stage = 'copy_package'
                _emit_stage_text(stage)
                # Take a private snapshot. Only the verified snapshot is handed to the updater.
                with open(local_file, 'rb') as source, open(package_path, 'xb') as dest:
                    total = os.fstat(source.fileno()).st_size
                    copied = 0
                    for chunk in iter(lambda: source.read(1024 * 1024), b''):
                        self._check_update_cancel_requested()
                        dest.write(chunk)
                        copied += len(chunk)
                        _emit_download_progress(stage, copied, total)
            else:
                self._update_phase = "downloading"
                _emit_stage_text('stage_download')
                self._download_file(
                    asset_url, package_path, timeout=120,
                    progress_callback=lambda done, total: _emit_download_progress('stage_download', done, total),
                    cancel_callback=self._update_cancel_requested.is_set,
                )
            self._check_update_cancel_requested()
            logger.info("Update %s: %d bytes in %.2f s", self._update_phase,
                        os.path.getsize(package_path), time.monotonic() - transfer_start)
            expected = expected_hash
            if not re.fullmatch(r'[0-9a-f]{64}', expected):
                checksum_path = os.path.join(temp_dir, f"{safe_name}.sha256")
                self._update_phase = "checksum"
                _emit_stage_text('stage_checksum')
                self._download_file(
                    checksum_url, checksum_path, timeout=120,
                    progress_callback=lambda done, total: _emit_download_progress('stage_checksum', done, total),
                    cancel_callback=self._update_cancel_requested.is_set,
                )
                expected = self._read_checksum(checksum_path, safe_name)
            if not expected:
                raise RuntimeError("The release checksum is invalid or does not identify this update package.")
            self._update_phase = "verifying"
            _emit_stage_text('stage_verify')
            verify_start = time.monotonic()
            actual = self._compute_sha256(package_path, check_cancel=self._check_update_cancel_requested)
            logger.info("Update SHA-256 verification took %.2f s", time.monotonic() - verify_start)
            self._check_update_cancel_requested()
            if not actual or actual != expected:
                raise RuntimeError("Контрольная сумма обновления не совпала (checksum mismatch).")
            if package_kind == ".zip" and not zipfile.is_zipfile(package_path):
                raise RuntimeError("Скачанный файл не является zip архивом.")

            if package_kind == ".exe":
                try:
                    with open(package_path, "rb") as executable:
                        if executable.read(2) != b"MZ":
                            raise RuntimeError("The downloaded installer is not a valid Windows executable.")
                except OSError as error:
                    raise RuntimeError(f"Could not validate the downloaded installer: {error}") from error

            self._check_update_cancel_requested()
            self._update_phase = "preparing"
            _emit_stage_text('stage_prepare')
            ok, err = self._launch_apply_updater(
                package_path,
                package_kind,
                latest_version,
            )
            if not ok:
                raise RuntimeError(err or "Updater launch failed")

            QMetaObject.invokeMethod(
                self,
                "_on_update_ready_to_restart",
                Qt.QueuedConnection,
                QtCore.Q_ARG(str, latest_version)
            )
        except UpdateCancelledError:
            self._cleanup_update_temp_dir()
            QMetaObject.invokeMethod(
                self,
                "_on_update_cancelled",
                Qt.QueuedConnection
            )
        except Exception as e:
            try:
                self._cleanup_update_temp_dir()
            except Exception:
                pass
            QMetaObject.invokeMethod(
                self,
                "_on_update_failed",
                Qt.QueuedConnection,
                QtCore.Q_ARG(str, str(e))
            )

    def _begin_update_handoff(self):
        with self._update_handoff_lock:
            self._check_update_cancel_requested()
            self._update_phase = 'applying'
        QMetaObject.invokeMethod(self, '_on_update_progress_text', Qt.QueuedConnection,
                                 QtCore.Q_ARG(str, 'apply_wait'))

    def _launch_apply_updater(self, package_path, package_kind, latest_version):
        if not platform_support.IS_WINDOWS:
            try:
                from posix_update import prepare, launch
                plan = prepare(package_path, latest_version)
                self._begin_update_handoff()
                launch(plan, get_data_file("update-failure.txt"))
                # The POSIX runner owns a fully extracted same-volume stage;
                # it never reads the original download again after handoff.
                self._cleanup_update_temp_dir()
                return True, None
            except Exception as error:
                if 'plan' in locals():
                    shutil.rmtree(plan['stage'], ignore_errors=True)
                if self._update_cancel_requested.is_set():
                    raise UpdateCancelledError("Update cancelled") from error
                return False, str(error)
        self._begin_update_handoff()
        if portable_paths.is_windows_packaged():
            return False, "Microsoft Store manages updates for this package"
        if not getattr(sys, "frozen", False):
            return False, "Auto-update is available only in a packaged app"

        helper_candidates = [
            resource_path("ClicknTranslateUpdater.exe"),
            os.path.join(_frozen_executable_dir(), "_internal", "ClicknTranslateUpdater.exe"),
            os.path.join(_frozen_executable_dir(), "ClicknTranslateUpdater.exe"),
        ]
        helper_source = next(
            (candidate for candidate in helper_candidates if os.path.isfile(candidate)),
            "",
        )
        if not helper_source:
            return False, "The verified update helper is missing"

        app_dir = _portable_base_dir()
        exe_name = os.path.basename(_public_executable_path())
        helper_dir = tempfile.mkdtemp(prefix="clickntranslate_update_runner_")
        helper_path = os.path.join(helper_dir, "ClicknTranslateUpdater.exe")
        try:
            shutil.copy2(helper_source, helper_path)
        except Exception as error:
            shutil.rmtree(helper_dir, ignore_errors=True)
            return False, f"Could not prepare the update helper: {error}"

        def _encoded(value):
            return base64.b64encode(str(value).encode("utf-8")).decode("ascii")

        arguments = [
            "--mode", "setup" if package_kind == ".exe" else "zip",
            "--app-dir", _encoded(app_dir),
            "--package", _encoded(package_path),
            "--exe", _encoded(exe_name),
            "--version", str(latest_version),
            "--pid", str(os.getpid()),
            "--quiet", "true",
            "--result", _encoded(get_data_file("update-failure.txt")),
        ]
        try:
            requires_elevation = self._install_dir_requires_elevation(app_dir)
            if requires_elevation:
                ok, error = self._launch_elevated_process(
                    helper_path,
                    arguments,
                    tempfile.gettempdir(),
                )
                if not ok:
                    shutil.rmtree(helper_dir, ignore_errors=True)
                    return False, f"Windows did not start the update helper: {error}"
            else:
                subprocess.Popen(
                    [helper_path, *arguments],
                    cwd=tempfile.gettempdir(),
                    close_fds=True,
                    **platform_support.no_window_kwargs(),
                )
            return True, None
        except Exception as error:
            shutil.rmtree(helper_dir, ignore_errors=True)
            return False, f"Could not start the update helper: {error}"

    def _powershell_launch_candidates(self):
        system_root = os.environ.get("SystemRoot") or r"C:\Windows"
        candidates = [
            os.path.join(system_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
            os.path.join(system_root, "Sysnative", "WindowsPowerShell", "v1.0", "powershell.exe"),
            "powershell.exe",
            "powershell",
        ]
        unique = []
        for candidate in candidates:
            if candidate and candidate not in unique:
                unique.append(candidate)
        return unique

    def _install_dir_requires_elevation(self, app_dir):
        if os.name != "nt" or not os.path.isdir(app_dir):
            return False
        probe_path = os.path.join(app_dir, f".clickntranslate-write-probe-{os.getpid()}-{threading.get_ident()}")
        try:
            descriptor = os.open(probe_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(descriptor)
            os.remove(probe_path)
            return False
        except OSError as error:
            try:
                if os.path.exists(probe_path):
                    os.remove(probe_path)
            except OSError:
                pass
            return isinstance(error, PermissionError) or getattr(error, "winerror", None) == 5

    def _launch_elevated_process(self, executable, arguments, cwd):
        if os.name != "nt":
            return False, RuntimeError("Elevation is available only on Windows")
        try:
            parameters = subprocess.list2cmdline(list(arguments))
            shell_execute = ctypes.windll.shell32.ShellExecuteW
            shell_execute.argtypes = [
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_int,
            ]
            # ShellExecuteW returns an HINSTANCE/INT_PTR.  Leaving ctypes at
            # its default c_int return type truncates valid 64-bit handles and
            # can make a successful UAC launch look like a failure.
            shell_execute.restype = ctypes.c_void_p
            result = shell_execute(
                None,
                "runas",
                executable,
                parameters,
                cwd,
                0,
            )
            result_value = int(result or 0)
            if result_value <= 32:
                return False, OSError(result_value, "Windows refused to start the elevated updater")
            return True, None
        except Exception as error:
            return False, error

    def _launch_hidden_powershell_script(self, script_path, extra_args, elevated=False):
        create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        # The public launcher historically started the inner PyInstaller app
        # with ``app`` as its current directory. A child updater inherited
        # that directory and then Windows refused to move it, so the update
        # silently rolled back to the old version. Always start PowerShell
        # from a directory outside the installation tree.
        updater_cwd = tempfile.gettempdir()
        last_err = None
        for candidate in SettingsWindow._powershell_launch_candidates(self):
            try:
                arguments = [
                    "-NoProfile",
                    "-ExecutionPolicy", "Bypass",
                    "-WindowStyle", "Hidden",
                    "-File", script_path,
                    *extra_args,
                ]
                if elevated:
                    ok, error = SettingsWindow._launch_elevated_process(
                        self,
                        candidate,
                        arguments,
                        updater_cwd,
                    )
                    if ok:
                        return True, None
                    last_err = error
                    continue
                subprocess.Popen(
                    [candidate, *arguments],
                    creationflags=create_no_window,
                    cwd=updater_cwd,
                )
                return True, None
            except Exception as e:
                last_err = e
                continue
        return False, last_err

    def _launch_setup_updater(self, setup_path, latest_version):
        if portable_paths.is_windows_packaged():
            return False, "Microsoft Store manages updates for this package"
        if not getattr(sys, "frozen", False) or not _is_inno_installed_copy():
            return False, "Installer update is available only for an installed copy"

        app_dir = _portable_base_dir()
        exe_name = os.path.basename(_public_executable_path())
        current_pid = os.getpid()
        fd, script_path = tempfile.mkstemp(prefix="clickntranslate_setup_updater_", suffix=".ps1")
        os.close(fd)

        script = r'''param(
    [string]$AppDir,
    [string]$SetupPath,
    [int]$TargetPid,
    [string]$ExeName,
    [string]$ExpectedVersion
)
$logPath = Join-Path ([System.IO.Path]::GetTempPath()) "clickntranslate_update.log"
$setupLog = Join-Path ([System.IO.Path]::GetTempPath()) "clickntranslate_setup_update.log"
$ErrorActionPreference = 'Stop'

function Write-UpdateLog {
    param([string]$Message)
    $ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'
    Add-Content -Path $logPath -Value "[$ts] $Message" -ErrorAction SilentlyContinue
}

function Clear-PyInstallerEnv {
    Get-ChildItem Env: -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -like "_PYI_*" -or $_.Name -ieq "_MEIPASS2"
    } | ForEach-Object {
        Remove-Item -LiteralPath ("Env:" + $_.Name) -ErrorAction SilentlyContinue
    }
}

function Show-UpdateError {
    param([string]$Message)
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show(
            $Message,
            "Click'n'Translate update",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error
        ) | Out-Null
    } catch {}
}

Set-Location -LiteralPath ([System.IO.Path]::GetTempPath())
Write-UpdateLog "Installer updater start: AppDir=$AppDir; SetupPath=$SetupPath; TargetPid=$TargetPid; Expected=$ExpectedVersion"

try {
    $deadline = (Get-Date).AddSeconds(30)
    while (Get-Process -Id $TargetPid -ErrorAction SilentlyContinue) {
        if ((Get-Date) -gt $deadline) {
            Write-UpdateLog "Application did not exit; terminating process tree $TargetPid"
            & taskkill.exe /PID $TargetPid /T /F 2>&1 | ForEach-Object { Write-UpdateLog $_ }
            break
        }
        Start-Sleep -Milliseconds 250
    }

    $quotedDir = '"' + $AppDir.Replace('"', '') + '"'
    $quotedLog = '"' + $setupLog.Replace('"', '') + '"'
    $setupArguments = @(
        "/SILENT",
        "/SUPPRESSMSGBOXES",
        "/NOCANCEL",
        "/NORESTART",
        "/CLOSEAPPLICATIONS",
        "/FORCECLOSEAPPLICATIONS",
        "/NORESTARTAPPLICATIONS",
        "/LOGCLOSEAPPLICATIONS",
        "/DIR=$quotedDir",
        "/LOG=$quotedLog"
    )
    Write-UpdateLog "Starting Inno Setup with Windows Restart Manager"
    $setup = Start-Process -FilePath $SetupPath -ArgumentList $setupArguments -WorkingDirectory ([System.IO.Path]::GetTempPath()) -Wait -PassThru
    Write-UpdateLog "Setup exit code: $($setup.ExitCode)"
    if ($setup.ExitCode -ne 0) {
        throw "Installer exited with code $($setup.ExitCode). See $setupLog"
    }

    $targetExe = Join-Path $AppDir $ExeName
    if (-not (Test-Path -LiteralPath $targetExe)) {
        throw "Updated launcher was not installed: $targetExe"
    }
    $fileVersion = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($targetExe).FileVersion
    Write-UpdateLog "Installed launcher version: $fileVersion"
    if (-not $fileVersion -or -not $fileVersion.StartsWith($ExpectedVersion + ".")) {
        throw "Installed version $fileVersion does not match expected version $ExpectedVersion"
    }

    Clear-PyInstallerEnv
    Start-Process -FilePath $targetExe -WorkingDirectory $AppDir -ArgumentList '--show-after-update'
    Write-UpdateLog "Updated installed copy started successfully"
}
catch {
    $message = "The update could not be installed.`n`n$($_.Exception.Message)"
    Write-UpdateLog ("Installer updater failed: " + $_.Exception.Message)
    try {
        $fallbackExe = Join-Path $AppDir $ExeName
        if (Test-Path -LiteralPath $fallbackExe) {
            Clear-PyInstallerEnv
            Start-Process -FilePath $fallbackExe -WorkingDirectory $AppDir -ArgumentList '--show-after-update'
        }
    } catch {}
    Show-UpdateError $message
}
finally {
    Remove-Item -LiteralPath $SetupPath -Force -ErrorAction SilentlyContinue
    $packageDirectory = Split-Path -Parent $SetupPath
    if ($packageDirectory -and (Test-Path -LiteralPath $packageDirectory)) {
        Remove-Item -LiteralPath $packageDirectory -Recurse -Force -ErrorAction SilentlyContinue
    }
    Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue
}
'''
        try:
            with open(script_path, "w", encoding="utf-8") as script_file:
                script_file.write(script)
        except Exception as error:
            return False, f"Failed to create installer updater script: {error}"

        try:
            requires_elevation = SettingsWindow._install_dir_requires_elevation(self, app_dir)
            ok, error = SettingsWindow._launch_hidden_powershell_script(
                self,
                script_path,
                [
                    "-AppDir", app_dir,
                    "-SetupPath", setup_path,
                    "-TargetPid", str(current_pid),
                    "-ExeName", exe_name,
                    "-ExpectedVersion", str(latest_version),
                ],
                elevated=requires_elevation,
            )
            if ok:
                return True, None
            return False, f"Failed to launch installer updater: {error}"
        except Exception as error:
            return False, f"Failed to launch installer updater: {error}"

    def _launch_zip_updater(self, zip_path):
        if portable_paths.is_windows_packaged():
            return False, "Microsoft Store manages updates for this package"
        if not getattr(sys, "frozen", False):
            return False, "Auto-update is available only in packaged app"

        app_dir = _portable_base_dir()
        exe_name = os.path.basename(_public_executable_path())
        current_pid = os.getpid()

        fd, script_path = tempfile.mkstemp(prefix="clickntranslate_updater_", suffix=".ps1")
        os.close(fd)

        script = r"""param(
    [string]$AppDir,
    [string]$ZipPath,
    [int]$TargetPid,
    [string]$ExeName
)
$logPath = Join-Path ([System.IO.Path]::GetTempPath()) "clickntranslate_update.log"
$ErrorActionPreference = 'Stop'

function Write-UpdateLog {
    param([string]$Message)
    $ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'
    Add-Content -Path $logPath -Value "[$ts] $Message" -ErrorAction SilentlyContinue
}

function Clear-PyInstallerEnv {
    Get-ChildItem Env: -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -like "_PYI_*" -or $_.Name -ieq "_MEIPASS2"
    } | ForEach-Object {
        Remove-Item -LiteralPath ("Env:" + $_.Name) -ErrorAction SilentlyContinue
    }
}

function Test-PreservedInstallItem {
    param([System.IO.FileSystemInfo]$Item)
    if ($Item.Name -ieq "data" -or $Item.Name -ieq "ocr" -or $Item.Name -ieq "translators" -or $Item.Name -ieq "components") {
        return $true
    }
    if (-not $Item.PSIsContainer -and $Item.Name -match '^unins\d*\.(exe|dat|msg)$') {
        return $true
    }
    return $false
}

function Get-DescendantProcessIds {
    param([int]$RootPid)
    try {
        $snapshot = @(Get-CimInstance Win32_Process -ErrorAction Stop)
        $pending = New-Object System.Collections.Generic.Queue[int]
        $result = New-Object System.Collections.Generic.List[int]
        $pending.Enqueue($RootPid)
        while ($pending.Count -gt 0) {
            $parentPid = $pending.Dequeue()
            foreach ($process in $snapshot) {
                if ([int]$process.ParentProcessId -eq $parentPid -and -not $result.Contains([int]$process.ProcessId)) {
                    $childPid = [int]$process.ProcessId
                    $result.Add($childPid)
                    $pending.Enqueue($childPid)
                }
            }
        }
        return @($result)
    } catch {
        Write-UpdateLog ("Could not snapshot child processes: " + $_.Exception.Message)
        return @()
    }
}

$pathCanonicalizerAvailable = $true
try {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Text;

namespace ClickNTranslate {
    public static class NativePath {
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern uint GetLongPathNameW(
            string shortPath,
            StringBuilder longPath,
            uint bufferLength
        );

        public static string GetLongPath(string path) {
            var buffer = new StringBuilder(32768);
            var length = GetLongPathNameW(path, buffer, (uint)buffer.Capacity);
            return length > 0 && length < buffer.Capacity ? buffer.ToString() : path;
        }
    }
}
"@ -ErrorAction Stop
} catch {
    $pathCanonicalizerAvailable = $false
    Write-UpdateLog ("Could not load Windows path canonicalizer: " + $_.Exception.Message)
}

function Resolve-ComparablePath {
    param([string]$LiteralPath)
    $resolved = [System.IO.Path]::GetFullPath($LiteralPath)
    try {
        $resolved = (Get-Item -LiteralPath $resolved -Force -ErrorAction Stop).FullName
    } catch {}
    if ($pathCanonicalizerAvailable) {
        try {
            $resolved = [ClickNTranslate.NativePath]::GetLongPath($resolved)
        } catch {}
    }
    return $resolved.TrimEnd('\', '/')
}

function Stop-InstallProcesses {
    param([string]$InstallRoot, [int[]]$KnownChildPids)
    foreach ($childPid in @($KnownChildPids)) {
        if (Get-Process -Id $childPid -ErrorAction SilentlyContinue) {
            Write-UpdateLog "Stopping surviving application child process $childPid"
            Stop-Process -Id $childPid -Force -ErrorAction SilentlyContinue
        }
    }

    $rootPrefix = (Resolve-ComparablePath $InstallRoot) + [System.IO.Path]::DirectorySeparatorChar
    try {
        foreach ($process in @(Get-CimInstance Win32_Process -ErrorAction Stop)) {
            $executable = [string]$process.ExecutablePath
            $comparableExecutable = if ($executable) { Resolve-ComparablePath $executable } else { "" }
            if ($comparableExecutable.StartsWith($rootPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
                Write-UpdateLog "Stopping process from install directory: PID=$($process.ProcessId); Path=$executable"
                Stop-Process -Id ([int]$process.ProcessId) -Force -ErrorAction SilentlyContinue
            }
        }
    } catch {
        Write-UpdateLog ("Could not enumerate install-directory processes: " + $_.Exception.Message)
    }

    for ($attempt = 1; $attempt -le 40; $attempt++) {
        $remaining = @()
        try {
            $remaining = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
                $path = [string]$_.ExecutablePath
                $comparablePath = if ($path) { Resolve-ComparablePath $path } else { "" }
                $comparablePath.StartsWith($rootPrefix, [System.StringComparison]::OrdinalIgnoreCase)
            })
        } catch {}
        if ($remaining.Count -eq 0) { return }
        if ($attempt -eq 40) {
            throw "Application processes are still using files in $InstallRoot"
        }
        Start-Sleep -Milliseconds 250
    }
}

function Move-UpdateItemWithRetry {
    param(
        [string]$LiteralPath,
        [string]$Destination,
        [int]$Attempts = 120
    )
    for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
        try {
            Move-Item -LiteralPath $LiteralPath -Destination $Destination -Force
            return
        }
        catch {
            if ($attempt -ge $Attempts) { throw }
            Write-UpdateLog "Move attempt $attempt failed for ${LiteralPath}: $($_.Exception.Message)"
            Start-Sleep -Milliseconds 250
        }
    }
}

# Normalize the script location as an additional safeguard. The process is
# also created with a temp-directory cwd above; that creation-time setting is
# the part that reliably avoids the Windows directory lock.
Set-Location -LiteralPath ([System.IO.Path]::GetTempPath())

Write-UpdateLog "Updater start: AppDir=$AppDir; ZipPath=$ZipPath; Exe=$ExeName; TargetPid=$TargetPid"
Write-UpdateLog "Updater working directory: $(Get-Location)"
$knownChildPids = @(Get-DescendantProcessIds -RootPid $TargetPid)
Write-UpdateLog "Captured child process IDs: $($knownChildPids -join ',')"

$extractDir = $null
$backupDir = $null
$backupComplete = $false
$updateApplied = $false
try {
    $deadline = (Get-Date).AddSeconds(30)
    while (Get-Process -Id $TargetPid -ErrorAction SilentlyContinue) {
        if ((Get-Date) -gt $deadline) {
            Write-UpdateLog "Application did not exit in time, force terminating process tree $TargetPid"
            try { & taskkill.exe /PID $TargetPid /T /F 2>&1 | ForEach-Object { Write-UpdateLog $_ } } catch {}
            break
        }
        Start-Sleep -Milliseconds 300
    }

    Write-UpdateLog "Target app process is not running; start applying update"
    Stop-InstallProcesses -InstallRoot $AppDir -KnownChildPids $knownChildPids
    $extractDir = Join-Path ([System.IO.Path]::GetTempPath()) ("clickntranslate_extract_" + [Guid]::NewGuid().ToString("N"))
    New-Item -Path $extractDir -ItemType Directory -Force | Out-Null
    # The archive module shipped with newer PowerShell can be inherited by
    # Windows PowerShell 5.1 and call an unavailable .NET overload.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($ZipPath, $extractDir)
    Write-UpdateLog "Archive unpacked to $extractDir"

    $exeMatch = Get-ChildItem -LiteralPath $extractDir -Filter $ExeName -File -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($exeMatch) {
        $payloadRoot = $exeMatch.DirectoryName
    } else {
        throw "Update archive does not contain $ExeName"
    }
    Write-UpdateLog "Payload root: $payloadRoot"

    $payloadHasInternal = Test-Path -LiteralPath (Join-Path $payloadRoot "_internal")
    $payloadHasLauncherApp = Test-Path -LiteralPath (Join-Path $payloadRoot "app\ClicknTranslateApp.exe")
    $payloadHasLauncherInternal = Test-Path -LiteralPath (Join-Path $payloadRoot "app\_internal")
    if (-not $payloadHasInternal -and -not ($payloadHasLauncherApp -and $payloadHasLauncherInternal)) {
        throw "Update payload has neither a flat _internal directory nor app\ClicknTranslateApp.exe"
    }

    $appParent = Split-Path -Parent $AppDir
    $backupDir = Join-Path $appParent (".clickntranslate_backup_" + [Guid]::NewGuid().ToString("N"))
    New-Item -Path $backupDir -ItemType Directory -Force | Out-Null
    Write-UpdateLog "Program backup directory: $backupDir"

    Get-ChildItem -LiteralPath $AppDir -Force | ForEach-Object {
        if (Test-PreservedInstallItem $_) { return }
        Write-UpdateLog "Moving existing program item to backup: $($_.FullName)"
        Move-UpdateItemWithRetry -LiteralPath $_.FullName -Destination $backupDir
    }
    $backupComplete = $true

    Get-ChildItem -LiteralPath $payloadRoot -Force | ForEach-Object {
        if ($_.Name -ieq "data" -or $_.Name -ieq "ocr" -or $_.Name -ieq "translators" -or $_.Name -ieq "components") { return }
        Write-UpdateLog "Copying update item: $($_.FullName)"
        Copy-Item -LiteralPath $_.FullName -Destination $AppDir -Recurse -Force
    }

    if ($payloadHasInternal -and -not (Test-Path -LiteralPath (Join-Path $AppDir "_internal"))) {
        throw "Update payload copy failed: _internal directory is missing"
    }
    if ($payloadHasLauncherApp -and (
        -not (Test-Path -LiteralPath (Join-Path $AppDir "app\ClicknTranslateApp.exe")) -or
        -not (Test-Path -LiteralPath (Join-Path $AppDir "app\_internal"))
    )) {
        throw "Update payload copy failed: launcher app directory is incomplete"
    }

    $targetExe = Join-Path $AppDir $ExeName
    if (-not (Test-Path -LiteralPath $targetExe)) {
        Write-UpdateLog "Target executable not found by direct path, searching recursively"
        $fallback = Get-ChildItem -LiteralPath $AppDir -Filter $ExeName -File -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($fallback) {
            $targetExe = $fallback.FullName
        }
    }
    if (-not (Test-Path -LiteralPath $targetExe)) {
        throw "Target executable not found: $ExeName"
    }

    Write-UpdateLog "Starting updated executable: $targetExe"
    Clear-PyInstallerEnv
    Start-Process -FilePath $targetExe -WorkingDirectory $AppDir -ArgumentList '--show-after-update'
    Write-UpdateLog "Updated executable started"
    $updateApplied = $true
}


catch {
    Write-UpdateLog ("Updater failed: " + $_.Exception.Message)
    if ($backupDir -and (Test-Path -LiteralPath $backupDir)) {
        try {
            if ($backupComplete) {
                Get-ChildItem -LiteralPath $AppDir -Force | ForEach-Object {
                    if (Test-PreservedInstallItem $_) { return }
                    Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
                }
            }
            Get-ChildItem -LiteralPath $backupDir -Force | ForEach-Object {
                Write-UpdateLog "Restoring program item from backup: $($_.FullName)"
                Move-Item -LiteralPath $_.FullName -Destination $AppDir -Force
            }
            Write-UpdateLog "Previous version restored after updater failure"
        }
        catch {
            Write-UpdateLog ("Rollback failed: " + $_.Exception.Message)
        }
    }
    try {
        $fallbackExe = Join-Path $AppDir $ExeName
        if (Test-Path -LiteralPath $fallbackExe) {
            Write-UpdateLog "Launching fallback executable after updater failure: $fallbackExe"
            Clear-PyInstallerEnv
            Start-Process -FilePath $fallbackExe -WorkingDirectory $AppDir -ArgumentList '--show-after-update'
        }
    } catch {}
}
finally {
    if ($extractDir -and (Test-Path -LiteralPath $extractDir)) {
        Remove-Item -LiteralPath $extractDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path -LiteralPath $ZipPath) {
        Remove-Item -LiteralPath $ZipPath -Force -ErrorAction SilentlyContinue
    }
    if ($backupDir -and (Test-Path -LiteralPath $backupDir)) {
        if ($updateApplied) {
            Write-UpdateLog "Removing successful-update backup: $backupDir"
            Remove-Item -LiteralPath $backupDir -Recurse -Force -ErrorAction SilentlyContinue
        }
        elseif (-not (Get-ChildItem -LiteralPath $backupDir -Force -ErrorAction SilentlyContinue)) {
            Remove-Item -LiteralPath $backupDir -Force -ErrorAction SilentlyContinue
        }
        else {
            Write-UpdateLog "Preserving non-empty rollback backup for recovery: $backupDir"
        }
    }
    Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue
}
"""
        try:
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(script)
        except Exception as e:
            return False, f"Failed to create updater script: {e}"

        try:
            requires_elevation = SettingsWindow._install_dir_requires_elevation(self, app_dir)
            ok, err = SettingsWindow._launch_hidden_powershell_script(
                self,
                script_path,
                [
                    "-AppDir", app_dir,
                    "-ZipPath", zip_path,
                    "-TargetPid", str(current_pid),
                    "-ExeName", exe_name,
                ],
                elevated=requires_elevation,
            )
            if ok:
                return True, None
            return False, f"Failed to launch updater: {err}"
        except Exception as e:
            return False, f"Failed to launch updater: {e}"

    @QtCore.pyqtSlot()
    def _on_update_cancelled(self):
        self._finish_update_transfer('cancelled')

    @pyqtSlot(str)
    def _on_update_failed(self, error_text):
        self._finish_update_transfer('failed', error=error_text)

    def _finish_update_transfer(self, state, **values):
        self._update_in_progress = False
        self._set_parent_update_flow_active(False)
        self._update_phase = 'idle'
        self._cleanup_update_temp_dir()
        self._update_cancel_requested.clear()
        self._set_update_controls_enabled(True)
        update_dialog.transfer_result(self, state, **values)

    def _friendly_update_error(self, error_text, lang=None):
        raw = str(error_text or "").strip()
        logger.error("Update failed: %s", raw)
        language = lang or getattr(
            getattr(self, "parent", None),
            "current_interface_language",
            "en",
        )
        lowered = raw.lower()
        if not platform_support.IS_WINDOWS and any(token in lowered for token in (
                'permission', 'not writable', 'writable application folder', 'access is denied')):
            locations = {
                'ru': 'Папка приложения недоступна для записи. Переместите приложение в свою папку Applications или домашнюю папку и повторите обновление. Текущая версия сохранена.',
                'en': 'The application folder is not writable. Move the app to your own Applications or home folder and retry. The current version was kept.',
                'es': 'No se puede escribir en la carpeta. Mueve la aplicación a tu carpeta Applications o personal y reintenta. Se conservó la versión actual.',
                'de': 'Der App-Ordner ist nicht beschreibbar. Verschieben Sie die App in Ihren Applications- oder persönlichen Ordner und versuchen Sie es erneut. Die aktuelle Version blieb erhalten.',
                'fr': 'Le dossier est protégé en écriture. Déplacez l’application dans votre dossier Applications ou personnel et réessayez. La version actuelle est conservée.',
                'zh': '应用文件夹不可写。请将应用移到个人 Applications 或主目录后重试，当前版本已保留。',

                'pt': ('A pasta do aplicativo não é gravável. Mova o aplicativo para seus próprios Aplicativos ou pasta '
                 'inicial e tente novamente. A versão atual foi mantida.'),
                'it': ("La cartella dell'applicazione non è scrivibile. Sposta l'app nelle tue Applicazioni o nella "
                 'cartella Home e riprova. È stata mantenuta la versione attuale.'),

                'ar': ('لا يمكن الكتابة في مجلد التطبيق. انقل التطبيق إلى مجلد التطبيقات الخاص بك أو مجلدك الشخصي ثم '
                 'حاول مجددًا. احتُفظ بالإصدار الحالي.'),

                'tr': ('Uygulama klasörüne yazılamıyor. Uygulamayı kendi Applications veya ev klasörünüze taşıyıp tekrar '
                 'deneyin. Mevcut sürüm korundu.'),
                'hi': ('ऐप फ़ोल्डर में लिख नहीं सकते। ऐप को अपने Applications या होम फ़ोल्डर में रखकर फिर आज़माएँ। '
                 'मौजूदा संस्करण सुरक्षित है।'),
                'id': ('Folder aplikasi tidak dapat ditulisi. Pindahkan ke folder Applications pribadi atau folder '
                 'beranda dan coba lagi. Versi saat ini dipertahankan.'),
            }
            return locations.get(language, locations['en'])
        if any(token in lowered for token in ("access is denied", "permission", "winerror 5", "administrator")):
            key = "folder_denied"
        elif any(token in lowered for token in ("missing its sha256", "release checksum is invalid")):
            key = "verify_unavailable"
        elif any(token in lowered for token in ("checksum", "sha256", "not a valid", "not a zip", "damaged", "не является zip")):
            key = "package_invalid"
        elif any(token in lowered for token in ("incompleteread", "connection", "timeout", "interrupted repeatedly", "download")):
            key = "transfer_interrupted"
        else:
            key = "kept_current"
        return update_text(language, key)

    @pyqtSlot(str)
    def _on_update_ready_to_restart(self, latest_version):
        self._update_in_progress = True
        self._update_phase = "restarting"
        self._update_temp_dir = ""
        self._update_cancel_requested.clear()

        lang = self.parent.current_interface_language
        self._pending_update_source = None
        self._set_update_controls_enabled(False, update_text(lang, "restarting"))
        self._show_update_progress('restart_ready', version=latest_version)
        QtCore.QTimer.singleShot(800, self._exit_application_for_update_restart)

    @QtCore.pyqtSlot()
    def _exit_application_for_update_restart(self):
        kill_timer = threading.Timer(2.0, lambda: os._exit(0))
        kill_timer.daemon = True
        kill_timer.start()

        parent = getattr(self, "parent", None)
        try:
            if parent is not None:
                if hasattr(parent, "force_quit"):
                    parent.force_quit = True
                tray_icon = getattr(parent, "tray_icon", None)
                if tray_icon is not None:
                    try:
                        tray_icon.hide()
                    except Exception:
                        pass
                exit_app = getattr(parent, "exit_app", None)
                if callable(exit_app):
                    exit_app()
                    return
        except BaseException:
            pass

        app = QApplication.instance()
        if app is not None:
            app.quit()
        os._exit(0)

    def _apply_action_panel_style(self):
        """Connected actions use the same palette and states as dialog buttons."""
        from button_styles import connected_action_panel
        dark = self.parent.current_theme != "Светлая"
        panel_names = ('settings_action_panel', 'translation_action_panel',
                       'ocr_action_panel', 'game_action_panel')
        for name in panel_names + ('settings_transfer_panel',):
            panel = getattr(self, name, None)
            if panel is None or sip.isdeleted(panel):
                continue
            connected_action_panel(panel, dark, role_for=lambda button:
                'danger' if button is getattr(self, 'reset_btn', None) else 'secondary')

    def apply_theme(self):
        THEMES_LOCAL = {
            "Темная": {
                "background": "#121212",
                "text_color": "#ffffff",
            },
            "Светлая": {
                "background": "#f0edf3",
                "text_color": "#241f2a",
            }
        }
        theme = THEMES_LOCAL.get(self.parent.current_theme) or next(iter(THEMES_LOCAL.values()))
        self._ui_theme = self.parent.current_theme
        dark = self.parent.current_theme != "Светлая"
        disabled_text = "#756B80" if dark else "#7c7087"
        report_hover = "#211b29" if dark else "#ded6e5"
        style = f"""
            QWidget {{
                background-color: {theme['background']};
            }}
            {tooltip_stylesheet(dark)}
            QLabel {{
                color: {theme['text_color']};
                font-size: 16px;
            }}
            QCheckBox {{
                color: {theme['text_color']};
                font-size: 16px;
                spacing: 10px;
            }}
            QCheckBox::indicator {{
                /* Only the size is set here. Colouring the indicator through
                   the stylesheet would replace the platform rendering and take
                   the check mark with it, so AccentControlStyle paints it. */
                width: 20px;
                height: 20px;
            }}
            QCheckBox:disabled {{
                color: {disabled_text};
            }}
            QLabel:disabled {{ color: {disabled_text}; }}

            QWidget#assistantOptions QLabel:disabled {{
                color: {disabled_text};
            }}
            QLabel#assistantSection {{ color: #a88bcc; font-size: 13px; font-weight: 700; }}
            QLabel#assistantNote {{ color: {'#aaa0b8' if dark else '#71667d'}; font-size: 12px; }}
            QLabel#assistantFieldLabel {{ font-size:13px; }}
            QLabel#assistantMascotPreview {{
                background:{'#19171d' if dark else '#f8f6fb'};
                border:1px solid {'#403749' if dark else '#ded5e8'};
                border-radius:8px;
            }}
            QWidget#assistantVisibility QCheckBox {{ font-size:14px; spacing:8px; }}
            QWidget#assistantOptions QSpinBox {{
                color:{theme['text_color']}; background:{'#211d28' if dark else '#f2edf6'};
                border:1px solid {'#584963' if dark else '#bcaacb'};
                border-radius:6px; padding:2px 6px; font-size:13px;
            }}
            QLabel#gameSettingsHeading {{
                color: #A97BDD;
                font-size: 16px;
                font-weight: 800;
            }}
            QLabel#gameSettingsLabel {{
                color: {theme['text_color']};
                font-size: 14px;
                font-weight: 400;
            }}
            QLabel#gameWorkflowNote {{
                color: {theme['text_color']};
                font-size: 13px;
                font-weight: 400;
            }}


        """ + standard_buttons(dark, compact=True)
        style += button_qss(dark, 'secondary', 'QToolButton#assistantAppearance', compact=True)
        style += 'QToolButton#assistantAppearance { padding-left:5px; padding-right:5px; }'
        style += button_qss(dark, 'secondary', 'QPushButton#assistantCategory', compact=True)
        style += 'QWidget#uiScaleControl { background:transparent; }'
        style += f'''QLabel#translationResultFontPreview {{
            background:{'#17181d' if dark else '#e9e4ed'};
            color:{'#f4f6fb' if dark else '#202124'};
            border:1px solid {'#3d3948' if dark else '#d7cde7'};
            border-radius:7px; padding:2px 6px;
        }}'''
        set_widget_stylesheet(self, style)
        for control in self.findChildren(StepperFrame):
            control.set_theme(dark, inset=False)
        assistant_page = getattr(self, 'settings_assistant_page', None)
        if assistant_page is not None:
            assistant_page.refresh_custom_icon()
        self._apply_action_panel_style()
        install_accent_controls(self, dark=self.parent.current_theme != "Светлая")
        from settings_categories import fit_dynamic_flags
        fit_dynamic_flags(self)
        navigation = getattr(self, "settings_page_navigation", None)
        if navigation is not None:
            try:
                navigation.set_dark(self.parent.current_theme != "Светлая")
            except RuntimeError:
                pass
        for dot in getattr(self, "settings_page_dots", ()):
            try:
                dot.set_dark(self.parent.current_theme != "Светлая")
            except RuntimeError:
                pass
        # The theme sets the font this box is measured with, so its width can
        # only be worked out here.
        self._fit_copy_translated_checkbox()
        for combo_name in (
            "ocr_engine_combo",
            "translator_combo",
            "selection_quick_translate_mode_combo",
            "game_source_combo",
            "game_target_combo",
            "game_template_combo",
        ):
            combo = getattr(self, combo_name, None)
            if combo is not None:
                try:
                    if combo_name.startswith("game_"):
                        self._apply_game_language_combo_style(combo)
                    else:
                        self._apply_engine_combo_style(combo)
                except RuntimeError:
                    pass
        for result_control in (getattr(self, "result_window_control", None),
                               getattr(self, "capture_memory_modes", None)):
            if result_control is None:
                continue
            try:
                # Same styling as the engine pickers: the three rows now live in
                # a drop-down, so they must not drift apart visually.
                self._apply_engine_combo_style(result_control)
                # The row ticks are painted pixmaps, so they have to be redrawn
                # for the new palette rather than restyled.
                result_control.set_dark(self.parent.current_theme != "Светлая")
                # The popup is its own top-level widget and misses the sweep
                # install_accent_controls does over this window.
                install_accent_controls(
                    result_control.view(), dark=self.parent.current_theme != "Светлая"
                )
            except RuntimeError:
                pass

        self._refresh_secondary_view_theme()
        dialog = getattr(self, '_language_manager_dialog', None)
        if dialog is not None and not sip.isdeleted(dialog):
            dialog._apply_style()
            dialog._apply_package_tab_styles()
        secondary_kind = getattr(self, "_secondary_view_kind", None)
        if secondary_kind == "history":
            try:
                self.load_history_embedded()
            except RuntimeError:
                self.history_scroll_area = None
        elif secondary_kind == "copy_history":
            try:
                self.load_copy_history_embedded()
            except RuntimeError:
                self.copy_history_scroll_area = None

    def refresh_current_language(self):
        """Relabel the current destination without returning to General."""
        kind = getattr(self, '_secondary_view_kind', None)
        page = getattr(self, '_settings_page_index', 0)
        area_name = {'history': 'history_scroll_area', 'copy_history': 'copy_history_scroll_area'}.get(kind)
        area = getattr(self, area_name, None) if area_name else self._settings_scroll_for_page(page)
        position = area.verticalScrollBar().value() if area is not None and not sip.isdeleted(area) else 0
        rebuild = {'hotkeys': self.show_hotkeys_screen, 'history': self.show_history_view,
                   'copy_history': self.show_copy_history_view}.get(kind)
        if rebuild is not None:
            rebuild()
            self._ui_language = self.parent.current_interface_language
            self.apply_theme()
        else:
            from settings_retranslate import retranslate
            retranslate(self)
        area = getattr(self, area_name, None) if area_name else self._settings_scroll_for_page(page)
        if area is not None and not sip.isdeleted(area):
            # Layouts calculate the final scroll range after the translated
            # controls have been polished; restore position in that turn.
            layout = area.widget().layout() if area_name else None
            pager = (getattr(layout, '_history_pager', None)
                     if layout is not None and not sip.isdeleted(layout) else None)
            if pager is not None and not sip.isdeleted(pager):
                # Materialize only enough batches to reach the old position.
                pager.restore_position(position)
            else:
                QtCore.QTimer.singleShot(0, lambda area=area: (
                    area.verticalScrollBar().setValue(position) if not sip.isdeleted(area) else None))

    def update_language(self):
        self.init_ui()
        # init_ui() creates a completely new widget tree. Reapply both the
        # palette and AccentControlStyle to those new controls immediately;
        # otherwise reparented OCR check boxes fall back to Windows' native
        # white squares and font-dependent size hints move the footer rows.
        self.apply_theme()
        # The package manager builds all of its text once, from the language it
        # was created with, and it is kept alive between openings — so without
        # this it stays in the old language until the app restarts.
        self._relanguage_language_manager()

    def _relanguage_language_manager(self):
        dialog = getattr(self, "_language_manager_dialog", None)
        if dialog is None:
            return
        current = getattr(self.parent, "current_interface_language", "en")
        try:
            if dialog.lang == current:
                return
            # Never pull the window out from under a running install: it owns
            # the progress dialog and the worker's cancel flag. It will be
            # rebuilt the next time it is opened instead.
            if _package_mutation_busy(self):
                return
            was_visible = dialog.isVisible()
            api_edits = dialog.api_page.edit_state() if was_visible and dialog.api_page is not None else None
            sections = (
                dialog.tabs.currentIndex(),
                dialog.ocr_tabs.currentIndex(),
                dialog.translation_tabs.currentIndex(),
            )
            geometry = dialog.geometry()
            dialog.close()
            dialog.deleteLater()
        except RuntimeError:
            self._language_manager_dialog = None
            return
        self._language_manager_dialog = None
        if not was_visible:
            return

        fresh = OcrLanguageManagerDialog(self)
        self._language_manager_dialog = fresh
        if api_edits is not None:
            fresh._ensure_api_page(api_edits)
        # Put the user back on the tab they were reading, where they left it.
        fresh.tabs.setCurrentIndex(sections[0])
        fresh.ocr_tabs.setCurrentIndex(sections[1])
        fresh.translation_tabs.setCurrentIndex(sections[2])
        fresh.show()
        fresh.setGeometry(geometry)
        fresh.raise_()
        fresh.activateWindow()

    def eventFilter(self, obj, event):
        # It used to keep the pickers' × buttons positioned. Those are gone —
        # engines are removed from their own tab in Language packages now — but
        # the filter stays installed so a future watcher has somewhere to live.
        return super().eventFilter(obj, event)

    def _save_result_window_modes(self, *_args):
        control = getattr(self, "result_window_control", None)
        if control is None:
            return
        # Storage remains "hidden modes" for compatibility, while the screen
        # presents the friendlier inverse: a ticked row means SHOW the window.
        from main import RESULT_WINDOW_MODES

        checked = set(control.checked_modes())
        hidden_modes = [mode for mode in RESULT_WINDOW_MODES if mode not in checked]
        if self.auto_save_setting("result_window_hidden_modes", hidden_modes) is False:
            return
        complete_guide_step = getattr(self.parent, "_complete_guide_step", None)
        if callable(complete_guide_step):
            complete_guide_step("result_window")

    def _restore_settings_view(self):
        try:
            app = QApplication.instance()
            if app is not None:
                app.setQuitOnLastWindowClosed(False)
            if self.parent is not None:
                if not self.parent.isVisible():
                    self.parent.show()
            if not self.isVisible():
                self.show()
        except Exception:
            pass

    def _set_parent_topmost_for_tesseract_install(self, enabled):
        parent = getattr(self, "parent", None)
        if parent is None:
            return
        try:
            is_topmost = bool(parent.windowFlags() & Qt.WindowStaysOnTopHint)
            if not enabled and self._parent_was_topmost_before_tesseract is None:
                self._parent_was_topmost_before_tesseract = is_topmost
            should_be_topmost = enabled and bool(self._parent_was_topmost_before_tesseract)
            if is_topmost == should_be_topmost:
                return
            was_visible = parent.isVisible()
            parent.setWindowFlag(Qt.WindowStaysOnTopHint, should_be_topmost)
            if was_visible:
                parent.show()
        except Exception:
            pass

    def _restore_parent_topmost_after_tesseract_install(self):
        self._set_parent_topmost_for_tesseract_install(True)
        self._parent_was_topmost_before_tesseract = None

    def _portable_app_dir(self):
        return _portable_base_dir()

    def _local_tesseract_dir(self):
        from component_runtime import managed_runtime
        runtime = managed_runtime('tesseract')
        if runtime:
            return str(Path(runtime['command'][0]).parent)
        return os.path.join(self._portable_app_dir(), "ocr", "tesseract")

    def _local_rapidocr_dir(self):
        from component_runtime import managed_runtime
        runtime = managed_runtime()
        if runtime:
            return str(runtime['folder'])
        return os.path.join(self._portable_app_dir(), "ocr", "rapidocr")

    def _local_easyocr_dir(self):
        from component_runtime import managed_runtime
        runtime = managed_runtime('easyocr')
        if runtime:
            return str(runtime['folder'])
        return os.path.join(self._portable_app_dir(), "ocr", "easyocr")

    def _find_tesseract_exe_under(self, root_dir):
        if not root_dir or not os.path.isdir(root_dir):
            return ""
        if platform_support.IS_MAC:
            from macos_tesseract import managed_command
            return managed_command(root_dir)
        direct_path = os.path.join(root_dir, "tesseract.exe")
        if os.path.isfile(direct_path):
            return direct_path
        for current_root, _dirs, files in os.walk(root_dir):
            for name in files:
                if name.lower() == "tesseract.exe":
                    return os.path.join(current_root, name)
        return ""

    def _find_local_tesseract_exe(self):
        from component_runtime import managed_runtime
        runtime = managed_runtime('tesseract')
        if runtime:
            return runtime['command'][0]
        return self._find_tesseract_exe_under(self._local_tesseract_dir())

    def _find_available_tesseract_exe(self):
        local_exe = self._find_local_tesseract_exe()
        if local_exe:
            return local_exe
        path_exe = platform_support.system_tesseract_command()
        if path_exe:
            return path_exe
        if not platform_support.IS_WINDOWS:
            return ""
        for path in [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            os.path.join(os.path.expanduser("~"), "AppData", "Local", "Tesseract-OCR", "tesseract.exe"),
        ]:
            if os.path.isfile(path):
                return path
        return ""

    def _rapidocr_candidate_paths_under(self, root_dir):
        candidates = [
            root_dir,
            os.path.join(root_dir, 'runtime/python/lib/python3.12/site-packages'),
            os.path.join(root_dir, 'runtime', 'site-packages'),
            os.path.join(root_dir, "site-packages"),
            os.path.join(root_dir, "Lib", "site-packages"),
            os.path.join(root_dir, "lib", "site-packages"),
        ]
        try:
            for name in os.listdir(root_dir):
                lower = name.lower()
                if lower.startswith("python") or lower in {"venv", ".venv"}:
                    candidates.append(os.path.join(root_dir, name, "Lib", "site-packages"))
                    candidates.append(os.path.join(root_dir, name, "lib", "site-packages"))
        except Exception:
            pass
        unique = []
        seen = set()
        for path in candidates:
            normalized = os.path.normcase(os.path.abspath(path))
            if normalized in seen or not os.path.isdir(path):
                continue
            seen.add(normalized)
            unique.append(os.path.abspath(path))
        return unique

    def _rapidocr_package_present_under(self, root_dir):
        if not root_dir or not os.path.isdir(root_dir):
            return False
        has_core = False
        has_backend = False
        for path in self._rapidocr_candidate_paths_under(root_dir):
            names = set()
            try:
                names = {name.lower() for name in os.listdir(path)}
            except Exception:
                continue
            if "rapidocr" in names or "rapidocr_onnxruntime" in names:
                has_core = True
            if "onnxruntime" in names or "rapidocr_onnxruntime" in names:
                has_backend = True
        return has_core and has_backend

    def _local_rapidocr_installed(self):
        return self._rapidocr_package_present_under(self._local_rapidocr_dir())

    @staticmethod
    def _module_available_without_import(*module_names):
        """Check an optional runtime without executing its package import.

        Importing EasyOCR pulls Torch and importing RapidOCR pulls ONNX Runtime.
        Doing either from a combo-box signal blocks Qt's UI thread for a
        noticeable amount of time.  Runtime validation still happens in the
        background installer/worker; selection only needs a cheap presence
        check.
        """
        for module_name in module_names:
            try:
                if importlib.util.find_spec(module_name) is not None:
                    return True
            except (ImportError, AttributeError, ValueError):
                continue
        return False

    def _rapidocr_runtime_installed(self):
        if self._local_rapidocr_installed():
            return True
        if platform_support.IS_MAC and getattr(sys, 'frozen', False):
            # The Mac GUI deliberately excludes ONNX/RapidOCR. Its bundled
            # helper owns them; find_spec in the GUI cannot see that archive.
            import ocr
            if ocr._native_ocr_worker_path():
                return True
        return self._module_available_without_import(
            "rapidocr", "rapidocr_onnxruntime"
        )

    def _easyocr_package_present_under(self, root_dir):
        if not root_dir or not os.path.isdir(root_dir):
            return False
        for path in self._rapidocr_candidate_paths_under(root_dir):
            try:
                names = {name.lower() for name in os.listdir(path)}
            except Exception:
                continue
            if "easyocr" in names:
                return True
        return False

    def _local_easyocr_installed(self):
        from component_runtime import managed_runtime
        from component_easyocr import legacy_disabled
        if managed_runtime('easyocr'):
            return True
        if managed_install_supported() and legacy_disabled():
            return False
        return self._easyocr_package_present_under(self._local_easyocr_dir())

    def _easyocr_runtime_installed(self):
        from component_easyocr import legacy_disabled
        from component_runtime import managed_runtime
        if managed_install_supported() and not managed_runtime('easyocr') and legacy_disabled():
            return False
        if self._local_easyocr_installed():
            return True
        return self._module_available_without_import("easyocr")

    def _reset_tesseract_runtime_cache(self):
        try:
            import ocr
            if hasattr(ocr, "ScreenCaptureOverlay"):
                ocr.ScreenCaptureOverlay._tesseract_cmd_cache = None
            ocr._ocr_config_cache = None
            ocr._ocr_config_revision = None
        except Exception:
            pass

    def _reset_rapidocr_runtime_cache(self, clear_modules=False):
        try:
            import ocr
            if hasattr(ocr, "reset_rapidocr_runtime_cache"):
                ocr.reset_rapidocr_runtime_cache(clear_modules=clear_modules)
            ocr._ocr_config_cache = None
            ocr._ocr_config_revision = None
        except Exception:
            pass

    def _reset_easyocr_runtime_cache(self, clear_modules=False):
        try:
            import ocr
            if hasattr(ocr, "reset_easyocr_runtime_cache"):
                ocr.reset_easyocr_runtime_cache(clear_modules=clear_modules)
            ocr._ocr_config_cache = None
            ocr._ocr_config_revision = None
        except Exception:
            pass

    def _rapidocr_importable_status(self):
        try:
            import ocr
            if hasattr(ocr, "rapidocr_importable"):
                return ocr.rapidocr_importable()
        except Exception as exc:
            return False, str(exc)
        return False, "RapidOCR import check is unavailable"

    def _easyocr_importable_status(self):
        try:
            import ocr
            if hasattr(ocr, "easyocr_importable"):
                return ocr.easyocr_importable()
        except Exception as exc:
            return False, str(exc)
        return False, "EasyOCR import check is unavailable"

    def _rapidocr_runtime_status(self):
        try:
            import ocr
            if hasattr(ocr, "rapidocr_status"):
                return ocr.rapidocr_status()
        except Exception as exc:
            return False, str(exc)
        return False, "RapidOCR runtime check is unavailable"

    def _set_ocr_combo_silently(self, engine_name):
        if not hasattr(self, "ocr_engine_combo"):
            return
        if self.ocr_engine_combo.findData(engine_name) < 0:
            self._refresh_ready_engine_choices()
        self.ocr_engine_combo.blockSignals(True)
        self.ocr_engine_combo.setCurrentText(engine_name)
        self.ocr_engine_combo.blockSignals(False)

    def handle_ocr_engine_change(self, text):
        from api_providers import VISION_ENGINES, validate, ProviderError
        if text in VISION_ENGINES:
            if self.save_ocr_engine(text) is False:
                return
            provider = VISION_ENGINES[text]
            try:
                item = validate(provider, self.parent.config)
                if not item['vision']:
                    raise ProviderError('Image input is disabled')
            except ProviderError:
                from provider_settings import show_provider_settings
                QtCore.QTimer.singleShot(0, lambda: show_provider_settings(self, provider))
            return
        if text == RAPIDOCR_ENGINE_DISPLAY:
            self._handle_rapidocr_engine_change()
            return
        if text == EASYOCR_ENGINE_DISPLAY:
            self._handle_easyocr_engine_change()
            return
        if text != "Tesseract":
            self.save_ocr_engine(text)
            return

        default_engine = platform_support.default_ocr_engine()
        self.previous_ocr_engine = self.parent.config.get("ocr_engine", default_engine)
        if self._find_available_tesseract_exe():
            self.save_ocr_engine("Tesseract")
            return

        lang = self.parent.current_interface_language
        if platform_support.IS_LINUX and not managed_install_supported():
            # Linux distributions package Tesseract, so the app points at the
            # package manager instead of downloading an installer.
            self._show_linux_tesseract_hint(lang)
            self._set_ocr_combo_silently(self.previous_ocr_engine or default_engine)
            self.save_ocr_engine(self.previous_ocr_engine or default_engine)
            return

        msg = QMessageBox(self)
        msg.setWindowTitle(engine_text(lang, "not_found", engine="Tesseract"))
        msg.setText(engine_text(lang, "tesseract_prompt"))
        msg.setIcon(QMessageBox.Question)
        msg.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        msg.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        yes_btn = msg.addButton(engine_text(lang, "install"), QMessageBox.YesRole)
        msg.addButton(engine_text(lang, "cancel"), QMessageBox.NoRole)
        msg.exec_()
        if msg.clickedButton() == yes_btn:
            self.start_tesseract_install()
            return

        self._set_ocr_combo_silently(self.previous_ocr_engine or default_engine)
        self.save_ocr_engine(self.previous_ocr_engine or default_engine)

    def _show_linux_tesseract_hint(self, lang):
        """Tell a Linux user which package provides Tesseract."""
        command = platform_support.tesseract_install_hint()
        message = engine_text(lang, "linux_tesseract_hint", command=command)
        msg = QMessageBox(self)
        msg.setWindowTitle(engine_text(lang, "not_found", engine="Tesseract"))
        msg.setText(message)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        msg.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        msg.exec_()

    def _handle_easyocr_engine_change(self):
        self.previous_ocr_engine = self.parent.config.get("ocr_engine", platform_support.default_ocr_engine())
        if self._easyocr_runtime_installed():
            self.save_ocr_engine(EASYOCR_ENGINE_DISPLAY)
            return

        lang = self.parent.current_interface_language
        msg = QMessageBox(self)
        msg.setWindowTitle(engine_text(lang, "not_found", engine="EasyOCR"))
        msg.setText(engine_text(lang, "easyocr_prompt"))
        msg.setIcon(QMessageBox.Question)
        msg.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        msg.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        yes_btn = msg.addButton(engine_text(lang, "install"), QMessageBox.YesRole)
        msg.addButton(engine_text(lang, "cancel"), QMessageBox.NoRole)
        msg.exec_()
        if msg.clickedButton() == yes_btn:
            self.start_easyocr_install()
            return

        self._set_ocr_combo_silently(self.previous_ocr_engine or platform_support.default_ocr_engine())
        self.save_ocr_engine(self.previous_ocr_engine or platform_support.default_ocr_engine())

    def _handle_rapidocr_engine_change(self):
        self.previous_ocr_engine = self.parent.config.get("ocr_engine", platform_support.default_ocr_engine())
        if self._rapidocr_runtime_installed():
            self.save_ocr_engine(RAPIDOCR_ENGINE_DISPLAY)
            return

        lang = self.parent.current_interface_language
        msg = QMessageBox(self)
        msg.setWindowTitle(engine_text(lang, "not_found", engine="RapidOCR"))
        msg.setText(engine_text(lang, "rapidocr_prompt"))
        msg.setIcon(QMessageBox.Question)
        msg.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        msg.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        yes_btn = msg.addButton(engine_text(lang, "install"), QMessageBox.YesRole)
        msg.addButton(engine_text(lang, "cancel"), QMessageBox.NoRole)
        msg.exec_()
        if msg.clickedButton() == yes_btn:
            self.start_rapidocr_install()
            return

        self._set_ocr_combo_silently(self.previous_ocr_engine or platform_support.default_ocr_engine())
        self.save_ocr_engine(self.previous_ocr_engine or platform_support.default_ocr_engine())

    def _delete_local_tesseract_dir(self):
        try:
            from component_catalog import component_store_path
            from component_store import ComponentStore
            ComponentStore(component_store_path()).remove('ocr.tesseract')
            # A migrated portable install remains as a recovery copy until the
            # user explicitly removes the engine. Never delete a generation
            # directly: an OCR child may still hold its lease.
            tesseract_dir = os.path.join(self._portable_app_dir(), 'ocr', 'tesseract')
            if os.path.isdir(tesseract_dir):
                shutil.rmtree(tesseract_dir, ignore_errors=False)
            self._reset_tesseract_runtime_cache()
            return True, ""
        except Exception as e:
            return False, str(e)

    def _delete_local_rapidocr_dir(self):
        from component_runtime import managed_runtime
        if managed_runtime():
            from component_catalog import component_store_path
            from component_store import ComponentStore
            ComponentStore(component_store_path()).remove('ocr.rapidocr')
            self._reset_rapidocr_runtime_cache(clear_modules=True)
            return True, ''
        rapidocr_dir = self._local_rapidocr_dir()
        if not os.path.isdir(rapidocr_dir):
            return True, ""
        try:
            shutil.rmtree(rapidocr_dir, ignore_errors=False)
            self._reset_rapidocr_runtime_cache(clear_modules=True)
            return True, ""
        except Exception as e:
            return False, str(e)

    def _delete_local_easyocr_dir(self):
        from component_runtime import managed_runtime
        if managed_runtime('easyocr'):
            from component_easyocr import remove
            try:
                remove()
                self._reset_easyocr_runtime_cache(clear_modules=True)
                return True, ''
            except Exception as error:
                return False, str(error)
        easyocr_dir = self._local_easyocr_dir()
        if not os.path.isdir(easyocr_dir):
            return True, ""
        try:
            shutil.rmtree(easyocr_dir, ignore_errors=False)
            self._reset_easyocr_runtime_cache(clear_modules=True)
            return True, ""
        except Exception as e:
            return False, str(e)

    def save_ocr_engine(self, text):
        changed = self.parent.config.get('ocr_engine') != text
        if self.auto_save_setting("ocr_engine", text) is False:
            return False
        from provider_settings import refresh_provider_routing
        refresh_provider_routing(self)
        if changed:
            from ocr_readiness import selected
            selected(self.parent.config)

    def _local_hymt_dir(self):
        return os.path.join(self._portable_app_dir(), "translators", "hymt")

    def _delete_local_hymt_dir(self):
        from component_runtime import managed_runtime
        if managed_runtime('hymt'):
            from component_hymt import remove
            try:
                remove()
                self._reset_hymt_runtime_cache()
                return True, ''
            except Exception as error:
                return False, str(error)
        hymt_dir = self._local_hymt_dir()
        if not os.path.isdir(hymt_dir):
            return True, ""
        try:
            shutil.rmtree(hymt_dir, ignore_errors=False)
            self._reset_hymt_runtime_cache()
            return True, ""
        except Exception as e:
            return False, str(e)

    def _find_hymt_model_under(self, root_dir):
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

    def _find_hymt_runner_under(self, root_dir):
        if not root_dir or not os.path.isdir(root_dir):
            return ""
        # Keep a provider switch independent of importing the translation
        # runtime.  These are the same platform-aware names translater.py uses.
        candidates = tuple(
            platform_support.executable_name(stem).lower()
            for stem in ("hymt", "llama-cli", "llama-run", "main")
        )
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

    def _hymt_installed(self):
        import translater
        return translater.hymt_installed()

    def _reset_hymt_runtime_cache(self):
        try:
            import translater
            if hasattr(translater, "_hymt_runtime_cache"):
                translater._hymt_runtime_cache = None
            translater._translator_config_cache = None
            translater._translator_config_revision = None
        except Exception:
            pass

    def _set_translator_combo_silently(self, engine_name):
        if not hasattr(self, "translator_combo"):
            return
        from provider_catalog import provider_id
        if self.translator_combo.findData(provider_id(engine_name)) < 0:
            self._refresh_ready_engine_choices()
        # An unavailable saved provider must not look like a switch to Google.
        # Keep its setting intact and show the center's setup placeholder.
        with QtCore.QSignalBlocker(self.translator_combo):
            self.translator_combo.setCurrentIndex(
                self.translator_combo.findData(provider_id(engine_name)))

    def _current_translator_engine_from_combo(self):
        combo = getattr(self, "translator_combo", None)
        if combo is None:
            return "google"
        idx = combo.currentIndex()
        if hasattr(self, "_translator_engines") and 0 <= idx < len(self._translator_engines):
            return self._translator_engines[idx] or "google"
        return "google"

    def _show_manual_hymt_hint(self, lang):
        """Explain how to supply a llama.cpp runner where we cannot ship one."""
        import translater

        target_dir = os.path.join(_portable_base_dir(), "translators", "hymt")
        runner_names = ", ".join(translater.hymt_runner_names())
        message = engine_text(lang, "manual_hymt_hint", model=HYMT_MODEL_FILE,
                              runners=runner_names, directory=target_dir)
        msg = QMessageBox(self)
        msg.setWindowTitle(engine_text(lang, "not_found", engine="Hy-MT"))
        msg.setText(message)
        msg.setIcon(QMessageBox.Information)
        msg.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        msg.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        msg.exec_()

    def _on_translator_changed(self, idx):
        # Сохраняем имя движка из списка
        if hasattr(self, '_translator_engines') and 0 <= idx < len(self._translator_engines):
            value = self._translator_engines[idx]
        else:
            return
        if not value:
            return
        lang = self.parent.current_interface_language
        if value in {'argos', HYMT_ENGINE_KEY}:
            from translation_availability import missing_provider, offer_provider_recovery
            previous = str(self.parent.config.get('translator_engine', 'google')).lower()
            source = str(self.parent.config.get('main_translation_source_language', 'en'))
            target = str(self.parent.config.get('main_translation_target_language', 'ru'))
            issue = missing_provider(value, source, target)
            if issue is not None:
                choice = offer_provider_recovery(self, issue, TRANSLATOR_ENGINE_OPTIONS, lang)
                if choice in (None, 'install'):
                    self._set_translator_combo_silently(previous)
                    if choice == 'install':
                        self.show_ocr_language_manager(value, source, target)
                    return
                value = choice
                self._set_translator_combo_silently(value)
        if self.auto_save_setting('translator_engine', value) is False:
            return
        from provider_settings import refresh_provider_routing
        refresh_provider_routing(self)
        if value in {'openai', 'openai-compatible', 'gemini', 'anthropic', 'deepl'}:
            from api_providers import validate, ProviderError
            try:
                validate(value, self.parent.config)
            except ProviderError:
                from provider_settings import show_provider_settings
                QtCore.QTimer.singleShot(0, lambda: show_provider_settings(self, value))

    def start_download_thread(self):
        self.start_tesseract_install()

    def _report_engine_task(self, engine, text, percent=None, kind='running'):
        """Publish the real bundle progress independently of its popup window."""
        name = {'hymt': 'Hy-MT', 'rapidocr': 'RapidOCR', 'easyocr': 'EasyOCR',
                'tesseract': 'Tesseract', 'argos': 'Argos'}[engine]
        dialog = getattr(self, '_language_manager_dialog', None)
        if dialog is not None and not sip.isdeleted(dialog):
            dialog._show_engine_task_status(name, text, percent, kind)
        else:
            self.set_language_package_task_status(f'{name}: {text}', percent=percent, kind=kind)

    def start_tesseract_install(self, progress_owner=None, *, select_on_success=True):
        if _package_mutation_busy(self):
            return
        lang = self.parent.current_interface_language
        config = getattr(self.parent,'config',{}) or {}
        self.previous_ocr_engine = config.get('ocr_engine') or getattr(self,'previous_ocr_engine',None) or platform_support.default_ocr_engine()
        progress = getattr(self, 'progress', None)
        if progress is not None:
            progress._user_minimized = False
        self._tesseract_install_in_progress = True
        self._tesseract_install_phase = "starting"
        self._tesseract_cancel_requested.clear()
        self._tesseract_temp_dir = ""
        self._tesseract_progress_owner = progress_owner
        self._component_tesseract_select_on_success = bool(select_on_success)
        self.ocr_engine_combo.setEnabled(False)
        self._set_parent_topmost_for_tesseract_install(False)
        self._show_tesseract_progress(engine_text(lang, "preparing", engine="Tesseract"), 0)
        worker = self._install_tesseract_worker
        try:
            threading.Thread(target=worker, daemon=True).start()
        except Exception as error:
            self._on_tesseract_install_failed(str(error))

    def _install_macos_tesseract_worker(self):
        from macos_tesseract import install
        lang = getattr(getattr(self, "parent", None), "current_interface_language", "en")
        def progress(phase, percent):
            key = {'download': 'downloading_engine', 'install': 'applying',
                   'verify': 'applying', 'done': 'done'}[phase]
            self._emit_tesseract_progress(engine_text(lang, key, engine="Tesseract"),
                                          percent, phase != 'install')
        def download(url, destination, **kwargs):
            self._download_file(url, destination, timeout=180,
                                cancel_callback=self._tesseract_cancel_requested.is_set, **kwargs)
        try:
            executable = install(self._local_tesseract_dir(), download,
                                 self._check_tesseract_cancel_requested, progress)
            QMetaObject.invokeMethod(self, "_on_tesseract_install_ready", Qt.QueuedConnection,
                                     QtCore.Q_ARG(str, executable))
        except (TesseractInstallCancelledError, UpdateCancelledError):
            QMetaObject.invokeMethod(self, "_on_tesseract_install_cancelled", Qt.QueuedConnection)
        except Exception as error:
            QMetaObject.invokeMethod(self, "_on_tesseract_install_failed", Qt.QueuedConnection,
                                     QtCore.Q_ARG(str, str(error)))

    def _get_tesseract_bundle_url(self, is_x64=True):
        if not platform_support.IS_WINDOWS:
            raise RuntimeError("The bundled Tesseract installer is Windows-only.")
        if not is_x64:
            raise RuntimeError("Автоматическая установка Tesseract поддерживает только Windows x64.")
        return TESSERACT_BUNDLE_URL_WIN64

    def _emit_tesseract_progress(self, text, percent=0, determinate=True):
        QMetaObject.invokeMethod(
            self,
            "_on_tesseract_progress",
            Qt.QueuedConnection,
            QtCore.Q_ARG(str, str(text)),
            QtCore.Q_ARG(int, int(max(0, min(100, percent)))),
            QtCore.Q_ARG(bool, bool(determinate))
        )

    def _check_tesseract_cancel_requested(self):
        if self._tesseract_cancel_requested.is_set():
            raise TesseractInstallCancelledError("Tesseract installation canceled by user.")

    def _install_tesseract_worker(self):
        try:
            lang = getattr(getattr(self, "parent", None), "current_interface_language", "en")
            from component_runtime import install_tesseract
            from component_download import ComponentDownloader
            from component_catalog import ComponentError
            from component_texts import error_text
            import ocr
            previous = self._find_available_tesseract_exe()
            try:
                runtime = install_tesseract(
                    ComponentDownloader(self._check_tesseract_cancel_requested,
                        lambda url, done, total: self._emit_tesseract_progress(
                            engine_text(lang, 'downloading_engine', engine='Tesseract'), int(90 * done / total))),
                    legacy_data_dirs=ocr._tesseract_data_directories(previous) if previous else (),
                    check_cancel=self._check_tesseract_cancel_requested,
                    progress=lambda index, total: self._emit_tesseract_progress(
                        engine_text(lang, 'preparing', engine='Tesseract'), int(90 * index / total)))
            except ComponentError as error:
                raise RuntimeError(error_text(lang, error)) from error
            self._emit_tesseract_progress(engine_text(lang, 'done'), 100)
            QMetaObject.invokeMethod(self, '_on_tesseract_install_ready', Qt.QueuedConnection,
                                     QtCore.Q_ARG(str, runtime['command'][0]))
        except (TesseractInstallCancelledError, UpdateCancelledError):
            QMetaObject.invokeMethod(self, "_on_tesseract_install_cancelled", Qt.QueuedConnection)
        except Exception as error:
            QMetaObject.invokeMethod(self, "_on_tesseract_install_failed", Qt.QueuedConnection,
                                     QtCore.Q_ARG(str, str(error)))

    def _show_tesseract_progress(self, text, percent=0, determinate=True):
        self._report_engine_task('tesseract', text, percent if determinate else None)
        lang = self.parent.current_interface_language
        if not hasattr(self, "progress") or self.progress is None:
            self.progress = TesseractInstallProgressDialog(
                self,
                anchor_owner=self._tesseract_progress_owner,
            )
            self.progress.setWindowTitle("Tesseract")
            self.progress.setCancelButtonText(engine_text(lang, "cancel"))
            self.progress.setWindowModality(
                Qt.WindowModal if self._tesseract_progress_owner is not None else Qt.NonModal
            )
            self.progress.setAutoClose(False)
            self.progress.setAutoReset(False)
            self.progress.setMinimumDuration(0)
            self.progress.setMinimumWidth(430)
            self.progress.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
            self.progress.canceled.connect(self._request_tesseract_install_cancel)
            try:
                owner_window = (getattr(self, "_tesseract_progress_owner", None) or self).window()
                owner_center = owner_window.frameGeometry().center()
                progress_frame = self.progress.frameGeometry()
                progress_frame.moveCenter(owner_center)
                self.progress.move(progress_frame.topLeft())
            except Exception:
                pass
        self.progress.setLabelText(text)
        if determinate:
            self.progress.setRange(0, 100)
            self.progress.setValue(max(0, min(100, int(percent))))
        else:
            self.progress.setRange(0, 0)
        if not self.progress.isVisible() and not getattr(self.progress, "_user_minimized", False):
            self.progress.show()
        self.progress.bring_to_front()

    @QtCore.pyqtSlot(str, int, bool)
    def _on_tesseract_progress(self, text, percent, determinate):
        self._show_tesseract_progress(text, percent, determinate)

    def _hide_tesseract_progress(self):
        if hasattr(self, "progress") and self.progress is not None:
            try:
                self.progress.blockSignals(True)
                try:
                    self.progress.hide()
                finally:
                    self.progress.blockSignals(False)
            except Exception:
                pass

    def _request_tesseract_install_cancel(self):
        if not self._tesseract_install_in_progress:
            return
        lang = self.parent.current_interface_language
        self._tesseract_cancel_requested.set()
        self._show_tesseract_progress(engine_text(lang, "canceling"), 0, False)

    def _finish_tesseract_install_state(self):
        self._tesseract_install_in_progress = False
        self._tesseract_install_phase = "idle"
        self._tesseract_cancel_requested.clear()
        self._tesseract_progress_owner = None
        self.ocr_engine_combo.setEnabled(True)
        self._restore_parent_topmost_after_tesseract_install()

    @QtCore.pyqtSlot(str)
    def _on_tesseract_install_ready(self, tesseract_path):
        backgrounded = bool(getattr(getattr(self, 'progress', None), '_user_minimized', False))
        self._finish_tesseract_install_state()
        self._report_engine_task('tesseract', engine_text(self.parent.current_interface_language, 'done'), kind='done')
        self._hide_tesseract_progress()
        if not backgrounded:
            self._restore_settings_view()
        self._reset_tesseract_runtime_cache()
        if getattr(self,'_component_tesseract_select_on_success',True):
            self._set_ocr_combo_silently("Tesseract")
            self.save_ocr_engine("Tesseract")
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.information(
            self,
            "Tesseract",
            engine_text(lang, "ready", engine="Tesseract"),
        )

    @QtCore.pyqtSlot(str)
    def _on_tesseract_install_failed(self, error):
        backgrounded = bool(getattr(getattr(self, 'progress', None), '_user_minimized', False))
        self._finish_tesseract_install_state()
        self._report_engine_task('tesseract', str(error), kind='failed')
        self._hide_tesseract_progress()
        if not backgrounded:
            self._restore_settings_view()
        if not platform_support.IS_MAC and getattr(self,'_component_tesseract_select_on_success',True):
            prev_engine = self.previous_ocr_engine or platform_support.default_ocr_engine()
            self._set_ocr_combo_silently(prev_engine)
            self.save_ocr_engine(prev_engine)
        if platform_support.IS_MAC and getattr(self,'_component_tesseract_select_on_success',True):
            restore = getattr(self,'_set_ocr_combo_silently',None)
            if callable(restore):
                restore(getattr(self,'previous_ocr_engine',None) or (getattr(self.parent,'config',{}) or {}).get('ocr_engine') or platform_support.default_ocr_engine())
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.warning(
            self,
            engine_text(lang, "error_title", engine="Tesseract"),
            engine_text(lang, "install_failed", engine="Tesseract", error=str(error)),
        )

    @QtCore.pyqtSlot()
    def _on_tesseract_install_cancelled(self):
        backgrounded = bool(getattr(getattr(self, 'progress', None), '_user_minimized', False))
        self._finish_tesseract_install_state()
        self._report_engine_task('tesseract', language_manager_text(self.parent.current_interface_language, 'canceled'), kind='idle')
        self._hide_tesseract_progress()
        if not backgrounded:
            self._restore_settings_view()
        if getattr(self,'_component_tesseract_select_on_success',True):
            prev_engine = self.previous_ocr_engine or platform_support.default_ocr_engine()
            self._set_ocr_combo_silently(prev_engine)
            self.save_ocr_engine(prev_engine)
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.information(
            self,
            engine_text(lang, "cancelled_title"),
            engine_text(lang, "install_cancelled", engine="Tesseract"),
        )

    def _emit_rapidocr_progress(self, text, percent=0, determinate=True):
        QMetaObject.invokeMethod(
            self,
            "_on_rapidocr_progress",
            Qt.QueuedConnection,
            QtCore.Q_ARG(str, str(text)),
            QtCore.Q_ARG(int, int(max(0, min(100, percent)))),
            QtCore.Q_ARG(bool, bool(determinate))
        )

    def _check_rapidocr_cancel_requested(self):
        if self._rapidocr_cancel_requested.is_set():
            raise RapidOCRInstallCancelledError("RapidOCR installation canceled by user.")

    def _python_command_output(self, command, args, timeout=30):
        create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        completed = subprocess.run(
            [*command, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=create_no_window,
            env=platform_support.system_subprocess_env(),
        )
        return completed.returncode, (completed.stdout or "").strip()

    def _python_command_version(self, command):
        code = "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
        return_code, output = self._python_command_output(command, ["-c", code], timeout=20)
        if return_code != 0:
            return ""
        return output.splitlines()[-1].strip() if output else ""

    def _python_command_has_pip(self, command):
        return_code, _output = self._python_command_output(command, ["-m", "pip", "--version"], timeout=30)
        return return_code == 0

    def _find_rapidocr_install_python_command(self, engine_name=RAPIDOCR_ENGINE_DISPLAY, package_dir=None):
        required = f"{sys.version_info.major}.{sys.version_info.minor}"
        candidates = []
        if not getattr(sys, "frozen", False):
            candidates.append([sys.executable])
        py_launcher = shutil.which("py")
        if py_launcher:
            candidates.append([py_launcher, f"-{required}"])
        # Distributions install versioned interpreters (python3.12), so probe the
        # exact one first: the plain python3 is often a different minor version,
        # and these wheels are imported by the frozen worker, so the ABI has to
        # match exactly.
        for name in (f"python{required}", "python", "python3"):
            found = platform_support.system_command(name)
            if found:
                candidates.append([found])

        checked = []
        for candidate in candidates:
            label = " ".join(candidate)
            if label in checked:
                continue
            checked.append(label)
            try:
                version = self._python_command_version(candidate)
                if version != required:
                    continue
                if platform_support.IS_MAC:
                    status, architecture = self._python_command_output(
                        candidate, ["-c", "import platform; print(platform.machine())"], timeout=20)
                    if status or architecture.splitlines()[-1:] != [platform.machine()]:
                        # A Rosetta Python can have the right version but install
                        # Intel wheels that the native arm64 helper cannot load.
                        continue
                if not self._python_command_has_pip(candidate):
                    continue
                return candidate
            except Exception:
                continue
        if not platform_support.IS_WINDOWS:
            # Windows falls back to a downloadable embedded interpreter; on Linux
            # the distribution provides one, so name the package to install.
            raise RuntimeError(
                f"Python {required} with pip was not found. {engine_name} needs an interpreter "
                f"matching this build. Install it with your package manager "
                f"({platform_support.python_install_hint(required)}), or place the "
                f"{engine_name} packages in {package_dir or self._local_rapidocr_dir()}."
            )
        raise RuntimeError(
            f"Python {required} with pip was not found. Install Python {required} or manually place "
            f"{engine_name} packages into {package_dir or self._local_rapidocr_dir()}."
        )

    def _portable_pip_bootstrap_plan(self, is_x64=True):
        if not platform_support.IS_WINDOWS:
            # The bootstrap downloads the Windows embedded distribution; there is
            # no equivalent to ship for Linux.
            raise RuntimeError(
                "The bundled Python bootstrap is Windows-only. Install a matching "
                "python3 from your package manager instead."
            )
        if not is_x64:
            raise RuntimeError("Automatic OCR engine installation supports Windows x64 only.")
        return {
            "python": {
                "name": EASYOCR_PYTHON_ARCHIVE,
                "url": EASYOCR_PYTHON_URL,
                "sha256": EASYOCR_PYTHON_SHA256,
            },
            "pip": {
                "name": EASYOCR_PIP_WHEEL,
                "url": EASYOCR_PIP_URL,
                "sha256": EASYOCR_PIP_SHA256,
            },
        }

    def _prepare_portable_pip_command(
        self,
        temp_dir,
        engine_name,
        cancel_callback=None,
        progress_callback=None,
    ):
        """Download a private Python/pip bootstrap without modifying Windows."""
        is_x64 = platform.machine().lower() in {"amd64", "x86_64"} and sys.maxsize > 2**32
        plan = self._portable_pip_bootstrap_plan(is_x64=is_x64)
        bootstrap_dir = os.path.join(temp_dir, "python-bootstrap")
        runtime_dir = os.path.join(bootstrap_dir, "runtime")
        os.makedirs(runtime_dir, exist_ok=True)

        def download(item, base_percent, span):
            destination = os.path.join(bootstrap_dir, item["name"])

            def report(downloaded, total):
                if progress_callback is None:
                    return
                if total > 0:
                    percent = base_percent + int((downloaded * span) / total)
                    progress_callback(percent, True)
                else:
                    progress_callback(base_percent, False)

            self._download_file(
                item["url"],
                destination,
                timeout=180,
                progress_callback=report,
                cancel_callback=cancel_callback,
            )
            self._verify_file_sha256(destination, item["sha256"], item["name"])
            return destination

        python_archive = download(plan["python"], 1, 8)
        if cancel_callback and cancel_callback():
            raise UpdateCancelledError(f"{engine_name} installation canceled by user.")
        if not zipfile.is_zipfile(python_archive):
            raise RuntimeError("Downloaded portable Python package is not a zip archive.")
        with zipfile.ZipFile(python_archive, "r") as archive:
            archive.extractall(runtime_dir)
        if cancel_callback and cancel_callback():
            raise UpdateCancelledError(f"{engine_name} installation canceled by user.")

        python_exe = os.path.join(runtime_dir, "python.exe")
        if not os.path.isfile(python_exe):
            raise RuntimeError("Portable Python package does not contain python.exe.")
        required = f"{sys.version_info.major}.{sys.version_info.minor}"
        installed = self._python_command_version([python_exe])
        if installed != required:
            raise RuntimeError(
                f"Portable Python {installed or 'unknown'} is incompatible with the app runtime {required}."
            )

        pip_wheel = download(plan["pip"], 9, 2)
        if cancel_callback and cancel_callback():
            raise UpdateCancelledError(f"{engine_name} installation canceled by user.")
        pip_entry = os.path.join(pip_wheel, "pip")
        return [python_exe, pip_entry]

    @staticmethod
    def _pip_target_python_version(pip_command):
        """The Python version the packages will be installed for.

        The command is either our downloaded interpreter or whichever python3
        the system provides, and those need different requirement sets.
        """
        if not pip_command:
            return (0, 0)
        try:
            completed = subprocess.run(
                [pip_command[0], "-c", "import sys; print('%d %d' % sys.version_info[:2])"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=30,
                env=platform_support.system_subprocess_env(),
                **platform_support.no_window_kwargs(),
            )
            major, _, minor = (completed.stdout or "").strip().partition(" ")
            return (int(major), int(minor))
        except (OSError, ValueError, subprocess.SubprocessError):
            return (0, 0)

    def _easyocr_requirements(self, pip_command):
        if platform_support.IS_MAC:
            # PyTorch stopped publishing Intel macOS wheels after 2.2.2.
            import platform
            if platform.machine().lower() in {"x86_64", "amd64"}:
                return ("easyocr==1.7.2", "torch==2.2.2", "torchvision==0.17.2", "numpy<2",
                        "opencv-python-headless<4.12")
            return EASYOCR_PIP_PACKAGES_ANY_PYTHON
        version = self._pip_target_python_version(pip_command)
        if version in EASYOCR_PINNED_PYTHONS:
            return EASYOCR_PIP_PACKAGES
        logger.info(
            "EasyOCR: target Python %s is outside %s, installing with resolved "
            "dependencies instead of the pinned tree",
            ".".join(str(part) for part in version),
            sorted(EASYOCR_PINNED_PYTHONS),
        )
        return EASYOCR_PIP_PACKAGES_ANY_PYTHON

    def _prepare_engine_pip_command(
        self,
        temp_dir,
        engine_name,
        package_dir,
        cancel_callback=None,
        progress_callback=None,
    ):
        try:
            python_command = self._find_rapidocr_install_python_command(engine_name, package_dir)
            return [*python_command, "-m", "pip"]
        except RuntimeError:
            if platform_support.IS_MAC:
                return self._prepare_macos_pip_command(
                    temp_dir, engine_name, cancel_callback=cancel_callback,
                    progress_callback=progress_callback,
                )
            if not platform_support.IS_WINDOWS:
                raise
            return self._prepare_portable_pip_command(
                temp_dir,
                engine_name,
                cancel_callback=cancel_callback,
                progress_callback=progress_callback,
            )

    def _prepare_macos_pip_command(self, temp_dir, engine_name,
                                   cancel_callback=None, progress_callback=None):
        from macos_python import prepare_pip_command
        def check_cancel():
            if cancel_callback and cancel_callback():
                raise UpdateCancelledError(f"{engine_name} installation canceled by user.")
        def download(url, destination, **kwargs):
            self._download_file(url, destination, timeout=180,
                                cancel_callback=cancel_callback, **kwargs)
        return prepare_pip_command(temp_dir, engine_name, download,
                                   check_cancel, progress_callback)

    def start_rapidocr_install(self, progress_owner=None, *, select_on_success=True):
        if _package_mutation_busy(self):
            return
        lang = self.parent.current_interface_language
        config = getattr(self.parent,'config',{}) or {}
        self.previous_ocr_engine = config.get('ocr_engine') or getattr(self,'previous_ocr_engine',None) or platform_support.default_ocr_engine()
        progress = getattr(self, 'rapidocr_progress', None)
        if progress is not None:
            progress._user_minimized = False
        self._rapidocr_install_in_progress = True
        self._rapidocr_install_phase = "starting"
        self._rapidocr_cancel_requested.clear()
        self._rapidocr_temp_dir = ""
        self._rapidocr_install_process = None
        self._rapidocr_progress_owner = progress_owner
        self._component_rapidocr_select_on_success = bool(select_on_success)
        self.ocr_engine_combo.setEnabled(False)
        self._set_parent_topmost_for_tesseract_install(False)
        self._show_rapidocr_progress(
            engine_text(lang, "preparing", engine="RapidOCR"),
            0,
            False
        )
        try:
            threading.Thread(target=self._install_rapidocr_worker, daemon=True).start()
        except Exception as error:
            self._on_rapidocr_install_failed(str(error))

    def _install_rapidocr_worker(self):
        temp_dir = ""
        final_dir = self._local_rapidocr_dir()
        try:
            lang = getattr(getattr(self, "parent", None), "current_interface_language", "en")
            if managed_install_supported():
                from component_runtime import install_rapidocr
                from component_download import ComponentDownloader
                from component_catalog import ComponentError
                from component_texts import error_text
                try:
                    install_rapidocr(
                        ComponentDownloader(self._check_rapidocr_cancel_requested,
                            lambda url, done, total: self._emit_rapidocr_progress(
                                engine_text(lang, 'downloading_engine', engine='RapidOCR'), int(90 * done / total))),
                        check_cancel=self._check_rapidocr_cancel_requested,
                        progress=lambda index, total: self._emit_rapidocr_progress(
                            engine_text(lang, 'preparing', engine='RapidOCR'), int(90 * index / total)))
                except ComponentError as error:
                    raise RuntimeError(error_text(lang, error)) from error
                self._reset_rapidocr_runtime_cache(clear_modules=True)
                self._emit_rapidocr_progress(engine_text(lang, 'done'), 100)
                QMetaObject.invokeMethod(self, '_on_rapidocr_install_ready', Qt.QueuedConnection)
                return
            temp_dir = tempfile.mkdtemp(prefix="clickntranslate_rapidocr_")
            self._rapidocr_temp_dir = temp_dir
            package_root = os.path.join(temp_dir, "site-packages")
            os.makedirs(package_root, exist_ok=True)

            self._rapidocr_install_phase = "installing"
            install_text = engine_text(lang, "downloading_packages", engine="RapidOCR")
            self._emit_rapidocr_progress(install_text, 0, False)
            pip_command = self._prepare_engine_pip_command(
                temp_dir,
                RAPIDOCR_ENGINE_DISPLAY,
                final_dir,
                cancel_callback=lambda: self._rapidocr_cancel_requested.is_set(),
                progress_callback=lambda percent, determinate: self._emit_rapidocr_progress(
                    engine_text(lang, "preparing", engine="RapidOCR"),
                    percent,
                    determinate,
                ),
            )
            cmd = [
                *pip_command,
                "install",
                "--upgrade",
                "--disable-pip-version-check",
                "--no-cache-dir",
                "--only-binary=:all:",
                "--no-warn-script-location",
                "--target",
                package_root,
                *RAPIDOCR_PIP_PACKAGES,
                *(["onnxruntime==1.23.2", "opencv-python-headless==4.12.0.88"]
                  if platform_support.IS_MAC else ["onnxruntime==1.30.0"]),
            ]
            create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=create_no_window,
                env=platform_support.system_subprocess_env(),
            )
            self._rapidocr_install_process = process
            output_tail = []
            if process.stdout is not None:
                for line in process.stdout:
                    if line:
                        clean_line = line.strip()
                        if clean_line:
                            output_tail.append(clean_line)
                            output_tail = output_tail[-40:]
                            self._emit_rapidocr_progress(install_text, 0, False)
                    if self._rapidocr_cancel_requested.is_set():
                        try:
                            process.terminate()
                        except Exception:
                            pass
                        raise RapidOCRInstallCancelledError("RapidOCR installation canceled by user.")
            return_code = process.wait()
            self._rapidocr_install_process = None
            self._check_rapidocr_cancel_requested()
            if return_code != 0:
                tail = "\n".join(output_tail[-12:])
                raise RuntimeError(f"pip install failed with code {return_code}.\n{tail}".strip())
            if not self._rapidocr_package_present_under(package_root):
                raise RuntimeError("RapidOCR packages were not found after pip install.")

            from rapidocr_models import download_models, MODEL_ASSETS
            model_text = engine_text(lang, 'preparing', engine='RapidOCR · PP-OCRv5')
            self._emit_rapidocr_progress(model_text, 60)
            def download_model(url, destination, **kwargs):
                return self._download_file(url, destination,
                    cancel_callback=lambda: self._rapidocr_cancel_requested.is_set(), **kwargs)
            download_models(Path(package_root) / 'models' / 'ppocrv5', download_model,
                check_cancel=self._check_rapidocr_cancel_requested,
                progress=lambda index, done, total: self._emit_rapidocr_progress(
                    model_text, 60 + int(30 * (index + (min(1, done / total) if total else 0)) / len(MODEL_ASSETS))))

            self._rapidocr_install_phase = "applying"
            self._emit_rapidocr_progress(engine_text(lang, "applying"), 92)
            def validate_rapidocr(_path):
                self._reset_rapidocr_runtime_cache(clear_modules=True)
                importable, import_error = self._rapidocr_importable_status()
                if not importable:
                    raise RuntimeError(f"RapidOCR was installed but could not be imported:\n{import_error}")
                from ocr import _call_native_ocr_worker
                _call_native_ocr_worker({'action': 'validate', 'engine': 'rapidocr',
                                         'root_dir': _path, 'allow_download': False})

            install_directory(package_root, final_dir, validate_rapidocr,
                              check_cancel=self._check_rapidocr_cancel_requested)

            self._emit_rapidocr_progress(engine_text(lang, "done"), 100)
            QMetaObject.invokeMethod(self, "_on_rapidocr_install_ready", Qt.QueuedConnection)
        except (RapidOCRInstallCancelledError, UpdateCancelledError):
            self._reset_rapidocr_runtime_cache(clear_modules=True)
            QMetaObject.invokeMethod(self, "_on_rapidocr_install_cancelled", Qt.QueuedConnection)
        except Exception as e:
            self._reset_rapidocr_runtime_cache(clear_modules=True)
            QMetaObject.invokeMethod(
                self,
                "_on_rapidocr_install_failed",
                Qt.QueuedConnection,
                QtCore.Q_ARG(str, str(e))
            )
        finally:
            if self._rapidocr_install_process is not None:
                try:
                    self._rapidocr_install_process.terminate()
                except Exception:
                    pass
                self._rapidocr_install_process = None
            if temp_dir and os.path.isdir(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
            self._rapidocr_temp_dir = ""

    def _show_rapidocr_progress(self, text, percent=0, determinate=True):
        self._report_engine_task('rapidocr', text, percent if determinate else None)
        lang = self.parent.current_interface_language
        if self.rapidocr_progress is None:
            self.rapidocr_progress = TesseractInstallProgressDialog(
                self,
                title=RAPIDOCR_ENGINE_DISPLAY,
                in_progress_attr="_rapidocr_install_in_progress",
                cancel_callback=self._request_rapidocr_install_cancel,
                anchor_owner=self._rapidocr_progress_owner,
            )
            self.rapidocr_progress.setCancelButtonText(engine_text(lang, "cancel"))
            self.rapidocr_progress.setWindowModality(
                Qt.WindowModal if self._rapidocr_progress_owner is not None else Qt.NonModal
            )
            self.rapidocr_progress.setAutoClose(False)
            self.rapidocr_progress.setAutoReset(False)
            self.rapidocr_progress.setMinimumDuration(0)
            self.rapidocr_progress.setMinimumWidth(430)
            self.rapidocr_progress.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
            try:
                owner_window = (getattr(self, "_rapidocr_progress_owner", None) or self).window()
                owner_center = owner_window.frameGeometry().center()
                progress_frame = self.rapidocr_progress.frameGeometry()
                progress_frame.moveCenter(owner_center)
                self.rapidocr_progress.move(progress_frame.topLeft())
            except Exception:
                pass
        self.rapidocr_progress.setLabelText(text)
        if determinate:
            self.rapidocr_progress.setRange(0, 100)
            self.rapidocr_progress.setValue(max(0, min(100, int(percent))))
        else:
            self.rapidocr_progress.setRange(0, 0)
        if not self.rapidocr_progress.isVisible() and not getattr(self.rapidocr_progress, "_user_minimized", False):
            self.rapidocr_progress.show()
        self.rapidocr_progress.bring_to_front()

    @QtCore.pyqtSlot(str, int, bool)
    def _on_rapidocr_progress(self, text, percent, determinate):
        self._show_rapidocr_progress(text, percent, determinate)

    def _hide_rapidocr_progress(self):
        if self.rapidocr_progress is not None:
            try:
                self.rapidocr_progress.blockSignals(True)
                try:
                    self.rapidocr_progress.hide()
                finally:
                    self.rapidocr_progress.blockSignals(False)
            except Exception:
                pass

    def _request_rapidocr_install_cancel(self):
        if not self._rapidocr_install_in_progress:
            return
        lang = self.parent.current_interface_language
        self._rapidocr_cancel_requested.set()
        process = self._rapidocr_install_process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except Exception:
                pass
        self._show_rapidocr_progress(engine_text(lang, "canceling"), 0, False)

    def _finish_rapidocr_install_state(self):
        self._rapidocr_install_in_progress = False
        self._rapidocr_install_phase = "idle"
        self._rapidocr_cancel_requested.clear()
        self._rapidocr_install_process = None
        self._rapidocr_progress_owner = None
        if hasattr(self, "ocr_engine_combo"):
            self.ocr_engine_combo.setEnabled(True)
        self._restore_parent_topmost_after_tesseract_install()

    @QtCore.pyqtSlot()
    def _on_rapidocr_install_ready(self):
        backgrounded = bool(getattr(getattr(self, 'rapidocr_progress', None), '_user_minimized', False))
        self._finish_rapidocr_install_state()
        self._report_engine_task('rapidocr', engine_text(self.parent.current_interface_language, 'done'), kind='done')
        self._hide_rapidocr_progress()
        if not backgrounded:
            self._restore_settings_view()
        self._reset_rapidocr_runtime_cache(clear_modules=True)
        if getattr(self,'_component_rapidocr_select_on_success',True):
            self._set_ocr_combo_silently(RAPIDOCR_ENGINE_DISPLAY)
            self.save_ocr_engine(RAPIDOCR_ENGINE_DISPLAY)
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.information(
            self,
            RAPIDOCR_ENGINE_DISPLAY,
            engine_text(lang, "ready", engine="RapidOCR"),
        )

    @QtCore.pyqtSlot(str)
    def _on_rapidocr_install_failed(self, error):
        backgrounded = bool(getattr(getattr(self, 'rapidocr_progress', None), '_user_minimized', False))
        self._finish_rapidocr_install_state()
        self._report_engine_task('rapidocr', str(error), kind='failed')
        self._hide_rapidocr_progress()
        if not backgrounded:
            self._restore_settings_view()
        if not platform_support.IS_MAC and getattr(self,'_component_rapidocr_select_on_success',True):
            prev_engine = self.previous_ocr_engine or platform_support.default_ocr_engine()
            self._set_ocr_combo_silently(prev_engine)
            self.save_ocr_engine(prev_engine)
        if platform_support.IS_MAC and getattr(self,'_component_rapidocr_select_on_success',True):
            restore = getattr(self,'_set_ocr_combo_silently',None)
            if callable(restore):
                restore(getattr(self,'previous_ocr_engine',None) or (getattr(self.parent,'config',{}) or {}).get('ocr_engine') or platform_support.default_ocr_engine())
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.warning(
            self,
            engine_text(lang, "error_title", engine="RapidOCR"),
            engine_text(lang, "install_failed", engine="RapidOCR", error=str(error)),
        )

    @QtCore.pyqtSlot()
    def _on_rapidocr_install_cancelled(self):
        backgrounded = bool(getattr(getattr(self, 'rapidocr_progress', None), '_user_minimized', False))
        self._finish_rapidocr_install_state()
        self._report_engine_task('rapidocr', language_manager_text(self.parent.current_interface_language, 'canceled'), kind='idle')
        self._hide_rapidocr_progress()
        if not backgrounded:
            self._restore_settings_view()
        if getattr(self,'_component_rapidocr_select_on_success',True):
            prev_engine = self.previous_ocr_engine or platform_support.default_ocr_engine()
            self._set_ocr_combo_silently(prev_engine)
            self.save_ocr_engine(prev_engine)
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.information(
            self,
            engine_text(lang, "cancelled_title"),
            engine_text(lang, "install_cancelled", engine="RapidOCR"),
        )

    def _emit_easyocr_progress(self, text, percent=0, determinate=True):
        QMetaObject.invokeMethod(
            self,
            "_on_easyocr_progress",
            Qt.QueuedConnection,
            QtCore.Q_ARG(str, str(text)),
            QtCore.Q_ARG(int, int(max(0, min(100, percent)))),
            QtCore.Q_ARG(bool, bool(determinate))
        )

    def _check_easyocr_cancel_requested(self):
        if self._easyocr_cancel_requested.is_set():
            raise EasyOCRInstallCancelledError("EasyOCR installation canceled by user.")

    def start_easyocr_install(self, progress_owner=None, *, select_on_success=True):
        if _package_mutation_busy(self):
            return
        lang = self.parent.current_interface_language
        config = getattr(self.parent,'config',{}) or {}
        self.previous_ocr_engine = config.get('ocr_engine') or getattr(self,'previous_ocr_engine',None) or platform_support.default_ocr_engine()
        progress = getattr(self, 'easyocr_progress', None)
        if progress is not None:
            progress._user_minimized = False
        self._easyocr_install_in_progress = True
        self._easyocr_install_phase = "starting"
        self._easyocr_cancel_requested.clear()
        self._easyocr_temp_dir = ""
        self._easyocr_install_process = None
        self._easyocr_progress_owner = progress_owner
        self._component_easyocr_select_on_success = bool(select_on_success)
        self.ocr_engine_combo.setEnabled(False)
        self._set_parent_topmost_for_tesseract_install(False)
        self._show_easyocr_progress(
            engine_text(lang, "preparing", engine="EasyOCR"),
            0,
            False
        )
        try:
            threading.Thread(target=self._install_easyocr_worker, daemon=True).start()
        except Exception as error:
            self._on_easyocr_install_failed(str(error))

    def _prepare_easyocr_models(self):
        """An explicit Mac engine install also prepares the active OCR language."""
        import ocr

        config = getattr(getattr(self, "parent", None), "config", {}) or {}
        lang = getattr(getattr(self, "parent", None), "current_interface_language", "en")
        code = config.get("last_ocr_language") or config.get("ocr_language") or lang
        known_codes = {language.code for language in APP_LANGUAGES}
        if code not in known_codes:
            code = lang if lang in known_codes else "en"
        for code in dict.fromkeys((code, "en")):
            self._check_easyocr_cancel_requested()
            language = next(item for item in APP_LANGUAGES if item.code == code)
            self._emit_easyocr_progress(
                language_manager_text(lang, "easy_down", language=language.display_name(lang)), 96, False)
            if not ocr.easyocr_available(code, download_enabled=True):
                raise RuntimeError(f"EasyOCR ({code}): {ocr._EASY_OCR_IMPORT_ERROR or 'Model installation failed'}")
        self._check_easyocr_cancel_requested()

    def _install_easyocr_worker(self):
        temp_dir = ""
        final_dir = self._local_easyocr_dir()
        try:
            lang = getattr(getattr(self, "parent", None), "current_interface_language", "en")
            if managed_install_supported():
                from component_easyocr import install, COMPONENT
                from component_download import ComponentDownloader
                from component_catalog import component_store_path, ComponentError
                from component_store import ComponentStore
                from component_texts import error_text
                from easyocr_models import group_for_language
                legacy = os.path.join(self._portable_app_dir(),'ocr','easyocr')
                previous = ComponentStore(component_store_path()).describe(COMPONENT)
                config = getattr(self.parent,'config',{}) or {}
                code = config.get('last_ocr_language') or config.get('ocr_language') or lang
                groups = () if previous else {'english_g2', group_for_language(code) or 'english_g2'}
                try:
                    install(ComponentDownloader(self._check_easyocr_cancel_requested,
                        lambda url,done,total:self._emit_easyocr_progress(
                            f'EasyOCR: {done//(1024*1024)} / {max(1,total//(1024*1024))} MB',int(90*done/total),True)),
                        groups=groups,legacy_dir=legacy,check_cancel=self._check_easyocr_cancel_requested,
                        progress=lambda index,total:self._emit_easyocr_progress(
                            engine_text(lang,'preparing',engine='EasyOCR'),int(90*index/total),True))
                except ComponentError as error:
                    raise RuntimeError(error_text(lang,error)) from error
                self._reset_easyocr_runtime_cache(clear_modules=True)
                self._emit_easyocr_progress(engine_text(lang,'done'),100)
                QMetaObject.invokeMethod(self,'_on_easyocr_install_ready',Qt.QueuedConnection)
                return
            temp_dir = tempfile.mkdtemp(prefix="clickntranslate_easyocr_")
            self._easyocr_temp_dir = temp_dir
            package_root = os.path.join(temp_dir, "site-packages")
            os.makedirs(package_root, exist_ok=True)

            self._easyocr_install_phase = "installing"
            install_text = engine_text(lang, "downloading_packages", engine="EasyOCR")
            self._emit_easyocr_progress(install_text, 0, False)
            pip_command = self._prepare_engine_pip_command(
                temp_dir,
                EASYOCR_ENGINE_DISPLAY,
                final_dir,
                cancel_callback=lambda: self._easyocr_cancel_requested.is_set(),
                progress_callback=lambda percent, determinate: self._emit_easyocr_progress(
                    engine_text(lang, "preparing", engine="EasyOCR"),
                    percent,
                    determinate,
                ),
            )
            cmd = [
                *pip_command,
                "install",
                "--upgrade",
                "--disable-pip-version-check",
                "--no-cache-dir",
                "--only-binary=:all:",
                "--no-warn-script-location",
                "--target",
                package_root,
                "--extra-index-url",
                EASYOCR_EXTRA_INDEX_URL,
                *self._easyocr_requirements(pip_command),
            ]
            create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=create_no_window,
                env=platform_support.system_subprocess_env(),
            )
            self._easyocr_install_process = process
            output_tail = []
            if process.stdout is not None:
                for line in process.stdout:
                    if line:
                        clean_line = line.strip()
                        if clean_line:
                            output_tail.append(clean_line)
                            output_tail = output_tail[-40:]
                            self._emit_easyocr_progress(install_text, 0, False)
                    if self._easyocr_cancel_requested.is_set():
                        try:
                            process.terminate()
                        except Exception:
                            pass
                        raise EasyOCRInstallCancelledError("EasyOCR installation canceled by user.")
            return_code = process.wait()
            self._easyocr_install_process = None
            self._check_easyocr_cancel_requested()
            if return_code != 0:
                tail = "\n".join(output_tail[-12:])
                raise RuntimeError(f"pip install failed with code {return_code}.\n{tail}".strip())
            if not self._easyocr_package_present_under(package_root):
                raise RuntimeError("EasyOCR packages were not found after pip install.")

            self._easyocr_install_phase = "applying"
            self._emit_easyocr_progress(engine_text(lang, "applying"), 92)
            def validate_easyocr(_path):
                self._reset_easyocr_runtime_cache(clear_modules=True)
                importable, import_error = self._easyocr_importable_status()
                if not importable:
                    raise RuntimeError(f"EasyOCR was installed but could not be imported:\n{import_error}")
                if platform_support.IS_MAC:
                    self._prepare_easyocr_models()

            install_directory(package_root, final_dir, validate_easyocr, preserve=("models", "user_network"),
                              check_cancel=self._check_easyocr_cancel_requested)

            self._emit_easyocr_progress(engine_text(lang, "done"), 100)
            QMetaObject.invokeMethod(self, "_on_easyocr_install_ready", Qt.QueuedConnection)
        except (EasyOCRInstallCancelledError, UpdateCancelledError):
            self._reset_easyocr_runtime_cache(clear_modules=True)
            QMetaObject.invokeMethod(self, "_on_easyocr_install_cancelled", Qt.QueuedConnection)
        except Exception as e:
            self._reset_easyocr_runtime_cache(clear_modules=True)
            QMetaObject.invokeMethod(
                self,
                "_on_easyocr_install_failed",
                Qt.QueuedConnection,
                QtCore.Q_ARG(str, str(e))
            )
        finally:
            if self._easyocr_install_process is not None:
                try:
                    self._easyocr_install_process.terminate()
                except Exception:
                    pass
                self._easyocr_install_process = None
            if temp_dir and os.path.isdir(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
            self._easyocr_temp_dir = ""

    def _show_easyocr_progress(self, text, percent=0, determinate=True):
        self._report_engine_task('easyocr', text, percent if determinate else None)
        lang = self.parent.current_interface_language
        if self.easyocr_progress is None:
            self.easyocr_progress = TesseractInstallProgressDialog(
                self,
                title=EASYOCR_ENGINE_DISPLAY,
                in_progress_attr="_easyocr_install_in_progress",
                cancel_callback=self._request_easyocr_install_cancel,
                anchor_owner=self._easyocr_progress_owner,
            )
            self.easyocr_progress.setCancelButtonText(engine_text(lang, "cancel"))
            self.easyocr_progress.setWindowModality(
                Qt.WindowModal if self._easyocr_progress_owner is not None else Qt.NonModal
            )
            self.easyocr_progress.setAutoClose(False)
            self.easyocr_progress.setAutoReset(False)
            self.easyocr_progress.setMinimumDuration(0)
            self.easyocr_progress.setMinimumWidth(430)
            self.easyocr_progress.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
            try:
                owner_window = (getattr(self, "_easyocr_progress_owner", None) or self).window()
                owner_center = owner_window.frameGeometry().center()
                progress_frame = self.easyocr_progress.frameGeometry()
                progress_frame.moveCenter(owner_center)
                self.easyocr_progress.move(progress_frame.topLeft())
            except Exception:
                pass
        self.easyocr_progress.setLabelText(text)
        if determinate:
            self.easyocr_progress.setRange(0, 100)
            self.easyocr_progress.setValue(max(0, min(100, int(percent))))
        else:
            self.easyocr_progress.setRange(0, 0)
        if not self.easyocr_progress.isVisible() and not getattr(self.easyocr_progress, "_user_minimized", False):
            self.easyocr_progress.show()
        self.easyocr_progress.bring_to_front()

    @QtCore.pyqtSlot(str, int, bool)
    def _on_easyocr_progress(self, text, percent, determinate):
        self._show_easyocr_progress(text, percent, determinate)

    def _hide_easyocr_progress(self):
        if self.easyocr_progress is not None:
            try:
                self.easyocr_progress.blockSignals(True)
                try:
                    self.easyocr_progress.hide()
                finally:
                    self.easyocr_progress.blockSignals(False)
            except Exception:
                pass

    def _request_easyocr_install_cancel(self):
        if not self._easyocr_install_in_progress:
            return
        lang = self.parent.current_interface_language
        self._easyocr_cancel_requested.set()
        process = self._easyocr_install_process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except Exception:
                pass
        self._show_easyocr_progress(engine_text(lang, "canceling"), 0, False)

    def _finish_easyocr_install_state(self):
        self._easyocr_install_in_progress = False
        self._easyocr_install_phase = "idle"
        self._easyocr_cancel_requested.clear()
        self._easyocr_install_process = None
        self._easyocr_progress_owner = None
        if hasattr(self, "ocr_engine_combo"):
            self.ocr_engine_combo.setEnabled(True)
        self._restore_parent_topmost_after_tesseract_install()

    @QtCore.pyqtSlot()
    def _on_easyocr_install_ready(self):
        backgrounded = bool(getattr(getattr(self, 'easyocr_progress', None), '_user_minimized', False))
        self._finish_easyocr_install_state()
        self._report_engine_task('easyocr', engine_text(self.parent.current_interface_language, 'done'), kind='done')
        self._hide_easyocr_progress()
        if not backgrounded:
            self._restore_settings_view()
        self._reset_easyocr_runtime_cache(clear_modules=True)
        if getattr(self,'_component_easyocr_select_on_success',True):
            self._set_ocr_combo_silently(EASYOCR_ENGINE_DISPLAY)
            self.save_ocr_engine(EASYOCR_ENGINE_DISPLAY)
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.information(
            self,
            EASYOCR_ENGINE_DISPLAY,
            engine_text(lang, "ready", engine="EasyOCR"),
        )

    @QtCore.pyqtSlot(str)
    def _on_easyocr_install_failed(self, error):
        backgrounded = bool(getattr(getattr(self, 'easyocr_progress', None), '_user_minimized', False))
        self._finish_easyocr_install_state()
        self._report_engine_task('easyocr', str(error), kind='failed')
        self._hide_easyocr_progress()
        if not backgrounded:
            self._restore_settings_view()
        if not platform_support.IS_MAC and getattr(self,'_component_easyocr_select_on_success',True):
            prev_engine = self.previous_ocr_engine or platform_support.default_ocr_engine()
            self._set_ocr_combo_silently(prev_engine)
            self.save_ocr_engine(prev_engine)
        if platform_support.IS_MAC and getattr(self,'_component_easyocr_select_on_success',True):
            restore = getattr(self,'_set_ocr_combo_silently',None)
            if callable(restore):
                restore(getattr(self,'previous_ocr_engine',None) or (getattr(self.parent,'config',{}) or {}).get('ocr_engine') or platform_support.default_ocr_engine())
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.warning(
            self,
            engine_text(lang, "error_title", engine="EasyOCR"),
            engine_text(lang, "install_failed", engine="EasyOCR", error=str(error)),
        )

    @QtCore.pyqtSlot()
    def _on_easyocr_install_cancelled(self):
        backgrounded = bool(getattr(getattr(self, 'easyocr_progress', None), '_user_minimized', False))
        self._finish_easyocr_install_state()
        self._report_engine_task('easyocr', language_manager_text(self.parent.current_interface_language, 'canceled'), kind='idle')
        self._hide_easyocr_progress()
        if not backgrounded:
            self._restore_settings_view()
        if getattr(self,'_component_easyocr_select_on_success',True):
            prev_engine = self.previous_ocr_engine or platform_support.default_ocr_engine()
            self._set_ocr_combo_silently(prev_engine)
            self.save_ocr_engine(prev_engine)
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.information(
            self,
            engine_text(lang, "cancelled_title"),
            engine_text(lang, "install_cancelled", engine="EasyOCR"),
        )

    def start_hymt_install(self, progress_owner=None, *, select_on_success=True):
        if _package_mutation_busy(self):
            return
        lang = self.parent.current_interface_language
        self.previous_translator_engine = (getattr(self.parent,'config',{}) or {}).get('translator_engine') or getattr(self,'previous_translator_engine',None) or 'google'
        progress = getattr(self, 'hymt_progress', None)
        if progress is not None:
            progress._user_minimized = False
        self._hymt_install_in_progress = True
        self._hymt_install_phase = "starting"
        self._hymt_cancel_requested.clear()
        self._hymt_temp_dir = ""
        self._hymt_progress_owner = progress_owner
        self._component_hymt_select_on_success = bool(select_on_success)
        self.translator_combo.setEnabled(False)
        self._set_parent_topmost_for_tesseract_install(False)
        self._show_hymt_progress(
            engine_text(lang, "preparing", engine="Hy-MT"),
            0
        )
        try:
            threading.Thread(target=self._install_hymt_worker, daemon=True).start()
        except Exception as error:
            self._on_hymt_install_failed(str(error))

    def _get_hymt_download_plan(self, is_x64=True):
        if platform_support.IS_MAC:
            from macos_hymt import runtime_plan
            runtime = runtime_plan()
        elif not platform_support.IS_WINDOWS:
            # Linux distributions require their own compatible llama.cpp.
            raise RuntimeError(
                "Automatic Hy-MT installation is available on Windows and macOS. "
                "Place a llama.cpp runner and the GGUF model in translators/hymt."
            )
        elif not is_x64:
            raise RuntimeError("Автоматическая установка Hy-MT поддерживает только Windows x64.")
        else:
            runtime = {"name": HYMT_RUNTIME_ARCHIVE_NAME_WIN64,
                       "url": HYMT_RUNTIME_URL_WIN64, "sha256": HYMT_RUNTIME_SHA256}
        return {
            "runtime": runtime,
            "model": {
                "name": HYMT_MODEL_FILE,
                "url": HYMT_MODEL_URL,
                "sha256": HYMT_MODEL_SHA256,
            },
            "docs": [
                {
                    "name": "License.txt",
                    "url": HYMT_LICENSE_URL,
                },
                {
                    "name": "README.md",
                    "url": HYMT_README_URL,
                },
            ],
        }

    def _verify_file_sha256(self, filepath, expected_sha256, label):
        expected = (expected_sha256 or "").strip().lower()
        if not expected:
            return
        actual = self._compute_sha256(filepath)
        if actual != expected:
            raise RuntimeError(
                f"{label} checksum mismatch. Expected {expected}, got {actual or 'unreadable file'}."
            )

    def _emit_hymt_progress(self, text, percent=0, determinate=True):
        QMetaObject.invokeMethod(
            self,
            "_on_hymt_progress",
            Qt.QueuedConnection,
            QtCore.Q_ARG(str, str(text)),
            QtCore.Q_ARG(int, int(max(0, min(100, percent)))),
            QtCore.Q_ARG(bool, bool(determinate))
        )

    def _check_hymt_cancel_requested(self):
        if self._hymt_cancel_requested.is_set():
            raise HyMTInstallCancelledError("Hy-MT installation canceled by user.")

    def _install_hymt_worker(self):
        if not managed_install_supported():
            return self._install_hymt_legacy_worker()
        try:
            from component_hymt import install
            from component_download import ComponentDownloader
            lang = self.parent.current_interface_language
            def progress(url, done, total):
                label = engine_text(lang, 'hymt_model' if '.gguf' in url else 'hymt_runtime')
                self._emit_hymt_progress(f'{label}: {done//(1024*1024)} / {max(1,total//(1024*1024))} MB',
                                         int(90*done/total), True)
            self._hymt_install_phase = 'downloading'
            install(ComponentDownloader(self._check_hymt_cancel_requested, progress),
                legacy_model=self._find_hymt_model_under(self._local_hymt_dir()) or None,
                check_cancel=self._check_hymt_cancel_requested,
                progress=lambda index, total:self._emit_hymt_progress(
                    engine_text(lang, 'preparing', engine='Hy-MT'),int(90*index/total),True))
            self._reset_hymt_runtime_cache()
            self._emit_hymt_progress(engine_text(lang, 'done'),100)
            QMetaObject.invokeMethod(self,'_on_hymt_install_ready',Qt.QueuedConnection)
        except (HyMTInstallCancelledError, UpdateCancelledError):
            QMetaObject.invokeMethod(self,'_on_hymt_install_cancelled',Qt.QueuedConnection)
        except Exception as error:
            from component_catalog import ComponentError
            from component_texts import error_text
            message = error_text(self.parent.current_interface_language,error) if isinstance(error,ComponentError) else str(error)
            QMetaObject.invokeMethod(self,'_on_hymt_install_failed',Qt.QueuedConnection,QtCore.Q_ARG(str,message))

    def _install_hymt_legacy_worker(self):
        temp_dir = ""
        final_dir = self._local_hymt_dir()
        try:
            lang = getattr(getattr(self, "parent", None), "current_interface_language", "en")
            machine = platform.machine().lower()
            is_x64 = machine in ("amd64", "x86_64")
            plan = self._get_hymt_download_plan(is_x64)
            temp_dir = tempfile.mkdtemp(prefix="clickntranslate_hymt_")
            self._hymt_temp_dir = temp_dir
            package_root = os.path.join(temp_dir, "package")
            runtime_dir = os.path.join(package_root, "runtime")
            os.makedirs(runtime_dir, exist_ok=True)

            runtime_text = engine_text(lang, "hymt_runtime")
            self._hymt_install_phase = "downloading"
            self._emit_hymt_progress(runtime_text, 1)

            runtime_zip_path = os.path.join(temp_dir, plan["runtime"]["name"])

            def runtime_progress(done, total):
                if total > 0:
                    percent = 1 + int((done * 10) / total)
                else:
                    percent = 4
                self._emit_hymt_progress(runtime_text, percent)

            self._download_file(
                plan["runtime"]["url"],
                runtime_zip_path,
                timeout=600,
                progress_callback=runtime_progress,
                cancel_callback=lambda: self._hymt_cancel_requested.is_set(),
            )
            self._check_hymt_cancel_requested()
            self._verify_file_sha256(runtime_zip_path, plan["runtime"]["sha256"], plan["runtime"]["name"])
            if not platform_support.IS_MAC and not zipfile.is_zipfile(runtime_zip_path):
                raise RuntimeError("Downloaded Hy-MT runtime is not a zip archive.")

            extract_text = engine_text(lang, "hymt_extract")
            self._hymt_install_phase = "extracting"
            self._emit_hymt_progress(extract_text, 13)
            if platform_support.IS_MAC:
                from macos_hymt import extract_runtime, validate_runner
                extract_runtime(runtime_zip_path, runtime_dir)
            else:
                with zipfile.ZipFile(runtime_zip_path, "r") as zip_ref:
                    zip_ref.extractall(runtime_dir)
            self._check_hymt_cancel_requested()

            runner_path = self._find_hymt_runner_under(package_root)
            if not runner_path:
                raise RuntimeError("Hy-MT runtime does not contain a compatible llama.cpp executable.")
            if platform_support.IS_MAC:
                validate_runner(runner_path)

            model_text = engine_text(lang, "hymt_model")
            model_path = os.path.join(package_root, plan["model"]["name"])
            self._emit_hymt_progress(model_text, 15)

            def model_progress(done, total):
                if total > 0:
                    percent = 15 + int((done * 75) / total)
                else:
                    percent = 20
                self._emit_hymt_progress(model_text, percent)

            self._download_file(
                plan["model"]["url"],
                model_path,
                timeout=1800,
                progress_callback=model_progress,
                cancel_callback=lambda: self._hymt_cancel_requested.is_set(),
            )
            self._check_hymt_cancel_requested()
            self._verify_file_sha256(model_path, plan["model"]["sha256"], plan["model"]["name"])

            docs_text = engine_text(lang, "hymt_license")
            self._emit_hymt_progress(docs_text, 92)
            for index, doc in enumerate(plan["docs"]):
                self._check_hymt_cancel_requested()
                doc_path = os.path.join(package_root, doc["name"])
                try:
                    self._download_file(
                        doc["url"],
                        doc_path,
                        timeout=120,
                        progress_callback=None,
                        cancel_callback=lambda: self._hymt_cancel_requested.is_set(),
                    )
                except (HyMTInstallCancelledError, UpdateCancelledError):
                    raise
                except Exception:
                    with open(doc_path, "w", encoding="utf-8") as f:
                        f.write(f"{doc['name']} could not be downloaded automatically.\nSource: {doc['url']}\n")
                self._emit_hymt_progress(docs_text, 92 + index)

            notice_path = os.path.join(package_root, "NOTICE.txt")
            with open(notice_path, "w", encoding="utf-8") as f:
                f.write(
                    HYMT_NOTICE_TEXT
                    + "\n\nModel source: "
                    + HYMT_MODEL_URL
                    + "\nRuntime source: "
                    + plan["runtime"]["url"]
                    + "\n"
                )

            manifest_path = os.path.join(package_root, "install_manifest.json")
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "engine": HYMT_ENGINE_KEY,
                        "model": plan["model"]["name"],
                        "model_sha256": plan["model"]["sha256"],
                        "runtime": plan["runtime"]["name"],
                        "runtime_sha256": plan["runtime"]["sha256"],
                        "model_url": plan["model"]["url"],
                        "runtime_url": plan["runtime"]["url"],
                    },
                    f,
                    ensure_ascii=False,
                    indent=2,
                )

            model_path = self._find_hymt_model_under(package_root)
            runner_path = self._find_hymt_runner_under(package_root)
            if not model_path:
                raise RuntimeError(f"{HYMT_MODEL_FILE} not found after download.")
            if not runner_path:
                raise RuntimeError("Hy-MT runtime not found after download.")

            self._hymt_install_phase = "applying"
            self._emit_hymt_progress(engine_text(lang, "applying"), 96)
            def validate_hymt(path):
                if not self._find_hymt_model_under(path) or not self._find_hymt_runner_under(path):
                    raise RuntimeError("Hy-MT model or runner not found after applying install.")
                if platform_support.IS_MAC:
                    validate_runner(self._find_hymt_runner_under(path))

            install_directory(package_root, final_dir, validate_hymt,
                              check_cancel=self._check_hymt_cancel_requested)

            self._emit_hymt_progress(engine_text(lang, "done"), 100)
            QMetaObject.invokeMethod(
                self,
                "_on_hymt_install_ready",
                Qt.QueuedConnection
            )
        except (HyMTInstallCancelledError, UpdateCancelledError):
            QMetaObject.invokeMethod(self, "_on_hymt_install_cancelled", Qt.QueuedConnection)
        except Exception as e:
            QMetaObject.invokeMethod(
                self,
                "_on_hymt_install_failed",
                Qt.QueuedConnection,
                QtCore.Q_ARG(str, str(e))
            )
        finally:
            if temp_dir and os.path.isdir(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
            self._hymt_temp_dir = ""

    def _show_hymt_progress(self, text, percent=0, determinate=True):
        self._report_engine_task('hymt', text, percent if determinate else None)
        lang = self.parent.current_interface_language
        if self.hymt_progress is None:
            self.hymt_progress = TesseractInstallProgressDialog(
                self,
                title=HYMT_ENGINE_DISPLAY,
                in_progress_attr="_hymt_install_in_progress",
                cancel_callback=self._request_hymt_install_cancel,
                anchor_owner=getattr(self, "_hymt_progress_owner", None),
            )
            self.hymt_progress.setCancelButtonText(engine_text(lang, "cancel"))
            self.hymt_progress.setWindowModality(
                Qt.WindowModal if getattr(self, "_hymt_progress_owner", None) is not None else Qt.NonModal)
            self.hymt_progress.setAutoClose(False)
            self.hymt_progress.setAutoReset(False)
            self.hymt_progress.setMinimumDuration(0)
            self.hymt_progress.setMinimumWidth(430)
            self.hymt_progress.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
            try:
                owner_window = (getattr(self, "_hymt_progress_owner", None) or self).window()
                owner_center = owner_window.frameGeometry().center()
                progress_frame = self.hymt_progress.frameGeometry()
                progress_frame.moveCenter(owner_center)
                self.hymt_progress.move(progress_frame.topLeft())
            except Exception:
                pass
        self.hymt_progress.setLabelText(text)
        if determinate:
            self.hymt_progress.setRange(0, 100)
            self.hymt_progress.setValue(max(0, min(100, int(percent))))
        else:
            self.hymt_progress.setRange(0, 0)
        if not self.hymt_progress.isVisible() and not getattr(self.hymt_progress, "_user_minimized", False):
            self.hymt_progress.show()
        self.hymt_progress.bring_to_front()

    @QtCore.pyqtSlot(str, int, bool)
    def _on_hymt_progress(self, text, percent, determinate):
        self._show_hymt_progress(text, percent, determinate)

    def _hide_hymt_progress(self):
        if self.hymt_progress is not None:
            try:
                self.hymt_progress.blockSignals(True)
                try:
                    self.hymt_progress.hide()
                finally:
                    self.hymt_progress.blockSignals(False)
            except Exception:
                pass

    def _request_hymt_install_cancel(self):
        if not self._hymt_install_in_progress:
            return
        lang = self.parent.current_interface_language
        self._hymt_cancel_requested.set()
        self._show_hymt_progress(engine_text(lang, "canceling"), 0, False)

    def _finish_hymt_install_state(self):
        self._hymt_install_in_progress = False
        self._hymt_install_phase = "idle"
        self._hymt_cancel_requested.clear()
        self._hymt_progress_owner = None
        if hasattr(self, "translator_combo"):
            self.translator_combo.setEnabled(True)
        self._restore_parent_topmost_after_tesseract_install()

    @QtCore.pyqtSlot()
    def _on_hymt_install_ready(self):
        backgrounded = bool(getattr(getattr(self, 'hymt_progress', None), '_user_minimized', False))
        self._finish_hymt_install_state()
        self._report_engine_task('hymt', engine_text(self.parent.current_interface_language, 'done'), kind='done')
        self._hide_hymt_progress()
        if not backgrounded:
            self._restore_settings_view()
        self._reset_hymt_runtime_cache()
        if getattr(self,'_component_hymt_select_on_success',True):
            self._set_translator_combo_silently(HYMT_ENGINE_KEY)
            self.auto_save_setting("translator_engine", HYMT_ENGINE_KEY)
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.information(
            self,
            HYMT_ENGINE_DISPLAY,
            engine_text(lang, "hymt_ready"),
        )

    @QtCore.pyqtSlot(str)
    def _on_hymt_install_failed(self, error):
        backgrounded = bool(getattr(getattr(self, 'hymt_progress', None), '_user_minimized', False))
        self._finish_hymt_install_state()
        self._report_engine_task('hymt', str(error), kind='failed')
        self._hide_hymt_progress()
        if not backgrounded:
            self._restore_settings_view()
        if not platform_support.IS_MAC and getattr(self,'_component_hymt_select_on_success',True):
            prev_engine = self.previous_translator_engine or "google"
            self._set_translator_combo_silently(prev_engine)
            self.auto_save_setting("translator_engine", prev_engine)
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.warning(
            self,
            engine_text(lang, "error_title", engine="Hy-MT"),
            engine_text(lang, "install_failed", engine="Hy-MT", error=str(error)),
        )

    @QtCore.pyqtSlot()
    def _on_hymt_install_cancelled(self):
        backgrounded = bool(getattr(getattr(self, 'hymt_progress', None), '_user_minimized', False))
        self._finish_hymt_install_state()
        self._report_engine_task('hymt', language_manager_text(self.parent.current_interface_language, 'canceled'), kind='idle')
        self._hide_hymt_progress()
        if not backgrounded:
            self._restore_settings_view()
        if getattr(self,'_component_hymt_select_on_success',True):
            prev_engine = self.previous_translator_engine or "google"
            self._set_translator_combo_silently(prev_engine)
            self.auto_save_setting("translator_engine", prev_engine)
        lang = self.parent.current_interface_language
        if backgrounded:
            return
        QMessageBox.information(
            self,
            engine_text(lang, "cancelled_title"),
            engine_text(lang, "install_cancelled", engine="Hy-MT"),
        )

    def remove_hymt_engine(self):
        lang = self.parent.current_interface_language
        if _package_mutation_busy(self):
            self._request_hymt_install_cancel()
            return
        hymt_dir = self._local_hymt_dir()
        from component_runtime import managed_runtime
        if not os.path.isdir(hymt_dir) and not managed_runtime('hymt'):
            return
        confirm = QMessageBox(self)
        confirm.setWindowTitle(engine_text(lang, "remove_title", engine="Hy-MT"))
        confirm.setText(engine_text(lang, "remove_hymt_prompt"))
        confirm.setIcon(QMessageBox.Question)
        confirm.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        confirm.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        yes_btn = confirm.addButton(engine_text(lang, "remove"), QMessageBox.YesRole)
        confirm.addButton(engine_text(lang, "cancel"), QMessageBox.NoRole)
        confirm.exec_()
        if confirm.clickedButton() != yes_btn:
            return
        removed, error = self._delete_local_hymt_dir()
        try:
            if not removed:
                raise RuntimeError(error)
            if self.parent.config.get("translator_engine", "").lower() == HYMT_ENGINE_KEY:
                self._set_translator_combo_silently("google")
                self.auto_save_setting("translator_engine", "google")
            QMessageBox.information(
                self,
                HYMT_ENGINE_DISPLAY,
                engine_text(lang, "removed", engine="Hy-MT"),
            )
        except Exception as e:
            QMessageBox.warning(
                self,
                engine_text(lang, "error_title", engine="Hy-MT"),
                engine_text(lang, "remove_failed", engine="Hy-MT", error=str(e)),
            )

    def remove_ocr_engine(self):
        current = getattr(getattr(self, "ocr_engine_combo", None), "currentText", lambda: "")()
        if current == RAPIDOCR_ENGINE_DISPLAY:
            self.remove_rapidocr_engine()
            return
        if current == EASYOCR_ENGINE_DISPLAY:
            self.remove_easyocr_engine()
            return
        self.remove_tesseract_engine()

    def remove_rapidocr_engine(self):
        lang = self.parent.current_interface_language
        if _package_mutation_busy(self):
            self._request_rapidocr_install_cancel()
            return
        rapidocr_dir = self._local_rapidocr_dir()
        if not os.path.isdir(rapidocr_dir):
            return
        confirm = QMessageBox(self)
        confirm.setWindowTitle(engine_text(lang, "remove_title", engine="RapidOCR"))
        confirm.setText(engine_text(lang, "remove_ocr_prompt", engine="RapidOCR"))
        confirm.setIcon(QMessageBox.Question)
        confirm.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        yes_btn = confirm.addButton(engine_text(lang, "remove"), QMessageBox.YesRole)
        confirm.addButton(engine_text(lang, "cancel"), QMessageBox.NoRole)
        confirm.exec_()
        if confirm.clickedButton() != yes_btn:
            return
        removed, error = self._delete_local_rapidocr_dir()
        try:
            if not removed:
                raise RuntimeError(error)
            if self.parent.config.get("ocr_engine") == RAPIDOCR_ENGINE_DISPLAY:
                self._set_ocr_combo_silently(platform_support.default_ocr_engine())
                self.save_ocr_engine(platform_support.default_ocr_engine())
            QMessageBox.information(
                self,
                RAPIDOCR_ENGINE_DISPLAY,
                engine_text(lang, "removed", engine="RapidOCR"),
            )
        except Exception as e:
            QMessageBox.warning(
                self,
                engine_text(lang, "error_title", engine="RapidOCR"),
                engine_text(lang, "remove_failed", engine="RapidOCR", error=str(e)),
            )

    def remove_easyocr_engine(self):
        lang = self.parent.current_interface_language
        if _package_mutation_busy(self):
            self._request_easyocr_install_cancel()
            return
        easyocr_dir = self._local_easyocr_dir()
        if not os.path.isdir(easyocr_dir):
            return
        confirm = QMessageBox(self)
        confirm.setWindowTitle(engine_text(lang, "remove_title", engine="EasyOCR"))
        confirm.setText(engine_text(lang, "remove_ocr_prompt", engine="EasyOCR"))
        confirm.setIcon(QMessageBox.Question)
        confirm.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        yes_btn = confirm.addButton(engine_text(lang, "remove"), QMessageBox.YesRole)
        confirm.addButton(engine_text(lang, "cancel"), QMessageBox.NoRole)
        confirm.exec_()
        if confirm.clickedButton() != yes_btn:
            return
        removed, error = self._delete_local_easyocr_dir()
        try:
            if not removed:
                raise RuntimeError(error)
            if self.parent.config.get("ocr_engine") == EASYOCR_ENGINE_DISPLAY:
                self._set_ocr_combo_silently(platform_support.default_ocr_engine())
                self.save_ocr_engine(platform_support.default_ocr_engine())
            QMessageBox.information(
                self,
                EASYOCR_ENGINE_DISPLAY,
                engine_text(lang, "removed", engine="EasyOCR"),
            )
        except Exception as e:
            QMessageBox.warning(
                self,
                engine_text(lang, "error_title", engine="EasyOCR"),
                engine_text(lang, "remove_failed", engine="EasyOCR", error=str(e)),
            )

    def remove_tesseract_engine(self):
        lang = self.parent.current_interface_language
        if _package_mutation_busy(self):
            self._request_tesseract_install_cancel()
            return
        tesseract_dir = self._local_tesseract_dir()
        if not os.path.isdir(tesseract_dir):
            return
        confirm = QMessageBox(self)
        confirm.setWindowTitle(engine_text(lang, "remove_title", engine="Tesseract"))
        confirm.setText(engine_text(lang, "remove_ocr_prompt", engine="Tesseract"))
        confirm.setIcon(QMessageBox.Question)
        confirm.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        yes_btn = confirm.addButton(engine_text(lang, "remove"), QMessageBox.YesRole)
        confirm.addButton(engine_text(lang, "cancel"), QMessageBox.NoRole)
        confirm.exec_()
        if confirm.clickedButton() != yes_btn:
            return
        removed, error = self._delete_local_tesseract_dir()
        try:
            if not removed:
                raise RuntimeError(error)
            if self.parent.config.get("ocr_engine") == "Tesseract":
                self._set_ocr_combo_silently(platform_support.default_ocr_engine())
                self.save_ocr_engine(platform_support.default_ocr_engine())
            QMessageBox.information(
                self,
                "Tesseract",
                engine_text(lang, "removed", engine="Tesseract"),
            )
        except Exception as e:
            QMessageBox.warning(
                self,
                engine_text(lang, "error_title", engine="Tesseract"),
                engine_text(lang, "remove_failed", engine="Tesseract", error=str(e)),
            )

    def clear_all_cache(self):
        """Очистить временные кэши, не затрагивая настройки, истории и модели."""
        from PyQt5 import sip
        from PyQt5.QtCore import QTimer
        from PyQt5.QtWidgets import QApplication
        from cache_manager import clear_all_cache as cm_clear, format_size

        lang = self.parent.current_interface_language
        clearing_text = settings_text(lang, "clearing")

        button = getattr(self, 'clear_cache_btn', None)
        if button is not None:
            button.setText(clearing_text)
            button.setEnabled(False)
            QApplication.processEvents()

        # Statistics are not evidence that bytes were removed, and a failed
        # metadata read must not prevent cleanup of the remaining files.
        try:
            from main import get_data_file
            data_dir = os.path.dirname(get_data_file("config.json"))
        except Exception:
            data_dir = None

        total_cleared = 0
        ocr_logging_paused = False

        # Windows cannot delete an open rotating log. Release it briefly so
        # the cleanup really removes all diagnostics and OCR artifacts.
        try:
            import ocr
            ocr.close_ocr_diagnostics_logging()
            ocr_logging_paused = True
        except Exception:
            pass

        # 1. Clear all disposable on-disk state. User settings, histories and
        # installed engines/models are outside these explicitly scoped paths.
        if data_dir:
            try:
                total_cleared += cm_clear(data_dir, _portable_base_dir())
            except Exception:
                pass

        # 2. Clear in-memory caches
        try:
            from main import invalidate_config_cache
            invalidate_config_cache()
        except Exception:
            pass

        try:
            from ocr import _OCR_ENGINE_CACHE, _OVERLAY_POOL
            _OCR_ENGINE_CACHE.clear()
            for k in _OVERLAY_POOL:
                _OVERLAY_POOL[k] = None
        except Exception:
            pass

        try:
            import ocr
            ocr._ocr_config_cache = None
            ocr._ocr_config_revision = None
        except Exception:
            pass

        try:
            import translater
            translater._translator_config_cache = None
            translater._translator_config_revision = None
            translater._argos_languages_cache = None
            translater._argos_translations_cache.clear()
            if hasattr(translater, "_hymt_runtime_cache"):
                translater._hymt_runtime_cache = None
            if translater._http_session is not None:
                try:
                    translater._http_session.close()
                except Exception:
                    pass
                translater._http_session = None
        except Exception:
            pass

        try:
            from cache_manager import invalidate_translation_cache
            invalidate_translation_cache()
        except Exception:
            pass

        if ocr_logging_paused:
            try:
                import ocr
                ocr.reopen_ocr_diagnostics_logging()
            except Exception:
                pass

        size_str = format_size(total_cleared)

        # Показываем результат и возвращаем текст через 2 сек
        if (not sip.isdeleted(self) and button is not None and not sip.isdeleted(button)
                and getattr(self, 'clear_cache_btn', None) is button):
            done_text = settings_text(self.parent.current_interface_language, "cleared").format(size=size_str)
            button.setText(done_text)
            # Зеленый фон, но форма сохраняется (закругление только слева)
            self._apply_action_panel_style()

            def restore_button():
                try:
                    if (sip.isdeleted(self) or sip.isdeleted(button)
                            or getattr(self, 'clear_cache_btn', None) is not button):
                        return
                    button.setText(settings_text(self.parent.current_interface_language, "clear_cache"))
                    self._apply_action_panel_style()
                    button.setEnabled(True)
                except Exception:
                    pass

            QTimer.singleShot(2000, restore_button)


    def reset_settings(self):
        """Reset behaviour settings while preserving the interface language."""
        lang = self.parent.current_interface_language
        title = settings_text(lang, "reset")
        question = settings_text(lang, "reset_question")
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(question)
        box.setIcon(QMessageBox.Question)
        box.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        yes_btn = box.addButton(settings_text(lang, "yes"), QMessageBox.YesRole)
        box.addButton(settings_text(lang, "no"), QMessageBox.NoRole)
        box.exec_()
        reply = QMessageBox.Yes if box.clickedButton() == yes_btn else QMessageBox.No
        if reply != QMessageBox.Yes:
            return
        from main import fresh_config
        from atomic_storage import write_json
        default_config = fresh_config(lang)
        default_config.update(
            show_update_info=False,
            last_seen_startup_news_version=self.parent.config.get('last_seen_startup_news_version', ''),
            last_seen_startup_news_id=self.parent.config.get('last_seen_startup_news_id', ''),
        )
        # Save to disk
        config_path = get_data_file("config.json")
        try:
            write_json(config_path, default_config, indent=4)
        except Exception as e:
            w = QMessageBox(self)
            w.setWindowTitle(title)
            w.setText(str(e))
            w.setIcon(QMessageBox.Warning)
            w.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
            w.exec_()
            return
        # Update parent state
        previous_autostart = bool(getattr(self.parent, 'autostart', False))
        requested_autostart = bool(default_config['autostart'])
        self.parent.config = default_config
        app = QApplication.instance()
        if app is not None:
            app.setProperty(
                "buttonTooltipsEnabled",
                bool(default_config.get("button_tooltips_enabled", True)),
            )
        self.parent.current_theme = default_config["theme"]
        self.parent.current_interface_language = default_config["interface_language"]
        self.parent.autostart = previous_autostart
        self.parent.translation_mode = default_config["translation_mode"]
        self.parent.start_minimized = default_config["start_minimized"]
        # Удаляем ярлык автозапуска (autostart = False)
        autostart_warning = False
        try:
            actual_autostart = bool(self.parent.set_autostart(False))
        except Exception:
            logging.exception("Settings reset applied; autostart change failed")
            actual_autostart = previous_autostart
            autostart_warning = True
        self.parent.autostart = actual_autostart
        self.parent.config['autostart'] = actual_autostart
        if actual_autostart or getattr(self.parent, '_autostart_error', ''):
            autostart_warning = True
        if actual_autostart != requested_autostart:
            try:
                self.parent.save_config(capture_languages=False)
            except Exception:
                logging.exception("Settings reset applied; actual autostart state could not be saved")
                autostart_warning = True
        _invalidate_main_config_cache()  # Сбрасываем кэш после сохранения

        # Existing listeners retain their registration until explicitly
        # replaced, and an enabled selection controller owns its own state.
        # Apply the saved defaults before rebuilding the settings controls.
        restart_hotkeys = getattr(self.parent, "restart_all_hotkey_listeners", None)
        if callable(restart_hotkeys):
            restart_hotkeys()
        sync_selection = getattr(self.parent, "_sync_selection_quick_translate", None)
        if callable(sync_selection):
            sync_selection()
        sync_radial = getattr(self.parent, "_sync_radial_menu", None)
        if callable(sync_radial):
            sync_radial()

        # Перестроить интерфейс под новую тему и сброшенные настройки до показа диалогов
        self.init_ui()
        self.parent.apply_theme()
        self.apply_theme()

        # Предложить очистить истории
        msg_clear = QMessageBox(self)
        msg_clear.setWindowTitle(settings_text(lang, "clear_histories_title"))
        msg_clear.setText(settings_text(lang, "clear_histories_question"))
        yes_text, no_text = settings_text(lang, "yes"), settings_text(lang, "no")
        yes_btn = msg_clear.addButton(yes_text, QMessageBox.YesRole)
        msg_clear.addButton(no_text, QMessageBox.NoRole)
        msg_clear.setIcon(QMessageBox.Question)
        msg_clear.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        msg_clear.exec_()
        history_errors = []
        if msg_clear.clickedButton() == yes_btn:
            from history_storage import update_records
            for kind in ("translation", "copy"):
                try:
                    path = get_data_file(f"{kind}_history.json")
                    update_records(path, lambda _current: [], discard_older=True)
                except Exception:
                    history_errors.append(settings_text(lang, f"clear_{kind}_history_error"))

        done_text = settings_text(lang, "settings_reset_done")
        if autostart_warning:
            messages = {
                'en': 'Autostart could not be fully reconciled or saved. Check it in the application and system settings.',
                'ru': 'Не удалось полностью согласовать или сохранить автозапуск. Проверьте его в приложении и настройках системы.',
                'es': 'No se pudo ajustar o guardar por completo el inicio automático. Revísalo en la aplicación y en los ajustes del sistema.',
                'de': 'Der Autostart konnte nicht vollständig abgeglichen oder gespeichert werden. Prüfen Sie ihn in der Anwendung und den Systemeinstellungen.',
                'fr': 'Le démarrage automatique n’a pas pu être entièrement synchronisé ou enregistré. Vérifiez-le dans l’application et les paramètres système.',
                'zh': '无法完全同步或保存自动启动状态。请检查应用和系统中的自动启动设置。',
                'pt': 'Não foi possível ajustar ou salvar totalmente a inicialização automática. Verifique-a no aplicativo e nas configurações do sistema.',
                'it': 'Impossibile sincronizzare o salvare completamente l’avvio automatico. Controllalo nell’applicazione e nelle impostazioni di sistema.',
                'ar': 'تعذّرت مطابقة حالة التشغيل التلقائي أو حفظها بالكامل. تحقّق منها في التطبيق وإعدادات النظام.',
                'tr': 'Otomatik başlatma tamamen eşitlenemedi veya kaydedilemedi. Uygulama ve sistem ayarlarından kontrol edin.',
                'hi': 'ऑटोस्टार्ट की स्थिति पूरी तरह मिलाई या सहेजी नहीं जा सकी। ऐप और सिस्टम की सेटिंग में इसे जाँचें।',
                'id': 'Mulai otomatis tidak dapat diselaraskan atau disimpan sepenuhnya. Periksa di aplikasi dan pengaturan sistem.',
            }
            done_text += '\n\n' + messages.get(lang, messages['en'])
        if history_errors:
            done_text += '\n\n' + '\n'.join(history_errors)
        info = QMessageBox(self)
        info.setWindowTitle(title)
        info.setText(done_text)
        info.setIcon(QMessageBox.Warning if autostart_warning or history_errors else QMessageBox.Information)
        info.setWindowIcon(load_icon(resource_path("icons/icon.ico")))
        info.exec_()
