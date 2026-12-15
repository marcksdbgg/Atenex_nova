"""Embeddings de los pasajes nuevos con Ollama local (embeddinggemma:bf16-stock, digest comprobado), prefijo de documento
'title: {document_id} | text: ', truncate False, lotes de 8, trozos de 400 (mismo formato que exams-benchmark-v1
runs/atenex/embeddings-new). Antes, control de equivalencia: re-embebe 24 pasajes existentes y compara con forense/emb.npy.
Uso: python3 -I -B 06_embed.py"""
import hashlib, json, pickle, sys, time, urllib.request
from pathlib import Path
import numpy as np
EXT = Path(__file__).resolve().parents[1]; AN = EXT.parent
DATA = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/corpus-ext-2026-12'); OUT = DATA / 'embeddings'
MODEL, DIGEST = 'embeddinggemma:bf16-stock', '2c98a358f2580d4e3fe9d55efa53fb10ac709f74aab356d699fd7bf4f1b1680e'
DP = 'title: {doc} | text: '
def post(path, body):
    req = urllib.request.Request('http://127.0.0.1:11434' + path, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=900) as r: return json.load(r)
def sha(b): return hashlib.sha256(b).hexdigest()
tags = json.load(urllib.request.urlopen('http://127.0.0.1:11434/api/tags'))
dg = next(m['digest'] for m in tags['models'] if m['name'] == MODEL); assert dg == DIGEST, dg
def embed(texts):
    v = []
    for b in range(0, len(texts), 8):
        v += post('/api/embed', {'model': MODEL, 'input': texts[b:b + 8], 'truncate': False, 'keep_alive': '5m'})['embeddings']
    return v
try:
    # control de equivalencia con la matriz existente
    C = pickle.load(open(AN / 'forense/corpus.pkl', 'rb')); ids = list(C['P']); E = np.load(AN / 'forense/emb.npy', mmap_mode='r')
    rng = np.random.default_rng(20261215); pick = sorted(rng.choice(len(ids), 24, replace=False).tolist())
    v = np.asarray(embed([DP.format(doc=C['P'][ids[i]]['doc']) + C['P'][ids[i]]['text'] for i in pick]), dtype=np.float64)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    cos = [float(v[k] @ np.asarray(E[i], dtype=np.float64)) for k, i in enumerate(pick)]
    chk = {'sample': 24, 'seed': 20261215, 'min_cos': min(cos), 'mean_cos': sum(cos) / len(cos)}
    print('control', chk, flush=True)
    json.dump(chk, open(EXT / 'work/embed_equivalence_check.json', 'w'), indent=1)
    assert chk['min_cos'] > 0.99, 'el método de embedding no reproduce emb.npy'
    del C, E
    ps = json.load(open(DATA / 'passages.json')); OUT.mkdir(exist_ok=True)
    for c in range(0, len(ps), 400):
        f = OUT / f'documents-{c // 400:04d}.json'; chunk = ps[c:c + 400]
        texts = [DP.format(doc=p['document_id']) + p['text'] for p in chunk]
        if f.exists() and json.load(open(f))['input_sha256'] == sha(json.dumps(texts).encode()): continue
        t0 = time.time(); vecs = embed(texts)
        json.dump({'input_sha256': sha(json.dumps(texts).encode()), 'model': MODEL, 'model_digest': DIGEST, 'passage_ids': [p['id'] for p in chunk],
                   'vectors': vecs, 'wall_seconds': time.time() - t0, 'truncate': False}, open(f, 'w'))
        print('chunk', c // 400, len(ps) // 400, round(time.time() - t0, 1), flush=True)
finally:
    post('/api/embed', {'model': MODEL, 'input': '', 'keep_alive': 0})
