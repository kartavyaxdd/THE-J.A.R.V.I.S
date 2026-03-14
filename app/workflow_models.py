"""Workflow Builder Models for Task 4.3 - Built on top of Trigger Engine"""

from typing import List, Dict, Any, Optional, Literal
from pydantic import BaseModel, Field, validator
from datetime import datetime, timezone
from uuid import uuid4
from dataclasses import dataclass, field


# Replicate Trigger Engine types for workflow compatibility
@dataclass
class TriggerCondition:
    """Condition for step gating."""
    type: str = "simple"  # "simple", "time", "llm"
    expr: str = ""
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RetryPolicy:
    """Retry configuration for step execution."""
    max_retries: int = 3
    initial_delay_seconds: float = 1.0
    backoff_multiplier: float = 2.0
    max_delay_seconds: float = 60.0


@dataclass
class TriggerAction:
    """Action to execute in a workflow step."""
    type: str  # "run_skill", "notification", "webhook", "reminder", "email", "llm", "log", "delay"
    params: Dict[str, Any] = field(default_factory=dict)
    retry_on_fail: bool = False
    max_retries: int = 3


class WorkflowVariableDef(BaseModel):
    """Definition of a workflow variable (schema)."""
    name: str = Field(..., description="Variable name, accessed as {{variables.name}}")
    type: Literal["string", "number", "boolean", "object", "array"] = "string"
    description: Optional[str] = None
    default: Optional[Any] = None
    required: bool = False


class WorkflowVariableContext(BaseModel):
    """Current state of workflow variables during execution."""
    inputs: Dict[str, Any] = Field(default_factory=dict, description="Original inputs to workflow")
    outputs: Dict[str, Any] = Field(default_factory=dict, description="Per-step outputs")
    variables: Dict[str, Any] = Field(default_factory=dict, description="User-defined workflow variables")


class WorkflowStep(BaseModel):
    """Single step in a workflow (extends TriggerAction with sequencing)."""
    id: str = Field(..., description="Unique step identifier")
    name: Optional[str] = None
    description: Optional[str] = None
    action: TriggerAction = Field(..., description="Action to execute (reuses trigger actions)")
    next_steps: List[str] = Field(default_factory=list, description="IDs of steps to execute next")
    conditions: Optional[TriggerCondition] = Field(None, description="Condition to gate execution")
    output_mapping: Optional[Dict[str, str]] = Field(
        None,
        description="Map action outputs to workflow variables. Example: {'scraped_posts': 'step1.result.data'}",
    )
    retry_on_error: Optional[RetryPolicy] = None
    timeout_seconds: Optional[int] = None
    on_error: Optional[Literal["continue", "stop", "retry"]] = "stop"


class Workflow(BaseModel):
    """Multi-step workflow definition (extends Trigger concept)."""
    id: str = Field(default_factory=lambda: f"workflow_{str(uuid4())[:8]}")
    name: str = Field(..., description="Human-readable name")
    description: Optional[str] = None
    enabled: bool = True
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    
    steps: List[WorkflowStep] = Field(default_factory=list, description="Ordered list of workflow steps")
    variables: Optional[List[WorkflowVariableDef]] = Field(default_factory=list)
    
    # Execution settings
    timeout_seconds: int = Field(default=3600, description="Max execution time")
    max_concurrent_steps: int = Field(default=1, description="Number of steps to run in parallel")
    on_failure: Optional[TriggerAction] = None  # Error notification action
    
    # Metadata
    tags: List[str] = Field(default_factory=list)
    last_executed: Optional[str] = None
    execution_count: int = 0
    error_count: int = 0


class WorkflowExecution(BaseModel):
    """Record of a single workflow execution."""
    id: str = Field(default_factory=lambda: f"wexec_{datetime.now(timezone.utc).timestamp()}")
    workflow_id: str
    status: Literal["pending", "running", "completed", "failed", "cancelled", "timeout"] = "pending"
    
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    
    # Context snapshot
    inputs: Dict[str, Any] = Field(default_factory=dict)
    variables: WorkflowVariableContext = Field(default_factory=WorkflowVariableContext)
    
    # Step results
    step_results: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    
    # Execution metrics
    duration_seconds: Optional[float] = None
    steps_executed: int = 0
    steps_total: int = 0
    
    # Error tracking
    error_step_id: Optional[str] = None
    error_message: Optional[str] = None
    
    # Artifacts generated
    artifacts: Dict[str, List[str]] = Field(default_factory=dict)


class WorkflowCreateRequest(BaseModel):
    """Request to create a new workflow."""
    name: str
    description: Optional[str] = None
    steps: Optional[List[WorkflowStep]] = None
    variables: Optional[List[WorkflowVariableDef]] = None
    tags: Optional[List[str]] = None


class WorkflowUpdateRequest(BaseModel):
    """Request to update an existing workflow."""
    name: Optional[str] = None
    description: Optional[str] = None
    steps: Optional[List[WorkflowStep]] = None
    variables: Optional[List[WorkflowVariableDef]] = None
    enabled: Optional[bool] = None
    tags: Optional[List[str]] = None


class WorkflowListResponse(BaseModel):
    total: int
    workflows: List[Workflow]


class WorkflowExecuteRequest(BaseModel):
    """Request to execute a workflow. Optional variables override defaults."""
    variables: Optional[Dict[str, Any]] = None
    test_mode: bool = Field(default=False, description="If true, execute but don't persist results or trigger on_success/on_failure")


class WorkflowExecuteResponse(BaseModel):
    """Response from workflow execution."""
    execution_id: str
    status: str
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    duration_seconds: Optional[float] = None


class WorkflowExecutionListResponse(BaseModel):
    """List of workflow executions."""
    total: int
    executions: List[WorkflowExecution]

