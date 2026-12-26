"""A pairing canvas spans a fixed desktop layout until it is closed."""
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets, sip

import dynamic_workspace as workspace
import game_mode
from styled_dialogs import StyledMessageBox
from test_dynamic_workspace import app, isolated, select


@pytest.fixture
def canvas(isolated, app, monkeypatch):
    _, store = isolated
    selector = workspace.PairedRegionSelector(store=store)
    primary = app.primaryScreen()
    bounds = QtCore.QRect(-1450, 0, 1000, 900)
    other = SimpleNamespace(geometry=mock.Mock(return_value=bounds), name=mock.Mock(return_value='Left'))
    selector._screens = [primary, other]
    selector._screen = primary
    selector.setGeometry(primary.geometry().united(bounds))
    origin = selector.geometry().topLeft()

    def at(point):
        return next((screen for screen in selector._screens if screen.geometry().contains(point)), None)

    monkeypatch.setattr(QtWidgets.QApplication, 'screenAt', at)
    item = QtCore.QRect(-1050, 330, 180, 74)
    with mock.patch.object(QtWidgets.QApplication, 'screens', return_value=selector._screens):
        pair = workspace.make_template('Dialogue', [item], [item], [{}], 'en', 'ru')
    selector.template_combo.addItem('Dialogue', pair)
    try:
        yield selector, other, item.translated(-origin)
    finally:
        selector.close()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


@pytest.mark.parametrize("event", ["removed", "destroyed"])
def test_stale_selector_never_dereferences_a_removed_secondary_screen(canvas, event):
    selector, other, _ = canvas
    closed = mock.Mock()
    selector.selection_closed.connect(closed)
    if event == "removed":
        selector._screen_removed(other)
        closed.assert_called_once()
    other.name.reset_mock()
    other.name.side_effect = RuntimeError("wrapped C/C++ object of type QScreen has been deleted")
    assert not selector._load_template(1)
    assert not selector._regions
    if event == "removed":
        other.name.assert_not_called()
        selector._screen_removed(other)
        closed.assert_called_once()


def mouse(event_type, point):
    return QtGui.QMouseEvent(event_type, point, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton,
                             QtCore.Qt.NoModifier)


def test_dragging_a_selection_through_a_dpi_gap_does_not_jump_to_the_toolbar_display(canvas):
    selector, other, item = canvas
    selector._regions = [QtCore.QRect(item)]
    selector._outputs = [QtCore.QRect(item)]
    selector._styles = [{}]
    selector.mousePressEvent(mouse(QtCore.QEvent.MouseButtonPress, item.center()))
    gap = QtCore.QPoint(-220, 360) - selector.geometry().topLeft()
    selector.mouseMoveEvent(mouse(QtCore.QEvent.MouseMove, gap))
    assert other.geometry().contains(selector._regions[0].translated(selector.geometry().topLeft()))
    final = QtCore.QPoint(300, 360) - selector.geometry().topLeft()
    selector.mouseReleaseEvent(mouse(QtCore.QEvent.MouseButtonRelease, final))
    assert selector._regions == selector._outputs
    assert selector._screen.geometry().contains(selector._regions[0].translated(selector.geometry().topLeft()))


def test_drawing_from_a_gap_does_not_choose_pixels_on_the_primary_monitor(canvas):
    selector, _, _ = canvas
    origin = selector.geometry().topLeft()
    selector.mousePressEvent(mouse(QtCore.QEvent.MouseButtonPress, QtCore.QPoint(-180, 400) - origin))
    selector.mouseReleaseEvent(mouse(QtCore.QEvent.MouseButtonRelease, QtCore.QPoint(260, 500) - origin))
    assert not selector._regions and not selector._outputs


