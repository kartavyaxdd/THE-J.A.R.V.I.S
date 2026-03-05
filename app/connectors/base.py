"""
API Connector Framework - Base Classes
======================================
Abstract base class and supporting types for API connectors.
Provides unified interface for external API integrations with:
- Authentication management
- Retry logic with exponential backoff
- Rate limiting
- Circuit breaker pattern
- Metrics tracking
- Tool exposure for Jarvis
"""

import asyncio
import json
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Type, Union, Iterator
from datetime import datetime, timedelta
import threading
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger("J.A.R.V.I.S")


class AuthType(Enum):
    """Supported authentication types."""
    NONE = auto()
    API_KEY = auto()
    BEARER_TOKEN = auto()
    OAUTH2 = auto()
    BASIC = auto()


class RequestMethod(Enum):
    """HTTP request methods."""
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"


@dataclass
class ConnectorConfig:
    """Configuration for API connectors."""
    # Connection settings
    base_url: str
    timeout: int = 30
    max_retries: int = 3
    retry_delay: float = 1.0
    max_retry_delay: float = 30.0
    
    # Rate limiting
    rate_limit_requests: int = 100  # requests per minute
    rate_limit_window: int = 60  # seconds
    
    # Circuit breaker
    circuit_breaker_threshold: int = 5  # failures before opening
    circuit_breaker_timeout: int = 60  # seconds before half-open
    
    # Pooling
    pool_connections: int = 10
    pool_maxsize: int = 10
    
    # Auth
    auth_type: AuthType = AuthType.NONE
    auth_config: Dict[str, Any] = field(default_factory=dict)
    
    # Headers
    default_headers: Dict[str, str] = field(default_factory=dict)
    
    def __post_init__(self):
        """Validate configuration."""
        if not self.base_url:
            raise ValueError("base_url is required")
        if self.base_url.endswith('/'):
            self.base_url = self.base_url[:-1]


@dataclass
class ConnectorResponse:
    """Standardized API response."""
    success: bool
    status_code: int
    data: Any = None
    error: Optional[str] = None
    headers: Dict[str, str] = field(default_factory=dict)
    latency_ms: float = 0.0
    timestamp: datetime = field(default_factory=datetime.now)
    
    @property
    def is_ok(self) -> bool:
        """Check if response is successful (2xx status)."""
        return 200 <= self.status_code < 300 and self.success
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "success": self.success,
            "status_code": self.status_code,
            "data": self.data,
            "error": self.error,
            "latency_ms": self.latency_ms,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class ConnectorAction:
    """Schema for a connector action (exposed as tool)."""
    name: str
    description: str
    method: RequestMethod
    endpoint: str
    parameters: List[Dict[str, Any]] = field(default_factory=list)
    required_params: List[str] = field(default_factory=list)
    body_schema: Optional[Dict[str, Any]] = None
    returns: str = "Action result"
    dangerous: bool = False
    
    def to_tool_schema(self) -> Dict[str, Any]:
        """Convert to tool schema for Jarvis tool framework."""
        return {
            "name": f"{self.name}",
            "description": self.description,
            "parameters": [
                {
                    "name": param["name"],
                    "type": param.get("type", "string"),
                    "description": param.get("description", ""),
                    "required": param["name"] in self.required_params,
                    "default": param.get("default"),
                }
                for param in self.parameters
            ],
            "returns": self.returns,
            "dangerous": self.dangerous,
        }


class CircuitBreakerState(Enum):
    """Circuit breaker states."""
    CLOSED = auto()      # Normal operation
    OPEN = auto()        # Failing, reject requests
    HALF_OPEN = auto()   # Testing if service recovered


