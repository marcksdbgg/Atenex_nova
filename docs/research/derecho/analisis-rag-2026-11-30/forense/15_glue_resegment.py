"""Ablación (f): corrección de «palabras pegadas» por resegmentación simple y su efecto en BM25 (solo lectura, CPU).

Resegmentación tipo wordninja: vocabulario = tokens alfabéticos de 2-15 letras con frecuencia >= 3 en el propio corpus;
coste de una palabra = log(rango * log(|V|)) (ley de Zipf); programación dinámica sobre cada token alfabético de >= 16
letras que no esté en el vocabulario. No se toca el texto citado ni los embeddings (el denso se queda igual: re-embeber
85 662 pasajes no entra en esta ablación). Se reconstruye BM25 sobre el texto resegmentado, se recalculan bm25(q) y
bm25(rw) para E ∪ S, se fusiona con los densos originales y se mide recall@100/200/300. Añade la variante 'pegado'
a ablation_pools.json."""
import json, math, pickle, re, sys, time, importlib.util
from collections import Counter
from pathlib import Path
import numpy as np
S = Path(__file__).resolve().parent
def imp(n, f):
    spec = importlib.util.spec_from_file_location(n, S/f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
ab = imp('ab', '13_ablation_first_stage.py'); fs = ab.fs
P, ids, pos, N = fs.P, fs.ids, fs.pos, fs.N
WORD = re.compile(r'[^\W\d_]+')

def build_vocab():
    c = Counter(w.lower() for p in P.values() for w in WORD.findall(p['text']) if 2 <= len(w) <= 15)
    words = [w for w, n in c.most_common() if n >= 3]
    lw = math.log(len(words))
    return {w: math.log((r + 1) * lw) for r, w in enumerate(words)}, max(len(w) for w in words)

def split(tok, cost, maxw):
    s = tok.lower(); n = len(s); best = [0.0] + [1e18] * n; back = [0] * (n + 1)
    for i in range(1, n + 1):
        for j in range(max(0, i - maxw), i):
            c = cost.get(s[j:i])
            if c is not None and best[j] + c < best[i]: best[i], back[i] = best[j] + c, j
    if best[n] >= 1e18: return tok
    out, i = [], n
    while i > 0: out.append(s[back[i]:i]); i = back[i]
    return ' '.join(reversed(out))

def resegment(text, cost, maxw):
    return WORD.sub(lambda m: split(m.group(0), cost, maxw) if len(m.group(0)) >= 16 and m.group(0).lower() not in cost else m.group(0), text)

if __name__ == '__main__':
    t0 = time.time(); cost, maxw = build_vocab(); print('vocabulario', len(cost), round(time.time() - t0, 1), flush=True)
    for ex in ('Losrepresentanteslegalesrequierenautorizaciónexpresa', 'elegidoporlajuntageneral', 'inéditaonodivulgada,quehayarecibidoen'):
        print('  ejemplo:', ex, '->', resegment(ex, cost, maxw))
    texts = [resegment(P[i]['text'], cost, maxw) for i in ids]; print('resegmentado', round(time.time() - t0, 1), flush=True)
    g22 = lambda t: sum(1 for w in WORD.findall(t) if len(w) >= 22)
    print('pasajes con >=3 tokens de >=22 letras: antes %.1f%%, después %.1f%%' % (100 * sum(g22(P[i]['text']) >= 3 for i in ids) / N, 100 * sum(g22(t) >= 3 for t in texts) / N))
    bm2 = fs.BM25(texts); print('bm25 nuevo', round(time.time() - t0, 1), flush=True)
    bm = pickle.load(open(S/'bm25.pkl', 'rb'))
    E, Sg = ab.sets(); allit = sorted(set(E) | set(Sg))
    pools = json.load(open(S/'ablation_pools.json'))
    rank_of = lambda order: np.argsort(order)  # posición 0-based de cada pasaje
    moves = []
    for i in allit:
        n = ab.rix[i]; q = ab.items[i]['prompt']; r = ab.rw[i]['rewrite']
        o_bq, o_br = fs.rank_order(bm2.scores(q)), fs.rank_order(bm2.scores(r))
        dq, dr = ab.order_from_ranks(ab.R[n, 1]), ab.order_from_ranks(ab.R[n, 3])
        fo = ab.rrf([o_bq, dq, o_br, dr])[:300]; pools[i]['pegado'] = [ids[x] for x in fo]
        if i in E:
            rb, rr = rank_of(o_bq), rank_of(o_br)
            for gr in E[i]:
                for p in gr:
                    k = pos[p]; moves.append((i, p, int(ab.R[n, 0, k]), int(rb[k]) + 1, int(ab.R[n, 2, k]), int(rr[k]) + 1, g22(P[p]['text'])))
    json.dump(pools, open(S/'ablation_pools.json', 'w'))
    import statistics
    print('\npasajes base de E: rango BM25 antes -> después (pregunta | reformulación); p50:',
          statistics.median(x[2] for x in moves), '->', statistics.median(x[3] for x in moves), '|', statistics.median(x[4] for x in moves), '->', statistics.median(x[5] for x in moves))
    glued = [x for x in moves if x[6] >= 3]
    print('  solo los pasajes base con >=3 tokens pegados (n=%d): rw p50 %s -> %s' % (len(glued), statistics.median(x[4] for x in glued) if glued else None, statistics.median(x[5] for x in glued) if glued else None))
    for x in sorted(moves, key=lambda x: x[5] - x[4])[:8]: print('   ', x)
    for setname, G in (('E', E), ('S', Sg)):
        for name in ('base', 'pegado'):
            line = []
            for k in (100, 200, 300):
                r = [ab.recall(pools[i][name], G[i], k) for i in G]
                line.append(f'@{k}: {sum(x[0] for x in r)}/{len(r)} ítems, {sum(x[1] for x in r)}/{sum(x[2] for x in r)} grupos')
            print(f'  {setname} {name:8s} ' + ' | '.join(line))
