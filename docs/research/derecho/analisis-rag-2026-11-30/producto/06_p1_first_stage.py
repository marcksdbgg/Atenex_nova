"""[M] Primera etapa del PRODUCTO tras el paquete P1, medida offline con la metodología de 02/04/05 (sin Qdrant ni API).

Mismo montaje que ``02_fusion_sim.py``: corpus y troceado del arnés (85 662 ventanas de 1 200 caracteres), conjuntos
``E`` (38 errores con base localizada) y ``S`` (60 aciertos con soporte completo, semilla 20261130), reformulación
``legal-pe`` cacheada del arnés, y métrica «base completa dentro del pool de 100». Lo que cambia es el código del
producto, importado tal cual DESPUÉS de P1:

- router y facetas: ``QueryRoutingPolicy.choose_mode(route_default=…)`` y ``MultiQueryRetrievalPolicy.build(enabled=…,
  facet_weight=…)`` con el perfil de recuperación resuelto por ``resolve_retrieval_profile(Settings(...))``;
- canal léxico: ``LexicalBM25Encoder`` (``sparse_encoder=bm25``) para documentos y consulta; el IDF lo pone el índice,
  aquí con la fórmula de Qdrant ``ln(1 + (N - df + 0,5) / (df + 0,5))`` sobre los vectores del propio codificador
  (es lo que hace una colección creada con ``Modifier.IDF``);
- denso: los 768-d del arnés (``embedding_dimension_override=768``) o truncados a 384 y renormalizados;
- fusión: ``RetrievalOrchestrator._fuse_hits`` + ``_fuse_query_variant_hits`` del producto, ejecutados de verdad sobre
  ``SearchHit`` (instancia creada como en las pruebas unitarias, con ``Settings`` reales); la variante vectorizada
  con numpy solo se usa para las profundidades grandes y se comprueba que da el mismo pool que el orquestador.

Profundidad: el producto pide a cada canal ``retrieval_candidate_depth`` candidatos por variante (por defecto el
tamaño del pool, 100). El arnés fusionaba el corpus entero. Se mide 100, 200, 500, 1 000, 2 000 y el corpus entero.

Uso (desde la raíz del repo):
  export LD_LIBRARY_PATH=$PWD/backend/.venv-context-runtime/usr/lib PYTHONPATH=backend HF_HUB_OFFLINE=1
  backend/.venv-context/bin/python docs/research/derecho/analisis-rag-2026-11-30/producto/06_p1_first_stage.py
Solo lectura sobre el arnés y ``forense/``. Ollama local (``embeddinggemma:bf16-stock``) solo para embeber las facetas
nuevas del perfil genérico (caché propia ``06_facet_vectors.json``; no se toca la de 02).
"""
import importlib.util
import json
import pickle
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

import numpy as np
from scipy import sparse as sp

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('sim', HERE / '02_fusion_sim.py')
sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)

from atenex_nova.application.orchestrators.retrieval_orchestrator import (  # noqa: E402
    RetrievalOrchestrator as RO,
)
from atenex_nova.application.orchestrators.retrieval_orchestrator import SearchHit  # noqa: E402
from atenex_nova.application.policies.multi_query_retrieval_policy import (  # noqa: E402
    MultiQueryRetrievalPolicy,
    RetrievalQueryVariant,
)
from atenex_nova.application.policies.query_routing_policy import QueryRoutingPolicy  # noqa: E402
from atenex_nova.application.policies.retrieval_profiles import resolve_retrieval_profile  # noqa: E402
from atenex_nova.domain.entities.query import Query  # noqa: E402
from atenex_nova.infrastructure.embeddings.bm25_encoder import (  # noqa: E402
    select_sparse_encoder,
    tokenize_lexical,
)
from atenex_nova.shared.config.settings import Settings  # noqa: E402

P, ids, N, titles, items, rw, qv, F = sim.P, sim.ids, sim.N, sim.titles, sim.items, sim.rw, sim.qv, sim.F
VC = HERE / '06_facet_vectors.json'
POOL = 100
DEPTHS = (100, 200, 500, 1000, 2000)


def settings_for(profile, **overrides):
    """Settings reales del producto para la medición (sin .env; preset recomendado como en producción)."""
    return Settings(_env_file=None, pipeline_preset='recommended', evidence_profile=profile, **overrides)


def orchestrator(settings):
    o = RO.__new__(RO)
    o._settings = settings
    o._passage_reranker_factory = None
    o._passage_rerank_audit = None
    return o


