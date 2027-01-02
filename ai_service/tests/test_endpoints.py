import json
from collections.abc import Iterator
from contextlib import asynccontextmanager

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app
from app.services import ai_engine

INTERNAL_KEY = "test-internal-api-key"
WEBHOOK_URL = "http://django.internal/api/webhooks/ai/"
LLM_URL = "https://llm.internal/v1/chat/completions"


def _make_pdf_bytes(pages: list[str]) -> bytes:
    """Create an in-memory multi-page PDF using PyMuPDF for offline testing."""
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_settings(*, skip_webhook: bool = True) -> Settings:
    return Settings(
        INTERNAL_API_KEY=INTERNAL_KEY,
        DJANGO_WEBHOOK_URL=WEBHOOK_URL,
        LLM_API_KEY="test-llm-key",
        LLM_API_BASE_URL=LLM_URL,
        LLM_MODEL="gpt-4o-mini",
        SKIP_WEBHOOK=skip_webhook,
    )


@pytest.fixture
def client_factory() -> Iterator:
    """Provide a TestClient factory that overrides get_settings without touching .env."""
    created: list[TestClient] = []

    def _create(*, skip_webhook: bool = True) -> TestClient:
        settings_override = _make_settings(skip_webhook=skip_webhook)
        app.dependency_overrides[get_settings] = lambda: settings_override
        client = TestClient(app)
        created.append(client)
        return client

    yield _create
    app.dependency_overrides.clear()


def _install_mock_http(monkeypatch: pytest.MonkeyPatch, handler) -> None:
    """Route all ai_engine outbound httpx requests through an offline MockTransport."""
    transport = httpx.MockTransport(handler)

    @asynccontextmanager
    async def _mock_client(*args, **kwargs):
        async with httpx.AsyncClient(transport=transport) as client:
            yield client

    monkeypatch.setattr(ai_engine, "_get_http_client", _mock_client)


def test_health_endpoint(client_factory) -> None:
    client = client_factory(skip_webhook=True)
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["skip_webhook"] is True


def test_internal_api_key_required(client_factory) -> None:
    client = client_factory(skip_webhook=True)
    payload = {
        "task_id": "task-1",
        "evidence_id": "ev-1",
        "control_code": "CC6.1",
        "control_requirement": "Enforce MFA for all privileged access.",
        "document_text": "MFA is enforced.",
    }

    missing = client.post("/v1/verify-evidence", json=payload)
    wrong = client.post(
        "/v1/verify-evidence",
        json=payload,
        headers={"X-Internal-API-Key": "wrong-key"},
    )

    assert missing.status_code == 401
    assert wrong.status_code == 401


def test_verify_evidence_requires_source(client_factory) -> None:
    client = client_factory(skip_webhook=True)
    response = client.post(
        "/v1/verify-evidence",
        headers={"X-Internal-API-Key": INTERNAL_KEY},
        json={
            "task_id": "task-2",
            "evidence_id": "ev-2",
            "control_code": "CC6.1",
            "control_requirement": "Enforce MFA.",
        },
    )

    assert response.status_code == 422


