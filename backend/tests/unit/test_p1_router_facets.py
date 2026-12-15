"""P1 retrieval: contextual routing cues, the factual default of the legal profile and template-free weighted facets."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from atenex_nova.application.policies.multi_query_retrieval_policy import MultiQueryRetrievalPolicy
from atenex_nova.application.policies.query_routing_policy import QueryRoutingPolicy
from atenex_nova.application.policies.retrieval_profiles import (
    GENERIC_ES_RETRIEVAL,
    LEGAL_PE_RETRIEVAL,
    RetrievalProfile,
    get_retrieval_profile,
    resolve_retrieval_profile,
)
from atenex_nova.domain.value_objects.identifiers import QueryMode
from atenex_nova.shared.config.settings import Settings

BENCHMARK_ITEMS = Path(
    "/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/exams-benchmark-v1/inputs/items-test.json"
)
EXAM_PROMPT = (
    "Pregunta de examen jurídico peruano (fecha del examen: 08/11/2026).\n"
    "DCIV24A En los casos de violencia contra la mujer, conforme a la Ley General de Sociedades y al CC, se "
    "considera que la figura jurídica aplicable es la siguiente. Marque la alternativa correcta:\n"
    "A) La nulidad del acto jurídico.\n"
    "B) La anulabilidad del acto jurídico.\n"
    "Elige una sola alternativa según el derecho peruano vigente a la fecha del examen. En la primera línea escribe "
    "exactamente «Respuesta: X», donde X es la letra elegida. Después justifica brevemente indicando la norma y el "
    "artículo que la sustentan."
)


@pytest.fixture
def router() -> QueryRoutingPolicy:
    return QueryRoutingPolicy()


@pytest.mark.parametrize(
    "text",
    [
        "Elige una sola alternativa según el derecho peruano vigente a la fecha del examen.",
        "¿Qué plazo rige según el Código Civil?",
        "Según la Ley N.° 27444, ¿cuándo opera el silencio administrativo?",
        "¿Cuándo se considera que hay posesión precaria?",
        "Se le considera que actuó de buena fe.",
    ],
)
def test_ordinary_legal_wording_is_not_an_author_stance(router: QueryRoutingPolicy, text: str) -> None:
    assert router.extract_features(text).asks_author_stance is False


@pytest.mark.parametrize(
    "text",
    [
        "Según Cervantes, ¿qué es el amor?",
        "¿Qué es la literatura según Jesús G. Maestro?",
        "¿Qué es la libertad según el autor?",
        "Maestro considera que la literatura es racional.",
        "¿Qué decía Cervantes del amor?",
    ],
)
def test_author_stance_needs_an_author_context(router: QueryRoutingPolicy, text: str) -> None:
    assert router.extract_features(text).asks_author_stance is True


def test_contra_general_and_figura_count_only_in_their_routing_constructions(router: QueryRoutingPolicy) -> None:
    legal = router.extract_features(
        "En los casos de violencia contra la mujer, ¿qué dispone la Ley General de Sociedades sobre la figura "
        "jurídica del apoderado?"
    )
    assert (legal.has_contradiction, legal.has_global_terms, legal.has_visual_terms) == (False, False, False)

    assert router.extract_features("Argumentos a favor y en contra de la eutanasia").has_contradiction is True
    assert router.extract_features("En general, ¿de qué trata el corpus?").has_global_terms is True
    assert router.extract_features("Dame una visión general de la obra").has_global_terms is True
    assert router.extract_features("¿Qué muestra la figura 3 del informe?").has_visual_terms is True
    assert router.extract_features("What does the table on page 3 show?").has_visual_terms is True


def test_template_words_alone_no_longer_route_an_exam_question_to_stance_global_or_visual(
    router: QueryRoutingPolicy,
) -> None:
    features = router.extract_features(EXAM_PROMPT)
    assert features.asks_author_stance is False
    assert features.has_contradiction is False
    assert features.has_global_terms is False
    assert features.has_visual_terms is False


def test_factual_route_default_overrides_the_lexical_cues(router: QueryRoutingPolicy) -> None:
    features = router.extract_features("Analiza y compara, según el autor, la tabla de la página 3; sin embargo…")
    assert router.choose_mode(features) is not QueryMode.FACTUAL_LOCAL
    assert router.choose_mode(features, route_default="factual_local") is QueryMode.FACTUAL_LOCAL
    assert router.choose_mode(features, route_default="heuristic") is router.choose_mode(features)


def test_retrieval_profiles_and_setting_overrides() -> None:
    assert GENERIC_ES_RETRIEVAL.route_default == "heuristic" and GENERIC_ES_RETRIEVAL.fusion == "heuristic"
    assert GENERIC_ES_RETRIEVAL.facets_enabled is True and GENERIC_ES_RETRIEVAL.facet_weight < 1
    assert GENERIC_ES_RETRIEVAL.allows_source("graph_edge")
    legal = resolve_retrieval_profile(Settings(_env_file=None, evidence_profile="legal-pe"))
    assert legal == LEGAL_PE_RETRIEVAL
    assert (legal.route_default, legal.facets_enabled, legal.fusion, legal.rrf_k) == ("factual_local", False, "rrf", 60)
    assert legal.candidate_depth == 1000 and GENERIC_ES_RETRIEVAL.candidate_depth is None
    assert legal.allows_source("chunk") and not legal.allows_source("graph_edge")
    assert not legal.allows_source("proposition") and not legal.allows_source("summary")

    overridden = resolve_retrieval_profile(
        Settings(
            _env_file=None,
            evidence_profile="legal-pe",
            retrieval_route_default="heuristic",
            retrieval_facets="on",
            retrieval_facet_weight=0.5,
            retrieval_fusion="heuristic",
            retrieval_rrf_k=10,
            retrieval_pool_source_types=["chunk", "summary"],
        )
    )
    assert (overridden.route_default, overridden.facets_enabled, overridden.facet_weight) == ("heuristic", True, 0.5)
    assert (overridden.fusion, overridden.rrf_k) == ("heuristic", 10)
    assert overridden.pool_source_types == frozenset({"chunk", "summary"})

    generic_rrf = resolve_retrieval_profile(Settings(_env_file=None, retrieval_fusion="rrf", retrieval_facets="off"))
    assert (generic_rrf.name, generic_rrf.fusion, generic_rrf.facets_enabled) == ("generic-es", "rrf", False)
    assert get_retrieval_profile("research-only-profile").fusion == "heuristic"  # unregistered: generic defaults
    with pytest.raises(ValueError, match="unknown retrieval pool source types"):
        Settings(_env_file=None, retrieval_pool_source_types=["chunk", "edge"])
    with pytest.raises(ValueError):
        RetrievalProfile("x", fusion="borda")


def test_template_header_and_answer_format_instructions_are_never_facets() -> None:
    policy = MultiQueryRetrievalPolicy()
    plan = policy.build(original_text=EXAM_PROMPT, retrieval_text="", route_mode="multi_hop")
    facets = [variant.text for variant in plan.variants[1:]]
    assert facets, "the question stem still yields facets"
    for facet in facets:
        assert "Pregunta de examen" not in facet
        assert "fecha del examen" not in facet
        assert "Respuesta: X" not in facet
        assert not facet.startswith(("Elige", "Después justifica", "En la primera línea"))
    assert policy.is_template_clause("Pregunta de examen jurídico peruano (fecha del examen: 08/11/2026)")
    assert policy.is_template_clause("Elige una sola alternativa según el derecho peruano vigente")
    assert policy.is_template_clause("Después justifica brevemente indicando la norma y el artículo")
    assert not policy.is_template_clause("Explica la vulnerabilidad social ante la eutanasia")
    assert not policy.is_template_clause("¿Qué pregunta de fondo plantea Cervantes sobre la libertad?")


def test_facets_weigh_less_than_the_question_and_can_be_disabled() -> None:
    policy = MultiQueryRetrievalPolicy()
    text = "Analiza la libertad moral en Cervantes; explica la vulnerabilidad social ante la eutanasia"
    plan = policy.build(original_text=text, retrieval_text=text, route_mode="multi_hop")
    assert plan.variants[0].weight == 1.0 and "weight" not in plan.variants[0].audit_dict()
    assert [variant.weight for variant in plan.variants[1:]] == [0.3, 0.3]
    assert all(variant.audit_dict()["weight"] == 0.3 for variant in plan.variants[1:])

    heavier = policy.build(original_text=text, retrieval_text=text, route_mode="multi_hop", facet_weight=0.6)
    assert [variant.weight for variant in heavier.variants[1:]] == [0.6, 0.6]
    with pytest.raises(ValueError, match="facet_weight"):
        policy.build(original_text=text, retrieval_text=text, route_mode="multi_hop", facet_weight=1.5)

    disabled = policy.build(original_text=text, retrieval_text=text, route_mode="multi_hop", enabled=False)
    assert not disabled.expanded and disabled.reason == "facets_disabled"
    assert disabled.variants[0].text == text


@pytest.mark.skipif(not BENCHMARK_ITEMS.is_file(), reason="exams benchmark not available on this machine")
def test_benchmark_questions_reach_the_factual_route_with_the_legal_profile() -> None:
    """The 424 exam prompts (read only): >= 95 % factual with ``legal-pe``; no template-induced cue or facet."""
    items = json.loads(BENCHMARK_ITEMS.read_bytes())["items"]
    assert len(items) == 424
    router, facets = QueryRoutingPolicy(), MultiQueryRetrievalPolicy()
    legal = resolve_retrieval_profile(Settings(_env_file=None, evidence_profile="legal-pe"))
    generic = resolve_retrieval_profile(Settings(_env_file=None))
    legal_modes: Counter[str] = Counter()
    generic_modes: Counter[str] = Counter()
    template_facets = 0
    for item in items:
        prompt = item["prompt"]
        features = router.extract_features(prompt)
        legal_mode = router.choose_mode(features, route_default=legal.route_default).value
        legal_modes[legal_mode] += 1
        generic_mode = router.choose_mode(features, route_default=generic.route_default).value
        generic_modes[generic_mode] += 1
        legal_plan = facets.build(original_text=prompt, retrieval_text="", route_mode=legal_mode,
                                  enabled=legal.facets_enabled, facet_weight=legal.facet_weight)
        assert len(legal_plan.variants) == 1
        generic_plan = facets.build(original_text=prompt, retrieval_text="", route_mode="multi_hop",
                                    enabled=generic.facets_enabled, facet_weight=generic.facet_weight)
        template_facets += sum(
            variant.text.startswith(("Pregunta de examen", "Elige", "Después justifica")) or "Respuesta: X" in variant.text
            for variant in generic_plan.variants[1:]
        )
    assert legal_modes["factual_local"] / len(items) >= 0.95, legal_modes
    assert legal_modes == Counter({"factual_local": 424})
    assert template_facets == 0
    # the generic router no longer sends every prompt to the author-stance route ("según el derecho peruano…")
    assert generic_modes["multi_hop"] < 424 and sum(generic_modes.values()) == 424
