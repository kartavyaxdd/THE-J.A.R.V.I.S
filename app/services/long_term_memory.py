"""
LONG-TERM MEMORY ENGINE — Episodic + Semantic Recall  (v2 — bulletproof)
=========================================================================
Jarvis remembers every conversation as an EPISODE with temporal awareness.
"What did we talk about last Tuesday?" "When did I mention my interview?"
"What have we discussed about Python this month?"

v2 improvements over v1:
  - Vector-store backed semantic search (FAISS embeddings)
  - Temporal query parsing ("last week", "yesterday", "in February")
  - Hybrid scoring: keyword + semantic + recency + topic overlap
  - Episode consolidation (merge short follow-ups)
  - Auto-indexing new episodes into vector store
  - Thread-safe background recording
  - Robust fallback when vector store unavailable
"""

import json
import logging
import re
import threading
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger("J.A.R.V.I.S")

MAX_EPISODES = 2000
CONSOLIDATION_GAP_SEC = 600  # episodes within 10 min of same session = merge
MIN_MESSAGES_TO_RECORD = 2

# Temporal keywords → relative days lookup
_TEMPORAL_MAP = {
    "today": 0, "yesterday": 1, "day before yesterday": 2,
    "this week": 7, "last week": 14, "this month": 31,
    "last month": 60, "this year": 365,
    "recently": 7, "few days ago": 5, "couple days ago": 3,
}
_TEMPORAL_RE = re.compile(
    r"(\d+)\s*(day|days|week|weeks|month|months|hour|hours)\s*ago",
    re.I,
)
_DAY_NAMES = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}


class Episode:
    __slots__ = ("id", "session_id", "timestamp", "summary", "topics",
                 "entities", "message_count", "mood", "device", "key_phrases")

    def __init__(self, **kw):
        self.id: str             = kw.get("id", "")
        self.session_id: str     = kw.get("session_id", "")
        self.timestamp: float    = kw.get("timestamp", time.time())
        self.summary: str        = kw.get("summary", "")
        self.topics: List[str]   = kw.get("topics", [])
        self.entities: List[str] = kw.get("entities", [])
        self.message_count: int  = kw.get("message_count", 0)
        self.mood: str           = kw.get("mood", "neutral")
        self.device: str         = kw.get("device", "")
        self.key_phrases: List[str] = kw.get("key_phrases", [])

    def to_dict(self) -> dict:
        return {s: getattr(self, s) for s in self.__slots__}

    @classmethod
    def from_dict(cls, d: dict) -> "Episode":
        return cls(**{k: d[k] for k in cls.__slots__ if k in d})

    @property
    def date_str(self) -> str:
        return datetime.fromtimestamp(self.timestamp).strftime("%Y-%m-%d")

    @property
    def time_str(self) -> str:
        return datetime.fromtimestamp(self.timestamp).strftime("%I:%M %p")

    @property
    def day_name(self) -> str:
        return datetime.fromtimestamp(self.timestamp).strftime("%A")

    @property
    def searchable_text(self) -> str:
        """Combined text blob for keyword and vector search."""
        parts = [self.summary]
        if self.topics:
            parts.append("Topics: " + ", ".join(self.topics))
        if self.entities:
            parts.append("Entities: " + ", ".join(self.entities))
        if self.key_phrases:
            parts.append("Key phrases: " + ", ".join(self.key_phrases))
        return " | ".join(parts)


