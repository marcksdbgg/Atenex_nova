"""Partition known development groups before fitting, without creating a test set."""

import argparse
import json
from collections import Counter
from pathlib import Path

from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256

ROLES = ('train', 'tuning_validation', 'teacher_validation')
WEIGHTS = (70, 15, 15)
GRAPH = 'conservative_all_proposals'


def partition(case_ids, graphs, seed=418):
    """Use IDs and adjudicated groups only; never labels, text or model outcomes."""
    if type(seed) is not int or not case_ids or len(set(case_ids)) != len(case_ids):
        raise ValueError('Invalid seed or duplicate/empty case universe')
    universe = set(case_ids)
    if any(not isinstance(cid, str) or not cid for cid in universe):
        raise ValueError('Invalid case identity')
    for name in ('mechanical_original', 'operative_adjudicated', GRAPH):
        graph = graphs[name]
        components = graph['components']
        flat = [cid for group in components for cid in group]
        if (any(not group or not isinstance(group, list) for group in components)
                or len(flat) != len(set(flat)) or set(flat) != universe
                or len(components) != graph['component_count']
                or max(map(len, components)) != graph['largest_component']):
            raise ValueError('Grouping does not partition the complete case universe')
    groups = sorted((sorted(g) for g in graphs[GRAPH]['components']),
                    key=lambda g: (-len(g), digest([seed, g])))
    if len(groups) < len(ROLES):
        raise ValueError('Too few groups for three development roles')
    assigned, counts, ledger = {}, dict.fromkeys(ROLES, 0), []
    for group in groups:
        # Largest normalized deficit; stable role order breaks ties. Group sizes
        # are indivisible, so the final counts need not equal the target ratios.
        role = max(ROLES, key=lambda r: (len(universe) * WEIGHTS[ROLES.index(r)] / 100 - counts[r])
                   / WEIGHTS[ROLES.index(r)])
        counts[role] += len(group)
        for cid in group:
            assigned[cid] = role
        ledger.append({'group_id': digest(group), 'case_ids': group, 'role': role})
    if not all(counts.values()):
        raise ValueError('A development role is empty; do not split a group to fill it')
    for graph in graphs.values():
        for group in graph['components']:
            if len({assigned[cid] for cid in group}) != 1:
                raise ValueError('Conservative grouping fails to contain a prior component')
    return dict(sorted(assigned.items())), ledger, counts


def prepare(dataset_path, dataset_pin, grouping_path, grouping_freeze, grouping_pin, output, seed=418):
    if output.exists():
        raise FileExistsError('Preserve prior development split')
    if sha256(dataset_path) != dataset_pin or sha256(grouping_freeze) != grouping_pin:
        raise ValueError('Dataset or grouping freeze differs from caller pin')
    freeze = json.loads(grouping_freeze.read_text())
    artifacts = freeze['artifacts']
    if artifacts.get(str(grouping_path.resolve())) != sha256(grouping_path):
        raise ValueError('Grouping file missing from frozen membership')
    for name, expected in artifacts.items():
        path = Path(name).resolve()
        if not path.is_relative_to(grouping_freeze.parent.resolve()) or sha256(path) != expected:
            raise ValueError('Frozen grouping artifact changed or escaped its root')
    dataset, grouping = (json.loads(p.read_text()) for p in (dataset_path, grouping_path))
    if (dataset['held_out_test'] is not False or grouping['held_out_test_created'] is not False
            or grouping['input_sha256']['dataset'] != dataset_pin
            or any(c['split'] != 'development' for c in dataset['cases'])
            or grouping['case_count'] != len(dataset['cases'])):
        raise ValueError('Only matching known development cases are eligible')
    assignments, groups, counts = partition([c['id'] for c in dataset['cases']], grouping['graphs'], seed)
    label_counts = {role: dict(Counter(c['answerability'] for c in dataset['cases']
                                     if assignments[c['id']] == role)) for role in ROLES}
    manifest = {'status': 'Implemented', 'scope': 'Prospective fitting roles within known development only',
        'dataset_role': 'development', 'held_out_test_created': False, 'independent_case_count': None,
        'seed': seed, 'grouping_policy': GRAPH, 'target_percentages': dict(zip(ROLES, WEIGHTS, strict=True)),
        'assignment_inputs': ['case_ids', 'conservative_components', 'seed'],
        'allocation': 'Largest groups first, seeded hash order; largest normalized remaining target deficit; stable role ties',
        'case_count': len(assignments), 'group_count': len(groups), 'role_counts': counts,
        'post_assignment_answerability_counts': label_counts, 'assignments': assignments, 'groups': groups,
        'original_case_split_preserved': True, 'training_executed': False, 'models_selected': False,
        'inputs': {str(p.resolve()): sha256(p) for p in (dataset_path, grouping_path, grouping_freeze)},
        'code': {name: sha256(Path(__file__).with_name(name)) for name in
                 (Path(__file__).name, 'legal_experiment_core.py', 'prepare_legal_corpus.py',
                  'audit_research_corpus.py', 'reconcile_legal_catalog.py')},
        'limitations': ['All questions are known development; no split makes them unseen.',
            'Grouping search was not exhaustive and does not certify independent observations.',
            'Teacher validation is reserved from future fitting, not an unseen confirmatory evaluation.',
            'Use train for fitting, tuning_validation for tuning and teacher_validation only for the teacher gate.',
            'No model outcome or answerability label was used to allocate groups.']}
    atomic_json(output / 'split.json', manifest)
    for name in manifest['code']:
        target = output / 'code' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(__file__).with_name(name).read_bytes())
    atomic_json(output / 'freeze.json', {'status': 'Verified', 'scope': 'Deterministic split preparation; independent audit pending',
        'files': {p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('dataset-path', 'grouping-path', 'grouping-freeze', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('dataset-pin', 'grouping-pin'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--seed', type=int, default=418)
    result = prepare(**vars(parser.parse_args()))
    print(json.dumps({'counts': result['role_counts'], 'groups': result['group_count']}))
