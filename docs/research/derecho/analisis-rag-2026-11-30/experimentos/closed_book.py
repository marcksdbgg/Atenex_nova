"""E1 / E2: libro cerrado sobre la mitad sorteada (212 ítems) del benchmark de exámenes, mismo prompt que SONNET-0.

E1 = claude-sonnet-5-5 con esfuerzo high (¿razona?); E2 = claude-opus-5-5 con esfuerzo medium.
Solo biblioteca estándar. La clave se lee de ~/.config/atenex/anthropic.env y nunca se imprime.
Lectura sola sobre Atenex-juridico/; todo lo escrito queda en esta carpeta.

  python3 closed_book.py pilot  E1 5      # API estándar, n ítems, mide tokens y coste
  python3 closed_book.py submit E1 [N]    # Message Batches (N = submuestra fija, opcional)
  python3 closed_book.py collect E1
  python3 closed_book.py score            # tabla pareada con ATX, S0, GPT, CL
"""
import json, os, re, sys, time, urllib.request, urllib.error, random
from pathlib import Path

B = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/exams-benchmark-v1')
HERE = Path(__file__).resolve().parent
MASTER = HERE.parent / 'forense/master.json'
API = 'https://api.anthropic.com/v1'
CONF = {
    'E1': {'model': 'claude-sonnet-5-5', 'effort': 'high', 'max_tokens': 32000, 'price': (2.0, 10.0)},
    'E2': {'model': 'claude-opus-5-5', 'effort': 'medium', 'max_tokens': 32000, 'price': (4.0, 20.0)},
}
LEDGER = HERE / 'ledger.json'
CAP_USD = 5.0  # autorizado por el usuario el 2026-12-12 para E1+E2+E4
R1 = re.compile(r'respuesta\s*[:：]\s*[\*_\s«"“(]*([A-Ea-e])\b', re.I)  # copia de code/analyse.py
R2 = re.compile(r'(?:alternativa|opci[oó]n|letra|respuesta)\s+(?:correcta\s+)?(?:es\s+)?(?:la\s+)?[\*_«"“(]*([A-E])[\)\*_»"”]*[\s\.,:;]', re.I)


def load(p):
    return json.loads(Path(p).read_bytes())


def dump(p, x):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, ensure_ascii=False, indent=1))


def key():
    if os.environ.get('ANTHROPIC_API_KEY'):
        return os.environ['ANTHROPIC_API_KEY']
    for line in Path('~/.config/atenex/anthropic.env').expanduser().read_text().splitlines():
        if line.startswith('ANTHROPIC_API_KEY='):
            m = re.search(r'sk-ant-[A-Za-z0-9_\-]+', line)  # tolera texto pegado junto a la clave
            return m.group(0) if m else line.split('=', 1)[1].strip().strip('"\'')
    raise SystemExit('sin clave')