class LongTermMemory:
    """Episodic memory — indexes every conversation for temporal + semantic recall."""

    def __init__(self, soul_data_dir: Path, groq_service=None, vector_store=None):
        self._dir = soul_data_dir
        self._db_file = soul_data_dir / "episodes.json"
        self._groq = groq_service
        self._vector_store = vector_store
        self._episodes: List[Episode] = []
        self._lock = threading.Lock()
        self._load()
        logger.info("LongTermMemory loaded (%d episodes)", len(self._episodes))

    # ── Persistence ────────────────────────────────────────────────────

    def _load(self):
        if self._db_file.exists():
            try:
                with open(self._db_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._episodes = [Episode.from_dict(e) for e in data]
                return
            except Exception as e:
                logger.warning("Failed to load episodes: %s", e)
        self._episodes = []

    def _save(self):
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            with open(self._db_file, "w", encoding="utf-8") as f:
                json.dump([e.to_dict() for e in self._episodes], f,
                          indent=1, ensure_ascii=False)
        except Exception as e:
            logger.error("Failed to save episodes: %s", e)

    # ── Episode Creation ───────────────────────────────────────────────

    def record_episode(
        self,
        session_id: str,
        messages: list,
        mood: str = "neutral",
        device: str = "",
    ) -> Optional[Episode]:
        """Summarise a finished conversation and store it as an episode."""
        if not messages or len(messages) < MIN_MESSAGES_TO_RECORD:
            return None

        transcript_lines = []
        for m in messages[-30:]:
            if isinstance(m, dict):
                role = m.get("role", "user")
                content = m.get("content", "")
            else:
                role = getattr(m, "role", "user")
                content = getattr(m, "content", "")
            content = str(content)[:300]
            transcript_lines.append(f"{role}: {content}")
        transcript = "\n".join(transcript_lines)

        summary, topics, entities, key_phrases = self._summarise(transcript)
        if not summary:
            first_user = next((l for l in transcript_lines if l.startswith("user:")), "")
            summary = first_user[:150] or "Conversation"

        ep = Episode(
            id=f"ep_{session_id}_{int(time.time())}",
            session_id=session_id,
            timestamp=time.time(),
            summary=summary,
            topics=topics,
            entities=entities,
            message_count=len(messages),
            mood=mood,
            device=device,
            key_phrases=key_phrases,
        )

        with self._lock:
            existing = next((e for e in self._episodes if e.session_id == session_id), None)
            if existing:
                # Consolidate: update the existing episode instead of creating a duplicate
                existing.summary = ep.summary
                existing.topics = ep.topics
                existing.entities = ep.entities
                existing.message_count = ep.message_count
                existing.mood = ep.mood
                existing.key_phrases = ep.key_phrases
                existing.timestamp = ep.timestamp
                ep = existing
            else:
                self._episodes.append(ep)

            if len(self._episodes) > MAX_EPISODES:
                self._episodes = self._episodes[-MAX_EPISODES:]
            self._save()

        # Index into vector store for semantic search
        self._index_episode(ep)

        logger.info("Recorded episode %s: %s", ep.id, summary[:60])
        return ep

    def _index_episode(self, ep: Episode):
        """Push episode into the FAISS vector store for semantic retrieval."""
        if not self._vector_store:
            return
        try:
            from langchain_core.documents import Document
            doc = Document(
                page_content=ep.searchable_text,
                metadata={
                    "source": f"episode_{ep.id}",
                    "episode_id": ep.id,
                    "session_id": ep.session_id,
                    "timestamp": ep.timestamp,
                    "date": ep.date_str,
                },
            )
            self._vector_store.add_documents_and_save([doc])
        except Exception as e:
            logger.debug("Episode vector indexing failed (non-critical): %s", e)

    def _summarise(self, transcript: str) -> Tuple[str, List[str], List[str], List[str]]:
        """Use LLM to generate summary, topics, entities, and key phrases."""
        if not self._groq:
            return ("", [], [], [])
        try:
            prompt_text = (
                "Summarise this conversation in 1-2 concise sentences.\n"
                "Extract:\n"
                "- Up to 5 topic keywords (broad categories)\n"
                "- Up to 5 named entities (people, places, tools, companies, projects)\n"
                "- Up to 5 key phrases (specific things discussed, questions asked, decisions made)\n"
                "Return ONLY valid JSON:\n"
                '{"summary": "...", "topics": [...], "entities": [...], "key_phrases": [...]}\n\n'
                f"Transcript:\n{transcript[:2500]}"
            )
            raw = self._groq._get_completion([
                {"role": "system", "content": "You extract structured summaries from conversations. Return only valid JSON."},
                {"role": "user", "content": prompt_text},
            ], model_task="fast")

            text = (raw or "").strip()
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                obj = json.loads(text[start:end])
                return (
                    str(obj.get("summary", ""))[:300],
                    [str(t)[:50] for t in obj.get("topics", [])][:5],
                    [str(e)[:50] for e in obj.get("entities", [])][:5],
                    [str(p)[:80] for p in obj.get("key_phrases", [])][:5],
                )
        except Exception as e:
            logger.debug("Episode summarisation failed: %s", e)
        return ("", [], [], [])

    # ── Temporal Query Parsing ─────────────────────────────────────────

    @staticmethod
    def _parse_temporal_hint(query: str) -> Optional[int]:
        """Extract a 'days back' hint from a natural language query.
        Returns number of days to look back, or None."""
        q = query.lower().strip()

        for phrase, days in _TEMPORAL_MAP.items():
            if phrase in q:
                return days

        m = _TEMPORAL_RE.search(q)
        if m:
            n = int(m.group(1))
            unit = m.group(2).lower().rstrip("s")
            if unit == "day":
                return n
            elif unit == "week":
                return n * 7
            elif unit == "month":
                return n * 30
            elif unit == "hour":
                return max(1, n // 24)

        for day_name, weekday in _DAY_NAMES.items():
            if day_name in q:
                today_wd = datetime.now().weekday()
                diff = (today_wd - weekday) % 7
                if diff == 0:
                    diff = 7
                return diff + 1  # +1 buffer to be inclusive

        return None

    # ── Recall (Hybrid Search) ─────────────────────────────────────────

    def recall(self, query: str, limit: int = 5, days: Optional[int] = None) -> List[Dict]:
        """Hybrid keyword + semantic + temporal search over episodes."""
        # Auto-detect temporal hint if days not explicitly given
        if days is None:
            days = self._parse_temporal_hint(query)

        cutoff = 0.0
        if days:
            cutoff = time.time() - (days * 86400)

        query_lower = query.lower()
        query_words = [w for w in query_lower.split() if len(w) >= 3]

        # 1) Keyword scoring over all episodes
        keyword_scored: Dict[str, float] = {}
        for ep in self._episodes:
            if ep.timestamp < cutoff:
                continue
            score = self._keyword_score(query_words, ep)
            if score > 0.05:
                keyword_scored[ep.id] = score

        # 2) Semantic scoring via vector store
        semantic_scored: Dict[str, float] = {}
        try:
            if self._vector_store and self._vector_store.vector_store:
                retriever = self._vector_store.get_retriever(k=min(limit * 3, 15))
                docs = retriever.invoke(query)
                for i, doc in enumerate(docs):
                    ep_id = doc.metadata.get("episode_id", "")
                    if ep_id:
                        rank_score = 1.0 - (i * 0.08)
                        semantic_scored[ep_id] = max(rank_score, 0.2)
        except Exception as e:
            logger.debug("Semantic memory recall failed (falling back to keyword): %s", e)

        # 3) Merge scores: keyword (40%) + semantic (40%) + recency (20%)
        all_ids = set(keyword_scored.keys()) | set(semantic_scored.keys())
        final_scored: List[Tuple[float, Episode]] = []

        ep_map = {ep.id: ep for ep in self._episodes}
        for ep_id in all_ids:
            ep = ep_map.get(ep_id)
            if not ep or ep.timestamp < cutoff:
                continue
            kw = keyword_scored.get(ep_id, 0)
            sem = semantic_scored.get(ep_id, 0)
            recency = self._recency_score(ep.timestamp)
            combined = (kw * 0.4) + (sem * 0.4) + (recency * 0.2)
            final_scored.append((combined, ep))

        # If no vector results, fall back to pure keyword + recency
        if not semantic_scored:
            for ep in self._episodes:
                if ep.id in all_ids or ep.timestamp < cutoff:
                    continue
                kw = self._keyword_score(query_words, ep)
                if kw > 0.05:
                    recency = self._recency_score(ep.timestamp)
                    combined = (kw * 0.7) + (recency * 0.3)
                    final_scored.append((combined, ep))

        final_scored.sort(key=lambda x: x[0], reverse=True)
        results = []
        seen_sessions = set()
        for score, ep in final_scored:
            if ep.session_id in seen_sessions:
                continue
            seen_sessions.add(ep.session_id)
            results.append({
                **ep.to_dict(),
                "relevance": round(score, 3),
                "when": self._human_time(ep.timestamp),
            })
            if len(results) >= limit:
                break
        return results

    def recall_recent(self, limit: int = 10) -> List[Dict]:
        recent = sorted(self._episodes, key=lambda e: e.timestamp, reverse=True)[:limit]
        return [{**e.to_dict(), "when": self._human_time(e.timestamp)} for e in recent]

    def recall_by_date(self, date_str: str) -> List[Dict]:
        matches = [e for e in self._episodes if e.date_str == date_str]
        return [{**e.to_dict(), "when": self._human_time(e.timestamp)} for e in matches]

    def recall_by_topic(self, topic: str, limit: int = 10) -> List[Dict]:
        topic_lower = topic.lower()
        matches = [
            e for e in self._episodes
            if any(topic_lower in t.lower() for t in e.topics)
            or topic_lower in e.summary.lower()
            or any(topic_lower in p.lower() for p in e.key_phrases)
        ]
        matches.sort(key=lambda e: e.timestamp, reverse=True)
        return [{**e.to_dict(), "when": self._human_time(e.timestamp)} for e in matches[:limit]]

    def get_timeline(self, days: int = 30) -> Dict[str, List[Dict]]:
        cutoff = time.time() - (days * 86400)
        timeline: Dict[str, List[Dict]] = {}
        for ep in self._episodes:
            if ep.timestamp >= cutoff:
                day = ep.date_str
                if day not in timeline:
                    timeline[day] = []
                timeline[day].append({
                    "id": ep.id, "time": ep.time_str,
                    "summary": ep.summary, "topics": ep.topics, "mood": ep.mood,
                })
        return dict(sorted(timeline.items(), reverse=True))

    # ── Context for Prompt ─────────────────────────────────────────────

    def get_memory_context_for_prompt(self, query: str = "", limit: int = 3) -> str:
        """Generate a memory context string for the LLM system prompt."""
        parts = []

        recent = self.recall_recent(3)
        if recent:
            lines = [f"- {r['when']}: {r['summary']}" for r in recent]
            parts.append("Recent conversations:\n" + "\n".join(lines))

        if query:
            relevant = self.recall(query, limit=limit, days=90)
            relevant = [r for r in relevant if r["id"] not in {rec["id"] for rec in recent}]
            if relevant:
                lines = [f"- {r['when']}: {r['summary']}" for r in relevant]
                parts.append("Related past conversations:\n" + "\n".join(lines))

        return "\n\n".join(parts) if parts else ""

    # ── Insights / Analytics ───────────────────────────────────────────

    def get_stats(self) -> Dict:
        if not self._episodes:
            return {"total_episodes": 0}
        all_topics = [t for e in self._episodes for t in e.topics]
        topic_counts = Counter(all_topics).most_common(10)
        return {
            "total_episodes": len(self._episodes),
            "oldest": self._human_time(self._episodes[0].timestamp),
            "newest": self._human_time(self._episodes[-1].timestamp),
            "total_messages_remembered": sum(e.message_count for e in self._episodes),
            "unique_topics": len(set(all_topics)),
            "top_topics": [{"topic": t, "count": c} for t, c in topic_counts],
            "episodes_this_week": sum(
                1 for e in self._episodes
                if time.time() - e.timestamp < 604800
            ),
        }

    def get_topic_trends(self, days: int = 30) -> List[Dict]:
        """Return topic frequency over the last N days."""
        cutoff = time.time() - (days * 86400)
        counter = Counter()
        for ep in self._episodes:
            if ep.timestamp >= cutoff:
                counter.update(ep.topics)
        return [{"topic": t, "count": c} for t, c in counter.most_common(20)]

    # ── Scoring Helpers ────────────────────────────────────────────────

    @staticmethod
    def _keyword_score(query_words: List[str], ep: Episode) -> float:
        """Multi-field keyword matching with weighted fields."""
        if not query_words:
            return 0.0

        summary_lower = ep.summary.lower()
        topics_lower = " ".join(ep.topics).lower()
        entities_lower = " ".join(ep.entities).lower()
        phrases_lower = " ".join(ep.key_phrases).lower()
        all_text = f"{summary_lower} {topics_lower} {entities_lower} {phrases_lower}"

        hits = 0
        for w in query_words:
            if w in summary_lower:
                hits += 2.0
            if w in topics_lower:
                hits += 1.5
            if w in entities_lower:
                hits += 1.5
            if w in phrases_lower:
                hits += 1.0

        # Normalize by number of query words
        return min(hits / (len(query_words) * 2.0), 1.0)

    @staticmethod
    def _recency_score(timestamp: float) -> float:
        """Exponential decay based on age. Today=1.0, 30 days ago≈0.3."""
        age_days = (time.time() - timestamp) / 86400
        if age_days < 0.1:
            return 1.0
        import math
        return max(0.1, math.exp(-0.04 * age_days))

    @staticmethod
    def _human_time(ts: float) -> str:
        now = time.time()
        diff = now - ts
        dt = datetime.fromtimestamp(ts)

        if diff < 60:
            return "just now"
        elif diff < 3600:
            return f"{int(diff / 60)} minutes ago"
        elif diff < 86400:
            return f"{int(diff / 3600)} hours ago"
        elif diff < 172800:
            return f"yesterday at {dt.strftime('%I:%M %p')}"
        elif diff < 604800:
            return f"{dt.strftime('%A')} at {dt.strftime('%I:%M %p')}"
        elif diff < 2592000:
            return f"{int(diff / 86400)} days ago ({dt.strftime('%b %d')})"
        else:
            return dt.strftime("%b %d, %Y")
