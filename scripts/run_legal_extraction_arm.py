"""One fixed offline extraction arm on authenticated adapted PDF bytes.

The caller retains process stdout/stderr before spawn and supervises separate
180s initialization/post-ready watchdogs. This worker never retries or scores.
"""

import argparse
import contextlib
import contextvars
import datetime
import hashlib
import importlib.metadata
import io
import json
import math
import os
import resource
import socket
import struct
import subprocess
import sys
import time
import traceback
from pathlib import Path

RESEARCH_ROOT = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico')
MODELS = RESEARCH_ROOT / 'tools/docling-artifacts-v2'
MODEL_PIN = 'bf8e0dc8080774c8a23b2b2015c1d306160c0250df1075d172216c065eb6a2e0'
TESSDATA = RESEARCH_ROOT / 'tools/tessdata-spa-osd-cli-v1'
TESSDATA_PIN = '242a3abdb9d7d028cf96e66fbde142480af071aa069a7e3b5fc6d3746a64f971'
BINDINGS_ROOT = Path(__file__).resolve().parents[2]
ENGINES = ('poppler', 'tesseract', 'markitdown', 'docling')
STATE = contextvars.ContextVar('native_arm_state', default=None)
THREAD_ENV = {'CUDA_VISIBLE_DEVICES': '', 'OMP_NUM_THREADS': '1', 'OMP_THREAD_LIMIT': '1',
              'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'NUMEXPR_NUM_THREADS': '1',
              'DOCLING_NUM_THREADS': '1', 'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1',
              'HF_DATASETS_OFFLINE': '1', 'TOKENIZERS_PARALLELISM': 'false'}


class NativeCommandFailure(RuntimeError):
    """Native conversion failed; available outputs remain untouched."""


class InputIntegrityFailure(ValueError):
    """Quarantine changed inputs/dependencies rather than score an engine miss."""


class InvalidSerializationFailure(ValueError):
    """Noncanonical output has an explicitly named forensic representation."""


class RunState:
    def __init__(self, engine, pdf_sha, anchor):
        self.engine, self.pdf_sha, self.anchor = engine, pdf_sha, anchor
        self.times = {k: None for k in ('authentication', 'worker_import_constructor',
                                      'extraction', 'serialization')}
        self.times['retention'] = 0.0
        self.dependencies, self.binding_receipts = [], []
        self.ready = None
        self.bindings_authenticated = False

    @contextlib.contextmanager
    def phase(self, name):
        start, retained = time.perf_counter_ns(), self.times['retention']
        try:
            yield
        finally:
            elapsed = (time.perf_counter_ns() - start) / 1e9
            if name != 'retention':
                elapsed -= self.times['retention'] - retained
            self.times[name] = (self.times[name] or 0.0) + max(0.0, elapsed)

    def snapshot(self):
        result = {k + '_wall_seconds': v for k, v in self.times.items()}
        a, b = self.times['extraction'], self.times['serialization']
        result['delivered_page_wall_seconds'] = a + b if a is not None and b is not None else None
        return result


def _phase(name):
    state = STATE.get()
    return state.phase(name) if state is not None else contextlib.nullcontext()


def _version(name, expected):
    try:
        actual = importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError as exc:
        raise InputIntegrityFailure('Required package missing: ' + name) from exc
    if actual != expected:
        raise InputIntegrityFailure('Unpinned package version: ' + name)


def _sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _bytes(path, value):
    with _phase('retention'):
        with path.open('xb') as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _canonical(value):
    if isinstance(value, str):
        value.encode('utf-8', 'strict')
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError('Nonfinite JSON number')
    elif isinstance(value, dict):
        for key, item in value.items():
            if type(key) is not str:
                raise TypeError('JSON object key must be a string')
            _canonical(key)
            _canonical(item)
    elif type(value) is list:
        for item in value:
            _canonical(item)
    elif value is not None and type(value) not in (bool, int):
        raise TypeError('Not a native JSON value')


