"""Norm catalogue of the ``legal-pe`` corpus profile (Peruvian law): names, aliases, numbers and abbreviations.

Corpus data. The tables are the ones audited in experiment E4 (``docs/research/derecho/analisis-rag-2026-11-30/
experimentos/e4/common.py``: ``NORMS``, ``NUMBERED``, ``NAME_ALIASES``, ``ABBR``) and the Peru-specific rules of its
extractor and resolver (``02_extract.py``, ``04_resolve.py``); the generic mechanism that reads them is in
``domain/services`` (``norm_citation_extraction``, ``article_segmentation``, ``norm_citation_resolution``).
Which document of a collection holds each norm is not catalogue data: the structural index records it when a norm
is indexed.
"""

from __future__ import annotations

from atenex_nova.domain.value_objects.norm_catalog import (
    AliasOverride,
    NormCatalog,
    NumberedNormPattern,
)

__all__ = ["LEGAL_PE_NORM_CATALOG", "NORM_NAMES"]

# norm key -> name shown with the official text of an article
NORM_NAMES: dict[str, str] = {
    "CONST": "Constitución Política del Perú de 1993",
    "CC": "Código Civil (D. Leg. 295)",
    "CP": "Código Penal (D. Leg. 635)",
    "CPC": "TUO del Código Procesal Civil (RM 010-93-JUS)",
    "CPP": "Código Procesal Penal (D. Leg. 957)",
    "LGS": "Ley General de Sociedades (Ley 26887)",
    "DL1049": "Decreto Legislativo del Notariado (D. Leg. 1049)",
    "L26662": "Ley de Competencia Notarial en Asuntos No Contenciosos (Ley 26662)",
    "NLPT": "Nueva Ley Procesal del Trabajo (Ley 29497)",
    "LPAG": "TUO de la Ley 27444, del Procedimiento Administrativo General",
    "NCPCO": "Nuevo Código Procesal Constitucional (Ley 31307)",
    "CPCO04": "Código Procesal Constitucional anterior (Ley 28237)",
    "L30364": "TUO de la Ley 30364 (violencia contra las mujeres y el grupo familiar)",
    "CNA": "Código de los Niños y Adolescentes (Ley 27337)",
    "L27157": "Ley 27157 (regularización de edificaciones)",
    "RL27157": "TUO del Reglamento de la Ley 27157 (DS 035-2006-VIVIENDA)",
    "LOPJ": "TUO de la Ley Orgánica del Poder Judicial",
    "LOMP": "Ley Orgánica del Ministerio Público (D. Leg. 052)",
    "L29277": "Ley de la Carrera Judicial (Ley 29277)",
    "L30483": "Ley de la Carrera Fiscal (Ley 30483)",
    "L30916": "Ley Orgánica de la Junta Nacional de Justicia (Ley 30916)",
    "DL1071": "Decreto Legislativo que norma el arbitraje (D. Leg. 1071)",
    "CT": "TUO del Código Tributario",
    "LTV": "Ley de Títulos Valores (Ley 27287)",
    "DL1106": "D. Leg. 1106, lucha eficaz contra el lavado de activos",
    "L30077": "Ley contra el Crimen Organizado (Ley 30077)",
    "L29227": "Ley 29227 (separación convencional y divorcio ulterior en municipalidades y notarías)",
    "CRPA": "Código de Responsabilidad Penal de Adolescentes (D. Leg. 1348)",
    "CEP": "TUO del Código de Ejecución Penal",
    "L26702": "Ley General del Sistema Financiero (Ley 26702)",
    "LPCL": "TUO del D. Leg. 728 (Ley de Productividad y Competitividad Laboral)",
    "L27584": "TUO de la Ley 27584 (proceso contencioso administrativo)",
    "CPDC": "Código de Protección y Defensa del Consumidor (Ley 29571)",
    "L30424": "Ley 30424 (responsabilidad administrativa de las personas jurídicas)",
    "L26872": "Ley de Conciliación (Ley 26872)",
    "L30933": "Ley 30933 (desalojo con intervención notarial)",
    "LGSC": "Ley General del Sistema Concursal (Ley 27809)",
    "L27806": "TUO de la Ley 27806 (transparencia y acceso a la información pública)",
    "CPMP": "Código Penal Militar Policial (D. Leg. 1094)",
    "CPPEN40": "Código de Procedimientos Penales (Ley 9024)",
    "DL1373": "D. Leg. 1373, extinción de dominio",
    "CADH": "Convención Americana sobre Derechos Humanos",
    "LPT26636": "Ley Procesal del Trabajo (Ley 26636)",
    "LCTS": "TUO de la Ley de CTS (DS 001-97-TR)",
    "LRCT": "TUO de la Ley de Relaciones Colectivas de Trabajo (DS 010-2003-TR)",
    "LGIT": "Ley General de Inspección del Trabajo (Ley 28806)",
    "LDI": "Ley de Delitos Informáticos (Ley 30096)",
    "DL813": "Ley Penal Tributaria (D. Leg. 813)",
    "LGM": "TUO de la Ley General de Minería (DS 014-92-EM)",
    "L27333": "Ley 27333 (complementaria a la Ley 26662)",
    "LPNP": "Ley de la Policía Nacional del Perú (D. Leg. 1267)",
    "RIRP": "Reglamento de Inscripciones del Registro de Predios (Res. 097-2013-SUNARP-SN)",
    "L26366": "Ley 26366 (SINARP y SUNARP)",
    "DL1044": "Ley de Represión de la Competencia Desleal (D. Leg. 1044)",
    "DL1034": "TUO de la Ley de Represión de Conductas Anticompetitivas (D. Leg. 1034)",
    "LGCP": "Ley General de Contrataciones Públicas (Ley 32069)",
}

