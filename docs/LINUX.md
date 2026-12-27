# Click'n'Translate on Linux

The current release, **1.8.2**, provides an x86_64 **AppImage** and a
**portable tar.gz archive**. Download either from the
[official release page](https://github.com/jabrailkhalil/clickntranslate/releases/latest)
or [translate.clickn.dev](https://translate.clickn.dev/).

Make an AppImage executable before opening it:

```bash
chmod +x Click-n-Translate-1.8.2-linux-x86_64.AppImage
./Click-n-Translate-1.8.2-linux-x86_64.AppImage
```

If FUSE is unavailable, use the portable `.tar.gz` download. Extract the entire
`clickntranslate` directory to a permanent, writable location and run the
`clickntranslate` executable inside it. Point desktop launchers and keyboard
shortcuts at that executable. This keeps the program and its `_internal` files
available across repeated launches. The AppImage runtime's
`--appimage-extract-and-run` mode shares a temporary directory between launches
and can remove it while the first window is still open.

Version 1.8.2 supports in-app updates for
writable AppImage and supported portable installations. To upgrade **1.8.1 or
earlier** for the first time, replace the application manually and keep user data.
See [1.8.2 package checks and limitations](RELEASE_QA_1.8.2.md) and
[the current update flow](UPDATES_1.8.2_DEVELOPMENT.md).

Earlier source audit: [19 September 2026](QA_LINUX_2026_09_19.md) (Russian).
It records the X11/Wayland capture, scaling, launcher, clipboard, OCR and Argos
checks performed at that date, including the service failures observed then.

The Linux build shares its application code with the other desktop editions.
Platform adapters include:

| Module | Responsibility |
| --- | --- |
| `platform_support.py` | Which OS this is, XDG directories, executable suffixes, subprocess flags, which OCR engines exist, whether self-update is possible |
| `single_instance.py` | The command socket that replaces global hotkeys |
| `linux_capture.py` | Screen capture through the desktop portal or a compositor helper |
| `linux_desktop.py` | `.desktop` entries, launcher icon, autostart |

## What is different from the Windows build

### Shortcuts are bound in your desktop, not in the app

This build delegates shortcut registration to the desktop's keyboard settings.
It does not register X11 keyboard grabs or use the Wayland GlobalShortcuts
portal. A command starts the app or forwards the action to its running instance.

So the app exposes commands instead:

| Command | Action |
| --- | --- |
| `clickntranslate --ocr` | Capture a region and recognize the text |
| `clickntranslate --copy` | Capture a region and copy the text |
| `clickntranslate --translate` | Capture a region and translate it |
| `clickntranslate --repeat-area` | Translate the last area again, or select an area if no matching region is available |
| `clickntranslate --fullscreen` | Translate the whole screen |
| `clickntranslate --selection` | Translate the current selection |
| `clickntranslate --game` | Dynamically replace text over one or more selected areas (X11) |
| `clickntranslate --radial-menu` | Open the radial menu of translation actions |

Running one of these while the app is already in the tray hands the action to
the running instance over a UNIX socket in `$XDG_RUNTIME_DIR` and exits. If the
app is not running yet, it starts and performs the action once ready.

Bind them like this:

* **GNOME** — Settings → Keyboard → View and Customize Shortcuts → Custom
  Shortcuts → `+`, then enter the command above.
* **KDE Plasma** — System Settings → Shortcuts → Add Command.
* **XFCE** — Settings → Keyboard → Application Shortcuts → Add.

The launcher icon also carries right-click actions for the same commands.

The channel now uses bounded admission, a separate dispatcher and a persistent
owner lock. A successful second launch confirms queue admission, not completed
OCR. Overload or uncertain delivery exits with code 75. See
[command-channel implementation and tests](LINUX_IPC_RELIABILITY.md) (Russian)
for limits, upgrade precautions and verification commands.

### Screen capture

* **X11** — Qt reads the root window directly, exactly as on Windows.
* **Wayland** — a client may not read the screen, so capture goes through
  `org.freedesktop.portal.Screenshot`. The compositor shows its own permission
  prompt the first time. If the portal is unavailable the app falls back to
  `grim`, `gnome-screenshot` or `spectacle`, and if none of those exist it says
  which portal package to install.

Install the portal backend for your desktop if capture fails:
`xdg-desktop-portal-gnome`, `xdg-desktop-portal-kde` or `xdg-desktop-portal-wlr`.

### OCR engines

Windows OCR does not exist here, so the engine list starts at **Tesseract**,
which is the default. Distributions package it, so the app points you at your
package manager rather than downloading an installer:

```bash
sudo apt install tesseract-ocr tesseract-ocr-rus   # Debian/Ubuntu
sudo dnf install tesseract tesseract-langpack-rus  # Fedora
sudo pacman -S tesseract tesseract-data-rus        # Arch
```

RapidOCR is bundled into the `OcrWorker`, so it works on first launch without
installing anything, exactly as on Windows. EasyOCR stays an optional runtime
install because of its torch payload.

Tesseract data is found wherever your distribution keeps it — Debian's
`/usr/share/tesseract-ocr/<version>/tessdata`, `/usr/share/tessdata` on Fedora
and Arch, or whatever the binary itself reports.

**Ubuntu 24.04 / Tesseract:** if Tesseract works in a terminal but fullscreen
OCR reports no text or a `GLIBCXX` error, see
[issue #8](https://github.com/jabrailkhalil/clickntranslate/issues/8).
The AppImage library-path fix was verified in an isolated Ubuntu 24.04.5
X11/Xvfb environment and is planned for the next release; it is not part of
the published 1.8.2 package. RapidOCR is an alternative while awaiting the fix.

### Updates

From 1.8.2, the in-app updater downloads the matching AppImage or portable
tarball, verifies the package, stages it beside the installed application and
restarts into the replacement. Failed startup restores the previous program.
AppImage updates require a writable application file and parent directory.
Portable directory updates require the build-created `.cnt-portable-install`
marker; system/package-manager installations use their original installation
method. An unwritable installation needs manual replacement.

Versions 1.8.1 and earlier do not contain this POSIX updater. Download 1.8.2
and replace them manually first. Settings and downloaded models remain in
their existing data directories. See [update behavior and boundaries](UPDATES_1.8.2_DEVELOPMENT.md).

### The tray

Qt only has a tray where the desktop provides one. GNOME needs the AppIndicator
extension; some window managers have none at all. When there is no tray the app
keeps the window reachable instead of hiding into nothing: minimizing goes to
the taskbar, and closing the window exits rather than leaving an invisible
process behind.

### The clipboard

X11 and Wayland keep clipboard contents inside the process that set them, so
text copied by the capture overlay — which exits as soon as it is done — would
disappear unless a clipboard manager happens to be running. The app therefore
hands the text to `wl-copy` (Wayland) or `xclip`/`xsel` (X11), which keep owning
the selection afterwards. Install one if copying seems to do nothing:

```bash
sudo apt install wl-clipboard   # Wayland
sudo apt install xclip          # X11
```

"Translate selection" needs no key simulation here: the highlighted text is
already in the PRIMARY selection, so the app reads it directly and never touches
your clipboard.

### Local translation and OCR engines

* **Hy-MT** — Linux requires a compatible native runtime installed manually.
  Put a llama.cpp runner (`llama-cli`, `llama-run`,
  `hymt` or `main`) together with the GGUF model in `translators/hymt` and the
  engine works exactly as on Windows.
* **RapidOCR** — bundled into the `OcrWorker`, so it needs nothing installed.
* **EasyOCR** — installed at runtime with pip and then imported by the frozen
  worker, so it needs a `python3` of the same version this build was made with.
  The app looks for the versioned interpreter first (`python3.12` before
  `python3`) and names the package to install if it is missing.

### Display scaling and the launcher icon

Windows gets per-monitor DPI awareness from its exe manifest, which does not
exist here, so the app enables Qt's high-DPI scaling itself. It also registers
its `.desktop` entry on first run — and again whenever the executable moves,
which is what happens when you download a new AppImage — so the launcher, the
dock and the window switcher show the right icon and the right-click capture
actions.

### Where data lives

A tarball extracted into a writable directory stays portable — config, caches and
downloaded models sit next to the binary, exactly as on Windows. An AppImage is a
read-only mount, so it uses `~/.local/share/clickntranslate` instead.

## Building

```bash
tools/setup_linux_env.sh              # creates ~/.venvs/clickntranslate
tools/build_linux_release.sh          # tarball + AppImage in releases/
```

`tools/packaging/ClicknTranslate-linux.spec` builds three executables, mirroring the Windows
layout: the Qt GUI `clickntranslate`, plus `_internal/ArgosWorker` and
`_internal/OcrWorker`. Argos and the neural OCR engines stay out of the Qt
process because their native libraries must not be initialized inside it.

Note that `argostranslate` is installed with `--no-deps`: its dependency tree
pulls in stanza and therefore torch (~2 GB) only for sentence splitting, which
`translater.py` does itself.

## Checking a build

`tools/functional_check.py` drives every feature against the real thing — live
translation providers, the installed Tesseract, the Argos model, the command
socket, the clipboard, the desktop files, and the packaged workers — and prints
a pass/fail matrix:

```bash
python tools/functional_check.py --frozen dist/clickntranslate
python tools/functional_check.py --offline     # skip the live providers
```

Unavailable components are skipped and remain unverified in that run. Consult
the output and the dated QA report for the actual checks performed.

## Behaviour shared with Windows that the port improved

The port introduced the following shared behavior:

* **Tesseract languages are read from `tesseract --list-langs`** instead of only
  scanning directories next to the binary. Distribution packages keep their
  tessdata elsewhere (`/usr/share/tesseract-ocr/4.00/tessdata` on Debian), and
  the directory scan still covers the portable Windows install.
* **A configured engine that does not exist here falls back to the platform
  default.** A `config.json` copied from Windows names the WinRT engine; the app
  now logs that and uses Tesseract instead of failing on a missing engine.
* **A saved OCR language that is not installed no longer leaves the language
  selector empty** — it falls back to the first installed language rather than
  showing "install a language pack" with no way forward.
* **Tesseract data is located properly.** The app only looked beside the
  binary, which is right for the portable Windows install but finds nothing for
  a distribution package — so the default Linux engine refused to run at all.
  It now also scans the standard system locations and, failing that, trusts a
  binary that reports the language itself.

## Earlier packaged verification

The following results describe earlier packaged builds. For current release
coverage use [the 1.8.2 QA report](RELEASE_QA_1.8.2.md). The September audit
linked above retains its original scope and date.

The port is checked in separate layers so a WSL-only success is not mistaken
for a working Linux desktop build.

### WSL2 / Ubuntu 22.04

* the complete unit and integration suites run on Python 3.10 and Windows;
* all live translation providers respond, and packaged Argos translates
  ru→en offline without pulling torch into the build;
* Tesseract recognizes the English and Russian reference images with full text
  similarity;
* packaged RapidOCR recognizes the reference image through `OcrWorker`;
* all seven single-instance commands, including show/hide, are delivered
  through the UNIX socket;
* `wl-copy` keeps clipboard text after the writing process exits;
* desktop entries, launcher actions, icons and autostart can be installed and
  removed;
* the tarball and AppImage build, their checksums match, and the AppImage accepts
  commands from a second launch.

The packaged functional sweep covers the live providers, both installed
Tesseract languages, packaged Argos/RapidOCR, capture selection, clipboard,
desktop integration and every single-instance command.

WSLg itself does not provide a Screenshot portal to arbitrary test shells. That
is an environment limitation, not treated as a successful Wayland test.

### Linux X11 desktop

A 1600×900 Xephyr desktop with openbox is used as an isolated, genuine X11
display. The packaged application was verified to:

* open its main window;
* receive the desktop-bound Ctrl+Alt+O command from a second process;
* capture the real 1600×900 root window and a 400×200 region;
* display the selection overlay over the frozen screenshot rather than an
  opaque black window;
* load optional EasyOCR code in the frozen worker.

### Linux Wayland desktop

A nested Sway/wlroots compositor is run with its own D-Bus session, PipeWire and
`xdg-desktop-portal-wlr`. This is a real Wayland protocol path, not an offscreen
Qt mock. The packaged application was verified to:

* run with Qt's `wayland` platform plugin on a 1280×720 output;
* discover `org.freedesktop.portal.Screenshot`;
* receive a 1280×720 screenshot directly from the portal;
* receive `--show` and `--ocr` from a second process;
* use that portal screenshot as the frozen OCR background and show the overlay.

This run exposed and fixed two portal-only defects: the D-Bus response must use
the exact `uint, QVariantMap` Qt slot signature, and the response listener must
be connected before sending the request because wlroots can answer immediately.

### Ubuntu 24.04 GNOME / Wayland VM

The final AppImage is also tested in a dedicated Hyper-V Ubuntu 24.04 desktop,
using its normal GNOME Wayland session and FUSE mount rather than extraction or
an offscreen Qt backend. The release build was verified to:

* start as a single portable AppImage and keep one application process;
* show, hide and restore through the new `--toggle` command;
* open OCR on the first invocation, switch the installed-language picker from
  Russian to English, capture a real desktop region and recognize
  `Hello world OCR test` exactly with system Tesseract;
* discover both installed `eng` and `rus` data without loading the AppImage's
  older bundled `libstdc++` into the system Tesseract process;
* open the main language selector as a nine-row list with complete rows, the
  application-coloured selection and a thin draggable scrollbar; all remaining
  languages are reachable by dragging it.

GNOME's first-use portal permission UI and AppIndicator availability still
depend on the target distribution's desktop extensions; the application paths
behind them are covered by the GNOME VM and the separate portal tests above.
