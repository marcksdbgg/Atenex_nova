"""[M] Primera etapa del PRODUCTO simulada offline sobre el corpus y las cachés del arnés (sin Qdrant ni API).

Mantiene fijo el troceado del arnés (ventanas de 1 200 caracteres) y aísla lo que el producto hace distinto en la
primera etapa, importando su código tal cual donde se puede:
  - router + facetas: QueryRoutingPolicy / MultiQueryRetrievalPolicy (producto);
  - canal disperso: StableSparseEncoder._encode_lexical (hash TF sin IDF; producto) puntuado como producto escalar,
    que es lo que hace Qdrant con SparseVectorParams() sin modificador;
  - denso: embeddings del arnés (embeddinggemma 768-d) truncados a 384-d y renormalizados (Matryoshka, como
    EmbeddingGemmaAdapter._truncate_normalize con embedding_profile=standard);
  - fusión por variante: réplica literal de RetrievalOrchestrator._fuse_hits + _sort_and_limit_hits (RRF 0,65/0,35,
    +0,25 y +0,35 x solapamiento léxico sobre título + extracto centrado en la consulta, doble conteo incluido),
    con _best_chunk_excerpt/_clean_chunk_content/_lexical_overlap importados del producto; tope 100 por variante;
  - fusión entre variantes: réplica de _fuse_query_variant_hits (RRF k=60 peso 1), tope 100 = pool del reranker.
Reformulación: la del arnés (perfil legal-pe, en caché); el producto usaría generic-es (no disponible offline).
Facetas: embeddings nuevos con embeddinggemma:bf16-stock en el Ollama local (el mismo digest que el arnés), caché
propia en esta carpeta. No se toca nada del arnés ni de forense/ (solo lectura).

Conjuntos (los de forense/13_ablation_first_stage.py, reconstruidos sin leer sealed-keys/):
  E = errores con base localizada (gold58.json, kind=norma, stage>=1); S = 60 aciertos con soporte 'full' (semilla
  20261130). Métrica: base completa (todos los grupos) dentro del pool de 100.
"""
import json
import pickle
import random
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

from atenex_nova.application.orchestrators.retrieval_orchestrator import RetrievalOrchestrator as RO
from atenex_nova.application.policies.multi_query_retrieval_policy import MultiQueryRetrievalPolicy
from atenex_nova.application.policies.query_routing_policy import QueryRoutingPolicy
from atenex_nova.infrastructure.embeddings.bm25_encoder import StableSparseEncoder, tokenize

HERE = Path(__file__).resolve().parent
F = HERE.parent / 'forense'
B = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/exams-benchmark-v1')
load = lambda p: json.loads(Path(p).read_bytes())
sys.path.insert(0, str(F))
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location('fs', F / '06_first_stage.py'); fs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fs)
sys.modules['__main__'].BM25 = fs.BM25
P, ids, N = fs.P, fs.ids, fs.N
titles = pickle.load(open(F / 'corpus.pkl', 'rb'))['titles']
items = {i['item_id']: i for i in load(B / 'inputs/items-test.json')['items']}
rw = load(B / 'runs/atenex/cache/rewrites.json'); qv = load(B / 'runs/atenex/cache/query-vectors.json')
rows = load(F / 'master.json')
QP, MODEL, VC = 'task: search result | query: ', 'embeddinggemma:bf16-stock', HERE / '02_facet_vectors.json'


def sets():
    g = load(F / 'gold58.json')
    E = {i: [[p['pid'] for p in gr['passages']] for gr in o['groups']] for i, o in g.items()
         if o['kind'] == 'norma' and o['stage'] >= 1}
    ok = sorted(i for i, r in rows.items() if r['ATX-SONNET_ok'] and r['support'] == 'full' and r['support_passages'])
    Ssel = sorted(random.Random(20261130).sample(ok, 60))
    pos = set(ids)
    return E, {i: [[p] for p in rows[i]['support_passages'] if p in pos] for i in Ssel}


def embed(texts):
    cache = json.loads(VC.read_text()) if VC.exists() else {}
    todo = [t for t in dict.fromkeys(texts) if t not in cache and t not in qv]
    for t in todo:
        r = urllib.request.Request('http://127.0.0.1:11434/api/embed', data=json.dumps(
            {'model': MODEL, 'input': [QP + t], 'truncate': False, 'keep_alive': '5m'}).encode(),
            headers={'Content-Type': 'application/json'})
        cache[t] = json.load(urllib.request.urlopen(r, timeout=300))['embeddings'][0]
    if todo:
        VC.write_text(json.dumps(cache))
    return {**cache, **qv}


def topk(scores, k=100):
    o = np.lexsort((np.arange(len(scores)), -scores))
    return [int(i) for i in o[:k] if scores[i] > -1e9]


class HashSparse:
    """Producto escalar de vectores hash-TF del producto (sin IDF, sin normalización por longitud)."""
    def __init__(self, texts):
        post = {}
        for d, t in enumerate(texts):
            for tok_hash, w in zip(*StableSparseEncoder._encode_lexical(t), strict=True):
                post.setdefault(tok_hash, ([], []))
                post[tok_hash][0].append(d); post[tok_hash][1].append(w)
        self.post = {k: (np.array(a, dtype=np.int64), np.array(b)) for k, (a, b) in post.items()}

    def scores(self, q):
        s = np.zeros(N)
        for h, w in zip(*StableSparseEncoder._encode_lexical(q), strict=True):
            if h in self.post:
                idx, dw = self.post[h]; s[idx] += w * dw
        s[s <= 0] = -1e18
        return s


