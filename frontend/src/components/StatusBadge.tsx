import React from "react";

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const s = status.toLowerCase();
  const styles: Record<string, string> = {
    pass: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    passed: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    completed: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    improved: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    unchanged_pass: "bg-slate-800 text-emerald-300 border-slate-700",
    fail: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    failed: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    regressed: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    unchanged_fail: "bg-slate-800 text-rose-300 border-slate-700",
    running: "bg-amber-500/15 text-amber-300 border-amber-500/30 animate-pulse",
    pending: "bg-slate-800 text-slate-300 border-slate-700",
    added: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
    removed: "bg-slate-800 text-slate-400 border-slate-700",
    approved: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    golden_updated: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
    needs_golden_fix: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    model_bug: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${
        styles[s] || "bg-slate-800 text-slate-300 border-slate-700"
      }`}
    >
      {status.replace("_", " ").toUpperCase()}
    </span>
  );
};
