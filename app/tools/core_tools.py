"""
Core Tools Implementation
===========================
Essential tools for file operations, code execution, web search, memory (remember/forget/query), etc.
"""

import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.tools.base import Tool, ToolCategory, ToolParameter, ToolSchema, tool_function
from app.services.code_execution_service import CodeExecutionService
from app.services.automation_service import AutomationService
from app.services.self_learning_service import SelfLearningService
from app.services.vision_service import VisionService
from app.services.screen_service import ScreenService
from app.services.document_ingestion_service import DocumentIngestionService
from app.services.codebase_service import CodebaseService
from app.services.code_review_service import CodeReviewService
from app.services.overnight_improvement_service import OvernightImprovementService
from app.services.testing_service import TestingService
from app.services.goal_service import GoalService
from app.services.fact_checker import FactChecker
from app.services.telegram_service import TelegramService

logger = logging.getLogger("J.A.R.V.I.S")


# File Operations
class ReadFileTool(Tool):
    """Read the contents of a file."""
    
    def __init__(self):
        schema = ToolSchema(
            name="read_file",
            description="Read the contents of a text file. Returns the file content as a string.",
            category=ToolCategory.FILE_OPS,
            parameters=[
                ToolParameter("path", str, "Path to the file to read", required=True),
            ],
            returns="File contents as string",
        )
        super().__init__(schema)
    
    def execute(self, path: str) -> Dict[str, Any]:
        try:
            file_path = Path(path)
            if not file_path.exists():
                return {
                    "status": "error",
                    "output": "",
                    "error": f"File not found: {path}",
                }
            
            if not file_path.is_file():
                return {
                    "status": "error",
                    "output": "",
                    "error": f"Path is not a file: {path}",
                }
            
            # Safety: prevent reading outside project directory
            # In production, add more restrictions
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            return {
                "status": "ok",
                "output": content,
                "error": "",
            }
        except Exception as e:
            logger.error(f"ReadFileTool failed: {e}")
            return {
                "status": "error",
                "output": "",
                "error": str(e),
            }


class WriteFileTool(Tool):
    """Write content to a file."""
    
    def __init__(self):
        schema = ToolSchema(
            name="write_file",
            description="Write content to a text file. Creates the file if it doesn't exist.",
            category=ToolCategory.FILE_OPS,
            parameters=[
                ToolParameter("path", str, "Path to the file to write", required=True),
                ToolParameter("content", str, "Content to write to the file", required=True),
                ToolParameter("append", bool, "Append to file instead of overwriting", required=False, default=False),
            ],
            returns="Success message",
            dangerous=True,  # File writes require approval
        )
        super().__init__(schema)
    
    def execute(self, path: str, content: str, append: bool = False) -> Dict[str, Any]:
        try:
            file_path = Path(path)
            
            # Ensure parent directories exist
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            mode = "a" if append else "w"
            with open(file_path, mode, encoding="utf-8") as f:
                f.write(content)
            
            action = "appended to" if append else "written to"
            return {
                "status": "ok",
                "output": f"Content {action} {path}",
                "error": "",
            }
        except Exception as e:
            logger.error(f"WriteFileTool failed: {e}")
            return {
                "status": "error",
                "output": "",
                "error": str(e),
            }


class ListFilesTool(Tool):
    """List files in a directory."""
    
    def __init__(self):
        schema = ToolSchema(
            name="list_files",
            description="List files and directories in a given path.",
            category=ToolCategory.FILE_OPS,
            parameters=[
                ToolParameter("path", str, "Directory path to list", required=False, default="."),
                ToolParameter("recursive", bool, "List recursively", required=False, default=False),
            ],
            returns="List of file/directory names",
        )
        super().__init__(schema)
    
    def execute(self, path: str = ".", recursive: bool = False) -> Dict[str, Any]:
        try:
            dir_path = Path(path)
            if not dir_path.exists():
                return {
                    "status": "error",
                    "output": "",
                    "error": f"Directory not found: {path}",
                }
            
            if not dir_path.is_dir():
                return {
                    "status": "error",
                    "output": "",
                    "error": f"Path is not a directory: {path}",
                }
            
            if recursive:
                files = [str(p.relative_to(dir_path)) for p in dir_path.rglob("*")]
            else:
                files = [p.name for p in dir_path.iterdir()]
            
            return {
                "status": "ok",
                "output": "\n".join(sorted(files)),
                "error": "",
            }
        except Exception as e:
            logger.error(f"ListFilesTool failed: {e}")
            return {
                "status": "error",
                "output": "",
                "error": str(e),
            }


# Code Execution
class ExecutePythonTool(Tool):
    """Execute Python code in a sandboxed environment."""
    
    def __init__(self, code_execution_service: CodeExecutionService):
        self.code_service = code_execution_service
        schema = ToolSchema(
            name="execute_python",
            description=(
                "Execute Python code safely. Returns the output or error. "
                "If input_data is provided, it will be available inside the code as the variable INPUT_DATA (a string). "
                "Use this to process data from previous tools — e.g., format search results before writing to a file."
            ),
            category=ToolCategory.CODE_EXEC,
            parameters=[
                ToolParameter("code", str, "Python code to execute", required=True),
                ToolParameter("timeout_seconds", int, "Execution timeout in seconds", required=False, default=30),
                ToolParameter("input_data", str, "Optional data string available as INPUT_DATA variable inside the code", required=False, default=""),
            ],
            returns="Code execution output or error",
        )
        super().__init__(schema)
    
    def execute(self, code: str, timeout_seconds: int = 30, input_data: str = "") -> Dict[str, Any]:
        result = self.code_service.execute_python(
            code, approved=True, timeout_seconds=timeout_seconds, input_data=input_data or None
        )
        return {
            "status": result.get("status", "error"),
            "output": result.get("output", ""),
            "error": result.get("error", "") or result.get("reason", ""),
        }


# System Operations
class ShellCommandTool(Tool):
    """Execute a shell command (PowerShell on Windows)."""
    
    def __init__(self, automation_service: AutomationService):
        self.automation_service = automation_service
        schema = ToolSchema(
            name="shell_command",
            description="Execute a PowerShell command. Only allowlisted commands are permitted.",
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter("command", str, "PowerShell command to execute", required=True),
                ToolParameter("timeout_seconds", int, "Command timeout in seconds", required=False, default=120),
            ],
            returns="Command output or error",
            dangerous=True,  # Shell commands require approval
        )
        super().__init__(schema)
    
    def execute(self, command: str, timeout_seconds: int = 120) -> Dict[str, Any]:
        # NOTE: When this tool is invoked through the ToolExecutor, the executor
        # already gates on `dangerous` + `approved`. If we reach here, it was approved.
        result = self.automation_service.run_powershell(
            command=command,
            approved=True,  # Already approved by the executor gate
            timeout_seconds=timeout_seconds,
        )
        return {
            "status": result.get("status", "error"),
            "output": result.get("output", ""),
            "error": result.get("error", "") or result.get("reason", ""),
        }


# Web Operations
class WebSearchTool(Tool):
    """Search the web using Tavily."""
    
    def __init__(self, realtime_service):
        self.realtime_service = realtime_service
        schema = ToolSchema(
            name="web_search",
            description="Search the web for current information. Returns relevant search results.",
            category=ToolCategory.WEB,
            parameters=[
                ToolParameter("query", str, "Search query", required=True),
                ToolParameter("num_results", int, "Number of results to return", required=False, default=5),
            ],
            returns="Search results as formatted text",
        )
        super().__init__(schema)
    
    def execute(self, query: str, num_results: int = 5) -> Dict[str, Any]:
        try:
            results = self.realtime_service.search_tavily(query, num_results=num_results)
            return {
                "status": "ok",
                "output": results,
                "error": "",
            }
        except Exception as e:
            logger.error(f"WebSearchTool failed: {e}")
            return {
                "status": "error",
                "output": "",
                "error": str(e),
            }


