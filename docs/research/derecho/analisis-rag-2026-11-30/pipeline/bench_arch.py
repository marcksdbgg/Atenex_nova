"""CPU measurements for the architecture report (read-only over the benchmark; no network, no GPU, no LLM call).

Extends bench_cpu.py (imported for corpus loading and the literal harness BM25 class):
  A  first stage, n=20 latency items: harness Python path vs a bit-exact numpy BM25 + numpy RRF, plus a
     top-N truncated RRF with an exactness certificate; product local BM25 fallback cost (n=3);
  A2 all 424 items: Q5 pool vs H0 pool overlap (how much of the reranking can start before the rewrite returns);
  B  Q5 post-processing (dedup + role prior) on the recorded reranker scores, n=20;
  C  packing, n=20: harness packer (Qwen3 tokenizer, O(n^2) re-render) decomposed, and an incremental exact packer
     (each passage block tokenized once) checked for identical selection; chars3 counter;
  E  generation API time vs output tokens (latency-cap24k.json, n=20).
Writes bench_arch_results.json and pools_ordered.json (first-stage order of every item, for bench_rerank.py) here.
Run: <python with numpy+transformers> -B -I bench_arch.py
"""
import json
import math
import re
import statistics as st
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, '/mnt/ssd/Atenex/Atenex_nova/backend')
import numpy as np  # noqa: E402

import bench_cpu as BC  # noqa: E402  (union_parts, vectors, BM25 literal copy, fast_first_stage, pct)
from atenex_nova.application.evidence_answer import AnswerSettings, EvidenceBudget, window_sized_packer  # noqa: E402
from atenex_nova.application.policies.evidence_profiles import get_profile  # noqa: E402
from atenex_nova.domain.services.context_budget import ContextLimits, EvidenceBudgetPolicy  # noqa: E402
from atenex_nova.domain.services.evidence_ranking import (  # noqa: E402
    RetrievalPolicy, order_by_scores, post_process, rank_order, rrf)
from atenex_nova.domain.services.sentence_citation import (  # noqa: E402
    AnswerContract, EvidencePassage, IndexedPassage, build_prompt, render_v2, sentence_spans)

ROOT, BENCH, OUT = BC.ROOT, BC.BENCH, BC.OUT
load, sha, pct = BC.load, BC.sha, BC.pct


def summ(name, v, scale=1000.0, unit='ms'):
    v = [x * scale for x in v]
    row = {'n': len(v), 'p50': round(pct(v, .5), 3), 'p95': round(pct(v, .95), 3), 'min': round(min(v), 3),
           'max': round(max(v), 3), 'unit': unit}
    print(f'{name:64s} n={row["n"]:3d} p50={row["p50"]:10.3f} p95={row["p95"]:10.3f} min={row["min"]:10.3f} '
          f'max={row["max"]:10.3f} {unit}', flush=True)
    return row


class NpBM25:
    """Bit-exact numpy version of the harness BM25 (same per-posting arithmetic, same per-document addition order)."""

    def __init__(self, bm):
        self.n = bm.n
        self.terms = {}
        idx_parts, f_parts = [], []
        off = 0
        for term, posting in bm.postings.items():
            a = np.fromiter((i for i, _ in posting), dtype=np.int64, count=len(posting))
            b = np.fromiter((f for _, f in posting), dtype=np.float64, count=len(posting))
            idx_parts.append(a)
            f_parts.append(b)
            self.terms[term] = (off, off + len(posting))
            off += len(posting)
        self.idx = np.concatenate(idx_parts)
        self.f = np.concatenate(f_parts)
        lengths = np.asarray(bm.lengths, dtype=np.float64)
        avg = bm.average_length or 1
        # python: frequency + 1.5 * (.25 + .75 * lengths[index] / avg)
        self.den = self.f + 1.5 * (.25 + .75 * lengths[self.idx] / avg)

    def scores(self, query):
        sel_i, sel_v = [], []
        for term in sorted(set(re.findall(r"\w+", query.lower()))):
            a, b = self.terms.get(term, (0, 0))
            dfreq = b - a
            idf = math.log(1 + (self.n - dfreq + .5) / (dfreq + .5))
            if dfreq:
                sel_i.append(self.idx[a:b])
                sel_v.append(idf * self.f[a:b] * 2.5 / self.den[a:b])
        if not sel_i:
            return np.zeros(self.n)
        return np.bincount(np.concatenate(sel_i), weights=np.concatenate(sel_v), minlength=self.n)


