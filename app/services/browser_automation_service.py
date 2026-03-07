"""
Browser Automation Service
===========================
High-level browser automation with integrations.

Provides:
- Simplified one-shot operations (navigate, screenshot, extract)
- Form filling and interaction automation
- PDF generation from URLs
- Integration with Trigger Engine
- Credential management
- Download tracking

This service wraps the lower-level BrowserService with:
- Automatic session management
- Error handling and retries
- Result caching (optional)
- Progress tracking
"""

import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass

from app.services.browser_service import (
    BrowserService, get_browser_service,
    BrowserError, BrowserTimeoutError, BrowserSecurityError
)
from app.services.browser_debug_logger import write_browser_debug_event

logger = logging.getLogger("J.A.R.V.I.S")


def _coerce_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off", ""}:
            return False
    return bool(value)


def _selector_candidates(selector: str) -> List[str]:
    """Generate a few safe fallback selectors for common prompt mistakes."""
    raw = (selector or "").strip()
    if not raw:
        return []

    candidates: List[str] = [raw]
    parts = [part for part in raw.split() if part]

    if len(parts) > 1:
        candidates.append(parts[-1])
        # Handle common mistake: "h1 .class" when the author meant "h1.class".
        if parts[-1].startswith((".", "#", "[")):
            candidates.append(f"{parts[0]}{parts[-1]}")

    deduped: List[str] = []
    seen = set()
    for candidate in candidates:
        if candidate not in seen:
            deduped.append(candidate)
            seen.add(candidate)
    return deduped


def _looks_like_selector(value: str) -> bool:
    raw = (value or "").strip()
    if not raw:
        return False
    return raw.startswith(("#", ".", "[", "/", "(")) or any(token in raw for token in (" ", ">", ":", "="))


def _form_selector_candidates(field_name: str, value: Any) -> List[str]:
    raw = (field_name or "").strip()
    if not raw:
        return []
    if _looks_like_selector(raw):
        return _selector_candidates(raw)

    field_literal = json.dumps(raw)
    value_literal = json.dumps("" if value is None else str(value))
    candidates = [
        f'input[type="radio"][name={field_literal}][value={value_literal}]',
        f'input[type="checkbox"][name={field_literal}][value={value_literal}]',
        f'select[name={field_literal}]',
        f'textarea[name={field_literal}]',
        f'input[name={field_literal}]',
        f'[name={field_literal}]',
        f'input[id={field_literal}]',
        f'textarea[id={field_literal}]',
        f'select[id={field_literal}]',
        f'[id={field_literal}]',
    ]
    seen = set()
    deduped: List[str] = []
    for candidate in candidates:
        if candidate not in seen:
            deduped.append(candidate)
            seen.add(candidate)
    return deduped


async def _set_form_field_value(page: Any, field_name: str, value: Any, timeout_ms: int = 5000) -> Tuple[bool, Optional[str], Optional[str]]:
    value_str = "" if value is None else str(value)
    normalized_value = value_str.strip().lower()
    last_error: Optional[str] = None

    for candidate in _form_selector_candidates(field_name, value):
        locator = page.locator(candidate).first
        try:
            if await page.locator(candidate).count() == 0:
                continue

            tag_name = ((await locator.evaluate("el => el.tagName.toLowerCase()")) or "").lower()
            input_type = ""
            if tag_name == "input":
                input_type = ((await locator.get_attribute("type")) or "text").lower()

            if tag_name == "select":
                try:
                    await locator.select_option(value=value_str, timeout=timeout_ms)
                except Exception:
                    await locator.select_option(label=value_str, timeout=timeout_ms)
                return True, candidate, f"{tag_name}:select_option"

            if tag_name == "input" and input_type in {"checkbox", "radio"}:
                should_check = input_type == "radio" or normalized_value not in {"", "0", "false", "no", "off"}
                if should_check:
                    await locator.check(timeout=timeout_ms)
                else:
                    await locator.uncheck(timeout=timeout_ms)
                return True, candidate, f"{tag_name}:{input_type}"

            if tag_name in {"input", "textarea"}:
                await locator.fill(value_str, timeout=timeout_ms)
                return True, candidate, f"{tag_name}:fill"

            await locator.fill(value_str, timeout=timeout_ms)
            return True, candidate, f"{tag_name or 'element'}:fill"
        except Exception as e:
            last_error = f"{candidate}: {e}"

    return False, None, last_error


