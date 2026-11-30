"""Sentence-id citation contract for evidence-grounded answers over any corpus.

Validated on the Peruvian legal corpus (``experiments/answer-v2``: supported-correct answers 16.7% -> 33.3% on the same
evidence, development data) and corpus-independent by construction: each supplied passage is split into numbered
sentences; the model cites sentence ids and the system copies the literal quote from the passage, so the model never
types a quote and every quote is verifiable against the source. Two contracts:

- ``v1``: the model cites passage ids and types a short literal quote (pilot behaviour);
- ``v2``: the model cites ``pN.sM`` sentence ids; quotes are rebuilt here.

The output keeps the shape ``{answer, claims[{text, citations[{passage_id, quote}]}], insufficiency}`` so citation
verification applies unchanged. Nothing is repaired: unknown ids become unanchorable citations that verification
rejects. The instruction text is supplied by a corpus profile (see ``application.evidence_answer``).
The splitter's abbreviation list targets Spanish (legal and general); other languages need their own list.

Pure domain code: no I/O, no model, no locale.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import pairwise
from typing import Any


class AnswerContract(StrEnum):
    V1 = "v1"
    V2 = "v2"


# --- sentence splitter (frozen rules of experiments/answer-v2/code/sentence_splitter.py) -------------------------

SENTENCE_MIN_CHARS = 25
_TERMINATORS = re.compile(r"[.?!;]+")
_CANDIDATE = re.compile(r"[.?!;]+[\"”»’')\]]*\s+")  # noqa: RUF001 - closing quotes are intended
_ABBREVIATION_WORDS = (
    """art arts artículo inc incs num núm nro no n nº n° dr dra sr sra srta lic ing abog ley d.s d.l d.leg d.u r.m r.s r.d
