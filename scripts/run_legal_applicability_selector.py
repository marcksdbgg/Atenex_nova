"""Fresh-only Laya A runner and CPU readback; no packing or generation.

The CLI run command is GPU-only. Tests inject an explicit synthetic runtime and
sequence provider; load_run rejects synthetic results by default.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import resource
import shutil
import subprocess
import sys
import time
import traceback
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

PREPARER = 'code/scripts/prepare_legal_applicability_selector.py'
PREPARATION_PIN = '0b5e9debf3c26d852a0c4813d6d76c0cde30cef3268c677992bb29cfae325c13'
PREPARER_SHA256 = '7ed23354369745d23619e467d02fd08973f4168a1f160de33a73a9a3243951b6'
RUNNER_NAME = 'scripts/run_legal_applicability_selector.py'
TEST_NAME = 'scripts/tests/test_run_legal_applicability_selector.py'
RAW_KEYS = {'logits', 'probability', 'input_tokens', 'batch_size', 'truncated', 'wall_seconds'}
USAGE_KEYS = {'peak_cuda_allocated_bytes', 'peak_cuda_reserved_bytes', 'peak_process_rss_bytes',
              'model_load_seconds', 'device', 'parameters_dtype', 'attention', 'compiled', 'synthetic_fixture'}
# Observed on this workstation, not enrolled from process names or caller input.
# A desktop update or a new executable must be reviewed and frozen explicitly.
DESKTOP_BACKGROUND_EXECUTABLES = {
    '/usr/bin/cosmic-files': '5fcef95ee90dc41472382a1ee068df0f5d3c4a454dc2cc7bab45a88d5b7c13de',
    '/usr/bin/cosmic-app-library': '7de16b9ee6c15ad7a1268cf12e6e55e6815fd8025dfec23224204a55c64455d5',
    '/home/mark/.local/bin/cosmic-ext-peek-switcher': 'd180fec10946e42c477bd7ed394816c3b6452027fbd6bb0ba98755b4b324e42b',
    '/usr/lib/xdg-desktop-portal-cosmic': '05377e52ac7c10b8cc15c9b4de480af4b615fb5f05d242db1b4608ed513a6ec5',
    '/opt/google/chrome/chrome': '47e00a55c9e412ccb3b5a128fdf3b34378faecb0190b293829ddee28c6d8659e',
    '/home/mark/.local/share/chatgpt-overlay-fix/ChatGPT': '207c4fbff7e2fcc1b0789448351ac6eed206206d94c5a0835e5f07c7cd73d6e3',
    '/usr/bin/cosmic-edit': '9339a3d8c3aa952ac93388120927388d0938176b4c6a6abd380c76a54340ec09',
    '/opt/stably-orca/orca-ide': '2634af9941986102ad96e214a1650188099291e050d649d39ceba0905850fdd5',
    '/usr/share/rustdesk/rustdesk': 'a0d72ee77e0b14b727e7a7fa72a709212090f06dd7a8bc867fc655d37cf69b9b',
}
DESKTOP_BACKGROUND_PROFILES = {
    exe: {'sha256': fingerprint, 'allowed_types': ['C'] if exe == '/usr/share/rustdesk/rustdesk' else ['C+G']}
    for exe, fingerprint in DESKTOP_BACKGROUND_EXECUTABLES.items()
}
GPU_BACKGROUND_POLICY = 'exact-observed-desktop-by-executable-v2'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def loads(text):
    def pairs(values):
        result = {}
        for key, value in values:
            require(key not in result, 'Duplicate JSON key')
            result[key] = value
        return result
    def constant(value):
        raise ValueError('Non-finite JSON constant: ' + value)
    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


def read(path):
    return loads(Path(path).read_text())


def write(path, value):
    """Durable complete file then atomic replacement; failed attempts are retained."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('x') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def frozen(root, pin, required=(), *, filename='freeze.json'):
    root = Path(root).resolve()
    require(filename in ('freeze.json', 'readback-membership.json'), 'Unknown membership document')
    require(sha(root / filename) == pin, 'Freeze pin mismatch')
    files = read(root / filename).get('files')
    require(isinstance(files, dict) and files and set(required) <= files.keys(), 'Mandatory frozen member missing')
    for name, expected in files.items():
        path = (root / name).resolve()
        require(isinstance(name, str) and not Path(name).is_absolute() and path.is_relative_to(root)
                and path.is_file() and sha(path) == expected, 'Frozen membership/hash/path mismatch: ' + str(name))
    return files


def import_preparer(root, pin):
    root = Path(root).resolve()
    require(pin == PREPARATION_PIN, 'Unsupported preparation revision; explicit runner update required')
    files = frozen(root, pin, [PREPARER, 'manifest.json', 'jobs.json', 'common-inputs.json', 'panels.json'])
    require(files[PREPARER] == PREPARER_SHA256, 'Unsupported preparer code; reject before import')
    name = 'selector_preparer_' + files[PREPARER][:16]
    spec = importlib.util.spec_from_file_location(name, root / PREPARER)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    require(sha(Path(module.__file__)) == files[PREPARER], 'Imported preparer differs')
    return module, module.load_preparation(root, pin)


