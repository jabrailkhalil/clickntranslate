"""Paired capture/output selection and compact controls for live text windows."""

from theme_presets import chrome_tokens, is_dark_theme
import html
import logging

from PyQt5 import QtCore, QtGui, QtWidgets, sip
from PyQt5.QtTest import QTest

import game_mode
import platform_support
from button_styles import button_qss
from number_controls import NumberStepper
from settings_window import DropDownCombo, compact_combo_style
from dynamic_templates import TemplateStore, decode_rect, encode_rect, output_style, text
from text_direction import directional_text_flags, text_option
from windows_overlay import configure_surface, rounded_region, set_surface_region
from ui_scaling import ScaledIconToolButton


def make_template(name, sources, outputs, styles, source_language, target_language):
    if not sources or len(sources) != len(outputs) or len(sources) != len(styles):
        raise ValueError('Every source needs an output area and a style')
    screens = QtWidgets.QApplication.screens()
    return {'name': name, 'source_language': source_language, 'target_language': target_language,
            'pairs': [{'source': encode_rect(source, screens), 'output': encode_rect(output, screens), 'style': style}
                      for source, output, style in zip(sources, outputs, styles)]}


class _TemplateNameEdit(QtWidgets.QLineEdit):
    def keyPressEvent(self, event):
        super().keyPressEvent(event)
        if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            # returnPressed owns this action. Bubbling the same key to the
            # selector would repeat it after a declined overwrite dialog.
            event.accept()


