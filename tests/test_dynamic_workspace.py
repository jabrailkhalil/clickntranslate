import os
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtTest import QTest

import dynamic_workspace as workspace
import game_mode
import ocr
from dynamic_templates import TemplateStore, decode_rect, encode_rect, output_style


@pytest.fixture(scope='module')
def app():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from qt_layout_test_support import ensure_layout_fonts
    ensure_layout_fonts(app)
    return app


@pytest.fixture
def isolated(app, monkeypatch, tmp_path):
    # These workflow scenarios use explicit logical source/output rectangles.
    # Keep their desktop stable when QT_SCALE_FACTOR changes the offscreen
    # plugin's default 800x600 screen into e.g. 400x300 logical units.
    desktop = QtCore.QRect(0, 0, 1280, 900)
    monkeypatch.setattr(QtGui.QScreen, 'geometry', lambda self: QtCore.QRect(desktop))
    monkeypatch.setattr(QtGui.QScreen, 'availableGeometry', lambda self: QtCore.QRect(desktop))
    config = {'theme': 'Темная', 'interface_language': 'ru', 'translator_engine': 'Google', 'ocr_engine': 'Windows',
              'game_translate_source_language': 'en', 'game_translate_target_language': 'ru', 'game_show_original_text': True,
              'history': False, 'game_pause_when_inactive': False}
    monkeypatch.setattr(ocr, 'get_cached_ocr_config', lambda: config)
    monkeypatch.setattr(ocr, 'installed_ocr_language_codes', lambda **kwargs: ['en', 'ru'])
    monkeypatch.setattr(ocr, '_translation_targets_for_source', lambda source, config: ['ru'] if source == 'en' else ['en'])
    monkeypatch.setattr(ocr, '_write_ocr_config_updates', mock.Mock())
    monkeypatch.setattr(game_mode, '_exclude_from_windows_capture', lambda widget: True)
    monkeypatch.setattr(game_mode.GameTranslationOverlay, '_start_scanning', lambda self: None)
    monkeypatch.setattr(game_mode, '_window_at_point', lambda point: 0)
    monkeypatch.setattr(game_mode, '_schedule_game_focus_handoff', lambda *args: None)
    store = TemplateStore(tmp_path/'templates.json')
    monkeypatch.setattr(workspace, 'TemplateStore', lambda: store)
    yield config, store
    game_mode.stop_game_mode()


def make_overlay(*args, **kwargs):
    overlay = workspace.PairedTranslationOverlay(*args, **kwargs)
    workspace.OutputControls([overlay])
    return overlay


def test_rapid_session_restart_only_starts_scanning_in_the_last_window(isolated, app, monkeypatch):
    started = []
    monkeypatch.setattr(game_mode.GameTranslationOverlay, '_start_scanning',
                        lambda overlay: started.append(overlay))
    region = QtCore.QRect(30, 240, 200, 80)
    # Hold the deferred deletes until after the first timer is delivered.
    pending_deletes = []
    monkeypatch.setattr(workspace.PairedTranslationOverlay, 'deleteLater',
                        lambda overlay: pending_deletes.append(overlay))
    for _ in range(5):
        overlay = make_overlay(region, 'en', 'ru', output_region=region)
        overlay.close()
    active = make_overlay(region, 'en', 'ru', output_region=region)
    try:
        QTest.qWait(300)
        assert started == [active]
        assert active.controls.stop_button.isVisible()
    finally:
        active.close()
        for overlay in pending_deletes:
            QtCore.QObject.deleteLater(overlay)
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def select(selector, rect):
    QTest.mousePress(selector, QtCore.Qt.LeftButton, pos=rect.topLeft())
    QTest.mouseRelease(selector, QtCore.Qt.LeftButton, pos=rect.bottomRight())


@pytest.mark.parametrize('theme,background', [('Темная', '#121212'), ('Светлая', '#f0edf3')])
@pytest.mark.parametrize('windows', [False, True])
def test_output_controls_paint_themed_background_on_translucent_surfaces(isolated, monkeypatch, theme, background, windows):
    config, _ = isolated
    config['theme'] = theme
    monkeypatch.setattr(workspace.platform_support, 'IS_WINDOWS', windows)
    overlay = make_overlay(QtCore.QRect(50, 50, 150, 80), 'en', 'ru',
                                                output_region=QtCore.QRect(300, 300, 200, 100))
    try:
        controls = overlay.controls
        controls.gear.click()
        QTest.qWait(10)
        image = controls.grab().toImage()
        ratio = image.devicePixelRatio()
        # Sample the frame margin, not the now permanently visible Stop button.
        color = image.pixelColor(round(2 * ratio), round(controls.height() * .5 * ratio))
        assert color.alpha() == 255
        assert color.name() == background
    finally:
        overlay.close()


