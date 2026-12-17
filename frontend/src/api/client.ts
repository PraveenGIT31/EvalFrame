import type {
  DatasetFile,
  DatasetSummary,
  GoldenItem,
  JudgeConfig,
  ProviderStatusResponse,
  RunCompareDTO,
  RunDetailDTO,
  RunSummaryDTO,
  SuiteFile,
  SuiteSummary,
} from "../types";

const BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getProviders: () => request<ProviderStatusResponse>("/settings/providers"),

  // Datasets
  listDatasets: () => request<DatasetSummary[]>("/datasets"),
  getDataset: (id: string) => request<DatasetFile>(`/datasets/${encodeURIComponent(id)}`),
  saveDataset: (payload: {
    id?: string;
    name: string;
    description: string;
    tags: string[];
    goldens: GoldenItem[];
    format?: "yaml" | "json";
  }) =>
    request<DatasetFile>("/datasets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  appendGoldens: (datasetId: string, goldens: GoldenItem[]) =>
    request<DatasetFile>(`/datasets/${encodeURIComponent(datasetId)}/goldens`, {
      method: "POST",
      body: JSON.stringify(goldens),
    }),
  deleteDataset: (id: string) =>
    request<{ status: string }>(`/datasets/${encodeURIComponent(id)}`, { method: "DELETE" }),

  // Golden Studio
  synthesizeFromDocs: async (formData: FormData) => {
    const res = await fetch(`${BASE}/goldens/synthesize/docs`, {
      method: "POST",
      body: formData,
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(body.detail || "Document synthesis failed");
    }
    return res.json() as Promise<{ goldens: GoldenItem[]; detected_columns: string[] }>;
  },
  synthesizeFromContexts: (payload: {
    contexts: string[][];
    include_expected_output: boolean;
    max_goldens_per_context: number;
    conversational?: boolean;
    judge: JudgeConfig;
  }) =>
    request<{ goldens: GoldenItem[]; detected_columns: string[] }>("/goldens/synthesize/contexts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  synthesizeFromScratch: (payload: {
    num_goldens: number;
    scenario?: string;
    task?: string;
    input_format?: string;
    expected_output_format?: string;
    include_expected_output: boolean;
    conversational?: boolean;
    judge: JudgeConfig;
  }) =>
    request<{ goldens: GoldenItem[]; detected_columns: string[] }>("/goldens/synthesize/scratch", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  importPreview: (payload: {
    content: string;
    format: "json" | "csv" | "deepeval";
    column_mapping: Record<string, string>;
  }) =>
    request<{ goldens: GoldenItem[]; detected_columns: string[] }>("/goldens/import-preview", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  importFile: async (file: File, format?: "json" | "csv" | "deepeval") => {
    const fd = new FormData();
    fd.append("file", file);
    if (format) fd.append("format", format);
    const res = await fetch(`${BASE}/goldens/import-file`, { method: "POST", body: fd });
    if (!res.ok) {
      const body = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(body.detail || "File import failed");
    }
    return res.json() as Promise<{ goldens: GoldenItem[]; detected_columns: string[] }>;
  },

  // Suites
  listSuites: () => request<SuiteSummary[]>("/suites"),
  getSuite: (id: string) => request<SuiteFile>(`/suites/${encodeURIComponent(id)}`),
  saveSuite: (payload: Omit<SuiteFile, "id" | "created_at" | "updated_at"> & { id?: string }) =>
    request<SuiteFile>("/suites", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteSuite: (id: string) =>
    request<{ status: string }>(`/suites/${encodeURIComponent(id)}`, { method: "DELETE" }),

  // Runs
  listRuns: (suiteId?: string) =>
    request<RunSummaryDTO[]>(suiteId ? `/runs?suite_id=${encodeURIComponent(suiteId)}` : "/runs"),
  getRun: (id: string) => request<RunDetailDTO>(`/runs/${encodeURIComponent(id)}`),
  triggerRun: (payload: { suite_id: string; run_name?: string; langsmith_enabled?: boolean }) =>
    request<{ run_id: string; status: string; total_cases: number }>("/runs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteRun: (id: string) =>
    request<{ status: string }>(`/runs/${encodeURIComponent(id)}`, { method: "DELETE" }),
  compareRuns: (baselineId: string, candidateId: string) =>
    request<RunCompareDTO>(
      `/runs/compare?baseline_id=${encodeURIComponent(baselineId)}&candidate_id=${encodeURIComponent(candidateId)}`
    ),
  reviewCase: (
    runId: string,
    caseId: string,
    payload: {
      human_label?: "approved" | "model_bug" | "needs_golden_fix" | "golden_updated" | null;
      human_note?: string | null;
      sync_langsmith?: boolean;
    }
  ) =>
    request<import("../types").CaseResultDTO>(
      `/runs/${encodeURIComponent(runId)}/cases/${encodeURIComponent(caseId)}/review`,
      { method: "PATCH", body: JSON.stringify(payload) }
    ),
  refineGoldenFromCase: (
    runId: string,
    caseId: string,
    payload: {
      action: "update_golden" | "add_variant";
      target_dataset_id?: string;
      input?: string;
      expected_output?: string | null;
      context?: string[];
      expected_tools?: import("../types").ToolCallSpec[];
      comments?: string;
    }
  ) =>
    request<{ case: import("../types").CaseResultDTO; dataset: DatasetFile; golden: GoldenItem }>(
      `/runs/${encodeURIComponent(runId)}/cases/${encodeURIComponent(caseId)}/refine-golden`,
      { method: "POST", body: JSON.stringify(payload) }
    ),
  refineFromRun: (payload: {
    run_id: string;
    case_ids?: string[];
    mode: "improve_existing" | "generate_adversarial";
    variants_per_case: number;
    judge: JudgeConfig;
  }) =>
    request<{ goldens: GoldenItem[]; detected_columns: string[] }>("/goldens/refine-from-run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  importFromLangSmith: (payload: {
    project_name?: string;
    limit: number;
    errors_only: boolean;
    filter_query?: string;
  }) =>
    request<{ goldens: GoldenItem[]; detected_columns: string[] }>("/goldens/import-langsmith", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  streamRunUrl: (runId: string) => `${BASE}/runs/${encodeURIComponent(runId)}/stream`,
};
