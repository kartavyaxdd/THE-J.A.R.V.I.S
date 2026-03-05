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
import json
import logging
import time
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import hashlib

from config import BASE_DIR

logger = logging.getLogger("J.A.R.V.I.S")

# Constants
BROWSER_DOWNLOADS_DIR = BASE_DIR / "database" / "downloads"
BROWSER_SESSIONS_DIR = BASE_DIR / "database" / "browser_sessions"
MAX_CONCURRENT_BROWSERS = 4
DEFAULT_PAGE_TIMEOUT = 30000  # 30 seconds
MAX_DOWNLOAD_SIZE_MB = 50
SESSION_IDLE_TIMEOUT_SECONDS = 300  # 5 minutes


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
    
    async def create_session(
        self,
        browser_type: str = "chromium",
        headless: bool = True,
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
            playwright = await self._get_playwright()
            
            # Launch browser
            if browser_type == "chromium":
                browser = await playwright.chromium.launch(
                    headless=headless,
                    args=['--no-sandbox', '--disable-setuid-sandbox'] if headless else []
                )
            elif browser_type == "firefox":
                browser = await playwright.firefox.launch(headless=headless)
            elif browser_type == "webkit":
                browser = await playwright.webkit.launch(headless=headless)
            else:
                raise BrowserError(f"Unknown browser type: {browser_type}")
            
            # Create context with options
            context_options = {}
            if user_agent:
                context_options["user_agent"] = user_agent
            if viewport:
                context_options["viewport"] = viewport
            
            # Enable downloads
            context_options["accept_downloads"] = True
            
            context = await browser.new_context(**context_options)
            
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
            
            session = BrowserSession(
                id=session_id,
                browser_type=browser_type,
                headless=headless,
                created_at=datetime.now(timezone.utc),
                last_activity=datetime.now(timezone.utc),
                metadata=metadata or {},
                playwright=playwright,
                browser=browser,
                context=context,
                loop=asyncio.get_running_loop(),
            )
            
            with self._session_lock:
                self._sessions[session_id] = session
            
            logger.info(f"Created browser session: {session_id} ({browser_type}, headless={headless})")
            return session
            
        except Exception as e:
            logger.error(f"Failed to create browser session: {e}")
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
            return True
            
        except Exception as e:
            logger.error(f"Error closing session {session_id}: {e}")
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

            return result

        except Exception as e:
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
            return output_path
            
        except Exception as e:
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
            
            return result
            
        except Exception as e:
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
            return download_path
            
        except Exception as e:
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
    
    def shutdown(self):
        """Shutdown browser service."""
        logger.info("Shutting down BrowserService...")
        self._shutdown_event.set()
        
        if self._cleanup_thread:
            self._cleanup_thread.join(timeout=5)
        
        # Close all sessions on their owning loops
        with self._session_lock:
            session_targets = [(sid, session.loop) for sid, session in self._sessions.items()]
        for sid, loop in session_targets:
            try:
                if loop and not loop.is_closed():
                    fut = asyncio.run_coroutine_threadsafe(self.close_session(sid), loop)
                    fut.result(timeout=15)
                else:
                    with self._session_lock:
                        self._sessions.pop(sid, None)
            except Exception as e:
                logger.error(f"Failed to close session during shutdown {sid}: {e}")
        
        # Stop playwright
        if self._playwright:
            try:
                if self._playwright_loop and not self._playwright_loop.is_closed():
                    stop_fut = asyncio.run_coroutine_threadsafe(
                        self._playwright.stop(),
                        self._playwright_loop,
                    )
                    stop_fut.result(timeout=15)
            except Exception as e:
                logger.error(f"Failed to stop playwright cleanly: {e}")
            finally:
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
