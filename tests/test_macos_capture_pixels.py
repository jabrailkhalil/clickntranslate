"""Compare direct screen conversion to AppKit on generated CGImages only.

No display, window capture, permission check or screen recording is involved.
"""
import gc
from contextlib import nullcontext
from statistics import median
import struct
import sys
import time
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5.QtCore import QBuffer, QIODevice
from PyQt5.QtGui import QImage

import macos_capture
from macos_capture import _direct_screen_image
import macos_desktop


def _png_reference(image, density):
    from AppKit import NSBitmapImageRep, NSBitmapImageFileTypePNG
    bitmap = NSBitmapImageRep.alloc().initWithCGImage_(image)
    data = bitmap.representationUsingType_properties_(NSBitmapImageFileTypePNG, {})
    assert data is not None
    result = QImage.fromData(bytes(data), 'PNG')
    assert not result.isNull()
    result.setDevicePixelRatio(density)
    return result


def _native_image(payload, flags, *, width=6, height=6, bits=8, space=None):
    import Quartz as cg
    colors = cg.CGColorSpaceCreateWithName(space or cg.kCGColorSpaceSRGB)
    assert colors is not None
    provider = cg.CGDataProviderCreateWithCFData(payload)
    assert provider is not None and len(payload) % height == 0
    return cg.CGImageCreate(width, height, bits, 4 * bits, len(payload) // height,
                            colors, flags, provider, None, False, cg.kCGRenderingIntentDefault)


# The provider stores B, G, R, A bytes. These expected RGBA values are specified
# independently so a swapped red/blue channel or a flipped image cannot pass.
_COLORS = ((233, 131, 11, 255), (71, 81, 251, 255), (39, 19, 105, 255),
           (10, 239, 5, 255), (255, 255, 255, 255), (0, 0, 0, 255))
_BGRA = ((11, 131, 233), (251, 81, 71), (105, 19, 39),
         (5, 239, 10), (255, 255, 255), (0, 0, 0))


def _markers(alpha, padded):
    rows = []
    for row in range(6):
        data = b''.join(bytes((*_BGRA[(x + row) % 6], alpha)) for x in range(6))
        rows.append(data + (b'\xff\x00\xff\xff' * 2 if padded else b''))
    return b''.join(rows)


def _check_markers(image, density):
    assert image is not None and image.width() == image.height() == 6
    assert image.devicePixelRatioF() == density
    rgba = image.convertToFormat(QImage.Format_RGBA8888)
    for y in range(6):
        for x in range(6):
            assert rgba.pixelColor(x, y).getRgb() == _COLORS[(x + y) % 6]


def _mock_cg_frame(monkeypatch, bad):
    null = object()
    payload = _markers(255, True)
    data = {'short': payload[:-1], 'long': payload + b'X', 'missing': None,
            'alpha': _markers(127, True)}.get(bad, payload)
    quartz = SimpleNamespace(
        kCGColorSpaceSRGB='sRGB', kCGImageAlphaNoneSkipFirst=6,
        kCGBitmapByteOrder32Little=0x2000, kCGImageAlphaPremultipliedFirst=2,
        CGImageGetBitmapInfo=lambda _: 0x2002,
        CGImageGetColorSpace=lambda _: 'P3' if bad == 'p3' else 'sRGB', CGColorSpaceCopyName=str,
        CGImageGetDecode=lambda _: object() if bad == 'decode' else null,
        CGImageGetUTType=lambda _: 'public.png' if bad == 'encoded' else None,
        CGImageGetBitsPerComponent=lambda _: 16 if bad == 'hdr' else 8,
        CGImageGetBitsPerPixel=lambda _: 32,
        CGImageGetBytesPerRow=lambda _: 23 if bad == 'stride' else 32,
        CGImageGetWidth=lambda _: 6, CGImageGetHeight=lambda _: 6,
        CGImageGetDataProvider=lambda _: data, CGDataProviderCopyData=lambda provider: provider)
    monkeypatch.setitem(sys.modules, 'Quartz', quartz)
    monkeypatch.setitem(sys.modules, 'objc', SimpleNamespace(NULL=null, autorelease_pool=nullcontext))
    return quartz


