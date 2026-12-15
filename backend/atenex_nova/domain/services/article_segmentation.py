"""Segment the text of a normative document into its articles.

Port of the structural index of experiment E4 (``docs/research/derecho/analisis-rag-2026-11-30/experimentos/e4/
01_index.py``), whose index fed the article evidence of E3. Same rules, without the harness' passage bookkeeping:

- Headings at the start of a line: «Artículo N.-», «Artículo N°.-», «ARTÍCULO N.», «Art. N.-», «Artículo N-A.-»,
  «Artículo 2°-A:» (quotes, a parenthesis or an asterisk may precede them, as in amended articles). Table-of-contents
  lines with leader dots are not headings. Roman numerals («Artículo IV.-») are the Título Preliminar (``TP-IV``).
- Headings of amending or enacting norms transcribed in the document are dropped («Artículo 875.- Se agrega…»,
  «Modifícase…», «Promúlgase…»).
- Segments: numbering restarts at «Artículo 1» when another norm begins inside the document (approving decree,
  regulation, earlier text). The first segment with at least 4 headings whose article 1 is neither an approving
  decree nor a regulation is the norm (unless the norm itself is a regulation).
- Inside the segment, the longest strictly increasing subsequence of (number, letter) is kept; a repeated number
  (current text plus earlier text) stays inside the article, which runs to the next accepted heading.
- Atypical tails are cut: a jump of more than 30 numbers followed by few headings, and the few headings after the
  final provisions when the numbering jumps (articles of other norms that the text amends or transcribes).
- Articles repealed in block («Artículos 1055 al 1090.- Derogados por …») are recorded with the repeal note.
- Completeness: at most 2 % of the base numbers 1..max missing, no gap longer than 10, final provisions (or the end
  of the segment) after the last article, and no table of contents announcing a higher article.

Pure domain code: no I/O, no model. The drafting vocabulary matched here is Spanish.
"""

from __future__ import annotations

import bisect
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

HEADING = re.compile(
    r"(?m)^[ \t“\"'«(\*]*(?:ART[ÍI]CULO|Art[íi]culo|Art\.)\s*(\d{1,4}|[IVXL]{1,6})\s*[°º]?\s*"
    r"(?:[-–]\s*([A-Z])\b)?\s*[°º]?\s*(\.\s*[-–—]|[-–—]|\.|:)(?![ \t]*\.{2,}|[ \t]*…)")  # noqa: RUF001 - en dash intended
APPROVAL = re.compile(r"(?i)apru[ée]b|aprobaci[óo]n|aprobar\b|el presente decreto supremo")
REGULATION = re.compile(r"(?i)objeto del reglamento|el presente reglamento")
TOC = re.compile(r"Art[íi]culos?\s*(\d{1,4})\s*(?:al|a|-)\s*(\d{1,4})")
END_OF_NORM = re.compile(
    r"(?m)^\s*(?:DISPOSICI[ÓO]N(?:ES)?\s*(?:COMPLEMENTARIA|FINAL|TRANSITORIA|DEROGATORIA)|Disposiciones\s*"
    r"(?:Complementarias|Finales|Transitorias))")
MODIFYING = re.compile(
    r"\s*[“\"]?\s*(?:Modif[íi]c(?:ase|anse|u[ée]se)|Incorp[óo]r(?:ase|anse|ese)|Der[óo]g(?:ase|anse|uese)|"
    r"Sustit[úu]y(?:ase|anse|ese)|Agr[ée]g(?:ase|uese)|Ampl[íi]ase|Se\s+(?:agrega|modifica|incorpora|deroga|sustituye))\b")
ENACTING = re.compile(r"Prom[úu]lg[ua]e?se|Apru[ée]base")
REPEALED_GROUP = re.compile(
    r"Art[íi]culos\s*(\d{1,4})\s*[°º]?\s*(?:al|a|y)\s*(\d{1,4})\s*[°º]?\s*[\.\-–:]*\s*(?:\(\*\)\s*)?"  # noqa: RUF001 - en dash intended
    r"(?:Art[íi]culos\s+)?\(?\s*Derogad", re.I)
SUFFIX_MENTION = re.compile(r"Art[íi]culo\s*(\d{1,4})\s*[°º]?\s*[-–]?\s*([A-Z])\b")  # noqa: RUF001 - en dash intended
MAX_LAST_ARTICLE_CHARS = 8000
TITULO_PRELIMINAR_PREFIX = "TP-"
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50}


