"""E4 paso 2: extractor determinista de citas (norma, artículo[, inciso]) en las justificaciones de los chats. Sin red ni API.

Entrada: responses/chats/CHAT-GPT-0__*.json y CHAT-CL-0__*.json (solo lectura).
Salida: citations_chats.jsonl (una línea por mención) y extract_stats.json.

Reglas
- Texto: desde la última línea «Respuesta: X» (en Claude.ai se descartan las líneas de estado previas); se quitan las
  etiquetas de fuente sueltas («+1», números de página).
- Artículo: «artículo 927», «art. 446.1», «arts. 200 y 201», «artículos 38, 43 y 44», «art. 2.24.f», «artículo 2,
  inciso 24, literal e)», «artículo 108-B», «artículo IV del Título Preliminar», «artículos 1 a 4» (rangos de hasta
  5 artículos se expanden; los mayores se marcan como rango), y la forma inversa «CC 927», «CP 20.2».
- Norma, por orden: (1) la que sigue al artículo («del Código Civil», «de la Ley N.º 26662», «CPP», «del mismo
  TUO»); (2) la última mencionada antes en la misma oración, salvo las que solo modifican («modificado por el D. Leg.
  1194»); (3) la norma mencionada más cerca antes de la cita en la respuesta: rótulo («Código Civil:»), párrafo
  anterior o cita previa (marcada como inferida). Una norma desconocida con nombre propio
  («del Reglamento General de los Registros Públicos») queda como OTRA y no se resuelve.
- Frase que sostiene: la línea donde aparece la cita; si la línea es un rótulo corto o acaba en «:», se añade la
  siguiente; si pasa de 700 caracteres, se recorta a la oración de la cita y la siguiente.
"""
import glob
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ABBR, BENCH, E4, NAME_ALIASES, NUMBERED, dump  # noqa: E402

SYSTEMS = {'CHAT-GPT-0': 'GPT', 'CHAT-CL-0': 'CL'}

# ------------------------------------------------------------------ normalización
NUMSIGN = re.compile(r'\b(?:N\.\s?[º°o]|N[º°]|Nro\.|nro\.|No\.)(?=\s*\d)')


def prep(text):
    starts = [m.start() for m in re.finditer(r'(?m)^\s*(?:Claude respondió:\s*)?Respuesta\s*:\s*[A-E]\b', text)]
    t = text[starts[-1]:] if starts else text
    t = re.sub(r'(?m)^\s*(?:\+\d+|\d{1,3}|ahora)\s*$', '', t)
    return NUMSIGN.sub(lambda m: ' ' * len(m.group(0)), t)  # misma longitud: los offsets se conservan


# ------------------------------------------------------------------ menciones de normas
NAME_RX = [(k, re.compile(rx.replace('C[óo]digo', '[Cc][óo]digo'))) for k, rx in NAME_ALIASES]
NUM_LEY = re.compile(r'\b(?:Ley|LEY|ley)\s+(?:Org[áa]nica\s+)?(\d{1,2}[\.\s]\d{3}|\d{3,5})\b')
NUM_DL = re.compile(r'(?:\bDecreto\s+Legislativo|\bD\.\s?Leg(?:islativo)?\.?|\bD\.\s?L\.|\bDL|\bDec\.\s?Leg\.)\s*(\d{2,4})\b')
NUM_DS = re.compile(r'(?:\bDecreto\s+Supremo|\bD\.\s?S\.|\bDS)\s*(\d{3}-\d{2,4}-[A-Z]{2,9})')
OTHER = re.compile(r'\b(?:Resoluci[óo]n|Res\.)\s+(?:de\s+)?(?:Superintendencia|SBS|Jefatural|Ministerial|Administrativa|del\s+\w+)?[^\n,;:]{0,40}?\d+-\d{4}[-/A-Z]*'
                   r'|\bReglamento\s+General\s+de\s+los\s+Registros\s+P[úu]blicos|\bRGRP\b|\bAcuerdo\s+Plenario[^\n,;:]{0,30}'
                   r'|\bReglamento\s+(?:de|del)\s+(?:la\s+|los\s+|las\s+)?[A-ZÁÉÍÓÚ][^\n,;:\.\(]{3,60}'
                   r'|\b(?:TUO|Texto\s+[ÚU]nico\s+Ordenado)\s+de\s+la\s+Ley\s+(?:de|del)\s+[A-ZÁÉÍÓÚ][^\n,;:\.\(]{2,40}'
                   r'|\b(?:Convenio|Convención|Pacto|Declaración|Tratado|Estatuto|Protocolo)\s+(?:de|sobre|Internacional|Universal|Americana|Interamericana)[^\n,;:\.]{0,60}|\bDUDH\b|\bPIDCP\b|\bPIDESC\b')
ABBR_RX = re.compile(r'(?<![\w.])(' + '|'.join(sorted((re.escape(a) for a in ABBR), key=len, reverse=True)) + r')(?![\w])')
MODIFIER = re.compile(r'(?:modificad[oa]s?|aprobad[oa]s?|incorporad[oa]s?|sustituid[oa]s?|derogad[oa]s?|introducid[oa]s?|'
                      r'reformad[oa]s?|añadid[oa]s?|agregad[oa]s?)\s+(?:por|mediante|con)\s+(?:el|la|los|las)?\s*'
                      r'(?:art[íi]culo\s+[\w\.]+\s+de\s+(?:el|la)?\s*)?$', re.I)


def norm_mentions(t):
    found = []
    for k, rx in NAME_RX:
        for m in rx.finditer(t):
            key = k
            if k == 'NCPCO' and re.search(r'anterior|derogad|28237', t[m.end():m.end() + 40]):
                key = 'CPCO04'
            found.append((m.start(), m.end(), key, m.group(0)))
    for rx, kind in ((NUM_LEY, 'LEY'), (NUM_DL, 'DL'), (NUM_DS, 'DS')):
        for m in rx.finditer(t):
            num = re.sub(r'[\.\s]', '', m.group(1)) if kind != 'DS' else m.group(1)
            found.append((m.start(), m.end(), NUMBERED.get((kind, num), f'{kind}-{num}'), m.group(0)))
    for m in OTHER.finditer(t):
        g = m.group(0)
        key = ('RGRP' if 'Registros Públicos' in g or g == 'RGRP' else 'AP' if g.startswith('Acuerdo') else
               'RES' if g.startswith('Res') else 'REGL' if g.startswith('Reglamento') else 'OTRA')
        found.append((m.start(), m.end(), key, g))
    for m in ABBR_RX.finditer(t):
        found.append((m.start(), m.end(), ABBR[m.group(1)], m.group(1)))
    # quitar solapes: gana el que empieza antes y, a igualdad, el más largo
    generic = lambda k: k in ('OTRA', 'RES', 'AP', 'REGL')
    found.sort(key=lambda x: (x[0], generic(x[2]), -(x[1] - x[0])))
    out, last_end = [], -1
    for f in found:
        if f[0] >= last_end:
            out.append(f); last_end = f[1]
        elif out and f[2] != out[-1][2] and f[1] > out[-1][1] and f[0] < out[-1][1]:
            continue
    res = []
    for s, e, k, raw in out:
        m = {'start': s, 'end': e, 'key': k, 'raw': raw, 'modifier': bool(MODIFIER.search(t[max(0, s - 70):s]))}
        if res:
            prev, gap = res[-1], t[res[-1]['end']:s]
            if prev['modifier'] and re.fullmatch(r'\s*(?:,|y|e)\s*(?:(?:el|la|los|las|por\s+(?:el|la))\s+)?', gap):
                m['modifier'] = True  # «modificado por la Ley 30111 y el D. Leg. 1243»
            if re.fullmatch(r'\s*\(\s*', gap) and not is_generic(prev['key']) and is_generic(k):
                m['key'], m['alias_of'] = prev['key'], raw  # «Reglamento de Inscripciones … (Res. 097-2013-SUNARP-SN)»
        res.append(m)
    return res


def is_generic(k):
    return k in ('OTRA', 'RES', 'AP', 'REGL') or bool(re.match(r'(?:LEY|DL|DS)-', k))


# ------------------------------------------------------------------ artículos
ART_KW = re.compile(r'(?<![\w])(?:[Aa]rt[íi]culos?|ART[ÍI]CULOS?|[Aa]rts?\.|[Aa]rt(?=\s+\d)|Norma(?=\s+[IVXL]+\s+del\s+T[íi]tulo\s+Preliminar))\s*')
NUM = re.compile(r'(\d{1,4})(?:\s*[°º])?(?:\s*[-–]\s*([A-Z])(?![\w]))?((?:\.\d{1,3})*(?:\.[a-z](?![\w]))?)')
ROMAN = re.compile(r'([IVXL]{1,6})(?=\s+(?:del\s+)?(?:T[íi]tulo\s+Preliminar|T\.\s?P\.|TP)\b)')
TP_TAIL = re.compile(r'\s+(?:del\s+)?(?:T[íi]tulo\s+Preliminar|T\.\s?P\.|TP)\b')
INC = re.compile(r'\s*,?\s*(?:primer|segundo|tercer|cuarto|quinto|sexto|[úu]ltimo|pen[úu]ltimo)\s+p[áa]rrafo(?:\s*\))?'
                 r'|\s*,?\s*(?:\(?\s*)?(?:incisos?|inc\.|numeral(?:es)?|num\.|literal(?:es)?|lit\.|apartado|p[áa]rrafo|ordinal)'
                 r'\s*(?:[\dIVXL]+(?:\.\d+)*[°º]?|[a-zñ](?:\.\d+)*\)?|primero|segundo|tercero|final|último)\)?(?:\s*\))?'
                 r'(?:\s*(?:,|\by\b|\be\b|\bo\b)\s*(?:[a-zñ]\)|\d{1,2}(?:\.\d+)*\)?(?=\s*(?:,|\by\b|del|de\s+la|\)|:))))*')
SEP = re.compile(r'\s*(?:,\s*(?:y|e|o)?|;|\by\b|\be\b|\bo\b|\bu\b|así como)\s*(?:(?:el|los|del|al|en\s+el)\s+)?(?:(?:art[íi]culos?|arts?\.)\s*)?(?=\d)')
RANGE = re.compile(r'\s*(?:al|a|hasta(?:\s+el)?|–|-)\s*(?=\d)')
SIGUIENTES = re.compile(r'\s*(?:y\s+(?:siguientes|ss\.?)|ss\.|et\s+seq\.?)')
REVERSE = re.compile(r'(?<![\w.])(CC|CP|CPC|CPP|NCPP|LGS|NLPT|LPAG|Const\.)\s+(?:art\.\s*)?(\d{1,4})((?:\.\d{1,3})*(?:\.[a-z](?![\w]))?)(?![\w/])')
FOLLOW_PREFIX = re.compile(r'\s*,?\s*(?:(?:del|de\s+la|de\s+los|de\s+las|de|en\s+el|en\s+la|en|según\s+el)\s+)?'
                           r'(?:(?:actual|vigente|citad[oa]|referid[oa]|nuevo)\s+)?'
                           r'(?:(?:TUO|T\.U\.O\.|Texto\s+[ÚU]nico\s+Ordenado)\s+(?:de\s+la|del|de)\s+)?')
SAME = re.compile(r'\s*,?\s*(?:del|de\s+la|de\s+este|de\s+esta|de\s+dicho|de\s+dicha|de\s+ese|de\s+esa|de\s+su|en\s+el|en\s+la)?\s*'
                  r'(?:mism[oa]\s+(?i:código|cuerpo(?:\s+legal|\s+normativo)?|TUO|ley|decreto(?:\s+legislativo)?|norma|texto|reglamento|constitución)'
                  r'|código|ley|norma|decreto(?:\s+legislativo)?|reglamento|TUO|cuerpo\s+(?:legal|normativo)|texto\s+(?:único|legal))\b'
                  r'(?!\s+(?:de\s+la|del|de|sobre)\s+[A-ZÁÉÍÓÚ\d])(?!\s+[A-ZÁÉÍÓÚ\d])')
GENERIC_WORDS = {'Ley', 'Código', 'Reglamento', 'Convención', 'Convenio', 'Constitución', 'Decreto', 'Texto', 'Estatuto',
                 'Pacto', 'Declaración', 'TUO', 'Norma'}
UNKNOWN_PROPER = re.compile(r'\s*,?\s*(?:del|de\s+la|de\s+los|de\s+las)\s+((?:[A-ZÁÉÍÓÚ][\wáéíóúñ\.]*\s*(?:de\s+(?:la\s+|los\s+|las\s+)?|del\s+|y\s+)?){1,7})')


