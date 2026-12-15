"""Conjunto de referencia del filtro de contaminación (ÚNICO uso de estos archivos): hashes de 13-gramas de palabras.
Fuentes: exams-benchmark-v1/inputs/items-*.json (prompt + opciones), inputs/questions/*.jsonl (stem, context, opciones)
y TODOS los archivos de acquisitions/exams-v1/ (PDF: pdftotext; páginas sin capa de texto: tesseract spa (tessdata fijada del proyecto) 150 dpi; JSON: todas
las cadenas). No se imprime ni se guarda texto: solo hashes y recuentos por fuente. Uso: python3 -I 02_contam_ref.py"""
import glob, hashlib, json, os, re, subprocess, sys, tempfile
from pathlib import Path
EXT = Path(__file__).resolve().parents[1]
R = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico')
B = R / 'experiments/exams-benchmark-v1/inputs'; A = R / 'acquisitions/exams-v1'
W = re.compile(r'\w+')
TESS = str(R / 'tools/tessdata-spa-cli-v1')
def grams(text, n=13):
    t = W.findall(text.lower())
    return {hashlib.blake2b(' '.join(t[i:i + n]).encode(), digest_size=8).hexdigest() for i in range(len(t) - n + 1)}
def strings(o):
    if isinstance(o, str): yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from strings(v)
    elif isinstance(o, list):
        for v in o: yield from strings(v)
def pdf_text(path):
    out = subprocess.run(['pdftotext', '-q', str(path), '-'], capture_output=True).stdout.decode('utf-8', 'replace')
    pages = out.split('\f'); ocr = 0
    for i, p in enumerate(pages):
        if len(''.join(p.split())) < 80 and i < len(pages) - 1 or (len(pages) == 1 and len(''.join(p.split())) < 80):
            with tempfile.TemporaryDirectory() as td:
                subprocess.run(['pdftoppm', '-r', '150', '-gray', '-f', str(i + 1), '-l', str(i + 1), '-png', str(path), td + '/p'], capture_output=True)
                for img in sorted(glob.glob(td + '/p*.png')):
                    t = subprocess.run(['tesseract', '--tessdata-dir', TESS, img, '-', '-l', 'spa', '--psm', '3'], capture_output=True).stdout.decode('utf-8', 'replace')
                    if len(''.join(t.split())) > len(''.join(p.split())): pages[i] = t; ocr += 1
    return '\n'.join(pages), ocr
ref = {}; stats = []
for f in sorted(glob.glob(str(B / 'items-*.json'))):
    x = json.loads(Path(f).read_bytes()); its = x['items'] if isinstance(x, dict) else x
    g = set()
    for it in its: g |= grams(' \n '.join(strings({k: it.get(k) for k in ('prompt', 'options')})))
    ref[f] = g; stats.append({'source': f, 'kind': 'items', 'records': len(its), 'grams': len(g)})
for f in sorted(glob.glob(str(B / 'questions/*.jsonl'))):
    g = set(); n = 0
    for line in open(f, encoding='utf-8'):
        if line.strip():
            q = json.loads(line); n += 1; g |= grams(' \n '.join(strings({k: q.get(k) for k in ('stem', 'context', 'options')})))
    ref[f] = g; stats.append({'source': f, 'kind': 'questions', 'records': n, 'grams': len(g)})
files = sorted(p for p in A.rglob('*') if p.is_file())
for i, p in enumerate(files):
    try:
        if p.suffix.lower() == '.pdf': t, ocr = pdf_text(p)
        elif p.suffix.lower() == '.json': t, ocr = ' \n '.join(strings(json.loads(p.read_bytes()))), 0
        else: continue
    except Exception as e:
        stats.append({'source': str(p), 'error': repr(e)[:200]}); continue
    g = grams(t); ref[str(p)] = g
    stats.append({'source': str(p), 'kind': 'exams-v1 ' + p.suffix.lower(), 'ocr_pages': ocr, 'grams': len(g)})
    print(i, len(files), p.name[:60], len(g), ocr, file=sys.stderr, flush=True)
allg = {}
for src, g in ref.items():
    for h in g: allg.setdefault(h, src)
(EXT / 'work').mkdir(exist_ok=True)
json.dump({'n': 13, 'tokenizer': r'\w+ sobre minúsculas', 'hash': 'blake2b-64 del 13-grama unido por espacios', 'sources': stats,
           'grams': allg}, open(EXT / 'work/contam_ref.json', 'w'))
print('fuentes', len(ref), 'ngramas', len(allg))
