import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage
from pack_legal_e0_structural import attach_reviewed_anchors


def test_attachment_uses_exact_source_extraction_and_open_overlap_not_number_or_text():
    version = InstrumentVersion("v", "i", "source")
    root = LegalPassage("root", "s", "g", version, "extract", 10, 15, "12345")
    same = replace(root, id="anchor", start=12, end=18, text="345678")
    other_source = replace(same, id="wrong-source", version=replace(version, source_sha256="other"))
    other_extraction = replace(same, id="wrong-extraction", extraction_id="other")
    adjacent = replace(same, id="adjacent", start=15, end=21)
    inventory = {p.id: p for p in (root, same, other_source, other_extraction, adjacent)}
    ordered, attachments = attach_reviewed_anchors(["root"], inventory, set(inventory) - {"root"})
    assert ordered == ["root", "anchor"]
    assert attachments == [{"window_id": "root", "anchor_id": "anchor", "kind": "exact_source_interval_overlap"}]


def test_repeated_overlapping_windows_keep_one_anchor_but_record_both_origins():
    version = InstrumentVersion("v", "i", "source")
    a = LegalPassage("a", "s", "g", version, "extract", 0, 5, "12345")
    b = replace(a, id="b", start=2, end=7, text="34567")
    anchor = replace(a, id="anchor", start=3, end=6, text="456")
    ordered, attachments = attach_reviewed_anchors(["a", "b"], {p.id: p for p in (a, b, anchor)}, {"anchor"})
    assert ordered == ["a", "anchor", "b"]
    assert [row["window_id"] for row in attachments] == ["a", "b"]