def test_manual_mode_requires_output_and_enter_routes_both_bounds(isolated):
    isolated[0]['game_manual_output'] = True
    selector = workspace.PairedRegionSelector()
    try:
        source, output = QtCore.QRect(50, 250, 220, 70), QtCore.QRect(380, 370, 260, 90)
        with mock.patch.object(game_mode, '_begin_game_session') as start:
            select(selector, source)
            assert selector._regions == [source]
            assert selector._outputs == [None]
            assert not selector.start_button.isEnabled()
            QTest.keyClick(selector, QtCore.Qt.Key_Return)
            start.assert_not_called()
            select(selector, output)
            assert selector.start_button.isEnabled()
            origin = selector.geometry().topLeft()
            QTest.keyClick(selector, QtCore.Qt.Key_Return)
            assert start.call_args.args[:3] == ([source.translated(origin)], 'en', 'ru')
            assert start.call_args.kwargs['output_regions'] == [output.translated(origin)]
    finally:
        selector.close()


def test_output_can_overlap_source_and_move_independently_then_delete_pair(isolated):
    isolated[0]['game_manual_output'] = True
    selector = workspace.PairedRegionSelector()
    try:
        source = QtCore.QRect(100, 260, 280, 100)
        output = QtCore.QRect(150, 280, 180, 60)
        select(selector, source)
        select(selector, output)
        assert selector._outputs == [output]
        QTest.mousePress(selector, QtCore.Qt.LeftButton, pos=output.center())
        QTest.mouseRelease(selector, QtCore.Qt.LeftButton, pos=output.center()+QtCore.QPoint(35, 20))
        assert selector._outputs == [output.translated(35, 20)]
        assert selector._regions == [source]
        QTest.keyClick(selector, QtCore.Qt.Key_Delete)
        assert not selector._regions and not selector._outputs and not selector._styles
        assert not selector.start_button.isEnabled()
    finally:
        selector.close()


def test_templates_survive_new_selector_and_keep_both_areas_languages_and_style(isolated):
    _, store = isolated
    source, output = QtCore.QRect(60, 240, 240, 70), QtCore.QRect(390, 380, 220, 80)
    overlay = make_overlay(source, 'en', 'ru', output_region=output,
                           style={'font_size': 27, 'opacity': 35, 'locked': False})
    try:
        controls = overlay.controls
        controls.gear.click()
        controls.template_name.setEditText('Subtitles')
        controls.save_button.click()
        assert store.path.exists()
    finally:
        overlay.close()
    restored = workspace.PairedRegionSelector(store=TemplateStore(store.path))
    try:
        restored._load_template(1)  # First row starts a new selection.
        assert restored._regions == [source]
        assert restored._outputs == [output]
        assert restored._styles == [{'font_size': 27, 'opacity': 35, 'locked': False}]
        assert restored.source_combo.currentData() == 'en'
        assert restored.target_combo.currentData() == 'ru'
    finally:
        restored.close()
    overlay = make_overlay(source, 'en', 'ru', output_region=output)
    try:
        controls = overlay.controls
        controls.gear.click()
        controls.template_name.setEditText('Subtitles')
        controls.delete_button.click()
        assert store.load() == []
    finally:
        overlay.close()


def test_default_selection_overlays_source_and_starts_in_one_step(isolated):
    selector = workspace.PairedRegionSelector()
    try:
        source = QtCore.QRect(50, 250, 220, 70)
        with mock.patch.object(game_mode, '_begin_game_session') as start:
            select(selector, source)
            output = selector._outputs[0]
            assert output == source
            assert selector.start_button.isEnabled()
            QTest.keyClick(selector, QtCore.Qt.Key_Return)
            assert len(start.call_args.args[0]) == 1
            assert start.call_args.kwargs['output_regions'] == [output.translated(selector.geometry().topLeft())]
    finally:
        selector.close()


