"""Human-in-the-Loop approval gate node.

Uses LangGraph's ``interrupt()`` to pause the graph execution and
sends an email notification to the reviewer via Gmail.
"""

from __future__ import annotations

import logging

from langgraph.types import interrupt

from src.schemas.state import MigrationGraphState
from src.services import notification_service

logger = logging.getLogger(__name__)


def approval_node(state: MigrationGraphState) -> dict:
    """Pause execution and wait for human approval.

    1. Sends an email with the diff + test results.
    2. Calls ``interrupt()`` to freeze the graph state.
    3. Resumes when the human sends a decision via the API.

    Updates
    -------
    human_feedback, status
    """
    logger.info("═══ APPROVAL GATE ═══  Awaiting human review …")

    # Build summaries for the reviewer
    test_result = state.get("latest_test_result", {})
    test_summary = (
        f"Status: {'PASSED ✓' if test_result.get('passed') else 'FAILED ✗'}\n"
        f"Exit code: {test_result.get('exit_code', 'N/A')}\n"
        f"Failed tests: {len(test_result.get('failed_tests', []))}\n"
    )

    diff_summary = _build_diff_summary(state)
    iterations_used = state.get("iteration_count", 0)

    # Send email notification
    notification_service.send_review_request(
        thread_id="pending",  # Will be filled by the FastAPI layer
        repo_url=state["repo_url"],
        rule_id=state["migration_rule_id"],
        diff_summary=diff_summary,
        test_summary=test_summary,
        iterations=iterations_used,
    )

    # ── Freeze the graph ────────────────────────────────────────────────
    review_payload = {
        "repo_url": state["repo_url"],
        "rule_id": state["migration_rule_id"],
        "iterations": iterations_used,
        "test_summary": test_summary,
        "diff_summary": diff_summary[:2000],
    }

    decision = interrupt(review_payload)

    logger.info("Human decision received: %s", decision)

    return {
        "human_feedback": decision,
        "status": "AWAITING_APPROVAL",
    }


def _build_diff_summary(state: MigrationGraphState) -> str:
    """Build a textual summary of all file diffs."""
    file_diffs = state.get("file_diffs", {})
    if not file_diffs:
        return "No file diffs recorded (changes were made via tool calls)."

    parts = []
    for path, diff_data in file_diffs.items():
        patch = diff_data.get("diff_patch", "")
        parts.append(f"--- {path} ---\n{patch}")
    return "\n\n".join(parts) if parts else "Changes applied — see Git diff for details."
