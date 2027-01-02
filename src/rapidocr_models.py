"""Pinned PP-OCRv5 assets. Importing this module never imports a native engine.

Downloads happen only in the explicit installer/build preparation step. A newer
RapidOCR package must not silently select its new default model or fetch files
while the user is translating.
"""
from copy import copy
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import sys

# renovate: datasource=pypi depName=rapidocr
RAPIDOCR_VERSION = '3.10.0'
MODEL_SOURCE_REVISION = 'v3.10.0'
BASE_URL = f'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/{MODEL_SOURCE_REVISION}/onnx/'
MODEL_ASSETS = {
    'det': ('PP-OCRv5/det/ch_PP-OCRv5_det_mobile.onnx', 4819576, '4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae'),
    'cls': ('PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_mobile.onnx', 585532, 'e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c'),
    'en': ('PP-OCRv5/rec/en_PP-OCRv5_rec_mobile.onnx', 7872351, 'c3461add59bb4323ecba96a492ab75e06dda42467c9e3d0c18db5d1d21924be8'),
    'cyrillic': ('PP-OCRv5/rec/cyrillic_PP-OCRv5_rec_mobile.onnx', 8074092, '90f761b4bfcce0c8c561c0cb5c887b0971d3ec01c32164bdf7374a35b0982711'),
    'arabic': ('PP-OCRv5/rec/arabic_PP-OCRv5_rec_mobile.onnx', 8023828, 'c1192e632d0baa9146ae5b756a0e635e3dc63c1733737ebfd1629e87144e9295'),
    'latin': ('PP-OCRv5/rec/latin_PP-OCRv5_rec_mobile.onnx', 7904513, 'b20bd37c168a570f583afbc8cd7925603890efbcdc000a59e22c269d160b5f5a'),
    'ch': ('PP-OCRv5/rec/ch_PP-OCRv5_rec_mobile.onnx', 16631306, '5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5'),
}

# Conservative subset of the upstream script models. A language is exposed only
# when its recognizer and both shared models are present. Translation targets
# remain independent of OCR language support.
LANGUAGE_MODELS = dict.fromkeys(('ru', 'uk', 'be', 'bg', 'sr', 'mk'), 'cyrillic')
LANGUAGE_MODELS.update(dict.fromkeys(('ar', 'fa', 'ur', 'ps'), 'arabic'))
LANGUAGE_MODELS.update(dict.fromkeys(('de', 'es', 'fr', 'pt', 'it', 'tr', 'id', 'nl', 'pl', 'cs', 'sk', 'hr', 'sl', 'ro', 'hu', 'da', 'fi', 'sv', 'no', 'vi', 'ms'), 'latin'))
LANGUAGE_MODELS.update(en='en', zh='ch')

# Discovery remains unchanged outside the experimental local reader.
_BAND_READER = False
if os.environ.get('CLICKNTRANSLATE_OCR_BANDS') == '1' and not getattr(sys, 'frozen', False):
    try:
        from ocr_line_config import ENABLED as _BAND_READER
    except ImportError:
        pass  # Standalone runtimes may omit the optional source preview.

_KOREAN_MODEL = ('PP-OCRv5/rec/korean_PP-OCRv5_rec_mobile.onnx', 13488748,
                 'cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b')
if sys.platform == 'win32' and os.environ.get('CLICKNTRANSLATE_MULTISCRIPT_OCR') == '1':
    MODEL_ASSETS['korean'] = _KOREAN_MODEL
    LANGUAGE_MODELS.update(ja='ch', ko='korean')


def _asset(key):
    # Local discovery only. Do not edit the manifests consumed by the builder.
    return _KOREAN_MODEL if _BAND_READER and key == 'korean' else MODEL_ASSETS[key]


def _languages():
    return dict(LANGUAGE_MODELS, ja='ch', ko='korean') if _BAND_READER else LANGUAGE_MODELS


def model_roots(root_dir='', *, managed=False):
    if managed:
        # Never combine models from a component generation with a developer
        # override or a second set of assets next to the source tree.
        return [Path(root_dir) / 'models' / 'ppocrv5'] if root_dir else []
    roots = []
    override = os.environ.get('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR')
    if override:
        roots.append(Path(override))
    if root_dir:
        roots.append(Path(root_dir) / 'models' / 'ppocrv5')
    frozen = getattr(sys, '_MEIPASS', '')
    if frozen:
        roots.append(Path(frozen) / 'rapidocr_models')
    roots.append(Path(__file__).resolve().parents[1] / 'assets' / 'rapidocr_models')
    return roots