def http(method, path, body=None, raw=False):
    req = urllib.request.Request(API + path if path.startswith('/') else path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={'x-api-key': key(), 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f'HTTP {e.code}: {e.read()[:500]!r}')
    return data if raw else json.loads(data)


def letter(text, options):
    if not text:
        return None
    m = R1.search(text)
    if m and m.group(1).upper() in options:
        return m.group(1).upper()
    found = {x.upper() for x in R2.findall(text) if x.upper() in options}
    return found.pop() if len(found) == 1 else None


def half_items():
    half = set(load(B / 'runs/atenex/s0-test/half.json'))
    its = [i for i in load(B / 'inputs/items-test.json')['items'] if i['item_id'] in half]
    assert len(its) == 212
    return its


def params(cond, prompt):
    c = CONF[cond]
    return {'model': c['model'], 'max_tokens': c['max_tokens'], 'output_config': {'effort': c['effort']},
            'messages': [{'role': 'user', 'content': prompt}]}


def cost(cond, usage, batch):
    pin, pout = CONF[cond]['price']
    f = 0.5 if batch else 1.0
    return f * (usage.get('input_tokens', 0) * pin + usage.get('output_tokens', 0) * pout) / 1e6


def spent():
    return sum(e['usd'] for e in load(LEDGER)) if LEDGER.exists() else 0.0


def book(entry):
    led = load(LEDGER) if LEDGER.exists() else []
    led.append(entry); dump(LEDGER, led)


def text_of(msg):
    return ''.join(b.get('text', '') for b in msg.get('content', []) if b.get('type') == 'text')


def save(cond, iid, msg, mode):
    u = msg.get('usage', {})
    dump(HERE / f'responses/{cond}/{iid}.json', {
        'case_id': iid, 'condition': cond, 'mode': mode, 'model': msg.get('model'), 'text': text_of(msg),
        'usage': u, 'thinking_tokens': (u.get('output_tokens_details') or {}).get('thinking_tokens'),
        'stop_reason': msg.get('stop_reason')})


def pilot(cond, n):
    its = sorted(half_items(), key=lambda i: i['item_id'])
    its = random.Random(20261212).sample(its, n)
    tot = 0.0
    for i in its:
        t = time.time(); msg = http('POST', '/messages', params(cond, i['prompt'])); dt = time.time() - t
        c = cost(cond, msg['usage'], batch=False); tot += c
        save(cond + '-pilot', i['item_id'], msg, 'standard')
        print(i['item_id'], 'out', msg['usage'].get('output_tokens'), 'thinking',
              (msg['usage'].get('output_tokens_details') or {}).get('thinking_tokens'), f'{dt:.1f}s', f'USD {c:.4f}',
              'letra', letter(text_of(msg), set('ABCDE')), msg.get('stop_reason'))
    book({'what': f'{cond} pilot n={n}', 'usd': round(tot, 4), 'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
    print(f'pilot {cond} USD {tot:.4f}; acumulado {spent():.4f} de {CAP_USD}')


def submit(cond, n=None):
    meta_p = HERE / f'runs/{cond}/batch.json'
    if meta_p.exists():
        raise SystemExit(f'ya enviado: {load(meta_p)["batch_id"]}')
    its = sorted(half_items(), key=lambda i: i['item_id'])
    if n:
        its = sorted(random.Random(20261212).sample(its, n), key=lambda i: i['item_id'])
    reqs = [{'custom_id': f'{cond.lower()}-{k}', 'params': params(cond, i['prompt'])} for k, i in enumerate(its)]
    dump(HERE / f'runs/{cond}/map.json', {r['custom_id']: i['item_id'] for r, i in zip(reqs, its)})
    b = http('POST', '/messages/batches', {'requests': reqs})
    dump(meta_p, {'batch_id': b['id'], 'model': CONF[cond]['model'], 'effort': CONF[cond]['effort'], 'requests': len(reqs),
                  'submitted_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
    print(cond, b['id'], len(reqs), b.get('processing_status'))


def collect(cond):
    meta_p = HERE / f'runs/{cond}/batch.json'; meta = load(meta_p)
    b = http('GET', f'/messages/batches/{meta["batch_id"]}')
    if b['processing_status'] != 'ended':
        raise SystemExit(f'{cond}: {b["processing_status"]} {b.get("request_counts")}')
    mp = load(HERE / f'runs/{cond}/map.json')
    usage = {'input_tokens': 0, 'output_tokens': 0}; errs = 0
    for line in http('GET', b['results_url'], raw=True).decode().splitlines():
        r = json.loads(line)
        if r['result']['type'] != 'succeeded':
            errs += 1; continue
        msg = r['result']['message']
        for k in usage:
            usage[k] += msg['usage'].get(k, 0)
        save(cond, mp[r['custom_id']], msg, 'batch')
    usd = cost(cond, usage, batch=True)
    meta.update({'usage': usage, 'cost_usd': round(usd, 4), 'errors': errs, 'collected_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
    dump(meta_p, meta)
    book({'what': f'{cond} batch n={meta["requests"]}', 'usd': round(usd, 4), 'at': meta['collected_at']})
    print(cond, usage, f'USD {usd:.4f}', 'errores', errs, f'acumulado {spent():.4f}')


def score():
    m = load(MASTER)
    opts = {i['item_id']: set(re.findall(r'^([A-E])\)', i['prompt'], re.M)) or set('ABCDE') for i in half_items()}
    conds = [c for c in ('E1', 'E2') if (HERE / f'responses/{c}').exists()]
    res = {}
    for c in conds:
        for f in (HERE / f'responses/{c}').glob('*.json'):
            r = load(f); iid = r['case_id']
            l = letter(r['text'], opts[iid])
            res.setdefault(c, {})[iid] = {'letter': l, 'ok': l is not None and l in set(m[iid]['key']),
                                          'thinking': r.get('thinking_tokens') or 0, 'out': r['usage'].get('output_tokens', 0)}
    out = {}
    for c in conds:
        ids = sorted(res[c]); n = len(ids)
        row = {'n': n, c: sum(res[c][i]['ok'] for i in ids), 'sin_letra': sum(res[c][i]['letter'] is None for i in ids),
               'con_thinking': sum(res[c][i]['thinking'] > 0 for i in ids),
               'thinking_p50': sorted(res[c][i]['thinking'] for i in ids)[n // 2],
               'out_p50': sorted(res[c][i]['out'] for i in ids)[n // 2]}
        for o in ('ATX-SONNET', 'SONNET-0', 'CHAT-GPT-0', 'CHAT-CL-0'):
            a = [res[c][i]['ok'] for i in ids]; b = [bool(m[i][o + '_ok']) for i in ids]
            row[o] = sum(b)
            row[f'{c}_solo_vs_{o}'] = (sum(x and not y for x, y in zip(a, b)), sum(y and not x for x, y in zip(a, b)))
        for s in ('full', 'partial', 'none'):
            g = [i for i in ids if m[i]['support'] == s]
            row[f'cubo_{s}'] = (len(g), sum(res[c][i]['ok'] for i in g), sum(bool(m[i]['SONNET-0_ok']) for i in g))
        out[c] = row
        print(c, json.dumps(row, ensure_ascii=False))
    if len(conds) == 2:
        ids = sorted(set(res['E1']) & set(res['E2']))
        agree = [i for i in ids if res['E1'][i]['letter'] == res['E2'][i]['letter']]
        out['E1xE2'] = {'n': len(ids), 'coinciden': len(agree), 'aciertan_si_coinciden': sum(res['E1'][i]['ok'] for i in agree),
                        'oraculo': sum(res['E1'][i]['ok'] or res['E2'][i]['ok'] for i in ids)}
        print('E1xE2', out['E1xE2'])
    dump(HERE / 'scores-closed-book.json', {'scores': out, 'items': res})


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'pilot':
        pilot(sys.argv[2], int(sys.argv[3]))
    elif cmd == 'submit':
        submit(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None)
    elif cmd == 'collect':
        collect(sys.argv[2])
    elif cmd == 'score':
        score()
