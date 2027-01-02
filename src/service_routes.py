"""Session-only routing for public, keyless services in a verified catalog.

The network boundary is trusted_catalog. Untrusted files, component receipts,
preferences and OCR workers never install a policy. No code, credentials,
hostnames, paths, request templates or headers can be supplied by the catalog.
"""
from dataclasses import dataclass
import time


@dataclass(frozen=True)
class _Routes:
    expiry: int = 0
    until: float = 0.
    google: str = 'gtx'
    lingva: tuple = ('vercel', 'plausibility')


_BUILTIN = _Routes()
_routes = _BUILTIN


def _parse(data):
    if (type(data) is not dict or set(data) != {'schema', 'expires', 'google', 'lingva'}
            or type(data['schema']) is not int or data['schema'] != 1
            or type(data['expires']) is not int or data['google'] not in ('gtx', 'dictionary')):
        return _BUILTIN
    now = time.time()
    expires = data['expires']
    ids = data['lingva']
    if (not now < expires <= now + 7 * 86400 or type(ids) is not list
            or not 1 <= len(ids) <= 2 or not all(i in _BUILTIN.lingva for i in ids)
            or len(ids) != len(set(ids))):
        return _BUILTIN
    return _Routes(expires, time.monotonic() + min(86400, expires - now),
                   data['google'], tuple(ids))


def apply_verified(data):
    """Replace the immutable snapshot on a successful production refresh only."""
    global _routes
    _routes = _parse(data)


def current():
    routes = _routes
    if routes is _BUILTIN or time.monotonic() >= routes.until or time.time() >= routes.expiry:
        return _BUILTIN
    return routes
