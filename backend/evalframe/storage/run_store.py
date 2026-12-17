"""SQLite run history store using SQLModel."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, select

from evalframe.models.db import CaseResult, EvalRun, MetricScoreRecord
from evalframe.models.schemas import (
    CaseResultDTO,
    ComparisonDeltaDTO,
    MetricScoreDTO,
    RunCompareDTO,
    RunDetailDTO,
    RunSummaryDTO,
)


def create_db_engine(db_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    return create_engine(db_url, echo=False, connect_args=connect_args)


def init_db(engine: Engine) -> None:
    SQLModel.metadata.create_all(engine)
    # Lightweight additive migration for existing SQLite databases
    with engine.begin() as conn:
        cols = [row[1] for row in conn.execute(text("PRAGMA table_info(case_results)")).fetchall()]
        if cols:
            if "turns_json" not in cols:
                conn.execute(text("ALTER TABLE case_results ADD COLUMN turns_json TEXT DEFAULT '[]'"))
            if "human_label" not in cols:
                conn.execute(text("ALTER TABLE case_results ADD COLUMN human_label TEXT"))
            if "human_note" not in cols:
                conn.execute(text("ALTER TABLE case_results ADD COLUMN human_note TEXT"))
            if "golden_updated_at" not in cols:
                conn.execute(text("ALTER TABLE case_results ADD COLUMN golden_updated_at DATETIME"))


def _run_to_summary(run: EvalRun) -> RunSummaryDTO:
    return RunSummaryDTO(
        id=run.id,
        suite_id=run.suite_id,
        suite_name=run.suite_name,
        dataset_id=run.dataset_id,
        run_name=run.run_name,
        status=run.status,
        total_cases=run.total_cases,
        completed_cases=run.completed_cases,
        passed_cases=run.passed_cases,
        pass_rate=run.pass_rate,
        metric_averages=json.loads(run.metric_averages_json or "{}"),
        langsmith_project=run.langsmith_project,
        started_at=run.started_at,
        finished_at=run.finished_at,
        error=run.error,
    )


def _case_to_dto(case: CaseResult, scores: list[MetricScoreRecord]) -> CaseResultDTO:
    return CaseResultDTO(
        id=case.id,
        golden_id=case.golden_id,
        case_index=case.case_index,
        input=case.input,
        expected_output=case.expected_output,
        actual_output=case.actual_output,
        context=json.loads(case.context_json or "[]"),
        retrieval_context=json.loads(case.retrieval_context_json or "[]"),
        tools_called=json.loads(case.tools_called_json or "[]"),
        expected_tools=json.loads(case.expected_tools_json or "[]"),
        turns=json.loads(case.turns_json or "[]"),
        passed=case.passed,
        latency_ms=case.latency_ms,
        error=case.error,
        langsmith_run_id=case.langsmith_run_id,
        langsmith_trace_url=case.langsmith_trace_url,
        human_label=case.human_label,
        human_note=case.human_note,
        golden_updated_at=case.golden_updated_at,
        metric_scores=[
            MetricScoreDTO(
                metric_id=s.metric_id,
                metric_name=s.metric_name,
                metric_type=s.metric_type,
                score=s.score,
                threshold=s.threshold,
                passed=s.passed,
                reason=s.reason,
                error=s.error,
            )
            for s in scores
        ],
    )


class RunStore:
    """CRUD and comparison queries over evaluation runs in SQLite."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def create_run(
        self,
        *,
        suite_id: str,
        suite_name: str,
        dataset_id: str,
        run_name: str,
        total_cases: int,
        suite_snapshot: dict,
        langsmith_project: Optional[str],
    ) -> EvalRun:
        run = EvalRun(
            suite_id=suite_id,
            suite_name=suite_name,
            dataset_id=dataset_id,
            run_name=run_name,
            status="running",
            total_cases=total_cases,
            suite_snapshot_json=json.dumps(suite_snapshot, default=str),
            langsmith_project=langsmith_project,
        )
        with Session(self.engine) as session:
            session.add(run)
            session.commit()
            session.refresh(run)
            return run

    def add_case_result(
        self,
        *,
        run_id: str,
        golden_id: str,
        case_index: int,
        input_text: str,
        expected_output: Optional[str],
        actual_output: Optional[str],
        context: list[str],
        retrieval_context: list[str],
        tools_called: list[dict],
        expected_tools: list[dict],
        turns: Optional[list[dict]] = None,
        passed: bool,
        latency_ms: Optional[float],
        error: Optional[str],
        langsmith_run_id: Optional[str],
        langsmith_trace_url: Optional[str],
        metric_scores: list[MetricScoreDTO],
    ) -> CaseResultDTO:
        with Session(self.engine) as session:
            case = CaseResult(
                run_id=run_id,
                golden_id=golden_id,
                case_index=case_index,
                input=input_text,
                expected_output=expected_output,
                actual_output=actual_output,
                context_json=json.dumps(context),
                retrieval_context_json=json.dumps(retrieval_context),
                tools_called_json=json.dumps(tools_called),
                expected_tools_json=json.dumps(expected_tools),
                turns_json=json.dumps(turns or []),
                passed=passed,
                latency_ms=latency_ms,
                error=error,
                langsmith_run_id=langsmith_run_id,
                langsmith_trace_url=langsmith_trace_url,
            )
            session.add(case)
            session.flush()

            records: list[MetricScoreRecord] = []
            for ms in metric_scores:
                rec = MetricScoreRecord(
                    case_result_id=case.id,
                    metric_id=ms.metric_id,
                    metric_name=ms.metric_name,
                    metric_type=ms.metric_type,
                    score=ms.score,
                    threshold=ms.threshold,
                    passed=ms.passed,
                    reason=ms.reason,
                    error=ms.error,
                )
                session.add(rec)
                records.append(rec)

            # Update running counters on parent EvalRun
            run = session.get(EvalRun, run_id)
            if run:
                run.completed_cases += 1
                if passed:
                    run.passed_cases += 1
                run.pass_rate = round(run.passed_cases / max(run.completed_cases, 1), 4)
                session.add(run)

            session.commit()
            session.refresh(case)
            return _case_to_dto(case, records)

    def finalize_run(
        self,
        run_id: str,
        *,
        status: str,
        error: Optional[str] = None,
    ) -> RunSummaryDTO:
        with Session(self.engine) as session:
            run = session.get(EvalRun, run_id)
            if not run:
                raise KeyError(f"Run '{run_id}' not found.")

            cases = session.exec(select(CaseResult).where(CaseResult.run_id == run_id)).all()
            case_ids = [c.id for c in cases]
            metric_totals: dict[str, list[float]] = {}
            if case_ids:
                scores = session.exec(
                    select(MetricScoreRecord).where(MetricScoreRecord.case_result_id.in_(case_ids))
                ).all()
                for sc in scores:
                    if sc.score is not None:
                        metric_totals.setdefault(sc.metric_name, []).append(sc.score)

            metric_avgs = {
                name: round(sum(vals) / len(vals), 4)
                for name, vals in metric_totals.items()
                if vals
            }
            run.completed_cases = len(cases)
            run.passed_cases = sum(1 for c in cases if c.passed)
            run.pass_rate = round(run.passed_cases / max(len(cases), 1), 4) if cases else 0.0
            run.metric_averages_json = json.dumps(metric_avgs)
            run.status = status
            run.error = error
            run.finished_at = datetime.now(timezone.utc)
            session.add(run)
            session.commit()
            session.refresh(run)
            return _run_to_summary(run)

    def list_runs(self, suite_id: Optional[str] = None, limit: int = 50) -> list[RunSummaryDTO]:
        with Session(self.engine) as session:
            stmt = select(EvalRun).order_by(EvalRun.started_at.desc()).limit(limit)
            if suite_id:
                stmt = (
                    select(EvalRun)
                    .where(EvalRun.suite_id == suite_id)
                    .order_by(EvalRun.started_at.desc())
                    .limit(limit)
                )
            runs = session.exec(stmt).all()
            return [_run_to_summary(r) for r in runs]

    def get_run_detail(self, run_id: str) -> RunDetailDTO:
        with Session(self.engine) as session:
            run = session.get(EvalRun, run_id)
            if not run:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            cases = session.exec(
                select(CaseResult)
                .where(CaseResult.run_id == run_id)
                .order_by(CaseResult.case_index)
            ).all()
            case_ids = [c.id for c in cases]
            scores_by_case: dict[str, list[MetricScoreRecord]] = {}
            if case_ids:
                all_scores = session.exec(
                    select(MetricScoreRecord).where(MetricScoreRecord.case_result_id.in_(case_ids))
                ).all()
                for sc in all_scores:
                    scores_by_case.setdefault(sc.case_result_id, []).append(sc)

            summary = _run_to_summary(run)
            return RunDetailDTO(
                **summary.model_dump(),
                cases=[_case_to_dto(c, scores_by_case.get(c.id, [])) for c in cases],
            )

    def delete_run(self, run_id: str) -> None:
        with Session(self.engine) as session:
            run = session.get(EvalRun, run_id)
            if not run:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            session.delete(run)
            session.commit()

    def get_case_result(self, run_id: str, case_id: str) -> CaseResultDTO:
        with Session(self.engine) as session:
            case = session.get(CaseResult, case_id)
            if not case or case.run_id != run_id:
                raise FileNotFoundError(f"Case '{case_id}' not found in run '{run_id}'.")
            scores = session.exec(
                select(MetricScoreRecord).where(MetricScoreRecord.case_result_id == case.id)
            ).all()
            return _case_to_dto(case, list(scores))

    def update_case_review(
        self,
        *,
        run_id: str,
        case_id: str,
        human_label: Optional[str],
        human_note: Optional[str],
        mark_golden_updated: bool = False,
    ) -> CaseResultDTO:
        with Session(self.engine) as session:
            case = session.get(CaseResult, case_id)
            if not case or case.run_id != run_id:
                raise FileNotFoundError(f"Case '{case_id}' not found in run '{run_id}'.")
            if human_label is not None:
                case.human_label = human_label
            if human_note is not None:
                case.human_note = human_note
            if mark_golden_updated:
                case.golden_updated_at = datetime.now(timezone.utc)
                if not case.human_label:
                    case.human_label = "golden_updated"
            session.add(case)
            session.commit()
            session.refresh(case)
            scores = session.exec(
                select(MetricScoreRecord).where(MetricScoreRecord.case_result_id == case.id)
            ).all()
            return _case_to_dto(case, list(scores))

    def compare_runs(self, baseline_id: str, candidate_id: str) -> RunCompareDTO:
        base = self.get_run_detail(baseline_id)
        cand = self.get_run_detail(candidate_id)

        base_by_gid = {c.golden_id: c for c in base.cases}
        cand_by_gid = {c.golden_id: c for c in cand.cases}
        ordered_gids = list(dict.fromkeys([*base_by_gid.keys(), *cand_by_gid.keys()]))

        regressions = 0
        improvements = 0
        comparisons: list[ComparisonDeltaDTO] = []

        for gid in ordered_gids:
            b = base_by_gid.get(gid)
            c = cand_by_gid.get(gid)
            if b and c:
                if b.passed and not c.passed:
                    status = "regressed"
                    regressions += 1
                elif not b.passed and c.passed:
                    status = "improved"
                    improvements += 1
                elif c.passed:
                    status = "unchanged_pass"
                else:
                    status = "unchanged_fail"
            elif c and not b:
                status = "added"
            else:
                status = "removed"

            b_scores = {m.metric_name: m.score for m in b.metric_scores} if b else {}
            c_scores = {m.metric_name: m.score for m in c.metric_scores} if c else {}
            metric_names = list(dict.fromkeys([*b_scores.keys(), *c_scores.keys()]))
            metric_deltas: dict[str, dict[str, Optional[float]]] = {}
            for name in metric_names:
                bs = b_scores.get(name)
                cs = c_scores.get(name)
                delta = round(cs - bs, 4) if (bs is not None and cs is not None) else None
                metric_deltas[name] = {"baseline": bs, "candidate": cs, "delta": delta}

            comparisons.append(
                ComparisonDeltaDTO(
                    golden_id=gid,
                    input=(c.input if c else b.input) if (c or b) else "",
                    baseline_passed=b.passed if b else None,
                    candidate_passed=c.passed if c else None,
                    status=status,
                    metric_deltas=metric_deltas,
                )
            )

        all_metrics = set(base.metric_averages.keys()) | set(cand.metric_averages.keys())
        avg_deltas = {
            m: round(cand.metric_averages.get(m, 0.0) - base.metric_averages.get(m, 0.0), 4)
            for m in sorted(all_metrics)
        }

        return RunCompareDTO(
            baseline=RunSummaryDTO(**base.model_dump(exclude={"cases"})),
            candidate=RunSummaryDTO(**cand.model_dump(exclude={"cases"})),
            overall_pass_rate_delta=round(cand.pass_rate - base.pass_rate, 4),
            metric_average_deltas=avg_deltas,
            regressions=regressions,
            improvements=improvements,
            cases=comparisons,
        )
