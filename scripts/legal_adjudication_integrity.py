"""Verify immutable adjudication receipts before consuming their arithmetic."""

import json
from pathlib import Path

from prepare_legal_corpus import sha256


def verify_adjudication_freeze(path: Path):
    root = path.parent.resolve()
    freeze_path = root / 'freeze-adjudication-v1.json'
    frozen = json.loads(freeze_path.read_text())
    files = frozen.get('files')
    if (not isinstance(files, dict) or path.name not in files
            or 'coordinator-decisions-v1.json' not in files):
        raise ValueError('Adjudication freeze must bind outcome and decisions')
    for name, expected in files.items():
        target = (root / name).resolve()
        if not target.is_relative_to(root) or sha256(target) != expected:
            raise ValueError('Frozen adjudication artifact changed: ' + name)
    return sha256(freeze_path)


def validate_claim_coverage(row, required_count):
    if (type(row["required_claims_covered"]) is not int
            or type(row["required_claims_total"]) is not int
            or row["required_claims_total"] != required_count
            or not 0 <= row["required_claims_covered"] <= required_count):
        raise ValueError("Invalid reference claim coverage")


def validate_citation_credit(row):
    for cite in row["citations"]:
        if cite["anchor_status"] not in {"exact", "whitespace_only", "invalid", "ambiguous"}:
            raise ValueError("Unknown canonical anchor status")
        if cite["support"] not in {"full", "partial", "none"}:
            raise ValueError("Unknown citation credit")
        if cite["anchor_status"] in {"invalid", "ambiguous"} and cite["support"] != "none":
            raise ValueError("Invalid or ambiguous canonical anchor cannot receive citation credit")


def validate_citation_semantics(row):
    """Validate internal labels, without substituting for a semantic reviewer."""
    validate_citation_credit(row)
    order = {'none': 0, 'partial': 1, 'full': 2}
    for cite in row['citations']:
        semantic = cite.get('passage_semantic_support')
        if semantic not in order or order[cite['support']] > order[semantic]:
            raise ValueError('Canonical citation credit exceeds semantic support or label is invalid')


def validate_judgment_types(row):
    for field in ('conclusion_correct', 'material_error', 'all_material_claims_supported',
                  'overall_supported_correct', 'technical_complete', 'deployment_success',
                  'strict_resolver_sensitivity_primary'):
        if row[field] is not None and type(row[field]) is not bool:
            raise ValueError('Judgment must be bool or unknown: ' + field)


def validate_citations_against_response(row, response, provided):
    """Resolve both anchor policies afresh; this verifies text, not entailment."""
    from audit_legal_response_reviews_v2 import (
        policy_statuses,
        resolve_quote,
        whitespace_candidates,
    )

    claims = response.get('claims', []) if isinstance(response, dict) else []
    submitted = [(claim.get('text'), cite) for claim in claims if isinstance(claim, dict)
                 and isinstance(claim.get('citations'), list) for cite in claim['citations']
                 if isinstance(cite, dict) and isinstance(cite.get('passage_id'), str)
                 and isinstance(cite.get('quote'), str)] if isinstance(claims, list) else []
    if len(submitted) != len(row['citations']):
        raise ValueError('Review citation count differs from raw response')
    for (text, cite), checked in zip(submitted, row['citations'], strict=True):
        p = provided.get(cite['passage_id'])
        matches = resolve_quote(p['text'], cite['quote'], allow_whitespace=True) if p else ()
        strict = 'invalid' if not matches else 'ambiguous' if len(matches) > 1 else matches[0].match_kind
        count = whitespace_candidates(p['text'], cite['quote']) if p else 0
        if (checked['claim_text'] != text or checked['passage_id'] != cite['passage_id']
                or not isinstance(checked.get('quote'), str) or checked['quote'] != cite['quote']
                or checked['strict_resolver_anchor_status'] != strict
                or checked['anchor_status'] not in policy_statuses(strict, count)):
            raise ValueError('Reviewed citation identity or fresh anchor resolution differs')
        if checked['anchor_status'] in {'exact', 'whitespace_only'}:
            if any(checked.get(k) != p.get(k) or k not in p for k in
                   ('document_id', 'source_sha256', 'extraction_sha256')):
                raise ValueError('Reviewed citation source metadata differs')
            offsets = checked.get('source_offsets')
            if offsets is None and 'raw_char_start' in checked:
                offsets = [{'start': checked['raw_char_start'], 'end': checked['raw_char_end']}]
            if not isinstance(offsets, list) or not offsets:
                raise ValueError('Valid reviewed citation lacks coordinates')
            for interval in offsets:
                start, end = interval['start'], interval['end']
                if (type(start) is not int or type(end) is not int
                        or not p['start'] <= start < end <= p['end']):
                    raise ValueError('Reviewed citation coordinates outside source passage')
                actual = p['text'][start - p['start']:end - p['start']]
                if ((checked['anchor_status'] == 'exact' and actual != cite['quote'])
                        or ''.join(actual.split()) != ''.join(cite['quote'].split())):
                    raise ValueError('Reviewed citation coordinates differ from source text')
                pages = (p['physical_pdf_page_start'] + p['text'][:start - p['start']].count('\f'),
                         p['physical_pdf_page_start'] + p['text'][:end - p['start'] - 1].count('\f'))
                declared = tuple(interval.get(k, checked.get(k)) for k in
                                 ('physical_pdf_page_start', 'physical_pdf_page_end'))
                if any(type(x) is not int for x in declared) or declared != pages:
                    raise ValueError('Reviewed citation page coordinates differ')