def _forensic(path, value, reason):
    # Explicit Python representation, never represented as original UTF8/wire bytes.
    try:
        representation = repr(value)
    except Exception as exc:  # noqa: BLE001 - repr itself is not trusted
        representation = '<repr failed: ' + type(exc).__name__ + '>'
    data = representation.encode('ascii', 'backslashreplace')
    _bytes(path.with_suffix('.txt'), data)
    descriptor = {'kind': 'python_repr_not_wire_bytes', 'reason': reason,
                  'file': path.with_suffix('.txt').name,
                  'sha256': hashlib.sha256(data).hexdigest()}
    _bytes(path.with_suffix('.json'), (json.dumps(descriptor, indent=2) + '\n').encode())
    return descriptor


def _json(path, value):
    try:
        _canonical(value)
        data = (json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + '\n').encode()
    except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError) as exc:
        _forensic(path.with_name(path.stem + '-forensic'), value, type(exc).__name__)
        raise InvalidSerializationFailure('Noncanonical JSON; forensic representation retained') from exc
    _bytes(path, data)


def _native_text(path, value):
    try:
        if type(value) is not str:
            raise TypeError('Native export is not a Unicode string')
        data = value.encode('utf-8', 'strict')
    except (TypeError, UnicodeError) as exc:
        _forensic(path.with_name(path.stem + '-forensic'), value, type(exc).__name__)
        raise InvalidSerializationFailure('Native export is not scalar UTF8; forensic retained') from exc
    _bytes(path, data)


def _authenticate(root, pin):
    try:
        if root.is_symlink() or _sha(root / 'freeze.json') != pin:
            raise InputIntegrityFailure('Dependency root pin differs')
        if any(p.is_symlink() for p in root.rglob('*')):
            raise InputIntegrityFailure('Unexpected dependency symlink')
        files = json.loads((root / 'freeze.json').read_bytes())['files']
        for relative, expected in files.items():
            path = root / relative
            if (Path(relative).is_absolute() or not path.resolve().is_relative_to(root.resolve())
                    or any(p.is_symlink() for p in (path, *path.parents)) or _sha(path) != expected):
                raise InputIntegrityFailure('Dependency member differs: ' + relative)
        if {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()} != set(files) | {'freeze.json'}:
            raise InputIntegrityFailure('Unexpected dependency members')
    except InputIntegrityFailure:
        raise
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise InputIntegrityFailure('Cannot authenticate dependency: ' + str(root)) from exc


def _pin(root, pin):
    with _phase('authentication'):
        _authenticate(root, pin)
    STATE.get().dependencies.append((root, pin))


def _verify_bindings(engine):
    """Selected installed APIs/binaries, not a claim of full SDK hermeticity."""
    try:
        sources = json.loads((BINDINGS_ROOT / 'installed-api-sources.json').read_bytes())['files']
        native = json.loads((BINDINGS_ROOT / 'native-tools.json').read_bytes())
        required = {'poppler': {'/usr/bin/pdftotext'},
                    'tesseract': {'/usr/bin/pdftoppm', '/usr/bin/tesseract'},
                    'docling': {'/usr/bin/tesseract'}, 'markitdown': set()}[engine]
        receipt = []
        for name in sorted(required):
            item, path = native[name], Path(name)
            if str(path.resolve()) != item['resolved'] or _sha(path) != item['sha256']:
                raise InputIntegrityFailure('Native executable binding differs: ' + name)
            receipt.append({'path': name, 'sha256': item['sha256']})
        for name, expected in sources.items():
            if engine in ('docling', 'markitdown') and engine in name:
                if _sha(Path(name)) != expected:
                    raise InputIntegrityFailure('Installed API source differs: ' + name)
                receipt.append({'path': name, 'sha256': expected})
        return receipt
    except InputIntegrityFailure:
        raise
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise InputIntegrityFailure('Installed bindings unavailable') from exc


