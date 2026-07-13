"""LangGraph state schema and supporting data models.

The MigrationGraphState is the single source of truth that flows through
every node in the LangGraph cyclic workflow.
"""

from __future__ import annotations

import operator
from typing import Annotated, Optional

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field
from typing_extensions import TypedDict


# ---------------------------------------------------------------------------
# Supporting Pydantic models (used inside the graph state for validation)
# ---------------------------------------------------------------------------


class FileDiff(BaseModel):
    """Represents a single file modification made by the mutation agent."""

    file_path: str
    original_content: str
    modified_content: str
    diff_patch: str = ""


class TestExecutionResult(BaseModel):
    """Captures the outcome of a sandbox test run."""

    passed: bool
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    failed_tests: list[str] = Field(default_factory=list)


class ASTViolation(BaseModel):
    """A single AST-level migration violation found by the planner."""

    file_path: str
    line_number: int
    violation_type: str  # e.g. "dict_call", "validator_decorator"
    description: str
    code_snippet: str = ""


# ---------------------------------------------------------------------------
# LangGraph State  (TypedDict — LangGraph's preferred state format)
# ---------------------------------------------------------------------------


class MigrationGraphState(TypedDict):
    """Unified state that flows through every node in the migration graph.

    Conventions
    -----------
    * Fields using ``Annotated[list, operator.add]`` are *accumulators* —
      each node **appends** to them rather than replacing.
    * ``messages`` uses LangGraph's ``add_messages`` reducer so the LLM
      agent can maintain its conversation history.
    """

    # ── Repository Metadata ──────────────────────────────────────────────
    repo_url: str
    target_branch: str
    feature_branch: str
    migration_rule_id: str  # e.g. "pydantic-v1-to-v2"

    # ── Execution Tracking ───────────────────────────────────────────────
    iteration_count: int
    max_iterations: int
    target_files: list[str]
    current_file_index: int
    workspace_path: str  # absolute path to the local clone

    # ── AST Analysis Results ─────────────────────────────────────────────
    violations: list[dict]  # serialised ASTViolation dicts

    # ── Artifacts & State ────────────────────────────────────────────────
    file_diffs: dict[str, dict]  # filepath -> serialised FileDiff dict
    latest_test_result: Optional[dict]  # serialised TestExecutionResult
    error_trace_history: Annotated[list[str], operator.add]  # accumulator

    # ── Workflow Control ─────────────────────────────────────────────────
    status: str  # PLANNING | MUTATING | TESTING | AWAITING_APPROVAL | COMPLETED | FAILED
    human_feedback: Optional[str]
    baseline_passed: bool
    abort_reason: str

    # ── LLM Conversation ─────────────────────────────────────────────────
    messages: Annotated[list[AnyMessage], add_messages]
