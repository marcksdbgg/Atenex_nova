"""Synthetic source-only integrity/commit tests; no corpus originals or services."""

import json
import os
import subprocess
import sys
import types
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish_legal_originals_inventory as p


def pdf(marker=b"first"):
    stream = b"q\n% " + marker + b"\nQ\n"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] /Contents 4 0 R >>",
        b"<< /Length "
        + str(len(stream)).encode()
        + b" >>\nstream\n"
        + stream
        + b"endstream",
    ]
    data, offsets = b"%PDF-1.4\n", []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += str(index).encode() + b" 0 obj\n" + obj + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 5\n0000000000 65535 f \n"
    data += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    return (
        data
        + b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n"
        + str(xref).encode()
        + b"\n%%EOF\n"
    )


def fingerprint(root):
    return {
        x.relative_to(root).as_posix(): ("link:" + os.readlink(x))
        if x.is_symlink()
        else p.sha(x.read_bytes())
        for x in root.rglob("*")
        if x.is_file() or x.is_symlink()
    }


def seal(root, body=None):
    if body is None:
        body = {
            x.relative_to(root).as_posix(): p.sha(x.read_bytes())
            for x in root.rglob("*")
            if x.is_file()
            and x.name != p.FREEZE
            and x.relative_to(root).as_posix() != "store/.writer.lock"
        }
    (root / p.FREEZE).write_text(json.dumps(body, sort_keys=True))
    return p.sha((root / p.FREEZE).read_bytes())


@pytest.fixture
def fixture(tmp_path):
    publication = tmp_path / "source-publication"
    store = p.file_generation_store.FileGenerationStore(publication / "store")
    root = tmp_path / "originals"
    (root / "nested").mkdir(parents=True)
    first, second = pdf(), pdf(b"second")
    h1, h2 = p.sha(first), p.sha(second)
    (root / "nested/one.pdf").write_bytes(first)
    (root / "two.pdf").write_bytes(second)
    v1 = p.models.InstrumentVersion("v1", "unknown", h1)
    v2 = p.models.InstrumentVersion("v2", "unknown", h2)
    a = p.models.LegalPassage(
        "p",
        "snapshot 😀",
        "staging",
        v1,
        "raw",
        2,
        8,
        "regla.",
        page_start=1,
        page_end=2,
    )
    b = p.models.LegalPassage("q", "snapshot 😀", "staging", v2, "raw", 0, 7, "Destino")
    edge = p.models.LegalRelation("edge", "p", "q", "refers_to", "p", a.text, True)
    old = p.json_inventory.publish_inventory(
        store, snapshot_id=a.snapshot_id, passages=[a, b], relations=[edge]
    )
    a2 = replace(a, text="Nueva regla.", end=2 + len("Nueva regla."))
    active = p.json_inventory.publish_inventory(
        store,
        snapshot_id=a.snapshot_id,
        passages=[a2, b],
        relations=[replace(edge, evidence_quote=a2.text)],
    )
    (publication / "publication.json").write_text('{"source_only":true}')
    (publication / "source-origins.json").write_text('{"not_copied":true}')
    (publication / "code").mkdir()
    (publication / "code/manifest.json").write_text('{"legacy_code_not_copied":true}')
    pin = seal(publication)
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({h1: "nested/one.pdf"}))
    return types.SimpleNamespace(
        publication=publication,
        pin=pin,
        root=root,
        catalog=catalog,
        h1=h1,
        h2=h2,
        first=first,
        second=second,
        old=old,
        active=active,
        output=tmp_path / "output",
    )


def publish(f, **changes):
    args = {
        "publication": f.publication,
        "pin": f.pin,
        "catalog": f.catalog,
        "originals_root": f.root,
        "output": f.output,
    }
    args.update(changes)
    return p.publish(**args)


