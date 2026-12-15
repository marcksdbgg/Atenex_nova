"""Cachés v2 estilo forense (sin tocar las originales): corpus-v2.pkl = corpus.pkl + pasajes nuevos (mismo esquema
{'P','titles','roles'}, part='corpus-ext'), emb-v2.npy (mismo orden que corpus-v2: filas de emb.npy + nuevas normalizadas),
bm25-v2.pkl (misma clase BM25 de forense/06_first_stage.py, guardada desde __main__ como la original).
Uso: python3 -I -B 07_caches.py"""
import json, math, pickle, re, hashlib
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
EXT = Path(__file__).resolve().parents[1]; AN = EXT.parent; FOR = AN / 'forense'
DATA = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/corpus-ext-2026-12')
class BM25:  # copia literal de forense/06_first_stage.py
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
def sha_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
if __name__ == '__main__':
    before = {f: sha_file(FOR / f) for f in ('corpus.pkl', 'bm25.pkl', 'emb.npy')}
    C = pickle.load(open(FOR / 'corpus.pkl', 'rb')); P = dict(C['P']); titles = dict(C['titles']); roles = dict(C['roles'])
    n0 = len(P)
    man = json.load(open(DATA / 'manifest.json')); new = json.load(open(DATA / 'passages.json'))
    for d in man['documents']: titles[d['document_id']] = d['title']; roles[d['document_id']] = d['source_role']
    for p in new:
        assert p['id'] not in P
        P[p['id']] = {'doc': p['document_id'], 'text': p['text'], 'part': 'corpus-ext', 'start': p['start'], 'end': p['end'], 'page': p['page_start']}
    pickle.dump({'P': P, 'titles': titles, 'roles': roles}, open(EXT / 'corpus-v2.pkl', 'wb'))
    E0 = np.load(FOR / 'emb.npy'); assert E0.shape[0] == n0
    vec = {}
    for f in sorted((DATA / 'embeddings').glob('documents-*.json')):
        x = json.load(open(f)); vec.update(zip(x['passage_ids'], x['vectors']))
    M = np.asarray([vec[p['id']] for p in new], dtype=np.float32)
    M /= np.clip(np.linalg.norm(M, axis=1, keepdims=True), 1e-12, None)
    E = np.vstack([E0, M]).astype(np.float32); assert E.shape[0] == len(P)
    np.save(EXT / 'emb-v2.npy', E)
    ids = list(P)
    bm = BM25([P[i]['text'] for i in ids]); pickle.dump(bm, open(EXT / 'bm25-v2.pkl', 'wb'))
    after = {f: sha_file(FOR / f) for f in ('corpus.pkl', 'bm25.pkl', 'emb.npy')}
    assert before == after
    info = {'passages_v1': n0, 'passages_new': len(new), 'passages_v2': len(P), 'documents_v2': len({v['doc'] for v in P.values()}),
            'emb_shape': list(E.shape), 'order': 'ids = list(corpus-v2.pkl["P"]); fila i de emb-v2.npy y documento i de bm25-v2 = ids[i]; las primeras 85.662 coinciden con corpus.pkl',
            'forense_caches_unchanged_sha256': after,
            'sha256': {f: sha_file(EXT / f) for f in ('corpus-v2.pkl', 'emb-v2.npy', 'bm25-v2.pkl')}}
    json.dump(info, open(EXT / 'work/caches_v2.json', 'w'), indent=1); print(json.dumps(info, indent=1))
