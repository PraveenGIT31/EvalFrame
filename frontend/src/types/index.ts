export interface ToolCallSpec {
  name: string;
  description?: string | null;
  reasoning?: string | null;
  output?: unknown;
  input_parameters?: Record<string, unknown> | null;
}

export interface TurnItem {
  role: "user" | "assistant";
  content: string;
  retrieval_context?: string[] | null;
  tools_called?: ToolCallSpec[] | null;
}

export interface GoldenItem {
  id: string;
  kind?: "single_turn" | "conversational";
  input: string;
  expected_output?: string | null;
  context?: string[] | null;
  retrieval_context?: string[] | null;
  actual_output?: string | null;
  tools_called?: ToolCallSpec[] | null;
  expected_tools?: ToolCallSpec[] | null;
  scenario?: string | null;
  expected_outcome?: string | null;
  chatbot_role?: string | null;
  user_description?: string | null;
  turns?: TurnItem[] | null;
  source_file?: string | null;
  comments?: string | null;
  additional_metadata?: Record<string, unknown>;
  custom_column_key_values?: Record<string, string>;
}

export interface DatasetSummary {
  id: string;
  name: string;
  description: string;
  tags: string[];
  golden_count: number;
  file_path: string;
  format: "yaml" | "json";
  updated_at: string;
}

export interface DatasetFile {
  id: string;
  name: string;
  description: string;
  tags: string[];
  goldens: GoldenItem[];
  created_at: string;
  updated_at: string;
}

export type JudgeProvider =
  | "openai"
  | "anthropic"
  | "gemini"
  | "azure_openai"
  | "ollama"
  | "openai_compatible";

export interface JudgeConfig {
  provider: JudgeProvider;
  model: string;
  temperature: number;
  base_url?: string | null;
  deployment_name?: string | null;
}

export type TargetType = "static" | "http" | "python_callable";

export interface TargetConfig {
  type: TargetType;
  url?: string | null;
  method?: "POST" | "GET";
  headers?: Record<string, string>;
  timeout_seconds?: number;
  input_field?: string;
  extra_payload?: Record<string, unknown>;
  actual_output_path?: string;
  retrieval_context_path?: string | null;
  tools_called_path?: string | null;
  callable_ref?: string | null;
}

export type MetricType =
  | "answer_relevancy"
  | "faithfulness"
  | "contextual_precision"
  | "contextual_recall"
  | "contextual_relevancy"
  | "hallucination"
  | "bias"
  | "toxicity"
  | "tool_correctness"
  | "task_completion"
  | "argument_correctness"
  | "step_efficiency"
  | "plan_quality"
  | "plan_adherence"
  | "g_eval"
  | "conversation_completeness"
  | "role_adherence"
  | "knowledge_retention"
  | "turn_relevancy"
  | "conversation_tool_correctness"
  | "conversational_g_eval";

export interface MetricConfig {
  id: string;
  type: MetricType;
  name?: string | null;
  threshold: number;
  include_reason: boolean;
  strict_mode: boolean;
  task?: string | null;
  criteria?: string | null;
  evaluation_steps?: string[] | null;
  evaluation_params?: string[];
}

export interface SuiteSummary {
  id: string;
  name: string;
  description: string;
  dataset_id: string;
  target_type: TargetType;
  judge_provider: JudgeProvider;
  judge_model: string;
  metric_count: number;
  langsmith_enabled: boolean;
  file_path: string;
  updated_at: string;
}

export interface SuiteFile {
  id: string;
  name: string;
  description: string;
  dataset_id: string;
  target: TargetConfig;
  judge: JudgeConfig;
  metrics: MetricConfig[];
  concurrency: number;
  langsmith_enabled: boolean;
  langsmith_project?: string | null;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface MetricScoreDTO {
  metric_id: string;
  metric_name: string;
  metric_type: string;
  score?: number | null;
  threshold: number;
  passed: boolean;
  reason?: string | null;
  error?: string | null;
}

export interface CaseResultDTO {
  id: string;
  golden_id: string;
  case_index: number;
  input: string;
  expected_output?: string | null;
  actual_output?: string | null;
  context: string[];
  retrieval_context: string[];
  tools_called: ToolCallSpec[];
  expected_tools: ToolCallSpec[];
  turns?: TurnItem[];
  passed: boolean;
  latency_ms?: number | null;
  error?: string | null;
  langsmith_run_id?: string | null;
  langsmith_trace_url?: string | null;
  human_label?: "approved" | "model_bug" | "needs_golden_fix" | "golden_updated" | null;
  human_note?: string | null;
  golden_updated_at?: string | null;
  metric_scores: MetricScoreDTO[];
}

export interface RunSummaryDTO {
  id: string;
  suite_id: string;
  suite_name: string;
  dataset_id: string;
  run_name: string;
  status: "pending" | "running" | "completed" | "failed";
  total_cases: number;
  completed_cases: number;
  passed_cases: number;
  pass_rate: number;
  metric_averages: Record<string, number>;
  langsmith_project?: string | null;
  started_at: string;
  finished_at?: string | null;
  error?: string | null;
}

export interface RunDetailDTO extends RunSummaryDTO {
  cases: CaseResultDTO[];
}

export interface ComparisonDeltaDTO {
  golden_id: string;
  input: string;
  baseline_passed?: boolean | null;
  candidate_passed?: boolean | null;
  status: "regressed" | "improved" | "unchanged_pass" | "unchanged_fail" | "added" | "removed";
  metric_deltas: Record<string, { baseline: number | null; candidate: number | null; delta: number | null }>;
}

export interface RunCompareDTO {
  baseline: RunSummaryDTO;
  candidate: RunSummaryDTO;
  overall_pass_rate_delta: number;
  metric_average_deltas: Record<string, number>;
  regressions: number;
  improvements: number;
  cases: ComparisonDeltaDTO[];
}

export interface MetricCatalogItem {
  type: MetricType;
  label: string;
  category: string;
  description: string;
  required_fields: string[];
}

export interface ProviderStatusResponse {
  providers: Record<string, boolean>;
  langsmith_project: string;
  langsmith_endpoint: string;
  ollama_base_url: string;
  data_dir: string;
  metrics_catalog: MetricCatalogItem[];
}
