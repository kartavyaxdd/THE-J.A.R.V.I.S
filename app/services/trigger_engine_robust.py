"""
Trigger Engine Robustness Layer
==============================
Enhancements for production-grade reliability:
- Input validation
- Comprehensive error handling  
- Execution metrics & monitoring
- Retry logic with exponential backoff
- Health checks
- Graceful shutdown handling
- Atomic persistence
"""

import asyncio
import json
import logging
import re
import time
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Set
from dataclasses import dataclass, field, asdict
from enum import Enum
from functools import wraps
import traceback

logger = logging.getLogger("J.A.R.V.I.S")


class TriggerValidationError(Exception):
    """Raised when trigger validation fails."""
    pass


class TriggerExecutionError(Exception):
    """Raised when trigger execution fails."""
    pass


class TriggerHealthStatus(Enum):
    """Health status for triggers."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    ERROR = "error"
    DISABLED = "disabled"


@dataclass
class TriggerMetrics:
    """Metrics for a single trigger."""
    trigger_id: str
    execution_count: int = 0
    success_count: int = 0
    failure_count: int = 0
    average_duration_ms: float = 0.0
    last_execution_time: Optional[datetime] = None
    last_error_time: Optional[datetime] = None
    last_error_message: Optional[str] = None
    consecutive_failures: int = 0
    
    def record_execution(self, success: bool, duration_ms: int, error: Optional[str] = None):
        """Record an execution."""
        self.execution_count += 1
        self.last_execution_time = datetime.now(timezone.utc)
        
        if success:
            self.success_count += 1
            self.consecutive_failures = 0
        else:
            self.failure_count += 1
            self.consecutive_failures += 1
            self.last_error_time = datetime.now(timezone.utc)
            self.last_error_message = error
        
        # Update rolling average
        self.average_duration_ms = (
            (self.average_duration_ms * (self.execution_count - 1) + duration_ms) 
            / self.execution_count
        )
    
    def get_health(self) -> TriggerHealthStatus:
        """Determine health status based on metrics."""
        if self.consecutive_failures >= 5:
            return TriggerHealthStatus.ERROR
        elif self.consecutive_failures >= 2:
            return TriggerHealthStatus.DEGRADED
        return TriggerHealthStatus.HEALTHY
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "trigger_id": self.trigger_id,
            "execution_count": self.execution_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "success_rate": f"{(self.success_count / self.execution_count * 100):.1f}%" if self.execution_count > 0 else "N/A",
            "average_duration_ms": round(self.average_duration_ms, 2),
            "last_execution_time": self.last_execution_time.isoformat() if self.last_execution_time else None,
            "last_error_time": self.last_error_time.isoformat() if self.last_error_time else None,
            "last_error_message": self.last_error_message,
            "consecutive_failures": self.consecutive_failures,
            "health": self.get_health().value
        }


@dataclass
class GlobalMetrics:
    """Global trigger engine metrics."""
    total_triggers: int = 0
    active_triggers: int = 0
    total_executions: int = 0
    total_failures: int = 0
    start_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_scheduler_tick: Optional[datetime] = None
    scheduler_errors: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        uptime = datetime.now(timezone.utc) - self.start_time
        return {
            "total_triggers": self.total_triggers,
            "active_triggers": self.active_triggers,
            "total_executions": self.total_executions,
            "total_failures": self.total_failures,
            "uptime_seconds": int(uptime.total_seconds()),
            "last_scheduler_tick": self.last_scheduler_tick.isoformat() if self.last_scheduler_tick else None,
            "scheduler_errors": self.scheduler_errors
        }


class RetryPolicy:
    """Retry policy with exponential backoff."""
    
    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        exponential_base: float = 2.0
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
    
    def calculate_delay(self, attempt: int) -> float:
        """Calculate delay for retry attempt."""
        delay = self.base_delay * (self.exponential_base ** attempt)
        return min(delay, self.max_delay)
    
    async def execute_with_retry(
        self,
        func: Callable,
        *args,
        **kwargs
    ) -> Tuple[bool, Any, Optional[str]]:
        """Execute function with retry logic."""
        last_error = None
        
        for attempt in range(self.max_retries + 1):
            try:
                if asyncio.iscoroutinefunction(func):
                    result = await func(*args, **kwargs)
                else:
                    result = func(*args, **kwargs)
                return True, result, None
            except Exception as e:
                last_error = str(e)
                if attempt < self.max_retries:
                    delay = self.calculate_delay(attempt)
                    logger.warning(
                        f"Attempt {attempt + 1}/{self.max_retries + 1} failed: {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error(f"All {self.max_retries + 1} attempts failed: {e}")
        
        return False, None, last_error


class CronValidator:
    """Cron expression validator."""
    
    VALID_RANGES = {
        'minute': (0, 59),
        'hour': (0, 23),
        'day': (1, 31),
        'month': (1, 12),
        'weekday': (0, 6)
    }
    
    @classmethod
    def validate(cls, cron_expr: str) -> Tuple[bool, Optional[str]]:
        """Validate a cron expression."""
        if not cron_expr or not isinstance(cron_expr, str):
            return False, "Cron expression must be a non-empty string"
        
        parts = cron_expr.split()
        if len(parts) < 5:
            return False, f"Cron expression must have 5 parts, got {len(parts)}: {cron_expr}"
        
        minute, hour, day, month, weekday = parts[:5]
        
        fields = [
            ('minute', minute),
            ('hour', hour),
            ('day', day),
            ('month', month),
            ('weekday', weekday)
        ]
        
        for field_name, value in fields:
            valid, error = cls._validate_field(field_name, value)
            if not valid:
                return False, f"Invalid {field_name} field: {error}"
        
        return True, None
    
    @classmethod
    def _validate_field(cls, field_name: str, value: str) -> Tuple[bool, Optional[str]]:
        """Validate a single cron field."""
        if value == '*':
            return True, None
        
        min_val, max_val = cls.VALID_RANGES[field_name]
        
        # Handle ranges (e.g., 1-5)
        if '-' in value:
            parts = value.split('-')
            if len(parts) != 2:
                return False, f"Invalid range format: {value}"
            try:
                start, end = int(parts[0]), int(parts[1])
                if not (min_val <= start <= max_val and min_val <= end <= max_val):
                    return False, f"Values must be between {min_val} and {max_val}"
            except ValueError:
                return False, f"Invalid number in range: {value}"
            return True, None
        
        # Handle steps (e.g., */5 or 1-10/2)
        if '/' in value:
            parts = value.split('/')
            if len(parts) != 2:
                return False, f"Invalid step format: {value}"
            try:
                step = int(parts[1])
                if step < 1:
                    return False, f"Step must be >= 1: {step}"
            except ValueError:
                return False, f"Invalid step value: {parts[1]}"
            # Recursively validate the base part
            return cls._validate_field(field_name, parts[0])
        
        # Handle lists (e.g., 1,2,3)
        if ',' in value:
            for part in value.split(','):
                valid, error = cls._validate_field(field_name, part)
                if not valid:
                    return False, error
            return True, None
        
        # Handle single value
        try:
            num = int(value)
            if not (min_val <= num <= max_val):
                return False, f"Value {num} must be between {min_val} and {max_val}"
            return True, None
        except ValueError:
            return False, f"Invalid number: {value}"


class TriggerValidator:
    """Comprehensive trigger validator."""
    
    VALID_ACTION_TYPES = {
        'notification', 'run_skill', 'webhook', 'reminder', 
        'email', 'llm', 'delay', 'log'
    }
    
    VALID_SOURCE_TYPES = {'schedule', 'event', 'webhook', 'manual'}
    
    VALID_CONDITION_TYPES = {'simple', 'time', 'regex', 'json', 'llm'}
    
    @classmethod
    def validate_trigger(cls, trigger_data: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """Validate a complete trigger definition."""
        try:
            # Required fields
            if not trigger_data.get('name'):
                return False, "Trigger name is required"
            
            if len(trigger_data.get('name', '')) > 100:
                return False, "Trigger name must be <= 100 characters"
            
            # Validate sources
            sources = trigger_data.get('sources', [])
            if not sources:
                return False, "At least one source is required"
            
            for i, source in enumerate(sources):
                valid, error = cls._validate_source(source)
                if not valid:
                    return False, f"Source {i}: {error}"
            
            # Validate actions
            actions = trigger_data.get('actions', [])
            if not actions:
                return False, "At least one action is required"
            
            for i, action in enumerate(actions):
                valid, error = cls._validate_action(action)
                if not valid:
                    return False, f"Action {i}: {error}"
            
            # Validate conditions (optional)
            conditions = trigger_data.get('conditions', [])
            for i, condition in enumerate(conditions):
                valid, error = cls._validate_condition(condition)
                if not valid:
                    return False, f"Condition {i}: {error}"
            
            # Validate limits
            cooldown = trigger_data.get('cooldown_seconds', 60)
            if not isinstance(cooldown, int) or cooldown < 0:
                return False, "cooldown_seconds must be a non-negative integer"
            
            max_exec = trigger_data.get('max_executions_per_hour', 10)
            if not isinstance(max_exec, int) or max_exec < 1:
                return False, "max_executions_per_hour must be a positive integer"
            
            return True, None
            
        except Exception as e:
            return False, f"Validation error: {str(e)}"
    
    @classmethod
    def _validate_source(cls, source: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """Validate a trigger source."""
        source_type = source.get('type')
        if not source_type:
            return False, "Source type is required"
        
        if source_type not in cls.VALID_SOURCE_TYPES:
            return False, f"Invalid source type: {source_type}. Must be one of: {cls.VALID_SOURCE_TYPES}"
        
        if source_type == 'schedule':
            cron = source.get('cron')
            if not cron:
                return False, "Schedule source requires 'cron' field"
            
            valid, error = CronValidator.validate(cron)
            if not valid:
                return False, error
        
        elif source_type == 'event':
            event = source.get('event')
            if not event:
                return False, "Event source requires 'event' field"
        
        elif source_type == 'webhook':
            path = source.get('webhook_path')
            if not path:
                return False, "Webhook source requires 'webhook_path' field"
            
            if not path.startswith('/'):
                return False, "webhook_path must start with /"
        
        return True, None
    
    @classmethod
    def _validate_action(cls, action: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """Validate a trigger action."""
        action_type = action.get('type')
        if not action_type:
            return False, "Action type is required"
        
        if action_type not in cls.VALID_ACTION_TYPES:
            return False, f"Invalid action type: {action_type}. Must be one of: {cls.VALID_ACTION_TYPES}"
        
        params = action.get('params', {})
        if not isinstance(params, dict):
            return False, "Action params must be a dictionary"
        
        # Type-specific validation
        if action_type == 'webhook':
            if not params.get('url'):
                return False, "Webhook action requires 'url' param"
        
        elif action_type == 'email':
            required = ['to', 'subject', 'body']
            for field in required:
                if not params.get(field):
                    return False, f"Email action requires '{field}' param"
        
        elif action_type == 'reminder':
            if not params.get('message'):
                return False, "Reminder action requires 'message' param"
            if not params.get('when'):
                return False, "Reminder action requires 'when' param"
        
        # Validate retry settings
        if action.get('retry_on_fail'):
            max_retries = action.get('max_retries', 3)
            if not isinstance(max_retries, int) or max_retries < 0:
                return False, "max_retries must be a non-negative integer"
        
        return True, None
    
    @classmethod
    def _validate_condition(cls, condition: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """Validate a trigger condition."""
        cond_type = condition.get('type', 'simple')
        if cond_type not in cls.VALID_CONDITION_TYPES:
            return False, f"Invalid condition type: {cond_type}"
        
        if cond_type == 'simple' and not condition.get('expr'):
            return False, "Simple condition requires 'expr' field"
        
        return True, None


class AtomicPersistence:
    """Atomic file persistence to prevent corruption."""
    
    def __init__(self, base_path: Path):
        self.base_path = base_path
        self.lock = threading.RLock()
    
    def save_atomic(self, data: Any, filename: str) -> bool:
        """Save data atomically using write-then-rename pattern."""
        with self.lock:
            try:
                self.base_path.mkdir(parents=True, exist_ok=True)
                
                temp_file = self.base_path / f"{filename}.tmp"
                target_file = self.base_path / filename
                backup_file = self.base_path / f"{filename}.backup"
                
                # Write to temp file
                temp_file.write_text(json.dumps(data, indent=2), encoding='utf-8')
                
                # Create backup of existing file
                if target_file.exists():
                    if backup_file.exists():
                        backup_file.unlink()
                    target_file.rename(backup_file)
                
                # Atomic rename
                temp_file.rename(target_file)
                
                # Remove backup on success
                if backup_file.exists():
                    backup_file.unlink()
                
                return True
                
            except Exception as e:
                logger.error(f"Atomic save failed: {e}")
                return False
    
    def load_with_recovery(self, filename: str, default: Any = None) -> Any:
        """Load data with automatic recovery from backup."""
        target_file = self.base_path / filename
        backup_file = self.base_path / f"{filename}.backup"
        
        # Try primary file
        if target_file.exists():
            try:
                return json.loads(target_file.read_text(encoding='utf-8'))
            except json.JSONDecodeError as e:
                logger.warning(f"Primary file corrupted: {e}, trying backup...")
        
        # Try backup file
        if backup_file.exists():
            try:
                data = json.loads(backup_file.read_text(encoding='utf-8'))
                logger.info("Recovered from backup file")
                return data
            except json.JSONDecodeError as e:
                logger.error(f"Backup file also corrupted: {e}")
        
        return default


# Robustness enhancer class - can be mixed into existing TriggerEngine
class TriggerRobustnessLayer:
    """Mixin class to add robustness features to TriggerEngine."""
    
    def __init__(self):
        self.metrics: Dict[str, TriggerMetrics] = {}
        self.global_metrics = GlobalMetrics()
        self.validator = TriggerValidator()
        self.persistence: Optional[AtomicPersistence] = None
        self._shutdown_event = threading.Event()
        self._health_check_interval = 300  # 5 minutes
        
    def setup_persistence(self, base_path: Path):
        """Setup atomic persistence."""
        self.persistence = AtomicPersistence(base_path)
    
    def validate_trigger_safe(self, trigger_data: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """Safely validate trigger with full error handling."""
        try:
            return self.validator.validate_trigger(trigger_data)
        except Exception as e:
            logger.error(f"Validation error: {e}\n{traceback.format_exc()}")
            return False, f"Internal validation error: {str(e)}"
    
    def get_trigger_health(self, trigger_id: str) -> Dict[str, Any]:
        """Get health status for a trigger."""
        metrics = self.metrics.get(trigger_id)
        if metrics:
            return metrics.to_dict()
        return {"status": "unknown", "error": "Trigger not found or no metrics"}
    
    def get_system_health(self) -> Dict[str, Any]:
        """Get overall system health."""
        health = {
            "status": "healthy",
            "global": self.global_metrics.to_dict(),
            "triggers": {}
        }
        
        for trigger_id, metrics in self.metrics.items():
            health["triggers"][trigger_id] = metrics.to_dict()
            
            # Overall status is worst of all triggers
            trigger_health = metrics.get_health()
            if trigger_health == TriggerHealthStatus.ERROR:
                health["status"] = "error"
            elif trigger_health == TriggerHealthStatus.DEGRADED and health["status"] == "healthy":
                health["status"] = "degraded"
        
        return health
    
    def request_shutdown(self):
        """Request graceful shutdown."""
        logger.info("Shutdown requested for trigger engine")
        self._shutdown_event.set()
    
    def is_shutting_down(self) -> bool:
        """Check if shutdown has been requested."""
        return self._shutdown_event.is_set()
    
    async def execute_with_robustness(
        self,
        trigger_id: str,
        action_func: Callable,
        *args,
        **kwargs
    ) -> Tuple[bool, Any, Optional[str]]:
        """Execute an action with retry logic and metrics tracking."""
        start_time = time.time()
        trigger_metrics = self.metrics.setdefault(trigger_id, TriggerMetrics(trigger_id))
        
        # Check shutdown
        if self.is_shutting_down():
            return False, None, "Trigger engine is shutting down"
        
        # Execute with retry
        retry_policy = RetryPolicy(max_retries=kwargs.pop('max_retries', 3))
        success, result, error = await retry_policy.execute_with_retry(
            action_func, *args, **kwargs
        )
        
        # Record metrics
        duration_ms = int((time.time() - start_time) * 1000)
        trigger_metrics.record_execution(success, duration_ms, error)
        self.global_metrics.total_executions += 1
        if not success:
            self.global_metrics.total_failures += 1
        
        return success, result, error


# Decorators for adding robustness
def robust_trigger_method(func):
    """Decorator to add error handling to trigger methods."""
    @wraps(func)
    async def wrapper(self, *args, **kwargs):
        try:
            return await func(self, *args, **kwargs)
        except Exception as e:
            logger.error(f"Error in {func.__name__}: {e}\n{traceback.format_exc()}")
            return {"success": False, "error": str(e)}
    return wrapper


def validate_before_execute(func):
    """Decorator to validate trigger before execution."""
    @wraps(func)
    async def wrapper(self, trigger, *args, **kwargs):
        # Validate trigger
        trigger_dict = asdict(trigger) if hasattr(trigger, '__dataclass_fields__') else trigger
        valid, error = TriggerValidator.validate_trigger(trigger_dict)
        if not valid:
            logger.error(f"Trigger validation failed: {error}")
            return {"success": False, "error": f"Validation failed: {error}"}
        
        return await func(self, trigger, *args, **kwargs)
    return wrapper
