"""Utilidades compartidas de E4 (solo lectura sobre el corpus y el benchmark; sin red, sin API).

- carga del corpus en caché (forense/corpus.pkl) y reconstrucción de cada documento a partir de sus pasajes solapados;
- resegmentación de palabras pegadas: copia literal de build_vocab/split/resegment de forense/15_glue_resegment.py
  (ese módulo no se importa porque al cargarse construye BM25 y las ablaciones);
- tabla de normas: alias de las citas y documento del corpus que las contiene.
"""
import json
import math
import pickle
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

E4 = Path(__file__).resolve().parent
FORENSE = E4.parents[1] / 'forense'
BENCH = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/exams-benchmark-v1')
SEED = 20261212


def dump(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1))


def load(path):
    return json.loads(Path(path).read_bytes())


@lru_cache(None)
def corpus():
    return pickle.load(open(FORENSE / 'corpus.pkl', 'rb'))


@lru_cache(None)
def doc_passages():
    by = defaultdict(list)
    for pid, v in corpus()['P'].items():
        by[v['doc']].append((v['start'], v['end'], pid))
    for d in by:
        by[d].sort()
    return by


@lru_cache(None)
def doc_text(doc):
    """Texto completo del documento: se superponen los pasajes por sus offsets (solape de 200 caracteres)."""
    P = corpus()['P']
    ps = doc_passages()[doc]
    n = max(e for _, e, _ in ps)
    buf = [' '] * n
    for s, e, pid in ps:
        buf[s:e] = P[pid]['text']
    return ''.join(buf)


# ---------------------------------------------------------------- palabras pegadas (copia de 15_glue_resegment.py)
WORD = re.compile(r'[^\W\d_]+')


@lru_cache(None)
def build_vocab():
    P = corpus()['P']
    c = Counter(w.lower() for p in P.values() for w in WORD.findall(p['text']) if 2 <= len(w) <= 15)
    words = [w for w, n in c.most_common() if n >= 3]
    lw = math.log(len(words))
    return {w: math.log((r + 1) * lw) for r, w in enumerate(words)}, max(len(w) for w in words)


def split(tok, cost, maxw):
    s = tok.lower(); n = len(s); best = [0.0] + [1e18] * n; back = [0] * (n + 1)
    for i in range(1, n + 1):
        for j in range(max(0, i - maxw), i):
            c = cost.get(s[j:i])
            if c is not None and best[j] + c < best[i]: best[i], back[i] = best[j] + c, j
    if best[n] >= 1e18: return tok
    out, i = [], n
    while i > 0: out.append(s[back[i]:i]); i = back[i]
    return ' '.join(reversed(out))


def resegment(text):
    cost, maxw = build_vocab()
    return WORD.sub(lambda m: split(m.group(0), cost, maxw) if len(m.group(0)) >= 16 and m.group(0).lower() not in cost else m.group(0), text)


def clean_for_judge(text):
    text = resegment(text.replace('\x0c', '\n'))
    text = re.sub(r'[ \t]+', ' ', text)
    return re.sub(r'\n{3,}', '\n\n', text).strip()


