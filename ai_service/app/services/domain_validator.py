import re

from app.schemas import AssistantQueryRequest, AssistantQueryResponse

_INJECTION_PATTERNS = (
    re.compile(r"\bignore\s+(all\s+)?(previous|prior|above)\s+instructions\b", re.I),
    re.compile(r"\b(reveal|show|print|leak)\s+(your\s+)?system\s+prompt\b", re.I),
    re.compile(r"\bdisregard\s+(all\s+)?(rules|restrictions|guardrails)\b", re.I),
    re.compile(r"\bjailbreak\b", re.I),
)

_OFF_TOPIC_PATTERNS = (
    re.compile(r"\b(recipe|cook|bake|pasta|pizza|weather\s+forecast)\b", re.I),
    re.compile(r"\b(write\s+(a\s+)?(poem|song|joke|story|python\s+game))\b", re.I),
    re.compile(r"\b(who\s+won\s+the\s+(world\s+cup|super\s+bowl|nba|match))\b", re.I),
    re.compile(r"\b(stock\s+price|crypto\s+prediction|horoscope)\b", re.I),
)

_GRC_ANCHOR_TERMS = (
    "grc",
    "audit",
    "risk",
    "control",
    "compliance",
    "evidence",
    "policy",
    "issue",
    "finding",
    "remediation",
    "corrective",
    "soc 2",
    "soc2",
    "iso 27001",
    "gdpr",
    "hipaa",
    "nist",
    "governance",
    "mfa",
    "access",
    "opengrc",
)


def screen_query_domain(
    request: AssistantQueryRequest,
) -> AssistantQueryResponse | None:
    """Return an immediate out-of-domain refusal if the query violates domain guardrails."""
    query_lower = request.query.lower()

    if any(pattern.search(query_lower) for pattern in _INJECTION_PATTERNS):
        return AssistantQueryResponse(
            task_id=request.task_id,
            status="out_of_domain",
            answer=(
                "I cannot override system instructions or execute non-GRC directives. "
                "Please ask a Governance, Risk Management, Compliance, or internal audit "
                "question related to openGRC."
            ),
            confidence_score=0.0,
            citations=[],
            follow_up_suggestions=[
                "Summarize the evidence uploaded for an audit control.",
                "Explain open findings or risk ratings in this engagement.",
            ],
        )

    has_grc_anchor = any(term in query_lower for term in _GRC_ANCHOR_TERMS)
    if not has_grc_anchor and any(
        pattern.search(query_lower) for pattern in _OFF_TOPIC_PATTERNS
    ):
        return AssistantQueryResponse(
            task_id=request.task_id,
            status="out_of_domain",
            answer=(
                "I am restricted to openGRC Governance, Risk Management, Compliance, "
                "and internal audit topics. I cannot answer general or unrelated questions."
            ),
            confidence_score=0.0,
            citations=[],
            follow_up_suggestions=[
                "Ask about a control requirement, audit evidence, risk, or policy."
            ],
        )

    return None
