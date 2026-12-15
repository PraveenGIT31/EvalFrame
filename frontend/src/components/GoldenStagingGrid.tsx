import React, { useEffect, useState } from "react";
import { Check, MessageSquare, Plus, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { DatasetSummary, GoldenItem } from "../types";
import { ToolCallsEditor } from "./ToolCallsEditor";
import { TurnsEditor } from "./TurnsEditor";

interface Props {
  goldens: GoldenItem[];
  datasets: DatasetSummary[];
  onChange: (goldens: GoldenItem[]) => void;
  onSaved: (datasetId: string) => void;
}

export const GoldenStagingGrid: React.FC<Props> = ({
  goldens,
  datasets,
  onChange,
  onSaved,
}) => {
  const [mode, setMode] = useState<"new" | "append">("new");
  const [datasetName, setDatasetName] = useState("");
  const [datasetDesc, setDatasetDesc] = useState("");
  const [targetDatasetId, setTargetDatasetId] = useState(datasets[0]?.id || "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!targetDatasetId && datasets.length > 0) {
      setTargetDatasetId(datasets[0].id);
    }
  }, [datasets, targetDatasetId]);

  const updateRow = (idx: number, patch: Partial<GoldenItem>) => {
    const next = [...goldens];
    next[idx] = { ...next[idx], ...patch };
    onChange(next);
  };

  const removeRow = (idx: number) => {
    onChange(goldens.filter((_, i) => i !== idx));
  };

  const addBlankRow = (kind: "single_turn" | "conversational" = "single_turn") => {
    onChange([
      ...goldens,
      kind === "conversational"
        ? {
            id: Math.random().toString(36).slice(2, 10),
            kind: "conversational",
            input: "",
            scenario: "",
            expected_outcome: "",
            turns: [{ role: "user", content: "" }],
            expected_tools: [],
          }
        : {
            id: Math.random().toString(36).slice(2, 10),
            kind: "single_turn",
            input: "",
            expected_output: "",
            context: [],
            expected_tools: [],
            tools_called: [],
          },
    ]);
  };

  const handleSave = async () => {
    setError(null);
    setSavedMsg(null);
    const valid = goldens.filter(
      (g) => g.input.trim().length > 0 || (g.turns && g.turns.length > 0) || (g.scenario && g.scenario.trim().length > 0)
    );
    if (valid.length === 0) {
      setError("Add at least one Golden with an input, scenario, or turns before saving.");
      return;
    }
    setSaving(true);
    try {
      if (mode === "new") {
        if (!datasetName.trim()) {
          throw new Error("Enter a Dataset name.");
        }
        const ds = await api.saveDataset({
          name: datasetName.trim(),
          description: datasetDesc.trim(),
          tags: ["golden-studio"],
          goldens: valid,
          format: "yaml",
        });
        setSavedMsg(`Saved ${valid.length} Goldens to new dataset '${ds.id}'.`);
        onSaved(ds.id);
      } else {
        if (!targetDatasetId) {
          throw new Error("Select an existing dataset to merge into.");
        }
        const ds = await api.appendGoldens(targetDatasetId, valid);
        setSavedMsg(`Merged ${valid.length} Goldens into '${ds.id}'.`);
        onSaved(ds.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save Goldens");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-100">
            Staging & Curation Grid ({goldens.length} Goldens)
          </h3>
          <p className="text-xs text-slate-400">
            Review, edit, or discard staged Goldens before persisting to Git-tracked YAML.
          </p>
        </div>
        <div className="flex gap-2">
          {goldens.length > 0 && (
            <button
              type="button"
              onClick={() => onChange([])}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-xs font-medium text-slate-400 hover:text-rose-300 border border-slate-800"
            >
              Clear Staging
            </button>
          )}
          <button
            type="button"
            onClick={() => addBlankRow("single_turn")}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 border border-slate-700"
          >
            <Plus className="w-3.5 h-3.5" />
            Add Single-Turn
          </button>
          <button
            type="button"
            onClick={() => addBlankRow("conversational")}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-950/60 hover:bg-indigo-900/60 text-xs font-medium text-indigo-200 border border-indigo-500/30"
          >
            <MessageSquare className="w-3.5 h-3.5" />
            Add Multi-Turn
          </button>
        </div>
      </div>

      {goldens.length === 0 ? (
        <div className="py-10 text-center text-sm text-slate-500 border border-dashed border-slate-800 rounded-lg">
          No staged Goldens yet. Use Synthesizer, Direct Import, or click &quot;Add Manual Golden&quot;.
        </div>
      ) : (
        <div className="space-y-3 max-h-[480px] overflow-y-auto pr-1">
          {goldens.map((g, idx) => (
            <div
              key={g.id || idx}
              className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5 space-y-2.5"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono text-indigo-300">
                    #{idx + 1} · {g.id} {g.source_file ? `· ${g.source_file}` : ""}
                  </span>
                  <select
                    value={g.kind || (g.turns?.length ? "conversational" : "single_turn")}
                    onChange={(e) =>
                      updateRow(idx, {
                        kind: e.target.value as "single_turn" | "conversational",
                      })
                    }
                    className="rounded bg-slate-900 border border-slate-800 px-2 py-0.5 text-[11px] text-slate-300"
                  >
                    <option value="single_turn">Single-Turn</option>
                    <option value="conversational">Multi-Turn</option>
                  </select>
                </div>
                <button
                  type="button"
                  onClick={() => removeRow(idx)}
                  className="text-slate-500 hover:text-rose-400 p-1"
                  title="Remove Golden"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>

              {(g.kind === "conversational" || (g.turns && g.turns.length > 0)) ? (
                <div className="space-y-2.5">
                  <TurnsEditor golden={g} onChange={(patch) => updateRow(idx, patch)} />
                  <ToolCallsEditor
                    label="Expected Tools (Agent)"
                    tools={g.expected_tools || []}
                    onChange={(tools) =>
                      updateRow(idx, { expected_tools: tools.length ? tools : null })
                    }
                  />
                </div>
              ) : (
                <div className="space-y-2.5">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-[11px] font-medium text-slate-400 mb-1">
                        Input *
                      </label>
                      <textarea
                        rows={2}
                        value={g.input}
                        onChange={(e) => updateRow(idx, { input: e.target.value })}
                        className="w-full rounded-lg bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
                        placeholder="User prompt / question..."
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-medium text-slate-400 mb-1">
                        Expected Output
                      </label>
                      <textarea
                        rows={2}
                        value={g.expected_output || ""}
                        onChange={(e) => updateRow(idx, { expected_output: e.target.value || null })}
                        className="w-full rounded-lg bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
                        placeholder="Reference ground-truth answer..."
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-medium text-slate-400 mb-1">
                        Context (one chunk per line)
                      </label>
                      <textarea
                        rows={2}
                        value={(g.context || []).join("\n")}
                        onChange={(e) =>
                          updateRow(idx, {
                            context: e.target.value
                              ? e.target.value.split("\n").filter((l) => l.trim())
                              : [],
                          })
                        }
                        className="w-full rounded-lg bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs font-mono text-slate-200 focus:outline-none focus:border-indigo-500"
                        placeholder="Ground-truth context chunks..."
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-medium text-slate-400 mb-1">
                        Actual Output (optional, for static mode)
                      </label>
                      <textarea
                        rows={2}
                        value={g.actual_output || ""}
                        onChange={(e) => updateRow(idx, { actual_output: e.target.value || null })}
                        className="w-full rounded-lg bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
                        placeholder="Leave empty when evaluating a live Target Adapter..."
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <ToolCallsEditor
                      label="Expected Tools (Agent)"
                      tools={g.expected_tools || []}
                      onChange={(tools) =>
                        updateRow(idx, { expected_tools: tools.length ? tools : null })
                      }
                    />
                    <ToolCallsEditor
                      label="Tools Called (optional static)"
                      tools={g.tools_called || []}
                      onChange={(tools) =>
                        updateRow(idx, { tools_called: tools.length ? tools : null })
                      }
                    />
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}
      {savedMsg && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300 flex items-center gap-2">
          <Check className="w-4 h-4" />
          {savedMsg}
        </div>
      )}

      <div className="pt-3 border-t border-slate-800 flex flex-wrap items-end gap-3">
        <div>
          <label className="block text-[11px] font-medium text-slate-400 mb-1">Destination</label>
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value as "new" | "append")}
            className="rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs text-slate-100"
          >
            <option value="new">Create New Dataset</option>
            <option value="append" disabled={datasets.length === 0}>
              Merge into Existing Dataset
            </option>
          </select>
        </div>

        {mode === "new" ? (
          <>
            <div className="flex-1 min-w-[200px]">
              <label className="block text-[11px] font-medium text-slate-400 mb-1">
                Dataset Name
              </label>
              <input
                type="text"
                value={datasetName}
                onChange={(e) => setDatasetName(e.target.value)}
                placeholder="e.g. Support Knowledge Goldens"
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs text-slate-100"
              />
            </div>
            <div className="flex-1 min-w-[200px]">
              <label className="block text-[11px] font-medium text-slate-400 mb-1">
                Description (optional)
              </label>
              <input
                type="text"
                value={datasetDesc}
                onChange={(e) => setDatasetDesc(e.target.value)}
                placeholder="Synthesized from docs..."
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs text-slate-100"
              />
            </div>
          </>
        ) : (
          <div className="flex-1 min-w-[240px]">
            <label className="block text-[11px] font-medium text-slate-400 mb-1">
              Target Dataset
            </label>
            <select
              value={targetDatasetId}
              onChange={(e) => setTargetDatasetId(e.target.value)}
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-3 py-2 text-xs text-slate-100"
            >
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.golden_count} goldens)
                </option>
              ))}
            </select>
          </div>
        )}

        <button
          type="button"
          onClick={handleSave}
          disabled={saving || goldens.length === 0}
          className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-xs font-semibold text-white transition-colors"
        >
          {saving ? "Saving..." : "Save to Dataset YAML"}
        </button>
      </div>
    </div>
  );
};
