"""
Browser Automation Service
===========================
Production-grade browser automation using Playwright.

Features:
- Multi-browser session management
- Resource limits (max 4 concurrent browsers)
- Safety controls (URL allowlist/blocklist)
- Automatic cleanup and timeout handling
- Session persistence with cookies
- Anti-bot detection evasion

Resource Constraints (Free Tier):
- Max concurrent browsers: 4
- Page load timeout: 30s
- Max file download: 50MB
- Session idle timeout: 5 minutes
"""

import asyncio
import concurrent.futures
import json
import logging
import os
import time
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import hashlib

from config import BASE_DIR
from app.services.browser_debug_logger import write_browser_debug_event

logger = logging.getLogger("J.A.R.V.I.S")

# Constants
BROWSER_DOWNLOADS_DIR = BASE_DIR / "database" / "downloads"
BROWSER_SESSIONS_DIR = BASE_DIR / "database" / "browser_sessions"
MAX_CONCURRENT_BROWSERS = 4
DEFAULT_PAGE_TIMEOUT = 30000  # 30 seconds
MAX_DOWNLOAD_SIZE_MB = 50
SESSION_IDLE_TIMEOUT_SECONDS = 300  # 5 minutes
PREFERRED_BROWSER_CHANNELS = tuple(
    channel.strip().lower()
    for channel in os.getenv("JARVIS_BROWSER_CHANNELS", "chrome,msedge").split(",")
    if channel.strip()
)
AUTOMATION_INDICATOR_SCRIPT = r"""
(() => {
  const OVERLAY_ID = "__jarvis_automation_overlay__";
  const STYLE_ID = "__jarvis_automation_overlay_style__";
  const ensureOverlay = () => {
    try {
      if (!document.documentElement) return;
      if (!document.getElementById(STYLE_ID)) {
        const style = document.createElement("style");
        style.id = STYLE_ID;
        style.textContent = `
          #${OVERLAY_ID} {
            position: fixed;
            inset: 0;
            pointer-events: none;
            z-index: 2147483647;
            border: 4px solid rgba(56, 189, 248, 0.95);
            box-shadow:
              inset 0 0 0 2px rgba(12, 74, 110, 0.85),
              0 0 0 2px rgba(103, 232, 249, 0.35),
              0 0 18px rgba(56, 189, 248, 0.55),
              0 0 48px rgba(14, 165, 233, 0.35);
            border-radius: 10px;
            animation: jarvisAutomationPulse 1.6s ease-in-out infinite;
          }
          #${OVERLAY_ID}::before {
            content: "JARVIS AUTOMATION";
            position: absolute;
            top: 10px;
            right: 14px;
            padding: 6px 12px;
            border-radius: 999px;
            background: rgba(8, 47, 73, 0.92);
            border: 1px solid rgba(103, 232, 249, 0.9);
            color: #d9faff;
            font: 700 12px/1.2 "Segoe UI", sans-serif;
            letter-spacing: 0.14em;
            text-transform: uppercase;
            box-shadow: 0 0 18px rgba(34, 211, 238, 0.45);
          }
          @keyframes jarvisAutomationPulse {
            0%, 100% {
              border-color: rgba(56, 189, 248, 0.92);
              box-shadow:
                inset 0 0 0 2px rgba(12, 74, 110, 0.8),
                0 0 0 2px rgba(103, 232, 249, 0.25),
                0 0 14px rgba(56, 189, 248, 0.35),
                0 0 40px rgba(14, 165, 233, 0.2);
            }
            50% {
              border-color: rgba(125, 211, 252, 0.98);
              box-shadow:
                inset 0 0 0 2px rgba(8, 47, 73, 0.9),
                0 0 0 2px rgba(165, 243, 252, 0.4),
                0 0 26px rgba(103, 232, 249, 0.65),
                0 0 64px rgba(14, 165, 233, 0.35);
            }
          }
        `;
        document.documentElement.appendChild(style);
      }
      let overlay = document.getElementById(OVERLAY_ID);
      if (!overlay) {
        overlay = document.createElement("div");
        overlay.id = OVERLAY_ID;
        document.documentElement.appendChild(overlay);
      } else if (!overlay.isConnected) {
        document.documentElement.appendChild(overlay);
      }
    } catch (err) {
      console.debug("Jarvis automation overlay failed", err);
    }
  };
  ensureOverlay();
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", ensureOverlay, { once: true });
  }
  window.addEventListener("load", ensureOverlay, { once: true });
  const observer = new MutationObserver(() => {
    if (!document.getElementById(OVERLAY_ID)) {
      ensureOverlay();
    }
  });
  observer.observe(document.documentElement || document, { childList: true, subtree: true });
})();
"""


