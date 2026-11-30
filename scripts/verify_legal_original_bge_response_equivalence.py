"""Authenticate historical C DEPTH100 responses against the frozen R contract.

Source-only verification: no tokenizer/model, reference labels or new generation.
The seven-endpoint R matrix is untouched; these remain 108 historical C records.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico')
MODEL = 'qwen3:8b'
MODEL_DIGEST = '500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41'
OPTIONS = {'num_ctx': 8192, 'num_predict': 768, 'temperature': .2}
SEEDS = (418, 419, 420)
SOURCES = {
    'preparation': ('experiments/pilot240-controller-response-preparation-v1', 'e28b6a838e514aa4072d0e630c397d27074bf40109a758e1ee4f8223da0be1fb'),
    'design': ('experiments/pilot240-controller-response-design-v1', '89a808e95a11335b9e47984f964c2a7d4e8c46343e2d0ef7931d65f7d6223dad'),
    'actions': ('experiments/pilot240-bge-actions-v2', '300a489a5a279a851795bb9394a915596eedbc02062df193b3f0e1cb372fe43c'),
    'original_packs': ('experiments/pilot240-common-packs-v1', '6adb8e173f26ba9a37999a1ecf60c5d4081d0d914bce89b99badaaf8a817cb2c'),
    'split': ('experiments/pilot240-development-split-v1', '3a51059fd84dc815e6539af5f666f8862f43a108b9d19ab7d4838f6cbb0c7223'),
    'r_runtime': ('experiments/pilot240-neural-rank-response-runtime-v1', 'ade841908c1afbc0a9ebe150b64cab3ed7f714aca804c5a5a947cc25f87801ff'),
    'costs': ('review/pilot240-controller-generation-costs-v1', '4018b8eb1537b505430c37a43fa0ba1beedcbf7d3e88e3bf7485412a657fde40'),
}
REQUIRED = {
    'preparation': ('manifest.json', 'jobs.json', 'code/scripts/run_legal_dev_experiment.py',
                    'code/scripts/prepare_legal_e0_baseline_generation.py'),
    'design': ('design.json',), 'split': ('split.json',), 'actions': (),
    'original_packs': ('manifest.json',), 'costs': ('summary.json',),
    'r_runtime': ('code/scripts/run_legal_dev_experiment.py', 'code/scripts/prepare_legal_rank_responses.py',
                  'code/scripts/run_legal_rank_responses.py',
                  'code/scripts/prepare_legal_e0_baseline_generation.py', 'code/scripts/pack_legal_pilot_baselines.py',
                  'code/scripts/build_legal_dev_experiment.py', 'code/scripts/run_legal_additional_generation.py'),
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    def pairs(items):
        value = {}
        for k, v in items:
            require(k not in value, 'Duplicate JSON key')
            value[k] = v
        return value
    def constant(value):
        raise ValueError('Nonfinite JSON: ' + value)
    return json.loads(Path(path).read_text(), object_pairs_hook=pairs, parse_constant=constant)


@dataclass(frozen=True)
class Profile:
    root: Path
    sources: dict
    run_relative: str = 'experiments/pilot240-controller-responses-v1'
    questions: int = 36
    synthetic: bool = False


class Inputs:
    def __init__(self, profile):
        self.profile, self.hashes, self.members, self.roots = profile, {}, {}, {}
        require(set(profile.sources) == set(SOURCES), 'Missing source authority')
        for key, (relative, pin) in profile.sources.items():
            root = (profile.root / relative).resolve()
            require(root.is_relative_to(profile.root.resolve()), 'Source path escape')
            freeze = root / 'freeze.json'
            require(sha(freeze) == pin, 'Pinned source freeze differs: ' + key)
            self.hashes[str(freeze)] = pin
            files = read(freeze).get('files')
            require(isinstance(files, dict) and set(REQUIRED[key]) <= files.keys(), 'Mandatory source member missing: ' + key)
            for name, h in files.items():
                require(isinstance(name, str) and not Path(name).is_absolute(), 'Absolute source member')
                path = (root / name).resolve()
                require(path.is_relative_to(root), 'Source member escape')
                self.bind(path, h)
            self.members[key], self.roots[key] = files, root

    def bind(self, path, expected):
        path = Path(path)
        require(path.is_file() and sha(path) == expected, 'Source bytes differ: ' + str(path))
        require(str(path) not in self.hashes or self.hashes[str(path)] == expected, 'Conflicting source identity')
        self.hashes[str(path)] = expected

    def get(self, key, name):
        require(name in self.members[key], 'Mandatory selected member missing: ' + key + '/' + name)
        path = self.roots[key] / name
        self.bind(path, self.members[key][name])
        return read(path)

    def code(self, key, name):
        relative = 'code/scripts/' + name
        require(relative in self.members[key], 'Code not in frozen source')
        path = self.roots[key] / relative
        self.bind(path, self.members[key][relative])
        return path

    def recheck(self):
        for name, h in self.hashes.items():
            require(sha(Path(name)) == h, 'Input changed during verification')


def literal(path, name, bindings=None):
    """Read constants without importing or executing a frozen producer."""
    class Bind(ast.NodeTransformer):
        def visit_Name(self, node):
            return ast.Constant(bindings[node.id]) if bindings and node.id in bindings else node
    values = [n.value for n in ast.parse(path.read_text()).body if isinstance(n, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    require(len(values) == 1, 'Expected one frozen constant: ' + name)
    return ast.literal_eval(Bind().visit(values[0]))


def function_ast(path, name):
    values = [n for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef) and n.name == name]
    require(len(values) == 1, 'Expected one frozen function')
    return ast.dump(values[0], include_attributes=False)


def render(passages):
    return '\n\n'.join(f"[{p['id']}] fuente={p['version']['source_sha256']} páginas={p['page_start']}-{p['page_end']}\n{p['text']}"
                       for p in passages)


def _verify(profile):
    """Internal fixture hook is explicit; public verify always uses fixed authority."""
    started = time.perf_counter()
    i = Inputs(profile)
    cm, jobs, design = i.get('preparation', 'manifest.json'), i.get('preparation', 'jobs.json'), i.get('design', 'design.json')
    rc, cc = i.code('r_runtime', 'run_legal_dev_experiment.py'), i.code('preparation', 'run_legal_dev_experiment.py')
    expected = {'GENERATOR': MODEL, 'GENERATOR_DIGEST': MODEL_DIGEST,
                'RESPONSE_INSTRUCTION': literal(rc, 'RESPONSE_INSTRUCTION')}
    require(all(literal(rc, k) == v and literal(cc, k) == v for k, v in expected.items()), 'C/R instruction or generator differs')
    require(canonical(literal(i.code('r_runtime', 'prepare_legal_rank_responses.py'), 'OPTIONS')) == canonical(OPTIONS), 'R options differ')
    require(function_ast(i.code('preparation', 'prepare_legal_e0_baseline_generation.py'), 'validate_envelope')
            == function_ast(i.code('r_runtime', 'prepare_legal_e0_baseline_generation.py'), 'validate_envelope'), 'C/R prompt wrapper differs')
    qrev = literal(i.code('r_runtime', 'build_legal_dev_experiment.py'), 'QWEN_REV')
    policy = literal(i.code('r_runtime', 'pack_legal_pilot_baselines.py'), 'POLICY', {'QWEN_REV': qrev})
    require(canonical(policy) == canonical(i.get('original_packs', 'manifest.json')['policy'])
            and type(policy['token_budget']) is int and policy['token_budget'] == 3000, 'Original/R packing policy differs')
    require(cm['expected_questions'] == profile.questions and type(cm['expected_questions']) is int
            and type(cm['expected_jobs']) is int and cm['expected_jobs'] == profile.questions * 12, 'C factorial differs')
    for k, v in {'generator': MODEL, 'generator_digest': MODEL_DIGEST, 'options': OPTIONS, 'think': False, 'format': 'json'}.items():
        require(canonical(cm[k]) == canonical(v), 'C generator contract differs: ' + k)
    expected_inputs = {str(i.roots[k] / 'freeze.json'): profile.sources[k][1] for k in ('design', 'actions', 'split')}
    require(canonical(cm['inputs']) == canonical(expected_inputs)
            and Path(cm['design_root']).resolve() == i.roots['design']
            and cm['design_freeze_sha256'] == profile.sources['design'][1]
            and Path(cm['actions_root']).resolve() == i.roots['actions']
            and Path(cm['split_root']).resolve() == i.roots['split'], 'C source root/pin binding differs')
    tokenizer = design['tokenizer']
    require(tokenizer['model'] == 'Qwen/Qwen3-8B'
            and tokenizer['revision'] == literal(i.code('r_runtime', 'run_legal_additional_generation.py'), 'TOKENIZER_REV'), 'Tokenizer revision differs')
    for name, h in tokenizer['files'].items():
        require(name in {'config.json', 'tokenizer_config.json', 'merges.txt', 'vocab.json', 'tokenizer.json'},
                'Unknown tokenizer member/path')
        # Official HF snapshots use links into ../blobs. Frozen names and exact
        # content hashes, rather than snapshot-directory containment, bind them.
        path = Path(tokenizer['snapshot_path']) / name
        i.bind(path, h)
    assignments = i.get('split', 'split.json')['assignments']
    questions = sorted(q for q, role in assignments.items() if role == 'tuning_validation')
    require(len(questions) == profile.questions and isinstance(jobs, list) and len(jobs) == profile.questions * 12, 'Tuning universe differs')
    factorial = set()
    for job in jobs:
        key = (job['case_id'], job['action_depth'], job['repetition'])
        require(job['case_id'] in questions and type(job['action_depth']) is int and job['action_depth'] in (0, 20, 50, 100)
                and type(job['repetition']) is int and job['repetition'] in range(3) and type(job['seed']) is int
                and job['seed'] == SEEDS[job['repetition']] and job['role'] == 'tuning_validation'
                and job['config_id'] == f"BGE-DEPTH{job['action_depth']}" and key not in factorial, 'C job identity/factorial differs')
        factorial.add(key)
    require(cm['jobs_sha256_canonical'] == digest(jobs), 'C job digest differs')
    run = (profile.root / profile.run_relative).resolve()
    cost_inputs = i.get('costs', 'summary.json')['inputs']
    require(cost_inputs['preparation_freeze_sha256'] == profile.sources['preparation'][1], 'Cost receipt preparation differs')
    i.bind(run / 'manifest.json', cost_inputs['manifest_sha256'])
    i.bind(run / 'completion-432.json', cost_inputs['completion_sha256'])
    rm, complete = read(run / 'manifest.json'), read(run / 'completion-432.json')
    require(complete['status'] == 'Verified' and type(complete['saved_jobs']) is int and type(complete['expected_jobs']) is int
            and complete['saved_jobs'] == complete['expected_jobs'] == len(jobs)
            and complete['manifest_sha256'] == sha(run / 'manifest.json')
            and Path(rm['preparation_root']).resolve() == i.roots['preparation']
            and rm['preparation_pin'] == profile.sources['preparation'][1]
            and rm['preparation_manifest_sha256'] == sha(i.roots['preparation'] / 'manifest.json'), 'Physical completion/run binding differs')
    require(all(canonical(rm[k]) == canonical(cm[k]) for k in ('generator', 'generator_digest', 'options', 'think', 'format')),
            'Physical generator contract differs')
    expected_paths = {f"responses/{j['config_id']}/{j['case_id']}-r{j['repetition']}.json" for j in jobs}
    require(set(complete['response_hashes']) == expected_paths, 'Physical completion factorial differs')
    require(isinstance(rm['code'], dict) and 'run_legal_controller_responses.py' in rm['code'], 'Physical runner code missing')
    for name, h in rm['code'].items():
        path = (run / 'code/scripts' / name).resolve()
        require(not Path(name).is_absolute() and path.is_relative_to(run / 'code/scripts'), 'Physical code path escape')
        i.bind(path, h)
    entries, deltas, states, source_ids = [], Counter(), Counter(), set()
    for qid in questions:
        relative = f'BGE-DEPTH100/{qid}.json'
        action, original = i.get('actions', relative), i.get('original_packs', f'E0-HYBRID-BGE/{qid}.json')
        require(action['arm'] == 'BGE-DEPTH100' and type(action['action_depth']) is int and action['action_depth'] == 100,
                'Selected source depth differs')
        require(all(canonical(action[k]) == canonical(original[k]) for k in ('query', 'bundle', 'bundle_hash', 'evidence_rendered', 'ranked_root_ids')),
                'Original BGE question/context/source/roots differ')
        bundle, query = action['bundle'], action['query']
        require(set(query) == {'id', 'question'} and query['id'] == qid and isinstance(query['question'], str)
                and digest(bundle) == action['bundle_hash'] and bundle['query_id'] == qid
                and type(bundle['token_budget']) is int and bundle['token_budget'] == 3000
                and type(bundle['used_tokens']) is int and 0 <= bundle['used_tokens'] <= 3000,
                'Source bundle/query/budget differs')
        source_ids.add((bundle['snapshot_id'], bundle['generation_id']))
        require((bundle['snapshot_id'], bundle['generation_id']) == (cm['snapshot_id'], cm['generation_id']), 'Source snapshot differs')
        context = render(bundle['passages'])
        require(context == action['evidence_rendered'], 'Source context rendering differs')
        prompt = expected['RESPONSE_INSTRUCTION'] + '\n\nPREGUNTA:\n' + query['question'] + '\n\nPASAJES:\n' + context
        for job in (j for j in jobs if j['case_id'] == qid and j['action_depth'] == 100):
            require(Path(job['bundle_path']).resolve() == i.roots['actions'] / relative
                    and job['bundle_envelope_sha256'] == i.members['actions'][relative]
                    and job['bundle_hash'] == action['bundle_hash'] and job['prompt'] == prompt
                    and job['prompt_sha256'] == digest(prompt), 'Question/prompt/context/source reference differs')
            name = f"responses/{job['config_id']}/{qid}-r{job['repetition']}.json"
            path = run / name
            i.bind(path, complete['response_hashes'][name])
            row = read(path)
            require(all(canonical(row[k]) == canonical(job[k]) for k in ('case_id', 'config_id', 'role', 'action_depth', 'repetition',
                    'seed', 'bundle_hash', 'prompt_sha256', 'expected_prompt_tokens'))
                    and row['run_hash'] == digest(rm) and row['generator_id'] == MODEL, 'Physical job/seed/model binding differs')
            raw = row['raw_response']
            observed_model = raw.get('model') if isinstance(raw, dict) else None
            require(observed_model is None or observed_model == MODEL, 'Observed raw model differs')
            require(row['status'] in ('ok', 'failed') and (type(row['technical_complete']) is bool or row['technical_complete'] is None)
                    and (type(row['complete_generation']) is bool or row['complete_generation'] is None)
                    and (observed_model is not None or row['status'] == 'failed' and row['technical_complete'] is not True
                         and row['complete_generation'] is not True), 'Physical state types differ')
            states[canonical([row['status'], row['technical_complete'], row['complete_generation']])] += 1
            reported = raw.get('prompt_eval_count') if isinstance(raw, dict) else None
            expected_count = job['expected_prompt_tokens']
            require(type(expected_count) is int and 0 < expected_count <= 8192 - 512 - 768, 'Prompt preflight budget differs')
            delta = reported - expected_count if type(reported) is int else None
            deltas[str(delta)] += 1
            wall = row['wall_seconds']
            require(wall is None or type(wall) in (int, float) and math.isfinite(wall) and wall >= 0, 'Historical time type differs')
            request = {'question': query['question'], 'context': context, 'prompt': prompt, 'generator': MODEL,
                       'generator_digest': MODEL_DIGEST, 'options': {**OPTIONS, 'seed': job['seed']},
                       'think': False, 'format': 'json', 'stream': False, 'keep_alive': '5m',
                       'snapshot_id': bundle['snapshot_id'], 'generation_id': bundle['generation_id']}
            entries.append({'case_id': qid, 'generation_repetition': job['repetition'], 'generation_seed': job['seed'],
                'training_seed': None, 'source_config_id': job['config_id'], 'original_physical_path': str(path),
                'original_physical_sha256': complete['response_hashes'][name], 'original_C_run_hash': row['run_hash'],
                'source_bundle_path': str(i.roots['actions'] / relative), 'source_bundle_sha256': i.members['actions'][relative],
                'bundle_hash': action['bundle_hash'], 'prompt_sha256_canonical': job['prompt_sha256'],
                'question_sha256_UTF8': hashlib.sha256(query['question'].encode()).hexdigest(),
                'context_sha256_UTF8': hashlib.sha256(context.encode()).hexdigest(), 'request_equivalence_sha256': digest(request),
                'reported_prompt_eval_count': reported, 'expected_prompt_tokens': expected_count,
                'prompt_eval_count_delta': delta, 'status': row['status'], 'technical_complete': row['technical_complete'],
                'complete_generation': row['complete_generation'], 'historical_wall_seconds': wall,
                'raw_model_match': None if observed_model is None else True, 'reused_not_reexecuted': True})
    require(len(entries) == profile.questions * 3 and len(source_ids) == 1, 'Baseline cardinality/source differs')
    i.recheck()
    return {'schema_version': 1, 'status': 'Verified', 'synthetic_fixture': profile.synthetic,
        'scope': 'Historical original BGE baseline request equivalence to frozen R contract; R matrix itself not prepared here',
        'questions': len(questions), 'historical_physical_records': len(entries), 'new_physical_records': 0,
        'training_seed_axis': None, 'generation_seeds': list(SEEDS), 'source_identities': sorted(source_ids),
        'R_runtime_pin': profile.sources['r_runtime'][1], 'original_C_run_hash': digest(rm),
        'instruction_sha256_UTF8': hashlib.sha256(expected['RESPONSE_INSTRUCTION'].encode()).hexdigest(),
        'generator': MODEL, 'generator_digest': MODEL_DIGEST, 'options': OPTIONS, 'think': False, 'format': 'json',
        'technical_states': [{'state': json.loads(k), 'count': v} for k, v in sorted(states.items())],
        'reported_minus_preflight_tokens': dict(deltas), 'entries': entries, 'input_hashes': i.hashes,
        'verification_wall_seconds': time.perf_counter() - started, 'tokenizer_executed': False, 'model_executed': False,
        'legal_judgments_read_or_reused': False, 'R_KEYS7_modified': False, 'A_OFF_equivalence_claimed': False,
        'limits': ['No new independent questions or physical samples; reuse is shared across training seeds.',
                   'Request equivalence is not a claim of deterministic rerun, equal runtime state, or online latency.',
                   'Raw/preflight token difference is diagnostic; it does not alone prove context completeness.',
                   'C run identities and failures remain original; no R run_hash or response body is invented.',
                   'Any reuse of legal judgments requires a separate rubric/reference binding.']}


def verify(root=ROOT):
    return _verify(Profile(Path(root).resolve(), SOURCES))


def publish(root, output):
    output = Path(output)
    require(not output.exists() and not output.is_symlink(), 'Fresh verifier output required')
    report = verify(root)
    output.mkdir(parents=True)
    for source in (Path(__file__), Path(__file__).parent / 'tests/test_verify_legal_original_bge_response_equivalence.py'):
        target = output / 'code/scripts' / ('tests/' + source.name if source.parent.name == 'tests' else source.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
    (output / 'receipt.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    files = {p.relative_to(output).as_posix(): sha(p) for p in sorted(output.rglob('*')) if p.is_file()}
    (output / 'freeze.json').write_text(json.dumps({'status': 'Verified', 'files': files}, indent=2) + '\n')
    return sha(output / 'freeze.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(publish(args.root, args.output))
