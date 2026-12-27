"""Cloud recognition runs off the GUI thread; stale sessions are ignored by OCR."""
from PyQt5.QtCore import QThread, pyqtSignal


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
        # Only a running dynamic region opts into one-frame reuse.
        self.live_region = False
        self.previous_frame = None
        self.frame_key = None

    def cancel(self):
        self.requestInterruption()

    def _recognize(self):
        from api_providers import cache_identity, recognize
        if self.live_region and self.image.mode == 'RGB' and self.image.width * self.image.height <= 16_000_000:
            # Hash the original pixels off the GUI thread. The downsampled
            # motion detector alone cannot distinguish small text edits.
            import hashlib
            from translater import _check_translation_cancelled
            digest = hashlib.sha256()
            width, height = self.image.size
            rows = max(1, 1_048_576 // max(1, 3 * width))
            for top in range(0, height, rows):
                _check_translation_cancelled(self.isInterruptionRequested)
                band = self.image if rows >= height else self.image.crop((0, top, width, min(height, top + rows)))
                digest.update(band.tobytes())
            connection = cache_identity(self.provider, self.config)
            self.frame_key = (connection, self.image.size, digest.digest(), self.source, self.target,
                              self.config.get('ocr_join_paragraphs', True) is True)
            if self.previous_frame and self.previous_frame[0] == self.frame_key:
                return self.previous_frame[1]
        result = recognize(self.provider, self.image, self.source, self.target,
                           self.config, self.isInterruptionRequested)
        if self.frame_key and self.frame_key[0] != cache_identity(self.provider, self.config):
            self.frame_key = None  # Key changed while the request was in flight.
        return result

    def run(self):
        from api_providers import VisionResult, display_error
        from translater import translate_text, TranslationCancelledError
        try:
            result = self._recognize()
            if self.target and result.source.strip() and result.translation is None:
                # Keep the captured destination, model and history preference
                # even if the user edits the connection while OCR is running.
                translation = translate_text(result.source, self.source, self.target,
                    request_config=self.config, cancel_callback=self.isInterruptionRequested)
                result = VisionResult(result.source, translation)
            if not self.isInterruptionRequested():
                self.result_ready.emit(result)
        except TranslationCancelledError:
            pass
        except Exception as error:
            if not self.isInterruptionRequested():
                self.failed.emit(display_error(error, self.config.get('interface_language', 'en')))
