"""Non-Qt companion process for optional native OCR engines."""

import contextlib
import importlib
import json
import os
import sys
import time
import traceback
import tempfile
import gc
import queue
import threading
from pathlib import Path

from runtime_bootstrap import activate

_PRIVATE_DLL_RUNTIME = activate()

from PIL import Image, ImageDraw
from ocr_text_layout import (ocr_text_from_items, parse_ocr_rows as _parse_easyocr_output,
                             parse_rapidocr_output as _parse_rapidocr_output)


_DLL_HANDLES = []
_EASYOCR_CPU_CONFIGURED = False
_SERVING = False
_RESIDENT_ENGINE = None
_RESIDENT_KEY = None
_CONFIGURED_ROOT = None
WORKER_PROTOCOL = 2
IDLE_SECONDS = 300


def _candidate_paths(root_dir):
    candidates = [
        root_dir,
        os.path.join(root_dir, "site-packages"),
        os.path.join(root_dir, "Lib", "site-packages"),
        os.path.join(root_dir, "lib", "site-packages"),
    ]
    try:
        for name in os.listdir(root_dir):
            lower = name.lower()
            if lower.startswith("python") or lower in {"venv", ".venv"}:
                candidates.extend(
                    [
                        os.path.join(root_dir, name, "Lib", "site-packages"),
                        os.path.join(root_dir, name, "lib", "site-packages"),
                    ]
                )
    except OSError:
        pass

    unique = []
    seen = set()
    for path in candidates:
        normalized = os.path.normcase(os.path.abspath(path))
        if normalized in seen or not os.path.isdir(path):
            continue
        seen.add(normalized)
        unique.append(os.path.abspath(path))
    return unique


def _configure_runtime(root_dir):
    global _CONFIGURED_ROOT
    if _CONFIGURED_ROOT == root_dir:
        return
    package_paths = _candidate_paths(root_dir)
    for path in reversed(package_paths):
        if path not in sys.path:
            sys.path.insert(0, path)

    dll_paths = []
    for path in package_paths:
        dll_paths.extend(
            [
                path,
                os.path.join(path, "onnxruntime", "capi"),
                os.path.join(path, "cv2"),
                os.path.join(path, "torch", "lib"),
            ]
        )
    dll_paths = [path for path in dll_paths if os.path.isdir(path)]
    if dll_paths:
        os.environ["PATH"] = os.pathsep.join(dll_paths + [os.environ.get("PATH", "")])
    if hasattr(os, "add_dll_directory"):
        for path in dll_paths:
            try:
                _DLL_HANDLES.append(os.add_dll_directory(path))
            except OSError:
                pass
    _CONFIGURED_ROOT = root_dir


def _rapidocr_class():
    errors = []
    try:
        return importlib.import_module("rapidocr").RapidOCR
    except Exception as exc:
        errors.append(f"rapidocr: {exc}")
    try:
        return importlib.import_module("rapidocr_onnxruntime").RapidOCR
    except Exception as exc:
        errors.append(f"rapidocr_onnxruntime: {exc}")
    raise RuntimeError("; ".join(errors))


def _rapidocr_engine(request=None):
    global _RESIDENT_ENGINE, _RESIDENT_KEY
    from rapidocr_models import create_engine
    request = request or {}
    key = (request.get('root_dir') or '', request.get('language_code') or 'en')
    managed = request.get('component_models_only') is True
    options = {}
    if managed:
        key += ('component',)
        options['managed'] = True
    if request.get('respect_affinity') is True:
        from rapidocr_models import _thread_budget
        threads = _thread_budget(None, respect_affinity=True)
        if threads is not None:
            key += (threads,)
            options['thread_limit'] = threads
    if _SERVING and _RESIDENT_KEY == key and _RESIDENT_ENGINE is not None:
        return _RESIDENT_ENGINE
    if _SERVING:
        _RESIDENT_ENGINE = None
        gc.collect()
    engine = create_engine(_rapidocr_class(), key[1], key[0], **options)
    if _SERVING:
        _RESIDENT_KEY, _RESIDENT_ENGINE = key, engine
    return engine


