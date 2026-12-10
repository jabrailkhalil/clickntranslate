"""Exercise the application mouse gesture on a disposable Xvfb or headless Sway desktop."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from PyQt5 import QtGui, QtTest, QtWidgets

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from radial_menu import RadialMenuController


class Source(QtWidgets.QWidget):
    current_interface_language = 'en'
    current_theme = 'Темная'
    config = {'radial_menu_enabled': True, 'radial_menu_actions': ['text'], 'radial_menu_seconds': 15}

    def __init__(self):
        super().__init__()
        self.setWindowTitle('ClicknTranslate radial gesture fixture')
        self.setStyleSheet('background: #38536a')
        self.contexts = self.actions = 0
        self.context_events = []

    def contextMenuEvent(self, event):
        self.contexts += 1
        self.context_events.append({'native': event.spontaneous(), 'point': [event.x(), event.y()]})
        event.accept()

    def open_text_translation(self):
        self.actions += 1


def exercise(folder):
    app = QtWidgets.QApplication([])
    backend = app.platformName()
    if backend == 'xcb' and os.environ.get('CNT_QA_PRIVATE_X11') == '1':
        def x(*parts):
            subprocess.run(['xdotool', *map(str, parts)], check=True, timeout=5)

        def move(xpos, ypos):
            x('mousemove', xpos, ypos)

        def button(number, down):
            x('mousedown' if down else 'mouseup', number)

        def escape():
            x('key', 'Escape')

        def screenshot(path):
            assert app.primaryScreen().grabWindow(0).save(str(path))

    elif backend.startswith('wayland') and os.environ.get('WLR_BACKENDS') == 'headless':
        runtime = Path(os.environ['XDG_RUNTIME_DIR'])
        if runtime.parent != Path('/tmp') or not runtime.name.startswith('cnt-wayland-qa.'):
            raise RuntimeError('Expected the private test compositor')
        socket, = runtime.glob('sway-ipc*.sock')

        def sway(*command):
            result = subprocess.run(['swaymsg', '-s', str(socket), '-r', *command],
                                    check=True, capture_output=True, text=True, timeout=5)
            return json.loads(result.stdout)

        assert sway('focus output HEADLESS-1')[0]['success']
        outputs = sway('-t', 'get_outputs')
        left = min(o['rect']['x'] for o in outputs if o['active'])
        top = min(o['rect']['y'] for o in outputs if o['active'])

        def move(xpos, ypos):
            # Sway 1.9 accepts offsets from the top left of *all* outputs.
            assert sway(f'seat seat0 cursor set {xpos - left} {ypos - top}')[0]['success']

        def button(number, down):
            action = 'press' if down else 'release'
            assert sway(f'seat seat0 cursor {action} button{number}')[0]['success']

        def escape():
            subprocess.run(['wtype', '-k', 'Escape'], check=True, timeout=5)

        def screenshot(path):
            subprocess.run(['grim', '-o', 'HEADLESS-1', str(path)], check=True, timeout=5)

    else:
        raise RuntimeError('Run in the disposable Xvfb or headless Sway desktop')

    folder.mkdir(parents=True, exist_ok=True)
    owner = Source()
    controller = RadialMenuController(owner)
    report = {'backend': backend, 'steps': [], 'passed': False}
    if backend.startswith('wayland'):
        report['seats'] = sway('-t', 'get_seats')
        report['outputs'] = [(o['name'], o['rect']) for o in outputs if o['active']]

    def expect(name, condition):
        until = time.monotonic() + 4
        while time.monotonic() < until:
            QtTest.QTest.qWait(20)
            if condition():
                report['steps'].append(name)
                return
        raise AssertionError(name)

    def opened():
        return controller.wheel is not None and controller.wheel.isVisible()

    def chord():
        button(3, True)
        QtTest.QTest.qWait(50)
        button(1, True)
        expect('opens_at_pointer', opened)

    try:
        owner.showFullScreen()
        assert QtTest.QTest.qWaitForWindowExposed(owner)
        if backend == 'xcb':
            x('windowfocus', int(owner.winId()))
        controller.configure(True)
        expect('local_gesture_available', lambda: controller.reason == 'app-only')
        move(320, 220)
        button(3, True)
        button(3, False)
        expect('ordinary_context_click_delivered_once', lambda: owner.contexts == 1 and not opened())
        QtTest.QTest.qWait(app.doubleClickInterval() + 30)
        assert owner.contexts == 1, 'One right click delivered multiple context menus'

        chord()
        assert QtTest.QTest.qWaitForWindowExposed(controller.wheel)
        screenshot(folder / 'gesture.png')
        frame = QtGui.QImage(str(folder / 'gesture.png'))
        assert not frame.isNull()
        assert frame.pixelColor(320, 220).name() != '#38536a', 'Wheel is not painted at the gesture'
        button(1, False)
        button(3, False)
        QtTest.QTest.qWait(120)
        assert opened() and owner.contexts == 1 and owner.actions == 0, 'Releasing in the center opens a second menu or runs an action'
        escape()
        expect('escape_dismisses_without_action', lambda: not opened() and owner.actions == 0)

        chord()
        move(320, 220 - controller.wheel.height() // 3)
        button(1, False)
        button(3, False)
        expect('drag_release_dispatches_once', lambda: owner.actions == 1 and not opened())
        assert owner.contexts == 1
        report['passed'] = True
    except Exception as exc:
        report['error'] = str(exc)
        if controller.wheel is not None:
            report['wheel'] = {'visible': opened(), 'geometry': controller.wheel.geometry().getRect()}
        screenshot(folder / 'failure.png')
        raise
    finally:
        button(1, False)
        button(3, False)
        report.update(context_clicks=owner.contexts, context_events=owner.context_events, actions=owner.actions)
        (folder / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        controller.dispose()
        owner.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    exercise(parser.parse_args().output)
