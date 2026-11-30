"""Handcrafted, pre-output fixtures for fixed content and exact occurrence maps."""

import hashlib

import legal_extraction_markdown_projection as projection
import pytest
from legal_extraction_metrics import normalize_text


@pytest.mark.parametrize('native,expected', [
    ('# Título\n\nArtículo **25-A** NO procede.', 'Título Artículo 25-A NO procede.'),
    ('***NO*** y _sí_.', 'NO y sí.'),
    ('268. Primera\n271. Segunda', '268. Primera 271. Segunda'),
    ('001. Primera\n007. Segunda', '001. Primera 007. Segunda'),
    ('2) Primera\n9) Segunda', '2) Primera 9) Segunda'),
    ('1. A\n   - B\n     7. C', '1. A B 7. C'),
    ('> **NO**\n>\n> 12. Caso', 'NO 12. Caso'),
    ('[Artículo 25](https://example.invalid/hidden "título")', 'Artículo 25'),
    ('[regla][r]\n\n[r]: https://example.invalid/hidden', 'regla'),
    ('<https://example.invalid/a>', 'https://example.invalid/a'),
    ('Antes ![oculto 99](https://example.invalid/x.png) después.', 'Antes después.'),
    ('Texto <!-- oculto 99 --> visible', 'Texto visible'),
    ('<!-- comentario oculto -->\n\nVisible', 'Visible'),
    ('<b>Texto</b>', '<b>Texto</b>'),
    ('```txt\n1. **literal**\n```', '1. **literal**'),
    ('    1. **literal**', '1. **literal**'),
    ('` 25-A\nNO `', '25-A NO'),
    ('\\*literal\\* y 25\\-A', '*literal* y 25-A'),
    ('Art&iacute;culo &amp; 25&#45;A', 'Artículo & 25-A'),
    ('| Ref | Dato |\n|---|---|\n|25-A|NO|\n|25-B|SÍ|', 'Ref Dato 25-A NO 25-B SÍ'),
    ('| A | B |\n|---|---|\n| a\\|b | `x` |', 'A B a|b x'),
    ('| A | A |\n|---|---|\n|25|25|', 'A A 25 25'),
    ('| A | B |\n|---|---|\n| | no |', 'A B no'),
    ('Regla  \nNO \\\nprocede.', 'Regla NO procede.'),
    ('**no cierra', '**no cierra'),
    ('[no](sin cierre', '[no](sin cierre'),
    ('A\r\nB\x00C', 'A B\ufffdC'),
    ('', ''),
])
def test_fixed_projection_content_and_full_source_accounting(native, expected):
    result = projection.project_markdown(native)
    assert result['status'] == 'resolved', result['metadata']
    assert result['primary_eligible'] is True
    assert normalize_text(result['text']) == expected
    assert len(result['text']) == len(result['characters'])
    used = {i for item in result['characters'] for a, b in item['raw_spans'] for i in range(a, b)}
    omitted = {i for a, b in result['omitted_raw_spans'] for i in range(a, b)}
    assert not used & omitted and used | omitted == set(range(len(native)))
    assert result['native_utf8_sha256'] == hashlib.sha256(native.encode()).hexdigest()


def test_repeated_numbers_keep_distinct_source_occurrences_in_prose_and_table():
    for native in ('**25-A** y **25-A**', '| Ref | Ref |\n|---|---|\n|25-A|25-A|'):
        result = projection.project_markdown(native)
        assert result['primary_eligible']
        first = result['text'].index('25-A')
        last = result['text'].rindex('25-A')
        assert first != last
        assert result['characters'][first]['raw_spans'] == [[native.index('25-A'), native.index('25-A') + 1]]
        assert result['characters'][last]['raw_spans'] == [[native.rindex('25-A'), native.rindex('25-A') + 1]]


def test_entities_escapes_and_crlf_have_explicit_contributing_spans():
    native = 'A &amp; \\*B\r\nC'
    result = projection.project_markdown(native)
    assert result['primary_eligible']
    amp = result['text'].index('&')
    star = result['text'].index('*')
    newline = result['text'].index('\n')
    assert result['characters'][amp]['raw_spans'] == [[2, 7]]
    assert result['characters'][star]['raw_spans'] == [[8, 10]]
    assert result['characters'][newline]['raw_spans'] == [[11, 13]]


def test_hidden_destinations_and_image_alt_are_retained_as_native_metadata_not_text():
    native = '[visible](https://example.invalid/99) ![ALT25](image.png)'
    result = projection.project_markdown(native)
    assert normalize_text(result['text']) == 'visible'
    assert '99' not in result['text'] and 'ALT25' not in result['text']
    assert next(m for m in result['metadata'] if m['kind'] == 'image_omitted')['alt'] == 'ALT25'


