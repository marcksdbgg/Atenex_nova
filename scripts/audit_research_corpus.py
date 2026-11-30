#!/usr/bin/env python3
"""Read-only source audit. Counts and lexical candidates are not legal findings."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def confined(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Outside corpus: {relative}")
    return path


def audit(root):
    catalog_path = root / "00_catalogo/catalogo.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    patterns = {
        "article_mentions": r"\bart[ií]culos?\s+\d+[\w.-]*",
        "norm_mentions": r"\b(?:ley|decreto\s+legislativo|decreto\s+supremo)\s+(?:n[º°o.]?\s*)?\d+[\w.-]*",
        "exception_markers": r"\b(?:salvo|excepto|excepci[oó]n|excepciones|a menos que|no procede|no ser[aá] exigible)\b",
        "change_markers": r"\b(?:derogad[oa]s?|modificad[oa]s?|inconstitucional|vigencia|disposici[oó]n transitoria)\b",
    }
    documents = []
    for item in catalog["documentos"]:
        source = confined(root, item["archivo"])
        text_path = confined(root, item["texto"])
        raw = text_path.read_bytes()
        text = raw.decode("utf-8")
        placeholder = text.strip().startswith("[OCR SOLO") and len(text.strip()) < 200
        counts = {}
        candidates = {}
        for name, pattern in patterns.items():
            matches = list(re.finditer(pattern, text, re.IGNORECASE))
            counts[name] = len(matches)
            # Store bounded locators, not purported resolved legal relations.
            candidates[name] = [
                {
                    "char_start": m.start(),
                    "char_end": m.end(),
                    "line": text.count("\n", 0, m.start()) + 1,
                    "literal": m.group(),
                }
                for m in matches[:5]
            ]
        source_hash = sha256(source)
        documents.append({
            "id": item["id"], "title": item["titulo"],
            "folder": item["carpeta"], "source_path": item["archivo"],
            "text_path": item["texto"], "source_url": item["url"],
            "source_sha256": source_hash,
            "catalog_hash_matches": source_hash == item["sha256"],
            "text_sha256": hashlib.sha256(raw).hexdigest(),
            "pages_declared": item.get("paginas", 0),
            "cutoff_declared": item.get("corte_declarado"),
            "text_bytes": len(raw), "characters": len(text),
            "words_whitespace": len(text.split()), "lines": len(text.splitlines()),
            "form_feed_count": text.count("\f"),
            "text_is_notice_only": placeholder,
            "catalog_text_coverage": item.get("cobertura_texto"),
            "document_coverage": item.get("cobertura_documento"),
            "lexical_counts": counts, "lexical_candidates": candidates,
            "automatic_scan_status": "Verified",
            "complete_legal_reading_status": "Planned",
            "current_legal_validity_status": "Planned",
        })
    summary = {
        "documents": len(documents),
        "pdf": sum(d["source_path"].endswith(".pdf") for d in documents),
        "html": sum(d["source_path"].endswith(".html") for d in documents),
        "pages_declared": sum(d["pages_declared"] for d in documents),
        "words_whitespace_including_notices": sum(d["words_whitespace"] for d in documents),
        "characters_including_notices": sum(d["characters"] for d in documents),
        "notice_only_documents": sum(d["text_is_notice_only"] for d in documents),
        "pdf_pages_in_notice_only_documents": sum(d["pages_declared"] for d in documents if d["text_is_notice_only"]),
        "hash_mismatches": [d["id"] for d in documents if not d["catalog_hash_matches"]],
        "by_folder": dict(sorted(Counter(d["folder"] for d in documents).items())),
        "lexical_counts": {k: sum(d["lexical_counts"][k] for d in documents) for k in patterns},
    }
    return {
        "schema_version": 1, "review_date_lima": "2026-10-18",
        "catalog_sha256": sha256(catalog_path),
        "method": "All catalogued source bytes hashed; all UTF-8 TXT scanned completely. No legal interpretation or OCR performed.",
        "offset_convention": "Unicode code points in exact UTF-8 decoded text, no newline normalization; zero-based, end-exclusive. Lines one-based.",
        "summary": summary, "documents": documents,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True, help="Documentos directory")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.corpus.resolve(strict=True)
    if args.output.resolve().is_relative_to(root):
        parser.error("Keep audit outputs outside the source corpus")
    report = audit(root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    if report["summary"]["hash_mismatches"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
