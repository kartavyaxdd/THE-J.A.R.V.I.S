"""
Optimized Groq Service with Performance Enhancements
===================================================
- Connection pooling for API calls
- Async operations for concurrent requests
- Request batching and caching
- Intelligent retry logic with exponential backoff
- Rate limiting and token management
"""

import asyncio
import concurrent.futures
import json
import logging
import os
import time
import threading
from typing import List, Dict, Optional, Tuple, Union, Iterator, Any
from dataclasses import dataclass
from datetime import datetime, timedelta
from collections import defaultdict, deque
import aiohttp
import hashlib

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from langchain_core.documents import Document as LangchainDocument
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_groq import ChatGroq
from langchain_community.vectorstores import FAISS

from config import GROQ_API_KEYS, GROQ_MODEL, GROQ_MODEL_FAST, GROQ_MODEL_VISION, CHUNK_SIZE, CHUNK_OVERLAP
from app.services.vector_store import OptimizedVectorStoreService
from app.services.usage_tracker import UsageTracker, _extract_usage
from app.services.thread_manager import ThreadManager

logger = logging.getLogger("J.A.R.V.I.S")

# Suppress "Event loop is closed" errors from httpx/asyncio cleanup
class EventLoopClosedFilter(logging.Filter):
    def filter(self, record):
        msg = record.getMessage()
        return "Event loop is closed" not in msg and "Task exception was never retrieved" not in msg

asyncio_logger = logging.getLogger("asyncio")
asyncio_logger.addFilter(EventLoopClosedFilter())

httpx_logger = logging.getLogger("httpx")
httpx_logger.addFilter(EventLoopClosedFilter())

# Performance constants
MAX_CONCURRENT_REQUESTS = 10
REQUEST_TIMEOUT = 60
RETRY_ATTEMPTS = 3
BASE_RETRY_DELAY = 1.0
MAX_RETRY_DELAY = 30.0
CACHE_TTL = 300  # 5 minutes
MAX_CACHE_SIZE = 1000

@dataclass
class RequestMetrics:
    """Metrics for tracking request performance."""
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    total_tokens_used: int = 0
    total_cost: float = 0.0
    avg_response_time: float = 0.0

class RateLimiter:
    """Token-based rate limiter for API requests."""
    
    def __init__(self, tokens_per_minute: int = 300):
        self.tokens_per_minute = tokens_per_minute
        self.tokens = tokens_per_minute
        self.last_refill = time.time()
        self.lock = threading.Lock()
    
    def acquire(self, tokens: int = 1) -> bool:
        """Acquire tokens for a request."""
        with self.lock:
            now = time.time()
            # Refill tokens based on time elapsed
            time_elapsed = now - self.last_refill
            tokens_to_add = (time_elapsed / 60) * self.tokens_per_minute
            
            self.tokens = min(self.tokens_per_minute, self.tokens + tokens_to_add)
            self.last_refill = now
            
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            return False
    
    def wait_for_tokens(self, tokens: int = 1) -> None:
        """Wait until enough tokens are available."""
        while not self.acquire(tokens):
            time.sleep(0.1)

class ResponseCache:
    """LRU cache for API responses."""
    
    def __init__(self, max_size: int = MAX_CACHE_SIZE, ttl: int = CACHE_TTL):
        self.max_size = max_size
        self.ttl = ttl
        self.cache: Dict[str, Tuple[Any, float]] = {}
        self.access_order: List[str] = []
        self.lock = threading.RLock()
    
    def get(self, key: str) -> Optional[Any]:
        """Get cached response if not expired."""
        with self.lock:
            if key in self.cache:
                response, timestamp = self.cache[key]
                if time.time() - timestamp < self.ttl:
                    # Move to end (most recently used)
                    self.access_order.remove(key)
                    self.access_order.append(key)
                    return response
                else:
                    # Expired, remove from cache
                    del self.cache[key]
                    self.access_order.remove(key)
            return None
    
    def put(self, key: str, value: Any) -> None:
        """Store response in cache."""
        with self.lock:
            if key in self.cache:
                self.access_order.remove(key)
            elif len(self.cache) >= self.max_size:
                # Remove least recently used
                lru_key = self.access_order.pop(0)
                del self.cache[lru_key]
            
            self.cache[key] = (value, time.time())
            self.access_order.append(key)
    
    def clear(self) -> None:
        """Clear the cache."""
        with self.lock:
            self.cache.clear()
            self.access_order.clear()

