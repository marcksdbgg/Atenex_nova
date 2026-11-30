"""Validate independent relevance reviews and export only adjudicated train pairs.

This program verifies identity, exact evidence intervals and complete decisions.
It never decides legal relevance, assigns negative labels by overlap, or trains.
"""

import argparse
import copy
import json
from pathlib import Path

from prepare_legal_rank_training_candidates import digest, frozen, sha256

CANDIDATE_PIN = "fa4289cf8d089c5f088a815e9cf7aacd84b97f05bfc43907c577836376f83aca"


def read(path):
    return json.loads(path.read_text())


def label(value):
    if value is not None and (type(value) is not int or value not in (0, 1)):
        raise ValueError("Relevance label must be integer 0/1 or null")
    return value


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def evidence(row, candidate):
    """Intervals are absolute extraction offsets, not relative to the candidate."""
    spans = row.get('evidence')
    if not isinstance(spans, list):
        raise TypeError("Evidence list required even for unknown or negative")
    for span in spans:
        if not isinstance(span, dict) or set(span) != {'start', 'end', 'quote'}:
            raise ValueError("Evidence schema differs")
        a, b = span['start'], span['end']
        if (type(a) is not int or type(b) is not int
                or not candidate['start'] <= a < b <= candidate['end']):
            raise ValueError("Evidence interval outside candidate")
        if (not nonempty(span['quote'])
                or candidate['text'][a-candidate['start']:b-candidate['start']] != span['quote']):
            raise ValueError("Evidence must match original extraction exactly")
    if row['relevance_label'] == 1 and not spans:
        raise ValueError("Positive relevance requires explicit candidate evidence")
    if row['relevance_label'] is None and not nonempty(row.get('unresolved_reason')):
        raise ValueError("Unknown relevance requires unresolved reason")
    if row['relevance_label'] is not None and row.get('unresolved_reason') is not None:
        raise ValueError("Resolved relevance cannot retain an unresolved reason")


def validate_review(packet, body, reviewer):
    if (type(body.get('schema_version')) is not int or body['schema_version'] != 1
            or body.get('reviewer') != reviewer
            or body.get('packet_digest') != digest(packet)
            or body.get('review_type') != 'automated_independent'):
        raise ValueError("Review identity or packet binding differs")
    sources = {r['review_id']: r for r in packet['rows']}
    rows = body.get('annotations')
    if not isinstance(rows, list):
        raise TypeError("Review annotations missing")
    indexed = {r['review_id']: r for r in rows}
    if len(indexed) != len(rows) or set(indexed) != set(sources):
        raise ValueError("Every candidate requires exactly one review")
    for rid, row in indexed.items():
        source = sources[rid]
        label(row.get('relevance_label'))
        if ('relevance_label' not in row or row.get('candidate_digest') != digest(source['candidate'])
                or row.get('candidate_read_complete') is not True
                or not nonempty(row.get('rationale'))):
            raise ValueError("Candidate identity, complete reading or rationale missing")
        evidence(row, source['candidate'])
    return indexed


