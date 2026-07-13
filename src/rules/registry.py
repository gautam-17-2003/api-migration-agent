"""Migration rule registry — lookup rules by their ID."""

from __future__ import annotations

from src.rules.base import MigrationRule
from src.rules.pydantic_v1_to_v2 import PydanticV1ToV2Rule


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_RULES: dict[str, MigrationRule] = {}


def _register(rule: MigrationRule) -> None:
    """Register a rule instance by its ``rule_id``."""
    _RULES[rule.rule_id] = rule


def get_rule(rule_id: str) -> MigrationRule:
    """Retrieve a registered migration rule by ID.

    Raises
    ------
    KeyError
        If no rule with the given ID has been registered.
    """
    if rule_id not in _RULES:
        available = ", ".join(_RULES.keys()) or "(none)"
        raise KeyError(
            f"Unknown migration rule '{rule_id}'. Available rules: {available}"
        )
    return _RULES[rule_id]


def list_rules() -> list[str]:
    """Return a list of all registered rule IDs."""
    return list(_RULES.keys())


# ---------------------------------------------------------------------------
# Auto-register built-in rules
# ---------------------------------------------------------------------------

_register(PydanticV1ToV2Rule())
