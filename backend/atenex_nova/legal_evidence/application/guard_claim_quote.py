"""Deterministic numeric and polarity guard between a claim and its quotation.

Scope, on purpose narrow: literal numbers (digits, a closed table of Spanish
cardinal words, Roman numerals after an article keyword) and a fixed list of
polarity markers. It flags; it never approves, repairs or scores. Paraphrase,
antonyms, changed units, changed subjects and every other semantic difference are
out of reach and stay with the review. Text is compared after the resolver's own
normalisation only (whitespace runs become one space), so regrouped digits such
as ``1 2`` against ``12`` are different numbers here.
"""

import re

from atenex_nova.domain.services.quote_anchor import resolve_quote
from atenex_nova.legal_evidence.domain.claim_guard import (
    CitationGuardCheck,
    ClaimQuoteGuardResult,
    ClaimQuoteWarning,
    NumberCategory,
    PolarityFamily,
    QuoteAnchorState,
    ResponseGuardReport,
)
from atenex_nova.legal_evidence.domain.models import LegalEvidenceBundle
from atenex_nova.legal_evidence.domain.response import ResponseDraft

_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")
_WORD = re.compile(r"[^\W\d_]+")
_ROMAN = re.compile(r"(?i:art[íi]culos?|arts?\.)\s+((?=[IVXLCDM])M{0,3}(?:CM|CD|D?C{0,3})"
                    r"(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3}))(?![^\W_])")
_ARTICLE_BEFORE = re.compile(
    r"(?:art[íi]culos?|arts?\.|incisos?|numeral(?:es)?|literal(?:es)?|ley|decreto(?:\s+\w+)?|"
    r"n[°º]|n[úu]mero|p[áa]rrafos?|apartados?)\s*(?:n[°º.]\s*)?$", re.IGNORECASE)
_AMOUNT_BEFORE = re.compile(r"(?:s/\.?|us\$|\$|€)\s*$", re.IGNORECASE)
_AMOUNT_AFTER = re.compile(r"^\s*(?:soles|nuevos\s+soles|d[óo]lares|uit|urp|%|por\s+ciento)", re.IGNORECASE)
_DEADLINE_AFTER = re.compile(
    r"^\s*(?:\(\w+\)\s*)?(?:d[íi]as?|horas?|mes(?:es)?|años?|semanas?|minutos?)(?![^\W_])", re.IGNORECASE)

_ONES = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
         "siete": 7, "ocho": 8, "nueve": 9}
_TEENS = {"diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
          "dieciséis": 16, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19,
          "veinte": 20, "veintiuno": 21, "veintiún": 21, "veintiun": 21, "veintiuna": 21,
          "veintidós": 22, "veintidos": 22, "veintitrés": 23, "veintitres": 23,
          "veinticuatro": 24, "veinticinco": 25, "veintiséis": 26, "veintiseis": 26,
          "veintisiete": 27, "veintiocho": 28, "veintinueve": 29}
_TENS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70,
         "ochenta": 80, "noventa": 90}
_HUNDREDS = {"cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200, "trescientos": 300,
             "trescientas": 300, "cuatrocientos": 400, "cuatrocientas": 400, "quinientos": 500,
             "quinientas": 500, "seiscientos": 600, "seiscientas": 600, "setecientos": 700,
             "setecientas": 700, "ochocientos": 800, "ochocientas": 800, "novecientos": 900,
             "novecientas": 900}
# "un/uno/una" are articles far more often than numbers: counted only inside a compound.
_STARTERS = ({key for key in _ONES if key not in {"un", "uno", "una"}} | _TEENS.keys()
             | _TENS.keys() | _HUNDREDS.keys() | {"mil"})

_POLARITY: tuple[tuple[PolarityFamily, re.Pattern[str]], ...] = (
    # "No 957" / "No. 957" abbreviates "número" and is not a negation.
    ("negation", re.compile(r"(?<![^\W_])(?:no(?!\.?\s*\d)|nunca|jam[áa]s|tampoco)(?![^\W_])", re.IGNORECASE)),
    ("exception", re.compile(r"(?<![^\W_])(?:salvo|excepto|a\s+menos\s+que)(?![^\W_])", re.IGNORECASE)),
    ("restriction", re.compile(r"(?<![^\W_])(?:s[oó]lo|solamente|[úu]nicamente)\s+si(?![^\W_])", re.IGNORECASE)),
)