# (kind, number) -> norm key
_NUMBERED: dict[tuple[str, str], str] = {
    ("LEY", "26887"): "LGS", ("LEY", "27444"): "LPAG", ("LEY", "29497"): "NLPT", ("LEY", "31307"): "NCPCO",
    ("LEY", "28237"): "CPCO04", ("LEY", "26662"): "L26662", ("LEY", "30364"): "L30364", ("LEY", "27337"): "CNA",
    ("LEY", "27157"): "L27157", ("LEY", "29277"): "L29277", ("LEY", "30483"): "L30483", ("LEY", "30916"): "L30916",
    ("LEY", "27287"): "LTV", ("LEY", "30077"): "L30077", ("LEY", "29227"): "L29227", ("LEY", "26702"): "L26702",
    ("LEY", "27584"): "L27584", ("LEY", "29571"): "CPDC", ("LEY", "30424"): "L30424", ("LEY", "26872"): "L26872",
    ("LEY", "30933"): "L30933", ("LEY", "27809"): "LGSC", ("LEY", "27806"): "L27806", ("LEY", "9024"): "CPPEN40",
    ("LEY", "26636"): "LPT26636", ("LEY", "28806"): "LGIT", ("LEY", "30096"): "LDI", ("LEY", "27333"): "L27333",
    ("LEY", "26366"): "L26366", ("LEY", "32069"): "LGCP", ("DL", "295"): "CC", ("DL", "635"): "CP",
    ("DL", "768"): "CPC", ("DL", "957"): "CPP", ("DL", "1049"): "DL1049", ("DL", "052"): "LOMP", ("DL", "52"): "LOMP",
    ("DL", "1071"): "DL1071", ("DL", "1106"): "DL1106", ("DL", "1348"): "CRPA", ("DL", "654"): "CEP",
    ("DL", "728"): "LPCL", ("DL", "1094"): "CPMP", ("DL", "1373"): "DL1373", ("DL", "813"): "DL813",
    ("DL", "1267"): "LPNP", ("DL", "1044"): "DL1044", ("DL", "1034"): "DL1034", ("DL", "816"): "CT",
    ("DS", "003-97-TR"): "LPCL", ("DS", "001-97-TR"): "LCTS", ("DS", "010-2003-TR"): "LRCT",
    ("DS", "004-2019-JUS"): "LPAG", ("DS", "006-2017-JUS"): "LPAG", ("DS", "006-2026-JUS"): "LPAG",
    ("DS", "133-2013-EF"): "CT", ("DS", "035-2006-VIVIENDA"): "RL27157", ("DS", "014-92-EM"): "LGM",
    ("DS", "017-93-JUS"): "LOPJ", ("DS", "030-2019-PCM"): "DL1034", ("DS", "011-2019-JUS"): "L27584",
}

