"""Project known pilot questions and whole original sources for label-free retrieval."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_hybrid_bge import validate_dataset

CODE = ('prepare_legal_pilot_retrieval.py', 'prepare_legal_e0_hybrid_bge.py',
        'build_legal_dev_experiment.py', 'compile_legal_temporal_registry.py',
        'legal_experiment_core.py', 'prepare_legal_corpus.py',
        'audit_research_corpus.py', 'reconcile_legal_catalog.py')


def source_windows(sources, document_ids, extract):
    passages = []
    seen = set()
    for source in sources:
        checksum = source['source_sha256']
        if checksum in seen or len(document_ids.get(checksum, set())) != 1:
            raise ValueError('Duplicate source or ambiguous document identity')
        seen.add(checksum)
        raw = extract(source)
        if hashlib.sha256(raw).hexdigest() != source['extraction_sha256']:
            raise ValueError('Whole-source extraction changed')
        text = raw.decode('utf-8')
        doc = next(iter(document_ids[checksum]))
        for start in range(0, len(text), 1000):
            end = min(start + 1200, len(text))
            if not text[start:end].strip():
                continue
            p = {'document_id': doc, 'source_sha256': checksum,
                 'extraction_sha256': source['extraction_sha256'], 'version_id': checksum,
                 'start': start, 'end': end, 'text': text[start:end],
                 'page_start': text[:start].count('\f') + 1, 'page_end': text[:end-1].count('\f') + 1}
            passages.append({'id': 'p-' + digest(p)[:20], **p})
    if not passages or set(document_ids) != seen:
        raise ValueError('Empty source inventory or unmatched document identity')
    return passages


def project(dataset, passages):
    if dataset['dataset_role'] != 'development' or dataset['held_out_test'] is not False:
        raise ValueError('Only known development can enter this preparation')
    if any(c['split'] != 'development' for c in dataset['cases']):
        raise ValueError('Mixed case roles')
    queries = [{'id': c['id'], 'question': c['question']} for c in dataset['cases']]
    result = {'schema_version': 1,
        'snapshot_id': 'pilot-sources-' + digest([s['source_sha256'] for s in dataset['sources']]),
        'generation_id': digest(passages), 'cases': queries, 'passages': passages,
        'query_inputs': 'id and question only; no answers, facts, reference spans or answerability; known pilot development'}
    # Existing candidate transport uses this version prefix. It does not rename
    # the pilot experiment or establish compatibility with the earlier E0 corpus.
    result['dataset_version'] = 'e0-candidates-' + digest(result)
    validate_dataset(result)
    return result


def prepare(dataset_path, dataset_pin, output):
    if output.exists():
        raise FileExistsError('Preserve prior pilot preparation')
    if sha256(dataset_path) != dataset_pin:
        raise ValueError('Reference dataset differs from caller pin')
    dataset = json.loads(dataset_path.read_text())
    if dataset['dataset_version'] != 'pilot-development-' + digest({k: v for k, v in dataset.items() if k != 'dataset_version'}):
        raise ValueError('Reference dataset identity changed')
    document_ids = {}
    for unit in dataset['evidence_units']:
        for span in unit['spans']:
            document_ids.setdefault(span['source_sha256'], set()).add(span['document_id'])

    def extract(source):
        if sha256(Path(source['source_path'])) != source['source_sha256']:
            raise ValueError('Original source changed')
        return subprocess.run(['pdftotext', '-raw', source['source_path'], '-'],
                              capture_output=True, check=True, timeout=60).stdout

    passages = source_windows(dataset['sources'], document_ids, extract)
    projected = project(dataset, passages)
    atomic_json(output / 'MULTI/dataset.json', projected)
    manifest = {'status': 'Implemented', 'experiment_id': 'pilot240-question-only-retrieval-v1',
        'plan_revision': 'AJ-plan-v2', 'scope': 'All whole-source windows, no gold-selected passages',
        'dataset_path': str(dataset_path.resolve()), 'dataset_sha256': dataset_pin,
        'candidate_dataset_sha256': sha256(output / 'MULTI/dataset.json'),
        'source_inputs': {s['source_path']: s['source_sha256'] for s in dataset['sources']},
        'questions': len(projected['cases']), 'passages': len(passages), 'sources': len(dataset['sources']),
        'transport_schema': 'Existing E0 candidate schema; new pilot corpus and generation identity',
        'gold_read_by_preparer': True, 'ranker_inputs': ['id', 'question', 'whole_source_windows'],
        'reference_fields_in_ranker_dataset': False, 'held_out_test': False, 'training_executed': False,
        'ranking_executed': False, 'segmentation': {'characters': 1200, 'stride': 1000},
        'code': {n: sha256(Path(__file__).with_name(n)) for n in CODE},
        'limitations': ['Corpus was selected during pilot authoring; not an unseen corpus.',
            'Full original files are indexed; page fidelity outside reviewed anchors is not certified.',
            'Compatibility of serialization is not comparability to E0 with different sources.']}
    atomic_json(output / 'preparation.json', manifest)
    for n in manifest['code']:
        p = output / 'code' / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(Path(__file__).with_name(n).read_bytes())
    atomic_json(output / 'freeze-ranking-v1.json', {'status': 'Verified', 'scope': 'Question-only projection and whole source extraction; independent audit pending',
        'files': {p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-path', type=Path, required=True)
    parser.add_argument('--dataset-pin', required=True)
    parser.add_argument('--output', type=Path, required=True)
    result = prepare(**vars(parser.parse_args()))
    print(json.dumps({k: result[k] for k in ('questions', 'passages', 'sources')}))
