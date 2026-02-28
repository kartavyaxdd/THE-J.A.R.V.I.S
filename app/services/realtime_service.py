from typing import List, Optional, Iterator, Union
import logging
import os

try:
    from tavily import TavilyClient
except Exception:
    TavilyClient = None
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage

from app.services.groq_service import GroqService, escape_curly_braces
from app.services.vector_store import VectorStoreService
from app.utils.time_info import get_time_information
from app.utils.retry import with_retry
from config import JARVIS_SYSTEM_PROMPT, TAVILY_API_KEY

logger = logging.getLogger("J.A.R.V.I.S")


class RealtimeGroqService(GroqService):
    """
    Groq service with Tavily web search augmentation.
    Falls back to normal LLM behavior when search is unavailable.
    """

    def __init__(self, vector_store_service: VectorStoreService):
        super().__init__(vector_store_service)
        # Prefer config-loaded key (dotenv already resolved), fallback to environment.
        tavily_api_key = (TAVILY_API_KEY or os.getenv("TAVILY_API_KEY", "")).strip()
        if tavily_api_key and TavilyClient is not None:
            self.tavily_client = TavilyClient(api_key=tavily_api_key)
            logger.info("Tavily search client initialized successfully")
        elif tavily_api_key and TavilyClient is None:
            self.tavily_client = None
            logger.warning("tavily-python is not installed. Realtime search disabled.")
        else:
            self.tavily_client = None
            logger.warning("TAVILY_API_KEY not set. Realtime search will be unavailable.")

    def search_tavily(self, query: str, num_results: int = 5) -> str:
        if not self.tavily_client:
            return ""

        try:
            response = with_retry(
                lambda: self.tavily_client.search(
                    query=query,
                    search_depth="basic",
                    max_results=num_results,
                    include_answer=False,
                    include_raw_content=False,
                ),
                max_retries=3,
                initial_delay=1.0,
            )
        except Exception as e:
            logger.warning("Tavily search failed: %s", e)
            return ""

        results = response.get("results", [])
        if not results:
            return ""

        lines = [f"Search results for '{query}':", "[start]"]
        for result in results[:num_results]:
            title = result.get("title", "No title")
            content = result.get("content", "No description")
            url = result.get("url", "")
            lines.append(f"Title: {title}")
            lines.append(f"Description: {content}")
            if url:
                lines.append(f"URL: {url}")
        lines.append("[end]")
        return "\n".join(lines)

    def get_response(
        self,
        question: str,
        chat_history: Optional[List[tuple]] = None,
    ) -> str:
        try:
            search_results = self.search_tavily(question, num_results=5)

            context = ""
            try:
                retriever = self.vector_store_service.get_retriever(k=10)
                context_docs = retriever.invoke(question)
                context = "\n".join([doc.page_content for doc in context_docs]) if context_docs else ""
            except Exception as retrieval_err:
                logger.warning("Vector store retrieval failed: %s", retrieval_err)

            time_info = get_time_information()
            system_message = JARVIS_SYSTEM_PROMPT + f"\n\nCurrent time and date: {time_info}"

            if search_results:
                system_message += (
                    f"\n\nRealtime web search results:\n{escape_curly_braces(search_results)}"
                )

            if context:
                system_message += (
                    f"\n\nRelevant context from your learning data and past conversations:\n"
                    f"{escape_curly_braces(context)}"
                )

            prompt = ChatPromptTemplate.from_messages([
                ("system", system_message),
                MessagesPlaceholder(variable_name="history"),
                ("human", "{question}"),
            ])

            messages = []
            if chat_history:
                for human_msg, ai_msg in chat_history:
                    messages.append(HumanMessage(content=human_msg))
                    messages.append(AIMessage(content=ai_msg))

            return self._invoke_llm(prompt, messages, question)
        except Exception as e:
            raise Exception(f"Error getting response from Realtime Groq: {str(e)}") from e

    def stream_response(
        self,
        question: str,
        chat_history: Optional[List[tuple]] = None,
    ) -> Iterator[Union[str, dict]]:
        """Stream realtime response token-by-token with web search. Yields dicts for search metadata and str for text."""
        try:
            search_results = self.search_tavily(question, num_results=5)

            context = ""
            try:
                retriever = self.vector_store_service.get_retriever(k=10)
                context_docs = retriever.invoke(question)
                context = "\n".join([doc.page_content for doc in context_docs]) if context_docs else ""
            except Exception as retrieval_err:
                logger.warning("Vector store retrieval failed: %s", retrieval_err)

            if search_results:
                yield {"_search_results": search_results}

            time_info = get_time_information()
            system_message = JARVIS_SYSTEM_PROMPT + f"\n\nCurrent time and date: {time_info}"

            if search_results:
                system_message += (
                    f"\n\nRealtime web search results:\n{escape_curly_braces(search_results)}"
                )

            if context:
                system_message += (
                    f"\n\nRelevant context from your learning data and past conversations:\n"
                    f"{escape_curly_braces(context)}"
                )

            prompt = ChatPromptTemplate.from_messages([
                ("system", system_message),
                MessagesPlaceholder(variable_name="history"),
                ("human", "{question}"),
            ])

            messages = []
            if chat_history:
                for human_msg, ai_msg in chat_history:
                    messages.append(HumanMessage(content=human_msg))
                    messages.append(AIMessage(content=ai_msg))

            for chunk in self._invoke_llm_stream(prompt, messages, question):
                yield chunk
        except Exception as e:
            raise Exception(f"Error streaming response from Realtime Groq: {str(e)}") from e
