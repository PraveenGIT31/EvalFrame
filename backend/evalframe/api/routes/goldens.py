"""Golden Studio routes: DeepEval Synthesizer (docs, contexts, scratch) + JSON/CSV import."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from evalframe.api.deps import get_settings_dep
from evalframe.config import Settings
from evalframe.engine.golden_studio import (
    parse_imported_goldens,
    synthesize_from_contexts,
    synthesize_from_docs,
    synthesize_from_scratch,
)
from evalframe.models.schemas import (
    GoldenImportPreviewRequest,
    GoldenItem,
    GoldenSynthesisContextsRequest,
    GoldenSynthesisScratchRequest,
    JudgeConfig,
    JudgeProvider,
)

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
