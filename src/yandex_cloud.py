"""Yandex AI Studio settings. OpenCode is read only on explicit import."""
import json
from pathlib import Path
import re

ENDPOINT = 'https://ai.api.cloud.yandex.net/v1'
_GPT = 'yandexgpt/latest'
_VISION = 'qwen3.6-35b-a3b/latest'
_FOLDER = re.compile(r'[a-z0-9]{20}')
_MODEL = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9._-]*(?:/[a-zA-Z0-9][a-zA-Z0-9._-]*)?')
_KEY = re.compile(r'AQVN[A-Za-z0-9_-]{20,128}')


def api_key(text):
    """Accept the key itself, a copied header or a yc API key response."""
    value = text.strip()
    if value.startswith('{'):
        try:
            data = json.loads(value)
        except (ValueError, RecursionError):
            return ''
        value = data.get('secret') if isinstance(data, dict) else None
        if not isinstance(value, str):
            return ''
    value = re.sub(r'^(?:Authorization:\s*)?(?:Api-Key|Bearer)\s+', '', value, flags=re.I)
    return value if _KEY.fullmatch(value) else ''


def model_uri(text, *, vision=False):
    """The project is part of the model URI, never inferred from the API key."""
    value = text.strip().removeprefix('gpt://')
    folder, separator, name = value.partition('/')
    if not separator:
        name = _VISION if vision else _GPT
    uri = f'gpt://{folder}/{name}'
    if (not _FOLDER.fullmatch(folder) or not _MODEL.fullmatch(name)
            or 'AQVN' in name or len(uri) > 200):
        return ''
    return uri


def project_id(uri):
    return uri.removeprefix('gpt://').partition('/')[0]


def _config(path):
    # JSONC permits comments and trailing commas. Leave strings (URLs, URIs)
    # intact. Do not expand file/env directives from another application's config.
    with path.open('r', encoding='utf-8-sig') as file:
        raw = file.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError
    quoted = r'("(?:[^"\\]|\\.)*")'
    raw = re.sub(quoted + r'|//[^\n]*|/\*.*?\*/', lambda m: m[1] or ' ', raw, flags=re.S)
    raw = re.sub(quoted + r'|,(?=\s*[}\]])', lambda m: m[1] or '', raw)
    return json.loads(raw)


def _opencode_key(root):
    import sqlite3
    database = root / 'opencode.db'
    if database.is_file():
        from contextlib import closing
        with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=0.15)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='credential'").fetchone():
                rows = db.execute("SELECT value FROM credential WHERE integration_id = 'yandex' "
                                  "AND active = 1 LIMIT 2").fetchall()
                if len(rows) != 1 or len(rows[0][0]) > 8192:
                    raise ValueError
                return json.loads(rows[0][0])
    # Older OpenCode versions used a flat JSON credential store.
    return _config(root / 'auth.json')['yandex']


def import_opencode():
    """Return a draft. Do not overwrite any saved profile until the user saves."""
    import sqlite3
    home = Path.home()
    config_root = home / '.config' / 'opencode'
    try:
        path = config_root / 'opencode.jsonc'
        config = _config(path if path.is_file() else config_root / 'opencode.json')
        provider = config['provider']['yandex']
        options = provider['options']
        if options['baseURL'].rstrip('/') != ENDPOINT:
            raise ValueError
        folder = options['headers']['OpenAI-Project']
        if not _FOLDER.fullmatch(folder):
            raise ValueError
        models = provider.get('models') or {}
        # Prefer an image-capable model already configured for this project.
        candidates = [f'gpt://{folder}/{name}' for name in (_VISION, _GPT, 'yandexgpt-5.1/latest')]
        model = next((uri for uri in candidates if uri in models), None)
        if not model:
            model = next((uri for uri in models if model_uri(uri) == uri and project_id(uri) == folder), None)
        secret = _opencode_key(home / '.local' / 'share' / 'opencode')
        key = api_key(secret['key']) if secret['type'] in ('key', 'api') else ''
        if key and model:
            return key, model
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        pass
    return None
