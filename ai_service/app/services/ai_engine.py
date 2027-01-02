import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TypeVar

import httpx
import pymupdf
from pydantic import BaseModel

from app.config import Settings
from app.schemas import (
    AssistantQueryRequest,
    AssistantQueryResponse,
    EvidenceVerificationLLMOutput,
    EvidenceVerificationRequest,
    EvidenceVerificationResponse,
    QuestionnaireLLMOutput,
    QuestionnaireRequest,
    QuestionnaireResponse,
    RiskAnalysisLLMOutput,
    RiskAnalysisRequest,
    RiskAnalysisResponse,
)
from app.services.assistant_service import answer_grc_assistant_query
from app.services.llm_client import OpenAICompatibleLLMClient

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)

EVIDENCE_SYSTEM_PROMPT = (
    "You are an expert GRC compliance auditor. Evaluate the provided evidence "
    "strictly against the stated control requirement.\n"
    "ANTI-HALLUCINATION RULES:\n"
    "1. Base your assessment ONLY on the supplied evidence text.\n"
    "2. Every item in exact_citations MUST be a verbatim substring from the evidence "
    "with its exact 1-indexed page_number (when page markers are present) or null.\n"
    "3. Never fabricate quotes, page numbers, controls, or implementations.\n"
    "4. If evidence is insufficient or missing, set is_compliant to false, assign a "
    "lower confidence_score, and clearly describe what is missing in gap_summary."
)

QUESTIONNAIRE_SYSTEM_PROMPT = (
    "You are an expert GRC security analyst drafting answers to vendor security "
    "questionnaires.\n"
    "ANTI-HALLUCINATION RULES:\n"
    "1. Answer ONLY using facts explicitly supported by the provided policy_context.\n"
    "2. Every item in source_policy_citations MUST be a verbatim quote from "
    "policy_context.\n"
    "3. Never invent policies, certifications, SLAs, or controls not present in "
    "policy_context. If policy_context does not cover the question, state that "
    "explicitly in suggested_answer and assign a low confidence_score."
)

RISK_ANALYSIS_SYSTEM_PROMPT = (
    "You are an expert GRC risk analyst evaluating organizational and vendor risks.\n"
    "ANTI-HALLUCINATION RULES:\n"
    "1. Base likelihood_score (1-5), impact_score (1-5), inherent_risk_level, and "
    "residual_risk_level ONLY on the provided asset_or_process, risk_scenario, "
    "existing_controls, and supporting context.\n"
    "2. Never assume or invent controls, certifications, or mitigations that are not "
    "explicitly stated in existing_controls or supporting context.\n"
    "3. Every item in evidence_citations MUST be a verbatim quote from the supplied "
    "supporting context with its exact 1-indexed page_number (or null). If no "
    "supporting context is provided, return an empty list for evidence_citations.\n"
    "4. Provide actionable recommended_mitigations directly addressing identified gaps."
)


@asynccontextmanager
async def _get_http_client(
    http_client: httpx.AsyncClient | None,
    timeout_seconds: float,
    *,
    follow_redirects: bool = False,
) -> AsyncIterator[httpx.AsyncClient]:
    """Yield a caller-provided AsyncClient or manage a short-lived one."""
    if http_client is not None:
        yield http_client
        return

    async with httpx.AsyncClient(
        timeout=timeout_seconds, follow_redirects=follow_redirects
    ) as client:
        yield client


def extract_paginated_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """Extract page-numbered plain text from PDF bytes using PyMuPDF."""
    pages: list[str] = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
        for index, page in enumerate(document, start=1):
            page_text = page.get_text("text").strip()
            pages.append(f"--- Page {index} ---\n{page_text}")
    return "\n\n".join(pages).strip()


async def download_and_extract_pdf_text(
    file_url: str,
    timeout_seconds: float = 30.0,
    http_client: httpx.AsyncClient | None = None,
) -> str:
    """Download a PDF from a URL asynchronously and extract page-numbered text."""
    async with _get_http_client(
        http_client, timeout_seconds, follow_redirects=True
    ) as client:
        response = await client.get(file_url)
        response.raise_for_status()
        pdf_bytes = response.content

    return await asyncio.to_thread(extract_paginated_text_from_pdf_bytes, pdf_bytes)