def import_laya(a, prepared):
    core = prepared['inputs']['sources']['core']
    package = Path(core['root']) / 'code/laya-package'
    expected = {name.removeprefix('code/laya-package/') for name in core['files']
                if name.startswith('code/laya-package/laya/') and name.endswith('.py')}
    actual = {p.relative_to(package).as_posix() for p in (package / 'laya').rglob('*.py')}
    require(expected == actual, 'Laya Python membership changed')
    a.frozen(core['root'], core['freeze_sha256'], ['code/laya-package/' + name for name in expected])
    for name, module in list(sys.modules.items()):
        if name == 'laya' or name.startswith('laya.'):
            require(getattr(module, '__file__', None)
                    and Path(module.__file__).resolve().is_relative_to(package), 'Foreign Laya module already imported')
    sys.path.insert(0, str(package))
    from laya import common, train
    from laya.agent import _fix_tokenizer_config
    return common, train, _fix_tokenizer_config


def gpu_snapshot():
    xml = subprocess.run(['nvidia-smi', '-q', '-x'], capture_output=True, text=True, check=True)
    compute = subprocess.run(['nvidia-smi', '--query-compute-apps=pid', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, check=True)
    return {'xml_stdout': xml.stdout, 'xml_stderr': xml.stderr, 'stdout': compute.stdout, 'stderr': compute.stderr}


def gpu_compute_rows(snapshot):
    require(isinstance(snapshot, dict) and set(snapshot) == {'xml_stdout', 'xml_stderr', 'stdout', 'stderr'}
            and all(isinstance(v, str) for v in snapshot.values()), 'GPU snapshot fields/types')
    try:
        tree = ET.fromstring(snapshot['xml_stdout'])
    except ET.ParseError as error:
        raise ValueError('Unknown GPU XML state') from error
    gpus = tree.findall('gpu')
    require(tree.tag == 'nvidia_smi_log' and len(gpus) == 1, 'Exactly one GPU must be observed')
    gpu = gpus[0]
    gpu_id = gpu.findtext('uuid', '')
    require(len(gpu.findall('uuid')) == 1 and gpu_id.startswith('GPU-')
            and str(uuid.UUID(gpu_id[4:])) == gpu_id[4:], 'GPU UUID missing/invalid')
    require(len(gpu.findall('processes')) == 1
            and all(child.tag == 'process_info' for child in gpu.find('processes')), 'Unknown GPU process list')
    rows, all_pids = [], set()
    for process in gpu.findall('processes/process_info'):
        pid, kind = process.findtext('pid', ''), process.findtext('type', '')
        require(len(process.findall('pid')) == len(process.findall('type')) == 1
                and pid.isdigit() and str(int(pid)) == pid and int(pid) > 0 and kind in ('G', 'C', 'C+G'),
                'Unknown GPU process state')
        require(int(pid) not in all_pids, 'Duplicate GPU process identity')
        all_pids.add(int(pid))
        if kind != 'G':
            rows.append({'gpu_uuid': gpu_id, 'pid': int(pid), 'type': kind})
    pids = []
    for line in snapshot['stdout'].splitlines():
        value = line.strip()
        require(value.isdigit() and str(int(value)) == value and int(value) > 0, 'Unknown GPU compute PID')
        pids.append(int(value))
    require(len(pids) == len(set(pids)) and sorted(pids) == sorted(row['pid'] for row in rows),
            'GPU XML/compute PID snapshots disagree')
    return sorted(rows, key=lambda row: row['pid'])


def proc_identity(pid):
    """Linux PID identity; starttime is field 22, relative to the recorded boot."""
    proc = Path('/proc') / str(pid)
    text = (proc / 'stat').read_text()
    prefix, separator, tail = text.rpartition(') ')
    require(separator and prefix.startswith(str(pid) + ' (') and len(tail.split()) >= 20,
            'Unknown /proc process identity')
    start = tail.split()[19]
    require(start.isdigit() and int(start) > 0, 'Unknown /proc starttime')
    exe = os.readlink(proc / 'exe')
    require(exe.startswith('/') and not exe.endswith(' (deleted)'), 'Unknown/deleted GPU executable')
    stat = (proc / 'exe').stat()
    return {'pid': pid, 'starttime_ticks': int(start), 'exe': exe, 'uid': proc.stat().st_uid,
            'exe_device': stat.st_dev, 'exe_inode': stat.st_ino}


def desktop_identity(pid):
    try:
        before = proc_identity(pid)
        require(before['exe'] in DESKTOP_BACKGROUND_EXECUTABLES and before['uid'] == os.getuid(),
                'Unknown desktop executable/user; no unowned model takeover')
        fingerprint = sha(Path('/proc') / str(pid) / 'exe')
        require(fingerprint == DESKTOP_BACKGROUND_EXECUTABLES[before['exe']], 'Desktop executable hash differs')
        require(canonical(proc_identity(pid)) == canonical(before), 'GPU PID/executable changed during preflight')
    except OSError as error:
        raise ValueError('GPU process identity unavailable; no unowned model takeover') from error
    return {**before, 'executable_sha256': fingerprint}


def validate_gpu_preflight(receipt):
    keys = {'schema_version', 'policy', 'desktop_allowlist', 'desktop_profiles', 'capture_started_ns', 'capture_finished_ns',
            'boot_id', 'clock_ticks_per_second', 'runner_uid', 'snapshots', 'identities'}
    require(isinstance(receipt, dict) and set(receipt) == keys and type(receipt['schema_version']) is int
            and receipt['schema_version'] == 2 and receipt['policy'] == GPU_BACKGROUND_POLICY
            and canonical(receipt['desktop_allowlist']) == canonical(DESKTOP_BACKGROUND_EXECUTABLES)
            and canonical(receipt['desktop_profiles']) == canonical(DESKTOP_BACKGROUND_PROFILES),
            'GPU preflight policy/fields')
    require(isinstance(receipt['boot_id'], str) and str(uuid.UUID(receipt['boot_id'])) == receipt['boot_id']
            and integer(receipt['runner_uid']) and integer(receipt['clock_ticks_per_second'], 1)
            and integer(receipt['capture_started_ns'], 1) and integer(receipt['capture_finished_ns'], 1)
            and receipt['capture_finished_ns'] >= receipt['capture_started_ns'], 'GPU receipt identity/time types')
    require(isinstance(receipt['snapshots'], list) and len(receipt['snapshots']) == 2, 'Two GPU snapshots required')
    rows = gpu_compute_rows(receipt['snapshots'][0])
    require(canonical(gpu_compute_rows(receipt['snapshots'][1])) == canonical(rows), 'GPU processes changed during preflight')
    identities = receipt['identities']
    require(isinstance(identities, list) and len(identities) == len(rows), 'GPU process identity count')
    for row, identity in zip(rows, identities, strict=True):
        require(isinstance(identity, dict) and set(identity) == {'gpu_uuid', 'pid', 'type', 'starttime_ticks', 'exe', 'uid',
                'exe_device', 'exe_inode', 'executable_sha256'}
                and canonical({k: identity[k] for k in row}) == canonical(row)
                and integer(identity['starttime_ticks'], 1) and integer(identity['uid'])
                and identity['uid'] == receipt['runner_uid'] and integer(identity['exe_device'], 1)
                and integer(identity['exe_inode'], 1) and isinstance(identity['exe'], str)
                and identity['exe'] in DESKTOP_BACKGROUND_EXECUTABLES
                and identity['executable_sha256'] == DESKTOP_BACKGROUND_EXECUTABLES[identity['exe']]
                and row['type'] in DESKTOP_BACKGROUND_PROFILES[identity['exe']]['allowed_types'],
                'Unowned GPU executable/starttime provenance')


def gpu_preflight():
    started = time.time_ns()
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    first = gpu_snapshot()
    rows = gpu_compute_rows(first)
    identities = [{**desktop_identity(row['pid']), **row} for row in rows]
    require(all(identity['type'] in DESKTOP_BACKGROUND_PROFILES[identity['exe']]['allowed_types']
                for identity in identities), 'GPU process type not authorized for executable; no unowned model takeover')
    second = gpu_snapshot()
    require(canonical(gpu_compute_rows(second)) == canonical(rows), 'GPU processes changed during preflight')
    for identity in identities:
        current = proc_identity(identity['pid'])
        require(canonical(current) == canonical({k: identity[k] for k in current}), 'GPU PID/executable changed during preflight')
    require(Path('/proc/sys/kernel/random/boot_id').read_text().strip() == boot, 'Boot identity changed during preflight')
    receipt = {'schema_version': 2, 'policy': GPU_BACKGROUND_POLICY, 'desktop_allowlist': DESKTOP_BACKGROUND_EXECUTABLES,
        'desktop_profiles': DESKTOP_BACKGROUND_PROFILES,
        'capture_started_ns': started, 'capture_finished_ns': time.time_ns(), 'boot_id': boot,
        'clock_ticks_per_second': os.sysconf('SC_CLK_TCK'), 'runner_uid': os.getuid(),
        'snapshots': [first, second], 'identities': identities}
    validate_gpu_preflight(receipt)
    return receipt


def file_map(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob('*')) if p.is_file()}


