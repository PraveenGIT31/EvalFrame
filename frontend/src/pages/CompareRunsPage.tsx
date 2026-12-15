import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { RunCompareDTO, RunSummaryDTO } from "../types";

export const CompareRunsPage: React.FC = () => {
  const [runs, setRuns] = useState<RunSummaryDTO[]>([]);
  const [baselineId, setBaselineId] = useState("");
  const [candidateId, setCandidateId] = useState("");
  const [diff, setDiff] = useState<RunCompareDTO | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listRuns().then((list) => {
      setRuns(list);
      if (list.length >= 2) {
        setBaselineId(list[1].id);
        setCandidateId(list[0].id);
      } else if (list.length === 1) {
        setBaselineId(list[0].id);
        setCandidateId(list[0].id);
      }
    });
  }, []);

  useEffect(() => {
    if (!baselineId || !candidateId) return;
    setError(null);
    api
      .compareRuns(baselineId, candidateId)
      .then(setDiff)
      .catch((err) => setError(err instanceof Error ? err.message : "Compare failed"));
  }, [baselineId, candidateId]);

  const formatDelta = (val: number) => {
    const pct = (val * 100).toFixed(1);
    return val > 0 ? `+${pct}%` : `${pct}%`;
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-100">Compare Runs</h1>
        <p className="text-sm text-slate-400">
          Side-by-side comparison of Baseline vs Candidate runs to catch regressions and verify gains.
        </p>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label className="block text-xs text-slate-400 mb-1">Baseline Run</label>
          <select
            value={baselineId}
            onChange={(e) => setBaselineId(e.target.value)}
            className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
          >
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                {r.run_name} ({r.id.slice(0, 8)}) — {(r.pass_rate * 100).toFixed(0)}%
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">Candidate Run</label>
          <select
            value={candidateId}
            onChange={(e) => setCandidateId(e.target.value)}
            className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
          >
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                {r.run_name} ({r.id.slice(0, 8)}) — {(r.pass_rate * 100).toFixed(0)}%
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {diff && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="text-xs text-slate-400">Pass Rate Delta</div>
              <div
                className={`mt-1 text-2xl font-bold font-mono ${
                  diff.overall_pass_rate_delta > 0
                    ? "text-emerald-300"
                    : diff.overall_pass_rate_delta < 0
                    ? "text-rose-300"
                    : "text-slate-200"
                }`}
              >
                {formatDelta(diff.overall_pass_rate_delta)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="text-xs text-slate-400">Regressions</div>
              <div className="mt-1 text-2xl font-bold text-rose-300">{diff.regressions}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="text-xs text-slate-400">Improvements</div>
              <div className="mt-1 text-2xl font-bold text-emerald-300">{diff.improvements}</div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-950/60 text-slate-400">
                <tr>
                  <th className="px-4 py-3">Golden</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Metric Deltas</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {diff.cases.map((c) => (
                  <tr key={c.golden_id} className="hover:bg-slate-900/40">
                    <td className="px-4 py-3 max-w-md">
                      <div className="font-mono text-[11px] text-slate-500">{c.golden_id}</div>
                      <div className="text-slate-200 truncate">{c.input}</div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={c.status} />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-2">
                        {Object.entries(c.metric_deltas).map(([name, d]) => (
                          <span
                            key={name}
                            className="px-2 py-0.5 rounded bg-slate-950 border border-slate-800 font-mono text-[11px]"
                          >
                            {name}: {d.baseline ?? "-"} → {d.candidate ?? "-"}{" "}
                            {d.delta !== null && (
                              <span
                                className={
                                  d.delta > 0
                                    ? "text-emerald-300"
                                    : d.delta < 0
                                    ? "text-rose-300"
                                    : "text-slate-500"
                                }
                              >
                                ({d.delta >= 0 ? `+${d.delta}` : d.delta})
                              </span>
                            )}
                          </span>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