def _ready(out):
    state = STATE.get()
    if state.ready is not None:
        raise InputIntegrityFailure('Duplicate ready transition')
    record = {'schema_version': 1, 'engine': state.engine, 'input_pdf_sha256': state.pdf_sha,
              'pid': os.getpid(), 'ready_monotonic_ns': time.monotonic_ns()}
    pending = out / 'ready.pending.json'
    _json(pending, record)
    # Publish the complete fsynced event atomically without replacing a prior event.
    with _phase('retention'):
        os.link(pending, out / 'ready.json')
        pending.unlink()
        fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    state.ready = record


def _command(out, name, argv, data, *, native_name=None):
    record = {'argv': argv, 'input_sha256': hashlib.sha256(data).hexdigest(),
              'timeout_seconds': 180, 'automatic_retry': False, 'native_stdout_file': native_name}
    _json(out / (name + '-launch.json'), record)
    stdout_path, stderr_path = out / (native_name or (name + '-stdout.bin')), out / (name + '-stderr.bin')
    with stdout_path.open('xb') as stdout, stderr_path.open('xb') as stderr:
        # Both file descriptors exist before spawn. Their emptiness is not an observation.
        attempt_start = time.perf_counter_ns()
        try:
            with _phase('extraction'):
                result = subprocess.run(argv, input=data, stdout=stdout, stderr=stderr,
                                        check=False, timeout=180, shell=False)
            record.update(exit_code=result.returncode, timed_out=False, spawn_confirmed=True)
        except subprocess.TimeoutExpired:
            record.update(exit_code=None, timed_out=True, spawn_confirmed=True)
        except OSError as exc:
            record.update(exit_code=None, timed_out=False, spawn_confirmed=False,
                          launch_error={'type': type(exc).__name__, 'message': str(exc)})
        record['subprocess_attempt_wall_seconds'] = (time.perf_counter_ns() - attempt_start) / 1e9
        with _phase('retention'):
            for stream in (stdout, stderr):
                stream.flush()
                os.fsync(stream.fileno())
    with _phase('serialization'):
        raw, error = stdout_path.read_bytes(), stderr_path.read_bytes()
    if native_name:
        _bytes(out / (name + '-stdout.bin'), raw)
    record['stdout_bytes_retained'] = len(raw)
    _json(out / (name + '-command.json'), record)
    if not record['spawn_confirmed']:
        raise InputIntegrityFailure('Required executable could not launch: ' + name)
    if record['timed_out']:
        raise subprocess.TimeoutExpired(argv, 180, output=raw, stderr=error)
    if record['exit_code']:
        raise NativeCommandFailure(name + ' returned ' + str(record['exit_code']))
    return raw


def _poppler(pdf, out):
    _ready(out)
    _command(out, 'poppler', ['/usr/bin/pdftotext', '-layout', '-enc', 'UTF-8', '-nopgbrk', '-', '-'],
             pdf, native_name='native.txt')
    return {'native_file': 'native.txt', 'conversion_status': 'success'}


def _tesseract(pdf, out):
    _pin(TESSDATA, TESSDATA_PIN)
    _ready(out)
    prefix = out / 'input-raster216'
    _command(out, 'raster', ['/usr/bin/pdftoppm', '-r', '216', '-png', '-singlefile', '-', str(prefix)], pdf)
    raster = prefix.with_suffix('.png')
    with _phase('serialization'):
        header = raster.read_bytes()[:33]
        if (len(header) < 33 or header[:8] != b'\x89PNG\r\n\x1a\n' or header[12:16] != b'IHDR'
                or header[24:26] != b'\x08\x02'):
            raise NativeCommandFailure('Raster is not an 8bit RGB PNG')
        width, height = struct.unpack('>II', header[16:24])
        if not width or not height:
            raise NativeCommandFailure('Raster dimensions invalid')
        raster_sha = _sha(raster)
        _json(out / 'raster-metadata.json', {'dpi': 216, 'rgb': True, 'width': width,
                                           'height': height, 'sha256': raster_sha})
    base = out / 'native'
    argv = ['/usr/bin/tesseract', str(raster), str(base), '-l', 'spa', '--tessdata-dir', str(TESSDATA),
            '--psm', '3', '--oem', '3', '-c', 'tessedit_create_txt=1', '-c', 'tessedit_create_tsv=1']
    _command(out, 'tesseract', argv, b'')
    if not (out / 'native.txt').is_file() or not (out / 'native.tsv').is_file():
        raise NativeCommandFailure('Requested native TXT and TSV were not both delivered')
    with _phase('serialization'):
        (out / 'native.tsv').read_bytes().decode('utf-8', 'strict')
    return {'native_file': 'native.txt', 'native_tsv_file': 'native.tsv', 'conversion_status': 'success',
            'raster_dpi': 216, 'raster_rgb': True, 'raster_width': width, 'raster_height': height,
            'raster_sha256': raster_sha, 'tessdata_pin': TESSDATA_PIN}


