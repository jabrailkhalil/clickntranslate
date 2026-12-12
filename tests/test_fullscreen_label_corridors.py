"""Screen translations must not grow through the label in the next column."""
from functools import partial
from types import SimpleNamespace

import pytest
from PyQt5 import QtCore

import ocr
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays


@pytest.mark.parametrize("gap", [-2.000000000001, -2, -1.25, -0.5, 0, 0.25, 1, 1.99, 2, 2.1, 3, 4, 8])
@pytest.mark.parametrize("reverse", [False, True])
def test_adjacent_horizontal_labels_keep_their_own_text_corridor(app, gap, reverse):
    overlay = SimpleNamespace(width=lambda: 800, height=lambda: 500)
    blocks = [
        (QtCore.QRectF(275, 62.5, 60, 24), "Open", "Открыть все документы"),
        (QtCore.QRectF(335 + gap, 64, 65, 24), "Open", "تحميل الملفات المحفوظة"),
    ]
    if reverse:
        blocks.reverse()
    painted = ocr._layout_screen_translation_blocks(
        blocks, overlay.height(), partial(ocr.FullScreenTranslateOverlay._translation_block_layout, overlay))
    assert [row[:3] for row in painted] == blocks
    for source, _, _, (background, text, _, _) in painted:
        assert background.contains(source.center())
        assert background.contains(text) and not text.isEmpty()
        if gap >= 0:
            assert background.contains(source)
    first, second = [row[3][0] for row in painted]
    assert first.intersected(second).width() < 1e-6


@pytest.mark.parametrize("ratio", [1., 1.25, 1.5, 2.])
def test_live_labels_share_no_draw_pixels_after_fractional_scaling(live_overlays, ratio):
    overlay = live_overlays(fullscreen=True, direct=True)
    overlay._ocr_scale_x = overlay._ocr_scale_y = ratio
    overlay._blocks = [
        (round((100 + index * 64.5) * ratio), 50 * ratio, 64 * ratio, 25 * ratio,
         "Open", translation)
        for index, translation in enumerate(("Öffnen", "Открыть все документы", "جميع الملفات", "Отворить"))]
    painted = overlay._layout_translation_blocks()
    for left, right in zip(painted, painted[1:]):
        assert left[3][0].right() <= right[3][0].left() + 1e-6
        assert left[3][1].right() < right[3][1].left()
    assert [row[2] for row in painted] == [block[5] for block in overlay._blocks]
