"""E4 paso 5: peticiones del juez (Message Batches) para chats y Atenex, con el mismo prompt y el mismo esquema, y su
coste estimado. NO envía nada: solo escribe requests.jsonl. Sin red ni API.

Unidad juzgada
- Chats: cada cita resuelta (resolved_chats.jsonl): la frase del chat que sostiene + el texto oficial del artículo.
- Atenex: cada par (afirmación, pasaje citado) de responses/ATX-SONNET/*.json (claims[] + citation_traces resueltas):
  la afirmación + el texto del artículo del índice que contiene las oraciones citadas o, si no caen en ninguno, el
  pasaje completo citado (~1 200 caracteres).
- Texto de la fuente: palabras pegadas resegmentadas (common.resegment); artículos de más de 6 000 caracteres se
  recortan a la cabecera más una ventana alrededor del inciso citado (o a los primeros 6 000 si no hay inciso).
Coste: tokens ≈ caracteres / 4 (aproximación declarada); salida supuesta de 300 tokens por petición; Haiku 5.5 por lote
a USD 0,05/M de entrada y 0,25/M de salida. Tope de E4: USD 1; si la estimación pasa de USD 0,80 se muestrea con
semilla fija, estratificado por sistema, hasta quedar por debajo.
Salida: requests.jsonl, requests_map.jsonl, cost_estimate.json.
"""
import glob
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BENCH, E4, NORMS, SEED, clean_for_judge, corpus, doc_text, dump, load  # noqa: E402

MODEL = 'claude-haiku-5-5'
MAX_TOKENS = 4000          # el benchmark truncó 225 respuestas del juez con 800
PRICE_IN, PRICE_OUT = 0.05, 0.25   # USD por millón, lote
OUT_TOKENS = 300
CAP_TARGET = 0.80
MAX_CHARS = 6000
# artículo entero vaciado en el texto vigente del corpus: «Artículo 153.- (*) Artículo sin contenido por la reubicación…»
VACIO = re.compile(r'\s*[“"]?\s*Art[íi]culo\s*\S{1,6}\s*[\.\-–:]+\s*\(\*\)\s*Art[íi]culo\s+(?:derogado|sin\s+contenido)', re.I)

PROMPT = """Eres un verificador jurídico. Un sistema escribió la afirmación de abajo y citó como fundamento la fuente indicada. Decide si el texto oficial de esa fuente respalda lo que la afirmación le atribuye.

Reglas:
- Juzga solo la parte de la afirmación que se apoya en esta fuente. Si la frase cita varias normas o artículos, ignora lo que atribuye a los demás.
- Usa el texto oficial que se te da y no completes con conocimiento propio lo que el texto no dice. Única excepción: para distinguir «no_respalda» de «articulo_equivocado» puedes usar lo que sepas del derecho peruano.
- El texto puede traer notas de modificación o derogación, restos de maquetación o palabras pegadas por la extracción del PDF; léelo con esa tolerancia.

Veredictos:
- respalda: el texto dice lo que la afirmación le atribuye (con otras palabras vale).
- respalda_parcialmente: dice una parte, o lo dice con una diferencia relevante (plazo, sujeto, requisito, excepción, monto).
- no_respalda: el texto no dice eso o dice algo distinto.
- articulo_equivocado: el texto no lo dice, pero estás razonablemente seguro de que lo afirmado es correcto y está en otro artículo o inciso de la misma norma; indica cuál en «articulo_correcto».

AFIRMACIÓN:
{claim}

FUENTE CITADA: {ref}

TEXTO OFICIAL DE LA FUENTE:
{text}"""

SCHEMA = {
    'type': 'object',
    'properties': {
        'veredicto': {'type': 'string', 'enum': ['respalda', 'respalda_parcialmente', 'no_respalda', 'articulo_equivocado']},
        'articulo_correcto': {'type': 'string', 'description': 'Solo con articulo_equivocado; si no, cadena vacía.'},
        'motivo': {'type': 'string', 'description': 'Una frase de hasta 25 palabras.'},
    },
    'required': ['veredicto', 'articulo_correcto', 'motivo'],
    'additionalProperties': False,
}


