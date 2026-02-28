"""
NLP Service — Understanding Nuance (sarcasm, idioms, intent, emotion)
======================================================================
PURPOSE:
  Improves understanding of human language before the main model responds.
  Uses the fast Groq model to extract: intent, emotional tone, literal meaning
  when sarcasm/idioms are detected, so the main model can respond appropriately.

HOW IT WORKS:
  1. User message (and optional last exchange) is sent to the fast model.
  2. Returns: intent, sentiment, sarcasm_flag, idiom_notes, literal_meaning.
  3. This is injected into agent state and into the main model's context.
"""

import json
import logging
import re
from typing import Any, Dict, Optional

logger = logging.getLogger("J.A.R.V.I.S")

NLP_SYSTEM_PROMPT = """You are an NLP preprocessor. Your job is to analyze the user's message and output a single JSON object (no markdown, no explanation).

Analyze for:
1. intent: One of: question, request, command, chat, greeting, farewell, thanks, complaint, praise, other.
2. sentiment: One of: neutral, positive, negative, frustrated, playful, serious, sarcastic, anxious, excited.
3. sarcasm: true if the message is likely sarcastic or ironic, else false.
4. idioms: true if the message contains idioms, slang, or figurative language that could be misinterpreted literally.
5. literal_meaning: If sarcasm or idioms are true, give a brief literal interpretation (one sentence). Otherwise empty string.
6. topic: Very short phrase (3-5 words) describing the main topic.

Output ONLY valid JSON in this exact shape:
{"intent":"...","sentiment":"...","sarcasm":false,"idioms":false,"literal_meaning":"","topic":"..."}
"""


class NLPService:
    """Lightweight NLP analysis using the fast Groq model for intent, sentiment, sarcasm, idioms."""

    def __init__(self, groq_service: Any):
        self.groq = groq_service

    def analyze(self, user_message: str, last_assistant_message: Optional[str] = None) -> Dict[str, Any]:
        """
        Analyze user message for intent, sentiment, sarcasm, idioms.
        Returns a dict with intent, sentiment, sarcasm, idioms, literal_meaning, topic.
        On failure, returns a safe default (no sarcasm/idioms, intent=other).
        """
        if not (user_message or "").strip():
            return self._default_insight()

        user_content = (user_message or "").strip()
        if last_assistant_message:
            user_content += f"\n[Previous assistant reply for context: {last_assistant_message[:300]}]"

        messages = [
            {"role": "system", "content": NLP_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ]

        try:
            response = self.groq._get_completion(messages, model_task="fast")
            return self._parse_response(response)
        except Exception as e:
            logger.warning("NLP analysis failed: %s. Using default.", e)
            return self._default_insight()

    def _parse_response(self, raw: str) -> Dict[str, Any]:
        """Extract JSON from model output; fallback to default on parse error."""
        try:
            text = (raw or "").strip()
            # Strip markdown code block if present
            if "```" in text:
                text = re.sub(r"```(?:json)?\s*", "", text)
                text = re.sub(r"```\s*$", "", text)
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                obj = json.loads(text[start:end])
                return {
                    "intent": str(obj.get("intent", "other"))[:50],
                    "sentiment": str(obj.get("sentiment", "neutral"))[:30],
                    "sarcasm": bool(obj.get("sarcasm", False)),
                    "idioms": bool(obj.get("idioms", False)),
                    "literal_meaning": (obj.get("literal_meaning") or "")[:300],
                    "topic": (obj.get("topic") or "")[:80],
                }
        except (json.JSONDecodeError, TypeError) as e:
            logger.debug("NLP JSON parse failed: %s", e)
        return self._default_insight()

    def _default_insight(self) -> Dict[str, Any]:
        return {
            "intent": "other",
            "sentiment": "neutral",
            "sarcasm": False,
            "idioms": False,
            "literal_meaning": "",
            "topic": "",
        }

    def format_insight_for_prompt(self, insight: Dict[str, Any]) -> str:
        """Turn NLP insight into a short paragraph for the main model's system/context."""
        if not insight:
            return ""
        parts = [f"User intent: {insight.get('intent', 'other')}. Emotional tone: {insight.get('sentiment', 'neutral')}."]
        if insight.get("topic"):
            parts.append(f"Topic: {insight['topic']}.")
        if insight.get("sarcasm"):
            parts.append("The user's message may be sarcastic or ironic.")
        if insight.get("idioms"):
            parts.append("The message may contain idioms or figurative language.")
        if insight.get("literal_meaning"):
            parts.append(f"Literal interpretation: {insight['literal_meaning']}")
        return " ".join(parts)