def validate_normalization(before, after, before_config, after_config):
    require(set(before) == set(after), 'Tokenizer normalization changed member set')
    changed = sorted(name for name in before if before[name] != after[name])
    require(set(changed) <= {'tokenizer/tokenizer_config.json'}, 'Unexpected checkpoint mutation')
    expected = dict(before_config)
    if changed:
        if expected.get('tokenizer_class') in (None, 'TokenizersBackend'):
            expected['tokenizer_class'] = 'PreTrainedTokenizerFast'
            expected.pop('backend', None)
            expected.pop('is_local', None)
        if isinstance(expected.get('extra_special_tokens'), list):
            expected['extra_special_tokens'] = {f'extra_{i}': value for i, value in enumerate(expected['extra_special_tokens'])}
    require(canonical(after_config) == canonical(expected), 'Tokenizer normalization exceeded allowlist')
    return changed


class CudaRuntime:
    """Original native Laya, FP32 parameters and FP16 autocast; batch1 only."""
    def __init__(self, a, prepared, output):
        import torch
        require(not torch.cuda.is_initialized(), 'CUDA initialized before checked tokenizer replay')
        write(output / 'gpu-preflight.json', gpu_preflight())
        require(torch.cuda.is_available(), 'CUDA required; no CPU fallback')
        torch.set_num_threads(1)
        torch.manual_seed(418)
        self.torch, self.model = torch, None
        self.device = torch.device('cuda')
        started = time.perf_counter()
        try:
            checkpoint = prepared['inputs']['checkpoint_manifest']
            original = Path(checkpoint['root'])
            require(file_map(original) == checkpoint['files'], 'Original checkpoint member set/bytes differ')
            local = output / 'checkpoint-copy'
            shutil.copytree(original, local)
            before = file_map(local)
            require(before == checkpoint['files'], 'Private checkpoint differs before load')
            self.common, self.train, normalize = import_laya(a, prepared)
            normalize(str(local))
            normalized = file_map(local)
            changed = validate_normalization(before, normalized, read(original / 'tokenizer/tokenizer_config.json'),
                                             read(local / 'tokenizer/tokenizer_config.json'))
            write(output / 'checkpoint-load.json', {'original_files': before, 'normalized_files': normalized,
                'changed_files': changed, 'original_checkpoint_untouched': True, 'synthetic_fixture': False})
            self.model, self.tokenizer, cfg = self.train.load_checkpoint(str(local))
            require(cfg.get('option_layout', 'sequential') == 'sequential', 'Sequential options required')
            require(file_map(local) == normalized and file_map(original) == before, 'Load mutated checkpoint bytes')
            require(all(p.dtype == torch.float32 for p in self.model.parameters()), 'Parameters must remain FP32')
            require(all(p.device.type == 'cpu' for p in self.model.parameters())
                    and not torch.cuda.is_initialized(), 'Native CPU tokenizer/model load must precede CUDA initialization')
            require(getattr(self.model.encoder.config, '_attn_implementation', None) == 'sdpa'
                    and not hasattr(self.model, '_orig_mod'), 'Native SDPA uncompiled encoder required')
            torch.cuda.reset_peak_memory_stats()
            self.model.to(self.device).eval()
            torch.cuda.synchronize()
            self.load_seconds = time.perf_counter() - started
        except BaseException:
            if self.model is not None:
                del self.model
                if torch.cuda.is_initialized():
                    torch.cuda.empty_cache()
            raise

    def score(self, job, ids, markers):
        torch = self.torch
        require(len(ids) == job['input_tokens'] <= 2048 and len(markers) == 2
                and all(ids[index] == self.tokenizer.mask_token_id for index in markers), 'Forward input mismatch')
        item = {'ids': ids, 'markers': markers, 'qtype': self.common.QTYPES['noul']}
        batch = self.common.collate_items([[item]], self.tokenizer.pad_token_id)
        require(tuple(batch['input_ids'].shape) == (1, len(ids))
                and int(batch['attention_mask'].sum()) == len(ids), 'Unexpected batch padding/input loss')
        torch.cuda.synchronize()
        started = time.perf_counter()
        with torch.inference_mode():
            logits = self.train._forward(self.model, batch, self.device, amp=True, detach_encoder=False)
            require(tuple(logits.shape) == (1, 2) and bool(torch.isfinite(logits).all()), 'Invalid binary logits')
            raw = logits[0].cpu().tolist()
            probability = float(logits.softmax(dim=1)[0, 1].cpu())
        torch.cuda.synchronize()
        return {'logits': raw, 'probability': probability, 'input_tokens': len(ids), 'batch_size': 1,
                'truncated': False, 'wall_seconds': time.perf_counter() - started}

    def usage(self):
        return {'peak_cuda_allocated_bytes': self.torch.cuda.max_memory_allocated(),
            'peak_cuda_reserved_bytes': self.torch.cuda.max_memory_reserved(),
            'peak_process_rss_bytes': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
            'model_load_seconds': self.load_seconds, 'device': self.torch.cuda.get_device_name(),
            'parameters_dtype': 'float32', 'attention': 'sdpa', 'compiled': False, 'synthetic_fixture': False}

    def close(self):
        del self.model
        self.torch.cuda.empty_cache()


