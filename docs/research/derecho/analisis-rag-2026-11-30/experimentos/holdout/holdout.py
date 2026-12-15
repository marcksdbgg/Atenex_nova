"""Conjunto reservado (exams-holdout-v1, 1 035 ítems; 1 030 puntuables): Atenex final frente a los modelos solos.

Condiciones (congeladas en conditions.json antes de abrir las claves):
  S   Sonnet 5.5 `high`, libro cerrado (= E1; también es el borrador que propone artículos)
  O   Opus 5.5 `medium`, libro cerrado (= E2)
  BX  Atenex E3-BX con el corpus ampliado: Sonnet `xhigh`, artículos estructurales (índice v2) citados en la pregunta y
      en S, más 12k tokens de pasajes (BM25 + denso 768-d sobre pregunta y reformulación, RRF k=60, pool 100,
      reordenado con BGE-FT), contrato v3 de e3.py
  V   voto S + O + BX (si los tres discrepan, O)
  ATX Atenex final = V + ruta profunda (deep.py con el corpus ampliado) en los ítems inciertos (los tres discrepan
      o BX pensó >= 700 tokens)
Contraste primario preregistrado: ATX frente a S (McNemar exacto pareado; bootstrap 10 000, semilla 20261114).
Secundarios (Holm): BX frente a S; ATX frente a O.

  python3 holdout.py closed S|O submit|collect
  python3 holdout.py rewrite submit|collect
  python3 holdout.py status
"""
import json, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE.parent / 'e3')); sys.path.insert(0, str(HERE.parent / 'e4'))
import closed_book as CB  # noqa: E402
from common import load, dump  # noqa: E402

H = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/exams-holdout-v1')
BACKEND = Path('/mnt/ssd/Atenex/Atenex_nova/backend')
LEDGER = HERE / 'ledger.json'
CAP_USD = 60.0  # 2026-12-15: «USD 50, los 1 030»; ampliado a 60 por el usuario («Yes, cap 60») para la ruta profunda
PRICE = {'claude-sonnet-5-5': (2.0, 10.0), 'claude-opus-5-5': (4.0, 20.0)}
CLOSED = {'S': ('claude-sonnet-5-5', 'high', 0.0056), 'O': ('claude-opus-5-5', 'medium', 0.0112)}
RESP = HERE / 'responses'


def items():
    x = load(H / 'inputs/items-holdout.json'); its = x['items'] if isinstance(x, dict) else x
    return sorted(its, key=lambda i: i['item_id'])


def spent():
    return sum(e['usd'] for e in load(LEDGER)) if LEDGER.exists() else 0.0


