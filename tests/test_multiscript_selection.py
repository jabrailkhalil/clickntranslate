"""Conservative reading of explicitly selected single lines. No model downloads."""
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw, ImageOps

import ocr
import rapidocr_models
import screen_reader as reader


def blocks(gap=1, mode='L', bg=255, fg=0):
    im = Image.new(mode, (52, 16), bg)
    pen = ImageDraw.Draw(im)
    for n in range(4):
        x = 3 + n*10 + (gap-1 if n > 1 else 0)
        pen.rectangle((x, 3, x+8, 12), outline=fg)
    return im


def votes(text='Read', value=.97):
    return [dict(label=label, screen_line=True, confidence=value, text=text, boxes_count=1)
            for label in ('colour', 'tone', 'frame')]


def test_selection_opposite_polarity_and_equal_luma():
    light = reader.analyze(blocks())
    dark = reader.analyze(ImageOps.invert(blocks()))
    colour = blocks(mode='RGB', bg=(255, 0, 0), fg=(0, 130, 0))
    assert colour.convert('L').getextrema()[0] == colour.convert('L').getextrema()[1]
    result = reader.analyze(colour)
    assert light[0].tobytes() == dark[0].tobytes() == result[0].tobytes()
    assert result[1:] == (10, 1)
    assert reader.tess_views(dark)[-1].getpixel((0, 0)) == 255
    assert [label for label, im in reader.rapid_views(colour, result)] == ['colour', 'tone', 'frame']


def test_selection_rejects_nonlines_and_transparency():
    double = Image.new('L', (52, 32), 255)
    double.paste(blocks(), (0, 0))
    double.paste(blocks(), (0, 16))
    clipped = blocks().crop((3, 0, 52, 16))
    faint = blocks(fg=231)
    transparent = blocks().convert('RGBA')
    transparent.putalpha(254)
    for im in (double, clipped, faint, transparent, None, blocks().convert('P'),
               Image.new('L', (60, 16)), blocks().resize((801, 80)), blocks().resize((20, 10))):
        assert reader.analyze(im) is None


@pytest.mark.parametrize('lang,text', [('ja', 'カメラ'), ('zh', '设置'), ('ko', '가나다라'),
                                       ('ar', 'مرحبا'), ('ru', 'Язык'), ('en', "It's 3")])
def test_vote_guards(lang, text):
    f = reader.analyze(blocks())
    r = votes(text)
    assert reader.rapid_consensus(r, lang, f) == (text, None)
    r[1]['text'] = 'another'
    assert reader.rapid_consensus(r, lang, f) == (None, text)
    r[2]['confidence'] = .6
    assert reader.rapid_consensus(r, lang, f) == (None, None)


@pytest.mark.parametrize('overrides', [dict(label='tone'), dict(boxes_count=2), dict(error='worker'),
                                      dict(screen_line=False), dict(confidence=True), dict(confidence=None),
                                      dict(confidence=1.5), dict(confidence=float('nan')),
                                      dict(confidence=10**1000), dict(text=None)])
def test_bad_responses_fail_closed(overrides):
    r = votes()
    r[0].update(overrides)
    assert reader.rapid_consensus(r, 'en', reader.analyze(blocks())) == (None, None)


def test_disagreement_marks_scripts_and_sizes():
    f = reader.analyze(blocks())
    for text, lang in [('1234', 'en'), ('more', 'ru'), ('море', 'en'), ('я', 'ru'),
                       ('文字', 'unknown'), ('S'*73, 'en'), ('مَلَك', 'ar')]:
        assert reader.rapid_consensus(votes(text), lang, f) == (None, None)
    rows = votes('ملك')
    rows[2]['text'] = 'مَلَك'
    assert reader.rapid_consensus(rows, 'ar', f) == (None, None)
    assert reader.rapid_consensus(rows[:2], 'ar', f) == (None, None)


def test_real_gutter_changes_only_hangul():
    tight, apart = reader.analyze(blocks()), reader.analyze(blocks(gap=5))
    assert reader.recover_spacing('가 나 다 라', 'ko', tight) == '가나다라'
    assert reader.recover_spacing('가나다라', 'ko', apart) == '가나 다라'
    for text, lang in [('スキップ', 'ja'), ('软件设置', 'zh'), ('가 나 3라', 'ko'),
                       ('가나'+'\n'+'다라', 'ko'), ('가 나다라!', 'ko'), ('가나', 'ko')]:
        assert reader.recover_spacing(text, lang, apart) == text
    assert reader.recover_spacing('가 나 다 라', 'ko', None) == '가 나 다 라'


