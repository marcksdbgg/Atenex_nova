"""How far the additive token count (each rendered block tokenized once) drifts from the exact count of the whole
rendered evidence block, for the 20 latency items (Qwen3 tokenizer, as the harness). Read-only; CPU only.
Run: <python with transformers> -B -I check_drift.py
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, '/mnt/ssd/Atenex/Atenex_nova/backend')
import bench_cpu as BC  # noqa: E402
from atenex_nova.domain.services.sentence_citation import EvidencePassage, IndexedPassage, render_v2, sentence_spans  # noqa: E402

from transformers import AutoTokenizer  # noqa: E402

tok = AutoTokenizer.from_pretrained('/home/mark/.cache/huggingface/hub/models--Qwen--Qwen3-8B/snapshots/'
                                    'b968826d9c46dd6066d109eabc6255188de91218', local_files_only=True)
base, aj08, new, _ = BC.union_parts()
ev = {p['id']: EvidencePassage(p['id'], p['text'], p['source_sha256'], p.get('page_start'), p.get('page_end'))
      for p in base + aj08 + new}
jobs = {j['item_id']: j for j in BC.load(BC.OUT / 'jobs-test-cap24k.json')['jobs']}
lat = BC.load(BC.OUT / 'latency-cap24k.json')
enc = lambda t: len(tok.encode(t, add_special_tokens=False))  # noqa: E731
sep = enc('\n\n')
rows = []
for iid in sorted(lat):
    sel = [ev[p] for p in jobs[iid]['packed_passage_ids']]
    idx = [IndexedPassage(f'p{k}', c, tuple(sentence_spans(c.text))) for k, c in enumerate(sel, 1)]
    full = enc(render_v2(idx))
    additive = sum(enc(render_v2([x])) for x in idx) + sep * (len(idx) - 1)
    # alias-free block counted once at ingestion ("[pX]" placeholder), alias digits added at request time
    rows.append({'item': iid, 'full': full, 'additive': additive, 'diff': full - additive})
d = [r['diff'] for r in rows]
out = {'n': len(rows), 'diff_min': min(d), 'diff_max': max(d), 'diff_values': sorted(d),
       'relative_max': max(abs(r['diff']) / r['full'] for r in rows)}
print(json.dumps(out))
(HERE / 'check_drift_results.json').write_text(json.dumps({'summary': out, 'rows': rows}, indent=1))
