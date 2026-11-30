#!/usr/bin/env python3
"""Reconcile local HTML catalog, JSON, originals and TXT without modifying sources."""

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from audit_research_corpus import confined, sha256


class CatalogHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.current = {"id": attrs.get("data-search", "").split(" ", 1)[0], "links": []}
            self.rows.append(self.current)
        elif tag == "a" and self.current is not None:
            self.current["links"].append(attrs.get("href", ""))

    def handle_endtag(self, tag):
        if tag == "article":
            self.current = None


def reconcile(root):
    root = root.resolve(strict=True)
    catalog = root / "00_catalogo/catalogo.json"
    html = root / "00_catalogo/indice.html"
    data = json.loads(catalog.read_text(encoding="utf-8"))
    parser = CatalogHTML()
    parser.feed(html.read_text(encoding="utf-8"))
    issues = []
    documents = []
    for field in ("id", "archivo", "texto"):
        duplicates = [v for v, n in Counter(d[field] for d in data["documentos"]).items() if n > 1]
        if duplicates:
            issues.append({"kind": "duplicate_catalog_field", "field": field, "values": duplicates})
    html_ids = Counter(row["id"] for row in parser.rows)
    json_ids = Counter(d["id"] for d in data["documentos"])
    if html_ids != json_ids:
        issues.append({"kind": "html_id_mismatch", "html": dict(html_ids), "catalog": dict(json_ids)})
    for item in data["documentos"]:
        doc = {"id": item["id"], "source_path": item["archivo"], "text_path": item["texto"]}
        expected = {confined(root, item[field]) for field in ("archivo", "texto")}
        linked = []
        for row in parser.rows:
            if row["id"] != item["id"]:
                continue
            for href in row["links"]:
                url = urlsplit(href)
                if url.scheme or url.netloc:
                    continue
                target = (html.parent / unquote(url.path)).resolve()
                if not target.is_relative_to(root):
                    issues.append({"kind": "html_path_escape", "id": item["id"], "href": href})
                linked.append(target)
        doc["html_paths_match"] = Counter(linked) == Counter(expected)
        if not doc["html_paths_match"]:
            issues.append({"kind": "html_paths_mismatch", "id": item["id"]})
        for field, key in (("archivo", "source"), ("texto", "text")):
            path = confined(root, item[field])
            doc[key + "_exists"] = path.is_file()
            if not path.is_file():
                issues.append({"kind": "missing_file", "id": item["id"], "path": item[field]})
                continue
            doc[key + "_sha256"] = sha256(path)
            if key == "source" and doc[key + "_sha256"] != item["sha256"]:
                issues.append({"kind": "source_hash_mismatch", "id": item["id"]})
            if key == "text":
                text = path.read_text(encoding="utf-8")
                doc["characters"] = len(text)
                doc["notice_only"] = text.strip().startswith("[OCR SOLO") and len(text.strip()) < 200
                doc["empty"] = not text.strip()
        doc["pages_declared"] = item.get("paginas", 0)
        doc["complete_transcription_status"] = "Planned"
        documents.append(doc)
    actual_txt = {p.relative_to(root).as_posix() for p in (root / "98_texto_extraido").rglob("*.txt")}
    expected_txt = {d["texto"] for d in data["documentos"]}
    unlisted = sorted(actual_txt - expected_txt)
    if unlisted:
        issues.append({"kind": "unlisted_txt", "paths": unlisted})
    return {
        "schema_version": 1,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "corpus_root": str(root),
        "catalog_sha256": sha256(catalog),
        "html_sha256": sha256(html),
        "method": "Match per-document IDs and decoded HTML links; hash all originals and TXT. No OCR or legal validation.",
        "summary": {
            "catalog_documents": len(documents), "html_articles": len(parser.rows),
            "txt_files_in_extraction_directory": len(actual_txt),
            "source_files_present": sum(d["source_exists"] for d in documents),
            "txt_files_present": sum(d["text_exists"] for d in documents),
            "matched_html_rows": sum(d["html_paths_match"] for d in documents),
            "notice_only_txt": sum(d.get("notice_only", False) for d in documents),
            "pages_in_notice_only_sources": sum(d["pages_declared"] for d in documents if d.get("notice_only")),
            "empty_txt": sum(d.get("empty", False) for d in documents),
            "issue_count": len(issues),
        },
        "issues": issues, "documents": documents,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(args.corpus.resolve()):
        parser.error("Keep reports outside the original corpus")
    report = reconcile(args.corpus)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    if report["issues"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
