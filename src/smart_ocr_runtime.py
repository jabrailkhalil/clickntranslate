"""Local single-line OCR on a worker thread."""
from __future__ import annotations

import logging
import os
import re
import sys

from smart_ocr import RAPID, TESS, decide, prior_features
from smart_ocr_policy import choose
from smart_ocr_text import line_from_tsv


def _prepare(worker, original, live):
    from screen_reader import analyze
    if live:
        worker.smart_status_strip = False
        worker.smart_fields = None
        if len(worker.pil_variants) != 1 or worker.pil_variants[0][0] != 'game':
            return None
        from game_mode import _qimage_to_pil_rgb
        original = _qimage_to_pil_rgb(original)
        if worker.language_code == 'en':
            from smart_ocr_live import live_fields
            fields = live_fields(original)
            if fields is not None:
                budget = getattr(worker, 'smart_budget', None)
                if budget is not None and not budget.status.allow():
                    return None
                worker.smart_fields = fields
                return original, original.height
            from smart_ocr_chroma import chroma_counter
            separated = chroma_counter(original)
            if separated is not None:
                budget = getattr(worker, 'smart_budget', None)
                if budget is not None and not budget.status.allow():
                    return None
                return separated, original.height
        if original.width > 800:
            return None
    if analyze(original) is None:
        if not live or worker.language_code != 'en':
            return None
        from smart_ocr_live import status_strip
        if not status_strip(original):
            return None
        budget = getattr(worker, 'smart_budget', None)
        if budget is not None and not budget.status.allow():
            return None
        worker.smart_status_strip = True
    if live:
        image = worker.pil_variants[0][1].convert('RGB')
        if worker.smart_status_strip:
            from smart_ocr_live import compact_status_strip
            image = compact_status_strip(image)
        return image, original.height
    return _game_view(original), original.height


def _game_view(original):
    from PyQt5.QtGui import QImage
    from game_mode import _prepare_game_ocr_variants
    rgb = original.convert('RGB')
    raw = rgb.tobytes()
    image = QImage(raw, rgb.width, rgb.height, 3 * rgb.width, QImage.Format_RGB888)
    return _prepare_game_ocr_variants(image)[0][1].convert('RGB')


class _ReaderUnavailable(Exception):
    """The chosen route needs an absent local model. Delegate to full OCR."""


def _rapid_config(lang):
    import ocr
    from component_runtime import managed_runtime, smart_ocr_adapter_command
    from rapidocr_models import LANGUAGE_MODELS, asset_path, model_roots
    if lang not in LANGUAGE_MODELS:
        return None
    runtime = managed_runtime('rapidocr')
    if runtime and not smart_ocr_adapter_command(runtime):
        return None
    # Unmanaged workers outside Windows would cold-start on every frame.
    # Resident workers also cannot inherit a developer model override.
    if not runtime and (sys.platform != 'win32' or os.environ.get('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR')):
        return None
    folder = str(runtime['folder']) if runtime else ocr._rapidocr_unmanaged_root()
    roots = model_roots(folder, managed=bool(runtime))
    if not all(asset_path(k, roots) for k in ('det', 'cls', LANGUAGE_MODELS[lang])):
        return None
    if not runtime:
        # A local PP-OCRv5 model set needs the modern backend. Never import
        # it in the application or launch an availability probe.
        if getattr(sys, 'frozen', False):
            if not ocr._native_ocr_worker_command():
                return None
        elif not ocr._python_package_file_present(
                ocr._rapidocr_local_candidate_paths(folder) + sys.path, ('rapidocr',)):
            return None
    return folder, bool(runtime)


def _tess_config(cmd, lang):
    import ocr
    from component_runtime import tesseract_generation
    if not cmd or not tesseract_generation(cmd):
        return None
    code = ocr.tesseract_language_code(lang)
    directory = ocr._configure_installed_tesseract_data(cmd, code)
    if not isinstance(directory, str) or not directory:
        return None
    return cmd, directory, code


def _tess_read(worker, image, lang, config):
    from component_runtime import recognize_tesseract, tesseract_lease
    cmd, directory, code = config
    with tesseract_lease(cmd):
        data = recognize_tesseract(image, cmd, directory, code, 7,
                                   positions=True, cancel_check=worker._is_cancelled)
    return line_from_tsv(data, lang)


