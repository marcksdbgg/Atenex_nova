"""Republish an authenticated source-only store with optional PDF originals.

Offline/local CLI. No queries, answers, model/service calls or corpus extraction.
The source publication is never opened as a writable GenerationStore.
"""

from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path, PurePosixPath
from typing import Any

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
from atenex_nova.legal_evidence.domain import generation_store, models
from atenex_nova.legal_evidence.infrastructure import (
    file_generation_store,
    json_inventory,
)

FREEZE = "freeze-manifest-v1.json"
SHA = re.compile(r"[a-f0-9]{64}")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def loads(data: bytes) -> Any:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            require(key not in result, "Duplicate JSON key")
            result[key] = value
        return result

    def constant(value: str) -> None:
        raise ValueError("Non-finite JSON constant: " + value)

    return json.loads(data, object_pairs_hook=pairs, parse_constant=constant)


def relative(name: object) -> PurePosixPath:
    require(
        isinstance(name, str)
        and bool(name)
        and "\\" not in name
        and "\x00" not in name,
        "Unsafe relative member path",
    )
    path = PurePosixPath(name)
    require(
        not path.is_absolute()
        and str(path) == name
        and all(p not in (".", "..") for p in path.parts),
        "Unsafe relative member path",
    )
    return path


def root_path(path: Path) -> Path:
    path = Path(os.path.abspath(path))
    require(
        path.is_dir() and not path.is_symlink(),
        "Root must be an existing regular directory",
    )
    for part in [path, *path.parents]:
        require(not part.is_symlink(), "Symlink root/ancestor is not permitted")
    return path


def member(root: Path, name: str) -> Path:
    parts = relative(name).parts
    path = root
    for part in parts:
        path /= part
        require(not path.is_symlink(), "Symlink member/ancestor is not permitted")
    require(
        path.resolve(strict=True).is_relative_to(root)
        and stat.S_ISREG(path.stat().st_mode),
        "Member must be a regular file inside its root",
    )
    return path


def read_file(path: Path) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb") as stream:
        require(
            stat.S_ISREG(os.fstat(stream.fileno()).st_mode),
            "Input must be a regular file",
        )
        return stream.read()


def authenticate(publication: Path, pin: str) -> dict[str, str]:
    for name in ("failure.json", "rejected-freeze.json"):
        marker = publication / name
        require(
            not marker.exists() and not marker.is_symlink(),
            "Failed publication marker is present",
        )
    require(
        isinstance(pin, str) and SHA.fullmatch(pin) is not None,
        "External freeze pin must be lowercase SHA256",
    )
    data = read_file(member(publication, FREEZE))
    require(sha(data) == pin, "Publication freeze pin mismatch")
    body = loads(data)
    require(
        isinstance(body, dict) and bool(body),
        "Freeze must be a nonempty path-to-SHA object",
    )
    # Validate every declared path/hash before opening any declared member.
    for name, expected in body.items():
        relative(name)
        require(
            name != FREEZE
            and isinstance(expected, str)
            and SHA.fullmatch(expected) is not None,
            "Invalid frozen member/hash",
        )
        require(
            name.startswith("store/")
            or (name.startswith("code/") and name.endswith(".py"))
            or name
            in {
                "publication.json",
                "source-origins.json",
                "verification-v1.json",
                "code/manifest.json",
            },
            "Not a source-publication member role",
        )
    store_members(publication, body)
    for name, expected in body.items():
        require(
            sha(read_file(member(publication, name))) == expected,
            "Frozen member changed: " + name,
        )
    require("store/active.json" in body, "Frozen store/active.json is mandatory")
    return body


def store_members(publication: Path, frozen: Mapping[str, str]) -> dict[str, str]:
    expected = {
        name.removeprefix("store/"): value
        for name, value in frozen.items()
        if name.startswith("store/") and name != "store/.writer.lock"
    }
    require(
        any(name.startswith("generations/") for name in expected),
        "Frozen generation members are mandatory",
    )
    for name in expected:
        require(
            name == "active.json"
            or re.fullmatch(
                r"generations/[a-f0-9]{64}/(?:manifest\.json|legal-inventory\.json|source-[a-f0-9]{64}\.pdf)",
                name,
            ),
            "Not a legal source store member role",
        )
    root = publication / "store"
    require(
        root.is_dir() and not root.is_symlink(),
        "Source store directory is unavailable/unsafe",
    )
    allowed_dirs = {"."}
    for name in expected:
        allowed_dirs.update(str(p) for p in PurePosixPath(name).parents)
    actual = set()
    for directory, dirs, files in os.walk(root, followlinks=False):
        here = Path(directory)
        for name in dirs:
            path = here / name
            require(
                not path.is_symlink()
                and path.relative_to(root).as_posix() in allowed_dirs,
                "Unexpected or symlink store directory",
            )
        for name in files:
            path = here / name
            require(
                not path.is_symlink() and stat.S_ISREG(path.stat().st_mode),
                "Unsafe store member",
            )
            rel = path.relative_to(root).as_posix()
            if rel == ".writer.lock":
                require(
                    path.stat().st_size == 0, "Unexpected source writer lock content"
                )
            else:
                actual.add(rel)
    require(
        actual == set(expected),
        "Store files must be exactly covered by frozen membership",
    )
    return expected


