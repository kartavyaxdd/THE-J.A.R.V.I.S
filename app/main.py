import os
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import base64
import re
import json
import logging
import asyncio
import threading
import time
import uuid
from pathlib import Path
from queue import Empty, Queue

import numpy as np
from contextlib import asynccontextmanager
from typing import Optional, List, Dict, Any
from dataclasses import asdict
import uvicorn

import edge_tts

import math
from config import VOICE_TTS_VOICE, VOICE_WAKE_WORD, CHATS_DATA_DIR, BASE_DIR, SOUL_DATA_DIR
from app.services.usage_tracker import UsageTracker
from fastapi.responses import JSONResponse

# �"?�"? Auth token (deterministic SHA-256 of PIN so no state needed) �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
_AUTH_ENABLED = False
# Paths that are ALWAYS public (page shell + auth routes)
_AUTH_SKIP_PATHS = set()

# Cross-device unlock token (separate from login PIN)
_CROSS_DEVICE_LOCKED = False

# PC command override token �?" lets mobile users run server-side tasks after entering a code
_PC_CMD_LOCKED = False
# Only these API prefixes require auth �?" everything else (static, page) is public
_AUTH_PROTECTED_PREFIXES = tuple()

# �"?�"? TTS config �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
TTS_VOICE = VOICE_TTS_VOICE
TTS_RATE = os.getenv("TTS_RATE", "+22%")

# �"?�"? Sentence splitter for inline TTS (ported from Learn-and-delete) �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
_SENTENCE_END_RE = re.compile(r'(?<=[.!?])\s+')

SPLIT_RE = re.compile(r"(?<=[.!?,\s;:])\s+")
# Larger TTS chunks = fewer transitions = smoother, less stuttering playback
_MIN_WORDS_FIRST = 6
_MIN_WORDS = 10
_MERGE_IF_WORDS = 6


def _split_sentences_ld(buf: str):
    """Split buffer into complete sentences by word count (L&D algorithm)."""
    parts = SPLIT_RE.split(buf)
    if len(parts) <= 1:
        return [], buf
    raw = [p.strip() for p in parts if p.strip()]
    sentences = []
    pending = ""
    for s in raw:
        min_req = _MIN_WORDS_FIRST if not sentences else _MIN_WORDS
        if len(s.split()) >= min_req:
            if pending:
                sentences.append(pending)
                pending = ""
            sentences.append(s)
        else:
            pending = (pending + " " + s).strip() if pending else s
    if pending:
        sentences.append(pending)
    return sentences, ""


def _merge_short(sentences):
    """Merge very short fragments into preceding sentence."""
    if not sentences:
        return []
    merged = []
    i = 0
    while i < len(sentences):
        cur = sentences[i]
        j = i + 1
        while j < len(sentences) and len(sentences[j].split()) < _MERGE_IF_WORDS:
            cur = cur + " " + sentences[j]
            j += 1
        merged.append(cur)
        i = j
    return merged


def _split_sentences(text: str) -> List[str]:
    """Split text into sentences, merging fragments shorter than 20 chars."""
    parts = [p.strip() for p in _SENTENCE_END_RE.split(text.strip()) if p.strip()]
    if not parts:
        return [text.strip()] if text.strip() else []
    merged: List[str] = [parts[0]]
    for part in parts[1:]:
        if len(merged[-1]) < 20:
            merged[-1] = merged[-1] + " " + part
        else:
            merged.append(part)
    return merged


def _generate_tts_sync(text: str, voice: str, rate: str) -> bytes:
    """Generate TTS audio synchronously (runs inside ThreadPoolExecutor)."""
    async def _inner():
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
        parts = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                parts.append(chunk["data"])
        return b"".join(parts)

    return asyncio.run(_inner())


from app.services.thread_manager import ThreadManager as _TM
tts_pool = _TM.get()._io_pool  # reuse centralized IO pool for TTS


from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.models import (
    ChatRequest, ChatResponse,
    PersonMergeRequest, PersonReviewResolveRequest, PersonSuppressRequest,
    TTSRequest,
    AutomationRequest, AutomationResponse,
    NotificationRequest, NotificationResponse,
    AgentRequest, AgentResponse,
    SkillItem,
    SoulStateResponse, LearningJournalResponse, IntrospectionResponse,
    ScreenAnalyzeRequest,
    DesktopTrustUnlockResponse, DesktopTrustStatusResponse,
    DesktopWatchSessionRequest, DesktopWatchSessionResponse,
    DesktopWatchSnapshotResponse, DesktopControlActionRequest, DesktopControlActionResponse,
    DesktopAgentExecuteRequest, DesktopAgentExecuteResponse,
    DesktopLiveSessionResponse, DesktopLiveOfferRequest, DesktopLiveOfferResponse,
    DesktopLiveStatusResponse, DesktopLiveStopRequest,
    # Browser automation models (Tier 4.2)
    BrowserNavigateRequest, BrowserNavigateResponse,
    BrowserScreenshotRequest, BrowserScreenshotResponse,
    BrowserPdfRequest, BrowserPdfResponse,
    BrowserFormRequest, BrowserFormResponse,
    BrowserScrapeRequest, BrowserScrapeResponse,
    BrowserDownloadRequest, BrowserDownloadResponse,
    BrowserSessionResponse, BrowserSessionListResponse,
    BrowserAgentPlanRequest, BrowserAgentRunRequest, BrowserAgentRunResponse, BrowserAgentCancelResponse, BrowserAgentRunListResponse,
)
from app.services.vector_store import VectorStoreService
from app.services.groq_service import GroqService
from app.services.gemini_service import GeminiService
from app.services.nim_service import NIMService
from app.services.realtime_service import RealtimeGroqService
from app.services.chat_service import ChatService
from app.services.automation_service import AutomationService
from app.services.notification_service import NotificationService
from app.services.skill_service import SkillService
from app.services.nlp_service import NLPService
from app.services.agent_service import AgentService
from app.services.research_service import ResearchService
from app.services.code_execution_service import CodeExecutionService
from app.services.tool_executor_service import ToolExecutorService
from app.services.undo_service import UndoService
from app.services.vision_service import VisionService
from app.services.screen_service import ScreenService
from app.services.desktop_companion_service import DesktopCompanionService, REMOTE_TRUST_TTL_SECONDS
from app.services.desktop_live_stream_service import DesktopLiveStreamService
from app.services.document_ingestion_service import DocumentIngestionService
from app.services.codebase_service import CodebaseService
from app.services.code_review_service import CodeReviewService
from app.services.overnight_improvement_service import OvernightImprovementService
from app.services.testing_service import TestingService
# STT now uses Groq Whisper API (groq_stt_service)
from app.services.tts_service import TTSService
from app.services.voice_service import VoiceService
from app.services.vad_service import VADService
from app.services.browser_voice_call import BrowserVoiceCallSession, BrowserVoiceSettings
from app.services.android_call_service import AndroidCallService
from app.services.android_companion_service import AndroidCompanionService
from app.services.conversation_routing import should_use_fast_conversation
from app.services.browser_agent_service import get_browser_agent_service
from app.services.phone_call_service import PhoneCallService
from app.services.phone_osint_service import PhoneOSINTService
from app.services.reminder_service import ReminderService
from app.services.telegram_service import TelegramService
from app.services.telegram_bot_service import TelegramBotService
from app.services.settings_service import SettingsService
from app.services.finance_service import FinanceTrackerService
from app.tools.base import ToolRegistry
from app.tools.core_tools import create_core_tools
# Soul services
from app.services.memory_service import MemoryService
from app.services.emotional_intelligence_service import EmotionalIntelligenceService
from app.services.personality_engine import PersonalityEngine
from app.services.self_learning_service import SelfLearningService
from app.services.context_awareness_service import ContextAwarenessService
from app.services.introspection_service import IntrospectionService
from app.services.proactive_service import ProactiveService
from app.services.graph_service import GraphService
from app.services.long_term_memory import LongTermMemory
from app.services.reasoning_engine import ReasoningEngine
from app.services.goal_service import GoalService
from app.services.morning_report_service import MorningReportService
from app.services.fact_checker import FactChecker
from app.services.person_intelligence_service import PersonIntelligenceService
from app.services.social_memory_service import SocialMemoryService
from app.services.social_assistant_service import SocialAssistantService

# User-friendly message when Groq rate limit (daily token quota) is exceeded.
RATE_LIMIT_MESSAGE = (
    "You've reached your daily API limit for this assistant. "
    "Your credits will reset in a few hours, or you can upgrade your plan for more. "
    "Please try again later."
)


def _is_rate_limit_error(e: Exception) -> bool:
    """True if the exception is a Groq rate limit (429 / tokens per day)."""
    msg = str(e).lower()
    return "429" in str(e) or "rate limit" in msg or "tokens per day" in msg


# ------------------------------------------------------------
# LOGGING
# ------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger("J.A.R.V.I.S")


# ------------------------------------------------------------
# GLOBAL SERVICE REFERENCES
# ------------------------------------------------------------
vector_store_service: VectorStoreService = None
groq_service: GroqService = None
gemini_service: GeminiService = None
nim_service: NIMService = None
realtime_service: RealtimeGroqService = None
chat_service: ChatService = None
automation_service: AutomationService = None
notification_service: NotificationService = None
skill_service: SkillService = None
research_service: ResearchService = None
agent_service: AgentService = None
# Soul services
memory_service: MemoryService = None
emotional_intelligence_service: EmotionalIntelligenceService = None
personality_engine: PersonalityEngine = None
self_learning_service: SelfLearningService = None
context_awareness_service: ContextAwarenessService = None
introspection_service: IntrospectionService = None
proactive_service: ProactiveService = None
graph_service: GraphService = None
vision_service: VisionService = None
screen_service: ScreenService = None
ingestion_service: DocumentIngestionService = None
voice_service: VoiceService = None
vad_service: VADService = None
stt_service = None  # Groq Whisper STT
reminder_service: ReminderService = None
long_term_memory: LongTermMemory = None
reasoning_engine: ReasoningEngine = None
goal_service: GoalService = None
morning_report_service: MorningReportService = None
fact_checker: FactChecker = None
telegram_bot_service: TelegramBotService = None
finance_service: FinanceTrackerService = None
codebase_service: CodebaseService = None
code_review_service: CodeReviewService = None
testing_service: TestingService = None
overnight_improvement_service: OvernightImprovementService = None
android_call_service: AndroidCallService = None
android_companion_service: AndroidCompanionService = None
phone_osint_service: PhoneOSINTService = None
phone_call_service: PhoneCallService = None
person_intelligence_service: PersonIntelligenceService = None
social_memory_service: SocialMemoryService = None
social_assistant_service: SocialAssistantService = None


class LazyServiceProxy:
    """Thread-safe lazy initializer for heavyweight optional services."""

    def __init__(self, name: str, factory):
        object.__setattr__(self, "_lazy_name", name)
        object.__setattr__(self, "_lazy_factory", factory)
        object.__setattr__(self, "_lazy_instance", None)
        object.__setattr__(self, "_lazy_lock", threading.RLock())

    def _get_instance(self):
        instance = object.__getattribute__(self, "_lazy_instance")
        if instance is not None:
            return instance
        lock = object.__getattribute__(self, "_lazy_lock")
        with lock:
            instance = object.__getattribute__(self, "_lazy_instance")
            if instance is None:
                name = object.__getattribute__(self, "_lazy_name")
                logger.info("Lazy-initializing %s...", name)
                instance = object.__getattribute__(self, "_lazy_factory")()
                object.__setattr__(self, "_lazy_instance", instance)
                logger.info("%s initialized on demand", name)
        return instance

    def __getattr__(self, item):
        return getattr(self._get_instance(), item)

    def __setattr__(self, key, value):
        if key.startswith("_lazy_"):
            object.__setattr__(self, key, value)
            return
        setattr(self._get_instance(), key, value)

    def __bool__(self):
        return True


def _build_fact_checker(groq_service: GroqService, research_service: ResearchService) -> FactChecker:
    checker = FactChecker(groq_service=groq_service)
    checker._research = research_service
    return checker


class CodeIndexRequest(BaseModel):
    """Request body for codebase indexing."""

    path: str


class CodeReviewRequest(BaseModel):
    """Request body for git diff code review."""

    repo_path: str


class TestGenerateRequest(BaseModel):
    """Request body for test generation."""

    repo_path: str
    target_path: str
    framework: str = "unittest"


class TestRunRequest(BaseModel):
    """Request body for test execution."""

    repo_path: str
    test_path: Optional[str] = None


class TestFailureExplainRequest(BaseModel):
    """Request body for failure explanation."""

    repo_path: str
    run_id: str


class TestRegressionRequest(BaseModel):
    """Request body for regression comparison."""

    repo_path: str
    baseline_run_id: str
    candidate_run_id: str


class OvernightRunRequest(BaseModel):
    """Request body for manual overnight self-improvement runs."""

    reason: str = "manual"


class AndroidCallCreateRequest(BaseModel):
    """Request body for creating an Android call session."""

    device_id: str
    device_name: str = "Jarvis Android"
    question: str = ""
    caller_label: str = "Jarvis"


class AndroidCompanionCreateRequest(BaseModel):
    device_id: str
    call_id: str
    device_name: str = "Jarvis Android"
    provider: str = "cellular"
    direction: str = "unknown"
    native_state: str = "ringing"
    caller_number: str = ""
    caller_label: str = "Unknown caller"
    capabilities: Dict[str, bool] = Field(default_factory=dict)


class AndroidCompanionEndRequest(BaseModel):
    notes: str = ""
    native_state: str = "ended"


def print_title():
    """Print the J.A.R.V.I.S banner to the console when the server starts."""
    title = """
+----------------------------------------------+
|                                              |
|   J A R V I S                                |
|                                              |
|   Just A Rather Very Intelligent System      |
|                                              |
+----------------------------------------------+
"""
    print(title)