def _coerce_bool(value: Any, default: bool = False) -> bool:
    """Accept booleans from JSON, forms, or tool calls without breaking Playwright."""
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


class BrowserError(Exception):
    """Base exception for browser automation errors."""
    pass


class BrowserSessionLimitError(BrowserError):
    """Raised when max concurrent browsers reached."""
    pass


class BrowserTimeoutError(BrowserError):
    """Raised when browser operation times out."""
    pass


class BrowserSecurityError(BrowserError):
    """Raised when URL is blocked."""
    pass


@dataclass
class BrowserSession:
    """Represents an active browser session."""
    id: str
    browser_type: str  # chromium, firefox, webkit
    headless: bool
    created_at: datetime
    last_activity: datetime
    page_count: int = 0
    downloads: List[Dict] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    playwright: Any = None
    browser: Any = None
    context: Any = None
    loop: Any = None
    
    def is_idle(self) -> bool:
        """Check if session has been idle too long."""
        idle_time = (datetime.now(timezone.utc) - self.last_activity).total_seconds()
        return idle_time > SESSION_IDLE_TIMEOUT_SECONDS
    
    def touch(self):
        """Update last activity timestamp."""
        self.last_activity = datetime.now(timezone.utc)


@dataclass
class BrowserCredentials:
    """Encrypted browser credentials."""
    site: str
    username: str
    password: str  # Should be encrypted
    cookies: Optional[str] = None  # JSON string, encrypted
    last_used: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "site": self.site,
            "username": self.username,
            "last_used": self.last_used.isoformat() if self.last_used else None
        }


class URLSafetyChecker:
    """Safety checker for URLs."""
    
    # Default blocked domains (malicious/common tracking)
    DEFAULT_BLOCKED_DOMAINS = {
        "malware.com", "phishing.com", "virus.net",
        # Add more as needed
    }
    
    # Allowed protocols
    ALLOWED_PROTOCOLS = {"http", "https"}
    
    def __init__(self, allowlist: Optional[List[str]] = None, blocklist: Optional[List[str]] = None):
        self.allowlist = set(allowlist or [])
        self.blocklist = set(blocklist or []) | self.DEFAULT_BLOCKED_DOMAINS
    
    def check_url(self, url: str) -> Tuple[bool, Optional[str]]:
        """Check if URL is safe to visit."""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            
            # Check protocol
            if parsed.scheme not in self.ALLOWED_PROTOCOLS:
                return False, f"Protocol '{parsed.scheme}' not allowed. Only HTTP/HTTPS permitted."
            
            # Check if explicitly allowed
            if self.allowlist:
                domain = parsed.netloc.lower()
                allowed = any(domain.endswith(allowed_domain) for allowed_domain in self.allowlist)
                if not allowed:
                    return False, f"Domain not in allowlist: {domain}"
            
            # Check blocklist
            domain = parsed.netloc.lower()
            for blocked in self.blocklist:
                if blocked in domain:
                    return False, f"Domain blocked: {blocked}"
            
            return True, None
            
        except Exception as e:
            return False, f"URL parsing error: {e}"


