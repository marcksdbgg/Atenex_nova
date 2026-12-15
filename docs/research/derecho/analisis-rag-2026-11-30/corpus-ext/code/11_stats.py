"""Conteos para el README (por categoría y sección): descargados, fallidos, excluidos por motivo, incluidos, pasajes, tamaño."""
import collections, json, re
from pathlib import Path
EXT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/corpus-ext-2026-12')
sel = {j['id']: j for j in json.load(open(EXT / 'work/selection.json'))}
dl = [json.loads(l) for l in open(DATA / 'downloads.jsonl')]
man = json.load(open(DATA / 'manifest.json')); ps = json.load(open(DATA / 'passages.json'))
def cat(i): j = sel.get(i, {}); return f"{j.get('category')}|{j.get('section', '')}"
out = {'downloads': collections.Counter(f"{x['category']}|{x['status']}" for x in dl),
       'download_bytes': sum(x.get('bytes', 0) for x in dl if x['status'] == 'ok'),
       'included_by_cat': collections.Counter(cat(d['request_id']) for d in man['documents']),
       'excluded_by_reason': collections.Counter(re.sub(r'[\d.,]+%?', '#', e['reason'])[:70] for e in man['excluded']),
       'excluded_by_cat_reason': collections.Counter(cat(e['request_id']) + ' :: ' + e['reason'].split(':')[0].split(' (')[0][:40] for e in man['excluded']),
       'passages': len(ps), 'chars': sum(d['characters'] for d in man['documents']),
       'words_in_passages_nooverlap_approx': None, 'pages': sum(d['pages'] for d in man['documents']), 'ocr_pages': sum(d['ocr_pages'] for d in man['documents'])}
W = re.compile(r'\w+')
out['words_approx'] = sum(len(W.findall(open(DATA / d['text_file'], encoding='utf-8').read())) for d in man['documents'])
out['tokens_approx_chars_div4'] = out['chars'] // 4
out['passages_by_cat'] = collections.Counter()
pc = collections.Counter(p['document_id'] for p in ps)
for d in man['documents']: out['passages_by_cat'][cat(d['request_id'])] += pc[d['document_id']]
json.dump(out, open(EXT / 'work/stats.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(out, ensure_ascii=False, indent=1))