def _generate_pwa_icons():
    """Generate simple 192x192 and 512x512 PNG icons for the PWA if they don't exist."""
    frontend_dir = BASE_DIR / "frontend"
    sizes = [192, 512]
    needed = [s for s in sizes if not (frontend_dir / f"icon-{s}.png").exists()]
    if not needed:
        return
    try:
        from PIL import Image, ImageDraw, ImageFont
        for size in needed:
            img = Image.new("RGBA", (size, size), (10, 10, 15, 255))
            draw = ImageDraw.Draw(img)
            # Rounded square background
            margin = size // 10
            draw.rounded_rectangle([margin, margin, size - margin, size - margin],
                                   radius=size // 5, fill=(124, 106, 239, 255))
            # Letter J centred
            font_size = size // 2
            try:
                font = ImageFont.truetype("arial.ttf", font_size)
            except Exception:
                font = ImageFont.load_default()
            bbox = draw.textbbox((0, 0), "J", font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.text(((size - tw) // 2 - bbox[0], (size - th) // 2 - bbox[1]),
                      "J", font=font, fill=(255, 255, 255, 255))
            img.save(str(frontend_dir / f"icon-{size}.png"))
            logger.info(f"Generated PWA icon: icon-{size}.png")
    except ImportError:
        # Pillow not installed �?" create minimal valid 1x1 PNGs as placeholder
        # (browser will still install PWA, just without a nice icon)
        _minimal_png = (
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
            b'\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00'
            b'\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82'
        )
        for size in needed:
            (frontend_dir / f"icon-{size}.png").write_bytes(_minimal_png)
    except Exception as e:
        logger.warning(f"Could not generate PWA icons: {e}")


# ------------------------------------------------------------
# LIFESPAN (STARTUP / SHUTDOWN)
# ------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    global vector_store_service, groq_service, gemini_service, nim_service, realtime_service, chat_service
    global automation_service, notification_service
    global skill_service, agent_service
    global memory_service, emotional_intelligence_service, personality_engine, self_learning_service
    global context_awareness_service, introspection_service, proactive_service, graph_service, vision_service, screen_service, desktop_companion_service, desktop_live_stream_service, ingestion_service
    global voice_service, vad_service, stt_service, reminder_service
    global long_term_memory, reasoning_engine, goal_service, fact_checker
    global telegram_bot_service, codebase_service, code_review_service, testing_service, overnight_improvement_service
    global android_call_service, android_companion_service, phone_osint_service, phone_call_service
    global person_intelligence_service, social_memory_service, social_assistant_service

    print_title()

    logger.info("=" * 60)
    logger.info("J.A.R.V.I.S - Starting Up...")
    logger.info("=" * 60)

    # �"?�"? Generate PWA icons if missing �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
    _generate_pwa_icons()

    # Initialize usage tracker persistence
    UsageTracker.get().set_persist_path(BASE_DIR / "database" / "usage_stats.json")

    # Initialize settings service
    SettingsService.init(BASE_DIR / "database" / "settings.json")

    # Pre-flight: validate required environment variables before touching any service.
    from config import GROQ_API_KEYS, GROQ_MODEL, TAVILY_API_KEY
    _missing = []
    if not GROQ_API_KEYS:
        _missing.append("GROQ_API_KEY  (required - get one free at https://console.groq.com)")
    if not GROQ_MODEL:
        _missing.append("GROQ_MODEL    (required - e.g. llama-3.3-70b-versatile)")
    if _missing:
        _msg = (
            "\n\n  +--------------------------------------------------+\n"
            "  |  MISSING REQUIRED ENVIRONMENT VARIABLES          |\n"
            "  +--------------------------------------------------+\n"
            + "".join(f"  |  * {v:<46}|\n" for v in _missing)
            + "  +--------------------------------------------------+\n"
            "  |  Create a .env file in the project root and      |\n"
            "  |  add the missing keys, then restart.             |\n"
            "  +--------------------------------------------------+\n"
        )
        logger.error(_msg)
        raise RuntimeError("Missing required environment variables. See above.")
    if not TAVILY_API_KEY:
        logger.warning(
            "TAVILY_API_KEY not set - Realtime (web search) mode will be unavailable. "
            "Get a free key at https://tavily.com"
        )
    logger.info("Pre-flight checks passed.")

    try:
        from app.services.thread_manager import ThreadManager
        tm = ThreadManager.get()
        from config import SOUL_DATA_DIR, SOUL_INTROSPECTION_INTERVAL, LEARNING_DATA_DIR

        logger.info("Initializing vector store service...")
        vector_store_service = VectorStoreService()
        logger.info("Vector store service ready (lazy load on first use)")

        logger.info("Initializing Groq service (general queries)...")
        groq_service = GroqService(vector_store_service)
        logger.info("Groq service initialized successfully")

        logger.info("Initializing Gemini chatbot service...")
        gemini_service = GeminiService()
        if gemini_service.is_configured():
            logger.info("Gemini chatbot service initialized successfully")
        else:
            logger.info("Gemini chatbot service not configured; chatbot routes will stay on Groq")

        logger.info("Initializing NVIDIA NIM service...")
        nim_service = NIMService()
        if nim_service.is_configured():
            logger.info("NVIDIA NIM service initialized successfully")
        else:
            logger.warning("NVIDIA NIM not configured; coding flows will use Groq fallback")

        logger.info("Deferring non-core developer services until first use...")
        ingestion_service = LazyServiceProxy(
            "document ingestion service",
            lambda: DocumentIngestionService(vector_store_service),
        )
        codebase_service = LazyServiceProxy(
            "codebase service",
            lambda: CodebaseService(groq_service=groq_service),
        )
        code_review_service = LazyServiceProxy(
            "code review service",
            lambda: CodeReviewService(
                codebase_service=codebase_service,
                nim_service=nim_service,
                groq_service=groq_service,
                telegram_service=tg_svc,
            ),
        )
        testing_service = LazyServiceProxy(
            "testing service",
            lambda: TestingService(
                codebase_service=codebase_service,
                nim_service=nim_service,
                groq_service=groq_service,
                telegram_service=tg_svc,
            ),
        )

        logger.info("Initializing Realtime Groq service (with Tavily search)...")
        realtime_service = RealtimeGroqService(vector_store_service)
        logger.info("Realtime Groq service initialized successfully")

        logger.info("Initializing notification service...")
        notification_service = NotificationService()
        logger.info("Notification service initialized successfully")

        logger.info("Initializing soul services...")
        memory_service = MemoryService(SOUL_DATA_DIR)
        logger.info("  Memory service initialized")

        emotional_intelligence_service = EmotionalIntelligenceService(groq_service=groq_service)
        memory_service.set_emotional_intelligence_service(emotional_intelligence_service)
        logger.info("  Emotional intelligence service initialized")

        personality_engine = PersonalityEngine(SOUL_DATA_DIR)
        logger.info("  Personality engine initialized")

        self_learning_service = SelfLearningService(LEARNING_DATA_DIR, SOUL_DATA_DIR)
        self_learning_service.set_vector_store(vector_store_service)
        logger.info("  Self-learning service initialized")

        context_awareness_service = ContextAwarenessService(SOUL_DATA_DIR)
        logger.info("  Context awareness service initialized")

        introspection_service = IntrospectionService(
            soul_data_dir=SOUL_DATA_DIR,
            memory_service=memory_service,
            personality_engine=personality_engine,
            learning_service=self_learning_service,
            context_service=context_awareness_service,
            reflection_interval=SOUL_INTROSPECTION_INTERVAL,
        )
        logger.info("  Introspection service initialized")

        graph_service = GraphService(soul_data_dir=Path(SOUL_DATA_DIR), groq_service=groq_service)
        logger.info("  Knowledge graph service initialized (%d nodes)", graph_service.graph.number_of_nodes())
        # Run codebase indexing in background thread after startup
        def _run_index():
            import time as _time
            _time.sleep(10)  # let server settle before heavy I/O
            graph_service.index_codebase()
        _idx_thread = threading.Thread(target=_run_index, daemon=True, name="codebase-indexer")
        _idx_thread.start()
        tm.register_daemon("codebase-indexer", _idx_thread, oneshot=True)
        logger.info("All soul services initialized successfully")

        logger.info("Initializing Tier 1 Foundation services...")
        long_term_memory = LongTermMemory(soul_data_dir=Path(SOUL_DATA_DIR), groq_service=groq_service, vector_store=vector_store_service)
        logger.info("  Long-term memory initialized")

        reasoning_engine = ReasoningEngine(groq_service=groq_service)
        logger.info("  Chain-of-thought reasoning engine initialized")

        goal_service = GoalService(soul_data_dir=Path(SOUL_DATA_DIR))
        logger.info("  Goal tracking service initialized")

        logger.info("Initializing automation service...")
        automation_service = AutomationService()
        logger.info("Automation service initialized successfully")

        logger.info("Initializing skill service...")
        skill_service = SkillService()
        logger.info("Skill service initialized successfully")

        logger.info("Deferring research service until first research request...")
        research_service = LazyServiceProxy(
            "research service",
            lambda: ResearchService(realtime_service, groq_service),
        )

        logger.info("Initializing code execution service...")
        code_execution_service = CodeExecutionService()
        logger.info("Code execution service initialized successfully")

        logger.info("Deferring vision, screen, and desktop companion services until first use...")
        vision_service = LazyServiceProxy(
            "vision service",
            lambda: VisionService(nim_service=nim_service),
        )
        screen_service = LazyServiceProxy(
            "screen service",
            lambda: ScreenService(),
        )
        desktop_companion_service = LazyServiceProxy(
            "desktop companion service",
            lambda: DesktopCompanionService(),
        )
        desktop_live_stream_service = LazyServiceProxy(
            "desktop live stream service",
            lambda: DesktopLiveStreamService(),
        )

        # ProactiveService wired AFTER goal_service and screen_service so it gets real instances
        proactive_service = ProactiveService(
            soul_data_dir=Path(SOUL_DATA_DIR),
            context_service=context_awareness_service,
            groq_service=groq_service,
            goal_service=goal_service,
            screen_service=screen_service,
            reminder_service=None,
            telegram_service=None,
        )
        proactive_service.start()
        tm.register_daemon("proactive", proactive_service._thread)
        logger.info("  Proactive companion service started")

        # Initialize tg_svc early (will be properly set up later)
        tg_svc = None

        # Background email/calendar checker (every 2 hours)
        from app.services.background_check_service import init_background_check_service
        background_check = init_background_check_service(
            interval_minutes=120,
            telegram_service=tg_svc,
            groq_service=groq_service,
            enabled=True,
        )
        if background_check:
            background_check.start()
            tm.register_daemon("background-check", background_check._thread)
            logger.info("  Background email/calendar checker started")

        fact_checker = LazyServiceProxy(
            "fact checker",
            lambda: _build_fact_checker(groq_service, research_service),
        )
        logger.info("  Fact verification engine will initialize on demand")
        logger.info("Tier 1 Foundation services initialized successfully")

        logger.info("Initializing reminder service...")
        reminder_service = ReminderService(BASE_DIR / "database" / "reminders.json")
        if hasattr(reminder_service, '_scheduler_thread'):
            tm.register_daemon("reminder-scheduler", reminder_service._scheduler_thread)
        logger.info("Reminder service initialized")

        logger.info("Initializing finance tracker service...")
        global finance_service
        finance_service = None
        try:
            finance_service = FinanceTrackerService()
            logger.info("Finance tracker service initialized")
        except Exception as e:
            logger.error(f"Failed to initialize finance tracker service: {e}")

        logger.info("Initializing finance connector...")
        try:
            from app.connectors.finance_connector import FinanceConnector
            from app.connectors.base import ConnectorConfig, AuthType
            from app.connectors.registry import register_connector
            finance_connector = FinanceConnector(
                ConnectorConfig(
                    base_url="http://localhost",
                    auth_type=AuthType.NONE,
                )
            )
            if finance_service:
                finance_connector.set_finance_service(finance_service)
                register_connector(finance_connector)
                logger.info("Finance connector registered successfully")
            else:
                logger.warning("Finance connector skipped - no finance service")
        except Exception as e:
            logger.warning(f"Finance connector registration failed: {e}")

        # Global references for Google connectors
        gmail_connector = None
        calendar_connector = None

        logger.info("Initializing Google connectors (Gmail + Calendar)...")
        try:
            from app.connectors.examples.google_connectors import GmailConnector, GoogleCalendarConnector
            from app.connectors.auth import OAuth2Auth, OAuth2Config

            google_client_id = os.getenv("GOOGLE_CLIENT_ID", "")
            google_client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "")
            # Desktop apps use loopback - either set GOOGLE_REDIRECT_URI or default to http://localhost
            google_redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "").strip()
            if not google_redirect_uri:
                google_redirect_uri = "http://localhost"  # Desktop app loopback
            google_token_file = BASE_DIR / "database" / "google_tokens.json"

            if not google_client_id or not google_client_secret:
                logger.warning("Google OAuth credentials not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env")
            else:
                oauth_config = OAuth2Config(
                    client_id=google_client_id,
                    client_secret=google_client_secret,
                    token_url="https://oauth2.googleapis.com/token",
                    authorization_url="https://accounts.google.com/o/oauth2/v2/auth",
                    redirect_uri=google_redirect_uri,
                    scope="https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/calendar",
                )

                # Load existing tokens if available
                access_token = None
                refresh_token = None
                token_expires_at = None
                
                if google_token_file.exists():
                    try:
                        token_data = json.loads(google_token_file.read_text())
                        access_token = token_data.get("access_token")
                        refresh_token = token_data.get("refresh_token")
                        # Load expiry timestamp (support both legacy and current key names)
                        token_expires_at = token_data.get("expires_at")
                        if token_expires_at is None:
                            token_expires_at = token_data.get("token_expires_at")
                        if not token_expires_at:
                            # Token file missing expires_at (created before persistence fix)
                            # Force refresh by marking as expired - refresh will update the file
                            token_expires_at = 0  # Expired - will trigger refresh on first use
                            logger.info("Token file missing expires_at, will trigger refresh on first use")
                        logger.info("Loaded Google OAuth tokens from file")
                    except Exception as e:
                        logger.warning(f"Failed to load Google tokens: {e}")

                # ALL_SCOPES - used by both connectors so they don't overwrite each other
                all_scopes = "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/calendar"
                
                # Create Gmail connector with tokens
                gmail_connector = GmailConnector(ConnectorConfig(
                    base_url="https://www.googleapis.com",
                    auth_type=AuthType.OAUTH2,
                    auth_config={
                        "client_id": google_client_id,
                        "client_secret": google_client_secret,
                        "token_url": "https://oauth2.googleapis.com/token",
                        "authorization_url": "https://accounts.google.com/o/oauth2/v2/auth",
                        "redirect_uri": google_redirect_uri,
                        "scope": all_scopes,
                        "access_token": access_token,
                        "refresh_token": refresh_token,
                        "token_expires_at": token_expires_at,
                        "token_file_path": str(google_token_file),
                    },
                ))
                
                # Create Calendar connector with tokens
                calendar_connector = GoogleCalendarConnector(ConnectorConfig(
                    base_url="https://www.googleapis.com",
                    auth_type=AuthType.OAUTH2,
                    auth_config={
                        "client_id": google_client_id,
                        "client_secret": google_client_secret,
                        "token_url": "https://oauth2.googleapis.com/token",
                        "authorization_url": "https://accounts.google.com/o/oauth2/v2/auth",
                        "redirect_uri": google_redirect_uri,
                        "scope": all_scopes,
                        "access_token": access_token,
                        "refresh_token": refresh_token,
                        "token_expires_at": token_expires_at,
                        "token_file_path": str(google_token_file),
                    },
                ))

                register_connector(gmail_connector)
                register_connector(calendar_connector)
                logger.info("Google Gmail + Calendar connectors registered successfully")

        except Exception as e:
            logger.warning(f"Google connectors registration failed: {e}")

        logger.info("Initializing chat service (with soul integration)...")
        person_intelligence_service = PersonIntelligenceService(
            base_dir=BASE_DIR / "database" / "social",
            graph_service=graph_service,
        )
        social_memory_service = SocialMemoryService(
            person_intelligence_service=person_intelligence_service,
            emotional_intelligence_service=emotional_intelligence_service,
        )
        social_assistant_service = SocialAssistantService(
            person_intelligence_service=person_intelligence_service,
        )
        chat_service = ChatService(
            groq_service=groq_service,
            gemini_service=gemini_service,
            realtime_service=realtime_service,
            memory_service=memory_service,
            personality_engine=personality_engine,
            self_learning_service=self_learning_service,
            context_awareness_service=context_awareness_service,
            introspection_service=introspection_service,
            graph_service=graph_service,
            person_intelligence_service=person_intelligence_service,
            social_memory_service=social_memory_service,
            social_assistant_service=social_assistant_service,
        )
        chat_service._ltm = long_term_memory
        chat_service._goals = goal_service
        logger.info("Chat service initialized (soul-integrated + Tier 1)")

        try:
            from app.services.email_draft_manager import get_draft_manager

            get_draft_manager().add_create_observer(
                lambda draft: social_memory_service.record_email_draft(
                    draft_id=str(draft.get("id") or ""),
                    session_id=str(draft.get("session_id") or "default"),
                    to=str(draft.get("to") or ""),
                    subject=str(draft.get("subject") or ""),
                    body=str(draft.get("body") or ""),
                    background=True,
                )
            )
        except Exception as e:
            logger.warning("Tier 7 email draft observer init failed: %s", e)

        logger.info("Initializing Telegram service...")
        try:
            tg_svc = TelegramService()
            logger.info("Telegram service initialized successfully")
            
            if reminder_service:
                reminder_service.telegram_service = tg_svc
                logger.info("Reminder service updated with Telegram notifications")
            if proactive_service:
                proactive_service._reminders = reminder_service
                proactive_service._telegram = tg_svc
                logger.info("Proactive service updated with reminder + Telegram integrations")
            if background_check:
                background_check.telegram = tg_svc
                logger.info("Background check service updated with Telegram notifications")
        except Exception as e:
            logger.warning("Telegram service init failed: %s", e)
            tg_svc = None

        logger.info("Initializing overnight improvement service...")
        overnight_improvement_service = OvernightImprovementService(
            codebase_service=codebase_service,
            code_review_service=code_review_service,
            testing_service=testing_service,
            self_learning_service=self_learning_service,
            context_awareness_service=context_awareness_service,
            nim_service=nim_service,
            groq_service=groq_service,
            telegram_service=tg_svc,
            graph_service=graph_service,
            repo_path=str(BASE_DIR),
        )
        overnight_improvement_service.start()
        if overnight_improvement_service._thread:
            tm.register_daemon("overnight-improvement", overnight_improvement_service._thread)
        logger.info("Overnight improvement service initialized")

        logger.info("Initializing tool framework...")
        tool_registry = ToolRegistry()
        core_tools = create_core_tools(
            code_execution_service=code_execution_service,
            automation_service=automation_service,
            realtime_service=realtime_service,
            groq_service=groq_service,
            self_learning_service=self_learning_service,
            vector_store_service=vector_store_service,
            graph_service=graph_service,
            vision_service=vision_service,
            screen_service=screen_service,
            ingestion_service=ingestion_service,
            reminder_service=reminder_service,
            goal_service=goal_service,
            fact_checker=fact_checker,
            long_term_memory=long_term_memory,
            telegram_service=tg_svc,
            codebase_service=codebase_service,
            code_review_service=code_review_service,
            testing_service=testing_service,
            overnight_service=overnight_improvement_service,
        )
        for tool in core_tools:
            tool_registry.register(tool)
        
        logger.info("Registering finance tools...")
        from app.tools.finance_tools import create_finance_tools
        finance_tools = create_finance_tools(finance_service)
        for tool in finance_tools:
            tool_registry.register(tool)
        logger.info(f"Finance tools registered: {len(finance_tools)} tools")

        logger.info("Registering Google Gmail + Calendar tools...")
        from app.tools.google_tools import create_gmail_tools, create_calendar_tools
        gmail_tools = create_gmail_tools()
        calendar_tools = create_calendar_tools()
        for tool in gmail_tools:
            tool_registry.register(tool)
        for tool in calendar_tools:
            tool_registry.register(tool)
        logger.info(f"Google tools registered: {len(gmail_tools)} Gmail + {len(calendar_tools)} Calendar")

        logger.info("Registering utility tools...")
        from app.tools.utility_tools import create_utility_tools
        utility_tools = create_utility_tools()
        for tool in utility_tools:
            tool_registry.register(tool)
        logger.info(f"Utility tools registered: {len(utility_tools)} tools")
        
        logger.info("Registering email follow-up tools...")
        from app.tools.email_tools import create_email_tools
        email_tools = create_email_tools(groq_service)
        for tool in email_tools:
            tool_registry.register(tool)
        logger.info(f"Email tools registered: {len(email_tools)} tools")
        
        undo_service = UndoService()
        tool_executor = ToolExecutorService(tool_registry, undo_service=undo_service)
        logger.info(f"Tool framework initialized with {len(core_tools) + len(finance_tools) + len(utility_tools) + len(email_tools)} tools")

        logger.info("Deferring NLP service until the first non-fast request...")
        nlp_service = LazyServiceProxy(
            "nlp service",
            lambda: NLPService(groq_service),
        )

        logger.info("Initializing agent service...")
        agent_service = AgentService(
            groq_service=groq_service,
            chat_service=chat_service,
            automation_service=automation_service,
            notification_service=notification_service,
            skill_service=skill_service,
            graph_service=graph_service,
            realtime_service=realtime_service,
            research_service=research_service,
            nim_service=nim_service,
            code_execution_service=code_execution_service,
            tool_executor=tool_executor,
            nlp_service=nlp_service,
            undo_service=undo_service,
        )
        logger.info("Agent service initialized successfully")


        tts_svc = None
        logger.info("Initializing voice service (STT + TTS + mic)...")
        try:
            from app.services.groq_stt_service import GroqSTTService
            stt_service = GroqSTTService()
            tts_svc = TTSService()
            voice_service = VoiceService(agent_service=agent_service, stt_service=stt_service, tts_service=tts_svc)
            logger.info("Voice service initialized (STT: Groq Whisper)")
        except Exception as e:
            logger.warning("Voice service init failed (voice mode unavailable): %s", e)
            voice_service = None

        logger.info("Initializing Silero VAD service...")
        try:
            vad_service = VADService()
        except Exception as e:
            logger.warning("VAD service init failed: %s", e)
            vad_service = None

        logger.info("Initializing Android call service...")
        if agent_service and stt_service and voice_service:
            android_call_service = AndroidCallService(
                agent_service=agent_service,
                chat_service=chat_service,
                stt_service=stt_service,
                voice_service=voice_service,
                telegram_service=tg_svc,
            )
            logger.info("Android call service initialized")
        else:
            android_call_service = None
            logger.warning("Android call service unavailable because voice dependencies did not initialize")

        logger.info("Initializing Android companion service...")
        try:
            if agent_service:
                android_companion_service = AndroidCompanionService(
                    agent_service=agent_service,
                    groq_service=groq_service,
                    goal_service=goal_service,
                    reminder_service=reminder_service,
                    self_learning_service=self_learning_service,
                    social_memory_service=social_memory_service,
                )
                logger.info("Android companion service initialized")
            else:
                android_companion_service = None
                logger.warning("Android companion service unavailable because agent service did not initialize")
        except Exception as e:
            android_companion_service = None
            logger.warning("Android companion service init failed: %s", e)

        logger.info("Initializing phone call services...")
        try:
            phone_osint_service = PhoneOSINTService(
                BASE_DIR / "database" / "phone_calls" / "osint_cache.json"
            )
            if agent_service and stt_service and voice_service:
                phone_call_service = PhoneCallService(
                    agent_service=agent_service,
                    stt_service=stt_service,
                    voice_service=voice_service,
                    osint_service=phone_osint_service,
                    social_memory_service=social_memory_service,
                )
                if phone_call_service.is_configured:
                    logger.info("Phone call service initialized")
                else:
                    logger.warning("Phone call service initialized but Twilio config is incomplete")
            else:
                phone_call_service = None
                logger.warning("Phone call service unavailable because voice dependencies did not initialize")
        except Exception as e:
            phone_osint_service = None
            phone_call_service = None
            logger.warning("Phone call service init failed: %s", e)

        logger.info("=" * 60)
        logger.info("Service Status:")
        logger.info("  - Vector Store: Ready")
        logger.info("  - Groq AI (General): Ready")
        logger.info("  - Groq AI (Realtime): Ready")
        logger.info("  - Chat Service: Ready (soul-integrated)")
        logger.info("  - Automation Service: Ready")
        logger.info("  - Notification Service: Ready")
        logger.info("  - Skill Service: Ready")
        logger.info("  - Research Service: Ready")
        logger.info("  - Vision Service: Ready (Groq + Ollama fallback)")
        logger.info("  - Document Ingestion: Ready (PDF/DOCX/CSV)")
        logger.info("  - Voice Mode: %s", "Ready (edge-tts + Groq Whisper)" if voice_service else "Unavailable")
        logger.info("  - Agent Service: Ready")
        logger.info("  -- Soul Layer --")
        logger.info("  - Memory Service (Mood): Ready")
        logger.info("  - Personality Engine: Ready")
        logger.info("  - Self-Learning: Ready")
        logger.info("  - Context Awareness: Ready")
        logger.info("  - Introspection: Ready")
        logger.info("  - Knowledge Graph: Ready")
        logger.info("  - Proactive Companion Service: Ready (Running in background)")

        logger.info("=" * 60)
        logger.info("J.A.R.V.I.S is online and ready!")
        logger.info("API: http://localhost:8000")
        logger.info("Docs: http://localhost:8000/docs")
        logger.info("Initializing Telegram bot service...")
        try:
            if tg_svc is None:
                tg_svc = TelegramService()
            telegram_bot_service = TelegramBotService(
                agent_service=agent_service, 
                telegram_service=tg_svc,
                vision_service=vision_service,
                stt_service=stt_service,
                tts_service=tts_svc,
                screen_service=screen_service,
            )
            telegram_bot_service.start()
            tm.register_daemon("telegram-bot", telegram_bot_service._thread)
            logger.info("Telegram Bot service initialized and started")
        except Exception as e:
            logger.warning("Telegram Bot service init failed: %s", e)

        logger.info("Initializing Morning Report Service...")
        global morning_report_service
        try:
            if tg_svc is None:
                tg_svc = TelegramService()
                if reminder_service:
                    reminder_service.telegram_service = tg_svc
            morning_report_service = MorningReportService(
                goal_service=goal_service,
                memory_service=memory_service,
                self_learning_service=self_learning_service,
                long_term_memory=long_term_memory,
                telegram_service=tg_svc,
                database_dir=SOUL_DATA_DIR.parent,
                context_awareness_service=context_awareness_service,
                reminder_service=reminder_service,
            )
            morning_report_service.check_and_send_morning_report()
            logger.info("Morning Report Service initialized")
        except Exception as e:
            logger.warning("Morning Report Service init failed: %s", e)

        if overnight_improvement_service:
            overnight_improvement_service.morning_report_service = morning_report_service

        # Workflow Builder Service (Tier 4.3)
        logger.info("Deferring workflow service until first workflow request...")
        global workflow_service
        workflow_service = LazyServiceProxy(
            "workflow service",
            lambda: __import__("app.services.workflow_service", fromlist=["WorkflowService"]).WorkflowService(),
        )

        logger.info("=" * 60)

        yield

        logger.info("\nShutting down J.A.R.V.I.S...")
        
        # Close httpx clients to prevent "Event loop is closed" errors
        try:
            import httpx
            httpx._client._default_async_clients.clear()
        except Exception:
            pass
        
        try:
            if telegram_bot_service:
                telegram_bot_service.stop()
                logger.info("Telegram bot service stopped.")
        except RuntimeError as e:
            if "Event loop is closed" in str(e):
                logger.debug("Telegram bot shutdown skipped (event loop closed)")
            else:
                logger.warning(f"Telegram bot shutdown error: {e}")
        except Exception as e:
            logger.warning(f"Telegram bot shutdown error: {e}")

        try:
            if overnight_improvement_service:
                overnight_improvement_service.stop()
                logger.info("Overnight improvement service stopped.")
        except Exception as e:
            logger.warning(f"Overnight improvement shutdown error: {e}")

        try:
            if voice_service and voice_service.is_active:
                voice_service.stop()
                logger.info("Voice mode stopped.")
        except RuntimeError as e:
            if "Event loop is closed" in str(e):
                logger.debug("Voice service shutdown skipped (event loop closed)")
            else:
                logger.warning(f"Voice service shutdown error: {e}")
        
        try:
            if chat_service:
                for session_id in list(chat_service.sessions.keys()):
                    chat_service.save_chat_session(session_id)
        except RuntimeError as e:
            if "Event loop is closed" in str(e):
                logger.debug("Chat service shutdown skipped (event loop closed)")
            else:
                logger.warning(f"Chat service shutdown error: {e}")
        
        try:
            tm.shutdown(wait=False)
        except RuntimeError as e:
            if "Event loop is closed" in str(e):
                logger.debug("Thread manager shutdown skipped (event loop closed)")
            else:
                logger.warning(f"Thread manager shutdown error: {e}")
        
        logger.info("All sessions saved. Goodbye!")

    except Exception as e:
        logger.error(f"Fatal error during startup: {e}", exc_info=True)
        raise


# ------------------------------------------------------------
# FASTAPI APP AND CORS
# ------------------------------------------------------------
app = FastAPI(
    title="J.A.R.V.I.S API",
    description="Just A Rather Very Intelligent System",
    lifespan=lifespan
)

_CORS_ORIGINS = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:3000",   # dev server if ever used
    "http://127.0.0.1:3000",
    "http://localhost",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "capacitor://localhost",
    "ionic://localhost",
]
# Allow extra origins from env (comma-separated) for LAN / custom setups.
_extra = os.getenv("CORS_EXTRA_ORIGINS", "").strip()
if _extra:
    _CORS_ORIGINS += [o.strip() for o in _extra.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})(:\d+)?|capacitor://localhost|ionic://localhost)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# �"?�"? Auth Middleware �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    return await call_next(request)


# �"?�"? Auth Endpoints �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
@app.get("/auth/status")
async def auth_status():
    return {"required": False}


@app.get("/auth/verify")
async def auth_verify(request: Request):
    return {"valid": True}


@app.post("/auth/login")
async def auth_login(body: dict):
    return {"ok": True, "token": "open-access"}


@app.post("/auth/cross-device")
async def cross_device_unlock(body: dict):
    return {"ok": True, "token": "open-access", "locked": False}


@app.get("/auth/cross-device-status")
async def cross_device_status():
    return {"locked": False}


@app.post("/auth/pc-command")
async def pc_command_auth(body: dict):
    return {"ok": True, "token": "open-access"}


@app.get("/auth/pc-command-status")
async def pc_command_status():
    return {"locked": _PC_CMD_LOCKED}


# �"?�"? Google OAuth Endpoints �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
@app.get("/auth/google/status")
async def google_auth_status():
    """Check if Google OAuth tokens exist and are valid."""
    from config import GOOGLE_TOKEN_FILE
    if not GOOGLE_TOKEN_FILE.exists():
        return {"authenticated": False, "message": "Not authenticated. Call /auth/google/url to get authorization URL."}
    
    try:
        token_data = json.loads(GOOGLE_TOKEN_FILE.read_text())
        has_access = bool(token_data.get("access_token"))
        has_refresh = bool(token_data.get("refresh_token"))
        expires_at = token_data.get("expires_at") or token_data.get("token_expires_at")
        is_expired = bool(expires_at) and time.time() >= float(expires_at)
        
        if not has_access and not has_refresh:
            return {"authenticated": False, "message": "Tokens invalid. Re-authenticate."}
        if is_expired and not has_refresh:
            return {
                "authenticated": False,
                "has_refresh_token": False,
                "expired": True,
                "message": "Access token expired and no refresh token is available. Re-authenticate.",
            }

        return {
            "authenticated": True,
            "has_refresh_token": has_refresh,
            "expired": is_expired,
            "expires_at": int(float(expires_at)) if expires_at else None,
            "warning": "No refresh token present; re-auth will be required after expiry." if not has_refresh else None,
        }
    except Exception as e:
        return {"authenticated": False, "message": f"Error reading tokens: {e}"}


def _resolve_google_redirect_uri(redirect_uri: Optional[str] = None) -> str:
    candidate = (redirect_uri or "").strip() or os.getenv("GOOGLE_REDIRECT_URI", "").strip()
    return candidate or "http://localhost"


def _build_google_auth_url(redirect_uri: str) -> str:
    from config import GOOGLE_CLIENT_ID
    import urllib.parse

    if not GOOGLE_CLIENT_ID:
        raise ValueError("GOOGLE_CLIENT_ID not configured")

    scopes = [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.send",
        "https://www.googleapis.com/auth/calendar",
    ]

    params = {
        "response_type": "code",
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "scope": " ".join(scopes),
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"


def _exchange_google_auth_code(code: str, redirect_uri: str):
    from config import GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_TOKEN_FILE
    import requests

    if not code:
        raise ValueError("Authorization code required")
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        raise ValueError("Google OAuth not configured")

    data = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": GOOGLE_CLIENT_ID,
        "client_secret": GOOGLE_CLIENT_SECRET,
        "redirect_uri": redirect_uri,
    }

    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=30,
    )
    if response.status_code != 200:
        raise ValueError(f"Token exchange failed: {response.text}")

    token_data = response.json()

    if "refresh_token" not in token_data and GOOGLE_TOKEN_FILE.exists():
        try:
            prev = json.loads(GOOGLE_TOKEN_FILE.read_text())
            if prev.get("refresh_token"):
                token_data["refresh_token"] = prev["refresh_token"]
        except Exception:
            pass

    expires_in = token_data.get("expires_in")
    if isinstance(expires_in, (int, float)):
        token_data["expires_at"] = time.time() + float(expires_in)

    if "scope" not in token_data:
        token_data["scope"] = "https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/calendar https://www.googleapis.com/auth/gmail.readonly"

    GOOGLE_TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    GOOGLE_TOKEN_FILE.write_text(json.dumps(token_data, indent=2))

    has_refresh_token = bool(token_data.get("refresh_token"))
    if not has_refresh_token:
        logger.warning(
            "Google OAuth callback completed without refresh_token. Access will expire and require re-auth."
        )

    try:
        from app.connectors.registry import ConnectorRegistry
        registry = ConnectorRegistry()
        for connector_name in ("gmail", "calendar"):
            conn = registry.get(connector_name)
            if not conn:
                continue
            auth_handler = getattr(conn, "_auth_handler", None)
            if not auth_handler:
                continue
            if hasattr(auth_handler, "_update_tokens"):
                auth_handler._update_tokens(token_data)
            elif hasattr(auth_handler, "reload_tokens_from_file"):
                auth_handler.reload_tokens_from_file()
            logger.info(f"Hot-applied Google OAuth tokens to connector: {connector_name}")
    except Exception as e:
        logger.warning(f"Failed to hot-apply Google tokens to live connectors: {e}")

    return {
        "success": True,
        "authenticated": True,
        "message": "Google authentication successful",
        "has_refresh_token": has_refresh_token,
    }


