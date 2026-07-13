"""Pytest configuration and shared fixtures."""

import os
import sys
from pathlib import Path

import pytest


# Add src to path so imports work
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


@pytest.fixture
def sample_repo_path():
    """Return the absolute path to the sample_repo fixture."""
    return str(Path(__file__).parent / "fixtures" / "sample_repo")


@pytest.fixture
def sample_state(sample_repo_path):
    """Return a minimal MigrationGraphState dict for testing."""
    return {
        "repo_url": "https://github.com/test/sample-repo.git",
        "target_branch": "main",
        "feature_branch": "migration/pydantic-v1-to-v2-test",
        "migration_rule_id": "pydantic-v1-to-v2",
        "iteration_count": 0,
        "max_iterations": 5,
        "target_files": [],
        "current_file_index": 0,
        "workspace_path": sample_repo_path,
        "violations": [],
        "file_diffs": {},
        "latest_test_result": None,
        "error_trace_history": [],
        "status": "PLANNING",
        "human_feedback": None,
        "baseline_passed": False,
        "abort_reason": "",
        "messages": [],
    }