@pytest.mark.parametrize('bad', ['none', 'missing', 'short', 'long', 'stride', 'decode', 'encoded', 'alpha', 'p3', 'hdr'])
def test_direct_conversion_never_reinterprets_noncanonical_pixels(monkeypatch, bad):
    _mock_cg_frame(monkeypatch, bad)
    result = _direct_screen_image(object(), 1.5)
    if bad == 'none':
        _check_markers(result, 1.5)
    else:
        assert result is None


def _session_for_image(monkeypatch, image, major):
    monkeypatch.setattr(macos_capture.platform, 'mac_ver', lambda: (str(major),))
    monkeypatch.setattr(macos_desktop, 'permission_granted', lambda kind: kind == 'screen')
    session = macos_capture.OverlayCapture()
    monkeypatch.setattr(session, '_capture_sck', mock.Mock(return_value=image))
    monkeypatch.setattr(session, '_capture_window_list', mock.Mock(return_value=image))
    return session


@pytest.mark.parametrize('major', [13, 26])
@pytest.mark.parametrize('case', ['none', 'alpha', 'p3', 'hdr', 'no_bridge', 'cancelled'])
def test_capture_chooses_native_pixels_or_appkit_without_repeating_the_grab(monkeypatch, case, major):
    quartz = _mock_cg_frame(monkeypatch, case)
    image = object()
    session = _session_for_image(monkeypatch, image, major)
    png = QBuffer()
    marker = QImage(2, 2, QImage.Format_RGB32)
    marker.fill(0xff7f0080)
    assert png.open(QIODevice.WriteOnly) and marker.save(png, 'PNG')
    convert = mock.Mock(return_value=png.data())
    bitmap = SimpleNamespace(representationUsingType_properties_=convert)
    monkeypatch.setitem(sys.modules, 'AppKit', SimpleNamespace(
        NSBitmapImageFileTypePNG=7, NSBitmapImageRep=SimpleNamespace(
            alloc=lambda: SimpleNamespace(initWithCGImage_=lambda _: bitmap))))
    if case == 'no_bridge':
        del quartz.CGImageGetDecode
    if case == 'cancelled':
        read = quartz.CGDataProviderCopyData = mock.Mock(side_effect=quartz.CGDataProviderCopyData)
        with pytest.raises(macos_capture.CaptureCancelled):
            session.capture((0, 0, 4, 4), (0, 0, 4, 4), 1.5, cancelled=lambda: read.called)
        convert.assert_not_called()
        assert session._capture_sck.call_count + session._capture_window_list.call_count == 1
        return
    result = session.capture((0, 0, 4, 4), (0, 0, 4, 4), 1.5)
    assert session._capture_sck.call_count == int(major >= 14)
    assert session._capture_window_list.call_count == int(major < 14)
    if case == 'none':
        convert.assert_not_called()
        _check_markers(result, 1.5)
    else:
        convert.assert_called_once_with(7, {})
        assert result.pixelColor(0, 0).getRgb() == (127, 0, 128, 255)
        assert result.devicePixelRatioF() == 1.5


native = pytest.mark.skipif(sys.platform != 'darwin', reason='requires real CoreGraphics and AppKit')


@native
@pytest.mark.parametrize('density', [1., 1.5, 2.])
@pytest.mark.parametrize('padded', [False, True])
@pytest.mark.parametrize('skip', [False, True])
def test_native_color_markers_match_appkit_even_after_releasing_the_provider(density, padded, skip):
    import objc
    import Quartz as cg
    with objc.autorelease_pool():
        alpha = cg.kCGImageAlphaNoneSkipFirst if skip else cg.kCGImageAlphaPremultipliedFirst
        image = _native_image(_markers(0 if skip else 255, padded), cg.kCGBitmapByteOrder32Little | alpha)
        assert image is not None
        reference = _png_reference(image, density)
        direct = _direct_screen_image(image, density)
        del image
    gc.collect()
    _check_markers(reference, density)
    _check_markers(direct, density)


