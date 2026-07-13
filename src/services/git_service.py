"""Git operations service using GitPython.

Handles cloning, branching, committing, pushing, and rollback.
"""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from git import Repo

from src.config import get_settings

logger = logging.getLogger(__name__)


def clone_repo(repo_url: str, workspace_base: str | None = None) -> tuple[str, Repo]:
    """Clone *repo_url* into an isolated workspace directory.

    Parameters
    ----------
    repo_url : str
        The HTTPS clone URL (e.g. ``https://github.com/owner/repo.git``).
    workspace_base : str | None
        Parent directory for workspaces.  Defaults to ``settings.workspace_base_dir``.

    Returns
    -------
    tuple[str, Repo]
        The absolute path to the workspace and the ``Repo`` object.
    """
    settings = get_settings()
    base = workspace_base or settings.workspace_base_dir
    os.makedirs(base, exist_ok=True)

    # Create a unique directory name
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    repo_name = repo_url.rstrip("/").split("/")[-1].replace(".git", "")
    workspace_dir = os.path.join(base, f"{repo_name}_{timestamp}")

    logger.info("Cloning %s → %s", repo_url, workspace_dir)

    # Inject token for private repos
    auth_url = _inject_token(repo_url, settings.github_token)
    repo = Repo.clone_from(auth_url, workspace_dir)

    logger.info("Clone complete — HEAD at %s", repo.head.commit.hexsha[:8])
    return os.path.abspath(workspace_dir), repo


def create_branch(repo: Repo, branch_name: str) -> None:
    """Create and check out a new branch from the current HEAD."""
    logger.info("Creating branch: %s", branch_name)
    repo.git.checkout("-b", branch_name)


def make_migration_branch_name(rule_id: str) -> str:
    """Generate a deterministic branch name for a migration run."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"migration/{rule_id}-{timestamp}"


def stage_and_commit(repo: Repo, message: str) -> str:
    """Stage all changes and create a commit.

    Returns the new commit SHA.
    """
    repo.git.add(A=True)
    repo.index.commit(message)
    sha = repo.head.commit.hexsha
    logger.info("Committed: %s — %s", sha[:8], message)
    return sha


def push(repo: Repo, branch_name: str) -> None:
    """Push *branch_name* to the ``origin`` remote."""
    logger.info("Pushing branch %s to origin", branch_name)
    origin = repo.remote("origin")

    # Ensure the remote URL includes the auth token
    settings = get_settings()
    current_url = origin.url
    if "@" not in current_url:
        auth_url = _inject_token(current_url, settings.github_token)
        repo.git.remote("set-url", "origin", auth_url)

    origin.push(branch_name)
    logger.info("Push complete")


def hard_reset(repo: Repo) -> None:
    """Reset the workspace to a clean state (NFR: Deterministic Rollback)."""
    logger.warning("Performing hard reset to HEAD")
    repo.git.reset("--hard", "HEAD")
    repo.git.clean("-fd")


def cleanup_workspace(workspace_path: str) -> None:
    """Remove the workspace directory entirely."""
    if os.path.exists(workspace_path):
        shutil.rmtree(workspace_path, ignore_errors=True)
        logger.info("Cleaned up workspace: %s", workspace_path)


def get_unified_diff(repo: Repo, target_branch: str) -> str:
    """Return a unified diff of all changes vs *target_branch*."""
    try:
        return repo.git.diff(target_branch, "--unified=3")
    except Exception:
        # Fallback: diff against initial commit
        return repo.git.diff("HEAD~1", "--unified=3")


# ---------------------------------------------------------------------------
# Internal
# ---------------------------------------------------------------------------


def _inject_token(url: str, token: str) -> str:
    """Inject a GitHub PAT into an HTTPS URL for authentication."""
    if token and url.startswith("https://") and "@" not in url:
        return url.replace("https://", f"https://x-access-token:{token}@")
    return url