def asset_path(key, roots):
    filename = Path(_asset(key)[0]).name
    for root in roots:
        path = root / filename
        try:
            if path.stat().st_size == _asset(key)[1]:
                return path
        except OSError:
            pass
    return None


@lru_cache(maxsize=32)
def _verified(path, size, mtime_ns, expected):
    digest = hashlib.sha256()
    with open(path, 'rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise RuntimeError(f'RapidOCR model checksum failed: {Path(path).name}')
    return path


def verify_model(path, key):
    stat = Path(path).stat()
    if stat.st_size != _asset(key)[1]:
        raise RuntimeError(f'Incomplete RapidOCR model: {Path(path).name}')
    return _verified(os.fspath(path), stat.st_size, stat.st_mtime_ns, _asset(key)[2])


def installed_languages(root_dir='', *, runtime=...):
    # Callers that already resolved the active generation pass its exact
    # snapshot (including None). Never open the store in a standalone worker.
    preview = _BAND_READER
    if preview and runtime is ...:
        from component_runtime import managed_runtime
        runtime = managed_runtime('rapidocr')
    if preview and runtime:
        from component_runtime import source_ocr_adapter_command
        roots = model_roots(runtime['folder'], managed=True)
        preview = bool(source_ocr_adapter_command(runtime))
    else:
        roots = model_roots(root_dir)
    if not all(asset_path(key, roots) for key in ('det', 'cls')):
        return []
    available = {key for key in MODEL_ASSETS if asset_path(key, roots)}
    if preview and asset_path('korean', roots):
        available.add('korean')
    languages = _languages() if preview else LANGUAGE_MODELS
    return [code for code, group in languages.items() if group in available]


def _arabic_needs_full_detector(image):
    """Keep the original detector's enlargement for small print on a flat UI surface."""
    import cv2

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    corners = (int(gray[0, 0]), int(gray[0, -1]), int(gray[-1, 0]), int(gray[-1, -1]))
    if max(corners) - min(corners) > 24:
        return True
    background = sum(corners) // 4
    background_mask = cv2.inRange(gray, max(0, background - 32), min(255, background + 32))
    _, _, statistics, _ = cv2.connectedComponentsWithStats(cv2.bitwise_not(background_mask), connectivity=8)
    components = statistics[1:]  # The first row describes the background.
    if not len(components):
        return True
    areas = components[:, cv2.CC_STAT_AREA]
    substantial = components[areas >= max(8, int(areas.max()) // 8)]
    return not len(substantial) or int(substantial[:, cv2.CC_STAT_HEIGHT].max()) <= 18


def _large_single_line(image):
    """Estimate the horizontal ink span only for a simple, high-contrast caption."""
    import cv2

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    corners = [int(gray[y, x]) for x, y in ((0, 0), (0, -1), (-1, 0), (-1, -1))]
    if max(corners) - min(corners) > 20:
        return None
    bg = sum(corners) // 4
    ink = cv2.bitwise_not(cv2.inRange(gray, max(bg - 32, 0), min(bg + 32, 255)))
    x, y, w, h = cv2.boundingRect(ink)
    if (w < 32 or h < 20 or w > h * 24 or x < 2 or y < 1 or x + w > gray.shape[1] - 2
            or y + h >= gray.shape[0] or cv2.countNonZero(ink) * 2 >= gray.size):
        return None
    _, _, stats, _ = cv2.connectedComponentsWithStats(ink[y:y+h, x:x+w], connectivity=8)
    components = stats[1:]
    area = components[:, cv2.CC_STAT_AREA]
    substantial = components[area >= max(10, int(area.max()) // 10)]
    if not len(substantial):
        return None
    height = int(substantial[:, cv2.CC_STAT_HEIGHT].max())
    body = substantial[substantial[:, cv2.CC_STAT_HEIGHT] >= height * .55]
    if height < 20 or h > height * 1.8 or len(body) < 3:
        return None
    # Ignore dots and accents, but require every letter body to cross one row.
    top = body[:, cv2.CC_STAT_TOP]
    if top.max() >= (top + body[:, cv2.CC_STAT_HEIGHT]).min():
        return None
    # Separated columns, menu icons and progress bars are unsafe to merge.
    intervals = sorted((int(row[0]), int(row[0] + row[2])) for row in substantial)
    right = intervals[0][1]
    for start, end in intervals:
        if start - right > height:
            return None
        right = max(right, end)
    # A large filled status indicator next to text can be recognized as
    # a bullet. Keep the normal detector when a glyph looks like an icon.
    areas = sorted(int(size) for size in body[:, cv2.CC_STAT_AREA])
    typical = areas[len(areas) // 2]
    for _, _, cw, ch, pixels in body:
        if cw > height * 3 or (pixels >= 2 * typical and .8 * ch <= cw <= 1.25 * ch
                               and pixels >= .7 * cw * ch):
            return None
    return x, y, w, h


def _confident_caption(result, width, height):
    texts, scores = result.txts, result.scores
    if (texts is None or scores is None or len(texts) != 1 or len(scores) != 1
            or not .97 <= scores[0] <= 1.0 or not texts[0]):
        return False
    # Fall back to the original page detector for mixed scripts, short
    # fragments and digits, where recognition confidence alone is unreliable.
    letters = [c for c in texts[0].lower() if c.isalpha()]
    return (len(letters) >= 3 and all('а' <= c <= 'я' or c == 'ё' for c in letters)
            and len(texts[0].strip()) * height * 1.5 >= width)


def _thread_budget(group, *, respect_affinity=False):
    """Match small Windows process masks, leaving native defaults on unrestricted CPUs."""
    if sys.platform != 'win32':
        return None
    smart = respect_affinity or (os.environ.get('CLICKNTRANSLATE_SMART_OCR') == '1'
                                 and not getattr(sys, 'frozen', False))
    arabic = (group == 'arabic' and os.environ.get('CLICKNTRANSLATE_ARABIC_PIXEL_CHECK') == '1'
              and os.environ.get('CLICKNTRANSLATE_ARABIC_SCREEN_CHECK') == '1')
    if not smart and not arabic:
        return None
    try:
        import ctypes
        process, system = ctypes.c_size_t(), ctypes.c_size_t()
        current = ctypes.c_void_p(-1)  # GetCurrentProcess pseudo-handle
        if ctypes.windll.kernel32.GetProcessAffinityMask(
                current, ctypes.byref(process), ctypes.byref(system)):
            count = process.value.bit_count()
            if smart and 1 <= count <= 4 and count < system.value.bit_count():
                return count
            # Preserve the measured R23 policy on tiny Arabic OCR machines.
            if arabic and count in (1, 2):
                return count
    except (ImportError, AttributeError, OSError):
        pass
    return None


def _accelerate_detector(detector):
    """Use the installed detector's own normalization for all 256 byte values."""
    if type(detector).__module__ != 'rapidocr.ch_ppocr_det.main':
        return
    original = detector.get_preprocess

    def build():
        op = original()
        if type(op).__module__ != 'rapidocr.ch_ppocr_det.utils' or not hasattr(op, 'normalize'):
            return op
        try:
            return optimize(op)
        except (AttributeError, ImportError, TypeError, ValueError):
            return op

    def optimize(op):
        import cv2
        import numpy as np
        plain = op.normalize
        levels = np.arange(256, dtype=np.uint8).reshape((256, 1, 1)).repeat(3, axis=2)
        table = np.ascontiguousarray(plain(levels), dtype=np.float32)
        if table.shape != levels.shape or not np.isfinite(table).all():
            return op

        def normalize(pixels):
            if pixels.dtype != np.uint8 or pixels.ndim != 3 or pixels.shape[2] != 3:
                return plain(pixels)
            try:
                return cv2.LUT(pixels, table)
            except cv2.error:
                return plain(pixels)

        op.normalize = normalize
        return op

    detector.get_preprocess = build


def create_engine(rapid_cls, language_code='en', root_dir='', *, managed=False, thread_limit=None):
    code = str(language_code or 'en').lower().replace('_', '-').split('-')[0]
    if rapid_cls.__module__.startswith('rapidocr_onnxruntime'):
        if code not in ('en', 'zh'):
            raise RuntimeError('This legacy RapidOCR supports only English/Chinese. Update RapidOCR in Language packages.')
        return rapid_cls(text_score=.35, print_verbose=False)
    from rapidocr import EngineType, ModelType, OCRVersion
    group = _languages().get(code)
    if group is None:
        raise RuntimeError(f'No installed RapidOCR recognizer for language: {code}')
    roots = model_roots(root_dir, managed=True) if managed else model_roots(root_dir)
    paths = {}
    for key in ('det', 'cls', group):
        path = asset_path(key, roots)
        if path is None:
            raise RuntimeError(f'RapidOCR PP-OCRv5 model is missing: {key}. Install RapidOCR in Language packages.')
        paths[key] = verify_model(path, key)
    params = {'Global.text_score': .35, 'Global.log_level': 'error',
              # The shared Chinese 0/180 classifier can turn upright Arabic
              # words upside down. Screen captures are upright; leave Arabic
              # glyphs untouched instead of applying this unrelated classifier.
              'Global.use_cls': group != 'arabic'}
    threads = thread_limit if thread_limit is not None else _thread_budget(group)
    if threads is not None:
        params['EngineConfig.onnxruntime.intra_op_num_threads'] = threads
    for component, key, version, language in (
        ('Det', 'det', 'PP-OCRv5', 'ch'),
        ('Cls', 'cls', 'PP-OCRv4', 'ch'),
        ('Rec', group, 'PP-OCRv5', group),
    ):
        params.update({f'{component}.engine_type': EngineType.ONNXRUNTIME,
                       f'{component}.model_type': ModelType.MOBILE,
                       f'{component}.ocr_version': OCRVersion(version),
                       f'{component}.lang_type': language,
                       f'{component}.model_path': paths[key]})
    fast = (code in ('ja', 'ko', 'zh', 'ru', 'ar', 'en') and sys.platform == 'win32'
            and os.environ.get('CLICKNTRANSLATE_MULTISCRIPT_OCR') == '1')
    if not fast and group not in ('en', 'cyrillic') and code != 'ar':
        return rapid_cls(params=params)

    # Arabic dots and short vowels detach from their word when a compact
    # screenshot is enlarged to the full-page detector's minimum size.
    selection_side = 192 if code == 'ar' else 448

    class ScreenSelectionOCR(rapid_cls):
        def run_ocr_steps(self, img, op_record):
            height, width = img.shape[:2]
            # Limit this path to Russian captions. On small English words,
            # even a confident single-line answer can lose a letter.
            if (code == 'ru' and self.use_det and self.use_rec and not self.return_word_box
                    and 22 <= height <= 192 and width >= height * 2):
                bounds = _large_single_line(img)
                if bounds is not None:
                    result = self._caption_steps(img, bounds)
                    if result is not None:
                        return result
            return super().run_ocr_steps(img, op_record)

        def _caption_steps(self, img, bounds):
            # For large print on a flat surface the component bounds already
            # locate the line. A second enlargement in the page detector can
            # split a word across boxes or miss the beginning of the line.
            x, y, w, h = bounds
            pad = max(1, int(h * .23))
            crop = img[max(y - pad, 0):y + h + pad, max(x - pad, 0):x + w + pad]
            # Load the recognizer only on demand. Share its ONNX session and
            # leave both the engine flags and page padding metadata untouched.
            self._load_rec_model()
            line = copy(self)
            line.use_det = line.use_cls = False
            steps = rapid_cls.run_ocr_steps(line, crop, {})
            if not _confident_caption(steps[2], w, h):
                return None

            import numpy as np
            steps[0].boxes = np.array([[[x, y], [x + w, y], [x + w, y + h], [x, y + h]]],
                                      dtype=np.float32)
            steps[0].scores = [1.]
            return steps

        def detect_and_crop(self, image, op_record):
            height, width = image.shape[:2]
            limited = ((group in ('en', 'cyrillic') or code == 'ar') and height <= 192 and width >= 2 * height
                       and not (code == 'ar' and _arabic_needs_full_detector(image)))
            if not limited and not fast:
                return super().detect_and_crop(image, op_record)
            selection = copy(self)
            selection.text_det = copy(self._load_det_model())
            if limited:
                selection.text_det.limit_side_len = selection_side
            if fast:
                _accelerate_detector(selection.text_det)
            return rapid_cls.detect_and_crop(selection, image, op_record)

    return ScreenSelectionOCR(params=params)


def download_models(destination, download, check_cancel=lambda: None, progress=lambda *_: None):
    """Use the app's resumable downloader, then verify before installation."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for index, (key, (relative, _size, _sha)) in enumerate(MODEL_ASSETS.items()):
        check_cancel()
        path = destination / Path(relative).name
        download(BASE_URL + relative, os.fspath(path),
                 progress_callback=lambda done, total, i=index: progress(i, done, total))
        verify_model(path, key)
        check_cancel()


def bundled_model_data(project_root):
    """Fail a build before producing an app that silently fetches other models."""
    root = Path(project_root) / 'assets' / 'rapidocr_models'
    result = []
    for key, (relative, _size, _sha) in MODEL_ASSETS.items():
        path = root / Path(relative).name
        if not path.is_file():
            raise RuntimeError('Prepare PP-OCRv5 first: python tools/prepare_rapidocr_models.py')
        result.append((verify_model(path, key), 'rapidocr_models'))
    return result
