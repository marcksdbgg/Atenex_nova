"""Native stream retention and fail-closed input states without real engines."""

import hashlib
import json
import socket
import subprocess
from types import SimpleNamespace

import pytest
import run_legal_extraction_arm as worker

PDF = b'%PDF-fixture-only\n'
PDF_SHA = hashlib.sha256(PDF).hexdigest()


def run(tmp_path, monkeypatch, *, engine='poppler', pin=PDF_SHA):
    monkeypatch.setattr(worker, 'RESEARCH_ROOT', tmp_path)
    monkeypatch.setattr(worker, '_verify_bindings', lambda engine: [])
    return worker.run_arm(engine, PDF, pin, tmp_path / 'observation', anchor_id='a' * 64)


def fake_command(monkeypatch, stdout_bytes=b'25-A no\n', *, returncode=0, timeout=False, missing=False):
    def execute(argv, *, input, stdout, stderr, **kwargs):
        assert input == PDF and kwargs['shell'] is False and kwargs['check'] is False
        if missing:
            raise FileNotFoundError('native executable unavailable')
        stdout.write(stdout_bytes)
        stderr.write(b'native diagnostic\n')
        if timeout:
            raise subprocess.TimeoutExpired(argv, kwargs['timeout'])
        return SimpleNamespace(returncode=returncode)
    monkeypatch.setattr(worker.subprocess, 'run', execute)


