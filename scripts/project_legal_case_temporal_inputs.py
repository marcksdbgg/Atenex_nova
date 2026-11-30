"""Project case-supplied dates (id, fact_date, facts) out of a reference dataset.

The packer must never open the reference dataset: this projection drops answers,
claims and evidence labels and records the hash of the dataset it came from.
"""

import argparse
import json
from pathlib import Path

from legal_temporal_v2 import CASE_INPUT_FIELDS, project_case_inputs
from prepare_legal_corpus import atomic_json, sha256

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Preserve prior projection")
    dataset = json.loads(args.dataset.read_text())
    if dataset["dataset_role"] != "development" or dataset["held_out_test"]:
        raise ValueError("Only known development material may be projected")
    cases = project_case_inputs(dataset)
    atomic_json(args.output, {
        "schema_version": 1, "source_dataset": str(args.dataset),
        "source_dataset_sha256": sha256(args.dataset), "fields": list(CASE_INPUT_FIELDS),
        "answer_gold": False, "cases": cases,
        "with_fact_date": sorted(c["id"] for c in cases if c["fact_date"]),
        "with_facts": sorted(c["id"] for c in cases if c["facts"])})
    print(len(cases))
