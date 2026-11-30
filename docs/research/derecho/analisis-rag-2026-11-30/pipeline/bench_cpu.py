"""Read-only CPU microbenchmarks of the Atenex research harness path (exams-benchmark-v1 latency stage).

Nothing is written outside the scratchpad. No network, no GPU, no LLM call. Query vectors and rewrites come from the
benchmark caches (read-only). Run with: python -B -I bench_cpu.py  (PYTHONPATH is injected below).
"""
import hashlib
import json
import math
import re
import statistics as st
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, '/mnt/ssd/Atenex/Atenex_nova/backend')
import numpy as np  # noqa: E402

from atenex_nova.application.evidence_answer import AnswerSettings, EvidenceBudget, window_sized_packer  # noqa: E402
from atenex_nova.application.policies.evidence_profiles import get_profile  # noqa: E402
from atenex_nova.domain.services.context_budget import ContextLimits, EvidenceBudgetPolicy  # noqa: E402
from atenex_nova.domain.services.evidence_ranking import (  # noqa: E402
    RetrievalPolicy, first_stage, order_by_scores, post_process, rank_order, rrf)
from atenex_nova.domain.services.sentence_citation import (  # noqa: E402
    AnswerContract, EvidencePassage, build_prompt, index_passages, render_v2)

ROOT = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico')
BENCH = ROOT / 'experiments/exams-benchmark-v1'
OUT = BENCH / 'runs/atenex'
HERE = Path(__file__).resolve().parent
load = lambda p: json.loads(Path(p).read_bytes())  # noqa: E731
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731


def pct(v, p):
    v = sorted(v)
    k = (len(v) - 1) * p
    f = int(k)
    c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def summ(name, v, unit='ms', scale=1000.0):
    v = [x * scale for x in v]
    row = {'n': len(v), 'p50': round(pct(v, .5), 2), 'p95': round(pct(v, .95), 2), 'min': round(min(v), 2),
           'max': round(max(v), 2), 'unit': unit}
    print(f'{name:58s} n={row["n"]:3d} p50={row["p50"]:10.2f} p95={row["p95"]:10.2f} min={row["min"]:10.2f} '
          f'max={row["max"]:10.2f} {unit}', flush=True)
    return row


class BM25:  # literal copy of scripts/run_public_legal_bm25.py:21-41 (the class the harness imports)
    def __init__(self, texts):
        self.postings = defaultdict(list)
        self.lengths = []
        for index, text in enumerate(texts):
            counts = Counter(re.findall(r"\w+", text.lower()))
            self.lengths.append(sum(counts.values()))
            for term, frequency in counts.items():
                self.postings[term].append((index, frequency))
        self.n = len(self.lengths)
        self.average_length = sum(self.lengths) / max(1, self.n)

    def scores(self, query):
        result = [0.0] * self.n
        for term in sorted(set(re.findall(r"\w+", query.lower()))):
            posting = self.postings.get(term, [])
            idf = math.log(1 + (self.n - len(posting) + .5) / (len(posting) + .5))
            for index, frequency in posting:
                denominator = frequency + 1.5 * (.25 + .75 * self.lengths[index] / (self.average_length or 1))
                result[index] += idf * frequency * 2.5 / denominator
        return result


def union_parts():
    man = load(ROOT / 'experiments/exams-corpus-v1/manifest.json')
    u = man['union_definition']
    sup = set(u['superseded_documents'])
    base_manifest = ROOT / ('snapshots/legal-v3-e36ec9c6b70a8cd6ed370598879b6270ad5e3fa7a952cc78badd68393399ac45/'
                            'coverage-manifest-v3.json')
    roles = {d['document_id']: d.get('source_role_declared', '') for d in load(base_manifest)['documents']}
    roles.update({d['document_id']: d.get('source_role', '') or '' for d in man['documents']})
    base = [p for p in load(ROOT / 'experiments/natural-questions-v2/full-corpus/passages.json')
            if p['document_id'] not in sup]
    aj08 = load(ROOT / 'experiments/aj08-corpus-v1/passages.json')
    new = load(ROOT / 'experiments/exams-corpus-v1/passages.json')
    new = new if isinstance(new, list) else new['passages']
    return base, aj08, new, roles


