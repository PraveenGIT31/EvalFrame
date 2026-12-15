"""Sample multi-turn tool-using support agent for EvalFrame."""

from __future__ import annotations

from typing import Any, Optional


def support_agent(
    prompt: str,
    context: Optional[list[str]] = None,
    history: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Mock agent demonstrating multi-turn history and tool call reporting."""
    lower = prompt.lower()
    if "order" in lower or "status" in lower:
        return {
            "actual_output": "I checked order #1042 — it was delivered yesterday. Let me know if you need a refund or replacement.",
            "tools_called": [
                {
                    "name": "lookup_order",
                    "input_parameters": {"order_id": "1042"},
                    "output": {"status": "delivered"},
                }
            ],
        }
    if "refund" in lower:
        return {
            "actual_output": "I have initiated a full refund for order #1042. You will receive confirmation within 3-5 business days.",
            "tools_called": [
                {
                    "name": "issue_refund",
                    "input_parameters": {"order_id": "1042", "reason": "customer_request"},
                    "output": {"refund_id": "rf_9001"},
                }
            ],
        }
    return {
        "actual_output": "Happy to help! Could you share your order number?",
        "tools_called": [],
    }