def _markitdown(pdf, out):
    with _phase('worker_import_constructor'):
        _version('markitdown', '0.1.8')
        from markitdown._stream_info import StreamInfo
        from markitdown.converters._pdf_converter import PdfConverter
        converter = PdfConverter()
        info = StreamInfo(mimetype='application/pdf', extension='.pdf', filename=STATE.get().anchor + '.pdf')
    _ready(out)
    with _phase('extraction'):
        result = converter.convert(io.BytesIO(pdf), info)
    with _phase('serialization'):
        _native_text(out / 'native.md', result.markdown)
    return {'native_file': 'native.md', 'conversion_status': 'success',
            'converter': 'PdfConverter direct, no added detector/OCR', 'version': '0.1.8'}


def _fixed_docling_options():
    """Protocol fixed_options as they must appear in the effective SDK dump."""
    return {
        'artifacts_path': str(MODELS),
        'accelerator_options': {'device': 'cpu', 'num_threads': 1, 'cuda_use_flash_attention2': False},
        'enable_remote_services': False, 'allow_external_plugins': False, 'document_timeout': 120,
        'do_ocr': True, 'force_backend_text': False,
        'ocr_options': {'lang': ['spa'], 'mode': 'full_page', 'scale': 3.0, 'psm': 3,
                        'path': str(TESSDATA), 'tesseract_cmd': '/usr/bin/tesseract'},
        'do_table_structure': True,
        'table_structure_options': {'mode': 'accurate', 'do_cell_matching': True},
        'layout_options': {'create_orphan_clusters': True},
        'do_picture_classification': False, 'do_picture_description': False, 'do_chart_extraction': False,
        'do_code_enrichment': False, 'do_formula_enrichment': False,
        'heading_hierarchy_options': {'enabled': False},
        'generate_page_images': False, 'generate_picture_images': False, 'generate_table_images': False,
        'ocr_batch_size': 1, 'layout_batch_size': 1, 'table_batch_size': 1}


def _option_differences(expected, actual, prefix=''):
    """Names of fixed options absent from or different in the effective dump."""
    if type(actual) is not dict:
        return [prefix.rstrip('.') or 'options']
    result = []
    for name, value in expected.items():
        if type(value) is dict:
            result += _option_differences(value, actual.get(name), prefix + name + '.')
        elif (name not in actual or (type(actual[name]) is bool) != (type(value) is bool)
              or actual[name] != value):
            result.append(prefix + name)
    return result


