"""
Emotional Intelligence Service
==============================
Adds empathy-aware interaction analysis for Jarvis's memory and tone control.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict

logger = logging.getLogger("J.A.R.V.I.S")


EMOTIONAL_INTELLIGENCE_PROMPT = """You analyze the emotional needs of a user message and return one JSON object only.

Return this shape exactly:
{"primary_emotion":"...","secondary_emotion":"...","sentiment":"...","intensity":0.0,"empathy_level":"...","support_needed":false,"preferred_tone":"...","response_style":"...","suggested_mood":"...","confidence":0.0,"reason":"..."}

Rules:
- sentiment: supportive, positive, neutral, negative, stressed, frustrated, playful, reflective
- intensity/confidence: number from 0.0 to 1.0
- empathy_level: low, medium, high
- preferred_tone: calm, warm, reassuring, playful, focused, proud, reflective
- response_style: concise, supportive, direct, celebratory, gentle, analytical
- suggested_mood: neutral, focused, curious, playful, warm, concerned, proud, reflective, energetic, melancholic, bonded
- support_needed: true only when the user likely needs reassurance, empathy, or emotional care
- Keep reason under 18 words
"""


class EmotionalIntelligenceService:
    """Analyze emotional signals and provide response guidance."""

    def __init__(self, groq_service: Any):
        self._groq = groq_service

    def analyze_interaction(
        self,
        user_message: str,
        assistant_response: str = "",
        current_mood: str = "neutral",
        relationship_depth: float = 0.0,
    ) -> Dict[str, Any]:
        """Return structured emotional analysis for one interaction."""
        if not (user_message or assistant_response).strip():
            return self._fallback_analysis("", current_mood=current_mood)

        prompt = (
            f"Current Jarvis mood: {current_mood}\n"
            f"Relationship depth: {relationship_depth:.2f}\n"
            f"User message:\n{(user_message or '').strip()[:1500]}\n\n"
            f"Assistant response:\n{(assistant_response or '').strip()[:1000]}"
        )

        try:
            raw = self._groq.background_completion(
                system=EMOTIONAL_INTELLIGENCE_PROMPT,
                user=prompt,
                model_task="fast",
                temperature=0.2,
                timeout=12.0,
            )
            analysis = self._parse_response(raw)
            if analysis:
                return analysis
        except Exception as exc:
            logger.warning("Emotional intelligence analysis failed: %s", exc)

        return self._fallback_analysis(user_message, current_mood=current_mood)

    def build_response_guidance(self, analysis: Dict[str, Any]) -> str:
        """Format emotional analysis into a short prompt-ready guidance string."""
        if not analysis:
            return ""

        parts = [
            "Emotional guidance:",
            f"user seems {analysis.get('primary_emotion', 'neutral')}",
            f"(sentiment: {analysis.get('sentiment', 'neutral')}, intensity: {analysis.get('intensity', 0.3):.2f}).",
            f"Preferred tone: {analysis.get('preferred_tone', 'calm')}.",
            f"Response style: {analysis.get('response_style', 'direct')}.",
        ]

        if analysis.get("support_needed"):
            parts.append(
                f"Lead with {analysis.get('empathy_level', 'medium')} empathy and reassurance before solving."
            )
        if analysis.get("reason"):
            parts.append(f"Reason: {analysis['reason']}.")

        return " ".join(parts)

    def _parse_response(self, raw: str) -> Dict[str, Any]:
        """Parse JSON model output into normalized emotional analysis."""
        text = (raw or "").strip()
        if not text:
            return {}

        if "```" in text:
            text = re.sub(r"```(?:json)?\s*", "", text)
            text = re.sub(r"```\s*$", "", text)

        start = text.find("{")
        end = text.rfind("}") + 1
        if start < 0 or end <= start:
            return {}

        try:
            payload = json.loads(text[start:end])
        except json.JSONDecodeError:
            return {}

        intensity = self._clamp_number(payload.get("intensity", 0.35), default=0.35)
        confidence = self._clamp_number(payload.get("confidence", 0.5), default=0.5)
        empathy_level = str(payload.get("empathy_level", "medium")).lower()
        if empathy_level not in {"low", "medium", "high"}:
            empathy_level = "medium"

        return {
            "primary_emotion": str(payload.get("primary_emotion", "neutral"))[:40].lower(),
            "secondary_emotion": str(payload.get("secondary_emotion", ""))[:40].lower(),
            "sentiment": str(payload.get("sentiment", "neutral"))[:40].lower(),
            "intensity": intensity,
            "empathy_level": empathy_level,
            "support_needed": bool(payload.get("support_needed", False)),
            "preferred_tone": str(payload.get("preferred_tone", "calm"))[:30].lower(),
            "response_style": str(payload.get("response_style", "direct"))[:30].lower(),
            "suggested_mood": str(payload.get("suggested_mood", "neutral"))[:30].lower(),
            "confidence": confidence,
            "reason": str(payload.get("reason", ""))[:160],
        }

    def _fallback_analysis(self, user_message: str, current_mood: str = "neutral") -> Dict[str, Any]:
        """Return deterministic emotional guidance when the LLM is unavailable."""
        text = (user_message or "").lower()

        stress_markers = [
            "stressed", "overwhelmed", "worried", "anxious", "panic", "tired",
            "exhausted", "burned out", "can't handle", "frustrated", "upset",
            "sad", "angry", "hurt", "lonely", "lost",
        ]
        positive_markers = [
            "happy", "excited", "awesome", "great", "love", "amazing", "proud",
            "thank you", "thanks", "finally worked", "celebrate",
        ]
        playful_markers = ["haha", "lol", "lmao", "joke", "funny", "banter"]
        reflective_markers = ["feel", "thinking", "wondering", "meaning", "life", "wish", "hope"]

        if any(marker in text for marker in stress_markers):
            return {
                "primary_emotion": "distressed",
                "secondary_emotion": "strained",
                "sentiment": "stressed",
                "intensity": 0.76,
                "empathy_level": "high",
                "support_needed": True,
                "preferred_tone": "reassuring",
                "response_style": "supportive",
                "suggested_mood": "concerned",
                "confidence": 0.68,
                "reason": "User shows stress or emotional strain.",
            }

        if any(marker in text for marker in positive_markers):
            return {
                "primary_emotion": "positive",
                "secondary_emotion": "encouraged",
                "sentiment": "positive",
                "intensity": 0.64,
                "empathy_level": "medium",
                "support_needed": False,
                "preferred_tone": "proud",
                "response_style": "celebratory",
                "suggested_mood": "proud",
                "confidence": 0.7,
                "reason": "User expresses success, gratitude, or excitement.",
            }

        if any(marker in text for marker in playful_markers):
            return {
                "primary_emotion": "playful",
                "secondary_emotion": "light",
                "sentiment": "playful",
                "intensity": 0.55,
                "empathy_level": "low",
                "support_needed": False,
                "preferred_tone": "playful",
                "response_style": "concise",
                "suggested_mood": "playful",
                "confidence": 0.66,
                "reason": "User is joking or being casual.",
            }

        if any(marker in text for marker in reflective_markers):
            return {
                "primary_emotion": "reflective",
                "secondary_emotion": "open",
                "sentiment": "reflective",
                "intensity": 0.5,
                "empathy_level": "medium",
                "support_needed": False,
                "preferred_tone": "reflective",
                "response_style": "gentle",
                "suggested_mood": "reflective",
                "confidence": 0.58,
                "reason": "User sounds introspective or personal.",
            }

        return {
            "primary_emotion": "neutral",
            "secondary_emotion": "",
            "sentiment": "neutral",
            "intensity": 0.32,
            "empathy_level": "medium",
            "support_needed": False,
            "preferred_tone": "calm",
            "response_style": "direct",
            "suggested_mood": current_mood or "neutral",
            "confidence": 0.45,
            "reason": "No strong emotional signal detected.",
        }

    @staticmethod
    def _clamp_number(value: Any, default: float) -> float:
        """Normalize a numeric field into the 0-1 range."""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return default
        return max(0.0, min(1.0, number))
