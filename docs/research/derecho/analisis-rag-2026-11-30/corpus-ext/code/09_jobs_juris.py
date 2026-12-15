"""Cat. 1: trabajos de descarga a partir de los rastreos de listados oficiales del PJ (work/crawl_pj_*.json).
Reglas (fijadas antes de ver resultados, ver 00_criterios.md): se incluyen todos los PDF enlazados en
 - Jurisprudencia sistematizada > Acuerdos Plenarios (penal, laboral, laboral-previsional, constitucional)
 - Jurisprudencia sistematizada > Ejecutorias vinculantes (penal, sentencias plenarias, plenos casatorios civiles, laboral,
   previsional, constitucional, contencioso administrativo)
 - Sala Penal Permanente > Acuerdos plenarios y sentencias vinculantes (por año)
 - CIJ > Plenos jurisdiccionales (por año): solo carpetas/páginas de plenos NACIONALES y SUPREMOS (se excluyen distritales,
   regionales y de corte superior).
Se excluyen enlaces de plantilla del pie/cabecera del portal (patrón de nombre: boletín, política, manual, tríptico...), PDFs ya descargados en exams-corpus-v1 (misma clave wcm) y
cualquier título/URL con patrón de examen. Orden de prioridad: AP penales y sentencias plenarias > plenos casatorios >
ejecutorias/precedentes > plenos supremos > plenos nacionales. Tope 700."""
import collections, hashlib, json, re, urllib.parse
from pathlib import Path
EXT = Path(__file__).resolve().parents[1]
R = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico')
def key(u):
    p = urllib.parse.urlsplit(u).path
    m = re.search(r'/wps/wcm/connect/([0-9a-f]{32})/', p)
    return m.group(1) if m else p.lower()
old = set()
for f in [R / 'experiments/exams-corpus-v1/manifest.json', R / 'experiments/aj08-corpus-v1/manifest.json']:
    m = json.load(open(f))
    for d in m['documents']:
        for k in ('url', 'final_url', 'source_url'):
            if d.get(k): old.add(key(d[k]))
pdfs, pagecount = [], collections.Counter()
for f in ('crawl_pj_juris.json', 'crawl_pj_plenos.json'):
    if not (EXT / 'work' / f).exists(): print('falta', f); continue
    d = json.load(open(EXT / 'work' / f))
    for x in d['pdfs']: pagecount[key(x['url'])] += 0
    # frecuencia por página: se recalcula a partir de los contextos guardados (una entrada por URL y página de origen)
    pdfs += [dict(x, crawl=f) for x in d['pdfs']]
# plantilla: mismo PDF enlazado desde muchas páginas. El rastreo guarda la primera página; se marca plantilla por nombre.
TEMPLATE = re.compile(r'boletin\.pdf|POLITICA|MANUAL|TRIPTICO|/FAD\.pdf|Proteccion\s*de\s*Datos|ProteccionDatos|Reglamento.*Organizacion|antisoborno|PASO\+A\+PASO', re.I)
def section(page, extra=''):
    p = urllib.parse.unquote(page)
    if 'SentenciasPlenarias' in p or '/as_sentencias_vinculantes/' in p: return (0, 'sentencias plenarias / ejecutorias vinculantes penales (SPP)')
    if 'as_AcuerdosPlenariosenMateriaPenal' in p or '_spp/as_acuerdos_plenarios' in p: return (0, 'acuerdos plenarios penales')
    if 'PlenosCasatorios' in p: return (1, 'plenos casatorios civiles')
    if '/as_ejecutorias_vinculantes/' in p: return (2, 'ejecutorias / precedentes vinculantes ' + p.split('/as_ejecutorias_vinculantes/')[1].split('/')[0][3:])
    if '/as_acuerdos_plenarios/as_AcuerdosPlenarios' in p: return (2, 'acuerdos plenarios ' + p.split('/as_acuerdos_plenarios/')[1].split('/')[0][3:])
    if '/as_plenos_jurisdiccionales/' in p:
        rest = p.split('/as_plenos_jurisdiccionales/', 1)[1]
        if not rest.strip('/'): return None      # página raíz: normativa sobre plenos (art. 116 LOPJ, ROF), no plenos
        low = (rest + ' ' + urllib.parse.unquote_plus(extra)).lower()
        if re.search(r'distrit|regional|superior', low): return None
        if 'suprem' in low: return (3, 'plenos jurisdiccionales supremos')
        if 'nacional' in low: return (4, 'plenos jurisdiccionales nacionales')
        return None
    return None
jobs, seen, skipped = [], set(), collections.Counter()
for x in pdfs:
    k = key(x['url']); s = section(x['page'], (x.get('anchor') or '') + ' ' + x['url'].rsplit('/', 1)[-1])
    if s is None: skipped['fuera de las secciones del criterio'] += 1; continue
    if TEMPLATE.search(urllib.parse.unquote(x['url'])): skipped['enlace de plantilla'] += 1; continue
    if k in seen: skipped['duplicado (misma clave wcm)'] += 1; continue
    if k in old: skipped['ya descargado en exams-corpus-v1/aj08'] += 1; seen.add(k); continue
    seen.add(k)
    fn = urllib.parse.unquote_plus(urllib.parse.urlsplit(x['url']).path.rsplit('/', 1)[-1])
    ctx = re.sub(r'<[^>]*>?|\S*AJPERES\S*|[^\s]*\.(?:gif|jpg|jpeg|png)\S*', ' ', x.get('context', ''))
    ctx = ' '.join(ctx.split())[-220:]
    anchor = x.get('anchor') if x.get('anchor') and len(x.get('anchor')) > 12 else ''
    slug = re.sub(r'[^A-Za-z0-9]+', '-', re.sub(r'\.pdf$', '', fn, flags=re.I)).strip('-')[:40]
    jid = f"C1-{slug}-{hashlib.sha1(k.encode()).hexdigest()[:6]}"
    jobs.append({'id': jid, 'category': 1, 'priority': s[0], 'section': s[1], 'title': (anchor or fn) + f' [{s[1]}]',
                 'reason': f'PDF enlazado en el listado oficial del PJ ({s[1]})', 'urls': [x['url'].replace('&amp;', '&')],
                 'meta': {'listing_page': x['page'], 'anchor': x.get('anchor'), 'context': ctx, 'file_name': fn}})
jobs.sort(key=lambda j: j['priority'])
cap = jobs[:700]
json.dump(cap, open(EXT / 'work/jobs_juris.json', 'w'), ensure_ascii=False, indent=0)
print('trabajos', len(jobs), 'tope', len(cap), dict(skipped), collections.Counter(j['section'].split(' ')[0] + ' ' + j['section'].split(' ')[1] for j in cap))