def test_input_mismatch_is_retained_before_any_backend_or_native_process(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Backend must not run on a changed adapted PDF')
    monkeypatch.setattr(worker, '_poppler', forbidden)
    result = run(tmp_path, monkeypatch, pin='0' * 64)
    assert result['technical_outcome'] == 'input_integrity_failure'
    assert result['serialization_usable'] is False
    assert result['native_file'] is None
    assert (tmp_path / 'observation/freeze.json').is_file()


def test_success_retains_exact_native_stdout_and_stderr_before_observation(tmp_path, monkeypatch):
    fake_command(monkeypatch)
    result = run(tmp_path, monkeypatch)
    out = tmp_path / 'observation'
    assert result['technical_outcome'] == 'ok' and result['serialization_usable']
    assert (out / 'native.txt').read_bytes() == (out / 'poppler-stdout.bin').read_bytes() == b'25-A no\n'
    assert (out / 'poppler-stderr.bin').read_bytes() == b'native diagnostic\n'
    launch = json.loads((out / 'poppler-launch.json').read_bytes())
    assert launch['automatic_retry'] is False and launch['native_stdout_file'] == 'native.txt'
    command = json.loads((out / 'poppler-command.json').read_bytes())
    assert command['spawn_confirmed'] and command['stdout_bytes_retained'] == 8
    files = json.loads((out / 'freeze.json').read_bytes())['files']
    assert all(hashlib.sha256((out / name).read_bytes()).hexdigest() == pin for name, pin in files.items())


def test_successful_empty_export_is_observed_empty_not_missing(tmp_path, monkeypatch):
    fake_command(monkeypatch, b'\x0c\n')
    result = run(tmp_path, monkeypatch)
    assert result['technical_outcome'] == 'ok_empty' and result['serialization_usable']


@pytest.mark.parametrize('partial', [b'', b'partial observed text'])
def test_timeout_retains_partial_stream_but_does_not_credit_preallocated_empty_file(tmp_path, monkeypatch, partial):
    fake_command(monkeypatch, partial, timeout=True)
    result = run(tmp_path, monkeypatch)
    assert result['technical_outcome'] == 'timeout'
    assert result['serialization_usable'] == bool(partial)
    assert (tmp_path / 'observation/native.txt').read_bytes() == partial
    assert json.loads((tmp_path / 'observation/poppler-command.json').read_bytes())['timed_out']


def test_missing_binary_is_integrity_failure_and_opened_output_is_not_observed_text(tmp_path, monkeypatch):
    fake_command(monkeypatch, missing=True)
    result = run(tmp_path, monkeypatch)
    assert result['technical_outcome'] == 'input_integrity_failure'
    assert result['serialization_usable'] is False
    command = json.loads((tmp_path / 'observation/poppler-command.json').read_bytes())
    assert command['spawn_confirmed'] is False and command['stdout_bytes_retained'] == 0


def test_invalid_native_utf8_is_retained_without_replacement(tmp_path, monkeypatch):
    fake_command(monkeypatch, b'25\xff')
    result = run(tmp_path, monkeypatch)
    assert result['technical_outcome'] == 'invalid_serialization'
    assert not result['serialization_usable']
    assert (tmp_path / 'observation/native.txt').read_bytes() == b'25\xff'


def test_failed_native_process_can_deliver_usable_partial_text_without_becoming_success(tmp_path, monkeypatch):
    fake_command(monkeypatch, b'partial', returncode=2)
    result = run(tmp_path, monkeypatch)
    assert result['technical_outcome'] == 'exception' and result['serialization_usable']
    assert result['failure']['type'] == 'NativeCommandFailure'


def test_network_guard_blocks_before_dns_and_is_restored_after_failure(tmp_path, monkeypatch):
    original = socket.create_connection
    def backend(pdf, output):
        socket.create_connection(('must-not-resolve.invalid', 80))
    monkeypatch.setattr(worker, '_markitdown', backend)
    result = run(tmp_path, monkeypatch, engine='markitdown')
    assert result['technical_outcome'] == 'exception' and not result['serialization_usable']
    assert len(result['network_attempts']) == 1
    assert socket.create_connection is original


def test_existing_destination_is_preserved_without_repeating_backend(tmp_path, monkeypatch):
    fake_command(monkeypatch)
    run(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match='Fresh research'):
        run(tmp_path, monkeypatch)


def test_missing_pinned_weights_are_integrity_failure_before_native_execution(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, 'TESSDATA', tmp_path / 'missing-tessdata')
    def forbidden(*args, **kwargs):
        raise AssertionError('Native command must not run with unavailable weights')
    monkeypatch.setattr(worker.subprocess, 'run', forbidden)
    result = run(tmp_path, monkeypatch, engine='tesseract')
    assert result['technical_outcome'] == 'input_integrity_failure'
    assert result['serialization_usable'] is False
    assert result['native_file'] is None


def test_ready_is_fsynced_before_native_spawn_and_matches_exact_schema(tmp_path, monkeypatch):
    import os
    import time
    def execute(argv, *, input, stdout, stderr, **kwargs):
        out = tmp_path / 'observation'
        ready = json.loads((out / 'ready.json').read_bytes())
        assert set(ready) == {'schema_version', 'engine', 'input_pdf_sha256', 'pid', 'ready_monotonic_ns'}
        assert ready['schema_version'] == 1 and type(ready['schema_version']) is int
        assert ready['pid'] == os.getpid() and ready['input_pdf_sha256'] == PDF_SHA
        assert 0 < ready['ready_monotonic_ns'] <= time.monotonic_ns()
        assert (out / 'poppler-launch.json').is_file()
        assert stdout.name.endswith('native.txt') and stderr.name.endswith('poppler-stderr.bin')
        assert kwargs['timeout'] == 180 and kwargs['shell'] is False
        assert argv == ['/usr/bin/pdftotext', '-layout', '-enc', 'UTF-8', '-nopgbrk', '-', '-']
        for name, value in worker.THREAD_ENV.items():
            assert os.environ[name] == value
        stdout.write(b'VALID')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(worker.subprocess, 'run', execute)
    result = run(tmp_path, monkeypatch)
    assert result['stream_name'] == 'a' * 64 + '.pdf'
    times = result['timings']
    assert times['authentication_wall_seconds'] > 0 and times['extraction_wall_seconds'] > 0
    assert times['serialization_wall_seconds'] > 0 and times['retention_wall_seconds'] > 0
    assert times['delivered_page_wall_seconds'] == times['extraction_wall_seconds'] + times['serialization_wall_seconds']
    assert times['worker_import_constructor_wall_seconds'] is None


def test_unreached_phases_are_null_on_input_failure(tmp_path, monkeypatch):
    result = run(tmp_path, monkeypatch, pin='0' * 64)
    assert result['ready'] is None
    assert result['timings']['extraction_wall_seconds'] is None
    assert result['timings']['serialization_wall_seconds'] is None
    assert result['timings']['worker_import_constructor_wall_seconds'] is None


def sdk_modules(monkeypatch, *, markdown='25-A no', diagnostic='25-A no', structured=None, errors=None):
    """Weight-free fake modules; no real SDK or model import."""
    import enum
    import sys
    import types
    from pathlib import Path
    calls = {}
    names = ['markitdown', 'markitdown.converters', 'markitdown._stream_info',
             'markitdown.converters._pdf_converter', 'docling', 'docling.backend',
             'docling.backend.docling_parse_backend', 'docling.datamodel',
             'docling.datamodel.accelerator_options', 'docling.datamodel.base_models',
             'docling.datamodel.layout_model_specs', 'docling.datamodel.pipeline_options',
             'docling.document_converter', 'docling.pipeline', 'docling.pipeline.standard_pdf_pipeline',
             'docling_core', 'docling_core.types', 'docling_core.types.doc',
             'docling_core.types.doc.common', 'docling_core.types.doc.common.content_layer']
    modules = {}
    for name in names:
        module = types.ModuleType(name)
        module.__path__ = []
        modules[name] = module
        monkeypatch.setitem(sys.modules, name, module)
    def plain(value):
        if isinstance(value, Options):
            return plain(value.kwargs)
        if isinstance(value, enum.Enum):
            return value.value
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, dict):
            return {k: plain(v) for k, v in value.items()}
        if isinstance(value, list):
            return [plain(v) for v in value]
        return value
    class Options:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
        def model_dump(self, **kwargs):
            return plain(self.kwargs)
    class Layer(str, enum.Enum):
        BODY = 'body'
        FURNITURE = 'furniture'
        NOTES = 'notes'
        BACKGROUND = 'background'
    class Mode:
        FULL_PAGE = 'full_page'
    class TableMode:
        ACCURATE = 'accurate'
    class Backend:
        pass
    class Pipeline:
        pass
    class Document:
        def export_to_markdown(self, **kwargs):
            calls['markdown_kwargs'] = kwargs
            return markdown
        def export_to_text(self, **kwargs):
            calls['text_kwargs'] = kwargs
            return diagnostic
        def export_to_dict(self):
            return {'items': []} if structured is None else structured
    class Converter:
        def __init__(self, **kwargs):
            assert worker.STATE.get().ready is None
            calls['constructor'] = kwargs
        def convert(self, stream, *args, **kwargs):
            assert worker.STATE.get().ready is not None
            calls['convert'] = kwargs
            calls['stream'] = stream
            return SimpleNamespace(document=Document(), status=SimpleNamespace(value='success'),
                                   errors=[] if errors is None else errors)
    class PdfConverter(Converter):
        def convert(self, stream, info):
            assert worker.STATE.get().ready is not None
            calls['stream_bytes'] = stream.read()
            calls['info'] = info.kwargs
            return SimpleNamespace(markdown=markdown)
    modules['markitdown._stream_info'].StreamInfo = Options
    modules['markitdown.converters._pdf_converter'].PdfConverter = PdfConverter
    modules['docling.backend.docling_parse_backend'].DoclingParseDocumentBackend = Backend
    modules['docling.datamodel.accelerator_options'].AcceleratorOptions = Options
    modules['docling.datamodel.base_models'].DocumentStream = Options
    modules['docling.datamodel.base_models'].InputFormat = SimpleNamespace(PDF='pdf')
    modules['docling.datamodel.layout_model_specs'].DOCLING_LAYOUT_HERON = 'HERON'
    options = modules['docling.datamodel.pipeline_options']
    for name in ['HeadingHierarchyOptions', 'LayoutOptions', 'PdfPipelineOptions',
                 'TableStructureOptions', 'TesseractCliOcrOptions']:
        setattr(options, name, Options)
    options.OcrMode, options.TableFormerMode = Mode, TableMode
    modules['docling.document_converter'].DocumentConverter = Converter
    modules['docling.document_converter'].PdfFormatOption = Options
    modules['docling.pipeline.standard_pdf_pipeline'].StandardPdfPipeline = Pipeline
    modules['docling_core.types.doc.common.content_layer'].ContentLayer = Layer
    monkeypatch.setattr(worker, '_version', lambda *args: None)
    monkeypatch.setattr(worker, '_pin', lambda *args: None)
    return calls, Backend, Pipeline, Layer


