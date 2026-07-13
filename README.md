# 🤖 Autonomous API Migration Agent

> A LangGraph-powered system that autonomously migrates Python codebases between framework versions — starting with **Pydantic v1 → v2** — with Docker sandbox testing, self-correction loops, and human-in-the-loop approval via a live web dashboard.

[![Python](https://img.shields.io/badge/Python-3.11+-blue?logo=python)](https://python.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-purple)](https://langchain-ai.github.io/langgraph/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green?logo=fastapi)](https://fastapi.tiangolo.com)
[![Docker](https://img.shields.io/badge/Docker-required-blue?logo=docker)](https://docker.com)
[![Gemini](https://img.shields.io/badge/Google%20Gemini-2.0%20Flash-orange?logo=google)](https://ai.google.dev)

---

## ✨ What It Does

Point the agent at any Python repository. It will:

1. **Clone & scan** the repo — runs your existing test suite as a baseline, then AST-scans every `.py` file for deprecated v1 API patterns
2. **Rewrite autonomously** — Google Gemini reads each target file and rewrites all v1 API calls to their v2 equivalents using tool-calling
3. **Validate in Docker** — runs `pytest` inside a network-isolated, resource-limited container. No code can escape the sandbox.
4. **Self-correct** — if tests fail, a summarised error trace is fed back to Gemini which fixes only the broken part. Loops up to 5×.
5. **Ask for your approval** — sends you an email with a diff summary and Approve/Reject links. The workflow freezes until you decide.
6. **Open a Pull Request** — on approval, commits, pushes the migration branch, and opens a GitHub PR with a full description.

---

## 🏗️ Architecture

```
GitHub Webhook / Dashboard
        │
        ▼
   FastAPI Server  ──────────────────────────────────────┐
        │                                                 │
        ▼                                                 │
  LangGraph StateGraph                                    │
  ┌─────────────────────────────────────────────────┐   │
  │                                                  │   │
  │  [Planner] ──► [Mutator] ──► [Sandbox Tests]    │   │
  │      │              ▲              │             │   │
  │   (abort)           │           (fail)           │   │
  │      │         [Error Fixer] ◄───┘              │   │
  │      │                           │ (pass)        │   │
  │      │                    [HITL Approval]        │   │
  │      │                    (email + dashboard)    │   │
  │      │                           │               │   │
  │      └──► [Abort] ◄─── reject   ▼               │   │
  │                         approve                   │   │
  │                    [Git Ops / PR] ──► END         │   │
  └─────────────────────────────────────────────────┘   │
        │                                                 │
        └─────────────────────────────────────────────────┘
              PostgreSQL (state persistence across restarts)
```

### Key Components

| Component | Location | Purpose |
|---|---|---|
| Graph Builder | `src/graph/builder.py` | Assembles the LangGraph StateGraph with all nodes and edges |
| Planner Node | `src/graph/nodes/planner.py` | Git clone, baseline tests, AST violation scan |
| Mutation Node | `src/graph/nodes/mutation.py` | Gemini LLM ReAct loop with `read_file`/`write_file` tools |
| Sandbox Node | `src/graph/nodes/sandbox.py` | Bridges graph to Docker service |
| Error Summarizer | `src/graph/nodes/error_summarizer.py` | Extracts tracebacks, feeds back to LLM |
| Approval Node | `src/graph/nodes/approval.py` | LangGraph interrupt + email notification |
| Git Ops Node | `src/graph/nodes/git_ops.py` | Commit, push, open PR |
| Docker Service | `src/services/docker_service.py` | Network-isolated pytest sandbox |
| Git Service | `src/services/git_service.py` | GitPython wrapper |
| AST Analyzer | `src/tools/ast_analyzer.py` | Python `ast`-based pattern detector |
| Dashboard | `src/static/dashboard.html` | Real-time web UI at `localhost:8000` |
| Migration Rules | `src/rules/` | Pluggable rule registry (start with Pydantic v1→v2) |

---

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) running
- A [Google AI Studio API key](https://aistudio.google.com/app/apikey) (free tier works)
- A [GitHub Personal Access Token](https://github.com/settings/tokens/new) with `repo` scope
- PostgreSQL (optional — falls back to in-memory if unavailable)

### 1. Clone & Install

```bash
git clone https://github.com/gautam-17-2003/api-migration-agent.git
cd api-migration-agent

python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS/Linux

pip install -e ".[dev]"
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env and fill in your credentials
```

### 3. Build the Docker Sandbox

```bash
docker build -t migration-sandbox:latest -f Dockerfile.sandbox .
```

### 4. Start the Server

```bash
uvicorn src.main:app --reload
```

### 5. Open the Dashboard

Go to **http://localhost:8000** in your browser.

The form is pre-configured for the [sample test repository](https://github.com/gautam-17-2003/pydantic-v1-sample-app). Click **🚀 Run Migration Agent** and watch it go.

---

## 🎯 Pydantic v1 → v2 Migration

The agent handles all common breaking changes:

| v1 Pattern | v2 Replacement |
|---|---|
| `model.dict()` | `model.model_dump()` |
| `model.json()` | `model.model_dump_json()` |
| `Model.parse_obj(data)` | `Model.model_validate(data)` |
| `Model.parse_raw(s)` | `Model.model_validate_json(s)` |
| `Model.schema()` | `Model.model_json_schema()` |
| `Model.update_forward_refs()` | `Model.model_rebuild()` |
| `@validator('field')` | `@field_validator('field')` |
| `@root_validator` | `@model_validator(mode='before')` |
| `class Config: orm_mode = True` | `model_config = ConfigDict(from_attributes=True)` |
| `allow_population_by_field_name` | `populate_by_name` |

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Live dashboard UI |
| `GET` | `/health` | Health check |
| `POST` | `/webhook/manual` | Trigger a migration run |
| `POST` | `/webhook/github` | GitHub webhook receiver |
| `GET` | `/runs` | List all migration runs |
| `GET` | `/status/{thread_id}` | Get status of a specific run |
| `POST` | `/approval/{thread_id}` | Submit approve/reject decision |
| `GET` | `/rules` | List available migration rules |

---

## 🛡️ Security

- **Docker sandbox**: Tests run in a network-disabled (`--network none`) container with memory and CPU limits
- **Path traversal guard**: `write_file` tool rejects any path outside the cloned workspace
- **Test directory protection**: Agent cannot write to `tests/` directories — tests are read-only ground truth
- **Secrets**: `.env` is in `.gitignore` — never committed. Use `.env.example` as a template.

---

## 🧪 Running Tests

```bash
pytest tests/ -v
```

---

## 📁 Project Structure

```
api-migration-agent/
├── src/
│   ├── main.py                    # FastAPI app + dashboard server
│   ├── config.py                  # Settings (pydantic-settings)
│   ├── graph/
│   │   ├── builder.py             # LangGraph StateGraph assembly
│   │   ├── edges.py               # Conditional routing functions
│   │   └── nodes/                 # One file per graph node
│   ├── rules/
│   │   ├── base.py                # Abstract MigrationRule interface
│   │   ├── registry.py            # Rule registration
│   │   └── pydantic_v1_to_v2.py   # Pydantic v1→v2 rule (POC)
│   ├── schemas/
│   │   ├── state.py               # LangGraph TypedDict state
│   │   └── webhooks.py            # FastAPI request/response models
│   ├── services/
│   │   ├── docker_service.py      # Sandboxed test runner
│   │   ├── git_service.py         # GitPython wrapper
│   │   └── notification_service.py # Gmail SMTP for HITL emails
│   ├── tools/
│   │   ├── ast_analyzer.py        # Python AST violation scanner
│   │   └── file_ops.py            # LangChain read/write file tools
│   └── static/
│       └── dashboard.html         # Single-file dashboard UI
├── tests/
│   ├── conftest.py
│   ├── test_edges.py
│   ├── test_file_ops.py
│   └── test_planner.py
├── tests/fixtures/sample_repo/    # Pydantic v1 fixture for testing
├── Dockerfile.sandbox             # Isolated test container image
├── pyproject.toml
├── .env.example
└── README.md
```

---

## 📄 License

MIT
