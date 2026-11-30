import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit_legal_review_offsets import validate_offset


def test_offsets_cannot_point_outside_supplied_passage_or_change_words():
    raw = "prefixRegla no permite 5 días.suffix"
    end = raw.index("suffix")
    p = {"start": 6, "end": end}
    assert validate_offset(p, "Regla no permite 5 días.", raw, 6, end, "exact")
    assert not validate_offset(p, "permite 5 días.", raw, 16, end, "exact")
    assert not validate_offset(p, "Regla permite 5 días.", raw, 6, end, "whitespace_only")
    assert not validate_offset(p, raw, raw, 0, len(raw), "exact")


def test_whitespace_resegmentation_does_not_repair_numbers_or_accents():
    raw = "cincodías"
    p = {"start": 0, "end": len(raw)}
    assert validate_offset(p, "cinco días", raw, 0, len(raw), "whitespace_only")
    assert not validate_offset(p, "cinco dias", raw, 0, len(raw), "whitespace_only")
    assert not validate_offset(p, "cinco días", raw, False, len(raw), "whitespace_only")
