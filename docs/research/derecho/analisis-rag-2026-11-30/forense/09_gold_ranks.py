"""Para los errores cuya base normativa existe en el corpus pero el modelo dijo no tenerla: rango del pasaje base en
cada lista de la primera etapa, en la fusión RRF, en el reranker y en los paquetes (techo 24k / completo)."""
import json, pickle, hashlib, importlib.util, sys
import numpy as np
from pathlib import Path
S = Path(__file__).resolve().parent
def imp(n, f):
    spec = importlib.util.spec_from_file_location(n, S/f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
m = imp('m', '01_master.py'); s = imp('s', '08_search.py')
B, rows, load = m.B, m.rows, m.load
P = s.P; ids = list(P.keys()); pos = {p: i for i, p in enumerate(ids)}
R = np.load(S/'ranks.npy', mmap_mode='r'); ritems = json.load(open(S/'ranks_items.json')); rix = {i: n for n, i in enumerate(ritems)}
cap = {j['item_id']: j for j in load(B/'runs/atenex/jobs-test-cap24k.json')['jobs']}
scores = load(B/'runs/atenex/cache/rerank-scores.json'); items = {i['item_id']: i for i in m.items}
sha = lambda x: hashlib.sha256(x.encode()).hexdigest()
A = r'Art[íi]culo\s+'
GOLD = {
 'notarial-2026-11-08-Q19': [('EP-60$', A+r'155\.-', 'CC 155 poder especial'), ('EP-120007', A+r'75\.-', 'CPC 75 facultades especiales (transigir)'), ('EP-60$', A+r'167\.-', 'CC 167')],
 'notarial-2026-09-13-Q16': [('EP-120008', A+r'6\.\s*Consentimiento', 'Ley 26662 art. 6 oposición')],
 'notarial-2025-11-16-Q22': [('EX-CON', A+r'206\.-\s*Toda', 'Const. 206 reforma')],
 'jnj-2025-P01-Q21': [('EP-20001', r'Sexta: Obligaci[óo]n de declarar', 'Ley 28306 6.ª DCTF (umbral)'), ('EP-20001', A+r'3\.-', 'DL 1106 art. 3')],
 'jnj-2025-P01-Q36': [('EP-2$', A+r'386\.-', 'CP 386 árbitros')],
 'jnj-2024-conv001-P1-Q06': [('EP-48', A+r'21\.-', 'NLPT 21 oportunidad de prueba')],
 'jnj-2024-conv001-P1-Q15': [('EP-60$', A+r'927\.-', 'CC 927 reivindicación vs usucapión')],
 'jnj-2024-conv002-M1-Q14': [('EP-2$', A+r'384\.-', 'CP 384'), ('EP-2$', A+r'426\.-', 'CP 426')],
 'jnj-2024-conv002-M1-Q17': [('EP-2$', r'Est[áa]\s*exento\s*de\s*responsabilidad\s*penal', 'CP 20 inimputabilidad')],
 'jnj-2024-conv005-P10-Q12': [('EP-60$', A+r'168[02]\.-', 'CC 1680/1682 arrendamiento')],
 'jnj-2024-conv005-P10-Q16': [('EX-LAB-MTPE', r'no\s*est[áa]n\s*sujetas\s*a\s*la\s*normativ', 'Ley 28518 art. 3')],
 'jnj-2024-conv006-M18-Q18': [('EX-PJ-AP-02B-2023', r'383-2012', 'AP 02B-2023 cita Cas. 383-2012')],
 'notarial-2025-11-16-Q50': [('EP-120008', A+r'46\.-', 'Ley 26662 art. 46 requisitos (ambos convivientes)')],
 'notarial-2025-11-16-Q05': [('EP-70003', A+r'185\.-', 'CPP 185 clases de documentos'), ('EP-2$', A+r'427\.-', 'CP 427')],
 'jnj-2024-conv006-M18-Q24': [('EP-2$', A+r'151-A', 'CP 151-A acoso')],
}
def report(item, specs, out):
    n = rix[item]; j = cap[item]; ordd = j['ordered_top100']; packed = set(j['packed_passage_ids'])
    sc = scores[sha(items[item]['prompt'])]; rr = sorted(sc, key=lambda p: -sc[p])
    out.append(f"\n## {item} key={rows[item]['key']} ATX={rows[item]['ATX-SONNET']} support={rows[item]['support']} | paquete techo={len(packed)}")
    res = []
    for d, t, lab in specs:
        for pid in s.search(d, t, quiet=True):
            i = pos[pid]; r = [int(R[n, k, i]) for k in range(5)]
            inpool = pid in sc
            row = {'label': lab, 'pid': pid, 'bm25_q': r[0], 'dense_q': r[1], 'bm25_rw': r[2], 'dense_rw': r[3], 'rrf': r[4], 'in_pool': inpool,
                   'rerank_rank': rr.index(pid)+1 if inpool else None, 'final_rank': ordd.index(pid)+1 if pid in ordd else None,
                   'in_pack_24k': pid in packed, 'rerank_score': round(sc[pid], 2) if inpool else None}
            res.append(row)
            out.append(f"  {lab:45s} {pid} bm25(q)={r[0]:>6} dense(q)={r[1]:>6} bm25(rw)={r[2]:>6} dense(rw)={r[3]:>6} RRF={r[4]:>6} pool={'sí' if inpool else 'NO'} rerank={row['rerank_rank']} final={row['final_rank']} en24k={'sí' if row['in_pack_24k'] else 'NO'} score={row['rerank_score']}")
    return res
if __name__ == '__main__':
    out = []; allr = {}
    for it, sp in GOLD.items(): allr[it] = report(it, sp, out)
    print('\n'.join(out)); json.dump(allr, open(S/'gold_ranks.json', 'w'), ensure_ascii=False, indent=1)
