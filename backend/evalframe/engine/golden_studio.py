"""Golden Studio: DeepEval Synthesizer integration and JSON/CSV/DeepEval importers."""

from __future__ import annotations

import asyncio
import csv
import io
import json
from pathlib import Path
from typing import Any, Literal, Optional

from deepeval.dataset import Golden
from deepeval.synthesizer import Synthesizer

from evalframe.config import Settings
from evalframe.engine.judge_factory import build_judge_model
from evalframe.models.schemas import GoldenItem, JudgeConfig, ToolCallSpec


def _to_tool_specs(raw_tools: Any) -> Optional[list[ToolCallSpec]]:
    if not raw_tools:
        return None
    specs: list[ToolCallSpec] = []
    for t in raw_tools:
        if isinstance(t, dict):
            specs.append(ToolCallSpec.model_validate(t))
        elif hasattr(t, "name"):
            specs.append(
                ToolCallSpec(
                    name=getattr(t, "name"),
                    description=getattr(t, "description", None),
                    reasoning=getattr(t, "reasoning", None),
                    output=getattr(t, "output", None),
                    input_parameters=getattr(t, "input_parameters", None),
                )
            )
    return specs or None


def deepeval_golden_to_item(golden: Golden) -> GoldenItem:
    """Convert a DeepEval Golden object into EvalFrame's GoldenItem schema."""
    return GoldenItem(
        input=golden.input,
        expected_output=getattr(golden, "expected_output", None),
        context=getattr(golden, "context", None),
        actual_output=getattr(golden, "actual_output", None),
        retrieval_context=getattr(golden, "retrieval_context", None),
        tools_called=_to_tool_specs(getattr(golden, "tools_called", None)),
        expected_tools=_to_tool_specs(getattr(golden, "expected_tools", None)),
        source_file=getattr(golden, "source_file", None),
        comments=getattr(golden, "comments", None),
        additional_metadata=dict(getattr(golden, "additional_metadata", None) or {}),
        custom_column_key_values=dict(getattr(golden, "custom_column_key_values", None) or {}),
    )


def _create_synthesizer(judge: JudgeConfig, settings: Settings) -> Synthesizer:
    model = build_judge_model(judge, settings)
    return Synthesizer(model=model)


async def synthesize_from_docs(
    *,
    document_paths: list[str],
    include_expected_output: bool,
    max_goldens_per_context: int,
    judge: JudgeConfig,
    settings: Settings,
) -> list[GoldenItem]:
    """Generate synthetic Goldens from uploaded document paths via DeepEval Synthesizer."""

    def _run() -> list[Golden]:
        synthesizer = _create_synthesizer(judge, settings)
        return synthesizer.generate_goldens_from_docs(
            document_paths=document_paths,
            include_expected_output=include_expected_output,
            max_goldens_per_context=max_goldens_per_context,
        )

    goldens = await asyncio.to_thread(_run)
    return [deepeval_golden_to_item(g) for g in goldens]


async def synthesize_from_contexts(
    *,
    contexts: list[list[str]],
    include_expected_output: bool,
    max_goldens_per_context: int,
    source_files: Optional[list[str]],
    judge: JudgeConfig,
    settings: Settings,
) -> list[GoldenItem]:
    """Generate synthetic Goldens from explicit text contexts via DeepEval Synthesizer."""

    def _run() -> list[Golden]:
        synthesizer = _create_synthesizer(judge, settings)
        kwargs: dict[str, Any] = {
            "contexts": contexts,
            "include_expected_output": include_expected_output,
            "max_goldens_per_context": max_goldens_per_context,
        }
        if source_files and len(source_files) == len(contexts):
            kwargs["source_files"] = source_files
        return synthesizer.generate_goldens_from_contexts(**kwargs)

    goldens = await asyncio.to_thread(_run)
    return [deepeval_golden_to_item(g) for g in goldens]


async def synthesize_from_scratch(
    *,
    num_goldens: int,
    scenario: Optional[str],
    task: Optional[str],
    input_format: Optional[str],
    expected_output_format: Optional[str],
    include_expected_output: bool,
    judge: JudgeConfig,
    settings: Settings,
) -> list[GoldenItem]:
    """Generate synthetic Goldens from scratch via DeepEval Synthesizer."""

    def _run() -> list[Golden]:
        from deepeval.synthesizer.config import StylingConfig

        styling_kwargs = {
            k: v
            for k, v in {
                "scenario": scenario,
                "task": task,
                "input_format": input_format,
                "expected_output_format": expected_output_format,
            }.items()
            if v
        }
        synthesizer = (
            Synthesizer(
                model=build_judge_model(judge, settings),
                styling_config=StylingConfig(**styling_kwargs),
            )
            if styling_kwargs
            else _create_synthesizer(judge, settings)
        )
        return synthesizer.generate_goldens_from_scratch(
            num_goldens=num_goldens,
            include_expected_output=include_expected_output,
        )

    goldens = await asyncio.to_thread(_run)
    return [deepeval_golden_to_item(g) for g in goldens]


