"""Freeze coordinator decisions for the independently reviewed second pilot batch."""

import argparse
import copy
import datetime
import json
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256

EXPECTED = {
    "author-a/cases.json": "e213cf26930eeb9a41b6a33f8a72039c66e7e18094e932ee289e28225b49c6ee",
    "author-b/cases.json": "c62c7b57d7defd4678d00932a5c61eaf4bfff3e790ec468edda3a6366f28605d",
    "reviewer-a-of-b/annotations.json": "ac8647a0be4258aa6dc7197752128736527b3c9d3098e5f62b88af49b9a2ac53",
    "reviewer-b-of-a/annotations.json": "7790ada6cb8606c2050e2bee7695e7b97c10b30160481647e8c14b3ec5d9f427",
}

DECISIONS = {
    "PE-P02-A-008": "La unilateralidad no acredita culpabilidad. La explicación adicional de presunción de inocencia es contexto opcional, no una segunda fuente obligatoria para esta pregunta.",
    "PE-P02-A-025": "Mantener las tres fuentes expresamente solicitadas, sin contar la corroboración entre necesidad constitucional y máximo policial como tercer paso independiente.",
    "PE-P02-A-027": "Conservar deber de ubicación, hallazgo/aviso y no intervención procesal. La presunción de inocencia es contexto adicional; el límite de no acreditar responsabilidad no exige añadir una cuarta unidad al núcleo.",
    "PE-P02-A-029": "Conservar acceso urgente, medida específica y presupuestos generales: 60, 58 y 19. El 18 es contexto no necesario para el núcleo preguntado.",
    "PE-P02-A-030": "53, 56 y 57 cubren soporte, emplazamiento y requisitos especiales. La remisión a 2 se reconoce, sin exigir enumerar sus requisitos generales no preguntados.",
    "PE-P02-A-031": "Mantener marco constitucional solicitado y reglas operativas 60/62, sin transformar tres fuentes en tres pasos deductivos independientes.",
    "PE-P02-A-032": "Conservar cese, homogeneidad y ejecución por Sala. No se borra la terminología amparo del último párrafo del 16 ni se presume homogeneidad sin trámite.",
    "PE-P02-A-037": "Mantener 18 además de 19/58: la petición de incautar todo el banco exige delimitar el alcance cautelar, no solo sus presupuestos.",
    "PE-P02-A-040": "Ambigüedad documental: conservar ambos plazos y nota de reforma, sin sumarlos ni seleccionar por mayoría una vigencia no reconstruida.",
    "PE-P02-B-004": "No se adopta la reducción del revisor a 52+54 como cadena completa. El 54 manda descontar conforme a 53 y la pregunta pide enlazarlo; conservar 53 completo, incluido el supuesto distinto de apercibimiento. Coincidir aritméticamente con 52 no cierra esa remisión. Tres fuentes no acreditan tres pasos independientes.",
    "PE-P02-B-006": "El techo extraordinario de nueve años no obliga a esperar hasta él: una única interrupción al segundo año puede agotar antes el ordinario reiniciado. No inventar fechas de calendario.",
    "PE-P02-B-012": "La pregunta excluye 4.1/4.2, no acredita ausencia de prescripción o remisión de 4.3. Explicar efecto del cumplimiento parcial, sin prometer renovación inevitable.",
    "PE-P02-B-033": "No reconstruir el texto de 2024 desde nota de 2025. Conservar 6 para sucesión temporal/favorabilidad, además de la reforma observada.",
    "PE-P02-B-040": "Desacuerdo taxonómico: adoptar ambiguous para desajuste documental de numeración, con missing_source como causa adicional. Ambos anotadores rechazan certificar las dos conclusiones sustantivas opuestas.",
}


