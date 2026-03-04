# J.A.R.V.I.S Project Context

> **Just A Rather Very Intelligent System** - A local-first personal AI assistant

## Project Overview

**Creator:** Kartavya Sharma (18, India, Cybersecurity student)  
**Type:** Personal AI assistant with long-term memory, personality, voice, and autonomy  
**Status:** Active Development (Tier 1 Complete, Tier 2-10 In Progress)  
**License:** MIT  

**Long-term Goal:** An Iron Man-style AI operating system that acts as a digital extension of its creator.

---

## Architecture

### High-Level Flow
```
Frontend (React) → FastAPI → LangGraph Agents → Services → Soul Layer → Storage
```

### Tech Stack

| Layer | Technology |
|-------|------------|
| **Backend** | FastAPI (Python) |
| **Frontend** | React + TypeScript + Vite + Tailwind CSS |
| **LLM Provider** | Groq (Llama 3.3 70B, Llama 3.1 8B, Llama 4 Scout) |
| **Agent Framework** | LangChain + LangGraph |
| **Vector DB** | FAISS + sentence-transformers (all-MiniLM-L6-v2) |
| **STT** | Groq Whisper API |
| **TTS** | edge-tts (Microsoft Edge voices) |
| **Search** | Tavily API |
| **Knowledge Graph** | NetworkX |
| **Vision (Local)** | Ollama + LLaVA |
| **Auth** | SHA-256 PIN-based |

---

## Core Capabilities

### Chat & Conversations
- Multi-turn conversations with streaming responses
- Real-time mode with web search (Tavily)
- Conversation history with device isolation
- Export functionality
- Markdown rendering

### Memory System
- **Long-term Memory:** Episodic storage of all conversations
- **Vector Store:** FAISS for semantic search
- **Learning Data:** Text files with user preferences and facts
- **Self-Learning:** Automatic fact extraction from conversations
- **Knowledge Graph:** Entity-relationship graph using NetworkX

### Soul Layer (Personality System)
- **Mood Tracking:** curious, playful, neutral, warm, concerned
- **Personality Engine:** Evolving traits (wit, formality, warmth, curiosity, confidence)
- **Introspection:** Self-reflection every N interactions
- **Context Awareness:** Time-based, topic-based, frequency-based patterns
- **Proactive Nudges:** Reminders, goal checks, morning reports

### Voice System
- **Wake Word Detection:** Configurable (default: "jarvis")
- **Speech-to-Text:** Groq Whisper API
- **Text-to-Speech:** edge-tts with multiple voices
- **Live Call Mode:** Full-duplex voice with interruption support
- **VAD:** Silero Voice Activity Detection

### Tools & Automation
- File operations (read, write, list)
- Python code execution
- PowerShell automation (with allowlist/blocklist)
- Web search (Tavily)
- Document ingestion (PDF, DOCX, CSV, images)
- Image analysis (Groq + Ollama fallback)
- Screen capture and analysis
- Reminders and goals
- Finance tracking
- Fact verification

### Integrations
- **Telegram:** Bot + notifications (text, voice, images)
- **Google:** Gmail + Calendar connectors (OAuth2)
- **Notifications:** NTFY, webhook support

---

## Project Structure

