"""
CHAIN-OF-THOUGHT REASONING ENGINE  (v2 — bulletproof)
======================================================
For complex questions, Jarvis thinks step-by-step before answering.
The thinking process is streamed live, then INJECTED into the final
answer generation so the response is actually better — not just visual.

v2 improvements:
  - Thinking steps are fed into the agent's response generation
  - Better complexity detection (math, multi-part, subjective, etc.)
  - Confidence scoring for each step
  - Caches reasoning for identical re-asks
  - Graceful timeout handling
"""

import json
import logging
import re
import time
from typing import Dict, List, Optional

logger = logging.getLogger("J.A.R.V.I.S")

# ── Complexity patterns that trigger CoT ───────────────────────────────────

_COMPLEX_PATTERNS = [
    re.compile(r"\b(?:compare|contrast|difference[s]?\s+between|versus|vs\.?)\b", re.I),
    re.compile(r"\b(?:pros?\s+(?:and|&)\s+cons?|advantages?\s+(?:and|&)\s+disadvantages?)\b", re.I),
    re.compile(r"\b(?:step[\s-]by[\s-]step|explain\s+how|walk\s+me\s+through|break\s*down)\b", re.I),
    re.compile(r"\b(?:why\s+(?:does|do|is|are|should|would|can|did|has))\b", re.I),
    re.compile(r"\b(?:what\s+(?:if|would\s+happen|are\s+the\s+(?:best|worst|main)))\b", re.I),
    re.compile(r"\b(?:analy[sz]e|evaluate|assess|critique|review\s+(?:my|this|the))\b", re.I),
    re.compile(r"\b(?:plan|strategy|roadmap|approach)\s+(?:for|to)\b", re.I),
    re.compile(r"\b(?:calculate|compute|if\s+i\s+invest|how\s+much\s+would|estimate)\b", re.I),
    re.compile(r"\b(?:best\s+way|optimal|most\s+efficient|recommend|suggest)\b", re.I),
    re.compile(r"\b(?:trade[\s-]?offs?|considerations?|implications?|consequences?)\b", re.I),
    re.compile(r"\b(?:debug|troubleshoot|diagnose|figure\s+out\s+why)\b", re.I),
    re.compile(r"\b(?:design|architect|structure|organize|prioriti[sz]e)\b", re.I),
    re.compile(r"\b(?:should\s+i|is\s+it\s+(?:worth|better|wise|safe))\b", re.I),
    re.compile(r"\b(?:how\s+(?:does|do|can|should|would)\s+(?:\w+\s+){1,3}(?:work|function|operate))\b", re.I),
    re.compile(r"\b(?:explain\s+the\s+(?:relationship|connection|link)\s+between)\b", re.I),
]

_SIMPLE_PATTERNS = [
    re.compile(r"^(?:hi|hello|hey|yo|sup|thanks|bye|ok|yes|no|sure|okay|cool|nice|great)\s*[.!?]*$", re.I),
    re.compile(r"^(?:open|close|mute|unmute|play|pause|stop|start|run|launch)\s", re.I),
    re.compile(r"^(?:set\s+(?:a\s+)?(?:reminder|alarm|timer))\b", re.I),
    re.compile(r"^(?:what(?:'s| is) the (?:time|date|weather))", re.I),
    re.compile(r"^(?:search|google|look up|find)\s", re.I),
]

_MIN_WORDS_FOR_COT = 6
_MAX_COT_CACHE = 50
_COT_TIMEOUT_SEC = 15