class PairedRegionSelector(game_mode.GameRegionSelector):
    template_saved = QtCore.pyqtSignal(object)
    selection_closed = QtCore.pyqtSignal()

    def __init__(self, target_window=0, *, store=None, template_builder=False):
        self._template_builder = bool(template_builder)
        self._selection_closed_emitted = False
        self._outputs = []
        self._styles = []
        self._drag_hit = None
        self._selected_hit = None
        self._loaded_template_name = ''
        self._loading_template = False
        self.store = store or TemplateStore()
        super().__init__(target_window)
        self.setProperty('keyboardCanvas', True)
        self.setProperty('keyboardPairedAreas', True)
        self._screens = QtWidgets.QApplication.screens()
        bounds = QtCore.QRect()
        for screen in self._screens:
            bounds = bounds.united(screen.geometry())
        self.setGeometry(bounds)
        factor = float(self.property('ui_effective_scale') or 1.0)
        dark = is_dark_theme(self._config.get('theme', 'Темная'))
        self.toolbar = QtWidgets.QFrame(self)
        self.toolbar.setObjectName('dynamicSelectionToolbar')
        self.toolbar.setCursor(QtCore.Qt.ArrowCursor)
        self.toolbar.setStyleSheet(f"""
            QFrame#dynamicSelectionToolbar {{ background:{'#121212' if dark else '#f0edf3'};
                border:1px solid {'#584963' if dark else '#bcaacb'}; border-radius:8px; }}
            QLabel, QCheckBox {{ background:transparent; border:0;
                color:{'#eee7f5' if dark else '#302639'}; font-size:{round(13*factor)}px; }}
            QComboBox {{ color:{'#eee7f5' if dark else '#302639'};
                background:{'#211d28' if dark else '#faf8fc'};
                border:1px solid {'#584963' if dark else '#bcaacb'}; border-radius:6px; padding:3px 8px; }}
            QComboBox QAbstractItemView {{ background:{'#211d28' if dark else '#faf8fc'};
                color:{'#eee7f5' if dark else '#302639'};
                selection-background-color:{'#3c3048' if dark else '#d9cbe5'}; }}
        """)
        layout = QtWidgets.QVBoxLayout(self.toolbar)
        layout.setContentsMargins(round(12*factor), round(10*factor), round(12*factor), round(10*factor))
        layout.setSpacing(round(8*factor))
        heading = QtWidgets.QHBoxLayout()
        self.step_label = QtWidgets.QLabel()
        self.step_label.setWordWrap(True)
        self.step_label.setStyleSheet(f'font-size:{round(15*factor)}px; font-weight:600;')
        heading.addWidget(self.step_label, 1)
        self.cancel_button = QtWidgets.QPushButton('×')
        self.cancel_button.setFixedSize(round(28*factor), round(28*factor))
        self.cancel_button.setAccessibleName(game_mode.game_text(self._language, 'cancel_selection'))
        self.cancel_button.setToolTip(self.cancel_button.accessibleName())
        self.cancel_button.setStyleSheet(button_qss(dark, 'close', icon=True))
        self.cancel_button.clicked.connect(self.close)
        heading.addWidget(self.cancel_button)
        layout.addLayout(heading)
        self.selection_controls = QtWidgets.QBoxLayout(QtWidgets.QBoxLayout.LeftToRight)
        self.selection_controls.setSpacing(round(6*factor))
        for controls in ((self.source_combo, self.swap_button, self.target_combo),
                         (self.undo_button, self.start_button)):
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(self.selection_controls.spacing())
            row.setAlignment(QtCore.Qt.AlignLeading)
            for widget in controls:
                widget.setParent(self.toolbar)
                row.addWidget(widget)
                widget.show()
            self.selection_controls.addLayout(row)
        self.selection_controls.setAlignment(QtCore.Qt.AlignLeading)
        layout.addLayout(self.selection_controls)
        self._manual_output = bool(self._config.get('game_manual_output', False))
        self.template_combo = DropDownCombo()
        self.template_combo.setStyleSheet(compact_combo_style(dark))
        self.template_combo.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        self.template_combo.setAccessibleName(text(self._language, 'choose_template'))
        self.template_combo.setToolTip(text(self._language, 'choose_template'))
        self.template_combo.setMinimumHeight(round(28*factor))
        self.template_combo.activated.connect(self._load_template)
        layout.addWidget(self.template_combo)
        self.template_name = None
        if self._template_builder:
            self.setWindowTitle(text(self._language, 'builder_title'))
            self.template_name_row = QtWidgets.QWidget(self.toolbar)
            name_row = QtWidgets.QHBoxLayout(self.template_name_row)
            name_row.setContentsMargins(0, 0, 0, 0)
            name_row.setSpacing(round(8*factor))
            label = QtWidgets.QLabel(text(self._language, 'templates'))
            self.template_name = _TemplateNameEdit()
            self.template_name.setMaxLength(80)
            self.template_name.setPlaceholderText(text(self._language, 'templates'))
            self.template_name.setAccessibleName(text(self._language, 'templates'))
            self.template_name.setToolTip(text(self._language, 'create_template_hint'))
            self.template_name.setMinimumHeight(round(28*factor))
            from classic_style import classic_palette
            colors = classic_palette(dark)
            self.template_name.setStyleSheet(f'QLineEdit {{ background:{colors["field"]}; color:{colors["text"]}; '
                f'border:1px solid {colors["border"]}; border-radius:7px; padding:2px 6px; font-size:{round(14*factor)}px; }}')
            self.template_name.setLayoutDirection(QtCore.Qt.RightToLeft if self._language == 'ar' else QtCore.Qt.LeftToRight)
            label.setBuddy(self.template_name)
            name_row.addWidget(label)
            name_row.addWidget(self.template_name, 1)
            layout.addWidget(self.template_name_row)
            self.template_name.textChanged.connect(self._update_selection_controls)
            self.template_name.returnPressed.connect(self._start_selected_regions)
        self.selection_note = QtWidgets.QLabel(text(self._language, 'selection_hint' if self._manual_output else 'simple_selection_hint'))
        self.selection_note.setWordWrap(True)
        self.selection_note.setStyleSheet(f'color:{"#b9b1c2" if dark else "#71647b"}; font-size:{round(12*factor)}px;')
        layout.addWidget(self.selection_note)
        from styled_dialogs import install_accent_controls
        install_accent_controls(self.toolbar, dark=dark)
        self._refresh_templates()
        if not self._template_builder:
            self._restore_last_template()
        else:
            self.selection_note.setText(text(self._language, 'create_template_hint'))
        self._layout_controls()
        self._update_selection_controls()
        self.toolbar.show()
        self.setFocus(QtCore.Qt.OtherFocusReason)

    def _layout_controls(self):
        if not hasattr(self, 'toolbar'):
            return super()._layout_controls()
        self.undo_button.ensurePolished()
        self.undo_button.setFixedWidth(max(self.undo_button.width(), self.undo_button.sizeHint().width()))
        monitor = self._screen.geometry().translated(-self.geometry().topLeft())
        factor = float(self.property('ui_effective_scale') or 1.0)
        self.toolbar.setFixedWidth(min(round(640*factor), monitor.width()-24))
        if hasattr(self, 'selection_controls'):
            controls = (self.source_combo, self.swap_button, self.target_combo,
                        self.undo_button, self.start_button)
            width = sum(widget.width() for widget in controls) + (len(controls)-1)*self.selection_controls.spacing()
            margins = self.toolbar.layout().contentsMargins()
            available = self.toolbar.contentsRect().width() - margins.left() - margins.right()
            self.selection_controls.setDirection(QtWidgets.QBoxLayout.LeftToRight if width <= available
                                                else QtWidgets.QBoxLayout.TopToBottom)
        self.toolbar.adjustSize()
        self.toolbar.move(monitor.center().x()-self.toolbar.width()//2, monitor.top()+round(16*factor))
        self._caption_top = self.toolbar.geometry().bottom()+8

    def _complete(self):
        return bool(self._regions) and len(self._outputs) == len(self._regions) and all(rect is not None for rect in self._outputs)

    def _update_selection_controls(self):
        if not hasattr(self, 'start_button'):
            return
        complete = self._complete()
        named = not self._template_builder or bool(getattr(self, 'template_name', None)
                                                    and self.template_name.text().strip())
        self.start_button.setEnabled(complete and named and bool(self.source_combo.currentData() and self.target_combo.currentData()))
        self.start_button.setText(text(self._language, 'save') if self._template_builder else game_mode.game_text(self._language, 'start'))
        self.start_button.setAccessibleName(self.start_button.text())
        if self._template_builder:
            self.start_button.setToolTip(text(self._language, 'create_template_hint'))
            self.start_button.ensurePolished()
            self.start_button.setFixedWidth(max(self.start_button.width(), self.start_button.sizeHint().width()))
        self.undo_button.setEnabled(bool(self._regions))
        if hasattr(self, 'step_label'):
            key = 'output' if self._outputs and self._outputs[-1] is None else ('simple_ready' if complete else 'source')
            self.step_label.setText(text(self._language, 'builder_ready' if self._template_builder and complete else key))
            self._layout_controls()
        self.update()

    def _refresh_templates(self):
        try:
            values = self.store.load()
        except Exception:
            logging.getLogger('clickntranslate.game').exception('Unable to load dynamic templates')
            values = []
        with QtCore.QSignalBlocker(self.template_combo):
            self.template_combo.clear()
            self.template_combo.addItem(text(self._language, 'new_layout'), None)
            for value in values:
                self.template_combo.addItem(value['name'], value)
        self.template_combo.setVisible(bool(values) and not self._template_builder)

    def _saved_template_index(self, name):
        # Index zero is a command, even when a layout shares its caption.
        key = name.casefold()
        return next((index for index in range(1, self.template_combo.count())
                     if self.template_combo.itemText(index).casefold() == key), 0)

    def _load_template(self, index, *, use_current_languages=False):
        if self._selection_closed_emitted:
            return False
        value = self.template_combo.itemData(index)
        if not value:
            self.template_combo.setCurrentIndex(0)
            self._loaded_template_name = ''
            self._manual_output = bool(self._config.get('game_manual_output', False))
            self._regions, self._outputs, self._styles = [], [], []
            self._selected_region = self._selected_hit = self._drag_hit = None
            self._start = self._end = None
            self.selection_note.setText(text(self._language, 'selection_hint' if self._manual_output else 'simple_selection_hint'))
            self._update_selection_controls()
            return
        source = (self._config.get('game_translate_source_language') if use_current_languages else None) or value['source_language']
        target = (self._config.get('game_translate_target_language') if use_current_languages else None) or value['target_language']
        source_index = self.source_combo.findData(source)
        targets = self._translation_targets_for_source(source, self._config)
        if source_index < 0 or target not in targets:
            self.selection_note.setText(text(self._language, 'unavailable'))
            with QtCore.QSignalBlocker(self.template_combo):
                self.template_combo.setCurrentIndex(self._saved_template_index(self._loaded_template_name))
            self._layout_controls()
            return
        # Resolve every source and output before changing the current layout.
        # A missing monitor must never silently become the primary screen.
        try:
            origin = self.geometry().topLeft()
            sources = [decode_rect(pair['source'], self._screens).translated(-origin) for pair in value['pairs']]
            outputs = [decode_rect(pair['output'], self._screens).translated(-origin) for pair in value['pairs']]
        except RuntimeError:
            # A QScreen in the frozen desktop layout has already been deleted.
            self.close()
            return False
        except (ValueError, KeyError, TypeError):
            from capture_regions import text as region_text
            self.selection_note.setText(region_text(self._language, 'dynamic_missing'))
            with QtCore.QSignalBlocker(self.template_combo):
                self.template_combo.setCurrentIndex(self._saved_template_index(self._loaded_template_name))
            self._layout_controls()
            return False
        self.selection_note.setText(text(self._language, 'selection_hint' if self._manual_output else 'simple_selection_hint'))
        self.template_combo.setCurrentIndex(index)
        self._loading_template = True
        try:
            self.source_combo.setCurrentIndex(source_index)
            self._fill_targets(target)
        finally:
            self._loading_template = False
        self._loaded_template_name = value['name']
        self._regions = sources
        self._outputs = outputs
        self._manual_output = any(source != output for source, output in zip(self._regions, self._outputs))
        self.selection_note.setText(text(self._language, 'selection_hint' if self._manual_output else 'simple_selection_hint'))
        self._styles = [output_style(pair['style']) for pair in value['pairs']]
        self._selected_region = self._selected_hit = self._drag_hit = None
        self._start = self._end = None
        self._update_selection_controls()
        return True

    def _persist_pair(self):
        # Restoring a preview, then cancelling, must not rewrite languages.
        if not self._loading_template and not self._template_builder:
            super()._persist_pair()

    def _restore_last_template(self):
        if self._config.get('game_remember_template') is not True:
            return
        name = self._config.get('game_last_template', '')
        if not isinstance(name, str) or not name:
            return
        index = self._saved_template_index(name)
        if index > 0:
            self._load_template(index, use_current_languages=True)
        else:
            from capture_regions import text as region_text
            self.selection_note.setText(region_text(self._language, 'dynamic_missing'))

    def _remove_region(self, index):
        if index is not None and 0 <= index < len(self._regions):
            for values in (self._regions, self._outputs, self._styles):
                values.pop(index)
        self._selected_region = self._selected_hit = self._drag_hit = None
        self._update_selection_controls()

    def _undo_last_region(self):
        if self._regions:
            self._remove_region(len(self._regions)-1)

    def _hit(self, point):
        for index in reversed(range(len(self._regions))):
            if not self._manual_output and self._regions[index].contains(point):
                return index, 'source'
            for kind, rect in (('output', self._outputs[index]), ('source', self._regions[index])):
                if rect is not None and rect.contains(point):
                    return index, kind
        return None

    def _rect_for_hit(self, hit):
        return (self._outputs if hit[1] == 'output' else self._regions)[hit[0]]

    def _screen_local_bounds(self, point):
        global_point = point+self.geometry().topLeft()
        screen = QtWidgets.QApplication.screenAt(global_point)
        if screen is None:
            return QtCore.QRect()
        return screen.geometry().translated(-self.geometry().topLeft())

    def mousePressEvent(self, event):
        hit = self._hit(event.pos())
        if event.button() == QtCore.Qt.RightButton:
            self._remove_region(hit[0]) if hit else self._undo_last_region()
            return
        if event.button() != QtCore.Qt.LeftButton:
            return
        self.setFocus(QtCore.Qt.MouseFocusReason)
        self._selected_hit = hit
        self._selected_region = hit[0] if hit else None
        if hit and self._remove_button_rect(self._rect_for_hit(hit)).contains(event.pos()):
            self._remove_region(hit[0])
            return
        pending_output = bool(self._outputs) and self._outputs[-1] is None
        if hit and not pending_output and not event.modifiers() & QtCore.Qt.ShiftModifier:
            self._drag_hit = hit
            self._move_offset = event.pos()-self._rect_for_hit(hit).topLeft()
        else:
            self._start = self._end = event.pos()
        self.update()

    def mouseMoveEvent(self, event):
        if self._drag_hit:
            rect = self._rect_for_hit(self._drag_hit)
            bounds = self._screen_local_bounds(event.pos())
            if bounds.isEmpty():
                return
            rect.setSize(QtCore.QSize(min(rect.width(), bounds.width()), min(rect.height(), bounds.height())))
            point = event.pos()-self._move_offset
            rect.moveTopLeft(QtCore.QPoint(max(bounds.left(), min(point.x(), bounds.right()-rect.width()+1)),
                                           max(bounds.top(), min(point.y(), bounds.bottom()-rect.height()+1))))
            if not self._manual_output:
                self._outputs[self._drag_hit[0]] = QtCore.QRect(rect)
        elif self._start is not None:
            self._end = event.pos()
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != QtCore.Qt.LeftButton:
            return
        if self._drag_hit:
            self.mouseMoveEvent(event)
            self._drag_hit = None
            return
        if self._start is None:
            return
        rect = QtCore.QRect(self._start, event.pos()).normalized().intersected(self._screen_local_bounds(self._start))
        self._start = self._end = None
        if rect.width() >= 60 and rect.height() >= 24:
            if self._outputs and self._outputs[-1] is None:
                self._outputs[-1] = rect
            elif len(self._regions) < 16:
                self._regions.append(rect)
                self._outputs.append(None if self._manual_output else QtCore.QRect(rect))
                self._styles.append(output_style(opacity=int(self._config.get('game_overlay_opacity', 88))))
        self._update_selection_controls()

    def _new_keyboard_area(self):
        if len(self._regions) >= 16 or (self._outputs and self._outputs[-1] is None):
            return
        from keyboard_navigation import edit_area
        bounds = self._screen.geometry().translated(-self.geometry().topLeft())
        rect = edit_area(None, bounds, 0, minimum=(60, 24))
        self._regions.append(rect)
        self._outputs.append(None if self._manual_output else QtCore.QRect(rect))
        self._styles.append(output_style(opacity=int(self._config.get('game_overlay_opacity', 88))))
        self._selected_region = len(self._regions)-1
        self._selected_hit = (self._selected_region, 'source')

    def keyPressEvent(self, event):
        key = event.key()
        arrows = (QtCore.Qt.Key_Left, QtCore.Qt.Key_Right, QtCore.Qt.Key_Up, QtCore.Qt.Key_Down)
        if key not in arrows+(QtCore.Qt.Key_N, QtCore.Qt.Key_Insert, QtCore.Qt.Key_Space, QtCore.Qt.Key_PageUp, QtCore.Qt.Key_PageDown):
            return super().keyPressEvent(event)
        if event.modifiers() & (QtCore.Qt.AltModifier | QtCore.Qt.MetaModifier):
            return super().keyPressEvent(event)
        if key in (QtCore.Qt.Key_N, QtCore.Qt.Key_Insert) or not self._regions:
            self._new_keyboard_area()
        if not self._regions:
            return
        index, kind = self._selected_hit or (len(self._regions)-1, 'source')
        if key in (QtCore.Qt.Key_PageUp, QtCore.Qt.Key_PageDown):
            index = (index+(-1 if key == QtCore.Qt.Key_PageUp else 1)) % len(self._regions)
            kind = 'source'
        elif key == QtCore.Qt.Key_Space:
            kind = 'output' if kind == 'source' else 'source'
            if kind == 'output' and self._outputs[index] is None:
                self._outputs[index] = QtCore.QRect(self._regions[index])
        elif key in arrows:
            from keyboard_navigation import edit_area
            current = (self._outputs if kind == 'output' else self._regions)[index]
            bounds = self._screen_local_bounds(current.center())
            if bounds.isEmpty():
                event.accept()
                return
            edited = edit_area(current, bounds, key, event.modifiers(), minimum=(60, 24))
            (self._outputs if kind == 'output' else self._regions)[index] = edited
            if kind == 'output' and edited != self._regions[index]:
                self._manual_output = True
            elif kind == 'source' and not self._manual_output:
                self._outputs[index] = QtCore.QRect(edited)
        self._selected_region, self._selected_hit = index, (index, kind)
        self._update_selection_controls()
        event.accept()

    def _start_selected_regions(self):
        if self._selection_closed_emitted or not self._complete() or not self.start_button.isEnabled():
            return
        if self._template_builder:
            self._save_template()
            return
        origin = self.geometry().topLeft()
        sources = [rect.translated(origin) for rect in self._regions]
        outputs = [rect.translated(origin) for rect in self._outputs]
        try:
            screens = QtWidgets.QApplication.screens()
            for rect in sources+outputs:
                encode_rect(rect, screens)
        except (ValueError, RuntimeError):
            from capture_regions import text as region_text
            self.selection_note.setText(region_text(self._language, 'dynamic_missing'))
            self._layout_controls()
            return
        target_window = self._target_window
        if platform_support.IS_MAC:
            try:
                from macos_desktop import window_number_at_point
                center = sources[0].center()
                target_window = window_number_at_point(center.x(), center.y()) or target_window
            except Exception:
                logging.getLogger('clickntranslate.game').exception('Unable to bind selected source window')
        if self._selection_closed_emitted or sip.isdeleted(self):
            return
        # Binding the target after close() can flush deferred widget deletion.
        source, target = str(self.source_combo.currentData()), str(self.target_combo.currentData())
        styles = list(self._styles)
        selected = self.template_combo.currentData()
        template_name = selected['name'] if selected else ''
        self._persist_pair()
        if self._config.get('game_remember_template') is True:
            from ocr import _write_ocr_config_updates
            _write_ocr_config_updates({'game_last_template': template_name})
        if self._selection_closed_emitted or sip.isdeleted(self):
            return
        self._starting_session = True
        self.close()
        if platform_support.IS_WINDOWS:
            target_window = game_mode._window_at_point(sources[0].center())
        game_mode._begin_game_session(sources, source, target, target_window, output_regions=outputs,
                                      output_styles=styles, template_name=template_name)

    def _save_template(self):
        name = self.template_name.text().strip() if self.template_name is not None else ''
        if (not name or not self._complete() or not self.source_combo.currentData()
                or not self.target_combo.currentData()):
            return
        origin = self.geometry().topLeft()
        try:
            values = self.store.load()
            duplicate = next((item for item in values if item['name'].casefold() == name.casefold()), None)
            if duplicate:
                from styled_dialogs import StyledMessageBox
                question = text(self._language, 'replace_question').format(name=duplicate['name'])
                answer = StyledMessageBox.question(self, text(self._language, 'replace_title'),
                    '<p>' + html.escape(question) + '</p>',
                    StyledMessageBox.Yes | StyledMessageBox.No, StyledMessageBox.No)
                if answer != StyledMessageBox.Yes or self._selection_closed_emitted or sip.isdeleted(self):
                    return
            value = self.store.save(make_template(name,
                [rect.translated(origin) for rect in self._regions],
                [rect.translated(origin) for rect in self._outputs], self._styles,
                str(self.source_combo.currentData()), str(self.target_combo.currentData())))
        except Exception:
            logging.getLogger('clickntranslate.game').exception('Unable to save constructed template')
            self.selection_note.setText(text(self._language, 'save_error'))
            self._layout_controls()
            return
        self.template_saved.emit(value)
        if not self._selection_closed_emitted and not sip.isdeleted(self):
            self.close()

    def _screen_removed(self, screen):
        # Unlike a single-screen selector this canvas spans every display.
        screens = getattr(self, '_screens', (self._screen,))
        if not self._selection_closed_emitted and any(screen is item for item in screens):
            self.close()

    def closeEvent(self, event):
        super().closeEvent(event)
        if not self._selection_closed_emitted:
            self._selection_closed_emitted = True
            self.selection_closed.emit()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.fillRect(self.rect(), QtGui.QColor(4, 7, 12, 112))
        areas = [(index, kind, rect) for index, source in enumerate(self._regions)
                 for kind, rect in (('source', source), ('output', self._outputs[index]))
                 if rect is not None and (kind == 'source' or rect != source)]
        if self._start is not None and self._end is not None:
            kind = 'output' if self._outputs and self._outputs[-1] is None else 'source'
            areas.append((-1, kind, QtCore.QRect(self._start, self._end).normalized()))
        painter.setFont(QtGui.QFont('Segoe UI', 9))
        for index, kind, rect in areas:
            color = QtGui.QColor('#b596dd' if kind == 'source' else '#79c9ae')
            painter.setCompositionMode(QtGui.QPainter.CompositionMode_Clear)
            painter.fillRect(rect, QtCore.Qt.transparent)
            painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceOver)
            faint = QtGui.QColor(color)
            faint.setAlpha(15)
            painter.fillRect(rect, faint)
            painter.setPen(QtGui.QPen(color, 2))
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawRect(rect)
            if self.hasFocus() and self._selected_hit == (index, kind):
                painter.setPen(QtGui.QPen(QtGui.QColor('#f5ecff'), 1, QtCore.Qt.DashLine))
                painter.drawRect(rect.adjusted(3, 3, -3, -3))
            if index >= 0:
                label = f'{index+1} · {text(self._language, "read" if kind == "source" else "write")}'
                badge = QtCore.QRect(rect.x()+4, rect.y()+4, min(rect.width()-36, painter.fontMetrics().horizontalAdvance(label)+12), 20)
                painter.fillRect(badge, QtGui.QColor('#211d29'))
                painter.drawText(badge, QtCore.Qt.AlignCenter, label)
                painter.drawText(self._remove_button_rect(rect), QtCore.Qt.AlignCenter, '×')
        painter.end()