def test_rescue_keeps_errors_numbers_and_marks():
    assert reader.rescue_fragment('', 'empty', 'Apple', 'en')
    assert reader.rescue_fragment('Ap', None, 'Apple', 'en')
    for s, why in [('', 'cancelled'), ('', 'rapidocr_unavailable'), ('', 'rapidocr_error'),
                   ('', 'unknown'), ('Alps', ''), ('AB2', ''), ('A\nB', '')]:
        assert not reader.rescue_fragment(s, why, 'Apple', 'en')
    assert not reader.rescue_fragment('مَلَك', None, 'مساعدات', 'ar')


def test_tesseract_votes_use_both_views_and_independent_veto():
    f = reader.analyze(blocks())
    def t(s, c):
        return dict(text=[s], conf=[str(c)], left=[3], top=[3], width=[30], height=[10])
    agree = t('Read', 95)
    assert reader.tess_consensus([agree]*4, 'en', f) == 'Read'
    for ds in ([agree]*3, [agree]*3 + [t('Road', 98)], [t('Road', 88)]+[agree]*3,
               [agree]*3+[t('Read', 52)], [t('Read', 77)]*5, [t('Read', 'nan')]*5):
        assert reader.tess_consensus(ds, 'en', f) is None


def test_feature_opt_in_and_abstention(monkeypatch):
    w = SimpleNamespace(_is_cancelled=lambda: False, language_code='en', join_paragraphs=True)
    monkeypatch.setattr(ocr, '_SCREEN_READER', False)
    assert ocr._selection_features(w, blocks()) is None
    monkeypatch.setattr(ocr, '_SCREEN_READER', True)
    assert ocr._selection_features(w, blocks()) is not None
    for attr, value in [('language_code', 'auto'), ('language_code', 'es'),
                        ('join_paragraphs', False), ('_is_cancelled', lambda: True)]:
        with monkeypatch.context() as m:
            m.setattr(w, attr, value)
            assert ocr._selection_features(w, blocks()) is None
    monkeypatch.setattr(reader, 'analyze', Mock(side_effect=RuntimeError))
    assert ocr._selection_features(w, blocks()) is None


def test_detector_settings_unchanged_on_failure():
    class Engine:
        use_cls = use_det = True

        def _load_rec_model(self):
            pass

        def __call__(self, _image):
            assert not self.use_cls and not self.use_det
            raise RuntimeError('invalid')
    page = Engine()
    with pytest.raises(RuntimeError):
        reader.read_without_detection(page, blocks(), 'en')
    assert page.use_cls and page.use_det


def test_optional_rapid_model_bindings(monkeypatch):
    monkeypatch.delenv('CLICKNTRANSLATE_MULTISCRIPT_OCR', raising=False)
    initial = runpy.run_path(rapidocr_models.__file__)
    assert 'korean' not in initial['MODEL_ASSETS']
    monkeypatch.setenv('CLICKNTRANSLATE_MULTISCRIPT_OCR', '1')
    extra = runpy.run_path(rapidocr_models.__file__)
    if sys.platform == 'win32':
        assert extra['LANGUAGE_MODELS']['ja'] == 'ch'
        assert extra['LANGUAGE_MODELS']['ko'] == 'korean'
        assert extra['MODEL_ASSETS']['korean'][1] == 13488748
    else:
        assert initial['MODEL_ASSETS'] == extra['MODEL_ASSETS']


def test_dim_and_bright_lines_are_not_one_selection():
    image = Image.new("L", (52, 48), 0)
    image.paste(blocks(bg=0, fg=65), (0, 0))
    image.paste(blocks(bg=0, fg=255), (0, 32))
    assert reader.analyze(image) is None
    assert reader.analyze(ImageOps.invert(image)) is None


def test_early_result_requires_worker_ack_and_client_confidence():
    f = reader.analyze(blocks())
    r = votes('Ready', .999)[0]
    assert reader.rapid_consensus([r], 'en', f) == (None, None)
    r['early_line'] = True
    assert reader.rapid_consensus([r], 'en', f) == ('Ready', None)
    for fields in [dict(confidence=.91), dict(label='tone'), dict(error='broken'),
                   dict(text='33'), dict(confidence=1.1), dict(screen_line=False)]:
        assert reader.rapid_consensus([{**r, **fields}], 'en', f) == (None, None)
    assert reader.rapid_consensus([{**r, 'text': 'اقرأ'}], 'ar', f) == (None, None)
    assert reader.rapid_consensus(votes('Count 0/1', .95), 'en', f) == (None, None)