# Name aliases, most specific first; applied to text with normalised spaces.
_NAME_ALIASES: tuple[tuple[str, str], ...] = (
    ("RL27157", r"Reglamento\s+de\s+la\s+Ley\s+(?:N\s*)?27157"),
    ("REGL",
     r"Reglamento\s+(?:de\s+la\s+Ley|del\s+Decreto\s+Legislativo|del\s+D\.\s?Leg\.|"
     r"del\s+TUO|de\s+la|del)\s+[^\n,;:]{0,60}?\d{3,5}"),
    ("NCPCO", r"Nuevo\s+[Cc][óo]digo\s+Procesal\s+Constitucional"),
    ("NCPCO", r"[Cc][óo]digo\s+Procesal\s+Constitucional"),  # the code in force is Ley 31307; see _ALIAS_OVERRIDES
    ("CPC", r"(?:TUO\s+del\s+|Texto\s+[ÚU]nico\s+Ordenado\s+del\s+)?[Cc][óo]digo\s+Procesal\s+Civil"),
    ("CPP", r"(?:Nuevo\s+)?[Cc][óo]digo\s+Procesal\s+Penal"),
    ("CPPEN40", r"[Cc][óo]digo\s+de\s+Procedimientos\s+Penales"),
    ("CPMP", r"[Cc][óo]digo\s+Penal\s+Militar\s+Policial"),
    ("CEP", r"[Cc][óo]digo\s+de\s+Ejecuci[óo]n\s+Penal"),
    ("CRPA", r"[Cc][óo]digo\s+de\s+Responsabilidad\s+Penal\s+de\s+Adolescentes"),
    ("CP", r"[Cc][óo]digo\s+Penal"),
    ("CC", r"[Cc][óo]digo\s+Civil"),
    ("CT", r"[Cc][óo]digo\s+Tributario"),
    ("CNA", r"[Cc][óo]digo\s+de\s+los\s+Ni[ñn]os\s+y\s+(?:los\s+)?Adolescentes"),
    ("CPDC", r"[Cc][óo]digo\s+de\s+Protecci[óo]n\s+y\s+Defensa\s+del\s+Consumidor"),
    ("CONST", r"Constituci[óo]n(?:\s+Pol[íi]tica)?(?:\s+del\s+(?:Per[úu]|Estado))?(?:\s+de\s+1993)?"),
    ("LGS", r"Ley\s+General\s+de\s+Sociedades"),
    ("DL1049", r"(?:Decreto\s+Legislativo\s+del\s+Notariado|Ley\s+del\s+Notariado)"),
    ("L26662", r"Ley\s+de\s+(?:la\s+)?Competencia\s+Notarial(?:\s+en\s+Asuntos\s+No\s+Contenciosos)?"),
    ("NLPT", r"Nueva\s+Ley\s+Procesal\s+del\s+Trabajo"),
    ("LPT26636", r"Ley\s+Procesal\s+del\s+Trabajo"),
    ("LPAG", r"Ley\s+del\s+Procedimiento\s+Administrativo\s+General"),
    ("LOPJ", r"Ley\s+Org[áa]nica\s+del\s+Poder\s+Judicial"),
    ("LOMP", r"Ley\s+Org[áa]nica\s+del\s+Ministerio\s+P[úu]blico"),
    ("L30916", r"Ley\s+Org[áa]nica\s+de\s+la\s+Junta\s+Nacional\s+de\s+Justicia"),
    ("L29277", r"Ley\s+de\s+(?:la\s+)?Carrera\s+Judicial"),
    ("L30483", r"Ley\s+de\s+(?:la\s+)?Carrera\s+Fiscal"),
    ("LTV", r"Ley\s+de\s+T[íi]tulos\s+Valores"),
    ("LGSC", r"Ley\s+General\s+del\s+Sistema\s+Concursal"),
    ("L26702", r"Ley\s+General\s+del\s+Sistema\s+Financiero"),
    ("L26872", r"Ley\s+de\s+Conciliaci[óo]n"),
    ("L30077", r"Ley\s+contra\s+el\s+Crimen\s+Organizado"),
    ("LGIT", r"Ley\s+General\s+de\s+Inspecci[óo]n\s+del\s+Trabajo"),
    ("LDI", r"Ley\s+de\s+Delitos\s+Inform[áa]ticos"),
    ("LPCL", r"Ley\s+de\s+Productividad\s+y\s+Competitividad\s+Laboral"),
    ("LRCT", r"Ley\s+de\s+Relaciones\s+Colectivas\s+de\s+Trabajo"),
    ("DL813", r"Ley\s+Penal\s+Tributaria"),
    ("LGCP", r"Ley\s+General\s+de\s+Contrataciones\s+P[úu]blicas"),
    ("LGM", r"Ley\s+General\s+de\s+Miner[íi]a"),
    ("CADH", r"Convenci[óo]n\s+Americana(?:\s+sobre\s+Derechos\s+Humanos)?"),
    ("DL1071", r"Ley\s+(?:General\s+)?de\s+Arbitraje"),
    ("RIRP", r"Reglamento\s+de\s+Inscripciones\s+del\s+Registro\s+de\s+Predios"),
)

