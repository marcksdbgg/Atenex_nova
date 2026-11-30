"""The guard flags literal number and polarity-marker mismatches; it never approves."""

import pytest

from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.application.guard_claim_quote import (
    guard_claim_against_quote,
    guard_response,
)
from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage
from atenex_nova.legal_evidence.domain.response import DraftCitation, ResponseClaim, ResponseDraft

PASSAGE = ("Artículo 37. No procede la variación de la medida, salvo sentencia firme. "
           "El plazo para apelar es de 15 días hábiles. La reparación asciende a S/ 10,000.00 soles.")


def kinds(result):
    return [(w.kind, w.token) for w in result.warnings]


def test_identical_claim_and_quote_raise_nothing_and_still_approve_nothing():
    quote = "El plazo para apelar es de 15 días hábiles."
    result = guard_claim_against_quote(quote, quote, PASSAGE)
    assert result.warnings == () and result.quote_anchor == "exact" and result.needs_review is False
    assert result.judgement == "not_a_correctness_judgement"
    assert result.semantic_support == "not_evaluated"
    assert result.absence_of_warnings_is_support is False


@pytest.mark.parametrize("claim,quote,token,category", [
    ("El plazo para apelar es de 30 días hábiles.", "El plazo para apelar es de 15 días hábiles.", "30", "deadline"),
    ("La reparación asciende a S/ 90,000.00.", "La reparación asciende a S/ 10,000.00 soles.", "90,000.00", "amount"),
    ("La reparación asciende a S/ 10.000,00.", "La reparación asciende a S/ 10,000.00 soles.", "10.000,00", "amount"),
    ("Lo dispone el artículo 38.", "No procede la variación de la medida", "38", "article"),
    ("Se aplica a 4 imputados.", "No procede la variación de la medida", "4", "number"),
])
def test_claim_number_absent_from_quote_and_passage_is_flagged_with_its_category(claim, quote, token, category):
    result = guard_claim_against_quote(claim, quote, PASSAGE)
    warning = next(w for w in result.warnings if w.kind == "claim_number_absent_from_quote")
    assert (warning.token, warning.category, warning.in_passage) == (token, category, False)


def test_number_outside_the_quote_but_inside_the_passage_is_flagged_as_such():
    result = guard_claim_against_quote("El artículo 37 fija 15 días.", "No procede la variación de la medida", PASSAGE)
    rows = {w.token: w.in_passage for w in result.warnings if w.kind == "claim_number_absent_from_quote"}
    assert rows == {"37": True, "15": True}


def test_number_words_equal_digits_in_both_directions_but_different_values_do_not():
    quote = "será reprimido con ciento ochenta a trescientos sesenta y cinco días-multa en cuarenta y ocho horas"
    assert guard_claim_against_quote("Son 180 a 365 días-multa en 48 horas.", quote, quote).warnings == ()
    assert guard_claim_against_quote("Son quince días.", "El plazo es de 15 días.", None).warnings[1:] == ()
    flagged = guard_claim_against_quote("Son 24 horas y treinta y un días.", quote, quote)
    assert kinds(flagged) == [("claim_number_absent_from_quote", "24"),
                              ("claim_number_absent_from_quote", "treinta y un")]


def test_articles_un_una_are_not_numbers():
    result = guard_claim_against_quote("Una persona presenta un recurso.", "El afectado recurre.", "El afectado recurre.")
    assert result.warnings == ()


def test_article_reference_may_be_split_in_the_quote_but_other_numbers_may_not():
    quote = "Artículo 37 ... 1) No cabe recusación, salvo por el afectado."
    assert guard_claim_against_quote("El artículo 37.1 no admite recusación, salvo el afectado.", quote, quote).warnings == ()
    grouped = guard_claim_against_quote("El monto es S/ 1.500 y no más, salvo pacto.", "No más de S/ 1 500, salvo pacto.", None)
    assert ("claim_number_absent_from_quote", "1.500") in kinds(grouped)


def test_roman_article_number_is_compared_only_after_an_article_keyword():
    quote = "Artículo VII. Vigencia e interpretación de la Ley procesal penal"
    assert guard_claim_against_quote("El artículo VII regula la vigencia.", quote, quote).warnings == ()
    assert kinds(guard_claim_against_quote("El artículo VIII regula la vigencia.", quote, quote)) == [
        ("claim_number_absent_from_quote", "VIII")]
    # "CC" and "DL" are abbreviations, not numbers, without the keyword.
    assert guard_claim_against_quote("El CC y el DL lo regulan.", quote, quote).warnings == ()


@pytest.mark.parametrize("claim,quote,kind,family", [
    ("Sí procede la variación de la medida.", "No procede la variación de la medida", "polarity_marker_only_in_quote", "negation"),
    ("No procede la apelación.", "El plazo para apelar es de 15 días hábiles.", "polarity_marker_only_in_claim", "negation"),
    ("Nunca procede la variación.", "procede la variación de la medida", "polarity_marker_only_in_claim", "negation"),
    ("No procede la variación de la medida.", "No procede la variación de la medida, salvo sentencia firme.",
     "polarity_marker_only_in_quote", "exception"),
    ("No procede, excepto con sentencia.", "No procede la variación de la medida", "polarity_marker_only_in_claim", "exception"),
    ("Procede solo si hay sentencia firme.", "procede la variación de la medida", "polarity_marker_only_in_claim", "restriction"),
])
def test_polarity_marker_present_on_one_side_only_is_flagged(claim, quote, kind, family):
    result = guard_claim_against_quote(claim, quote, PASSAGE)
    assert (kind, family) in kinds(result)


