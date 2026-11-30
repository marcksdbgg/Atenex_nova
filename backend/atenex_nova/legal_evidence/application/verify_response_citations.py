"""Resolve draft citations only inside the exact evidence supplied to generation."""

from atenex_nova.domain.services.quote_anchor import resolve_quote
from atenex_nova.legal_evidence.domain.models import LegalEvidenceBundle
from atenex_nova.legal_evidence.domain.response import (
    CitationCheck,
    CitationLocation,
    CitationStatus,
    ClaimCitationCheck,
    ResponseCitationCheck,
    ResponseDraft,
)


def verify_response_citations(
    draft: ResponseDraft,
    bundle: LegalEvidenceBundle,
    *,
    allow_whitespace: bool = False,
) -> ResponseCitationCheck:
    """Return all possible anchors in original extraction code-point coordinates.

    The caller must obtain the bundle from an authenticated generation. This
    function neither loads other sources nor upgrades a quote match to support
    for a claim. Passage page ranges are not precise quote page coordinates.
    Duplicate occurrences remain ambiguous; nothing chooses the first match.
    """
    if type(allow_whitespace) is not bool:
        raise ValueError("Whitespace equivalence must be an explicit boolean")
    if draft.query_id != bundle.query_id or draft.bundle_hash != bundle.content_hash:
        raise ValueError("Draft belongs to another query or evidence bundle")
    passages = {p.id: p for p in bundle.passages}
    claims: list[ClaimCitationCheck] = []
    for claim in draft.claims:
        checks: list[CitationCheck] = []
        for index, citation in enumerate(claim.citations):
            passage = passages.get(citation.passage_id)
            if passage is None:
                checks.append(CitationCheck(index, citation, "outside_bundle", ()))
                continue
            matches = resolve_quote(passage.text, citation.quote, allow_whitespace=allow_whitespace)
            locations = tuple(CitationLocation(
                passage.id, passage.snapshot_id, passage.generation_id, passage.version.id,
                passage.version.source_sha256, passage.extraction_id,
                passage.start + match.start, passage.start + match.end,
                match.original_quote, match.match_kind,
            ) for match in matches)
            status: CitationStatus
            if not locations:
                status = "invalid_quote"
            elif len(locations) > 1:
                status = "ambiguous"
            else:
                status = locations[0].match_kind
            checks.append(CitationCheck(index, citation, status, locations))
        claims.append(ClaimCitationCheck(claim.id, tuple(checks), bool(checks) and all(
            check.status in {"exact", "whitespace_only"} for check in checks)))
    return ResponseCitationCheck(
        draft.query_id, bundle.content_hash, draft.content_hash, allow_whitespace, tuple(claims),
        all(claim.has_unique_anchors for claim in claims) if claims else None,
    )
