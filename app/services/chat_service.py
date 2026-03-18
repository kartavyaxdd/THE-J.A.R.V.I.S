import json
import logging
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import List, Optional, Dict, Iterator, Union
import uuid
from config import CHATS_DATA_DIR, MAX_CHAT_HISTORY_TURNS, SOUL_LEARNING_ENABLED
from app.services.thread_manager import ThreadManager
# SettingsService is imported lazily to avoid circular imports at module load time

# Maximum number of sessions to keep in memory at once.
# When exceeded, the least-recently-used session is saved to disk and evicted.
MAX_SESSIONS_IN_MEMORY = 50

# Device used when no device info is provided (existing sessions / API access)
DEFAULT_DEVICE_ID   = "default"
DEFAULT_DEVICE_NAME = "Desktop"
from app.models import ChatMessage, ChatHistory
from app.services.groq_service import GroqService
from app.services.gemini_service import GeminiService
from app.services.realtime_service import RealtimeGroqService
from app.services.personality_engine import PersonalityEngine
from app.services.self_learning_service import SelfLearningService
from app.services.context_awareness_service import ContextAwarenessService
from app.services.introspection_service import IntrospectionService
from app.services.graph_service import GraphService

logger = logging.getLogger("J.A.R.V.I.S")

SAVE_EVERY_N_CHUNKS = 5

# ==================================================================================
# CHAT SERVICE CLASS
# ==================================================================================

