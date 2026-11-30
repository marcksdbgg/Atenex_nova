import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    load_active_inventory,
    publish_inventory,
)
from publish_legal_e0_inventory import _publish_complete_directory


def write_inventory(staging):
    p = LegalPassage("p", "s", "staging", InstrumentVersion("v", "i", "source"), "raw", 0, 5, "regla")
    return publish_inventory(FileGenerationStore(staging / "store"), snapshot_id="s",
                             passages=[p], relations=[]).reference


def test_receipt_failure_leaves_only_staging_and_retry_can_complete(tmp_path):
    output = tmp_path / "publication"

    def fail_receipt(staging):
        write_inventory(staging)
        raise OSError("receipt write failed")

    with pytest.raises(RuntimeError, match="preserved staging"):
        _publish_complete_directory(output, fail_receipt)
    assert not output.exists()
    failed = list(tmp_path.glob(".publication-staging-*"))
    assert len(failed) == 1
    assert load_active_inventory(FileGenerationStore(failed[0] / "store")).passages[0].text == "regla"

    def successful_writer(staging):
        reference = write_inventory(staging)
        (staging / "publication.json").write_text(reference.id)
        (staging / "source-origins.json").write_text('{}')
        return reference

    reference = _publish_complete_directory(output, successful_writer)
    assert load_active_inventory(FileGenerationStore(output / "store")).reference == reference
    assert (output / "publication.json").read_text() == reference.id
    assert failed[0].exists()
    with pytest.raises(FileExistsError):
        _publish_complete_directory(output, successful_writer)
