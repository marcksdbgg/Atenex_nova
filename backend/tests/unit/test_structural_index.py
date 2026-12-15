"""Structural index norm+article: article segmentation, citation extraction, resolution, SQLite sidecar, builder.

The extraction cases are the citation forms listed in the E4 README
(``docs/research/derecho/analisis-rag-2026-11-30/experimentos/e4/README.md`` §2.2).
"""

from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

from atenex_nova.application.policies.corpus_profiles.legal_pe import LEGAL_PE_PROFILE
from atenex_nova.application.policies.corpus_profiles.legal_pe_norms import LEGAL_PE_NORM_CATALOG
from atenex_nova.application.policies.evidence_profiles import GENERIC_ES_PROFILE
from atenex_nova.application.structural_index_builder import StructuralIndexBuilder
from atenex_nova.domain.services.article_segmentation import (
    clean_article_text,
    longest_increasing,
    roman_value,
    segment_articles,
)
from atenex_nova.domain.services.norm_citation_extraction import NormCitationExtractor
from atenex_nova.domain.services.norm_citation_resolution import resolve_citation
from atenex_nova.domain.value_objects.norm_catalog import NormCatalog, NumberedNormPattern
from atenex_nova.domain.value_objects.structural_index import (
    Attribution,
    IndexedArticle,
    NormCitation,
    NormSummary,
    ResolutionStatus,
)
from atenex_nova.infrastructure.indexes.sqlite_structural_index import SqliteStructuralIndex

EXTRACTOR = NormCitationExtractor(LEGAL_PE_NORM_CATALOG)

# --- article segmentation ----------------------------------------------------------------------------------------

DECREE = """DECRETO SUPREMO N° 001-2020-JUS

Artículo 1.- Aprobación del Texto Único Ordenado
Se aprueba el Texto Único Ordenado de la Ley de Ejemplo, que consta de nueve artículos.

Artículo 2.- Refrendo
El presente decreto supremo es refrendado por el Ministro de Justicia y Derechos Humanos.

"""

LAW = """LEY DE EJEMPLO

ÍNDICE
Artículo 1 ............ 3
Artículo 2 ............ 4

TÍTULO PRELIMINAR

Artículo I.- Principio de legalidad
Nadie será sancionado por un acto no previsto en la ley.

Artículo II.- Principio de buena fe
Las partes actúan de buena fe.

TÍTULO I

Artículo 1.- Objeto
La presente ley regula el ejemplo y su aplicación en todo el territorio.

Art. 2°.- Ámbito
Se aplica a todas las personas, conforme al artículo 5 de la Constitución.

Artículo 2-A.- Excepciones
No se aplica a los casos previstos en norma especial.

ARTÍCULO 3. Definiciones
Para esta ley se entiende por ejemplo todo caso ilustrativo.

"Artículo 875.- Se agrega un párrafo al Código de referencia."

Artículo 4.- Plazo
El plazo es de diez días hábiles.

Artículo 5.- Recursos
Procede el recurso de apelación.

(*) Artículos 6 al 8.- Derogados por la Ley 30000.

Artículo 9.- Vigencia
La ley rige desde el día siguiente de su publicación.

DISPOSICIONES FINALES

Primera.- Deróganse las normas que se opongan.
"""


