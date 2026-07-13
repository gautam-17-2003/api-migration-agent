"""AST-based analysis to find migration targets in a Python codebase.

Uses the built-in ``ast`` module to walk source files and identify
specific node types that match migration rule patterns (e.g. ``.dict()``
calls on Pydantic models, ``@validator`` decorators, ``class Config``).
"""

from __future__ import annotations

import ast
import logging
import os
from pathlib import Path

# pyrefly: ignore [missing-import]
from src.rules.base import ASTPattern
# pyrefly: ignore [missing-import]
from src.schemas.state import ASTViolation

logger = logging.getLogger(__name__)

# Directories that are always excluded from mutation targets.
EXCLUDED_DIRS = {"tests", "test", "__pycache__", ".git", ".venv", "venv", "node_modules"}


def find_migration_targets(
    workspace_path: str,
    patterns: list[ASTPattern],
) -> tuple[list[str], list[ASTViolation]]:
    """Scan the workspace for Python files matching the given AST patterns.

    Parameters
    ----------
    workspace_path : str
        Absolute path to the cloned repository root.
    patterns : list[ASTPattern]
        The patterns to search for (from a MigrationRule).

    Returns
    -------
    tuple[list[str], list[ASTViolation]]
        - A de-duplicated list of file paths that need modification.
        - A list of every individual violation found.
    """
    workspace = Path(workspace_path)
    target_files: set[str] = set()
    violations: list[ASTViolation] = []

    for py_file in _iter_python_files(workspace):
        rel_path = str(py_file.relative_to(workspace))
        try:
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=rel_path)
        except (SyntaxError, UnicodeDecodeError) as exc:
            logger.warning("Skipping %s — parse error: %s", rel_path, exc)
            continue

        source_lines = source.splitlines()
        file_violations = _check_tree(tree, rel_path, source_lines, patterns)

        if file_violations:
            target_files.add(rel_path)
            violations.extend(file_violations)

    sorted_targets = sorted(target_files)
    logger.info(
        "AST scan complete: %d violations in %d files",
        len(violations),
        len(sorted_targets),
    )
    return sorted_targets, violations


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _iter_python_files(root: Path):
    """Yield ``.py`` files under *root*, skipping excluded directories."""
    for dirpath, dirnames, filenames in os.walk(root):
        # Prune excluded directories in-place so os.walk won't descend.
        dirnames[:] = [
            d for d in dirnames
            if d not in EXCLUDED_DIRS
        ]
        for fname in filenames:
            if fname.endswith(".py"):
                yield Path(dirpath) / fname


def _check_tree(
    tree: ast.AST,
    rel_path: str,
    source_lines: list[str],
    patterns: list[ASTPattern],
) -> list[ASTViolation]:
    """Walk an AST and return violations matching any of the patterns."""
    violations: list[ASTViolation] = []

    for node in ast.walk(tree):
        for pattern in patterns:
            violation = _match_node(node, pattern, rel_path, source_lines)
            if violation:
                violations.append(violation)

    return violations


def _match_node(
    node: ast.AST,
    pattern: ASTPattern,
    rel_path: str,
    source_lines: list[str],
) -> ASTViolation | None:
    """Check if a single AST node matches a pattern."""
    criteria = pattern.match_criteria

    # --- Method / attribute calls (e.g. obj.dict(), Model.parse_obj()) ---
    if pattern.node_type == "Call" and isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute):
            attr_name = node.func.attr
            if criteria.get("attr") == attr_name:
                lineno = node.lineno
                snippet = _get_snippet(source_lines, lineno)
                return ASTViolation(
                    file_path=rel_path,
                    line_number=lineno,
                    violation_type=pattern.pattern_id,
                    description=pattern.description,
                    code_snippet=snippet,
                )

    # --- Decorated functions (e.g. @validator, @root_validator) ----------
    if pattern.node_type == "FunctionDef" and isinstance(
        node, (ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        target_decorator = criteria.get("decorator")
        if target_decorator:
            for deco in node.decorator_list:
                deco_name = _extract_decorator_name(deco)
                if deco_name == target_decorator:
                    lineno = deco.lineno
                    snippet = _get_snippet(source_lines, lineno)
                    return ASTViolation(
                        file_path=rel_path,
                        line_number=lineno,
                        violation_type=pattern.pattern_id,
                        description=pattern.description,
                        code_snippet=snippet,
                    )

    # --- Inner class definitions (e.g. class Config inside a Model) ------
    if pattern.node_type == "ClassDef" and isinstance(node, ast.ClassDef):
        if criteria.get("is_inner_class") and criteria.get("name") == node.name:
            lineno = node.lineno
            snippet = _get_snippet(source_lines, lineno)
            return ASTViolation(
                file_path=rel_path,
                line_number=lineno,
                violation_type=pattern.pattern_id,
                description=pattern.description,
                code_snippet=snippet,
            )

    return None


def _extract_decorator_name(deco: ast.expr) -> str | None:
    """Extract the plain name from a decorator node."""
    # @validator
    if isinstance(deco, ast.Name):
        return deco.id
    # @validator('field')
    if isinstance(deco, ast.Call):
        if isinstance(deco.func, ast.Name):
            return deco.func.id
        if isinstance(deco.func, ast.Attribute):
            return deco.func.attr
    # @pydantic.validator
    if isinstance(deco, ast.Attribute):
        return deco.attr
    return None


def _get_snippet(source_lines: list[str], lineno: int, context: int = 1) -> str:
    """Return a few lines of source around *lineno* (1-indexed)."""
    start = max(0, lineno - 1 - context)
    end = min(len(source_lines), lineno + context)
    return "\n".join(source_lines[start:end])
