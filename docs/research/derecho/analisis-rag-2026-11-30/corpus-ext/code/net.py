"""Red cortés compartida: solo dominios oficiales peruanos, >=1.5 s entre peticiones al mismo host (lock por host),
User-Agent genérico, cookie jar estándar por host (como un navegador), detección de CAPTCHA/bot -> se registra y se
abandona el host. Nunca ejecuta nada descargado."""
import fcntl, json, os, re, subprocess, time, urllib.parse, datetime
# dominios (y sus subdominios) permitidos; 'gob.pe' solo como www.gob.pe / cdn.www.gob.pe (plataforma única del Estado).
ALLOWED = ('pj.gob.pe', 'tc.gob.pe', 'elperuano.pe', 'spij.minjus.gob.pe', 'congreso.gob.pe', 'minjus.gob.pe', 'sunarp.gob.pe')
EXACT = ('www.gob.pe', 'cdn.www.gob.pe', 'gob.pe')
UA = 'Mozilla/5.0 (X11; Linux x86_64) research-client'
STATE = os.environ.get('CEXT_STATE', '/tmp/claude-1000/-mnt-ssd-Atenex/865b69f0-9437-496a-83e1-3fec68b1c331/scratchpad/cext-state')
os.makedirs(STATE, exist_ok=True)
GAP = 1.6
BOT = [b'_Incapsula_Resource', b'cf-chl-', b'Just a moment...', b'g-recaptcha', b'hcaptcha', b'/captcha.gif', b'captcha_resp',
       b'User validation required', b'Validaci\xc3\xb3n de usuario']
EVENTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logs', 'blocked_events.log')

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

def allowed(url):
    h = urllib.parse.urlsplit(url).hostname or ''
    return urllib.parse.urlsplit(url).scheme in ('http', 'https') and (h in EXACT or any(h == d or h.endswith('.' + d) for d in ALLOWED))

def host_wait(url):
    host = (urllib.parse.urlsplit(url).hostname or 'x')
    base = '.'.join(host.split('.')[-3:])
    p = os.path.join(STATE, base + '.lock')
    with open(p, 'a+') as fh:
        fcntl.flock(fh, fcntl.LOCK_EX); fh.seek(0); t = fh.read().strip(); last = float(t) if t else 0.0
        w = last + GAP - time.time()
        if w > 0: time.sleep(w)
        fh.seek(0); fh.truncate(); fh.write(str(time.time())); fh.flush(); fcntl.flock(fh, fcntl.LOCK_UN)

def blocked_host(url):
    host = urllib.parse.urlsplit(url).hostname or ''
    return os.path.exists(os.path.join(STATE, 'blocked-' + host))

def event(url, msg):
    host = urllib.parse.urlsplit(url).hostname or ''
    open(os.path.join(STATE, 'blocked-' + host), 'w').write(msg)
    os.makedirs(os.path.dirname(EVENTS), exist_ok=True)
    with open(EVENTS, 'a') as f: f.write(f'{now()}\t{host}\t{msg}\t{url}\n')

def fetch(url, out, max_bytes=150 * 1024**2, timeout=300, data=None):
    """Descarga url a out. Devuelve dict con http_status, content_type, final_url, bytes, bot."""
    if not allowed(url): raise ValueError('dominio no permitido: ' + url)
    if blocked_host(url): return {'http_status': 0, 'err': 'host bloqueado (CAPTCHA/bot); no se reintenta', 'bot': True}
    host = urllib.parse.urlsplit(url).hostname
    cj = os.path.join(STATE, 'cookies-' + host)
    fmt = '%{http_code}\t%{content_type}\t%{url_effective}\t%{size_download}'
    last = None
    for attempt in range(3):
        host_wait(url)
        cmd = ['curl', '-sS', '-L', '--globoff', '--max-redirs', '8', '--connect-timeout', '25', '-m', str(timeout),
               '--max-filesize', str(max_bytes), '-A', UA, '-c', cj, '-b', cj, '-o', out, '-w', fmt]
        if data is not None: cmd += ['--data', data]
        r = subprocess.run(cmd + [url], capture_output=True, text=True)
        parts = (r.stdout or '').split('\t'); code = int(parts[0]) if parts and parts[0].isdigit() else 0
        last = {'rc': r.returncode, 'http_status': code, 'content_type': parts[1] if len(parts) > 1 else '',
                'final_url': parts[2] if len(parts) > 2 else url, 'err': (r.stderr or '').strip()[:300], 'attempts': attempt + 1}
        if r.returncode == 0 and code and code < 500 and code != 429: break
        if r.returncode == 47: break  # bucle de redirecciones: no insistir
        time.sleep(5 * (attempt + 1))
    last['bot'] = False
    if last['final_url'] and not allowed(last['final_url']):
        last['err'] = 'redirigido fuera de dominios permitidos'; last['http_status'] = 0
        try: os.remove(out)
        except OSError: pass
        return last
    try:
        head = open(out, 'rb').read(200000)
        if not head.lstrip().startswith(b'%PDF') and any(m in head for m in BOT):
            last['bot'] = True; event(url, 'pagina CAPTCHA/validacion de bot detectada; host abandonado (no se evade)')
    except OSError:
        pass
    return last

def get_html(url, cache_dir=None):
    import hashlib
    cache_dir = cache_dir or os.path.join(STATE, 'html')
    os.makedirs(cache_dir, exist_ok=True)
    f = os.path.join(cache_dir, hashlib.sha256(url.encode()).hexdigest()[:24] + '.html')
    if not os.path.exists(f):
        r = fetch(url, f + '.tmp', max_bytes=20 * 1024**2, timeout=90)
        if r.get('bot') or r['http_status'] != 200:
            try: os.remove(f + '.tmp')
            except OSError: pass
            return None, r
        os.replace(f + '.tmp', f)
    return open(f, 'rb').read().decode('utf-8', 'replace'), {'http_status': 200}

def links(html_s, base):
    import html as H
    out = []
    for m in re.finditer(r'<a\b[^>]*?href\s*=\s*["\']([^"\']+)["\'][^>]*>([\s\S]*?)</a>', html_s, re.I):
        h = H.unescape(m.group(1)).strip()
        if h.startswith(('javascript:', 'mailto:', '#')): continue
        t = ' '.join(H.unescape(re.sub(r'<[^>]+>', ' ', m.group(2))).split())
        out.append((urllib.parse.urljoin(base, h), t))
    return out
