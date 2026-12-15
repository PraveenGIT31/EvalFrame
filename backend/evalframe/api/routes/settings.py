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
        "type": "g_eval",
        "label": "G-Eval (Custom Rubric)",
        "category": "Custom",
        "description": "Chain-of-thought LLM-as-a-judge metric from custom criteria or evaluation steps.",
        "required_fields": ["input", "actual_output"],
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
