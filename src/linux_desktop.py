"""Freedesktop integration: desktop entries, icons and autostart.

Windows uses a Startup-folder shortcut (or an MSIX StartupTask); Linux uses a
`.desktop` file in `~/.config/autostart`. The same file format also puts the app
in the application menu, and its desktop actions give the tray-less desktops a
right-click menu for the capture commands.
"""

import configparser
import io
import logging
import os
import shutil
import sys

import platform_support
from atomic_storage import write_text


APP_NAME = "Click'n'Translate"
ICON_NAME = "clickntranslate"
COMMENT = "Recognize text on screen and translate it"
LEGACY_DESKTOP_ENTRY_NAME = "clickntranslate.desktop"

#: Right-click actions on the launcher icon, mirroring the Windows hotkeys.
DESKTOP_ACTIONS = (
    ("Toggle", "Show or hide Click'n'Translate", "toggle"),
    ("Capture", "Capture text", "ocr"),
    ("Copy", "Copy text from screen", "copy"),
    ("Translate", "Translate text on screen", "translate"),
    ("Fullscreen", "Translate the whole screen", "fullscreen"),
    # Keep the desktop-action id stable for existing launchers; only its
    # user-visible name changed from Gaming to Dynamic translation.
    ("Game", "Start dynamic translation", "game"),
    ("RadialMenu", "Open radial menu", "radial-menu"),
    ("RepeatArea", "Translate the same area again", "repeat-area"),
)


def autostart_path():
    return os.path.join(platform_support.autostart_dir(), platform_support.DESKTOP_ENTRY_NAME)


def application_entry_path():
    return os.path.join(platform_support.applications_dir(), platform_support.DESKTOP_ENTRY_NAME)


def _legacy_entry_path(directory):
    return os.path.join(directory, LEGACY_DESKTOP_ENTRY_NAME)


def _remove_file(path):
    try:
        if os.path.isfile(path) or os.path.islink(path):
            os.unlink(path)
    except OSError:
        return False
    return not os.path.exists(path)


def _escape(value):
    """Escape a value for a desktop entry key."""
    return (str(value or "").replace("\\", "\\\\")
            .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))


def _exec_value(executable, argument=""):
    """Apply Exec argument quoting, field-code escaping, then key-file escaping."""
    arguments = [os.fspath(executable)]
    if not getattr(sys, 'frozen', False) and os.path.splitext(arguments[0])[1].lower() in ('.py', '.pyw'):
        arguments.insert(0, sys.executable)
    if '=' in arguments[0]:
        # '=' is not allowed in the executable token. The shell program is
        # constant; the executable remains a positional argument, never code.
        arguments[:0] = ['/bin/sh', '-c', 'exec "$@"', 'clickntranslate-launch']
    elif '%' in arguments[0]:
        # GLib checks the executable before expanding %%.
        arguments[:0] = ['env', '--']
    command = ' '.join(_escape(platform_support.quote_command_argument(value).replace('%', '%%'))
                       for value in arguments)
    return f"{command} {argument}".strip()


def desktop_entry_text(executable, autostart=False, include_actions=True):
    """Contents of a .desktop file pointing at `executable`."""
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={APP_NAME}",
        "GenericName=Text translator",
        f"Comment={COMMENT}",
        f"Exec={_exec_value(executable, '--autostart' if autostart else '')}",
        f"Icon={ICON_NAME}",
        "Terminal=false",
        # Keep one freedesktop main category.  Multiple main categories make
        # some menus show the application twice, and Translation is specified
        # as a development subcategory rather than a general-language tool.
        "Categories=Utility;Qt;",
        "Keywords=translation;translator;OCR;screen;capture;text;",
        "StartupNotify=false",
        "StartupWMClass=ClicknTranslate",
    ]
    if autostart:
        # Honoured by GNOME; other desktops simply ignore it.
        lines.append("X-GNOME-Autostart-enabled=true")
    if include_actions:
        lines.append("Actions=" + ";".join(name for name, _label, _action in DESKTOP_ACTIONS) + ";")
        for name, label, action in DESKTOP_ACTIONS:
            lines.extend(
                [
                    "",
                    f"[Desktop Action {name}]",
                    f"Name={label}",
                    f"Exec={_exec_value(executable, '--' + action)}",
                ]
            )
    return "\n".join(lines) + "\n"