def test_segmenter_finds_the_articles_of_the_norm_and_skips_what_is_not_a_heading():
    text = DECREE + LAW
    seg = segment_articles(text)
    assert seg is not None
    by_key = {span.article: span for span in seg.articles}
    assert list(by_key) == ["1", "2", "2-A", "3", "4", "5", "9", "6", "7", "8", "TP-I", "TP-II"]
    # the approving decree is another segment; the table of contents and the amending article are not headings
    assert seg.segments == ((1, 2, 2), (1, 9, 7)) and seg.segment_chosen == 1
    assert "875" not in by_key
    assert text[by_key["1"].start:by_key["1"].end].startswith("Artículo 1.- Objeto\nLa presente ley regula")
    assert text[by_key["2"].start:by_key["2"].end].strip().endswith("artículo 5 de la Constitución.")
    assert text[by_key["2-A"].start:].startswith("Artículo 2-A.- Excepciones")
    assert "Se agrega un párrafo" in text[by_key["3"].start:by_key["3"].end]  # stays inside article 3
    # the last article stops at the final provisions
    assert text[by_key["9"].start:by_key["9"].end].strip().endswith("publicación.")
    assert all(by_key[n].repealed_in_block for n in ("6", "7", "8")) and not by_key["5"].repealed_in_block
    assert "Derogados por la Ley 30000" in text[by_key["7"].start:by_key["7"].end]
    assert seg.tp_articles == ("TP-I", "TP-II")
    assert text[by_key["TP-II"].start:by_key["TP-II"].end].strip().endswith("actúan de buena fe.\n\nTÍTULO I")
    assert (seg.max_article, seg.missing_base_numbers, seg.coverage, seg.complete) == (9, (), 1.0, True)
    assert seg.suffix_mentions == frozenset({"2-A"})
    assert segment_articles("Texto sin ningún encabezado de artículo.") is None


def test_segmenter_cuts_transcribed_articles_of_another_norm_and_reports_incompleteness():
    body = "".join(f"Artículo {n}.- Regla {n}\nTexto de la regla número {n}.\n\n" for n in range(1, 21))
    transcribed = ("Artículo 108.- Homicidio calificado\nTexto transcrito del Código Penal.\n\n"
                   "Artículo 121.- Lesiones graves\nTexto transcrito del Código Penal.\n\n")
    seg = segment_articles("LEY ESPECIAL\n\n" + body + transcribed)
    assert seg is not None and seg.max_article == 20 and len(seg.articles) == 20
    assert not seg.complete or seg.tail_ok  # no final provisions, but the last article reaches the segment end
    gap = "".join(f"Artículo {n}.- Regla {n}\nTexto {n}.\n\n" for n in [*range(1, 6), *range(30, 41)])
    with_gap = segment_articles("LEY CON HUECO\n\n" + gap + "DISPOSICIONES FINALES\n")
    assert with_gap is not None and with_gap.longest_gap == 24 and not with_gap.complete
    assert with_gap.missing_base_numbers[:2] == (6, 7)


def test_regulations_are_skipped_unless_the_norm_is_a_regulation():
    regulation = "".join(f"Artículo {n}.- {'Objeto del reglamento' if n == 1 else f'Regla {n}'}\nTexto {n}.\n\n"
                         for n in range(1, 6))
    law = "".join(f"Artículo {n}.- Disposición {n}\nContenido {n}.\n\n" for n in range(1, 8))
    text = "REGLAMENTO\n\n" + regulation + "LEY\n\n" + law + "DISPOSICIONES FINALES\n"
    as_law = segment_articles(text)
    as_regulation = segment_articles(text, is_regulation=True)
    assert as_law is not None and as_regulation is not None
    assert (as_law.segment_chosen, as_law.max_article) == (1, 7)
    assert (as_regulation.segment_chosen, as_regulation.max_article) == (0, 5)
    assert segment_articles(text, segment_index=0).max_article == 5  # type: ignore[union-attr]


def test_segmentation_helpers():
    assert [roman_value(n) for n in ("I", "IV", "IX", "XIV", "XL")] == [1, 4, 9, 14, 40]
    assert longest_increasing([1, 2, 875, 3, 3, 4]) == [0, 1, 3, 5]
    assert clean_article_text("Artículo 1.-   Objeto\x0c\n\n\n\nTexto \t final  ") == "Artículo 1.- Objeto\n\nTexto final"


# --- citation extraction (E4 README §2.2) -------------------------------------------------------------------------