```
Jarvis - Main/
├── app/
│   ├── main.py                 # FastAPI entry point
│   ├── models.py               # Pydantic models
│   ├── agents/                 # LangGraph agent nodes
│   │   ├── nodes.py
│   │   └── state.py
│   ├── services/              # Business logic
│   │   ├── chat_service.py
│   │   ├── agent_service.py
│   │   ├── groq_service.py
│   │   ├── voice_service.py
│   │   ├── memory_service.py
│   │   ├── personality_engine.py
│   │   ├── self_learning_service.py
│   │   ├── introspection_service.py
│   │   ├── proactive_service.py
│   │   ├── reminder_service.py
│   │   ├── goal_service.py
│   │   ├── finance_service.py
│   │   ├── telegram_service.py
│   │   ├── telegram_bot_service.py
│   │   ├── vector_store.py
│   │   ├── long_term_memory.py
│   │   ├── graph_service.py
│   │   ├── vision_service.py
│   │   ├── screen_service.py
│   │   ├── tts_service.py
│   │   ├── vad_service.py
│   │   └── ... (40+ services)
│   ├── tools/                 # Tool definitions
│   │   ├── base.py
│   │   ├── core_tools.py
│   │   ├── finance_tools.py
│   │   ├── google_tools.py
│   │   ├── email_tools.py
│   │   └── utility_tools.py
│   ├── connectors/            # External service connectors
│   │   ├── base.py
│   │   ├── auth.py
│   │   ├── registry.py
│   │   ├── finance_connector.py
│   │   └── examples/
│   │       └── google_connectors.py
│   └── utils/
│       ├── retry.py
│       └── time_info.py
├── new frontend/              # React + Vite frontend
│   ├── src/
│   │   ├── app/
│   │   │   ├── App.tsx
│   │   │   ├── routes.tsx
│   │   │   ├── pages/
│   │   │   │   ├── Chat.tsx
│   │   │   │   ├── Activity.tsx
│   │   │   │   ├── Finance.tsx
│   │   │   │   ├── Monitoring.tsx
│   │   │   │   ├── Settings.tsx
│   │   │   │   └── Login.tsx
│   │   │   └── components/
│   │   │       ├── ui/        # shadcn/ui components
│   │   │       └── widgets/
│   │   ├── lib/
│   │   │   ├── api.ts
│   │   │   └── auth.tsx
│   │   └── styles/
│   ├── package.json
│   └── vite.config.ts
├── database/                  # File-based persistence
│   ├── chats_data/           # Conversation history
│   ├── learning_data/      # User facts/preferences
│   ├── vector_store/         # FAISS index
│   ├── ingested_docs/        # Processed documents
│   ├── skills/               # Automation skills
│   ├── soul/                 # Soul state data
│   ├── reminders.json
│   ├── settings.json
│   └── usage_stats.json
├── android-jarvis-client/     # Kotlin/Jetpack Compose app
├── docs/
│   ├── GOOGLE_CONNECTORS_USAGE.md
│   └── STT_TESTING.md
├── plans/
│   ├── pla.md                # Autonomy plan
│   ├── llm_tools_integration.md
│   └── screen_awrs.md
├── memory/
│   └── PRD.md                # Android client PRD
├── config.py                 # Central configuration
├── requirements.txt          # Python dependencies
├── README.md
├── ROADMAP.md                # Complete system roadmap
├── prompt.txt                # Figma UI specification
├── start.ps1                 # Windows startup script
└── .env                      # Environment variables (not in git)
```

---

## Key Configuration (config.py)

### Environment Variables (.env)
```bash
# Required
GROQ_API_KEY=your_groq_key
GROQ_MODEL=llama-3.3-70b-versatile

# Optional - Multiple keys for rotation
GROQ_API_KEY_2=...
GROQ_API_KEY_3=...

# Search
TAVILY_API_KEY=your_tavily_key

# Telegram
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...

# Google OAuth
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...

# Voice
VOICE_TTS_VOICE=en-US-AndrewMultilingualNeural
VOICE_STT_MODEL=whisper-large-v3-turbo
VOICE_WAKE_WORD=jarvis

# Auth
JARVIS_PIN=1234                    # PIN protection
CROSS_DEVICE_CODE=secret          # Cross-device unlock
PC_COMMAND_CODE=cmdcode           # Mobile→PC command auth

# Personality
ASSISTANT_NAME=Jarvis
JARVIS_USER_TITLE=Sir              # Optional

# Soul
SOUL_LEARNING_ENABLED=true
SOUL_INTROSPECTION_INTERVAL=25
```

### API Keys Rotation
- Supports unlimited GROQ_API_KEY_N keys
- Automatic rotation on 429 rate limit
- Falls back to next key until success

---

## Multi-Agent System (LangGraph)

### Agent Nodes
1. **Supervisor** - Routes to appropriate agent
2. **Chat** - General conversation
3. **Automation** - PC control and scripts
4. **Tools** - File operations, search
5. **Research** - Deep research with web search
6. **Reasoning** - Chain-of-thought analysis
7. **Code** - Python execution

### Routing Flow
```
User Input → Supervisor → Select Agent → Execute → Return Result
```

---

## Soul System Details

### Mood System
Tracks emotional states that influence responses:
- `curious` - Exploring, asking questions
- `playful` - Light-hearted, humorous
- `neutral` - Standard responses
- `warm` - Friendly, supportive
- `concerned` - User seems stressed

### Personality Traits (0-100 scale)
- `wit` - Dry British humor
- `formality` - Professional vs casual
- `warmth` - Friendly tone
- `curiosity` - Interest in user's life
- `confidence` - Self-assurance in responses
- `protectiveness` - Looking out for user

### Self-Learning
Automatically extracts and stores:
- User preferences (food, music, etc.)
- Habits and routines
- Important dates
- Goals and aspirations
- Relationships
- Any facts mentioned in conversation

