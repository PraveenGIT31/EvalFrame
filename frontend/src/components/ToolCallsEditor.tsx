import React, { useState } from "react";
import { Plus, Trash2, Wrench } from "lucide-react";
import type { ToolCallSpec } from "../types";

interface Props {
  label: string;
  tools: ToolCallSpec[];
  onChange: (tools: ToolCallSpec[]) => void;
}

export const ToolCallsEditor: React.FC<Props> = ({ label, tools, onChange }) => {
  const [paramDrafts, setParamDrafts] = useState<Record<number, string>>({});

  const addTool = () => {
    onChange([...tools, { name: "", input_parameters: {}, output: "" }]);
  };

  const updateTool = (idx: number, patch: Partial<ToolCallSpec>) => {
    const next = [...tools];
    next[idx] = { ...next[idx], ...patch };
    onChange(next);
  };

  const removeTool = (idx: number) => {
    onChange(tools.filter((_, i) => i !== idx));
  };

  return (
    <div className="rounded-lg border border-slate-800/80 bg-slate-900/40 p-2.5 space-y-2">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-300">
          <Wrench className="w-3 h-3 text-indigo-400" />
          {label} ({tools.length})
        </span>
        <button
          type="button"
          onClick={addTool}
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-200 border border-slate-700"
        >
          <Plus className="w-3 h-3" /> Add Tool
        </button>
      </div>

      {tools.length > 0 && (
        <div className="space-y-2">
          {tools.map((t, idx) => {
            const rawParams =
              paramDrafts[idx] ??
              (t.input_parameters ? JSON.stringify(t.input_parameters) : "");
            return (
              <div
                key={idx}
                className="grid grid-cols-1 md:grid-cols-12 gap-2 items-start rounded bg-slate-950/70 p-2 border border-slate-800/80"
              >
                <div className="md:col-span-3">
                  <input
                    type="text"
                    value={t.name}
                    onChange={(e) => updateTool(idx, { name: e.target.value })}
                    placeholder="tool_name"
                    className="w-full rounded bg-slate-900 border border-slate-800 px-2 py-1 text-[11px] font-mono text-indigo-300"
                  />
                </div>
                <div className="md:col-span-4">
                  <input
                    type="text"
                    value={rawParams}
                    onChange={(e) => {
                      const val = e.target.value;
                      setParamDrafts({ ...paramDrafts, [idx]: val });
                      if (!val.trim()) {
                        updateTool(idx, { input_parameters: undefined });
                        return;
                      }
                      try {
                        const parsed = JSON.parse(val);
                        if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
                          updateTool(idx, { input_parameters: parsed });
                        }
                      } catch {
                        // Allow partial JSON while user types
                      }
                    }}
                    placeholder='{"city": "Paris"}'
                    className="w-full rounded bg-slate-900 border border-slate-800 px-2 py-1 text-[11px] font-mono text-slate-200"
                  />
                </div>
                <div className="md:col-span-4">
                  <input
                    type="text"
                    value={t.output !== undefined && t.output !== null ? String(t.output) : ""}
                    onChange={(e) => updateTool(idx, { output: e.target.value || undefined })}
                    placeholder="Tool output (optional)"
                    className="w-full rounded bg-slate-900 border border-slate-800 px-2 py-1 text-[11px] text-slate-300"
                  />
                </div>
                <div className="md:col-span-1 flex justify-end">
                  <button
                    type="button"
                    onClick={() => removeTool(idx)}
                    className="p-1 text-slate-500 hover:text-rose-400"
                    title="Remove tool call"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
