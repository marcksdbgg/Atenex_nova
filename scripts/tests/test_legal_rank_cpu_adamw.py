import copy

import legal_rank_cpu_adamw as adamw
import pytest
import torch
from legal_rank_cpu_adamw import (
    FINITE_CHECK_CHUNK_ELEMENTS,
    CPUStateAdamW,
    tensor_all_finite,
)


@pytest.mark.parametrize('chunk_elements', [None, 2])
def test_matches_native_adamw_with_accumulation_clipping_scheduler_and_missing_gradient(
        chunk_elements, monkeypatch):
    if chunk_elements is not None:
        monkeypatch.setattr(adamw, 'tensor_all_finite',
                            lambda value: tensor_all_finite(value, chunk_elements=chunk_elements))
    torch.manual_seed(418)
    model = torch.nn.Sequential(torch.nn.Linear(3, 5), torch.nn.Tanh(), torch.nn.Linear(5, 1))
    baseline = copy.deepcopy(model)
    def groups(m):
        return [{'params': list(m[0].parameters()), 'lr': 1e-3},
                {'params': list(m[2].parameters()), 'lr': 1e-2}]
    tested = CPUStateAdamW(groups(model), weight_decay=0.03)
    native = torch.optim.AdamW(groups(baseline), weight_decay=0.03, foreach=False, fused=False)
    schedulers = [torch.optim.lr_scheduler.CosineAnnealingLR(o, T_max=7) for o in (tested, native)]
    for step in range(7):
        for m, opt in [(model, tested), (baseline, native)]:
            opt.zero_grad(set_to_none=True)
            for micro in range(3):
                x = torch.tensor([[step / 7, micro / 3, 1.]])
                (m(x).square().mean()/3).backward()
            if step == 3:
                m[0].bias.grad = None
            torch.nn.utils.clip_grad_norm_(m.parameters(), 0.1)
            opt.step()
        for a, b in zip(model.parameters(), baseline.parameters(), strict=True):
            torch.testing.assert_close(a, b, rtol=0, atol=0)
        for schedule in schedulers:
            schedule.step()
    report = tested.placement_report()
    assert report['completed_steps'] == report['step_attempts'] == 7
    assert report['optimizer_state_devices'] == ['cpu']
    assert report['parameter_bytes_copied'] == report['gradient_bytes_copied'] > 0
    for (_, master), parameter in zip(tested._pairs, model.parameters(), strict=True):
        assert master.data_ptr() != parameter.data_ptr()
        assert master.grad is None


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), -float('inf')])
def test_nonfinite_gradients_fail_before_any_parameter_or_state_update(bad):
    p, q = torch.nn.Parameter(torch.ones(2)), torch.nn.Parameter(torch.ones(2))
    opt = CPUStateAdamW([p, q])
    p.grad, q.grad = torch.ones(2), torch.tensor([1., bad])
    with pytest.raises(ValueError, match='finite'):
        opt.step()
    assert torch.equal(p, torch.ones(2)) and torch.equal(q, torch.ones(2))
    assert not opt._cpu.state
    assert opt.placement_report()['completed_steps'] == 0


def test_missing_gradient_does_not_apply_weight_decay():
    p = torch.nn.Parameter(torch.ones(2))
    opt = CPUStateAdamW([p], weight_decay=0.5)
    opt.step()
    assert torch.equal(p, torch.ones(2)) and not opt._cpu.state
    assert opt.placement_report()['parameter_bytes_copied'] == 0
    assert opt.placement_report()['parameter_updates'] == 0


@pytest.mark.parametrize('kwargs', [{'dtype': torch.float16}, {'requires_grad': False}])
def test_precision_or_frozen_parameters_rejected(kwargs):
    p = torch.nn.Parameter(torch.ones(2, dtype=kwargs.get('dtype', torch.float32)),
                           requires_grad=kwargs.get('requires_grad', True))
    with pytest.raises(ValueError, match='trainable FP32'):
        CPUStateAdamW([p])


