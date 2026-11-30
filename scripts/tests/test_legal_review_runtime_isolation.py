import hashlib
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest
from legal_review_runtime_isolation import authenticate_runtime, execute_validator


def seal(root):
    files = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in root.rglob('*') if p.is_file() and p.name != 'freeze.json'}
    path = root / 'freeze.json'
    path.write_text(json.dumps({'files': files}))
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def runtime(tmp_path):
    root = tmp_path / 'runtime'
    scripts = root / 'code/scripts'
    scripts.mkdir(parents=True)
    (scripts / 'approved_version.py').write_text("VALUE = 'frozen-original'\n")
    validator = tmp_path / 'validator.py'
    validator.write_text('''import os
import sys
import approved_version
def _load_complete_local(*args):
    return {'rows': {('q', 'arm', 0): {'version': approved_version.VALUE}},
            'isolated': bool(sys.flags.isolated), 'cuda': os.environ.get('CUDA_VISIBLE_DEVICES'),
            'arguments': [str(v) for v in args]}
''')
    return root, seal(root), validator


def execute(runtime):
    root, pin, validator = runtime
    return execute_validator(root, pin, validator, ['R', '/prep', 'prep-pin', '/replay', 'replay-pin'])


def test_approved_version_not_parent_cached_module_or_pythonpath(runtime, tmp_path, monkeypatch):
    fake = ModuleType('approved_version')
    fake.VALUE = 'polluted-parent'
    monkeypatch.setitem(sys.modules, 'approved_version', fake)
    other = tmp_path / 'injected'
    other.mkdir()
    (other / 'approved_version.py').write_text("VALUE='polluted-env'\n")
    monkeypatch.setenv('PYTHONPATH', str(other))
    result = execute(runtime)
    assert result['rows']['q', 'arm', 0]['version'] == 'frozen-original'
    assert result['isolated'] is True and result['cuda'] == ''
    assert result['arguments'] == ['R', '/prep', 'prep-pin', '/replay', 'replay-pin']
    assert result['validation_runtime']['pin'] == runtime[1]
    assert not list((runtime[0] / 'code').rglob('*.pyc'))


@pytest.mark.parametrize('defect', ['pin', 'modified', 'extra', 'broken_symlink', 'escaping_member'])
def test_runtime_rejects_unknown_or_changed_code_before_import(runtime, tmp_path, defect):
    root, pin, validator = runtime
    if defect == 'pin':
        pin = '0' * 64
    elif defect == 'modified':
        (root / 'code/scripts/approved_version.py').write_text("raise RuntimeError('never execute')")
    elif defect == 'extra':
        (root / 'code/scripts/unknown.py').write_text('x=1')
    elif defect == 'broken_symlink':
        (root / 'code/scripts/unknown.py').symlink_to(tmp_path / 'absent')
    else:
        outside = tmp_path / 'outside.py'
        outside.write_text('x=1')
        freeze = root / 'freeze.json'
        body = json.loads(freeze.read_text())
        body['files']['../outside.py'] = hashlib.sha256(outside.read_bytes()).hexdigest()
        freeze.write_text(json.dumps(body))
        pin = hashlib.sha256(freeze.read_bytes()).hexdigest()
    with pytest.raises(ValueError):
        execute((root, pin, validator))


def test_runtime_changed_during_reader_is_rejected(runtime):
    root, pin, validator = runtime
    text = validator.read_text().replace("return {'rows':", "from pathlib import Path\n    Path(approved_version.__file__).with_name('added.py').write_text('x=1')\n    return {'rows':")
    validator.write_text(text)
    with pytest.raises(ValueError, match='Isolated source validation failed'):
        execute((root, pin, validator))


def test_invalid_response_key_cannot_cross_isolation_boundary(runtime):
    root, pin, validator = runtime
    validator.write_text(validator.read_text().replace("('q', 'arm', 0)", "('q', 'arm', False)"))
    with pytest.raises(ValueError, match='response key malformed'):
        execute((root, pin, validator))


def test_empty_code_membership_is_not_an_approved_runtime(tmp_path):
    (tmp_path / 'note.txt').write_text('metadata without code')
    with pytest.raises(ValueError, match='Uncommitted'):
        authenticate_runtime(tmp_path, seal(tmp_path))


@pytest.mark.parametrize('family,target', [('R', 'pilot240-neural-rank-response-r6-export-v1'),
                                            ('A', 'pilot240-applicability-response-runtime-v4')])
