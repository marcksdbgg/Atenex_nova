"""Freeze question-only cross-review inputs after a successful original-source audit."""
import argparse
import json
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256


def prepare(packet, audit, output, expected_cases=40):
    if output.exists() or output.with_suffix('.provenance.json').exists():
        raise FileExistsError('Preserve frozen cross-review packet')
    source = json.loads(packet.read_text())
    checked = json.loads(audit.read_text())
    if checked['errors'] or checked['packet_sha256'] != sha256(packet) or checked['status'] != 'Verified':
        raise ValueError('Author packet lacks a matching successful original-source audit')
    cases = source['cases']
    if expected_cases < 1 or len(cases) != expected_cases or len({c['case_id'] for c in cases}) != expected_cases:
        raise ValueError(f'Expected {expected_cases} distinct formulations')
    blind = {'schema_version': 1,
        'scope': 'Independent blind closed-snapshot review. Author answers, labels, citations and controls withheld. Develop an independent reference from the original sources. Do not infer current external validity.',
        'source_files': sorted({u['source_path'] for u in source['evidence_units']}),
        'cases': [{'case_id': c['case_id'], 'question': c['question'], 'fact_date': c.get('fact_date')} for c in cases]}
    atomic_json(output, blind)
    atomic_json(output.with_suffix('.provenance.json'), {'author_packet_sha256': sha256(packet),
        'source_audit_sha256': sha256(audit), 'blind_packet_sha256': sha256(output),
        'code_sha256': sha256(Path(__file__)), 'fields_removed': ['answers', 'answerability', 'claims', 'evidence links', 'controls']})
    print(json.dumps({'packet': str(output), 'sha256': sha256(output), 'cases': len(cases)}))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['packet', 'audit', 'output']:
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--expected-cases', type=int, default=40)
    args = p.parse_args()
    prepare(args.packet, args.audit, args.output, args.expected_cases)
