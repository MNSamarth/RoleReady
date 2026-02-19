class DomainError(Exception):
    """Business logic violation (422)."""


class InfraError(Exception):
    """Database or storage failure (500)."""


class ExternalServiceError(Exception):
    """External service (Gemini, Ollama) failure (502)."""


class ValidationError(Exception):
    """Input validation failure (400)."""
