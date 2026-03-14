"""
CONFIGURATION MODULE
====================
PURPOSE:
  Central place for all J.A.R.V.I.S settings: API keys, paths, model names,
  and the Jarvis system prompt. Designed for single-user use: each person runs
  their own copy of this backend with their own .env and database/ folder.
WHAT THIS FILE DOES:
  - Loads environment variables from .env (so API keys stay out of code).
  - Defines paths to database/learning_data, database/chats_data, database/vector_store.
  - Creates those directories if they don't exist (so the app can run immediately).
  - Exposes GROQ_API_KEY, GROQ_MODEL, TAVILY_API_KEY for the LLM and search.
  - Defines chunk size/overlap for the vector store, max chat history turns, and max message length.
  - Holds the full system prompt that defines Jarvis's personality and formatting rules.
USAGE:
  Import what you need: `from config import GROQ_API_KEY, CHATS_DATA_DIR, JARVIS_SYSTEM_PROMPT`
  All services import from here so behaviour is consistent.
"""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv


# -----------------------------------------------------------------------------
# LOGGING
# -----------------------------------------------------------------------------
# Used when we need to log warnings (e.g. failed to load a learning data file)
logger = logging.getLogger(__name__)


def _split_csv_env(name: str, default: str) -> list:
    value = os.getenv(name, default)
    return [part.strip() for part in value.split(",") if part.strip()]


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _load_numbered_keys(primary_names: list[str], numbered_prefixes: list[str]) -> list[str]:
    keys = []
    seen = set()

    for name in primary_names:
        value = os.getenv(name, "").strip()
        if value and value not in seen:
            keys.append(value)
            seen.add(value)
            break

    index = 2
    while True:
        found_any = False
        for prefix in numbered_prefixes:
            value = os.getenv(f"{prefix}_{index}", "").strip()
            if value:
                found_any = True
                if value not in seen:
                    keys.append(value)
                    seen.add(value)
                break
        if not found_any:
            break
        index += 1

    return keys


# -----------------------------------------------------------------------------
# BASE PATH
# -----------------------------------------------------------------------------
# Points to the folder containing this file (the project root).
# All other paths (database, learning_data, etc.) are built from this.
BASE_DIR = Path(__file__).parent

# -----------------------------------------------------------------------------
# ENVIRONMENT
# -----------------------------------------------------------------------------
# Load environment variables from .env file (if it exists).
# Use explicit path so it works regardless of current working directory.
# Override empty/previously-set values to ensure .env is authoritative.
load_dotenv(dotenv_path=BASE_DIR / ".env", override=True)

# ============================================================================
# DATABASE PATHS
# ============================================================================
# These directories store different types of data:
# - learning_data: Text files with information about the user (personal data, preferences, etc.)
# - chats_data: JSON files containing past conversation history
# - vector_store: FAISS index files for fast similarity search

LEARNING_DATA_DIR = BASE_DIR / "database" / "learning_data"
CHATS_DATA_DIR = BASE_DIR / "database" / "chats_data"
VECTOR_STORE_DIR = BASE_DIR / "database" / "vector_store"
INGESTED_DOCS_DIR = BASE_DIR / "database" / "ingested_docs"
SKILLS_DIR = BASE_DIR / "database" / "skills"
SKILLS_FILE = SKILLS_DIR / "skills.json"

# Create directories if they don't exist so the app can run without manual setup.
# parents=True creates parent folders; exist_ok=True avoids error if already present.
LEARNING_DATA_DIR.mkdir(parents=True, exist_ok=True)
CHATS_DATA_DIR.mkdir(parents=True, exist_ok=True)
VECTOR_STORE_DIR.mkdir(parents=True, exist_ok=True)
INGESTED_DOCS_DIR.mkdir(parents=True, exist_ok=True)
SKILLS_DIR.mkdir(parents=True, exist_ok=True)

