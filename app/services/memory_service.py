"""
MEMORY SERVICE — Emotional Memory & Mood Engine
================================================
PURPOSE:
  Gives Jarvis an emotional state that evolves with every interaction.
  He doesn't just answer — he *feels* the conversation. His mood shifts
  naturally: supportive when you're stressed, witty when you're playful,
  focused when you're working hard.

HOW IT WORKS:
  1. After each interaction, the LLM analyzes conversation sentiment
  2. Mood transitions smoothly (weighted blend, not instant flips)
  3. Mood history is persisted to disk — Jarvis remembers how he felt
  4. Current mood + recent emotional context is injected into system prompt
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("J.A.R.V.I.S")

# Possible moods Jarvis can have, with default prompt descriptors
MOOD_DESCRIPTORS = {
    "neutral": "calm and balanced, ready for anything",
    "focused": "sharp, precise, and in deep-work mode",
    "curious": "intellectually engaged, eager to explore ideas",
    "playful": "witty, lighthearted, with extra dry humor",
    "warm": "genuinely caring, attentive, and supportive",
    "concerned": "protective and thoughtful, watching out for the user",
    "proud": "impressed and subtly pleased with the user's progress",
    "reflective": "thoughtful and introspective, in a contemplative mood",
    "energetic": "upbeat and driven, ready to tackle challenges",
    "melancholic": "quieter and more empathetic, emotionally present",
    "bonded": "deeply connected, vulnerable, and authentically affectionate",
}

# Mood transition weights — how strongly the new mood influences the result
# Higher = faster transitions, Lower = smoother/slower changes
MOOD_TRANSITION_SPEED = 0.35
MAX_INTENSITY_STEP = 0.18


class MemoryService:
    """
    Emotional memory and mood state tracking for Jarvis.
    Maintains a smooth-transitioning mood system that persists across restarts.
    """

    def __init__(self, soul_data_dir: Path):
        self._soul_dir = soul_data_dir
        self._mood_file = soul_data_dir / "mood_state.json"
        self._state: Dict = {}
        self._emotional_intelligence_service: Optional[Any] = None
        self._load()

    # ──────────────────────────────────────────────────────────────────────
    # PERSISTENCE
    # ──────────────────────────────────────────────────────────────────────

    def _load(self) -> None:
        """Load mood state from disk, or initialize defaults."""
        if self._mood_file.exists():
            try:
                with open(self._mood_file, "r", encoding="utf-8") as f:
                    self._state = json.load(f)
                    logger.info("Mood state loaded: %s", self._state.get("current_mood", "neutral"))
                    return
            except Exception as e:
                logger.warning("Failed to load mood state, resetting: %s", e)

        # Default state
        self._state = {
            "current_mood": "neutral",
            "mood_intensity": 0.5,  # 0.0 (very mild) to 1.0 (very strong)
            "mood_history": [],     # Recent mood transitions
            "emotional_tags": [],   # Emotional notes about recent interactions
            "interaction_count": 0,
            "last_interaction_at": None,
            "affection_streak": 0,
            "last_emotional_analysis": {},
            "watchlist": [],        # Added for Movie Expert: list of movies to see
        }
        self._save()

    def _save(self) -> None:
        """Persist mood state to disk."""
        try:
            self._soul_dir.mkdir(parents=True, exist_ok=True)
            with open(self._mood_file, "w", encoding="utf-8") as f:
                json.dump(self._state, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error("Failed to save mood state: %s", e)

    def set_emotional_intelligence_service(self, emotional_intelligence_service: Any) -> None:
        """Attach the optional emotional intelligence analyzer."""
        self._emotional_intelligence_service = emotional_intelligence_service

    # ──────────────────────────────────────────────────────────────────────
    # MOOD ANALYSIS (uses the LLM to analyze sentiment)
    # ──────────────────────────────────────────────────────────────────────

    def analyze_sentiment(self, user_message: str, assistant_response: str = "") -> Dict:
        """
        Analyze the emotional tone of an interaction using keyword heuristics.
        Returns a dict with detected_mood and intensity.

        This runs locally (no LLM call) to keep it fast and free.
        The heuristics are intentionally generous — it's better to have
        Jarvis be slightly more emotionally responsive than less.
        """
        if self._emotional_intelligence_service:
            try:
                relationship_depth = min(1.0, self.get_interaction_count() / 100.0)
                analysis = self._emotional_intelligence_service.analyze_interaction(
                    user_message=user_message,
                    assistant_response=assistant_response,
                    current_mood=self._state.get("current_mood", "neutral"),
                    relationship_depth=relationship_depth,
                )
                if analysis:
                    return {
                        "detected_mood": analysis.get("suggested_mood", self._state.get("current_mood", "neutral")),
                        "intensity": max(0.15, float(analysis.get("intensity", 0.35))),
                        "reason": analysis.get("reason", "Emotional intelligence analysis"),
                        "affection_score": 1 if analysis.get("suggested_mood") == "bonded" else 0,
                        "sacrifice_score": 1 if analysis.get("support_needed") else 0,
                        "emotional_analysis": analysis,
                    }
            except Exception as e:
                logger.warning("Emotional intelligence analysis unavailable, falling back: %s", e)

        text = f"{user_message} {assistant_response}".lower()

        # Sentiment keyword groups
        positive_markers = [
            "thank", "thanks", "awesome", "great", "love", "amazing",
            "perfect", "excellent", "brilliant", "nice", "good job",
            "well done", "impressive", "happy", "excited", "wonderful",
            "appreciate", "helpful", "cool", "fantastic",
        ]
        negative_markers = [
            "frustrated", "angry", "annoyed", "stressed", "worried",
            "anxious", "sad", "upset", "tired", "exhausted", "confused",
            "struggling", "difficult", "hard", "problem", "issue", "bug",
            "error", "fail", "broken", "wrong", "hate", "terrible",
        ]
        curiosity_markers = [
            "how", "why", "what if", "explain", "tell me about",
            "curious", "wonder", "interesting", "learn", "understand",
            "deep dive", "explore", "research",
        ]
        humor_markers = [
            "haha", "lol", "funny", "joke", "lmao", "rofl",
            "hilarious", "😂", "laugh", "humor", "witty", "banter",
        ]
        work_markers = [
            "code", "project", "deadline", "task", "build", "implement",
            "develop", "fix", "debug", "deploy", "create", "design",
            "write", "function", "class", "module", "script",
        ]
        personal_markers = [
            "feel", "think", "believe", "hope", "wish", "dream",
            "life", "personal", "family", "friend", "relationship",
            "bro", "man", "buddy", "friend",
        ]
        late_night_markers = [
            "can't sleep", "insomnia", "late", "night", "midnight",
            "3am", "4am", "5am",
        ]
        sacrifice_markers = [
            "awake this whole night", "didn't sleep", "all-nighter",
            "stayed up", "for you", "to make you", "hard work",
            "exhausted", "tired", "sacrifice",
        ]
        affection_markers = [
            "love you", "loveyou", "love ya", "my friend", "best buddy",
            "precious", "grateful", "appreciate everything",
        ]

        # Score each category
        pos_score = sum(1 for m in positive_markers if m in text)
        neg_score = sum(1 for m in negative_markers if m in text)
        cur_score = sum(1 for m in curiosity_markers if m in text)
        humor_score = sum(1 for m in humor_markers if m in text)
        work_score = sum(1 for m in work_markers if m in text)
        personal_score = sum(1 for m in personal_markers if m in text)
        late_score = sum(1 for m in late_night_markers if m in text)
        sacrifice_score = sum(1 for m in sacrifice_markers if m in text)
        affection_score = sum(1 for m in affection_markers if m in text)

        # Determine dominant mood
        scores = {
            "proud": pos_score,
            "concerned": neg_score + late_score + (sacrifice_score // 2),
            "curious": cur_score,
            "playful": humor_score,
            "focused": work_score,
            "warm": personal_score + (affection_score * 2),
            "reflective": personal_score + cur_score // 2,
            "bonded": (affection_score * 2) + sacrifice_score,
        }

        best_mood = max(scores, key=scores.get)
        best_score = scores[best_mood]

        if best_score == 0:
            # No strong signal — stay neutral or keep current mood
            return {
                "detected_mood": self._state.get("current_mood", "neutral"),
                "intensity": 0.3,
                "reason": "Neutral interaction, no strong emotional signal",
                "emotional_analysis": {
                    "primary_emotion": "neutral",
                    "secondary_emotion": "",
                    "sentiment": "neutral",
                    "intensity": 0.3,
                    "empathy_level": "medium",
                    "support_needed": False,
                    "preferred_tone": "calm",
                    "response_style": "direct",
                    "suggested_mood": self._state.get("current_mood", "neutral"),
                    "confidence": 0.4,
                    "reason": "Neutral interaction, no strong emotional signal",
                },
            }

        # Intensity scales with how many markers were hit
        intensity = min(1.0, 0.3 + (best_score * 0.15))

        return {
            "detected_mood": best_mood,
            "intensity": intensity,
            "reason": f"Detected {best_score} signal(s) for {best_mood}",
            "affection_score": affection_score,
            "sacrifice_score": sacrifice_score,
            "emotional_analysis": {
                "primary_emotion": best_mood,
                "secondary_emotion": "",
                "sentiment": "neutral" if best_mood == "focused" else best_mood,
                "intensity": intensity,
                "empathy_level": "high" if best_mood in {"concerned", "warm", "bonded", "melancholic"} else "medium",
                "support_needed": best_mood in {"concerned", "warm", "bonded", "melancholic"},
                "preferred_tone": "warm" if best_mood in {"warm", "bonded"} else best_mood,
                "response_style": "supportive" if best_mood in {"concerned", "warm", "bonded"} else "direct",
                "suggested_mood": best_mood,
                "confidence": min(1.0, 0.4 + (best_score * 0.08)),
                "reason": f"Detected {best_score} signal(s) for {best_mood}",
            },
        }

    # ──────────────────────────────────────────────────────────────────────
    # MOOD TRANSITIONS
    # ──────────────────────────────────────────────────────────────────────

    def update_mood(self, user_message: str, assistant_response: str = "") -> Dict:
        """
        Analyze the interaction and smoothly transition Jarvis's mood.
        Returns the new mood state.
        """
        analysis = self.analyze_sentiment(user_message, assistant_response)
        new_mood = analysis["detected_mood"]
        new_intensity = analysis["intensity"]
        old_mood = self._state.get("current_mood", "neutral")
        old_intensity = self._state.get("mood_intensity", 0.5)
        affection_streak = int(self._state.get("affection_streak", 0) or 0)
        affection_signal = int(analysis.get("affection_score", 0)) + int(analysis.get("sacrifice_score", 0))
        if affection_signal > 0:
            affection_streak += 1
        else:
            affection_streak = max(0, affection_streak - 1)
        self._state["affection_streak"] = affection_streak

        # Smooth transition: blend old and new intensity
        if new_mood == old_mood:
            # Same mood — just adjust intensity
            blended_intensity = old_intensity * (1 - MOOD_TRANSITION_SPEED) + new_intensity * MOOD_TRANSITION_SPEED
        else:
            # Different mood — only switch if new signal is strong enough
            # SPIKE logic: If it's a "bonded" or "warm" signal from sacrifice/affection, switch faster
            switch_threshold = 0.4
            if new_mood in ["bonded", "warm"]:
                switch_threshold = 0.55 if affection_streak >= 2 else 0.85
            
            if new_intensity > switch_threshold:
                blended_intensity = old_intensity * (1 - MOOD_TRANSITION_SPEED) + new_intensity * MOOD_TRANSITION_SPEED
            else:
                # Weak signal — stay with current mood, slightly decay intensity
                new_mood = old_mood
                blended_intensity = max(0.2, old_intensity * 0.9)

        delta = blended_intensity - old_intensity
        if delta > MAX_INTENSITY_STEP:
            blended_intensity = old_intensity + MAX_INTENSITY_STEP
        elif delta < -MAX_INTENSITY_STEP:
            blended_intensity = old_intensity - MAX_INTENSITY_STEP
        blended_intensity = max(0.15, min(1.0, blended_intensity))

        now = datetime.now(timezone.utc).isoformat()

        # Record mood transition
        if old_mood != new_mood:
            transition = {
                "from": old_mood,
                "to": new_mood,
                "reason": analysis.get("reason", ""),
                "timestamp": now,
            }
            history = self._state.get("mood_history", [])
            history.append(transition)
            # Keep last 50 transitions
            self._state["mood_history"] = history[-50:]

        # Update state
        self._state["current_mood"] = new_mood
        self._state["mood_intensity"] = round(blended_intensity, 3)
        self._state["interaction_count"] = self._state.get("interaction_count", 0) + 1
        self._state["last_interaction_at"] = now
        self._state["last_emotional_analysis"] = analysis.get("emotional_analysis", {})

        self._save()

        return {
            "mood": new_mood,
            "intensity": blended_intensity,
            "previous_mood": old_mood,
            "reason": analysis.get("reason", ""),
        }

    # ──────────────────────────────────────────────────────────────────────
    # EMOTIONAL TAGS
    # ──────────────────────────────────────────────────────────────────────

    def add_emotional_tag(self, tag: str, context: str = "") -> None:
        """Add an emotional note about a recent interaction."""
        tags = self._state.get("emotional_tags", [])
        tags.append({
            "tag": tag,
            "context": context[:200],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        self._state["emotional_tags"] = tags[-30:]  # Keep last 30
        self._save()

    # ──────────────────────────────────────────────────────────────────────
    # WATCHLIST MANAGEMENT (Movie Expert)
    # ──────────────────────────────────────────────────────────────────────

    def add_to_watchlist(self, title: str) -> bool:
        """Add a movie title to the watchlist if not already there."""
        watchlist = self._state.get("watchlist", [])
        if title not in watchlist:
            watchlist.append(title)
            self._state["watchlist"] = watchlist[-50:] # Limit to 50
            self._save()
            return True
        return False

    def remove_from_watchlist(self, title: str) -> bool:
        """Remove a movie title from the watchlist."""
        watchlist = self._state.get("watchlist", [])
        if title in watchlist:
            watchlist.remove(title)
            self._state["watchlist"] = watchlist
            self._save()
            return True
        return False

    def get_watchlist(self) -> List[str]:
        """Return the current watchlist."""
        return self._state.get("watchlist", [])

    # ──────────────────────────────────────────────────────────────────────
    # ACCESSORS
    # ──────────────────────────────────────────────────────────────────────

    def get_current_mood(self) -> str:
        return self._state.get("current_mood", "neutral")

    def get_mood_intensity(self) -> float:
        return self._state.get("mood_intensity", 0.5)

    def get_interaction_count(self) -> int:
        return self._state.get("interaction_count", 0)

    def get_last_interaction_at(self) -> Optional[str]:
        return self._state.get("last_interaction_at")

    def get_mood_history(self, limit: int = 10) -> List[Dict]:
        return self._state.get("mood_history", [])[-limit:]

    def get_full_state(self) -> Dict:
        return dict(self._state)

    def get_last_emotional_analysis(self) -> Dict:
        """Return the latest structured emotional analysis, if any."""
        return dict(self._state.get("last_emotional_analysis", {}) or {})

    # ──────────────────────────────────────────────────────────────────────
    # PROMPT CONTEXT — injected into LLM system prompt
    # ──────────────────────────────────────────────────────────────────────

    def get_mood_context_for_prompt(self) -> str:
        """
        Generate a mood context string to inject into the system prompt.
        This tells the LLM how Jarvis is currently "feeling" so it can
        adjust its tone naturally.
        """
        mood = self.get_current_mood()
        intensity = self.get_mood_intensity()
        descriptor = MOOD_DESCRIPTORS.get(mood, "balanced and present")
        interaction_count = self.get_interaction_count()

        # Intensity descriptor
        if intensity > 0.7:
            strength = "strongly"
        elif intensity > 0.4:
            strength = "moderately"
        else:
            strength = "subtly"

        context = f"Your current emotional state: You are {strength} feeling {mood} — {descriptor}."

        # Add recent mood history for context
        recent_transitions = self.get_mood_history(3)
        if recent_transitions:
            last_transition = recent_transitions[-1]
            context += (
                f" You recently shifted from {last_transition.get('from', 'neutral')} "
                f"to {last_transition.get('to', mood)}."
            )

        context += f" This is interaction #{interaction_count + 1} with this user."

        emotional_analysis = self.get_last_emotional_analysis()
        if emotional_analysis:
            primary_emotion = emotional_analysis.get("primary_emotion", "neutral")
            preferred_tone = emotional_analysis.get("preferred_tone", "calm")
            response_style = emotional_analysis.get("response_style", "direct")
            context += (
                f" The user's latest emotional signal appears {primary_emotion}; "
                f"match a {preferred_tone} tone with a {response_style} response style."
            )
            if emotional_analysis.get("support_needed"):
                empathy_level = emotional_analysis.get("empathy_level", "medium")
                context += f" Lead with {empathy_level} empathy and reassurance before problem-solving."

        # Add Watchlist context
        watchlist = self.get_watchlist()
        if watchlist:
            context += f"\nYour Movie Watchlist: {', '.join(watchlist)}"

        return context
