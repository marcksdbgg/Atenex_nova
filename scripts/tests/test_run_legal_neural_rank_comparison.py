"""Weight-free contract/adversarial tests; fixtures are not pilot outcomes."""

import math
import sys
from pathlib import Path
from typing import ClassVar

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_legal_neural_rank_comparison as m


def seal(root):
    m.write(root / 'freeze.json', {'files': {p.relative_to(root).as_posix(): m.sha256(p)
            for p in sorted(root.rglob('*')) if p.is_file() and p != root / 'freeze.json'}})
    return m.sha256(root / 'freeze.json')


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    r = tmp_path / 'research'
    monkeypatch.setattr(m, 'TOTAL_CASES', 3)
    monkeypatch.setattr(m, 'SELECTED_CASES', 2)
    monkeypatch.setattr(m, 'versions', lambda: {'synthetic_runtime': '1'})
    source = r / 'experiments/pilot240-hybrid-retrieval-v1'
    cases = [{'id': name, 'question': 'Pregunta ' + name} for name in ('train', 'tune', 'teacher')]
    passages = []
    for i, text in enumerate(('Norma A.', 'Norma B.')):
        p = {'document_id': 'D', 'source_sha256': 'a' * 64, 'extraction_sha256': 'b' * 64,
             'version_id': 'a' * 64, 'start': i * 20, 'end': i * 20 + len(text),
             'text': text, 'page_start': 1, 'page_end': 1}
        passages.append({'id': 'p-' + m.digest(p)[:20], **p})
    data = {'schema_version': 1, 'snapshot_id': 'source-only', 'generation_id': 'generation',
            'cases': cases, 'passages': passages, 'query_inputs': m.QUERY_INPUTS}
    data['dataset_version'] = 'e0-candidates-' + m.digest(data)
    m.write(source / 'dataset.json', data)
    manifest = {'dataset_sha256': m.sha256(source / 'dataset.json'), 'questions': 3,
                'passages': 2, 'arms': m.BASE_ARMS, 'limit': 100, 'rrf_k': 60,
                'truncate': False, 'ties': 'original flat source/offset order', 'code': {}}
    m.write(source / 'manifest.json', manifest)
    for arm in m.BASE_ARMS:
        for q in cases:
            m.write(source / 'rankings' / arm / (q['id'] + '.json'), {
                'case_id': q['id'], 'config_id': arm, 'run_hash': m.digest(manifest),
                'ranking': [{'passage_id': p['id'], 'score': 1., 'bm25': 2., 'dense': .5}
                            for p in passages]})
    m.write(source / 'completion.json', {'status': 'Verified', 'run_hash': m.digest(manifest),
            'rankings': 9, 'files': {p.relative_to(source).as_posix(): m.sha256(p)
             for p in source.rglob('*') if p.is_file()}})
    monkeypatch.setattr(m, 'SOURCE_PIN', seal(source))
    split = r / 'experiments/pilot240-development-split-v1'
    m.write(split / 'split.json', {'assignments': {'train': 'train', 'tune': 'tuning_validation',
                                                 'teacher': 'teacher_validation'}})
    monkeypatch.setattr(m, 'SPLIT_PIN', seal(split))
    checkpoint = r / 'experiments/dev28-v1/laya-checkpoint'
    m.write(checkpoint / 'tokenizer/tokenizer_config.json', {'tokenizer_class': 'PreTrainedTokenizerFast'})
    m.write(checkpoint / 'tokenizer/tokenizer.json', {})
    m.write(checkpoint / 'encoder/config.json', {})
    m.write(checkpoint / 'rl_agent_config.json', {})
    (checkpoint / 'model.safetensors').write_text('synthetic weights never loaded')
    core = r / 'experiments/pilot240-laya-controller-preparation-v1'
    for name in ('__init__.py', 'common.py', 'train.py', 'agent.py'):
        path = core / 'code/laya-package/laya' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('# Synthetic code; not imported\n')
    m.write(core / 'inputs/laya-design/checkpoint-inspection.json', {
        'files': [{'relative_path': p.relative_to(checkpoint).as_posix(), 'sha256': m.sha256(p)}
                  for p in checkpoint.rglob('*') if p.is_file()],
        'identity_from_diagnostic_script': {'model': 'synthetic', 'revision': 'fixture'}})
    monkeypatch.setattr(m, 'CORE_PIN', seal(core))
    protocol = r / 'experiments' / m.PROTOCOL_DIRECTORY
    m.write(protocol / 'manifest.json', {'training_seeds': list(m.SEEDS),
        'checkpoint_epochs': list(m.EPOCHS), 'selected_primary_endpoint': 8,
        'checkpoint_selection_by_tune_results': False, 'epochs': 8,
        'laya_instruction': m.INSTRUCTION, 'bge_max_tokens': 1024,
        'laya_max_tokens': 2048, 'laya_head_max_tokens': 512,
        'input_fields': ['question', 'passage'], 'laya_core_freeze_sha256': m.CORE_PIN, 'code': {},
        'supervision_digest': 'synthetic-known-train', 'supervision_freeze_sha256': 'synthetic-supervision'})
    monkeypatch.setattr(m, 'PROTOCOL_PIN', seal(protocol))
    return r


