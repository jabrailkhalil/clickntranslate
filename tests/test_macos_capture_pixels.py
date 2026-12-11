"""Compare a candidate fast path to AppKit on generated CGImages only.

No display, window capture, permission check or screen recording is involved.
"""
import gc
from statistics import median
import struct
import sys
import time
from types import SimpleNamespace

import pytest
from PyQt5.QtGui import QImage


def _direct_screen_image(image, density):
    """Candidate for opaque sRGB screen pixels. Leave all other formats to AppKit."""
    import objc
    import Quartz as cg
    if sys.byteorder != 'little' or cg.CGImageGetBitsPerComponent(image) != 8 or cg.CGImageGetBitsPerPixel(image) != 32:
        return None
    flags = cg.CGImageGetBitmapInfo(image)
    opaque = cg.kCGBitmapByteOrder32Little | cg.kCGImageAlphaNoneSkipFirst
    alpha = cg.kCGBitmapByteOrder32Little | cg.kCGImageAlphaPremultipliedFirst
    if flags not in (opaque, alpha):
        return None
    space = cg.CGImageGetColorSpace(image)
    if space is None or cg.CGColorSpaceCopyName(space) != cg.kCGColorSpaceSRGB:
        return None
    if cg.CGImageGetUTType(image) or cg.CGImageGetDecode(image) is not objc.NULL:
        return None
    width, height = cg.CGImageGetWidth(image), cg.CGImageGetHeight(image)
    stride = cg.CGImageGetBytesPerRow(image)
    if min(width, height) <= 0 or stride < width * 4 or stride % 4:
        return None
    data = cg.CGDataProviderCopyData(cg.CGImageGetDataProvider(image))
    if data is None:
        return None
    pixels = bytes(data)
    if len(pixels) != stride * height:
        return None
    if flags == alpha and pixels[3::4].count(255) != stride * height // 4:
        return None
    # Copy to owned, tightly packed pixels before leaving the native pool.
    result = QImage(pixels, width, height, stride, QImage.Format_RGB32).copy()
    if result.isNull():
        return None
    result.setDevicePixelRatio(density)
    return result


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


@pytest.mark.parametrize('bad', ['none', 'missing', 'short', 'long', 'stride', 'decode', 'encoded', 'alpha', 'p3', 'hdr'])
def test_direct_candidate_never_reinterprets_noncanonical_pixels(monkeypatch, bad):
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
    monkeypatch.setitem(sys.modules, 'objc', SimpleNamespace(NULL=null))
    result = _direct_screen_image(object(), 1.5)
    if bad == 'none':
        _check_markers(result, 1.5)
    else:
        assert result is None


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
