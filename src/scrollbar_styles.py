"""One slim scrollbar style for every window and popup in the application."""

from functools import lru_cache

from PyQt5 import QtCore, QtWidgets

from theme_presets import LEGACY_MAIN_THEMES, PRESET_ORDER, custom_classic_palette, is_dark_theme


SCROLLBAR_WIDTH = 6


_PALETTES = tuple(key for key in PRESET_ORDER if key not in LEGACY_MAIN_THEMES)


@lru_cache(maxsize=1)
def scrollbar_stylesheet():
    # Keep this application rule independent of the theme and UI text scale.
    # Replacing QApplication's stylesheet on a theme change repolishes every
    # rich-text document; only the scrollbar theme properties need to change instead.
    colors = []
    for key in _PALETTES:
        palette = custom_classic_palette(is_dark_theme(key), key)
        selector = f'QScrollBar[_cntScrollPalette="{key}"]::handle'
        colors.append(f"""
        {selector} {{ background: {palette['scroll']}; }}
        {selector}:hover, {selector}:pressed {{ background: {palette['accent_text']}; }}
        """)
    return '''
        /* clickntranslate-scrollbars */
        QScrollBar:vertical {
            background: transparent; border: none; width: 6px; margin: 2px 0;
        }
        QScrollBar:horizontal {
            background: transparent; border: none; height: 6px; margin: 0 2px;
        }
        QScrollBar::handle {
            background: #b7a5ca; border: none; border-radius: 3px;
        }
        QScrollBar::handle:vertical { min-height: 24px; }
        QScrollBar::handle:horizontal { min-width: 24px; }
        QScrollBar::handle:hover, QScrollBar::handle:pressed {
            background: #7a5fa1;
        }
        QScrollBar[_cntScrollDark="true"]::handle { background: #66527e; }
        QScrollBar[_cntScrollDark="true"]::handle:hover,
        QScrollBar[_cntScrollDark="true"]::handle:pressed { background: #aa91c9; }
        QScrollBar::add-line, QScrollBar::sub-line {
            width: 0; height: 0; border: none; background: transparent;
        }
        QScrollBar::add-page, QScrollBar::sub-page {
            background: transparent;
        }
        QScrollBar::up-arrow, QScrollBar::down-arrow,
        QScrollBar::left-arrow, QScrollBar::right-arrow {
            width: 0; height: 0; background: transparent; border: none;
        }
        QAbstractScrollArea::corner { background: transparent; border: none; }
    ''' + ''.join(colors) + '''
        /* end-clickntranslate-scrollbars */
    '''


class _ScrollbarTheme(QtCore.QObject):
    def __init__(self, app, resolve_theme):
        super().__init__(app)
        self.app = app
        self.resolve_theme = resolve_theme
        self._applying = False

    def apply(self, bar, *, polishing=False):
        if self._applying:
            return
        self._applying = True
        try:
            theme = self.resolve_theme(bar)
            dark = is_dark_theme(theme)
            palette = theme if theme in _PALETTES else ''
            if bar.property('_cntScrollDark') != dark or bar.property('_cntScrollPalette') != palette:
                bar.setProperty('_cntScrollDark', dark)
                bar.setProperty('_cntScrollPalette', palette)
                if not polishing:
                    bar.style().unpolish(bar)
                    bar.style().polish(bar)
                    bar.update()
        finally:
            self._applying = False

    def refresh(self):
        for widget in self.app.allWidgets():
            if isinstance(widget, QtWidgets.QScrollBar):
                self.apply(widget)

    def eventFilter(self, watched, event):
        kind = event.type()
        if isinstance(watched, QtWidgets.QScrollBar) and kind in (
            QtCore.QEvent.Polish, QtCore.QEvent.Show, QtCore.QEvent.StyleChange,
            QtCore.QEvent.ParentChange,
        ):
            self.apply(watched, polishing=kind == QtCore.QEvent.Polish)
        elif (watched is self.app and kind == QtCore.QEvent.DynamicPropertyChange
              and event.propertyName() == b'ui_theme'):
            self.refresh()
        return False


def install_scrollbar_theme(app, resolve_theme):
    """Cover existing scrollbars and those created later, including popups."""
    if not hasattr(app, '_thin_scrollbar_theme'):
        app._thin_scrollbar_theme = _ScrollbarTheme(app, resolve_theme)
        app.installEventFilter(app._thin_scrollbar_theme)
    app._thin_scrollbar_theme.refresh()