def training(r, arm='BGE', seed=418):
    root = r / (arm + '-run')
    index = []
    for epoch in m.EPOCHS:
        path = root / f'checkpoint-epoch-{epoch:02d}'
        path.mkdir(parents=True)
        (path / 'model.safetensors').write_text('synthetic fitted checkpoint')
        for name in (('config.json', 'tokenizer.json', 'tokenizer_config.json') if arm == 'BGE'
                     else ('rl_agent_config.json', 'encoder/config.json', 'tokenizer/tokenizer.json',
                           'tokenizer/tokenizer_config.json')):
            m.write(path / name, {})
        index.append({'epoch': epoch, 'path': str(path.resolve()),
                      'freeze_sha256': seal(path), 'actual_updates': epoch})
    m.write(root / 'checkpoint-index.json', index)
    m.write(root / 'manifest.json', {'arm': arm, 'seed': seed,
        'protocol_freeze_sha256': m.PROTOCOL_PIN, 'selected_endpoint_epoch': 8,
        'epochs': 8, 'examples': 2, 'grad_accum': 16,
        'checkpoint_epochs': list(m.EPOCHS), 'supervision_digest': 'synthetic-known-train',
        'supervision_freeze_sha256': 'synthetic-supervision'})
    m.write(root / 'results.json', {'status': 'Verified', 'arm': arm, 'seed': seed,
        'epochs': 8, 'completed_optimizer_steps': 8, 'snapshots': index, 'examples': 2,
        'total_example_accesses': 16, 'forward_backward_calls': 16,
        'optimizer_step_opportunities': 8, 'amp_skips': 0,
        'label_access_counts': {'train-example-0': 8, 'train-example-1': 8}})
    return root, seal(root)


class FakeTokenizer:
    def __init__(self, binding):
        self.binding = binding

    def encode(self, question, passage):
        assert question.startswith('Pregunta ') and passage.startswith('Norma ')
        return {'synthetic_ids': [1, 2]}, 2


class FakeRuntime(FakeTokenizer):
    calls: ClassVar[list] = []
    closed = False

    def __init__(self, binding, output):
        super().__init__(binding)

    def score(self, question, passages):
        self.calls.append((question, passages))
        raw = [.5] if self.binding['config']['arm'] == 'BGE-FT' else [0., 0.]
        return {'scores': [.5] * len(passages), 'raw_logits': [raw] * len(passages),
                'input_lengths': [2] * len(passages), 'compute_seconds': .01, 'truncated_candidates': 0}

    def usage(self):
        return {'device': 'synthetic-no-weights', 'peak_cuda_allocated_bytes': 0,
                'peak_cuda_reserved_bytes': 0, 'peak_process_rss_bytes': 0, 'model_load_seconds': 0.}

    def close(self):
        type(self).closed = True


def prepared(r, tmp_path):
    out = tmp_path / 'preparation'
    pin = m.prepare(r, out, arm='LAYA-ZS', tokenizer_factory=FakeTokenizer)
    return out, pin


def test_source_only_selection_identical_pool_and_stable_ties(fixture):
    config = m.model_config('LAYA-ZS', None, None, 1)
    data, pools, binding = m.load_inputs(fixture, config)
    assert [q['id'] for q in data['cases']] == ['train', 'tune']
    assert set(pools) == {'train', 'tune'}
    assert pools['train']['candidates'] == pools['tune']['candidates']
    assert binding['config']['instruction'] == m.INSTRUCTION
    assert binding['config']['options'] == m.OPTIONS
    assert all(set(q) == {'id', 'question'} for q in data['cases'])


