"""Sensibilidad preregistrada: bootstrap por conglomerado de caso (ítems JNJ que comparten contexto), 10 000, semilla 20261114.
Conglomerado = primeros 200 caracteres del enunciado tras la cabecera; los notariales y las preguntas sueltas son su propio conglomerado."""
import json, random, sys
from collections import defaultdict
sys.path.insert(0, '.')
import hx, holdout as HO

K = hx.keys(); its = {i['item_id']: i for i in HO.items()}; ids = [i for i in sorted(its) if K.get(i)]
L = {c: hx.letters(c) for c in ('S', 'O', 'BX')}; Dl = hx.letters('DEEP'); T = hx.trigger(L)
ok = lambda l, i: l is not None and l in K[i]
C = {'S': [ok(L['S'][i][0], i) for i in ids], 'O': [ok(L['O'][i][0], i) for i in ids], 'BX': [ok(L['BX'][i][0], i) for i in ids],
     'ATX': [ok(Dl[i][0] if i in T else hx.vote(L, i), i) for i in ids]}
key = lambda i: (its[i]['prompt'].split('\n', 1)[1][:200] if its[i]['exam_family'] == 'jnj' else i)
cl = defaultdict(list)
for n, i in enumerate(ids):
    cl[key(i)].append(n)
groups = list(cl.values()); sizes = sorted((len(g) for g in groups), reverse=True)
print('conglomerados', len(groups), 'de', len(ids), 'ítems; tamaños mayores', sizes[:8], 'con >1 ítem', sum(s > 1 for s in sizes))
rng = random.Random(20261114); out = {}
for a, b in (('ATX', 'S'), ('BX', 'S'), ('ATX', 'O')):
    d = [[C[a][n] - C[b][n] for n in g] for g in groups]; sums = [sum(x) for x in d]; lens = [len(x) for x in d]; bs = []
    for _ in range(10000):
        pick = [rng.randrange(len(groups)) for _ in groups]
        bs.append(100 * sum(sums[k] for k in pick) / sum(lens[k] for k in pick))
    bs.sort(); est = 100 * sum(sums) / len(ids)
    out[f'{a} vs {b}'] = {'dif_pp': round(est, 2), 'ic95_conglomerado': (round(bs[249], 2), round(bs[9749], 2))}
    print(a, 'vs', b, out[f'{a} vs {b}'])
# por examen
by = defaultdict(lambda: defaultdict(int))
for n, i in enumerate(ids):
    e = its[i]['exam_id'].rsplit('-', 1)[0] if its[i]['exam_family'] == 'jnj' else its[i]['exam_id']; by[e]['n'] += 1
    for c in C: by[e][c] += C[c][n]
for e in sorted(by): print(e, dict(by[e]))
# ruta profunda: efecto en los disparados
tr = [n for n, i in enumerate(ids) if i in T]
v = [ok(hx.vote(L, ids[n]), ids[n]) for n in tr]; dp = [C['ATX'][n] for n in tr]
print('disparados puntuables', len(tr), 'voto', sum(v), 'profunda', sum(dp), 'gana', sum(b and not a for a, b in zip(v, dp)), 'pierde', sum(a and not b for a, b in zip(v, dp)))
fr = json.load(open('tabla-holdout.json')); fr['sensibilidad_conglomerado'] = out; fr['conglomerados'] = {'n': len(groups), 'con_mas_de_un_item': sum(s > 1 for s in sizes)}
fr['por_examen'] = {e: dict(by[e]) for e in sorted(by)}
fr['ruta_profunda'] = {'disparados_puntuables': len(tr), 'voto_aciertos': sum(v), 'profunda_aciertos': sum(dp)}
json.dump(fr, open('tabla-holdout.json', 'w'), ensure_ascii=False, indent=1)
