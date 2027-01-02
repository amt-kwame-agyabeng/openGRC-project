from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

DEFAULT_ADVISORY_NOTE = (
    "AI-generated advisory response only. Human review is required before finalizing GRC decisions."
)


class StrictSchema(BaseModel):
    """Base schema enforcing strict field validation (additionalProperties: false)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class HealthResponse(StrictSchema):
    """Health check response schema."""

    status: str = "ok"
    service: str
    version: str
    skip_webhook: bool
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Citation(StrictSchema):
    """Exact quote and optional page number grounded in the source document."""

    quote: str = Field(..., min_length=1, description="Verbatim quote from the source.")
    page_number: int | None = Field(
        default=None,
        ge=1,
        description="1-indexed page number where the quote appears, if applicable.",
    )


class EvidenceVerificationRequest(StrictSchema):
    """Incoming request from Django to verify compliance evidence against a control."""

    task_id: str = Field(..., min_length=1)
    evidence_id: str = Field(..., min_length=1)
    control_code: str = Field(..., min_length=1)
    control_requirement: str = Field(..., min_length=1)
    file_url: HttpUrl | None = None
    document_text: str | None = None

    @model_validator(mode="after")
    def require_file_url_or_document_text(self) -> "EvidenceVerificationRequest":
        """Ensure at least one evidence source (file_url or document_text) is provided."""
        if not self.file_url and not self.document_text:
            raise ValueError("Either 'file_url' or 'document_text' must be provided.")
        return self


class EvidenceVerificationLLMOutput(StrictSchema):
    """Strict structured output schema enforced on the LLM for evidence verification."""

    is_compliant: bool
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    exact_citations: list[Citation] = Field(default_factory=list)
    gap_summary: str = Field(..., min_length=1)


class EvidenceVerificationResponse(EvidenceVerificationLLMOutput):
    """Final evidence verification result returned synchronously or via webhook."""

    task_id: str
    evidence_id: str


class QuestionnaireRequest(StrictSchema):
    """Incoming request from Django to draft a vendor security questionnaire answer."""

    task_id: str = Field(..., min_length=1)
    question_id: str = Field(..., min_length=1)
    vendor_question: str = Field(..., min_length=1)
    policy_context: str = Field(..., min_length=1)


class QuestionnaireLLMOutput(StrictSchema):
    """Strict structured output schema enforced on the LLM for questionnaire auto-fill."""

    suggested_answer: str = Field(..., min_length=1)
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    source_policy_citations: list[Citation] = Field(default_factory=list)


class QuestionnaireResponse(QuestionnaireLLMOutput):
    """Final questionnaire auto-fill result returned synchronously or via webhook."""

    task_id: str
    question_id: str


RiskLevel = Literal["low", "medium", "high", "critical"]


class RiskAnalysisRequest(StrictSchema):
    """Incoming request from Django to assess a GRC risk scenario."""

    task_id: str = Field(..., min_length=1)
    risk_id: str = Field(..., min_length=1)
    asset_or_process: str = Field(..., min_length=1)
    risk_scenario: str = Field(..., min_length=1)
    existing_controls: str | None = None
    file_url: HttpUrl | None = None
    context_text: str | None = None


class RiskAnalysisLLMOutput(StrictSchema):
    """Strict structured output schema enforced on the LLM for risk analysis."""

    likelihood_score: int = Field(..., ge=1, le=5)
    impact_score: int = Field(..., ge=1, le=5)
    inherent_risk_level: RiskLevel
    residual_risk_level: RiskLevel
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    risk_rationale: str = Field(..., min_length=1)
    recommended_mitigations: list[str] = Field(default_factory=list)
    evidence_citations: list[Citation] = Field(default_factory=list)


class RiskAnalysisResponse(RiskAnalysisLLMOutput):
    """Final risk analysis result returned synchronously or via webhook."""

    task_id: str
    risk_id: str
    risk_score: int = Field(..., ge=1, le=25)


class TaskAcceptedResponse(StrictSchema):
    """Immediate 202 Accepted response returned when SKIP_WEBHOOK is False."""

    status: Literal["accepted"] = "accepted"
    task_id: str
    detail: str = "Task queued for asynchronous processing."


class AuditContextPayload(StrictSchema):
    """Audit context schema aligned with Django openGRC AuditContextSchema."""

    project_type: str = Field(default="Internal Audit", min_length=1)
    project_reference: str = ""
    terminology: dict[str, str] = Field(default_factory=dict)
    risk_rating_scale: list[str] = Field(
        default_factory=lambda: ["Low", "Medium", "High", "Critical"],
        min_length=1,
    )
    testing_round: str = ""
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class ContextDocumentPayload(StrictSchema):
    """Grounded source document or chunk passed by Django or extracted from PDF."""

    document_ref: str = Field(..., min_length=1)
    title: str = ""
    source_type: Literal[
        "policy", "control", "risk", "evidence", "issue", "report"
    ] = "evidence"
    extracted_text: str = Field(..., min_length=1)
    page_number: int | None = Field(default=None, ge=1)


class ConversationTurn(StrictSchema):
    """Single historical conversation turn for multi-turn context."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)


class AssistantQueryRequest(StrictSchema):
    """Request payload for the OpenGRC conversational GRC assistant."""

    task_id: str = Field(..., min_length=1)
    organization_id: str | None = None
    query: str = Field(..., min_length=1, max_length=2000)
    audit_context: AuditContextPayload = Field(default_factory=AuditContextPayload)
    context_documents: list[ContextDocumentPayload] = Field(default_factory=list)
    conversation_history: list[ConversationTurn] = Field(default_factory=list)
    scope: list[
        Literal["policies", "controls", "risks", "evidence", "issues", "reports"]
    ] = Field(
        default_factory=lambda: [
            "policies",
            "controls",
            "risks",
            "evidence",
            "issues",
            "reports",
        ]
    )


class AssistantCitation(StrictSchema):
    """Grounded citation pointing to an authorized OpenGRC document."""

    document_ref: str = Field(..., min_length=1)
    quote: str = Field(..., min_length=1)
    page_number: int | None = Field(default=None, ge=1)


class AssistantLLMOutput(StrictSchema):
    """Strict structured output schema enforced on the LLM for assistant Q&A."""

    status: Literal["answered", "insufficient_context", "out_of_domain"]
    answer: str = Field(..., min_length=1)
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    citations: list[AssistantCitation] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)


class AssistantQueryResponse(AssistantLLMOutput):
    """Final validated assistant response returned synchronously or via webhook."""

    task_id: str
    model_name: str = ""
    advisory_note: str = DEFAULT_ADVISORY_NOTE
