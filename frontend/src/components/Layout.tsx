import React, { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  Database,
  FlaskConical,
  GitCompare,
  Layers,
  Sparkles,
} from "lucide-react";
import { api } from "../api/client";
import type { ProviderStatusResponse } from "../types";

const navItems = [
  { to: "/", label: "Overview", icon: Activity },
  { to: "/golden-studio", label: "Golden Studio", icon: Sparkles },
  { to: "/datasets", label: "Datasets", icon: Database },
  { to: "/suites", label: "Suites & Metrics", icon: Layers },
  { to: "/runs", label: "Run Inspector", icon: FlaskConical },
  { to: "/compare", label: "Compare Runs", icon: GitCompare },
];

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [status, setStatus] = useState<ProviderStatusResponse | null>(null);

  useEffect(() => {
    api.getProviders().then(setStatus).catch(() => null);
  }, []);

  const configuredProviders = status
    ? Object.entries(status.providers)
        .filter(([k, ok]) => ok && k !== "langsmith")
        .map(([k]) => k)
    : [];

  return (
    <div className="min-h-screen flex bg-slate-950 text-slate-100">
      <aside className="w-64 shrink-0 border-r border-slate-800 bg-slate-900/60 flex flex-col">
        <div className="px-5 py-5 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-indigo-500/20 border border-indigo-400/40 flex items-center justify-center text-indigo-300 font-bold">
              EF
            </div>
            <div>
              <div className="font-semibold tracking-tight text-slate-100">EvalFrame</div>
              <div className="text-[11px] text-slate-400">DeepEval + LangSmith</div>
            </div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {navItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-indigo-500/15 text-indigo-300 border border-indigo-500/30"
                    : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60"
                }`
              }
            >
              <Icon className="w-4 h-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="p-4 border-t border-slate-800 space-y-2.5 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-slate-400">LangSmith Tracing</span>
            <span
              className={`px-2 py-0.5 rounded-full font-medium ${
                status?.providers.langsmith
                  ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                  : "bg-slate-800 text-slate-400 border border-slate-700"
              }`}
            >
              {status?.providers.langsmith ? "Connected" : "Off / No Key"}
            </span>
          </div>
          <div>
            <div className="text-slate-400 mb-1">Configured Judges</div>
            <div className="flex flex-wrap gap-1">
              {configuredProviders.length > 0 ? (
                configuredProviders.map((p) => (
                  <span
                    key={p}
                    className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700 font-mono text-[10px]"
                  >
                    {p}
                  </span>
                ))
              ) : (
                <span className="text-slate-500">Set keys in .env</span>
              )}
            </div>
          </div>
          {status?.langsmith_project && (
            <div className="text-[11px] text-slate-500 truncate">
              Project: <span className="font-mono text-slate-300">{status.langsmith_project}</span>
            </div>
          )}
        </div>
      </aside>

      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="max-w-7xl mx-auto px-6 py-6">{children}</div>
      </main>
    </div>
  );
};
