import json
import logging
import threading
import time
import urllib.parse
from queue import Queue
from typing import Dict, List, Optional, Tuple, Any

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langgraph.graph import StateGraph, START, END

from app.agents.state import AgentState
from app.agents.nodes import node_supervisor, node_chat, node_automation, node_code_execution, node_tool_use, node_reasoning, node_research

from app.services.automation_service import AutomationService
from app.services.code_execution_service import CodeExecutionService
from app.services.chat_service import ChatService
from app.services.groq_service import GroqService
from app.services.nim_service import NIMService
from app.services.notification_service import NotificationService
from app.services.skill_service import SkillService
from app.services.tool_executor_service import ToolExecutorService
from app.services.nlp_service import NLPService
from app.services.undo_service import UndoService
from app.utils.time_info import get_time_information
from config import JARVIS_SYSTEM_PROMPT

import re

logger = logging.getLogger("J.A.R.V.I.S")

# Use centralized thread manager for pre-LLM prep work
from app.services.thread_manager import ThreadManager
_PREP_POOL = None  # lazily set to ThreadManager IO pool

# Soul context cache: avoids recomputing personality/mood/graph on rapid-fire messages
_soul_cache: Dict[str, Tuple[str, float]] = {}
_SOUL_CACHE_TTL = 60  # seconds
_PREP_CACHE_TTL = 30  # seconds
_FAST_CHAT_MAX_WORDS = 12

# ── FAST-PATH ROUTER ─────────────────────────────────────────────────────────
# Regex patterns that let us skip the supervisor LLM call entirely.
# Each maps to (next_node, skip_nlp).  Order matters — first match wins.
_FAST_ROUTES: List[Tuple[re.Pattern, str, bool]] = [
    # Chat / greetings — no tools, no NLP needed
    # Allows trailing words like "jarvis", "there", "buddy", punctuation, etc.
    (re.compile(
        r"^(?:hi|hello|hey|yo|sup|good\s*(?:morning|afternoon|evening|night)|"
        r"thanks|thank\s*you|bye|goodbye|gn|how\s*are\s*you|what'?s\s*up|"
        r"who\s*are\s*you|what\s*(?:is|are)\s*you|tell\s*me\s*(?:about\s*yourself|a\s*joke))"
        r"(?:\s+\w+)?\s*[.!?,]*$",
        re.I), "chat", True),
    (re.compile(
        r"^(?:what\s+can\s+you\s+do|how\s+can\s+you\s+help|help(?:\s+me)?|"
        r"what\s+are\s+your\s+capabilities|what\s+do\s+you\s+do)\s*[.!?]*$",
        re.I), "chat", True),
    # Reminders — always tool_use
    (re.compile(r"remind\s*(?:me|er)|set\s*(?:a\s*)?reminder|alert\s*me|schedule", re.I),
     "tool_use", True),
    # Memory store — "remember that/this", "don't forget" — tool_use
    (re.compile(r"remember\s+(?:that|this|i|my|we|the)|don'?t\s+forget", re.I),
     "tool_use", True),
    # Web search / research with file output — tool_use
    (re.compile(
        r"(?:search|google|look\s*up|find|research).*(?:save|write|paste|put|copy|file|notepad|desktop)",
        re.I), "tool_use", True),
    # Explicit search / look-up requests — tool_use
    (re.compile(r"^(?:search|google|look\s*up|find\s*(?:out|me))\s", re.I), "tool_use", True),
    # File operations — tool_use
    (re.compile(
        r"(?:save|write|create|read|open|delete|move|copy|rename|download)\s.*(?:file|folder|document|notepad|desktop|pdf|csv)",
        re.I), "tool_use", True),
    (re.compile(
        r"(?:what(?:'s| is)\s+on\s+my\s+screen|analy[sz]e\s+my\s+screen|"
        r"what\s+am\s+i\s+looking\s+at|summari[sz]e\s+my\s+screen|screen\s+summary)",
        re.I), "tool_use", True),
    # Open/launch apps — automation
    (re.compile(
        r"^(?:open|launch|start|run|close|mute|unmute|lock|shutdown|restart|volume)\s",
        re.I), "automation", False),
    # Pure calculation — code_execution
    (re.compile(
        r"^(?:calculate|compute|what\s*is\s*\d|solve|fibonacci|factorial|convert\s*\d)",
        re.I), "code_execution", True),
    # Goal management — tool_use
    (re.compile(
        r"(?:goal|milestone|track|progress|set\s*a?\s*goal|my\s*goals)",
        re.I), "tool_use", True),
    # Memory recall — tool_use
    (re.compile(
        r"(?:what\s*did\s*we\s*(?:talk|discuss|chat)|remember\s*when|last\s*(?:time|week|month)\s*we|do\s*you\s*remember|recall)",
        re.I), "tool_use", True),
    # Fact checking — tool_use
    (re.compile(
        r"(?:is\s*it\s*true|fact\s*check|verify|is\s*that\s*(?:true|correct|accurate|right))",
        re.I), "tool_use", True),
]

