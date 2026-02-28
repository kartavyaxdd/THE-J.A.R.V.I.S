from typing import List, Optional, Iterator
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage
import logging
from config import GROQ_API_KEYS, GROQ_MODEL, GROQ_MODEL_MAIN, GROQ_MODEL_FAST, JARVIS_SYSTEM_PROMPT
from app.services.vector_store import VectorStoreService
from app.utils.time_info import get_time_information
from app.services.usage_tracker import UsageTracker, _extract_usage

_RESPONSE_STYLE_INSTRUCTIONS = {
    "concise": (
        "RESPONSE STYLE: Be concise. Prefer short, direct answers of 1-3 sentences. "
        "Omit pleasantries, filler phrases, and over-explanation."
    ),
    "balanced": "",  # default — no extra instruction needed
    "detailed": (
        "RESPONSE STYLE: Be thorough and detailed. Provide comprehensive explanations, "
        "examples, and context. Use structured formatting (bullet points, sections) when helpful."
    ),
}

def _get_response_style_instruction() -> str:
    """Return the response style instruction based on current settings."""
    try:
        from app.services.settings_service import SettingsService
        style = SettingsService.get().get_value("response_style", "balanced")
        return _RESPONSE_STYLE_INSTRUCTIONS.get(style, "")
    except Exception:
        return ""

logger = logging.getLogger("J.A.R.V.I.S")


# ================================================================================
# HELPER: ESCAPE CURLY BRACES FOR LANGCHAIN
# ================================================================================
# LangChain prompt templates use {variable_name}. If learning data or chat
# content contains { or }, the template engine can break. Doubling them
# makes them literal in the final string.

def escape_curly_braces(text: str) -> str:
    """
    Double every { and } so LangChain does not treat them as template variables.
    Learning data or chat content might contain { or }; without escaping, invoke() can fail.
    """
    if not text:
        return text

    return text.replace("{", "{{").replace("}", "}}")


def is_rate_limit_error(exc: BaseException) -> bool:
    """
    Return True if the exception indicates a Groq rate limit (e.g. 429, tokens per day).
    Used for logging; actual fallback tries the next key on any failure when multiple keys exist.
    """
    msg = str(exc).lower()
    return "429" in str(exc) or "rate limit" in msg or "tokens per day" in msg


def _mask_api_key(key: str) -> str:
    """
    Mask an API key for safe logging. Shows first 8 and last 4 characters, masks the middle.
    Example: gsk_1234567890abcdef -> gsk_1234...cdef
    """
    if not key or len(key) <= 12:
        return "***masked***"
    return f"{key[:8]}...{key[-4:]}"


# Task-specific model selection: "main" (70b) for quality, "fast" (8b) for intent/NLP/routing
ModelTask = str  # "main" | "fast"