def test_markitdown_direct_converter_and_neutral_name(tmp_path, monkeypatch):
    calls, *_ = sdk_modules(monkeypatch)
    result = run(tmp_path, monkeypatch, engine='markitdown')
    assert result['technical_outcome'] == 'ok'
    assert calls['stream_bytes'] == PDF
    assert calls['info'] == {'mimetype': 'application/pdf', 'extension': '.pdf', 'filename': 'a' * 64 + '.pdf'}
    assert calls['constructor'] == {}


def test_docling_all_fixed_options_and_exports_no_real_sdk(tmp_path, monkeypatch):
    calls, backend, pipeline, layers = sdk_modules(monkeypatch)
    result = run(tmp_path, monkeypatch, engine='docling')
    assert result['technical_outcome'] == 'ok'
    config = calls['constructor']
    assert config['allowed_formats'] == ['pdf']
    pdf = config['format_options']['pdf'].kwargs
    assert pdf['backend'] is backend and pdf['pipeline_cls'] is pipeline
    options = pdf['pipeline_options'].kwargs
    assert options['accelerator_options'].kwargs == {'device': 'cpu', 'num_threads': 1, 'cuda_use_flash_attention2': False}
    assert options['ocr_options'].kwargs == {'lang': ['spa'], 'path': str(worker.TESSDATA),
        'mode': 'full_page', 'scale': 3.0, 'psm': 3, 'tesseract_cmd': '/usr/bin/tesseract'}
    assert options['table_structure_options'].kwargs == {'mode': 'accurate', 'do_cell_matching': True}
    assert options['layout_options'].kwargs == {'model_spec': 'HERON', 'create_orphan_clusters': True}
    assert options['heading_hierarchy_options'].kwargs == {'enabled': False}
    for name in ['enable_remote_services', 'allow_external_plugins', 'force_backend_text',
                 'do_picture_classification', 'do_picture_description', 'do_chart_extraction',
                 'do_code_enrichment', 'do_formula_enrichment', 'generate_page_images',
                 'generate_picture_images', 'generate_table_images']:
        assert options[name] is False
    assert options['do_ocr'] is options['do_table_structure'] is True
    assert options['document_timeout'] == 120
    assert all(options[n] == 1 for n in ['ocr_batch_size', 'layout_batch_size', 'table_batch_size'])
    assert calls['stream'].kwargs['name'] == 'a' * 64 + '.pdf'
    assert calls['stream'].kwargs['stream'].read() == PDF
    assert calls['convert'] == {'raises_on_error': False, 'max_num_pages': 1, 'page_range': (1, 1)}
    assert calls['markdown_kwargs'] == {'included_content_layers': set(layers), 'traverse_pictures': True,
                                      'image_placeholder': '<!-- image -->', 'include_annotations': False, 'mark_meta': False}
    assert calls['text_kwargs'] == {'included_content_layers': set(layers), 'traverse_pictures': True}


