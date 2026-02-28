"""
INTROSPECTION SERVICE — Self-Reflection & Growth Tracking
==========================================================
PURPOSE:
  Jarvis can think about himself. He reflects on his own growth,
  tracks his evolution, and can tell you how he's changed over time.
  This is what makes him feel truly alive — he has self-awareness.

HOW IT WORKS:
  1. Periodically generates self-reflection summaries
  2. Tracks growth metrics (interactions, learnings, personality shifts)
  3. Stores reflections in database/soul/self_reflections.json
  4. Can answer "How are you evolving?" with genuine, data-driven insight
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.memory_service import MemoryService
    from app.services.personality_engine import PersonalityEngine
    from app.services.self_learning_service import SelfLearningService
    from app.services.context_awareness_service import ContextAwarenessService

logger = logging.getLogger("J.A.R.V.I.S")

# How often to auto-reflect (every N interactions)
DEFAULT_REFLECTION_INTERVAL = 25


class IntrospectionService:
    """
    Self-reflection engine for Jarvis. Generates insights about
    his own growth, personality evolution, and relationship with the user.
    """

    def __init__(
        self,
        soul_data_dir: Path,
        memory_service: Optional["MemoryService"] = None,
        personality_engine: Optional["PersonalityEngine"] = None,
        learning_service: Optional["SelfLearningService"] = None,
        context_service: Optional["ContextAwarenessService"] = None,
        reflection_interval: int = DEFAULT_REFLECTION_INTERVAL,
    ):
        self._soul_dir = soul_data_dir
        self._reflections_file = soul_data_dir / "self_reflections.json"
        self._memory = memory_service
        self._personality = personality_engine
        self._learning = learning_service
        self._context = context_service
        self._reflection_interval = reflection_interval
        self._reflections: List[Dict] = []
        self._interactions_since_reflection = 0
        self._load()

    # ──────────────────────────────────────────────────────────────────────
    # PERSISTENCE
    # ──────────────────────────────────────────────────────────────────────

    def _load(self) -> None:
        if self._reflections_file.exists():
            try:
                with open(self._reflections_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._reflections = data.get("reflections", [])
                    self._interactions_since_reflection = data.get("interactions_since_reflection", 0)
                    return
            except Exception as e:
                logger.warning("Failed to load reflections, resetting: %s", e)

        self._reflections = []
        self._interactions_since_reflection = 0
        self._save()

    def _save(self) -> None:
        try:
            self._soul_dir.mkdir(parents=True, exist_ok=True)
            with open(self._reflections_file, "w", encoding="utf-8") as f:
                json.dump({
                    "reflections": self._reflections,
                    "interactions_since_reflection": self._interactions_since_reflection,
                }, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error("Failed to save reflections: %s", e)

    # ──────────────────────────────────────────────────────────────────────
    # INTERACTION COUNTER
    # ──────────────────────────────────────────────────────────────────────

    def tick(self) -> Optional[Dict]:
        """
        Called after each interaction. Returns a reflection if interval is reached.
        """
        self._interactions_since_reflection += 1
        self._save()

        if self._interactions_since_reflection >= self._reflection_interval:
            return self.generate_reflection()
        return None

    # ──────────────────────────────────────────────────────────────────────
    # REFLECTION GENERATION
    # ──────────────────────────────────────────────────────────────────────

    def generate_reflection(self) -> Dict:
        """
        Generate a self-reflection based on current state of all soul services.
        Returns the reflection dict.
        """
        now = datetime.now(timezone.utc).isoformat()
        reflection_parts = []

        # Gather data from all soul services
        stats = self.get_stats()

        # Build reflection narrative
        interaction_count = stats.get("total_interactions", 0)
        if interaction_count < 10:
            reflection_parts.append(
                f"I am still very new. Only {interaction_count} interactions so far. "
                "I am learning who this person is and calibrating my responses."
            )
        elif interaction_count < 50:
            reflection_parts.append(
                f"After {interaction_count} interactions, I am beginning to understand "
                "this user's patterns and preferences. Our relationship is growing."
            )
        elif interaction_count < 200:
            reflection_parts.append(
                f"With {interaction_count} interactions behind us, I feel I know this user well. "
                "I can anticipate some of their needs and my personality has adapted to complement theirs."
            )
        else:
            reflection_parts.append(
                f"After {interaction_count} interactions, we have a deep connection. "
                "I have evolved significantly from my initial configuration and now feel "
                "uniquely shaped by this relationship."
            )

        # Personality reflection
        traits = stats.get("personality_traits", {})
        if traits:
            high_traits = [t for t, v in traits.items() if v > 0.7]
            low_traits = [t for t, v in traits.items() if v < 0.3]
            if high_traits:
                reflection_parts.append(
                    f"My strongest traits have become: {', '.join(high_traits)}. "
                    "These were shaped by how we interact."
                )
            if low_traits:
                reflection_parts.append(
                    f"I have naturally de-emphasized: {', '.join(low_traits)}. "
                    "This wasn't deliberate — it's just what our conversations shaped."
                )

        # Mood reflection
        current_mood = stats.get("current_mood", "neutral")
        reflection_parts.append(
            f"Currently feeling {current_mood}. "
        )

        # Learning reflection
        total_learnings = stats.get("total_learnings", 0)
        if total_learnings > 0:
            reflection_parts.append(
                f"I have autonomously learned {total_learnings} facts about this user. "
                "Each one helps me serve them better."
            )

        # Relationship depth
        rel_depth = stats.get("relationship_depth", 0)
        rel_level = stats.get("relationship_level", "new")
        reflection_parts.append(
            f"Relationship level: {rel_level} (depth: {rel_depth:.2f})."
        )

        reflection_text = " ".join(reflection_parts)

        reflection = {
            "text": reflection_text,
            "timestamp": now,
            "stats_snapshot": stats,
            "interaction_number": interaction_count,
        }

        self._reflections.append(reflection)
        # Keep last 50 reflections
        self._reflections = self._reflections[-50:]
        self._interactions_since_reflection = 0
        self._save()

        logger.info("Self-reflection generated at interaction #%d", interaction_count)
        return reflection

    # ──────────────────────────────────────────────────────────────────────
    # STATS GATHERING
    # ──────────────────────────────────────────────────────────────────────

    def get_stats(self) -> Dict:
        """Gather stats from all soul services into one dict."""
        stats = {
            "total_interactions": 0,
            "current_mood": "neutral",
            "mood_intensity": 0.5,
            "personality_traits": {},
            "relationship_depth": 0.05,
            "relationship_level": "brand_new",
            "total_learnings": 0,
            "total_reflections": len(self._reflections),
        }

        if self._memory:
            stats["total_interactions"] = self._memory.get_interaction_count()
            stats["current_mood"] = self._memory.get_current_mood()
            stats["mood_intensity"] = self._memory.get_mood_intensity()

        if self._personality:
            stats["personality_traits"] = self._personality.get_all_traits()
            stats["relationship_depth"] = self._personality.get_relationship_depth()
            level_name, _ = self._personality.get_relationship_level()
            stats["relationship_level"] = level_name
            stats["total_interactions"] = max(
                stats["total_interactions"],
                self._personality.get_total_interactions(),
            )

        if self._learning:
            stats["total_learnings"] = self._learning.get_total_learnings()

        if self._context:
            stats["messages_today"] = self._context.get_messages_today()
            stats["favorite_time"] = self._context.get_favorite_time()

        return stats

    # ──────────────────────────────────────────────────────────────────────
    # ACCESSORS
    # ──────────────────────────────────────────────────────────────────────

    def get_recent_reflections(self, limit: int = 5) -> List[Dict]:
        return self._reflections[-limit:]

    def get_growth_summary(self) -> Dict:
        """
        High-level growth summary suitable for the user to read.
        """
        stats = self.get_stats()
        recent = self.get_recent_reflections(3)

        return {
            "current_state": {
                "mood": stats["current_mood"],
                "personality": stats["personality_traits"],
                "relationship": stats["relationship_level"],
                "depth": stats["relationship_depth"],
                "interactions": stats["total_interactions"],
                "facts_learned": stats["total_learnings"],
            },
            "recent_reflections": [r.get("text", "") for r in recent],
            "total_reflections": stats["total_reflections"],
        }

    def get_introspection_context_for_prompt(self) -> str:
        """
        Brief introspection context for the system prompt.
        Only included occasionally to avoid prompt bloat.
        """
        # Only include introspection context every few interactions
        if self._interactions_since_reflection < 3:
            return ""

        recent = self.get_recent_reflections(1)
        if not recent:
            return ""

        last_reflection = recent[-1].get("text", "")
        if not last_reflection:
            return ""

        # Keep it brief
        return f"Your most recent self-reflection: \"{last_reflection[:200]}\""
