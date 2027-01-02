import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Response, status
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.core.exceptions import (
    AIProviderConfigError,
    AIProviderDisabledError,
    AIProviderRequestError,
    AIProviderTimeoutError,
    AIResponseValidationError,
)
from app.schemas import (
    AssistantQueryRequest,
    AssistantQueryResponse,
    EvidenceVerificationRequest,
    EvidenceVerificationResponse,
    HealthResponse,
    QuestionnaireRequest,
    QuestionnaireResponse,
    RiskAnalysisRequest,
    RiskAnalysisResponse,
    TaskAcceptedResponse,
)
from app.security import verify_internal_api_key
from app.services.ai_engine import (
    analyze_risk,
    answer_assistant_query,
    answer_questionnaire,
    dispatch_webhook,
    verify_evidence,
)

logger = logging.getLogger(__name__)

TRequest = TypeVar("TRequest", bound=BaseModel)
TResponse = TypeVar("TResponse", bound=BaseModel)

settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
)


async def _run_and_dispatch(
    task_id: str,
    worker: Callable[[TRequest, Settings], Awaitable[TResponse]],
    payload: TRequest,
    current_settings: Settings,
) -> None:
    """Execute an AI task in the background and POST the result to Django."""
    try:
        result = await worker(payload, current_settings)
        await dispatch_webhook(result, current_settings)
    except Exception:
        logger.exception("Background AI task %s failed.", task_id)


async def _handle_task_request(
    *,
    task_id: str,
    payload: TRequest,
    worker: Callable[[TRequest, Settings], Awaitable[TResponse]],
    background_tasks: BackgroundTasks,
    response: Response,
    current_settings: Settings,
) -> TResponse | TaskAcceptedResponse:
    """Run synchronously when SKIP_WEBHOOK=True, or enqueue and return 202 otherwise."""
    if not current_settings.SKIP_WEBHOOK:
        background_tasks.add_task(
            _run_and_dispatch, task_id, worker, payload, current_settings
        )
        response.status_code = status.HTTP_202_ACCEPTED
        return TaskAcceptedResponse(task_id=task_id)

    try:
        return await worker(payload, current_settings)
    except (AIProviderDisabledError, AIProviderConfigError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except AIProviderTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=str(exc),
        ) from exc
    except (AIProviderRequestError, AIResponseValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Upstream service returned {exc.response.status_code}.",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Upstream network error: {exc}",
        ) from exc


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check(
    current_settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Unauthenticated liveness/readiness endpoint for local and container health checks."""
    return HealthResponse(
        status="ok",
        service=current_settings.APP_NAME,
        version=current_settings.APP_VERSION,
        skip_webhook=current_settings.SKIP_WEBHOOK,
    )


@app.post(
    "/v1/verify-evidence",
    response_model=EvidenceVerificationResponse | TaskAcceptedResponse,
    responses={
        200: {"model": EvidenceVerificationResponse},
        202: {"model": TaskAcceptedResponse},
    },
    dependencies=[Depends(verify_internal_api_key)],
    tags=["OpenGRC AI"],
)
async def verify_evidence_endpoint(
    payload: EvidenceVerificationRequest,
    background_tasks: BackgroundTasks,
    response: Response,
    current_settings: Settings = Depends(get_settings),
) -> EvidenceVerificationResponse | TaskAcceptedResponse:
    """Evaluate compliance evidence against a GRC control requirement."""
    return await _handle_task_request(
        task_id=payload.task_id,
        payload=payload,
        worker=verify_evidence,
        background_tasks=background_tasks,
        response=response,
        current_settings=current_settings,
    )


@app.post(
    "/v1/answer-questionnaire",
    response_model=QuestionnaireResponse | TaskAcceptedResponse,
    responses={
        200: {"model": QuestionnaireResponse},
        202: {"model": TaskAcceptedResponse},
    },
    dependencies=[Depends(verify_internal_api_key)],
    tags=["OpenGRC AI"],
)
async def answer_questionnaire_endpoint(
    payload: QuestionnaireRequest,
    background_tasks: BackgroundTasks,
    response: Response,
    current_settings: Settings = Depends(get_settings),
) -> QuestionnaireResponse | TaskAcceptedResponse:
    """Draft a grounded answer to a vendor security questionnaire item."""
    return await _handle_task_request(
        task_id=payload.task_id,
        payload=payload,
        worker=answer_questionnaire,
        background_tasks=background_tasks,
        response=response,
        current_settings=current_settings,
    )


@app.post(
    "/v1/analyze-risk",
    response_model=RiskAnalysisResponse | TaskAcceptedResponse,
    responses={
        200: {"model": RiskAnalysisResponse},
        202: {"model": TaskAcceptedResponse},
    },
    dependencies=[Depends(verify_internal_api_key)],
    tags=["OpenGRC AI"],
)
async def analyze_risk_endpoint(
    payload: RiskAnalysisRequest,
    background_tasks: BackgroundTasks,
    response: Response,
    current_settings: Settings = Depends(get_settings),
) -> RiskAnalysisResponse | TaskAcceptedResponse:
    """Assess risk likelihood, impact, residual level, and mitigations."""
    return await _handle_task_request(
        task_id=payload.task_id,
        payload=payload,
        worker=analyze_risk,
        background_tasks=background_tasks,
        response=response,
        current_settings=current_settings,
    )


@app.post(
    "/v1/assistant/ask",
    response_model=AssistantQueryResponse | TaskAcceptedResponse,
    responses={
        200: {"model": AssistantQueryResponse},
        202: {"model": TaskAcceptedResponse},
    },
    dependencies=[Depends(verify_internal_api_key)],
    tags=["OpenGRC Assistant"],
)
async def ask_assistant_endpoint(
    payload: AssistantQueryRequest,
    background_tasks: BackgroundTasks,
    response: Response,
    current_settings: Settings = Depends(get_settings),
) -> AssistantQueryResponse | TaskAcceptedResponse:
    """Answer openGRC GRC questions strictly from authorized context."""
    return await _handle_task_request(
        task_id=payload.task_id,
        payload=payload,
        worker=answer_assistant_query,
        background_tasks=background_tasks,
        response=response,
        current_settings=current_settings,
    )