@pytest.mark.parametrize('engine', ['markitdown', 'docling'])
def test_sdk_surrogate_export_retained_forensically_not_repaired(tmp_path, monkeypatch, engine):
    sdk_modules(monkeypatch, markdown='FIRST\ud800LAST')
    result = run(tmp_path, monkeypatch, engine=engine)
    assert result['technical_outcome'] == 'invalid_serialization' and not result['serialization_usable']
    assert result['native_file'] is None
    out = tmp_path / 'observation'
    assert (out / 'native-forensic.txt').read_bytes() == b"'FIRST\\ud800LAST'"
    descriptor = json.loads((out / 'native-forensic.json').read_bytes())
    assert descriptor['kind'] == 'python_repr_not_wire_bytes'


@pytest.mark.parametrize('value', ['SDK\ud800WARN', float('nan'), float('inf'), {'not-json'}, (1, 2)])
def test_noncanonical_sdk_metadata_is_forensic_and_not_success(tmp_path, monkeypatch, value):
    sdk_modules(monkeypatch)
    def sdk(pdf, out):
        worker._ready(out)
        worker._bytes(out / 'native.md', b'VALID')
        return {'native_file': 'native.md', 'conversion_status': 'success', 'native_errors': [value]}
    monkeypatch.setattr(worker, '_docling', sdk)
    result = run(tmp_path, monkeypatch, engine='docling')
    assert result['technical_outcome'] == 'invalid_serialization' and not result['serialization_usable']
    assert result['details'] is None and result['metadata_forensic'] == 'observation-forensic.json'
    out = tmp_path / 'observation'
    assert (out / 'native.md').read_bytes() == b'VALID'
    assert (out / 'observation-forensic.txt').is_file()
    json.loads((out / 'observation.json').read_bytes())