def test_overlay_output_stays_attached_when_source_moves(isolated):
    selector = workspace.PairedRegionSelector()
    try:
        select(selector, QtCore.QRect(50, 250, 220, 70))
        assert selector._outputs == selector._regions
        center = selector._regions[0].center()
        QTest.mousePress(selector, QtCore.Qt.LeftButton, pos=center)
        QTest.mouseRelease(selector, QtCore.Qt.LeftButton, pos=center+QtCore.QPoint(40, 20))
        assert selector._outputs == selector._regions
        assert selector._regions[0].topLeft() == QtCore.QPoint(90, 270)
        assert selector.start_button.isEnabled()
    finally:
        selector.close()


def screen(name, rect):
    return SimpleNamespace(name=lambda: name, geometry=lambda: QtCore.QRect(*rect))


def test_template_coordinates_survive_negative_origin_resolution_change_and_missing_monitor():
    original = screen('left', (-1920, 0, 1920, 1080))
    rect = QtCore.QRect(-1728, 108, 960, 216)
    value = encode_rect(rect, [original])
    assert decode_rect(value, [screen('left', (-1280, 0, 1280, 720))]) == QtCore.QRect(-1152, 72, 640, 144)
    with pytest.raises(ValueError, match='unavailable'):
        decode_rect(value, [screen('replacement', (0, 0, 800, 600))])
    moved = decode_rect(value, [screen('left', (0, 0, 800, 600))])
    assert QtCore.QRect(0, 0, 800, 600).contains(moved)


def test_malformed_template_file_is_not_overwritten_by_save(tmp_path):
    store = TemplateStore(tmp_path/'templates.json')
    original = '{broken'
    store.path.write_text(original, encoding='utf-8')
    area = {'screen': 'A', 'rect': [0, 0, .3, .2]}
    with pytest.raises(ValueError):
        store.save({'name': 'A', 'source_language': 'en', 'target_language': 'ru', 'pairs': [{'source': area, 'output': area}]})
    assert store.path.read_text(encoding='utf-8') == original


def test_output_contains_translation_only_and_reads_source_not_destination(isolated):
    source, output = QtCore.QRect(30, 260, 220, 70), QtCore.QRect(410, 370, 260, 90)
    overlay = make_overlay(source, 'en', 'ru', output_region=output)
    try:
        assert overlay.geometry() == output
        assert overlay.region == source
        assert overlay.translation_label.text() == ''
        for status in ('waiting', 'scanning', 'translating', 'capture_error'):
            overlay._set_status(status)
            assert overlay.card.isHidden()
            assert overlay.status_label.isHidden()
        with mock.patch.object(ocr, 'grab_screen_pixmap', return_value=QtGui.QPixmap(220, 70)) as capture:
            overlay._grab_region()
            screen_origin = QtWidgets.QApplication.primaryScreen().geometry().topLeft()
            assert capture.call_args.args[1:] == source.translated(-screen_origin).getRect()
        overlay._apply_translation(0, 'Source caption', 'Only <b>translated</b> text', '')
        assert overlay.translation_label.text() == 'Only <b>translated</b> text'
        assert overlay.translation_label.textFormat() == QtCore.Qt.PlainText
        assert overlay.original_label.isHidden() and overlay.title_label.isHidden() and overlay.pair_label.isHidden()
        assert overlay.geometry() == output
        overlay.controls.font_size.setValue(30)
        overlay.controls.opacity.setValue(0)
        assert overlay.output_style['font_size'] == 30 and overlay.output_style['opacity'] == 0
        assert overlay.region == source
    finally:
        overlay.close()


