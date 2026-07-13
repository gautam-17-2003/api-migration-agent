"""Abstract base class for migration rules.

Every migration rule (e.g. Pydantic v1→v2) must subclass ``MigrationRule``
and implement the three abstract methods so the planner and mutation agent
can work generically across different framework migrations.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ASTPattern:
    """Describes a single AST pattern to search for during planning.

    Attributes
    ----------
    pattern_id : str
        Unique key for this pattern (e.g. ``"dict_call"``).
    description : str
        Human-readable explanation shown in logs and to the LLM.
    node_type : str
        The ``ast`` node type to look for (e.g. ``"Call"``, ``"FunctionDef"``).
    match_criteria : dict
        Key/value pairs defining the match (e.g. ``{"attr": ".dict"}``).
    """

    pattern_id: str
    description: str
    node_type: str
    match_criteria: dict = field(default_factory=dict)


class MigrationRule(ABC):
    """Base class that every concrete migration rule must implement."""

    rule_id: str
    display_name: str
    framework: str
    source_version: str
    target_version: str

    @abstractmethod
    def get_ast_patterns(self) -> list[ASTPattern]:
        """Return the AST patterns the planner should search for."""

    @abstractmethod
    def get_migration_guidelines(self) -> str:
        """Return official migration docs / guidelines as LLM context."""

    @abstractmethod
    def get_system_prompt(self) -> str:
        """Return the system prompt for the Code Mutation Agent."""
