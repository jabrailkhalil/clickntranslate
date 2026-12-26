# -*- mode: python ; coding: utf-8 -*-
"""Native Mac bundle: Qt GUI and two isolated non-Qt inference helpers."""
import os
import platform
import plistlib
from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

from pathlib import Path as _Path
import sys as _spec_sys
_PROJECT_ROOT = _Path(SPECPATH).resolve().parents[1]
_SOURCE_ROOT = _PROJECT_ROOT / 'src'
_spec_sys.path[:0] = [str(_PROJECT_ROOT), str(_SOURCE_ROOT)]

if sys.platform != 'darwin':
    raise SystemExit('Build this spec on macOS; cross-compilation is not supported.')

from app_version import APP_VERSION
from platform_support import APP_ID

architecture = platform.machine()
identity = os.environ.get('MACOS_CODESIGN_IDENTITY') or None
entitlements = None
if identity:
    # AMFI's entitlement parser rejects CRLF XML accepted by plutil. Source
    # archives produced on Windows can carry CRLF, so serialize canonical XML.
    entitlements_path = _PROJECT_ROOT / 'build/macos/entitlements.plist'
    entitlements_path.parent.mkdir(parents=True, exist_ok=True)
    entitlements_path.write_bytes(plistlib.dumps(plistlib.loads(
        (_PROJECT_ROOT / 'tools/packaging/macos/entitlements.plist').read_bytes())))
    entitlements = str(entitlements_path)
common_excludes = ['tkinter', 'pytest', 'IPython', 'jupyter', 'tensorflow', 'keras',
                   'matplotlib', 'pandas', 'sklearn', 'stanza', 'minisbd', 'spacy', 'thinc']
optional = ['easyocr', 'torch', 'torchvision', 'skimage']
native_bridges = ['Vision', 'Quartz', 'AppKit', 'Foundation', 'CoreFoundation', 'ApplicationServices',
                  'CoreMedia', 'ScreenCaptureKit', 'objc']
gui_hidden = ['pypdf', 'tuf.ngclient', 'securesystemslib.signer._crypto_signer']
for module in native_bridges:
    gui_hidden += collect_submodules(module)

gui = Analysis([str(_SOURCE_ROOT / 'main.py')], pathex=[str(_PROJECT_ROOT), str(_SOURCE_ROOT)],
               datas=[(str(_SOURCE_ROOT / 'icons'), 'icons'),
                      (str(_SOURCE_ROOT / 'component_root.json'), '.')], binaries=[], hiddenimports=gui_hidden,
               excludes=[*common_excludes, *optional, 'argostranslate', 'ctranslate2',
                         'sentencepiece', 'onnxruntime', 'rapidocr', 'rapidocr_onnxruntime', 'cv2'],
               noarchive=False)
argos = Analysis([str(_PROJECT_ROOT / 'src/argos_worker.py')], pathex=[str(_PROJECT_ROOT), str(_SOURCE_ROOT)], datas=[], binaries=[],
                 hiddenimports=['argostranslate.package', 'argostranslate.translate', 'filelock', 'sacremoses'],
                 excludes=[*common_excludes, *optional, *native_bridges, 'PyQt5',
                           'onnxruntime', 'rapidocr', 'rapidocr_onnxruntime', 'cv2'], noarchive=False)

# Optional OCR packages load at runtime; include stdlib submodules used by their
# wheels so an install doesn't fail later on e.g. unittest.mock or pickletools.
stdlib = set()
for module in sorted(sys.stdlib_module_names):
    if module.startswith('_') or module in {'antigravity', 'this', 'idlelib', 'tkinter',
                                           'turtle', 'turtledemo', 'test', 'ensurepip'}:
        continue
    stdlib.add(module)
    stdlib.update(collect_submodules(module, on_error='ignore'))
