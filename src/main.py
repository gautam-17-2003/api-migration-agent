"""FastAPI application — webhook server, HITL approval endpoints, and dashboard UI.

This is the main entry point for the API Migration Agent.
Run with: ``uvicorn src.main:app --reload``
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from langgraph.types import Command

# pyrefly: ignore [missing-import]
from src.config import get_settings
# pyrefly: ignore [missing-import]
from src.graph.builder import get_migration_graph
# pyrefly: ignore [missing-import]
from src.schemas.state import MigrationGraphState
# pyrefly: ignore [missing-import]
from src.schemas.webhooks import ApprovalDecision, ManualTriggerPayload, WebhookPayload

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(name)-30s │ %(levelname)-7s │ %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# In-memory run tracker (survives for the server session)
# ---------------------------------------------------------------------------

# Each entry: {thread_id, repo_url, rule_id, started_at, status, logs: []}
_active_runs: list[dict] = []
_MAX_LOGS_PER_RUN = 50


def _find_run(thread_id: str) -> dict | None:
    return next((r for r in _active_runs if r["thread_id"] == thread_id), None)


def _update_run_status(thread_id: str, status: str, extra: dict | None = None) -> None:
    run = _find_run(thread_id)
    if run:
        run["status"] = status
        run["updated_at"] = datetime.now(timezone.utc).isoformat()
        if extra:
            run.update(extra)


def _append_log(thread_id: str, message: str) -> None:
    run = _find_run(thread_id)
    if run:
        run["logs"].append({"ts": datetime.now(timezone.utc).strftime("%H:%M:%S"), "msg": message})
        # Keep last N logs only
        run["logs"] = run["logs"][-_MAX_LOGS_PER_RUN:]


# ---------------------------------------------------------------------------
# Lifespan — initialise graph on startup
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialise the migration graph on startup."""
    logger.info("🚀 Starting API Migration Agent …")
    get_migration_graph()  # Pre-compile
    logger.info("✅ Migration graph compiled and ready")
    yield
    logger.info("👋 Shutting down")


# ---------------------------------------------------------------------------
# FastAPI App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="API Migration Agent",
    description="Autonomous API Migration & Chaos Agent — LangGraph-powered code migration system",
    version="0.1.0",
    lifespan=lifespan,
)

# Serve the dashboard static files
_STATIC_DIR = Path(__file__).parent / "static"
_STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Migration execution (runs in background)
# ---------------------------------------------------------------------------


async def _run_migration(initial_state: dict, config: dict) -> None:
    """Execute the migration graph in a background task."""
    graph = get_migration_graph()
    thread_id = config["configurable"]["thread_id"]
    logger.info("▶ Migration started — thread_id=%s", thread_id)
    _append_log(thread_id, "▶ Migration started")

    try:
        # Run synchronously in a thread pool to avoid blocking the event loop
        result = await asyncio.to_thread(graph.invoke, initial_state, config)
        status = result.get("status", "UNKNOWN")
        logger.info("■ Migration finished — thread_id=%s status=%s", thread_id, status)
        _update_run_status(thread_id, status, {
            "target_files": result.get("target_files", []),
            "abort_reason": result.get("abort_reason", ""),
            "iteration_count": result.get("iteration_count", 0),
        })
        _append_log(thread_id, f"■ Finished with status: {status}")
    except Exception as exc:
        logger.error("■ Migration failed — thread_id=%s error=%s", thread_id, exc)
        _update_run_status(thread_id, "FAILED")
        _append_log(thread_id, f"✗ Error: {str(exc)[:200]}")


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    """Serve the migration agent dashboard UI."""
    dashboard_file = _STATIC_DIR / "dashboard.html"
    if dashboard_file.exists():
        return HTMLResponse(content=dashboard_file.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>Dashboard not found — run the server from the project root.</h1>")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy", "service": "api-migration-agent"}


@app.get("/runs")
async def list_runs():
    """Return all tracked migration runs (newest first)."""
    graph = get_migration_graph()

    # For each run, freshen the status from the graph state
    for run in _active_runs:
        if run["status"] not in ("COMPLETED", "FAILED"):
            try:
                config = {"configurable": {"thread_id": run["thread_id"]}}
                state = graph.get_state(config)
                if state and state.values:
                    fresh_status = state.values.get("status", run["status"])
                    run["status"] = fresh_status
                    run["iteration_count"] = state.values.get("iteration_count", 0)
                    run["target_files"] = state.values.get("target_files", [])
                    run["abort_reason"] = state.values.get("abort_reason", "")
            except Exception:
                pass

    return {"runs": list(reversed(_active_runs))}


