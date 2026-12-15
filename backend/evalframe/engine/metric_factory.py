"""Factory and async execution helpers for DeepEval metrics."""

from __future__ import annotations

import asyncio
from typing import Any

from deepeval.metrics import (
    AnswerRelevancyMetric,
    BiasMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    ContextualRelevancyMetric,
    FaithfulnessMetric,
    GEval,
    HallucinationMetric,
    ToolCorrectnessMetric,
    ToxicityMetric,
)
from deepeval.test_case import LLMTestCase, SingleTurnParams

from evalframe.models.schemas import MetricConfig, MetricScoreDTO, MetricType

_PARAM_MAP: dict[str, SingleTurnParams] = {
    "input": SingleTurnParams.INPUT,
    "actual_output": SingleTurnParams.ACTUAL_OUTPUT,
    "expected_output": SingleTurnParams.EXPECTED_OUTPUT,
    "context": SingleTurnParams.CONTEXT,
    "retrieval_context": SingleTurnParams.RETRIEVAL_CONTEXT,
    "tools_called": SingleTurnParams.TOOLS_CALLED,
    "expected_tools": SingleTurnParams.EXPECTED_TOOLS,
}


def build_metric(config: MetricConfig, judge_model: Any) -> Any:
    """Instantiate a DeepEval metric from a MetricConfig and judge model."""
    common_kwargs = {
        "threshold": config.threshold,
        "model": judge_model,
        "include_reason": config.include_reason,
        "strict_mode": config.strict_mode,
    }

    if config.type == MetricType.ANSWER_RELEVANCY:
        return AnswerRelevancyMetric(**common_kwargs)
    if config.type == MetricType.FAITHFULNESS:
        return FaithfulnessMetric(**common_kwargs)
    if config.type == MetricType.CONTEXTUAL_PRECISION:
        return ContextualPrecisionMetric(**common_kwargs)
    if config.type == MetricType.CONTEXTUAL_RECALL:
        return ContextualRecallMetric(**common_kwargs)
    if config.type == MetricType.CONTEXTUAL_RELEVANCY:
        return ContextualRelevancyMetric(**common_kwargs)
    if config.type == MetricType.HALLUCINATION:
        return HallucinationMetric(**common_kwargs)
    if config.type == MetricType.BIAS:
        return BiasMetric(**common_kwargs)
    if config.type == MetricType.TOXICITY:
        return ToxicityMetric(**common_kwargs)
    if config.type == MetricType.TOOL_CORRECTNESS:
        return ToolCorrectnessMetric(
            threshold=config.threshold,
            model=judge_model,
            include_reason=config.include_reason,
            strict_mode=config.strict_mode,
        )
    if config.type == MetricType.G_EVAL:
        eval_params = [
            _PARAM_MAP[p]
            for p in config.evaluation_params
            if p in _PARAM_MAP
        ]
        if not eval_params:
            eval_params = [SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT]

        geval_kwargs: dict[str, Any] = {
            "name": config.name or "Custom G-Eval",
            "evaluation_params": eval_params,
            "threshold": config.threshold,
            "model": judge_model,
            "strict_mode": config.strict_mode,
        }
        if config.evaluation_steps:
            geval_kwargs["evaluation_steps"] = config.evaluation_steps
        else:
            geval_kwargs["criteria"] = config.criteria
        return GEval(**geval_kwargs)

    raise ValueError(f"Unsupported metric type: {config.type}")


async def evaluate_metric_async(
    config: MetricConfig,
    metric_instance: Any,
    test_case: LLMTestCase,
) -> MetricScoreDTO:
    """Measure a single DeepEval metric asynchronously with error isolation."""
    try:
        if hasattr(metric_instance, "a_measure"):
            await metric_instance.a_measure(test_case)
        else:
            await asyncio.to_thread(metric_instance.measure, test_case)

        score = getattr(metric_instance, "score", None)
        passed = bool(getattr(metric_instance, "success", False))
        if score is not None and getattr(metric_instance, "success", None) is None:
            passed = float(score) >= config.threshold
        reason = getattr(metric_instance, "reason", None)
        return MetricScoreDTO(
            metric_id=config.id,
            metric_name=config.display_name,
            metric_type=config.type.value,
            score=round(float(score), 4) if score is not None else None,
            threshold=config.threshold,
            passed=passed,
            reason=reason,
        )
    except Exception as exc:
        return MetricScoreDTO(
            metric_id=config.id,
            metric_name=config.display_name,
            metric_type=config.type.value,
            score=None,
            threshold=config.threshold,
            passed=False,
            reason=None,
            error=str(exc),
        )
