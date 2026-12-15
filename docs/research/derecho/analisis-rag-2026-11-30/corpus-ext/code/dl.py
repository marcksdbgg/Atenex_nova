"""Descargador con manifiesto. Uso: python3 -I dl.py JOBS.json [--workers-tag TAG]
JOBS: [{"id", "category", "title", "reason", "urls": [candidatos en orden], "accept": ["pdf"] (por defecto), "html_ok": false}]
Guarda en DATA/raw/<id>/<nombre>, registra cada intento en DATA/downloads.jsonl (URL, archivo, bytes, sha256, fecha UTC,
categoría, motivo). Solo almacena bytes y hashes: nunca ejecuta ni importa lo descargado. Límite global 3 GB / 1.500 archivos."""
import hashlib, json, os, re, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from net import fetch, now, allowed
DATA = '/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/corpus-ext-2026-12'
RAW = os.path.join(DATA, 'raw'); LOG = os.path.join(DATA, 'downloads.jsonl')
CAP_BYTES, CAP_FILES = 3 * 1024**3, 1500
EXCLUDE = re.compile(r'cuadernillo|solucionario|balotario|clave[s_ -]*de[s_ -]*respuesta|examen|evaluaci[oó]n[_ -]de[_ -]conocimientos|prueba[_ -]escrita', re.I)
def totals():
    n = b = 0
    for d, _, fs in os.walk(RAW):
        for f in fs: n += 1; b += os.path.getsize(os.path.join(d, f))
    return n, b
def done_ids():
    s = set()
    if os.path.exists(LOG):
        for l in open(LOG):
            x = json.loads(l)
            if x.get('status') in ('ok', 'failed_all'): s.add(x['id'])
    return s
def log(rec):
    with open(LOG, 'a') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
def sniff(p):
    h = open(p, 'rb').read(1024).lstrip()
    if h.startswith(b'%PDF'): return 'pdf'
    if h[:2] == b'PK': return 'zip'
    if h[:4] == b'\xd0\xcf\x11\xe0': return 'doc'
    if b'<html' in h.lower() or b'<!doctype' in h.lower(): return 'html'
    return 'other'
def main():
    jobs = json.load(open(sys.argv[1])); done = done_ids()
    for j in jobs:
        if j['id'] in done: continue
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{1,90}', j['id']): raise SystemExit('id malo ' + j['id'])
        n, b = totals()
        if n >= CAP_FILES or b >= CAP_BYTES: print('TOPE alcanzado', n, b); break
        accept = j.get('accept', ['pdf']); tried = []
        for u in j['urls']:
            if not allowed(u) or EXCLUDE.search(urllib.parse.unquote(u)) or EXCLUDE.search(j.get('title', '')):
                tried.append({'url': u, 'skip': 'dominio no permitido o patrón de examen'}); continue
            d = os.path.join(RAW, j['id']); os.makedirs(d, exist_ok=True)
            name = re.sub(r'[^A-Za-z0-9._-]+', '_', urllib.parse.unquote(urllib.parse.urlsplit(u).path.rsplit('/', 1)[-1]))[-80:] or 'file'
            out = os.path.join(d, name + '.part')
            r = fetch(u, out)
            if r.get('bot'): tried.append({'url': u, **r}); break
            kind = sniff(out) if os.path.exists(out) else None
            if r.get('http_status') == 200 and kind in accept:
                data = open(out, 'rb').read(); ext = {'pdf': '.pdf', 'doc': '.doc', 'zip': '.docx', 'html': '.html'}[kind]
                final = os.path.join(d, re.sub(r'\.(pdf|doc|docx|html?)$', '', name, flags=re.I) + ext)
                os.replace(out, final)
                log({'id': j['id'], 'status': 'ok', 'category': j['category'], 'title': j.get('title'), 'reason': j.get('reason'),
                     'url': u, 'final_url': r.get('final_url'), 'file': os.path.relpath(final, DATA), 'bytes': len(data),
                     'sha256': hashlib.sha256(data).hexdigest(), 'kind': kind, 'downloaded_at_utc': now(), 'meta': j.get('meta', {}),
                     'tried_before': tried})
                print('ok', j['id'], len(data), flush=True); break
            tried.append({'url': u, 'http_status': r.get('http_status'), 'kind': kind, 'err': r.get('err', '')[:120]})
            try: os.remove(out)
            except OSError: pass
        else:
            log({'id': j['id'], 'status': 'failed_all', 'category': j['category'], 'title': j.get('title'), 'reason': j.get('reason'),
                 'tried': tried, 'at_utc': now(), 'meta': j.get('meta', {})})
            print('FAIL', j['id'], flush=True)
            try: os.rmdir(os.path.join(RAW, j['id']))
            except OSError: pass
            continue
        if tried and tried[-1].get('bot'):
            log({'id': j['id'], 'status': 'blocked', 'category': j['category'], 'tried': tried, 'at_utc': now()}); print('BLOCKED', j['id'])
main()
