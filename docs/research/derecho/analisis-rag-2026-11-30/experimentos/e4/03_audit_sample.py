"""E4 paso 3a: muestras para medir a mano la precisión y el recall del extractor.
- Muestra A: 40 respuestas (20 por chat, semilla SEED). Se usó también para corregir el extractor (v1 -> v2), así que
  su puntuación v2 es optimista; la v1 queda en audit/v1/.
- Muestra B (reserva): 20 respuestas más (10 por chat, semilla SEED+1, sin repetir las de A), anotadas sin ver la
  salida del extractor (sample_B.txt solo trae el texto). Es la estimación sin sesgo del extractor final.
La anotación manual vive en audit/gold_A.json y audit/gold_B.json; la puntuación la calcula 03b_audit_score.py."""
import importlib.util
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BENCH, E4, SEED, dump  # noqa: E402

spec = importlib.util.spec_from_file_location('ex', E4 / '02_extract.py')
ex = importlib.util.module_from_spec(spec); spec.loader.exec_module(ex)

rng = random.Random(SEED)
items = sorted(i['item_id'] for i in json.loads((BENCH / 'inputs/items-test.json').read_bytes())['items'])
pick = {'CHAT-GPT-0': sorted(rng.sample(items, 20)), 'CHAT-CL-0': sorted(rng.sample(items, 20))}
rng_b = random.Random(SEED + 1)
pick_b = {c: sorted(rng_b.sample([i for i in items if i not in pick[c]], 10)) for c in pick}
dump(E4 / 'audit/sample_ids.json', {'A': pick, 'B': pick_b})
with open(E4 / 'audit/sample_B.txt', 'w') as fh:
    for cond, ids in pick_b.items():
        for iid in ids:
            r = json.loads((BENCH / f'responses/chats/{cond}__{iid}.json').read_bytes())
            fh.write(f'\n######## {cond} {iid}\n{ex.prep(r.get("text") or "").strip()}\n')
with open(E4 / 'audit/sample.txt', 'w') as fh:
    for cond, ids in pick.items():
        for iid in ids:
            r = json.loads((BENCH / f'responses/chats/{cond}__{iid}.json').read_bytes())
            cites, t = ex.extract(r.get('text') or '')
            fh.write(f'\n######## {cond} {iid}\n{t.strip()}\n--- extraídas:\n')
            for k, c in enumerate(cites):
                fh.write(f'  [{k}] {c["norm"]} art {c["art"]} ({c["how"]}: {c["norm_raw"]!r}) raw={c["raw"]!r}\n')
