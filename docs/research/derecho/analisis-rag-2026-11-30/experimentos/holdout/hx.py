"""Atenex E3-BX y ruta profunda en el conjunto reservado, con el corpus ampliado (corpus-ext v2) y el índice v2.

  python3 hx.py bx build            # prompts BX (sin API)
  python3 hx.py bx submit|collect   # Message Batches
  python3 hx.py deep select|run     # ruta profunda en los ítems disparados (API estándar)
  python3 hx.py freeze              # hash de todas las respuestas (antes de abrir claves)
  python3 hx.py score               # abre las claves selladas y puntúa (solo tras freeze)
"""
import hashlib, importlib, importlib.util, json, pickle, random, re, sys, time, types
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
EXP = HERE.parent; CE = EXP.parent / 'corpus-ext'
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(EXP)); sys.path.insert(0, str(EXP / 'e3')); sys.path.insert(0, str(EXP / 'e4'))
import holdout as HO  # noqa: E402
CB = HO.CB
load, dump = HO.load, HO.dump
PACK_TOKENS, CHARS_PER_TOKEN, THINK_CUT, MAX_CALLS = 12000, 2.3, 700, 5


# ---------------------------------------------------------------- extractor y resolvedor con el catálogo v2
_S = {}


def struct():
    if _S:
        return _S
    e4c = importlib.import_module('common')  # experimentos/e4/common.py
    spec = importlib.util.spec_from_file_location('common_v2', CE / 'code/common_v2.py')
    sys.path.insert(0, str(CE / 'code')); v2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(v2)
    m = types.ModuleType('common')
    m.__dict__.update({k: getattr(e4c, k) for k in dir(e4c) if not k.startswith('__')})
    numbered = dict(e4c.NUMBERED)
    for k in v2.NORMS:
        g = re.fullmatch(r'(DL|L)(\d+)', k)
        if g and k not in e4c.NORMS:
            numbered.setdefault(('DL' if g.group(1) == 'DL' else 'LEY', g.group(2)), k)
    m.NORMS, m.NUMBERED, m.doc_text, m.corpus = v2.NORMS, numbered, v2.doc_text, v2.corpus
    saved = sys.modules.get('common'); sys.modules['common'] = m
    try:
        ex = importlib.util.module_from_spec(importlib.util.spec_from_file_location('ex_v2', EXP / 'e4/02_extract.py'))
        ex.__spec__.loader.exec_module(ex)
        rs = importlib.util.module_from_spec(importlib.util.spec_from_file_location('rs_v2', EXP / 'e4/04_resolve.py'))
        rs.__spec__.loader.exec_module(rs)
    finally:
        sys.modules['common'] = saved
    _S.update({'ex': ex, 'rs': rs, 'NORMS': v2.NORMS, 'index': load(CE / 'index-v2.json'), 'summ': load(CE / 'index_summary-v2.json'),
               'texts': load(CE / 'index_texts-v2.json'), 'clean': e4c.clean_for_judge})
    return _S


def struct_articles(texts, limit=12, max_chars=5000):
    s = struct(); seen, out = set(), []
    for t in texts:
        if not t:
            continue
        cites, _ = s['ex'].extract(t)
        for c in cites:
            st, _ = s['rs'].resolve(c, s['index'], s['summ']); k = (c['norm'], c['art'])
            if st != 'resuelta' or k in seen or c['norm'] not in s['texts'] or c['art'] not in s['texts'][c['norm']]:
                continue
            seen.add(k)
            out.append({'norm': c['norm'], 'art': c['art'], 'name': s['NORMS'][c['norm']][0],
                        'text': s['clean'](s['texts'][c['norm']][c['art']])[:max_chars]})
            if len(out) >= limit:
                return out
    return out


# ---------------------------------------------------------------- BX
_C = {}


def corpus():
    if 'c' not in _C:
        c = pickle.load(open(CE / 'corpus-v2.pkl', 'rb')); _C['c'] = c
    return _C['c']