def test_abbreviated_numero_is_not_a_negation_and_equivalent_markers_share_a_family():
    assert guard_claim_against_quote("La Ley No 957 rige.", "La Ley N° 957 rige.", None).warnings[1:] == ()
    same_family = guard_claim_against_quote("Procede, excepto con sentencia firme.", "procede, salvo sentencia firme.", None)
    assert [w.kind for w in same_family.warnings] == ["passage_unavailable"]


def test_regrouped_digits_are_a_mismatch_where_the_all_whitespace_policy_would_admit_them():
    text = "Los incisos 1 2 y 3 fijan S/ 1 500 2 000 soles."
    for quote, groups in (("incisos 12 y 3", "12 3"), ("S/ 15 002 000 soles", "15 002 000")):
        result = guard_claim_against_quote(quote, quote, text)
        assert result.quote_anchor == "all_whitespace_only"
        assert ("quote_digit_regrouping", groups) in kinds(result)
    # Whitespace runs are the resolver's equivalence: no regrouping, no warning.
    clean = guard_claim_against_quote("incisos 1 2 y 3", "incisos 1  2 y 3", text)
    assert clean.quote_anchor == "whitespace_only" and clean.warnings == ()
    # Non-numeric re-segmentation is reported through the anchor state only.
    joined = guard_claim_against_quote("Artículo 37. Normas", "Artículo 37. Normas", "Artículo37.Normas especiales")
    assert joined.quote_anchor == "all_whitespace_only" and joined.warnings == ()


def test_unanchored_quote_and_unavailable_passage_are_reported_not_silently_compared():
    absent = guard_claim_against_quote("Procede.", "Sí procede la variación.", PASSAGE)
    assert absent.quote_anchor == "absent" and kinds(absent)[0] == ("quote_not_anchored", "")
    blank = guard_claim_against_quote("Procede.", "   ", PASSAGE)
    assert blank.quote_anchor == "absent"
    outside = guard_claim_against_quote("Son 30 días.", "El plazo es de 15 días.", None)
    assert outside.quote_anchor == "passage_unavailable"
    assert [(w.kind, w.in_passage) for w in outside.warnings] == [
        ("passage_unavailable", None), ("claim_number_absent_from_quote", None)]


@pytest.mark.parametrize("claim,quote", [
    ("La variación es improcedente.", "procede la variación de la medida"),                       # antonym
    ("El plazo para apelar es de 15 días naturales.", "El plazo para apelar es de 15 días hábiles."),  # unit
    ("El fiscal puede apelar en 15 días.", "El plazo para apelar es de 15 días hábiles."),          # subject added
])
def test_documented_limit_semantic_changes_without_a_listed_surface_pattern_are_not_detected(claim, quote):
    result = guard_claim_against_quote(claim, quote, PASSAGE)
    assert result.warnings == ()
    assert result.absence_of_warnings_is_support is False and result.semantic_support == "not_evaluated"


def bundle_and_draft(claims):
    passage = LegalPassage("p", "snapshot", "generation", InstrumentVersion("version", "law", "sha"),
                           "extraction", 0, len(PASSAGE), PASSAGE)
    bundle = build_bundle(query_id="q", snapshot_id="snapshot", generation_id="generation",
                          candidates=["p"], inventory={"p": passage}, relations=[],
                          count_tokens=lambda _: 10, tokenizer_id="fixture", token_budget=100)
    return bundle, ResponseDraft("q", bundle.content_hash, "Respuesta.", tuple(claims))


def test_response_report_covers_every_citation_uncited_claims_and_outside_passages():
    bundle, draft = bundle_and_draft([
        ResponseClaim("c1", "El plazo para apelar es de 15 días hábiles.",
                      (DraftCitation("p", "El plazo para apelar es de 15 días hábiles."),)),
        ResponseClaim("c2", "El plazo es de 30 días.", (DraftCitation("p", "El plazo para apelar es de 15 días hábiles."),
                                                         DraftCitation("otro", "El plazo es de 30 días."))),
        ResponseClaim("c3", "La indemnización es de 750 soles."),
    ])
    report = guard_response(draft, bundle)
    assert [(c.claim_id, c.citation_index, [w.kind for w in c.result.warnings]) for c in report.checks] == [
        ("c1", 0, []),
        ("c2", 0, ["claim_number_absent_from_quote"]),
        ("c2", 1, ["passage_unavailable"]),
        ("c3", None, ["claim_without_citation"]),
    ]
    assert report.needs_review is True and len(report.warnings) == 3
    assert report.judgement == "not_a_correctness_judgement"
    assert report.semantic_support == report.legal_correctness == "not_evaluated"
    assert report.absence_of_warnings_is_support is False
    assert (report.bundle_hash, report.response_hash) == (bundle.content_hash, draft.content_hash)


def test_response_report_rejects_a_draft_bound_to_another_bundle():
    bundle, draft = bundle_and_draft([ResponseClaim("c1", "Procede.")])
    other = ResponseDraft("q", "0" * 64, "Respuesta.", draft.claims)
    with pytest.raises(ValueError, match="another query or evidence bundle"):
        guard_response(other, bundle)
