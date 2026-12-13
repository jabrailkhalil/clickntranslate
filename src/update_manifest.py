"""Small, public fallback for networks that cannot reach the Releases API."""
import re
from urllib.parse import urlsplit

import requests

from release_assets import release_distribution


_NAME = 'SHA256SUMS.txt'
_LIMIT = 64 * 1024
_TAG = r'v?\d+(?:\.\d+){1,3}'
_ASSET_HOSTS = {'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}


def published_manifest(releases, check_cancelled):
    """Bind the checksums to the canonical tag chosen by GitHub, never a caller's file."""
    url = releases + 'latest/download/' + _NAME
    tag_url = None
    for step in range(3):
        check_cancelled()
        # Do not forward API credentials to the CDN or follow arbitrary redirects.
        with requests.get(url, allow_redirects=False, stream=True, timeout=(3.05, 5)) as response:
            response.raise_for_status()
            check_cancelled()
            if response.is_redirect:
                url = response.headers['Location']
                if step == 0:
                    match = re.fullmatch(re.escape(releases + 'download/') + f'({_TAG})/' + re.escape(_NAME), url)
                    if not match:
                        raise ValueError('Unexpected release manifest tag')
                    tag, tag_url = match[1], url
                elif step != 1 or urlsplit(url).scheme != 'https' or urlsplit(url).netloc not in _ASSET_HOSTS:
                    raise ValueError('Unexpected release manifest host')
                continue
            if response.status_code != 200 or not tag_url:
                raise ValueError('Unversioned or incomplete release manifest')
            content = bytearray()
            for block in response.iter_content(8192):
                check_cancelled()
                if len(content) + len(block) > _LIMIT:
                    raise ValueError('Oversized release manifest')
                content.extend(block)
            return _manifest_release(content.decode('utf-8-sig'), tag, tag_url), tag_url
    raise ValueError('Too many release redirects')


def _manifest_release(content, tag, url):
    assets = []
    seen = set()
    for line in content.splitlines():
        match = re.fullmatch(r'([a-fA-F0-9]{64}) [ *]([A-Za-z0-9_.+-]+)', line)
        if not match or not release_distribution(match[2], tag):
            continue
        name = match[2]
        if name.lower() in seen:
            raise ValueError('Ambiguous release manifest')
        seen.add(name.lower())
        assets.append({'name': name, 'digest': 'sha256:' + match[1].lower(),
                       'browser_download_url': url.removesuffix(_NAME) + name})
    if not assets:
        raise ValueError('Empty release manifest')
    return {'tag_name': tag, 'assets': assets}