def validate_control_citations(adjudicated, batch, dataset, catalog):
    """Reused controls have older passage IDs; verify their exact original spans."""
    import hashlib
    import subprocess

    packet = {r['review_id']: r for r in json.loads((batch / 'packet.json').read_text())['rows']}
    sources = {s['document_id']: s for s in dataset['sources']}
    snapshot = (catalog.parents[1] / 'snapshots' / dataset['snapshot_id'] / 'inputs').resolve()
    originals = {}
    for row in adjudicated['controls']:
        source_row = packet[row['review_id']]
        provided = {}
        for pid, p in source_row['cited_passages'].items():
            if pid not in source_row['provided_passage_ids']:
                continue
            source = sources[p['document_id']]
            path = (snapshot / source['source_path']).resolve()
            if not path.is_relative_to(snapshot) or sha256(path) != source['source_sha256']:
                raise ValueError('Control source changed or escapes snapshot')
            if path not in originals:
                raw = subprocess.run(['pdftotext', '-raw', str(path), '-'], check=True,
                                     capture_output=True, timeout=60).stdout
                originals[path] = (hashlib.sha256(raw).hexdigest(), raw.decode())
            extraction, text = originals[path]
            if (p['source_sha256'] != source['source_sha256'] or p['extraction_sha256'] != extraction
                    or type(p['start']) is not int or type(p['end']) is not int
                    or not 0 <= p['start'] < p['end'] <= len(text)
                    or text[p['start']:p['end']] != p['text'] or p['id'] != pid):
                raise ValueError('Control passage differs from exact original span')
            provided[pid] = {**p, 'physical_pdf_page_start': text[:p['start']].count('\f') + 1}
        validate_citations_against_response(row, source_row['response'], provided)
        validate_strict_sensitivity(row)


def validate_batch_identity_and_controls(adjudicated, batch, primary):
    """Reconcile every review/control with the separately pinned preparation key."""
    name = 'coordinator-key.json'
    if name not in adjudicated['expected_inputs']:
        raise ValueError('Adjudication must pin coordinator key')
    keys = json.loads((batch / name).read_text())
    if 'packet.json' not in adjudicated['expected_inputs']:
        raise ValueError('Adjudication must pin review packet')
    packet = json.loads((batch / 'packet.json').read_text())['rows']
    sources = {r['review_id']: r for r in packet}
    if len(sources) != len(packet) or set(sources) != set(keys):
        raise ValueError('Review packet and coordinator identities differ')
    observed, controls = adjudicated['observed_outputs'], adjudicated['controls']
    rows = observed + controls
    ids = [r['review_id'] for r in rows]
    if len(ids) != len(set(ids)) or set(ids) != set(keys):
        raise ValueError('Duplicate or missing adjudicated review identity')
    for kind, selected in (('observed', observed), ('control', controls)):
        for row in selected:
            key = keys[row['review_id']]
            if (key['kind'] != kind
                    or json.dumps(row['provenance'], sort_keys=True) != json.dumps(key, sort_keys=True)):
                raise ValueError('Adjudicated provenance differs from coordinator key')
            if kind == 'observed' and any(type(value) is not int or value not in range(3)
                                         for value in (key['rep'], row['provenance']['rep'])):
                raise ValueError('Observed repetition must be integer 0, 1 or 2')
            validate_claim_coverage(row, len(sources[row['review_id']]['required_claims']))
    if len(controls) != 5:
        raise ValueError('Expected five prepared controls per E0 batch')
    expected_checks = []
    for row in controls:
        key = row['provenance']
        if (type(key['expect_primary']) is not bool or type(key['expect_material_error']) is not bool
                or any(row[k] is not None and type(row[k]) is not bool for k in
                       ('conclusion_correct', 'material_error', 'all_material_claims_supported'))
                or row['overall_supported_correct'] is not primary(row)):
            raise ValueError('Invalid control judgment or expectation')
        validate_citation_semantics(row)
        expected_checks.append({'review_id': row['review_id'], 'fault': key['fault'],
            'pass': row['overall_supported_correct'] is key['expect_primary']
                    and row['material_error'] is key['expect_material_error']
                    and (not key.get('expect_unsupported') or row['all_material_claims_supported'] is False)})
    checks = adjudicated['control_checks']
    if (len(checks) != len(expected_checks)
            or any(type(c.get('pass')) is not bool for c in checks)
            or sorted(checks, key=lambda c: c['review_id']) != sorted(expected_checks, key=lambda c: c['review_id'])
            or not all(c['pass'] for c in checks)):
        raise ValueError('Control checks differ from prepared identities and judgments')


def validate_strict_sensitivity(row):
    statuses = [c["strict_resolver_anchor_status"] for c in row["citations"]]
    if any(s not in {"exact", "whitespace_only", "invalid", "ambiguous"} for s in statuses):
        raise ValueError("Unknown strict anchor status")
    expected = row["overall_supported_correct"] is True and all(
        s in {"exact", "whitespace_only"} for s in statuses)
    if row["strict_resolver_sensitivity_primary"] is not expected:
        raise ValueError("Strict resolver sensitivity inconsistent")


def validate_observed_identity(raw, provenance, source):
    rep = provenance["rep"]
    if type(rep) is not int or rep not in range(3):
        raise ValueError("Invalid observed repetition")
    expected = {"case_id": provenance["case_id"], "config_id": provenance["config_id"],
                "repetition": rep, "seed": 418 + rep}
    if any(type(raw.get(k)) is not type(v) or raw.get(k) != v for k, v in expected.items()):
        raise ValueError("Observed raw identity differs from review key")
    if provenance["answerability"] != source["answerability"]:
        raise ValueError("Observed answerability differs from packet")