### Introspection
Periodic self-reflection every 25 interactions:
- Analyzes conversation patterns
- Tracks personality evolution
- Generates growth insights
- Stores in soul/reflections/

---

## Security Features

### Authentication
- **PIN Protection:** SHA-256 hashed, 30-day cookie
- **Cross-Device Code:** Separate code for viewing other devices' chats
- **PC Command Code:** Mobile authorization for server-side tasks

### Automation Safety
- **Allowlist:** Only approved PowerShell commands
- **Blocklist:** Destructive commands blocked
- **Confirmation:** High-risk actions require approval

### CORS
- Configurable origins via `CORS_EXTRA_ORIGINS`
- Default: localhost:8000, localhost:3000

---

## Voice System Pipeline

```
Mic → VAD (Silero) → STT (Groq Whisper) → Jarvis → TTS (edge-tts) → Speaker
```

### VAD Settings
- `VOICE_SILENCE_FAST_MS=600` - Fast stop detection
- `VOICE_SILENCE_SLOW_MS=1200` - Slow stop detection
- `VOICE_MIN_SPEECH_MS=250` - Minimum speech duration

### Live Call Features
- Full-duplex audio streaming
- Interruption support (stops TTS on new speech)
- Real-time transcripts
- Silence detection
- Visual state indicators (Listening/Thinking/Speaking)

---

## Document Ingestion (RAG)

Supported Formats:
- **PDF** - text and scanned (OCR via pytesseract)
- **DOCX** - Word documents
- **CSV** - Structured data
- **Images** - Vision API extracts text
- **Plain Text** - Direct ingestion

Processing:
1. Load document
2. Extract text (OCR if needed)
3. Chunk with overlap (1000 chars, 200 overlap)
4. Embed using sentence-transformers
5. Store in FAISS vector store
6. Index in knowledge graph

---

## Development Roadmap (20 Tiers)

### ✅ Tier 1 — Foundation (Complete)
- Long-term memory
- Reasoning engine
- Goal tracking
- Fact verification
- Cost control

### ✅ Tier 2 — Senses + Messaging (Complete)
- Telegram bot (2-way)
- Document intelligence
- Screen awareness
- Voice notes
- Proactive intelligence

### ✅ Tier 3 — Integrations (Complete)
- Email integration (Gmail)
- Calendar
- Finance tracking
- API Connector Framework

### 🔄 Tier 4 — Automation (In Progress)
- Trigger engine
- Browser automation (Playwright)
- Workflow builder
- Smart home control

### ⏳ Tier 5 — Developer Brain
- Codebase indexing
- Repo understanding
- Live code review
- Automated testing
- Overnight self-improvement

### ⏳ Tier 6 — Platform Expansion
- Desktop app (Tauri/Electron)
- Mobile app (Android WIP)
- Phone call support
- Global hotkeys

### ⏳ Tier 7 — Social Intelligence
- Multi-user architecture
- Contact intelligence graph
- Meeting assistant
- Emotional intelligence
- Social media manager

### ⏳ Tier 8 — Knowledge Dominance
- Personal knowledge base (Second Brain)
- Multi-source RAG
- News intelligence
- Learning path generator
- Autonomous research agent

### ⏳ Tier 9 — Trust
- Encryption
- Secure key management
- Audit logging
- Backup rotation
- Safe code rollout

### ⏳ Tier 10 — Productivity Hub (MCP Integrations)
- Notion MCP
- GitHub MCP
- Slack MCP
- Linear MCP
- Todoist MCP

### ⏳ Tier 11 — Life OS
- Zomato/Food delivery MCP
- Google Maps MCP
- Amazon/Shopping MCP
- Advanced calendar scheduling
- Local services MCP

### ⏳ Tier 12 — Health & Wellness
- Health Connect / Apple Health
- MacroFactor / Nutrition tracking
- Strava / Google Fit
- Sleep tracking & analysis
- Mental wellness MCP

### ⏳ Tier 13 — Entertainment
- Spotify MCP
- YouTube MCP
- Podcast MCP
- TV/Movie streaming
- Gaming MCP (Steam/Twitch)

### ⏳ Tier 14 — Finance & Shopping
- Banking MCP (Plaid)
- Investment tracking
- Expense automation
- Price comparison engine

### ⏳ Tier 15 — Communication
- WhatsApp MCP
- Discord MCP
- Email enhancement
- SMS/MMS integration
- Unified inbox

### ⏳ Tier 16 — Data Intelligence
- Data visualization engine
- Analytics & insights
- Business intelligence
- Data export & reporting