def manifest_for(preparation, pin, prepared, code, synthetic):
    return {'schema_version': 1, 'preparation': str(Path(preparation).resolve()), 'preparation_pin': pin,
        'preparation_manifest_sha256': sha(Path(preparation) / 'manifest.json'),
        'checkpoint_manifest_sha256': prepared['manifest']['checkpoint_manifest_sha256'],
        'execution_contract': prepared['manifest']['future_execution_contract'], 'inference_seed': 418,
        'questions': len(prepared['common_inputs']), 'panels': len(prepared['panels']),
        'physical_requested_sequences': len(prepared['jobs']),
        'logical_requested_sequences': prepared['manifest']['summary']['logical_requested_sequences'],
        'sharing': 'First10 heads shared with top20; physical forwards are not independent arm repetitions',
        'gold_read': False, 'generation_executed': False, 'packing_executed': False,
        'held_out': False, 'synthetic_fixture': synthetic, 'resume_supported': False, 'code': code}


def validate_usage(usage, synthetic):
    require(set(usage) == USAGE_KEYS and usage['synthetic_fixture'] is synthetic, 'Usage fields/profile')
    require(all(integer(usage[key]) for key in ('peak_cuda_allocated_bytes', 'peak_cuda_reserved_bytes', 'peak_process_rss_bytes')),
            'Usage byte counters')
    require(finite(usage['model_load_seconds']) and usage['model_load_seconds'] >= 0
            and isinstance(usage['device'], str) and usage['device'], 'Usage setup time/device')
    require(usage['parameters_dtype'] == 'float32' and usage['attention'] == 'sdpa' and usage['compiled'] is False,
            'Usage execution config')


