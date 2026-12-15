"""Recuperación offline del conjunto reservado sobre el corpus ampliado (sin API; GPU local).

Por ítem: BM25 y denso (embeddinggemma 768-d, Ollama local) sobre la pregunta tecleada y su reformulación (4 listas),
RRF k=60, pool de 100 (política Q5 del arnés), reordenado con BGE-FT (rerank_v2.Scorer, mismo checkpoint del
benchmark) frente a la pregunta tecleada. Salida: cache/retrieval.json {item_id: [[pid, score], ...]} (orden final).

Ejecutar con el intérprete que tiene torch y transformers:
  LD_LIBRARY_PATH=... backend/.venv-context/bin/python retrieve.py --corpus DIR_CON_corpus-v2.pkl ...
"""
import argparse, importlib.util, json, math, pickle, re, sys, time, urllib.request
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico')
H = ROOT / 'experiments/exams-holdout-v1'
QP = 'task: search result | query: '


class BM25:  # misma clase que forense/06_first_stage.py (el pickle la busca en __main__)
    def __init__(self, texts):
        self.postings = defaultdict(list); self.lengths = []
        for index, text in enumerate(texts):
            counts = Counter(re.findall(r"\w+", text.lower())); self.lengths.append(sum(counts.values()))
            for term, fr in counts.items(): self.postings[term].append((index, fr))
        self.n = len(self.lengths); self.avg = sum(self.lengths) / max(1, self.n)
        self.len = np.array(self.lengths, dtype=np.float64); self.np_post = {}

    def scores(self, query):
        res = np.zeros(self.n)
        for term in sorted(set(re.findall(r"\w+", query.lower()))):
            if term not in self.postings: continue
            if term not in self.np_post:
                p = self.postings[term]
                self.np_post[term] = (np.fromiter((a for a, _ in p), dtype=np.int64, count=len(p)),
                                      np.fromiter((b for _, b in p), dtype=np.float64, count=len(p)))
            idx, fr = self.np_post[term]
            idf = math.log(1 + (self.n - len(idx) + .5) / (len(idx) + .5))
            res[idx] += idf * fr * 2.5 / (fr + 1.5 * (.25 + .75 * self.len[idx] / self.avg))
        return res


def load(p):
    return json.loads(Path(p).read_bytes())


def embed(texts):
    req = urllib.request.Request('http://localhost:11434/api/embed', method='POST', headers={'content-type': 'application/json'},
                                 data=json.dumps({'model': 'embeddinggemma:bf16-stock', 'input': [QP + t for t in texts],
                                                  'truncate': True}).encode())
    v = np.array(json.loads(urllib.request.urlopen(req, timeout=300).read())['embeddings'], dtype=np.float32)
    return v / np.clip(np.linalg.norm(v, axis=1, keepdims=True), 1e-12, None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--corpus', required=True, help='corpus-v2.pkl'); ap.add_argument('--bm25', required=True)
    ap.add_argument('--emb', required=True); ap.add_argument('--limit', type=int)
    a = ap.parse_args()
    x = load(H / 'inputs/items-holdout.json'); its = sorted(x['items'] if isinstance(x, dict) else x, key=lambda i: i['item_id'])
    rw = load(HERE / 'cache/rewrites.json')
    C = pickle.load(open(a.corpus, 'rb')); P = C['P']; ids = list(P); N = len(ids)
    bm = pickle.load(open(a.bm25, 'rb'))
    if not hasattr(bm, 'np_post'): bm.np_post = {}
    E = np.load(a.emb, mmap_mode='r'); assert E.shape[0] == N, (E.shape, N)
    spec = importlib.util.spec_from_file_location('rerank_v2', ROOT / 'experiments/natural-questions-v2/code/rerank_v2.py')
    mod = importlib.util.module_from_spec(spec); sys.path.insert(0, str(ROOT / 'experiments/natural-questions-v2/code'))
    spec.loader.exec_module(mod); scorer = mod.Scorer('BGE-FT')
    out_p = HERE / 'cache/retrieval.json'; done = load(out_p) if out_p.exists() else {}
    meta = {'corpus': str(a.corpus), 'passages': N, 'reranker': 'BGE-FT', 'checkpoint_freeze_sha256': scorer.freeze, 'policy': 'Q5 RRF k=60 pool 100'}
    t0 = time.time(); todo = [i for i in its if i['item_id'] not in done][:a.limit]
    for n, it in enumerate(todo, 1):
        q = it['prompt']; r = (rw.get(it['item_id']) or {}).get('rewrite') or ''
        qs = [q] + ([r] if r else []); V = embed(qs); fused = np.zeros(N)
        for k, text in enumerate(qs):
            for s in (bm.scores(text), np.asarray(E @ V[k], dtype=np.float64)):
                order = np.lexsort((np.arange(N), -s)); rk = np.empty(N); rk[order] = np.arange(1, N + 1); fused += 1.0 / (60 + rk)
        pool = [ids[j] for j in np.lexsort((np.arange(N), -fused))[:100]]
        sc, _, _ = scorer.score(q, [P[p]['text'] for p in pool])
        done[it['item_id']] = sorted(([p, float(s)] for p, s in zip(pool, sc)), key=lambda t: -t[1])
        if n % 25 == 0 or n == len(todo):
            out_p.parent.mkdir(parents=True, exist_ok=True); out_p.write_text(json.dumps(done))
            (HERE / 'cache/retrieval-meta.json').write_text(json.dumps({**meta, 'over_cap_truncated': scorer.over_cap}, indent=1))
            print(f'{n}/{len(todo)} {(time.time() - t0) / n:.2f} s/ítem', flush=True)


if __name__ == '__main__':
    main()