pág págs p pp cf cfr ej vs ss lit ap cap tít exp res s.a s.a.c s.a.a s.r.l e.i.r.l ee.uu a.m p.m tel fig vol ed op cit ob""")
_ABBREVIATIONS = frozenset(_ABBREVIATION_WORDS.split())
_ENUMERATOR = re.compile(r"^(?:\d+(?:\.\d+)*|[a-zñ]|[ivxlcdm]{1,4})$")


def _rejected(text: str, match: re.Match[str]) -> bool:
    terminators = _TERMINATORS.match(match.group())
    if terminators is None or set(terminators.group()) != {"."}:
        return False
    if match.end() < len(text) and text[match.end()].islower():
        return True
    start = match.start()
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    word = text[start:match.start()].lower().strip("(\"“«[¿¡")
    return bool(_ENUMERATOR.match(word)) or word in _ABBREVIATIONS


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """Consecutive (start, end) offsets that partition ``text`` exactly (whitespace stays with its sentence).

    A boundary follows a terminator run ``[.?!;]+`` (plus closing quotes/brackets) and its whitespace; a '.' after an
    enumerator, a one-letter word, a short roman numeral or a listed legal abbreviation, or before a lowercase letter,
    is not a boundary; segments with fewer than 25 non-space characters merge into the next (the last into the
    previous one).
    """
    if not isinstance(text, str):
        raise TypeError("passage text must be a string")
    cuts = [m.end() for m in _CANDIDATE.finditer(text) if m.end() < len(text) and not _rejected(text, m)]
    bounds = [0, *cuts, len(text)] if text else [0, 0]
    segments = [(a, b) for a, b in pairwise(bounds) if b > a]
    merged: list[tuple[int, int]] = []
    carry: int | None = None
    for a, b in segments:
        if carry is not None:
            a, carry = carry, None
        if sum(not ch.isspace() for ch in text[a:b]) < SENTENCE_MIN_CHARS:
            carry = a
            continue
        merged.append((a, b))
    if carry is not None:
        if merged:
            merged[-1] = (merged[-1][0], len(text))
        else:
            merged.append((carry, len(text)))
    if "".join(text[a:b] for a, b in merged) != text:
        raise AssertionError("sentence splitter does not partition the text")
    return merged


# --- prompts -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class EvidencePassage:
    """What the answer prompt shows of one packed passage of any corpus."""

    id: str
    text: str
    source_sha256: str
    page_start: int | None
    page_end: int | None


@dataclass(frozen=True)
class IndexedPassage:
    alias: str
    passage: EvidencePassage
    spans: tuple[tuple[int, int], ...] = field(default_factory=tuple)


def _header(label: str, passage: EvidencePassage) -> str:
    return f"[{label}] fuente={passage.source_sha256} páginas={passage.page_start}-{passage.page_end}"


def index_passages(passages: Sequence[EvidencePassage]) -> list[IndexedPassage]:
    return [IndexedPassage(f"p{number}", p, tuple(sentence_spans(p.text))) for number, p in enumerate(passages, 1)]


def render_v1(passages: Sequence[EvidencePassage]) -> str:
    return "\n\n".join(_header(p.id, p) + "\n" + p.text for p in passages)


def render_v2(index: Sequence[IndexedPassage]) -> str:
    """Alias header, then one numbered sentence per line (outer whitespace of each sentence stripped for display)."""
    blocks = []
    for p in index:
        lines = [_header(p.alias, p.passage)]
        lines += [f"[{p.alias}.s{n}] {p.passage.text[a:b].strip()}" for n, (a, b) in enumerate(p.spans, 1)]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


HISTORY_HEADER = "CONVERSACIÓN PREVIA (contexto para interpretar la pregunta; no es evidencia ni se cita):"
_HISTORY_LABELS = {"user": "Usuario", "assistant": "Asistente"}


def render_history(history: Sequence[tuple[str, str]] | None) -> str:
    """Earlier chat turns as a prompt block (empty string when there are none)."""
    turns = [(role, content.strip()) for role, content in history or () if content and content.strip()]
    if not turns:
        return ""
    lines = [f"{_HISTORY_LABELS.get(role, role)}: {content}" for role, content in turns]
    return "\n\n" + HISTORY_HEADER + "\n" + "\n".join(lines)


def build_prompt(contract: AnswerContract, question: str, passages: Sequence[EvidencePassage], *,
                 instruction: str, history: Sequence[tuple[str, str]] | None = None) -> tuple[str, list[IndexedPassage]]:
    """Prompt text and the passage index needed to rebuild citations (empty for v1).

    ``instruction`` is the corpus profile's text for ``contract``; it must describe the matching citation format.
    ``history`` ((role, content) turns, oldest first) is shown between the instruction and the question so a follow-up
    can be interpreted; without it (``None`` or no turns) the prompt is byte-identical to the original contract.
    """
    head = instruction + render_history(history) + "\n\nPREGUNTA:\n" + question + "\n\nPASAJES:\n"
    if contract is AnswerContract.V1:
        return head + render_v1(passages), []
    index = index_passages(passages)
    return head + render_v2(index), index


# --- citations ---------------------------------------------------------------------------------------------------

_SENTENCE_ID = re.compile(r"^p(\d+)\.s(\d+)$")
MISSING_SENTENCE = "[identificador de oración inexistente: {}]"
NO_SENTENCE_IDS = "[cita sin identificadores de oración]"


def build_citations(citation: Mapping[str, Any],
                    index: Sequence[IndexedPassage]) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """One ``{passage_id, sentence_ids}`` citation -> v1-shape ``{passage_id, quote}`` citations plus a trace.

    Consecutive cited sentences of one passage form one quote; the quote is copied from the passage that owns the
    sentence ids; an unknown typed alias is kept as typed.
    """
    alias_to = {p.alias: p for p in index}
    typed = citation["passage_id"]
    passage_id = alias_to[typed].passage.id if typed in alias_to else typed
    ids = list(dict.fromkeys(citation["sentence_ids"]))
    if not ids:
        return [{"passage_id": passage_id, "quote": NO_SENTENCE_IDS}], [{"sentence_ids": [], "resolved": False}]
    resolved: dict[str, list[int]] = {}
    order: list[str] = []
    built: list[dict[str, str]] = []
    trace: list[dict[str, Any]] = []
    for sid in ids:
        m = _SENTENCE_ID.match(sid)
        owner = alias_to.get(f"p{m.group(1)}") if m else None
        if m is None or owner is None or not 1 <= int(m.group(2)) <= len(owner.spans):
            built.append({"passage_id": passage_id, "quote": MISSING_SENTENCE.format(sid)})
            trace.append({"sentence_ids": [sid], "resolved": False})
            continue
        if owner.alias not in resolved:
            resolved[owner.alias] = []
            order.append(owner.alias)
        resolved[owner.alias].append(int(m.group(2)))
    for alias in order:
        owner = alias_to[alias]
        run: list[int] = []
        numbers: list[int | None] = [*sorted(resolved[alias]), None]
        for n in numbers:
            if run and (n is None or n != run[-1] + 1):
                start, end = owner.spans[run[0] - 1][0], owner.spans[run[-1] - 1][1]
                built.append({"passage_id": passage_id, "quote": owner.passage.text[start:end].strip()})
                trace.append({"sentence_ids": [f"{alias}.s{k}" for k in run], "resolved": True,
                              "owner_passage_id": owner.passage.id, "typed_passage_matches_owner": typed == alias,
                              "start": start, "end": end})
                run = []
            if n is not None:
                run.append(n)
    return built, trace


def _well_formed(citation: object) -> bool:
    return (isinstance(citation, dict) and isinstance(citation.get("passage_id"), str)
            and isinstance(citation.get("sentence_ids"), list)
            and all(isinstance(s, str) for s in citation["sentence_ids"]))


def build_response(model_body: object,
                   index: Sequence[IndexedPassage]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Model JSON with sentence-id citations -> v1-shape response; anything malformed passes through unchanged."""
    if not isinstance(model_body, dict):
        return None, []
    response: dict[str, Any] = {k: v for k, v in model_body.items() if k != "claims"}
    traces: list[dict[str, Any]] = []
    if "claims" in model_body:
        claims = model_body["claims"]
        if isinstance(claims, list):
            new_claims: list[Any] = []
            for ci, claim in enumerate(claims):
                if not isinstance(claim, dict) or not isinstance(claim.get("citations"), list):
                    new_claims.append(claim)
                    continue
                new_citations: list[Any] = []
                for ki, citation in enumerate(claim["citations"]):
                    if not _well_formed(citation):
                        new_citations.append(citation)
                        traces.append({"claim_index": ci, "model_citation_index": ki, "well_formed": False})
                        continue
                    built, trace = build_citations(citation, index)
                    for b, t in zip(built, trace, strict=True):
                        traces.append({"claim_index": ci, "model_citation_index": ki, "well_formed": True,
                                       "typed_passage_id": citation["passage_id"],
                                       "output_citation_index": len(new_citations), **t})
                        new_citations.append(b)
                new_claims.append({**claim, "citations": new_citations})
            response["claims"] = new_claims
        else:
            response["claims"] = claims
    ordered: dict[str, Any] = {k: response[k] for k in ("answer", "claims", "insufficiency") if k in response}
    ordered.update({k: v for k, v in response.items() if k not in ordered})
    return ordered, traces


# --- output schemas (for providers with schema-constrained JSON output) ------------------------------------------


def _response_schema(citation: dict[str, Any]) -> dict[str, Any]:
    claim = {"type": "object", "additionalProperties": False, "required": ["text", "citations"],
             "properties": {"text": {"type": "string"}, "citations": {"type": "array", "items": citation}}}
    return {"type": "object", "additionalProperties": False, "required": ["answer", "claims", "insufficiency"],
            "properties": {"answer": {"type": "string"}, "claims": {"type": "array", "items": claim},
                           "insufficiency": {"anyOf": [{"type": "string"}, {"type": "null"}]}}}


RESPONSE_SCHEMAS: dict[AnswerContract, dict[str, Any]] = {
    AnswerContract.V1: _response_schema({
        "type": "object", "additionalProperties": False, "required": ["passage_id", "quote"],
        "properties": {"passage_id": {"type": "string"}, "quote": {"type": "string"}}}),
    AnswerContract.V2: _response_schema({
        "type": "object", "additionalProperties": False, "required": ["passage_id", "sentence_ids"],
        "properties": {"passage_id": {"type": "string"}, "sentence_ids": {"type": "array", "items": {"type": "string"}}}}),
}
