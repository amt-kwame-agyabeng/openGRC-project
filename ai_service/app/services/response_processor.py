from app.schemas import (
    AssistantCitation,
    AssistantLLMOutput,
    AssistantQueryResponse,
    ContextDocumentPayload,
    DEFAULT_ADVISORY_NOTE,
)

_APPROVAL_TERMS = ("approved", "signed off", "sign-off", "authorized", "closed")


def process_and_validate_assistant_response(
    *,
    task_id: str,
    model_name: str,
    llm_output: AssistantLLMOutput,
    documents_by_ref: dict[str, ContextDocumentPayload],
) -> AssistantQueryResponse:
    """Verify citation grounding and guard against unsupported approval claims."""
    grounded_citations: list[AssistantCitation] = []
    ungrounded_detected = False

    for citation in llm_output.citations:
        doc = documents_by_ref.get(citation.document_ref)
        if doc is None:
            ungrounded_detected = True
            continue
        if citation.quote.lower() not in doc.extracted_text.lower():
            ungrounded_detected = True
            continue
        grounded_citations.append(citation)

    status = llm_output.status
    answer = llm_output.answer
    confidence = llm_output.confidence_score

    evidence_blob = " ".join(
        doc.extracted_text.lower() for doc in documents_by_ref.values()
    )
    answer_lower = answer.lower()

    if status == "answered":
        if ungrounded_detected and not grounded_citations:
            status = "insufficient_context"
            confidence = min(confidence, 0.25)
            answer = (
                "Insufficient verified evidence in the supplied openGRC documents to "
                "confirm this answer with grounded citations."
            )
        elif documents_by_ref and any(
            term in answer_lower and term not in evidence_blob
            for term in _APPROVAL_TERMS
        ):
            status = "insufficient_context"
            confidence = min(confidence, 0.3)
            answer = (
                f"{answer}\n\n[Grounding Check]: Unverified approval or closure status "
                "was not found verbatim in the supplied documents."
            )

    return AssistantQueryResponse(
        task_id=task_id,
        status=status,
        answer=answer,
        confidence_score=confidence,
        citations=grounded_citations,
        follow_up_suggestions=llm_output.follow_up_suggestions,
        model_name=model_name,
        advisory_note=DEFAULT_ADVISORY_NOTE,
    )