def open_template_builder(owner, on_saved=None):
    """Open the existing area editor to save a layout without starting OCR.

    It owns the same desktop mode as Dynamic selection, so other capture
    shortcuts can cancel it normally. Returning from a superseded selection
    must not raise the main window above the replacement capture mode.
    """
    from mode_coordinator import active_mode, request_mode, release_mode
    current = getattr(owner, '_dynamic_template_builder', None)
    if current is not None and not sip.isdeleted(current):
        current.raise_()
        current.activateWindow()
        return current
    permission = getattr(owner, '_ensure_capture_permission', None)
    if callable(permission) and not permission():
        return None
    if game_mode.game_mode_active():
        game_mode.stop_game_mode()
    if not request_mode('game', game_mode.stop_game_mode):
        return None
    was_visible = owner.isVisible()
    owner.hide()
    try:
        selector = PairedRegionSelector(template_builder=True)
    except Exception:
        release_mode('game')
        if was_visible and not sip.isdeleted(owner):
            owner.show()
        logging.getLogger('clickntranslate.game').exception('Unable to open template builder')
        return None
    game_mode._game_selector_ref = selector
    owner._dynamic_template_builder = selector
    if callable(on_saved):
        selector.template_saved.connect(on_saved)

    def closed():
        if sip.isdeleted(owner):
            return
        owner._dynamic_template_builder = None
        def restore():
            if was_visible and not sip.isdeleted(owner) and active_mode() is None:
                owner.show()
                owner.raise_()
                owner.activateWindow()
        QtCore.QTimer.singleShot(0, restore)
    selector.selection_closed.connect(closed)
    return selector