# Abbreviations (case-sensitive)
_ABBREVIATIONS: dict[str, str] = {
    "CC": "CC", "C.C.": "CC", "CP": "CP", "C.P.": "CP", "CPC": "CPC", "C.P.C.": "CPC", "CPP": "CPP", "NCPP": "CPP",
    "C.P.P.": "CPP", "LGS": "LGS", "NLPT": "NLPT", "LPAG": "LPAG", "TUO LPAG": "LPAG", "NCPCo": "NCPCO",
    "CPCo": "NCPCO", "NCPConst": "NCPCO", "CPConst": "NCPCO", "CPCons": "NCPCO", "CNA": "CNA", "CT": "CT",
    "LOPJ": "LOPJ", "LOMP": "LOMP", "Const.": "CONST", "CPE": "CONST", "LTV": "LTV", "CdePP": "CPPEN40",
    "C. de P.P.": "CPPEN40", "LCN": "L26662", "DLN": "DL1049", "LGSC": "LGSC", "CRPA": "CRPA", "CEP": "CEP",
    "CPDC": "CPDC", "LPCL": "LPCL", "LOJNJ": "L30916", "CADH": "CADH", "RGRP": "RGRP", "LCF": "L30483",
    "LCJ": "L29277", "LRCT": "LRCT",
}

# Norms cited by kind and number; group 1 is the number.
_NUMBER_PATTERNS = (
    NumberedNormPattern("LEY", r"\b(?:Ley|LEY|ley)\s+(?:Org[áa]nica\s+)?(\d{1,2}[\.\s]\d{3}|\d{3,5})\b"),
    NumberedNormPattern(
        "DL", r"(?:\bDecreto\s+Legislativo|\bD\.\s?Leg(?:islativo)?\.?|\bD\.\s?L\.|\bDL|\bDec\.\s?Leg\.)\s*(\d{2,4})\b"),
    NumberedNormPattern("DS", r"(?:\bDecreto\s+Supremo|\bD\.\s?S\.|\bDS)\s*(\d{3}-\d{2,4}-[A-Z]{2,9})",
                        strip_separators=False),
)