def test_verify_evidence_sync_with_pdf_url(
    client_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf_bytes = _make_pdf_bytes(
        [
            "Access Control Policy Overview",
            "All engineers must authenticate with hardware MFA tokens.",
        ]
    )
    captured_llm_payload: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://files.example.com/policy.pdf":
            return httpx.Response(200, content=pdf_bytes)

        if str(request.url) == LLM_URL:
            captured_llm_payload.update(json.loads(request.content))
            structured_output = {
                "is_compliant": True,
                "confidence_score": 0.96,
                "exact_citations": [
                    {
                        "quote": "All engineers must authenticate with hardware MFA tokens.",
                        "page_number": 2,
                    }
                ],
                "gap_summary": "No compliance gaps identified.",
            }
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": json.dumps(structured_output)}}
                    ]
                },
            )

        raise AssertionError(f"Unexpected HTTP call to {request.url}")

    _install_mock_http(monkeypatch, handler)
    client = client_factory(skip_webhook=True)

    response = client.post(
        "/v1/verify-evidence",
        headers={"X-Internal-API-Key": INTERNAL_KEY},
        json={
            "task_id": "task-pdf-1",
            "evidence_id": "ev-pdf-1",
            "control_code": "CC6.1",
            "control_requirement": "Enforce MFA for engineers.",
            "file_url": "https://files.example.com/policy.pdf",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["task_id"] == "task-pdf-1"
    assert body["evidence_id"] == "ev-pdf-1"
    assert body["is_compliant"] is True
    assert body["confidence_score"] == pytest.approx(0.96)
    assert body["exact_citations"][0]["page_number"] == 2

    # Verify temperature, structured output schema, and page-numbered PDF text
    assert captured_llm_payload["temperature"] == 0.1
    assert captured_llm_payload["response_format"]["type"] == "json_schema"
    user_message = captured_llm_payload["messages"][1]["content"]
    assert "--- Page 1 ---" in user_message
    assert "--- Page 2 ---" in user_message
    assert "hardware MFA tokens" in user_message


def test_verify_evidence_async_webhook(
    client_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    webhook_calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == LLM_URL:
            structured_output = {
                "is_compliant": False,
                "confidence_score": 0.4,
                "exact_citations": [],
                "gap_summary": "No MFA evidence found in supplied text.",
            }
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": json.dumps(structured_output)}}
                    ]
                },
            )

        if str(request.url) == WEBHOOK_URL:
            webhook_calls.append(request)
            return httpx.Response(200, json={"received": True})

        raise AssertionError(f"Unexpected HTTP call to {request.url}")

    _install_mock_http(monkeypatch, handler)
    client = client_factory(skip_webhook=False)

    response = client.post(
        "/v1/verify-evidence",
        headers={"X-Internal-API-Key": INTERNAL_KEY},
        json={
            "task_id": "task-async-1",
            "evidence_id": "ev-async-1",
            "control_code": "CC6.1",
            "control_requirement": "Enforce MFA.",
            "document_text": "Passwords must be at least 12 characters.",
        },
    )

    assert response.status_code == 202
    assert response.json()["status"] == "accepted"
    assert response.json()["task_id"] == "task-async-1"

    assert len(webhook_calls) == 1
    webhook_req = webhook_calls[0]
    assert webhook_req.headers["X-Internal-API-Key"] == INTERNAL_KEY
    webhook_body = json.loads(webhook_req.content)
    assert webhook_body["task_id"] == "task-async-1"
    assert webhook_body["evidence_id"] == "ev-async-1"
    assert webhook_body["is_compliant"] is False


def test_answer_questionnaire_sync(
    client_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == LLM_URL
        structured_output = {
            "suggested_answer": "Yes, customer data is encrypted at rest using AES-256.",
            "confidence_score": 0.92,
            "source_policy_citations": [
                {
                    "quote": "All production databases use AES-256 encryption at rest.",
                    "page_number": None,
                }
            ],
        }
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": json.dumps(structured_output)}}
                ]
            },
        )

    _install_mock_http(monkeypatch, handler)
    client = client_factory(skip_webhook=True)

    response = client.post(
        "/v1/answer-questionnaire",
        headers={"X-Internal-API-Key": INTERNAL_KEY},
        json={
            "task_id": "q-task-1",
            "question_id": "q-101",
            "vendor_question": "Do you encrypt customer data at rest?",
            "policy_context": "All production databases use AES-256 encryption at rest.",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["task_id"] == "q-task-1"
    assert body["question_id"] == "q-101"
    assert "AES-256" in body["suggested_answer"]
    assert body["confidence_score"] == pytest.approx(0.92)
    assert len(body["source_policy_citations"]) == 1


def test_answer_questionnaire_async_webhook(
    client_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    webhook_calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == LLM_URL:
            structured_output = {
                "suggested_answer": "Policy context does not specify an RTO.",
                "confidence_score": 0.25,
                "source_policy_citations": [],
            }
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": json.dumps(structured_output)}}
                    ]
                },
            )

        if str(request.url) == WEBHOOK_URL:
            webhook_calls.append(request)
            return httpx.Response(200, json={"received": True})

        raise AssertionError(f"Unexpected HTTP call to {request.url}")

    _install_mock_http(monkeypatch, handler)
    client = client_factory(skip_webhook=False)

    response = client.post(
        "/v1/answer-questionnaire",
        headers={"X-Internal-API-Key": INTERNAL_KEY},
        json={
            "task_id": "q-task-2",
            "question_id": "q-202",
            "vendor_question": "What is your Recovery Time Objective (RTO)?",
            "policy_context": "Backups are taken daily.",
        },
    )

    assert response.status_code == 202
    assert len(webhook_calls) == 1
    assert webhook_calls[0].headers["X-Internal-API-Key"] == INTERNAL_KEY
    webhook_body = json.loads(webhook_calls[0].content)
    assert webhook_body["task_id"] == "q-task-2"
    assert webhook_body["question_id"] == "q-202"
    assert webhook_body["confidence_score"] == pytest.approx(0.25)


