"""[M] Recall de la base en el pool REAL del arnés (ranks.npy de forense/, RRF sobre el corpus entero) y solape con el
pool simulado del producto (02_fusion_pools.json). Solo lectura."""
import json, pickle, random
import numpy as np
F = 'forense/'
R = np.load(F + 'ranks.npy', mmap_mode='r'); rix = {i: n for n, i in enumerate(json.load(open(F + 'ranks_items.json')))}
P = pickle.load(open(F + 'corpus.pkl', 'rb'))['P']; ids = list(P); pos = {p: i for i, p in enumerate(ids)}
rows = json.load(open(F + 'master.json')); g = json.load(open(F + 'gold58.json'))
E = {i: [[p['pid'] for p in gr['passages']] for gr in o['groups']] for i, o in g.items() if o['kind'] == 'norma' and o['stage'] >= 1}
ok = sorted(i for i, r in rows.items() if r['ATX-SONNET_ok'] and r['support'] == 'full' and r['support_passages'])
S = {i: [[p] for p in rows[i]['support_passages'] if p in pos] for i in sorted(random.Random(20261130).sample(ok, 60))}
def full(i, G, k=100):
    rk = R[rix[i], 4]; return all(any(rk[pos[p]] <= k for p in gr) for gr in G)
print('H real pool100: E', sum(full(i, G) for i, G in E.items()), '/', len(E), ' S', sum(full(i, G) for i, G in S.items()), '/', len(S))
pools = json.load(open('producto/02_fusion_pools.json'))
ov = [len(set(pools[i]['P']) & {ids[j] for j in np.where(R[rix[i], 4] <= 100)[0]}) / 100 for i in pools]
print('solape medio del pool P (producto) con el pool real H:', round(float(np.mean(ov)), 3), 'n =', len(ov))