def _docling(pdf, out):
    _pin(MODELS, MODEL_PIN)
    _pin(TESSDATA, TESSDATA_PIN)
    with _phase('worker_import_constructor'):
        _version('docling', '2.117.0')
        _version('docling-core', '2.89.0')
        from docling.backend.docling_parse_backend import DoclingParseDocumentBackend
        from docling.datamodel.accelerator_options import AcceleratorOptions
        from docling.datamodel.base_models import DocumentStream, InputFormat
        from docling.datamodel.layout_model_specs import DOCLING_LAYOUT_HERON
        from docling.datamodel.pipeline_options import (
            HeadingHierarchyOptions,
            LayoutOptions,
            OcrMode,
            PdfPipelineOptions,
            TableFormerMode,
            TableStructureOptions,
            TesseractCliOcrOptions,
        )
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.pipeline.standard_pdf_pipeline import StandardPdfPipeline
        from docling_core.types.doc.common.content_layer import ContentLayer
        options = PdfPipelineOptions(
            artifacts_path=MODELS,
            accelerator_options=AcceleratorOptions(device='cpu', num_threads=1, cuda_use_flash_attention2=False),
            enable_remote_services=False, allow_external_plugins=False, document_timeout=120,
            do_ocr=True, force_backend_text=False,
            ocr_options=TesseractCliOcrOptions(lang=['spa'], path=str(TESSDATA), mode=OcrMode.FULL_PAGE,
                                              scale=3.0, psm=3, tesseract_cmd='/usr/bin/tesseract'),
            do_table_structure=True,
            table_structure_options=TableStructureOptions(mode=TableFormerMode.ACCURATE, do_cell_matching=True),
            layout_options=LayoutOptions(model_spec=DOCLING_LAYOUT_HERON, create_orphan_clusters=True),
            do_picture_classification=False, do_picture_description=False, do_chart_extraction=False,
            do_code_enrichment=False, do_formula_enrichment=False,
            heading_hierarchy_options=HeadingHierarchyOptions(enabled=False),
            generate_page_images=False, generate_picture_images=False, generate_table_images=False,
            ocr_batch_size=1, layout_batch_size=1, table_batch_size=1)
        converter = DocumentConverter(allowed_formats=[InputFormat.PDF], format_options={InputFormat.PDF:
            PdfFormatOption(pipeline_cls=StandardPdfPipeline, backend=DoclingParseDocumentBackend,
                            pipeline_options=options)})
    with _phase('serialization'):
        # Declared field types are base classes: without serialize_as_any the dump drops
        # psm/path/tesseract_cmd, table mode and layout model, so it could not be inspected.
        effective = options.model_dump(mode='json', serialize_as_any=True)
        _json(out / 'native-options.json', effective)
        differing = _option_differences(_fixed_docling_options(), effective)
        if differing:
            raise InputIntegrityFailure('Effective Docling options differ from protocol: ' + ', '.join(differing))
    option_classes = {name: type(getattr(options, name, None)).__name__
                      for name in ('ocr_options', 'table_structure_options', 'layout_options')}
    _ready(out)
    with _phase('extraction'):
        result = converter.convert(DocumentStream(name=STATE.get().anchor + '.pdf', stream=io.BytesIO(pdf)),
                                   raises_on_error=False, max_num_pages=1, page_range=(1, 1))
    layers = {ContentLayer.BODY, ContentLayer.FURNITURE, ContentLayer.NOTES, ContentLayer.BACKGROUND}
    with _phase('serialization'):
        native = result.document.export_to_markdown(included_content_layers=layers, traverse_pictures=True,
                                                   image_placeholder='<!-- image -->',
                                                   include_annotations=False, mark_meta=False)
        _native_text(out / 'native.md', native)
        _native_text(out / 'native-diagnostic.txt', result.document.export_to_text(
            included_content_layers=layers, traverse_pictures=True))
        _json(out / 'native-document.json', result.document.export_to_dict())
    return {'native_file': 'native.md', 'conversion_status': result.status.value,
            'native_errors': [str(e) for e in result.errors], 'version': '2.117.0',
            'visible_content_layers': sorted(layer.value for layer in layers), 'traverse_pictures': True,
            'options_file': 'native-options.json', 'option_classes': option_classes,
            'fixed_options_verified': True, 'model_pin': MODEL_PIN, 'tessdata_pin': TESSDATA_PIN, 'device': 'cpu', 'threads': 1, 'ocr_dpi': 216}


def _failure(exc):
    data = {'type': type(exc).__name__, 'message': str(exc), 'traceback': traceback.format_exc()}
    try:
        _canonical(data)
    except UnicodeError:
        return {'type': type(exc).__name__, 'message_python_repr': ascii(str(exc)),
                'traceback_python_repr': ascii(traceback.format_exc())}
    return data


