"""corpus-ext (copia adaptada de experimentos/e4/01_index.py; solo cambian el import y las rutas de salida). E4 paso 1: índice estructural (norma, artículo) -> texto del artículo, sobre el corpus en caché. Sin red ni API.

Método
- Cada documento se reconstruye superponiendo sus pasajes por offsets (ventanas de ~1 200 caracteres, solape de 200).
- Encabezados: «Artículo N.-», «Artículo N°.-», «ARTÍCULO N.», «Art. N.-», «Artículo N-A.-», «Artículo 2°-A:», al inicio de
  línea (se admiten comillas o asterisco delante, como en los artículos modificados). Se descartan los encabezados de
  normas modificatorias transcritas («Artículo 875.- Se agrega…», «Modifícase…»). Los romanos («Artículo IV.-») se
  guardan como Título Preliminar (TP-IV).
- Segmentos: la numeración vuelve a «Artículo 1» cuando empieza otra norma dentro del documento (decreto aprobatorio,
  reglamento, texto anterior). Se elige el primer segmento con al menos 4 encabezados cuyo artículo 1 no sea el de un
  decreto aprobatorio («Apruébase…», «el presente decreto supremo») ni el de un reglamento (salvo que la norma buscada
  sea un reglamento). Se excluyen las líneas de índice con puntos guía («Artículo 200 ......... 163»).
- Dentro del segmento se queda la subsecuencia estrictamente creciente más larga de (número, letra) (descarta citas
  internas y notas con el texto anterior que parecen encabezados). Un encabezado repetido (texto vigente y texto
  anterior) queda dentro del artículo, porque el artículo llega hasta el siguiente encabezado aceptado.
- El artículo va desde su encabezado hasta el siguiente encabezado aceptado (el último, hasta el final del segmento o
  un máximo de 8 000 caracteres).
- Artículos derogados en bloque («(*) Artículos 1055 al 1090.- Derogados por …») se registran con la nota de derogación.
- Cola atípica: un salto de más de 30 números seguido de pocos encabezados (menos de 15 o del 10 %) se descarta: son
  artículos de otra norma citados o modificados (p. ej., los del Código Penal dentro de la Ley 30364). También se
  descartan los pocos encabezados que siguen a las disposiciones finales cuando la numeración salta (artículos de otra
  norma transcritos); si es consecutiva se conservan (el Título Final del Código Civil, arts. 2112-2122).
- Completitud: cobertura de los números base 1..máx; «completa» si falta como mucho el 2 %, ningún hueco supera 10
  números seguidos (capítulos derogados sin encabezado), tras el último artículo vienen las disposiciones finales o el
  fin del segmento, y, cuando el índice del propio documento («Artículos 361 al 385») da un máximo, no supera al hallado
  (puede ser menor si se incorporaron artículos al final, como los 841-847 del CPC).
Salida: index.json (artículos con offsets y pasajes), index_summary.json (por norma) e index_texts.json (texto bruto).
"""
import bisect
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common_v2 import E4, NORMS, doc_passages, doc_text, dump  # noqa: E402  (v2: corpus-v2 y catálogo ampliado)

HDR = re.compile(r'(?m)^[ \t“"\'«(\*]*(?:ART[ÍI]CULO|Art[íi]culo|Art\.)\s*(\d{1,4}|[IVXL]{1,6})\s*[°º]?\s*'
                 r'(?:[-–]\s*([A-Z])\b)?\s*[°º]?\s*(\.\s*[-–—]|[-–—]|\.|:)(?![ \t]*\.{2,}|[ \t]*…)')
APPROVAL = re.compile(r'(?i)apru[ée]b|aprobaci[óo]n|aprobar\b|el presente decreto supremo')
REGLAMENTO = re.compile(r'(?i)objeto del reglamento|el presente reglamento')
REGLAMENTOS = {'RL27157', 'RIRP'}
TOC = re.compile(r'Art[íi]culos?\s*(\d{1,4})\s*(?:al|a|-)\s*(\d{1,4})')
ENDSEG = re.compile(r'(?m)^\s*(?:DISPOSICI[ÓO]N(?:ES)?\s*(?:COMPLEMENTARIA|FINAL|TRANSITORIA|DEROGATORIA)|Disposiciones\s*'
                    r'(?:Complementarias|Finales|Transitorias))')
MODIFYING = re.compile(r'\s*[“"]?\s*(?:Modif[íi]c(?:ase|anse|u[ée]se)|Incorp[óo]r(?:ase|anse|ese)|Der[óo]g(?:ase|anse|uese)|'
                       r'Sustit[úu]y(?:ase|anse|ese)|Agr[ée]g(?:ase|uese)|Ampl[íi]ase|Se\s+(?:agrega|modifica|incorpora|deroga|sustituye))\b')
