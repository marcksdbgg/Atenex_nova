"""Replay source-only pilot packing before measuring adjudicated interval coverage."""

import argparse
import json
import statistics
import subprocess
from collections import Counter
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from evaluate_legal_e0_baselines import validate_reference
from legal_experiment_core import digest
from pack_legal_pilot_baselines import (
    POLICY,
    STRONG,
    code_closure,
    load_inputs,
    pack_one,
    render,
    typed_inventory,
)
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_pilot_retrieval import source_windows
from run_legal_pilot_bm25 import coverage


def check_trace(observed, expected):
    if observed != expected:
        raise ValueError('Packed trace differs from complete source-only replay')


def summarize(rows, arms):
    result = {}
    for arm in arms:
        all_rows = [r for r in rows if r['arm'] == arm]
        selected = [r for r in all_rows if r['answerability'] == 'answerable']
        result[arm] = {'questions': len(all_rows), 'answerable': len(selected),
            'excluded_nonanswerable': len(all_rows) - len(selected)}
        for stage in ('top100', 'packed'):
            result[arm][stage] = {
                'complete_cases': sum(r[stage]['cc'] for r in selected),
                'cc': statistics.mean(r[stage]['cc'] for r in selected) if selected else None,
                'cei': statistics.mean(r[stage]['cei'] for r in selected) if selected else None}
    left = {r['case_id']: r for r in rows if r['arm'] == 'E0-HYBRID' and r['answerability'] == 'answerable'}
    right = {r['case_id']: r for r in rows if r['arm'] == STRONG and r['answerability'] == 'answerable'}
    if left.keys() != right.keys():
        raise ValueError('Paired evidence denominator differs')
    paired = {'questions': len(left), 'gained': 0, 'lost': 0, 'both_complete': 0, 'both_incomplete': 0}
    for cid, a in left.items():
        b = right[cid]
        if a['top100'] != b['top100']:
            raise ValueError('Reranking must preserve pool evidence coverage')
        key = {(0, 1): 'gained', (1, 0): 'lost', (1, 1): 'both_complete', (0, 0): 'both_incomplete'}[
            a['packed']['cc'], b['packed']['cc']]
        paired[key] += 1
    return result, paired