def test_changed_betas_and_resume_refused_explicitly():
    p = torch.nn.Parameter(torch.ones(2))
    opt = CPUStateAdamW([p])
    opt.param_groups[0]['betas'] = (0.8, 0.9)
    p.grad = torch.ones(2)
    with pytest.raises(ValueError, match='Only learning rates'):
        opt.step()
    with pytest.raises(NotImplementedError):
        opt.state_dict()
    with pytest.raises(NotImplementedError):
        opt.load_state_dict({})


def test_parameter_group_replacement_and_addition_rejected():
    p, q = torch.nn.Parameter(torch.ones(2)), torch.nn.Parameter(torch.ones(2))
    opt = CPUStateAdamW([p])
    with pytest.raises(ValueError, match='fixed'):
        opt.add_param_group({'params': [q]})
    opt.param_groups[0]['params'] = [q]
    q.grad = torch.ones(2)
    with pytest.raises(ValueError, match='identities'):
        opt.step()
    assert not opt._cpu.state


def test_failed_inner_update_prevents_resume_or_copy_back(monkeypatch):
    p = torch.nn.Parameter(torch.ones(2))
    opt = CPUStateAdamW([p])
    p.grad = torch.ones(2)
    def poison():
        opt._pairs[0][1].fill_(float('nan'))
    monkeypatch.setattr(opt._cpu, 'step', poison)
    with pytest.raises(FloatingPointError):
        opt.step()
    assert torch.equal(p, torch.ones(2))
    assert opt.placement_report()['failed_update'] is True
    assert opt.placement_report()['gradient_bytes_copied'] == 8
    assert opt.placement_report()['parameter_bytes_copied'] == 0
    with pytest.raises(RuntimeError, match='cannot be resumed'):
        opt.step()


def test_finite_gradient_overflow_in_adam_state_is_not_copied_back():
    p = torch.nn.Parameter(torch.ones(2))
    opt = CPUStateAdamW([p])
    p.grad = torch.full((2,), 1e30)
    with pytest.raises(FloatingPointError, match='optimizer state'):
        opt.step()
    assert torch.equal(p, torch.ones(2))
    assert opt.placement_report()['failed_update'] is True


def test_copied_gradients_counted_if_later_parameter_validation_fails():
    p, q = torch.nn.Parameter(torch.ones(2)), torch.nn.Parameter(torch.ones(3))
    opt = CPUStateAdamW([p, q])
    p.grad, q.grad = torch.ones(2), torch.full((3,), float('nan'))
    with pytest.raises(ValueError, match='finite'):
        opt.step()
    report = opt.placement_report()
    assert report['gradient_bytes_copied'] == 8
    assert report['parameter_bytes_copied'] == report['completed_steps'] == 0
    assert not opt._cpu.state


def test_grad_scaler_interface_preserves_native_updates_and_skip():
    a, b = torch.nn.Parameter(torch.ones(2)), torch.nn.Parameter(torch.ones(2))
    optimizers = [CPUStateAdamW([a]), torch.optim.AdamW([b], foreach=False, fused=False)]
    scalers = [torch.amp.GradScaler('cpu') for _ in range(2)]
    for step in range(4):
        for p, optimizer, scaler in zip((a, b), optimizers, scalers, strict=True):
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(p.square().sum()).backward()
            if step == 1:
                p.grad.fill_(float('inf'))
            scaler.unscale_(optimizer)
            if step != 1:
                torch.nn.utils.clip_grad_norm_([p], 0.5)
            scaler.step(optimizer)
            scaler.update()
        torch.testing.assert_close(a, b, rtol=0, atol=0)
        assert scalers[0].get_scale() == scalers[1].get_scale()
    assert optimizers[0].completed_steps == optimizers[0].step_attempts == 3


@pytest.mark.parametrize('position', [0, 6, 7, 13, 14, 16])
@pytest.mark.parametrize('bad', [float('nan'), float('inf'), -float('inf')])
def test_chunked_finite_check_finds_nonfinite_at_boundary_and_final_element(position, bad):
    value = torch.ones(17)
    value[position] = bad
    result = tensor_all_finite(value, chunk_elements=7)
    assert type(result) is bool and result is False


