"""Prepare A responses with a new common-budget control and separate reorder arms.

Three primary conditions and two descriptive reorder conditions share one A-OFF.
No source labels or reference answers enter the 36 x 5 x 3 response matrix.
"""

import argparse
from pathlib import Path

from legal_experiment_core import digest
from pack_legal_applicability_selector import CONDITIONS, load_packs
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_baseline_generation import tokenizers
from prepare_legal_rank_responses import OPTIONS, capture_code, tuning_ids
from run_legal_additional_generation import chat_token_count
from run_legal_dev_experiment import GENERATOR, GENERATOR_DIGEST, RESPONSE_INSTRUCTION
from run_legal_neural_rank_comparison import SPLIT_PIN, frozen, read


def response_prompt(row, generator_tokenizer, evidence_tokenizer):
    context = row['context_rendered']
    context_tokens = len(evidence_tokenizer.encode(context, add_special_tokens=False))
    if type(row['context_tokens']) is not int or row['context_tokens'] != context_tokens or context_tokens > 3000:
        raise ValueError('A context token accounting differs')
    prompt = RESPONSE_INSTRUCTION + '\n\nPREGUNTA:\n' + row['query']['question'] + '\n\nCONTEXTO DOCUMENTAL Y PASAJES:\n' + context
    total = chat_token_count(generator_tokenizer, prompt)
    if not 0 < total <= 8192 - 512 - 768:
        raise ValueError('A prompt exceeds fixed generator context')
    return prompt, total, context_tokens


def interleave(prepared, case_ids):
    names = list(CONDITIONS)
    if set(prepared) != {(qid, name) for qid in case_ids for name in names}:
        raise ValueError('A response factorial incomplete')
    jobs = []
    for index, qid in enumerate(case_ids):
        for repetition in range(3):
            offset = (index + repetition) % len(names)
            for name in names[offset:] + names[:offset]:
                jobs.append({**prepared[qid, name], 'repetition': repetition, 'seed': 418 + repetition})
    return jobs


def assemble(pack_root, pack_pin, tokenizer_receipt):
    result, _, rows = load_packs(pack_root, pack_pin)
    split_source = result['prepared']['inputs']['sources']['split']
    split_root = Path(split_source['root'])
    frozen(split_root, SPLIT_PIN, ('split.json',))
    if split_source['freeze_sha256'] != SPLIT_PIN:
        raise ValueError('A split pin differs')
    cases = tuning_ids(read(split_root / 'split.json'))
    generator_tokenizer, evidence_tokenizer = tokenizers(tokenizer_receipt)
    prepared, identities = {}, set()
    manifest = read(pack_root / 'manifest.json')
    for qid in cases:
        for name, (arm, mode) in CONDITIONS.items():
            path = f'bundles/{name}/{qid}.json'
            row = rows[path]
            if row['role'] != 'tuning_validation' or row['condition'] != name:
                raise ValueError('A response role or condition differs')
            prompt, total, context_tokens = response_prompt(row, generator_tokenizer, evidence_tokenizer)
            identities.add((row['bundle']['snapshot_id'], row['bundle']['generation_id']))
            prepared[qid, name] = {'case_id': qid, 'role': 'tuning_validation', 'config_id': name,
                'selector_config': {'arm': arm, 'mode': mode, 'primary': mode == 'warning_only'},
                'selector_pin': manifest['selector_pin'], 'pack_pin': pack_pin,
                'bundle_path': str((pack_root / path).resolve()),
                'bundle_envelope_sha256': sha256(pack_root / path), 'bundle_hash': row['bundle_hash'],
                'prompt': prompt, 'prompt_sha256': digest(prompt), 'expected_prompt_tokens': total,
                'evidence_tokens': row['bundle']['used_tokens'], 'context_tokens': context_tokens}
    if len(identities) != 1:
        raise ValueError('A source generation differs across conditions')
    return interleave(prepared, cases), next(iter(identities))


def fixed_protocol():
    return {'generator': GENERATOR, 'generator_digest': GENERATOR_DIGEST,
        'options': OPTIONS, 'think': False, 'format': 'json', 'instruction': RESPONSE_INSTRUCTION,
        'split_pin': SPLIT_PIN, 'expected_questions': 36, 'expected_jobs': 540,
        'conditions': CONDITIONS, 'primary_jobs': 324, 'descriptive_reorder_jobs': 216,
        'primary_control_shared_with_descriptive': True,
        'reference_answers_read': False, 'held_out': False, 'generation_executed': False}


def prepare(pack_root, pack_pin, tokenizer_receipt, output):
    if output.exists():
        raise FileExistsError('Fresh A response preparation required')
    jobs, identity = assemble(pack_root, pack_pin, tokenizer_receipt)
    if len(jobs) != 540:
        raise ValueError('A fixed factorial differs')
    manifest = {**fixed_protocol(), 'status': 'Planned', 'pack_root': str(pack_root.resolve()),
        'pack_pin': pack_pin, 'tokenizer': tokenizer_receipt,
        'snapshot_id': identity[0], 'generation_id': identity[1], 'jobs_digest': digest(jobs),
        'code': capture_code(output, Path(__file__)),
        'limits': ['New A-OFF includes common prefix and unused warning reserve.',
                   'Two reorder conditions are descriptive; no selection using response quality.',
                   'Shared A-OFF responses are not independent duplicates.',
                   'No held-out test, A labels or full online latency measured.']}
    atomic_json(output / 'manifest.json', manifest)
    atomic_json(output / 'jobs.json', jobs)
    atomic_json(output / 'freeze.json', {'files': {p.relative_to(output).as_posix(): sha256(p)
        for p in sorted(output.rglob('*')) if p.is_file()}})
    return sha256(output / 'freeze.json')


def load_jobs(preparation, pin):
    files = frozen(preparation, pin, ('manifest.json', 'jobs.json'))
    manifest, jobs = read(preparation / 'manifest.json'), read(preparation / 'jobs.json')
    if any(digest(manifest.get(k)) != digest(v) for k, v in fixed_protocol().items()):
        raise ValueError('A response protocol differs')
    actual = capture_code(preparation, Path(__file__), write=False)
    if actual != manifest['code'] or any(files.get('code/' + n) != h for n, h in actual.items()):
        raise ValueError('A response source code differs')
    expected, identity = assemble(Path(manifest['pack_root']), manifest['pack_pin'], manifest['tokenizer'])
    if (digest(jobs) != digest(expected) or digest(jobs) != manifest['jobs_digest']
            or len(jobs) != 540 or (manifest['snapshot_id'], manifest['generation_id']) != identity):
        raise ValueError('A response jobs differ from authenticated source replay')
    return manifest, jobs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packs', type=Path, required=True)
    parser.add_argument('--pin', required=True)
    parser.add_argument('--tokenizer-receipt', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.packs, args.pin, read(args.tokenizer_receipt), args.output))
