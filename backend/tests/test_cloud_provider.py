"""CloudProvider fails clearly and does not invent coaching text."""

import asyncio

import pytest

from app.services.ai import AIProvider
from app.services.ai.cloud import CloudProvider, CloudProviderNotConfigured


def test_cloud_provider_is_not_configured() -> None:
    provider: AIProvider = CloudProvider()
    with pytest.raises(CloudProviderNotConfigured, match="not configured"):
        asyncio.run(provider.generate_insight({"period": "week"}))
