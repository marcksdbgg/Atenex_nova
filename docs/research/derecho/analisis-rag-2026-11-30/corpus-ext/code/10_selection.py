"""Une los trabajos de todas las categorías en work/selection.json (orden de prioridad 1 > 2 > 3 > 4) con metadatos
documentales (rol, fuerza vinculante, emisor, materia). Uso: python3 -I 10_selection.py"""
import json
from pathlib import Path
EXT = Path(__file__).resolve().parents[1]; W = EXT / 'work'
def load(f): return json.load(open(W / f)) if (W / f).exists() else []
sel = []
for j in load('jobs_juris.json'):
    sec = j['section']
    role = 'conclusiones de pleno jurisdiccional nacional' if 'nacionales' in sec else 'jurisprudencia vinculante'
    bf = {'acuerdos plenarios penales': 'doctrina legal vinculante (art. 116 LOPJ)', 'plenos casatorios civiles': 'precedente judicial vinculante (art. 400 CPC)',
          'plenos jurisdiccionales nacionales': 'no vinculante (acuerdos de jueces superiores, art. 116 LOPJ)'}.get(sec, 'vinculante según la propia resolución (precedente / doctrina jurisprudencial / acuerdo plenario)')
    sel.append({**j, 'source_role': role, 'binding_force': bf, 'issuer': 'Poder Judicial (Corte Suprema / CIJ)', 'subjects': [sec]})
for j in load('jobs_misc.json'):
    if j['category'] == 2:
        sel.append({**j, 'source_role': 'jurisprudencia vinculante', 'binding_force': 'precedente constitucional vinculante (art. VI TP NCPCo)', 'issuer': 'Tribunal Constitucional', 'subjects': ['Constitucional']})
    else:
        sel.append({**j, 'source_role': 'compilación normativa', 'binding_force': None, 'issuer': 'MINJUSDH (edición oficial)', 'subjects': ['Administrativo'], 'norm': j['meta']['norm']})
for j in load('jobs_normas.json'):
    m = j['meta']; key = ('L' if m['type'] == 'LEY' else 'DL') + m['number']
    sel.append({**j, 'source_role': 'norma original', 'binding_force': None, 'issuer': 'Congreso / Poder Ejecutivo (texto del Archivo Digital de la Legislación del Congreso)',
                'subjects': [], 'norm': key})
sel.sort(key=lambda j: {1: 0, 2: 1, '3-edicion': 2, 3: 3, 4: 4}[j['category']])
json.dump(sel, open(W / 'selection.json', 'w'), ensure_ascii=False, indent=0)
from collections import Counter
print(len(sel), Counter(str(j['category']) for j in sel))
