import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Database, FlaskConical, Layers, Play, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { DatasetSummary, RunSummaryDTO, SuiteSummary } from "../types";

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [suites, setSuites] = useState<SuiteSummary[]>([]);
  const [runs, setRuns] = useState<RunSummaryDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [launchingSuiteId, setLaunchingSuiteId] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.listDatasets(), api.listSuites(), api.listRuns()])
      .then(([d, s, r]) => {
        setDatasets(d);
        setSuites(s);
        setRuns(r);
      })
      .finally(() => setLoading(false));
  }, []);

  const completedRuns = runs.filter((r) => r.status === "completed");
  const avgPassRate =
    completedRuns.length > 0
      ? completedRuns.reduce((acc, r) => acc + r.pass_rate, 0) / completedRuns.length
      : 0;
  const totalGoldens = datasets.reduce((acc, d) => acc + d.golden_count, 0);

  const handleQuickRun = async (suiteId: string) => {
    setLaunchingSuiteId(suiteId);
    setRunError(null);
    try {
      const res = await api.triggerRun({ suite_id: suiteId });
      navigate(`/runs/${res.run_id}`);
    } catch (err) {
      setRunError(err instanceof Error ? err.message : "Failed to launch suite run");
    } finally {
      setLaunchingSuiteId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">Overview</h1>
          <p className="text-sm text-slate-400">
            DeepEval evaluation suites, Golden datasets, and LangSmith trace runs.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Link
            to="/golden-studio"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-100"
          >
            <Sparkles className="w-4 h-4 text-indigo-400" />
            Golden Studio
          </Link>
          <Link
            to="/suites"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white"
          >
            <Layers className="w-4 h-4" />
            New Suite
          </Link>
        </div>
      </div>

      {runError && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
          {runError}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Datasets / Goldens</span>
            <Database className="w-4 h-4 text-indigo-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-100">
            {datasets.length}{" "}
            <span className="text-sm font-normal text-slate-400">({totalGoldens} goldens)</span>
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Evaluation Suites</span>
            <Layers className="w-4 h-4 text-sky-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-100">{suites.length}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Total Runs</span>
            <FlaskConical className="w-4 h-4 text-amber-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-100">{runs.length}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Avg Pass Rate</span>
            <span className="text-[11px] text-emerald-400 font-mono">
              {completedRuns.length} completed
            </span>
          </div>
          <div className="mt-2 text-2xl font-bold text-emerald-300">
            {(avgPassRate * 100).toFixed(1)}%
          </div>
        </div>
      </div>

      {/* Pass rate trend bars */}
      {completedRuns.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-200">Recent Pass Rate Trend</h2>
            <Link to="/compare" className="text-xs text-indigo-400 hover:underline">
              Compare runs →
            </Link>
          </div>
          <div className="flex items-end gap-2 h-24">
            {completedRuns
              .slice(0, 14)
              .reverse()
              .map((run) => {
                const pct = Math.round(run.pass_rate * 100);
                return (
                  <Link
                    key={run.id}
                    to={`/runs/${run.id}`}
                    title={`${run.run_name}: ${pct}%`}
                    className="flex-1 flex flex-col items-center gap-1 group"
                  >
                    <div className="w-full bg-slate-800/70 rounded-t h-20 flex items-end overflow-hidden">
                      <div
                        className={`w-full rounded-t transition-all group-hover:opacity-80 ${
                          pct >= 80
                            ? "bg-emerald-500/80"
                            : pct >= 50
                            ? "bg-amber-500/80"
                            : "bg-rose-500/80"
                        }`}
                        style={{ height: `${Math.max(pct, 6)}%` }}
                      />
                    </div>
                    <span className="text-[10px] font-mono text-slate-500">{pct}%</span>
                  </Link>
                );
              })}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">Quick Launch Suites</h2>
            <Link to="/suites" className="text-xs text-indigo-400 hover:underline">
              Manage suites
            </Link>
          </div>
          {loading ? (
            <div className="text-xs text-slate-500">Loading...</div>
          ) : suites.length === 0 ? (
            <div className="text-xs text-slate-500">No suites found in suites/.</div>
          ) : (
            <div className="space-y-2">
              {suites.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-slate-100 truncate">{s.name}</div>
                    <div className="text-xs text-slate-400 font-mono">
                      {s.dataset_id} · {s.target_type} · {s.judge_provider}:{s.judge_model} ·{" "}
                      {s.metric_count} metrics
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleQuickRun(s.id)}
                    disabled={launchingSuiteId === s.id}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-medium text-white shrink-0"
                  >
                    <Play className="w-3.5 h-3.5" />
                    {launchingSuiteId === s.id ? "Starting..." : "Run"}
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">Recent Evaluation Runs</h2>
            <Link to="/runs" className="text-xs text-indigo-400 hover:underline">
              All runs
            </Link>
          </div>
          {loading ? (
            <div className="text-xs text-slate-500">Loading...</div>
          ) : runs.length === 0 ? (
            <div className="text-xs text-slate-500">
              No runs yet. Click Run on a suite to execute DeepEval + LangSmith tracing.
            </div>
          ) : (
            <div className="space-y-2">
              {runs.slice(0, 6).map((r) => (
                <Link
                  key={r.id}
                  to={`/runs/${r.id}`}
                  className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 hover:border-slate-700 px-3.5 py-2.5 transition-colors"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-slate-100 truncate">
                        {r.run_name}
                      </span>
                      <StatusBadge status={r.status} />
                    </div>
                    <div className="text-xs text-slate-400 mt-0.5">
                      {r.passed_cases}/{r.total_cases} passed ·{" "}
                      {(r.pass_rate * 100).toFixed(0)}%
                    </div>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-500 shrink-0" />
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