def _coerce_string_list(value: Any) -> Optional[list[str]]:
    if value is None or value == "":
        return None
    if isinstance(value, list):
        return [str(v) for v in value if str(v).strip()]
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(v) for v in parsed]
            except json.JSONDecodeError:
                pass
        if "||" in stripped:
            return [part.strip() for part in stripped.split("||") if part.strip()]
        return [stripped]
    return [str(value)]


def _coerce_tools(value: Any) -> Optional[list[ToolCallSpec]]:
    if not value:
        return None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return [ToolCallSpec(name=value)]
    if isinstance(value, list):
        out: list[ToolCallSpec] = []
        for item in value:
            if isinstance(item, dict):
                out.append(ToolCallSpec.model_validate(item))
            elif isinstance(item, str):
                out.append(ToolCallSpec(name=item))
        return out or None
    return None


def _map_row_to_golden(row: dict[str, Any], column_mapping: dict[str, str]) -> GoldenItem:
    """Map an arbitrary dict row into GoldenItem using optional column_mapping (`golden_field: source_col`)."""
    def pick(field_name: str, *fallbacks: str) -> Any:
        mapped_col = column_mapping.get(field_name)
        if mapped_col and mapped_col in row:
            return row[mapped_col]
        for candidate in (field_name, *fallbacks):
            if candidate in row and row[candidate] not in (None, ""):
                return row[candidate]
        return None

    input_val = pick("input", "question", "prompt", "query", "user_input")
    if not input_val or not str(input_val).strip():
        raise ValueError("Row is missing required 'input' field (or mapped equivalent).")

    expected_val = pick("expected_output", "expected", "answer", "ground_truth", "reference")
    actual_val = pick("actual_output", "output", "response", "prediction")
    ctx_val = pick("context", "contexts", "documents")
    ret_ctx_val = pick("retrieval_context", "retrieved_contexts")
    tools_called_val = pick("tools_called")
    expected_tools_val = pick("expected_tools")
    source_file = pick("source_file", "source")
    comments = pick("comments", "notes")
    item_id = pick("id")

    kwargs: dict[str, Any] = {
        "input": str(input_val).strip(),
        "expected_output": str(expected_val) if expected_val is not None else None,
        "actual_output": str(actual_val) if actual_val is not None else None,
        "context": _coerce_string_list(ctx_val),
        "retrieval_context": _coerce_string_list(ret_ctx_val),
        "tools_called": _coerce_tools(tools_called_val),
        "expected_tools": _coerce_tools(expected_tools_val),
        "source_file": str(source_file) if source_file is not None else None,
        "comments": str(comments) if comments is not None else None,
    }
    if item_id:
        kwargs["id"] = str(item_id)
    return GoldenItem(**kwargs)


def parse_imported_goldens(
    *,
    content: str,
    fmt: Literal["json", "csv", "deepeval"],
    column_mapping: Optional[dict[str, str]] = None,
) -> tuple[list[GoldenItem], list[str]]:
    """Parse JSON, CSV, or native DeepEval JSON into staged GoldenItem records + detected source columns."""
    mapping = column_mapping or {}
    rows: list[dict[str, Any]] = []

    if fmt in ("json", "deepeval"):
        parsed = json.loads(content)
        if isinstance(parsed, dict):
            if "goldens" in parsed and isinstance(parsed["goldens"], list):
                rows = parsed["goldens"]
            elif "test_cases" in parsed and isinstance(parsed["test_cases"], list):
                rows = parsed["test_cases"]
            elif "data" in parsed and isinstance(parsed["data"], list):
                rows = parsed["data"]
            else:
                rows = [parsed]
        elif isinstance(parsed, list):
            rows = parsed
        else:
            raise ValueError("JSON import must be an array of objects or an object containing 'goldens'.")
    elif fmt == "csv":
        reader = csv.DictReader(io.StringIO(content))
        rows = [dict(r) for r in reader]
    else:
        raise ValueError(f"Unsupported import format: {fmt}")

    detected_columns = list(dict.fromkeys(k for r in rows if isinstance(r, dict) for k in r.keys()))
    goldens = [_map_row_to_golden(r, mapping) for r in rows]
    return goldens, detected_columns
