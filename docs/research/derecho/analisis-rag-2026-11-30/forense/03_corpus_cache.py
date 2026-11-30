"""Carga la unión del corpus (solo lectura) y guarda una caché pickle en el scratchpad para búsquedas."""
import json, pickle, hashlib
from pathlib import Path
ROOT = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico')
S = Path(__file__).resolve().parent
load = lambda p: json.loads(Path(p).read_bytes())
NEW = ROOT/'experiments/exams-corpus-v1'
man = load(NEW/'manifest.json'); u = man['union_definition']; sup = set(u['superseded_documents'])
base = [p for p in load(ROOT/'experiments/natural-questions-v2/full-corpus/passages.json') if p['document_id'] not in sup]
aj08 = load(ROOT/'experiments/aj08-corpus-v1/passages.json')
new = load(NEW/'passages.json'); new = new if isinstance(new, list) else new['passages']
BASE_MAN = ROOT/'snapshots/legal-v3-e36ec9c6b70a8cd6ed370598879b6270ad5e3fa7a952cc78badd68393399ac45/coverage-manifest-v3.json'
titles, roles = {}, {}
for d in load(BASE_MAN)['documents']:
    titles[d['document_id']] = d.get('title') or d.get('name') or ''; roles[d['document_id']] = d.get('source_role_declared', '')
for d in man['documents']:
    titles[d['document_id']] = d.get('title', ''); roles[d['document_id']] = d.get('source_role', '') or ''
ud = man.get('union_documents')
print(type(ud), (ud[:2] if isinstance(ud, list) else list(ud.items())[:2]))
try:
    am = load(ROOT/'experiments/aj08-corpus-v1/manifest.json')
    for d in am['documents']:
        titles.setdefault(d['document_id'], d.get('title', ''))
except Exception as e:
    print('aj08 manifest', e)
P = {}
for part, ps in (('legal-v3', base), ('aj08', aj08), ('exams-new', new)):
    for p in ps:
        P[p['id']] = {'doc': p['document_id'], 'text': p['text'], 'part': part, 'start': p.get('start'), 'end': p.get('end'), 'page': p.get('page_start')}
print(len(P), len({v['doc'] for v in P.values()}))
pickle.dump({'P': P, 'titles': titles, 'roles': roles}, open(S/'corpus.pkl', 'wb'))
import statistics
L = [len(v['text']) for v in P.values()]
print('chars p50', statistics.median(L), 'mean', sum(L)/len(L), 'max', max(L))
missing = {v['doc'] for v in P.values()} - set(titles)
print('docs sin título', len(missing), list(missing)[:5])
