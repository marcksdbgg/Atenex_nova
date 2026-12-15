"""[M] Ejercicio aislado de componentes del producto con datos reales del corpus del arnés (solo lectura, sin servicios).

1. Troceado: workers/jobs/mem_builder_job.build_document_chunks + TokenBudgetPolicy (producto, tal cual) sobre el
   texto de normas del corpus convertido en nodos de párrafo, en dos variantes del parser:
   A) el encabezado «Artículo N.-» queda dentro del párrafo (texto plano / Docling si no lo etiqueta como título);
   B) Docling lo etiqueta section_header: HierarchicalChunker lo saca del texto y lo deja solo en heading_path.
2. Canal léxico: qué tokens descarta tokenize() (len<=2) en referencias jurídicas típicas.
3. Marcadores de contradicción por subcadena («but» dentro de palabras españolas).
4. Longitudes en tokens: SPLADE inglés (tope 512) y bge-reranker-v2-m3 (tope 1 024 por par) con trozos de tamaño
   producto (hasta ~3 200 caracteres) y los 424 prompts del benchmark como pregunta.
5. Tiempos: build_prompt v2 + empaquetado por ventana (chars3) + build_response + assess_answer con 100 pasajes.
"""
import json
import pickle
import re
import statistics
import time
from collections import Counter
from pathlib import Path

from atenex_nova.application.orchestrators.retrieval_orchestrator import RetrievalOrchestrator as RO
from atenex_nova.application.policies.context_packing_policy import ContextPackingPolicy
from atenex_nova.application.policies.corpus_profiles.legal_pe import INSTRUCTION_V2
from atenex_nova.application.policies.token_budget_policy import TokenBudgetPolicy
from atenex_nova.domain.entities.document_node import DocumentNode
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.services.answer_verification import VerificationMode, VerificationPolicy, assess_answer
from atenex_nova.domain.services.sentence_citation import AnswerContract, build_prompt, build_response, render_v2
from atenex_nova.domain.value_objects.identifiers import NodeType
from atenex_nova.infrastructure.embeddings.bm25_encoder import tokenize
from atenex_nova.infrastructure.llm.token_counters import chars3
from atenex_nova.workers.jobs.mem_builder_job import build_document_chunks

HERE = Path(__file__).resolve().parent
F = HERE.parent / 'forense'
B = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/exams-benchmark-v1')
C = pickle.load(open(F / 'corpus.pkl', 'rb')); P = C['P']; titles = C['titles']
out = {}

# ---- 1. troceado --------------------------------------------------------------------------------------------
ART = re.compile(r'(?m)^\s*(Art[íi]culo\s*\d+[°º]?(?:-[A-Z])?\s*\.?\s*[-–—.])')


def doc_text(doc):
    """Reconstruye el texto de un documento desde las ventanas del arnés (paso 1 000 de 1 200: sin solape)."""
    ps = sorted((v for v in P.values() if v['doc'] == doc and v.get('start') is not None), key=lambda v: v['start'])
    text, end = '', 0
    for v in ps:
        if v['start'] >= end:
            text += v['text']
        else:
            text += v['text'][end - v['start']:]
        end = max(end, v['end'] or 0)
    return text


def nodes_for(text, doc, variant):
    parts = [p for p in ART.split(text)]
    nodes, order, heading = [], 0, []
    pre = parts[0]
    for para in [x for x in pre.split('\n\n') if x.strip()]:
        nodes.append(DocumentNode(id=f'n{order}', document_id=doc, node_type=NodeType.PARAGRAPH, raw_text=para,
                                  normalized_text='', order_index=order, metadata={'heading_path': []})); order += 1
    for k in range(1, len(parts), 2):
        head, body = parts[k].strip(), parts[k + 1]
        paras = [x for x in body.split('\n\n') if x.strip()] or ['']
        for j, para in enumerate(paras):
            if variant == 'A':
                txt = (head + ' ' + para) if j == 0 else para
                hp = []
            else:  # B: Docling section_header -> fuera del texto
                txt, hp = para, [head]
            if not txt.strip():
                continue
            nodes.append(DocumentNode(id=f'n{order}', document_id=doc, node_type=NodeType.PARAGRAPH, raw_text=txt,
                                      normalized_text='', order_index=order, metadata={'heading_path': hp}))
            order += 1
    return nodes, [parts[k].strip() for k in range(1, len(parts), 2)]


