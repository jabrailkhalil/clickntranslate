"""Offline Apple Vision OCR with the same geometry contract as other engines."""

from functools import lru_cache
import io
import math

from ocr_text_layout import order_ocr_items


@lru_cache(maxsize=1)
def supported_languages():
    import objc
    import Vision
    with objc.autorelease_pool():
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        languages, error = request.supportedRecognitionLanguagesAndReturnError_(None)
        if error:
            raise RuntimeError(str(error))
        return tuple(str(language) for language in languages or ())


def localized_languages(interface_language):
    """Present the exact recognition locales supplied by this version of Vision."""
    from Foundation import NSLocale
    from languages import get_language

    locale = NSLocale.localeWithLocaleIdentifier_(interface_language)
    for tag in supported_languages():
        name = locale.localizedStringForLocaleIdentifier_(tag)
        if not name or name == tag:
            language = get_language(tag.split('-')[0])
            name = language.display_name(interface_language) if language else tag
            if language and tag.lower() != language.code:
                name = f'{name} ({tag})'
        yield tag, str(name)


def language_codes():
    # Language availability depends on macOS, not on an invented fixed list.
    from languages import LANGUAGES as APP_LANGUAGES
    supported = {tag.split("-")[0].lower() for tag in supported_languages()}
    return [language.code for language in APP_LANGUAGES if language.code.split("-")[0] in supported]


def recognition_languages(code, supported):
    code = str(code or "auto").lower()
    if code in {"auto", "universal"}:
        return []
    matches = [tag for tag in supported if tag.lower() == code or tag.split("-")[0].lower() == code]
    if not matches:
        raise ValueError(f"Apple Vision on this macOS version does not support OCR language {code!r}.")
    english = next((tag for tag in supported if tag.startswith("en-")), None)
    return matches[:1] + ([english] if english and english not in matches[:1] else [])


def pixel_box(rect, width, height):
    """Vision uses a lower-left origin; OCR layout uses top-left pixel corners."""
    x, y = rect.origin.x, rect.origin.y
    w, h = rect.size.width, rect.size.height
    if not all(math.isfinite(value) for value in (x, y, w, h)):
        return None
    left, top = max(0.0, x * width), max(0.0, (1.0 - y - h) * height)
    right, bottom = min(float(width), (x + w) * width), min(float(height), (1.0 - y) * height)
    if right <= left or bottom <= top:
        return None
    return [[left, top], [right, top], [right, bottom], [left, bottom]]


def recognize_image(image, language="auto", *, cancel_check=None):
    if cancel_check and cancel_check():
        return []
    import objc
    import Foundation
    import Vision
    languages = recognition_languages(language, supported_languages())
    if cancel_check and cancel_check():
        return []
    with objc.autorelease_pool():
        # This is an in-memory handoff. Fast lossless encoding avoids both
        # a copy of an already RGB frame and heavy compression per frame.
        with io.BytesIO() as stream:
            frame = image if image.mode == 'RGB' else image.convert('RGB')
            frame.save(stream, format='PNG', compress_level=1)
            del frame
            if cancel_check and cancel_check():
                return []
            payload = stream.getvalue()
            data = Foundation.NSData.dataWithBytes_length_(payload, len(payload))
            del payload
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        request.setUsesLanguageCorrection_(True)
        if languages:
            request.setRecognitionLanguages_(languages)
        else:
            request.setAutomaticallyDetectsLanguage_(True)
        handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, {})
        if cancel_check and cancel_check():
            return []
        succeeded, error = handler.performRequests_error_([request], None)
        if cancel_check and cancel_check():
            return []
        if not succeeded or error:
            raise RuntimeError(str(error or "Apple Vision recognition failed."))
        items = []
        for observation in request.results() or ():
            if cancel_check and cancel_check():
                return []
            candidates = observation.topCandidates_(1)
            if not candidates:
                continue
            candidate = candidates[0]
            text = str(candidate.string()).strip()
            if text:
                items.append((pixel_box(observation.boundingBox(), *image.size), text, float(candidate.confidence())))
        return order_ocr_items(items)
