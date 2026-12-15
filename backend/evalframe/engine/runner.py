"""Async evaluation runner orchestrating Target Adapters, DeepEval metrics, LangSmith, and SSE."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, AsyncIterator, Optional

from deepeval.test_case import ConversationalTestCase, LLMTestCase, ToolCall, Turn

from evalframe.config import Settings
from evalframe.engine.judge_factory import build_judge_model
from evalframe.engine.langsmith_tracer import LangSmithTracer
from evalframe.engine.metric_factory import (
    build_metric,
    evaluate_metric_async,
    is_conversational_metric,
)
from evalframe.engine.target_adapters import (
    TargetInvocationResult,
    invoke_conversation,
    invoke_target,
)
from evalframe.models.schemas import (
    GoldenItem,
    MetricScoreDTO,
    RunDetailDTO,
    SuiteFile,
    ToolCallSpec,
    TurnItem,
)
from evalframe.storage.run_store import RunStore
from evalframe.storage.yaml_store import YamlStore

logger = logging.getLogger(__name__)


class RunEventBus:
    """In-memory pub/sub for streaming live run progress events over SSE."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}

    def subscribe(self, run_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers.setdefault(run_id, []).append(queue)
        return queue

    def unsubscribe(self, run_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(run_id)
        if subs and queue in subs:
            subs.remove(queue)
        if subs == []:
            self._subscribers.pop(run_id, None)

    async def publish(self, run_id: str, event: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(run_id, [])):
            await queue.put(event)

    async def stream(self, run_id: str) -> AsyncIterator[str]:
        queue = self.subscribe(run_id)
        try:
            while True:
                event = await queue.get()
                yield f"data: {json.dumps(event, default=str)}\n\n"
                if event.get("type") in {"run_completed", "run_failed"}:
                    break
        finally:
            self.unsubscribe(run_id, queue)


def _to_deepeval_tools(specs: Optional[list[ToolCallSpec]]) -> Optional[list[ToolCall]]:
    if not specs:
        return None
    return [
        ToolCall(
            name=s.name,
            description=s.description,
            reasoning=s.reasoning,
            output=s.output,
            input_parameters=s.input_parameters,
        )
        for s in specs
    ]


class EvalRunner:
    """Coordinates execution of an evaluation suite across Goldens."""

    def __init__(
        self,
        *,
        settings: Settings,
        yaml_store: YamlStore,
        run_store: RunStore,
        event_bus: Optional[RunEventBus] = None,
    ) -> None:
        self.settings = settings
        self.yaml_store = yaml_store
        self.run_store = run_store
        self.event_bus = event_bus or RunEventBus()

    def prepare_run(
        self,
        *,
        suite_id: str,
        run_name: Optional[str] = None,
        langsmith_enabled: Optional[bool] = None,
        max_cases: Optional[int] = None,
    ) -> tuple[str, SuiteFile, list[GoldenItem], bool]:
        suite = self.yaml_store.get_suite(suite_id)
        dataset = self.yaml_store.get_dataset(suite.dataset_id)
        goldens = dataset.goldens[:max_cases] if max_cases else dataset.goldens
        ls_enabled = suite.langsmith_enabled if langsmith_enabled is None else langsmith_enabled
        ls_project = suite.langsmith_project or self.settings.langsmith_project
        run_row = self.run_store.create_run(
            suite_id=suite.id,
            suite_name=suite.name,
            dataset_id=dataset.id,
            run_name=run_name or f"{suite.name}",
            total_cases=len(goldens),
            suite_snapshot=suite.model_dump(mode="json"),
            langsmith_project=ls_project if ls_enabled else None,
        )
        return run_row.id, suite, goldens, ls_enabled

    async def execute_prepared_run(
        self,
        *,
        run_id: str,
        suite: SuiteFile,
        goldens: list[GoldenItem],
        langsmith_enabled: bool,
    ) -> RunDetailDTO:
        await self.event_bus.publish(
            run_id,
            {"type": "run_started", "run_id": run_id, "total_cases": len(goldens)},
        )

        try:
            judge_model = build_judge_model(suite.judge, self.settings)
            tracer = LangSmithTracer(
                self.settings,
                project_name=suite.langsmith_project or self.settings.langsmith_project,
                enabled=langsmith_enabled,
            )
            semaphore = asyncio.Semaphore(suite.concurrency)

            async def _eval_one(idx: int, golden: GoldenItem) -> None:
                async with semaphore:
                    trace_handle = tracer.start_case_trace(
                        run_id=run_id,
                        suite_id=suite.id,
                        suite_name=suite.name,
                        dataset_id=suite.dataset_id,
                        golden_id=golden.id,
                        case_index=idx,
                        input_text=golden.input,
                    )
                    target_res: Optional[TargetInvocationResult] = None
                    case_turns: list[TurnItem] = []
                    case_latency: Optional[float] = None
                    case_error: Optional[str] = None
                    metric_scores: list[MetricScoreDTO] = []

                    has_conv_metrics = any(is_conversational_metric(m.type) for m in suite.metrics)
                    is_conv_case = golden.kind == "conversational" or bool(golden.turns) or has_conv_metrics

                    try:
                        if is_conv_case and (golden.turns or golden.scenario):
                            with tracer.target_span(trace_handle, suite.target.type.value, golden.input):
                                case_turns, case_latency = await invoke_conversation(
                                    suite.target, golden, self.settings.data_dir
                                )
                            # Derive summary single-turn view from final assistant turn if present
                            assistant_turns = [t for t in case_turns if t.role == "assistant"]
                            last_asst = assistant_turns[-1] if assistant_turns else None
                            target_res = TargetInvocationResult(
                                actual_output=last_asst.content if last_asst else "",
                                retrieval_context=(last_asst.retrieval_context or []) if last_asst else [],
                                tools_called=(last_asst.tools_called or []) if last_asst else [],
                                latency_ms=case_latency,
                            )
                        else:
                            with tracer.target_span(trace_handle, suite.target.type.value, golden.input):
                                target_res = await invoke_target(
                                    suite.target, golden, self.settings.data_dir
                                )
                            case_latency = target_res.latency_ms
                            case_turns = [
                                TurnItem(role="user", content=golden.input),
                                TurnItem(
                                    role="assistant",
                                    content=target_res.actual_output,
                                    retrieval_context=target_res.retrieval_context or None,
                                    tools_called=target_res.tools_called or None,
                                ),
                            ]

                        single_tc = LLMTestCase(
                            input=golden.input,
                            actual_output=target_res.actual_output,
                            expected_output=golden.expected_output,
                            context=golden.context,
                            retrieval_context=target_res.retrieval_context or golden.retrieval_context,
                            tools_called=_to_deepeval_tools(target_res.tools_called),
                            expected_tools=_to_deepeval_tools(golden.expected_tools),
                        )
                        conv_tc = ConversationalTestCase(
                            turns=[
                                Turn(
                                    role=t.role,
                                    content=t.content,
                                    retrieval_context=t.retrieval_context,
                                    tools_called=_to_deepeval_tools(t.tools_called),
                                )
                                for t in case_turns
                            ],
                            scenario=golden.scenario,
                            expected_outcome=golden.expected_outcome,
                            chatbot_role=golden.chatbot_role,
                            user_description=golden.user_description,
                            context=golden.context,
                            expected_tools=_to_deepeval_tools(golden.expected_tools),
                        )

                        # Build fresh metric instances per case so concurrent tasks don't mutate shared state
                        metric_tasks = [
                            evaluate_metric_async(
                                m_cfg,
                                build_metric(m_cfg, judge_model),
                                conv_tc if is_conversational_metric(m_cfg.type) else single_tc,
                            )
                            for m_cfg in suite.metrics
                        ]
                        if metric_tasks:
                            metric_scores = list(await asyncio.gather(*metric_tasks))
                            tracer.log_judge_span(
                                trace_handle,
                                judge_model=suite.judge.model,
                                metric_scores=metric_scores,
                            )
                    except Exception as exc:
                        logger.exception("Error evaluating case %s in run %s", golden.id, run_id)
                        case_error = str(exc)

                    trace_url = tracer.finish_case_trace(
                        trace_handle,
                        actual_output=target_res.actual_output if target_res else None,
                        retrieval_context=target_res.retrieval_context if target_res else [],
                        metric_scores=metric_scores,
                        error=case_error,
                    )

                    all_metrics_passed = (
                        all(ms.passed for ms in metric_scores) if metric_scores else True
                    )
                    case_passed = case_error is None and all_metrics_passed

                    case_dto = self.run_store.add_case_result(
                        run_id=run_id,
                        golden_id=golden.id,
                        case_index=idx,
                        input_text=golden.input,
                        expected_output=golden.expected_output,
                        actual_output=target_res.actual_output if target_res else None,
                        context=golden.context or [],
                        retrieval_context=(
                            target_res.retrieval_context
                            if target_res
                            else (golden.retrieval_context or [])
                        ),
                        tools_called=[
                            t.model_dump(mode="json")
                            for t in (target_res.tools_called if target_res else [])
                        ],
                        expected_tools=[
                            t.model_dump(mode="json") for t in (golden.expected_tools or [])
                        ],
                        turns=[t.model_dump(mode="json") for t in case_turns] if is_conv_case else [],
                        passed=case_passed,
                        latency_ms=case_latency,
                        error=case_error,
                        langsmith_run_id=trace_handle.run_id,
                        langsmith_trace_url=trace_url,
                        metric_scores=metric_scores,
                    )
                    await self.event_bus.publish(
                        run_id,
                        {"type": "case_completed", "run_id": run_id, "case": case_dto.model_dump(mode="json")},
                    )

            await asyncio.gather(*[_eval_one(i, g) for i, g in enumerate(goldens)])
            summary = self.run_store.finalize_run(run_id, status="completed")
            await self.event_bus.publish(
                run_id,
                {"type": "run_completed", "run_id": run_id, "summary": summary.model_dump(mode="json")},
            )
            return self.run_store.get_run_detail(run_id)
        except Exception as exc:
            logger.exception("Run %s failed", run_id)
            summary = self.run_store.finalize_run(run_id, status="failed", error=str(exc))
            await self.event_bus.publish(
                run_id,
                {"type": "run_failed", "run_id": run_id, "error": str(exc), "summary": summary.model_dump(mode="json")},
            )
            return self.run_store.get_run_detail(run_id)

    async def run_suite(
        self,
        *,
        suite_id: str,
        run_name: Optional[str] = None,
        langsmith_enabled: Optional[bool] = None,
        max_cases: Optional[int] = None,
    ) -> RunDetailDTO:
        """Convenience method to prepare and run a suite to completion (used by CLI & tests)."""
        run_id, suite, goldens, ls_enabled = self.prepare_run(
            suite_id=suite_id,
            run_name=run_name,
            langsmith_enabled=langsmith_enabled,
            max_cases=max_cases,
        )
        return await self.execute_prepared_run(
            run_id=run_id,
            suite=suite,
            goldens=goldens,
            langsmith_enabled=ls_enabled,
        )