def _cites(text: str) -> list[tuple[str, str, str]]:
    return [(c.norm, c.article, c.attribution.value) for c in EXTRACTOR.extract(text)]


@pytest.mark.parametrize(("text", "expected"), [
    ("La propiedad es imprescriptible según el artículo 927 del Código Civil.", [("CC", "927", "following")]),
    ("Procede el proceso inmediato conforme al art. 446.1 del CPP.", [("CPP", "446", "following")]),
    ("Los arts. 200 y 201 de la Constitución regulan las garantías.",
     [("CONST", "200", "following"), ("CONST", "201", "following")]),
    ("Véanse los artículos 38, 43 y 44 de la Constitución Política del Perú.",
     [("CONST", "38", "following"), ("CONST", "43", "following"), ("CONST", "44", "following")]),
    ("El feminicidio está en el artículo 108-B del Código Penal.", [("CP", "108-B", "following")]),
    ("El artículo IV del Título Preliminar del Código Civil prohíbe la analogía.", [("CC", "TP-IV", "following")]),
    ("La Norma II del Título Preliminar del Código Tributario define los tributos.", [("CT", "TP-II", "following")]),
    ("Los artículos 1 a 4 de la Ley 26662 fijan la competencia.",
     [("L26662", str(n), "following") for n in range(1, 5)]),
    ("Base legal: CC 927 y CP 20.2.", [("CC", "927", "abbreviation"), ("CP", "20", "abbreviation")]),
    ("Según el artículo 5 de la Ley N.º 26662 el trámite es notarial.", [("L26662", "5", "following")]),
    ("El artículo 10 del TUO de la Ley 27584 fija la competencia.", [("L27584", "10", "following")]),
    ("El art. 446 (CPP) regula el proceso inmediato.", [("CPP", "446", "following")]),
])
def test_citation_forms(text, expected):
    assert _cites(text) == expected


def test_subdivisions_are_kept_apart_from_the_article():
    dotted, = EXTRACTOR.extract("El art. 2.24.f de la Constitución protege la libertad personal.")
    assert (dotted.norm, dotted.article, dotted.sub) == ("CONST", "2", ".24.f")
    worded, = EXTRACTOR.extract("El artículo 2, inciso 24, literal e) de la Constitución consagra la presunción.")
    assert (worded.article, worded.inciso) == ("2", "inciso 24 literal e)")
    paragraph, = EXTRACTOR.extract("El artículo 950, segundo párrafo, del Código Civil exige cinco años.")
    assert (paragraph.norm, paragraph.article, paragraph.inciso) == ("CC", "950", "segundo párrafo")
    assert paragraph.raw == "artículo 950, segundo párrafo" and paragraph.claim.startswith("El artículo 950")


def test_long_ranges_are_flagged_not_expanded():
    long_range, = EXTRACTOR.extract("Los artículos 1 al 40 de la Ley General de Sociedades son reglas generales.")
    assert (long_range.norm, long_range.article, long_range.long_range) == ("LGS", "1", True)
    assert not any(c.long_range for c in EXTRACTOR.extract("Los artículos 1 al 5 del Código Civil."))


def test_norm_attribution_order():
    # (1) the norm that follows the article; «del mismo código» repeats it; an amending norm is never the cited one
    text = ("El artículo 446 del CPP, modificado por el D. Leg. 1194, regula el proceso inmediato; "
            "el artículo 447 del mismo código fija la audiencia.")
    assert _cites(text) == [("CPP", "446", "following"), ("CPP", "447", "same")]
    # (2) the last norm named earlier in the same sentence
    assert _cites("Conforme al Código Civil, el artículo 1969 exige dolo o culpa.") == [("CC", "1969", "previous")]
    # (3) the nearest norm named earlier in the text: a previous sentence or a label
    assert _cites("El Código Procesal Penal regula la flagrancia. El artículo 259 permite la detención.") == [
        ("CPP", "259", "inferred")]
    assert _cites("Código Penal:\nEl plazo es de cuatro años.\nSe aplica el artículo 80.") == [
        ("CP", "80", "inferred")]
    amended = "El Código Penal fija la pena. El artículo 108, modificado por la Ley 30054, la agrava."
    assert _cites(amended) == [("CP", "108", "inferred")]
    # nothing to attach
    assert _cites("Se aplica el artículo 139 de dicha norma.") == [("DESCONOCIDA", "139", "same")]
    assert _cites("Se aplica el artículo 139.") == [("DESCONOCIDA", "139", "none")]


