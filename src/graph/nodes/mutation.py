"""Code Mutation Agent node — LLM-powered code refactoring.

Uses Google Gemini with tool-calling (ReAct pattern) to read target files,
apply migration changes, and write the updated code back.
"""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from src.config import get_settings
from src.rules.registry import get_rule
from src.schemas.state import MigrationGraphState
from src.tools.file_ops import read_file, write_file, set_workspace

logger = logging.getLogger(__name__)

# The tools the LLM agent can invoke
AGENT_TOOLS = [read_file, write_file]


def mutation_node(state: MigrationGraphState) -> dict:
    """Invoke the LLM agent to mutate code files.

    The agent is given:
    1. The system prompt from the migration rule.
    2. The list of AST violations found.
    3. Previous error traces (if in a retry loop).

    It uses ``read_file`` and ``write_file`` tools to make changes.
    """
    settings = get_settings()
    rule = get_rule(state["migration_rule_id"])

    logger.info(
        "═══ MUTATION NODE ═══  iteration=%d/%d  files=%d",
        state["iteration_count"] + 1,
        state["max_iterations"],
        len(state["target_files"]),
    )

    # Configure the workspace for file tools
    set_workspace(state["workspace_path"])

    # ── Build the LLM ───────────────────────────────────────────────────
    llm = ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.google_api_key,
        temperature=0.1,  # Low temperature for deterministic refactoring
        max_retries=2,
    )
    llm_with_tools = llm.bind_tools(AGENT_TOOLS)

    # ── Build the prompt ────────────────────────────────────────────────
    system_prompt = rule.get_system_prompt()
    migration_guidelines = rule.get_migration_guidelines()

    # Violation summary for the LLM
    violation_summary = _build_violation_summary(state["violations"])

    # Error context from previous iterations (if any)
    error_context = ""
    error_history = state.get("error_trace_history", [])
    if error_history:
        latest_errors = error_history[-3:]  # Last 3 error traces
        error_context = (
            "\n\n## ⚠️ PREVIOUS ITERATION FAILED — ERROR TRACES\n"
            "Fix ONLY the issues described below. Do NOT re-apply changes that "
            "already succeeded.\n\n"
            + "\n---\n".join(latest_errors)
        )

    user_message = f"""## Migration Task

Apply the following migration to the target files.

### Migration Guidelines
{migration_guidelines}

### Violations Found
{violation_summary}

### Target Files
{chr(10).join(f"- `{f}`" for f in state["target_files"])}
{error_context}

## Instructions
1. Read each target file using the `read_file` tool.
2. Apply the necessary Pydantic v1 → v2 changes as described in the guidelines.
3. Write the corrected file using the `write_file` tool.
4. Process ALL target files listed above.
"""

    # ── Run the agent loop ──────────────────────────────────────────────
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_message),
    ]

    # Iterative tool-calling loop (ReAct pattern)
    max_tool_rounds = 20  # Safety limit
    for round_num in range(max_tool_rounds):
        response = llm_with_tools.invoke(messages)
        messages.append(response)

        # If the LLM wants to call tools, execute them
        if response.tool_calls:
            from langchain_core.messages import ToolMessage

            for tool_call in response.tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call["args"]
                tool_id = tool_call["id"]

                logger.info("  Tool call [%d]: %s(%s)", round_num, tool_name, list(tool_args.keys()))

                # Execute the tool
                if tool_name == "read_file":
                    result = read_file.invoke(tool_args)
                elif tool_name == "write_file":
                    result = write_file.invoke(tool_args)
                else:
                    result = f"Unknown tool: {tool_name}"

                messages.append(
                    ToolMessage(content=str(result), tool_call_id=tool_id)
                )
        else:
            # No more tool calls — agent is done
            logger.info("Agent completed mutation (rounds=%d)", round_num + 1)
            break
    else:
        logger.warning("Agent hit max tool rounds (%d)", max_tool_rounds)

    return {
        "status": "TESTING",
        "messages": messages,
    }


def _build_violation_summary(violations: list[dict]) -> str:
    """Format violations into a readable summary for the LLM."""
    if not violations:
        return "No specific violations detected — apply general migration patterns."

    lines = []
    for v in violations:
        lines.append(
            f"- **{v['file_path']}** (line {v['line_number']}): "
            f"{v['description']}\n  ```\n  {v.get('code_snippet', '')}\n  ```"
        )
    return "\n".join(lines)
