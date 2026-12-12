"""Preferences for the desktop action wheel."""
import logging
import math

from PyQt5 import QtGui, QtWidgets
from PyQt5.QtCore import Qt

from assistant_text import assistant_action_text
from button_styles import button_palette, button_qss
from dialog_text import dialog_action_text
from numeric_stepper import NumericStepper
from radial_menu import ALL_ACTIONS, available_actions, preferences
from radial_text import radial_text, wayland_shortcut_hint
from rounded_windows import clip_rounded_window
from settings_persistence import save_failure_text, save_preferences
from styled_dialogs import CenteredFramelessDialog, install_accent_controls, tooltip_text
from ui_scaling import centered_window_geometry, window_position_context


class RadialSettingsDialog(CenteredFramelessDialog):
    def __init__(self, owner):
        super().__init__(owner, drag_height=38)
        self.owner = owner
        self.controller = owner._ensure_radial_menu()
        self.language = owner.current_interface_language
        dark = owner.current_theme != 'Светлая'
        colors = button_palette(dark)
        actions, seconds = preferences(owner.config)
        self.setWindowTitle(radial_text(self.language, 'title'))
        self.setWindowFlag(Qt.BypassGraphicsProxyWidget, True)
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
        title_font.setBold(True)
        title.setFont(title_font)
        box.addWidget(title)
        self.enabled = QtWidgets.QCheckBox(radial_text(self.language, 'enabled'))
        self.enabled.setChecked(owner.config.get('radial_menu_enabled') is True)
        box.addWidget(self.enabled)
        help_label = QtWidgets.QLabel(radial_text(self.language, 'help'))
        help_label.setWordWrap(True)
        box.addWidget(help_label)
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.status)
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
        box.addWidget(self.command)
        self.enabled.toggled.connect(self._availability)
        self.controller.availability_changed.connect(self._availability)

        row = QtWidgets.QHBoxLayout()
        duration = QtWidgets.QLabel(radial_text(self.language, 'time'))
        self.time = NumericStepper(dark=dark)
        self.time.setRange(1, 30)
        self.time.setValue(seconds)
        self.time.setFixedWidth(105)
        self.time.setAccessibleName(duration.text())
        row.addWidget(duration)
        row.addStretch()
        row.addWidget(self.time)
        box.addLayout(row)
        box.addWidget(QtWidgets.QLabel(radial_text(self.language, 'actions')))
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(14)
        self.checks = {}
        for index, action in enumerate(available_actions()):
            label, hint = assistant_action_text(self.language, action)
            option = QtWidgets.QCheckBox(label)
            option.setToolTip(tooltip_text(hint))
            option.setChecked(action in actions)
            option.toggled.connect(self._selection_changed)
            grid.addWidget(option, index // 2, index % 2)
            self.checks[action] = option
        box.addLayout(grid)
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
        background = '#17171b' if dark else '#f7f4f9'
        card.setStyleSheet(f"QFrame#radialSettingsCard {{ background:{background}; "
                           f"border:1px solid {colors['border']}; border-radius:8px; }}"
                           f"QLabel, QCheckBox {{ color:{colors['text']}; background:transparent; }}"
                           f"QTextEdit#radialShortcutCommand {{ background:{colors['surface']}; "
                           f"color:{colors['text']}; border:1px solid {colors['border']}; border-radius:5px; }}")
        install_accent_controls(card, dark=dark)
        self.ensurePolished()
        self._content = box
        self._form_width = max(440, grid.minimumSize().width() + 40)
        self._availability()

    def _selection_changed(self):
        self.save.setEnabled(any(box.isChecked() for box in self.checks.values()))

    def _fit_command(self, width):
        # Measure a copy. The live document must track its viewport when the
        # scrollbar appears, including for very long unbroken folder names.
        doc = self.command.document().clone()
        margins = self._content.contentsMargins()
        frames = 2 * (self.command.frameWidth() + self.command.parentWidget().frameWidth())
        doc.setTextWidth(width - margins.left() - margins.right() - frames)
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
        self.status.setVisible(self.enabled.isChecked() and bool(reason))
        if command != self.command.toPlainText():
            self.command.setPlainText(command)
        show_command = self.enabled.isChecked() and bool(command)
        # A late permission message can add several lines. Measure the card
        # directly so Qt doesn't compress the action rows to fit the old size.
        screen = self.screen() if self.isVisible() else None
        available = screen.availableGeometry() if screen else window_position_context(self)[1]
        width = self._form_width
        if show_command:
            self._fit_command(width)
        self.command.setVisible(show_command)
        self._content.invalidate()
        height = self._content.totalHeightForWidth(width)
        if height > available.height() and width < available.width():
            width = min(available.width(), width + 160)
            height = self._content.totalHeightForWidth(width)
        self.resize(width, height)
        if screen is not None:
            frame = self.frameGeometry()
            bounded = centered_window_geometry(frame, frame, available)
            if frame != bounded:
                self.move(bounded.topLeft())

    def accept(self):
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
        try:
            save_preferences(self.owner, changes, capture_languages=False)
        except (OSError, UnicodeError) as error:
            from styled_dialogs import StyledMessageBox
            logging.warning("Could not save radial menu settings: %s", error)
            StyledMessageBox.warning(self, self.windowTitle(), save_failure_text(self.language))
            return
        self.owner._sync_radial_menu()
        super().accept()
