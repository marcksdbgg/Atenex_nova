"""Execute a frozen experiment with explicit backend package provenance."""

import argparse
import importlib.util
import json
import runpy
import sys
from pathlib import Path

from legal_review_runtime_isolation import (
    BACKEND_SUPPLEMENT,
    authenticate_runtime,
    bind_backend,
    sha,
    verify_backend_origins,
)


def execute(runtime, runtime_pin, supplement, supplement_pin, entry, arguments, receipt):
    if not sys.flags.isolated or not sys.dont_write_bytecode:
        raise ValueError('Frozen execution requires Python -I -B')
    runtime = authenticate_runtime(runtime, runtime_pin)
    supplement = authenticate_runtime(supplement, supplement_pin)
    if Path(entry).name != entry or not entry.endswith('.py'):
        raise ValueError('Frozen script basename required')
    script = runtime / 'code/scripts' / entry
    members = json.loads((runtime / 'freeze.json').read_text())['files']
    if 'code/scripts/' + entry not in members:
        raise ValueError('Entry is not a frozen runtime member')
    completion = receipt.with_name(receipt.stem + '-imports.json')
    if any(path.exists() or path.is_symlink() for path in (receipt, completion)):
        raise FileExistsError('Preserve bootstrap receipt')
    validator = supplement / 'code/scripts/legal_neural_response_review_context.py'
    if 'code/scripts/legal_neural_response_review_context.py' not in json.loads(
            (supplement / 'freeze.json').read_text())['files']:
        raise ValueError('Supplement lacks review binding layout')
    backend = supplement / 'code/backend/atenex_nova'
    hashes = {name: sha(backend / name) for name in BACKEND_SUPPLEMENT}
    generation_backend = runtime / 'code/backend/atenex_nova'
    if (generation_backend / 'legal_evidence/__init__.py').is_file():
        roots = bind_backend(runtime, validator, hashes)
        backend_policy = 'generation_models_with_review_anchor_supplement'
    else:
        # Standalone rank inference has no backend dependency. Bind an empty
        # package search path so an unexpected import cannot reach an editable
        # installation or borrow models from the review supplement.
        if 'atenex_nova' in sys.modules:
            raise ValueError('Backend imported before isolation binding')
        spec = importlib.util.spec_from_file_location('atenex_nova', backend / '__init__.py',
            submodule_search_locations=[])
        if spec is None or spec.loader is None:
            raise ValueError('Cannot bind standalone backend guard')
        # spec_from_file_location fills an empty search list with the file's
        # directory; clear it explicitly after spec construction.
        spec.submodule_search_locations = []
        package = importlib.util.module_from_spec(spec)
        sys.modules['atenex_nova'] = package
        spec.loader.exec_module(package)
        roots = [backend.resolve()]
        backend_policy = 'standalone_backend_submodules_forbidden'
    receipt.parent.mkdir(parents=True, exist_ok=True)
    start = {'runtime': str(runtime), 'runtime_pin': runtime_pin,
        'supplement': str(supplement), 'supplement_pin': supplement_pin,
        'entry': entry, 'entry_sha256': sha(script), 'arguments': arguments,
        'backend_supplement': hashes, 'backend_policy': backend_policy, 'status': 'started'}
    with receipt.open('x') as stream:
        stream.write(json.dumps(start, indent=2) + '\n')
    sys.path.insert(0, str(runtime / 'code/scripts'))
    sys.argv = [str(script), *arguments]
    try:
        runpy.run_path(str(script), run_name='__main__')
    finally:
        # The start receipt remains evidence of an interrupted or failed attempt.
        authenticate_runtime(runtime, runtime_pin)
        authenticate_runtime(supplement, supplement_pin)
        verify_backend_origins(roots)
        imports = {name: {'path': str(Path(module.__file__).resolve()), 'sha256': sha(Path(module.__file__))}
            for name, module in list(sys.modules.items())
            if name == 'atenex_nova' or name.startswith('atenex_nova.')}
        with completion.open('x') as stream:
            stream.write(json.dumps({'source_bindings_verified': True, 'imports': imports}, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('runtime', 'supplement', 'receipt'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('runtime-pin', 'supplement-pin', 'entry'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    tail = args.arguments[1:] if args.arguments[:1] == ['--'] else args.arguments
    execute(args.runtime, args.runtime_pin, args.supplement, args.supplement_pin,
            args.entry, tail, args.receipt)