def run_arm(engine, pdf, expected_sha256, output, *, anchor_id):
    if type(engine) is not str or engine not in ENGINES or type(pdf) is not bytes or not isinstance(output, Path):
        raise ValueError('Fixed engine, PDF bytes and Path required')
    if (type(expected_sha256) is not str or len(expected_sha256) != 64
            or any(c not in '0123456789abcdef' for c in expected_sha256)):
        raise ValueError('Expected input SHA256 must be64 lowercase hex characters')
    if (type(anchor_id) is not str or len(anchor_id) != 64
            or any(c not in '0123456789abcdef' for c in anchor_id)):
        raise ValueError('Neutral anchor_id must be64 lowercase hex characters')
    if output.exists() or output.is_symlink() or not output.resolve().is_relative_to(RESEARCH_ROOT.resolve()):
        raise ValueError('Fresh research output directory required')
    output.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter_ns()
    hash_start = time.perf_counter_ns()
    actual_sha = hashlib.sha256(pdf).hexdigest()
    state = RunState(engine, actual_sha, anchor_id)
    state.times['authentication'] = (time.perf_counter_ns() - hash_start) / 1e9
    token = STATE.set(state)
    attempts, details, failure, prior_failure = [], None, None, None
    outcome = 'exception'
    env_old = {name: os.environ.get(name) for name in THREAD_ENV}
    os.environ.update(THREAD_ENV)

    def blocked(*args, **kwargs):
        attempts.append({'operation': 'network_call_blocked', 'argument_types': [type(a).__name__ for a in args]})
        raise RuntimeError('Offline worker attempted a Python network operation')

    previous = socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo
    socket.socket.connect = socket.socket.connect_ex = blocked
    socket.create_connection = socket.getaddrinfo = blocked
    try:
        try:
            with _phase('authentication'):
                if actual_sha != expected_sha256 or not pdf.startswith(b'%PDF-'):
                    raise InputIntegrityFailure('Adapted PDF identity/signature differs')
                state.binding_receipts = _verify_bindings(engine)
                state.bindings_authenticated = True
            details = {'poppler': _poppler, 'tesseract': _tesseract,
                       'markitdown': _markitdown, 'docling': _docling}[engine](pdf, output)
            raw_path = output / details['native_file']
            with _phase('serialization'):
                decoded = raw_path.read_bytes().decode('utf-8', 'strict')
            if details['conversion_status'] == 'success':
                outcome = 'ok' if decoded.removeprefix('\ufeff').strip() else 'ok_empty'
            else:
                outcome = 'partial' if details['conversion_status'] == 'partial_success' else 'exception'
        except Exception as exc:  # noqa: BLE001 - retain every failure and native artifact
            failure = _failure(exc)
            outcome = ('input_integrity_failure' if isinstance(exc, InputIntegrityFailure) else
                       'timeout' if isinstance(exc, subprocess.TimeoutExpired) else
                       'invalid_serialization' if isinstance(exc, (UnicodeError, InvalidSerializationFailure)) else 'exception')
        try:
            with _phase('authentication'):
                if state.bindings_authenticated:
                    _verify_bindings(engine)
                for root, pin in state.dependencies:
                    _authenticate(root, pin)
        except InputIntegrityFailure as exc:
            prior_failure, failure, outcome = failure, _failure(exc), 'input_integrity_failure'
        native = next((output / n for n in ('native.md', 'native.txt') if (output / n).is_file()), None)
        usable = False
        if native is not None:
            if native.is_symlink():
                raise InputIntegrityFailure('Native file is a symlink')
            try:
                with _phase('serialization'):
                    data = native.read_bytes()
                    data.decode('utf-8', 'strict')
                usable = outcome not in {'input_integrity_failure', 'invalid_serialization'}
                if engine in ('poppler', 'tesseract'):
                    command_path = output / (engine + '-command.json')
                    command = json.loads(command_path.read_bytes()) if command_path.is_file() else {}
                    usable = usable and command.get('spawn_confirmed') is True and (command.get('exit_code') == 0 or bool(data))
            except UnicodeError as exc:
                prior_failure, failure, outcome = failure, _failure(exc), 'invalid_serialization'
        origins = {}
        for name, module in tuple(sys.modules.items()):
            path = getattr(module, '__file__', None)
            if path and name.startswith(('docling', 'markitdown', 'pdfminer', 'pdfplumber')) and Path(path).is_file():
                origins[name] = {'path': str(Path(path).resolve()), 'sha256': _sha(Path(path))}
        _json(output / 'import-origins.json', origins)
        _json(output / 'dependency-bindings.json', state.binding_receipts)
        record = {'schema_version': 2, 'engine': engine, 'anchor_id': anchor_id,
                  'stream_name': anchor_id + '.pdf', 'technical_outcome': outcome,
                  'serialization_usable': usable, 'input_pdf_sha256': actual_sha,
                  'expected_pdf_sha256': expected_sha256, 'native_file': native.name if native else None,
                  'native_sha256': _sha(native) if native else None, 'details': details,
                  'failure': failure, 'prior_failure': prior_failure, 'network_attempts': attempts,
                  'timings': state.snapshot(), 'ready': state.ready,
                  'timing_boundary': 'Measured phase wall times exclude measured wrapper retention IO. worker_import_constructor covers engine SDK imports/constructor; interpreter/worker module startup is measured externally. Native process/output writing and lazy model initialization inside convert remain in extraction. Retention snapshot stops before final observation/freeze receipt IO; caller measures whole process separately.',
                  'worker_wall_seconds_including_imports': (time.perf_counter_ns() - start) / 1e9,
                  'worker_peak_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  'maximum_native_child_rss_kib': resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                  'process_tree_simultaneous_peak_rss_kib': None,
                  'memory_limit': 'Separate process peaks; no summed or simultaneous tree RSS claim. A child ru_maxrss can inherit the parent high-water mark at exec (equal values were observed in the Docling synthetic control), so the child value does not isolate a native tool launched from a large SDK process.',
                  'interpreter': sys.version, 'finished_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'execution_environment': {name: os.environ.get(name) for name in THREAD_ENV},
                  'automatic_retry': False, 'stratum_or_reference_routing': False,
                  'fidelity_scored': False, 'source_pdf_written_to_disk': False,
                  'instance_policy': 'fresh_process_per_cell; no reuse or cold-cache claim',
                  'sdk_isolation_limit': 'Selected API/native bindings and Python network guards; not a fully hermetic SDK or native network sandbox.'}
        try:
            _json(output / 'observation.json', record)
        except InvalidSerializationFailure:
            record.update(technical_outcome='invalid_serialization', serialization_usable=False, details=None,
                          failure={'type': 'InvalidSerializationFailure', 'message': 'See observation-forensic.txt/json'},
                          metadata_forensic='observation-forensic.json', timings=state.snapshot())
            _json(output / 'observation.json', record)
        files = {}
        for path in sorted(output.rglob('*')):
            if path.is_symlink():
                raise InputIntegrityFailure('Unexpected output symlink')
            if path.is_file():
                files[path.relative_to(output).as_posix()] = _sha(path)
        _json(output / 'freeze.json', {'files': files})
        return record
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo = previous
        for name, value in env_old.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        STATE.reset(token)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine', choices=ENGINES, required=True)
    parser.add_argument('--input-sha256', required=True)
    parser.add_argument('--anchor-id', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    record = run_arm(args.engine, sys.stdin.buffer.read(), args.input_sha256, args.output, anchor_id=args.anchor_id)
    print(json.dumps({'outcome': record['technical_outcome'], 'freeze': _sha(args.output / 'freeze.json')}))
    raise SystemExit(0 if record['technical_outcome'] in {'ok', 'ok_empty'} else 1)


if __name__ == '__main__':
    main()
