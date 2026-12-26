"""A failed read must never bring back subtitles for a different scene."""

import pytest
from PyQt5 import QtCore

from test_desktop_ux import app
from test_dynamic_periodic_freshness import frame, periodic
from test_dynamic_session_boundaries import live_overlays


@pytest.mark.parametrize("direct", [False, True])
def test_failure_on_a_new_frame_does_not_restore_the_previous_caption(periodic, direct):
    overlay, tick, retry, translate, _ = periodic(direct)
    overlay.config["game_show_original_text"] = True
    before, after = frame("Open the door"), frame("Close the door", dark=True)
    assert tick(before, "Open the door")
    assert overlay.original_label.isVisible() and overlay.translation_label.isVisible()
    if direct:
        assert tick(after, "Close the door", api_error="Cannot read <img> today")
        assert "&lt;img&gt;" in overlay.status_label.toolTip()
    else:
        translate.side_effect = [RuntimeError("Unavailable"), "T:Close the door"]
        assert tick(after, "Close the door")
    assert overlay.status_label.isVisible()
    assert not overlay.translation_label.isVisible() and not overlay.original_label.isVisible()
    assert not overlay.translation_label.text() and not overlay.original_label.text()
    assert not tick(after, "Close the door")
    assert overlay.card.isHidden() and not overlay.status_label.toolTip()
    retry(after, "Close the door")
    assert overlay.original_label.isVisible() and overlay.translation_label.isVisible()
    assert overlay.original_label.text() == "Close the door"
    assert overlay.translation_label.text() == "T:Close the door"


def test_transient_error_on_a_stable_scene_keeps_literal_subtitles(live_overlays):
    overlay = live_overlays()
    overlay.config["game_show_original_text"] = True
    source, result = "Take <b>blue</b>", "Возьми <b>синий</b>"
    overlay._consume_ocr_result(source, result)
    overlay._set_status("capture_error", active=False)
    assert overlay.status_label.isVisible()
    for label, expected in ((overlay.original_label, source), (overlay.translation_label, result)):
        assert label.isVisible() and label.text() == expected
        assert label.textFormat() == QtCore.Qt.PlainText
    overlay._set_status("waiting")
    assert overlay.translation_label.isVisible() and not overlay.status_label.isVisible()


def test_first_error_does_not_show_the_waiting_placeholder_or_leave_an_empty_card(live_overlays):
    overlay = live_overlays()
    overlay._set_status("ocr_error", active=False)
    assert overlay.status_label.isVisible() and not overlay.translation_label.isVisible()
    overlay._set_status("scanning")
    assert overlay.card.isHidden()


def test_missing_source_screen_discards_old_pixels_before_showing_the_error(live_overlays):
    overlay = live_overlays()
    overlay._source_frame = frame("Old scene")
    overlay._consume_ocr_result("Old scene", "Прошлая сцена")
    overlay.region.moveLeft(-10000)
    type(overlay)._scan_once(overlay)
    assert overlay.status_label.isVisible() and not overlay.translation_label.isVisible()
    assert overlay._source_frame.isNull()