def evaluate(reference, reference_pin, packs, packs_pin, output):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError('Preserve prior evidence evaluation')
    if sha256(reference) != reference_pin:
        raise ValueError('Reference dataset differs from caller pin')
    gold = json.loads(reference.read_text())
    if (gold['dataset_version'] != 'pilot-development-' + digest({k: v for k, v in gold.items() if k != 'dataset_version'})
            or gold['dataset_role'] != 'development' or gold['held_out_test'] is not False
            or any(q['split'] != 'development' for q in gold['cases'])):
        raise ValueError('Only the frozen known-development reference is eligible')
    files = pinned_files(packs / 'freeze.json', packs_pin)['files']
    if 'manifest.json' not in files:
        raise ValueError('Packing manifest absent from pinned freeze')
    manifest = json.loads((packs / 'manifest.json').read_text())
    preparation = Path(manifest['preparation'])
    prep_files = pinned_files(preparation / 'freeze.json', manifest['preparation_pin'])['files']
    if 'policy.json' not in prep_files:
        raise ValueError('Packing policy absent from pinned preparation')
    policy = json.loads((preparation / 'policy.json').read_text())
    if manifest['policy'] != POLICY or policy['policy'] != POLICY:
        raise ValueError('Packing policy changed')
    entry = Path(__file__).with_name('pack_legal_pilot_baselines.py').resolve()
    repo = entry.parents[1]
    current = {p.relative_to(repo).as_posix(): sha256(p) for p in code_closure(entry)}
    if current != policy['code'] or any(prep_files.get('code/' + n) != h for n, h in current.items()):
        raise ValueError('Source-only replay code differs from pinned packer')
    dataset, ranks = load_inputs(Path(policy['base']), policy['base_pin'], Path(policy['strong']), policy['strong_pin'])
    required = {f'{arm}/{q["id"]}.json' for arm in ranks for q in dataset['cases']}
    actual = {p.relative_to(packs).as_posix() for arm in ranks for p in (packs / arm).glob('*.json')}
    if (manifest['status'] != 'Verified' or not required <= files.keys() or actual != required
            or manifest['bundles'] != len(required)
            or manifest['questions'] != len(dataset['cases']) or manifest['arms'] != list(ranks)
            or manifest['dataset_sha256'] != policy['dataset_sha256']
            or manifest['dataset_sha256'] != sha256(Path(policy['base']) / 'dataset.json')
            or manifest['gold_read'] is not False or manifest['generation_executed'] is not False):
        raise ValueError('Packing factorial or input identity changed')
    cases, units = validate_reference(gold)
    if dataset['cases'] != [{'id': c['id'], 'question': c['question']} for c in gold['cases']]:
        raise ValueError('Reference and source-only questions differ')
    docs = {}
    for unit in units.values():
        for span in unit['spans']:
            docs.setdefault(span['source_sha256'], set()).add(span['document_id'])
    fresh = source_windows(gold['sources'], docs, lambda source: subprocess.run(
        ['pdftotext', '-raw', source['source_path'], '-'], check=True, capture_output=True, timeout=60).stdout)
    if fresh != dataset['passages']:
        raise ValueError('Candidate windows differ from complete original sources')
    passages = {p['id']: p for p in fresh}
    inventory = typed_inventory(dataset)
    tokenizer = AutoTokenizer.from_pretrained(POLICY['tokenizer'], revision=POLICY['revision'], local_files_only=True)
    count = lambda ps: len(tokenizer.encode(render(ps), add_special_tokens=False))
    rows = []
    for arm in ranks:
        for q in dataset['cases']:
            path = packs / arm / (q['id'] + '.json')
            observed = json.loads(path.read_text())
            expected = pack_one(q, arm, ranks[arm][q['id']], dataset, inventory, count)
            check_trace(observed, expected)
            selected = [passages[p['id']] for p in observed['bundle']['passages']]
            case = cases[q['id']]
            rows.append({'case_id': q['id'], 'arm': arm, 'answerability': case['answerability'],
                'top100': coverage(case, [passages[p] for p in ranks[arm][q['id']]], units),
                'packed': coverage(case, selected, units), 'used_tokens': observed['bundle']['used_tokens'],
                'selected_passages': len(selected), 'bundle_sha256': files[path.relative_to(packs).as_posix()],
                'issue_counts': dict(Counter(x['kind'] for x in observed['bundle']['issues']))})
        print(json.dumps({'replayed_arm': arm, 'rows': len(rows)}), flush=True)
    metrics, paired = summarize(rows, ranks)
    atomic_json(output / 'results.json', {'status': 'Verified', 'scope': 'Known-pilot interval coverage only',
        'reference_path': str(reference.resolve()), 'reference_sha256': reference_pin,
        'packs_root': str(packs.resolve()), 'packs_freeze_sha256': packs_pin,
        'policy_freeze_sha256': manifest['preparation_pin'], 'source_only_replay_verified': True,
        'fresh_source_windows': len(fresh), 'reference_units': len(units),
        'reference_spans': sum(len(u['spans']) for u in units.values()), 'rows': rows,
        'metrics': metrics, 'rrf_bge_paired_complete_evidence': paired,
        'legal_correctness': None, 'generation_executed': False, 'held_out_test': False,
        'limitations': ['Complete evidence requires every span of every unit in at least one annotated alternative.',
            'Insufficient and ambiguous questions remain unscored for complete answer evidence.',
            'Known development, no model selected or trained; no causal quality or superiority claim.',
            'Four arms share this source-hash serialization; historical pilot BM25 used another render.',
            'Replay uses the producer algorithm; independent implementation audit remains pending.']})
    for path in code_closure(Path(__file__).resolve()):
        target = output / 'code' / path.relative_to(repo)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    atomic_json(output / 'freeze.json', {'status': 'Verified', 'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    print(json.dumps({'metrics': metrics, 'paired': paired, 'freeze': sha256(output / 'freeze.json')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for n in ('reference', 'packs', 'output'):
        parser.add_argument('--' + n, type=Path, required=True)
    for n in ('reference-pin', 'packs-pin'):
        parser.add_argument('--' + n, required=True)
    evaluate(**vars(parser.parse_args()))
