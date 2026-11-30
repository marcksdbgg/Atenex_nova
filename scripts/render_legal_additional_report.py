"""Create an immutable offline comparison of observed responses and source spans."""

import argparse
import datetime
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.domain.services.quote_anchor import resolve_quote
from compare_legal_generators import g1_technical_problems
from legal_adjudication_integrity import verify_adjudication_freeze
from legal_experiment_core import validate_bundle
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_replay_review import inspect_response

PAGE = """<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Atenex · Comparación de respuestas</title>
<style>
:root{font-family:system-ui,sans-serif;color:#172b37;background:#f3f5f5}*{box-sizing:border-box}
body{margin:0;overflow-wrap:anywhere}header,main{max-width:1550px;margin:auto;padding:24px 32px}header{padding-bottom:12px}
h1{font-size:29px;letter-spacing:-.6px;margin:4px 0 10px}h2{font-size:21px}h3{font-size:18px}
p,li{line-height:1.5}.eyebrow{color:#437161;font-size:13px;font-weight:700;letter-spacing:1.5px}
.notice{background:#e5eeea;border-left:4px solid #437161;padding:14px 18px;margin:20px 0}
.muted{color:#53636c;font-size:13px;overflow-wrap:anywhere}.controls{display:flex;gap:20px;align-items:end;flex-wrap:wrap}
label{display:grid;gap:6px;font-size:13px;font-weight:600;max-width:100%}.controls>label:first-child{flex:1;min-width:0}select{padding:10px;border:1px solid #b9c9c7;border-radius:6px;background:white;max-width:100%}
#case{min-width:300px}.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
article{background:white;border:1px solid #d5dddf;border-radius:10px;padding:20px;min-width:0}
/* Long unbroken strings (hashes, identifiers, joined extraction text) must wrap inside their card. */
.cards>*,article>*,.review,.review>*,.claim,.claim>*,details,details>*{min-width:0;max-width:100%}
article h3{margin-top:0}.status{display:block;padding:8px 10px;border-radius:5px;background:#edf0f2;font-size:13px}
.pass{background:#dfefe7}.fail{background:#f9e5df}.review{border-top:1px solid #dae1e4;margin-top:16px;padding-top:10px}
details{margin:12px 0}summary{cursor:pointer;line-height:1.4;font-size:14px;font-weight:600}
blockquote{margin:10px 0;padding-left:12px;border-left:3px solid #c5d5ce;white-space:pre-wrap;font-size:14px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.5 ui-monospace,monospace;background:#f3f6f6;padding:12px;border-radius:5px;max-height:420px;overflow:auto}
a{color:#225c84}code{overflow-wrap:anywhere;font-size:12px}.claim{border-top:1px solid #e4e9e9;margin-top:14px;padding-top:4px}
@media(max-width:1000px){.cards{grid-template-columns:1fr}header,main{padding:20px}#case{min-width:0;width:100%}}
</style><header><div class="eyebrow">ATENEX · EVIDENCIA DOCUMENTAL</div>
<h1>Comparación de respuestas</h1><p id="capture" class="muted"></p>
<div class="notice">Diagnóstico de desarrollo sobre 28 preguntas conocidas y 104 pasajes seleccionados.
La revisión mostrada es automatizada. Su cobertura se indica arriba; no es un test reservado ni acredita vigencia jurídica externa.
La fidelidad de la cita se muestra por separado del soporte de la afirmación en el pasaje entregado.
El juicio de soporte puede usar el pasaje completo; una cita fabricada no recibe crédito.</div></header>
<main><div class="controls"><label>Pregunta<select id="case"></select></label><label>Repetición<select id="rep"><option value="0">1 · semilla 418</option><option value="1">2 · semilla 419</option><option value="2">3 · semilla 420</option></select></label></div>
<h2 id="question"></h2><details><summary>Referencia y condiciones exigidas</summary><p id="reference"></p><ul id="required"></ul></details>
<div class="cards" id="cards"></div><details><summary>Identidad y límites de esta captura</summary><pre id="identity"></pre></details></main>
<script id="data" type="application/json">__DATA__</script><script>
const D=JSON.parse(document.getElementById('data').textContent),$=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
$('capture').textContent=`${D.generator_id} · Captura: ${D.captured_at} · ${D.response_count}/${D.expected_response_count} salidas disponibles · ${D.reviewed_count} revisadas`;
D.cases.forEach(c=>{const o=el('option',c.id+' · '+c.question);o.value=c.id;$('case').append(o)});
$('identity').textContent=JSON.stringify(D.manifest,null,2);
function sourceCitation(parent,citation,pack){
 const detail=el('details'),p=D.passages[citation.passage_id];const label={exact:'cita exacta',whitespace_only:'equivalencia de espacios',invalid:'ancla inválida',ambiguous:'ancla ambigua'}[citation.anchor_status];detail.append(el('summary',citation.passage_id+' · '+label));
 detail.append(el('blockquote',citation.quote));
 if(citation.strict_anchor_status!==citation.anchor_status)detail.append(el('p','Anclaje con normalización estricta: '+citation.strict_anchor_status+'; juicio revisado: '+citation.anchor_status,'muted'));
 const supportLabels={full:'completo',partial:'parcial',none:'no sustenta la afirmación',contradicts:'contradice la afirmación'};
 detail.append(el('p','Crédito de la cita canónica: '+(supportLabels[citation.reviewed_support]??citation.reviewed_support??'pendiente de revisión'),'status '+(citation.reviewed_support==='none'?'fail':'')));
 if(citation.reviewed_passage_semantic_support!==undefined)detail.append(el('p','Soporte semántico del pasaje: '+(supportLabels[citation.reviewed_passage_semantic_support]??'pendiente de revisión')));
 if(citation.reviewed_support_reason)detail.append(el('p',citation.reviewed_support_reason,'muted'));
 if(citation.anchor_adjudication)detail.append(el('p','Revisión de la página original: '+citation.anchor_adjudication,'notice'));
 if(p&&pack.includes(p.id)){
  const a=el('a',`Abrir original · ${p.document_id} · página ${p.page_start??'sin página'}`);a.href=p.source_url;a.target='_blank';a.rel='noopener';detail.append(a);
  detail.append(el('pre',p.text));
  detail.append(el('p',`Offsets del pasaje: ${p.start}–${p.end} · Extracción: ${p.extraction_sha256}`,'muted'));
 }else detail.append(el('p','El pasaje citado no forma parte de la evidencia entregada.','muted'));
 parent.append(detail);
}
function render(){
 const c=D.cases.find(c=>c.id===$('case').value),rep=Number($('rep').value);$('question').textContent=c.question;$('reference').textContent=c.reference_answer;
 $('required').replaceChildren(...c.required_claims.map(x=>el('li',x)));$('cards').replaceChildren();
 for(const config of ['JINA','LAYA-ZS','JEFF-OPEN']){
  const a=el('article');a.append(el('h3',config==='H0'?'Híbrido sin reranking':config));
  const r=D.responses.find(r=>r.case_id===c.id&&r.config_id===config&&r.repetition===rep);
  if(!r){a.append(el('p','Salida pendiente en esta captura.','status'));$('cards').append(a);continue}
  a.append(el('p',`Finalización: ${r.done_reason??r.status} · ${r.wall_seconds.toFixed(1)} s · salida ${r.completion_tokens??'?'} tokens`,'muted'));
  a.append(el('p',r.technical_problems.length?'Fallo técnico: '+r.technical_problems.join(', '):'Estructura y finalización completas','status '+(r.technical_problems.length?'fail':'')));
  const score=r.review?.overall_supported_correct;
  a.append(el('span',score===true?'Correcta, completa y soportada':score===false?'No cumple el criterio completo':'Pendiente de revisión semántica','status '+(score===true?'pass':score===false?'fail':'')));
  if(r.response){
   a.append(el('p',r.response.answer));
   if(r.response.insufficiency)a.append(el('p','Insuficiencia declarada: '+r.response.insufficiency,'notice'));
   for(const claim of Array.isArray(r.response.claims)?r.response.claims:[]){const block=el('div',undefined,'claim');
    if(!claim||typeof claim!=='object'||Array.isArray(claim)){block.append(el('pre','Elemento no canónico: '+JSON.stringify(claim)));a.append(block);continue}
    block.append(el('p',claim.text));for(const citation of Array.isArray(claim.citations)?claim.citations:[])if(citation&&typeof citation.passage_id==='string'&&typeof citation.quote==='string')sourceCitation(block,citation,r.provided_ids);a.append(block)}
  }else a.append(el('pre',r.error??'Salida no interpretable'));
  const original=el('details');original.append(el('summary','Salida original sin reparar'),el('pre',r.raw_response_text??''));a.append(original);
  if(r.review){const b=el('div',undefined,'review');b.append(el('p',r.review.reason));b.append(el('p',`Condiciones cubiertas: ${r.review.required_claims_covered}/${r.review.required_claims_total}. Error material: ${r.review.material_error===true?'sí':r.review.material_error===false?'no':'sin resolver'}.`,'muted'));a.append(b)}
  const p=el('details');p.append(el('summary',`Evidencia entregada · ${r.provided_ids.length} pasajes · ${r.packed_tokens} tokens`));
  for(const id of r.provided_ids){const x=D.passages[id];const d=el('details');d.append(el('summary',x.document_id+' · p.'+x.page_start+' · '+id),el('pre',x.text));p.append(d)}a.append(p);
  a.append(el('p','Bundle: '+r.bundle_hash,'muted'));$('cards').append(a);
 }
}
$('case').addEventListener('change',render);$('rep').addEventListener('change',render);render();
</script></html>"""


