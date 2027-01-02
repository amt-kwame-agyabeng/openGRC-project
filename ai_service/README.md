# OpenGRC AI Microservice (`ai_service`)

Isolated FastAPI AI service for the OpenGRC platform, designed to integrate with the Django backend over `X-Internal-API-Key` authentication and optional asynchronous webhook callbacks.

## Module Structure

```text
ai_service/
├── app/
│   ├── core/
│   │   └── exceptions.py         # Typed provider, validation, and domain errors
│   ├── prompts/
│   │   └── assistant_prompts.py  # GRC-restricted system prompt & context prompt builder
│   ├── services/
│   │   ├── ai_engine.py          # PDF extraction, evidence/risk/questionnaire workflows
│   │   ├── assistant_service.py  # Orchestrator for GRC Assistant Q&A
│   │   ├── context_manager.py    # Scope filtering, token/char budgets, chat windowing
│   │   ├── domain_validator.py   # Prompt-injection & out-of-domain pre-screening
│   │   ├── llm_client.py         # Reusable async OpenAI-compatible client (timeouts/retries)
│   │   └── response_processor.py # Citation grounding & approval-claim verification
│   ├── config.py                 # pydantic-settings configuration
│   ├── main.py                   # FastAPI app (/health, /v1/*)
│   ├── schemas.py                # Strict Pydantic v2 request/response contracts
│   └── security.py               # Constant-time X-Internal-API-Key header dependency
├── tests/
│   ├── conftest.py
│   ├── test_assistant.py         # Offline tests for GRC assistant, failures & guardrails
│   └── test_endpoints.py         # Offline tests for evidence, questionnaire & risk APIs
├── .env.example
├── Dockerfile
└── requirements.txt
```

## Configuration

Copy `.env.example` to `.env` and set your secrets in environment variables (never commit `.env`):

- `AI_ENABLED`: `true` / `false` kill switch (`503` when disabled).
- `INTERNAL_API_KEY`: Shared secret verified via `X-Internal-API-Key`.
- `LLM_API_KEY`, `LLM_API_BASE_URL`, `LLM_MODEL`: Works with OpenAI, Groq (`https://api.groq.com/openai/v1/chat/completions` with `LLM_RESPONSE_FORMAT_MODE=json_object`), Gemini OpenAI-compat, or local `vLLM`.
- `SKIP_WEBHOOK`: `true` returns `200 OK` synchronously for Swagger (`/docs`); `false` returns `202 Accepted` and `POST`s results to `DJANGO_WEBHOOK_URL`.

## Running Locally & Testing

```powershell
cd ai_service
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8001
```

Run the offline test suite:

```powershell
cd ai_service
pytest -v
```
