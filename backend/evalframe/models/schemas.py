"""Pydantic domain schemas for Datasets, Goldens, Suites, Targets, Metrics, and Runs."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ToolCallSpec(BaseModel):
    """Serializable representation of DeepEval's ToolCall."""

    name: str
    description: Optional[str] = None
    reasoning: Optional[str] = None
    output: Optional[Any] = None
    input_parameters: Optional[dict[str, Any]] = None


class TurnItem(BaseModel):
    """One conversational turn for multi-turn agent evaluation."""

    role: Literal["user", "assistant"]
    content: str
    retrieval_context: Optional[list[str]] = None
    tools_called: Optional[list[ToolCallSpec]] = None


class GoldenItem(BaseModel):
    """Unified DeepEval Golden / ConversationalGolden + optional pre-recorded outputs."""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    kind: Literal["single_turn", "conversational"] = "single_turn"
    input: str = ""
    expected_output: Optional[str] = None
    context: Optional[list[str]] = None
    retrieval_context: Optional[list[str]] = None
    actual_output: Optional[str] = None
    tools_called: Optional[list[ToolCallSpec]] = None
    expected_tools: Optional[list[ToolCallSpec]] = None
    # Multi-turn / Conversational fields
    scenario: Optional[str] = None
    expected_outcome: Optional[str] = None
    chatbot_role: Optional[str] = None
    user_description: Optional[str] = None
    turns: Optional[list[TurnItem]] = None
    source_file: Optional[str] = None
    comments: Optional[str] = None
    additional_metadata: dict[str, Any] = Field(default_factory=dict)
    custom_column_key_values: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_golden_content(self) -> "GoldenItem":
        has_input = bool(self.input and self.input.strip())
        has_turns = bool(self.turns and len(self.turns) > 0)
        has_scenario = bool(self.scenario and self.scenario.strip())
        if not (has_input or has_turns or has_scenario):
            raise ValueError("GoldenItem requires 'input', 'turns', or 'scenario'.")
        if not has_input:
            if has_scenario:
                self.input = self.scenario or ""
            elif has_turns and self.turns:
                self.input = self.turns[0].content
        if has_turns and self.kind == "single_turn":
            self.kind = "conversational"
        return self


class DatasetFile(BaseModel):
    """Git-tracked dataset file storing DeepEval Goldens."""

    id: str
    name: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    goldens: list[GoldenItem] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)


class DatasetCreate(BaseModel):
    """Payload to create or replace a dataset."""

    id: Optional[str] = None
    name: str = Field(..., min_length=1)
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    goldens: list[GoldenItem] = Field(default_factory=list)
    format: Literal["yaml", "json"] = "yaml"


class DatasetSummary(BaseModel):
    """Lightweight dataset listing entry."""

    id: str
    name: str
    description: str
    tags: list[str]
    golden_count: int
    file_path: str
    format: Literal["yaml", "json"]
    updated_at: datetime