@app.get("/runs/{thread_id}/logs")
async def get_run_logs(thread_id: str):
    """Return the log entries for a specific run."""
    run = _find_run(thread_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return {"thread_id": thread_id, "logs": run["logs"]}


@app.post("/webhook/github")
async def github_webhook(
    payload: WebhookPayload,
    background_tasks: BackgroundTasks,
):
    """Receive a GitHub webhook event and trigger a migration run."""
    settings = get_settings()
    thread_id = str(uuid4())

    initial_state: dict = {
        "repo_url": payload.repo_url,
        "target_branch": payload.target_branch,
        "feature_branch": "",
        "migration_rule_id": payload.migration_rule_id,
        "iteration_count": 0,
        "max_iterations": settings.max_iterations,
        "target_files": [],
        "current_file_index": 0,
        "workspace_path": "",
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

    config = {"configurable": {"thread_id": thread_id}}

    # Track this run
    _active_runs.append({
        "thread_id": thread_id,
        "repo_url": payload.repo_url,
        "rule_id": payload.migration_rule_id,
        "target_branch": payload.target_branch,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "status": "PLANNING",
        "iteration_count": 0,
        "target_files": [],
        "abort_reason": "",
        "logs": [],
    })

    background_tasks.add_task(_run_migration, initial_state, config)

    logger.info(
        "Migration triggered — thread_id=%s repo=%s rule=%s",
        thread_id, payload.repo_url, payload.migration_rule_id,
    )

    return {
        "thread_id": thread_id,
        "status": "triggered",
        "message": f"Migration started for {payload.repo_url}",
    }


@app.post("/webhook/manual")
async def manual_trigger(
    payload: ManualTriggerPayload,
    background_tasks: BackgroundTasks,
):
    """Manually trigger a migration run."""
    thread_id = str(uuid4())

    initial_state: dict = {
        "repo_url": payload.repo_url,
        "target_branch": payload.target_branch,
        "feature_branch": "",
        "migration_rule_id": payload.migration_rule_id,
        "iteration_count": 0,
        "max_iterations": payload.max_iterations,
        "target_files": [],
        "current_file_index": 0,
        "workspace_path": "",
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

    config = {"configurable": {"thread_id": thread_id}}

    # Track this run
    _active_runs.append({
        "thread_id": thread_id,
        "repo_url": payload.repo_url,
        "rule_id": payload.migration_rule_id,
        "target_branch": payload.target_branch,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "status": "PLANNING",
        "iteration_count": 0,
        "target_files": [],
        "abort_reason": "",
        "logs": [],
    })

    background_tasks.add_task(_run_migration, initial_state, config)

    return {
        "thread_id": thread_id,
        "status": "triggered",
        "message": f"Manual migration started for {payload.repo_url}",
    }


@app.post("/approval/{thread_id}")
async def submit_approval(thread_id: str, body: ApprovalDecision):
    """HITL callback — resume a paused migration graph with the human's decision."""
    graph = get_migration_graph()
    config = {"configurable": {"thread_id": thread_id}}

    logger.info(
        "Approval received — thread_id=%s decision=%s",
        thread_id, body.decision,
    )
    _append_log(thread_id, f"👤 Human decision: {body.decision}")

    try:
        result = await asyncio.to_thread(
            graph.invoke,
            Command(resume=body.decision),
            config,
        )
        final_status = result.get("status", "UNKNOWN")
        _update_run_status(thread_id, final_status)
        _append_log(thread_id, f"■ Resumed — final status: {final_status}")
        return {
            "thread_id": thread_id,
            "status": final_status,
            "message": f"Migration resumed with decision: {body.decision}",
        }
    except Exception as exc:
        logger.error("Failed to resume graph: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/status/{thread_id}")
async def get_status(thread_id: str):
    """Return the current state of a migration thread."""
    graph = get_migration_graph()
    config = {"configurable": {"thread_id": thread_id}}

    try:
        state = graph.get_state(config)
        if state and state.values:
            values = state.values
            return {
                "thread_id": thread_id,
                "status": values.get("status", "UNKNOWN"),
                "iteration_count": values.get("iteration_count", 0),
                "max_iterations": values.get("max_iterations", 5),
                "target_files": values.get("target_files", []),
                "baseline_passed": values.get("baseline_passed", False),
                "abort_reason": values.get("abort_reason", ""),
                "human_feedback": values.get("human_feedback"),
            }
        return {"thread_id": thread_id, "status": "NOT_FOUND"}
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/rules")
async def list_rules():
    """List all available migration rules."""
    # pyrefly: ignore [missing-import]
    from src.rules.registry import list_rules as _list_rules

    return {"rules": _list_rules()}
