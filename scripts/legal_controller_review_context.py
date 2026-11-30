"""Read physical C failures without relaxing the generation runner's resume guard."""

from legal_experiment_core import digest
from run_legal_additional_generation import context_mismatch, inspect_generation_row


def inspect_technical(row, expected_tokens, options):
    body, citations, problems = inspect_generation_row(row)
    if context_mismatch(row.get('raw_response'), expected_tokens, options):
        problems.append('prompt_token_preflight_mismatch')
    raw = row.get('raw_response')
    complete = bool(isinstance(raw, dict) and raw.get('done') is True and raw.get('done_reason') == 'stop')
    if (row.get('status') not in ('ok', 'failed')
            or row.get('complete_generation') is not complete
            or row.get('technical_complete') is not (not problems)
            or row.get('technical_problems') != problems):
        raise ValueError('Reviewed technical outcome differs from raw service evidence')
    return body, citations, problems


def validate_generator(row, generator):
    raw = row.get('raw_response')
    if (row.get('generator_id') != generator
            or (isinstance(raw, dict) and 'model' in raw and raw['model'] != generator)):
        raise ValueError('Reviewed response generator identity differs')


def validate_for_review(row, job, run_hash, options, generator):
    expected = {k: job[k] for k in ('case_id', 'config_id', 'repetition', 'seed', 'bundle_hash',
                                    'prompt_sha256', 'expected_prompt_tokens', 'action_depth', 'role')}
    expected['run_hash'] = run_hash
    if any(digest(row.get(k)) != digest(v) for k, v in expected.items()):
        raise ValueError('Reviewed response belongs to another job, action or role')
    validate_generator(row, generator)
    return inspect_technical(row, job['expected_prompt_tokens'], options)
