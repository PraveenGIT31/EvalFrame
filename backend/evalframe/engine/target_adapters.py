"""Pluggable Target Adapters for static datasets, HTTP APIs, and Python callables."""

from __future__ import annotations

import asyncio
import importlib
import importlib.util
import inspect
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import httpx

from evalframe.models.schemas import GoldenItem, TargetConfig, TargetType, ToolCallSpec, TurnItem

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


@dataclass
class TargetInvocationResult:
    """Normalized output returned by any Target Adapter."""

    actual_output: str
    retrieval_context: list[str] = field(default_factory=list)
    tools_called: list[ToolCallSpec] = field(default_factory=list)
    latency_ms: float = 0.0
    raw_response: Optional[Any] = None


def _expand_env_vars(value: str) -> str:
    return _ENV_PATTERN.sub(lambda m: os.environ.get(m.group(1), ""), value)


def _extract_dot_path(payload: Any, path: Optional[str]) -> Any:
    if not path or payload is None:
        return None
    current = payload
    for segment in path.split("."):
        if isinstance(current, dict) and segment in current:
            current = current[segment]
        else:
            return None
    return current


def _normalize_tools(raw_tools: Any) -> list[ToolCallSpec]:
    if not raw_tools:
        return []
    normalized: list[ToolCallSpec] = []
    for item in raw_tools:
        if isinstance(item, ToolCallSpec):
            normalized.append(item)
        elif isinstance(item, dict):
            normalized.append(ToolCallSpec.model_validate(item))
        elif isinstance(item, str):
            normalized.append(ToolCallSpec(name=item))
    return normalized


def _normalize_contexts(raw_ctx: Any) -> list[str]:
    if not raw_ctx:
        return []
    if isinstance(raw_ctx, str):
        return [raw_ctx]
    if isinstance(raw_ctx, list):
        return [str(c) for c in raw_ctx]
    return [str(raw_ctx)]