class SynthesizeAndSaveTool(Tool):
    """Synthesize raw data into a well-formatted document and save to file."""
    
    def __init__(self, groq_service):
        self.groq_service = groq_service
        schema = ToolSchema(
            name="synthesize_and_save",
            description=(
                "Takes raw data (e.g. search results), synthesizes it into a professional, well-organized document, "
                "and saves it to a file. Use this INSTEAD of write_file when you need to save research/search results. "
                "The LLM will format the content into a proper guide/article with headers, sections, and bullet points."
            ),
            category=ToolCategory.FILE_OPS,
            parameters=[
                ToolParameter("raw_data", str, "Raw data to synthesize (e.g. search results from web_search)", required=True),
                ToolParameter("topic", str, "Topic/title for the document", required=True),
                ToolParameter("file_path", str, "Full path to save the document", required=True),
                ToolParameter("instructions", str, "Additional formatting instructions (e.g. 'focus on workout plans')", required=False, default=""),
            ],
            returns="Path to saved file and document summary",
            dangerous=False,
        )
        super().__init__(schema)
    
    def execute(self, raw_data: str, topic: str, file_path: str, instructions: str = "") -> Dict[str, Any]:
        try:
            # Use LLM to synthesize the raw data into a proper document
            synthesis_prompt = (
                f"You are a professional content writer. Synthesize the following raw research data into a comprehensive, "
                f"well-organized document about: {topic}\n\n"
                f"Instructions: {instructions or 'Create a thorough, actionable guide with clear sections.'}\n\n"
                f"Raw research data:\n{raw_data[:8000]}\n\n"  # Cap at 8000 chars to stay within context
                f"FORMAT REQUIREMENTS:\n"
                f"- Use clear section headers with === HEADER === format\n"
                f"- Use bullet points (- ) for lists\n"
                f"- Include specific numbers, percentages, and details from the sources\n"
                f"- Add a Key Takeaways section at the end\n"
                f"- Make it actionable and practical\n"
                f"- Write at least 1500 words\n"
                f"- Do NOT include any metadata like 'URL:' or 'Title:' from the raw data\n"
                f"- Write it as if it's a standalone guide someone would actually read\n\n"
                f"Write the document now (text only, no markdown formatting):"
            )
            
            synthesized = self.groq_service._get_completion([
                {"role": "system", "content": "You are a professional content writer. Output ONLY the document text, nothing else."},
                {"role": "user", "content": synthesis_prompt},
            ])
            
            if not synthesized or len(synthesized.strip()) < 100:
                # Fallback: save raw data if synthesis fails
                synthesized = f"=== {topic.upper()} ===\n\n{raw_data}"
            
            # Save to file
            out_path = Path(file_path)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(synthesized)
            
            file_size = out_path.stat().st_size
            word_count = len(synthesized.split())
            
            return {
                "status": "ok",
                "output": f"Saved {word_count}-word document to {file_path} ({file_size:,} bytes)",
                "error": "",
            }
        except Exception as e:
            logger.error(f"SynthesizeAndSaveTool failed: {e}")
            return {
                "status": "error",
                "output": "",
                "error": str(e),
            }


# Memory / learning tools (Remember this, Forget that, What do you know)
class RememberFactTool(Tool):
    """Store a fact the user explicitly asks to remember (e.g. 'Remember: my meeting is at 3pm')."""

    def __init__(self, self_learning_service: SelfLearningService):
        self.learning = self_learning_service
        schema = ToolSchema(
            name="remember_fact",
            description=(
                "Store a fact the user explicitly asked to remember. "
                "Use when the user says 'remember this', 'remember that', 'remember: ...', or gives a fact to store."
            ),
            category=ToolCategory.MEMORY,
            parameters=[
                ToolParameter("fact", str, "The fact to remember (e.g. 'my meeting is at 3pm')", required=True),
            ],
            returns="Confirmation that the fact was stored",
        )
        super().__init__(schema)

    def execute(self, fact: str) -> Dict[str, Any]:
        result = self.learning.add_fact_explicit(fact, category="user_remembered")
        return {
            "status": "ok" if result.get("stored") else "ok",
            "output": result.get("message", ""),
            "error": "",
        }


class ForgetFactTool(Tool):
    """Remove or mark obsolete facts matching a query (e.g. 'Forget the old address')."""

    def __init__(self, self_learning_service: SelfLearningService):
        self.learning = self_learning_service
        schema = ToolSchema(
            name="forget_fact",
            description=(
                "Remove facts that match the given query. "
                "Use when the user says 'forget that', 'forget the old X', 'forget about X', or similar."
            ),
            category=ToolCategory.MEMORY,
            parameters=[
                ToolParameter("query", str, "What to forget (keyword or phrase, e.g. 'old address')", required=True),
            ],
            returns="How many facts were removed",
        )
        super().__init__(schema)

    def execute(self, query: str) -> Dict[str, Any]:
        result = self.learning.forget_fact(query)
        return {
            "status": "ok",
            "output": result.get("message", ""),
            "error": "",
        }


class QueryKnowledgeTool(Tool):
    """Answer 'What do you know about X?' using learning data and knowledge graph."""

    def __init__(
        self,
        self_learning_service: SelfLearningService,
        vector_store=None,
        graph_service=None,
    ):
        self.learning = self_learning_service
        self.vector_store = vector_store
        self.graph_service = graph_service
        schema = ToolSchema(
            name="query_knowledge",
            description=(
                "Query what Jarvis knows about a topic (learning data + knowledge graph). "
                "Use when the user asks 'what do you know about X?', 'what have you learned about X?', etc."
            ),
            category=ToolCategory.MEMORY,
            parameters=[
                ToolParameter("topic", str, "The topic to query (e.g. 'me', 'my schedule', 'address')", required=True),
            ],
            returns="Summary of stored knowledge about the topic",
        )
        super().__init__(schema)

    def execute(self, topic: str = None, query: str = None) -> Dict[str, Any]:
        target = topic or query
        if not target:
            return {"status": "error", "output": "", "error": "Missing 'topic' or 'query' parameter"}
            
        result = self.learning.query_knowledge(
            target,
            vector_store=self.vector_store,
            graph_service=self.graph_service,
            k=8,
        )
        return {
            "status": "ok",
            "output": result.get("summary", ""),
            "error": "",
        }


