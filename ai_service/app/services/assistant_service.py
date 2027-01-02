import httpx

from app.config import Settings
from app.prompts.assistant_prompts import build_assistant_prompt
from app.schemas import AssistantLLMOutput, AssistantQueryRequest, AssistantQueryResponse
from app.services.context_manager import prepare_assistant_context
from app.services.domain_validator import screen_query_domain
from app.services.llm_client import ClientFactory, OpenAICompatibleLLMClient
from app.services.response_processor import process_and_validate_assistant_response


async def answer_grc_assistant_query(
    payload: AssistantQueryRequest,
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
    client_factory: ClientFactory | None = None,
) -> AssistantQueryResponse:
    """Orchestrate domain screening, context budgeting, LLM call, and grounding checks."""
    refusal = screen_query_domain(payload)
    if refusal is not None:
        return refusal

    prepared = prepare_assistant_context(payload, settings)
    prompt = build_assistant_prompt(
        payload,
        formatted_documents=prepared.formatted_documents,
        formatted_history=prepared.formatted_history,
    )

    llm_client = OpenAICompatibleLLMClient(
        settings,
        http_client=http_client,
        client_factory=client_factory,
    )
    llm_output = await llm_client.generate_structured(
        system_prompt=prompt.system,
        user_prompt=prompt.user,
        response_schema=AssistantLLMOutput,
        schema_name="opengrc_assistant_response",
        temperature=0.1,
    )

    return process_and_validate_assistant_response(
        task_id=payload.task_id,
        model_name=settings.LLM_MODEL,
        llm_output=llm_output,
        documents_by_ref=prepared.documents_by_ref,
    )
