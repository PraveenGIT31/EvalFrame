# EvalFrame

A **DeepEval-first** LLM evaluation framework with a **React/Vite workbench UI**, **Golden Studio** (DeepEval `Synthesizer` + JSON/CSV import + AI refinement + LangSmith trace import), **pluggable Target Adapters**, **SQLite run history**, and **LangSmith tracing + feedback**.

> **Full Guide**: See the [User Manual](USER_MANUAL.md) for a complete walkthrough of setup, Golden Studio, agent/multi-turn testing, LangSmith tracing, the Golden feedback loop, and CLI/CI usage.

## Architecture

- **Backend (`backend/evalframe/`)**: Python + FastAPI + SQLModel (SQLite) + DeepEval + LangSmith SDK + Typer CLI.
- **Frontend (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS workbench.
- **Git-tracked Configs**:
  - `datasets/*.yaml` — DeepEval `Golden` datasets (created/curated in UI or Git).
  - `suites/*.yaml` — Target adapters, Judge model config, DeepEval metrics & custom G-Eval rubrics.
- **SQLite (`evalframe.db`)**: Stores evaluation runs, per-case outputs, metric scores, judge reasoning, and LangSmith trace URLs.

## Features

1. **Golden Studio**:
   - **Synthesize from Docs**: Upload `.pdf`, `.txt`, `.md`, or `.docx` files and generate Goldens using `deepeval.synthesizer.Synthesizer`.
   - **Synthesize from Contexts / Scratch**: Generate Goldens from pasted context chunks or scenario/task prompts.
   - **Direct Import**: Import JSON, CSV, or native DeepEval `EvaluationDataset` files with column mapping.
   - **Staging & Curation Grid**: Edit, remove, or add Goldens manually before saving/merging into a dataset YAML.
2. **Pluggable Target Adapters**:
   - `static`: Evaluate pre-recorded `actual_output` directly from Goldens.
   - `python_callable`: Execute `path/to/file.py:func`, `module.path:func`, or LangChain `Runnable`.
   - `http`: Call any live REST endpoint with `${ENV_VAR}` header interpolation and dot-path response extraction.
3. **DeepEval Metrics + Multi-Provider Judge**:
   - RAG (`answer_relevancy`, `faithfulness`, `contextual_precision`, `contextual_recall`, `contextual_relevancy`), Quality (`hallucination`), Safety (`bias`, `toxicity`), Agentic (`tool_correctness`), and Custom `g_eval`.
   - Supports OpenAI, Anthropic, Google Gemini, Azure OpenAI, Ollama, and OpenAI-compatible endpoints.
4. **LangSmith Integration**:
   - Wraps each evaluated test case in a LangSmith `RunTree` + `tracing_context` (nested app calls attach automatically).
   - Posts every DeepEval metric score back to LangSmith via `client.create_feedback(...)`.
   - Displays clickable LangSmith trace URLs in the Run Inspector and CLI.

## Quickstart

### 1. Configure Environment

Copy `.env.example` to `.env` and add your API keys:

```powershell
Copy-Item .env.example .env
```

### 2. Backend Setup

```powershell
cd backend
uv venv
.venv\Scripts\Activate.ps1
uv pip install -e ".[dev,providers]"
```

Run backend tests:

```powershell
pytest
```

Start the API server:

```powershell
evalframe serve
```

### 3. Frontend Setup (Dev Mode)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. For production single-server mode, run `npm run build` inside `frontend/` and then `evalframe serve` serves both `/api` and the compiled UI on `http://127.0.0.1:8000`.

### 4. CLI / CI Runner

```powershell
evalframe list-datasets
evalframe list-suites
evalframe run sample_rag_suite --min-pass-rate 0.8
```