class AnalyzeImageTool(Tool):
    """Analyze an image file: describe it or answer a question about it (Groq vision, Ollama fallback)."""

    def __init__(self, vision_service: VisionService):
        self.vision = vision_service
        schema = ToolSchema(
            name="analyze_image",
            description=(
                "Analyze an image file: describe what's in it, read text (OCR), or answer a specific question. "
                "Use when the user asks about an image, screenshot, photo, or document image. "
                "Provide the path to the image file and an optional question (default: describe the image)."
            ),
            category=ToolCategory.VISION,
            parameters=[
                ToolParameter("path", str, "Full path to the image file (e.g. C:\\Users\\...\\screenshot.png)", required=True),
                ToolParameter("question", str, "Question about the image (e.g. 'What text is visible?' or 'What is in this image?')", required=False, default="What is in this image? Describe it concisely."),
            ],
            returns="Description or answer from the vision model",
        )
        super().__init__(schema)

    def execute(
        self,
        path: Optional[str] = None,
        question: str = "What is in this image? Describe it concisely.",
        image_path: Optional[str] = None,
        file_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        try:
            target_path = path or image_path or file_path
            if not target_path:
                return {
                    "status": "error",
                    "output": "",
                    "error": "Missing image path. Use 'path', 'image_path', or 'file_path'.",
                }
            result = self.vision.describe_image_file(
                target_path,
                prompt=question or "What is in this image? Describe it concisely.",
            )
            return {
                "status": "ok",
                "output": result,
                "error": "",
            }
        except Exception as e:
            logger.exception("analyze_image failed")
            return {
                "status": "error",
                "output": "",
                "error": str(e),
            }


class AnalyzeScreenTool(Tool):
    """Capture the screen and analyze what's visible using vision AI."""

    def __init__(self, screen_service: ScreenService, vision_service: VisionService, telegram_service=None):
        self.screen = screen_service
        self.vision = vision_service
        self.telegram = telegram_service
        schema = ToolSchema(
            name="analyze_screen",
            description=(
                "Capture a screenshot of the current screen and describe what's visible. "
                "Use when the user asks 'what's on my screen', 'analyze my screen', "
                "'what am I looking at', or similar. "
                "This takes a fresh screenshot and uses AI to describe it."
            ),
            category=ToolCategory.VISION,
            parameters=[
                ToolParameter(
                    "question", str,
                    "What to ask about the screen (default: describe the screen)",
                    required=False, default="What is on this screen? Describe what you see concisely.",
                ),
                ToolParameter(
                    "detail_level", str,
                    "Level of detail: 'brief' or 'detailed' (default: detailed).",
                    required=False, default="detailed",
                ),
                ToolParameter(
                    "send_to_telegram", bool,
                    "Whether to send the screenshot to Telegram (default: True)",
                    required=False, default=True,
                ),
            ],
            returns="Description of what's visible on the screen",
        )
        super().__init__(schema)

    def execute(
        self,
        question: str = "What is on this screen? Describe what you see concisely.",
        detail_level: str = "detailed",
        send_to_telegram: bool = True,
        **kwargs,
    ) -> Dict[str, Any]:
        try:
            result = self.screen.take_screenshot()
            if result.get("status") != "ok":
                return {
                    "status": "error",
                    "output": "",
                    "error": f"Failed to capture screenshot: {result.get('error', 'Unknown error')}",
                }

            screenshot_path = result.get("path", "")
            if not screenshot_path:
                return {
                    "status": "error",
                    "output": "",
                    "error": "Screenshot path not returned",
                }

            # Ensure path is absolute
            screenshot_path = str(Path(screenshot_path).resolve())

            # Capture active window context for better screen understanding
            window = self.screen.get_active_window()
            process_name = window.get("process_name", "Unknown")
            window_title = window.get("title", "")

            # Send to Telegram if requested
            telegram_sent = False
            if send_to_telegram and self.telegram:
                try:
                    caption = f"Screen capture | {process_name}" + (f" | {window_title[:80]}" if window_title else "")
                    telegram_sent = self.telegram.send_photo(
                        screenshot_path,
                        caption=caption,
                    )
                except Exception as e:
                    logger.warning(f"Failed to send screenshot to Telegram: {e}")

            # Analyze the image
            detail_level = (detail_level or "detailed").strip().lower()
            if detail_level not in {"brief", "detailed"}:
                detail_level = "detailed"
            base_question = (
                "Summarize the screen in 3-5 concise bullet points."
                if detail_level == "brief"
                else (question or "What is on this screen? Describe what you see concisely.")
            )
            enriched_prompt = (
                f"{base_question}\n\n"
                f"Active window context: process='{process_name}', title='{window_title or '(none)'}'.\n"
                "Focus on visible text, active apps, and what the user appears to be doing."
            )
            description = self.vision.describe_image_file(
                screenshot_path,
                prompt=enriched_prompt,
            )

            output = (
                f"Active window: {process_name}"
                + (f" | {window_title}" if window_title else "")
                + "\n\n"
                + description
            )
            if telegram_sent:
                output += "\n\n[Screenshot sent to Telegram]"
            elif send_to_telegram:
                output += "\n\n[Note: Screenshot was captured but could not be sent to Telegram]"

            output += (
                f"\n\n[Screen metadata: {result.get('width')}x{result.get('height')}, "
                f"displays={result.get('display_count')}, captured_at={result.get('captured_at')}]"
            )

            return {
                "status": "ok",
                "output": output,
                "error": "",
            }
        except Exception as e:
            logger.exception("analyze_screen failed")
            return {
                "status": "error",
                "output": "",
                "error": str(e),
            }


class GetActiveWindowTool(Tool):
    """Get the currently focused window's process name and title."""

    def __init__(self, screen_service: ScreenService):
        self.screen = screen_service
        schema = ToolSchema(
            name="get_active_window",
            description=(
                "Get the name and title of the currently focused window. "
                "Use when the user asks 'what window is active', 'what app am I using', "
                "'what's the current window', or similar."
            ),
            category=ToolCategory.SYSTEM,
            parameters=[],
            returns="Process name and window title of the active window",
        )
        super().__init__(schema)

    def execute(self, **kwargs) -> Dict[str, Any]:
        try:
            result = self.screen.get_active_window()
            if result.get("status") != "ok":
                return {
                    "status": "error",
                    "output": "",
                    "error": result.get("error", "Failed to get active window"),
                }

            process_name = result.get("process_name", "Unknown")
            title = result.get("title", "")

            if title:
                output = f"Process: {process_name} | Window: {title}"
            else:
                output = f"Process: {process_name}"

            return {
                "status": "ok",
                "output": output,
                "error": "",
            }
        except Exception as e:
            logger.exception("get_active_window failed")
            return {
                "status": "error",
                "output": "",
                "error": str(e),
            }


class IngestDocumentTool(Tool):
    """Ingest a PDF, DOCX, or CSV file into memory so Jarvis can answer questions over it."""

    def __init__(self, ingestion_service: DocumentIngestionService):
        self.ingestion = ingestion_service
        schema = ToolSchema(
            name="ingest_document",
            description=(
                "Ingest a document (PDF, DOCX, or CSV) so the user can ask questions about it in chat. "
                "Use when the user says 'add this document', 'ingest this file', 'remember this PDF', or provides a path to a document."
            ),
            category=ToolCategory.FILE_OPS,
            parameters=[
                ToolParameter("path", str, "Full path to the PDF, DOCX, or CSV file", required=True),
            ],
            returns="Confirmation and path where the document was stored",
        )
        super().__init__(schema)

    def execute(self, path: str, **kwargs) -> Dict[str, Any]:
        import threading
        import logging
        from pathlib import Path
        
        logger = logging.getLogger("J.A.R.V.I.S")
        file_name = Path(path).name
        
        # Return immediately - do work in background
        def run_ingestion():
            try:
                result = self.ingestion.ingest_file(path)
                
                if result.get("ok"):
                    chunks = result.get("chunks_added", 0)
                    tables = result.get("tables_extracted", 0)
                    
                    message = f"📄 *Document Ingested*\n\n"
                    message += f"*{file_name}*\n"
                    message += f"• {chunks} chunks indexed\n"
                    message += f"• {tables} tables extracted\n\n"
                    message += f"_You can now ask me about this document in /chat_"
                    
                    try:
                        from app.services.telegram_service import TelegramService
                        tg = TelegramService()
                        tg.send_message(message)
                    except Exception as e:
                        logger.warning(f"Telegram notification failed: {e}")
                else:
                    error = result.get("error", "Unknown error")
                    try:
                        from app.services.telegram_service import TelegramService
                        tg = TelegramService()
                        tg.send_message(f"❌ *Ingestion Failed*\n\n{file_name}\n\n{error}")
                    except:
                        pass
            except Exception as e:
                logger.error(f"Background ingestion failed: {e}")
        
        threading.Thread(target=run_ingestion, daemon=True).start()
        
        return {
            "status": "ok",
            "output": f"Okay, I'm ingesting '{file_name}'. I'll notify you via Telegram when ready, then we can discuss it.",
            "error": "",
        }


class ListDocumentsTool(Tool):
    """List all ingested documents."""

    def __init__(self, ingestion_service: DocumentIngestionService):
        self.ingestion = ingestion_service
        schema = ToolSchema(
            name="list_ingested_documents",
            description=(
                "List all documents that have been ingested into memory. "
                "Use when the user asks 'what documents have I uploaded', 'list my documents', or 'show me ingested docs'."
            ),
            category=ToolCategory.FILE_OPS,
            parameters=[],
            returns="List of ingested documents with metadata",
        )
        super().__init__(schema)

    def execute(self, **kwargs) -> Dict[str, Any]:
        try:
            docs = self.ingestion.list_documents()
            if not docs:
                return {
                    "status": "ok",
                    "output": "No documents have been ingested yet. Upload a PDF, DOCX, or CSV to get started.",
                    "error": "",
                }
            
            lines = ["Ingested Documents:\n"]
            for doc in docs:
                name = doc.get("display_name", "Unknown")
                chunks = doc.get("chunks", 0)
                doc_type = doc.get("document_type", "unknown")
                lines.append(f"- {name} ({chunks} chunks, {doc_type})")
            
            return {
                "status": "ok",
                "output": "\n".join(lines),
                "error": "",
            }
        except Exception as e:
            logger.exception("list_ingested_documents failed")
            return {"status": "error", "output": "", "error": str(e)}


class ReadDocumentTool(Tool):
    """Read and extract text from a PDF, DOCX, or CSV so the agent can summarize or process it."""

    def __init__(self, ingestion_service: DocumentIngestionService):
        self.ingestion = ingestion_service
        schema = ToolSchema(
            name="read_document",
            description=(
                "Extract and return full text from a document. "
                "Accepts either a real file path (PDF, DOCX, CSV, image, TXT) OR an ingested document reference "
                "(display name, slug, source, or stored ingested path). "
                "Use when the user wants to read, summarize, or save a summary of a document to a file. "
                "Returns the document text so you can then summarize it and use write_file to save the summary."
            ),
            category=ToolCategory.FILE_OPS,
            parameters=[
                ToolParameter(
                    "path",
                    str,
                    "File path OR ingested document reference (name/slug/source/path)",
                    required=True,
                ),
            ],
            returns="Extracted document text as string",
        )
        super().__init__(schema)

    def execute(
        self,
        path: str = "",
        document_name: str = "",
        document_path: str = "",
        file_path: str = "",
        **kwargs,
    ) -> Dict[str, Any]:
        try:
            reference = (
                (path or "").strip()
                or (document_name or "").strip()
                or (document_path or "").strip()
                or (file_path or "").strip()
            )
            if not reference:
                return {
                    "status": "error",
                    "output": "",
                    "error": "Missing document reference (path/document_name/document_path/file_path)",
                }

            result = self.ingestion.extract_text(reference)
            if result.get("ok"):
                return {
                    "status": "ok",
                    "output": result.get("text", ""),
                    "error": "",
                }
            return {
                "status": "error",
                "output": "",
                "error": result.get("error", "Could not extract text"),
            }
        except Exception as e:
            logger.exception("read_document failed")
            return {"status": "error", "output": "", "error": str(e)}


class SummarizeDocumentTool(Tool):
    """Summarize an ingested document and send via Telegram."""

    def __init__(self, ingestion_service, groq_service=None):
        self.ingestion = ingestion_service
        self.groq = groq_service
        schema = ToolSchema(
            name="summarize_document",
            description=(
                "Summarize an ingested document using AI. "
                "Use when the user says 'summarize this document', 'give me a summary of [doc]', or 'what's this PDF about'. "
                "Runs in background and sends result via Telegram."
            ),
            category=ToolCategory.FILE_OPS,
            parameters=[
                ToolParameter("document_name", str, "Name or slug of the document to summarize", required=True),
            ],
            returns="Summary sent via Telegram",
        )
        super().__init__(schema)

    def execute(self, document_name: str = None, document_path: str = None, **kwargs) -> Dict[str, Any]:
        import threading
        import logging
        from pathlib import Path
        
        logger = logging.getLogger("J.A.R.V.I.S")
        
        # Accept either document_name or document_path
        if not document_name and document_path:
            document_name = document_path
        elif not document_name:
            return {
                "status": "error",
                "output": "",
                "error": "document_name is required",
            }
        
        # Resolve document by fuzzy reference (display name / slug / source / alias)
        resolved = None
        try:
            resolved = self.ingestion.resolve_document_reference(document_name)
        except Exception:
            resolved = None

        if not resolved:
            return {
                "status": "error",
                "output": "",
                "error": f"Document '{document_name}' not found. Use list_ingested_documents to see available docs.",
            }

        matched_slug = resolved.get("slug")
        matched_doc = resolved.get("document", {})
        slug = matched_slug
        
        # Return immediately - summarize in background
        def run_summarization():
            try:
                if not self.groq:
                    logger.warning("Groq service not available")
                    return
                
                result = self.ingestion.summarize_document(slug, self.groq)
                
                if result.get("ok"):
                    summary = result.get("summary", "No summary generated")[:4000]
                    doc_name = matched_doc.get("display_name", document_name)
                    
                    message = f"📄 *Document Summary*\n\n"
                    message += f"*{doc_name}*\n\n"
                    message += f"{summary}\n\n"
                    message += f"_Use /chat to discuss this document_"
                    
                    try:
                        from app.services.telegram_service import TelegramService
                        tg = TelegramService()
                        tg.send_message(message)
                    except Exception as e:
                        logger.warning(f"Telegram notification failed: {e}")
                else:
                    error = result.get("error", "Unknown error")
                    try:
                        from app.services.telegram_service import TelegramService
                        tg = TelegramService()
                        tg.send_message(f"❌ *Summarization Failed*\n\n{doc_name}\n\n{error}")
                    except:
                        pass
            except Exception as e:
                logger.error(f"Background summarization failed: {e}")
        
        threading.Thread(target=run_summarization, daemon=True).start()
        
        return {
            "status": "ok",
            "output": f"Okay, I'm summarizing '{matched_doc.get('display_name', document_name)}'. I'll send the report via Telegram when ready.",
            "error": "",
        }


class CreateReminderTool(Tool):
    """Set a reminder that fires at a specific time and notifies the user."""

    def __init__(self, reminder_service):
        self.reminder_service = reminder_service
        schema = ToolSchema(
            name="create_reminder",
            description=(
                "Schedule a reminder that will notify the user at a specific time. "
                "Use when the user says 'remind me to X at Y', 'set a reminder for Z', "
                "'remind me in 10 minutes', 'every day at 8am remind me to Y', etc."
            ),
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter("message", str, "What to remind the user about (e.g. 'Take your medicine')", required=True),
                ToolParameter(
                    "when", str,
                    "When to fire the reminder. Accepts natural language: "
                    "'in 10 minutes', 'at 7pm', 'tomorrow at 9am', 'every day at 8am', "
                    "'every 30 minutes', 'every 2 hours', 'every hour', 'every week', "
                    "or ISO: '2026-03-01T08:00'. For custom repeating intervals use 'every N minutes/hours/days'.",
                    required=True,
                ),
            ],
            returns="Confirmation with the scheduled time",
            dangerous=False,
        )
        super().__init__(schema)

    def execute(self, message: str = "", when: str = "", **kwargs) -> Dict[str, Any]:
        # Normalize LLM-invented parameter names into the canonical ones.
        # The LLM sometimes uses reminder_message, reminder_time, reminder_date, time, date, etc.
        _msg_keys  = ("message", "reminder_message", "reminder_text", "text", "content", "reminder")
        _when_keys = ("when", "reminder_time", "reminder_date", "time", "date", "at", "scheduled_at", "datetime", "schedule")
        if not message:
            for k in _msg_keys:
                if k in kwargs and kwargs[k]:
                    message = str(kwargs[k])
                    break
        if not when:
            # Combine time + date if both present
            t = next((str(kwargs[k]) for k in _when_keys[:3] if k in kwargs and kwargs[k]), "")
            d = next((str(kwargs[k]) for k in ("reminder_date", "date") if k in kwargs and kwargs[k]), "")
            if t and d and t != d:
                when = f"{d} {t}"
            elif t:
                when = t
            else:
                when = next((str(kwargs[k]) for k in _when_keys if k in kwargs and kwargs[k]), "")
        # parse_datetime tool may be passed through as:
        # "Start: 2026-03-05T09:00:00Z\nEnd: 2026-03-05T10:00:00Z"
        if when and "start:" in when.lower():
            m = re.search(r"start\s*:\s*([^\n]+)", when, re.IGNORECASE)
            if m:
                when = m.group(1).strip()
        if not message or not when:
            return {"status": "error", "output": "", "error": f"Missing required fields. Received: message={message!r}, when={when!r}, extra={list(kwargs.keys())}"}
        result = self.reminder_service.add(message, when)
        if result.get("ok"):
            r = result["reminder"]
            from datetime import datetime
            dt = datetime.fromisoformat(r["scheduled_at"])
            repeat_note = f" (repeats {r['repeat']})" if r.get("repeat") else ""
            return {
                "status": "ok",
                "output": f"Reminder set: '{message}' at {dt.strftime('%A, %b %d at %I:%M %p')}{repeat_note}",
                "error": "",
            }
        return {"status": "error", "output": "", "error": result.get("error", "Could not set reminder")}