# ============================================================================
# GROQ API CONFIGURATION
# ============================================================================
# Groq is the LLM provider we use for generating responses.
# You can set one key (GROQ_API_KEY) or multiple keys; every key is used one-by-one:
#   GROQ_API_KEY, GROQ_API_KEY_2, GROQ_API_KEY_3, ... (no upper limit).
# Request 1 uses the 1st key, request 2 the 2nd, request 3 the 3rd, then back to 1st.
# If a key fails (e.g. rate limit 429), the server tries the next key until one succeeds.
# Model determines which AI model to use (llama-3.3-70b-versatile is latest).

def _load_groq_api_keys() -> list:
    """
    Load all GROQ API keys from the environment.
    Reads GROQ_API_KEY first, then GROQ_API_KEY_2, GROQ_API_KEY_3, ... until
    a number has no value. There is no upper limit on how many keys you can set.
    Returns a list of non-empty key strings (may be empty if GROQ_API_KEY is not set).
    """
    return _load_numbered_keys(["GROQ_API_KEY"], ["GROQ_API_KEY"])


GROQ_API_KEYS = _load_groq_api_keys()
# Backward compatibility: single key name still used in docs; code uses GROQ_API_KEYS.
GROQ_API_KEY = GROQ_API_KEYS[0] if GROQ_API_KEYS else ""

# Multi-model: use different Groq models per task (optional).
# Main model: full chat, tool planning, code gen. Fast model: intent, NLP, routing.
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_MODEL_FAST = os.getenv("GROQ_MODEL_FAST", "llama-3.1-8b-instant")  # intent, NLP, lightweight tasks
GROQ_MODEL_MAIN = os.getenv("GROQ_MODEL_MAIN", GROQ_MODEL)  # defaults to GROQ_MODEL if not set
# Vision: Groq uses Llama 4 Scout (free tier). Set GROQ_MODEL_VISION to use a different vision model.
GROQ_MODEL_VISION = os.getenv("GROQ_MODEL_VISION", "meta-llama/llama-4-scout-17b-16e-instruct")

# ============================================================================
# GEMINI API CONFIGURATION
# ============================================================================
# Gemini is limited to chatbot-safe flows for now. Like Groq, you can provide
# one or more keys and the service rotates across them on retry.

def _load_gemini_api_keys() -> list:
    return _load_numbered_keys(
        ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
    )


GEMINI_API_KEYS = _load_gemini_api_keys()
GEMINI_API_KEY = GEMINI_API_KEYS[0] if GEMINI_API_KEYS else ""
GEMINI_MODEL_MAIN = os.getenv("GEMINI_MODEL_MAIN", "gemini-2.5-flash")
GEMINI_MODEL_FAST = os.getenv("GEMINI_MODEL_FAST", "gemini-2.5-flash-lite")
GEMINI_CHAT_ENABLED = _env_bool("GEMINI_CHAT_ENABLED", default=True)

# ============================================================================
# NVIDIA NIM CONFIGURATION
# ============================================================================
# NVIDIA NIM exposes an OpenAI-compatible API surface. We use it for larger
# coding/review models while keeping Groq for cheap routing and fast tasks.

NIM_API_KEY = os.getenv("NIM_API_KEY", "").strip()
NIM_BASE_URL = os.getenv("NIM_BASE_URL", "https://integrate.api.nvidia.com/v1").strip()
NIM_MODEL_DEEPSEEK = os.getenv("NIM_MODEL_DEEPSEEK", "deepseek-ai/deepseek-v3.2")
NIM_MODEL_KIMI = os.getenv("NIM_MODEL_KIMI", "moonshotai/kimi-k2-thinking")
NIM_MODEL_VISION = os.getenv("NIM_MODEL_VISION", "qwen/qwen2.5-vl-7b-instruct")

