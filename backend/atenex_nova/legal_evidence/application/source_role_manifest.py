"""Research tooling: the ``atenex-sources.json`` manifest of a legal corpus folder from the inventory's roles.

The product ingests files and reads a document's ``source_role`` from a generic sidecar manifest
(``application/policies/source_role_policy.py``); here the roles come from the legal inventory
(``InstrumentVersion.authority_role``) and files are matched to inventory sources by their SHA256, the same identity
the product stores as the document checksum. Roles still ``unknown`` in the inventory are left out.

Usage (no network, read-only except the output file)::

    python -m atenex_nova.legal_evidence.application.source_role_manifest GENERATION_STORE CORPUS_DIR [OUT.json]

``GENERATION_STORE`` is a ``FileGenerationStore`` root; its verified active inventory is read.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path

from atenex_nova.legal_evidence.domain.models import LegalPassage

UNKNOWN_ROLE = "unknown"


def roles_by_source(passages: Iterable[LegalPassage]) -> dict[str, str]:
    """``source_sha256 -> authority_role``; a source with conflicting known roles is rejected."""
    roles: dict[str, str] = {}
    for passage in passages:
        role = passage.version.authority_role
        if not role or role == UNKNOWN_ROLE:
            continue
        sha = passage.version.source_sha256
        if roles.setdefault(sha, role) != role:
            raise ValueError(f"source {sha} has conflicting authority roles: {roles[sha]} / {role}")
    return roles


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def manifest_for_folder(folder: Path, roles: Mapping[str, str]) -> dict[str, str]:
    """``relative POSIX path -> role`` for every file of ``folder`` whose SHA256 has a known role."""
    manifest: dict[str, str] = {}
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        role = roles.get(_sha256(path))
        if role:
            manifest[path.relative_to(folder).as_posix()] = role
    return manifest


def main(argv: list[str]) -> int:
    if len(argv) not in {2, 3}:
        print(__doc__, file=sys.stderr)
        return 2
    from atenex_nova.legal_evidence.infrastructure.file_generation_store import FileGenerationStore
    from atenex_nova.legal_evidence.infrastructure.json_inventory import load_active_inventory

    inventory = load_active_inventory(FileGenerationStore(Path(argv[0])))
    folder = Path(argv[1])
    manifest = manifest_for_folder(folder, roles_by_source(inventory.passages))
    output = Path(argv[2]) if len(argv) == 3 else folder / "atenex-sources.json"
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(manifest)} files with a role -> {output}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main(sys.argv[1:]))
