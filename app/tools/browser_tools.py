"""
Browser Automation Tools
========================
Tools for web browsing, screenshot capture, form filling, and content extraction.
"""

import atexit
import asyncio
import json
import logging
import re
import threading
from urllib.parse import urlparse
from typing import Any, Dict

from app.services.browser_agent_service import get_browser_agent_service
from app.services.browser_automation_service import get_browser_automation
from app.tools.base import Tool, ToolCategory, ToolParameter, ToolSchema

logger = logging.getLogger("J.A.R.V.I.S")

_VALID_EXTRACT_TYPES = {"text", "html", "links", "images"}
_VALID_WAIT_UNTIL = {"load", "domcontentloaded", "networkidle"}


class _BackgroundLoopRunner:
    """Runs async browser calls on a single dedicated event loop thread."""

    def __init__(self):
        self._loop = None
        self._thread = None
        self._lock = threading.Lock()
        self._ready = threading.Event()

    def _thread_main(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        self._ready.set()
        loop.run_forever()
        loop.close()

    def _ensure_started(self):
        with self._lock:
            if self._thread and self._thread.is_alive() and self._loop and not self._loop.is_closed():
                return
            self._ready.clear()
            self._thread = threading.Thread(target=self._thread_main, daemon=True, name="jarvis-browser-loop")
            self._thread.start()
        self._ready.wait(timeout=5)
        if not self._loop:
            raise RuntimeError("Failed to start browser event loop")

    def run(self, coro):
        self._ensure_started()
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result()

    def stop(self):
        with self._lock:
            loop = self._loop
            thread = self._thread
            self._loop = None
            self._thread = None
        if loop and not loop.is_closed():
            try:
                from app.services.browser_agent_service import get_browser_agent_service
                cleanup_future = asyncio.run_coroutine_threadsafe(
                    get_browser_agent_service().cleanup(),
                    loop,
                )
                cleanup_future.result(timeout=5)
                from app.services.browser_service import get_browser_service
                shutdown_future = asyncio.run_coroutine_threadsafe(
                    get_browser_service().shutdown_async(),
                    loop,
                )
                shutdown_future.result(timeout=10)
            except Exception:
                pass
            loop.call_soon_threadsafe(loop.stop)
        if thread and thread.is_alive():
            thread.join(timeout=2)


_LOOP_RUNNER = _BackgroundLoopRunner()
atexit.register(_LOOP_RUNNER.stop)


def _validate_url(url: Any) -> tuple[bool, str, str]:
    if not isinstance(url, str) or not url.strip():
        return False, "URL is required and must be a non-empty string", ""

    normalized = url.strip()
    if not normalized.startswith(("http://", "https://")):
        return False, "URL must start with http:// or https://", ""

    try:
        parsed = urlparse(normalized)
    except Exception:
        return False, "Invalid URL format", ""

    if not parsed.netloc:
        return False, "Invalid URL: domain is missing", ""

    host = (parsed.hostname or "").lower()
    if host in {"localhost", "127.0.0.1", "::1"}:
        return False, "Localhost URLs are blocked for security", ""

    return True, "", normalized


def _validate_wait_until(wait_until: str) -> tuple[bool, str]:
    if wait_until not in _VALID_WAIT_UNTIL:
        return False, f"wait_until must be one of: {sorted(_VALID_WAIT_UNTIL)}"
    return True, ""


def _sanitize_filename(filename: str, required_ext: str) -> str:
    if not filename:
        return ""

    cleaned = filename.replace("\\", "/").split("/")[-1].strip()
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", cleaned)[:255]
    if cleaned and not cleaned.lower().endswith(required_ext):
        cleaned += required_ext
    return cleaned


def _parse_key_value_pairs(raw: str, pair_label: str) -> tuple[bool, str, Dict[str, str]]:
    if not isinstance(raw, str) or not raw.strip():
        return False, f"{pair_label} must be a non-empty string", {}

    parsed: Dict[str, str] = {}
    errors = []
    for idx, token in enumerate(raw.split(","), start=1):
        pair = token.strip()
        if not pair:
            continue
        if "=" not in pair:
            errors.append(f"Pair {idx} is missing '='")
            continue

        key, value = pair.rsplit("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            errors.append(f"Pair {idx} has an empty key")
            continue
        if not value:
            errors.append(f"Pair {idx} has an empty value")
            continue
        parsed[key] = value

    if errors:
        return False, "; ".join(errors), {}
    if not parsed:
        return False, f"No valid {pair_label.lower()} provided", {}
    return True, "", parsed


class BrowserToolBase(Tool):
    """Shared helpers for browser tools."""

    def __init__(self, schema: ToolSchema):
        super().__init__(schema)
        self.automation = get_browser_automation()

    def _run_async_safe(self, coro):
        return _LOOP_RUNNER.run(coro)


class BrowseUrlTool(BrowserToolBase):
    """Navigate to a URL and extract content."""

    def __init__(self):
        schema = ToolSchema(
            name="browse_url",
            description=(
                "Navigate to a webpage and extract its content. "
                "Useful for reading web pages, checking information, or scraping data. "
                "Supports extracting text, HTML, links, or images."
            ),
            category=ToolCategory.WEB,
            parameters=[
                ToolParameter("url", str, "The URL to navigate to (must start with http:// or https://)", required=True),
                ToolParameter("extract_content", bool, "Whether to extract page content (default: True)", required=False, default=True),
                ToolParameter("extract_type", str, "What to extract: 'text' (default), 'html', 'links', 'images'", required=False, default="text"),
                ToolParameter("wait_until", str, "When to consider page loaded: 'load', 'domcontentloaded', 'networkidle' (default)", required=False, default="networkidle"),
                ToolParameter("headless", bool, "Run browser headless (default: False - visible)", required=False, default=False),
            ],
            returns="Page info including URL, title, status, and extracted content",
            dangerous=False,
        )
        super().__init__(schema)

    def execute(
        self,
        url: str,
        extract_content: bool = True,
        extract_type: str = "text",
        wait_until: str = "networkidle",
        headless: bool = False,
    ) -> Dict[str, Any]:
        ok, error, normalized_url = _validate_url(url)
        if not ok:
            return {"status": "error", "output": "", "error": error, "data": {}}
        if extract_type not in _VALID_EXTRACT_TYPES:
            return {"status": "error", "output": "", "error": f"extract_type must be one of: {sorted(_VALID_EXTRACT_TYPES)}", "data": {}}
        wait_ok, wait_error = _validate_wait_until(wait_until)
        if not wait_ok:
            return {"status": "error", "output": "", "error": wait_error, "data": {}}

        try:
            result = self._run_async_safe(
                self.automation.browse_url(
                    url=normalized_url,
                    extract_content=extract_content,
                    extract_type=extract_type,
                    wait_until=wait_until,
                    headless=headless,
                )
            )
            data = result.data or {}
            if not result.success:
                return {"status": "error", "output": "", "error": result.error or "Browse failed", "data": data}

            output = [
                f"Browsed: {data.get('url', normalized_url)}",
                f"Title: {data.get('title', 'N/A')}",
                f"Status: {data.get('status', 'N/A')}",
            ]
            if extract_content and "content" in data:
                content = data["content"] or {}
                if extract_type == "text":
                    text = str(content.get("text", ""))[:1000]
                    output.append(f"\nContent:\n{text}...")
                elif extract_type == "links":
                    links = content.get("links", []) or []
                    output.append(f"\nFound {len(links)} links")
                    for link in links[:5]:
                        output.append(f"  - {str(link.get('text', ''))[:50]}: {link.get('href', '')}")
                elif extract_type == "images":
                    images = content.get("images", []) or []
                    output.append(f"\nFound {len(images)} images")

            return {"status": "ok", "output": "\n".join(output), "data": data, "error": ""}
        except Exception as e:
            logger.exception("browse_url failed")
            return {"status": "error", "output": "", "error": str(e), "data": {}}


class TakeWebScreenshotTool(BrowserToolBase):
    """Take screenshot of any webpage."""

    def __init__(self):
        schema = ToolSchema(
            name="take_web_screenshot",
            description=(
                "Capture a screenshot of a webpage. "
                "Useful for documentation, monitoring, or saving visual information. "
                "Can capture full page or specific elements."
            ),
            category=ToolCategory.WEB,
            parameters=[
                ToolParameter("url", str, "The URL to screenshot", required=True),
                ToolParameter("full_page", bool, "Capture full page (True) or just visible area (False). Default: True", required=False, default=True),
                ToolParameter("selector", str, "CSS selector to capture specific element (optional, e.g., '#content', '.main')", required=False),
                ToolParameter("filename", str, "Custom filename (optional, will auto-generate if not provided)", required=False),
                ToolParameter("headless", bool, "Run browser headless (default: False)", required=False, default=False),
            ],
            returns="Path to saved screenshot file",
            dangerous=False,
        )
        super().__init__(schema)

    def execute(
        self,
        url: str,
        full_page: bool = True,
        selector: str = None,
        filename: str = None,
        headless: bool = False,
    ) -> Dict[str, Any]:
        ok, error, normalized_url = _validate_url(url)
        if not ok:
            return {"status": "error", "output": "", "error": error, "data": {}}

        safe_filename = _sanitize_filename(filename or "", ".png") or None
        try:
            result = self._run_async_safe(
                self.automation.take_screenshot(
                    url=normalized_url,
                    full_page=full_page,
                    selector=selector,
                    output_filename=safe_filename,
                    headless=headless,
                )
            )
            data = result.data or {}
            if not result.success:
                return {"status": "error", "output": "", "error": result.error or "Screenshot failed", "data": data}

            screenshot_path = data.get("screenshot_path", "")
            output = [f"Screenshot saved: {screenshot_path}", f"URL: {data.get('url', normalized_url)}"]
            if full_page:
                output.append("Captured: Full page")
            elif selector:
                output.append(f"Captured: Element '{selector}'")
            else:
                output.append("Captured: Visible area")

            return {"status": "ok", "output": "\n".join(output), "screenshot_path": screenshot_path, "data": data, "error": ""}
        except Exception as e:
            logger.exception("take_web_screenshot failed")
            return {"status": "error", "output": "", "error": str(e), "data": {}}


class FillWebFormTool(BrowserToolBase):
    """Fill and submit web forms automatically."""

    def __init__(self):
        schema = ToolSchema(
            name="fill_web_form",
            description=(
                "Fill and submit web forms automatically. "
                "Use CSS selectors to identify form fields. "
                "Useful for automating repetitive form submissions."
            ),
            category=ToolCategory.WEB,
            parameters=[
                ToolParameter("url", str, "The URL of the page containing the form", required=True),
                ToolParameter(
                    "form_data",
                    str,
                    "Form data as key=value pairs separated by commas. "
                    "Keys can be field names or CSS selectors. "
                    "Format: 'email=test@example.com, #password=secret'.",
                    required=True,
                ),
                ToolParameter("submit_selector", str, "CSS selector for the submit button (optional, e.g., '#submit', 'button[type=submit]')", required=False),
                ToolParameter("wait_for_navigation", bool, "Wait for page to navigate after submit (default: True)", required=False, default=True),
                ToolParameter("headless", bool, "Run browser headless (default: False)", required=False, default=False),
            ],
            returns="Form submission result with new page URL",
            dangerous=True,
        )
        super().__init__(schema)

    def execute(
        self,
        url: str,
        form_data: str,
        submit_selector: str = None,
        wait_for_navigation: bool = True,
        headless: bool = False,
    ) -> Dict[str, Any]:
        ok, error, normalized_url = _validate_url(url)
        if not ok:
            return {"status": "error", "output": "", "error": error, "data": {}}

        parsed_ok, parse_error, data_dict = _parse_key_value_pairs(form_data, "Form data")
        if not parsed_ok:
            return {"status": "error", "output": "", "error": parse_error, "data": {}}

        try:
            result = self._run_async_safe(
                self.automation.fill_form(
                    url=normalized_url,
                    form_data=data_dict,
                    submit_selector=submit_selector,
                    wait_for_navigation=wait_for_navigation,
                    headless=headless,
                )
            )
            data = result.data or {}
            if not result.success:
                return {"status": "error", "output": "", "error": result.error or "Form submission failed", "data": data}

            output = [
                "Form submitted successfully",
                f"URL: {data.get('url', normalized_url)}",
                f"Title: {data.get('title', 'N/A')}",
                f"Filled fields: {', '.join(data.get('filled_fields', []))}",
            ]
            if data.get("errors"):
                output.append(f"\nWarnings: {', '.join(data['errors'])}")

            return {"status": "ok", "output": "\n".join(output), "data": data, "error": ""}
        except Exception as e:
            logger.exception("fill_web_form failed")
            return {"status": "error", "output": "", "error": str(e), "data": {}}


class GenerateWebPdfTool(BrowserToolBase):
    """Convert webpage to PDF."""

    def __init__(self):
        schema = ToolSchema(
            name="generate_web_pdf",
            description=(
                "Convert a webpage to PDF format. "
                "Useful for saving articles, reports, or documentation. "
                "Generates print-ready PDF with A4 format."
            ),
            category=ToolCategory.WEB,
            parameters=[
                ToolParameter("url", str, "The URL to convert to PDF", required=True),
                ToolParameter("filename", str, "Custom filename for the PDF (optional)", required=False),
                ToolParameter("wait_until", str, "When to consider page loaded: 'load', 'domcontentloaded', 'networkidle' (default)", required=False, default="networkidle"),
                ToolParameter("headless", bool, "Run browser headless (default: False)", required=False, default=False),
            ],
            returns="Path to generated PDF file",
            dangerous=False,
        )
        super().__init__(schema)

    def execute(
        self,
        url: str,
        filename: str = None,
        wait_until: str = "networkidle",
        headless: bool = False,
    ) -> Dict[str, Any]:
        ok, error, normalized_url = _validate_url(url)
        if not ok:
            return {"status": "error", "output": "", "error": error, "data": {}}
        wait_ok, wait_error = _validate_wait_until(wait_until)
        if not wait_ok:
            return {"status": "error", "output": "", "error": wait_error, "data": {}}

        safe_filename = _sanitize_filename(filename or "", ".pdf") or None
        try:
            result = self._run_async_safe(
                self.automation.generate_pdf(
                    url=normalized_url,
                    output_filename=safe_filename,
                    wait_until=wait_until,
                    headless=headless,
                )
            )
            data = result.data or {}
            if not result.success:
                return {"status": "error", "output": "", "error": result.error or "PDF generation failed", "data": data}

            output = [
                f"PDF generated: {data.get('pdf_path', '')}",
                f"URL: {data.get('url', normalized_url)}",
                f"Filename: {data.get('filename', '')}",
            ]
            return {"status": "ok", "output": "\n".join(output), "pdf_path": data.get("pdf_path", ""), "data": data, "error": ""}
        except Exception as e:
            logger.exception("generate_web_pdf failed")
            return {"status": "error", "output": "", "error": str(e), "data": {}}


class ScrapeWebDataTool(BrowserToolBase):
    """Extract structured data from webpages using CSS selectors."""

    def __init__(self):
        schema = ToolSchema(
            name="scrape_web_data",
            description=(
                "Extract structured data from webpages using CSS selectors. "
                "Specify field names and their corresponding CSS selectors. "
                "Useful for scraping prices, titles, descriptions, etc."
            ),
            category=ToolCategory.WEB,
            parameters=[
                ToolParameter("url", str, "The URL to scrape", required=True),
                ToolParameter("selectors", str, "Selectors as 'field=selector' pairs separated by commas. Example: 'title=h1, price=.price, desc=#description'", required=True),
                ToolParameter("headless", bool, "Run browser headless (default: False)", required=False, default=False),
            ],
            returns="Extracted data as key-value pairs",
            dangerous=False,
        )
        super().__init__(schema)

    def execute(self, url: str, selectors: str, headless: bool = False) -> Dict[str, Any]:
        ok, error, normalized_url = _validate_url(url)
        if not ok:
            return {"status": "error", "output": "", "error": error, "data": {}}

        parsed_ok, parse_error, selectors_dict = _parse_key_value_pairs(selectors, "Selectors")
        if not parsed_ok:
            return {"status": "error", "output": "", "error": parse_error, "data": {}}

        try:
            result = self._run_async_safe(
                self.automation.scrape_data(url=normalized_url, selectors=selectors_dict, headless=headless)
            )
            data = result.data or {}
            if not result.success:
                return {"status": "error", "output": "", "error": result.error or "Scraping failed", "data": data}

            output = [f"Scraped: {data.get('url', normalized_url)}", f"Title: {data.get('title', 'N/A')}", "\nExtracted data:"]
            for field, value in data.items():
                if field in {"url", "title"}:
                    continue
                rendered = value[:200] if isinstance(value, str) else value
                output.append(f"  {field}: {rendered if rendered else 'N/A'}")

            return {"status": "ok", "output": "\n".join(output), "data": data, "error": ""}
        except Exception as e:
            logger.exception("scrape_web_data failed")
            return {"status": "error", "output": "", "error": str(e), "data": {}}


class DownloadFromWebTool(BrowserToolBase):
    """Download files from URLs."""

    def __init__(self):
        schema = ToolSchema(
            name="download_from_web",
            description=("Download files from web URLs. Automatically handles file downloads. Saved to the downloads folder."),
            category=ToolCategory.WEB,
            parameters=[
                ToolParameter("url", str, "The URL to download from", required=True),
                ToolParameter("filename", str, "Custom filename (optional, uses server suggested name if not provided)", required=False),
                ToolParameter("headless", bool, "Run browser headless (default: False)", required=False, default=False),
            ],
            returns="Path to downloaded file",
            dangerous=False,
        )
        super().__init__(schema)

    def execute(self, url: str, filename: str = None, headless: bool = False) -> Dict[str, Any]:
        ok, error, normalized_url = _validate_url(url)
        if not ok:
            return {"status": "error", "output": "", "error": error, "data": {}}

        safe_filename = _sanitize_filename(filename or "", "") or None
        try:
            result = self._run_async_safe(
                self.automation.download_file(url=normalized_url, filename=safe_filename, headless=headless)
            )
            data = result.data or {}
            if not result.success:
                return {"status": "error", "output": "", "error": result.error or "Download failed", "data": data}

            output = [
                f"Downloaded: {data.get('filename', '')}",
                f"Path: {data.get('download_path', '')}",
                f"Source: {data.get('url', normalized_url)}",
            ]
            return {
                "status": "ok",
                "output": "\n".join(output),
                "download_path": data.get("download_path", ""),
                "filename": data.get("filename", ""),
                "data": data,
                "error": "",
            }
        except Exception as e:
            logger.exception("download_from_web failed")
            return {"status": "error", "output": "", "error": str(e), "data": {}}


class RunBrowserAgentTaskTool(BrowserToolBase):
    """Run autonomous multi-step browser AI agent tasks."""

    def __init__(self):
        schema = ToolSchema(
            name="run_browser_agent_task",
            description=(
                "Run an autonomous browser AI agent task. "
                "It can plan and execute multi-step workflows with extraction and artifacts."
            ),
            category=ToolCategory.WEB,
            parameters=[
                ToolParameter("goal", str, "Natural-language goal for the web agent", required=True),
                ToolParameter("plan_json", str, "Optional explicit JSON plan with steps", required=False),
                ToolParameter("wait_for_completion", bool, "Wait for completion before returning", required=False, default=True),
                ToolParameter("max_steps", int, "Maximum allowed steps", required=False, default=25),
                ToolParameter("max_duration_ms", int, "Maximum total runtime in ms", required=False, default=120000),
                ToolParameter("headless", bool, "Run browser headless", required=False, default=False),
                ToolParameter("session_mode", str, "Session mode: ephemeral|persistent", required=False, default="ephemeral"),
                ToolParameter("trace", bool, "Persist execution trace logs", required=False, default=True),
                ToolParameter("max_artifact_size_mb", int, "Max single artifact size in MB", required=False, default=25),
                ToolParameter("max_artifacts", int, "Max total artifacts per run", required=False, default=20),
            ],
            returns="Run status, extracted data, artifacts, and execution metrics.",
            dangerous=True,
        )
        super().__init__(schema)
        self.browser_agent = get_browser_agent_service()

    def execute(
        self,
        goal: str = None,
        plan_json: str = None,
        plan: Any = None,
        wait_for_completion: bool = True,
        max_steps: int = 25,
        max_duration_ms: int = 120000,
        headless: bool = False,
        session_mode: str = "ephemeral",
        trace: bool = True,
        max_artifact_size_mb: int = 25,
        max_artifacts: int = 20,
        **kwargs,
    ) -> Dict[str, Any]:
        if not goal:
            goal = (
                kwargs.get("task")
                or kwargs.get("request")
                or kwargs.get("instruction")
                or kwargs.get("objective")
                or kwargs.get("query")
            )
        if not isinstance(goal, str) or not goal.strip():
            return {"status": "error", "output": "", "error": "goal is required", "data": {}}

        plan_obj = None
        if kwargs.get("max_duration_seconds") is not None and not kwargs.get("max_duration_ms"):
            try:
                max_duration_ms = int(kwargs["max_duration_seconds"]) * 1000
            except Exception:
                pass

        if kwargs.get("wait") is not None:
            wait_for_completion = bool(kwargs["wait"])

        if kwargs.get("plan_json") and not plan_json:
            plan_json = kwargs.get("plan_json")

        if isinstance(plan_json, str) and plan_json.strip():
            try:
                parsed = json.loads(plan_json)
                if isinstance(parsed, list):
                    plan_obj = {
                        "goal": goal,
                        "steps": parsed,
                        "max_steps": max_steps,
                        "max_duration_ms": max_duration_ms,
                        "headless": headless,
                        "trace": trace,
                    }
                elif isinstance(parsed, dict):
                    plan_obj = parsed
                else:
                    return {"status": "error", "output": "", "error": "plan_json must be a JSON object or array", "data": {}}
            except Exception as e:
                return {"status": "error", "output": "", "error": f"Invalid plan_json: {e}", "data": {}}
        elif isinstance(plan, list):
            plan_obj = {
                "goal": goal,
                "steps": plan,
                "max_steps": max_steps,
                "max_duration_ms": max_duration_ms,
                        "headless": headless,
                        "session_mode": session_mode,
                        "trace": trace,
                        "max_artifact_size_mb": max_artifact_size_mb,
                        "max_artifacts": max_artifacts,
                    }
        elif isinstance(plan, dict):
            plan_obj = plan

        try:
            result = self._run_async_safe(
                self.browser_agent.run(
                    goal=goal.strip(),
                    plan=plan_obj,
                    controls={
                        "max_steps": max_steps,
                        "max_duration_ms": max_duration_ms,
                        "headless": headless,
                        "session_mode": session_mode,
                        "trace": trace,
                        "max_artifact_size_mb": max_artifact_size_mb,
                        "max_artifacts": max_artifacts,
                    },
                    wait_for_completion=wait_for_completion,
                )
            )

            status = result.get("status", "failed")
            if status in {"failed", "canceled"}:
                return {
                    "status": "error",
                    "output": "",
                    "error": result.get("error_message", "Browser agent run failed"),
                    "data": result,
                }

            output = [
                f"Run ID: {result.get('run_id', '')}",
                f"Status: {status}",
                f"Steps executed: {result.get('steps_executed', 0)}",
            ]
            artifacts = result.get("artifacts", {}) or {}
            output.append(
                "Artifacts: screenshots={0}, downloads={1}, pdfs={2}".format(
                    len(artifacts.get("screenshots", [])),
                    len(artifacts.get("downloads", [])),
                    len(artifacts.get("pdfs", [])),
                )
            )

            return {"status": "ok", "output": "\n".join(output), "error": "", "data": result}
        except Exception as e:
            logger.exception("run_browser_agent_task failed")
            return {"status": "error", "output": "", "error": str(e), "data": {}}


class GetBrowserAgentRunStatusTool(BrowserToolBase):
    """Get browser-agent run status and optional step logs."""

    def __init__(self):
        schema = ToolSchema(
            name="get_browser_agent_run_status",
            description="Get status/details for a browser agent run by run_id.",
            category=ToolCategory.WEB,
            parameters=[
                ToolParameter("run_id", str, "Run ID to inspect", required=True),
                ToolParameter("include_steps", bool, "Include step logs in response", required=False, default=False),
                ToolParameter("steps_limit", int, "Max step log entries to include", required=False, default=200),
            ],
            returns="Current run status with metrics and artifacts.",
            dangerous=False,
        )
        super().__init__(schema)
        self.browser_agent = get_browser_agent_service()

    def execute(self, run_id: str, include_steps: bool = False, steps_limit: int = 200) -> Dict[str, Any]:
        if not isinstance(run_id, str) or not run_id.strip():
            return {"status": "error", "output": "", "error": "run_id is required", "data": {}}
        try:
            if include_steps:
                result = self._run_async_safe(
                    self.browser_agent.get_run_with_steps(run_id.strip(), steps_limit=steps_limit)
                )
            else:
                result = self._run_async_safe(self.browser_agent.get_run(run_id.strip()))
            if not result:
                return {"status": "error", "output": "", "error": "Run not found", "data": {}}
            output = [
                f"Run ID: {result.get('run_id', '')}",
                f"Status: {result.get('status', '')}",
                f"Steps executed: {result.get('steps_executed', 0)}",
            ]
            if result.get("error_message"):
                output.append(f"Error: {result.get('error_message')}")
            return {"status": "ok", "output": "\n".join(output), "error": "", "data": result}
        except Exception as e:
            logger.exception("get_browser_agent_run_status failed")
            return {"status": "error", "output": "", "error": str(e), "data": {}}


class CancelBrowserAgentRunTool(BrowserToolBase):
    """Cancel an in-flight browser-agent run."""

    def __init__(self):
        schema = ToolSchema(
            name="cancel_browser_agent_run",
            description="Cancel an active browser agent run by run_id.",
            category=ToolCategory.WEB,
            parameters=[
                ToolParameter("run_id", str, "Run ID to cancel", required=True),
            ],
            returns="Cancellation status.",
            dangerous=False,
        )
        super().__init__(schema)
        self.browser_agent = get_browser_agent_service()

    def execute(self, run_id: str) -> Dict[str, Any]:
        if not isinstance(run_id, str) or not run_id.strip():
            return {"status": "error", "output": "", "error": "run_id is required", "data": {}}
        try:
            result = self._run_async_safe(self.browser_agent.cancel_run(run_id.strip()))
            if not result.get("ok"):
                return {"status": "error", "output": "", "error": result.get("error", "Cancel failed"), "data": result}
            return {
                "status": "ok",
                "output": f"Run {run_id.strip()} status: {result.get('status', '')}",
                "error": "",
                "data": result,
            }
        except Exception as e:
            logger.exception("cancel_browser_agent_run failed")
            return {"status": "error", "output": "", "error": str(e), "data": {}}


def create_browser_tools() -> list:
    """Create and return all browser automation tools."""
    return [
        BrowseUrlTool(),
        TakeWebScreenshotTool(),
        FillWebFormTool(),
        GenerateWebPdfTool(),
        ScrapeWebDataTool(),
        DownloadFromWebTool(),
        RunBrowserAgentTaskTool(),
        GetBrowserAgentRunStatusTool(),
        CancelBrowserAgentRunTool(),
    ]
