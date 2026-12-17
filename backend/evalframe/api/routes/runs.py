"""Evaluation run execution, SSE streaming, history, and side-by-side comparison routes."""

from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from evalframe.api.deps import (
    get_event_bus,
    get_run_store,
    get_runner,
    get_settings_dep,
    get_yaml_store,
)
from evalframe.config import Settings
from evalframe.engine.langsmith_tracer import LangSmithTracer
from evalframe.engine.runner import EvalRunner, RunEventBus
from evalframe.models.schemas import (
    CaseRefineGoldenRequest,
    CaseResultDTO,
    CaseReviewRequest,
    DatasetFile,
    GoldenItem,
    RunCompareDTO,
    RunCreateRequest,
    RunDetailDTO,
    RunSummaryDTO,
    ToolCallSpec,
)
from evalframe.storage.run_store import RunStore
from evalframe.storage.yaml_store import YamlStore

router = APIRouter(prefix="/runs", tags=["runs"])


class RunTriggerResponse(BaseModel):
    run_id: str
    status: str
    total_cases: int


@router.get("", response_model=list[RunSummaryDTO])
def list_runs(
    suite_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    store: RunStore = Depends(get_run_store),
) -> list[RunSummaryDTO]:
    return store.list_runs(suite_id=suite_id, limit=limit)


@router.post("", response_model=RunTriggerResponse, status_code=202)
async def trigger_run(
    payload: RunCreateRequest,
    request: Request,
    runner: EvalRunner = Depends(get_runner),
) -> RunTriggerResponse:
    try:
        run_id, suite, goldens, ls_enabled = runner.prepare_run(
            suite_id=payload.suite_id,
            run_name=payload.run_name,
            langsmith_enabled=payload.langsmith_enabled,
            max_cases=payload.max_cases,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    task = asyncio.create_task(
        runner.execute_prepared_run(
            run_id=run_id,
            suite=suite,
            goldens=goldens,
            langsmith_enabled=ls_enabled,
        )
    )
    active_tasks: set[asyncio.Task] = getattr(request.app.state, "background_tasks", set())
    active_tasks.add(task)
    task.add_done_callback(active_tasks.discard)

    return RunTriggerResponse(run_id=run_id, status="running", total_cases=len(goldens))


@router.get("/compare", response_model=RunCompareDTO)
def compare_runs(
    baseline_id: str = Query(...),
    candidate_id: str = Query(...),
    store: RunStore = Depends(get_run_store),
) -> RunCompareDTO:
    try:
        return store.compare_runs(baseline_id, candidate_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{run_id}", response_model=RunDetailDTO)
def get_run(
    run_id: str,
    store: RunStore = Depends(get_run_store),
) -> RunDetailDTO:
    try:
        return store.get_run_detail(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{run_id}")
def delete_run(
    run_id: str,
    store: RunStore = Depends(get_run_store),
) -> dict[str, str]:
    try:
        store.delete_run(run_id)
        return {"status": "deleted", "id": run_id}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{run_id}/cases/{case_id}/review", response_model=CaseResultDTO)
def review_case(
    run_id: str,
    case_id: str,
    payload: CaseReviewRequest,
    store: RunStore = Depends(get_run_store),
    settings: Settings = Depends(get_settings_dep),
) -> CaseResultDTO:
    try:
        updated = store.update_case_review(
            run_id=run_id,
            case_id=case_id,
            human_label=payload.human_label,
            human_note=payload.human_note,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if payload.sync_langsmith and updated.langsmith_run_id:
        run_detail = store.get_run_detail(run_id)
        tracer = LangSmithTracer(
            settings,
            project_name=run_detail.langsmith_project or settings.langsmith_project,
            enabled=True,
        )
        tracer.post_human_feedback(
            run_id=updated.langsmith_run_id,
            label=updated.human_label,
            note=updated.human_note,
        )
    return updated


class RefineCaseGoldenResponse(BaseModel):
    case: CaseResultDTO
    dataset: DatasetFile
    golden: GoldenItem


@router.post("/{run_id}/cases/{case_id}/refine-golden", response_model=RefineCaseGoldenResponse)
def refine_golden_from_case(
    run_id: str,
    case_id: str,
    payload: CaseRefineGoldenRequest,
    run_store: RunStore = Depends(get_run_store),
    yaml_store: YamlStore = Depends(get_yaml_store),
) -> RefineCaseGoldenResponse:
    try:
        run_detail = run_store.get_run_detail(run_id)
        case = run_store.get_case_result(run_id, case_id)
        target_ds_id = payload.target_dataset_id or run_detail.dataset_id
        dataset = yaml_store.get_dataset(target_ds_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    existing_golden = next((g for g in dataset.goldens if g.id == case.golden_id), None)
    base_expected_tools = (
        payload.expected_tools
        if payload.expected_tools is not None
        else ([ToolCallSpec.model_validate(t) for t in case.expected_tools] if case.expected_tools else None)
    )

    if payload.action == "update_golden":
        if existing_golden is not None:
            golden = existing_golden.model_copy(
                update={
                    "input": payload.input if payload.input is not None else existing_golden.input,
                    "expected_output": (
                        payload.expected_output
                        if payload.expected_output is not None
                        else existing_golden.expected_output
                    ),
                    "context": payload.context if payload.context is not None else existing_golden.context,
                    "expected_tools": (
                        base_expected_tools
                        if base_expected_tools is not None
                        else existing_golden.expected_tools
                    ),
                    "comments": payload.comments if payload.comments is not None else existing_golden.comments,
                }
            )
        else:
            golden = GoldenItem(
                id=case.golden_id,
                input=payload.input or case.input,
                expected_output=payload.expected_output if payload.expected_output is not None else case.expected_output,
                context=payload.context if payload.context is not None else (case.context or case.retrieval_context or None),
                expected_tools=base_expected_tools,
                comments=payload.comments,
            )
        saved_ds = yaml_store.upsert_golden(target_ds_id, golden)
    else:
        golden = GoldenItem(
            input=payload.input or case.input,
            expected_output=payload.expected_output if payload.expected_output is not None else case.actual_output or case.expected_output,
            context=payload.context if payload.context is not None else (case.context or case.retrieval_context or None),
            expected_tools=base_expected_tools,
            comments=payload.comments or f"Created from run {run_id} case {case.golden_id}",
        )
        saved_ds = yaml_store.append_goldens(target_ds_id, [golden])

    updated_case = run_store.update_case_review(
        run_id=run_id,
        case_id=case_id,
        human_label="golden_updated",
        human_note=payload.comments or case.human_note,
        mark_golden_updated=True,
    )
    return RefineCaseGoldenResponse(case=updated_case, dataset=saved_ds, golden=golden)


@router.get("/{run_id}/stream")
async def stream_run(
    run_id: str,
    store: RunStore = Depends(get_run_store),
    event_bus: RunEventBus = Depends(get_event_bus),
) -> StreamingResponse:
    try:
        snapshot = store.get_run_detail(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    async def _event_generator() -> AsyncIterator[str]:
        # Subscribe BEFORE checking terminal state to avoid missing tail events
        queue = event_bus.subscribe(run_id)
        try:
            yield f"data: {json.dumps({'type': 'snapshot', 'run': snapshot.model_dump(mode='json')}, default=str)}\n\n"
            if snapshot.status in {"completed", "failed"}:
                return
            while True:
                event = await queue.get()
                yield f"data: {json.dumps(event, default=str)}\n\n"
                if event.get("type") in {"run_completed", "run_failed"}:
                    break
        finally:
            event_bus.unsubscribe(run_id, queue)

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
