"""Presentation DTOs — Pydantic models for API request/response."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


def compact_evidence_metadata(metadata: dict[str, object] | None) -> dict[str, object]:
    """Remove duplicated full-source payloads from public evidence responses."""
    if not metadata:
        return {}
    compact = {
        key: value
        for key, value in metadata.items()
        if key not in {"source_text", "raw_text", "full_text"}
    }
    source_text = metadata.get("source_text")
    if isinstance(source_text, str):
        compact["source_text_chars"] = len(source_text)
    return compact


# --- Collection ---
class CreateCollectionRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = ""
    language_profile: str = "auto"


class UpdateCollectionRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    generation_profile: str | None = None
    retrieval_profile: str | None = None


class CollectionResponse(BaseModel):
    id: str
    name: str
    description: str
    language_profile: str
    default_generation_profile: str
    default_retrieval_profile: str
    created_at: datetime
    updated_at: datetime


# --- Document ---
class DocumentResponse(BaseModel):
    id: str
    collection_id: str
    title: str
    mime_type: str
    source_path: str | None = None
    collection_path: str = ""
    status: str
    language: str
    version: int
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
    source_role: str = ""

    @classmethod
    def from_document(cls, document: Any) -> "DocumentResponse":
        return cls(
            id=document.id,
            collection_id=document.collection_id,
            title=document.title,
            mime_type=document.mime_type,
            source_path=document.source_path,
            collection_path=document.collection_path,
            status=document.status.value,
            language=document.language,
            version=document.version,
            error_message=document.error_message,
            created_at=document.created_at,
            updated_at=document.updated_at,
            source_role=document.source_role,
        )


class ImportLocalDocumentRequest(BaseModel):
    source_path: str = Field(min_length=1, max_length=1000)
    title: str | None = Field(default=None, max_length=255)
    mime_type: str | None = Field(default=None, max_length=255)
    collection_path: str | None = Field(default=None, max_length=800)
    source_role: str | None = Field(default=None, max_length=80)


class SourceRoleRuleRequest(BaseModel):
    """Files whose path (relative to the imported folder) matches ``glob`` get ``role``; first match wins."""

    glob: str = Field(min_length=1, max_length=800)
    role: str = Field(min_length=1, max_length=80)


class ImportLocalFolderRequest(BaseModel):
    source_folder: str = Field(min_length=1, max_length=1000)
    collection_path: str | None = Field(default=None, max_length=800)
    recursive: bool = True
    source_roles: list[SourceRoleRuleRequest] = Field(default_factory=list)
    # read ``atenex-sources.json`` / ``.csv`` at the folder root (path -> role); request rules take precedence
    use_source_manifest: bool = True


class UpdateDocumentRequest(BaseModel):
    """``PATCH /documents/{id}``: backfill or clear (``""`` / ``null``) the document's source role."""

    source_role: str | None = Field(default=None, max_length=80)


class ImportLocalFolderResponse(BaseModel):
    imported: int
    source_folder: str
    collection_path: str
    document_ids: list[str]
    import_session_id: str
    discovered_count: int = 0
    created_count: int = 0
    deduplicated_count: int = 0
    failed_count: int = 0


class StartImportSessionRequest(BaseModel):
    source_kind: str = Field(default="upload_batch", max_length=30)
    source_root: str = Field(default="", max_length=1000)
    collection_path: str = Field(default="", max_length=800)
    discovered_count: int = Field(default=0, ge=0)


class ImportSessionResponse(BaseModel):
    id: str
    collection_id: str
    source_kind: str
    source_root: str
    collection_path: str
    status: str
    discovered_count: int
    attempted_count: int
    created_count: int
    deduplicated_count: int
    skipped_count: int
    failed_count: int
    queued_jobs_count: int
    started_at: datetime
    completed_at: datetime | None = None
    error: str | None = None


class ImportSessionItemResponse(BaseModel):
    id: str
    session_id: str
    relative_path: str
    source_path: str
    checksum: str | None = None
    mime_type: str | None = None
    status: str
    document_id: str | None = None
    job_id: str | None = None
    error: str | None = None
    created_at: datetime


class DocumentNodeResponse(BaseModel):
    id: str
    document_id: str
    node_type: str
    raw_text: str
    normalized_text: str
    parent_id: str | None = None
    page_number: int | None = None
    order_index: int
    metadata_json: str | None = None
    bbox: dict[str, object] | None = None