def make_record(a, prepared, job, raw, synthetic):
    require(isinstance(raw, dict) and set(raw) == RAW_KEYS, 'Raw result fields; no repair permitted')
    record = {'schema_version': 1, 'head': job['head'], 'candidate_id': job['candidate_id'],
        'question_sha256': job['question_sha256'], 'panel_sha256': job['panel_sha256'],
        'checkpoint_manifest_sha256': job['checkpoint_manifest_sha256'], **raw, 'synthetic_fixture': synthetic}
    a.validate_head_record(record, prepared['common_inputs'][job['case_id']], prepared['panels'][job['panel_id']],
                          prepared['manifest']['checkpoint_manifest_sha256'], job, allow_synthetic=synthetic)
    return record


def bundles_for(a, prepared, records):
    bundles, decisions = {}, {}
    jobs = prepared['jobs']
    for offset in range(0, len(jobs), 3):
        group = jobs[offset:offset + 3]
        job = group[0]
        qid = job['case_id']
        bundle = {'common': prepared['common_inputs'][qid], 'panel': prepared['panels'][job['panel_id']],
            'checkpoint_manifest_sha256': job['checkpoint_manifest_sha256'],
            'records': {j['head']: records[j['job_id']] for j in group if j['job_id'] in records},
            'jobs': group, 'failures': {}}
        decision = a.decision_from_records(bundle['common'], bundle['panel'], bundle['checkpoint_manifest_sha256'],
            bundle['records'], group, allow_synthetic=any(r['synthetic_fixture'] for r in bundle['records'].values()))
        bundles.setdefault(qid, []).append(bundle)
        decisions.setdefault(qid, []).append(decision)
    return bundles, decisions


def costs_for(prepared, records, observations):
    per_query = {}
    for qid in prepared['common_inputs']:
        per_query[qid] = {}
        for arm, depth in [('A-OFF', 0), ('A-LAYA-10', 10), ('A-LAYA-20', 20)]:
            requested = [j for j in prepared['jobs'] if j['case_id'] == qid and j['baseline_position'] < depth]
            completed = [j for j in requested if j['job_id'] in records]
            per_query[qid][arm] = {'logical_requested_heads': len(requested), 'forwarded_heads': len(completed),
                'unavailable_heads': len(requested) - len(completed),
                'forward_tokens': sum(records[j['job_id']]['input_tokens'] for j in completed),
                'forward_compute_sum_seconds': sum(records[j['job_id']]['wall_seconds'] for j in completed),
                'forward_call_wall_sum_seconds': sum(observations[j['job_id']]['call_wall_seconds'] for j in completed)}
    arms = {arm: {key: sum(rows[arm][key] for rows in per_query.values()) for key in next(iter(per_query.values()))[arm]}
            for arm in ('A-OFF', 'A-LAYA-10', 'A-LAYA-20')}
    return {'per_query': per_query, 'by_arm': arms,
        'physical_requested_heads': len(prepared['jobs']), 'physical_forwarded_heads': len(records),
        'physical_forward_tokens': sum(record['input_tokens'] for record in records.values()),
        'physical_forward_compute_sum_seconds': sum(record['wall_seconds'] for record in records.values()),
        'physical_forward_call_wall_sum_seconds': sum(row['call_wall_seconds'] for row in observations.values()),
        'logical_requested_heads_sum': sum(row['logical_requested_heads'] for row in arms.values()),
        'money_usd': None, 'online_latency_measured': False,
        'time_scope': 'Sums of persisted head calls; shared physical prefix, not independent repeated executions; setup reported separately'}


def attempt_for(job, index, elapsed):
    return {'attempt_index': index, 'job_id': job['job_id'], 'case_id': job['case_id'],
        'candidate_id': job['candidate_id'], 'head': job['head'], 'input_tokens': job['input_tokens'],
        'input_ids_sha256': job['input_ids_sha256'], 'state': 'requested', 'elapsed_seconds': elapsed}