def _reader(worker, image, lang):
    """Validate the selected engine first. Resolve a peer only if requested."""
    import ocr
    from component_runtime import managed_runtime
    selected_tess = hasattr(worker, 'tess_cmd')
    rapid = None if selected_tess else _rapid_config(lang)
    tess = _tess_config(worker.tess_cmd, lang) if selected_tess else None
    if not (rapid or tess):
        return None

    def read(engine):
        if engine == RAPID:
            config = rapid or _rapid_config(lang)
            if not config:
                raise _ReaderUnavailable
            folder, managed = config
            response = ocr._call_native_ocr_worker(
                dict(action='recognize', engine='rapidocr', language_code=lang,
                     allow_download=False, root_dir=folder, component_models_only=managed,
                     smart_line=1, check_counter=worker.context == 'game-continuous'),
                [('smart-line', image)], cancel_check=worker._is_cancelled,
                reuse_only=selected_tess)
            results = response.get('results') or []
            if (len(results) != 1 or results[0].get('smart_line') != 1 or
                    results[0].get('error') or results[0].get('label') != 'smart-line'):
                raise RuntimeError('RapidOCR single-line response unavailable')
            return results[0]['text'], results[0]['confidence']
        config = tess
        if config is None:
            # Only an app-managed generation can serve as a peer. Do not
            # scan the system for an unrelated Tesseract installation.
            try:
                runtime = managed_runtime('tesseract')
                config = runtime and _tess_config(runtime['command'][0], lang)
            except Exception as error:
                # Broken installation metadata is an unavailable reader,
                # not a failed optional transcription of a valid line.
                raise _ReaderUnavailable from error
        if not config or worker._is_cancelled():
            raise _ReaderUnavailable
        return _tess_read(worker, image, lang, config)
    return read


def _mac_tess_line(worker, image, lang):
    from smart_ocr_platform import confirms
    config = _tess_config(worker.tess_cmd, lang)
    if not config or worker._is_cancelled():
        return False
    text, _ = _tess_read(worker, image, lang, config)
    if not confirms(image, lang, text, worker._is_cancelled):
        return False
    if not worker._is_cancelled():
        worker.result_ready.emit(text)
    return True


