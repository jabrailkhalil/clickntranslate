"""Detect a moved short vowel on a small crop without amplifying capture noise."""
import pytest
from test_desktop_ux import app
from test_dynamic_cloud_requests import live_cloud, answer
from test_dynamic_session_boundaries import live_overlays
from PyQt5 import QtCore, QtGui
from game_mode import game_frame_fingerprint, game_frames_are_different, game_texts_are_similar


def mark_image(y, inverted=False, dx=0):
    image = QtGui.QImage(340, 110, QtGui.QImage.Format_RGB32)
    image.fill(QtCore.Qt.black if inverted else QtCore.Qt.white)
    painter = QtGui.QPainter(image)
    pen = QtGui.QPen(QtCore.Qt.white if inverted else QtCore.Qt.black)
    pen.setWidth(3)
    painter.setPen(pen)
    painter.drawLine(130, 55, 190, 55)
    painter.drawLine(152 + dx, y, 160 + dx, y - 3)
    painter.end()
    return image


def render_mark(y, inverted=False):
    return game_frame_fingerprint(mark_image(y, inverted))


@pytest.mark.parametrize("inverted", (False, True))
def test_short_vowel_moves_in_the_same_column(inverted):
    a, b = [render_mark(y, inverted) for y in (40, 70)]
    assert sum(abs(x - y) >= 16 for x, y in zip(a, b)) < round(.005 * len(a))
    assert game_frames_are_different(a, b)
    assert game_frames_are_different(b, a)
    assert not game_frames_are_different(a, a)


@pytest.mark.parametrize("positions", [
    [(0, 100), (1, 100), (96, 100), (97, 100)],  # blink
    [(0, 100), (1, 100), (65, -100), (66, -100)],  # dispersed
    [(0, 15), (1, 15), (96, -15), (97, -15)],  # weak contrast
    [(0, 100), (1, 100), (96, -100)],  # specks
])
def test_local_change_rejects_noise(positions):
    a = bytes([127]) * (96 * 48)
    b = bytearray(a)
    for i, diff in positions:
        b[i] += diff
    assert not game_frames_are_different(a, bytes(b))


def test_opposing_vowels_may_change_meaning_even_in_a_long_similar_caption():
    assert not game_texts_are_similar('رسمت ليلى مَلَكًا.', 'رسمت ليلى مَلِكًا.')
    assert game_texts_are_similar('رسمت ليلى مَلَكًا.', 'رسمت ليلى مَلكًا.')
    assert game_texts_are_similar('سَّلَمَ الرجل', 'سَّلَمَ الرجل')
    assert not game_texts_are_similar('رسمت ليلى مَلَكًا.', 'رسمت ليلى مَلِكًا')
    assert not game_texts_are_similar('رسمت ليلى مَلَّكًا.', 'رسمت ليلى مَلّْكًا.')
    assert not game_texts_are_similar('رسمت ليلى مَلَكًا.', 'رسمت ليلى ملِكًا.')


@pytest.mark.parametrize('point', [(70, 0), (41, 0), (40, 4)])
def test_one_transient_dot_or_jitter_does_not_spend_a_request(live_cloud, point):
    _, ticks, post, _ = live_cloud
    before, after = mark_image(40), mark_image(point[0], dx=point[1])
    ticks(before)
    for _ in range(4):
        ticks(after)
        ticks(before)
    assert post.call_count == 1


def test_stable_vowel_replacement_does_not_wait_for_idle_poll(live_cloud):
    overlay, ticks, post, _ = live_cloud
    a, b = mark_image(40), mark_image(70)
    post.return_value = answer('رسمت ليلى مَلَكًا.')
    ticks(a)
    post.return_value = answer('رسمت ليلى مَلِكًا.')
    ticks(b)
    assert post.call_count == 1
    ticks(b)
    assert post.call_count == 2
    assert overlay._last_source_text == 'رسمت ليلى مَلِكًا.'
    ticks(b, 61)
    assert post.call_count == 2


def test_stable_horizontal_shift_does_not_accelerate_ocr(live_cloud):
    _, ticks, post, _ = live_cloud
    ticks(mark_image(40))
    ticks(mark_image(40, dx=4), 5)
    assert post.call_count == 1


def test_new_scene_does_not_wait_for_pending_detail(live_cloud):
    _, ticks, post, _ = live_cloud
    ticks(mark_image(40))
    ticks(mark_image(70))
    assert post.call_count == 1
    ticks(mark_image(70, inverted=True))
    assert post.call_count == 2


def test_periodic_refresh_wins_over_first_detail(live_cloud):
    overlay, ticks, post, _ = live_cloud
    ticks(mark_image(40))
    overlay._unchanged_ticks = 100
    ticks(mark_image(70))
    assert post.call_count == 2


def test_same_two_details_reuse_only_identical_cloud_inputs(live_cloud):
    overlay, ticks, post, secret = live_cloud
    a, b = mark_image(40), mark_image(70)
    for _ in range(7):
        for image, text in [(a, 'مَلَك'), (b, 'مَلِك')]:
            post.return_value = answer(text)
            ticks(image, 2)
            assert overlay.translation_label.text() == 'T:' + text
    assert post.call_count == 2
    # A previously seen thumbnail is not proof of an identical RGB image.
    altered = a.copy()
    altered.setPixelColor(145, 55, QtGui.QColor(1, 0, 0))
    assert altered.pixel(145, 55) != a.pixel(145, 55)
    assert game_frame_fingerprint(altered) == game_frame_fingerprint(a)
    post.return_value = answer('different')
    ticks(altered, 2)
    assert post.call_count == 3
    assert overlay.translation_label.text() == 'T:different'
    secret.return_value = 'rotated'
    post.return_value = answer('new profile')
    ticks(b, 2)
    assert post.call_count == 4
    assert overlay.translation_label.text() == 'T:new profile'


def test_pause_and_scene_boundary_discard_alternates(live_cloud):
    overlay, ticks, post, _ = live_cloud
    a, b = mark_image(40), mark_image(70)
    ticks(a)
    ticks(b, 2)
    ticks(a)
    assert post.call_count == 2
    overlay._toggle_pause()
    assert overlay._pending_detail is None
    overlay._toggle_pause()
    ticks(a)
    ticks(b, 2)
    assert post.call_count == 4
    ticks(mark_image(70, inverted=True))
    ticks(a)
    assert post.call_count == 6


def test_small_shape_change_above_a_letter():
    a = bytes([127]) * (96 * 48)
    b = bytearray(a)
    for i, diff in enumerate([80, 83, 91, -30]):
        b[(8 + i // 2)*96 + i % 2] += diff
    assert game_frames_are_different(a, bytes(b))


def test_alternating_idle_checks_reuse_identical_prior_input(live_cloud):
    overlay, ticks, post, _ = live_cloud
    a, b = mark_image(40), mark_image(40, dx=4)
    for i in range(8):
        overlay._unchanged_ticks = 100
        ticks(a if i % 2 == 0 else b)
    assert post.call_count == 2


def test_fresh_caption_after_idle_replay_of_blank(live_cloud):
    overlay, ticks, post, _ = live_cloud
    a, b = mark_image(40), mark_image(40, dx=4)
    ticks(a)
    post.return_value = answer('')
    overlay._unchanged_ticks = 100
    ticks(b)
    assert post.call_count == 2
    post.return_value = answer('fresh')
    ticks(a)
    assert post.call_count == 3
    assert overlay.translation_label.text() == 'T:fresh'
