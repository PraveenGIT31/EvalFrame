import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Download, MessageSquare, Plus, Save, Sparkles, Trash2 } from "lucide-react";
import { api } from "../api/client";
import { ToolCallsEditor } from "../components/ToolCallsEditor";
import { TurnsEditor } from "../components/TurnsEditor";
import type { DatasetFile, DatasetSummary, GoldenItem } from "../types";

export const DatasetsPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [selected, setSelected] = useState<DatasetFile | null>(null);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const loadList = async (selectId?: string | null) => {
    const list = await api.listDatasets();
    setDatasets(list);
    const targetId = selectId || searchParams.get("selected") || list[0]?.id;
    if (targetId) {
      try {
        const ds = await api.getDataset(targetId);
        setSelected(ds);
      } catch {
        setSelected(null);
      }
    }
  };

  useEffect(() => {
    loadList(searchParams.get("selected"));
  }, [searchParams]);

  const handleSelect = async (id: string) => {
    const ds = await api.getDataset(id);
    setSelected(ds);
    setNotice(null);
  };

  const updateGolden = (idx: number, patch: Partial<GoldenItem>) => {
    if (!selected) return;
    const next = [...selected.goldens];
    next[idx] = { ...next[idx], ...patch };
    setSelected({ ...selected, goldens: next });
  };

  const addGolden = (kind: "single_turn" | "conversational" = "single_turn") => {
    if (!selected) return;
    setSelected({
      ...selected,
      goldens: [
        ...selected.goldens,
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
      ],
    });
  };

  const removeGolden = (idx: number) => {
    if (!selected) return;
    setSelected({
      ...selected,
      goldens: selected.goldens.filter((_, i) => i !== idx),
    });
  };

  const handleSave = async () => {
    if (!selected) return;
    setSaving(true);
    setNotice(null);
    try {
      const saved = await api.saveDataset({
        id: selected.id,
        name: selected.name,
        description: selected.description,
        tags: selected.tags,
        goldens: selected.goldens.filter(
          (g) => g.input.trim().length > 0 || (g.turns && g.turns.length > 0) || (g.scenario && g.scenario.trim().length > 0)
        ),
        format: "yaml",
      });
      setSelected(saved);
      setNotice("Dataset saved to Git-tracked YAML.");
      const list = await api.listDatasets();
      setDatasets(list);
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteDataset = async (id: string) => {
    await api.deleteDataset(id);
    setSelected(null);
    await loadList();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">Datasets & Goldens</h1>
          <p className="text-sm text-slate-400">
            Git-tracked YAML/JSON datasets containing DeepEval Goldens.
          </p>
        </div>
        <Link
          to="/golden-studio"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white"
        >
          <Sparkles className="w-4 h-4" />
          Open Golden Studio
        </Link>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-4 space-y-2">
          {datasets.map((d) => (
            <button
              key={d.id}
              type="button"
              onClick={() => handleSelect(d.id)}
              className={`w-full text-left rounded-xl border p-3.5 transition-colors ${
                selected?.id === d.id
                  ? "border-indigo-500/60 bg-indigo-500/10"
                  : "border-slate-800 bg-slate-900/50 hover:border-slate-700"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm text-slate-100">{d.name}</span>
                <span className="text-xs font-mono text-indigo-300">{d.golden_count} goldens</span>
              </div>
              <div className="text-xs text-slate-400 mt-1 truncate">
                {d.description || d.file_path}
              </div>
            </button>
          ))}
          {datasets.length === 0 && (
            <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
              No datasets yet. Use Golden Studio to synthesize or import Goldens.
            </div>
          )}
        </div>

        <div className="lg:col-span-8">
          {selected ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
                <div>
                  <h2 className="text-lg font-semibold text-slate-100">{selected.name}</h2>
                  <p className="text-xs font-mono text-slate-400">ID: {selected.id}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <a
                    href={`/api/datasets/${encodeURIComponent(selected.id)}/export?format=yaml`}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700"
                  >
                    <Download className="w-3.5 h-3.5" /> YAML
                  </a>
                  <a
                    href={`/api/datasets/${encodeURIComponent(selected.id)}/export?format=json`}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700"
                  >
                    <Download className="w-3.5 h-3.5" /> JSON
                  </a>
                  <a
                    href={`/api/datasets/${encodeURIComponent(selected.id)}/export?format=csv`}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700"
                  >
                    <Download className="w-3.5 h-3.5" /> CSV
                  </a>
                  <button
                    type="button"
                    onClick={() => addGolden("single_turn")}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Golden
                  </button>
                  <button
                    type="button"
                    onClick={() => addGolden("conversational")}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-indigo-950/60 hover:bg-indigo-900/60 text-xs text-indigo-200 border border-indigo-500/30"
                  >
                    <MessageSquare className="w-3.5 h-3.5" /> Add Multi-Turn
                  </button>
                  <button
                    type="button"
                    onClick={handleSave}
                    disabled={saving}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white"
                  >
                    <Save className="w-3.5 h-3.5" /> {saving ? "Saving..." : "Save"}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteDataset(selected.id)}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-500/10"
                    title="Delete dataset"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>

              {notice && (
                <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
                  {notice}
                </div>
              )}

              <div className="space-y-3">
                {selected.goldens.map((g, idx) => (
                  <div
                    key={g.id || idx}
                    className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5 space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-mono text-indigo-300">
                          #{idx + 1} · {g.id}
                        </span>
                        <select
                          value={g.kind || (g.turns?.length ? "conversational" : "single_turn")}
                          onChange={(e) =>
                            updateGolden(idx, {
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
                        onClick={() => removeGolden(idx)}
                        className="text-slate-500 hover:text-rose-400"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    {(g.kind === "conversational" || (g.turns && g.turns.length > 0)) ? (
                      <div className="space-y-2.5">
                        <TurnsEditor
                          golden={g}
                          onChange={(patch) => updateGolden(idx, patch)}
                        />
                        <ToolCallsEditor
                          label="Expected Tools (Agent)"
                          tools={g.expected_tools || []}
                          onChange={(tools) =>
                            updateGolden(idx, { expected_tools: tools.length ? tools : null })
                          }
                        />
                      </div>
                    ) : (
                      <div className="space-y-2.5">
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                          <div>
                            <label className="block text-[11px] text-slate-400 mb-1">Input</label>
                            <textarea
                              rows={2}
                              value={g.input}
                              onChange={(e) => updateGolden(idx, { input: e.target.value })}
                              className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs"
                            />
                          </div>
                          <div>
                            <label className="block text-[11px] text-slate-400 mb-1">
                              Expected Output
                            </label>
                            <textarea
                              rows={2}
                              value={g.expected_output || ""}
                              onChange={(e) =>
                                updateGolden(idx, { expected_output: e.target.value || null })
                              }
                              className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs"
                            />
                          </div>
                          <div>
                            <label className="block text-[11px] text-slate-400 mb-1">
                              Context (one chunk per line)
                            </label>
                            <textarea
                              rows={2}
                              value={(g.context || []).join("\n")}
                              onChange={(e) =>
                                updateGolden(idx, {
                                  context: e.target.value
                                    ? e.target.value.split("\n").filter((l) => l.trim())
                                    : [],
                                })
                              }
                              className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs font-mono"
                            />
                          </div>
                          <div>
                            <label className="block text-[11px] text-slate-400 mb-1">
                              Actual Output (optional static output)
                            </label>
                            <textarea
                              rows={2}
                              value={g.actual_output || ""}
                              onChange={(e) =>
                                updateGolden(idx, { actual_output: e.target.value || null })
                              }
                              className="w-full rounded bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs"
                            />
                          </div>
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                          <ToolCallsEditor
                            label="Expected Tools (Agent)"
                            tools={g.expected_tools || []}
                            onChange={(tools) =>
                              updateGolden(idx, { expected_tools: tools.length ? tools : null })
                            }
                          />
                          <ToolCallsEditor
                            label="Tools Called (optional static)"
                            tools={g.tools_called || []}
                            onChange={(tools) =>
                              updateGolden(idx, { tools_called: tools.length ? tools : null })
                            }
                          />
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-800 p-12 text-center text-sm text-slate-500">
              Select a dataset to view or edit its Goldens.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
