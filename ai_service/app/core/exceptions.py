class AIError(Exception):
    """Base exception for OpenGRC AI service errors."""


class AIProviderDisabledError(AIError):
    """Raised when AI features are disabled via AI_ENABLED=False."""


class AIProviderConfigError(AIError):
    """Raised when required LLM credentials or settings are missing."""


class AIProviderTimeoutError(AIError):
    """Raised when the upstream LLM provider times out."""


class AIProviderRequestError(AIError):
    """Raised when the upstream LLM provider returns an HTTP or network failure."""


class AIResponseValidationError(AIError):
    """Raised when LLM output fails JSON or Pydantic schema validation."""


class OutOfDomainQueryError(AIError):
    """Raised when a query violates OpenGRC domain or prompt-safety rules."""


class InvalidContextError(AIError):
    """Raised when supplied context or evidence payload is invalid."""
