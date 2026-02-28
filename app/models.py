from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional


class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=32_000)
    session_id : Optional[str] = None
    tts: bool = False

class ChatResponse(BaseModel):
    response : str
    session_id: str

class ChatHistory(BaseModel):
    messages : List[ChatMessage]
    session_id: str


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)


class AutomationRequest(BaseModel):
    command: str = Field(..., min_length=1, max_length=8000)
    approved: bool = False
    timeout_seconds: int = Field(default=120, ge=1, le=900)
    notify_on_complete: bool = False


class AutomationResponse(BaseModel):
    status: str
    reason: str = ""
    output: str = ""
    error: str = ""
    return_code: Optional[int] = None
    notified_channels: List[str] = Field(default_factory=list)


class NotificationRequest(BaseModel):
    title: str = Field(default="Jarvis")
    message: str = Field(..., min_length=1, max_length=2000)


class NotificationResponse(BaseModel):
    title: str
    message: str
    channels: List[str]


class SkillItem(BaseModel):
    name: str
    description: str = ""
    command_template: str
    tags: List[str] = Field(default_factory=list)
    created_at: Optional[str] = None
    last_used_at: Optional[str] = None
    use_count: Optional[int] = 0


class AgentRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=32_000)
    session_id: Optional[str] = None
    approved: bool = False
    timeout_seconds: int = Field(default=180, ge=1, le=900)
    notify_on_complete: bool = False
    tts: bool = False


class ScreenAnalyzeRequest(BaseModel):
    prompt: Optional[str] = None
    detail_level: str = "detailed"  # brief | detailed
    include_window_context: bool = True
    send_to_telegram: bool = False
    telegram_caption: Optional[str] = None


class AgentResponse(BaseModel):
    response: str
    session_id: str
    mode: str
    command: str = ""
    execution: Dict[str, Any] = Field(default_factory=dict)
    learned_skill: Optional[Dict[str, Any]] = None
    is_peak: bool = False
    notified_channels: List[str] = Field(default_factory=list)


# ============================================================================
# SOUL STATE MODELS
# ============================================================================

class SoulStateResponse(BaseModel):
    """Current state of Jarvis's soul: mood, personality traits, relationship depth."""
    current_mood: str = "neutral"
    mood_intensity: float = 0.5
    personality_traits: Dict[str, float] = Field(default_factory=dict)
    relationship_level: str = "brand_new"
    relationship_depth: float = 0.05
    total_interactions: int = 0
    messages_today: int = 0


class LearningJournalResponse(BaseModel):
    """What Jarvis has autonomously learned about the user."""
    total_facts: int = 0
    categories: Dict[str, int] = Field(default_factory=dict)
    recent_learnings: List[Dict[str, Any]] = Field(default_factory=list)


class IntrospectionResponse(BaseModel):
    """Jarvis's self-reflection and growth insights."""
    current_state: Dict[str, Any] = Field(default_factory=dict)
    recent_reflections: List[str] = Field(default_factory=list)
    total_reflections: int = 0