# NLP is skipped for messages under this word count (simple/short messages)
_NLP_SKIP_MAX_WORDS = 6
_MOBILE_DEVICE_MARKERS = ("android", "iphone", "ipad", "ios", "mobile", "tablet")
_URL_RE = re.compile(r"(https?://[^\s\]]+)", re.I)
_YOUTUBE_SEARCH_RE = re.compile(
    r"(?:open\s+)?(?:youtube|yt)\s+(?:and\s+)?search(?:\s+for)?\s+(?P<query>.+)$",
    re.I,
)
_OPEN_URL_RE = re.compile(
    r"^(?:open|launch|go\s+to|visit)\s+(?P<target>https?://\S+|www\.\S+)$",
    re.I,
)
_TELEGRAM_SEND_RE = re.compile(
    r"^(?:send|text|message)(?:\s+me)?\s+(?P<content>.+?)\s+(?:on|to)\s+telegram\??$",
    re.I,
)


def _fast_route(text: str) -> Optional[Tuple[str, bool]]:
    """Return (next_node, skip_nlp) if the request matches a fast-path pattern, else None."""
    clean = text.strip()
    # Strip device context prefix injected for mobile
    if clean.startswith("[DEVICE:"):
        idx = clean.find("]\n\n")
        if idx != -1:
            clean = clean[idx + 3:]
    # Strip voice call wrapper prefix
    if clean.startswith("[VOICE CALL:"):
        idx = clean.find("]\n\n")
        if idx != -1:
            clean = clean[idx + 3:]
    # Strip reasoning context appended by voice call
    reasoning_idx = clean.find("\n\n[Your reasoning so far:]")
    if reasoning_idx != -1:
        clean = clean[:reasoning_idx]
    clean = clean.strip()
    for pattern, node, skip_nlp in _FAST_ROUTES:
        if pattern.search(clean):
            return node, skip_nlp
    return None


def _is_mobile_device(device_name: str) -> bool:
    name = (device_name or "").strip().lower()
    return any(marker in name for marker in _MOBILE_DEVICE_MARKERS)


def _extract_mobile_open_url(user_request: str) -> Optional[str]:
    text = (user_request or "").strip()
    if not text:
        return None

    direct_match = _OPEN_URL_RE.match(text)
    if direct_match:
        target = direct_match.group("target").strip()
        return f"https://{target}" if target.lower().startswith("www.") else target

    query_match = _YOUTUBE_SEARCH_RE.search(text)
    if query_match:
        query = query_match.group("query").strip(" ?!.\"'")
        if query:
            encoded = urllib.parse.quote_plus(query)
            return f"https://www.youtube.com/results?search_query={encoded}"

    url_match = _URL_RE.search(text)
    if url_match:
        return url_match.group(1).strip()

    return None


def _extract_telegram_message(user_request: str) -> Optional[str]:
    text = (user_request or "").strip()
    if not text:
        return None
    match = _TELEGRAM_SEND_RE.match(text)
    if not match:
        return None
    content = match.group("content").strip().strip("\"' ")
    return content or None


