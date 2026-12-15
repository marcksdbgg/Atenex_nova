"""Build the structural index (norm, article) of a collection from plain-text normative documents.

The index is the SQLite sidecar ``Settings.structural_index_path`` (created on demand; the product database and
Qdrant are never opened). Each norm is given as the text of the document that contains it, e.g. ``pdftotext -raw``
output; the article headings must be in the text.

Usage (from the ``backend`` folder, with the project interpreter)::

    python scripts/build_structural_index.py --collection-id <id> --norm CC=/textos/codigo-civil.txt \\
        --norm CP=/textos/codigo-penal.txt::<document_id>

``--norm KEY=PATH[::DOCUMENT_ID]`` may be repeated; ``KEY`` is a key of the profile's norm catalogue (``--list-norms``
prints them). With ``--keep-better`` a norm already indexed from another document is replaced only by a better
segmentation (complete, then more articles). Exit status 1 when any text has no article heading.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

# Make ``atenex_nova`` importable when run as a plain script.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from atenex_nova.application.policies.evidence_profiles import get_profile  # noqa: E402
from atenex_nova.application.structural_index_builder import StructuralIndexBuilder  # noqa: E402
from atenex_nova.infrastructure.indexes.sqlite_structural_index import (  # noqa: E402
    SqliteStructuralIndex,
)


def _parse_norm(value: str) -> tuple[str, Path, str | None]:
    key, separator, rest = value.partition("=")
    if not separator or not key or not rest:
        raise argparse.ArgumentTypeError("expected KEY=PATH[::DOCUMENT_ID]")
    path, _, document_id = rest.partition("::")
    return key.strip(), Path(path), document_id or None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--collection-id")
    parser.add_argument("--norm", action="append", type=_parse_norm, default=[], metavar="KEY=PATH[::DOCUMENT_ID]")
    parser.add_argument("--profile", default="legal-pe", help="evidence profile whose norm catalogue is used")
    parser.add_argument("--index-path", type=Path, help="SQLite sidecar (default: Settings.structural_index_path)")
    parser.add_argument("--keep-better", action="store_true")
    parser.add_argument("--list-norms", action="store_true")
    args = parser.parse_args(argv)

    catalog = get_profile(args.profile).norm_catalog
    if catalog is None:
        parser.error(f"profile {args.profile!r} has no norm catalogue")
    if args.list_norms:
        for key, name in catalog.names.items():
            print(f"{key}\t{name}")
        return 0
    if not args.collection_id or not args.norm:
        parser.error("--collection-id and at least one --norm are required")
    index_path = args.index_path
    if index_path is None:
        from atenex_nova.shared.config.settings import get_settings

        index_path = get_settings().structural_index_path
    builder = StructuralIndexBuilder(SqliteStructuralIndex(index_path), catalog)
    failed = False
    for key, path, document_id in args.norm:
        text = path.read_text(encoding="utf-8")
        current = SqliteStructuralIndex(index_path).summary(args.collection_id, key) if args.keep_better else None
        indexed = builder.index_norm(args.collection_id, key, text, document_id=document_id,
                                     keep_better=args.keep_better)
        if indexed is None:
            if current is not None:
                print(f"{key}\tkept the existing index ({current.n_articles} articles)")
                continue
            print(f"{key}\tno article heading found in {path}", file=sys.stderr)
            failed = True
            continue
        summary = indexed.summary
        print(f"{key}\tarticles={summary.n_articles}\tmax={summary.max_article}\tcomplete={summary.complete}"
              f"\tcoverage={summary.coverage}")
    print(f"index: {index_path}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
