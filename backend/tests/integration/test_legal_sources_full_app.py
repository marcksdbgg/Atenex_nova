"""Real factory/lifespan in a fresh process and owned SQLite, without services.

No application dependency is replaced. Socket operations and heavyweight model
imports fail before taking effect; the urllib3 IPv6 capability bind is recorded.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any


def _child(backend: Path, root: Path) -> dict[str, Any]:
    sys.path.insert(0, str(backend))
    database = root / "app.sqlite3"
    result: dict[str, Any] = {
        "checks": [], "blocked_socket_operations": [], "model_import_attempts": [],
        "sqlite_connections": [], "lifespan_completed": False,
    }
    required = (
        "fastapi", "starlette", "httpx", "pydantic", "pydantic_settings",
        "sqlalchemy", "sqlmodel", "aiosqlite", "greenlet", "qdrant_client",
        "multipart", "reportlab",
    )
    result["availability"] = {
        name: importlib.util.find_spec(name) is not None for name in required
    }
    if not all(result["availability"].values()):
        result["missing_dependencies"] = [
            name for name, available in result["availability"].items() if not available
        ]
        return result

    for key in list(os.environ):
        if key.startswith("ATENEX_"):
            del os.environ[key]
    os.environ.update(
        ATENEX_PROFILE="test", ATENEX_DEBUG="false", ATENEX_LOG_LEVEL="WARNING",
        ATENEX_DATABASE_URL="sqlite+aiosqlite:///" + database.as_posix(),
        ATENEX_BLOB_STORE_PATH=str(root / "uploads"),
        ATENEX_VISUAL_PAGES_PATH=str(root / "visual"),
        ATENEX_TURBOVEC_PATH=str(root / "vectors"), ATENEX_ENABLE_RERANKER="false", ATENEX_PIPELINE_PRESET="legacy",
    )

    class NoModelImports:
        def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> None:
            if fullname.split(".")[0] in {
                "torch", "tensorflow", "transformers", "sentence_transformers", "docling", "laya",
            }:
                result["model_import_attempts"].append(fullname)
                raise RuntimeError("Model imports are outside this integration test")

    sys.meta_path.insert(0, NoModelImports())

    def guard(event: str, args: tuple[Any, ...]) -> None:
        if event in {
            "socket.connect", "socket.connect_ex", "socket.getaddrinfo", "socket.gethostbyaddr",
            "socket.gethostbyname", "socket.sendto", "socket.bind", "socket.sendmsg",
        }:
            result["blocked_socket_operations"].append({
                "event": event, "phase": result.get("phase"), "address": repr(args[-1]),
                "family": getattr(getattr(args[0], "family", None), "name", None),
                "stack": traceback.format_stack(limit=10),
            })
            raise RuntimeError("Socket operation blocked before execution")
        if event == "sqlite3.connect":
            destination = str(args[0])
            result["sqlite_connections"].append(destination)
            if Path(destination).resolve() != database.resolve():
                raise RuntimeError("SQLite outside the test directory is forbidden")
        if event == "subprocess.Popen":
            raise RuntimeError("Nested processes and services are forbidden")

    sys.addaudithook(guard)

    def check(name: str, actual: Any, expected: Any) -> None:
        result["checks"].append({"name": name, "actual": actual, "expected": expected})
        assert actual == expected, (name, actual, expected)

    started = time.perf_counter()
    try:
        result["phase"] = "real_import"
        import socket
        import sqlite3
        from dataclasses import replace

        from fastapi.testclient import TestClient

        from atenex_nova import main
        from atenex_nova.infrastructure.db import session
        from atenex_nova.legal_evidence import live_app
        from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage
        from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
            FileGenerationStore,
        )
        from atenex_nova.legal_evidence.infrastructure.json_inventory import (
            ARTIFACT,
            publish_inventory,
        )
        from atenex_nova.shared.config.settings import get_settings

        check("database_setting", get_settings().database_url, "sqlite+aiosqlite:///" + database.as_posix())
        check("engine_not_created_by_import", session._engine is None, True)
        store = FileGenerationStore(root / "source-store")
        text = "Regla sintética: no procede. Á 😀."
        passage = LegalPassage(
            "p1", "synthetic-snapshot", "staging",
            InstrumentVersion("v1", "synthetic-law", "a" * 64), "b" * 64,
            3, 3 + len(text), text, page_start=1, page_end=2,
        )
        first = publish_inventory(store, snapshot_id=passage.snapshot_id, passages=[passage], relations=[])
        path = f"/legal-sources/generations/{first.reference.id}/passages/p1"
        result["phase"] = "configured_lifespan"
        with TestClient(live_app.create_legal_app(store)) as client:
            check("real_startup_creates_database", database.is_file(), True)
            check("engine_inside_lifespan", session._engine is not None, True)
            response = client.get("/legal-sources/active")
            check("active_200", response.status_code, 200)
            check("active_generation", response.json()["generation_id"], first.reference.id)
            response = client.get(path)
            check("passage_200", response.status_code, 200)
            check("exact_text", response.json()["passage"]["text"], text)
            check("offsets_unicode", [response.json()["passage"]["start"], response.json()["passage"]["end"]],
                  [3, 3 + len(text)])
            check("no_store", response.headers.get("cache-control"), "no-store")
            check("page_bounds_scope", response.json()["page_bounds_scope"], "passage_only")
            check("source_image_available", response.json()["source_image_available"], False)
            check("legal_correctness", response.json()["legal_correctness"], "not_evaluated")
            other = "Otra regla sintética."
            second = publish_inventory(
                store, snapshot_id=passage.snapshot_id,
                passages=[replace(passage, text=other, end=3 + len(other))], relations=[],
            )
            check("active_advances", client.get("/legal-sources/active").json()["generation_id"], second.reference.id)
            check("old_generation_link", client.get(path).json()["passage"]["text"], text)
            artifact = store.generations / second.reference.id / ARTIFACT
            artifact.write_bytes(artifact.read_bytes() + b" ")
            check("corrupt_active_409", client.get("/legal-sources/active").status_code, 409)
            check("corrupt_passage_409", client.get(
                f"/legal-sources/generations/{second.reference.id}/passages/p1").status_code, 409)
        check("configured_shutdown_disposes", session._engine is None, True)
        result["phase"] = "unconfigured_lifespan"
        with TestClient(live_app.create_legal_app(None)) as client:
            check("unconfigured_active_503", client.get("/legal-sources/active").status_code, 503)
            check("unconfigured_passage_503", client.get(
                "/legal-sources/generations/" + "f" * 64 + "/passages/p1").status_code, 503)
        check("unconfigured_shutdown_disposes", session._engine is None, True)
        result["phase"] = "product_lifespan"
        with TestClient(main.app) as client:  # the corpus-generic product app has no legal routes
            check("product_active_404", client.get("/legal-sources/active").status_code, 404)
            check("product_passage_404", client.get(
                "/legal-sources/generations/" + "f" * 64 + "/passages/p1").status_code, 404)
        check("default_shutdown_disposes", session._engine is None, True)
        with sqlite3.connect(database) as connection:
            tables = sorted(row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'"))
            result["sqlite_tables"] = tables
            result["sqlite_journal_mode"] = connection.execute("PRAGMA journal_mode").fetchone()[0]
        check("actual_schema", {"collections", "documents", "answers", "citations"} <= set(tables), True)
        check("no_model_imports", result["model_import_attempts"], [])
        # An optional urllib3 IPv6 capability bind may be caught during import.
        # Keep it visible; no networking operation was allowed to execute.
        app_sockets = result["blocked_socket_operations"][:]
        check("only_optional_capability_bind_attempted", all(
            event["event"] == "socket.bind" and event["phase"] == "real_import"
            and event["family"] == "AF_INET6" and event["address"] == "('::1', 0)"
            and any("_has_ipv6" in line for line in event["stack"])
            for event in app_sockets), True)
        result["phase"] = "guard_self_test"
        try:
            with socket.socket() as sock:
                sock.connect(("203.0.113.1", 443))
        except RuntimeError:
            result["guard_self_test"] = "blocked_before_connect"
        check("guard_self_test", result.get("guard_self_test"), "blocked_before_connect")
        result["lifespan_completed"] = True
        result["success"] = True
    except Exception as exc:
        result.update(success=False, error=type(exc).__name__ + ": " + str(exc), traceback=traceback.format_exc())
    result["module_origins"] = {
        name: str(module.__file__) for name, module in sorted(sys.modules.items())
        if (name == "atenex_nova" or name.startswith("atenex_nova.")) and getattr(module, "__file__", None)
    }
    result["all_modules_from_backend"] = all(
        Path(origin).resolve().is_relative_to(backend.resolve()) for origin in result["module_origins"].values()
    )
    result["torch_imported"] = "torch" in sys.modules
    result["wall_seconds"] = time.perf_counter() - started
    return result


def test_legal_sources_real_factory_and_sqlite_lifespan(tmp_path: Path) -> None:
    backend = Path(__file__).resolve().parents[2]
    env = {key: value for key, value in os.environ.items() if not key.startswith("ATENEX_")}
    env.update(
        CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
        TOKENIZERS_PARALLELISM="false", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
    )
    receipt = tmp_path / "full-app-result.json"
    completed = subprocess.run(
        [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--child", str(backend), str(tmp_path), str(receipt)],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=45, check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr + (
        receipt.read_text() if receipt.exists() else ""
    )
    result = json.loads(receipt.read_text())
    assert result["success"] and result["lifespan_completed"] and result["all_modules_from_backend"]
    assert not result["torch_imported"]


if __name__ == "__main__":
    if len(sys.argv) != 5 or sys.argv[1] != "--child":
        raise SystemExit("Only the isolated test child entry point is supported")
    value = _child(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    Path(sys.argv[4]).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    raise SystemExit(0 if value.get("success") and value.get("all_modules_from_backend") else 1)
