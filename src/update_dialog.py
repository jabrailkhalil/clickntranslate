"""Compact desktop update window, shared by automatic and manual checks."""
from pathlib import Path
from urllib.parse import quote

from PyQt5 import QtCore, QtGui, QtWidgets, sip
from PyQt5.QtCore import Qt

from button_styles import button_qss
from styled_dialogs import CenteredFramelessDialog, tooltip_text
from ui_scaling import native_window_parent


class UpdateProgressDialog(CenteredFramelessDialog):
    def __init__(self, owner):
        from settings_window import _configure_progress_dialog_window
        parent = owner if isinstance(owner, QtWidgets.QWidget) else getattr(owner, 'settings_pages', None)
        super().__init__(native_window_parent(parent).window() if parent is not None else None, drag_height=36)
        self.owner = owner
        self._state = 'checking'
        self._values = {}
        self._skip = None
        self._browser_error = ''
        self._detail = ''
        self._action_state = None
        _configure_progress_dialog_window(self)
        self.setWindowFlag(Qt.BypassGraphicsProxyWidget, True)
        self.setMinimumWidth(440)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.frame = QtWidgets.QWidget()
        self.frame.setObjectName('progressDialogFrame')
        self.frame.setAttribute(Qt.WA_StyledBackground)
        outer.addWidget(self.frame)
        box = QtWidgets.QVBoxLayout(self.frame)
        box.setContentsMargins(14, 6, 14, 12)
        box.setSpacing(8)

        header = QtWidgets.QHBoxLayout()
        self._title_label = QtWidgets.QLabel()
        self._title_label.setStyleSheet('font-size:14px; font-weight:600; background:transparent')
        header.addWidget(self._title_label)
        header.addStretch()
        self._minimize_button = QtWidgets.QToolButton()
        self._minimize_button.setText('–')
        self._minimize_button.clicked.connect(self.showMinimized)
        self._close_button = QtWidgets.QToolButton()
        self._close_button.setObjectName('progressClose')
        self._close_button.setText('×')
        self._close_button.clicked.connect(self.reject)
        for button in (self._minimize_button, self._close_button):
            button.setFixedSize(26, 24)
            header.addWidget(button)
        box.addLayout(header)

        self.message_label = QtWidgets.QLabel()
        self.message_label.setAlignment(Qt.AlignCenter)
        self.message_label.setTextFormat(Qt.PlainText)
        self.message_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.message_label.setWordWrap(True)
        self.message_label.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        box.addWidget(self.message_label)
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setAlignment(Qt.AlignCenter)
        box.addWidget(self.progress_bar)
        self.choices = QtWidgets.QHBoxLayout()
        self.footer = QtWidgets.QHBoxLayout()
        box.addLayout(self.choices)
        box.addLayout(self.footer)
        self.primary = QtWidgets.QPushButton()
        self.browser_button = QtWidgets.QPushButton()
        self.file_button = QtWidgets.QPushButton()
        self.secondary = QtWidgets.QPushButton()
        self.extra = QtWidgets.QPushButton()
        self.primary.setProperty('buttonRole', 'primary')
        for button in (self.file_button, self.extra):
            button.setStyleSheet(button_qss(True, 'quiet', compact=True))
            button.setMinimumHeight(24)
        self.primary.clicked.connect(self._primary_clicked)
        self.browser_button.clicked.connect(lambda: self._select_source('browser'))
        self.file_button.clicked.connect(lambda: self._select_source('file'))
        self.secondary.clicked.connect(self.reject)
        self.extra.clicked.connect(self._skip_clicked)
        self.choices.addWidget(self.primary, 1)
        self.footer.addWidget(self.file_button)
        self.footer.addWidget(self.extra)
        self.footer.addStretch()
        self.footer.addWidget(self.secondary)
        self._has_primary = None
        self._render_text()
        self._update_actions()
        self.adjustSize()

    def _language(self):
        return getattr(self.owner.parent, 'current_interface_language', 'en')

    def _offer(self):
        return getattr(self.owner, '_update_offer', None) or {}

    def _update_actions(self):
        from engine_center import text as center_text
        from settings_window import settings_text, update_text
        lang = self._language()
        offer = self._offer()
        busy = self._state == 'progress'
        locked = busy and (self.owner._is_update_apply_stage() or self.owner._update_cancel_requested.is_set())
        key = (lang, self._state, bool(offer), bool(offer.get('browser_url')), locked, self._skip is not None)
        if self._action_state == key:
            return
        self._action_state = key
        self.setLayoutDirection(Qt.RightToLeft if lang == 'ar' else Qt.LeftToRight)
        self.setWindowTitle(settings_text(lang, 'update'))
        self._minimize_button.setToolTip(tooltip_text(settings_text(lang, 'minimize')))
        dismiss = 'cancel' if busy else 'later' if self._state == 'offer' else 'close'
        self.secondary.setText(settings_text(lang, dismiss))
        self._close_button.setToolTip(tooltip_text(settings_text(lang, dismiss)))
        self._close_button.setEnabled(not locked)
        retry_check = self._state in ('check_failed', 'verify_unavailable', 'check_cancelled', 'parse_failed')
        choice = retry_check or self._state in ('offer', 'manual', 'failed', 'cancelled', 'no_asset', 'launch_prompt')
        if self._has_primary != choice:
            if choice:
                self.choices.addWidget(self.browser_button, 1)
            else:
                self.footer.insertWidget(0, self.browser_button)
            self._has_primary = choice
        self.primary.setVisible(choice)
        self.primary.setText(update_text(lang, 'in_app') if offer else center_text(lang, 'check_updates'))
        self.secondary.setVisible(not locked)
        self.browser_button.setText(update_text(lang, 'github_download' if offer.get('browser_url') else 'open_github'))
        self.browser_button.setEnabled(not locked)
        allow_import = retry_check or (busy and self.owner._update_phase == 'checking')
        self.file_button.setVisible(bool(offer) or allow_import)
        self.file_button.setEnabled(not locked)
        self.file_button.setText(update_text(lang, 'choose_file'))
        self.file_button.setToolTip(tooltip_text(update_text(lang, 'choose_package')))
        self.extra.setText(update_text(lang, 'launch_skip'))
        self.extra.setVisible(self._skip is not None)

    def set_skip(self, callback):
        self._skip = callback
        self._update_actions()
        self._fit_content()

    def _skip_clicked(self):
        if self._skip is not None:
            self._skip()

    def _primary_clicked(self):
        if self._offer():
            self._install()
        else:
            self.owner._start_update_check()

    def _install(self, filename=None):
        offer = self._offer()
        if offer and not self.owner._update_in_progress:
            self.owner._start_update_download(offer['asset_url'], offer['asset_name'], offer['latest_version'],
                                              offer['checksum_url'], filename, offer.get('sha256', ''))

    def _select_source(self, source):
        if self.owner._update_in_progress:
            if self.owner._is_update_apply_stage() or self.owner._update_cancel_requested.is_set():
                return
            if self.owner._update_phase == 'checking' and source == 'file':
                # A native file dialog runs its own event loop. Retire the old
                # check before entering it, so it cannot change the chosen offer.
                self.owner._handle_update_progress_close_attempt()
            elif self.owner._update_phase != 'checking':
                # Stop the installer handoff first. A stalled network read must
                # never hold the browser hostage. Import waits for worker cleanup.
                self.owner._pending_update_source = source
                if self.owner._handle_update_progress_close_attempt() and source == 'browser':
                    self.open_source(source)
                return
        self.open_source(source)

    def open_source(self, source):
        from settings_window import GITHUB_RELEASES_PAGE, update_text
        offer = self._offer()
        if source == 'browser':
            release_url = GITHUB_RELEASES_PAGE + 'latest'
            if offer:
                release_url = GITHUB_RELEASES_PAGE + 'tag/' + quote(offer.get('tag') or 'v' + offer['latest_version'], safe='')
            if QtGui.QDesktopServices.openUrl(QtCore.QUrl(offer.get('browser_url') or release_url)):
                self._browser_error = ''
                if offer and not self.owner._update_in_progress:
                    self.show_result('manual')
            else:
                self._browser_error = release_url
                self._render_text()
                self._fit_content()
        elif source == 'file':
            name = offer.get('asset_name', '')
            if name:
                suffix = '.tar.gz' if name.lower().endswith('.tar.gz') else Path(name).suffix
                extensions = f'*{suffix}'
            else:
                from settings_window import platform_support
                if platform_support.IS_MAC:
                    extensions = '*.zip'
                elif platform_support.IS_WINDOWS:
                    extensions = '*.zip *.exe'
                else:
                    extensions = '*.AppImage *.tar.gz'
            file_label = name or "Click'n'Translate"
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, update_text(self._language(), 'choose_package'),
                QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.DownloadLocation),
                f'{file_label} ({extensions})')
            if path:
                if offer:
                    self._install(path)
                else:
                    self.owner._start_update_check(local_file=path)

    def show_result(self, state, *, browser_error='', **values):
        self._state, self._values = state, values
        self._detail = ''
        self._browser_error = browser_error
        self._skip = None
        self.progress_bar.hide()
        self._render_text()
        self._update_actions()
        self.present()

    def show_progress(self, message, value=None, detail='', **values):
        first = self._state != 'progress'
        stage_changed = first or message != self._values.get('message')
        self._state = 'progress'
        self._values = dict(values, message=message)
        self._detail = detail
        self._skip = None
        if first:
            self._browser_error = ''
        self.progress_bar.setRange(0, 0 if value is None else 100)
        if value is not None:
            self.progress_bar.setValue(value)
        self.progress_bar.show()
        # Progress ticks only repaint the contents. They never raise or move the window.
        self._render_text()
        self._update_actions()
        if stage_changed or not self.isVisible():
            self.present()

    def _render_text(self):
        from settings_window import update_text
        lang = self._language()
        if self._state == 'progress':
            args = dict(self._values)
            key = args.pop('message')
            text = update_text(lang, key, **args) + self._detail
        elif self._state == 'failed':
            text = self.owner._friendly_update_error(self._values['error'], lang)
        elif self._state in ('offer', 'manual'):
            offer = self._offer()
            text = update_text(lang, 'manual_hint' if self._state == 'manual' else 'source_prompt',
                               latest=offer['latest_version'])
            text += '\n' + offer['asset_name']
        else:
            text = update_text(lang, self._state, **self._values)
        if self._browser_error:
            text += '\n' + update_text(lang, 'browser_failed') + '\n' + self._browser_error
        self.setLabelText(text)

    def retranslate(self):
        self._render_text()
        self._update_actions()
        self._fit_content()
        # The owner reapplies its theme after relabeling. Font metrics from
        # that pass can wrap a localized message onto an extra line.
        QtCore.QTimer.singleShot(0, self._fit_content)

    def _fit_content(self):
        self.frame.layout().activate()
        layout = self.layout()
        layout.activate()
        width = max(self.minimumWidth(), layout.minimumSize().width())
        height = layout.totalHeightForWidth(width)
        self.resize(width, max(layout.minimumSize().height(), height))

    def present(self, *, activate=False):
        if self.isMinimized():
            if not activate:
                return
            self.showNormal()
        if not self.isVisible():
            self._fit_content()
            self.show()
        else:
            self._fit_content()
        if activate:
            self.raise_()
            self.activateWindow()

    def setWindowTitle(self, title):
        super().setWindowTitle(title)
        self._title_label.setText(title)

    def setLabelText(self, text):
        self.message_label.setText(text)

    def reject(self):
        if getattr(self.owner, '_update_in_progress', False):
            self.owner._handle_update_progress_close_attempt()
        else:
            self._centered_once = False
            super().reject()

    def closeEvent(self, event):
        if getattr(self.owner, '_update_in_progress', False):
            self.owner._handle_update_progress_close_attempt()
            event.ignore()
        else:
            super().closeEvent(event)


def dialog_for(owner):
    dialog = getattr(owner, '_update_progress', None)
    if dialog is None or sip.isdeleted(dialog):
        dialog = owner._update_progress = UpdateProgressDialog(owner)
    return dialog


def result(owner, state, **values):
    dialog_for(owner).show_result(state, **values)


def transfer_result(owner, state, **values):
    source = getattr(owner, '_pending_update_source', None)
    owner._pending_update_source = None
    if source == 'browser' and getattr(owner, '_update_offer', None):
        dialog = dialog_for(owner)
        dialog.show_result('offer' if dialog._browser_error else 'manual', browser_error=dialog._browser_error)
    elif source == 'file' and getattr(owner, '_update_offer', None):
        result(owner, 'offer')
        dialog_for(owner).open_source(source)
    else:
        result(owner, state, **values)
