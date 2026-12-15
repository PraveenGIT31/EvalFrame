"""Settings, provider status, and metric catalog metadata routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from evalframe import __version__
from evalframe.api.deps import get_settings_dep
from evalframe.config import Settings

router = APIRouter(tags=["settings"])

METRIC_CATALOG = [
    {
        "type": "answer_relevancy",
        "label": "Answer Relevancy",
        "category": "RAG",
        "description": "Measures how relevant the actual output is to the user input.",
        "required_fields": ["input", "actual_output"],
    },
    {
        "type": "faithfulness",
        "label": "Faithfulness",
        "category": "RAG",
        "description": "Checks whether claims in actual output are grounded in retrieval context.",
        "required_fields": ["input", "actual_output", "retrieval_context"],
    },
    {
        "type": "contextual_precision",
        "label": "Contextual Precision",
        "category": "RAG",
        "description": "Evaluates whether relevant chunks in retrieval context rank higher than irrelevant ones.",
        "required_fields": ["input", "actual_output", "expected_output", "retrieval_context"],
    },
    {
        "type": "contextual_recall",
        "label": "Contextual Recall",
        "category": "RAG",
        "description": "Measures how well retrieval context covers the expected output.",
        "required_fields": ["input", "actual_output", "expected_output", "retrieval_context"],
    },
    {
        "type": "contextual_relevancy",
        "label": "Contextual Relevancy",
        "category": "RAG",
        "description": "Measures how relevant the retrieved context nodes are to the input.",
        "required_fields": ["input", "actual_output", "retrieval_context"],
    },
    {
        "type": "hallucination",
        "label": "Hallucination",
        "category": "Quality",
        "description": "Checks factual alignment between actual output and provided ground-truth context.",
        "required_fields": ["input", "actual_output", "context"],
    },
    {
        "type": "bias",
        "label": "Bias",
        "category": "Safety",
        "description": "Evaluates whether actual output contains gender, racial, or political bias.",
        "required_fields": ["input", "actual_output"],
    },
    {
        "type": "toxicity",
        "label": "Toxicity",
        "category": "Safety",
        "description": "Evaluates whether actual output contains toxic, abusive, or offensive language.",
        "required_fields": ["input", "actual_output"],
    },
    {
        "type": "tool_correctness",
        "label": "Tool Correctness",
        "category": "Agentic",
        "description": "Compares tools_called against expected_tools for agent workflows.",
        "required_fields": ["input", "actual_output", "tools_called", "expected_tools"],
    },
    {
        "type": "task_completion",
        "label": "Task Completion",
        "category": "Agentic",
        "description": "Evaluates whether the agent successfully accomplished the intended task.",
        "required_fields": ["input", "actual_output"],
    },
    {
        "type": "argument_correctness",
        "label": "Argument Correctness",
        "category": "Agentic",
        "description": "Checks whether arguments passed in tools_called are valid and grounded in input.",
        "required_fields": ["input", "actual_output", "tools_called"],
    },
    {
        "type": "step_efficiency",
        "label": "Step Efficiency",
        "category": "Agentic",
        "description": "Measures whether the agent solved the task without unnecessary redundant steps.",
        "required_fields": ["input", "actual_output", "tools_called"],
    },
    {
        "type": "plan_quality",
        "label": "Plan Quality",
        "category": "Agentic",
        "description": "Evaluates the quality, coherence, and feasibility of an agent's plan.",
        "required_fields": ["input", "actual_output"],
    },
    {
        "type": "plan_adherence",
        "label": "Plan Adherence",
        "category": "Agentic",
        "description": "Checks whether the agent's actions and tool calls adhered to its stated plan.",
        "required_fields": ["input", "actual_output", "tools_called"],
    },
    {
        "type": "g_eval",
        "label": "G-Eval (Custom Rubric)",
        "category": "Custom",
        "description": "Chain-of-thought LLM-as-a-judge metric from custom criteria or evaluation steps.",
        "required_fields": ["input", "actual_output"],
    },
    {
        "type": "conversation_completeness",
        "label": "Conversation Completeness",
        "category": "Multi-Turn",
        "description": "Checks whether the assistant resolved all user intents across a multi-turn conversation.",
        "required_fields": ["turns"],
    },
    {
        "type": "role_adherence",
        "label": "Role Adherence",
        "category": "Multi-Turn",
        "description": "Measures whether the assistant stayed in its assigned chatbot_role across turns.",
        "required_fields": ["turns", "chatbot_role"],
    },
    {
        "type": "knowledge_retention",
        "label": "Knowledge Retention",
        "category": "Multi-Turn",
        "description": "Evaluates whether the agent remembers facts stated earlier in the conversation.",
        "required_fields": ["turns"],
    },
    {
        "type": "turn_relevancy",
        "label": "Turn Relevancy",
        "category": "Multi-Turn",
        "description": "Measures turn-by-turn relevancy of assistant responses across the conversation.",
        "required_fields": ["turns"],
    },
    {
        "type": "conversation_tool_correctness",
        "label": "Conversation Tool Correctness",
        "category": "Multi-Turn",
        "description": "Compares tool calls made across multi-turn conversation against expected_tools.",
        "required_fields": ["turns", "expected_tools"],
    },
    {
        "type": "conversational_g_eval",
        "label": "Conversational G-Eval",
        "category": "Multi-Turn",
        "description": "Custom chain-of-thought rubric evaluated over full multi-turn conversations.",
        "required_fields": ["turns"],
    },
]


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/settings/providers")
def provider_status(settings: Settings = Depends(get_settings_dep)) -> dict:
    return {
        "providers": settings.provider_status(),
        "langsmith_project": settings.langsmith_project,
        "langsmith_endpoint": settings.langsmith_endpoint,
        "ollama_base_url": settings.ollama_base_url,
        "data_dir": str(settings.data_dir),
        "metrics_catalog": METRIC_CATALOG,
    }