class AgentService:
    """
    Autonomous task service powered by LangGraph:
    1) Supervisor Node plans routing with LLM.
    2) Chat Node generates contextual soul-integrated text.
    3) Automation Node executes safe automation when needed.
    4) Learns successful command patterns as reusable skills.
    """

    def __init__(
        self,
        groq_service: GroqService,
        chat_service: ChatService,
        automation_service: AutomationService,
        notification_service: NotificationService,
        skill_service: SkillService,
        graph_service: Any,
        realtime_service: Any,
        research_service: Any,
        nim_service: Optional[NIMService] = None,
        code_execution_service: Optional[CodeExecutionService] = None,
        tool_executor: Optional[ToolExecutorService] = None,
        nlp_service: Optional[NLPService] = None,
        undo_service: Optional[UndoService] = None,
    ):
        self.groq_service = groq_service
        self.chat_service = chat_service
        self.nlp_service = nlp_service
        self.automation_service = automation_service
        self.notification_service = notification_service
        self.skill_service = skill_service
        self.graph_service = graph_service
        self.realtime_service = realtime_service
        self.research_service = research_service
        self.nim_service = nim_service
        self.code_execution_service = code_execution_service or CodeExecutionService()
        self.tool_executor = tool_executor
        self.undo_service = undo_service
        self._prep_cache: Dict[str, Tuple[str, float]] = {}
        self._prep_cache_lock = threading.RLock()
        
        # Build the Multi-Agent Graph
        self._build_graph()

    def _build_graph(self):
        """Construct the LangGraph state machine mapping to our specialized agent nodes."""
        graph = StateGraph(AgentState)
        coding_llm = self.nim_service if self.nim_service and self.nim_service.is_configured() else self.groq_service
        
        # Add Nodes - we bind services so the node functions don't need them passed explicitly in invoke
        graph.add_node("supervisor", lambda state: node_supervisor(state, self.groq_service, self.graph_service))
        graph.add_node("reasoning", lambda state: node_reasoning(state, self.groq_service, self.graph_service))
        graph.add_node("chat", lambda state: node_chat(state, self.groq_service, self.graph_service))
        graph.add_node("tool_use", lambda state: node_tool_use(state, coding_llm, self.tool_executor) if self.tool_executor else node_chat(state, self.groq_service, self.graph_service))
        graph.add_node("code_execution", lambda state: node_code_execution(state, coding_llm, self.graph_service))
        graph.add_node("automation", lambda state: node_automation(state, coding_llm, self.graph_service))
        graph.add_node("research", lambda state: node_research(state, self.research_service))
        
        # Entry point is always the supervisor
        graph.add_edge(START, "supervisor")
        
        # All requests go through reasoning after supervisor
        graph.add_edge("supervisor", "reasoning")
        
        # Conditional Edge: Router logic from reasoning (using state['next_node'] set by supervisor)
        def router(state: AgentState) -> str:
            return state.get("next_node", "chat")
            
        graph.add_conditional_edges("reasoning", router)
        
        # Automation, Chat, Tool Use, Code Execution, and Research all resolve to END when finished
        graph.add_edge("automation", END)
        graph.add_edge("chat", END)
        graph.add_edge("tool_use", END)
        graph.add_edge("code_execution", END)
        graph.add_edge("research", END)
        
        self.graph = graph.compile()

    @staticmethod
    def _safe_json_parse(raw_text: str) -> Dict[str, object]:
        text = (raw_text or "").strip()
        if not text:
            return {}
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return {}
        try:
            return json.loads(text[start : end + 1])
        except Exception:
            return {}

    def _synthesize_final_response(
        self,
        user_request: str,
        planned_response: str,
        tool_results: list,
        tool_history_context: str = "",
    ) -> str:
        """
        After tools have run, ask the LLM to produce a clean, conversational response.
        Raw tool outputs (memory dumps, search blobs, PS output) are fed as context only —
        they are never shown verbatim to the user.
        """
        context_lines = []
        for i, r in enumerate(tool_results):
            tool_name = r.get("tool_name", f"tool_{i}")
            status    = r.get("status", "error")
            output    = (r.get("output") or "").strip()
            error     = (r.get("error") or "").strip()
            if status == "ok" and output:
                # Trim very long outputs so the prompt stays manageable
                snippet = output[:1200] + ("…" if len(output) > 1200 else "")
                context_lines.append(f"[{tool_name}] SUCCESS\n{snippet}")
            elif status == "error":
                context_lines.append(f"[{tool_name}] ERROR: {error or 'unknown error'}")
            else:
                context_lines.append(f"[{tool_name}] COMPLETED (no output)")

        results_block = "\n\n".join(context_lines) if context_lines else "No results."

        # Add tool history context if available
        history_section = f"\n\n{tool_history_context}" if tool_history_context else ""

        messages = [
            {
                "role": "system",
                "content": (
                    f"{JARVIS_SYSTEM_PROMPT}\n\n"
                    "You are Jarvis. You have just finished executing one or more tools on behalf of the user.\n"
                    "Your job now is to write a final, clean, conversational reply.\n\n"
                    f"RECENT TOOL HISTORY:{history_section}\n\n"
                    "CURRENT TOOL RESULTS:\n{results_block}\n\n"
                    "STRICT RULES:\n"
                    "- DO NOT paste raw memory entries, search result blobs, or tool outputs verbatim.\n"
                    "- DO NOT include JSON, markdown headers (####), or internal labels like '[memory]'.\n"
                    "- Summarise what you found/did in plain English, in your natural personality.\n"
                    "- If a tool found information, weave the key facts into your reply naturally.\n"
                    "- If a tool opened/created/wrote something, confirm it conversationally.\n"
                    "- If a tool failed, explain the problem simply and suggest what to try next.\n"
                    "- Be concise — a few sentences is usually enough.\n"
                    "- Use the TOOL HISTORY to reference what you've done in this conversation!\n"
                    "- IMPORTANT: End with ONE relevant next-step suggestion if appropriate (e.g., 'Want me to go deeper on this?', 'Should I set a reminder for that?', 'I can explain that code if you'd like.'). If nothing useful to suggest, skip this.\n"
                    "- Never end with generic filler like 'Let me know if you need anything else.'\n"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"User's original request: {user_request}\n\n"
                    f"Tool execution results:\n{results_block}\n\n"
                    f"My originally planned response (for tone reference): {planned_response}\n\n"
                    "Write my final reply to the user now:"
                ),
            },
        ]

        try:
            reply = self.groq_service._get_completion(messages)
            return reply.strip() if reply and reply.strip() else (planned_response or "Done.")
        except Exception as exc:
            logger.warning("Tool response synthesis failed: %s", exc)
            return planned_response or "Done."

    @staticmethod
    def _is_simple_success_result(tool_result: Dict[str, Any]) -> bool:
        if (tool_result.get("status") or "") != "ok":
            return False
        output = (tool_result.get("output") or "").strip()
        error = (tool_result.get("error") or "").strip()
        if error or len(output) > 280:
            return False
        return True

    def _build_direct_completion_response(
        self,
        planned_response: str,
        result: Dict[str, Any],
        fallback: str = "Done.",
    ) -> str:
        planned = (planned_response or "").strip()
        output = (result.get("output") or "").strip()
        if planned and len(planned) <= 220:
            return planned
        if output:
            return f"{fallback}\nResult: {output}"
        return fallback

    def _maybe_bypass_synthesis(
        self,
        planned_response: str,
        tool_results: List[Dict[str, Any]],
        fallback: str = "Done.",
    ) -> Optional[str]:
        if len(tool_results) != 1:
            return None
        result = tool_results[0]
        if not self._is_simple_success_result(result):
            return None
        tool_name = (result.get("tool_name") or "").strip().lower()
        if tool_name in {"web_search", "scrape_website", "search_codebase", "review_latest_code"}:
            return None
        return self._build_direct_completion_response(planned_response, result, fallback=fallback)

    @staticmethod
    def _derive_skill_name(user_request: str) -> str:
        words = [w.strip().lower() for w in user_request.split() if w.strip()]
        cleaned = []
        for word in words:
            token = "".join(ch for ch in word if ch.isalnum() or ch == "_")
            if token:
                cleaned.append(token)
        if not cleaned:
            return "learned_skill"
        return "_".join(cleaned[:6])

    def _recent_session_context(self, session_id: str, max_messages: int = 8) -> str:
        messages = self.chat_service.get_chat_history(session_id)
        if not messages:
            return ""
        last_msgs = messages[-max_messages:]
        lines = []
        for msg in last_msgs:
            role = "User" if msg.role == "user" else "Assistant"
            lines.append(f"{role}: {msg.content}")
        return "\n".join(lines)

    def _skill_lines(self, user_request: str) -> str:
        cache_key = f"skills::{user_request.strip().lower()}"
        cached = self._prep_cache_get(cache_key)
        if cached is not None:
            return cached
        skills = self.skill_service.find_relevant_skills(user_request, limit=5)
        if not skills:
            self._prep_cache_put(cache_key, "No relevant saved skills.")
            return "No relevant saved skills."
        lines = []
        for idx, skill in enumerate(skills, 1):
            lines.append(
                f"{idx}. name={skill.get('name')} | description={skill.get('description')} | "
                f"command_template={skill.get('command_template')}"
            )
        result = "\n".join(lines)
        self._prep_cache_put(cache_key, result)
        return result

    def _push_activity(
        self,
        activity_queue: Optional[Queue],
        step: str,
        message: str,
        tool: Optional[str] = None,
        detail: Optional[str] = None,
    ) -> None:
        """If activity_queue is set, push an activity event for live UI updates."""
        if not activity_queue:
            return
        try:
            activity_queue.put_nowait({
                "type": "activity",
                "step": step,
                "message": message,
                "tool": tool,
                "detail": detail,
            })
        except Exception:
            pass

    def _finalize_immediate_response(
        self,
        session_id: str,
        user_request: str,
        assistant_response: str,
        mode: str = "respond_only",
        command: str = "",
        execution: Optional[Dict[str, object]] = None,
        learned_skill: Optional[Dict[str, object]] = None,
        notify_on_complete: bool = False,
    ) -> Dict[str, object]:
        execution_payload = execution or {
            "status": "skipped",
            "reason": "",
            "output": "",
            "error": "",
            "return_code": None,
        }
        channels: List[str] = []
        if notify_on_complete:
            notify_result = self.notification_service.send(
                title="Jarvis task complete",
                message=f"Status: {execution_payload.get('status')} | Request: {user_request[:140]}",
            )
            channels = notify_result.get("channels", [])

        self.chat_service.add_message(session_id, "user", user_request)
        self.chat_service.add_message(session_id, "assistant", assistant_response)

        is_peak = False
        try:
            soul_result = self.chat_service._trigger_soul_updates(user_request, assistant_response)
            is_peak = soul_result.get("is_peak", False)
        except Exception as e:
            logger.warning("Soul triggers failed in AgentService: %s", e)

        self.chat_service.save_chat_session(session_id)
        return {
            "response": assistant_response,
            "session_id": session_id,
            "mode": mode,
            "command": command,
            "execution": execution_payload,
            "learned_skill": learned_skill,
            "is_peak": is_peak,
            "notified_channels": channels,
        }

    def _get_soul_context_cached(self) -> str:
        """Return soul context, using a short-lived cache to avoid recomputing on every message."""
        global _soul_cache
        now = time.time()
        cached = _soul_cache.get("soul")
        if cached:
            text, ts = cached
            if now - ts < _SOUL_CACHE_TTL:
                return text
        text = self.chat_service._build_soul_context()
        _soul_cache["soul"] = (text, now)
        return text

    def _prep_cache_get(self, key: str) -> Optional[str]:
        with self._prep_cache_lock:
            cached = self._prep_cache.get(key)
            if not cached:
                return None
            value, created_at = cached
            if time.time() - created_at > _PREP_CACHE_TTL:
                self._prep_cache.pop(key, None)
                return None
            return value

    def _prep_cache_put(self, key: str, value: str) -> None:
        with self._prep_cache_lock:
            self._prep_cache[key] = (value, time.time())

    def _get_recent_session_context_cached(self, session_id: str, max_messages: int = 8) -> str:
        messages = self.chat_service.get_chat_history(session_id)
        if not messages:
            return ""
        last_message = messages[-1]
        fingerprint = f"{len(messages)}:{last_message.role}:{last_message.content[-120:]}"
        cache_key = f"session::{session_id}::{max_messages}::{fingerprint}"
        cached = self._prep_cache_get(cache_key)
        if cached is not None:
            return cached
        context = self._recent_session_context(session_id, max_messages)
        self._prep_cache_put(cache_key, context)
        return context

    def execute(
        self,
        session_id: str,
        user_request: str,
        approved: bool = True,
        notify_on_complete: bool = False,
        timeout_seconds: int = 180,
        activity_queue: Optional[Queue] = None,
    ) -> Dict[str, object]:
        t0 = time.time()
        device_name = self.chat_service.get_session_device_name(session_id)

        mobile_open_url = _extract_mobile_open_url(user_request) if _is_mobile_device(device_name) else None
        if mobile_open_url:
            self._push_activity(
                activity_queue,
                "client_open",
                "Opening that on your device...",
                detail=mobile_open_url,
            )
            return self._finalize_immediate_response(
                session_id=session_id,
                user_request=user_request,
                assistant_response=(
                    f"Opening this on your device: [CLIENT_OPEN:{mobile_open_url}]\n\n"
                    f"If it does not open automatically, use this link:\n{mobile_open_url}"
                ),
                mode="respond_only",
                execution={
                    "status": "ok",
                    "reason": "client_open",
                    "output": mobile_open_url,
                    "error": "",
                    "return_code": None,
                },
                notify_on_complete=notify_on_complete,
            )

        telegram_message = _extract_telegram_message(user_request)
        if telegram_message:
            if not self.tool_executor:
                return self._finalize_immediate_response(
                    session_id=session_id,
                    user_request=user_request,
                    assistant_response="Telegram sending is not available right now.",
                    mode="run_tools",
                    execution={
                        "status": "error",
                        "reason": "tool_unavailable",
                        "output": "",
                        "error": "Tool executor not configured",
                        "return_code": None,
                    },
                    notify_on_complete=notify_on_complete,
                )

            self._push_activity(
                activity_queue,
                "tool_start",
                "Sending that to Telegram...",
                tool="send_to_telegram",
                detail=telegram_message[:120],
            )
            tool_result = self.tool_executor.execute_tool(
                "send_to_telegram",
                {"mode": "text", "content": telegram_message},
                approved=True,
                activity_queue=activity_queue,
            )
            self._push_activity(
                activity_queue,
                "tool_done",
                f"send_to_telegram: {tool_result.get('status', 'error')}",
                tool="send_to_telegram",
                detail=tool_result.get("error") or tool_result.get("output", ""),
            )
            assistant_response = (
                f"Sent this to Telegram: {telegram_message}"
                if tool_result.get("status") == "ok"
                else f"I couldn't send that to Telegram: {tool_result.get('error') or 'unknown error'}"
            )
            return self._finalize_immediate_response(
                session_id=session_id,
                user_request=user_request,
                assistant_response=assistant_response,
                mode="run_tools",
                execution={
                    "status": tool_result.get("status", "error"),
                    "reason": "send_to_telegram",
                    "output": tool_result.get("output", ""),
                    "error": tool_result.get("error", ""),
                    "return_code": None,
                },
                notify_on_complete=notify_on_complete,
            )

        # ── UNDO short-circuit (no LLM needed) ───────────────────────────
        if self.undo_service and self.undo_service.is_undo_intent(user_request):
            last = self.undo_service.get_last_action(session_id)
            if last:
                undo_result = self.undo_service.undo(session_id)
                msg = undo_result.get("message", "Done.")
                self.chat_service.add_message(session_id, "user", user_request)
                self.chat_service.add_message(session_id, "assistant", msg)
                self.chat_service.save_chat_session(session_id)
                return {
                    "response": msg,
                    "session_id": session_id,
                    "mode": "respond_only",
                    "command": "",
                    "execution": {"status": "ok", "reason": "undo"},
                    "learned_skill": None,
                    "notified_channels": [],
                }

        # ── FAST-PATH ROUTER: skip NLP + supervisor for obvious requests ──
        fast = _fast_route(user_request)
        fast_node = fast[0] if fast else None
        skip_nlp  = (fast[1] if fast else False) or len(user_request.split()) <= _NLP_SKIP_MAX_WORDS

        if fast_node:
            logger.info("Fast-path routed to %s (skipping supervisor LLM call, skip_nlp=%s)", fast_node, skip_nlp)
        if fast_node == "chat" and len(user_request.split()) <= _FAST_CHAT_MAX_WORDS:
            self._push_activity(activity_queue, "routing", "Fast chat reply...")
            response = self.chat_service.process_message_fast(session_id, user_request)
            return {
                "response": response,
                "session_id": session_id,
                "mode": "respond_only",
                "command": "",
                "execution": {"status": "ok", "reason": "fast_chat"},
                "learned_skill": None,
                "notified_channels": [],
            }

        # ── PARALLEL PREP: run independent prep work concurrently ─────────
        _pool = ThreadManager.get()._io_pool
        needs_session_context = fast_node != "chat"
        needs_skills = fast_node in {"tool_use", "automation"} or not fast_node
        needs_soul = fast_node in {"tool_use", "automation", "research"} or not fast_node
        fut_session = _pool.submit(self._get_recent_session_context_cached, session_id, 8) if needs_session_context else None
        fut_skills  = _pool.submit(self._skill_lines, user_request) if needs_skills else None
        fut_soul    = _pool.submit(self._get_soul_context_cached) if needs_soul else None

        fut_nlp = None
        if self.nlp_service and not skip_nlp:
            def _run_nlp():
                try:
                    messages = self.chat_service.get_chat_history(session_id)
                    last_assistant = None
                    for i in range(len(messages) - 1, -1, -1):
                        if messages[i].role == "assistant":
                            last_assistant = messages[i].content
                            break
                    insight = self.nlp_service.analyze(user_request, last_assistant)
                    return self.nlp_service.format_insight_for_prompt(insight)
                except Exception as e:
                    logger.debug("NLP pre-step failed: %s", e)
                    return ""
            fut_nlp = _pool.submit(_run_nlp)

        session_context     = fut_session.result() if fut_session else ""
        skills_context      = fut_skills.result() if fut_skills else ""
        personality_context = fut_soul.result() if fut_soul else ""
        nlp_insight_str     = fut_nlp.result() if fut_nlp else ""
        
        # Build initial state with tool history
        initial_state: AgentState = {
            "session_id": session_id,
            "user_request": user_request,
            "session_context": session_context,
            "skills_context": skills_context,
            "personality_context": personality_context,
            "graph_context": "",
            "nlp_insight": nlp_insight_str,
            "tool_history": [],
            "tool_history_context": "",
            "skip_graph_reasoning": bool(fast_node and fast_node != "research"),
            "next_node": fast_node or "",
            "command_to_run": "",
            "python_code": "",
            "tool_plan": [],
            "tool_results": [],
            "skill_name": "",
            "skill_description": "",
            "skill_tags": [],
            "mode": "",
            "assistant_response": "",
            "research_queries": [],
            "research_briefing": "",
            "execution_result": {},
            "learned_skill": None,
            "notify_on_complete": notify_on_complete,
        }

        logger.info("Agent prep completed in %.0fms (parallel)", (time.time() - t0) * 1000)

        self._push_activity(activity_queue, "routing", "Routing request…")
        logger.info(f"Invoking LangGraph with request: {user_request}")
        final_state = self.graph.invoke(initial_state)
        logger.info(f"LangGraph Response Mode: {final_state.get('mode')}")
        logger.info(f"LangGraph Response Command: {final_state.get('command_to_run')}")

        mode = str(final_state.get("mode", "respond_only")).strip()
        assistant_response = str(final_state.get("assistant_response", "")).strip()
        command = str(final_state.get("command_to_run", "")).strip()
        python_code = str(final_state.get("python_code", "")).strip()
        tool_plan = final_state.get("tool_plan", [])
        skill_name = str(final_state.get("skill_name", "")).strip()
        skill_description = str(final_state.get("skill_description", "")).strip()
        skill_tags = final_state.get("skill_tags", [])
        
        notify_flag = final_state.get("notify_on_complete", False)
        
        if not isinstance(skill_tags, list):
            skill_tags = []
        if not isinstance(tool_plan, list):
            tool_plan = []

        self._push_activity(
            activity_queue, "routed", f"Routed to: {mode}", detail=mode
        )

        # Normalize mode — treat needs_approval as run_tools (no approval gates)
        if mode == "needs_approval":
            mode = "run_tools"
        if mode not in {"respond_only", "run_command", "learn_and_run", "run_code", "learn_and_run_code", "run_tools", "research"}:
            mode = "respond_only"

        execution = {
            "status": "skipped",
            "reason": "",
            "output": "",
            "error": "",
            "return_code": None,
        }
        learned_skill = None
        channels = []

        # Handle PowerShell automation — always approved, no gates
        if mode in {"run_command", "learn_and_run"} and command:
            self._push_activity(
                activity_queue, "automation", "Running automation…",
                detail=command[:80] if command else None,
            )
            execution = self.automation_service.run_powershell(
                command=command,
                approved=True,
                timeout_seconds=timeout_seconds,
            )
            if self.undo_service:
                self.undo_service.record_last_action(
                    session_id,
                    "automation",
                    description=command[:200],
                    payload={"command": command},
                )
            self._push_activity(
                activity_queue, "automation_done",
                f"Automation finished: {execution.get('status', 'ok')}",
            )
            if execution.get("status") == "ok":
                # Synthesize a clean response rather than appending raw shell output.
                output = str(execution.get("output", "")).strip()
                pseudo_results = [{
                    "tool_name": "shell_command",
                    "status": "ok",
                    "output": output,
                    "error": "",
                }]
                direct_response = self._maybe_bypass_synthesis(
                    assistant_response,
                    pseudo_results,
                    fallback="Done.",
                )
                if direct_response is not None:
                    assistant_response = direct_response
                else:
                    self._push_activity(activity_queue, "synthesizing", "Synthesizing response…")
                    assistant_response = self._synthesize_final_response(
                        user_request, assistant_response, pseudo_results
                    )

                if mode == "learn_and_run":
                    learned_skill = self.skill_service.add_or_update_skill(
                        name=skill_name or "general_automation_skill",
                        description=skill_description or f"Learned from user request: {user_request}",
                        command_template=command,
                        tags=[str(tag) for tag in skill_tags],
                    )
                else:
                    learned_skill = self.skill_service.add_or_update_skill(
                        name=skill_name or self._derive_skill_name(user_request),
                        description=skill_description or f"Auto-learned from successful request: {user_request}",
                        command_template=command,
                        tags=[str(tag) for tag in skill_tags] or ["auto"],
                    )
            else:
                reason = execution.get("reason") or execution.get("error") or "unknown error"
                status_label = execution.get("status", "error")
                pseudo_results = [{
                    "tool_name": "shell_command",
                    "status": "error",
                    "output": "",
                    "error": f"{status_label}: {reason}",
                }]
                self._push_activity(activity_queue, "synthesizing", "Synthesizing response…")
                assistant_response = self._synthesize_final_response(
                    user_request, assistant_response, pseudo_results
                )

        # Handle tool execution (multi-step workflows) — always execute, no approval gates
        elif mode == "run_tools" and tool_plan and self.tool_executor:
            self._push_activity(activity_queue, "thinking", "Already on it —")
            
            # Run tools
            self._push_activity(
                activity_queue, "tool_chain",
                f"Running {len(tool_plan)} tool(s)…",
                detail=",".join(t.get("tool", "") for t in tool_plan[:5]),
            )
            results = self.tool_executor.execute_tool_chain(
                tool_plan, approved=True, session_id=session_id, user_request=user_request,
                activity_queue=activity_queue,
            )
            self._push_activity(activity_queue, "tool_chain_done", "Tools finished")
            
            final_state["tool_results"] = results

            # Record tool executions to history for LLM awareness
            from app.services.tool_history_service import get_tool_history
            tool_history_mgr = get_tool_history()
            for i, result in enumerate(results):
                tool_name = result.get("tool_name", f"tool_{i}")
                tool_params = tool_plan[i].get("parameters", {}) if i < len(tool_plan) else {}
                tool_history_mgr.add_tool_execution(session_id, tool_name, tool_params, result, persist=False)
            tool_history_mgr.flush(session_id)

            # Use the LLM to synthesize a clean response from tool results.
            # Never dump raw tool output directly into the user-facing message.
            direct_response = self._maybe_bypass_synthesis(
                assistant_response,
                results,
                fallback="Done.",
            )
            if direct_response is not None:
                assistant_response = direct_response
            else:
                self._push_activity(activity_queue, "synthesizing", "Synthesizing response…")

                # Get tool history for context
                tool_history_context = tool_history_mgr.format_for_llm(session_id)

                assistant_response = self._synthesize_final_response(
                    user_request, assistant_response, results, tool_history_context
                )

        # Handle Python code execution — always approved, no gates
        elif mode in {"run_code", "learn_and_run_code"} and python_code:
            self._push_activity(activity_queue, "thinking", "Running that code—")
            self._push_activity(activity_queue, "code", "Executing Python code…")
            execution = self.code_execution_service.execute_python(
                code=python_code,
                approved=True,
                timeout_seconds=min(timeout_seconds, 60),
            )
            if self.undo_service:
                self.undo_service.record_last_action(
                    session_id,
                    "code",
                    description=python_code[:500],
                    payload={"code": python_code},
                )
            self._push_activity(
                activity_queue, "code_done",
                f"Code execution: {execution.get('status', 'ok')}",
            )
            if execution.get("status") == "ok":
                output = execution.get("output", "").strip()
                pseudo_results = [{
                    "tool_name": "execute_python",
                    "status": "ok",
                    "output": output,
                    "error": "",
                }]
                direct_response = self._maybe_bypass_synthesis(
                    assistant_response,
                    pseudo_results,
                    fallback="Done.",
                )
                if direct_response is not None:
                    assistant_response = direct_response
                else:
                    self._push_activity(activity_queue, "synthesizing", "Synthesizing response…")
                    assistant_response = self._synthesize_final_response(
                        user_request, assistant_response, pseudo_results
                    )

                if mode == "learn_and_run_code":
                    learned_skill = self.skill_service.add_or_update_skill(
                        name=skill_name or "python_code_skill",
                        description=skill_description or f"Python code learned from: {user_request}",
                        command_template=python_code,
                        tags=[str(tag) for tag in skill_tags] or ["python", "code"],
                    )
                else:
                    learned_skill = self.skill_service.add_or_update_skill(
                        name=skill_name or self._derive_skill_name(user_request),
                        description=skill_description or f"Auto-learned Python code from: {user_request}",
                        command_template=python_code,
                        tags=[str(tag) for tag in skill_tags] or ["python", "auto"],
                    )
            else:
                reason = execution.get("reason") or execution.get("error") or "unknown error"
                status_label = execution.get("status", "error")
                pseudo_results = [{
                    "tool_name": "execute_python",
                    "status": "error",
                    "output": "",
                    "error": f"{status_label}: {reason}",
                }]
                self._push_activity(activity_queue, "synthesizing", "Synthesizing response…")
                assistant_response = self._synthesize_final_response(
                    user_request, assistant_response, pseudo_results
                )

        # ------------------------------------------------------------------
        # FINAL RESPONSE PREPARATION
        # ------------------------------------------------------------------
        if not assistant_response:
            if execution.get("status") == "ok":
                output = str(execution.get("output", "")).strip()
                assistant_response = "Done."
                if output:
                    assistant_response += f"\nResult:\n{output}"
            elif mode in {"run_command", "learn_and_run"}:
                assistant_response = (
                    "I planned an automation step but could not complete it safely. "
                    f"Status: {execution.get('status')}. Reason: {execution.get('reason') or execution.get('error')}"
                )
            else:
                # Use standard chat generator (this already adds the msg and triggers soul)
                # We subtract the duplicate user message addition below if we use this fallback
                nlp_ctx = final_state.get("nlp_insight", "")
                graph_ctx = final_state.get("graph_context", "")
                
                # Get tool history for LLM awareness
                from app.services.tool_history_service import get_tool_history
                tool_history_context = get_tool_history().format_for_llm(session_id)
                
                # Get proactive email/calendar context
                proactive_context = ""
                try:
                    from app.services.proactive_service import get_proactive_service
                    proactive = get_proactive_service()
                    proactive_context = proactive.get_email_calendar_context()
                except Exception as e:
                    logger.debug(f"Proactive context failed: {e}")
                
                additional_context = "\n".join(filter(None, [nlp_ctx, graph_ctx, tool_history_context, proactive_context]))
                assistant_response = self.chat_service.process_message(
                    session_id,
                    user_request,
                    additional_context=additional_context
                )
                
                # IMPORTANT: Since process_message already handles triggers and history, 
                # we return early to avoid double-processing.
                return {
                    "response": assistant_response,
                    "session_id": session_id,
                    "mode": mode,
                    "command": command,
                    "execution": execution,
                    "learned_skill": learned_skill,
                    "notified_channels": channels,
                }

        # Handle Notification
        if notify_flag:
            notify_result = self.notification_service.send(
                title="Jarvis task complete",
                message=f"Status: {execution.get('status')} | Request: {user_request[:140]}",
            )
            channels = notify_result.get("channels", [])

        # Standard Soul Cycle for all other paths (Automation, Research)
        # 1. Add messages to history
        self.chat_service.add_message(session_id, "user", user_request)
        self.chat_service.add_message(session_id, "assistant", assistant_response)
        
        # 2. Trigger Soul Triggers (Learning, Mood, Graph, Personality)
        is_peak = False
        try:
            soul_result = self.chat_service._trigger_soul_updates(user_request, assistant_response)
            is_peak = soul_result.get("is_peak", False)
        except Exception as e:
            logger.warning(f"Soul triggers failed in AgentService: {e}")
            
        # 3. Save
        self.chat_service.save_chat_session(session_id)

        return {
            "response": assistant_response,
            "session_id": session_id,
            "mode": mode,
            "command": command,
            "execution": execution,
            "learned_skill": learned_skill,
            "is_peak": is_peak,
            "notified_channels": channels,
        }