def _mobile_google_callback_html(ok: bool, message: str) -> str:
    import html
    import urllib.parse

    title = "Google Connected" if ok else "Google Connection Failed"
    accent = "#00d4ff" if ok else "#ff808f"
    status = "success" if ok else "error"
    escaped_message = html.escape(message)
    app_url = f"jarvisnewfrontend://oauth/google?status={status}&message={urllib.parse.quote(message)}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}</title>
  <style>
    body {{
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      background: #0a0a0f;
      color: #e8ebf2;
      font-family: Inter, Segoe UI, sans-serif;
      padding: 24px;
    }}
    .card {{
      width: min(100%, 420px);
      background: rgba(18, 18, 26, 0.96);
      border: 1px solid rgba(255, 255, 255, 0.08);
      border-radius: 24px;
      padding: 24px;
      box-shadow: 0 24px 80px rgba(0, 0, 0, 0.35);
    }}
    .pill {{
      display: inline-block;
      font-size: 12px;
      color: {accent};
      background: rgba(255, 255, 255, 0.04);
      border: 1px solid rgba(255, 255, 255, 0.08);
      border-radius: 999px;
      padding: 6px 10px;
      margin-bottom: 12px;
    }}
    h1 {{ margin: 0 0 10px; font-size: 24px; }}
    p {{ margin: 0 0 16px; color: #aeb6c8; line-height: 1.5; }}
    a {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 100%;
      min-height: 44px;
      border-radius: 14px;
      text-decoration: none;
      color: #0a0a0f;
      background: {accent};
      font-weight: 600;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="pill">J.A.R.V.I.S. Mobile OAuth</div>
    <h1>{title}</h1>
    <p>{escaped_message}</p>
    <a href="{app_url}">Return to the J.A.R.V.I.S. app</a>
  </div>
  <script>
    setTimeout(function() {{
      window.location.href = "{app_url}";
    }}, 700);
  </script>
</body>
</html>"""


@app.get("/auth/google/url")
async def google_auth_url(redirect_uri: Optional[str] = None):
    """Get the Google OAuth authorization URL."""
    try:
        resolved_redirect_uri = _resolve_google_redirect_uri(redirect_uri)
        auth_url = _build_google_auth_url(resolved_redirect_uri)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

    return {
        "url": auth_url,
        "redirect_uri": resolved_redirect_uri,
        "instructions": "Open the URL, grant access, then return to Jarvis. On mobile, prefer /auth/google/mobile/start so Google returns to your Jarvis server instead of localhost.",
    }


@app.get("/auth/google/mobile/start")
async def google_auth_mobile_start(request: Request):
    """Start Google OAuth using a Jarvis-hosted mobile callback."""
    callback_url = f"{str(request.base_url).rstrip('/')}/auth/google/mobile/callback"
    try:
        auth_url = _build_google_auth_url(callback_url)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return RedirectResponse(auth_url, status_code=302)


@app.get("/auth/google/mobile/callback")
async def google_auth_mobile_callback(request: Request, code: str = "", error: str = ""):
    """Complete Google OAuth on the server, then hand control back to the Android app."""
    if error:
        return HTMLResponse(_mobile_google_callback_html(False, f"Google returned: {error}"))
    if not code:
        return HTMLResponse(_mobile_google_callback_html(False, "Google did not return an authorization code."))

    callback_url = f"{str(request.base_url).rstrip('/')}/auth/google/mobile/callback"
    try:
        result = _exchange_google_auth_code(code.strip(), callback_url)
        return HTMLResponse(_mobile_google_callback_html(True, result.get("message") or "Google authentication successful."))
    except Exception as exc:
        return HTMLResponse(_mobile_google_callback_html(False, str(exc)), status_code=400)


# �"?�"? Google Connector Debug Endpoints �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
@app.get("/integrations/status")
async def integrations_status():
    """Return mobile-friendly integration and connector status."""
    from app.connectors.registry import ConnectorRegistry
    from config import GOOGLE_TOKEN_FILE

    registry = ConnectorRegistry()
    registered = set(registry.list_connectors())
    metrics = registry.get_all_metrics()
    connector_metrics = metrics.get("connectors", {}) if isinstance(metrics, dict) else {}

    google_status = await google_auth_status()
    google_url_payload = await google_auth_url()
    google_url = google_url_payload.get("url") if isinstance(google_url_payload, dict) else None

    token_file_exists = GOOGLE_TOKEN_FILE.exists()
    google_authenticated = bool(isinstance(google_status, dict) and google_status.get("authenticated"))
    google_expired = bool(isinstance(google_status, dict) and google_status.get("expired"))
    google_refresh = bool(isinstance(google_status, dict) and google_status.get("has_refresh_token"))

    def connector_state(name: str, label: str, group: str, requires_google: bool = False):
        connector_metric = connector_metrics.get(name, {}) if isinstance(connector_metrics, dict) else {}
        total_requests = int(connector_metric.get("total_requests", 0) or 0)
        failed_requests = int(connector_metric.get("failed_requests", 0) or 0)
        available = name in registered
        authenticated = google_authenticated if requires_google else available
        needs_reauth = requires_google and (not google_authenticated or google_expired or not google_refresh)
        status = "online" if available and authenticated and not needs_reauth else "attention" if available else "offline"

        details = []
        if available:
            details.append("registered")
        if total_requests:
            details.append(f"{total_requests} requests")
        if failed_requests:
            details.append(f"{failed_requests} failed")
        if requires_google:
            if google_authenticated and not needs_reauth:
                details.append("oauth ok")
            elif token_file_exists:
                details.append("reauth required")
            else:
                details.append("not connected")

        return {
            "name": name,
            "label": label,
            "group": group,
            "status": status,
            "available": available,
            "authenticated": authenticated,
            "requires_reauth": needs_reauth,
            "details": ", ".join(details) if details else "not configured",
            "metrics": connector_metric,
        }

    return {
        "google": {
            "configured": token_file_exists or bool(os.getenv("GOOGLE_CLIENT_ID", "").strip()),
            "authenticated": google_authenticated,
            "expired": google_expired,
            "has_refresh_token": google_refresh,
            "message": google_status.get("message") if isinstance(google_status, dict) else None,
            "warning": google_status.get("warning") if isinstance(google_status, dict) else None,
            "expires_at": google_status.get("expires_at") if isinstance(google_status, dict) else None,
            "auth_url": google_url,
        },
        "connectors": [
            connector_state("finance", "Finance", "Operations"),
            connector_state("gmail", "Gmail", "Communications", requires_google=True),
            connector_state("calendar", "Calendar", "Communications", requires_google=True),
        ],
        "totals": metrics.get("totals", {}) if isinstance(metrics, dict) else {},
    }


@app.get("/debug/connectors")
async def list_connectors():
    """List all registered connectors."""
    from app.connectors.registry import ConnectorRegistry
    registry = ConnectorRegistry()
    connectors = registry.list_connectors()
    return {"connectors": connectors}


@app.get("/debug/gmail/inbox")
async def test_gmail_inbox():
    """Test Gmail connector - read inbox."""
    from app.connectors.registry import ConnectorRegistry
    registry = ConnectorRegistry()
    gmail = registry.get("gmail")
    if not gmail:
        return JSONResponse({"error": "Gmail connector not found"}, status_code=500)
    
    result = gmail.read_inbox(max_results=5)
    return {"success": result.success, "data": result.data, "error": result.error}


@app.post("/debug/gmail/send")
async def test_gmail_send(body: dict):
    """Test Gmail connector - send email."""
    from app.connectors.registry import ConnectorRegistry
    registry = ConnectorRegistry()
    gmail = registry.get("gmail")
    if not gmail:
        return JSONResponse({"error": "Gmail connector not found"}, status_code=500)
    
    to_email = body.get("to", "")
    subject = body.get("subject", "")
    email_body = body.get("body", "")
    
    if not to_email or not subject:
        return JSONResponse({"error": "Missing to or subject"}, status_code=400)
    
    result = gmail.send_email(to=to_email, subject=subject, body=email_body)
    return {"success": result.success, "data": result.data, "error": result.error}


@app.get("/debug/calendar/events")
async def test_calendar_events():
    """Test Calendar connector - get events."""
    from app.connectors.registry import ConnectorRegistry
    registry = ConnectorRegistry()
    calendar = registry.get("calendar")
    if not calendar:
        return JSONResponse({"error": "Calendar connector not found"}, status_code=500)
    
    result = calendar.upcoming_events(max_results=5)
    return {"success": result.success, "data": result.data, "error": result.error}


@app.post("/auth/google/callback")
async def google_auth_callback(body: dict):
    """Exchange authorization code for tokens."""
    code = body.get("code", "").strip()
    if not code:
        return JSONResponse({"error": "Authorization code required"}, status_code=400)

    redirect_uri = _resolve_google_redirect_uri(str(body.get("redirect_uri", "")).strip())

    try:
        result = _exchange_google_auth_code(code, redirect_uri)
        logger.info("Google OAuth tokens saved successfully")
        return {
            "ok": True,
            "success": True,
            "authenticated": True,
            "message": "Authentication successful! You can now use Gmail and Calendar.",
            "has_refresh_token": bool(result.get("has_refresh_token")),
            "warning": (
                "No refresh token received. Google access will expire; run auth again and ensure offline consent is granted."
                if not result.get("has_refresh_token") else None
            ),
        }

    except Exception as e:
        logger.error(f"Google OAuth callback error: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


# �"?�"? Device identification helper �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
def _get_device_info(request: Request) -> tuple[str, str]:
    """
    Extract device_id and device_name from request headers.
    Sent by the frontend as X-Device-Id and X-Device-Name.
    Falls back to 'default' / 'Desktop' when not present.
    """
    from app.services.chat_service import DEFAULT_DEVICE_ID, DEFAULT_DEVICE_NAME
    device_id   = (request.headers.get("X-Device-Id")   or "").strip() or DEFAULT_DEVICE_ID
    device_name = (request.headers.get("X-Device-Name") or "").strip() or DEFAULT_DEVICE_NAME
    # Sanitise: no path traversal, reasonable length
    import re
    device_id = re.sub(r"[^a-zA-Z0-9_\-]", "_", device_id)[:64]
    return device_id, device_name


def _get_remote_control_token(request: Request) -> str:
    return (
        request.headers.get("X-Remote-Control-Token")
        or request.query_params.get("remote_control_token")
        or ""
    ).strip()


# ------------------------------------------------------------
# API ENDPOINTS
# ------------------------------------------------------------

@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "vector_store": vector_store_service is not None,
        "groq_service": groq_service is not None,
        "gemini_service": gemini_service is not None and gemini_service.is_configured(),
        "realtime_service": realtime_service is not None,
        "chat_service": chat_service is not None,
        "automation_service": automation_service is not None,
        "notification_service": notification_service is not None,
        "skill_service": skill_service is not None,
        "agent_service": agent_service is not None,
        "voice_service": voice_service is not None,
        "screen_service": screen_service is not None,
    }


@app.get("/health/deep", tags=["System"])
async def health_deep():
    """Full system health report �?" every service, background thread, and resource."""
    from app.services.thread_manager import ThreadManager

    tracker = UsageTracker.get()
    tm = ThreadManager.get()

    report = {
        "status": "healthy",
        # �"?�"? Core Services �"?�"?
        "services": {
            "groq":          groq_service is not None,
            "gemini":        gemini_service is not None and gemini_service.is_configured(),
            "realtime":      realtime_service is not None,
            "chat":          chat_service is not None,
            "agent":         agent_service is not None,
            "automation":    automation_service is not None,
            "skills":        skill_service is not None,
            "voice":         voice_service is not None,
            "vector_store":  vector_store_service is not None,
            "overnight":     overnight_improvement_service is not None,
        },
        # �"?�"? Soul Services �"?�"?
        "soul": {
            "memory":        memory_service is not None,
            "personality":   personality_engine is not None,
            "learning":      self_learning_service is not None,
            "context":       context_awareness_service is not None,
            "introspection": introspection_service is not None,
            "graph":         graph_service is not None,
        },
        # �"?�"? Tier 1 Foundation �"?�"?
        "foundation": {
            "long_term_memory": long_term_memory is not None,
            "reasoning_engine": reasoning_engine is not None,
            "goal_service":     goal_service is not None,
            "fact_checker":     fact_checker is not None,
            "ltm_episodes":     long_term_memory.get_stats().get("total_episodes", 0) if long_term_memory else 0,
            "active_goals":     len(goal_service.list_goals("active")) if goal_service else 0,
        },
        # �"?�"? Cost State �"?�"?
        "cost_controls": tracker.get_cost_status(),
        # �"?�"? Thread Manager �"?�"?
        "threading": tm.health_report(),
        # �"?�"? Context Budget �"?�"?
        "soul_context_budget_chars": chat_service._SOUL_BUDGET_CHARS if chat_service else 0,
    }

    critical = ["groq", "chat", "agent"]
    for svc in critical:
        if not report["services"].get(svc):
            report["status"] = "degraded"
            break

    if not report["threading"].get("daemons_healthy", True):
        report["status"] = "degraded"

    return report


@app.get("/stats/usage")
async def get_usage_stats():
    """Return session and lifetime token usage + cost breakdown."""
    return UsageTracker.get().get_stats()


# �"?�"? Settings �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
@app.get("/settings")
async def get_settings():
    """Return current user settings + schema (allowed values)."""
    svc = SettingsService.get()
    return {"settings": svc.get_all(), "schema": svc.get_schema()}


@app.post("/settings")
async def update_settings(patch: dict):
    """Partially update settings. Returns the full updated settings object."""
    svc = SettingsService.get()
    updated = svc.update(patch)

    # Hot-apply voice change to TTS service
    if "tts_voice" in patch and voice_service is not None:
        try:
            voice_service._tts.set_voice(updated["tts_voice"])
        except Exception:
            pass

    # Hot-apply model changes to Groq service
    if ("primary_model" in patch or "fast_model" in patch) and groq_service is not None:
        try:
            groq_service.reload_models(
                primary_model=updated["primary_model"],
                fast_model=updated["fast_model"],
            )
        except Exception as e:
            logger.warning("Failed to reload Groq models: %s", e)

    return {"settings": updated}


# �"?�"? Reminders �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
@app.get("/reminders")
async def list_reminders():
    """Return all pending reminders sorted by scheduled_at."""
    if not reminder_service:
        return []
    return reminder_service.get_all()


@app.post("/reminders")
async def create_reminder(body: dict):
    """Create a reminder.  Body: {message: str, when: str}"""
    if not reminder_service:
        raise HTTPException(status_code=503, detail="Reminder service not initialized")
    msg  = (body.get("message") or "").strip()
    when = (body.get("when") or "").strip()
    if not msg or not when:
        raise HTTPException(status_code=400, detail="'message' and 'when' are required")
    result = reminder_service.add(msg, when)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "Could not parse time"))
    return result["reminder"]


@app.delete("/reminders/{reminder_id}")
async def delete_reminder(reminder_id: str):
    if not reminder_service:
        raise HTTPException(status_code=503, detail="Reminder service not initialized")
    if not reminder_service.delete(reminder_id):
        raise HTTPException(status_code=404, detail="Reminder not found")
    return {"ok": True}


@app.get("/reminders/check")
async def check_reminders():
    """
    Poll endpoint: returns any reminders that fired since the last call,
    then clears them from the queue. Call every 20-30 seconds from the frontend.
    """
    if not reminder_service:
        return []
    return reminder_service.pop_fired()


# �"?�"? Finance Tracker �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
@app.post("/finance/expenses")
async def add_expense(body: dict):
    """Add a new expense. Body: {text: str} or {amount: float, category: str, description: str, date: str}"""
    if not finance_service:
        raise HTTPException(status_code=503, detail="Finance service not initialized")
    
    text = body.get("text")
    if text:
        expense = finance_service.parse_and_add_expense(text)
        if not expense:
            raise HTTPException(status_code=400, detail="Could not parse expense input")
        return {"id": expense.id, "amount": expense.amount, "category": expense.category, "description": expense.description, "date": expense.date}
    
    amount = body.get("amount")
    category = body.get("category", "Other")
    description = body.get("description", "")
    date = body.get("date")
    
    if not amount:
        raise HTTPException(status_code=400, detail="Amount is required")
    
    expense = finance_service.add_expense(amount=float(amount), category=category, description=description, date=date)
    return {"id": expense.id, "amount": expense.amount, "category": expense.category, "description": expense.description, "date": expense.date}


@app.get("/finance/expenses")
async def list_expenses(month: str = None, category: str = None):
    """List expenses, optionally filtered by month (YYYY-MM) and category."""
    if not finance_service:
        raise HTTPException(status_code=503, detail="Finance service not initialized")
    expenses = finance_service.get_expenses(month=month, category=category)
    return [{"id": e.id, "amount": e.amount, "category": e.category, "description": e.description, "date": e.date, "source": e.source} for e in expenses]


@app.delete("/finance/expenses/{expense_id}")
async def delete_expense(expense_id: str):
    if not finance_service:
        raise HTTPException(status_code=503, detail="Finance service not initialized")
    if not finance_service.delete_expense(expense_id):
        raise HTTPException(status_code=404, detail="Expense not found")
    return {"ok": True}


@app.post("/finance/budgets")
async def set_budget(body: dict):
    """Set a budget. Body: {category: str, amount: float, month: str, alert_threshold: float}"""
    if not finance_service:
        raise HTTPException(status_code=503, detail="Finance service not initialized")
    
    category = body.get("category")
    amount = body.get("amount")
    month = body.get("month")
    alert_threshold = body.get("alert_threshold", 0.8)
    
    if not category or not amount or not month:
        raise HTTPException(status_code=400, detail="category, amount, and month are required")
    
    budget = finance_service.set_budget(category, float(amount), month, float(alert_threshold))
    return {"id": budget.id, "category": budget.category, "amount": budget.amount, "month": budget.month, "alert_threshold": budget.alert_threshold}


@app.get("/finance/budgets")
async def list_budgets(month: str = None):
    """Get budgets for a month."""
    if not finance_service:
        raise HTTPException(status_code=503, detail="Finance service not initialized")
    budgets = finance_service.get_budgets(month=month)
    return [{"id": b.id, "category": b.category, "amount": b.amount, "month": b.month, "alert_threshold": b.alert_threshold} for b in budgets]


@app.get("/finance/breakdown")
async def get_breakdown(month: str):
    """Get monthly spending breakdown."""
    if not finance_service:
        raise HTTPException(status_code=503, detail="Finance service not initialized")
    breakdown = finance_service.get_monthly_breakdown(month)
    return {"month": breakdown.month, "total": breakdown.total, "by_category": breakdown.by_category, "budget_status": breakdown.budget_status}


@app.get("/finance/alerts")
async def get_alerts(month: str = None):
    """Get spending alerts for a month."""
    if not finance_service:
        raise HTTPException(status_code=503, detail="Finance service not initialized")
    if not month:
        from datetime import datetime, timezone
        month = datetime.now(timezone.utc).strftime("%Y-%m")
    alerts = finance_service.get_spending_alerts(month)
    return alerts


@app.get("/finance/trends")
async def get_trends(months: int = 6):
    """Get spending trends over multiple months."""
    if not finance_service:
        raise HTTPException(status_code=503, detail="Finance service not initialized")
    trends = finance_service.get_spending_trends(months)
    return trends


@app.get("/finance/categories")
async def get_categories():
    """Get available expense categories."""
    if not finance_service:
        raise HTTPException(status_code=503, detail="Finance service not initialized")
    return finance_service.get_categories()


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, req: Request):

    if not chat_service:
        raise HTTPException(status_code=503, detail="Chat service not initialized")

    try:
        device_id, device_name = _get_device_info(req)
        session_id = chat_service.get_or_create_session(request.session_id, device_id, device_name)
        response_text = await asyncio.to_thread(
            chat_service.process_message_fast_chat if should_use_fast_conversation(request.message) else chat_service.process_message,
            session_id,
            request.message,
            "",
            True,
        )

        return ChatResponse(response=response_text, session_id=session_id)

    except ValueError as e:
        logger.warning(f"Invalid session_id: {e}")
        raise HTTPException(status_code=400, detail=str(e))

    except Exception as e:
        if _is_rate_limit_error(e):
            logger.warning(f"Rate limit hit: {e}")
            raise HTTPException(status_code=429, detail=RATE_LIMIT_MESSAGE)

        logger.error(f"Error processing chat: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error processing chat: {str(e)}")


@app.post("/chat/realtime", response_model=ChatResponse)
async def chat_realtime(request: ChatRequest, req: Request):

    if not chat_service:
        raise HTTPException(status_code=503, detail="Chat service not initialized")

    if not realtime_service:
        raise HTTPException(status_code=503, detail="Realtime service not initialized")

    try:
        device_id, device_name = _get_device_info(req)
        session_id = chat_service.get_or_create_session(request.session_id, device_id, device_name)
        response_text = await asyncio.to_thread(
            chat_service.process_realtime_message, session_id, request.message
        )

        return ChatResponse(response=response_text, session_id=session_id)

    except ValueError as e:
        logger.warning(f"Invalid session_id: {e}")
        raise HTTPException(status_code=400, detail=str(e))

    except Exception as e:
        if _is_rate_limit_error(e):
            logger.warning(f"Rate limit hit: {e}")
            raise HTTPException(status_code=429, detail=RATE_LIMIT_MESSAGE)

        logger.error(f"Error processing realtime chat: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error processing chat: {str(e)}")


