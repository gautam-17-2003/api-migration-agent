"""Conditional edge routing functions for the migration graph.

Each function inspects the current graph state and returns a string
key that maps to the next node via ``add_conditional_edges``.
"""

from __future__ import annotations

import logging

from src.schemas.state import MigrationGraphState

logger = logging.getLogger(__name__)


def route_after_planner(state: MigrationGraphState) -> str:
    """Route after the planner node.

    Returns
    -------
    ``"mutate"``
        If baseline passed and targets were found.
    ``"abort"``
        If baseline failed or no targets found.
    """
    if not state.get("baseline_passed", False):
        logger.info("Routing → abort (baseline failed)")
        return "abort"

    if not state.get("target_files"):
        logger.info("Routing → abort (no targets found)")
        return "abort"

    logger.info("Routing → mutate (%d targets)", len(state["target_files"]))
    return "mutate"


def route_after_tests(state: MigrationGraphState) -> str:
    """Route after the sandbox test execution node.

    Returns
    -------
    ``"approve"``
        Tests passed — proceed to human review.
    ``"retry"``
        Tests failed but retries remain — go to error summarizer.
    ``"abort"``
        Tests failed and max iterations reached.
    """
    test_result = state.get("latest_test_result")
    if test_result and test_result.get("passed", False):
        logger.info("Routing → approve (tests passed)")
        return "approve"

    iteration = state.get("iteration_count", 0)
    max_iter = state.get("max_iterations", 5)

    if iteration >= max_iter:
        logger.warning(
            "Routing → abort (max iterations %d reached)", max_iter
        )
        return "abort"

    logger.info(
        "Routing → retry (iteration %d/%d)", iteration + 1, max_iter
    )
    return "retry"


def route_after_approval(state: MigrationGraphState) -> str:
    """Route after the human approval gate.

    Returns
    -------
    ``"create_pr"``
        Human approved the changes.
    ``"abort"``
        Human rejected.
    """
    feedback = state.get("human_feedback", "")

    if feedback == "approved":
        logger.info("Routing → create_pr (human approved)")
        return "create_pr"

    logger.info("Routing → abort (human rejected: %s)", feedback)
    return "abort"
