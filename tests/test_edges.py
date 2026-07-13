"""Tests for the conditional edge routing functions."""

import pytest
from src.graph.edges import route_after_planner, route_after_tests, route_after_approval


class TestRouteAfterPlanner:
    def test_routes_to_mutate_on_success(self, sample_state):
        sample_state["baseline_passed"] = True
        sample_state["target_files"] = ["models.py"]
        assert route_after_planner(sample_state) == "mutate"

    def test_routes_to_abort_on_baseline_failure(self, sample_state):
        sample_state["baseline_passed"] = False
        assert route_after_planner(sample_state) == "abort"

    def test_routes_to_abort_on_no_targets(self, sample_state):
        sample_state["baseline_passed"] = True
        sample_state["target_files"] = []
        assert route_after_planner(sample_state) == "abort"


class TestRouteAfterTests:
    def test_routes_to_approve_on_pass(self, sample_state):
        sample_state["latest_test_result"] = {"passed": True, "exit_code": 0}
        assert route_after_tests(sample_state) == "approve"

    def test_routes_to_retry_on_fail_with_retries(self, sample_state):
        sample_state["latest_test_result"] = {"passed": False, "exit_code": 1}
        sample_state["iteration_count"] = 1
        sample_state["max_iterations"] = 5
        assert route_after_tests(sample_state) == "retry"

    def test_routes_to_abort_on_max_iterations(self, sample_state):
        sample_state["latest_test_result"] = {"passed": False, "exit_code": 1}
        sample_state["iteration_count"] = 5
        sample_state["max_iterations"] = 5
        assert route_after_tests(sample_state) == "abort"


class TestRouteAfterApproval:
    def test_routes_to_create_pr_on_approved(self, sample_state):
        sample_state["human_feedback"] = "approved"
        assert route_after_approval(sample_state) == "create_pr"

    def test_routes_to_abort_on_rejected(self, sample_state):
        sample_state["human_feedback"] = "rejected"
        assert route_after_approval(sample_state) == "abort"
