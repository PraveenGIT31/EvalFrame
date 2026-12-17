import React, { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { FileUp, FlaskConical, GitBranch, Sparkles, Upload, Wand2 } from "lucide-react";
import { api } from "../api/client";
import { GoldenStagingGrid } from "../components/GoldenStagingGrid";
import type { DatasetSummary, GoldenItem, JudgeProvider, RunSummaryDTO } from "../types";

type Tab = "docs" | "contexts" | "scratch" | "import" | "refine" | "langsmith";

export const GoldenStudioPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [tab, setTab] = useState<Tab>(searchParams.get("fromRun") ? "refine" : "docs");
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [runs, setRuns] = useState<RunSummaryDTO[]>([]);
  const [staged, setStaged] = useState<GoldenItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Shared Judge config for Synthesizer
  const [provider, setProvider] = useState<JudgeProvider>("openai");
  const [model, setModel] = useState("gpt-4o-mini");
  const [baseUrl, setBaseUrl] = useState("");
  const [includeExpected, setIncludeExpected] = useState(true);
  const [conversational, setConversational] = useState(false);
  const [maxPerContext, setMaxPerContext] = useState(2);

  // Docs tab
  const [docFiles, setDocFiles] = useState<File[]>([]);

  // Contexts tab
  const [contextsText, setContextsText] = useState(
    "Customers can return eligible items within 30 days for a full refund.\nRefunds are processed within 5 business days.\n---\nEnterprise plans include 99.9% uptime SLA and 24/7 priority support."
  );

  // Scratch tab
  const [numGoldens, setNumGoldens] = useState(5);
  const [scenario, setScenario] = useState("Customer asking SaaS billing & support questions");
  const [task, setTask] = useState("Answer concisely using company policy");

  // Direct Import tab
  const [importFormat, setImportFormat] = useState<"json" | "csv" | "deepeval">("json");
  const [importText, setImportText] = useState(
    '[\n  {\n    "question": "How do I reset my API key?",\n    "answer": "Go to Developer Settings -> API Keys -> Rotate.",\n    "chunks": ["Users can rotate API keys inside Developer Settings."]\n  }\n]'
  );
  const [detectedCols, setDetectedCols] = useState<string[]>([]);
  const [colMap, setColMap] = useState<Record<string, string>>({
    input: "",
    expected_output: "",
    actual_output: "",
    context: "",
  });

  // Refine from Run tab
  const [selectedRunId, setSelectedRunId] = useState(searchParams.get("fromRun") || "");
  const [refineMode, setRefineMode] = useState<"improve_existing" | "generate_adversarial">(
    "improve_existing"
  );
  const [variantsPerCase, setVariantsPerCase] = useState(1);

  // Import from LangSmith tab
  const [lsProject, setLsProject] = useState("");
  const [lsLimit, setLsLimit] = useState(20);
  const [lsErrorsOnly, setLsErrorsOnly] = useState(false);
  const [lsFilter, setLsFilter] = useState("");

  useEffect(() => {
    api.listDatasets().then(setDatasets).catch(() => null);
    api
      .listRuns()
      .then((list) => {
        setRuns(list);
        if (!selectedRunId && list[0]) {
          setSelectedRunId(list[0].id);
        }
      })
      .catch(() => null);
  }, []);

  const handleSynthesizeDocs = async (e: React.FormEvent) => {
    e.preventDefault();
    if (docFiles.length === 0) {
      setError("Select one or more .pdf, .txt, .md, or .docx files.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      docFiles.forEach((f) => fd.append("files", f));
      fd.append("include_expected_output", String(includeExpected));
      fd.append("max_goldens_per_context", String(maxPerContext));
      fd.append("judge_provider", provider);
      fd.append("judge_model", model);
      fd.append("conversational", String(conversational));
      if (baseUrl) fd.append("judge_base_url", baseUrl);
      const res = await api.synthesizeFromDocs(fd);
      setStaged((prev) => [...prev, ...res.goldens]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Synthesis failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSynthesizeContexts = async (e: React.FormEvent) => {
    e.preventDefault();
    const blocks = contextsText
      .split(/\n---\n/)
      .map((b) =>
        b
          .split("\n")
          .map((l) => l.trim())
          .filter(Boolean)
      )
      .filter((b) => b.length > 0);
    if (blocks.length === 0) {
      setError("Provide at least one context block.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await api.synthesizeFromContexts({
        contexts: blocks,
        include_expected_output: includeExpected,
        max_goldens_per_context: maxPerContext,
        conversational,
        judge: { provider, model, temperature: 0, base_url: baseUrl || undefined },
      });
      setStaged((prev) => [...prev, ...res.goldens]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Context synthesis failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSynthesizeScratch = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api.synthesizeFromScratch({
        num_goldens: numGoldens,
        scenario: scenario || undefined,
        task: task || undefined,
        include_expected_output: includeExpected,
        conversational,
        judge: { provider, model, temperature: 0, base_url: baseUrl || undefined },
      });
      setStaged((prev) => [...prev, ...res.goldens]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scratch synthesis failed");
    } finally {
      setBusy(false);
    }
  };

  const handleImportPreview = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const cleanMap = Object.fromEntries(
        Object.entries(colMap).filter(([, v]) => v.trim() !== "")
      );
      const res = await api.importPreview({
        content: importText,
        format: importFormat,
        column_mapping: cleanMap,
      });
      setDetectedCols(res.detected_columns);
      setStaged((prev) => [...prev, ...res.goldens]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import parsing failed");
    } finally {
      setBusy(false);
    }
  };

  const handleImportFileUpload = async (file: File) => {
    setBusy(true);
    setError(null);
    try {
      const text = await file.text();
      setImportText(text);
      const fmt = file.name.toLowerCase().endsWith(".csv") ? "csv" : "json";
      setImportFormat(fmt);
      const res = await api.importFile(file, fmt);
      setDetectedCols(res.detected_columns);
      setStaged((prev) => [...prev, ...res.goldens]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "File import failed");
    } finally {
      setBusy(false);
    }
  };

  const handleRefineFromRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRunId) {
      setError("Select an evaluation run first.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await api.refineFromRun({
        run_id: selectedRunId,
        mode: refineMode,
        variants_per_case: variantsPerCase,
        judge: { provider, model, temperature: 0, base_url: baseUrl || undefined },
      });
      setStaged((prev) => [...prev, ...res.goldens]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Run refinement failed");
    } finally {
      setBusy(false);
    }
  };

  const handleImportLangSmith = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api.importFromLangSmith({
        project_name: lsProject.trim() || undefined,
        limit: lsLimit,
        errors_only: lsErrorsOnly,
        filter_query: lsFilter.trim() || undefined,
      });
      setStaged((prev) => [...prev, ...res.goldens]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "LangSmith import failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-100 flex items-center gap-2">
          <Sparkles className="w-6 h-6 text-indigo-400" />
          Golden Studio
        </h1>
        <p className="text-sm text-slate-400">
          Synthesize DeepEval Goldens from docs, contexts, or scratch — or directly import JSON / CSV
          data, curate them in staging, and save to a Dataset.
        </p>
      </div>

      {/* Mode Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
        {[
          { id: "docs", label: "Synthesize from Docs", icon: FileUp },
          { id: "contexts", label: "Synthesize from Contexts", icon: Wand2 },
          { id: "scratch", label: "Synthesize from Scratch", icon: Sparkles },
          { id: "import", label: "Direct Import (JSON / CSV)", icon: Upload },
          { id: "refine", label: "Improve From Run", icon: FlaskConical },
          { id: "langsmith", label: "Import From LangSmith", icon: GitBranch },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id as Tab)}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-medium transition-colors ${
              tab === id
                ? "bg-indigo-600 text-white"
                : "bg-slate-900 text-slate-400 hover:text-slate-100 border border-slate-800"
            }`}
          >
            <Icon className="w-3.5 h-3.5" />
            {label}
          </button>
        ))}
      </div>

      {/* Synthesizer Judge Bar (shown for synthesis & AI refinement tabs) */}
      {tab !== "import" && tab !== "langsmith" && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Synthesizer Provider</label>
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value as JudgeProvider)}
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs"
            >
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="gemini">Google Gemini</option>
              <option value="azure_openai">Azure OpenAI</option>
              <option value="ollama">Ollama</option>
              <option value="openai_compatible">OpenAI-Compatible</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Model</label>
            <input
              type="text"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs font-mono"
            />
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Base URL (optional)</label>
            <input
              type="text"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder="http://localhost:11434"
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs font-mono"
            />
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Max Goldens / Context</label>
            <input
              type="number"
              min={1}
              max={10}
              value={maxPerContext}
              onChange={(e) => setMaxPerContext(Number(e.target.value))}
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs"
            />
          </div>
          <div className="flex flex-col gap-1.5 justify-end pb-1">
            <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={includeExpected}
                onChange={(e) => setIncludeExpected(e.target.checked)}
                className="rounded border-slate-700 bg-slate-950"
              />
              Generate expected output
            </label>
            <label className="inline-flex items-center gap-2 text-xs text-indigo-300 cursor-pointer">
              <input
                type="checkbox"
                checked={conversational}
                onChange={(e) => setConversational(e.target.checked)}
                className="rounded border-slate-700 bg-slate-950"
              />
              Multi-turn (Conversational)
            </label>
          </div>
        </div>
      )}

      {/* Tab Content */}
      {tab === "docs" && (
        <form
          onSubmit={handleSynthesizeDocs}
          className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4"
        >
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-2">
              Upload Knowledge Documents (.pdf, .txt, .md, .docx)
            </label>
            <input
              type="file"
              multiple
              accept=".pdf,.txt,.md,.markdown,.mdx,.docx"
              onChange={(e) => setDocFiles(Array.from(e.target.files || []))}
              className="block w-full text-xs text-slate-300 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-indigo-600 file:text-white hover:file:bg-indigo-500"
            />
            {docFiles.length > 0 && (
              <div className="mt-2 text-xs text-slate-400">
                Selected: {docFiles.map((f) => f.name).join(", ")}
              </div>
            )}
          </div>
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold text-white"
          >
            {busy ? "Synthesizing Goldens..." : "Generate Goldens from Documents"}
          </button>
        </form>
      )}

      {tab === "contexts" && (
        <form
          onSubmit={handleSynthesizeContexts}
          className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4"
        >
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">
              Context Groups (separate groups with a line containing <code>---</code>, one chunk per line)
            </label>
            <textarea
              rows={6}
              value={contextsText}
              onChange={(e) => setContextsText(e.target.value)}
              className="w-full rounded-lg bg-slate-950 border border-slate-800 p-3 text-xs font-mono text-slate-200"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold text-white"
          >
            {busy ? "Synthesizing Goldens..." : "Generate Goldens from Contexts"}
          </button>
        </form>
      )}

      {tab === "scratch" && (
        <form
          onSubmit={handleSynthesizeScratch}
          className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4"
        >
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Number of Goldens
              </label>
              <input
                type="number"
                min={1}
                max={50}
                value={numGoldens}
                onChange={(e) => setNumGoldens(Number(e.target.value))}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Scenario</label>
              <input
                type="text"
                value={scenario}
                onChange={(e) => setScenario(e.target.value)}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Task</label>
              <input
                type="text"
                value={task}
                onChange={(e) => setTask(e.target.value)}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
              />
            </div>
          </div>
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold text-white"
          >
            {busy ? "Synthesizing Goldens..." : "Generate Goldens from Scratch"}
          </button>
        </form>
      )}

      {tab === "import" && (
        <form
          onSubmit={handleImportPreview}
          className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <label className="text-xs font-medium text-slate-300">Format:</label>
              <select
                value={importFormat}
                onChange={(e) => setImportFormat(e.target.value as "json" | "csv" | "deepeval")}
                className="rounded-lg bg-slate-950 border border-slate-800 px-3 py-1.5 text-xs"
              >
                <option value="json">JSON Array</option>
                <option value="csv">CSV</option>
                <option value="deepeval">DeepEval EvaluationDataset JSON</option>
              </select>
            </div>
            <label className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 cursor-pointer">
              <Upload className="w-3.5 h-3.5" />
              Import .json / .csv File
              <input
                type="file"
                accept=".json,.csv"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) handleImportFileUpload(file);
                }}
              />
            </label>
          </div>

          <textarea
            rows={7}
            value={importText}
            onChange={(e) => setImportText(e.target.value)}
            className="w-full rounded-lg bg-slate-950 border border-slate-800 p-3 text-xs font-mono text-slate-200"
            placeholder="Paste JSON array, CSV rows, or DeepEval EvaluationDataset JSON..."
          />

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {(["input", "expected_output", "actual_output", "context"] as const).map((field) => (
              <div key={field}>
                <label className="block text-[11px] text-slate-400 mb-1">
                  Map <code>{field}</code> ← source key
                </label>
                <input
                  type="text"
                  value={colMap[field] || ""}
                  onChange={(e) => setColMap({ ...colMap, [field]: e.target.value })}
                  placeholder={detectedCols.length ? detectedCols.join(", ") : "auto-detect"}
                  className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs font-mono"
                />
              </div>
            ))}
          </div>

          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold text-white"
          >
            {busy ? "Parsing..." : "Parse & Stage Goldens"}
          </button>
        </form>
      )}

      {tab === "refine" && (
        <form
          onSubmit={handleRefineFromRun}
          className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4"
        >
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Source Evaluation Run
              </label>
              <select
                value={selectedRunId}
                onChange={(e) => setSelectedRunId(e.target.value)}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
              >
                <option value="">-- Select Run --</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.run_name} ({(r.pass_rate * 100).toFixed(0)}%, {r.total_cases} cases)
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Feedback Mode
              </label>
              <select
                value={refineMode}
                onChange={(e) =>
                  setRefineMode(e.target.value as "improve_existing" | "generate_adversarial")
                }
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
              >
                <option value="improve_existing">
                  Propose Improved Goldens (from failures/reasons)
                </option>
                <option value="generate_adversarial">
                  Generate Adversarial Variants (target failure modes)
                </option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Variants per Failed Case
              </label>
              <input
                type="number"
                min={1}
                max={5}
                value={variantsPerCase}
                disabled={refineMode === "improve_existing"}
                onChange={(e) => setVariantsPerCase(Number(e.target.value))}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs disabled:opacity-50"
              />
            </div>
          </div>
          <p className="text-xs text-slate-400">
            Uses the Judge model above to analyze failed or flagged cases from the selected run and
            stage improved/adversarial Goldens below for human curation.
          </p>
          <button
            type="submit"
            disabled={busy || !selectedRunId}
            className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold text-white"
          >
            {busy ? "Analyzing Run..." : "Generate Feedback Goldens"}
          </button>
        </form>
      )}

      {tab === "langsmith" && (
        <form
          onSubmit={handleImportLangSmith}
          className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4"
        >
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                LangSmith Project (optional)
              </label>
              <input
                type="text"
                value={lsProject}
                onChange={(e) => setLsProject(e.target.value)}
                placeholder="Default from .env"
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs font-mono"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Max Traces
              </label>
              <input
                type="number"
                min={1}
                max={100}
                value={lsLimit}
                onChange={(e) => setLsLimit(Number(e.target.value))}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
              />
            </div>
            <div className="flex items-end pb-2">
              <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={lsErrorsOnly}
                  onChange={(e) => setLsErrorsOnly(e.target.checked)}
                  className="rounded border-slate-700 bg-slate-950"
                />
                Errored runs only
              </label>
            </div>
            <div className="md:col-span-3">
              <label className="block text-xs font-medium text-slate-300 mb-1">
                LangSmith Filter Query (optional, e.g. <code>has(tags, "prod")</code>)
              </label>
              <input
                type="text"
                value={lsFilter}
                onChange={(e) => setLsFilter(e.target.value)}
                placeholder='Leave blank to fetch latest root runs...'
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs font-mono"
              />
            </div>
          </div>
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold text-white"
          >
            {busy ? "Fetching Traces..." : "Pull Traces into Staging Grid"}
          </button>
        </form>
      )}

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      <GoldenStagingGrid
        goldens={staged}
        datasets={datasets}
        onChange={setStaged}
        onSaved={(id) => {
          api.listDatasets().then(setDatasets).catch(() => null);
          setTimeout(() => navigate(`/datasets?selected=${encodeURIComponent(id)}`), 600);
        }}
      />
    </div>
  );
};
