"""Tests for Agentic metrics, tool-call tracking, and Multi-Turn conversational evaluation."""

from types import SimpleNamespace

import pytest

from evalframe.config import Settings
from evalframe.engine import golden_studio, runner as runner_mod
from evalframe.engine.metric_factory import build_metric, is_conversational_metric
from evalframe.engine.runner import EvalRunner
from evalframe.engine.target_adapters import invoke_conversation
from evalframe.models.schemas import (
    DatasetCreate,
    GoldenItem,
    MetricConfig,
    MetricScoreDTO,
    MetricType,
    SuiteCreate,
    TargetConfig,
    TargetType,
    ToolCallSpec,
    TurnItem,
)
from evalframe.storage.run_store import RunStore
from evalframe.storage.yaml_store import YamlStore


def test_build_all_agentic_and_multiturn_metrics():
    from deepeval.models.base_model import DeepEvalBaseLLM

    class _DummyJudge(DeepEvalBaseLLM):
        def load_model(self):
            return None

        def generate(self, prompt: str, schema=None):
            return ""

        async def a_generate(self, prompt: str, schema=None):
            return ""

        def get_model_name(self) -> str:
            return "dummy-judge"

    dummy_judge = _DummyJudge("dummy-judge")
    agentic_types = [
        MetricType.TOOL_CORRECTNESS,
        MetricType.TASK_COMPLETION,
        MetricType.ARGUMENT_CORRECTNESS,
        MetricType.STEP_EFFICIENCY,
        MetricType.PLAN_QUALITY,
        MetricType.PLAN_ADHERENCE,
    ]
    for m_type in agentic_types:
        assert not is_conversational_metric(m_type)
        cfg = MetricConfig(type=m_type, threshold=0.6)
        metric = build_metric(cfg, dummy_judge)
        assert metric is not None

    conv_types = [
        MetricType.CONVERSATION_COMPLETENESS,
        MetricType.ROLE_ADHERENCE,
        MetricType.KNOWLEDGE_RETENTION,
        MetricType.TURN_RELEVANCY,
        MetricType.CONVERSATION_TOOL_CORRECTNESS,
    ]
    for m_type in conv_types:
        assert is_conversational_metric(m_type)
        cfg = MetricConfig(type=m_type, threshold=0.6)
        metric = build_metric(cfg, dummy_judge)
        assert metric is not None

    c_geval = build_metric(
        MetricConfig(
            type=MetricType.CONVERSATIONAL_G_EVAL,
            name="Empathy",
            criteria="Check tone across turns.",
            evaluation_params=["role", "content", "scenario"],
        ),
        dummy_judge,
    )
    assert c_geval is not None


@pytest.mark.asyncio
async def test_live_multiturn_agent_and_runner(
    monkeypatch,
    tmp_settings: Settings,
    yaml_store: YamlStore,
    run_store: RunStore,
):
    agent_file = tmp_settings.data_dir / "agent.py"
    agent_file.write_text(
        'def run_agent(prompt, context=None, history=None):\n'
        '    turn_num = len(history or []) // 2 + 1\n'
        '    if "order" in prompt.lower():\n'
        '        return {\n'
        '            "actual_output": f"Turn {turn_num}: Order #42 is delivered.",\n'
        '            "tools_called": [{"name": "lookup_order", "input_parameters": {"order_id": "42"}, "output": "delivered"}],\n'
        '        }\n'
        '    return {"actual_output": f"Turn {turn_num}: Refund initiated."}\n',
        encoding="utf-8",
    )

    golden = GoldenItem(
        id="conv1",
        kind="conversational",
        scenario="Customer checks order #42 and asks for a refund.",
        expected_outcome="Agent looks up order #42 and initiates refund.",
        chatbot_role="Support Agent",
        turns=[
            TurnItem(role="user", content="Can you check order 42?"),
            TurnItem(role="user", content="Please start a refund."),
        ],
        expected_tools=[ToolCallSpec(name="lookup_order", input_parameters={"order_id": "42"})],
    )

    turns, _ = await invoke_conversation(
        TargetConfig(type=TargetType.PYTHON_CALLABLE, callable_ref="agent.py:run_agent"),
        golden,
        tmp_settings.data_dir,
    )
    assert len(turns) == 4
    assert turns[1].role == "assistant"
    assert turns[1].tools_called is not None
    assert turns[1].tools_called[0].name == "lookup_order"
    assert "Turn 2:" in turns[3].content

    yaml_store.save_dataset(
        DatasetCreate(id="conv_ds", name="Conv DS", goldens=[golden])
    )
    yaml_store.save_suite(
        SuiteCreate(
            id="conv_suite",
            name="Agent Conv Suite",
            dataset_id="conv_ds",
            target=TargetConfig(type=TargetType.PYTHON_CALLABLE, callable_ref="agent.py:run_agent"),
            metrics=[
                MetricConfig(id="mc1", type=MetricType.CONVERSATION_COMPLETENESS, threshold=0.7),
                MetricConfig(id="mc2", type=MetricType.TASK_COMPLETION, threshold=0.7),
            ],
            langsmith_enabled=False,
        )
    )

    seen_test_cases = []
    monkeypatch.setattr(runner_mod, "build_judge_model", lambda cfg, settings: object())
    monkeypatch.setattr(runner_mod, "build_metric", lambda cfg, judge: cfg)

    async def fake_eval(config, metric_instance, test_case):
        seen_test_cases.append((config.type.value, type(test_case).__name__))
        return MetricScoreDTO(
            metric_id=config.id,
            metric_name=config.display_name,
            metric_type=config.type.value,
            score=0.9,
            threshold=config.threshold,
            passed=True,
            reason="Mocked pass",
        )

    monkeypatch.setattr(runner_mod, "evaluate_metric_async", fake_eval)

    ev_runner = EvalRunner(settings=tmp_settings, yaml_store=yaml_store, run_store=run_store)
    detail = await ev_runner.run_suite(suite_id="conv_suite")
    assert detail.status == "completed"
    assert detail.passed_cases == 1
    assert len(detail.cases[0].turns) == 4
    assert ("conversation_completeness", "ConversationalTestCase") in seen_test_cases
    assert ("task_completion", "LLMTestCase") in seen_test_cases


def test_conversational_golden_conversion_and_import():
    conv_golden = SimpleNamespace(
        scenario="Password reset",
        expected_outcome="User receives reset email",
        persona="Helpful IT bot",
        user_description="Locked out employee",
        context=["SSO reset policy"],
        expected_tools=[SimpleNamespace(name="send_reset_email", description=None, reasoning=None, output=None, input_parameters={"email": "a@b.com"})],
        turns=[SimpleNamespace(role="user", content="I am locked out", retrieval_context=None, tools_called=None)],
        comments=None,
        additional_metadata={},
        custom_column_key_values={},
    )
    item = golden_studio.deepeval_conversational_golden_to_item(conv_golden)
    assert item.kind == "conversational"
    assert item.scenario == "Password reset"
    assert item.expected_tools is not None and item.expected_tools[0].name == "send_reset_email"
    assert item.turns is not None and len(item.turns) == 1

    imported, _ = golden_studio.parse_imported_goldens(
        content='[{"scenario": "Refund", "turns": [{"role": "user", "content": "Refund please"}], "expected_tools": ["issue_refund"]}]',
        fmt="json",
    )
    assert imported[0].kind == "conversational"
    assert imported[0].expected_tools is not None
    assert imported[0].expected_tools[0].name == "issue_refund"
