"""Source roles at ingestion: a generic mechanism; the role values are corpus data.

A document's ``source_role`` (e.g. ``primary_norm``, ``manual``, ``specification``, ``tutorial``) is read by retrieval
(``metadata["source_role"]`` of every hit of that document) and moved down by the source-role prior when the evidence
profile or ``retrieval_demoted_source_roles`` lists it as secondary. Roles come from, in this order:

1. the explicit role of a single upload or local import;
2. ``source_roles`` rules of a folder import (``[{"glob": "manuales/**", "role": "manual"}]``; first match wins;
   globs match the path relative to the imported folder, ``**`` crosses directories);
3. a sidecar manifest at the root of the imported folder, ``atenex-sources.json`` (``{"path": "role"}`` or
   ``[{"path"|"glob": ..., "role": ...}]``) or ``atenex-sources.csv`` (``path,role`` rows, optional header). Exact paths
   win over globs. The manifest itself is not ingested.

Roles are free-form labels: surrounding whitespace is removed, at most 80 characters, no control characters.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

MANIFEST_NAMES = ("atenex-sources.json", "atenex-sources.csv")
MAX_ROLE_LENGTH = 80
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def normalize_role(role: str | None) -> str:
    """The stored form of a role ('' for none); raises ``ValueError`` for an invalid label."""
    value = (role or "").strip()
    if len(value) > MAX_ROLE_LENGTH:
        raise ValueError(f"source_role is longer than {MAX_ROLE_LENGTH} characters")
    if _CONTROL.search(value):
        raise ValueError("source_role contains control characters")
    return value


def _normalize_path(path: str) -> str:
    return "/".join(part for part in path.replace("\\", "/").strip().strip("/").split("/") if part and part != ".")


def glob_matches(pattern: str, relative_path: str) -> bool:
    """``fnmatch``-style match on a POSIX relative path; ``**`` may span directories, ``*`` may not."""
    path = _normalize_path(relative_path)
    normalized = _normalize_path(pattern)
    regex = ""
    index = 0
    while index < len(normalized):
        char = normalized[index]
        if normalized.startswith("**/", index):
            regex += "(?:.*/)?"
            index += 3
            continue
        if normalized.startswith("**", index):
            regex += ".*"
            index += 2
            continue
        regex += {"*": "[^/]*", "?": "[^/]"}.get(char, re.escape(char))
        index += 1
    return re.fullmatch(regex, path) is not None


@dataclass(frozen=True)
class SourceRoleRule:
    glob: str
    role: str

    def __post_init__(self) -> None:
        if not self.glob.strip():
            raise ValueError("a source role rule needs a glob")
        object.__setattr__(self, "role", normalize_role(self.role))


@dataclass(frozen=True)
class SourceRoleManifest:
    exact: Mapping[str, str]
    globs: tuple[SourceRoleRule, ...] = ()

    def role_for(self, relative_path: str) -> str | None:
        path = _normalize_path(relative_path)
        if path in self.exact:
            return self.exact[path]
        return next((rule.role for rule in self.globs if glob_matches(rule.glob, path)), None)


def _entries(pairs: Iterable[tuple[str, str]]) -> SourceRoleManifest:
    exact: dict[str, str] = {}
    globs: list[SourceRoleRule] = []
    for raw_path, raw_role in pairs:
        path = _normalize_path(str(raw_path))
        if not path:
            continue
        role = normalize_role(str(raw_role))
        if any(char in path for char in "*?["):
            globs.append(SourceRoleRule(path, role))
        else:
            exact[path] = role
    return SourceRoleManifest(exact, tuple(globs))


def parse_manifest(name: str, content: str) -> SourceRoleManifest:
    """Parse a manifest body (``.json`` or ``.csv`` by file name)."""
    if name.endswith(".json"):
        data = json.loads(content)
        if isinstance(data, dict):
            return _entries((str(k), str(v)) for k, v in data.items())
        if isinstance(data, list):
            return _entries((str(item.get("path") or item.get("glob") or ""), str(item.get("role") or ""))
                            for item in data if isinstance(item, dict))
        raise ValueError("atenex-sources.json must be an object or a list")
    rows = [row for row in csv.reader(io.StringIO(content)) if row and any(cell.strip() for cell in row)]
    if rows and [cell.strip().lower() for cell in rows[0][:2]] == ["path", "role"]:
        rows = rows[1:]
    if any(len(row) < 2 for row in rows):
        raise ValueError("atenex-sources.csv rows need two columns: path,role")
    return _entries((row[0], row[1]) for row in rows)


def load_manifest(folder: Path) -> SourceRoleManifest | None:
    """The sidecar manifest of ``folder`` (JSON first), or ``None``."""
    for name in MANIFEST_NAMES:
        path = folder / name
        if path.is_file():
            return parse_manifest(name, path.read_text(encoding="utf-8-sig"))
    return None


def is_manifest(relative_path: str) -> bool:
    return PurePosixPath(_normalize_path(relative_path)).as_posix() in MANIFEST_NAMES


def resolve_role(relative_path: str, *, rules: Sequence[SourceRoleRule] = (),
                 manifest: SourceRoleManifest | None = None) -> str:
    """Role of one imported file: request rules first (first match), then the manifest; '' when none applies."""
    for rule in rules:
        if glob_matches(rule.glob, relative_path):
            return rule.role
    if manifest is not None:
        role = manifest.role_for(relative_path)
        if role is not None:
            return role
    return ""
