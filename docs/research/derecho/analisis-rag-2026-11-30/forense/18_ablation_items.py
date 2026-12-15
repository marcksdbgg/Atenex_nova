"""Detalle por ítem de las ablaciones de 14 en el conjunto E (qué errores recuperan su base en cada condición) y
pérdidas en S. Solo lectura de rerank_ablation.json, gold58.json y classification58.json."""
import json, importlib.util
from pathlib import Path
S = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('ab', S/'13_ablation_first_stage.py'); ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
res = json.load(open(S/'rerank_ablation.json')); cl = json.load(open(S/'classification58.json'))
E, Sg = ab.sets()
full = lambda G, sel: all(any(p in set(sel) for p in g) for g in G)
CONDS = [('prod', 'p24'), ('prod', 'p46'), ('rrf', 'p24'), ('rrf+rr', 'p24'), ('rr_q=rw', 'p24'), ('pegado', 'p24'), ('pegado', 'p46'), ('soloRW', 'p46')]
print('ítem | categoría | ' + ' '.join(f'{c}@{k[1:]}' for c, k in CONDS))
for i in sorted(E, key=lambda i: cl[i]['cat']):
    print(f"{i:28s} {cl[i]['cat']} " + ' '.join('X' if full(E[i], res[i][c][k]) else '.' for c, k in CONDS))
for c, k in CONDS:
    gained = [i for i in E if full(E[i], res[i][c][k]) and not full(E[i], res[i]['prod']['p24'])]
    lost = [i for i in E if not full(E[i], res[i][c][k]) and full(E[i], res[i]['prod']['p24'])]
    lostS = [i for i in Sg if not full(Sg[i], res[i][c][k])]
    print(f"{c}@{k[1:]}: E gana {len(gained)} {sorted(cl[i]['cat'] for i in gained)} pierde {len(lost)} | S pierde la base completa en {len(lostS)}/60")
