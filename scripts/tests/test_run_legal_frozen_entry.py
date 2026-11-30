import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def seal(root):
    body = {'files': {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in root.rglob('*') if p.is_file() and p.name != 'freeze.json'}}
    path = root / 'freeze.json'; path.write_text(json.dumps(body))
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def bundle(tmp_path):
    runtime, supplement = tmp_path / 'runtime', tmp_path / 'supplement'
    files = {
        runtime / 'code/scripts/entry.py': '''import json,sys
from atenex_nova.legal_evidence import models
from atenex_nova.domain.services import quote_anchor
print(json.dumps({'value':models.VALUE,'quote':quote_anchor.VALUE,'args':sys.argv[1:]}))
''',
        runtime / 'code/backend/atenex_nova/legal_evidence/__init__.py': '',
        runtime / 'code/backend/atenex_nova/legal_evidence/models.py': "VALUE='frozen-generation'",
        supplement / 'code/scripts/legal_neural_response_review_context.py': '# layout anchor',
        supplement / 'code/backend/atenex_nova/__init__.py': '',
        supplement / 'code/backend/atenex_nova/domain/__init__.py': '',
        supplement / 'code/backend/atenex_nova/domain/services/__init__.py': '',
        supplement / 'code/backend/atenex_nova/domain/services/quote_anchor.py': "VALUE='frozen-quote'",
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text)
    return runtime, seal(runtime), supplement, seal(supplement), tmp_path / 'receipt.json'


def run(bundle, entry='entry.py', isolated=True):
    runtime, pin, supplement, spin, receipt = bundle
    scripts = Path(__file__).resolve().parents[1]
    bootstrap = 'import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_module("run_legal_frozen_entry",run_name="__main__")'
    return subprocess.run([sys.executable, *(['-I', '-B'] if isolated else []), '-c', bootstrap,
        str(scripts), '--runtime', str(runtime), '--runtime-pin', pin,
        '--supplement', str(supplement), '--supplement-pin', spin, '--receipt', str(receipt),
        '--entry', entry, '--', '--example', 'with spaces'],
        capture_output=True, text=True, check=False, env={**os.environ, 'CUDA_VISIBLE_DEVICES': ''})


def test_entry_and_import_receipts_use_frozen_paths(bundle):
    result = run(bundle)
    assert result.returncode == 0, result.stderr
    body = json.loads(result.stdout)
    assert body == {'value': 'frozen-generation', 'quote': 'frozen-quote', 'args': ['--example', 'with spaces']}
    receipt = json.loads(bundle[-1].with_name('receipt-imports.json').read_text())
    assert receipt['source_bindings_verified']
    assert receipt['imports']['atenex_nova.legal_evidence.models']['path'].startswith(str(bundle[0]))
    assert receipt['imports']['atenex_nova.domain.services.quote_anchor']['path'].startswith(str(bundle[2]))
    assert not list(bundle[0].rglob('*.pyc'))


@pytest.mark.parametrize('defect', ['runtime', 'supplement', 'entry_path', 'existing_receipt', 'broken_receipt', 'without_isolation'])
def test_unsafe_or_changed_inputs_rejected_before_entry(bundle, defect):
    entry, isolated = 'entry.py', True
    if defect == 'runtime':
        (bundle[0] / 'code/scripts/entry.py').write_text('raise Exception("untrusted")')
    elif defect == 'supplement':
        (bundle[2] / 'code/backend/atenex_nova/domain/services/quote_anchor.py').write_text('changed')
    elif defect == 'entry_path':
        entry = '../entry.py'
    elif defect == 'existing_receipt':
        bundle[-1].write_text('preserve')
    elif defect == 'broken_receipt':
        bundle[-1].symlink_to(bundle[-1].with_name('absent'))
    else:
        isolated = False
    result = run(bundle, entry, isolated)
    assert result.returncode != 0 and not result.stdout
    assert not bundle[-1].with_name('receipt-imports.json').exists()


def test_failed_entry_keeps_start_and_import_binding_without_success_claim(bundle):
    runtime, _, supplement, spin, receipt = bundle
    (runtime / 'code/scripts/entry.py').write_text('raise RuntimeError("fixture failure")')
    result = run((runtime, seal(runtime), supplement, spin, receipt))
    assert result.returncode != 0 and 'fixture failure' in result.stderr
    assert json.loads(receipt.read_text())['status'] == 'started'
    assert json.loads(receipt.with_name('receipt-imports.json').read_text())['source_bindings_verified']


def test_standalone_entry_without_backend_can_execute(bundle):
    runtime, _, supplement, spin, receipt = bundle
    shutil.rmtree(runtime / 'code/backend')
    (runtime / 'code/scripts/entry.py').write_text('print("standalone")')
    result = run((runtime, seal(runtime), supplement, spin, receipt))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == 'standalone'
    assert json.loads(receipt.read_text())['backend_policy'] == 'standalone_backend_submodules_forbidden'


@pytest.mark.parametrize('module', ['atenex_nova.legal_evidence.models',
                                   'atenex_nova.domain.services.quote_anchor'])
def test_standalone_cannot_borrow_backend_from_supplement_or_editable_install(bundle, module):
    runtime, _, supplement, spin, receipt = bundle
    shutil.rmtree(runtime / 'code/backend')
    (runtime / 'code/scripts/entry.py').write_text(f'__import__({module!r})')
    result = run((runtime, seal(runtime), supplement, spin, receipt))
    assert result.returncode != 0 and 'ModuleNotFoundError' in result.stderr
    assert not result.stdout


@pytest.mark.parametrize('broken_link', [False, True])
def test_orphan_import_receipt_rejected_before_entry_or_start_receipt(bundle, broken_link):
    receipt = bundle[-1]
    imports = receipt.with_name('receipt-imports.json')
    if broken_link:
        imports.symlink_to(imports.with_name('absent'))
    else:
        imports.write_text('preserve original')
    result = run(bundle)
    assert result.returncode != 0 and 'Preserve bootstrap receipt' in result.stderr
    assert not result.stdout
    assert not receipt.exists()
