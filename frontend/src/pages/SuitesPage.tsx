import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Play, Plus, Save, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type {
  DatasetSummary,
  JudgeProvider,
  MetricCatalogItem,
  MetricConfig,
  MetricType,
  SuiteSummary,
  TargetType,
} from "../types";

export const SuitesPage: React.FC = () => {
  const navigate = useNavigate();
  const [suites, setSuites] = useState<SuiteSummary[]>([]);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [catalog, setCatalog] = useState<MetricCatalogItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // Form state
  const [name, setName] = useState("New Evaluation Suite");
  const [description, setDescription] = useState("");
  const [datasetId, setDatasetId] = useState("");
  const [targetType, setTargetType] = useState<TargetType>("static");
  const [httpUrl, setHttpUrl] = useState("http://localhost:8001/chat");
  const [httpInputField, setHttpInputField] = useState("input");
  const [httpOutputPath, setHttpOutputPath] = useState("actual_output");
  const [httpContextPath, setHttpContextPath] = useState("retrieval_context");
  const [httpToolsPath, setHttpToolsPath] = useState("tools_called");
  const [callableRef, setCallableRef] = useState("examples/sample_rag_app.py:answer_query");
  const [judgeProvider, setJudgeProvider] = useState<JudgeProvider>("openai");
  const [judgeModel, setJudgeModel] = useState("gpt-4o-mini");
  const [judgeBaseUrl, setJudgeBaseUrl] = useState("");
  const [judgeDeploymentName, setJudgeDeploymentName] = useState("");
  const [concurrency, setConcurrency] = useState(4);
  const [langsmithEnabled, setLangsmithEnabled] = useState(true);
  const [langsmithProject, setLangsmithProject] = useState("");
  const [metrics, setMetrics] = useState<MetricConfig[]>([
    {
      id: "m_rel",
      type: "answer_relevancy",
      threshold: 0.7,
      include_reason: true,
      strict_mode: false,
    },
  ]);

  const [saving, setSaving] = useState(false);
  const [running, setRunning] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    const [sList, dList, pInfo] = await Promise.all([
      api.listSuites(),
      api.listDatasets(),
      api.getProviders(),
    ]);
    setSuites(sList);
    setDatasets(dList);
    setCatalog(pInfo.metrics_catalog);
    if (!datasetId && dList[0]) setDatasetId(dList[0].id);
  };

  useEffect(() => {
    loadAll().catch(() => null);
  }, []);

  const loadSuiteIntoForm = async (id: string) => {
    setError(null);
    setNotice(null);
    const s = await api.getSuite(id);
    setSelectedId(s.id);
    setName(s.name);
    setDescription(s.description);
    setDatasetId(s.dataset_id);
    setTargetType(s.target.type);
    setHttpUrl(s.target.url || "http://localhost:8001/chat");
    setHttpInputField(s.target.input_field || "input");
    setHttpOutputPath(s.target.actual_output_path || "actual_output");
    setHttpContextPath(s.target.retrieval_context_path || "retrieval_context");
    setHttpToolsPath(s.target.tools_called_path || "tools_called");
    setCallableRef(s.target.callable_ref || "");
    setJudgeProvider(s.judge.provider);
    setJudgeModel(s.judge.model);
    setJudgeBaseUrl(s.judge.base_url || "");
    setJudgeDeploymentName(s.judge.deployment_name || "");
    setConcurrency(s.concurrency);
    setLangsmithEnabled(s.langsmith_enabled);
    setLangsmithProject(s.langsmith_project || "");
    setMetrics(s.metrics);
  };

  const resetForm = () => {
    setSelectedId(null);
    setName("New Evaluation Suite");
    setDescription("");
    setTargetType("static");
    setMetrics([
      {
        id: Math.random().toString(36).slice(2, 8),
        type: "answer_relevancy",
        threshold: 0.7,
        include_reason: true,
        strict_mode: false,
      },
    ]);
    setNotice(null);
    setError(null);
  };

  const addMetric = (type: MetricType) => {
    const base: MetricConfig = {
      id: Math.random().toString(36).slice(2, 8),
      type,
      threshold: 0.7,
      include_reason: true,
      strict_mode: false,
    };
    if (type === "g_eval") {
      base.name = "Correctness";
      base.criteria = "Determine whether actual_output accurately answers input based on expected_output.";
      base.evaluation_params = ["input", "actual_output", "expected_output"];
    } else if (type === "conversational_g_eval") {
      base.name = "Conversation Quality";
      base.criteria = "Evaluate whether the assistant resolved the scenario helpfully across turns.";
      base.evaluation_params = ["role", "content", "scenario", "expected_outcome"];
    }
    setMetrics((prev) => [...prev, base]);
  };

  const updateMetric = (idx: number, patch: Partial<MetricConfig>) => {
    const next = [...metrics];
    next[idx] = { ...next[idx], ...patch };
    setMetrics(next);
  };

  const handleSave = async (): Promise<string | null> => {
    setError(null);
    setNotice(null);
    if (!datasetId) {
      setError("Select a Dataset first.");
      return null;
    }
    setSaving(true);
    try {
      const target =
        targetType === "http"
          ? {
              type: "http" as const,
              url: httpUrl,
              method: "POST" as const,
              input_field: httpInputField,
              actual_output_path: httpOutputPath,
              retrieval_context_path: httpContextPath || null,
              tools_called_path: httpToolsPath || null,
            }
          : targetType === "python_callable"
          ? { type: "python_callable" as const, callable_ref: callableRef }
          : { type: "static" as const };

      const saved = await api.saveSuite({
        id: selectedId || undefined,
        name,
        description,
        dataset_id: datasetId,
        target,
        judge: {
          provider: judgeProvider,
          model: judgeModel,
          temperature: 0,
          base_url: judgeBaseUrl || undefined,
          deployment_name: judgeDeploymentName || undefined,
        },
        metrics,
        concurrency,
        langsmith_enabled: langsmithEnabled,
        langsmith_project: langsmithProject || undefined,
        tags: [],
      });
      setSelectedId(saved.id);
      setNotice(`Suite '${saved.id}' saved to suites/${saved.id}.yaml.`);
      const sList = await api.listSuites();
      setSuites(sList);
      return saved.id;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save suite");
      return null;
    } finally {
      setSaving(false);
    }
  };

  const handleSaveAndRun = async () => {
    setRunning(true);
    try {
      const id = await handleSave();
      if (!id) return;
      const triggered = await api.triggerRun({ suite_id: id });
      navigate(`/runs/${triggered.run_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to launch run");
    } finally {
      setRunning(false);
    }
  };

  const handleDelete = async (id: string) => {
    await api.deleteSuite(id);
    if (selectedId === id) resetForm();
    const sList = await api.listSuites();
    setSuites(sList);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">Suites & Metrics</h1>
          <p className="text-sm text-slate-400">
            Configure Target Adapters, DeepEval metrics, custom G-Eval rubrics, and LangSmith tracing.
          </p>
        </div>
        <button
          type="button"
          onClick={resetForm}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium border border-slate-700"
        >
          <Plus className="w-4 h-4" /> New Suite
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-4 space-y-2">
          {suites.map((s) => (
            <div
              key={s.id}
              className={`rounded-xl border p-3.5 transition-colors flex items-start justify-between gap-2 ${
                selectedId === s.id
                  ? "border-indigo-500/60 bg-indigo-500/10"
                  : "border-slate-800 bg-slate-900/50 hover:border-slate-700"
              }`}
            >
              <button
                type="button"
                onClick={() => loadSuiteIntoForm(s.id)}
                className="text-left flex-1 min-w-0"
              >
                <div className="font-semibold text-sm text-slate-100 truncate">{s.name}</div>
                <div className="text-xs text-slate-400 font-mono mt-0.5 truncate">
                  {s.dataset_id} · {s.target_type} · {s.metric_count} metrics
                </div>
                <div className="text-[11px] text-slate-500 mt-1">
                  Judge: {s.judge_provider}:{s.judge_model}
                </div>
              </button>
              <button
                type="button"
                onClick={() => handleDelete(s.id)}
                className="p-1 text-slate-500 hover:text-rose-400"
                title="Delete suite"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>

        <div className="lg:col-span-8 rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Suite Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Dataset</label>
              <select
                value={datasetId}
                onChange={(e) => setDatasetId(e.target.value)}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
              >
                <option value="">-- Select Dataset --</option>
                {datasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.golden_count} goldens)
                  </option>
                ))}
              </select>
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs text-slate-400 mb-1">Description</label>
              <input
                type="text"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
                placeholder="What this evaluation suite checks..."
              />
            </div>
          </div>

          {/* Target Adapter */}
          <div className="border-t border-slate-800 pt-4 space-y-3">
            <h3 className="text-sm font-semibold text-slate-200">Target Adapter (System Under Test)</h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Adapter Type</label>
                <select
                  value={targetType}
                  onChange={(e) => setTargetType(e.target.value as TargetType)}
                  className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
                >
                  <option value="static">Static (use Golden actual_output)</option>
                  <option value="python_callable">Python Callable / LangChain Runnable</option>
                  <option value="http">HTTP / REST Endpoint</option>
                </select>
              </div>
              {targetType === "python_callable" && (
                <div className="md:col-span-2">
                  <label className="block text-xs text-slate-400 mb-1">
                    Callable Ref (<code>file.py:func</code> or <code>module.path:func</code>)
                  </label>
                  <input
                    type="text"
                    value={callableRef}
                    onChange={(e) => setCallableRef(e.target.value)}
                    className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs font-mono"
                  />
                </div>
              )}
              {targetType === "http" && (
                <>
                  <div className="md:col-span-2">
                    <label className="block text-xs text-slate-400 mb-1">Endpoint URL</label>
                    <input
                      type="text"
                      value={httpUrl}
                      onChange={(e) => setHttpUrl(e.target.value)}
                      className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Request Input Key</label>
                    <input
                      type="text"
                      value={httpInputField}
                      onChange={(e) => setHttpInputField(e.target.value)}
                      className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Response Output Path</label>
                    <input
                      type="text"
                      value={httpOutputPath}
                      onChange={(e) => setHttpOutputPath(e.target.value)}
                      className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Response Context Path</label>
                    <input
                      type="text"
                      value={httpContextPath}
                      onChange={(e) => setHttpContextPath(e.target.value)}
                      className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Response Tools Path</label>
                    <input
                      type="text"
                      value={httpToolsPath}
                      onChange={(e) => setHttpToolsPath(e.target.value)}
                      className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs font-mono"
                    />
                  </div>
                </>
              )}
            </div>
          </div>

          {/* Judge & LangSmith */}
          <div className="border-t border-slate-800 pt-4 space-y-3">
            <h3 className="text-sm font-semibold text-slate-200">Judge Model & LangSmith Tracing</h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Judge Provider</label>
                <select
                  value={judgeProvider}
                  onChange={(e) => setJudgeProvider(e.target.value as JudgeProvider)}
                  className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-2 text-xs"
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
                <label className="block text-xs text-slate-400 mb-1">Judge Model</label>
                <input
                  type="text"
                  value={judgeModel}
                  onChange={(e) => setJudgeModel(e.target.value)}
                  className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-2 text-xs font-mono"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Concurrency</label>
                <input
                  type="number"
                  min={1}
                  max={32}
                  value={concurrency}
                  onChange={(e) => setConcurrency(Number(e.target.value))}
                  className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">LangSmith Project (opt)</label>
                <input
                  type="text"
                  value={langsmithProject}
                  onChange={(e) => setLangsmithProject(e.target.value)}
                  placeholder="Default from .env"
                  className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-2 text-xs font-mono"
                />
              </div>
              {(judgeProvider === "ollama" || judgeProvider === "openai_compatible") && (
                <div className="sm:col-span-2">
                  <label className="block text-xs text-slate-400 mb-1">
                    Judge Base URL {judgeProvider === "openai_compatible" ? "*" : "(optional)"}
                  </label>
                  <input
                    type="text"
                    value={judgeBaseUrl}
                    onChange={(e) => setJudgeBaseUrl(e.target.value)}
                    placeholder={
                      judgeProvider === "ollama"
                        ? "http://localhost:11434"
                        : "https://api.example.com/v1"
                    }
                    className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-2 text-xs font-mono"
                  />
                </div>
              )}
              {judgeProvider === "azure_openai" && (
                <div className="sm:col-span-2">
                  <label className="block text-xs text-slate-400 mb-1">
                    Azure Deployment Name
                  </label>
                  <input
                    type="text"
                    value={judgeDeploymentName}
                    onChange={(e) => setJudgeDeploymentName(e.target.value)}
                    placeholder="gpt-4o-mini-deployment"
                    className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-2 text-xs font-mono"
                  />
                </div>
              )}
            </div>
            <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={langsmithEnabled}
                onChange={(e) => setLangsmithEnabled(e.target.checked)}
                className="rounded border-slate-700 bg-slate-950"
              />
              Enable LangSmith Tracing & Post DeepEval Scores as Feedback
            </label>
          </div>

          {/* Metrics Builder */}
          <div className="border-t border-slate-800 pt-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-200">
                DeepEval Metrics ({metrics.length})
              </h3>
              <select
                value=""
                onChange={(e) => {
                  if (e.target.value) addMetric(e.target.value as MetricType);
                }}
                className="rounded-lg bg-slate-950 border border-slate-800 px-3 py-1.5 text-xs text-indigo-300"
              >
                <option value="">+ Add DeepEval Metric...</option>
                {catalog.map((m) => (
                  <option key={m.type} value={m.type}>
                    [{m.category}] {m.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-2.5">
              {metrics.map((m, idx) => (
                <div
                  key={m.id}
                  className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 text-xs font-mono">
                        {m.type}
                      </span>
                      {(m.type === "g_eval" || m.type === "conversational_g_eval") && (
                        <input
                          type="text"
                          value={m.name || ""}
                          onChange={(e) => updateMetric(idx, { name: e.target.value })}
                          placeholder="Metric Name"
                          className="rounded bg-slate-900 border border-slate-800 px-2 py-1 text-xs"
                        />
                      )}
                    </div>
                    <div className="flex items-center gap-3">
                      <label className="text-xs text-slate-400 flex items-center gap-1.5">
                        Threshold
                        <input
                          type="number"
                          step={0.05}
                          min={0}
                          max={1}
                          value={m.threshold}
                          onChange={(e) =>
                            updateMetric(idx, { threshold: Number(e.target.value) })
                          }
                          className="w-16 rounded bg-slate-900 border border-slate-800 px-2 py-1 text-xs font-mono"
                        />
                      </label>
                      <button
                        type="button"
                        onClick={() => setMetrics(metrics.filter((_, i) => i !== idx))}
                        className="text-slate-500 hover:text-rose-400"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                  {(m.type === "g_eval" || m.type === "conversational_g_eval") && (
                    <div className="space-y-2">
                      <div>
                        <label className="block text-[11px] text-slate-400 mb-1">
                          {m.type === "conversational_g_eval"
                            ? "Conversational G-Eval Rubric Criteria"
                            : "G-Eval Rubric Criteria"}
                        </label>
                        <textarea
                          rows={2}
                          value={m.criteria || ""}
                          onChange={(e) =>
                            updateMetric(idx, { criteria: e.target.value, evaluation_steps: null })
                          }
                          className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs"
                          placeholder="Describe evaluation criteria in plain English..."
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] text-slate-400 mb-1">
                          Evaluation Params (comma-separated)
                        </label>
                        <input
                          type="text"
                          value={(m.evaluation_params || []).join(", ")}
                          onChange={(e) =>
                            updateMetric(idx, {
                              evaluation_params: e.target.value
                                .split(",")
                                .map((s) => s.trim())
                                .filter(Boolean),
                            })
                          }
                          placeholder={
                            m.type === "conversational_g_eval"
                              ? "role, content, scenario, expected_outcome"
                              : "input, actual_output, expected_output, tools_called"
                          }
                          className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs font-mono"
                        />
                      </div>
                    </div>
                  )}
                  {m.type === "task_completion" && (
                    <div>
                      <label className="block text-[11px] text-slate-400 mb-1">
                        Target Task Description (optional — inferred from trace if omitted)
                      </label>
                      <input
                        type="text"
                        value={m.task || ""}
                        onChange={(e) => updateMetric(idx, { task: e.target.value || null })}
                        className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs"
                        placeholder="e.g. Look up order status and process refund if eligible"
                      />
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          {error && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}
          {notice && (
            <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
              {notice}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={handleSave}
              disabled={saving}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-100"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? "Saving..." : "Save Suite YAML"}
            </button>
            <button
              type="button"
              onClick={handleSaveAndRun}
              disabled={running || saving}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white"
            >
              <Play className="w-3.5 h-3.5" />
              {running ? "Starting Run..." : "Save & Run Suite"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
