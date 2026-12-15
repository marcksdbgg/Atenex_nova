"""E4 paso 6 (para después del lote): tasas de citas erróneas por sistema y razón chats/Atenex. Sin red ni API.

Uso: python 06_analyze.py RESULTADOS.jsonl
RESULTADOS.jsonl = resultados del lote tal como los devuelve Message Batches (una línea por petición:
{"custom_id", "result": {"type": "succeeded", "message": {... "content": [{"type": "text", "text": "<json>"}]}}}).

Métricas (las mismas para los tres sistemas)
- error = no_respalda + articulo_equivocado; error estricto = error + respalda_parcialmente; sobre las peticiones con
  veredicto válido. Intervalo de Wilson al 95 %.
- Chats, además: error sobre citas decididas = (inexistentes deterministas + errores del juez) / (inexistentes + juzgadas).
- Estratos: atribución explícita de la norma (siguiente/anterior/misma/abreviatura; precisión del extractor 170/171 en la
  auditoría) frente a deducida (49/55); y fuentes recortadas.
- Razón chats/Atenex con intervalo log (Katz). Si Atenex tiene 0 errores se da la cota superior (regla de 3) y la razón
  mínima demostrable.
Salida: analysis.json (no existe hasta que haya resultados).
"""
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import E4, dump  # noqa: E402

ERR = {'no_respalda', 'articulo_equivocado'}
EXPLICIT = {'siguiente', 'anterior', 'misma', 'abreviatura'}


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(k / n, 4), round(max(0, c - h), 4), round(min(1, c + h), 4)]


def ratio(k1, n1, k2, n2):
    if k2 == 0:
        up = 3 / n2
        return {'atenex_zero_errors': True, 'atenex_upper95': round(up, 5),
                'min_demonstrable_ratio': round((wilson(k1, n1)[1]) / up, 1) if k1 else None}
    if k1 == 0:
        return None
    r = (k1 / n1) / (k2 / n2)
    se = math.sqrt(1 / k1 - 1 / n1 + 1 / k2 - 1 / n2)
    return [round(r, 2), round(r * math.exp(-1.96 * se), 2), round(r * math.exp(1.96 * se), 2)]


def main(path):
    meta = {json.loads(l)['custom_id']: json.loads(l) for l in open(E4 / 'requests_map.jsonl')}
    verdicts, problems = {}, Counter()
    for line in open(path):
        r = json.loads(line)
        res = r.get('result', {})
        if res.get('type') != 'succeeded':
            problems[res.get('type', 'missing')] += 1
            continue
        msg = res['message']
        if msg.get('stop_reason') == 'max_tokens':
            problems['max_tokens'] += 1
        text = ''.join(b.get('text', '') for b in msg.get('content', []) if b.get('type') == 'text')
        try:
            verdicts[r['custom_id']] = json.loads(text)['veredicto']
        except Exception:
            problems['unparsed'] += 1
    groups = defaultdict(Counter)
    for cid, v in verdicts.items():
        m = meta[cid]
        s = m['system']
        keys = [s]
        if s != 'ATX':
            keys.append(f"{s}:{'explicita' if m['how'] in EXPLICIT else 'deducida'}")
        else:
            keys.append(f"ATX:{m['source_kind']}")
        if m.get('truncated'):
            keys.append(f'{s}:recortada')
        for k in keys:
            groups[k][v] += 1
    stats = json.loads((E4 / 'resolve_stats.json').read_text())['by_system']
    out = {'problems': dict(problems), 'groups': {}}
    for g, c in sorted(groups.items()):
        n = sum(c.values())
        e = sum(c[x] for x in ERR)
        es = e + c['respalda_parcialmente']
        out['groups'][g] = {'n': n, 'verdicts': dict(c), 'error': wilson(e, n), 'error_estricto': wilson(es, n)}
    for s in ('GPT', 'CL'):
        inex = stats[s].get('inexistente', 0)
        g = out['groups'].get(s)
        if g:
            e = sum(g['verdicts'].get(x, 0) for x in ERR)
            out['groups'][s]['error_con_inexistentes'] = wilson(e + inex, g['n'] + inex)
    a = out['groups'].get('ATX')
    if a:
        ka = sum(a['verdicts'].get(x, 0) for x in ERR)
        out['ratios'] = {}
        for s in ('GPT', 'CL', 'GPT:explicita', 'CL:explicita'):
            g = out['groups'].get(s)
            if g:
                k = sum(g['verdicts'].get(x, 0) for x in ERR)
                out['ratios'][f'{s}/ATX'] = ratio(k, g['n'], ka, a['n'])
    dump(E4 / 'analysis.json', out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
