"""Interleaved A/B of BGE-FT reranker configurations (bench_rerank.py runs configurations one after another and the
shared desktop GPU drifted: same configuration 2.5 s early, 3.1 s late). Here every (item, repetition) runs all
configurations in a rotated order, so clock and thermal drift hit them equally. Times split into CPU tokenization and
GPU forward (cuda synchronised). 20 latency items x 3 repetitions. Read-only; caps GPU memory at 60 %.
Run: <python with torch+transformers> -B -I bench_rerank_ab.py
"""
import importlib.util
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, '/mnt/ssd/Atenex/Atenex_nova/backend')
import torch  # noqa: E402

import bench_cpu as BC  # noqa: E402

torch.cuda.set_per_process_memory_fraction(0.6)
spec = importlib.util.spec_from_file_location('rerank_v2', BC.ROOT / 'experiments/natural-questions-v2/code/rerank_v2.py')
RV2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RV2)
CK = RV2.CKPT['BGE-FT']


def main():
    from transformers import AutoModelForSequenceClassification
    base, aj08, new, _ = BC.union_parts()
    text = {p['id']: p['text'] for p in base + aj08 + new}
    items = {i['item_id']: i for i in BC.load(BC.BENCH / 'inputs/items-test.json')['items']}
    pick = sorted(BC.load(BC.OUT / 'latency-cap24k.json'))
    pools = json.loads((HERE / 'pools_ordered.json').read_text())
    sc = RV2.Scorer('BGE-FT')                      # fp32 weights, eager (the harness)
    tok, m32 = sc.tok, sc.model
    m16 = AutoModelForSequenceClassification.from_pretrained(CK, local_files_only=True, dtype=torch.float16,
                                                             attn_implementation='sdpa').to('cuda').eval()

    def batched(model, q, texts, batch, autocast, attn=None):
        if attn:
            model.set_attn_implementation(attn)
        s = time.perf_counter()
        enc = tok([q] * len(texts), texts, truncation='only_second', max_length=1024)
        order = sorted(range(len(texts)), key=lambda i: -len(enc['input_ids'][i]))
        t_tok = time.perf_counter() - s
        g = 0.0
        for k in range(0, len(order), batch):
            ch = order[k:k + batch]
            s = time.perf_counter()
            b = tok.pad({'input_ids': [enc['input_ids'][i] for i in ch], 'attention_mask': [enc['attention_mask'][i] for i in ch]},
                        padding=True, return_tensors='pt')
            t_tok += time.perf_counter() - s
            s = time.perf_counter()
            with torch.inference_mode(), torch.autocast('cuda', dtype=torch.float16, enabled=autocast):
                model(**{kk: v.to('cuda') for kk, v in b.items()}).logits.float().cpu()
            torch.cuda.synchronize()
            g += time.perf_counter() - s
        return t_tok, g

    def harness(q, texts):
        m32.set_attn_implementation('eager')
        s = time.perf_counter()
        sc.score(q, texts)
        torch.cuda.synchronize()
        return None, time.perf_counter() - s

    configs = {
        'base harness (fp32 w, eager, autocast, batch 4, per-pair tokenization)': lambda q, t: harness(q, t),
        'fp32 w + autocast, sdpa, batch 32 sorted': lambda q, t: batched(m32, q, t, 32, True, 'sdpa'),
        'fp16 w, sdpa, batch 32 sorted': lambda q, t: batched(m16, q, t, 32, False),
        'fp16 w, sdpa, batch 16 sorted': lambda q, t: batched(m16, q, t, 16, False),
    }
    names = list(configs)
    for name in names:  # warm-up
        configs[name](items[pick[0]]['prompt'], [text[p] for p in pools[pick[0]]['q5_pool']])
    T = {n: [] for n in names}
    TOK = {n: [] for n in names}
    RES = []
    H0 = []
    for rep in range(3):
        for j, iid in enumerate(pick):
            q = items[iid]['prompt']
            texts = [text[p] for p in pools[iid]['q5_pool']]
            rot = names[(rep + j) % len(names):] + names[:(rep + j) % len(names)]
            for name in rot:
                torch.cuda.synchronize()
                s = time.perf_counter()
                t_tok, _ = configs[name](q, texts)
                T[name].append(time.perf_counter() - s)
                if t_tok is not None:
                    TOK[name].append(t_tok)
            h0 = set(pools[iid]['h0_pool'])
            extra = [text[p] for p in pools[iid]['q5_pool'] if p not in h0]
            s = time.perf_counter()
            if extra:
                batched(m16, q, extra, 32, False)
            RES.append(time.perf_counter() - s)
            s = time.perf_counter()
            batched(m16, q, [text[p] for p in pools[iid]['h0_pool']], 32, False)
            H0.append(time.perf_counter() - s)
        print('rep', rep, {n: round(BC.pct(v[-20:], .5) * 1000) for n, v in T.items()}, flush=True)
    res = {n: {'n': len(v), 'p50_ms': round(BC.pct(v, .5) * 1000, 1), 'p10_ms': round(BC.pct(v, .1) * 1000, 1),
               'p90_ms': round(BC.pct(v, .9) * 1000, 1),
               'cpu_tokenization_p50_ms': round(BC.pct(TOK[n], .5) * 1000, 1) if TOK[n] else None,
               'pairs_per_s_p50': round(100 / BC.pct(v, .5), 1)} for n, v in T.items()}
    res['residual_new_candidates_fp16_b32'] = {'n': len(RES), 'p50_ms': round(BC.pct(RES, .5) * 1000, 1),
                                               'p90_ms': round(BC.pct(RES, .9) * 1000, 1)}
    res['h0_pool_fp16_b32'] = {'n': len(H0), 'p50_ms': round(BC.pct(H0, .5) * 1000, 1), 'p90_ms': round(BC.pct(H0, .9) * 1000, 1)}
    print(json.dumps(res, indent=1), flush=True)
    (HERE / 'bench_rerank_ab_results.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print('written', flush=True)


if __name__ == '__main__':
    main()
