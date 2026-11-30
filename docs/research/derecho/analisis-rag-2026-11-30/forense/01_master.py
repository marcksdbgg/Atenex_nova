"""Tabla maestra por ítem (solo lectura). Recalcula las cifras del post mortem desde los archivos crudos."""
import json, glob, sys
from pathlib import Path
B = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/exams-benchmark-v1')
S = Path(__file__).resolve().parent
load = lambda p: json.loads(Path(p).read_bytes())
items = load(B/'inputs/items-test.json')['items']
ex = load(B/'analysis/extracted.json')
keys = {}
for f in glob.glob(str(B/'sealed-keys/*.key.json')):
    k = load(f)
    acc = {q: ({v} if v else set()) for q, v in k['keys'].items()}
    for a in k.get('ambiguous', []):
        acc[a['qid']] = set(a.get('accepted') or a.get('accepted_options') or acc.get(a['qid']) or [])
    for q in k.get('annulled', []):
        acc[q] = None
    keys.update(acc)
qraw = {}
for f in glob.glob(str(B/'inputs/questions/*.jsonl')):
    for line in open(f):
        q = json.loads(line); qraw[q['qid']] = q
# ctx judge
c1 = load(B/'runs/atenex/judges/ctx/results.json'); m1 = load(B/'runs/atenex/judges/ctx/map.json')
c2 = load(B/'runs/atenex/judges/ctx-retry/results.json')
ctx = {}
for cid, iid in m1.items():
    r = c1[cid]
    if r.get('support') is None:
        r = c2.get(cid, {})
    ctx[iid] = r
half = set(load(B/'runs/atenex/s0-test/half.json'))
rows = {}
for it in items:
    i = it['item_id']
    row = {'item_id': i, 'family': it['exam_family'], 'exam': it['exam_id'], 'subject': it.get('subject_code'),
           'key': sorted(keys[i]) if keys.get(i) else None, 'in_s0_half': i in half,
           'support': ctx.get(i, {}).get('support'), 'support_passages': ctx.get(i, {}).get('passages')}
    for c in ('ATX-SONNET', 'SONNET-0', 'CHAT-GPT-0', 'CHAT-CL-0'):
        r = ex[c].get(i)
        row[c] = None if r is None else r['letter']
        row[c+'_ok'] = None if r is None else int(r['letter'] in keys[i])
        if c.startswith('CHAT') and r: row[c+'_web'] = r.get('web_used')
    row['insufficiency'] = ex['ATX-SONNET'][i]['insufficiency']
    row['atx_rule'] = ex['ATX-SONNET'][i]['rule']
    rows[i] = row
if __name__ == '__main__':
    json.dump(rows, open(S/'master.json', 'w'), ensure_ascii=False, indent=1)
    n = len(rows)
    for c in ('ATX-SONNET', 'SONNET-0', 'CHAT-GPT-0', 'CHAT-CL-0'):
        v = [r[c+'_ok'] for r in rows.values() if r[c+'_ok'] is not None]
        print(c, sum(v), len(v), round(100*sum(v)/len(v), 2), 'no_letter', sum(1 for r in rows.values() if r[c+'_ok'] is not None and r[c] is None))
    # paired
    h = [r for r in rows.values() if r['in_s0_half']]
    a = sum(1 for r in h if r['ATX-SONNET_ok'] and not r['SONNET-0_ok']); b = sum(1 for r in h if r['SONNET-0_ok'] and not r['ATX-SONNET_ok'])
    print('half n', len(h), 'ATX in half', sum(r['ATX-SONNET_ok'] for r in h), 'S0', sum(r['SONNET-0_ok'] for r in h), 'atx-only', a, 's0-only', b)
    print('ATX fuera de la mitad', sum(r['ATX-SONNET_ok'] for r in rows.values() if not r['in_s0_half']), n-len(h))
    from collections import Counter
    print('support', Counter(r['support'] for r in rows.values()))
    for s in ('full', 'partial', 'none', None):
        v = [r['ATX-SONNET_ok'] for r in rows.values() if r['support'] == s]
        if v: print(' ', s, sum(v), len(v), round(100*sum(v)/len(v), 1))
    fl = [r for r in rows.values() if r['insufficiency']]
    print('insuf flagged', len(fl), 'ok', sum(r['ATX-SONNET_ok'] for r in fl))
    union = sum(1 for r in rows.values() if r['ATX-SONNET_ok'] or r['CHAT-GPT-0_ok'] or r['CHAT-CL-0_ok'])
    print('union3', union, 'none of three', n-union)
    union4 = sum(1 for r in rows.values() if r['ATX-SONNET_ok'] or r['CHAT-GPT-0_ok'] or r['CHAT-CL-0_ok'] or r['SONNET-0_ok'])
    print('union4 (con S0 donde existe)', union4)
    print('only ATX', [i for i, r in rows.items() if r['ATX-SONNET_ok'] and not r['CHAT-GPT-0_ok'] and not r['CHAT-CL-0_ok']])
    print('all three fail', [i for i, r in rows.items() if not (r['ATX-SONNET_ok'] or r['CHAT-GPT-0_ok'] or r['CHAT-CL-0_ok'])])
    fam = lambda r: 'notarial' if r['family']=='notarial' else ('jnj-2025' if r['exam'].startswith('jnj-2025') else 'jnj-2024')
    for f in ('notarial', 'jnj-2025', 'jnj-2024'):
        for c in ('ATX-SONNET', 'SONNET-0', 'CHAT-GPT-0', 'CHAT-CL-0'):
            v = [r[c+'_ok'] for r in rows.values() if fam(r)==f and r[c+'_ok'] is not None]
            print(f, c, sum(v), len(v), round(100*sum(v)/len(v), 1))
    print('families raw', Counter(r['family'] for r in rows.values()))
    print('abst', [i for i, r in rows.items() if r['ATX-SONNET'] is None])
    print('ATX errors', sum(1 for r in rows.values() if not r['ATX-SONNET_ok']))
