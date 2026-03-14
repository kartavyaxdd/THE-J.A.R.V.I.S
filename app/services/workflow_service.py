"""Workflow Service - Robust multi-step workflow execution engine"""

import json
import logging
import asyncio
import time
import re
import uuid
import ast
import shutil
from typing import Dict, List, Optional, Any, Callable, Set
from collections import deque
from pathlib import Path
from datetime import datetime, timezone, timedelta
from enum import Enum
from dataclasses import dataclass, field
from contextlib import asynccontextmanager
import threading

from app.workflow_models import Workflow, WorkflowExecution, TriggerAction, WorkflowStep
from app.services.trigger_engine import ActionExecutor

logger = logging.getLogger("J.A.R.V.I.S.workflows")


class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


@dataclass
class StepResult:
    """Detailed result of a step execution."""
    step_id: str
    step_name: str
    status: str
    started_at: str
    finished_at: Optional[str] = None
    duration_ms: Optional[float] = None
    result: Optional[Dict] = None
    error: Optional[str] = None
    retry_count: int = 0
    skipped_reason: Optional[str] = None


class InputSanitizer:
    """Sanitize and validate user inputs."""
    
    SANITIZE_STRIP_PATTERNS = [
        r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]',  # Control characters
        r'<script[^>]*>.*?</script>',  # Script tags
        r'javascript:',  # JavaScript protocol
        r'on\w+\s*=',  # Event handlers
    ]
    
    MAX_STRING_LENGTH = 10000
    MAX_DEPTH = 10
    
    @classmethod
    def sanitize_string(cls, value: str) -> str:
        """Remove dangerous characters and patterns."""
        if not isinstance(value, str):
            return str(value)
        
        # Strip control characters
        for pattern in cls.SANITIZE_STRIP_PATTERNS:
            value = re.sub(pattern, '', value, flags=re.IGNORECASE | re.DOTALL)
        
        # Truncate long strings
        if len(value) > cls.MAX_STRING_LENGTH:
            value = value[:cls.MAX_STRING_LENGTH] + "...[truncated]"
        
        return value.strip()
    
    @classmethod
    def sanitize_dict(cls, data: dict, depth: int = 0) -> dict:
        """Recursively sanitize dictionary values."""
        if depth > cls.MAX_DEPTH:
            return {"_error": "Max depth exceeded"}
        
        if not isinstance(data, dict):
            return cls.sanitize_value(data, depth)
        
        result = {}
        for key, value in data.items():
            # Sanitize key
            safe_key = cls.sanitize_string(str(key))
            
            # Check for reserved keys
            if key.startswith('_') and key not in ('_metadata',):
                continue
                
            result[safe_key] = cls.sanitize_value(value, depth + 1)
        
        return result
    
    @classmethod
    def sanitize_value(cls, value: Any, depth: int = 0) -> Any:
        """Sanitize any value."""
        if depth > cls.MAX_DEPTH:
            return "[max depth exceeded]"
        
        if isinstance(value, str):
            return cls.sanitize_string(value)
        elif isinstance(value, dict):
            return cls.sanitize_dict(value, depth + 1)
        elif isinstance(value, list):
            return [cls.sanitize_value(v, depth + 1) for v in value[:100]]  # Limit list size
        elif isinstance(value, (int, float, bool, type(None))):
            return value
        else:
            return str(value)
    
    @classmethod
    def sanitize_workflow_data(cls, data: dict) -> dict:
        """Sanitize workflow creation/update data."""
        sanitized = cls.sanitize_dict(data)
        
        # Additional validation for specific fields
        if 'name' in sanitized:
            sanitized['name'] = re.sub(r'[^\w\s\-_]', '', sanitized['name'])[:100]
        
        if 'id' in sanitized:
            # Validate ID format
            if not re.match(r'^[a-zA-Z0-9_\-]+$', sanitized['id']):
                sanitized['id'] = f"workflow_{uuid.uuid4().hex[:8]}"
        
        return sanitized