def parse_spec(t, i):
    """Lee la lista de artículos a partir de i. Devuelve (items, fin)."""
    items, pos = [], i
    while True:
        m = ROMAN.match(t, pos)
        if m:
            tp = TP_TAIL.match(t, m.end())
            items.append({'art': f'TP-{m.group(1)}', 'sub': '', 'inciso': ''})
            pos = tp.end()
        else:
            m = NUM.match(t, pos)
            if not m:
                break
            n = int(m.group(1))
            art = f'{n}-{m.group(2)}' if m.group(2) else str(n)
            item = {'art': art, 'sub': m.group(3) or '', 'inciso': ''}
            pos = m.end()
            r = RANGE.match(t, pos)
            if r:
                m2 = NUM.match(t, r.end())
                if m2 and not m.group(2) and int(m2.group(1)) > n:
                    item['range_end'] = int(m2.group(1))
                    pos = m2.end()
            tp = TP_TAIL.match(t, pos)
            if tp and n < 15 and False:
                pos = tp.end()
            items.append(item)
        incs = []
        while True:
            mi = INC.match(t, pos)
            if not mi or not mi.group(0).strip():
                break
            incs.append(mi.group(0).strip(' ,')); pos = mi.end()
        if incs:
            items[-1]['inciso'] = ' '.join(incs)
        s = SIGUIENTES.match(t, pos)
        if s:
            items[-1]['siguientes'] = True; pos = s.end()
        sp = SEP.match(t, pos)
        if sp:
            pos = sp.end()
            continue
        break
    return items, pos


def sentence_bounds(t, i):
    a = max(t.rfind('\n', 0, i), max((m.end() for m in re.finditer(r'[\.\?!]\s+(?=[A-ZÁÉÍÓÚ¿«“])', t[:i])), default=0) - 1)
    b_nl = t.find('\n', i)
    m = re.compile(r'[\.\?!](?=\s+[A-ZÁÉÍÓÚ¿«“]|\s*$)').search(t, i)
    b = min(x for x in (b_nl if b_nl >= 0 else len(t), m.end() if m else len(t)))
    return a + 1, b


def claim_text(t, i):
    ls = t.rfind('\n', 0, i) + 1
    le = t.find('\n', i)
    le = len(t) if le < 0 else le
    line = t[ls:le].strip()
    if len(line) < 90 or line.endswith(':'):
        nxt = t[le:].lstrip('\n')
        nl = nxt.find('\n')
        line = (line + ' ' + (nxt[:nl] if nl >= 0 else nxt).strip()).strip()
    if len(line) > 700:
        a, b = sentence_bounds(t, i)
        m = re.compile(r'[\.\?!](?=\s+[A-ZÁÉÍÓÚ¿«“]|\s*$)').search(t, b + 1)
        line = t[a:m.end() if m and m.end() - a < 900 else b].strip()
    return re.sub(r'\s+', ' ', line)


def attach_norm(t, spec_start, spec_end, mentions, last_cited):
    nxt = [m for m in mentions if m['start'] >= spec_end and not m['modifier']]
    p = FOLLOW_PREFIX.match(t, spec_end).end()
    if nxt and nxt[0]['start'] <= p + 1 and nxt[0]['end'] > p:
        return nxt[0]['key'], 'siguiente', nxt[0]['raw']
    par = re.compile(r'\s*,?\s*\(\s*').match(t, spec_end)
    if par:
        if nxt and nxt[0]['start'] == par.end():  # «art. 446 (CPP)»
            return nxt[0]['key'], 'siguiente', nxt[0]['raw']
        close = t.find(')', par.end())
        if 0 <= close - par.end() <= 80:
            p = FOLLOW_PREFIX.match(t, close + 1).end()
            if nxt and nxt[0]['start'] <= p + 1 and nxt[0]['end'] > p:
                return nxt[0]['key'], 'siguiente', nxt[0]['raw']
    prev = [m for m in mentions if m['start'] < spec_start and not m['modifier'] and m['key'] != 'AP']
    sm = SAME.match(t, spec_end)
    um = UNKNOWN_PROPER.match(t, spec_end)
    words = um.group(1).split() if um else []
    if um and len(words) == 1 and words[0].strip('.') in GENERIC_WORDS:
        sm = um  # «del Código», «de la Ley» en mayúscula: remite a la norma del contexto
    if sm and sm.group(0).strip():
        return (prev[-1]['key'] if prev else 'DESCONOCIDA'), 'misma', sm.group(0).strip()
    if um and not re.match(r'(?:T[íi]tulo|Libro|Cap[íi]tulo|Secci[óo]n|Pleno|Corte|Tribunal|Sala|Juez|Fiscal|Estado|Per[úu])\b', um.group(1)):
        return 'OTRA', 'siguiente', um.group(1).strip()
    a, _ = sentence_bounds(t, spec_start)
    if prev and prev[-1]['start'] >= a:
        return prev[-1]['key'], 'anterior', prev[-1]['raw']
    if prev:  # la norma más cercana antes de la cita, en cualquier parte de la respuesta (rótulo, párrafo anterior)
        return prev[-1]['key'], 'inferida', prev[-1]['raw']
    return 'DESCONOCIDA', 'ninguna', ''


