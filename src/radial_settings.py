"""Preferences for the desktop action wheel."""
import logging
import math

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

import platform_support
from assistant_text import assistant_action_text
from button_styles import button_palette, button_qss
from classic_style import classic_palette
from theme_presets import is_dark_theme
from dialog_text import dialog_action_text
from keyboard_navigation import ActionScrollArea
from numeric_stepper import NumericStepper
from radial_menu import ALL_ACTIONS, ActionWheel, available_actions, preferences
from radial_text import radial_text, wayland_shortcut_hint
from rounded_windows import clip_rounded_window
from settings_persistence import save_failure_text, save_preferences
from settings_window import ClearableKeySequenceEdit, HotkeyBindings, settings_text
from styled_dialogs import CenteredFramelessDialog, install_accent_controls, tooltip_text
from ui_scaling import centered_window_geometry, window_position_context


class _MenuShortcut(HotkeyBindings):
    """Reserve the shortcut first, then commit the entire dialog in one write."""
    _stage_first_hotkey = True
    key = 'radial_menu_hotkey'

    def __init__(self, form):
        self.form = form
        self.parent = form.owner
        self.radial_menu_hotkey_input = form.shortcut
        self.pending = None

    def submit(self, changes):
        if self.key in getattr(self.parent, '_pending_hotkey_replacements', {}):
            # A change made in the shortcuts page is still waiting for the OS.
            # Do not adopt or cancel that page's listener.
            self._reject_hotkey(self.key, settings_text(self.form.language, 'hotkey_update_failed'))
            return
        self.changes = changes
        self.form.save.setEnabled(False)
        self.form._body.setEnabled(False)
        self._save_hotkey(self.key, 'show_radial_menu', 8)
        self.pending = getattr(self.parent, '_pending_hotkey_replacements', {}).get(self.key)

    def cancel(self):
        pending = getattr(self.parent, '_pending_hotkey_replacements', {})
        if self.pending is not None and pending.get(self.key) is self.pending:
            self._retire_hotkey(pending.pop(self.key))
        self.pending = None

    def _reject_hotkey(self, key, message, **kwargs):
        self.pending = None
        self.form._body.setEnabled(True)
        self.form.save.setEnabled(True)
        self.form.intro.setText(message)
        self.form.intro.setStyleSheet(self.form.error_style)
        self.form.shortcut.setFocus()
        self.form._availability()
        self.form._scroll.ensureWidgetVisible(self.form.shortcut)

    def _write_hotkey(self, key, hotkey):
        save_preferences(self.parent, {**self.changes, key: hotkey}, capture_languages=False)

    def _commit_hotkey(self, *args, **kwargs):
        if super()._commit_hotkey(*args, **kwargs):
            self.pending = None
            self.form._saved()


