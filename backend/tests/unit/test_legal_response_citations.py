"""A real quotation is neither a supported claim nor a legally correct answer."""

from dataclasses import replace

import pytest

from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.application.verify_response_citations import (
    verify_response_citations,
)
from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage
from atenex_nova.legal_evidence.domain.response import DraftCitation, ResponseClaim, ResponseDraft


def fixture(text="No procede. Plazo: 15 días.", quote="No procede."):
    passage = LegalPassage("p", "snapshot", "generation", InstrumentVersion("version", "law", "sha"),
                           "extraction", 100, 100 + len(text), text, page_start=2, page_end=3)
    bundle = build_bundle(query_id="q", snapshot_id="snapshot", generation_id="generation",
                          candidates=["p"], inventory={"p": passage}, relations=[],
                          count_tokens=lambda _: 10, tokenizer_id="fixture", token_budget=100)
    claim = ResponseClaim("c", "La medida procede.", (DraftCitation("p", quote),))
    return bundle, ResponseDraft("q", bundle.content_hash, "La medida procede.", (claim,))


def test_source_anchor_has_original_identity_but_never_certifies_inverted_claim():
    bundle, draft = fixture()
    result = verify_response_citations(draft, bundle)
    citation = result.claims[0].citations[0]
    anchor = citation.locations[0]
    assert citation.status == "exact" and result.listed_claims_have_unique_anchors is True
    assert (anchor.start, anchor.end, anchor.original_quote) == (100, 111, "No procede.")
    assert (anchor.snapshot_id, anchor.generation_id, anchor.version_id,
            anchor.source_sha256, anchor.extraction_id) == ("snapshot", "generation", "version", "sha", "extraction")
    assert result.claims[0].semantic_support == result.legal_correctness == "not_evaluated"
    assert result.prose_claim_coverage == "not_evaluated"
    assert result.response_hash == draft.content_hash and result.bundle_hash == bundle.content_hash


@pytest.mark.parametrize("quote", ["Sí procede.", "Plazo: 10 días.", "Plazo: 15 dias.", "  "])
def test_changes_to_negation_numbers_or_accents_are_not_repaired(quote):
    bundle, draft = fixture(quote=quote)
    result = verify_response_citations(draft, bundle, allow_whitespace=True)
    assert result.claims[0].citations[0].status == "invalid_quote"
    assert result.listed_claims_have_unique_anchors is False


def test_whitespace_opt_in_preserves_unicode_offsets_and_original_text():
    bundle, draft = fixture("🙂 No\n procede. Luego.", "No procede.")
    assert verify_response_citations(draft, bundle).claims[0].citations[0].status == "invalid_quote"
    result = verify_response_citations(draft, bundle, allow_whitespace=True)
    cite = result.claims[0].citations[0]
    assert cite.status == "whitespace_only"
    assert (cite.locations[0].start, cite.locations[0].end) == (102, 114)
    assert cite.locations[0].original_quote == "No\n procede."
    assert result.whitespace_equivalence_enabled is True


def test_all_occurrences_retained_and_ambiguous_not_first_occurrence_success():
    bundle, draft = fixture("No procede. Luego: No\nprocede.")
    result = verify_response_citations(draft, bundle, allow_whitespace=True)
    citation = result.claims[0].citations[0]
    assert citation.status == "ambiguous" and len(citation.locations) == 2
    assert result.listed_claims_have_unique_anchors is False


def test_outside_bundle_citation_cannot_be_rescued_from_another_source():
    bundle, draft = fixture()
    claim = replace(draft.claims[0], citations=(DraftCitation("not_supplied", "No procede."),))
    result = verify_response_citations(replace(draft, claims=(claim,)), bundle)
    assert result.claims[0].citations[0].status == "outside_bundle"
    assert result.claims[0].citations[0].locations == ()


@pytest.mark.parametrize("field,value", [("query_id", "other"), ("bundle_hash", "other")])
def test_draft_cannot_cross_question_or_bundle_boundaries(field, value):
    bundle, draft = fixture()
    with pytest.raises(ValueError, match="another query or evidence bundle"):
        verify_response_citations(replace(draft, **{field: value}), bundle)


def test_same_passage_id_with_changed_text_has_different_bundle_hash():
    bundle, draft = fixture()
    changed = replace(bundle.passages[0], text=bundle.passages[0].text.replace("15", "10"))
    with pytest.raises(ValueError, match="another query or evidence bundle"):
        verify_response_citations(draft, replace(bundle, passages=(changed,)))


def test_no_claims_is_unknown_and_uncited_claim_is_not_anchored():
    bundle, draft = fixture()
    assert verify_response_citations(replace(draft, claims=()), bundle).listed_claims_have_unique_anchors is None
    uncited = replace(draft.claims[0], citations=())
    assert verify_response_citations(replace(draft, claims=(uncited,)), bundle).listed_claims_have_unique_anchors is False


def test_duplicate_citations_remain_visible_and_invalid_one_blocks_anchor_diagnostic():
    bundle, draft = fixture()
    claim = replace(draft.claims[0], citations=(*draft.claims[0].citations,
                                              *draft.claims[0].citations, DraftCitation("p", "invented")))
    result = verify_response_citations(replace(draft, claims=(claim,)), bundle)
    assert [c.citation_index for c in result.claims[0].citations] == [0, 1, 2]
    assert result.listed_claims_have_unique_anchors is False


def test_response_identity_changes_with_prose_or_insufficiency():
    _, draft = fixture()
    assert draft.content_hash != replace(draft, answer="Otro texto").content_hash
    assert draft.content_hash != replace(draft, insufficiency="Falta fecha").content_hash


def test_immutable_contracts_reject_duplicate_claims_mutable_lists_and_non_boolean_policy():
    bundle, draft = fixture()
    with pytest.raises(ValueError, match="Duplicate"):
        replace(draft, claims=(draft.claims[0], draft.claims[0]))
    with pytest.raises(ValueError, match="immutable"):
        replace(draft, claims=list(draft.claims))
    with pytest.raises(ValueError, match="immutable"):
        replace(draft.claims[0], citations=list(draft.claims[0].citations))
    with pytest.raises(ValueError, match="boolean"):
        verify_response_citations(draft, bundle, allow_whitespace=1)
