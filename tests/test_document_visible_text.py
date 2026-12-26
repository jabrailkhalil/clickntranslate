"""Document import should preserve boundaries without duplicate or fallback text."""
import zipfile

import pytest

from document_parser import parse_document


@pytest.mark.parametrize('markup,lines', [
    ('<dl><dt>Source</dt><dd>Russian</dd><dt>Target</dt><dd>العربية</dd></dl>',
     ['Source', 'Russian', 'Target', 'العربية']),
    ('<title>FAQ</title><body>How to play</body>', ['FAQ', 'How to play']),
    ('<details><summary>Save</summary>Press <b>Ctrl</b>+S</details>', ['Save', 'Press Ctrl+S']),
    ('<fieldset><legend>User</legend>Name</fieldset>', ['User', 'Name']),
    ('<select><option>Ja</option><option>Nein</option></select>', ['Ja', 'Nein']),
    ('Click <template><div>placeholder</div><template><br>sample</template></template>here',
     ['Click here']),
    ('<ol><li>A<template><p>not selected</p></template>B</li><li>C</li></ol>', ['AB', 'C']),
])
def test_html_visible_units_are_not_glued_together_or_filled_with_templates(tmp_path, markup, lines):
    path = tmp_path / 'help.html'
    path.write_text(markup, encoding='utf-8')
    assert [s for s in parse_document(path).text.splitlines() if s] == lines


@pytest.mark.parametrize('fallback', [b'abc', b'{x}', b'\\{}', b'\r\n}'])
def test_rtf_unicode_binary_fallback_consumes_all_its_bytes_as_a_single_unit(tmp_path, fallback):
    path = tmp_path / 'symbol.rtf'
    path.write_bytes(rb'{\rtf1\ansi\uc1 Hello \u945\bin3 ' + fallback + b' world}')
    assert parse_document(path).text == 'Hello α world'


def test_word_moved_paragraphs_and_runs_are_translated_only_at_their_final_position(tmp_path):
    path = tmp_path / 'revisions.docx'
    doc = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           '<w:body><w:p><w:r><w:t>Hello</w:t></w:r>'
           '<w:moveFrom w:id="1"><w:r><w:t> World</w:t></w:r></w:moveFrom></w:p>'
           '<w:p><w:r><w:t>New</w:t></w:r><w:moveTo w:id="2">'
           '<w:r><w:t> World</w:t></w:r></w:moveTo></w:p>'
           '<w:moveFrom w:id="3"><w:p><w:r><w:t>Old copy</w:t></w:r></w:p></w:moveFrom>'
           '<w:ins w:id="4"><w:p><w:r><w:t>Inserted</w:t></w:r></w:p></w:ins></w:body></w:document>')
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('word/document.xml', doc)
    assert parse_document(path).text == 'Hello\n\nNew World\n\nInserted'
