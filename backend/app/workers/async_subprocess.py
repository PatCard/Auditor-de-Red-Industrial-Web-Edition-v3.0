"""Async subprocess runner with streaming output support."""

import asyncio
import logging
from typing import Callable, Optional, List

logger = logging.getLogger(__name__)


async def run_tool(
    args: List[str],
    timeout: float = 60.0,
    log_callback: Optional[Callable[[str], None]] = None,
    cwd: Optional[str] = None,
) -> tuple[int, str, str]:
    """Run an external tool asynchronously and capture output.

    Args:
        args: Command-line arguments as a list.
        timeout: Maximum runtime in seconds.
        log_callback: Optional async callback called with each stdout/stderr line.
        cwd: Optional working directory.

    Returns:
        Tuple of (returncode, stdout, stderr).
    """
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=cwd,
        )

        async def read_stream(stream, callback, buffer_list):
            while True:
                line = await stream.readline()
                if not line:
                    break
                decoded = line.decode("utf-8", errors="replace").rstrip()
                buffer_list.append(decoded)
                if callback:
                    callback(decoded)

        stdout_lines = []
        stderr_lines = []

        stdout_task = asyncio.create_task(
            read_stream(process.stdout, log_callback, stdout_lines)
        )
        stderr_task = asyncio.create_task(
            read_stream(process.stderr, log_callback, stderr_lines)
        )

        try:
            await asyncio.wait_for(
                asyncio.gather(stdout_task, stderr_task),
                timeout=timeout,
            )
            await process.wait()
        except asyncio.TimeoutError:
            logger.warning(f"Tool timed out after {timeout}s: {' '.join(args[:6])}")
            process.kill()
            await process.wait()
            return (-1, "\n".join(stdout_lines), f"Timeout after {timeout}s")

        return (
            process.returncode or 0,
            "\n".join(stdout_lines),
            "\n".join(stderr_lines),
        )

    except FileNotFoundError:
        return (-2, "", f"Tool not found: {args[0]}")
    except Exception as e:
        return (-3, "", str(e))


async def run_tool_simple(args: List[str], timeout: float = 60.0) -> str:
    """Run a tool and return its stdout as a string."""
    _, stdout, _ = await run_tool(args, timeout=timeout)
    return stdout
