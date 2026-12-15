"""Sample Python callable target adapter for EvalFrame."""

from __future__ import annotations

from typing import Optional

_KNOWLEDGE_BASE = {
    "refund": (
        "Annual subscriptions are eligible for a full refund within 30 days of the original purchase date.",
        ["Annual subscriptions can be refunded in full within 30 days of the original purchase date."],
    ),
    "api key": (
        "Generate a second key under Developer Settings -> API Keys, deploy it, and then revoke the old key.",
        ["Up to two active API keys are supported simultaneously per workspace in Developer Settings -> API Keys."],
    ),
    "sla": (
        "No — the contractual 99.9% uptime SLA is included only in Enterprise plans; Pro plans target 99.5% uptime.",
        ["Enterprise plans include a contractual 99.9% uptime SLA and 24/7 priority support."],
    ),
}


def answer_query(prompt: str, context: Optional[list[str]] = None) -> dict:
    """Mock RAG function demonstrating EvalFrame's python_callable target adapter."""
    lower = prompt.lower()
    for keyword, (answer, retrieved) in _KNOWLEDGE_BASE.items():
        if keyword in lower:
            return {
                "actual_output": answer,
                "retrieval_context": retrieved,
            }
    return {
        "actual_output": "I don't have policy details on that topic.",
        "retrieval_context": context or [],
    }
