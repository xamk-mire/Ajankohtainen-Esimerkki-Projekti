"""AI_PROVIDER selects Ollama or the cloud stub."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services.ai.cloud import CloudProvider
from app.services.ai.factory import UnknownAIProvider, build_ai_provider, get_ai_provider
from app.services.ai.ollama import OllamaProvider


def test_factory_returns_ollama_by_default() -> None:
    provider = build_ai_provider(Settings())
    assert isinstance(provider, OllamaProvider)


def test_factory_returns_the_cloud_stub() -> None:
    provider = build_ai_provider(Settings(ai_provider="cloud"))
    assert isinstance(provider, CloudProvider)


def test_unknown_provider_fails_when_settings_load() -> None:
    with pytest.raises(ValidationError, match="ollama"):
        Settings(ai_provider="vendor")


def test_unknown_provider_fails_in_the_factory() -> None:
    settings = Settings.model_construct(ai_provider="vendor")
    with pytest.raises(UnknownAIProvider, match="ollama"):
        build_ai_provider(settings)


def test_dependency_reads_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.services.ai.factory.get_settings",
        lambda: Settings(ai_provider="cloud"),
    )
    assert isinstance(get_ai_provider(), CloudProvider)


def test_env_example_lists_provider_keys() -> None:
    example = Path(__file__).resolve().parents[2] / ".env.example"
    text = example.read_text(encoding="utf-8")
    for key in ("AI_PROVIDER", "OLLAMA_BASE_URL", "OLLAMA_MODEL"):
        assert key in text