@dataclass(frozen=True)
class ArticleSpan:
    """One article as offsets of the document text."""

    article: str
    start: int
    end: int
    versions: int = 1
    repealed_in_block: bool = False


@dataclass(frozen=True)
class NormSegmentation:
    articles: tuple[ArticleSpan, ...]
    max_article: int
    missing_base_numbers: tuple[int, ...]
    coverage: float
    longest_gap: int
    toc_max: int | None
    tail_ok: bool
    complete: bool
    segments: tuple[tuple[int, int, int], ...]  # (first number, highest number, headings) of each segment found
    segment_chosen: int
    tp_articles: tuple[str, ...]
    suffix_mentions: frozenset[str]

    def text_of(self, document_text: str, span: ArticleSpan) -> str:
        return document_text[span.start:span.end]


def roman_value(numeral: str) -> int:
    total = 0
    for current, following in zip(numeral, numeral[1:] + " ", strict=True):
        value = _ROMAN[current]
        total += -value if following != " " and _ROMAN.get(following, 0) > value else value
    return total


def longest_increasing(values: Sequence[Any]) -> list[int]:
    """Indices of the longest strictly increasing subsequence; of equal values the first occurrence is kept."""
    tails: list[Any] = []
    tail_indices: list[int] = []
    previous = [-1] * len(values)
    for i, value in enumerate(values):
        j = bisect.bisect_left(tails, value)
        if j < len(tails) and tails[j] == value:
            continue  # the same number again (note with the earlier text, table of contents): keep the first
        if j == len(tails):
            tails.append(value)
            tail_indices.append(i)
        else:
            tails[j] = value
            tail_indices[j] = i
        previous[i] = tail_indices[j - 1] if j else -1
    chain: list[int] = []
    i = tail_indices[-1] if tail_indices else -1
    while i >= 0:
        chain.append(i)
        i = previous[i]
    return chain[::-1]


