"""Choose an ``AIProvider`` from ``AI_PROVIDER``.

``ollama`` is the default and uses the local runtime. ``cloud`` returns the
stub that is not configured. Any other value fails immediately. Routers inject
``get_ai_provider`` with FastAPI ``Depends``; this module does not define a route.
"""

from app.core.config import Settings, get_settings
from app.services.ai.base import AIProvider
from app.services.ai.cloud import CloudProvider
from app.services.ai.ollama import OllamaProvider


class UnknownAIProvider(ValueError):
    """``AI_PROVIDER`` is not ``ollama`` or ``cloud``."""


def build_ai_provider(settings: Settings) -> AIProvider:
    """Return the provider named by ``settings.ai_provider``."""
    name = settings.ai_provider.strip().lower()
    if name == "ollama":
        return OllamaProvider.from_settings(settings)
    if name == "cloud":
        return CloudProvider()
    raise UnknownAIProvider(
        f"Unknown AI_PROVIDER {settings.ai_provider!r}. Use 'ollama' or 'cloud'."
    )


def get_ai_provider() -> AIProvider:
    """FastAPI dependency. Tests can override this without calling a model."""
    return build_ai_provider(get_settings())