def _load_python_target(callable_ref: str, workspace_root: Path) -> Any:
    """Load `module.path:fn` or `path/to/file.py:fn`."""
    if ":" not in callable_ref:
        raise ValueError(
            f"Invalid callable_ref '{callable_ref}'. Expected 'module.path:func' or 'file.py:func'."
        )
    module_part, attr_name = callable_ref.rsplit(":", 1)
    if module_part.endswith(".py") or "/" in module_part or "\\" in module_part:
        file_path = Path(module_part)
        if not file_path.is_absolute():
            file_path = (workspace_root / file_path).resolve()
        if not file_path.exists():
            raise FileNotFoundError(f"Python target file not found: {file_path}")
        spec = importlib.util.spec_from_file_location(f"evalframe_target_{file_path.stem}", file_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Unable to load module spec from {file_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    else:
        module = importlib.import_module(module_part)

    target = getattr(module, attr_name, None)
    if target is None:
        raise AttributeError(f"Attribute '{attr_name}' not found in '{module_part}'.")
    return target


def _normalize_target_output(raw: Any, golden: GoldenItem, latency_ms: float) -> TargetInvocationResult:
    if isinstance(raw, str):
        return TargetInvocationResult(
            actual_output=raw,
            retrieval_context=list(golden.retrieval_context or []),
            tools_called=list(golden.tools_called or []),
            latency_ms=latency_ms,
            raw_response=raw,
        )
    if isinstance(raw, dict):
        output_text = raw.get("actual_output") or raw.get("output") or raw.get("answer") or ""
        ctx = raw.get("retrieval_context")
        if ctx is None:
            ctx = golden.retrieval_context or []
        tools = raw.get("tools_called")
        if tools is None:
            tools = golden.tools_called or []
        return TargetInvocationResult(
            actual_output=str(output_text),
            retrieval_context=_normalize_contexts(ctx),
            tools_called=_normalize_tools(tools),
            latency_ms=latency_ms,
            raw_response=raw,
        )
    # Support AIMessage-like or Pydantic objects with .content
    content = getattr(raw, "content", None)
    return TargetInvocationResult(
        actual_output=str(content if content is not None else raw),
        retrieval_context=list(golden.retrieval_context or []),
        tools_called=list(golden.tools_called or []),
        latency_ms=latency_ms,
        raw_response=raw,
    )


async def _invoke_live_turn(
    target: TargetConfig,
    *,
    prompt: str,
    context: Optional[list[str]],
    history: Optional[list[dict[str, Any]]],
    fallback_retrieval: Optional[list[str]],
    fallback_tools: Optional[list[ToolCallSpec]],
    workspace_root: Path,
) -> TargetInvocationResult:
    """Invoke HTTP or Python callable target for one turn (single-turn or multi-turn)."""
    t0 = time.perf_counter()

    if target.type == TargetType.HTTP:
        assert target.url is not None
        headers = {k: _expand_env_vars(v) for k, v in target.headers.items()}
        payload: dict[str, Any] = {**target.extra_payload, target.input_field: prompt}
        if context is not None and "context" not in payload:
            payload["context"] = context
        if history is not None and "messages" not in payload:
            payload["messages"] = history

        async with httpx.AsyncClient(timeout=target.timeout_seconds) as client:
            if target.method == "GET":
                resp = await client.get(target.url, params={target.input_field: prompt}, headers=headers)
            else:
                resp = await client.post(target.url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        actual = _extract_dot_path(data, target.actual_output_path)
        if actual is None and isinstance(data, str):
            actual = data
        retrieval_ctx = _extract_dot_path(data, target.retrieval_context_path)
        tools_called = _extract_dot_path(data, target.tools_called_path)
        return TargetInvocationResult(
            actual_output=str(actual if actual is not None else ""),
            retrieval_context=_normalize_contexts(
                retrieval_ctx if retrieval_ctx is not None else fallback_retrieval
            ),
            tools_called=_normalize_tools(
                tools_called if tools_called is not None else fallback_tools
            ),
            latency_ms=latency_ms,
            raw_response=data,
        )

    if target.type == TargetType.PYTHON_CALLABLE:
        assert target.callable_ref is not None
        fn = _load_python_target(target.callable_ref, workspace_root)
        if hasattr(fn, "ainvoke"):
            invoke_payload: dict[str, Any] = {"input": prompt, "context": context}
            if history is not None:
                invoke_payload["messages"] = history
            raw = await fn.ainvoke(invoke_payload)
        elif hasattr(fn, "invoke") and not callable(fn):
            invoke_payload = {"input": prompt, "context": context}
            if history is not None:
                invoke_payload["messages"] = history
            raw = await asyncio.to_thread(fn.invoke, invoke_payload)
        elif inspect.iscoroutinefunction(fn):
            sig = inspect.signature(fn)
            if "history" in sig.parameters:
                raw = await fn(prompt, context=context, history=history)
            elif len(sig.parameters) >= 2:
                raw = await fn(prompt, context)
            else:
                raw = await fn(prompt)
        elif callable(fn):
            sig = inspect.signature(fn)
            if "history" in sig.parameters:
                raw = await asyncio.to_thread(fn, prompt, context=context, history=history)
            elif len(sig.parameters) >= 2:
                raw = await asyncio.to_thread(fn, prompt, context)
            else:
                raw = await asyncio.to_thread(fn, prompt)
        else:
            raise TypeError(f"Loaded target '{target.callable_ref}' is neither callable nor a Runnable.")

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        dummy_golden = GoldenItem(
            input=prompt,
            context=context,
            retrieval_context=fallback_retrieval,
            tools_called=fallback_tools,
        )
        return _normalize_target_output(raw, dummy_golden, latency_ms)

    raise ValueError(f"Unsupported live target adapter type: {target.type}")


async def invoke_target(
    target: TargetConfig,
    golden: GoldenItem,
    workspace_root: Path,
) -> TargetInvocationResult:
    """Execute or read the System Under Test for a single-turn Golden."""
    if target.type == TargetType.STATIC:
        if golden.actual_output is None:
            raise ValueError(
                f"Golden '{golden.id}' has no 'actual_output' for static evaluation. "
                "Either populate actual_output on the Golden or switch Target Adapter to HTTP / Python Callable."
            )
        return TargetInvocationResult(
            actual_output=golden.actual_output,
            retrieval_context=list(golden.retrieval_context or []),
            tools_called=list(golden.tools_called or []),
            latency_ms=0.0,
        )

    return await _invoke_live_turn(
        target,
        prompt=golden.input,
        context=golden.context,
        history=None,
        fallback_retrieval=golden.retrieval_context,
        fallback_tools=golden.tools_called,
        workspace_root=workspace_root,
    )


async def invoke_conversation(
    target: TargetConfig,
    golden: GoldenItem,
    workspace_root: Path,
) -> tuple[list[TurnItem], float]:
    """Execute or read a multi-turn conversation for a Conversational Golden."""
    if target.type == TargetType.STATIC:
        if not golden.turns:
            raise ValueError(
                f"Conversational Golden '{golden.id}' has no 'turns' for static evaluation."
            )
        return list(golden.turns), 0.0

    # For live targets, replay scripted user turns (or synthesize a kickoff user turn from scenario/input)
    user_prompts = [t.content for t in (golden.turns or []) if t.role == "user"]
    if not user_prompts:
        kickoff = golden.input or golden.scenario or ""
        if not kickoff:
            raise ValueError(f"Conversational Golden '{golden.id}' has no user turns or scenario.")
        user_prompts = [kickoff]

    result_turns: list[TurnItem] = []
    history: list[dict[str, Any]] = []
    total_latency = 0.0

    for prompt in user_prompts:
        result_turns.append(TurnItem(role="user", content=prompt))
        res = await _invoke_live_turn(
            target,
            prompt=prompt,
            context=golden.context,
            history=list(history),
            fallback_retrieval=golden.retrieval_context,
            fallback_tools=None,
            workspace_root=workspace_root,
        )
        total_latency += res.latency_ms
        history.append({"role": "user", "content": prompt})
        history.append({"role": "assistant", "content": res.actual_output})
        result_turns.append(
            TurnItem(
                role="assistant",
                content=res.actual_output,
                retrieval_context=res.retrieval_context or None,
                tools_called=res.tools_called or None,
            )
        )

    return result_turns, round(total_latency, 2)
