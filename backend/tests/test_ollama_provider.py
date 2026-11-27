"""OllamaProvider sends context to POST /api/generate. No live Ollama here."""

import asyncio
import json

import httpx

from app.core.config import Settings
from app.services.ai.ollama import OllamaProvider


def test_generate_insight_posts_context_to_ollama() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content.decode())
        return httpx.Response(200, json={"response": " Keep the easy days. "})

    settings = Settings(
        ollama_base_url="http://ollama.test",
        ollama_model="demo-model",
    )
    configured = OllamaProvider.from_settings(settings)
    assert configured._base_url == "http://ollama.test"
    assert configured._model == "demo-model"
    provider = OllamaProvider(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )

    insight = asyncio.run(provider.generate_insight({"period": "week", "sessions": 2}))

    body = seen["body"]
    assert isinstance(body, dict)
    assert seen["url"] == "http://ollama.test/api/generate"
    assert body["model"] == "demo-model"
    assert body["stream"] is False
    assert "week" in body["prompt"]
    assert "sessions" in body["prompt"]
    assert insight == {
        "summary": "Keep the easy days.",
        "strengths": [],
        "recommendations": [],
        "caveats": [],
    }