def test_norms_outside_the_catalogue_do_not_borrow_a_catalogued_one():
    text = ("El artículo 2011 del Código Civil y el artículo 32 del Reglamento General de los Registros Públicos "
            "regulan la calificación.")
    assert _cites(text) == [("CC", "2011", "following"), ("RGRP", "32", "following")]
    assert _cites("Lo dispone el artículo 15 de la Ley 29999.") == [("LEY-29999", "15", "following")]
    assert _cites("Lo exige el artículo 7 de la Ley de Cosas Diversas.") == [("OTRA", "7", "following")]
    # a resolution in parentheses is an alias of the norm it follows
    alias = "El artículo 12 del Reglamento de Inscripciones del Registro de Predios (Res. 097-2013-SUNARP-SN) lo exige."
    assert _cites(alias) == [("RIRP", "12", "following")]
    # «anterior» switches the alias to the repealed code
    assert _cites("El artículo 8 del Código Procesal Constitucional anterior fue sustituido.") == [
        ("CPCO04", "8", "following")]
    assert _cites("El artículo 8 del Código Procesal Constitucional rige.") == [("NCPCO", "8", "following")]


def test_reverse_form_skips_years():
    assert _cites("El Código Civil de 1984 (CC 1984) rige desde noviembre; CC 1969 regula la responsabilidad.") == [
        ("CC", "1969", "abbreviation")]
    assert _cites("El CP 1991 sustituyó al de 1924; véase CP 16.") == [("CP", "16", "abbreviation")]


def test_only_the_text_after_the_last_answer_line_is_scanned():
    text = "Borrador: artículo 1 del Código Civil.\nRespuesta: B\nSe basa en el artículo 2 del Código Penal.\n+1\n"
    assert _cites(text) == [("CP", "2", "following")]


def test_the_catalogue_is_profile_data_not_a_constant_of_the_extractor():
    assert LEGAL_PE_PROFILE.norm_catalog is LEGAL_PE_NORM_CATALOG and GENERIC_ES_PROFILE.norm_catalog is None
    tiny = NormCatalog(
        names={"EST": "Estatuto del Club", "REG": "Reglamento Interno"},
        name_aliases=(("EST", r"Estatuto(?:\s+del\s+Club)?"), ("REG", r"Reglamento\s+Interno")),
        abbreviations={"EC": "EST"}, numbered={("ACUERDO", "12"): "REG"},
        number_patterns=(NumberedNormPattern("ACUERDO", r"\bAcuerdo\s+(\d+)\b"),),
        reverse_abbreviations=("EC",), unknown_key="?", other_key="OTHER")
    extractor = NormCitationExtractor(tiny)
    found = [(c.norm, c.article, c.attribution.value) for c in extractor.extract(
        "El artículo 4 del Estatuto del Club, el artículo 9 del Acuerdo 12, EC 7 y el artículo 3 del Código Civil.")]
    assert found == [("EST", "4", "following"), ("REG", "9", "following"), ("EST", "7", "abbreviation"),
                     ("OTHER", "3", "following")]
    # the legal catalogue does not know these norms, and the tiny one does not know the legal ones
    assert _cites("El artículo 4 del Estatuto del Club.") == [("OTRA", "4", "following")]


# --- resolution ---------------------------------------------------------------------------------------------------