def test_success_copies_only_store_retains_history_and_exposes_after_readback(fixture):
    f = fixture
    before = fingerprint(f.publication)
    result = publish(f)
    assert fingerprint(f.publication) == before
    assert result["previous_generation_id"] == f.active.reference.id
    assert result["generation_id"] != f.active.reference.id
    assert result["freeze_sha256"] == p.sha((f.output / p.FREEZE).read_bytes())
    p.authenticate(f.output, result["freeze_sha256"])
    store = p.file_generation_store.FileGenerationStore(f.output / "store")
    current = p.json_inventory.load_active_inventory(store)
    assert current.reference.id == result["generation_id"]
    assert current.reference.snapshot_id == f.active.reference.snapshot_id
    assert (
        tuple(replace(x, generation_id=f.active.reference.id) for x in current.passages)
        == f.active.passages
    )
    assert current.relations == f.active.relations
    for inventory in (f.old, f.active):
        assert (
            p.json_inventory.load_inventory(
                store, store.resolve(inventory.reference.id)
            )
            == inventory
        )
    assert len(current.original_files) == 1
    assert (
        store.read(current.reference.id, current.original_files[0].artifact_name)
        == f.first
    )
    assert not (f.output / "source-origins.json").exists()
    assert not (f.output / "code/manifest.json").exists()
    receipt = json.loads((f.output / "publication.json").read_text())
    assert receipt["source_freeze_sha256"] == f.pin
    assert receipt["query_or_gold_read"] is False
    assert receipt["legal_correctness"] == "not_evaluated"
    assert receipt["new_original_sources"] == [f.h1]
    assert receipt["retained_generation_ids"] == sorted(
        [f.old.reference.id, f.active.reference.id]
    )


def test_can_extend_schema_two_without_dropping_existing_originals(fixture, tmp_path):
    f = fixture
    first = publish(f)
    f.catalog.write_text(json.dumps({f.h2: "two.pdf"}))
    before = fingerprint(f.output)
    second_output = tmp_path / "extended"
    second = publish(
        f, publication=f.output, pin=first["freeze_sha256"], output=second_output
    )
    assert fingerprint(f.output) == before
    store = p.file_generation_store.FileGenerationStore(second_output / "store")
    active = p.json_inventory.load_active_inventory(store)
    assert {o.source_sha256 for o in active.original_files} == {f.h1, f.h2}
    assert first["generation_id"] != second["generation_id"]
    assert p.json_inventory.load_inventory(
        store, store.resolve(first["generation_id"])
    ).original_files


@pytest.mark.parametrize(
    "kind", ["directory", "file", "dangling_symlink", "live_symlink"]
)
def test_existing_output_is_never_replaced(fixture, tmp_path, kind):
    f = fixture
    if kind == "directory":
        f.output.mkdir()
    elif kind == "file":
        f.output.write_text("keep")
    elif kind == "dangling_symlink":
        f.output.symlink_to(tmp_path / "absent")
    else:
        f.output.symlink_to(f.publication, target_is_directory=True)
    before = fingerprint(f.publication)
    with pytest.raises(FileExistsError):
        publish(f)
    assert fingerprint(f.publication) == before


def test_output_cannot_be_inside_source_publication(fixture):
    f = fixture
    with pytest.raises(ValueError, match="overlaps"):
        publish(f, output=f.publication / "new-output")
    assert not (f.publication / "new-output").exists()


@pytest.mark.parametrize(
    "fault",
    [
        "bad_pin",
        "traversal",
        "absolute",
        "backslash",
        "double_slash",
        "bad_hash",
        "changed_bytes",
        "missing_member",
        "duplicate_key",
        "not_object",
        "data_role",
    ],
)
def test_forged_or_unsafe_freeze_rejected_before_staging(fixture, fault):
    f = fixture
    body = json.loads((f.publication / p.FREEZE).read_text())
    if fault == "bad_pin":
        pin = "f" * 64
    elif fault in {"traversal", "absolute", "backslash", "double_slash"}:
        name = {
            "traversal": "../escape",
            "absolute": "/tmp/escape",
            "backslash": "store\\active.json",
            "double_slash": "store//active.json",
        }[fault]
        body[name] = "a" * 64
        pin = seal(f.publication, body)
    elif fault == "bad_hash":
        body["publication.json"] = True
        pin = seal(f.publication, body)
    elif fault == "changed_bytes":
        (f.publication / "publication.json").write_text('{"tampered":true}')
        pin = f.pin
    elif fault == "missing_member":
        del body["store/active.json"]
        pin = seal(f.publication, body)
    elif fault == "duplicate_key":
        key = "publication.json"
        raw = '{"' + key + '":"' + "a" * 64 + '","' + key + '":"' + "b" * 64 + '"}'
        (f.publication / p.FREEZE).write_text(raw)
        pin = p.sha(raw.encode())
    elif fault == "not_object":
        pin = seal(f.publication, [])
    else:
        body["answers.json"] = "a" * 64
        pin = seal(f.publication, body)
    before = fingerprint(f.publication)
    with pytest.raises((ValueError, FileNotFoundError)):
        publish(f, pin=pin)
    assert not f.output.exists()
    assert not list(f.output.parent.glob(".output-staging-*"))
    assert fingerprint(f.publication) == before