class CircuitBreaker:
    """Circuit breaker pattern implementation."""
    
    def __init__(self, threshold: int = 5, timeout: int = 60):
        self.threshold = threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time: Optional[float] = None
        self.state = CircuitBreakerState.CLOSED
        self._lock = threading.RLock()
    
    def can_execute(self) -> bool:
        """Check if request can be executed."""
        with self._lock:
            if self.state == CircuitBreakerState.CLOSED:
                return True
            
            if self.state == CircuitBreakerState.OPEN:
                if time.time() - (self.last_failure_time or 0) > self.timeout:
                    self.state = CircuitBreakerState.HALF_OPEN
                    logger.info("Circuit breaker entering HALF_OPEN state")
                    return True
                return False
            
            return True  # HALF_OPEN
    
    def record_success(self):
        """Record successful request."""
        with self._lock:
            self.failure_count = 0
            if self.state == CircuitBreakerState.HALF_OPEN:
                self.state = CircuitBreakerState.CLOSED
                logger.info("Circuit breaker CLOSED (service recovered)")
    
    def record_failure(self):
        """Record failed request."""
        with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()
            
            if self.failure_count >= self.threshold:
                self.state = CircuitBreakerState.OPEN
                logger.warning(f"Circuit breaker OPENED after {self.failure_count} failures")


class RateLimiter:
    """Token bucket rate limiter."""
    
    def __init__(self, requests_per_minute: int = 100):
        self.tokens = requests_per_minute
        self.max_tokens = requests_per_minute
        self.last_refill = time.time()
        self._lock = threading.RLock()
    
    def acquire(self, tokens: int = 1) -> bool:
        """Acquire tokens for a request."""
        with self._lock:
            now = time.time()
            # Refill tokens based on time elapsed
            time_elapsed = now - self.last_refill
            tokens_to_add = (time_elapsed / 60) * self.max_tokens
            
            self.tokens = min(self.max_tokens, self.tokens + tokens_to_add)
            self.last_refill = now
            
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            return False
    
    def wait_for_tokens(self, tokens: int = 1):
        """Wait until enough tokens are available."""
        while not self.acquire(tokens):
            time.sleep(0.1)