def test_saved_name_matching_the_new_layout_placeholder_restores_its_data(isolated, monkeypatch):
    config, store = isolated
    name = workspace.text(config['interface_language'], 'new_layout')
    region = QtCore.QRect(30, 200, 200, 50)
    store.save(workspace.make_template(name, [region], [region], [{}], 'en', 'ru'))
    config.update(game_remember_template=True, game_last_template=name)
    begin = mock.Mock()
    monkeypatch.setattr(game_mode, '_begin_game_session', begin)
    selector = workspace.PairedRegionSelector(store=store)
    try:
        assert selector.template_combo.currentIndex() == 1
        assert selector._regions == [region] and selector._outputs == [region]
        assert selector.template_combo.currentData()['name'] == name
        assert selector.start_button.isEnabled()
        selector.template_combo.addItem('Unavailable', {'source_language': 'xx', 'target_language': 'ru'})
        selector.template_combo.setCurrentIndex(2)
        selector._load_template(2)
        assert selector.template_combo.currentIndex() == 1
        assert selector._regions == [region] and selector._outputs == [region]
        begin.assert_not_called()
    finally:
        selector.close()


@pytest.mark.parametrize("destroyed", [False, True])
def test_display_loss_in_overwrite_confirmation_cannot_write_old_coordinates(
        isolated, app, monkeypatch, destroyed):
    _, store = isolated
    before = QtCore.QRect(30, 200, 200, 50)
    original = store.save(workspace.make_template('Dialogue', [before], [before], [{}], 'en', 'ru'))
    selector = workspace.PairedRegionSelector(store=store, template_builder=True)
    select(selector, QtCore.QRect(50, 300, 240, 80))
    selector.template_name.setText('Dialogue')
    saved = mock.Mock()
    selector.template_saved.connect(saved)

    def remove_display(*_):
        selector._screen_removed(selector._screen)
        if destroyed:
            app.sendPostedEvents(selector, QtCore.QEvent.DeferredDelete)
            assert sip.isdeleted(selector)
        return StyledMessageBox.Yes

    monkeypatch.setattr(StyledMessageBox, 'question', remove_display)
    selector._save_template()
    assert selector._selection_closed_emitted
    saved.assert_not_called()
    assert store.load() == [original]


def test_target_binding_can_flush_deferred_deletes_without_losing_the_selected_pair(
        isolated, app, monkeypatch):
    selector = workspace.PairedRegionSelector()
    source = QtCore.QRect(50, 260, 210, 80)
    select(selector, source)
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', False)
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', True)

    def bind(_):
        app.sendPostedEvents(selector, QtCore.QEvent.DeferredDelete)
        assert sip.isdeleted(selector)
        return 23

    monkeypatch.setattr(game_mode, '_window_at_point', bind)
    begin = mock.Mock()
    monkeypatch.setattr(game_mode, '_begin_game_session', begin)
    selector._start_selected_regions()
    assert begin.call_args.args == ([source], 'en', 'ru', 23)
    assert begin.call_args.kwargs['output_regions'] == [source]


def test_screen_loss_while_binding_a_mac_window_is_not_a_launch(isolated, app, monkeypatch):
    selector = workspace.PairedRegionSelector()
    select(selector, QtCore.QRect(50, 260, 210, 80))
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', False)

    def remove_display(*_):
        selector._screen_removed(selector._screen)
        app.sendPostedEvents(selector, QtCore.QEvent.DeferredDelete)
        return 17

    monkeypatch.setattr('macos_desktop.window_number_at_point', remove_display)
    begin = mock.Mock()
    monkeypatch.setattr(game_mode, '_begin_game_session', begin)
    selector._start_selected_regions()
    assert sip.isdeleted(selector)
    begin.assert_not_called()


def test_saving_can_close_the_builder_synchronously(isolated, app):
    _, store = isolated
    selector = workspace.PairedRegionSelector(store=store, template_builder=True)
    select(selector, QtCore.QRect(50, 300, 240, 80))
    selector.template_name.setText('Dialogue')

    def finish(_):
        selector.close()
        app.sendPostedEvents(selector, QtCore.QEvent.DeferredDelete)

    selector.template_saved.connect(finish)
    selector._save_template()
    assert sip.isdeleted(selector)
    assert [value['name'] for value in store.load()] == ['Dialogue']
