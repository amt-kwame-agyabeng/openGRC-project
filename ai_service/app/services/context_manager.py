from dataclasses import dataclass

from app.config import Settings
from app.schemas import AssistantQueryRequest, ContextDocumentPayload, ConversationTurn


@dataclass(frozen=True)
class PreparedContext:
    """Bounded, normalized context ready for prompt construction and grounding checks."""

    formatted_documents: str
    formatted_history: str
    documents_by_ref: dict[str, ContextDocumentPayload]
    truncated_documents: int


def prepare_assistant_context(
    request: AssistantQueryRequest,
    settings: Settings,
) -> PreparedContext:
    """Apply token/character budgets and scope filtering to documents and chat history."""
    allowed_types = {
        "policies": "policy",
        "controls": "control",
        "risks": "risk",
        "evidence": "evidence",
        "issues": "issue",
        "reports": "report",
    }
    permitted_source_types = {allowed_types[s] for s in request.scope if s in allowed_types}

    remaining_chars = max(1000, settings.MAX_CONTEXT_CHARS)
    doc_blocks: list[str] = []
    documents_by_ref: dict[str, ContextDocumentPayload] = {}
    truncated_documents = 0

    for doc in request.context_documents:
        if doc.source_type not in permitted_source_types:
            continue

        page_attr = f' page="{doc.page_number}"' if doc.page_number is not None else ""
        header = (
            f'<context_document document_ref="{doc.document_ref}" '
            f'source_type="{doc.source_type}" title="{doc.title}"{page_attr}>'
        )
        footer = "</context_document>"
        overhead = len(header) + len(footer) + 2

        if remaining_chars <= overhead + 50:
            truncated_documents += 1
            continue

        text = doc.extracted_text
        max_text_len = remaining_chars - overhead
        if len(text) > max_text_len:
            text = text[:max_text_len].rstrip() + "..."
            truncated_documents += 1

        block = f"{header}\n{text}\n{footer}"
        doc_blocks.append(block)
        documents_by_ref[doc.document_ref] = ContextDocumentPayload(
            document_ref=doc.document_ref,
            title=doc.title,
            source_type=doc.source_type,
            extracted_text=text,
            page_number=doc.page_number,
        )
        remaining_chars -= len(block) + 2

    recent_turns: list[ConversationTurn] = request.conversation_history[
        -settings.MAX_CONVERSATION_TURNS :
    ]
    history_lines = [
        f"{turn.role.upper()}: {turn.content}" for turn in recent_turns
    ]

    return PreparedContext(
        formatted_documents="\n\n".join(doc_blocks),
        formatted_history="\n".join(history_lines),
        documents_by_ref=documents_by_ref,
        truncated_documents=truncated_documents,
    )