async def _extract_element_value(page: Any, selector: str) -> Tuple[Any, Optional[str]]:
    """Extract the most useful value from the first matching element."""
    for candidate in _selector_candidates(selector):
        element = await page.query_selector(candidate)
        if not element:
            continue

        tag_name = (await element.evaluate("(el) => el.tagName.toLowerCase()")) or ""
        text = await element.text_content()
        text = text.strip() if text else None

        if tag_name == "a":
            href = await element.get_attribute("href")
            return {"text": text, "href": href}, candidate
        if tag_name == "img":
            src = await element.get_attribute("src")
            alt = await element.get_attribute("alt")
            return {"src": src, "alt": alt}, candidate
        if tag_name in {"input", "textarea", "select"}:
            value = await element.input_value()
            return value, candidate

        href = await element.get_attribute("href")
        if href:
            return {"text": text, "href": href}, candidate
        return text, candidate

    return None, None


@dataclass
class AutomationResult:
    """Result of an automation operation."""
    success: bool
    data: Dict[str, Any]
    error: Optional[str] = None
    duration_ms: int = 0
    timestamp: str = ""
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()


class BrowserAutomationService:
    """
    High-level browser automation service.
    
    Features:
    - One-shot operations (no manual session management)
    - Automatic session cleanup
    - Retry logic
    - Integration with other services
    """
    
    def __init__(self):
        self.browser_service = get_browser_service()
        self._active_tasks: Dict[str, asyncio.Task] = {}
        logger.info("BrowserAutomationService initialized")
    
    async def browse_url(
        self,
        url: str,
        wait_until: str = "networkidle",
        extract_content: bool = True,
        extract_type: str = "text",
        timeout: int = 30000,
        headless: bool = False
    ) -> AutomationResult:
        """
        Browse to URL and optionally extract content.
        
        Args:
            url: URL to browse
            wait_until: When to consider page loaded
            extract_content: Whether to extract page content
            extract_type: Type of content to extract
            timeout: Timeout in milliseconds
            headless: Run headless
        
        Returns:
            AutomationResult with page info and content
        """
        start_time = time.time()
        headless = _coerce_bool(headless, default=False)
        session = None
        
        try:
            write_browser_debug_event(
                "browse_url_started",
                component="browser_automation_service",
                url=url,
                details={
                    "wait_until": wait_until,
                    "extract_content": extract_content,
                    "extract_type": extract_type,
                    "timeout": timeout,
                    "headless": headless,
                },
            )
            # Create temporary session
            session = await self.browser_service.create_session(
                browser_type="chromium",
                headless=headless,
                metadata={"task": "browse_url", "url": url}
            )
            
            # Navigate
            nav_result = await self.browser_service.navigate(
                session.id,
                url,
                wait_until=wait_until,
                timeout=timeout
            )
            
            result = {
                "url": nav_result["url"],
                "title": nav_result["title"],
                "status": nav_result["status"],
                "session_id": session.id
            }
            
            # Extract content if requested
            if extract_content:
                try:
                    content = await self.browser_service.extract_content(
                        session.id,
                        url,
                        extract_type=extract_type
                    )
                    result["content"] = content
                except Exception as e:
                    logger.warning(f"Content extraction failed: {e}")
                    result["content_error"] = str(e)
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            return AutomationResult(
                success=True,
                data=result,
                duration_ms=duration_ms
            )
            
        except BrowserSecurityError as e:
            duration_ms = int((time.time() - start_time) * 1000)
            write_browser_debug_event(
                "browse_url_failed",
                component="browser_automation_service",
                session_id=session.id if session else None,
                url=url,
                details={"duration_ms": duration_ms, "error": str(e), "kind": "security"},
            )
            return AutomationResult(
                success=False,
                data={},
                error=f"Security error: {e}",
                duration_ms=duration_ms
            )
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            write_browser_debug_event(
                "browse_url_failed",
                component="browser_automation_service",
                session_id=session.id if session else None,
                url=url,
                details={"duration_ms": duration_ms, "error": str(e), "kind": "generic"},
            )
            return AutomationResult(
                success=False,
                data={},
                error=str(e),
                duration_ms=duration_ms
            )
            
        finally:
            if session:
                await self.browser_service.close_session(session.id)
    
    async def take_screenshot(
        self,
        url: str,
        full_page: bool = True,
        selector: Optional[str] = None,
        output_filename: Optional[str] = None,
        headless: bool = False
    ) -> AutomationResult:
        """
        Take screenshot of webpage.
        
        Args:
            url: URL to screenshot
            full_page: Capture full page
            selector: CSS selector for specific element
            output_filename: Custom filename
            headless: Run headless
        
        Returns:
            AutomationResult with screenshot path
        """
        start_time = time.time()
        headless = _coerce_bool(headless, default=False)
        session = None
        
        try:
            write_browser_debug_event(
                "screenshot_started",
                component="browser_automation_service",
                url=url,
                details={
                    "full_page": full_page,
                    "selector": selector,
                    "output_filename": output_filename,
                    "headless": headless,
                },
            )
            # Generate filename if not provided
            if not output_filename:
                from urllib.parse import urlparse
                domain = urlparse(url).netloc.replace(".", "_")
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                output_filename = f"{domain}_{timestamp}.png"
            
            # Ensure .png extension
            if not output_filename.endswith(".png"):
                output_filename += ".png"
            
            output_path = str(Path(__file__).parent.parent.parent / "database" / "downloads" / output_filename)
            
            # Create session
            session = await self.browser_service.create_session(
                browser_type="chromium",
                headless=headless,
                viewport={"width": 1920, "height": 1080},
                metadata={"task": "screenshot", "url": url}
            )
            
            # Take screenshot
            screenshot_path = await self.browser_service.take_screenshot(
                session.id,
                url,
                full_page=full_page,
                selector=selector,
                output_path=output_path
            )
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            return AutomationResult(
                success=True,
                data={
                    "screenshot_path": screenshot_path,
                    "url": url,
                    "full_page": full_page,
                    "selector": selector
                },
                duration_ms=duration_ms
            )
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            write_browser_debug_event(
                "screenshot_failed",
                component="browser_automation_service",
                session_id=session.id if session else None,
                url=url,
                details={"duration_ms": duration_ms, "error": str(e), "selector": selector},
            )
            return AutomationResult(
                success=False,
                data={},
                error=str(e),
                duration_ms=duration_ms
            )
            
        finally:
            if session:
                await self.browser_service.close_session(session.id)
    
    async def fill_form(
        self,
        url: str,
        form_data: Dict[str, str],
        submit_selector: Optional[str] = None,
        wait_for_navigation: bool = True,
        headless: bool = False
    ) -> AutomationResult:
        """
        Fill and submit web form.
        
        Args:
            url: Form page URL
            form_data: Dict of {selector: value} pairs
                Example: {"#username": "john", "#password": "secret"}
            submit_selector: CSS selector for submit button
            wait_for_navigation: Wait for page to navigate after submit
            headless: Run headless
        
        Returns:
            AutomationResult with form submission result
        """
        start_time = time.time()
        headless = _coerce_bool(headless, default=False)
        session = None
        
        try:
            write_browser_debug_event(
                "fill_form_started",
                component="browser_automation_service",
                url=url,
                details={
                    "fields": list(form_data.keys()),
                    "submit_selector": submit_selector,
                    "wait_for_navigation": wait_for_navigation,
                    "headless": headless,
                },
            )
            session = await self.browser_service.create_session(
                browser_type="chromium",
                headless=headless,
                metadata={"task": "fill_form", "url": url}
            )
            
            # Create page and navigate
            page = await session.context.new_page()
            await page.goto(url, wait_until="networkidle", timeout=30000)
            
            filled_fields = []
            errors = []
            
            # Fill form fields
            for field_name, value in form_data.items():
                success, resolved_selector, strategy_or_error = await _set_form_field_value(page, field_name, value)
                if success:
                    filled_fields.append(
                        {
                            "field": field_name,
                            "selector": resolved_selector,
                            "strategy": strategy_or_error,
                        }
                    )
                    logger.debug(f"Filled field {field_name} using {resolved_selector}")
                else:
                    if resolved_selector:
                        errors.append(f"Failed to fill {field_name} via {resolved_selector}: {strategy_or_error}")
                    elif strategy_or_error:
                        errors.append(f"Failed to fill {field_name}: {strategy_or_error}")
                    else:
                        errors.append(f"Failed to fill {field_name}: no matching field found")
            
            # Submit form
            if submit_selector:
                try:
                    await page.click(submit_selector)
                    if wait_for_navigation:
                        await page.wait_for_load_state("networkidle", timeout=30000)
                except Exception as e:
                    errors.append(f"Submit failed: {e}")
            
            # Get result
            result = {
                "url": page.url,
                "title": await page.title(),
                "filled_fields": filled_fields,
                "errors": errors if errors else None
            }
            
            await page.close()
            
            duration_ms = int((time.time() - start_time) * 1000)
            write_browser_debug_event(
                "fill_form_completed",
                component="browser_automation_service",
                session_id=session.id if session else None,
                url=url,
                details={
                    "duration_ms": duration_ms,
                    "filled_count": len(filled_fields),
                    "error_count": len(errors),
                    "submit_selector": submit_selector,
                    "wait_for_navigation": wait_for_navigation,
                },
            )
            
            return AutomationResult(
                success=len(errors) == 0,
                data=result,
                error="; ".join(errors) if errors else None,
                duration_ms=duration_ms
            )
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            write_browser_debug_event(
                "fill_form_failed",
                component="browser_automation_service",
                session_id=session.id if session else None,
                url=url,
                details={"duration_ms": duration_ms, "error": str(e), "fields": list(form_data.keys())},
            )
            return AutomationResult(
                success=False,
                data={},
                error=str(e),
                duration_ms=duration_ms
            )
            
        finally:
            if session:
                await self.browser_service.close_session(session.id)
    
    async def generate_pdf(
        self,
        url: str,
        output_filename: Optional[str] = None,
        wait_until: str = "networkidle",
        headless: bool = False
    ) -> AutomationResult:
        """
        Generate PDF from URL.
        
        Args:
            url: URL to convert
            output_filename: Custom filename (optional)
            wait_until: When to consider page loaded
            headless: Run headless
        
        Returns:
            AutomationResult with PDF path
        """
        start_time = time.time()
        headless = _coerce_bool(headless, default=False)
        session = None
        
        try:
            write_browser_debug_event(
                "pdf_started",
                component="browser_automation_service",
                url=url,
                details={
                    "output_filename": output_filename,
                    "wait_until": wait_until,
                    "headless": headless,
                },
            )
            # Generate filename
            if not output_filename:
                from urllib.parse import urlparse
                domain = urlparse(url).netloc.replace(".", "_")
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                output_filename = f"{domain}_{timestamp}.pdf"
            
            if not output_filename.endswith(".pdf"):
                output_filename += ".pdf"
            
            output_path = str(Path(__file__).parent.parent.parent / "database" / "downloads" / output_filename)
            
            # Create session
            session = await self.browser_service.create_session(
                browser_type="chromium",
                headless=headless,
                metadata={"task": "pdf", "url": url}
            )
            
            # Navigate and generate PDF
            page = await session.context.new_page()
            await page.goto(url, wait_until=wait_until, timeout=30000)
            
            await page.pdf(
                path=output_path,
                format="A4",
                print_background=True,
                margin={"top": "1cm", "right": "1cm", "bottom": "1cm", "left": "1cm"}
            )
            
            await page.close()
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            return AutomationResult(
                success=True,
                data={
                    "pdf_path": output_path,
                    "url": url,
                    "filename": output_filename
                },
                duration_ms=duration_ms
            )
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            write_browser_debug_event(
                "pdf_failed",
                component="browser_automation_service",
                session_id=session.id if session else None,
                url=url,
                details={"duration_ms": duration_ms, "error": str(e)},
            )
            return AutomationResult(
                success=False,
                data={},
                error=str(e),
                duration_ms=duration_ms
            )
            
        finally:
            if session:
                await self.browser_service.close_session(session.id)
    
    async def download_file(
        self,
        url: str,
        filename: Optional[str] = None,
        headless: bool = False
    ) -> AutomationResult:
        """
        Download file from URL.
        
        Args:
            url: URL to download from
            filename: Custom filename (optional)
            headless: Run headless
        
        Returns:
            AutomationResult with download path
        """
        start_time = time.time()
        headless = _coerce_bool(headless, default=False)
        session = None
        
        try:
            write_browser_debug_event(
                "download_started",
                component="browser_automation_service",
                url=url,
                details={"filename": filename, "headless": headless},
            )
            session = await self.browser_service.create_session(
                browser_type="chromium",
                headless=headless,
                metadata={"task": "download", "url": url}
            )
            
            download_path = await self.browser_service.download_file(
                session.id,
                url,
                filename=filename
            )
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            return AutomationResult(
                success=True,
                data={
                    "download_path": download_path,
                    "filename": Path(download_path).name,
                    "url": url
                },
                duration_ms=duration_ms
            )
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            write_browser_debug_event(
                "download_failed",
                component="browser_automation_service",
                session_id=session.id if session else None,
                url=url,
                details={"duration_ms": duration_ms, "error": str(e), "filename": filename},
            )
            return AutomationResult(
                success=False,
                data={},
                error=str(e),
                duration_ms=duration_ms
            )
            
        finally:
            if session:
                await self.browser_service.close_session(session.id)
    
    async def scrape_data(
        self,
        url: str,
        selectors: Dict[str, str],
        headless: bool = False
    ) -> AutomationResult:
        """
        Scrape structured data from webpage.
        
        Args:
            url: URL to scrape
            selectors: Dict of {field_name: css_selector}
                Example: {"title": "h1", "price": ".price", "description": "#description"}
            headless: Run headless
        
        Returns:
            AutomationResult with scraped data
        """
        start_time = time.time()
        headless = _coerce_bool(headless, default=False)
        session = None
        
        try:
            write_browser_debug_event(
                "scrape_started",
                component="browser_automation_service",
                url=url,
                details={"selectors": selectors, "headless": headless},
            )
            session = await self.browser_service.create_session(
                browser_type="chromium",
                headless=headless,
                metadata={"task": "scrape", "url": url}
            )
            
            # Navigate
            page = await session.context.new_page()
            await page.goto(url, wait_until="networkidle", timeout=30000)
            
            # Scrape data
            data = {"url": page.url, "title": await page.title()}
            errors = []
            extracted_count = 0
            
            for field_name, selector in selectors.items():
                try:
                    extracted_value, matched_selector = await _extract_element_value(page, selector)
                    if matched_selector is not None:
                        data[field_name] = extracted_value
                        extracted_count += 1
                        if matched_selector != selector:
                            errors.append(f"Used fallback selector for {field_name}: {matched_selector}")
                    else:
                        data[field_name] = None
                        errors.append(f"Selector not found: {selector}")
                except Exception as e:
                    data[field_name] = None
                    errors.append(f"Failed to extract {field_name}: {e}")
            
            await page.close()
            
            duration_ms = int((time.time() - start_time) * 1000)
            success = extracted_count > 0
            error_text = "; ".join(errors) if errors else None
            write_browser_debug_event(
                "scrape_completed",
                component="browser_automation_service",
                session_id=session.id if session else None,
                url=url,
                details={
                    "duration_ms": duration_ms,
                    "success": success,
                    "extracted_count": extracted_count,
                    "errors": errors,
                    "selectors": selectors,
                },
            )
            
            return AutomationResult(
                success=success,
                data=data,
                error=error_text,
                duration_ms=duration_ms
            )
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            write_browser_debug_event(
                "scrape_failed",
                component="browser_automation_service",
                session_id=session.id if session else None,
                url=url,
                details={"duration_ms": duration_ms, "error": str(e), "selectors": selectors},
            )
            return AutomationResult(
                success=False,
                data={},
                error=str(e),
                duration_ms=duration_ms
            )
            
        finally:
            if session:
                await self.browser_service.close_session(session.id)
    
    def get_active_sessions(self) -> List[Dict[str, Any]]:
        """Get list of active browser sessions."""
        return self.browser_service.list_sessions()
    
    async def cleanup(self):
        """Cleanup all resources."""
        await self.browser_service.close_all_sessions()
        logger.info("BrowserAutomationService cleanup complete")


# Singleton instance
_browser_automation: Optional[BrowserAutomationService] = None


def get_browser_automation() -> BrowserAutomationService:
    """Get the global browser automation service instance."""
    global _browser_automation
    if _browser_automation is None:
        _browser_automation = BrowserAutomationService()
    return _browser_automation