docs_by_title = Counter(v['doc'] for v in P.values())
cands = [d for d, _ in docs_by_title.most_common(80) if re.search(r'C[óo]digo|Ley|Constituci', titles.get(d, ''))][:6]
chunk_stats = {}
for doc in cands:
    text = doc_text(doc)
    for variant in ('A', 'B'):
        nodes, heads = nodes_for(text, doc, variant)
        if len(heads) < 20:
            continue
        t = time.perf_counter()
        chunks = build_document_chunks(doc, nodes, policy=TokenBudgetPolicy(), min_tokens=400, max_tokens=800,
                                       overlap_tokens=80)
        ms = (time.perf_counter() - t) * 1000
        # artículos partidos: el cuerpo de un artículo (nodos con ese encabezado) repartido en >1 trozo
        art_of_node = {}
        cur = None
        for nd in nodes:
            hp = nd.metadata.get('heading_path') or []
            m = ART.match(nd.raw_text) if variant == 'A' else None
            if variant == 'A' and m:
                cur = m.group(1)
            elif variant == 'B' and hp:
                cur = hp[0]
            art_of_node[nd.id] = cur
        chunks_of_art = {}
        for c in chunks:
            for nid in c.node_ids:
                chunks_of_art.setdefault(art_of_node.get(nid), set()).add(c.id)
        split = sum(1 for a, s in chunks_of_art.items() if a and len(s) > 1)
        multi = sum(1 for c in chunks if len({art_of_node.get(n) for n in c.node_ids} - {None}) > 1)
        num_in_text = sum(1 for h in heads if any(re.sub(r'\s+', '', h)[:14] in re.sub(r'\s+', '', c.text) for c in chunks))
        chunk_stats[f'{doc}:{variant}'] = {
            'titulo': titles.get(doc, '')[:70], 'articulos': len(heads), 'trozos': len(chunks),
            'chars_p50': statistics.median(len(c.text) for c in chunks), 'chars_max': max(len(c.text) for c in chunks),
            'articulos_por_trozo_p50': statistics.median(len({art_of_node.get(n) for n in c.node_ids} - {None}) for c in chunks),
            'trozos_con_varios_articulos': multi, 'articulos_partidos_entre_trozos': split,
            'encabezados_presentes_en_texto_de_algun_trozo': num_in_text, 'ms': round(ms, 1)}
out['troceado'] = chunk_stats

# ---- 2. tokens léxicos descartados ------------------------------------------------------------------------
refs = ['artículo 20 inciso 2 del CP', 'art. 927 del CC', 'Ley N.° 30364, art. 15', 'D. Leg. 1049 art. 2',
        'TUO de la LPAG, numeral 4.1', 'CPC 190 y CC 2051']
out['tokenize'] = {r: tokenize(r) for r in refs}

# ---- 3. contradicción por subcadena -----------------------------------------------------------------------
texts = [v['text'] for v in P.values()]
flag = [RO._contains_contradiction(t) for t in texts]
only_but = 0
for t, f in zip(texts, flag, strict=True):
    if f:
        low = t.lower()
        real = any(m in low for m in ('however', 'sin embargo', 'no obstante', 'contradict')) or re.search(r'\bbut\b', low)
        only_but += not real
words = Counter(w for t in texts for w in re.findall(r'\w*but\w*', t.lower()) if w != 'but')
out['contradiccion_subcadena'] = {'pasajes': len(texts), 'marcados': sum(flag), 'marcados_solo_por_subcadena_but': only_but,
                                  'palabras_mas_frecuentes': words.most_common(8)}

# ---- 4. longitudes en tokens -------------------------------------------------------------------------------
from transformers import AutoTokenizer  # noqa: E402

