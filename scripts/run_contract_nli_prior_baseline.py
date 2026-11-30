"""Training-only label-prior controls, without reading contract text to predict.

Classification diagnostic only; not Span NLI BERT or full evidence identification.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256

LABELS = ("Contradiction", "Entailment", "NotMentioned")
HASHES = {"train": "dbceb356cd6203b35b27be94a5fa85e499a81c34c42c89ad53060b39f0257ba5",
          "test": "460267b56052a2dc5aead98eb35eadef9e6734d5723d37b4a9790e410f812387"}


def classify_metrics(rows, prediction_field):
    counts = Counter((row["reference"], row[prediction_field]) for row in rows)
    by_class = {}
    for label in LABELS:
        tp = counts[label, label]
        fp = sum(counts[other, label] for other in LABELS if other != label)
        fn = sum(counts[label, other] for other in LABELS if other != label)
        by_class[label] = {"precision": tp / (tp + fp) if tp + fp else 0,
                           "recall": tp / (tp + fn) if tp + fn else 0,
                           "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0,
                           "support": tp + fn}
    return {"accuracy": sum(counts[label, label] for label in LABELS) / len(rows),
            "macro_f1": sum(item["f1"] for item in by_class.values()) / 3,
            "per_class": by_class, "confusion_matrix_label_order": LABELS,
            "confusion_matrix": [[counts[a, b] for b in LABELS] for a in LABELS]}


def execute(dataset, output):
    if output.exists():
        raise FileExistsError("Preserve previous run")
    for split, expected in HASHES.items():
        if sha256(dataset / f"{split}.json") != expected:
            raise ValueError("Dataset differs from official acquired release")
    train = json.loads((dataset / "train.json").read_text())
    global_counts, by_hypothesis = Counter(), defaultdict(Counter)
    train_ids = set()
    for doc in train["documents"]:
        train_ids.add(doc["id"])
        for label_id, annotation in doc["annotation_sets"][0]["annotations"].items():
            choice = annotation["choice"]
            if choice not in LABELS:
                raise ValueError("Unknown training class")
            global_counts[choice] += 1
            by_hypothesis[label_id][choice] += 1
    majority = lambda counts: min(LABELS, key=lambda label: (-counts[label], label))
    global_prediction = majority(global_counts)
    per_hypothesis = {key: majority(value) for key, value in by_hypothesis.items()}
    # Freeze the fitted controls before loading test labels for scoring.
    atomic_json(output / "manifest.json", {
        "dataset": "ContractNLI official 2021 release", "scope": "label-prior classification controls",
        "fit_split": "train", "score_split": "test", "hyperparameter_tuning": False,
        "prediction_uses_contract_text": False, "tie_rule": "alphabetical class name",
        "fitted_global_label": global_prediction, "fitted_per_hypothesis": per_hypothesis,
        "training_counts": dict(global_counts), "input_sha256": HASHES, "code_sha256": sha256(Path(__file__)),
        "evidence_identification_evaluated": False,
    })
    test = json.loads((dataset / "test.json").read_text())
    if test["labels"] != train["labels"] or train_ids & {d["id"] for d in test["documents"]}:
        raise ValueError("Changed hypotheses or overlapping split IDs")
    rows = []
    for doc in test["documents"]:
        for label_id in test["labels"]:
            rows.append({"document_id": doc["id"], "hypothesis_id": label_id,
                         "global_prior": global_prediction, "hypothesis_prior": per_hypothesis[label_id],
                         "reference": doc["annotation_sets"][0]["annotations"][label_id]["choice"]})
    metrics = {"status": "Verified", "scope": "classification-only trivial controls; not document comprehension",
               "documents": len(test["documents"]), "decisions": len(rows),
               "global_prior": classify_metrics(rows, "global_prior"),
               "hypothesis_prior": classify_metrics(rows, "hypothesis_prior"),
               "evidence_identification": None, "legal_applicability": None}
    atomic_json(output / "predictions.json", rows)
    atomic_json(output / "metrics.json", metrics)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    execute(args.dataset, args.output)
