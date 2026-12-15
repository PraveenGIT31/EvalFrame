"""Tests for EvalRunner, LangSmith tracer degradation, and FastAPI endpoints."""

from fastapi.testclient import TestClient
import pytest

from evalframe.config import Settings
from evalframe.engine import runner as runner_mod
from evalframe.engine.runner import EvalRunner
from evalframe.models.schemas import MetricScoreDTO
from evalframe.storage.run_store import RunStore
from evalframe.storage.yaml_store import YamlStore


@pytest.mark.asyncio
async def test_runner_and_comparison(
    monkeypatch,
    tmp_settings: Settings,
    yaml_store: YamlStore,
    run_store: RunStore,
    sample_suite,
):
    monkeypatch.setattr(runner_mod, "build_judge_model", lambda cfg, settings: object())
    monkeypatch.setattr(runner_mod, "build_metric", lambda cfg, judge: cfg)

    async def fake_eval(config, metric_instance, test_case):
        score = 0.9 if test_case.input.startswith("What") else 0.85
        return MetricScoreDTO(
            metric_id=config.id,
            metric_name=config.display_name,
            metric_type=config.type.value,
            score=score,
            threshold=config.threshold,
            passed=score >= config.threshold,
            reason="Mocked DeepEval judge pass.",
        )

    monkeypatch.setattr(runner_mod, "evaluate_metric_async", fake_eval)

    ev_runner = EvalRunner(settings=tmp_settings, yaml_store=yaml_store, run_store=run_store)
    run1 = await ev_runner.run_suite(suite_id=sample_suite.id, run_name="Baseline")
    assert run1.status == "completed"
    assert run1.total_cases == 2
    assert run1.passed_cases == 2
    assert run1.pass_rate == 1.0

    # Second run with one failing score
    async def fake_eval_regression(config, metric_instance, test_case):
        score = 0.4 if test_case.input.startswith("Do you") else 0.92
        return MetricScoreDTO(
            metric_id=config.id,
            metric_name=config.display_name,
            metric_type=config.type.value,
            score=score,
            threshold=config.threshold,
            passed=score >= config.threshold,
            reason="Mocked regression.",
        )

    monkeypatch.setattr(runner_mod, "evaluate_metric_async", fake_eval_regression)
    run2 = await ev_runner.run_suite(suite_id=sample_suite.id, run_name="Candidate")
    assert run2.passed_cases == 1
    assert run2.pass_rate == 0.5

    diff = run_store.compare_runs(run1.id, run2.id)
    assert diff.regressions == 1
    assert diff.improvements == 0
    assert diff.overall_pass_rate_delta == -0.5


def test_api_datasets_suites_and_import(api_client: TestClient):
    health = api_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Import preview
    preview = api_client.post(
        "/api/goldens/import-preview",
        json={
            "format": "json",
            "content": '[{"q": "Ping?", "a": "Pong!"}]',
            "column_mapping": {"input": "q", "expected_output": "a"},
        },
    )
    assert preview.status_code == 200
    goldens = preview.json()["goldens"]
    assert len(goldens) == 1
    assert goldens[0]["input"] == "Ping?"

    # Create dataset from staged goldens
    ds_resp = api_client.post(
        "/api/datasets",
        json={"name": "API Test DS", "goldens": goldens},
    )
    assert ds_resp.status_code == 200
    ds_id = ds_resp.json()["id"]

    # Create suite referencing dataset
    suite_resp = api_client.post(
        "/api/suites",
        json={
            "name": "API Test Suite",
            "dataset_id": ds_id,
            "target": {"type": "static"},
            "metrics": [{"type": "answer_relevancy", "threshold": 0.7}],
        },
    )
    assert suite_resp.status_code == 200
    assert len(api_client.get("/api/suites").json()) == 1