class ReasoningEngine:
    """Generates structured thinking steps before producing a final answer."""

    def __init__(self, groq_service=None):
        self._groq = groq_service
        self._cache: Dict[str, List[Dict[str, str]]] = {}

    def needs_reasoning(self, text: str) -> bool:
        """Heuristic check: does this question benefit from chain-of-thought?"""
        text = text.strip()
        words = text.split()

        if len(words) < _MIN_WORDS_FOR_COT:
            return False

        for pat in _SIMPLE_PATTERNS:
            if pat.search(text):
                return False

        for pat in _COMPLEX_PATTERNS:
            if pat.search(text):
                return True

        # Multi-question signals complexity
        if text.count("?") >= 2:
            return True

        # Long, structured requests often benefit
        if len(words) >= 20 and any(c in text for c in [",", ";", " and ", " or ", " but "]):
            return True

        return False

    def generate_thinking_steps(
        self,
        question: str,
        context: str = "",
        max_steps: int = 5,
    ) -> List[Dict[str, str]]:
        """Generate reasoning steps. Each step has 'title', 'content', and 'confidence'."""
        cache_key = question.strip().lower()[:200]
        if cache_key in self._cache:
            return self._cache[cache_key]

        if not self._groq:
            return []

        t0 = time.time()
        try:
            prompt = (
                "You are a reasoning engine. Break down this question into clear thinking steps.\n"
                "Each step should represent ONE logical step in your reasoning process.\n"
                "Return JSON array:\n"
                '[{"title": "Step title", "content": "Reasoning here", "confidence": "high|medium|low"}, ...]\n\n'
                "Rules:\n"
                f"- Max {max_steps} steps. Be concise — each step 1-3 sentences.\n"
                "- Focus on the REASONING PROCESS, not the final answer.\n"
                "- Include WHY each step matters.\n"
                "- If you're uncertain about something, mark confidence as 'low'.\n"
                "- Step types: 'Clarifying the question', 'Identifying key factors', "
                "'Analyzing trade-offs', 'Considering edge cases', 'Drawing conclusions'\n\n"
                + (f"Context:\n{context[:600]}\n\n" if context else "")
                + f"Question: {question}"
            )
            raw = self._groq._get_completion([
                {"role": "system", "content": "You break complex questions into reasoning steps. Return only valid JSON array."},
                {"role": "user", "content": prompt},
            ], model_task="fast")

            steps = self._parse_steps(raw)
            elapsed = time.time() - t0

            if elapsed > _COT_TIMEOUT_SEC:
                logger.warning("ReasoningEngine took %.0fms (over timeout)", elapsed * 1000)

            # Cache for re-asks
            if len(self._cache) >= _MAX_COT_CACHE:
                oldest = next(iter(self._cache))
                del self._cache[oldest]
            self._cache[cache_key] = steps

            logger.info("ReasoningEngine generated %d steps in %.0fms", len(steps), elapsed * 1000)
            return steps

        except Exception as e:
            logger.warning("ReasoningEngine failed: %s", e)
            return []

    def build_reasoning_context(self, steps: List[Dict[str, str]]) -> str:
        """Convert thinking steps into a context string to inject into the response prompt.
        This is what makes CoT actually improve the answer quality."""
        if not steps:
            return ""
        lines = ["[Your reasoning so far:]"]
        for i, s in enumerate(steps, 1):
            conf = s.get("confidence", "medium")
            title = s.get("title", f"Step {i}")
            content = s.get("content", "")
            lines.append(
                f"  Step {i} ({conf} confidence) — {title}: {content}"
            )
        lines.append("[Use this reasoning to give a thorough, well-structured answer.]")
        return "\n".join(lines)

    @staticmethod
    def _parse_steps(raw: str) -> List[Dict[str, str]]:
        text = (raw or "").strip()
        start = text.find("[")
        end = text.rfind("]") + 1
        if start >= 0 and end > start:
            try:
                arr = json.loads(text[start:end])
                if isinstance(arr, list):
                    return [
                        {
                            "title": str(s.get("title", f"Step {i+1}"))[:100],
                            "content": str(s.get("content", ""))[:500],
                            "confidence": str(s.get("confidence", "medium"))[:10],
                        }
                        for i, s in enumerate(arr)
                        if isinstance(s, dict) and s.get("content")
                    ][:6]
            except (json.JSONDecodeError, TypeError):
                pass
        return []
