"""First-stage retrieval profiles of the documentary chat path, selected by the evidence profile name.

An evidence profile (``evidence_profiles.py``) fixes the answer contract and the rewrite template of a corpus; the
retrieval profile of the same name fixes how the first stage behaves for that corpus:

- ``route_default``: ``heuristic`` lets ``QueryRoutingPolicy`` choose the mode from lexical cues; ``factual_local``
  sends every automatically routed question to the factual/local path (an explicit ``mode`` from the caller wins).
- ``facets_enabled`` / ``facet_weight``: deterministic clause facets of ``MultiQueryRetrievalPolicy`` and their RRF
  weight relative to the typed question (weight 1).
- ``fusion``: ``heuristic`` is the legacy hybrid score (0.65/0.35 RRF plus lexical-overlap bonuses);
  ``rrf`` is reciprocal rank fusion with equal weights over every (variant, channel) list, no overlap heuristic and
  no double counting (``domain.services.evidence_ranking.fuse_ranked_lists``).
- ``pool_source_types``: evidence types allowed in the ranked pool (empty = every type). ``("chunk",)`` keeps graph
  edges ("Relación: …"), sentence propositions and summaries out of the reranker pool and of the prompt, and skips
  their retrieval.
- ``candidate_depth``: chunks asked from each index channel per query variant before fusion (``None`` = the pool size
  with a passage reranker, else the legacy limits). RRF over top-100 lists loses passages that whole-corpus RRF keeps;
  measured offline on the legal corpus (``producto/06_p1_first_stage.py``): full gold support in the pool of 100 for
  53/60 control items at depth 100, 59/60 at 500 and 60/60 at 1,000 (equal to whole-corpus fusion).

``generic-es`` keeps the legacy first stage except that facets weigh less than the question. ``legal-pe`` is the
configuration measured offline against the research harness (docs/research/derecho/analisis-rag-2026-11-30/producto).
Every field can be overridden by a ``retrieval_*`` setting; ``profile`` (or an empty value) defers to this registry.
Unknown profile names (research extensions that registered only an evidence profile) use the generic defaults.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

ROUTE_DEFAULTS = frozenset({"heuristic", "factual_local"})
FUSIONS = frozenset({"heuristic", "rrf"})
SOURCE_TYPES = frozenset({"chunk", "proposition", "summary", "graph_edge", "visual_page"})
DEFAULT_FACET_WEIGHT = 0.3
DEFAULT_RRF_K = 60


@dataclass(frozen=True, slots=True)
class RetrievalProfile:
    name: str
    route_default: str = "heuristic"
    facets_enabled: bool = True
    facet_weight: float = DEFAULT_FACET_WEIGHT
    fusion: str = "heuristic"
    rrf_k: int = DEFAULT_RRF_K
    pool_source_types: frozenset[str] = frozenset()
    candidate_depth: int | None = None

    def __post_init__(self) -> None:
        if self.route_default not in ROUTE_DEFAULTS:
            raise ValueError(f"unknown route default: {self.route_default}")
        if self.fusion not in FUSIONS:
            raise ValueError(f"unknown fusion: {self.fusion}")
        if not 0 < self.facet_weight <= 1:
            raise ValueError("facet_weight must be in (0, 1]")
        if self.rrf_k < 1:
            raise ValueError("rrf_k must be positive")
        if self.candidate_depth is not None and self.candidate_depth < 1:
            raise ValueError("candidate_depth must be positive")
        unknown = self.pool_source_types - SOURCE_TYPES
        if unknown:
            raise ValueError(f"unknown pool source types: {', '.join(sorted(unknown))}")

    def allows_source(self, source_type: str) -> bool:
        return not self.pool_source_types or source_type in self.pool_source_types

    def audit_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "route_default": self.route_default,
            "facets_enabled": self.facets_enabled,
            "facet_weight": self.facet_weight,
            "fusion": self.fusion,
            "rrf_k": self.rrf_k,
            "pool_source_types": sorted(self.pool_source_types),
            "candidate_depth": self.candidate_depth,
        }


GENERIC_ES_RETRIEVAL = RetrievalProfile("generic-es")
LEGAL_PE_RETRIEVAL = RetrievalProfile(
    "legal-pe",
    route_default="factual_local",
    facets_enabled=False,
    fusion="rrf",
    pool_source_types=frozenset({"chunk"}),
    candidate_depth=1000,
)

_PROFILES: dict[str, RetrievalProfile] = {}


def register_retrieval_profile(profile: RetrievalProfile) -> None:
    """Make ``profile`` the first-stage configuration of the evidence profile with the same name."""
    _PROFILES[profile.name] = profile


register_retrieval_profile(GENERIC_ES_RETRIEVAL)
register_retrieval_profile(LEGAL_PE_RETRIEVAL)


def get_retrieval_profile(name: str) -> RetrievalProfile:
    """Registered profile, or the generic defaults under ``name`` for profiles without a retrieval entry."""
    profile = _PROFILES.get(name)
    return profile if profile is not None else replace(GENERIC_ES_RETRIEVAL, name=name)


def resolve_retrieval_profile(settings: object) -> RetrievalProfile:
    """Profile of ``settings.evidence_profile`` with the explicit ``retrieval_*`` settings applied on top."""
    profile = get_retrieval_profile(str(getattr(settings, "evidence_profile", "generic-es") or "generic-es"))
    changes: dict[str, object] = {}
    route_default = str(getattr(settings, "retrieval_route_default", "profile") or "profile")
    if route_default != "profile":
        changes["route_default"] = route_default
    facets = str(getattr(settings, "retrieval_facets", "profile") or "profile")
    if facets != "profile":
        changes["facets_enabled"] = facets == "on"
    facet_weight = getattr(settings, "retrieval_facet_weight", None)
    if facet_weight is not None:
        changes["facet_weight"] = float(facet_weight)
    fusion = str(getattr(settings, "retrieval_fusion", "profile") or "profile")
    if fusion != "profile":
        changes["fusion"] = fusion
    rrf_k = getattr(settings, "retrieval_rrf_k", None)
    if rrf_k is not None:
        changes["rrf_k"] = int(rrf_k)
    depth = getattr(settings, "retrieval_candidate_depth", None)
    if depth is not None:
        changes["candidate_depth"] = int(depth)
    source_types = getattr(settings, "retrieval_pool_source_types", None) or []
    if source_types:
        changes["pool_source_types"] = frozenset(str(item) for item in source_types)
    return replace(profile, **changes) if changes else profile  # type: ignore[arg-type]
