"""AnswerLegalQuestion wires policy and contract through ports; defaults are the pilot behaviour."""

import json

import pytest

from atenex_nova.legal_evidence.application.answer_legal_question import (
    AnswerLegalQuestion,
    AnswerSettings,
    LegalCorpus,
)
from atenex_nova.legal_evidence.domain.answer_contract import AnswerContract, ContractPassage
from atenex_nova.legal_evidence.domain.retrieval_policy import RetrievalPolicy

IDS = ("n1", "m1", "n2", "n3")
TEXTS = {"n1": "La apelación se interpone en el plazo de tres días desde la notificación de la resolución.",
         "m1": "Manual: la apelación se interpone en tres días según la guía práctica del litigante.",
         "n2": "La recusación del juez procede cuando existe enemistad manifiesta con alguna de las partes.",
         "n3": "Otro artículo sin relación con la consulta formulada por el usuario del servicio."}
ROLES = {"n1": "compilación normativa", "m1": "guía o manual oficial", "n2": "compilación normativa",
         "n3": "compilación normativa"}


class Scorer:
    def __init__(self, table):
        self.table, self.queries = table, []

    def scores(self, query):
        self.queries.append(query)
        return self.table.get(query, [0.0] * len(IDS))


class Reranker:
    def __init__(self):
        self.questions = []

    def scores(self, question, passage_ids):
        self.questions.append(question)
        return [{"m1": 3.0, "n1": 2.0, "n2": 1.0, "n3": 0.0}[p] for p in passage_ids]


class Generator:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def generate(self, prompt, *, json_output):
        self.calls.append((prompt, json_output))
        return self.answer if json_output else "<think>x</think>recusación del juez por enemistad"


class Packer:
    def pack(self, question, ordered):
        return [ContractPassage(p, TEXTS[p], "a" * 64, 1, 1) for p in ordered[:2]]


def make(settings, answer):
    question = "¿Puedo pedir que cambien al juez porque me odia?"
    lexical = Scorer({question: [1.0, 2.0, 0.0, 0.0], "recusación del juez por enemistad": [0.0, 0.0, 5.0, 0.0]})
    dense = Scorer({question: [2.0, 1.0, 0.0, 0.0], "recusación del juez por enemistad": [0.0, 0.0, 5.0, 0.0]})
    use_case = AnswerLegalQuestion(LegalCorpus(IDS, TEXTS, ROLES), lexical, dense, Reranker(), Generator(answer),
                                   Packer(), settings)
    return use_case, question, lexical


def test_defaults_are_pilot_behaviour_without_rewrite():
    answer = json.dumps({"answer": "a", "claims": [{"text": "t", "citations": [{"passage_id": "m1", "quote": "q"}]}],
                         "insufficiency": None})
    use_case, question, lexical = make(AnswerSettings(), answer)
    result = use_case(question)
    assert result.retrieval_query is None and lexical.queries == [question]
    assert result.ordered_passage_ids[:2] == ("m1", "n1")  # reranker order, no role prior
    assert result.response == json.loads(answer) and result.citation_traces == ()
    assert len(use_case.generator.calls) == 1 and use_case.generator.calls[0][1] is True


def test_q5_rewrites_for_retrieval_but_reranks_the_typed_question_and_demotes_manuals():
    answer = json.dumps({"answer": "Sí.", "claims": [{"text": "t", "citations": [
        {"passage_id": "p1", "sentence_ids": ["p1.s1"]}]}], "insufficiency": None})
    settings = AnswerSettings(RetrievalPolicy.Q5, AnswerContract.V2)
    use_case, question, lexical = make(settings, answer)
    result = use_case(question)
    assert result.retrieval_query == "recusación del juez por enemistad"
    assert lexical.queries == [question, "recusación del juez por enemistad"]
    assert use_case.reranker.questions == [question]
    assert result.ordered_passage_ids.index("m1") > result.ordered_passage_ids.index("n1")
    first = result.packed_passage_ids[0]
    assert result.response["claims"][0]["citations"] == [{"passage_id": first, "quote": TEXTS[first]}]
    assert [c[1] for c in use_case.generator.calls] == [False, True]


def test_unparseable_output_is_kept_raw_without_response():
    use_case, question, _ = make(AnswerSettings(answer_contract=AnswerContract.V2), "not json")
    result = use_case(question)
    assert result.response is None and result.raw_output == "not json"


def test_settings_from_environment_and_invalid_values():
    s = AnswerSettings.from_environment({"ATENEX_LEGAL_RETRIEVAL_POLICY": "Q5", "ATENEX_LEGAL_ANSWER_CONTRACT": "v2"})
    assert s.retrieval_policy is RetrievalPolicy.Q5 and s.answer_contract is AnswerContract.V2
    assert AnswerSettings.from_environment({}) == AnswerSettings()
    with pytest.raises(ValueError):
        AnswerSettings.from_environment({"ATENEX_LEGAL_ANSWER_CONTRACT": "v3"})


def test_corpus_rejects_missing_roles_and_scorers_that_do_not_cover_it():
    with pytest.raises(ValueError):
        LegalCorpus(("a",), {"a": "t"}, {})
    use_case, question, _ = make(AnswerSettings(), "{}")
    use_case.lexical = Scorer({question: [1.0]})
    with pytest.raises(ValueError):
        use_case(question)
