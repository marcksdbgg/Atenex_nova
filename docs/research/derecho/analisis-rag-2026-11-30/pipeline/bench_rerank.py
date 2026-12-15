"""GPU reranker measurements (BGE-FT, the checkpoint the harness used), read-only over the benchmark.

For the 20 latency items (and the pair-length census over all 424 pools):
  base       rerank_v2.Scorer('BGE-FT') unchanged: fp32 weights, eager attention, fp16 autocast, batch 4, cap 1024,
             one tokenizer call per pair, pool in first-stage order (what the harness ran);
  variants   batched tokenization + length-sorted batches; batch 16/32; sdpa; fp16 / bf16 weights; cap 512;
             candidate depth 100 / 50 / 30 (first-stage order).
For each variant: wall time per item (cuda synchronised), max |score - recorded score|, identical full order,
identical Q5 ordering (post_process) and identical packed set (incremental packer, verified exact in bench_arch).
Needs pools_ordered.json from bench_arch.py. Caps this process at 60 % of the GPU memory.
Run: <python with torch+transformers> -B -I bench_rerank.py
"""
import gc
import importlib.util
import json
import statistics as st
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, '/mnt/ssd/Atenex/Atenex_nova/backend')
import torch  # noqa: E402

import bench_cpu as BC  # noqa: E402
from atenex_nova.application.policies.evidence_profiles import get_profile  # noqa: E402
from atenex_nova.domain.services.evidence_ranking import RetrievalPolicy, order_by_scores, post_process  # noqa: E402
from atenex_nova.domain.services.sentence_citation import EvidencePassage, IndexedPassage, render_v2, sentence_spans  # noqa: E402

ROOT, BENCH, OUT = BC.ROOT, BC.BENCH, BC.OUT
load, sha, pct = BC.load, BC.sha, BC.pct
torch.cuda.set_per_process_memory_fraction(0.6)

spec = importlib.util.spec_from_file_location('rerank_v2', ROOT / 'experiments/natural-questions-v2/code/rerank_v2.py')
RV2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RV2)
CK = RV2.CKPT['BGE-FT']