def run(preparation, pin, output, *, runtime_factory=CudaRuntime, sequence_factory=None):
    started = time.perf_counter()
    preparation, output = Path(preparation).resolve(), Path(output).resolve()
    require(not output.exists(), 'Fresh output required; no resume/retry of prior run')
    a, prepared = import_preparer(preparation, pin)
    authenticated_seconds = time.perf_counter() - started
    synthetic = runtime_factory is not CudaRuntime or sequence_factory is not None
    script = Path(__file__).resolve()
    test = script.parent / 'tests/test_run_legal_applicability_selector.py'
    require(test.is_file(), 'Focused test must be available for code closure')
    code = {RUNNER_NAME: sha(script), TEST_NAME: sha(test)}
    output.mkdir(parents=True)
    for name, path in [(RUNNER_NAME, script), (TEST_NAME, test)]:
        destination = output / 'code' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
    manifest = manifest_for(preparation, pin, prepared, code, synthetic)
    write(output / 'manifest.json', manifest)
    run_hash = digest(manifest)
    states = {j['job_id']: 'not_evaluated' for j in prepared['jobs']}
    records, observations, runtime = {}, {}, None
    attempted, active_job = 0, None
    try:
        token_started = time.perf_counter()
        source = a.iter_sequences(preparation, pin) if sequence_factory is None else sequence_factory(a, prepared)
        sequences = list(source)  # Mandatory complete replay BEFORE runtime/CUDA construction.
        require(len(sequences) == len(prepared['jobs']), 'Sequence factorial')
        for expected, row in zip(prepared['jobs'], sequences, strict=True):
            require(isinstance(row, (tuple, list)) and len(row) == 3 and canonical(row[0]) == canonical(expected), 'Sequence/job binding')
            ids, markers = row[1:]
            if expected['status'] == 'ready':
                require(isinstance(ids, list) and all(integer(n) for n in ids)
                        and len(ids) == expected['input_tokens'] and digest(ids) == expected['input_ids_sha256']
                        and isinstance(markers, list) and len(markers) == len(set(markers)) == 2
                        and all(integer(n) and n < len(ids) for n in markers), 'Checked full sequence differs')
            else:
                require(ids is None and markers is None, 'Unavailable input must never be forwarded')
        tokenizer_seconds = time.perf_counter() - token_started
        runtime = runtime_factory(a, prepared, output)
        with (output / 'attempts.jsonl').open('x') as journal:
            for job, ids, markers in sequences:
                active_job = job
                if job['status'] != 'ready':
                    states[job['job_id']] = 'input_unavailable'
                    continue
                attempt = attempt_for(job, attempted, time.perf_counter() - started)
                journal.write(canonical(attempt) + '\n')
                journal.flush()
                os.fsync(journal.fileno())
                states[job['job_id']] = 'requested'
                attempted += 1
                call_started = time.perf_counter()
                raw = runtime.score(job, ids, markers)
                call_wall = time.perf_counter() - call_started
                try:
                    canonical(raw)
                    raw_json, serialization_error = raw, None
                except (TypeError, ValueError) as error:
                    raw_json, serialization_error = None, str(error)
                observed = {'schema_version': 1, 'job_id': job['job_id'], 'run_hash': run_hash,
                    'raw_json': raw_json, 'raw_repr': repr(raw), 'serialization_error': serialization_error,
                    'call_wall_seconds': call_wall}
                write(output / 'observations' / (job['job_id'] + '.json'), observed)
                observations[job['job_id']] = observed
                record = make_record(a, prepared, job, raw, synthetic)
                write(output / 'records' / (job['job_id'] + '.json'), record)
                records[job['job_id']] = record
                states[job['job_id']] = 'ok'
        usage = runtime.usage()
        validate_usage(usage, synthetic)
        close_started = time.perf_counter()
        closing_runtime = runtime
        runtime = None
        closing_runtime.close()
        close_seconds = time.perf_counter() - close_started
        _, decisions = bundles_for(a, prepared, records)
        costs = costs_for(prepared, records, observations)
        write(output / 'decisions.json', decisions)
        write(output / 'costs.json', costs)
        write(output / 'head-states.json', states)
        write(output / 'usage.json', usage)
        require(sha(script) == code[RUNNER_NAME] and sha(test) == code[TEST_NAME], 'Runner code changed during execution')
        a.load_preparation(preparation, pin)
        write(output / 'completion.json', {'status': 'Verified', 'run_hash': run_hash, 'attempts': attempted,
            'physical_forwarded_heads': len(records), 'input_unavailable_heads': sum(v == 'input_unavailable' for v in states.values()),
            'unattempted_heads': sum(v == 'not_evaluated' for v in states.values()), 'physical_forward_tokens': costs['physical_forward_tokens'],
            'source_auth_seconds': authenticated_seconds, 'tokenizer_preflight_seconds': tokenizer_seconds,
            'close_wall_seconds': close_seconds, 'process_wall_seconds_excluding_final_freeze': time.perf_counter() - started,
            'resource_cleanup_completed': True, 'online_latency_measured': False, 'money_usd': None})
        # The public success freeze does not exist until complete CPU readback passes.
        members = file_map(output)
        write(output / 'readback-membership.json', {'files': members,
            'scope': 'Provisional membership for readback; not a success freeze'})
        _load_run(output, sha(output / 'readback-membership.json'), allow_synthetic=synthetic,
                  freeze_name='readback-membership.json')
        write(output / 'freeze.json', {'files': file_map(output)})
        return sha(output / 'freeze.json')
    except BaseException as error:
        cleanup_error = None
        if runtime is not None:
            try:
                runtime.close()
            except BaseException as close_error:  # noqa: BLE001 -- preserve the primary error and record cleanup failure
                cleanup_error = repr(close_error)
        if active_job is not None and states[active_job['job_id']] == 'requested':
            states[active_job['job_id']] = 'failed'
        write(output / 'head-states.json', states)
        write(output / 'failure.json', {'status': 'Historical', 'type': type(error).__name__, 'message': str(error),
            'traceback': traceback.format_exc(), 'requested_attempts': attempted, 'validated_records': len(records),
            'not_evaluated_heads': sum(v == 'not_evaluated' for v in states.values()), 'cleanup_error': cleanup_error,
            'elapsed_seconds': time.perf_counter() - started, 'warning': 'Journal request is not proof of a persisted successful forward; no resume or automatic retry'})
        raise


