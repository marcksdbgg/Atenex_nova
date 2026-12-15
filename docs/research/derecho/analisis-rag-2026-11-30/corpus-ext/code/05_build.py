"""Construye corpus-ext-2026-12: texto (pdftotext -raw por página; páginas sin capa de texto -> tesseract spa, tessdata
fijada del proyecto, 200 dpi, psm 3, oem 1), filtro de redundancia contra el corpus actual, filtro de contaminación
(13-gramas) y ventanas de pasajes con la función `windows` congelada de aj08 (1.200/1.000, page = form feeds + 1).
Uso: python3 -I -B 05_build.py   (lee DATA/downloads.jsonl y work/selection.json; escribe en DATA y work/)."""
import hashlib, importlib.util, json, os, pickle, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; EXT = HERE.parent; AN = EXT.parent
R = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico'); DATA = R / 'experiments/corpus-ext-2026-12'
spec = importlib.util.spec_from_file_location('aj08_common', R / 'experiments/aj08-closure-v1/code/common.py')
aj08 = importlib.util.module_from_spec(spec); spec.loader.exec_module(aj08)
TESS = str(aj08.TESSDATA); assert aj08.sha_file(aj08.TESSDATA / 'spa.traineddata') == aj08.TESSDATA_SPA_SHA
W = re.compile(r'\w+')
REDUNDANT = 0.80          # fracción de 13-gramas ya presentes en el corpus actual (o en un doc nuevo anterior) => redundante
OCR_PAGE_CAP = 9000       # tope global de páginas OCR (subido de 6.000 a 9.000 durante la extracción: con 6.000 quedaban 310 páginas y ~70 PDF sin OCR)
def h64(s): return int.from_bytes(hashlib.blake2b(s.encode(), digest_size=8).digest(), 'little', signed=False)
def gram_hashes(text, n=13):
    t = W.findall(text.lower())
    return [h64(' '.join(t[i:i + n])) for i in range(len(t) - n + 1)]
def gram_hex(text, n=13):
    t = W.findall(text.lower())
    return {hashlib.blake2b(' '.join(t[i:i + n]).encode(), digest_size=8).hexdigest() for i in range(len(t) - n + 1)}
def ocr_page(pdf, p):
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(['pdftoppm', '-r', '200', '-f', str(p), '-l', str(p), '-png', pdf, td + '/p'], capture_output=True, timeout=300)
        imgs = sorted(Path(td).glob('p*.png'))
        if not imgs: return ''
        r = subprocess.run(['tesseract', '--tessdata-dir', TESS, str(imgs[0]), '-', '-l', 'spa', '--oem', '1', '--psm', '3'], capture_output=True, timeout=300, env={**os.environ, 'OMP_THREAD_LIMIT': '1'})
        return r.stdout.decode('utf-8', 'replace')
ocr_used = 0
def extract_pdf(path, sha=None):
    """Caché por sha256 de la fuente (work/extract_cache) para no repetir OCR entre ejecuciones."""
    global ocr_used
    if sha:
        cf = EXT / 'work/extract_cache' / (sha + '.json')
        if cf.exists():
            x = json.load(open(cf)); ocr_used += sum(p['modality'] == 'ocr' for p in x['pages']); return x['text'], x['pages']
        text, pages = extract_pdf(path); cf.parent.mkdir(exist_ok=True); json.dump({'text': text, 'pages': pages}, open(cf, 'w'), ensure_ascii=False)
        return text, pages
    raw = subprocess.run(['pdftotext', '-raw', str(path), '-'], capture_output=True, timeout=600).stdout.decode('utf-8', 'replace')
    parts = raw.split('\f')
    n = len(parts) - 1 if parts and parts[-1] == '' else len(parts)
    parts = parts[:n]; method = ['pdftotext-raw'] * n
    low = [i for i in range(n) if len(''.join(parts[i].split())) < 40]
    if low and ocr_used + len(low) <= OCR_PAGE_CAP:
        with ThreadPoolExecutor(6) as ex:
            res = list(ex.map(lambda i: ocr_page(str(path), i + 1), low))
        ocr_used += len(low)
        for i, t in zip(low, res):
            if len(''.join(t.split())) > len(''.join(parts[i].split())):
                parts[i] = t; method[i] = 'tesseract-spa-psm3-oem1-200dpi (empty_text_layer)'
            elif not ''.join(parts[i].split()):
                parts[i] = ''; method[i] = 'blank (empty text layer and empty OCR)'
    elif low:
        for i in low: method[i] = 'pdftotext-raw (OCR omitido: tope global de páginas OCR)'
    text = '\f'.join(parts)
    pages = [{'page': i + 1, 'method': method[i], 'modality': 'ocr' if method[i].startswith('tesseract') else ('blank' if method[i].startswith('blank') or not ''.join(parts[i].split()) else 'native'),
              'characters': len(parts[i]), 'nonspace_characters': len(''.join(parts[i].split())), 'text_sha256': aj08.sha(parts[i].encode())} for i in range(n)]
    return text, pages