@pytest.mark.parametrize('value', [torch.tensor(2.), torch.tensor(float('nan')),
                                  torch.empty(0, 3), torch.tensor([True, False]),
                                  torch.tensor([0, 2**62]),
                                  torch.tensor([1+2j, 3+4j]),
                                  torch.tensor([1+2j, complex(0, float('inf'))])])
def test_chunked_finite_check_matches_exact_torch_predicate(value):
    expected = bool(torch.isfinite(value).all())
    actual = tensor_all_finite(value, chunk_elements=2)
    assert type(actual) is bool and actual is expected


@pytest.mark.parametrize('bad_chunk_size', [True, False, 0, -1, 1., None, '2'])
def test_chunked_finite_check_rejects_nonpositive_or_noninteger_bound(bad_chunk_size):
    with pytest.raises(ValueError, match='positive integer'):
        tensor_all_finite(torch.ones(1), chunk_elements=bad_chunk_size)


def test_chunked_finite_check_rejects_unsupported_layout_or_non_tensor():
    with pytest.raises(TypeError, match='strided'):
        tensor_all_finite([1.])
    sparse = torch.sparse_coo_tensor(torch.tensor([[0]]), torch.tensor([1.]), (2,),
                                    check_invariants=True)
    with pytest.raises(TypeError, match='strided'):
        tensor_all_finite(sparse)


@pytest.mark.parametrize('layout', ['contiguous', 'transpose_slice', 'expanded', 'permuted'])
def test_every_finite_check_operand_is_bounded_and_shares_source_storage(layout, monkeypatch):
    if layout == 'contiguous':
        value = torch.ones(37)
    elif layout == 'transpose_slice':
        value = torch.ones(6, 8).t()[::2]
    elif layout == 'expanded':
        value = torch.ones(1).expand(5, 11)
    else:
        value = torch.ones(3, 4, 5).permute(2, 0, 1)
    before = value.clone()
    pointer = value.untyped_storage().data_ptr()
    original = torch.isfinite
    calls = []
    def inspect(chunk):
        assert chunk.numel() <= 3
        assert chunk.untyped_storage().data_ptr() == pointer
        calls.append(chunk.numel())
        return original(chunk)
    monkeypatch.setattr(torch, 'isfinite', inspect)
    assert tensor_all_finite(value, chunk_elements=3) is True
    assert sum(calls) == value.numel() and len(calls) > 1
    assert torch.equal(value, before)


def test_default_finite_check_never_passes_whole_large_tensor_to_isfinite(monkeypatch):
    value = torch.ones(FINITE_CHECK_CHUNK_ELEMENTS+3)
    original = torch.isfinite
    calls = []
    def inspect(chunk):
        calls.append(chunk.numel())
        assert chunk.numel() <= FINITE_CHECK_CHUNK_ELEMENTS
        return original(chunk)
    monkeypatch.setattr(torch, 'isfinite', inspect)
    assert tensor_all_finite(value) is True
    assert calls == [FINITE_CHECK_CHUNK_ELEMENTS, 3]


def test_noncontiguous_nonfinite_cannot_hide_in_final_sliced_position():
    value = torch.ones(6, 8).t()[::2]
    assert not value.is_contiguous()
    value[-1, -1] = float('nan')
    assert tensor_all_finite(value, chunk_elements=2) is False


def test_chunked_gradient_rejection_preserves_completed_copy_counters(monkeypatch):
    monkeypatch.setattr(adamw, 'tensor_all_finite',
                        lambda value: tensor_all_finite(value, chunk_elements=4))
    first, last = torch.nn.Parameter(torch.ones(3)), torch.nn.Parameter(torch.ones(17))
    opt = CPUStateAdamW([first, last])
    first.grad, last.grad = torch.ones(3), torch.ones(17)
    last.grad[-1] = float('nan')
    with pytest.raises(ValueError, match='finite'):
        opt.step()
    report = opt.placement_report()
    assert report['step_attempts'] == 1
    assert report['completed_steps'] == report['parameter_bytes_copied'] == 0
    assert report['gradient_bytes_copied'] == 12
    assert not opt._cpu.state
    assert torch.equal(first, torch.ones(3)) and torch.equal(last, torch.ones(17))