def combine(packet, keys, first, second, decisions):
    sources = {r['review_id']: r for r in packet['rows']}
    if len(sources) != len(packet['rows']) or set(keys) != set(sources):
        raise ValueError("Candidate/key identities differ")
    if any(k['role'] != 'train' for k in keys.values()):
        raise ValueError("Only train examples can be exported")
    reviews = {'a': validate_review(packet, first, 'reviewer-a'),
               'b': validate_review(packet, second, 'reviewer-b')}
    if (type(decisions.get('schema_version')) is not int or decisions['schema_version'] != 1
            or decisions.get('packet_digest') != digest(packet)
            or decisions.get('review_digests') != {'a': digest(first), 'b': digest(second)}):
        raise ValueError("Decision must bind both complete reviews")
    chosen = decisions.get('rows')
    if not isinstance(chosen, dict) or set(chosen) != set(sources):
        raise ValueError("Coordinator must explicitly adjudicate every pair")
    adjudicated, examples, excluded, disagreements = [], [], [], []
    agreements = 0
    for source in packet['rows']:
        rid = source['review_id']
        a, b = reviews['a'][rid], reviews['b'][rid]
        if a['relevance_label'] == b['relevance_label']:
            agreements += 1
        else:
            disagreements.append({'review_id': rid, 'a': a['relevance_label'], 'b': b['relevance_label']})
        decision = chosen[rid]
        if (not isinstance(decision, dict) or set(decision) - {'select', 'rationale', 'override'}
                or decision.get('select') not in ('a', 'b') or not nonempty(decision.get('rationale'))):
            raise ValueError("Adjudication choice and rationale required")
        row = copy.deepcopy(reviews[decision['select']][rid])
        override = decision.get('override', {})
        if (not isinstance(override, dict)
                or set(override) - {'relevance_label', 'rationale', 'evidence', 'unresolved_reason'}):
            raise ValueError("Adjudication cannot override source identity")
        row.update(override)
        label(row['relevance_label'])
        if not nonempty(row['rationale']):
            raise ValueError("Final rationale missing")
        evidence(row, source['candidate'])
        row['adjudication'] = decision
        row['reviewer_labels'] = {'a': a['relevance_label'], 'b': b['relevance_label']}
        adjudicated.append(row)
        if row['relevance_label'] is None:
            excluded.append({'review_id': rid, 'reason': row['unresolved_reason']})
        else:
            # Training receives question, passage and label only. No reference answer,
            # evidence selection stratum or reviewer rationale enters a model input.
            examples.append({'review_id': rid, 'case_id': keys[rid]['case_id'],
                             'passage_id': keys[rid]['passage_id'], 'role': 'train',
                             'question': source['question'], 'passage': source['candidate']['text'],
                             'candidate_digest': digest(source['candidate']),
                             'relevance_label': row['relevance_label']})
    return {'schema_version': 1, 'status': 'Verified',
            'scope': 'Identity and adjudicated train supervision; no human certification or training',
            'human_jurist_review': False, 'held_out_test': False, 'training_executed': False,
            'same_supervision_consumers': ['LAYA-FT', 'SPECIALIST-FT'],
            'packet_digest': digest(packet), 'decision_digest': digest(decisions),
            'label_agreement_before_adjudication': {'agree': agreements, 'n': len(sources)},
            'label_disagreements': disagreements, 'adjudicated': adjudicated,
            'examples': examples, 'excluded_unresolved': excluded,
            'label_counts': {str(v): sum(x['relevance_label'] == v for x in examples) for v in (0, 1)},
            'supervision_digest': digest(examples)}


def load_candidates(root):
    frozen(root, CANDIDATE_PIN)
    manifest = read(root/'manifest.json')
    for path, pin in manifest['inputs'].items():
        if sha256(Path(path)) != pin:
            raise ValueError("Candidate input changed")
    packet, keys = read(root/'packet.json'), read(root/'coordinator-key.json')
    if (manifest['labels_adjudicated'] is not False or manifest['training_executed'] is not False
            or manifest['tuning_or_teacher_examples_selected_or_labelled'] is not False
            or manifest['held_out_test'] is not False
            or any(r['relevance_label'] is not None for r in packet['rows'])):
        raise ValueError("Candidate stage must remain unlabelled train-only development")
    for source in packet['rows']:
        key = keys[source['review_id']]
        if (key['passage_id'] != source['candidate']['id'] or key['role'] != 'train'
                or not source['question']):
            raise ValueError("Candidate key identity differs")
    return packet, keys


def execute(args):
    if args.output.exists():
        raise FileExistsError("Preserve prior supervision export")
    packet, keys = load_candidates(args.candidates)
    bodies, pins = {}, {}
    for letter in ('a', 'b'):
        root, pin = getattr(args, 'reviewer_'+letter), getattr(args, 'reviewer_'+letter+'_pin')
        members = frozen(root, pin)
        if 'annotations.json' not in members:
            raise ValueError("Review freeze must include annotations")
        bodies[letter] = read(root/'annotations.json')
        pins[letter] = pin
    result = combine(packet, keys, bodies['a'], bodies['b'], read(args.decisions))
    dependency = Path(__file__).with_name('prepare_legal_rank_training_candidates.py')
    result['inputs'] = {'candidate_freeze': CANDIDATE_PIN, 'review_freezes': pins,
                        'decision_sha256': sha256(args.decisions), 'code_sha256': sha256(Path(__file__)),
                        'dependency_sha256': sha256(dependency)}
    args.output.mkdir(parents=True)
    for name, body in (('supervision.json', result), ('decisions.json', read(args.decisions))):
        (args.output/name).write_text(json.dumps(body, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    (args.output/Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    (args.output/dependency.name).write_bytes(dependency.read_bytes())
    (args.output/'freeze.json').write_text(json.dumps({'files': {
        p.name: sha256(p) for p in sorted(args.output.iterdir()) if p.is_file()}}, indent=2)+'\n')
    return {k: result[k] for k in ('label_agreement_before_adjudication', 'label_counts', 'supervision_digest')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('candidates', 'reviewer-a', 'reviewer-b', 'decisions', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    for name in ('reviewer-a-pin', 'reviewer-b-pin'):
        parser.add_argument('--'+name, required=True)
    print(json.dumps(execute(parser.parse_args())))