def warm():
    """Solo extracción (llena la caché) de lo ya descargado: python3 -I -B 05_build.py --warm
    Cuenta las páginas OCR ya en caché para respetar el tope global; rehace los PDF cacheados con páginas sin OCR por tope."""
    global ocr_used
    for f in (EXT / 'work/extract_cache').glob('*.json'):
        x = json.load(open(f))
        if any('OCR omitido' in p['method'] for p in x['pages']): f.unlink(); continue
        ocr_used += sum(p['modality'] == 'ocr' for p in x['pages'])
    print('ocr en caché', ocr_used, flush=True)
    for l in open(DATA / 'downloads.jsonl'):
        x = json.loads(l)
        if x['status'] == 'ok' and x['kind'] == 'pdf' and not (EXT / 'work/extract_cache' / (x['sha256'] + '.json')).exists():
            try: extract_pdf(DATA / x['file'], x['sha256']); print('warm', x['id'], ocr_used, flush=True)
            except Exception as e: print('warm-err', x['id'], repr(e)[:100], flush=True)
def main():
    t0 = time.time()
    sel = json.load(open(EXT / 'work/selection.json'))        # [{id, category, title, ... , source_role, binding_force, subjects}]
    dl = {}
    for l in open(DATA / 'downloads.jsonl'):
        x = json.loads(l)
        if x['status'] == 'ok': dl[x['id']] = x
    ref = json.load(open(EXT / 'work/contam_ref.json')); refg = ref['grams']
    # 13-gramas del corpus actual (forense/corpus.pkl, solo lectura)
    cache = EXT / 'work/existing_grams.npy'
    if cache.exists(): ex = np.load(cache)
    else:
        C = pickle.load(open(AN / 'forense/corpus.pkl', 'rb'))
        acc = []
        for v in C['P'].values(): acc.extend(gram_hashes(v['text']))
        ex = np.unique(np.array(acc, dtype=np.uint64)); np.save(cache, ex); del C, acc
    print('existing grams', len(ex), round(time.time() - t0), flush=True)
    (DATA / 'text').mkdir(exist_ok=True); (DATA / 'pages').mkdir(exist_ok=True)
    docs, passages, excluded, new_grams, seen_sha = [], [], [], set(), {}
    for s in sel:
        x = dl.get(s['id'])
        if x is None: continue
        path = DATA / x['file']; b = path.read_bytes()
        assert hashlib.sha256(b).hexdigest() == x['sha256'], s['id']
        did = s['id'] + '-F01'
        base = {'document_id': did, 'request_id': s['id'], 'category': s['category'], 'title': s['title'], 'url': x['url'], 'source_sha256': x['sha256']}
        if x['kind'] != 'pdf':
            excluded.append({**base, 'reason': f"formato {x['kind']} sin extractor local"}); continue
        try: text, pages = extract_pdf(path, x['sha256'])
        except Exception as e:
            excluded.append({**base, 'reason': 'error de extracción ' + repr(e)[:100]}); continue
        ns = len(''.join(text.split()))
        if ns < 300:
            excluded.append({**base, 'reason': f'sin texto útil tras extracción/OCR ({ns} caracteres no blancos)', 'pages': len(pages)}); continue
        esha = aj08.sha(text.encode())
        if esha in seen_sha:
            excluded.append({**base, 'reason': 'texto extraído idéntico a ' + seen_sha[esha]}); continue
        gh = gram_hex(text)
        hits = [g for g in gh if g in refg]
        if hits:
            srcs = sorted({os.path.basename(refg[g]) for g in hits})
            excluded.append({**base, 'reason': 'contaminación: comparte 13-gramas con preguntas/cuadernillos/solucionarios', 'shared_13grams': len(hits),
                             'doc_13grams': len(gh), 'matched_reference_files': srcs[:20]}); continue
        gi = np.array(gram_hashes(text), dtype=np.uint64); gu = np.unique(gi)
        f_old = float((ex[np.minimum(np.searchsorted(ex, gu), len(ex) - 1)] == gu).mean()) if len(gu) else 1.0  # ex: único y ordenado
        f_new = (sum(1 for g in gu.tolist() if g in new_grams) / len(gu)) if len(gu) else 1.0
        if f_old >= REDUNDANT or f_new >= REDUNDANT:
            excluded.append({**base, 'reason': f'redundante: {f_old:.2%} de sus 13-gramas ya en el corpus actual; {f_new:.2%} en documentos nuevos anteriores'}); continue
        seen_sha[esha] = did; new_grams.update(gu.tolist())
        (DATA / f'text/{did}.txt').write_text(text, encoding='utf-8')
        json.dump({'document_id': did, 'source_sha256': x['sha256'], 'extraction_sha256': esha, 'pages': pages}, open(DATA / f'pages/{did}.json', 'w'), ensure_ascii=False, indent=0)
        ps = aj08.windows(did, x['sha256'], esha, text); passages += ps
        if s['category'] in (3, 4):   # título: añade la sumilla oficial («LEY QUE …», «DECRETO LEGISLATIVO QUE …») si aparece al inicio
            head = ' '.join(text[:3000].split())
            m = re.search(r'((?:LEY|DECRETO LEGISLATIVO)\s+(?:QUE|DEL|DE LA|DE|GENERAL|ORG[ÁA]NICA)\b[^.]{10,220}?)(?=\s+(?:LEY|DECRETO|EL PRESIDENTE|POR CUANTO|Art[íi]culo|ART[ÍI]CULO|CONSIDERANDO|T[ÍI]TULO)\b)', head)
            if m: base['title'] = s['title'] + ' — ' + m.group(1).strip()[:220]
        n_ocr = sum(p['modality'] == 'ocr' for p in pages); n_blank = sum(p['modality'] == 'blank' for p in pages)
        docs.append({**base, 'source_role': s['source_role'], 'binding_force': s.get('binding_force'), 'issuer': s.get('issuer'), 'subjects': s.get('subjects', []),
                     'inclusion_reason': s['reason'], 'final_url': x.get('final_url'), 'downloaded_at_utc': x['downloaded_at_utc'], 'source_bytes': x['bytes'],
                     'source_path': str(path), 'extraction_method': 'pdftotext -raw' + (' + tesseract spa (páginas listadas)' if n_ocr else ''),
                     'extraction_sha256': esha, 'characters': len(text), 'pages': len(pages), 'native_pages': len(pages) - n_ocr - n_blank, 'ocr_pages': n_ocr,
                     'blank_pages': n_blank, 'overlap_with_existing_corpus': round(f_old, 4), 'pages_file': f'pages/{did}.json', 'text_file': f'text/{did}.txt',
                     'passages': len(ps), 'norm': s.get('norm'), 'source_status': 'Verified (sha256 re-hashed against downloads.jsonl)',
                     'review_status': 'Planned (sin revisión jurídica ni visual)', 'contamination_check': 'Verified (0 13-gramas compartidos)'})
        print(len(docs), did, len(ps), n_ocr, round(f_old, 3), flush=True)
    ids = [p['id'] for p in passages]; assert len(ids) == len(set(ids))
    C = pickle.load(open(AN / 'forense/corpus.pkl', 'rb'))
    assert not set(ids) & set(C['P']); assert not {d['document_id'] for d in docs} & {v['doc'] for v in C['P'].values()}
    json.dump(passages, open(DATA / 'passages.json', 'w'), ensure_ascii=False)
    man = {'corpus_version': 'corpus-ext-2026-12', 'status': 'Implemented', 'experimental_outcome': 'not_evaluated',
           'criteria': str(EXT / '00_criterios.md'), 'union_rule': 'corpus-v2 = forense/corpus.pkl (85.662 pasajes, sin cambios) + este passages.json',
           'conventions_reused': {'windowing': 'aj08 common.windows (1.200/1.000)', 'ocr': 'tesseract spa oem1 psm3 200 dpi, tessdata-spa-cli-v1 (sha256 fijado)',
                                  'document_id': '<job id>-F01', 'passage_id': "'p-' + digest(passage)[:20]"},
           'redundancy_threshold': REDUNDANT, 'ocr_pages_used': ocr_used, 'ocr_page_cap': OCR_PAGE_CAP,
           'contamination_reference': {k: ref[k] for k in ('n', 'tokenizer', 'hash')} | {'sources': len(ref['sources']), 'grams': len(refg)},
           'documents': docs, 'excluded': excluded}
    json.dump(man, open(DATA / 'manifest.json', 'w'), ensure_ascii=False, indent=1)
    build = {'documents': len(docs), 'passages': len(passages), 'excluded': len(excluded), 'characters': sum(d['characters'] for d in docs),
             'pages': sum(d['pages'] for d in docs), 'ocr_pages': sum(d['ocr_pages'] for d in docs), 'passages_sha256': aj08.sha_file(DATA / 'passages.json'),
             'manifest_sha256': aj08.sha_file(DATA / 'manifest.json'), 'wall_seconds': round(time.time() - t0, 1), 'code_sha256': aj08.sha_file(Path(__file__))}
    json.dump(build, open(DATA / 'build.json', 'w'), indent=1); print(json.dumps(build))
    # catálogo de normas nuevas para el índice estructural v2 (clave -> nombre, documentos)
    norms = {}
    for d in docs:
        if d.get('norm'):
            norms.setdefault(d['norm'], {'name': d['title'], 'docs': []})['docs'].append(d['document_id'])
    json.dump(norms, open(EXT / 'work/norms_new.json', 'w'), ensure_ascii=False, indent=1)
warm() if '--warm' in sys.argv else main()
