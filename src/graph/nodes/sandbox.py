"""Sandbox test execution node.

Delegates to the Docker service to run pytest in an isolated container.
"""

from __future__ import annotations

import logging

from src.schemas.state import MigrationGraphState
from src.services.docker_service import run_tests

logger = logging.getLogger(__name__)


def sandbox_node(state: MigrationGraphState) -> dict:
    """Run the test suite inside a sandboxed Docker container.

    Updates
    -------
    latest_test_result, status
    """
    logger.info("═══ SANDBOX NODE ═══  testing workspace: %s", state["workspace_path"])

    result = run_tests(workspace_path=state["workspace_path"])

    logger.info(
        "Test result: %s (exit=%d, failed_tests=%d)",
        "PASSED ✓" if result.passed else "FAILED ✗",
        result.exit_code,
        len(result.failed_tests),
    )

    return {
        "latest_test_result": result.model_dump(),
        "status": "TESTING",
    }