# ── Goal Management Tool ─────────────────────────────────────────────────────

class ManageGoalTool(Tool):
    """Create, update, list, or complete goals and milestones."""

    def __init__(self, goal_service: GoalService):
        schema = ToolSchema(
            name="manage_goal",
            description=(
                "Manage user goals. Actions: 'create' (title, description, deadline, milestones), "
                "'list' (status filter), 'complete_milestone' (goal_id, milestone_id), "
                "'add_note' (goal_id, text), 'update' (goal_id, + fields), 'delete' (goal_id)."
            ),
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("action", str, "One of: create, list, complete_milestone, add_note, update, delete", required=True),
                ToolParameter("title", str, "Goal title (for create)", required=False),
                ToolParameter("description", str, "Goal description", required=False),
                ToolParameter("deadline", str, "YYYY-MM-DD deadline", required=False),
                ToolParameter("milestones", str, "Comma-separated milestone titles (for create)", required=False),
                ToolParameter("goal_id", str, "Goal ID (for update/delete/complete_milestone/add_note)", required=False),
                ToolParameter("milestone_id", str, "Milestone ID (for complete_milestone)", required=False),
                ToolParameter("text", str, "Note text (for add_note)", required=False),
                ToolParameter("status", str, "Filter by status (for list): active/completed/abandoned", required=False),
            ],
        )
        super().__init__(schema)
        self.goal_service = goal_service

    def execute(self, **kwargs) -> dict:
        action = kwargs.get("action", "list")
        gs = self.goal_service

        if action == "create":
            milestones = kwargs.get("milestones", "")
            if isinstance(milestones, list):
                ms_list = [str(m).strip() for m in milestones if str(m).strip()]
            else:
                ms_list = [m.strip() for m in milestones.split(",") if m.strip()] if milestones else None
            g = gs.create_goal(
                title=kwargs.get("title", "Untitled Goal"),
                description=kwargs.get("description", ""),
                deadline=kwargs.get("deadline"),
                milestones=ms_list,
            )
            return {"status": "ok", "output": f"Goal created: '{g.title}' (ID: {g.id}) with {len(g.milestones)} milestones", "error": ""}

        elif action == "list":
            goals = gs.list_goals(kwargs.get("status"))
            if not goals:
                return {"status": "ok", "output": "No goals found.", "error": ""}
            lines = []
            for g in goals:
                lines.append(f"- [{g['status']}] {g['title']} ({g['progress']}%) ID:{g['id']}")
            return {"status": "ok", "output": "\n".join(lines), "error": ""}

        elif action == "complete_milestone":
            g = gs.complete_milestone(kwargs.get("goal_id", ""), kwargs.get("milestone_id", ""))
            if not g:
                return {"status": "error", "output": "", "error": "Goal or milestone not found"}
            return {"status": "ok", "output": f"Milestone completed! Goal '{g.title}' is now {g.progress}% done.", "error": ""}

        elif action == "add_note":
            g = gs.add_note(kwargs.get("goal_id", ""), kwargs.get("text", ""))
            if not g:
                return {"status": "error", "output": "", "error": "Goal not found"}
            return {"status": "ok", "output": f"Note added to goal '{g.title}'.", "error": ""}

        elif action == "update":
            updates = {k: kwargs[k] for k in ("title", "description", "deadline", "status") if k in kwargs and kwargs[k]}
            g = gs.update_goal(kwargs.get("goal_id", ""), **updates)
            if not g:
                return {"status": "error", "output": "", "error": "Goal not found"}
            return {"status": "ok", "output": f"Goal '{g.title}' updated.", "error": ""}

        elif action == "delete":
            ok = gs.delete_goal(kwargs.get("goal_id", ""))
            return {"status": "ok" if ok else "error", "output": "Goal deleted." if ok else "", "error": "" if ok else "Goal not found"}

        return {"status": "error", "output": "", "error": f"Unknown action: {action}"}


