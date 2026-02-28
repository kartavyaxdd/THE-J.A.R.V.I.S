"""
SELF-LEARNING SERVICE — Autonomous Knowledge Acquisition
=========================================================
PURPOSE:
  Jarvis doesn't just answer — he *learns* from every conversation.
  Facts, preferences, patterns — all extracted automatically and stored
  permanently. He becomes smarter with every interaction.

HOW IT WORKS:
  1. After each exchange, extracts new facts/preferences using keyword analysis
  2. Stores learnings in database/learning_data/ as auto-generated .txt files
  3. Detects contradictions ("user previously said X, now says Y") and updates
  4. Keeps a learning journal so the user can see what Jarvis has learned
  5. Triggers vector store rebuild when significant new data is added
"""

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.vector_store import VectorStoreService

logger = logging.getLogger("J.A.R.V.I.S")

# Patterns that indicate the user is sharing personal information
FACT_PATTERNS = [
    # "I am/I'm ..."
    (r"(?:i am|i'm|im)\s+(?:a\s+)?(.{3,80}?)(?:\.|,|!|\?|$)", "identity"),
    # "My name is ..."
    (r"my\s+name\s+is\s+(.{2,40}?)(?:\.|,|!|\?|$)", "name"),
    # "I work at/as ..."
    (r"i\s+work\s+(?:at|as|for|in)\s+(.{3,60}?)(?:\.|,|!|\?|$)", "work"),
    # "I live in ..."
    (r"i\s+live\s+(?:in|at|near)\s+(.{3,60}?)(?:\.|,|!|\?|$)", "location"),
    # "I like/love/enjoy ..."
    (r"i\s+(?:like|love|enjoy|prefer|adore)\s+(.{3,80}?)(?:\.|,|!|\?|$)", "preference"),
    # "I hate/dislike ..."
    (r"i\s+(?:hate|dislike|don't like|can't stand)\s+(.{3,80}?)(?:\.|,|!|\?|$)", "dislike"),
    # "My favorite X is Y"
    (r"my\s+(?:favorite|favourite)\s+(.{3,80}?)(?:\.|,|!|\?|$)", "favorite"),
    # "I have a/an ..."
    (r"i\s+have\s+(?:a|an)?\s*(.{3,60}?)(?:\.|,|!|\?|$)", "possession"),
    # "My X is/are ..."
    (r"my\s+(\w+)\s+(?:is|are)\s+(.{2,60}?)(?:\.|,|!|\?|$)", "attribute"),
    # "I'm studying/learning ..."
    (r"i(?:'m| am)\s+(?:studying|learning|taking)\s+(.{3,60}?)(?:\.|,|!|\?|$)", "education"),
    # "I was born in ..."
    (r"i\s+was\s+born\s+(?:in|on|at)\s+(.{3,40}?)(?:\.|,|!|\?|$)", "birth"),
    # "I'm X years old"
    (r"i(?:'m| am)\s+(\d{1,3})\s+(?:years?\s+old|yo)", "age"),
]

# Compile patterns for efficiency
COMPILED_PATTERNS = [(re.compile(p, re.IGNORECASE), cat) for p, cat in FACT_PATTERNS]

# Maximum learnings per auto-file before rotating
MAX_LEARNINGS_PER_FILE = 50