@pytest.mark.parametrize('arm', ['BGE-FT', 'LAYA-FT'])
def test_authenticates_fixed_epoch_and_both_architectures(fixture, arm):
    root, pin = training(fixture, arm.split('-')[0])
    for epoch in m.EPOCHS:
        cfg = m.model_config(arm, 418, epoch, 1)
        b = m.authenticate(fixture, cfg, root, pin)
        assert b['checkpoint'].endswith(f'checkpoint-epoch-{epoch:02d}')
        assert cfg['primary_endpoint'] == (epoch == 8)
    with pytest.raises(ValueError, match='Completed run'):
        m.authenticate(fixture, m.model_config(arm, 419, 8, 1), root, pin)


@pytest.mark.parametrize('args', [('BGE-FT', 418, 3, 1), ('BGE-FT', True, 8, 1),
    ('LAYA-ZS', 418, None, 1), ('LAYA-ZS', None, 8, 1), ('LAYA-FT', 418, 8, True)])
def test_no_best_seed_arbitrary_epoch_or_ambiguous_profiles(args):
    with pytest.raises(ValueError):
        m.model_config(*args)


@pytest.mark.parametrize('missing', ['dataset.json', 'rankings/E0-HYBRID/train.json', 'completion.json'])
def test_missing_frozen_members_rejected_before_tokenizer(fixture, monkeypatch, tmp_path, missing):
    source = fixture / 'experiments/pilot240-hybrid-retrieval-v1'
    freeze = m.read(source / 'freeze.json')
    del freeze['files'][missing]
    m.write(source / 'freeze.json', freeze)
    monkeypatch.setattr(m, 'SOURCE_PIN', m.sha256(source / 'freeze.json'))
    called = []
    with pytest.raises(ValueError):
        m.prepare(fixture, tmp_path / 'out', arm='LAYA-ZS', tokenizer_factory=lambda b: called.append(b))
    assert called == [] and not (tmp_path / 'out').exists()


def test_resealed_extra_reference_fields_rejected(fixture, monkeypatch):
    root = fixture / 'experiments/pilot240-hybrid-retrieval-v1'
    data = m.read(root / 'dataset.json')
    data['cases'][0]['reference_answer'] = 'forbidden model input'
    data['dataset_version'] = 'e0-candidates-' + m.digest({k: v for k, v in data.items() if k != 'dataset_version'})
    m.write(root / 'dataset.json', data)
    monkeypatch.setattr(m, 'SOURCE_PIN', seal(root))
    with pytest.raises(ValueError, match='Only question'):
        m.load_source(fixture)


def test_duplicate_pool_and_wrong_ties_rejected(fixture, monkeypatch):
    root = fixture / 'experiments/pilot240-hybrid-retrieval-v1'
    path = root / 'rankings/E0-HYBRID/train.json'
    original = m.read(path)
    for rank in ([original['ranking'][0]] * 2, list(reversed(original['ranking']))):
        m.write(path, {**original, 'ranking': rank})
        done = m.read(root / 'completion.json')
        done['files'][path.relative_to(root).as_posix()] = m.sha256(path)
        m.write(root / 'completion.json', done)
        monkeypatch.setattr(m, 'SOURCE_PIN', seal(root))
        with pytest.raises(ValueError, match='RRF pool'):
            m.load_source(fixture)


def test_teacher_never_becomes_unknown_or_implicit_train(fixture, monkeypatch):
    split = fixture / 'experiments/pilot240-development-split-v1'
    m.write(split / 'split.json', {'assignments': {'train': 'train', 'tune': 'tuning_validation',
                                                 'teacher': 'held_out'}})
    monkeypatch.setattr(m, 'SPLIT_PIN', seal(split))
    with pytest.raises(ValueError, match='Split'):
        m.load_inputs(fixture, m.model_config('LAYA-ZS', None, None, 1))


def test_checkpoint_must_be_in_run_freeze_not_only_nested_freeze(fixture):
    root, _pin = training(fixture)
    frozen = m.read(root / 'freeze.json')
    del frozen['files']['checkpoint-epoch-08/model.safetensors']
    m.write(root / 'freeze.json', frozen)
    with pytest.raises(ValueError, match='outside authenticated'):
        m.authenticate(fixture, m.model_config('BGE-FT', 418, 8, 1), root, m.sha256(root / 'freeze.json'))