# ── Fact Verification Tool ───────────────────────────────────────────────────

class VerifyFactTool(Tool):
    """Verify a factual claim by cross-referencing multiple sources."""

    def __init__(self, fact_checker: FactChecker):
        schema = ToolSchema(
            name="verify_fact",
            description="Verify a factual claim. Uses web search to cross-reference and returns a confidence rating.",
            category=ToolCategory.RESEARCH,
            parameters=[
                ToolParameter("claim", str, "The factual claim to verify", required=True),
                ToolParameter("deep", str, "'true' for web-search verification, 'false' for quick LLM-only check", required=False),
            ],
        )
        super().__init__(schema)
        self.fact_checker = fact_checker

    def execute(self, **kwargs) -> dict:
        claim = kwargs.get("claim", "")
        deep = str(kwargs.get("deep", "false")).lower() == "true"
        try:
            if deep:
                result = self.fact_checker.verify(claim)
            else:
                result = self.fact_checker.quick_check(claim)
            verdict = result.get("verdict", "unknown")
            conf = result.get("confidence", "unknown")
            expl = result.get("explanation", "")
            output = f"Verdict: {verdict} (confidence: {conf})\n{expl}"
            if result.get("sources"):
                output += "\nSources:\n" + "\n".join(
                    f"  - {s.get('title', 'Unknown')}: {s.get('snippet', '')}" for s in result["sources"]
                )
            return {"status": "ok", "output": output, "error": ""}
        except Exception as e:
            return {"status": "error", "output": "", "error": str(e)}


# ── Project Context Tool ─────────────────────────────────────────────────────

class GetProjectContextTool(Tool):
    """Retrieve an architectural summary of the current codebase."""

    def __init__(self, graph_service):
        schema = ToolSchema(
            name="get_project_context",
            description="Get a high-level summary of the codebase structure, including tracking files, classes, and complexity insights.",
            category=ToolCategory.RESEARCH,
            parameters=[],
        )
        super().__init__(schema)
        self.graph_service = graph_service

    def execute(self, **kwargs) -> dict:
        if not self.graph_service:
            return {"status": "error", "output": "", "error": "Graph service not available"}
        try:
            insights = self.graph_service.get_architectural_insights()
            if not insights:
                return {"status": "ok", "output": "No architectural insights available yet. Codebase might not be indexed.", "error": ""}
            return {"status": "ok", "output": insights, "error": ""}
        except Exception as e:
            return {"status": "error", "output": "", "error": str(e)}


# ── Memory Recall Tool ──────────────────────────────────────────────────────

class RecallMemoryTool(Tool):
    """Search Jarvis's long-term episodic memory for past conversations."""

    def __init__(self, long_term_memory):
        schema = ToolSchema(
            name="recall_memory",
            description="Search past conversations by topic or time. Use when user asks 'what did we discuss about X' or 'what did we talk about last week'.",
            category=ToolCategory.MEMORY,
            parameters=[
                ToolParameter("query", str, "What to search for in past conversations", required=True),
                ToolParameter("days", str, "Only search within last N days (optional)", required=False),
            ],
        )
        super().__init__(schema)
        self.ltm = long_term_memory

    def execute(self, **kwargs) -> dict:
        query = kwargs.get("query", "")
        days = int(kwargs.get("days", 0) or 0)
        results = self.ltm.recall(query, limit=5, days=days or None)
        if not results:
            return {"status": "ok", "output": "No matching conversations found in memory.", "error": ""}
        lines = []
        for r in results:
            rel = r.get("relevance", 0)
            conf_pct = int(rel * 100)
            
            # Confidence Mapping Labels
            if rel > 0.8:
                label = "Very High Confidence"
            elif rel > 0.5:
                label = "Reasonable Confidence"
            elif rel < 0.3:
                label = "Low Confidence (Verify with user)"
            else:
                label = "Confidence"
                
            lines.append(f"- {r['when']} ({label}: {conf_pct}%): {r['summary']}")
            if r.get("topics"):
                lines.append(f"  Topics: {', '.join(r['topics'])}")
        return {"status": "ok", "output": "\n".join(lines), "error": ""}


class SendToTelegramTool(Tool):
    """Send text messages, images, or documents to the user's Telegram chat."""

    def __init__(self, telegram_service: TelegramService):
        self.telegram = telegram_service
        schema = ToolSchema(
            name="send_to_telegram",
            description=(
                "Send text messages, images, or documents to your Telegram chat. "
                "Use mode='text' for plain text messages, mode='image' for photos/images, "
                "or mode='document' for any file (PDF, document, etc). "
                "If a file path is provided in content, the tool will automatically detect "
                "whether to send as image or document based on the file extension. "
                "Common image extensions: .jpg, .jpeg, .png, .gif, .bmp, .webp. "
                "All other files are treated as documents."
            ),
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter(
                    "mode", str,
                    "The type of content: 'text' for messages, 'image' for photos, 'document' for files",
                    required=True,
                ),
                ToolParameter(
                    "content", str,
                    "The text message OR the file path to send (for image/document mode)",
                    required=True,
                ),
                ToolParameter(
                    "caption", str,
                    "Optional caption to include with the image or document",
                    required=False,
                ),
            ],
            returns="Confirmation of successful send",
        )
        super().__init__(schema)

    def execute(self, mode: str, content: str, caption: str = None) -> Dict[str, Any]:
        try:
            mode = mode.lower().strip()

            if mode == "text":
                success = self.telegram.send_message(content)
                if success:
                    return {"status": "ok", "output": "Text message sent to Telegram", "error": ""}
                return {"status": "error", "output": "", "error": "Failed to send text message to Telegram"}

            content_path = Path(content)
            if not content_path.exists():
                return {"status": "error", "output": "", "error": f"File not found: {content}"}

            image_extensions = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}
            ext = content_path.suffix.lower()

            if mode == "image" or (mode == "text" and ext in image_extensions):
                success = self.telegram.send_photo(content, caption=caption)
                if success:
                    return {"status": "ok", "output": f"Image sent to Telegram" + (f" with caption: {caption}" if caption else ""), "error": ""}
                return {"status": "error", "output": "", "error": "Failed to send image to Telegram"}

            if mode == "document" or ext not in image_extensions:
                success = self.telegram.send_document(content, caption=caption)
                if success:
                    return {"status": "ok", "output": f"Document sent to Telegram" + (f" with caption: {caption}" if caption else ""), "error": ""}
                return {"status": "error", "output": "", "error": "Failed to send document to Telegram"}

            return {"status": "error", "output": "", "error": f"Unknown mode: {mode}"}
        except Exception as e:
            logger.exception("send_to_telegram failed")
            return {"status": "error", "output": "", "error": str(e)}


