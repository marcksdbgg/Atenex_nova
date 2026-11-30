"""Read a completed run using its approved generation runtime in a fresh interpreter."""

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

BACKEND_SUPPLEMENT = ('__init__.py', 'domain/__init__.py', 'domain/services/__init__.py',
                      'domain/services/quote_anchor.py')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def authenticate_runtime(root, pin):
    root = Path(root).resolve()
    if sha(root / 'freeze.json') != pin:
        raise ValueError('Approved generation runtime pin differs')
    members = json.loads((root / 'freeze.json').read_text())['files']
    if not isinstance(members, dict) or not members:
        raise ValueError('Empty runtime membership')
    for name, expected in members.items():
        path = root / name
        if Path(name).is_absolute() or not path.resolve().is_relative_to(root) or sha(path) != expected:
            raise ValueError('Generation runtime member changed or escaped')
    code = root / 'code'
    paths = list(code.rglob('*'))
    if any(p.is_symlink() for p in paths):
        raise ValueError('Runtime code symlinks are not approved')
    actual = {p.relative_to(root).as_posix() for p in paths if p.is_file()}
    expected = {n for n in members if n.startswith('code/')}
    if not expected or actual != expected:
        raise ValueError('Uncommitted generation runtime code')
    return root


def execute_validator(runtime, runtime_pin, validator, arguments):
    runtime = authenticate_runtime(runtime, runtime_pin)
    validator = Path(validator).resolve()
    payload = {'runtime': str(runtime), 'runtime_pin': runtime_pin,
               'validator': str(validator), 'validator_sha256': sha(validator),
               'arguments': [str(v) for v in arguments]}
    backend = validator.parent.parent / 'backend/atenex_nova'
    payload['backend_supplement'] = {}
    if backend.exists():
        for name in BACKEND_SUPPLEMENT:
            path = backend / name
            if path.is_symlink() or not path.resolve().is_relative_to(backend.resolve()):
                raise ValueError('Backend supplement escaped')
            payload['backend_supplement'][name] = sha(path)
    command = [sys.executable, '-I', '-B', str(Path(__file__).resolve()), json.dumps(payload)]
    env = {**os.environ, 'CUDA_VISIBLE_DEVICES': '', 'HF_HUB_OFFLINE': '1',
           'TRANSFORMERS_OFFLINE': '1', 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1',
           'TOKENIZERS_PARALLELISM': 'false'}
    started = time.perf_counter()
    process = subprocess.run(command, env=env, capture_output=True, text=True, timeout=1800, check=False)
    if process.returncode:
        raise ValueError('Isolated source validation failed: ' + process.stderr[-4000:])
    body = json.loads(process.stdout)
    rows = body.pop('serialized_rows')
    body['rows'] = {}
    for item in rows:
        key = item['key']
        if (not isinstance(key, list) or len(key) != 3
                or any(not isinstance(v, str) for v in key[:2]) or type(key[2]) is not int
                or tuple(key) in body['rows']):
            raise ValueError('Isolated response key malformed or duplicated')
        body['rows'][tuple(key)] = item['value']
    body['validation_runtime'] = {'root': str(runtime), 'pin': runtime_pin,
                                  'wall_seconds': time.perf_counter() - started,
                                  'python_isolated': True, 'cuda_hidden': True}
    return body


def bind_backend(runtime, validator, supplement):
    """Use generation legal models and explicit review anchor code, never editable installs."""
    if not supplement:
        return []  # Minimal validators without backend imports are used in unit fixtures.
    if set(supplement) != set(BACKEND_SUPPLEMENT):
        raise ValueError('Incomplete backend supplement')
    review = validator.parent.parent / 'backend/atenex_nova'
    generation = runtime / 'code/backend/atenex_nova'
    if not (generation / 'legal_evidence/__init__.py').is_file():
        raise ValueError('Generation legal backend missing')
    for name, expected in supplement.items():
        path = review / name
        if path.is_symlink() or not path.resolve().is_relative_to(review.resolve()) or sha(path) != expected:
            raise ValueError('Backend supplement changed or escaped')
    if 'atenex_nova' in sys.modules:
        raise ValueError('Backend imported before isolation binding')
    spec = importlib.util.spec_from_file_location('atenex_nova', review / '__init__.py',
        submodule_search_locations=[str(generation), str(review)])
    if spec is None or spec.loader is None:
        raise ValueError('Cannot bind backend package')
    package = importlib.util.module_from_spec(spec)
    sys.modules['atenex_nova'] = package
    spec.loader.exec_module(package)
    # New generation runtimes may also contain domain/quote_anchor. The review
    # contract deliberately uses its own authenticated anchor implementation;
    # generation legal models continue to resolve from the generation tree.
    for name, relative in [('atenex_nova.domain', 'domain'),
                           ('atenex_nova.domain.services', 'domain/services')]:
        if name in sys.modules:
            raise ValueError('Review domain imported before explicit binding')
        directory = review / relative
        domain_spec = importlib.util.spec_from_file_location(name, directory / '__init__.py',
            submodule_search_locations=[str(directory)])
        if domain_spec is None or domain_spec.loader is None:
            raise ValueError('Cannot bind review domain package')
        domain_package = importlib.util.module_from_spec(domain_spec)
        sys.modules[name] = domain_package
        domain_spec.loader.exec_module(domain_package)
        parent_name, _, child_name = name.rpartition('.')
        setattr(sys.modules[parent_name], child_name, domain_package)
    return [generation.resolve(), review.resolve()]


def verify_backend_origins(roots):
    if not roots:
        return
    for name, module in list(sys.modules.items()):
        if name == 'atenex_nova' or name.startswith('atenex_nova.'):
            source = getattr(module, '__file__', None)
            if not source or not any(Path(source).resolve().is_relative_to(root) for root in roots):
                raise ValueError('Backend module loaded outside frozen sources: ' + name)


def child(payload):
    # Recheck before importing either validator or generation code. -I excludes
    # caller PYTHONPATH/current directory; -B keeps pinned code trees unchanged.
    runtime = authenticate_runtime(Path(payload['runtime']), payload['runtime_pin'])
    validator = Path(payload['validator'])
    if sha(validator) != payload['validator_sha256']:
        raise ValueError('Review validator changed during dispatch')
    roots = bind_backend(runtime, validator, payload.get('backend_supplement', {}))
    sys.path[:0] = [str(runtime / 'code/scripts'), str(validator.parent)]
    spec = importlib.util.spec_from_file_location('_isolated_legal_response_validator', validator)
    if spec is None or spec.loader is None:
        raise ValueError('Cannot load pinned review validator')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    family, preparation, prep_pin, replay, replay_pin = payload['arguments']
    body = module._load_complete_local(family, Path(preparation), prep_pin, Path(replay), replay_pin)
    body['serialized_rows'] = [{'key': list(key), 'value': row} for key, row in body.pop('rows').items()]
    authenticate_runtime(runtime, payload['runtime_pin'])
    if sha(validator) != payload['validator_sha256']:
        raise ValueError('Review validator changed during validation')
    verify_backend_origins(roots)
    if roots:
        review = roots[1]
        for name, expected in payload['backend_supplement'].items():
            if sha(review / name) != expected:
                raise ValueError('Backend supplement changed during validation')
        body['backend_source_binding'] = {'generation_root': str(roots[0]),
            'review_root': str(review), 'supplement': payload['backend_supplement']}
    print(json.dumps(body, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    child(json.loads(sys.argv[1]))
