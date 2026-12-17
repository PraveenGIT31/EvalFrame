"""LangSmith tracing, feedback logging, and deep-link URL resolution."""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass
from typing import Any, Iterator, Optional

from evalframe.config import Settings
from evalframe.models.schemas import MetricScoreDTO

logger = logging.getLogger(__name__)


@dataclass
class TraceHandle:
    """Active LangSmith trace handle for a single evaluation test case."""

    enabled: bool
    run_id: Optional[str] = None
    trace_url: Optional[str] = None
    root_run: Any = None


class LangSmithTracer:
    """Manages LangSmith RunTree spans, tracing_context, and DeepEval score feedback."""

    def __init__(self, settings: Settings, project_name: Optional[str] = None, enabled: bool = True) -> None:
        self.settings = settings
        self.project_name = project_name or settings.langsmith_project
        api_key = settings.resolved_langsmith_key
        self.enabled = bool(enabled and settings.langsmith_tracing and api_key)
        self._client: Any = None
        if self.enabled:
            try:
                from langsmith import Client

                self._client = Client(
                    api_key=api_key,
                    api_url=settings.langsmith_endpoint,
                )
            except Exception as exc:
                logger.warning("Failed to initialize LangSmith client; tracing disabled: %s", exc)
                self.enabled = False

    def start_case_trace(
        self,
        *,
        run_id: str,
        suite_id: str,
        suite_name: str,
        dataset_id: str,
        golden_id: str,
        case_index: int,
        input_text: str,
    ) -> TraceHandle:
        if not self.enabled or self._client is None:
            return TraceHandle(enabled=False)
        try:
            from langsmith.run_trees import RunTree

            root_run = RunTree(
                name=f"{suite_name} :: case-{case_index + 1}",
                run_type="chain",
                project_name=self.project_name,
                inputs={"input": input_text, "golden_id": golden_id},
                tags=["evalframe", suite_id, run_id],
                metadata={
                    "evalframe_run_id": run_id,
                    "suite_id": suite_id,
                    "dataset_id": dataset_id,
                    "golden_id": golden_id,
                    "case_index": case_index,
                },
                client=self._client,
            )
            root_run.post()
            return TraceHandle(enabled=True, run_id=str(root_run.id), root_run=root_run)
        except Exception as exc:
            logger.warning("LangSmith start_case_trace failed: %s", exc)
            return TraceHandle(enabled=False)

    @contextlib.contextmanager
    def target_span(self, handle: TraceHandle, target_type: str, input_text: str) -> Iterator[None]:
        """Run target invocation inside a child span + active LangSmith tracing_context."""
        if not handle.enabled or handle.root_run is None:
            yield
            return

        child = None
        try:
            from langsmith.run_helpers import tracing_context

            child = handle.root_run.create_child(
                name=f"target:{target_type}",
                run_type="chain",
                inputs={"input": input_text},
            )
            child.post()
            with tracing_context(
                parent=child,
                project_name=self.project_name,
                enabled=True,
                client=self._client,
            ):
                yield
        except Exception as exc:
            if child is not None:
                try:
                    child.end(error=str(exc))
                    child.patch()
                except Exception:
                    pass
            raise
        else:
            if child is not None:
                try:
                    child.end(outputs={"status": "ok"})
                    child.patch()
                except Exception:
                    pass

    def log_judge_span(
        self,
        handle: TraceHandle,
        *,
        judge_model: str,
        metric_scores: list[MetricScoreDTO],
    ) -> None:
        """Record DeepEval LLM-as-a-judge scores as a child span on the trace."""
        if not handle.enabled or handle.root_run is None:
            return
        try:
            judge_child = handle.root_run.create_child(
                name=f"deepeval_judge:{judge_model}",
                run_type="llm",
                inputs={"metrics": [m.metric_name for m in metric_scores]},
            )
            judge_child.post()
            judge_child.end(
                outputs={
                    "scores": [
                        {
                            "metric": m.metric_name,
                            "score": m.score,
                            "threshold": m.threshold,
                            "passed": m.passed,
                            "reason": m.reason,
                            "error": m.error,
                        }
                        for m in metric_scores
                    ]
                }
            )
            judge_child.patch()
        except Exception as exc:
            logger.warning("LangSmith log_judge_span failed: %s", exc)

    def finish_case_trace(
        self,
        handle: TraceHandle,
        *,
        actual_output: Optional[str],
        retrieval_context: list[str],
        metric_scores: list[MetricScoreDTO],
        error: Optional[str] = None,
    ) -> Optional[str]:
        """Finalize root RunTree, post DeepEval scores as LangSmith Feedback, and return trace URL."""
        if not handle.enabled or handle.root_run is None or self._client is None:
            return None

        try:
            if error:
                handle.root_run.end(error=error)
            else:
                handle.root_run.end(
                    outputs={
                        "actual_output": actual_output,
                        "retrieval_context": retrieval_context,
                    }
                )
            patch_res = handle.root_run.patch()
            if hasattr(patch_res, "result"):
                patch_res.result()
        except Exception as exc:
            logger.warning("LangSmith root_run.patch failed: %s", exc)

        # Post each DeepEval metric as LangSmith Feedback
        for m in metric_scores:
            if m.score is None:
                continue
            try:
                self._client.create_feedback(
                    run_id=handle.root_run.id,
                    key=m.metric_type if m.metric_type != "g_eval" else m.metric_name,
                    score=m.score,
                    value="PASS" if m.passed else "FAIL",
                    comment=m.reason or m.error,
                )
            except Exception as exc:
                logger.warning("LangSmith create_feedback failed for %s: %s", m.metric_name, exc)

        # Resolve clickable trace URL
        try:
            if hasattr(self._client, "runs") and hasattr(self._client.runs, "get_url"):
                url = self._client.runs.get_url(run_id=handle.root_run.id)
                handle.trace_url = url
                return url
        except Exception:
            pass

        try:
            url = self._client.get_run_url(run=handle.root_run, project_name=self.project_name)
            handle.trace_url = url
            return url
        except Exception as exc:
            logger.debug("LangSmith trace URL resolution failed: %s", exc)
            return None

    def post_human_feedback(
        self,
        *,
        run_id: str,
        label: Optional[str],
        note: Optional[str],
    ) -> bool:
        """Post human review feedback onto an existing LangSmith run."""
        if not self.enabled or self._client is None:
            return False
        score_map = {
            "approved": 1.0,
            "golden_updated": 1.0,
            "needs_golden_fix": 0.5,
            "model_bug": 0.0,
        }
        try:
            self._client.create_feedback(
                run_id=run_id,
                key="human_review",
                score=score_map.get(label or "", 0.0) if label else None,
                value=label,
                comment=note,
            )
            return True
        except Exception as exc:
            logger.warning("LangSmith post_human_feedback failed: %s", exc)
            return False


