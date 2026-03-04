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


# ============================================================================
# TRIGGER ENGINE MODELS
# ============================================================================

class TriggerSourceConfig(BaseModel):
    """Trigger source configuration."""
    type: str = Field(..., description="schedule | event | webhook | manual")
    cron: Optional[str] = None
    natural_time: Optional[str] = None
    webhook_path: Optional[str] = None
    event: Optional[str] = None
    condition: Optional[str] = None


class TriggerConditionConfig(BaseModel):
    """Trigger condition configuration."""
    type: str = Field(default="simple", description="simple | time | regex | json | llm")
    expr: str
    params: Dict[str, Any] = Field(default_factory=dict)


class TriggerActionConfig(BaseModel):
    """Trigger action configuration."""
    type: str = Field(..., description="notification | run_skill | webhook | reminder | email | llm | delay | log")
    params: Dict[str, Any] = Field(default_factory=dict)
    retry_on_fail: bool = False
    max_retries: int = 3


class TriggerRequest(BaseModel):
    """Request to create/update a trigger."""
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    enabled: bool = True
    sources: List[TriggerSourceConfig] = Field(default_factory=list)
    conditions: List[TriggerConditionConfig] = Field(default_factory=list)
    actions: List[TriggerActionConfig] = Field(default_factory=list, min_length=1)
    cooldown_seconds: int = Field(default=60, ge=0, le=3600)
    max_executions_per_hour: int = Field(default=10, ge=1, le=1000)
    quiet_hours: Optional[Dict[str, int]] = Field(default=None, description="{start: 23, end: 7}")


class TriggerResponse(BaseModel):
    """Trigger response."""
    id: str
    name: str
    description: str
    enabled: bool
    status: str
    sources: List[Dict[str, Any]]
    conditions: List[Dict[str, Any]]
    actions: List[Dict[str, Any]]
    cooldown_seconds: int
    max_executions_per_hour: int
    execution_count: int
    error_count: int
    last_triggered: Optional[str] = None
    created_at: str
    updated_at: str


class TriggerListResponse(BaseModel):
    """List of triggers response."""
    triggers: List[TriggerResponse]
    total: int


class TriggerExecutionResponse(BaseModel):
    """Trigger execution response."""
    success: bool
    message: str
    trigger_id: Optional[str] = None
    executed_at: str


class TriggerHistoryResponse(BaseModel):
    """Trigger execution history."""
    trigger_id: str
    trigger_name: str
    timestamp: str
    source: str
    conditions_met: bool
    actions_executed: List[str]
    success: bool
    error: Optional[str] = None
    duration_ms: int = 0


class TriggerWebhookPayload(BaseModel):
    """Generic webhook payload."""
    __root__: Dict[str, Any] = Field(default_factory=dict)
