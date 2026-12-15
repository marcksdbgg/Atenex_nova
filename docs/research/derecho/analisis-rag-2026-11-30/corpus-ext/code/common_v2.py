"""Adaptación de experimentos/e4/common.py para el índice estructural v2: mismas funciones, pero sobre corpus-v2.pkl, y
catálogo NORMS_V2 = NORMS de E4 + normas nuevas de corpus-ext (work/norms_new.json). El módulo original no se modifica;
se carga por ruta (solo lectura) y se sustituyen corpus() y NORMS."""
import importlib.util, json, pickle
from functools import lru_cache
from pathlib import Path
EXT = Path(__file__).resolve().parents[1]; E4P = EXT.parent / 'experimentos/e4/common.py'
_spec = importlib.util.spec_from_file_location('e4common_ro', E4P); e4 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(e4)
@lru_cache(None)
def corpus():
    return pickle.load(open(EXT / 'corpus-v2.pkl', 'rb'))
e4.corpus = corpus                      # las funciones de e4 resuelven corpus() en su propio módulo
e4.doc_passages.cache_clear(); e4.doc_text.cache_clear(); e4.build_vocab.cache_clear()
doc_passages, doc_text, dump = e4.doc_passages, e4.doc_text, e4.dump
from norms_new import NORMS_NEW  # noqa: E402  (catálogo versionado; regenerable desde work/norms_new.json)
NORMS = dict(e4.NORMS)
for k, (name, docs) in NORMS_NEW.items():
    if k in NORMS: NORMS[k] = (NORMS[k][0], docs + [d for d in NORMS[k][1] if d not in docs])   # edición nueva primero
    else: NORMS[k] = (name, docs)
E4 = EXT