class MemoryIndex:
    """In-memory ``StructuralIndexPort``."""

    def __init__(self) -> None:
        self.norms: dict[tuple[str, str], NormSummary] = {}
        self.articles: dict[tuple[str, str, str], IndexedArticle] = {}

    def norm_keys(self, collection_id: str) -> tuple[str, ...]:
        return tuple(sorted(norm for collection, norm in self.norms if collection == collection_id))

    def summary(self, collection_id: str, norm_key: str) -> NormSummary | None:
        return self.norms.get((collection_id, norm_key))

    def article(self, collection_id: str, norm_key: str, article: str) -> IndexedArticle | None:
        return self.articles.get((collection_id, norm_key, article))

    def replace_norm(self, collection_id: str, summary: NormSummary, articles) -> None:
        for key in [k for k in self.articles if k[:2] == (collection_id, summary.norm_key)]:
            del self.articles[key]
        self.norms[(collection_id, summary.norm_key)] = summary
        for article in articles:
            self.articles[(collection_id, summary.norm_key, article.article)] = article


class _Lookup:
    def __init__(self, index: MemoryIndex, collection_id: str = "col") -> None:
        self.index, self.collection_id = index, collection_id

    def summary(self, norm_key: str) -> NormSummary | None:
        return self.index.summary(self.collection_id, norm_key)

    def article(self, norm_key: str, article: str) -> IndexedArticle | None:
        return self.index.article(self.collection_id, norm_key, article)


def _code(norm: str, last: int, *, complete: bool = True, suffixes: tuple[str, ...] = (),
          tp: tuple[str, ...] = ()) -> tuple[NormSummary, list[IndexedArticle]]:
    keys = [*map(str, range(1, last + 1)), *suffixes, *tp]
    articles = [IndexedArticle(norm, key, f"Artículo {key}.- Texto oficial {key} de {norm}.", 0, 10) for key in keys]
    summary = NormSummary(norm, LEGAL_PE_NORM_CATALOG.name(norm), f"doc-{norm}", len(articles), last, complete, 1.0,
                          tp_articles=tp, suffix_mentions=frozenset(suffixes))
    return summary, articles


def _index() -> MemoryIndex:
    index = MemoryIndex()
    for norm, last, kwargs in (("CC", 30, {"tp": ("TP-I", "TP-II", "TP-III")}), ("CP", 20, {"suffixes": ("10-A",)}),
                               ("CNA", 15, {"complete": False}), ("LPAG", 25, {}), ("L30364", 12, {}),
                               ("LGSC", 10, {})):
        index.replace_norm("col", *_code(norm, last, **kwargs))
    return index


def _resolve(text: str, index: MemoryIndex | None = None) -> list[tuple[str, str, str, str]]:
    lookup = _Lookup(index or _index())
    out = []
    for citation in EXTRACTOR.extract(text):
        resolution, article = resolve_citation(citation, LEGAL_PE_NORM_CATALOG, lookup)
        assert (article is not None) == (resolution.status is ResolutionStatus.RESOLVED)
        out.append((citation.norm, citation.article, resolution.status.value, resolution.reason))
    return out


