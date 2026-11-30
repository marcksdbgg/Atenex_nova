"""Find minimum shared-span leakage groups without claiming semantic independence."""
import argparse
import hashlib
import json
import subprocess
from collections import defaultdict
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256


def audit(packets, output):
    if output.exists():
        raise FileExistsError('Preserve prior grouping audit')
    case_spans, input_hashes, recovered = {}, {}, {}
    for packet in packets:
        data = json.loads(packet.read_text())
        input_hashes[str(packet)] = sha256(packet)
        units = list(data.get('evidence_units', []))
        for source in data.get('sources', {}).values():
            reviewed = source['reviewed_units']
            units.extend(reviewed if isinstance(reviewed, list) else reviewed.values())
        by_id = {}
        for unit in units:
            spans = unit.get('evidence_spans', [unit])
            normalized = []
            for s in spans:
                h = s.get('source_sha256', unit.get('source_sha256'))
                x = unit.get('extraction_sha256', unit.get('extracted_text_sha256', unit.get('own_extraction_sha256')))
                start = s.get('raw_char_start', s.get('raw_text_char_start'))
                end = s.get('raw_char_end', s.get('raw_text_char_end'))
                if h and not x:
                    path = Path(unit['source_path'])
                    if h not in recovered:
                        if sha256(path) != h:
                            raise ValueError('Changed original source')
                        raw = subprocess.run(['pdftotext', '-raw', str(path), '-'], check=True,
                                             capture_output=True, timeout=60).stdout
                        recovered[h] = (hashlib.sha256(raw).hexdigest(), raw.decode('utf-8'))
                    x, text = recovered[h]
                    if not isinstance(start, int) or not isinstance(end, int) or text[start:end] != s['quote']:
                        raise ValueError('Legacy unit cannot be bound to fresh extraction')
                if not h or not x or not isinstance(start, int) or not isinstance(end, int) or start >= end:
                    raise ValueError('Cannot establish source/extraction interval for ' + unit['unit_id'])
                normalized.append((h, x, start, end))
            normalized = tuple(sorted(set(normalized)))
            if unit['unit_id'] in by_id and by_id[unit['unit_id']] != normalized:
                raise ValueError('Duplicate unit identifier with different source spans')
            by_id[unit['unit_id']] = normalized
        for case in data['cases']:
            refs = (set(case.get('evidence_unit_ids', [])) | set(case.get('additional_context_evidence_unit_ids', []))
                    | set(case.get('supporting_context_unit_ids', [])))
            for claim in case['required_claims']:
                linked = claim.get('evidence_unit_ids', claim.get('supporting_unit_ids'))
                if linked is None:
                    raise ValueError('Unknown claim evidence schema')
                refs.update(linked)
            for field in ['alternative_complete_evidence_sets', 'abstention_support_sets']:
                refs.update(u for alt in case.get(field, []) for u in alt['unit_ids'])
            refs.update(u for alt in case.get('alternative_minimal_complete_evidence_sets', []) for u in alt)
            if refs - by_id.keys():
                raise ValueError('Unresolved evidence IDs')
            if case['case_id'] in case_spans:
                raise ValueError('Duplicate case ID')
            case_spans[case['case_id']] = sorted({span for uid in refs for span in by_id[uid]})
    parent = {c: c for c in case_spans}

    def find(c):
        while parent[c] != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c

    edges = []
    case_ids = sorted(case_spans)
    for i, left in enumerate(case_ids):
        for right in case_ids[i + 1:]:
            overlaps = []
            for a in case_spans[left]:
                for b in case_spans[right]:
                    if a[:2] == b[:2] and max(a[2], b[2]) < min(a[3], b[3]):
                        overlaps.append({'source_sha256': a[0], 'extraction_sha256': a[1],
                                         'intersection': [max(a[2], b[2]), min(a[3], b[3])]})
            if overlaps:
                parent[find(right)] = find(left)
                edges.append({'left': left, 'right': right, 'shared_spans': overlaps})
    groups = defaultdict(list)
    for c in case_ids:
        groups[find(c)].append(c)
    result = {'status': 'Verified', 'scope': 'Mechanical shared-span connected components only',
        'case_count': len(case_ids), 'component_count': len(groups),
        'component_sizes': sorted([len(v) for v in groups.values()], reverse=True),
        'components': sorted(groups.values(), key=lambda v: (-len(v), v)), 'edges': edges,
        'input_sha256': input_hashes, 'code_sha256': sha256(Path(__file__)),
        'legacy_missing_extraction_hashes_recovered_from_original': {h: v[0] for h, v in recovered.items()},
        'held_out_test_created': False, 'semantic_grouping_complete': False, 'independent_case_count': None,
        'limitations': ['Disjoint spans can still describe the same norm, paraphrase or related version; further semantic grouping required.',
            'References include alternative chains and additional context; bridges can create large components.',
            'Every supplied case is known development material; no split can make it unseen.']}
    atomic_json(output, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {'components', 'edges', 'input_sha256'}}, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--packet', type=Path, action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    audit(args.packet, args.output)
