from typing import Optional, List, Dict, Any
from typing_extensions import TypedDict
from langchain_core.messages import BaseMessage


class AgentState(TypedDict):
    """
    The state dictionary that gets passed between all nodes in the LangGraph.
    It carries the user's request, the routing decision, context, and the final execution results.
    """
    session_id: str
    user_request: str
    
    # Context injected so nodes don't have to fetch it repeatedly
    session_context: str
    skills_context: str
    personality_context: str
    graph_context: str
    nlp_insight: str              # Intent, sentiment, sarcasm/idiom note (from NLPService)
    
    # Tool history - accumulates across conversation for LLM awareness
    tool_history: List[Dict[str, Any]]  # [{"tool": "name", "result": "...", "timestamp": "..."}]
    
    # Outputs from the Supervisor node
    next_node: str               # "chat", "automation", or "finish"
    
    # Outputs from the Automation node
    command_to_run: str
    skill_name: str
    skill_description: str
    skill_tags: List[str]
    mode: str                    # "run_command", "learn_and_run", "run_code", "learn_and_run_code"
    
    # Outputs from the Code Execution node
    python_code: str
    
    # Outputs from the Tool Use node
    tool_plan: List[Dict[str, Any]]
    tool_results: List[Dict[str, Any]]
    
    # Outputs from the Research node
    research_queries: List[str]
    research_briefing: str
    
    # Final outputs
    assistant_response: str
    execution_result: Dict[str, Any]
    learned_skill: Optional[Dict[str, Any]]
    notify_on_complete: bool
