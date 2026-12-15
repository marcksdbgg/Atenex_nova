"""Deterministic extraction of (norm, article[, subdivision]) citations from free Spanish text.

Port of the extractor of experiment E4 (``docs/research/derecho/analisis-rag-2026-11-30/experimentos/e4/
02_extract.py``; audited by hand there: see its README). The citation grammar lives here; which norms exist, their
names, abbreviations and numbers are data of a ``NormCatalog`` supplied by the corpus profile.

Rules
- Text: from the last «Respuesta: X» line when there is one (a draft answer starts with it); loose source labels
  («+1», page numbers) are removed; «N.º» signs are blanked without moving offsets.
- Article: «artículo 927», «art. 446.1», «arts. 200 y 201», «artículos 38, 43 y 44», «art. 2.24.f», «artículo 2,
  inciso 24, literal e)», «artículo 108-B», «artículo IV del Título Preliminar», «artículos 1 a 4» (ranges of up to
  5 articles are expanded; longer ones are flagged), and the reverse form «CC 927», «CP 20.2».
- Norm, in order: (1) the one that follows the article («del Código Civil», «de la Ley N.º 26662», «CPP», «del
  mismo TUO»); (2) the last one named earlier in the same sentence, except those that only amend («modificado por el
  D. Leg. 1194»); (3) the nearest norm named earlier in the text (label, previous paragraph), marked as inferred.
  An unknown norm with a proper name stays as the catalogue's ``other_key`` and does not resolve.
- Supporting sentence: the line of the citation; a short label or a line ending in «:» takes the next line too; a
  line longer than 700 characters is cut to the sentence of the citation and the next one.

Pure domain code: no I/O, no model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from atenex_nova.domain.value_objects.norm_catalog import NormCatalog
from atenex_nova.domain.value_objects.structural_index import Attribution, NormCitation

# --- normalisation -----------------------------------------------------------------------------------------------
ANSWER_LINE = re.compile(r"(?m)^\s*(?:Claude respondió:\s*)?Respuesta\s*:\s*[A-E]\b")  # optional chat-transcript label
SOURCE_LABEL_LINE = re.compile(r"(?m)^\s*(?:\+\d+|\d{1,3}|ahora)\s*$")
NUMBER_SIGN = re.compile(r"\b(?:N\.\s?[º°o]|N[º°]|Nro\.|nro\.|No\.)(?=\s*\d)")

# --- citation grammar (Spanish) ----------------------------------------------------------------------------------
MODIFIER = re.compile(
    r"(?:modificad[oa]s?|aprobad[oa]s?|incorporad[oa]s?|sustituid[oa]s?|derogad[oa]s?|introducid[oa]s?|"
    r"reformad[oa]s?|añadid[oa]s?|agregad[oa]s?)\s+(?:por|mediante|con)\s+(?:el|la|los|las)?\s*"
    r"(?:art[íi]culo\s+[\w\.]+\s+de\s+(?:el|la)?\s*)?$", re.I)
ARTICLE_KEYWORD = re.compile(
    r"(?<![\w])(?:[Aa]rt[íi]culos?|ART[ÍI]CULOS?|[Aa]rts?\.|[Aa]rt(?=\s+\d)|"
    r"Norma(?=\s+[IVXL]+\s+del\s+T[íi]tulo\s+Preliminar))\s*")
NUMBER = re.compile(r"(\d{1,4})(?:\s*[°º])?(?:\s*[-–]\s*([A-Z])(?![\w]))?((?:\.\d{1,3})*(?:\.[a-z](?![\w]))?)")  # noqa: RUF001 - en dash intended
ROMAN = re.compile(r"([IVXL]{1,6})(?=\s+(?:del\s+)?(?:T[íi]tulo\s+Preliminar|T\.\s?P\.|TP)\b)")
TP_TAIL = re.compile(r"\s+(?:del\s+)?(?:T[íi]tulo\s+Preliminar|T\.\s?P\.|TP)\b")
SUBDIVISION = re.compile(
    r"\s*,?\s*(?:primer|segundo|tercer|cuarto|quinto|sexto|[úu]ltimo|pen[úu]ltimo)\s+p[áa]rrafo(?:\s*\))?"
    r"|\s*,?\s*(?:\(?\s*)?(?:incisos?|inc\.|numeral(?:es)?|num\.|literal(?:es)?|lit\.|apartado|p[áa]rrafo|ordinal)"
    r"\s*(?:[\dIVXL]+(?:\.\d+)*[°º]?|[a-zñ](?:\.\d+)*\)?|primero|segundo|tercero|final|último)\)?(?:\s*\))?"
    r"(?:\s*(?:,|\by\b|\be\b|\bo\b)\s*(?:[a-zñ]\)|\d{1,2}(?:\.\d+)*\)?(?=\s*(?:,|\by\b|del|de\s+la|\)|:))))*")
SEPARATOR = re.compile(
    r"\s*(?:,\s*(?:y|e|o)?|;|\by\b|\be\b|\bo\b|\bu\b|así como)\s*(?:(?:el|los|del|al|en\s+el)\s+)?"
    r"(?:(?:art[íi]culos?|arts?\.)\s*)?(?=\d)")
RANGE = re.compile(r"\s*(?:al|a|hasta(?:\s+el)?|–|-)\s*(?=\d)")  # noqa: RUF001 - en dash intended
FOLLOWING_ONES = re.compile(r"\s*(?:y\s+(?:siguientes|ss\.?)|ss\.|et\s+seq\.?)")
FOLLOW_PREFIX = re.compile(
    r"\s*,?\s*(?:(?:del|de\s+la|de\s+los|de\s+las|de|en\s+el|en\s+la|en|según\s+el)\s+)?"
    r"(?:(?:actual|vigente|citad[oa]|referid[oa]|nuevo)\s+)?"
    r"(?:(?:TUO|T\.U\.O\.|Texto\s+[ÚU]nico\s+Ordenado)\s+(?:de\s+la|del|de)\s+)?")
SAME_NORM = re.compile(
    r"\s*,?\s*(?:del|de\s+la|de\s+este|de\s+esta|de\s+dicho|de\s+dicha|de\s+ese|de\s+esa|de\s+su|en\s+el|en\s+la)?\s*"
    r"(?:mism[oa]\s+(?i:código|cuerpo(?:\s+legal|\s+normativo)?|TUO|ley|decreto(?:\s+legislativo)?|norma|texto|"
    r"reglamento|constitución)"
    r"|código|ley|norma|decreto(?:\s+legislativo)?|reglamento|TUO|cuerpo\s+(?:legal|normativo)|texto\s+(?:único|legal))\b"
    r"(?!\s+(?:de\s+la|del|de|sobre)\s+[A-ZÁÉÍÓÚ\d])(?!\s+[A-ZÁÉÍÓÚ\d])")
GENERIC_WORDS = frozenset({"Ley", "Código", "Reglamento", "Convención", "Convenio", "Constitución", "Decreto", "Texto",
                           "Estatuto", "Pacto", "Declaración", "TUO", "Norma"})
UNKNOWN_PROPER = re.compile(
    r"\s*,?\s*(?:del|de\s+la|de\s+los|de\s+las)\s+((?:[A-ZÁÉÍÓÚ][\wáéíóúñ\.]*\s*(?:de\s+(?:la\s+|los\s+|las\s+)?|del\s+|y\s+)?){1,7})")
PARENTHESIS = re.compile(r"\s*,?\s*\(\s*")
SENTENCE_START = re.compile(r"[\.\?!]\s+(?=[A-ZÁÉÍÓÚ¿«“])")
SENTENCE_END = re.compile(r"[\.\?!](?=\s+[A-ZÁÉÍÓÚ¿«“]|\s*$)")
ENUMERATION_GAP = re.compile(r"\s*(?:,|y|e)\s*(?:(?:el|la|los|las|por\s+(?:el|la))\s+)?")
OPENING_PARENTHESIS = re.compile(r"\s*\(\s*")
YEAR_LIKE = range(1900, 2031)
EXPANDED_RANGE_MAX = 4  # «artículos 1 al 5» -> five citations; a longer range keeps its first article, flagged
LONG_LINE_CHARS = 700


@dataclass(frozen=True)
class NormMention:
    start: int
    end: int
    key: str
    raw: str
    modifier: bool = False  # «modificado por el D. Leg. 1194»: names a norm that amends, not the one cited


def prepare(text: str) -> str:
    """Text scanned for citations (see the module rules); ``NUMBER_SIGN`` is blanked in place, offsets are kept."""
    starts = [m.start() for m in ANSWER_LINE.finditer(text)]
    prepared = text[starts[-1]:] if starts else text
    prepared = SOURCE_LABEL_LINE.sub("", prepared)
    return NUMBER_SIGN.sub(lambda m: " " * len(m.group(0)), prepared)


def _follow_prefix_end(text: str, position: int) -> int:
    match = FOLLOW_PREFIX.match(text, position)  # every part is optional: it always matches, possibly empty
    return match.end() if match else position


def _sentence_bounds(text: str, position: int) -> tuple[int, int]:
    start = max(text.rfind("\n", 0, position),
                max((m.end() for m in SENTENCE_START.finditer(text[:position])), default=0) - 1)
    line_end = text.find("\n", position)
    end = SENTENCE_END.search(text, position)
    return start + 1, min(line_end if line_end >= 0 else len(text), end.end() if end else len(text))


def _claim_text(text: str, position: int) -> str:
    line_start = text.rfind("\n", 0, position) + 1
    line_end = text.find("\n", position)
    line_end = len(text) if line_end < 0 else line_end
    line = text[line_start:line_end].strip()
    if len(line) < 90 or line.endswith(":"):
        rest = text[line_end:].lstrip("\n")
        newline = rest.find("\n")
        line = (line + " " + (rest[:newline] if newline >= 0 else rest).strip()).strip()
    if len(line) > LONG_LINE_CHARS:
        start, end = _sentence_bounds(text, position)
        following = SENTENCE_END.search(text, end + 1)
        line = text[start:following.end() if following and following.end() - start < 900 else end].strip()
    return re.sub(r"\s+", " ", line)


class NormCitationExtractor:
    """Citation extractor bound to one catalogue (patterns are compiled once)."""

    def __init__(self, catalog: NormCatalog) -> None:
        self.catalog = catalog
        self._names = [(key, re.compile(pattern)) for key, pattern in catalog.name_aliases]
        self._numbers = [(p.kind, re.compile(p.pattern), p.strip_separators) for p in catalog.number_patterns]
        self._other = re.compile(catalog.other_pattern) if catalog.other_pattern else None
        self._other_classes = [(key, re.compile(test)) for key, test in catalog.other_classes]
        self._overrides = [(o.key, re.compile(o.lookahead), o.replacement, o.window) for o in catalog.alias_overrides]
        abbreviations = sorted((re.escape(a) for a in catalog.abbreviations), key=len, reverse=True)
        self._abbreviation = (re.compile(r"(?<![\w.])(" + "|".join(abbreviations) + r")(?![\w])")
                              if abbreviations else None)
        reverse = "|".join(re.escape(a) for a in catalog.reverse_abbreviations)
        self._reverse = re.compile(
            r"(?<![\w.])(" + reverse + r")\s+(?:art\.\s*)?(\d{1,4})((?:\.\d{1,3})*(?:\.[a-z](?![\w]))?)(?![\w/])"
        ) if reverse else None
        self._non_norm_noun = re.compile(catalog.non_norm_nouns) if catalog.non_norm_nouns else None

    # --- norm mentions -------------------------------------------------------------------------------------------

    def norm_mentions(self, text: str) -> list[NormMention]:
        catalog = self.catalog
        found: list[tuple[int, int, str, str]] = []
        for key, pattern in self._names:
            for match in pattern.finditer(text):
                resolved = key
                for override_key, lookahead, replacement, window in self._overrides:
                    if override_key == key and lookahead.search(text[match.end():match.end() + window]):
                        resolved = replacement
                found.append((match.start(), match.end(), resolved, match.group(0)))
        for kind, pattern, strip_separators in self._numbers:
            for match in pattern.finditer(text):
                number = re.sub(r"[\.\s]", "", match.group(1)) if strip_separators else match.group(1)
                found.append((match.start(), match.end(), catalog.numbered.get((kind, number), f"{kind}-{number}"),
                              match.group(0)))
        if self._other is not None:
            for match in self._other.finditer(text):
                raw = match.group(0)
                key = next((k for k, test in self._other_classes if test.search(raw)), catalog.other_key)
                found.append((match.start(), match.end(), key, raw))
        if self._abbreviation is not None:
            for match in self._abbreviation.finditer(text):
                found.append((match.start(), match.end(), catalog.abbreviations[match.group(1)], match.group(1)))
        # overlaps: the earliest start wins; at the same start a catalogued norm beats a generic one, then the longest
        found.sort(key=lambda item: (item[0], item[2] in catalog.generic_keys, -(item[1] - item[0])))
        kept: list[tuple[int, int, str, str]] = []
        last_end = -1
        for item in found:
            if item[0] >= last_end:
                kept.append(item)
                last_end = item[1]
        mentions: list[NormMention] = []
        for start, end, key, raw in kept:
            modifier = bool(MODIFIER.search(text[max(0, start - 70):start]))
            if mentions:
                previous, gap = mentions[-1], text[mentions[-1].end:start]
                if previous.modifier and ENUMERATION_GAP.fullmatch(gap):
                    modifier = True  # «modificado por la Ley 30111 y el D. Leg. 1243»
                if (OPENING_PARENTHESIS.fullmatch(gap) and not catalog.is_generic(previous.key)
                        and catalog.is_generic(key)):
                    key = previous.key  # «Reglamento de Inscripciones … (Res. 097-2013-SUNARP-SN)»: an alias
            mentions.append(NormMention(start, end, key, raw, modifier))
        return mentions

    # --- article specifications ----------------------------------------------------------------------------------

    @staticmethod
    def _parse_articles(text: str, position: int) -> tuple[list[dict[str, Any]], int]:
        """The list of articles written from ``position``: (items, end offset)."""
        items: list[dict[str, Any]] = []
        while True:
            roman = ROMAN.match(text, position)
            if roman:
                tail = TP_TAIL.match(text, roman.end())
                items.append({"article": f"TP-{roman.group(1)}", "sub": "", "inciso": ""})
                position = tail.end() if tail else roman.end()
            else:
                number = NUMBER.match(text, position)
                if not number:
                    break
                value = int(number.group(1))
                article = f"{value}-{number.group(2)}" if number.group(2) else str(value)
                item: dict[str, Any] = {"article": article, "sub": number.group(3) or "", "inciso": ""}
                position = number.end()
                span = RANGE.match(text, position)
                if span:
                    last = NUMBER.match(text, span.end())
                    if last and not number.group(2) and int(last.group(1)) > value:
                        item["range_end"] = int(last.group(1))
                        position = last.end()
                items.append(item)
            subdivisions: list[str] = []
            while True:
                subdivision = SUBDIVISION.match(text, position)
                if not subdivision or not subdivision.group(0).strip():
                    break
                subdivisions.append(subdivision.group(0).strip(" ,"))
                position = subdivision.end()
            if subdivisions:
                items[-1]["inciso"] = " ".join(subdivisions)
            following = FOLLOWING_ONES.match(text, position)
            if following:
                position = following.end()
            separator = SEPARATOR.match(text, position)
            if separator:
                position = separator.end()
                continue
            break
        return items, position

    def _attach_norm(self, text: str, start: int, end: int,
                     mentions: list[NormMention]) -> tuple[str, Attribution, str]:
        catalog = self.catalog
        following = [m for m in mentions if m.start >= end and not m.modifier]
        prefix_end = _follow_prefix_end(text, end)
        if following and following[0].start <= prefix_end + 1 and following[0].end > prefix_end:
            return following[0].key, Attribution.FOLLOWING, following[0].raw
        parenthesis = PARENTHESIS.match(text, end)
        if parenthesis:
            if following and following[0].start == parenthesis.end():  # «art. 446 (CPP)»
                return following[0].key, Attribution.FOLLOWING, following[0].raw
            close = text.find(")", parenthesis.end())
            if 0 <= close - parenthesis.end() <= 80:
                prefix_end = _follow_prefix_end(text, close + 1)
                if following and following[0].start <= prefix_end + 1 and following[0].end > prefix_end:
                    return following[0].key, Attribution.FOLLOWING, following[0].raw
        previous = [m for m in mentions if m.start < start and not m.modifier and m.key not in catalog.non_norm_keys]
        same = SAME_NORM.match(text, end)
        proper = UNKNOWN_PROPER.match(text, end)
        words = proper.group(1).split() if proper else []
        if proper and len(words) == 1 and words[0].strip(".") in GENERIC_WORDS:
            same = proper  # «del Código», «de la Ley» capitalised: refers to the norm of the context
        if same and same.group(0).strip():
            return (previous[-1].key if previous else catalog.unknown_key), Attribution.SAME, same.group(0).strip()
        if proper and not (self._non_norm_noun and self._non_norm_noun.match(proper.group(1))):
            return catalog.other_key, Attribution.FOLLOWING, proper.group(1).strip()
        sentence_start, _ = _sentence_bounds(text, start)
        if previous and previous[-1].start >= sentence_start:
            return previous[-1].key, Attribution.PREVIOUS, previous[-1].raw
        if previous:  # the nearest norm before the citation, anywhere in the text (label, previous paragraph)
            return previous[-1].key, Attribution.INFERRED, previous[-1].raw
        return catalog.unknown_key, Attribution.NONE, ""

    # --- extraction ----------------------------------------------------------------------------------------------

    def extract(self, text: str) -> list[NormCitation]:
        """Every (norm, article) mention of ``text``, in order of appearance."""
        prepared = prepare(text)
        mentions = self.norm_mentions(prepared)
        events: list[tuple[int, str, re.Match[str]]] = [(m.start(), "article", m)
                                                        for m in ARTICLE_KEYWORD.finditer(prepared)]
        if self._reverse is not None:
            events += [(m.start(), "reverse", m) for m in self._reverse.finditer(prepared)]
        events.sort(key=lambda event: event[0])
        citations: list[NormCitation] = []
        spans: list[tuple[int, int]] = []
        for position, kind, match in events:
            if any(start <= position < end for start, end in spans):
                continue
            if kind == "article":
                items, end = self._parse_articles(prepared, match.end())
                if not items:
                    continue
                norm, attribution, norm_raw = self._attach_norm(prepared, match.start(), end, mentions)
                spans.append((match.start(), end))
                raw = prepared[match.start():end].strip()
            else:
                abbreviation, number = match.group(1), int(match.group(2))
                listed = self.catalog.reverse_year_like.get(abbreviation)
                if (number in listed) if listed is not None else (number in YEAR_LIKE):
                    continue  # «CC 1984» is the code of 1984, «CP 1991» a year: not an article
                norm = self.catalog.abbreviations.get(abbreviation, abbreviation)
                attribution, norm_raw = Attribution.ABBREVIATION, abbreviation
                items = [{"article": str(number), "sub": match.group(3) or "", "inciso": ""}]
                spans.append((match.start(), match.end()))
                raw = match.group(0)
            claim = _claim_text(prepared, position)
            for item in items:
                articles = [item["article"]]
                range_end = item.get("range_end")
                if range_end:
                    first = int(item["article"])
                    if range_end - first <= EXPANDED_RANGE_MAX:
                        articles = [str(n) for n in range(first, range_end + 1)]
                for article in articles:
                    citations.append(NormCitation(
                        norm=norm, article=article, attribution=attribution, sub=item["sub"], inciso=item["inciso"],
                        long_range=bool(range_end) and len(articles) == 1, norm_raw=norm_raw,
                        raw=re.sub(r"\s+", " ", raw), offset=position, claim=claim))
        return citations
