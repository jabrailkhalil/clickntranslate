"""One optional, offline peer for manual single-line recognition."""
import asyncio
import logging
import sys
import unicodedata


def _normalized(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())


def _windows(image, language, cancelled):
    import ocr
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        return ''  # Never block the application's asynchronous event loop.
    installed = ocr._get_available_windows_ocr_language_tags()
    if not any(tag.lower().split('-')[0] == language for tag in installed):
        return ''
    engine = ocr._get_windows_ocr_engine(ocr.windows_ocr_tag(language))
    if engine is None or cancelled():
        return ''
    bmp = ocr.load_image_from_pil(image)
    try:
        result = asyncio.run(ocr.run_ocr_with_engine(bmp, engine))
        if cancelled() or len(result.lines) != 1:
            return ''
        return ocr._windows_ocr_result_to_text(result, join_paragraphs=True)
    finally:
        bmp.close()


def _vision(image, language, cancelled):
    import macos_ocr
    from ocr_text_layout import ocr_text_from_items
    macos_ocr.recognition_languages(language, macos_ocr.supported_languages())
    if cancelled():
        return ''
    items = macos_ocr.recognize_image(image, language, cancel_check=cancelled)
    return ocr_text_from_items(items, join_paragraphs=False) if items else ''


def confirms(image, language, candidate, cancelled):
    """Only agreement can shortcut a fallback. Never inject the peer's text."""
    if language not in ('en', 'ru') or not candidate.strip() or cancelled():
        return False
    read = {'win32': _windows, 'darwin': _vision}.get(sys.platform)
    if read is None or image is None:
        return False
    try:
        result = read(image, language, cancelled)
        return (not cancelled() and len(result.splitlines()) == 1
                and _normalized(result) == _normalized(candidate))
    except Exception as error:
        logging.debug("Local confirmation unavailable (%s)", type(error).__name__)
        return False
