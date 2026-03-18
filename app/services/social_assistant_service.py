from __future__ import annotations

from typing import Any, Dict, Optional


class SocialAssistantService:
    """Read-path assistant helpers for Tier 7 social intelligence."""

    def __init__(self, *, person_intelligence_service: Any) -> None:
        self._people = person_intelligence_service

    def build_person_context(self, text: str) -> str:
        return self._people.build_person_context_for_text(text)

    def get_social_brief(self, *, person_id: Optional[str] = None, query: str = "") -> Dict[str, Any]:
        return self._people.get_social_brief(person_id=person_id, query=query)
