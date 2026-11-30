"""Check fixed candidate coverage and measure sensitivity to reversed listwise input."""
import argparse
import json
import statistics
from pathlib import Path

from legal_experiment_core import digest, evidence_metrics, validate_bundle
from prepare_legal_corpus import atomic_json, sha256


def audit(root, output):
    if output.exists():
        raise FileExistsError('Preserve earlier audit')
    d = json.loads((root / 'dataset.json').read_text())
    evidence = {e['id']: e for e in d['evidence']}
    rows, inputs = [], {'dataset.json': sha256(root / 'dataset.json')}
    for case in d['cases']:
        pool_path = root / 'pools' / f"{case['id']}.json"
        pool = json.loads(pool_path.read_text())
        ids = [c['passage_id'] for c in pool['candidates']]
        assert pool['candidate_pool_hash'] == digest(pool['candidates'])
        configurations = {}
        for config, order in [('JINA', ids), ('JINA-REVERSE', list(reversed(ids)))]:
            p = root / 'rankings' / config / f"{case['id']}.json"
            row = json.loads(p.read_text())
            manifest_path = root / f'manifest-rank-{config}.json'
            manifest = json.loads(manifest_path.read_text())
            assert row['config_hash'] == digest(manifest)
            assert row['candidate_pool_hash'] == pool['candidate_pool_hash']
            assert row['status'] == 'ok' and row['truncated_passages'] == 0
            assert row['input_order'] == order
            ranking = [r['passage_id'] for r in row['ranking']]
            assert len(ranking) == len(ids) and set(ranking) == set(ids)
            assert sum(row['window_sizes']) == len(ids)
            assert max(row['window_tokens']) <= 4096 and max(row['window_sizes']) <= 10
            bundle_path = root / 'bundles' / config / f"{case['id']}.json"
            pack = json.loads(bundle_path.read_text())
            validate_bundle(pack['bundle'], d)
            metric = evidence_metrics(case, pack['bundle']['passages'], evidence)
            assert metric == pack['after_packing']
            configurations[config] = {'ranking': ranking, 'packed_ids': [p['id'] for p in pack['bundle']['passages']],
                'metrics': metric, 'wall_seconds': row['wall_seconds'], 'peak_vram_bytes': row['peak_vram_bytes'],
                'max_forward_tokens': max(row['window_tokens'])}
            for item in [p, manifest_path, pool_path, bundle_path]:
                inputs[str(item.relative_to(root))] = sha256(item)
        a, b = [configurations[c] for c in ['JINA', 'JINA-REVERSE']]
        rank_b = {p: i for i, p in enumerate(b['ranking'])}
        inversions = sum(rank_b[x] > rank_b[y] for i, x in enumerate(a['ranking']) for y in a['ranking'][i + 1:])
        pairs = len(ids) * (len(ids) - 1) // 2
        k = min(12, len(ids))
        aa, bb = set(a['ranking'][:k]), set(b['ranking'][:k])
        rows.append({'case_id': case['id'], 'configurations': configurations,
            'rank_inversion_fraction': inversions / pairs if pairs else None,
            'top12_jaccard': len(aa & bb) / len(aa | bb),
            'same_packed_set': set(a['packed_ids']) == set(b['packed_ids'])})
    summary = {c: {'mean_wall_seconds': statistics.mean(r['configurations'][c]['wall_seconds'] for r in rows),
        'maximum_allocated_vram_bytes': max(r['configurations'][c]['peak_vram_bytes'] for r in rows)}
        for c in ['JINA', 'JINA-REVERSE']}
    result = {'status': 'Verified', 'cases': len(rows), 'same_candidate_set_all': True,
        'truncation_count': 0, 'summary': summary, 'mean_top12_jaccard': statistics.mean(r['top12_jaccard'] for r in rows),
        'changed_packed_sets': sum(not r['same_packed_set'] for r in rows),
        'per_case': rows, 'input_sha256': inputs, 'code_sha256': sha256(Path(__file__)),
        'limitations': ['Input reversal changes both position and window membership; this is not pure within-window positional bias.',
            'Known development cases; ranking stability does not measure legal answer quality.',
            'Observed latency includes varying machine load; no controlled performance superiority claim.']}
    atomic_json(output, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {'per_case', 'input_sha256'}}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    audit(args.root, args.output)
