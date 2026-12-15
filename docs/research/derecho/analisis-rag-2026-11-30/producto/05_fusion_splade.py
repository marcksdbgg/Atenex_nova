"""[M] Igual que 02_fusion_sim.py pero con el canal disperso que el producto usa en ESTA estación: SPLADE
``prithivida/Splade_PP_en_v1`` (inglés) cargado por StableSparseEncoder desde la caché local de Hugging Face
(encode_documents con lotes de 16 y tope de 512 tokens; encode_query), en GPU si hay. Producto escalar = Qdrant
SparseVectorParams() sin modificador. Reutiliza las funciones de 02 (importadas) y su caché de facetas.
"""
import importlib.util
import json
import time
from pathlib import Path

import numpy as np
from scipy import sparse as sp

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('sim', HERE / '02_fusion_sim.py'); sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)
from atenex_nova.infrastructure.embeddings.bm25_encoder import StableSparseEncoder  # noqa: E402

t0 = time.time()
enc = StableSparseEncoder()
assert not enc.uses_fallback, 'SPLADE no disponible: el producto caería al hash'
cache = HERE / '05_splade_docs.npz'
if cache.exists():
    D = sp.load_npz(cache).tocsr()
else:
    texts = [sim.P[p]['text'] for p in sim.ids]
    rows, cols, vals = [], [], []
    for start in range(0, len(texts), 2048):
        for r, (ix, vs) in enumerate(enc.encode_documents(texts[start:start + 2048], batch_size=16), start):
            rows += [r] * len(ix); cols += ix; vals += vs
        print('docs', start, round(time.time() - t0, 1), flush=True)
    D = sp.csr_matrix((vals, (rows, cols)), shape=(len(texts), 30522)); sp.save_npz(cache, D)
print('splade docs listo', round(time.time() - t0, 1), flush=True)


def splade_scores(q):
    ix, vs = enc.encode_query(q)
    qv = np.zeros(30522); qv[ix] = vs
    s = D @ qv; s[s <= 0] = -1e18
    return s


E, S = sim.sets(); allit = sorted(set(E) | set(S))
router, mq = sim.QueryRoutingPolicy(), sim.MultiQueryRetrievalPolicy()
vec = json.loads((HERE / '02_facet_vectors.json').read_text()); vec.update(sim.qv)
M = sim.fs.emb().astype(np.float32); M384 = M[:, :384] / np.linalg.norm(M[:, :384], axis=1, keepdims=True)


def d384(t):
    v = np.asarray(vec[t], dtype=np.float32)[:384]; return v / (np.linalg.norm(v) or 1.0)


res = {'P_splade': {'E': 0, 'S': 0}, 'P_splade_sin_facetas': {'E': 0, 'S': 0}, 'RRF_splade_384': {'E': 0, 'S': 0}}
for i in allit:
    q, r = sim.items[i]['prompt'], sim.rw[i]['rewrite']
    mode = router.choose_mode(router.extract_features(q)).value
    var = [q, *[v.text for v in mq.build(original_text=q, retrieval_text='', route_mode=mode).variants[1:]], r]
    L = {t: (sim.topk(M384 @ d384(t)), sim.topk(splade_scores(t))) for t in var}
    pools = {'P_splade': sim.variant_rrf([sim.product_variant(t, *L[t]) for t in var]),
             'P_splade_sin_facetas': sim.variant_rrf([sim.product_variant(t, *L[t]) for t in (q, r)]),
             'RRF_splade_384': sim.plain_rrf([L[q][1], L[q][0], L[r][1], L[r][0]])}
    for c, pool in pools.items():
        if i in E: res[c]['E'] += sim.full(E[i], pool)
        if i in S: res[c]['S'] += sim.full(S[i], pool)
out = {'n_E': len(E), 'n_S': len(S), 'base_completa_en_pool100': res, 'segundos': round(time.time() - t0, 1)}
(HERE / '05_fusion_splade.json').write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