def extract(text):
    t = prep(text)
    mentions = norm_mentions(t)
    cites, last_cited, spans = [], None, []
    events = [(m.start(), 'art', m) for m in ART_KW.finditer(t)] + [(m.start(), 'rev', m) for m in REVERSE.finditer(t)]
    events.sort(key=lambda x: x[0])
    for pos, kind, m in events:
        if any(s <= pos < e for s, e in spans):
            continue
        if kind == 'art':
            items, end = parse_spec(t, m.end())
            if not items:
                continue
            norm, how, raw_norm = attach_norm(t, m.start(), end, mentions, last_cited)
            spans.append((m.start(), end))
            raw = t[m.start():end].strip()
        else:
            n = int(m.group(2))
            if 1900 <= n <= 2030 and m.group(1) != 'CC' or (m.group(1) == 'CC' and n in (1936, 1984)):
                continue
            norm, how, raw_norm = ABBR.get(m.group(1), m.group(1)), 'abreviatura', m.group(1)
            items = [{'art': str(n), 'sub': m.group(3) or '', 'inciso': ''}]
            spans.append((m.start(), m.end()))
            raw = m.group(0)
        if norm not in ('OTRA', 'DESCONOCIDA', 'RES', 'AP'):
            last_cited = norm
        claim = claim_text(t, pos)
        for it in items:
            arts = [it['art']]
            if it.get('range_end'):
                n0 = int(it['art'])
                arts = [str(x) for x in range(n0, it['range_end'] + 1)] if it['range_end'] - n0 <= 4 else [it['art']]
            for a in arts:
                cites.append({'norm': norm, 'art': a, 'sub': it['sub'], 'inciso': it['inciso'],
                              'range': bool(it.get('range_end')) and len(arts) == 1,
                              'how': how, 'norm_raw': raw_norm, 'raw': re.sub(r'\s+', ' ', raw), 'offset': pos,
                              'claim': claim})
    return cites, t


def main():
    out, stats = [], Counter()
    by_norm = {s: Counter() for s in SYSTEMS.values()}
    resp_with = Counter()
    for cond, sysname in SYSTEMS.items():
        for f in sorted(glob.glob(str(BENCH / f'responses/chats/{cond}__*.json'))):
            import json
            r = json.loads(Path(f).read_bytes())
            cites, _ = extract(r.get('text') or '')
            stats[f'{sysname}_responses'] += 1
            if cites:
                resp_with[sysname] += 1
            for k, c in enumerate(cites):
                c.update({'id': f'{sysname}|{r["case_id"]}|{k}', 'system': sysname, 'item_id': r['case_id']})
                out.append(c)
                by_norm[sysname][c['norm']] += 1
                stats[f'{sysname}_citations'] += 1
                stats[f'{sysname}_how_{c["how"]}'] += 1
    with open(E4 / 'citations_chats.jsonl', 'w') as fh:
        for c in out:
            fh.write(__import__('json').dumps(c, ensure_ascii=False) + '\n')
    dump(E4 / 'extract_stats.json', {'stats': dict(stats), 'responses_with_citations': dict(resp_with),
                                      'by_norm': {s: dict(c.most_common()) for s, c in by_norm.items()}})
    print(dict(stats)); print(dict(resp_with))
    for s, c in by_norm.items():
        print(s, c.most_common(45))


if __name__ == '__main__':
    main()
