"""Opt-in preview for the Windows source adapter. No models are preloaded."""

import os
import sys

ENABLED = (
    sys.platform == "win32"
    and not getattr(sys, "frozen", False)
    and os.environ.get("CLICKNTRANSLATE_OCR_BANDS") == "1"
    and not any(
        os.environ.get(key) == "1"
        for key in (
            "CLICKNTRANSLATE_MULTISCRIPT_OCR",
            "CLICKNTRANSLATE_ARABIC_PIXEL_CHECK",
            "CLICKNTRANSLATE_ARABIC_SCREEN_CHECK",
        )
    )
)