def clean_article_text(text: str) -> str:
    """Article text as shown to a reader: form feeds become line breaks and whitespace runs are collapsed."""
    text = re.sub(r"[ \t]+", " ", text.replace("\x0c", "\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def segment_articles(text: str, *, is_regulation: bool = False,
                     segment_index: int | None = None) -> NormSegmentation | None:
    """Articles of the norm contained in ``text`` (``None`` when the text has no article heading).

    ``is_regulation`` says that the norm looked for is itself a regulation; ``segment_index`` forces the segment
    when the default choice is wrong for a document.
    """
    arabic: list[tuple[int, int, str | None]] = []
    romans: list[tuple[int, str]] = []
    for match in HEADING.finditer(text):
        number = match.group(1)
        if MODIFYING.match(text, match.end()) or ENACTING.search(text, match.end(), match.end() + 60):
            continue  # article of an amending norm or of the decree that enacts the code, not of the norm itself
        if number.isdigit():
            arabic.append((match.start(), int(number), match.group(2)))
        else:
            romans.append((match.start(), number))
    segments: list[list[tuple[int, int, str | None]]] = []
    current: list[tuple[int, int, str | None]] = []
    for heading in arabic:
        if current and heading[1] == 1 and not heading[2] and len(current) >= 2:  # «Artículo 1» of another norm
            segments.append(current)
            current = []
        current.append(heading)
    if current:
        segments.append(current)
    if not segments:
        return None
    if segment_index is not None and segment_index < len(segments):
        segment = segments[segment_index]
    else:  # the first norm of the document that is neither an approving decree nor a regulation
        candidates = [s for s in segments if len(s) >= 4 and not APPROVAL.search(text[s[0][0]:s[0][0] + 300])
                      and (is_regulation or not REGULATION.search(text[s[0][0]:s[0][0] + 300]))]
        segment = candidates[0] if candidates else max(segments, key=len)
    chosen = segments.index(segment)
    segment_end = segments[chosen + 1][0][0] if chosen + 1 < len(segments) else len(text)
    keep = [segment[i] for i in longest_increasing([(h[1], h[2] or "") for h in segment])]
    # atypical tail: a jump of more than 30 numbers followed by few headings are internal citations (e.g. articles
    # of the Penal Code amended by a law), not the norm itself
    for k in range(1, len(keep)):
        if keep[k][1] - keep[k - 1][1] > 30 and len(keep) - k < max(15, 0.1 * len(keep)):
            keep = keep[:k]
            break
    # after the final provisions only transcribed articles of other norms remain: cut when little follows
    if len(keep) > 10:
        end = END_OF_NORM.search(text, keep[len(keep) // 2][0])
        if end:
            k = next((i for i, h in enumerate(keep) if h[0] > end.start()), len(keep))
            if 0 < k < len(keep) and keep[k][1] - keep[k - 1][1] > 1 and len(keep) - k < max(15, 0.1 * len(keep)):
                keep = keep[:k]
    spans: dict[str, ArticleSpan] = {}
    order: list[str] = []
    for k, heading in enumerate(keep):
        key = f"{heading[1]}-{heading[2]}" if heading[2] else str(heading[1])
        following = keep[k + 1][0] if k + 1 < len(keep) else None
        if following is None:
            end = END_OF_NORM.search(text, heading[0] + 20, segment_end)
            following = min(end.start() if end else segment_end, segment_end, heading[0] + MAX_LAST_ARTICLE_CHARS)
        if order and order[-1] == key:  # current text plus earlier text of the same number
            spans[key] = ArticleSpan(key, spans[key].start, following, spans[key].versions + 1)
            continue
        spans[key] = ArticleSpan(key, heading[0], following)
        order.append(key)
    for match in REPEALED_GROUP.finditer(text, keep[0][0], segment_end):
        first, last = int(match.group(1)), int(match.group(2))
        if first <= last <= first + 200:
            for number in range(first, last + 1):
                spans.setdefault(str(number), ArticleSpan(str(number), match.start(),
                                                          min(match.end() + 200, segment_end),
                                                          repealed_in_block=True))
    # Título Preliminar: roman headings before the third accepted article (up to 40,000 characters before the first)
    body_start = next((h[0] for h in keep if h[1] >= 3), keep[0][0])
    preliminary = [r for r in romans if keep[0][0] - 40000 <= r[0] < body_start]
    tp_keys: list[str] = []
    if preliminary:
        chain = [preliminary[i] for i in longest_increasing([roman_value(r[1]) for r in preliminary])]
        for k, (start, numeral) in enumerate(chain):
            following = (chain[k + 1][0] if k + 1 < len(chain)
                         else min((h[0] for h in keep if h[0] > start), default=body_start))
            key = f"{TITULO_PRELIMINAR_PREFIX}{numeral}"
            if key not in spans:
                spans[key] = ArticleSpan(key, start, min(following, start + MAX_LAST_ARTICLE_CHARS))
            tp_keys.append(key)
    numbered = [span for key, span in spans.items() if not key.startswith(TITULO_PRELIMINAR_PREFIX)]
    bases = sorted({int(span.article.split("-")[0]) for span in numbered})
    max_article = bases[-1]
    missing = sorted(set(range(1, max_article + 1)) - set(bases))
    gaps: list[int] = []
    run = 0
    for i, number in enumerate(missing):
        run = run + 1 if i and number == missing[i - 1] + 1 else 1
        if i + 1 == len(missing) or missing[i + 1] != number + 1:
            gaps.append(run)
    toc = [int(b) for a, b in TOC.findall(text[:body_start]) if int(b) >= int(a)]
    toc_max = max(toc) if toc else None
    coverage = 1 - len(missing) / max_article
    final = max(numbered, key=lambda span: span.start)
    tail_ok = (bool(END_OF_NORM.search(text, final.start,
                                       min(len(text), final.start + MAX_LAST_ARTICLE_CHARS + 2000)))
               or final.end >= segment_end - 3000)
    complete = (coverage >= 0.98 and all(gap <= 10 for gap in gaps) and (toc_max is None or toc_max <= max_article)
                and tail_ok)
    return NormSegmentation(
        articles=tuple(spans.values()), max_article=max_article, missing_base_numbers=tuple(missing),
        coverage=round(coverage, 4), longest_gap=max(gaps, default=0), toc_max=toc_max, tail_ok=tail_ok,
        complete=complete, segments=tuple((s[0][1], max(h[1] for h in s), len(s)) for s in segments),
        segment_chosen=chosen, tp_articles=tuple(sorted(set(tp_keys), key=lambda key: roman_value(key[3:]))),
        suffix_mentions=frozenset(f"{int(base)}-{suffix}" for base, suffix in SUFFIX_MENTION.findall(text)))
