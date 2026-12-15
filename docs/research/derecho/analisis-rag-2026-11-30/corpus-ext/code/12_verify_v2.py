"""Verificación de las cachés v2: prefijo idéntico a corpus.pkl/emb.npy, BM25 cargable (clase en __main__) y prueba de humo
de recuperación (3 consultas genéricas, no tomadas del benchmark). Uso: python3 -I -B 12_verify_v2.py"""
import pickle, sys, numpy as np, json, urllib.request, math, re
from collections import Counter, defaultdict
sys.path.insert(0, '/mnt/ssd/Atenex/Atenex_nova/docs/research/derecho/analisis-rag-2026-11-30/corpus-ext/code')
import importlib.util
spec = importlib.util.spec_from_file_location('c7', '/mnt/ssd/Atenex/Atenex_nova/docs/research/derecho/analisis-rag-2026-11-30/corpus-ext/code/07_caches.py'); c7 = importlib.util.module_from_spec(spec); spec.loader.exec_module(c7)
BM25 = c7.BM25  # el pickle referencia __main__.BM25, como forense/bm25.pkl
E = '/mnt/ssd/Atenex/Atenex_nova/docs/research/derecho/analisis-rag-2026-11-30/corpus-ext/'
F = '/mnt/ssd/Atenex/Atenex_nova/docs/research/derecho/analisis-rag-2026-11-30/forense/'
C = pickle.load(open(E + 'corpus-v2.pkl', 'rb')); ids = list(C['P'])
C1 = pickle.load(open(F + 'corpus.pkl', 'rb')); assert ids[:len(C1['P'])] == list(C1['P'])
M = np.load(E + 'emb-v2.npy', mmap_mode='r'); M1 = np.load(F + 'emb.npy', mmap_mode='r')
assert np.array_equal(M[:M1.shape[0]], M1); print('emb prefijo idéntico', M.shape, 'normas min/max', float(np.linalg.norm(M[-5:], axis=1).min()))
bm = pickle.load(open(E + 'bm25-v2.pkl', 'rb')); assert bm.n == len(ids)
def post(b):
    r = urllib.request.Request('http://127.0.0.1:11434/api/embed', data=json.dumps(b).encode(), headers={'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(r))
out = {}
for q in ['Acuerdo Plenario 7-2023 XII Pleno Supremo Penal', 'Ley que modifica el Código Procesal Penal Decreto Legislativo 1605', 'pleno jurisdiccional nacional de familia conclusiones plenarias']:
    s = bm.scores(q); top = np.argsort(-s)[:5]
    v = np.asarray(post({'model': 'embeddinggemma:bf16-stock', 'input': ['task: search result | query: ' + q], 'truncate': False})['embeddings'][0]); v /= np.linalg.norm(v)
    d = np.argsort(-(M @ v))[:5]
    out[q] = {'bm25': [C['P'][ids[i]]['doc'] for i in top], 'dense': [C['P'][ids[i]]['doc'] for i in d]}
    print(q, '\n  bm25', out[q]['bm25'], '\n  dense', out[q]['dense'])
post({'model': 'embeddinggemma:bf16-stock', 'input': '', 'keep_alive': 0})
json.dump(out, open(E + 'work/verify_v2_smoke.json', 'w'), ensure_ascii=False, indent=1)