class RadialSettingsDialog(CenteredFramelessDialog):
    def __init__(self, owner):
        super().__init__(owner, drag_height=38)
        self.owner = owner
        self.controller = owner._ensure_radial_menu()
        self.language = owner.current_interface_language
        dark = is_dark_theme(owner.current_theme)
        colors = button_palette(dark, theme=owner.current_theme)
        actions, seconds = preferences(owner.config)
        self.setWindowTitle(radial_text(self.language, 'title'))
        self.setWindowFlag(Qt.BypassGraphicsProxyWidget, True)
        self.setProperty('keyboardNativeTabOrder', True)
        self.setLayoutDirection(Qt.RightToLeft if self.language == 'ar' else Qt.LeftToRight)
        shell = QtWidgets.QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        card = QtWidgets.QFrame()
        card.setObjectName('radialSettingsCard')
        shell.addWidget(card)
        clip_rounded_window(self, card, 8)
        box = QtWidgets.QVBoxLayout(card)
        box.setContentsMargins(16, 12, 16, 14)
        box.setSpacing(8)
        title = QtWidgets.QLabel(self.windowTitle())
        title_font = title.font()
        title_font.setPixelSize(16)
        title_font.setBold(True)
        title.setFont(title_font)
        header = QtWidgets.QHBoxLayout()
        header.addWidget(title, 1)
        self.close_button = QtWidgets.QToolButton()
        self.close_button.setText('×')
        self.close_button.setFixedSize(26, 26)
        self.close_button.setAccessibleName(dialog_action_text(owner, 'Close'))
        self.close_button.setToolTip(tooltip_text(self.close_button.accessibleName()))
        self.close_button.setStyleSheet(button_qss(dark, 'close', 'QToolButton', icon=True))
        self.close_button.clicked.connect(self.reject)
        header.addWidget(self.close_button)
        box.addLayout(header)
        # Permission explanations and the action grid may not fit vertically.
        # Keep the header and the Save/Cancel row out of the scroll area.
        self._scroll = ActionScrollArea()
        self._scroll.setObjectName('radialSettingsScroll')
        self._scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self._scroll.setWidgetResizable(True)
        self._scroll.viewport().setObjectName('radialSettingsViewport')
        self._body = QtWidgets.QWidget()
        self._body.setObjectName('radialSettingsBody')
        content = QtWidgets.QVBoxLayout(self._body)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(8)
        self._scroll.setWidget(self._body)
        box.addWidget(self._scroll, 1)
        self.intro = QtWidgets.QLabel(radial_text(self.language, 'configure'))
        self.intro.setTextFormat(Qt.PlainText)
        self.intro.setWordWrap(True)
        self.error_style = f"color:{colors['danger']};"
        content.addWidget(self.intro)
        self._opening = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.LeftToRight)
        self._opening.setSpacing(18)
        self.shortcut = self._binding = None
        if not platform_support.IS_LINUX:
            self.shortcut = ClearableKeySequenceEdit()
            self._binding = _MenuShortcut(self)
            self.shortcut.setHotkeyText(str(owner.config.get('radial_menu_hotkey') or ''))
            self._initial_key = self.shortcut.hotkeyText()
            field_name = radial_text(self.language, 'shortcut')
            shortcut_hint = self._binding._hotkey_edit_hint()
            self.shortcut.set_recording_labels(field_name, shortcut_hint,
                                                settings_text(self.language, 'hotkey_record_prompt'))
            self.shortcut.setToolTip(tooltip_text(shortcut_hint))
            self.shortcut.keySequenceChanged.connect(self._clear_shortcut_error)
            self.shortcut.setMinimumWidth(140)
            self.shortcut.setFixedHeight(28)
            self.shortcut.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
            key_row = QtWidgets.QHBoxLayout()
            key_row.setSpacing(8)
            self._key_label = QtWidgets.QLabel(field_name)
            self._key_label.setBuddy(self.shortcut)
            key_row.addWidget(self._key_label)
            key_row.addWidget(self.shortcut, 1)
            self._opening.addLayout(key_row, 1)

        duration_row = QtWidgets.QHBoxLayout()
        duration_row.setSpacing(8)
        self.duration = QtWidgets.QLabel(radial_text(self.language, 'duration'))
        self.duration.setToolTip(tooltip_text(radial_text(self.language, 'time')))
        self.time = NumericStepper(dark=dark)
        self.time.setRange(1, 30)
        self.time.setValue(seconds)
        self.time.setFixedWidth(105)
        self.duration.setBuddy(self.time.editor)
        self.time.setAccessibleName(radial_text(self.language, 'time'))
        duration_row.addWidget(self.duration)
        duration_row.addWidget(self.time)
        duration_row.addStretch()
        self._opening.addLayout(duration_row)
        content.addLayout(self._opening)
        self.enabled = QtWidgets.QCheckBox(radial_text(self.language, 'mouse'))
        self.enabled.setToolTip(tooltip_text(radial_text(self.language, 'help')))
        self.enabled.setAccessibleDescription(radial_text(self.language, 'help'))
        self.enabled.setChecked(owner.config.get('radial_menu_enabled') is True)
        content.addWidget(self.enabled)
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        content.addWidget(self.status)
        # Keep the command separately selectable. In a right-to-left paragraph
        # quotes and options can appear on the wrong side of a wrapped path.
        self.command = QtWidgets.QTextEdit()
        self.command.setObjectName('radialShortcutCommand')
        self.command.setReadOnly(True)
        self.command.setTabChangesFocus(True)
        self.command.setLayoutDirection(Qt.LeftToRight)
        self.command.setWordWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.command.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.command.setAccessibleName(radial_text(self.language, 'app-only'))
        content.addWidget(self.command)
        self.enabled.toggled.connect(self._availability)
        self.controller.availability_changed.connect(self._availability)

        divider = QtWidgets.QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(f"background:{colors['border']};")
        content.addWidget(divider)
        actions_title = QtWidgets.QLabel(radial_text(self.language, 'actions'))
        title_font.setPixelSize(14)
        actions_title.setFont(title_font)
        content.addWidget(actions_title)
        action_row = QtWidgets.QHBoxLayout()
        action_row.setSpacing(16)
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.checks = {}
        for index, action in enumerate(available_actions()):
            label, hint = assistant_action_text(self.language, action)
            option = QtWidgets.QCheckBox(label)
            option.setToolTip(tooltip_text(hint))
            option.setAccessibleDescription(hint)
            option.setProperty('radialAction', action)
            option.setChecked(action in actions)
            option.toggled.connect(self._selection_changed)
            grid.addWidget(option, index // 2, index % 2)
            self.checks[action] = option
        action_row.addLayout(grid, 1)
        self.preview = ActionWheel(presentation='preview', owner=self._body)
        self.preview.setFixedSize(184, 184)
        self.preview.language = self.language
        self.preview.colors = colors
        self.preview.setAccessibleName(self.windowTitle())
        self.preview.clicked.connect(self._focus_sector)
        action_row.addWidget(self.preview, 0, Qt.AlignVCenter)
        content.addLayout(action_row)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch()
        cancel = QtWidgets.QPushButton(dialog_action_text(owner, 'Cancel'))
        cancel.setStyleSheet(button_qss(dark))
        cancel.clicked.connect(self.reject)
        self.save = QtWidgets.QPushButton(dialog_action_text(owner, 'Save'))
        self.save.setStyleSheet(button_qss(dark, 'primary'))
        self.save.setDefault(True)
        self.save.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.save)
        box.addLayout(buttons)
        palette = classic_palette(dark, theme=owner.current_theme)
        background, field = palette['background'], palette['field']
        card.setStyleSheet(f"QFrame#radialSettingsCard {{ background:{background}; "
                           f"border:1px solid {colors['border']}; border-radius:8px; }}"
                           "QScrollArea#radialSettingsScroll, QWidget#radialSettingsViewport, "
                           "QWidget#radialSettingsBody { background:transparent; border:0; }"
                           f"QLabel, QCheckBox {{ color:{colors['text']}; background:transparent; }}"
                           "QCheckBox { spacing:7px; } QCheckBox::indicator { width:18px; height:18px; }"
                           f"QKeySequenceEdit {{ background:transparent; border:none; }}"
                           f"QKeySequenceEdit QLineEdit {{ background:{field}; color:{colors['text']};"
                           f"border:1px solid {colors['border']}; border-radius:7px; padding:3px 8px; }}"
                           f"QKeySequenceEdit QLineEdit:focus {{ border-color:{colors['focus']}; }}"
                           f"QTextEdit#radialShortcutCommand {{ background:{colors['surface']}; "
                           f"color:{colors['text']}; border:1px solid {colors['border']}; border-radius:5px; }}")
        install_accent_controls(card, dark=dark)
        self.ensurePolished()
        self._panel = box
        self._content = content
        self._grid = grid
        self._grid_width = grid.minimumSize().width()
        for option in self.checks.values():
            option.installEventFilter(self)
        self._selection_changed()
        self._availability()

    def _clear_shortcut_error(self):
        if self.intro.styleSheet() == self.error_style:
            self.intro.setStyleSheet('')
            self.intro.setText(radial_text(self.language, 'configure'))

    def _selection_changed(self, *_):
        chosen = tuple(key for key, box in self.checks.items() if box.isChecked())
        self.save.setEnabled(bool(chosen))
        self.preview.actions = chosen
        self.preview.highlight(-1)
        self.preview.update()
        self._highlight_option(self.sender())

    def _highlight_option(self, box):
        action = box.property('radialAction') if box is not None else None
        chosen = self.preview.actions
        self.preview.highlight(chosen.index(action) if action in chosen else -1)

    def eventFilter(self, watched, event):
        if isinstance(watched, QtWidgets.QCheckBox) and watched.property('radialAction'):
            if event.type() in (QtCore.QEvent.Enter, QtCore.QEvent.FocusIn):
                self._highlight_option(watched)
            elif event.type() in (QtCore.QEvent.Leave, QtCore.QEvent.FocusOut):
                self.preview.highlight(-1)
        return super().eventFilter(watched, event)

    def _focus_sector(self, position):
        # The preview is inert: a click identifies the corresponding control.
        index = self.preview.index_at(position)
        if index >= 0:
            self.checks[self.preview.actions[index]].setFocus(Qt.TabFocusReason)

    def _fit_command(self, width):
        # Measure a copy. The live document must track its viewport when the
        # scrollbar appears, including for very long unbroken folder names.
        doc = self.command.document().clone()
        doc.setTextWidth(max(1, width - 2 * self.command.frameWidth()))
        height = doc.size().height()
        lines = doc.firstBlock().layout()
        if lines.lineCount() > 3:
            height = doc.documentMargin() + lines.lineAt(3).y()
        self.command.setFixedHeight(math.ceil(height) + 2 * self.command.frameWidth())

    def _availability(self, *_):
        reason = self.controller.reason
        # Explain Linux and macOS requirements before enabling the gesture.
        import sys
        if not reason and sys.platform.startswith('linux'):
            reason = 'app-only'
        if not reason and sys.platform == 'darwin' and self.controller.monitor is None:
            from macos_desktop import permission_granted
            if not permission_granted('accessibility'):
                reason = 'mac-accessibility'
        if reason not in ('app-only', 'mac-accessibility', 'unavailable'):
            reason = ''
        message = radial_text(self.language, reason) if reason else ''
        command = ''
        if reason == 'app-only':
            from platform_support import shortcut_command
            command = shortcut_command('radial-menu')
            if QtWidgets.QApplication.platformName().startswith('wayland'):
                message += ' ' + wayland_shortcut_hint(self.language)
        self.status.setText(message)
        # The desktop shortcut command also works with mouse gestures turned off.
        show_command = bool(command) and (platform_support.IS_LINUX or self.enabled.isChecked())
        self.status.setVisible(show_command or (self.enabled.isChecked() and bool(reason)))
        if command != self.command.toPlainText():
            self.command.setPlainText(command)
        self.command.setVisible(show_command)
        screen = self.screen() if self.isVisible() else None
        manager = getattr(QtWidgets.QApplication.instance(), '_dialog_appearance', None)
        if screen and manager is not None:
            available = manager.available_geometry(self)
        else:
            available = screen.availableGeometry() if screen else window_position_context(self)[1]
        self._fit_scaled_content(available)
        if screen is not None:
            frame = self.frameGeometry()
            bounded = centered_window_geometry(frame, frame, available)
            if frame != bounded:
                self.move(bounded.topLeft())

    def _fit_scaled_content(self, available):
        scale = float(self.property('ui_effective_scale') or 1)

        def scaled(value):
            return round(value * scale)

        show_command = not self.command.isHidden()
        card = self._panel.parentWidget()
        margins = self._panel.contentsMargins()
        card_margins = card.contentsMargins()
        border = margins.left() + margins.right() + card_margins.left() + card_margins.right()
        scroll_item = self._panel.itemAt(self._panel.indexOf(self._scroll))
        chrome = self._panel.totalMinimumSize().height() - scroll_item.minimumSize().height()

        def body_height(window_width, scrollbar_width=0):
            view_width = max(1, window_width - border - scrollbar_width)
            if self.shortcut is not None:
                self._key_label.setMinimumWidth(0)
                self.duration.setMinimumWidth(0)
                label_widths = [self.duration.sizeHint().width(), self._key_label.sizeHint().width()]
                prompt = settings_text(self.language, 'hotkey_record_prompt')
                editor_width = self.shortcut.fontMetrics().horizontalAdvance(prompt) + scaled(24)
                preferred = (sum(label_widths) + self.time.width() + scaled(34)
                             + max(self.shortcut.minimumWidth(), editor_width))
                stacked = view_width < preferred
                if stacked:
                    self._key_label.setMinimumWidth(max(label_widths))
                    self.duration.setMinimumWidth(max(label_widths))
                self._opening.setDirection(QtWidgets.QBoxLayout.TopToBottom if stacked
                                           else QtWidgets.QBoxLayout.LeftToRight)
                self._opening.setSpacing(scaled(6 if stacked else 18))
            self.enabled.setText(radial_text(self.language, 'mouse'))
            if self.enabled.sizeHint().width() > view_width:
                self.enabled.setText(radial_text(self.language, 'enabled'))
            if show_command:
                self._fit_command(view_width)
            self._content.invalidate()
            return max(self._content.minimumSize().height(),
                       self._content.totalHeightForWidth(view_width))

        # Preserve readable labels and the footer on narrow laptop screens.
        self._grid.setHorizontalSpacing(scaled(14))
        gutter = border + self._scroll.verticalScrollBar().sizeHint().width() + scaled(4)
        columns = 2 if scaled(self._grid_width) + gutter <= available.width() else 1
        if getattr(self, '_columns', 2) != columns:
            for index, option in enumerate(self.checks.values()):
                self._grid.removeWidget(option)
                self._grid.addWidget(option, index // columns, index % columns)
        self._columns = columns
        grid_width = self._grid.minimumSize().width()
        side = min(scaled(184), available.width() - grid_width - gutter - scaled(16))
        show_preview = side >= scaled(144)
        if show_preview:
            self.preview.setFixedSize(side, side)
        self.preview.setVisible(show_preview)
        body_width = grid_width + gutter + (side + scaled(16) if show_preview else 0)
        width = min(max(scaled(480), body_width), available.width())
        height = body_height(width)
        if chrome + height > available.height() and width < available.width():
            width = min(available.width(), width + scaled(160))
            height = body_height(width)
        if chrome + height > available.height():
            # A vertical scrollbar reduces the width for the wrapped status.
            height = body_height(width, self._scroll.verticalScrollBar().sizeHint().width())
        self._body.setMinimumHeight(height)
        self.resize(width, min(chrome + height, available.height()))

    def accept(self):
        if not self.save.isEnabled():
            return
        chosen = [key for key, check in self.checks.items() if check.isChecked()]
        if not chosen:
            return
        # A portable profile can include Replace, which Linux cannot offer.
        # Retain hidden actions without persisting the temporary fallback wheel
        # when only the timeout or enabled state was changed.
        stored = self.owner.config.get('radial_menu_actions')
        if isinstance(stored, (tuple, list)):
            hidden = [key for key in ALL_ACTIONS if key not in self.checks and key in stored]
            if hidden:
                if tuple(chosen) == preferences(self.owner.config)[0]:
                    chosen = [key for key in self.checks if key in stored]
                chosen = [key for key in ALL_ACTIONS if key in chosen or key in hidden]
        changes = dict(radial_menu_enabled=self.enabled.isChecked(),
                       radial_menu_seconds=int(self.time.value()), radial_menu_actions=chosen)
        if self.shortcut is not None:
            shortcut = self.shortcut.hotkeyText()
            # A change made in the shortcuts page can finish while this dialog
            # is open. If it already owns this shortcut, just save the options.
            if (shortcut != self._initial_key and
                    not self._binding._hotkey_is_unchanged_and_active(self._binding.key, shortcut)):
                self._binding.submit(changes)
                return
        try:
            save_preferences(self.owner, changes, capture_languages=False)
        except (OSError, UnicodeError) as error:
            from styled_dialogs import StyledMessageBox
            logging.warning("Could not save radial menu settings: %s", error)
            StyledMessageBox.warning(self, self.windowTitle(), save_failure_text(self.language))
            return
        self._saved()

    def _saved(self):
        self.owner._sync_radial_menu()
        super().accept()

    def done(self, result):
        if self._binding is not None:
            self._binding.cancel()
        super().done(result)