def _collapse(text: str) -> str:
    """The resolver's whitespace equivalence: runs become one space, nothing is removed."""
    return " ".join(text.split())


def _category(text: str, start: int, end: int) -> NumberCategory:
    before, after = text[max(0, start - 24):start], text[end:end + 24]
    if _AMOUNT_BEFORE.search(before) or _AMOUNT_AFTER.search(after):
        return "amount"
    if _ARTICLE_BEFORE.search(before):
        return "article"
    if _DEADLINE_AFTER.search(after):
        return "deadline"
    return "number"


def _word_numbers(text: str) -> list[tuple[int, int, int]]:
    """(value, start, end) for Spanish cardinals below one million written in words."""
    words = [(match.group().lower(), match.start(), match.end()) for match in _WORD.finditer(text)]
    found: list[tuple[int, int, int]] = []
    index = 0
    while index < len(words):
        if words[index][0] not in _STARTERS:
            index += 1
            continue
        total = current = 0
        cursor = index
        while cursor < len(words):
            word = words[cursor][0]
            if word in _HUNDREDS and current == 0:
                current, cursor = _HUNDREDS[word], cursor + 1
            elif word in _TENS and current % 100 == 0:
                current, cursor = current + _TENS[word], cursor + 1
                if cursor + 1 < len(words) and words[cursor][0] == "y" and words[cursor + 1][0] in _ONES:
                    current, cursor = current + _ONES[words[cursor + 1][0]], cursor + 2
            elif word in _TEENS and current % 100 == 0:
                current, cursor = current + _TEENS[word], cursor + 1
            elif word in _ONES and current % 100 == 0 and (cursor > index or word in _STARTERS):
                current, cursor = current + _ONES[word], cursor + 1
            elif word == "mil" and total == 0:
                total, current, cursor = (current or 1) * 1000, 0, cursor + 1
            else:
                break
        if cursor == index:
            index += 1
            continue
        found.append((total + current, words[index][1], words[cursor - 1][2]))
        index = cursor
    return found


def _numbers(text: str) -> list[tuple[str, NumberCategory, frozenset[str]]]:
    """(literal, category, equivalent keys). Digits keep their punctuation verbatim."""
    rows: list[tuple[int, str, NumberCategory, frozenset[str]]] = []
    for match in _DIGITS.finditer(text):
        literal = match.group()
        rows.append((match.start(), literal, _category(text, match.start(), match.end()),
                     frozenset({literal})))
    for value, start, end in _word_numbers(text):
        rows.append((start, text[start:end], _category(text, start, end), frozenset({str(value)})))
    for match in _ROMAN.finditer(text):
        if match.group(1):
            rows.append((match.start(1), match.group(1), "article", frozenset({"roman:" + match.group(1).upper()})))
    return [(literal, category, keys) for _, literal, category, keys in sorted(rows, key=lambda row: row[0])]


def _keys(text: str) -> set[str]:
    keys = {key for _, _, group in _numbers(text) for key in group}
    # A Roman article number may be quoted without its keyword ("VII. Vigencia ...").
    keys |= {"roman:" + token for token in re.findall(r"(?<![^\W_])[IVXLCDM]+(?![^\W_])", text)}
    return keys


def _present(literal: str, category: NumberCategory, keys: frozenset[str], available: set[str]) -> bool:
    if keys & available:
        return True
    # "artículo 37.1" may be quoted as "Artículo 37 ... 1." Only article references decompose.
    parts = literal.split(".")
    return category == "article" and len(parts) > 1 and all(part in available for part in parts)


def _all_whitespace_region(passage: str, quote: str) -> str | None:
    """Passage text matching the quote once ALL whitespace is ignored (the review policy)."""
    kept = [(index, char) for index, char in enumerate(passage) if not char.isspace()]
    needle = "".join(quote.split())
    position = "".join(char for _, char in kept).find(needle) if needle else -1
    if position < 0:
        return None
    return passage[kept[position][0]:kept[position + len(needle) - 1][0] + 1]