# ── Trigger Management Tool ──────────────────────────────────────────────────

class ManageTriggersTool(Tool):
    """Create, update, list, delete, and manage automation triggers."""

    def __init__(self):
        schema = ToolSchema(
            name="manage_triggers",
            description=(
                "Manage automation triggers that run actions based on schedules, events, or conditions. "
                "Actions: 'create' (build new trigger), 'list' (view all), 'get' (view specific), "
                "'delete' (remove trigger), 'enable' (activate), 'disable' (pause), 'trigger' (execute now). "
                "Use this for scheduling recurring tasks, setting up event-based automations, "
                "or creating webhook endpoints for external integrations."
            ),
            category=ToolCategory.SYSTEM,
            parameters=[
                ToolParameter(
                    "action",
                    str,
                    "Action to perform: create | list | get | delete | enable | disable | trigger",
                    required=True,
                ),
                ToolParameter(
                    "name",
                    str,
                    "Optional trigger name for create. If omitted, Jarvis auto-generates one.",
                    required=False,
                ),
                ToolParameter(
                    "schedule",
                    str,
                    "When to run: cron expression (e.g. '0 9 * * *' for 9am daily), or natural language like 'every day at 9am', 'every hour', 'every 30 minutes', 'every monday at 8am'",
                    required=False,
                ),
                ToolParameter(
                    "event",
                    str,
                    "Event to listen for instead of schedule: email_received | calendar_event_starting | reminder_fired | user_active | user_inactive | webhook_received",
                    required=False,
                ),
                ToolParameter(
                    "condition",
                    str,
                    "Optional condition like 'sender contains boss' or 'time >= 9'. Evaluated before actions run.",
                    required=False,
                ),
                ToolParameter(
                    "actions",
                    str,
                    "What to do when triggered: 'notification:message' | 'reminder:text|when' | 'email:to|subject|body' | 'skill:name' | 'webhook:url' | multiple separated by ';;'",
                    required=False,
                ),
                ToolParameter(
                    "trigger_id",
                    str,
                    "Trigger ID (for get/delete/enable/disable/trigger actions)",
                    required=False,
                ),
                ToolParameter(
                    "description",
                    str,
                    "Optional description of what this trigger does",
                    required=False,
                ),
            ],
            returns="Trigger details or confirmation message",
        )
        super().__init__(schema)

    def _get_engine(self):
        """Get the trigger engine singleton."""
        from app.services.trigger_engine import get_trigger_engine
        return get_trigger_engine()

    def _parse_actions(self, actions_str: str) -> list:
        """Parse action string into action configs."""
        if not actions_str:
            return [{"type": "notification", "params": {"message": "Trigger fired", "channels": ["telegram"]}}]

        actions = []
        for action in actions_str.split(";;"):
            action = action.strip()
            if not action:
                continue

            # Parse "type:params" format
            if ":" in action:
                action_type, params = action.split(":", 1)
                action_type = action_type.strip().lower()
            else:
                action_type = action.strip().lower()
                params = ""

            if action_type == "notification":
                actions.append({
                    "type": "notification",
                    "params": {"message": params, "channels": ["telegram"]}
                })
            elif action_type == "reminder":
                # Format: "reminder:Take medicine|in 1 hour"
                parts = params.split("|", 1)
                if len(parts) == 2:
                    actions.append({
                        "type": "reminder",
                        "params": {"message": parts[0].strip(), "when": parts[1].strip()}
                    })
            elif action_type == "email":
                # Format: "email:to|subject|body"
                parts = params.split("|", 3)
                if len(parts) >= 3:
                    actions.append({
                        "type": "email",
                        "params": {"to": parts[0], "subject": parts[1], "body": parts[2] if len(parts) > 2 else ""}
                    })
            elif action_type == "skill":
                actions.append({
                    "type": "run_skill",
                    "params": {"skill": params}
                })
            elif action_type == "webhook":
                actions.append({
                    "type": "webhook",
                    "params": {"url": params, "method": "POST"}
                })
            elif action_type == "log":
                actions.append({
                    "type": "log",
                    "params": {"message": params or "Trigger executed"}
                })
            elif action_type == "llm":
                actions.append({
                    "type": "llm",
                    "params": {"prompt": params}
                })

        return actions if actions else [{"type": "notification", "params": {"message": "Trigger fired", "channels": ["telegram"]}}]

    def _infer_trigger_name(self, **kwargs) -> str:
        """Infer a reasonable trigger name when the caller omits it."""
        # Prefer quoted names from description/condition text: called "X" / named "X".
        for key in ("description", "condition", "actions", "schedule"):
            text = str(kwargs.get(key) or "")
            if not text:
                continue
            m = re.search(r'(?:called|named)\s+["\']([^"\']+)["\']', text, re.IGNORECASE)
            if m:
                candidate = m.group(1).strip()
                if candidate:
                    return candidate[:100]

        event = str(kwargs.get("event") or "").strip()
        if event:
            return f"{event.replace('_', ' ').title()} Trigger"[:100]

        schedule = str(kwargs.get("schedule") or "").strip()
        if schedule:
            return f"Scheduled Trigger - {schedule}"[:100]

        return f"Auto Trigger {int(time.time())}"

    def execute(self, action: str, **kwargs) -> Dict[str, Any]:
        try:
            engine = self._get_engine()
            action = (action or "").strip().lower()
            if action in ("create_trigger", "new", "add"):
                action = "create"
            elif action in ("remove",):
                action = "delete"

            if action == "create":
                # Accept common alias params emitted by the planner.
                name = (
                    kwargs.get("name")
                    or kwargs.get("trigger_name")
                    or kwargs.get("trigger")
                    or ""
                ).strip()
                auto_named = False
                if not name:
                    name = self._infer_trigger_name(**kwargs)
                    auto_named = True

                from app.services.trigger_engine import Trigger

                # Parse source (schedule or event)
                sources = []
                schedule = kwargs.get("schedule") or kwargs.get("time") or kwargs.get("when")
                event = kwargs.get("event") or kwargs.get("source_event")

                if schedule:
                    # Convert natural language to cron if needed
                    from app.services.trigger_engine import NaturalLanguageScheduler
                    nl_scheduler = NaturalLanguageScheduler()
                    cron = nl_scheduler.to_cron(schedule)
                    sources.append({"type": "schedule", "cron": cron, "natural_time": schedule})
                elif event:
                    sources.append({"type": "event", "event": event})
                    cond = kwargs.get("condition")
                    if cond:
                        sources[0]["condition"] = cond
                else:
                    return {"status": "error", "output": "", "error": "Either schedule or event is required"}

                # Parse conditions
                conditions = []
                condition = kwargs.get("condition") or kwargs.get("filter") or kwargs.get("rule")
                if condition and not event:
                    conditions.append({"type": "simple", "expr": condition})

                # Parse actions
                actions_text = kwargs.get("actions", "")
                if not actions_text:
                    notif_msg = kwargs.get("notification") or kwargs.get("message")
                    if notif_msg:
                        actions_text = f"notification:{notif_msg}"
                actions = self._parse_actions(actions_text)

                trigger = Trigger(
                    id="",
                    name=name,
                    description=kwargs.get("description", ""),
                    sources=sources,
                    conditions=conditions,
                    actions=actions,
                )

                created = engine.create_trigger(trigger)
                return {
                    "status": "ok",
                    "output": (
                        f"Trigger created: '{name}' (ID: {created.id})"
                        + (" [auto-named]" if auto_named else "")
                    ),
                    "trigger_id": created.id,
                    "error": ""
                }

            elif action == "list":
                triggers = engine.list_triggers()
                if not triggers:
                    return {"status": "ok", "output": "No triggers configured.", "error": ""}

                lines = [f"Triggers ({len(triggers)} total):\n"]
                for t in triggers:
                    status = "🟢" if t.enabled else "🔴"
                    lines.append(f"{status} {t.name} (ID: {t.id})")
                    lines.append(f"   Executions: {t.execution_count}, Errors: {t.error_count}")
                    if t.last_triggered:
                        lines.append(f"   Last triggered: {t.last_triggered}")
                return {"status": "ok", "output": "\n".join(lines), "error": ""}

            elif action == "get":
                tid = kwargs.get("trigger_id")
                if not tid:
                    return {"status": "error", "output": "", "error": "trigger_id is required"}

                trigger = engine.get_trigger(tid)
                if not trigger:
                    return {"status": "error", "output": "", "error": f"Trigger {tid} not found"}

                lines = [
                    f"Trigger: {trigger.name}",
                    f"ID: {trigger.id}",
                    f"Status: {'enabled' if trigger.enabled else 'disabled'}",
                    f"Description: {trigger.description or 'None'}",
                    f"Sources: {trigger.sources}",
                    f"Conditions: {trigger.conditions or 'None'}",
                    f"Actions: {trigger.actions}",
                    f"Executions: {trigger.execution_count}",
                    f"Errors: {trigger.error_count}",
                ]
                if trigger.last_triggered:
                    lines.append(f"Last triggered: {trigger.last_triggered}")
                return {"status": "ok", "output": "\n".join(lines), "error": ""}

            elif action == "delete":
                tid = kwargs.get("trigger_id")
                if not tid:
                    return {"status": "error", "output": "", "error": "trigger_id is required"}

                if engine.delete_trigger(tid):
                    return {"status": "ok", "output": f"Trigger {tid} deleted", "error": ""}
                return {"status": "error", "output": "", "error": f"Trigger {tid} not found"}

            elif action == "enable":
                tid = kwargs.get("trigger_id")
                if not tid:
                    return {"status": "error", "output": "", "error": "trigger_id is required"}

                if engine.enable_trigger(tid):
                    return {"status": "ok", "output": f"Trigger {tid} enabled", "error": ""}
                return {"status": "error", "output": "", "error": f"Trigger {tid} not found"}

            elif action == "disable":
                tid = kwargs.get("trigger_id")
                if not tid:
                    return {"status": "error", "output": "", "error": "trigger_id is required"}

                if engine.disable_trigger(tid):
                    return {"status": "ok", "output": f"Trigger {tid} disabled", "error": ""}
                return {"status": "error", "output": "", "error": f"Trigger {tid} not found"}

            elif action == "trigger":
                tid = kwargs.get("trigger_id")
                if not tid:
                    return {"status": "error", "output": "", "error": "trigger_id is required"}

                import asyncio
                result = asyncio.run(engine.trigger(tid, {"source": "manual"}))
                if result.get("success"):
                    return {"status": "ok", "output": f"Trigger {tid} executed", "error": ""}
                return {"status": "error", "output": "", "error": result.get("error", "Trigger failed")}

            else:
                return {"status": "error", "output": "", "error": f"Unknown action: {action}"}

        except Exception as e:
            logger.exception("manage_triggers failed")
            return {"status": "error", "output": "", "error": str(e)}


