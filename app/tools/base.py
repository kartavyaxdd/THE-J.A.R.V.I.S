"""
Tool Framework - Base Classes
==============================
Foundation for structured tool use in Jarvis.
Each tool is a callable with a schema, enabling multi-step workflows.
"""

import inspect
import logging
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional, Type
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger("J.A.R.V.I.S")


class ToolCategory(Enum):
    """Categories for organizing tools."""
    FILE_OPS = "file_operations"
    CODE_EXEC = "code_execution"
    WEB = "web_operations"
    SYSTEM = "system_operations"
    DATA = "data_processing"
    NOTIFICATION = "notifications"
    RESEARCH = "research"
    MEMORY = "memory"  # Remember / forget / query knowledge
    VISION = "vision"  # Image understanding
    UTILITY = "utility"  # Helper tools like date parsing


@dataclass
class ToolParameter:
    """Schema for a tool parameter."""
    name: str
    type: Type
    description: str
    required: bool = True
    default: Any = None


@dataclass
class ToolSchema:
    """Complete schema for a tool."""
    name: str
    description: str
    category: ToolCategory
    parameters: List[ToolParameter] = field(default_factory=list)
    returns: str = "Tool execution result"
    dangerous: bool = False  # Requires approval for risky operations


class Tool(ABC):
    """
    Base class for all tools.
    Tools are callable objects with schemas that Jarvis can discover and use.
    """
    
    def __init__(self, schema: ToolSchema):
        self.schema = schema
    
    @abstractmethod
    def execute(self, **kwargs) -> Dict[str, Any]:
        """
        Execute the tool with provided parameters.
        Returns a dict with 'status', 'output', and optionally 'error'.
        """
        pass
    
    def __call__(self, **kwargs) -> Dict[str, Any]:
        """Make the tool callable."""
        return self.execute(**kwargs)
    
    def validate_parameters(self, **kwargs) -> tuple[bool, Optional[str]]:
        """
        Validate that all required parameters are provided.
        Returns (is_valid, error_message).
        """
        provided = set(kwargs.keys())
        required = {p.name for p in self.schema.parameters if p.required}
        
        missing = required - provided
        if missing:
            return False, f"Missing required parameters: {', '.join(missing)}"
        
        # Check for unknown parameters
        allowed = {p.name for p in self.schema.parameters}
        unknown = provided - allowed
        if unknown:
            logger.warning(f"Unknown parameters provided to {self.schema.name}: {', '.join(unknown)}")
        
        return True, None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert tool schema to dict for LLM consumption."""
        return {
            "name": self.schema.name,
            "description": self.schema.description,
            "category": self.schema.category.value,
            "parameters": [
                {
                    "name": p.name,
                    "type": p.type.__name__,
                    "description": p.description,
                    "required": p.required,
                    "default": str(p.default) if p.default is not None else None,
                }
                for p in self.schema.parameters
            ],
            "returns": self.schema.returns,
            "dangerous": self.schema.dangerous,
        }


class ToolRegistry:
    """
    Central registry for all available tools.
    Tools can be registered and discovered by name or category.
    """
    
    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._by_category: Dict[ToolCategory, List[str]] = {cat: [] for cat in ToolCategory}
    
    def register(self, tool: Tool) -> None:
        """Register a tool in the registry."""
        name = tool.schema.name
        if name in self._tools:
            logger.warning(f"Tool {name} already registered, overwriting")
        
        self._tools[name] = tool
        self._by_category[tool.schema.category].append(name)
        logger.info(f"Registered tool: {name} ({tool.schema.category.value})")
    
    def get(self, name: str) -> Optional[Tool]:
        """Get a tool by name."""
        return self._tools.get(name)
    
    def list_tools(self, category: Optional[ToolCategory] = None) -> List[Tool]:
        """List all tools, optionally filtered by category."""
        if category:
            names = self._by_category.get(category, [])
            return [self._tools[name] for name in names if name in self._tools]
        return list(self._tools.values())
    
    def get_tool_schemas(self, category: Optional[ToolCategory] = None) -> List[Dict[str, Any]]:
        """Get schemas for all tools as dicts (for LLM consumption)."""
        tools = self.list_tools(category)
        return [tool.to_dict() for tool in tools]
    
    def has_tool(self, name: str) -> bool:
        """Check if a tool is registered."""
        return name in self._tools


def tool_function(
    name: str,
    description: str,
    category: ToolCategory,
    parameters: Optional[List[ToolParameter]] = None,
    returns: str = "Tool execution result",
    dangerous: bool = False,
):
    """
    Decorator to convert a function into a Tool.
    
    Usage:
        @tool_function(
            name="read_file",
            description="Read contents of a file",
            category=ToolCategory.FILE_OPS,
            parameters=[
                ToolParameter("path", str, "Path to the file", required=True)
            ]
        )
        def read_file_tool(path: str) -> Dict[str, Any]:
            ...
    """
    def decorator(func: Callable) -> Tool:
        # Auto-detect parameters from function signature if not provided
        if parameters is None:
            sig = inspect.signature(func)
            params = []
            for param_name, param in sig.parameters.items():
                if param_name == 'self':
                    continue
                params.append(ToolParameter(
                    name=param_name,
                    type=param.annotation if param.annotation != inspect.Parameter.empty else str,
                    description=f"Parameter {param_name}",
                    required=param.default == inspect.Parameter.empty,
                    default=param.default if param.default != inspect.Parameter.empty else None,
                ))
        else:
            params = parameters
        
        schema = ToolSchema(
            name=name,
            description=description,
            category=category,
            parameters=params,
            returns=returns,
            dangerous=dangerous,
        )
        
        class FunctionTool(Tool):
            def execute(self, **kwargs) -> Dict[str, Any]:
                try:
                    # Validate parameters
                    is_valid, error = self.validate_parameters(**kwargs)
                    if not is_valid:
                        return {
                            "status": "error",
                            "output": "",
                            "error": error,
                        }
                    
                    # Execute the function
                    result = func(**kwargs)
                    
                    # Normalize result
                    if isinstance(result, dict):
                        if "status" not in result:
                            result["status"] = "ok"
                        return result
                    else:
                        return {
                            "status": "ok",
                            "output": str(result),
                            "error": "",
                        }
                except Exception as e:
                    logger.error(f"Tool {name} execution failed: {e}", exc_info=True)
                    return {
                        "status": "error",
                        "output": "",
                        "error": str(e),
                    }
        
        return FunctionTool(schema)
    
    return decorator