def _polarity(text: str) -> dict[PolarityFamily, list[str]]:
    return {family: sorted({" ".join(match.group().lower().split()) for match in pattern.finditer(text)})
            for family, pattern in _POLARITY}


def guard_claim_against_quote(claim_text: str, quote: str, passage_text: str | None) -> ClaimQuoteGuardResult:
    """Flag surface mismatches between one claim and one quotation of one passage.

    ``passage_text`` is the exact supplied passage, or None when the cited passage
    is not part of the supplied evidence. The result is a list of typed warnings
    for a reviewer or for abstention logic. It is not a correctness judgement and
    an empty list is not support for the claim.
    """
    warnings: list[ClaimQuoteWarning] = []
    claim, cited = _collapse(claim_text), _collapse(quote)
    anchor: QuoteAnchorState
    if passage_text is None:
        anchor = "passage_unavailable"
        warnings.append(ClaimQuoteWarning("passage_unavailable", detail="cited passage is not in the supplied evidence"))
    elif resolve_quote(passage_text, quote, allow_whitespace=True):
        anchor = "exact" if resolve_quote(passage_text, quote) else "whitespace_only"
    else:
        region = _all_whitespace_region(passage_text, quote)
        if region is None:
            anchor = "absent"
            warnings.append(ClaimQuoteWarning("quote_not_anchored", detail="quote is not literal text of the passage"))
        else:
            anchor = "all_whitespace_only"
            quoted, original = re.findall(r"\d+", cited), re.findall(r"\d+", region)
            if quoted != original:
                warnings.append(ClaimQuoteWarning(
                    "quote_digit_regrouping", " ".join(quoted), "number", True,
                    f"quote digit groups {quoted} differ from the passage's {original}"))
    quote_keys = _keys(cited)
    passage_keys = None if passage_text is None else _keys(_collapse(passage_text))
    seen: set[str] = set()
    for literal, category, keys in _numbers(claim):
        if literal in seen or _present(literal, category, keys, quote_keys):
            continue
        seen.add(literal)
        in_passage = None if passage_keys is None else _present(literal, category, keys, passage_keys)
        warnings.append(ClaimQuoteWarning(
            "claim_number_absent_from_quote", literal, category, in_passage,
            "claim states a number that the quote does not contain"))
    claimed, quoted_markers = _polarity(claim), _polarity(cited)
    for family, _ in _POLARITY:
        if bool(claimed[family]) == bool(quoted_markers[family]):
            continue
        only_claim = bool(claimed[family])
        warnings.append(ClaimQuoteWarning(
            "polarity_marker_only_in_claim" if only_claim else "polarity_marker_only_in_quote",
            family, family, None,
            "markers: " + ", ".join(claimed[family] if only_claim else quoted_markers[family])))
    return ClaimQuoteGuardResult(tuple(warnings), anchor)


def guard_response(draft: ResponseDraft, bundle: LegalEvidenceBundle) -> ResponseGuardReport:
    """Run the guard over every listed claim and citation of a draft bound to its bundle.

    Answer prose outside the listed claims is not inspected. A claim without any
    citation is reported, since nothing was offered to compare it with.
    """
    if draft.query_id != bundle.query_id or draft.bundle_hash != bundle.content_hash:
        raise ValueError("Draft belongs to another query or evidence bundle")
    passages = {passage.id: passage for passage in bundle.passages}
    checks: list[CitationGuardCheck] = []
    for claim in draft.claims:
        if not claim.citations:
            checks.append(CitationGuardCheck(claim.id, None, None, ClaimQuoteGuardResult(
                (ClaimQuoteWarning("claim_without_citation", detail="no quotation was offered for this claim"),),
                "not_checked")))
        for index, citation in enumerate(claim.citations):
            passage = passages.get(citation.passage_id)
            checks.append(CitationGuardCheck(claim.id, index, citation.passage_id, guard_claim_against_quote(
                claim.text, citation.quote, None if passage is None else passage.text)))
    return ResponseGuardReport(draft.query_id, bundle.content_hash, draft.content_hash, tuple(checks))