def test_token_count_over_limit_and_marker_corruption_are_explicit():
    obj = object.__new__(m.TokenizerRuntime)
    obj.config = m.model_config('BGE-FT', 418, 8, 1)
    obj.tokenizer = lambda *args, **kwargs: {'input_ids': list(range(1025))}
    with pytest.raises(ValueError, match='exceeds cap'):
        obj.encode('q', 'p')
    obj.config = m.model_config('LAYA-ZS', None, None, 1)
    obj.tokenizer = type('Tok', (), {'mask_token': '[MASK]'})()
    obj.common = type('Common', (), {'build_sequence': staticmethod(lambda *a, **k:
        ([1, 2], [1], {'options_distinct': 1}, {'truncated': False, 'state_tokens_dropped': 0}))})()
    with pytest.raises(ValueError, match='corruption'):
        obj.encode('q', 'p')
    with pytest.raises(ValueError, match='reserved mask'):
        obj.encode('q', '[MASK]')


def test_full_fake_run_scores_each_candidate_once_and_loads_for_packing(fixture, tmp_path):
    preparation, pin = prepared(fixture, tmp_path)
    FakeRuntime.calls, FakeRuntime.closed = [], False
    run = tmp_path / 'run'
    result_pin = m.run(preparation, pin, run, runtime_factory=FakeRuntime)
    data, ranks = m.load_ranked(run, result_pin)
    assert len(FakeRuntime.calls) == 4 and FakeRuntime.closed
    assert all(len(ps) == 1 for _, ps in FakeRuntime.calls)
    assert set(ranks) == {'train', 'tune'}
    assert [x['passage_id'] for x in ranks['train']] == [p['id'] for p in data['passages']]
    assert m.read(run / 'completion.json')['pairs_scored'] == 4
    with pytest.raises(FileExistsError):
        m.run(preparation, pin, run, runtime_factory=FakeRuntime)
    assert len(FakeRuntime.calls) == 4


def test_failed_batch_retained_and_not_resumed(fixture, tmp_path):
    preparation, pin = prepared(fixture, tmp_path)
    class Fails(FakeRuntime):
        def score(self, question, passages):
            result = super().score(question, passages)
            result['truncated_candidates'] = 1
            return result
    out = tmp_path / 'failed'
    with pytest.raises(ValueError, match='Malformed'):
        m.run(preparation, pin, out, runtime_factory=Fails)
    assert m.read(out / 'batches/train/000.json')['truncated_candidates'] == 1
    assert (out / 'attempts.jsonl').exists() and (out / 'failure.json').exists()
    assert not (out / 'completion.json').exists() and not (out / 'freeze.json').exists()
    with pytest.raises(FileExistsError):
        m.run(preparation, pin, out, runtime_factory=Fails)


@pytest.mark.parametrize('change', ['config', 'pool', 'preflight'])
def test_resealed_preparation_mutations_fail_without_model(fixture, tmp_path, change):
    preparation, _pin = prepared(fixture, tmp_path)
    if change == 'config':
        body = m.read(preparation / 'preparation.json')
        body['config']['instruction'] = 'use labels'
        m.write(preparation / 'preparation.json', body)
    elif change == 'pool':
        body = m.read(preparation / 'pools/train.json')
        body['candidates'].reverse()
        m.write(preparation / 'pools/train.json', body)
    else:
        body = m.read(preparation / 'tokenizer-preflight.json')
        body['rows'][0]['input_lengths'][0] = 3
        m.write(preparation / 'tokenizer-preflight.json', body)
    new_pin = seal(preparation)
    FakeRuntime.calls = []
    with pytest.raises(ValueError):
        m.run(preparation, new_pin, tmp_path / 'rejected', runtime_factory=FakeRuntime)
    assert FakeRuntime.calls == []


@pytest.mark.parametrize('value', [math.nan, math.inf, True])
def test_nonfinite_or_boolean_scores_rejected(value):
    row = {'scores': [value], 'raw_logits': [[0., 0.]], 'input_lengths': [2],
           'compute_seconds': 0., 'truncated_candidates': 0}
    with pytest.raises(ValueError):
        m.validate_batch(row, 1, 2048)


def test_base_weight_mutation_fails_before_runtime(fixture, tmp_path):
    (fixture / 'experiments/dev28-v1/laya-checkpoint/model.safetensors').write_text('tampered')
    with pytest.raises(ValueError, match='Base checkpoint bytes'):
        prepared(fixture, tmp_path)


