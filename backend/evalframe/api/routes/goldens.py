"""Golden Studio routes: DeepEval Synthesizer (docs, contexts, scratch) + JSON/CSV import."""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from evalframe.api.deps import get_run_store, get_settings_dep
from evalframe.config import Settings
from evalframe.engine.golden_studio import (
    parse_imported_goldens,
    refine_goldens_from_cases,
    synthesize_from_contexts,
    synthesize_from_docs,
    synthesize_from_scratch,
)
from evalframe.engine.langsmith_tracer import fetch_langsmith_runs_as_goldens
from evalframe.models.schemas import (
    GoldenImportPreviewRequest,
    GoldenItem,
    GoldenRefinementRequest,
    GoldenSynthesisContextsRequest,
    GoldenSynthesisScratchRequest,
    JudgeConfig,
    JudgeProvider,
    LangSmithImportRequest,
)
from evalframe.storage.run_store import RunStore

router = APIRouter(prefix="/goldens", tags=["goldens"])

_ALLOWED_DOC_EXTENSIONS = {".txt", ".md", ".markdown", ".mdx", ".pdf", ".docx"}


class GoldenPreviewResponse(BaseModel):
    goldens: list[GoldenItem]
    detected_columns: list[str] = []


@router.post("/synthesize/docs", response_model=GoldenPreviewResponse)
async def synthesize_goldens_from_docs(
    files: list[UploadFile] = File(...),
    include_expected_output: bool = Form(default=True),
    max_goldens_per_context: int = Form(default=2),
    judge_provider: JudgeProvider = Form(default=JudgeProvider.OPENAI),
    judge_model: str = Form(default="gpt-4o-mini"),
    judge_base_url: Optional[str] = Form(default=None),
    conversational: bool = Form(default=False),
    settings: Settings = Depends(get_settings_dep),
) -> GoldenPreviewResponse:
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one document file.")

    tmp_dir = Path(tempfile.mkdtemp(prefix="evalframe_docs_"))
    saved_paths: list[str] = []
    try:
        for upload in files:
            filename = Path(upload.filename or "document.txt").name
            ext = Path(filename).suffix.lower()
            if ext not in _ALLOWED_DOC_EXTENSIONS:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unsupported document extension '{ext}'. Allowed: {sorted(_ALLOWED_DOC_EXTENSIONS)}",
                )
            dest = tmp_dir / filename
            dest.write_bytes(await upload.read())
            saved_paths.append(str(dest))

        judge = JudgeConfig(
            provider=judge_provider,
            model=judge_model,
            base_url=judge_base_url or None,
        )
        goldens = await synthesize_from_docs(
            document_paths=saved_paths,
            include_expected_output=include_expected_output,
            max_goldens_per_context=max_goldens_per_context,
            judge=judge,
            settings=settings,
            conversational=conversational,
        )
        return GoldenPreviewResponse(goldens=goldens)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Golden synthesis failed: {exc}") from exc
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@router.post("/synthesize/contexts", response_model=GoldenPreviewResponse)
async def synthesize_goldens_from_contexts_route(
    payload: GoldenSynthesisContextsRequest,
    settings: Settings = Depends(get_settings_dep),
) -> GoldenPreviewResponse:
    try:
        goldens = await synthesize_from_contexts(
            contexts=payload.contexts,
            include_expected_output=payload.include_expected_output,
            max_goldens_per_context=payload.max_goldens_per_context,
            source_files=payload.source_files,
            judge=payload.judge,
            settings=settings,
            conversational=payload.conversational,
        )
        return GoldenPreviewResponse(goldens=goldens)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Golden synthesis failed: {exc}") from exc


@router.post("/synthesize/scratch", response_model=GoldenPreviewResponse)
async def synthesize_goldens_from_scratch_route(
    payload: GoldenSynthesisScratchRequest,
    settings: Settings = Depends(get_settings_dep),
) -> GoldenPreviewResponse:
    try:
        goldens = await synthesize_from_scratch(
            num_goldens=payload.num_goldens,
            scenario=payload.scenario,
            task=payload.task,
            input_format=payload.input_format,
            expected_output_format=payload.expected_output_format,
            include_expected_output=payload.include_expected_output,
            judge=payload.judge,
            settings=settings,
            conversational=payload.conversational,
        )
        return GoldenPreviewResponse(goldens=goldens)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Golden synthesis failed: {exc}") from exc


@router.post("/import-preview", response_model=GoldenPreviewResponse)
def import_goldens_preview(payload: GoldenImportPreviewRequest) -> GoldenPreviewResponse:
    try:
        goldens, detected_columns = parse_imported_goldens(
            content=payload.content,
            fmt=payload.format,
            column_mapping=payload.column_mapping,
        )
        return GoldenPreviewResponse(goldens=goldens, detected_columns=detected_columns)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse import data: {exc}") from exc


@router.post("/import-file", response_model=GoldenPreviewResponse)
async def import_goldens_file(
    file: UploadFile = File(...),
    format: Optional[Literal["json", "csv", "deepeval"]] = Form(default=None),
) -> GoldenPreviewResponse:
    raw = (await file.read()).decode("utf-8-sig")
    ext = Path(file.filename or "").suffix.lower()
    resolved_fmt: Literal["json", "csv", "deepeval"] = format or ("csv" if ext == ".csv" else "json")
    try:
        goldens, detected_columns = parse_imported_goldens(content=raw, fmt=resolved_fmt)
        return GoldenPreviewResponse(goldens=goldens, detected_columns=detected_columns)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse uploaded file: {exc}") from exc


@router.post("/refine-from-run", response_model=GoldenPreviewResponse)
async def refine_goldens_from_run_route(
    payload: GoldenRefinementRequest,
    run_store: RunStore = Depends(get_run_store),
    settings: Settings = Depends(get_settings_dep),
) -> GoldenPreviewResponse:
    try:
        run = run_store.get_run_detail(payload.run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if payload.case_ids:
        selected = [c for c in run.cases if c.id in set(payload.case_ids)]
    else:
        failed = [c for c in run.cases if not c.passed or c.human_label == "needs_golden_fix"]
        selected = failed or list(run.cases)

    if not selected:
        raise HTTPException(status_code=400, detail="No cases found in run to refine.")

    try:
        goldens = await refine_goldens_from_cases(
            cases=selected,
            mode=payload.mode,
            variants_per_case=payload.variants_per_case,
            judge=payload.judge,
            settings=settings,
        )
        return GoldenPreviewResponse(goldens=goldens)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Golden refinement failed: {exc}") from exc


@router.post("/import-langsmith", response_model=GoldenPreviewResponse)
async def import_goldens_from_langsmith(
    payload: LangSmithImportRequest,
    settings: Settings = Depends(get_settings_dep),
) -> GoldenPreviewResponse:
    try:
        raw_items = await asyncio.to_thread(
            fetch_langsmith_runs_as_goldens,
            settings=settings,
            project_name=payload.project_name,
            limit=payload.limit,
            errors_only=payload.errors_only,
            filter_query=payload.filter_query,
        )
        goldens = [GoldenItem.model_validate(item) for item in raw_items]
        return GoldenPreviewResponse(goldens=goldens)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"LangSmith import failed: {exc}") from exc
