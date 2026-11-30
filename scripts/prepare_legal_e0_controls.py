"""Prepare separately labelled oracle/no-source development controls, without inference.

Oracle selection uses frozen reference evidence, never reference prose in a prompt.
It is an upper-bound diagnostic, not a deployable retrieval configuration.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from build_legal_dev_experiment import QWEN_REV
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from run_legal_additional_generation import TOKENIZER_REV, chat_token_count
from run_legal_dev_experiment import GENERATOR, GENERATOR_DIGEST, RESPONSE_INSTRUCTION
from run_legal_e0_generation import load_jobs

ARMS = ("E0-ORACLE", "E0-NO-SOURCE")


def oracle_passage_catalog(passages, evidence):
    """Add authenticated reference intervals under distinct IDs, without editing old anchors.

    Caller authenticates every interval against original extraction before this call.
    An oracle may expose an annotated interval absent from retrieval segmentation.
    """
    result = list(passages)
    mapping = {}
    for span in evidence:
        identity = {k: span[k] for k in ('document_id', 'source_sha256',
                                       'extraction_sha256', 'version_id', 'start', 'end')}
        matches = [p for p in result if all(p[k] == v for k, v in identity.items())
                   and p['text'] == span['quote']]
        if not matches:
            passage = {**identity, 'id': 'oracle-span-' + digest(identity)[:24],
                       'text': span['quote'],
                       'physical_pdf_page_start': span['physical_pdf_page_start'],
                       'physical_pdf_page_end': span['physical_pdf_page_end']}
            if any(p['id'] == passage['id'] for p in result):
                raise ValueError('Oracle passage identity collision')
            result.append(passage)
            matches = [passage]
        mapping[span['id']] = sorted(p['id'] for p in matches)
    return result, mapping


def render(passages):
    return "\n\n".join(
        f"[{p['id']}] fuente={p['source_sha256']} "
        f"páginas={p['physical_pdf_page_start']}-{p['physical_pdf_page_end']}\n{p['text']}"
        for p in passages
    )


def select_oracle(case, evidence, passages, count_tokens, budget=3000):
    """Select a whole annotated support set; never truncate or invent missing sources."""
    unit_spans = {}
    for span in evidence:
        unit_spans.setdefault(span['unit_id'], []).append(span)
    ids = [p['id'] for p in passages]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate catalog passage')
    if case['answerability'] == 'answerable':
        alternatives = case['alternative_complete_evidence_sets']
        if not alternatives:
            raise ValueError('Answerable oracle has no complete reference set')
        policy = 'complete_reference_set'
    else:
        alternatives = case['abstention_support_sets']
        policy = 'abstention_support_set'
        if not alternatives:
            alternatives = [case['additional_context_evidence_unit_ids']]
            policy = 'declared_context_only_no_documentary_absence_proof'
    candidates = []
    for units in alternatives:
        if not units and case['answerability'] == 'answerable':
            raise ValueError('Answerable oracle has empty complete reference set')
        selected = {}
        for unit in sorted(set(units)):
            if unit not in unit_spans:
                raise ValueError('Reference unit missing from source catalog')
            for span in unit_spans[unit]:
                matching = [p for p in passages if all(
                    p[k] == span[k] for k in ('document_id', 'source_sha256',
                                               'extraction_sha256', 'start', 'end'))
                    and p['text'] == span['quote']]
                if not matching:
                    raise ValueError('Reference span has no exact source passage')
                passage = min(matching, key=lambda p: (not p['id'].startswith('anchor-'), p['id']))
                selected[passage['id']] = passage
        ordered = sorted(selected.values(), key=lambda p: (p['source_sha256'], p['start'], p['end'], p['id']))
        rendered = render(ordered)
        candidates.append((count_tokens(rendered), tuple(sorted(set(units))), ordered, rendered))
    tokens, units, selected, rendered = min(candidates, key=lambda x: (x[0], x[1]))
    if tokens > budget:
        raise ValueError(f'Whole oracle support set exceeds shared budget: {tokens}>{budget}')
    return {'policy': policy, 'selected_reference_units': list(units), 'passages': selected,
            'evidence_rendered': rendered, 'used_tokens': tokens, 'token_budget': budget}


def prepare(catalog, catalog_pin, baseline, baseline_pin, tokenizer_receipt, output):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError('Preserve previous control preparation')
    pinned_files(catalog / 'freeze.json', catalog_pin)
    prepared, baseline_jobs = load_jobs(baseline, baseline_pin)
    dataset = json.loads((catalog / 'dataset.json').read_text())
    if sha256(Path(dataset['reference_path'])) != dataset['reference_sha256']:
        raise ValueError('Reference changed')
    if (dataset['inventory_snapshot'], dataset['inventory_generation']) != (
            prepared['snapshot_id'], prepared['generation_id']):
        raise ValueError('Reference inventory differs from baseline')
    cases = {c['id']: c for c in dataset['cases']}
    if len(cases) != len(dataset['cases']) or set(cases) != {j['case_id'] for j in baseline_jobs}:
        raise ValueError('Control questions differ from baseline')
    # Authenticate source copies and raw intervals, not just annotation receipts.
    snapshot = (catalog.parents[1] / 'snapshots' / dataset['snapshot_id'] / 'inputs').resolve()
    originals = {}
    inputs = {str(p): sha256(p) for p in (catalog / 'freeze.json', catalog / 'dataset.json',
              baseline / 'freeze.json', baseline / 'manifest.json', tokenizer_receipt,
              Path(dataset['reference_path']))}
    for source in dataset['sources']:
        path = (snapshot / source['source_path']).resolve()
        if not path.is_relative_to(snapshot) or sha256(path) != source['source_sha256']:
            raise ValueError('Source copy changed or escapes snapshot')
        raw = subprocess.run(['pdftotext', '-raw', str(path), '-'], check=True, capture_output=True).stdout
        if hashlib.sha256(raw).hexdigest() != source['extraction_sha256']:
            raise ValueError('Source extraction changed')
        originals[source['document_id']] = raw.decode()
        inputs[str(path)] = sha256(path)
    sources = {s['document_id']: s for s in dataset['sources']}
    if len(sources) != len(dataset['sources']):
        raise ValueError('Duplicate source document identity')
    for span in [*dataset['passages'], *dataset['evidence']]:
        text = span.get('text', span.get('quote'))
        original = originals[span['document_id']]
        source = sources[span['document_id']]
        if (any(span[k] != source[k] for k in ('source_sha256', 'extraction_sha256'))
                or span['version_id'] != source['source_sha256']
                or type(span['start']) is not int or type(span['end']) is not int
                or not 0 <= span['start'] < span['end'] <= len(original)
                or original[span['start']:span['end']] != text
                or span['physical_pdf_page_start'] != original[:span['start']].count('\f') + 1
                or span['physical_pdf_page_end'] != original[:span['end'] - 1].count('\f') + 1):
            raise ValueError('Catalog source interval differs')
    control_passages, reference_mapping = oracle_passage_catalog(dataset['passages'], dataset['evidence'])
    receipt = json.loads(tokenizer_receipt.read_text())
    if receipt['model'] != 'Qwen/Qwen3-8B' or receipt['revision'] != TOKENIZER_REV:
        raise ValueError('Wrong generation tokenizer')
    checkpoint = Path(receipt['snapshot_path'])
    if any(sha256(checkpoint / n) != h for n, h in receipt['files'].items()):
        raise ValueError('Generation tokenizer changed')
    generator_tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    evidence_tokenizer = AutoTokenizer.from_pretrained('Qwen/Qwen3-Reranker-0.6B', revision=QWEN_REV, local_files_only=True)
    count = lambda text: len(evidence_tokenizer.encode(text, add_special_tokens=False))
    envelopes, jobs = {}, []
    for cid, case in sorted(cases.items()):
        oracle = select_oracle(case, dataset['evidence'], control_passages, count)
        for arm in ARMS:
            bundle = oracle if arm == 'E0-ORACLE' else {
                'policy': 'no_sources', 'selected_reference_units': [], 'passages': [],
                'evidence_rendered': '', 'used_tokens': 0, 'token_budget': 3000}
            envelope = {'config_id': arm, 'query': {'id': cid, 'question': case['question']},
                        'snapshot_id': dataset['inventory_snapshot'],
                        'generation_id': dataset['inventory_generation'], **bundle}
            # Only question and verbatim source passages enter generation.
            prompt = RESPONSE_INSTRUCTION + '\n\nPREGUNTA:\n' + case['question'] + '\n\nPASAJES:\n' + bundle['evidence_rendered']
            expected = chat_token_count(generator_tokenizer, prompt)
            if expected + 512 + 768 > 8192:
                raise ValueError('Control prompt exceeds fixed generator context')
            base_question = next(j for j in baseline_jobs if j['case_id'] == cid)['prompt']
            expected_prefix = RESPONSE_INSTRUCTION + '\n\nPREGUNTA:\n' + case['question'] + '\n\nPASAJES:\n'
            if not base_question.startswith(expected_prefix):
                raise ValueError('Question or response instruction differs from baseline')
            envelopes[cid, arm] = envelope
            jobs.append({'case_id': cid, 'config_id': arm, 'prompt': prompt,
                         'prompt_sha256': digest(prompt), 'bundle_hash': digest(envelope),
                         'expected_prompt_tokens': expected})
    expanded = []
    for index, cid in enumerate(sorted(cases)):
        for rep in range(3):
            rotation = (index + rep) % 2
            for arm in ARMS[rotation:] + ARMS[:rotation]:
                job = next(j for j in jobs if (j['case_id'], j['config_id']) == (cid, arm))
                path = output / 'bundles' / arm / f'{cid}.json'
                expanded.append({**job, 'repetition': rep, 'seed': 418 + rep, 'bundle_path': str(path)})
    for (cid, arm), envelope in envelopes.items():
        atomic_json(output / 'bundles' / arm / f'{cid}.json', envelope)
    atomic_json(output / 'source-catalog.json', {
        **dataset, 'passages': control_passages,
        'parent_catalog_sha256': sha256(catalog / 'dataset.json'),
        'reference_interval_mapping': reference_mapping,
        'scope': 'Separate oracle catalog adds exact authenticated reference intervals; original retrieval catalog unchanged.'})
    for job in expanded:
        job['bundle_envelope_sha256'] = sha256(Path(job['bundle_path']))
    names = ('prepare_legal_e0_controls.py', 'run_legal_dev_experiment.py',
             'run_legal_additional_generation.py', 'run_legal_e0_generation.py',
             'prepare_legal_e0_generation.py', 'compile_legal_temporal_registry.py',
             'legal_experiment_core.py', 'prepare_legal_corpus.py', 'build_legal_dev_experiment.py',
             'prepare_legal_replay_review.py', 'audit_research_corpus.py', 'reconcile_legal_catalog.py')
    manifest = {'status': 'Planned', 'scope': 'Separate E0 development oracle/no-source diagnostic preparation',
                'configurations': list(ARMS), 'expected_jobs': len(expanded), 'expected_questions': len(cases),
                'inputs': inputs, 'baseline_preparation_pin': baseline_pin, 'catalog_pin': catalog_pin,
                'generator': GENERATOR, 'generator_digest': GENERATOR_DIGEST,
                'options': prepared['options'], 'format': 'json', 'think': False,
                'prompt': RESPONSE_INSTRUCTION, 'tokenizer': receipt,
                'evidence_tokenizer': 'Qwen/Qwen3-Reranker-0.6B@' + QWEN_REV,
                'selection': 'Minimum rendered-token complete support alternative; tie by sorted unit IDs. Whole spans, stable source/offset order, no truncation. For insufficient cases use abstention support sets, otherwise declared context only.',
                'reference_evidence_used_for_oracle': True, 'reference_answer_prose_in_prompt': False,
                'labels_in_prompt': False, 'held_out_test': False, 'inference_executed': False,
                'oracle_added_intervals': len(control_passages) - len(dataset['passages']),
                'jobs_sha256_canonical': digest(expanded),
                'code': {n: sha256(Path(__file__).with_name(n)) for n in names},
                'limitations': ['Selected from already exposed development references; not deployable retrieval or held-out evaluation.',
                               'Missing facts and errata remain missing; an oracle supplies documentary evidence, not a real-case determination.',
                               'No-source outputs are instruction-following diagnostics under the same source-only prompt.',
                               'Separate execution/cold-warm conditions must be reported; original five-arm results remain unchanged.']}
    atomic_json(output / 'manifest.json', manifest)
    atomic_json(output / 'jobs.json', expanded)
    for name in names:
        path = output / 'code' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Path(__file__).with_name(name).read_bytes())
    atomic_json(output / 'freeze.json', {'status': 'Verified', 'scope': 'Preparation integrity only',
                'files': {str(p.relative_to(output)): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    print(json.dumps({'jobs': len(expanded), 'freeze_sha256': sha256(output / 'freeze.json'),
                      'max_prompt_tokens': max(j['expected_prompt_tokens'] for j in expanded),
                      'max_evidence_tokens': max(e['used_tokens'] for e in envelopes.values())}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('catalog', 'baseline', 'tokenizer-receipt', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('catalog-pin', 'baseline-pin'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    prepare(args.catalog, args.catalog_pin, args.baseline, args.baseline_pin, args.tokenizer_receipt, args.output)