# Mentions of norms outside the catalogue (resolutions, regulations, plenary agreements, treaties).
_OTHER_PATTERN = (
    r"\b(?:Resoluci[óo]n|Res\.)\s+(?:de\s+)?(?:Superintendencia|SBS|Jefatural|Ministerial|Administrativa|del\s+\w+)?"
    r"[^\n,;:]{0,40}?\d+-\d{4}[-/A-Z]*"
    r"|\bReglamento\s+General\s+de\s+los\s+Registros\s+P[úu]blicos|\bRGRP\b|\bAcuerdo\s+Plenario[^\n,;:]{0,30}"
    r"|\bReglamento\s+(?:de|del)\s+(?:la\s+|los\s+|las\s+)?[A-ZÁÉÍÓÚ][^\n,;:\.\(]{3,60}"
    r"|\b(?:TUO|Texto\s+[ÚU]nico\s+Ordenado)\s+de\s+la\s+Ley\s+(?:de|del)\s+[A-ZÁÉÍÓÚ][^\n,;:\.\(]{2,40}"
    r"|\b(?:Convenio|Convención|Pacto|Declaración|Tratado|Estatuto|Protocolo)\s+"
    r"(?:de|sobre|Internacional|Universal|Americana|Interamericana)[^\n,;:\.]{0,60}|\bDUDH\b|\bPIDCP\b|\bPIDESC\b"
)
# Ordered (key, test on the matched text); anything else is ``OTRA``.
_OTHER_CLASSES = (
    ("RGRP", r"Registros Públicos|^RGRP$"),
    ("AP", r"^Acuerdo"),
    ("RES", r"^Res"),
    ("REGL", r"^Reglamento"),
)

_ALIAS_OVERRIDES = (
    # «Código Procesal Constitucional anterior / derogado / (Ley 28237)» is the 2004 code, not Ley 31307
    AliasOverride("NCPCO", r"anterior|derogad|28237", "CPCO04"),
)

LEGAL_PE_NORM_CATALOG = NormCatalog(
    names=NORM_NAMES,
    name_aliases=_NAME_ALIASES,
    abbreviations=_ABBREVIATIONS,
    numbered=_NUMBERED,
    number_patterns=_NUMBER_PATTERNS,
    other_pattern=_OTHER_PATTERN,
    other_classes=_OTHER_CLASSES,
    other_key="OTRA",
    unknown_key="DESCONOCIDA",
    generic_keys=frozenset({"OTRA", "RES", "AP", "REGL"}),
    non_norm_keys=frozenset({"AP"}),
    alias_overrides=_ALIAS_OVERRIDES,
    reverse_abbreviations=("CC", "CP", "CPC", "CPP", "NCPP", "LGS", "NLPT", "LPAG", "Const."),
    # «CC 1984» / «CC 1936» are the civil codes of those years; any other year-like number is an article of the CC
    reverse_year_like={"CC": frozenset({1936, 1984})},
    non_norm_nouns=r"(?:T[íi]tulo|Libro|Cap[íi]tulo|Secci[óo]n|Pleno|Corte|Tribunal|Sala|Juez|Fiscal|Estado|Per[úu])\b",
    regulation_keys=frozenset({"RL27157", "RIRP"}),
    not_comparable={
        # E4: the corpus text (labelled TUO DS 006-2026-JUS) keeps the original numbering of Ley 27444, while
        # citations use the numbering of the TUO DS 004-2019-JUS. Review when the collection indexes another text.
        "LPAG": "indexed text and citations use different numberings of Ley 27444",
    },
    # E4: the corpus holds the 2020 TUO of Ley 30364 (renumbered); only citations that say «TUO» are compared
    requires_marker={"L30364": r"TUO|Texto\s+[ÚU]nico"},
    verified_keys=frozenset({"CONST", "CC", "CP", "CPC", "CPP", "LGS", "DL1049", "L26662", "NLPT", "NCPCO", "L30364",
                             "LTV", "DL1071", "CRPA", "L27584"}),
)
