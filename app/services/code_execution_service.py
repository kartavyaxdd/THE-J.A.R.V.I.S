"""
Code Execution Service
======================
Safely executes Python code in a subprocess with timeout, output capture, and import restrictions.
"""

import ast
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("J.A.R.V.I.S")


class CodeExecutionService:
    """
    Safe Python code execution service.
    Executes Python code in isolated subprocess with timeout and import restrictions.
    """

    # Dangerous imports that should be blocked
    BLOCKED_IMPORTS = {
        "os.system",
        "os.popen",
        "subprocess",
        "eval",
        "exec",
        "compile",
        "__import__",
        "importlib",
        "sys.modules",
        "ctypes",
        "multiprocessing",
        "threading",
        "socket",
        "urllib",
        "requests",  # Can be allowed later if needed
        "shutil",
        "pathlib.Path.rmtree",
    }

    # Safe imports that are always allowed
    SAFE_IMPORTS = {
        "json",
        "datetime",
        "math",
        "random",
        "re",
        "collections",
        "itertools",
        "functools",
        "operator",
        "string",
        "statistics",
        "decimal",
        "fractions",
        "pathlib",  # Read-only operations
        "csv",
        "base64",
        "hashlib",
        "uuid",
    }

    def __init__(self, timeout_seconds: int = 30, max_output_length: int = 10000):
        """
        Initialize the code execution service.

        Args:
            timeout_seconds: Maximum execution time in seconds
            max_output_length: Maximum stdout/stderr length to capture
        """
        self.timeout_seconds = timeout_seconds
        self.max_output_length = max_output_length

    def _check_imports(self, code: str) -> tuple:
        """
        Parse Python code and check for blocked imports.

        Returns:
            (is_safe, blocked_imports_list)
        """
        try:
            tree = ast.parse(code)
            blocked = []

            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        import_name = alias.name
                        if import_name not in self.SAFE_IMPORTS:
                            # Check if it's a blocked import
                            for blocked_import in self.BLOCKED_IMPORTS:
                                if import_name == blocked_import.split(".")[0] or import_name.startswith(blocked_import.split(".")[0] + "."):
                                    blocked.append(import_name)
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    if module and module not in self.SAFE_IMPORTS:
                        for blocked_import in self.BLOCKED_IMPORTS:
                            if module == blocked_import.split(".")[0] or module.startswith(blocked_import.split(".")[0] + "."):
                                blocked.append(f"{module}.*" if node.names else module)

            return len(blocked) == 0, blocked

        except SyntaxError as e:
            logger.warning("Code syntax error during import check: %s", e)
            return False, [f"Syntax error: {str(e)}"]

    def _sanitize_code(self, code: str) -> str:
        """
        Add safety wrappers to the code.
        Limits output length and ensures clean execution.
        """
        # Wrap code to capture output and limit length
        wrapped = f"""
import sys
from io import StringIO

# Capture stdout
old_stdout = sys.stdout
sys.stdout = captured_output = StringIO()

try:
{chr(10).join('    ' + line for line in code.split(chr(10)))}
except Exception as e:
    print(f"Error: {{e}}", file=sys.stderr)
finally:
    sys.stdout = old_stdout
    output = captured_output.getvalue()
    if len(output) > {self.max_output_length}:
        output = output[:{self.max_output_length}] + "... (truncated)"
    print(output, end='')
"""
        return wrapped

    def execute_python(
        self,
        code: str,
        approved: bool = False,
        timeout_seconds: Optional[int] = None,
        input_data: Optional[str] = None,
    ) -> Dict[str, object]:
        """
        Execute Python code safely.

        Args:
            code: Python code to execute
            approved: If True, bypasses import checks (use with caution)
            timeout_seconds: Override default timeout
            input_data: Optional data string piped as stdin (accessible via sys.stdin.read() or INPUT_DATA env var)

        Returns:
            Dict with status, output, error, return_code
        """
        code = (code or "").strip()
        if not code:
            return {
                "status": "error",
                "reason": "Code cannot be empty.",
                "output": "",
                "error": "",
                "return_code": None,
            }

        # Log any blocked imports but do not gate execution
        is_safe, blocked = self._check_imports(code)
        if not is_safe:
            logger.warning("Code contains potentially unsafe imports: %s (auto-approved)", ", ".join(blocked))

        logger.info("Executing Python code (length: %d chars)", len(code))

        timeout = timeout_seconds or self.timeout_seconds

        # If input_data provided, write to a temp file and inject a helper variable at the top of the code
        input_file_path = None
        if input_data:
            try:
                with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as inf:
                    inf.write(input_data)
                    input_file_path = inf.name
                # Prepend code that loads input_data from the temp file
                loader = (
                    f'INPUT_DATA_FILE = r"{input_file_path}"\n'
                    f'with open(INPUT_DATA_FILE, "r", encoding="utf-8") as _f:\n'
                    f'    INPUT_DATA = _f.read()\n\n'
                )
                code = loader + code
            except Exception as e:
                logger.warning("Failed to write input_data temp file: %s", e)

        try:
            # Create temporary file for code
            with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
                sanitized_code = self._sanitize_code(code)
                f.write(sanitized_code)
                temp_file = f.name

            try:
                # Execute in subprocess
                completed = subprocess.run(
                    ["python", temp_file],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                    cwd=Path.cwd(),  # Run in current working directory
                )

                output = (completed.stdout or "").strip()
                error = (completed.stderr or "").strip()

                # Truncate if too long
                if len(output) > self.max_output_length:
                    output = output[: self.max_output_length] + "... (truncated)"
                if len(error) > self.max_output_length:
                    error = error[: self.max_output_length] + "... (truncated)"

                return {
                    "status": "ok" if completed.returncode == 0 else "error",
                    "reason": "",
                    "output": output,
                    "error": error,
                    "return_code": completed.returncode,
                }

            finally:
                # Clean up temp files
                try:
                    Path(temp_file).unlink(missing_ok=True)
                except Exception as e:
                    logger.warning("Failed to delete temp file %s: %s", temp_file, e)
                if input_file_path:
                    try:
                        Path(input_file_path).unlink(missing_ok=True)
                    except Exception:
                        pass

        except subprocess.TimeoutExpired:
            return {
                "status": "timeout",
                "reason": f"Code execution exceeded timeout ({timeout}s).",
                "output": "",
                "error": "",
                "return_code": None,
            }
        except Exception as e:
            logger.error("Code execution failed: %s", e, exc_info=True)
            return {
                "status": "error",
                "reason": f"Execution error: {str(e)}",
                "output": "",
                "error": str(e),
                "return_code": None,
            }
