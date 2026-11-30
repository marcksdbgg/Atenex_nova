"""Capture separate E0 oracle/no-source outputs, complete contexts and reviewed source spans."""

import argparse
import copy
import datetime
import json
from dataclasses import asdict
from pathlib import Path

from adjudicate_legal_e0_control_reviews import primary
from compile_legal_temporal_registry import pinned_files
from legal_adjudication_integrity import (
    validate_batch_identity_and_controls,
    validate_citation_semantics,
    validate_citations_against_response,
    validate_claim_coverage,
    validate_control_citations,
    validate_judgment_types,
    validate_strict_sensitivity,
    verify_adjudication_freeze,
)
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_controls import ARMS
from render_legal_additional_report import PAGE, resolve_quote
from run_legal_additional_generation import inspect_generation_row
from run_legal_e0_controls import load_jobs, validate_row


def render(preparation, pin, catalog, catalog_pin, replay, output):
    if output.exists() or output.with_suffix('.manifest.json').exists():
        raise FileExistsError('Preserve previous capture')
    prepared, jobs = load_jobs(preparation, pin)
    pinned_files(catalog / 'freeze.json', catalog_pin)
    parent_dataset = json.loads((catalog / 'dataset.json').read_text())
    dataset = json.loads((preparation / 'source-catalog.json').read_text())
    if (dataset['parent_catalog_sha256'] != sha256(catalog / 'dataset.json')
            or any(dataset[k] != parent_dataset[k] for k in ('cases', 'evidence', 'sources',
                'reference_path', 'reference_sha256', 'inventory_snapshot', 'inventory_generation'))):
        raise ValueError('Control reference catalog differs from parent')
    if sha256(Path(dataset['reference_path'])) != dataset['reference_sha256']:
        raise ValueError('Reference changed')
    if (dataset['inventory_generation'], dataset['inventory_snapshot']) != (parent_dataset['inventory_generation'], parent_dataset['inventory_snapshot']):
        raise ValueError('Catalog inventory differs')
    cases = {c['id']: c for c in dataset['cases']}
    if len(cases) != len(dataset['cases']) or set(cases) != {j['case_id'] for j in jobs}:
        raise ValueError('Duplicate or mismatched reference questions')
    manifest_path = replay / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    if (manifest['preparation_freeze_sha256'] != pin
            or manifest['preparation_manifest_sha256'] != sha256(preparation / 'manifest.json')
            or Path(manifest['preparation_root']).resolve() != preparation.resolve()
            or manifest['options'] != prepared['options'] or manifest['configurations'] != list(ARMS)):
        raise ValueError('Replay preparation differs')
    expected = {(j['case_id'], j['config_id'], j['repetition']): j for j in jobs}
    if len(expected) != len(jobs):
        raise ValueError('Duplicate prepared job')
    snapshot = (catalog.parents[1] / 'snapshots' / dataset['snapshot_id'] / 'inputs').resolve()
    source_paths = {}
    for source in dataset['sources']:
        path = (snapshot / source['source_path']).resolve()
        if not path.is_relative_to(snapshot) or sha256(path) != source['source_sha256']:
            raise ValueError('Original copy changed or escapes snapshot')
        source_paths[source['source_sha256']] = path
    passages = {}
    for original in dataset['passages']:
        p = dict(original)
        if p['id'] in passages:
            raise ValueError('Duplicate passage identity')
        p['page_start'] = p['physical_pdf_page_start']
        p['source_url'] = source_paths[p['source_sha256']].as_uri() + f"#page={p['page_start']}"
        passages[p['id']] = p
    inputs = {str(catalog / 'freeze.json'): catalog_pin, str(preparation / 'freeze.json'): pin,
              str(catalog / 'dataset.json'): sha256(catalog / 'dataset.json'),
              str(preparation / 'source-catalog.json'): sha256(preparation / 'source-catalog.json'),
              str(manifest_path): sha256(manifest_path)}
    reviews = {}
    for path in sorted(replay.glob('blind-review-batch-*/adjudication-v1.json')):
        inputs[str(path.parent / 'freeze-adjudication-v1.json')] = verify_adjudication_freeze(path)
        inputs[str(path)] = sha256(path)
        adjudicated = json.loads(path.read_text())
        for name, value in adjudicated['expected_inputs'].items():
            if sha256(path.parent / name) != value:
                raise ValueError('Review input changed')
        if sha256(path.parent / 'coordinator-decisions-v1.json') != adjudicated['decisions_sha256']:
            raise ValueError('Coordinator decisions changed')
        validate_batch_identity_and_controls(adjudicated, path.parent, primary)
        validate_control_citations(adjudicated, path.parent, dataset, catalog)
        for row in adjudicated['observed_outputs']:
            origin = row['provenance']
            key = (origin['case_id'], origin['config_id'], origin['rep'])
            if key in reviews or key not in expected or type(key[2]) is not int:
                raise ValueError('Duplicate or unexpected review identity')
            validate_claim_coverage(row, len(cases[key[0]]['required_claims']))
            validate_judgment_types(row)
            validate_citation_semantics(row)
            validate_strict_sensitivity(row)
            if row['overall_supported_correct'] is not primary(row):
                raise ValueError('Primary differs from components')
            reviews[key] = row
    responses, response_keys = [], set()
    for path in sorted((replay / 'responses').glob('*/*.json')):
        raw = json.loads(path.read_text())
        key = (raw['case_id'], raw['config_id'], raw['repetition'])
        if key in response_keys or key not in expected or type(key[2]) is not int:
            raise ValueError('Duplicate or unexpected response identity')
        canonical_path = replay / 'responses' / key[1] / f'{key[0]}-r{key[2]}.json'
        if path.resolve() != canonical_path.resolve():
            raise ValueError('Response stored under wrong job path')
        job = expected[key]
        validate_row(raw, job, digest(manifest), manifest['options'])
        response_keys.add(key)
        envelope_path = Path(job['bundle_path'])
        envelope = json.loads(envelope_path.read_text())
        if envelope['query'] != {'id': key[0], 'question': cases[key[0]]['question']}:
            raise ValueError('Reference question differs from generated question')
        provided = {}
        for p in envelope['passages']:
            verified = passages[p['id']]
            if (any(verified[k] != v for k, v in p.items())
                    or set(p) != set(verified) - {'page_start', 'source_url'} or p['id'] in provided):
                raise ValueError('Supplied passage identity differs from source catalog')
            provided[p['id']] = p
        review = reviews.get(key)
        body, _, problems = inspect_generation_row(raw)
        body = copy.deepcopy(body) if isinstance(body, dict) else None
        if review:
            validate_citations_against_response(review, body, provided)
            origin = review['provenance']
            if (origin['sha256'] != sha256(path) or Path(origin['path']).resolve() != path.resolve()
                    or origin['answerability'] != cases[key[0]]['answerability']
                    or review['technical_complete'] is not (not problems) or review['technical_problems'] != problems
                    or review['deployment_success'] is not (False if problems else review['overall_supported_correct'])):
                raise ValueError('Reviewed provenance or technical result changed')
        number = 0
        claims = (body or {}).get('claims', [])
        for claim in claims if isinstance(claims, list) else []:
            if not isinstance(claim, dict) or not isinstance(claim.get('citations'), list):
                continue
            for cite in claim['citations']:
                if not isinstance(cite, dict) or not isinstance(cite.get('passage_id'), str) or not isinstance(cite.get('quote'), str):
                    continue
                source = provided.get(cite['passage_id'])
                anchors = resolve_quote(source['text'], cite['quote'], allow_whitespace=True) if source else ()
                status = 'invalid' if not anchors else 'ambiguous' if len(anchors) > 1 else anchors[0].match_kind
                cite.update(anchor_status=status, strict_anchor_status=status, anchors=[asdict(a) for a in anchors])
                if review:
                    if number >= len(review['citations']):
                        raise ValueError('Review missing canonical citation')
                    checked = review['citations'][number]
                    if (checked['claim_text'] != claim.get('text') or checked['passage_id'] != cite['passage_id']
                            or checked.get('quote', cite['quote']) != cite['quote']
                            or checked['strict_resolver_anchor_status'] != status):
                        raise ValueError('Canonical citation or strict anchor identity differs')
                    cite.update(anchor_status=checked['anchor_status'], reviewed_support=checked['support'],
                                reviewed_passage_semantic_support=checked.get('passage_semantic_support'),
                                reviewed_support_reason=checked.get('reason'))
                number += 1
        if review and number != len(review['citations']):
            raise ValueError('Review has noncanonical citations')
        responses.append({**{k: raw.get(k) for k in ('case_id', 'config_id', 'repetition', 'status', 'error', 'wall_seconds', 'bundle_hash')},
            'response': body, 'done_reason': (raw.get('raw_response') or {}).get('done_reason'),
            'completion_tokens': (raw.get('raw_response') or {}).get('eval_count'), 'review': review,
            'provided_ids': list(provided), 'provided_context': envelope['evidence_rendered'],
            'packed_tokens': envelope['used_tokens'], 'technical_problems': problems,
            'raw_response_text': (raw.get('raw_response') or {}).get('response')})
        inputs[str(path)] = sha256(path)
        inputs[str(envelope_path)] = sha256(envelope_path)
    if set(reviews) - response_keys:
        raise ValueError('Review has no observed response')
    payload = {'captured_at': datetime.datetime.now(datetime.UTC).isoformat(), 'response_count': len(responses),
        'expected_response_count': len(expected), 'reviewed_count': len(reviews), 'configurations': list(ARMS),
        'cases': [{**c, 'reference_answer': c['acceptable_answer'], 'required_claims': [x['text'] for x in c['required_claims']]}
                  for c in dataset['cases']], 'responses': responses, 'passages': passages,
        'generator_id': manifest.get('generator', 'Qwen3:8b'),
        'manifest': {'input_sha256': inputs, 'code_sha256': sha256(Path(__file__)),
            'template_sha256': sha256(Path(__file__).with_name('render_legal_additional_report.py')),
            'snapshot_id': dataset['snapshot_id'], 'generation_id': dataset['inventory_generation'],
            'reference_origin': 'agent_reviewed', 'human_review': False, 'held_out': False,
            'development_response_review_complete': response_keys == set(reviews) == set(expected),
            'missing_response_keys': sorted(set(expected)-response_keys), 'missing_review_keys': sorted(set(expected)-set(reviews)),
            'visual_qa': 'Planned', 'complete_experiment': False,
            'scope': 'Separate known E0 oracle/no-source diagnostic; opaque source hashes do not guarantee an oracle ceiling'}}
    page = PAGE.replace('28 preguntas conocidas y 104 pasajes seleccionados', f"{len(cases)} preguntas conocidas y {len(passages)} pasajes de origen; controles oracle/sin fuentes")
    page = page.replace("['JINA','LAYA-ZS','JEFF-OPEN']", 'D.configurations')
    page = page.replace('repeat(3,minmax(0,1fr))', 'repeat(2,minmax(0,1fr))')
    page = page.replace('El juicio de soporte puede usar el pasaje completo;',
        'El oracle conserva fuentes identificadas por hashes: algunos contextos no muestran instrumento/año legibles. '
        'La cobertura de referencias no garantiza un techo de respuesta. El control sin fuentes mantiene la instrucción de responder sólo con fuentes. '
        'El juicio de soporte puede usar el pasaje completo;')
    page = page.replace("'Pendiente de revisión semántica'", "(r.review?'Juicio semántico sin resolver':'Pendiente de revisión semántica')")
    page = page.replace("r.wall_seconds.toFixed(1)", "(r.wall_seconds??0).toFixed(1)")
    page = page.replace("  for(const id of r.provided_ids)", "  const ctx=el('details');ctx.append(el('summary','Contexto completo entregado, incluidas anotaciones'),el('pre',r.provided_context));p.append(ctx);\n  for(const id of r.provided_ids)")
    encoded = json.dumps(payload, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page.replace('__DATA__', encoded), encoding='utf-8')
    atomic_json(output.with_suffix('.manifest.json'), {**payload['manifest'], 'report_sha256': sha256(output),
        'response_count': len(responses), 'reviewed_count': len(reviews), 'captured_at': payload['captured_at']})
    print(json.dumps({'path': str(output), 'responses': len(responses), 'reviewed': len(reviews)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('preparation', 'catalog', 'replay', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('pin', 'catalog-pin'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    render(args.preparation, args.pin, args.catalog, args.catalog_pin, args.replay, args.output)
