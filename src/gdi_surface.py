"""Single-thread, in-memory Windows GDI text surface. No window or screen DC."""
import ctypes as ct
from ctypes import wintypes as W
from threading import get_ident

from PIL import Image

_SIZE = (512, 128)
_BYTES = 512 * 128 * 4
_FLAGS = 1 | 4 | 32 | 2048 | 131072  # center, vcenter, single line, no prefix, RTL
_P = ct.c_void_p
_I = ct.c_int
_INVALID = _P(-1).value


class _Header(ct.Structure):
    _fields_ = [
        ('size', W.DWORD), ('width', W.LONG), ('height', W.LONG),
        ('planes', W.WORD), ('bpp', W.WORD), ('compression', W.DWORD),
        ('imagesize', W.DWORD), ('xppm', W.LONG), ('yppm', W.LONG),
        ('colours', W.DWORD), ('important', W.DWORD),
    ]


def _bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.argtypes = args
    fn.restype = result
    return fn


_gdi = ct.WinDLL('gdi32', use_last_error=True)
_user = ct.WinDLL('user32', use_last_error=True)
_dc = _bind(_gdi, 'CreateCompatibleDC', _P, _P)
_delete_dc = _bind(_gdi, 'DeleteDC', _I, _P)
_delete = _bind(_gdi, 'DeleteObject', _I, _P)
_select = _bind(_gdi, 'SelectObject', _P, _P, _P)
_dib = _bind(_gdi, 'CreateDIBSection', _P, _P, ct.POINTER(_Header), _I, ct.POINTER(_P), _P, W.DWORD)
_makefont = _bind(_gdi, 'CreateFontW', _P, *([_I] * 13), W.LPCWSTR)
_getface = _bind(_gdi, 'GetTextFaceW', _I, _P, _I, W.LPWSTR)
_mode = _bind(_gdi, 'SetBkMode', _I, _P, _I)
_colour = _bind(_gdi, 'SetTextColor', W.DWORD, _P, W.DWORD)
_draw = _bind(_user, 'DrawTextW', _I, _P, W.LPCWSTR, _I, ct.POINTER(W.RECT), W.UINT)
_flush = _bind(_gdi, 'GdiFlush', _I)


def _checked(handle, name):
    if not handle or handle == _INVALID:
        raise OSError(name + ' failed')
    return handle


class Surface:
    """Reuse the DIB and the last selected font for one word's variants."""

    def __init__(self, bg, fg, quality):
        if quality not in (4, 5):
            raise ValueError('Expected GDI quality 4 or 5')
        r, g, b = bytes(fg)
        self._colour = r | (g << 8) | (b << 16)
        r, g, b = bytes(bg)
        self._background = r if r == g == b else bytes((b, g, r, 0)) * (512 * 128)
        self._quality = quality
        self._dc = self._bmp = self._font = None
        self._oldbmp = self._oldfont = None
        self._key = self._pixels = self._addr = None

    def __enter__(self):
        if self._dc:
            raise RuntimeError('Surface is already open')
        self._owner = get_ident()
        self._dc = _checked(_dc(None), 'CreateCompatibleDC')
        try:
            header = _Header(ct.sizeof(_Header), 512, -128, 1, 32, 0, _BYTES)
            ptr = _P()
            self._bmp = _checked(_dib(self._dc, ct.byref(header), 0, ct.byref(ptr), None, 0),
                                 'CreateDIBSection')
            self._addr = _checked(ptr.value, 'CreateDIBSection')
            self._oldbmp = _checked(_select(self._dc, self._bmp), 'SelectObject bitmap')
            _checked(_mode(self._dc, 1), 'SetBkMode')
            if _colour(self._dc, self._colour) == 0xffffffff:
                raise OSError('SetTextColor failed')
            self._pixels = memoryview((ct.c_ubyte * _BYTES).from_address(self._addr)).cast('B')
            self._rect = W.RECT(0, 0, *_SIZE)
            return self
        except BaseException:
            self.close()
            raise

    def _set_font(self, face, px):
        key = face, px
        if key == self._key:
            return self._available
        font = _makefont(-px, 0, 0, 0, 400, 0, 0, 0, 178, 0, 0, self._quality, 0, face)
        if not font:
            return False
        try:
            previous = _checked(_select(self._dc, font), 'SelectObject font')
        except BaseException:
            _delete(font)
            raise
        if self._font:
            _delete(self._font)
        else:
            self._oldfont = previous
        self._font, self._key = font, None
        name = ct.create_unicode_buffer(128)
        _checked(_getface(self._dc, len(name), name), 'GetTextFaceW')
        self._available = name.value.casefold() == face.casefold()
        self._key = key
        return self._available

    def draw(self, text, face, px):
        """Return an independent RGB image, or None for a substituted face."""
        if not self._dc or self._owner != get_ident():
            raise RuntimeError('Use an open Surface on its owning thread')
        if not face or '\x00' in face or not 1 <= px <= 0x7fffffff or '\x00' in text:
            return None
        if not self._set_font(face, px):
            return None
        bg = self._background
        if isinstance(bg, int):
            ct.memset(self._addr, bg, _BYTES)
        else:
            ct.memmove(self._addr, bg, _BYTES)
        if text:
            _checked(_draw(self._dc, text, -1, ct.byref(self._rect), _FLAGS), 'DrawTextW')
            _checked(_flush(), 'GdiFlush')
        # BGRX -> RGB always decodes into Pillow-owned memory. Passing the
        # DIB as a buffer avoids a second full-size temporary bytes copy.
        return Image.frombytes('RGB', _SIZE, self._pixels, 'raw', 'BGRX')

    def close(self):
        if not self._dc:
            return
        if self._owner != get_ident():
            raise RuntimeError('Close Surface on its owning thread')
        self._pixels = self._addr = self._key = None
        if self._oldfont:
            _select(self._dc, self._oldfont)
        if self._oldbmp:
            _select(self._dc, self._oldbmp)
        _delete_dc(self._dc)
        if self._font:
            _delete(self._font)
        if self._bmp:
            _delete(self._bmp)
        self._dc = self._bmp = self._font = None
        self._oldbmp = self._oldfont = None

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
