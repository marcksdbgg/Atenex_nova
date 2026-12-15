"""Ablaciones offline de la PRIMERA ETAPA (sin API; CPU + embeddinggemma local en Ollama para consultas nuevas).

Conjuntos (fijados antes de mirar resultados):
  E = errores de ATX con base localizada en el corpus (gold58.json, kind='norma', etapa >= 1): base = grupos requeridos.
  S = 60 aciertos de ATX con soporte 'full' del juez, muestra aleatoria (semilla 20261130): base = pasajes del juez.
      Sesgo: el juez solo vio el paquete de 24k, así que en S el sistema base acierta el 100 % del paquete por
      construcción; S sirve para ver si una variante PIERDE lo que ya se recuperaba, no para medir ganancias.
Variantes (RRF k=60, pesos iguales, desempate por índice de corpus, como evidence_ranking.rrf):
  base    : bm25(q) + dense(q) + bm25(rw) + dense(rw)             (reproduce el pool real)
  noRW    : bm25(q) + dense(q)                                     (sin reformulación)
  soloRW  : bm25(rw) + dense(rw)
  limpia  : bm25(c) + dense(c) + bm25(rw) + dense(rw)              (c = contexto+enunciado+opciones, sin plantilla)
  porOpc  : base + bm25(e+o_k) + dense(e+o_k) por cada opción k    (e = contexto+enunciado)
  limpia+porOpc
  porOpc1       : base + UNA lista = RRF de las listas por opción (peso 1 en total, no 2 por opción)
  soloRW+porOpc1
Salida: ablation_pools.json (top-300 de cada variante por ítem, para 14_rerank_ablation.py) y recall@100/200/300."""
import json, pickle, hashlib, importlib.util, random, sys, time, urllib.request
from pathlib import Path
import numpy as np
S = Path(__file__).resolve().parent
def imp(n, f):
    spec = importlib.util.spec_from_file_location(n, S/f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
m = imp('m', '01_master.py'); fs = imp('fs', '06_first_stage.py')
sys.modules['__main__'].BM25 = fs.BM25
B, rows, load, qraw = m.B, m.rows, m.load, m.qraw
P, ids, pos, N = fs.P, fs.ids, fs.pos, fs.N
items = {i['item_id']: i for i in m.items}
rw = load(B/'runs/atenex/cache/rewrites.json'); qv = load(B/'runs/atenex/cache/query-vectors.json')
R = np.load(S/'ranks.npy', mmap_mode='r'); rix = {i: n for n, i in enumerate(json.load(open(S/'ranks_items.json')))}
QP, MODEL = 'task: search result | query: ', 'embeddinggemma:bf16-stock'
VC = S/'query-vectors-ablation.json'

def sets():
    g = json.load(open(S/'gold58.json'))
    E = {i: [[p['pid'] for p in gr['passages']] for gr in o['groups']] for i, o in g.items() if o['kind'] == 'norma' and o['stage'] >= 1}
    ok = sorted(i for i, r in rows.items() if r['ATX-SONNET_ok'] and r['support'] == 'full' and r['support_passages'])
    Ssel = sorted(random.Random(20261130).sample(ok, 60))
    Sg = {i: [[p] for p in rows[i]['support_passages'] if p in pos] for i in Ssel}
    return E, Sg

def clean_text(i):
    q = qraw[i]; e = ((q.get('context') or '') + '\n' + q['stem']).strip()
    return e, e + '\n' + '\n'.join(f'{k}) {v}' for k, v in q['options'].items()), {k: e + '\n' + v for k, v in q['options'].items()}

def embed(texts):
    cache = json.load(open(VC)) if VC.exists() else {}
    todo = [t for t in dict.fromkeys(texts) if t not in cache]
    for t in todo:
        r = urllib.request.Request('http://localhost:11434/api/embed', data=json.dumps({'model': MODEL, 'input': [QP + t], 'truncate': False, 'keep_alive': '10m'}).encode(), headers={'Content-Type': 'application/json'})
        cache[t] = json.load(urllib.request.urlopen(r, timeout=300))['embeddings'][0]
    if todo: json.dump(cache, open(VC, 'w'))
    return cache

def order_from_ranks(rk):  # rk: rank 1-based por pasaje -> orden
    o = np.empty(N, dtype=np.int64); o[np.asarray(rk) - 1] = np.arange(N); return o

def rrf(orders, k=60):
    fused = np.zeros(N)
    for o in orders:
        r = np.empty(N); r[o] = np.arange(1, N + 1); fused += 1.0 / (k + r)
    return np.lexsort((np.arange(N), -fused))

def recall(order_ids, groups, k):
    top = set(order_ids[:k]); sat = [any(p in top for p in g) for g in groups]
    return all(sat), sum(sat), len(sat)

if __name__ == '__main__':
    t0 = time.time()
    E, Sg = sets(); allit = sorted(set(E) | set(Sg)); print('E', len(E), 'S', len(Sg), flush=True)
    # comprobación de reproducibilidad del embedding local (3 consultas cacheadas)
    chk = [items[i]['prompt'] for i in allit[:2]] + [rw[allit[2]]['rewrite']]
    got = embed(chk)
    for t in chk: print('  embedding local == caché:', float(np.abs(np.array(got[t]) - np.array(qv[t])).max()) == 0.0)
    texts = []
    for i in allit:
        e, c, opts = clean_text(i); texts += [c] + list(opts.values())
    vec = embed(texts); print('embeddings', len(vec), round(time.time() - t0, 1), flush=True)
    M = fs.emb().astype(np.float32); bm = pickle.load(open(S/'bm25.pkl', 'rb'))
    def dense_order(t):
        v = np.asarray(vec[t] if t in vec else qv[t], dtype=np.float32); v /= (np.linalg.norm(v) or 1.0)
        return fs.rank_order((M @ v).astype(np.float64))
    bm_order = lambda t: fs.rank_order(bm.scores(t))
    out, res = {}, {}
    for n_, i in enumerate(allit):
        n = rix[i]; base4 = [order_from_ranks(R[n, k]) for k in range(4)]
        e, c, opts = clean_text(i)
        clean2 = [bm_order(c), dense_order(c)]
        optl = [f(t) for t in opts.values() for f in (bm_order, dense_order)]
        V = {'base': base4, 'noRW': base4[:2], 'soloRW': base4[2:], 'limpia': clean2 + base4[2:],
             'porOpc': base4 + optl, 'limpia+porOpc': clean2 + base4[2:] + optl,
             'porOpc1': base4 + [rrf(optl)], 'soloRW+porOpc1': base4[2:] + [rrf(optl)]}
        out[i] = {}
        for name, lists in V.items():
            fo = rrf(lists)[:300]; out[i][name] = [ids[x] for x in fo]
        if n_ % 20 == 0: print(n_, round(time.time() - t0, 1), flush=True)
    # control: la variante base reproduce el pool real (pools-test.json) y el orden RRF de ranks.npy
    pools = load(B/'runs/atenex/cache/pools-test.json'); sha = lambda x: hashlib.sha256(x.encode()).hexdigest()
    print('control base == pool real:', sum(set(out[i]['base'][:100]) == set(pools[sha(items[i]['prompt'])]) for i in allit), '/', len(allit))
    json.dump(out, open(S/'ablation_pools.json', 'w'))
    for setname, G in (('E', E), ('S', Sg)):
        print(f'\n== conjunto {setname} (n={len(G)}): ítems con TODA la base en el top-k (pasajes-grupo cubiertos)')
        for name in ('base', 'noRW', 'soloRW', 'limpia', 'porOpc', 'limpia+porOpc', 'porOpc1', 'soloRW+porOpc1'):
            line = []
            for k in (100, 200, 300):
                r = [recall(out[i][name], G[i], k) for i in G]
                line.append(f'@{k}: {sum(x[0] for x in r)}/{len(r)} ítems, {sum(x[1] for x in r)}/{sum(x[2] for x in r)} grupos')
            print(f'  {name:14s} ' + ' | '.join(line))
