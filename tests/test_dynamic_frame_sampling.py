"""Exact pixel thresholds for both live OCR modes, without a desktop capture."""

import pytest
from PyQt5 import QtCore, QtGui

from game_mode import game_frame_fingerprint, game_frames_are_different
from live_translation import live_frame_changed


@pytest.mark.parametrize("width,height", [(192, 108), (96, 48), (35, 29), (1, 7)])
def test_fingerprint_omits_row_alignment_bytes(width, height):
    image = QtGui.QImage(65, 81, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor("#9b1960"))
    painter = QtGui.QPainter(image)
    painter.fillRect(0, 0, 34, 57, QtGui.QColor("#ebdeae"))
    painter.end()
    reference = image.scaled(width, height, QtCore.Qt.IgnoreAspectRatio,
                             QtCore.Qt.SmoothTransformation).convertToFormat(QtGui.QImage.Format_Grayscale8)
    expected = bytes(reference.pixelColor(x, y).red() for y in range(height) for x in range(width))
    assert game_frame_fingerprint(image, width, height) == expected


def test_zero_size_sample_does_not_read_null_pixel_storage():
    image = QtGui.QImage(30, 20, QtGui.QImage.Format_RGB32)
    assert not game_frame_fingerprint(image, width=0)


@pytest.mark.parametrize("changed", [game_frames_are_different, live_frame_changed])
def test_missing_or_different_sample_dimensions_force_a_scan(changed):
    assert changed(b"", b"")
    assert changed(b"123", b"12")
    assert not changed(b"123", b"123")


def test_area_uses_an_inclusive_mean_and_half_percent_strong_pixels():
    before = bytes(2000)
    assert game_frames_are_different(before, before, threshold=0)
    assert not game_frames_are_different(before, bytes([4]) * 1999 + bytes([3]))
    assert game_frames_are_different(before, bytes([4]) * 2000)
    assert not game_frames_are_different(before, bytes([16]) * 9 + bytes(1991))
    assert game_frames_are_different(before, bytes([16]) * 10 + bytes(1990))
    assert not game_frames_are_different(bytes(100), bytes([16]) * 2 + bytes(98))
    assert game_frames_are_different(bytes(100), bytes([16]) * 3 + bytes(97))


def test_fullscreen_uses_a_strict_mean_and_two_strong_pixels():
    before = bytes(100)
    assert not live_frame_changed(before, bytes([3]) * 100)
    assert live_frame_changed(before, bytes([3]) * 99 + bytes([4]))
    assert not live_frame_changed(before, bytes([12]) + bytes(98) + bytes([11]))
    assert live_frame_changed(before, bytes([12]) + bytes(98) + bytes([12]))
