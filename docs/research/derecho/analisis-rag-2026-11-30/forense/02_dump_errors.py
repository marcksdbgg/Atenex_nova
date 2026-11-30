"""Vuelca, para lectura humana, cada ítem de interés: pregunta, clave, respuestas y justificaciones."""
import json, sys, importlib.util
from pathlib import Path
S = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('m', S/'01_master.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
B, rows, load = m.B, m.rows, m.load
items = {i['item_id']: i for i in m.items}
jobs = {j['item_id']: j for j in load(B/'runs/atenex/jobs-test-cap24k.json')['jobs']}
def dump(i, out):
    r = rows[i]; it = items[i]
    p = it['prompt']
    p = p.split('\n', 1)[1].rsplit('\nElige una sola alternativa', 1)[0]
    out.write(f"\n{'='*110}\n### {i} | subj={r['subject']} | KEY={r['key']} | ATX={r['ATX-SONNET']} S0={r['SONNET-0']} GPT={r['CHAT-GPT-0']} CL={r['CHAT-CL-0']} | support={r['support']} | S0half={r['in_s0_half']}\n")
    out.write(p + '\n')
    a = load(B/'responses/ATX-SONNET'/f'{i}.json')
    pr = a.get('parsed') or {}
    out.write(f"--- ATX answer: {pr.get('answer')}\n")
    for k, c in enumerate(pr.get('claims') or []):
        out.write(f"   claim{k}: {c.get('text')}  [{','.join(x.get('passage_id','') for x in c.get('citations') or [])}]\n")
    out.write(f"--- ATX insufficiency: {pr.get('insufficiency')}\n")
    out.write(f"--- stop={a.get('stop_reason')} problem={a.get('technical_problem')}\n")
    out.write(f"--- rewrite: {jobs[i]['retrieval_query']}\n")
    if r['in_s0_half']:
        s = load(B/'responses/SONNET-0'/f'{i}.json')
        out.write(f"--- S0 text: {s.get('text','')[:1200]}\n")
    for c in ('CHAT-GPT-0', 'CHAT-CL-0'):
        f = B/'responses/chats'/f'{c}__{i}.json'
        if f.exists():
            t = load(f).get('text') or ''
            out.write(f"--- {c}: {t[:700]}\n")
if __name__ == '__main__':
    which = sys.argv[1]
    if which == 'errors': ids = [i for i, r in rows.items() if not r['ATX-SONNET_ok']]
    elif which == 'atxwins': ids = [i for i, r in rows.items() if r['in_s0_half'] and r['ATX-SONNET_ok'] and not r['SONNET-0_ok']]
    else: ids = sys.argv[2:]
    with open(S/f'dump-{which}.txt', 'w') as out:
        for i in ids: dump(i, out)
    print(len(ids))