def _extract_text_field(mapping: Any, candidates: tuple[str, ...]) -> Optional[str]:
    if mapping is None:
        return None
    if isinstance(mapping, str):
        return mapping
    if isinstance(mapping, dict):
        for key in candidates:
            if key in mapping and mapping[key] is not None:
                val = mapping[key]
                return val if isinstance(val, str) else str(val)
        if len(mapping) == 1:
            only_val = next(iter(mapping.values()))
            return only_val if isinstance(only_val, str) else str(only_val)
    return str(mapping)


def fetch_langsmith_runs_as_goldens(
    *,
    settings: Settings,
    project_name: Optional[str] = None,
    limit: int = 20,
    errors_only: bool = False,
    filter_query: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Fetch root runs from LangSmith and normalize them into GoldenItem dicts."""
    api_key = settings.resolved_langsmith_key
    if not api_key:
        raise ValueError("LANGSMITH_API_KEY is not configured in .env.")

    from langsmith import Client

    resolved_project = project_name or settings.langsmith_project
    client = Client(api_key=api_key, api_url=settings.langsmith_endpoint)

    list_kwargs: dict[str, Any] = {
        "project_name": resolved_project,
        "is_root": True,
        "limit": limit,
    }
    if errors_only:
        list_kwargs["error"] = True
    if filter_query:
        list_kwargs["filter"] = filter_query

    goldens: list[dict[str, Any]] = []
    for run in client.list_runs(**list_kwargs):
        input_text = _extract_text_field(
            getattr(run, "inputs", None),
            ("input", "question", "prompt", "query", "user_input", "messages"),
        )
        if not input_text:
            continue
        actual_output = _extract_text_field(
            getattr(run, "outputs", None),
            ("actual_output", "output", "answer", "response", "content"),
        )
        raw_ctx = None
        if isinstance(getattr(run, "outputs", None), dict):
            raw_ctx = run.outputs.get("retrieval_context") or run.outputs.get("context")
        if raw_ctx is None and isinstance(getattr(run, "inputs", None), dict):
            raw_ctx = run.inputs.get("context")
        if isinstance(raw_ctx, str):
            ctx_list = [raw_ctx]
        elif isinstance(raw_ctx, list):
            ctx_list = [str(c) for c in raw_ctx]
        else:
            ctx_list = None

        run_err = getattr(run, "error", None)
        comment_parts = [f"Imported from LangSmith run {run.id}"]
        if run_err:
            comment_parts.append(f"Error: {run_err}")

        goldens.append(
            {
                "kind": "single_turn",
                "input": input_text,
                "actual_output": actual_output,
                "retrieval_context": ctx_list,
                "context": ctx_list,
                "source_file": f"langsmith:{resolved_project}",
                "comments": " | ".join(comment_parts),
                "additional_metadata": {
                    "langsmith_run_id": str(run.id),
                    "langsmith_project": resolved_project,
                },
            }
        )
    return goldens
