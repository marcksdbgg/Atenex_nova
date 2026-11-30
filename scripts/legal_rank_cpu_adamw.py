"""Explicit CPU AdamW state for full-parameter neural training.

Parameters and their accumulated gradients stay on the model device for forward,
backward, AMP unscale and clipping. This optimizer copies those FP32 gradients to
CPU, applies ordinary PyTorch AdamW to FP32 master parameters on CPU, then copies
updated parameters back. It is an explicit placement choice, not CPU inference.
Only fresh runs are supported; optimizer checkpoint/resume is deliberately refused.
"""

import math

import torch

_NATIVE_ADAMW = torch.optim.AdamW
FINITE_CHECK_CHUNK_ELEMENTS = 1_048_576


@torch.no_grad()
def tensor_all_finite(
        tensor: torch.Tensor, *, chunk_elements: int = FINITE_CHECK_CHUNK_ELEMENTS) -> bool:
    """Return a Python bool without a full-tensor GPU mask or flattening copy.

    Each isfinite operand has at most ``chunk_elements`` logical elements.
    Contiguous tensors use a guaranteed view and narrow slices. Other strided
    tensors are divided with narrow views, recursively if a slab is still too
    large. Neither reshape nor contiguous is used, so transposes/strided slices
    do not silently allocate a copy of the complete floating-point tensor.
    The bound covers operand size, not a claim about kernel/allocator overhead.
    Empty tensors are finite; unsupported non-strided layouts fail explicitly.
    A CUDA scalar reduction synchronizes per chunk, trading overhead for bounded
    temporary storage. Tensor contents and optimizer accounting are unchanged.
    """
    if type(chunk_elements) is not int or chunk_elements < 1:
        raise ValueError('Finite-check chunk size must be a positive integer')
    if not isinstance(tensor, torch.Tensor) or tensor.layout != torch.strided:
        raise TypeError('Finite checking requires a strided tensor')

    def chunks(value):
        size = value.numel()
        if size <= chunk_elements:
            yield value
        elif value.is_contiguous():
            flat = value.view(-1)
            for start in range(0, size, chunk_elements):
                yield flat.narrow(0, start, min(chunk_elements, size-start))
        else:
            dimension = max(range(value.ndim), key=lambda d: value.shape[d])
            width = value.shape[dimension]
            stride = max(1, chunk_elements // (size // width))
            for start in range(0, width, stride):
                yield from chunks(value.narrow(dimension, start, min(stride, width-start)))

    return all(bool(torch.isfinite(chunk).all()) for chunk in chunks(tensor.detach()))


class CPUStateAdamW(torch.optim.Optimizer):
    """Use with GradScaler exactly where an ordinary optimizer would be used."""

    def __init__(self, params, lr=1e-3, betas=(0.9, 0.999), eps=1e-8, weight_decay=0.01):
        defaults = {'lr': lr, 'betas': betas, 'eps': eps, 'weight_decay': weight_decay}
        self._closed = False
        super().__init__(params, defaults)
        self._pairs = []
        cpu_groups = []
        for group in self.param_groups:
            cpu_params = []
            if set(group) - {'params', *defaults}:
                raise ValueError('Unsupported AdamW parameter-group option')
            for parameter in group['params']:
                if parameter.dtype != torch.float32 or not parameter.requires_grad:
                    raise ValueError('Only trainable FP32 model parameters are supported')
                master = torch.nn.Parameter(parameter.detach().to('cpu', copy=True))
                if not tensor_all_finite(master):
                    raise ValueError('Initial model weights must be finite')
                cpu_params.append(master)
                self._pairs.append((parameter, master))
            cpu_groups.append({**{k: group[k] for k in defaults}, 'params': cpu_params})
        self._cpu = _NATIVE_ADAMW(cpu_groups, **defaults, foreach=False, fused=False)
        self._group_ids = [[id(p) for p in g['params']] for g in self.param_groups]
        self._closed = True
        self._poisoned = False
        self.step_attempts = 0
        self.completed_steps = 0
        self.parameter_updates = 0
        self.gradient_bytes_copied = 0
        self.parameter_bytes_copied = 0

    def add_param_group(self, param_group):
        if self._closed:
            raise ValueError('Parameter groups are fixed for this run')
        super().add_param_group(param_group)

    @torch.no_grad()
    def step(self, closure=None):
        if closure is not None:
            raise ValueError('Closures are unsupported; compute loss before step')
        if self._poisoned:
            raise RuntimeError('A failed CPU update cannot be resumed')
        if [[id(p) for p in g['params']] for g in self.param_groups] != self._group_ids:
            raise ValueError('Model parameter identities or group order changed')
        self.step_attempts += 1
        # Check all groups/gradients before changing any CPU optimizer state or weight.
        for outer, inner in zip(self.param_groups, self._cpu.param_groups, strict=True):
            if (not isinstance(outer['lr'], (int, float)) or not math.isfinite(outer['lr'])
                    or outer['lr'] < 0):
                raise ValueError('Learning rate must be finite and nonnegative')
            if any(outer[k] != inner[k] for k in ('betas', 'eps', 'weight_decay')):
                raise ValueError('Only learning rates may change after initialization')
        gradients = []
        for parameter, master in self._pairs:
            gradient = parameter.grad
            if gradient is not None:
                if (gradient.is_sparse or gradient.dtype != torch.float32
                        or gradient.shape != parameter.shape or not tensor_all_finite(gradient)):
                    raise ValueError('Expected finite, dense, unscaled FP32 gradients')
                gradient = gradient.detach().to('cpu', copy=True)
                self.gradient_bytes_copied += gradient.numel() * gradient.element_size()
            gradients.append(gradient)
        for outer, inner in zip(self.param_groups, self._cpu.param_groups, strict=True):
            inner['lr'] = outer['lr']
        for (_, master), gradient in zip(self._pairs, gradients, strict=True):
            master.grad = gradient
        try:
            self._cpu.step()
            if any(not tensor_all_finite(m) for _, m in self._pairs):
                raise FloatingPointError('CPU AdamW produced nonfinite model weights')
            if any(not tensor_all_finite(t) for state in self._cpu.state.values()
                   for t in state.values() if isinstance(t, torch.Tensor)):
                raise FloatingPointError('CPU AdamW produced nonfinite optimizer state')
            for (parameter, master), gradient in zip(self._pairs, gradients, strict=True):
                if gradient is not None:
                    parameter.copy_(master)
                    size = parameter.numel() * parameter.element_size()
                    self.parameter_bytes_copied += size
                    self.parameter_updates += 1
            self._cpu.zero_grad(set_to_none=True)
        except Exception:
            self._poisoned = True
            raise
        self.completed_steps += 1

    def placement_report(self):
        """Real allocated tensor bytes, not allocator/activation/peak memory."""
        states = [tensor for state in self._cpu.state.values() for tensor in state.values()
                  if isinstance(tensor, torch.Tensor)]
        if any(t.device.type != 'cpu' for t in states):
            raise RuntimeError('Optimizer state escaped CPU')
        return {'optimizer': 'torch.optim.AdamW', 'optimizer_device': 'cpu',
                'model_devices': sorted({str(p.device) for p, _ in self._pairs}),
                'parameter_dtype': 'float32', 'optimizer_state_devices': sorted({str(t.device) for t in states}),
                'master_parameter_bytes': sum(m.numel()*m.element_size() for _, m in self._pairs),
                'optimizer_state_tensor_bytes': sum(t.numel()*t.element_size() for t in states),
                'step_attempts': self.step_attempts, 'completed_steps': self.completed_steps,
                'parameter_updates': self.parameter_updates, 'failed_update': self._poisoned,
                'gradient_bytes_copied': self.gradient_bytes_copied,
                'parameter_bytes_copied': self.parameter_bytes_copied,
                'memory_peak_measured': False, 'resume_supported': False}

    def state_dict(self):
        raise NotImplementedError('Optimizer resume is unsupported; preserve final model and run a fresh seed')

    def load_state_dict(self, state_dict):
        raise NotImplementedError('Optimizer resume is unsupported; never silently reset its state')
