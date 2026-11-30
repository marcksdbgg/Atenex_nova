"""Resolve unknown targets of reviewed E0 relations from corpus text only (AJ-05).

Each resolution carries the document, exact span and quote that justify it. A target
is ``resolved`` only when a passage of the same inventory generation contains the
quoted text; text found in a corpus document outside that generation is reported
as ``located_outside_generation`` and stays untraversable; an instrument absent
from the corpus stays ``unresolved`` with the searches that failed. No reference
answer, question or ranking is read. Independent legal review remains Planned.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256

from atenex_nova.legal_evidence.application.resolve_relation_targets import (
    RelationResolution,
    apply_relation_resolutions,
)
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    load_active_inventory,
)

CPP, DL1585, LEY30076 = "29ea6ebe1dc6", "987190c87506", "a3e9d3970af6"
PAGE_HEADERS = ("LIBRO SEGUNDO: LA ACTIVIDAD PROCESAL",)


def alnum(text):
    for header in PAGE_HEADERS:
        text = text.replace(header, "")
    return re.sub(r"[^0-9a-záéíóúñü]", "", text.lower())


def source_text(passages, prefix):
    """Rebuild one extraction from its whole-file windows; refuse gaps or conflicts."""
    chosen = [p for p in passages if p.version.source_sha256.startswith(prefix)]
    buffer = [None] * max(p.end for p in chosen)
    for p in chosen:
        for offset, char in enumerate(p.text, start=p.start):
            if buffer[offset] not in (None, char):
                raise ValueError("Overlapping passages disagree on source text")
            buffer[offset] = char
    if any(char is None for char in buffer):
        raise ValueError("Inventory windows do not cover the whole extraction")
    return "".join(buffer), chosen[0].version.source_sha256, chosen[0].extraction_id


def once(text, needle, start=0):
    first = text.find(needle, start)
    if first < 0:
        raise ValueError("Expected corpus text not found: " + needle[:60])
    return first


def span(document_id, source, extraction, text, start, end, role, **extra):
    return {"document_id": document_id, "source_sha256": source, "extraction_id": extraction,
            "start": start, "end": end, "quote": text[start:end], "role": role, **extra}


def containing(passages, source, start, end, kind):
    """Smallest passage of one kind that contains the complete interval."""
    found = [p for p in passages if p.version.source_sha256 == source and p.id.startswith(kind)
             and p.start <= start and p.end >= end]
    return min(found, key=lambda p: (len(p.text), p.id)) if found else None


def build(inventory_root, extraction_root, manifest_path, extra_roots=()):
    published = load_active_inventory(FileGenerationStore(inventory_root / "store"))
    passages = published.passages
    by_id = {p.id: p for p in passages}
    relations = {r.id: r for r in published.relations}
    pending = sorted(r.id for r in published.relations if r.target_id is None)
    manifest = {d["document_id"]: d for d in json.loads(manifest_path.read_text())["documents"]}
    cpp, cpp_sha, cpp_ext = source_text(passages, CPP)
    minjus_path = extraction_root / "MINJUS-CPP-2024" / "document.txt"
    minjus = minjus_path.read_text()
    minjus_meta = json.loads((extraction_root / "MINJUS-CPP-2024" / "document.json").read_text())
    minjus_sha = manifest["MINJUS-CPP-2024"]["source_sha256"]
    if minjus_meta["pages"][0]["source_sha256"] != minjus_sha:
        raise ValueError("Extraction does not belong to the manifest source")
    minjus_ext = minjus_meta["extraction_id"]
    generation_alnum = {p.id: alnum(p.text) for p in passages}

    def cpp_span(start, end, role, **extra):
        return span("EP-70003", cpp_sha, cpp_ext, cpp, start, end, role,
                    edition_date=manifest["EP-70003"]["applicability_period"]["text_version_date"], **extra)

    def minjus_span(start, end, role, **extra):
        return span("MINJUS-CPP-2024", minjus_sha, minjus_ext, minjus, start, end, role,
                    text_sha256=sha256(minjus_path), in_e0_generation=False,
                    edition_date=manifest["MINJUS-CPP-2024"]["applicability_period"]["text_version_date"],
                    **extra)

    def absent_from_generation(text):
        needle = alnum(text)
        return not any(needle in value for value in generation_alnum.values())

    rows = []

    # A-R02-268: text replaced by DL 1585 art. 3 = CPP 268 as printed by Ley 30076.
    note = once(minjus, "153   Artículo modificado por el Artículo 3 del Decreto Legislativo N° 1585")
    prior_start = once(minjus, "Texto anterior a la modificación:", note)
    body_start = once(minjus, "Artículo 268.- Presupuestos materiales", prior_start)
    body_end = once(minjus, "(*)(**)(***)", body_start)
    origin = once(minjus, "(***)       Artículo modificado por el Artículo 3 de la Ley N° 30076", body_end)
    origin_end = once(minjus, "Texto anterior a la modificación:", origin)
    target = by_id["anchor-e43735b71b1e98e45b6d"]
    if not target.version.source_sha256.startswith(LEY30076) or alnum(minjus[body_start:body_end]) != alnum(target.text):
        raise ValueError("Official prior text differs from the Ley 30076 printed article")
    rows.append({
        "relation_id": "A-R02-268", "status": "resolved", "target_id": target.id,
        "target_quote": target.text,
        "target_document": {"document_id": "Ley-30076-2013-official", "source_sha256": target.version.source_sha256,
                            "extraction_id": target.extraction_id, "start": target.start, "end": target.end,
                            "pages": [target.page_start, target.page_end]},
        "reason": "La edición oficial MINJUS (dic. 2024) imprime, bajo la nota del artículo 3 del DL 1585, el "
                  "«Texto anterior a la modificación» del artículo 268; ese texto es alfanuméricamente idéntico "
                  "al artículo 268 impreso por la Ley 30076 y la misma nota lo atribuye a su artículo 3.",
        "scope_note": "formulación inmediatamente anterior según nota 153 de la edición MINJUS dic-2024 "
                      "(documento fuera de la generación E0); no certifica vigencia continua 2013-2023 ni "
                      "incorpora la fe de erratas.",
        "supporting_evidence": [
            minjus_span(note, prior_start + len("Texto anterior a la modificación:"), "amendment_note"),
            minjus_span(body_start, body_end, "prior_text_as_printed", alnum_equal_to_target=True),
            minjus_span(origin, origin_end, "origin_of_prior_text")],
        "limits": ["La continuidad nota 153 → «Texto anterior» cruza un salto de página del PDF.",
                   "Edición con derechos reservados: sirve de prueba documental, no se redistribuye."]})

    # A-R04: DL 1585 283.3 → trámite del artículo 274 (texto del DL 1307).
    target = by_id["anchor-0f246534bb45f06201f2"]
    article = once(cpp, "“Artículo 274.- Prolongación de la prisión\npreventiva")
    note = once(cpp, "(*) Artículo modificado por el artículo 2\ndel Decreto Legislativo N° 1307", article)
    article_end = once(cpp, "Artículo 275.-", note)
    if not (article < target.start and target.end < note and target.version.source_sha256 == cpp_sha):
        raise ValueError("Reviewed 274.3 anchor is not inside the compiled article 274")
    m_note = once(minjus, "166   Artículo modificado por el Artículo 2 del Decreto Legislativo N° 1307")
    m_note_end = once(minjus, "Texto anterior a la modificación:", m_note)
    older = by_id["anchor-6979e1114406eca9c57a"]
    rows.append({
        "relation_id": "A-R04", "status": "resolved", "target_id": target.id, "target_quote": target.text,
        "target_document": {"document_id": "EP-70003", "source_sha256": cpp_sha, "extraction_id": cpp_ext,
                            "start": target.start, "end": target.end,
                            "pages": [target.page_start, target.page_end]},
        "reason": "La compilación imprime el artículo 274 con una única nota de modificación (DL 1307, "
                  "publicado el 30/12/2016), anterior al DL 1585 de 22/11/2023; su numeral 3 regula la "
                  "audiencia y el plazo de decisión, que es el trámite al que remite el 283.3.",
        "scope_note": "numeral 3 del artículo 274 en la compilación 21/07/2026 (texto DL 1307, 2016); los "
                      "numerales 1, 2, 4 y 5 no se adjuntan y «en lo que resulte pertinente» sigue siendo "
                      "interpretativo.",
        "supporting_evidence": [
            cpp_span(article, article_end, "article_containing_target"),
            cpp_span(note, article_end, "amendment_note"),
            minjus_span(m_note, m_note_end, "amendment_note_with_commencement")],
        "article_window_ids": sorted(p.id for p in passages if p.version.source_sha256 == cpp_sha
                                     and p.id.startswith("p-") and p.start < article_end and p.end > article),
        "superseded_candidates": [{
            "passage_id": older.id, "document_id": "Ley-30076-2013-official",
            "start": older.start, "end": older.end,
            "reason": "Artículo 274 impreso por la Ley 30076 (2013); la nota del DL 1307 muestra que fue "
                      "reemplazado en 2016, antes de la remisión del DL 1585."}],
        "limits": ["La nota editorial registra publicación, no vigencia; la edición MINJUS añade 90 días.",
                   "No se certifica qué numeral exige cada caso concreto."]})

    # A-N01: DL 1585 284.3 → artículo 278, numerales 1 y 2.
    start = once(cpp, "Artículo 278.- Apelación")
    end = once(cpp, "3. Si la Sala declara la nulidad", start)
    chapter_end = once(cpp, "CAPÍTULO IV", start)
    if "(*" in cpp[start:chapter_end]:
        raise ValueError("Compiled article 278 carries an editorial note that needs review")
    target = containing(passages, cpp_sha, start, end, "p-")
    if target is None:
        raise ValueError("No single window contains article 278 numerals 1 and 2")
    remission = once(cpp, "3. Rige lo dispuesto, en lo pertinente, en los\nnumerales 1) y 2) del artículo 278.”")
    remission_end = once(cpp, "Artículo 285.-", remission)
    m_start = once(minjus, "Artículo 278.- Apelación")
    m_end = once(minjus, "3.    Si la Sala declara la nulidad", m_start)
    same = alnum(minjus[m_start:m_end]) == alnum(cpp[start:end])
    rows.append({
        "relation_id": "A-N01", "status": "resolved", "target_id": target.id, "target_quote": cpp[start:end],
        "target_document": {"document_id": "EP-70003", "source_sha256": cpp_sha, "extraction_id": cpp_ext,
                            "start": start, "end": end, "pages": [target.page_start, target.page_end]},
        "reason": "La compilación que reproduce el 284 del DL 1585 imprime el artículo 278 sin nota de "
                  "modificación; sus numerales 1 y 2 caben completos en una ventana de la generación y "
                  "coinciden con la edición oficial MINJUS de diciembre de 2024.",
        "scope_note": "numerales 1 y 2 del artículo 278 dentro de una ventana de 1.200 caracteres que también "
                      "contiene el numeral 3 y texto vecino no remitido; versión por fecha no certificada.",
        "supporting_evidence": [
            cpp_span(remission, remission_end, "same_remission_in_edition_that_prints_target"),
            cpp_span(start, chapter_end, "article_without_editorial_note"),
            minjus_span(m_start, m_end, "same_text_in_other_official_edition", alnum_equal_to_target=same)],
        "limits": ["Ausencia de nota editorial no prueba ausencia de reformas.",
                   "El destino es una ventana documental, no un ancla revisada del artículo."]})

    # A-R02-283 / A-R02-284: prior texts exist only in the MINJUS edition.
    for relation_id, marker, heading, stop, probe in (
            ("A-R02-283", "191 Artículo modificado por el Artículo 3 del Decreto Legislativo N° 1585",
             "Artículo 283.- Cesación de la Prisión preventiva", "(*)(**)",
             "no concurren los motivos que determinaron su imposición"),
            ("A-R02-284", "192   Artículo modificado por el Artículo 3 del Decreto Legislativo N° 1585",
             "Artículo 284.- Impugnación", "(*)(**)",
             "La apelación no impide la excarcelación del imputado a favor de quien se dictó")):
        note = once(minjus, marker)
        prior = once(minjus, "Texto anterior a la modificación:", note)
        body = once(minjus, heading, prior)
        body_end = once(minjus, stop, body)
        if probe not in " ".join(minjus[body:body_end].split()) or not absent_from_generation(probe):
            raise ValueError("Prior text probe is not exclusive to the outside document")
        rows.append({
            "relation_id": relation_id, "status": "located_outside_generation", "target_id": None,
            "reason": "El «Texto anterior a la modificación» aparece solo en una nota de la edición oficial "
                      "MINJUS (dic. 2024), documento del corpus v3 que no forma parte de la generación E0 de "
                      "cuatro fuentes; ningún pasaje de la generación contiene esa redacción.",
            "located_evidence": [
                minjus_span(note, prior + len("Texto anterior a la modificación:"), "amendment_note"),
                minjus_span(body, body_end, "prior_text_as_printed")],
            "absence_check": {"probe": probe, "passages_searched": len(passages), "matches": 0,
                              "comparison": "alphanumeric, case-insensitive"},
            "to_resolve": "Publicar una generación que incluya MINJUS-CPP-2024 (o el texto original) y un "
                          "ancla revisada de la nota; después aplicar esta misma resolución."})

    # A-N02: Calendario Oficial of electronic surveillance — instrument not in the corpus.
    hits = []
    for document in sorted(p.name for p in extraction_root.iterdir() if (p / "document.txt").exists()):
        text = (extraction_root / document / "document.txt").read_text()
        matches = [m.start() for m in re.finditer(r"calendario\s+oficial", text, re.IGNORECASE)]
        near = [m for m in matches if re.search(r"vigilancia\s+electr[oó]nica", text[max(0, m - 600):m + 600],
                                                re.IGNORECASE)]
        if matches:
            hits.append({"document_id": document, "mentions": len(matches),
                         "mentions_near_vigilancia_electronica": len(near)})
    other_files = []
    for root in extra_roots:
        for path in sorted(p for p in Path(root).rglob("*") if p.is_file()
                           and p.suffix.lower() in {".txt", ".html", ".md"}):
            text = path.read_text(errors="replace")
            matches = [m.start() for m in re.finditer(r"calendario\s+oficial", text, re.IGNORECASE)]
            if matches:
                other_files.append({
                    "path": str(path), "mentions": len(matches),
                    "is_remitting_instrument_itself": "DL-1585" in path.name,
                    "mentions_near_vigilancia_electronica": sum(
                        bool(re.search(r"vigilancia\s+electr[oó]nica", text[max(0, m - 600):m + 600],
                                       re.IGNORECASE)) for m in matches)})
    if any(h["mentions_near_vigilancia_electronica"] for h in hits) or any(
            f["mentions_near_vigilancia_electronica"] and not f["is_remitting_instrument_itself"]
            for f in other_files):
        raise ValueError("A corpus document may contain the calendar: review before leaving unresolved")
    rows.append({
        "relation_id": "A-N02", "status": "unresolved", "target_id": None,
        "reason": "El Calendario Oficial de aplicación progresiva de la vigilancia electrónica personal "
                  "(decreto supremo previsto por las disposiciones finales del DL 1585) no está en el corpus "
                  "v3 ni en las adquisiciones E0; las menciones a «calendario oficial» halladas pertenecen a "
                  "otros calendarios (CPP, responsabilidad penal de adolescentes).",
        "absence_check": {"pattern": "calendario oficial ±600 caracteres de «vigilancia electrónica»",
                          "documents_searched": len([p for p in extraction_root.iterdir()
                                                     if (p / "document.txt").exists()]),
                          "documents_with_other_calendars": hits,
                          "other_roots_searched": [str(r) for r in extra_roots],
                          "other_files_with_mentions": other_files},
        "to_resolve": "Adquirir el decreto supremo que aprueba el calendario y publicarlo en una generación."})

    rows.sort(key=lambda r: r["relation_id"])
    if sorted(r["relation_id"] for r in rows) != pending:
        raise ValueError("Resolutions must cover exactly the relations without target")
    for row in rows:
        row["source_id"] = relations[row["relation_id"]].source_id
        row["kind"] = relations[row["relation_id"]].kind
        row["target_literal"] = relations[row["relation_id"]].target_literal
    report = apply_relation_resolutions(published.relations, to_resolutions(rows), by_id)
    document = {
        "schema_version": 1, "status": "Implemented",
        "scope": "Automated documentary resolution of relation targets; independent legal review Planned",
        "snapshot_id": published.reference.snapshot_id, "generation_id": published.reference.id,
        "inputs": {str(minjus_path): sha256(minjus_path), str(manifest_path): sha256(manifest_path)},
        "relations_total": len(published.relations), "previously_unresolved": pending,
        "counts": {"resolved": len(report.resolved),
                   "located_outside_generation": len(report.located_outside_generation),
                   "unresolved": len(report.unresolved)},
        "resolutions": rows, "gold_or_question_read": False, "human_review": False}
    document["resolution_id"] = "relation-resolutions-" + digest(document)
    return document


def to_resolutions(rows):
    return [RelationResolution(r["relation_id"], r["status"], r["reason"], r["target_id"],
                               r.get("target_quote", ""), r.get("scope_note", "")) for r in rows]


def load_resolved_relations(path, published):
    """Verified loader for consumers: content identity, generation and quotes."""
    document = json.loads(Path(path).read_text())
    if document["resolution_id"] != "relation-resolutions-" + digest(
            {k: v for k, v in document.items() if k != "resolution_id"}):
        raise ValueError("Relation resolution content identity changed")
    if (document["snapshot_id"], document["generation_id"]) != (
            published.reference.snapshot_id, published.reference.id):
        raise ValueError("Relation resolutions belong to another inventory")
    return apply_relation_resolutions(published.relations, to_resolutions(document["resolutions"]),
                                      {p.id: p for p in published.passages})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inventory-root", "extraction-root", "manifest", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--extra-root", type=Path, action="append", default=[])
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Preserve prior relation resolutions")
    result = build(args.inventory_root, args.extraction_root, args.manifest, tuple(args.extra_root))
    atomic_json(args.output, result)
    print(json.dumps(result["counts"]))
