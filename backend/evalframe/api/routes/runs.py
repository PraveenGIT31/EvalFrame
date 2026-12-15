"""Evaluation run execution, SSE streaming, history, and side-by-side comparison routes."""

from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from evalframe.api.deps import get_event_bus, get_run_store, get_runner
from evalframe.engine.runner import EvalRunner, RunEventBus
from evalframe.models.schemas import (
    RunCompareDTO,
    RunCreateRequest,
    RunDetailDTO,
    RunSummaryDTO,
)
from evalframe.storage.run_store import RunStore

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