def test_resolution_statuses():
    assert _resolve("El artículo 7 del Código Civil.") == [("CC", "7", "resolved", "")]
    assert _resolve("El artículo II del Título Preliminar del Código Civil.") == [("CC", "TP-II", "resolved", "")]
    # nonexistent: explicit norm, complete and verified, and the article cannot exist
    assert _resolve("El artículo 99 del Código Civil.") == [
        ("CC", "99", "nonexistent", "number above the last article (30)")]
    assert _resolve("El artículo 10-F del Código Penal.") == [
        ("CP", "10-F", "nonexistent", "suffix -F has no heading in the document")]
    assert _resolve("El artículo IX del Título Preliminar del Código Civil.") == [
        ("CC", "TP-IX", "nonexistent", "preliminary title has 3 articles")]
    assert _resolve("El artículo 10-A del Código Penal.") == [("CP", "10-A", "resolved", "")]
    # unresolvable: never a fabricated error
    assert _resolve("Conforme al Código Civil, el artículo 99 lo dispone.") == [
        ("CC", "99", "unresolvable", "attribution_not_explicit")]
    assert _resolve("El artículo 99 del Código de los Niños y Adolescentes.") == [
        ("CNA", "99", "unresolvable", "norm_incomplete")]
    assert _resolve("El artículo 99 de la Ley General del Sistema Concursal.") == [
        ("LGSC", "99", "unresolvable", "norm_not_verified")]
    assert _resolve("El artículo 5 de la Ley del Procedimiento Administrativo General.") == [
        ("LPAG", "5", "unresolvable", "numbering_not_comparable")]
    assert _resolve("El artículo 5 de la Ley 30364 prohíbe la conciliación.") == [
        ("L30364", "5", "unresolvable", "numbering_not_comparable")]
    assert _resolve("El artículo 5 del TUO de la Ley 30364 define la violencia.") == [("L30364", "5", "resolved", "")]
    assert _resolve("El artículo 5 de la Ley General de Sociedades.") == [
        ("LGS", "5", "unresolvable", "norm_not_indexed")]
    assert _resolve("El artículo 5 de la Ley 29999.") == [("LEY-29999", "5", "unresolvable", "norm_not_indexed")]
    assert _resolve("Se aplica el artículo 5.") == [("DESCONOCIDA", "5", "unresolvable", "norm_not_identified")]
    assert _resolve("Los artículos 1 al 25 del Código Civil.") == [("CC", "1", "unresolvable", "long_range")]


def test_an_article_repealed_in_block_resolves_with_its_note():
    index = _index()
    summary, articles = _code("LTV", 5)
    articles[2] = IndexedArticle("LTV", "3", "Artículos 3 al 4.- Derogados por la Ley 1.", 0, 10,
                                 repealed_in_block=True)
    index.replace_norm("col", summary, articles)
    assert _resolve("El artículo 3 de la Ley de Títulos Valores.", index) == [
        ("LTV", "3", "resolved", "repealed_in_block")]
    direct, _ = resolve_citation(NormCitation("LTV", "3", Attribution.NONE), LEGAL_PE_NORM_CATALOG, _Lookup(index))
    assert direct.status is ResolutionStatus.RESOLVED


# --- SQLite sidecar and builder -----------------------------------------------------------------------------------


def test_sqlite_index_is_created_on_demand_and_never_by_a_read(tmp_path: Path):
    path = tmp_path / "nested" / "structural.sqlite3"
    index = SqliteStructuralIndex(path)
    assert index.norm_keys("col") == () and index.summary("col", "CC") is None
    assert index.article("col", "CC", "1") is None
    assert not path.exists() and not path.parent.exists()  # reading creates nothing

    summary, articles = _code("CC", 3, tp=("TP-I",), suffixes=("2-A",))
    index.replace_norm("col", summary, articles)
    assert path.is_file()
    assert index.norm_keys("col") == ("CC",) and index.norm_keys("other") == ()
    assert index.summary("col", "CC") == summary
    assert index.article("col", "CC", "2-A") == next(a for a in articles if a.article == "2-A")
    assert index.article("col", "CC", "4") is None and index.article("other", "CC", "1") is None

    # replacing a norm drops its previous articles; other norms and collections are untouched
    index.replace_norm("col", *_code("CP", 2))
    index.replace_norm("other", *_code("CC", 9))
    shorter, fewer = _code("CC", 1)
    index.replace_norm("col", shorter, fewer)
    assert index.summary("col", "CC") == shorter and index.article("col", "CC", "3") is None
    assert index.article("col", "CP", "2") is not None and index.article("other", "CC", "9") is not None
    with sqlite3.connect(path) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert tables == {"structural_norms", "structural_articles"}
    with pytest.raises(ValueError, match="belong"):
        index.replace_norm("col", shorter, _code("CP", 1)[1])