class _FittedCaption(QtWidgets.QLabel):
    """Keep the selected output rectangle and use the preferred size when it fits."""

    _fit_key = None

    def _fit_font(self, painter, bounds, text, options):
        font = self.font()
        key = (hash(text), bounds.size(), font, self.logicalDpiY(), self.devicePixelRatioF())
        if self._fit_key == key:
            return self._fitted_font
        preferred = font.pixelSize()
        candidate = QtGui.QFont(font)
        low, high = min(10, preferred), preferred
        while low < high:
            # Try the actual setting first. Short subtitles only need one pass.
            size = preferred if high == preferred else (low + high + 1) // 2
            candidate.setPixelSize(size)
            painter.setFont(candidate)
            extent = painter.boundingRect(bounds, text, options)
            if extent.width() <= bounds.width() and extent.height() <= bounds.height():
                low = size
            else:
                high = size - 1
        if low > 0:
            candidate.setPixelSize(low)
        self._fit_key, self._fitted_font = key, candidate
        return candidate

    def paintEvent(self, event):
        text = self.text()
        bounds = QtCore.QRectF(self.contentsRect())
        if not text or bounds.isEmpty():
            return
        painter = QtGui.QPainter(self)
        # The text's leading edge follows the translation, independently of
        # the settings UI. Do not mirror the explicit right edge a second time.
        options = text_option(text, directional_text_flags(text) | QtCore.Qt.AlignAbsolute | QtCore.Qt.AlignTop)
        options.setWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
        painter.setFont(self._fit_font(painter, bounds, text, options))
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(bounds, text, options)
        painter.end()


