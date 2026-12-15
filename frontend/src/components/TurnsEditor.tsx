import React from "react";
import { MessageSquare, Plus, Trash2 } from "lucide-react";
import type { GoldenItem, TurnItem } from "../types";
import { ToolCallsEditor } from "./ToolCallsEditor";

interface Props {
  golden: GoldenItem;
  onChange: (patch: Partial<GoldenItem>) => void;
}

export const TurnsEditor: React.FC<Props> = ({ golden, onChange }) => {
  const turns = golden.turns || [];

  const addTurn = (role: "user" | "assistant") => {
    onChange({
      kind: "conversational",
      turns: [...turns, { role, content: "" }],
    });
  };

  const updateTurn = (idx: number, patch: Partial<TurnItem>) => {
    const next = [...turns];
    next[idx] = { ...next[idx], ...patch };
    onChange({ turns: next });
  };

  const removeTurn = (idx: number) => {
    onChange({ turns: turns.filter((_, i) => i !== idx) });
  };

  return (
    <div className="space-y-3 rounded-lg border border-indigo-500/30 bg-indigo-950/10 p-3">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Scenario</label>
          <input
            type="text"
            value={golden.scenario || ""}
            onChange={(e) => onChange({ scenario: e.target.value || null, input: e.target.value || golden.input })}
            placeholder="User troubleshooting billing error..."
            className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs"
          />
        </div>
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Expected Outcome</label>
          <input
            type="text"
            value={golden.expected_outcome || ""}
            onChange={(e) => onChange({ expected_outcome: e.target.value || null })}
            placeholder="Agent verifies invoice and issues refund."
            className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs"
          />
        </div>
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Chatbot Role / Persona</label>
          <input
            type="text"
            value={golden.chatbot_role || ""}
            onChange={(e) => onChange({ chatbot_role: e.target.value || null })}
            placeholder="Polite SaaS billing specialist"
            className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs"
          />
        </div>
        <div>
          <label className="block text-[11px] text-slate-400 mb-1">User Description (opt)</label>
          <input
            type="text"
            value={golden.user_description || ""}
            onChange={(e) => onChange({ user_description: e.target.value || null })}
            placeholder="Frustrated Pro customer"
            className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs"
          />
        </div>
      </div>

      <div className="flex items-center justify-between pt-1">
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-200">
          <MessageSquare className="w-3.5 h-3.5 text-indigo-400" />
          Conversation Turns ({turns.length})
        </span>
        <div className="flex gap-1.5">
          <button
            type="button"
            onClick={() => addTurn("user")}
            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-200 border border-slate-700"
          >
            <Plus className="w-3 h-3" /> User Turn
          </button>
          <button
            type="button"
            onClick={() => addTurn("assistant")}
            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-200 border border-slate-700"
          >
            <Plus className="w-3 h-3" /> Assistant Turn
          </button>
        </div>
      </div>

      <div className="space-y-2">
        {turns.map((t, idx) => (
          <div
            key={idx}
            className="rounded-lg border border-slate-800 bg-slate-950/80 p-2.5 space-y-2"
          >
            <div className="flex items-center justify-between gap-2">
              <select
                value={t.role}
                onChange={(e) =>
                  updateTurn(idx, { role: e.target.value as "user" | "assistant" })
                }
                className={`rounded px-2 py-0.5 text-[11px] font-semibold border ${
                  t.role === "user"
                    ? "bg-sky-500/15 text-sky-300 border-sky-500/30"
                    : "bg-indigo-500/15 text-indigo-300 border-indigo-500/30"
                }`}
              >
                <option value="user">USER</option>
                <option value="assistant">ASSISTANT</option>
              </select>
              <button
                type="button"
                onClick={() => removeTurn(idx)}
                className="text-slate-500 hover:text-rose-400"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
            <textarea
              rows={2}
              value={t.content}
              onChange={(e) => updateTurn(idx, { content: e.target.value })}
              placeholder={
                t.role === "user"
                  ? "User message..."
                  : "Assistant response (leave empty when invoking a live agent)..."
              }
              className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs"
            />
            {t.role === "assistant" && (
              <ToolCallsEditor
                label="Turn Tools Called"
                tools={t.tools_called || []}
                onChange={(tools) =>
                  updateTurn(idx, { tools_called: tools.length ? tools : null })
                }
              />
            )}
          </div>
        ))}
        {turns.length === 0 && (
          <div className="text-[11px] text-slate-500 py-2">
            Add User Turns to script a multi-turn conversation (live adapters auto-generate Assistant turns).
          </div>
        )}
      </div>
    </div>
  );
};
