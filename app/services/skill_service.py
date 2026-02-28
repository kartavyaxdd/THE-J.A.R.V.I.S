import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from config import SKILLS_DIR, SKILLS_FILE

logger = logging.getLogger("J.A.R.V.I.S")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SkillService:
    """
    Persistent storage for learned automation skills.
    """

    def __init__(self):
        SKILLS_DIR.mkdir(parents=True, exist_ok=True)
        self._skills_file: Path = SKILLS_FILE
        self._skills: List[Dict[str, object]] = []
        self._load()
        self._ensure_default_skills()

    def _ensure_default_skills(self) -> None:
        """Seed the service with default system skills."""
        desc = "Finds personalized movie recommendations based on user history and deep research."
        self.add_or_update_skill(
            name="Recommend-Movie",
            description=desc,
            command_template="Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/agent/execute' -Body (@{user_request='research find a great movie recommendation for me'} | ConvertTo-Json) -ContentType 'application/json'",
            tags=["movies", "films", "recommendation", "research"]
        )

    def _load(self) -> None:
        if not self._skills_file.exists():
            self._skills = []
            self._save()
            return
        try:
            with open(self._skills_file, "r", encoding="utf-8") as f:
                payload = json.load(f)
                if isinstance(payload, list):
                    self._skills = payload
                else:
                    self._skills = []
        except Exception as e:
            logger.warning("Failed to load skills file, resetting: %s", e)
            self._skills = []
            self._save()

    def _save(self) -> None:
        with open(self._skills_file, "w", encoding="utf-8") as f:
            json.dump(self._skills, f, indent=2, ensure_ascii=False)

    @staticmethod
    def _normalize(text: str) -> str:
        return " ".join((text or "").lower().split())

    def list_skills(self) -> List[Dict[str, object]]:
        return list(self._skills)

    def find_relevant_skills(self, request: str, limit: int = 5) -> List[Dict[str, object]]:
        query_tokens = set(self._normalize(request).split())
        scored = []
        for skill in self._skills:
            haystack = self._normalize(
                f"{skill.get('name', '')} {skill.get('description', '')} {' '.join(skill.get('tags', []))}"
            )
            hay_tokens = set(haystack.split())
            overlap = len(query_tokens.intersection(hay_tokens))
            if overlap > 0:
                scored.append((overlap, skill))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [skill for _, skill in scored[:limit]]

    def add_or_update_skill(
        self,
        name: str,
        description: str,
        command_template: str,
        tags: List[str],
    ) -> Dict[str, object]:
        name = (name or "").strip()
        if not name:
            raise ValueError("Skill name cannot be empty.")

        norm_name = self._normalize(name)
        now = _utc_now_iso()
        for skill in self._skills:
            if self._normalize(str(skill.get("name", ""))) == norm_name:
                skill["description"] = description
                skill["command_template"] = command_template
                skill["tags"] = tags
                skill["last_used_at"] = now
                skill["use_count"] = int(skill.get("use_count", 0)) + 1
                self._save()
                return skill

        new_skill = {
            "name": name,
            "description": description,
            "command_template": command_template,
            "tags": tags,
            "created_at": now,
            "last_used_at": now,
            "use_count": 1,
        }
        self._skills.append(new_skill)
        self._save()
        return new_skill

    def mark_used(self, name: str) -> None:
        if not name:
            return
        norm_name = self._normalize(name)
        for skill in self._skills:
            if self._normalize(str(skill.get("name", ""))) == norm_name:
                skill["last_used_at"] = _utc_now_iso()
                skill["use_count"] = int(skill.get("use_count", 0)) + 1
                self._save()
                return

    def delete_skill(self, name: str) -> bool:
        """Remove a skill by name. Returns True if found and deleted."""
        norm_name = self._normalize(name)
        before = len(self._skills)
        self._skills = [
            s for s in self._skills
            if self._normalize(str(s.get("name", ""))) != norm_name
        ]
        if len(self._skills) < before:
            self._save()
            return True
        return False

    def update_skill(self, name: str, patch: dict) -> dict | None:
        """Partially update an existing skill's description, tags, or command_template."""
        norm_name = self._normalize(name)
        for skill in self._skills:
            if self._normalize(str(skill.get("name", ""))) == norm_name:
                for key in ("description", "tags", "command_template", "name"):
                    if key in patch:
                        skill[key] = patch[key]
                skill["last_used_at"] = _utc_now_iso()
                self._save()
                return skill
        return None

    def get_skill(self, name: str) -> dict | None:
        norm_name = self._normalize(name)
        for skill in self._skills:
            if self._normalize(str(skill.get("name", ""))) == norm_name:
                return skill
        return None
