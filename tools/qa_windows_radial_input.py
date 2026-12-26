"""Verify the system mouse chord on a disposable GitHub-hosted Windows desktop."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import sys

from PyQt5 import QtCore, QtGui, QtTest, QtWidgets

from qa_windows_selection_target import wait_until
from qa_linux_radial_input import Source, RadialMenuController


def exercise(folder):
    user = ctypes.windll.user32
    app = QtWidgets.QApplication([])
    assert app.platformName() == 'windows'
    owner = Source()
    controller = RadialMenuController(owner)
    availability = []
    controller.availability_changed.connect(availability.append)
    report = {'steps': [], 'sha': os.environ['GITHUB_SHA']}

    def check(name, condition):
        wait_until(condition, name, timeout=5)
        report['steps'].append(name)

    def opened():
        return controller.wheel is not None and controller.wheel.isVisible()

    def chord():
        user.mouse_event(0x0008, 0, 0, 0, 0)  # Right down, then left down.
        QtTest.QTest.qWait(45)
        user.mouse_event(0x0002, 0, 0, 0, 0)
        check('chord opens menu', opened)

    def release():
        user.mouse_event(0x0004, 0, 0, 0, 0)
        user.mouse_event(0x0010, 0, 0, 0, 0)

    def right_click():
        user.mouse_event(0x0008, 0, 0, 0, 0)
        QtTest.QTest.qWait(40)
        user.mouse_event(0x0010, 0, 0, 0, 0)

    try:
        owner.showMaximized()
        owner.raise_()
        owner.activateWindow()
        check('fixture in foreground', lambda: user.GetForegroundWindow() == int(owner.winId()))
        origin = owner.mapToGlobal(owner.rect().center())
        QtGui.QCursor.setPos(origin)
        controller.configure(True)
        check('native observer ready', lambda: availability == [''])
        right_click()
        check('ordinary right-click delivered once', lambda: owner.contexts == 1 and not opened())
        QtTest.QTest.qWait(app.doubleClickInterval() + 40)
        chord()
        check('source keeps focus', lambda: user.GetForegroundWindow() == int(owner.winId()))
        check('wheel is anchored at the pointer', lambda: (controller.wheel.anchor - origin).manhattanLength() <= 2)
        assert owner.screen().grabWindow(0).save(str(folder / 'chord.png'))
        release()
        QtTest.QTest.qWait(100)
        assert opened() and owner.contexts == 1 and owner.actions == 0
        user.keybd_event(0x1B, 0, 0, 0)
        user.keybd_event(0x1B, 0, 2, 0)
        check('Escape closes without running an action', lambda: not opened() and owner.actions == 0)
        chord()
        QtGui.QCursor.setPos(origin - QtCore.QPoint(0, controller.wheel.height() // 3))
        check('drag selects sector', lambda: controller.wheel.hover == 0)
        release()
        check('release runs exactly one action', lambda: not opened() and owner.actions == 1)
        controller.configure(False)
        right_click()
        check('ordinary right-click after disabling', lambda: owner.contexts == 2 and owner.actions == 1)
        report['passed'] = True
    except Exception as exc:
        report.update(passed=False, error=str(exc), native_status=availability, menu_visible=opened())
        owner.screen().grabWindow(0).save(str(folder / 'failure.png'))
        raise
    finally:
        release()
        controller.dispose()
        report.update(actions=owner.actions, context_events=owner.context_events)
        (folder / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        owner.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    options = parser.parse_args()
    if (sys.platform != 'win32' or os.environ.get('GITHUB_ACTIONS') != 'true'
            or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted'):
        parser.error('This test requires a disposable GitHub-hosted Windows desktop')
    options.output_dir.mkdir(parents=True, exist_ok=True)
    exercise(options.output_dir)