@native
def test_native_translucent_source_preserves_unpremultiplied_colors_via_appkit():
    import objc
    import Quartz as cg
    with objc.autorelease_pool():
        pixels = bytes((0, 0, 85, 85, 170, 170, 0, 170)) * 18
        image = _native_image(pixels, cg.kCGBitmapByteOrder32Little | cg.kCGImageAlphaPremultipliedFirst)
        assert image is not None
        assert _direct_screen_image(image, 2.) is None
        reference = _png_reference(image, 2.)
    assert reference.pixelColor(0, 0).getRgb() == (255, 0, 0, 85)
    assert reference.pixelColor(1, 0).getRgb() == (0, 255, 255, 170)


@native
@pytest.mark.parametrize('kind', ['opaque', 'skip', 'translucent'])
def test_native_session_matches_appkit_through_ocr_preparation(monkeypatch, kind):
    import objc
    import Quartz as cg
    from game_mode import _qimage_to_pil_rgb, game_frame_fingerprint
    with objc.autorelease_pool():
        alpha = cg.kCGImageAlphaNoneSkipFirst if kind == 'skip' else cg.kCGImageAlphaPremultipliedFirst
        data = (bytes((0, 0, 85, 85, 170, 170, 0, 170)) * 18 if kind == 'translucent'
                else _markers(0 if kind == 'skip' else 255, True))
        image = _native_image(data, cg.kCGBitmapByteOrder32Little | alpha)
        session = _session_for_image(monkeypatch, image, 26)
        result = session.capture((0, 0, 3, 3), (0, 0, 3, 3), 2.)
        reference = _png_reference(image, 2.)
    if kind != 'translucent':
        _check_markers(result, 2.)
    assert game_frame_fingerprint(result) == game_frame_fingerprint(reference)
    assert _qimage_to_pil_rgb(result).tobytes() == _qimage_to_pil_rgb(reference).tobytes()


@native
@pytest.mark.parametrize('kind', ['display-p3', 'extended-hdr'])
def test_native_wide_gamut_and_hdr_are_never_treated_as_srgb_bytes(kind):
    import objc
    import Quartz as cg
    with objc.autorelease_pool():
        if kind == 'display-p3':
            flags = cg.kCGBitmapByteOrder32Little | cg.kCGImageAlphaPremultipliedFirst
            image = _native_image(_markers(255, False), flags, space=cg.kCGColorSpaceDisplayP3)
        else:
            flags = cg.kCGBitmapFloatComponents | cg.kCGBitmapByteOrder32Little | cg.kCGImageAlphaPremultipliedLast
            image = _native_image(struct.pack('<ffff', 1.5, .25, .75, 1.) * 36, flags, bits=32,
                                  space=cg.kCGColorSpaceExtendedLinearSRGB)
            if image is None:
                pytest.skip('floating-point CGImage not supported on this runner')
        assert image is not None and _direct_screen_image(image, 1.) is None


@native
def test_native_opaque_frame_conversion_cost_and_full_image_equivalence(record_property):
    import objc
    import Quartz as cg
    # Use an asymmetric gradient, not a fully compressible solid rectangle.
    width, height = 1280, 720
    row = b''.join(bytes(((x * 31 + 17) % 256, (x * 7) % 239, (x * 3) % 253, 255))
                   for x in range(width))
    payload = b''.join(row[y * 4:] + row[:y * 4] for y in range(height))
    flags = cg.kCGBitmapByteOrder32Little | cg.kCGImageAlphaPremultipliedFirst
    with objc.autorelease_pool():
        image = _native_image(payload, flags, width=width, height=height)
        results = []
        for converter in (_png_reference, _direct_screen_image):
            samples = []
            for _ in range(4):
                with objc.autorelease_pool():
                    start = time.perf_counter()
                    result = converter(image, 2.)
                    samples.append(time.perf_counter() - start)
                    assert result is not None
            record_property(converter.__name__ + '_median_ms', round(1000 * median(samples[1:]), 3))
            rgba = result.convertToFormat(QImage.Format_RGBA8888)
            results.append(rgba.constBits().asstring(rgba.byteCount()))
    assert results[0] == results[1]