PROMULGA = re.compile(r'Prom[úu]lg[ua]e?se|Apru[ée]base')
GROUP = re.compile(r'Art[íi]culos\s*(\d{1,4})\s*[°º]?\s*(?:al|a|y)\s*(\d{1,4})\s*[°º]?\s*[\.\-–:]*\s*(?:\(\*\)\s*)?'
                   r'(?:Art[íi]culos\s+)?\(?\s*Derogad', re.I)
MAX_LAST = 8000
# segmento elegido cuando no es el más largo (0 = primero)
SEGMENT = {}


def lnds(seq):
    """Índices de la subsecuencia estrictamente creciente más larga (patience sorting con reconstrucción)."""
    tails, tails_i, prev = [], [], [-1] * len(seq)
    for i, x in enumerate(seq):
        j = bisect.bisect_left(tails, x)
        if j < len(tails) and tails[j] == x:
            continue  # mismo número repetido (nota con el texto anterior, índice): se queda el primero
        if j == len(tails):
            tails.append(x); tails_i.append(i)
        else:
            tails[j] = x; tails_i[j] = i
        prev[i] = tails_i[j - 1] if j else -1
    out, i = [], tails_i[-1] if tails_i else -1
    while i >= 0:
        out.append(i); i = prev[i]
    return out[::-1]


def roman(s):
    v = {'I': 1, 'V': 5, 'X': 10, 'L': 50}
    t = 0
    for a, b in zip(s, s[1:] + ' '):
        t += -v[a] if b != ' ' and v.get(b, 0) > v[a] else v[a]
    return t