def test_tied_original_requires_clear_support():
    f = reader.analyze(blocks())
    r = votes('Text', .974)
    r[1]['text'] = 'Test'
    assert reader.rapid_consensus(r, 'en', f) == (None, 'Text')
    r[1]['confidence'] = .951
    assert reader.rapid_consensus(r, 'en', f) == ('Text', None)
    assert reader.rapid_consensus(votes('保存 OCR', .98), 'zh', f) == ('保存 OCR', None)


def test_fast_tesseract_does_not_commit_to_internal_cjk_space():
    def row(s):
        return dict(text=[s], conf=['95'], left=[3], top=[3], width=[30], height=[10])
    f = reader.analyze(blocks())
    assert reader.tess_consensus([row('マーケッ ト')] * 4, 'ja', f) is None
    assert reader.tess_consensus([row('软件 设置')] * 4, 'zh', f) is None
    high = votes('Text 123', .97)[0]
    assert reader.confident_original(high, 'en', f) is None
    assert reader.confident_original(votes('Words', .95)[0], 'en', f) == 'Words'


@pytest.mark.parametrize('lang', ['ru', 'en'])
def test_compact_selection_preserves_faint_marks(lang):
    im = ImageOps.expand(blocks(), 3, 255)
    f = reader.analyze(im)
    assert reader.compact_line(im, f, lang).height == 14
    assert reader.compact_line(im, f, 'ar') is None
    plane = f[0].copy()
    plane.putpixel((1, 1), 195)
    assert reader.compact_line(im, (plane, *f[1:]), lang) is None


@pytest.mark.parametrize('accept', [False, True])
def test_local_views_preserve_fallback(monkeypatch, accept):
    import ocr_worker
    im = ImageOps.expand(blocks(), 3, 255).convert('RGB')
    seen = []

    def read(engine, image, lang):
        seen.append(image.size)
        return .99 if accept else .3

    monkeypatch.setattr(reader, 'read_without_detection', read)
    monkeypatch.setattr(ocr_worker, '_result_for_items',
                        lambda name, score, ms: dict(votes('Ready', score)[0], label=name))
    rows = ocr_worker._recognize_local_line(None, im, 'en')
    if accept:
        assert len(seen) == 1 and rows[0]['compact'] and rows[0]['early_line']
    else:
        assert len(seen) == 4 and seen[1] == im.size
        assert [r['label'] for r in rows] == ['colour', 'tone', 'frame']
    assert seen[0][1] == 14



@pytest.mark.parametrize('lang,word', [('zh', '设置'), ('ko', '방직소'), ('ja', 'メニュー')])
def test_textured_panel_requires_confidence_and_plausible_width(lang, word):
    row = votes(word, .99)[0]
    assert reader.edge_text(row, lang, (42, 25), 16) == word
    assert reader.edge_text(row, lang, (350, 25), 16) is None
    for invalid in [dict(confidence=.8), dict(confidence=True), dict(label='tone'),
                    dict(boxes_count=2), dict(error='failed'), dict(confidence=float('nan'))]:
        assert reader.edge_text({**row, **invalid}, lang, (42, 25), 16) is None


def test_edge_line_is_bounded_and_respects_language():
    single = blocks()
    assert reader.edge_line(single, 'ja') == 10
    assert reader.edge_line(single, 'ar') is None
    double = Image.new('L', (52, 33), 255)
    double.paste(single)
    double.paste(single, (0, 17))
    assert reader.edge_line(double, 'ja') is None
    assert reader.edge_line(Image.new('RGB', (1250, 50)), 'ja') is None
    assert reader.edge_line(Image.new('RGBA', (88, 30)), 'zh') is None


def test_faint_subtitle_keeps_page_detection():
    single = blocks()
    double = Image.new('L', (52, 32), 255)
    double.paste(single)
    double.paste(blocks(fg=155), (0, 16))
    assert reader.faded_row(double)
    assert reader.faded_row(ImageOps.invert(double))
    assert not reader.faded_row(ImageOps.expand(single, 6, 255))