items = json.loads((B / 'inputs/items-test.json').read_bytes())['items']
samples = []
for doc in cands[:4]:
    t = doc_text(doc)
    samples += [t[k:k + 3200] for k in range(0, min(len(t), 3200 * 60), 3200)]
tok_s = AutoTokenizer.from_pretrained('prithivida/Splade_PP_en_v1', local_files_only=True)
tok_r = AutoTokenizer.from_pretrained('BAAI/bge-reranker-v2-m3', local_files_only=True)
ls = [len(tok_s(s)['input_ids']) for s in samples]
lq = [len(tok_r(it['prompt'])['input_ids']) for it in items]
lp = [len(tok_r(s, add_special_tokens=False)['input_ids']) for s in samples]
pair_over = sum(1 for q in lq for p in lp[:40] if q + p + 4 > 1024) / (len(lq) * len(lp[:40]))
out['tokens'] = {'muestras_3200c': len(samples), 'splade_tokens_p50': statistics.median(ls), 'splade_max': max(ls),
                 'splade_frac_sobre_512': round(sum(x > 512 for x in ls) / len(ls), 3),
                 'splade_frac_texto_perdido_media': round(statistics.mean(max(0, x - 512) / x for x in ls), 3),
                 'reranker_pregunta_tokens_p50': statistics.median(lq), 'reranker_pregunta_max': max(lq),
                 'reranker_pasaje3200_tokens_p50': statistics.median(lp),
                 'reranker_frac_pares_sobre_1024': round(pair_over, 3)}

# ---- 5. tiempos del contrato con 100 pasajes ---------------------------------------------------------------
pids = list(P)[:100000:850][:100]
evid = [EvidenceItem(id=str(n), query_id='q', source_type='chunk', source_id=p, score=1.0 - n / 1000, rank=n + 1,
                     document_id=P[p]['doc'], title=titles.get(P[p]['doc'], ''), snippet=P[p]['text'][:200],
                     text=P[p]['text'], metadata={'source_text': P[p]['text']}) for n, p in enumerate(pids)]
for e in evid:
    e.citation_candidate = True
q = items[0]['prompt']
t = time.perf_counter()
pack = ContextPackingPolicy().build_window('q', 'multi_hop', evid, token_budget=836_000, count_tokens=chars3,
                                          render=lambda ps: render_v2(__import__('atenex_nova.domain.services.sentence_citation', fromlist=['index_passages']).index_passages(ps)))
t_pack = (time.perf_counter() - t) * 1000
from atenex_nova.application.policies.context_packing_policy import generation_passage  # noqa: E402

passages = [generation_passage(it, str(n), full_text=True) for n, it in enumerate(pack.items, 1)]
t = time.perf_counter(); prompt, index = build_prompt(AnswerContract.V2, q, passages, instruction=INSTRUCTION_V2)
t_prompt = (time.perf_counter() - t) * 1000
fake = {'answer': 'Respuesta: B', 'claims': [{'text': 'x', 'citations': [{'passage_id': 'p1', 'sentence_ids': ['p1.s1', 'p1.s2']}]},
                                             {'text': 'y', 'citations': [{'passage_id': 'p3', 'sentence_ids': ['p3.s99']}]}],
        'insufficiency': None}
t = time.perf_counter(); resp, traces = build_response(fake, index)
ass = assess_answer(resp, {p.id: p.text for p in passages}, VerificationPolicy(mode=VerificationMode.REPORT))
t_resp = (time.perf_counter() - t) * 1000
out['contrato'] = {'pasajes_empaquetados': len(pack.items), 'tokens_chars3': pack.estimated_tokens,
                   'prompt_chars': len(prompt), 'oraciones': sum(len(i.spans) for i in index),
                   'ms_empaquetado': round(t_pack, 1), 'ms_prompt': round(t_prompt, 1), 'ms_respuesta_y_verificacion': round(t_resp, 1),
                   'decision_verificacion_falsa': ass.decision, 'motivos': list(ass.reasons)}
(HERE / '03_componentes.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
