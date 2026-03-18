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


class PersonMergeRequest(BaseModel):
    primary_person_id: str = Field(..., min_length=1, max_length=128)
    duplicate_person_id: str = Field(..., min_length=1, max_length=128)
    reason: str = Field(default="", max_length=500)


class PersonSuppressRequest(BaseModel):
    suppressed: bool = True
    reason: str = Field(default="", max_length=500)


class PersonReviewResolveRequest(BaseModel):
    action: str = Field(..., min_length=1, max_length=64)
    target_person_id: str = Field(default="", max_length=128)
    reason: str = Field(default="", max_length=500)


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


class DesktopTrustUnlockResponse(BaseModel):
    session_id: str
    remote_control_token: str
    trusted_until: float
    seconds_remaining: int
    device_name: str
    mode: str = "trusted"


class DesktopTrustStatusResponse(BaseModel):
    active: bool = False
    trusted: bool = False
    session_id: str = ""
    trusted_until: Optional[float] = None
    seconds_remaining: int = 0
    device_name: str = ""


class DesktopWatchSessionRequest(BaseModel):
    mode: str = "webrtc"


class DesktopWatchSessionResponse(BaseModel):
    session_id: str
    remote_control_token: str
    trusted_until: float
    seconds_remaining: int
    mode: str
    signaling_url: str
    control_url: str
    snapshot_url: str
    fallback_mode: str = "snapshot"
    ice_servers: List[Dict[str, Any]] = Field(default_factory=list)


class DesktopWatchSnapshotResponse(BaseModel):
    captured_at: Optional[str] = None
    screenshot_path: str = ""
    image_base64: str = ""
    summary: str = ""
    active_window: Dict[str, str] = Field(default_factory=dict)
    meta: Dict[str, Any] = Field(default_factory=dict)


class DesktopLiveSessionResponse(BaseModel):
    active: bool = False
    trusted: bool = False
    live_session_id: str = ""
    session_id: str = ""
    state: str = "idle"
    connection_state: str = "closed"
    device_name: str = ""
    trusted_until: Optional[float] = None
    seconds_remaining: int = 0
    fallback_mode: str = "snapshot"
    live_supported: bool = True
    last_error: str = ""
    ice_servers: List[Dict[str, Any]] = Field(default_factory=list)
    width: int = 1280
    height: int = 720
    fps: int = 10


class DesktopLiveOfferRequest(BaseModel):
    live_session_id: str = Field(..., min_length=1, max_length=128)
    sdp: str = Field(..., min_length=1, max_length=2_000_000)
    type: str = Field(..., min_length=1, max_length=32)


class DesktopLiveOfferResponse(BaseModel):
    live_session_id: str
    session_id: str
    sdp: str
    type: str
    state: str = "connecting"
    connection_state: str = "new"


class DesktopLiveStopRequest(BaseModel):
    live_session_id: str = ""


class DesktopLiveStatusResponse(BaseModel):
    active: bool = False
    trusted: bool = False
    live_session_id: str = ""
    session_id: str = ""
    state: str = "idle"
    connection_state: str = "closed"
    device_name: str = ""
    trusted_until: Optional[float] = None
    seconds_remaining: int = 0
    fallback_mode: str = "snapshot"
    live_supported: bool = True
    last_error: str = ""


class DesktopSignalRequest(BaseModel):
    type: str
    mode: str = "webrtc"


class DesktopControlActionRequest(BaseModel):
    action: str
    x: Optional[float] = None
    y: Optional[float] = None
    delta: Optional[int] = None
    text: Optional[str] = None
    key: Optional[str] = None
    keys: List[str] = Field(default_factory=list)


class DesktopControlActionResponse(BaseModel):
    status: str
    action: str
    error: str = ""
    raw: str = ""


class DesktopAgentExecuteRequest(BaseModel):
    command: str = Field(..., min_length=1, max_length=8000)
    session_id: Optional[str] = None
    include_snapshot: bool = True


class DesktopAgentExecuteResponse(BaseModel):
    status: str
    response: str
    session_id: str
    execution: Dict[str, Any] = Field(default_factory=dict)
    before_snapshot: Optional[Dict[str, Any]] = None
    after_snapshot: Optional[Dict[str, Any]] = None
    live_session_hint: Optional[str] = None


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


# ============================================================================
# BROWSER AUTOMATION MODELS (Tier 4.2)
# ============================================================================

class BrowserNavigateRequest(BaseModel):
    """Request to navigate to a URL."""
    url: str = Field(..., description="URL to navigate to")
    wait_until: str = Field(default="networkidle", description="When to consider page loaded")
    extract_content: bool = Field(default=True, description="Whether to extract content")
    extract_type: str = Field(default="text", description="Type of content to extract")
    headless: bool = Field(default=False, description="Run headless")


class BrowserNavigateResponse(BaseModel):
    """Response from browser navigation."""
    success: bool
    url: str
    title: Optional[str] = None
    status: Optional[int] = None
    content: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    duration_ms: int = 0


class BrowserScreenshotRequest(BaseModel):
    """Request to take a screenshot."""
    url: str = Field(..., description="URL to screenshot")
    full_page: bool = Field(default=True, description="Capture full page")
    selector: Optional[str] = Field(default=None, description="CSS selector for specific element")
    filename: Optional[str] = Field(default=None, description="Custom filename")
    headless: bool = Field(default=False, description="Run headless")


class BrowserScreenshotResponse(BaseModel):
    """Response from screenshot."""
    success: bool
    screenshot_path: Optional[str] = None
    url: str
    full_page: bool
    selector: Optional[str] = None
    error: Optional[str] = None
    duration_ms: int = 0