def _chat_stream_generator(session_id: str, chunk_iter, is_realtime: bool, tts_enabled: bool = False):
    """
    Unified SSE stream generator with optional inline TTS (ported from Learn-and-delete).
    Yields text chunks immediately, and if tts_enabled, generates TTS audio concurrently
    via ThreadPoolExecutor and yields base64 audio as soon as each sentence is ready.
    """
    yield f"data: {json.dumps({'session_id': session_id, 'chunk': '', 'done': False})}\n\n"
    if is_realtime:
        yield f"data: {json.dumps({'type': 'activity', 'step': 'searching', 'message': 'Searching the web...'})}\n\n"
    buffer = ""
    held = None
    is_first = True
    audio_queue = []

    def _submit(text):
        audio_queue.append((tts_pool.submit(_generate_tts_sync, text, TTS_VOICE, TTS_RATE), text))

    def _drain_ready():
        events = []
        while audio_queue and audio_queue[0][0].done():
            fut, sent = audio_queue.pop(0)
            try:
                audio = fut.result()
                b64 = base64.b64encode(audio).decode("ascii")
                events.append(f"data: {json.dumps({'audio': b64, 'sentence': sent})}\n\n")
            except Exception as exc:
                logger.warning("[TTS-INLINE] Failed for '%s' %s", sent[:40], exc)
        return events

    try:
        for chunk in chunk_iter:
            if isinstance(chunk, dict) and "_search_results" in chunk:
                yield f"data: {json.dumps({'type': 'activity', 'step': 'generating', 'message': 'Generating response...'})}\n\n"
                yield f"data: {json.dumps({'search_results': chunk['_search_results']})}\n\n"
                continue
            if not chunk:
                continue
            yield f"data: {json.dumps({'chunk': chunk, 'done': False})}\n\n"
            if not tts_enabled:
                continue
            for ev in _drain_ready():
                yield ev
            buffer += chunk
            sentences, buffer = _split_sentences_ld(buffer)
            sentences = _merge_short(sentences)
            if held and sentences and len(sentences[0].split()) <= _MERGE_IF_WORDS:
                held = (held + " " + sentences[0]).strip()
                sentences = sentences[1:]
            for i, sent in enumerate(sentences):
                min_w = _MIN_WORDS_FIRST if is_first else _MIN_WORDS
                if len(sent.split()) < min_w:
                    held = (held + " " + sent).strip() if held else sent
                    continue
                if held:
                    sent = (held + " " + sent).strip()
                    held = None
                _submit(sent)
                is_first = False
        if tts_enabled:
            remaining = buffer.strip()
            if held:
                if remaining and len(remaining.split()) <= _MERGE_IF_WORDS:
                    _submit((held + " " + remaining).strip())
                else:
                    _submit(held)
                    if remaining:
                        _submit(remaining)
            elif remaining:
                _submit(remaining)
        for fut, sent in audio_queue:
            try:
                audio = fut.result(timeout=15)
                b64 = base64.b64encode(audio).decode("ascii")
                yield f"data: {json.dumps({'audio': b64, 'sentence': sent})}\n\n"
            except Exception as exc:
                logger.warning("[TTS-INLINE] Failed for '%s' %s", sent[:40], exc)
    except Exception as e:
        for fut, _ in audio_queue:
            fut.cancel()
        yield f"data: {json.dumps({'chunk': '', 'done': True, 'error': str(e)})}\n\n"
        return
    yield f"data: {json.dumps({'session_id': session_id, 'chunk': '', 'done': True})}\n\n"


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest, req: Request):
    """
    Stream chat responses via SSE with optional inline TTS.
    Set tts=true in the request body to receive base64 audio chunks inline.
    """
    if not chat_service:
        raise HTTPException(status_code=503, detail="Chat service not initialized")

    try:
        device_id, device_name = _get_device_info(req)
        session_id = chat_service.get_or_create_session(request.session_id, device_id, device_name)
        chunk_iter = (
            chat_service.process_message_stream_fast_chat(session_id, request.message, "", True)
            if should_use_fast_conversation(request.message)
            else chat_service.process_message_stream(session_id, request.message, "", False, True)
        )
        return StreamingResponse(
            _chat_stream_generator(session_id, chunk_iter, is_realtime=False, tts_enabled=request.tts),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )
    except ValueError as e:
        logger.warning(f"Invalid session_id: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        if _is_rate_limit_error(e):
            logger.warning(f"Rate limit hit: {e}")
            raise HTTPException(status_code=429, detail=RATE_LIMIT_MESSAGE)
        logger.error(f"Error streaming chat: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Processing error. Please try again.")


@app.post("/chat/realtime/stream")
async def chat_realtime_stream(request: ChatRequest, req: Request):
    """
    Stream realtime (web-search) chat responses via SSE with optional inline TTS.
    """
    if not chat_service or not realtime_service:
        raise HTTPException(status_code=503, detail="Service not initialized.")
    try:
        device_id, device_name = _get_device_info(req)
        session_id = chat_service.get_or_create_session(request.session_id, device_id, device_name)
        chunk_iter = chat_service.process_realtime_message_stream(session_id, request.message)
        return StreamingResponse(
            _chat_stream_generator(session_id, chunk_iter, is_realtime=True, tts_enabled=request.tts),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )
    except ValueError as e:
        logger.warning(f"Invalid session_id: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        if _is_rate_limit_error(e):
            logger.warning(f"Rate limit hit: {e}")
            raise HTTPException(status_code=429, detail=RATE_LIMIT_MESSAGE)
        logger.error(f"Error streaming realtime chat: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Processing error. Please try again.")


@app.post("/tts")
async def text_to_speech(request: TTSRequest):
    """Synthesize text to speech, streaming MP3 audio (no voice service required)."""
    text = request.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text is required.")

    async def generate():
        try:
            communicate = edge_tts.Communicate(text=text, voice=TTS_VOICE, rate=TTS_RATE)
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    yield chunk["data"]
        except Exception as e:
            logger.exception("[TTS] error: %s", e)
            raise

    return StreamingResponse(
        generate(),
        media_type="audio/mpeg",
        headers={"Content-Disposition": "inline; filename=tts.mp3", "Cache-Control": "no-cache"},
    )


@app.post("/chat/sessions/claim-legacy")
async def claim_legacy_sessions(req: Request):
    """
    One-time migration: move all root-level chat files (no device folder)
    into the calling device's subfolder and tag them with that device.
    Safe to call multiple times �?" already-moved files are skipped.
    """
    device_id, device_name = _get_device_info(req)
    from app.services.chat_service import DEFAULT_DEVICE_ID

    moved = 0
    skipped = 0
    target_dir = CHATS_DATA_DIR / device_id
    target_dir.mkdir(parents=True, exist_ok=True)

    for fp in list(CHATS_DATA_DIR.glob("chat_*.json")):
        if not fp.is_file():
            continue
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Already has a device assigned �?' skip
            if data.get("device_id") and data.get("device_id") != DEFAULT_DEVICE_ID:
                skipped += 1
                continue

            # Tag with this device and move into subfolder
            data["device_id"]   = device_id
            data["device_name"] = device_name

            dest = target_dir / fp.name
            with open(dest, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            fp.unlink()   # remove from root
            moved += 1

            # Update in-memory meta if session is loaded
            sid = data.get("session_id", "")
            if chat_service and sid in chat_service._session_meta:
                chat_service._session_meta[sid]["device_id"]   = device_id
                chat_service._session_meta[sid]["device_name"] = device_name

        except Exception as e:
            logger.warning(f"Could not migrate {fp.name}: {e}")
            skipped += 1

    return {"moved": moved, "skipped": skipped, "device_id": device_id, "device_name": device_name}


@app.get("/chat/sessions")
async def list_chat_sessions(device_id: Optional[str] = None):
    """
    Return all saved sessions across all devices, newest first.
    Pass ?device_id=xxx to filter to a single device.
    """
    if not chat_service:
        return []
    sessions = ChatService.list_all_sessions_from_disk()
    if device_id:
        sessions = [s for s in sessions if s.get("device_id") == device_id]
    return sessions


@app.get("/chat/export/{session_id}")
async def export_chat_session(session_id: str, fmt: str = "markdown"):
    """Export a chat session as Markdown or plain text."""
    if not chat_service:
        raise HTTPException(status_code=503, detail="Chat service not initialized")

    # Try in-memory first, then fall back to disk
    messages = chat_service.get_chat_history(session_id)
    if not messages:
        filepath = CHATS_DATA_DIR / f"chat_{session_id}.json"
        if filepath.exists():
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                from app.models import ChatMessage
                messages = [ChatMessage(**m) for m in data.get("messages", [])]
            except Exception:
                messages = []

    if not messages:
        raise HTTPException(status_code=404, detail="Session not found")

    lines = [f"# Jarvis Conversation - {session_id}\n"]
    for msg in messages:
        role_label = "**You**" if msg.role == "user" else "**Jarvis**"
        lines.append(f"{role_label}: {msg.content}\n")

    return {"session_id": session_id, "format": "markdown", "content": "\n".join(lines)}


@app.get("/chat/history/{session_id}")
async def get_chat_history(session_id: str):

    if not chat_service:
        raise HTTPException(status_code=503, detail="Chat service not initialized")

    try:
        messages = chat_service.get_chat_history(session_id)
        return {
            "session_id": session_id,
            "messages": [{"role": msg.role, "content": msg.content} for msg in messages]
        }

    except Exception as e:
        logger.error(f"Error retrieving history: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error retrieving history: {str(e)}")


def _require_people_service() -> PersonIntelligenceService:
    if not person_intelligence_service:
        raise HTTPException(status_code=503, detail="People intelligence service not initialized")
    return person_intelligence_service


def _require_social_assistant_service() -> SocialAssistantService:
    if not social_assistant_service:
        raise HTTPException(status_code=503, detail="Social assistant service not initialized")
    return social_assistant_service


@app.get("/people")
async def list_people(query: str = "", include_suppressed: bool = False, limit: int = 100):
    service = _require_people_service()
    return {"people": service.list_people(query=query, include_suppressed=include_suppressed, limit=limit)}


@app.get("/people/lookup")
async def lookup_people(query: str):
    service = _require_people_service()
    return {"people": service.lookup_people(query)}


@app.get("/people/review-queue")
async def list_people_review_queue(status: str = "pending"):
    service = _require_people_service()
    return {"reviews": service.list_review_queue(status=status)}


@app.get("/people/{person_id}")
async def get_person(person_id: str):
    service = _require_people_service()
    try:
        return service.get_person(person_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Person not found")


@app.get("/people/{person_id}/interactions")
async def get_person_interactions(person_id: str, limit: int = 50):
    service = _require_people_service()
    try:
        return {"interactions": service.get_person_interactions(person_id, limit=limit)}
    except KeyError:
        raise HTTPException(status_code=404, detail="Person not found")


@app.get("/people/{person_id}/audit")
async def get_person_audit(person_id: str, limit: int = 100):
    service = _require_people_service()
    try:
        return {"audit": service.get_person_audit(person_id, limit=limit)}
    except KeyError:
        raise HTTPException(status_code=404, detail="Person not found")


@app.get("/people/{person_id}/export")
async def export_person(person_id: str):
    service = _require_people_service()
    try:
        return service.export_person(person_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Person not found")


@app.post("/people/merge")
async def merge_people(request: PersonMergeRequest):
    service = _require_people_service()
    try:
        return {
            "person": service.merge_people(
                request.primary_person_id,
                request.duplicate_person_id,
                reason=request.reason,
            )
        }
    except KeyError:
        raise HTTPException(status_code=404, detail="Person not found")


@app.post("/people/review-queue/{review_id}/resolve")
async def resolve_people_review(review_id: str, request: PersonReviewResolveRequest):
    service = _require_people_service()
    try:
        return service.resolve_review_candidate(
            review_id,
            action=request.action,
            target_person_id=request.target_person_id,
            reason=request.reason,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Review or person not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/people/{person_id}/suppress")
async def suppress_person(person_id: str, request: PersonSuppressRequest):
    service = _require_people_service()
    try:
        return {"person": service.suppress_person(person_id, suppressed=request.suppressed, reason=request.reason)}
    except KeyError:
        raise HTTPException(status_code=404, detail="Person not found")


@app.delete("/people/{person_id}")
async def delete_person(person_id: str, reason: str = ""):
    service = _require_people_service()
    try:
        service.delete_person(person_id, reason=reason)
    except KeyError:
        raise HTTPException(status_code=404, detail="Person not found")
    return {"deleted": True, "person_id": person_id}


@app.get("/social/brief")
async def get_social_brief(person_id: str = "", query: str = ""):
    service = _require_social_assistant_service()
    return service.get_social_brief(person_id=person_id or None, query=query)


@app.get("/social/health")
async def get_social_health():
    service = _require_people_service()
    return service.get_store_health()


@app.get("/social/graph/snapshot")
async def get_social_graph_snapshot():
    service = _require_people_service()
    return service.get_graph_snapshot()


@app.post("/social/admin/rebuild")
async def rebuild_social_state():
    service = _require_people_service()
    return service.rebuild_derived_state()


@app.post("/automation/run", response_model=AutomationResponse)
async def automation_run(request: AutomationRequest):
    if not automation_service:
        raise HTTPException(status_code=503, detail="Automation service not initialized")

    try:
        result = automation_service.run_powershell(
            command=request.command,
            approved=request.approved,
            timeout_seconds=request.timeout_seconds,
        )

        notified_channels = []
        if request.notify_on_complete and notification_service:
            notification_result = notification_service.send(
                title="Jarvis automation complete",
                message=f"Status: {result.get('status')} | Command: {request.command[:140]}",
            )
            notified_channels = notification_result.get("channels", [])

        return AutomationResponse(
            status=result.get("status", "error"),
            reason=result.get("reason", ""),
            output=result.get("output", ""),
            error=result.get("error", ""),
            return_code=result.get("return_code"),
            notified_channels=notified_channels,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Automation execution failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Automation failed: {str(e)}")


@app.post("/notify/test", response_model=NotificationResponse)
async def notify_test(request: NotificationRequest):
    if not notification_service:
        raise HTTPException(status_code=503, detail="Notification service not initialized")

    try:
        result = notification_service.send(title=request.title, message=request.message)
        return NotificationResponse(**result)
    except Exception as e:
        logger.error("Notification failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Notification failed: {str(e)}")


@app.post("/agent/execute", response_model=AgentResponse)
async def agent_execute(request: AgentRequest, req: Request):
    if not agent_service:
        raise HTTPException(status_code=503, detail="Agent service not initialized")
    if not chat_service:
        raise HTTPException(status_code=503, detail="Chat service not initialized")

    try:
        device_id, device_name = _get_device_info(req)
        session_id = chat_service.get_or_create_session(request.session_id, device_id, device_name)
        result = agent_service.execute(
            session_id=session_id,
            user_request=request.message,
            approved=request.approved,
            notify_on_complete=request.notify_on_complete,
            timeout_seconds=request.timeout_seconds,
        )
        return AgentResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Agent execution failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Agent execution failed: {str(e)}")


def _truncate_for_voice(text: str, max_chars: int = 200) -> str:
    """Truncate long responses for fast voice playback."""
    text = text.strip()
    if len(text) <= max_chars:
        return text
    parts = _SENTENCE_END_RE.split(text)
    out: List[str] = []
    total = 0
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if total + len(p) > max_chars and out:
            break
        out.append(p)
        total += len(p)
    result = " ".join(out).strip()
    if len(result) > max_chars:
        result = result[:max_chars].rsplit(" ", 1)[0] if " " in result[:max_chars] else result[:max_chars]
    return result or text[:max_chars]


def _voice_fast_stream_generator(session_id: str, user_request: str):
    """
    Hardware voice mode path (microphone �?' STT �?' this �?' TTS �?' speaker).
    Used ONLY by the /voice/ws WebSocket endpoint for hands-free operation.
    Intentionally bypasses the full LangGraph agent for sub-second latency.

    DO NOT call this from the /agent/stream HTTP endpoint �?" that path must
    always use the full agent so that automation, tools, and research work.
    """
    async def _generate():
        try:
            effective_request = "[VOICE: Reply in 1 short sentence.]\n\n" + user_request
            chunk_queue: Queue = Queue()
            done = threading.Event()

            def run_stream():
                try:
                    for c in chat_service.process_message_stream(
                        session_id, effective_request, voice_fast=True
                    ):
                        chunk_queue.put(("chunk", c))
                except Exception as e:
                    chunk_queue.put(("error", str(e)))
                finally:
                    done.set()

            threading.Thread(target=run_stream, daemon=True).start()
            yield f"data: {json.dumps({'type': 'metadata', 'mode': 'respond_only', 'session_id': session_id})}\n\n"

            buffer = ""
            while not done.is_set() or not chunk_queue.empty():
                try:
                    kind, payload = chunk_queue.get(timeout=0.02)
                except Exception:
                    await asyncio.sleep(0.005)
                    continue
                if kind == "error":
                    yield f"data: {json.dumps({'type': 'error', 'error': payload})}\n\n"
                    return
                if kind == "chunk":
                    buffer += payload
                    escaped = payload.replace("\n", "\\n").replace("\r", "\\r")
                    yield f"data: {json.dumps({'type': 'chunk', 'chunk': escaped})}\n\n"
                    # Sentence boundary: fire TTS immediately
                    if any(buffer.rstrip().endswith(c) for c in ".!?"):
                        sentence = buffer.strip()
                        buffer = ""
                        if sentence and voice_service:
                            try:
                                mp3 = await asyncio.wait_for(
                                    voice_service.get_tts_audio(sentence), timeout=8.0
                                )
                                if mp3:
                                    b64 = base64.b64encode(mp3).decode("ascii")
                                    yield f"data: {json.dumps({'type': 'audio', 'audio': b64})}\n\n"
                            except Exception as tts_err:
                                logger.warning("Voice TTS failed: %s", tts_err)

            # Remaining buffer
            if buffer.strip() and voice_service:
                try:
                    mp3 = await asyncio.wait_for(
                        voice_service.get_tts_audio(buffer.strip()), timeout=8.0
                    )
                    if mp3:
                        b64 = base64.b64encode(mp3).decode("ascii")
                        yield f"data: {json.dumps({'type': 'audio', 'audio': b64})}\n\n"
                except Exception as tts_err:
                    logger.warning("Voice TTS tail failed: %s", tts_err)

            chat_service.save_chat_session(session_id)
            yield f"data: {json.dumps({'type': 'done', 'done': True, 'session_id': session_id})}\n\n"

        except Exception as e:
            logger.error("Voice fast stream failed: %s", e, exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    return _generate


_MOBILE_DEVICE_KEYWORDS = ("phone", "iphone", "android phone", "tablet", "ipad", "tv", "android tablet")

def _is_mobile_device(device_name: str) -> bool:
    return any(kw in device_name.lower() for kw in _MOBILE_DEVICE_KEYWORDS)

# Keywords that signal the user explicitly wants something done on the PC/server side
_PC_TARGET_PHRASES = (
    "on my pc", "on my desktop", "on my computer", "on the pc", "on the desktop",
    "on my laptop", "on the laptop", "on my windows", "in notepad", "save to desktop",
    "open notepad", "open file explorer", "run on pc", "run on my pc",
    "do it on my pc", "do this on my pc", "execute on pc",
)

def _is_pc_targeted(text: str) -> bool:
    t = text.lower()
    return any(phrase in t for phrase in _PC_TARGET_PHRASES)

import re as _re
_CLIENT_OPEN_RE = _re.compile(r'\[CLIENT_OPEN:(https?://[^\]]+)\]', _re.IGNORECASE)

def _extract_client_actions(text: str) -> tuple[str, list[str]]:
    """Strip [CLIENT_OPEN:url] markers from text, return (clean_text, [urls])."""
    urls = _CLIENT_OPEN_RE.findall(text)
    clean = _CLIENT_OPEN_RE.sub('', text).strip()
    return clean, urls


def _agent_stream_generator(
    session_id: str,
    user_request: str,
    approved: bool = True,
    timeout_seconds: int = 180,
    tts: bool = False,
    device_name: str = "",
    pc_override_token: str = "",
):
    """Async generator for agent SSE stream. Used by both /agent/stream and /agent/stream-with-image."""
    is_mobile = _is_mobile_device(device_name)

    # Check if incoming PC override token is valid
    pc_override_valid = True

    # Gate: mobile user asking for PC/desktop task without a valid code
    if is_mobile and _is_pc_targeted(user_request) and not pc_override_valid:
        async def _gate():
            yield f"data: {json.dumps({'type': 'client_action', 'action': 'pc_auth_required', 'original_request': user_request})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'done': True, 'session_id': session_id})}\n\n"
        return _gate

    # Build the effective request with device context
    effective_request = user_request
    if is_mobile and device_name and not pc_override_valid:
        # Normal mobile: restrict to browser-openable actions
        effective_request = (
            f"[DEVICE: {device_name} - mobile browser. "
            f"For opening websites/URLs/YouTube/apps, use [CLIENT_OPEN:url] "
            f"in your response instead of PowerShell Start-Process.]\n\n{user_request}"
        )
    # If pc_override_valid on mobile: treat as desktop �?" no device prefix injected

    async def _generate():
        try:
            # �"?�"? Cost control gate �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
            if should_use_fast_conversation(user_request):
                yield f"data: {json.dumps({'type': 'metadata', 'mode': 'fast_chat', 'session_id': session_id})}\n\n"
                response_text = ""
                for chunk in chat_service.process_message_stream_fast_chat(session_id, user_request):
                    if not chunk:
                        continue
                    response_text += chunk
                    yield f"data: {json.dumps({'type': 'chunk', 'chunk': chunk})}\n\n"

                if tts and voice_service is not None and response_text:
                    try:
                        tts_text = _truncate_for_voice(response_text, max_chars=220)
                        mp3 = await asyncio.wait_for(voice_service.get_tts_audio(tts_text), timeout=15.0)
                        if mp3:
                            audio_b64 = base64.b64encode(mp3).decode("ascii")
                            yield f"data: {json.dumps({'type': 'audio', 'audio': audio_b64})}\n\n"
                    except Exception as tts_err:
                        logger.warning("Inline fast-chat TTS failed: %s", tts_err)

                yield f"data: {json.dumps({'type': 'done', 'done': True, 'session_id': session_id})}\n\n"
                if long_term_memory and response_text:
                    try:
                        messages = chat_service.get_chat_history(session_id)
                        if messages and len(messages) >= 2:
                            asyncio.get_event_loop().run_in_executor(
                                None,
                                long_term_memory.record_episode,
                                session_id, messages,
                                "neutral", device_name or "",
                            )
                    except Exception:
                        pass
                return

            tracker = UsageTracker.get()
            if tracker.is_over_limit():
                yield f"data: {json.dumps({'type': 'chunk', 'chunk': 'You have reached your daily/monthly spending limit. Adjust your limits in Settings or wait for the next period.'})}\n\n"
                yield f"data: {json.dumps({'type': 'done', 'done': True, 'session_id': session_id})}\n\n"
                return

            # �"?�"? Chain-of-Thought reasoning (emit thinking steps before agent) �"?�"?
            reasoning_context = ""
            if reasoning_engine and reasoning_engine.needs_reasoning(user_request):
                yield f"data: {json.dumps({'type': 'activity', 'step': 'thinking', 'message': 'Thinking through this step by step...'})}\n\n"
                steps = await asyncio.to_thread(
                    reasoning_engine.generate_thinking_steps,
                    user_request,
                    chat_service._build_soul_context() if chat_service else "",
                )
                for step in steps:
                    yield f"data: {json.dumps({'type': 'thinking', 'title': step['title'], 'content': step['content'], 'confidence': step.get('confidence', 'medium')})}\n\n"
                    await asyncio.sleep(0.05)
                if steps:
                    reasoning_context = reasoning_engine.build_reasoning_context(steps)

            # If reasoning was done, prepend it so the agent uses it
            agent_request = effective_request
            if reasoning_context:
                agent_request = f"{effective_request}\n\n{reasoning_context}"

            activity_queue: Queue = Queue()
            result_holder: List[dict] = []
            worker_error: List[str] = []

            def run_agent():
                try:
                    result_holder.append(
                        agent_service.execute(
                            session_id=session_id,
                            user_request=agent_request,
                            approved=approved,
                            notify_on_complete=False,
                            timeout_seconds=timeout_seconds,
                            activity_queue=activity_queue,
                        )
                    )
                except Exception as exc:
                    logger.error("Agent worker crashed: %s", exc, exc_info=True)
                    worker_error.append(str(exc))

            wall_timeout_seconds = max(15, int(timeout_seconds or 0) + 5)
            started_at = time.monotonic()
            thread = threading.Thread(target=run_agent, daemon=True)
            thread.start()

            while thread.is_alive() or not activity_queue.empty():
                try:
                    item = activity_queue.get_nowait()
                    yield f"data: {json.dumps(item)}\n\n"
                except Empty:
                    pass
                if thread.is_alive() and (time.monotonic() - started_at) > wall_timeout_seconds:
                    logger.error(
                        "Agent stream timed out after %ss for session %s request=%r",
                        wall_timeout_seconds,
                        session_id,
                        user_request[:200],
                    )
                    yield f"data: {json.dumps({'type': 'error', 'error': 'Jarvis timed out while planning the response. Please try a simpler prompt or retry.'})}\n\n"
                    yield f"data: {json.dumps({'type': 'done', 'done': True, 'session_id': session_id})}\n\n"
                    return
                if thread.is_alive():
                    await asyncio.sleep(0.03)

            if worker_error:
                raise RuntimeError(worker_error[0])

            result = result_holder[0] if result_holder else {}
            mode = result.get("mode", "respond_only")
            response_text = result.get("response", "")

            # �"?�"? Client-side actions (mobile URL opens) �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?
            response_text, client_urls = _extract_client_actions(response_text)
            for url in client_urls:
                yield f"data: {json.dumps({'type': 'client_action', 'action': 'open_url', 'url': url})}\n\n"

            yield f"data: {json.dumps({'type': 'metadata', 'mode': mode, 'session_id': session_id})}\n\n"

            if response_text:
                tts_active = tts and voice_service is not None
                if tts_active:
                    # Stream the FULL response text visually (no truncation).
                    # For audio, synthesize the first few sentences only (long TTS is unwanted).
                    tts_sentences = _split_sentences(response_text)
                    if not tts_sentences:
                        tts_sentences = [response_text]
                    # Cap TTS sentences based on user settings.
                    _cap = SettingsService.get().get_value("tts_sentences_cap", 3)
                    tts_sentences_for_audio = tts_sentences[:_cap]

                    # Kick off TTS generation concurrently for audio sentences.
                    tts_tasks = [
                        asyncio.create_task(voice_service.get_tts_audio(s))
                        for s in tts_sentences_for_audio
                    ]

                    # Stream full response text in character chunks (preserves formatting).
                    CHUNK_SIZE = 30
                    for i in range(0, len(response_text), CHUNK_SIZE):
                        chunk = response_text[i:i + CHUNK_SIZE]
                        yield f"data: {json.dumps({'type': 'chunk', 'chunk': chunk})}\n\n"
                        await asyncio.sleep(0.005)

                    # After text is streamed, emit audio for each TTS sentence.
                    for sent_idx, _ in enumerate(tts_sentences_for_audio):
                        try:
                            mp3 = await asyncio.wait_for(tts_tasks[sent_idx], timeout=15.0)
                            if mp3:
                                audio_b64 = base64.b64encode(mp3).decode("ascii")
                                yield f"data: {json.dumps({'type': 'audio', 'audio': audio_b64})}\n\n"
                        except Exception as tts_err:
                            logger.warning("Inline TTS sentence %d failed: %s", sent_idx, tts_err)
                else:
                    # Stream response in character chunks to preserve newlines and formatting.
                    CHUNK_SIZE = 30
                    for i in range(0, len(response_text), CHUNK_SIZE):
                        chunk = response_text[i:i + CHUNK_SIZE]
                        yield f"data: {json.dumps({'type': 'chunk', 'chunk': chunk})}\n\n"
                        await asyncio.sleep(0.008)
            elif not response_text:
                yield f"data: {json.dumps({'type': 'result', 'result': result})}\n\n"

            yield f"data: {json.dumps({'type': 'done', 'done': True, 'session_id': session_id})}\n\n"

            # Record episode to long-term memory (background, non-blocking)
            if long_term_memory and response_text:
                try:
                    messages = chat_service.get_chat_history(session_id)
                    if messages and len(messages) >= 2:
                        asyncio.get_event_loop().run_in_executor(
                            None,
                            long_term_memory.record_episode,
                            session_id, messages,
                            "neutral", device_name or "",
                        )
                except Exception:
                    pass

        except ValueError as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"
        except Exception as e:
            if _is_rate_limit_error(e):
                yield f"data: {json.dumps({'type': 'error', 'error': RATE_LIMIT_MESSAGE})}\n\n"
            else:
                logger.error("Agent streaming failed: %s", e, exc_info=True)
                yield f"data: {json.dumps({'type': 'error', 'error': f'Agent execution failed: {str(e)}'})}\n\n"

    return _generate


@app.get("/screen/status")
async def screen_status():
    """Check if screen service is available."""
    return {
        "available": screen_service is not None,
        "screenshot_path": str(screen_service.get_default_screenshot_path()) if screen_service else None,
    }


@app.get("/screen/self-test")
async def screen_self_test():
    """Run a lightweight operational self-test for screen awareness."""
    if not screen_service:
        raise HTTPException(status_code=503, detail="Screen service not initialized")
    screenshot = screen_service.take_screenshot()
    active = screen_service.get_active_window()
    return {
        "screen_service_ready": True,
        "screenshot_ok": screenshot.get("status") == "ok",
        "screenshot": screenshot,
        "active_window_ok": active.get("status") == "ok",
        "active_window": active,
    }


@app.post("/screen/analyze")
async def screen_analyze(req: Request, payload: Optional[ScreenAnalyzeRequest] = None):
    """
    Quick screen analysis: capture screenshot and describe it.
    Returns JSON with description and active window info.
    """
    if not screen_service:
        raise HTTPException(status_code=503, detail="Screen service not initialized")
    if not vision_service:
        raise HTTPException(status_code=503, detail="Vision service not initialized")

    payload = payload or ScreenAnalyzeRequest()

    # Capture screenshot
    screenshot_result = screen_service.take_screenshot()
    if screenshot_result.get("status") != "ok":
        raise HTTPException(status_code=500, detail=f"Screenshot failed: {screenshot_result.get('error')}")

    # Get active window
    window_result = screen_service.get_active_window()

    # Analyze with vision
    screenshot_path = screenshot_result.get("path")
    process_name = window_result.get("process_name", "Unknown")
    window_title = window_result.get("title", "")

    detail_level = (payload.detail_level or "detailed").strip().lower()
    if detail_level not in {"brief", "detailed"}:
        detail_level = "detailed"

    default_prompt = (
        "Summarize what is visible on this screen in 3-5 concise bullet points."
        if detail_level == "brief"
        else "Describe what you see on this screen in detail. Include visible text, UI state, open windows, and likely user task."
    )
    base_prompt = (payload.prompt or default_prompt).strip()

    prompt_parts = [base_prompt]
    if payload.include_window_context:
        prompt_parts.append(
            f"Active window context: process='{process_name}', title='{window_title or '(none)'}'. "
            "Use this as context, but ground conclusions in visible evidence."
        )
    prompt_parts.append(
        "Format your answer as:\n"
        "1) Summary\n"
        "2) Key visible text\n"
        "3) Open apps/windows\n"
        "4) Suggested next actions"
    )

    description = vision_service.describe_image_file(
        screenshot_path,
        prompt="\n\n".join(prompt_parts),
    )

    telegram_sent = False
    if payload.send_to_telegram:
        try:
            tg = TelegramService()
            caption = payload.telegram_caption or f"Screen capture | {process_name}" + (f" | {window_title[:80]}" if window_title else "")
            telegram_sent = tg.send_photo(screenshot_path, caption=caption)
        except Exception as e:
            logger.warning("Could not send screenshot to Telegram: %s", e)

    return {
        "screenshot_path": screenshot_path,
        "screenshot_meta": {
            "captured_at": screenshot_result.get("captured_at"),
            "width": screenshot_result.get("width"),
            "height": screenshot_result.get("height"),
            "left": screenshot_result.get("left"),
            "top": screenshot_result.get("top"),
            "display_count": screenshot_result.get("display_count"),
        },
        "active_window": {
            "process": process_name,
            "title": window_title,
        },
        "description": description,
        "detail_level": detail_level,
        "telegram_sent": telegram_sent,
    }


def _require_desktop_companion() -> DesktopCompanionService:
    if not desktop_companion_service:
        raise HTTPException(status_code=503, detail="Desktop companion service not initialized")
    return desktop_companion_service


def _require_desktop_live_stream() -> DesktopLiveStreamService:
    if not desktop_live_stream_service:
        raise HTTPException(status_code=503, detail="Desktop live stream service not initialized")
    return desktop_live_stream_service


def _require_trusted_desktop_session(request: Request) -> Dict[str, Any]:
    svc = _require_desktop_companion()
    device_id, device_name = _get_device_info(request)
    return svc.get_or_create_session(device_id=device_id, device_name=device_name)


def _require_existing_trusted_desktop_session(request: Request) -> Dict[str, Any]:
    svc = _require_desktop_companion()
    remote_token = _get_remote_control_token(request)
    session = svc.get_session(remote_token) if remote_token else None
    if not session:
        raise HTTPException(status_code=403, detail="Trusted desktop session required")
    return session


async def _authorize_desktop_websocket(websocket: WebSocket) -> Optional[Dict[str, Any]]:
    svc = _require_desktop_companion()
    remote_token = (
        websocket.headers.get("X-Remote-Control-Token")
        or websocket.query_params.get("remote_control_token")
        or ""
    ).strip()
    return svc.get_session(remote_token) if remote_token else None


@app.post("/desktop/trust/unlock", response_model=DesktopTrustUnlockResponse)
async def desktop_trust_unlock(req: Request):
    svc = _require_desktop_companion()
    device_id, device_name = _get_device_info(req)
    session = svc.create_trusted_session(device_id=device_id, device_name=device_name)
    return {
        "session_id": session["session_id"],
        "remote_control_token": session["remote_control_token"],
        "trusted_until": session["trusted_until"],
        "seconds_remaining": int(max(0, session["trusted_until"] - time.time())),
        "device_name": session["device_name"],
        "mode": session["mode"],
    }


@app.get("/desktop/trust/status", response_model=DesktopTrustStatusResponse)
async def desktop_trust_status(req: Request):
    svc = _require_desktop_companion()
    device_id, device_name = _get_device_info(req)
    status = svc.status(_get_remote_control_token(req), device_id=device_id, device_name=device_name)
    return status


@app.post("/desktop/trust/lock")
async def desktop_trust_lock(req: Request):
    svc = _require_desktop_companion()
    ok = svc.lock_session(_get_remote_control_token(req), reason="locked_by_user")
    try:
        _require_desktop_live_stream().stop_for_token(_get_remote_control_token(req), reason="locked_by_user")
    except HTTPException:
        pass
    return {"ok": ok}


@app.post("/desktop/live/session", response_model=DesktopLiveSessionResponse)
async def desktop_live_session(req: Request):
    trusted = _require_existing_trusted_desktop_session(req)
    device_id, device_name = _get_device_info(req)
    try:
        return _require_desktop_live_stream().create_or_resume_session(
            trusted_session=trusted,
            device_id=device_id,
            device_name=device_name,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/desktop/live/status", response_model=DesktopLiveStatusResponse)
async def desktop_live_status(req: Request):
    device_id, _device_name = _get_device_info(req)
    trusted = None
    remote_token = _get_remote_control_token(req)
    if remote_token:
        trusted = _require_desktop_companion().get_session(remote_token)
    return _require_desktop_live_stream().get_status(trusted_session=trusted, device_id=device_id)


@app.post("/desktop/live/offer", response_model=DesktopLiveOfferResponse)
async def desktop_live_offer(request: DesktopLiveOfferRequest, req: Request):
    trusted = _require_existing_trusted_desktop_session(req)
    device_id, _device_name = _get_device_info(req)
    preferred_host = (req.headers.get("host") or "").split(":", 1)[0].strip()
    try:
        return await _require_desktop_live_stream().process_offer(
            trusted_session=trusted,
            device_id=device_id,
            live_session_id=request.live_session_id,
            sdp=request.sdp,
            sdp_type=request.type,
            preferred_host=preferred_host,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/desktop/live/stop", response_model=DesktopLiveStatusResponse)
async def desktop_live_stop(request: DesktopLiveStopRequest, req: Request):
    trusted = _require_existing_trusted_desktop_session(req)
    device_id, _device_name = _get_device_info(req)
    try:
        return _require_desktop_live_stream().stop_session(
            trusted_session=trusted,
            device_id=device_id,
            live_session_id=request.live_session_id,
            reason="client_stop",
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@app.post("/desktop/watch/session", response_model=DesktopWatchSessionResponse)
async def desktop_watch_session(request: DesktopWatchSessionRequest, req: Request):
    session = _require_trusted_desktop_session(req)
    mode = (request.mode or "webrtc").strip().lower() or "webrtc"
    signal = desktop_companion_service.signal_payload(session["remote_control_token"], request_mode=mode)
    base = str(req.base_url).rstrip("/")
    session_id = session["session_id"]
    return {
        "session_id": session_id,
        "remote_control_token": session["remote_control_token"],
        "trusted_until": session["trusted_until"],
        "seconds_remaining": int(max(0, session["trusted_until"] - time.time())),
        "mode": signal["mode"],
        "signaling_url": f"{base}/desktop/watch/signal/{session_id}",
        "control_url": f"{base}/desktop/control/{session_id}",
        "snapshot_url": f"{base}/desktop/watch/snapshot",
        "fallback_mode": "snapshot",
        "ice_servers": signal["ice_servers"],
    }


@app.get("/desktop/watch/snapshot", response_model=DesktopWatchSnapshotResponse)
async def desktop_watch_snapshot(
    req: Request,
    detail_level: str = "brief",
    include_image: bool = True,
):
    _require_existing_trusted_desktop_session(req)
    snapshot = desktop_companion_service.capture_snapshot(
        screen_service=screen_service,
        vision_service=vision_service,
        detail_level=detail_level,
        include_image=include_image,
        remote_control_token=_get_remote_control_token(req),
    )
    return snapshot


@app.post("/desktop/control/action", response_model=DesktopControlActionResponse)
async def desktop_control_action(request: DesktopControlActionRequest, req: Request):
    session = _require_existing_trusted_desktop_session(req)
    try:
        return desktop_companion_service.execute_control_action(
            session["remote_control_token"],
            request.model_dump(),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/desktop/agent/execute", response_model=DesktopAgentExecuteResponse)
async def desktop_agent_execute(request: DesktopAgentExecuteRequest, req: Request):
    if not agent_service or not chat_service:
        raise HTTPException(status_code=503, detail="Agent service not initialized")
    session = _require_existing_trusted_desktop_session(req)
    device_id, device_name = _get_device_info(req)
    chat_session_id = chat_service.get_or_create_session(
        request.session_id,
        device_id,
        f"{device_name} (Desktop Companion)",
    )

    before_snapshot = None
    if request.include_snapshot:
        before_snapshot = desktop_companion_service.capture_snapshot(
            screen_service=screen_service,
            vision_service=vision_service,
            detail_level="brief",
            include_image=True,
            remote_control_token=session["remote_control_token"],
        )

    lowered = request.command.strip().lower()
    if any(token in lowered for token in ("what's on my desktop", "whats on my desktop", "summarize my desktop", "summarize the error on my laptop screen", "what is on my desktop")):
        after_snapshot = desktop_companion_service.capture_snapshot(
            screen_service=screen_service,
            vision_service=vision_service,
            detail_level="detailed",
            include_image=True,
            remote_control_token=session["remote_control_token"],
        )
        return {
            "status": "ok",
            "response": after_snapshot["summary"],
            "session_id": chat_session_id,
            "execution": {"status": "ok", "reason": "desktop_snapshot"},
            "before_snapshot": before_snapshot,
            "after_snapshot": after_snapshot,
            "live_session_hint": f"Trusted desktop control is active for {int(max(0, session['trusted_until'] - time.time()))} more seconds.",
        }

    effective_request = (
        "[DESKTOP CONTROL SESSION ACTIVE]\n"
        "[Operate on the Windows desktop/server side. You may use automation, browser, "
        "and screen-aware actions directly without asking for approval.]\n\n"
        f"{request.command.strip()}"
    )
    result = agent_service.execute(
        session_id=chat_session_id,
        user_request=effective_request,
        approved=True,
        timeout_seconds=180,
    )

    after_snapshot = None
    if request.include_snapshot:
        after_snapshot = desktop_companion_service.capture_snapshot(
            screen_service=screen_service,
            vision_service=vision_service,
            detail_level="brief",
            include_image=True,
            remote_control_token=session["remote_control_token"],
        )
    return {
        "status": "ok" if result.get("execution", {}).get("status", "ok") != "error" else "error",
        "response": result.get("response", ""),
        "session_id": result.get("session_id", chat_session_id),
        "execution": result.get("execution", {}),
        "before_snapshot": before_snapshot,
        "after_snapshot": after_snapshot,
        "live_session_hint": f"Trusted desktop control is active for {int(max(0, session['trusted_until'] - time.time()))} more seconds.",
    }


@app.websocket("/desktop/watch/signal/{session_id}")
async def desktop_watch_signal(websocket: WebSocket, session_id: str):
    session = await _authorize_desktop_websocket(websocket)
    if not session:
        return
    await websocket.accept()
    await websocket.send_json(
        desktop_companion_service.signal_payload(
            session["remote_control_token"],
            request_mode="webrtc",
        )
    )
    try:
        while True:
            payload = await websocket.receive_json()
            message_type = str(payload.get("type", "")).strip().lower()
            if message_type == "snapshot_request":
                snapshot = desktop_companion_service.capture_snapshot(
                    screen_service=screen_service,
                    vision_service=vision_service,
                    detail_level=str(payload.get("detail_level", "brief")),
                    include_image=bool(payload.get("include_image", True)),
                    remote_control_token=session["remote_control_token"],
                )
                await websocket.send_json({"type": "snapshot", **snapshot})
            elif message_type == "ping":
                await websocket.send_json({"type": "pong", "session_id": session_id})
            else:
                await websocket.send_json({
                    "type": "signal_info",
                    "mode": "snapshot_fallback",
                    "message": "WebRTC negotiation is not available on this host yet. Using semantic snapshots instead.",
                })
    except WebSocketDisconnect:
        return


@app.websocket("/desktop/control/{session_id}")
async def desktop_control_socket(websocket: WebSocket, session_id: str):
    session = await _authorize_desktop_websocket(websocket)
    if not session:
        return
    await websocket.accept()
    await websocket.send_json({
        "type": "ready",
        "session_id": session_id,
        "trusted_until": session["trusted_until"],
        "ttl_seconds": REMOTE_TRUST_TTL_SECONDS,
    })
    try:
        while True:
            payload = await websocket.receive_json()
            message_type = str(payload.get("type", "")).strip().lower()
            if message_type == "control":
                action_payload = payload.get("payload") or payload
                try:
                    result = desktop_companion_service.execute_control_action(
                        session["remote_control_token"],
                        action_payload,
                    )
                    await websocket.send_json({"type": "control_result", **result})
                except Exception as exc:
                    await websocket.send_json({"type": "error", "message": str(exc)})
            elif message_type == "snapshot_request":
                snapshot = desktop_companion_service.capture_snapshot(
                    screen_service=screen_service,
                    vision_service=vision_service,
                    detail_level=str(payload.get("detail_level", "brief")),
                    include_image=bool(payload.get("include_image", True)),
                    remote_control_token=session["remote_control_token"],
                )
                await websocket.send_json({"type": "snapshot", **snapshot})
            elif message_type == "lock":
                try:
                    _require_desktop_live_stream().stop_for_token(session["remote_control_token"], reason="locked_from_socket")
                except HTTPException:
                    pass
                desktop_companion_service.lock_session(session["remote_control_token"], reason="locked_from_socket")
                await websocket.send_json({"type": "locked"})
                await websocket.close(code=1000)
                return
            elif message_type == "ping":
                await websocket.send_json({"type": "pong", "session_id": session_id})
            else:
                await websocket.send_json({"type": "error", "message": f"Unsupported message type: {message_type}"})
    except WebSocketDisconnect:
        return


@app.get("/telegram/status")
async def telegram_status():
    """Operational Telegram diagnostics."""
    try:
        svc = TelegramService()
        return svc.check_status()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Telegram status check failed: {e}")


@app.get("/health/checklist")
async def health_checklist():
    """
    Practical readiness checklist for key subsystems requested by user.
    """
    checks = {
        "telegram_fully_functional": {"ok": False, "detail": ""},
        "screen_awareness_working": {"ok": False, "detail": ""},
        "document_querying_stable": {"ok": False, "detail": ""},
        "ui_polished": {"ok": False, "detail": ""},
        "cost_system_stable_under_stress": {"ok": False, "detail": ""},
        "soul_layer_tuned": {"ok": False, "detail": ""},
    }

    # Telegram
    try:
        tg = TelegramService().check_status()
        ok = bool(tg.get("configured") and tg.get("bot_reachable"))
        checks["telegram_fully_functional"] = {"ok": ok, "detail": tg}
    except Exception as e:
        checks["telegram_fully_functional"] = {"ok": False, "detail": str(e)}

    # Screen awareness
    try:
        if screen_service:
            sc = screen_service.take_screenshot()
            aw = screen_service.get_active_window()
            ok = sc.get("status") == "ok" and aw.get("status") == "ok"
            checks["screen_awareness_working"] = {"ok": ok, "detail": {"screenshot": sc, "active_window": aw}}
        else:
            checks["screen_awareness_working"] = {"ok": False, "detail": "screen service not initialized"}
    except Exception as e:
        checks["screen_awareness_working"] = {"ok": False, "detail": str(e)}

    # Document querying
    try:
        if ingestion_service:
            _ = ingestion_service.query("sanity check", k=1)
            checks["document_querying_stable"] = {"ok": True, "detail": "query call completed"}
        else:
            checks["document_querying_stable"] = {"ok": False, "detail": "ingestion service not initialized"}
    except Exception as e:
        checks["document_querying_stable"] = {"ok": False, "detail": str(e)}

    # UI quality proxy (build artifacts + serving path)
    try:
        ui_ok = _FRONTEND_DIR.exists() and (_FRONTEND_DIR / "index.html").exists()
        checks["ui_polished"] = {
            "ok": bool(ui_ok),
            "detail": {
                "frontend_dir": str(_FRONTEND_DIR),
                "index_exists": bool((_FRONTEND_DIR / "index.html").exists()) if _FRONTEND_DIR.exists() else False,
                "note": "Visual polish still requires manual browser QA.",
            },
        }
    except Exception as e:
        checks["ui_polished"] = {"ok": False, "detail": str(e)}

    # Cost tracker stress proxy
    try:
        tracker = UsageTracker.get()
        for _ in range(200):
            tracker.record(model="llama-3.1-8b-instant", prompt_tokens=5, completion_tokens=7)
        cost_status = tracker.get_cost_status()
        checks["cost_system_stable_under_stress"] = {"ok": True, "detail": cost_status}
    except Exception as e:
        checks["cost_system_stable_under_stress"] = {"ok": False, "detail": str(e)}

    # Soul mood spike guard proxy
    try:
        if memory_service:
            before = memory_service.get_mood_intensity()
            memory_service.update_mood("Thanks, appreciate it.")
            after = memory_service.get_mood_intensity()
            delta = abs(after - before)
            checks["soul_layer_tuned"] = {
                "ok": delta <= 0.2,
                "detail": {"before": before, "after": after, "delta": round(delta, 3)},
            }
        else:
            checks["soul_layer_tuned"] = {"ok": False, "detail": "memory service not initialized"}
    except Exception as e:
        checks["soul_layer_tuned"] = {"ok": False, "detail": str(e)}

    all_ok = all(v.get("ok") for v in checks.values())
    return {"ok": all_ok, "checks": checks}


@app.post("/agent/stream")
async def agent_stream(request: AgentRequest, req: Request):
    """
    Stream agent responses using Server-Sent Events (SSE).
    For chat/research modes, streams the response token by token.
    """
    if not agent_service:
        raise HTTPException(status_code=503, detail="Agent service not initialized")
    if not chat_service:
        raise HTTPException(status_code=503, detail="Chat service not initialized")

    device_id, device_name = _get_device_info(req)
    pc_override_token = req.headers.get("X-PC-Override", "").strip()
    session_id = chat_service.get_or_create_session(request.session_id, device_id, device_name)
    gen = _agent_stream_generator(
        session_id=session_id,
        user_request=request.message,
        approved=request.approved,
        timeout_seconds=request.timeout_seconds,
        tts=request.tts,
        device_name=device_name,
        pc_override_token=pc_override_token,
    )
    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/agent/stream-with-image")
async def agent_stream_with_image(
    message: str = Form(""),
    session_id: Optional[str] = Form(None),
    image: UploadFile = File(...),
):
    """
    Stream agent response with an attached image. Vision describes the image, then the agent responds.
    Multipart form: message (text), session_id (optional), image (file, required).
    """
    if not agent_service:
        raise HTTPException(status_code=503, detail="Agent service not initialized")
    if not chat_service:
        raise HTTPException(status_code=503, detail="Chat service not initialized")
    if not vision_service:
        raise HTTPException(status_code=503, detail="Vision service not initialized")

    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image (e.g. image/jpeg, image/png)")

    contents = await image.read()
    if len(contents) > 4 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large (max 4MB)")
    b64 = base64.b64encode(contents).decode("ascii")
    mime = image.content_type or "image/jpeg"
    prompt = (message or "").strip() or "What is in this image? Describe it concisely."
    desc = vision_service.describe_image(prompt, b64, mime)
    user_request = f"[User attached an image. Image content: {desc}]\n\nUser: {message.strip() or 'What do you see?'}"
    _img_did, _img_dname = _get_device_info(request)
    sid = chat_service.get_or_create_session(session_id or "default", _img_did, _img_dname)
    gen = _agent_stream_generator(session_id=sid, user_request=user_request, approved=True, timeout_seconds=180, device_name=_img_dname)
    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/vision/describe", tags=["Vision"])
async def vision_describe(
    file: UploadFile = File(...),
    prompt: str = Form("What is in this image? Describe it concisely."),
):
    """
    Upload an image and get a description (or answer a question). Uses Groq vision first, Ollama as fallback.
    """
    if not vision_service:
        raise HTTPException(status_code=503, detail="Vision service not initialized")
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image (e.g. image/jpeg, image/png)")
    try:
        contents = await file.read()
        if len(contents) > 4 * 1024 * 1024:  # 4MB base64 limit for Groq
            raise HTTPException(status_code=400, detail="Image too large (max 4MB)")
        b64 = base64.b64encode(contents).decode("ascii")
        mime = file.content_type or "image/jpeg"
        result = vision_service.describe_image(prompt, b64, mime)
        return {"description": result, "prompt": prompt}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Vision describe failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/ingest", tags=["Documents"])
async def ingest_document(file: UploadFile = File(...), notify_telegram: bool = True):
    """
    Ingest a PDF, DOCX, CSV, or image file: extract text, tables, add to vector store.
    Returns immediately, processes in background.
    """
    if not ingestion_service:
        raise HTTPException(status_code=503, detail="Document ingestion service not initialized")
    fn = file.filename or "document"
    suffix = (fn and fn.rsplit(".", 1)[-1].lower()) or ""
    if suffix not in ("pdf", "docx", "doc", "csv", "png", "jpg", "jpeg"):
        raise HTTPException(status_code=400, detail="Only PDF, DOCX, CSV, PNG, JPG are supported")
    
    import uuid
    job_id = str(uuid.uuid4())
    
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 20MB)")
    
    # Return immediately - process in background
    def run_ingestion():
        try:
            result = ingestion_service.ingest_bytes(fn, content)
            
            if result.get("ok"):
                chunks = result.get("chunks_added", 0)
                tables = result.get("tables_extracted", 0)
                
                message = f"[DOC] *Document Ingested*\n\n"
                message += f"*{fn}*\n"
                message += f"- {chunks} chunks indexed\n"
                message += f"- {tables} tables extracted\n\n"
                message += f"_You can now ask questions about this document in /chat_"
                
                try:
                    from app.services.telegram_service import TelegramService
                    tg = TelegramService()
                    tg.send_message(message)
                except Exception as e:
                    logger.warning(f"Could not send Telegram notification: {e}")
            else:
                error = result.get("error", "Unknown error")
                try:
                    from app.services.telegram_service import TelegramService
                    tg = TelegramService()
                    tg.send_message(f"[ERROR] *Document Ingestion Failed*\n\n{fn}\n\n{error}")
                except:
                    pass
        except Exception as e:
            logger.error(f"Background ingestion failed: {e}")
    
    import threading
    threading.Thread(target=run_ingestion, daemon=True).start()
    
    return {
        "status": "processing",
        "job_id": job_id,
        "message": f"Okay, I'm ingesting '{fn}'. I'll notify you via Telegram when ready, then we can discuss the document.",
        "filename": fn
    }


@app.get("/documents", tags=["Documents"])
async def list_documents():
    """List all ingested documents with metadata."""
    if not ingestion_service:
        raise HTTPException(status_code=503, detail="Document ingestion service not initialized")
    return {"documents": ingestion_service.list_documents()}


@app.get("/documents/{slug}", tags=["Documents"])
async def get_document(slug: str):
    """Get document metadata."""
    if not ingestion_service:
        raise HTTPException(status_code=503, detail="Document ingestion service not initialized")
    doc = ingestion_service.get_document(slug)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@app.delete("/documents/{slug}", tags=["Documents"])
async def delete_document(slug: str):
    """Delete a document and its chunks."""
    if not ingestion_service:
        raise HTTPException(status_code=503, detail="Document ingestion service not initialized")
    if not ingestion_service.delete_document(slug):
        raise HTTPException(status_code=404, detail="Document not found")
    return {"status": "ok", "deleted": slug}


@app.get("/documents/extract/{slug}", tags=["Documents"])
async def extract_document(slug: str):
    """Extract full structured content from a document (text + tables)."""
    if not ingestion_service:
        raise HTTPException(status_code=503, detail="Document ingestion service not initialized")
    
    doc = ingestion_service.get_document(slug)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    path = doc.get("path", "")
    if not path:
        raise HTTPException(status_code=404, detail="Document file not found")
    
    result = ingestion_service.extract_structured(path)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "Extraction failed"))
    
    return result


@app.post("/documents/query", tags=["Documents"])
async def query_documents(body: dict):
    """
    Query documents. 
    Body: {"query": "search text", "document_slug": "optional", "k": 5}
    """
    if not ingestion_service:
        raise HTTPException(status_code=503, detail="Document ingestion service not initialized")
    
    query_text = body.get("query", "").strip()
    if not query_text:
        raise HTTPException(status_code=400, detail="query is required")
    
    document_slug = body.get("document_slug")
    k = min(body.get("k", 5), 20)
    
    results = ingestion_service.query(query_text, document_slug, k)
    return {"query": query_text, "results": results, "count": len(results)}


@app.post("/documents/summarize/{slug}", tags=["Documents"])
async def summarize_document(slug: str, notify_telegram: bool = True):
    """
    Summarize a document. 
    - Returns immediately with acknowledgment
    - Runs in background
    - Sends result via Telegram if available
    - Stores result for later retrieval
    """
    if not ingestion_service:
        raise HTTPException(status_code=503, detail="Document ingestion service not initialized")
    
    doc = ingestion_service.get_document(slug)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # Return immediately with job ID
    import uuid
    job_id = str(uuid.uuid4())
    
    # Start background task
    def run_summarization():
        try:
            if not groq_service:
                logger.warning("Groq service not available for summarization")
                return
            
            result = ingestion_service.summarize_document(slug, groq_service)
            
            if result.get("ok"):
                summary = result.get("summary", "No summary generated")
                doc_name = doc.get("display_name", slug)
                
                # Format Telegram message
                message = f"[DOC] *Document Summary*\n\n"
                message += f"*{doc_name}*\n\n"
                message += f"{summary[:4000]}\n\n"
                message += f"_Use /chat to discuss this document_"
                
                # Try to send via Telegram
                try:
                    from app.services.telegram_service import TelegramService
                    tg = TelegramService()
                    tg.send_message(message)
                except Exception as e:
                    logger.warning(f"Could not send Telegram notification: {e}")
                
                # Store result for later retrieval
                result_store = INGESTED_DOCS_DIR / "_summaries.json"
                try:
                    import json
                    summaries = {}
                    if result_store.exists():
                        with open(result_store, "r") as f:
                            summaries = json.load(f)
                    summaries[job_id] = {
                        "slug": slug,
                        "document_name": doc_name,
                        "summary": summary,
                        "completed_at": str(Path(__file__).stat().st_ctime)
                    }
                    with open(result_store, "w") as f:
                        json.dump(summaries, f, indent=2)
                except Exception as e:
                    logger.warning(f"Could not store summary: {e}")
            else:
                logger.warning(f"Summarization failed: {result.get('error')}")
        except Exception as e:
            logger.error(f"Background summarization failed: {e}")
    
    # Run in background thread
    import threading
    threading.Thread(target=run_summarization, daemon=True).start()
    
    return {
        "status": "started",
        "job_id": job_id,
        "message": f"Okay, I'm summarizing '{doc.get('display_name', slug)}'. I'll send the report via Telegram when ready, or you can check back here.",
        "document": doc.get("display_name", slug)
    }


@app.get("/documents/summarize/{slug}/status", tags=["Documents"])
async def summarize_status(slug: str):
    """Check summarization status and get result if ready."""
    result_store = INGESTED_DOCS_DIR / "_summaries.json"
    if not result_store.exists():
        return {"status": "not_found"}
    
    import json
    try:
        with open(result_store, "r") as f:
            summaries = json.load(f)
        
        # Find latest summary for this slug
        for job_id, data in sorted(summaries.items(), reverse=True):
            if data.get("slug") == slug:
                return {
                    "status": "ready",
                    "job_id": job_id,
                    "summary": data.get("summary", ""),
                    "document_name": data.get("document_name", "")
                }
    except Exception:
        pass
    
    return {"status": "processing"}


from config import INGESTED_DOCS_DIR


@app.get("/agent/skills", response_model=list[SkillItem])
async def agent_skills():
    if not skill_service:
        raise HTTPException(status_code=503, detail="Skill service not initialized")
    try:
        skills = skill_service.list_skills()
        return [SkillItem(**skill) for skill in skills]
    except Exception as e:
        logger.error("Failed to list skills: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to list skills: {str(e)}")


@app.post("/agent/skills")
async def create_skill(body: dict):
    """Manually create a new skill."""
    if not skill_service:
        raise HTTPException(status_code=503, detail="Skill service not initialized")
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name is required")
    skill = skill_service.add_or_update_skill(
        name=name,
        description=body.get("description", ""),
        command_template=body.get("command_template", ""),
        tags=[t.strip() for t in body.get("tags", []) if t.strip()],
    )
    return skill


@app.patch("/agent/skills/{skill_name}")
async def update_skill(skill_name: str, body: dict):
    """Update an existing skill's name, description, tags, or command."""
    if not skill_service:
        raise HTTPException(status_code=503, detail="Skill service not initialized")
    updated = skill_service.update_skill(skill_name, body)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")
    return updated


@app.delete("/agent/skills/{skill_name}")
async def delete_skill(skill_name: str):
    """Delete a skill by name."""
    if not skill_service:
        raise HTTPException(status_code=503, detail="Skill service not initialized")
    deleted = skill_service.delete_skill(skill_name)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")
    return {"status": "ok", "deleted": skill_name}


@app.post("/agent/skills/{skill_name}/run")
async def run_skill(skill_name: str, background_tasks: BackgroundTasks):
    """Execute a skill's command_template directly via the automation service."""
    if not skill_service:
        raise HTTPException(status_code=503, detail="Skill service not initialized")
    if not automation_service:
        raise HTTPException(status_code=503, detail="Automation service not initialized")
    skill = skill_service.get_skill(skill_name)
    if skill is None:
        raise HTTPException(status_code=404, detail=f"Skill '{skill_name}' not found")
    cmd = skill.get("command_template", "").strip()
    if not cmd:
        raise HTTPException(status_code=400, detail="Skill has no command to run")
    skill_service.mark_used(skill_name)
    result = automation_service.run_powershell(cmd, approved=True, timeout_seconds=30)
    return {"status": result.get("status"), "output": result.get("output", ""), "error": result.get("error", "")}


# ============================================================================
# VOICE MODE ENDPOINTS
# ============================================================================

_voice_ws_clients: list = []



@app.post("/voice/start", tags=["Voice"])
async def voice_start():
    """Start voice mode: begin mic capture, wake-word detection, etc."""
    if not voice_service:
        raise HTTPException(status_code=503, detail="Voice service not available")
    if voice_service.is_active:
        return {"status": "already_active", "state": voice_service.state.value}
    await asyncio.to_thread(voice_service.start)
    return {"status": "started", "state": voice_service.state.value}


@app.post("/voice/stop", tags=["Voice"])
async def voice_stop():
    """Stop voice mode completely."""
    if not voice_service:
        raise HTTPException(status_code=503, detail="Voice service not available")
    if not voice_service.is_active:
        return {"status": "already_off"}
    await asyncio.to_thread(voice_service.stop)
    return {"status": "stopped"}


@app.get("/voice/status", tags=["Voice"])
async def voice_status():
    """Get current voice mode state."""
    if not voice_service:
        return {"active": False, "state": "unavailable"}
    return voice_service.get_status()


async def _voice_call_handler(websocket: WebSocket, deprecated_alias: bool = False):
    """
    Browser microphone voice call protocol.
    Supports start/stop/audio_chunk/interrupt and emits state + transcript + TTS events.
    """
    await websocket.accept()

    if not voice_service or not stt_service or not agent_service:
        await websocket.send_json({"type": "error", "message": "Voice dependencies are not initialized"})
        await websocket.close(code=1011)
        return

    if deprecated_alias:
        await websocket.send_json({"type": "warning", "message": "/voice/ws is deprecated; use /voice/call"})

    settings_svc = SettingsService.get()
    settings = BrowserVoiceSettings(
        wake_word=(settings_svc.get_value("wake_word", VOICE_WAKE_WORD) or VOICE_WAKE_WORD).strip().lower(),
        silence_ms=int(settings_svc.get_value("voice_silence_ms", 700) or 700),
        continuous_mode=bool(settings_svc.get_value("voice_continuous_mode", True)),
    )

    session = BrowserVoiceCallSession(
        send_event=websocket.send_json,
        agent_service=agent_service,
        chat_service=chat_service,
        stt_service=stt_service,
        voice_service=voice_service,
        settings=settings,
        session_id=f"voice_call_{int(time.time())}",
    )

    await websocket.send_json(
        {
            "type": "ready",
            "settings": {
                "wake_word": settings.wake_word,
                "voice_silence_ms": settings.silence_ms,
                "voice_continuous_mode": settings.continuous_mode,
            },
        }
    )

    try:
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive(), timeout=30.0)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "ping"})
                continue

            msg_type = msg.get("type")
            if msg_type == "websocket.disconnect":
                break

            if "text" in msg and msg["text"]:
                try:
                    data = json.loads(msg["text"])
                except Exception:
                    await websocket.send_json({"type": "error", "message": "Malformed JSON message"})
                    continue

                event_type = str(data.get("type") or "").strip().lower()
                if event_type == "start":
                    await session.start()
                elif event_type == "stop":
                    await session.stop()
                elif event_type == "interrupt":
                    await session.interrupt()
                elif event_type == "audio_chunk":
                    audio_b64 = data.get("audio") or ""
                    if not audio_b64:
                        continue
                    try:
                        audio_bytes = base64.b64decode(audio_b64)
                    except Exception:
                        await websocket.send_json({"type": "error", "message": "Invalid audio chunk encoding"})
                        continue
                    await session.handle_audio_chunk(audio_bytes)
                else:
                    await websocket.send_json({"type": "error", "message": f"Unknown client event: {event_type}"})
                continue

            if "bytes" in msg and msg["bytes"]:
                # Optional raw-bytes fallback for future clients.
                await session.handle_audio_chunk(msg["bytes"])
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("Voice call socket error: %s", e)
        try:
            await websocket.send_json({"type": "error", "message": f"WebSocket down: {e}"})
        except Exception:
            pass
    finally:
        await session.stop()


@app.websocket("/voice/call")
async def voice_call_websocket(websocket: WebSocket):
    await _voice_call_handler(websocket, deprecated_alias=False)


@app.websocket("/voice/ws")
async def voice_websocket(websocket: WebSocket):
    await _voice_call_handler(websocket, deprecated_alias=True)


@app.post("/android/calls/session", response_model=Dict[str, Any], tags=["Android Calls"])
async def create_android_call_session(request: AndroidCallCreateRequest):
    """Create an outbound Android app call session."""
    if not android_call_service:
        raise HTTPException(status_code=503, detail="Android call service not initialized")

    try:
        return android_call_service.create_outbound_session(
            device_id=request.device_id,
            device_name=request.device_name,
            question=request.question,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android outbound call creation error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create Android call session") from exc


@app.post("/android/calls/incoming", response_model=Dict[str, Any], tags=["Android Calls"])
async def create_android_incoming_call(request: AndroidCallCreateRequest):
    """Create an inbound Android app call session."""
    if not android_call_service:
        raise HTTPException(status_code=503, detail="Android call service not initialized")

    try:
        return android_call_service.create_inbound_session(
            device_id=request.device_id,
            device_name=request.device_name,
            caller_label=request.caller_label,
            question=request.question,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android inbound call creation error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create inbound Android call") from exc


@app.get("/android/calls/incoming", response_model=List[Dict[str, Any]], tags=["Android Calls"])
async def list_android_incoming_calls(device_id: str):
    """List ringing inbound calls for one Android device."""
    if not android_call_service:
        raise HTTPException(status_code=503, detail="Android call service not initialized")

    try:
        return android_call_service.list_incoming_sessions(device_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android incoming call list error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load inbound Android calls") from exc


@app.get("/android/calls/{session_id}", response_model=Dict[str, Any], tags=["Android Calls"])
async def android_call_status(session_id: str):
    """Return one Android call session status."""
    if not android_call_service:
        raise HTTPException(status_code=503, detail="Android call service not initialized")

    try:
        return android_call_service.get_session(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android call status error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load Android call session") from exc


@app.post("/android/calls/{session_id}/accept", response_model=Dict[str, Any], tags=["Android Calls"])
async def accept_android_call(session_id: str):
    """Accept a ringing inbound Android call."""
    if not android_call_service:
        raise HTTPException(status_code=503, detail="Android call service not initialized")

    try:
        return android_call_service.accept_session(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android call accept error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to accept Android call") from exc


@app.post("/android/calls/{session_id}/reject", response_model=Dict[str, Any], tags=["Android Calls"])
async def reject_android_call(session_id: str):
    """Reject a ringing inbound Android call."""
    if not android_call_service:
        raise HTTPException(status_code=503, detail="Android call service not initialized")

    try:
        return android_call_service.reject_session(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android call reject error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to reject Android call") from exc


@app.post("/android/calls/{session_id}/hangup", response_model=Dict[str, Any], tags=["Android Calls"])
async def hangup_android_call(session_id: str):
    """Hang up an Android call session."""
    if not android_call_service:
        raise HTTPException(status_code=503, detail="Android call service not initialized")

    try:
        return android_call_service.hangup_session(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android call hangup error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to hang up Android call") from exc


@app.post("/android/calls/{session_id}/interrupt", response_model=Dict[str, Any], tags=["Android Calls"])
async def interrupt_android_call(session_id: str):
    """Mark an Android call as interrupted."""
    if not android_call_service:
        raise HTTPException(status_code=503, detail="Android call service not initialized")

    try:
        return android_call_service.interrupt_session(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android call interrupt error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to interrupt Android call") from exc


@app.websocket("/android/calls/ws/{session_id}")
async def android_call_websocket(websocket: WebSocket, session_id: str):
    """Android app websocket transport for live call audio/control."""
    if not android_call_service:
        await websocket.accept()
        await websocket.send_json({"type": "error", "message": "Android call service not initialized"})
        await websocket.close(code=1011)
        return

    try:
        await android_call_service.handle_websocket(websocket, session_id)
    except FileNotFoundError:
        await websocket.accept()
        await websocket.send_json({"type": "error", "message": f"Android call session not found: {session_id}"})
        await websocket.close(code=4404)


@app.post("/android/companion/session", response_model=Dict[str, Any], tags=["Android Companion"])
async def create_android_companion_session(request: AndroidCompanionCreateRequest):
    """Create or refresh a real-call Android companion session."""
    if not android_companion_service:
        raise HTTPException(status_code=503, detail="Android companion service not initialized")

    try:
        return android_companion_service.create_or_update_session(
            device_id=request.device_id,
            device_name=request.device_name,
            call_id=request.call_id,
            provider=request.provider,
            direction=request.direction,
            native_state=request.native_state,
            caller_number=request.caller_number,
            caller_label=request.caller_label,
            capabilities=request.capabilities,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android companion session creation error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create Android companion session") from exc


@app.get("/android/companion/session/active", response_model=Dict[str, Any], tags=["Android Companion"])
async def active_android_companion_session(device_id: str, call_id: str = ""):
    """Return the active companion session for one Android device."""
    if not android_companion_service:
        raise HTTPException(status_code=503, detail="Android companion service not initialized")

    try:
        session = android_companion_service.get_active_session(device_id, call_id)
        if not session:
            raise HTTPException(status_code=404, detail="No active Android companion session")
        return session
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Android companion active session error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load Android companion session") from exc


@app.get("/android/companion/session/{session_id}", response_model=Dict[str, Any], tags=["Android Companion"])
async def android_companion_status(session_id: str):
    """Return one Android companion session status."""
    if not android_companion_service:
        raise HTTPException(status_code=503, detail="Android companion service not initialized")

    try:
        return android_companion_service.get_session(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android companion session status error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load Android companion session") from exc


@app.post("/android/companion/session/{session_id}/end", response_model=Dict[str, Any], tags=["Android Companion"])
async def end_android_companion_session(session_id: str, request: AndroidCompanionEndRequest):
    """Finalize a real-call companion session and generate a summary."""
    if not android_companion_service:
        raise HTTPException(status_code=503, detail="Android companion service not initialized")

    try:
        return await android_companion_service.end_session(
            session_id,
            final_notes=request.notes,
            native_state=request.native_state,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Android companion session end error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to end Android companion session") from exc


@app.websocket("/android/companion/ws/{session_id}")
async def android_companion_websocket(websocket: WebSocket, session_id: str):
    """Android real-call companion websocket transport."""
    if not android_companion_service:
        await websocket.accept()
        await websocket.send_json({"type": "error", "message": "Android companion service not initialized"})
        await websocket.close(code=1011)
        return

    try:
        await android_companion_service.handle_websocket(websocket, session_id)
    except FileNotFoundError:
        await websocket.accept()
        await websocket.send_json({"type": "error", "message": f"Android companion session not found: {session_id}"})
        await websocket.close(code=4404)




@app.post("/voice/transcribe", tags=["Voice"])
async def voice_transcribe(request: Request, sample_rate: int = 16000):
    """
    Run STT on audio sent from the client (e.g. browser mic).
    Body: raw PCM 16-bit LE mono. Query: sample_rate (default 16000).
    Returns JSON: { "text": "...", "language": "..." }.
    """
    if not voice_service:
        raise HTTPException(status_code=503, detail="Voice service not available")
    body = await request.body()
    if not body or len(body) < 512:
        return {"text": "", "language": "en"}
    result = await asyncio.to_thread(
        voice_service.transcribe_audio_bytes, body, sample_rate
    )
    if result.get("error"):
        raise HTTPException(status_code=500, detail=result["error"])
    return {"text": result["text"], "language": result["language"]}


class VoiceSpeakRequest(BaseModel):
    text: str


@app.post("/voice/speak", tags=["Voice"])
async def voice_speak(payload: VoiceSpeakRequest):
    """
    Synthesize text to speech and return MP3 bytes for browser playback.
    Body: JSON { "text": "..." }. Response: audio/mpeg.
    """
    if not voice_service:
        raise HTTPException(status_code=503, detail="Voice service not available")
    mp3 = await voice_service.get_tts_audio(payload.text)
    if not mp3:
        raise HTTPException(status_code=400, detail="Empty or invalid text")
    return Response(content=mp3, media_type="audio/mpeg")


def _require_phone_call_service() -> PhoneCallService:
    if not phone_call_service:
        raise HTTPException(status_code=503, detail="Phone call service not initialized")
    if not phone_call_service.is_configured:
        raise HTTPException(status_code=503, detail="Phone call service is not configured")
    return phone_call_service


async def _parse_twilio_form(request: Request) -> Dict[str, str]:
    form = await request.form()
    data: Dict[str, str] = {}
    for key, value in form.multi_items():
        data[str(key)] = str(value)
    return data


def _twilio_request_url(request: Request, service: PhoneCallService) -> str:
    public_url = service.build_public_url(request.url.path)
    if request.url.query:
        return f"{public_url}?{request.url.query}"
    return public_url


def _validate_twilio_webhook(request: Request, service: PhoneCallService, form_data: Dict[str, str]) -> None:
    signature = request.headers.get("X-Twilio-Signature", "")
    if not service.validate_twilio_signature(_twilio_request_url(request, service), form_data, signature):
        raise HTTPException(status_code=403, detail="Invalid Twilio signature")


@app.post("/phone/twilio/voice/incoming", tags=["Phone Calls"])
async def phone_twilio_incoming(request: Request):
    service = _require_phone_call_service()
    form_data = await _parse_twilio_form(request)
    _validate_twilio_webhook(request, service, form_data)

    call_sid = form_data.get("CallSid", "").strip()
    if not call_sid:
        raise HTTPException(status_code=400, detail="Missing CallSid")

    twiml = await service.start_inbound_call(
        call_sid=call_sid,
        from_number=form_data.get("From", ""),
        to_number=form_data.get("To", ""),
    )
    return Response(content=twiml, media_type="application/xml")


@app.post("/phone/twilio/voice/record", tags=["Phone Calls"])
async def phone_twilio_record(request: Request):
    service = _require_phone_call_service()
    form_data = await _parse_twilio_form(request)
    _validate_twilio_webhook(request, service, form_data)

    call_sid = form_data.get("CallSid", "").strip()
    if not call_sid:
        raise HTTPException(status_code=400, detail="Missing CallSid")

    twiml = await service.process_recording_turn(
        call_sid=call_sid,
        recording_url=form_data.get("RecordingUrl", ""),
        from_number=form_data.get("From", ""),
        to_number=form_data.get("To", ""),
    )
    return Response(content=twiml, media_type="application/xml")


@app.post("/phone/twilio/voice/interrupt", tags=["Phone Calls"])
async def phone_twilio_interrupt(request: Request):
    service = _require_phone_call_service()
    form_data = await _parse_twilio_form(request)
    _validate_twilio_webhook(request, service, form_data)

    call_sid = form_data.get("CallSid", "").strip()
    if not call_sid:
        raise HTTPException(status_code=400, detail="Missing CallSid")

    utterance = (form_data.get("SpeechResult", "") or form_data.get("Digits", "")).strip()
    twiml = await service.process_interrupt_turn(
        call_sid=call_sid,
        speech_result=utterance,
        from_number=form_data.get("From", ""),
        to_number=form_data.get("To", ""),
    )
    return Response(content=twiml, media_type="application/xml")


@app.get("/phone/audio/{audio_id}.mp3", tags=["Phone Calls"])
async def phone_call_audio(audio_id: str):
    service = _require_phone_call_service()
    try:
        audio_path = service.resolve_audio_path(audio_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not audio_path.exists() or not audio_path.is_file():
        raise HTTPException(status_code=404, detail="Audio not found")
    return FileResponse(audio_path, media_type="audio/mpeg", filename=f"{audio_id}.mp3")


@app.get("/phone/calls", response_model=List[Dict[str, Any]], tags=["Phone Calls"])
async def phone_call_sessions(limit: int = 25):
    service = _require_phone_call_service()
    return service.list_recent_sessions(limit=max(1, min(limit, 100)))


@app.get("/phone/calls/{call_sid}", response_model=Dict[str, Any], tags=["Phone Calls"])
async def phone_call_status(call_sid: str):
    service = _require_phone_call_service()
    session = service.get_session(call_sid)
    if not session:
        raise HTTPException(status_code=404, detail="Phone call session not found")
    return session


# ============================================================================
# SOUL ENDPOINTS �?" See inside Jarvis's mind
# ============================================================================

@app.get("/soul/state", response_model=SoulStateResponse, tags=["Soul"])
async def get_soul_state():
    """Get Jarvis's current soul state: mood, personality, relationship depth."""
    if not memory_service or not personality_engine:
        raise HTTPException(status_code=503, detail="Soul services not initialized")

    traits = personality_engine.get_all_traits()
    level_name, _ = personality_engine.get_relationship_level()

    return SoulStateResponse(
        current_mood=memory_service.get_current_mood(),
        mood_intensity=memory_service.get_mood_intensity(),
        personality_traits=traits,
        relationship_level=level_name,
        relationship_depth=personality_engine.get_relationship_depth(),
        total_interactions=personality_engine.get_total_interactions(),
        messages_today=context_awareness_service.get_messages_today() if context_awareness_service else 0,
    )


@app.get("/soul/learnings", response_model=LearningJournalResponse, tags=["Soul"])
async def get_soul_learnings():
    """See what Jarvis has autonomously learned about you."""
    if not self_learning_service:
        raise HTTPException(status_code=503, detail="Self-learning service not initialized")

    summary = self_learning_service.get_learning_summary()
    return LearningJournalResponse(
        total_facts=summary.get("total_facts", 0),
        categories=summary.get("categories", {}),
        recent_learnings=self_learning_service.get_recent_learnings(10),
    )


class RememberRequest(BaseModel):
    fact: str


@app.post("/soul/remember", tags=["Soul"])
async def soul_remember(request: RememberRequest):
    """Explicitly store a fact (e.g. 'Remember: my meeting is at 3pm')."""
    if not self_learning_service:
        raise HTTPException(status_code=503, detail="Self-learning service not initialized")
    result = self_learning_service.add_fact_explicit(request.fact.strip(), category="user_remembered")
    return {"stored": result.get("stored", False), "message": result.get("message", "")}


class ForgetRequest(BaseModel):
    query: str


@app.post("/soul/forget", tags=["Soul"])
async def soul_forget(request: ForgetRequest):
    """Remove facts matching the query (e.g. 'Forget the old address')."""
    if not self_learning_service:
        raise HTTPException(status_code=503, detail="Self-learning service not initialized")
    result = self_learning_service.forget_fact(request.query.strip())
    return {"removed": result.get("removed", 0), "message": result.get("message", "")}


@app.get("/soul/knowledge", tags=["Soul"])
async def soul_knowledge(q: str = ""):
    """What do you know about X? Queries learning data and knowledge graph."""
    if not self_learning_service:
        raise HTTPException(status_code=503, detail="Self-learning service not initialized")
    result = self_learning_service.query_knowledge(
        q.strip(),
        vector_store=vector_store_service,
        graph_service=graph_service,
        k=8,
    )
    return {"summary": result.get("summary", ""), "sources": result.get("sources", [])}


@app.get("/soul/introspection", response_model=IntrospectionResponse, tags=["Soul"])
async def get_soul_introspection():
    """Read Jarvis's self-reflections and growth insights."""
    if not introspection_service:
        raise HTTPException(status_code=503, detail="Introspection service not initialized")

    growth = introspection_service.get_growth_summary()
    return IntrospectionResponse(
        current_state=growth.get("current_state", {}),
        recent_reflections=growth.get("recent_reflections", []),
        total_reflections=growth.get("total_reflections", 0),
    )


@app.post("/soul/reflect", tags=["Soul"])
async def trigger_soul_reflection():
    """Manually trigger a self-reflection from Jarvis."""
    if not introspection_service:
        raise HTTPException(status_code=503, detail="Introspection service not initialized")

    reflection = introspection_service.generate_reflection()
    return {
        "status": "reflection_generated",
        "reflection": reflection.get("text", ""),
        "timestamp": reflection.get("timestamp", ""),
    }


@app.get("/soul/graph", tags=["Soul"])
async def get_soul_graph():
    """Get the raw Knowledge Graph relationships."""
    if not graph_service:
        raise HTTPException(status_code=503, detail="Knowledge Graph service not initialized")
    
    # Return as list of triples for easy reading
    triples = []
    for u, v, data in graph_service.graph.edges(data=True):
        triples.append({
            "subject": u,
            "relationship": data.get("relation", ""),
            "object": v
        })
        
    return {
        "nodes": graph_service.graph.number_of_nodes(),
        "edges": graph_service.graph.number_of_edges(),
        "relationships": triples
    }


@app.get("/soul/graph/view", tags=["Soul"])
async def soul_graph_view():
    if not graph_service:
        raise HTTPException(status_code=503, detail="Graph service not initialized")
    html_file = graph_service.generate_html_visualization()
    if not html_file or not os.path.exists(html_file):
        raise HTTPException(status_code=500, detail="Failed to generate graph visualization")
    with open(html_file, "r", encoding="utf-8") as f:
        content = f.read()
    return Response(content=content, media_type="text/html")


@app.post("/soul/graph/index", tags=["Soul"])
async def soul_graph_index():
    """Manually trigger a full codebase re-indexing."""
    if not graph_service:
        raise HTTPException(status_code=503, detail="Graph service not initialized")
    asyncio.create_task(asyncio.to_thread(graph_service.index_codebase))
    return {"status": "ok", "detail": "Codebase indexing triggered in background"}


class GraphExtractRequest(BaseModel):
    message: str

@app.post("/soul/graph/extract", tags=["Soul"])
async def soul_graph_extract(request: GraphExtractRequest):
    """Manually extract triples from a specific message and add to graph."""
    if not graph_service:
        raise HTTPException(status_code=503, detail="Graph service not initialized")
    
    graph_service.extract_and_add_triples(request.message)
    
    return {
        "status": "ok",
        "message": "Triples extracted and added to graph",
        "nodes": graph_service.graph.number_of_nodes(),
        "edges": graph_service.graph.number_of_edges()
    }


@app.post("/soul/graph/prune", tags=["Soul"])
async def soul_graph_prune():
    """Remove all codebase-indexing and non-personal nodes from the Knowledge Graph."""
    if not graph_service:
        raise HTTPException(status_code=503, detail="Graph service not initialized")
    removed = graph_service.prune_junk()
    return {
        "status": "ok",
        "removed": removed,
        "nodes": graph_service.graph.number_of_nodes(),
        "edges": graph_service.graph.number_of_edges(),
    }


@app.post("/soul/graph/reset", tags=["Soul"])
async def soul_graph_reset():
    """Wipe the entire Knowledge Graph back to just USER node."""
    if not graph_service:
        raise HTTPException(status_code=503, detail="Graph service not initialized")
    graph_service.graph.clear()
    graph_service.graph.add_node("USER", type="Person")
    graph_service._save_graph()
    return {"status": "ok", "message": "Knowledge graph reset to empty."}


# �"?�"? Long-Term Memory endpoints �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

@app.get("/memory/recall", tags=["Memory"])
async def memory_recall(q: str = "", days: int = 0, limit: int = 5):
    if not long_term_memory:
        return {"results": []}
    if q:
        return {"results": long_term_memory.recall(q, limit=limit, days=days or None)}
    return {"results": long_term_memory.recall_recent(limit)}


@app.get("/memory/timeline", tags=["Memory"])
async def memory_timeline(days: int = 30):
    if not long_term_memory:
        return {"timeline": {}}
    return {"timeline": long_term_memory.get_timeline(days)}


@app.get("/memory/stats", tags=["Memory"])
async def memory_stats():
    if not long_term_memory:
        return {}
    return long_term_memory.get_stats()


# �"?�"? Chain-of-Thought endpoints �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

@app.post("/reasoning/analyze", tags=["Reasoning"])
async def reasoning_analyze(body: dict):
    if not reasoning_engine:
        raise HTTPException(503, "Reasoning engine not initialized")
    question = body.get("question", "")
    context = body.get("context", "")
    needs = reasoning_engine.needs_reasoning(question)
    steps = reasoning_engine.generate_thinking_steps(question, context) if needs else []
    return {"needs_reasoning": needs, "steps": steps}


# �"?�"? Goal Tracking endpoints �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

@app.get("/goals", tags=["Goals"])
async def list_goals(status: str = None):
    if not goal_service:
        return {"goals": []}
    return {"goals": goal_service.list_goals(status)}


@app.post("/goals", tags=["Goals"])
async def create_goal(body: dict):
    if not goal_service:
        raise HTTPException(503, "Goal service not initialized")
    goal = goal_service.create_goal(
        title=body.get("title", "Untitled"),
        description=body.get("description", ""),
        deadline=body.get("deadline"),
        milestones=body.get("milestones"),
    )
    return goal_service._enrich(goal)


@app.get("/goals/{goal_id}", tags=["Goals"])
async def get_goal(goal_id: str):
    if not goal_service:
        raise HTTPException(503)
    g = goal_service.get_goal(goal_id)
    if not g:
        raise HTTPException(404, "Goal not found")
    return g


@app.patch("/goals/{goal_id}", tags=["Goals"])
async def update_goal(goal_id: str, body: dict):
    if not goal_service:
        raise HTTPException(503)
    g = goal_service.update_goal(goal_id, **body)
    if not g:
        raise HTTPException(404, "Goal not found")
    return goal_service._enrich(g)


@app.delete("/goals/{goal_id}", tags=["Goals"])
async def delete_goal(goal_id: str):
    if not goal_service:
        raise HTTPException(503)
    ok = goal_service.delete_goal(goal_id)
    if not ok:
        raise HTTPException(404, "Goal not found")
    return {"status": "ok"}


@app.post("/goals/{goal_id}/milestones/{milestone_id}/complete", tags=["Goals"])
async def complete_milestone(goal_id: str, milestone_id: str):
    if not goal_service:
        raise HTTPException(503)
    g = goal_service.complete_milestone(goal_id, milestone_id)
    if not g:
        raise HTTPException(404, "Goal or milestone not found")
    return goal_service._enrich(g)


@app.post("/goals/{goal_id}/notes", tags=["Goals"])
async def add_goal_note(goal_id: str, body: dict):
    if not goal_service:
        raise HTTPException(503)
    g = goal_service.add_note(goal_id, body.get("text", ""))
    if not g:
        raise HTTPException(404, "Goal not found")
    return goal_service._enrich(g)


@app.post("/morning-report", tags=["Morning Report"])
async def trigger_morning_report(force: bool = False):
    """Manually trigger a morning report to be sent via Telegram."""
    if not morning_report_service:
        raise HTTPException(503, "Morning Report Service not initialized")
    
    success = morning_report_service.send_manual_report()
    if success:
        return {"status": "success", "message": "Morning report sent successfully"}
    else:
        return {"status": "error", "message": "Failed to send morning report"}


@app.get("/morning-report/status", tags=["Morning Report"])
async def get_morning_report_status():
    """Check if morning report has been sent today."""
    if not morning_report_service:
        raise HTTPException(503, "Morning Report Service not initialized")
    
    return {
        "sent_today": morning_report_service.is_first_login_today() == False,
        "can_trigger": True
    }


# �"?�"? Fact Verification endpoints �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

@app.post("/verify", tags=["FactCheck"])
async def verify_fact(body: dict):
    if not fact_checker:
        raise HTTPException(503, "Fact checker not initialized")
    claim = body.get("claim", "")
    context = body.get("context", "")
    deep = body.get("deep", False)
    if deep:
        return fact_checker.verify(claim, context)
    return fact_checker.quick_check(claim)


# �"?�"? Cost Controls endpoints �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

@app.get("/stats/cost-controls", tags=["Stats"])
async def get_cost_controls():
    return UsageTracker.get().get_cost_status()


@app.post("/stats/cost-controls", tags=["Stats"])
async def set_cost_controls(body: dict):
    UsageTracker.get().set_limits(
        daily=body.get("daily_limit"),
        monthly=body.get("monthly_limit"),
    )
    return UsageTracker.get().get_cost_status()


# �"?�"? Proactive Service endpoints �"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?�"?

@app.get("/soul/proactive/pending", tags=["Soul"])
async def get_proactive_pending():
    """Return (and clear) any queued proactive messages from Jarvis."""
    if not proactive_service:
        return {"messages": []}
    return {"messages": proactive_service.pop_pending()}


@app.get("/soul/proactive/status", tags=["Soul"])
async def get_proactive_status():
    """Return the current status of the proactive service."""
    if not proactive_service:
        return {"running": False}
    return proactive_service.get_status()


@app.post("/soul/proactive/trigger", tags=["Soul"])
async def trigger_proactive():
    """Manually force a proactive message right now (for testing)."""
    if not proactive_service:
        raise HTTPException(status_code=503, detail="Proactive service not initialized")
    msg = proactive_service.trigger_now(reason="manual_trigger")
    if msg:
        return {"status": "ok", "message": msg}
    return {"status": "skipped", "message": "Not enough pattern data yet."}


@app.get("/soul/proactive/history", tags=["Soul"])
async def get_proactive_history():
    """Return the history of past proactive messages."""
    if not proactive_service:
        return {"history": []}
    return {"history": proactive_service.get_history()}


@app.get("/soul/proactive/insights", tags=["Soul"])
async def get_proactive_insights():
    """Return consolidated proactive intelligence snapshot."""
    if not proactive_service:
        raise HTTPException(status_code=503, detail="Proactive service not initialized")
    return proactive_service.get_intelligence_snapshot()


# ------------------------------------------------------------
# Email Drafts API
# ------------------------------------------------------------
@app.get("/email/drafts", tags=["Email"])
async def get_email_drafts():
    """Get pending email drafts."""
    from app.services.email_draft_manager import get_draft_manager
    dm = get_draft_manager()
    drafts = dm.list_drafts()
    return {"drafts": drafts}


@app.post("/email/drafts/{draft_id}/send", tags=["Email"])
async def send_email_draft(draft_id: str):
    """Send an email draft by ID."""
    from app.services.email_draft_manager import get_draft_manager
    from app.connectors.registry import ConnectorRegistry
    
    dm = get_draft_manager()
    draft = dm.get_draft_by_id(draft_id)
    
    if not draft:
        return {"ok": False, "error": "Draft not found"}
    
    registry = ConnectorRegistry()
    gmail = registry.get("gmail")
    
    if not gmail:
        return {"ok": False, "error": "Gmail not connected"}
    
    result = gmail.send_email(
        to=draft["to"],
        subject=draft["subject"],
        body=draft["body"],
    )
    
    if result.success:
        dm.approve_draft(draft_id)
        return {"ok": True, "message": f"Email sent to {draft['to']}"}
    else:
        return {"ok": False, "error": result.error}


@app.delete("/email/drafts/{draft_id}", tags=["Email"])
async def delete_email_draft(draft_id: str):
    """Delete an email draft."""
    from app.services.email_draft_manager import get_draft_manager
    dm = get_draft_manager()
    dm.discard_draft(draft_id)
    return {"ok": True}


# ------------------------------------------------------------
# Background Email/Calendar Checker
# ------------------------------------------------------------
@app.get("/debug/background-check/status", tags=["Debug"])
async def get_background_check_status():
    """Get background check service status."""
    from app.services.background_check_service import get_background_check_service
    bg = get_background_check_service()
    if not bg:
        return {"status": "not initialized"}
    return bg.get_status()


@app.post("/debug/background-check/trigger", tags=["Debug"])
async def trigger_background_check():
    """Manually trigger a background check."""
    from app.services.background_check_service import get_background_check_service
    bg = get_background_check_service()
    if not bg:
        raise HTTPException(status_code=503, detail="Background check not initialized")
    result = bg.trigger_now()
    return {"result": result}


# ------------------------------------------------------------
# TRIGGER ENGINE ENDPOINTS (Must be BEFORE frontend catch-all)
# ------------------------------------------------------------
trigger_engine = None

@app.on_event("startup")
async def init_trigger_engine():
    global trigger_engine
    from app.services.trigger_engine import get_trigger_engine
    trigger_engine = get_trigger_engine()
    trigger_engine.start()


@app.get("/triggers", tags=["Triggers"])
async def list_triggers():
    """List all triggers."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    triggers = trigger_engine.list_triggers()
    return {"triggers": [asdict(t) for t in triggers]}


@app.post("/triggers", tags=["Triggers"])
async def create_trigger(body: dict):
    """Create a new trigger."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    from app.services.trigger_engine import Trigger
    try:
        trigger = Trigger(**body)
        created = trigger_engine.create_trigger(trigger)
        return {"ok": True, "trigger": asdict(created)}
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)


@app.get("/triggers/{trigger_id}", tags=["Triggers"])
async def get_trigger(trigger_id: str):
    """Get a specific trigger."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    trigger = trigger_engine.get_trigger(trigger_id)
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    return {"trigger": asdict(trigger)}


@app.put("/triggers/{trigger_id}", tags=["Triggers"])
async def update_trigger(trigger_id: str, body: dict):
    """Update a trigger."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    trigger = trigger_engine.update_trigger(trigger_id, body)
    if not trigger:
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    return {"ok": True, "trigger": asdict(trigger)}


@app.delete("/triggers/{trigger_id}", tags=["Triggers"])
async def delete_trigger(trigger_id: str):
    """Delete a trigger."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    if not trigger_engine.delete_trigger(trigger_id):
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    return {"ok": True}


@app.post("/triggers/{trigger_id}/enable", tags=["Triggers"])
async def enable_trigger(trigger_id: str):
    """Enable a trigger."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    if not trigger_engine.enable_trigger(trigger_id):
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    return {"ok": True}


@app.post("/triggers/{trigger_id}/disable", tags=["Triggers"])
async def disable_trigger(trigger_id: str):
    """Disable a trigger."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    if not trigger_engine.disable_trigger(trigger_id):
        raise HTTPException(status_code=404, detail="Trigger not found")
    
    return {"ok": True}


@app.post("/triggers/{trigger_id}/trigger", tags=["Triggers"])
async def trigger_manually(trigger_id: str, body: dict = None):
    """Manually trigger a trigger."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    context = body or {}
    result = await trigger_engine.trigger(trigger_id, context)
    
    if not result.get("success"):
        return JSONResponse(result, status_code=400)
    
    return result


@app.post("/triggers/webhook/{webhook_path:path}", tags=["Triggers"])
async def trigger_webhook(webhook_path: str, request: Request):
    """Handle incoming webhook trigger."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    try:
        body = await request.json()
    except:
        body = {}
    
    # Add query params to context
    query_params = dict(request.query_params)
    if query_params:
        body.update(query_params)
    
    result = trigger_engine.trigger_webhook(f"/{webhook_path}", body)
    
    if not result.get("success"):
        return JSONResponse(result, status_code=404)
    
    return result


@app.get("/triggers/events", tags=["Triggers"])
async def list_events():
    """List available events that can trigger triggers."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    return {"events": trigger_engine.get_available_events()}


@app.get("/triggers/history", tags=["Triggers"])
async def get_trigger_history(limit: int = 100):
    """Get trigger execution history."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    history = trigger_engine.get_history(limit)
    return {"history": [asdict(h) for h in history]}


@app.post("/triggers/from-natural-language", tags=["Triggers"])
async def create_trigger_nl(body: dict):
    """Create a trigger from natural language."""
    if not trigger_engine:
        raise HTTPException(status_code=503, detail="Trigger engine not initialized")
    
    text = body.get("text", "")
    if not text:
        return JSONResponse({"error": "text is required"}, status_code=400)
    
    trigger = trigger_engine.create_from_natural_language(text)
    
    if not trigger:
        return JSONResponse({
            "error": "Could not parse trigger. Try using the full API instead."
        }, status_code=400)
    
    return {"ok": True, "trigger": asdict(trigger)}


# ------------------------------------------------------------
# WORKFLOW BUILDER ENDPOINTS (Tier 4.3)
# ------------------------------------------------------------
workflow_service = None


@app.get("/workflows", response_model=dict, tags=["Workflows"])
async def list_workflows(limit: int = 100, offset: int = 0):
    """List all workflows with pagination."""
    if not workflow_service:
        raise HTTPException(status_code=503, detail="Workflow service not initialized")
    
    return workflow_service.list(limit=limit, offset=offset)


@app.post("/workflows/from-natural-language", response_model=dict, tags=["Workflows"])
async def create_workflow_from_nl(request: dict):
    """Create a workflow from natural language description."""
    description = request.get("description", "").strip()
    
    if not description:
        raise HTTPException(status_code=400, detail="Description is required")
    
    if len(description) < 10:
        raise HTTPException(status_code=400, detail="Description too short. Provide more detail.")
    
    try:
        from app.services.nl_workflow_service import nl_to_workflow_smart
        workflow_data = await nl_to_workflow_smart(description)
        
        if "error" in workflow_data:
            raise HTTPException(status_code=500, detail=workflow_data["error"])
        
        # Save the workflow
        if not workflow_service:
            raise HTTPException(status_code=503, detail="Workflow service not initialized")
        
        workflow_id, success = workflow_service.create(workflow_data)
        
        if not success or not workflow_id:
            raise HTTPException(status_code=400, detail="Failed to save generated workflow")
        
        return {
            "ok": True,
            "workflow_id": workflow_id,
            "workflow": workflow_data,
            "message": "Workflow created from natural language"
        }
        
    except ImportError as e:
        raise HTTPException(status_code=500, detail=f"Service unavailable: {str(e)}")
    except Exception as e:
        logger.error(f"NL to workflow error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/workflows", response_model=dict, tags=["Workflows"])
async def create_workflow(request: dict):
    """Create a new workflow."""
    if not workflow_service:
        raise HTTPException(status_code=503, detail="Workflow service not initialized")
    
    workflow_id, success = workflow_service.create(request)
    
    if not success or not workflow_id:
        raise HTTPException(status_code=400, detail="Failed to create workflow")
    
    workflow = workflow_service.get(workflow_id)
    
    if workflow:
        return {"workflow": workflow.dict(), "ok": True}
    else:
        raise HTTPException(status_code=500, detail="Workflow created but could not be retrieved")


@app.get("/workflows/{workflow_id}", response_model=dict, tags=["Workflows"])
async def get_workflow(workflow_id: str):
    """Get a workflow by ID."""
    if not workflow_service:
        raise HTTPException(status_code=503, detail="Workflow service not initialized")
    
    workflow = workflow_service.get(workflow_id)
    
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    return {"workflow": workflow.dict()}


@app.put("/workflows/{workflow_id}", response_model=dict, tags=["Workflows"])
async def update_workflow(workflow_id: str, request: dict):
    """Update an existing workflow."""
    if not workflow_service:
        raise HTTPException(status_code=503, detail="Workflow service not initialized")
    
    success = workflow_service.update_workflow(workflow_id, request)
    
    if not success:
        raise HTTPException(status_code=404, detail="Workflow not found or failed to update")
    
    return {"ok": True, "workflow_id": workflow_id}


@app.delete("/workflows/{workflow_id}", response_model=dict, tags=["Workflows"])
async def delete_workflow(workflow_id: str):
    """Delete a workflow."""
    if not workflow_service:
        raise HTTPException(status_code=503, detail="Workflow service not initialized")
    
    success = workflow_service.delete_workflow(workflow_id)
    
    if not success:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    return {"ok": True, "workflow_id": workflow_id}


@app.post("/workflows/{workflow_id}/execute", response_model=dict, tags=["Workflows"])
async def execute_workflow(workflow_id: str, request: dict = None):
    """Execute a workflow."""
    if not workflow_service:
        raise HTTPException(status_code=503, detail="Workflow service not initialized")
    
    request = request or {}
    
    response = await workflow_service.execute_workflow(workflow_id, request)
    
    if response.get("error"):
        raise HTTPException(status_code=400, detail=response["error"])
    
    return response


@app.get("/workflows/{workflow_id}/executions", response_model=dict, tags=["Workflows"])
async def list_workflow_executions(workflow_id: str, limit: int = 50):
    """Get execution history for a workflow."""
    if not workflow_service:
        raise HTTPException(status_code=503, detail="Workflow service not initialized")
    
    return workflow_service.list_executions(workflow_id, limit)


@app.post("/workflows/executions/{execution_id}/cancel", response_model=dict, tags=["Workflows"])
async def cancel_workflow_execution(execution_id: str):
    """Cancel a running workflow execution."""
    if not workflow_service:
        raise HTTPException(status_code=503, detail="Workflow service not initialized")
    
    success = workflow_service.cancel_execution(execution_id)
    
    if not success:
        raise HTTPException(status_code=404, detail="Execution not found or already completed")
    
    return {"ok": True, "execution_id": execution_id, "status": "cancelled"}


@app.get("/workflows/executions/{execution_id}", response_model=dict, tags=["Workflows"])
async def get_workflow_execution(execution_id: str):
    """Get a specific workflow execution."""
    if not workflow_service:
        raise HTTPException(status_code=503, detail="Workflow service not initialized")
    
    execution = workflow_service.get_execution(execution_id)
    
    if not execution:
        raise HTTPException(status_code=404, detail="Execution not found")
    
    return {"execution": execution.dict()}


@app.get("/workflows/executions/{execution_id}/status", response_model=dict, tags=["Workflows"])
async def get_execution_status(execution_id: str):
    """Get running execution status (for long-running workflows)."""
    if not workflow_service:
        raise HTTPException(status_code=503, detail="Workflow service not initialized")
    
    status = workflow_service.get_execution_status(execution_id)
    
    if not status:
        # Try to get from storage
        execution = workflow_service.get_execution(execution_id)
        if not execution:
            raise HTTPException(status_code=404, detail="Execution not found")
        return {"status": execution.status, "execution": execution.dict()}
    
    return status


# ------------------------------------------------------------
# CODEBASE ENDPOINTS (Tier 5)
# ------------------------------------------------------------
@app.post("/code/index", response_model=Dict[str, Any], tags=["Code"])
async def index_codebase(request: CodeIndexRequest):
    """Index a repository into the dedicated codebase vector store."""
    if not codebase_service:
        raise HTTPException(status_code=503, detail="Codebase service not initialized")

    try:
        return codebase_service.index_codebase(request.path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Code indexing error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to index codebase") from exc


@app.get("/code/query", response_model=List[Dict[str, Any]], tags=["Code"])
async def query_codebase(q: str, top_k: int = 5):
    """Query the indexed codebase."""
    if not codebase_service:
        raise HTTPException(status_code=503, detail="Codebase service not initialized")

    try:
        return codebase_service.query_codebase(q, top_k=top_k)
    except Exception as exc:
        logger.error("Code query error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to query codebase") from exc


@app.get("/code/file-summary", response_model=Dict[str, str], tags=["Code"])
async def code_file_summary(file_path: str):
    """Summarize one indexed file."""
    if not codebase_service:
        raise HTTPException(status_code=503, detail="Codebase service not initialized")

    try:
        summary = codebase_service.get_file_summary(file_path)
        return {"file_path": str(Path(file_path).expanduser().resolve()), "summary": summary}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("File summary error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to summarize file") from exc


@app.get("/code/dependencies", response_model=Dict[str, List[str]], tags=["Code"])
async def code_dependencies(path: str):
    """Return the local Python dependency map for a repository."""
    if not codebase_service:
        raise HTTPException(status_code=503, detail="Codebase service not initialized")

    try:
        return codebase_service.get_dependency_map(path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Dependency map error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to build dependency map") from exc


@app.get("/code/usages", response_model=List[Dict[str, Any]], tags=["Code"])
async def code_usages(symbol: str):
    """Find indexed usages for a symbol."""
    if not codebase_service:
        raise HTTPException(status_code=503, detail="Codebase service not initialized")

    try:
        return codebase_service.find_usages(symbol)
    except Exception as exc:
        logger.error("Usage search error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to find symbol usages") from exc


@app.post("/code/review", response_model=Dict[str, Any], tags=["Code"])
async def code_review(request: CodeReviewRequest):
    """Review the latest git diff in a repository."""
    if not code_review_service:
        raise HTTPException(status_code=503, detail="Code review service not initialized")

    try:
        return code_review_service.review_diff(request.repo_path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Code review error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to review code changes") from exc


@app.get("/code/review/history", response_model=List[Dict[str, Any]], tags=["Code"])
async def code_review_history():
    """Return saved code review reports."""
    if not code_review_service:
        raise HTTPException(status_code=503, detail="Code review service not initialized")

    try:
        return code_review_service.get_review_history()
    except Exception as exc:
        logger.error("Code review history error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load code review history") from exc


@app.post("/code/tests/generate", response_model=Dict[str, Any], tags=["Code"])
async def generate_tests(request: TestGenerateRequest):
    """Generate unittest tests for a target file."""
    if not testing_service:
        raise HTTPException(status_code=503, detail="Testing service not initialized")

    try:
        return testing_service.generate_tests(
            request.repo_path,
            request.target_path,
            framework=request.framework,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Test generation error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to generate tests") from exc


@app.post("/code/tests/run", response_model=Dict[str, Any], tags=["Code"])
async def run_tests(request: TestRunRequest):
    """Run unittest tests for a repository."""
    if not testing_service:
        raise HTTPException(status_code=503, detail="Testing service not initialized")

    try:
        return testing_service.run_tests(request.repo_path, test_path=request.test_path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Test run error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to run tests") from exc


@app.get("/code/tests/coverage", response_model=Dict[str, Any], tags=["Code"])
async def coverage_report(repo_path: str):
    """Run coverage and return the parsed coverage report."""
    if not testing_service:
        raise HTTPException(status_code=503, detail="Testing service not initialized")

    try:
        return testing_service.get_coverage_report(repo_path)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Coverage error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to generate coverage report") from exc


@app.post("/code/tests/explain-failures", response_model=Dict[str, Any], tags=["Code"])
async def explain_test_failures(request: TestFailureExplainRequest):
    """Explain failures from a saved test run."""
    if not testing_service:
        raise HTTPException(status_code=503, detail="Testing service not initialized")

    try:
        return testing_service.explain_test_failures(request.repo_path, request.run_id)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Failure explanation error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to explain test failures") from exc


@app.post("/code/tests/regressions", response_model=Dict[str, Any], tags=["Code"])
async def compare_test_regressions(request: TestRegressionRequest):
    """Compare two test runs and summarize regressions."""
    if not testing_service:
        raise HTTPException(status_code=503, detail="Testing service not initialized")

    try:
        return testing_service.compare_regressions(
            request.repo_path,
            request.baseline_run_id,
            request.candidate_run_id,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Regression comparison error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to compare regressions") from exc


@app.get("/code/tests/history", response_model=List[Dict[str, Any]], tags=["Code"])
async def test_history():
    """Return saved test run history."""
    if not testing_service:
        raise HTTPException(status_code=503, detail="Testing service not initialized")

    try:
        return testing_service.get_test_history()
    except Exception as exc:
        logger.error("Test history error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load test history") from exc


@app.post("/code/overnight/run", response_model=Dict[str, Any], tags=["Code"])
async def run_overnight_improvement(request: OvernightRunRequest):
    """Trigger the overnight self-improvement loop immediately."""
    if not overnight_improvement_service:
        raise HTTPException(status_code=503, detail="Overnight improvement service not initialized")

    try:
        return overnight_improvement_service.trigger_now(reason=request.reason or "manual")
    except Exception as exc:
        logger.error("Overnight run error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to run overnight improvement") from exc


@app.get("/code/overnight/status", response_model=Dict[str, Any], tags=["Code"])
async def overnight_status():
    """Return overnight scheduler status and quiet-hours state."""
    if not overnight_improvement_service:
        raise HTTPException(status_code=503, detail="Overnight improvement service not initialized")

    try:
        return overnight_improvement_service.get_status()
    except Exception as exc:
        logger.error("Overnight status error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load overnight status") from exc


@app.get("/code/overnight/history", response_model=List[Dict[str, Any]], tags=["Code"])
async def overnight_history(limit: int = 20):
    """Return recent overnight self-improvement runs."""
    if not overnight_improvement_service:
        raise HTTPException(status_code=503, detail="Overnight improvement service not initialized")

    try:
        return overnight_improvement_service.get_history(limit=limit)
    except Exception as exc:
        logger.error("Overnight history error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load overnight history") from exc


@app.get("/code/overnight/history/{run_id}", response_model=Dict[str, Any], tags=["Code"])
async def overnight_report(run_id: str):
    """Return one overnight self-improvement report."""
    if not overnight_improvement_service:
        raise HTTPException(status_code=503, detail="Overnight improvement service not initialized")

    try:
        return overnight_improvement_service.get_report(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Overnight report error: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load overnight report") from exc


# ------------------------------------------------------------
# BROWSER AUTOMATION ENDPOINTS (Tier 4.2)
# ------------------------------------------------------------
desktop_companion_service = None
desktop_live_stream_service = None
browser_automation = None
browser_agent_service = None


def ensure_browser_services_initialized():
    """Lazily initialize browser services if startup hooks did not populate them."""
    global browser_automation, browser_agent_service
    if browser_automation is None:
        from app.services.browser_automation_service import get_browser_automation
        browser_automation = get_browser_automation()
    if browser_agent_service is None:
        browser_agent_service = get_browser_agent_service()

@app.on_event("startup")
async def init_browser_service():
    global browser_automation, browser_agent_service
    from app.services.browser_automation_service import get_browser_automation
    browser_automation = get_browser_automation()
    browser_agent_service = get_browser_agent_service()
    logger.info("Browser automation service initialized")


@app.on_event("shutdown")
async def shutdown_browser_agent_service():
    if browser_agent_service:
        try:
            await browser_agent_service.cleanup()
        except Exception as e:
            logger.warning(f"Browser agent cleanup warning: {e}")
    try:
        from app.services.browser_service import get_browser_service
        await get_browser_service().shutdown_async()
    except Exception as e:
        logger.warning(f"Browser service shutdown warning: {e}")


@app.post("/browser/navigate", tags=["Browser"])
async def browser_navigate(request: BrowserNavigateRequest):
    """Navigate to URL and extract content."""
    ensure_browser_services_initialized()
    if not browser_automation:
        raise HTTPException(status_code=503, detail="Browser service not initialized")
    
    try:
        result = await browser_automation.browse_url(
            url=request.url,
            wait_until=request.wait_until,
            extract_content=request.extract_content,
            extract_type=request.extract_type,
            headless=request.headless
        )
        
        if result.success:
            return BrowserNavigateResponse(
                success=True,
                url=result.data.get("url", request.url),
                title=result.data.get("title"),
                status=result.data.get("status"),
                content=result.data.get("content"),
                duration_ms=result.duration_ms
            )
        else:
            return BrowserNavigateResponse(
                success=False,
                url=request.url,
                error=result.error,
                duration_ms=result.duration_ms
            )
    except Exception as e:
        logger.error(f"Browser navigation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/browser/screenshot", tags=["Browser"])
async def browser_screenshot(request: BrowserScreenshotRequest):
    """Take screenshot of webpage."""
    ensure_browser_services_initialized()
    if not browser_automation:
        raise HTTPException(status_code=503, detail="Browser service not initialized")
    
    try:
        result = await browser_automation.take_screenshot(
            url=request.url,
            full_page=request.full_page,
            selector=request.selector,
            output_filename=request.filename,
            headless=request.headless
        )
        
        if result.success:
            return BrowserScreenshotResponse(
                success=True,
                screenshot_path=result.data.get("screenshot_path"),
                url=result.data.get("url", request.url),
                full_page=result.data.get("full_page", request.full_page),
                selector=result.data.get("selector"),
                duration_ms=result.duration_ms
            )
        else:
            return BrowserScreenshotResponse(
                success=False,
                url=request.url,
                full_page=request.full_page,
                selector=request.selector,
                error=result.error,
                duration_ms=result.duration_ms
            )
    except Exception as e:
        logger.error(f"Browser screenshot error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/browser/pdf", tags=["Browser"])
async def browser_pdf(request: BrowserPdfRequest):
    """Generate PDF from webpage."""
    ensure_browser_services_initialized()
    if not browser_automation:
        raise HTTPException(status_code=503, detail="Browser service not initialized")
    
    try:
        result = await browser_automation.generate_pdf(
            url=request.url,
            output_filename=request.filename,
            wait_until=request.wait_until,
            headless=request.headless
        )
        
        if result.success:
            return BrowserPdfResponse(
                success=True,
                pdf_path=result.data.get("pdf_path"),
                filename=result.data.get("filename"),
                url=result.data.get("url", request.url),
                duration_ms=result.duration_ms
            )
        else:
            return BrowserPdfResponse(
                success=False,
                url=request.url,
                error=result.error,
                duration_ms=result.duration_ms
            )
    except Exception as e:
        logger.error(f"Browser PDF error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/browser/form", tags=["Browser"])
async def browser_form(request: BrowserFormRequest):
    """Fill and submit web form."""
    ensure_browser_services_initialized()
    if not browser_automation:
        raise HTTPException(status_code=503, detail="Browser service not initialized")
    
    try:
        result = await browser_automation.fill_form(
            url=request.url,
            form_data=request.form_data,
            submit_selector=request.submit_selector,
            wait_for_navigation=request.wait_for_navigation,
            headless=request.headless
        )
        
        if result.success:
            return BrowserFormResponse(
                success=True,
                url=result.data.get("url"),
                title=result.data.get("title"),
                filled_fields=result.data.get("filled_fields", []),
                errors=result.data.get("errors"),
                duration_ms=result.duration_ms
            )
        else:
            return BrowserFormResponse(
                success=False,
                errors=result.data.get("errors"),
                error=result.error,
                duration_ms=result.duration_ms
            )
    except Exception as e:
        logger.error(f"Browser form error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/browser/scrape", tags=["Browser"])
async def browser_scrape(request: BrowserScrapeRequest):
    """Scrape structured data from webpage."""
    ensure_browser_services_initialized()
    if not browser_automation:
        raise HTTPException(status_code=503, detail="Browser service not initialized")
    
    try:
        result = await browser_automation.scrape_data(
            url=request.url,
            selectors=request.selectors,
            headless=request.headless
        )
        
        if result.success:
            return BrowserScrapeResponse(
                success=True,
                url=result.data.get("url", request.url),
                title=result.data.get("title"),
                data={k: v for k, v in result.data.items() if k not in ["url", "title"]},
                duration_ms=result.duration_ms
            )
        else:
            return BrowserScrapeResponse(
                success=False,
                url=request.url,
                error=result.error,
                duration_ms=result.duration_ms
            )
    except Exception as e:
        logger.error(f"Browser scrape error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/browser/download", tags=["Browser"])
async def browser_download(request: BrowserDownloadRequest):
    """Download file from URL."""
    ensure_browser_services_initialized()
    if not browser_automation:
        raise HTTPException(status_code=503, detail="Browser service not initialized")
    
    try:
        result = await browser_automation.download_file(
            url=request.url,
            filename=request.filename,
            headless=request.headless
        )
        
        if result.success:
            return BrowserDownloadResponse(
                success=True,
                download_path=result.data.get("download_path"),
                filename=result.data.get("filename"),
                url=result.data.get("url", request.url),
                duration_ms=result.duration_ms
            )
        else:
            return BrowserDownloadResponse(
                success=False,
                url=request.url,
                error=result.error,
                duration_ms=result.duration_ms
            )
    except Exception as e:
        logger.error(f"Browser download error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/browser/sessions", tags=["Browser"])
async def list_browser_sessions():
    """List active browser sessions."""
    ensure_browser_services_initialized()
    if not browser_automation:
        raise HTTPException(status_code=503, detail="Browser service not initialized")
    
    try:
        sessions = browser_automation.get_active_sessions()
        return BrowserSessionListResponse(
            sessions=[BrowserSessionResponse(**s) for s in sessions],
            total=len(sessions)
        )
    except Exception as e:
        logger.error(f"List sessions error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/browser/sessions", tags=["Browser"])
async def cleanup_browser_sessions():
    """Close all browser sessions."""
    ensure_browser_services_initialized()
    if not browser_automation:
        raise HTTPException(status_code=503, detail="Browser service not initialized")
    
    try:
        await browser_automation.cleanup()
        return {"ok": True, "message": "All browser sessions closed"}
    except Exception as e:
        logger.error(f"Cleanup error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/browser/agent/plan", response_model=Dict[str, Any], tags=["Browser Agent"])
async def browser_agent_plan(request: BrowserAgentPlanRequest):
    """Generate an executable browser-agent plan from a natural-language goal."""
    ensure_browser_services_initialized()
    if not browser_agent_service:
        raise HTTPException(status_code=503, detail="Browser agent service not initialized")

    try:
        plan = await browser_agent_service.generate_plan(
            goal=request.goal,
            controls={
                "max_steps": request.max_steps,
                "max_duration_ms": request.max_duration_ms,
                "headless": request.headless,
                "session_mode": request.session_mode,
                "trace": request.trace,
                "max_artifact_size_mb": request.max_artifact_size_mb,
                "max_artifacts": request.max_artifacts,
            },
        )
        return {"ok": True, "plan": plan}
    except Exception as e:
        logger.error(f"Browser agent plan error: {e}")
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)


@app.post("/browser/agent/run", response_model=BrowserAgentRunResponse, tags=["Browser Agent"])
async def browser_agent_run(request: BrowserAgentRunRequest):
    """Run browser AI agent with full autonomy."""
    ensure_browser_services_initialized()
    if not browser_agent_service:
        raise HTTPException(status_code=503, detail="Browser agent service not initialized")

    try:
        plan_dict = None
        if request.plan:
            plan_dict = {
                "goal": request.goal,
                "steps": [s.model_dump(exclude_none=True) for s in request.plan],
                "max_steps": request.max_steps,
                "max_duration_ms": request.max_duration_ms,
                "headless": request.headless,
                "session_mode": request.session_mode,
                "trace": request.trace,
            }

        result = await browser_agent_service.run(
            goal=request.goal,
            plan=plan_dict,
            controls={
                "max_steps": request.max_steps,
                "max_duration_ms": request.max_duration_ms,
                "headless": request.headless,
                "session_mode": request.session_mode,
                "trace": request.trace,
                "max_artifact_size_mb": request.max_artifact_size_mb,
                "max_artifacts": request.max_artifacts,
            },
            wait_for_completion=request.wait_for_completion,
        )
        return BrowserAgentRunResponse(**result)
    except Exception as e:
        logger.error(f"Browser agent run error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/browser/agent/runs/{run_id}", response_model=BrowserAgentRunResponse, tags=["Browser Agent"])
async def browser_agent_run_status(run_id: str, include_steps: bool = False, steps_limit: int = 200):
    """Get status/details for a browser agent run."""
    ensure_browser_services_initialized()
    if not browser_agent_service:
        raise HTTPException(status_code=503, detail="Browser agent service not initialized")

    if include_steps:
        result = await browser_agent_service.get_run_with_steps(run_id, steps_limit=steps_limit)
    else:
        result = await browser_agent_service.get_run(run_id)
    if not result:
        raise HTTPException(status_code=404, detail="Run not found")
    return BrowserAgentRunResponse(**result)


@app.get("/browser/agent/runs", response_model=BrowserAgentRunListResponse, tags=["Browser Agent"])
async def browser_agent_runs(limit: int = 50):
    """List recent browser agent runs."""
    ensure_browser_services_initialized()
    if not browser_agent_service:
        raise HTTPException(status_code=503, detail="Browser agent service not initialized")

    runs = await browser_agent_service.list_runs(limit=limit)
    return BrowserAgentRunListResponse(total=len(runs), runs=[BrowserAgentRunResponse(**r) for r in runs])


@app.post("/browser/agent/runs/{run_id}/cancel", response_model=BrowserAgentCancelResponse, tags=["Browser Agent"])
async def browser_agent_cancel(run_id: str):
    """Cancel an active browser agent run."""
    ensure_browser_services_initialized()
    if not browser_agent_service:
        raise HTTPException(status_code=503, detail="Browser agent service not initialized")

    result = await browser_agent_service.cancel_run(run_id)
    if not result.get("ok"):
        return BrowserAgentCancelResponse(ok=False, error=result.get("error", "Cancel failed"))
    return BrowserAgentCancelResponse(ok=True, status=result.get("status"))


# ------------------------------------------------------------
# FRONTEND �?" serve the React SPA from "new frontend/dist"
# (falls back to the old vanilla "frontend/" if React build missing)
# MUST BE LAST - catch-all routes
# ------------------------------------------------------------
_REACT_DIR = Path(__file__).resolve().parent.parent / "new frontend" / "dist"
_LEGACY_DIR = Path(__file__).resolve().parent.parent / "frontend"
_FRONTEND_DIR = _REACT_DIR if _REACT_DIR.is_dir() else _LEGACY_DIR

@app.get("/", include_in_schema=False)
async def serve_frontend_root():
    return FileResponse(_FRONTEND_DIR / "index.html")

if _FRONTEND_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=str(_FRONTEND_DIR / "assets")), name="frontend-assets")

@app.get("/{full_path:path}", include_in_schema=False)
async def spa_fallback(full_path: str):
    """SPA catch-all: return index.html for client-side routes."""
    file = _FRONTEND_DIR / full_path
    if file.is_file():
        return FileResponse(file)
    return FileResponse(_FRONTEND_DIR / "index.html")


# ------------------------------------------------------------
# STANDALONE RUN (python -m app.main)
# ------------------------------------------------------------
def run():
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )


if __name__ == "__main__":
    run()