class ChunkResponse(BaseModel):
    id: str
    document_id: str
    text: str
    summary: str
    token_count: int
    node_ids: list[str] = Field(default_factory=list)
    embedding_ref: str | None = None
    sparse_ref: str | None = None
    metadata: dict[str, object] = Field(default_factory=dict)


class PropositionResponse(BaseModel):
    id: str
    document_id: str
    source_chunk_id: str
    text: str
    kind: str
    embedding_ref: str | None = None


class DocumentPageResponse(BaseModel):
    id: str
    document_id: str
    collection_id: str
    page_number: int
    title: str
    text: str
    is_complex: bool = False
    image_path: str | None = None
    metadata: dict[str, object] = Field(default_factory=dict)

# --- Job ---
class JobResponse(BaseModel):
    id: str
    job_type: str
    target_id: str
    status: str
    error: str | None = None
    retries: int
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class CollectionPipelineStatusResponse(BaseModel):
    collection_id: str
    documents_by_status: dict[str, int] = Field(default_factory=dict)
    jobs_by_status: dict[str, int] = Field(default_factory=dict)
    jobs_by_type: dict[str, dict[str, int]] = Field(default_factory=dict)
    stale_running_jobs: int = 0
    candidate_backend_default: str = "purepy"
    recent_import_sessions: list[ImportSessionResponse] = Field(default_factory=list)


# --- Query ---
class SearchRequest(BaseModel):
    collection_id: str
    query: str = Field(min_length=1)
    mode: str = "auto"


class AskRequest(BaseModel):
    collection_id: str
    query: str = Field(min_length=1)
    mode: str = "auto"
    generation_profile: str = "standard"
    chat_id: str | None = None


class QueryHitResponse(BaseModel):
    id: str
    source_type: str
    source_id: str
    document_id: str | None = None
    title: str
    snippet: str
    score: float
    rank: int
    page_number: int | None = None
    metadata: dict[str, object] | None = None


class QuerySearchResponse(BaseModel):
    query_id: str
    collection_id: str
    query: str
    normalized_query: str
    language: str
    intent: str
    route_mode: str
    route_reason: str = ""
    total_hits: int
    hits: list[QueryHitResponse]


class QueryHistoryResponse(BaseModel):
    query_id: str
    answer_id: str | None = None
    collection_id: str
    query: str
    answer: str | None = None
    route_mode: str
    intent: str
    language: str
    verdict: str | None = None
    grounding_score: float | None = None
    created_at: datetime
    citations_count: int = 0


class CitationResponse(BaseModel):
    id: str
    answer_id: str
    document_id: str
    page_number: int | None = None
    node_id: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    snippet: str
    bbox: dict[str, object] | None = None
    heading_path: list[str] = Field(default_factory=list)
    page_asset_path: str | None = None
    # Sentence-id contract (answer-v2) only; absent (null) for marker citations.
    quote: str | None = None
    claim_index: int | None = None
    sentence_ids: list[str] = Field(default_factory=list)
    anchor: str | None = None
    source_id: str | None = None


class AnswerClaimResponse(BaseModel):
    """One material claim of a sentence-id answer, as shown (after ``enforce`` when it applied)."""

    index: int
    text: str
    citation_count: int = 0
    # Contract v3: ``passages`` (cited and verified) or ``own_knowledge`` (declared by the model; no citation and
    # no anchor, so ``anchored`` stays ``None``). ``None`` for earlier contracts.
    basis: str | None = None
    anchored: bool | None = None


class AnswerDiscrepancyResponse(BaseModel):
    claim_index: int
    category: str
    passages: list[str] = Field(default_factory=list)
    values: list[list[str]] = Field(default_factory=list)


class AnswerVerificationResponse(BaseModel):
    """Structural verification of a sentence-id answer (anchors, numbers, discrepancies); not a correctness judgement."""

    mode: str
    decision: str
    anchored_claim_ratio: float | None = None
    claims: int = 0
    anchored_claims: int = 0
    reasons: list[str] = Field(default_factory=list)
    discrepancies: list[AnswerDiscrepancyResponse] = Field(default_factory=list)
    insufficiency: str | None = None