def vectors(emb_dir, wanted_ids):
    pos = {pid: i for i, pid in enumerate(wanted_ids)}
    m = np.zeros((len(wanted_ids), 768), dtype=np.float32)
    seen = 0
    for f in sorted(Path(emb_dir).glob('documents-*.json')):
        x = load(f)
        for pid, v in zip(x['passage_ids'], x['vectors']):
            if pid in pos:
                m[pos[pid]] = v
                seen += 1
    assert seen == len(wanted_ids), (emb_dir, seen, len(wanted_ids))
    return m


def fast_first_stage(score_arrays, pool_size=100, k=60):
    """numpy equivalent of evidence_ranking.first_stage (ties by corpus index, stable sorts)."""
    n = len(score_arrays[0])
    fused = np.zeros(n, dtype=np.float64)
    ranks_all = []
    for s in score_arrays:
        s = np.asarray(s, dtype=np.float64)
        order = np.argsort(-s, kind='stable')
        ranks = np.empty(n, dtype=np.int64)
        ranks[order] = np.arange(1, n + 1)
        ranks_all.append(ranks)
        fused += 1.0 / (k + ranks)
    order = np.argsort(-fused, kind='stable')
    return order[:pool_size].tolist(), ranks_all, fused


def main():
    res = {}
    t0 = time.perf_counter()
    base, aj08, new, roles = union_parts()
    passages = base + aj08 + new
    ids = [p['id'] for p in passages]
    text = {p['id']: p['text'] for p in passages}
    role_of = {p['id']: roles.get(p['document_id'], '') for p in passages}
    print('passages', len(passages), 'load s', round(time.perf_counter() - t0, 1), flush=True)
    L = [len(p['text']) for p in passages]
    res['corpus'] = {'passages': len(passages), 'chars_p50': pct(L, .5), 'chars_p95': pct(L, .95),
                     'documents': len({p['document_id'] for p in passages})}

    t0 = time.perf_counter()
    bm25 = BM25([p['text'] for p in passages])
    res['bm25_index_build_s'] = round(time.perf_counter() - t0, 2)
    print('bm25 build s', res['bm25_index_build_s'], 'vocab', len(bm25.postings), flush=True)

    t0 = time.perf_counter()
    m32 = np.vstack([vectors(ROOT / 'experiments/natural-questions-v2/full-corpus/embeddings', [p['id'] for p in base]),
                     vectors(ROOT / 'experiments/aj08-closure-v1/embeddings', [p['id'] for p in aj08]),
                     vectors(OUT / 'embeddings-new', [p['id'] for p in new])])
    m = m32.astype(np.float64)
    m = m / np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-12, None)
    m32 = m.astype(np.float32)
    res['embeddings_load_s'] = round(time.perf_counter() - t0, 2)
    print('embeddings load s', res['embeddings_load_s'], m.shape, flush=True)

    items = {i['item_id']: i for i in load(BENCH / 'inputs/items-test.json')['items']}
    rewrites = load(OUT / 'cache/rewrites.json')
    qvecs = load(OUT / 'cache/query-vectors.json')
    lat = load(OUT / 'latency-cap24k.json')
    pick = sorted(lat)
    pools_rec = load(OUT / 'cache/pools-test.json')
    rr_scores = load(OUT / 'cache/rerank-scores.json')
    jobs = {j['item_id']: j for j in load(OUT / 'jobs-test-cap24k.json')['jobs']}

    def qv(t):
        v = np.asarray(qvecs[t], dtype=np.float64)
        return v / (np.linalg.norm(v) or 1.0)

    # ---------------------------------------------------------------- A. first stage, harness code path (n=20)
    T = defaultdict(list)
    same_pool = 0
    fast_same = 0
    for iid in pick:
        q = items[iid]['prompt']
        rw = rewrites[iid]['rewrite']
        s = time.perf_counter(); l1 = bm25.scores(q); T['bm25_question'].append(time.perf_counter() - s)
        s = time.perf_counter(); l2 = bm25.scores(rw); T['bm25_rewrite'].append(time.perf_counter() - s)
        v1, v2 = qv(q), qv(rw)
        s = time.perf_counter(); d1 = (m @ v1).tolist(); T['dense_matmul_tolist_f64'].append(time.perf_counter() - s)
        s = time.perf_counter(); d2 = (m @ v2).tolist(); T['dense_matmul_tolist_f64'].append(time.perf_counter() - s)
        s = time.perf_counter(); _ = m32 @ v1.astype(np.float32); T['dense_matmul_only_f32'].append(time.perf_counter() - s)
        lists = [l1, d1, l2, d2]
        s = time.perf_counter(); ro = [rank_order(x) for x in lists]; T['rank_order_x4_python'].append(time.perf_counter() - s)
        s = time.perf_counter(); order, _f = rrf(ro, [1.0] * 4); T['rrf_python'].append(time.perf_counter() - s)
        pool = [ids[i] for i in order[:100]]
        T['first_stage_total_harness'].append(sum(T[k][-1] for k in ('bm25_question', 'bm25_rewrite', 'rank_order_x4_python', 'rrf_python'))
                                              + T['dense_matmul_tolist_f64'][-1] + T['dense_matmul_tolist_f64'][-2])
        # check against the recorded pool of the benchmark (pools-test.json is keyed by sha(question), sorted ids)
        rec = pools_rec.get(sha(q.encode()))
        same_pool += int(rec is not None and sorted(pool) == rec)
        s = time.perf_counter()
        fpool, _r, _fu = fast_first_stage([np.asarray(l1), m @ v1, np.asarray(l2), m @ v2])
        T['rrf_numpy_equivalent(incl 2 matmul f64)'].append(time.perf_counter() - s)
        fast_same += int([ids[i] for i in fpool] == pool)
        # query token stats for BM25
        T['_q_terms'].append(len(set(re.findall(r"\w+", q.lower()))))
        T['_rw_terms'].append(len(set(re.findall(r"\w+", rw.lower()))))
    res['A_first_stage'] = {k: summ('A ' + k, v) for k, v in T.items() if not k.startswith('_')}
    res['A_first_stage']['pool_equals_recorded'] = f'{same_pool}/{len(pick)}'
    res['A_first_stage']['numpy_pool_identical_in_order'] = f'{fast_same}/{len(pick)}'
    res['A_first_stage']['query_unique_terms_p50'] = pct(T['_q_terms'], .5)
    res['A_first_stage']['rewrite_unique_terms_p50'] = pct(T['_rw_terms'], .5)
    print('pool equals recorded', same_pool, '/', len(pick), '| numpy identical', fast_same, flush=True)

    # ---------------------------------------------------------------- B. pool saturation over all 424 items (cached scores)
    sat = {'n': 0, 'top10_fs_rank': [], 'top52_fs_rank': [], 'h0_overlap': [], 'bm25_only_share': [],
           'top10_from_rewrite_only': [], 'rr_score_at': defaultdict(list)}
    for iid, it in items.items():
        q = it['prompt']
        rw = rewrites.get(iid, {}).get('rewrite')
        key = sha(q.encode())
        if rw is None or key not in rr_scores or q not in qvecs or rw not in qvecs:
            continue
        l1, l2 = np.asarray(bm25.scores(q)), np.asarray(bm25.scores(rw))
        d1, d2 = m @ qv(q), m @ qv(rw)
        pool_idx, ranks_all, _fused = fast_first_stage([l1, d1, l2, d2])
        pool = [ids[i] for i in pool_idx]
        sc = rr_scores[key]
        if set(pool) != set(sc):
            continue
        h0_idx, _, _ = fast_first_stage([l1, d1])
        sat['h0_overlap'].append(len(set(h0_idx) & set(pool_idx)) / 100)
        reranked = order_by_scores(pool, [sc[p] for p in pool])
        fs_rank = {p: r for r, p in enumerate(pool, 1)}
        sat['top10_fs_rank'] += [fs_rank[p] for p in reranked[:10]]
        sat['top52_fs_rank'] += [fs_rank[p] for p in reranked[:52]]
        # how many of the reranker's top-10 would be outside each single-list top-100 of the typed question
        top_q = set(np.argsort(-l1, kind='stable')[:100].tolist()) | set(np.argsort(-d1, kind='stable')[:100].tolist())
        pos = {p: i for i, p in zip(pool_idx, pool)}
        sat['top10_from_rewrite_only'].append(sum(1 for p in reranked[:10] if pos[p] not in top_q) / 10)
        ordered_scores = sorted(sc.values(), reverse=True)
        for kk in (1, 10, 25, 52, 100):
            sat['rr_score_at'][kk].append(ordered_scores[kk - 1])
        sat['n'] += 1
    t10, t52 = sat['top10_fs_rank'], sat['top52_fs_rank']
    res['B_pool_saturation'] = {
        'items': sat['n'],
        'reranker_top10_first_stage_rank': {'p50': pct(t10, .5), 'p75': pct(t10, .75), 'p90': pct(t10, .9),
                                             'share_rank_gt50': round(sum(r > 50 for r in t10) / len(t10), 3),
                                             'share_rank_gt80': round(sum(r > 80 for r in t10) / len(t10), 3)},
        'reranker_top52_first_stage_rank': {'p50': pct(t52, .5), 'share_rank_gt50': round(sum(r > 50 for r in t52) / len(t52), 3),
                                             'share_rank_gt80': round(sum(r > 80 for r in t52) / len(t52), 3)},
        'top10_by_first_stage_decile': {f'{a + 1}-{a + 10}': round(sum(a < r <= a + 10 for r in t10) / len(t10), 3)
                                         for a in range(0, 100, 10)},
        'pool_overlap_with_H0_pool_mean': round(st.mean(sat['h0_overlap']), 3),
        'reranker_top10_not_in_question_top100_lists_mean': round(st.mean(sat['top10_from_rewrite_only']), 3),
        'reranker_logit_at_rank_median': {k: round(pct(v, .5), 3) for k, v in sat['rr_score_at'].items()},
        'share_items_rank100_logit_gt0': round(sum(x > 0 for x in sat['rr_score_at'][100]) / sat['n'], 3),
        'share_items_rank52_logit_gt0': round(sum(x > 0 for x in sat['rr_score_at'][52]) / sat['n'], 3),
    }
    print(json.dumps(res['B_pool_saturation'], indent=1), flush=True)

    # ---------------------------------------------------------------- C. packing (n=20), exact harness code path
    from transformers import AutoTokenizer
    t0 = time.perf_counter()
    tok = AutoTokenizer.from_pretrained('/home/mark/.cache/huggingface/hub/models--Qwen--Qwen3-8B/snapshots/'
                                        'b968826d9c46dd6066d109eabc6255188de91218', local_files_only=True)
    res['tokenizer_load_s'] = round(time.perf_counter() - t0, 2)
    calls = {'n': 0, 'chars': 0, 'tokens': 0, 'seconds': 0.0}

    def count(t):
        s = time.perf_counter()
        n = len(tok.encode(t, add_special_tokens=False))
        calls['seconds'] += time.perf_counter() - s
        calls['n'] += 1
        calls['chars'] += len(t)
        calls['tokens'] += n
        return n

    PROFILE = get_profile('legal-pe')
    SETTINGS = AnswerSettings(retrieval_policy=RetrievalPolicy.Q5, answer_contract=AnswerContract.V2,
                              evidence_budget=EvidenceBudget.WINDOW)
    LIMITS = ContextLimits(1_000_000, 16_000, 'model table 2026-11-13')
    ev = {p['id']: EvidencePassage(p['id'], p['text'], p['source_sha256'], p.get('page_start'), p.get('page_end'))
          for p in passages}
    instr = PROFILE.instructions[AnswerContract.V2]
    C = defaultdict(list)
    same_pack = same_inc = same_c3 = 0
    packed_n, hdr_tokens, ev_tokens = [], [], []
    for cap_label, cap in (('cap24k', 24000), ('nocap', None)):
        packer = window_sized_packer(PROFILE, SETTINGS, ev, count, LIMITS,
                                     policy=EvidenceBudgetPolicy(max_evidence_tokens=cap) if cap else None)
        for iid in pick:
            q = items[iid]['prompt']
            ordered = jobs[iid]['ordered_top100']
            for k in calls:
                calls[k] = 0
            s = time.perf_counter()
            packed = packer.pack(q, ordered)
            t_pack = time.perf_counter() - s
            s = time.perf_counter()
            prompt, _ = build_prompt(AnswerContract.V2, q, packed, instruction=instr)
            t_prompt = time.perf_counter() - s
            C[f'{cap_label} pack_total(harness pack_s)'].append(t_pack + t_prompt)
            C[f'{cap_label} of which tokenizer.encode'].append(calls['seconds'])
            C[f'{cap_label} of which render+sentence split (rest)'].append(t_pack - calls['seconds'])
            C[f'{cap_label} build_prompt final'].append(t_prompt)
            C[f'_{cap_label} count_calls'].append(calls['n'])
            C[f'_{cap_label} tokens_tokenized'].append(calls['tokens'])
            if cap:
                same_pack += int([p.id for p in packed] == jobs[iid]['packed_passage_ids'])
                packed_n.append(len(packed))
                # header overhead: tokens of the "[pN] fuente=<sha256> páginas=a-b" lines + sentence labels
                idx = index_passages(packed)
                block = render_v2(idx)
                raw = '\n\n'.join(p.text for p in packed)
                ev_tokens.append((len(tok.encode(block, add_special_tokens=False)), len(tok.encode(raw, add_special_tokens=False))))
                heads = '\n'.join(f'[{x.alias}] fuente={x.passage.source_sha256} páginas={x.passage.page_start}-{x.passage.page_end}' for x in idx)
                hdr_tokens.append(len(tok.encode(heads, add_special_tokens=False)))

                # alternative 1: additive greedy with per-passage counts computed once (batched tokenizer call)
                s = time.perf_counter()
                cands = [ev[p] for p in ordered[:100]]
                rendered = [render_v2(index_passages([c])) for c in cands]
                enc = tok(rendered, add_special_tokens=False)['input_ids']
                budget = packer.budget(q)
                used, sel = 0, []
                for c, e in zip(cands, enc):
                    n = len(e) + 2  # separator allowance ("\n\n") and alias digit growth
                    if used + n <= budget:
                        sel.append(c)
                        used += n
                C['ALT additive greedy, 100 passages tokenized once (batched)'].append(time.perf_counter() - s)
                same_inc += int([p.id for p in sel] == [p.id for p in packed])
                # alternative 2: counts precomputed at ingestion (only the additive loop at request time)
                pre = [len(e) + 2 for e in enc]
                s = time.perf_counter()
                used, sel2 = 0, []
                for c, n in zip(cands, pre):
                    if used + n <= budget:
                        sel2.append(c)
                        used += n
                _p, _i = build_prompt(AnswerContract.V2, q, sel2, instruction=instr)
                C['ALT counts cached at ingestion + final build_prompt'].append(time.perf_counter() - s)
                # product default counter chars3 with the same cap (O(n^2) render remains)
                c3 = lambda t: (len(t) + 2) // 3  # noqa: E731
                pk3 = window_sized_packer(PROFILE, SETTINGS, ev, c3, LIMITS, policy=EvidenceBudgetPolicy(max_evidence_tokens=cap))
                s = time.perf_counter()
                p3 = pk3.pack(q, ordered)
                C['chars3 counter, same cap (product default counter)'].append(time.perf_counter() - s)
                same_c3 += int(len(p3) == len(packed))
                C['_chars3 packed passages'].append(len(p3))
    res['C_packing'] = {k: summ('C ' + k, v) for k, v in C.items() if not k.startswith('_')}
    res['C_packing'].update({
        'pack_reproduces_benchmark_packed_ids': f'{same_pack}/{len(pick)}',
        'additive_greedy_same_selection': f'{same_inc}/{len(pick)}',
        'count_calls_per_question_cap24k_p50': pct(C['_cap24k count_calls'], .5),
        'tokens_tokenized_per_question_cap24k_p50': pct(C['_cap24k tokens_tokenized'], .5),
        'count_calls_per_question_nocap_p50': pct(C['_nocap count_calls'], .5),
        'tokens_tokenized_per_question_nocap_p50': pct(C['_nocap tokens_tokenized'], .5),
        'packed_passages_p50': pct(packed_n, .5),
        'chars3_packed_passages_p50': pct(C['_chars3 packed passages'], .5),
        'evidence_block_tokens_p50': pct([a for a, _ in ev_tokens], .5),
        'raw_passage_text_tokens_p50': pct([b for _, b in ev_tokens], .5),
        'header_lines_tokens_p50 (sha256 + pages)': pct(hdr_tokens, .5),
        'tokenizer_load_s': res['tokenizer_load_s'],
    })
    print(json.dumps({k: v for k, v in res['C_packing'].items() if not isinstance(v, dict)}, indent=1, ensure_ascii=False), flush=True)

    # ---------------------------------------------------------------- D. dedup + role prior (n=20)
    D = []
    removed = []
    for iid in pick:
        q = items[iid]['prompt']
        sc = rr_scores[sha(q.encode())]
        pool = sorted(sc)
        reranked = order_by_scores(pool, [sc[p] for p in pool])
        s = time.perf_counter()
        out = post_process(RetrievalPolicy.Q5, reranked, text, role_of, PROFILE.demoted_roles)
        D.append(time.perf_counter() - s)
        removed.append(100 - len(out))
    res['D_post_process'] = summ('D dedup(jaccard 0.9)+role prior, 100 passages', D)
    res['D_post_process']['near_duplicates_removed_p50'] = pct(removed, .5)
    res['D_post_process']['near_duplicates_removed_max'] = max(removed)

    # ---------------------------------------------------------------- E. regression of API time on output tokens (benchmark data)
    xs = [r['usage']['output_tokens'] for r in lat.values()]
    ys = [r['generation_api_s'] for r in lat.values()]
    mx, my = st.mean(xs), st.mean(ys)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    inter = my - slope * mx
    r = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    res['E_generation_regression'] = {'n': len(xs), 'intercept_s': round(inter, 2), 'seconds_per_output_token': round(slope, 5),
                                      'output_tokens_per_second': round(1 / slope, 1), 'pearson_r': round(r, 3),
                                      'output_tokens_p50': pct(xs, .5), 'input_tokens_p50': pct([r_['usage']['input_tokens'] for r_ in lat.values()], .5)}
    print(json.dumps(res['E_generation_regression'], indent=1), flush=True)

    (HERE / 'bench_cpu_results.json').write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    print('written', HERE / 'bench_cpu_results.json')


if __name__ == '__main__':
    main()
