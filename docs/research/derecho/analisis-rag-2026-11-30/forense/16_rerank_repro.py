"""Reproducción exacta del reranker de producción en 5 ítems: mismo orden de lotes que run_atenex_exams.py
(pool en el orden de pools-test.json, lotes de 4, tope 1 024). Mide max|Δ| frente a rerank-scores.json, si el orden
del reranker es idéntico y si el paquete de 24k emulado cambia. Ejecutar con el mismo entorno que 14."""
import json, hashlib, importlib.util
from pathlib import Path
S = Path(__file__).resolve().parent
ROOT = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico')
def imp(n, f):
    spec = importlib.util.spec_from_file_location(n, f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
r14 = imp('r14', S/'14_rerank_ablation.py'); ab = r14.ab; load = ab.load; B = ab.B
pools = load(B/'runs/atenex/cache/pools-test.json'); prod = load(B/'runs/atenex/cache/rerank-scores.json')
sha = lambda x: hashlib.sha256(x.encode()).hexdigest()
rr = imp('rr', ROOT/'experiments/natural-questions-v2/code/rerank_v2.py'); scorer = rr.Scorer('BGE-FT')
abp = json.load(open(S/'ablation_pools.json'))
for i in sorted(abp)[:5]:
    q = ab.items[i]['prompt']; h = sha(q); ids = pools[h]
    s, _, over = scorer.score(q, [r14.text[p] for p in ids]); new = dict(zip(ids, s)); old = prod[h]
    o_old = sorted(ids, key=lambda p: (-old[p], ids.index(p))); o_new = sorted(ids, key=lambda p: (-new[p], ids.index(p)))
    p_old = r14.packs(i, r14.final_order(abp[i]['base'][:100], old))[0]; p_new = r14.packs(i, r14.final_order(abp[i]['base'][:100], new))[0]
    print(f'{i}: max|Δ|={max(abs(new[p]-old[p]) for p in ids):.4f} orden idéntico={o_old == o_new} paquete 24k idéntico (conjunto)={set(p_old) == set(p_new)} pares sobre el tope={over}')