class FastScorer:
    def __init__(self, dtype, attn, batch, cap=1024, sort=True):
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        self.tok = AutoTokenizer.from_pretrained(CK, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(CK, local_files_only=True, dtype=dtype,
                                                                        attn_implementation=attn).to('cuda').eval()
        self.autocast = dtype == torch.float32
        self.batch, self.cap, self.sort = batch, cap, sort

    def score(self, question, texts):
        enc = self.tok([question] * len(texts), texts, truncation='only_second', max_length=self.cap)
        ids = enc['input_ids']
        order = sorted(range(len(texts)), key=lambda i: -len(ids[i])) if self.sort else list(range(len(texts)))
        out = [0.0] * len(texts)
        for s in range(0, len(order), self.batch):
            chunk = order[s:s + self.batch]
            b = self.tok.pad({'input_ids': [ids[i] for i in chunk], 'attention_mask': [enc['attention_mask'][i] for i in chunk]},
                             padding=True, return_tensors='pt')
            with torch.inference_mode(), torch.autocast('cuda', dtype=torch.float16, enabled=self.autocast):
                logits = self.model(**{k: v.to('cuda') for k, v in b.items()}).logits.float().reshape(-1).cpu().tolist()
            for i, v in zip(chunk, logits):
                out[i] = v
        return out


def main():
    base, aj08, new, roles = BC.union_parts()
    passages = base + aj08 + new
    text = {p['id']: p['text'] for p in passages}
    role_of = {p['id']: roles.get(p['document_id'], '') for p in passages}
    ev = {p['id']: EvidencePassage(p['id'], p['text'], p['source_sha256'], p.get('page_start'), p.get('page_end'))
          for p in passages}
    items = {i['item_id']: i for i in load(BENCH / 'inputs/items-test.json')['items']}
    lat = load(OUT / 'latency-cap24k.json')
    pick = sorted(lat)
    rr = load(OUT / 'cache/rerank-scores.json')
    jobs = {j['item_id']: j for j in load(OUT / 'jobs-test-cap24k.json')['jobs']}
    pools = json.loads((HERE / 'pools_ordered.json').read_text())
    PROFILE = get_profile('legal-pe')
    res = {}

    from transformers import AutoTokenizer
    qtok = AutoTokenizer.from_pretrained('/home/mark/.cache/huggingface/hub/models--Qwen--Qwen3-8B/snapshots/'
                                         'b968826d9c46dd6066d109eabc6255188de91218', local_files_only=True)
    sep = len(qtok.encode('\n\n', add_special_tokens=False))
    block_cache = {}

    def pack(ordered, budget=24000):
        sel, used = [], 0
        for pid in ordered[:100]:
            alias = f'p{len(sel) + 1}'
            key = (pid, alias)
            if key not in block_cache:
                c = ev[pid]
                block_cache[key] = len(qtok.encode(render_v2([IndexedPassage(alias, c, tuple(sentence_spans(c.text)))]),
                                                   add_special_tokens=False))
            n = block_cache[key] + (sep if sel else 0)
            if used + n <= budget:
                sel.append(pid)
                used += n
        return sel

    # ---------------------------------------------------------------- pair-length census (BGE-FT tokenizer, all items)
    btok = AutoTokenizer.from_pretrained(CK, local_files_only=True)
    lens, qlens, plens = [], [], []
    for iid, v in pools.items():
        q = items[iid]['prompt']
        enc = btok([q] * 100, [text[p] for p in v['q5_pool']], truncation=False)['input_ids']
        lens += [len(e) for e in enc]
        qlens.append(len(btok(q)['input_ids']))
    for p in passages[::50]:
        plens.append(len(btok(p['text'], add_special_tokens=False)['input_ids']))
    res['pair_tokens'] = {'pairs': len(lens), 'p50': pct(lens, .5), 'p90': pct(lens, .9), 'p99': pct(lens, .99), 'max': max(lens),
                          'share_over_512': round(sum(x > 512 for x in lens) / len(lens), 4),
                          'share_over_1024': round(sum(x > 1024 for x in lens) / len(lens), 5),
                          'question_tokens_p50': pct(qlens, .5), 'question_tokens_p90': pct(qlens, .9),
                          'passage_tokens_p50_sample': pct(plens, .5), 'passage_tokens_p95_sample': pct(plens, .95),
                          'passage_sample_n': len(plens)}
    print('pair tokens', json.dumps(res['pair_tokens']), flush=True)

    ref_scores = {}

    def evaluate(name, scorer_fn, depth=100, warm=2, sorted_ids=False, keep=False):
        q0 = items[pick[0]]['prompt']
        for _ in range(warm):
            scorer_fn(q0, [text[p] for p in pools[pick[0]]['q5_pool'][:depth]])
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        T, diffs, rdiff = [], [], []
        same_full = same_q5 = same_pack = same_pack_set = same_pack_base = same_pack_set_base = 0
        top10 = []
        for iid in pick:
            q = items[iid]['prompt']
            pool = pools[iid]['q5_pool']
            head = sorted(pool) if sorted_ids else pool[:depth]
            torch.cuda.synchronize()
            s = time.perf_counter()
            sc = scorer_fn(q, [text[p] for p in head])
            torch.cuda.synchronize()
            T.append(time.perf_counter() - s)
            if sorted_ids:
                by = dict(zip(head, sc))
                head = pool
                sc = [by[p] for p in pool]
            if keep:
                ref_scores[iid] = dict(zip(head, sc))
            rec = rr[sha(q.encode())]
            if iid in ref_scores and not keep:
                base_s = ref_scores[iid]
                rdiff.append(max(abs(a - base_s[p]) for a, p in zip(sc, head)))
                rb = order_by_scores(pool, [base_s[p] for p in pool])
                ob = post_process(RetrievalPolicy.Q5, rb, text, role_of, PROFILE.demoted_roles)
                pb = pack(ob)
            diffs.append(max(abs(a - rec[p]) for a, p in zip(sc, head)))
            # tail beyond depth keeps first-stage order below every scored candidate
            full_scores = list(sc) + [min(sc) - 1 - k for k in range(len(pool) - depth)]
            ranked = order_by_scores(pool, full_scores)
            ranked_base = order_by_scores(pool, [rec[p] for p in pool])
            same_full += int(ranked == ranked_base)
            ordered = post_process(RetrievalPolicy.Q5, ranked, text, role_of, PROFILE.demoted_roles)
            same_q5 += int(ordered == jobs[iid]['ordered_top100'])
            pk = pack(ordered)
            same_pack += int(pk == jobs[iid]['packed_passage_ids'])
            same_pack_set += int(set(pk) == set(jobs[iid]['packed_passage_ids']))
            if iid in ref_scores and not keep:
                same_pack_base += int(pk == pb)
                same_pack_set_base += int(set(pk) == set(pb))
            top10.append(len(set(ranked[:10]) & set(ranked_base[:10])) / 10)
            jaccard = len(set(pk) & set(jobs[iid]['packed_passage_ids'])) / len(set(pk) | set(jobs[iid]['packed_passage_ids']))
            diffs[-1] = (diffs[-1], jaccard)
        n = len(pick)
        row = {'n': n, 'p50_ms': round(pct([t * 1000 for t in T], .5), 1), 'p95_ms': round(pct([t * 1000 for t in T], .95), 1),
               'min_ms': round(min(T) * 1000, 1), 'max_abs_score_diff_max': round(max(d for d, _ in diffs), 4),
               'full_order_identical': f'{same_full}/{n}', 'q5_ordering_identical': f'{same_q5}/{n}',
               'packed_set_identical': f'{same_pack}/{n}', 'packed_jaccard_mean': round(st.mean(j for _, j in diffs), 4),
               'packed_set_identical_as_set': f'{same_pack_set}/{n}',
               'vs_base_rerun': ({'max_abs_score_diff': round(max(rdiff), 4), 'packed_list_identical': f'{same_pack_base}/{n}',
                                  'packed_set_identical': f'{same_pack_set_base}/{n}'} if rdiff else None),
               'top10_overlap_mean': round(st.mean(top10), 3),
               'peak_mem_mb': round(torch.cuda.max_memory_allocated() / 2 ** 20)}
        print(f'{name:58s}', json.dumps(row), flush=True)
        res.setdefault('variants', {})[name] = row
        return row

    # sanity: the packer used here reproduces the benchmark packs from the recorded order
    res['packer_reproduces_job_packs'] = f'{sum(pack(jobs[i]["ordered_top100"]) == jobs[i]["packed_passage_ids"] for i in pick)}/{len(pick)}'
    print('packer reproduces', res['packer_reproduces_job_packs'], flush=True)

    sc = RV2.Scorer('BGE-FT')
    evaluate('base, ids sorted as in the rerank stage (reproduction check)', lambda q, t: sc.score(q, t)[0], sorted_ids=True)
    evaluate('base: harness Scorer (fp32 w, eager, autocast fp16, batch 4)', lambda q, t: sc.score(q, t)[0], keep=True)
    evaluate('base again, same order (run-to-run noise)', lambda q, t: sc.score(q, t)[0])
    del sc
    gc.collect(); torch.cuda.empty_cache()

    for dtype, attn, batch, label in ((torch.float32, 'eager', 8, 'fp32 w+autocast, eager, batch 8 sorted'),
                                      (torch.float32, 'sdpa', 32, 'fp32 w+autocast, sdpa, batch 32 sorted'),
                                      (torch.float16, 'sdpa', 32, 'fp16 w, sdpa, batch 32 sorted'),
                                      (torch.bfloat16, 'sdpa', 32, 'bf16 w, sdpa, batch 32 sorted')):
        fs = FastScorer(dtype, attn, batch)
        evaluate(label, fs.score)
        if dtype is torch.float16:
            fs.batch = 64
            evaluate('fp16 w, sdpa, batch 64 sorted', fs.score)
            fs.batch = 32
            fs.sort = False
            evaluate('fp16 w, sdpa, batch 32 unsorted', fs.score)
            fs.sort = True
            fs.cap = 512
            evaluate('fp16 w, sdpa, batch 32, cap 512 (truncates)', fs.score)
            fs.cap = 1024
            for depth in (50, 30):
                evaluate(f'fp16 w, sdpa, batch 32, depth {depth}', fs.score, depth=depth)
            # residual after a speculative H0-pool pass: only candidates new in the Q5 pool
            T, new = [], []
            for iid in pick:
                q = items[iid]['prompt']
                extra = [p for p in pools[iid]['q5_pool'] if p not in set(pools[iid]['h0_pool'])]
                new.append(len(extra))
                torch.cuda.synchronize(); s = time.perf_counter()
                if extra:
                    fs.score(q, [text[p] for p in extra])
                torch.cuda.synchronize(); T.append(time.perf_counter() - s)
            T2 = []
            for iid in pick:
                q = items[iid]['prompt']
                torch.cuda.synchronize(); s = time.perf_counter()
                fs.score(q, [text[p] for p in pools[iid]['h0_pool']])
                torch.cuda.synchronize(); T2.append(time.perf_counter() - s)
            res['speculative_h0'] = {'h0_pool_pass_p50_ms': round(pct([t * 1000 for t in T2], .5), 1),
                                     'residual_new_candidates_p50': pct(new, .5),
                                     'residual_pass_p50_ms': round(pct([t * 1000 for t in T], .5), 1)}
            print('speculative', json.dumps(res['speculative_h0']), flush=True)
        del fs
        gc.collect(); torch.cuda.empty_cache()
    (HERE / 'bench_rerank_results.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print('written', flush=True)


if __name__ == '__main__':
    main()