class QdrantIdfSparse:
    """Colección dispersa con ``Modifier.IDF`` emulada: producto escalar consulta × idf × documento."""

    def __init__(self, encoder, texts):
        col_of, rows, cols, vals = {}, [], [], []
        for d, (ix, vs) in enumerate(encoder.encode_documents(texts)):
            for i, v in zip(ix, vs, strict=True):
                rows.append(d); cols.append(col_of.setdefault(i, len(col_of))); vals.append(v)
        self.col_of = col_of
        self.D = sp.csc_matrix((vals, (rows, cols)), shape=(len(texts), len(col_of)), dtype=np.float64)
        df = np.diff(self.D.indptr).astype(np.float64)
        self.idf = np.log(1.0 + (len(texts) - df + 0.5) / (df + 0.5))
        self.encoder = encoder

    def scores(self, q):
        s = np.zeros(self.D.shape[0])
        for i, w in zip(*self.encoder.encode_query(q), strict=True):
            c = self.col_of.get(i)
            if c is not None:
                a, b = self.D.indptr[c], self.D.indptr[c + 1]
                s[self.D.indices[a:b]] += w * self.idf[c] * self.D.data[a:b]
        s[s <= 0] = -1e18
        return s


def order_of(scores):
    o = np.lexsort((np.arange(len(scores)), -scores))
    return o[scores[o] > -1e9]


def embed_facets(texts):
    cache = json.loads(VC.read_text()) if VC.exists() else {}
    old = json.loads((HERE / '02_facet_vectors.json').read_text()) if (HERE / '02_facet_vectors.json').exists() else {}
    known = {**old, **cache, **qv}
    todo = [t for t in dict.fromkeys(texts) if t not in known]
    for t in todo:
        r = urllib.request.Request('http://127.0.0.1:11434/api/embed', data=json.dumps(
            {'model': sim.MODEL, 'input': [sim.QP + t], 'truncate': False, 'keep_alive': '5m'}).encode(),
            headers={'Content-Type': 'application/json'})
        cache[t] = json.load(urllib.request.urlopen(r, timeout=300))['embeddings'][0]
    if todo:
        VC.write_text(json.dumps(cache))
    return {**old, **cache, **qv}


def hit(d, rank, query_text='', heuristic=False):
    pid = ids[d]
    snippet = ''
    if heuristic:  # la fusión heurística puntúa título + extracto centrado en la consulta (como 02)
        snippet = RO._best_chunk_excerpt(RO._clean_chunk_content(P[pid]['text']), query_text)
    return SearchHit(id=pid, source_type='chunk', source_id=pid, document_id=P[pid]['doc'],
                     title=titles.get(P[pid]['doc'], '') if heuristic else '', snippet=snippet, score=0.0, rank=rank,
                     metadata={})


def product_pool(orch, variants, lists, mode, depth):
    """Pool del producto: ``_fuse_hits`` por variante y ``_fuse_query_variant_hits`` entre variantes (código real)."""
    profile = orch._retrieval_profile()
    heuristic = profile.fusion != 'rrf'
    q = Query(id='q', collection_id='c', text=variants[0].text, normalized_text=variants[0].text.lower(),
              language='es', intent='factual', route_mode=mode, retrieval_text='')
    results = []
    for v in variants:
        dense = [hit(int(d), r, v.text, heuristic) for r, d in enumerate(lists[(v.text, 'dense')][:depth], 1)]
        sparse = [hit(int(d), r, v.text, heuristic) for r, d in enumerate(lists[(v.text, 'sparse')][:depth], 1)]
        fused = orch._fuse_hits(q, dense, sparse, mode, limit=max(POOL, orch._chunk_candidate_limit(20)),
                                query_text=v.text)
        results.append((v, fused, 0.0))
    return [h.source_id for h in orch._fuse_query_variant_hits(results, limit=POOL)]


def numpy_rrf_pool(variants, lists, depth, k=60):
    """RRF plano sobre las listas (variante, canal) cortadas a ``depth``; debe coincidir con ``product_pool`` (rrf)."""
    s = np.zeros(N)
    first = np.full(N, np.inf)
    n = 0
    for v in variants:
        for ch in ('dense', 'sparse'):
            lst = lists[(v.text, ch)][:depth]
            s[lst] += v.weight / (k + np.arange(1, len(lst) + 1))
            first[lst] = np.minimum(first[lst], n + np.arange(len(lst)))
            n += len(lst)
    o = np.lexsort((first, -s))
    return [ids[int(d)] for d in o[:POOL] if s[d] > 0]


def full(groups, pool):
    pool = set(pool)
    return all(any(p in pool for p in g) for g in groups)


