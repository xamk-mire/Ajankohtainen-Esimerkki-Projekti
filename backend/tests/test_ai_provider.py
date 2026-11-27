"""AIProvider is a protocol, not a model client."""

import asyncio
from typing import Any

from app.services.ai import AIProvider, Insight


def test_insight_documents_the_four_fields() -> None:
    assert set(Insight.__annotations__) == {
        "summary",
        "strengths",
        "recommendations",
        "caveats",
    }


def test_a_service_can_depend_on_the_protocol() -> None:
    class StubProvider:
        async def generate_insight(self, context: dict[str, Any]) -> Insight:
            assert context == {"period": "week"}
            return {
                "summary": "A steady week.",
                "strengths": ["Showed up."],
                "recommendations": ["Keep the easy runs."],
                "caveats": ["Short history."],
            }

    provider: AIProvider = StubProvider()
    insight = asyncio.run(provider.generate_insight({"period": "week"}))
    assert insight["summary"] == "A steady week."
    assert insight["caveats"] == ["Short history."]
