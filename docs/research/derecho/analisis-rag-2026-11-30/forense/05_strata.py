"""Exactitud de cada condición estratificada por el soporte de la evidencia de Atenex, familia, aviso, etc."""
import json, importlib.util, math
from collections import Counter, defaultdict
from pathlib import Path
S = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('m', S/'01_master.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
rows = m.rows
def wilson(k, n, z=1.96):
    if n == 0: return (float('nan'),)*2
    p = k/n; d = 1+z*z/n; c = (p+z*z/(2*n))/d; h = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return (100*(c-h), 100*(c+h))
def acc(sel, c):
    v = [r[c+'_ok'] for r in rows.values() if sel(r) and r[c+'_ok'] is not None]
    if not v: return 'n/a'
    lo, hi = wilson(sum(v), len(v))
    return f'{sum(v)}/{len(v)}={100*sum(v)/len(v):.1f}% [{lo:.0f},{hi:.0f}]'
CO = ('ATX-SONNET', 'SONNET-0', 'CHAT-GPT-0', 'CHAT-CL-0')
fam = lambda r: 'notarial' if r['family'] == 'notarial' else ('jnj-2025' if r['exam'].startswith('jnj-2025') else 'jnj-2024')
print('== por soporte (todas las condiciones sobre los mismos ítems)')
for s in ('full', 'partial', 'none'):
    print(s, ' | '.join(f'{c}: {acc(lambda r: r["support"] == s, c)}' for c in CO))
print('== por soporte, SOLO mitad S0 (pareado ATX vs S0)')
for s in ('full', 'partial', 'none'):
    h = [r for r in rows.values() if r['in_s0_half'] and r['support'] == s]
    a = sum(1 for r in h if r['ATX-SONNET_ok'] and not r['SONNET-0_ok']); b = sum(1 for r in h if r['SONNET-0_ok'] and not r['ATX-SONNET_ok'])
    print(s, 'n', len(h), 'ATX', sum(r['ATX-SONNET_ok'] for r in h), 'S0', sum(r['SONNET-0_ok'] for r in h), 'solo ATX', a, 'solo S0', b, 'ambos mal', sum(1 for r in h if not r['ATX-SONNET_ok'] and not r['SONNET-0_ok']))
print('== soporte por familia')
for f in ('notarial', 'jnj-2025', 'jnj-2024'):
    c = Counter(r['support'] for r in rows.values() if fam(r) == f); n = sum(c.values())
    print(f, {k: f'{v} ({100*v/n:.0f}%)' for k, v in c.items()}, '| insuf', sum(1 for r in rows.values() if fam(r) == f and r['insufficiency']), '| abst', sum(1 for r in rows.values() if fam(r) == f and r['ATX-SONNET'] is None))
    for s in ('full', 'partial', 'none'):
        print('   ', s, ' | '.join(f'{c}: {acc(lambda r: r["support"] == s and fam(r) == f, c)}' for c in CO))
print('== por examen')
for e in sorted({r['exam'] for r in rows.values()}):
    print(e, ' | '.join(f'{c}: {acc(lambda r: r["exam"] == e, c)}' for c in CO), Counter(r['support'] for r in rows.values() if r['exam'] == e))
print('== notarial por materia')
for sj in sorted({r['subject'] for r in rows.values() if r['subject']}):
    print(sj, ' | '.join(f'{c}: {acc(lambda r: r["subject"] == sj, c)}' for c in CO), dict(Counter(r['support'] for r in rows.values() if r['subject'] == sj)))
print('== aviso de insuficiencia')
fl = lambda r: bool(r['insufficiency'])
print('flag', ' | '.join(f'{c}: {acc(fl, c)}' for c in CO)); print('no flag', ' | '.join(f'{c}: {acc(lambda r: not fl(r), c)}' for c in CO))
print('flag x soporte', Counter((r['support'], bool(r['insufficiency'])) for r in rows.values()))
tp = sum(1 for r in rows.values() if fl(r) and not r['ATX-SONNET_ok']); fp = sum(1 for r in rows.values() if fl(r) and r['ATX-SONNET_ok']); fn = sum(1 for r in rows.values() if not fl(r) and not r['ATX-SONNET_ok'])
print(f'aviso como predictor de error: TP={tp} FP={fp} FN={fn} precision={tp/(tp+fp):.3f} recall={tp/(tp+fn):.3f}')
ab = [r for r in rows.values() if r['ATX-SONNET'] is None]; print('abstenciones con aviso', sum(1 for r in ab if fl(r)), 'de', len(ab))
tp2 = sum(1 for r in rows.values() if fl(r) and not r['ATX-SONNET_ok'] and r['ATX-SONNET'] is not None)
print('excluyendo abstenciones: flag&letra', sum(1 for r in rows.values() if fl(r) and r['ATX-SONNET'] is not None), 'errores', tp2)
# among flagged in half: S0
h = [r for r in rows.values() if r['in_s0_half'] and fl(r)]
print('flag en mitad S0: n', len(h), 'ATX', sum(r['ATX-SONNET_ok'] for r in h), 'S0', sum(r['SONNET-0_ok'] for r in h))
h = [r for r in rows.values() if fl(r)]
print('flag: GPT', sum(r['CHAT-GPT-0_ok'] for r in h), 'CL', sum(r['CHAT-CL-0_ok'] for r in h), 'n', len(h))
print('== errores de ATX: qué hacen los demás')
er = [r for r in rows.values() if not r['ATX-SONNET_ok']]
print('n', len(er), 'GPT ok', sum(r['CHAT-GPT-0_ok'] for r in er), 'CL ok', sum(r['CHAT-CL-0_ok'] for r in er), 'ambos chats ok', sum(1 for r in er if r['CHAT-GPT-0_ok'] and r['CHAT-CL-0_ok']), 'ningún chat', sum(1 for r in er if not r['CHAT-GPT-0_ok'] and not r['CHAT-CL-0_ok']))
print('en mitad', sum(1 for r in er if r['in_s0_half']), 'S0 ok', sum(1 for r in er if r['in_s0_half'] and r['SONNET-0_ok']))
print('misma letra errónea que S0', sum(1 for r in er if r['in_s0_half'] and not r['SONNET-0_ok'] and r['SONNET-0'] == r['ATX-SONNET']), 'de', sum(1 for r in er if r['in_s0_half'] and not r['SONNET-0_ok']))
print('misma letra errónea que GPT', sum(1 for r in er if not r['CHAT-GPT-0_ok'] and r['CHAT-GPT-0'] == r['ATX-SONNET']), 'CL', sum(1 for r in er if not r['CHAT-CL-0_ok'] and r['CHAT-CL-0'] == r['ATX-SONNET']))
# web
print('== web'); 
for c in ('CHAT-GPT-0', 'CHAT-CL-0'):
    print(c, 'web', acc(lambda r: r.get(c+'_web'), c), 'sin web', acc(lambda r: not r.get(c+'_web'), c))
    for f in ('notarial', 'jnj-2025', 'jnj-2024'):
        print('   ', f, 'web', acc(lambda r: r.get(c+'_web') and fam(r) == f, c), 'sin web', acc(lambda r: not r.get(c+'_web') and fam(r) == f, c))
# agreement S0 vs ATX letters
h = [r for r in rows.values() if r['in_s0_half']]
print('== acuerdo de letra ATX vs S0 en la mitad:', sum(1 for r in h if r['ATX-SONNET'] == r['SONNET-0']), '/', len(h))
print('mitad vs no mitad, otras condiciones:', {c: (acc(lambda r: r['in_s0_half'], c), acc(lambda r: not r['in_s0_half'], c)) for c in CO})