class GroqService:
    _shared_key_index = 0  # Shared counter for round-robin key rotation

    def __init__(self, vector_store_service: VectorStoreService):
        """
        Create LLM clients per API key. Supports multi-model: main (default) and fast.
        self.llms = main model (e.g. 70b); self.llms_fast = fast model (e.g. 8b) for intent/NLP.
        """
        if not GROQ_API_KEYS:
            raise ValueError(
                "No Groq API keys configured. Set GROQ_API_KEY (and optionally GROQ_API_KEY_2, ...) in .env"
            )

        main_model = (GROQ_MODEL_MAIN or GROQ_MODEL).strip() if (GROQ_MODEL_MAIN or GROQ_MODEL) else GROQ_MODEL
        fast_model = (GROQ_MODEL_FAST or "llama-3.1-8b-instant").strip()

        self.llms = [
            ChatGroq(groq_api_key=key, model_name=main_model, temperature=0.8)
            for key in GROQ_API_KEYS
        ]
        self.llms_fast = [
            ChatGroq(groq_api_key=key, model_name=fast_model, temperature=0.3)
            for key in GROQ_API_KEYS
        ]
        self._main_model = main_model
        self._fast_model = fast_model
        self.vector_store_service = vector_store_service
        logger.info(
            f"Initialized GroqService with {len(GROQ_API_KEYS)} key(s) | main={main_model} | fast={fast_model}"
        )

    def reload_models(self, primary_model: str, fast_model: str) -> None:
        """Hot-swap the LLM models (called when settings change)."""
        self.llms = [
            ChatGroq(groq_api_key=key, model_name=primary_model, temperature=0.8)
            for key in GROQ_API_KEYS
        ]
        self.llms_fast = [
            ChatGroq(groq_api_key=key, model_name=fast_model, temperature=0.3)
            for key in GROQ_API_KEYS
        ]
        logger.info("GroqService models reloaded: main=%s, fast=%s", primary_model, fast_model)

    def _get_llms(self, model_task: ModelTask = "main") -> list:
        """Return the list of LLM clients for the given task. 'fast' = 8b for intent/NLP; 'main' = default 70b."""
        return self.llms_fast if model_task == "fast" else self.llms

    def _invoke_llm(
        self,
        prompt: ChatPromptTemplate,
        messages: list,
        question: str,
        model_task: ModelTask = "main",
    ) -> str:
        """
        Call the LLM using the next key in rotation; on failure, try the next until one succeeds.
        model_task: "main" (default) or "fast" for lighter tasks (intent, NLP).
        Auto-downgrades to fast when approaching cost limits.
        """
        from app.services.usage_tracker import UsageTracker
        if model_task == "main" and UsageTracker.get().should_downgrade():
            logger.info("Cost control: auto-downgrading to fast model")
            model_task = "fast"

        llms = self._get_llms(model_task)
        n = len(llms)
        # Which key to try first for this request (round-robin: request 1 → key 0, request 2 → key 1, ...).
        # Use class-level counter so all instances (GroqService and RealtimeGroqService) share the same rotation.
        start_i = GroqService._shared_key_index % n
        current_key_index = GroqService._shared_key_index
        GroqService._shared_key_index += 1  # Next request will use the next key.

        # Log which key we're using (masked for security)
        masked_key = _mask_api_key(GROQ_API_KEYS[start_i])
        logger.info(f"Using API key #{start_i + 1}/{n} (round-robin index: {current_key_index}): {masked_key}")

        last_exc = None
        keys_tried = []
        # Try each key in order starting from start_i (wrap around with % n).
        for j in range(n):
            i = (start_i + j) % n
            keys_tried.append(i)
            try:
                chain = prompt | llms[i]
                response = chain.invoke({"history": messages, "question": question})
                # Log success if we had to fallback to a different key
                if j > 0:
                    masked_success_key = _mask_api_key(GROQ_API_KEYS[i])
                    logger.info(f"Fallback successful: API key #{i + 1}/{n} succeeded: {masked_success_key}")
                # Record token usage
                p, c = _extract_usage(response)
                UsageTracker.get().record(llms[i].model_name, p, c, key_index=i)
                return response.content
            except Exception as e:
                last_exc = e
                masked_failed_key = _mask_api_key(GROQ_API_KEYS[i])

                if is_rate_limit_error(e):
                    logger.warning(f"API key #{i + 1}/{n} rate limited: {masked_failed_key}")
                else:
                    logger.warning(f"API key #{i + 1}/{n} failed: {masked_failed_key} - {str(e)[:100]}")
                # If we have more than one key, try the next one; otherwise raise immediately.
                if n > 1:
                    continue
                else:
                    raise Exception(f"Error getting response from Groq: {str(e)}") from e
        
        # All keys were tried and all failed; raise the last exception.
        masked_all_keys = ", ".join([_mask_api_key(GROQ_API_KEYS[i]) for i in keys_tried])
        logger.error(f"All API keys failed. Tried keys: {masked_all_keys}")
        raise Exception(f"Error getting response from Groq: {str(last_exc)}") from last_exc

    def _invoke_llm_stream(
        self,
        prompt: ChatPromptTemplate,
        messages: list,
        question: str,
        model_task: ModelTask = "main",
    ) -> Iterator[str]:
        """
        Stream LLM response token by token. model_task: "main" or "fast".
        """
        llms = self._get_llms(model_task)
        n = len(llms)
        start_i = GroqService._shared_key_index % n
        current_key_index = GroqService._shared_key_index
        GroqService._shared_key_index += 1

        masked_key = _mask_api_key(GROQ_API_KEYS[start_i])
        logger.info(f"[Stream] Using API key #{start_i + 1}/{n} (round-robin index: {current_key_index}): {masked_key}")

        last_exc = None
        keys_tried = []
        
        for j in range(n):
            i = (start_i + j) % n
            keys_tried.append(i)
            try:
                chain = prompt | llms[i]
                _last_chunk = None
                for chunk in chain.stream({"history": messages, "question": question}):
                    _last_chunk = chunk
                    if hasattr(chunk, 'content') and chunk.content:
                        yield chunk.content
                # Capture usage from final chunk
                if _last_chunk is not None:
                    p, c = _extract_usage(_last_chunk)
                    UsageTracker.get().record(llms[i].model_name, p, c, key_index=i)
                # Log success if we had to fallback
                if j > 0:
                    masked_success_key = _mask_api_key(GROQ_API_KEYS[i])
                    logger.info(f"[Stream] Fallback successful: API key #{i + 1}/{n} succeeded: {masked_success_key}")
                return  # Successfully streamed, exit
                
            except Exception as e:
                last_exc = e
                masked_failed_key = _mask_api_key(GROQ_API_KEYS[i])

                if is_rate_limit_error(e):
                    logger.warning(f"[Stream] API key #{i + 1}/{n} rate limited: {masked_failed_key}")
                else:
                    logger.warning(f"[Stream] API key #{i + 1}/{n} failed: {masked_failed_key} - {str(e)[:100]}")
                
                if n > 1:
                    continue
                else:
                    raise Exception(f"Error streaming response from Groq: {str(e)}") from e
        
        # All keys failed
        masked_all_keys = ", ".join([_mask_api_key(GROQ_API_KEYS[i]) for i in keys_tried])
        logger.error(f"[Stream] All API keys failed. Tried keys: {masked_all_keys}")
        raise Exception(f"Error streaming response from Groq: {str(last_exc)}") from last_exc

    def get_response(
        self,
        question: str,
        chat_history: Optional[List[tuple]] = None,
        soul_context: str = "",
    ) -> str:
        """
        Return the assistant's reply for this question (general chat, no web search).
        Retrieves context from the vector store, builds the prompt, then calls invoke_llm
        which uses the next API key in rotation and falls back to other keys on failure.

        Args:
            soul_context: Optional soul state string (mood, personality, situation) to inject
                          into the system prompt for dynamic personality.
        """
        try:
            # Get relevant chunks from learning data and past chats (bounded token usage).
            # If retrieval fails (e.g. vector store not ready), use empty context so the LLM still answers.
            context = ""
            try:
                retriever = self.vector_store_service.get_retriever(k=10)
                context_docs = retriever.invoke(question)
                context = "\n".join([doc.page_content for doc in context_docs]) if context_docs else ""
            except Exception as e:
                logger.warning(f"Vector store retrieval failed: {str(e)[:100]}. Proceeding with empty context.")

            # Build system message: personality + soul state + current time + retrieved context.
            time_info = get_time_information()

            # If soul context is available, use the dynamic prompt builder
            if soul_context:
                from config import build_dynamic_system_prompt
                system_message = build_dynamic_system_prompt() + f"\n\nCurrent time and date: {time_info}"
                system_message += f"\n\n{soul_context}"
            else:
                system_message = JARVIS_SYSTEM_PROMPT + f"\n\nCurrent time and date: {time_info}"

            style_instruction = _get_response_style_instruction()
            if style_instruction:
                system_message += f"\n\n{style_instruction}"

            if context:
                system_message += f"\n\nRelevant context from your learning data and past conversations:\n{escape_curly_braces(context)}"

            # Prompt template: system message, chat history placeholder, current question.
            prompt = ChatPromptTemplate.from_messages([
                ("system", system_message),
                MessagesPlaceholder(variable_name="history"),
                ("human", "{question}"),
            ])
            # Convert (user, assistant) pairs to LangChain message objects.
            messages = []
            if chat_history:
                for human_msg, ai_msg in chat_history:
                    messages.append(HumanMessage(content=human_msg))
                    messages.append(AIMessage(content=ai_msg))

            # Use next key in rotation; on failure, try remaining keys (same as realtime).
            return self._invoke_llm(prompt, messages, question)
        except Exception as e:
            raise Exception(f"Error getting response from Groq: {str(e)}") from e

    def get_response_stream(
        self,
        question: str,
        chat_history: Optional[List[tuple]] = None,
        soul_context: str = "",
        model_task: ModelTask = "main",
        skip_retrieval: bool = False,
    ) -> Iterator[str]:
        """
        Stream the assistant's reply token by token.
        Same as get_response but yields chunks instead of returning full text.
        
        Args:
            question: User's question
            chat_history: Optional list of (user_msg, assistant_msg) tuples
            soul_context: Optional soul state string to inject into system prompt
            model_task: "main" or "fast" (8b instant for speed)
            skip_retrieval: Skip vector store lookup (for voice fast path)
            
        Yields:
            str: Token chunks as they arrive from the LLM
        """
        try:
            # Get relevant chunks — skip for voice (saves ~50-100ms)
            context = ""
            if not skip_retrieval:
                try:
                    retriever = self.vector_store_service.get_retriever(k=10)
                    context_docs = retriever.invoke(question)
                    context = "\n".join([doc.page_content for doc in context_docs]) if context_docs else ""
                except Exception as e:
                    logger.warning(f"Vector store retrieval failed: {str(e)[:100]}. Proceeding with empty context.")

            # Build system message
            time_info = get_time_information()

            if soul_context:
                from config import build_dynamic_system_prompt
                system_message = build_dynamic_system_prompt() + f"\n\nCurrent time and date: {time_info}"
                system_message += f"\n\n{soul_context}"
            else:
                system_message = JARVIS_SYSTEM_PROMPT + f"\n\nCurrent time and date: {time_info}"

            style_instruction = _get_response_style_instruction()
            if style_instruction:
                system_message += f"\n\n{style_instruction}"

            if context:
                system_message += f"\n\nRelevant context from your learning data and past conversations:\n{escape_curly_braces(context)}"

            # Build prompt template
            prompt = ChatPromptTemplate.from_messages([
                ("system", system_message),
                MessagesPlaceholder(variable_name="history"),
                ("human", "{question}"),
            ])
            
            # Convert chat history to LangChain messages
            messages = []
            if chat_history:
                for human_msg, ai_msg in chat_history:
                    messages.append(HumanMessage(content=human_msg))
                    messages.append(AIMessage(content=ai_msg))

            # Stream the response
            for chunk in self._invoke_llm_stream(prompt, messages, question, model_task=model_task):
                yield chunk
                
        except Exception as e:
            raise Exception(f"Error streaming response from Groq: {str(e)}") from e

    def _get_completion(self, messages: list, model_task: ModelTask = "main") -> str:
        """
        Raw completion using the LLM rotation. model_task: "main" or "fast".
        Used by ProactiveService, GraphService, and NLPService.
        Auto-downgrades to "fast" model when approaching cost limits.
        """
        from app.services.usage_tracker import UsageTracker
        if model_task == "main" and UsageTracker.get().should_downgrade():
            logger.info("Cost control: auto-downgrading to fast model")
            model_task = "fast"

        lc_messages = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                from langchain_core.messages import SystemMessage
                lc_messages.append(SystemMessage(content=content))
            elif role == "assistant":
                lc_messages.append(AIMessage(content=content))
            else:
                lc_messages.append(HumanMessage(content=content))

        llms = self._get_llms(model_task)
        n = len(llms)
        start_i = GroqService._shared_key_index % n
        GroqService._shared_key_index += 1

        last_exc = None
        for j in range(n):
            i = (start_i + j) % n
            try:
                response = llms[i].invoke(lc_messages)
                p, c = _extract_usage(response)
                UsageTracker.get().record(llms[i].model_name, p, c, key_index=i)
                return response.content
            except Exception as e:
                last_exc = e
                if n > 1:
                    continue
                else:
                    raise e
                    
        if last_exc:
            logger.error("Raw completion failed across all keys: %s", last_exc)
            raise last_exc
        return ""

    def background_completion(
        self,
        system: str,
        user: str,
        model_task: ModelTask = "fast",
        timeout: float = 30.0,
    ) -> str:
        """
        Pure-SDK, asyncio-safe completion for use from background (daemon) threads.

        LangChain's ChatGroq.invoke() interacts with the running asyncio event loop
        when called from a plain threading.Thread, causing the event loop to hang.
        This method bypasses LangChain entirely and calls the Groq SDK's sync client
        directly, which is fully thread-safe and asyncio-agnostic.
        """
        import groq as _groq_sdk
        from app.services.usage_tracker import UsageTracker

        if model_task == "main" and UsageTracker.get().should_downgrade():
            model_task = "fast"

        model = self._fast_model if model_task == "fast" else self._main_model
        n = len(GROQ_API_KEYS)
        start_i = GroqService._shared_key_index % n
        GroqService._shared_key_index += 1

        last_exc: Optional[Exception] = None
        for j in range(n):
            i = (start_i + j) % n
            key = GROQ_API_KEYS[i]
            masked = _mask_api_key(key)
            logger.info("background_completion: key #%d/%d %s", i + 1, n, masked)
            try:
                client = _groq_sdk.Groq(api_key=key)
                resp = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user",   "content": user},
                    ],
                    temperature=0.5,
                    timeout=timeout,
                )
                text = resp.choices[0].message.content or ""
                # Record usage
                usage = resp.usage
                if usage:
                    UsageTracker.get().record(model, usage.prompt_tokens, usage.completion_tokens, key_index=i)
                return text
            except Exception as e:
                last_exc = e
                logger.warning("background_completion key #%d failed: %s", i + 1, e)
                if n > 1:
                    continue
                break

        if last_exc:
            raise last_exc
        return ""