def test_protocol_instruction_resealed_still_rejected(fixture, monkeypatch):
    root = fixture / 'experiments' / m.PROTOCOL_DIRECTORY
    value = m.read(root / 'manifest.json')
    value['laya_instruction'] = 'binary task with different options'
    m.write(root / 'manifest.json', value)
    monkeypatch.setattr(m, 'PROTOCOL_PIN', seal(root))
    with pytest.raises(ValueError, match='Training protocol'):
        m.authenticate(fixture, m.model_config('LAYA-ZS', None, None, 1))


@pytest.mark.parametrize('arm', ['BGE-FT', 'LAYA-FT'])
def test_fitted_profile_fake_inference_and_packing_adapter(fixture, tmp_path, arm):
    fitted, fitted_pin = training(fixture, arm.split('-')[0])
    prep = tmp_path / 'ft-preparation'
    pin = m.prepare(fixture, prep, arm=arm, seed=418, epoch=8, batch_size=4,
                    training_run=fitted, training_pin=fitted_pin, tokenizer_factory=FakeTokenizer)
    out = tmp_path / 'ft-run'
    rank_pin = m.run(prep, pin, out, runtime_factory=FakeRuntime)
    data, ranks = m.load_ranked(out, rank_pin)
    assert len(data['cases']) == len(ranks) == 2
    assert m.read(prep / 'preparation.json')['config']['primary_endpoint'] is True
    assert m.read(out / 'completion.json')['forward_tokens'] == 8


@pytest.mark.parametrize('attack', ['ranking_score', 'missing_batch_membership', 'float_count'])
def test_resealed_output_attacks_detected_from_valid_baseline(fixture, tmp_path, attack):
    prep, pin = prepared(fixture, tmp_path)
    out = tmp_path / 'valid-then-mutated'
    rank_pin = m.run(prep, pin, out, runtime_factory=FakeRuntime)
    assert len(m.load_ranked(out, rank_pin)[1]) == 2
    if attack == 'ranking_score':
        path = out / 'rankings/LAYA-ZS/train.json'
        row = m.read(path)
        row['ranking'][0]['score'] = .9
        m.write(path, row)
        pin = seal(out)
    elif attack == 'float_count':
        row = m.read(out / 'completion.json')
        row['pairs_scored'] = 4.0
        m.write(out / 'completion.json', row)
        pin = seal(out)
    else:
        value = m.read(out / 'freeze.json')
        del value['files']['batches/train/000.json']
        m.write(out / 'freeze.json', value)
        pin = m.sha256(out / 'freeze.json')
    with pytest.raises(ValueError):
        m.load_ranked(out, pin)


def test_canonical_raw_logit_score_and_no_descriptive_rounding():
    row = {'scores': [.5], 'raw_logits': [[0., 0.]]}
    m.validate_score_semantics(row, 'LAYA-FT')
    row['raw_logits'] = [[0., .49]]
    row['scores'] = [.6]
    with pytest.raises(ValueError, match='canonical native'):
        m.validate_score_semantics(row, 'LAYA-FT')
    with pytest.raises(ValueError, match='dimension'):
        m.validate_score_semantics({'scores': [.5], 'raw_logits': [[.5, .5]]}, 'BGE-FT')


@pytest.mark.parametrize('name', ['manifest.json', 'results.json', 'checkpoint-index.json',
                                'checkpoint-epoch-08/freeze.json'])
def test_unlisted_training_metadata_rejected_before_read(fixture, monkeypatch, name):
    root, pin = training(fixture)
    cfg = m.model_config('BGE-FT', 418, 8, 1)
    assert m.authenticate(fixture, cfg, root, pin)['checkpoint'].endswith('checkpoint-epoch-08')
    freeze = m.read(root / 'freeze.json')
    del freeze['files'][name]
    m.write(root / 'freeze.json', freeze)
    reads = []
    original = m.read
    def record(path):
        reads.append(Path(path).resolve())
        return original(path)
    monkeypatch.setattr(m, 'read', record)
    with pytest.raises(ValueError, match='membership'):
        m.authenticate(fixture, cfg, root, m.sha256(root / 'freeze.json'))
    assert (root / name).resolve() not in reads


