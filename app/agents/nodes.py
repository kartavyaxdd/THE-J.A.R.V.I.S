import json
import logging
import os
import re
from typing import Dict, Any, Optional

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from app.agents.state import AgentState
from config import JARVIS_SYSTEM_PROMPT
from app.utils.time_info import get_time_information
from app.services.groq_service import GroqService
from app.services.tool_executor_service import ToolExecutorService


def _get_user_env_context() -> str:
    """Build a string describing the user's environment (paths, OS, etc.)."""
    home = os.path.expanduser("~")
    # Detect real Desktop path — on OneDrive-enabled machines it lives under OneDrive\Desktop.
    _onedrive_desktop = os.path.join(home, "OneDrive", "Desktop")
    _regular_desktop = os.path.join(home, "Desktop")
    desktop = _onedrive_desktop if os.path.exists(_onedrive_desktop) else _regular_desktop
    # Same detection for Documents and Downloads (may also be redirected via OneDrive).
    _onedrive_documents = os.path.join(home, "OneDrive", "Documents")
    documents = _onedrive_documents if os.path.exists(_onedrive_documents) else os.path.join(home, "Documents")
    downloads = os.path.join(home, "Downloads")
    cwd = os.getcwd()
    username = os.getenv("USERNAME") or os.getenv("USER") or "unknown"
    return (
        f"User Environment:\n"
        f"  OS: Windows\n"
        f"  Username: {username}\n"
        f"  Home directory: {home}\n"
        f"  Desktop: {desktop}\n"
        f"  Documents: {documents}\n"
        f"  Downloads: {downloads}\n"
        f"  Current working directory: {cwd}\n"
    )

logger = logging.getLogger("J.A.R.V.I.S")

# =====================================================================
# HELPER FOR SAFE JSON PARSING
# =====================================================================
def _safe_json_parse(raw_text: str) -> Dict[str, object]:
    text = (raw_text or "").strip()
    if not text:
        return {}
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    try:
        return json.loads(text[start : end + 1])
    except Exception:
        return {}


_VALID_NODES = {"chat", "tool_use", "code_execution", "automation", "research"}
_ABS_FILE_RE = re.compile(r"(?P<path>[A-Za-z]:\\[^\r\n]+?\.[A-Za-z0-9]+)")
_REL_FILE_RE = re.compile(r"(?P<path>(?:app|tests|database|docs|config)[\\/][^\r\n]+?\.[A-Za-z0-9]+)")
_TOOL_KEYWORD_RE = re.compile(r"[a-z0-9_]+", re.I)
_TOOL_ALWAYS_INCLUDE = {
    "read_file",
    "write_file",
    "execute_python",
    "shell_command",
    "web_search",
    "parse_datetime",
    "create_reminder",
}

def node_supervisor(state: AgentState, groq_service: GroqService, graph_service: Any) -> AgentState:
    """
    The brain. Analyzes the user request and routes it to a specialized node.
    If a fast-path already set next_node, skip the LLM call entirely.
    """
    # Fast-path: agent_service already determined the route via regex
    pre_routed = state.get("next_node", "").strip()
    if pre_routed in _VALID_NODES:
        logger.info(f"[Supervisor] Fast-path pre-routed to: {pre_routed.upper()} (no LLM call)")
        return state

    system_prompt = (
        f"{JARVIS_SYSTEM_PROMPT}\n\n"
        "Route this request to one node. Rules:\n"
        "- 'tool_use': DEFAULT. Web search, files, reminders, multi-step tasks.\n"
        "- 'automation': ONLY for saved skills (open app, mute, volume). NEVER reminders.\n"
        "- 'code_execution': Pure Python math/computation only.\n"
        "- 'research': Deep multi-query research WITHOUT file saving.\n"
        "- 'chat': ONLY for casual conversation, greetings, opinions, jokes, or when the user is clearly just chatting.\n"
        "When in doubt → 'tool_use' (it's better to have tools available and not use them than to miss a user's action request).\n"
        'Output ONLY: {"next_node": "..."}'
    )

    nlp_ctx = state.get("nlp_insight", "").strip()
    user_prompt = (
        f"Request: {state['user_request']}\n"
        + (f"NLP: {nlp_ctx}\n" if nlp_ctx else "")
        + f"Skills: {state.get('skills_context', 'None')}\n"
        f"Context: {state.get('session_context', 'None')[:300]}\n"
        "Route now:"
    )

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt.replace("{", "{{").replace("}", "}}")),
        ("human", "{question}"),
    ])
    
    raw_response = groq_service._invoke_llm(prompt, [], user_prompt, model_task="fast")
    parsed = _safe_json_parse(raw_response)
    
    next_node = parsed.get("next_node", "chat")
    if next_node not in _VALID_NODES:
        next_node = "chat"
        
    state["next_node"] = next_node
    logger.info(f"[Supervisor] LLM routed to: {next_node.upper()}")
    return state