def adjudicate(root):
    output = root / "adjudicated-development-v1.json"
    if output.exists():
        raise FileExistsError("Do not replace an adjudicated version")
    packets = {}
    for name, expected in EXPECTED.items():
        if sha256(root / name) != expected:
            raise ValueError("Frozen annotation changed: " + name)
        packets[name] = json.loads((root / name).read_text())
    for reviewer, letter in (("reviewer-a-of-b", "a"), ("reviewer-b-of-a", "b")):
        audit = json.loads((root / f"coordinator-review-audit-{letter}.json").read_text())
        if audit["errors"] or audit["packet_sha256"] != EXPECTED[f"{reviewer}/annotations.json"]:
            raise ValueError("Missing successful source audit")
    records, units, agreements = [], [], []
    for author, reviewer in (("a", "reviewer-b-of-a"), ("b", "reviewer-a-of-b")):
        authored = packets[f"author-{author}/cases.json"]
        reviewed = packets[f"{reviewer}/annotations.json"]
        original = {case["case_id"]: case for case in authored["cases"]}
        units.extend(copy.deepcopy(reviewed["evidence_units"]))
        for case in reviewed["cases"]:
            row = copy.deepcopy(case)
            source = original[row["case_id"]]
            if row["question"] != source["question"]:
                raise ValueError("Reviewer changed the question")
            agreements.append({"case_id": row["case_id"], "author": source["answerability"],
                               "reviewer": row["answerability"], "exact": source["answerability"] == row["answerability"],
                               "respondible_equal": (source["answerability"] == "answerable") == (row["answerability"] == "answerable")})
            row.update(split="development", review_status="Verified", reference_origin="two_agent_reviews_with_coordinator_adjudication",
                       human_jurist_review=False, adjudicated_gold=False)
            row["adjudication"] = {"status": "Verified", "scope": "automated closed-documentary development reference",
                                   "rationale": DECISIONS.get(row["case_id"], "Conclusión y condiciones sustantivas concordantes; se conserva la referencia independiente y sus anclas verificadas. No se infiere aplicabilidad externa."),
                                   "author_path": f"author-{author}/cases.json", "review_path": f"{reviewer}/annotations.json"}
            if row["case_id"] == "PE-P02-A-008":
                row["acceptable_answer"] = row["acceptable_answer"].split(" La Constitución conserva")[0]
                row["required_claims"][1].update(text="La regla procesal no establece culpabilidad penal.", evidence_unit_ids=["CPC-32-4"])
                row["alternative_complete_evidence_sets"] = [{"unit_ids": ["CPC-32-4"]}]
                row["additional_context_evidence_unit_ids"] = ["CONST-2-24-E"]
            elif row["case_id"] == "PE-P02-A-027":
                row["acceptable_answer"] = row["acceptable_answer"].replace("; se conserva la consideración constitucional de inocencia.", ".")
                row["required_claims"][-1]["evidence_unit_ids"] = ["CPC-36", "CPC-37-4"]
                row["alternative_complete_evidence_sets"] = [{"unit_ids": ["CONST-2-24-G", "CPC-36", "CPC-37-4"]}]
                row["additional_context_evidence_unit_ids"] = ["CONST-2-24-E"]
            elif row["case_id"] == "PE-P02-B-004":
                full = copy.deepcopy(next(unit for unit in authored["evidence_units"] if unit["unit_id"] == "CP-53"))
                full["unit_id"] = "ADJ-CP-53"
                units.append(full)
                row["required_claims"][-1]["evidence_unit_ids"] = ["RA-B-E48", "RA-B-E50", full["unit_id"]]
                row["alternative_complete_evidence_sets"] = [{"unit_ids": ["RA-B-E48", "RA-B-E50", full["unit_id"]]}]
                row["complexity"] = {"kind": "explicit_reference_chain_with_arithmetic_redundancy", "required_units": 3,
                                     "at_least_three_indispensable_inferential_steps": False,
                                     "reasoning_note": "52 fija conversión; 54 activa revocación y remite expresamente a 53 para descuento. La redundancia aritmética no permite omitir la remisión pedida."}
            elif row["case_id"] == "PE-P02-B-040":
                row["issue_kinds"] = ["documentary_discrepancy", "missing_source", "unknown_version_mapping"]
            records.append(row)
    counts = {label: sum(case["answerability"] == label for case in records)
              for label in ("answerable", "insufficient", "ambiguous")}
    result = {"schema_version": 1, "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "dataset_role": "development", "reference_origin": "two_agent_reviews_with_coordinator_adjudication",
              "human_jurist_review": False, "held_out_test": False, "pilot240_complete": False,
              "inputs": EXPECTED, "code_sha256": sha256(Path(__file__)), "evidence_units": units, "cases": records,
              "counts": counts, "pre_adjudication_agreement": {"n": len(agreements),
                  "exact_answerability": sum(row["exact"] for row in agreements),
                  "binary_respondible": sum(row["respondible_equal"] for row in agreements), "per_case": agreements},
              "independent_case_count": None, "semantic_grouping_complete": False,
              "limitations": ["Agreement is not legal accuracy; both reviewers use the same model family.",
                  "Known development formulations; no held-out test or human jurist certification.",
                  "Shared sources and provisions create dependency; formulations are not independent observations.",
                  "Evidence-unit count is not inferential depth. External legal applicability remains unverified."]}
    atomic_json(output, result)
    print(json.dumps({"path": str(output), "sha256": sha256(output), "counts": counts,
                      "evidence_units": len(units), "agreement": result["pre_adjudication_agreement"]["exact_answerability"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    adjudicate(parser.parse_args().root)