def test_public_reader_dispatches_fixed_family_runtime_without_reusing_imports(monkeypatch, family, target):
    import legal_neural_response_review_context as context
    calls = []
    monkeypatch.setattr(context, 'execute_validator', lambda *args: calls.append(args) or {'rows': {}})
    context.load_complete(family, Path('/prep'), 'prep-pin', Path('/replay'), 'replay-pin')
    assert calls[0][0].name == target
    assert calls[0][1] == context.APPROVED_RUNTIMES[family][1]
    assert calls[0][3][0] == family
    with pytest.raises(ValueError):
        context.load_complete('unknown', Path('/prep'), 'pin', Path('/run'), 'pin')


@pytest.fixture
def backend_runtime(runtime, tmp_path):
    root, _, _ = runtime
    generation = root / 'code/backend/atenex_nova/legal_evidence'
    generation.mkdir(parents=True)
    (generation / '__init__.py').write_text('')
    (generation / 'models.py').write_text("VALUE = 'generation-original'\n")
    review = tmp_path / 'review/code'
    scripts = review / 'scripts'; scripts.mkdir(parents=True)
    backend = review / 'backend/atenex_nova'
    for name in ('__init__.py', 'domain/__init__.py', 'domain/services/__init__.py'):
        path = backend / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text('')
    (backend / 'domain/services/quote_anchor.py').write_text("VALUE = 'frozen-anchor'\n")
    # A different review model must not supersede the approved generation model.
    (backend / 'legal_evidence').mkdir()
    (backend / 'legal_evidence/__init__.py').write_text('')
    (backend / 'legal_evidence/models.py').write_text("VALUE='wrong-review-model'\n")
    validator = scripts / 'validator.py'
    validator.write_text('''from atenex_nova.legal_evidence import models
from atenex_nova.domain.services import quote_anchor
def _load_complete_local(*args):
    return {'rows': {('q', 'arm', 0): {'model': models.VALUE, 'anchor': quote_anchor.VALUE}},
            'model_file': models.__file__, 'anchor_file': quote_anchor.__file__}
''')
    return root, seal(root), validator


def test_generation_models_and_review_anchor_have_explicit_frozen_origins(backend_runtime):
    root, _, validator = backend_runtime
    result = execute(backend_runtime)
    assert result['rows']['q', 'arm', 0] == {'model': 'generation-original', 'anchor': 'frozen-anchor'}
    assert Path(result['model_file']).is_relative_to(root / 'code/backend')
    assert Path(result['anchor_file']).is_relative_to(validator.parent.parent / 'backend')
    assert len(result['backend_source_binding']['supplement']) == 4


def test_review_anchor_is_pinned_even_when_generation_contains_another_domain(backend_runtime):
    root, _, validator = backend_runtime
    backend = root / 'code/backend/atenex_nova'
    for name in ('domain/__init__.py', 'domain/services/__init__.py'):
        path = backend / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('')
    (backend / 'domain/services/quote_anchor.py').write_text("VALUE='wrong-generation-anchor'\n")
    result = execute((root, seal(root), validator))
    assert result['rows']['q', 'arm', 0] == {'model': 'generation-original', 'anchor': 'frozen-anchor'}
    assert Path(result['anchor_file']).is_relative_to(validator.parent.parent / 'backend')


def test_missing_backend_supplement_cannot_fall_back_to_editable_checkout(backend_runtime):
    _, _, validator = backend_runtime
    (validator.parent.parent / 'backend/atenex_nova/domain/services/quote_anchor.py').unlink()
    with pytest.raises(FileNotFoundError):
        execute(backend_runtime)


def test_backend_changed_during_validation_is_rejected(backend_runtime):
    _, _, validator = backend_runtime
    validator.write_text(validator.read_text().replace("return {'rows':", "from pathlib import Path\n    Path(quote_anchor.__file__).write_text('changed')\n    return {'rows':"))
    with pytest.raises(ValueError, match='Backend supplement changed during validation'):
        execute(backend_runtime)


def test_backend_module_origin_outside_bound_roots_rejected(backend_runtime):
    _, _, validator = backend_runtime
    validator.write_text(validator.read_text().replace("return {'rows':", "models.__file__='/outside/live/models.py'\n    return {'rows':"))
    with pytest.raises(ValueError, match='outside frozen sources'):
        execute(backend_runtime)


def test_code_closure_includes_quote_anchor_and_regular_package_initializers():
    import prepare_legal_neural_response_reviews as prepare
    from pack_legal_pilot_baselines import code_closure
    files = {p.relative_to(Path(prepare.__file__).parents[1]).as_posix()
             for p in code_closure(Path(prepare.__file__))}
    assert {'backend/atenex_nova/' + p for p in (
        '__init__.py', 'domain/__init__.py', 'domain/services/__init__.py',
        'domain/services/quote_anchor.py')} <= files
