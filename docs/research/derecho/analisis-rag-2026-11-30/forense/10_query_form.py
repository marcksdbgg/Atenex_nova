"""Forma de la consulta: (1) qué pesa en BM25 de la consulta real; (2) contrafactual léxico con consultas alternativas;
(3) calidad del texto del corpus (palabras pegadas); (4) reranker vs RRF; (5) roles en los paquetes."""
import json, pickle, hashlib, importlib.util, re, math, statistics
import numpy as np
from collections import Counter, defaultdict
from pathlib import Path
S = Path(__file__).resolve().parent
def imp(n, f):
    spec = importlib.util.spec_from_file_location(n, S/f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
m = imp('m', '01_master.py'); fs = imp('fs', '06_first_stage.py'); g = imp('g', '09_gold_ranks.py')
B, rows, load = m.B, m.rows, m.load
P, ids, pos, N = fs.P, fs.ids, fs.pos, fs.N
import sys; sys.modules['__main__'].BM25 = fs.BM25
bm = pickle.load(open(S/'bm25.pkl', 'rb'))
items = {i['item_id']: i for i in m.items}; qraw = m.qraw
C = pickle.load(open(S/'corpus.pkl', 'rb')); roles = C['roles']
cap = {j['item_id']: j for j in load(B/'runs/atenex/jobs-test-cap24k.json')['jobs']}
scores = load(B/'runs/atenex/cache/rerank-scores.json'); sha = lambda x: hashlib.sha256(x.encode()).hexdigest()
R = np.load(S/'ranks.npy', mmap_mode='r'); rix = {i: n for n, i in enumerate(json.load(open(S/'ranks_items.json')))}
def rank_of(scores_vec, idxs):
    order = np.lexsort((np.arange(N), -scores_vec)); r = np.empty(N, dtype=np.int64); r[order] = np.arange(1, N+1); return [int(r[i]) for i in idxs]
def variants(i):
    q = qraw[i]; it = items[i]
    stem = ((q.get('context') or '') + '\n' + q['stem']).strip()
    opts = q['options']
    v = {'prompt_completo(real)': it['prompt'], 'enunciado+opciones': stem + '\n' + '\n'.join(opts.values()), 'solo_enunciado': stem}
    for k, o in opts.items(): v['enunciado+opcion_'+k] = q['stem'] + '\n' + o
    return v
print('=== (1) Peso BM25 de la plantilla fija en la consulta real')
suffix = m.load(B/'inputs/items-test.json')['suffix']; header = 'Pregunta de examen jurídico peruano (fecha del examen: 08/11/2026).'
def idf(t):
    p = bm.postings.get(t, []); return math.log(1 + (bm.n - len(p) + .5)/(len(p) + .5))
bt = sorted(set(re.findall(r'\w+', (header + ' ' + suffix).lower())))
print('términos de plantilla:', len(bt)); print('  idf más altos:', sorted(((round(idf(t), 2), t) for t in bt), reverse=True)[:14])
sh = []
for i, it in items.items():
    qt = set(re.findall(r'\w+', it['prompt'].lower())); tot = sum(idf(t) for t in qt); b = sum(idf(t) for t in qt if t in bt)
    q = qraw[i]; ot = set(re.findall(r'\w+', ' '.join(q['options'].values()).lower())) - set(re.findall(r'\w+', ((q.get('context') or '') + ' ' + q['stem']).lower()))
    sh.append((b/tot, sum(idf(t) for t in ot)/tot, len(qt)))
print('  cuota de masa idf de la plantilla: p50 %.2f; de términos SOLO presentes en las opciones: p50 %.2f; términos únicos p50 %d' % (statistics.median(x[0] for x in sh), statistics.median(x[1] for x in sh), statistics.median(x[2] for x in sh)))
# top BM25 passages for the boilerplate alone
sv = bm.scores(header + ' ' + suffix); top = np.argsort(-sv)[:300]
print('  documentos top-300 BM25 de la plantilla sola:', Counter(P[ids[i]]['doc'] for i in top).most_common(8))
tb = set(ids[i] for i in top[:300]); cnt = sum(1 for i in rows for p in cap[i]['packed_passage_ids'] if p in tb); print('  pasajes de ese top-300 presentes en los paquetes (424 ítems):', cnt)
exreg = Counter()
for i in rows:
    for p in cap[i]['packed_passage_ids']:
        d = P[p]['doc']
        if re.search(r'REGCONC|SYL-|JNJ-REGCONC|EX-NOT-REGCONC', d): exreg[d] += 1
print('  pasajes de reglamentos de concursos/exámenes en paquetes:', dict(exreg), 'ítems afectados:', sum(1 for i in rows if any(re.search(r'REGCONC|SYL-', P[p]['doc']) for p in cap[i]['packed_passage_ids'])))
print('\n=== (2) Contrafactual léxico (BM25) sobre los pasajes base localizados a mano')
agg = defaultdict(list)
for item, specs in g.GOLD.items():
    v = variants(item); v['reescritura(real)'] = cap[item]['retrieval_query']
    pids = []
    for d, t, lab in specs: pids += [(lab, p) for p in g.s.search(d, t, quiet=True)]
    sc = {k: bm.scores(q) for k, q in v.items()}
    key = rows[item]['key'][0]
    for lab, pid in pids:
        r = {k: rank_of(s_, [pos[pid]])[0] for k, s_ in sc.items()}
        best_opt = min(r[k] for k in r if k.startswith('enunciado+opcion_'))
        line = {'real': r['prompt_completo(real)'], 'rw': r['reescritura(real)'], 'enun+opc': r['enunciado+opciones'], 'enun': r['solo_enunciado'], 'mejor_por_opcion': best_opt, 'opcion_clave': r['enunciado+opcion_'+key]}
        for k, x in line.items(): agg[k].append(x)
        print(f"  {item:28s} {lab[:38]:38s} " + ' '.join(f'{k}={x}' for k, x in line.items()))
print('  MEDIANAS:', {k: statistics.median(x) for k, x in agg.items()}, '| ≤100:', {k: sum(1 for y in x if y <= 100) for k, x in agg.items()}, 'de', len(agg['real']))
print('\n=== (2b) Sistémico: pasajes de soporte del juez (ítems full), rango en cada lista de la 1.ª etapa')
L = defaultdict(list)
for i, r in rows.items():
    if r['support'] != 'full': continue
    for p in (r['support_passages'] or []):
        if p in pos:
            for k, nm in enumerate(('bm25_q', 'dense_q', 'bm25_rw', 'dense_rw', 'rrf')): L[nm].append(int(R[rix[i], k, pos[p]]))
for nm, x in L.items(): print(f'  {nm}: n={len(x)} p50={statistics.median(x)} ≤10: {sum(1 for y in x if y<=10)/len(x):.2f} ≤100: {sum(1 for y in x if y<=100)/len(x):.2f} >1000: {sum(1 for y in x if y>1000)/len(x):.2f}')
print('\n=== (3) Palabras pegadas en el corpus (tokens de ≥22 letras) por documento núcleo')
def glued(t): 
    w = re.findall(r'[^\W\d_]+', t); return sum(1 for x in w if len(x) >= 22), len(w)
byd = defaultdict(lambda: [0, 0, 0, 0])
for pid, p in P.items():
    a, b = glued(p['text']); d = byd[p['doc']]; d[0] += a; d[1] += b; d[2] += 1; d[3] += (a >= 3)
tot = [sum(v[k] for v in byd.values()) for k in range(4)]
print('  corpus: pasajes con ≥3 tokens pegados: %d/%d = %.1f%%' % (tot[3], tot[2], 100*tot[3]/tot[2]))
for d in ('EP-60', 'EP-2', 'EP-120007', 'EP-70003', 'EX-CON-MINJUS-21ED-F02', 'EP-48', 'EP-120008', 'EP-12', 'AJ08-EMP-01-F02', 'EX-NOT-DL1049-MINJUS-F02', 'EP-7', 'EP-20001'):
    v = byd[d]; print(f'  {d:26s} pasajes={v[2]:5d} con≥3 pegados={100*v[3]/max(1,v[2]):5.1f}%  {C["titles"].get(d,"")[:60]}')
part = defaultdict(lambda: [0, 0])
for pid, p in P.items():
    a, _ = glued(p['text']); part[p['part']][0] += (a >= 3); part[p['part']][1] += 1
print('  por parte:', {k: f'{100*v[0]/v[1]:.1f}%' for k, v in part.items()})
print('\n=== (4) Reranker vs RRF en pasajes de soporte del juez (full) y cortes')
rr_r, rrf_r = [], []
for i, r in rows.items():
    if r['support'] != 'full': continue
    sc = scores[sha(items[i]['prompt'])]; order = sorted(sc, key=lambda p: -sc[p])
    # rrf rank within pool
    pool_rrf = sorted(sc, key=lambda p: int(R[rix[i], 4, pos[p]]))
    for p in (r['support_passages'] or []):
        if p in sc: rr_r.append(order.index(p)+1); rrf_r.append(pool_rrf.index(p)+1)
print('  soporte(full): rango rerank p50 %s, rango RRF-en-pool p50 %s; rerank≤10 %.2f vs RRF≤10 %.2f; RRF≤52 %.2f (sesgo: el juez solo vio el top-52 del reranker)' % (statistics.median(rr_r), statistics.median(rrf_r), sum(1 for x in rr_r if x <= 10)/len(rr_r), sum(1 for x in rrf_r if x <= 10)/len(rrf_r), sum(1 for x in rrf_r if x <= 52)/len(rrf_r)))
ov = []
for i in rows:
    sc = scores[sha(items[i]['prompt'])]; order = sorted(sc, key=lambda p: -sc[p])[:52]; pool_rrf = sorted(sc, key=lambda p: int(R[rix[i], 4, pos[p]]))
    ov.append((len(set(order) & set(pool_rrf[:52])), sum(1 for p in pool_rrf[:10] if p not in order)))
print('  solape top-52 rerank vs top-52 RRF: p50 %s de 52; pasajes del top-10 RRF expulsados del top-52 por el reranker: media %.2f por ítem' % (statistics.median(x[0] for x in ov), sum(x[1] for x in ov)/len(ov)))
print('\n=== (5) Roles: cuota en paquetes vs cuota entre pasajes de soporte (juez, todos los ítems)')
rp, rs = Counter(), Counter()
for i, r in rows.items():
    for p in cap[i]['packed_passage_ids']: rp[roles.get(P[p]['doc'], '') or '(aj08 sin rol)'] += 1
    for p in (r['support_passages'] or []):
        if p in P: rs[roles.get(P[p]['doc'], '') or '(aj08 sin rol)'] += 1
for k, v in rp.most_common(9): print(f'  {k[:52]:52s} paquete {100*v/sum(rp.values()):5.1f}%  soporte {100*rs[k]/sum(rs.values()):5.1f}%  precisión {100*rs[k]/v:4.1f}%')
