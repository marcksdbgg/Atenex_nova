"""E4 paso 3b: precisión y recall del extractor contra la anotación manual (audit/gold_*.json).
Unidad: mención (norma, artículo) por respuesta, comparada como multiconjunto; el inciso no cuenta.
Uso: python 03b_audit_score.py [A|B] [ruta del extractor]   (por defecto: A y 02_extract.py)."""
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BENCH, E4  # noqa: E402

which = sys.argv[1] if len(sys.argv) > 1 else 'A'
src = Path(sys.argv[2]) if len(sys.argv) > 2 else E4 / '02_extract.py'
spec = importlib.util.spec_from_file_location('ex', src)
ex = importlib.util.module_from_spec(spec); spec.loader.exec_module(ex)
gold = json.loads((E4 / f'audit/gold_{which}.json').read_bytes())['gold']
res, errors = {}, []
for cond, items in gold.items():
    tp = fp = fn = 0
    for iid, g in items.items():
        r = json.loads((BENCH / f'responses/chats/{cond}__{iid}.json').read_bytes())
        cites, _ = ex.extract(r.get('text') or '')
        got = Counter(f'{c["norm"]} {c["art"]}' for c in cites)
        want = Counter(g)
        inter = sum((got & want).values())
        tp += inter; fp += sum(got.values()) - inter; fn += sum(want.values()) - inter
        if got != want:
            errors.append({'cond': cond, 'item': iid, 'sobran': dict(got - want), 'faltan': dict(want - got)})
    res[cond] = {'responses': len(items), 'gold': tp + fn, 'extracted': tp + fp, 'tp': tp,
                 'precision': round(tp / (tp + fp), 3) if tp + fp else None, 'recall': round(tp / (tp + fn), 3)}
out = {'sample': which, 'extractor': src.name, 'by_system': res, 'errors': errors}
print(json.dumps(out, ensure_ascii=False, indent=1))
if len(sys.argv) <= 2 or sys.argv[2].endswith('02_extract.py'):
    (E4 / f'audit/score_{which}.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