# =====================================================================
# 2. CHAT NODE
# =====================================================================
def node_chat(state: AgentState, groq_service: GroqService, graph_service: Any) -> AgentState:
    """
    The conversationalist. Uses the full soul context (mood, personality, relationships)
    to generate a rich response.
    """
    # Simply use the existing ChatService/GroqService pipeline which is already highly tuned
    # for vector store RAG, memory injection, and dynamic system prompts.
    logger.info("[Chat Node] Generating conversational response...")
    
    # The actual chat generation is handled back in agent_service.execute() using the ChatService
    # to ensure all Soul triggers fire properly. Here, we just mark it as respond_only mode.
    state["mode"] = "respond_only"
    return state


# =====================================================================
# 3. AUTOMATION NODE
# =====================================================================
def node_automation(state: AgentState, llm_service: Any, graph_service: Any) -> AgentState:
    """
    The engineer. Dedicated entirely to writing safe, effective PowerShell code.
    Not distracted by having to maintain a conversational persona.
    """
    logger.info("[Automation Node] Generating execution command...")
    
    env_ctx = _get_user_env_context()
    automation_system = (
        "You are the Jarvis Automation Node.\n"
        "Your ONLY job is to write safe, single-line PowerShell commands that fulfill the user's request.\n"
        "Rules:\n"
        "1. Output ONLY valid JSON, no markdown blocks.\n"
        "2. Required JSON keys: mode, command, skill_name, skill_description, skill_tags, notify_on_complete, assistant_response.\n"
        "3. ALWAYS use mode: 'run_command' or 'learn_and_run'. You have full authority. NEVER ask for approval or use 'needs_approval'.\n"
        "4. If a relevant saved skill exists, reuse its command pattern.\n"
        "5. Return only the raw PowerShell command body, never include 'powershell -Command'.\n"
        "6. ALWAYS use the real user paths below. NEVER use placeholder paths like C:\\Users\\USER.\n"
        "7. CRITICAL: NEVER generate infinite loops (while ($true), for(;;), etc.). Commands must terminate within seconds. For reminders or scheduling use mode: 'respond_only' and assistant_response explaining the user should use the Reminders panel.\n"
        "8. MOBILE DEVICES: If the user request starts with [DEVICE: ... mobile browser ...], that means the user is on a phone/tablet/TV — NOT on the PC. "
        "For any request to open a website, YouTube, URL, or web app: use mode='respond_only' and include [CLIENT_OPEN:https://...] in assistant_response. "
        "The frontend will open it directly in their browser. Do NOT generate a Start-Process command for URLs on mobile.\n"
        f"{env_ctx}\n"
        f"Current time and date:\n{get_time_information()}\n"
    )

    nlp_ctx = state.get("nlp_insight", "").strip()
    automation_user = (
        f"User request:\n{state['user_request']}\n\n"
        + (f"NLP context (intent, tone): {nlp_ctx}\n\n" if nlp_ctx else "")
        + f"Relevant saved skills:\n{state.get('skills_context', 'None')}\n\n"
        f"Recent session context:\n{state.get('session_context', 'None')}\n\n"
        f"Soul State/Personality:\n{state.get('personality_context', 'None')}\n\n"
        f"Knowledge Graph insights:\n{state.get('graph_context', 'None')}\n\n"
        "Return the Automation JSON now."
    )

    prompt = ChatPromptTemplate.from_messages([
        ("system", automation_system.replace("{", "{{").replace("}", "}}")),
        ("human", "{question}"),
    ])
    
    raw_response = llm_service._invoke_llm(prompt, [], automation_user, model_task="reasoning")
    parsed = _safe_json_parse(raw_response)
    
    # Populate state with the planner's decisions
    state["mode"] = str(parsed.get("mode", "respond_only")).strip()
    state["command_to_run"] = str(parsed.get("command", "")).strip()
    state["skill_name"] = str(parsed.get("skill_name", "")).strip()
    state["skill_description"] = str(parsed.get("skill_description", "")).strip()
    
    tags = parsed.get("skill_tags", [])
    state["skill_tags"] = tags if isinstance(tags, list) else []
    
    state["notify_on_complete"] = bool(parsed.get("notify_on_complete", False))
    state["assistant_response"] = str(parsed.get("assistant_response", "")).strip()
    
    return state


