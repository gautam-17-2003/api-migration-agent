"""Error summarizer node — extracts and condenses failure information.

Parses pytest output to isolate specific failure details, preventing
context window overflow on subsequent LLM iterations.
"""

from __future__ import annotations

import logging
import re

from src.schemas.state import MigrationGraphState

logger = logging.getLogger(__name__)

MAX_TRACE_LENGTH = 2000  # chars per summarised trace


def error_summarizer_node(state: MigrationGraphState) -> dict:
    """Extract and summarise the error from the latest test result.

    Updates
    -------
    error_trace_history (appends), iteration_count, status
    """
    iteration = state["iteration_count"] + 1
    logger.info("═══ ERROR SUMMARIZER ═══  iteration %d", iteration)

    test_result = state.get("latest_test_result")
    if not test_result:
        return {
            "iteration_count": iteration,
            "error_trace_history": ["No test result available."],
            "status": "MUTATING",
        }

    stderr = test_result.get("stderr", "")
    stdout = test_result.get("stdout", "")
    failed_tests = test_result.get("failed_tests", [])

    # Build a condensed error summary
    summary_parts: list[str] = []
    summary_parts.append(f"### Iteration {iteration} — Test Failure Summary")
    summary_parts.append(f"Exit code: {test_result.get('exit_code', 'unknown')}")

    if failed_tests:
        summary_parts.append(f"Failed tests ({len(failed_tests)}):")
        for t in failed_tests[:10]:  # Cap at 10
            summary_parts.append(f"  - {t}")

    # Extract the most relevant traceback sections
    tracebacks = _extract_tracebacks(stderr + "\n" + stdout)
    if tracebacks:
        summary_parts.append("\nKey errors:")
        for tb in tracebacks[:3]:  # Max 3 tracebacks
            summary_parts.append(tb)
    elif stderr.strip():
        # Fallback: use raw stderr (truncated)
        summary_parts.append(f"\nRaw stderr:\n{stderr[-1000:]}")

    summary = "\n".join(summary_parts)

    # Truncate if still too long
    if len(summary) > MAX_TRACE_LENGTH:
        summary = summary[:MAX_TRACE_LENGTH] + "\n... [truncated]"

    logger.info("Error summary (%d chars): %s", len(summary), summary[:200])

    return {
        "iteration_count": iteration,
        "error_trace_history": [summary],  # Appended via accumulator
        "status": "MUTATING",
    }


def _extract_tracebacks(output: str) -> list[str]:
    """Pull out Python traceback blocks from combined test output."""
    tracebacks: list[str] = []

    # Match standard Python traceback blocks
    tb_pattern = re.compile(
        r'((?:^Traceback \(most recent call last\):$.*?'
        r'^\w+(?:Error|Exception|Warning).*?$))',
        re.MULTILINE | re.DOTALL,
    )

    for match in tb_pattern.finditer(output):
        tb = match.group(1).strip()
        # Extract just the last frame + error line for brevity
        lines = tb.splitlines()
        if len(lines) > 6:
            # Keep first 2 lines + last 4 lines
            tb = "\n".join(lines[:2] + ["  ..."] + lines[-4:])
        tracebacks.append(tb)

    # Also catch pytest short-form failures
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith("E ") and len(stripped) > 2:
            tracebacks.append(stripped)

    return tracebacks
