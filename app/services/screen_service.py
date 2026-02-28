"""
Screen Awareness Service
=======================
Low-level OS screen operations: screenshot capture, active window detection.
Uses PowerShell for Windows-native operations.
"""

import base64
import json
import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import BASE_DIR

logger = logging.getLogger("J.A.R.V.I.S")

SCREENSHOT_DIR = BASE_DIR / "tmp" / "screenshots"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_SCREENSHOT_PATH = SCREENSHOT_DIR / "current_screen.png"


class ScreenService:
    """
    Screen awareness operations for Jarvis.
    Provides screenshot capture and active window detection.
    """

    def __init__(self, screenshot_dir: Path = SCREENSHOT_DIR):
        self.screenshot_dir = screenshot_dir
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"ScreenService initialized (screenshot_dir: {self.screenshot_dir})")

    def take_screenshot(self, output_path: Optional[Path] = None) -> dict:
        """
        Capture a screenshot of the full virtual desktop (all monitors) and save to file.
        
        Args:
            output_path: Optional custom path. Defaults to tmp/screenshots/current_screen.png
            
        Returns:
            dict with status, path, and optional error
        """
        output_path = output_path or DEFAULT_SCREENSHOT_PATH
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        ps_path = str(output_path).replace('/', '\\')

        ps_script = f'''
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$bounds = [System.Windows.Forms.SystemInformation]::VirtualScreen
$bitmap = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.CopyFromScreen($bounds.Left, $bounds.Top, 0, 0, $bounds.Size)
$bitmap.Save("{ps_path}", [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose()
$bitmap.Dispose()
$result = @{{
    width = $bounds.Width
    height = $bounds.Height
    left = $bounds.Left
    top = $bounds.Top
    display_count = [System.Windows.Forms.Screen]::AllScreens.Count
}}
$result | ConvertTo-Json -Compress
'''
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            
            if result.returncode != 0:
                error = result.stderr or "PowerShell execution failed"
                logger.error(f"Screenshot failed: {error}")
                return {"status": "error", "path": "", "error": error}
            
            if not output_path.exists():
                logger.error(f"Screenshot file not created: {output_path}")
                return {"status": "error", "path": "", "error": "Screenshot file was not created"}

            metadata = {}
            raw_stdout = (result.stdout or "").strip()
            if raw_stdout:
                try:
                    json_line = raw_stdout.splitlines()[-1].strip()
                    metadata = json.loads(json_line)
                except Exception:
                    logger.debug("Could not parse screenshot metadata JSON: %s", raw_stdout)

            logger.info(f"Screenshot saved: {output_path}")
            return {
                "status": "ok",
                "path": str(output_path),
                "error": "",
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "width": metadata.get("width"),
                "height": metadata.get("height"),
                "left": metadata.get("left"),
                "top": metadata.get("top"),
                "display_count": metadata.get("display_count"),
            }
            
        except subprocess.TimeoutExpired:
            logger.error("Screenshot capture timed out")
            return {"status": "error", "path": "", "error": "Screenshot capture timed out"}
        except Exception as e:
            logger.exception("Screenshot capture failed")
            return {"status": "error", "path": "", "error": str(e)}

    def get_active_window(self) -> dict:
        """
        Get the currently focused window's process name and window title.
        
        Returns:
            dict with status, process_name, title, and optional error
        """
        ps_script = '''
Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public class Win32 {
    [DllImport("user32.dll")]
    public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")]
    public static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int count);
    [DllImport("user32.dll")]
    public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);
}
"@

$hwnd = [Win32]::GetForegroundWindow()
$title = New-Object System.Text.StringBuilder(256)
[Win32]::GetWindowText($hwnd, $title, 256) | Out-Null
$processId = 0
[Win32]::GetWindowThreadProcessId($hwnd, [ref]$processId) | Out-Null
$processName = ""
try {
    $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
    if ($process) { $processName = $process.ProcessName }
} catch { }

$result = @{
    title = $title.ToString()
    processName = $processName
    processId = $processId
}
$result | ConvertTo-Json -Compress
'''
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            
            if result.returncode != 0:
                error = result.stderr or "Failed to get active window"
                logger.error(f"GetActiveWindow failed: {error}")
                return {"status": "error", "process_name": "", "title": "", "error": error}
            
            import json
            output = result.stdout.strip()
            if not output:
                return {"status": "error", "process_name": "", "title": "", "error": "Empty response"}
            
            try:
                data = json.loads(output)
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse JSON: {output}")
                return {"status": "ok", "process_name": "Unknown", "title": output.strip(), "error": ""}
            
            title = data.get("title", "")
            process_name = data.get("processName", "Unknown")
            
            if title and process_name:
                logger.info(f"Active window: {process_name} | {title}")
            elif title:
                logger.info(f"Active window: {title}")
                
            return {
                "status": "ok",
                "process_name": process_name,
                "title": title,
                "error": "",
            }
            
        except subprocess.TimeoutExpired:
            return {"status": "error", "process_name": "", "title": "", "error": "Timeout getting active window"}
        except Exception as e:
            logger.exception("GetActiveWindow failed")
            return {"status": "error", "process_name": "", "title": "", "error": str(e)}

    def get_screenshot_base64(self, output_path: Optional[Path] = None) -> Optional[str]:
        """
        Capture screenshot and return as base64 string (for vision analysis).
        
        Args:
            output_path: Optional path to save before encoding
            
        Returns:
            Base64-encoded image string or None on failure
        """
        result = self.take_screenshot(output_path)
        if result.get("status") != "ok":
            return None
        
        path = result.get("path") or str(output_path or DEFAULT_SCREENSHOT_PATH)
        try:
            with open(path, "rb") as f:
                return base64.b64encode(f.read()).decode("ascii")
        except Exception as e:
            logger.error(f"Failed to encode screenshot: {e}")
            return None

    def get_default_screenshot_path(self) -> Path:
        """Return the default screenshot path."""
        return DEFAULT_SCREENSHOT_PATH
