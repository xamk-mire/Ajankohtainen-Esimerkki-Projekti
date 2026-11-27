"""Ollama implementation of ``AIProvider``.

This class calls ``POST /api/generate`` with ``stream: false``. Chat is not
used. The prompt is the context dict as JSON, plus a short instruction to use
only that pack. The model text is returned in ``summary``. Splitting it into
``strengths``, ``recommendations``, and ``caveats`` comes later. The HTTP
timeout is 60 seconds; mapping timeouts to an API error comes later too.
"""

import json
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.services.ai.base import Insight

_GENERATE_PATH = "/api/generate"
_DEFAULT_TIMEOUT_SECONDS = 60.0


def prompt_from_context(context: dict[str, Any]) -> str:
    """Instruction plus the context pack. The pack is the only training log."""
    packed = json.dumps(context, default=str, indent=2, sort_keys=True)
    return (
        "You are a coach reading one member's training log. "
        "Use only the context below. Reply briefly.\n\n"
        f"{packed}"
    )


class OllamaProvider:
    """Local Ollama client. Reads the base URL and model it is given.

    Construct it with ``from_settings`` so ``OLLAMA_BASE_URL`` and
    ``OLLAMA_MODEL`` come from the environment. Do not put a model name on
    the call site.
    """

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_seconds: float = _DEFAULT_TIMEOUT_SECONDS,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout_seconds
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "OllamaProvider":
        current = get_settings() if settings is None else settings
        return cls(base_url=current.ollama_base_url, model=current.ollama_model)

    async def generate_insight(self, context: dict[str, Any]) -> Insight:
        """Send ``context`` to ``POST /api/generate`` and return its text."""
        if not self._model.strip():
            raise ValueError("OLLAMA_MODEL is empty")
        payload = {
            "model": self._model,
            "prompt": prompt_from_context(context),
            "stream": False,
        }
        url = f"{self._base_url}{_GENERATE_PATH}"
        if self._client is None:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(url, json=payload)
        else:
            response = await self._client.post(url, json=payload)
        response.raise_for_status()
        text = response.json().get("response")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Ollama generate returned no response text")
        return {
            "summary": text.strip(),
            "strengths": [],
            "recommendations": [],
            "caveats": [],
        }