@pytest.mark.parametrize(
    "fault",
    [
        "unfrozen_store_file",
        "empty_staging_directory",
        "file_symlink",
        "directory_symlink",
        "lock_bytes",
    ],
)
def test_unsafe_or_unfrozen_store_is_not_copied(fixture, tmp_path, fault):
    f = fixture
    target = f.publication / "store"
    if fault == "unfrozen_store_file":
        (target / "extra.json").write_text("unknown")
    elif fault == "empty_staging_directory":
        (target / "generations/.staging-partial").mkdir()
    elif fault == "lock_bytes":
        (target / ".writer.lock").write_bytes(b"not an advisory empty lock")
    elif fault == "file_symlink":
        artifact = target / "active.json"
        outside = tmp_path / "outside.json"
        outside.write_bytes(artifact.read_bytes())
        artifact.unlink()
        artifact.symlink_to(outside)
    else:
        generations = target / "generations"
        generations.rename(tmp_path / "external-generations")
        generations.symlink_to(
            tmp_path / "external-generations", target_is_directory=True
        )
    before = fingerprint(f.publication)
    with pytest.raises(ValueError):
        publish(f)
    assert fingerprint(f.publication) == before
    assert not f.output.exists()


@pytest.mark.parametrize(
    "fault",
    [
        "unknown_source",
        "wrong_pdf",
        "html",
        "absolute",
        "traversal",
        "symlink",
        "parent_symlink",
        "duplicate_key",
        "not_object",
    ],
)
def test_bad_catalog_leaves_staging_but_preserves_original(fixture, tmp_path, fault):
    f = fixture
    body = {f.h1: "nested/one.pdf"}
    if fault == "unknown_source":
        body = {"f" * 64: "does-not-exist.pdf"}
    elif fault == "wrong_pdf":
        body = {f.h1: "two.pdf"}
    elif fault == "html":
        (f.root / "nested/one.pdf").write_bytes(b"<html>not PDF</html>")
    elif fault == "absolute":
        body = {f.h1: str(f.root / "nested/one.pdf")}
    elif fault == "traversal":
        body = {f.h1: "../originals/nested/one.pdf"}
    elif fault == "symlink":
        path = f.root / "nested/one.pdf"
        path.unlink()
        path.symlink_to(f.root / "two.pdf")
    elif fault == "parent_symlink":
        (f.root / "nested").rename(f.root / "actual")
        (f.root / "nested").symlink_to(f.root / "actual", target_is_directory=True)
    elif fault == "duplicate_key":
        f.catalog.write_text(
            '{"' + f.h1 + '":"nested/one.pdf","' + f.h1 + '":"two.pdf"}'
        )
    else:
        body = []
    if fault != "duplicate_key":
        f.catalog.write_text(json.dumps(body))
    before = fingerprint(f.publication)
    with pytest.raises(RuntimeError, match="preserved staging") as rejected:
        publish(f)
    if fault == "unknown_source":
        assert isinstance(rejected.value.__cause__, ValueError)
        assert "Catalog source is not a source" in str(rejected.value.__cause__)
    assert fingerprint(f.publication) == before
    assert not f.output.exists()
    stages = list(f.output.parent.glob(".output-staging-*"))
    assert len(stages) == 1
    assert (stages[0] / "failure.json").is_file()


