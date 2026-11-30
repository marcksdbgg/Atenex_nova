"""Construct complete synthetic review receipt chains for consumer tests."""
import json
from pathlib import Path

from legal_e0_baseline_review_context import provided_passages
from prepare_legal_corpus import atomic_json, sha256
from run_legal_additional_generation import inspect_generation_row


def bind_fixture(batch, envelope, dataset):
    path = batch / 'adjudication-v1.json'
    adjudicated = json.loads(path.read_text())
    rows = {r['review_id']: r for r in adjudicated['observed_outputs']}
    packet_path = batch / 'packet.json'
    packet = json.loads(packet_path.read_text())
    for item in packet['rows']:
        if item['review_id'] not in rows:
            continue
        reviewed = rows[item['review_id']]
        raw = json.loads(Path(reviewed['provenance']['path']).read_text())
        supplied = provided_passages(envelope, dataset)
        item.update(response=inspect_generation_row(raw)[0], raw_response_text=raw['raw_response']['response'],
                    provided_context=envelope['evidence_rendered'], provided_passages=supplied,
                    provided_passage_ids=list(supplied), question=envelope['query']['question'],
                    answerability=reviewed['provenance']['answerability'])
    atomic_json(packet_path, packet)
    inputs = {n: sha256(batch / n) for n in ('packet.json', 'coordinator-key.json')}
    coordinates = {}
    for letter in ('a', 'b'):
        name = f'reviewer-{letter}/annotations.json'
        atomic_json(batch / name, {'packet_sha256': sha256(packet_path), 'annotations': list(rows.values())})
        inputs[name] = sha256(batch / name)
        for audit_name in (f'coordinator-audit-{letter}-v1.json', f'coordinates-{letter}.json'):
            atomic_json(batch / audit_name, {'errors': [], 'packet_sha256': sha256(packet_path),
                                            'review_sha256': sha256(batch / name)})
            inputs[audit_name] = sha256(batch / audit_name)
        coordinates[letter] = f'coordinates-{letter}.json'
    decisions = batch / 'coordinator-decisions-v1.json'
    atomic_json(decisions, {'expected_inputs': inputs, 'coordinate_audits': coordinates})
    adjudicated.update(expected_inputs=inputs, decisions_sha256=sha256(decisions))
    atomic_json(path, adjudicated)
