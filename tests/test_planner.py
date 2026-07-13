"""Tests for the AST analyzer and migration rules."""

import pytest
# pyrefly: ignore [missing-import]
from src.rules.pydantic_v1_to_v2 import PydanticV1ToV2Rule
# pyrefly: ignore [missing-import]
from src.rules.registry import get_rule, list_rules
# pyrefly: ignore [missing-import]
from src.tools.ast_analyzer import find_migration_targets


class TestRegistry:
    def test_list_rules(self):
        rules = list_rules()
        assert "pydantic-v1-to-v2" in rules

    def test_get_rule(self):
        rule = get_rule("pydantic-v1-to-v2")
        assert rule.rule_id == "pydantic-v1-to-v2"
        assert rule.framework == "pydantic"

    def test_get_unknown_rule(self):
        with pytest.raises(KeyError):
            get_rule("nonexistent-rule")


class TestPydanticRule:
    def test_has_patterns(self):
        rule = PydanticV1ToV2Rule()
        patterns = rule.get_ast_patterns()
        assert len(patterns) > 0
        pattern_ids = [p.pattern_id for p in patterns]
        assert "dict_call" in pattern_ids
        assert "validator_decorator" in pattern_ids

    def test_has_guidelines(self):
        rule = PydanticV1ToV2Rule()
        guidelines = rule.get_migration_guidelines()
        assert "model_dump" in guidelines
        assert "field_validator" in guidelines

    def test_has_system_prompt(self):
        rule = PydanticV1ToV2Rule()
        prompt = rule.get_system_prompt()
        assert "read_file" in prompt
        assert "write_file" in prompt


class TestASTAnalyzer:
    def test_find_targets_in_sample_repo(self, sample_repo_path):
        rule = PydanticV1ToV2Rule()
        patterns = rule.get_ast_patterns()
        targets, violations = find_migration_targets(sample_repo_path, patterns)

        # Should find models.py as a target
        assert len(targets) > 0
        assert any("models.py" in t for t in targets)

        # Should find multiple violations
        assert len(violations) > 0

        # Check specific violations were detected
        violation_types = [v.violation_type for v in violations]
        assert "dict_call" in violation_types
        assert "validator_decorator" in violation_types
        assert "config_inner_class" in violation_types

    def test_excludes_test_files(self, sample_repo_path):
        """Test files should NOT appear in migration targets."""
        rule = PydanticV1ToV2Rule()
        patterns = rule.get_ast_patterns()
        targets, _ = find_migration_targets(sample_repo_path, patterns)

        for target in targets:
            assert "tests/" not in target, f"Test file should be excluded: {target}"