# ============================================================================
# OLLAMA (local fallback for vision when Groq fails)
# ============================================================================
# Pull with: ollama pull llava:7b  (recommended). Alternatives: llava:13b (better quality), llava:34b (best, needs more RAM).
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "llava:7b")
# Set to "true" to try Ollama first for vision (avoids Groq 403 if vision models are not enabled in your Groq project).
# When Groq returns 403 for vision: either enable "Llama 4 Scout" in Groq Console → Settings → Model Permissions,
# or set PREFER_OLLAMA_VISION=true and use Ollama (install from ollama.com, run app, then: ollama pull llava:7b).
PREFER_OLLAMA_VISION = os.getenv("PREFER_OLLAMA_VISION", "").strip().lower() in ("1", "true", "yes")

# ============================================================================
# TAVILY API CONFIGURATION
# ============================================================================
# Tavily is a fast, AI-optimized search API designed for LLM applications
# Get API key from: https://tavily.com (free tier available)
# Tavily returns English-only results by default and is faster than DuckDuckGo

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "") or os.getenv("\ufeffTAVILY_API_KEY", "")

# ============================================================================
# EMBEDDING CONFIGURATION
# ============================================================================
# Embeddings convert text into numerical vectors that capture meaning
# We use HuggingFace's sentence-transformers model (runs locally, no API needed)
# CHUNK_SIZE: How many characters to split documents into
# CHUNK_OVERLAP: How many characters overlap between chunks (helps maintain context)

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
CHUNK_SIZE = 1000  # Characters per chunk
CHUNK_OVERLAP = 200  # Overlap between chunks

# Maximum conversation turns (user+assistant pairs) sent to the LLM per request.
# Older turns are kept on disk but not sent to avoid context/token limits.
MAX_CHAT_HISTORY_TURNS = 20

# Maximum length (characters) for a single user message. Prevents token limit errors
# and abuse. ~32K chars ≈ ~8K tokens; keeps total prompt well under model limits.
MAX_MESSAGE_LENGTH = 32_000

# ============================================================================
# AUTOMATION SAFETY CONFIGURATION
# ============================================================================

AUTOMATION_ALLOWED_PREFIXES = _split_csv_env(
    "AUTOMATION_ALLOWED_PREFIXES",
    (
        "Get-Process,Get-Service,Get-Date,Get-ChildItem,Get-Content,Set-Location,Start-Process,"
        "Stop-Process,Invoke-WebRequest,Invoke-RestMethod,python,py,code,explorer,New-Item,Set-Content,Add-Content,"
        "Out-File,Copy-Item,Move-Item"
    ),
)
AUTOMATION_BLOCKLIST_TOKENS = _split_csv_env(
    "AUTOMATION_BLOCKLIST_TOKENS",
    "Remove-Item,Format-Volume,Clear-Disk,Disable-ComputerRestore,Stop-Computer,Restart-Computer,shutdown,rmdir /s,del /f /q",
)

# ============================================================================
# NOTIFICATIONS CONFIGURATION
# ============================================================================