def _load_run(root, pin, *, allow_synthetic=False, freeze_name='freeze.json'):
    root = Path(root).resolve()
    require(not any(marker.exists() or marker.is_symlink()
                    for marker in (root / 'failure.json', root / 'rejected-freeze.json')),
            'Failed run cannot be consumed')
    required = ['manifest.json', 'completion.json', 'head-states.json', 'decisions.json', 'costs.json', 'usage.json',
                'attempts.jsonl', 'code/' + RUNNER_NAME, 'code/' + TEST_NAME]
    if freeze_name == 'freeze.json':
        required.append('readback-membership.json')
    files = frozen(root, pin, required, filename=freeze_name)
    manifest, done = read(root / 'manifest.json'), read(root / 'completion.json')
    require(type(manifest['synthetic_fixture']) is bool and (allow_synthetic or manifest['synthetic_fixture'] is False), 'Synthetic run forbidden')
    require(set(manifest['code']) == {RUNNER_NAME, TEST_NAME}
            and all(files.get('code/' + name) == h for name, h in manifest['code'].items())
            and sha(Path(__file__)) == manifest['code'][RUNNER_NAME], 'Runner code binding')
    a, prepared = import_preparer(manifest['preparation'], manifest['preparation_pin'])
    expected_manifest = manifest_for(manifest['preparation'], manifest['preparation_pin'], prepared,
                                     manifest['code'], manifest['synthetic_fixture'])
    require(canonical(manifest) == canonical(expected_manifest), 'Manifest/preparation/source binding')
    run_hash = digest(manifest)
    jobs = prepared['jobs']
    ready = [j for j in jobs if j['status'] == 'ready']
    lines = (root / 'attempts.jsonl').read_text().splitlines()
    attempts = [loads(line) for line in lines]
    require(len(attempts) == len(ready), 'Attempt factorial')
    previous = 0.0
    for index, (attempt, job) in enumerate(zip(attempts, ready, strict=True)):
        elapsed = attempt.get('elapsed_seconds')
        require(finite(elapsed) and elapsed >= previous, 'Attempt elapsed order')
        require(canonical(attempt) == canonical(attempt_for(job, index, elapsed)), 'Attempt job/identity/types')
        previous = elapsed
    records, observations, states = {}, {}, {}
    expected_record_names, expected_observation_names = set(), set()
    for job in jobs:
        jid = job['job_id']
        if job['status'] != 'ready':
            states[jid] = 'input_unavailable'
            continue
        rn, on = f'records/{jid}.json', f'observations/{jid}.json'
        expected_record_names.add(rn)
        expected_observation_names.add(on)
        require({rn, on} <= files.keys(), 'Head raw/record not a frozen member')
        record, observed = read(root / rn), read(root / on)
        require(set(observed) == {'schema_version', 'job_id', 'run_hash', 'raw_json', 'raw_repr', 'serialization_error', 'call_wall_seconds'}
                and type(observed['schema_version']) is int and observed['schema_version'] == 1
                and observed['job_id'] == jid and observed['run_hash'] == run_hash and observed['serialization_error'] is None
                and observed['raw_repr'] == repr(observed['raw_json']) and finite(observed['call_wall_seconds'])
                and observed['call_wall_seconds'] >= 0, 'Observable raw/identity/timing differs')
        expected_record = make_record(a, prepared, job, observed['raw_json'], manifest['synthetic_fixture'])
        require(expected_record['wall_seconds'] <= observed['call_wall_seconds'], 'Forward compute exceeds measured call wall')
        require(canonical(record) == canonical(expected_record), 'Record differs from raw observation')
        records[jid], observations[jid], states[jid] = record, observed, 'ok'
    for prefix, expected in [('records', expected_record_names), ('observations', expected_observation_names)]:
        actual = {p.relative_to(root).as_posix() for p in (root / prefix).glob('*.json')}
        require(actual == expected and {n for n in files if n.startswith(prefix + '/')} == expected, 'Unexpected raw/record members')
    require(canonical(read(root / 'head-states.json')) == canonical(states), 'Head states differ')
    bundles, decisions = bundles_for(a, prepared, records)
    costs = costs_for(prepared, records, observations)
    require(canonical(read(root / 'decisions.json')) == canonical(decisions), 'Decisions not rederived from raw records')
    require(canonical(read(root / 'costs.json')) == canonical(costs), 'Costs differ from persisted heads/denominators')
    usage = read(root / 'usage.json')
    validate_usage(usage, manifest['synthetic_fixture'])
    if not manifest['synthetic_fixture']:
        require({'checkpoint-load.json', 'gpu-preflight.json'} <= files.keys(), 'Model load provenance missing')
        setup = read(root / 'checkpoint-load.json')
        require(set(setup) == {'original_files', 'normalized_files', 'changed_files', 'original_checkpoint_untouched', 'synthetic_fixture'}
                and setup['synthetic_fixture'] is False and setup['original_checkpoint_untouched'] is True
                and setup['original_files'] == prepared['inputs']['checkpoint_manifest']['files'], 'Checkpoint provenance differs')
        local = root / 'checkpoint-copy'
        original = Path(prepared['inputs']['checkpoint_manifest']['root'])
        changed = validate_normalization(setup['original_files'], setup['normalized_files'],
            read(original / 'tokenizer/tokenizer_config.json'), read(local / 'tokenizer/tokenizer_config.json'))
        require(setup['changed_files'] == changed, 'Private checkpoint mutation list')
        require(file_map(local) == setup['normalized_files'], 'Private checkpoint bytes differ')
        require(all(files.get('checkpoint-copy/' + name) == h for name, h in setup['normalized_files'].items()), 'Private copy not frozen')
        gpu = read(root / 'gpu-preflight.json')
        validate_gpu_preflight(gpu)
    expected_done = {'status', 'run_hash', 'attempts', 'physical_forwarded_heads', 'input_unavailable_heads', 'unattempted_heads',
        'physical_forward_tokens', 'source_auth_seconds', 'tokenizer_preflight_seconds', 'close_wall_seconds',
        'process_wall_seconds_excluding_final_freeze', 'resource_cleanup_completed', 'online_latency_measured', 'money_usd'}
    require(set(done) == expected_done and done['status'] == 'Verified' and done['run_hash'] == run_hash
            and done['resource_cleanup_completed'] is True and done['online_latency_measured'] is False and done['money_usd'] is None,
            'Completion status/binding')
    counters = {'attempts': len(ready), 'physical_forwarded_heads': len(records),
        'input_unavailable_heads': len(jobs) - len(ready), 'unattempted_heads': 0, 'physical_forward_tokens': costs['physical_forward_tokens']}
    require(all(integer(done[k]) and done[k] == n for k, n in counters.items()), 'Completion counters/types')
    require(all(finite(done[key]) and done[key] >= 0 for key in ('source_auth_seconds', 'tokenizer_preflight_seconds',
        'close_wall_seconds', 'process_wall_seconds_excluding_final_freeze')), 'Completion times')
    require(done['process_wall_seconds_excluding_final_freeze'] >= done['source_auth_seconds'] + done['tokenizer_preflight_seconds']
            + done['close_wall_seconds'] + usage['model_load_seconds'] + costs['physical_forward_call_wall_sum_seconds']
            and done['process_wall_seconds_excluding_final_freeze'] >= previous,
            'Elapsed time cannot be smaller than disjoint measured phases')
    return {'prepared': prepared, 'bundles': bundles, 'decisions': decisions, 'manifest': manifest, 'costs': costs}


