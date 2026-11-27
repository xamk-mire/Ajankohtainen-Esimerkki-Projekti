"""Cloud ``AIProvider`` stub.

This class matches the protocol and then refuses the call. It does not invent
coaching text and it does not contact a paid API.

A future configuration may read these environment variables by name only:

- ``CLOUD_AI_API_KEY``
- ``CLOUD_AI_BASE_URL``
- ``CLOUD_AI_MODEL``

Those names are not loaded here. No secret belongs in source. Selecting this
provider from ``AI_PROVIDER`` is separate.
"""

from typing import Any

from app.services.ai.base import Insight


class CloudProviderNotConfigured(RuntimeError):
    """The cloud provider was asked for an insight before it was configured."""


class CloudProvider:
    """Honest stand-in for a future cloud model client."""

    async def generate_insight(self, context: dict[str, Any]) -> Insight:
        """Refuse the request. ``context`` is not sent anywhere."""
        del context
        raise CloudProviderNotConfigured(
            "Cloud provider is not configured. No cloud API was called."
        )
