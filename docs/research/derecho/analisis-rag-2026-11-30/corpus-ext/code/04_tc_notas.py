"""Cat. 2: precedentes del TC posteriores a los tomos MINJUS. Recorre el listado oficial de notas de prensa del TC
(tc.gob.pe/institucional/notas-de-prensa/page/N/) y guarda las notas cuyo título menciona «precedente»; luego lee cada nota
y extrae los expedientes citados. Salida: work/tc_notas.json"""
import json, re, sys, os, html
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net
from pathlib import Path
EXT = Path(__file__).resolve().parents[1]
B = 'https://www.tc.gob.pe/institucional/notas-de-prensa/'
notes = {}; last = int(sys.argv[1]) if len(sys.argv) > 1 else 80
for pg in range(1, last + 1):
    u = B if pg == 1 else f'{B}page/{pg}/'
    s, r = net.get_html(u)
    if s is None: print('ERR', pg, r, file=sys.stderr); continue
    for l, t in net.links(s, u):
        if l.startswith(B) and '/page/' not in l and l != B and t and t != 'Leer más':
            notes.setdefault(l, t)
    print(pg, len(notes), file=sys.stderr, flush=True)
hits = {l: t for l, t in notes.items() if re.search(r'precedente', t, re.I)}
out = []
for l, t in hits.items():
    s, r = net.get_html(l)
    body = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', s or '')).split())
    exps = sorted(set(m.upper().replace(' ', '') for m in re.findall(r'\b(\d{4,5}-\d{4}-(?:PA|PHC|PC|PHD|AA|HC|AC|HD|PI|CC|AI|Q|PCC))\b', body)))
    date = re.search(r'(\d{1,2}\s+de\s+\w+\s+de\s+20\d\d|\d{2}/\d{2}/20\d\d)', body)
    out.append({'url': l, 'title': t, 'expedientes': exps, 'date_seen': date.group(1) if date else None})
json.dump({'pages': last, 'notes_seen': len(notes), 'precedent_notes': out}, open(EXT / 'work/tc_notas.json', 'w'), ensure_ascii=False, indent=1)
print(len(notes), len(out))