def test_analyze_risk_sync_with_pdf_context(
    client_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf_bytes = _make_pdf_bytes(
        ["Vendor SOC2 Report: Quarterly penetration testing is performed."]
    )
    captured_llm_payload: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://files.example.com/soc2.pdf":
            return httpx.Response(200, content=pdf_bytes)

        if str(request.url) == LLM_URL:
            captured_llm_payload.update(json.loads(request.content))
            structured_output = {
                "likelihood_score": 2,
                "impact_score": 4,
                "inherent_risk_level": "high",
                "residual_risk_level": "medium",
                "confidence_score": 0.88,
                "risk_rationale": "Quarterly penetration testing reduces likelihood, though S3 data remains high impact.",
                "recommended_mitigations": [
                    "Enable automated bucket policy drift alerting."
                ],
                "evidence_citations": [
                    {
                        "quote": "Quarterly penetration testing is performed.",
                        "page_number": 1,
                    }
                ],
            }
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": json.dumps(structured_output)}}
                    ]
                },
            )

        raise AssertionError(f"Unexpected HTTP call to {request.url}")

    _install_mock_http(monkeypatch, handler)
    client = client_factory(skip_webhook=True)

    response = client.post(
        "/v1/analyze-risk",
        headers={"X-Internal-API-Key": INTERNAL_KEY},
        json={
            "task_id": "risk-task-1",
            "risk_id": "risk-42",
            "asset_or_process": "Production Customer S3 Storage",
            "risk_scenario": "Unauthorized public exposure of customer backups.",
            "existing_controls": "Bucket public access block enabled.",
            "file_url": "https://files.example.com/soc2.pdf",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["task_id"] == "risk-task-1"
    assert body["risk_id"] == "risk-42"
    assert body["likelihood_score"] == 2
    assert body["impact_score"] == 4
    assert body["risk_score"] == 8
    assert body["residual_risk_level"] == "medium"
    assert captured_llm_payload["temperature"] == 0.1
    assert captured_llm_payload["response_format"]["type"] == "json_schema"
    assert "--- Page 1 ---" in captured_llm_payload["messages"][1]["content"]


def test_analyze_risk_async_webhook(
    client_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    webhook_calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == LLM_URL:
            structured_output = {
                "likelihood_score": 4,
                "impact_score": 5,
                "inherent_risk_level": "critical",
                "residual_risk_level": "high",
                "confidence_score": 0.9,
                "risk_rationale": "No MFA documented on admin portal.",
                "recommended_mitigations": ["Enforce phishing-resistant MFA."],
                "evidence_citations": [],
            }
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": json.dumps(structured_output)}}
                    ]
                },
            )

        if str(request.url) == WEBHOOK_URL:
            webhook_calls.append(request)
            return httpx.Response(200, json={"received": True})

        raise AssertionError(f"Unexpected HTTP call to {request.url}")

    _install_mock_http(monkeypatch, handler)
    client = client_factory(skip_webhook=False)

    response = client.post(
        "/v1/analyze-risk",
        headers={"X-Internal-API-Key": INTERNAL_KEY},
        json={
            "task_id": "risk-task-2",
            "risk_id": "risk-99",
            "asset_or_process": "Admin Portal",
            "risk_scenario": "Credential stuffing against privileged accounts.",
        },
    )

    assert response.status_code == 202
    assert len(webhook_calls) == 1
    assert webhook_calls[0].headers["X-Internal-API-Key"] == INTERNAL_KEY
    webhook_body = json.loads(webhook_calls[0].content)
    assert webhook_body["task_id"] == "risk-task-2"
    assert webhook_body["risk_id"] == "risk-99"
    assert webhook_body["risk_score"] == 20
    assert webhook_body["residual_risk_level"] == "high"