class OptimizedGroqService:
    """
    High-performance Groq service with:
    - Connection pooling
    - Async operations
    - Request caching
    - Intelligent retry logic
    - Rate limiting
    - Token management
    """
    
    def __init__(self, vector_store_service: OptimizedVectorStoreService):
        self.vector_store_service = vector_store_service
        self._api_keys = GROQ_API_KEYS.copy()
        self._current_key_index = 0
        self._key_usage = defaultdict(int)
        self._key_lock = threading.Lock()
        
        # Performance components
        self._rate_limiter = RateLimiter(tokens_per_minute=500)  # Adjust based on Groq limits
        self._response_cache = ResponseCache()
        self._metrics = RequestMetrics()
        self._session_lock = threading.Lock()
        
        # Connection pool settings
        self._max_concurrent = MAX_CONCURRENT_REQUESTS
        self._semaphore = asyncio.Semaphore(self._max_concurrent)
        
        # Initialize ChatGroq clients
        self._clients = {}
        self._init_clients()
        
        # Background cleanup task
        self._cleanup_task = None
        self._start_cleanup_task()
    
    def _init_clients(self):
        """Initialize ChatGroq clients for different models."""
        models = [GROQ_MODEL, GROQ_MODEL_FAST, GROQ_MODEL_VISION]

        for model in models:
            if model not in self._clients:
                try:
                    client = ChatGroq(
                        model=model,
                        temperature=0.7,
                        max_tokens=None,
                        timeout=REQUEST_TIMEOUT,
                        max_retries=RETRY_ATTEMPTS
                    )
                    self._clients[model] = client
                    logger.info(f"Initialized ChatGroq client for model: {model}")
                except Exception as e:
                    logger.error(f"Failed to initialize client for {model}: {e}")
                    # Fallback to main model
                    if GROQ_MODEL in self._clients:
                        self._clients[model] = self._clients[GROQ_MODEL]

    def _invoke_llm(self, prompt_template, chat_history, user_prompt, model_task="main"):
        """
        Invoke the LLM with a prompt template and user prompt.

        Args:
            prompt_template: A ChatPromptTemplate or similar with format_messages method
            chat_history: List of (user_msg, ai_msg) tuples (currently unused, for compatibility)
            user_prompt: The user prompt string to pass to the template
            model_task: "main" for full model, "fast" for quick responses

        Returns:
            String response from the LLM
        """
        # Select model
        model = GROQ_MODEL_FAST if model_task == "fast" else GROQ_MODEL
        max_tokens = 300 if model_task == "fast" else 900

        try:
            # Format messages using the template
            if hasattr(prompt_template, 'format_messages'):
                messages = prompt_template.format_messages(question=user_prompt)
            else:
                # Fallback: assume it's already a list of messages
                messages = prompt_template

            # Get client
            client = self._get_client(model)

            # Make request
            response = asyncio.run(self._make_request_with_retry(client, messages, model, max_tokens=max_tokens))

            # Extract content
            if hasattr(response, 'content'):
                return response.content
            elif isinstance(response, str):
                return response
            else:
                return str(response)

        except Exception as e:
            logger.error(f"Failed to invoke LLM: {e}")
            return ""

    def _get_completion(self, messages, model_task="main"):
        """
        Get completion from LLM with raw message list.

        Args:
            messages: List of dicts with 'role' and 'content' keys, or LangChain message objects
            model_task: "main" for full model, "fast" for quick responses

        Returns:
            String response from the LLM
        """
        # Select model
        model = GROQ_MODEL_FAST if model_task == "fast" else GROQ_MODEL
        max_tokens = 300 if model_task == "fast" else 900

        try:
            # Convert dict messages to LangChain message objects if needed
            lc_messages = []
            for msg in messages:
                if isinstance(msg, dict):
                    role = msg.get('role', 'user')
                    content = msg.get('content', '')
                    if role == 'system':
                        lc_messages.append(SystemMessage(content=content))
                    elif role == 'user':
                        lc_messages.append(HumanMessage(content=content))
                    elif role == 'assistant':
                        lc_messages.append(AIMessage(content=content))
                    else:
                        lc_messages.append(HumanMessage(content=content))
                else:
                    # Already a LangChain message
                    lc_messages.append(msg)

            # Get client
            client = self._get_client(model)

            # Make request
            response = asyncio.run(self._make_request_with_retry(client, lc_messages, model, max_tokens=max_tokens))

            # Extract content
            if hasattr(response, 'content'):
                return response.content
            elif isinstance(response, str):
                return response
            else:
                return str(response)

        except Exception as e:
            logger.error(f"Failed to get completion: {e}")
            return ""
    
    def _get_next_api_key(self) -> str:
        """Get the next API key in rotation."""
        with self._key_lock:
            if not self._api_keys:
                raise ValueError("No API keys available")
            
            key = self._api_keys[self._current_key_index]
            self._current_key_index = (self._current_key_index + 1) % len(self._api_keys)
            return key
    
    def _rotate_key(self):
        """Rotate to the next API key."""
        with self._key_lock:
            self._current_key_index = (self._current_key_index + 1) % len(self._api_keys)
            logger.info(f"Rotated to API key {self._current_key_index + 1}/{len(self._api_keys)}")
    
    def _mask_key(self, key: str) -> str:
        """Mask API key for logging."""
        if not key or len(key) < 8:
            return "****"
        return f"{key[:8]}...{key[-4:]}"
    
    def _compute_cache_key(self, prompt: str, model: str, chat_history: List[Tuple[str, str]]) -> str:
        """Compute cache key for the request."""
        content = f"{prompt}_{model}_{json.dumps(chat_history)}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def _get_client(self, model: str) -> ChatGroq:
        """Get ChatGroq client for the specified model. Recreates if key was rotated."""
        # Return cached client
        base_client = self._clients.get(model, self._clients.get(GROQ_MODEL))
        
        # Check if we need to create a new client with a different key
        # This is needed because ChatGroq caches the API key at init time
        api_key = self._api_keys[self._current_key_index]
        
        # Create a new client with the current key
        try:
            client = ChatGroq(
                model=model,
                temperature=0.7,
                max_tokens=None,
                timeout=REQUEST_TIMEOUT,
                max_retries=0,  # We handle retries ourselves
                api_key=api_key
            )
            return client
        except Exception as e:
            logger.error(f"Failed to create client with key rotation: {e}")
            return base_client
    
    def _extract_usage_from_response(self, response: Any) -> Tuple[int, int, float]:
        """Extract usage information from response."""
        try:
            prompt_tokens, completion_tokens = _extract_usage(response)
            cost = self._calculate_cost(model=response.model if hasattr(response, 'model') else GROQ_MODEL,
                                      prompt_tokens=prompt_tokens,
                                      completion_tokens=completion_tokens)
            return prompt_tokens, completion_tokens, cost
        except Exception:
            return 0, 0, 0.0
    
    def _calculate_cost(self, model: str, prompt_tokens: int, completion_tokens: int) -> float:
        """Calculate cost for the request."""
        # Use the same pricing logic as UsageTracker
        from app.services.usage_tracker import _calc_cost
        return _calc_cost(model, prompt_tokens, completion_tokens)
    
    def _update_metrics(self, response_time: float, prompt_tokens: int, completion_tokens: int, cost: float):
        """Update performance metrics."""
        with self._session_lock:
            self._metrics.total_requests += 1
            self._metrics.successful_requests += 1
            self._metrics.total_tokens_used += prompt_tokens + completion_tokens
            self._metrics.total_cost += cost
            
            # Update average response time
            total_time = self._metrics.avg_response_time * (self._metrics.successful_requests - 1)
            self._metrics.avg_response_time = (total_time + response_time) / self._metrics.successful_requests
    
    async def _make_request_with_retry(self, client: ChatGroq, messages: List, model: str,
                                     temperature: float = 0.7, max_tokens: Optional[int] = None) -> Any:
        """Make request with retry logic, key rotation, and rate limiting."""
        last_exception = None
        keys_tried = set()
        
        while len(keys_tried) < len(self._api_keys):
            current_key_idx = self._current_key_index
            
            # Check if we should rotate (on rate limit error)
            if last_exception and ("429" in str(last_exception) or "rate limit" in str(last_exception).lower()):
                logger.warning(f"Rate limit detected on key {self._mask_key(self._api_keys[current_key_idx])}, rotating...")
                keys_tried.add(current_key_idx)
                self._rotate_key()
                client = self._get_client(model)  # Recreate client with new key
            
            try:
                # Rate limiting
                self._rate_limiter.wait_for_tokens(1)
                
                # Make async request
                async with self._semaphore:
                    start_time = time.time()
                    
                    # Use the client's async method if available
                    if hasattr(client, 'ainvoke'):
                        kwargs = {"temperature": temperature}
                        if max_tokens is not None:
                            kwargs["max_tokens"] = max_tokens
                        response = await client.ainvoke(messages, **kwargs)
                    else:
                        # Fallback to sync call in thread pool
                        loop = asyncio.get_event_loop()
                        invoke_kwargs = {"temperature": temperature}
                        if max_tokens is not None:
                            invoke_kwargs["max_tokens"] = max_tokens
                        response = await loop.run_in_executor(
                            None, client.invoke, messages, invoke_kwargs
                        )
                    
                    response_time = time.time() - start_time
                    
                    # Record usage
                    prompt_tokens, completion_tokens, cost = self._extract_usage_from_response(response)
                    UsageTracker.get().record(model, prompt_tokens, completion_tokens, self._current_key_index)
                    self._update_metrics(response_time, prompt_tokens, completion_tokens, cost)
                    
                    return response
                    
            except Exception as e:
                last_exception = e
                delay = min(BASE_RETRY_DELAY * (2 ** len(keys_tried)), MAX_RETRY_DELAY)
                logger.warning(f"Request failed (key {self._mask_key(self._api_keys[self._current_key_index])}): {e}")
                await asyncio.sleep(delay)
        
        # All keys exhausted
        with self._session_lock:
            self._metrics.failed_requests += 1
        
        raise last_exception if last_exception else Exception("All API keys failed")
    
    def _build_prompt(self, question: str, chat_history: List[Tuple[str, str]], 
                     soul_context: str = "", skip_retrieval: bool = False) -> List:
        """Build prompt with optional RAG context."""
        messages = []
        
        # System message with context
        system_content = f"You are a helpful assistant. Current time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        if soul_context:
            system_content += f"\n\n[Soul Context]: {soul_context}"
        
        messages.append(SystemMessage(content=system_content))
        
        # Add chat history
        for user_msg, ai_msg in chat_history[-8:]:  # Limit history to last 8 exchanges
            messages.append(HumanMessage(content=user_msg))
            messages.append(AIMessage(content=ai_msg))
        
        # Add current question
        messages.append(HumanMessage(content=question))
        
        return messages
    
    def _get_rag_context(self, question: str, k: int = 4) -> str:
        """Get RAG context from vector store."""
        try:
            if self.vector_store_service:
                relevant_docs = self.vector_store_service.similarity_search(question, k=k)
                if relevant_docs:
                    context = "\n\n".join([doc.page_content for doc in relevant_docs])
                    return f"\n\n[Context from your documents]:\n{context[:3000]}"  # Limit context length
        except Exception as e:
            logger.warning(f"RAG context retrieval failed: {e}")
        
        return ""
    
    def get_response(self, question: str, chat_history: List[Tuple[str, str]] = None, 
                    soul_context: str = "", model_task: str = "main") -> str:
        """
        Get response from Groq with RAG context.
        
        Args:
            question: User question
            chat_history: List of (user_msg, ai_msg) tuples
            soul_context: Context from soul services
            model_task: "main" for full model, "fast" for quick responses
        """
        if chat_history is None:
            chat_history = []
        
        # Select model
        model = GROQ_MODEL_FAST if model_task == "fast" else GROQ_MODEL
        
        # Check cache
        cache_key = self._compute_cache_key(question, model, chat_history)
        cached_response = self._response_cache.get(cache_key)
        if cached_response:
            logger.debug("Cache hit for response")
            return cached_response
        
        try:
            # Build prompt
            messages = self._build_prompt(question, chat_history, soul_context)
            
            # Get RAG context if not skipping retrieval
            if not soul_context:  # Only add RAG context if no soul context provided
                rag_context = self._get_rag_context(question)
                if rag_context:
                    # Add context to system message
                    if messages and isinstance(messages[0], SystemMessage):
                        messages[0].content += rag_context
            
            # Get client
            client = self._get_client(model)
            
            # Make request
            response = asyncio.run(self._make_request_with_retry(client, messages, model))
            
            # Extract content
            if hasattr(response, 'content'):
                result = response.content
            elif isinstance(response, str):
                result = response
            else:
                result = str(response)
            
            # Cache result
            self._response_cache.put(cache_key, result)
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to get response: {e}")
            return "I'm sorry, I'm having trouble processing your request right now. Please try again in a moment."
    
    def get_response_stream(self, question: str, chat_history: List[Tuple[str, str]] = None,
                           soul_context: str = "", model_task: str = "main", 
                           skip_retrieval: bool = False) -> Iterator[str]:
        """
        Stream response from Groq with optional RAG context.
        
        Args:
            question: User question
            chat_history: List of (user_msg, ai_msg) tuples
            soul_context: Context from soul services
            model_task: "main" for full model, "fast" for quick responses
            skip_retrieval: Skip RAG context retrieval for faster responses
        """
        if chat_history is None:
            chat_history = []
        
        # Select model
        model = GROQ_MODEL_FAST if model_task == "fast" else GROQ_MODEL
        
        try:
            # Build prompt
            messages = self._build_prompt(question, chat_history, soul_context, skip_retrieval)
            
            # Get RAG context if needed
            if not skip_retrieval and not soul_context:
                rag_context = self._get_rag_context(question)
                if rag_context and messages and isinstance(messages[0], SystemMessage):
                    messages[0].content += rag_context
            
            # Get client
            client = self._get_client(model)
            
            # Stream response
            start_time = time.time()
            total_tokens = 0
            
            for chunk in client.stream(messages):
                if hasattr(chunk, 'content') and chunk.content:
                    total_tokens += len(chunk.content.split())
                    yield chunk.content
                
                # Update metrics periodically
                if total_tokens % 100 == 0:
                    response_time = time.time() - start_time
                    # Note: We can't easily get exact token counts from streaming chunks
                    # so we'll update metrics at the end
            
            # Update final metrics
            response_time = time.time() - start_time
            # Estimate tokens (rough approximation)
            estimated_tokens = total_tokens * 2  # Account for both input and output
            estimated_cost = estimated_tokens * 0.000001  # Rough estimate
            
            with self._session_lock:
                self._metrics.total_requests += 1
                self._metrics.successful_requests += 1
                self._metrics.total_tokens_used += estimated_tokens
                self._metrics.total_cost += estimated_cost
                self._metrics.avg_response_time = (
                    (self._metrics.avg_response_time * (self._metrics.successful_requests - 1) + response_time) 
                    / self._metrics.successful_requests
                )
                
        except Exception as e:
            logger.error(f"Streaming failed: {e}")
            yield "I'm sorry, I'm having trouble streaming the response. Please try again."
    
    def background_completion(self, system: str, user: str, model_task: str = "fast", 
                            temperature: float = 0.7, timeout: float = 30.0) -> str:
        """Perform background completion with timeout."""
        try:
            messages = [
                SystemMessage(content=system),
                HumanMessage(content=user)
            ]
            
            model = GROQ_MODEL_FAST if model_task == "fast" else GROQ_MODEL
            client = self._get_client(model)
            
            # Run in a new event loop to avoid "no event loop in thread" errors
            def _invoke():
                return client.invoke(messages, {"temperature": temperature})
            
            # Use ThreadPoolExecutor without context manager to avoid blocking on timeout
            executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            try:
                future = executor.submit(_invoke)
                response = future.result(timeout=timeout)
            except concurrent.futures.TimeoutError:
                logger.warning("Background completion timed out")
                return ""
            except Exception as e:
                logger.error(f"Background completion failed: {e}")
                return ""
            finally:
                executor.shutdown(wait=False)  # Don't wait - may leave thread running but that's OK
            
            if hasattr(response, 'content'):
                return response.content
            return str(response)
        except Exception as e:
            logger.error(f"Background completion failed: {e}")
            return ""
    
    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get performance metrics."""
        with self._session_lock:
            success_rate = (
                self._metrics.successful_requests / max(self._metrics.total_requests, 1) * 100
            )
            
            return {
                "total_requests": self._metrics.total_requests,
                "successful_requests": self._metrics.successful_requests,
                "failed_requests": self._metrics.failed_requests,
                "success_rate": f"{success_rate:.2f}%",
                "total_tokens_used": self._metrics.total_tokens_used,
                "total_cost": f"${self._metrics.total_cost:.6f}",
                "avg_response_time": f"{self._metrics.avg_response_time:.3f}s",
                "cache_size": len(self._response_cache.cache),
                "active_connections": self._max_concurrent - self._semaphore._value,
                "rate_limit_tokens": self._rate_limiter.tokens
            }
    
    def clear_cache(self) -> None:
        """Clear the response cache."""
        self._response_cache.clear()
        logger.info("Response cache cleared")
    
    def _start_cleanup_task(self):
        """Start background cleanup task."""
        def cleanup():
            while True:
                try:
                    time.sleep(300)  # Run every 5 minutes
                    # Clean up expired cache entries
                    current_time = time.time()
                    expired_keys = []
                    
                    for key, (value, timestamp) in self._response_cache.cache.items():
                        if current_time - timestamp > self._response_cache.ttl:
                            expired_keys.append(key)
                    
                    for key in expired_keys:
                        del self._response_cache.cache[key]
                        if key in self._response_cache.access_order:
                            self._response_cache.access_order.remove(key)
                    
                    if expired_keys:
                        logger.debug(f"Cleaned up {len(expired_keys)} expired cache entries")
                        
                except Exception as e:
                    logger.error(f"Cleanup task failed: {e}")
        
        self._cleanup_task = threading.Thread(target=cleanup, daemon=True)
        self._cleanup_task.start()
    
    def health_check(self) -> Dict[str, Any]:
        """Check service health."""
        try:
            # Test a simple request
            test_response = self.get_response("Hello", [], model_task="fast")
            test_success = bool(test_response and len(test_response) > 0)
            
            return {
                "status": "healthy" if test_success else "unhealthy",
                "clients_initialized": len(self._clients),
                "api_keys_available": len(self._api_keys),
                "cache_size": len(self._response_cache.cache),
                "metrics": self.get_performance_metrics()
            }
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {
                "status": "unhealthy",
                "error": str(e),
                "metrics": self.get_performance_metrics()
            }


# Backward compatibility alias
GroqService = OptimizedGroqService
