"""Citation rendering equivalence must not repair material legal changes."""

from atenex_nova.domain.services.quote_anchor import resolve_quote


def test_whitespace_is_opt_in_and_preserves_original_offsets():
    text = "Inicio. No\n procede\tla medida. Final."
    quote = "No procede la medida."
    assert resolve_quote(text, quote) == ()
    result = resolve_quote(text, quote, allow_whitespace=True)
    assert len(result) == 1
    assert result[0].match_kind == "whitespace_only"
    assert text[result[0].start:result[0].end] == "No\n procede\tla medida."


def test_negation_numbers_and_punctuation_are_not_repaired():
    text = "No procede. Plazo: 15 días."
    for quote in ("Sí procede.", "No procede!", "Plazo: 10 días.", "Plazo: 15 dias."):
        assert resolve_quote(text, quote, allow_whitespace=True) == ()


def test_duplicate_occurrences_are_explicit_including_rendering_variants():
    result = resolve_quote("No procede. Luego: No\nprocede.", "No procede.", allow_whitespace=True)
    assert len(result) == 2
    assert [r.match_kind for r in result] == ["exact", "whitespace_only"]


def test_blank_quote_and_unicode_offsets():
    assert resolve_quote("Hola", "\n\t", allow_whitespace=True) == ()
    text = "áñ🙂 No\r\n\tprocede"
    result = resolve_quote(text, "No procede", allow_whitespace=True)
    assert result[0].start == 4
    assert result[0].end == len(text)


def test_exact_match_not_double_counted():
    result = resolve_quote("No procede.", "No procede.", allow_whitespace=True)
    assert len(result) == 1
    assert result[0].match_kind == "exact"


def test_boundary_whitespace_does_not_make_exact_occurrence_ambiguous():
    text = "Inicio.\tNo\n procede.\n Final."
    quote = "\tNo\n procede.\n"
    result = resolve_quote(text, quote, allow_whitespace=True)
    assert len(result) == 1
    assert result[0].match_kind == "exact"
    assert text[result[0].start:result[0].end] == quote


def test_boundary_whitespace_deduplication_keeps_distinct_occurrences():
    text = "No procede.\nLuego: No\tprocede."
    result = resolve_quote(text, "No procede.\n", allow_whitespace=True)
    assert len(result) == 2
    assert [r.match_kind for r in result] == ["exact", "whitespace_only"]
    assert result[0].original_quote == "No procede.\n"
    assert result[1].original_quote == "No\tprocede."
