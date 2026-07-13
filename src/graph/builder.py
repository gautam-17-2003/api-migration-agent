"""LangGraph StateGraph builder — assembles all nodes and edges.

This is the heart of the system: a cyclic graph with a self-correction
loop that routes back from failed tests to the mutation agent.
"""

from __future__ import annotations

import logging

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, StateGraph

# pyrefly: ignore [missing-import]
from src.config import get_settings
# pyrefly: ignore [missing-import]
from src.graph.edges import (
    route_after_approval,
    route_after_planner,
    route_after_tests,
)
# pyrefly: ignore [missing-import]
from src.graph.nodes.approval import approval_node
# pyrefly: ignore [missing-import]
from src.graph.nodes.error_summarizer import error_summarizer_node
# pyrefly: ignore [missing-import]
from src.graph.nodes.git_ops import abort_node, git_ops_node
# pyrefly: ignore [missing-import]
from src.graph.nodes.mutation import mutation_node
# pyrefly: ignore [missing-import]
from src.graph.nodes.planner import planner_node
# pyrefly: ignore [missing-import]
from src.graph.nodes.sandbox import sandbox_node
# pyrefly: ignore [missing-import]
from src.schemas.state import MigrationGraphState

logger = logging.getLogger(__name__)

# Module-level cache for the compiled graph
_compiled_graph = None


def build_migration_graph():
    """Construct and compile the migration StateGraph.

    Graph topology::

        planner ──┬──► mutate ──► test ──┬──► approve ──┬──► create_pr ──► END
                  │                      │              │
                  │                      ├──► summarize_error ──► mutate  (loop)
                  │                      │
                  └──► abort ◄───────────┘──► abort ◄───┘
                                                         └──► END

    Returns
    -------
    CompiledGraph
        The compiled LangGraph ready for invocation.
    """
    settings = get_settings()

    builder = StateGraph(MigrationGraphState)

    # ── Register nodes ──────────────────────────────────────────────────
    builder.add_node("planner", planner_node)
    builder.add_node("mutate", mutation_node)
    builder.add_node("test", sandbox_node)
    builder.add_node("summarize_error", error_summarizer_node)
    builder.add_node("approve", approval_node)
    builder.add_node("create_pr", git_ops_node)
    builder.add_node("abort", abort_node)

    # ── Entry point ─────────────────────────────────────────────────────
    builder.set_entry_point("planner")

    # ── Conditional edges ───────────────────────────────────────────────
    builder.add_conditional_edges(
        "planner",
        route_after_planner,
        {"mutate": "mutate", "abort": "abort"},
    )

    builder.add_edge("mutate", "test")

    builder.add_conditional_edges(
        "test",
        route_after_tests,
        {"approve": "approve", "retry": "summarize_error", "abort": "abort"},
    )

    # Self-correction loop: error summarizer feeds back into mutation
    builder.add_edge("summarize_error", "mutate")

    builder.add_conditional_edges(
        "approve",
        route_after_approval,
        {"create_pr": "create_pr", "abort": "abort"},
    )

    # Terminal edges
    builder.add_edge("create_pr", END)
    builder.add_edge("abort", END)

    # ── Compile with PostgreSQL checkpointer ────────────────────────────
    logger.info("Compiling migration graph with PostgresSaver checkpointer")
    try:
        import psycopg

        # PostgresSaver.setup() requires autocommit to run CREATE INDEX CONCURRENTLY
        conn = psycopg.connect(settings.postgres_uri, autocommit=True)
        checkpointer = PostgresSaver(conn)
        checkpointer.setup()
    except Exception as exc:
        logger.warning(
            "PostgresSaver unavailable (%s) — falling back to MemorySaver", exc
        )
        from langgraph.checkpoint.memory import MemorySaver

        checkpointer = MemorySaver()

    compiled = builder.compile(checkpointer=checkpointer)
    logger.info("Migration graph compiled successfully")
    return compiled


def get_migration_graph():
    """Return the compiled graph, building it once on first call."""
    global _compiled_graph  # noqa: PLW0603
    if _compiled_graph is None:
        _compiled_graph = build_migration_graph()
    return _compiled_graph
