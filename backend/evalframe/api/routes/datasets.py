"""Dataset & Golden CRUD + Export routes."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse

from evalframe.api.deps import get_yaml_store
from evalframe.models.schemas import DatasetCreate, DatasetFile, DatasetSummary, GoldenItem
from evalframe.storage.yaml_store import YamlStore

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.get("", response_model=list[DatasetSummary])
def list_datasets(store: YamlStore = Depends(get_yaml_store)) -> list[DatasetSummary]:
    return store.list_datasets()


@router.post("", response_model=DatasetFile)
def save_dataset(
    payload: DatasetCreate,
    store: YamlStore = Depends(get_yaml_store),
) -> DatasetFile:
    return store.save_dataset(payload)


@router.get("/{dataset_id}", response_model=DatasetFile)
def get_dataset(
    dataset_id: str,
    store: YamlStore = Depends(get_yaml_store),
) -> DatasetFile:
    try:
        return store.get_dataset(dataset_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{dataset_id}/goldens", response_model=DatasetFile)
def append_goldens_to_dataset(
    dataset_id: str,
    goldens: list[GoldenItem],
    store: YamlStore = Depends(get_yaml_store),
) -> DatasetFile:
    try:
        return store.append_goldens(dataset_id, goldens)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{dataset_id}")
def delete_dataset(
    dataset_id: str,
    store: YamlStore = Depends(get_yaml_store),
) -> dict[str, str]:
    try:
        store.delete_dataset(dataset_id)
        return {"status": "deleted", "id": dataset_id}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{dataset_id}/export")
def export_dataset(
    dataset_id: str,
    format: Literal["yaml", "json", "csv"] = Query(default="yaml"),
    store: YamlStore = Depends(get_yaml_store),
) -> PlainTextResponse:
    try:
        content = store.export_dataset(dataset_id, format)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    media_types = {
        "yaml": "application/x-yaml",
        "json": "application/json",
        "csv": "text/csv",
    }
    return PlainTextResponse(
        content=content,
        media_type=media_types[format],
        headers={"Content-Disposition": f'attachment; filename="{dataset_id}.{format}"'},
    )