@pytest.mark.parametrize('target', ['protocol', 'core', 'checkpoint_config'])
def test_unlisted_config_or_executable_code_cannot_reach_tokenizer(fixture, monkeypatch, tmp_path, target):
    cfg = m.model_config('BGE-FT', 418, 8, 1)
    run, pin = training(fixture)
    assert m.authenticate(fixture, cfg, run, pin)['checkpoint_files']
    if target == 'protocol':
        root, name, constant = fixture / 'experiments' / m.PROTOCOL_DIRECTORY, 'manifest.json', 'PROTOCOL_PIN'
    elif target == 'core':
        root = fixture / 'experiments/pilot240-laya-controller-preparation-v1'
        name, constant = 'code/laya-package/laya/common.py', 'CORE_PIN'
    else:
        root, name, constant = run / 'checkpoint-epoch-08', 'config.json', None
    freeze = m.read(root / 'freeze.json')
    del freeze['files'][name]
    m.write(root / 'freeze.json', freeze)
    if constant:
        monkeypatch.setattr(m, constant, m.sha256(root / 'freeze.json'))
        if target == 'core':
            protocol = fixture / 'experiments' / m.PROTOCOL_DIRECTORY
            body = m.read(protocol / 'manifest.json')
            body['laya_core_freeze_sha256'] = m.CORE_PIN
            m.write(protocol / 'manifest.json', body)
            monkeypatch.setattr(m, 'PROTOCOL_PIN', seal(protocol))
            body = m.read(run / 'manifest.json')
            body['protocol_freeze_sha256'] = m.PROTOCOL_PIN
            m.write(run / 'manifest.json', body)
            pin = seal(run)
    else:
        index = m.read(run / 'checkpoint-index.json')
        index[-1]['freeze_sha256'] = m.sha256(root / 'freeze.json')
        m.write(run / 'checkpoint-index.json', index)
        result = m.read(run / 'results.json')
        result['snapshots'] = index
        m.write(run / 'results.json', result)
        pin = seal(run)
    called = []
    with pytest.raises(ValueError, match='membership|unpinned extra'):
        m.prepare(fixture, tmp_path / 'rejected', arm='BGE-FT', seed=418, epoch=8,
                  training_run=run, training_pin=pin, tokenizer_factory=lambda b: called.append(b))
    assert called == [] and not (tmp_path / 'rejected').exists()


@pytest.mark.parametrize('target', ['manifest_count', 'duplicate_attempt', 'missing_attempt'])
def test_resealed_counts_and_attempts_cannot_claim_once_only(fixture, tmp_path, target):
    prep, pin = prepared(fixture, tmp_path)
    out = tmp_path / 'run'
    rank_pin = m.run(prep, pin, out, runtime_factory=FakeRuntime)
    assert len(m.load_ranked(out, rank_pin)[1]) == 2
    if target == 'manifest_count':
        body = m.read(out / 'manifest.json')
        body['pairs'] = 4.0
        m.write(out / 'manifest.json', body)
    else:
        path = out / 'attempts.jsonl'
        lines = path.read_text().splitlines()
        lines = lines + [lines[0]] if target == 'duplicate_attempt' else lines[1:]
        path.write_text('\n'.join(lines) + '\n')
    with pytest.raises(ValueError):
        m.load_ranked(out, seal(out))


@pytest.mark.parametrize('target', ['overcap', 'bool_length', 'wrong_pool', 'duplicated_query'])
def test_resealed_preflight_shape_rejects_before_model_even_with_new_digest(fixture, tmp_path, target):
    prep, _pin = prepared(fixture, tmp_path)
    body = m.read(prep / 'tokenizer-preflight.json')
    if target == 'overcap':
        body['rows'][0]['input_lengths'][0] = 2049
    elif target == 'bool_length':
        body['rows'][0]['input_lengths'][0] = True
    elif target == 'wrong_pool':
        body['rows'][0]['candidate_pool_hash'] = 'another-pool'
    else:
        body['rows'][1] = body['rows'][0]
    m.write(prep / 'tokenizer-preflight.json', body)
    header = m.read(prep / 'preparation.json')
    header['tokenizer_preflight_digest'] = m.digest(body)
    m.write(prep / 'preparation.json', header)
    called = []
    with pytest.raises(ValueError, match='Tokenizer preflight'):
        m.run(prep, seal(prep), tmp_path / 'run', runtime_factory=lambda *args: called.append(args))
    assert called == [] and not (tmp_path / 'run').exists()


@pytest.mark.parametrize('initial,bad,raw', [(0., -1e-8, [1000., -1000.]),
                                           (1., 1.+1e-8, [-1000., 1000.])])
