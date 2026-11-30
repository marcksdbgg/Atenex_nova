#!/usr/bin/env python3
"""Freeze legal inputs and extract review candidates; never certify legal accuracy.

Standard-library CLI. Originals and legacy offsets remain untouched. A snapshot is
content-addressed, verified on resume, and published only after every copy matches.
Extraction is single-writer, page-resumable and deliberately excludes all output
from benchmark eligibility until independent review has been supplied elsewhere.
"""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from audit_research_corpus import confined, sha256
from reconcile_legal_catalog import reconcile


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


@contextmanager
def writer_lock(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def run(args, timeout=120):
    result = subprocess.run([str(x) for x in args], capture_output=True, check=False,
                            timeout=timeout, env={**os.environ, "OMP_THREAD_LIMIT": "1",
                                                  "LC_ALL": "C"})
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed ({result.returncode}): "
                           + result.stderr.decode(errors="replace")[:1500])
    return result.stdout.decode("utf-8"), result.stderr.decode("utf-8", errors="replace")


def freeze(corpus, output):
    corpus, output = corpus.resolve(strict=True), output.resolve()
    if output.is_relative_to(corpus) or corpus.is_relative_to(output):
        raise ValueError("Snapshot output and original corpus must be disjoint")
    report = reconcile(corpus)
    if report["issues"]:
        raise ValueError(f"Catalog reconciliation failed: {report['issues']}")
    files = {"00_catalogo/catalogo.json": report["catalog_sha256"],
             "00_catalogo/indice.html": report["html_sha256"]}
    for doc in report["documents"]:
        for kind in ("source", "text"):
            files[doc[kind + "_path"]] = doc[kind + "_sha256"]
    identity = {"schema_version": 1, "files": files}
    snapshot_id = "legal-" + digest(identity)
    target = output / snapshot_id
    with writer_lock(output):
        if target.exists():
            verify_snapshot(target)
            return target
        staging = output / (snapshot_id + ".staging")
        staging.mkdir(exist_ok=True)
        for relative, expected in files.items():
            source = confined(corpus, relative)
            dest = confined(staging / "inputs", relative)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.is_file() or sha256(dest) != expected:
                shutil.copyfile(source, dest)
            if sha256(dest) != expected or sha256(source) != expected:
                raise ValueError(f"Input changed during freeze: {relative}")
        manifest = {**identity, "snapshot_id": snapshot_id,
                    "created_at_utc": datetime.now(timezone.utc).isoformat(),
                    "source_root": str(corpus), "reconciliation": report}
        atomic_json(staging / "manifest.json", manifest)
        verify_snapshot(staging)
        staging.rename(target)
    return target


def verify_snapshot(snapshot):
    manifest = json.loads((snapshot / "manifest.json").read_text())
    identity = {k: manifest[k] for k in ("schema_version", "files")}
    if manifest["snapshot_id"] != "legal-" + digest(identity):
        raise ValueError("Snapshot manifest identity mismatch")
    for relative, expected in manifest["files"].items():
        if sha256(confined(snapshot / "inputs", relative)) != expected:
            raise ValueError(f"Snapshot contamination: {relative}")
    return manifest


def pdf_pages(path):
    text, _ = run(["pdfinfo", path])
    match = re.search(r"^Pages:\s+(\d+)$", text, re.MULTILINE)
    if not match:
        raise ValueError(f"Missing PDF page count: {path}")
    return int(match.group(1))


def split_pdf_text(text, expected):
    pages = text.split("\f")
    if pages and not pages[-1]:
        pages.pop()
    if len(pages) != expected:
        raise ValueError(f"Page separator mismatch: expected {expected}, got {len(pages)}")
    return pages


def tool_version(command):
    result = subprocess.run(command, capture_output=True, timeout=20, check=False)
    if result.returncode:
        raise RuntimeError(f"Unavailable tool: {command[0]}")
    return (result.stdout + result.stderr).decode(errors="replace").splitlines()[0]