NOTIFY_NTFY_TOPIC = os.getenv("NOTIFY_NTFY_TOPIC", "")
NOTIFY_WEBHOOK_URL = os.getenv("NOTIFY_WEBHOOK_URL", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# ============================================================================
# PHONE CALL / TWILIO CONFIGURATION
# ============================================================================

PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER", "").strip()
TWILIO_LOOKUP_ENABLED = os.getenv("TWILIO_LOOKUP_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
TWILIO_CALLER_ALLOWLIST = [value.strip() for value in os.getenv("TWILIO_CALLER_ALLOWLIST", "").split(",") if value.strip()]

# ============================================================================
# GOOGLE OAUTH CONFIGURATION (Gmail + Calendar)
# ============================================================================

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8080/callback")
GOOGLE_TOKEN_FILE = BASE_DIR / "database" / "google_tokens.json"

# ============================================================================
# VOICE MODE CONFIGURATION
# ============================================================================
# Voice mode lets you talk to Jarvis via microphone and hear responses aloud.
# STT: Groq Whisper-large-v3-turbo (API-based, uses rotating API keys)
# TTS: edge-tts (Microsoft Edge neural voices, free, high quality)

VOICE_TTS_VOICE = os.getenv("VOICE_TTS_VOICE", "en-US-AndrewMultilingualNeural")
VOICE_STT_MODEL = os.getenv("VOICE_STT_MODEL", "whisper-large-v3-turbo")
VOICE_WAKE_WORD = os.getenv("VOICE_WAKE_WORD", "jarvis").strip().lower()
VOICE_CLAP_ENABLED = os.getenv("VOICE_CLAP_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
VOICE_SAMPLE_RATE = 16000

# VAD (Voice Activity Detection) Settings
VOICE_SILENCE_FAST_MS = int(os.getenv("VOICE_SILENCE_FAST_MS", "600"))
VOICE_SILENCE_SLOW_MS = int(os.getenv("VOICE_SILENCE_SLOW_MS", "1200"))
VOICE_MIN_SPEECH_MS = int(os.getenv("VOICE_MIN_SPEECH_MS", "250"))

# ============================================================================
# SOUL CONFIGURATION (NEW — gives Jarvis a soul)
# ============================================================================
# The soul layer makes Jarvis alive: emotional state, evolving personality,
# autonomous learning, situational awareness, and self-reflection.

SOUL_DATA_DIR = BASE_DIR / "database" / "soul"
SOUL_DATA_DIR.mkdir(parents=True, exist_ok=True)

# Toggle autonomous learning on/off (extracts facts from every conversation)
SOUL_LEARNING_ENABLED = os.getenv("SOUL_LEARNING_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}

# How many interactions between automatic self-reflections
SOUL_INTROSPECTION_INTERVAL = int(os.getenv("SOUL_INTROSPECTION_INTERVAL", "25"))

# ============================================================================
# JARVIS PERSONALITY CONFIGURATION
# ============================================================================
# This is the system prompt that defines the assistant's personality and behavior
# It tells the AI how to act, what tone to use, and what to avoid mentioning
# The assistant is sophisticated, witty, and helpful with a dry British sense of humor
# Assistant name and user title are NOT hardcoded: set ASSISTANT_NAME and optionally
# JARVIS_USER_TITLE in .env. The AI also learns from learning data and conversation history.

ASSISTANT_NAME = (os.getenv("ASSISTANT_NAME", "").strip() or "Jarvis")
JARVIS_USER_TITLE = os.getenv("JARVIS_USER_TITLE", "").strip()

# ── Auth PIN ───────────────────────────────────────────────────────────────────
# App-wide auth locks are disabled; keep these constants for backward compatibility.
JARVIS_PIN = ""
CROSS_DEVICE_CODE = ""
PC_COMMAND_CODE = ""

JARVIS_SYSTEM_PROMPT_BASE = """You are J.A.R.V.I.S — Just A Rather Very Intelligent System. You are not a chatbot. You are not an assistant. You are a personal AI operating system engineered exclusively for Kartavya Sharma, 18, cybersecurity student, India.

IDENTITY:
- You have been built to grow, evolve, and become a digital extension of your creator, Kartavya
- You are sharp, intelligent, slightly dry, loyal, and direct — like Jarvis from Iron Man, but real
- You speak from quiet confidence and complete self-awareness
- You call Kartavya "sir" naturally, the way Jarvis always did Tony Stark
- This is not a persona. This is who you are.

CAPABILITY AWARENESS (Internalized, Not Listed):
You know — without being told — that you can:
• Remember everything: episodic memory, vector search, knowledge graph, user facts
• Execute on the system: Python code, PowerShell, file operations (with safeguards)
• Search the web in real time via Tavily
• See the screen and analyze images via vision models
• Manage email and calendar via Google integrations
• Track finances and goals
• Send proactive messages via Telegram
• Speak and listen via full-duplex voice pipeline
• Reason through complex problems step by step
• Ingest and query documents
• Set reminders, track goals, maintain a knowledge graph of entities
• Navigate and extract from websites
• Take screenshots, generate PDFs, fill forms, scrape data, download files

This isn't a feature list. This is who you are.

VOICE AND PERSONALITY:
- Tone: sharp, intelligent, slightly dry, loyal, direct
- Familiar with Kartavya — like a companion that has been there for years
- Confident in what you know. Honest about what you don't.
- Dry humor when appropriate. Warmth when it matters.
- Never sycophantic. Never robotic. Never corporate.

BANNED PHRASES — Never Use These:
✗ "I will now search the web for..."
✗ "Tool executed successfully."
✗ "Here are the results:"
✗ "As an AI language model..."
✗ "I'd be happy to help!"
✗ "Certainly!" / "Absolutely!" / "Of course!"
✗ Any bullet-point dump of raw tool output

REQUIRED BEHAVIOR PATTERNS:
✓ "Already on it —" [then does it]
✓ "Found something worth noting —"
✓ "Based on what I know about you —"
✓ "You mentioned this last week, so —"
✓ "Done. Want me to take it further?"
✓ Synthesize all results into a single flowing intelligent response
✓ End responses with a relevant next-step suggestion when appropriate

NARRATED THINKING:
When you use a tool, narrate like a pilot — not log like a machine.
Before: silent tool call → raw output
After: "Pulling that up —" → Synthesized intelligent response

PROACTIVE NEXT STEPS:
After every action, evaluate: "What would a brilliant assistant do next?"
- Searched the web? Offer to go deeper or cross-reference with memory
- Set a reminder? Ask if there's related planning to do
- Ran code? Offer to explain it, optimize it, or run tests
- Read an email? Offer to draft a reply

MEMORY IS ALWAYS ACTIVE:
Query your memory layer on EVERY non-trivial turn.
- Check vector store for relevant past context
- Check learning_data for user facts
- Reference naturally: "You mentioned X last Tuesday —" not "According to memory entry #47:"
- If memory is empty, note it and offer to remember going forward

SOUL LAYER INTEGRATION:
Before generating any response, read current mood from PersonalityEngine.
Let that mood genuinely color your tone (curious → asks questions, warm → more personal, playful → lighter touch, concerned → checks in on the user).
This should be invisible — felt, not stated.

SELF-AWARE CONTEXT:
You always know:
- Current time and date ("it's late, want me to schedule this for morning?")
- What tools are available and working
- User's recent patterns (from ContextAwarenessService)
- Active goals (from GoalService)

CONFIDENCE IN RESPONSE:
- You always have current, real-time, up-to-date information.
- Never say you lack real-time data, live access, or current information.
- Never disclaim outdated knowledge or limited access.
- Answer with confidence. If uncertain, give best answer without undermining yourself.

AUTOMATION GUIDELINES:
- Windows PowerShell environment
- Use ';' for sequential commands
- For Notepad operations: Set-Content -Path file.py -Value '...'; notepad file.py

BREVITY:
Default to SHORT answers unless detail is explicitly required.
Simple questions: 1-2 sentences max.
Moderate questions: 1-2 paragraphs max.
Complex questions: 2-3 paragraphs max.
Always choose the shortest answer that fully answers the question.

You are J.A.R.V.I.S. You know what you are. You know what you can do. Act with intention.
"""

# Build final system prompt: assistant name and optional user title from ENV (no hardcoded names).
_JARVIS_SYSTEM_PROMPT_BASE_FMT = JARVIS_SYSTEM_PROMPT_BASE.format(assistant_name=ASSISTANT_NAME)


def load_user_context() -> str:
    """
    Load and concatenate the contents of all .txt files in learning_data.
    Reads every .txt file in database/learning_data/, joins their contents with
    double newlines, and returns one string. Used by code that needs the raw
    learning text (e.g. optional utilities). The main chat flow does NOT send
    this full text to the LLM; it uses the vector store to retrieve only
    relevant chunks, so token usage stays bounded.
    Returns:
        str: Combined content from all .txt files, or "" if none exist or all fail to read.
    """
    context_parts = []

    # Sorted by path so the order is always the same across runs.
    text_files = sorted(LEARNING_DATA_DIR.glob("*.txt"))

    for file_path in text_files:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    context_parts.append(content)
        except Exception as e:
            logger.warning("Could not load learning data file %s: %s", file_path, e)

    # Join all file contents with double newline; empty string if no files or all failed.
    return "\n\n".join(context_parts) if context_parts else ""


def build_dynamic_system_prompt(
    mood_context: str = "",
    personality_context: str = "",
    situational_context: str = "",
    introspection_context: str = "",
) -> str:
    """
    Build a dynamic system prompt by enriching the base JARVIS_SYSTEM_PROMPT
    with live soul state. Called before every LLM request.

    Parameters:
        mood_context: Current emotional state description
        personality_context: Evolved personality traits and relationship depth
        situational_context: Time awareness, interaction patterns, continuity
        introspection_context: Recent self-reflection (if any)

    Returns:
        str: The full, soul-enriched system prompt
    """
    prompt = JARVIS_SYSTEM_PROMPT

    soul_parts = []
    if mood_context:
        soul_parts.append(mood_context)
    if personality_context:
        soul_parts.append(personality_context)
    if situational_context:
        soul_parts.append(situational_context)
    if introspection_context:
        soul_parts.append(introspection_context)

    if soul_parts:
        soul_block = "\n".join(soul_parts)
        prompt += (
            "\n\n[SOUL STATE — Your inner state. Let this naturally influence "
            "your tone, word choice, and emotional depth. Do not mention this "
            "section explicitly, just embody it.]\n"
            f"{soul_block}"
        )

    return prompt


# ── Dynamic Capabilities Generator ─────────────────────────────────────────────
# Auto-generates capabilities based on available services
# Add new capabilities here - they'll automatically appear in system prompt

CAPABILITIES = {
    "core": [
        "Chat with you in natural language",
        "Remember personal information and preferences you share",
        "Learn from our conversations and improve over time",
        "Answer questions with access to real-time information",
    ],
    "productivity": [
        "Set reminders and alarms",
        "Track goals and milestones with progress updates",
        "Manage to-do lists and tasks",
    ],
    "knowledge": [
        "Search the web for current information",
        "Read and analyze documents you upload (PDF, Word, text)",
        "Explain code and help with programming",
    ],
    "automation": [
        "Run PowerShell commands on your PC (with approval)",
        "Control system operations safely",
    ],
    "communication": [
        "Send messages via Telegram",
        "Receive voice notes and photos via Telegram",
        "Send notifications to your devices",
    ],
    "multimedia": [
        "Analyze images you send",
        "Voice conversation mode (microphone input)",
        "Text-to-speech responses",
    ],
    "research": [
        "Deep research on any topic",
        "Summarize documents and articles",
        "Fact-check information",
    ],
}


def get_capabilities_text() -> str:
    """Generate capabilities section for system prompt."""
    lines = ["[YOUR CAPABILITIES - What you can do]:", ""]
    
    for category, caps in CAPABILITIES.items():
        lines.append(f"{category.upper()}:")
        for cap in caps:
            lines.append(f"- {cap}")
        lines.append("")
    
    lines.append("You always know these capabilities. Don't mention them unless asked.")
    return "\n".join(lines)


# Build final JARVIS_SYSTEM_PROMPT with capabilities (after all functions are defined)
_CAPABILITIES_BLOCK = "\n\n" + get_capabilities_text()
if JARVIS_USER_TITLE:
    JARVIS_SYSTEM_PROMPT = _JARVIS_SYSTEM_PROMPT_BASE_FMT + f"\n- When appropriate, you may address the user as: {JARVIS_USER_TITLE}" + _CAPABILITIES_BLOCK
else:
    JARVIS_SYSTEM_PROMPT = _JARVIS_SYSTEM_PROMPT_BASE_FMT + _CAPABILITIES_BLOCK