def params(claim, ref, text):
    return {'model': MODEL, 'max_tokens': MAX_TOKENS,
            'output_config': {'effort': 'low', 'format': {'type': 'json_schema', 'schema': SCHEMA}},
            'messages': [{'role': 'user', 'content': PROMPT.format(claim=claim, ref=ref, text=text)}]}


def inciso_number(c):
    m = re.match(r'\.(\d{1,3})', c.get('sub') or '')
    if m:
        return m.group(1)
    m = re.search(r'(?:inciso|inc\.|numeral|num\.)\s*(\d{1,3})', c.get('inciso') or '')
    return m.group(1) if m else None


def excerpt(text, inc=None, art=None):
    if len(text) <= MAX_CHARS:
        return text, False
    if inc:
        pats = [rf'(?m)^\s*[“"]?\s*{inc}\s*[\.\)\-°º]', rf'(?m)^\s*[“"]?\s*{art}\.{inc}\b'] if art else [rf'(?m)^\s*{inc}\s*[\.\)]']
        for p in pats:
            m = re.search(p, text[300:])
            if m:
                s = m.start() + 300
                return text[:400] + '\n[…]\n' + text[max(400, s - 300):s + MAX_CHARS - 1000], True
    return text[:MAX_CHARS] + '\n[…]', True


def chat_units(index_texts, summ):
    units = []
    for line in open(E4 / 'resolved_chats.jsonl'):
        c = json.loads(line)
        if c['status'] != 'resuelta':
            continue
        raw = index_texts[c['norm']][c['art']]
        text, cut = excerpt(raw, inciso_number(c), c['art'] if c['art'].isdigit() else None)
        art_label = f"artículo {c['art'][3:]} del Título Preliminar" if c['art'].startswith('TP-') else f"artículo {c['art']}"
        tail = (c['sub'] or '') + (f", {c['inciso']}" if c['inciso'] else '')
        ref = f"{NORMS[c['norm']][0]}, {art_label}{tail}"
        units.append({'system': c['system'], 'item_id': c['item_id'], 'cite_id': c['id'], 'norm': c['norm'],
                      'art': c['art'], 'how': c['how'], 'claim': c['claim'], 'ref': ref, 'text': clean_for_judge(text),
                      'truncated': cut, 'vacio': bool(VACIO.match(raw)),
                      'derogado_en_bloque': c['status_reason'] == 'derogado_en_bloque'})
    return units


def atx_units(index, summ):
    P = corpus()['P']
    titles = corpus()['titles']
    doc2norm = {s['doc']: n for n, s in summ.items() if n not in ('LPAG',)}
    arts_by_doc = {}
    for n, arts in index.items():
        if summ[n]['doc'] in doc2norm and doc2norm[summ[n]['doc']] == n:
            arts_by_doc[summ[n]['doc']] = sorted(((a['start'], a['end'], k) for k, a in arts.items()), key=lambda x: x[0])
    units = []
    for f in sorted(glob.glob(str(BENCH / 'responses/ATX-SONNET/*.json'))):
        r = json.loads(Path(f).read_bytes())
        claims = (r.get('parsed') or {}).get('claims') or []
        spans = defaultdict(list)
        for t in r.get('citation_traces') or []:
            if t.get('resolved'):
                spans[(t['claim_index'], t['owner_passage_id'])].append((t['start'], t['end']))
        for (ci, pid), sp in spans.items():
            p = P[pid]
            doc = p['doc']
            claim = claims[ci].get('text', '') if ci < len(claims) else ''
            a0, a1 = p['start'] + min(s for s, _ in sp), p['start'] + max(e for _, e in sp)
            hit = [x for x in arts_by_doc.get(doc, []) if x[0] < a1 and x[1] > a0]
            if hit:
                n = doc2norm[doc]
                t = doc_text(doc)
                parts, cut = [], False
                for s, e, k in hit[:3]:
                    tx, c2 = excerpt(t[s:e])
                    parts.append(tx); cut |= c2
                text = '\n\n'.join(parts)
                labels = [f"artículo {k[3:]} del Título Preliminar" if k.startswith('TP-') else f"artículo {k}" for _, _, k in hit[:3]]
                ref = f"{NORMS[n][0]}, {', '.join(labels)}"
                kind, norm, art = 'articulo', n, ','.join(k for _, _, k in hit[:3])
            else:
                text, cut = p['text'], False
                ref = f"{titles.get(doc) or doc} (fragmento citado)"
                kind, norm, art = 'pasaje', doc2norm.get(doc, ''), ''
            units.append({'system': 'ATX', 'item_id': r['case_id'], 'claim_index': ci, 'passage_id': pid, 'doc': doc,
                          'source_kind': kind, 'norm': norm, 'art': art, 'claim': claim, 'ref': ref,
                          'text': clean_for_judge(text), 'truncated': cut})
    return units


