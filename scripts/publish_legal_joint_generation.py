"""Publish one verified legal file generation jointly to SQLite and Qdrant.

Local CLI over ``JointPublisher``. It reads an existing file generation store, stages a
NEW SQLite file and a NEW ``atenex_legal_*`` Qdrant collection carrying the same
generation identity, verifies both and only then activates. Rerunning resumes.

It never deletes or recreates a collection and refuses databases it did not create.
``--fail-at`` injects an interruption for crash/resume evidence.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (  # noqa: E402
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.joint_publication import (  # noqa: E402
    MARKER,
    JointGenerationReader,
    JointPublicationError,
    JointPublisher,
    NoActiveJointGeneration,
    OllamaLegalEmbedder,
    QdrantRestIndex,
    collection_name,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import load_inventory  # noqa: E402


def injected_failure(spec: str | None, mode: str, delay: float) -> Callable[[str, int], None]:
    target = None
    if spec is not None:
        stage, _, ordinal = spec.partition(":")
        target = (stage, int(ordinal or 0))

    def checkpoint(stage: str, ordinal: int) -> None:
        print(json.dumps({"checkpoint": stage, "ordinal": ordinal}), file=sys.stderr, flush=True)
        if (stage, ordinal) == target:
            if mode == "exit":
                os._exit(86)  # abrupt: no cleanup, like a killed process
            raise RuntimeError(f"Injected failure at {stage}:{ordinal}")
        if delay and stage == "batch_journalled":
            time.sleep(delay)

    return checkpoint


def status(database: Path, index: QdrantRestIndex, collection: str) -> dict[str, Any]:
    result: dict[str, Any] = {"database": str(database), "collection": collection}
    if database.is_file():
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
            result["generations"] = [
                dict(zip(("generation_id", "state", "passage_count", "vectors_digest"), row,
                         strict=True))
                for row in connection.execute(
                    "SELECT generation_id, state, passage_count, vectors_digest"
                    " FROM legal_generation ORDER BY created_at, generation_id")]
            result["sql_passages"] = dict(connection.execute(
                "SELECT generation_id, COUNT(*) FROM legal_passage GROUP BY generation_id"))
            result["journalled_vectors"] = dict(connection.execute(
                "SELECT generation_id, COUNT(*) FROM legal_vector_journal GROUP BY generation_id"))
            result["active_pointer"] = [row[0] for row in connection.execute(
                "SELECT generation_id FROM legal_active")]
    else:
        result["generations"] = None
    info = index.describe(collection)
    result["vector_collection"] = None if info is None else {
        "size": info.size, "distance": info.distance, "marker": info.metadata.get(MARKER),
        "exact_count": index.count(collection)}
    try:
        active = JointGenerationReader(database, index).active()
        result["reader_active"] = {"generation_id": active.generation_id,
                                   "collection": active.collection,
                                   "passage_count": active.passage_count,
                                   "vectors_digest": active.vectors_digest}
    except NoActiveJointGeneration as exc:
        result["reader_active"] = {"visible": None, "reason": str(exc)}
    except JointPublicationError as exc:
        result["reader_active"] = {"visible": None, "integrity_error": str(exc)}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("publish", "activate", "status"))
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--generation", required=True)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--collection-prefix", required=True)
    parser.add_argument("--qdrant-url", default="http://127.0.0.1:6333")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--model", default="embeddinggemma:bf16-stock")
    parser.add_argument("--vector-size", type=int, default=768)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--no-activate", action="store_true")
    parser.add_argument("--fail-at", help="stage:ordinal, e.g. batch_upserted:40")
    parser.add_argument("--fail-mode", choices=("raise", "exit"), default="raise")
    parser.add_argument("--batch-delay", type=float, default=0.0)
    args = parser.parse_args()
    if args.database.name.startswith("atenex_nova.db"):
        raise SystemExit("Refusing the application database")
    if not (args.store / "generations").is_dir():
        raise SystemExit("File generation store is absent")
    index = QdrantRestIndex(args.qdrant_url, required_prefix=args.collection_prefix)
    collection = collection_name(args.collection_prefix, args.generation)
    if args.command == "status":
        print(json.dumps(status(args.database, index, collection), sort_keys=True))
        return
    store = FileGenerationStore(args.store)
    inventory = load_inventory(store, store.resolve(args.generation))
    publisher = JointPublisher(
        args.database, index, OllamaLegalEmbedder(args.ollama_url, args.model),
        collection_prefix=args.collection_prefix, vector_size=args.vector_size,
        batch_size=args.batch_size,
        checkpoint=injected_failure(args.fail_at, args.fail_mode, args.batch_delay),
    )
    started = time.perf_counter()
    if args.command == "activate":
        digest = publisher.activate(inventory)
    else:
        digest = publisher.publish(inventory, activate=not args.no_activate)
    print(json.dumps({
        "command": args.command, "generation_id": inventory.reference.id,
        "snapshot_id": inventory.reference.snapshot_id, "collection": collection,
        "database": str(args.database), "passages": len(inventory.passages),
        "relations": len(inventory.relations), "vectors_digest": digest,
        "activated": args.command == "activate" or not args.no_activate,
        "wall_seconds": round(time.perf_counter() - started, 3),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