def test_same_shape_requires_a_real_cyrillic_read():
    assert reader.matches_mixed_script('OСTATOK', 'ОСТАТОК')
    assert not reader.matches_mixed_script('OCTATOK', 'ОСТАТОК')
    assert not reader.matches_mixed_script('ОТВЕТ TEST', 'ОТВЕТ ТЕSТ')
    assert not reader.matches_mixed_script('ОТВЕТ TOP', 'ОТВЕТ ТОР')
    assert not reader.matches_mixed_script('OСTATOK', 'ОСТАТОКИ')
    assert not reader.matches_mixed_script('OСTATOK 1', 'ОСТАТОК')
    assert reader.russian_alternative(votes('ОСТАТОК', .66), reader.analyze(blocks())) is None
    assert reader.russian_alternative(votes('ОСТАТОК', .96), reader.analyze(blocks())) == 'ОСТАТОК'


@pytest.mark.parametrize('lang,amount', [('ja', '11,906名'), ('ko', '2,650,000원'), ('zh', '1,200元')])
def test_grouped_amount_requires_three_confident_readings(lang, amount):
    features = reader.analyze(blocks())
    assert reader.rapid_consensus(votes(amount, .96), lang, features)[0] == amount
    for bad in ['0/1', '123,00元', '2,320', '32,222a', '11,900  名']:
        assert not reader._unit_reading(bad, lang)
    assert reader.rapid_consensus(votes(amount, .8), lang, features)[0] is None
    mixed = votes(amount, .94)
    mixed[-1]['text'] = '0/1'
    assert reader.rapid_consensus(mixed, lang, features)[0] is None


def test_two_page_gate_checks_script_confidence_and_shape():
    rows = [dict(label=label, text='戻る', confidence=.93, boxes_count=1)
            for label in ('raw', 'enhanced')]
    assert reader.matching_pages(rows, 'ja')
    for bad in [None, rows[:1], rows[::-1], rows + [rows[1]], [None, rows[1]]]:
        assert not reader.matching_pages(bad, 'ja')
    for change in [dict(error='error'), dict(boxes_count=2), dict(text='戻ろ'),
                   dict(confidence=.88), dict(confidence=True), dict(confidence=float('nan'))]:
        assert not reader.matching_pages([rows[0], {**rows[1], **change}], 'ja')
    for text in ['戻る1', '     ', '戻\nる', 'OK', '戻'*81]:
        assert not reader.matching_pages([{**r, 'text': text} for r in rows], 'ja')
    assert not reader.matching_pages(rows, 'ru')


@pytest.mark.parametrize('path', ['line', 'page', 'cancel'])
def test_delayed_page_preparation(monkeypatch, path):
    worker = ocr.RapidOCRWorker(None, 'primary', 'delayed')
    worker.word_image = blocks()
    worker.language_code = 'en'
    result = []
    worker.result_ready.connect(result.append)
    prepare = Mock(return_value=[('raw', worker.word_image)])
    page = Mock(return_value=('Page', None))
    def select(w, image):
        if path == 'cancel':
            w.cancel()
        return ('Line' if path == 'line' else '', None)
    for k, v in [('_SCREEN_READER', True), ('_ARABIC_SCREEN_CHECK', False),
                 ('_confirmed_area_word', lambda *args: None), ('_rapid_selection', select),
                 ('_area_variants', prepare), ('_recognize_rapidocr_variants', page)]:
        monkeypatch.setattr(ocr, k, v)
    worker.run()
    assert result == {'line': ['Line'], 'page': ['Page'], 'cancel': []}[path]
    assert prepare.call_count == page.call_count == int(path == 'page')
    if path == 'page':
        assert page.call_args.args[0][0][1].mode == 'RGB'


def test_compact_page_does_not_remove_korean_spaces():
    rows = [dict(label=label, text='\uc218\uba74\ud488\uc9c8', confidence=.999, boxes_count=1)
            for label in ('raw', 'enhanced')]
    assert not reader.matching_pages(rows, 'ko')


@pytest.mark.parametrize('lang,caption', [('ja','速度+25'), ('ko','작업 단계 10'), ('zh','攻击-3')])
def test_small_bonus_or_level_needs_three_agreeing_views(lang, caption):
    features = reader.analyze(blocks())
    assert reader.rapid_consensus(votes(caption, .94), lang, features)[0] == caption
    for bad in ['0/1', '12345', '공격 0/1', '攻撃+05', '시각 12:45', '攻撃+1250', '攻撃+5.0']:
        assert reader.rapid_consensus(votes(bad, .94), lang, features)[0] is None
    weak = votes(caption, .94)
    weak[2]['confidence'] = .92
    assert reader.rapid_consensus(weak, lang, features)[0] is None
    split = votes(caption, .94)
    split[2]['text'] += '1'
    assert reader.rapid_consensus(split, lang, features)[0] is None
