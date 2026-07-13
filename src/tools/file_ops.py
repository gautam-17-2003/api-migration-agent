"""File-system tools for the LLM Code Mutation Agent.

These are LangChain ``@tool``-decorated functions that the LLM agent uses
to read and write files inside the cloned workspace.  Security guards
prevent path-traversal and writes to test directories.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from langchain_core.tools import tool

logger = logging.getLogger(__name__)

# This will be set at runtime by the mutation node before invoking the agent.
_WORKSPACE_PATH: str = ""

# Directories the agent is NOT allowed to write to.
_READ_ONLY_DIRS = {"tests", "test"}


def set_workspace(path: str) -> None:
    """Configure the workspace root that the tools operate within."""
    global _WORKSPACE_PATH  # noqa: PLW0603
    _WORKSPACE_PATH = os.path.abspath(path)


def _validate_path(filepath: str) -> Path:
    """Resolve *filepath* and ensure it is inside the workspace.

    Raises
    ------
    ValueError
        If the path escapes the workspace (path-traversal attack).
    RuntimeError
        If the workspace has not been configured.
    """
    if not _WORKSPACE_PATH:
        raise RuntimeError("Workspace path not set — call set_workspace() first.")

    # Handle both absolute and relative paths
    if os.path.isabs(filepath):
        resolved = Path(filepath).resolve()
    else:
        resolved = (Path(_WORKSPACE_PATH) / filepath).resolve()

    workspace_resolved = Path(_WORKSPACE_PATH).resolve()

    if not str(resolved).startswith(str(workspace_resolved)):
        raise ValueError(
            f"Path traversal blocked: '{filepath}' resolves outside the workspace."
        )
    return resolved


def _is_read_only(filepath: Path) -> bool:
    """Return True if the file is inside a read-only directory."""
    workspace_resolved = Path(_WORKSPACE_PATH).resolve()
    rel = filepath.relative_to(workspace_resolved)
    parts = rel.parts
    return any(part in _READ_ONLY_DIRS for part in parts)


@tool
def read_file(filepath: str) -> str:
    """Read the full contents of a file in the workspace.

    Args:
        filepath: Path to the file (relative to workspace root, or absolute).

    Returns:
        The file contents as a string.
    """
    resolved = _validate_path(filepath)
    if not resolved.exists():
        return f"ERROR: File not found: {filepath}"
    try:
        content = resolved.read_text(encoding="utf-8")
        logger.info("read_file: %s (%d chars)", filepath, len(content))
        return content
    except Exception as exc:
        return f"ERROR reading {filepath}: {exc}"


@tool
def write_file(filepath: str, content: str) -> str:
    """Write updated content to a file in the workspace.

    This tool REJECTS writes to test directories (tests/, test/).

    Args:
        filepath: Path to the file (relative to workspace root, or absolute).
        content: The full new content to write to the file.

    Returns:
        A confirmation message or an error.
    """
    resolved = _validate_path(filepath)

    if _is_read_only(resolved):
        msg = f"REJECTED: Cannot write to read-only test directory: {filepath}"
        logger.warning(msg)
        return msg

    try:
        # Create parent directories if needed
        resolved.parent.mkdir(parents=True, exist_ok=True)
        resolved.write_text(content, encoding="utf-8")
        logger.info("write_file: %s (%d chars written)", filepath, len(content))
        return f"Successfully wrote {len(content)} characters to {filepath}"
    except Exception as exc:
        return f"ERROR writing {filepath}: {exc}"
