"""A multi-line label starts beside its indicator, in either reading direction."""
from pathlib import Path
import sys

import pytest
from PyQt5 import QtCore, QtWidgets

from styled_dialogs import AccentControlStyle
from test_desktop_ux import app


@pytest.mark.parametrize('dark', [True, False])
@pytest.mark.parametrize('rtl', [False, True])
@pytest.mark.parametrize('lines', [1, 2, 3])
def test_indicator_aligns_with_first_line_without_changing_single_line_rows(app, dark, rtl, lines):
    style = AccentControlStyle(dark)
    captions = (['التحقق من التحديثات', 'عند تشغيل التطبيق', 'تلقائيًا']
                if rtl else ['Проверять обновления', 'при запуске приложения', 'автоматически'])
    checkbox = QtWidgets.QCheckBox(captions[0])
    checkbox.setStyle(style)
    checkbox.setLayoutDirection(QtCore.Qt.RightToLeft if rtl else QtCore.Qt.LeftToRight)
    font = checkbox.font()
    font.setPixelSize(16)
    checkbox.setFont(font)
    checkbox.setChecked(True)

    def indicator_rect():
        option = QtWidgets.QStyleOptionButton()
        checkbox.initStyleOption(option)
        return checkbox.style().subElementRect(QtWidgets.QStyle.SE_CheckBoxIndicator, option, checkbox)

    checkbox.resize(340, checkbox.sizeHint().height() + 2)
    single_line_indicator = indicator_rect()
    single_option = QtWidgets.QStyleOptionButton()
    checkbox.initStyleOption(single_option)
    assert single_line_indicator == style.baseStyle().subElementRect(
        QtWidgets.QStyle.SE_CheckBoxIndicator, single_option, checkbox)
    checkbox.setText('\n'.join(captions[:lines]))
    # Use the natural shaped-text height; lineSpacing() reports the primary
    # font, not the Arabic fallback actually used to render the caption.
    checkbox.resize(340, checkbox.sizeHint().height() + 2)
    checkbox.show()
    app.processEvents()
    try:
        indicator = indicator_rect()
        assert abs(indicator.center().y() - single_line_indicator.center().y()) <= 2, (
            lines, rtl, indicator, single_line_indicator)
        assert indicator.x() == single_line_indicator.x()
        assert checkbox.rect().contains(indicator)
        image = checkbox.grab()
        if lines == 2:
            image.save(str(Path(sys.argv[0]).parent / f'multiline-check-{rtl}-{dark}.png'))
    finally:
        checkbox.close()
        checkbox.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
