"""Natural Language to Workflow Service - Convert plain English to workflows"""

import json
import logging
from typing import Dict, List, Any, Optional
from config import GROQ_API_KEY, GROQ_MODEL

logger = logging.getLogger("J.A.R.V.I.S.nl-workflow")

SYSTEM_PROMPT = """You are a workflow architect. Convert the user's natural language request into a structured workflow.

Available action types:
- log: Log a message (params: message)
- notification: Send notification (params: title, message)
- webhook: Call external webhook (params: url, method, body)
- email: Send email (params: to, subject, body)
- llm: AI processing (params: prompt, model)
- delay: Wait/sleep (params: seconds)
- run_skill: Run a Jarvis skill (params: skill, args)
- reminder: Create reminder (params: message, when)
- browser_scrape: Scrape data from URL (params: url, selectors)
- browser_navigate: Navigate to URL (params: url)
- screenshot: Take screenshot (params: url, output_path)
- http_request: HTTP request (params: url, method, body, headers)
- shell_command: Run shell command (params: command)
- python_code: Run Python script (params: script)
- file_operation: Read/write/delete file (params: operation, path, content)

Return ONLY valid JSON in this exact format:
{
  "name": "Workflow Name",
  "description": "What it does",
  "steps": [
    {
      "id": "step_1",
      "name": "Step Name",
      "action": {
        "type": "action_type",
        "params": {key: value}
      },
      "next_steps": ["step_2"]
    }
  ],
  "variables": []
}

Rules:
- Use camelCase for step IDs (step1, step2, etc.)
- Each step should have a clear purpose
- Chain steps with next_steps for sequential execution
- Use appropriate action types for the task
- Include enough detail in params to make it work
- Return ONLY the JSON, no explanation"""


USER_PROMPT_TEMPLATE = """Create a workflow that: {description}

If the user mentions:
- "email" or "send" or "notify" → use notification or email action
- "wait" or "delay" or "in X minutes/hours" → use delay action
- "check" or "get" or "fetch" → use http_request, browser_scrape, or llm action
- "save" or "write" or "store" → use file_operation or log action
- "loop" or "repeat" → create multiple sequential steps
- "if" or "when" or "condition" → create conditional logic with sequential steps

Generate the workflow now:"""


async def nl_to_workflow(description: str) -> Dict[str, Any]:
    """Convert natural language to workflow structure."""
    
    if not GROQ_API_KEY:
        return {"error": "GROQ_API_KEY not configured"}
    
    try:
        import requests
        
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": GROQ_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": USER_PROMPT_TEMPLATE.format(description=description)}
                ],
                "temperature": 0.3,
                "max_tokens": 2000
            },
            timeout=30
        )
        
        if response.status_code != 200:
            logger.error(f"Groq API error: {response.status_code} - {response.text}")
            return {"error": f"LLM error: {response.status_code}"}
        
        result = response.json()
        content = result["choices"][0]["message"]["content"]
        
        # Extract JSON from response
        json_start = content.find("{")
        json_end = content.rfind("}") + 1
        
        if json_start == -1 or json_end == 0:
            logger.error(f"No JSON found in response: {content}")
            return {"error": "Failed to parse workflow from LLM response"}
        
        workflow_json = content[json_start:json_end]
        workflow = json.loads(workflow_json)
        
        # Validate and normalize
        if "steps" not in workflow:
            workflow["steps"] = []
        if "name" not in workflow:
            workflow["name"] = "Generated Workflow"
        if "description" not in workflow:
            workflow["description"] = description
        
        # Ensure IDs are unique
        seen_ids = set()
        for step in workflow.get("steps", []):
            base_id = step.get("id", "step")
            counter = 1
            while step["id"] in seen_ids:
                step["id"] = f"{base_id}_{counter}"
                counter += 1
            seen_ids.add(step["id"])
        
        # Build next_steps chain
        steps = workflow.get("steps", [])
        for i, step in enumerate(steps):
            if i < len(steps) - 1:
                step["next_steps"] = [steps[i + 1]["id"]]
            else:
                step["next_steps"] = []
        
        logger.info(f"Generated workflow: {workflow['name']} with {len(steps)} steps")
        return workflow
        
    except ImportError:
        return {"error": "requests library not available"}
    except json.JSONDecodeError as e:
        logger.error(f"JSON parse error: {e}")
        return {"error": f"Failed to parse workflow: {str(e)}"}
    except Exception as e:
        logger.error(f"NL to workflow error: {e}")
        return {"error": str(e)}


async def nl_to_workflow_smart(description: str, context: Optional[Dict] = None) -> Dict[str, Any]:
    """Enhanced NL to workflow with context awareness."""
    
    base_workflow = await nl_to_workflow(description)
    
    if "error" in base_workflow:
        return base_workflow
    
    # Add smart enhancements
    workflow = base_workflow
    
    # Analyze if we can add parallelization hints
    steps = workflow.get("steps", [])
    if len(steps) > 2:
        # Check for independent operations that could run in parallel
        # For now, add a metadata hint
        workflow["_metadata"] = {
            "generated_from": "nl",
            "can_parallelize": False,
            "estimated_duration": len(steps) * 2  # seconds
        }
    
    return workflow