def test_resealed_impossible_probability_rejected_despite_replay_tolerance(
        fixture, tmp_path, initial, bad, raw):
    class Saturated(FakeRuntime):
        def score(self, question, passages):
            return {'scores': [initial]*len(passages), 'raw_logits': [raw]*len(passages),
                    'input_lengths': [2]*len(passages), 'compute_seconds': .01,
                    'truncated_candidates': 0}
    prep, prep_pin = prepared(fixture, tmp_path)
    out = tmp_path/'saturated-run'
    rank_pin = m.run(prep, prep_pin, out, runtime_factory=Saturated)
    _, ranks = m.load_ranked(out, rank_pin)
    before = [x['passage_id'] for x in ranks['train']]
    batch_file = out/'batches/train/000.json'
    body = m.read(batch_file)
    body['scores'][0] = bad
    m.write(batch_file, body)
    rank_file = out/'rankings/LAYA-ZS/train.json'
    row = m.read(rank_file)
    for item in row['ranking']:
        if item['passage_id'] == before[0]:
            item['score'] = bad
    positions = {pid: i for i, pid in enumerate(before)}
    row['ranking'].sort(key=lambda x: (-x['score'], positions[x['passage_id']]))
    m.write(rank_file, row)
    with pytest.raises(ValueError, match='outside unit interval'):
        m.load_ranked(out, seal(out))


@pytest.mark.parametrize('attack', ['manifest_examples', 'total_accesses', 'forward_calls',
    'opportunities', 'negative_skips', 'too_many_updates', 'missing_access', 'accumulation',
    'decreasing_updates', 'last_not_final', 'bool_count'])
def test_resealed_training_accounting_contradictions_fail(fixture, attack):
    root, pin = training(fixture)
    cfg = m.model_config('BGE-FT', 418, 8, 1)
    m.authenticate(fixture, cfg, root, pin)
    manifest, results, index = (m.read(root/n) for n in
                                ('manifest.json', 'results.json', 'checkpoint-index.json'))
    if attack == 'manifest_examples':
        manifest['examples'] = 3
    elif attack == 'total_accesses':
        results['total_example_accesses'] = 1
    elif attack == 'forward_calls':
        results['forward_backward_calls'] = 2
    elif attack == 'opportunities':
        results['optimizer_step_opportunities'] = 1
    elif attack == 'negative_skips':
        results['amp_skips'] = -1
    elif attack == 'too_many_updates':
        results['completed_optimizer_steps'] = 9
    elif attack == 'missing_access':
        results['label_access_counts']['train-example-0'] = 7
    elif attack == 'accumulation':
        manifest['grad_accum'] = 8
    elif attack == 'decreasing_updates':
        index[2]['actual_updates'] = 1
    elif attack == 'last_not_final':
        index[-1]['actual_updates'] = 7
    else:
        results['examples'] = True
    results['snapshots'] = index
    for name, value in [('manifest.json', manifest), ('results.json', results),
                        ('checkpoint-index.json', index)]:
        m.write(root/name, value)
    with pytest.raises(ValueError):
        m.authenticate(fixture, cfg, root, seal(root))


@pytest.mark.parametrize('resealed', [False, True])
def test_failed_inference_marker_rejected_even_outside_original_freeze(fixture, tmp_path, resealed):
    prep, pin = prepared(fixture, tmp_path)
    output = tmp_path/'failed-marker-run'
    rank_pin = m.run(prep, pin, output, runtime_factory=FakeRuntime)
    m.load_ranked(output, rank_pin)
    m.write(output/'failure.json', {'error': 'synthetic failure marker'})
    with pytest.raises(ValueError, match='Failed inference'):
        m.load_ranked(output, seal(output) if resealed else rank_pin)


def test_training_accounting_allows_real_amp_skips_without_advancing_updates(fixture):
    root, _ = training(fixture)
    results, index = m.read(root/'results.json'), m.read(root/'checkpoint-index.json')
    for item, updates in zip(index, (1, 1, 3, 6), strict=True):
        item['actual_updates'] = updates
    results.update(completed_optimizer_steps=6, amp_skips=2, snapshots=index)
    m.write(root/'results.json', results)
    m.write(root/'checkpoint-index.json', index)
    m.authenticate(fixture, m.model_config('BGE-FT', 418, 8, 1), root, seal(root))