class BrowserPdfRequest(BaseModel):
    """Request to generate PDF."""
    url: str = Field(..., description="URL to convert")
    filename: Optional[str] = Field(default=None, description="Custom filename")
    wait_until: str = Field(default="networkidle", description="When to consider page loaded")
    headless: bool = Field(default=False, description="Run headless")


class BrowserPdfResponse(BaseModel):
    """Response from PDF generation."""
    success: bool
    pdf_path: Optional[str] = None
    filename: Optional[str] = None
    url: str
    error: Optional[str] = None
    duration_ms: int = 0


class BrowserFormRequest(BaseModel):
    """Request to fill a web form."""
    url: str = Field(..., description="Form page URL")
    form_data: Dict[str, str] = Field(..., description="Field names or selectors mapped to values")
    submit_selector: Optional[str] = Field(default=None, description="Submit button selector")
    wait_for_navigation: bool = Field(default=True, description="Wait for navigation")
    headless: bool = Field(default=False, description="Run headless")


class BrowserFormResponse(BaseModel):
    """Response from form submission."""
    success: bool
    url: Optional[str] = None
    title: Optional[str] = None
    filled_fields: List[Dict[str, str]] = Field(default_factory=list)
    errors: Optional[List[str]] = None
    error: Optional[str] = None
    duration_ms: int = 0


class BrowserScrapeRequest(BaseModel):
    """Request to scrape web data."""
    url: str = Field(..., description="URL to scrape")
    selectors: Dict[str, str] = Field(..., description="Field names and CSS selectors")
    headless: bool = Field(default=False, description="Run headless")


class BrowserScrapeResponse(BaseModel):
    """Response from web scraping."""
    success: bool
    url: str
    title: Optional[str] = None
    data: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    duration_ms: int = 0


class BrowserDownloadRequest(BaseModel):
    """Request to download file."""
    url: str = Field(..., description="URL to download from")
    filename: Optional[str] = Field(default=None, description="Custom filename")
    headless: bool = Field(default=False, description="Run headless")


class BrowserDownloadResponse(BaseModel):
    """Response from download."""
    success: bool
    download_path: Optional[str] = None
    filename: Optional[str] = None
    url: str
    error: Optional[str] = None
    duration_ms: int = 0


class BrowserSessionResponse(BaseModel):
    """Browser session info."""
    id: str
    browser_type: str
    headless: bool
    created_at: str
    last_activity: str
    page_count: int
    is_idle: bool


class BrowserSessionListResponse(BaseModel):
    """List of browser sessions."""
    sessions: List[BrowserSessionResponse]
    total: int


# ============================================================================
# BROWSER AI AGENT MODELS
# ============================================================================

class BrowserAgentStep(BaseModel):
    """Single action for the browser AI agent."""
    id: Optional[str] = None
    action: str = Field(..., description="goto|click|type|select|wait_for|extract|screenshot|download|pdf|scroll|evaluate_js|end")
    url: Optional[str] = None
    selector: Optional[str] = None
    value: Optional[str] = None
    field: Optional[str] = None
    extract_type: Optional[str] = None
    wait_until: Optional[str] = None
    load_state: Optional[str] = None
    timeout_ms: Optional[int] = Field(default=30000, ge=100, le=180000)
    retry: Optional[int] = Field(default=1, ge=1, le=5)
    filename: Optional[str] = None
    full_page: Optional[bool] = True
    script: Optional[str] = None
    y: Optional[int] = None
    fallback_selectors: Optional[List[str]] = None
    on_failure: Optional[str] = None
    max_size_mb: Optional[int] = Field(default=50, ge=1, le=100)


class BrowserAgentPlanRequest(BaseModel):
    """Request to generate browser agent plan from goal."""
    goal: str = Field(..., min_length=1, max_length=4000)
    max_steps: int = Field(default=25, ge=1, le=100)
    max_duration_ms: int = Field(default=120000, ge=1000, le=900000)
    headless: bool = False
    session_mode: str = Field(default="ephemeral", description="ephemeral|persistent")
    trace: bool = True
    max_artifact_size_mb: int = Field(default=25, ge=1, le=200)
    max_artifacts: int = Field(default=20, ge=1, le=200)


class BrowserAgentRunRequest(BaseModel):
    """Request to run browser AI agent."""
    goal: str = Field(..., min_length=1, max_length=4000)
    plan: Optional[List[BrowserAgentStep]] = None
    max_steps: int = Field(default=25, ge=1, le=100)
    max_duration_ms: int = Field(default=120000, ge=1000, le=900000)
    headless: bool = False
    session_mode: str = Field(default="ephemeral", description="ephemeral|persistent")
    trace: bool = True
    max_artifact_size_mb: int = Field(default=25, ge=1, le=200)
    max_artifacts: int = Field(default=20, ge=1, le=200)
    wait_for_completion: bool = True


class BrowserAgentStepLog(BaseModel):
    timestamp: str
    step_index: int
    step_id: str
    action: str
    attempt: int
    success: bool
    latency_ms: int
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class BrowserAgentRunResponse(BaseModel):
    run_id: str
    goal: str
    status: str = Field(..., description="queued|running|succeeded|failed|canceled")
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    steps_executed: int = 0
    final_data: Dict[str, Any] = Field(default_factory=dict)
    artifacts: Dict[str, List[str]] = Field(default_factory=dict)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    step_logs: List[Dict[str, Any]] = Field(default_factory=list)


class BrowserAgentCancelResponse(BaseModel):
    ok: bool
    status: Optional[str] = None
    error: Optional[str] = None


class BrowserAgentRunListResponse(BaseModel):
    total: int
    runs: List[BrowserAgentRunResponse] = Field(default_factory=list)