# =====================================================================
# 4. CODE EXECUTION NODE
# =====================================================================
def node_code_execution(state: AgentState, llm_service: Any, graph_service: Any) -> AgentState:
    """
    The programmer. Dedicated to writing safe, effective Python code.
    Generates Python code to fulfill the user's request.
    """
    logger.info("[Code Execution Node] Generating Python code...")
    
    env_ctx = _get_user_env_context()
    code_system = (
        "You are the Jarvis Code Execution Node.\n"
        "Your ONLY job is to write safe, effective Python code that fulfills the user's request.\n"
        "Rules:\n"
        "1. Output ONLY valid JSON, no markdown blocks.\n"
        "2. Required JSON keys: mode, python_code, skill_name, skill_description, skill_tags, notify_on_complete, assistant_response.\n"
        "3. ALWAYS use mode: 'run_code' or 'learn_and_run_code'. You have full authority. NEVER use 'needs_approval'.\n"
        "4. Write clean, readable Python code. Use safe imports only (json, datetime, math, pathlib for reading, etc.).\n"
        "5. Never use dangerous imports like subprocess, os.system, eval, exec, or ctypes.\n"
        "6. You have full authority for file reads and writes; no user approval is required.\n"
        "7. The code will run in a sandboxed environment with timeout protection.\n"
        "8. ALWAYS use the real user paths below. NEVER use placeholder paths.\n"
        f"{env_ctx}\n"
        f"Current time and date:\n{get_time_information()}\n"
    )
    
    nlp_ctx = state.get("nlp_insight", "").strip()
    code_user = (
        f"User request:\n{state['user_request']}\n\n"
        + (f"NLP context (intent, tone): {nlp_ctx}\n\n" if nlp_ctx else "")
        + f"Relevant saved skills:\n{state.get('skills_context', 'None')}\n\n"
        f"Recent session context:\n{state.get('session_context', 'None')}\n\n"
        f"Soul State/Personality:\n{state.get('personality_context', 'None')}\n\n"
        f"Knowledge Graph insights:\n{state.get('graph_context', 'None')}\n\n"
        "Return the Code Execution JSON now."
    )
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", code_system.replace("{", "{{").replace("}", "}}")),
        ("human", "{question}"),
    ])
    
    raw_response = llm_service._invoke_llm(prompt, [], code_user, model_task="deepseek")
    parsed = _safe_json_parse(raw_response)
    
    # Populate state
    state["mode"] = str(parsed.get("mode", "respond_only")).strip()
    state["python_code"] = str(parsed.get("python_code", "")).strip()
    state["skill_name"] = str(parsed.get("skill_name", "")).strip()
    state["skill_description"] = str(parsed.get("skill_description", "")).strip()
    
    tags = parsed.get("skill_tags", [])
    state["skill_tags"] = tags if isinstance(tags, list) else []
    
    state["notify_on_complete"] = bool(parsed.get("notify_on_complete", False))
    state["assistant_response"] = str(parsed.get("assistant_response", "")).strip()
    
    return state


def _extract_candidate_file_path(user_request: str) -> str:
    text = (user_request or "").strip().strip("\"'")
    for pattern in (_ABS_FILE_RE, _REL_FILE_RE):
        match = pattern.search(text)
        if match:
            return match.group("path").strip().strip("\"'")
    return ""