def est_cost(units):
    tin = sum(len(PROMPT.format(claim=u['claim'], ref=u['ref'], text=u['text'])) for u in units) / 4
    return tin, len(units) * OUT_TOKENS, (tin * PRICE_IN + len(units) * OUT_TOKENS * PRICE_OUT) / 1e6


def main():
    index, summ, texts = load(E4 / 'index.json'), load(E4 / 'index_summary.json'), load(E4 / 'index_texts.json')
    chats = chat_units(texts, summ)
    atx = atx_units(index, summ)
    allu = chats + atx
    tin, tout, usd = est_cost(allu)
    report = {'assumptions': {'tokens_per_char': 0.25, 'output_tokens_per_request': OUT_TOKENS, 'price_in_per_M': PRICE_IN,
                              'price_out_per_M': PRICE_OUT, 'model': MODEL, 'max_tokens': MAX_TOKENS, 'effort': 'low',
                              'cap_usd': 1.0, 'sampling_threshold_usd': CAP_TARGET},
              'full': {'requests': len(allu), 'input_tokens_est': round(tin), 'output_tokens_est': tout,
                       'usd_est': round(usd, 4)}}
    sel = allu
    if usd > CAP_TARGET:  # muestreo estratificado por sistema, misma fracción
        frac = CAP_TARGET / usd * 0.98
        rng = random.Random(SEED)
        by = defaultdict(list)
        for u in allu:
            by[u['system']].append(u)
        sel = [u for s in sorted(by) for u in rng.sample(by[s], round(len(by[s]) * frac))]
        report['sampled_fraction'] = round(frac, 4)
    tin, tout, usd = est_cost(sel)
    report['selected'] = {'requests': len(sel), 'input_tokens_est': round(tin), 'output_tokens_est': tout, 'usd_est': round(usd, 4),
                          'by_system': dict(Counter(u['system'] for u in sel))}
    per = {}
    for s in sorted({u['system'] for u in sel}):
        su = [u for u in sel if u['system'] == s]
        a, b, c = est_cost(su)
        per[s] = {'requests': len(su), 'input_tokens_est': round(a), 'usd_est': round(c, 4),
                  'truncated_sources': sum(u['truncated'] for u in su)}
    report['by_system'] = per
    report['atx_source_kind'] = dict(Counter(u['source_kind'] for u in sel if u['system'] == 'ATX'))
    report['chat_attribution'] = {s: dict(Counter(u['how'] for u in sel if u['system'] == s)) for s in ('GPT', 'CL')}
    report['chat_vacio'] = {s: sum(u['vacio'] for u in sel if u['system'] == s) for s in ('GPT', 'CL')}
    with open(E4 / 'requests.jsonl', 'w') as fr, open(E4 / 'requests_map.jsonl', 'w') as fm:
        for k, u in enumerate(sel):
            cid = f"{'a' if u['system'] == 'ATX' else 'c'}-{u['system']}-{k:05d}"
            fr.write(json.dumps({'custom_id': cid, 'params': params(u['claim'], u['ref'], u['text'])}, ensure_ascii=False) + '\n')
            meta = {k2: v for k2, v in u.items() if k2 != 'text'}
            meta['custom_id'] = cid
            fm.write(json.dumps(meta, ensure_ascii=False) + '\n')
    dump(E4 / 'cost_estimate.json', report)
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