def bx_build():
    sys.path.insert(0, str(EXP / 'e3')); import e3  # noqa: E401  (instrucción V3 idéntica a E3)
    its = HO.items(); R = load(HERE / 'cache/retrieval.json'); C = corpus(); P, T = C['P'], C['titles']; out = {}
    for it in its:
        iid = it['item_id']; parts = []
        s = load(HO.RESP / 'S' / f'{iid}.json')['text']
        for k, a in enumerate(struct_articles([it['prompt'], s]), 1):
            parts.append(f'[a{k}] {a["name"]}, artículo {a["art"]}\n{a["text"]}')
        used, blocks = 0, []
        for n, (pid, _) in enumerate(R[iid], 1):
            p = P[pid]; b = f'[p{n}] fuente={T.get(p["doc"], p["doc"]) or p["doc"]} páginas={p.get("page")}\n{p["text"]}'
            if used + len(b) / CHARS_PER_TOKEN > PACK_TOKENS and blocks:
                break
            blocks.append(b); used += len(b) / CHARS_PER_TOKEN
        textos = '\n\n'.join(parts + blocks)
        out[iid] = {'prompt': f'TEXTOS:\n{textos}\n\n---\n{e3.V3}\n\nPREGUNTA:\n{it["prompt"]}', 'articles': len(parts), 'passages': len(blocks)}
    dump(HERE / 'runs/BX/prompts.json', out)
    ch = sorted(len(v['prompt']) for v in out.values()); ar = [v['articles'] for v in out.values()]
    print('BX n', len(out), 'chars p50', ch[len(ch) // 2], 'artículos medios', round(sum(ar) / len(ar), 2), 'sin artículos', sum(a == 0 for a in ar),
          f'~{sum(ch) / CHARS_PER_TOKEN / 1e6:.2f} M tokens de entrada')


def bx(action):
    name, model = 'BX', 'claude-sonnet-5-5'
    if action == 'build':
        return bx_build()
    if action == 'collect':
        return HO.collect_batch(name, model, lambda iid, msg: HO.save_resp('BX', iid, msg))
    P = load(HERE / 'runs/BX/prompts.json'); ids = sorted(P)
    est = 0.5 * (sum(len(P[i]['prompt']) for i in ids) / CHARS_PER_TOKEN * 2.0 + len(ids) * 900 * 10.0) / 1e6
    reqs = [{'custom_id': f'bx-{k}', 'params': {'model': model, 'max_tokens': 32000, 'output_config': {'effort': 'xhigh'},
             'messages': [{'role': 'user', 'content': P[i]['prompt']}]}} for k, i in enumerate(ids)]
    HO.submit_batch(name, reqs, {r['custom_id']: i for r, i in zip(reqs, ids)}, est, {'model': model, 'effort': 'xhigh'})


# ---------------------------------------------------------------- letras, voto y disparador (sin clave)
def opts(it):
    return set(re.findall(r'^([A-E])\)', it['prompt'], re.M)) or set('ABCDE')


def letters(cond):
    its = {i['item_id']: i for i in HO.items()}; out = {}
    for f in (HO.RESP / cond).glob('*.json'):
        r = load(f); out[r['case_id']] = (CB.letter(r['text'], opts(its[r['case_id']])), r['text'], r.get('thinking_tokens') or 0)
    return out


def vote(L, i):
    v = Counter([L['S'][i][0], L['O'][i][0], L['BX'][i][0]]); t, n = v.most_common(1)[0]
    return t if n >= 2 else L['O'][i][0]


def trigger(L):
    return {i: ('discrepan' if len({L[c][i][0] for c in ('S', 'O', 'BX')}) > 1 else f'pensamiento {L["BX"][i][2]}')
            for i in L['BX'] if len({L[c][i][0] for c in ('S', 'O', 'BX')}) > 1 or L['BX'][i][2] >= THINK_CUT}


# ---------------------------------------------------------------- ruta profunda (deep.py con el corpus v2)
def deep_setup():
    import deep as D
    s = struct(); C = corpus()

    class CorpusV2(D.Corpus):
        def __init__(self):
            self.P, self.titles, self.ids = C['P'], C['titles'], list(C['P'])
            self.emb = np.load(CE / 'emb-v2.npy', mmap_mode='r')
            sys.modules['__main__'].BM25 = D.BM25
            self.bm = pickle.load(open(CE / 'bm25-v2.pkl', 'rb'))
            if not hasattr(self.bm, 'np_post'): self.bm.np_post = {}
    D._C['c'] = CorpusV2()

    def articulo(norma, numero):
        numero = str(numero).strip().upper().replace('°', '').replace('º', '')
        if norma not in s['texts']:
            return f'La norma «{norma}» no está en el índice. Usa una de las claves listadas o la herramienta buscar.'
        arts = s['texts'][norma]; key = numero if numero in arts else next((a for a in arts if a.upper() in (numero, 'TP-' + numero)), None)
        if key is None:
            return f'El artículo {numero} no está en el índice de {norma}. Prueba con buscar.'
        return f'{s["NORMS"][norma][0]}, artículo {key}\n{s["clean"](arts[key])[:6000]}'
    D.tool_articulo = articulo
    D.norms = lambda: {k: s['NORMS'][k][0] for k in s['texts'] if k in s['NORMS']}
    return D


def deep_first_user(i, L, its, P):
    arts = [b for b in re.split(r'\n\n(?=\[[ap]\d+\])', P[i]['prompt'].split('\n\n---\n', 1)[0].replace('TEXTOS:\n', '', 1)) if b.startswith('[a')]
    an = [('A', 'sin fuentes', L['S'][i][1]), ('B', 'sin fuentes', L['O'][i][1]), ('C', 'con fuentes', L['BX'][i][1])]
    parts = ['ARTÍCULOS YA LOCALIZADOS (pueden no ser los decisivos):\n' + ('\n\n'.join(arts) if arts else '(ninguno)'),
             'PREGUNTA:\n' + its[i]['prompt']] + [f'ANÁLISIS PREVIO {n} ({h}):\n{t.strip()[:3500]}' for n, h, t in an]
    return '\n\n---\n'.join(parts)


def deep_run_one(D, i, first):
    out = HO.RESP / 'DEEP' / f'{i}.json'
    if out.exists():
        return load(out)
    msgs = [{'role': 'user', 'content': first}]; usage = Counter(); calls = []; t0 = time.time(); TL = D.tools()
    for _ in range(MAX_CALLS + 2):
        if len(calls) >= MAX_CALLS and msgs[-1]['role'] == 'user' and isinstance(msgs[-1]['content'], list):
            msgs[-1]['content'].append({'type': 'text', 'text': 'Ya no puedes usar herramientas. Da tu respuesta final ahora.'})
        msg = CB.http('POST', '/messages', {'model': 'claude-sonnet-5-5', 'max_tokens': 32000, 'output_config': {'effort': 'xhigh'},
                                            'system': D.SYSTEM, 'messages': msgs, 'tools': TL, 'cache_control': {'type': 'ephemeral'}})
        for k in ('input_tokens', 'output_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'):
            usage[k] += msg['usage'].get(k) or 0
        uses = [b for b in msg['content'] if b['type'] == 'tool_use']
        if msg.get('stop_reason') != 'tool_use' or not uses:
            break
        msgs.append({'role': 'assistant', 'content': msg['content']}); res = []
        for u in uses:
            if len(calls) >= MAX_CALLS:
                txt = 'Límite de llamadas alcanzado.'
            else:
                try:
                    txt = D.tool_buscar(u['input']['consulta']) if u['name'] == 'buscar' else D.tool_articulo(u['input']['norma'], u['input']['numero'])
                except Exception as e:  # noqa: BLE001
                    txt = f'Error de la herramienta: {e}'
                calls.append({'name': u['name'], 'input': u['input'], 'chars': len(txt)})
            res.append({'type': 'tool_result', 'tool_use_id': u['id'], 'content': txt})
        msgs.append({'role': 'user', 'content': res})
    usd = (usage['input_tokens'] * 2 + usage['cache_creation_input_tokens'] * 2.5 + usage['cache_read_input_tokens'] * 0.2 + usage['output_tokens'] * 10) / 1e6
    rec = {'case_id': i, 'text': CB.text_of(msg), 'calls': calls, 'usage': dict(usage), 'usd': round(usd, 4),
           'latency_s': round(time.time() - t0, 1), 'stop_reason': msg.get('stop_reason')}
    dump(out, rec); return rec


def deep(action):
    L = {c: letters(c) for c in ('S', 'O', 'BX')}; T = trigger(L)
    print('disparados', len(T), Counter(v.split()[0] for v in T.values()))
    if action != 'run':
        return
    D = deep_setup(); its = {i['item_id']: i for i in HO.items()}; P = load(HERE / 'runs/BX/prompts.json')
    todo = [i for i in sorted(T) if not (HO.RESP / 'DEEP' / f'{i}.json').exists()]
    HO.guard(len(todo) * 0.065); tot = 0.0
    with ThreadPoolExecutor(3) as ex:
        for rec in ex.map(lambda i: deep_run_one(D, i, deep_first_user(i, L, its, P)), todo):
            tot += rec['usd']
            if HO.spent() + tot > HO.CAP_USD:
                print('TOPE alcanzado; se detiene'); break
            print(rec['case_id'], T[rec['case_id']], 'llamadas', len(rec['calls']), f'{rec["latency_s"]}s', f'USD {rec["usd"]}', flush=True)
    if todo:
        HO.book(f'deep n={len(todo)}', tot)
    print(f'USD {tot:.4f}; acumulado {HO.spent():.4f} de {HO.CAP_USD}')


def _txt(msg):
    c = msg['content']
    if isinstance(c, str):
        return c
    return ''.join(x.get('text', '') + x.get('thinking', '') + (x['content'] if isinstance(x.get('content'), str) else '')
                   + (json.dumps(x['input']) if 'input' in x else '') for x in c)


def deep_batch():
    """Misma ruta profunda que deep_run_one (modelo, esfuerzo, sistema, herramientas, máx. 5 llamadas, 7 turnos), pero cada
    turno de todos los ítems pendientes va en un lote de Message Batches (50 %). La latencia por ítem no se mide aquí."""
    L = {c: letters(c) for c in ('S', 'O', 'BX')}; T = trigger(L)
    D = deep_setup(); its = {i['item_id']: i for i in HO.items()}; P = load(HERE / 'runs/BX/prompts.json'); TL = D.tools()
    SD = HERE / 'runs/DEEP/state'; SD.mkdir(parents=True, exist_ok=True)
    todo = [i for i in sorted(T) if not (HO.RESP / 'DEEP' / f'{i}.json').exists()]
    # el tope se comprueba por turno con el peor caso (abajo)
    st = {}
    for i in todo:
        f = SD / f'{i}.json'
        st[i] = load(f) if f.exists() else {'msgs': [{'role': 'user', 'content': deep_first_user(i, L, its, P)}], 'usage': {}, 'calls': [], 'turns': 0, 't0': time.time()}
    tot = 0.0
    FINAL = False
    for _ in range(MAX_CALLS + 2):
        act = [i for i in todo if not st[i].get('done')]
        rnd = min((st[i]['turns'] for i in act), default=0)
        if not act:
            break
        if HO.spent() > HO.CAP_USD:  # spent() ya incluye los turnos anotados
            print('TOPE alcanzado; se detiene'); break
        reqs, mp = [], {}
        for k, i in enumerate(act):
            m = st[i]['msgs']
            if len(st[i]['calls']) >= MAX_CALLS and m[-1]['role'] == 'user' and isinstance(m[-1]['content'], list) \
                    and not any(b.get('type') == 'text' for b in m[-1]['content']):
                m[-1]['content'].append({'type': 'text', 'text': 'Ya no puedes usar herramientas. Da tu respuesta final ahora.'})
            cid = f'd{rnd}-{k}'; mp[cid] = i
            reqs.append({'custom_id': cid, 'params': {'model': 'claude-sonnet-5-5', 'max_tokens': 32000, 'output_config': {'effort': 'xhigh'},
                         'system': D.SYSTEM, 'messages': m, 'tools': TL, 'cache_control': {'type': 'ephemeral'}}})
        PEND = HERE / 'runs/DEEP/pending.json'
        if PEND.exists():  # lote ya enviado antes de una interrupción: se recoge, no se reenvía
            pend = load(PEND); mp = pend['mp']; b = CB.http('GET', f'/messages/batches/{pend["batch_id"]}')
            assert sorted(mp.values()) == sorted(act), 'el lote pendiente no coincide con los ítems activos'
            print(f'turno {rnd}: recogiendo lote pendiente {b["id"]} n={len(mp)}', flush=True)
        else:
            def est(rs):  # costo esperado con la caché observada en el turno 1 (prefijo leído, último mensaje escrito), x1,5
                tot_ = 0.0
                for r in rs:
                    m = r['params']['messages']; prev = sum(len(_txt(x)) for x in m[:-1]) / 2.3; last = len(_txt(m[-1])) / 2.3
                    tot_ += (prev * 0.1 + last * 1.25 + 1500 * 5.0) / 1e6
                return 1.5 * tot_
            worst = est(reqs)
            if HO.spent() + worst > HO.CAP_USD and not FINAL:
                # turno de cierre: sin más herramientas, para que ningún ítem quede sin respuesta dentro del tope
                FINAL = True
                for r in reqs:
                    m = r['params']['messages']
                    if m[-1]['role'] == 'user' and isinstance(m[-1]['content'], list) and not any(x.get('type') == 'text' for x in m[-1]['content']):
                        m[-1]['content'].append({'type': 'text', 'text': 'Ya no puedes usar herramientas. Da tu respuesta final ahora.'})
                    r['params']['tool_choice'] = {'type': 'none'}
                worst = est(reqs); print(f'turno {rnd}: pasa a turno de cierre sin herramientas', flush=True)
            if HO.spent() + worst > HO.CAP_USD:
                print(f'turno {rnd}: estimado USD {worst:.2f} supera el tope ({HO.spent():.2f} de {HO.CAP_USD}); no se envía', flush=True); break
            b = CB.http('POST', '/messages/batches', {'requests': reqs}); dump(PEND, {'rnd': rnd, 'batch_id': b['id'], 'mp': mp, 'final': FINAL})
            print(f'turno {rnd}: lote {b["id"]} n={len(reqs)} peor caso USD {worst:.2f}', flush=True)
        while b['processing_status'] != 'ended':
            time.sleep(30); b = CB.http('GET', f'/messages/batches/{b["id"]}')
        pend_final = FINAL or (PEND.exists() and load(PEND).get('final', False))
        rusd = 0.0; raw = CB.http('GET', b['results_url'], raw=True).decode(); (HERE / f'runs/DEEP/turn{rnd}-{b["id"]}.jsonl').write_text(raw)
        for line in raw.splitlines():
            r = json.loads(line); i = mp[r['custom_id']]; s_ = st[i]
            if r['result']['type'] != 'succeeded':
                s_['errors'] = s_.get('errors', 0) + 1
                if s_['errors'] >= 3:
                    s_['done'] = True; s_['final'] = None
                continue
            msg = r['result']['message']; u = msg['usage']
            c = 0.5 * ((u.get('input_tokens') or 0) * 2 + (u.get('cache_creation_input_tokens') or 0) * 2.5
                       + (u.get('cache_read_input_tokens') or 0) * 0.2 + (u.get('output_tokens') or 0) * 10) / 1e6
            rusd += c
            for kk in ('input_tokens', 'output_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'):
                s_['usage'][kk] = s_['usage'].get(kk, 0) + (u.get(kk) or 0)
            s_['usd'] = round(s_.get('usd', 0) + c, 6); s_['turns'] += 1
            uses = [x for x in msg['content'] if x['type'] == 'tool_use']
            if msg.get('stop_reason') != 'tool_use' or not uses or s_['turns'] >= MAX_CALLS + 2 or pend_final:
                s_['done'] = True; s_['final'] = msg; continue
            s_['msgs'].append({'role': 'assistant', 'content': msg['content']}); res = []
            for x in uses:
                if len(s_['calls']) >= MAX_CALLS:
                    txt = 'Límite de llamadas alcanzado.'
                else:
                    try:
                        txt = D.tool_buscar(x['input']['consulta']) if x['name'] == 'buscar' else D.tool_articulo(x['input']['norma'], x['input']['numero'])
                    except Exception as e:  # noqa: BLE001
                        txt = f'Error de la herramienta: {e}'
                    s_['calls'].append({'name': x['name'], 'input': x['input'], 'chars': len(txt)})
                res.append({'type': 'tool_result', 'tool_use_id': x['id'], 'content': txt})
            s_['msgs'].append({'role': 'user', 'content': res})
        tot += rusd; HO.book(f'deep-batch turno {rnd} n={len(reqs)}', rusd)
        for i in act:
            dump(SD / f'{i}.json', st[i])
        PEND.unlink(missing_ok=True)
        print(f'turno {rnd}: USD {rusd:.4f}; acumulado {HO.spent():.4f} de {HO.CAP_USD}', flush=True)
    for i in todo:
        s_ = st[i]
        if not s_.get('done'):
            continue
        msg = s_.get('final') or {'content': []}
        dump(HO.RESP / 'DEEP' / f'{i}.json', {'case_id': i, 'text': CB.text_of(msg) if msg.get('content') else '', 'calls': s_['calls'],
             'usage': s_['usage'], 'usd': round(s_.get('usd', 0), 4), 'turns': s_['turns'], 'mode': 'batch', 'stop_reason': msg.get('stop_reason')})
    print(f'ruta profunda: {sum(1 for i in todo if st[i].get("done"))}/{len(todo)} terminados; USD {tot:.4f}')


# ---------------------------------------------------------------- congelar y puntuar
def freeze():
    rows = {}
    for cond in ('S', 'O', 'BX', 'DEEP'):
        for f in sorted((HO.RESP / cond).glob('*.json')):
            rows[f'{cond}/{f.name}'] = hashlib.sha256(f.read_bytes()).hexdigest()
    s = json.dumps({'frozen_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'files': rows}, indent=1)
    (HERE / 'freeze-answers.json').write_text(s); (HERE / 'freeze-answers.sha256').write_text(hashlib.sha256(s.encode()).hexdigest() + '  freeze-answers.json\n')
    print('congeladas', len(rows), hashlib.sha256(s.encode()).hexdigest())


def keys():
    k = load(HO.H / 'sealed-keys/holdout.key.json'); acc = {}
    for q, v in k['keys'].items():
        acc[q] = {v} if v else set()
    for a in k.get('ambiguous', []):  # preregistro: vale cualquiera de las dos solo con NOTA oficial; sin NOTA se excluye
        acc[a['item_id']] = set(a['accepted']) if a.get('official_note') else set()
    for q in k.get('annulled', []):
        acc[q] = set()
    return acc


def score():
    import e3
    fr = load(HERE / 'freeze-answers.json')
    for name, h in fr['files'].items():
        assert hashlib.sha256((HO.RESP / name).read_bytes()).hexdigest() == h, f'respuesta cambiada tras congelar: {name}'
    K = keys(); its = {i['item_id']: i for i in HO.items()}; ids = [i for i in sorted(its) if K.get(i)]
    L = {c: letters(c) for c in ('S', 'O', 'BX')}; Dl = letters('DEEP'); T = trigger(L)
    ok = lambda l, i: l is not None and l in K[i]  # noqa: E731
    cols = {'S Sonnet high cerrado': [ok(L['S'][i][0], i) for i in ids], 'O Opus medium cerrado': [ok(L['O'][i][0], i) for i in ids],
            'BX Atenex E3 corpus v2': [ok(L['BX'][i][0], i) for i in ids], 'V voto': [ok(vote(L, i), i) for i in ids],
            'ATX Atenex final': [ok(Dl[i][0] if (i in T and i in Dl) else vote(L, i), i) for i in ids]}
    n = len(ids); res = {'n': n, 'disparados': len(T), 'deep_respondidos': sum(1 for i in T if i in Dl), 'filas': {}}
    for c, a in cols.items():
        row = {'aciertos': sum(a), 'exactitud': round(100 * sum(a) / n, 2)}
        for base in ('S Sonnet high cerrado', 'O Opus medium cerrado'):
            b = cols[base]; x = sum(p and not q for p, q in zip(a, b)); y = sum(q and not p for p, q in zip(a, b))
            row['vs ' + base.split()[0]] = {'dif_pp': round(100 * (sum(a) - sum(b)) / n, 2), 'ic95': e3.boot_ci(a, b), 'gana_pierde': (x, y), 'p': e3.mcnemar(x, y)}
        res['filas'][c] = row
        print(f'{c:24s} {sum(a)}/{n} {row["exactitud"]} %  vs S {row["vs S"]}  vs O {row["vs O"]}')
    fam = lambda i: its[i]['exam_family']  # noqa: E731
    res['por_familia'] = {f: {c: sum(a for a, i in zip(v, ids) if fam(i) == f) for c, v in cols.items()} | {'n': sum(fam(i) == f for i in ids)}
                          for f in sorted({fam(i) for i in ids})}
    print(json.dumps(res['por_familia'], ensure_ascii=False))
    dump(HERE / 'tabla-holdout.json', res)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'bx':
        bx(a[1])
    elif a[0] == 'deep':
        deep_batch() if a[1] == 'batch' else deep(a[1])
    elif a[0] == 'freeze':
        freeze()
    elif a[0] == 'score':
        score()
