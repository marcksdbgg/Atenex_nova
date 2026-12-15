"""Categorías 3 y 4: notas de modificación del corpus actual y normas muy citadas ausentes (solo lectura de forense/corpus.pkl).
Salida: corpus-ext/work/citas.json.  Uso: python3 -I 01_citas.py"""
import json, pickle, re, sys
from collections import Counter, defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent; EXT = HERE.parent; AN = EXT.parent
sys.path.insert(0, str(AN / 'experimentos/e4'))
C = pickle.load(open(AN / 'forense/corpus.pkl', 'rb')); P = C['P']; titles = C['titles']
import importlib.util
spec = importlib.util.spec_from_file_location('e4common', AN / 'experimentos/e4/common.py'); e4 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e4)
by = defaultdict(list)
for pid, v in P.items(): by[v['doc']].append((v['start'], v['end'], v['text']))
def doc_text(d):
    ps = sorted(by[d]); n = max(e for _, e, _ in ps); buf = [' '] * n
    for s, e, t in ps: buf[s:e] = t
    return ''.join(buf)
N = r'N\s*[°º\.oO]?\s*[°º]?\s*'
REFS = [
    ('LEY', re.compile(r'\bLey\s+(?:Org[áa]nica\s+)?' + N + r'(\d{4,5})\b', re.I)),
    ('DL', re.compile(r'(?:\bDecreto\s+Legislativo|\bD\.\s?Leg(?:islativo)?\.?|\bD\.\s?L\.)\s*' + N + r'(\d{2,4})\b', re.I)),
    ('DS', re.compile(r'(?:\bDecreto\s+Supremo|\bD\.\s?S\.)\s*' + N + r'(\d{1,3}-\d{2,4}-[A-ZÁÉÍÓÚ]+(?:-[A-Z]+)?)\b', re.I)),
    ('DU', re.compile(r'\bDecreto\s+de\s+Urgencia\s*' + N + r'(\d{2,3}-\d{4})\b', re.I)),
]
NOTE = re.compile(r'(?:modificad|incorporad|derogad|sustituid|adicionad|agregad|rectificad|precisad)[oa]s?\b[^\n]{0,160}?\bpor\b[^\n]{0,260}', re.I)
def canon(t, n):
    if t == 'DL': return (t, str(int(n)))
    if t == 'LEY': return (t, str(int(n)))
    if t in ('DS', 'DU'):
        parts = n.upper().split('-'); parts[0] = parts[0].zfill(3)
        if len(parts) > 1 and len(parts[1]) == 2: parts[1] = ('19' if int(parts[1]) > 30 else '20') + parts[1]
        return (t, '-'.join(parts))
notes = defaultdict(lambda: {'notes': 0, 'docs': set()}); ment = defaultdict(lambda: {'n': 0, 'docs': set()}); present = defaultdict(set)
docs = sorted(by)
for i, d in enumerate(docs):
    t = ' '.join(doc_text(d).replace('\x0c', '\n').split(' '))
    t = re.sub(r'[ \t]+', ' ', t)
    for m in NOTE.finditer(t):
        for typ, rx in REFS:
            for r in rx.finditer(m.group(0)):
                k = canon(typ, r.group(1)); notes[k]['notes'] += 1; notes[k]['docs'].add(d)
    for typ, rx in REFS:
        for r in rx.finditer(t):
            k = canon(typ, r.group(1)); ment[k]['n'] += 1; ment[k]['docs'].add(d)
    # presencia: título del documento o cabecera (primeros 1.500 caracteres) que nombra la norma como propia
    head = (titles.get(d, '') or '') + ' \n ' + t[:1500]
    for typ, rx in REFS:
        for r in rx.finditer(head):
            present[canon(typ, r.group(1))].add(d)
    if i % 100 == 0: print(i, len(docs), file=sys.stderr, flush=True)
for (typ, num), key in e4.NUMBERED.items():
    present[canon(typ, num)].add('NORMS:' + key)
out = {'documents_scanned': len(docs),
       'notes': sorted([{'type': k[0], 'number': k[1], 'notes': v['notes'], 'docs': len(v['docs']), 'present_in': sorted(present.get(k, []))[:8]} for k, v in notes.items()], key=lambda x: (-x['notes'], x['type'], x['number'])),
       'mentions': sorted([{'type': k[0], 'number': k[1], 'mentions': v['n'], 'docs': len(v['docs']), 'present_in': sorted(present.get(k, []))[:8]} for k, v in ment.items()], key=lambda x: (-x['mentions'], x['type'], x['number']))}
(EXT / 'work').mkdir(exist_ok=True)
json.dump(out, open(EXT / 'work/citas.json', 'w'), ensure_ascii=False, indent=0)
print('normas en notas', len(out['notes']), 'normas mencionadas', len(out['mentions']))