def render(root, output, source=None):
    if output.exists():
        raise FileExistsError("Create a new capture; do not overwrite a report")
    source = source or root
    dataset = json.loads((source / "dataset.json").read_text())
    case_ids = {case["id"] for case in dataset["cases"]}
    if not case_ids or len(case_ids) != len(dataset["cases"]):
        raise ValueError("Empty or duplicate dataset question identities")
    expected_keys = {(cid, config, rep) for cid in case_ids
                     for config in ("JINA", "LAYA-ZS", "JEFF-OPEN") for rep in range(3)}
    snapshot = source.parents[1] / "snapshots" / dataset["snapshot_id"] / "inputs"
    if source != root:
        replay = json.loads((root / "manifest.json").read_text())
        if Path(replay["source_root"]).resolve() != source.resolve():
            raise ValueError("Replay source differs")
        for name, expected in replay["frozen_input_sha256"].items():
            if sha256(source / name) != expected:
                raise ValueError("Replay input changed: " + name)
    passages = {p["id"]: dict(p) for p in dataset["passages"]}
    for p in passages.values():
        path = (snapshot / p["source_path"]).resolve()
        if not path.is_relative_to(snapshot.resolve()) or sha256(path) != p["source_sha256"]:
            raise ValueError("Source path or hash mismatch")
        p["source_url"] = path.as_uri() + (f"#page={p['page_start']}" if p.get("page_start") else "")
    reviews, inputs = {}, {str(source / "dataset.json"): sha256(source / "dataset.json")}
    for path in sorted(root.glob("blind-review-batch-*/adjudication-v*.json")):
        inputs[str((path.parent / "freeze-adjudication-v1.json").relative_to(root))] = verify_adjudication_freeze(path)
        adjudication = json.loads(path.read_text())
        inputs[str(path.relative_to(root))] = sha256(path)
        for row in adjudication["observed_outputs"]:
            key = (row["provenance"]["case_id"], row["provenance"]["config_id"], row["provenance"]["rep"])
            if key in reviews:
                raise ValueError("Multiple adjudications for same observed output; choose one explicitly")
            if key not in expected_keys or type(key[2]) is not int:
                raise ValueError("Unexpected reviewed output identity")
            reviews[key] = row
    responses = []
    response_keys = set()
    generators = set()
    for path in sorted((root / "responses").rglob("*.json")):
        raw = json.loads(path.read_text())
        generators.add(raw.get("generator_id", "G1"))
        config, case_id = raw["config_id"], raw["case_id"]
        key = (case_id, config, raw["repetition"])
        if key not in expected_keys or type(key[2]) is not int or key in response_keys:
            raise ValueError("Duplicate or unexpected response identity")
        response_keys.add(key)
        pack_path = source / "bundles" / config / f"{case_id}.json"
        pack = json.loads(pack_path.read_text())
        validate_bundle(pack["bundle"], dataset)
        if raw["bundle_hash"] != pack["bundle"]["bundle_hash"]:
            raise ValueError("Response bound to different evidence")
        review = reviews.get(key)
        if review and review["provenance"]["sha256"] != sha256(path):
            raise ValueError("Reviewed output changed")
        provided = {p["id"]: p for p in pack["bundle"]["passages"]}
        body, _, problems = inspect_response(raw)
        if source == root:
            problems = g1_technical_problems(raw)
        raw["response"] = body if isinstance(body, dict) else None
        citation_index = 0
        claims = (raw.get("response") or {}).get("claims", [])
        for claim in claims if isinstance(claims, list) else []:
            if not isinstance(claim, dict) or not isinstance(claim.get("citations"), list):
                continue
            for citation in claim["citations"]:
                if (not isinstance(citation, dict) or not isinstance(citation.get("passage_id"), str)
                        or not isinstance(citation.get("quote"), str)):
                    continue
                p = provided.get(citation.get("passage_id"))
                matches = resolve_quote(p["text"], citation.get("quote", ""), allow_whitespace=True) if p else ()
                citation["anchor_status"] = "invalid" if not matches else "ambiguous" if len(matches) > 1 else matches[0].match_kind
                citation["strict_anchor_status"] = citation["anchor_status"]
                citation["anchors"] = [asdict(match) for match in matches]
                if review:
                    reviewed = review["citations"][citation_index]
                    if (reviewed["claim_text"] != claim.get("text")
                            or reviewed["passage_id"] != citation.get("passage_id")
                            or reviewed.get("quote", citation["quote"]) != citation["quote"]):
                        raise ValueError("Review citation identity/order differs from generated output")
                    citation["strict_anchor_status"] = citation["anchor_status"]
                    citation["anchor_status"] = reviewed["anchor_status"]
                    citation["reviewed_support"] = reviewed["support"]
                    citation["reviewed_passage_semantic_support"] = reviewed.get("passage_semantic_support")
                    citation["reviewed_support_reason"] = reviewed.get("reason")
                    if reviewed.get("anchor_adjudication"):
                        citation["anchor_adjudication"] = (
                            "La cita conserva todos los caracteres salvo espacios y fue confirmada "
                            "visualmente. El resultado del resolvedor automático se conserva arriba."
                        )
                citation_index += 1
        if review and citation_index != len(review["citations"]):
            raise ValueError("Review has extra or missing citations")
        row = {k: raw.get(k) for k in ("case_id", "config_id", "repetition", "status", "response", "error", "wall_seconds", "bundle_hash")}
        row.update(done_reason=(raw.get("raw_response") or {}).get("done_reason"),
                   completion_tokens=(raw.get("raw_response") or {}).get("eval_count"), review=review,
                   provided_ids=list(provided), packed_tokens=pack["packed_tokens"],
                   technical_problems=problems, raw_response_text=(raw.get("raw_response") or {}).get("response"))
        responses.append(row)
        inputs[str(path.relative_to(root))] = sha256(path)
        inputs[str(pack_path)] = sha256(pack_path)
    payload = {"captured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "response_count": len(responses),
               "expected_response_count": len(expected_keys),
               "reviewed_count": sum(r["review"] is not None for r in responses), "cases": dataset["cases"],
               "responses": responses, "passages": passages, "generator_id": ", ".join(sorted(generators)),
               "manifest": {"dataset_version": dataset["dataset_version"], "snapshot_id": dataset["snapshot_id"],
                            "generation_id": dataset["generation_id"], "input_sha256": inputs, "code_sha256": sha256(Path(__file__)),
                            "reference_origin": "agent_reviewed", "human_review": False, "held_out": False,
                            "source_root": str(source), "response_root": str(root),
                            "completion_policy": "Original additional-run done/stop and canonical schema; failures retained. Strict resolver and reviewer anchor policy shown separately.",
                            "development_response_review_complete": response_keys == set(reviews) == expected_keys,
                            "missing_response_keys": sorted(expected_keys - response_keys),
                            "missing_review_keys": sorted(expected_keys - set(reviews)),
                            "complete_experiment": False}}
    encoded = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(PAGE.replace("__DATA__", encoded), encoding="utf-8")
    atomic_json(output.with_suffix(".manifest.json"), {**payload["manifest"], "report_sha256": sha256(output),
                                                     "captured_at": payload["captured_at"], "response_count": len(responses)})
    print(json.dumps({"path": str(output), "responses": len(responses), "reviewed": payload["reviewed_count"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, help="Frozen G1 dataset/bundles for a replay report")
    args = parser.parse_args()
    render(args.root, args.output, args.source)