class BaseConnector(ABC):
    """
    Abstract base class for all API connectors.
    
    Provides:
    - Unified request interface
    - Authentication management
    - Automatic retry with exponential backoff
    - Rate limiting
    - Circuit breaker pattern
    - Metrics tracking
    - Tool exposure for Jarvis
    
    Example usage:
        class GmailConnector(BaseConnector):
            def __init__(self):
                config = ConnectorConfig(
                    base_url="https://gmail.googleapis.com",
                    auth_type=AuthType.OAUTH2,
                    auth_config={...}
                )
                super().__init__("gmail", config)
            
            def _register_actions(self):
                self.register_action(ConnectorAction(
                    name="gmail_list_emails",
                    description="List emails from inbox",
                    method=RequestMethod.GET,
                    endpoint="/gmail/v1/users/me/messages",
                    parameters=[...]
                ))
    """
    
    def __init__(self, name: str, config: ConnectorConfig):
        self.name = name
        self.config = config
        
        # HTTP session with connection pooling
        self._session = requests.Session()
        adapter = HTTPAdapter(
            pool_connections=config.pool_connections,
            pool_maxsize=config.pool_maxsize,
            max_retries=Retry(
                total=0,  # We handle retries manually for better control
                backoff_factor=1,
                status_forcelist=[429, 500, 502, 503, 504],
            )
        )
        self._session.mount('http://', adapter)
        self._session.mount('https://', adapter)
        
        # Rate limiter
        self._rate_limiter = RateLimiter(config.rate_limit_requests)
        
        # Circuit breaker
        self._circuit_breaker = CircuitBreaker(
            threshold=config.circuit_breaker_threshold,
            timeout=config.circuit_breaker_timeout
        )
        
        # Metrics
        self._metrics = {
            "total_requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "total_latency_ms": 0.0,
        }
        self._metrics_lock = threading.RLock()
        
        # Actions registry (for tool exposure)
        self._actions: Dict[str, ConnectorAction] = {}
        
        # Auth handler (set by subclass or via config)
        self._auth_handler: Optional[Any] = None
        
        # Initialize
        self._setup_auth()
        self._register_actions()
        
        logger.info(f"Initialized connector: {name}")
    
    @abstractmethod
    def _register_actions(self):
        """
        Register connector actions.
        Override this to define actions that will be exposed as tools.
        """
        pass
    
    def _setup_auth(self):
        """Setup authentication handler based on config."""
        if self.config.auth_type == AuthType.NONE:
            return
        
        if self.config.auth_type == AuthType.OAUTH2:
            from app.connectors.auth import OAuth2Auth, OAuth2Config
            # Create OAuth2 config from auth_config dict
            oauth_cfg = OAuth2Config(
                client_id=self.config.auth_config.get("client_id", ""),
                client_secret=self.config.auth_config.get("client_secret", ""),
                token_url=self.config.auth_config.get("token_url", ""),
                authorization_url=self.config.auth_config.get("authorization_url"),
                redirect_uri=self.config.auth_config.get("redirect_uri"),
                scope=self.config.auth_config.get("scope"),
                access_token=self.config.auth_config.get("access_token"),
                refresh_token=self.config.auth_config.get("refresh_token"),
                token_expires_at=self.config.auth_config.get("token_expires_at"),
                token_file_path=self.config.auth_config.get("token_file_path"),
            )
            self._auth_handler = OAuth2Auth(oauth_cfg)
            return
        
        # Other auth types can be added here
        logger.warning(f"Auth type {self.config.auth_type} not fully implemented in BaseConnector")
    
    def register_action(self, action: ConnectorAction):
        """Register an action for this connector."""
        full_name = f"{self.name}_{action.name}"
        self._actions[full_name] = action
        logger.debug(f"Registered action: {full_name}")
    
    def get_actions(self) -> List[ConnectorAction]:
        """Get all registered actions."""
        return list(self._actions.values())
    
    def get_action(self, name: str) -> Optional[ConnectorAction]:
        """Get a specific action by name."""
        # Support both full name and short name
        if name in self._actions:
            return self._actions[name]
        full_name = f"{self.name}_{name}"
        return self._actions.get(full_name)
    
    def _build_url(self, endpoint: str) -> str:
        """Build full URL from endpoint."""
        if endpoint.startswith('http'):
            return endpoint
        if not endpoint.startswith('/'):
            endpoint = '/' + endpoint
        return f"{self.config.base_url}{endpoint}"
    
    def _prepare_headers(self, additional_headers: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """Prepare request headers."""
        headers = dict(self.config.default_headers)
        if additional_headers:
            headers.update(additional_headers)
        
        # Add auth headers if available
        if self._auth_handler:
            auth_headers = self._auth_handler.get_headers()
            headers.update(auth_headers)
        
        return headers
    
    def _update_metrics(self, success: bool, latency_ms: float):
        """Update request metrics."""
        with self._metrics_lock:
            self._metrics["total_requests"] += 1
            if success:
                self._metrics["successful_requests"] += 1
            else:
                self._metrics["failed_requests"] += 1
            self._metrics["total_latency_ms"] += latency_ms
    
    def request(
        self,
        method: RequestMethod,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        skip_auth: bool = False,
    ) -> ConnectorResponse:
        """
        Make an HTTP request with retry logic and error handling.
        
        Args:
            method: HTTP method
            endpoint: API endpoint (relative or absolute URL)
            params: Query parameters
            data: Form data
            headers: Additional headers
            json_data: JSON body
            skip_auth: Skip authentication
            
        Returns:
            ConnectorResponse with standardized format
        """
        # Check circuit breaker
        if not self._circuit_breaker.can_execute():
            return ConnectorResponse(
                success=False,
                status_code=503,
                error="Circuit breaker is open - service temporarily unavailable",
            )
        
        # Wait for rate limit
        self._rate_limiter.wait_for_tokens()
        
        url = self._build_url(endpoint)
        
        last_exception = None
        delay = self.config.retry_delay
        
        for attempt in range(self.config.max_retries):
            start_time = time.time()
            # Build headers per attempt so refreshed tokens are picked up.
            request_headers = self._prepare_headers(headers) if not skip_auth else headers or {}
            
            try:
                response = self._session.request(
                    method=method.value,
                    url=url,
                    params=params,
                    data=data,
                    headers=request_headers,
                    json=json_data,
                    timeout=self.config.timeout,
                )
                
                latency_ms = (time.time() - start_time) * 1000
                
                # Parse response
                try:
                    response_data = response.json()
                except ValueError:
                    response_data = response.text
                
                # Check for HTTP errors
                if response.ok:
                    self._circuit_breaker.record_success()
                    self._update_metrics(True, latency_ms)
                    
                    return ConnectorResponse(
                        success=True,
                        status_code=response.status_code,
                        data=response_data,
                        headers=dict(response.headers),
                        latency_ms=latency_ms,
                    )
                else:
                    error_msg = f"HTTP {response.status_code}: {response_data}"
                    
                    # If OAuth token is stale/invalid, try one forced refresh and retry.
                    if (
                        response.status_code == 401
                        and not skip_auth
                        and self._auth_handler
                        and hasattr(self._auth_handler, "refresh")
                    ):
                        try:
                            refreshed = self._auth_handler.refresh()
                        except Exception:
                            refreshed = False
                        if refreshed and attempt < self.config.max_retries - 1:
                            logger.warning(
                                f"{self.name}: received 401, refreshed OAuth token and retrying request"
                            )
                            continue
                        # Fallback: token file might have been updated by callback endpoint while app is running.
                        try:
                            reloaded = (
                                hasattr(self._auth_handler, "reload_tokens_from_file")
                                and self._auth_handler.reload_tokens_from_file()
                            )
                        except Exception:
                            reloaded = False
                        if reloaded and attempt < self.config.max_retries - 1:
                            logger.warning(
                                f"{self.name}: received 401, reloaded OAuth tokens from file and retrying request"
                            )
                            continue

                    # Don't retry client errors (4xx) except 429 (rate limit)
                    if 400 <= response.status_code < 500 and response.status_code != 429:
                        if response.status_code == 401:
                            lower_error = str(response_data).lower()
                            if "invalid credentials" in lower_error or "unauthenticated" in lower_error:
                                error_msg += (
                                    " | OAuth token is invalid or expired. Re-authenticate via "
                                    "/auth/google/url then /auth/google/callback."
                                )
                        self._update_metrics(False, latency_ms)
                        return ConnectorResponse(
                            success=False,
                            status_code=response.status_code,
                            error=error_msg,
                            headers=dict(response.headers),
                            latency_ms=latency_ms,
                        )
                    
                    raise requests.HTTPError(error_msg, response=response)
                    
            except requests.RequestException as e:
                last_exception = e
                latency_ms = (time.time() - start_time) * 1000
                
                if attempt < self.config.max_retries - 1:
                    logger.warning(
                        f"Request failed (attempt {attempt + 1}/{self.config.max_retries}): {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )
                    time.sleep(delay)
                    delay = min(delay * 2, self.config.max_retry_delay)
                else:
                    logger.error(f"Request failed after {self.config.max_retries} attempts: {e}")
        
        # All retries exhausted
        self._circuit_breaker.record_failure()
        self._update_metrics(False, latency_ms)
        
        error_msg = str(last_exception) if last_exception else "Unknown error"
        return ConnectorResponse(
            success=False,
            status_code=0,
            error=error_msg,
            latency_ms=latency_ms,
        )
    
    # Convenience methods
    def get(self, endpoint: str, **kwargs) -> ConnectorResponse:
        """Make GET request."""
        return self.request(RequestMethod.GET, endpoint, **kwargs)
    
    def post(self, endpoint: str, **kwargs) -> ConnectorResponse:
        """Make POST request."""
        return self.request(RequestMethod.POST, endpoint, **kwargs)
    
    def put(self, endpoint: str, **kwargs) -> ConnectorResponse:
        """Make PUT request."""
        return self.request(RequestMethod.PUT, endpoint, **kwargs)
    
    def patch(self, endpoint: str, **kwargs) -> ConnectorResponse:
        """Make PATCH request."""
        return self.request(RequestMethod.PATCH, endpoint, **kwargs)
    
    def delete(self, endpoint: str, **kwargs) -> ConnectorResponse:
        """Make DELETE request."""
        return self.request(RequestMethod.DELETE, endpoint, **kwargs)
    
    def execute_action(self, action_name: str, **params) -> ConnectorResponse:
        """
        Execute a registered action with parameters.
        This is the main entry point for tool execution.
        """
        action = self.get_action(action_name)
        if not action:
            return ConnectorResponse(
                success=False,
                status_code=404,
                error=f"Action '{action_name}' not found in connector '{self.name}'",
            )
        
        # Validate required parameters
        missing = set(action.required_params) - set(params.keys())
        if missing:
            return ConnectorResponse(
                success=False,
                status_code=400,
                error=f"Missing required parameters: {', '.join(missing)}",
            )
        
        # Build endpoint with path parameters
        endpoint = action.endpoint
        for param_name, param_value in params.items():
            placeholder = f"{{{param_name}}}"
            if placeholder in endpoint:
                endpoint = endpoint.replace(placeholder, str(param_value))
        
        # Separate path params from body/query params
        path_params = {p["name"] for p in action.parameters if p.get("in") == "path"}
        request_params = {k: v for k, v in params.items() if k not in path_params}
        
        # Build body for POST/PUT/PATCH
        json_data = None
        if action.method in (RequestMethod.POST, RequestMethod.PUT, RequestMethod.PATCH):
            if action.body_schema:
                json_data = {k: v for k, v in request_params.items() 
                           if k in action.body_schema.get("properties", {})}
            else:
                json_data = request_params
            request_params = None
        
        return self.request(
            method=action.method,
            endpoint=endpoint,
            params=request_params if action.method == RequestMethod.GET else None,
            json_data=json_data,
        )
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get connector metrics."""
        with self._metrics_lock:
            total = self._metrics["total_requests"]
            avg_latency = (
                self._metrics["total_latency_ms"] / total if total > 0 else 0
            )
            success_rate = (
                (self._metrics["successful_requests"] / total * 100) if total > 0 else 0
            )
            
            return {
                "connector_name": self.name,
                "total_requests": total,
                "successful_requests": self._metrics["successful_requests"],
                "failed_requests": self._metrics["failed_requests"],
                "success_rate": f"{success_rate:.2f}%",
                "avg_latency_ms": f"{avg_latency:.2f}",
                "circuit_breaker_state": self._circuit_breaker.state.name,
                "registered_actions": len(self._actions),
            }
    
    def health_check(self) -> ConnectorResponse:
        """
        Perform health check on the API.
        Override in subclass for custom health check.
        """
        # Default: try to make a simple GET request to base URL
        try:
            response = self.get("/")
            return ConnectorResponse(
                success=response.is_ok,
                status_code=response.status_code,
                data={"healthy": response.is_ok, "connector": self.name},
                error=response.error if not response.is_ok else None,
            )
        except Exception as e:
            return ConnectorResponse(
                success=False,
                status_code=0,
                error=f"Health check failed: {str(e)}",
            )
    
    def to_tools(self) -> List[Dict[str, Any]]:
        """
        Convert connector actions to tool schemas for Jarvis.
        Returns list of tool definitions that can be registered with ToolRegistry.
        """
        tools = []
        for action in self._actions.values():
            tool_schema = action.to_tool_schema()
            # Add connector context
            tool_schema["connector"] = self.name
            tools.append(tool_schema)
        return tools
    
    def close(self):
        """Close the connector and cleanup resources."""
        if self._session:
            self._session.close()
            logger.info(f"Closed connector: {self.name}")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