class AnswerResponse(BaseModel):
    answer_id: str
    query_id: str
    collection_id: str
    query: str
    normalized_query: str
    language: str
    intent: str
    route_mode: str
    route_reason: str = ""
    plan_type: str
    answer: str
    verdict: str
    grounding_score: float
    prompt_version: str = "v1"
    verification_issues: list[str] = Field(default_factory=list)
    evidence_trace: dict[str, object] = Field(default_factory=dict)
    citations: list[CitationResponse]
    evidence: list[QueryHitResponse]
    full_prompt: str | None = None
    input_token_count: int | None = None
    output_token_count: int | None = None
    chat_history_used: bool | None = None
    chat_history_json: str | None = None
    # Sentence-id contract only (derived from ``evidence_trace.sentence_citations``).
    claims: list[AnswerClaimResponse] | None = None
    verification: AnswerVerificationResponse | None = None


class EvaluationRunRequest(BaseModel):
    collection_id: str
    dataset_name: str = "baseline"


class EvaluationCaseResponse(BaseModel):
    id: str
    category: str
    question: str
    expected_answer: str
    expected_keywords: list[str]
    route_mode: str
    retrieval_metrics: dict[str, float]
    answer_metrics: dict[str, float]
    retrieved: list[dict[str, str | float]]
    answer_id: str | None = None


class EvaluationRunResponse(BaseModel):
    id: str
    dataset_name: str
    collection_id: str
    retrieval_recall_at_k: float
    retrieval_mrr: float
    retrieval_ndcg: float
    answer_grounding_score: float
    answer_relevance_score: float
    regression_delta: dict[str, float]
    summary: dict[str, float | int | str]
    created_at: datetime

    @classmethod
    def from_run(cls, run: Any) -> "EvaluationRunResponse":
        return cls(
            id=run.id,
            dataset_name=run.dataset_name,
            collection_id=run.collection_id,
            retrieval_recall_at_k=run.retrieval_recall_at_k,
            retrieval_mrr=run.retrieval_mrr,
            retrieval_ndcg=run.retrieval_ndcg,
            answer_grounding_score=run.answer_grounding_score,
            answer_relevance_score=run.answer_relevance_score,
            regression_delta=run.regression_delta,
            summary=run.summary,
            created_at=run.created_at,
        )


class EvaluationReportResponse(EvaluationRunResponse):
    previous_run_id: str | None = None
    cases: list[EvaluationCaseResponse]

    @classmethod
    def from_report(cls, report: Any) -> "EvaluationReportResponse":
        return cls(
            **EvaluationRunResponse.from_run(report.run).model_dump(),
            previous_run_id=report.previous_run_id,
            cases=[
                EvaluationCaseResponse(
                    id=case.id,
                    category=case.category,
                    question=case.question,
                    expected_answer=case.expected_answer,
                    expected_keywords=case.expected_keywords,
                    route_mode=case.route_mode,
                    retrieval_metrics=case.retrieval_metrics,
                    answer_metrics=case.answer_metrics,
                    retrieved=case.retrieved,
                    answer_id=case.answer_id,
                )
                for case in report.cases
            ],
        )


# --- Common ---
class PaginatedResponse(BaseModel):
    items: list[Any]
    total: int
    offset: int
    limit: int


class ErrorResponse(BaseModel):
    code: str
    message: str


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"


class DependencyHealthResponse(BaseModel):
    name: str
    endpoint: str
    available: bool
    detail: str | None = None
    fallback: bool | None = None


class RuntimeHealthResponse(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"
    dependencies: list[DependencyHealthResponse] = Field(default_factory=list)


class PipelineAuditResponse(BaseModel):
    id: str
    run_id: str
    entity_type: str
    entity_id: str
    pipeline: str
    stage: str
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    duration_ms: float | None = None
    metrics: dict[str, object]
    context: dict[str, object]


class DocumentEvidenceResponse(BaseModel):
    entity_type: str = "document"
    entity_id: str
    document: DocumentResponse
    jobs: list[JobResponse] = Field(default_factory=list)
    audit_events: list[PipelineAuditResponse] = Field(default_factory=list)


# --- Chat ---
class CreateChatRequest(BaseModel):
    collection_id: str
    title: str


class ChatResponse(BaseModel):
    id: str
    collection_id: str
    title: str
    created_at: datetime


class ChatMessageResponse(BaseModel):
    id: str
    chat_id: str
    role: str
    content: str
    created_at: datetime