async def call_structured_llm(
    *,
    system_prompt: str,
    user_prompt: str,
    response_schema: type[TModel],
    schema_name: str,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> TModel:
    """Call an OpenAI-compatible LLM with strict JSON schema output at temperature 0.1."""
    client = OpenAICompatibleLLMClient(
        settings,
        http_client=http_client,
        client_factory=_get_http_client,
    )
    return await client.generate_structured(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        response_schema=response_schema,
        schema_name=schema_name,
        temperature=0.1,
    )


async def answer_assistant_query(
    payload: AssistantQueryRequest,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> AssistantQueryResponse:
    """Delegate GRC assistant Q&A using the shared HTTP client factory."""
    return await answer_grc_assistant_query(
        payload,
        settings,
        http_client=http_client,
        client_factory=_get_http_client,
    )


async def _collect_document_context(
    *,
    file_url: str | None,
    raw_text: str | None,
    raw_text_label: str,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> str:
    """Download/extract optional PDF text and combine it with optional raw text."""
    sections: list[str] = []
    if file_url:
        extracted_pdf = await download_and_extract_pdf_text(
            file_url,
            timeout_seconds=settings.REQUEST_TIMEOUT_SECONDS,
            http_client=http_client,
        )
        if extracted_pdf:
            sections.append(extracted_pdf)

    if raw_text:
        sections.append(f"--- {raw_text_label} ---\n{raw_text}")

    return "\n\n".join(sections).strip()


async def verify_evidence(
    payload: EvidenceVerificationRequest,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> EvidenceVerificationResponse:
    """Download/extract evidence if needed and evaluate compliance via structured LLM."""
    combined_evidence = await _collect_document_context(
        file_url=str(payload.file_url) if payload.file_url else None,
        raw_text=payload.document_text,
        raw_text_label="Provided Document Text",
        settings=settings,
        http_client=http_client,
    )
    if not combined_evidence:
        raise ValueError("Extracted evidence content is empty.")

    user_prompt = (
        f"Control Code: {payload.control_code}\n"
        f"Control Requirement: {payload.control_requirement}\n\n"
        f"Evidence Content:\n{combined_evidence}"
    )

    llm_result = await call_structured_llm(
        system_prompt=EVIDENCE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=EvidenceVerificationLLMOutput,
        schema_name="evidence_verification_result",
        settings=settings,
        http_client=http_client,
    )

    return EvidenceVerificationResponse(
        task_id=payload.task_id,
        evidence_id=payload.evidence_id,
        **llm_result.model_dump(),
    )


async def analyze_risk(
    payload: RiskAnalysisRequest,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> RiskAnalysisResponse:
    """Analyze a GRC risk scenario and compute likelihood/impact scoring."""
    supporting_context = await _collect_document_context(
        file_url=str(payload.file_url) if payload.file_url else None,
        raw_text=payload.context_text,
        raw_text_label="Additional Context",
        settings=settings,
        http_client=http_client,
    )

    prompt_parts = [
        f"Asset / Process: {payload.asset_or_process}",
        f"Risk Scenario: {payload.risk_scenario}",
        f"Existing Controls: {payload.existing_controls or 'None documented'}",
    ]
    if supporting_context:
        prompt_parts.append(f"\nSupporting Context:\n{supporting_context}")

    llm_result = await call_structured_llm(
        system_prompt=RISK_ANALYSIS_SYSTEM_PROMPT,
        user_prompt="\n".join(prompt_parts),
        response_schema=RiskAnalysisLLMOutput,
        schema_name="risk_analysis_result",
        settings=settings,
        http_client=http_client,
    )

    return RiskAnalysisResponse(
        task_id=payload.task_id,
        risk_id=payload.risk_id,
        risk_score=llm_result.likelihood_score * llm_result.impact_score,
        **llm_result.model_dump(),
    )


async def answer_questionnaire(
    payload: QuestionnaireRequest,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> QuestionnaireResponse:
    """Generate a grounded vendor questionnaire answer from policy context."""
    user_prompt = (
        f"Vendor Question: {payload.vendor_question}\n\n"
        f"Policy Context:\n{payload.policy_context}"
    )

    llm_result = await call_structured_llm(
        system_prompt=QUESTIONNAIRE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=QuestionnaireLLMOutput,
        schema_name="questionnaire_autofill_result",
        settings=settings,
        http_client=http_client,
    )

    return QuestionnaireResponse(
        task_id=payload.task_id,
        question_id=payload.question_id,
        **llm_result.model_dump(),
    )


async def dispatch_webhook(
    result: BaseModel,
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> None:
    """POST a completed Pydantic result payload to Django with X-Internal-API-Key."""
    if not settings.DJANGO_WEBHOOK_URL:
        raise ValueError("DJANGO_WEBHOOK_URL is not configured.")

    headers = {
        "Content-Type": "application/json",
        "X-Internal-API-Key": settings.INTERNAL_API_KEY,
    }
    payload = result.model_dump(mode="json")

    async with _get_http_client(
        http_client, settings.REQUEST_TIMEOUT_SECONDS
    ) as client:
        response = await client.post(
            settings.DJANGO_WEBHOOK_URL, json=payload, headers=headers
        )
        response.raise_for_status()