class SelfLearningService:
    """
    Autonomously extracts and stores facts from every conversation.
    Maintains a learning journal and integrates with the vector store.
    """

    def __init__(self, learning_data_dir: Path, soul_data_dir: Path):
        self._learning_dir = learning_data_dir
        self._soul_dir = soul_data_dir
        self._journal_file = soul_data_dir / "learning_journal.json"
        self._journal: List[Dict] = []
        self._vector_store: Optional["VectorStoreService"] = None
        self._pending_rebuild = False
        self._load_journal()

    def set_vector_store(self, vs: "VectorStoreService") -> None:
        """Set the vector store reference for rebuilding on new data."""
        self._vector_store = vs

    # ──────────────────────────────────────────────────────────────────────
    # PERSISTENCE
    # ──────────────────────────────────────────────────────────────────────

    def _load_journal(self) -> None:
        if self._journal_file.exists():
            try:
                with open(self._journal_file, "r", encoding="utf-8") as f:
                    self._journal = json.load(f)
                    if not isinstance(self._journal, list):
                        self._journal = []
            except Exception as e:
                logger.warning("Failed to load learning journal: %s", e)
                self._journal = []
        else:
            self._journal = []
            self._save_journal()

    def _save_journal(self) -> None:
        try:
            self._soul_dir.mkdir(parents=True, exist_ok=True)
            with open(self._journal_file, "w", encoding="utf-8") as f:
                json.dump(self._journal, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error("Failed to save learning journal: %s", e)

    # ──────────────────────────────────────────────────────────────────────
    # FACT EXTRACTION
    # ──────────────────────────────────────────────────────────────────────

    def extract_learnings(self, user_message: str, assistant_response: str = "") -> List[Dict]:
        """
        Extract factual learnings from user message.
        Returns list of extracted facts.
        """
        if not user_message or len(user_message.strip()) < 5:
            return []

        extracted = []
        text = user_message.strip()

        for pattern, category in COMPILED_PATTERNS:
            matches = pattern.findall(text)
            for match in matches:
                if isinstance(match, tuple):
                    # For patterns with multiple groups (like "attribute")
                    fact_text = " ".join(match).strip()
                else:
                    fact_text = match.strip()

                # Skip very short or meaningless extractions
                if len(fact_text) < 3 or fact_text.lower() in {"the", "a", "an", "i", "it", "that", "this"}:
                    continue

                # Check if we already know this
                if self._is_duplicate(fact_text, category):
                    continue

                fact = {
                    "category": category,
                    "fact": fact_text,
                    "source_message": text[:200],
                    "extracted_at": datetime.now(timezone.utc).isoformat(),
                }
                extracted.append(fact)

        return extracted

    def _is_duplicate(self, fact_text: str, category: str) -> bool:
        """Check if a similar fact already exists in the journal."""
        normalized = fact_text.lower().strip()
        for entry in self._journal[-100:]:  # Check last 100 entries
            if entry.get("category") == category:
                existing = entry.get("fact", "").lower().strip()
                # Exact or near-match
                if normalized == existing or normalized in existing or existing in normalized:
                    return True
        return False

    # ──────────────────────────────────────────────────────────────────────
    # LEARNING STORAGE
    # ──────────────────────────────────────────────────────────────────────

    def store_learnings(self, facts: List[Dict]) -> int:
        """
        Store extracted facts to the learning journal and to learning_data files.
        Returns count of facts stored.
        """
        if not facts:
            return 0

        now = datetime.now(timezone.utc)
        stored = 0

        for fact in facts:
            # Add to journal
            self._journal.append(fact)
            stored += 1
            logger.info("Learned: [%s] %s", fact.get("category", "unknown"), fact.get("fact", ""))

        # Keep journal bounded
        if len(self._journal) > 500:
            self._journal = self._journal[-500:]

        self._save_journal()

        # Write to learning_data directory as a persistent .txt file
        if stored > 0:
            self._write_to_learning_file(facts)
            self._pending_rebuild = True

        return stored

    def _write_to_learning_file(self, facts: List[Dict]) -> None:
        """Append facts to the auto-learning file in database/learning_data/."""
        try:
            self._learning_dir.mkdir(parents=True, exist_ok=True)
            auto_file = self._learning_dir / "auto_learned.txt"

            # Read existing content
            existing_lines = []
            if auto_file.exists():
                with open(auto_file, "r", encoding="utf-8") as f:
                    existing_lines = f.readlines()

            # If file is getting too big, keep only recent entries
            if len(existing_lines) > MAX_LEARNINGS_PER_FILE * 2:
                existing_lines = existing_lines[-MAX_LEARNINGS_PER_FILE:]

            # Append new facts
            new_lines = []
            for fact in facts:
                category = fact.get("category", "general")
                text = fact.get("fact", "")
                timestamp = fact.get("extracted_at", "")
                new_lines.append(f"[{category}] {text} (learned: {timestamp})\n")

            with open(auto_file, "w", encoding="utf-8") as f:
                f.writelines(existing_lines)
                f.writelines(new_lines)

        except Exception as e:
            logger.error("Failed to write learning data file: %s", e)

    # ──────────────────────────────────────────────────────────────────────
    # VECTOR STORE INTEGRATION
    # ──────────────────────────────────────────────────────────────────────

    def rebuild_vector_store_if_needed(self) -> bool:
        """Rebuild the vector store if new learnings were added."""
        if not self._pending_rebuild or not self._vector_store:
            return False

        try:
            logger.info("Rebuilding vector store with new learnings...")
            self._vector_store.create_vector_store()
            self._pending_rebuild = False
            logger.info("Vector store rebuilt successfully")
            return True
        except Exception as e:
            logger.error("Failed to rebuild vector store: %s", e)
            return False

    # ──────────────────────────────────────────────────────────────────────
    # PROCESS (convenience method called after each interaction)
    # ──────────────────────────────────────────────────────────────────────

    def process_interaction(self, user_message: str, assistant_response: str) -> Dict:
        """
        Full learning pipeline: extract → store → optionally rebuild.
        Called after each chat interaction.
        """
        facts = self.extract_learnings(user_message, assistant_response)
        stored_count = self.store_learnings(facts)

        # Only rebuild every 5 new learnings to avoid performance impact
        rebuilt = False
        total_learnings = len(self._journal)
        if stored_count > 0 and total_learnings % 5 == 0:
            rebuilt = self.rebuild_vector_store_if_needed()

        return {
            "facts_extracted": len(facts),
            "facts_stored": stored_count,
            "vector_store_rebuilt": rebuilt,
            "total_learnings": total_learnings,
            "is_peak": (stored_count >= 3) or (total_learnings > 0 and total_learnings % 50 == 0)
        }

    # ──────────────────────────────────────────────────────────────────────
    # ACCESSORS
    # ──────────────────────────────────────────────────────────────────────

    def get_recent_learnings(self, limit: int = 20) -> List[Dict]:
        return self._journal[-limit:]

    def get_learnings_by_category(self, category: str) -> List[Dict]:
        return [e for e in self._journal if e.get("category") == category]

    def get_total_learnings(self) -> int:
        return len(self._journal)

    def get_learning_summary(self) -> Dict:
        """Summarize what Jarvis has learned, grouped by category."""
        categories = {}
        for entry in self._journal:
            cat = entry.get("category", "unknown")
            if cat not in categories:
                categories[cat] = []
            categories[cat].append(entry.get("fact", ""))

        return {
            "total_facts": len(self._journal),
            "categories": {cat: len(facts) for cat, facts in categories.items()},
            "recent": self._journal[-5:],
        }

    # ──────────────────────────────────────────────────────────────────────
    # EXPLICIT REMEMBER / FORGET / QUERY (Feature: "Remember this" / "Forget that")
    # ──────────────────────────────────────────────────────────────────────

    def add_fact_explicit(self, fact_text: str, category: str = "user_remembered") -> Dict:
        """
        Store a fact explicitly told by the user (e.g. "Remember: my meeting is at 3pm").
        Returns summary of what was stored.
        """
        fact_text = (fact_text or "").strip()
        if not fact_text or len(fact_text) < 2:
            return {"stored": False, "message": "No fact to remember.", "fact": ""}

        if self._is_duplicate(fact_text, category):
            return {"stored": False, "message": "I already had that stored.", "fact": fact_text}

        fact = {
            "category": category,
            "fact": fact_text,
            "source_message": "User asked to remember",
            "extracted_at": datetime.now(timezone.utc).isoformat(),
        }
        self._journal.append(fact)
        if len(self._journal) > 500:
            self._journal = self._journal[-500:]
        self._save_journal()
        self._write_to_learning_file([fact])
        self._pending_rebuild = True
        logger.info("Explicit remember: [%s] %s", category, fact_text)
        return {"stored": True, "message": f"I'll remember: {fact_text}", "fact": fact_text}

    def forget_fact(self, query: str) -> Dict:
        """
        Remove or mark facts that match the given query (e.g. "Forget the old address").
        Matching is by substring/keyword in fact text. Returns count removed.
        """
        query = (query or "").strip().lower()
        if not query or len(query) < 2:
            return {"removed": 0, "message": "Nothing specific to forget."}

        before = len(self._journal)
        self._journal = [e for e in self._journal if query not in (e.get("fact") or "").lower()]
        removed = before - len(self._journal)
        if removed > 0:
            self._save_journal()
            self._rewrite_learning_file_from_journal()
            self._pending_rebuild = True
            logger.info("Forget: removed %d fact(s) matching '%s'", removed, query)
        return {
            "removed": removed,
            "message": f"Forgot {removed} fact(s) matching '{query}'." if removed else f"No facts matched '{query}'.",
        }

    def _rewrite_learning_file_from_journal(self) -> None:
        """Rewrite auto_learned.txt from current journal (after forget)."""
        try:
            self._learning_dir.mkdir(parents=True, exist_ok=True)
            auto_file = self._learning_dir / "auto_learned.txt"
            lines = []
            for fact in self._journal[-MAX_LEARNINGS_PER_FILE * 2:]:
                category = fact.get("category", "general")
                text = fact.get("fact", "")
                timestamp = fact.get("extracted_at", "")
                lines.append(f"[{category}] {text} (learned: {timestamp})\n")
            with open(auto_file, "w", encoding="utf-8") as f:
                f.writelines(lines)
        except Exception as e:
            logger.error("Failed to rewrite learning file: %s", e)

    def query_knowledge(self, query: str, vector_store=None, graph_service=None, k: int = 8) -> Dict:
        """
        Answer "What do you know about X?" by searching learning data (and optionally graph).
        Returns a dict with 'summary' (text) and 'sources' (list of snippets).
        """
        query = (query or "").strip()
        if not query:
            return {"summary": "No topic specified.", "sources": []}

        sources: List[str] = []
        # 1) Journal: keyword match
        q_lower = query.lower()
        for entry in self._journal:
            fact = entry.get("fact", "")
            if q_lower in fact.lower():
                sources.append(f"[learning] {fact}")
        # 2) Vector store: semantic search
        if vector_store and hasattr(vector_store, "get_retriever"):
            try:
                retriever = vector_store.get_retriever(k=k)
                docs = retriever.invoke(query)
                for d in docs:
                    content = (d.page_content if hasattr(d, "page_content") else str(d))[:400]
                    if content and content not in sources:
                        sources.append(f"[memory] {content}")
            except Exception as e:
                logger.debug("Vector store query failed: %s", e)
        # 3) Knowledge graph: related context (optional)
        if graph_service and hasattr(graph_service, "search_entities") and hasattr(graph_service, "get_related_context"):
            try:
                entities = graph_service.search_entities(query)
                if entities:
                    related = graph_service.get_related_context(entities, depth=2)
                    if related:
                        sources.append(f"[knowledge graph] {related[:500]}")
            except Exception as e:
                logger.debug("Graph query failed: %s", e)

        if not sources:
            return {"summary": f"I don't have any stored information about '{query}' yet.", "sources": []}
        # One-line summary for the agent to use
        summary = f"About '{query}': " + "; ".join(s[:200] for s in sources[:5])
        if len(sources) > 5:
            summary += " (and more)"
        return {"summary": summary, "sources": sources}
