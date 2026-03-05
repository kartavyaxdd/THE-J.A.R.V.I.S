"""
Browser Automation Tools - PRODUCTION READY
=============================================
Robust browser tools with proper async handling, validation, and error recovery.

Critical fixes:
- Proper event loop handling (no asyncio.run crashes)
- Input validation for all parameters
- Consistent return values with data key
- Resource cleanup guarantees
- Security: URL and filename sanitization
- Timeout protection
"""

import asyncio
import logging
import re
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from app.tools.base import Tool, ToolCategory, ToolParameter, ToolSchema
from app.services.browser_automation_service import get_browser_automation

logger = logging.getLogger("J.A.R.V.I.S")


def validate_url(url: str) -> tuple[bool, str]:
    """Validate URL format and safety."""
    if not url or not isinstance(url, str):
        return False, "URL must be a non-empty string"
    
    url = url.strip()
    
    if not url.startswith(('http://', 'https://')):
        return False, "URL must start with http:// or https://"
    
    # Basic format check
    try:
        parsed = urlparse(url)
        if not parsed.netloc:
            return False, "Invalid URL: no domain specified"
        if parsed.netloc == 'localhost' or parsed.netloc == '127.0.0.1':
            return False, "Access to localhost is restricted for security"
        return True, ""
    except Exception as e:
        return False, f"URL validation error: {str(e)}"


def validate_delay(delay_str: str) -> tuple[bool, str]:
    """Validate delay string."""
    if not delay_str:
        return False, "Delay string is required"
    
    # Parse delay string
    pattern = r'^in\s+(\d+)\s+(second|seconds|minute|minutes|hour|hours)'
    match = re.match(pattern, delay_str.strip(), re.IGNORECASE)
    
    if not match:
        return False, "Invalid delay format. Use: 'in 5 seconds/minutes/hours'"
    
    amount = int(match.group(1))
    unit = match.group(2).lower()
    
    if amount <= 0:
        return False, "Delay amount must be positive"
    
    # Convert to seconds
    multipliers = {
        'second': 1, 'seconds': 1,
        'minute': 60, 'minutes': 60,
        'hour': 3600, 'hours': 3600
    }
    seconds = amount * multipliers.get(unit, 1)
    
    if seconds > 3600:  # Max 1 hour
        return False, "Delay cannot exceed 1 hour"
    
    return True, ""


def sanitize_filename(filename: str) -> str:
    """Sanitize filename to prevent path traversal."""
    if not filename:
        return ""
    
    # Remove path components
    filename = filename.replace('\\', '/').split('/')[-1]
    
    # Remove dangerous characters
    filename = re.sub(r'[^a-zA-Z0-9._-]', '_', filename)
    
    # Limit length
    return filename[:255]


def validate_extract_type(extract_type: str) -> tuple[bool, str]:
    """Validate extract type."""
    valid_types = {'text', 'html', 'links', 'images'}
    if extract_type not in valid_types:
        return False, f"extract_type must be one of: {valid_types}"
    return True, ""


def validate_wait_until(wait_until: str) -> tuple[bool, str]:
    """Validate wait_until parameter."""
    valid = {'load', 'domcontentloaded', 'networkidle'}
    if wait_until not in valid:
        return False, f"wait_until must be one of: {valid}"
    return True, ""


def validate_selectors(selectors: str) -> tuple[bool, str, Dict[str, str]]:
    """Parse and validate selectors string."""
    if not selectors:
        return False, "Selectors cannot be empty", {}
    
    selectors_dict = {}
    pairs = selectors.split(',')
    errors = []
    
    for i, pair in enumerate(pairs):
        pair = pair.strip()
        if not pair:
            errors.append(f"Empty selector pair at position {i+1}")
            continue
        
        if '=' not in pair:
            errors.append(f"Selector at position {i+1} missing '=': {pair}")
            continue
        
        field, selector = pair.split('=', 1)
        field = field.strip()
        selector = selector.strip()
        
        if not field:
            errors.append(f"Empty field name at position {i+1}")
            continue
        
        if not selector:
            errors.append(f"Empty selector for field '{field}'")
            continue
        
        selectors_dict[field] = selector
    
    if errors:
        return False, '; '.join(errors), {}
    
    if not selectors_dict:
        return False, "No valid selectors found", {}
    
    return True, "", selectors_dict


class RobustBrowseUrlTool(Tool):
    """