"""Replaying per-view predictions, with no external OCR or network."""
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

import arabic_screen as ar


def crop():
    image = Image.new("L", (90, 50), 255)
    ImageDraw.Draw(image).rectangle((16, 11, 72, 39), fill=25)
    return image


def rows(word='مَلَك', score=.82, *, initial=False):
    return [dict(label=k, text=word, line_mode=not initial, screen_line=initial,
                 confidence=score, boxes_count=1)
            for k in (('colour', 'tone', 'frame') if initial else ('colour', 'wide', 'pad'))]


def run(first, second, *, cancelled=lambda:False):
    image = crop()
    send = Mock(return_value=second)
    fast, recover = ar.plan_rapid(image, image, send, cancelled, initial=first)
    send.assert_called_once()
    return fast, recover


def test_reuse_the_existing_three_views():
    image = crop()
    pixels = image.tobytes()
    send = Mock(return_value=rows())
    fast, recover = ar.plan_rapid(image, image, send, lambda:False, initial=rows(initial=True))
    assert fast is None and recover('ملك') == 'مَلَك'
    send.assert_called_once()
    inputs = send.call_args.args[0]
    assert [k for k, _ in inputs] == ['colour', 'wide', 'pad']
    assert len({im.width for k, im in inputs}) == 3
    assert inputs[0][1].size == image.size
    assert image.tobytes() == pixels


@pytest.mark.parametrize('bad', [
    {'label':'tone'}, {'screen_line':False}, {'boxes_count':0}, {'boxes_count':2},
    {'confidence':float('nan')}, {'confidence':True}, {'confidence':1.4},
    {'error':'cancelled'}, {'text':None}
])
def test_bad_initial_rows_cannot_authorize_retry(bad):
    first = rows(initial=True)
    first[0].update(bad)
    assert ar._initial_marks(first) is None


def test_single_marked_view_does_not_change_old_route():
    first = rows('ملك', initial=True)
    first[0]['text'] = 'مَلَك'
    assert ar._initial_marks(first) is None
    fast, recover = run(first, rows('ملك', .98))
    assert fast == 'ملك' and recover is None


def test_no_early_return_on_marked_words():
    first = rows('مرحبًا', .92, initial=True)
    first[2]['text'] = 'مرحبا'
    fast, restore = run(first, rows('مرحبًا', .95))
    assert fast is None and restore('مرحبا') == 'مرحبًا'
    for conflict in ('مرخبا', 'مرحبٌا', 'مرحبًَا', 'مرحبأ', '123'):
        first[2]['text'] = conflict
        assert run(first, rows('مرحبًا', .95))[1]('مرحبا') == 'مرحبا'


@pytest.mark.parametrize('old', ['مَلِك','مَلْك','أملك','ملك!','و ملك','ملَكٌ','ملإ',
                                 'Malik','3','٣','2 3','Ctrl','SHIFT + F','AB','A B 1','A B','x y','o . و >','a b .','a . ٦','x ! ع'])
def test_refinement_does_not_reinterpret_mixed_identifiers(old):
    # The legacy broken-block policy is tested separately in test_arabic_vowel_probe.
    first = ar._initial_marks(rows(initial=True))
    send = Mock()
    assert ar._restore_marks(old, first, ar._scores(rows()), crop(), send, lambda:False) == old
    send.assert_not_called()


@pytest.mark.parametrize('text', ['ملََك','َملك','مَّّلك','مَلّْك','مٌٌلك','مُْلك', 'مل1ك','مَ!','مَ'])
def test_ungrammatical_marks_are_rejected(text):
    assert not ar._legal_marks(text)


def test_combining_order_and_spelling():
    import unicodedata
    text = unicodedata.normalize("NFC", 'رَبِّ')
    assert ar._extends_marks('رَبّ', text)
    assert not ar._extends_marks('رِبّ', text)
    assert not ar._extends_marks('أمر', 'اَمَر')


def test_cancellation_between_reads_is_final():
    fast, recover = run(rows(initial=True), rows(), cancelled=lambda: True)
    assert fast is None and recover is None


def test_reject_weak_predictions_even_on_fragment():
    fast, recover = run(rows(score=.5,initial=True), rows(score=.5))
    assert fast is None and recover('a .') == 'a .'


def test_unmarked_page_is_not_mutated_if_letter_differs():
    fast, recover = run(rows(initial=True), rows())
    assert fast is None and recover('ملاك') == 'ملاك'

def test_conflicting_readings_do_not_add_an_unverified_vowel():
    fast, recover = run(rows('مَلَك', initial=True), rows('مَلِك'))
    assert fast is None and recover('ملك') == 'ملك'

def test_failure_cannot_displace_a_recovered_word():
    send = Mock(side_effect=[rows(), RuntimeError('retry')])
    _, recover = ar.plan_rapid(crop(), crop(), send, lambda:False, initial=rows(initial=True))
    assert recover('') == 'مَلَك'
    send.assert_called_once()


def test_extra_read_is_reserved_for_artifacts():
    send = Mock(side_effect=[rows(), rows()])
    _, recover = ar.plan_rapid(crop(), crop(), send, lambda:False, initial=rows(initial=True))
    assert recover('a .') == 'مَلَك'
    assert send.call_count == 2
    assert len({im.height for _, im in send.call_args.args[0]}) == 1


def test_probe_failure_leaves_page_intact():
    send = Mock(side_effect=[rows(), RuntimeError('retry')])
    _, recover = ar.plan_rapid(crop(), crop(), send, lambda:False, initial=rows(initial=True))
    assert recover('a .') == 'a .'


@pytest.mark.parametrize('advertised,changed', [(True, False), (False, False), (True, True)])
def test_original_reused_only_for_identical_frame_and_supported_worker(monkeypatch, advertised, changed):
    import component_runtime
    import ocr
    from types import SimpleNamespace
    original = crop().convert('RGBA')
    first = rows(initial=True)
    first[0]['can_reuse_colour'] = advertised
    worker = SimpleNamespace(_ar_initial=first, _is_cancelled=lambda: False)
    monkeypatch.setattr(ocr, '_arabic_screen_line', lambda *_: crop())
    monkeypatch.setattr(ocr, '_isolated_rapidocr_enabled', lambda: True)
    monkeypatch.setattr(ocr, '_rapidocr_local_root', lambda: '')
    monkeypatch.setattr(component_runtime, 'managed_runtime', lambda *_: None)
    sent = []

    def request(req, pil_variants, **kw):
        sent.append([k for k, _ in pil_variants])
        return {'results': rows()[1:] if req['reuse_colour'] else rows()}

    def plan(original, gray, probe, cancelled, **kwargs):
        views = ar.line_views(original, gray)
        if changed:
            views[0][1].putpixel((3, 5), (1, 2, 3))
        return probe(views), None

    monkeypatch.setattr(ocr, '_call_native_ocr_worker', request)
    monkeypatch.setattr(ar, 'plan_rapid', plan)
    result, _ = ocr._rapid_screen_read(worker, original)
    assert sent == [['wide', 'pad'] if advertised and not changed else ['colour', 'wide', 'pad']]
    assert [v['label'] for v in result] == ['colour', 'wide', 'pad']
    assert all(v['line_mode'] for v in result)
    assert not first[0]['line_mode']
