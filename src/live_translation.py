"""Track current screen text separately from asynchronous translation results."""
from collections import OrderedDict


def _same_box(box, old):
    return (abs(box[0] - old[0]) <= 2 and abs(box[1] - old[1]) <= 2
            and abs(box[2] - old[2]) <= 2 and abs(box[3] - old[3]) <= 2)


def _cell(box):
    # A two-pixel shift can move an origin by at most one cell per axis.
    return box[0] // 3, box[1] // 3


def _stable_box(previous, box):
    candidates = previous.get(box[4])
    if not candidates:
        return box
    if isinstance(candidates, list):
        if _same_box(box, candidates[0]):
            return candidates.pop(0)
        if len(candidates) < 32:
            for index in range(1, len(candidates)):
                if _same_box(box, candidates[index]):
                    return candidates.pop(index)
            return box
        # Index only dense, reordered duplicates (e.g. scrolling a table).
        # Keep each original ordinal so overlapping matches in adjacent
        # cells retain the same first-available order as a linear scan.
        cells = {}
        for index, old in enumerate(candidates):
            cells.setdefault(_cell(old), []).append((index, old))
        previous[box[4]] = candidates = cells
    x, y = _cell(box)
    match = None
    for column in (x - 1, x, x + 1):
        for row in (y - 1, y, y + 1):
            for entry in candidates.get((column, row), ()):
                if match is not None and entry[0] > match[0]:
                    break
                if _same_box(box, entry[1]):
                    match = entry
                    break
    if match is None:
        return box
    old = match[1]
    candidates[_cell(old)].remove(match)
    return old


class LiveTextState:
    """One session, one language pair and provider; no persistent screen text.

    Coordinates are always taken from the latest OCR frame. A response may be
    useful for the cache after scrolling, but cannot resurrect its old layout.
    Two observations allow typewriter text to settle; a bounded wait still
    makes progress on continuously changing dialogue.
    """

    def __init__(self, stable_after=0.16, max_wait=1.2, max_entries=512, max_chars=524288):
        self.stable_after = stable_after
        self.max_wait = max_wait
        self.max_entries = max_entries
        self.max_chars = max_chars
        self.lines = []
        self._frame_translations = ()
        self._resolved_texts = set()
        self._visible_translations = {}
        self._seen = {}
        self._wave_started = None
        self._cache = OrderedDict()
        self._cache_chars = 0

    def observe(self, lines, now, *, translations=None):
        previous = {}
        for item in self.lines:
            previous.setdefault(item[4], []).append(item)
        self.lines = [_stable_box(previous, item) for item in lines]
        # Direct vision results belong to this frame and box, not a cache
        # indexed by text: two identical labels can have different meanings.
        self._frame_translations = tuple(str(value or '').strip()
                                         for _, value in zip(self.lines, translations or ()))
        unresolved = {item[4] for index, item in enumerate(self.lines)
                      if index >= len(self._frame_translations) or not self._frame_translations[index]}
        self._resolved_texts = {item[4] for item in self.lines} - unresolved
        seen = {}
        visible_translations = {}
        for *_, text in self.lines:
            if text not in seen:
                first, count = self._seen.get(text, (now, 0))
                seen[text] = (first, count + 1)
                value = self._visible_translations.get(text) or self._cache.get(text)
                if value:
                    visible_translations[text] = value
        self._seen = seen
        self._visible_translations = visible_translations
        if any(not self._is_translated(text) for text in seen):
            if self._wave_started is None:
                self._wave_started = now
        else:
            self._wave_started = None

    def _is_translated(self, text):
        return text in self._visible_translations or text in self._resolved_texts

    def needs_any(self, texts):
        """A visible label may already have a translation from the latest vision frame."""
        return any(text in self._seen and not self._is_translated(text) for text in texts)

    def pending(self, now):
        return [text for text, (first, count) in self._seen.items()
                if not self._is_translated(text) and (
                    (count >= 2 and now - first >= self.stable_after)
                    or (self._wave_started is not None and now - self._wave_started >= self.max_wait))]

    def settling(self, now):
        ready = set(self.pending(now))
        return any(not self._is_translated(text) and text not in ready for text in self._seen)

    def remember(self, pairs):
        for source, translated in pairs:
            if not source or not translated:
                continue
            # A dense, unchanged screen must keep its completed labels even
            # when the bounded cache for returning to earlier screens is full.
            if source in self._seen:
                self._visible_translations[source] = translated
            size = len(source) + len(translated)
            previous = self._cache.pop(source, None)
            if previous is not None:
                self._cache_chars -= len(source) + len(previous)
            if size > self.max_chars:
                continue
            self._cache[source] = translated
            self._cache_chars += size
            while len(self._cache) > self.max_entries or self._cache_chars > self.max_chars:
                old_source, old_translation = self._cache.popitem(last=False)
                self._cache_chars -= len(old_source) + len(old_translation)
        if all(self._is_translated(text) for text in self._seen):
            self._wave_started = None

    def blocks(self):
        blocks = []
        for index, (*rect, source) in enumerate(self.lines):
            translated = self._frame_translations[index] if index < len(self._frame_translations) else ''
            if translated:
                blocks.append((*rect, source, translated))
            elif source in self._visible_translations:
                if source in self._cache:
                    self._cache.move_to_end(source)
                blocks.append((*rect, source, self._visible_translations[source]))
        return blocks

    def reset_visible(self):
        self.lines = []
        self._frame_translations = ()
        self._resolved_texts = set()
        self._visible_translations.clear()
        self._seen = {}
        self._wave_started = None


def live_frame_changed(previous, current):
    """Catch small label edits that a whole-monitor mean would wash out."""
    if not previous or len(previous) != len(current):
        return True
    # Fingerprints are packed bytes. Most frames are identical, and a
    # second strong pixel is conclusive regardless of the remaining mean.
    if previous == current:
        return False
    total = 0
    strong_pixel = False
    for a, b in zip(previous, current):
        difference = abs(a - b)
        total += difference
        if difference >= 12:
            if strong_pixel:
                return True
            strong_pixel = True
    return total > 3 * len(current)
