"""Planner node — AST analysis, baseline test run, and target isolation.

This is the entry-point node in the migration graph.  It:
1. Clones the repository into an isolated workspace.
2. Creates a migration branch.
3. Runs a **baseline test suite** (before any mutations).
4. Runs AST analysis to find migration targets.
"""

from __future__ import annotations

import logging

from src.config import get_settings
from src.rules.registry import get_rule
from src.schemas.state import MigrationGraphState
from src.services import git_service
from src.services.docker_service import run_tests
from src.tools.ast_analyzer import find_migration_targets

logger = logging.getLogger(__name__)


def planner_node(state: MigrationGraphState) -> dict:
    """Entry-point node: clone, baseline test, AST scan.

    Updates
    -------
    workspace_path, feature_branch, target_files, violations,
    baseline_passed, status, abort_reason
    """
    settings = get_settings()
    repo_url = state["repo_url"]
    rule_id = state["migration_rule_id"]

    logger.info("═══ PLANNER NODE ═══  repo=%s  rule=%s", repo_url, rule_id)

    # ── 1. Load the migration rule ──────────────────────────────────────
    try:
        rule = get_rule(rule_id)
    except KeyError as exc:
        logger.error("Unknown rule: %s", exc)
        return {
            "status": "FAILED",
            "baseline_passed": False,
            "abort_reason": str(exc),
        }

    # ── 2. Clone the repository ─────────────────────────────────────────
    try:
        workspace_path, repo = git_service.clone_repo(repo_url)
    except Exception as exc:
        logger.error("Clone failed: %s", exc)
        return {
            "status": "FAILED",
            "baseline_passed": False,
            "abort_reason": f"Clone failed: {exc}",
        }

    # ── 3. Create the migration branch ──────────────────────────────────
    branch_name = git_service.make_migration_branch_name(rule_id)
    git_service.create_branch(repo, branch_name)

    # ── 4. Baseline test run (Edge Case 7.1 mitigation) ─────────────────
    logger.info("Running baseline tests (pre-mutation) …")
    baseline_result = run_tests(workspace_path)

    if not baseline_result.passed:
        logger.error(
            "Baseline tests FAILED (exit_code=%d) — aborting. "
            "The repository has pre-existing test failures.",
            baseline_result.exit_code,
        )
        git_service.cleanup_workspace(workspace_path)
        return {
            "workspace_path": workspace_path,
            "feature_branch": branch_name,
            "status": "FAILED",
            "baseline_passed": False,
            "abort_reason": (
                "PRE_EXISTING_FAILURE: Baseline tests failed before any mutations. "
                f"Exit code: {baseline_result.exit_code}. "
                f"Stderr: {baseline_result.stderr[:500]}"
            ),
        }

    logger.info("Baseline tests PASSED ✓")

    # ── 5. AST analysis — find migration targets ────────────────────────
    patterns = rule.get_ast_patterns()
    target_files, violations = find_migration_targets(workspace_path, patterns)

    if not target_files:
        logger.info("No migration targets found — nothing to do.")
        git_service.cleanup_workspace(workspace_path)
        return {
            "workspace_path": workspace_path,
            "feature_branch": branch_name,
            "target_files": [],
            "violations": [],
            "status": "COMPLETED",
            "baseline_passed": True,
            "abort_reason": "No migration targets found in the repository.",
        }

    logger.info(
        "Found %d violations across %d files: %s",
        len(violations),
        len(target_files),
        target_files,
    )

    return {
        "workspace_path": workspace_path,
        "feature_branch": branch_name,
        "target_files": target_files,
        "violations": [v.model_dump() for v in violations],
        "baseline_passed": True,
        "status": "MUTATING",
        "abort_reason": "",
    }
