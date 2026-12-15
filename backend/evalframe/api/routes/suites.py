"""Evaluation Suite CRUD routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from evalframe.api.deps import get_yaml_store
from evalframe.models.schemas import SuiteCreate, SuiteFile, SuiteSummary
from evalframe.storage.yaml_store import YamlStore

router = APIRouter(prefix="/suites", tags=["suites"])


@router.get("", response_model=list[SuiteSummary])
def list_suites(store: YamlStore = Depends(get_yaml_store)) -> list[SuiteSummary]:
    return store.list_suites()


@router.post("", response_model=SuiteFile)
def save_suite(
    payload: SuiteCreate,
    store: YamlStore = Depends(get_yaml_store),
) -> SuiteFile:
    # Ensure referenced dataset exists
    try:
        store.get_dataset(payload.dataset_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Referenced dataset '{payload.dataset_id}' not found.") from exc
    return store.save_suite(payload)


@router.get("/{suite_id}", response_model=SuiteFile)
def get_suite(
    suite_id: str,
    store: YamlStore = Depends(get_yaml_store),
) -> SuiteFile:
    try:
        return store.get_suite(suite_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{suite_id}")
def delete_suite(
    suite_id: str,
    store: YamlStore = Depends(get_yaml_store),
) -> dict[str, str]:
    try:
        store.delete_suite(suite_id)
        return {"status": "deleted", "id": suite_id}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