class SearchCodebaseTool(Tool):
    """Search the indexed codebase."""

    def __init__(self, codebase_service: CodebaseService):
        self.codebase_service = codebase_service
        schema = ToolSchema(
            name="search_codebase",
            description="Search the indexed codebase for relevant files, functions, and snippets.",
            category=ToolCategory.RESEARCH,
            parameters=[
                ToolParameter("query", str, "Natural-language code search query", required=True),
            ],
            returns="Top code search results as formatted text",
        )
        super().__init__(schema)

    def execute(self, query: str) -> Dict[str, Any]:
        try:
            results = self.codebase_service.query_codebase(query, top_k=5)
            if not results:
                return {"status": "ok", "output": "No indexed code results found.", "error": ""}

            lines: List[str] = []
            for index, item in enumerate(results, start=1):
                snippet = item.get("content", "").strip().replace("\r", "")
                snippet = "\n".join(snippet.splitlines()[:8]).strip()
                lines.append(
                    f"{index}. {item.get('file_path')} "
                    f"(lines {item.get('start_line')}-{item.get('end_line')}, "
                    f"language={item.get('language')}, symbol={item.get('function_name') or 'n/a'}, "
                    f"score={item.get('similarity_score'):.4f})\n{snippet}"
                )

            return {"status": "ok", "output": "\n\n".join(lines), "error": ""}
        except Exception as e:
            logger.exception("search_codebase failed")
            return {"status": "error", "output": "", "error": str(e)}


class GetFileSummaryTool(Tool):
    """Summarize an indexed file."""

    def __init__(self, codebase_service: CodebaseService):
        self.codebase_service = codebase_service
        schema = ToolSchema(
            name="get_file_summary",
            description="Summarize a file from the indexed codebase.",
            category=ToolCategory.RESEARCH,
            parameters=[
                ToolParameter("file_path", str, "Absolute path to the indexed file", required=True),
            ],
            returns="Concise file summary",
        )
        super().__init__(schema)

    def execute(self, file_path: str) -> Dict[str, Any]:
        try:
            summary = self.codebase_service.get_file_summary(file_path)
            return {"status": "ok", "output": summary, "error": ""}
        except Exception as e:
            logger.exception("get_file_summary tool failed")
            return {"status": "error", "output": "", "error": str(e)}


class ReviewLatestCodeTool(Tool):
    """Review the latest git diff for a repository."""

    def __init__(self, code_review_service: CodeReviewService):
        self.code_review_service = code_review_service
        schema = ToolSchema(
            name="review_latest_code",
            description="Review the latest git diff in a repository and summarize quality, security, and improvements.",
            category=ToolCategory.RESEARCH,
            parameters=[
                ToolParameter("repo_path", str, "Path to the git repository", required=True),
            ],
            returns="Concise code review summary",
        )
        super().__init__(schema)

    def execute(self, repo_path: str) -> Dict[str, Any]:
        try:
            report = self.code_review_service.review_diff(repo_path)
            top_suggestions: List[str] = []
            for item in report.get("per_file", []):
                for suggestion in item.get("suggestions", []):
                    if suggestion not in top_suggestions:
                        top_suggestions.append(suggestion)
                    if len(top_suggestions) >= 3:
                        break
                if len(top_suggestions) >= 3:
                    break

            summary = (
                f"Overall score: {report.get('overall_score', 0.0)}/10\n"
                f"Files reviewed: {report.get('files_reviewed', 0)}\n"
                f"Security warnings: {len(report.get('security_warnings', []))}"
            )
            if top_suggestions:
                summary += "\nTop suggestions:\n" + "\n".join(f"- {item}" for item in top_suggestions)
            return {"status": "ok", "output": summary, "error": ""}
        except Exception as e:
            logger.exception("review_latest_code failed")
            return {"status": "error", "output": "", "error": str(e)}


class GenerateTestsTool(Tool):
    """Generate tests for a target file."""

    def __init__(self, testing_service: TestingService):
        self.testing_service = testing_service
        schema = ToolSchema(
            name="generate_tests",
            description="Generate Python unittest tests for a target source file in a repository.",
            category=ToolCategory.RESEARCH,
            parameters=[
                ToolParameter("repo_path", str, "Path to the repository root", required=True),
                ToolParameter("target_path", str, "Path to the file to test", required=True),
                ToolParameter("framework", str, "Test framework to use", required=False, default="unittest"),
            ],
            returns="Generated test file path and summary",
        )
        super().__init__(schema)

    def execute(self, repo_path: str, target_path: str, framework: str = "unittest") -> Dict[str, Any]:
        try:
            result = self.testing_service.generate_tests(repo_path, target_path, framework=framework)
            output = (
                f"Generated tests: {result.get('generated_test_path')}\n"
                f"Summary: {result.get('summary', '')}"
            )
            return {"status": "ok", "output": output, "error": ""}
        except Exception as e:
            logger.exception("generate_tests failed")
            return {"status": "error", "output": "", "error": str(e)}


