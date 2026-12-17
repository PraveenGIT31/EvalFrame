"""SQLModel / SQLite database tables for evaluation run history."""

from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from sqlmodel import Field, Relationship, SQLModel


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EvalRun(SQLModel, table=True):
    """Top-level evaluation run record."""

    __tablename__ = "eval_runs"

    id: str = Field(default_factory=lambda: uuid4().hex[:16], primary_key=True)
    suite_id: str = Field(index=True)
    suite_name: str
    dataset_id: str = Field(index=True)
    run_name: str
    status: str = Field(default="pending", index=True)  # pending | running | completed | failed
    total_cases: int = 0
    completed_cases: int = 0
    passed_cases: int = 0
    pass_rate: float = 0.0
    metric_averages_json: str = "{}"
    suite_snapshot_json: str = "{}"
    langsmith_project: Optional[str] = None
    started_at: datetime = Field(default_factory=_utc_now, index=True)
    finished_at: Optional[datetime] = None
    error: Optional[str] = None

    cases: List["CaseResult"] = Relationship(
        back_populates="run",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class CaseResult(SQLModel, table=True):
    """Per-golden evaluation outcome within an EvalRun."""

    __tablename__ = "case_results"

    id: str = Field(default_factory=lambda: uuid4().hex[:16], primary_key=True)
    run_id: str = Field(foreign_key="eval_runs.id", index=True)
    golden_id: str = Field(index=True)
    case_index: int = 0
    input: str
    expected_output: Optional[str] = None
    actual_output: Optional[str] = None
    context_json: str = "[]"
    retrieval_context_json: str = "[]"
    tools_called_json: str = "[]"
    expected_tools_json: str = "[]"
    turns_json: str = "[]"
    passed: bool = False
    latency_ms: Optional[float] = None
    error: Optional[str] = None
    langsmith_run_id: Optional[str] = None
    langsmith_trace_url: Optional[str] = None
    human_label: Optional[str] = None  # approved | model_bug | needs_golden_fix | golden_updated
    human_note: Optional[str] = None
    golden_updated_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_utc_now)

    run: Optional[EvalRun] = Relationship(back_populates="cases")
    metric_scores: List["MetricScoreRecord"] = Relationship(
        back_populates="case_result",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class MetricScoreRecord(SQLModel, table=True):
    """Score and judge reasoning for a single DeepEval metric on a CaseResult."""

    __tablename__ = "metric_score_records"

    id: str = Field(default_factory=lambda: uuid4().hex[:16], primary_key=True)
    case_result_id: str = Field(foreign_key="case_results.id", index=True)
    metric_id: str
    metric_name: str
    metric_type: str
    score: Optional[float] = None
    threshold: float = 0.7
    passed: bool = False
    reason: Optional[str] = None
    error: Optional[str] = None

    case_result: Optional[CaseResult] = Relationship(back_populates="metric_scores")
