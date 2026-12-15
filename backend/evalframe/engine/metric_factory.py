"""Factory and async execution helpers for DeepEval single-turn, agentic, and conversational metrics."""

from __future__ import annotations

import asyncio
from typing import Any, Union

from deepeval.metrics import (
    AnswerRelevancyMetric,
    ArgumentCorrectnessMetric,
    BiasMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    ContextualRelevancyMetric,
    ConversationCompletenessMetric,
    ConversationToolCorrectnessMetric,
    ConversationalGEval,
    FaithfulnessMetric,
    GEval,
    HallucinationMetric,
    KnowledgeRetentionMetric,
    PlanAdherenceMetric,
    PlanQualityMetric,
    RoleAdherenceMetric,
    StepEfficiencyMetric,
    TaskCompletionMetric,
    ToolCorrectnessMetric,
    ToxicityMetric,
    TurnRelevancyMetric,
)
from deepeval.test_case import (
    ConversationalTestCase,
    LLMTestCase,
    MultiTurnParams,
    SingleTurnParams,
)

from evalframe.models.schemas import MetricConfig, MetricScoreDTO, MetricType

_SINGLE_PARAM_MAP: dict[str, SingleTurnParams] = {
    "input": SingleTurnParams.INPUT,
    "actual_output": SingleTurnParams.ACTUAL_OUTPUT,
    "expected_output": SingleTurnParams.EXPECTED_OUTPUT,
    "context": SingleTurnParams.CONTEXT,
    "retrieval_context": SingleTurnParams.RETRIEVAL_CONTEXT,
    "tools_called": SingleTurnParams.TOOLS_CALLED,
    "expected_tools": SingleTurnParams.EXPECTED_TOOLS,
}

_MULTI_PARAM_MAP: dict[str, MultiTurnParams] = {
    "role": MultiTurnParams.ROLE,
    "content": MultiTurnParams.CONTENT,
    "scenario": MultiTurnParams.SCENARIO,
    "expected_outcome": MultiTurnParams.EXPECTED_OUTCOME,
    "context": MultiTurnParams.CONTEXT,
    "user_description": MultiTurnParams.USER_DESCRIPTION,
    "retrieval_context": MultiTurnParams.RETRIEVAL_CONTEXT,
    "chatbot_role": MultiTurnParams.CHATBOT_ROLE,
    "tools_called": MultiTurnParams.TOOLS_CALLED,
    "expected_tools": MultiTurnParams.EXPECTED_TOOLS,
}

CONVERSATIONAL_METRIC_TYPES: set[MetricType] = {
    MetricType.CONVERSATION_COMPLETENESS,
    MetricType.ROLE_ADHERENCE,
    MetricType.KNOWLEDGE_RETENTION,
    MetricType.TURN_RELEVANCY,
    MetricType.CONVERSATION_TOOL_CORRECTNESS,
    MetricType.CONVERSATIONAL_G_EVAL,
}


def is_conversational_metric(metric_type: MetricType) -> bool:
    """Return True if the metric evaluates a DeepEval ConversationalTestCase."""
    return metric_type in CONVERSATIONAL_METRIC_TYPES


def build_metric(config: MetricConfig, judge_model: Any) -> Any:
    """Instantiate a DeepEval metric from a MetricConfig and judge model."""
    common_kwargs = {
        "threshold": config.threshold,
        "model": judge_model,
        "include_reason": config.include_reason,
        "strict_mode": config.strict_mode,
    }

    # --- Single-turn RAG & Quality/Safety ---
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

    # --- Agentic (Single-turn) ---
    if config.type == MetricType.TOOL_CORRECTNESS:
        return ToolCorrectnessMetric(**common_kwargs)
    if config.type == MetricType.TASK_COMPLETION:
        return TaskCompletionMetric(
            threshold=config.threshold,
            task=config.task or config.criteria,
            model=judge_model,
            include_reason=config.include_reason,
            strict_mode=config.strict_mode,
        )
    if config.type == MetricType.ARGUMENT_CORRECTNESS:
        return ArgumentCorrectnessMetric(**common_kwargs)
    if config.type == MetricType.STEP_EFFICIENCY:
        return StepEfficiencyMetric(**common_kwargs)
    if config.type == MetricType.PLAN_QUALITY:
        return PlanQualityMetric(**common_kwargs)
    if config.type == MetricType.PLAN_ADHERENCE:
        return PlanAdherenceMetric(**common_kwargs)

    # --- Custom Single-turn G-Eval ---
    if config.type == MetricType.G_EVAL:
        eval_params = [
            _SINGLE_PARAM_MAP[p]
            for p in config.evaluation_params
            if p in _SINGLE_PARAM_MAP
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

    # --- Multi-turn / Conversational ---
    if config.type == MetricType.CONVERSATION_COMPLETENESS:
        return ConversationCompletenessMetric(**common_kwargs)
    if config.type == MetricType.ROLE_ADHERENCE:
        return RoleAdherenceMetric(**common_kwargs)
    if config.type == MetricType.KNOWLEDGE_RETENTION:
        return KnowledgeRetentionMetric(**common_kwargs)
    if config.type == MetricType.TURN_RELEVANCY:
        return TurnRelevancyMetric(**common_kwargs)
    if config.type == MetricType.CONVERSATION_TOOL_CORRECTNESS:
        return ConversationToolCorrectnessMetric(
            threshold=config.threshold,
            include_reason=config.include_reason,
            strict_mode=config.strict_mode,
        )
    if config.type == MetricType.CONVERSATIONAL_G_EVAL:
        multi_params = [
            _MULTI_PARAM_MAP[p]
            for p in config.evaluation_params
            if p in _MULTI_PARAM_MAP
        ]
        if not multi_params:
            multi_params = [MultiTurnParams.ROLE, MultiTurnParams.CONTENT]
        cgeval_kwargs: dict[str, Any] = {
            "name": config.name or "Conversational G-Eval",
            "evaluation_params": multi_params,
            "threshold": config.threshold,
            "model": judge_model,
            "strict_mode": config.strict_mode,
        }
        if config.evaluation_steps:
            cgeval_kwargs["evaluation_steps"] = config.evaluation_steps
        else:
            cgeval_kwargs["criteria"] = config.criteria
        return ConversationalGEval(**cgeval_kwargs)

    raise ValueError(f"Unsupported metric type: {config.type}")


async def evaluate_metric_async(
    config: MetricConfig,
    metric_instance: Any,
    test_case: Union[LLMTestCase, ConversationalTestCase],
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
