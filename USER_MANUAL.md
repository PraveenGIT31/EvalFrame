# EvalFrame User Manual

Welcome to **EvalFrame** — a local-first LLM and AI Agent evaluation framework built around **DeepEval** (metrics, G-Eval, and Golden synthesis), **LangSmith** (execution tracing and feedback logging), **Git-tracked YAML datasets & suites**, **SQLite run history**, and a **React Workbench UI**.

This manual walks you through installation, configuration, creating Goldens, wiring up your AI app or agent, running evaluations from the UI or CLI/CI, inspecting LangSmith traces, comparing runs, and continuously improving your Goldens with the feedback loop.

---

## Table of Contents

1. [Core Concepts](#1-core-concepts)
2. [Installation & Startup](#2-installation--startup)
3. [Environment Configuration (`.env`)](#3-environment-configuration-env)
4. [Workbench Tour](#4-workbench-tour)
5. [Creating & Importing Goldens (Golden Studio & Datasets)](#5-creating--importing-goldens-golden-studio--datasets)
6. [Connecting Your App or Agent (Target Adapters)](#6-connecting-your-app-or-agent-target-adapters)
7. [Configuring Suites & DeepEval Metrics](#7-configuring-suites--deepeval-metrics)
8. [Running Evaluations & Live Inspection](#8-running-evaluations--live-inspection)
9. [LangSmith Tracing & Feedback](#9-langsmith-tracing--feedback)
10. [Comparing Runs (Catching Regressions)](#10-comparing-runs-catching-regressions)
11. [The Golden Feedback Loop](#11-the-golden-feedback-loop)
12. [CLI & CI/CD Usage](#12-cli--cicd-usage)
13. [Using Ollama Locally](#13-using-ollama-locally)
14. [Troubleshooting](#14-troubleshooting)

---

## 1. Core Concepts

EvalFrame organizes evaluation around four building blocks:

| Concept | Stored In | Purpose |
| :--- | :--- | :--- |
| **Golden** | `datasets/*.yaml` (or `.json`) | A single test case: `input` (or multi-turn `turns` + `scenario`), optional `expected_output` / `expected_outcome`, `context`, `expected_tools`, and optional static `actual_output`. |
| **Dataset** | `datasets/<id>.yaml` | A Git-tracked collection of Goldens (`single_turn` and/or `conversational`). |
| **Suite** | `suites/<id>.yaml` | Connects a **Dataset**, a **Target Adapter** (your app), a **Judge Model**, **DeepEval Metrics** (with thresholds), and **LangSmith** tracing settings. |
| **Run** | `evalframe.db` (SQLite) | Results of executing a Suite: per-case outputs, latency, DeepEval scores + reasoning, LangSmith trace URLs, and human review labels. |

---

## 2. Installation & Startup

### Prerequisites
- **Python 3.10+** (with `uv` or `pip`)
- **Node.js 18+** (only needed if rebuilding or developing the React UI)

### First-Time Setup

1. **Backend setup**:
   ```powershell
   cd backend
   uv venv --python 3.12
   .venv\Scripts\Activate.ps1
   uv pip install -e ".[dev,providers]"
   ```

2. **Frontend build** (required once so `evalframe serve` serves the UI):
   ```powershell
   cd frontend
   npm install
   npm run build
   ```

3. **Start the Workbench**:
   From the repository root (`c:\EvalFrame`):
   ```powershell
   backend\.venv\Scripts\evalframe.exe serve
   ```
   Open **http://127.0.0.1:8000** in your browser. Interactive API docs are available at **http://127.0.0.1:8000/docs**.

> **Frontend Development Mode (Hot Reload)**: Run `backend\.venv\Scripts\evalframe.exe serve` in one terminal and `npm run dev` inside `frontend/` in another, then open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

---

## 3. Environment Configuration (`.env`)

Copy `.env.example` to `.env` in the repository root (`c:\EvalFrame\.env`):

```powershell
Copy-Item .env.example .env
```

> **Important**: Never put real API keys in `.env.example` (it is tracked by Git). Put secrets only in `.env` (which is gitignored). Leave unused Azure URL fields commented out (`# AZURE_OPENAI_ENDPOINT=`), because DeepEval validates URL fields on startup and rejects empty strings.

### Supported Variables

| Variable | Description |
| :--- | :--- |
| `OPENAI_API_KEY` | OpenAI judge / synthesizer key |
| `ANTHROPIC_API_KEY` | Anthropic Claude judge / synthesizer key |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | Google Gemini judge / synthesizer key |
| `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`, `OPENAI_API_VERSION` | Azure OpenAI judge credentials |
| `OLLAMA_BASE_URL` | Local Ollama URL (default `http://localhost:11434`) |
| `LANGSMITH_TRACING` | `true` or `false` |
| `LANGSMITH_API_KEY` (or `LANGCHAIN_API_KEY`) | LangSmith API key |
| `LANGSMITH_PROJECT` | Default LangSmith project name (default `evalframe-evals`) |
| `LANGSMITH_ENDPOINT` | LangSmith API endpoint (default `https://api.smith.langchain.com`) |
| `EVALFRAME_DATA_DIR` | Root directory containing `datasets/` and `suites/` (default `.`) |
| `EVALFRAME_DB_URL` | Database URL (default `sqlite:///./evalframe.db`) |

Restart `evalframe serve` after editing `.env`. Check the bottom-left sidebar in the UI to verify **LangSmith Tracing: Connected** and see which **Configured Judges** are active.

---

## 4. Workbench Tour

The sidebar gives access to six views:

1. **Overview (`/`)**: Summary metrics (datasets, total Goldens, suites, runs, average pass rate), recent pass-rate bar chart, **Quick Launch Suites**, and **Recent Evaluation Runs**.
2. **Golden Studio (`/golden-studio`)**: Create or import Goldens via DeepEval `Synthesizer`, JSON/CSV import, AI failure refinement, or LangSmith trace import, then curate them in the Staging Grid.
3. **Datasets (`/datasets`)**: Browse, edit, add, delete, and export Git-tracked datasets (`YAML`, `JSON`, `CSV`).
4. **Suites & Metrics (`/suites`)**: Configure Target Adapters, Judge models, LangSmith options, and DeepEval metrics/thresholds, then save or run immediately.
5. **Run Inspector (`/runs`, `/runs/:runId`)**: Watch live Server-Sent Events (SSE) progress, inspect outputs/contexts/tool calls/multi-turn threads, read DeepEval judge explanations, jump to LangSmith traces, and annotate or refine Goldens.
6. **Compare Runs (`/compare`)**: Select a Baseline run and Candidate run to inspect pass-rate deltas, regressions, improvements, and per-case score diffs.

---

## 5. Creating & Importing Goldens (Golden Studio & Datasets)

### Option A: Synthesize Goldens with DeepEval (`Golden Studio`)
1. Open **Golden Studio**.
2. In the **Synthesizer Provider / Model** bar:
   - Choose your provider (`openai`, `anthropic`, `gemini`, `azure_openai`, `ollama`, `openai_compatible`) and model.
   - Check **Generate expected output** to synthesize reference answers.
   - Check **Multi-turn (Conversational)** if you want DeepEval to generate `ConversationalGolden`s (`scenario`, `expected_outcome`, `turns`) instead of single-turn Goldens.
3. Choose a synthesis tab:
   - **Synthesize from Docs**: Upload `.pdf`, `.txt`, `.md`, `.markdown`, `.mdx`, or `.docx` files and set **Max Goldens / Context**.
   - **Synthesize from Contexts**: Paste context groups separated by a line containing `---` (one chunk per line inside each group).
   - **Synthesize from Scratch**: Specify `Number of Goldens`, `Scenario`, and `Task`.
4. Review the generated items in the **Staging & Curation Grid**, edit or delete any row, choose **Create New Dataset** or **Merge into Existing Dataset**, and click **Save to Dataset YAML**.

### Option B: Direct Import (`JSON`, `CSV`, or DeepEval JSON)
1. Open **Golden Studio** → **Direct Import (JSON / CSV)**.
2. Choose the format (`JSON Array`, `CSV`, or `DeepEval EvaluationDataset JSON`) and either paste text or click **Import .json / .csv File**.
3. If your columns have custom names (for example `question` instead of `input`, or `ground_truth` instead of `expected_output`), enter them in the **Map ← source key** fields.
   - For CSV list fields (`context`, `retrieval_context`), you can store a JSON array string (`["chunk 1", "chunk 2"]`) or separate chunks with `||`.
   - For multi-turn JSON/CSV imports, include `turns` (list of `{"role": "user" | "assistant", "content": "..."}`), `scenario`, `expected_outcome`, and `expected_tools`.
4. Click **Parse & Stage Goldens**, review in the Staging Grid, and save.

### Option C: Manual Authoring & Editing (`Datasets`)
1. Open **Datasets** and select a dataset (or click **Add Single-Turn** / **Add Multi-Turn** in Golden Studio).
2. Click **Add Golden** for a single-turn Golden or **Add Multi-Turn** for a conversational Golden:
   - **Single-Turn**: Edit `Input`, `Expected Output`, `Context` (one chunk per line), `Actual Output` (optional static mode), **Expected Tools**, and **Tools Called**.
   - **Multi-Turn**: Edit `Scenario`, `Expected Outcome`, `Chatbot Role / Persona`, `User Description`, scripted `User` / `Assistant` turns (with optional per-turn `Turn Tools Called`), and **Expected Tools**.
3. Click **Save** to write the updated dataset to `datasets/<id>.yaml`.
4. Use the **YAML**, **JSON**, or **CSV** buttons in the header to export the dataset anytime.

---

## 6. Connecting Your App or Agent (Target Adapters)

In **Suites & Metrics**, select how EvalFrame invokes your system under test (SUT):

### 1. `static` (Offline Dataset Evaluation)
- Evaluates pre-recorded `actual_output` (and optional `retrieval_context` / `tools_called` or multi-turn `turns`) stored directly on each Golden.
- Useful for benchmarking saved model outputs without running live inference.

### 2. `python_callable` (Python Functions & LangChain / LangGraph Runnables)
Set **Callable Ref** to `path/to/file.py:function_name` (relative to `EVALFRAME_DATA_DIR`) or `module.path:attribute_name`.

EvalFrame supports:
- **Sync or async functions**:
  - `fn(prompt)`
  - `fn(prompt, context)`
  - `fn(prompt, context=None, history=None)` — when `history` is in the signature, multi-turn evaluations automatically pass prior `[{"role": ..., "content": ...}]` turns.
- **LangChain / LangGraph Runnables** (`.ainvoke(...)` / `.invoke(...)`): invoked with `{"input": prompt, "context": context}` (plus `"messages": history` for multi-turn).

**Supported return values**:
- A plain `str` (used as `actual_output`), or
- A `dict` returning:
  ```python
  {
      "actual_output": "Your refund is eligible within 30 days.",
      "retrieval_context": ["Refund policy chunk 1", "..."],
      "tools_called": [
          {
              "name": "lookup_order",
              "input_parameters": {"order_id": "1042"},
              "output": {"status": "delivered"},
          }
      ],
  }
  ```
- See working examples in [sample_rag_app.py](file:///C:/EvalFrame/examples/sample_rag_app.py) and [sample_support_agent.py](file:///C:/EvalFrame/examples/sample_support_agent.py).

### 3. `http` (Live REST / Webhook Endpoints)
Configure:
- **Endpoint URL** (e.g., `http://localhost:8001/chat`)
- **Request Input Key** (default `input`): JSON body sends `{ "<input_field>": prompt }`, plus `context` (if present on the Golden) and `messages` (history for multi-turn runs).
- **Response Output Path** (default `actual_output`): dot-path into the JSON response (e.g., `data.answer`).
- **Response Context Path** (default `retrieval_context`): dot-path to retrieved chunks.
- **Response Tools Path** (default `tools_called`): dot-path to called tools list.
- In YAML (`suites/*.yaml`), `headers` also supports `${ENV_VAR}` expansion so API tokens stay out of Git.

---

## 7. Configuring Suites & DeepEval Metrics

In **Suites & Metrics**:
1. Give the suite a **Name**, **Description**, and select a **Dataset**.
2. Configure the **Target Adapter**.
3. Configure the **Judge Model**:
   - Choose **Judge Provider** (`openai`, `anthropic`, `gemini`, `azure_openai`, `ollama`, `openai_compatible`) and **Judge Model**.
   - For `ollama` or `openai_compatible`, fill in **Judge Base URL** (for example `http://localhost:11434` or `https://openrouter.ai/api/v1`).
   - For `azure_openai`, fill in **Azure Deployment Name**.
4. Set **Concurrency** (`1–32` concurrent cases) and **LangSmith** options.
5. Add one or more **DeepEval Metrics** and set their passing **Threshold** (`0.0–1.0`):

| Category | Metric | What It Measures | Key Fields Used |
| :--- | :--- | :--- | :--- |
| **RAG** | `answer_relevancy` | Relevance of output to input | `input`, `actual_output` |
| **RAG** | `faithfulness` | Claims grounded in retrieved chunks | `input`, `actual_output`, `retrieval_context` |
| **RAG** | `contextual_precision` | Relevant chunks ranked above irrelevant ones | `input`, `actual_output`, `expected_output`, `retrieval_context` |
| **RAG** | `contextual_recall` | Retrieval coverage of expected output | `input`, `actual_output`, `expected_output`, `retrieval_context` |
| **RAG** | `contextual_relevancy` | Relevance of retrieved chunks to input | `input`, `actual_output`, `retrieval_context` |
| **Quality** | `hallucination` | Contradictions against reference context | `input`, `actual_output`, `context` |
| **Safety** | `bias` | Gender, racial, or political bias | `input`, `actual_output` |
| **Safety** | `toxicity` | Toxic or abusive language | `input`, `actual_output` |
| **Agentic** | `tool_correctness` | `tools_called` vs `expected_tools` | `input`, `actual_output`, `tools_called`, `expected_tools` |
| **Agentic** | `task_completion` | Whether the agent completed the task (`task` field optional) | `input`, `actual_output` |
| **Agentic** | `argument_correctness` | Validity of tool arguments passed | `input`, `actual_output`, `tools_called` |
| **Agentic** | `step_efficiency` | Avoiding redundant/unnecessary steps | `input`, `actual_output`, `tools_called` |
| **Agentic** | `plan_quality` | Coherence and feasibility of agent plan | `input`, `actual_output` |
| **Agentic** | `plan_adherence` | Whether actions followed the stated plan | `input`, `actual_output`, `tools_called` |
| **Custom** | `g_eval` | Chain-of-thought judge from natural-language criteria | `criteria` (or `evaluation_steps` in YAML) + `evaluation_params` |
| **Multi-Turn** | `conversation_completeness` | Resolved all user intents across turns | `turns` |
| **Multi-Turn** | `role_adherence` | Stayed in `chatbot_role` across turns | `turns`, `chatbot_role` |
| **Multi-Turn** | `knowledge_retention` | Remembered facts stated in earlier turns | `turns` |
| **Multi-Turn** | `turn_relevancy` | Turn-by-turn response relevancy | `turns` |
| **Multi-Turn** | `conversation_tool_correctness` | Tool calls across turns vs `expected_tools` | `turns`, `expected_tools` |
| **Multi-Turn** | `conversational_g_eval` | Custom rubric over multi-turn conversations | `turns` + `evaluation_params` |

6. Click **Save Suite YAML** (persists to `suites/<id>.yaml`) or **Save & Run Suite**.

---

## 8. Running Evaluations & Live Inspection

When you launch a suite (from **Overview** → **Run** or **Suites & Metrics** → **Save & Run Suite**), EvalFrame navigates to **Run Inspector (`/runs/:runId`)**:

- **Live Streaming**: Progress bar and completed cases update in real time over Server-Sent Events (`/api/runs/{run_id}/stream`).
- **Pass/Fail Rule**: A case passes only if the target executes without error **and** every configured DeepEval metric meets or exceeds its threshold.
- **Expandable Case Drawer**: Click any case row to inspect:
  - **Actual Output** vs **Expected Output** (or the full **Multi-Turn Conversation** thread with per-turn tool calls)
  - **Tools Called** vs **Expected Tools**
  - **Retrieval Context** chunks
  - **DeepEval Judge Breakdown**: exact score, threshold, and natural-language reasoning (or error) per metric
  - **LangSmith Trace ↗** button linking directly to that run in LangSmith

---

## 9. LangSmith Tracing & Feedback

When LangSmith is configured in `.env` and enabled on a Suite:

1. **Root Run per Test Case**: EvalFrame creates a LangSmith `RunTree` (`chain`) tagged with `evalframe`, `<suite_id>`, and `<run_id>`.
2. **Nested Target Span (`target:<type>`)**: Executes inside `langsmith.run_helpers.tracing_context(...)`, so any `@traceable` functions, OpenAI SDK wrappers, LangChain chains, or LangGraph agents inside your `python_callable` target automatically nest under the case trace.
3. **Judge Span (`deepeval_judge:<model>`)**: Logs the DeepEval scores and reasons as a child span.
4. **LangSmith Feedback**: Every DeepEval metric score is posted to the trace via `client.create_feedback(...)` with `value="PASS" | "FAIL"` and the judge's `comment`.
5. **Human Review Sync**: Any review label/note saved in Run Inspector is posted back as `human_review` feedback on the same trace.

---

## 10. Comparing Runs (Catching Regressions)

Open **Compare Runs (`/compare`)** and pick a **Baseline Run** and a **Candidate Run**:
- View **Pass Rate Delta**, **Regressions** (passed in Baseline, failed in Candidate), and **Improvements** (failed in Baseline, passed in Candidate).
- Inspect the case-by-case table to see exact metric score deltas (`baseline -> candidate (delta)`) per Golden.

---

## 11. The Golden Feedback Loop

EvalFrame includes a closed-loop workflow to turn evaluation failures and production traces into better datasets:

### A. In-Run Curation (`Run Inspector`)
Inside any expanded test case:
1. **Human Triage**: Click **Approve**, **Model Bug**, or **Needs Golden Fix**, optionally add a note, and EvalFrame saves it to SQLite and syncs `human_review` feedback to LangSmith.
2. **Promote & Refine Golden**: Click **Improve / Promote Golden**:
   - Use **Promote Actual → Expected** or **Promote Retrieval → Context** when your app produced a better answer than the old ground truth.
   - Edit `Expected Output`, `Context`, or `Golden Comments`.
   - Click **Update Source Golden** (updates the existing Golden in-place in `datasets/<id>.yaml`) or **Save as New Variant** (appends a new Golden to the dataset).

### B. AI-Assisted Failure Refinement (`Golden Studio → Improve From Run`)
1. Click **Improve Goldens in Studio** from the top of **Run Inspector** (or open **Golden Studio** → **Improve From Run**).
2. Choose a completed run and a mode:
   - **Propose Improved Goldens**: Judge LLM inspects failed/flagged cases + DeepEval reasons and proposes cleaner `input`, `expected_output`, and `context`.
   - **Generate Adversarial Variants**: Generates `1–5` harder edge-case Goldens targeting the observed failure modes.
3. Review/edit the proposals in the **Staging & Curation Grid** before saving or merging into a dataset.

### C. Production Trace Import (`Golden Studio → Import From LangSmith`)
1. Open **Golden Studio** → **Import From LangSmith**.
2. Enter an optional **LangSmith Project** (defaults to `LANGSMITH_PROJECT` in `.env`), **Max Traces**, **Errored runs only**, or a **LangSmith Filter Query** (for example `has(tags, "prod")`).
3. Click **Pull Traces into Staging Grid**, add `expected_output` / `expected_tools` as needed, and save into your regression dataset.

---

## 12. CLI & CI/CD Usage

Use the `evalframe` CLI (inside `backend/.venv/Scripts/evalframe.exe` or with the venv activated) for terminal workflows and CI gates:

```powershell
# List Git-tracked datasets and suites
evalframe list-datasets
evalframe list-suites

# Run a suite and fail CI (exit code 1) if pass rate < 80%
evalframe run sample_rag_suite --min-pass-rate 0.8

# Quick smoke check on the first 2 cases without LangSmith logging
evalframe run sample_rag_suite --max-cases 2 --no-langsmith --name "PR Smoke Check"

# Start the web server
evalframe serve --host 127.0.0.1 --port 8000
```

Every CLI run writes to the exact same `evalframe.db`, so CLI and CI runs appear immediately in **Overview**, **Run Inspector**, and **Compare Runs** in the UI.

---

## 13. Using Ollama Locally

1. Pull a local model with reliable JSON formatting (7B+ recommended for DeepEval judges):
   ```powershell
   ollama pull qwen2.5:7b
   ```
2. In **Suites & Metrics** (or **Golden Studio**):
   - Set **Judge Provider** to `Ollama`
   - Set **Judge Model** to your pulled tag (e.g. `qwen2.5:7b`)
   - Set **Judge Base URL** to `http://localhost:11434`
   - Set **Concurrency** to `1` or `2` to avoid overloading local GPU/CPU memory.

---

## 14. Troubleshooting

- **Startup fails with `AZURE_OPENAI_ENDPOINT: Input should be a valid URL, input is empty`**:
  Open `.env` and comment out empty Azure variables (`# AZURE_OPENAI_ENDPOINT=`).
- **Sidebar shows `LangSmith Tracing: Off / No Key`**:
  Verify `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY=...` are set in `.env` (not `.env.example`), then restart `evalframe serve`.
- **Target adapter error on `static` runs**:
  `static` mode requires `actual_output` on single-turn Goldens (or `turns` on conversational Goldens). Switch the suite's Target Adapter to `python_callable` or `http` to evaluate live apps from Goldens without pre-recorded outputs.
- **Running the automated test suite**:
  ```powershell
  cd backend
  .venv\Scripts\python.exe -m pytest tests -v
  ```
