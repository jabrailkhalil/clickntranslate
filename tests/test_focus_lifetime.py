"""A modal/overlay owner can disappear while focus styling is dispatched."""
import pytest
from PyQt5 import QtCore, QtGui, QtWidgets, sip
from button_styles import _install_keyboard_focus_tracking


@pytest.mark.parametrize('which', ['_keyboard_navigation', '_button_focus_filter'])
def test_deleted_button_consumes_focus_event(which):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    _install_keyboard_focus_tracking()
    handler = getattr(app, which)

    class ClosingButton(QtWidgets.QPushButton):
        def setProperty(self, key, value):
            changed = super().setProperty(key, value)
            if key == 'keyboardFocus' and not value:
                sip.delete(self)
            return changed

    button = ClosingButton()
    button.setProperty('keyboardFocus', True)
    e = QtGui.QFocusEvent(QtCore.QEvent.FocusOut, QtCore.Qt.OtherFocusReason)
    assert handler.eventFilter(button, e) is True
    assert sip.isdeleted(button)