def test_a_sqlite_file_without_the_schema_reads_as_empty(tmp_path: Path):
    path = tmp_path / "other.sqlite3"
    sqlite3.connect(path).close()
    index = SqliteStructuralIndex(path)
    assert index.norm_keys("col") == () and index.summary("col", "CC") is None


def test_builder_segments_a_document_and_feeds_the_resolver(tmp_path: Path):
    index = SqliteStructuralIndex(tmp_path / "structural.sqlite3")
    builder = StructuralIndexBuilder(index, LEGAL_PE_NORM_CATALOG)
    assert builder.identify_norm("Código Civil (Decreto Legislativo 295) - edición oficial") == "CC"
    assert builder.identify_norm("Nueva Ley Procesal del Trabajo") == "NLPT"
    assert builder.identify_norm("Apuntes de clase") is None
    text = DECREE + LAW
    indexed = builder.index_norm("col", "L26662", text, document_id="doc-7")
    assert indexed is not None and indexed.summary.n_articles == 12 and indexed.summary.document_id == "doc-7"
    assert indexed.summary.name == LEGAL_PE_NORM_CATALOG.name("L26662")
    stored = index.article("col", "L26662", "4")
    assert stored is not None and stored.text.strip() == "Artículo 4.- Plazo\nEl plazo es de diez días hábiles."
    assert text[stored.char_start:stored.char_end] == stored.text
    lookup = _Lookup(index)  # type: ignore[arg-type]
    citation, = EXTRACTOR.extract("El plazo está en el artículo 4 de la Ley 26662.")
    resolution, article = resolve_citation(citation, LEGAL_PE_NORM_CATALOG, lookup)
    assert resolution.status is ResolutionStatus.RESOLVED and article == stored
    missing, = EXTRACTOR.extract("Véase el artículo 40 de la Ley de Competencia Notarial.")
    assert resolve_citation(missing, LEGAL_PE_NORM_CATALOG, lookup)[0].status is ResolutionStatus.NONEXISTENT
    # a worse segmentation does not replace a better one when asked to keep the better
    worse = "".join(f"Artículo {n}.- Regla {n}\nTexto {n}.\n\n" for n in (1, 2, 3, 4))
    assert builder.index_norm("col", "L26662", worse, keep_better=True) is None
    assert index.summary("col", "L26662") == indexed.summary
    assert builder.index_norm("col", "L26662", "sin encabezados") is None
    with pytest.raises(ValueError, match="catalogue"):
        builder.index_norm("col", "NOPE", text)


def test_build_script_indexes_text_files_into_the_sidecar(tmp_path: Path, capsys):
    script = Path(__file__).resolve().parents[2] / "scripts" / "build_structural_index.py"
    spec = importlib.util.spec_from_file_location("build_structural_index", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = tmp_path / "ley.txt"
    source.write_text(DECREE + LAW, encoding="utf-8")
    empty = tmp_path / "vacio.txt"
    empty.write_text("sin artículos", encoding="utf-8")
    index_path = tmp_path / "idx.sqlite3"
    status = module.main(["--collection-id", "col", "--index-path", str(index_path),
                          "--norm", f"L26662={source}::doc-9", "--norm", f"CC={empty}"])
    assert status == 1  # one text had no article heading
    output = capsys.readouterr()
    assert "L26662\tarticles=12\tmax=9\tcomplete=True" in output.out and "no article heading" in output.err
    index = SqliteStructuralIndex(index_path)
    assert index.norm_keys("col") == ("L26662",) and index.summary("col", "L26662").document_id == "doc-9"  # type: ignore[union-attr]
    assert module.main(["--list-norms"]) == 0 and "CC\tCódigo Civil (D. Leg. 295)" in capsys.readouterr().out