### ⏳ Tier 17 — Autonomy
- Autonomous agent framework
- Proactive suggestions
- Autonomous workflows
- Self-healing systems

### ⏳ Tier 18 — Advanced AI
- Multimodal mastery
- Multi-agent architecture
- Long-context processing
- Reasoning & planning engine
- Personal AI fine-tuning

### ⏳ Tier 19 — Personality & Soul
- Advanced personality engine
- Companion mode
- Memory palace
- Creative partnership
- Ethical AI companion

### ⏳ Tier 20 — Transcendence 2.0
- Digital twin
- Universal API
- Continuous learning system
- Multi-device consciousness
- Future-proof architecture

---

## Android Client

**Tech Stack:** Kotlin, Jetpack Compose, Material 3, Hilt, Room, Retrofit, Ktor WebSockets

**Features:**
- PIN + Biometric authentication
- Real-time chat with streaming
- Voice mode with Porcupine wake word
- Offline message queueing
- Soul state monitoring
- Dark glassmorphism UI

**Status:** Phase 1 Complete (33 Kotlin files), needs testing on physical device

---

## Frontend Design

### Design System 
- **Theme:** Dark glassmorphism
- **Background:** Near-black (#050510)
- **Primary:** Purple (#7C6AEF) with glow
- **Secondary:** Teal (#4ECDC4)
- **Font:** Poppins (300/400/500/600/700)
- **Border Radius:** 16px (large), 10px (medium), 6px (small)

### Pages
1. **PIN Lock** - Authentication screen
2. **Chat** - Main conversation interface
3. **Activity** - Soul state, usage stats, reminders, goals
4. **Finance** - Expense tracking
5. **Monitoring** - System health
6. **Settings** - Configuration panel

### Key UI Components
- GlassCard - Frosted glass panels
- MarkdownText - Rich text rendering
- VoiceVisualizer - Audio waveform
- KnowledgeGraph - Interactive graph visualization
- LiveCallOverlay - Full-screen voice call

---

## Cost Control

### Token Tracking
- Per-model usage tracking
- Daily and monthly limits
- Automatic model downgrade on limit
- Usage stats in Activity tab

### Model Selection
- **Primary:** Llama 3.3 70B (full chat, complex tasks)
- **Fast:** Llama 3.1 8B (intent, routing, simple tasks)
- **Vision:** Llama 4 Scout (image analysis)

---

## Running the Project

### Backend
```bash
# Setup
python -m venv .venv
.venv\Scripts\activate  # Windows
pip install -r requirements.txt

# Create .env file with required keys

# Run
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
# OR
./start.ps1  # Windows
```

### Frontend
```bash
cd "new frontend"
npm install
npm run dev
```

### Access
- API: http://localhost:8000
- Docs: http://localhost:8000/docs
- Frontend: http://localhost:5173 (dev) or http://localhost:8000 (built)

---

## Key Design Principles

1. **Soul Layer Always Influences Responses** - Mood, personality, and context shape every interaction
2. **Minimize Unnecessary LLM Calls** - Smart routing to reduce costs
3. **Streaming Responses Preferred** - Better UX, lower latency
4. **Cost Efficiency Matters** - Track usage, downgrade models, cache results
5. **System Remains Runnable Locally** - No external dependencies for core features
6. **Modular Architecture** - Services are swappable, testable
7. **Production-Quality Code** - Type hints, error handling, logging

---

## Important Files for Development

| File | Purpose |
|------|---------|
| `config.py` | All configuration, env vars, system prompt |
| `app/main.py` | FastAPI app, service initialization, endpoints |
| `app/services/` | Business logic (40+ services) |
| `app/agents/nodes.py` | LangGraph agent definitions |
| `app/tools/core_tools.py` | Tool definitions |
| `prompt.txt` | Complete UI specification (Figma style) |
| `ROADMAP.md` | Full system roadmap and philosophy |
| `plans/pla.md` | Autonomy plan details |

---

## Notes for AI Assistants

When working on this codebase:

1. **Preserve existing patterns** - Follow established service architecture
2. **Maintain modularity** - New features should be self-contained services
3. **Update context** - If adding features, update this file
4. **Test thoroughly** - Run the actual server to verify changes
5. **Consider the Soul** - Any user-facing changes should respect mood/personality
6. **Cost-conscious** - Prefer cheaper models for simple tasks
7. **Security-aware** - Never hardcode secrets, respect allowlists

The codebase represents a living system that grows with its creator. Treat it with care and intention.