def test_micro_controls_resize_unlock_and_save_current_layout(isolated):
    _, store = isolated
    overlay = make_overlay(QtCore.QRect(20, 250, 200, 60), 'en', 'ru', output_region=QtCore.QRect(350, 350, 250, 90))
    try:
        controls = overlay.controls
        assert controls.width() >= 200 and controls.panel.isHidden()
        compact_height = controls.height()
        assert controls.gear.isVisible() and controls.stop_button.isVisible()
        controls.gear.click()
        assert not controls.panel.isHidden() and controls.height() > 100
        assert not controls.move_button.isEnabled()
        controls.locked.setChecked(False)
        assert controls.move_button.isEnabled()
        before = QtCore.QRect(overlay.output_rect)
        for button, delta in ((controls.move_button, QtCore.QPoint(20, 10)), (controls.resize_button, QtCore.QPoint(20, 10))):
            destination = button.mapToGlobal(button.rect().center())+delta
            QTest.mousePress(button, QtCore.Qt.LeftButton, pos=button.rect().center())
            QTest.mouseRelease(button, QtCore.Qt.LeftButton, pos=button.mapFromGlobal(destination))
        assert overlay.output_rect == QtCore.QRect(before.x()+20, before.y()+10, before.width()+20, before.height()+10)
        controls.font_size.setValue(24)
        controls.opacity.setValue(42)
        controls.template_name.setEditText('Game')
        controls.save_button.click()
        value = store.load()[0]
        assert value['pairs'][0]['style'] == {'font_size': 24, 'opacity': 42, 'locked': False}
        assert decode_rect(value['pairs'][0]['output'], QtWidgets.QApplication.screens()) == overlay.output_rect
        controls.gear.click()
        assert controls.width() >= 200 and controls.height() == compact_height
        assert controls.height() < round(60 * controls.ui_factor)
        assert controls.stop_button.isVisible()
    finally:
        overlay.close()


def test_public_entry_uses_paired_selector(isolated):
    selector = game_mode._show_game_selector()
    try:
        assert isinstance(selector, workspace.PairedRegionSelector)
        assert not selector.template_combo.isVisible()
        assert not hasattr(selector, 'manual_output')
        assert not selector._manual_output
        assert not selector.template_combo.isEditable()
    finally:
        selector.close()


def test_start_binds_to_selected_window_after_selector_is_closed(isolated, monkeypatch):
    monkeypatch.setattr(workspace.platform_support, 'IS_WINDOWS', True)
    selector = workspace.PairedRegionSelector(target_window=99)
    try:
        source = QtCore.QRect(50, 250, 220, 70)
        select(selector, source)
        def selected_window(point):
            assert not selector.isVisible()
            assert point == source.center()+selector.geometry().topLeft()
            return 1234
        monkeypatch.setattr(game_mode, '_window_at_point', selected_window)
        with mock.patch.object(game_mode, '_begin_game_session') as start:
            selector._start_selected_regions()
        assert start.call_args.args[3] == 1234
    finally:
        selector.close()


def test_hidden_toolbar_keeps_session_alive_and_can_be_restored(isolated):
    isolated[0]['game_show_toolbar'] = False
    overlay = make_overlay(QtCore.QRect(50, 250, 220, 70), 'en', 'ru',
                           output_region=QtCore.QRect(50, 250, 220, 70))
    try:
        assert not overlay.controls.isVisible()
        assert not overlay._closed
        overlay._apply_translation(0, 'Original', 'Перевод', '')
        assert overlay.card.isVisible()
        assert overlay.translation_label.text() == 'Перевод'
        overlay.controls.set_toolbar_visible(True)
        assert overlay.controls.isVisible()
        overlay.controls.set_toolbar_visible(False)
        assert not overlay._closed
    finally:
        overlay.close()


def test_in_place_output_follows_the_source_window_when_moved(isolated, monkeypatch):
    monkeypatch.setattr(game_mode, '_window_rect', lambda handle: QtCore.QRect(0, 0, 1000, 800))
    source = QtCore.QRect(50, 250, 220, 70)
    overlay = make_overlay(source, 'en', 'ru', target_window=1234, output_region=source)
    try:
        monkeypatch.setattr(game_mode, '_window_rect', lambda handle: QtCore.QRect(100, 30, 1000, 800))
        overlay._update_bound_region()
        assert overlay.region == source.translated(100, 30)
        assert overlay.output_rect == overlay.region
        assert overlay.geometry() == overlay.region
    finally:
        overlay.close()


@pytest.mark.parametrize('same_place', [False, True])
def test_windows_paints_the_existing_capture_when_output_covers_its_source(isolated, monkeypatch, same_place):
    source = QtCore.QRect(50, 320, 200, 80)
    destination = source if same_place else source.translated(300, 12)
    overlay = make_overlay(source, 'en', 'ru', output_region=destination)
    try:
        monkeypatch.setattr(workspace.platform_support, 'IS_WINDOWS', True)
        source_image = QtGui.QImage(source.size(), QtGui.QImage.Format_RGB32)
        source_image.fill(QtGui.QColor('#349712'))
        output_pixmap = QtGui.QPixmap(destination.size())
        output_pixmap.fill(QtGui.QColor('#a67234'))
        with mock.patch.object(ocr, 'grab_screen_pixmap', return_value=output_pixmap) as capture, \
                mock.patch.object(overlay, '_start_ocr') as recognize:
            overlay._process_frame(source_image)
        recognize.assert_called_once_with(source_image)
        if same_place:
            capture.assert_not_called()
            assert overlay._output_frame == source_image
        else:
            assert capture.call_args.args[1:] == destination.getRect()
            assert overlay._output_frame == output_pixmap.toImage()
    finally:
        overlay.close()