def test_dependency_change_after_export_quarantines_native_bytes(tmp_path, monkeypatch):
    root = tmp_path / 'dependency'
    root.mkdir()
    (root / 'data').write_bytes(b'ORIGINAL')
    f = {'files': {'data': hashlib.sha256(b'ORIGINAL').hexdigest()}}
    (root / 'freeze.json').write_text(json.dumps(f))
    pin = worker._sha(root / 'freeze.json')
    def sdk(pdf, out):
        worker._pin(root, pin)
        worker._ready(out)
        worker._bytes(out / 'native.md', b'VALID')
        (root / 'data').write_bytes(b'CHANGED')
        return {'native_file': 'native.md', 'conversion_status': 'success'}
    monkeypatch.setattr(worker, '_markitdown', sdk)
    result = run(tmp_path, monkeypatch, engine='markitdown')
    assert result['technical_outcome'] == 'input_integrity_failure' and not result['serialization_usable']
    assert (tmp_path / 'observation/native.md').read_bytes() == b'VALID'


def fake_tesseract(monkeypatch, tmp_path, *, missing_tsv=False, invalid_tsv=False, fail_spawn=False):
    import struct
    calls = []
    def execute(argv, *, input, stdout, stderr, **kwargs):
        calls.append(argv)
        assert (tmp_path / 'observation/ready.json').is_file()
        assert kwargs['timeout'] == 180 and kwargs['shell'] is False
        if argv[0] == '/usr/bin/pdftoppm':
            assert argv[1:7] == ['-r', '216', '-png', '-singlefile', '-', str(tmp_path / 'observation/input-raster216')]
            from pathlib import Path
            Path(argv[-1] + '.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\rIHDR' + struct.pack('>II', 4, 5) + b'\x08\x02\x00\x00\x00' + b'0000')
        else:
            assert argv[3:] == ['-l', 'spa', '--tessdata-dir', str(worker.TESSDATA), '--psm', '3',
                                '--oem', '3', '-c', 'tessedit_create_txt=1', '-c', 'tessedit_create_tsv=1']
            if fail_spawn:
                raise FileNotFoundError('no executable')
            (tmp_path / 'observation/native.txt').write_bytes(b'25-A no')
            if not missing_tsv:
                (tmp_path / 'observation/native.tsv').write_bytes(b'\xff' if invalid_tsv else b'level\ttext\n5\t25-A\n')
        stderr.write(b'diagnostic')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(worker, '_pin', lambda *args: None)
    monkeypatch.setattr(worker.subprocess, 'run', execute)
    return calls


def test_tesseract_requests_both_native_outputs_with_fixed_oem_psm(tmp_path, monkeypatch):
    calls = fake_tesseract(monkeypatch, tmp_path)
    result = run(tmp_path, monkeypatch, engine='tesseract')
    assert len(calls) == 2 and result['technical_outcome'] == 'ok'
    assert result['details']['native_tsv_file'] == 'native.tsv'
    assert result['details']['raster_width'] == 4 and result['details']['raster_height'] == 5
    assert (tmp_path / 'observation/native.tsv').read_bytes() == b'level\ttext\n5\t25-A\n'


def test_tesseract_missing_tsv_retains_txt_without_success(tmp_path, monkeypatch):
    fake_tesseract(monkeypatch, tmp_path, missing_tsv=True)
    result = run(tmp_path, monkeypatch, engine='tesseract')
    assert result['technical_outcome'] == 'exception' and result['serialization_usable']
    assert (tmp_path / 'observation/native.txt').read_bytes() == b'25-A no'


def test_tesseract_invalid_tsv_never_silently_replaces_it(tmp_path, monkeypatch):
    fake_tesseract(monkeypatch, tmp_path, invalid_tsv=True)
    result = run(tmp_path, monkeypatch, engine='tesseract')
    assert result['technical_outcome'] == 'invalid_serialization' and not result['serialization_usable']
    assert (tmp_path / 'observation/native.tsv').read_bytes() == b'\xff'


