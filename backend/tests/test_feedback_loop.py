"""Tests for the Golden Feedback Loop: human review, in-run golden refinement, AI refiner, and LangSmith import."""

import sys
from types import ModuleType, SimpleNamespace

from fastapi.testclient import TestClient

from evalframe.engine import golden_studio
from evalframe.models.schemas import DatasetCreate, GoldenItem, MetricScoreDTO, SuiteCreate


def test_case_review_and_in_run_golden_refinement(api_client: TestClient):
    app = api_client.app
    yaml_store = app.state.yaml_store
    run_store = app.state.run_store

    yaml_store.save_dataset(
        DatasetCreate(
            id="fb_ds",
            name="Feedback DS",
            goldens=[
                GoldenItem(
                    id="g_fb_1",
                    input="What is the refund SLA?",
                    expected_output="Old inaccurate answer",
                    context=["Refunds take 5 business days."],
                )
            ],
        )
    )
    yaml_store.save_suite(
        SuiteCreate(id="fb_suite", name="Feedback Suite", dataset_id="fb_ds", langsmith_enabled=False)
    )

    run = run_store.create_run(
        suite_id="fb_suite",
        suite_name="Feedback Suite",
        dataset_id="fb_ds",
        run_name="FB Run",
        total_cases=1,
        suite_snapshot={},
        langsmith_project=None,
    )
    case_dto = run_store.add_case_result(
        run_id=run.id,
        golden_id="g_fb_1",
        case_index=0,
        input_text="What is the refund SLA?",
        expected_output="Old inaccurate answer",
        actual_output="Refunds are processed within 5 business days.",
        context=["Refunds take 5 business days."],
        retrieval_context=["Refunds take 5 business days."],
        tools_called=[],
        expected_tools=[],
        passed=False,
        latency_ms=12.0,
        error=None,
        langsmith_run_id=None,
        langsmith_trace_url=None,
        metric_scores=[
            MetricScoreDTO(
                metric_id="m1",
                metric_name="Policy Accuracy",
                metric_type="g_eval",
                score=0.3,
                threshold=0.7,
                passed=False,
                reason="Expected output did not match 5 business days.",
            )
        ],
    )
    run_store.finalize_run(run.id, status="completed")

    # 1. Human review annotation
    rev = api_client.patch(
        f"/api/runs/{run.id}/cases/{case_dto.id}/review",
        json={"human_label": "needs_golden_fix", "human_note": "Expected output outdated", "sync_langsmith": False},
    )
    assert rev.status_code == 200
    assert rev.json()["human_label"] == "needs_golden_fix"
    assert rev.json()["human_note"] == "Expected output outdated"

    # 2. Update source Golden by promoting actual_output
    upd = api_client.post(
        f"/api/runs/{run.id}/cases/{case_dto.id}/refine-golden",
        json={
            "action": "update_golden",
            "expected_output": "Refunds are processed within 5 business days.",
            "comments": "Promoted verified actual output",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["case"]["human_label"] == "golden_updated"
    assert upd.json()["golden"]["id"] == "g_fb_1"
    reloaded = yaml_store.get_dataset("fb_ds")
    assert len(reloaded.goldens) == 1
    assert reloaded.goldens[0].expected_output == "Refunds are processed within 5 business days."

    # 3. Add a new variant Golden
    var = api_client.post(
        f"/api/runs/{run.id}/cases/{case_dto.id}/refine-golden",
        json={
            "action": "add_variant",
            "input": "How long do refunds take to clear?",
            "expected_output": "5 business days.",
        },
    )
    assert var.status_code == 200
    assert len(yaml_store.get_dataset("fb_ds").goldens) == 2


def test_ai_refine_from_run_and_langsmith_import(monkeypatch, api_client: TestClient):
    app = api_client.app
    yaml_store = app.state.yaml_store
    run_store = app.state.run_store

    yaml_store.save_dataset(
        DatasetCreate(
            id="ai_ds",
            name="AI DS",
            goldens=[GoldenItem(id="g1", input="Reset password?", expected_output="Click reset.")],
        )
    )
    run = run_store.create_run(
        suite_id="s1",
        suite_name="S1",
        dataset_id="ai_ds",
        run_name="R1",
        total_cases=1,
        suite_snapshot={},
        langsmith_project=None,
    )
    run_store.add_case_result(
        run_id=run.id,
        golden_id="g1",
        case_index=0,
        input_text="Reset password?",
        expected_output="Click reset.",
        actual_output="Go to Settings -> Security -> Reset Password.",
        context=[],
        retrieval_context=["Password reset lives under Settings -> Security."],
        tools_called=[],
        expected_tools=[],
        passed=False,
        latency_ms=10.0,
        error=None,
        langsmith_run_id=None,
        langsmith_trace_url=None,
        metric_scores=[],
    )
    run_store.finalize_run(run.id, status="completed")

    class FakeJudge:
        async def a_generate(self, prompt: str):
            return (
                '[{"id": "g1", "input": "How do I reset my password?", '
                '"expected_output": "Go to Settings -> Security -> Reset Password.", '
                '"context": ["Password reset lives under Settings -> Security."], '
                '"comments": "Clarified exact path"}]'
            )

    monkeypatch.setattr(golden_studio, "build_judge_model", lambda cfg, settings: FakeJudge())

    res = api_client.post(
        "/api/goldens/refine-from-run",
        json={"run_id": run.id, "mode": "improve_existing", "variants_per_case": 1},
    )
    assert res.status_code == 200
    goldens = res.json()["goldens"]
    assert len(goldens) == 1
    assert goldens[0]["id"] == "g1"
    assert "Settings -> Security" in goldens[0]["expected_output"]

    # Mock LangSmith Client.list_runs
    class FakeLSClient:
        def __init__(self, **kwargs):
            pass

        def list_runs(self, **kwargs):
            return [
                SimpleNamespace(
                    id="ls-run-1",
                    inputs={"input": "Where is my invoice?"},
                    outputs={"output": "Billing -> Invoices", "retrieval_context": ["Invoices tab"]},
                    error=None,
                )
            ]

    fake_ls = ModuleType("langsmith")
    fake_ls.Client = FakeLSClient
    monkeypatch.setitem(sys.modules, "langsmith", fake_ls)
    app.state.settings.langsmith_api_key = "ls-test-key"

    ls_res = api_client.post(
        "/api/goldens/import-langsmith",
        json={"project_name": "prod-bot", "limit": 5, "errors_only": False},
    )
    assert ls_res.status_code == 200
    ls_goldens = ls_res.json()["goldens"]
    assert len(ls_goldens) == 1
    assert ls_goldens[0]["input"] == "Where is my invoice?"
    assert ls_goldens[0]["actual_output"] == "Billing -> Invoices"
    assert ls_goldens[0]["source_file"] == "langsmith:prod-bot"
