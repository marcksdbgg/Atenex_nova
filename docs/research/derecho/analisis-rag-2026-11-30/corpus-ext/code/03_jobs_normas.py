"""Trabajos de descarga de categorías 3 (normas citadas en notas de modificación) y 4 (normas muy citadas ausentes)
desde el Archivo Digital de la Legislación del Congreso. Solo Leyes y Decretos Legislativos (los D.S./D.U. no tienen fuente
permitida sin CAPTCHA/login: se registran como omitidos). Umbral cat. 4 fijado en 00_criterios.md: >=25 menciones en >=5 docs."""
import json
from pathlib import Path
EXT = Path(__file__).resolve().parents[1]
c = json.load(open(EXT / 'work/citas.json'))
B = 'https://leyes.congreso.gob.pe/Documentos/'
PER = ['2021_2026', '2016_2021', '2011_2016']
def ley_urls(n):
    n = int(n); u = []
    if n < 30000: u.append(f'{B}Leyes/{n}.pdf')
    pers = PER if n >= 31300 else (['2016_2021', '2011_2016', '2021_2026'] if n >= 30600 else ['2011_2016', '2016_2021'])
    for p in pers: u.append(f'{B}{p}/ADLP/Normas_Legales/{n}-LEY.pdf')
    u.append(f'{B}ExpVirPal/Normas_Legales/{n}-LEY.pdf')
    if n >= 30000: u.append(f'{B}Leyes/{n}.pdf')
    for p in pers: u.append(f'{B}{p}/ADLP/Texto_Consolidado/{n}-TXM.pdf')
    u.append(f'{B}ExpVirPal/Texto_Consolidado/{n}-TXM.pdf')
    return u
def dl_urls(n):
    n = int(n); u = [f'{B}DecretosLegislativos/{n:05d}.pdf']
    if n >= 1450:
        y0 = 2019 if n < 1500 else 2020 if n < 1530 else 2022 if n < 1560 else 2023 if n < 1610 else 2024 if n < 1690 else 2025
        for y in [y0, y0 + 1, y0 - 1, y0 + 2]:
            per = '2021_2026' if y >= 2021 else '2016_2021'
            u.append(f'{B}{per}/Decretos/Legislativos/{y}/DL-{n}.pdf')
    return u
jobs, skipped = [], []
seen = set()
for x in c['notes']:
    if x['present_in']: continue
    k = (x['type'], x['number'])
    if x['type'] not in ('LEY', 'DL'): skipped.append({**x, 'category': 3, 'why': 'D.S./D.U.: sin fuente oficial permitida sin CAPTCHA/login (SPIJ requiere autenticación; El Peruano CAPTCHA)'}); continue
    seen.add(k)
    jid = ('C3-LEY-' if x['type'] == 'LEY' else 'C3-DL-') + x['number']
    jobs.append({'id': jid, 'category': 3, 'title': ('Ley N° ' if x['type'] == 'LEY' else 'Decreto Legislativo N° ') + x['number'],
                 'reason': f"citada en {x['notes']} notas de modificación/incorporación/derogación de {x['docs']} documentos del corpus",
                 'urls': ley_urls(x['number']) if x['type'] == 'LEY' else dl_urls(x['number']), 'meta': {'type': x['type'], 'number': x['number'], 'notes': x['notes'], 'docs': x['docs']}})
jobs = jobs[:500]
c4 = []
for x in c['mentions']:
    if x['present_in'] or x['mentions'] < 25 or x['docs'] < 5: continue
    k = (x['type'], x['number'])
    if k in seen: continue
    if x['type'] not in ('LEY', 'DL'): skipped.append({**x, 'category': 4, 'why': 'D.S./D.U.: sin fuente oficial permitida sin CAPTCHA/login'}); continue
    c4.append({'id': ('C4-LEY-' if x['type'] == 'LEY' else 'C4-DL-') + x['number'], 'category': 4,
               'title': ('Ley N° ' if x['type'] == 'LEY' else 'Decreto Legislativo N° ') + x['number'],
               'reason': f"{x['mentions']} menciones en {x['docs']} documentos del corpus y ausente",
               'urls': ley_urls(x['number']) if x['type'] == 'LEY' else dl_urls(x['number']), 'meta': {'type': x['type'], 'number': x['number'], 'mentions': x['mentions'], 'docs': x['docs']}})
c4 = c4[:80]
json.dump(jobs + c4, open(EXT / 'work/jobs_normas.json', 'w'), ensure_ascii=False, indent=0)
json.dump(skipped, open(EXT / 'work/skipped_normas.json', 'w'), ensure_ascii=False, indent=0)
print('cat3', len(jobs), 'cat4', len(c4), 'omitidas DS/DU', len(skipped))