def catalog_entries(
    catalog: Path, originals_root: Path, source_hashes: set[str]
) -> tuple[dict[str, bytes], dict[str, Any]]:
    catalog = Path(os.path.abspath(catalog))
    # A catalog may live apart from originals_root; its own ancestry must also be safe.
    root_path(catalog.parent)
    raw = read_file(member(catalog.parent, catalog.name))
    body = loads(raw)
    require(
        isinstance(body, dict) and bool(body),
        "Catalog must be a nonempty source-SHA-to-relative-path object",
    )
    for key, name in body.items():
        require(
            isinstance(key, str)
            and SHA.fullmatch(key) is not None
            and key in source_hashes,
            "Catalog source is not a source of the authenticated inventory",
        )
        relative(name)
    blobs = {}
    entries = {}
    for key, name in body.items():
        data = read_file(member(originals_root, name))
        require(
            data.startswith(b"%PDF-") and sha(data) == key,
            "Original PDF signature/hash mismatch",
        )
        blobs[key] = data
        entries[key] = {"relative_path": name, "sha256": key, "byte_length": len(data)}
    return blobs, {
        "catalog_sha256": sha(raw),
        "catalog_path": str(catalog),
        "originals_root": str(originals_root),
        "entries": entries,
    }


def write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def write_json(path: Path, value: object) -> None:
    write_bytes(
        path,
        (
            json.dumps(
                value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False
            )
            + "\n"
        ).encode(),
    )


def code_files() -> dict[str, Path]:
    result = {"code/scripts/" + Path(__file__).name: Path(__file__).resolve()}
    modules = [generation_store, models, file_generation_store, json_inventory]
    for module in modules:
        source = Path(module.__file__).resolve()
        require(
            source.is_relative_to(BACKEND.resolve()), "Foreign backend module imported"
        )
        result["code/backend/" + source.relative_to(BACKEND.resolve()).as_posix()] = (
            source
        )
        parent = source.parent
        while parent != BACKEND.resolve():
            init = parent / "__init__.py"
            require(
                init.is_file() and not init.is_symlink(),
                "Explicit package init required",
            )
            package_name = ".".join(init.relative_to(BACKEND.resolve()).parts[:-1])
            package = sys.modules.get(package_name)
            require(
                package is not None and Path(package.__file__).resolve() == init,
                "Foreign backend package imported",
            )
            result["code/backend/" + init.relative_to(BACKEND.resolve()).as_posix()] = (
                init
            )
            parent = parent.parent
    test = (
        Path(__file__).resolve().parent
        / "tests/test_publish_legal_originals_inventory.py"
    )
    require(test.is_file(), "Frozen publisher test source is mandatory")
    result["code/scripts/tests/" + test.name] = test
    return result


def no_overlap(publication: Path, output: Path) -> Path:
    # Check existence before resolving: a dangling link also reserves the destination.
    require(".." not in Path(output).parts, "Unsafe output traversal")
    output = Path(os.path.abspath(output))
    if output.exists() or output.is_symlink():
        raise FileExistsError("Preserve existing output")
    for path in output.parents:
        require(not path.is_symlink(), "Symlink output ancestor is not permitted")
    require(
        not output.is_relative_to(publication)
        and not publication.is_relative_to(output),
        "Output overlaps the source publication",
    )
    return output


def expose(staging: Path, output: Path) -> None:
    """Linux no-replace atomic commit, with no unsafe rename fallback."""
    library = ctypes.CDLL(None, use_errno=True)
    function = getattr(library, "renameat2", None)
    if function is None:
        raise RuntimeError("Atomic no-replace directory rename is unavailable")
    function.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    function.restype = ctypes.c_int
    if function(-100, os.fsencode(staging), -100, os.fsencode(output), 1) != 0:
        code = ctypes.get_errno()
        if code == errno.EEXIST:
            raise FileExistsError("Concurrent output appeared; preserve both outputs")
        raise OSError(code, "Atomic no-replace directory rename failed")


