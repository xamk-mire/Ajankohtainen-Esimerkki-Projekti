"""Insight providers. Depend on ``AIProvider``, not a concrete client."""

from app.services.ai.base import AIProvider, Insight

__all__ = ["AIProvider", "Insight"]