def product_variant(text, dense, sparse, limit=100):
    """Réplica de _fuse_hits + _sort_and_limit_hits sobre trozos (ruta constante: el peso de ruta no cambia el orden)."""
    dr = {d: r for r, d in enumerate(dense, 1)}; sr = {d: r for r, d in enumerate(sparse, 1)}
    score, order = {}, []
    ov = {}
    for d in [*dense, *sparse]:
        if d not in score:
            score[d] = 0.0; order.append(d)
            snippet = RO._best_chunk_excerpt(RO._clean_chunk_content(P[ids[d]]['text']), text)
            ov[d] = RO._lexical_overlap(text, f"{titles.get(P[ids[d]]['doc'], '')} {snippet}")
        score[d] += RO._rrf_score(dr.get(d), 0.65) + RO._rrf_score(sr.get(d), 0.35) + ov[d] * 0.25
    for d in order:
        score[d] += ov[d] * 0.35  # _apply_heuristic_scores (sin heading_path en estos pasajes: +0)
    ranked = sorted(order, key=lambda d: score[d], reverse=True)
    return ranked[:limit]


def variant_rrf(lists, limit=100):
    score, order = {}, []
    for lst in lists:
        for r, d in enumerate(lst, 1):
            if d not in score:
                score[d] = 0.0; order.append(d)
            score[d] += 1.0 / (60 + r)
    return sorted(order, key=lambda d: score[d], reverse=True)[:limit]


def plain_rrf(lists, limit=100):
    s = np.zeros(N)
    for lst in lists:
        r = np.full(N, np.inf); r[lst] = np.arange(1, len(lst) + 1); s += 1.0 / (60 + r)
    return topk(s, limit)


def full(groups, pool):
    pool = set(ids[d] for d in pool)
    return all(any(p in pool for p in g) for g in groups)


if __name__ == '__main__':
    t0 = time.time()
    E, S = sets(); allit = sorted(set(E) | set(S))
    router, mq = QueryRoutingPolicy(), MultiQueryRetrievalPolicy()
    plans = {}
    for i in allit:
        q = items[i]['prompt']; mode = router.choose_mode(router.extract_features(q)).value
        plans[i] = (mode, [v.text for v in mq.build(original_text=q, retrieval_text='', route_mode=mode).variants[1:]])
    vec = embed([f for _, fs_ in plans.values() for f in fs_])
    M = fs.emb().astype(np.float32); M384 = M[:, :384] / np.linalg.norm(M[:, :384], axis=1, keepdims=True)
    bm = pickle.load(open(F / 'bm25.pkl', 'rb'))
    texts = [P[p]['text'] for p in ids]
    hs = HashSparse(texts); print('índices listos', round(time.time() - t0, 1), 's', flush=True)

    def dvec(t, dim):
        v = np.asarray(vec[t], dtype=np.float32)[:dim]; return v / (np.linalg.norm(v) or 1.0)

    lists = {}
    res = {c: {'E': 0, 'S': 0} for c in ('H', 'P', 'P_sin_facetas', 'P_fusion_con_bm25_768', 'RRF_hash_384',
                                          'RRF_bm25_768_con_facetas')}
    jacc = []
    for n, i in enumerate(allit):
        q, r = items[i]['prompt'], rw[i]['rewrite']; mode, facets = plans[i]
        var = [q, *facets, r]
        L = {}
        for t in var:
            L[(t, 'd768')] = topk(M @ dvec(t, 768)); L[(t, 'd384')] = topk(M384 @ dvec(t, 384))
            L[(t, 'bm')] = topk(bm.scores(t)); L[(t, 'hash')] = topk(hs.scores(t))
        pools = {
            'H': plain_rrf([L[(q, 'bm')], L[(q, 'd768')], L[(r, 'bm')], L[(r, 'd768')]]),
            'P': variant_rrf([product_variant(t, L[(t, 'd384')], L[(t, 'hash')]) for t in var]),
            'P_sin_facetas': variant_rrf([product_variant(t, L[(t, 'd384')], L[(t, 'hash')]) for t in (q, r)]),
            'P_fusion_con_bm25_768': variant_rrf([product_variant(t, L[(t, 'd768')], L[(t, 'bm')]) for t in (q, r)]),
            'RRF_hash_384': plain_rrf([L[(q, 'hash')], L[(q, 'd384')], L[(r, 'hash')], L[(r, 'd384')]]),
            'RRF_bm25_768_con_facetas': plain_rrf([L[(t, k)] for t in var for k in ('bm', 'd768')]),
        }
        for c, pool in pools.items():
            if i in E: res[c]['E'] += full(E[i], pool)
            if i in S: res[c]['S'] += full(S[i], pool)
        jacc.append(len(set(pools['P']) & set(pools['H'])) / len(set(pools['P']) | set(pools['H'])))
        lists[i] = {c: [ids[d] for d in pool] for c, pool in pools.items()}
        if n % 20 == 0:
            print(n, round(time.time() - t0, 1), flush=True)
    out = {'n_E': len(E), 'n_S': len(S), 'base_completa_en_pool100': res,
           'jaccard_pool_P_vs_H_media': float(np.mean(jacc)), 'route_modes': {i: plans[i][0] for i in allit},
           'n_facetas': {i: len(plans[i][1]) for i in allit}}
    (HERE / '02_fusion_sim.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    (HERE / '02_fusion_pools.json').write_text(json.dumps(lists))
    print(json.dumps({k: v for k, v in out.items() if k not in ('route_modes', 'n_facetas')}, ensure_ascii=False, indent=1))
    print('tiempo', round(time.time() - t0, 1))
