"""Exercise the application mouse gesture on a disposable Xvfb or headless Sway desktop."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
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
        self.setMouseTracking(True)
        self.contexts = self.actions = 0
        self.context_events = []
        self.pointer_events = []

    def mouseMoveEvent(self, event):
        self.pointer_events.append(('move', event.x(), event.y()))

    def mousePressEvent(self, event):
        self.pointer_events.append(('down', int(event.button())))
        event.accept()

    def mouseReleaseEvent(self, event):
        self.pointer_events.append(('up', int(event.button())))
        event.accept()

    def contextMenuEvent(self, event):
        self.contexts += 1
        self.context_events.append({'native': event.spontaneous(), 'point': [event.x(), event.y()]})
        event.accept()

    def open_text_translation(self):
        self.actions += 1


def exercise(folder):
    app = QtWidgets.QApplication([])
    backend = app.platformName()
    pointer = None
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
        from vncdotool import api

        runtime = Path(os.environ['XDG_RUNTIME_DIR'])
        if runtime.parent != Path('/tmp') or not runtime.name.startswith('cnt-wayland-qa.'):
            raise RuntimeError('Expected the private test compositor')
        socket, = runtime.glob('sway-ipc*.sock')
        subprocess.run(['swaymsg', '-s', str(socket), 'focus output HEADLESS-1'], check=True, timeout=5)
        input_socket = runtime / 'radial-input.sock'
        if not input_socket.is_socket():
            raise RuntimeError('Expected the private virtual pointer socket')
        # A headless seat has no pointer or keyboard until this client connects.
        pointer = api.connect(str(input_socket), timeout=5)

        def move(xpos, ypos):
            pointer.mouseMove(xpos, ypos)

        def button(number, down):
            if down:
                pointer.mouseDown(number)
            else:
                pointer.mouseUp(number)

        def escape():
            pointer.keyPress('esc')

        def screenshot(path):
            subprocess.run(['grim', '-o', 'HEADLESS-1', str(path)], check=True, timeout=5)

    else:
        raise RuntimeError('Run in the disposable Xvfb or headless Sway desktop')

    folder.mkdir(parents=True, exist_ok=True)
    owner = Source()
    controller = RadialMenuController(owner)
    report = {'backend': backend, 'steps': [], 'passed': False}

    def expect(name, condition, timeout=4):
        until = time.monotonic() + timeout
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
        # Binding a newly announced Wayland seat requires a client round trip.
        move(300, 205)
        QtTest.QTest.qWait(350)
        move(320, 220)
        expect('native_pointer_received', lambda: any(e[0] == 'move' for e in owner.pointer_events))
        controller.configure(True)
        expect('local_gesture_available', lambda: controller.reason == 'app-only')
        button(3, True)
        QtTest.QTest.qWait(100)
        button(3, False)
        expect('ordinary_context_click_delivered_once', lambda: owner.contexts == 1 and not opened())
        QtTest.QTest.qWait(app.doubleClickInterval() + 30)
        assert owner.contexts == 1, 'One right click delivered multiple context menus'

        chord()
        assert QtTest.QTest.qWaitForWindowExposed(controller.wheel.window())
        def wheel_painted():
            path = folder / 'gesture.png'
            screenshot(path)
            frame = QtGui.QImage(str(path))
            # A software cursor is also visible in a compositor screenshot.
            # Sample the interior on all sides of it.
            return (not frame.isNull() and all(frame.pixelColor(320 + dx, 220 + dy).name() != '#38536a'
                    for dx in (-20, 20) for dy in (-20, 20)))
        expect('wheel_painted_at_pointer', wheel_painted)
        frame = QtGui.QImage(str(folder / 'gesture.png'))
        corner = controller.wheel.width() // 2 - 8
        for dx in (-corner, corner):
            for dy in (-corner, corner):
                assert frame.pixelColor(320 + dx, 220 + dy).name() == '#38536a', 'Opaque square around the wheel'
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
        if pointer is not None:
            controller.configure(False)
            owner.showNormal()  # This process is the other application's ordinary window.
            QtTest.QTest.qWait(120)
            wayland_shortcut(folder, runtime, socket, pointer, expect, report)
        report['passed'] = True
    except Exception as exc:
        report['error'] = str(exc)
        if controller.wheel is not None:
            report['wheel'] = {'visible': opened(), 'geometry': controller.wheel.geometry().getRect()}
        report['held_buttons'] = sorted(controller.monitor.held) if controller.monitor is not None else []
        screenshot(folder / 'failure.png')
        raise
    finally:
        button(1, False)
        button(3, False)
        report.update(context_clicks=owner.contexts, context_events=owner.context_events,
                      pointer_events=owner.pointer_events, actions=owner.actions)
        if pointer is not None:
            response = subprocess.run(['swaymsg', '-s', str(socket), '-r', '-t', 'get_seats'],
                                      capture_output=True, text=True, timeout=5)
            report['seats'] = json.loads(response.stdout)
        (folder / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        if pointer is not None:
            pointer.disconnect()
            api.shutdown()
        controller.dispose()
        owner.close()


def wayland_shortcut(folder, runtime, socket, pointer, expect, report):
    from PIL import Image
    from qa_linux_shadow_launch import socket_owner, stop_helper
    import single_instance

    def sway(*command):
        result = subprocess.run(['swaymsg', '-s', str(socket), '-r', *command], capture_output=True,
                                text=True, check=True, timeout=5)
        return json.loads(result.stdout)

    def windows():
        remaining = [sway('-t', 'get_tree')]
        result = []
        while remaining:
            node = remaining.pop()
            if node.get('pid'):
                result.append({k: node.get(k) for k in ('pid', 'name', 'focused', 'rect')})
            remaining.extend(node.get('nodes', []) + node.get('floating_nodes', []))
        return result

    def wheel_frame():
        for output in ('HEADLESS-1', 'HEADLESS-2'):
            path = folder / f'shortcut-{output}.png'
            subprocess.run(['grim', '-o', output, str(path)], check=True, timeout=5)
            with Image.open(path) as frame:
                image = frame.convert('RGB')
            pixels = image.load()
            # Match the centre and ring in all four directions. The normal
            # main window and translator use the same palette as the menu.
            for y in range(72, image.height - 72, 8):
                for x in range(72, image.width - 72, 8):
                    if all(pixels[x + dx, y + dy] == (48, 39, 55)
                           for dx, dy in ((-16, -16), (16, -16), (-16, 16), (16, 16))) and all(
                            pixels[x + dx, y + dy] == (33, 29, 40)
                            for dx, dy in ((-68, -14), (68, 14), (14, -68), (-14, 68))):
                        return path
        return None

    with tempfile.TemporaryDirectory(prefix='shortcut-', dir=runtime) as temp:
        installation = Path(temp)
        shutil.copytree(Path(__file__).resolve().parents[1] / 'src', installation / 'src',
                        ignore=shutil.ignore_patterns('__pycache__'))
        data = installation / 'data'
        data.mkdir()
        (data / 'config.json').write_text(json.dumps({
            'interface_language': 'en', 'theme': 'Темная', 'ui_scale_percent': 100, 'start_minimized': True,
            'radial_menu_enabled': False, 'radial_menu_seconds': 30, 'radial_menu_actions': ['text'],
            'show_update_info': False, 'update_check_on_launch': False, 'first_run_guide_completed': True,
            'first_run_guide_pending': False, 'last_seen_startup_news_id': 'version-1.8.3-engines',
            'desktop_assistant_enabled': False,
        }), encoding='utf-8')
        command = [sys.executable, str(installation / 'src' / 'main.py'), '--radial-menu']
        sway(f'[pid={os.getpid()}] focus')
        expect('external_application_focused', lambda: any(w['focused'] and w['pid'] == os.getpid() for w in windows()))
        assert not wheel_frame()
        with (folder / 'shortcut-app.log').open('w', encoding='utf-8') as log:
            app = subprocess.Popen(command, cwd=installation, stdout=log, stderr=log)
            try:
                channel = single_instance.socket_path()
                def listening():
                    assert app.poll() is None, f'Application exited with {app.returncode}, see shortcut-app.log'
                    return socket_owner(channel) == app.pid
                expect('cold_shortcut_started_application', listening, 15)
                expect('cold_shortcut_visible', wheel_frame, 10)
                assert not any(w['pid'] == app.pid and w['name'] == "Click'n'Translate" for w in windows()), \
                    'Opening a shortcut covered the source application with the main window'
                shutil.copyfile(wheel_frame(), folder / 'shortcut-cold.png')
                pointer.keyPress('esc')
                expect('cold_shortcut_dismisses', lambda: not wheel_frame())
                sway(f'[pid={os.getpid()}] focus')
                expect('other_window_focused_before_reopen', lambda: any(w['focused'] and w['pid'] == os.getpid() for w in windows()))
                subprocess.run(command, cwd=installation, stdout=log, stderr=log, check=True, timeout=12)
                assert socket_owner(channel) == app.pid, 'Shortcut replaced the running application'
                expect('running_shortcut_visible', wheel_frame)
                pointer.keyPress('right')
                pointer.keyPress('enter')
                # Qt may append the application display name to a top-level
                # Wayland title. Only the focused translator in this process counts.
                translator_titles = ('Translator', "Translator — Click'n'Translate")
                expect('keyboard_selection_opens_translator', lambda: any(w['pid'] == app.pid and w['focused']
                       and w['name'] in translator_titles for w in windows()))
            finally:
                report['shortcut_windows'] = windows()
                stop_helper(app)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    exercise(parser.parse_args().output)
