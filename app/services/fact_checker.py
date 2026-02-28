"""
FACT VERIFICATION ENGINE — Multi-Source Cross-Referencing
=========================================================
Before stating important facts, Jarvis can verify them across multiple
web sources and assign a confidence score.

How it works:
  1. Extract the core claim from the user's question or Jarvis's response
  2. Run multiple search queries from different angles
  3. Cross-reference the results
  4. Assign a confidence rating: HIGH / MEDIUM / LOW / UNVERIFIABLE
  5. Return the verdict with source citations
"""

import json
import logging
import time
from typing import Dict, List, Optional

logger = logging.getLogger("J.A.R.V.I.S")

CONFIDENCE_LEVELS = {
    "high":         "Multiple reliable sources agree",
    "medium":       "Some sources support this, but not all agree",
    "low":          "Limited or conflicting evidence",
    "unverifiable": "Could not find sufficient sources to verify",
}


class FactChecker:
    """Cross-references claims against multiple web sources."""

    def __init__(self, groq_service=None, research_service=None):
        self._groq = groq_service
        self._research = research_service
        logger.info("FactChecker initialised")

    def verify(self, claim: str, context: str = "") -> Dict:
        """
        Verify a factual claim. Returns:
        {
            "claim": str,
            "verdict": str,         # "true", "false", "partially_true", "unverifiable"
            "confidence": str,      # "high", "medium", "low", "unverifiable"
            "explanation": str,
            "sources": [{"title": str, "snippet": str}],
            "checked_at": str,
        }
        """
        t0 = time.time()

        if not self._groq:
            return self._empty_result(claim, "No LLM available")

        # Step 1: Extract the core factual claim
        core_claim = self._extract_claim(claim, context)
        if not core_claim:
            return self._empty_result(claim, "Could not identify a verifiable claim")

        # Step 2: Search for evidence
        evidence = self._gather_evidence(core_claim)

        # Step 3: Analyse and produce verdict
        result = self._analyse(core_claim, evidence)
        result["checked_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        result["elapsed_ms"] = int((time.time() - t0) * 1000)

        logger.info("FactChecker: '%s' → %s (%s) in %dms",
                     core_claim[:50], result["verdict"], result["confidence"], result["elapsed_ms"])
        return result

    def quick_check(self, claim: str) -> Dict:
        """Lightweight check using LLM knowledge only (no web search)."""
        if not self._groq:
            return self._empty_result(claim, "No LLM available")

        try:
            raw = self._groq._get_completion([
                {
                    "role": "system",
                    "content": (
                        "You are a fact checker. Evaluate this claim using your knowledge.\n"
                        "Return JSON: {\"verdict\": \"true|false|partially_true|uncertain\", "
                        "\"confidence\": \"high|medium|low\", \"explanation\": \"brief reason\"}"
                    ),
                },
                {"role": "user", "content": f"Claim: {claim}"},
            ], model_task="fast")

            text = (raw or "").strip()
            start, end = text.find("{"), text.rfind("}") + 1
            if start >= 0 and end > start:
                obj = json.loads(text[start:end])
                return {
                    "claim": claim,
                    "verdict": obj.get("verdict", "uncertain"),
                    "confidence": obj.get("confidence", "low"),
                    "explanation": obj.get("explanation", ""),
                    "sources": [],
                    "method": "llm_knowledge",
                }
        except Exception as e:
            logger.debug("Quick check failed: %s", e)

        return self._empty_result(claim, "Analysis failed")

    # ── Internal ───────────────────────────────────────────────────────

    def _extract_claim(self, text: str, context: str = "") -> Optional[str]:
        try:
            raw = self._groq._get_completion([
                {
                    "role": "system",
                    "content": (
                        "Extract the core factual claim from this text. "
                        "Return ONLY the claim as a single declarative sentence. "
                        "If there's no verifiable fact, return 'NONE'."
                    ),
                },
                {"role": "user", "content": f"Text: {text}\nContext: {context[:200]}"},
            ], model_task="fast")
            result = (raw or "").strip().strip('"').strip("'")
            if result.upper() == "NONE" or len(result) < 5:
                return None
            return result
        except Exception:
            return text[:200]

    def _gather_evidence(self, claim: str) -> List[str]:
        """Search for evidence using the research service."""
        if not self._research:
            return []

        try:
            queries = [
                claim,
                f"is it true that {claim}",
                f"{claim} fact check",
            ]
            segments = self._research.run_searches(queries[:3], results_per_query=3)
            return segments
        except Exception as e:
            logger.debug("Evidence gathering failed: %s", e)
            return []

    def _analyse(self, claim: str, evidence: List[str]) -> Dict:
        """Use LLM to cross-reference evidence and produce a verdict."""
        evidence_text = "\n\n".join(f"Source {i+1}:\n{e[:500]}" for i, e in enumerate(evidence[:6]))

        if not evidence_text.strip():
            return {
                "claim": claim,
                "verdict": "unverifiable",
                "confidence": "unverifiable",
                "explanation": "No web sources found to verify this claim.",
                "sources": [],
                "method": "web_search",
            }

        try:
            raw = self._groq._get_completion([
                {
                    "role": "system",
                    "content": (
                        "You are a rigorous fact checker. Analyse the evidence and determine "
                        "if the claim is true, false, partially_true, or unverifiable.\n"
                        "Return JSON:\n"
                        "{\n"
                        "  \"verdict\": \"true|false|partially_true|unverifiable\",\n"
                        "  \"confidence\": \"high|medium|low\",\n"
                        "  \"explanation\": \"2-3 sentence explanation citing evidence\",\n"
                        "  \"sources\": [{\"title\": \"source name\", \"snippet\": \"key quote\"}]\n"
                        "}"
                    ),
                },
                {
                    "role": "user",
                    "content": f"Claim: {claim}\n\nEvidence:\n{evidence_text}",
                },
            ], model_task="fast")

            text = (raw or "").strip()
            start, end = text.find("{"), text.rfind("}") + 1
            if start >= 0 and end > start:
                obj = json.loads(text[start:end])
                return {
                    "claim": claim,
                    "verdict": obj.get("verdict", "unverifiable"),
                    "confidence": obj.get("confidence", "low"),
                    "explanation": obj.get("explanation", ""),
                    "sources": obj.get("sources", [])[:5],
                    "method": "web_search",
                }
        except Exception as e:
            logger.warning("Fact analysis failed: %s", e)

        return {
            "claim": claim,
            "verdict": "unverifiable",
            "confidence": "low",
            "explanation": "Analysis could not be completed.",
            "sources": [],
            "method": "web_search",
        }

    @staticmethod
    def _empty_result(claim: str, reason: str) -> Dict:
        return {
            "claim": claim,
            "verdict": "unverifiable",
            "confidence": "unverifiable",
            "explanation": reason,
            "sources": [],
            "method": "none",
        }
