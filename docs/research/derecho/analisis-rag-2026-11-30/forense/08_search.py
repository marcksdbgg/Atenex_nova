"""Búsqueda regex en el corpus (solo lectura). Uso: 08_search.py 'DOC_REGEX' 'TEXT_REGEX' [max] [ctx]"""
import pickle, re, sys
from pathlib import Path
S = Path(__file__).resolve().parent
C = pickle.load(open(S/'corpus.pkl', 'rb')); P, T = C['P'], C['titles']
def search(doc_re, text_re, mx=6, ctx=160, quiet=False):
    d = re.compile(doc_re); t = re.compile(text_re, re.I | re.S); out = []
    for pid, p in P.items():
        if d.search(p['doc']):
            m = t.search(p['text'])
            if m:
                out.append(pid)
                if not quiet and len(out) <= mx:
                    s = p['text'][max(0, m.start()-60):m.end()+ctx].replace('\n', ' ')
                    print(f"  {pid} [{p['doc']} @{p['start']}] …{s}…")
    if not quiet: print(f'  -> {len(out)} pasajes; docs: {sorted({P[x]["doc"] for x in out})[:12]}')
    return out
if __name__ == '__main__':
    a = sys.argv[1:]
    search(a[0], a[1], int(a[2]) if len(a) > 2 else 6, int(a[3]) if len(a) > 3 else 160)