class RunTestSuiteTool(Tool):
    """Run the unittest suite for a repository."""

    def __init__(self, testing_service: TestingService):
        self.testing_service = testing_service
        schema = ToolSchema(
            name="run_test_suite",
            description="Run the Python unittest suite for a repository, optionally scoped to one test module.",
            category=ToolCategory.RESEARCH,
            parameters=[
                ToolParameter("repo_path", str, "Path to the repository root", required=True),
                ToolParameter("test_path", str, "Optional path to a specific test file", required=False, default=None),
            ],
            returns="Test run summary with run ID and pass/fail counts",
        )
        super().__init__(schema)

    def execute(self, repo_path: str, test_path: Optional[str] = None) -> Dict[str, Any]:
        try:
            result = self.testing_service.run_tests(repo_path, test_path=test_path)
            output = (
                f"Run ID: {result.get('run_id')}\n"
                f"Status: {result.get('status')}\n"
                f"Passed: {result.get('passed', 0)}\n"
                f"Failed: {result.get('failed', 0)}"
            )
            return {"status": "ok", "output": output, "error": ""}
        except Exception as e:
            logger.exception("run_test_suite failed")
            return {"status": "error", "output": "", "error": str(e)}


class ExplainTestFailuresTool(Tool):
    """Explain failures from a saved test run."""

    def __init__(self, testing_service: TestingService):
        self.testing_service = testing_service
        schema = ToolSchema(
            name="explain_test_failures",
            description="Explain the likely causes of failures from a saved test run.",
            category=ToolCategory.RESEARCH,
            parameters=[
                ToolParameter("repo_path", str, "Path to the repository root", required=True),
                ToolParameter("run_id", str, "Saved test run ID", required=True),
            ],
            returns="Concise failure explanation",
        )
        super().__init__(schema)

    def execute(self, repo_path: str, run_id: str) -> Dict[str, Any]:
        try:
            result = self.testing_service.explain_test_failures(repo_path, run_id)
            lines = [result.get("summary", "No explanation available.")]
            for item in result.get("likely_causes", [])[:3]:
                lines.append(f"- {item}")
            return {"status": "ok", "output": "\n".join(lines), "error": ""}
        except Exception as e:
            logger.exception("explain_test_failures failed")
            return {"status": "error", "output": "", "error": str(e)}


class CompareTestRegressionsTool(Tool):
    """Compare two saved test runs for regressions."""

    def __init__(self, testing_service: TestingService):
        self.testing_service = testing_service
        schema = ToolSchema(
            name="compare_test_regressions",
            description="Compare two saved test runs and summarize regressions or improvements.",
            category=ToolCategory.RESEARCH,
            parameters=[
                ToolParameter("repo_path", str, "Path to the repository root", required=True),
                ToolParameter("baseline_run_id", str, "Baseline test run ID", required=True),
                ToolParameter("candidate_run_id", str, "Candidate test run ID", required=True),
            ],
            returns="Regression comparison summary",
        )
        super().__init__(schema)

    def execute(self, repo_path: str, baseline_run_id: str, candidate_run_id: str) -> Dict[str, Any]:
        try:
            result = self.testing_service.compare_regressions(repo_path, baseline_run_id, candidate_run_id)
            output = (
                f"{result.get('summary', '')}\n"
                f"Added failures: {len(result.get('added_failures', []))}\n"
                f"Fixed failures: {len(result.get('fixed_failures', []))}"
            )
            return {"status": "ok", "output": output.strip(), "error": ""}
        except Exception as e:
            logger.exception("compare_test_regressions failed")
            return {"status": "error", "output": "", "error": str(e)}


class RunOvernightImprovementTool(Tool):
    """Trigger the overnight self-improvement loop manually."""

    def __init__(self, overnight_service: OvernightImprovementService):
        self.overnight_service = overnight_service
        schema = ToolSchema(
            name="run_overnight_improvement",
            description="Run Jarvis overnight self-improvement now and return a concise summary.",
            category=ToolCategory.RESEARCH,
            parameters=[
                ToolParameter("reason", str, "Optional reason for the manual overnight run", required=False, default="manual"),
            ],
            returns="Overnight run summary",
        )
        super().__init__(schema)

    def execute(self, reason: str = "manual") -> Dict[str, Any]:
        try:
            report = self.overnight_service.trigger_now(reason=reason or "manual")
            if report.get("status") in {"busy", "skipped"}:
                return {"status": "ok", "output": report.get("message", ""), "error": ""}

            output = (
                f"Run ID: {report.get('run_id')}\n"
                f"Status: {report.get('status')}\n"
                f"Applied changes: {len(report.get('applied_changes', []))}\n"
                f"Summary: {report.get('summary', '')}"
            )
            return {"status": "ok", "output": output, "error": ""}
        except Exception as e:
            logger.exception("run_overnight_improvement failed")
            return {"status": "error", "output": "", "error": str(e)}


def create_core_tools(
    code_execution_service: CodeExecutionService,
    automation_service: AutomationService,
    realtime_service,
    groq_service=None,
    self_learning_service: Optional[SelfLearningService] = None,
    vector_store_service=None,
    graph_service=None,
    vision_service: Optional[VisionService] = None,
    screen_service: Optional[ScreenService] = None,
    ingestion_service: Optional[DocumentIngestionService] = None,
    reminder_service=None,
    goal_service: Optional[GoalService] = None,
    fact_checker: Optional[FactChecker] = None,
    long_term_memory=None,
    telegram_service: Optional[TelegramService] = None,
    codebase_service: Optional[CodebaseService] = None,
    code_review_service: Optional[CodeReviewService] = None,
    testing_service: Optional[TestingService] = None,
    overnight_service: Optional[OvernightImprovementService] = None,
) -> List[Tool]:
    """
    Create and return all core tools.
    This is the factory function to initialize tools with their dependencies.
    """
    tools = [
        ReadFileTool(),
        WriteFileTool(),
        ListFilesTool(),
        ExecutePythonTool(code_execution_service),
        ShellCommandTool(automation_service),
        WebSearchTool(realtime_service),
    ]
    if groq_service:
        tools.append(SynthesizeAndSaveTool(groq_service))
    if self_learning_service:
        tools.append(RememberFactTool(self_learning_service))
        tools.append(ForgetFactTool(self_learning_service))
        tools.append(QueryKnowledgeTool(self_learning_service, vector_store_service, graph_service))
    if vision_service:
        tools.append(AnalyzeImageTool(vision_service))
    if screen_service:
        tools.append(GetActiveWindowTool(screen_service))
        if vision_service:
            tools.append(AnalyzeScreenTool(screen_service, vision_service, telegram_service))
    if ingestion_service:
        tools.append(IngestDocumentTool(ingestion_service))
        tools.append(ListDocumentsTool(ingestion_service))
        tools.append(ReadDocumentTool(ingestion_service))
        tools.append(SummarizeDocumentTool(ingestion_service, groq_service))
    if reminder_service:
        tools.append(CreateReminderTool(reminder_service))
    if goal_service:
        tools.append(ManageGoalTool(goal_service))
    if fact_checker:
        tools.append(VerifyFactTool(fact_checker))
    if long_term_memory:
        tools.append(RecallMemoryTool(long_term_memory))
    if graph_service:
        tools.append(GetProjectContextTool(graph_service))
    if telegram_service:
        tools.append(SendToTelegramTool(telegram_service))
    if codebase_service:
        tools.append(SearchCodebaseTool(codebase_service))
        tools.append(GetFileSummaryTool(codebase_service))
    if code_review_service:
        tools.append(ReviewLatestCodeTool(code_review_service))
    if testing_service:
        tools.append(GenerateTestsTool(testing_service))
        tools.append(RunTestSuiteTool(testing_service))
        tools.append(ExplainTestFailuresTool(testing_service))
        tools.append(CompareTestRegressionsTool(testing_service))
    if overnight_service:
        tools.append(RunOvernightImprovementTool(overnight_service))

    # Always add trigger management tool
    tools.append(ManageTriggersTool())
    
    # Browser automation tools (Tier 4.2)
    try:
        from app.tools.browser_tools import create_browser_tools
        browser_tools = create_browser_tools()
        tools.extend(browser_tools)
        logger.info(f"Registered {len(browser_tools)} browser automation tools")
    except Exception as e:
        logger.warning(f"Could not load browser tools: {e}")

    return tools
