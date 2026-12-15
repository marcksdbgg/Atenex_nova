"""¿Por qué JNJ 2024 es la peor familia? Cifras por familia y por longitud del enunciado (solo lectura, sin API).
Usa master.json, retrieval_stats.json (04), classification58.json (12) y ranks.npy (06)."""
import json, statistics, importlib.util, re
from collections import Counter
from pathlib import Path
import numpy as np
S = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('m', S/'01_master.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
rows, qraw = m.rows, m.qraw
st = json.load(open(S/'retrieval_stats.json')); cl = json.load(open(S/'classification58.json'))
fam = lambda r: 'notarial' if r['family'] == 'notarial' else ('JNJ 2025' if r['exam'].startswith('jnj-2025') else 'JNJ 2024')
stem_len = lambda i: len(((qraw[i].get('context') or '') + ' ' + qraw[i]['stem']).split())
for f in ('notarial', 'JNJ 2025', 'JNJ 2024'):
    L = [i for i, r in rows.items() if fam(r) == f]; n = len(L)
    sup = Counter(rows[i]['support'] for i in L)
    acc = {c: sum(rows[i][c + '_ok'] for i in L) for c in ('ATX-SONNET', 'CHAT-GPT-0', 'CHAT-CL-0')}
    best = [min(st[i]['support_ranks']) for i in L if st[i]['support_ranks']]
    print(f"{f}: n={n} | ATX {acc['ATX-SONNET']} ({100*acc['ATX-SONNET']/n:.1f} %) GPT {acc['CHAT-GPT-0']} CL {acc['CHAT-CL-0']} | soporte full {sup['full']} ({100*sup['full']/n:.0f} %) partial {sup['partial']} none {sup['none']}")
    print(f"   palabras del enunciado p50 {statistics.median(stem_len(i) for i in L)} | palabras del prompt p50 {st[L[0]] and statistics.median(st[i]['q_words'] for i in L)} | reformulación p50 {statistics.median(st[i]['rw_words'] for i in L)} | mejor rango del soporte del juez p50 {statistics.median(best)}")
    print(f"   aviso de insuficiencia {sum(bool(rows[i]['insufficiency']) for i in L)} | abstenciones {sum(rows[i]['ATX-SONNET'] is None for i in L)} | errores ATX {n-acc['ATX-SONNET']}: {dict(sorted(Counter(cl[i]['cat'] for i in L if i in cl).items()))}")
# exactitud por longitud del enunciado (todas las familias), para separar «familia» de «relato largo»
print('\nexactitud por terciles de longitud del enunciado (contexto + enunciado, palabras):')
lens = sorted(stem_len(i) for i in rows); t1, t2 = lens[len(lens)//3], lens[2*len(lens)//3]
for name, sel in ((f'<= {t1}', lambda x: x <= t1), (f'{t1}-{t2}', lambda x: t1 < x <= t2), (f'> {t2}', lambda x: x > t2)):
    L = [i for i in rows if sel(stem_len(i))]
    h = [i for i in L if rows[i]['in_s0_half']]
    print(f"   {name:10s} n={len(L)} ATX {100*sum(rows[i]['ATX-SONNET_ok'] for i in L)/len(L):.1f} GPT {100*sum(rows[i]['CHAT-GPT-0_ok'] for i in L)/len(L):.1f} CL {100*sum(rows[i]['CHAT-CL-0_ok'] for i in L)/len(L):.1f} | mitad: ATX {sum(rows[i]['ATX-SONNET_ok'] for i in h)}/{len(h)} S0 {sum(rows[i]['SONNET-0_ok'] for i in h)}/{len(h)} | JNJ2024 {sum(1 for i in L if fam(rows[i])=='JNJ 2024')}")
J = [i for i, r in rows.items() if fam(r) == 'JNJ 2024']
print('\nJNJ 2024 por examen y materia penal (enunciado menciona delito/penal/imputado):')
for e in sorted({rows[i]['exam'] for i in J}):
    L = [i for i in J if rows[i]['exam'] == e]
    print(f"   {e}: n={len(L)} ATX {sum(rows[i]['ATX-SONNET_ok'] for i in L)} GPT {sum(rows[i]['CHAT-GPT-0_ok'] for i in L)} CL {sum(rows[i]['CHAT-CL-0_ok'] for i in L)} | penal {sum(1 for i in L if re.search(r'delito|penal|imputad', (qraw[i].get('context') or '') + qraw[i]['stem'], re.I))}")
pen = [i for i in J if re.search(r'delito|penal|imputad', (qraw[i].get('context') or '') + qraw[i]['stem'], re.I)]
for name, L in (('penal', pen), ('no penal', [i for i in J if i not in pen])):
    print(f"   JNJ 2024 {name}: n={len(L)} ATX {sum(rows[i]['ATX-SONNET_ok'] for i in L)} GPT {sum(rows[i]['CHAT-GPT-0_ok'] for i in L)} CL {sum(rows[i]['CHAT-CL-0_ok'] for i in L)}")
