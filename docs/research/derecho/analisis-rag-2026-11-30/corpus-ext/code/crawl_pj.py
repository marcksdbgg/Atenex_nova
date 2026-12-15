"""Rastreo de listados oficiales del PJ (solo HTML de navegación; no descarga PDFs). Uso:
python3 -I crawl_pj.py OUT.json MAXPAGES seed1 [seed2 ...]  -- se siguen solo enlaces bajo el prefijo de alguna semilla."""
import sys, json, re, os, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from net import get_html, links
out, maxp, seeds = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
prefixes = [urllib.parse.urlsplit(s).path for s in seeds]
ALLOW = re.compile(os.environ['ALLOW_RE'], re.I) if os.environ.get('ALLOW_RE') else None  # filtro opcional de rutas a seguir
def norm(u):
    s = urllib.parse.urlsplit(u)
    return urllib.parse.urlunsplit(('https', 'www.pj.gob.pe' if s.hostname in ('pj.gob.pe', 'scc.pj.gob.pe', 'www.pj.gob.pe') else s.hostname, s.path, '', ''))
queue = [norm(s) for s in seeds]; seen = set(queue); pages = {}; pdfs = {}
while queue and len(pages) < maxp:
    u = queue.pop(0)
    s, r = get_html(u)
    if s is None:
        pages[u] = {'error': r}; print('ERR', u, r.get('http_status'), file=sys.stderr); continue
    title = re.search(r'<title>([\s\S]*?)</title>', s)
    h = [' '.join(re.sub('<[^>]+>', ' ', x).split()) for x in re.findall(r'<h[1-4][^>]*>([\s\S]*?)</h[1-4]>', s)]
    pages[u] = {'headings': h[:8]}
    # bloque de contenido: texto alrededor de cada enlace PDF
    for m in re.finditer(r'<a\b[^>]*?href\s*=\s*["\']([^"\']+)["\'][^>]*>([\s\S]*?)</a>', s, re.I):
        href = m.group(1).replace('&amp;', '&')
        absu = urllib.parse.urljoin(u, href)
        if ('AJPERES' in href or href.lower().split('?')[0].endswith('.pdf')) and 'pj.gob.pe' in (urllib.parse.urlsplit(absu).hostname or ''):
            ctx = s[max(0, m.start() - 1500):m.end() + 300]
            ctx = ' '.join(re.sub(r'<[^>]+>', ' ', ctx).split())[-700:]
            anchor = ' '.join(re.sub(r'<[^>]+>', ' ', m.group(2)).split())
            key = absu.split('?')[0]
            pdfs.setdefault(key, {'url': absu, 'anchor': anchor, 'context': ctx, 'page': u})
    for l, t in links(s, u):
        n = norm(l)
        if n in seen or 'AJPERES' in l: continue
        if any(urllib.parse.urlsplit(n).path.startswith(p) for p in prefixes) and urllib.parse.urlsplit(n).hostname == 'www.pj.gob.pe' and (ALLOW is None or ALLOW.search(urllib.parse.urlsplit(n).path)):
            seen.add(n); queue.append(n)
    print(len(pages), len(pdfs), u[-90:], file=sys.stderr, flush=True)
json.dump({'seeds': seeds, 'pages': pages, 'pdfs': list(pdfs.values()), 'unvisited': queue}, open(out, 'w'), ensure_ascii=False, indent=1)
print(len(pages), len(pdfs), len(queue))
