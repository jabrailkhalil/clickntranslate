import json
import os
import re
from datetime import datetime

from atomic_storage import write_json, write_text


def translations_dir(data_dir):
    path = os.path.join(data_dir, "translations")
    os.makedirs(path, exist_ok=True)
    return path


def default_output_paths(data_dir, source_file_name):
    base = _safe_base_name(source_file_name)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    root = translations_dir(data_dir)
    # Leave space for the timestamp, a collision suffix and the extension.
    # Only the suggested filename is shortened, never the source metadata.
    name_limit = 255
    if os.name == 'nt':
        name_limit = min(name_limit, 259 - len(os.path.abspath(root)) - 1)
    base = base[:max(1, name_limit - len(f"_{stamp}_4294967295.json"))]
    initial_prefix = f"{base}_{stamp}"
    prefix = initial_prefix
    # Exports also save an automatic session. Two saves within one second
    # must not silently replace the previous session for the same document.
    number = 1
    while any(os.path.lexists(os.path.join(root, prefix + extension))
              for extension in ('.txt', '.md', '.json')):
        number += 1
        prefix = f"{initial_prefix}_{number}"
    return {
        "txt": os.path.join(root, prefix + ".txt"),
        "md": os.path.join(root, prefix + ".md"),
        "session": os.path.join(root, prefix + ".json"),
    }


def save_text(path, text):
    write_text(path, str(text or ""))
    return path


def save_session(path, session, *, unique=False):
    payload = dict(session or {})
    payload.setdefault("saved_at", datetime.now().isoformat(timespec="seconds"))
    if unique:
        return write_json(path, payload, indent=2, unique=True)
    write_json(path, payload, indent=2)
    return path


def load_session(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        payload = json.load(f)
    if not isinstance(payload, dict) or not ('original_text' in payload or 'translated_text' in payload):
        raise ValueError("Invalid translation session file.")
    for field in ('original_text', 'translated_text', 'source_file_name', 'source_path',
                  'detected_language', 'source_language', 'target_language', 'provider_engine', 'provider'):
        if field in payload and not isinstance(payload[field], str):
            raise ValueError(f"Invalid translation session field: {field}.")
    chunks = payload.get('chunks', [])
    if not isinstance(chunks, list):
        raise ValueError("Invalid translation session field: chunks.")
    for chunk in chunks:
        if (not isinstance(chunk, dict)
                or type(chunk.get('index')) is not int or chunk['index'] < 0
                or not isinstance(chunk.get('source_text'), str)
                or not isinstance(chunk.get('translated_text'), str)
                or not isinstance(chunk.get('error', ''), str)):
            raise ValueError("Invalid translation session chunk.")
    return payload


def _safe_base_name(file_name):
    base = os.path.splitext(os.path.basename(file_name or "translation"))[0]
    base = re.sub(r"[^A-Za-z0-9_.-]+", "_", base).strip("._")
    return base or "translation"