def book(what, usd):
    led = load(LEDGER) if LEDGER.exists() else []
    led.append({'what': what, 'usd': round(usd, 4), 'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}); dump(LEDGER, led)


def guard(est):
    if spent() + est > CAP_USD:
        raise SystemExit(f'tope: gastado {spent():.2f} + estimado {est:.2f} > {CAP_USD}')


def cost(model, usage, batch=True):
    pin, pout = PRICE[model]
    return (0.5 if batch else 1.0) * (usage.get('input_tokens', 0) * pin + usage.get('output_tokens', 0) * pout) / 1e6


def submit_batch(name, reqs, mp, est, meta_extra):
    meta_p = HERE / f'runs/{name}/batch.json'
    if meta_p.exists():
        raise SystemExit(f'ya enviado: {load(meta_p)["batch_id"]}')
    guard(est); dump(HERE / f'runs/{name}/map.json', mp)
    b = CB.http('POST', '/messages/batches', {'requests': reqs})
    dump(meta_p, {'batch_id': b['id'], 'requests': len(reqs), 'estimated_usd': round(est, 2),
                  'submitted_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), **meta_extra})
    print(name, b['id'], len(reqs), f'~USD {est:.2f}')


def collect_batch(name, model, on_msg):
    meta_p = HERE / f'runs/{name}/batch.json'; meta = load(meta_p)
    if 'cost_usd' in meta:
        print(name, 'ya recogido'); return
    b = CB.http('GET', f'/messages/batches/{meta["batch_id"]}')
    if b['processing_status'] != 'ended':
        raise SystemExit(f'{name}: {b["processing_status"]} {b.get("request_counts")}')
    mp = load(HERE / f'runs/{name}/map.json'); usage = {'input_tokens': 0, 'output_tokens': 0}; errs = []
    for line in CB.http('GET', b['results_url'], raw=True).decode().splitlines():
        r = json.loads(line)
        if r['result']['type'] != 'succeeded':
            errs.append(mp[r['custom_id']]); continue
        msg = r['result']['message']
        for k in usage:
            usage[k] += msg['usage'].get(k, 0)
        on_msg(mp[r['custom_id']], msg)
    usd = cost(model, usage); meta.update({'usage': usage, 'cost_usd': round(usd, 4), 'errors': errs,
                                           'collected_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
    dump(meta_p, meta); book(f'{name} batch n={meta["requests"]}', usd)
    print(name, usage, f'USD {usd:.4f}', 'errores', len(errs), f'acumulado {spent():.4f} de {CAP_USD}')


def save_resp(cond, iid, msg, extra=None):
    u = msg.get('usage', {})
    dump(RESP / cond / f'{iid}.json', {
        'case_id': iid, 'condition': cond, 'model': msg.get('model'), 'text': CB.text_of(msg), 'usage': u,
        'thinking_tokens': (u.get('output_tokens_details') or {}).get('thinking_tokens'), 'stop_reason': msg.get('stop_reason'),
        **(extra or {})})


def closed(cond, action):
    model, effort, per = CLOSED[cond]; name = f'closed-{cond}'
    if action == 'collect':
        return collect_batch(name, model, lambda iid, msg: save_resp(cond, iid, msg))
    its = [i for i in items() if not (RESP / cond / f'{i["item_id"]}.json').exists()]
    reqs = [{'custom_id': f'{cond.lower()}-{k}', 'params': {'model': model, 'max_tokens': 32000, 'output_config': {'effort': effort},
             'messages': [{'role': 'user', 'content': i['prompt']}]}} for k, i in enumerate(its)]
    submit_batch(name, reqs, {r['custom_id']: i['item_id'] for r, i in zip(reqs, its)}, len(its) * per,
                 {'model': model, 'effort': effort})


def _rw():
    sys.path.insert(0, str(BACKEND))
    from atenex_nova.domain.services.evidence_ranking import rewrite_request, clean_rewrite
    from atenex_nova.application.policies.evidence_profiles import get_profile
    return rewrite_request, clean_rewrite, get_profile('legal-pe')


def rewrite(action):
    rewrite_request, clean_rewrite, prof = _rw(); by = {i['item_id']: i for i in items()}; p = HERE / 'cache/rewrites.json'
    if action == 'collect':
        done = load(p) if p.exists() else {}

        def on(iid, msg):
            raw = CB.text_of(msg)
            done[iid] = {'raw': raw, 'rewrite': clean_rewrite(raw, by[iid]['prompt']), 'stop_reason': msg.get('stop_reason')}
        collect_batch('rewrite', 'claude-sonnet-5-5', on); dump(p, done); return
    its = items()
    reqs = [{'custom_id': f'r{k}', 'params': {'model': 'claude-sonnet-5-5', 'max_tokens': 4000, 'output_config': {'effort': 'low'},
             'messages': [{'role': 'user', 'content': rewrite_request(prof.rewrite_template, i['prompt'])}]}} for k, i in enumerate(its)]
    submit_batch('rewrite', reqs, {r['custom_id']: i['item_id'] for r, i in zip(reqs, its)}, len(its) * 0.0025,
                 {'model': 'claude-sonnet-5-5', 'effort': 'low', 'template': 'legal-pe rewrite_template'})


def status():
    for meta in sorted(HERE.glob('runs/*/batch.json')):
        m = load(meta)
        if 'cost_usd' in m:
            continue
        b = CB.http('GET', f'/messages/batches/{m["batch_id"]}')
        print(meta.parent.name, b['processing_status'], json.dumps(b.get('request_counts')))


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'closed':
        closed(a[1], a[2])
    elif a[0] == 'rewrite':
        rewrite(a[1])
    elif a[0] == 'status':
        status()