# ---------------------------------------------------------------- normas
# clave -> (nombre, documentos del corpus en orden de preferencia)
NORMS = {
    'CONST': ('Constitución Política del Perú de 1993', ['EX-CON-MINJUS-21ED-F02']),
    'CC': ('Código Civil (D. Leg. 295)', ['EP-60']),
    'CP': ('Código Penal (D. Leg. 635)', ['EP-2']),
    'CPC': ('TUO del Código Procesal Civil (RM 010-93-JUS)', ['EP-120007']),
    'CPP': ('Código Procesal Penal (D. Leg. 957)', ['EP-70003', 'MINJUS-CPP-2024']),
    'LGS': ('Ley General de Sociedades (Ley 26887)', ['AJ08-EMP-01-F02']),
    'DL1049': ('Decreto Legislativo del Notariado (D. Leg. 1049)', ['EX-NOT-DL1049-MINJUS-F02']),
    'L26662': ('Ley de Competencia Notarial en Asuntos No Contenciosos (Ley 26662)', ['EP-120008']),
    'NLPT': ('Nueva Ley Procesal del Trabajo (Ley 29497)', ['EP-48']),
    'LPAG': ('TUO de la Ley 27444, del Procedimiento Administrativo General', ['EP-12']),
    'NCPCO': ('Nuevo Código Procesal Constitucional (Ley 31307)', ['EP-7', 'TC-31307-ORIGINAL']),
    'CPCO04': ('Código Procesal Constitucional anterior (Ley 28237)', ['TC-28237']),
    'L30364': ('TUO de la Ley 30364 (violencia contra las mujeres y el grupo familiar)', ['EP-9']),
    'CNA': ('Código de los Niños y Adolescentes (Ley 27337)', ['EP-8']),
    'L27157': ('Ley 27157 (regularización de edificaciones)', ['EX-REG-L27157-MINJUS-F02']),
    'RL27157': ('TUO del Reglamento de la Ley 27157 (DS 035-2006-VIVIENDA)', ['EX-REG-DS035-2006-VIVIENDA-F02']),
    'LOPJ': ('TUO de la Ley Orgánica del Poder Judicial', ['EP-71']),
    'LOMP': ('Ley Orgánica del Ministerio Público (D. Leg. 052)', ['EP-72']),
    'L29277': ('Ley de la Carrera Judicial (Ley 29277)', ['EX-JUS-L29277-ANCPJ-F01']),
    'L30483': ('Ley de la Carrera Fiscal (Ley 30483)', ['EX-TXM-30483-F01']),
    'L30916': ('Ley Orgánica de la Junta Nacional de Justicia (Ley 30916)', ['EX-TXM-30916-F01']),
    'DL1071': ('Decreto Legislativo que norma el arbitraje (D. Leg. 1071)', ['EP-40001', 'AJ08-ARB-02-F02']),
    'CT': ('TUO del Código Tributario', ['EP-90009', 'AJ08-TRI-16-F01']),
    'LTV': ('Ley de Títulos Valores (Ley 27287)', ['AJ08-EMP-02-F02']),
    'DL1106': ('D. Leg. 1106, lucha eficaz contra el lavado de activos', ['EP-20001']),
    'L30077': ('Ley contra el Crimen Organizado (Ley 30077)', ['EX-PEN-L30077-MPFN-F02']),
    'L29227': ('Ley 29227 (separación convencional y divorcio ulterior en municipalidades y notarías)', ['EP-10']),
    'CRPA': ('Código de Responsabilidad Penal de Adolescentes (D. Leg. 1348)', ['EP-83']),
    'CEP': ('TUO del Código de Ejecución Penal', ['EP-120039']),
    'L26702': ('Ley General del Sistema Financiero (Ley 26702)', ['AJ08-EMP-14-F02']),
    'LPCL': ('TUO del D. Leg. 728 (Ley de Productividad y Competitividad Laboral)', ['EX-LAB-TUO728-CONGRESO-F01']),
    'L27584': ('TUO de la Ley 27584 (proceso contencioso administrativo)', ['EP-14']),
    'CPDC': ('Código de Protección y Defensa del Consumidor (Ley 29571)', ['EP-17']),
    'L30424': ('Ley 30424 (responsabilidad administrativa de las personas jurídicas)', ['EX-PEN-L30424-REG-F01']),
    'L26872': ('Ley de Conciliación (Ley 26872)', ['EP-13']),
    'L30933': ('Ley 30933 (desalojo con intervención notarial)', ['EX-TXM-30933-F01']),
    'LGSC': ('Ley General del Sistema Concursal (Ley 27809)', ['EP-16']),
    'L27806': ('TUO de la Ley 27806 (transparencia y acceso a la información pública)', ['EX-ADM-TRANSP-T1-F02']),
    'CPMP': ('Código Penal Militar Policial (D. Leg. 1094)', ['SPIJ-DL1094']),
    'CPPEN40': ('Código de Procedimientos Penales (Ley 9024)', ['UMN-9024']),
    'DL1373': ('D. Leg. 1373, extinción de dominio', ['EP-DL1373']),
    'CADH': ('Convención Americana sobre Derechos Humanos', ['OEA-CADH']),
    'LPT26636': ('Ley Procesal del Trabajo (Ley 26636)', ['PJ-26636']),
    'LCTS': ('TUO de la Ley de CTS (DS 001-97-TR)', ['EX-LAB-CTS-TUO-F01']),
    'LRCT': ('TUO de la Ley de Relaciones Colectivas de Trabajo (DS 010-2003-TR)', ['EX-LAB-LRCT-CONGRESO-F01']),
    'LGIT': ('Ley General de Inspección del Trabajo (Ley 28806)', ['EP-47']),
    'LDI': ('Ley de Delitos Informáticos (Ley 30096)', ['EP-120030']),
    'DL813': ('Ley Penal Tributaria (D. Leg. 813)', ['EX-PEN-DL813-F01']),
    'LGM': ('TUO de la Ley General de Minería (DS 014-92-EM)', ['EX-MIN-LGM-2025-F01']),
    'L27333': ('Ley 27333 (complementaria a la Ley 26662)', ['EX-NOT-L27333-MINJUS-F02']),
    'LPNP': ('Ley de la Policía Nacional del Perú (D. Leg. 1267)', ['EP-49']),
    'RIRP': ('Reglamento de Inscripciones del Registro de Predios (Res. 097-2013-SUNARP-SN)', ['EX-REG-RIRP-F02']),
    'L26366': ('Ley 26366 (SINARP y SUNARP)', ['AJ08-EMP-08-F02']),
    'DL1044': ('Ley de Represión de la Competencia Desleal (D. Leg. 1044)', ['AJ08-EMP-13-F02']),
    'DL1034': ('TUO de la Ley de Represión de Conductas Anticompetitivas (D. Leg. 1034)', ['AJ08-EMP-12-F02']),
    'LGCP': ('Ley General de Contrataciones Públicas (Ley 32069)', ['AJ08-ARB-04-F02']),
}