class JudgeProvider(str, Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    AZURE_OPENAI = "azure_openai"
    OLLAMA = "ollama"
    OPENAI_COMPATIBLE = "openai_compatible"


class JudgeConfig(BaseModel):
    """LLM Judge configuration for DeepEval metrics & Synthesizer."""

    provider: JudgeProvider = JudgeProvider.OPENAI
    model: str = "gpt-4o-mini"
    temperature: float = 0.0
    base_url: Optional[str] = None
    deployment_name: Optional[str] = None


class TargetType(str, Enum):
    STATIC = "static"
    HTTP = "http"
    PYTHON_CALLABLE = "python_callable"


class TargetConfig(BaseModel):
    """Pluggable System-Under-Test (SUT) adapter configuration."""

    type: TargetType = TargetType.STATIC
    # HTTP adapter settings
    url: Optional[str] = None
    method: Literal["POST", "GET"] = "POST"
    headers: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: float = 30.0
    input_field: str = "input"
    extra_payload: dict[str, Any] = Field(default_factory=dict)
    actual_output_path: str = "actual_output"
    retrieval_context_path: Optional[str] = "retrieval_context"
    tools_called_path: Optional[str] = "tools_called"
    # Python callable adapter settings (`module.path:fn` or `path/to/file.py:fn`)
    callable_ref: Optional[str] = None

    @model_validator(mode="after")
    def validate_target_fields(self) -> "TargetConfig":
        if self.type == TargetType.HTTP and not self.url:
            raise ValueError("HTTP target adapter requires 'url'.")
        if self.type == TargetType.PYTHON_CALLABLE and not self.callable_ref:
            raise ValueError("Python callable target adapter requires 'callable_ref'.")
        return self


class MetricType(str, Enum):
    # RAG
    ANSWER_RELEVANCY = "answer_relevancy"
    FAITHFULNESS = "faithfulness"
    CONTEXTUAL_PRECISION = "contextual_precision"
    CONTEXTUAL_RECALL = "contextual_recall"
    CONTEXTUAL_RELEVANCY = "contextual_relevancy"
    # Quality & Safety
    HALLUCINATION = "hallucination"
    BIAS = "bias"
    TOXICITY = "toxicity"
    # Agentic (Single-Turn)
    TOOL_CORRECTNESS = "tool_correctness"
    TASK_COMPLETION = "task_completion"
    ARGUMENT_CORRECTNESS = "argument_correctness"
    STEP_EFFICIENCY = "step_efficiency"
    PLAN_QUALITY = "plan_quality"
    PLAN_ADHERENCE = "plan_adherence"
    # Custom
    G_EVAL = "g_eval"
    # Multi-Turn / Conversational
    CONVERSATION_COMPLETENESS = "conversation_completeness"
    ROLE_ADHERENCE = "role_adherence"
    KNOWLEDGE_RETENTION = "knowledge_retention"
    TURN_RELEVANCY = "turn_relevancy"
    CONVERSATION_TOOL_CORRECTNESS = "conversation_tool_correctness"
    CONVERSATIONAL_G_EVAL = "conversational_g_eval"


class MetricConfig(BaseModel):
    """Configuration for one DeepEval metric in an evaluation suite."""

    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    type: MetricType
    name: Optional[str] = None
    threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    include_reason: bool = True
    strict_mode: bool = False
    # TaskCompletion optional explicit task string
    task: Optional[str] = None
    # G-Eval / Conversational G-Eval specific fields
    criteria: Optional[str] = None
    evaluation_steps: Optional[list[str]] = None
    evaluation_params: list[str] = Field(
        default_factory=lambda: ["input", "actual_output", "expected_output"]
    )

    @property
    def display_name(self) -> str:
        if self.name:
            return self.name
        return self.type.value.replace("_", " ").title()

    @model_validator(mode="after")
    def validate_geval(self) -> "MetricConfig":
        if self.type in {MetricType.G_EVAL, MetricType.CONVERSATIONAL_G_EVAL}:
            if not self.criteria and not self.evaluation_steps:
                raise ValueError(f"{self.type.value} requires either 'criteria' or 'evaluation_steps'.")
            if self.criteria and self.evaluation_steps:
                raise ValueError(f"{self.type.value} accepts either 'criteria' or 'evaluation_steps', not both.")
        return self


class SuiteFile(BaseModel):
    """Git-tracked evaluation suite combining dataset, target adapter, judge, and DeepEval metrics."""

    id: str
    name: str
    description: str = ""
    dataset_id: str
    target: TargetConfig = Field(default_factory=TargetConfig)
    judge: JudgeConfig = Field(default_factory=JudgeConfig)
    metrics: list[MetricConfig] = Field(default_factory=list)
    concurrency: int = Field(default=4, ge=1, le=32)
    langsmith_enabled: bool = True
    langsmith_project: Optional[str] = None
    tags: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)


class SuiteCreate(BaseModel):
    """Payload to create or update an evaluation suite."""

    id: Optional[str] = None
    name: str = Field(..., min_length=1)
    description: str = ""
    dataset_id: str
    target: TargetConfig = Field(default_factory=TargetConfig)
    judge: JudgeConfig = Field(default_factory=JudgeConfig)
    metrics: list[MetricConfig] = Field(default_factory=list)
    concurrency: int = Field(default=4, ge=1, le=32)
    langsmith_enabled: bool = True
    langsmith_project: Optional[str] = None
    tags: list[str] = Field(default_factory=list)


class SuiteSummary(BaseModel):
    """Lightweight suite listing entry."""

    id: str
    name: str
    description: str
    dataset_id: str
    target_type: TargetType
    judge_provider: JudgeProvider
    judge_model: str
    metric_count: int
    langsmith_enabled: bool
    file_path: str
    updated_at: datetime


class GoldenSynthesisContextsRequest(BaseModel):
    """Synthesize Goldens from explicit text contexts."""

    contexts: list[list[str]] = Field(..., min_length=1)
    include_expected_output: bool = True
    max_goldens_per_context: int = Field(default=2, ge=1, le=10)
    source_files: Optional[list[str]] = None
    conversational: bool = False
    judge: JudgeConfig = Field(default_factory=JudgeConfig)