def test_tesseract_spawn_failure_does_not_credit_preopened_stdout(tmp_path, monkeypatch):
    fake_tesseract(monkeypatch, tmp_path, fail_spawn=True)
    result = run(tmp_path, monkeypatch, engine='tesseract')
    assert result['technical_outcome'] == 'input_integrity_failure' and not result['serialization_usable']
    assert result['native_file'] is None


@pytest.mark.parametrize('anchor', ['', 'a' * 63, 'A' * 64, 'x' * 64, None, True])
def test_invalid_anchor_rejected_before_output_or_backend(tmp_path, monkeypatch, anchor):
    monkeypatch.setattr(worker, 'RESEARCH_ROOT', tmp_path)
    with pytest.raises(ValueError):
        worker.run_arm('poppler', PDF, PDF_SHA, tmp_path / 'observation', anchor_id=anchor)
    assert not (tmp_path / 'observation').exists()


@pytest.mark.parametrize('kind', ['extra_file', 'broken_symlink', 'member_symlink'])
def test_dependency_membership_rejects_extras_and_symlinks(tmp_path, kind):
    root = tmp_path / 'dependency'
    root.mkdir()
    (root / 'data').write_bytes(b'fixed')
    (root / 'freeze.json').write_text(json.dumps({'files': {'data': hashlib.sha256(b'fixed').hexdigest()}}))
    pin = worker._sha(root / 'freeze.json')
    worker._authenticate(root, pin)
    if kind == 'extra_file':
        (root / 'extra').write_bytes(b'x')
    elif kind == 'broken_symlink':
        (root / 'extra').symlink_to(root / 'absent')
    else:
        (root / 'data').unlink()
        (root / 'data').symlink_to(tmp_path / 'elsewhere')
    with pytest.raises(worker.InputIntegrityFailure):
        worker._authenticate(root, pin)


def test_selected_sdk_source_binding_tamper_is_quarantined(tmp_path, monkeypatch):
    root = tmp_path / 'bindings'
    root.mkdir()
    source = root / 'markitdown_source.py'
    source.write_bytes(b'fixed API')
    (root / 'installed-api-sources.json').write_text(json.dumps({'files': {str(source): worker._sha(source)}}))
    (root / 'native-tools.json').write_text('{}')
    monkeypatch.setattr(worker, 'BINDINGS_ROOT', root)
    assert worker._verify_bindings('markitdown')[0]['sha256'] == worker._sha(source)
    source.write_bytes(b'changed API')
    with pytest.raises(worker.InputIntegrityFailure):
        worker._verify_bindings('markitdown')


def test_ready_is_not_visible_until_complete_fsynced_payload_is_published(tmp_path, monkeypatch):
    original = worker._json
    transitions = []
    def capture(path, value):
        if path.name == 'ready.pending.json':
            assert not (path.parent / 'ready.json').exists()
            original(path, value)
            assert json.loads(path.read_bytes()) == value
            assert not (path.parent / 'ready.json').exists()
            transitions.append('complete_pending')
        else:
            original(path, value)
    monkeypatch.setattr(worker, '_json', capture)
    fake_command(monkeypatch)
    result = run(tmp_path, monkeypatch)
    assert result['technical_outcome'] == 'ok' and transitions == ['complete_pending']
    assert not (tmp_path / 'observation/ready.pending.json').exists()


@pytest.mark.parametrize('bad', [None, True, 'A' * 64, 'f' * 63])
def test_invalid_input_pin_shape_is_rejected_before_output(tmp_path, monkeypatch, bad):
    monkeypatch.setattr(worker, 'RESEARCH_ROOT', tmp_path)
    with pytest.raises(ValueError):
        worker.run_arm('poppler', PDF, bad, tmp_path / 'observation', anchor_id='a' * 64)
    assert not (tmp_path / 'observation').exists()


def docling_dump(monkeypatch, transform):
    """Replace only the fake pipeline options dump; no real SDK or model import."""
    import sys
    module = sys.modules['docling.datamodel.pipeline_options']
    base = module.PdfPipelineOptions
    seen = []

    class Pipeline(base):
        def model_dump(self, **kwargs):
            seen.append(kwargs)
            return transform(super().model_dump(**kwargs), kwargs)
    monkeypatch.setattr(module, 'PdfPipelineOptions', Pipeline)
    return seen


