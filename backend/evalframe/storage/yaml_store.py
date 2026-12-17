"""Git-tracked YAML/JSON store for Datasets (Goldens) and Evaluation Suites."""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

import yaml

from evalframe.models.schemas import (
    DatasetCreate,
    DatasetFile,
    DatasetSummary,
    GoldenItem,
    SuiteCreate,
    SuiteFile,
    SuiteSummary,
)


def slugify_id(raw: str) -> str:
    """Convert a human name or id into a safe filesystem slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", raw.strip().lower()).strip("_")
    return cleaned or "item"


def _find_item_file(directory: Path, item_id: str) -> Optional[Path]:
    safe_id = slugify_id(item_id)
    for ext in ("yaml", "yml", "json"):
        candidate = directory / f"{safe_id}.{ext}"
        if candidate.exists():
            return candidate
    # Fallback scan by parsed `id` field in case filename differs
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in {".yaml", ".yml", ".json"}:
            continue
        try:
            data = _load_raw(path)
            if isinstance(data, dict) and data.get("id") == item_id:
                return path
        except Exception:
            continue
    return None


def _load_raw(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    return yaml.safe_load(text) or {}


def _dump_raw(path: Path, data: dict, fmt: Literal["yaml", "json"]) -> None:
    if fmt == "json":
        path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    else:
        path.write_text(
            yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=False),
            encoding="utf-8",
        )


class YamlStore:
    """Reads and writes Datasets and Suites as Git-friendly YAML/JSON files."""

    def __init__(self, datasets_dir: Path, suites_dir: Path) -> None:
        self.datasets_dir = datasets_dir
        self.suites_dir = suites_dir
        self.datasets_dir.mkdir(parents=True, exist_ok=True)
        self.suites_dir.mkdir(parents=True, exist_ok=True)

    # ---------------- Datasets ----------------

    def list_datasets(self) -> list[DatasetSummary]:
        summaries: list[DatasetSummary] = []
        for path in sorted(self.datasets_dir.iterdir()):
            if path.suffix.lower() not in {".yaml", ".yml", ".json"}:
                continue
            try:
                ds = DatasetFile.model_validate(_load_raw(path))
                fmt: Literal["yaml", "json"] = "json" if path.suffix.lower() == ".json" else "yaml"
                summaries.append(
                    DatasetSummary(
                        id=ds.id,
                        name=ds.name,
                        description=ds.description,
                        tags=ds.tags,
                        golden_count=len(ds.goldens),
                        file_path=str(path),
                        format=fmt,
                        updated_at=ds.updated_at,
                    )
                )
            except Exception:
                continue
        summaries.sort(
            key=lambda s: s.updated_at if s.updated_at.tzinfo else s.updated_at.replace(tzinfo=timezone.utc),
            reverse=True,
        )
        return summaries

    def get_dataset(self, dataset_id: str) -> DatasetFile:
        path = _find_item_file(self.datasets_dir, dataset_id)
        if not path:
            raise FileNotFoundError(f"Dataset '{dataset_id}' not found.")
        return DatasetFile.model_validate(_load_raw(path))

    def save_dataset(self, payload: DatasetCreate) -> DatasetFile:
        ds_id = slugify_id(payload.id or payload.name)
        existing_path = _find_item_file(self.datasets_dir, ds_id)
        now = datetime.now(timezone.utc)
        created_at = now
        if existing_path:
            try:
                created_at = DatasetFile.model_validate(_load_raw(existing_path)).created_at
            except Exception:
                pass

        dataset = DatasetFile(
            id=ds_id,
            name=payload.name,
            description=payload.description,
            tags=payload.tags,
            goldens=payload.goldens,
            created_at=created_at,
            updated_at=now,
        )
        ext = "json" if payload.format == "json" else "yaml"
        target_path = self.datasets_dir / f"{ds_id}.{ext}"
        if existing_path and existing_path != target_path and existing_path.exists():
            existing_path.unlink()
        _dump_raw(target_path, dataset.model_dump(mode="json"), payload.format)
        return dataset

    def append_goldens(self, dataset_id: str, goldens: list[GoldenItem]) -> DatasetFile:
        existing = self.get_dataset(dataset_id)
        path = _find_item_file(self.datasets_dir, dataset_id)
        fmt: Literal["yaml", "json"] = "json" if path and path.suffix.lower() == ".json" else "yaml"
        updated = DatasetCreate(
            id=existing.id,
            name=existing.name,
            description=existing.description,
            tags=existing.tags,
            goldens=[*existing.goldens, *goldens],
            format=fmt,
        )
        return self.save_dataset(updated)

    def upsert_golden(self, dataset_id: str, golden: GoldenItem) -> DatasetFile:
        """Update an existing Golden in-place by ID, or append if not found."""
        existing = self.get_dataset(dataset_id)
        path = _find_item_file(self.datasets_dir, dataset_id)
        fmt: Literal["yaml", "json"] = "json" if path and path.suffix.lower() == ".json" else "yaml"
        replaced = False
        new_goldens: list[GoldenItem] = []
        for g in existing.goldens:
            if g.id == golden.id:
                new_goldens.append(golden)
                replaced = True
            else:
                new_goldens.append(g)
        if not replaced:
            new_goldens.append(golden)
        updated = DatasetCreate(
            id=existing.id,
            name=existing.name,
            description=existing.description,
            tags=existing.tags,
            goldens=new_goldens,
            format=fmt,
        )
        return self.save_dataset(updated)

    def delete_dataset(self, dataset_id: str) -> None:
        path = _find_item_file(self.datasets_dir, dataset_id)
        if not path:
            raise FileNotFoundError(f"Dataset '{dataset_id}' not found.")
        path.unlink()

    def export_dataset(self, dataset_id: str, fmt: Literal["json", "csv", "yaml"]) -> str:
        ds = self.get_dataset(dataset_id)
        if fmt == "yaml":
            return yaml.safe_dump(
                ds.model_dump(mode="json"),
                sort_keys=False,
                allow_unicode=True,
                default_flow_style=False,
            )
        if fmt == "json":
            return json.dumps([g.model_dump(mode="json") for g in ds.goldens], indent=2)
        # CSV export compatible with DeepEval / tabular editors
        buf = io.StringIO()
        fieldnames = [
            "id",
            "input",
            "expected_output",
            "actual_output",
            "context",
            "retrieval_context",
            "source_file",
            "comments",
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for g in ds.goldens:
            writer.writerow(
                {
                    "id": g.id,
                    "input": g.input,
                    "expected_output": g.expected_output or "",
                    "actual_output": g.actual_output or "",
                    "context": json.dumps(g.context or []),
                    "retrieval_context": json.dumps(g.retrieval_context or []),
                    "source_file": g.source_file or "",
                    "comments": g.comments or "",
                }
            )
        return buf.getvalue()

    # ---------------- Suites ----------------

    def list_suites(self) -> list[SuiteSummary]:
        summaries: list[SuiteSummary] = []
        for path in sorted(self.suites_dir.iterdir()):
            if path.suffix.lower() not in {".yaml", ".yml", ".json"}:
                continue
            try:
                suite = SuiteFile.model_validate(_load_raw(path))
                summaries.append(
                    SuiteSummary(
                        id=suite.id,
                        name=suite.name,
                        description=suite.description,
                        dataset_id=suite.dataset_id,
                        target_type=suite.target.type,
                        judge_provider=suite.judge.provider,
                        judge_model=suite.judge.model,
                        metric_count=len(suite.metrics),
                        langsmith_enabled=suite.langsmith_enabled,
                        file_path=str(path),
                        updated_at=suite.updated_at,
                    )
                )
            except Exception:
                continue
        summaries.sort(
            key=lambda s: s.updated_at if s.updated_at.tzinfo else s.updated_at.replace(tzinfo=timezone.utc),
            reverse=True,
        )
        return summaries

    def get_suite(self, suite_id: str) -> SuiteFile:
        path = _find_item_file(self.suites_dir, suite_id)
        if not path:
            raise FileNotFoundError(f"Suite '{suite_id}' not found.")
        return SuiteFile.model_validate(_load_raw(path))

    def save_suite(self, payload: SuiteCreate) -> SuiteFile:
        suite_id = slugify_id(payload.id or payload.name)
        existing_path = _find_item_file(self.suites_dir, suite_id)
        now = datetime.now(timezone.utc)
        created_at = now
        if existing_path:
            try:
                created_at = SuiteFile.model_validate(_load_raw(existing_path)).created_at
            except Exception:
                pass

        suite = SuiteFile(
            id=suite_id,
            name=payload.name,
            description=payload.description,
            dataset_id=payload.dataset_id,
            target=payload.target,
            judge=payload.judge,
            metrics=payload.metrics,
            concurrency=payload.concurrency,
            langsmith_enabled=payload.langsmith_enabled,
            langsmith_project=payload.langsmith_project,
            tags=payload.tags,
            created_at=created_at,
            updated_at=now,
        )
        target_path = self.suites_dir / f"{suite_id}.yaml"
        if existing_path and existing_path != target_path and existing_path.exists():
            existing_path.unlink()
        _dump_raw(target_path, suite.model_dump(mode="json"), "yaml")
        return suite

    def delete_suite(self, suite_id: str) -> None:
        path = _find_item_file(self.suites_dir, suite_id)
        if not path:
            raise FileNotFoundError(f"Suite '{suite_id}' not found.")
        path.unlink()
