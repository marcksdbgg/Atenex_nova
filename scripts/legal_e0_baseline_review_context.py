"""Bind typed baseline bundle passages to the frozen flat review source catalog."""


def provided_passages(envelope, dataset):
    catalog = {p['id']: p for p in dataset['passages']}
    if len(catalog) != len(dataset['passages']):
        raise ValueError('Duplicate catalog passage')
    result = {}
    for p in envelope['bundle']['passages']:
        source = catalog.get(p['id'])
        if (source is None or p['id'] in result
                or any(type(p[k]) is not int for k in ('start', 'end', 'page_start', 'page_end'))
                or any(source[k] != p[k] for k in ('id', 'start', 'end', 'text'))
                or source['source_sha256'] != p['version']['source_sha256']
                or source['extraction_sha256'] != p['extraction_id']
                or source['physical_pdf_page_start'] != p['page_start']
                or source['physical_pdf_page_end'] != p['page_end']):
            raise ValueError('Provided passages differ from frozen catalog')
        result[p['id']] = source
    return result


def semantic_review(batch, letter, expected_inputs):
    """Require the packet commitment written by the semantic reviewer itself."""
    import json

    from prepare_legal_corpus import sha256

    name = f'reviewer-{letter}/annotations.json'
    path = batch / name
    body = json.loads(path.read_text())
    if (expected_inputs.get(name) != sha256(path)
            or body.get('packet_sha256') != sha256(batch / 'packet.json')):
        raise ValueError('Semantic reviewer packet commitment missing or obsolete')
    return body


def review_packet(adjudicated, batch):
    """Bind the consumer's packet to coordinator decisions and reviewer receipts."""
    import json

    from legal_experiment_core import digest
    from prepare_legal_corpus import sha256

    decisions = json.loads((batch / 'coordinator-decisions-v1.json').read_text())
    if digest(decisions.get('expected_inputs')) != digest(adjudicated['expected_inputs']):
        raise ValueError('Decision and adjudication input pins differ')
    for letter in ('a', 'b'):
        semantic_review(batch, letter, adjudicated['expected_inputs'])
        review_name = f'reviewer-{letter}/annotations.json'
        audit_name = f'coordinator-audit-{letter}-v1.json'
        coordinate_name = decisions['coordinate_audits'][letter]
        for name in (review_name, audit_name, coordinate_name):
            if name not in adjudicated['expected_inputs']:
                raise ValueError('Missing pinned reviewer or coordinate audit')
        for name in (audit_name, coordinate_name):
            audit = json.loads((batch / name).read_text())
            if (audit['errors'] or audit['packet_sha256'] != sha256(batch / 'packet.json')
                    or audit['review_sha256'] != sha256(batch / review_name)):
                raise ValueError('Reviewer audit refers to a different packet or annotations')
    return {r['review_id']: r for r in json.loads((batch / 'packet.json').read_text())['rows']}


def bind_reviewed_response(review, raw, packet_row, envelope, provided, *, unobserved=False):
    """Free prose and insufficiency need the same binding as canonical citations."""
    import json

    from legal_experiment_core import digest
    from run_legal_additional_generation import inspect_generation_row

    body = inspect_generation_row(raw)[0]
    service = raw.get('raw_response')
    if unobserved and (service is not None or body is not None
            or packet_row.get('response_observation_state') != 'unobserved_intent'):
        raise ValueError('Unobserved binding requires absent content and explicit packet state')
    raw_text = None if unobserved else service.get('response') if isinstance(service, dict) else json.dumps(service)
    if (digest(packet_row['response']) != digest(body)
            or packet_row['raw_response_text'] != raw_text
            or packet_row['provided_context'] != envelope['evidence_rendered']
            or packet_row['provided_passage_ids'] != list(provided)
            or digest(packet_row['provided_passages']) != digest(provided)
            or packet_row['question'] != envelope['query']['question']
            or packet_row['answerability'] != review['provenance']['answerability']):
        raise ValueError('Observed response or context differs from reviewed packet')