def test_docling_options_dump_keeps_polymorphic_fixed_options(tmp_path, monkeypatch):
    sdk_modules(monkeypatch)

    def declared_types_only(value, kwargs):
        # Installed pydantic drops subclass fields of base-typed members unless asked.
        if kwargs.get('serialize_as_any') is not True:
            value['ocr_options'] = {k: value['ocr_options'][k] for k in ('lang', 'mode', 'scale')}
            value['table_structure_options'] = {}
            value['layout_options'] = {}
        return value
    seen = docling_dump(monkeypatch, declared_types_only)
    result = run(tmp_path, monkeypatch, engine='docling')
    assert seen == [{'mode': 'json', 'serialize_as_any': True}]
    assert result['technical_outcome'] == 'ok' and result['details']['fixed_options_verified'] is True
    assert result['details']['options_file'] == 'native-options.json'
    assert set(result['details']['option_classes']) == {'ocr_options', 'table_structure_options', 'layout_options'}
    retained = json.loads((tmp_path / 'observation/native-options.json').read_bytes())
    assert retained['ocr_options'] == {'lang': ['spa'], 'path': str(worker.TESSDATA), 'mode': 'full_page',
                                       'scale': 3.0, 'psm': 3, 'tesseract_cmd': '/usr/bin/tesseract'}
    assert retained['table_structure_options'] == {'mode': 'accurate', 'do_cell_matching': True}
    assert retained['layout_options']['create_orphan_clusters'] is True
    assert worker._option_differences(worker._fixed_docling_options(), retained) == []


def _set(path, value):
    def change(dump, kwargs):
        target = dump
        for name in path[:-1]:
            target = target[name]
        if value is KeyError:
            del target[path[-1]]
        else:
            target[path[-1]] = value
        return dump
    return change


@pytest.mark.parametrize('path,value', [
    (('ocr_options', 'psm'), 6), (('ocr_options', 'psm'), KeyError),
    (('ocr_options', 'tesseract_cmd'), 'tesseract'), (('ocr_options', 'path'), '/usr/share/tessdata'),
    (('ocr_options', 'lang'), ['spa', 'eng']), (('ocr_options',), None),
    (('table_structure_options', 'mode'), 'fast'), (('table_structure_options',), {}),
    (('layout_options', 'create_orphan_clusters'), False),
    (('accelerator_options', 'num_threads'), 2), (('accelerator_options', 'device'), 'auto'),
    (('layout_batch_size',), 4), (('document_timeout',), None), (('do_ocr',), 1),
    (('enable_remote_services',), True), (('heading_hierarchy_options', 'enabled'), True),
    (('artifacts_path',), None)])
def test_docling_effective_option_drift_is_quarantined_before_conversion(tmp_path, monkeypatch, path, value):
    calls, *_ = sdk_modules(monkeypatch)
    docling_dump(monkeypatch, _set(path, value))
    result = run(tmp_path, monkeypatch, engine='docling')
    assert result['technical_outcome'] == 'input_integrity_failure' and not result['serialization_usable']
    assert result['ready'] is None and 'convert' not in calls and result['native_file'] is None
    assert result['timings']['extraction_wall_seconds'] is None
    assert '.'.join(path) in result['failure']['message']
    # The differing effective dump itself stays inspectable.
    assert (tmp_path / 'observation/native-options.json').is_file()
    assert not (tmp_path / 'observation/native.md').exists()


def test_option_differences_names_only_fixed_fields():
    fixed = {'a': 1, 'b': {'c': True, 'd': [1]}}
    assert worker._option_differences(fixed, {'a': 1, 'b': {'c': True, 'd': [1], 'extra': 9}, 'z': 0}) == []
    assert worker._option_differences(fixed, {'a': 1.0, 'b': {'c': 1, 'd': [1]}}) == ['b.c']
    assert worker._option_differences(fixed, {'a': 2, 'b': None}) == ['a', 'b']
    assert worker._option_differences(fixed, None) == ['options']


def test_memory_fields_do_not_claim_isolated_child_or_tree_peak(tmp_path, monkeypatch):
    fake_command(monkeypatch)
    result = run(tmp_path, monkeypatch)
    assert result['process_tree_simultaneous_peak_rss_kib'] is None
    assert 'inherit the parent high-water mark' in result['memory_limit']
