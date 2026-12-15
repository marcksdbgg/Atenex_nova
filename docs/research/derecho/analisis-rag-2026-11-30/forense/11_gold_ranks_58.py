"""Extiende 09_gold_ranks.py a los 58 errores de ATX-SONNET (solo lectura, CPU).

Para cada error se fija a mano la base normativa o jurisprudencial de la clave oficial (leyendo la pregunta, la clave y
la justificación de los chats que aciertan) como uno o más GRUPOS requeridos. Cada grupo es una lista de patrones
(documento, regex); el grupo se satisface con cualquier pasaje que case. La búsqueda es tolerante a palabras pegadas:
se quitan todos los espacios del texto y los patrones se escriben sin espacios.

Etapa de un grupo = la mejor de sus pasajes: 3 en el paquete de 24k; 2 en el pool de 100 (cortado); 1 en el corpus,
fuera del pool; 0 ausente del corpus. Etapa del ítem = la peor de sus grupos (la base COMPLETA tiene que llegar).
Ítems sin base localizable: kind='aplicacion' (no hay un pasaje que decida; depende del criterio) o kind='c1'
(clave discutible, ver 12_classify.py). Salida: gold58.json."""
import json, pickle, hashlib, importlib.util, re, statistics
from pathlib import Path
import numpy as np
S = Path(__file__).resolve().parent
def imp(n, f):
    spec = importlib.util.spec_from_file_location(n, S/f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
m = imp('m', '01_master.py')
B, rows, load = m.B, m.rows, m.load
C = pickle.load(open(S/'corpus.pkl', 'rb')); P = C['P']; ids = list(P); pos = {p: i for i, p in enumerate(ids)}
NS = {pid: re.sub(r'\s+', '', p['text']) for pid, p in P.items()}
R = np.load(S/'ranks.npy', mmap_mode='r'); rix = {i: n for n, i in enumerate(json.load(open(S/'ranks_items.json')))}
cap = {j['item_id']: j for j in load(B/'runs/atenex/jobs-test-cap24k.json')['jobs']}
full = {j['item_id']: j for j in load(B/'runs/atenex/jobs-test.json')['jobs']}
scores = load(B/'runs/atenex/cache/rerank-scores.json'); items = {i['item_id']: i for i in m.items}
sha = lambda x: hashlib.sha256(x.encode()).hexdigest()

def H(n, doc):  # encabezado de artículo «Artículo N.-» (sin espacios)
    return (doc, r'Art[íi]culo' + n + r'[°º]?\.?[-–—]')
A = 'aplicacion'
GOLD = {
 # --- notarial 2026-11-08
 'notarial-2026-11-08-Q03': {'g': [[H('190', 'EP-120007$')], [H('205[12]', 'EP-60$')]], 'base': 'CPC 190 (hechos y costumbre) + CC 2051/2052 (prueba de la ley extranjera)'},
 'notarial-2026-11-08-Q07': {'g': [[('AJ08-EMP-01', r'elegidoporlajuntageneral')]], 'base': 'LGS 153'},
 'notarial-2026-11-08-Q19': {'g': [[H('167', 'EP-60$'), H('155', 'EP-60$'), H('75', 'EP-120007$')]], 'base': 'CC 167/155, CPC 75 (poder especial para transigir)'},
 'notarial-2026-11-08-Q26': {'kind': 'c1', 'g': [[('AJ08-EMP-01', r'Art[íi]culo383\.?-Derechodeoposici')]], 'base': 'LGS 383 (oposición en escisión, remite al 219)'},
 'notarial-2026-11-08-Q44': {'kind': 'c1', 'g': [], 'base': 'LGS 265, 270: B y C son ambas incorrectas'},
 'notarial-2026-11-08-Q50': {'g': [[H('673', 'EP-120007$')]], 'base': 'CPC 673 (anotación de demanda, partes)'},
 'notarial-2026-11-08-Q55': {'g': [[H('428', 'EP-2$')]], 'base': 'CP 428'},
 # --- notarial 2026-09-13
 'notarial-2026-09-13-Q11': {'g': [[H('1265', 'EP-60$')]], 'base': 'CC 1265 dación en pago'},
 'notarial-2026-09-13-Q12': {'g': [[H('93', 'EP-120007$')]], 'base': 'CPC 93'},
 'notarial-2026-09-13-Q16': {'g': [[('EP-120008', r'Art[íi]culo6\.?-?Consentimiento')]], 'base': 'Ley 26662 art. 6 (oposición: el notario suspende)'},
 'notarial-2026-09-13-Q19': {'g': [[H('1972', 'EP-60$')]], 'base': 'CC 1972'},
 # --- notarial 2025-11-16
 'notarial-2025-11-16-Q05': {'g': [[H('185', 'EP-70003$')]], 'base': 'CPP 185 (el CPP sí define documento)'},
 'notarial-2025-11-16-Q10': {'kind': 'c1', 'g': [], 'base': 'LGS 440-447: las tres opciones hablan de consorciados'},
 'notarial-2025-11-16-Q20': {'g': [[H('1981', 'EP-60$')]], 'base': 'CC 1981'},
 'notarial-2025-11-16-Q22': {'g': [[('EX-CON', r'Art[íi]culo206\.?-Todareformaconstitucionaldebeseraprobadaconmayor[ií]aabsolutadeln[uú]merolegaldemiembrosdecadac[aá]mara')]], 'base': 'Const. 206 reformado por Ley 31988 (bicameral)'},
 'notarial-2025-11-16-Q26': {'g': [[H('608', 'EP-120007$'), H('33', 'EP-120007$')]], 'base': 'CPC 608 / 33'},
 'notarial-2025-11-16-Q27': {'g': [[('EP-120008', r'11\.Designaci[oó]ndeapoyoparapersonasadultasmayores')]], 'base': 'Ley 26662 art. 1 num. 11 (solo apoyos de pensionistas) + DS 016-2019-MIMP (ausente)'},
 'notarial-2025-11-16-Q34': {'kind': 'c1', 'g': [], 'base': 'LGS 187: el gerente es removible en cualquier momento, C es falsa y D no puede ser la clave'},
 'notarial-2025-11-16-Q40': {'g': [[('.', r'tipos?(penal(es)?)?abiertos?'), ('.', r'(delito|tipo)culposo.{0,200}deberobjetivodecuidado')]], 'base': 'doctrina: el delito culposo como tipo abierto (ausente)'},
 'notarial-2025-11-16-Q45': {'g': [[H('1346', 'EP-60$')]], 'base': 'CC 1346'},
 'notarial-2025-11-16-Q47': {'g': [[('EX-REG', r'Art[íi]culo11\.?-?T[ií]tuloparalaampliaci[oó]ndeasiento')]], 'base': 'Reglamento de Testamentos y Sucesiones Intestadas art. 11 (parte notarial)'},
 'notarial-2025-11-16-Q50': {'g': [[H('46', 'EP-120008')]], 'base': 'Ley 26662 art. 46'},
 'notarial-2025-11-16-Q56': {'kind': 'c1', 'g': [], 'base': 'Const. 162: proponer medidas al Congreso cabe en A y en B'},
 'notarial-2025-11-16-Q60': {'g': [[('.', r'Art[íi]culo64\.?-?Definici[oó]nLasanotacionespreventivas')]], 'base': 'RGRP art. 64 (anotaciones preventivas)'},
 # --- JNJ 2025
 'jnj-2025-P01-Q17': {'kind': A, 'g': [], 'base': 'ponderación (proporcionalidad) frente a mínima intervención: criterio'},
 'jnj-2025-P01-Q21': {'g': [[('EP-20001', r'Art[íi]culo3\.?-')], [('EP-20001', r'Sexta:?Obligaci[óo]ndedeclarar')]], 'base': 'DL 1106 art. 3 + Ley 28306 6.ª DCTF (umbral US$ 10 000)'},
 'jnj-2025-P01-Q36': {'g': [[H('386', 'EP-2$')]], 'base': 'CP 386 (árbitros)'},
 'jnj-2025-M01-Q42': {'g': [[('.', r'30466.{0,400}(corto|mediano)plazo'), ('.', r'efectosacorto,medianoylargoplazo')]], 'base': 'Ley 30466 art. 2.5 (ausente)'},
 # --- JNJ 2024 P1
 'jnj-2024-conv001-P1-Q06': {'kind': 'c1', 'g': [[H('21', 'EP-48')]], 'base': 'NLPT 21 admite excepciones: D («no existen excepciones») contradice la norma'},
 'jnj-2024-conv001-P1-Q15': {'g': [[H('927', 'EP-60$')]], 'base': 'CC 927'},
 'jnj-2024-conv001-P1-Q18': {'g': [[H('2022', 'EP-60$'), ('EP-60$', r'Art[íi]culo2014\.?Principiodebuenafe')]], 'base': 'CC 2022 / 2014'},
 'jnj-2024-conv001-P1-Q19': {'g': [[H('50', 'EP-17$')]], 'base': 'CPDC 50 (cláusulas abusivas) — base parcial'},
 'jnj-2024-conv001-P1-Q20': {'kind': A, 'g': [], 'base': 'aliud pro alio (doctrina; CC 1503-1513 en el paquete)'},
 'jnj-2024-conv001-P1-Q22': {'kind': 'c1', 'g': [], 'base': 'la creencia de licitud es error de prohibición, no de tipo'},
 'jnj-2024-conv001-P1-Q27': {'g': [[('EX-LAB', r'Art[íi]culo9\.?-?Enmateriadenegociaci[oó]ncolectiva')]], 'base': 'TUO LRCT 9'},
 'jnj-2024-conv001-P1-Q33': {'g': [[('.', r'ReglamentodelC[oó]digode[EÉ]ticaParlamentaria')]], 'base': 'Reglamento del Código de Ética Parlamentaria 2023-2025 (ausente)'},
 # --- JNJ 2024 M1
 'jnj-2024-conv002-M1-Q12': {'g': [[('.', r'negociaci[oó]nincompatible.{0,600}peligro|peligro.{0,300}negociaci[oó]nincompatible')]], 'base': 'jurisprudencia: negociación incompatible como peligro abstracto (ausente)'},
 'jnj-2024-conv002-M1-Q14': {'g': [[H('384', 'EP-2$')], [H('426', 'EP-2$')]], 'base': 'CP 384 + CP 426'},
 'jnj-2024-conv002-M1-Q15': {'g': [[('.', r'(imputaci[oó]nalav[ií]ctima|autopuestaenpeligro|competenciadelav[ií]ctima|acci[oó]napropioriesgo)')]], 'base': 'doctrina: imputación a la víctima (ausente)'},
 'jnj-2024-conv002-M1-Q17': {'g': [[('EP-2$', r'2\.Elmenordedieciochoa[ñn]os')]], 'base': 'CP 20.2'},
 'jnj-2024-conv002-M1-Q26': {'g': [[('EP-70003$|MINJUS-CPP', r'acumulaci[oó]nresultaindispensable')]], 'base': 'CPP 469 (salvo que la acumulación resulte indispensable)'},
 'jnj-2024-conv002-M1-Q34': {'g': [[('.', r'(0?4-2023/CIJ|AcuerdoPlenarioN?[°º.]*0?4-2023)'), ('.', r'(traspaso|entrega)(del)?(control|dominio)')]], 'base': 'AP 04-2023/CIJ-112 (ausente)'},
 'jnj-2024-conv002-M1-Q35': {'g': [[('EX-PJ-AP-06-2019|EX-PJ-PPEN-VII-2011|EX-JUR-DLJV-PENAL1', r'tendenciainternatrascendente')]], 'base': 'AP 06-2019 / 3-2011: trata como delito de tendencia interna trascendente'},
 # --- JNJ 2024 P10
 'jnj-2024-conv005-P10-Q04': {'g': [[H('442', 'EP-2$')]], 'base': 'CP 442'},
 'jnj-2024-conv005-P10-Q06': {'g': [[H('482', 'EP-60$')]], 'base': 'CC 482'},
 'jnj-2024-conv005-P10-Q09': {'g': [[('.', r'(setentaa[ñn]os|70a[ñn]os).{0,200}(muerte|fallecimiento)delautor'), ('.', r'(cesi[oó]n|transferencia)dederechospatrimoniales')]], 'base': 'DL 822, Ley sobre el Derecho de Autor (ausente)'},
 'jnj-2024-conv005-P10-Q12': {'g': [[('EP-60$', r'Art[íi]culo168[02]\.?-')]], 'base': 'CC 1680 / 1682'},
 'jnj-2024-conv005-P10-Q16': {'g': [[('EX-LAB', r'noest[áa]nsujetasalanormativ')]], 'base': 'Ley 28518 art. 3'},
 'jnj-2024-conv005-P10-Q23': {'g': [[H('444', 'EP-2$')]], 'base': 'CP 444'},
 # --- JNJ 2024 M18
 'jnj-2024-conv006-M18-Q13': {'g': [[H('151', 'EP-2$')]], 'base': 'CP 151'},
 'jnj-2024-conv006-M18-Q14': {'g': [[('.', r'(prohibici[oó]nderegreso|conductaneutral|conductasneutrales|rolinocuo)')]], 'base': 'doctrina: prohibición de regreso / conducta neutral (ausente)'},
 'jnj-2024-conv006-M18-Q17': {'kind': A, 'g': [], 'base': 'aplicación temporal del CPP 339.1 (AP 1-2010 y 3-2012 en el corpus, no deciden)'},
 'jnj-2024-conv006-M18-Q18': {'g': [[('.', r'383-2012')]], 'base': 'Cas. 383-2012 (citada en AP 02B-2023)'},
 'jnj-2024-conv006-M18-Q23': {'g': [[('.', r'agresi[oó]nileg[ií]tima.{0,300}necesidadracional')]], 'base': 'CP 20.3 (en cualquier documento que lo transcriba)'},
 'jnj-2024-conv006-M18-Q24': {'g': [[('EP-2$', r'Art[íi]culo151-A')]], 'base': 'CP 151-A'},
 'jnj-2024-conv006-M18-Q27': {'g': [[H('159', 'EP-70003$')]], 'base': 'CPP 159'},
 'jnj-2024-conv006-M18-Q29': {'g': [[('.', r'458-2020/Huancavelica|Casaci[oó]nN?[°º.]*458-2020')]], 'base': 'Cas. 458-2020/Huancavelica (ausente)'},
 'jnj-2024-conv006-M18-Q32': {'kind': A, 'g': [], 'base': 'reparto de roles en peculado (AP 2-2011, extraneus: criterio)'},
}
STAGE = {3: 'paquete24k', 2: 'pool_cortado', 1: 'corpus_fuera_pool', 0: 'ausente'}

def search(doc_re, pat):
    d = re.compile(doc_re); t = re.compile(pat, re.I | re.S)
    return [pid for pid, p in P.items() if d.search(p['doc']) and t.search(NS[pid])]

def item_report(i):
    spec = GOLD[i]; n = rix[i]; j = cap[i]; ordd = j['ordered_top100']; packed = set(j['packed_passage_ids'])
    packed_full = set(full[i]['packed_passage_ids'])
    sc = scores[sha(items[i]['prompt'])]; rr = sorted(sc, key=lambda p: -sc[p])
    pool_rrf = sorted(sc, key=lambda p: int(R[n, 4, pos[p]]))
    groups = []
    for g in spec['g']:
        ps = []
        for d, pat in g:
            for pid in search(d, pat):
                k = pos[pid]; r = [int(R[n, x, k]) for x in range(5)]; inpool = pid in sc
                st = 3 if pid in packed else 2 if inpool else 1
                ps.append({'pid': pid, 'doc': P[pid]['doc'], 'bm25_q': r[0], 'dense_q': r[1], 'bm25_rw': r[2], 'dense_rw': r[3],
                           'rrf': r[4], 'in_pool': inpool, 'rrf_in_pool': pool_rrf.index(pid)+1 if inpool else None,
                           'rerank_rank': rr.index(pid)+1 if inpool else None, 'final_rank': ordd.index(pid)+1 if pid in ordd else None,
                           'in_pack_24k': pid in packed, 'in_pack_46k': pid in packed_full, 'stage': st})
        best = max((p['stage'] for p in ps), default=0)
        groups.append({'patterns': g, 'n_passages': len(ps), 'stage': best, 'passages': ps})
    stage = min((g['stage'] for g in groups), default=None)
    return {'kind': spec.get('kind', 'norma'), 'base': spec['base'], 'pack_size': len(packed), 'stage': stage,
            'stage_name': STAGE.get(stage) if stage is not None else 'sin_base_especifica', 'groups': groups,
            'stage_46k': (min((max((3 if p['in_pack_46k'] else (2 if p['in_pool'] else 1)) for p in g['passages']) if g['passages'] else 0) for g in groups) if groups else None)}

if __name__ == '__main__':
    err = [i for i, r in rows.items() if not r['ATX-SONNET_ok']]
    assert set(err) == set(GOLD), (set(err) ^ set(GOLD))
    out = {i: item_report(i) for i in err}
    json.dump(out, open(S/'gold58.json', 'w'), ensure_ascii=False, indent=1)
    from collections import Counter
    for i in err:
        o = out[i]; r = rows[i]
        print(f"\n## {i} key={r['key']} ATX={r['ATX-SONNET']} sup={r['support']} kind={o['kind']} -> {o['stage_name']} (46k: {STAGE.get(o['stage_46k'])}) | {o['base']}")
        for g in o['groups']:
            print(f"   grupo {g['patterns'][0][1][:50]!r}: {g['n_passages']} pasajes, etapa {STAGE[g['stage']]}")
            for p in sorted(g['passages'], key=lambda p: -p['stage'])[:3]:
                print(f"      {p['pid']} {p['doc']:22s} bm25q={p['bm25_q']:>6} dq={p['dense_q']:>6} bm25rw={p['bm25_rw']:>6} drw={p['dense_rw']:>6} RRF={p['rrf']:>6} rrf_pool={p['rrf_in_pool']} rerank={p['rerank_rank']} final={p['final_rank']} 24k={'sí' if p['in_pack_24k'] else 'no'}")
    print('\n== etapa del ítem por tipo:', Counter((o['kind'], o['stage_name']) for o in out.values()))
    norm = [o for o in out.values() if o['kind'] == 'norma']
    print('ítems con base normativa definida:', len(norm), Counter(o['stage_name'] for o in norm))
    # recall a nivel de pasaje (todos los pasajes base hallados) — comparable con gold_ranks.json (15 ítems)
    allp = [p for o in norm for g in o['groups'] for p in g['passages']]
    print('pasajes base:', len(allp), 'en pool', sum(p['in_pool'] for p in allp), 'en 24k', sum(p['in_pack_24k'] for p in allp))