class PairedTranslationOverlay(game_mode.GameTranslationOverlay):
    """OCR reads region; this window paints only the translated text elsewhere."""

    caption_type = _FittedCaption

    def __init__(self, region, source_language, target_language, target_window=0, *, output_region, style=None, start_delay_ms=0):
        self._remember_output_rect(output_region)
        self.output_style = output_style(style)
        self._output_frame = QtGui.QImage()
        self._output_ready = False
        self.controls = None
        super().__init__(region, source_language, target_language, target_window, start_delay_ms=start_delay_ms)
        self.translation_label.clear()
        self.translation_label.setTextFormat(QtCore.Qt.PlainText)
        self.layout().setSizeConstraint(QtWidgets.QLayout.SetNoConstraint)
        self.translation_label.setMinimumSize(0, 0)
        self.translation_label.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored)
        self.original_label.hide()
        self._startup_frame_visible = False
        self._output_ready = True
        self._update_capture_shape()

    def _remember_output_rect(self, rect):
        self.output_rect = QtCore.QRect(rect)
        self._output_screen = QtWidgets.QApplication.screenAt(self.output_rect.center())

    def _screen_removed(self, screen):
        # Qt can move a tool window to the primary display after this signal.
        # Retire only the affected pair before it can paint or read there.
        if not self._closed and screen is self._output_screen:
            self.close()
        else:
            super()._screen_removed(screen)

    def _apply_style(self):
        dark = is_dark_theme(self.config.get('theme', 'Темная'))
        alpha = round(255*self.output_style['opacity']/100)
        background = f'rgba(18,16,22,{alpha})' if dark else f'rgba(245,243,247,{alpha})'
        color = '#eee7f5' if dark else '#251f2b'
        self.setStyleSheet(f'QFrame#gameTranslationCard {{ background:{background}; border:0; border-radius:4px; }}'
                          f'QLabel {{ background:transparent; border:0; color:{color}; }}'
                          f'QLabel#gameTranslation {{ font:{self.output_style["font_size"]}px "Segoe UI"; }}')
        if self.card.layout():
            self.card.layout().setContentsMargins(6, 4, 6, 4)
            self.card.layout().setSpacing(0)

    def _place_near_region(self):
        self.setGeometry(self.output_rect)
        self._update_capture_shape()
        if self.controls:
            self.controls.place()

    def _update_bound_region(self):
        previous = QtCore.QRect(self.region)
        follows_source = self.output_rect == previous
        super()._update_bound_region()
        if follows_source and self.region != previous:
            self._remember_output_rect(self.region)
            self._place_near_region()

    def moveEvent(self, event):
        super().moveEvent(event)
        if self._output_ready:
            self._remember_output_rect(self.geometry())
            # The composited background belongs to the old screen position.
            # A paused session might not capture a replacement for a long time.
            if not self._output_frame.isNull():
                self._output_frame = QtGui.QImage()
                self.update()
            if self.controls:
                self.controls.place()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._output_ready:
            self._remember_output_rect(self.geometry())
            self._output_frame = QtGui.QImage()
            self._update_capture_shape()
            if self.controls:
                self.controls.place()

    def set_output_geometry(self, rect):
        # Mixed-DPI desktops can have gaps in logical coordinates. Clamp to
        # the previous display until the drag reaches another real screen.
        screen = (QtWidgets.QApplication.screenAt(rect.center())
                  or QtWidgets.QApplication.screenAt(self.output_rect.center()))
        if screen is None:
            return
        bounds = screen.geometry()
        rect = QtCore.QRect(rect)
        rect.setSize(QtCore.QSize(min(bounds.width(), max(60, rect.width())), min(bounds.height(), max(24, rect.height()))))
        rect.moveTopLeft(QtCore.QPoint(max(bounds.left(), min(rect.x(), bounds.right()-rect.width()+1)),
                                       max(bounds.top(), min(rect.y(), bounds.bottom()-rect.height()+1))))
        self._remember_output_rect(rect)
        self._place_near_region()

    def _capture_windows(self):
        overlays = [item for item in game_mode._game_overlay_refs if not item._closed]
        if self not in overlays:
            overlays.append(self)
        return list(dict.fromkeys(widget for item in overlays for widget in (item, getattr(item, 'controls', None)) if widget is not None))

    def _grab_region(self):
        windows = self._capture_windows()
        if platform_support.IS_WINDOWS:
            if any(widget.isVisible() and not widget._capture_excluded for widget in windows):
                raise RuntimeError('Windows cannot exclude a translation window from capture')
            return super()._grab_region()
        # Mac's compositor excludes our windows from a grab automatically, and
        # X11 has no such exclusion at all: windowOpacity only works with a
        # compositor and does not remove the window from a root grab. A window
        # that overlaps the captured region is therefore hidden for the grab
        # and restored afterwards, while windows outside the region stay
        # untouched and keep the output visible without any flicker.
        region = QtCore.QRect(self.region)
        generation = self._ocr_generation
        hidden = [widget for widget in windows
                  if widget.isVisible() and widget.geometry().intersects(region)]
        for widget in hidden:
            if isinstance(widget, OutputControls):
                widget._unmapped_for_capture = True
            widget.hide()
        if hidden:
            # Let the window manager actually unmap the windows and repaint the
            # exposed region before the grab; XGetImage right after hide() can
            # still return the old backing store.
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ExcludeUserInputEvents)
            QTest.qWait(60)
        try:
            if (not game_mode._current_game_capture(self, generation)
                    or (hidden and not game_mode._game_target_available(self))):
                return None
            # Same capture as the base class, but without its windowOpacity
            # dance: visibility here is managed by hide()/show() above.
            from ocr import grab_screen_pixmap
            screen = QtWidgets.QApplication.screenAt(region.center())
            if screen is None:
                return QtGui.QPixmap()
            geometry = screen.geometry()
            local = region.translated(-geometry.left(), -geometry.top())
            return grab_screen_pixmap(screen, local.x(), local.y(), local.width(), local.height())
        finally:
            for widget in hidden:
                if sip.isdeleted(widget):
                    continue
                if isinstance(widget, OutputControls):
                    widget._unmapped_for_capture = False
                    if not widget._toolbar_requested or widget._closing:
                        continue
                elif widget._closed:
                    continue
                if widget.isHidden():
                    game_mode._show_dynamic_window(widget)

    def _idle_output(self):
        return self._empty_ocr_frames >= 2 and self.card.isHidden() and self.output_style['locked']

    def _prepare_windows_background(self, image, *, scan):
        # A hidden, locked result has no border or text to composite. Keep
        # probing the source normally and refresh the output on any OCR tick.
        if not scan and self._idle_output():
            return True
        if self.output_rect == self.region:
            self._output_frame = image
            return True
        # A solid locked card hides every pixel in the second rectangle.
        # Do not keep reading another monitor just to paint over those pixels.
        if self.output_style['locked'] and self.output_style['opacity'] == 100:
            self._output_frame = QtGui.QImage()
            return True
        from ocr import grab_screen_pixmap
        destination = QtCore.QRect(self.output_rect)
        screen = QtWidgets.QApplication.screenAt(destination.center())
        if screen is None:
            self._output_frame = QtGui.QImage()
            return True
        # This second compositor read can also dispatch stop, move or timer
        # events. A discarded pair must not start OCR.
        local = destination.translated(-screen.geometry().topLeft())
        pixels = game_mode._grab_game_frame(self, lambda: grab_screen_pixmap(screen, *local.getRect()))
        if (pixels is None or destination != self.output_rect
                or QtWidgets.QApplication.screenAt(destination.center()) is not screen):
            return False
        self._output_frame = pixels.toImage()
        return True

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        if platform_support.IS_WINDOWS:
            solid = (not self.card.isHidden() and self.output_style['locked']
                     and self.output_style['opacity'] == 100)
            if not solid and not self._output_frame.isNull():
                frame = self._output_frame
                if self.output_rect == self.region and not self.card.isHidden():
                    # In-place subtitles should pick up the scene colours, not
                    # a second set of glyphs. Keep transparent and relocated
                    # outputs sharp. The OCR worker always gets the original.
                    step = round(32 * (self.output_style['opacity'] / 100) ** 2)
                    if step > 1:
                        frame = frame.scaled(max(1, self.width() // step), max(1, self.height() // step),
                                             QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)
                        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
                painter.drawImage(self.rect(), frame)
            else:
                _cfg_theme = self.config.get('theme')
                painter.fillRect(self.rect(), QtGui.QColor(
                    chrome_tokens(_cfg_theme)['overlay_bg'] if _cfg_theme in ('midnight', 'frost', 'ember', 'sand')
                    else ('#121016' if is_dark_theme(_cfg_theme) else '#f5f3f7')))
        if not self.output_style['locked']:
            painter.setPen(QtGui.QPen(QtGui.QColor('#79c9ae'), 1, QtCore.Qt.DashLine))
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()

    def _update_capture_shape(self):
        if not platform_support.IS_WINDOWS or not hasattr(self, 'card'):
            return
        shape = (self.size(), self.card.isHidden(), self.output_style['locked'])
        if shape == getattr(self, '_output_shape', None):
            return
        region = rounded_region(self.rect(), 4) if not self.card.isHidden() else QtGui.QRegion()
        if not self.output_style['locked']:
            region |= QtGui.QRegion(self.rect()) - QtGui.QRegion(self.rect().adjusted(1, 1, -1, -1))
        set_surface_region(self, region, windows=platform_support.IS_WINDOWS)
        self._output_shape = shape

    def _set_status(self, key, active=True):
        self._diagnostic_status = key
        self._startup_frame_visible = False
        if key in {'no_text', 'waiting', 'ocr_error'} and self._idle_output() and not self._output_frame.isNull():
            self._output_frame = QtGui.QImage()
        self.status_label.hide()
        self.original_label.hide()
        if self.controls:
            error = game_mode.game_text(self.language, key) if key in {'capture_error', 'ocr_error', 'translation_error'} else ''
            self.controls.set_error(error, self)
        self._update_capture_shape()

    def _can_preview_caption(self):
        # A focused editor may preview its existing text. It never grants
        # permission to capture, recognize or translate another frame.
        if not self.target_window or self._bound_window_rect.isNull():
            return False
        try:
            editor = self.controls
            if (not editor or editor.overlay is not self or not editor.panel.isVisible()
                    or not editor.isActiveWindow()
                    or QtWidgets.QApplication.applicationState() != QtCore.Qt.ApplicationActive):
                return False
            point = self.region.center()
            if platform_support.IS_WINDOWS:
                if (game_mode._foreground_window() != int(editor.winId())
                        or game_mode._window_is_minimized(self.target_window)):
                    return False
                visible = game_mode._window_at_point(point)
            elif platform_support.IS_MAC:
                from macos_desktop import window_number_at_point
                visible = window_number_at_point(point.x(), point.y())
            else:
                return False
            return (visible == self.target_window
                    and game_mode._window_rect(visible) == self._bound_window_rect)
        except Exception:
            return False

    def _scan_once(self):
        if self._closed:
            return
        if self._target_suspended:
            if not self.card.isHidden() and not self._can_preview_caption():
                self._discard_preview()
        elif self.paused and not self.card.isHidden():
            # A manual pause stops captures, but the owner may still disappear.
            game_mode._game_target_available(self)
        super()._scan_once()

    def _discard_preview(self):
        self.card.hide()
        self.original_label.clear()
        self.translation_label.clear()
        self._update_capture_shape()

    def _clear_inactive_scene(self):
        preview = (self._has_shown_translation and not self._caption_deadline.isActive()
                   and not self.card.isHidden() and self._can_preview_caption())
        self._output_frame = QtGui.QImage()
        super()._clear_inactive_scene()
        if preview:
            self.original_label.clear()
            self.card.show()
            self._update_capture_shape()
            self.update()
        else:
            self._discard_preview()

    def change_style(self, **values):
        self.output_style = output_style({**self.output_style, **values})
        self._apply_style()
        self._update_capture_shape()
        self.update()

    def closeEvent(self, event):
        self._output_frame = QtGui.QImage()
        super().closeEvent(event)
        if self.controls:
            self.controls.detach(self)


class OutputControls(QtWidgets.QFrame):
    """One session toolbar for all outputs, with inline optional settings."""
    def __init__(self, overlays, template_name=''):
        super().__init__(None, QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint)
        self.overlays = list(overlays)
        self.overlay = self.overlays[0]
        self.language = self.overlay.language
        self._gesture = None
        self._drag_offset = None
        self._closing = False
        self._unmapped_for_capture = False
        self._errors = {}
        self._placed = False
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        configure_surface(self, windows=platform_support.IS_WINDOWS)
        if platform_support.IS_MAC:
            self.setAttribute(QtCore.Qt.WA_MacAlwaysShowToolWindow, True)
        self.setObjectName('outputControls')
        dark = is_dark_theme(self.overlay.config.get('theme', 'Темная'))
        self._dark = dark
        self.setStyleSheet(f"""
            QFrame#outputControls {{ background:{'#121212' if dark else '#f0edf3'};
                border:1px solid {'#584963' if dark else '#bcaacb'}; border-radius:8px; }}
            QLabel, QCheckBox {{ color:{'#eee7f5' if dark else '#302639'}; background:transparent; border:0; font-size:13px; }}
            QCheckBox {{ spacing:7px; }}
            QCheckBox::indicator {{ width:17px; height:17px; }}
            QLineEdit, QSpinBox, QComboBox {{ background:{'#211d28' if dark else '#faf8fc'};
                color:{'#eee7f5' if dark else '#302639'}; border:1px solid {'#584963' if dark else '#bcaacb'};
                border-radius:5px; padding:3px 6px; font-size:13px; }}
            QComboBox QAbstractItemView {{ background:{'#211d28' if dark else '#faf8fc'};
                color:{'#eee7f5' if dark else '#302639'}; selection-background-color:{'#3c3048' if dark else '#d9cbe5'}; }}
        """)
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(8)
        header = QtWidgets.QHBoxLayout()
        header.setSpacing(6)
        self.direction = QtWidgets.QLabel(f'{self.overlay.source_language.upper()} → {self.overlay.target_language.upper()}')
        self.direction.setStyleSheet('font-size:13px; font-weight:600;')
        # Language codes stay LTR even when the toolbar is mirrored.
        if self.layoutDirection() == QtCore.Qt.RightToLeft:
            self.direction.setAlignment(QtCore.Qt.AlignAbsolute | QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.direction.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        header.addWidget(self.direction, 1)
        self.gear = QtWidgets.QPushButton(text(self.language, 'parameters'))
        self.gear.setCheckable(True)
        self.gear.setToolTip(text(self.language, 'settings'))
        self.gear.setAccessibleName(text(self.language, 'parameters'))
        self.pause_button = QtWidgets.QPushButton(game_mode.game_text(self.language, 'pause'))
        self.pause_button.setToolTip(game_mode.game_text(self.language, 'pause'))
        self.pause_button.setAccessibleName(self.pause_button.toolTip())
        self.stop_button = QtWidgets.QPushButton(game_mode.game_text(self.language, 'stop'))
        self.stop_button.setToolTip(game_mode.game_text(self.language, 'close'))
        self.stop_button.setAccessibleName(self.stop_button.toolTip())
        for button in (self.gear, self.pause_button, self.stop_button):
            button.setFixedHeight(30)
            button.setStyleSheet(button_qss(dark, 'quiet' if button is self.gear else 'secondary', compact=True))
            header.addWidget(button)
        root.addLayout(header)
        self.panel = QtWidgets.QWidget()
        form = QtWidgets.QVBoxLayout(self.panel)
        form.setContentsMargins(0, 2, 0, 0)
        form.setSpacing(8)
        self.output_combo = DropDownCombo()
        self.output_combo.setStyleSheet(compact_combo_style(dark))
        self.output_combo.setAccessibleName(text(self.language, 'output_choice'))
        form.addWidget(self.output_combo)
        fields = QtWidgets.QGridLayout()
        fields.setHorizontalSpacing(10)
        fields.setVerticalSpacing(6)
        self.font_size = NumberStepper(dark=dark)
        self.font_size.setRange(10, 48)
        self.opacity = NumberStepper(dark=dark)
        self.opacity.setRange(0, 100)
        self.opacity.setSuffix('%')
        for column, key, control in ((0, 'font', self.font_size), (1, 'opacity', self.opacity)):
            label = QtWidgets.QLabel(text(self.language, key))
            label.setBuddy(control)
            control.setAccessibleName(text(self.language, key))
            control.setKeyboardTracking(False)
            control.setFixedHeight(28)
            fields.addWidget(label, 0, column)
            fields.addWidget(control, 1, column)
            fields.setColumnStretch(column, 1)
        form.addLayout(fields)
        self.locked = QtWidgets.QCheckBox(text(self.language, 'locked'))
        gestures = QtWidgets.QHBoxLayout()
        gestures.setSpacing(6)
        gestures.addWidget(self.locked, 1)
        self.move_button = QtWidgets.QPushButton(text(self.language, 'move_short'))
        self.resize_button = QtWidgets.QPushButton(text(self.language, 'resize_short'))
        for button, key in ((self.move_button, 'move'), (self.resize_button, 'resize')):
            button.setProperty('keyboardArrowControl', True)
            button.setToolTip(text(self.language, key))
            button.setAccessibleName(button.toolTip())
            button.setFixedHeight(28)
            button.setStyleSheet(button_qss(dark, compact=True))
            button.installEventFilter(self)
            gestures.addWidget(button)
        form.addLayout(gestures)
        template_label = QtWidgets.QLabel(text(self.language, 'session_template'))
        template_label.setStyleSheet('font-size:12px;')
        form.addWidget(template_label)
        templates = QtWidgets.QHBoxLayout()
        templates.setSpacing(6)
        self.template_name = DropDownCombo()
        self.template_name.setStyleSheet(compact_combo_style(dark))
        self.template_name.setEditable(True)
        self.template_name.setToolTip(text(self.language, 'templates'))
        self.template_name.setAccessibleName(text(self.language, 'templates'))
        self.template_name.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        self.template_name.lineEdit().setMaxLength(80)
        self.template_name.lineEdit().setPlaceholderText(text(self.language, 'templates'))
        self.template_name.setMinimumWidth(0)
        self.template_name.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        self.template_name.setFixedHeight(30)
        templates.addWidget(self.template_name, 1)
        self.save_button = QtWidgets.QPushButton(text(self.language, 'save_short'))
        self.save_button.setToolTip(text(self.language, 'save'))
        self.save_button.setAccessibleName(text(self.language, 'save'))
        self.save_button.setStyleSheet(button_qss(dark, 'primary', compact=True))
        self.save_button.setFixedHeight(30)
        templates.addWidget(self.save_button)
        self.delete_button = ScaledIconToolButton()
        self.delete_button.setText('×')
        self.delete_button.setToolTip(text(self.language, 'delete'))
        self.delete_button.setAccessibleName(text(self.language, 'delete'))
        self.delete_button.setStyleSheet(button_qss(dark, 'quiet', 'QToolButton', icon=True))
        self.delete_button.setFixedSize(30, 30)
        templates.addWidget(self.delete_button)
        form.addLayout(templates)
        self.notice = QtWidgets.QLabel()
        self.notice.setWordWrap(True)
        self.notice.hide()
        form.addWidget(self.notice)
        root.addWidget(self.panel)
        self.panel.hide()
        self.error_label = QtWidgets.QLabel()
        self.error_label.setTextFormat(QtCore.Qt.PlainText)
        self.error_label.hide()
        root.addWidget(self.error_label)
        self.gear.toggled.connect(self._toggle_panel)
        self.pause_button.clicked.connect(self._toggle_pause)
        self.stop_button.clicked.connect(game_mode.stop_game_mode)
        self.output_combo.currentIndexChanged.connect(self._select_output)
        self.font_size.valueChanged.connect(lambda value: self.overlay.change_style(font_size=value))
        self.opacity.valueChanged.connect(lambda value: self.overlay.change_style(opacity=value))
        self.locked.toggled.connect(self._lock_changed)
        self.template_name.lineEdit().returnPressed.connect(self._save)
        self.template_name.editTextChanged.connect(self._update_template_actions)
        self.save_button.clicked.connect(self._save)
        self.delete_button.clicked.connect(self._delete_template)
        self._refresh_templates(template_name)
        self._refresh_outputs()
        from styled_dialogs import install_accent_controls
        install_accent_controls(self, dark=dark)
        from ui_scaling import desktop_control_scale
        from window_appearance import scale_native_controls
        screen = QtWidgets.QApplication.screenAt(self.overlay.output_rect.center()) or QtWidgets.QApplication.primaryScreen()
        available = screen.availableGeometry()
        self.ui_factor = min(desktop_control_scale(screen), available.width()/430, available.height()/360)
        scale_native_controls(self, self.ui_factor)
        # The compact combo stylesheet resets the minimum to its two borders
        # when polished. Size this row like the steppers after applying it.
        self.output_combo.setFixedHeight(round(28 * self.ui_factor))
        for overlay in self.overlays:
            overlay.controls = self
        self._resize_panel()
        self._capture_excluded = False
        self.set_toolbar_visible(self.overlay.config.get('game_show_toolbar', True))

    def set_toolbar_visible(self, visible):
        self._toolbar_requested = bool(visible)
        if self._unmapped_for_capture:
            return
        if self._toolbar_requested:
            game_mode._show_dynamic_window(self, raise_window=False)
            self._capture_excluded = game_mode._exclude_from_windows_capture(self)
        else:
            self.hide()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtGui.QPen(QtGui.QColor('#584963' if self._dark else '#bcaacb'), 1))
        painter.setBrush(QtGui.QColor('#121212' if self._dark else '#f0edf3'))
        radius = 8*self.ui_factor
        painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), radius, radius)

    def _toggle_panel(self, visible):
        self.panel.setVisible(visible)
        self._resize_panel()

    def _resize_panel(self):
        if not hasattr(self, 'ui_factor'):
            return
        self.ensurePolished()
        screen = self.screen() if self._placed else QtWidgets.QApplication.screenAt(self.overlay.output_rect.center())
        screen = screen or QtWidgets.QApplication.primaryScreen()
        self.setFixedWidth(min(round(430*self.ui_factor), screen.availableGeometry().width()))
        self.layout().activate()
        height = max(self.layout().totalHeightForWidth(self.width()), self.layout().totalMinimumSize().height())
        self.setFixedHeight(height)
        set_surface_region(self, rounded_region(self.rect(), 8*self.ui_factor), windows=platform_support.IS_WINDOWS)
        self.place()

    def place(self):
        if not hasattr(self, 'ui_factor'):
            return
        screen = self.screen() if self._placed else QtWidgets.QApplication.screenAt(self.overlay.output_rect.center())
        screen = screen or QtWidgets.QApplication.primaryScreen()
        bounds = screen.availableGeometry()
        point = self.pos() if self._placed else QtCore.QPoint(bounds.center().x()-self.width()//2, bounds.top()+12)
        self.move(max(bounds.left(), min(point.x(), bounds.right()-self.width()+1)),
                  max(bounds.top(), min(point.y(), bounds.bottom()-self.height()+1)))
        self._placed = True

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton and event.pos().y() < self.gear.geometry().bottom()+8:
            self._drag_offset = event.globalPos()-self.pos()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & QtCore.Qt.LeftButton:
            self.move(event.globalPos()-self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        self.place()

    def _refresh_outputs(self):
        with QtCore.QSignalBlocker(self.output_combo):
            self.output_combo.clear()
            for index, overlay in enumerate(self.overlays):
                self.output_combo.addItem(text(self.language, 'area_number').format(number=index+1), overlay)
            self.output_combo.setCurrentIndex(self.overlays.index(self.overlay))
        self.output_combo.setVisible(len(self.overlays) > 1)
        self._select_output()

    def _select_output(self, *_):
        self.overlay = self.output_combo.currentData() or self.overlay
        self._cancel_gesture()
        for field, key in ((self.font_size, 'font_size'), (self.opacity, 'opacity')):
            with QtCore.QSignalBlocker(field):
                field.setValue(self.overlay.output_style[key])
        with QtCore.QSignalBlocker(self.locked):
            self.locked.setChecked(self.overlay.output_style['locked'])
        self.move_button.setEnabled(not self.locked.isChecked())
        self.resize_button.setEnabled(not self.locked.isChecked())

    def _toggle_pause(self):
        paused = not all(item.paused for item in self.overlays)
        for item in self.overlays:
            if item.paused != paused:
                item._toggle_pause()
        self.pause_button.setText(game_mode.game_text(self.language, 'resume' if paused else 'pause'))
        self.pause_button.setToolTip(self.pause_button.text())
        self.pause_button.setAccessibleName(self.pause_button.text())
        self._resize_panel()

    def _lock_changed(self, locked):
        self._cancel_gesture()
        self.overlay.change_style(locked=locked)
        self.move_button.setEnabled(not locked)
        self.resize_button.setEnabled(not locked)

    def _cancel_gesture(self):
        if self._gesture is not None:
            button = self._gesture[0]
            self._gesture = None
            button.setDown(False)
            if QtWidgets.QWidget.mouseGrabber() is button:
                button.releaseMouse()

    def eventFilter(self, watched, event):
        if event.type() in (QtCore.QEvent.Hide, QtCore.QEvent.UngrabMouse):
            self._cancel_gesture()
        if watched not in (self.move_button, self.resize_button) or self.overlay.output_style['locked']:
            return super().eventFilter(watched, event)
        if event.type() == QtCore.QEvent.KeyPress and event.key() in (
                QtCore.Qt.Key_Left, QtCore.Qt.Key_Right, QtCore.Qt.Key_Up, QtCore.Qt.Key_Down):
            from keyboard_navigation import edit_area
            rect = self.overlay.output_rect
            screen = QtWidgets.QApplication.screenAt(rect.center())
            if screen is None:
                event.accept()
                return True
            modifiers = event.modifiers() | (QtCore.Qt.ShiftModifier if watched is self.resize_button else QtCore.Qt.NoModifier)
            self.overlay.set_output_geometry(edit_area(rect, screen.geometry(), event.key(), modifiers, minimum=(60, 24)))
            event.accept()
            return True
        if event.type() == QtCore.QEvent.MouseButtonPress and event.button() == QtCore.Qt.LeftButton:
            self._gesture = (watched, event.globalPos(), QtCore.QRect(self.overlay.output_rect))
            watched.setDown(True)
            watched.grabMouse()
            return True
        if self._gesture and event.type() in (QtCore.QEvent.MouseMove, QtCore.QEvent.MouseButtonRelease):
            button, origin, rect = self._gesture
            delta = event.globalPos()-origin
            rect = QtCore.QRect(rect)
            if button is self.move_button:
                rect.translate(delta)
            else:
                rect.setSize(rect.size()+QtCore.QSize(delta.x(), delta.y()))
            self.overlay.set_output_geometry(rect)
            if event.type() == QtCore.QEvent.MouseButtonRelease:
                self._cancel_gesture()
            return True
        return super().eventFilter(watched, event)

    def set_error(self, message, overlay=None):
        if self._closing:
            return
        overlay = overlay or self.overlay
        if not message and not self._errors and self.error_label.isHidden():
            return
        if message:
            self._errors[overlay] = message
        else:
            self._errors.pop(overlay, None)
        errors = [text(self.language, 'area_number').format(number=index+1)+': '+self._errors[item]
                  for index, item in enumerate(self.overlays) if item in self._errors]
        message = errors[0] if errors else ''
        # Provider diagnostics can be arbitrarily long. Keep the session bar
        # on-screen, with the complete message available on hover.
        available = self.contentsRect().marginsRemoved(self.layout().contentsMargins()).width()
        compact = self.error_label.fontMetrics().elidedText(
            ' '.join(message.split()), QtCore.Qt.ElideRight, max(1, available - 1))
        tip = '<qt>' + html.escape(message).replace('\n', '<br>') + '</qt>' if '<' in message else message
        if self.error_label.text() != compact or self.error_label.toolTip() != tip:
            self.error_label.setText(compact)
            self.error_label.setToolTip(tip)
            self.error_label.setVisible(bool(message))
            self._resize_panel()

    def _refresh_templates(self, selected=''):
        try:
            names = [item['name'] for item in TemplateStore().load()]
        except Exception:
            names = []
        with QtCore.QSignalBlocker(self.template_name):
            self.template_name.clear()
            self.template_name.addItems(names)
            self.template_name.setCurrentIndex(-1)
            self.template_name.setEditText(selected)
        self._template_names = names
        self._update_template_actions()

    def _update_template_actions(self, *_):
        name = self.template_name.currentText().strip()
        self.save_button.setEnabled(bool(name))
        self.delete_button.setEnabled(name in getattr(self, '_template_names', ()))

    def _save(self):
        name = self.template_name.currentText().strip()
        if not name:
            self.notice.setText(text(self.language, 'name_required'))
        else:
            try:
                TemplateStore().save(make_template(name, [item.region for item in self.overlays],
                    [item.output_rect for item in self.overlays], [item.output_style for item in self.overlays],
                    self.overlay.source_language, self.overlay.target_language))
                self.notice.setText(text(self.language, 'saved'))
                self._refresh_templates(name)
                from ocr import get_cached_ocr_config, _write_ocr_config_updates
                if get_cached_ocr_config().get('game_remember_template') is True:
                    if not _write_ocr_config_updates({'game_last_template': name}):
                        from capture_regions import text as region_text
                        self.notice.setText(region_text(self.language, 'save_error'))
            except Exception:
                logging.getLogger('clickntranslate.game').exception('Unable to save output layout')
                self.notice.setText(text(self.language, 'save_error'))
        self.notice.show()
        self._resize_panel()

    def _delete_template(self):
        name = self.template_name.currentText().strip()
        if name not in self._template_names:
            return
        from ocr import get_cached_ocr_config, _write_ocr_config_updates
        cleared = False
        try:
            if get_cached_ocr_config().get('game_last_template') == name:
                if not _write_ocr_config_updates({'game_last_template': ''}):
                    raise OSError('Could not clear the selected template preference')
                cleared = True
            TemplateStore().delete(name)
        except Exception:
            logger = logging.getLogger('clickntranslate.game')
            logger.exception('Unable to delete output layout')
            if cleared and not get_cached_ocr_config().get('game_last_template'):
                if not _write_ocr_config_updates({'game_last_template': name}):
                    logger.error('Unable to restore the selected template preference')
            self.notice.setText(text(self.language, 'delete_template_error'))
            self.notice.show()
        else:
            self._refresh_templates()
            self.notice.hide()
        self._resize_panel()

    def detach(self, overlay):
        overlay.controls = None
        self._errors.pop(overlay, None)
        if overlay in self.overlays:
            self.overlays.remove(overlay)
        if not self.overlays:
            self._closing = True
            self.close()
        else:
            if self.overlay is overlay:
                self.overlay = self.overlays[0]
            self._refresh_outputs()
            self.set_error('', overlay)
            self._resize_panel()

    def closeEvent(self, event):
        self._cancel_gesture()
        if not self._closing:
            self._closing = True
            for overlay in self.overlays:
                overlay.controls = None
            game_mode.stop_game_mode()
        event.accept()