def _track_view(part, *, percentage=False):
    """Retain antialiasing and the entire field, including signs and decimal points."""
    from PIL import ImageOps
    ink = ImageOps.autocontrast(part.convert('L'))
    border = max(1, part.height // 12)
    if percentage:
        # Keep the effective line height stable when a capture edge moves.
        # The threshold guides padding only. Never clip a faint sign or dot.
        box = ink.point([0] * 140 + [255] * 116).getbbox()
        if box:
            x0, y0, x1, y1 = box
            margin = round((y1 - y0) / 2)
            gaps = (x0, y0, part.width - x1, part.height - y1)
            border = tuple(max(0, margin - gap) for gap in gaps)
    return ImageOps.expand(ink, border=border, fill=0).convert('RGB')


def _read_fields(worker, image, fields):
    """Use the same panel interior as the geometry check and isolate progress fields."""
    from smart_ocr_live import field_reading
    parts = [image.crop(fields.interior) if fields.interior else image]
    if fields.split:
        left, right = fields.split
        parts = (image.crop((0, 0, left, image.height)),
                 image.crop((right, 0, image.width, image.height)))
    results = []
    for index, part in enumerate(parts):
        if worker._is_cancelled():
            return True
        if fields.split:
            part = _track_view(part, percentage=index == 1)
        reader = _reader(worker, part, 'en')
        if reader is None:
            return False
        results.append(reader(RAPID))
    if worker._is_cancelled():
        return True
    text = field_reading(fields, results)
    budget = getattr(worker, 'smart_budget', None)
    if budget is not None:
        budget.status.record(text is None)
    if text is None:
        return False
    if not worker._is_cancelled():
        worker.result_ready.emit(text)
    return True


def try_smart(worker, original):
    """False delegates to the original worker. Never publish late results."""
    if worker._is_cancelled():
        return True
    lang = worker.language_code
    # Transfer to full application workers is tested only for these languages.
    if lang not in ('en', 'ru') or worker.context not in ('primary', 'game-continuous'):
        return False
    live = worker.context == 'game-continuous'
    if sys.platform == 'darwin' and (live or not getattr(worker, 'tess_cmd', None)):
        return False
    from worker_lease import memory_pressure_high
    if memory_pressure_high():
        return False
    pair = _prepare(worker, original, live)
    if pair is None:
        return False
    if worker._is_cancelled():
        return True
    image, height = pair
    if sys.platform == 'darwin':
        # The Windows RapidOCR SDK adapter does not run on macOS. Pair the
        # selected, managed Tesseract with Vision and require agreement.
        return _mac_tess_line(worker, image, lang)
    if live and getattr(worker, 'smart_fields', None):
        return _read_fields(worker, image, worker.smart_fields)
    if live and lang == 'en':
        from smart_ocr_chroma import ChromaCounter, chroma_reading
        if isinstance(image, ChromaCounter):
            read = _reader(worker, image.image, lang)
            if worker._is_cancelled():
                return True
            if read is None:
                return False
            text = chroma_reading(image, *read(RAPID))
            if worker._is_cancelled():
                return True
            budget = getattr(worker, 'smart_budget', None)
            if budget is not None:
                budget.status.record(text is None)
            if text is None:
                return False
            worker.result_ready.emit(text)
            return True
    read = _reader(worker, image, lang)
    if read is None:
        return False
    if live and getattr(worker, 'smart_status_strip', False):
        from smart_ocr_live import try_status_strip
        return try_status_strip(worker, read)
    base = prior_features(image, lang, height)
    first = None
    decision = None

    def live_read(engine):
        nonlocal first
        values = read(engine)
        if first is None:
            first = (values[0] or '').strip()
        return values

    try:
        if not live:
            return _manual_line(worker, image, lang, base, read)
        decision = choose(base, lang, live_read, live=True, cancelled=worker._is_cancelled)
        if decision is None:
            return True
        text = decision.result.text
    except _ReaderUnavailable:
        # A required local reader was not installed. Keep the original route.
        return worker._is_cancelled()
    except Exception as error:
        if worker._is_cancelled():
            return True
        if not first:
            raise
        # A failed second call must not discard a valid initial transcription.
        logging.debug('Optional OCR check failed (%s)', type(error).__name__)
        text = first
    from smart_ocr_live import needs_full_read
    veto = not text or needs_full_read(text, first)
    if (not veto and lang == 'en' and decision is not None and decision.result.engine == RAPID
            and not worker._is_cancelled()):
        from smart_ocr_live import review_compact_counter
        from game_mode import _qimage_to_pil_rgb

        def reread(view):
            if worker._is_cancelled():
                return '', 0.
            reader = _reader(worker, view, lang)
            return reader(RAPID) if reader is not None else ('', 0.)

        text = review_compact_counter(text, decision.result.confidence,
                                      lambda: _qimage_to_pil_rgb(original), reread)
        veto = not text
    budget = getattr(worker, 'smart_budget', None)
    if budget is not None:
        budget.record(veto)
    if veto:
        return False
    if not worker._is_cancelled():
        worker.result_ready.emit(text)
    return True


def _manual_line(worker, image, lang, base, read):
    # At most one extra line check before returning to the user's
    # ordinary full worker. Preserve boundaries between digits and units.
    pick = decide(base, lang, read, strategy='single', cancelled=worker._is_cancelled)
    if pick is None:
        return True
    value = pick.result
    # A bar can be a caret, a column divider or the letter I. Preserve
    # the user's complete recognition path for such lines, even when
    # the line reader is confident.
    if '|' in value.text or '¦' in value.text:
        return False
    if value.quality < .85 or any(
            (a.isdigit() and b.isalpha()) or (a.isalpha() and b.isdigit())
            for a, b in zip(value.text, value.text[1:])):
        if (lang == 'en' and re.search(r'[a-zA-Z][Il1][a-zA-Z]', value.text)
                and value.engine == RAPID):
            # WinRT and the rapid line reader may both confuse a thin
            # vertical stroke with l. Require the independent local reader.
            if worker._is_cancelled():
                return True
            spelling, _ = read(TESS)
            if spelling != value.text:
                return False
        else:
            from smart_ocr_platform import confirms
            if not confirms(image, lang, value.text, worker._is_cancelled):
                return False
    if not worker._is_cancelled():
        worker.result_ready.emit(value.text)
    return True