def test_lossy_extra_table_cell_falls_back_to_exact_native_input_once():
    native = '| A | B |\n|---|---|\n| first | last | MUSTKEEP |'
    result = projection.project_markdown(native)
    assert result['status'] == 'unresolved_native_literal_fallback'
    assert result['primary_eligible'] is False and result['text'] == native
    assert result['text'].count('MUSTKEEP') == 1
    assert result['omitted_raw_spans'] == []


def test_parser_version_change_cannot_silently_change_reference_projection(monkeypatch):
    monkeypatch.setattr(projection, 'version', lambda _: 'unreviewed')
    result = projection.project_markdown('**25-A**')
    assert not result['primary_eligible'] and result['text'] == '**25-A**'


@pytest.mark.parametrize('value', [None, 12, b'text'])
def test_missing_or_nontext_output_is_not_imputed_empty(value):
    with pytest.raises(TypeError):
        projection.project_markdown(value)


def test_invalid_unicode_is_not_replaced_with_a_successful_projection():
    with pytest.raises(UnicodeEncodeError):
        projection.project_markdown('\ud800')


def test_plain_text_never_interprets_markdown_or_html_syntax():
    raw = '\ufeff# **NO** &amp; <b>25-A</b>\r\n'
    result = projection.project_content(raw, syntax='plain')
    assert result['text'] == raw and result['parser_version'] is None
    assert result['normalized']['text'] == '# **NO** &amp; <b>25-A</b>'
    assert result['normalized']['characters'][0]['raw_spans'] == [[1, 2]]


@pytest.mark.parametrize('syntax,raw', [
    ('plain', '\ufeffa\u0315\u0300\r\n25-A  \tno'),
    ('markdown', '**a\u0315\u0300**\r\n\r\n25&#45;A'),
    ('markdown', '# NO\n\n| X | X |\n|---|---|\n|25|25|'),
    ('markdown', '  '), ('plain', ''),
])
def test_composed_maps_preserve_normalized_text_and_account_for_every_native_position(syntax, raw):
    result = projection.project_content(raw, syntax=syntax)
    normalized = result['normalized']
    assert normalized['text'] == normalize_text(result['text'])
    assert len(normalized['text']) == len(normalized['characters'])
    used = {i for item in normalized['characters'] for a, b in item['raw_spans'] for i in range(a, b)}
    omitted = {i for a, b in normalized['omitted_raw_spans'] for i in range(a, b)}
    assert used.isdisjoint(omitted) and used | omitted == set(range(len(raw)))
    for item in normalized['characters']:
        expected = {i for a, b in item['projected_spans'] for p in range(a, b)
                    for start, end in result['characters'][p]['raw_spans'] for i in range(start, end)}
        actual = {i for a, b in item['raw_spans'] for i in range(a, b)}
        assert actual == expected


def test_composed_nfc_map_keeps_noncontiguous_native_origins_and_synthetic_separator():
    raw = '**a\u0315\u0300**\n\nNO'
    result = projection.project_content(raw, syntax='markdown')['normalized']
    assert result['text'] == 'à\u0315 NO'
    assert result['characters'][0]['raw_spans'] == [[2, 3], [4, 5]]
    assert result['characters'][1]['raw_spans'] == [[3, 4]]
    assert result['characters'][2]['raw_spans'] == []
    assert result['characters'][2]['synthetic_separator']


def test_unresolved_projection_remains_ineligible_after_normalization(monkeypatch):
    monkeypatch.setattr(projection, 'version', lambda _: 'unreviewed')
    result = projection.project_content('**25-A**', syntax='markdown')
    assert not result['primary_eligible']
    assert result['text'] == result['normalized']['text'] == '**25-A**'


@pytest.mark.parametrize('syntax', [None, '', 'auto', 'html', True])
def test_syntax_must_be_an_explicit_frozen_contract(syntax):
    with pytest.raises(ValueError):
        projection.project_content('NO', syntax=syntax)


@pytest.mark.parametrize('native', [
    '<!-- meta -->VISIBLE<!-- tail -->',
    '<!-- meta -->25-A',
])
def test_comment_block_never_drops_visible_text_after_a_closing_comment(native):
    result = projection.project_content(native, syntax='markdown')
    assert not result['primary_eligible']
    assert result['text'] == native
    assert result['normalized']['text'] == normalize_text(native)
    assert result['omitted_raw_spans'] == []


@pytest.mark.parametrize('native', ['<!-- meta --> <!-- tail -->', '<!-- meta\n line -->\n'])
def test_comment_only_blocks_still_omit_no_visible_text(native):
    result = projection.project_content(native, syntax='markdown')
    assert result['primary_eligible']
    assert result['normalized']['text'] == ''