ocr_hidden = list(stdlib) + collect_submodules('rapidocr', filter=lambda name:
    not name.startswith(('rapidocr.inference_engine.pytorch', 'rapidocr.inference_engine.paddle',
                         'rapidocr.inference_engine.tensorrt', 'rapidocr.inference_engine.openvino',
                         'rapidocr.inference_engine.mnn'))) + collect_submodules('PIL') + [
    'rapidocr', 'omegaconf', 'colorlog', 'bidi.algorithm',
    'onnxruntime', 'cv2', 'pyclipper', 'shapely', 'yaml', 'tqdm', 'six', 'numpy', 'PIL']
from rapidocr_models import bundled_model_data
ocr_data = collect_data_files('rapidocr', includes=['**/*.yaml', '**/*.yml', '**/*.json', '**/*.txt'])
ocr_data += bundled_model_data(_PROJECT_ROOT)
ocr = Analysis([str(_PROJECT_ROOT / 'src/ocr_worker.py')], pathex=[str(_PROJECT_ROOT), str(_SOURCE_ROOT)], binaries=[],
               datas=ocr_data, hiddenimports=ocr_hidden,
               excludes=[*common_excludes, *optional, *native_bridges, 'PyQt5',
                         'argostranslate', 'ctranslate2', 'sentencepiece'], noarchive=False)


def executable(analysis, name, console):
    return EXE(PYZ(analysis.pure), analysis.scripts, [], exclude_binaries=True,
               name=name, console=console, upx=False, strip=False,
               argv_emulation=False, target_arch=architecture,
               codesign_identity=identity, entitlements_file=entitlements)


gui_exe = executable(gui, 'ClicknTranslate', False)
argos_exe = executable(argos, 'ArgosWorker', True)
ocr_exe = executable(ocr, 'OcrWorker', True)
collection = COLLECT(gui_exe, argos_exe, ocr_exe,
                     gui.binaries, gui.datas, argos.binaries, argos.datas, ocr.binaries, ocr.datas,
                     name='ClicknTranslate-macos', upx=False, strip=False)
# BUNDLE relocates code to MacOS/Frameworks and resources to Resources, creating
# the necessary links. Do not move helpers after signing or mutate the bundle.
app = BUNDLE(collection, name='ClicknTranslate.app', icon=str(_PROJECT_ROOT / 'build/macos/icon.icns'),
             bundle_identifier=APP_ID, codesign_identity=identity, entitlements_file=entitlements,
             info_plist={
                 # COLLECT sorts its executables and does not retain the GUI
                 # console flag. BUNDLE otherwise picks ArgosWorker and marks
                 # the whole application as background-only.
                 'CFBundleExecutable': 'ClicknTranslate',
                 'LSBackgroundOnly': False,
                 'CFBundleName': "Click'n'Translate",
                 'CFBundleDisplayName': "Click'n'Translate",
                 'CFBundleShortVersionString': APP_VERSION,
                 'CFBundleVersion': APP_VERSION,
                 # ONNX Runtime's wheels are tagged macosx_13_0 but their
                 # Mach-O libraries actually require 13.4.
                 'LSMinimumSystemVersion': '13.4',
                 'NSHighResolutionCapable': True,
                 'NSSupportsAutomaticGraphicsSwitching': True,
                 'NSPrincipalClass': 'NSApplication',
                 'NSHumanReadableCopyright': "Click'n'Translate contributors",
             })

# Verify all three appended Python archives, including the final bundle paths.
from PyInstaller.archive.readers import CArchiveReader
for name in ('ClicknTranslate', 'ArgosWorker', 'OcrWorker'):
    reader = CArchiveReader(os.path.join(DISTPATH, 'ClicknTranslate.app', 'Contents', 'MacOS', name))
    archives = [name for name in reader.toc if name.endswith('.pyz')]
    if not archives or any(not reader.extract(name).startswith(b'PYZ\0') for name in archives):
        raise SystemExit('Corrupt embedded Python archive in ' + name)
