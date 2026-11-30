"""Extract local HTML text nodes with source offsets, without executing HTML or JS.

Element IDs and exact raw-source spans locate evidence. Parser ancestry is only a
hint, not a browser DOM or a verified reading order. CSS visibility, tables and
legal applicability remain unreviewed. No network or remote converter is used.
"""

import argparse
import hashlib
import re
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

from prepare_legal_corpus import (
    atomic_json,
    digest,
    sha256,
    verify_snapshot,
    writer_lock,
)


class TextNodes(HTMLParser):
    VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
            "meta", "param", "source", "track", "wbr"})

    def __init__(self, raw):
        super().__init__(convert_charrefs=False)
        self.raw = raw
        self.lines = [0] + [m.end() for m in re.finditer("\n", raw)]
        self.stack = []
        self.blocks = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append((tag, dict(attrs).get("id")))

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def add(self, raw):
        if any(tag in {"script", "style", "head", "noscript"} for tag, _ in self.stack):
            return
        if not raw.strip():
            return
        line, column = self.getpos()
        start = self.lines[line - 1] + column
        end = start + len(raw)
        if self.raw[start:end] != raw:
            raise ValueError("HTML source span mismatch")
        self.blocks.append({"source_char_start": start, "source_char_end": end,
                            "raw": raw, "text": unescape(raw),
                            "element_id": next((eid for _, eid in reversed(self.stack) if eid), None),
                            "parser_ancestry_hint": [tag for tag, _ in self.stack]})

    def handle_data(self, data):
        self.add(data)

    def handle_entityref(self, name):
        line, column = self.getpos()
        start = self.lines[line - 1] + column
        raw = "&" + name
        if self.raw[start + len(raw):start + len(raw) + 1] == ";":
            raw += ";"
        self.add(raw)

    def handle_charref(self, name):
        self.handle_entityref("#" + name)


def assemble_blocks(raw, blocks):
    """Keep entities/inline words contiguous; insert boundaries for block markup."""
    parts = []
    offset = 0
    previous_end = 0
    for block in blocks:
        gap = raw[previous_end:block["source_char_start"]]
        separator = ""
        if parts:
            if re.search(r"</?(?:p|div|br|h[1-6]|li|tr|section|article|table|ul|ol)\b", gap, re.IGNORECASE):
                separator = "\n"
            elif re.sub(r"<[^>]*>", "", gap).isspace():
                separator = " "
        parts.append(separator)
        offset += len(separator)
        block["char_start"] = offset
        parts.append(block["text"])
        offset += len(block["text"])
        block["char_end"] = offset
        previous_end = block["source_char_end"]
    return "".join(parts)


def extract_html(snapshot, output):
    snapshot, output = snapshot.resolve(strict=True), output.resolve()
    manifest = verify_snapshot(snapshot)
    for protected in (snapshot, Path(manifest["source_root"]).resolve()):
        if output.is_relative_to(protected) or protected.is_relative_to(output):
            raise ValueError("HTML output must be disjoint from source and snapshot")
    config = {"snapshot_id": manifest["snapshot_id"], "script_sha256": sha256(Path(__file__)),
              "method": "stdlib-htmlparser-source-nodes-v1", "encoding": "utf-8",
              "offsets": "Unicode codepoints, zero-based, end-exclusive, exact source"}
    extraction_id = "html-" + digest(config)
    target = output / extraction_id
    results = []
    with writer_lock(target):
        atomic_json(target / "config.json", config)
        for doc in manifest["reconciliation"]["documents"]:
            if Path(doc["source_path"]).suffix.lower() != ".html":
                continue
            if not re.fullmatch(r"[A-Za-z0-9_-]+", doc["id"]):
                raise ValueError("Unsafe document ID")
            source = snapshot / "inputs" / doc["source_path"]
            raw = source.read_bytes().decode("utf-8")
            parser = TextNodes(raw)
            parser.feed(raw)
            parser.close()
            for block in parser.blocks:
                block["anchor_id"] = digest({"source_sha256": doc["source_sha256"],
                                              "extraction_id": extraction_id,
                                              "start": block["source_char_start"],
                                              "end": block["source_char_end"]})
            text = assemble_blocks(raw, parser.blocks)
            dest = target / doc["id"]
            dest.mkdir(exist_ok=True)
            record = {"document_id": doc["id"], "source_sha256": doc["source_sha256"],
                      "extraction_id": extraction_id, "physical_pdf_pages": None,
                      "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
                      "blocks": parser.blocks, "review_status": "Planned",
                      "benchmark_eligible": False}
            atomic_json(dest / "document.json", record)
            (dest / "document.txt").write_text(text, encoding="utf-8")
            results.append({"document_id": doc["id"], "blocks": len(parser.blocks),
                            "characters": len(text), "text_sha256": record["text_sha256"]})
        atomic_json(target / "summary.json", {"config": config, "documents": results,
                    "limitations": ["No browser DOM, CSS visibility or layout verification",
                                    "No legal review; raw spans preserve source entities"]})
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(extract_html(args.snapshot, args.output))
