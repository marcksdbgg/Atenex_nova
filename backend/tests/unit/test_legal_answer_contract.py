"""Answer contracts: the v2 splitter partitions text, sentence ids become literal quotes, nothing is repaired."""

import hashlib

import pytest

from atenex_nova.legal_evidence.domain.answer_contract import (
    INSTRUCTION_V1,
    INSTRUCTION_V2,
    MISSING_SENTENCE,
    NO_SENTENCE_IDS,
    AnswerContract,
    ContractPassage,
    build_prompt,
    build_response,
    index_passages,
    sentence_spans,
)
from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage

TEXT = ("Artículo 121.- Invalidez del acta\n1. El acta carecerá de eficacia sólo si no existe certeza sobre las "
        "personas que han intervenido. Si alguien no puede firmar, se dejará constancia de ello en el acta; "
        "la firma del art. 120 inc. 2 no es necesaria. ¿Procede la nulidad? Solo por resolución motivada.")
P1 = ContractPassage("p-aaa", TEXT, "f" * 64, 3, 4)
P2 = ContractPassage("p-bbb", "Segundo pasaje con una sola oración bastante larga para no fusionarse.", "e" * 64, 9, 9)


def test_instruction_texts_are_the_frozen_experiment_texts():
    # experiments/answer-v2/code/answer_v2.INSTRUCTION_V2 and scripts/run_legal_dev_experiment.RESPONSE_INSTRUCTION
    assert hashlib.sha256(INSTRUCTION_V2.encode()).hexdigest() == (
        "fb9137b81e546b7a3fbe7c6ab01291a2cf681faf4e86f1a38302f53ef9d824a7")
    assert hashlib.sha256(INSTRUCTION_V1.encode()).hexdigest() == (
        "f86a50203f223bbef387dae4728317c64fce6f10c24d9f65c38281792e349b90")


@pytest.mark.parametrize("text", ["", "x", TEXT, "a. b. c.", "Art. 5. Uno. Dos.\n\n  ", "   "])
def test_spans_partition_the_text_exactly(text):
    spans = sentence_spans(text)
    assert "".join(text[a:b] for a, b in spans) == text
    assert all(b > a for a, b in spans) or text == ""


def test_abbreviations_enumerators_and_lowercase_continuations_do_not_split():
    sentences = [TEXT[a:b] for a, b in sentence_spans(TEXT)]
    assert not any(s.rstrip().endswith(("art.", "inc.", "1.")) for s in sentences)
    assert any("art. 120 inc. 2" in s for s in sentences)


def test_v1_prompt_uses_passage_ids_and_returns_no_index():
    prompt, index = build_prompt(AnswerContract.V1, "¿Pregunta?", [P1])
    assert prompt.startswith(INSTRUCTION_V1 + "\n\nPREGUNTA:\n¿Pregunta?\n\nPASAJES:\n[p-aaa] fuente=")
    assert prompt.endswith(TEXT) and index == []


def test_v2_prompt_numbers_sentences_with_aliases():
    prompt, index = build_prompt(AnswerContract.V2, "¿Pregunta?", [P1, P2])
    assert [p.alias for p in index] == ["p1", "p2"]
    assert "[p1] fuente=" + "f" * 64 + " páginas=3-4\n[p1.s1] " in prompt
    assert "[p2.s1] Segundo pasaje" in prompt and "p-aaa" not in prompt


def test_consecutive_sentences_become_one_literal_quote_and_gaps_split():
    index = index_passages([P1, P2])
    n = len(index[0].spans)
    assert n >= 3
    body = {"answer": "No.", "insufficiency": None, "claims": [
        {"text": "c", "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s1", "p1.s2", f"p1.s{n}"]}]}]}
    response, traces = build_response(body, index)
    quotes = [c["quote"] for c in response["claims"][0]["citations"]]
    spans = index[0].spans
    assert quotes == [TEXT[spans[0][0]:spans[1][1]].strip(), TEXT[spans[n - 1][0]:spans[n - 1][1]].strip()]
    assert all(q in TEXT for q in quotes)
    assert all(c["passage_id"] == "p-aaa" for c in response["claims"][0]["citations"])
    assert [t["resolved"] for t in traces] == [True, True]
    assert list(response) == ["answer", "claims", "insufficiency"]


def test_unknown_ids_are_kept_as_unanchorable_citations_not_repaired():
    index = index_passages([P1])
    body = {"answer": "x", "claims": [{"text": "c", "citations": [
        {"passage_id": "p1", "sentence_ids": ["p1.s99", "p7.s1", "bad"]},
        {"passage_id": "p9", "sentence_ids": []},
        {"passage_id": "p1", "quote": "typed by the model"}]}], "insufficiency": None}
    response, traces = build_response(body, index)
    cites = response["claims"][0]["citations"]
    assert cites[:3] == [{"passage_id": "p-aaa", "quote": MISSING_SENTENCE.format(s)} for s in ("p1.s99", "p7.s1", "bad")]
    assert cites[3] == {"passage_id": "p9", "quote": NO_SENTENCE_IDS}
    assert cites[4] == {"passage_id": "p1", "quote": "typed by the model"}
    assert traces[-1] == {"claim_index": 0, "model_citation_index": 2, "well_formed": False}


def test_quote_comes_from_the_passage_that_owns_the_sentence_id():
    index = index_passages([P1, P2])
    response, traces = build_response({"claims": [{"text": "c", "citations": [
        {"passage_id": "p1", "sentence_ids": ["p2.s1"]}]}]}, index)
    assert response["claims"][0]["citations"] == [{"passage_id": "p-aaa", "quote": P2.text}]
    assert traces[0]["owner_passage_id"] == "p-bbb" and traces[0]["typed_passage_matches_owner"] is False


def test_non_object_output_has_no_response():
    assert build_response(None, []) == (None, [])
    assert build_response(["x"], []) == (None, [])


def test_contract_passage_from_legal_passage():
    version = InstrumentVersion("v", "i", "d" * 64)
    passage = LegalPassage("p-1", "s", "g", version, "e", 0, 4, "Text", page_start=1, page_end=2)
    assert ContractPassage.from_legal_passage(passage) == ContractPassage("p-1", "Text", "d" * 64, 1, 2)
