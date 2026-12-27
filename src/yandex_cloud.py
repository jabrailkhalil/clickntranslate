"""Yandex AI Studio settings. OpenCode is read only on explicit import."""
import json
from pathlib import Path
import re

ENDPOINT = 'https://ai.api.cloud.yandex.net/v1'
_GPT = 'yandexgpt/latest'
_VISION = 'qwen3.6-35b-a3b/latest'
# Only verified model revisions receive structured text and vision requests.
# GLM rejects "none" with HTTP 400. Never retry with another model.
_MULTIMODAL = {
    'deepseek-v4.1-flash': ('DeepSeek V4.1 Flash', 'none'),
    'qwen4-35b-a3b': ('Qwen4 35B', 'none'),
    'glm-5.4': ('GLM 5.4', 'low'),
}
MODEL_PRESETS = tuple((label, name + '/latest') for name, (label, _) in _MULTIMODAL.items()) + (
    ('Qwen3.6 35B', _VISION),
)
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


def _model_name(model):
    return model.removeprefix('gpt://').partition('/')[2].removesuffix('/latest')


def structured_translation(model):
    return _model_name(model) in _MULTIMODAL


def is_builtin_vision(model):
    return _model_name(model) == _VISION.removesuffix('/latest') or structured_translation(model)


def _object_schema(fields):
    return {'type': 'object', 'properties': fields, 'required': list(fields),
            'additionalProperties': False}


def chat_options(model, *, vision, regions, direct):
    """Use only the capabilities verified for the selected deployment."""
    if not is_builtin_vision(model):
        return {}
    options = {'temperature': 0}
    profile = _MULTIMODAL.get(_model_name(model))
    if profile:
        options['reasoning_effort'] = profile[1]
    elif not vision:
        return dict(options, reasoning_effort='none')
    if not vision:
        schema = _object_schema({'translation': {'type': 'string'}})
    else:
        schema = _vision_schema(regions, direct)
    options['response_format'] = {'type': 'json_schema', 'json_schema': {
        'name': 'ocr' if vision else 'translated_text', 'strict': True, 'schema': schema}}
    return options


def _vision_schema(regions, direct):
    fields = {'source': {'type': 'string'}}
    if regions:
        fields['box'] = {'type': 'array', 'minItems': 4, 'maxItems': 4,
                         'items': {'type': 'integer', 'minimum': 0, 'maximum': 1000}}
    fields['translation'] = {'type': 'string' if direct else 'null'}
    schema = _object_schema(fields)
    if regions:
        schema = _object_schema({'regions': {'type': 'array', 'items': schema}})
    return schema


def align_menu_rows(image, regions):
    """Correct displaced vision boxes only on an unambiguous single-column menu."""
    width, height = image.size
    if not 2 <= len(regions) <= 32 or width * height > 2_500_000:
        return
    if any(len(row[4].splitlines()) != 1 for row in regions):
        return
    if any(a[1] + a[3] > b[1] for a, b in zip(regions, regions[1:])):
        return  # Overlapping columns or a different reading order.
    if max(row[0] for row in regions) >= min(row[0] + row[2] for row in regions):
        return
    # Require plain margins and a complete one-to-one match. Never move a
    # single label independently of its neighbours or reorder translations.
    grey = image.convert('L')
    background = grey.getpixel((0, 0))
    ink = grey.point(lambda value: 255 if abs(value - background) > 12 else 0)
    columns, rows = ink.getprojection()
    if rows[0] or rows[-1] or columns[0] or columns[-1]:
        return
    bands = []
    for y, occupied in enumerate(rows):
        if not occupied:
            continue
        if not bands or y - bands[-1][1] > 3:  # bridge detached dots and accents
            bands.append([y, y + 1])
            if len(bands) > len(regions):
                return
        bands[-1][1] = y + 1
    if len(bands) != len(regions):
        return
    corrected = []
    previous_shift = None
    for (top, bottom), (x, y, w, h, text) in zip(bands, regions):
        band = ink.crop((0, top, width, bottom))
        left, _, right, _ = band.getbbox()
        bw, bh = right - left, bottom - top
        if not (8 <= bh <= height / 2 and 0.4 * w <= bw <= 2 * w and 0.4 * h <= bh <= 2.5 * h):
            return
        shift = y + h / 2 - (top + bottom) / 2
        if abs(x + w / 2 - (left + right) / 2) > max(w, bw) / 2 or abs(shift) > 2 * bh:
            return
        # A discontinuous jump can indicate an icon or a missing text row.
        if previous_shift is not None and abs(shift - previous_shift) > max(bh, corrected[-1][3]):
            return
        previous_shift = shift
        # Separate columns and filled buttons are not lines of printed text.
        if (b'\0' * (bh + 1) in bytes(band.getprojection()[0][left:right])
                or band.histogram()[255] > bw * bh * 0.7):
            return
        corrected.append((left - 1, top - 1, bw + 2, bh + 2, text))
    if max(row[0] for row in corrected) >= min(row[0] + row[2] for row in corrected):
        return
    # Descenders make equally sized labels measure differently. Restore a
    # common line height only when both the model and free space agree.
    line_height = max(r[3] for r in corrected)
    if (min(r[3] for r in regions) >= 0.9 * max(r[3] for r in regions)
            and min(r[3] for r in corrected) >= 0.75 * line_height):
        uniform = [(x, y - (line_height - h) / 2, w, line_height, text) for x, y, w, h, text in corrected]
        if (uniform[0][1] >= 0 and uniform[-1][1] + line_height <= height
                and all(a[1] + line_height + 4 <= b[1] for a, b in zip(uniform, uniform[1:]))):
            corrected = uniform
    regions[:] = corrected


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
        names = [name for _, name in MODEL_PRESETS] + [_GPT, 'yandexgpt-5.1/latest']
        candidates = [f'gpt://{folder}/{name}' for name in names]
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