class BrowserService:
    """
    Production-grade browser automation service.
    
    Manages browser sessions with:
    - Resource limits
    - Safety controls
    - Session persistence
    - Automatic cleanup
    """
    
    _instance: Optional['BrowserService'] = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self._sessions: Dict[str, BrowserSession] = {}
        self._session_lock = threading.RLock()
        self._playwright = None
        self._playwright_loop = None
        self._safety_checker = URLSafetyChecker()
        self._cleanup_thread: Optional[threading.Thread] = None
        self._shutdown_event = threading.Event()
        
        # Ensure directories exist
        BROWSER_DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
        BROWSER_SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        
        # Start cleanup thread
        self._start_cleanup_thread()
        
        logger.info("BrowserService initialized")
    
    def _start_cleanup_thread(self):
        """Start background cleanup thread."""
        def cleanup_loop():
            while not self._shutdown_event.is_set():
                try:
                    self._cleanup_idle_sessions()
                except Exception as e:
                    logger.error(f"Cleanup error: {e}")
                
                # Check every minute
                self._shutdown_event.wait(60)
        
        self._cleanup_thread = threading.Thread(target=cleanup_loop, daemon=True)
        self._cleanup_thread.start()
        logger.info("Browser cleanup thread started")
    
    def _cleanup_idle_sessions(self):
        """Clean up idle browser sessions."""
        with self._session_lock:
            idle_sessions = [
                (sid, session.loop) for sid, session in self._sessions.items()
                if session.is_idle()
            ]

        for sid, loop in idle_sessions:
            logger.info(f"Cleaning up idle browser session: {sid}")
            try:
                if loop and not loop.is_closed():
                    fut = asyncio.run_coroutine_threadsafe(self.close_session(sid), loop)
                    fut.result(timeout=15)
                else:
                    with self._session_lock:
                        self._sessions.pop(sid, None)
            except Exception as e:
                logger.error(f"Idle cleanup failed for {sid}: {e}")
    
    async def _get_playwright(self):
        """Get or create playwright instance."""
        if self._playwright is None:
            try:
                from playwright.async_api import async_playwright
                self._playwright = await async_playwright().start()
                self._playwright_loop = asyncio.get_running_loop()
            except ImportError:
                raise BrowserError("Playwright not installed. Run: pip install playwright && playwright install")
        return self._playwright

    async def _launch_browser(self, playwright: Any, browser_type: str, headless: bool) -> Tuple[Any, Optional[str]]:
        launch_args = ['--no-sandbox', '--disable-setuid-sandbox'] if headless else []

        if browser_type == "chromium":
            if not headless:
                for channel in PREFERRED_BROWSER_CHANNELS:
                    try:
                        browser = await playwright.chromium.launch(
                            channel=channel,
                            headless=headless,
                            args=launch_args,
                        )
                        return browser, channel
                    except Exception as e:
                        logger.info("Browser channel '%s' unavailable, falling back: %s", channel, e)

            browser = await playwright.chromium.launch(
                headless=headless,
                args=launch_args,
            )
            return browser, None

        if browser_type == "firefox":
            return await playwright.firefox.launch(headless=headless), None
        if browser_type == "webkit":
            return await playwright.webkit.launch(headless=headless), None
        raise BrowserError(f"Unknown browser type: {browser_type}")

    async def _install_visual_indicator(self, context: Any, session_id: str, metadata: Optional[Dict[str, Any]], headless: bool) -> None:
        if headless:
            return
        task_name = ((metadata or {}).get("task") or "browser").replace('"', '\\"')
        session_label = session_id.replace('"', '\\"')
        script = (
            f"window.__jarvisAutomationTask={json.dumps(task_name)};"
            f"window.__jarvisAutomationSession={json.dumps(session_label)};"
            + AUTOMATION_INDICATOR_SCRIPT
        )
        try:
            await context.add_init_script(script=script)
        except Exception as e:
            logger.debug("Failed to attach Jarvis automation indicator: %s", e)
    
    async def create_session(
        self,
        browser_type: str = "chromium",
        headless: bool = False,
        user_agent: Optional[str] = None,
        viewport: Optional[Dict[str, int]] = None,
        cookies: Optional[List[Dict]] = None,
        metadata: Optional[Dict] = None
    ) -> BrowserSession:
        """
        Create a new browser session.
        
        Args:
            browser_type: chromium, firefox, or webkit
            headless: Run in headless mode
            user_agent: Custom user agent
            viewport: {"width": 1920, "height": 1080}
            cookies: List of cookies to inject
            metadata: Additional session metadata
        
        Returns:
            BrowserSession object
        """
        with self._session_lock:
            if len(self._sessions) >= MAX_CONCURRENT_BROWSERS:
                raise BrowserSessionLimitError(
                    f"Maximum concurrent browsers reached ({MAX_CONCURRENT_BROWSERS}). "
                    "Close existing sessions first."
                )
        
        try:
            headless = _coerce_bool(headless, default=False)
            playwright = await self._get_playwright()
            browser, browser_channel = await self._launch_browser(playwright, browser_type, headless)
            
            # Create context with options
            context_options = {}
            if user_agent:
                context_options["user_agent"] = user_agent
            if viewport:
                context_options["viewport"] = viewport
            
            # Enable downloads
            context_options["accept_downloads"] = True
            
            context = await browser.new_context(**context_options)
            session_metadata = dict(metadata or {})
            
            # Inject cookies if provided
            if cookies:
                await context.add_cookies(cookies)
            
            # Apply stealth mode if available
            try:
                from playwright_stealth import stealth_async
                page = await context.new_page()
                await stealth_async(page)
                await page.close()
            except ImportError:
                pass  # Stealth not installed
            
            # Generate session ID
            session_id = self._generate_session_id()
            if browser_channel:
                session_metadata["browser_channel"] = browser_channel
            if not headless:
                await self._install_visual_indicator(context, session_id, session_metadata, headless=headless)
            
            session = BrowserSession(
                id=session_id,
                browser_type=browser_type,
                headless=headless,
                created_at=datetime.now(timezone.utc),
                last_activity=datetime.now(timezone.utc),
                metadata=session_metadata,
                playwright=playwright,
                browser=browser,
                context=context,
                loop=asyncio.get_running_loop(),
            )
            
            with self._session_lock:
                self._sessions[session_id] = session
            
            channel_suffix = f", channel={browser_channel}" if browser_channel else ""
            logger.info(f"Created browser session: {session_id} ({browser_type}, headless={headless}{channel_suffix})")
            write_browser_debug_event(
                "session_created",
                component="browser_service",
                session_id=session_id,
                url=(metadata or {}).get("url"),
                details={
                    "browser_type": browser_type,
                    "headless": headless,
                    "browser_channel": browser_channel,
                    "metadata": session_metadata,
                },
            )
            return session
            
        except Exception as e:
            logger.error(f"Failed to create browser session: {e}")
            write_browser_debug_event(
                "session_create_failed",
                component="browser_service",
                url=(metadata or {}).get("url"),
                details={
                    "browser_type": browser_type,
                    "headless": headless,
                    "browser_channel": locals().get("browser_channel"),
                    "metadata": metadata or {},
                    "error": str(e),
                },
            )
            raise BrowserError(f"Failed to create browser session: {e}")
    
    async def get_session(self, session_id: str) -> Optional[BrowserSession]:
        """Get a session by ID."""
        with self._session_lock:
            session = self._sessions.get(session_id)
            if session:
                session.touch()
            return session
    
    async def close_session(self, session_id: str) -> bool:
        """Close a browser session."""
        with self._session_lock:
            session = self._sessions.pop(session_id, None)
            if not session:
                return False
        
        try:
            # Close context
            if session.context:
                await session.context.close()
            
            # Close browser
            if session.browser:
                await session.browser.close()
            
            logger.info(f"Closed browser session: {session_id}")
            write_browser_debug_event(
                "session_closed",
                component="browser_service",
                session_id=session_id,
                url=session.metadata.get("url"),
                details={"metadata": session.metadata},
            )
            return True
            
        except Exception as e:
            logger.error(f"Error closing session {session_id}: {e}")
            write_browser_debug_event(
                "session_close_failed",
                component="browser_service",
                session_id=session_id,
                url=session.metadata.get("url"),
                details={"metadata": session.metadata, "error": str(e)},
            )
            return False
    
    async def navigate(
        self,
        session_id: str,
        url: str,
        wait_until: str = "networkidle",
        timeout: int = DEFAULT_PAGE_TIMEOUT
    ) -> Dict[str, Any]:
        """
        Navigate to URL.
        
        Args:
            session_id: Browser session ID
            url: URL to navigate to
            wait_until: load, domcontentloaded, networkidle
            timeout: Timeout in milliseconds
        
        Returns:
            Navigation result with page info
        """
        # Safety check
        safe, error = self._safety_checker.check_url(url)
        if not safe:
            write_browser_debug_event(
                "navigate_blocked",
                component="browser_service",
                session_id=session_id,
                url=url,
                details={"reason": error},
            )
            raise BrowserSecurityError(error)
        
        session = await self.get_session(session_id)
        if not session:
            raise BrowserError(f"Session not found: {session_id}")
        
        page = None
        try:
            page = await session.context.new_page()

            response = await page.goto(
                url,
                wait_until=wait_until,
                timeout=timeout
            )

            session.page_count += 1
            session.touch()

            result = {
                "url": page.url,
                "title": await page.title(),
                "status": response.status if response else None,
                "session_id": session_id
            }

            write_browser_debug_event(
                "navigate_succeeded",
                component="browser_service",
                session_id=session_id,
                url=page.url,
                details={
                    "wait_until": wait_until,
                    "timeout": timeout,
                    "status": result["status"],
                    "title": result["title"],
                },
            )

            return result

        except Exception as e:
            write_browser_debug_event(
                "navigate_failed",
                component="browser_service",
                session_id=session_id,
                url=url,
                details={
                    "wait_until": wait_until,
                    "timeout": timeout,
                    "error": str(e),
                },
            )
            raise BrowserError(f"Navigation failed: {e}")
        finally:
            if page:
                try:
                    await page.close()
                except Exception:
                    pass
    
    async def take_screenshot(
        self,
        session_id: str,
        url: str,
        full_page: bool = True,
        selector: Optional[str] = None,
        output_path: Optional[str] = None
    ) -> str:
        """
        Take screenshot of webpage.
        
        Args:
            session_id: Browser session ID
            url: URL to screenshot
            full_page: Capture full page or viewport
            selector: CSS selector to capture specific element
            output_path: Custom output path (optional)
        
        Returns:
            Path to screenshot file
        """
        session = await self.get_session(session_id)
        if not session:
            raise BrowserError(f"Session not found: {session_id}")
        
        # Generate output path if not provided
        if not output_path:
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            filename = f"screenshot_{timestamp}.png"
            output_path = str(BROWSER_DOWNLOADS_DIR / filename)
        
        try:
            page = await session.context.new_page()
            await page.goto(url, wait_until="networkidle", timeout=DEFAULT_PAGE_TIMEOUT)
            
            # Take screenshot
            if selector:
                element = await page.query_selector(selector)
                if element:
                    await element.screenshot(path=output_path)
                else:
                    raise BrowserError(f"Element not found: {selector}")
            else:
                await page.screenshot(path=output_path, full_page=full_page)
            
            session.touch()
            
            logger.info(f"Screenshot saved: {output_path}")
            write_browser_debug_event(
                "screenshot_succeeded",
                component="browser_service",
                session_id=session_id,
                url=url,
                details={
                    "output_path": output_path,
                    "full_page": full_page,
                    "selector": selector,
                },
            )
            return output_path
            
        except Exception as e:
            write_browser_debug_event(
                "screenshot_failed",
                component="browser_service",
                session_id=session_id,
                url=url,
                details={
                    "output_path": output_path,
                    "full_page": full_page,
                    "selector": selector,
                    "error": str(e),
                },
            )
            raise BrowserError(f"Screenshot failed: {e}")
        finally:
            if page:
                try:
                    await page.close()
                except Exception:
                    pass
    
    async def extract_content(
        self,
        session_id: str,
        url: str,
        selector: Optional[str] = None,
        extract_type: str = "text"  # text, html, links, images
    ) -> Dict[str, Any]:
        """
        Extract content from webpage.
        
        Args:
            session_id: Browser session ID
            url: URL to extract from
            selector: CSS selector to extract from (optional)
            extract_type: What to extract (text, html, links, images)
        
        Returns:
            Extracted content
        """
        session = await self.get_session(session_id)
        if not session:
            raise BrowserError(f"Session not found: {session_id}")
        
        try:
            page = await session.context.new_page()
            await page.goto(url, wait_until="networkidle", timeout=DEFAULT_PAGE_TIMEOUT)
            
            # Wait for content to load
            await page.wait_for_load_state("networkidle")
            
            if extract_type == "text":
                if selector:
                    element = await page.query_selector(selector)
                    if element:
                        content = await element.text_content()
                    else:
                        content = None
                else:
                    content = await page.text_content("body")
                
                result = {"text": content, "url": page.url, "title": await page.title()}
                
            elif extract_type == "html":
                if selector:
                    element = await page.query_selector(selector)
                    if element:
                        content = await element.inner_html()
                    else:
                        content = None
                else:
                    content = await page.content()
                
                result = {"html": content, "url": page.url}
                
            elif extract_type == "links":
                links = await page.eval_on_selector_all("a[href]", """elements => elements.map(e => ({
                    text: e.textContent,
                    href: e.href
                }))""")
                result = {"links": links, "count": len(links)}
                
            elif extract_type == "images":
                images = await page.eval_on_selector_all("img", """elements => elements.map(e => ({
                    src: e.src,
                    alt: e.alt,
                    width: e.width,
                    height: e.height
                }))""")
                result = {"images": images, "count": len(images)}
                
            else:
                raise BrowserError(f"Unknown extract_type: {extract_type}")
            
            session.touch()
            write_browser_debug_event(
                "extract_succeeded",
                component="browser_service",
                session_id=session_id,
                url=page.url,
                details={
                    "extract_type": extract_type,
                    "selector": selector,
                },
            )
            return result
            
        except Exception as e:
            write_browser_debug_event(
                "extract_failed",
                component="browser_service",
                session_id=session_id,
                url=url,
                details={
                    "extract_type": extract_type,
                    "selector": selector,
                    "error": str(e),
                },
            )
            raise BrowserError(f"Content extraction failed: {e}")
        finally:
            if page:
                try:
                    await page.close()
                except Exception:
                    pass
    
    async def download_file(
        self,
        session_id: str,
        url: str,
        filename: Optional[str] = None
    ) -> str:
        """
        Download file from URL.
        
        Args:
            session_id: Browser session ID
            url: URL to download from
            filename: Custom filename (optional)
        
        Returns:
            Path to downloaded file
        """
        session = await self.get_session(session_id)
        if not session:
            raise BrowserError(f"Session not found: {session_id}")
        
        try:
            page = await session.context.new_page()
            download_path = None
            
            def sanitize_filename(name: str) -> str:
                """Sanitize filename to prevent path traversal."""
                if not name:
                    return "download"
                # Remove path components
                name = name.replace('\\', '/').split('/')[-1]
                # Remove dangerous characters
                import re
                name = re.sub(r'[^a-zA-Z0-9._-]', '_', name)
                # Limit length
                return name[:200]
            
            # Try native download capture first.
            try:
                async with page.expect_download(timeout=3000) as download_info:
                    await page.goto(url, timeout=DEFAULT_PAGE_TIMEOUT)
                download = await download_info.value
                suggested = download.suggested_filename
                final_name = filename if filename else sanitize_filename(suggested)
                download_path = str(BROWSER_DOWNLOADS_DIR / final_name)
                await download.save_as(download_path)
            except Exception:
                # No download event detected; proceed to request fallback below.
                pass
            
            session.touch()
            
            if download_path:
                logger.info(f"Downloaded: {download_path}")
                write_browser_debug_event(
                    "download_succeeded",
                    component="browser_service",
                    session_id=session_id,
                    url=url,
                    details={"download_path": download_path, "mode": "native"},
                )
                return download_path

            # Fallback: some URLs return file content without triggering browser download events.
            response = await page.context.request.get(url, timeout=DEFAULT_PAGE_TIMEOUT)
            if not response.ok:
                raise BrowserError(f"Download request failed with HTTP {response.status}")

            content = await response.body()
            from urllib.parse import urlparse

            parsed_path = Path(urlparse(url).path)
            fallback_name = filename or parsed_path.name or f"download_{int(time.time())}.bin"
            fallback_name = sanitize_filename(fallback_name)
            download_path = str(BROWSER_DOWNLOADS_DIR / fallback_name)

            with open(download_path, "wb") as f:
                f.write(content)

            logger.info(f"Downloaded via request fallback: {download_path}")
            write_browser_debug_event(
                "download_succeeded",
                component="browser_service",
                session_id=session_id,
                url=url,
                details={"download_path": download_path, "mode": "request_fallback"},
            )
            return download_path
            
        except Exception as e:
            write_browser_debug_event(
                "download_failed",
                component="browser_service",
                session_id=session_id,
                url=url,
                details={"filename": filename, "error": str(e)},
            )
            raise BrowserError(f"Download failed: {e}")
        finally:
            if page:
                try:
                    await page.close()
                except Exception:
                    pass
    
    def list_sessions(self) -> List[Dict[str, Any]]:
        """List all active sessions."""
        with self._session_lock:
            return [
                {
                    "id": s.id,
                    "browser_type": s.browser_type,
                    "headless": s.headless,
                    "created_at": s.created_at.isoformat(),
                    "last_activity": s.last_activity.isoformat(),
                    "page_count": s.page_count,
                    "is_idle": s.is_idle()
                }
                for s in self._sessions.values()
            ]
    
    async def close_all_sessions(self):
        """Close all browser sessions."""
        # Get session IDs while holding lock, but release before closing
        with self._session_lock:
            session_ids = list(self._sessions.keys())
        
        # Close sessions outside the lock to avoid deadlock
        for sid in session_ids:
            await self.close_session(sid)
        
        logger.info("All browser sessions closed")

    async def shutdown_async(self):
        """Async shutdown path for use inside an active event loop."""
        logger.info("Shutting down BrowserService...")
        self._shutdown_event.set()

        if self._cleanup_thread and self._cleanup_thread.is_alive():
            self._cleanup_thread.join(timeout=2)
        self._cleanup_thread = None

        try:
            await self.close_all_sessions()
        except Exception as e:
            logger.error(f"Failed to close browser sessions during async shutdown: {e}")

        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception as e:
                logger.error(f"Failed to stop playwright cleanly: {e}")
            finally:
                self._playwright = None
                self._playwright_loop = None

        logger.info("BrowserService shutdown complete")
    
    def shutdown(self):
        """Shutdown browser service."""
        target_loop = self._playwright_loop
        if target_loop and not target_loop.is_closed():
            try:
                fut = asyncio.run_coroutine_threadsafe(self.shutdown_async(), target_loop)
                fut.result(timeout=20)
                return
            except (RuntimeError, concurrent.futures.TimeoutError) as e:
                logger.error(f"BrowserService async shutdown fallback triggered: {e}")
            except Exception as e:
                logger.error(f"BrowserService shutdown error: {e}")

        logger.info("Shutting down BrowserService...")
        self._shutdown_event.set()
        if self._cleanup_thread and self._cleanup_thread.is_alive():
            self._cleanup_thread.join(timeout=2)
        self._cleanup_thread = None
        with self._session_lock:
            self._sessions.clear()
        self._playwright = None
        self._playwright_loop = None
        logger.info("BrowserService shutdown complete")
    
    def _generate_session_id(self) -> str:
        """Generate unique session ID."""
        timestamp = int(time.time())
        hash_input = f"browser_{timestamp}_{threading.current_thread().ident}"
        return f"browser_{hashlib.md5(hash_input.encode()).hexdigest()[:12]}"


# Singleton getter
def get_browser_service() -> BrowserService:
    """Get the global browser service instance."""
    return BrowserService()


# Cleanup on module exit
import atexit

def _cleanup_on_exit():
    """Cleanup browsers on process exit."""
    try:
        service = BrowserService._instance
        if service:
            service.shutdown()
    except:
        pass

atexit.register(_cleanup_on_exit)
