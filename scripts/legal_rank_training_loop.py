"""Shared example-access and accumulation schedule for the two neural rankers.

Model-specific losses are supplied by a runtime. This module never supplies labels,
selects checkpoints, reads evaluation outcomes, or equates updates with compute cost.
"""

import math
import random
import time
from collections import Counter


def epoch_order(ids, seed, epoch):
    if (type(seed) is not int or seed not in (418, 419, 420)
            or type(epoch) is not int or epoch < 0 or not ids
            or len(ids) != len(set(ids)) or any(not isinstance(x, str) or not x for x in ids)):
        raise ValueError('Unique example identities and fixed seed required')
    order = sorted(ids)
    random.Random(seed + epoch).shuffle(order)
    return order


def accumulation_windows(order, grad_accum):
    if type(grad_accum) is not int or grad_accum < 1:
        raise ValueError('Positive integer accumulation size required')
    return [order[i:i+grad_accum] for i in range(0, len(order), grad_accum)]


def train_shared(examples, runtime, *, seed, epochs, grad_accum, record):
    """Every model sees the same examples in the same order, including AMP skips.

    runtime.backward receives the actual window size, including its shorter tail.
    An overflow consumes the examples and is recorded as a skipped update. It does
    not trigger an extra example pass. Wall time is measured, never padded.
    """
    if type(epochs) is not int or epochs < 1:
        raise ValueError('Positive integer epochs required')
    indexed = {e['review_id']: e for e in examples}
    if len(indexed) != len(examples) or not indexed:
        raise ValueError('Complete unique supervision examples required')
    for e in examples:
        if (type(e['relevance_label']) is not int or e['relevance_label'] not in (0, 1)
                or e['role'] != 'train' or not e['question'] or not e['passage']):
            raise ValueError('Only adjudicated known train labels may enter optimization')
    # Validate the schedule before beginning a run.
    epoch_order(list(indexed), seed, 0)
    accumulation_windows(list(indexed), grad_accum)
    access, updates, steps, rows = Counter(), 0, 0, []
    started = time.perf_counter()
    for epoch in range(epochs):
        order = epoch_order(list(indexed), seed, epoch)
        losses = []
        for window in accumulation_windows(order, grad_accum):
            runtime.zero_grad()
            mark = time.perf_counter()
            window_losses = []
            for rid in window:
                value = runtime.backward(indexed[rid], len(window))
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise FloatingPointError('Nonfinite training loss; preserve failed run')
                access[rid] += 1
                losses.append(value)
                window_losses.append(value)
            update = runtime.step()
            if (not isinstance(update, dict) or type(update.get('updated')) is not bool
                    or not isinstance(update.get('skip_reason'), (str, type(None)))
                    or (update['updated'] and update['skip_reason'] is not None)
                    or (not update['updated'] and update['skip_reason'] != 'amp_nonfinite_gradient')):
                raise ValueError('Runtime must distinguish actual updates from AMP skips')
            updates += int(update['updated'])
            steps += 1
            row = {'epoch': epoch, 'step_opportunity': steps, 'example_ids': window,
                   'losses': window_losses, 'actual_accumulation_size': len(window),
                   'wall_seconds': time.perf_counter()-mark, **update}
            record(row)
            rows.append(row)
        runtime.epoch_finished(epoch)
    expected_opportunities = epochs * math.ceil(len(examples)/grad_accum)
    if steps != expected_opportunities or any(access[rid] != epochs for rid in indexed):
        raise RuntimeError('Actual supervision access differs from prospective schedule')
    return {'examples': len(examples), 'epochs': epochs, 'seed': seed,
            'label_access_counts': dict(sorted(access.items())),
            'total_example_accesses': sum(access.values()), 'forward_backward_calls': sum(access.values()),
            'optimizer_step_opportunities': steps, 'completed_optimizer_steps': updates,
            'amp_skips': steps-updates, 'wall_seconds': time.perf_counter()-started,
            'mean_loss': sum(v for row in rows for v in row['losses'])/sum(access.values()),
            'equal_steps_imply_equal_compute': False}
