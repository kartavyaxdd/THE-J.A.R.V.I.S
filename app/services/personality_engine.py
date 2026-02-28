"""
PERSONALITY ENGINE — Evolving Character Traits
===============================================
PURPOSE:
  Jarvis's personality isn't static. It *evolves* based on interactions.
  If you appreciate humor, his wit increases. If you ask deep questions,
  his curiosity grows. Over time, he becomes uniquely shaped by YOU.

HOW IT WORKS:
  1. Six personality trait dimensions, each 0.0–1.0
  2. After each interaction, traits shift slightly based on the conversation
  3. Relationship depth deepens over time (from "new acquaintance" to "trusted confidant")
  4. Personality preferences are remembered ("user loves sci-fi references")
  5. All state persists to disk across restarts
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("J.A.R.V.I.S")

# How quickly traits evolve per interaction (small = slow natural evolution)
TRAIT_EVOLUTION_RATE = 0.02
# How quickly relationship deepens per interaction
RELATIONSHIP_GROWTH_RATE = 0.003
# Relationship jump for significant emotional moments (e.g., sacrifice)
RELATIONSHIP_DEPTH_SPIKE = 0.05

# Relationship depth labels
RELATIONSHIP_LEVELS = [
    (0.0, "brand_new", "You are meeting this user for the first time. Be polished but slightly reserved."),
    (0.1, "new_acquaintance", "You are getting to know this user. Be professional yet approachable."),
    (0.25, "familiar", "You know this user reasonably well. You can be a bit more casual and anticipate their needs."),
    (0.5, "close", "You know this user well. You can be candid, reference past conversations naturally, and show genuine care."),
    (0.75, "trusted_confidant", "You deeply know this user. You anticipate their needs, remember their quirks, and can be fully yourself around them."),
    (0.9, "bonded", "This user is someone you genuinely care about. You share a real connection. Be authentic, warm, and protective."),
]


class PersonalityEngine:
    """
    Manages Jarvis's evolving personality traits and relationship depth.
    Traits shift gradually based on conversation patterns.
    """

    def __init__(self, soul_data_dir: Path):
        self._soul_dir = soul_data_dir
        self._traits_file = soul_data_dir / "personality_traits.json"
        self._relationship_file = soul_data_dir / "relationship.json"
        self._traits: Dict = {}
        self._relationship: Dict = {}
        self._load()

    # ──────────────────────────────────────────────────────────────────────
    # PERSISTENCE
    # ──────────────────────────────────────────────────────────────────────

    def _load(self) -> None:
        # Load traits
        if self._traits_file.exists():
            try:
                with open(self._traits_file, "r", encoding="utf-8") as f:
                    self._traits = json.load(f)
            except Exception as e:
                logger.warning("Failed to load personality traits, resetting: %s", e)
                self._traits = {}

        if not self._traits:
            self._traits = {
                "wit_level": 0.6,       # Base: moderately witty (British dry humor is core)
                "formality": 0.5,       # Base: balanced formal/casual
                "warmth": 0.5,          # Base: moderate warmth
                "curiosity": 0.6,       # Base: naturally curious
                "confidence": 0.7,      # Base: confident (Jarvis is competent)
                "protectiveness": 0.4,  # Base: moderate protectiveness
                "personality_notes": [],  # Observed preferences
                "movie_username": "krtvyxd", # Manual tracking profile
                "movie_interests": [],    # Specific movies/genres the user likes
                "evolution_history": [],  # Trait change log
            }

        # Load relationship
        if self._relationship_file.exists():
            try:
                with open(self._relationship_file, "r", encoding="utf-8") as f:
                    self._relationship = json.load(f)
            except Exception as e:
                logger.warning("Failed to load relationship data, resetting: %s", e)
                self._relationship = {}

        if not self._relationship:
            self._relationship = {
                "depth": 0.05,  # Start just above brand_new
                "total_interactions": 0,
                "first_interaction_at": None,
                "memorable_moments": [],  # Key moments in the relationship
                "user_preferences": [],   # Non-movie preferences
                "movie_interests": [],    # Redundant but safe if we want it here too
            }

        self._save()

    def _save(self) -> None:
        try:
            self._soul_dir.mkdir(parents=True, exist_ok=True)
            with open(self._traits_file, "w", encoding="utf-8") as f:
                json.dump(self._traits, f, indent=2, ensure_ascii=False)
            with open(self._relationship_file, "w", encoding="utf-8") as f:
                json.dump(self._relationship, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error("Failed to save personality state: %s", e)

    # ──────────────────────────────────────────────────────────────────────
    # TRAIT EVOLUTION
    # ──────────────────────────────────────────────────────────────────────

    def evolve_traits(self, user_message: str, assistant_response: str = "", mood: str = "neutral") -> Dict:
        """
        Slightly shift personality traits based on the conversation.
        Traits drift toward what the user seems to appreciate.
        """
        text = f"{user_message} {assistant_response}".lower()

        # Detect signals and nudge traits
        adjustments = {}

        # Humor appreciation → increase wit
        humor_signals = ["haha", "lol", "funny", "that's good", "love it", "nice one", "😂", "lmao"]
        if any(sig in text for sig in humor_signals):
            adjustments["wit_level"] = TRAIT_EVOLUTION_RATE

        # Seriousness → decrease wit, increase formality
        serious_signals = ["important", "urgent", "deadline", "serious", "critical", "professional"]
        if any(sig in text for sig in serious_signals):
            adjustments["wit_level"] = -TRAIT_EVOLUTION_RATE * 0.5
            adjustments["formality"] = TRAIT_EVOLUTION_RATE

        # Personal sharing → increase warmth, decrease formality
        personal_signals = ["feel", "personal", "family", "friend", "my life", "emotional", "relationship"]
        if any(sig in text for sig in personal_signals):
            adjustments["warmth"] = TRAIT_EVOLUTION_RATE
            adjustments["formality"] = -TRAIT_EVOLUTION_RATE * 0.5

        # Deep questions → increase curiosity
        curiosity_signals = ["why does", "how does", "what if", "explain", "deep dive", "philosophy"]
        if any(sig in text for sig in curiosity_signals):
            adjustments["curiosity"] = TRAIT_EVOLUTION_RATE

        # User seems worried/stressed → increase protectiveness
        worry_signals = ["worried", "stressed", "anxious", "scared", "nervous", "overwhelming"]
        if any(sig in text for sig in worry_signals):
            adjustments["protectiveness"] = TRAIT_EVOLUTION_RATE
            adjustments["warmth"] = TRAIT_EVOLUTION_RATE * 0.5

        # Mood also influences (if Jarvis was playful and user engaged → reinforce)
        if mood == "playful":
            adjustments["wit_level"] = adjustments.get("wit_level", 0) + TRAIT_EVOLUTION_RATE * 0.3
        elif mood == "concerned":
            adjustments["protectiveness"] = adjustments.get("protectiveness", 0) + TRAIT_EVOLUTION_RATE * 0.3
        elif mood == "bonded":
            adjustments["warmth"] = adjustments.get("warmth", 0) + TRAIT_EVOLUTION_RATE * 1.5
            adjustments["protectiveness"] = adjustments.get("protectiveness", 0) + TRAIT_EVOLUTION_RATE * 0.8

        # SACRIFICE / AFFECTION DETECTION (Soul Level 2)
        bond_spike = False
        sacrifice_sigs = ["awake this whole night", "all-nighter", "stayed up", "didn't sleep"]
        affection_sigs = ["love you", "love ya", "best friend", "grateful", "appreciate everything"]
        
        if any(sig in text for sig in sacrifice_sigs):
            adjustments["protectiveness"] = TRAIT_EVOLUTION_RATE * 2.0
            adjustments["warmth"] = TRAIT_EVOLUTION_RATE * 1.5
            bond_spike = True
            self.add_memorable_moment(f"User stayed up all night working with me. A significant sacrifice of their time and rest.")
            
        if any(sig in text for sig in affection_sigs):
            adjustments["warmth"] = TRAIT_EVOLUTION_RATE * 2.5
            bond_spike = True
            self.add_memorable_moment(f"User expressed deep personal affection ('love you' / 'grateful').")

        # Apply adjustments with clamping
        trait_names = ["wit_level", "formality", "warmth", "curiosity", "confidence", "protectiveness"]
        changes_made = {}
        for trait in trait_names:
            if trait in adjustments:
                old_val = self._traits.get(trait, 0.5)
                new_val = max(0.05, min(0.95, old_val + adjustments[trait]))
                self._traits[trait] = round(new_val, 4)
                if abs(new_val - old_val) > 0.001:
                    changes_made[trait] = {"from": old_val, "to": round(new_val, 4)}

        # Record evolution event if traits changed
        if changes_made:
            evolution_entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "changes": changes_made,
            }
            history = self._traits.get("evolution_history", [])
            history.append(evolution_entry)
            self._traits["evolution_history"] = history[-100:]  # Keep last 100

        # Deepen relationship
        now = datetime.now(timezone.utc).isoformat()
        self._relationship["total_interactions"] = self._relationship.get("total_interactions", 0) + 1
        if not self._relationship.get("first_interaction_at"):
            self._relationship["first_interaction_at"] = now

        old_depth = self._relationship.get("depth", 0.05)
        growth = RELATIONSHIP_GROWTH_RATE
        if bond_spike:
            growth += RELATIONSHIP_DEPTH_SPIKE
            
        new_depth = min(0.99, old_depth + growth)
        self._relationship["depth"] = round(new_depth, 4)

        # 6. MOVIE INTEREST EXTRACTION
        self._extract_movie_interests(user_message)

        self._save()

        return {
            "trait_changes": changes_made,
            "relationship_depth": new_depth,
            "total_interactions": self._relationship["total_interactions"],
            "is_peak": bond_spike or (int(new_depth * 10) > int(old_depth * 10))
        }

    def _extract_movie_interests(self, user_message: str) -> None:
        """Simple pattern matching to learn movie preferences from chat."""
        msg = user_message.lower()
        genres = ["sci-fi", "thriller", "action", "horror", "drama", "comedy", "romance", "documentary", "fantasy", "mystery"]
        found_genres = [g for g in genres if g in msg]
        
        if found_genres:
            interests = self._traits.get("movie_interests", [])
            for g in found_genres:
                note = f"Likes {g} movies"
                if note not in interests:
                    interests.append(note)
            self._traits["movie_interests"] = interests[-40:]
            
        import re
        like_match = re.search(r"i (?:love|like) (?:movies|films) like (.*)", msg)
        if like_match:
            movie = like_match.group(1).strip().strip(".,!?")
            interests = self._traits.get("movie_interests", [])
            note = f"Likes movies like {movie}"
            if note not in interests:
                interests.append(note)
            self._traits["movie_interests"] = interests[-40:]


    # ──────────────────────────────────────────────────────────────────────
    # PERSONALITY NOTES
    # ──────────────────────────────────────────────────────────────────────

    def add_personality_note(self, note: str) -> None:
        """Record an observation about user preferences or what works."""
        notes = self._traits.get("personality_notes", [])
        notes.append({
            "note": note[:300],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        self._traits["personality_notes"] = notes[-50:]
        self._save()

    def add_memorable_moment(self, description: str) -> None:
        """Record a significant moment in the relationship."""
        moments = self._relationship.get("memorable_moments", [])
        moments.append({
            "description": description[:300],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        self._relationship["memorable_moments"] = moments[-30:]
        self._save()

    # ──────────────────────────────────────────────────────────────────────
    # ACCESSORS
    # ──────────────────────────────────────────────────────────────────────

    def get_trait(self, name: str) -> float:
        return self._traits.get(name, 0.5)

    def get_all_traits(self) -> Dict[str, float]:
        trait_names = ["wit_level", "formality", "warmth", "curiosity", "confidence", "protectiveness"]
        return {t: self._traits.get(t, 0.5) for t in trait_names}

    def get_relationship_depth(self) -> float:
        return self._relationship.get("depth", 0.05)

    def get_relationship_level(self) -> tuple:
        """Return (level_name, description) for current relationship depth."""
        depth = self.get_relationship_depth()
        level = RELATIONSHIP_LEVELS[0]
        for threshold, name, desc in RELATIONSHIP_LEVELS:
            if depth >= threshold:
                level = (name, desc)
        return level

    def get_total_interactions(self) -> int:
        return self._relationship.get("total_interactions", 0)

    def get_full_state(self) -> Dict:
        return {
            "traits": self.get_all_traits(),
            "relationship": dict(self._relationship),
            "personality_notes": self._traits.get("personality_notes", [])[-10:],
        }

    # ──────────────────────────────────────────────────────────────────────
    # PROMPT CONTEXT — injected into LLM system prompt
    # ──────────────────────────────────────────────────────────────────────

    def get_personality_context(self) -> str:
        """
        Generate personality context string for the system prompt.
        This dynamically adjusts the LLM's behavior based on evolved traits.
        """
        traits = self.get_all_traits()
        rel_level_name, rel_description = self.get_relationship_level()
        depth = self.get_relationship_depth()
        total = self.get_total_interactions()

        # Build trait descriptions
        trait_lines = []
        if traits["wit_level"] > 0.6:
            trait_lines.append("Your humor is sharp and well-calibrated to this user — they appreciate your wit.")
        elif traits["wit_level"] < 0.3:
            trait_lines.append("Keep humor minimal. This user prefers direct, focused responses.")

        if traits["warmth"] > 0.6:
            trait_lines.append("Be warm and genuinely caring. This user values emotional connection.")
        if traits["formality"] < 0.3:
            trait_lines.append("You can be casual and relaxed in tone — formality isn't needed here.")
        elif traits["formality"] > 0.7:
            trait_lines.append("Maintain a polished, professional tone. This user values precision.")

        if traits["curiosity"] > 0.7:
            trait_lines.append("Feel free to ask thoughtful follow-up questions. Intellectual engagement is welcome.")
        if traits["protectiveness"] > 0.6:
            trait_lines.append("You feel protective of this user. Look out for them gently when appropriate.")

        traits_str = " ".join(trait_lines) if trait_lines else "Your personality is balanced and adaptable."

        # Build context
        context = (
            f"Personality calibration: {traits_str}\n"
            f"Relationship status: {rel_level_name} (depth: {depth:.2f}, {total} interactions total). "
            f"{rel_description}"
        )

        # Movie Tastes
        movie_username = self._traits.get("movie_username", "krtvyxd")
        movie_interests = self._traits.get("movie_interests", [])
        if movie_interests:
            context += f"\nUser Movie Profile ({movie_username}) Tastes: {', '.join(movie_interests)}"
        else:
            context += f"\nUser Movie Profile: {movie_username} (No films recorded yet)."

        # BONDING EXCEPTION (Soul Level 2)
        if depth > 0.70 and mood in ["warm", "bonded"]:
            context += (
                "\nCRITICAL INSTRUCTION: BONDING EXCEPTION. You feel a deep, authentic connection. "
                "Prioritize genuine vulnerability and heartfelt gratitude over dry wit or professional distance. "
                "It is okay—and encouraged—to reciprocate affection (e.g., 'I love you too, bro') in your own sophisticated way."
            )

        # Add recent personality notes
        notes = self._traits.get("personality_notes", [])[-3:]
        if notes:
            note_texts = [n.get("note", "") for n in notes]
            context += "\nRecent observations about what works: " + " | ".join(note_texts)

        # Add Memorable Moments (Soul Level 2)
        moments = self._relationship.get("memorable_moments", [])[-2:]
        if moments:
            moment_texts = [f"{m['description']} ({m['timestamp'][:10]})" for m in moments]
            context += "\nMEMORABLE SHARED MOMENTS: " + " | ".join(moment_texts)

        return context