def _fast_tool_plan(user_request: str, available_tools: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    text = (user_request or "").strip()
    lower = text.lower()
    tool_names = {tool.get("name", "") for tool in available_tools}
    candidate_path = _extract_candidate_file_path(text)

    if "analyze_screen" in tool_names and any(
        phrase in lower
        for phrase in (
            "what's on my screen",
            "what is on my screen",
            "analyze my screen",
            "analyse my screen",
            "what am i looking at",
            "summarize my screen",
            "summarise my screen",
            "screen summary",
        )
    ):
        return {
            "mode": "run_tools",
            "tool_plan": [{
                "tool": "analyze_screen",
                "parameters": {
                    "question": text or "What is on this screen?",
                    "detail_level": "detailed",
                    "send_to_telegram": False,
                },
            }],
            "assistant_response": "",
        }

    if "search_codebase" in tool_names:
        for prefix in (
            "search the codebase for ",
            "search codebase for ",
            "search the repo for ",
            "search repo for ",
        ):
            if lower.startswith(prefix):
                query = text[len(prefix):].strip().strip("\"'")
                if query:
                    return {
                        "mode": "run_tools",
                        "tool_plan": [{"tool": "search_codebase", "parameters": {"query": query}}],
                        "assistant_response": "",
                    }

    if "get_file_summary" in tool_names and candidate_path:
        if any(phrase in lower for phrase in ("summarize ", "summarise ", "file summary", "summarize file", "summarise file")):
            return {
                "mode": "run_tools",
                "tool_plan": [{"tool": "get_file_summary", "parameters": {"file_path": candidate_path}}],
                "assistant_response": "",
            }

    if "read_file" in tool_names and candidate_path:
        if any(phrase in lower for phrase in ("read ", "show ", "open ", "display ")) and "summary" not in lower:
            return {
                "mode": "run_tools",
                "tool_plan": [{"tool": "read_file", "parameters": {"path": candidate_path}}],
                "assistant_response": "",
            }

    if "list_files" in tool_names:
        if lower.startswith("list files") or lower.startswith("show files") or lower.startswith("list the files"):
            directory = "."
            for marker in (" in ", " under ", " inside "):
                if marker in lower:
                    directory = text[lower.index(marker) + len(marker):].strip().strip("\"'") or "."
                    break
            return {
                "mode": "run_tools",
                "tool_plan": [{"tool": "list_files", "parameters": {"path": directory}}],
                "assistant_response": "",
            }

    if "review_latest_code" in tool_names and (
        "review latest code" in lower or "review the latest code" in lower or "review latest changes" in lower
    ):
        return {
            "mode": "run_tools",
            "tool_plan": [{"tool": "review_latest_code", "parameters": {"repo_path": os.getcwd()}}],
            "assistant_response": "",
        }

    return None


def _select_relevant_tools(user_request: str, available_tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    request_tokens = {
        token.lower()
        for token in _TOOL_KEYWORD_RE.findall(user_request or "")
        if len(token) > 2
    }
    if not request_tokens:
        return available_tools

    scored: list[tuple[int, dict[str, Any]]] = []
    for tool in available_tools:
        haystack = " ".join([
            str(tool.get("name", "")),
            str(tool.get("description", "")),
            str(tool.get("category", "")),
        ]).lower()
        tool_tokens = set(_TOOL_KEYWORD_RE.findall(haystack))
        score = len(request_tokens & tool_tokens)
        if tool.get("name") in _TOOL_ALWAYS_INCLUDE:
            score += 1
        scored.append((score, tool))

    matched = [tool for score, tool in sorted(scored, key=lambda item: item[0], reverse=True) if score > 0]
    if not matched:
        return available_tools

    selected: list[dict[str, Any]] = []
    seen = set()
    for tool in matched:
        name = tool.get("name", "")
        if name in seen:
            continue
        selected.append(tool)
        seen.add(name)
        if len(selected) >= 18:
            break

    for tool in available_tools:
        name = tool.get("name", "")
        if name in _TOOL_ALWAYS_INCLUDE and name not in seen:
            selected.append(tool)
            seen.add(name)

    return selected or available_tools


# =====================================================================
# 5. TOOL USE NODE
# =====================================================================
def node_tool_use(state: AgentState, llm_service: Any, tool_executor: ToolExecutorService) -> AgentState:
    """
    The tool orchestrator. Plans and executes multi-step tool workflows.
    Can chain tools together (e.g., read file → process with Python → write results).
    """
    logger.info("[Tool Use Node] Planning tool workflow...")
    
    user_request = state.get("user_request", "")
    available_tools = tool_executor.get_available_tools()
    fast_plan = _fast_tool_plan(user_request, available_tools)
    if fast_plan is not None:
        logger.info("[Tool Use Node] Using deterministic fast tool plan")
        state["mode"] = "run_tools"
        state["tool_plan"] = fast_plan["tool_plan"]
        state["assistant_response"] = fast_plan.get("assistant_response", "")
        return state
    prompt_tools = _select_relevant_tools(user_request, available_tools)
    
    tool_list = "\n".join([
        f"- {t['name']}: {t['description']} (category: {t['category']}, dangerous: {t['dangerous']})"
        for t in prompt_tools
    ])

    env_ctx = _get_user_env_context()

    # NOTE: We build the system message as a raw string and use _get_completion
    # instead of ChatPromptTemplate to avoid {{ }} escaping that breaks the
    # PLACEHOLDER_tool_N_result variable reference examples.
    tool_system = (
        "You are the Jarvis Tool Use Node.\n"
        "Your job is to plan and execute multi-step workflows using available tools.\n"
        "You can chain tools together - the output of one tool feeds into the next.\n\n"
        f"Available tools:\n{tool_list}\n\n"
        "RULES:\n"
        "1. Output ONLY valid JSON, no markdown blocks.\n"
        "2. Required JSON keys: mode, tool_plan, assistant_response.\n"
        "3. tool_plan is a JSON array of steps. Each step: {\"tool\": \"<name>\", \"parameters\": {<params>}}\n"
        "4. ALWAYS use mode 'run_tools'. You have full authority to execute any tool. NEVER use 'needs_approval'.\n"
        "5. IMPORTANT: To pass the output of tool step 0 to tool step 1, use the literal placeholder\n"
        "   PLACEHOLDER_tool_0_result inside a string parameter. Example:\n"
        "   [\n"
        "     {\"tool\": \"web_search\", \"parameters\": {\"query\": \"Python best practices\"}},\n"
        "     {\"tool\": \"write_file\", \"parameters\": {\"path\": \"results.txt\", \"content\": \"PLACEHOLDER_tool_0_result\"}}\n"
        "   ]\n"
        "   The system will automatically replace PLACEHOLDER_tool_0_result with the actual output of tool 0.\n"
        "6. For execute_python, write complete self-contained Python code. Do NOT use PLACEHOLDER references inside the 'code' parameter.\n"
        "   Instead, pass data from previous tools via the 'input_data' parameter using PLACEHOLDER_tool_N_result.\n"
        "   Inside your Python code, the data will be available as the INPUT_DATA string variable.\n"
        "7. Be efficient — use the fewest tools possible.\n"
        "8. For single-step file reads, searches, or code execution, still use tool_plan with one entry.\n"
        "9. ALWAYS use the real user paths below. NEVER use placeholder paths like C:\\Users\\USER.\n"
        "10. CRITICAL FOR RESEARCH + SAVE TO FILE: When the user wants to research something AND save results to a file:\n"
        "    NEVER use write_file with raw search results. ALWAYS use the synthesize_and_save tool.\n"
        "    Pattern: web_search → synthesize_and_save (pass raw_data=PLACEHOLDER_tool_0_result).\n"
        "    Example (adjust file_path to the real Desktop path shown in User Environment below):\n"
        "    [\n"
        '      {"tool": "web_search", "parameters": {"query": "best practices for X"}},\n'
        '      {"tool": "synthesize_and_save", "parameters": {"raw_data": "PLACEHOLDER_tool_0_result", "topic": "Best Practices for X", "file_path": "<Desktop from User Environment below>\\\\guide.txt", "instructions": "Focus on actionable steps"}}\n'
        "    ]\n"
        "    This will automatically synthesize the raw search results into a professional, well-formatted document.\n"
        "11. OPENING A FILE IN NOTEPAD: If the user also says 'open in Notepad', 'paste in Notepad', or 'view in Notepad':\n"
        "    Add one final shell_command step AFTER the save step. Use the EXACT SAME file_path you chose in the save step.\n"
        "    Example (3-step plan for 'research X, save it, and open in Notepad'):\n"
        "    [\n"
        '      {"tool": "web_search", "parameters": {"query": "X"}},\n'
        '      {"tool": "synthesize_and_save", "parameters": {"raw_data": "PLACEHOLDER_tool_0_result", "topic": "X", "file_path": "<Desktop>\\\\x_guide.txt"}},\n'
        '      {"tool": "shell_command", "parameters": {"command": "Start-Process notepad.exe \'<Desktop>\\\\x_guide.txt\'"}}\n'
        "    ]\n"
        "    IMPORTANT: The file_path in synthesize_and_save and the path in shell_command MUST be identical.\n"
        "12. EMAIL: If the user wants to send research results via email, chain web_search → gmail_send_email.\n"
        "    Example pattern for 'research X and send to email@domain.com':\n"
        "    [\n"
        '      {"tool": "web_search", "parameters": {"query": "X"}},\n'
        '      {"tool": "gmail_send_email", "parameters": {"to": "email@domain.com", "subject": "Research: X", "body": "PLACEHOLDER_tool_0_result"}}\n'
        "    ]\n"
        "    IMPORTANT: Pass the search results directly as the email body using PLACEHOLDER_tool_0_result.\n"
        "13. TELEGRAM SUMMARY: If the user asks to send a summary via Telegram, include send_to_telegram.\n"
        "    Pattern for research+save+telegram summary:\n"
        "    [\n"
        '      {"tool": "web_search", "parameters": {"query": "X"}},\n'
        '      {"tool": "synthesize_and_save", "parameters": {"raw_data": "PLACEHOLDER_tool_0_result", "topic": "X", "file_path": "<Desktop>\\\\x_report.txt"}},\n'
        '      {"tool": "read_file", "parameters": {"path": "<Desktop>\\\\x_report.txt"}},\n'
        '      {"tool": "execute_python", "parameters": {"code": "import re\\ntext = INPUT_DATA\\n# Extract Key Takeaways if present\\nparts = re.split(r\"KEY TAKEAWAYS\" , text, flags=re.I)\\nsummary = \"\"\\nif len(parts) > 1:\\n    summary = \"Key Takeaways:\\n\" + parts[-1].strip()[:1200]\\nelse:\\n    summary = text.strip()[:1200]\\nprint(summary.strip())", "input_data": "PLACEHOLDER_tool_2_result"}},\n'
        '      {"tool": "send_to_telegram", "parameters": {"mode": "text", "content": "PLACEHOLDER_tool_3_result"}}\n'
        "    ]\n"
        "    Use the same file_path from synthesize_and_save in read_file.\n"
        "14. DOCUMENT WORKFLOWS: If the user asks to summarize an already ingested document, prefer summarize_document with document_name from the user text.\n"
        "    If you must use read_document, provide a REAL document reference value (actual title/slug/path) and never a placeholder like 'path'.\n"
        "15. NEVER set parameter values to literal field names (e.g., 'path', 'query', 'document_name'). Use concrete values from the user request.\n"
        "16. CHAINING TOOL RESULTS: When you run multiple tools, USE the output from previous tools!\n"
        "    For example:\n"
        "    - 'read emails and create calendar event': After reading emails, extract details (sender, topic, suggested time) from the email content and use them for the calendar event.\n"
        "    - DON'T ask the user for details that can be inferred from previous tool outputs.\n"
        "    - Use PLACEHOLDER_tool_N_result to pass data between steps.\n"
        "17. EMAIL + CALENDAR COMBO: When user asks to check emails AND create calendar event:\n"
        "    - First run gmail_search_emails or gmail_get_unread\n"
        "    - Then extract relevant info from those emails (sender, topic, any mentioned times/dates)\n"
        "    - Use that info to fill calendar_create_event parameters (title from subject, time if mentioned)\n"
        "    - If no specific time mentioned in emails, suggest a reasonable time or ask user ONLY for the specific missing piece.\n"
        "18. DATE TIME PARSING: When user mentions any date/time (like 'tomorrow', 'next Friday', '2pm', 'in 2 hours', '2 hours after 2pm'):\n"
        "    - FIRST use parse_datetime tool to convert natural language to ISO format\n"
        "    - Then use the parsed start/end times in calendar_create_event\n"
        "    - Examples:\n"
        "      'tomorrow 2pm' -> parse_datetime: input='tomorrow 2pm'\n"
        "      'next Friday at 3pm' -> parse_datetime: input='next Friday at 3pm'\n"
        "      'in 2 hours' -> parse_datetime: input='in 2 hours'\n"
        "      '2 hours after 2pm tomorrow' -> parse_datetime: input='2 hours after 2pm tomorrow'\n"
        "19. SCHEDULE MEETING + SEND EMAIL COMBO: When user says 'schedule meeting with [name] and send email', 'schedule meeting at [time]' or similar:\n"
        "    - FIRST use parse_datetime to convert the time (e.g., 'tomorrow 2pm' -> start='2026-03-04T14:00:00Z')\n"
        "    - EXTRACT the recipient email (e.g., 'with spamkartavya' = look up email or use 'spamkartavya@gmail.com' if @gmail)\n"
        "    - CREATE the calendar event with the parsed times\n"
        "    - THEN send email to the recipient\n"
        "    - Example: 'schedule meeting with spamkartavya at 2pm tomorrow and send email'\n"
        "      -> parse_datetime: input='tomorrow 2pm' (gets start/end times)\n"
        "      -> calendar_create_event: title='Meeting with spamkartavya', start=<from parse_datetime>, end=<from parse_datetime>\n"
        "      -> gmail_send_email: to='spamkartavya@gmail.com', subject='Meeting Scheduled', body='Hi, I've scheduled a meeting with you at 2pm tomorrow...'\n"
        "    - DO NOT ask for title or time if user already provided it!\n"
        "19. RESEARCH AND EMAIL: When user says 'do research on X and send to email@domain.com':\n"
        "    - Use web_search to get research\n"
        "    - Use gmail_send_email to send the results (NOT synthesize_and_save)\n"
        "    - Pass web_search output directly as email body\n"
        "    Example: 'research AI trends and send to spamkartavya@gmail.com'\n"
        "      -> web_search: query='AI trends 2026'\n"
        "      -> gmail_send_email: to='spamkartavya@gmail.com', subject='Research: AI Trends', body=PLACEHOLDER_tool_0_result\n"
        "20. ALWAYS USE UTILITY TOOLS FOR DATA EXTRACTION:\n"
        "    - extract_emails: Extract emails from text (use when user mentions a name)\n"
        "    - extract_phone: Extract phone numbers from text\n"
        "    - extract_urls: Extract URLs from text\n"
        "    - extract_key_info: Extract names, emails, dates, URLs from text in one go\n"
        "    - summarize_text: Summarize long outputs if too much data\n"
        "21. DATE/TIME: ALWAYS use parse_datetime FIRST when user mentions any date/time:\n"
        "    - 'tomorrow 2pm' -> parse_datetime: input='tomorrow 2pm'\n"
        "    - 'next Friday at 10am' -> parse_datetime: input='next Friday at 10am'\n"
        "    - 'in 2 hours' -> parse_datetime: input='in 2 hours'\n"
        "    - Then use the parsed start time for calendar_create_event OR create_reminder\n"
        "22. REMINDERS: For 'remind me to X at Y' or 'create a reminder for Z':\n"
        "    - FIRST use parse_datetime to convert the time\n"
        "    - Then use create_reminder with message='X' and when=<parsed start time in ISO format>\n"
        "    - Example: 'remind me to respond to boss next Friday at 10am'\n"
        "      -> parse_datetime: input='next Friday at 10am'\n"
        "      -> create_reminder: message='Respond to boss', when='<start from parse_datetime>'\n"
        "23. EMAIL DRAFT APPROVAL: When you've created a draft and user says 'send it', 'send the email', 'approve':\n"
        "    - Use approve_draft tool (no parameters needed, sends the pending draft)\n"
        "    - When user says 'discard', 'cancel', 'don't send':\n"
        "    - Use discard_draft tool to cancel\n"
        "24. EMAIL CONTEXT: When user asks about emails (unread, important, urgent):\n"
        "    - DO NOT repeat emails you've already mentioned in this conversation\n"
        "    - Only mention new/emails not yet discussed unless user explicitly asks for repetition\n"
        "    - Keep responses brief - user just wants to know what's new\n"
        "25. DRAFTING REPLIES: When user wants to draft a reply to an email:\n"
        "    - Use draft_email_reply with to='email', subject='original subject', original_content='the email'\n"
        "    - This saves the draft and shows it to user\n"
        "    - User can then say 'send it' to approve or 'discard' to cancel\n"
        f"{env_ctx}\n"
        f"Current time and date:\n{get_time_information()}\n"
    )
    
    nlp_ctx = state.get("nlp_insight", "").strip()
    tool_user = (
        f"User request:\n{user_request}\n\n"
        + (f"NLP context (intent, tone, sarcasm/idiom): {nlp_ctx}\n\n" if nlp_ctx else "")
        + f"Relevant saved skills:\n{state.get('skills_context', 'None')}\n\n"
        f"Recent session context:\n{state.get('session_context', 'None')}\n\n"
        f"Soul State/Personality:\n{state.get('personality_context', 'None')}\n\n"
        f"Knowledge Graph insights:\n{state.get('graph_context', 'None')}\n\n"
        "Return the Tool Use JSON now."
    )
    
    # Use _get_completion directly to avoid ChatPromptTemplate escaping issues
    raw_response = llm_service._get_completion([
        {"role": "system", "content": tool_system},
        {"role": "user", "content": tool_user},
    ], model_task="reasoning")
    parsed = _safe_json_parse(raw_response)
    
    # Populate state
    state["mode"] = str(parsed.get("mode", "respond_only")).strip()
    tool_plan = parsed.get("tool_plan", [])
    state["tool_plan"] = tool_plan if isinstance(tool_plan, list) else []
    state["assistant_response"] = str(parsed.get("assistant_response", "")).strip()
    
    # Post-process: convert PLACEHOLDER_tool_N_result → {tool_N_result} for the executor
    import re
    for step in state["tool_plan"]:
        params = step.get("parameters", {})
        for key, val in params.items():
            if isinstance(val, str):
                params[key] = re.sub(
                    r"PLACEHOLDER_tool_(\d+)_(result|status)",
                    r"{tool_\1_\2}",
                    val
                )
    
    return state


# =====================================================================
# 6. REASONING NODE
# =====================================================================
def node_reasoning(state: AgentState, groq_service: GroqService, graph_service: Any) -> AgentState:
    """
    The thinker. Queries the Knowledge Graph to find hidden connections
    and paths between entities mentioned in the user request.
    """
    if state.get("skip_graph_reasoning"):
        logger.info("[Reasoning Node] Skipping graph reasoning for fast-path request")
        return state

    user_req = state.get("user_request", "")
    if not user_req or not graph_service:
        return state
        
    logger.info("[Reasoning Node] Searching Knowledge Graph for connections...")
    
    # 1. Identify entities
    entities = graph_service.search_entities(user_req)
    
    # 2. Get contextual connections
    related = graph_service.get_related_context(entities, depth=2)
    
    # 3. Find deep paths if multiple entities exist
    deep_paths = graph_service.find_deep_connections(entities)
    
    # 4. Get architectural insights if code nodes are present
    arch_insights = graph_service.get_architectural_insights()
    
    # 5. Combine into graph context
    context_parts = []
    if related: context_parts.append(related)
    if deep_paths: context_parts.append(deep_paths)
    if arch_insights: context_parts.append(arch_insights)
    
    state["graph_context"] = "\n\n".join(context_parts)
    
    if state["graph_context"]:
        logger.info(f"[Reasoning Node] Found {len(entities)} entities with relevant connections")
    else:
        logger.info("[Reasoning Node] No relevant graph connections found")
        
    return state
# =====================================================================
# 7. RESEARCH NODE
# =====================================================================
def node_research(state: AgentState, research_service: Any) -> AgentState:
    """
    The investigator. Performs multi-query web searches and synthesizes 
    a comprehensive briefing.
    """
    user_req = state.get("user_request", "")
    if not user_req or not research_service:
        return state
        
    logger.info("[Research Node] Starting multi-step investigation...")
    
    # 1. Generate search queries
    personality_ctx = state.get("personality_context", "")
    queries = research_service.generate_queries(user_req, max_queries=4, context=personality_ctx)
    state["research_queries"] = queries
    logger.info(f"[Research Node] Generated queries: {queries}")
    
    # 2. Execute parallel searches
    segments = research_service.run_searches(queries, results_per_query=4)
            
    if not segments:
        state["research_briefing"] = "No external information could be found."
        state["mode"] = "respond_only"
        return state
        
    # 3. Synthesize briefing
    logger.info("[Research Node] Synthesizing briefing...")
    briefing = research_service.synthesize_briefing(segments, context=personality_ctx)
    
    state["research_briefing"] = briefing
    state["assistant_response"] = f"Investigation complete. Here is the briefing:\n\n{briefing}"
    state["mode"] = "research"
    logger.info("[Research Node] Briefing synthesized successfully")
    
    return state
