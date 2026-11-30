"""Estadísticas del pipeline de recuperación por ítem: pool, rerank, paquete con techo y sin techo."""
import json, pickle, hashlib, statistics, importlib.util, re
from collections import Counter, defaultdict
from pathlib import Path
S = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('m', S/'01_master.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
B, rows, load = m.B, m.rows, m.load
C = pickle.load(open(S/'corpus.pkl', 'rb')); P, titles, roles = C['P'], C['titles'], C['roles']
items = {i['item_id']: i for i in m.items}
cap = {j['item_id']: j for j in load(B/'runs/atenex/jobs-test-cap24k.json')['jobs']}
full = {j['item_id']: j for j in load(B/'runs/atenex/jobs-test.json')['jobs']}
pools = load(B/'runs/atenex/cache/pools-test.json'); scores = load(B/'runs/atenex/cache/rerank-scores.json')
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
# chunk overlap
bydoc = defaultdict(list)
for pid, p in P.items(): bydoc[p['doc']].append((p['start'], p['end']))
ov = []
for d, v in list(bydoc.items())[:200]:
    v.sort()
    ov += [a[1]-b[0] for a, b in zip(v, v[1:])]
print('solape entre pasajes consecutivos (chars) p50', statistics.median(ov), Counter(ov).most_common(3))
st = {}
for i in rows:
    c, f = cap[i], full[i]
    assert c['ordered_top100'] == f['ordered_top100']
    q = items[i]['prompt']; pool = pools[sha(q)]; sc = scores[sha(q)]
    ordd = c['ordered_top100']
    st[i] = {'pool': len(pool), 'ordered': len(ordd), 'packed_cap': len(c['packed_passage_ids']), 'packed_full': len(f['packed_passage_ids']),
             'tok_cap': c['prompt_tokens_packing_tokenizer'], 'tok_full': f['prompt_tokens_packing_tokenizer'],
             'cap_is_prefix': c['packed_passage_ids'] == ordd[:len(c['packed_passage_ids'])],
             'full_is_prefix': f['packed_passage_ids'] == ordd[:len(f['packed_passage_ids'])],
             'docs_cap': len(c['packed_documents']), 'q_chars': len(q), 'q_words': len(q.split()),
             'rw_words': len((c['retrieval_query'] or '').split()),
             'top_score': max(sc.values()), 'score_at_cut': sorted(sc.values(), reverse=True)[min(len(sc)-1, len(c['packed_passage_ids'])-1)],
             'n_pos': sum(1 for v in sc.values() if v > 0)}
    sp = rows[i]['support_passages'] or []
    st[i]['support_ranks'] = [ordd.index(p)+1 for p in sp if p in ordd]
    st[i]['support_notin'] = [p for p in sp if p not in ordd]
json.dump(st, open(S/'retrieval_stats.json', 'w'), indent=1)
def desc(k, sel=lambda i: True):
    v = [st[i][k] for i in st if sel(i)]
    return f'{k}: p5={sorted(v)[len(v)//20]} p50={statistics.median(v)} p95={sorted(v)[int(len(v)*.95)]} min={min(v)} max={max(v)}'
for k in ('pool', 'ordered', 'packed_cap', 'packed_full', 'tok_cap', 'tok_full', 'docs_cap', 'q_words', 'rw_words', 'top_score', 'score_at_cut', 'n_pos'):
    print(desc(k))
print('cap es prefijo del ranking:', sum(s['cap_is_prefix'] for s in st.values()), 'full es prefijo:', sum(s['full_is_prefix'] for s in st.values()))
print('paquete completo cubre todo el ranking:', sum(1 for s in st.values() if s['packed_full'] == s['ordered']))
# ranks of judge-identified support passages
allr = [r for i in st for r in st[i]['support_ranks']]
print('rangos de pasajes de soporte (juez), n=', len(allr), 'p50', statistics.median(allr), 'top10 share', sum(1 for r in allr if r <= 10)/len(allr), 'top20', sum(1 for r in allr if r <= 20)/len(allr), 'r>30', sum(1 for r in allr if r > 30)/len(allr))
print('ids del juez fuera del ranking (alucinados):', sum(len(st[i]['support_notin']) for i in st))
best = [min(st[i]['support_ranks']) for i in st if st[i]['support_ranks'] and rows[i]['support'] == 'full']
print('mejor rango del soporte en ítems full: n', len(best), 'p50', statistics.median(best), 'p90', sorted(best)[int(len(best)*.9)], '>20:', sum(1 for b in best if b > 20), '>40:', sum(1 for b in best if b > 40))
hist = Counter(min(9, (b-1)//10) for b in best); print('hist mejor rango por decenas', sorted(hist.items()))
worst = [max(st[i]['support_ranks']) for i in st if st[i]['support_ranks'] and rows[i]['support'] == 'full']
print('peor rango del soporte (full): p50', statistics.median(worst), 'hist', sorted(Counter(min(9, (b-1)//10) for b in worst).items()))
# score vs. correctness / support
for s in ('full', 'partial', 'none'):
    v = [st[i]['top_score'] for i in st if rows[i]['support'] == s]; w = [st[i]['n_pos'] for i in st if rows[i]['support'] == s]
    print(s, 'top_score p50', round(statistics.median(v), 2), 'n_pos p50', statistics.median(w), 'q_words p50', statistics.median([st[i]['q_words'] for i in st if rows[i]['support'] == s]))
for ok in (1, 0):
    v = [st[i]['top_score'] for i in st if rows[i]['ATX-SONNET_ok'] == ok]
    print('ATX ok' if ok else 'ATX err', 'top_score p50', round(statistics.median(v), 2), 'q_words p50', statistics.median([st[i]['q_words'] for i in st if rows[i]['ATX-SONNET_ok'] == ok]))
# document parts in packs
part = Counter(); role = Counter()
for i in rows:
    for p in cap[i]['packed_passage_ids']:
        part[P[p]['part']] += 1; role[roles.get(P[p]['doc'], '')] += 1
print('parte del corpus en paquetes', part); print('roles', role.most_common(12))
