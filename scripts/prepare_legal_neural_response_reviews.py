"""Prepare masked R/A legal review packets from complete immutable physical runs."""

import argparse
import copy
import json
import random
from pathlib import Path

from legal_neural_response_review_context import (
    load_catalog,
    load_complete,
    response_location,
    unobserved_problems,
    validate_identity,
)
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_rank_responses import capture_code

CONTROL_PINS = {
    'packet.json': '3d330739d309b43b4b8a33d293a89df02f60bd926281cd535a529c2de0d1d375',
    'coordinator-key.json': '5487facff064c7e477372f392383b0bf16552b66bd17f5c003147b3e44641349',
}


def load_controls(root):
    for name, pin in CONTROL_PINS.items():
        if sha256(root / name) != pin:
            raise ValueError('Reused legal review controls changed')
    return json.loads((root / 'packet.json').read_text()), json.loads((root / 'coordinator-key.json').read_text())


def prepare(family, preparation, preparation_pin, replay, replay_pin, catalog, controls, output, start, stop):
    if output.exists():
        raise FileExistsError('Preserve prior review packets')
    context = load_complete(family, preparation, preparation_pin, replay, replay_pin)
    dataset, cases, passages = load_catalog(catalog, context['design'])
    control_packet, control_key = load_controls(controls)
    case_ids = sorted({j['case_id'] for j in context['jobs']})
    if (type(start) is not int or type(stop) is not int or not 0 <= start < stop <= len(case_ids)
            or not set(case_ids) <= cases.keys()):
        raise ValueError('Review case range differs')
    selected = set(case_ids[start:stop])
    evidence = dataset['evidence']
    if len({e['id'] for e in evidence}) != len(evidence):
        raise ValueError('Duplicate review evidence span')
    rng = random.Random((975918 if family == 'R' else 875918) + start)
    rows, keys, ledger = [], {}, []

    def add(row, key):
        rid = 'R-' + ''.join(rng.choices('0123456789abcdef', k=16))
        if rid in keys:
            raise ValueError('Review ID collision')
        row['review_id'] = rid
        rows.append(row)
        keys[rid] = key
        return rid

    for job in context['jobs']:
        if job['case_id'] not in selected:
            continue
        case = cases[job['case_id']]
        envelope_path = Path(job['bundle_path'])
        if sha256(envelope_path) != job['bundle_envelope_sha256']:
            raise ValueError('Reviewed evidence envelope changed')
        envelope = json.loads(envelope_path.read_text())
        if envelope['query'] != {'id': case['id'], 'question': case['question']}:
            raise ValueError('Reviewed question differs from actual response question')
        key = (job['case_id'], job['config_id'], job['repetition'])
        raw = context['rows'][key]
        body, citations, problems = validate_identity(raw, job, context['run_hash'], family, context)
        path, _, committed = response_location(context, key, replay)
        if sha256(path) != committed:
            raise ValueError('Physical response changed while preparing review')
        supplied = [p['id'] for p in envelope['bundle']['passages']]
        for original in envelope['bundle']['passages']:
            p = passages[original['id']]
            if (any(p[k] != original[k] for k in ('id', 'start', 'end', 'text'))
                    or p['source_sha256'] != original['version']['source_sha256']
                    or p['extraction_sha256'] != original['extraction_id']):
                raise ValueError('Review passage differs from actually supplied source')
        units = {u for c in case['required_claims'] for u in c['evidence_unit_ids']}
        for field in ('alternative_complete_evidence_sets', 'abstention_support_sets'):
            units.update(u for group in case[field] for u in group)
        units.update(case['additional_context_evidence_unit_ids'])
        units.update(case['declared_evidence_unit_ids'])
        cited = {c['passage_id'] for c in citations}
        rid = add({'question': case['question'], 'fact_date': case['fact_date'],
            'track': 'closed_documentary_snapshot', 'answerability': case['answerability'],
            'reference_answer': case['acceptable_answer'],
            'required_claims': [c['text'] for c in case['required_claims']],
            'forbidden_claims': case['forbidden_claims'],
            'reference_evidence': [p for p in evidence if p['unit_id'] in units],
            'response': body, 'response_observation_state': 'unobserved_intent'
                if unobserved_problems(problems) else 'saved_row',
            'raw_response_text': None if unobserved_problems(problems) else
                raw['raw_response'].get('response') if isinstance(raw.get('raw_response'), dict)
                else json.dumps(raw.get('raw_response')),
            'technical_problems': problems, 'provided_passage_ids': supplied,
            'cited_passages': {pid: passages[pid] for pid in sorted(cited) if pid in passages},
            'provided_passages': {pid: passages[pid] for pid in supplied},
            'provided_context': envelope['context_rendered'] if family == 'A' else envelope['evidence_rendered']},
            {'kind': 'observed', 'path': str(path.resolve()), 'sha256': committed,
             'case_id': case['id'], 'config_id': job['config_id'], 'rep': job['repetition'],
             'answerability': case['answerability'], 'response_family': family,
             'observation_state': 'unobserved_intent' if unobserved_problems(problems) else 'saved_row',
             'job_metadata': {k: job[k] for k in context['contract']['metadata']}})
        ledger.append({'review_id': rid, 'technical_complete': not problems,
                       'problems': problems, 'legal_correctness': None})
    count = 0
    for row in control_packet['rows']:
        key = control_key[row['review_id']]
        if key['kind'] == 'control':
            add(copy.deepcopy(row), {**key, 'reused_control': True, 'source_review_id': row['review_id']})
            count += 1
    if count != 5 or len(ledger) != len(selected) * len(context['contract']['arms']) * 3:
        raise ValueError('Incomplete review factorial or controls')
    rng.shuffle(rows)
    rubric = copy.deepcopy(control_packet['rubric'])
    rubric['response_scope'] = (
        'Evaluate supplied originals and stated question facts. Full supplied context is included. '
        'Model probabilities, hypothesis codes and documentary unknowns are not primary legal evidence. '
        'Do not infer governing law, applicability or omitted facts from model confidence or documentary dates. '
        'Configuration names and repetitions are hidden; context formats can reveal treatment. '
        'Technical failures remain in the denominator; evaluate only readable observed content, never repair it. '
        'For unobserved_intent, no answer was captured: conclusion correctness, material error, support and overall '
        'legal quality remain unknown; observed claim count is zero and deployment success is false.')
    atomic_json(output / 'packet.json', {'schema_version': 2, 'rubric': rubric, 'rows': rows})
    atomic_json(output / 'coordinator-key.json', keys)
    atomic_json(output / 'technical-ledger.json', ledger)
    inputs = [preparation / 'freeze.json', replay / 'freeze.json', catalog / 'freeze.json',
              catalog / 'dataset.json', controls / 'packet.json', controls / 'coordinator-key.json']
    atomic_json(output / 'preparation-manifest.json', {'schema_version': 3, 'response_family': family,
        'generation_validation_runtime': context.get('validation_runtime'),
        'inputs': {str(p.resolve()): sha256(p) for p in inputs},
        'generation_inputs': {'family': family, 'preparation': str(preparation.resolve()),
            'preparation_pin': preparation_pin, 'replay': str(replay.resolve()), 'replay_pin': replay_pin},
        'question_range_half_open': [start, stop], 'outcome_slots': len(ledger),
        'unobserved_intent_slots': sum(unobserved_problems(r['problems']) for r in ledger),
        'observed': sum(not unobserved_problems(r['problems']) for r in ledger), 'controls': count,
        'packet_sha256': sha256(output / 'packet.json'), 'code': capture_code(output, Path(__file__)),
        'legal_scores_preassigned': False, 'held_out_test': False, 'full_blinding_guaranteed': False})
    atomic_json(output / 'freeze.json', {'files': {p.relative_to(output).as_posix(): sha256(p)
        for p in sorted(output.rglob('*')) if p.is_file()}})
    return {'outcome_slots': len(ledger),
            'observed': sum(not unobserved_problems(r['problems']) for r in ledger),
            'controls': count, 'freeze': sha256(output / 'freeze.json')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--family', choices=['R', 'A'], required=True)
    for field in ('preparation', 'replay', 'catalog', 'controls', 'output'):
        parser.add_argument('--' + field, type=Path, required=True)
    for field in ('preparation-pin', 'replay-pin'):
        parser.add_argument('--' + field, required=True)
    for field in ('start', 'stop'):
        parser.add_argument('--' + field, type=int, required=True)
    print(prepare(**vars(parser.parse_args())))