def _sync_directories(root: Path) -> None:
    directories = [root, *(p for p in root.rglob("*") if p.is_dir())]
    for path in sorted(directories, key=lambda p: len(p.parts), reverse=True):
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def publish(
    publication: Path, pin: str, catalog: Path, originals_root: Path, output: Path
) -> dict[str, str]:
    publication = root_path(publication)
    originals_root = root_path(originals_root)
    output = no_overlap(publication, output)
    frozen = authenticate(publication, pin)
    copied = store_members(publication, frozen)
    sources = code_files()
    producer = {name: sha(read_file(source)) for name, source in sources.items()}
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(
        tempfile.mkdtemp(prefix="." + output.name + "-staging-", dir=output.parent)
    )
    try:
        for name, expected in copied.items():
            data = read_file(member(publication, "store/" + name))
            require(sha(data) == expected, "Store changed during copy")
            write_bytes(staging / "store" / name, data)
        store = file_generation_store.FileGenerationStore(staging / "store")
        previous = json_inventory.load_active_inventory(store)
        retained = {}
        for folder in sorted(store.generations.iterdir()):
            require(
                folder.is_dir()
                and not folder.is_symlink()
                and SHA.fullmatch(folder.name) is not None,
                "Unexpected generation directory",
            )
            inventory = json_inventory.load_inventory(store, store.resolve(folder.name))
            retained[folder.name] = inventory
        blobs, original_receipt = catalog_entries(
            catalog,
            originals_root,
            {p.version.source_sha256 for p in previous.passages},
        )
        existing = {
            o.source_sha256: store.read(previous.reference.id, o.artifact_name)
            for o in previous.original_files
        }
        require(bool(set(blobs) - set(existing)), "Catalog adds no new original source")
        merged = {**existing, **blobs}
        current = json_inventory.publish_inventory(
            store,
            snapshot_id=previous.reference.snapshot_id,
            passages=previous.passages,
            relations=previous.relations,
            originals=merged,
        )
        require(
            current.reference.id != previous.reference.id,
            "A distinct generation must be created",
        )
        require(
            json_inventory.load_active_inventory(store) == current,
            "New active readback differs",
        )
        require(
            tuple(
                replace(p, generation_id=previous.reference.id)
                for p in current.passages
            )
            == previous.passages
            and current.relations == previous.relations,
            "Passages, IDs, snapshot or relations changed",
        )
        for identity, inventory in retained.items():
            require(
                json_inventory.load_inventory(store, store.resolve(identity))
                == inventory,
                "Historical generation readback differs",
            )
        for name, expected in copied.items():
            if name != "active.json":
                require(
                    sha(read_file(staging / "store" / name)) == expected,
                    "Copied history bytes changed",
                )
        for name, source in sources.items():
            data = read_file(source)
            require(
                sha(data) == producer[name], "Producer code changed during publication"
            )
            write_bytes(staging / name, data)
        # Reauthenticate every input before writing final receipts/commit.
        require(authenticate(publication, pin) == frozen, "Source publication changed")
        again, again_receipt = catalog_entries(
            catalog,
            originals_root,
            {p.version.source_sha256 for p in previous.passages},
        )
        require(
            again == blobs and again_receipt == original_receipt,
            "Catalog/originals changed during publication",
        )
        receipt = {
            "status": "Verified",
            "scope": "Local source identity/copy/readback only",
            "source_publication": str(publication),
            "source_freeze_sha256": pin,
            "source_member_hashes": frozen,
            "copied_store_member_hashes": copied,
            "snapshot_id": current.reference.snapshot_id,
            "previous_generation_id": previous.reference.id,
            "new_generation_id": current.reference.id,
            "retained_generation_ids": sorted(retained),
            "passages": len(current.passages),
            "relations": len(current.relations),
            "previous_original_sources": sorted(existing),
            "new_original_sources": sorted(set(blobs) - set(existing)),
            "published_original_sources": sorted(merged),
            "original_catalog": original_receipt,
            "producer_sha256": producer,
            "final_output": str(output),
            "query_or_gold_read": False,
            "legal_correctness": "not_evaluated",
            "source_text_fidelity": "not_evaluated",
            "limits": [
                "PDF signature/hash is not complete parsing or legal fidelity.",
                "Snapshot, passage data and documentary version metadata are preserved, not legally re-adjudicated.",
                "No API, SQL/Qdrant, model, OCR, retrieval or generation activation is performed.",
                "The source writer lock is not copied; original publication bytes are never modified.",
                "Atomic exposure requires Linux renameat2 no-replace; final-rename crash durability is not certified.",
            ],
        }
        write_json(staging / "publication.json", receipt)
        output_members = {
            p.relative_to(staging).as_posix(): sha(read_file(p))
            for p in sorted(staging.rglob("*"))
            if p.is_file() and p.relative_to(staging).as_posix() != "store/.writer.lock"
        }
        write_json(staging / FREEZE, output_members)
        output_pin = sha(read_file(staging / FREEZE))
        authenticate(staging, output_pin)
        _sync_directories(staging)
        # Last fallible artifact operation. Never replace a concurrent destination.
        expose(staging, output)
        return {
            "output": str(output),
            "freeze_sha256": output_pin,
            "previous_generation_id": previous.reference.id,
            "generation_id": current.reference.id,
        }
    except Exception as exc:
        try:
            write_json(
                staging / "failure.json",
                {
                    "error_class": type(exc).__name__,
                    "error": str(exc),
                    "status": "Historical",
                    "public_output_committed": False,
                },
            )
        except (OSError, TypeError, ValueError) as diagnostic:
            raise RuntimeError(
                "Publication incomplete; diagnostic failed ("
                + type(diagnostic).__name__
                + "); inspect preserved staging: "
                + str(staging)
            ) from exc
        raise RuntimeError(
            "Publication incomplete; inspect preserved staging: " + str(staging)
        ) from exc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("publication", "catalog", "originals-root", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pin", required=True)
    args = parser.parse_args()
    result = publish(
        args.publication, args.pin, args.catalog, args.originals_root, args.output
    )
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
