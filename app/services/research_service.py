import json
import logging
import re
from typing import List

from app.services.realtime_service import RealtimeGroqService
from app.services.groq_service import GroqService

logger = logging.getLogger("ResearchService")

class ResearchService:
    """High‑level service that performs multi‑step web research.

    It uses the RealtimeGroqService for Tavily searches and the base GroqService
    for LLM prompting (query generation and briefing synthesis).
    """

    def __init__(self, realtime_service: RealtimeGroqService, groq_service: GroqService):
        self.realtime = realtime_service
        self.groq = groq_service

    # ------------------------------------------------------------------
    # 1️⃣ Generate concise search queries from the user's request
    # ------------------------------------------------------------------
    def generate_queries(self, user_request: str, max_queries: int = 4, context: str = "") -> List[str]:
        """Prompt the LLM to produce a JSON list of search queries."""
        context_prompt = f"\nUser Context/Preferences: {context}" if context else ""
        prompt = f"""
        You are an AI researcher. Based on the user's request and their preferences, generate up to {max_queries} concise search queries that together would retrieve all needed information.
        {context_prompt}
        Return ONLY a JSON list of strings, no extra text.
        Example request: "Explain the impact of climate change on coffee production."
        Output: ["climate change impact on coffee", "coffee production statistics 2024", "climate adaptation strategies for coffee farms"]
        
        User request: "{user_request}"
        """
        try:
            resp = self.groq._get_completion([{"role": "system", "content": prompt}])
            match = re.search(r"\[.*\]", resp.replace('\n', ' '))
            if match:
                queries = json.loads(match.group(0))
                return [str(q).strip() for q in queries if str(q).strip()]
        except Exception as e:
            logger.warning(f"[ResearchService] Query generation failed: {e}")
        # Fallback – just use the original request as a single query
        return [user_request]

    # ------------------------------------------------------------------
    # 2️⃣ Run Tavily searches for each query (Parallel)
    # ------------------------------------------------------------------
    async def run_searches_async(self, queries: List[str], results_per_query: int = 4) -> List[str]:
        """Execute Tavily searches concurrently and return formatted results."""
        import asyncio
        tasks = []
        for q in queries:
            logger.info(f"[ResearchService] Scheduling search for: {q}")
            tasks.append(asyncio.to_thread(self.realtime.search_tavily, q, results_per_query))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        segments = []
        for res in results:
            if isinstance(res, str) and res:
                segments.append(res)
            elif isinstance(res, Exception):
                logger.warning(f"[ResearchService] A search task failed: {res}")
        return segments

    def run_searches(self, queries: List[str], results_per_query: int = 4) -> List[str]:
        """Synchronous wrapper for run_searches_async."""
        import asyncio
        try:
            return asyncio.run(self.run_searches_async(queries, results_per_query))
        except RuntimeError:
            # If already in an event loop (like LangGraph/FastAPI), use the current one
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Sequential fallback for sync nodes in async environments
                segments = []
                for q in queries:
                    segments.append(self.realtime.search_tavily(q, results_per_query))
                return segments
            return asyncio.run(self.run_searches_async(queries, results_per_query))

    # ------------------------------------------------------------------
    # 3️⃣ Synthesize a briefing from the raw search snippets
    # ------------------------------------------------------------------
    def synthesize_briefing(self, raw_segments: List[str], context: str = "") -> str:
        """Prompt the LLM to turn raw search results into a structured briefing."""
        if not raw_segments:
            return "No information could be retrieved."
        combined = "\n\n".join(raw_segments)
        context_prompt = f"\nUser Context/Preferences: {context}" if context else ""
        prompt = f"""
        You are an AI research assistant. Using the following raw web‑search excerpts, create a well‑structured briefing for the user.
        {context_prompt}
        - Include clear headings.
        - Highlight the most important facts, dates, names.
        - If this is a recommendation (e.g., movies), explain WHY it matches the user's tastes.
        - Keep the response concise (≈300 words).
        
        Raw excerpts:\n{combined[:8000]}
        """
        try:
            briefing = self.groq._get_completion([{"role": "system", "content": prompt}])
            return briefing.strip()
        except Exception as e:
            logger.error(f"[ResearchService] Briefing synthesis failed: {e}")
            return "Error synthesizing briefing."