def test_receipt_failure_preserves_private_new_generation_and_allows_fresh_retry(
    fixture, monkeypatch
):
    f = fixture
    before = fingerprint(f.publication)
    original = p.write_json

    def fail_receipt(path, value):
        if path.name == "publication.json":
            raise OSError("synthetic receipt failure")
        return original(path, value)

    with monkeypatch.context() as scope:
        scope.setattr(p, "write_json", fail_receipt)
        with pytest.raises(RuntimeError, match="preserved staging"):
            publish(f)
    assert not f.output.exists() and fingerprint(f.publication) == before
    stage = next(iter(f.output.parent.glob(".output-staging-*")))
    assert p.json_inventory.load_active_inventory(
        p.file_generation_store.FileGenerationStore(stage / "store")
    ).original_files
    result = publish(f)
    assert (
        f.output.is_dir()
        and stage.is_dir()
        and result["generation_id"] != f.active.reference.id
    )
    assert fingerprint(f.publication) == before


def test_concurrent_destination_wins_and_atomic_commit_never_replaces_it(
    fixture, monkeypatch
):
    f = fixture
    original = p.expose

    def concurrent(staging, output):
        output.mkdir()
        (output / "keep").write_text("other owner")
        original(staging, output)

    monkeypatch.setattr(p, "expose", concurrent)
    with pytest.raises(RuntimeError, match="preserved staging"):
        publish(f)
    assert (f.output / "keep").read_text() == "other owner"
    assert not (f.output / "store").exists()
    assert (
        next(iter(f.output.parent.glob(".output-staging-*"))) / "failure.json"
    ).exists()


def test_no_renameat2_fails_closed_without_unsafe_fallback(fixture, monkeypatch):
    f = fixture
    monkeypatch.setattr(p.ctypes, "CDLL", lambda *a, **kw: types.SimpleNamespace())
    with pytest.raises(RuntimeError, match="preserved staging"):
        publish(f)
    assert not f.output.exists()


def test_noop_does_not_pretend_to_create_a_new_generation(fixture, tmp_path):
    f = fixture
    first = publish(f)
    before = fingerprint(f.output)
    with pytest.raises(RuntimeError, match="preserved staging"):
        publish(
            f,
            publication=f.output,
            pin=first["freeze_sha256"],
            output=tmp_path / "noop",
        )
    assert fingerprint(f.output) == before


def test_catalog_change_after_private_publish_is_detected(fixture, monkeypatch):
    f = fixture
    original = p.json_inventory.publish_inventory

    def mutate(*args, **kwargs):
        result = original(*args, **kwargs)
        f.catalog.write_text(json.dumps({f.h2: "two.pdf"}))
        return result

    monkeypatch.setattr(p.json_inventory, "publish_inventory", mutate)
    with pytest.raises(RuntimeError, match="preserved staging"):
        publish(f)
    assert not f.output.exists()


def test_isolated_cli_has_no_services_and_produces_authentic_output(fixture):
    f = fixture
    script = Path(p.__file__).resolve()
    env = {
        **os.environ,
        "CUDA_VISIBLE_DEVICES": "",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
    }
    argv = [
        sys.executable,
        "-I",
        "-B",
        str(script),
        "--publication",
        str(f.publication),
        "--pin",
        f.pin,
        "--catalog",
        str(f.catalog),
        "--originals-root",
        str(f.root),
        "--output",
        str(f.output),
    ]
    result = subprocess.run(
        argv,
        cwd=f.output.parent,
        env=env,
        text=True,
        capture_output=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    receipt = json.loads(result.stdout)
    p.authenticate(f.output, receipt["freeze_sha256"])


@pytest.mark.parametrize("name", ["failure.json", "rejected-freeze.json"])
@pytest.mark.parametrize("kind", ["regular", "dangling", "cycle"])
def test_unlisted_failure_marker_cannot_promote_private_staging(fixture, name, kind):
    f = fixture
    p.authenticate(f.publication, f.pin)  # Accepted positive before the mutation.
    marker = f.publication / name
    if kind == "regular":
        marker.write_text("failed")
    elif kind == "dangling":
        marker.symlink_to(f.publication / "missing-marker-target")
    else:
        marker.symlink_to(marker.name)
    before = fingerprint(f.publication)
    with pytest.raises(ValueError, match="Failed publication"):
        publish(f)
    assert fingerprint(f.publication) == before
    assert not f.output.exists()
    marker.unlink()
    p.authenticate(f.publication, f.pin)