class AtomicPersistence:
    """Atomic file persistence with comprehensive error handling."""
    
    def __init__(self, filepath: Path, max_backups: int = 3):
        self.filepath = filepath
        self.backup_filepath = filepath.with_suffix('.json.bak')
        self.max_backups = max_backups
        self._lock = threading.Lock()
        filepath.parent.mkdir(parents=True, exist_ok=True)
        if not self.filepath.exists():
            self._write_safe({})
    
    def _write_safe(self, data: dict, filepath: Path = None) -> bool:
        """Safe write with error handling."""
        target = filepath or self.filepath
        try:
            with open(target, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, default=str)
            return True
        except (IOError, OSError) as e:
            logger.error(f"Failed to write {target}: {e}")
            return False
        except (TypeError, ValueError) as e:
            logger.error(f"Failed to serialize data for {target}: {e}")
            return False
    
    def load(self) -> dict:
        """Load with fallback to backups."""
        with self._lock:
            # Try main file
            try:
                with open(self.filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except (FileNotFoundError, PermissionError):
                pass
            except json.JSONDecodeError as e:
                logger.warning(f"Corrupted main file {self.filepath}: {e}")
            
            # Try backup
            try:
                with open(self.backup_filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    logger.warning(f"Restored from backup: {self.backup_filepath}")
                    return data if isinstance(data, dict) else {}
            except (FileNotFoundError, PermissionError, json.JSONDecodeError):
                pass
            
            # Try to find older backups
            for i in range(1, self.max_backups + 1):
                older_backup = self.filepath.with_suffix(f'.json.bak.{i}')
                try:
                    with open(older_backup, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        logger.warning(f"Restored from backup: {older_backup}")
                        return data if isinstance(data, dict) else {}
                except:
                    continue
            
            return {}
    
    def save(self, data: dict) -> bool:
        """Atomic save with backup rotation."""
        if not isinstance(data, dict):
            logger.error("Cannot save non-dict data")
            return False
        
        with self._lock:
            try:
                temp_path = self.filepath.with_suffix('.json.tmp')
                
                # Write to temp first
                if not self._write_safe(data, temp_path):
                    return False
                
                # Rotate backups
                self._rotate_backups()
                
                # Backup current
                if self.filepath.exists():
                    self._write_safe(self.load(), self.backup_filepath)
                
                # Atomic rename
                temp_path.replace(self.filepath)
                return True
                
            except Exception as e:
                logger.error(f"Atomic save failed: {e}")
                # Cleanup temp if exists
                try:
                    temp_path = self.filepath.with_suffix('.json.tmp')
                    if temp_path.exists():
                        temp_path.unlink()
                except:
                    pass
                return False
    
    def _rotate_backups(self):
        """Rotate backup files."""
        try:
            # Remove oldest backup
            oldest = self.filepath.with_suffix(f'.json.bak.{self.max_backups}')
            if oldest.exists():
                oldest.unlink()
            
            # Shift backups
            for i in range(self.max_backups - 1, 0, -1):
                current = self.filepath.with_suffix(f'.json.bak.{i}')
                next_file = self.filepath.with_suffix(f'.json.bak.{i + 1}')
                if current.exists():
                    current.rename(next_file)
        except Exception as e:
            logger.warning(f"Backup rotation failed: {e}")


class WorkflowStore:
    """Robust JSON storage for workflows with atomic persistence."""
    
    def __init__(self):
        base = Path("database/workflows")
        self.workflows_path = base / "workflows.json"
        self.executions_path = base / "executions.json"
        self.persistence = AtomicPersistence(self.workflows_path)
        self.exec_persistence = AtomicPersistence(self.executions_path)
        self._lock = asyncio.Lock()
        logger.info(f"WorkflowStore initialized at {base}")
    
    @asynccontextmanager
    async def lock(self):
        """Async context manager for locking."""
        async with self._lock:
            yield
    
    def load_workflows(self, max_retries: int = 3) -> List[Workflow]:
        """Load workflows with retry logic."""
        for attempt in range(max_retries):
            try:
                data = self.persistence.load()
                if not data:
                    return []
                
                workflows = data.get("workflows", [])
                if not isinstance(workflows, list):
                    logger.warning("Invalid workflows data format")
                    return []
                
                valid_workflows = []
                for wf_data in workflows:
                    try:
                        if isinstance(wf_data, dict):
                            valid_workflows.append(Workflow(**wf_data))
                    except Exception as e:
                        logger.warning(f"Skipping invalid workflow: {e}")
                        continue
                
                return valid_workflows
                
            except Exception as e:
                logger.error(f"Failed to load workflows (attempt {attempt + 1}): {e}")
                if attempt < max_retries - 1:
                    time.sleep(0.1 * (attempt + 1))
        
        return []
    
    def save_workflows(self, workflows: List[Workflow]) -> bool:
        """Save workflows with validation."""
        if not isinstance(workflows, list):
            logger.error("Invalid workflows list")
            return False
        
        # Validate all workflows
        valid_workflows = []
        for wf in workflows:
            try:
                if isinstance(wf, Workflow):
                    valid_workflows.append(wf)
            except Exception as e:
                logger.warning(f"Skipping invalid workflow: {e}")
        
        data = {
            "workflows": [wf.dict() for wf in valid_workflows],
            "_metadata": {
                "version": "1.0",
                "count": len(valid_workflows),
                "last_updated": datetime.now(timezone.utc).isoformat()
            }
        }
        return self.persistence.save(data)
    
    def get_workflow(self, workflow_id: str) -> Optional[Workflow]:
        """Get workflow by ID with validation."""
        if not workflow_id or not isinstance(workflow_id, str):
            return None
        
        # Sanitize ID
        workflow_id = re.sub(r'[^\w\-_.]', '', workflow_id)
        
        for wf in self.load_workflows():
            if wf.id == workflow_id:
                return wf
        return None
    
    def add_or_update(self, workflow: Workflow) -> bool:
        """Add or update workflow."""
        if not isinstance(workflow, Workflow):
            return False
        
        workflows = [w for w in self.load_workflows() if w.id != workflow.id]
        workflows.append(workflow)
        
        success = self.save_workflows(workflows)
        if success:
            logger.info(f"Saved workflow: {workflow.name} ({workflow.id})")
        return success
    
    def delete_workflow(self, workflow_id: str) -> bool:
        """Delete workflow by ID."""
        if not workflow_id:
            return False
        
        workflow_id = re.sub(r'[^\w\-_.]', '', workflow_id)
        workflows = [w for w in self.load_workflows() if w.id != workflow_id]
        
        if len(workflows) == len(self.load_workflows()):
            return False
        
        return self.save_workflows(workflows)
    
    def update_workflow(self, workflow_id: str, data: dict) -> bool:
        """Update workflow fields."""
        workflow = self.get_workflow(workflow_id)
        if not workflow:
            return False

        # Sanitize input data
        data = InputSanitizer.sanitize_dict(data)

        # Validate and update fields
        allowed_fields = {'name', 'description', 'enabled', 'steps', 'variables', 'tags', 'timeout_seconds'}
        for key, value in data.items():
            if key in allowed_fields and hasattr(workflow, key):
                try:
                    setattr(workflow, key, value)
                except Exception as e:
                    logger.warning(f"Failed to set {key}: {e}")

        # Rehydrate mutated object through the model to coerce nested step payloads.
        try:
            workflow = Workflow(**workflow.dict())
        except Exception as e:
            logger.warning(f"Rejected invalid workflow update payload: {e}")
            return False

        # Re-validate full workflow after mutation to avoid persisting invalid updates.
        is_valid, error = WorkflowValidator.validate_workflow(workflow)
        if not is_valid:
            logger.warning(f"Rejected invalid workflow update: {error}")
            return False

        workflow.updated_at = datetime.now(timezone.utc).isoformat()
        return self.add_or_update(workflow)
    
    def load_executions(self) -> List[WorkflowExecution]:
        """Load executions with validation."""
        try:
            data = self.exec_persistence.load()
            if not data:
                return []
            
            executions = data.get("executions", [])
            if not isinstance(executions, list):
                return []
            
            valid_executions = []
            for ex_data in executions:
                try:
                    if isinstance(ex_data, dict):
                        valid_executions.append(WorkflowExecution(**ex_data))
                except Exception as e:
                    logger.warning(f"Skipping invalid execution: {e}")
            
            return valid_executions
        except Exception as e:
            logger.error(f"Failed to load executions: {e}")
            return []
    
    def save_executions(self, executions: List[WorkflowExecution]) -> bool:
        """Save executions with limit."""
        if not isinstance(executions, list):
            return False
        
        # Sort and limit
        executions = sorted(
            [e for e in executions if isinstance(e, WorkflowExecution)],
            key=lambda x: x.started_at or "",
            reverse=True
        )[:500]
        
        data = {
            "executions": [ex.dict() for ex in executions],
            "_metadata": {
                "version": "1.0",
                "count": len(executions),
                "last_updated": datetime.now(timezone.utc).isoformat()
            }
        }
        return self.exec_persistence.save(data)
    
    def add_execution(self, execution: WorkflowExecution) -> bool:
        """Add execution record."""
        if not isinstance(execution, WorkflowExecution):
            return False
        
        executions = self.load_executions()
        executions.append(execution)
        return self.save_executions(executions)
    
    def get_workflow_executions(self, workflow_id: str, limit: int = 50) -> List[WorkflowExecution]:
        """Get executions for a workflow."""
        if not workflow_id:
            return []
        
        workflow_id = re.sub(r'[^\w\-_.]', '', workflow_id)
        limit = min(max(1, limit), 100)  # Clamp between 1 and 100
        
        execs = [e for e in self.load_executions() if e.workflow_id == workflow_id]
        execs.sort(key=lambda x: x.started_at or "", reverse=True)
        return execs[:limit]
    
    def get_execution(self, execution_id: str) -> Optional[WorkflowExecution]:
        """Get execution by ID."""
        if not execution_id:
            return None
        
        execution_id = re.sub(r'[^\w\-_.]', '', execution_id)
        
        for ex in self.load_executions():
            if ex.id == execution_id:
                return ex
        return None


class WorkflowValidator:
    """Validates workflows before execution."""
    
    VALID_ACTION_TYPES = {
        'log', 'notification', 'webhook', 'email', 'llm', 
        'delay', 'run_skill', 'reminder', 'browser_scrape', 
        'browser_navigate', 'screenshot', 'http_request',
        'shell_command', 'python_code', 'file_operation',
        'sleep', 'condition', 'switch', 'parallel'
    }
    
    MAX_STEPS = 50
    MAX_TIMEOUT = 7200  # 2 hours
    MAX_RETRIES = 5
    
    @classmethod
    def validate_workflow(cls, workflow: Workflow) -> tuple:
        """Returns (is_valid, error_message)"""
        errors = []
        
        # Name validation
        if not workflow.name or len(workflow.name.strip()) == 0:
            errors.append("Workflow name is required")
        elif len(workflow.name) > 100:
            errors.append("Workflow name must be 100 characters or less")
        
        # Steps validation
        if not workflow.steps or len(workflow.steps) == 0:
            errors.append("Workflow must have at least one step")
        
        if len(workflow.steps) > cls.MAX_STEPS:
            errors.append(f"Workflow cannot have more than {cls.MAX_STEPS} steps")
        
        # Validate step IDs are unique
        step_ids = set()
        for i, step in enumerate(workflow.steps):
            # Step ID validation
            if not step.id:
                errors.append(f"Step {i+1} is missing an ID")
            elif not re.match(r'^[a-zA-Z][a-zA-Z0-9_-]*$', step.id):
                errors.append(f"Step {i+1} has invalid ID format: {step.id}")
            elif step.id in step_ids:
                errors.append(f"Duplicate step ID: {step.id}")
            step_ids.add(step.id)
            
            # Action validation
            if not step.action:
                errors.append(f"Step {step.id} has no action")
            elif not step.action.type:
                errors.append(f"Step {step.id} has no action type")
            elif step.action.type not in cls.VALID_ACTION_TYPES:
                errors.append(f"Step {step.id} has unknown action type: {step.action.type}")
            
            # Timeout validation
            if step.timeout_seconds:
                if step.timeout_seconds < 1 or step.timeout_seconds > cls.MAX_TIMEOUT:
                    errors.append(f"Step {step.id} timeout must be between 1 and {cls.MAX_TIMEOUT} seconds")
            
            # Retry validation
            if step.retry_on_error:
                if step.retry_on_error.max_retries < 0 or step.retry_on_error.max_retries > cls.MAX_RETRIES:
                    errors.append(f"Step {step.id} retry count must be between 0 and {cls.MAX_RETRIES}")
        
        # Validate step references
        for step in workflow.steps:
            for next_id in step.next_steps or []:
                if next_id not in step_ids:
                    errors.append(f"Step {step.id} references non-existent step: {next_id}")
        
        # Timeout validation
        if workflow.timeout_seconds:
            if workflow.timeout_seconds < 1 or workflow.timeout_seconds > cls.MAX_TIMEOUT:
                errors.append(f"Workflow timeout must be between 1 and {cls.MAX_TIMEOUT} seconds")
        
        if errors:
            return False, "; ".join(errors)
        return True, None
    
    @staticmethod
    def validate_step_config(step: WorkflowStep) -> tuple:
        """Validates step configuration."""
        if not step.action or not step.action.type:
            return False, "Action type is required"
        return True, None


class ExecutionRateLimiter:
    """Rate limiting for workflow executions."""
    
    def __init__(self):
        self._execution_times: Dict[str, List[datetime]] = {}
        self._lock = asyncio.Lock()
    
    async def check_limit(self, workflow_id: str, max_concurrent: int = 1, window_seconds: int = 60) -> tuple:
        """Check if execution is allowed. Returns (allowed, message)."""
        async with self._lock:
            now = datetime.now(timezone.utc)
            cutoff = now - timedelta(seconds=window_seconds)
            
            # Get recent execution times
            if workflow_id not in self._execution_times:
                self._execution_times[workflow_id] = []
            
            # Clean old entries
            self._execution_times[workflow_id] = [
                t for t in self._execution_times[workflow_id] if t > cutoff
            ]
            
            # Check concurrent
            if len(self._execution_times[workflow_id]) >= max_concurrent:
                return False, f"Rate limit exceeded. Max {max_concurrent} executions per {window_seconds}s"
            
            # Record this execution
            self._execution_times[workflow_id].append(now)
            return True, None
    
    async def release(self, workflow_id: str):
        """Release a slot for a workflow execution."""
        async with self._lock:
            if workflow_id in self._execution_times and self._execution_times[workflow_id]:
                self._execution_times[workflow_id].pop(0)


class RobustWorkflowExecutor:
    """Robust workflow executor with retry, timeout, and cancellation support."""
    
    def __init__(self, action_executor: ActionExecutor):
        self.executor = action_executor
        self._active_executions: Dict[str, WorkflowExecution] = {}
        self._cancellation_flags: Dict[str, bool] = {}
        self._step_results: Dict[str, List[StepResult]] = {}
        self._execution_lock = asyncio.Lock()
        self._rate_limiter = ExecutionRateLimiter()
    
    async def execute(
        self, 
        workflow: Workflow, 
        inputs: dict,
        timeout_seconds: int = 3600,
        on_step_complete: Optional[Callable] = None
    ) -> WorkflowExecution:
        """Execute workflow with robust error handling."""
        
        # Rate limiting
        allowed, msg = await self._rate_limiter.check_limit(workflow.id)
        if not allowed:
            execution = WorkflowExecution(
                workflow_id=workflow.id,
                inputs=inputs or {},
                status="failed",
                started_at=datetime.now(timezone.utc).isoformat(),
                finished_at=datetime.now(timezone.utc).isoformat(),
                error_message=msg
            )
            return execution
        
        execution = WorkflowExecution(
            workflow_id=workflow.id,
            inputs=InputSanitizer.sanitize_dict(inputs or {}),
            status="running",
            started_at=datetime.now(timezone.utc).isoformat(),
            steps_total=len(workflow.steps)
        )
        
        async with self._execution_lock:
            self._active_executions[execution.id] = execution
            self._cancellation_flags[execution.id] = False
            self._step_results[execution.id] = []
        
        try:
            # Validate workflow first
            is_valid, error = WorkflowValidator.validate_workflow(workflow)
            if not is_valid:
                raise ValueError(f"Invalid workflow: {error}")
            
            # Initialize variable context
            context = self._build_context(workflow, inputs)
            
            # Execute as a graph (next_steps aware) with bounded parallelism.
            step_map: Dict[str, WorkflowStep] = {s.id: s for s in workflow.steps}
            incoming_counts: Dict[str, int] = {s.id: 0 for s in workflow.steps}
            for s in workflow.steps:
                for nxt in (s.next_steps or []):
                    if nxt in incoming_counts:
                        incoming_counts[nxt] += 1

            roots = [sid for sid, count in incoming_counts.items() if count == 0]
            if not roots and workflow.steps:
                roots = [workflow.steps[0].id]

            pending_incoming = dict(incoming_counts)
            ready = deque(roots)
            enqueued = set(roots)
            executed: Set[str] = set()
            max_parallel = min(max(1, workflow.max_concurrent_steps or 1), 8)

            while ready:
                if self._cancellation_flags.get(execution.id, False):
                    execution.status = "cancelled"
                    logger.info(f"Workflow {workflow.id} cancelled")
                    break

                try:
                    elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(execution.started_at)).total_seconds()
                except (ValueError, TypeError):
                    elapsed = 0
                if elapsed > timeout_seconds:
                    execution.status = "timeout"
                    execution.error_message = f"Workflow timed out after {timeout_seconds}s"
                    logger.warning(f"Workflow {workflow.id} timed out")
                    break

                batch: List[str] = []
                while ready and len(batch) < max_parallel:
                    sid = ready.popleft()
                    if sid in executed:
                        continue
                    batch.append(sid)

                if not batch:
                    continue

                results = await asyncio.gather(
                    *[
                        self._execute_step_with_retry(
                            execution.id,
                            step_map[sid],
                            context,
                        )
                        for sid in batch
                    ]
                )

                for sid, step_result in zip(batch, results):
                    step = step_map[sid]
                    executed.add(sid)
                    execution.step_results[sid] = step_result.__dict__
                    execution.steps_executed += 1

                    if step_result.status == "completed" and step_result.result is not None:
                        context[f"step_{sid}"] = step_result.result

                    if on_step_complete:
                        try:
                            cb_result = on_step_complete(step, step_result)
                            if asyncio.iscoroutine(cb_result):
                                await cb_result
                        except Exception as e:
                            logger.warning(f"Step callback error: {e}")

                    if step_result.status == "failed":
                        on_error = step.on_error or "stop"
                        if on_error == "stop":
                            execution.status = "failed"
                            execution.error_step_id = sid
                            execution.error_message = step_result.error
                            break

                    next_targets = self._determine_next_targets(step, step_result)
                    for nxt in next_targets:
                        if nxt not in pending_incoming:
                            continue
                        pending_incoming[nxt] = max(0, pending_incoming[nxt] - 1)
                        if pending_incoming[nxt] == 0 and nxt not in executed and nxt not in enqueued:
                            ready.append(nxt)
                            enqueued.add(nxt)

                if execution.status == "failed":
                    break

            unresolved = [s.id for s in workflow.steps if s.id not in executed]
            for sid in unresolved:
                if sid in execution.step_results:
                    continue
                execution.step_results[sid] = StepResult(
                    step_id=sid,
                    step_name=step_map[sid].name or sid,
                    status="skipped",
                    started_at=datetime.now(timezone.utc).isoformat(),
                    finished_at=datetime.now(timezone.utc).isoformat(),
                    skipped_reason="unreachable_or_not_selected",
                ).__dict__
            
            # Mark completed if not failed/cancelled/timeout
            if execution.status == "running":
                execution.status = "completed"
                
        except ValueError as e:
            execution.status = "failed"
            execution.error_message = str(e)
            logger.error(f"Workflow validation failed: {e}")
            
        except asyncio.CancelledError:
            execution.status = "cancelled"
            execution.error_message = "Workflow was cancelled"
            logger.info(f"Workflow {workflow.id} was cancelled")
            
        except Exception as e:
            execution.status = "failed"
            execution.error_message = f"Execution error: {str(e)}"
            logger.error(f"Workflow execution failed: {e}", exc_info=True)
        
        finally:
            try:
                execution.finished_at = datetime.now(timezone.utc).isoformat()
                
                # Calculate duration safely
                if execution.started_at and execution.finished_at:
                    try:
                        start = datetime.fromisoformat(execution.started_at)
                        end = datetime.fromisoformat(execution.finished_at)
                        execution.duration_seconds = (end - start).total_seconds()
                    except (ValueError, TypeError):
                        execution.duration_seconds = 0
                
                # Cleanup
                async with self._execution_lock:
                    if execution.id in self._active_executions:
                        del self._active_executions[execution.id]
                    if execution.id in self._cancellation_flags:
                        del self._cancellation_flags[execution.id]
                    if execution.id in self._step_results:
                        del self._step_results[execution.id]
                
                # Release rate limit
                await self._rate_limiter.release(workflow.id)
                
            except Exception as e:
                logger.error(f"Error in finally block: {e}")
        
        return execution
    
    async def _execute_step_with_retry(
        self, 
        execution_id: str, 
        step: WorkflowStep,
        context: dict
    ) -> StepResult:
        """Execute a single step with retry logic."""
        if step.conditions and not self._evaluate_step_condition(step.conditions, context):
            now_iso = datetime.now(timezone.utc).isoformat()
            return StepResult(
                step_id=step.id,
                step_name=step.name or step.id,
                status="skipped",
                started_at=now_iso,
                finished_at=now_iso,
                duration_ms=0,
                skipped_reason="condition_not_met",
            )

        # Get retry config safely
        max_retries = 0
        initial_delay = 1.0
        max_delay = 60.0
        backoff = 2.0
        
        if step.retry_on_error:
            max_retries = min(step.retry_on_error.max_retries, 5)
            initial_delay = step.retry_on_error.initial_delay_seconds or 1.0
            max_delay = step.retry_on_error.max_delay_seconds or 60.0
            backoff = step.retry_on_error.backoff_multiplier or 2.0
        
        retry_count = 0
        step_result = None
        
        while retry_count <= max_retries:
            step_result = StepResult(
                step_id=step.id,
                step_name=step.name or step.id,
                status="running",
                started_at=datetime.now(timezone.utc).isoformat()
            )
            
            try:
                # Resolve variables in params
                resolved_params = self._resolve_vars(step.action.params or {}, context)
                
                # Execute with timeout
                timeout = step.timeout_seconds or 300
                timeout = min(max(1, timeout), 3600)  # Clamp 1s - 1h

                result = await asyncio.wait_for(
                    self._execute_action(step.action.type, resolved_params, context),
                    timeout=timeout
                )
                
                step_result.status = "completed"
                step_result.result = result
                step_result.retry_count = retry_count
                
                logger.info(f"Step {step.id} completed on attempt {retry_count + 1}")
                break
                
            except asyncio.TimeoutError:
                step_result.status = "failed"
                step_result.error = f"Step timed out after {timeout}s"
                logger.warning(f"Step {step.id} timed out (attempt {retry_count + 1})")
                
                if retry_count >= max_retries:
                    break
                retry_count += 1
                delay = min(initial_delay * (backoff ** (retry_count - 1)), max_delay)
                await asyncio.sleep(delay)
                
            except Exception as e:
                step_result.status = "failed"
                step_result.error = str(e)[:500]  # Limit error length
                logger.error(f"Step {step.id} failed (attempt {retry_count + 1}): {e}")
                
                if retry_count >= max_retries:
                    break
                retry_count += 1
                delay = min(initial_delay * (backoff ** (retry_count - 1)), max_delay)
                await asyncio.sleep(delay)
        
        # Calculate duration
        try:
            step_result.finished_at = datetime.now(timezone.utc).isoformat()
            if step_result.started_at and step_result.finished_at:
                start = datetime.fromisoformat(step_result.started_at)
                end = datetime.fromisoformat(step_result.finished_at)
                step_result.duration_ms = (end - start).total_seconds() * 1000
        except (ValueError, TypeError):
            step_result.duration_ms = 0
        
        return step_result
    
    def _build_context(self, workflow: Workflow, inputs: dict) -> dict:
        """Build initial execution context."""
        context = {
            "inputs": inputs or {},
            "workflow_id": workflow.id,
            "workflow_name": workflow.name,
            "execution_time": datetime.now(timezone.utc).isoformat()
        }
        
        # Add default variable values
        for var_def in (workflow.variables or []):
            if var_def.name in (inputs or {}):
                context[var_def.name] = inputs[var_def.name]
            elif var_def.default is not None:
                context[var_def.name] = var_def.default
        
        return context
    
    async def _execute_action(self, action_type: str, params: Dict[str, Any], context: dict) -> Dict[str, Any]:
        """Execute action including workflow-native control-flow actions."""
        if action_type == "condition":
            expr = params.get("expr", "") or params.get("condition", "")
            matched = self._evaluate_expr(expr, context) if expr else bool(params.get("value", False))
            return {"success": True, "matched": matched, "expr": expr}

        if action_type == "switch":
            raw_value = params.get("value")
            switch_value = self._resolve_vars(raw_value, context)
            case_key = str(switch_value)
            cases = params.get("cases", {}) or {}
            matched_target = cases.get(case_key, params.get("default"))
            return {
                "success": True,
                "value": switch_value,
                "case": case_key,
                "target": matched_target,
            }

        if action_type == "parallel":
            sub_actions = params.get("actions", [])
            if not isinstance(sub_actions, list) or not sub_actions:
                return {"success": False, "error": "parallel action requires non-empty actions[]"}
            tasks = []
            for sub in sub_actions:
                if not isinstance(sub, dict) or "type" not in sub:
                    continue
                sub_params = self._resolve_vars(sub.get("params", {}), context)
                tasks.append(self.executor.execute({"type": sub.get("type"), "params": sub_params}, context))
            results = await asyncio.gather(*tasks, return_exceptions=True)
            normalized = []
            all_ok = True
            for item in results:
                if isinstance(item, Exception):
                    all_ok = False
                    normalized.append({"success": False, "error": str(item)})
                else:
                    ok = bool(item.get("success", True))
                    all_ok = all_ok and ok
                    normalized.append(item)
            return {"success": all_ok, "results": normalized}

        action_dict = {
            "type": action_type,
            "params": InputSanitizer.sanitize_dict(params or {}),
        }
        return await self.executor.execute(action_dict, context)

    def _evaluate_step_condition(self, condition: Any, context: dict) -> bool:
        cond_type = getattr(condition, "type", None) or (condition.get("type") if isinstance(condition, dict) else "simple")
        expr = getattr(condition, "expr", None) or (condition.get("expr") if isinstance(condition, dict) else "")
        if not expr:
            return True
        if cond_type in ("simple", "time"):
            return self._evaluate_expr(expr, context)
        return self._evaluate_expr(expr, context)

    def _evaluate_expr(self, expr: str, context: dict) -> bool:
        if not isinstance(expr, str) or not expr.strip():
            return True
        resolved_expr = self._resolve_vars(expr, context)

        value = str(resolved_expr).strip().lower()
        if value in ("true", "1", "yes", "on"):
            return True
        if value in ("false", "0", "no", "off", "none", "null", ""):
            return False

        try:
            tree = ast.parse(str(resolved_expr), mode="eval")

            def _eval(node: ast.AST) -> Any:
                if isinstance(node, ast.Expression):
                    return _eval(node.body)
                if isinstance(node, ast.Constant):
                    return node.value
                if isinstance(node, ast.Name):
                    literals = {"true": True, "false": False, "none": None}
                    key = node.id.lower()
                    if key in literals:
                        return literals[key]
                    raise ValueError(f"Unsupported name: {node.id}")
                if isinstance(node, ast.BoolOp):
                    if isinstance(node.op, ast.And):
                        return all(bool(_eval(v)) for v in node.values)
                    if isinstance(node.op, ast.Or):
                        return any(bool(_eval(v)) for v in node.values)
                    raise ValueError("Unsupported boolean operator")
                if isinstance(node, ast.UnaryOp):
                    operand = _eval(node.operand)
                    if isinstance(node.op, ast.Not):
                        return not bool(operand)
                    if isinstance(node.op, ast.USub):
                        return -operand
                    if isinstance(node.op, ast.UAdd):
                        return +operand
                    raise ValueError("Unsupported unary operator")
                if isinstance(node, ast.BinOp):
                    left = _eval(node.left)
                    right = _eval(node.right)
                    if isinstance(node.op, ast.Add):
                        return left + right
                    if isinstance(node.op, ast.Sub):
                        return left - right
                    if isinstance(node.op, ast.Mult):
                        return left * right
                    if isinstance(node.op, ast.Div):
                        return left / right
                    if isinstance(node.op, ast.Mod):
                        return left % right
                    raise ValueError("Unsupported binary operator")
                if isinstance(node, ast.Compare):
                    left = _eval(node.left)
                    for op, comparator in zip(node.ops, node.comparators):
                        right = _eval(comparator)
                        if isinstance(op, ast.Eq):
                            ok = left == right
                        elif isinstance(op, ast.NotEq):
                            ok = left != right
                        elif isinstance(op, ast.Lt):
                            ok = left < right
                        elif isinstance(op, ast.LtE):
                            ok = left <= right
                        elif isinstance(op, ast.Gt):
                            ok = left > right
                        elif isinstance(op, ast.GtE):
                            ok = left >= right
                        elif isinstance(op, ast.In):
                            ok = left in right
                        elif isinstance(op, ast.NotIn):
                            ok = left not in right
                        else:
                            raise ValueError("Unsupported comparison operator")
                        if not ok:
                            return False
                        left = right
                    return True
                raise ValueError(f"Unsupported expression node: {type(node).__name__}")

            return bool(_eval(tree))
        except Exception:
            return bool(resolved_expr)

    def _determine_next_targets(self, step: WorkflowStep, step_result: StepResult) -> List[str]:
        default_next = list(step.next_steps or [])
        result = step_result.result if isinstance(step_result.result, dict) else {}

        if step.action.type == "condition":
            params = step.action.params or {}
            true_next = params.get("true_next")
            false_next = params.get("false_next")
            matched = bool(result.get("matched"))
            if matched and true_next:
                return [true_next] if isinstance(true_next, str) else list(true_next)
            if not matched and false_next:
                return [false_next] if isinstance(false_next, str) else list(false_next)
            if len(default_next) >= 2:
                return [default_next[0]] if matched else [default_next[1]]
            return default_next

        if step.action.type == "switch":
            target = result.get("target")
            if isinstance(target, str) and target:
                return [target]
            if isinstance(target, list):
                return [x for x in target if isinstance(x, str)]

        return default_next

    def _resolve_vars(self, obj: Any, context: dict) -> Any:
        """Resolve {{path.to.value}} placeholders against workflow context."""
        if isinstance(obj, str):
            def _lookup(path: str) -> Any:
                cur: Any = context
                for key in path.split("."):
                    if isinstance(cur, dict):
                        cur = cur.get(key)
                    else:
                        return None
                return cur

            def _replace(match: re.Match) -> str:
                key = (match.group(1) or "").strip()
                if not key:
                    return ""
                val = _lookup(key)
                if val is None:
                    return match.group(0)
                return str(val)

            return re.sub(r"\{\{\s*([^{}]+)\s*\}\}", _replace, obj)

        if isinstance(obj, dict):
            return {k: self._resolve_vars(v, context) for k, v in obj.items()}

        if isinstance(obj, list):
            return [self._resolve_vars(v, context) for v in obj]

        return obj
    
    def cancel(self, execution_id: str) -> bool:
        """Cancel a running workflow."""
        if not execution_id:
            return False
        
        execution_id = re.sub(r'[^\w\-_.]', '', execution_id)
        
        if execution_id in self._active_executions:
            self._cancellation_flags[execution_id] = True
            logger.info(f"Cancellation requested for execution {execution_id}")
            return True
        return False
    
    def get_status(self, execution_id: str) -> Optional[dict]:
        """Get execution status."""
        if not execution_id:
            return None
        
        execution_id = re.sub(r'[^\w\-_.]', '', execution_id)
        
        if execution_id in self._active_executions:
            return {
                "status": "running",
                "execution": self._active_executions[execution_id].dict()
            }
        return None
    
    def get_active_count(self) -> int:
        """Get number of active executions."""
        return len(self._active_executions)


class WorkflowService:
    """Main workflow service with robust execution."""
    
    def __init__(self):
        self.store = WorkflowStore()
        self.executor = RobustWorkflowExecutor(ActionExecutor())
        self._running = True
        self._health_check_interval = 300  # 5 minutes
        logger.info("WorkflowService initialized")
    
    def stop(self):
        """Graceful shutdown."""
        self._running = False
        logger.info("WorkflowService stopped")
    
    def create(self, data: dict) -> tuple:
        """Create a new workflow with validation."""
        try:
            # Sanitize input
            data = InputSanitizer.sanitize_workflow_data(data)
            
            workflow = Workflow(**data)
            
            # Validate
            is_valid, error = WorkflowValidator.validate_workflow(workflow)
            if not is_valid:
                logger.warning(f"Invalid workflow: {error}")
                return None, False
            
            if self.store.add_or_update(workflow):
                logger.info(f"Created workflow: {workflow.name} ({workflow.id})")
                return workflow.id, True
            
            return None, False
            
        except Exception as e:
            logger.error(f"Failed to create workflow: {e}", exc_info=True)
            return None, False
    
    def get(self, workflow_id: str) -> Optional[Workflow]:
        """Get workflow by ID."""
        if not workflow_id:
            return None
        
        workflow_id = re.sub(r'[^\w\-_.]', '', workflow_id)
        return self.store.get_workflow(workflow_id)
    
    def list(self, limit: int = 100, offset: int = 0) -> dict:
        """List workflows with pagination."""
        try:
            workflows = self.store.load_workflows()
            total = len(workflows)
            safe_offset = max(0, int(offset or 0))
            safe_limit = min(max(1, int(limit or 100)), 500)
            sliced = workflows[safe_offset:safe_offset + safe_limit]
            return {"total": total, "workflows": sliced}
        except Exception as e:
            logger.error(f"Failed to list workflows: {e}")
            return {"total": 0, "workflows": []}
    
    def update_workflow(self, workflow_id: str, data: dict) -> bool:
        """Update workflow."""
        if not workflow_id:
            return False
        
        workflow_id = re.sub(r'[^\w\-_.]', '', workflow_id)
        return self.store.update_workflow(workflow_id, data)
    
    def delete_workflow(self, workflow_id: str) -> bool:
        """Delete workflow."""
        if not workflow_id:
            return False
        
        workflow_id = re.sub(r'[^\w\-_.]', '', workflow_id)
        return self.store.delete_workflow(workflow_id)
    
    async def execute(self, workflow_id: str, variables: dict = None, persist: bool = True) -> dict:
        """Execute a workflow with full robustness."""

        if not workflow_id:
            return {"error": "Workflow ID is required"}

        workflow_id = re.sub(r'[^\w\-_.]', '', workflow_id)

        workflow = self.get(workflow_id)
        if not workflow:
            return {"error": "Workflow not found"}

        if not workflow.enabled:
            return {"error": "Workflow is disabled"}

        is_valid, error = WorkflowValidator.validate_workflow(workflow)
        if not is_valid:
            return {"error": f"Invalid workflow: {error}"}

        variables = InputSanitizer.sanitize_dict(variables or {})

        logger.info(f"Executing workflow: {workflow.name} ({workflow.id})")

        timeout = workflow.timeout_seconds or 3600
        timeout = min(max(1, timeout), 7200)

        try:
            execution = await self.executor.execute(
                workflow=workflow,
                inputs=variables,
                timeout_seconds=timeout,
            )

            if persist:
                self.store.add_execution(execution)
                workflow.execution_count += 1
                workflow.last_executed = execution.started_at
                if execution.status == "failed":
                    workflow.error_count += 1
                self.store.add_or_update(workflow)

            return {
                "execution_id": execution.id,
                "status": execution.status,
                "steps_executed": execution.steps_executed,
                "total_steps": execution.steps_total,
                "error": execution.error_message,
                "duration_seconds": execution.duration_seconds,
                "step_results": execution.step_results,
                "persisted": persist,
            }

        except Exception as e:
            logger.error(f"Workflow execution failed: {e}", exc_info=True)
            return {
                "error": str(e)[:500],
                "status": "failed",
            }

    async def execute_workflow(self, workflow_id: str, request) -> dict:
        """Execute workflow with request object or dict payload."""
        variables = {}
        test_mode = False

        if isinstance(request, dict):
            variables = request.get("variables") or {}
            test_mode = bool(request.get("test_mode", False))
        elif request is not None:
            variables = getattr(request, "variables", {}) or {}
            test_mode = bool(getattr(request, "test_mode", False))

        return await self.execute(workflow_id, variables, persist=not test_mode)
    
    def list_executions(self, workflow_id: str, limit: int = 50) -> dict:
        """List workflow executions."""
        if not workflow_id:
            return {"total": 0, "executions": []}
        
        workflow_id = re.sub(r'[^\w\-_.]', '', workflow_id)
        limit = min(max(1, limit), 100)
        
        execs = self.store.get_workflow_executions(workflow_id, limit)
        return {"total": len(execs), "executions": execs}
    
    def get_execution(self, execution_id: str) -> Optional[WorkflowExecution]:
        """Get execution by ID."""
        if not execution_id:
            return None
        
        execution_id = re.sub(r'[^\w\-_.]', '', execution_id)
        return self.store.get_execution(execution_id)
    
    def cancel_execution(self, execution_id: str) -> bool:
        """Cancel execution."""
        if not execution_id:
            return False
        
        execution_id = re.sub(r'[^\w\-_.]', '', execution_id)
        return self.executor.cancel(execution_id)
    
    def get_execution_status(self, execution_id: str) -> Optional[dict]:
        """Get execution status."""
        if not execution_id:
            return None
        
        execution_id = re.sub(r'[^\w\-_.]', '', execution_id)
        return self.executor.get_status(execution_id)
    
    def health_check(self) -> dict:
        """Health check for the workflow service."""
        return {
            "status": "healthy" if self._running else "stopped",
            "active_executions": self.executor.get_active_count(),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }











