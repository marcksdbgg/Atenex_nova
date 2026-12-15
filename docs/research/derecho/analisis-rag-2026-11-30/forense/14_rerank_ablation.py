"""Ablaciones offline del RERANKER y del TECHO (sin API; GPU local). Ejecutar con un entorno que tenga torch:
   uv run --offline --no-project --python 3.12 --with torch --with transformers --with numpy python 14_rerank_ablation.py

- Reranker BGE-FT cargado exactamente como run_atenex_exams.py (rerank_v2.Scorer('BGE-FT'), consulta = el prompt
  tecleado). Se comprueba primero que reproduce las puntuaciones cacheadas en 3 ítems.
- Orden final emulado con el código de producto (evidence_ranking.order_by_scores + post_process: casi duplicados
  0,9 y prior por rol) y se comprueba que reproduce ordered_top100 de jobs-test-cap24k.json.
- Paquete@24k emulado = primeros N pasajes del orden final, con N = tamaño real del paquete de 24k de ese ítem
  (los pasajes miden <= 1 200 caracteres; aproximación, el empaquetador real cuenta tokens). Paquete@46k = primeros
  N_full (tamaño real del paquete sin techo, ~100).
Condiciones: prod (pool 100 + rerank), rrf (pool 100, sin rerank), rrf+rr (fusión RRF del orden RRF y el del
reranker), pool200/pool300 + rerank, rerank con consulta limpia o con la reformulación, y las variantes de primera
etapa de 13/15 seguidas del reranker de producción. Salida: 14_rerank_ablation.log y rerank_ablation.json."""
import json, hashlib, importlib.util, sys, time
from pathlib import Path
S = Path(__file__).resolve().parent
ROOT = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico')
def imp(n, f):
    spec = importlib.util.spec_from_file_location(n, f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
ab = imp('ab', S/'13_ablation_first_stage.py')
er = imp('er', Path('/mnt/ssd/Atenex/Atenex_nova/backend/atenex_nova/domain/services/evidence_ranking.py'))
DEMOTED = frozenset({"guía o manual oficial", "flujograma oficial", "documento de consulta", "documento oficial"})  # legal_pe.DEMOTED_ROLES
import pickle
C = pickle.load(open(S/'corpus.pkl', 'rb')); P, roles = C['P'], C['roles']
text = {p: v['text'] for p, v in P.items()}; role_of = lambda p: roles.get(P[p]['doc'], '')
B, load = ab.B, ab.load
cap = {j['item_id']: j for j in load(B/'runs/atenex/jobs-test-cap24k.json')['jobs']}
full = {j['item_id']: j for j in load(B/'runs/atenex/jobs-test.json')['jobs']}
sha = lambda x: hashlib.sha256(x.encode()).hexdigest()
CACHE = S/'rerank-ablation-scores.json'

def final_order(cands, sc):
    return er.post_process(er.RetrievalPolicy.Q5, er.order_by_scores(cands, [sc[p] for p in cands]), text, role_of, DEMOTED)

def packs(i, ordered):
    return ordered[:len(cap[i]['packed_passage_ids'])], ordered[:len(full[i]['packed_passage_ids'])]

def rec(G, sel):
    sel = set(sel); sat = [any(p in sel for p in g) for g in G]; return int(all(sat)), sum(sat), len(sat)

if __name__ == '__main__':
    t0 = time.time()
    E, Sg = ab.sets(); allit = sorted(set(E) | set(Sg)); pools = json.load(open(S/'ablation_pools.json'))
    prod = load(B/'runs/atenex/cache/rerank-scores.json')
    store = json.load(open(CACHE)) if CACHE.exists() else {}
    for i in allit:  # siembra con las puntuaciones de producción
        h = sha(ab.items[i]['prompt']); store.setdefault(h, {}).update(prod[h])
    # (0) emulación del orden final con las puntuaciones cacheadas
    ok = sum(final_order(pools[i]['base'][:100], prod[sha(ab.items[i]['prompt'])]) == cap[i]['ordered_top100'] for i in allit)
    print('emulación post_process(order_by_scores(pool RRF)) == ordered_top100:', ok, '/', len(allit), flush=True)
    rr = imp('rr', ROOT/'experiments/natural-questions-v2/code/rerank_v2.py')
    scorer = rr.Scorer('BGE-FT'); print('BGE-FT cargado', round(time.time() - t0, 1), 'freeze', scorer.freeze[:12], flush=True)
    def score(q, cands, check=False):
        h = sha(q); d = store.setdefault(h, {}); todo = [p for p in cands if p not in d or check]
        if todo:
            s, _, _ = scorer.score(q, [text[p] for p in todo])
            if check: return dict(zip(todo, s))
            d.update(zip(todo, s))
        return d
    for i in allit[:3]:  # (1) reproducción del reranker
        q = ab.items[i]['prompt']; new = score(q, pools[i]['base'][:100], check=True); old = prod[sha(q)]
        same = sorted(old, key=lambda p: (-old[p], p)) == sorted(new, key=lambda p: (-new[p], p))
        print(f'  reproducción {i}: max|Δ|={max(abs(new[p]-old[p]) for p in old):.4f} orden idéntico={same}', flush=True)
    res = {}
    for n_, i in enumerate(allit):
        q = ab.items[i]['prompt']; e, c, _ = ab.clean_text(i); rwq = ab.rw[i]['rewrite']; base = pools[i]['base']
        out = {}
        sc = score(q, base[:300]);
        out['prod'] = final_order(base[:100], sc)
        out['rrf'] = er.post_process(er.RetrievalPolicy.Q5, base[:100], text, role_of, DEMOTED)
        rro = er.order_by_scores(base[:100], [sc[p] for p in base[:100]])
        fz = {p: 1/(60 + base.index(p) + 1) + 1/(60 + rro.index(p) + 1) for p in base[:100]}
        out['rrf+rr'] = er.post_process(er.RetrievalPolicy.Q5, sorted(base[:100], key=lambda p: -fz[p]), text, role_of, DEMOTED)
        out['pool200'] = final_order(base[:200], sc); out['pool300'] = final_order(base[:300], sc)
        out['rr_q=limpia'] = final_order(base[:100], score(c, base[:100]))
        out['rr_q=rw'] = final_order(base[:100], score(rwq, base[:100]))
        for v in ('noRW', 'soloRW', 'limpia', 'porOpc1', 'soloRW+porOpc1', 'pegado'):
            out[v] = final_order(pools[i][v][:100], score(q, pools[i][v][:100]))
            out[v + '|rrf'] = er.post_process(er.RetrievalPolicy.Q5, pools[i][v][:100], text, role_of, DEMOTED)
        res[i] = {k: {'p24': packs(i, o)[0], 'p46': packs(i, o)[1]} for k, o in out.items()}
        if n_ % 10 == 0:
            json.dump(store, open(CACHE, 'w')); print(n_, round(time.time() - t0, 1), flush=True)
    json.dump(store, open(CACHE, 'w')); json.dump(res, open(S/'rerank_ablation.json', 'w'))
    names = list(next(iter(res.values())))
    for setname, G in (('E', E), ('S', Sg)):
        print(f'\n== conjunto {setname} (n={len(G)}): ítems con TODA la base en el paquete (grupos cubiertos)')
        for k in names:
            a = [rec(G[i], res[i][k]['p24']) for i in G]; b = [rec(G[i], res[i][k]['p46']) for i in G]
            print(f'  {k:22s} @24k: {sum(x[0] for x in a):>2}/{len(a)} ítems {sum(x[1] for x in a):>3}/{sum(x[2] for x in a)} grupos | @46k: {sum(x[0] for x in b):>2}/{len(b)} ítems {sum(x[1] for x in b):>3}/{sum(x[2] for x in b)} grupos')
    print('total', round(time.time() - t0, 1), 's')