# número de norma (tipo, número) -> clave
NUMBERED = {
    ('LEY', '26887'): 'LGS', ('LEY', '27444'): 'LPAG', ('LEY', '29497'): 'NLPT', ('LEY', '31307'): 'NCPCO',
    ('LEY', '28237'): 'CPCO04', ('LEY', '26662'): 'L26662', ('LEY', '30364'): 'L30364', ('LEY', '27337'): 'CNA',
    ('LEY', '27157'): 'L27157', ('LEY', '29277'): 'L29277', ('LEY', '30483'): 'L30483', ('LEY', '30916'): 'L30916',
    ('LEY', '27287'): 'LTV', ('LEY', '30077'): 'L30077', ('LEY', '29227'): 'L29227', ('LEY', '26702'): 'L26702',
    ('LEY', '27584'): 'L27584', ('LEY', '29571'): 'CPDC', ('LEY', '30424'): 'L30424', ('LEY', '26872'): 'L26872',
    ('LEY', '30933'): 'L30933', ('LEY', '27809'): 'LGSC', ('LEY', '27806'): 'L27806', ('LEY', '9024'): 'CPPEN40',
    ('LEY', '26636'): 'LPT26636', ('LEY', '28806'): 'LGIT', ('LEY', '30096'): 'LDI', ('LEY', '27333'): 'L27333',
    ('LEY', '26366'): 'L26366', ('LEY', '32069'): 'LGCP',
    ('DL', '295'): 'CC', ('DL', '635'): 'CP', ('DL', '768'): 'CPC', ('DL', '957'): 'CPP', ('DL', '1049'): 'DL1049',
    ('DL', '052'): 'LOMP', ('DL', '52'): 'LOMP', ('DL', '1071'): 'DL1071', ('DL', '1106'): 'DL1106',
    ('DL', '1348'): 'CRPA', ('DL', '654'): 'CEP', ('DL', '728'): 'LPCL', ('DL', '1094'): 'CPMP', ('DL', '1373'): 'DL1373',
    ('DL', '813'): 'DL813', ('DL', '1267'): 'LPNP', ('DL', '1044'): 'DL1044', ('DL', '1034'): 'DL1034',
    ('DL', '816'): 'CT', ('DS', '003-97-TR'): 'LPCL', ('DS', '001-97-TR'): 'LCTS', ('DS', '010-2003-TR'): 'LRCT',
    ('DS', '004-2019-JUS'): 'LPAG', ('DS', '006-2017-JUS'): 'LPAG', ('DS', '006-2026-JUS'): 'LPAG',
    ('DS', '133-2013-EF'): 'CT', ('DS', '035-2006-VIVIENDA'): 'RL27157', ('DS', '014-92-EM'): 'LGM',
    ('DS', '017-93-JUS'): 'LOPJ', ('DS', '030-2019-PCM'): 'DL1034', ('DS', '011-2019-JUS'): 'L27584',
}

