"""Auditoría del extractor de letra sobre ATX-SONNET: casos donde «Respuesta: X» no es la letra que el modelo sostiene."""
import json, re, importlib.util
from pathlib import Path
S = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('m', S/'01_master.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
B, rows, load = m.B, m.rows, m.load
sus = []
for i, r in rows.items():
    a = load(B/'responses/ATX-SONNET'/f'{i}.json'); ans = ((a.get('parsed') or {}).get('answer') or '')
    mm = re.search(r'respuesta\s*[:：]\s*[\*_\s«"“(]*([A-Ea-e])\b(.{0,60})', ans, re.I | re.S)
    flags = []
    if not mm: flags.append('sin_patron')
    else:
        tail = mm.group(2)
        if re.match(r'\)?\s*(no\b|no es|es incorrect|queda descart)', tail, re.I): flags.append('negada_tras_letra')
        if not ans.strip().lower().startswith('respuesta'): flags.append('no_empieza_con_Respuesta')
    for pat in (r'la alternativa que corresponde es\s+([A-E])\b', r'la (?:alternativa|opci[oó]n) correcta (?:es|ser[ií]a) (?:la )?([A-E])\b', r'la menos incompatible[^.]{0,40}es ([A-E])\b', r'por tanto,? la respuesta es (?:la )?([A-E])\b'):
        for x in re.findall(pat, ans, re.I):
            if r['ATX-SONNET'] and x.upper() != r['ATX-SONNET']: flags.append(f'texto_apunta_a_{x.upper()}')
    hedges = len(re.findall(r'no (?:se )?(?:puede|puedo|permiten?) (?:sustentar|elegir|justificar|fundamentar)|no est[aá] (?:respaldad|sustentad)|tentativ|por descarte|no (?:queda|quedan) sustentad', ans, re.I))
    if flags or (hedges and r['ATX-SONNET']):
        sus.append((i, r['ATX-SONNET'], r['key'], r['ATX-SONNET_ok'], flags, hedges, ans[:260].replace('\n', ' ')))
for s in sus: print(s)
print(len(sus))
