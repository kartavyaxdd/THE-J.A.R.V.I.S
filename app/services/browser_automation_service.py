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

logger = logging.getLogger("J.A.R.V.I.S")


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
        headless: bool = True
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
        session = None
        
        try:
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
            return AutomationResult(
                success=False,
                data={},
                error=f"Security error: {e}",
                duration_ms=duration_ms
            )
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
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
        headless: bool = True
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
        session = None
        
        try:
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
        headless: bool = True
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
        session = None
        
        try:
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
            for selector, value in form_data.items():
                try:
                    await page.fill(selector, value)
                    filled_fields.append(selector)
                    logger.debug(f"Filled field: {selector}")
                except Exception as e:
                    errors.append(f"Failed to fill {selector}: {e}")
            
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
            
            return AutomationResult(
                success=len(errors) == 0,
                data=result,
                error="; ".join(errors) if errors else None,
                duration_ms=duration_ms
            )
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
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
        headless: bool = True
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
        session = None
        
        try:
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
        headless: bool = True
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
        session = None
        
        try:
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
        headless: bool = True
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
        session = None
        
        try:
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
            
            for field_name, selector in selectors.items():
                try:
                    element = await page.query_selector(selector)
                    if element:
                        text = await element.text_content()
                        data[field_name] = text.strip() if text else None
                    else:
                        data[field_name] = None
                        errors.append(f"Selector not found: {selector}")
                except Exception as e:
                    data[field_name] = None
                    errors.append(f"Failed to extract {field_name}: {e}")
            
            await page.close()
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            return AutomationResult(
                success=len(errors) == 0,
                data=data,
                error="; ".join(errors) if errors else None,
                duration_ms=duration_ms
            )
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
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
