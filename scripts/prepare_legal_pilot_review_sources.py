"""Build a source-grounded review catalog for pilot response replays, without answers from models."""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


def validate_span(span, raw, extraction, text_key):
    if (type(span['start']) is not int or type(span['end']) is not int
            or not 0 <= span['start'] < span['end'] <= len(raw)
            or type(span['physical_pdf_page_start']) is not int
            or type(span['physical_pdf_page_end']) is not int
            or (span['physical_pdf_page_start'], span['physical_pdf_page_end']) !=
               (raw[:span['start']].count('\f') + 1, raw[:span['end'] - 1].count('\f') + 1)
            or span['extraction_sha256'] != extraction
            or span[text_key] != raw[span['start']:span['end']]):
        raise ValueError('Review text, typed coordinates, pages or extraction differ from original')


def assemble(reference, dataset, raw_sources):
    if (reference['dataset_role'] != 'development' or reference['held_out_test'] is not False
            or len({c['id'] for c in reference['cases']}) != len(reference['cases'])
            or len({c['id'] for c in dataset['cases']}) != len(dataset['cases'])
            or {c['id']: c['question'] for c in reference['cases']} !=
               {c['id']: c['question'] for c in dataset['cases']}):
        raise ValueError('Reference and source-only question universe differ')
    sources = {s['source_sha256']: s for s in reference['sources']}
    if len(sources) != len(reference['sources']) or set(raw_sources) != set(sources):
        raise ValueError('Duplicate or missing original sources')
    documents, evidence, seen = {}, [], set()
    for unit in reference['evidence_units']:
        if unit['id'] in seen or not unit['spans']:
            raise ValueError('Duplicate or empty reference evidence unit')
        seen.add(unit['id'])
        for i, span in enumerate(unit['spans']):
            sh = span['source_sha256']
            validate_span(span, raw_sources[sh], sources[sh]['extraction_sha256'], 'quote')
            documents.setdefault(sh, set()).add(span['document_id'])
            evidence.append({**span, 'id': unit['id'] + f'::span-{i}', 'unit_id': unit['id'], 'version_id': sh})
    if set(documents) != set(sources) or any(len(v) != 1 for v in documents.values()):
        raise ValueError('Ambiguous or missing source document identities')
    passages, passage_ids = [], set()
    for passage in dataset['passages']:
        passage = {**passage, 'physical_pdf_page_start': passage['page_start'],
                   'physical_pdf_page_end': passage['page_end']}
        sh = passage['source_sha256']
        if (passage['version_id'] != sh or passage['document_id'] not in documents[sh]
                or passage['id'] in passage_ids):
            raise ValueError('Passage version, document or unique identity differs')
        validate_span(passage, raw_sources[sh], sources[sh]['extraction_sha256'], 'text')
        passages.append(passage)
        passage_ids.add(passage['id'])
    if not passages:
        raise ValueError('Empty review passage universe')
    for case in reference['cases']:
        units = {u for claim in case['required_claims'] for u in claim['evidence_unit_ids']}
        for key in ('alternative_complete_evidence_sets', 'abstention_support_sets'):
            units.update(u for group in case[key] for u in group)
        units.update(case['additional_context_evidence_unit_ids'])
        units.update(case['declared_evidence_unit_ids'])
        if not units <= seen:
            raise ValueError('Case points to an absent reference evidence unit')
    return passages, evidence, {sh: next(iter(ids)) for sh, ids in documents.items()}


def prepare(reference_path, reference_pin, source, source_pin, output):
    if output.exists():
        raise FileExistsError('Preserve existing review source catalog')
    if sha256(reference_path) != reference_pin:
        raise ValueError('Reference pin differs')
    files = pinned_files(source / 'freeze.json', source_pin)['files']
    if 'dataset.json' not in files:
        raise ValueError('Missing frozen source-only dataset')
    reference = json.loads(reference_path.read_text())
    dataset = json.loads((source / 'dataset.json').read_text())
    raw_sources = {}
    for row in reference['sources']:
        path = Path(row['source_path'])
        if sha256(path) != row['source_sha256']:
            raise ValueError('Original PDF changed')
        raw = subprocess.run(['pdftotext', '-raw', str(path), '-'], check=True,
                             capture_output=True, timeout=60).stdout
        if hashlib.sha256(raw).hexdigest() != row['extraction_sha256']:
            raise ValueError('Original raw extraction changed')
        raw_sources[row['source_sha256']] = raw.decode('utf-8')
    passages, evidence, documents = assemble(reference, dataset, raw_sources)
    review_snapshot = 'pilot240-review-sources-' + digest(sorted(documents))
    snapshot = output.parents[1] / 'snapshots' / review_snapshot / 'inputs'
    sources = []
    for row in reference['sources']:
        name = row['source_sha256'] + '.pdf'
        target = snapshot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            temporary = target.with_suffix('.tmp')
            shutil.copyfile(row['source_path'], temporary)
            if sha256(temporary) != row['source_sha256']:
                raise ValueError('Source copy differs')
            temporary.replace(target)
        if sha256(target) != row['source_sha256']:
            raise ValueError('Existing source copy differs')
        sources.append({**row, 'original_source_path': row['source_path'], 'source_path': name,
                        'document_id': documents[row['source_sha256']]})
    result = {
        'status': 'Verified', 'scope': 'Pilot reviewer source catalog; no model responses or generator change',
        'snapshot_id': review_snapshot, 'sources': sources, 'passages': passages, 'evidence': evidence,
        'reference_path': str(reference_path.resolve()), 'reference_sha256': reference_pin,
        'generation_id': dataset['generation_id'], 'evidence_snapshot_id': dataset['snapshot_id'],
        'source_root': str(source.resolve()), 'source_freeze_sha256': source_pin,
        'cases': reference['cases'], 'held_out_test': False, 'human_review': False,
        'code_sha256': sha256(Path(__file__)), 'visual_QA': 'Planned',
    }
    atomic_json(output / 'dataset.json', result)
    (output / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    test = Path(__file__).parent / 'tests/test_prepare_legal_pilot_review_sources.py'
    (output / test.name).write_bytes(test.read_bytes())
    atomic_json(output / 'freeze.json', {
        'files': {p.name: sha256(p) for p in output.iterdir() if p.is_file()},
        'source_copies': {str(snapshot / s['source_path']): s['source_sha256'] for s in sources}})
    return {'passages': len(passages), 'evidence_spans': len(evidence), 'sources': len(sources),
            'cases': len(reference['cases']), 'freeze_sha256': sha256(output / 'freeze.json')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('reference', 'source', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('reference-pin', 'source-pin'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.reference, args.reference_pin, args.source, args.source_pin, args.output)))