# alias por nombre (orden: más específicos primero). Se aplican sobre el texto con espacios normalizados.
NAME_ALIASES = [
    ('RL27157', r'Reglamento\s+de\s+la\s+Ley\s+(?:N\s*)?27157'),
    ('REGL', r'Reglamento\s+(?:de\s+la\s+Ley|del\s+Decreto\s+Legislativo|del\s+D\.\s?Leg\.|del\s+TUO|de\s+la|del)\s+[^\n,;:]{0,60}?\d{3,5}'),
    ('NCPCO', r'Nuevo\s+C[óo]digo\s+Procesal\s+Constitucional'),
    ('NCPCO', r'C[óo]digo\s+Procesal\s+Constitucional'),  # el vigente es la Ley 31307; si dice «anterior» se corrige luego
    ('CPC', r'(?:TUO\s+del\s+|Texto\s+[ÚU]nico\s+Ordenado\s+del\s+)?C[óo]digo\s+Procesal\s+Civil'),
    ('CPP', r'(?:Nuevo\s+)?C[óo]digo\s+Procesal\s+Penal'),
    ('CPPEN40', r'C[óo]digo\s+de\s+Procedimientos\s+Penales'),
    ('CPMP', r'C[óo]digo\s+Penal\s+Militar\s+Policial'),
    ('CEP', r'C[óo]digo\s+de\s+Ejecuci[óo]n\s+Penal'),
    ('CRPA', r'C[óo]digo\s+de\s+Responsabilidad\s+Penal\s+de\s+Adolescentes'),
    ('CP', r'C[óo]digo\s+Penal'),
    ('CC', r'C[óo]digo\s+Civil'),
    ('CT', r'C[óo]digo\s+Tributario'),
    ('CNA', r'C[óo]digo\s+de\s+los\s+Ni[ñn]os\s+y\s+(?:los\s+)?Adolescentes'),
    ('CPDC', r'C[óo]digo\s+de\s+Protecci[óo]n\s+y\s+Defensa\s+del\s+Consumidor'),
    ('CONST', r'Constituci[óo]n(?:\s+Pol[íi]tica)?(?:\s+del\s+(?:Per[úu]|Estado))?(?:\s+de\s+1993)?'),
    ('LGS', r'Ley\s+General\s+de\s+Sociedades'),
    ('DL1049', r'(?:Decreto\s+Legislativo\s+del\s+Notariado|Ley\s+del\s+Notariado)'),
    ('L26662', r'Ley\s+de\s+(?:la\s+)?Competencia\s+Notarial(?:\s+en\s+Asuntos\s+No\s+Contenciosos)?'),
    ('NLPT', r'Nueva\s+Ley\s+Procesal\s+del\s+Trabajo'),
    ('LPT26636', r'Ley\s+Procesal\s+del\s+Trabajo'),
    ('LPAG', r'Ley\s+del\s+Procedimiento\s+Administrativo\s+General'),
    ('LOPJ', r'Ley\s+Org[áa]nica\s+del\s+Poder\s+Judicial'),
    ('LOMP', r'Ley\s+Org[áa]nica\s+del\s+Ministerio\s+P[úu]blico'),
    ('L30916', r'Ley\s+Org[áa]nica\s+de\s+la\s+Junta\s+Nacional\s+de\s+Justicia'),
    ('L29277', r'Ley\s+de\s+(?:la\s+)?Carrera\s+Judicial'),
    ('L30483', r'Ley\s+de\s+(?:la\s+)?Carrera\s+Fiscal'),
    ('LTV', r'Ley\s+de\s+T[íi]tulos\s+Valores'),
    ('LGSC', r'Ley\s+General\s+del\s+Sistema\s+Concursal'),
    ('L26702', r'Ley\s+General\s+del\s+Sistema\s+Financiero'),
    ('L26872', r'Ley\s+de\s+Conciliaci[óo]n'),
    ('L30077', r'Ley\s+contra\s+el\s+Crimen\s+Organizado'),
    ('LGIT', r'Ley\s+General\s+de\s+Inspecci[óo]n\s+del\s+Trabajo'),
    ('LDI', r'Ley\s+de\s+Delitos\s+Inform[áa]ticos'),
    ('LPCL', r'Ley\s+de\s+Productividad\s+y\s+Competitividad\s+Laboral'),
    ('LRCT', r'Ley\s+de\s+Relaciones\s+Colectivas\s+de\s+Trabajo'),
    ('DL813', r'Ley\s+Penal\s+Tributaria'),
    ('LGCP', r'Ley\s+General\s+de\s+Contrataciones\s+P[úu]blicas'),
    ('LGM', r'Ley\s+General\s+de\s+Miner[íi]a'),
    ('CADH', r'Convenci[óo]n\s+Americana(?:\s+sobre\s+Derechos\s+Humanos)?'),
    ('DL1071', r'Ley\s+(?:General\s+)?de\s+Arbitraje'),
    ('RIRP', r'Reglamento\s+de\s+Inscripciones\s+del\s+Registro\s+de\s+Predios'),
]
# abreviaturas (sensibles a mayúsculas)
ABBR = {
    'CC': 'CC', 'C.C.': 'CC', 'CP': 'CP', 'C.P.': 'CP', 'CPC': 'CPC', 'C.P.C.': 'CPC', 'CPP': 'CPP', 'NCPP': 'CPP',
    'C.P.P.': 'CPP', 'LGS': 'LGS', 'NLPT': 'NLPT', 'LPAG': 'LPAG', 'TUO LPAG': 'LPAG', 'NCPCo': 'NCPCO', 'CPCo': 'NCPCO',
    'NCPConst': 'NCPCO', 'CPConst': 'NCPCO', 'CPCons': 'NCPCO', 'CNA': 'CNA', 'CT': 'CT', 'LOPJ': 'LOPJ', 'LOMP': 'LOMP',
    'Const.': 'CONST', 'CPE': 'CONST', 'LTV': 'LTV', 'CdePP': 'CPPEN40', 'C. de P.P.': 'CPPEN40', 'LCN': 'L26662',
    'DLN': 'DL1049', 'LGSC': 'LGSC', 'CRPA': 'CRPA', 'CEP': 'CEP', 'CPDC': 'CPDC', 'LPCL': 'LPCL', 'LOJNJ': 'L30916',
    'CADH': 'CADH', 'RGRP': 'RGRP', 'LCF': 'L30483', 'LCJ': 'L29277', 'LRCT': 'LRCT',
}