def test_output_controls_large_dpi_fit_screen_without_scrolling_and_keep_stop_visible(isolated, app):
    with mock.patch('ui_scaling.desktop_control_scale', return_value=3.):
        overlay = make_overlay(
            QtCore.QRect(20, 250, 200, 60), 'en', 'ru',
            output_region=QtCore.QRect(350, 350, 250, 90))
    try:
        controls = overlay.controls
        controls.gear.click()
        controls.set_error('Long diagnostic message. ' * 40)
        app.processEvents()
        controls._resize_panel()
        app.processEvents()
        bounds = app.primaryScreen().availableGeometry()
        assert bounds.contains(controls.geometry())
        assert controls.stop_button.isVisible()
        assert not controls.findChildren(QtWidgets.QScrollArea)
        assert controls.panel.isVisible()
    finally:
        overlay.close()


@pytest.mark.parametrize('factor', [1., 1.5, 2.])
def test_output_controls_scale_inherited_fonts_too(isolated, app, factor):
    with mock.patch('ui_scaling.desktop_control_scale', return_value=factor):
        overlay = make_overlay(
            QtCore.QRect(20, 250, 200, 60), 'en', 'ru',
            output_region=QtCore.QRect(350, 350, 250, 90))
    try:
        overlay.controls.gear.click()
        app.processEvents()
        assert overlay.controls.font_size.editor.font().pixelSize() == round(15 * factor)
        assert overlay.controls.template_name.font().pixelSize() == round(14 * factor)
        assert overlay.controls.locked.font().pixelSize() == round(13 * factor)
        assert overlay.controls.gear.font().pixelSize() == round(13 * factor)
    finally:
        overlay.close()


@pytest.mark.parametrize('factor,language', [(1., 'en'), (1.25, 'de'), (1.5, 'ar'), (2., 'ru'), (2.5, 'hi')])
def test_multi_area_toolbar_keeps_selector_lock_and_error_usable_at_scale(isolated, app, factor, language, tmp_path):
    isolated[0]['interface_language'] = language
    previous_direction = app.layoutDirection()
    overlays = []
    try:
        app.setLayoutDirection(QtCore.Qt.RightToLeft if language == 'ar' else QtCore.Qt.LeftToRight)
        with mock.patch('ui_scaling.desktop_control_scale', return_value=factor):
            for y in (250, 450):
                overlays.append(workspace.PairedTranslationOverlay(
                    QtCore.QRect(20, y, 200, 60), 'zh-CN', 'pt',
                    output_region=QtCore.QRect(350, y, 250, 90)))
            controls = workspace.OutputControls(overlays)
        if language == 'ar':
            assert controls.direction.alignment() & QtCore.Qt.AlignRight
        controls.gear.click()
        controls._toggle_pause()
        controls.set_error('Long diagnostic message. ' * 35 + '<b>end</b>')
        app.processEvents()
        error = controls.error_label
        assert error.fontMetrics().horizontalAdvance(error.text()) <= error.contentsRect().width()
        # A mixed-script layout may give a single line extra vertical space.
        # Check the displayed text and ensure every glyph fits that one line.
        assert not error.wordWrap() and error.text().endswith('…')
        assert len(error.text().splitlines()) == 1
        assert error.contentsRect().height() >= error.fontMetrics().boundingRect(error.text()).height()
        assert controls.grab().save(str(tmp_path / f'dynamic-toolbar-{language}.png'))
        assert '&lt;b&gt;end&lt;/b&gt;' in error.toolTip()
        combo = controls.output_combo
        assert combo.isVisible() and combo.height() >= combo.fontMetrics().height() + 4
        combo.setCurrentIndex(1)
        assert controls.overlay is overlays[1]
        box = controls.locked
        option = QtWidgets.QStyleOptionButton()
        box.initStyleOption(option)
        indicator = box.style().subElementRect(QtWidgets.QStyle.SE_CheckBoxIndicator, option, box)
        label = box.style().subElementRect(QtWidgets.QStyle.SE_CheckBoxContents, option, box)
        assert indicator.width() == indicator.height() == round(17 * controls.ui_factor)
        assert box.rect().contains(indicator) and not label.intersects(indicator)
        assert label.width() >= box.fontMetrics().horizontalAdvance(box.text())
        assert box.isChecked()
        QTest.mouseClick(box, QtCore.Qt.LeftButton, pos=indicator.center())
        assert not box.isChecked() and controls.move_button.isEnabled()
        QTest.keyClick(box, QtCore.Qt.Key_Space)
        assert box.isChecked() and not controls.move_button.isEnabled()
    finally:
        for overlay in overlays:
            overlay.close()
        app.setLayoutDirection(previous_direction)