def build(norm, doc):
    t = doc_text(doc)
    arabic, romans = [], []
    for m in HDR.finditer(t):
        n = m.group(1)
        if MODIFYING.match(t, m.end()) or PROMULGA.search(t, m.end(), m.end() + 60):
            continue  # artículo de una norma modificatoria o del decreto que promulga el código, no de la propia norma
        if n.isdigit():
            arabic.append((m.start(), int(n), m.group(2)))
        else:
            romans.append((m.start(), n))
    segs, cur = [], []
    for h in arabic:
        if cur and h[1] == 1 and not h[2] and len(cur) >= 2:  # «Artículo 1» de otra norma: nuevo segmento
            segs.append(cur); cur = []
        cur.append(h)
    if cur:
        segs.append(cur)
    if not segs:
        return None
    si = SEGMENT.get(norm)
    if si is not None and si < len(segs):
        seg = segs[si]
    else:  # la primera norma del documento que no sea un decreto aprobatorio ni un reglamento
        cands = [s for s in segs if len(s) >= 4 and not APPROVAL.search(t[s[0][0]:s[0][0] + 300])
                 and (norm in REGLAMENTOS or not REGLAMENTO.search(t[s[0][0]:s[0][0] + 300]))]
        seg = cands[0] if cands else max(segs, key=len)
    seg_end = segs[segs.index(seg) + 1][0][0] if segs.index(seg) + 1 < len(segs) else len(t)
    keep = [seg[i] for i in lnds([(h[1], h[2] or '') for h in seg])]
    # cola atípica: un salto de más de 30 números seguido de pocos encabezados son citas internas (p. ej. artículos
    # del Código Penal que una ley modifica), no la propia norma
    for k in range(1, len(keep)):
        if keep[k][1] - keep[k - 1][1] > 30 and len(keep) - k < max(15, 0.1 * len(keep)):
            keep = keep[:k]
            break
    # tras las disposiciones finales solo quedan artículos de otras normas transcritas (p. ej., los del Código Civil
    # que modifica el CPC): se corta si lo que sigue es poco
    if len(keep) > 10:
        m = ENDSEG.search(t, keep[len(keep) // 2][0])
        if m:
            k = next((i for i, h in enumerate(keep) if h[0] > m.start()), len(keep))
            if 0 < k < len(keep) and keep[k][1] - keep[k - 1][1] > 1 and len(keep) - k < max(15, 0.1 * len(keep)):
                keep = keep[:k]
    # artículos
    arts, order = {}, []
    for k, h in enumerate(keep):
        key = f'{h[1]}-{h[2]}' if h[2] else str(h[1])
        nxt = keep[k + 1][0] if k + 1 < len(keep) else None
        if nxt is None:
            m = ENDSEG.search(t, h[0] + 20, seg_end)
            nxt = min(m.start() if m else seg_end, seg_end, h[0] + MAX_LAST)
        if order and order[-1] == key:  # texto vigente + texto anterior del mismo número
            arts[key]['end'] = nxt
            arts[key]['versions'] += 1
            continue
        arts[key] = {'start': h[0], 'end': nxt, 'versions': 1}
        order.append(key)
    # artículos derogados en bloque: «(*) Artículos 1055 al 1090.- Derogados por …»
    for m in GROUP.finditer(t, keep[0][0], seg_end):
        a, b = int(m.group(1)), int(m.group(2))
        if a <= b <= a + 200:
            for n in range(a, b + 1):
                arts.setdefault(str(n), {'start': m.start(), 'end': min(m.end() + 200, seg_end), 'versions': 1,
                                         'derogado_en_bloque': True})
    # Título Preliminar: romanos antes del artículo 3 aceptado (hasta 40 000 caracteres antes del primer encabezado)
    s0 = next((h[0] for h in keep if h[1] >= 3), keep[0][0])  # el TP va antes de los primeros artículos
    tp = [r for r in romans if keep[0][0] - 40000 <= r[0] < s0]
    if tp:
        chain = [tp[i] for i in lnds([roman(r[1]) for r in tp])]
        for k, r in enumerate(chain):
            nxt = chain[k + 1][0] if k + 1 < len(chain) else min((h[0] for h in keep if h[0] > r[0]), default=s0)
            key = f'TP-{r[1]}'
            if key not in arts:
                arts[key] = {'start': r[0], 'end': min(nxt, r[0] + MAX_LAST), 'versions': 1}
    # pasajes que cubren cada artículo
    ps = doc_passages()[doc]
    starts = [p[0] for p in ps]
    for a in arts.values():
        i = max(0, bisect.bisect_right(starts, a['start']) - 1)
        pids = []
        while i < len(ps) and ps[i][0] < a['end']:
            if ps[i][1] > a['start']:
                pids.append(ps[i][2])
            i += 1
        a['passages'] = pids
        a['chars'] = a['end'] - a['start']
    bases = sorted({int(k.split('-')[0]) for k in arts if not k.startswith('TP-')})
    mx = bases[-1]
    missing = sorted(set(range(1, mx + 1)) - set(bases))
    runs, run = [], []
    for x in missing:
        if run and x != run[-1] + 1:
            runs.append(run); run = []
        run.append(x)
    if run:
        runs.append(run)
    toc = [int(b) for a, b in TOC.findall(t[:s0]) if int(b) >= int(a)]
    toc_max = max(toc) if toc else None
    coverage = 1 - len(missing) / mx
    last = max((a for k, a in arts.items() if not k.startswith('TP-')), key=lambda a: a['start'])
    tail_ok = bool(ENDSEG.search(t, last['start'], min(len(t), last['start'] + MAX_LAST + 2000))) or last['end'] >= seg_end - 3000
    complete = (coverage >= 0.98 and all(len(r) <= 10 for r in runs) and (toc_max is None or toc_max <= mx) and tail_ok)
    summary = {'doc': doc, 'segments': [[s[0][1], max(x[1] for x in s), len(s)] for s in segs],
               'segment_chosen': segs.index(seg), 'n_articles': len(arts), 'max_article': mx, 'toc_max': toc_max,
               'missing_base_numbers': missing[:60], 'n_missing': len(missing), 'coverage': round(coverage, 4),
               'longest_gap': max((len(r) for r in runs), default=0), 'tail_ok': tail_ok, 'complete': complete,
               'suffix_articles': sorted(k for k in arts if '-' in k and not k.startswith('TP-'))[:80],
               'tp_articles': sorted((k for k in arts if k.startswith('TP-')), key=lambda k: roman(k[3:]))}
    return arts, summary


def main():
    index, summ, texts = {}, {}, {}
    for norm, (name, docs) in NORMS.items():
        best = None
        for doc in docs:
            r = build(norm, doc)
            if r and (best is None or (r[1]['complete'], r[1]['n_articles']) > (best[1]['complete'], best[1]['n_articles'])):
                best = r
        if not best:
            continue
        arts, s = best
        s['name'] = name
        s['candidates'] = docs
        index[norm] = arts
        summ[norm] = s
        t = doc_text(s['doc'])
        texts[norm] = {k: t[a['start']:a['end']] for k, a in arts.items()}
        print(f"{norm:8s} {s['doc']:32s} arts={s['n_articles']:5d} max={s['max_article']:5d} toc={s['toc_max']} "
              f"falta={s['n_missing']:3d} gap={s['longest_gap']:3d} completa={s['complete']}")
    dump(E4 / 'index-v2.json', index)
    dump(E4 / 'index_summary-v2.json', summ)
    dump(E4 / 'index_texts-v2.json', texts)


if __name__ == '__main__':
    main()
