"""Resource-bounded smoke check of the pinned ALCE AutoAIS model and input format."""
import argparse
import datetime
import hashlib
import importlib.metadata
import json
import os
import time
from pathlib import Path

REVISION = 'aa6cfe1dd4257853bfdd772992045f41bfc14988'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as s:
        for block in iter(lambda: s.read(8 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def save(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2) + '\n')
    os.replace(tmp, path)


def run(acquisition, output):
    import torch
    from accelerate import infer_auto_device_map, init_empty_weights
    from transformers import AutoConfig, AutoModelForSeq2SeqLM, AutoTokenizer

    if output.exists():
        raise FileExistsError('Preserve previous attempt')
    acquired = json.loads(acquisition.read_text())
    if acquired['status'] != 'complete' or acquired['revision'] != REVISION:
        raise ValueError('Checkpoint acquisition incomplete or changed')
    checkpoint = Path(acquired['files'][0]['path']).parent
    for item in acquired['files']:
        if sha(Path(item['path'])) != item['sha256']:
            raise ValueError('Changed checkpoint file')
    if not torch.cuda.is_available():
        raise RuntimeError('This bounded placement requires CUDA; no silent fallback')
    torch.set_num_threads(4)
    torch.manual_seed(418)
    maximum = {0: 6 * 2**30, 'cpu': 16 * 2**30}
    config = AutoConfig.from_pretrained(checkpoint, local_files_only=True)
    with init_empty_weights():
        empty = AutoModelForSeq2SeqLM.from_config(config)
        empty.tie_weights()
    placement = infer_auto_device_map(empty, max_memory=maximum,
                                     no_split_module_classes=['T5Block'], dtype=torch.bfloat16)
    if 'disk' in placement.values():
        raise RuntimeError('Model exceeds predeclared RAM/GPU budget; no disk-offload or quantized substitution')
    del empty
    output.mkdir(parents=True)
    manifest = {'model': 'google/t5_xxl_true_nli_mixture', 'revision': REVISION,
        'acquisition_sha256': sha(acquisition), 'code_sha256': sha(Path(__file__)),
        'dtype': 'bfloat16', 'max_memory_bytes': maximum, 'device_map': placement,
        'dependencies': {name: importlib.metadata.version(name)
                         for name in ['torch', 'transformers', 'accelerate', 'sentencepiece']},
        'max_new_tokens': 10, 'cpu_threads': 4, 'batch_size': 1,
        'format': 'premise: PREMISE hypothesis: HYPOTHESIS',
        'scope': 'Four hand-written English runtime controls, not an ALCE benchmark score or legal calibration',
        'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    save(output / 'manifest.json', manifest)
    started = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, use_fast=False, local_files_only=True)
    model = AutoModelForSeq2SeqLM.from_pretrained(checkpoint, dtype=torch.bfloat16,
        device_map=placement, local_files_only=True).eval()
    save(output / 'load.json', {'seconds': time.perf_counter() - started})
    controls = [
        ('positive', 'The filing deadline is fifteen days.', 'The filing deadline is fifteen days.', 1),
        ('number_changed', 'The filing deadline is fifteen days.', 'The filing deadline is five days.', 0),
        ('negation_changed', 'The court did not grant the request.', 'The court granted the request.', 0),
        ('unsupported', 'The document is written in English.', 'The claimant must pay five hundred dollars.', 0),
    ]
    rows = []
    for name, passage, claim, expected in controls:
        text = f'premise: {passage} hypothesis: {claim}'
        ids = tokenizer(text, return_tensors='pt').input_ids.to(model.device)
        before = time.perf_counter()
        with torch.inference_mode():
            generated = model.generate(ids, max_new_tokens=10)
        raw = tokenizer.decode(generated[0], skip_special_tokens=True)
        rows.append({'control': name, 'premise': passage, 'hypothesis': claim, 'expected': expected,
            'raw': raw, 'author_binary_mapping': 1 if raw == '1' else 0,
            'recognized_label': raw in {'0', '1'}, 'input_tokens': ids.shape[1],
            'wall_seconds': time.perf_counter() - before})
        save(output / 'rows.json', rows)
        print(name, raw, flush=True)
    save(output / 'completion.json', {'status': 'Verified', 'executed_controls': len(rows),
        'labels_recognized': all(r['recognized_label'] for r in rows),
        'expected_matches': sum(str(r['expected']) == r['raw'] for r in rows),
        'benchmark_score': None, 'legal_validity': None})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--acquisition', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    run(args.acquisition, args.output)