def _write_entry(path, text):
    write_text(path, text)
    os.chmod(path, 0o755)
    return path


def set_autostart(enabled, executable):
    """Create or remove the autostart entry. Returns the resulting state."""
    path = autostart_path()
    if not enabled:
        _remove_file(path)
        _remove_file(_legacy_entry_path(platform_support.autostart_dir()))
        return autostart_enabled()
    try:
        _write_entry(path, desktop_entry_text(executable, autostart=True, include_actions=False))
        _remove_file(_legacy_entry_path(platform_support.autostart_dir()))
    except OSError:
        return False
    return True


def _autostart_entries():
    for path in _autostart_paths():
        try:
            entry = configparser.ConfigParser(interpolation=None, strict=False)
            entry.optionxform = str
            with open(path, encoding='utf-8') as stream:
                entry.read_file(stream)
            if (entry.has_section('Desktop Entry')
                    and not entry.getboolean('Desktop Entry', 'Hidden', fallback=False)
                    and entry.getboolean('Desktop Entry', 'X-GNOME-Autostart-enabled', fallback=True)):
                yield path, entry
        except (OSError, ValueError, configparser.Error):
            continue


def _autostart_paths():
    return autostart_path(), _legacy_entry_path(platform_support.autostart_dir())


def autostart_enabled():
    return next(_autostart_entries(), None) is not None


def repair_autostart(executable, restore_missing=False):
    """Follow a moved AppImage without overriding a desktop's disabled entry."""
    if not any(os.path.lexists(path) for path in _autostart_paths()):
        return set_autostart(True, executable) if restore_missing else False
    command = _exec_value(executable, '--autostart')
    for path, entry in _autostart_entries():
        if entry.get('Desktop Entry', 'Exec', fallback='') == command:
            continue
        entry.set('Desktop Entry', 'Exec', command)
        content = io.StringIO()
        entry.write(content, space_around_delimiters=False)
        try:
            _write_entry(path, content.getvalue())
        except OSError:
            logging.exception('Could not update Linux autostart executable in %s', path)
    return autostart_enabled()


def install_desktop_entry(executable, icon_source=""):
    """Add the app to the application menu. Returns the entry path."""
    path = _write_entry(application_entry_path(), desktop_entry_text(executable))
    _remove_file(_legacy_entry_path(platform_support.applications_dir()))
    if icon_source and os.path.isfile(icon_source):
        install_icon(icon_source)
    return path


def install_icon(icon_source, size="256x256"):
    """Put an icon into the hicolor theme so the launcher can show it.

    The repository ships a Windows .ico; icon themes need a PNG, so one is
    converted on the way in.
    """
    target_dir = platform_support.icons_dir(size)
    os.makedirs(target_dir, exist_ok=True)
    target = os.path.join(target_dir, f"{ICON_NAME}.png")

    if os.path.splitext(icon_source)[1].lower() == ".png":
        shutil.copyfile(icon_source, target)
        return target

    from PIL import Image

    with Image.open(icon_source) as image:
        # An .ico holds several sizes; take the largest one.
        if getattr(image, "n_frames", 1) > 1:
            best, best_area = image, 0
            for index in range(image.n_frames):
                image.seek(index)
                area = image.width * image.height
                if area > best_area:
                    best, best_area = image.copy(), area
            image = best
        pixels = int(size.split("x")[0])
        image.convert("RGBA").resize((pixels, pixels), Image.LANCZOS).save(target, "PNG")
    return target


def remove_desktop_entry():
    for path in (
        application_entry_path(),
        autostart_path(),
        _legacy_entry_path(platform_support.applications_dir()),
        _legacy_entry_path(platform_support.autostart_dir()),
    ):
        _remove_file(path)