def truncated_rrf(score_arrays, depth=2000, pool_size=100, k=60):
    """RRF over each list's top ``depth`` only; certified exact when no candidate outside every top-depth list can
    reach the 100th fused score (its fused score is < L / (k + depth + 1))."""
    fused = {}
    for s in score_arrays:
        part = np.argpartition(-s, depth)[:depth]
        part = part[np.lexsort((part, -s[part]))]  # (-score, index), as rank_order
        for r, i in enumerate(part.tolist(), 1):
            fused[i] = fused.get(i, 0.0) + 1.0 / (k + r)
    order = sorted(fused, key=lambda i: (-fused[i], i))[:pool_size]
    certificate = fused[order[-1]] > len(score_arrays) / (k + depth + 1)
    return order, certificate


def main():
    res = {}
    base, aj08, new, roles = BC.union_parts()
    passages = base + aj08 + new
    ids = [p['id'] for p in passages]
    text = {p['id']: p['text'] for p in passages}
    role_of = {p['id']: roles.get(p['document_id'], '') for p in passages}
    t0 = time.perf_counter()
    bm = BC.BM25([p['text'] for p in passages])
    res['bm25_python_index_build_s'] = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    nbm = NpBM25(bm)
    res['bm25_numpy_index_build_s'] = round(time.perf_counter() - t0, 2)
    res['bm25_postings'] = int(len(nbm.idx))
    print('bm25 python build', res['bm25_python_index_build_s'], 'numpy build', res['bm25_numpy_index_build_s'],
          'postings', res['bm25_postings'], flush=True)
    m = np.vstack([BC.vectors(ROOT / 'experiments/natural-questions-v2/full-corpus/embeddings', [p['id'] for p in base]),
                   BC.vectors(ROOT / 'experiments/aj08-closure-v1/embeddings', [p['id'] for p in aj08]),
                   BC.vectors(OUT / 'embeddings-new', [p['id'] for p in new])]).astype(np.float64)
    m = m / np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-12, None)
    m32 = m.astype(np.float32)
    m384 = m32[:, :384] / np.linalg.norm(m32[:, :384], axis=1, keepdims=True)

    items = {i['item_id']: i for i in load(BENCH / 'inputs/items-test.json')['items']}
    rewrites = load(OUT / 'cache/rewrites.json')
    qvecs = load(OUT / 'cache/query-vectors.json')
    lat = load(OUT / 'latency-cap24k.json')
    pick = sorted(lat)
    pools_rec = load(OUT / 'cache/pools-test.json')
    rr = load(OUT / 'cache/rerank-scores.json')
    jobs = {j['item_id']: j for j in load(OUT / 'jobs-test-cap24k.json')['jobs']}

    def qv(t):
        v = np.asarray(qvecs[t], dtype=np.float64)
        return v / (np.linalg.norm(v) or 1.0)

    # ------------------------------------------------------------------ A. first stage (n = 20 latency items)
    T = defaultdict(list)
    chk = defaultdict(int)
    for iid in pick:
        q, rw = items[iid]['prompt'], rewrites[iid]['rewrite']
        v1, v2 = qv(q), qv(rw)
        # harness path, literally (Lexical -> BM25.scores, Dense -> (m @ v).tolist(), first_stage -> rank_order + rrf)
        s = time.perf_counter(); l1 = bm.scores(q); T['harness bm25(question)'].append(time.perf_counter() - s)
        s = time.perf_counter(); d1 = (m @ v1).tolist(); T['harness dense(question) f64 matmul+tolist'].append(time.perf_counter() - s)
        s = time.perf_counter(); l2 = bm.scores(rw); T['harness bm25(rewrite)'].append(time.perf_counter() - s)
        s = time.perf_counter(); d2 = (m @ v2).tolist(); T['harness dense(rewrite) f64 matmul+tolist'].append(time.perf_counter() - s)
        s = time.perf_counter(); ro = [rank_order(x) for x in (l1, d1, l2, d2)]; T['harness rank_order x4 (python sort)'].append(time.perf_counter() - s)
        s = time.perf_counter(); order, _ = rrf(ro, [1.0] * 4); T['harness rrf (python)'].append(time.perf_counter() - s)
        pool = order[:100]
        T['harness first stage total (excl. rewrite API, query embedding)'].append(
            sum(T[k][-1] for k in list(T)[:6]))
        chk['harness_pool_equals_recorded'] += int(sorted(ids[i] for i in pool) == pools_rec[sha(q.encode())])
        # numpy, bit-exact
        s = time.perf_counter(); n1 = nbm.scores(q); T['numpy bm25(question)'].append(time.perf_counter() - s)
        s = time.perf_counter(); n2 = nbm.scores(rw); T['numpy bm25(rewrite)'].append(time.perf_counter() - s)
        chk['numpy_bm25_bit_identical_both'] += int(np.array_equal(n1, np.asarray(l1)) and np.array_equal(n2, np.asarray(l2)))
        s = time.perf_counter(); e1, e2 = m @ v1, m @ v2; T['numpy dense x2 f64 (no tolist)'].append(time.perf_counter() - s)
        s = time.perf_counter(); f1, f2 = m32 @ v1.astype(np.float32), m32 @ v2.astype(np.float32); T['numpy dense x2 f32'].append(time.perf_counter() - s)
        s = time.perf_counter(); fpool, _, _ = BC.fast_first_stage([n1, e1, n2, e2]); T['numpy rrf full argsort x4'].append(time.perf_counter() - s)
        chk['numpy_pool_identical_in_order'] += int(fpool == pool)
        T['numpy first stage total (bm25 x2 + dense f64 x2 + rrf)'].append(
            T['numpy bm25(question)'][-1] + T['numpy bm25(rewrite)'][-1] + T['numpy dense x2 f64 (no tolist)'][-1] + T['numpy rrf full argsort x4'][-1])
        s = time.perf_counter(); tpool, cert = truncated_rrf([n1, e1, n2, e2]); T['numpy truncated rrf (top 2000 per list)'].append(time.perf_counter() - s)
        chk['truncated_pool_identical_in_order'] += int(tpool == pool)
        chk['truncated_certificate_holds'] += int(cert)
        fpool32, _, _ = BC.fast_first_stage([n1, f1.astype(np.float64), n2, f2.astype(np.float64)])
        chk['f32_dense_pool_identical_in_order'] += int(fpool32 == pool)
        chk['f32_dense_pool_same_set'] += int(set(fpool32) == set(pool))
        # 384-d Matryoshka truncation (the product's embedding_profile=standard) -> different pool
        g1 = m384 @ (v1[:384] / np.linalg.norm(v1[:384])).astype(np.float32)
        g2 = m384 @ (v2[:384] / np.linalg.norm(v2[:384])).astype(np.float32)
        p384, _, _ = BC.fast_first_stage([n1, g1.astype(np.float64), n2, g2.astype(np.float64)])
        T['_overlap384'].append(len(set(p384) & set(pool)) / 100)
    res['A_first_stage'] = {k: summ('A ' + k, v) for k, v in T.items() if not k.startswith('_')}
    res['A_first_stage'].update({k: f'{v}/{len(pick)}' for k, v in chk.items()})
    res['A_first_stage']['pool_overlap_768_vs_384d_dense_mean'] = round(st.mean(T['_overlap384']), 3)
    print({k: f'{v}/{len(pick)}' for k, v in chk.items()}, 'overlap384', res['A_first_stage']['pool_overlap_768_vs_384d_dense_mean'], flush=True)

    # product local fallback BM25 (re-fits over the texts it is given on every call)
    from atenex_nova.infrastructure.embeddings.bm25_encoder import BM25SparseEncoder, StableSparseEncoder
    corpus_texts = [p['text'] for p in passages]
    PT = []
    for iid in pick[:3]:
        s = time.perf_counter(); BM25SparseEncoder().score(items[iid]['prompt'], corpus_texts); PT.append(time.perf_counter() - s)
    res['A_product_local_bm25_fallback_whole_corpus'] = summ('A product BM25SparseEncoder.score (refit per call, whole corpus)', PT, 1.0, 's')
    LT = []
    for iid in pick:
        s = time.perf_counter(); StableSparseEncoder._encode_lexical(items[iid]['prompt']); LT.append(time.perf_counter() - s)
    res['A_product_lexical_hash_query_encoding'] = summ('A product StableSparseEncoder lexical-hash query encoding', LT)

    # ------------------------------------------------------------------ A2. all items: Q5 pool vs H0 pool, saved orders
    pools_out, overlap, n_new = {}, [], []
    for iid, it in items.items():
        q = it['prompt']
        rw = rewrites.get(iid, {}).get('rewrite')
        if not rw:
            continue
        n1, n2 = nbm.scores(q), nbm.scores(rw)
        e1, e2 = m @ qv(q), m @ qv(rw)
        q5, _, _ = BC.fast_first_stage([n1, e1, n2, e2])
        h0, _, _ = BC.fast_first_stage([n1, e1])
        both = set(q5) & set(h0)
        overlap.append(len(both) / 100)
        n_new.append(100 - len(both))
        pools_out[iid] = {'q5_pool': [ids[i] for i in q5], 'h0_pool': [ids[i] for i in h0],
                          'q5_equals_recorded': sorted(ids[i] for i in q5) == pools_rec.get(sha(q.encode()))}
    (HERE / 'pools_ordered.json').write_text(json.dumps(pools_out))
    res['A2_h0_vs_q5_pool'] = {'items': len(overlap), 'overlap_mean': round(st.mean(overlap), 3),
                               'overlap_p50': pct(overlap, .5), 'overlap_p10': round(pct(overlap, .1), 3),
                               'new_candidates_after_rewrite_p50': pct(n_new, .5),
                               'new_candidates_after_rewrite_p90': pct(n_new, .9),
                               'q5_pool_equals_recorded': sum(v['q5_equals_recorded'] for v in pools_out.values())}
    print(json.dumps(res['A2_h0_vs_q5_pool']), flush=True)

    # ------------------------------------------------------------------ B. post-processing (n = 20)
    PROFILE = get_profile('legal-pe')
    D, removed, same_order = [], [], 0
    for iid in pick:
        sc = rr[sha(items[iid]['prompt'].encode())]
        pool = pools_out[iid]['q5_pool']
        reranked = order_by_scores(pool, [sc[p] for p in pool])
        s = time.perf_counter()
        out = post_process(RetrievalPolicy.Q5, reranked, text, role_of, PROFILE.demoted_roles)
        D.append(time.perf_counter() - s)
        removed.append(100 - len(out))
        same_order += int(out[:100] == jobs[iid]['ordered_top100'])
    res['B_post_process'] = summ('B dedup (5-shingle Jaccard 0.9) + role prior, 100 candidates', D)
    res['B_post_process'].update({'near_duplicates_removed_p50': pct(removed, .5), 'max': max(removed),
                                  'ordered_equals_job_ordered_top100': f'{same_order}/{len(pick)}'})

    # ------------------------------------------------------------------ C. packing (n = 20)
    from transformers import AutoTokenizer
    t0 = time.perf_counter()
    tok = AutoTokenizer.from_pretrained('/home/mark/.cache/huggingface/hub/models--Qwen--Qwen3-8B/snapshots/'
                                        'b968826d9c46dd6066d109eabc6255188de91218', local_files_only=True)
    res['C_tokenizer_load_s'] = round(time.perf_counter() - t0, 2)
    calls = {'n': 0, 'tokens': 0, 'seconds': 0.0, 'chars': 0}

    def count(t):
        s = time.perf_counter()
        n = len(tok.encode(t, add_special_tokens=False))
        calls['seconds'] += time.perf_counter() - s
        calls['n'] += 1
        calls['tokens'] += n
        calls['chars'] += len(t)
        return n

    split = {'seconds': 0.0, 'calls': 0}
    real_spans = sentence_spans

    SETTINGS = AnswerSettings(retrieval_policy=RetrievalPolicy.Q5, answer_contract=AnswerContract.V2,
                              evidence_budget=EvidenceBudget.WINDOW)
    LIMITS = ContextLimits(1_000_000, 16_000, 'model table 2026-11-13')
    ev = {p['id']: EvidencePassage(p['id'], p['text'], p['source_sha256'], p.get('page_start'), p.get('page_end'))
          for p in passages}
    instr = PROFILE.instructions[AnswerContract.V2]
    import atenex_nova.domain.services.sentence_citation as SC

    def timed_spans(t):
        s = time.perf_counter()
        out = real_spans(t)
        split['seconds'] += time.perf_counter() - s
        split['calls'] += 1
        return out

    packer = window_sized_packer(PROFILE, SETTINGS, ev, count, LIMITS, policy=EvidenceBudgetPolicy(max_evidence_tokens=24000))
    C = defaultdict(list)
    ck = defaultdict(int)
    hdr = []
    for iid in pick:
        q = items[iid]['prompt']
        ordered = jobs[iid]['ordered_top100']
        for k in calls:
            calls[k] = 0
        split['seconds'], split['calls'] = 0.0, 0
        SC.sentence_spans = timed_spans
        s = time.perf_counter()
        packed = packer.pack(q, ordered)
        t_pack = time.perf_counter() - s
        s = time.perf_counter()
        prompt, idx = build_prompt(AnswerContract.V2, q, packed, instruction=instr)
        t_prompt = time.perf_counter() - s
        SC.sentence_spans = real_spans
        C['harness pack + build_prompt (= latency pack_s)'].append(t_pack + t_prompt)
        C['  of which tokenizer.encode'].append(calls['seconds'])
        C['  of which sentence_spans (re-split on every render)'].append(split['seconds'])
        C['  of which rest (render strings, dataclasses)'].append(t_pack - calls['seconds'] - split['seconds'])
        C['_calls'].append(calls['n'])
        C['_tokens'].append(calls['tokens'])
        C['_split_calls'].append(split['calls'])
        ck['harness_pack_equals_job_packed_ids'] += int([p.id for p in packed] == jobs[iid]['packed_passage_ids'])
        ck['prompt_sha_equals_job'] += int(sha(prompt.encode()) == jobs[iid]['prompt_sha256'])

        # incremental exact packer: spans once per passage, each block tokenized once (batched), running sum
        s = time.perf_counter()
        budget = packer.budget(q)
        cands = [ev[p] for p in ordered[:100]]
        spans = [tuple(real_spans(c.text)) for c in cands]
        t_spans = time.perf_counter() - s
        # alias of a block = its position among the selected; a block is tokenized for the alias it would get
        s2 = time.perf_counter()
        sep = len(tok.encode('\n\n', add_special_tokens=False))
        sel, used = [], 0
        cache = {}
        for c, sp in zip(cands, spans):
            alias = f'p{len(sel) + 1}'
            key = (c.id, alias)
            if key not in cache:
                cache[key] = len(tok.encode(render_v2([IndexedPassage(alias, c, sp)]), add_special_tokens=False))
            n = cache[key] + (sep if sel else 0)
            if used + n <= budget:
                sel.append(c)
                used += n
        t_inc = time.perf_counter() - s2
        C['ALT incremental exact packer (spans once + one encode per block)'].append(t_spans + t_inc)
        C['  ALT of which sentence_spans once'].append(t_spans)
        ck['incremental_same_selection'] += int([p.id for p in sel] == [p.id for p in packed])
        ck['incremental_running_count_equals_full_render_count'] += int(used == len(tok.encode(render_v2(
            [IndexedPassage(f'p{k}', c, tuple(real_spans(c.text))) for k, c in enumerate(sel, 1)]), add_special_tokens=False)))
        # counts precomputed at ingestion (per passage, alias-independent part) -> request time = additions only
        s = time.perf_counter()
        _ = build_prompt(AnswerContract.V2, q, sel, instruction=instr)
        C['ALT final build_prompt only (counts precomputed)'].append(time.perf_counter() - s)
        # chars3 (product default counter) through the same O(n^2) packer
        pk3 = window_sized_packer(PROFILE, SETTINGS, ev, lambda t: (len(t) + 2) // 3, LIMITS,
                                  policy=EvidenceBudgetPolicy(max_evidence_tokens=24000))
        s = time.perf_counter()
        p3 = pk3.pack(q, ordered)
        C['product counter chars3, same O(n^2) packer, cap 24k'].append(time.perf_counter() - s)
        C['_chars3_n'].append(len(p3))
        # tokens spent on the header lines (fuente=<sha256> páginas=a-b)
        heads = '\n'.join(f'[{x.alias}] fuente={x.passage.source_sha256} páginas={x.passage.page_start}-{x.passage.page_end}'
                          for x in idx)
        hdr.append((len(tok.encode(heads, add_special_tokens=False)), len(idx), count(prompt)))
    res['C_packing'] = {k: summ('C ' + k, v) for k, v in C.items() if not k.startswith('_')}
    res['C_packing'].update({k: f'{v}/{len(pick)}' for k, v in ck.items()})
    res['C_packing'].update({
        'count_calls_per_question_p50': pct(C['_calls'], .5),
        'tokens_tokenized_per_question_p50': pct(C['_tokens'], .5),
        'sentence_spans_calls_per_question_p50': pct(C['_split_calls'], .5),
        'chars3_packed_passages_p50': pct(C['_chars3_n'], .5),
        'packed_passages_p50': pct([h[1] for h in hdr], .5),
        'header_line_tokens_p50': pct([h[0] for h in hdr], .5),
        'prompt_tokens_qwen_p50': pct([h[2] for h in hdr], .5),
        'header_share_of_prompt_p50': round(pct([h[0] / h[2] for h in hdr], .5), 4),
    })
    print(json.dumps({k: v for k, v in res['C_packing'].items() if not isinstance(v, dict)}, indent=1), flush=True)

    # ------------------------------------------------------------------ E. generation API time vs output tokens
    xs = [r['usage']['output_tokens'] for r in lat.values()]
    ys = [r['generation_api_s'] for r in lat.values()]
    mx, my = st.mean(xs), st.mean(ys)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    r = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    res['E_generation'] = {'n': len(xs), 'intercept_s': round(my - slope * mx, 3), 'seconds_per_output_token': round(slope, 5),
                           'output_tokens_per_second_marginal': round(1 / slope, 1), 'pearson_r': round(r, 3),
                           'output_tokens_p50': pct(xs, .5), 'input_tokens_p50': pct([r_['usage']['input_tokens'] for r_ in lat.values()], .5),
                           'mean_s_per_output_token_overall': round(st.mean(y / x for x, y in zip(xs, ys)), 5)}
    rw_lat = [r['rewrite_api_s'] for r in lat.values()]
    res['E_rewrite'] = {'rewrite_api_s_p50': round(pct(rw_lat, .5), 3), 'rewrite_api_s_p95': round(pct(rw_lat, .95), 3)}
    print(json.dumps(res['E_generation']), json.dumps(res['E_rewrite']), flush=True)
    (HERE / 'bench_arch_results.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print('written', HERE / 'bench_arch_results.json', flush=True)


if __name__ == '__main__':
    main()