def load_run(root, pin, *, allow_synthetic=False):
    """Packing adapter; complete readback/rederivation without torch/CUDA imports."""
    return _load_run(root, pin, allow_synthetic=allow_synthetic)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    run_parser = sub.add_parser('run')
    run_parser.add_argument('--preparation', type=Path, required=True)
    run_parser.add_argument('--pin', required=True)
    run_parser.add_argument('--output', type=Path, required=True)
    inspect_parser = sub.add_parser('inspect')
    inspect_parser.add_argument('--root', type=Path, required=True)
    inspect_parser.add_argument('--pin', required=True)
    prepared_parser = sub.add_parser('inspect-preparation')
    prepared_parser.add_argument('--preparation', type=Path, required=True)
    prepared_parser.add_argument('--pin', required=True)
    args = parser.parse_args()
    if args.command == 'run':
        print(run(args.preparation, args.pin, args.output))
    elif args.command == 'inspect':
        result = load_run(args.root, args.pin)
        print(canonical({'queries': len(result['bundles']), 'costs': {k: v for k, v in result['costs'].items() if k != 'per_query'}}))
    else:
        _, prepared = import_preparer(args.preparation, args.pin)
        print(canonical({'summary': prepared['manifest']['summary'], 'model_execution': False, 'torch_imported': 'torch' in sys.modules}))


if __name__ == '__main__':
    main()
