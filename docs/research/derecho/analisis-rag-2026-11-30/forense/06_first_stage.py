"""Reproduce (solo lectura, CPU) la primera etapa: BM25 + denso de la pregunta y de la reescritura, RRF k=60, pool 100.
Guarda la matriz de embeddings (npy) y, por ítem, los rankings completos de las 4 listas y de la fusión (int32)."""
import json, pickle, hashlib, math, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
ROOT = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico'); B = ROOT/'experiments/exams-benchmark-v1'
S = Path(__file__).resolve().parent
load = lambda p: json.loads(Path(p).read_bytes()); sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
C = pickle.load(open(S/'corpus.pkl', 'rb')); P = C['P']; ids = list(P.keys()); pos = {p: i for i, p in enumerate(ids)}
N = len(ids)
def emb():
    f = S/'emb.npy'
    if f.exists(): return np.load(f)
    m = np.zeros((N, 768), dtype=np.float32); seen = 0
    for d in (ROOT/'experiments/natural-questions-v2/full-corpus/embeddings', ROOT/'experiments/aj08-closure-v1/embeddings', B/'runs/atenex/embeddings-new'):
        for fn in sorted(d.glob('documents-*.json')):
            x = load(fn)
            for pid, v in zip(x['passage_ids'], x['vectors']):
                if pid in pos: m[pos[pid]] = v; seen += 1
    assert seen == N, seen
    m /= np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-12, None)
    np.save(f, m); return m
class BM25:
    def __init__(self, texts):
        self.postings = defaultdict(list); self.lengths = []
        for index, text in enumerate(texts):
            counts = Counter(re.findall(r"\w+", text.lower())); self.lengths.append(sum(counts.values()))
            for term, fr in counts.items(): self.postings[term].append((index, fr))
        self.n = len(self.lengths); self.avg = sum(self.lengths)/max(1, self.n)
        self.len = np.array(self.lengths, dtype=np.float64)
        self.np_post = {}
    def scores(self, query):
        res = np.zeros(self.n)
        for term in sorted(set(re.findall(r"\w+", query.lower()))):
            if term not in self.postings: continue
            if term not in self.np_post:
                p = self.postings[term]; self.np_post[term] = (np.fromiter((a for a, _ in p), dtype=np.int64, count=len(p)), np.fromiter((b for _, b in p), dtype=np.float64, count=len(p)))
            idx, fr = self.np_post[term]
            idf = math.log(1 + (self.n - len(idx) + .5)/(len(idx) + .5))
            res[idx] += idf*fr*2.5/(fr + 1.5*(.25 + .75*self.len[idx]/self.avg))
        return res
def rank_order(s):  # (-score, index)
    return np.lexsort((np.arange(len(s)), -s))
def rrf(orders, k=60):
    fused = np.zeros(N)
    for o in orders:
        r = np.empty(N); r[o] = np.arange(1, N+1); fused += 1.0/(k + r)
    return np.lexsort((np.arange(N), -fused)), fused
if __name__ == '__main__':
    t = time.time(); M = emb().astype(np.float64); print('emb', M.shape, round(time.time()-t, 1), flush=True)
    bm = BM25([P[i]['text'] for i in ids]); print('bm25', round(time.time()-t, 1), flush=True)
    pickle.dump(bm, open(S/'bm25.pkl', 'wb'))
    items = load(B/'inputs/items-test.json')['items']; rw = load(B/'runs/atenex/cache/rewrites.json'); qv = load(B/'runs/atenex/cache/query-vectors.json')
    pools = load(B/'runs/atenex/cache/pools-test.json')
    out = {}; ok = 0
    R = np.zeros((len(items), 5, N), dtype=np.int32)  # rank (1-based) of every passage in each list: bm_q, de_q, bm_rw, de_rw, rrf
    for n, it in enumerate(items):
        q = it['prompt']; r = rw[it['item_id']]['rewrite']
        orders = []
        for text in (q, r):
            orders.append(rank_order(bm.scores(text)))
            v = np.asarray(qv[text], dtype=np.float64); v /= (np.linalg.norm(v) or 1.0)
            orders.append(rank_order(M @ v))
        fo, _ = rrf(orders)
        for k, o in enumerate(orders + [fo]):
            R[n, k, o] = np.arange(1, N+1)
        mine = {ids[i] for i in fo[:100]}
        ok += mine == set(pools[sha(q)])
        if n % 50 == 0: print(n, ok, round(time.time()-t, 1), flush=True)
    print('pools reproducidos exactamente:', ok, '/', len(items))
    np.save(S/'ranks.npy', R)
    json.dump([it['item_id'] for it in items], open(S/'ranks_items.json', 'w'))
