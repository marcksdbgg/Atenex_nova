"""E4 paso 4: resolución determinista de cada cita de los chats contra el índice estructural. Sin red ni API.

Estados
- resuelta: el índice tiene ese artículo de esa norma (incluidos los derogados con su nota de derogación).
- inexistente: la norma va pegada al artículo en la cita, está completa en el corpus, su segmento y numeración se
  revisaron a mano (VERIFIED) y el artículo no existe: número mayor que el último artículo de la norma, sufijo («-F») que no aparece en ningún
  encabezado del documento, o romano del Título Preliminar mayor que el último. Resultado determinista, sin juez.
- no_resoluble: norma fuera del índice o no identificada, norma incompleta, hueco del índice, rango largo, o
  numeración no comparable (LPAG: el corpus trae un texto con la numeración original de la Ley 27444 y no la del TUO
  2019 que citan los chats; Ley 30364: el corpus trae el TUO de 2020, renumerado, y solo se compara si la cita dice
  «TUO»), o norma deducida del contexto sin ese artículo.
Salida: resolved_chats.jsonl, resolve_stats.json, inexistentes.md.
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import E4, NORMS, doc_text, dump, load  # noqa: E402

# normas con segmento y numeración revisados a mano (muestra de artículos frente a lo que dicen los chats)
VERIFIED = {'CONST', 'CC', 'CP', 'CPC', 'CPP', 'LGS', 'DL1049', 'L26662', 'NLPT', 'NCPCO', 'L30364', 'LTV', 'DL1071',
            'CRPA', 'L27584'}
# solo se declara inexistente si la norma va pegada al artículo («art. 927 del Código Civil», «CC 927»); con la norma
# deducida del contexto la precisión del extractor baja al 89 % (auditoría) y el número suele ser de otra norma
EXPLICIT = {'siguiente', 'abreviatura'}
NOT_COMPARABLE = {'LPAG': 'el texto del corpus (rotulado TUO DS 006-2026-JUS) usa la numeración original de la Ley 27444 '
                          '(186 fin del procedimiento, 237-A caducidad); los chats citan la del TUO DS 004-2019-JUS'}
ROMAN = {'I': 1, 'V': 5, 'X': 10, 'L': 50}


def roman(s):
    t = 0
    for a, b in zip(s, s[1:] + ' '):
        t += -ROMAN[a] if b != ' ' and ROMAN.get(b, 0) > ROMAN[a] else ROMAN[a]
    return t


def resolve(c, index, summ):
    n, a = c['norm'], c['art']
    if c.get('range'):
        return 'no_resoluble', 'rango_largo'
    if n in NOT_COMPARABLE:
        return 'no_resoluble', 'numeracion_no_comparable'
    if n == 'L30364' and not re.search(r'TUO|Texto\s+[ÚU]nico', c['norm_raw'] + ' ' + c['claim']):
        return 'no_resoluble', 'numeracion_no_comparable'  # el corpus trae el TUO (DS 004-2020-MIMP), renumerado
    if n not in index:
        return 'no_resoluble', ('norma_no_identificada' if n in ('DESCONOCIDA', 'OTRA', 'RES', 'REGL', 'AP')
                                else 'norma_fuera_del_indice')
    if a in index[n]:
        return 'resuelta', ('derogado_en_bloque' if index[n][a].get('derogado_en_bloque') else '')
    s = summ[n]
    if c['how'] not in EXPLICIT:
        return 'no_resoluble', 'atribucion_no_explicita'
    if not (s['complete'] and n in VERIFIED):
        return 'no_resoluble', 'norma_incompleta' if not s['complete'] else 'norma_no_verificada'
    if a.startswith('TP-'):
        tps = [roman(k[3:]) for k in s['tp_articles']]
        if tps and roman(a[3:]) > max(tps) and sorted(tps) == list(range(1, max(tps) + 1)):
            return 'inexistente', f'TP mayor que el último ({len(tps)})'
        return 'no_resoluble', 'hueco_del_indice'
    base, _, suf = a.partition('-')
    base = int(base)
    if base > s['max_article']:
        return 'inexistente', f'número mayor que el último artículo ({s["max_article"]})'
    if suf and str(base) in index[n]:
        t = doc_text(s['doc'])
        if not re.search(rf'Art[íi]culo\s*{base}\s*[°º]?\s*[-–]?\s*{suf}\b', t):
            return 'inexistente', f'sufijo -{suf} sin encabezado en el documento'
        return 'no_resoluble', 'encabezado_no_detectado'
    return 'no_resoluble', 'hueco_del_indice'


def main():
    index, summ = load(E4 / 'index.json'), load(E4 / 'index_summary.json')
    cites = [json.loads(line) for line in open(E4 / 'citations_chats.jsonl')]
    stats = defaultdict(Counter)
    per_norm = defaultdict(Counter)
    inex = []
    with open(E4 / 'resolved_chats.jsonl', 'w') as fh:
        for c in cites:
            st, why = resolve(c, index, summ)
            c['status'], c['status_reason'] = st, why
            if st == 'resuelta':
                c['doc'] = summ[c['norm']]['doc']
                c['article_span'] = [index[c['norm']][c['art']]['start'], index[c['norm']][c['art']]['end']]
            fh.write(json.dumps(c, ensure_ascii=False) + '\n')
            stats[c['system']][st] += 1
            stats[c['system']][f'{st}:{why}'] += 1
            per_norm[(c['system'], c['norm'])][st] += 1
            if st == 'inexistente':
                inex.append(c)
    # resumen
    out = {'by_system': {}, 'by_norm': {}}
    for s, cnt in stats.items():
        tot = sum(v for k, v in cnt.items() if ':' not in k)
        out['by_system'][s] = {'citations': tot, **{k: v for k, v in sorted(cnt.items())},
                               'coverage_resolved': round(cnt['resuelta'] / tot, 4),
                               'coverage_decided': round((cnt['resuelta'] + cnt['inexistente']) / tot, 4)}
    for (s, n), cnt in sorted(per_norm.items(), key=lambda x: -sum(x[1].values())):
        out['by_norm'].setdefault(n, {})[s] = dict(cnt)
    dump(E4 / 'resolve_stats.json', out)
    # inexistentes.md
    lines = ['# Citas a artículos inexistentes (deterministas, sin juez)', '',
             'Generado por `04_resolve.py`. Una cita es inexistente si la norma está completa en el corpus, su numeración se '
             'revisó a mano y el artículo citado no existe (número mayor que el último, sufijo sin encabezado o romano del '
             'Título Preliminar fuera de rango). Revisión manual de cada caso en la columna «revisión» del README.', '',
             '| sistema | ítem | norma | artículo | motivo | cita | frase |', '|---|---|---|---|---|---|---|']
    for c in inex:
        frase = c['claim'][:260].replace('|', '/')
        lines.append(f"| {c['system']} | {c['item_id']} | {c['norm']} | {c['art']} | {c['status_reason']} | {c['raw']} | {frase} |")
    (E4 / 'inexistentes.md').write_text('\n'.join(lines) + '\n')
    for s, v in out['by_system'].items():
        print(s, json.dumps(v, ensure_ascii=False))
    print(len(inex), 'inexistentes')


if __name__ == '__main__':
    main()