class ChatService:

    def __init__(
        self,
        groq_service: GroqService,
        gemini_service: Optional[GeminiService] = None,
        realtime_service: RealtimeGroqService = None,
        memory_service=None,
        personality_engine: Optional[PersonalityEngine] = None,
        self_learning_service: Optional[SelfLearningService] = None,
        context_awareness_service: Optional[ContextAwarenessService] = None,
        introspection_service: Optional[IntrospectionService] = None,
        graph_service: Optional[GraphService] = None,
        person_intelligence_service=None,
        social_memory_service=None,
        social_assistant_service=None,
    ):
        self.groq_service = groq_service
        self.gemini_service = gemini_service
        self.realtime_service = realtime_service
        # OrderedDict gives O(1) LRU eviction: move_to_end on access, popitem(last=False) to evict oldest.
        self.sessions: OrderedDict[str, List[ChatMessage]] = OrderedDict()

        # Soul services (optional — graceful degradation if not provided)
        self._memory = memory_service
        self._personality = personality_engine
        self._learning = self_learning_service
        self._context = context_awareness_service
        self._introspection = introspection_service
        self._graph = graph_service
        self._person_intelligence = person_intelligence_service
        self._social_memory = social_memory_service
        self._social_assistant = social_assistant_service
        # Tier 1 Foundation services (set after init via properties)
        self._ltm = None      # LongTermMemory
        self._goals = None    # GoalService
        # Maps session_id → {device_id, device_name, created_at}
        self._session_meta: Dict[str, dict] = {}
        self._pending_save_sessions: set[str] = set()
        self._pending_save_lock = threading.Lock()

    # ── Device helpers ─────────────────────────────────────────────────────

    def _device_dir(self, device_id: str) -> Path:
        """Return (and create) the subfolder for a given device."""
        d = CHATS_DATA_DIR / device_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _session_filepath(self, session_id: str, device_id: str) -> Path:
        safe = session_id.replace("-", "").replace(" ", "")
        return self._device_dir(device_id) / f"chat_{safe}.json"

    def _find_session_file(self, session_id: str) -> Optional[Path]:
        """Search all device subdirs and the legacy root for a session file."""
        safe = session_id.replace("-", "").replace(" ", "")
        filename = f"chat_{safe}.json"
        # Check the device we already know
        meta = self._session_meta.get(session_id)
        if meta:
            p = self._device_dir(meta["device_id"]) / filename
            if p.exists():
                return p
        # Search all device subdirectories
        for subdir in CHATS_DATA_DIR.iterdir():
            if subdir.is_dir():
                p = subdir / filename
                if p.exists():
                    return p
        # Legacy: session stored directly in CHATS_DATA_DIR root
        p = CHATS_DATA_DIR / filename
        if p.exists():
            return p
        return None

    def _touch(self, session_id: str) -> None:
        """Mark session as most-recently-used and evict the oldest if over the limit."""
        if session_id in self.sessions:
            self.sessions.move_to_end(session_id)
        if len(self.sessions) > MAX_SESSIONS_IN_MEMORY:
            try:
                oldest_id, _ = next(iter(self.sessions.items()))
                self.save_chat_session(oldest_id)
                del self.sessions[oldest_id]
                logger.debug("LRU evicted session %s from memory", oldest_id)
            except KeyError:
                # Session was already removed by another thread
                logger.debug("Session %s already evicted by another thread", oldest_id)

    def validate_session_id(self, session_id: str) -> bool:
        if not session_id or not session_id.strip():
            return False
        if ".." in session_id or "/" in session_id or "\\" in session_id:
            return False
        if len(session_id) > 255:
            return False
        return True

    def load_session_from_disk(self, session_id: str) -> bool:
        filepath = self._find_session_file(session_id)
        if not filepath:
            return False
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                chat_dict = json.load(f)
            messages = [
                ChatMessage(role=msg.get("role"), content=msg.get("content"))
                for msg in chat_dict.get("messages", [])
            ]
            self.sessions[session_id] = messages
            # Restore device metadata if present
            if session_id not in self._session_meta:
                self._session_meta[session_id] = {
                    "device_id":   chat_dict.get("device_id",   DEFAULT_DEVICE_ID),
                    "device_name": chat_dict.get("device_name", DEFAULT_DEVICE_NAME),
                    "created_at":  chat_dict.get("created_at",  0.0),
                    "chat_provider": chat_dict.get("chat_provider", ""),
                }
            return True
        except Exception as e:
            logger.warning("Failed to load session %s from disk: %s", session_id, e)
            return False

    def get_or_create_session(
        self,
        session_id: Optional[str] = None,
        device_id: str = DEFAULT_DEVICE_ID,
        device_name: str = DEFAULT_DEVICE_NAME,
    ) -> str:
        if not session_id:
            new_session_id = str(uuid.uuid4())
            self.sessions[new_session_id] = []
            self._session_meta[new_session_id] = {
                "device_id":  device_id,
                "device_name": device_name,
                "created_at": time.time(),
            }
            self._touch(new_session_id)
            return new_session_id

        if not self.validate_session_id(session_id):
            raise ValueError(f"Invalid session id format: {session_id}")

        if session_id in self.sessions:
            # Update device info if a real device is connecting
            if device_id != DEFAULT_DEVICE_ID:
                self._session_meta.setdefault(session_id, {})["device_id"]   = device_id
                self._session_meta.setdefault(session_id, {})["device_name"] = device_name
            self._touch(session_id)
            return session_id

        if self.load_session_from_disk(session_id):
            self._touch(session_id)
            return session_id

        self.sessions[session_id] = []
        self._session_meta[session_id] = {
            "device_id":  device_id,
            "device_name": device_name,
            "created_at": time.time(),
        }
        self._touch(session_id)
        return session_id

    def add_message(self, session_id: str, role: str, content: str):
        if session_id not in self.sessions:
            self.sessions[session_id] = []
        self.sessions[session_id].append(ChatMessage(role=role, content=content))
        self._touch(session_id)

    def get_session_device_name(self, session_id: str) -> str:
        return self._session_meta.get(session_id, {}).get("device_name", DEFAULT_DEVICE_NAME)

    def _get_chat_provider(self, session_id: str, allow_gemini: bool = False):
        meta = self._session_meta.setdefault(session_id, {})
        if not allow_gemini or not self.gemini_service or not self.gemini_service.is_configured():
            meta["chat_provider"] = "groq"
            return "groq", self.groq_service

        chosen = (meta.get("chat_provider") or "").strip().lower()
        if chosen == "groq":
            return "groq", self.groq_service
        if chosen == "gemini":
            return "gemini", self.gemini_service

        meta["chat_provider"] = "gemini"
        return "gemini", self.gemini_service

    def _looks_like_provider_failure(self, text: str) -> bool:
        normalized = (text or "").strip().lower()
        if not normalized:
            return True
        failure_markers = (
            "i'm sorry, i'm having trouble processing your request",
            "i'm sorry, i'm having trouble streaming the response",
            "error:",
        )
        return any(marker in normalized for marker in failure_markers)

    def get_chat_history(self, session_id: str) -> List[ChatMessage]:
        return self.sessions.get(session_id, [])

    def format_history_for_llm(self, session_id: str, exclude_last: bool = False) -> List[tuple]:

        messages = self.get_chat_history(session_id)
        history = []

        messages_to_process = messages[:-1] if exclude_last and messages else messages

        i = 0
        while i < len(messages_to_process) - 1:
            user_msg = messages_to_process[i]
            ai_msg = messages_to_process[i + 1]

            if user_msg.role == "user" and ai_msg.role == "assistant":
                history.append((user_msg.content, ai_msg.content))
                i += 2
            else:
                i += 1

        # Use runtime setting if available, otherwise fall back to config default
        try:
            from app.services.settings_service import SettingsService
            limit = SettingsService.get().get_value("max_history_turns", MAX_CHAT_HISTORY_TURNS)
        except Exception:
            limit = MAX_CHAT_HISTORY_TURNS

        if len(history) > limit:
            history = history[-limit:]

        return history

    # ──────────────────────────────────────────────────────────────────────
    # SOUL CONTEXT BUILDER — gathers live state from all soul services
    # ──────────────────────────────────────────────────────────────────────

    # Hard ceiling: ~1200 tokens ≈ 4800 chars of soul context.
    # Prevents prompt bloat from degrading response quality.
    _SOUL_BUDGET_CHARS = 4800

    def _build_soul_context(self, query: str = "") -> str:
        """
        Gather context from all soul services sequentially, assembling in priority
        order within a hard character budget (~1200 tokens / 4800 chars).
        Sequential is safer than parallel here: this function is already called
        from a background thread (asyncio.to_thread or IO pool), so there is no
        event-loop blocking, and nested pool submissions are avoided entirely.
        """
        sources = [
            (self._memory,       lambda: self._memory.get_mood_context_for_prompt()),
            (self._personality,  lambda: self._personality.get_personality_context()),
            (self._context,      lambda: self._context.get_situational_context()),
            (self._goals,        lambda: self._goals.get_active_goals_summary()),
            (self._ltm,          lambda: self._ltm.get_memory_context_for_prompt(query=query)),
            (self._graph,        lambda: self._graph.get_graph_context_for_prompt()),
            (self._introspection,lambda: self._introspection.get_introspection_context_for_prompt()),
        ]

        parts = []
        budget = self._SOUL_BUDGET_CHARS
        for svc, fn in sources:
            if not svc or budget <= 0:
                continue
            try:
                ctx = fn() or ""
            except Exception as e:
                logger.debug("Soul context source failed: %s", e)
                ctx = ""
            if not ctx:
                continue
            if len(ctx) > budget:
                ctx = ctx[:budget].rsplit("\n", 1)[0]
            if ctx:
                parts.append(ctx)
                budget -= len(ctx)

        # ── Chronological context (last 3 sessions) ──
        if self._ltm and budget > 500:
            try:
                recent = self._ltm.recall_recent(limit=3)
                if recent:
                    chrono_parts = ["[CHRONOLOGICAL CONTEXT (Last 3 Sessions)]"]
                    for ep in recent:
                        # Format as [Date] Session Summary: ...
                        date_str = ep.get("date_str", ep.get("date", "Unknown Date"))
                        summary = ep.get("summary", "No summary")
                        chrono_parts.append(f"[{date_str}] Session Summary: {summary}")
                    chrono_ctx = "\n".join(chrono_parts)
                    if len(chrono_ctx) < budget:
                        parts.append(chrono_ctx)
                        budget -= len(chrono_ctx)
            except Exception as e:
                logger.debug("Chrono context injection failed: %s", e)

        if self._social_assistant and budget > 200 and query:
            try:
                person_context = (self._social_assistant.build_person_context(query) or "").strip()
                if person_context:
                    if len(person_context) > budget:
                        person_context = person_context[:budget]
                    parts.append(person_context)
                    budget -= len(person_context)
            except Exception as e:
                logger.debug("Social context injection failed: %s", e)

        result = "\n".join(parts)
        if len(result) > self._SOUL_BUDGET_CHARS:
            result = result[:self._SOUL_BUDGET_CHARS]
        return result

    # ──────────────────────────────────────────────────────────────────────
    # SOUL TRIGGERS — update all soul services after each interaction
    # ──────────────────────────────────────────────────────────────────────

    def _trigger_soul_updates(self, session_id: str, user_message: str, assistant_response: str, background: bool = False) -> Dict:
        """
        After each interaction, update all soul services **in parallel**.
        Mood is fetched first (others may depend on it), then the rest fan out.
        If background=True, the whole batch runs via the IO thread pool.
        """
        def _do_updates():
            tm = ThreadManager.get()

            # Phase 1: mood update (others depend on current_mood)
            current_mood = "neutral"
            try:
                if self._memory:
                    mood_result = self._memory.update_mood(user_message, assistant_response)
                    current_mood = mood_result.get("mood", "neutral")
            except Exception as e:
                logger.debug("Mood update failed: %s", e)

            # Phase 2: everything else in parallel
            tasks = []
            if self._personality:
                tasks.append(lambda: self._personality.evolve_traits(user_message, assistant_response, mood=current_mood))
            if self._learning and SOUL_LEARNING_ENABLED:
                tasks.append(lambda: self._learning.process_interaction(user_message, assistant_response))
            if self._context:
                tasks.append(lambda: self._context.update_interaction_patterns(user_message))
            if self._introspection:
                tasks.append(lambda: self._introspection.tick())
            if self._graph and SOUL_LEARNING_ENABLED:
                tasks.append(lambda: self._graph.extract_and_add_triples(user_message))
            if self._social_memory:
                tasks.append(
                    lambda: self._social_memory.record_chat_turn(
                        session_id=session_id,
                        user_message=user_message,
                        assistant_response=assistant_response,
                        background=False,
                    )
                )

            if tasks:
                tm.run_parallel(tasks, timeout=10.0, pool="io")

            # Phase 3: Detect goal progress from the conversation
            if self._goals:
                try:
                    self._detect_goal_progress(user_message, assistant_response)
                except Exception as e:
                    logger.debug("Goal progress detection failed: %s", e)

        if background:
            ThreadManager.get().fire_and_forget(_do_updates)
            return {}

        _do_updates()
        return {}

    def _detect_goal_progress(self, user_message: str, assistant_response: str):
        """Use the fast LLM to detect goal milestone completions from chat."""
        active = [g for g in self._goals._goals if g.status == "active" and g.milestones]
        if not active:
            return

        goals_desc = []
        for g in active:
            pending = [m for m in g.milestones if not m.done]
            if not pending:
                continue
            ms_str = ", ".join(f'"{m.title}" (id:{m.id})' for m in pending)
            goals_desc.append(f'Goal "{g.title}" (id:{g.id}) — pending milestones: [{ms_str}]')

        if not goals_desc:
            return

        prompt = (
            "The user said:\n" + user_message + "\n\n"
            "The assistant replied:\n" + assistant_response[:500] + "\n\n"
            "Active goals with pending milestones:\n" + "\n".join(goals_desc) + "\n\n"
            "Does the conversation indicate that any milestone has been COMPLETED or significant progress made?\n"
            "Look for: explicit statements of completion, progress numbers, achievements.\n"
            "Examples: 'I finished X', 'Im down to 12%', 'completed the basics', 'just built my 3rd script'\n\n"
            "Return JSON: {\"updates\": [{\"goal_id\": \"...\", \"milestone_id\": \"...\", \"reason\": \"...\"}]} "
            "or {\"updates\": []} if no milestones were completed.\n"
            "ONLY mark milestones the user EXPLICITLY said they completed. Do NOT guess."
        )

        try:
            raw = self.groq_service.background_completion(
                system="You are a goal progress detector. Return only valid JSON.",
                user=prompt,
                model_task="fast",
                timeout=10.0,
            )
            text = raw.strip()
            start = text.find("{")
            end = text.rfind("}") + 1
            if start < 0 or end <= start:
                return
            data = json.loads(text[start:end])
            updates = data.get("updates", [])
            for u in updates:
                gid = u.get("goal_id", "")
                mid = u.get("milestone_id", "")
                reason = u.get("reason", "")
                result = self._goals.complete_milestone(gid, mid)
                if result:
                    logger.info("Auto-ticked milestone '%s' on goal '%s': %s (now %d%%)",
                                mid, result.title, reason, result.progress)
                    self._goals.add_note(gid, f"Auto-progress: {reason}")
        except Exception as e:
            logger.debug("Goal progress LLM detection failed: %s", e)

    # ──────────────────────────────────────────────────────────────────────
    # PROCESS MESSAGES
    # ──────────────────────────────────────────────────────────────────────

    def process_message(
        self,
        session_id: str,
        user_message: str,
        additional_context: str = "",
        allow_gemini: bool = False,
    ) -> str:

        self.add_message(session_id, "user", user_message)
        chat_history = self.format_history_for_llm(session_id, exclude_last=True)

        try:
            current_mood = "neutral"
            if self._memory:
                mood_result = self._memory.update_mood(user_message)
                current_mood = mood_result.get("mood", "neutral")
            if self._personality:
                self._personality.evolve_traits(user_message, mood=current_mood)
        except Exception as e:
            logger.debug("Pre-interaction soul update failed: %s", e)

        soul_context = self._build_soul_context(query=user_message)
        if additional_context:
            soul_context += f"\n\n[ADVANCED REASONING]\n{additional_context}"

        provider_name, provider = self._get_chat_provider(session_id, allow_gemini=allow_gemini)
        response = provider.get_response(
            question=user_message,
            chat_history=chat_history,
            soul_context=soul_context,
        )
        if provider_name == "gemini" and not response:
            logger.warning("Gemini main chat returned no response; falling back to Groq")
            self._session_meta.setdefault(session_id, {})["chat_provider"] = "groq"
            response = self.groq_service.get_response(
                question=user_message,
                chat_history=chat_history,
                soul_context=soul_context,
            )
        elif provider_name == "groq" and allow_gemini and self.gemini_service and self.gemini_service.is_configured():
            self._session_meta.setdefault(session_id, {})["chat_provider"] = "groq"
            if self._looks_like_provider_failure(response):
                fallback = self.gemini_service.get_response(
                    question=user_message,
                    chat_history=chat_history,
                    soul_context=soul_context,
                )
                if fallback:
                    logger.warning("Groq main chat failed; falling back to Gemini")
                    self._session_meta.setdefault(session_id, {})["chat_provider"] = "gemini"
                    response = fallback

        self.add_message(session_id, "assistant", response)

        # Persist outside the response hot path.
        self._schedule_chat_session_save(session_id)

        # Run soul updates in background so the response returns faster
        self._trigger_soul_updates(session_id, user_message, response, background=True)

        return response

    def _build_fast_chat_context(self, user_message: str) -> str:
        from app.utils.time_info import get_time_information

        parts = [
            f"Current time: {get_time_information()}.",
            "Reply naturally, quickly, and helpfully in 2-4 sentences unless the user asks for depth.",
        ]

        try:
            if self._memory:
                mood_context = (self._memory.get_mood_context_for_prompt() or "").strip()
                if mood_context:
                    parts.append(mood_context[:320])
            if self._personality:
                personality_context = (self._personality.get_personality_context() or "").strip()
                if personality_context:
                    parts.append(personality_context[:360])
            if self._social_assistant:
                person_context = (self._social_assistant.build_person_context(user_message) or "").strip()
                if person_context:
                    parts.append(person_context[:420])
        except Exception as e:
            logger.debug("Fast chat context build failed: %s", e)

        return "\n".join(part for part in parts if part).strip()

    def _schedule_chat_session_save(self, session_id: str) -> None:
        with self._pending_save_lock:
            if session_id in self._pending_save_sessions:
                return
            self._pending_save_sessions.add(session_id)

        def _save():
            try:
                self.save_chat_session(session_id)
            finally:
                with self._pending_save_lock:
                    self._pending_save_sessions.discard(session_id)

        ThreadManager.get().fire_and_forget(_save)

    def process_message_fast_chat(
        self,
        session_id: str,
        user_message: str,
        additional_context: str = "",
        allow_gemini: bool = False,
    ) -> str:
        """
        Fast conversational path for ordinary back-and-forth chat.
        Uses the fast model with compact context instead of the full soul assembly.
        """
        self.add_message(session_id, "user", user_message)
        chat_history = self.format_history_for_llm(session_id, exclude_last=True)[-4:]

        soul_context = self._build_fast_chat_context(user_message)
        if additional_context:
            soul_context += f"\n\n[FAST CONTEXT]\n{additional_context}"

        provider_name, provider = self._get_chat_provider(session_id, allow_gemini=allow_gemini)
        response = provider.get_response(
            question=user_message,
            chat_history=chat_history,
            soul_context=soul_context,
            model_task="fast",
        )
        if provider_name == "gemini" and not response:
            logger.warning("Gemini fast chat returned no response; falling back to Groq")
            self._session_meta.setdefault(session_id, {})["chat_provider"] = "groq"
            response = self.groq_service.get_response(
                question=user_message,
                chat_history=chat_history,
                soul_context=soul_context,
                model_task="fast",
            )
        elif provider_name == "groq" and allow_gemini and self.gemini_service and self.gemini_service.is_configured():
            self._session_meta.setdefault(session_id, {})["chat_provider"] = "groq"
            if self._looks_like_provider_failure(response):
                fallback = self.gemini_service.get_response(
                    question=user_message,
                    chat_history=chat_history,
                    soul_context=soul_context,
                    model_task="fast",
                )
                if fallback:
                    logger.warning("Groq fast chat failed; falling back to Gemini")
                    self._session_meta.setdefault(session_id, {})["chat_provider"] = "gemini"
                    response = fallback

        self.add_message(session_id, "assistant", response)
        self._schedule_chat_session_save(session_id)
        self._trigger_soul_updates(session_id, user_message, response, background=True)
        return response

    def process_message_fast(self, session_id: str, user_message: str) -> str:
        """
        Fast conversational path for short chat-only requests.
        Uses the cheaper model with minimal context and skips heavy soul assembly.
        """
        return self.process_message_fast_chat(session_id, user_message)

    def process_realtime_message(self, session_id: str, user_message: str) -> str:

        if not self.realtime_service:
            raise ValueError("Realtime service is not initialized.")

        self.add_message(session_id, "user", user_message)
        chat_history = self.format_history_for_llm(session_id, exclude_last=True)

        response = self.realtime_service.get_response(
            question=user_message,
            chat_history=chat_history
        )

        self.add_message(session_id, "assistant", response)

        self._schedule_chat_session_save(session_id)

        # Run soul updates in background so the response returns faster
        self._trigger_soul_updates(session_id, user_message, response, background=True)

        return response

    def process_message_stream(
        self, 
        session_id: str, 
        user_message: str, 
        additional_context: str = "",
        voice_fast: bool = False,
        allow_gemini: bool = False,
    ) -> Iterator[str]:
        """
        Stream the assistant's response token by token with performance optimizations.
        voice_fast: use fast model + minimal context for sub-second voice replies.
        """
        self.add_message(session_id, "user", user_message)
        self.add_message(session_id, "assistant", "")
        chat_history = self.format_history_for_llm(session_id, exclude_last=True)

        if not voice_fast:
            try:
                current_mood = "neutral"
                if self._memory:
                    mood_result = self._memory.update_mood(user_message)
                    current_mood = mood_result.get("mood", "neutral")
                if self._personality:
                    self._personality.evolve_traits(user_message, mood=current_mood)
            except Exception as e:
                logger.debug("Pre-interaction soul update failed: %s", e)

        if voice_fast:
            from app.utils.time_info import get_time_information
            soul_context = f"Current time: {get_time_information()}.\nReply in 1 short sentence."
        else:
            # Use optimized async soul context building
            soul_context = self._build_soul_context(query=user_message)
        if additional_context:
            soul_context += f"\n\n[ADVANCED REASONING]\n{additional_context}"

        chunk_count = 0
        try:
            # Use optimized streaming with performance monitoring
            start_time = time.time()
            
            provider_name, provider = self._get_chat_provider(session_id, allow_gemini=allow_gemini)
            chunk_source = provider.get_response_stream(
                question=user_message,
                chat_history=chat_history[-4:] if voice_fast else chat_history,
                soul_context=soul_context,
                model_task="fast" if voice_fast else "main",
                skip_retrieval=voice_fast,
            )

            saw_chunk = False
            for chunk in chunk_source:
                self.sessions[session_id][-1].content += chunk
                chunk_count += 1
                saw_chunk = True
                if chunk_count % SAVE_EVERY_N_CHUNKS == 0:
                    self._schedule_chat_session_save(session_id)
                yield chunk

            if provider_name == "gemini" and not saw_chunk:
                logger.warning("Gemini stream returned no chunks; falling back to Groq")
                self._session_meta.setdefault(session_id, {})["chat_provider"] = "groq"
                for chunk in self.groq_service.get_response_stream(
                    question=user_message,
                    chat_history=chat_history[-4:] if voice_fast else chat_history,
                    soul_context=soul_context,
                    model_task="fast" if voice_fast else "main",
                    skip_retrieval=voice_fast,
                ):
                    self.sessions[session_id][-1].content += chunk
                    chunk_count += 1
                    if chunk_count % SAVE_EVERY_N_CHUNKS == 0:
                        self._schedule_chat_session_save(session_id)
                    yield chunk
            
            # Final save and metrics
            final_response = self.sessions[session_id][-1].content
            self._schedule_chat_session_save(session_id)
            
            response_time = time.time() - start_time
            logger.info("[STREAM] Completed | Chunks: %d | Response length: %d chars | Time: %.2fs", 
                       chunk_count, len(final_response), response_time)
            
            # Run soul updates in background
            self._trigger_soul_updates(session_id, user_message, final_response, background=True)
            
        except Exception as e:
            logger.error("[STREAM] Failed: %s", e)
            yield f"Error: {str(e)}"

    def process_message_stream_fast_chat(
        self,
        session_id: str,
        user_message: str,
        additional_context: str = "",
        allow_gemini: bool = False,
    ) -> Iterator[str]:
        """
        Stream the fast conversational path for routine back-and-forth chat.
        """
        self.add_message(session_id, "user", user_message)
        self.add_message(session_id, "assistant", "")
        chat_history = self.format_history_for_llm(session_id, exclude_last=True)[-4:]

        soul_context = self._build_fast_chat_context(user_message)
        if additional_context:
            soul_context += f"\n\n[FAST CONTEXT]\n{additional_context}"

        chunk_count = 0
        try:
            start_time = time.time()
            provider_name, provider = self._get_chat_provider(session_id, allow_gemini=allow_gemini)
            saw_chunk = False
            for chunk in provider.get_response_stream(
                question=user_message,
                chat_history=chat_history,
                soul_context=soul_context,
                model_task="fast",
                skip_retrieval=True,
            ):
                self.sessions[session_id][-1].content += chunk
                chunk_count += 1
                saw_chunk = True
                if chunk_count % SAVE_EVERY_N_CHUNKS == 0:
                    self._schedule_chat_session_save(session_id)
                yield chunk

            if provider_name == "gemini" and not saw_chunk:
                logger.warning("Gemini fast chat stream returned no chunks; falling back to Groq")
                self._session_meta.setdefault(session_id, {})["chat_provider"] = "groq"
                for chunk in self.groq_service.get_response_stream(
                    question=user_message,
                    chat_history=chat_history,
                    soul_context=soul_context,
                    model_task="fast",
                    skip_retrieval=True,
                ):
                    self.sessions[session_id][-1].content += chunk
                    chunk_count += 1
                    if chunk_count % SAVE_EVERY_N_CHUNKS == 0:
                        self._schedule_chat_session_save(session_id)
                    yield chunk

            final_response = self.sessions[session_id][-1].content
            self._schedule_chat_session_save(session_id)
            response_time = time.time() - start_time
            logger.info(
                "[FAST-CHAT-STREAM] Completed | Chunks: %d | Response length: %d chars | Time: %.2fs",
                chunk_count,
                len(final_response),
                response_time,
            )
            self._trigger_soul_updates(session_id, user_message, final_response, background=True)
        except Exception as e:
            logger.error("[FAST-CHAT-STREAM] Failed: %s", e)
            yield f"Error: {str(e)}"

    def process_realtime_message_stream(self, session_id: str, user_message: str) -> Iterator[Union[str, dict]]:
        """
        Stream realtime (web-search) response chunk-by-chunk (Tavily search + Groq).
        Yields dicts for search results metadata, and str for text chunks.
        """
        if not self.realtime_service:
            raise ValueError("Realtime service is not initialized.")
        self.add_message(session_id, "user", user_message)
        self.add_message(session_id, "assistant", "")
        chat_history = self.format_history_for_llm(session_id, exclude_last=True)
        chunk_count = 0
        try:
            for chunk in self.realtime_service.stream_response(question=user_message, chat_history=chat_history):
                if isinstance(chunk, dict):
                    yield chunk
                    continue
                self.sessions[session_id][-1].content += chunk
                chunk_count += 1
                if chunk_count % SAVE_EVERY_N_CHUNKS == 0:
                    self._schedule_chat_session_save(session_id)
                yield chunk
        finally:
            final_response = self.sessions[session_id][-1].content
            logger.info("[REALTIME-STREAM] Completed | Chunks: %d | Response length: %d chars", chunk_count, len(final_response))
            self._schedule_chat_session_save(session_id)
            self._trigger_soul_updates(session_id, user_message, final_response, background=True)

    def save_chat_session(self, session_id: str):
        if session_id not in self.sessions or not self.sessions[session_id]:
            return

        meta      = self._session_meta.get(session_id, {})
        device_id = meta.get("device_id", DEFAULT_DEVICE_ID)
        messages  = self.sessions[session_id]
        filepath  = self._session_filepath(session_id, device_id)

        chat_dict = {
            "session_id":  session_id,
            "device_id":   device_id,
            "device_name": meta.get("device_name", DEFAULT_DEVICE_NAME),
            "created_at":  meta.get("created_at",  time.time()),
            "chat_provider": meta.get("chat_provider", ""),
            "updated_at":  time.time(),
            "messages": [{"role": msg.role, "content": msg.content} for msg in messages],
        }

        try:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(chat_dict, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error("Failed to save chat session %s to disk: %s", session_id, e)

    @staticmethod
    def list_all_sessions_from_disk() -> List[dict]:
        """
        Scan every device subfolder (and the legacy root) and return a list of
        session metadata dicts, newest-modified first.
        """
        results: List[dict] = []

        def _scan_dir(directory: Path, device_id: str):
            for fp in directory.glob("chat_*.json"):
                try:
                    with open(fp, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    msgs = data.get("messages", [])
                    first_user = next((m for m in msgs if m.get("role") == "user"), None)
                    results.append({
                        "session_id":    data.get("session_id", fp.stem),
                        "device_id":     data.get("device_id", device_id),
                        "device_name":   data.get("device_name", DEFAULT_DEVICE_NAME),
                        "preview":       (first_user["content"][:80] if first_user else "Empty session"),
                        "message_count": len(msgs),
                        "modified":      fp.stat().st_mtime,
                        "created_at":    data.get("created_at", fp.stat().st_ctime),
                    })
                except Exception:
                    continue

        # Device subfolders
        try:
            for entry in CHATS_DATA_DIR.iterdir():
                if entry.is_dir():
                    _scan_dir(entry, entry.name)
        except Exception:
            pass

        # Legacy root-level files
        _scan_dir(CHATS_DATA_DIR, DEFAULT_DEVICE_ID)

        results.sort(key=lambda s: s["modified"], reverse=True)
        return results