class GoldenSynthesisScratchRequest(BaseModel):
    """Synthesize Goldens from scratch using scenario/task styling."""

    num_goldens: int = Field(default=5, ge=1, le=50)
    scenario: Optional[str] = None
    task: Optional[str] = None
    input_format: Optional[str] = None
    expected_output_format: Optional[str] = None
    include_expected_output: bool = True
    conversational: bool = False
    judge: JudgeConfig = Field(default_factory=JudgeConfig)


class GoldenImportPreviewRequest(BaseModel):
    """Parse raw JSON or CSV text with optional field mapping into staged Goldens."""

    content: str = Field(..., min_length=1)
    format: Literal["json", "csv", "deepeval"] = "json"
    column_mapping: dict[str, str] = Field(default_factory=dict)


class GoldenRefinementRequest(BaseModel):
    """AI-assisted refinement or adversarial Golden generation from a Run's cases."""

    run_id: str
    case_ids: Optional[list[str]] = None
    mode: Literal["improve_existing", "generate_adversarial"] = "improve_existing"
    variants_per_case: int = Field(default=1, ge=1, le=5)
    judge: JudgeConfig = Field(default_factory=JudgeConfig)


class LangSmithImportRequest(BaseModel):
    """Import root traces from LangSmith into Golden Studio staging."""

    project_name: Optional[str] = None
    limit: int = Field(default=20, ge=1, le=100)
    errors_only: bool = False
    filter_query: Optional[str] = None


class CaseReviewRequest(BaseModel):
    """Human review annotation on an evaluated test case."""

    human_label: Optional[Literal["approved", "model_bug", "needs_golden_fix", "golden_updated"]] = None
    human_note: Optional[str] = None
    sync_langsmith: bool = True


class CaseRefineGoldenRequest(BaseModel):
    """Update the source Golden or create a new variant Golden from an evaluated case."""

    action: Literal["update_golden", "add_variant"] = "update_golden"
    target_dataset_id: Optional[str] = None
    input: Optional[str] = None
    expected_output: Optional[str] = None
    context: Optional[list[str]] = None
    expected_tools: Optional[list[ToolCallSpec]] = None
    comments: Optional[str] = None


class RunCreateRequest(BaseModel):
    """Request to trigger an evaluation run for a suite."""

    suite_id: str
    run_name: Optional[str] = None
    langsmith_enabled: Optional[bool] = None
    max_cases: Optional[int] = Field(default=None, ge=1)


class MetricScoreDTO(BaseModel):
    metric_id: str
    metric_name: str
    metric_type: str
    score: Optional[float] = None
    threshold: float
    passed: bool
    reason: Optional[str] = None
    error: Optional[str] = None


class CaseResultDTO(BaseModel):
    id: str
    golden_id: str
    case_index: int
    input: str
    expected_output: Optional[str] = None
    actual_output: Optional[str] = None
    context: list[str] = Field(default_factory=list)
    retrieval_context: list[str] = Field(default_factory=list)
    tools_called: list[dict[str, Any]] = Field(default_factory=list)
    expected_tools: list[dict[str, Any]] = Field(default_factory=list)
    turns: list[TurnItem] = Field(default_factory=list)
    passed: bool
    latency_ms: Optional[float] = None
    error: Optional[str] = None
    langsmith_run_id: Optional[str] = None
    langsmith_trace_url: Optional[str] = None
    human_label: Optional[str] = None
    human_note: Optional[str] = None
    golden_updated_at: Optional[datetime] = None
    metric_scores: list[MetricScoreDTO] = Field(default_factory=list)


class RunSummaryDTO(BaseModel):
    id: str
    suite_id: str
    suite_name: str
    dataset_id: str
    run_name: str
    status: str
    total_cases: int
    completed_cases: int
    passed_cases: int
    pass_rate: float
    metric_averages: dict[str, float] = Field(default_factory=dict)
    langsmith_project: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime] = None
    error: Optional[str] = None


class RunDetailDTO(RunSummaryDTO):
    cases: list[CaseResultDTO] = Field(default_factory=list)


class ComparisonDeltaDTO(BaseModel):
    golden_id: str
    input: str
    baseline_passed: Optional[bool] = None
    candidate_passed: Optional[bool] = None
    status: Literal["regressed", "improved", "unchanged_pass", "unchanged_fail", "added", "removed"]
    metric_deltas: dict[str, dict[str, Optional[float]]] = Field(default_factory=dict)


class RunCompareDTO(BaseModel):
    baseline: RunSummaryDTO
    candidate: RunSummaryDTO
    overall_pass_rate_delta: float
    metric_average_deltas: dict[str, float] = Field(default_factory=dict)
    regressions: int
    improvements: int
    cases: list[ComparisonDeltaDTO] = Field(default_factory=list)
