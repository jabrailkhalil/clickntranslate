"""Cloud recognition runs off the GUI thread; stale sessions are ignored by OCR."""
from PyQt5.QtCore import QThread, pyqtSignal


def recognize_frame(worker, provider, image, source, target, config, cancel, *, regions=False):
    """Reuse only a pixel-identical frame from the same live OCR session."""
    from api_providers import cache_identity, recognize, recognize_regions
    from translater import TranslationCancelledError, _check_translation_cancelled
    _check_translation_cancelled(cancel)
    read = recognize_regions if regions else recognize
    if not getattr(worker, 'live_region', False) or image.mode != 'RGB' or image.width * image.height > 16_000_000:
        return read(provider, image, source, target, config, cancel)

    # Hash original pixels off the GUI thread. The downsampled motion
    # detector alone cannot distinguish small text edits.
    import hashlib
    digest = hashlib.sha256()
    width, height = image.size
    rows = max(1, 1_048_576 // max(1, 3 * width))
    for top in range(0, height, rows):
        _check_translation_cancelled(cancel)
        band = image if rows >= height else image.crop((0, top, width, min(height, top + rows)))
        digest.update(band.tobytes())
    _check_translation_cancelled(cancel)
    connection = cache_identity(provider, config)
    request = (connection, source, target, regions, config.get('ocr_join_paragraphs', True) is True)
    key = (request, image.size, digest.digest())
    previous = worker.previous_frame
    worker.previous_frame = None
    # A key without a result is the first empty read. Confirm it independently.
    worker.same_frame = previous is not None and previous[0] == key
    if previous is not None and previous[1] is not None:
        # Keep the second entry only in region mode. Empty results must
        # never be confirmed by an out-of-order match.
        alternate = getattr(worker, 'alternate_frame', None)
        if not regions and not worker.same_frame:
            worker.alternate_frame = previous
        if worker.same_frame:
            worker.frame_key = key
            return previous[1]
        if not regions and alternate and alternate[0] == key and alternate[1] is not None:
            worker.frame_key = key
            return alternate[1]
    result = read(provider, image, source, target, config, cancel)
    _check_translation_cancelled(cancel)
    if connection != cache_identity(provider, config):
        raise TranslationCancelledError('Live OCR connection changed')
    worker.frame_key = key
    return result


def retry_delay(error):
    """Rate-limit automatic capture only. A manual operation stays independent."""
    status = getattr(error, 'status_code', None)
    if status in {401, 403}:
        return 60
    if status == 429:
        delay = getattr(error, 'retry_after', None)
        return 30 if delay is None else min(86400, max(1, delay))
    return 0


class ApiOCRWorker(QThread):
    result_ready = pyqtSignal(object)
    failed = pyqtSignal(str)
    status_update = pyqtSignal(str)

    def __init__(self, provider, image, source, target, config):
        super().__init__()
        import copy
        self.provider, self.image = provider, image.copy()
        self.source, self.target = source, target
        self.config = copy.deepcopy(config)
        # Only live capture opts into exact frame reuse.
        self.live_region = False
        self.previous_frame = self.alternate_frame = None
        self.frame_key = None
        self.cancel_requested = False
        self.retry_after = 0

    def cancel(self):
        # QThread ignores requestInterruption() before start().
        self.cancel_requested = True
        self.requestInterruption()

    def _is_cancelled(self):
        return self.cancel_requested or self.isInterruptionRequested()

    def run(self):
        from api_providers import VisionResult, display_error
        from translater import translate_text, TranslationCancelledError
        try:
            result = recognize_frame(self, self.provider, self.image, self.source, self.target,
                                     self.config, self._is_cancelled)
            if self._is_cancelled():
                return
            if self.target and result.source.strip() and result.translation is None:
                # Keep the captured destination, model and history preference
                # even if the user edits the connection while OCR is running.
                translation = translate_text(result.source, self.source, self.target,
                    request_config=self.config, cancel_callback=self._is_cancelled)
                result = VisionResult(result.source, translation)
            if not self._is_cancelled():
                self.result_ready.emit(result)
        except TranslationCancelledError:
            pass
        except Exception as error:
            if not self._is_cancelled():
                self.retry_after = retry_delay(error)
                self.failed.emit(display_error(error, self.config.get('interface_language', 'en')))
