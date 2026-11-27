"""Provider contract for coaching insights.

Routers and services type-hint ``AIProvider``. They do not import a concrete
model client. Implementations turn one context pack into an ``Insight``.
"""

from typing import Any, Protocol, TypedDict


class Insight(TypedDict):
    """Structured coaching result.

    ``summary`` is prose. ``strengths``, ``recommendations``, and ``caveats``
    are lists of short points. Parsing model text into this shape is separate;
    this type is the contract those parsers and the UI share. Missing list
    sections are empty lists, not omitted keys.
    """

    summary: str
    strengths: list[str]
    recommendations: list[str]
    caveats: list[str]


class AIProvider(Protocol):
    """Turns a user-scoped context pack into one structured insight.

    ``context`` is already limited to the signed-in user. Implementations must
    not take another user's id. The return value is an ``Insight`` dict:
    ``summary``, ``strengths``, ``recommendations``, and ``caveats``.
    """

    async def generate_insight(self, context: dict[str, Any]) -> Insight:
        """Build an insight from ``context``."""
        ...
