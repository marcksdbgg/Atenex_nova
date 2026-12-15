"""Imprime el estado de los lotes pendientes de E3 (uno por línea)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import closed_book as CB
HERE = Path(__file__).resolve().parent
for meta in sorted(HERE.glob('runs/*/batch.json')):
    m = json.loads(meta.read_text())
    if 'cost_usd' in m:
        continue
    b = CB.http('GET', f'/messages/batches/{m["batch_id"]}')
    print(meta.parent.name, b['processing_status'], json.dumps(b.get('request_counts')))