if __name__ == '__main__':
    t0 = time.time()
    E, S = sim.sets()
    allit = sorted(set(E) | set(S))
    texts = [P[p]['text'] for p in ids]
    M = sim.fs.emb().astype(np.float32)
    M384 = M[:, :384] / np.linalg.norm(M[:, :384], axis=1, keepdims=True)
    router, mq = QueryRoutingPolicy(), MultiQueryRetrievalPolicy()

    # --- configuraciones del producto (Settings reales) ---
    base = {'sparse_encoder': 'bm25', 'embedding_dimension_override': 768}
    cfg_legal = settings_for('legal-pe', **base)
    cfg_legal_384 = settings_for('legal-pe', sparse_encoder='bm25')
    cfg_generic = settings_for('generic-es')
    prof_legal = resolve_retrieval_profile(cfg_legal)
    prof_generic = resolve_retrieval_profile(cfg_generic)
    print('perfil legal-pe:', prof_legal.audit_dict(), flush=True)
    print('perfil generic-es:', prof_generic.audit_dict(), flush=True)

    enc = select_sparse_encoder(cfg_legal)
    lens = np.array([len(tokenize_lexical(t)) for t in texts])
    print('BM25 del producto:', enc, '| longitud media real (tokens BM25):', round(float(lens.mean()), 1), flush=True)
    bm_prod = QdrantIdfSparse(enc, texts)
    enc_true = select_sparse_encoder(settings_for('legal-pe', sparse_encoder='bm25',
                                                  sparse_bm25_avg_doc_tokens=float(lens.mean())))
    bm_true = QdrantIdfSparse(enc_true, texts)
    hs = sim.HashSparse(texts)
    bm_h = pickle.load(open(F / 'bm25.pkl', 'rb'))  # BM25 del arnés (referencia H)
    print('índices listos', round(time.time() - t0, 1), 's', flush=True)

    # --- planes de consulta ---
    plans, modes = {}, {'legal-pe': Counter(), 'generic-es': Counter()}
    for i in allit:
        q, r = items[i]['prompt'], rw[i]['rewrite']
        f = router.extract_features(q)
        out = {}
        for name, prof in (('legal-pe', prof_legal), ('generic-es', prof_generic)):
            mode = router.choose_mode(f, route_default=prof.route_default).value
            modes[name][mode] += 1
            plan = mq.build(original_text=q, retrieval_text='', route_mode=mode, enabled=prof.facets_enabled,
                            facet_weight=prof.facet_weight)
            variants = [*plan.variants, RetrievalQueryVariant(index=len(plan.variants), kind='generative_rewrite',
                                                              text=r, audit_text=r[:240])]
            out[name] = (mode, variants)
        plans[i] = out
    print('rutas (98 ítems):', {k: dict(v) for k, v in modes.items()}, flush=True)
    vec = embed_facets([v.text for i in allit for v in plans[i]['generic-es'][1]])

    def dvec(t, dim):
        v = np.asarray(vec[t], dtype=np.float32)[:dim]
        return v / (np.linalg.norm(v) or 1.0)

    R = np.load(F / 'ranks.npy', mmap_mode='r')
    rix = {i: n for n, i in enumerate(json.load(open(F / 'ranks_items.json')))}

    conds = ['H_truncado_100 (arnés, referencia)']
    conds += [f'legal-pe bm25+768 rrf depth={d}' for d in DEPTHS] + ['legal-pe bm25+768 rrf corpus entero']
    conds += ['legal-pe bm25(avgdl real)+768 rrf depth=100', 'legal-pe bm25+384 rrf depth=100',
              'legal-pe bm25+384 rrf depth=1000', 'legal-pe hash+768 rrf depth=100',
              'legal-pe bm25+768 rrf depth=100 SIN reformulación',
              'generic-es tras P1 (hash+384, heurística, facetas 0,3)',
              'generic-es tras P1 con bm25+768 (heurística, facetas 0,3)']
    res = {c: {'E': 0, 'S': 0} for c in conds}
    overlap = {c: [] for c in conds}
    missing = {c: [] for c in conds}
    checked = mismatched = 0
    orch_legal, orch_legal_384, orch_generic = orchestrator(cfg_legal), orchestrator(cfg_legal_384), orchestrator(cfg_generic)
    pools_out = {}
    for n, i in enumerate(allit):
        q, r = items[i]['prompt'], rw[i]['rewrite']
        mode_l, var_l = plans[i]['legal-pe']
        mode_g, var_g = plans[i]['generic-es']
        L = {}
        for t in {v.text for v in (*var_l, *var_g)}:
            L[(t, 'd768')] = order_of(M @ dvec(t, 768)); L[(t, 'd384')] = order_of(M384 @ dvec(t, 384))
            L[(t, 'bm')] = order_of(bm_prod.scores(t)); L[(t, 'bmtrue')] = order_of(bm_true.scores(t))
            L[(t, 'hash')] = order_of(hs.scores(t))
        pick = lambda dk, sk, var: {(v.text, ch): L[(v.text, key)] for v in var for ch, key in (('dense', dk), ('sparse', sk))}
        l768, l384 = pick('d768', 'bm', var_l), pick('d384', 'bm', var_l)
        pools = {conds[0]: [ids[d] for d in sim.plain_rrf([sim.topk(bm_h.scores(q)), L[(q, 'd768')][:100].tolist(),
                                                          sim.topk(bm_h.scores(r)), L[(r, 'd768')][:100].tolist()])]}
        for d in DEPTHS:
            c = f'legal-pe bm25+768 rrf depth={d}'
            if d <= 1000:
                pools[c] = product_pool(orch_legal, var_l, l768, mode_l, d)
                ref = numpy_rrf_pool(var_l, l768, d)
                checked += 1; mismatched += set(ref) != set(pools[c])
            else:
                pools[c] = numpy_rrf_pool(var_l, l768, d)
        pools['legal-pe bm25+768 rrf corpus entero'] = numpy_rrf_pool(var_l, l768, N)
        pools['legal-pe bm25(avgdl real)+768 rrf depth=100'] = product_pool(orch_legal, var_l, pick('d768', 'bmtrue', var_l), mode_l, 100)
        pools['legal-pe bm25+384 rrf depth=100'] = product_pool(orch_legal_384, var_l, l384, mode_l, 100)
        pools['legal-pe bm25+384 rrf depth=1000'] = product_pool(orch_legal_384, var_l, l384, mode_l, 1000)
        pools['legal-pe hash+768 rrf depth=100'] = product_pool(orch_legal, var_l, pick('d768', 'hash', var_l), mode_l, 100)
        pools['legal-pe bm25+768 rrf depth=100 SIN reformulación'] = product_pool(orch_legal, var_l[:1], l768, mode_l, 100)
        pools['generic-es tras P1 (hash+384, heurística, facetas 0,3)'] = product_pool(orch_generic, var_g, pick('d384', 'hash', var_g), mode_g, 100)
        pools['generic-es tras P1 con bm25+768 (heurística, facetas 0,3)'] = product_pool(orch_generic, var_g, pick('d768', 'bm', var_g), mode_g, 100)
        hreal = {ids[j] for j in np.where(R[rix[i], 4] <= 100)[0]}
        for c, pool in pools.items():
            if i in E:
                ok = full(E[i], pool); res[c]['E'] += ok
            if i in S:
                ok = full(S[i], pool); res[c]['S'] += ok
                if not ok:
                    missing[c].append(i)
            overlap[c].append(len(set(pool) & hreal) / 100)
        pools_out[i] = {c: pools[c] for c in ('legal-pe bm25+768 rrf depth=100', 'legal-pe bm25+768 rrf depth=1000')}
        if n % 20 == 0:
            print(n, round(time.time() - t0, 1), flush=True)

    out = {'n_E': len(E), 'n_S': len(S), 'pool': POOL,
           'antes_de_P1_auditoria': {'producto (hash)': {'E': 22, 'S': 29}, 'producto (SPLADE-en)': {'E': 21, 'S': 29},
                                     'H real (arnés, corpus entero)': {'E': 27, 'S': 60}},
           'base_completa_en_pool100': res,
           'solape_medio_con_pool_real_del_arnes': {c: round(float(np.mean(v)), 3) for c, v in overlap.items()},
           'S_sin_base_completa': {c: v for c, v in missing.items() if c.startswith('legal-pe bm25+768 rrf')},
           'rutas': {k: dict(v) for k, v in modes.items()},
           'facetas_generic': dict(Counter(len(plans[i]['generic-es'][1]) - 2 for i in allit)),
           'control_orquestador_vs_numpy': {'pools_comparados': checked, 'distintos': int(mismatched)},
           'bm25_longitud_media_real': round(float(lens.mean()), 1), 'bm25_avg_doc_tokens_config': enc.avg_doc_tokens,
           'segundos': round(time.time() - t0, 1)}
    (HERE / '06_p1_first_stage.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    (HERE / '06_p1_pools.json').write_text(json.dumps(pools_out))
    print(json.dumps(out, ensure_ascii=False, indent=1))
