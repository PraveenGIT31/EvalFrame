import React, { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowUpRight,
  Check,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { CaseResultDTO, RunDetailDTO, RunSummaryDTO } from "../types";

export const RunInspectorPage: React.FC = () => {
  const { runId } = useParams();
  const navigate = useNavigate();
  const [runs, setRuns] = useState<RunSummaryDTO[]>([]);
  const [detail, setDetail] = useState<RunDetailDTO | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [refineOpen, setRefineOpen] = useState<Record<string, boolean>>({});
  const [refineDrafts, setRefineDrafts] = useState<
    Record<string, { expected_output: string; contextText: string; comments: string }>
  >({});
  const [feedbackNotice, setFeedbackNotice] = useState<Record<string, string>>({});
  const [feedbackBusy, setFeedbackBusy] = useState<Record<string, boolean>>({});

  useEffect(() => {
    api.listRuns().then((list) => {
      setRuns(list);
      if (!runId && list[0]) {
        navigate(`/runs/${list[0].id}`, { replace: true });
      }
    });
  }, [runId, navigate]);

  useEffect(() => {
    if (!runId) return;
    let es: EventSource | null = null;
    let cancelled = false;

    api
      .getRun(runId)
      .then((initial) => {
        if (cancelled) return;
        setDetail(initial);
        if (initial.status === "running" || initial.status === "pending") {
          es = new EventSource(api.streamRunUrl(runId));
          es.onmessage = (ev) => {
            try {
              const payload = JSON.parse(ev.data);
              if (payload.type === "snapshot" && payload.run) {
                setDetail(payload.run);
              } else if (payload.type === "case_completed" && payload.case) {
                const newCase: CaseResultDTO = payload.case;
                setDetail((prev) => {
                  if (!prev) return prev;
                  const exists = prev.cases.some((c) => c.id === newCase.id);
                  const cases = exists
                    ? prev.cases.map((c) => (c.id === newCase.id ? newCase : c))
                    : [...prev.cases, newCase].sort((a, b) => a.case_index - b.case_index);
                  const passedCount = cases.filter((c) => c.passed).length;
                  return {
                    ...prev,
                    cases,
                    completed_cases: cases.length,
                    passed_cases: passedCount,
                    pass_rate: cases.length ? passedCount / cases.length : 0,
                  };
                });
              } else if (
                (payload.type === "run_completed" || payload.type === "run_failed") &&
                payload.summary
              ) {
                api.getRun(runId).then(setDetail).catch(() => null);
                api.listRuns().then(setRuns).catch(() => null);
                es?.close();
              }
            } catch {
              // ignore malformed SSE packet
            }
          };
          es.onerror = () => {
            es?.close();
          };
        }
      })
      .catch(() => setDetail(null));

    return () => {
      cancelled = true;
      es?.close();
    };
  }, [runId]);

  const handleDelete = async (id: string) => {
    await api.deleteRun(id);
    const updated = runs.filter((r) => r.id !== id);
    setRuns(updated);
    if (updated[0]) navigate(`/runs/${updated[0].id}`);
    else setDetail(null);
  };

  const updateCaseInDetail = (updatedCase: CaseResultDTO) => {
    setDetail((prev) =>
      prev
        ? {
            ...prev,
            cases: prev.cases.map((item) => (item.id === updatedCase.id ? updatedCase : item)),
          }
        : prev
    );
  };

  const handleReview = async (
    c: CaseResultDTO,
    label: "approved" | "model_bug" | "needs_golden_fix"
  ) => {
    if (!detail) return;
    setFeedbackBusy({ ...feedbackBusy, [c.id]: true });
    try {
      const updated = await api.reviewCase(detail.id, c.id, {
        human_label: label,
        human_note: reviewNotes[c.id] ?? c.human_note ?? undefined,
        sync_langsmith: true,
      });
      updateCaseInDetail(updated);
      setFeedbackNotice({
        ...feedbackNotice,
        [c.id]: `Saved review (${label.replace(/_/g, " ")})${
          updated.langsmith_run_id ? " & synced to LangSmith" : ""
        }.`,
      });
    } catch (err) {
      setFeedbackNotice({
        ...feedbackNotice,
        [c.id]: err instanceof Error ? err.message : "Review failed",
      });
    } finally {
      setFeedbackBusy({ ...feedbackBusy, [c.id]: false });
    }
  };

  const openRefineDrawer = (c: CaseResultDTO) => {
    setRefineDrafts({
      ...refineDrafts,
      [c.id]: refineDrafts[c.id] || {
        expected_output: c.expected_output || c.actual_output || "",
        contextText: (c.context.length ? c.context : c.retrieval_context).join("\n"),
        comments:
          c.human_note ||
          c.metric_scores
            .filter((m) => !m.passed && m.reason)
            .map((m) => `${m.metric_name}: ${m.reason}`)
            .join(" | "),
      },
    });
    setRefineOpen({ ...refineOpen, [c.id]: !refineOpen[c.id] });
  };

  const handleRefineGolden = async (
    c: CaseResultDTO,
    action: "update_golden" | "add_variant"
  ) => {
    if (!detail) return;
    const draft = refineDrafts[c.id];
    if (!draft) return;
    setFeedbackBusy({ ...feedbackBusy, [c.id]: true });
    try {
      const res = await api.refineGoldenFromCase(detail.id, c.id, {
        action,
        expected_output: draft.expected_output || null,
        context: draft.contextText
          ? draft.contextText.split("\n").filter((l) => l.trim())
          : [],
        expected_tools:
          action === "add_variant" && c.tools_called.length > 0 ? c.tools_called : undefined,
        comments: draft.comments || undefined,
      });
      updateCaseInDetail(res.case);
      setFeedbackNotice({
        ...feedbackNotice,
        [c.id]:
          action === "update_golden"
            ? `Updated Golden '${res.golden.id}' in dataset '${res.dataset.id}'.`
            : `Added new variant Golden '${res.golden.id}' to dataset '${res.dataset.id}'.`,
      });
    } catch (err) {
      setFeedbackNotice({
        ...feedbackNotice,
        [c.id]: err instanceof Error ? err.message : "Golden refinement failed",
      });
    } finally {
      setFeedbackBusy({ ...feedbackBusy, [c.id]: false });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">Run Inspector</h1>
          <p className="text-sm text-slate-400">
            Live SSE progress, per-case DeepEval metric reasoning, and LangSmith trace deep links.
          </p>
        </div>
        {runs.length > 0 && (
          <select
            value={runId || ""}
            onChange={(e) => navigate(`/runs/${e.target.value}`)}
            className="rounded-lg bg-slate-900 border border-slate-800 px-3 py-2 text-xs text-slate-100"
          >
            {runs.map((r) => (
              <option key={r.id} value={r.id}>
                {r.run_name} · {(r.pass_rate * 100).toFixed(0)}% ({r.status})
              </option>
            ))}
          </select>
        )}
      </div>

      {detail ? (
        <div className="space-y-5">
          {/* Summary header */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2.5">
                  <h2 className="text-lg font-semibold text-slate-100">{detail.run_name}</h2>
                  <StatusBadge status={detail.status} />
                </div>
                <div className="text-xs text-slate-400 font-mono mt-1">
                  Run {detail.id} · Suite {detail.suite_id} · Dataset {detail.dataset_id}
                  {detail.langsmith_project ? ` · LangSmith: ${detail.langsmith_project}` : ""}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Link
                  to={`/golden-studio?fromRun=${encodeURIComponent(detail.id)}`}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Improve Goldens in Studio
                </Link>
                <button
                  type="button"
                  onClick={() => handleDelete(detail.id)}
                  className="p-2 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-500/10"
                  title="Delete run"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>

            {/* Progress bar */}
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs text-slate-400">
                <span>
                  Progress: {detail.completed_cases}/{detail.total_cases} cases
                </span>
                <span className="font-semibold text-slate-200">
                  Pass Rate: {(detail.pass_rate * 100).toFixed(1)}% ({detail.passed_cases}/
                  {detail.completed_cases || detail.total_cases})
                </span>
              </div>
              <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-indigo-500 transition-all"
                  style={{
                    width: `${
                      detail.total_cases
                        ? Math.round((detail.completed_cases / detail.total_cases) * 100)
                        : 0
                    }%`,
                  }}
                />
              </div>
            </div>

            {/* Metric averages */}
            {Object.keys(detail.metric_averages).length > 0 && (
              <div className="flex flex-wrap gap-2 pt-1">
                {Object.entries(detail.metric_averages).map(([metric, avg]) => (
                  <div
                    key={metric}
                    className="px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-xs"
                  >
                    <span className="text-slate-400">{metric}: </span>
                    <span className="font-mono font-semibold text-indigo-300">
                      {avg.toFixed(3)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Case list */}
          <div className="space-y-2.5">
            {detail.cases.map((c) => {
              const isOpen = !!expanded[c.id];
              return (
                <div
                  key={c.id}
                  className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                    <button
                      type="button"
                      onClick={() => setExpanded({ ...expanded, [c.id]: !isOpen })}
                      className="flex items-center gap-2.5 text-left flex-1 min-w-0"
                    >
                      {isOpen ? (
                        <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" />
                      ) : (
                        <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />
                      )}
                      <StatusBadge status={c.passed ? "pass" : "fail"} />
                      <span className="text-xs font-mono text-slate-500">#{c.case_index + 1}</span>
                      <span className="text-sm text-slate-100 truncate">{c.input}</span>
                    </button>

                    <div className="flex flex-wrap items-center gap-2">
                      {c.human_label && <StatusBadge status={c.human_label} />}
                      {c.latency_ms !== null && c.latency_ms !== undefined && (
                        <span className="text-[11px] font-mono text-slate-500">
                          {c.latency_ms.toFixed(0)}ms
                        </span>
                      )}
                      {c.metric_scores.map((ms) => (
                        <span
                          key={ms.metric_id}
                          className={`px-2 py-0.5 rounded text-[11px] font-mono border ${
                            ms.passed
                              ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/30"
                              : "bg-rose-500/10 text-rose-300 border-rose-500/30"
                          }`}
                        >
                          {ms.metric_name}: {ms.score !== null && ms.score !== undefined ? ms.score.toFixed(2) : "ERR"}
                        </span>
                      ))}
                      {c.langsmith_trace_url && (
                        <a
                          href={c.langsmith_trace_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-[11px] font-medium text-sky-300"
                        >
                          LangSmith Trace <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </div>
                  </div>

                  {isOpen && (
                    <div className="border-t border-slate-800 bg-slate-950/60 p-4 space-y-4 text-xs">
                      {c.error && (
                        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2.5 text-rose-300 font-mono">
                          Error: {c.error}
                        </div>
                      )}
                      {c.turns && c.turns.length > 0 ? (
                        <div>
                          <div className="text-slate-400 font-medium mb-1.5">
                            Multi-Turn Conversation ({c.turns.length} turns)
                          </div>
                          <div className="space-y-2 rounded-lg bg-slate-900 border border-slate-800 p-3">
                            {c.turns.map((t, ti) => (
                              <div key={ti} className="space-y-1">
                                <div className="flex items-center gap-2">
                                  <span
                                    className={`px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase ${
                                      t.role === "user"
                                        ? "bg-sky-500/15 text-sky-300"
                                        : "bg-indigo-500/15 text-indigo-300"
                                    }`}
                                  >
                                    {t.role}
                                  </span>
                                  {t.tools_called && t.tools_called.length > 0 && (
                                    <span className="text-[10px] font-mono text-amber-300">
                                      tools: {t.tools_called.map((tc) => tc.name).join(", ")}
                                    </span>
                                  )}
                                </div>
                                <div className="text-slate-200 whitespace-pre-wrap pl-1">
                                  {t.content}
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>
                      ) : (
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                          <div>
                            <div className="text-slate-400 font-medium mb-1">Actual Output</div>
                            <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 text-slate-200 whitespace-pre-wrap">
                              {c.actual_output || "(empty)"}
                            </div>
                          </div>
                          <div>
                            <div className="text-slate-400 font-medium mb-1">Expected Output</div>
                            <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 text-slate-300 whitespace-pre-wrap">
                              {c.expected_output || "(none)"}
                            </div>
                          </div>
                        </div>
                      )}

                      {(c.tools_called.length > 0 || c.expected_tools.length > 0) && (
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                          <div>
                            <div className="text-slate-400 font-medium mb-1">
                              Tools Called ({c.tools_called.length})
                            </div>
                            <div className="space-y-1.5 rounded-lg bg-slate-900 border border-slate-800 p-3 font-mono text-[11px]">
                              {c.tools_called.length === 0 ? (
                                <span className="text-slate-500">(none)</span>
                              ) : (
                                c.tools_called.map((tc, i) => (
                                  <div key={i} className="text-amber-300">
                                    {tc.name}
                                    {tc.input_parameters
                                      ? `(${JSON.stringify(tc.input_parameters)})`
                                      : "()"}
                                    {tc.output ? ` -> ${String(tc.output)}` : ""}
                                  </div>
                                ))
                              )}
                            </div>
                          </div>
                          <div>
                            <div className="text-slate-400 font-medium mb-1">
                              Expected Tools ({c.expected_tools.length})
                            </div>
                            <div className="space-y-1.5 rounded-lg bg-slate-900 border border-slate-800 p-3 font-mono text-[11px]">
                              {c.expected_tools.length === 0 ? (
                                <span className="text-slate-500">(none)</span>
                              ) : (
                                c.expected_tools.map((tc, i) => (
                                  <div key={i} className="text-emerald-300">
                                    {tc.name}
                                    {tc.input_parameters
                                      ? `(${JSON.stringify(tc.input_parameters)})`
                                      : "()"}
                                  </div>
                                ))
                              )}
                            </div>
                          </div>
                        </div>
                      )}

                      {c.retrieval_context.length > 0 && (
                        <div>
                          <div className="text-slate-400 font-medium mb-1">
                            Retrieval Context ({c.retrieval_context.length})
                          </div>
                          <ul className="space-y-1 rounded-lg bg-slate-900 border border-slate-800 p-3 font-mono text-[11px] text-slate-300">
                            {c.retrieval_context.map((ctx, i) => (
                              <li key={i}>• {ctx}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      <div>
                        <div className="text-slate-400 font-medium mb-1.5">
                          DeepEval Judge Breakdown
                        </div>
                        <div className="space-y-2">
                          {c.metric_scores.map((ms) => (
                            <div
                              key={ms.metric_id}
                              className="rounded-lg bg-slate-900 border border-slate-800 p-3"
                            >
                              <div className="flex items-center justify-between mb-1">
                                <span className="font-semibold text-slate-200">
                                  {ms.metric_name}
                                </span>
                                <span className="font-mono text-slate-300">
                                  Score:{" "}
                                  {ms.score !== null && ms.score !== undefined
                                    ? ms.score.toFixed(3)
                                    : "ERR"}{" "}
                                  / threshold {ms.threshold}
                                </span>
                              </div>
                              <p className="text-slate-400">
                                {ms.reason || ms.error || "No reasoning returned."}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>

                      {/* Feedback Loop: Human Review & Improve Golden */}
                      <div className="border-t border-slate-800 pt-3 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-slate-300 font-semibold">
                            Feedback Loop & Golden Curation
                          </span>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <button
                              type="button"
                              disabled={!!feedbackBusy[c.id]}
                              onClick={() => handleReview(c, "approved")}
                              className="px-2.5 py-1 rounded bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/30 text-[11px]"
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              disabled={!!feedbackBusy[c.id]}
                              onClick={() => handleReview(c, "model_bug")}
                              className="px-2.5 py-1 rounded bg-rose-500/15 hover:bg-rose-500/25 text-rose-300 border border-rose-500/30 text-[11px]"
                            >
                              Model Bug
                            </button>
                            <button
                              type="button"
                              disabled={!!feedbackBusy[c.id]}
                              onClick={() => handleReview(c, "needs_golden_fix")}
                              className="px-2.5 py-1 rounded bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/30 text-[11px]"
                            >
                              Needs Golden Fix
                            </button>
                            <button
                              type="button"
                              onClick={() => openRefineDrawer(c)}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-indigo-600/20 hover:bg-indigo-600/30 text-indigo-300 border border-indigo-500/40 text-[11px] font-medium"
                            >
                              <ArrowUpRight className="w-3 h-3" />
                              {refineOpen[c.id] ? "Hide Golden Editor" : "Improve / Promote Golden"}
                            </button>
                          </div>
                        </div>

                        <input
                          type="text"
                          value={reviewNotes[c.id] ?? c.human_note ?? ""}
                          onChange={(e) =>
                            setReviewNotes({ ...reviewNotes, [c.id]: e.target.value })
                          }
                          placeholder="Optional review note (saved to SQLite and synced as LangSmith human_review feedback)..."
                          className="w-full rounded-lg bg-slate-900 border border-slate-800 px-3 py-1.5 text-xs text-slate-200"
                        />

                        {feedbackNotice[c.id] && (
                          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-[11px] text-emerald-300 flex items-center gap-1.5">
                            <Check className="w-3.5 h-3.5" />
                            {feedbackNotice[c.id]}
                          </div>
                        )}

                        {refineOpen[c.id] && refineDrafts[c.id] && (
                          <div className="rounded-lg border border-indigo-500/30 bg-slate-900/70 p-3.5 space-y-3">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="text-[11px] font-mono text-indigo-300">
                                Source Golden: {c.golden_id} → Dataset: {detail.dataset_id}
                              </span>
                              <div className="flex gap-2">
                                {c.actual_output && (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setRefineDrafts({
                                        ...refineDrafts,
                                        [c.id]: {
                                          ...refineDrafts[c.id],
                                          expected_output: c.actual_output || "",
                                        },
                                      })
                                    }
                                    className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-200 border border-slate-700"
                                  >
                                    Promote Actual → Expected
                                  </button>
                                )}
                                {c.retrieval_context.length > 0 && (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setRefineDrafts({
                                        ...refineDrafts,
                                        [c.id]: {
                                          ...refineDrafts[c.id],
                                          contextText: c.retrieval_context.join("\n"),
                                        },
                                      })
                                    }
                                    className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-200 border border-slate-700"
                                  >
                                    Promote Retrieval → Context
                                  </button>
                                )}
                              </div>
                            </div>

                            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                              <div>
                                <label className="block text-[11px] text-slate-400 mb-1">
                                  Expected Output
                                </label>
                                <textarea
                                  rows={3}
                                  value={refineDrafts[c.id].expected_output}
                                  onChange={(e) =>
                                    setRefineDrafts({
                                      ...refineDrafts,
                                      [c.id]: {
                                        ...refineDrafts[c.id],
                                        expected_output: e.target.value,
                                      },
                                    })
                                  }
                                  className="w-full rounded bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs"
                                />
                              </div>
                              <div>
                                <label className="block text-[11px] text-slate-400 mb-1">
                                  Context (one chunk per line)
                                </label>
                                <textarea
                                  rows={3}
                                  value={refineDrafts[c.id].contextText}
                                  onChange={(e) =>
                                    setRefineDrafts({
                                      ...refineDrafts,
                                      [c.id]: {
                                        ...refineDrafts[c.id],
                                        contextText: e.target.value,
                                      },
                                    })
                                  }
                                  className="w-full rounded bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs font-mono"
                                />
                              </div>
                            </div>
                            <div>
                              <label className="block text-[11px] text-slate-400 mb-1">
                                Golden Comments / Failure Note
                              </label>
                              <input
                                type="text"
                                value={refineDrafts[c.id].comments}
                                onChange={(e) =>
                                  setRefineDrafts({
                                    ...refineDrafts,
                                    [c.id]: { ...refineDrafts[c.id], comments: e.target.value },
                                  })
                                }
                                className="w-full rounded bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs"
                              />
                            </div>
                            <div className="flex flex-wrap justify-end gap-2">
                              <button
                                type="button"
                                disabled={!!feedbackBusy[c.id]}
                                onClick={() => handleRefineGolden(c, "add_variant")}
                                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200"
                              >
                                Save as New Variant
                              </button>
                              <button
                                type="button"
                                disabled={!!feedbackBusy[c.id]}
                                onClick={() => handleRefineGolden(c, "update_golden")}
                                className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white"
                              >
                                Update Source Golden
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-800 p-12 text-center text-sm text-slate-500">
          No runs found. Go to Suites & Metrics to launch an evaluation run.
        </div>
      )}
    </div>
  );
};