def _result_for_items(label, items, elapsed_ms):
    confidences = [item[2] for item in items if item[2] > 0]
    return {
        "label": label,
        "text": ocr_text_from_items(items),
        "confidence": sum(confidences) / len(confidences) if confidences else 0.0,
        "boxes_count": len(items),
        "items": items,
        "elapsed_ms": elapsed_ms,
        "error": "",
    }


def _exercise_rapidocr(engine, probe):
    # RapidOCR 3 persists per-call options on the engine. Warming the
    # recognizer alone must not leave detection disabled for real screenshots.
    original = getattr(engine, 'use_det', True)
    try:
        engine(probe, use_det=False)
    finally:
        if hasattr(engine, 'use_det'):
            engine.use_det = original
    engine(probe, use_det=original)


def check_han_width(row, original, features, read):
    """Check for skipped Han characters without rewriting existing characters."""
    import re
    from PIL import ImageOps
    from screen_reader import confident_original, rapid_views

    text = row['text']
    allowed = r'[\u3400-\u9fff，。！？、：；“”]+'
    height = features[1]
    # Do not retry ordinary short labels or mixed numbers and commands.
    limit = 1.05 if len(text) >= 14 and '“' in text and '”' in text else 1.15
    if (not 10 <= len(text) <= 68 or not re.fullmatch(allowed, text)
            or original.width <= limit * len(text) * height):
        return row

    def extension(result, label):
        if (not isinstance(result, dict) or result.get('error')
                or result.get('label') != label or result.get('screen_line') is not True
                or type(result.get('boxes_count')) is not int or result['boxes_count'] != 1
                or type(result.get('confidence')) not in (int, float)
                or not .95 <= result['confidence'] <= 1):
            return ''
        longer = result.get('text')
        if (not isinstance(longer, str) or not len(text) < len(longer) <= min(72, len(text)+max(2, len(text)//3))
                or not re.fullmatch(allowed, longer)):
            return ''
        pos = 0
        for char in longer:
            if pos < len(text) and text[pos] == char:
                pos += 1
            elif not '\u3400' <= char <= '\u9fff':
                return ''
        return longer if pos == len(text) else ''

    views = rapid_views(original, features)
    frame = read(*views[2])
    longer = extension(frame, 'frame')
    if not longer:
        # Long lines can lose several characters even at near-unit confidence.
        # Check two distinct wider margins only when the ink itself spans
        # more space than the reported Han characters would normally occupy.
        shorter = frame.get('text') if isinstance(frame, dict) else None
        if (len(text) < 14 or not isinstance(shorter, str) or not shorter
                or len(shorter) > len(text) or frame.get('error')
                or frame.get('screen_line') is not True or frame.get('label') != 'frame'
                or type(frame.get('boxes_count')) is not int or frame['boxes_count'] != 1
                or type(frame.get('confidence')) not in (int, float)
                or not .95 <= frame['confidence'] <= 1):
            return row
        remaining = iter(text)
        if not all(char in remaining for char in shorter):
            return row
        plane = features[0]
        ink = plane.point([255 if v < 130 else 0 for v in range(256)]).getbbox()
        if not ink or ink[2] - ink[0] <= 1.10 * height * len(text):
            return row
        pad = round(.50 * height)
        frame = read('wide', ImageOps.expand(plane, pad, fill=255).convert('RGB'))
        longer = extension(frame, 'wide')
        if not longer or frame['confidence'] < .98:
            return row
        other = read('wider', ImageOps.expand(plane, max(pad+1, round(.65*height)), fill=255).convert('RGB'))
        if extension(other, 'wider') != longer or other['confidence'] < .98:
            return row
    elif len(text) < 14:
        other = read(*views[1])
        if extension(other, 'tone') != longer:
            return row
    else:
        # Keep the second image distinct from the 15% scaled frame.
        border = max(4, round(.33*height))
        padded = ImageOps.expand(features[0], border, fill=255).convert('RGB')
        if padded.size == views[2][1].size:
            return row
        other = read('margin', padded)
        if extension(other, 'margin') != longer:
            other = read(*views[1])
            if extension(other, 'tone') != longer:
                return row
    candidate = dict(frame, label='colour', confidence=min(other['confidence'], frame['confidence']))
    return candidate if confident_original(candidate, 'zh', features) else row


def _recognize_local_line(engine, original, code):
    """Send only the captured pixels over IPC. Construct further views on demand."""
    from screen_reader import analyze, compact_line, confident_original, rapid_views, read_without_detection
    features = analyze(original)

    def read(label, image):
        start = time.perf_counter()
        items = read_without_detection(engine, image, code)
        record = _result_for_items(label, items, (time.perf_counter() - start) * 1000.0)
        record['screen_line'] = True
        return record

    if features is None:
        from screen_reader import edge_line
        if not edge_line(original, code):
            return []
        result = read('colour', original)
        result['edge_line'] = True
        return [result]

    smaller = compact_line(original, features, code)
    if smaller is not None:
        row = read('colour', smaller)
        if confident_original(row, code, features):
            row.update(early_line=True, compact=True)
            return [row]
    row = read('colour', original)
    if confident_original(row, code, features):
        if code == 'zh':
            try:
                row = check_han_width(row, original, features, read)
            except Exception:
                # The original line passed all checks before the optional retry.
                pass
        row['early_line'] = True
        return [row]
    if code == 'ar':
        row['can_reuse_colour'] = True
    return [row] + [read(name, im) for name, im in rapid_views(original, features)[1:]]


def _compact_page(engine, images, code):
    """Try two bounded detections. If they disagree, use the normal page selector."""
    from copy import copy
    from screen_reader import matching_pages
    # Retain sessions on the resident engine when the first request is compact.
    if engine.use_rec:
        engine._load_rec_model()
    if engine.use_cls:
        engine._load_cls_model()
    local = copy(engine)
    local.text_det = copy(engine._load_det_model())
    local.text_det.limit_side_len = 256
    rows = []
    for spec in images[:2]:
        with Image.open(spec['path']) as opened:
            image = opened.convert('RGB')
        started = time.perf_counter()
        items = _parse_rapidocr_output(local(image), image=image, engine=local, language_code=code)
        row = _result_for_items(spec['label'], items, (time.perf_counter() - started) * 1000)
        if not row['text'] or row['confidence'] < .89:
            return None
        rows.append(row)
    if matching_pages(rows, code):
        return rows
    return None


def _review_counter(engine, image, row):
    """Reuse the resident detector for uncertain numeric labels, preserving values."""
    from smart_ocr_live import confirms_unsigned_counter, needs_sign_check, repeated_count_disagrees
    text = row['text']
    check_sign = needs_sign_check(text)
    if row['confidence'] >= .94 and not check_sign:
        return row
    has_value = any(c.isdecimal() for c in text)
    # A missing digit can look like a single glyph after a label. Defer
    # ambiguous labels to the detector without inventing a numeric value.
    prefix, separator, suffix = text.rpartition(':')
    if not has_value and not (separator and prefix.strip() and len(suffix.strip()) == 1):
        return row
    if (has_value and not check_sign and .75 <= row['confidence'] < .94
            and isinstance(image, Image.Image) and 16 <= image.height <= 180 and image.width <= 1200):
        # A second CTC view can confirm a near-threshold reading. It is
        # never allowed to change text. Explicit signs always need detection.
        import re
        if re.fullmatch(r'[A-Za-z]{3,18}:? [0-9]{1,10}', text):
            try:
                from PIL import ImageOps
                from screen_reader import read_without_detection
                gray = ImageOps.autocontrast(image.convert('L'), cutoff=1)
                wide = gray.resize((round(1.5*image.width), image.height), Image.Resampling.BICUBIC)
                items = read_without_detection(engine, wide.convert('RGB'), 'en')
                other = _result_for_items(row['label'], items, 0)
                if .94 <= other['confidence'] <= 1:
                    if other['text'] == text:
                        return other
                    # The detector cannot arbitrate different digit counts.
                    # Leave the initial reading for the original-pixel check.
                    if repeated_count_disagrees(text, other['text']):
                        return row
            except Exception:
                pass
    try:
        from smart_ocr import _numbers
        items = _parse_rapidocr_output(engine(image), image=image, engine=engine, language_code='en')
        checked = _result_for_items(row['label'], items, 0)
        if check_sign:
            if confirms_unsigned_counter(text, checked['text'], checked['confidence']):
                return checked
            return row
        if not has_value:
            return checked if checked['text'].strip() else row
        if (checked['confidence'] > row['confidence']
                and _numbers(checked['text']) == _numbers(text)):
            return checked
    except Exception:
        # A detector can be unavailable even with an active line recognizer.
        pass
    return row


def _recognize_rapidocr(request):
    engine = _rapidocr_engine(request)
    results = []
    images = request.get('images') or []
    if (request.get('compact_page') is True and request.get('language_code') in ('ja', 'zh')
            and [entry.get('label') for entry in images] == ['raw', 'enhanced', 'binary']):
        try:
            quick = _compact_page(engine, images, request['language_code'])
            if quick:
                return quick
        except Exception:
            pass  # The unmodified page path also supports older adapters.
    if not images:
        # Availability probes must also exercise lazily loaded native models.
        probe = Image.new('RGB', (96, 40), 'white')
        _exercise_rapidocr(engine, probe)
    for image_request in images:
        label = str(image_request.get("label") or "image")
        try:
            with Image.open(image_request["path"]) as opened:
                image = opened.convert("RGB")
            started = time.perf_counter()
            if (request.get('smart_line') == 1 and label == 'smart-line' and len(images) == 1
                    and (request.get('component_models_only') is True or
                         (request.get('component_models_only') is False and request.get('bundled_line') is True))
                    and request.get('allow_download') is False):
                if type(engine).__module__.startswith('rapidocr_onnxruntime'):
                    raise RuntimeError('This OCR backend does not support local line recognition.')
                from screen_reader import read_without_detection
                items = read_without_detection(engine, image, request['language_code'])
                row = _result_for_items(label, items, 0)
                if request.get('check_counter') is True and request['language_code'] == 'en':
                    row = _review_counter(engine, image, row)
                row['elapsed_ms'] = (time.perf_counter() - started) * 1000
                row['smart_line'] = 1
                return [row]
            if label == 'game' and len(images) == 1 and request.get('language_code') == 'en':
                from game_counter import read_game_counter
                counter = read_game_counter(engine, image)
                if counter is not None:
                    results.append(_result_for_items(label, counter, (time.perf_counter()-started)*1000))
                    continue
            if (request.get("band_version") == 2 and request.get("screen_line") is True
                    and label == f"band-{len(results)}" and len(images) <= 4):
                from ocr_line_config import ENABLED
                if not ENABLED:
                    raise ValueError("line mode unavailable")
                from ocr_line_mode import recognize
                line = recognize(engine, image, request['language_code'], _result_for_items, check_han_width)
                line.update(label=label, elapsed_ms=(time.perf_counter()-started)*1000)
                results.append(line)
                continue
            if (request.get("screen_line") is True and request.get("local_views") is True
                    and label == 'colour' and len(images) == 1
                    and request.get('language_code') in ('en', 'ru', 'zh', 'ko', 'ja', 'ar')):
                return _recognize_local_line(engine, image, request['language_code'])
            word_mode = (request.get("arabic_word") is True and request.get("language_code") == "ar"
                         and label == "word" and len(images) == 1)
            reuse = (request.get("reuse_colour") is True and len(images) == 2
                     and [v.get("label") for v in images] == ["wide", "pad"])
            line_mode = (request.get("arabic_line") is True and request.get("language_code") == "ar"
                         and (reuse or len(images) == 3 and label in {"colour", "wide", "pad"}))
            screen_mode = (request.get("screen_line") is True
                           and request.get("language_code") in ("ar", "en", "ru", "ja", "zh", "ko")
                           and len(images) == 3 and label in {"colour", "tone", "frame"})
            if screen_mode:
                from screen_reader import read_without_detection
                items = read_without_detection(engine, image, request["language_code"])
            elif word_mode or line_mode:
                from arabic_word import rapid_word_items
                items = rapid_word_items(engine, image)
            else:
                items = _parse_rapidocr_output(engine(image), image=image, engine=engine,
                                              language_code=request.get("language_code"))
            result = _result_for_items(label, items, (time.perf_counter() - started) * 1000.0)
            if screen_mode:
                result["screen_line"] = True
                if (request.get("single_line_first") is True and not results and label == "colour"
                        and request["language_code"] != "ar" and result["confidence"] >= .94):
                    from screen_reader import analyze, confident_original
                    if confident_original(result, request["language_code"], analyze(image)):
                        result["early_line"] = True
                        return [result]
            if word_mode:
                result["word_mode"] = True
            if line_mode:
                result["line_mode"] = True
            results.append(result)
        except Exception as exc:
            results.append({"label": label, "text": "", "error": f"{type(exc).__name__}: {exc}"})
    return results


def _recognize_easyocr(request):
    with _easyocr_reader(request) as reader:
        return _read_easyocr_images(reader, request.get('images') or [])


@contextlib.contextmanager
def _easyocr_reader(request, *, codes=None, recognizer=True):
    root_dir = request.get("root_dir") or ""
    model_dir = os.path.join(root_dir, "models")
    marker = Path(root_dir) / 'runtime/COMPONENT.json'
    managed = marker.is_file() and json.loads(marker.read_bytes()).get('component') == 'ocr.easyocr'
    if managed:
        _configure_easyocr_cpu()
        receipt_path = Path(root_dir)/'receipt.json'
        if receipt_path.is_file():
            aliases = json.loads(receipt_path.read_bytes()).get('sdk_codes',{})
            codes = [aliases.get(code,code) for code in (codes or request.get('language_codes') or ['en'])]
    easyocr = importlib.import_module('easyocr')
    if managed and getattr(easyocr,'__version__','') == '1.7.2':
        from easyocr_models import TAMIL_ALPHABET_FIX
        config = importlib.import_module('easyocr.config')
        tamil = config.recognition_models['gen1']['tamil_g1']
        if tamil['md5sum'] != TAMIL_ALPHABET_FIX['model_md5']:
            raise RuntimeError('Tamil model changed; review its alphabet before approval')
        tamil['characters'] = TAMIL_ALPHABET_FIX['characters']
    with tempfile.TemporaryDirectory(prefix='clickntranslate_easyocr_', dir=request.get('work_dir')) as work:
        if managed:
            user_network_dir = str(Path(work)/'user_network')
            os.environ['TORCH_HOME'] = str(Path(work)/'torch')
        else:
            user_network_dir = os.path.join(root_dir, 'user_network')
        os.makedirs(model_dir, exist_ok=True)
        os.makedirs(user_network_dir, exist_ok=True)
        reader = easyocr.Reader(list(codes or request.get('language_codes') or ['en']),
            gpu=False, model_storage_directory=model_dir, user_network_directory=user_network_dir,
            download_enabled=False if managed else bool(request.get('allow_download', False)),
            recognizer=recognizer, verbose=False)
        try:
            yield reader
        finally:
            del reader
            gc.collect()


def _configure_easyocr_cpu():
    global _EASYOCR_CPU_CONFIGURED
    torch = importlib.import_module('torch')
    if not _EASYOCR_CPU_CONFIGURED:
        torch.set_num_threads(min(4, os.cpu_count() or 1))
        torch.set_num_interop_threads(1)
        _EASYOCR_CPU_CONFIGURED = True
    return torch


def _read_easyocr_images(reader, images):
    numpy = importlib.import_module("numpy")
    results = []
    for image_request in images:
        label = str(image_request.get("label") or "image")
        try:
            with Image.open(image_request["path"]) as opened:
                image = opened.convert("RGB").copy()
            started = time.perf_counter()
            output = reader.readtext(numpy.array(image), detail=1, paragraph=False)
            results.append(
                _result_for_items(label, _parse_easyocr_output(output), (time.perf_counter() - started) * 1000.0)
            )
        except Exception as exc:
            results.append({"label": label, "text": "", "error": f"{type(exc).__name__}: {exc}"})
    return results


def _validate_easyocr(request):
    from easyocr_models import PROBE_CODES, MODEL_FILES
    torch = _configure_easyocr_cpu()
    torchvision = importlib.import_module('torchvision')
    if torch.version.cuda is not None or (sys.platform != 'darwin' and '+cpu' not in torch.__version__):
        raise RuntimeError('Managed EasyOCR requires the declared CPU-only Torch runtime')
    # Loading torchvision alone does not verify its compiled operator ABI.
    torchvision.ops.nms(torch.tensor([[0.,0.,10.,10.]]), torch.tensor([1.]), .5)
    groups = request.get('groups', [])
    root = Path(request['root_dir'])/'models'
    expected = {'craft_mlt_25k.pth', *(MODEL_FILES[group] for group in groups)}
    if {p.name for p in root.glob('*.pth')} != expected:
        raise RuntimeError('EasyOCR models differ from the selected plan')
    with tempfile.TemporaryDirectory(prefix='clickntranslate_easyocr_probe_', dir=request.get('work_dir')) as work:
        path = Path(work)/'probe.png'
        probe = Image.new('RGB',(500,100),'white')
        ImageDraw.Draw(probe).text((20,20),'TEST 123',fill='black',font_size=40)
        probe.save(path)
        for group in groups:
            codes = [PROBE_CODES[group]]
            if codes != ['en']:
                codes.append('en')
            try:
                with _easyocr_reader(request,codes=codes) as reader:
                    result = _read_easyocr_images(reader,[{'path':str(path),'label':group}])[0]
                    if result.get('error') or not result.get('text'):
                        raise RuntimeError('empty or invalid OCR result')
            except Exception as error:
                raise RuntimeError(f'EasyOCR {group}: {error}') from error
        if not groups:
            with _easyocr_reader(request,codes=['en'],recognizer=False) as reader:
                reader.detect(importlib.import_module('numpy').array(probe))
    return {'validated':groups, 'torch':torch.__version__, 'cuda':torch.version.cuda,
            'dll_runtime':_PRIVATE_DLL_RUNTIME, 'error':''}


def run_request(request):
    engine = str(request.get("engine") or "").lower()
    _configure_runtime(str(request.get("root_dir") or ""))
    action = request.get("action") or "recognize"
    if action == 'prepare':
        if engine != 'rapidocr':
            return {'prepared': False, 'available': False, 'error': ''}
        # Initialize only this selected model on a tiny private test image.
        # No screen/clipboard access, downloads, or other language models.
        _recognize_rapidocr(dict(request, images=[]))
        return {'prepared': True, 'available': True, 'error': ''}
    if action == "import":
        if engine == "rapidocr":
            _rapidocr_class()
        elif engine == "easyocr":
            importlib.import_module("easyocr")
        else:
            raise ValueError(f"Unknown OCR engine: {engine}")
        return {"available": True, "error": ""}
    if action == 'validate' and engine == 'rapidocr':
        # Exercise detector, orientation and every recognizer before committing
        # an installation. RapidOCR 3 initializes models lazily, so importing or
        # constructing the engine alone cannot verify its native dependencies.
        probe = Image.new('RGB', (240, 64), 'white')
        ImageDraw.Draw(probe).text((12, 12), 'OCR 123', fill='black', font_size=28)
        for code in ('en', 'ru', 'ar', 'zh', 'es'):
            instance = _rapidocr_engine(dict(request, language_code=code))
            _exercise_rapidocr(instance, probe)
        return {'available': True, 'error': '', 'dll_runtime': _PRIVATE_DLL_RUNTIME}
    if action == 'validate' and engine == 'easyocr':
        return _validate_easyocr(request)
    if engine == "rapidocr":
        return {"results": _recognize_rapidocr(request), "error": ""}
    if engine == "easyocr":
        return {"results": _recognize_easyocr(request), "error": ""}
    raise ValueError(f"Unknown OCR engine: {engine}")


def _retention(request, message, memory, pressure):
    """Return (retain, temporary). Never hold a page result under pressure."""
    if request.get('engine') != 'rapidocr' or memory is None or memory > 384 * 1024**2:
        return False, False
    if not pressure():
        return True, False
    if (sys.platform == 'win32' and message.get('selection') is True
            and request.get('action') == 'recognize' and request.get('images')
            and any(request.get(flag) is True for flag in ('screen_line', 'arabic_line', 'arabic_word'))
            and not pressure(critical=True)):
        return True, True
    return False, False


def serve():
    """No preload: receive the first real request before constructing a model.

    EOF from the owning parent is observed even during native inference. This
    avoids orphaned model processes and lets the OS release the child's lease.
    There is no timer/polling loop when the application has never used OCR.
    """
    global _SERVING
    from worker_lease import shared_lease, resident_bytes, memory_pressure_high
    from ocr_lifecycle import IdleLifetime, PRESSURE_INTERVAL
    lifetime = IdleLifetime(IDLE_SECONDS)
    incoming = queue.Queue(maxsize=2)
    output = sys.stdout
    _SERVING = True

    def read_message():
        line = sys.stdin.buffer.readline(16385)
        if not line:
            os._exit(0)
        if len(line) > 16384 or not line.endswith(b'\n'):
            os._exit(2)
        return json.loads(line)

    def receive():
        while True:
            try:
                message = read_message()
                if message.get('control') == 'retention':
                    lifetime.pin(message.get('pinned', False))
                    # One coalesced wakeup interrupts a previously pinned wait.
                    if incoming.empty():
                        incoming.put_nowait({'control': 'wake'})
                else:
                    incoming.put_nowait(message)
            except (ValueError, queue.Full):
                os._exit(2)

    def send(payload):
        output.write(json.dumps(payload, ensure_ascii=False) + '\n')
        output.flush()

    with shared_lease(os.environ.get('CLICKNTRANSLATE_OCR_LEASE', '')):
        # Some Windows NumPy/OpenBLAS builds deadlock in DLL initialization
        # while another thread is blocked reading CRT stdin. Initialize on
        # the first actual request before starting that reader, never ahead
        # of user demand. The owner's Windows Job covers parent death here.
        try:
            release_at = None
            reader_started = False
            if os.name != 'nt':
                threading.Thread(target=receive, name='OCR-owner', daemon=True).start()
                reader_started = True
            send({'protocol': WORKER_PROTOCOL})
            while True:
                try:
                    remaining = lifetime.remaining()
                    timeout = PRESSURE_INTERVAL if remaining is None else min(remaining, PRESSURE_INTERVAL)
                    if release_at is not None:
                        timeout = release_at - time.monotonic()
                        if timeout <= 0:
                            return 0
                    message = incoming.get(timeout=timeout) if reader_started else read_message()
                except queue.Empty:
                    if release_at is not None or lifetime.remaining() == 0 or memory_pressure_high():
                        return 0
                    continue
                if message.get('control') == 'wake':
                    continue
                lifetime.pin(message.get('pinned', False))
                try:
                    path = Path(message['path'])
                    if path.stat().st_size > 2 * 1024 * 1024:
                        raise ValueError('OCR request exceeds the protocol limit')
                    request = json.loads(path.read_text(encoding='utf-8'))
                    if request.get('action') not in ('recognize', 'prepare') or request.get('allow_download'):
                        raise ValueError('Resident OCR accepts only explicit local requests')
                    with contextlib.redirect_stdout(sys.stderr):
                        payload = run_request(request)
                    memory = resident_bytes()
                    retain, temporary = _retention(request, message, memory, memory_pressure_high)
                    release_at = time.monotonic() + 0.5 if temporary else None
                    lifetime.touch()
                except Exception as error:
                    temporary = False
                    payload, retain, memory = {'error': f'{type(error).__name__}: {error}'}, False, None
                send({'id': message['id'], 'result': payload, 'retain': retain,
                      'temporary': temporary, 'resident_bytes': memory})
                if not retain:
                    return 0
                if not reader_started:
                    threading.Thread(target=receive, name='OCR-owner', daemon=True).start()
                    reader_started = True
        finally:
            # This read-only child has no user state to flush; every reply was
            # already flushed. Keep the OS lease handle until *all* native
            # threads have stopped, rather than releasing it before Python's
            # slow model destructors. OS process exit releases the lease.
            os._exit(0)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if argv == ['--serve']:
        return serve()
    if not argv:
        print(json.dumps({"error": "OCR worker request file is required."}))
        return 2
    try:
        with open(argv[0], "r", encoding="utf-8") as request_file:
            request = json.load(request_file)
        with contextlib.redirect_stdout(sys.stderr):
            payload = run_request(request)
        print(json.dumps(payload, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(
            json.dumps(
                {
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                },
                ensure_ascii=False,
            )
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