def test_linux_disjoint_output_and_controls_remain_visible_during_capture(isolated):
    source = QtCore.QRect(20, 250, 220, 70)
    with (mock.patch.object(workspace.platform_support, 'IS_WINDOWS', False),
          mock.patch.object(workspace.platform_support, 'IS_MAC', False)):
        overlay = make_overlay(source, 'en', 'ru', output_region=QtCore.QRect(400, 350, 260, 90))
        overlay._capture_excluded = False
        try:
            def capture(*args):
                assert overlay.isVisible() and overlay.controls.isVisible()
                assert overlay.windowOpacity() == 1 and overlay.controls.windowOpacity() == 1
                return QtGui.QPixmap(source.size())
            with (mock.patch.object(ocr, 'grab_screen_pixmap', side_effect=capture),
                  mock.patch.object(overlay, 'setWindowOpacity', side_effect=AssertionError('Unnecessary output flicker')),
                  mock.patch.object(overlay.controls, 'setWindowOpacity', side_effect=AssertionError('Unnecessary controls flicker'))):
                overlay._grab_region()
        finally:
            overlay.close()


@pytest.mark.parametrize('action', ['close', 'pause', 'pause_resume', 'hide_toolbar'])
def test_x11_compositor_wait_respects_new_session_state(isolated, app, monkeypatch, action):
    from PyQt5 import sip

    monkeypatch.setattr(workspace.platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(workspace.platform_support, 'IS_MAC', False)
    monkeypatch.setattr('ocr_readiness.begin_activity', lambda *args: None)
    source = QtCore.QRect(30, 320, 300, 90)
    overlay = make_overlay(source, 'en', 'ru', output_region=source)
    controls = overlay.controls
    controls.move(source.topLeft())
    observed = []

    def act_while_windows_are_unmapped():
        observed.append((overlay.isHidden(), controls.isHidden()))
        if action == 'close':
            overlay.close()
        elif action == 'hide_toolbar':
            controls.set_toolbar_visible(False)
        else:
            overlay._toggle_pause()
            if action == 'pause_resume':
                overlay._toggle_pause()

    try:
        app.processEvents()
        QtCore.QTimer.singleShot(0, act_while_windows_are_unmapped)
        with mock.patch.object(ocr, 'grab_screen_pixmap', return_value=QtGui.QPixmap(source.size())) as capture, \
                mock.patch.object(overlay, '_process_frame') as process:
            overlay._scan_once()
        assert observed == [(True, True)]
        if action == 'hide_toolbar':
            capture.assert_called_once()
            process.assert_called_once()
            assert not controls.isVisible()
        else:
            capture.assert_not_called()
            process.assert_not_called()
    finally:
        if not sip.isdeleted(overlay) and not overlay._closed:
            overlay.close()


def test_linux_overlapping_output_is_excluded_and_restored_after_capture_error(isolated):
    source = QtCore.QRect(50, 250, 230, 80)
    with (mock.patch.object(workspace.platform_support, 'IS_WINDOWS', False),
          mock.patch.object(workspace.platform_support, 'IS_MAC', False)):
        overlay = make_overlay(source, 'en', 'ru', output_region=source)
        overlay._capture_excluded = False
        try:
            def capture(*args):
                assert not overlay.isVisible()
                assert overlay.controls.isVisible()
                raise RuntimeError('Fixture capture failure')
            with mock.patch.object(ocr, 'grab_screen_pixmap', side_effect=capture):
                with pytest.raises(RuntimeError, match='Fixture capture failure'):
                    overlay._grab_region()
            assert overlay.isVisible() and overlay.controls.isVisible()
            assert overlay.geometry() == source
        finally:
            overlay.close()
