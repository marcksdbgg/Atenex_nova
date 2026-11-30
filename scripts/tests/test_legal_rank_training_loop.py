import pytest
from legal_rank_training_loop import accumulation_windows, epoch_order, train_shared


def examples(n=19):
    return [{'review_id': f'r{i:02}', 'role': 'train', 'relevance_label': i % 2,
             'question': 'question', 'passage': 'passage'} for i in range(n)]


class FakeRuntime:
    def __init__(self, skip=2):
        self.steps = 0
        self.calls = []
        self.denominators = []
        self.finished = []
        self.skip = skip

    def zero_grad(self):
        self.calls.append('zero')

    def backward(self, example, denominator):
        self.calls.append(example['review_id'])
        self.denominators.append(denominator)
        return .25

    def step(self):
        self.steps += 1
        return {'updated': self.steps != self.skip,
                'skip_reason': 'amp_nonfinite_gradient' if self.steps == self.skip else None}

    def epoch_finished(self, epoch):
        self.finished.append(epoch)


def test_identical_access_order_despite_different_runtime_updates_and_short_tail():
    a, b = FakeRuntime(skip=2), FakeRuntime(skip=-1)
    first, second = [], []
    x = train_shared(examples(), a, seed=418, epochs=2, grad_accum=16, record=first.append)
    y = train_shared(list(reversed(examples())), b, seed=418, epochs=2, grad_accum=16, record=second.append)
    assert a.calls == b.calls
    assert a.denominators == [16]*16 + [3]*3 + [16]*16 + [3]*3
    assert x['label_access_counts'] == y['label_access_counts'] == {e['review_id']: 2 for e in examples()}
    assert x['completed_optimizer_steps'] == 3 and y['completed_optimizer_steps'] == 4
    assert x['amp_skips'] == 1 and x['total_example_accesses'] == 38
    assert a.finished == [0, 1]


@pytest.mark.parametrize('mutation', ['null', 'bool_label', 'float_label', 'teacher', 'duplicate', 'empty'])
def test_reject_unadjudicated_or_invalid_training_before_any_forward(mutation):
    rows = examples()
    if mutation == 'null':
        rows[0]['relevance_label'] = None
    elif mutation == 'bool_label':
        rows[0]['relevance_label'] = False
    elif mutation == 'float_label':
        rows[0]['relevance_label'] = 0.0
    elif mutation == 'teacher':
        rows[0]['role'] = 'teacher_validation'
    elif mutation == 'duplicate':
        rows.append(rows[0])
    else:
        rows = []
    runtime = FakeRuntime()
    with pytest.raises(ValueError):
        train_shared(rows, runtime, seed=418, epochs=1, grad_accum=16, record=lambda r: None)
    assert runtime.calls == []


@pytest.mark.parametrize('seed', [True, 418.0, 421])
def test_seed_identity_is_not_aliased(seed):
    with pytest.raises(ValueError):
        epoch_order(['a'], seed, 0)


def test_schedule_rejects_boolean_accumulation_and_duplicate_ids():
    with pytest.raises(ValueError):
        accumulation_windows(['a'], True)
    with pytest.raises(ValueError):
        epoch_order(['a', 'a'], 418, 0)


def test_nonfinite_loss_preserves_failure_without_optimizer_step():
    runtime = FakeRuntime()
    runtime.backward = lambda e, n: float('nan')
    with pytest.raises(FloatingPointError):
        train_shared(examples(), runtime, seed=418, epochs=1, grad_accum=16, record=lambda r: None)
    assert runtime.steps == 0