def extract(snapshot, output, tessdata=None, ids=None, max_pages=None, dpi=200):
    snapshot, output = snapshot.resolve(strict=True), output.resolve()
    manifest = verify_snapshot(snapshot)
    original = Path(manifest["source_root"]).resolve()
    for protected in (snapshot, original):
        if output.is_relative_to(protected) or protected.is_relative_to(output):
            raise ValueError("Extraction output must be disjoint from source and snapshot")
    config = {"schema_version": 1, "script_sha256": sha256(Path(__file__)),
              "snapshot_id": manifest["snapshot_id"], "dpi": dpi,
              "digital": "pdftotext-layout", "ocr": "tesseract-spa-psm3-oem1",
              "pdftotext": tool_version(["pdftotext", "-v"]),
              "pdfinfo": tool_version(["pdfinfo", "-v"]),
              "pdftoppm": tool_version(["pdftoppm", "-v"]),
              "tesseract": tool_version(["tesseract", "--version"]),
              "traineddata_sha256": sha256(tessdata / "spa.traineddata") if tessdata else None}
    extraction_id = "extract-" + digest(config)
    target = output / extraction_id
    docs = manifest["reconciliation"]["documents"]
    if ids and not set(ids) <= {d["id"] for d in docs}:
        raise ValueError("Unknown document ID")
    completed = 0
    with writer_lock(target):
        atomic_json(target / "config.json", config)
        for doc in docs:
            if ids and doc["id"] not in ids:
                continue
            source = confined(snapshot / "inputs", doc["source_path"])
            # Reject unsafe identifiers rather than using them as filesystem paths.
            if not re.fullmatch(r"[A-Za-z0-9_-]+", doc["id"]):
                raise ValueError("Unsafe document ID")
            dest = target / doc["id"]
            dest.mkdir(exist_ok=True)
            if source.suffix.lower() != ".pdf":
                atomic_json(dest / "quality.json", {
                    "document_id": doc["id"], "source_sha256": doc["source_sha256"],
                    "format": "html", "status": "Planned", "benchmark_eligible": False,
                    "reason": "DOM extraction and anchors pending; no invented PDF pages"})
                continue
            count = pdf_pages(source)
            if count != doc["pages_declared"]:
                raise ValueError(f"Page count changed: {doc['id']}")
            digital, warnings = run(["pdftotext", "-layout", source, "-"])
            pages = split_pdf_text(digital, count)
            rows = []
            for number, text in enumerate(pages, 1):
                page_file = dest / f"page-{number:04d}.json"
                if page_file.exists():
                    row = json.loads(page_file.read_text())
                    expected = digest({"source": doc["source_sha256"],
                                       "extraction": extraction_id, "page": number,
                                       "text": row["text"]})
                    if row["anchor_id"] != expected or row["page"] != number:
                        raise ValueError(f"Corrupt checkpoint: {page_file}")
                    rows.append(row)
                    continue
                if max_pages is not None and completed >= max_pages:
                    return target
                started = time.monotonic()
                method = "pdftotext-layout"
                notes = [warnings] if warnings else []
                if not text.strip():
                    if tessdata is None:
                        raise ValueError("Blank digital page requires explicit Spanish tessdata")
                    method = "tesseract-spa-psm3-oem1"
                    with tempfile.TemporaryDirectory(prefix="legal-page-") as temp:
                        prefix = Path(temp) / "page"
                        _, render_warning = run(["pdftoppm", "-f", number, "-l", number,
                                                 "-r", dpi, "-singlefile", "-png", source, prefix])
                        text, ocr_warning = run(["tesseract", str(prefix) + ".png", "stdout",
                                                "--tessdata-dir", tessdata, "-l", "spa",
                                                "--oem", "1", "--psm", "3"])
                        notes += [w for w in (render_warning, ocr_warning) if w]
                row = {"document_id": doc["id"], "page": number,
                       "source_sha256": doc["source_sha256"], "extraction_id": extraction_id,
                       "anchor_id": digest({"source": doc["source_sha256"],
                                            "extraction": extraction_id, "page": number,
                                            "text": text}),
                       "text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
                       "characters": len(text), "method": method,
                       "elapsed_seconds": round(time.monotonic() - started, 4),
                       "warnings": notes, "blank_candidate": not text.strip(),
                       "visual_review_status": "Planned", "legal_review_status": "Planned",
                       "benchmark_eligible": False}
                atomic_json(page_file, row)
                rows.append(row)
                completed += 1
                if completed % 10 == 0:
                    print(f"{doc['id']} page {number}/{count}; new pages {completed}", flush=True)
            # Exact text and Unicode code point offsets, without normalization.
            offset = 0
            for row in rows:
                row["char_start"] = offset
                offset += len(row["text"])
                row["char_end"] = offset
                offset += 1  # page separator
            (dest / "document.txt").write_text("\f".join(r["text"] for r in rows), encoding="utf-8")
            (dest / "document.md").write_text("\n\n".join(
                f"## Página {r['page']}\n\n" + r["text"] for r in rows), encoding="utf-8")
            atomic_json(dest / "document.json", {"document_id": doc["id"],
                        "snapshot_id": manifest["snapshot_id"], "extraction_id": extraction_id,
                        "offset_convention": "Unicode code points; zero-based, end-exclusive; exact text",
                        "normalization": "none", "pages": rows})
            atomic_json(dest / "quality.json", {
                "document_id": doc["id"], "pages_expected": count, "pages_processed": len(rows),
                "ocr_pages": sum(r["method"].startswith("tesseract") for r in rows),
                "blank_candidates": [r["page"] for r in rows if r["blank_candidate"]],
                "visual_review_status": "Planned", "legal_review_status": "Planned",
                "benchmark_eligible": False,
                "limitations": ["No human transcription reference; CER/WER not measured",
                                "Text ordering, tables, figures and diagram arrows unverified",
                                "Nonempty digital text may still be incomplete or corrupted"]})
            print(f"Completed {doc['id']}: {count} pages", flush=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    freeze_parser = sub.add_parser("freeze")
    freeze_parser.add_argument("--corpus", type=Path, required=True)
    freeze_parser.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("verify")
    check.add_argument("--snapshot", type=Path, required=True)
    extract_parser = sub.add_parser("extract")
    extract_parser.add_argument("--snapshot", type=Path, required=True)
    extract_parser.add_argument("--output", type=Path, required=True)
    extract_parser.add_argument("--tessdata", type=Path)
    extract_parser.add_argument("--ids", nargs="+")
    extract_parser.add_argument("--max-pages", type=int)
    extract_parser.add_argument("--dpi", type=int, choices=(150, 200, 300), default=200)
    args = parser.parse_args()
    if args.command == "freeze":
        print(freeze(args.corpus, args.output))
    elif args.command == "verify":
        print(verify_snapshot(args.snapshot)["snapshot_id"])
    else:
        if args.max_pages is not None and args.max_pages < 1:
            parser.error("--max-pages must be positive")
        print(extract(args.snapshot, args.output, args.tessdata, args.ids, args.max_pages, args.dpi))


if __name__ == "__main__":
    main()
